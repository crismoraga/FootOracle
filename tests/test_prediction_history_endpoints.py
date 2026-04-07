from __future__ import annotations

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
            "away_team": "Liverpool",
        }
    }


def _settings_with_history(tmp_path: Path) -> Settings:
    return Settings(
        llm_primary_agents_enabled=False,
        llm_judge_agents_enabled=False,
        model_provider="local-ollama",
        data_provider="mock",
        audit_log_enabled=False,
        prediction_history_enabled=True,
        prediction_history_db_path=str(tmp_path / "history" / "prediction_history.sqlite3"),
        prediction_history_export_dir=str(tmp_path / "exports"),
    )


def test_prediction_history_and_compare_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings_with_history(tmp_path)
    monkeypatch.setattr(app_module, "get_settings", lambda: settings)

    app = create_app()
    client = TestClient(app)

    match_id = "HIST-ARS-LIV-2026-04-06"

    first = client.post("/v1/predictions", json=_payload(match_id))
    second = client.post("/v1/predictions?force_refresh=true", json=_payload(match_id))

    assert first.status_code == 200
    assert second.status_code == 200

    history = client.get("/v1/predictions/history", params={"match_id": match_id, "limit": 10})
    assert history.status_code == 200

    history_payload = history.json()
    assert history_payload["total"] >= 2
    assert history_payload["returned"] >= 2
    assert all(item["match_id"] == match_id for item in history_payload["items"])

    compare = client.get("/v1/predictions/compare", params={"match_id": match_id})
    assert compare.status_code == 200

    compare_payload = compare.json()
    assert compare_payload["match_id"] == match_id
    assert compare_payload["latest"]["match_id"] == match_id
    assert compare_payload["previous"]["match_id"] == match_id
    assert compare_payload["latest"]["request_id"] != compare_payload["previous"]["request_id"]
    assert set(compare_payload["delta"].keys()) == {
        "home_win",
        "draw",
        "away_win",
        "confidence",
        "uncertainty_score",
        "calibration_weight",
        "momentum_shift",
    }


def test_prediction_history_export_endpoint_creates_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings_with_history(tmp_path)
    monkeypatch.setattr(app_module, "get_settings", lambda: settings)

    app = create_app()
    client = TestClient(app)

    response = client.post("/v1/predictions", json=_payload("EXPORT-ARS-LIV-2026-04-06"))
    assert response.status_code == 200

    export_response = client.post(
        "/v1/predictions/history/export",
        json={
            "export_format": "jsonl",
            "limit": 50,
        },
    )

    assert export_response.status_code == 200
    export_payload = export_response.json()

    export_path = Path(export_payload["path"])
    assert export_payload["export_format"] == "jsonl"
    assert export_payload["rows"] >= 1
    assert export_path.exists()
    assert export_path.suffix == ".jsonl"
    assert export_path.read_text(encoding="utf-8").strip()
