# Progress

## Done

- [x] Implementar proveedor real adicional `football-data.org` (`FootballDataOrgProvider`) con resiliencia HTTP, retry y normalización fuzzy de equipos
- [x] Extender `MatchDataService` a cadena multi-proveedor real (`api-football` + `football-data`) con fallback real->real y mock solo fuera de producción
- [x] Ampliar configuración (`Settings`) para `data_provider=football-data|real-auto`, prioridad de proveedor real y nuevas llaves/base URLs
- [x] Expandir `/health/ready` para readiness granular en `api-football`, `football-data` y `real-auto`
- [x] Añadir persistencia SQLite de historial (`PredictionHistoryStore`) y registrar eventos de predicción (cache hit/miss, force refresh, probabilidades)
- [x] Exponer endpoints enterprise de histórico: `/v1/predictions/history`, `/v1/predictions/compare`, `/v1/predictions/history/export`
- [x] Actualizar `.env`/`.env.example` y `README.md` para nuevas capacidades de proveedores y histórico
- [x] Añadir cobertura de tests para historial y guardrails ampliados (`53 passed` total)
- [x] Revalidar calidad final tras expansión P1-P3 (`ruff`: OK, `mypy`: OK, `pytest`: 53 passed)

- [x] Implementar guardrails de producción real-data-only: `env=production` ahora exige `data_provider=api-football` y API key válida
- [x] Endurecer `/health/ready` para reflejar requisito explícito de proveedor real en producción
- [x] Deshabilitar fallback mock en `MatchDataService` cuando `env=production` (se eleva `DataProviderError` ante caída del proveedor real)
- [x] Añadir suite `tests/test_production_data_guardrails.py` (validación de settings, readiness y fallback policy)
- [x] Validar cambios P0 con `pytest` completo (`49 passed`) + `ruff`/`mypy` en archivos modificados

- [x] Bootstrap Python con `uv` (`pyproject.toml`, `.venv`, deps runtime/dev)
- [x] Crear núcleo `src/footoracle` (settings, contratos tipados, logging)
- [x] Implementar council multiagente (8 primarios + 8 backups)
- [x] Implementar validador defensivo y agregación por confianza
- [x] Exponer API FastAPI (`/health`, `/v1/predictions`)
- [x] Añadir CLI inicial de predicción
- [x] Añadir tests iniciales (health, contrato, corrección backup)
- [x] Pasar lint (`ruff check`) y tests (`pytest`) en verde
- [x] Implementar capa `data/` con `api-football` + fallback resiliente a `mock`
- [x] Añadir calibración probabilística con prior de mercado
- [x] Incorporar motor de riesgo (`risk engine`) con flags de incertidumbre
- [x] Exponer observabilidad operativa (`/v1/system/metrics`)
- [x] Añadir tests avanzados (riesgo/evidencia/métricas)
- [x] Validar `ruff + pytest + mypy` en verde
- [x] Integrar innovación de matching difuso con `RapidFuzz` en provider real
- [x] Implementar primarios LLM especializados por rol (con fallback seguro)
- [x] Conectar factory de agentes en API/CLI y health/readiness
- [x] Añadir tests de agentes LLM y factory (`10 passed`)
- [x] Migrar providers LLM a enfoque local-first sin tokens (`local-ollama` y `local-openai-compatible`)
- [x] Endurecer `/health/ready` en modo strict para disponibilidad real de proveedor local LLM
- [x] Alinear `.env` y `.env.example` a configuración local-only (sin `openai` legacy)
- [x] Actualizar y ampliar tests de factory/health para nueva estrategia local
- [x] Eliminar dependencia directa `openai` del proyecto y regenerar lockfile
- [x] Validar cierre técnico en verde (`pytest`: 13 passed, `ruff`: OK, `mypy`: OK)
- [x] Implementar trazabilidad extremo a extremo con `X-Request-ID` + `request_id` en predicciones
- [x] Añadir esquema de error API estructurado (`error_code`, `message`, `request_id`, `details`, `timestamp`)
- [x] Endurecer validaciones de `MatchContext` (timezone, sanitización y equipos distintos)
- [x] Extender observabilidad con percentiles de latencia (p95/p99), error_rate, fallback_rate y endpoint `/v1/observability/slo`
- [x] Mejorar robustez/UX de CLI (help descriptivo, parseo ISO8601 robusto y códigos de salida)
- [x] Añadir tests de trazabilidad, errores, SLO y CLI (suite total: `20 passed`)
- [x] Integrar ajuste algorítmico de momentum contextual (forma + lesiones) en pipeline de predicción
- [x] Exponer y testear `momentum_shift` como señal auditable del modelo
- [x] Revalidar calidad final con suite ampliada (`pytest`: 22 passed, `ruff`: OK, `mypy`: OK)
- [x] Implementar evaluación batch (`/v1/evaluation/batch`) con resumen agregado y errores parciales
- [x] Añadir métricas de drift y estabilidad por ventana temporal (`drift_avg/p95`, `confidence_avg/stddev`)
- [x] Exponer y testear señales de drift en `/v1/system/metrics` y endpoint SLO
- [x] Revalidar calidad final post-iteración (`pytest`: 25 passed, `ruff`: OK, `mypy`: OK)
- [x] Implementar backtesting probabilístico (`/v1/evaluation/backtest`) con `actual_outcome`
- [x] Añadir métricas de calidad de probabilidad en backtest (accuracy, brier, log-loss, ECE)
- [x] Extender telemetría con contadores de runs/samples/success/fail de backtest
- [x] Añadir tests de métricas y endpoint de backtesting (suite total: `29 passed`)
- [x] Implementar auditoría persistente JSONL por predicción (`audit_log_enabled`, `audit_log_path`)
- [x] Añadir test de escritura de auditoría con path configurable (enabled/disabled)
- [x] Revalidar calidad final post-Tier1 (`pytest`: 31 passed, `ruff`: OK, `mypy`: OK)
- [x] Implementar runner offline de backtest en CLI (`footoracle backtest`) con carga JSON/CSV y salida opcional a archivo
- [x] Mantener compatibilidad legacy de CLI (`footoracle --match-id ...`) con normalización automática a subcomando `predict`
- [x] Añadir cobertura de tests CLI para dataset loading (JSON plano, JSON nested, CSV y errores de formato)
- [x] Revalidar calidad tras runner offline (`pytest`: 36 passed, `ruff`: OK, `mypy`: OK)
- [x] Migrar orquestación a Blackboard + comité de jueces (mock/LLM local) con wiring completo en API/CLI/factory
- [x] Implementar jueces LLM reales local-only (Ollama/OpenAI-compatible) con parseo JSON robusto y fallback seguro
- [x] Mejorar consenso matemático con ponderación por consistencia y amortiguación de outliers
- [x] Hardenizar rendimiento: pooling HTTP persistente, cierre limpio de recursos (`aclose`) y deduplicación de requests in-flight
- [x] Expandir pruebas enterprise con casos de resiliencia/concurrencia y cobertura de juez LLM/consenso
- [x] Crear UI Streamlit profesional (`ui/app.py`) con flujo competición/partido/predicción y panel de auditoría
- [x] Actualizar documentación y configuración (`README`, `.env`, `.env.example`) para nuevas capacidades
- [x] Revalidar calidad final post-fase (`pytest`: 43 passed, `ruff`: OK, `mypy`: OK)
- [x] Implementar runner de demo en vivo reproducible (`footoracle demo`) con exportación de evidencia (`report.md`, `recording.log`, `endpoint_*.json`)
- [x] Ejecutar demo real y publicar artefacto verificable en `artifacts/demo/run_20260407_032327/live_demo_report.md`
- [x] Revalidar calidad final absoluta (`pytest`: 44 passed, `ruff`: OK, `mypy`: OK)

## Doing

- [ ] Ningún bloqueo crítico activo

## Next

- [ ] Añadir paneles avanzados en UI (backtest y métricas SLO en tiempo real)
- [ ] Profundizar observabilidad por fase (latencia data/orchestrator/calibración/auditoría)

- [x] Refactorizar documentación (README.md, CONTRIBUTING.md) a estándar enterprise y Ultra-Profesional
