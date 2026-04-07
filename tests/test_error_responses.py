from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from footoracle.app import create_app


def test_validation_errors_follow_structured_error_schema() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.post(
        "/v1/predictions",
        json={
            "context": {
                "match_id": "ERR-TEST-2026-04-06",
                "competition": "Premier League",
                "season": "2025/2026",
                "kickoff_utc": datetime.now(UTC).isoformat(),
                "home_team": "Arsenal",
                "away_team": "Arsenal",
            }
        },
    )

    assert response.status_code == 422

    payload = response.json()
    assert payload["error_code"] == "invalid_request"
    assert isinstance(payload["message"], str)
    assert payload["request_id"] == response.headers.get("X-Request-ID")
    assert isinstance(payload.get("details"), list)
    assert len(payload["details"]) >= 1
