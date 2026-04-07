from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Probability = Annotated[float, Field(ge=0.0, le=1.0)]

_DANGEROUS_TEXT_TOKENS = ("--", "/*", "*/", ";", "\x00")
_SQL_KEYWORD_PATTERN = re.compile(
    r"\b(select|union|drop|insert|update|delete|alter|truncate)\b",
    re.IGNORECASE,
)
_TEAM_NAME_PATTERN = re.compile(r"^[A-Za-zÀ-ÿ0-9 .\-']+$")


class CompetitionInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    name: str = Field(min_length=2, max_length=128)
    country: str = Field(min_length=2, max_length=128)
    season: str = Field(min_length=2, max_length=32)
    logo_url: str | None = None


class MatchFixture(BaseModel):
    model_config = ConfigDict(extra="forbid")

    match_id: str = Field(min_length=3, max_length=64)
    kickoff_utc: datetime
    home_team: str = Field(min_length=2, max_length=128)
    away_team: str = Field(min_length=2, max_length=128)
    status: str = Field(min_length=2, max_length=32)


class MatchContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    match_id: str = Field(min_length=3, max_length=64)
    competition: str = Field(min_length=2, max_length=128)
    season: str = Field(min_length=2, max_length=32)
    kickoff_utc: datetime
    home_team: str = Field(min_length=2, max_length=128)
    away_team: str = Field(min_length=2, max_length=128)

    @field_validator("kickoff_utc")
    @classmethod
    def validate_kickoff_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
            raise ValueError("kickoff_utc debe incluir zona horaria explícita.")

        utc_value = value.astimezone(UTC)
        if utc_value.year < 2000 or utc_value.year > 2100:
            raise ValueError("kickoff_utc fuera de rango permitido (2000-2100).")
        return utc_value

    @field_validator("match_id", "competition", "season")
    @classmethod
    def sanitize_identifier_fields(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        lowered = cleaned.lower()
        if any(token in lowered for token in _DANGEROUS_TEXT_TOKENS):
            raise ValueError("Se detectaron caracteres peligrosos en la entrada.")
        if _SQL_KEYWORD_PATTERN.search(cleaned):
            raise ValueError("Se detectaron patrones no permitidos en la entrada.")
        return cleaned

    @field_validator("home_team", "away_team")
    @classmethod
    def validate_team_name(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if not _TEAM_NAME_PATTERN.fullmatch(cleaned):
            raise ValueError("El nombre del equipo contiene caracteres no permitidos.")
        return cleaned

    @model_validator(mode="after")
    def validate_distinct_teams(self) -> MatchContext:
        if self.home_team.casefold() == self.away_team.casefold():
            raise ValueError("home_team y away_team deben ser distintos.")
        return self


class ThreeWayProbabilities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    home_win: Probability
    draw: Probability
    away_win: Probability

    @model_validator(mode="after")
    def validate_sum(self) -> ThreeWayProbabilities:
        total = self.home_win + self.draw + self.away_win
        if abs(total - 1.0) > 0.02:
            raise ValueError("Las probabilidades 1X2 deben sumar aproximadamente 1.0 (±0.02).")
        return self


class MarketProbabilities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    over_2_5_goals: Probability
    both_teams_to_score: Probability
    clean_sheet_home: Probability
    clean_sheet_away: Probability


class TeamProjection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_goals: float = Field(ge=0.0, le=8.0)
    expected_goals_against: float = Field(ge=0.0, le=8.0)
    shots_total: float = Field(ge=0.0, le=40.0)
    shots_on_target: float = Field(ge=0.0, le=20.0)
    possession_pct: float = Field(ge=0.0, le=100.0)
    corners: float = Field(ge=0.0, le=20.0)
    yellow_cards: float = Field(ge=0.0, le=10.0)
    red_cards: float = Field(ge=0.0, le=3.0)

    @model_validator(mode="after")
    def validate_shots(self) -> TeamProjection:
        if self.shots_on_target > self.shots_total:
            raise ValueError("shots_on_target no puede exceder shots_total.")
        return self


class ScorelinePrediction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    home_goals: int = Field(ge=0, le=10)
    away_goals: int = Field(ge=0, le=10)


class AgentAuditRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str = Field(min_length=3, max_length=64)
    backup_role: str = Field(min_length=3, max_length=64)
    confidence: float = Field(ge=0.0, le=1.0)
    corrected: bool
    correction_reason: str | None = Field(default=None, max_length=300)


class ConsensusDiagnostics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_agents: int = Field(ge=1, le=64)
    corrected_agents: int = Field(ge=0, le=64)
    average_confidence: float = Field(ge=0.0, le=1.0)


class EvidenceSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(default="unknown", min_length=2, max_length=64)
    quality_score: float = Field(default=0.0, ge=0.0, le=1.0)
    fallback_used: bool = False
    bookmaker_prior_used: bool = False
    notes: list[str] = Field(default_factory=list, max_length=12)


class RiskAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal["low", "medium", "high"] = "medium"
    uncertainty_score: float = Field(default=0.5, ge=0.0, le=1.0)
    consensus_entropy: float = Field(default=0.0, ge=0.0, le=1.0)
    flags: list[str] = Field(default_factory=list, max_length=10)


class PredictionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    match_id: str = Field(min_length=3, max_length=64)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    request_id: str | None = Field(default=None, min_length=8, max_length=128)

    one_x_two: ThreeWayProbabilities
    markets: MarketProbabilities
    scoreline: ScorelinePrediction

    home_projection: TeamProjection
    away_projection: TeamProjection

    confidence: float = Field(ge=0.0, le=1.0)
    rationale: list[str] = Field(default_factory=list, max_length=12)

    audit: list[AgentAuditRecord] = Field(default_factory=list, max_length=64)
    diagnostics: ConsensusDiagnostics

    model_version: str = Field(default="0.1.0", min_length=3, max_length=32)
    data_provider: str = Field(default="unknown", min_length=2, max_length=64)
    calibration_weight: float = Field(default=0.0, ge=0.0, le=0.60)
    momentum_shift: float = Field(default=0.0, ge=-0.20, le=0.20)

    evidence: EvidenceSummary = Field(default_factory=EvidenceSummary)
    risk: RiskAssessment = Field(default_factory=RiskAssessment)


class PredictionHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=8, max_length=128)
    match_id: str = Field(min_length=3, max_length=64)
    competition: str = Field(min_length=2, max_length=128)
    season: str = Field(min_length=2, max_length=32)
    kickoff_utc: datetime
    home_team: str = Field(min_length=2, max_length=128)
    away_team: str = Field(min_length=2, max_length=128)
    generated_at: datetime
    data_provider: str = Field(min_length=2, max_length=64)
    confidence: float = Field(ge=0.0, le=1.0)
    uncertainty_score: float = Field(ge=0.0, le=1.0)
    risk_level: Literal["low", "medium", "high"]
    one_x_two: ThreeWayProbabilities
    calibration_weight: float = Field(ge=0.0, le=0.60)
    momentum_shift: float = Field(ge=-0.20, le=0.20)
    fallback_used: bool
    cache_hit: bool
    force_refresh: bool


class PredictionHistoryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    returned: int = Field(ge=0)
    items: list[PredictionHistoryItem] = Field(default_factory=list, max_length=500)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class PredictionComparisonDelta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    home_win: float = Field(ge=-1.0, le=1.0)
    draw: float = Field(ge=-1.0, le=1.0)
    away_win: float = Field(ge=-1.0, le=1.0)
    confidence: float = Field(ge=-1.0, le=1.0)
    uncertainty_score: float = Field(ge=-1.0, le=1.0)
    calibration_weight: float = Field(ge=-0.60, le=0.60)
    momentum_shift: float = Field(ge=-0.40, le=0.40)


class PredictionComparisonResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    match_id: str = Field(min_length=3, max_length=64)
    latest: PredictionHistoryItem
    previous: PredictionHistoryItem
    delta: PredictionComparisonDelta
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class PredictionHistoryExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    export_format: Literal["jsonl", "csv"] = "jsonl"
    limit: int = Field(default=500, ge=1, le=5000)
    match_id: str | None = Field(default=None, min_length=3, max_length=64)
    competition: str | None = Field(default=None, min_length=2, max_length=128)

    @field_validator("match_id", "competition")
    @classmethod
    def sanitize_optional_identifier(cls, value: str | None) -> str | None:
        if value is None:
            return value

        cleaned = " ".join(value.strip().split())
        lowered = cleaned.casefold()
        if any(token in lowered for token in _DANGEROUS_TEXT_TOKENS):
            raise ValueError("Se detectaron caracteres peligrosos en la entrada.")
        if _SQL_KEYWORD_PATTERN.search(cleaned):
            raise ValueError("Se detectaron patrones no permitidos en la entrada.")
        return cleaned


class PredictionHistoryExportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=520)
    export_format: Literal["jsonl", "csv"]
    rows: int = Field(ge=0)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class PredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context: MatchContext


class BatchPredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contexts: list[MatchContext] = Field(min_length=1, max_length=128)
    force_refresh: bool = False
    concurrency: int | None = Field(default=None, ge=1, le=32)


class BatchPredictionError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=0)
    match_id: str = Field(min_length=3, max_length=64)
    error_type: str = Field(min_length=3, max_length=64)
    message: str = Field(min_length=1, max_length=300)


class BatchPredictionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    succeeded: int = Field(ge=0)
    failed: int = Field(ge=0)
    avg_confidence: float = Field(ge=0.0, le=1.0)
    avg_uncertainty: float = Field(ge=0.0, le=1.0)
    avg_calibration_weight: float = Field(ge=0.0, le=0.60)
    providers: dict[str, int] = Field(default_factory=dict)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class BatchPredictionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: BatchPredictionSummary
    predictions: list[PredictionOutput] = Field(default_factory=list, max_length=128)
    errors: list[BatchPredictionError] = Field(default_factory=list, max_length=128)


ActualOutcome = Literal["home", "draw", "away"]


class BacktestSample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context: MatchContext
    actual_outcome: ActualOutcome


class BacktestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    samples: list[BacktestSample] = Field(min_length=1, max_length=128)
    force_refresh: bool = False
    concurrency: int | None = Field(default=None, ge=1, le=32)


class BacktestMatchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=0)
    match_id: str = Field(min_length=3, max_length=64)
    provider: str = Field(min_length=2, max_length=64)
    actual_outcome: ActualOutcome
    predicted_outcome: ActualOutcome
    predicted_probability_actual: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    uncertainty_score: float = Field(ge=0.0, le=1.0)
    calibration_weight: float = Field(ge=0.0, le=0.60)
    brier_score: float = Field(ge=0.0, le=2.0)
    log_loss: float = Field(ge=0.0)
    correct: bool


class BacktestSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    succeeded: int = Field(ge=0)
    failed: int = Field(ge=0)
    accuracy: float = Field(ge=0.0, le=1.0)
    avg_brier_score: float = Field(ge=0.0, le=2.0)
    avg_log_loss: float = Field(ge=0.0)
    ece: float = Field(ge=0.0, le=1.0)
    avg_confidence: float = Field(ge=0.0, le=1.0)
    avg_uncertainty: float = Field(ge=0.0, le=1.0)
    avg_calibration_weight: float = Field(ge=0.0, le=0.60)
    providers: dict[str, int] = Field(default_factory=dict)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class BacktestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: BacktestSummary
    results: list[BacktestMatchResult] = Field(default_factory=list, max_length=128)
    errors: list[BatchPredictionError] = Field(default_factory=list, max_length=128)


class BenchmarkRunConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=64)
    settings: dict[str, str | bool | int | float] = Field(default_factory=dict)


class BenchmarkConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset: str = Field(min_length=1, max_length=260)
    input_format: Literal["json", "csv"] | None = None
    output_dir: str | None = Field(default=None, max_length=260)
    concurrency: int | None = Field(default=None, ge=1, le=32)
    force_refresh: bool = False
    runs: list[BenchmarkRunConfig] = Field(min_length=1, max_length=64)


class BenchmarkRunResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    summary: BacktestSummary


class BenchmarkReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config: BenchmarkConfig
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    results: list[BenchmarkRunResult] = Field(default_factory=list)
