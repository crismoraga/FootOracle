from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from footoracle.app import create_app


def test_drift_metrics_increase_when_same_match_changes_distribution() -> None:
    app = create_app()
    client = TestClient(app)

    kickoff = datetime.now(UTC).isoformat()

    first = client.post(
        "/v1/predictions?force_refresh=true",
        json={
            "context": {
                "match_id": "DRIFT-EPL-TEST-2026-04-06",
                "competition": "Premier League",
                "season": "2025/2026",
                "kickoff_utc": kickoff,
                "home_team": "Arsenal",
                "away_team": "Chelsea",
            }
        },
    )
    assert first.status_code == 200

    second = client.post(
        "/v1/predictions?force_refresh=true",
        json={
            "context": {
                "match_id": "DRIFT-EPL-TEST-2026-04-06",
                "competition": "Premier League",
                "season": "2025/2026",
                "kickoff_utc": kickoff,
                "home_team": "Arsenal",
                "away_team": "Liverpool",
            }
        },
    )
    assert second.status_code == 200

    metrics = client.get("/v1/system/metrics")
    assert metrics.status_code == 200
    payload = metrics.json()

    assert payload["stability_window_size"] >= 2
    assert payload["drift_avg_window"] > 0.0
    assert payload["drift_p95_window"] >= payload["drift_avg_window"]
