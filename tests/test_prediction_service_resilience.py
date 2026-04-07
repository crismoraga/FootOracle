from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest

from footoracle.contracts import MatchContext, PredictionOutput
from footoracle.data.models import MatchEvidence
from footoracle.data.service import MatchDataService
from footoracle.observability.telemetry import PredictionTelemetry
from footoracle.orchestration.council import CouncilOrchestrator
from footoracle.services.prediction_service import PredictionService
from footoracle.settings import Settings


@pytest.mark.asyncio
async def test_predict_deduplicates_in_flight_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        llm_primary_agents_enabled=False,
        model_provider="local-ollama",
        data_provider="mock",
        cache_ttl_seconds=120,
    )
    orchestrator = CouncilOrchestrator(timeout_seconds=12.0)
    data_service = MatchDataService(settings)
    telemetry = PredictionTelemetry()

    service = PredictionService(
        orchestrator=orchestrator,
        settings=settings,
        data_service=data_service,
        telemetry=telemetry,
    )

    context = MatchContext(
        match_id="DEDUPE-EPL-ARS-LIV-2026-04-06",
        competition="Premier League",
        season="2025/2026",
        kickoff_utc=datetime.now(UTC),
        home_team="Arsenal",
        away_team="Liverpool",
    )

    calls = {"predict": 0, "evidence": 0}

    original_predict = orchestrator.predict
    original_get_evidence = data_service.get_evidence

    async def counted_predict(current: MatchContext) -> PredictionOutput:
        calls["predict"] += 1
        await asyncio.sleep(0.05)
        return await original_predict(current)

    async def counted_get_evidence(current: MatchContext) -> MatchEvidence:
        calls["evidence"] += 1
        await asyncio.sleep(0.02)
        return await original_get_evidence(current)

    monkeypatch.setattr(orchestrator, "predict", counted_predict)
    monkeypatch.setattr(data_service, "get_evidence", counted_get_evidence)

    results = await asyncio.gather(*(service.predict(context) for _ in range(8)))

    assert all(item.match_id == context.match_id for item in results)
    assert calls["predict"] == 1
    assert calls["evidence"] == 1

    await service.aclose()


@pytest.mark.asyncio
async def test_prediction_service_aclose_propagates_to_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        llm_primary_agents_enabled=False,
        model_provider="local-ollama",
        data_provider="mock",
    )

    orchestrator = CouncilOrchestrator(timeout_seconds=12.0)
    data_service = MatchDataService(settings)
    telemetry = PredictionTelemetry()

    service = PredictionService(
        orchestrator=orchestrator,
        settings=settings,
        data_service=data_service,
        telemetry=telemetry,
    )

    closed = {"orchestrator": 0, "data_service": 0}

    async def close_orchestrator() -> None:
        closed["orchestrator"] += 1

    async def close_data_service() -> None:
        closed["data_service"] += 1

    monkeypatch.setattr(orchestrator, "aclose", close_orchestrator)
    monkeypatch.setattr(data_service, "aclose", close_data_service)

    await service.aclose()

    assert closed["orchestrator"] == 1
    assert closed["data_service"] == 1
