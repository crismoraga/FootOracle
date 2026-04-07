import os

readme_content = """<div align="center">
  <h1>🔮 FootOracle</h1>
  <p><strong>Plataforma Multiagente de Analítica Predictiva para Fútbol de Nivel Enterprise</strong></p>
  
  [![Python Version](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
  [![Code Style: Ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
  [![Checked with mypy](https://img.shields.io/badge/mypy-checked-2a6db2.svg)](https://mypy-lang.org/)
  [![Tests: Pytest](https://img.shields.io/badge/tests-passing-brightgreen.svg)](https://docs.pytest.org/en/latest/)
  [![Architecture: Multi-Agent](https://img.shields.io/badge/architecture-Multi--Agent-orange.svg)]()
  [![LLM: Local-First](https://img.shields.io/badge/LLM-Local--First-8A2BE2.svg)]()
</div>

<br>

**FootOracle** es un motor de predicción deportiva diseñado para entornos de alta disponibilidad (producción). Emplea un **council multiagente (8+8)** que balancea análisis profundo mediante LLMs y reglas determinísticas (fallback), integrando señales de mercado y evaluación de riesgos probabilísticos. 

Todo, con una directiva estricta de **Local-First AI** (Zero-Tokens / 100% Free).

---

## 📖 Tabla de Contenidos
1. [✨ Capacidades Principales](#-capacidades-principales)
2. [🏗 Arquitectura del Sistema](#-arquitectura-del-sistema)
3. [🚀 Puesta en Marcha (Quick Start)](#-puesta-en-marcha-quick-start)
4. [💻 Interfaces (API & CLI)](#-interfaces-api--cli)
5. [⚙️ Configuración (Environment)](#-configuración-environment)
6. [📊 Trazabilidad y Calidad](#-trazabilidad-y-calidad)
7. [🤝 Contribución](#-contribución)

---

## ✨ Capacidades Principales

- 🧠 **Council de Predicción Resiliente:** Arquitectura de *8 Agentes Primarios* y *8 Agentes Backup*. Si un primario falla o alucina, el backup lo mitiga garantizando latencia predecible.
- 🛡️ **Defensa Estricta y Tipado:** Contratos inmutables forzados por **Pydantic v2** (`extra="forbid"`). Adiós a las inyecciones y tipos ambiguos.
- 🌩️ **Data Pipelines Inteligentes:** Cache TTL integrado y fallback robusto. Incluye resolución por lógica difusa (**RapidFuzz**) para normalización de nombres de equipos en tiempo real.
- 📉 **Risk Engine & Calibración:** Ajuste contextual dinámico (momentum, lesiones) con limitación de desviación. Calibración directa contra probabilidades reales del mercado (Bookmaker Prior).
- 🧩 **100% Local LLM:** Operado vía `local-ollama` o `local-openai-compatible`. Garantiza privacidad total del análisis de datos.

---

## 🏗 Arquitectura del Sistema

```mermaid
graph TD
    Client[Cliente / CLI / API] --> API_Gateway[FastAPI Gateway]
    API_Gateway --> Cache[TTL Cache Layer]
    Cache --> Orchestrator{Council Orchestrator}
    
    Orchestrator --> Data[Match Data Service]
    Data --> API_FB[(API-Football / Mock)]
    
    Orchestrator --> LLM_Prim[Agentes Primarios LLM]
    LLM_Prim -.Fallback.-> LLM_Back[Agentes Backup Determinísticos]
    
    LLM_Prim --> Calib[Risk Engine & Calibración]
    LLM_Back --> Calib
    
    Calib --> Monitor[Telemetría y Auditoría JSONL]
    Monitor --> Resp[Prediction Output & SLOs]
```

---

## 🚀 Puesta en Marcha (Quick Start)

### 1. Requisitos Previos
- **Python 3.12+**
- **[uv](https://github.com/astral-sh/uv)** (Gestor de dependencias ultrarrápido).

### 2. Instalación y Ejecución

```bash
# 1. Instalar dependencias
uv sync --all-groups

# 2. Renombrar variables de entorno y ajustarlas
cp .env.example .env

# 3. Validar calidad de código y tests (Enterprise standard)
uv run ruff check src tests
uv run mypy src
uv run pytest

# 4. Levantar servidor API FastAPI
uv run uvicorn footoracle.app:create_app --factory --reload
```

---

## 💻 Interfaces (API & CLI)

### 📡 Endpoints API (REST)

| Método | Endpoint | Descripción |
|---|---|---|
| `GET` | `/health` | Estado general, provider activo y status de agentes LLM. |
| `GET` | `/health/ready` | Diagnóstico detallado por componente (Readiness Probe). |
| `POST` | `/v1/predictions?force_refresh=true`| Devuelve la predicción enriquecida, riesgos y telemetría. |
| `POST` | `/v1/evaluation/batch` | Envía múltiples contextos y obtiene métricas agregadas. |
| `POST` | `/v1/evaluation/backtest` | Valida calidad probabilística histórica (accuracy, Brier, ECE).|
| `GET` | `/v1/system/metrics` | Snapshot detallado de estabilidad y drift. |
| `GET` | `/v1/observability/slo`| Indicadores de nivel de servicio (SLO: p95, p99, error_rate).|

### 🖥️ Consola de Comandos (CLI)

Ejecuta inferencias y validaciones masivas sin necesidad de la API web.

**Predicción Individual:**
```bash
uv run python -m footoracle predict \
  --match-id EPL-ARS-MCI-2026-04-06 \
  --competition "Premier League" \
  --season 2025/2026 \
  --home-team Arsenal \
  --away-team "Manchester City"
```

**Backtesting Offline Masivo:**
```bash
# Formato JSON o CSV
uv run python -m footoracle backtest \
  --dataset datasets/backtest.csv \
  --input-format csv \
  --concurrency 6 \
  --output artifacts/report.json
```

---

## ⚙️ Configuración (Environment)

Edita tu archivo `.env` para personalizar la operación. 

| Variable Principal | Valores Comunes | Explicación |
|---|---|---|
| `FOOTORACLE_DATA_PROVIDER` | `mock`, `api-football` | Fuente primaria de datos del partido. |
| `FOOTORACLE_LLM_PRIMARY_AGENTS_ENABLED` | `true`, `false` | Activa inferencia LLM para agentes primarios. |
| `FOOTORACLE_MODEL_PROVIDER` | `local-ollama`, `mock` | Motor de análisis cognitivo subyacente. |
| `FOOTORACLE_AUDIT_LOG_ENABLED` | `true`, `false` | Guarda *JSONL logs* de cada predicción. |
| `FOOTORACLE_EVALUATION_BATCH_CONCURRENCY` | `6` (int) | Límite asíncrono para colas en backtesting o batch. |

---

## 📊 Trazabilidad y Calidad

FootOracle cumple con métricas enterprise completas:

- **Correlación Transaccional:** Uso implícito e ininterrumpido de `X-Request-ID`.
- **Registro Fijo de Auditoría:** Las inferencias pueden ser persistidas en formato `JSONL` (`FOOTORACLE_AUDIT_LOG_PATH`).
- **Control de Inestabilidad (Drift):** Telemetría continua analizando `drift_p95_window` y la calibración.
- **Backtesting Integrado:** Soporte nativo para Brier Score, Log-Loss y Expected Calibration Error (ECE).

---

## 🤝 Contribución

Nos tomamos la ingeniería en serio (SOLID, DRY, KISS). Revisa [CONTRIBUTING.md](./CONTRIBUTING.md) para conocer nuestros Code Standards (Python tipado, Ruff strict, Mypy) y reglas de Pull Requests.
"""

with open('README.md', 'w', encoding='utf-8') as f:
    f.write(readme_content)
