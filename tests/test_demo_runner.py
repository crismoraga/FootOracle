from __future__ import annotations

from pathlib import Path

import pytest

import footoracle.app as app_module
from footoracle.demo_runner import run_live_demo
from footoracle.settings import Settings


def test_run_live_demo_generates_recording_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        llm_primary_agents_enabled=False,
        llm_judge_agents_enabled=False,
        model_provider="local-ollama",
        data_provider="mock",
        audit_log_enabled=False,
    )
    monkeypatch.setattr(app_module, "get_settings", lambda: settings)

    report_path = run_live_demo(tmp_path)

    assert report_path.exists()
    report_content = report_path.read_text(encoding="utf-8")
    assert "FootOracle Live Demo Report" in report_content

    run_dir = report_path.parent
    recording_path = run_dir / "live_demo_recording.log"
    assert recording_path.exists()

    endpoint_files = list(run_dir.glob("endpoint_*.json"))
    assert endpoint_files

    latest_pointer = tmp_path / "LATEST_DEMO_PATH.txt"
    assert latest_pointer.exists()
    assert latest_pointer.read_text(encoding="utf-8").strip() == str(report_path)
