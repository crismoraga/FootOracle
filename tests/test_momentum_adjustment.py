from __future__ import annotations

from datetime import UTC, datetime

from footoracle.analysis.momentum import apply_contextual_momentum_adjustment
from footoracle.contracts import (
    ConsensusDiagnostics,
    MarketProbabilities,
    PredictionOutput,
    ScorelinePrediction,
    TeamProjection,
    ThreeWayProbabilities,
)
from footoracle.data.models import MatchEvidence


def _base_prediction() -> PredictionOutput:
    return PredictionOutput(
        match_id="MOMENTUM-TEST-2026-04-06",
        generated_at=datetime.now(UTC),
        one_x_two=ThreeWayProbabilities(home_win=0.45, draw=0.28, away_win=0.27),
        markets=MarketProbabilities(
            over_2_5_goals=0.55,
            both_teams_to_score=0.58,
            clean_sheet_home=0.32,
            clean_sheet_away=0.26,
        ),
        scoreline=ScorelinePrediction(home_goals=2, away_goals=1),
        home_projection=TeamProjection(
            expected_goals=1.7,
            expected_goals_against=1.1,
            shots_total=13.0,
            shots_on_target=5.0,
            possession_pct=54.0,
            corners=5.3,
            yellow_cards=2.0,
            red_cards=0.1,
        ),
        away_projection=TeamProjection(
            expected_goals=1.1,
            expected_goals_against=1.7,
            shots_total=10.0,
            shots_on_target=3.8,
            possession_pct=46.0,
            corners=4.2,
            yellow_cards=2.3,
            red_cards=0.1,
        ),
        confidence=0.66,
        rationale=["base"],
        diagnostics=ConsensusDiagnostics(
            total_agents=8,
            corrected_agents=1,
            average_confidence=0.66,
        ),
    )


def _favorable_home_evidence() -> MatchEvidence:
    return MatchEvidence(
        provider="mock",
        quality_score=0.9,
        home_form_index=0.84,
        away_form_index=0.52,
        home_injuries_count=1,
        away_injuries_count=5,
    )


def test_momentum_adjustment_increases_home_probability_for_positive_signal() -> None:
    prediction = _base_prediction()
    evidence = _favorable_home_evidence()

    adjusted, shift = apply_contextual_momentum_adjustment(prediction, evidence, max_shift=0.06)

    assert shift > 0.0
    assert adjusted.one_x_two.home_win > prediction.one_x_two.home_win
    assert adjusted.one_x_two.away_win < prediction.one_x_two.away_win
    assert abs(
        adjusted.one_x_two.home_win + adjusted.one_x_two.draw + adjusted.one_x_two.away_win - 1.0
    ) <= 0.02
    assert adjusted.momentum_shift == shift


def test_momentum_adjustment_disabled_by_zero_max_shift() -> None:
    prediction = _base_prediction()
    evidence = _favorable_home_evidence()

    adjusted, shift = apply_contextual_momentum_adjustment(prediction, evidence, max_shift=0.0)

    assert shift == 0.0
    assert adjusted.one_x_two == prediction.one_x_two
