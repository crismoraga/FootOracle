from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import SecretStr, ValidationError

import footoracle.app as app_module
from footoracle.contracts import MatchContext
from footoracle.data.models import MatchEvidence
from footoracle.data.providers import DataProviderError
from footoracle.data.service import MatchDataService
from footoracle.settings import Settings


class _FailingProvider:
    async def fetch(self, context: MatchContext) -> object:
        del context
        raise DataProviderError("provider_down")

    async def get_competitions(self) -> list[object]:
        raise DataProviderError("provider_down")

    async def get_fixtures(self, competition_id: int) -> list[object]:
        del competition_id
        raise DataProviderError("provider_down")


class _SuccessfulBackupProvider:
    async def fetch(self, context: MatchContext) -> MatchEvidence:
        del context
        return MatchEvidence(
            provider="football-data",
            quality_score=0.63,
            home_form_index=0.62,
            away_form_index=0.51,
            home_injuries_count=1,
            away_injuries_count=2,
            fallback_used=False,
            notes=["backup_provider_ok"],
        )

    async def get_competitions(self) -> list[object]:
        return []

    async def get_fixtures(self, competition_id: int) -> list[object]:
        del competition_id
        return []


def _build_context() -> MatchContext:
    return MatchContext(
        match_id="P0-GUARDRAIL-ARS-LIV-2026-04-06",
        competition="Premier League",
        season="2025/2026",
        kickoff_utc=datetime.now(UTC),
        home_team="Arsenal",
        away_team="Liverpool",
    )


def test_settings_rejects_mock_provider_in_production() -> None:
    with pytest.raises(ValidationError, match="data_provider"):
        Settings(env="production", data_provider="mock")


def test_settings_requires_valid_api_key_in_production() -> None:
    with pytest.raises(ValidationError, match="FOOTORACLE_FOOTBALL_DATA_API_KEY"):
        Settings(
            env="production",
            data_provider="api-football",
            football_data_api_key="replace-me",
        )


def test_data_provider_ready_requires_real_provider_in_production() -> None:
    settings = Settings.model_construct(
        env="production",
        data_provider="mock",
        football_data_api_key=SecretStr("replace-me"),
    )

    ready, reason = app_module._data_provider_ready(settings)

    assert ready is False
    assert reason == "production_requires_real_provider"


def test_settings_accepts_real_auto_with_at_least_one_real_key_in_production() -> None:
    settings = Settings(
        env="production",
        data_provider="real-auto",
        football_data_api_key="replace-me",
        football_data_org_api_key="fdo-valid-key",
    )

    assert settings.data_provider == "real-auto"


@pytest.mark.asyncio
async def test_match_data_service_disables_mock_fallback_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        env="production",
        data_provider="api-football",
        football_data_api_key="valid-key",
    )
    service = MatchDataService(settings)
    context = _build_context()

    monkeypatch.setattr(service, "_primary_provider", _FailingProvider())

    with pytest.raises(DataProviderError, match="Proveedores de datos reales no disponibles"):
        await service.get_evidence(context)

    await service.aclose()


@pytest.mark.asyncio
async def test_match_data_service_uses_real_backup_before_mock_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        env="production",
        data_provider="api-football",
        football_data_api_key="valid-key",
        football_data_org_api_key="backup-valid-key",
    )
    service = MatchDataService(settings)
    context = _build_context()

    monkeypatch.setattr(service, "_primary_provider", _FailingProvider())
    monkeypatch.setattr(service, "_backup_provider", _SuccessfulBackupProvider())

    evidence = await service.get_evidence(context)

    assert evidence.provider == "football-data"
    assert evidence.fallback_used is True
    assert "real_provider_fallback_active" in evidence.notes

    await service.aclose()


@pytest.mark.asyncio
async def test_match_data_service_keeps_mock_fallback_outside_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        env="development",
        data_provider="api-football",
        football_data_api_key="valid-key",
    )
    service = MatchDataService(settings)
    context = _build_context()

    monkeypatch.setattr(service, "_primary_provider", _FailingProvider())

    evidence = await service.get_evidence(context)

    assert evidence.fallback_used is True
    assert evidence.provider == "mock-fallback"

    await service.aclose()
