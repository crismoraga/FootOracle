from __future__ import annotations

from collections import OrderedDict, deque
from datetime import UTC, datetime
from math import floor, sqrt
from threading import Lock

from pydantic import BaseModel, ConfigDict, Field


class TelemetrySnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requests_total: int = Field(ge=0)
    cache_hits: int = Field(ge=0)
    cache_misses: int = Field(ge=0)
    errors_total: int = Field(ge=0)

    cache_hit_rate: float = Field(ge=0.0, le=1.0)
    avg_latency_ms: float = Field(ge=0.0)
    p95_latency_ms: float = Field(ge=0.0)
    p99_latency_ms: float = Field(ge=0.0)
    error_rate: float = Field(ge=0.0, le=1.0)
    fallback_rate: float = Field(ge=0.0, le=1.0)
    drift_avg_window: float = Field(ge=0.0, le=1.0)
    drift_p95_window: float = Field(ge=0.0, le=1.0)
    confidence_avg_window: float = Field(ge=0.0, le=1.0)
    confidence_stddev_window: float = Field(ge=0.0)
    stability_window_size: int = Field(ge=0)
    backtest_runs_total: int = Field(ge=0)
    backtest_samples_total: int = Field(ge=0)
    backtest_succeeded_total: int = Field(ge=0)
    backtest_failed_total: int = Field(ge=0)

    calibration_applied_total: int = Field(ge=0)
    fallback_used_total: int = Field(ge=0)

    provider_usage: dict[str, int] = Field(default_factory=dict)

    last_error_type: str | None = None
    updated_at: datetime


class TelemetrySLO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(min_length=2, max_length=32)
    p95_latency_ms: float = Field(ge=0.0)
    p99_latency_ms: float = Field(ge=0.0)
    error_rate: float = Field(ge=0.0, le=1.0)
    cache_hit_rate: float = Field(ge=0.0, le=1.0)
    fallback_rate: float = Field(ge=0.0, le=1.0)
    requests_total: int = Field(ge=0)
    updated_at: datetime


class PredictionTelemetry:
    def __init__(self) -> None:
        self._lock = Lock()
        self._requests_total = 0
        self._cache_hits = 0
        self._cache_misses = 0
        self._errors_total = 0
        self._latency_total_ms = 0.0
        self._calibration_applied_total = 0
        self._fallback_used_total = 0
        self._provider_usage: dict[str, int] = {}
        self._last_error_type: str | None = None
        self._latency_history_ms: deque[float] = deque(maxlen=4096)
        self._confidence_history: deque[float] = deque(maxlen=4096)
        self._drift_history: deque[float] = deque(maxlen=4096)
        self._max_recent_matches = 4096
        self._last_match_probabilities: OrderedDict[str, tuple[float, float, float]] = OrderedDict()
        self._backtest_runs_total = 0
        self._backtest_samples_total = 0
        self._backtest_succeeded_total = 0
        self._backtest_failed_total = 0
        self._updated_at = datetime.now(UTC)

    @staticmethod
    def _percentile(values: list[float], percentile: float) -> float:
        if not values:
            return 0.0

        rank = (len(values) - 1) * percentile
        lower: int = floor(rank)
        upper: int = min(lower + 1, len(values) - 1)
        if lower == upper:
            return values[lower]
        weight = rank - lower
        return values[lower] + (values[upper] - values[lower]) * weight

    @staticmethod
    def _stddev(values: list[float]) -> float:
        if len(values) <= 1:
            return 0.0
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        return sqrt(variance)

    @staticmethod
    def _probability_drift(
        previous: tuple[float, float, float],
        current: tuple[float, float, float],
    ) -> float:
        return min(
            1.0,
            0.5
            * (
                abs(current[0] - previous[0])
                + abs(current[1] - previous[1])
                + abs(current[2] - previous[2])
            ),
        )

    def _record_drift(
        self,
        *,
        match_id: str,
        one_x_two: tuple[float, float, float],
    ) -> None:
        previous = self._last_match_probabilities.get(match_id)
        if previous is not None:
            self._drift_history.append(self._probability_drift(previous, one_x_two))

        self._last_match_probabilities[match_id] = one_x_two
        self._last_match_probabilities.move_to_end(match_id)
        while len(self._last_match_probabilities) > self._max_recent_matches:
            self._last_match_probabilities.popitem(last=False)

    def record_success(
        self,
        *,
        latency_ms: float,
        cache_hit: bool,
        provider: str,
        fallback_used: bool,
        calibration_applied: bool,
        match_id: str | None = None,
        one_x_two: tuple[float, float, float] | None = None,
        confidence: float | None = None,
    ) -> None:
        with self._lock:
            self._requests_total += 1
            bounded_latency = max(0.0, latency_ms)
            self._latency_total_ms += bounded_latency
            self._latency_history_ms.append(bounded_latency)

            if confidence is not None:
                self._confidence_history.append(max(0.0, min(1.0, confidence)))
            if match_id is not None and one_x_two is not None:
                self._record_drift(match_id=match_id, one_x_two=one_x_two)

            if cache_hit:
                self._cache_hits += 1
            else:
                self._cache_misses += 1

            if calibration_applied:
                self._calibration_applied_total += 1
            if fallback_used:
                self._fallback_used_total += 1

            self._provider_usage[provider] = self._provider_usage.get(provider, 0) + 1
            self._updated_at = datetime.now(UTC)

    def record_error(self, *, latency_ms: float, error_type: str) -> None:
        with self._lock:
            self._requests_total += 1
            self._errors_total += 1
            bounded_latency = max(0.0, latency_ms)
            self._latency_total_ms += bounded_latency
            self._latency_history_ms.append(bounded_latency)
            self._last_error_type = error_type
            self._updated_at = datetime.now(UTC)

    def record_backtest_run(self, *, total_samples: int, succeeded: int, failed: int) -> None:
        with self._lock:
            self._backtest_runs_total += 1
            self._backtest_samples_total += max(0, total_samples)
            self._backtest_succeeded_total += max(0, succeeded)
            self._backtest_failed_total += max(0, failed)
            self._updated_at = datetime.now(UTC)

    def snapshot(self) -> TelemetrySnapshot:
        with self._lock:
            cache_total = self._cache_hits + self._cache_misses
            cache_hit_rate = self._cache_hits / cache_total if cache_total else 0.0
            avg_latency_ms = (
                self._latency_total_ms / self._requests_total
                if self._requests_total
                else 0.0
            )
            sorted_latencies = sorted(self._latency_history_ms)
            sorted_drifts = sorted(self._drift_history)
            confidences = list(self._confidence_history)
            p95_latency_ms = self._percentile(sorted_latencies, 0.95)
            p99_latency_ms = self._percentile(sorted_latencies, 0.99)
            error_rate = self._errors_total / self._requests_total if self._requests_total else 0.0
            fallback_rate = (
                self._fallback_used_total / self._requests_total
                if self._requests_total
                else 0.0
            )
            drift_avg_window = (
                sum(self._drift_history) / len(self._drift_history)
                if self._drift_history
                else 0.0
            )

            confidence_avg_window = sum(confidences) / len(confidences) if confidences else 0.0
            confidence_stddev_window = self._stddev(confidences)
            drift_p95_window = self._percentile(sorted_drifts, 0.95)

            return TelemetrySnapshot(
                requests_total=self._requests_total,
                cache_hits=self._cache_hits,
                cache_misses=self._cache_misses,
                errors_total=self._errors_total,
                cache_hit_rate=cache_hit_rate,
                avg_latency_ms=avg_latency_ms,
                p95_latency_ms=p95_latency_ms,
                p99_latency_ms=p99_latency_ms,
                error_rate=error_rate,
                fallback_rate=fallback_rate,
                drift_avg_window=drift_avg_window,
                drift_p95_window=drift_p95_window,
                confidence_avg_window=confidence_avg_window,
                confidence_stddev_window=confidence_stddev_window,
                stability_window_size=len(confidences),
                backtest_runs_total=self._backtest_runs_total,
                backtest_samples_total=self._backtest_samples_total,
                backtest_succeeded_total=self._backtest_succeeded_total,
                backtest_failed_total=self._backtest_failed_total,
                calibration_applied_total=self._calibration_applied_total,
                fallback_used_total=self._fallback_used_total,
                provider_usage=dict(self._provider_usage),
                last_error_type=self._last_error_type,
                updated_at=self._updated_at,
            )

    def slo_snapshot(
        self,
        *,
        p95_latency_budget_ms: float = 1500.0,
        error_rate_budget: float = 0.02,
    ) -> TelemetrySLO:
        snapshot = self.snapshot()
        status = (
            "healthy"
            if snapshot.p95_latency_ms <= p95_latency_budget_ms
            and snapshot.error_rate <= error_rate_budget
            else "degraded"
        )
        return TelemetrySLO(
            status=status,
            p95_latency_ms=snapshot.p95_latency_ms,
            p99_latency_ms=snapshot.p99_latency_ms,
            error_rate=snapshot.error_rate,
            cache_hit_rate=snapshot.cache_hit_rate,
            fallback_rate=snapshot.fallback_rate,
            requests_total=snapshot.requests_total,
            updated_at=snapshot.updated_at,
        )
