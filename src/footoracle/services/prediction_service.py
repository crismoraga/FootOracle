from __future__ import annotations

import asyncio
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Protocol, runtime_checkable

import structlog
from cachetools import TTLCache

from footoracle.analysis import (
    apply_bookmaker_calibration,
    apply_contextual_momentum_adjustment,
    evaluate_prediction_risk,
)
from footoracle.contracts import (
    ActualOutcome,
    BacktestMatchResult,
    BacktestRequest,
    BacktestResponse,
    BacktestSample,
    BacktestSummary,
    BatchPredictionError,
    BatchPredictionResponse,
    BatchPredictionSummary,
    EvidenceSummary,
    MatchContext,
    PredictionComparisonDelta,
    PredictionComparisonResponse,
    PredictionHistoryExportRequest,
    PredictionHistoryExportResponse,
    PredictionHistoryItem,
    PredictionHistoryResponse,
    PredictionOutput,
    ThreeWayProbabilities,
)
from footoracle.data.service import MatchDataService
from footoracle.evaluation import (
    compute_expected_calibration_error,
    multiclass_brier_score,
    multiclass_log_loss,
    outcome_probability,
    predicted_outcome,
)
from footoracle.logging import get_request_id
from footoracle.observability.telemetry import PredictionTelemetry
from footoracle.orchestration.council import CouncilOrchestrator
from footoracle.persistence import PredictionHistoryRecord, PredictionHistoryStore
from footoracle.settings import Settings

logger = structlog.get_logger(__name__)


@runtime_checkable
class _SupportsAClose(Protocol):
    def aclose(self) -> Any: ...


async def _maybe_aclose(resource: object) -> None:
    if not isinstance(resource, _SupportsAClose):
        return

    result = resource.aclose()
    if asyncio.iscoroutine(result):
        await result


class PredictionService:
    def __init__(
        self,
        orchestrator: CouncilOrchestrator,
        settings: Settings,
        data_service: MatchDataService,
        telemetry: PredictionTelemetry,
    ) -> None:
        self._orchestrator = orchestrator
        self._settings = settings
        self._data_service = data_service
        self._telemetry = telemetry
        self._cache: TTLCache[str, PredictionOutput] = TTLCache(
            maxsize=settings.cache_max_size,
            ttl=settings.cache_ttl_seconds,
        )
        self._cache_lock = asyncio.Lock()
        self._in_flight_predictions: dict[str, asyncio.Task[PredictionOutput]] = {}
        self._audit_lock = asyncio.Lock()
        self._audit_log_enabled = settings.audit_log_enabled
        self._audit_log_path = settings.audit_log_path
        self._history_store: PredictionHistoryStore | None = None
        if settings.prediction_history_enabled and settings.prediction_history_db_path:
            self._history_store = PredictionHistoryStore(
                db_path=settings.prediction_history_db_path,
                export_dir=settings.prediction_history_export_dir,
            )

    async def predict(self, context: MatchContext, force_refresh: bool = False) -> PredictionOutput:
        started_at = perf_counter()
        cache_key = self._build_cache_key(context)

        if not force_refresh:
            cached = self._cache.get(cache_key)
            if cached is not None:
                return await self._return_cached_prediction(
                    context=context,
                    cached_prediction=cached,
                    force_refresh=force_refresh,
                    started_at=started_at,
                )

        owner_task = False
        prediction_task: asyncio.Task[PredictionOutput] | None = None
        try:
            if force_refresh:
                prediction_task = asyncio.create_task(self._compute_enriched_prediction(context))
                owner_task = True
            else:
                async with self._cache_lock:
                    cached_locked = self._cache.get(cache_key)
                    if cached_locked is not None:
                        return await self._return_cached_prediction(
                            context=context,
                            cached_prediction=cached_locked,
                            force_refresh=force_refresh,
                            started_at=started_at,
                        )

                    in_flight = self._in_flight_predictions.get(cache_key)
                    if in_flight is not None:
                        prediction_task = in_flight
                    else:
                        prediction_task = asyncio.create_task(
                            self._compute_enriched_prediction(context)
                        )
                        self._in_flight_predictions[cache_key] = prediction_task
                        owner_task = True

            if prediction_task is None:
                raise RuntimeError("No se pudo inicializar tarea de predicción.")

            enriched = await prediction_task

            if owner_task and not force_refresh:
                async with self._cache_lock:
                    self._cache[cache_key] = enriched

            self._record_success(
                started_at=started_at,
                cache_hit=False,
                match_id=context.match_id,
                prediction=enriched,
                provider=enriched.data_provider,
                fallback_used=enriched.evidence.fallback_used,
                calibration_applied=enriched.calibration_weight > 0,
            )
            response = self._attach_request_id(enriched)
            await self._write_audit_event(
                context=context,
                prediction=response,
                force_refresh=force_refresh,
                cache_hit=False,
                elapsed_ms=(perf_counter() - started_at) * 1000.0,
            )
            await self._write_history_event(
                context=context,
                prediction=response,
                force_refresh=force_refresh,
                cache_hit=False,
            )
            return response
        except Exception as exc:
            elapsed_ms = (perf_counter() - started_at) * 1000.0
            self._telemetry.record_error(
                latency_ms=elapsed_ms,
                error_type=type(exc).__name__,
            )
            raise
        finally:
            if owner_task and not force_refresh:
                async with self._cache_lock:
                    current_task = self._in_flight_predictions.get(cache_key)
                    if prediction_task is not None and current_task is prediction_task:
                        self._in_flight_predictions.pop(cache_key, None)

    async def _return_cached_prediction(
        self,
        *,
        context: MatchContext,
        cached_prediction: PredictionOutput,
        force_refresh: bool,
        started_at: float,
    ) -> PredictionOutput:
        self._record_success(
            started_at=started_at,
            cache_hit=True,
            match_id=context.match_id,
            prediction=cached_prediction,
            provider=cached_prediction.data_provider,
            fallback_used=cached_prediction.evidence.fallback_used,
            calibration_applied=cached_prediction.calibration_weight > 0,
        )

        response = self._attach_request_id(cached_prediction)
        await self._write_audit_event(
            context=context,
            prediction=response,
            force_refresh=force_refresh,
            cache_hit=True,
            elapsed_ms=(perf_counter() - started_at) * 1000.0,
        )
        await self._write_history_event(
            context=context,
            prediction=response,
            force_refresh=force_refresh,
            cache_hit=True,
        )
        return response

    async def list_prediction_history(
        self,
        *,
        limit: int,
        match_id: str | None,
        competition: str | None,
    ) -> PredictionHistoryResponse:
        history_store = self._history_store_or_raise()
        records, total = await history_store.list_records(
            limit=limit,
            match_id=match_id,
            competition=competition,
        )

        items = [self._record_to_history_item(record) for record in records]
        return PredictionHistoryResponse(
            total=total,
            returned=len(items),
            items=items,
        )

    async def compare_latest_predictions(self, *, match_id: str) -> PredictionComparisonResponse:
        history_store = self._history_store_or_raise()
        records, _total = await history_store.list_records(
            limit=2,
            match_id=match_id,
            competition=None,
        )
        if len(records) < 2:
            raise ValueError(
                "Se requieren al menos 2 predicciones históricas del partido para comparar."
            )

        latest_record = records[0]
        previous_record = records[1]
        latest = self._record_to_history_item(latest_record)
        previous = self._record_to_history_item(previous_record)

        return PredictionComparisonResponse(
            match_id=match_id,
            latest=latest,
            previous=previous,
            delta=PredictionComparisonDelta(
                home_win=latest.one_x_two.home_win - previous.one_x_two.home_win,
                draw=latest.one_x_two.draw - previous.one_x_two.draw,
                away_win=latest.one_x_two.away_win - previous.one_x_two.away_win,
                confidence=latest.confidence - previous.confidence,
                uncertainty_score=latest.uncertainty_score - previous.uncertainty_score,
                calibration_weight=latest.calibration_weight - previous.calibration_weight,
                momentum_shift=latest.momentum_shift - previous.momentum_shift,
            ),
        )

    async def export_prediction_history(
        self,
        request: PredictionHistoryExportRequest,
    ) -> PredictionHistoryExportResponse:
        history_store = self._history_store_or_raise()
        artifact = await history_store.export_records(
            export_format=request.export_format,
            limit=request.limit,
            match_id=request.match_id,
            competition=request.competition,
        )
        return PredictionHistoryExportResponse(
            path=artifact.path,
            export_format=artifact.export_format,
            rows=artifact.rows,
            generated_at=artifact.generated_at,
        )

    async def _compute_enriched_prediction(self, context: MatchContext) -> PredictionOutput:
        evidence = await self._data_service.get_evidence(context)
        base_prediction = await self._orchestrator.predict(context)

        calibrated_prediction, calibration_weight = apply_bookmaker_calibration(
            base_prediction,
            evidence,
            self._settings.bookmaker_blend_weight_max,
        )

        if self._settings.form_momentum_enabled:
            adjusted_prediction, momentum_shift = apply_contextual_momentum_adjustment(
                calibrated_prediction,
                evidence,
                self._settings.form_momentum_max_shift,
            )
        else:
            adjusted_prediction, momentum_shift = calibrated_prediction, 0.0

        risk = evaluate_prediction_risk(
            adjusted_prediction,
            evidence,
            self._settings.risk_low_confidence_threshold,
            self._settings.risk_entropy_threshold,
            calibration_weight,
            momentum_shift,
        )

        notes = list(evidence.notes[:10])
        if calibration_weight > 0 and len(notes) < 12:
            notes.append("market_calibration_active")
        if abs(momentum_shift) > 0.01 and len(notes) < 12:
            notes.append(f"momentum_shift={momentum_shift:+.3f}")

        return adjusted_prediction.model_copy(
            update={
                "request_id": None,
                "model_version": self._settings.model_version,
                "data_provider": evidence.provider,
                "calibration_weight": calibration_weight,
                "momentum_shift": momentum_shift,
                "evidence": EvidenceSummary(
                    provider=evidence.provider,
                    quality_score=evidence.quality_score,
                    fallback_used=evidence.fallback_used,
                    bookmaker_prior_used=evidence.bookmaker_prior is not None,
                    notes=notes,
                ),
                "risk": risk,
            }
        )

    async def predict_batch(
        self,
        contexts: list[MatchContext],
        *,
        force_refresh: bool = False,
        concurrency: int | None = None,
    ) -> BatchPredictionResponse:
        if not contexts:
            raise ValueError("contexts no puede estar vacío para evaluación batch.")

        if len(contexts) > self._settings.evaluation_batch_max_size:
            raise ValueError(
                "El lote excede el máximo permitido "
                f"({self._settings.evaluation_batch_max_size})."
            )

        effective_concurrency = max(
            1,
            min(
                concurrency or self._settings.evaluation_batch_concurrency,
                self._settings.evaluation_batch_concurrency,
            ),
        )

        semaphore = asyncio.Semaphore(effective_concurrency)
        prediction_results: dict[int, PredictionOutput] = {}
        error_results: list[BatchPredictionError] = []
        mutation_lock = asyncio.Lock()

        async def run_one(index: int, context: MatchContext) -> None:
            async with semaphore:
                try:
                    prediction = await self.predict(context, force_refresh=force_refresh)
                except Exception as exc:
                    error = BatchPredictionError(
                        index=index,
                        match_id=context.match_id,
                        error_type=type(exc).__name__,
                        message=str(exc) or "Error sin mensaje.",
                    )
                    async with mutation_lock:
                        error_results.append(error)
                else:
                    async with mutation_lock:
                        prediction_results[index] = prediction

        await asyncio.gather(*(run_one(index, context) for index, context in enumerate(contexts)))

        ordered_predictions = [prediction_results[i] for i in sorted(prediction_results)]
        providers = Counter(prediction.data_provider for prediction in ordered_predictions)

        succeeded = len(ordered_predictions)
        failed = len(error_results)
        avg_confidence = (
            sum(prediction.confidence for prediction in ordered_predictions) / succeeded
            if succeeded
            else 0.0
        )
        avg_uncertainty = (
            sum(prediction.risk.uncertainty_score for prediction in ordered_predictions) / succeeded
            if succeeded
            else 0.0
        )
        avg_calibration_weight = (
            sum(prediction.calibration_weight for prediction in ordered_predictions) / succeeded
            if succeeded
            else 0.0
        )

        summary = BatchPredictionSummary(
            total=len(contexts),
            succeeded=succeeded,
            failed=failed,
            avg_confidence=avg_confidence,
            avg_uncertainty=avg_uncertainty,
            avg_calibration_weight=avg_calibration_weight,
            providers=dict(providers),
        )

        ordered_errors = sorted(error_results, key=lambda item: item.index)
        return BatchPredictionResponse(
            summary=summary,
            predictions=ordered_predictions,
            errors=ordered_errors,
        )

    async def backtest(
        self,
        request: BacktestRequest,
    ) -> BacktestResponse:
        samples = request.samples
        if len(samples) > self._settings.evaluation_batch_max_size:
            raise ValueError(
                "El lote de backtest excede el máximo permitido "
                f"({self._settings.evaluation_batch_max_size})."
            )

        effective_concurrency = max(
            1,
            min(
                request.concurrency or self._settings.evaluation_batch_concurrency,
                self._settings.evaluation_batch_concurrency,
            ),
        )

        semaphore = asyncio.Semaphore(effective_concurrency)
        result_map: dict[int, BacktestMatchResult] = {}
        errors: list[BatchPredictionError] = []
        mutation_lock = asyncio.Lock()

        async def run_one(index: int, sample: BacktestSample) -> None:
            async with semaphore:
                try:
                    prediction = await self.predict(
                        sample.context,
                        force_refresh=request.force_refresh,
                    )
                    backtest_result = self._build_backtest_result(
                        index=index,
                        prediction=prediction,
                        actual_outcome=sample.actual_outcome,
                    )
                except Exception as exc:
                    error = BatchPredictionError(
                        index=index,
                        match_id=sample.context.match_id,
                        error_type=type(exc).__name__,
                        message=str(exc) or "Error sin mensaje.",
                    )
                    async with mutation_lock:
                        errors.append(error)
                else:
                    async with mutation_lock:
                        result_map[index] = backtest_result

        await asyncio.gather(*(run_one(index, sample) for index, sample in enumerate(samples)))

        results = [result_map[i] for i in sorted(result_map)]
        sorted_errors = sorted(errors, key=lambda item: item.index)
        summary = self._build_backtest_summary(
            total=len(samples),
            results=results,
            errors=sorted_errors,
        )

        self._telemetry.record_backtest_run(
            total_samples=len(samples),
            succeeded=summary.succeeded,
            failed=summary.failed,
        )

        return BacktestResponse(
            summary=summary,
            results=results,
            errors=sorted_errors,
        )

    def _build_cache_key(self, context: MatchContext) -> str:
        return (
            f"{self._settings.model_version}:{self._settings.data_provider}:"
            f"{context.match_id}:{context.kickoff_utc.isoformat()}"
        )

    def _record_success(
        self,
        *,
        started_at: float,
        cache_hit: bool,
        match_id: str,
        prediction: PredictionOutput,
        provider: str,
        fallback_used: bool,
        calibration_applied: bool,
    ) -> None:
        elapsed_ms = (perf_counter() - started_at) * 1000.0
        self._telemetry.record_success(
            latency_ms=elapsed_ms,
            cache_hit=cache_hit,
            match_id=match_id,
            one_x_two=(
                prediction.one_x_two.home_win,
                prediction.one_x_two.draw,
                prediction.one_x_two.away_win,
            ),
            confidence=prediction.confidence,
            provider=provider,
            fallback_used=fallback_used,
            calibration_applied=calibration_applied,
        )

    def _build_backtest_result(
        self,
        *,
        index: int,
        prediction: PredictionOutput,
        actual_outcome: ActualOutcome,
    ) -> BacktestMatchResult:
        one_x_two = prediction.one_x_two
        predicted = predicted_outcome(one_x_two)
        probability_actual = outcome_probability(one_x_two, actual_outcome)
        return BacktestMatchResult(
            index=index,
            match_id=prediction.match_id,
            provider=prediction.data_provider,
            actual_outcome=actual_outcome,
            predicted_outcome=predicted,
            predicted_probability_actual=probability_actual,
            confidence=prediction.confidence,
            uncertainty_score=prediction.risk.uncertainty_score,
            calibration_weight=prediction.calibration_weight,
            brier_score=multiclass_brier_score(one_x_two, actual_outcome),
            log_loss=multiclass_log_loss(one_x_two, actual_outcome),
            correct=predicted == actual_outcome,
        )

    def _build_backtest_summary(
        self,
        *,
        total: int,
        results: list[BacktestMatchResult],
        errors: list[BatchPredictionError],
    ) -> BacktestSummary:
        succeeded = len(results)
        failed = len(errors)
        if not results:
            return BacktestSummary(
                total=total,
                succeeded=succeeded,
                failed=failed,
                accuracy=0.0,
                avg_brier_score=0.0,
                avg_log_loss=0.0,
                ece=0.0,
                avg_confidence=0.0,
                avg_uncertainty=0.0,
                avg_calibration_weight=0.0,
                providers={},
            )

        accuracy = sum(1.0 for result in results if result.correct) / succeeded
        avg_brier_score = sum(result.brier_score for result in results) / succeeded
        avg_log_loss = sum(result.log_loss for result in results) / succeeded
        avg_confidence = sum(result.confidence for result in results) / succeeded
        avg_uncertainty = sum(result.uncertainty_score for result in results) / succeeded
        avg_calibration_weight = sum(result.calibration_weight for result in results) / succeeded

        confidences = [result.confidence for result in results]
        correctness = [result.correct for result in results]
        ece = compute_expected_calibration_error(confidences, correctness)

        provider_counts = Counter(result.provider for result in results)

        return BacktestSummary(
            total=total,
            succeeded=succeeded,
            failed=failed,
            accuracy=accuracy,
            avg_brier_score=avg_brier_score,
            avg_log_loss=avg_log_loss,
            ece=ece,
            avg_confidence=avg_confidence,
            avg_uncertainty=avg_uncertainty,
            avg_calibration_weight=avg_calibration_weight,
            providers=dict(provider_counts),
        )

    def _attach_request_id(self, prediction: PredictionOutput) -> PredictionOutput:
        request_id = get_request_id()
        if prediction.request_id == request_id:
            return prediction
        return prediction.model_copy(update={"request_id": request_id})

    async def _write_audit_event(
        self,
        *,
        context: MatchContext,
        prediction: PredictionOutput,
        force_refresh: bool,
        cache_hit: bool,
        elapsed_ms: float,
    ) -> None:
        if not self._audit_log_enabled:
            return
        if not self._audit_log_path:
            return

        record = {
            "timestamp": datetime.now(UTC).isoformat(),
            "request_id": prediction.request_id,
            "match_id": context.match_id,
            "competition": context.competition,
            "season": context.season,
            "data_provider": prediction.data_provider,
            "cache_hit": cache_hit,
            "force_refresh": force_refresh,
            "latency_ms": round(max(0.0, elapsed_ms), 3),
            "confidence": prediction.confidence,
            "uncertainty": prediction.risk.uncertainty_score,
            "risk_level": prediction.risk.level,
            "calibration_weight": prediction.calibration_weight,
            "momentum_shift": prediction.momentum_shift,
            "fallback_used": prediction.evidence.fallback_used,
            "one_x_two": {
                "home_win": prediction.one_x_two.home_win,
                "draw": prediction.one_x_two.draw,
                "away_win": prediction.one_x_two.away_win,
            },
        }

        line = json.dumps(record, ensure_ascii=False)
        try:
            await self._append_audit_line(line)
        except Exception as exc:
            logger.warning(
                "audit_log_write_failed",
                error_type=type(exc).__name__,
                error=str(exc),
                path=self._audit_log_path,
            )

    async def _write_history_event(
        self,
        *,
        context: MatchContext,
        prediction: PredictionOutput,
        force_refresh: bool,
        cache_hit: bool,
    ) -> None:
        if self._history_store is None:
            return
        if prediction.request_id is None:
            return

        record = PredictionHistoryRecord(
            request_id=prediction.request_id,
            match_id=context.match_id,
            competition=context.competition,
            season=context.season,
            kickoff_utc=context.kickoff_utc,
            home_team=context.home_team,
            away_team=context.away_team,
            generated_at=prediction.generated_at,
            data_provider=prediction.data_provider,
            confidence=prediction.confidence,
            uncertainty_score=prediction.risk.uncertainty_score,
            risk_level=prediction.risk.level,
            one_x_two_home=prediction.one_x_two.home_win,
            one_x_two_draw=prediction.one_x_two.draw,
            one_x_two_away=prediction.one_x_two.away_win,
            calibration_weight=prediction.calibration_weight,
            momentum_shift=prediction.momentum_shift,
            fallback_used=prediction.evidence.fallback_used,
            cache_hit=cache_hit,
            force_refresh=force_refresh,
        )

        try:
            await self._history_store.append(record)
        except Exception as exc:
            logger.warning(
                "history_store_write_failed",
                error_type=type(exc).__name__,
                error=str(exc),
            )

    def _record_to_history_item(self, record: PredictionHistoryRecord) -> PredictionHistoryItem:
        return PredictionHistoryItem(
            request_id=record.request_id,
            match_id=record.match_id,
            competition=record.competition,
            season=record.season,
            kickoff_utc=record.kickoff_utc,
            home_team=record.home_team,
            away_team=record.away_team,
            generated_at=record.generated_at,
            data_provider=record.data_provider,
            confidence=record.confidence,
            uncertainty_score=record.uncertainty_score,
            risk_level=record.risk_level,
            one_x_two=ThreeWayProbabilities(
                home_win=record.one_x_two_home,
                draw=record.one_x_two_draw,
                away_win=record.one_x_two_away,
            ),
            calibration_weight=record.calibration_weight,
            momentum_shift=record.momentum_shift,
            fallback_used=record.fallback_used,
            cache_hit=record.cache_hit,
            force_refresh=record.force_refresh,
        )

    def _history_store_or_raise(self) -> PredictionHistoryStore:
        if self._history_store is None:
            raise ValueError(
                "El historial de predicciones está deshabilitado. "
                "Activa FOOTORACLE_PREDICTION_HISTORY_ENABLED=true."
            )
        return self._history_store

    async def _append_audit_line(self, line: str) -> None:
        async with self._audit_lock:
            await asyncio.to_thread(self._append_audit_line_sync, line)

    def _append_audit_line_sync(self, line: str) -> None:
        if not self._audit_log_path:
            return
        path = Path(self._audit_log_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as file_handle:
            file_handle.write(f"{line}\n")

    async def aclose(self) -> None:
        await _maybe_aclose(self._data_service)
        await _maybe_aclose(self._orchestrator)
