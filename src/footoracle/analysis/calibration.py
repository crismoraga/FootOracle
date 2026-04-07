from __future__ import annotations

from footoracle.contracts import PredictionOutput, ThreeWayProbabilities
from footoracle.data.models import MatchEvidence


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _normalize(home: float, draw: float, away: float) -> ThreeWayProbabilities:
    total = max(home + draw + away, 1e-9)
    return ThreeWayProbabilities(
        home_win=home / total,
        draw=draw / total,
        away_win=away / total,
    )


def apply_bookmaker_calibration(
    prediction: PredictionOutput,
    evidence: MatchEvidence,
    max_weight: float,
) -> tuple[PredictionOutput, float]:
    prior = evidence.bookmaker_prior
    if prior is None or max_weight <= 0:
        return prediction, 0.0

    bounded_max_weight = _clamp(max_weight, 0.0, 0.60)
    dynamic_weight = (
        bounded_max_weight
        * evidence.quality_score
        * (1.0 - prediction.confidence * 0.65)
    )
    weight = _clamp(dynamic_weight, 0.0, bounded_max_weight)
    if weight < 0.01:
        return prediction, 0.0

    model_probs = prediction.one_x_two
    blended = _normalize(
        (1.0 - weight) * model_probs.home_win + weight * prior.home_win,
        (1.0 - weight) * model_probs.draw + weight * prior.draw,
        (1.0 - weight) * model_probs.away_win + weight * prior.away_win,
    )

    rationale = list(prediction.rationale)
    note = f"calibración_bookmaker_aplicada(w={weight:.3f})"
    if note not in rationale and len(rationale) < 12:
        rationale.append(note)

    calibrated = prediction.model_copy(update={"one_x_two": blended, "rationale": rationale})
    return calibrated, weight
