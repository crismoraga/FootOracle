from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from footoracle.agents.factory import build_judges, build_primary_agents
from footoracle.contracts import (
    ActualOutcome,
    BacktestRequest,
    BacktestSample,
    BenchmarkConfig,
    BenchmarkReport,
    BenchmarkRunResult,
    MatchContext,
)
from footoracle.data.service import MatchDataService
from footoracle.demo_runner import run_live_demo
from footoracle.observability.telemetry import PredictionTelemetry
from footoracle.orchestration.council import CouncilOrchestrator
from footoracle.services.prediction_service import PredictionService
from footoracle.settings import Settings, get_settings

InputFormat = Literal["json", "csv"]

_SUPPORTED_INPUT_FORMATS: tuple[InputFormat, ...] = ("json", "csv")
_REQUIRED_BACKTEST_COLUMNS: tuple[str, ...] = (
    "match_id",
    "competition",
    "season",
    "kickoff_utc",
    "home_team",
    "away_team",
    "actual_outcome",
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="FootOracle CLI: predicción de partidos con council multiagente.",
        epilog=(
            "Ejemplo predict: footoracle predict --match-id EPL-ARS-MCI-2026-04-06 "
            "--competition 'Premier League' --season 2025/2026 "
            "--home-team Arsenal --away-team 'Manchester City'\n"
            "Ejemplo backtest: footoracle backtest --dataset datasets/epl_backtest.json"
        ),
    )
    subparsers = parser.add_subparsers(dest="command")

    predict_parser = subparsers.add_parser(
        "predict",
        help="Genera predicción para un único partido.",
    )
    _add_predict_arguments(predict_parser)

    backtest_parser = subparsers.add_parser(
        "backtest",
        help="Ejecuta backtesting offline desde dataset JSON/CSV.",
    )
    _add_backtest_arguments(backtest_parser)

    benchmark_parser = subparsers.add_parser(
        "benchmark",
        help="Ejecuta benchmark comparativo offline desde archivo de configuración.",
    )
    _add_benchmark_arguments(benchmark_parser)

    demo_parser = subparsers.add_parser(
        "demo",
        help="Ejecuta demo end-to-end y exporta evidencia reproducible.",
    )
    _add_demo_arguments(demo_parser)

    return parser


def _add_predict_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--match-id", required=True, help="Identificador único del partido.")
    parser.add_argument("--competition", required=True, help="Nombre de la competición.")
    parser.add_argument("--season", required=True, help="Temporada (ej. 2025/2026).")
    parser.add_argument("--home-team", required=True, help="Equipo local.")
    parser.add_argument("--away-team", required=True, help="Equipo visitante.")
    parser.add_argument(
        "--kickoff-utc",
        default=None,
        help="Fecha/hora ISO8601. Si se omite, se usa el timestamp actual en UTC.",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Ignora caché y fuerza recomputación.",
    )


def _add_backtest_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--dataset",
        required=True,
        help="Ruta al archivo de dataset (JSON o CSV).",
    )
    parser.add_argument(
        "--input-format",
        choices=_SUPPORTED_INPUT_FORMATS,
        default=None,
        help="Formato de entrada. Si se omite, se infiere por extensión.",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Ignora caché en cada predicción del backtest.",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=None,
        help="Concurrencia máxima del backtest (1..32).",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Ruta opcional para guardar el reporte JSON de salida.",
    )


def _add_benchmark_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--config",
        required=True,
        help="Ruta al archivo JSON de configuración del benchmark.",
    )


def _add_demo_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--output-dir",
        default="artifacts/demo",
        help="Directorio donde se exportará la demo (reporte + recording + JSON endpoints).",
    )


def _parse_kickoff_utc(raw_value: str | None) -> datetime:
    if raw_value is None:
        return datetime.now(UTC)

    normalized = raw_value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(
            "--kickoff-utc debe estar en formato ISO8601 (ej. 2026-04-06T14:30:00+00:00)."
        ) from exc

    if parsed.tzinfo is None or parsed.tzinfo.utcoffset(parsed) is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _normalize_cli_args(raw_args: list[str]) -> list[str]:
    if not raw_args:
        return raw_args
    if raw_args[0] in {"predict", "backtest", "-h", "--help"}:
        return raw_args
    if raw_args[0].startswith("-"):
        # Compatibilidad retroactiva para el formato legacy sin subcomando.
        return ["predict", *raw_args]
    return raw_args


def _build_service(
    settings: Settings | None = None,
) -> tuple[PredictionService, PredictionTelemetry]:
    if settings is None:
        settings = get_settings()
    telemetry = PredictionTelemetry()
    service = PredictionService(
        orchestrator=CouncilOrchestrator(
            primary_agents=build_primary_agents(settings),
            judges=build_judges(settings),
            timeout_seconds=settings.request_timeout_seconds,
        ),
        settings=settings,
        data_service=MatchDataService(settings),
        telemetry=telemetry,
    )
    return service, telemetry


async def _run_prediction(args: argparse.Namespace) -> int:
    service: PredictionService | None = None
    try:
        service, telemetry = _build_service()

        kickoff = _parse_kickoff_utc(args.kickoff_utc)

        context = MatchContext(
            match_id=args.match_id,
            competition=args.competition,
            season=args.season,
            kickoff_utc=kickoff,
            home_team=args.home_team,
            away_team=args.away_team,
        )

        prediction = await service.predict(context, force_refresh=args.force_refresh)
        print(prediction.model_dump_json(indent=2))
        print(telemetry.snapshot().model_dump_json(indent=2))
        return 0
    except ValueError as exc:
        print(f"Error de validación: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Error inesperado ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    finally:
        if service is not None:
            await service.aclose()


def _resolve_input_format(dataset_path: Path, input_format: str | None) -> InputFormat:
    if input_format == "json":
        return "json"
    if input_format == "csv":
        return "csv"

    suffix = dataset_path.suffix.casefold()
    if suffix == ".json":
        return "json"
    if suffix == ".csv":
        return "csv"

    raise ValueError(
        "No se pudo inferir el formato del dataset. "
        "Usa --input-format json|csv o una extensión .json/.csv."
    )


def _parse_actual_outcome(value: object, *, index: int) -> ActualOutcome:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Muestra #{index + 1}: actual_outcome es obligatorio.")

    normalized = value.strip().casefold()
    if normalized == "home":
        return "home"
    if normalized == "draw":
        return "draw"
    if normalized == "away":
        return "away"

    raise ValueError(
        f"Muestra #{index + 1}: actual_outcome='{value}' no es válido. "
        "Valores permitidos: home|draw|away."
    )


def _read_required_str(payload: dict[str, object], field: str, *, index: int) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Muestra #{index + 1}: campo requerido ausente o vacío: {field}.")
    return value.strip()


def _extract_context_payload(payload: dict[str, object], *, index: int) -> dict[str, object]:
    kickoff_raw = payload.get("kickoff_utc")
    kickoff_value: str | None
    if isinstance(kickoff_raw, datetime):
        kickoff_value = kickoff_raw.isoformat()
    elif isinstance(kickoff_raw, str):
        kickoff_value = kickoff_raw
    else:
        kickoff_value = None

    return {
        "match_id": _read_required_str(payload, "match_id", index=index),
        "competition": _read_required_str(payload, "competition", index=index),
        "season": _read_required_str(payload, "season", index=index),
        "kickoff_utc": _parse_kickoff_utc(kickoff_value),
        "home_team": _read_required_str(payload, "home_team", index=index),
        "away_team": _read_required_str(payload, "away_team", index=index),
    }


def _sample_from_mapping(payload: dict[str, object], *, index: int) -> BacktestSample:
    actual_outcome = _parse_actual_outcome(payload.get("actual_outcome"), index=index)

    context_raw = payload.get("context")
    if isinstance(context_raw, dict):
        context_payload = _extract_context_payload(context_raw, index=index)
    else:
        context_payload = _extract_context_payload(payload, index=index)

    return BacktestSample(
        context=MatchContext(**context_payload),
        actual_outcome=actual_outcome,
    )


def _load_backtest_samples_from_json(dataset_path: Path) -> list[BacktestSample]:
    try:
        data = json.loads(dataset_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido en '{dataset_path}': {exc.msg}.") from exc

    records: list[object]
    if isinstance(data, list):
        records = data
    elif isinstance(data, dict) and isinstance(data.get("samples"), list):
        records = data["samples"]
    else:
        raise ValueError(
            "Dataset JSON inválido. Se espera una lista de muestras o un objeto {'samples': [...]}"
        )

    if not records:
        raise ValueError("El dataset JSON no contiene muestras para backtest.")

    samples: list[BacktestSample] = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"Muestra #{index + 1}: cada entrada JSON debe ser un objeto.")
        samples.append(_sample_from_mapping(record, index=index))
    return samples


def _is_empty_csv_row(row: dict[str, str | None]) -> bool:
    return all(value is None or not value.strip() for value in row.values())


def _load_backtest_samples_from_csv(dataset_path: Path) -> list[BacktestSample]:
    with dataset_path.open("r", encoding="utf-8", newline="") as file_handle:
        reader = csv.DictReader(file_handle)
        fieldnames = [field for field in (reader.fieldnames or []) if field]
        missing = [field for field in _REQUIRED_BACKTEST_COLUMNS if field not in fieldnames]
        if missing:
            missing_fields = ", ".join(missing)
            raise ValueError(
                f"Dataset CSV inválido. Faltan columnas requeridas: {missing_fields}."
            )

        samples: list[BacktestSample] = []
        for index, row in enumerate(reader):
            if _is_empty_csv_row(row):
                continue
            payload: dict[str, object] = {
                key: "" if value is None else value
                for key, value in row.items()
            }
            samples.append(_sample_from_mapping(payload, index=index))

    if not samples:
        raise ValueError("El dataset CSV no contiene muestras para backtest.")
    return samples


def _load_backtest_samples(
    *,
    dataset_path: Path,
    input_format: str | None,
) -> list[BacktestSample]:
    if not dataset_path.exists():
        raise ValueError(f"El archivo de dataset no existe: {dataset_path}")
    if not dataset_path.is_file():
        raise ValueError(f"La ruta indicada no es un archivo: {dataset_path}")

    resolved_format = _resolve_input_format(dataset_path, input_format)
    if resolved_format == "json":
        return _load_backtest_samples_from_json(dataset_path)
    return _load_backtest_samples_from_csv(dataset_path)


def _write_backtest_report(output_path: Path, output_json: str) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(output_json, encoding="utf-8")


async def _run_backtest(args: argparse.Namespace) -> int:
    service: PredictionService | None = None
    try:
        service, telemetry = _build_service()
        samples = _load_backtest_samples(
            dataset_path=Path(args.dataset),
            input_format=args.input_format,
        )
        request = BacktestRequest(
            samples=samples,
            force_refresh=args.force_refresh,
            concurrency=args.concurrency,
        )

        response = await service.backtest(request)
        output_json = response.model_dump_json(indent=2)
        print(output_json)
        print(telemetry.snapshot().model_dump_json(indent=2))

        if args.output:
            output_path = Path(args.output)
            await asyncio.to_thread(_write_backtest_report, output_path, output_json)
            print(f"Reporte de backtest guardado en: {output_path}")

        return 0
    except ValueError as exc:
        print(f"Error de validación: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Error inesperado ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    finally:
        if service is not None:
            await service.aclose()


def _generate_benchmark_markdown(report: BenchmarkReport) -> str:
    lines = ["# Reporte de Benchmark", ""]
    lines.append(f"**Dataset:** `{report.config.dataset}`")
    lines.append(f"**Generado:** `{report.generated_at.isoformat()}`")
    lines.append(f"**Concurrencia:** `{report.config.concurrency}`")
    lines.append("")
    lines.append(
        "| Run Name | Succeeded | Failed | Accuracy | Avg Conf | Avg Brier | Avg LogLoss | ECE |"
    )
    lines.append(
        "|----------|-----------|--------|----------|----------|-----------|-------------|-----|"
    )
    sorted_results = sorted(report.results, key=lambda r: r.summary.accuracy, reverse=True)
    for result in sorted_results:
        s = result.summary
        name = result.name
        acc = f"{s.accuracy:.3f}"
        conf = f"{s.avg_confidence:.3f}"
        brier = f"{s.avg_brier_score:.3f}"
        logloss = f"{s.avg_log_loss:.3f}"
        ece = f"{s.ece:.3f}"
        lines.append(
            f"| {name} | {s.succeeded} | {s.failed} | {acc} | {conf} | "
            f"{brier} | {logloss} | {ece} |"
        )
    return "\n".join(lines)


def _read_benchmark_config(path_str: str) -> dict[str, object]:
    config_path = Path(path_str)
    if not config_path.is_file():
        raise ValueError(f"Archivo de configuración no encontrado: {path_str}")
    data = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("El archivo de configuración debe ser un objeto JSON.")
    return data


def _write_benchmark_report(
    out_dir_str: str, report_json: str, md_table: str
) -> None:
    out_dir = Path(out_dir_str)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "benchmark.json").write_text(report_json, encoding="utf-8")
    (out_dir / "benchmark.md").write_text(md_table, encoding="utf-8")


async def _run_benchmark(args: argparse.Namespace) -> int:
    try:
        config_data = await asyncio.to_thread(_read_benchmark_config, args.config)
        benchmark_config = BenchmarkConfig(**config_data)

        samples = _load_backtest_samples(
            dataset_path=Path(benchmark_config.dataset),
            input_format=benchmark_config.input_format,
        )

        results: list[BenchmarkRunResult] = []
        base_settings = get_settings().model_dump()

        for run in benchmark_config.runs:
            print(f"Ejecutando iteración: {run.name}...", file=sys.stderr)
            run_settings_dict = {**base_settings, **run.settings}
            run_settings = Settings(**run_settings_dict)

            service, _telemetry = _build_service(run_settings)
            try:
                request = BacktestRequest(
                    samples=samples,
                    force_refresh=benchmark_config.force_refresh,
                    concurrency=benchmark_config.concurrency,
                )

                response = await service.backtest(request)
            finally:
                await service.aclose()
            
            results.append(BenchmarkRunResult(
                name=run.name,
                summary=response.summary,
            ))

        report = BenchmarkReport(
            config=benchmark_config,
            results=results,
        )
        
        report_json = report.model_dump_json(indent=2)
        md_table = _generate_benchmark_markdown(report)

        print("\n" + md_table + "\n", file=sys.stdout)

        if benchmark_config.output_dir:
            await asyncio.to_thread(
                _write_benchmark_report,
                benchmark_config.output_dir,
                report_json,
                md_table,
            )
            print(f"Reporte exportado a: {benchmark_config.output_dir}", file=sys.stderr)

        return 0
    except ValueError as exc:
        print(f"Error de validación: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Error inesperado ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1


async def _run_demo(args: argparse.Namespace) -> int:
    try:
        output_dir = Path(args.output_dir)
        report_path = await asyncio.to_thread(run_live_demo, output_dir)
        print(f"Demo completada: {report_path}")
        return 0
    except ValueError as exc:
        print(f"Error de validación demo: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Error inesperado en demo ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    raw_args = list(argv) if argv is not None else sys.argv[1:]
    normalized_args = _normalize_cli_args(raw_args)
    args = parser.parse_args(normalized_args)

    if args.command is None:
        parser.print_help(sys.stderr)
        return 2

    if args.command == "predict":
        return asyncio.run(_run_prediction(args))
    if args.command == "backtest":
        return asyncio.run(_run_backtest(args))
    if args.command == "benchmark":
        return asyncio.run(_run_benchmark(args))
    if args.command == "demo":
        return asyncio.run(_run_demo(args))

    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
