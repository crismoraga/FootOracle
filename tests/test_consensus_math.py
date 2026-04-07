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
from footoracle.orchestration.council import AgentOpinion, CouncilOrchestrator, PrimaryCouncilAgent


class ConstantPrimary:
    def __init__(self, role: AgentRole, opinion: AgentOpinion) -> None:
        self._role = role
        self._opinion = opinion

    async def analyze(self, context: MatchContext) -> AgentOpinion:
        del context
        return self._opinion.model_copy(update={"role": self._role})


def _baseline_opinion(role: AgentRole) -> AgentOpinion:
    return AgentOpinion(
        role=role,
        confidence=0.70,
        rationale=[f"{role.value}: baseline"],
        one_x_two=ThreeWayProbabilities(home_win=0.45, draw=0.30, away_win=0.25),
        markets=MarketProbabilities(
            over_2_5_goals=0.52,
            both_teams_to_score=0.49,
            clean_sheet_home=0.32,
            clean_sheet_away=0.25,
        ),
        scoreline=ScorelinePrediction(home_goals=2, away_goals=1),
        home_projection=TeamProjection(
            expected_goals=1.8,
            expected_goals_against=1.0,
            shots_total=13.0,
            shots_on_target=5.0,
            possession_pct=56.0,
            corners=5.5,
            yellow_cards=1.8,
            red_cards=0.07,
        ),
        away_projection=TeamProjection(
            expected_goals=1.0,
            expected_goals_against=1.8,
            shots_total=9.0,
            shots_on_target=3.2,
            possession_pct=44.0,
            corners=3.9,
            yellow_cards=2.1,
            red_cards=0.08,
        ),
    )


def _outlier_opinion(role: AgentRole) -> AgentOpinion:
    return AgentOpinion(
        role=role,
        confidence=0.98,
        rationale=[f"{role.value}: outlier"],
        one_x_two=ThreeWayProbabilities(home_win=0.95, draw=0.03, away_win=0.02),
        markets=MarketProbabilities(
            over_2_5_goals=0.71,
            both_teams_to_score=0.21,
            clean_sheet_home=0.80,
            clean_sheet_away=0.03,
        ),
        scoreline=ScorelinePrediction(home_goals=0, away_goals=3),
        home_projection=TeamProjection(
            expected_goals=0.4,
            expected_goals_against=2.1,
            shots_total=7.0,
            shots_on_target=2.0,
            possession_pct=33.0,
            corners=2.8,
            yellow_cards=2.8,
            red_cards=0.11,
        ),
        away_projection=TeamProjection(
            expected_goals=2.1,
            expected_goals_against=0.4,
            shots_total=16.0,
            shots_on_target=7.2,
            possession_pct=67.0,
            corners=8.1,
            yellow_cards=1.5,
            red_cards=0.03,
        ),
    )


@pytest.mark.asyncio
async def test_consensus_math_dampens_inconsistent_outlier() -> None:
    context = MatchContext(
        match_id="ROBUST-EPL-ARS-CHE-2026-04-06",
        competition="Premier League",
        season="2025/2026",
        kickoff_utc=datetime.now(UTC),
        home_team="Arsenal",
        away_team="Chelsea",
    )

    primary_agents: dict[AgentRole, PrimaryCouncilAgent] = {
        role: ConstantPrimary(role, _baseline_opinion(role)) for role in primary_roles()
    }
    primary_agents[AgentRole.H2H_PRIMARY] = ConstantPrimary(
        AgentRole.H2H_PRIMARY,
        _outlier_opinion(AgentRole.H2H_PRIMARY),
    )

    orchestrator = CouncilOrchestrator(primary_agents=primary_agents, judges=[])
    prediction = await orchestrator.predict(context)

    assert 0.40 <= prediction.one_x_two.home_win <= 0.70
    assert prediction.one_x_two.away_win >= 0.15
