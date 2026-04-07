from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import footoracle.app as app_module
from footoracle.app import create_app
from footoracle.settings import Settings


def test_health_endpoint_returns_ok() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.get("/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["env"] in {"development", "staging", "production"}
    assert payload["lightning"] in {"enabled", "disabled"}


def test_readiness_reports_not_ready_when_local_llm_provider_is_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _fake_unreachable(_: Settings) -> tuple[bool, str]:
        return False, "llm_unreachable_ConnectError"

    settings = Settings(
        llm_primary_agents_enabled=True,
        model_provider="local-ollama",
    )
    monkeypatch.setattr(app_module, "get_settings", lambda: settings)
    monkeypatch.setattr(app_module, "_llm_provider_ready", _fake_unreachable)

    app = create_app()
    client = TestClient(app)

    response = client.get("/health/ready")
    assert response.status_code == 200

    payload = response.json()
    assert payload["ready"] is False
    assert payload["llm_provider"] == "local-ollama"
    assert payload["llm_ready_reason"] == "llm_unreachable_ConnectError"


def test_readiness_reports_ready_when_llm_is_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        llm_primary_agents_enabled=False,
        model_provider="local-ollama",
    )
    monkeypatch.setattr(app_module, "get_settings", lambda: settings)

    app = create_app()
    client = TestClient(app)

    response = client.get("/health/ready")
    assert response.status_code == 200

    payload = response.json()
    assert payload["ready"] is True
    assert payload["llm_ready_reason"] == "llm_disabled"
