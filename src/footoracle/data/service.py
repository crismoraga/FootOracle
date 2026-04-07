from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, Protocol, TypeVar, runtime_checkable

import structlog
from cachetools import TTLCache

from footoracle.contracts import CompetitionInfo, MatchContext, MatchFixture
from footoracle.data.models import MatchEvidence
from footoracle.data.providers import (
    ApiFootballProvider,
    DataProviderError,
    FootballDataOrgProvider,
    MatchDataProvider,
    MockMatchDataProvider,
)
from footoracle.settings import Settings

logger = structlog.get_logger(__name__)
_T = TypeVar("_T")


@runtime_checkable
class _SupportsAClose(Protocol):
    def aclose(self) -> Any: ...


async def _maybe_aclose(resource: object) -> None:
    if not isinstance(resource, _SupportsAClose):
        return

    result = resource.aclose()
    if asyncio.iscoroutine(result):
        await result


class MatchDataService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._allow_mock_fallback = settings.env != "production"
        self._primary_provider, self._backup_provider = self._build_provider_chain(settings)
        self._fallback_provider: MockMatchDataProvider | None = (
            MockMatchDataProvider() if self._allow_mock_fallback else None
        )
        self._cache: TTLCache[str, MatchEvidence] = TTLCache(
            maxsize=settings.cache_max_size,
            ttl=settings.cache_ttl_seconds,
        )
        self._competitions_cache: TTLCache[str, list[CompetitionInfo]] = TTLCache(
            maxsize=10, ttl=3600
        )
        self._fixtures_cache: TTLCache[str, list[MatchFixture]] = TTLCache(
            maxsize=100, ttl=900
        )
        self._lock = asyncio.Lock()

    async def get_evidence(self, context: MatchContext) -> MatchEvidence:
        cache_key = self._build_cache_key(context)
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        async with self._lock:
            cached_locked = self._cache.get(cache_key)
            if cached_locked is not None:
                return cached_locked

            evidence = await self._fetch_with_fallback(context)
            self._cache[cache_key] = evidence
            return evidence

    async def get_competitions(self) -> list[CompetitionInfo]:
        cache_key = "competitions_all"
        if cache_key in self._competitions_cache:
            return self._competitions_cache[cache_key]

        competitions = await self._execute_with_collection_fallback(
            operation="get_competitions",
            execute=lambda provider: provider.get_competitions(),
            execute_mock_fallback=lambda provider: provider.get_competitions(),
        )

        self._competitions_cache[cache_key] = competitions
        return competitions

    async def get_fixtures(self, competition_id: int) -> list[MatchFixture]:
        cache_key = f"fixtures_{competition_id}"
        if cache_key in self._fixtures_cache:
            return self._fixtures_cache[cache_key]

        fixtures = await self._execute_with_collection_fallback(
            operation="get_fixtures",
            execute=lambda provider: provider.get_fixtures(competition_id),
            execute_mock_fallback=lambda provider: provider.get_fixtures(competition_id),
        )

        self._fixtures_cache[cache_key] = fixtures
        return fixtures

    async def _fetch_with_fallback(self, context: MatchContext) -> MatchEvidence:
        if self._settings.data_provider == "mock":
            return await asyncio.wait_for(
                self._primary_provider.fetch(context),
                timeout=self._settings.data_soft_timeout_seconds,
            )

        try:
            evidence, used_real_fallback = await self._execute_with_real_provider_chain(
                operation="fetch_evidence",
                execute=lambda provider: provider.fetch(context),
            )
            if not used_real_fallback:
                return evidence

            notes = [*evidence.notes[:9], "real_provider_fallback_active"]
            return evidence.model_copy(
                update={
                    "fallback_used": True,
                    "quality_score": min(evidence.quality_score, 0.75),
                    "notes": notes,
                }
            )
        except DataProviderError as exc:
            logger.warning(
                "real_provider_chain_unavailable",
                match_id=context.match_id,
                reason=str(exc),
            )

            if self._fallback_provider is None:
                raise

            fallback = await self._fallback_provider.fetch(context)
            notes = [
                *fallback.notes[:10],
                f"fallback_reason={exc!s}",
            ]
            return fallback.model_copy(
                update={
                    "provider": "mock-fallback",
                    "fallback_used": True,
                    "quality_score": min(fallback.quality_score, 0.70),
                    "notes": notes,
                }
            )

    async def _execute_with_collection_fallback(
        self,
        *,
        operation: str,
        execute: Callable[[MatchDataProvider], Awaitable[list[_T]]],
        execute_mock_fallback: Callable[[MockMatchDataProvider], Awaitable[list[_T]]],
    ) -> list[_T]:
        if self._settings.data_provider == "mock":
            return await asyncio.wait_for(
                execute(self._primary_provider),
                timeout=self._settings.data_soft_timeout_seconds,
            )

        try:
            result, _used_real_fallback = await self._execute_with_real_provider_chain(
                operation=operation,
                execute=execute,
            )
            return result
        except DataProviderError as exc:
            logger.warning(
                "data_collection_real_provider_unavailable",
                operation=operation,
                reason=str(exc),
            )
            if self._fallback_provider is None:
                raise
            return await execute_mock_fallback(self._fallback_provider)

    async def _execute_with_real_provider_chain(
        self,
        *,
        operation: str,
        execute: Callable[[MatchDataProvider], Awaitable[_T]],
    ) -> tuple[_T, bool]:
        errors: list[str] = []
        for role, provider in self._iter_real_providers():
            try:
                result = await asyncio.wait_for(
                    execute(provider),
                    timeout=self._settings.data_soft_timeout_seconds,
                )
                return result, role != "primary"
            except (TimeoutError, DataProviderError, Exception) as exc:
                errors.append(f"{role}:{type(exc).__name__}")
                logger.warning(
                    "real_provider_failed",
                    operation=operation,
                    role=role,
                    provider=provider.__class__.__name__,
                    error_type=type(exc).__name__,
                    error=str(exc),
                )

        message = ", ".join(errors) if errors else "sin_detalle"
        raise DataProviderError(
            "Proveedores de datos reales no disponibles "
            f"({operation}; chain={message})."
        )

    def _iter_real_providers(self) -> list[tuple[str, MatchDataProvider]]:
        providers: list[tuple[str, MatchDataProvider]] = [("primary", self._primary_provider)]
        if (
            self._backup_provider is not None
            and self._backup_provider is not self._primary_provider
        ):
            providers.append(("backup", self._backup_provider))
        return providers

    def _build_provider_chain(
        self,
        settings: Settings,
    ) -> tuple[MatchDataProvider, MatchDataProvider | None]:
        api_football_provider = ApiFootballProvider(
            api_key=settings.football_data_api_key.get_secret_value(),
            base_url=settings.api_football_base_url,
            timeout_seconds=settings.request_timeout_seconds,
        )
        football_data_provider = FootballDataOrgProvider(
            api_key=settings.football_data_org_api_key.get_secret_value(),
            base_url=settings.football_data_org_base_url,
            timeout_seconds=settings.request_timeout_seconds,
        )

        if settings.data_provider == "mock":
            return MockMatchDataProvider(), None

        if settings.data_provider == "api-football":
            backup_provider: MatchDataProvider | None = (
                football_data_provider if settings.has_football_data_org_key else None
            )
            return api_football_provider, backup_provider

        if settings.data_provider == "football-data":
            backup_provider = api_football_provider if settings.has_api_football_key else None
            return football_data_provider, backup_provider

        if settings.data_provider == "real-auto":
            if settings.real_provider_priority == "football-data":
                if settings.has_football_data_org_key:
                    backup_provider = (
                        api_football_provider if settings.has_api_football_key else None
                    )
                    return football_data_provider, backup_provider
                if settings.has_api_football_key:
                    return api_football_provider, None
                return football_data_provider, api_football_provider

            if settings.has_api_football_key:
                backup_provider = (
                    football_data_provider if settings.has_football_data_org_key else None
                )
                return api_football_provider, backup_provider
            if settings.has_football_data_org_key:
                return football_data_provider, None
            return api_football_provider, football_data_provider

    def _build_cache_key(self, context: MatchContext) -> str:
        return (
            f"{self._settings.data_provider}:{self._settings.real_provider_priority}:"
            f"{context.match_id}:"
            f"{context.kickoff_utc.isoformat()}:{context.home_team}:{context.away_team}"
        )

    async def aclose(self) -> None:
        await _maybe_aclose(self._primary_provider)
        await _maybe_aclose(self._backup_provider)
        await _maybe_aclose(self._fallback_provider)
