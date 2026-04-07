from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import footoracle.app as app_module
from footoracle.app import create_app
from footoracle.settings import Settings


def _payload(match_id: str) -> dict[str, object]:
    return {
        "context": {
            "match_id": match_id,
            "competition": "Premier League",
            "season": "2025/2026",
            "kickoff_utc": datetime.now(UTC).isoformat(),
            "home_team": "Arsenal",
            "away_team": "Chelsea",
        }
    }


@pytest.mark.parametrize("audit_enabled", [True, False])
def test_prediction_audit_log_writing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    audit_enabled: bool,
) -> None:
    audit_path = tmp_path / "audit" / "predictions.jsonl"
    settings = Settings(
        llm_primary_agents_enabled=False,
        model_provider="local-ollama",
        audit_log_enabled=audit_enabled,
        audit_log_path=str(audit_path),
    )
    monkeypatch.setattr(app_module, "get_settings", lambda: settings)

    app = create_app()
    client = TestClient(app)

    response = client.post("/v1/predictions", json=_payload("AUDIT-EPL-ARS-CHE-2026-04-06"))
    assert response.status_code == 200

    if not audit_enabled:
        assert not audit_path.exists()
        return

    assert audit_path.exists()
    lines = [line for line in audit_path.read_text(encoding="utf-8").splitlines() if line]
    assert lines

    record = json.loads(lines[-1])
    assert record["match_id"] == "AUDIT-EPL-ARS-CHE-2026-04-06"
    assert record["request_id"] == response.json()["request_id"]
    assert record["data_provider"] in {
        "mock",
        "mock-fallback",
        "api-football",
        "football-data",
    }
    assert isinstance(record["one_x_two"], dict)
