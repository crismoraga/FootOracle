from __future__ import annotations

from footoracle.contracts import ThreeWayProbabilities
from footoracle.evaluation.metrics import (
    compute_expected_calibration_error,
    multiclass_brier_score,
    multiclass_log_loss,
    outcome_probability,
    predicted_outcome,
)


def test_prediction_metric_functions_return_consistent_values() -> None:
    probabilities = ThreeWayProbabilities(home_win=0.62, draw=0.23, away_win=0.15)

    assert predicted_outcome(probabilities) == "home"
    assert outcome_probability(probabilities, "draw") == probabilities.draw

    brier = multiclass_brier_score(probabilities, "home")
    log_loss = multiclass_log_loss(probabilities, "home")

    assert 0.0 <= brier <= 2.0
    assert log_loss >= 0.0


def test_expected_calibration_error_is_bounded() -> None:
    confidences = [0.9, 0.8, 0.3, 0.4, 0.7]
    correctness = [True, True, False, True, False]

    ece = compute_expected_calibration_error(confidences, correctness, bins=5)

    assert 0.0 <= ece <= 1.0
