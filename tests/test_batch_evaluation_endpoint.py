from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from footoracle.app import create_app


def _context(
    *,
    match_id: str,
    competition: str,
    home_team: str,
    away_team: str,
) -> dict[str, str]:
    return {
        "match_id": match_id,
        "competition": competition,
        "season": "2025/2026",
        "kickoff_utc": datetime.now(UTC).isoformat(),
        "home_team": home_team,
        "away_team": away_team,
    }


def test_batch_evaluation_endpoint_returns_summary_and_predictions() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.post(
        "/v1/evaluation/batch",
        json={
            "contexts": [
                _context(
                    match_id="BATCH-EPL-ARS-MCI-2026-04-06",
                    competition="Premier League",
                    home_team="Arsenal",
                    away_team="Manchester City",
                ),
                _context(
                    match_id="BATCH-SER-INT-MIL-2026-04-06",
                    competition="Serie A",
                    home_team="Inter",
                    away_team="Milan",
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
    assert 0.0 <= summary["avg_confidence"] <= 1.0
    assert 0.0 <= summary["avg_uncertainty"] <= 1.0
    assert 0.0 <= summary["avg_calibration_weight"] <= 0.60

    predictions = payload["predictions"]
    assert len(predictions) == 2
    assert payload["errors"] == []
    request_id = response.headers.get("X-Request-ID")
    assert all(item.get("request_id") == request_id for item in predictions)


def test_batch_endpoint_returns_400_when_exceeds_runtime_limit() -> None:
    app = create_app()
    client = TestClient(app)

    contexts = [
        _context(
            match_id=f"BATCH-OVER-{index:03d}-2026-04-06",
            competition="Test League",
            home_team=f"Team A {index}",
            away_team=f"Team B {index}",
        )
        for index in range(65)
    ]

    response = client.post(
        "/v1/evaluation/batch",
        json={"contexts": contexts, "force_refresh": False, "concurrency": 4},
    )

    assert response.status_code == 400
    payload = response.json()
    assert payload["error_code"] == "invalid_request"
    assert response.headers.get("X-Request-ID") == payload["request_id"]
