from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from footoracle.app import create_app


def _sample(
    *,
    match_id: str,
    competition: str,
    home_team: str,
    away_team: str,
    actual_outcome: str,
) -> dict[str, object]:
    return {
        "context": {
            "match_id": match_id,
            "competition": competition,
            "season": "2025/2026",
            "kickoff_utc": datetime.now(UTC).isoformat(),
            "home_team": home_team,
            "away_team": away_team,
        },
        "actual_outcome": actual_outcome,
    }


def test_backtest_endpoint_returns_metrics_and_results() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.post(
        "/v1/evaluation/backtest",
        json={
            "samples": [
                _sample(
                    match_id="BT-EPL-ARS-MCI-2026-04-06",
                    competition="Premier League",
                    home_team="Arsenal",
                    away_team="Manchester City",
                    actual_outcome="home",
                ),
                _sample(
                    match_id="BT-SER-INT-MIL-2026-04-06",
                    competition="Serie A",
                    home_team="Inter",
                    away_team="Milan",
                    actual_outcome="away",
                ),
            ],
            "force_refresh": True,
            "concurrency": 2,
        },
    )

    assert response.status_code == 200
    payload = response.json()

    summary = payload["summary"]
    assert summary["total"] == 2
    assert summary["succeeded"] == 2
    assert summary["failed"] == 0
    assert 0.0 <= summary["accuracy"] <= 1.0
    assert 0.0 <= summary["avg_brier_score"] <= 2.0
    assert summary["avg_log_loss"] >= 0.0
    assert 0.0 <= summary["ece"] <= 1.0

    results = payload["results"]
    assert len(results) == 2
    assert payload["errors"] == []
    assert all(
        result["provider"] in {"mock", "mock-fallback", "api-football", "football-data"}
        for result in results
    )


def test_backtest_endpoint_returns_400_when_batch_is_too_large() -> None:
    app = create_app()
    client = TestClient(app)

    oversized_samples = [
        _sample(
            match_id=f"BT-OVER-{index:03d}-2026-04-06",
            competition="Load Test League",
            home_team=f"Team A {index}",
            away_team=f"Team B {index}",
            actual_outcome="draw",
        )
        for index in range(65)
    ]

    response = client.post(
        "/v1/evaluation/backtest",
        json={"samples": oversized_samples, "force_refresh": False, "concurrency": 4},
    )

    assert response.status_code == 400
    payload = response.json()
    assert payload["error_code"] == "invalid_request"
    assert payload["request_id"] == response.headers.get("X-Request-ID")
