from __future__ import annotations

from math import log

from footoracle.contracts import PredictionOutput, RiskAssessment
from footoracle.data.models import MatchEvidence


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _entropy_normalized(home: float, draw: float, away: float) -> float:
    probs = [max(home, 1e-12), max(draw, 1e-12), max(away, 1e-12)]
    entropy = -sum(prob * log(prob) for prob in probs)
    return entropy / log(3.0)


def evaluate_prediction_risk(
    prediction: PredictionOutput,
    evidence: MatchEvidence,
    low_confidence_threshold: float,
    entropy_threshold: float,
    calibration_weight: float,
    momentum_shift: float = 0.0,
) -> RiskAssessment:
    entropy = _entropy_normalized(
        prediction.one_x_two.home_win,
        prediction.one_x_two.draw,
        prediction.one_x_two.away_win,
    )

    diagnostics = prediction.diagnostics
    corrected_ratio = diagnostics.corrected_agents / diagnostics.total_agents

    flags: list[str] = []
    if prediction.confidence < low_confidence_threshold:
        flags.append("low_confidence")
    if entropy > entropy_threshold:
        flags.append("high_entropy_distribution")
    if corrected_ratio >= 0.45:
        flags.append("high_backup_correction_ratio")
    if evidence.quality_score < 0.5:
        flags.append("low_data_quality")
    if evidence.fallback_used:
        flags.append("data_fallback_active")
    if calibration_weight >= 0.20:
        flags.append("strong_bookmaker_calibration")
    if abs(momentum_shift) >= 0.05:
        flags.append("strong_contextual_momentum")

    uncertainty = _clamp(
        0.45 * entropy
        + 0.30 * (1.0 - prediction.confidence)
        + 0.20 * corrected_ratio
        + 0.05 * (1.0 - evidence.quality_score),
        0.0,
        1.0,
    )

    if uncertainty < 0.35:
        level = "low"
    elif uncertainty < 0.65:
        level = "medium"
    else:
        level = "high"

    return RiskAssessment(
        level=level,
        uncertainty_score=uncertainty,
        consensus_entropy=entropy,
        flags=flags[:10],
    )
