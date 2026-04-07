from __future__ import annotations

from datetime import UTC, datetime

import pytest

from footoracle.agents.llm_judge import JudgeAdjustment, LlmCommitteeJudge
from footoracle.agents.roles import AgentRole
from footoracle.contracts import MatchContext
from footoracle.orchestration.council import BlackboardState, MockPrimaryAgent


class FakeJudgeProvider:
    async def get_adjustment(
        self,
        judge_role: AgentRole,
        target_role: AgentRole,
        context: MatchContext,
        opinion: object,
    ) -> JudgeAdjustment:
        del judge_role, target_role, context, opinion
        return JudgeAdjustment(
            should_correct=True,
            home_delta=0.05,
            draw_delta=-0.02,
            away_delta=-0.03,
            confidence_delta=0.04,
            rationale=["corrige sesgo local", "revisar causalidad táctica"],
        )


class FailingJudgeProvider:
    async def get_adjustment(
        self,
        judge_role: AgentRole,
        target_role: AgentRole,
        context: MatchContext,
        opinion: object,
    ) -> JudgeAdjustment:
        del judge_role, target_role, context, opinion
        raise RuntimeError("judge llm unavailable")


@pytest.mark.asyncio
async def test_llm_committee_judge_applies_correction_and_generates_audit() -> None:
    context = MatchContext(
        match_id="EPL-ARS-LIV-2026-04-06",
        competition="Premier League",
        season="2025/2026",
        kickoff_utc=datetime.now(UTC),
        home_team="Arsenal",
        away_team="Liverpool",
    )

    base_opinion = await MockPrimaryAgent(AgentRole.TACTICAL_PRIMARY).analyze(context)
    state = BlackboardState(
        opinions={AgentRole.TACTICAL_PRIMARY: base_opinion},
        audits=[],
    )

    judge = LlmCommitteeJudge(
        judge_role=AgentRole.COMMITTEE_JUDGE_A,
        judge_provider=FakeJudgeProvider(),
    )

    evaluated = await judge.evaluate(context, state)
    tactical = evaluated.opinions[AgentRole.TACTICAL_PRIMARY]

    total = tactical.one_x_two.home_win + tactical.one_x_two.draw + tactical.one_x_two.away_win
    assert abs(total - 1.0) <= 0.02
    assert tactical.confidence >= base_opinion.confidence
    assert any("committee_judge_a:" in note for note in tactical.rationale)

    assert evaluated.audits
    assert evaluated.audits[0].corrected is True
    assert evaluated.audits[0].backup_role == AgentRole.COMMITTEE_JUDGE_A.value


@pytest.mark.asyncio
async def test_llm_committee_judge_falls_back_to_original_when_provider_fails() -> None:
    context = MatchContext(
        match_id="UCL-RMA-BAY-2026-04-06",
        competition="Champions League",
        season="2025/2026",
        kickoff_utc=datetime.now(UTC),
        home_team="Real Madrid",
        away_team="Bayern Munich",
    )

    base_opinion = await MockPrimaryAgent(AgentRole.FORM_PRIMARY).analyze(context)
    state = BlackboardState(
        opinions={AgentRole.FORM_PRIMARY: base_opinion},
        audits=[],
    )

    judge = LlmCommitteeJudge(
        judge_role=AgentRole.COMMITTEE_JUDGE_B,
        judge_provider=FailingJudgeProvider(),
    )

    evaluated = await judge.evaluate(context, state)

    assert evaluated.opinions[AgentRole.FORM_PRIMARY] == base_opinion
    assert evaluated.audits == []
