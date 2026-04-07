# System Patterns

## Architectural Patterns

- **Council Pattern (Blackboard + Judge Committee):** los primarios generan opinión en paralelo y los jueces evalúan/corrigen sobre estado compartido (`BlackboardState`).
- **Service Layer Pattern:** `PredictionService` encapsula caching TTL + coordinación del orquestador.
- **Adapter Pattern:** HTTP (`app.py`) y CLI (`cli.py`) consumen el mismo servicio.

## Design Patterns

- **Strategy-like Agent Composition:** primarios y jueces inyectables por fábrica, con fallback mock o modo LLM local.
- **Fail-safe Fallback:** cuando un primario falla/timeout, se usa opinión neutral controlada.
- **Robust Consensus Aggregation:** combinación ponderada por confianza + score de consistencia interna, con trimming de outliers cuando hay suficientes opiniones.
- **In-Flight Deduplication:** `PredictionService` deduplica requests concurrentes del mismo contexto para evitar trabajo duplicado bajo carga.
- **Lifecycle-safe Resource Management:** servicios/orquestador/providers exponen `aclose` y se cierran en shutdown/lifecycles.
- **Real Provider Chain:** `MatchDataService` implementa failover real->real (`api-football`/`football-data`) y solo permite fallback mock fuera de producción.
- **SQLite Operational History:** cada predicción se persiste como evento consultable/exportable para análisis de comparación y trazabilidad temporal.

## Common Idioms

- Pydantic v2 con `extra="forbid"` y validadores de consistencia.
- Async orchestration con `asyncio.gather` + `wait_for`.
- Cache TTL en memoria para evitar recomputación en requests repetidos.
- Providers LLM local-only con retry exponencial y parseo JSON robusto para salidas estructuradas.
- Pooling HTTP persistente (`httpx.AsyncClient`) en providers de datos y LLM para reducir overhead de conexión.
