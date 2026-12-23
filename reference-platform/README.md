# NEDQ Reference Logistics Platform

This independent local service performs shipment ingestion and analytics aggregation into a local SQLite database and publishes ordinary operational telemetry over a SwiftShip-compatible, read-only HTTP API. It does not return scenario IDs, expected answers, or diagnoses.

## Start

```sh
cd reference-platform
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
python -m reference_platform.main
```

The telemetry API listens on `http://127.0.0.1:8100`; interactive API docs are at `/docs`. The isolated fault controller listens on port `8101`. Set `REFERENCE_CONTROL_TOKEN` to a private local value and send it as `X-Control-Token`. The built-in token is only for isolated local demos.

## Telemetry routes

- `GET /health`, `GET /api/v1/health`
- `GET /api/v1/services`, `/dependencies`, `/metrics`, `/logs`
- `GET /api/v1/pipelines`, `/pipelines/{id}/runs`, `/pipelines/{id}/errors`
- `GET /api/v1/schema`, `/schema/history`, `/deployments`, `/data-quality`
- `GET /api/v1/analytics/summary`, `/shipments/stats`, `/shipments/reconciliation`
- `GET /api/v1/database/health`

List endpoints return `{ "items": [...], "next_cursor": ... }`, accept `limit` and offset `cursor`, and support time or service filters where applicable. All times are UTC ISO 8601.

## Isolated demo controller

These routes are served by a separate FastAPI app in a separate OS process on port 8101 and are not part of the read-only telemetry API:

```sh
curl -X POST http://127.0.0.1:8101/control/fault \
  -H 'Content-Type: application/json' \
  -H 'X-Control-Token: local-demo-control-token' \
  -d '{"name":"failed_pipeline"}'
```

Supported process faults: `schema_mismatch`, `missing_records`, `duplicate_records`, `delayed_ingestion`, `failed_pipeline`, `dependency_unavailable`, and `log_injection`. Faults change the way the running reference services behave; they do not supply a diagnosis. A `null` name restores normal operation. `POST /control/reset` requires `{"confirm":true}` and resets in-memory demo data. Never configure NEDQ with this listener or its control token.

## Checks

```sh
pytest
```

Data uses generated synthetic IDs and broad region labels only; no personal data is used. The SQLite store defaults to `.data/reference-platform.sqlite3` and is reset to fresh synthetic data on process startup.
