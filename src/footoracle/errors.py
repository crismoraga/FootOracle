from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ApiErrorCode(StrEnum):
    INVALID_REQUEST = "invalid_request"
    DATA_PROVIDER_UNAVAILABLE = "data_provider_unavailable"
    INTERNAL_ERROR = "internal_error"


class ApiErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error_code: ApiErrorCode
    message: str = Field(min_length=3, max_length=300)
    request_id: str = Field(min_length=8, max_length=128)
    details: dict[str, Any] | list[dict[str, Any]] | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


def build_api_error(
    *,
    error_code: ApiErrorCode,
    message: str,
    request_id: str,
    details: dict[str, Any] | list[dict[str, Any]] | None = None,
) -> ApiErrorResponse:
    return ApiErrorResponse(
        error_code=error_code,
        message=message,
        request_id=request_id,
        details=details,
    )
