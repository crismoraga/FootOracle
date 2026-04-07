from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

import httpx
from rapidfuzz import fuzz
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from footoracle.contracts import CompetitionInfo, MatchContext, MatchFixture
from footoracle.data.models import MatchEvidence
from footoracle.data.providers.base import DataProviderError


class FootballDataOrgProvider:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        timeout_seconds: float,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._client: httpx.AsyncClient | None = None
        self._client_lock = asyncio.Lock()

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is not None:
            return self._client

        async with self._client_lock:
            if self._client is None:
                self._client = httpx.AsyncClient(
                    base_url=self._base_url,
                    timeout=self._timeout_seconds,
                    limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
                    http2=True,
                )
            return self._client

    async def aclose(self) -> None:
        if self._client is None:
            return
        await self._client.aclose()
        self._client = None

    async def fetch(self, context: MatchContext) -> MatchEvidence:
        self._validate_api_key()

        home_team_id = await self._resolve_team_id(context.home_team)
        away_team_id = await self._resolve_team_id(context.away_team)

        home_form = await self._fetch_form_index(home_team_id)
        away_form = await self._fetch_form_index(away_team_id)

        return MatchEvidence(
            provider="football-data",
            retrieved_at=datetime.now(UTC),
            quality_score=0.62,
            home_form_index=home_form,
            away_form_index=away_form,
            home_injuries_count=0,
            away_injuries_count=0,
            bookmaker_prior=None,
            notes=[
                f"home_team_id={home_team_id}",
                f"away_team_id={away_team_id}",
                "injuries_no_disponibles_en_plan_base",
                "bookmaker_prior_no_disponible_en_esta_fase",
            ],
        )

    async def _resolve_team_id(self, team_name: str) -> int:
        payload = await self._request_json("/v4/teams", params={"name": team_name})
        teams = payload.get("teams", [])
        if not isinstance(teams, list) or not teams:
            raise DataProviderError(f"No se encontró equipo en football-data.org: {team_name}")

        best_team_id: int | None = None
        best_score = -1.0
        for team in teams:
            if not isinstance(team, dict):
                continue

            team_id = team.get("id")
            team_name_candidate = str(team.get("name") or team.get("shortName") or "").strip()
            if not isinstance(team_id, int) or not team_name_candidate:
                continue

            score = float(fuzz.WRatio(team_name.casefold(), team_name_candidate.casefold()))
            if score > best_score:
                best_score = score
                best_team_id = team_id

        if best_team_id is None or best_score < 55.0:
            raise DataProviderError(f"No se pudo resolver equipo con precisión: {team_name}")

        return best_team_id

    async def _fetch_form_index(self, team_id: int) -> float:
        payload = await self._request_json(
            f"/v4/teams/{team_id}/matches",
            params={"status": "FINISHED", "limit": "5"},
        )
        matches = payload.get("matches", [])
        if not isinstance(matches, list) or not matches:
            raise DataProviderError(f"No hay partidos recientes para team_id={team_id}")

        points = 0
        counted_matches = 0
        for item in matches:
            if not isinstance(item, dict):
                continue
            home = item.get("homeTeam", {})
            away = item.get("awayTeam", {})
            score = item.get("score", {})
            winner = score.get("winner")

            is_home = home.get("id") == team_id
            is_away = away.get("id") == team_id
            if not is_home and not is_away:
                continue

            counted_matches += 1
            if winner == "DRAW":
                points += 1
            elif (
                (winner == "HOME_TEAM" and is_home)
                or (winner == "AWAY_TEAM" and is_away)
            ):
                points += 3

        if counted_matches == 0:
            raise DataProviderError(f"No se pudo calcular forma para team_id={team_id}")

        form_index = points / (counted_matches * 3.0)
        return max(0.0, min(1.0, form_index))

    async def get_competitions(self) -> list[CompetitionInfo]:
        self._validate_api_key()

        payload = await self._request_json("/v4/competitions", params={"plan": "TIER_ONE"})
        items = payload.get("competitions", [])
        if not isinstance(items, list):
            raise DataProviderError("Respuesta inesperada al listar competiciones.")

        allowed_codes = {"PL", "PD", "SA", "BL1", "FL1", "CL"}
        competitions: list[CompetitionInfo] = []

        for item in items:
            if not isinstance(item, dict):
                continue

            code = str(item.get("code") or "").strip().upper()
            if code not in allowed_codes:
                continue

            competition_id = item.get("id")
            if not isinstance(competition_id, int):
                continue

            area = item.get("area", {})
            current_season = item.get("currentSeason", {})

            season = self._format_season(
                start_date=str(current_season.get("startDate") or ""),
                end_date=str(current_season.get("endDate") or ""),
            )

            competitions.append(
                CompetitionInfo(
                    id=competition_id,
                    name=str(item.get("name") or "Unknown"),
                    country=str(area.get("name") or "Unknown"),
                    season=season,
                    logo_url=None,
                )
            )

        return competitions

    async def get_fixtures(self, competition_id: int) -> list[MatchFixture]:
        self._validate_api_key()

        payload = await self._request_json(
            f"/v4/competitions/{competition_id}/matches",
            params={"status": "SCHEDULED", "limit": "15"},
        )
        items = payload.get("matches", [])
        if not isinstance(items, list):
            raise DataProviderError("Respuesta inesperada al buscar fixtures.")

        fixtures: list[MatchFixture] = []
        for item in items[:15]:
            if not isinstance(item, dict):
                continue

            match_id_raw = item.get("id")
            if not isinstance(match_id_raw, int):
                continue

            home_team = item.get("homeTeam", {})
            away_team = item.get("awayTeam", {})
            kickoff_utc = self._parse_datetime_utc(str(item.get("utcDate") or ""))

            fixtures.append(
                MatchFixture(
                    match_id=f"FDO-{match_id_raw}",
                    kickoff_utc=kickoff_utc,
                    home_team=str(home_team.get("name") or "Unknown"),
                    away_team=str(away_team.get("name") or "Unknown"),
                    status=str(item.get("status") or "SCHEDULED"),
                )
            )

        return fixtures

    async def _request_json(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        headers = {"X-Auth-Token": self._api_key}
        client = await self._get_client()

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=0.3, min=0.3, max=2.0),
            retry=retry_if_exception_type((httpx.HTTPError, DataProviderError)),
            reraise=True,
        ):
            with attempt:
                response = await client.get(path, params=params, headers=headers)
                if response.status_code == 429:
                    raise DataProviderError("Límite de peticiones alcanzado en football-data.org")
                if response.status_code >= 500:
                    raise DataProviderError(
                        f"football-data.org temporalmente no disponible ({response.status_code})"
                    )
                response.raise_for_status()

                payload = response.json()
                if not isinstance(payload, dict):
                    raise DataProviderError("Respuesta no válida de football-data.org")
                return payload

        raise DataProviderError("No se pudo obtener respuesta de football-data.org")

    def _validate_api_key(self) -> None:
        api_key = self._api_key.strip()
        if not api_key or api_key == "replace-me":
            raise DataProviderError("FOOTORACLE_FOOTBALL_DATA_ORG_API_KEY no configurada.")

    def _format_season(self, *, start_date: str, end_date: str) -> str:
        start_year = self._safe_year(start_date)
        end_year = self._safe_year(end_date)
        if start_year is not None and end_year is not None:
            return f"{start_year}/{end_year}"
        if start_year is not None:
            return str(start_year)
        return "Unknown"

    def _safe_year(self, raw_value: str) -> int | None:
        value = raw_value.strip()
        if not value:
            return None
        try:
            return datetime.fromisoformat(value).year
        except ValueError:
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00")).year
            except ValueError:
                return None

    def _parse_datetime_utc(self, raw_value: str) -> datetime:
        value = raw_value.strip()
        if not value:
            return datetime.now(UTC)
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return datetime.now(UTC)

        if parsed.tzinfo is None or parsed.tzinfo.utcoffset(parsed) is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
