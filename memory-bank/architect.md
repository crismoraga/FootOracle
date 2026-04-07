# FootOracle: System Architect

## Overview

FootOracle se implementa como una arquitectura modular orientada a servicios con un council multiagente de predicción y validación cruzada. La primera versión prioriza robustez de contratos, observabilidad inicial y despliegue incremental.

## Architectural Decisions

1. **UV-only Toolchain**
   - Se utiliza `uv` para resolver dependencias, crear entorno y ejecutar tests/lint.
   - Rationale: reproducibilidad, velocidad y cumplimiento explícito del requerimiento del proyecto.

2. **Hexagonal-lite Separation**
   - `contracts.py` (dominio y esquemas), `orchestration/` (council), `services/` (casos de uso), `app.py` (adaptador HTTP), `cli.py` (adaptador CLI).
   - Rationale: desacoplar lógica de negocio del transporte y facilitar pruebas.

3. **Council with Backup Validation**
   - Cada rol primario se valida con un rol backup; se corrigen incoherencias y se registra auditoría por agente.
   - Rationale: reducir riesgo de alucinaciones y aumentar confiabilidad de salida.

4. **Deterministic Mock Primaries for Phase 1**
   - Primarios mock determinísticos para habilitar testeo y contratos antes de integrar LLMs reales.
   - Rationale: acelerar feedback de arquitectura sin dependencia inmediata de proveedores externos.

5. **Agent Lightning as Optional Runtime Adapter**
   - Integración detectada en runtime mediante `LightningRuntimeAdapter` sin bloquear entorno local.
   - Rationale: compatibilidad incremental y tolerancia a entornos sin instalación completa.

6. **Data Layer with Resilient Fallback**
   - `MatchDataService` usa proveedor primario (`api-football` o `mock`) con fallback automático a `mock`.
   - Rationale: garantizar continuidad de predicción ante fallos de red/API.

7. **Risk + Calibration by Design**
   - Se incorpora calibración por prior de mercado y risk engine para incertidumbre operativa.
   - Rationale: reducir sobreconfianza y mejorar decisiones downstream.

8. **Operational Telemetry Endpoint**
   - Métricas de requests, caché, fallback, calibración y latencia promedio en `/v1/system/metrics`.
   - Rationale: observabilidad inmediata para operación y troubleshooting.

9. **Multi-Provider Real Data Chain**
   - Se añadió `football-data.org` como proveedor real adicional y estrategia `real-auto` con prioridad configurable.
   - Rationale: aumentar disponibilidad operativa y minimizar dependencia de una sola API externa.

10. **Prediction History Persistence (SQLite)**
   - Las predicciones se registran en `prediction_history.sqlite3` y se exponen por endpoints de histórico, comparación y exportación.
   - Rationale: habilitar análisis longitudinal enterprise, auditoría reproducible y consumo BI sin infraestructura pesada.



































































