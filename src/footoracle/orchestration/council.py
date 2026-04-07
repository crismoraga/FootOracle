from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable

import structlog
from pydantic import BaseModel, ConfigDict, Field

from footoracle.agents.roles import AgentRole, judge_roles, primary_roles
from footoracle.contracts import (
    AgentAuditRecord,
    ConsensusDiagnostics,
    MarketProbabilities,
    MatchContext,
    PredictionOutput,
    ScorelinePrediction,
    TeamProjection,
    ThreeWayProbabilities,
)

logger = structlog.get_logger(__name__)


@runtime_checkable
class _SupportsAClose(Protocol):
    def aclose(self) -> Any: ...


@runtime_checkable
class _HasJudgeRole(Protocol):
    _judge_role: AgentRole


async def _maybe_aclose(resource: object) -> None:
    if not isinstance(resource, _SupportsAClose):
        return

    result = resource.aclose()
    if asyncio.iscoroutine(result):
        await result


def _judge_role_name(judge: object) -> str:
    if isinstance(judge, _HasJudgeRole):
        return judge._judge_role.value
    return "unknown"


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _normalize_three_way(home: float, draw: float, away: float) -> ThreeWayProbabilities:
    total = max(home + draw + away, 1e-9)
    return ThreeWayProbabilities(home_win=home / total, draw=draw / total, away_win=away / total)


class AgentOpinion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: AgentRole
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: list[str] = Field(default_factory=list, max_length=8)

    one_x_two: ThreeWayProbabilities
    markets: MarketProbabilities
    home_projection: TeamProjection
    away_projection: TeamProjection
    scoreline: ScorelinePrediction


class BlackboardState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opinions: dict[AgentRole, AgentOpinion]
    audits: list[AgentAuditRecord]


class PrimaryCouncilAgent(Protocol):
    async def analyze(self, context: MatchContext) -> AgentOpinion: ...


class JudgeCouncilAgent(Protocol):
    async def evaluate(
        self,
        context: MatchContext,
        state: BlackboardState,
    ) -> BlackboardState: ...


class MockPrimaryAgent:
    def __init__(self, role: AgentRole) -> None:
        self._role = role

    async def analyze(self, context: MatchContext) -> AgentOpinion:
        await asyncio.sleep(0)

        seed_source = (
            f"{self._role.value}:{context.match_id}:{context.home_team}:{context.away_team}"
        )
        seed = int(hashlib.sha256(seed_source.encode()).hexdigest()[:12], 16)

        home_raw = 0.25 + ((seed & 0xFF) / 255.0) * 0.45
        draw_raw = 0.15 + (((seed >> 8) & 0x7F) / 127.0) * 0.20
        away_raw = 0.20 + (((seed >> 15) & 0xFF) / 255.0) * 0.35
        one_x_two = _normalize_three_way(home_raw, draw_raw, away_raw)

        home_xg = _clamp(0.7 + one_x_two.home_win * 2.0, 0.1, 4.0)
        away_xg = _clamp(0.7 + one_x_two.away_win * 2.0, 0.1, 4.0)

        home_shots = _clamp(home_xg * 5.5, 2.0, 28.0)
        away_shots = _clamp(away_xg * 5.5, 2.0, 28.0)

        confidence = _clamp(0.55 + (((seed >> 23) & 0xFF) / 255.0) * 0.35, 0.51, 0.92)

        return AgentOpinion(
            role=self._role,
            confidence=confidence,
            rationale=[
                f"{self._role.value}: ajuste de forma reciente",
                f"{self._role.value}: señales tácticas y contexto",
            ],
            one_x_two=one_x_two,
            markets=MarketProbabilities(
                over_2_5_goals=_clamp((home_xg + away_xg) / 3.6, 0.05, 0.95),
                both_teams_to_score=_clamp((home_xg * away_xg) / 3.5, 0.05, 0.95),
                clean_sheet_home=_clamp(1.0 - away_xg / 2.8, 0.05, 0.95),
                clean_sheet_away=_clamp(1.0 - home_xg / 2.8, 0.05, 0.95),
            ),
            home_projection=TeamProjection(
                expected_goals=home_xg,
                expected_goals_against=away_xg,
                shots_total=home_shots,
                shots_on_target=_clamp(home_shots * 0.34, 1.0, home_shots),
                possession_pct=_clamp(
                    45.0 + (one_x_two.home_win - one_x_two.away_win) * 25.0,
                    20.0,
                    80.0,
                ),
                corners=_clamp(home_shots * 0.22, 1.0, 12.0),
                yellow_cards=_clamp(1.2 + draw_raw * 2.0, 0.5, 6.0),
                red_cards=_clamp(draw_raw * 0.15, 0.0, 1.5),
            ),
            away_projection=TeamProjection(
                expected_goals=away_xg,
                expected_goals_against=home_xg,
                shots_total=away_shots,
                shots_on_target=_clamp(away_shots * 0.34, 1.0, away_shots),
                possession_pct=_clamp(
                    55.0 - (one_x_two.home_win - one_x_two.away_win) * 25.0,
                    20.0,
                    80.0,
                ),
                corners=_clamp(away_shots * 0.22, 1.0, 12.0),
                yellow_cards=_clamp(1.2 + draw_raw * 2.0, 0.5, 6.0),
                red_cards=_clamp(draw_raw * 0.15, 0.0, 1.5),
            ),
            scoreline=ScorelinePrediction(
                home_goals=round(home_xg),
                away_goals=round(away_xg),
            ),
        )


class MockCommitteeJudge:
    def __init__(self, judge_role: AgentRole) -> None:
        self._judge_role = judge_role

    async def evaluate(
        self,
        context: MatchContext,
        state: BlackboardState,
    ) -> BlackboardState:
        del context
        updated_opinions = {}
        new_audits = list(state.audits)

        for role, opinion in state.opinions.items():
            corrected = False
            reasons: list[str] = []

            one_x_two = opinion.one_x_two
            total = one_x_two.home_win + one_x_two.draw + one_x_two.away_win
            if abs(total - 1.0) > 0.01:
                one_x_two = _normalize_three_way(
                    one_x_two.home_win,
                    one_x_two.draw,
                    one_x_two.away_win,
                )
                corrected = True
                reasons.append("normalización probabilística")

            confidence = opinion.confidence
            if confidence < 0.45:
                confidence = 0.45
                corrected = True
                reasons.append("confidence floor")

            rationale = opinion.rationale
            if not rationale:
                rationale = [
                    f"{role.value}: validación defensiva aplicada por {self._judge_role.value}"
                ]
                corrected = True
                reasons.append("rationale vacío")

            home_projection = opinion.home_projection
            away_projection = opinion.away_projection

            if home_projection.shots_on_target > home_projection.shots_total:
                home_projection = home_projection.model_copy(
                    update={"shots_on_target": home_projection.shots_total}
                )
                corrected = True
                reasons.append("shots_home incoherente")

            if away_projection.shots_on_target > away_projection.shots_total:
                away_projection = away_projection.model_copy(
                    update={"shots_on_target": away_projection.shots_total}
                )
                corrected = True
                reasons.append("shots_away incoherente")

            if corrected:
                updated_opinions[role] = opinion.model_copy(
                    update={
                        "one_x_two": one_x_two,
                        "confidence": confidence,
                        "rationale": rationale,
                        "home_projection": home_projection,
                        "away_projection": away_projection,
                    }
                )
                reason_text = ", ".join(reasons)
                new_audits.append(
                    AgentAuditRecord(
                        role=role.value,
                        backup_role=self._judge_role.value,
                        confidence=confidence,
                        corrected=True,
                        correction_reason=reason_text,
                    )
                )
            else:
                updated_opinions[role] = opinion

        return BlackboardState(
            opinions=updated_opinions,
            audits=new_audits,
        )


class CouncilOrchestrator:
    def __init__(
        self,
        primary_agents: dict[AgentRole, PrimaryCouncilAgent] | None = None,
        judges: list[JudgeCouncilAgent] | None = None,
        timeout_seconds: float = 12.0,
    ) -> None:
        self._timeout_seconds = timeout_seconds
        self._primary_agents = primary_agents or {
            role: MockPrimaryAgent(role) for role in primary_roles()
        }
        self._judges = judges or [MockCommitteeJudge(role) for role in judge_roles()]

    async def predict(self, context: MatchContext) -> PredictionOutput:
        tasks = [
            asyncio.wait_for(
                self._primary_agents[role].analyze(context),
                timeout=self._timeout_seconds,
            )
            for role in primary_roles()
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)
        opinions_list: list[AgentOpinion] = []
        for i, role in enumerate(primary_roles()):
            res = results[i]
            if isinstance(res, BaseException):
                opinions_list.append(self._neutral_opinion(role))
            else:
                opinions_list.append(res)

        state = BlackboardState(
            opinions={op.role: op for op in opinions_list},
            audits=[],
        )

        for judge in self._judges:
            try:
                state = await asyncio.wait_for(
                    judge.evaluate(context, state),
                    timeout=self._timeout_seconds,
                )
            except Exception as exc:
                logger.warning(
                    "judge_evaluation_failed",
                    judge_role=_judge_role_name(judge),
                    error_type=type(exc).__name__,
                )

        final_opinions = list(state.opinions.values())
        corrected_roles = {audit.role for audit in state.audits if audit.corrected}

        for role, op in state.opinions.items():
            if role.value not in corrected_roles:
                state.audits.append(
                    AgentAuditRecord(
                        role=role.value,
                        backup_role="committee",
                        confidence=op.confidence,
                        corrected=False,
                    )
                )

        aggregated = self._aggregate(final_opinions)
        corrected_agents = len(corrected_roles)
        average_confidence = sum(op.confidence for op in final_opinions) / (
            len(final_opinions) or 1
        )

        return PredictionOutput(
            match_id=context.match_id,
            one_x_two=aggregated.one_x_two,
            markets=aggregated.markets,
            scoreline=aggregated.scoreline,
            home_projection=aggregated.home_projection,
            away_projection=aggregated.away_projection,
            confidence=aggregated.confidence,
            rationale=aggregated.rationale,
            audit=state.audits,
            diagnostics=ConsensusDiagnostics(
                total_agents=len(final_opinions),
                corrected_agents=corrected_agents,
                average_confidence=average_confidence,
            ),
        )

    def _aggregate(self, opinions: list[AgentOpinion]) -> AgentOpinion:
        weighted_opinions = [
            (
                opinion,
                max(opinion.confidence, 0.01) * self._consensus_weight(opinion),
            )
            for opinion in opinions
        ]

        def w(value_getter: Callable[[AgentOpinion], float]) -> float:
            points = [
                (value_getter(opinion), weight)
                for opinion, weight in weighted_opinions
            ]

            if len(points) >= 6:
                ordered = sorted(points, key=lambda item: item[0])
                points = ordered[1:-1]

            total_weight = sum(weight for _, weight in points)
            if total_weight <= 1e-9:
                return sum(value for value, _ in points) / max(len(points), 1)

            weighted_sum = sum(value * weight for value, weight in points)
            return weighted_sum / total_weight

        one_x_two = _normalize_three_way(
            w(lambda opinion: opinion.one_x_two.home_win),
            w(lambda opinion: opinion.one_x_two.draw),
            w(lambda opinion: opinion.one_x_two.away_win),
        )

        home_xg = _clamp(w(lambda opinion: opinion.home_projection.expected_goals), 0.0, 8.0)
        away_xg = _clamp(w(lambda opinion: opinion.away_projection.expected_goals), 0.0, 8.0)

        rationale: list[str] = []
        for opinion in sorted(opinions, key=lambda item: item.confidence, reverse=True):
            for note in opinion.rationale:
                if note not in rationale:
                    rationale.append(note)
                if len(rationale) >= 8:
                    break
            if len(rationale) >= 8:
                break

        return AgentOpinion(
            role=AgentRole.TACTICAL_PRIMARY,
            confidence=_clamp(w(lambda opinion: opinion.confidence), 0.0, 1.0),
            rationale=rationale,
            one_x_two=one_x_two,
            markets=MarketProbabilities(
                over_2_5_goals=_clamp(
                    w(lambda opinion: opinion.markets.over_2_5_goals),
                    0.0,
                    1.0,
                ),
                both_teams_to_score=_clamp(
                    w(lambda opinion: opinion.markets.both_teams_to_score),
                    0.0,
                    1.0,
                ),
                clean_sheet_home=_clamp(
                    w(lambda opinion: opinion.markets.clean_sheet_home), 0.0, 1.0
                ),
                clean_sheet_away=_clamp(
                    w(lambda opinion: opinion.markets.clean_sheet_away), 0.0, 1.0
                ),
            ),
            scoreline=ScorelinePrediction(
                home_goals=round(home_xg),
                away_goals=round(away_xg),
            ),
            home_projection=TeamProjection(
                expected_goals=home_xg,
                expected_goals_against=away_xg,
                shots_total=_clamp(
                    w(lambda opinion: opinion.home_projection.shots_total), 0.0, 40.0
                ),
                shots_on_target=_clamp(
                    w(lambda opinion: opinion.home_projection.shots_on_target),
                    0.0,
                    20.0,
                ),
                possession_pct=_clamp(
                    w(lambda opinion: opinion.home_projection.possession_pct),
                    0.0,
                    100.0,
                ),
                corners=_clamp(w(lambda opinion: opinion.home_projection.corners), 0.0, 20.0),
                yellow_cards=_clamp(
                    w(lambda opinion: opinion.home_projection.yellow_cards), 0.0, 10.0
                ),
                red_cards=_clamp(w(lambda opinion: opinion.home_projection.red_cards), 0.0, 3.0),
            ),
            away_projection=TeamProjection(
                expected_goals=away_xg,
                expected_goals_against=home_xg,
                shots_total=_clamp(
                    w(lambda opinion: opinion.away_projection.shots_total), 0.0, 40.0
                ),
                shots_on_target=_clamp(
                    w(lambda opinion: opinion.away_projection.shots_on_target),
                    0.0,
                    20.0,
                ),
                possession_pct=_clamp(
                    w(lambda opinion: opinion.away_projection.possession_pct),
                    0.0,
                    100.0,
                ),
                corners=_clamp(w(lambda opinion: opinion.away_projection.corners), 0.0, 20.0),
                yellow_cards=_clamp(
                    w(lambda opinion: opinion.away_projection.yellow_cards), 0.0, 10.0
                ),
                red_cards=_clamp(w(lambda opinion: opinion.away_projection.red_cards), 0.0, 3.0),
            ),
        )

    def _consensus_weight(self, opinion: AgentOpinion) -> float:
        probability_balance = opinion.one_x_two.home_win - opinion.one_x_two.away_win
        xg_balance = _clamp(
            (opinion.home_projection.expected_goals - opinion.away_projection.expected_goals) / 4.0,
            -1.0,
            1.0,
        )
        score_balance = _clamp(
            (opinion.scoreline.home_goals - opinion.scoreline.away_goals) / 4.0,
            -1.0,
            1.0,
        )

        balance_penalty = (
            abs(probability_balance - xg_balance) * 0.55
            + abs(probability_balance - score_balance) * 0.35
        )

        projection_penalty = 0.0
        if opinion.home_projection.shots_on_target > opinion.home_projection.shots_total:
            projection_penalty += 0.10
        if opinion.away_projection.shots_on_target > opinion.away_projection.shots_total:
            projection_penalty += 0.10

        penalty = _clamp(balance_penalty + projection_penalty, 0.0, 0.45)
        return _clamp(1.0 - penalty, 0.55, 1.15)

    def _neutral_opinion(self, role: AgentRole) -> AgentOpinion:
        return AgentOpinion(
            role=role,
            confidence=0.45,
            rationale=[f"{role.value}: fallback neutral por fallo de ejecución primaria"],
            one_x_two=ThreeWayProbabilities(home_win=0.34, draw=0.32, away_win=0.34),
            markets=MarketProbabilities(
                over_2_5_goals=0.50,
                both_teams_to_score=0.50,
                clean_sheet_home=0.35,
                clean_sheet_away=0.35,
            ),
            scoreline=ScorelinePrediction(home_goals=1, away_goals=1),
            home_projection=TeamProjection(
                expected_goals=1.35,
                expected_goals_against=1.20,
                shots_total=11.0,
                shots_on_target=4.0,
                possession_pct=50.0,
                corners=4.5,
                yellow_cards=2.0,
                red_cards=0.08,
            ),
            away_projection=TeamProjection(
                expected_goals=1.20,
                expected_goals_against=1.35,
                shots_total=10.0,
                shots_on_target=3.8,
                possession_pct=50.0,
                corners=4.1,
                yellow_cards=2.1,
                red_cards=0.08,
            ),
        )

    async def aclose(self) -> None:
        for agent in self._primary_agents.values():
            await _maybe_aclose(agent)
        for judge in self._judges:
            await _maybe_aclose(judge)
