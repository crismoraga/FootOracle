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


def apply_contextual_momentum_adjustment(
    prediction: PredictionOutput,
    evidence: MatchEvidence,
    max_shift: float,
) -> tuple[PredictionOutput, float]:
    """Apply a bounded contextual shift based on form and injuries.

    Positive shift favors home win probability; negative shift favors away win.
    """
    bounded_max_shift = _clamp(max_shift, 0.0, 0.20)
    if bounded_max_shift <= 0.0:
        return prediction, 0.0

    form_delta = evidence.home_form_index - evidence.away_form_index
    injury_delta = (evidence.away_injuries_count - evidence.home_injuries_count) / 25.0

    raw_signal = 0.72 * form_delta + 0.28 * injury_delta
    quality_weight = _clamp(evidence.quality_score, 0.0, 1.0)
    shift = _clamp(
        raw_signal * bounded_max_shift * quality_weight,
        -bounded_max_shift,
        bounded_max_shift,
    )

    if abs(shift) < 0.002:
        return prediction, 0.0

    current = prediction.one_x_two
    adjusted_home = _clamp(current.home_win + shift, 0.02, 0.96)
    adjusted_away = _clamp(current.away_win - shift, 0.02, 0.96)
    adjusted_draw = _clamp(current.draw - abs(shift) * 0.15, 0.02, 0.96)

    adjusted_probs = _normalize(adjusted_home, adjusted_draw, adjusted_away)

    rationale = list(prediction.rationale)
    note = f"momentum_contextual_aplicado(shift={shift:+.3f})"
    if note not in rationale and len(rationale) < 12:
        rationale.append(note)

    adjusted_prediction = prediction.model_copy(
        update={
            "one_x_two": adjusted_probs,
            "rationale": rationale,
            "momentum_shift": shift,
        }
    )
    return adjusted_prediction, shift
