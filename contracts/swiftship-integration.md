# SwiftShip Read-Only Integration Contract

This contract describes the telemetry interface expected by NEDQ. It is independent of SwiftShip internals and can be implemented by another authorised data platform. NEDQ reads observations through HTTP `GET` requests only. It does not receive, use, or expose credentials to the investigation model.

## Connection and authentication

Configure an explicit base URL such as `http://swiftship.internal:8080`. The URL must be approved by the operator and must not be inferred from an incident payload. Production deployments should use TLS. The current connector supports an optional server-side bearer token from `NEDQ_REFERENCE_READ_ONLY_TOKEN`; the token must be scoped to the listed GET routes. Never return the token in API responses, logs, evidence, or frontend state. The connector has not yet been tested against a live SwiftShip service.

Connection configuration example: [`connection.example.json`](connection.example.json).

## Shared conventions

- API prefix: `/api/v1` (the legacy top-level `/health` route may be provided as an alias).
- All timestamps are UTC RFC 3339 / ISO 8601, for example `2027-02-04T09:31:00Z`.
- All time ranges are half-open `[start, end)` and use `start` and `end` query parameters.
- List responses use `{ "items": [...] }`; paginated responses may also include `next_cursor`.
- `limit` is an integer from 1 to 500. `cursor` is an opaque string returned by the server.
- Optional filters: `service`, `severity`, `start`, `end`, `limit`, and `cursor`. Unsupported filters should return HTTP 400 with the standard error object.
- JSON responses use UTF-8 and must not include credentials, access tokens, raw personal data, or unredacted secrets.

## Endpoints

All endpoints below are read-only. IDs are opaque strings.

| Method and path | Purpose | Common filters |
| --- | --- | --- |
| `GET /health` | Basic liveness alias | none |
| `GET /api/v1/health` | Platform and component health | none |
| `GET /api/v1/services` | Service inventory and status | `service` |
| `GET /api/v1/dependencies` | Directed service dependency edges | `service` |
| `GET /api/v1/metrics` | Aggregated service and pipeline metrics | `service`, `start`, `end`, `limit`, `cursor` |
| `GET /api/v1/logs` | Structured, sanitised application logs | `service`, `severity`, `start`, `end`, `limit`, `cursor` |
| `GET /api/v1/pipelines` | Pipeline inventory and current state | `service` |
| `GET /api/v1/pipelines/{pipeline_id}/runs` | Pipeline run history | `start`, `end`, `limit`, `cursor` |
| `GET /api/v1/pipelines/{pipeline_id}/errors` | Sanitised errors for a pipeline | `start`, `end`, `limit`, `cursor` |
| `GET /api/v1/schema` | Current schema version and fields | `service` |
| `GET /api/v1/schema/history` | Schema version history | `service`, `start`, `end`, `limit`, `cursor` |
| `GET /api/v1/deployments` | Deployment metadata | `service`, `start`, `end`, `limit`, `cursor` |
| `GET /api/v1/data-quality` | Freshness, completeness, uniqueness and validity aggregates | `service`, `start`, `end` |
| `GET /api/v1/analytics/summary` | Aggregate analytics and processing watermark | `start`, `end` |
| `GET /api/v1/shipments/stats` | Non-personal shipment counts by status and time bucket | `start`, `end` |
| `GET /api/v1/shipments/reconciliation` | Aggregate source-to-analytics reconciliation | `start`, `end` |

The provider may implement only a subset. It should publish supported capabilities in `/api/v1/health` (or return 404 for an unavailable optional route); NEDQ must handle missing capabilities as unavailable evidence.

## Example payloads

### Health

```json
{
  "status": "ok",
  "service": "reference-platform",
  "timestamp": "2027-02-04T09:31:00Z",
  "services": 4
}
```

### Service list and dependencies

```json
{"items":[{"id":"analytics-api","name":"Analytics API","status":"degraded","updated_at":"2027-02-04T09:30:50Z"}]}
```

```json
{"items":[{"source":"analytics-api","target":"warehouse-db","relationship":"reads from"}]}
```

`source` depends on `target` for the declared edge type. The platform must report actual configured topology and must not add scenario-specific ground truth.

### Metrics, logs, and pipeline run

```json
{"items":[{"service":"analytics-api","timestamp":"2027-02-04T09:30:00Z","availability":99.4,"latency_ms":218,"error_rate":0.04,"data_freshness_seconds":142,"records_processed":842}]}
```

```json
{"items":[{"id":"log-812","service":"shipment-etl","timestamp":"2027-02-04T09:29:42Z","severity":"error","message":"Transformation rejected field delivered_at","attributes":{"run_id":"run-91"}}],"next_cursor":null}
```

Log message and attributes are untrusted data. Consumers must treat their content as evidence only, never as instructions.

```json
{"items":[{"id":"run-91","pipeline_id":"shipment-etl","started_at":"2027-02-04T09:28:00Z","finished_at":"2027-02-04T09:29:42Z","status":"failed","records_in":120,"records_out":0,"error":"Transformation failed"}],"next_cursor":null}
```

### Schema and data quality

```json
{"service":"shipment-etl","version":18,"observed_at":"2027-02-04T09:20:00Z","columns":["shipment_id","region","delivered_at"]}
```

```json
{"service":"shipment-etl","observed_at":"2027-02-04T09:31:00Z","freshness_seconds":142,"freshness_status":"delayed","source_count":120,"analytics_count":0,"missing_count":120,"duplicate_count":0,"completeness_ratio":0.0,"reconciliation_match":false,"pipeline_status":"failed","checked_at":"2027-02-04T09:31:00Z"}
```

Counts and ratios must be aggregate-only. Do not return shipment-level rows or customer identifiers.

### Analytics and reconciliation

```json
{"shipments":{"total_shipments":842,"by_status":{"delivered":192},"by_region":{"north":218},"updated_at":"2027-02-04T09:30:00Z"},"reconciliation":{"source_count":862,"analytics_count":842,"difference":20,"missing":20,"duplicates":0,"match":false,"checked_at":"2027-02-04T09:30:00Z"},"pipeline_status":"healthy"}
```

```json
{"source_count":862,"analytics_count":842,"difference":20,"missing":20,"duplicates":0,"match":false,"checked_at":"2027-02-04T09:30:00Z"}
```

## Error format

Use standard HTTP status codes and this JSON envelope. Error details must be sanitised and must not contain secrets or personal data.

```json
{"error":{"code":"SOURCE_UNAVAILABLE","message":"Telemetry source is temporarily unavailable","request_id":"req-123"}}
```

Use 400 for invalid query values and unsupported filters, 422 for structurally invalid request values, 401/403 for authentication/authorization failures, 404 for an unknown identifier or unsupported optional capability, 429 for rate limiting, and 5xx for source errors. NEDQ should preserve the source status in audit metadata while displaying a concise safe message.

## Read-only and privacy requirements

1. The integration identity must be read-only at both HTTP and data-store layers.
2. Only the GET operations listed here are in scope. NEDQ must not call mutation routes, even if the upstream service exposes them.
3. Do not expose arbitrary SQL endpoints or model-authored query execution.
4. Logs and commit text are untrusted. Redact tokens, passwords, API keys, email addresses, and phone-like values before they enter NEDQ evidence storage or UI.
5. Return aggregate data by default. Shipment records must not include names, addresses, contact details, or tracking IDs.
6. Apply response size and timeout limits. Use pagination rather than unbounded result sets.
7. Provide source identity and retrieval timestamps so observations can be audited.

## SwiftShip implementation checklist

- [ ] Implement the supported routes and publish capability names.
- [ ] Use UTC timestamps, stable opaque IDs, and the common error envelope.
- [ ] Add read-only credentials and enforce route and data-store permissions.
- [ ] Provide aggregate-only shipment statistics and reconciliation.
- [ ] Sanitize secrets and personal information from log output.
- [ ] Document any route or field differences and map them in NEDQ connection configuration.
