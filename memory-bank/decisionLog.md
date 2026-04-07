# Decision Log

| Date | Decision | Rationale |
| ------ | ---------- | ----------- |
| 2026-04-07 | Introducir cadena multi-proveedor real (`api-football` + `football-data.org`) con `real-auto` y prioridad configurable | Aumentar resiliencia operativa y reducir riesgo de indisponibilidad de una sola API en producción sin relajar política real-data-only |
| 2026-04-07 | Persistir histórico de predicciones en SQLite y exponer endpoints de histórico/comparación/export | Habilitar trazabilidad longitudinal, análisis de drift por partido y operaciones enterprise de auditoría/exportación |
| 2026-04-06 | Endurecer modo producción a real-data-only (sin `mock` ni fallback mock) | Evitar degradación silenciosa de calidad/datos en entorno productivo y garantizar trazabilidad operativa ante fallo del proveedor real |
| 2026-04-06 | Adoptar `uv` como única herramienta Python del proyecto | Cumplir requerimiento explícito, mejorar reproducibilidad y tiempos de CI local |
| 2026-04-06 | Implementar council 8+8 (primario + backup por rol) | Aumentar robustez y reducir riesgo de salidas inconsistentes/alucinadas |
| 2026-04-06 | Empezar con agentes mock determinísticos antes de LLM reales | Permitir testeo temprano de contratos y orquestación sin dependencia externa |
| 2026-04-06 | Integrar Agent Lightning mediante adaptador opcional | Habilitar evolución incremental sin bloquear entornos no preparados |
| 2026-04-06 | Añadir capa de datos real con fallback (`api-football` -> `mock`) | Asegurar continuidad del servicio aunque falle la fuente externa |
| 2026-04-06 | Implementar calibración con prior de mercado y risk engine | Reducir sobreconfianza y mejorar robustez de decisiones en producción |
| 2026-04-06 | Incorporar telemetría operativa y endpoint de métricas | Habilitar observabilidad y diagnóstico de rendimiento/caché/fallback |
| 2026-04-06 | Adoptar `RapidFuzz` para matching de nombres de equipos | Incrementar precisión de resolución de IDs en proveedores reales |
| 2026-04-06 | Introducir primarios LLM opcionales con factory y fallback mock | Evolucionar hacia razonamiento especializado sin comprometer resiliencia operativa |
| 2026-04-06 | Migración estricta a LLM local-only (`local-ollama`/`local-openai-compatible`) sin alias `openai` | Cumplir objetivo 100% free sin tokens externos, reducir dependencia de terceros y endurecer readiness operativo |
| 2026-04-06 | Estandarizar trazabilidad por solicitud con `X-Request-ID` en API y `request_id` en `PredictionOutput` | Mejorar auditabilidad, correlación de logs y debugging en producción |
| 2026-04-06 | Introducir error contract unificado para API (`ApiErrorResponse`) | Evitar errores opacos, facilitar integración cliente y soporte operacional |
| 2026-04-06 | Publicar endpoint SLO (`/v1/observability/slo`) con p95/p99/error_rate/fallback_rate | Alinear el servicio a operación enterprise medible con señales de salud accionables |
| 2026-04-06 | Añadir ajuste de momentum contextual (forma + lesiones) con desplazamiento limitado y trazable | Mejorar sensibilidad predictiva a señales recientes sin perder estabilidad ni auditabilidad |
| 2026-04-06 | Incorporar endpoint batch de evaluación con ejecución concurrente controlada | Habilitar benchmarking operativo y análisis de lotes sin scripts externos ad-hoc |
| 2026-04-06 | Medir drift probabilístico por `match_id` y estabilidad de confianza en telemetría | Detectar inestabilidad temporal del sistema y anticipar degradación de comportamiento |
| 2026-04-06 | Exponer backtesting probabilístico por API con outcomes reales y métricas de calibración | Permitir validación cuantitativa continua del modelo sin pipeline externo, acelerando iteración y gobierno de modelo |
| 2026-04-06 | Persistir auditoría operacional por predicción en JSONL configurable | Mejorar compliance, trazabilidad post-mortem y reproducibilidad operativa sin dependencias externas |
| 2026-04-06 | Implementar runner offline de backtest en CLI con soporte JSON/CSV y salida exportable | Habilitar benchmarking recurrente en operación sin depender de scripts ad-hoc ni llamadas manuales a API |
| 2026-04-06 | Mantener compatibilidad retroactiva del CLI legacy (`--match-id ...`) al introducir subcomandos | Evitar ruptura operativa en flujos existentes mientras se evoluciona a interfaz CLI más escalable |
| 2026-04-06 | Rediseño de README.md e introducción de CONTRIBUTING.md | Mejorar Onboarding, UX de repositorio y alinear estética técnica con estándares de nivel Enterprise e ingenieros de clase mundial |
