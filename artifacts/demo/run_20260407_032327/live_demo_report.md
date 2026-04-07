# FootOracle Live Demo Report

- **Run ID:** `20260407_032327`
- **Generated at (UTC):** `2026-04-07T03:23:27.840044+00:00`

## Endpoint Timeline

| Name | Method | Path | Status | Latency (ms) | Output |
|---|---|---|---:|---:|---|
| health | GET | `/health` | 200 | 2.79 | `endpoint_health.json` |
| ready | GET | `/health/ready` | 200 | 1.74 | `endpoint_ready.json` |
| competitions | GET | `/v1/competitions` | 200 | 1.56 | `endpoint_competitions.json` |
| fixtures | GET | `/v1/competitions/39/matches` | 200 | 2.19 | `endpoint_fixtures.json` |
| prediction | POST | `/v1/predictions` | 200 | 4.19 | `endpoint_prediction.json` |
| batch | POST | `/v1/evaluation/batch` | 200 | 4.96 | `endpoint_batch.json` |
| metrics | GET | `/v1/system/metrics` | 200 | 1.53 | `endpoint_metrics.json` |
| slo | GET | `/v1/observability/slo` | 200 | 1.87 | `endpoint_slo.json` |

## Prediction Snapshot

- **request_id:** `335be38d-0e8c-4a7d-b9c8-286c6f99dbf4`
- **confidence:** `0.7542486884805166`
- **1X2:** home=0.4535025062000266 draw=0.20189147808637878 away=0.3446060157135946

## Operational Snapshot

- **requests_total:** `3`
- **error_rate:** `0.0`
- **p95_latency_ms:** `1.041857200107188`
- **slo_status:** `healthy`

## Result

Demo ejecutada con llamadas reales al stack HTTP (FastAPI/TestClient) y artefactos exportados en JSON para auditoría reproducible.