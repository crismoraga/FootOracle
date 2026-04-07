from __future__ import annotations

from typing import Protocol

from footoracle.contracts import CompetitionInfo, MatchContext, MatchFixture
from footoracle.data.models import MatchEvidence


class DataProviderError(RuntimeError):
    pass


class MatchDataProvider(Protocol):
    async def fetch(self, context: MatchContext) -> MatchEvidence:
        ...

    async def get_competitions(self) -> list[CompetitionInfo]:
        """Obtiene la lista de competiciones principales disponibles para la temporada actual."""
        ...

    async def get_fixtures(self, competition_id: int) -> list[MatchFixture]:
        """Obtiene todos los partidos próximos de una competición."""
        ...
