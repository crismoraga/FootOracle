from __future__ import annotations

import asyncio
import csv
import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class PredictionHistoryRecord:
    request_id: str
    match_id: str
    competition: str
    season: str
    kickoff_utc: datetime
    home_team: str
    away_team: str
    generated_at: datetime
    data_provider: str
    confidence: float
    uncertainty_score: float
    risk_level: str
    one_x_two_home: float
    one_x_two_draw: float
    one_x_two_away: float
    calibration_weight: float
    momentum_shift: float
    fallback_used: bool
    cache_hit: bool
    force_refresh: bool


@dataclass(frozen=True)
class PredictionHistoryExportArtifact:
    path: str
    rows: int
    export_format: Literal["jsonl", "csv"]
    generated_at: datetime


class PredictionHistoryStore:
    def __init__(self, *, db_path: str, export_dir: str) -> None:
        self._db_path = Path(db_path)
        self._export_dir = Path(export_dir)
        self._lock = threading.Lock()

        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._export_dir.mkdir(parents=True, exist_ok=True)
        self._initialize_schema_sync()

    async def append(self, record: PredictionHistoryRecord) -> None:
        await asyncio.to_thread(self._append_sync, record)

    async def list_records(
        self,
        *,
        limit: int,
        match_id: str | None,
        competition: str | None,
    ) -> tuple[list[PredictionHistoryRecord], int]:
        return await asyncio.to_thread(self._list_records_sync, limit, match_id, competition)

    async def export_records(
        self,
        *,
        export_format: Literal["jsonl", "csv"],
        limit: int,
        match_id: str | None,
        competition: str | None,
    ) -> PredictionHistoryExportArtifact:
        return await asyncio.to_thread(
            self._export_records_sync,
            export_format,
            limit,
            match_id,
            competition,
        )

    def _initialize_schema_sync(self) -> None:
        with self._lock, self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS prediction_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id TEXT NOT NULL,
                    match_id TEXT NOT NULL,
                    competition TEXT NOT NULL,
                    season TEXT NOT NULL,
                    kickoff_utc TEXT NOT NULL,
                    home_team TEXT NOT NULL,
                    away_team TEXT NOT NULL,
                    generated_at TEXT NOT NULL,
                    data_provider TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    uncertainty_score REAL NOT NULL,
                    risk_level TEXT NOT NULL,
                    one_x_two_home REAL NOT NULL,
                    one_x_two_draw REAL NOT NULL,
                    one_x_two_away REAL NOT NULL,
                    calibration_weight REAL NOT NULL,
                    momentum_shift REAL NOT NULL,
                    fallback_used INTEGER NOT NULL,
                    cache_hit INTEGER NOT NULL,
                    force_refresh INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE INDEX IF NOT EXISTS idx_prediction_history_match
                ON prediction_history(match_id, generated_at DESC);

                CREATE INDEX IF NOT EXISTS idx_prediction_history_competition
                ON prediction_history(competition, generated_at DESC);

                CREATE INDEX IF NOT EXISTS idx_prediction_history_generated
                ON prediction_history(generated_at DESC);
                """
            )
            connection.commit()

    def _append_sync(self, record: PredictionHistoryRecord) -> None:
        payload = (
            record.request_id,
            record.match_id,
            record.competition,
            record.season,
            record.kickoff_utc.astimezone(UTC).isoformat(),
            record.home_team,
            record.away_team,
            record.generated_at.astimezone(UTC).isoformat(),
            record.data_provider,
            record.confidence,
            record.uncertainty_score,
            record.risk_level,
            record.one_x_two_home,
            record.one_x_two_draw,
            record.one_x_two_away,
            record.calibration_weight,
            record.momentum_shift,
            int(record.fallback_used),
            int(record.cache_hit),
            int(record.force_refresh),
        )

        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO prediction_history (
                    request_id,
                    match_id,
                    competition,
                    season,
                    kickoff_utc,
                    home_team,
                    away_team,
                    generated_at,
                    data_provider,
                    confidence,
                    uncertainty_score,
                    risk_level,
                    one_x_two_home,
                    one_x_two_draw,
                    one_x_two_away,
                    calibration_weight,
                    momentum_shift,
                    fallback_used,
                    cache_hit,
                    force_refresh
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                payload,
            )
            connection.commit()

    def _list_records_sync(
        self,
        limit: int,
        match_id: str | None,
        competition: str | None,
    ) -> tuple[list[PredictionHistoryRecord], int]:
        normalized_match_id = match_id.strip() if match_id is not None else ""
        normalized_competition = competition.strip() if competition is not None else ""

        select_base = (
            "SELECT "
            "request_id, match_id, competition, season, kickoff_utc, home_team, away_team, "
            "generated_at, data_provider, confidence, uncertainty_score, risk_level, "
            "one_x_two_home, one_x_two_draw, one_x_two_away, calibration_weight, momentum_shift, "
            "fallback_used, cache_hit, force_refresh "
            "FROM prediction_history"
        )
        count_base = "SELECT COUNT(*) AS total FROM prediction_history"

        if normalized_match_id and normalized_competition:
            select_query = (
                f"{select_base} "
                "WHERE match_id = ? AND competition = ? "
                "ORDER BY generated_at DESC, id DESC LIMIT ?"
            )
            count_query = f"{count_base} WHERE match_id = ? AND competition = ?"
            select_params: list[str | int] = [normalized_match_id, normalized_competition, limit]
            count_params: list[str | int] = [normalized_match_id, normalized_competition]
        elif normalized_match_id:
            select_query = (
                f"{select_base} "
                "WHERE match_id = ? "
                "ORDER BY generated_at DESC, id DESC LIMIT ?"
            )
            count_query = f"{count_base} WHERE match_id = ?"
            select_params = [normalized_match_id, limit]
            count_params = [normalized_match_id]
        elif normalized_competition:
            select_query = (
                f"{select_base} "
                "WHERE competition = ? "
                "ORDER BY generated_at DESC, id DESC LIMIT ?"
            )
            count_query = f"{count_base} WHERE competition = ?"
            select_params = [normalized_competition, limit]
            count_params = [normalized_competition]
        else:
            select_query = (
                f"{select_base} "
                "ORDER BY generated_at DESC, id DESC LIMIT ?"
            )
            count_query = count_base
            select_params = [limit]
            count_params = []

        with self._lock, self._connect() as connection:
            rows = connection.execute(select_query, select_params).fetchall()
            count_row = connection.execute(count_query, count_params).fetchone()

        records = [self._row_to_record(row) for row in rows]
        total = int(count_row["total"]) if count_row is not None else 0
        return records, total

    def _export_records_sync(
        self,
        export_format: Literal["jsonl", "csv"],
        limit: int,
        match_id: str | None,
        competition: str | None,
    ) -> PredictionHistoryExportArtifact:
        records, _total = self._list_records_sync(limit, match_id, competition)
        generated_at = datetime.now(UTC)
        timestamp = generated_at.strftime("%Y%m%d_%H%M%S")

        output_path = self._export_dir / f"prediction_history_{timestamp}.{export_format}"
        if export_format == "jsonl":
            self._write_jsonl_sync(output_path, records)
        else:
            self._write_csv_sync(output_path, records)

        return PredictionHistoryExportArtifact(
            path=str(output_path),
            rows=len(records),
            export_format=export_format,
            generated_at=generated_at,
        )

    def _write_jsonl_sync(self, output_path: Path, records: list[PredictionHistoryRecord]) -> None:
        lines = [
            json.dumps(self._record_to_dict(record), ensure_ascii=False)
            for record in records
        ]
        output_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    def _write_csv_sync(self, output_path: Path, records: list[PredictionHistoryRecord]) -> None:
        field_names = [
            "request_id",
            "match_id",
            "competition",
            "season",
            "kickoff_utc",
            "home_team",
            "away_team",
            "generated_at",
            "data_provider",
            "confidence",
            "uncertainty_score",
            "risk_level",
            "one_x_two_home",
            "one_x_two_draw",
            "one_x_two_away",
            "calibration_weight",
            "momentum_shift",
            "fallback_used",
            "cache_hit",
            "force_refresh",
        ]
        with output_path.open("w", encoding="utf-8", newline="") as file_handle:
            writer = csv.DictWriter(file_handle, fieldnames=field_names)
            writer.writeheader()
            for record in records:
                writer.writerow(self._record_to_dict(record))

    def _row_to_record(self, row: sqlite3.Row) -> PredictionHistoryRecord:
        return PredictionHistoryRecord(
            request_id=str(row["request_id"]),
            match_id=str(row["match_id"]),
            competition=str(row["competition"]),
            season=str(row["season"]),
            kickoff_utc=self._parse_utc_datetime(str(row["kickoff_utc"])),
            home_team=str(row["home_team"]),
            away_team=str(row["away_team"]),
            generated_at=self._parse_utc_datetime(str(row["generated_at"])),
            data_provider=str(row["data_provider"]),
            confidence=float(row["confidence"]),
            uncertainty_score=float(row["uncertainty_score"]),
            risk_level=str(row["risk_level"]),
            one_x_two_home=float(row["one_x_two_home"]),
            one_x_two_draw=float(row["one_x_two_draw"]),
            one_x_two_away=float(row["one_x_two_away"]),
            calibration_weight=float(row["calibration_weight"]),
            momentum_shift=float(row["momentum_shift"]),
            fallback_used=bool(row["fallback_used"]),
            cache_hit=bool(row["cache_hit"]),
            force_refresh=bool(row["force_refresh"]),
        )

    def _record_to_dict(self, record: PredictionHistoryRecord) -> dict[str, str | float | bool]:
        return {
            "request_id": record.request_id,
            "match_id": record.match_id,
            "competition": record.competition,
            "season": record.season,
            "kickoff_utc": record.kickoff_utc.astimezone(UTC).isoformat(),
            "home_team": record.home_team,
            "away_team": record.away_team,
            "generated_at": record.generated_at.astimezone(UTC).isoformat(),
            "data_provider": record.data_provider,
            "confidence": record.confidence,
            "uncertainty_score": record.uncertainty_score,
            "risk_level": record.risk_level,
            "one_x_two_home": record.one_x_two_home,
            "one_x_two_draw": record.one_x_two_draw,
            "one_x_two_away": record.one_x_two_away,
            "calibration_weight": record.calibration_weight,
            "momentum_shift": record.momentum_shift,
            "fallback_used": record.fallback_used,
            "cache_hit": record.cache_hit,
            "force_refresh": record.force_refresh,
        }

    def _parse_utc_datetime(self, raw_value: str) -> datetime:
        normalized = raw_value.strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None or parsed.tzinfo.utcoffset(parsed) is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._db_path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        return connection
