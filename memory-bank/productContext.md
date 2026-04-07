# Product Context

## Overview

FootOracle es una plataforma de predicción de fútbol basada en council multiagente (primarios + jueces), con enfoque local-first para LLM y estándares enterprise de trazabilidad, observabilidad y resiliencia.

## Core Features

- Predicción probabilística 1X2 con calibración y evaluación de riesgo.
- Orquestación Blackboard + comité de jueces para robustez de consenso.
- Capa de datos multi-proveedor real (`api-football`, `football-data.org`) con failover real->real y fallback mock solo fuera de producción.
- Historial persistente en SQLite con endpoints de consulta, comparación y exportación (`jsonl`/`csv`).
- Evaluación batch y backtesting integrado con métricas de calidad probabilística (accuracy, Brier, log-loss, ECE).

## Technical Stack

- Python 3.12, FastAPI, Pydantic v2, httpx, tenacity, structlog.
- Streamlit para UI operativa.
- SQLite para persistencia de historial de predicciones.
- Pytest + Ruff + Mypy en modo estricto para calidad continua.