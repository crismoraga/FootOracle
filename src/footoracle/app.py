from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import uuid4

import httpx
import structlog
from fastapi import FastAPI, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from footoracle.agents.factory import build_judges, build_primary_agents
from footoracle.contracts import (
    BacktestRequest,
    BacktestResponse,
    BatchPredictionRequest,
    BatchPredictionResponse,
    CompetitionInfo,
    MatchFixture,
    PredictionComparisonResponse,
    PredictionHistoryExportRequest,
    PredictionHistoryExportResponse,
    PredictionHistoryResponse,
    PredictionOutput,
    PredictionRequest,
)
from footoracle.data.providers import DataProviderError
from footoracle.data.service import MatchDataService
from footoracle.errors import ApiErrorCode, build_api_error
from footoracle.integrations.lightning_adapter import LightningRuntimeAdapter
from footoracle.logging import (
    clear_request_context,
    configure_logging,
    get_request_id,
    set_request_id,
)
from footoracle.observability.telemetry import PredictionTelemetry, TelemetrySLO, TelemetrySnapshot
from footoracle.orchestration.council import CouncilOrchestrator
from footoracle.services.prediction_service import PredictionService
from footoracle.settings import Settings, get_settings

logger = structlog.get_logger(__name__)


def _data_provider_ready(settings: Settings) -> tuple[bool, str]:
    if settings.data_provider == "mock":
        if settings.env == "production":
            return False, "production_requires_real_provider"
        return True, "data_provider_mock_non_production"

    if settings.data_provider == "api-football":
        if not settings.has_api_football_key:
            return False, "missing_api_football_key"
        return True, "api_football_key_present"

    if settings.data_provider == "football-data":
        if not settings.has_football_data_org_key:
            return False, "missing_football_data_org_key"
        return True, "football_data_org_key_present"

    if settings.data_provider == "real-auto":
        if settings.has_api_football_key and settings.has_football_data_org_key:
            return True, f"real_auto_keys_present_priority_{settings.real_provider_priority}"
        if settings.has_api_football_key:
            return True, "real_auto_api_football_key_present"
        if settings.has_football_data_org_key:
            return True, "real_auto_football_data_org_key_present"
        return False, "missing_all_real_provider_keys"


async def _llm_provider_ready(settings: Settings) -> tuple[bool, str]:
    if not (settings.llm_primary_agents_enabled or settings.llm_judge_agents_enabled):
        return True, "llm_disabled"

    probe_url: str
    headers: dict[str, str] = {}

    if settings.model_provider == "local-ollama":
        probe_url = f"{settings.ollama_base_url.rstrip('/')}/api/tags"
    elif settings.model_provider == "local-openai-compatible":
        probe_url = f"{settings.local_openai_compat_base_url.rstrip('/')}/models"
        api_key = settings.local_openai_compat_api_key.get_secret_value().strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
    else:
        return False, "unsupported_llm_provider"

    timeout_seconds = min(settings.llm_request_timeout_seconds, 2.0)
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            response = await client.get(probe_url, headers=headers)
            if response.status_code >= 500:
                return False, f"llm_provider_http_{response.status_code}"
            return True, "llm_provider_reachable"
    except httpx.HTTPError as exc:
        return False, f"llm_unreachable_{exc.__class__.__name__}"


def _build_prediction_service(
    settings: Settings,
    telemetry: PredictionTelemetry,
) -> PredictionService:
    orchestrator = CouncilOrchestrator(
        primary_agents=build_primary_agents(settings),
        judges=build_judges(settings),
        timeout_seconds=settings.request_timeout_seconds,
    )
    data_service = MatchDataService(settings)
    return PredictionService(
        orchestrator=orchestrator,
        settings=settings,
        data_service=data_service,
        telemetry=telemetry,
    )


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings)
    telemetry = PredictionTelemetry()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        yield
        prediction_service: PredictionService = app_instance.state.prediction_service
        await prediction_service.aclose()

    app = FastAPI(
        title="FootOracle API",
        version=settings.model_version,
        description="Predicción de partidos de fútbol mediante council multiagente.",
        lifespan=lifespan,
    )

    app.state.settings = settings
    app.state.lightning = LightningRuntimeAdapter.autodetect()
    app.state.telemetry = telemetry
    app.state.prediction_service = _build_prediction_service(settings, telemetry)

    @app.middleware("http")
    async def request_context_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        started_at = perf_counter()
        incoming_request_id = request.headers.get("X-Request-ID", "").strip()
        request_id = incoming_request_id if len(incoming_request_id) >= 8 else str(uuid4())
        set_request_id(request_id)
        logger.info(
            "request_started",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )

        response: Response | None = None
        try:
            response = await call_next(request)
            return response
        finally:
            latency_ms = (perf_counter() - started_at) * 1000.0
            if response is not None:
                response.headers["X-Request-ID"] = request_id
                status_code = response.status_code
            else:
                status_code = 500

            logger.info(
                "request_finished",
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                latency_ms=round(latency_ms, 3),
            )
            clear_request_context()

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        request_id = get_request_id()
        details = [
            {
                "loc": ".".join(str(item) for item in err.get("loc", [])),
                "msg": str(err.get("msg", "validation error")),
                "type": str(err.get("type", "value_error")),
            }
            for err in exc.errors()
        ]
        logger.warning(
            "request_validation_error",
            request_id=request_id,
            path=request.url.path,
            errors=details,
        )
        error = build_api_error(
            error_code=ApiErrorCode.INVALID_REQUEST,
            message="La solicitud no cumple el contrato esperado.",
            request_id=request_id,
            details=details,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=error.model_dump(mode="json", exclude_none=True),
            headers={"X-Request-ID": request_id},
        )

    @app.exception_handler(DataProviderError)
    async def handle_data_provider_error(request: Request, exc: DataProviderError) -> JSONResponse:
        request_id = get_request_id()
        logger.warning(
            "data_provider_unavailable",
            request_id=request_id,
            path=request.url.path,
            error=str(exc),
        )
        error = build_api_error(
            error_code=ApiErrorCode.DATA_PROVIDER_UNAVAILABLE,
            message="Proveedor de datos no disponible temporalmente.",
            request_id=request_id,
            details={"error": str(exc)},
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=error.model_dump(mode="json", exclude_none=True),
            headers={"X-Request-ID": request_id},
        )

    @app.exception_handler(ValueError)
    async def handle_value_error(request: Request, exc: ValueError) -> JSONResponse:
        request_id = get_request_id()
        logger.warning(
            "domain_value_error",
            request_id=request_id,
            path=request.url.path,
            error=str(exc),
        )
        error = build_api_error(
            error_code=ApiErrorCode.INVALID_REQUEST,
            message=str(exc) or "Solicitud inválida.",
            request_id=request_id,
        )
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=error.model_dump(mode="json", exclude_none=True),
            headers={"X-Request-ID": request_id},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = get_request_id()
        logger.exception(
            "unexpected_error",
            request_id=request_id,
            path=request.url.path,
            error_type=type(exc).__name__,
        )
        error = build_api_error(
            error_code=ApiErrorCode.INTERNAL_ERROR,
            message="Se produjo un error interno al procesar la solicitud.",
            request_id=request_id,
            details={"error_type": type(exc).__name__},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error.model_dump(mode="json", exclude_none=True),
            headers={"X-Request-ID": request_id},
        )
    @app.get("/v1/competitions", response_model=list[CompetitionInfo])
    async def get_competitions(request: Request) -> list[CompetitionInfo]:
        """Obtiene la lista de competiciones soportadas y activas."""
        data_svc: MatchDataService = request.app.state.prediction_service._data_service
        return await data_svc.get_competitions()

    @app.get("/v1/competitions/{competition_id}/matches", response_model=list[MatchFixture])
    async def get_matches(request: Request, competition_id: int) -> list[MatchFixture]:
        """Obtiene los próximos partidos de la competición indicada."""
        data_svc: MatchDataService = request.app.state.prediction_service._data_service
        return await data_svc.get_fixtures(competition_id)
    @app.get("/health")
    async def health() -> dict[str, str | bool]:
        lightning_state = "enabled" if app.state.lightning.enabled else "disabled"
        return {
            "status": "ok",
            "env": settings.env,
            "lightning": lightning_state,
            "data_provider": settings.data_provider,
            "model_version": settings.model_version,
            "bookmaker_calibration": settings.bookmaker_blend_weight_max > 0,
            "llm_primary_agents_enabled": settings.llm_primary_agents_enabled,
            "llm_judge_agents_enabled": settings.llm_judge_agents_enabled,
        }

    @app.get("/health/ready")
    async def readiness() -> dict[str, object]:
        provider_ready, provider_reason = _data_provider_ready(settings)
        llm_ready, llm_reason = await _llm_provider_ready(settings)

        return {
            "ready": provider_ready and llm_ready,
            "data_provider": settings.data_provider,
            "data_ready_reason": provider_reason,
            "llm_primary_agents_enabled": settings.llm_primary_agents_enabled,
            "llm_judge_agents_enabled": settings.llm_judge_agents_enabled,
            "llm_provider": settings.model_provider,
            "llm_ready_reason": llm_reason,
            "components": {
                "data_provider": {
                    "ready": provider_ready,
                    "provider": settings.data_provider,
                    "reason": provider_reason,
                },
                "llm_provider": {
                    "ready": llm_ready,
                    "provider": settings.model_provider,
                    "enabled": (
                        settings.llm_primary_agents_enabled
                        or settings.llm_judge_agents_enabled
                    ),
                    "reason": llm_reason,
                },
            },
        }

    @app.post("/v1/predictions", response_model=PredictionOutput)
    async def predict(
        payload: PredictionRequest,
        force_refresh: bool = Query(default=False),
    ) -> PredictionOutput:
        service: PredictionService = app.state.prediction_service
        return await service.predict(payload.context, force_refresh=force_refresh)

    @app.get("/v1/predictions/history", response_model=PredictionHistoryResponse)
    async def prediction_history(
        limit: int = Query(default=50, ge=1, le=500),
        match_id: str | None = Query(default=None, min_length=3, max_length=64),
        competition: str | None = Query(default=None, min_length=2, max_length=128),
    ) -> PredictionHistoryResponse:
        service: PredictionService = app.state.prediction_service
        return await service.list_prediction_history(
            limit=limit,
            match_id=match_id,
            competition=competition,
        )

    @app.get("/v1/predictions/compare", response_model=PredictionComparisonResponse)
    async def prediction_compare(
        match_id: str = Query(min_length=3, max_length=64),
    ) -> PredictionComparisonResponse:
        service: PredictionService = app.state.prediction_service
        return await service.compare_latest_predictions(match_id=match_id)

    @app.post("/v1/predictions/history/export", response_model=PredictionHistoryExportResponse)
    async def prediction_history_export(
        payload: PredictionHistoryExportRequest,
    ) -> PredictionHistoryExportResponse:
        service: PredictionService = app.state.prediction_service
        return await service.export_prediction_history(payload)

    @app.post("/v1/evaluation/batch", response_model=BatchPredictionResponse)
    async def evaluate_batch(payload: BatchPredictionRequest) -> BatchPredictionResponse:
        service: PredictionService = app.state.prediction_service
        return await service.predict_batch(
            payload.contexts,
            force_refresh=payload.force_refresh,
            concurrency=payload.concurrency,
        )

    @app.post("/v1/evaluation/backtest", response_model=BacktestResponse)
    async def evaluate_backtest(payload: BacktestRequest) -> BacktestResponse:
        service: PredictionService = app.state.prediction_service
        return await service.backtest(payload)

    @app.get("/v1/system/metrics", response_model=TelemetrySnapshot)
    async def metrics() -> TelemetrySnapshot:
        telemetry_service: PredictionTelemetry = app.state.telemetry
        return telemetry_service.snapshot()

    @app.get("/v1/observability/slo", response_model=TelemetrySLO)
    async def slo_metrics() -> TelemetrySLO:
        telemetry_service: PredictionTelemetry = app.state.telemetry
        return telemetry_service.slo_snapshot()

    return app
