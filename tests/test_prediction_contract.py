from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from footoracle.app import create_app


def test_prediction_contract_is_valid() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.post(
        "/v1/predictions",
        json={
            "context": {
                "match_id": "EPL-ARS-MCI-2026-04-06",
                "competition": "Premier League",
                "season": "2025/2026",
                "kickoff_utc": datetime.now(UTC).isoformat(),
                "home_team": "Arsenal",
                "away_team": "Manchester City",
            }
        },
    )

    assert response.status_code == 200
    payload = response.json()

    one_x_two = payload["one_x_two"]
    total = one_x_two["home_win"] + one_x_two["draw"] + one_x_two["away_win"]
    assert abs(total - 1.0) <= 0.02

    assert 0.0 <= payload["confidence"] <= 1.0
    assert payload["diagnostics"]["total_agents"] == 8
    assert len(payload["audit"]) == 8

    assert isinstance(payload["model_version"], str)
    assert isinstance(payload["request_id"], str)
    assert len(payload["request_id"]) >= 8
    assert 0.0 <= payload["calibration_weight"] <= 0.60
    assert -0.20 <= payload["momentum_shift"] <= 0.20
    assert payload["risk"]["level"] in {"low", "medium", "high"}
    assert 0.0 <= payload["risk"]["uncertainty_score"] <= 1.0
    assert payload["evidence"]["provider"] in {
        "mock",
        "mock-fallback",
        "api-football",
        "football-data",
    }
    assert 0.0 <= payload["evidence"]["quality_score"] <= 1.0
