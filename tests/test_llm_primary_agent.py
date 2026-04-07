from __future__ import annotations

from datetime import UTC, datetime

import pytest

from footoracle.agents.llm_primary import LlmAdjustment, LlmPrimaryAgent
from footoracle.agents.roles import AgentRole
from footoracle.contracts import MatchContext


class FakeAdjustmentProvider:
    async def get_adjustment(
        self,
        role: AgentRole,
        context: MatchContext,
        base_opinion: object,
    ) -> LlmAdjustment:
        del role, context, base_opinion
        return LlmAdjustment(
            home_delta=0.08,
            draw_delta=-0.03,
            away_delta=-0.05,
            confidence_delta=0.05,
            rationale=["ajuste táctico contextual", "presión alta local"],
        )


class FailingAdjustmentProvider:
    async def get_adjustment(
        self,
        role: AgentRole,
        context: MatchContext,
        base_opinion: object,
    ) -> LlmAdjustment:
        del role, context, base_opinion
        raise RuntimeError("LLM unavailable")


@pytest.mark.asyncio
async def test_llm_primary_agent_applies_adjustment_and_keeps_contract() -> None:
    agent = LlmPrimaryAgent(
        role=AgentRole.TACTICAL_PRIMARY,
        adjustment_provider=FakeAdjustmentProvider(),
    )

    opinion = await agent.analyze(
        MatchContext(
            match_id="UCL-RMA-ARS-2026-04-06",
            competition="UEFA Champions League",
            season="2025/2026",
            kickoff_utc=datetime.now(UTC),
            home_team="Real Madrid",
            away_team="Arsenal",
        )
    )

    total = opinion.one_x_two.home_win + opinion.one_x_two.draw + opinion.one_x_two.away_win
    assert abs(total - 1.0) <= 0.02
    assert 0.35 <= opinion.confidence <= 0.98
    assert opinion.scoreline.home_goals >= 0
    assert opinion.scoreline.away_goals >= 0
    assert any("tactical_primary:" in note for note in opinion.rationale)


@pytest.mark.asyncio
async def test_llm_primary_agent_falls_back_when_adjustment_provider_fails() -> None:
    agent = LlmPrimaryAgent(
        role=AgentRole.FORM_PRIMARY,
        adjustment_provider=FailingAdjustmentProvider(),
    )

    opinion = await agent.analyze(
        MatchContext(
            match_id="EPL-LIV-NEW-2026-04-06",
            competition="Premier League",
            season="2025/2026",
            kickoff_utc=datetime.now(UTC),
            home_team="Liverpool",
            away_team="Newcastle",
        )
    )

    assert any("llm_adjustment_unavailable" in note for note in opinion.rationale)
    assert opinion.role == AgentRole.FORM_PRIMARY
