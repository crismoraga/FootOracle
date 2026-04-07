from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from footoracle.app import create_app


def test_prediction_has_risk_and_evidence_metadata() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.post(
        "/v1/predictions",
        json={
            "context": {
                "match_id": "BUN-DOR-BAY-2026-04-06",
                "competition": "Bundesliga",
                "season": "2025/2026",
                "kickoff_utc": datetime.now(UTC).isoformat(),
                "home_team": "Dortmund",
                "away_team": "Bayern",
            }
        },
    )

    assert response.status_code == 200
    payload = response.json()

    risk = payload["risk"]
    assert risk["level"] in {"low", "medium", "high"}
    assert 0.0 <= risk["uncertainty_score"] <= 1.0
    assert 0.0 <= risk["consensus_entropy"] <= 1.0
    assert isinstance(risk["flags"], list)

    evidence = payload["evidence"]
    assert evidence["provider"] in {
        "mock",
        "mock-fallback",
        "api-football",
        "football-data",
    }
    assert 0.0 <= evidence["quality_score"] <= 1.0
    assert isinstance(evidence["fallback_used"], bool)
    assert isinstance(evidence["bookmaker_prior_used"], bool)
    assert isinstance(evidence["notes"], list)
