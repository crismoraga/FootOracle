from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

from footoracle.contracts import CompetitionInfo, MatchContext, MatchFixture
from footoracle.data.models import BookmakerPrior, MatchEvidence


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _normalize(home: float, draw: float, away: float) -> BookmakerPrior:
    total = max(home + draw + away, 1e-9)
    return BookmakerPrior(
        home_win=home / total,
        draw=draw / total,
        away_win=away / total,
    )


class MockMatchDataProvider:
    async def fetch(self, context: MatchContext) -> MatchEvidence:
        seed_source = f"{context.match_id}:{context.home_team}:{context.away_team}"
        seed = int(hashlib.sha256(seed_source.encode()).hexdigest()[:12], 16)

        home_form = _clamp(0.35 + ((seed & 0xFF) / 255.0) * 0.50, 0.05, 0.95)
        away_form = _clamp(0.35 + (((seed >> 8) & 0xFF) / 255.0) * 0.50, 0.05, 0.95)

        home_injuries = int((seed >> 16) & 0x7) + 1
        away_injuries = int((seed >> 20) & 0x7) + 1

        home_raw = _clamp(home_form * (1 - home_injuries * 0.02), 0.1, 0.8)
        away_raw = _clamp(away_form * (1 - away_injuries * 0.02), 0.1, 0.8)
        draw_raw = _clamp(0.18 + (1.0 - abs(home_form - away_form)) * 0.15, 0.1, 0.35)

        return MatchEvidence(
            provider="mock",
            quality_score=0.90,
            home_form_index=home_form,
            away_form_index=away_form,
            home_injuries_count=home_injuries,
            away_injuries_count=away_injuries,
            bookmaker_prior=_normalize(home_raw, draw_raw, away_raw),
            notes=[
                "mock_provider_active",
                "bookmaker_prior_sintetico",
            ],
        )

    async def get_competitions(self) -> list[CompetitionInfo]:
        """Devuelve competiciones mockeadas para la UI."""
        return [
            CompetitionInfo(
                id=39, name="Premier League", country="England", season="2025/2026", logo_url=None
            ),
            CompetitionInfo(
                id=140, name="La Liga", country="Spain", season="2025/2026", logo_url=None
            ),
        ]

    async def get_fixtures(self, competition_id: int) -> list[MatchFixture]:
        """Devuelve próximos fixtures mockeados para la competición."""
        base_time = datetime.now(UTC) + timedelta(days=1)
        base_time = base_time.replace(hour=15, minute=0, second=0, microsecond=0)
        
        teams = ["Arsenal", "Chelsea", "Manchester City", "Liverpool", "Aston Villa", "Newcastle"]
        if competition_id == 140:
            teams = ["Real Madrid", "Barcelona", "Atletico Madrid", "Sevilla", "Betis", "Athletic"]

        fixtures: list[MatchFixture] = []
        for i in range(len(teams) // 2):
            home = teams[i * 2]
            away = teams[i * 2 + 1]
            match_id = f"MOCK-{competition_id}-{home[:3].upper()}-{away[:3].upper()}"
            fixtures.append(
                MatchFixture(
                    match_id=match_id,
                    kickoff_utc=base_time + timedelta(hours=i * 2),
                    home_team=home,
                    away_team=away,
                    status="Not Started",
                )
            )

        return fixtures
