# Active Context

## Current Goals

- Consolidar fase enterprise P1-P3 ya implementada (multi-proveedor real + SQLite history + endpoints de histórico)
- Continuar con P4-P7: paneles avanzados UI, jobs de export async/alerts, y upgrades de inteligencia predictiva
- Consolidar Fase 2: datos reales + calibración + riesgo + observabilidad
- Operar agentes LLM en modo local-only con observabilidad strict de readiness
- Operar comité de jueces LLM real (local-only) sobre Blackboard y mantener fallback seguro a mocks
- Mejorar agregación matemática del council con consenso robusto y amortiguación de outliers
- Consolidar trazabilidad/auditabilidad enterprise (request correlation + error contract + SLO endpoint)
- Consolidar evaluación longitudinal y backtesting por competición (base batch + drift ya disponible)
- Operar runner offline de backtest (JSON/CSV) para benchmarking recurrente y validación de calidad
- Preparar pipeline de datasets históricos para calibración periódica y reportes comparativos

## Current Blockers

- Sin bloqueos técnicos críticos
- Pendiente: disponibilidad del servidor local LLM (Ollama o endpoint OpenAI-compatible local) cuando `llm_primary_agents_enabled=true` o `llm_judge_agents_enabled=true`
- Pendiente: alimentar histórico suficiente para explotar al máximo métricas longitudinales (drift/backtesting)
