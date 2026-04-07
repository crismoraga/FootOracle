from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from footoracle.app import create_app


def _prediction_payload() -> dict[str, object]:
    return {
        "context": {
            "match_id": "SER-INT-MIL-2026-04-06",
            "competition": "Serie A",
            "season": "2025/2026",
            "kickoff_utc": datetime.now(UTC).isoformat(),
            "home_team": "Inter",
            "away_team": "Milan",
        }
    }


def test_metrics_track_cache_and_requests() -> None:
    app = create_app()
    client = TestClient(app)

    payload = _prediction_payload()

    first = client.post("/v1/predictions", json=payload)
    second = client.post("/v1/predictions", json=payload)
    refresh = client.post("/v1/predictions?force_refresh=true", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert refresh.status_code == 200

    metrics_response = client.get("/v1/system/metrics")
    assert metrics_response.status_code == 200

    metrics = metrics_response.json()
    assert metrics["requests_total"] >= 3
    assert metrics["cache_hits"] >= 1
    assert metrics["cache_misses"] >= 2
    assert 0.0 <= metrics["cache_hit_rate"] <= 1.0
    assert metrics["avg_latency_ms"] >= 0.0
    assert 0.0 <= metrics["drift_avg_window"] <= 1.0
    assert 0.0 <= metrics["drift_p95_window"] <= 1.0
    assert 0.0 <= metrics["confidence_avg_window"] <= 1.0
    assert metrics["confidence_stddev_window"] >= 0.0
    assert metrics["stability_window_size"] >= 1
    assert metrics["backtest_runs_total"] >= 0
    assert metrics["backtest_samples_total"] >= 0
    assert metrics["backtest_succeeded_total"] >= 0
    assert metrics["backtest_failed_total"] >= 0
    assert isinstance(metrics["provider_usage"], dict)
