from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BookmakerPrior(BaseModel):
    model_config = ConfigDict(extra="forbid")

    home_win: float = Field(ge=0.0, le=1.0)
    draw: float = Field(ge=0.0, le=1.0)
    away_win: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_sum(self) -> BookmakerPrior:
        total = self.home_win + self.draw + self.away_win
        if abs(total - 1.0) > 0.03:
            raise ValueError("BookmakerPrior debe sumar aproximadamente 1.0 (±0.03).")
        return self


class MatchEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=2, max_length=64)
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    quality_score: float = Field(ge=0.0, le=1.0)
    home_form_index: float = Field(ge=0.0, le=1.0)
    away_form_index: float = Field(ge=0.0, le=1.0)

    home_injuries_count: int = Field(ge=0, le=25)
    away_injuries_count: int = Field(ge=0, le=25)

    bookmaker_prior: BookmakerPrior | None = None

    fallback_used: bool = False
    notes: list[str] = Field(default_factory=list, max_length=12)
