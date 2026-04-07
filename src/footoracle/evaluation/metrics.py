from __future__ import annotations

from math import log

from footoracle.contracts import ActualOutcome, ThreeWayProbabilities


def predicted_outcome(probabilities: ThreeWayProbabilities) -> ActualOutcome:
    scored: list[tuple[ActualOutcome, float]] = [
        ("home", probabilities.home_win),
        ("draw", probabilities.draw),
        ("away", probabilities.away_win),
    ]
    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[0][0]


def outcome_probability(
    probabilities: ThreeWayProbabilities,
    outcome: ActualOutcome,
) -> float:
    if outcome == "home":
        return probabilities.home_win
    if outcome == "draw":
        return probabilities.draw
    return probabilities.away_win


def multiclass_brier_score(
    probabilities: ThreeWayProbabilities,
    actual_outcome: ActualOutcome,
) -> float:
    targets = {
        "home": 1.0 if actual_outcome == "home" else 0.0,
        "draw": 1.0 if actual_outcome == "draw" else 0.0,
        "away": 1.0 if actual_outcome == "away" else 0.0,
    }
    return (
        (probabilities.home_win - targets["home"]) ** 2
        + (probabilities.draw - targets["draw"]) ** 2
        + (probabilities.away_win - targets["away"]) ** 2
    )


def multiclass_log_loss(
    probabilities: ThreeWayProbabilities,
    actual_outcome: ActualOutcome,
    epsilon: float = 1e-12,
) -> float:
    probability = max(epsilon, outcome_probability(probabilities, actual_outcome))
    return -log(probability)


def compute_expected_calibration_error(
    confidences: list[float],
    correctness: list[bool],
    bins: int = 10,
) -> float:
    if len(confidences) != len(correctness):
        raise ValueError("confidences y correctness deben tener el mismo tamaño.")
    if not confidences:
        return 0.0
    if bins <= 0:
        raise ValueError("bins debe ser > 0.")

    n = len(confidences)
    ece = 0.0
    for bin_index in range(bins):
        lower = bin_index / bins
        upper = (bin_index + 1) / bins
        bucket = [
            index
            for index, confidence in enumerate(confidences)
            if confidence >= lower
            and (
                confidence < upper
                or (bin_index == bins - 1 and confidence <= upper)
            )
        ]
        if not bucket:
            continue

        avg_confidence = sum(confidences[index] for index in bucket) / len(bucket)
        avg_accuracy = sum(1.0 for index in bucket if correctness[index]) / len(bucket)
        ece += abs(avg_accuracy - avg_confidence) * (len(bucket) / n)

    return ece
