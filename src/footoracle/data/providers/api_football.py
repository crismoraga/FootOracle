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


class ApiFootballProvider:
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
        if not self._api_key or self._api_key == "replace-me":
            raise DataProviderError("FOOTORACLE_FOOTBALL_DATA_API_KEY no configurada.")

        home_team_id = await self._resolve_team_id(context.home_team)
        away_team_id = await self._resolve_team_id(context.away_team)

        home_form = await self._fetch_form_index(home_team_id)
        away_form = await self._fetch_form_index(away_team_id)

        season_start = self._parse_season_start(context.season)
        home_injuries = await self._fetch_injuries_count(home_team_id, season_start)
        away_injuries = await self._fetch_injuries_count(away_team_id, season_start)

        return MatchEvidence(
            provider="api-football",
            retrieved_at=datetime.now(UTC),
            quality_score=0.68,
            home_form_index=home_form,
            away_form_index=away_form,
            home_injuries_count=home_injuries,
            away_injuries_count=away_injuries,
            bookmaker_prior=None,
            notes=[
                f"home_team_id={home_team_id}",
                f"away_team_id={away_team_id}",
                "bookmaker_prior_no_disponible_en_esta_fase",
            ],
        )

    async def _resolve_team_id(self, team_name: str) -> int:
        payload = await self._request_json("/teams", params={"search": team_name})
        response_items = payload.get("response", [])
        if not isinstance(response_items, list) or not response_items:
            raise DataProviderError(f"No se encontró equipo en API-Football: {team_name}")

        best_team_id: int | None = None
        best_score = -1.0

        for item in response_items:
            team = item.get("team", {})
            team_id = team.get("id")
            team_candidate_name = str(team.get("name") or "").strip()
            if not isinstance(team_id, int) or not team_candidate_name:
                continue

            score = float(
                fuzz.WRatio(
                    team_name.casefold(),
                    team_candidate_name.casefold(),
                )
            )
            if score > best_score:
                best_score = score
                best_team_id = team_id

        if best_team_id is None or best_score < 55.0:
            raise DataProviderError(f"No se pudo resolver equipo con precisión: {team_name}")
        return best_team_id

    async def _fetch_form_index(self, team_id: int) -> float:
        payload = await self._request_json(
            "/fixtures",
            params={"team": str(team_id), "last": "5", "status": "FT"},
        )
        fixtures = payload.get("response", [])
        if not isinstance(fixtures, list) or not fixtures:
            raise DataProviderError(f"No hay fixtures recientes para team_id={team_id}")

        points = 0
        matches = 0
        for fixture in fixtures:
            teams = fixture.get("teams", {})
            home = teams.get("home", {})
            away = teams.get("away", {})

            if home.get("id") == team_id:
                winner = home.get("winner")
            elif away.get("id") == team_id:
                winner = away.get("winner")
            else:
                continue

            matches += 1
            if winner is True:
                points += 3
            elif winner is None:
                points += 1

        if matches == 0:
            raise DataProviderError(f"No se pudo calcular forma para team_id={team_id}")

        return max(0.0, min(1.0, points / (matches * 3.0)))

    async def _fetch_injuries_count(self, team_id: int, season_start: int) -> int:
        payload = await self._request_json(
            "/injuries",
            params={"team": str(team_id), "season": str(season_start)},
        )
        injuries = payload.get("response", [])
        if isinstance(injuries, list):
            return min(25, len(injuries))
        return 0

    async def _request_json(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        headers = {"x-apisports-key": self._api_key}
        client = await self._get_client()

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=0.3, min=0.3, max=2.0),
            retry=retry_if_exception_type((httpx.HTTPError, DataProviderError)),
            reraise=True,
        ):
            with attempt:
                response = await client.get(path, params=params, headers=headers)
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise DataProviderError("Respuesta no válida de API-Football.")
                return payload

        raise DataProviderError("No se pudo obtener respuesta de API-Football.")

    def _parse_season_start(self, season: str) -> int:
        digits = "".join(char for char in season if char.isdigit())
        if len(digits) >= 4:
            return int(digits[:4])
        return datetime.now(UTC).year

    async def get_competitions(self) -> list[CompetitionInfo]:
        if not self._api_key or self._api_key == "replace-me":
            raise DataProviderError("FOOTORACLE_FOOTBALL_DATA_API_KEY no configurada.")

        # Obtenemos las competiciones activas más relevantes (England, Spain, etc.)
        payload = await self._request_json(
            "/leagues",
            params={"current": "true"},
        )
        response_items = payload.get("response", [])
        if not isinstance(response_items, list):
            raise DataProviderError("Respuesta inesperada al buscar ligas.")

        competitions: list[CompetitionInfo] = []
        # Filtrar ligas top por IDs conocidos (EPL:39, LaLiga:140, SerieA:141, etc)
        allowed_leagues = {39, 140, 135, 78, 61}
        for item in response_items:
            league = item.get("league", {})
            country = item.get("country", {})
            seasons = item.get("seasons", [])
            league_id = league.get("id")

            if league_id not in allowed_leagues:
                continue
            
            season_str = "Unknown"
            if isinstance(seasons, list) and seasons:
                current_season = seasons[0]
                if isinstance(current_season, dict):
                    year = current_season.get("year", "Unknown")
                    season_str = str(year)
            
            competitions.append(
                CompetitionInfo(
                    id=league_id,
                    name=str(league.get("name", "Unknown")),
                    country=str(country.get("name", "Unknown")),
                    season=season_str,
                    logo_url=league.get("logo"),
                )
            )

        return competitions

    async def get_fixtures(self, competition_id: int) -> list[MatchFixture]:
        if not self._api_key or self._api_key == "replace-me":
            raise DataProviderError("FOOTORACLE_FOOTBALL_DATA_API_KEY no configurada.")

        current_year = datetime.now(UTC).year
        # Si estamos antes de agosto, probablemente la temporada empezó el año pasado.
        search_year = current_year if datetime.now(UTC).month >= 8 else current_year - 1

        payload = await self._request_json(
            "/fixtures",
            params={"league": str(competition_id), "season": str(search_year), "next": "15"},
        )
        response_items = payload.get("response", [])
        if not isinstance(response_items, list):
            raise DataProviderError("Respuesta inesperada al buscar fixtures.")

        fixtures: list[MatchFixture] = []
        for item in response_items:
            fixture = item.get("fixture", {})
            teams = item.get("teams", {})
            fixture_id = fixture.get("id")
            
            home = teams.get("home", {}).get("name", "Unknown")
            away = teams.get("away", {}).get("name", "Unknown")
            
            start_date_str = fixture.get("date")
            try:
                start_date = datetime.fromisoformat(start_date_str.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                start_date = datetime.now(UTC)

            fixtures.append(
                MatchFixture(
                    match_id=f"API-{fixture_id}",
                    kickoff_utc=start_date,
                    home_team=str(home),
                    away_team=str(away),
                    status=str(fixture.get("status", {}).get("short", "NS")),
                )
            )
            
        return fixtures
