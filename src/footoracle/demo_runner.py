from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

from fastapi.testclient import TestClient

from footoracle.app import create_app


@dataclass(frozen=True)
class EndpointTrace:
    name: str
    method: str
    path: str
    status_code: int
    latency_ms: float
    output_file: str


def _safe_json(response_text: str) -> Any:
    try:
        return json.loads(response_text)
    except json.JSONDecodeError:
        return {"raw_text": response_text[:4000]}


def _request(
    client: TestClient,
    *,
    name: str,
    method: str,
    path: str,
    output_dir: Path,
    json_payload: dict[str, Any] | None = None,
) -> tuple[EndpointTrace, Any]:
    started = perf_counter()
    response = client.request(method=method, url=path, json=json_payload)
    latency_ms = (perf_counter() - started) * 1000.0

    payload = _safe_json(response.text)
    output_file = output_dir / f"endpoint_{name}.json"
    output_file.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    trace = EndpointTrace(
        name=name,
        method=method,
        path=path,
        status_code=response.status_code,
        latency_ms=latency_ms,
        output_file=output_file.name,
    )
    return trace, payload


def _build_context_from_fixture(
    fixture: dict[str, Any],
    *,
    competition_name: str,
    competition_season: str,
) -> dict[str, Any]:
    kickoff = str(fixture.get("kickoff_utc") or datetime.now(UTC).isoformat())
    return {
        "match_id": str(fixture.get("match_id") or "DEMO-MOCK-001"),
        "competition": competition_name,
        "season": competition_season,
        "kickoff_utc": kickoff,
        "home_team": str(fixture.get("home_team") or "Arsenal"),
        "away_team": str(fixture.get("away_team") or "Chelsea"),
    }


def _render_report(
    *,
    run_id: str,
    generated_at: datetime,
    traces: list[EndpointTrace],
    prediction_payload: Any,
    metrics_payload: Any,
    slo_payload: Any,
) -> str:
    lines: list[str] = []
    lines.append("# FootOracle Live Demo Report")
    lines.append("")
    lines.append(f"- **Run ID:** `{run_id}`")
    lines.append(f"- **Generated at (UTC):** `{generated_at.isoformat()}`")
    lines.append("")

    lines.append("## Endpoint Timeline")
    lines.append("")
    lines.append("| Name | Method | Path | Status | Latency (ms) | Output |")
    lines.append("|---|---|---|---:|---:|---|")
    for trace in traces:
        lines.append(
            f"| {trace.name} | {trace.method} | `{trace.path}` | "
            f"{trace.status_code} | {trace.latency_ms:.2f} | `{trace.output_file}` |"
        )

    lines.append("")
    lines.append("## Prediction Snapshot")
    lines.append("")

    one_x_two = {}
    confidence = None
    request_id = None
    if isinstance(prediction_payload, dict):
        one_x_two = prediction_payload.get("one_x_two", {})
        confidence = prediction_payload.get("confidence")
        request_id = prediction_payload.get("request_id")

    lines.append(f"- **request_id:** `{request_id}`")
    lines.append(f"- **confidence:** `{confidence}`")
    lines.append(
        "- **1X2:** "
        f"home={one_x_two.get('home_win')} "
        f"draw={one_x_two.get('draw')} "
        f"away={one_x_two.get('away_win')}"
    )

    lines.append("")
    lines.append("## Operational Snapshot")
    lines.append("")

    requests_total = None
    error_rate = None
    p95_latency = None
    slo_status = None

    if isinstance(metrics_payload, dict):
        requests_total = metrics_payload.get("requests_total")
        error_rate = metrics_payload.get("error_rate")
        p95_latency = metrics_payload.get("p95_latency_ms")

    if isinstance(slo_payload, dict):
        slo_status = slo_payload.get("status")

    lines.append(f"- **requests_total:** `{requests_total}`")
    lines.append(f"- **error_rate:** `{error_rate}`")
    lines.append(f"- **p95_latency_ms:** `{p95_latency}`")
    lines.append(f"- **slo_status:** `{slo_status}`")

    lines.append("")
    lines.append("## Result")
    lines.append("")
    lines.append(
        "Demo ejecutada con llamadas reales al stack HTTP (FastAPI/TestClient) y "
        "artefactos exportados en JSON para auditoría reproducible."
    )

    return "\n".join(lines)


def run_live_demo(output_root: Path) -> Path:
    generated_at = datetime.now(UTC)
    run_id = generated_at.strftime("%Y%m%d_%H%M%S")
    run_dir = output_root / f"run_{run_id}"
    run_dir.mkdir(parents=True, exist_ok=True)

    traces: list[EndpointTrace] = []

    with TestClient(create_app()) as client:
        trace, _health = _request(
            client,
            name="health",
            method="GET",
            path="/health",
            output_dir=run_dir,
        )
        traces.append(trace)

        trace, _ready = _request(
            client,
            name="ready",
            method="GET",
            path="/health/ready",
            output_dir=run_dir,
        )
        traces.append(trace)

        trace, competitions_payload = _request(
            client,
            name="competitions",
            method="GET",
            path="/v1/competitions",
            output_dir=run_dir,
        )
        traces.append(trace)

        competition_name = "Premier League"
        competition_season = "2025/2026"
        competition_id = 39

        if isinstance(competitions_payload, list) and competitions_payload:
            first_competition = competitions_payload[0]
            if isinstance(first_competition, dict):
                competition_name = str(first_competition.get("name") or competition_name)
                competition_season = str(first_competition.get("season") or competition_season)
                maybe_id = first_competition.get("id")
                if isinstance(maybe_id, int) and maybe_id > 0:
                    competition_id = maybe_id

        trace, fixtures_payload = _request(
            client,
            name="fixtures",
            method="GET",
            path=f"/v1/competitions/{competition_id}/matches",
            output_dir=run_dir,
        )
        traces.append(trace)

        selected_fixture: dict[str, Any] = {
            "match_id": "DEMO-MOCK-001",
            "kickoff_utc": datetime.now(UTC).isoformat(),
            "home_team": "Arsenal",
            "away_team": "Chelsea",
        }
        extra_fixture: dict[str, Any] = {
            "match_id": "DEMO-MOCK-002",
            "kickoff_utc": datetime.now(UTC).isoformat(),
            "home_team": "Liverpool",
            "away_team": "Manchester City",
        }

        if isinstance(fixtures_payload, list) and fixtures_payload:
            first = fixtures_payload[0]
            if isinstance(first, dict):
                selected_fixture = first
            if len(fixtures_payload) > 1 and isinstance(fixtures_payload[1], dict):
                extra_fixture = fixtures_payload[1]
            else:
                extra_fixture = dict(selected_fixture)
                extra_fixture["match_id"] = f"{selected_fixture.get('match_id', 'DEMO-MOCK')}-B"

        context = _build_context_from_fixture(
            selected_fixture,
            competition_name=competition_name,
            competition_season=competition_season,
        )

        prediction_payload_body = {"context": context}
        trace, prediction_payload = _request(
            client,
            name="prediction",
            method="POST",
            path="/v1/predictions",
            output_dir=run_dir,
            json_payload=prediction_payload_body,
        )
        traces.append(trace)

        batch_context_a = context
        batch_context_b = _build_context_from_fixture(
            extra_fixture,
            competition_name=competition_name,
            competition_season=competition_season,
        )
        batch_payload_body = {
            "contexts": [batch_context_a, batch_context_b],
            "force_refresh": False,
            "concurrency": 2,
        }

        trace, _batch_payload = _request(
            client,
            name="batch",
            method="POST",
            path="/v1/evaluation/batch",
            output_dir=run_dir,
            json_payload=batch_payload_body,
        )
        traces.append(trace)

        trace, metrics_payload = _request(
            client,
            name="metrics",
            method="GET",
            path="/v1/system/metrics",
            output_dir=run_dir,
        )
        traces.append(trace)

        trace, slo_payload = _request(
            client,
            name="slo",
            method="GET",
            path="/v1/observability/slo",
            output_dir=run_dir,
        )
        traces.append(trace)

    report = _render_report(
        run_id=run_id,
        generated_at=generated_at,
        traces=traces,
        prediction_payload=prediction_payload,
        metrics_payload=metrics_payload,
        slo_payload=slo_payload,
    )

    report_path = run_dir / "live_demo_report.md"
    report_path.write_text(report, encoding="utf-8")

    recording_lines = [
        f"{trace.method} {trace.path} -> {trace.status_code} [{trace.latency_ms:.2f} ms]"
        for trace in traces
    ]
    (run_dir / "live_demo_recording.log").write_text(
        "\n".join(recording_lines),
        encoding="utf-8",
    )

    latest_path = output_root / "LATEST_DEMO_PATH.txt"
    latest_path.parent.mkdir(parents=True, exist_ok=True)
    latest_path.write_text(str(report_path), encoding="utf-8")

    return report_path
