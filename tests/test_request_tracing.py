from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from footoracle.app import create_app


def _payload() -> dict[str, object]:
    return {
        "context": {
            "match_id": "TRACE-ARS-MCI-2026-04-06",
            "competition": "Premier League",
            "season": "2025/2026",
            "kickoff_utc": datetime.now(UTC).isoformat(),
            "home_team": "Arsenal",
            "away_team": "Manchester City",
        }
    }


def test_health_returns_request_id_header() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers.get("X-Request-ID")


def test_prediction_returns_request_id_in_header_and_body() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.post("/v1/predictions", json=_payload())

    assert response.status_code == 200
    request_id_header = response.headers.get("X-Request-ID")
    assert request_id_header is not None
    assert response.json()["request_id"] == request_id_header


def test_valid_custom_request_id_is_preserved() -> None:
    app = create_app()
    client = TestClient(app)

    custom_request_id = "custom-req-12345"
    response = client.post(
        "/v1/predictions",
        json=_payload(),
        headers={"X-Request-ID": custom_request_id},
    )

    assert response.status_code == 200
    assert response.headers.get("X-Request-ID") == custom_request_id
    assert response.json()["request_id"] == custom_request_id
