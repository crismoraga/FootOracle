from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from footoracle.app import create_app


def test_slo_endpoint_exposes_operational_status() -> None:
    app = create_app()
    client = TestClient(app)

    prediction_response = client.post(
        "/v1/predictions",
        json={
            "context": {
                "match_id": "SLO-ARS-CHE-2026-04-06",
                "competition": "Premier League",
                "season": "2025/2026",
                "kickoff_utc": datetime.now(UTC).isoformat(),
                "home_team": "Arsenal",
                "away_team": "Chelsea",
            }
        },
    )
    assert prediction_response.status_code == 200

    slo_response = client.get("/v1/observability/slo")
    assert slo_response.status_code == 200

    payload = slo_response.json()
    assert payload["status"] in {"healthy", "degraded"}
    assert payload["requests_total"] >= 1
    assert payload["p95_latency_ms"] >= 0.0
    assert payload["p99_latency_ms"] >= payload["p95_latency_ms"]
    assert 0.0 <= payload["error_rate"] <= 1.0
