from __future__ import annotations

from datetime import UTC, datetime

import pytest

from footoracle.agents.roles import AgentRole, primary_roles
from footoracle.contracts import (
    MarketProbabilities,
    MatchContext,
    ScorelinePrediction,
    TeamProjection,
    ThreeWayProbabilities,
)
from footoracle.orchestration.council import (
    AgentOpinion,
    CouncilOrchestrator,
    MockPrimaryAgent,
    PrimaryCouncilAgent,
)


class LowConfidencePrimary:
    async def analyze(self, context: MatchContext) -> AgentOpinion:
        del context
        return AgentOpinion(
            role=AgentRole.TACTICAL_PRIMARY,
            confidence=0.1,
            rationale=[],
            one_x_two=ThreeWayProbabilities(home_win=0.40, draw=0.30, away_win=0.30),
            markets=MarketProbabilities(
                over_2_5_goals=0.5,
                both_teams_to_score=0.5,
                clean_sheet_home=0.3,
                clean_sheet_away=0.3,
            ),
            scoreline=ScorelinePrediction(home_goals=1, away_goals=1),
            home_projection=TeamProjection(
                expected_goals=1.4,
                expected_goals_against=1.1,
                shots_total=11.0,
                shots_on_target=4.0,
                possession_pct=53.0,
                corners=5.0,
                yellow_cards=2.0,
                red_cards=0.1,
            ),
            away_projection=TeamProjection(
                expected_goals=1.1,
                expected_goals_against=1.4,
                shots_total=9.5,
                shots_on_target=3.1,
                possession_pct=47.0,
                corners=4.3,
                yellow_cards=2.2,
                red_cards=0.1,
            ),
        )


@pytest.mark.asyncio
async def test_backup_corrects_low_confidence_and_empty_rationale() -> None:
    primary_agents: dict[AgentRole, PrimaryCouncilAgent] = {
        role: MockPrimaryAgent(role) for role in primary_roles()
    }
    primary_agents[AgentRole.TACTICAL_PRIMARY] = LowConfidencePrimary()

    orchestrator = CouncilOrchestrator(primary_agents=primary_agents)

    prediction = await orchestrator.predict(
        MatchContext(
            match_id="LL-ATM-BAR-2026-04-06",
            competition="La Liga",
            season="2025/2026",
            kickoff_utc=datetime.now(UTC),
            home_team="Atletico Madrid",
            away_team="Barcelona",
        )
    )

    tactical_audit = next(
        item for item in prediction.audit if item.role == AgentRole.TACTICAL_PRIMARY.value
    )
    assert tactical_audit.corrected is True
    assert tactical_audit.confidence >= 0.45
