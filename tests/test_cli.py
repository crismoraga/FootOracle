from __future__ import annotations

import json
from datetime import UTC
from pathlib import Path

import pytest

from footoracle.cli import _load_backtest_samples, _normalize_cli_args, _parse_kickoff_utc


def _flat_sample_payload() -> dict[str, str]:
    return {
        "match_id": "BT-EPL-ARS-MCI-2026-04-06",
        "competition": "Premier League",
        "season": "2025/2026",
        "kickoff_utc": "2026-04-06T19:30:00+00:00",
        "home_team": "Arsenal",
        "away_team": "Manchester City",
        "actual_outcome": "home",
    }


def test_parse_kickoff_utc_none_returns_aware_datetime() -> None:
    kickoff = _parse_kickoff_utc(None)

    assert kickoff.tzinfo is not None
    assert kickoff.tzinfo.utcoffset(kickoff) == UTC.utcoffset(kickoff)


def test_parse_kickoff_utc_invalid_format_raises_value_error() -> None:
    with pytest.raises(ValueError):
        _parse_kickoff_utc("not-a-date")


def test_normalize_cli_args_supports_legacy_predict_flags() -> None:
    normalized = _normalize_cli_args(["--match-id", "EPL-ARS-MCI-2026-04-06"])

    assert normalized == ["predict", "--match-id", "EPL-ARS-MCI-2026-04-06"]


def test_load_backtest_samples_json_flat_structure(tmp_path: Path) -> None:
    dataset_path = tmp_path / "samples.json"
    dataset_path.write_text(json.dumps([_flat_sample_payload()]), encoding="utf-8")

    samples = _load_backtest_samples(dataset_path=dataset_path, input_format=None)

    assert len(samples) == 1
    assert samples[0].context.match_id == "BT-EPL-ARS-MCI-2026-04-06"
    assert samples[0].actual_outcome == "home"


def test_load_backtest_samples_json_nested_structure(tmp_path: Path) -> None:
    dataset_path = tmp_path / "samples_nested.json"
    payload = {
        "samples": [
            {
                "context": {
                    "match_id": "BT-SER-INT-MIL-2026-04-06",
                    "competition": "Serie A",
                    "season": "2025/2026",
                    "kickoff_utc": "2026-04-06T19:30:00+00:00",
                    "home_team": "Inter",
                    "away_team": "Milan",
                },
                "actual_outcome": "draw",
            }
        ]
    }
    dataset_path.write_text(json.dumps(payload), encoding="utf-8")

    samples = _load_backtest_samples(dataset_path=dataset_path, input_format="json")

    assert len(samples) == 1
    assert samples[0].context.competition == "Serie A"
    assert samples[0].actual_outcome == "draw"


def test_load_backtest_samples_csv_structure(tmp_path: Path) -> None:
    dataset_path = tmp_path / "samples.csv"
    dataset_path.write_text(
        "match_id,competition,season,kickoff_utc,home_team,away_team,actual_outcome\n"
        "BT-LAL-RMA-BAR-2026-04-06,La Liga,2025/2026,2026-04-06T19:30:00+00:00,"
        "Real Madrid,Barcelona,away\n",
        encoding="utf-8",
    )

    samples = _load_backtest_samples(dataset_path=dataset_path, input_format="csv")

    assert len(samples) == 1
    assert samples[0].context.home_team == "Real Madrid"
    assert samples[0].actual_outcome == "away"


def test_load_backtest_samples_rejects_unknown_extension(tmp_path: Path) -> None:
    dataset_path = tmp_path / "samples.txt"
    dataset_path.write_text("[]", encoding="utf-8")

    with pytest.raises(ValueError, match="No se pudo inferir el formato"):
        _load_backtest_samples(dataset_path=dataset_path, input_format=None)
