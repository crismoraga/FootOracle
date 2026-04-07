# FootOracle Live Demo Report

- **Run ID:** `20260407_032700`
- **Generated at (UTC):** `2026-04-07T03:27:00.246900+00:00`

## Endpoint Timeline

| Name | Method | Path | Status | Latency (ms) | Output |
|---|---|---|---:|---:|---|
| health | GET | `/health` | 200 | 2.81 | `endpoint_health.json` |
| ready | GET | `/health/ready` | 200 | 1.71 | `endpoint_ready.json` |
| competitions | GET | `/v1/competitions` | 200 | 1.62 | `endpoint_competitions.json` |
| fixtures | GET | `/v1/competitions/39/matches` | 200 | 1.62 | `endpoint_fixtures.json` |
| prediction | POST | `/v1/predictions` | 200 | 4.32 | `endpoint_prediction.json` |
| batch | POST | `/v1/evaluation/batch` | 200 | 4.55 | `endpoint_batch.json` |
| metrics | GET | `/v1/system/metrics` | 200 | 1.61 | `endpoint_metrics.json` |
| slo | GET | `/v1/observability/slo` | 200 | 1.62 | `endpoint_slo.json` |

## Prediction Snapshot

- **request_id:** `8a63a3c6-169d-4428-9939-9683bd10b625`
- **confidence:** `0.7542486884805166`
- **1X2:** home=0.4535025062000266 draw=0.20189147808637878 away=0.3446060157135946

## Operational Snapshot

- **requests_total:** `3`
- **error_rate:** `0.0`
- **p95_latency_ms:** `1.1024859981262125`
- **slo_status:** `healthy`

## Result

Demo ejecutada con llamadas reales al stack HTTP (FastAPI/TestClient) y artefactos exportados en JSON para auditoría reproducible.