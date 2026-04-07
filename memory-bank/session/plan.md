## Plan: FootOracle Enterprise Real-Data Roadmap

Evolucionar FootOracle a plataforma enterprise **real-data-only** en producción, priorizando primero la eliminación de mocks en runtime productivo (decisión confirmada), luego persistencia/history/alerting/comparator/export con SQLite inicial, y finalmente la capa avanzada de inteligencia predictiva.

**Steps**
1. **Fase P0 — Enforzar “real-data-only” en producción (bloqueante)**
   1.1 Endurecer configuración para prohibir `data_provider=mock` cuando `env=production` (*bloqueante*).
   1.2 Separar explícitamente modos `dev/test` (con mock permitido) de `production` (solo proveedores reales).
   1.3 Ajustar readiness para fallar si no hay proveedor real operativo o credenciales válidas (*depends on 1.1*).
   1.4 Añadir pruebas de guardrail (settings + health/ready + fallback behavior) (*depends on 1.2, 1.3*).

2. **Fase P1 — Malla multi-proveedor de APIs oficiales gratuitas (bloqueante funcional)**
   2.1 Definir strategy routing por competición/fuente con prioridades y políticas de failover real-real (sin mock en prod).
   2.2 Integrar formalmente proveedores gratis oficiales priorizados: API-Football (free), football-data.org (free), TheSportsDB (free), OpenLigaDB (open).
   2.3 Añadir provider de dataset offline (StatsBomb Open Data) para enriquecimiento/backtesting, no como feed live.
   2.4 Incorporar tracking de cuota y rate-limit headers por proveedor + circuit breaker + backoff adaptativo (*depends on 2.2*).
   2.5 Normalizar IDs/equipos/competiciones entre proveedores (resolver canónico) (*parallel with 2.4*).

3. **Fase P2 — Persistencia base (SQLite primero) para historia y operaciones**
   3.1 Crear capa `persistence` con repositorios tipados (predictions, outcomes, alerts, alert_events, exports_jobs, backtest_runs).
   3.2 Definir migraciones iniciales e índices para queries por competición/fecha/match_id.
   3.3 Persistir predicciones en cada inferencia (con request_id, provider used, risk, calibration metadata).
   3.4 Habilitar actualización de outcome real para evaluación longitudinal (*depends on 3.1*).

4. **Fase P3 — Endpoints enterprise (history/comparator/export/alerts)**
   4.1 Exponer `GET /v1/predictions/history` con filtros y paginación.
   4.2 Exponer `GET /v1/predictions/compare` (A/B entre predicciones).
   4.3 Exponer export async (`POST /v1/predictions/export`, `GET /v1/predictions/export/{job_id}`).
   4.4 Exponer CRUD de alertas + eventos (`/v1/alerts*`) con reglas por confidence/risk/drift.
   4.5 Añadir series temporales de observabilidad (`/v1/system/metrics/timeseries`) (*depends on 3.1*).

5. **Fase P4 — Dashboard avanzado en Streamlit (real-time + operaciones)**
   5.1 Añadir vistas: Live Ops, History, Comparator, Alerts Center, Exports.
   5.2 Integrar polling seguro para SLO/metrics y estados UX completos (`loading/error/empty`).
   5.3 Añadir trazabilidad operativa por predicción (provider chain, fallback real-real, cuota residual).
   5.4 Añadir panel de backtest history y comparación de runs (*depends on 4.5*).

6. **Fase P5 — Inteligencia predictiva avanzada (después de estabilidad de datos/plataforma)**
   6.1 Enriquecer features temporales/contextuales (fatiga, fase de temporada, volatilidad).
   6.2 Extender consenso robusto (outlier handling adaptativo + disagreement scoring entre jueces).
   6.3 Introducir ensemble plug-in architecture (sin romper contratos API actuales).
   6.4 Mejorar calibración adaptativa y bandas de incertidumbre para salida enterprise (*depends on 6.2*).

7. **Fase P6 — Documentación técnica y runbooks completos**
   7.1 Publicar documentación API operativa (historia, alertas, export, comparator).
   7.2 Añadir runbook de incidentes (rate-limit exhaustion, provider outage, schema drift).
   7.3 Añadir guía de operación de cuotas y política de selección de proveedor por competición.

**Relevant files**
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\settings.py` — guardrails de entorno y proveedor.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\app.py` — readiness, nuevos endpoints enterprise.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\contracts.py` — contratos de history/alerts/exports/comparator.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\data\providers\base.py` — expansión del protocolo multi-proveedor.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\data\providers\api_football.py` — cuota, headers, cobertura.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\data\providers\mock.py` — restricción a dev/test.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\data\service.py` — routing/failover real-real + cache + circuit breaker.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\services\prediction_service.py` — persistencia de inferencias, comparator hooks.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\observability\telemetry.py` — timeseries y métricas operativas por proveedor.
- `C:\Users\Cris\Desktop\FootOracle\ui\app.py` — nuevas vistas de operaciones enterprise.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\cli.py` — comandos de export/history/backtest compare.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\orchestration\council.py` — upgrades de consenso y disagreement.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\analysis\calibration.py` — calibración adaptativa.
- `C:\Users\Cris\Desktop\FootOracle\src\footoracle\analysis\risk.py` — nuevas señales de riesgo enterprise.
- `C:\Users\Cris\Desktop\FootOracle\tests\` — suites nuevas por fase (settings/app/data/persistence/ui/orchestration).
- `C:\Users\Cris\Desktop\FootOracle\README.md` — documentación de operación y matrix de proveedores.

**Verification**
1. Validar P0 con tests de configuración/readiness: en prod nunca debe arrancar con mock.
2. Ejecutar integración de proveedores con pruebas de cuota/rate-limit y fallback real-real.
3. Verificar persistencia SQLite con escenarios de alta inserción + filtros + paginación.
4. Verificar endpoints history/comparator/export/alerts con pruebas de contrato y regresión.
5. Verificar dashboard con pruebas manuales guiadas (live ops, history, comparator, alerts).
6. Revalidar calidad predictiva con batch/backtest (accuracy, Brier, log-loss, ECE) antes/después de P5.
7. Validar SLO operacional (p95/p99, error_rate, fallback_rate, cache-hit) y alertas de umbral.

**Decisions**
- APIs objetivo inmediato: **solo oficiales con disponibilidad gratuita permanente**.
- Prioridad de ejecución: **P0 real-data-only production first**.
- Persistencia inicial: **SQLite first** (migrable a PostgreSQL en fase posterior).
- Mantener compatibilidad retroactiva de contratos actuales; cambios nuevos serán aditivos.

**API Scope (gratis oficial validado)**
- **API-Football**: free plan, 100 requests/day + límites por minuto via headers.
- **football-data.org**: free forever, 10 calls/minute (y 100/24h para no autenticados).
- **TheSportsDB**: free, 30 requests/minute (premium opcional no requerido para fase gratis).
- **OpenLigaDB**: API abierta sin autenticación, datos comunitarios bajo ODbL.
- **StatsBomb Open Data**: dataset abierto para research/backtest (no feed live transaccional).

**Scope boundaries**
- Incluido: eliminación de mock en prod, multi-proveedor gratis, history/alerts/comparator/export, dashboard enterprise y documentación operativa.
- Excluido por ahora: despliegue cloud administrado, costos de proveedores pagos, y breaking changes de API pública.

**Further Considerations**
1. Definir umbral mínimo de cobertura por competición para decidir proveedor primario/secundario automáticamente.
2. Definir política de degradación cuando todas las fuentes live fallen (rechazo explícito vs cached-only mode).
3. Preparar ruta de migración SQLite → PostgreSQL sin romper repositorios ni contratos.
