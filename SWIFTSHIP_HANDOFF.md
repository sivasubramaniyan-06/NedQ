# SwiftShip Integration Handoff

This handoff describes the read-only telemetry contract another SwiftShip implementation should provide. It is not evidence that NEDQ has connected to or tested an independently deployed SwiftShip service.

## Connection and authentication

- Use an explicitly approved `http://` or `https://` base URL with no URL credentials or path prefix.
- Expose the routes below beneath that base URL.
- Support an optional server-to-server bearer token with least-privilege read scope. NEDQ reads it from `NEDQ_REFERENCE_READ_ONLY_TOKEN`; never put it in a browser or model prompt.
- Return UTC RFC 3339 timestamps with `Z` or an explicit `+00:00` offset. `start` is inclusive and `end` is exclusive.
- List endpoints use `{ "items": [], "next_cursor": null }`. `cursor` is an opaque continuation token and `limit` must be bounded (default 100, maximum 500).
- Errors use `{ "error": { "code": "...", "message": "...", "request_id": "..." } }`; do not echo tokens or sensitive input.

## Endpoint inventory

| Method and path | Purpose and required response fields |
| --- | --- |
| `GET /health` | Liveness; HTTP 200 and a small status response. |
| `GET /api/v1/health` | Platform health and optional capability names. |
| `GET /api/v1/services` | `items` containing `id`, `name`, `status`, optional latency/error rate/update time. |
| `GET /api/v1/dependencies` | `items` containing directed `source` and `target` service IDs. |
| `GET /api/v1/metrics` | Bounded time-filtered samples with service, timestamp, latency, error rate, availability, and freshness where supported. |
| `GET /api/v1/logs` | Sanitised structured records with `id`, `service`, `timestamp`, `severity`, `message`, and optional attributes. |
| `GET /api/v1/pipelines` | Pipeline ID, service, current status, last run, and last successful run. |
| `GET /api/v1/pipelines/{pipeline_id}/runs` | Bounded runs with status, start/finish, duration, records in/out, and error summary. |
| `GET /api/v1/pipelines/{pipeline_id}/errors` | Sanitised pipeline error records. |
| `GET /api/v1/schema` | Service, schema version, observed time, columns/fields and types. |
| `GET /api/v1/schema/history` | Bounded schema snapshots with version and observed time. |
| `GET /api/v1/deployments` | Bounded deployment records with service, version, and UTC deployment time. |
| `GET /api/v1/data-quality` | Freshness, source and processed counts, duplicates/missing counts, completeness, and pipeline state where supported. |
| `GET /api/v1/analytics/summary` | Aggregate count and processing watermark for one bounded window. |
| `GET /api/v1/shipments/stats` | Aggregate counts only; do not include shipment-level personal data. |
| `GET /api/v1/shipments/reconciliation` | Source/destination counts and IDs/duplicate/missing totals over equivalent eligibility conditions and time bounds. |

The complete schemas and parameters are in [contracts/openapi.yaml](contracts/openapi.yaml). A sample connection descriptor is [contracts/connection.example.json](contracts/connection.example.json).

## Example payloads

Health:

```json
{"status":"healthy","timestamp":"2026-12-23T10:00:00Z","capabilities":["service_health","pipeline_status","record_reconciliation"]}
```

Service list:

```json
{"items":[{"id":"shipment-api","name":"Shipment API","status":"healthy","latency_ms":42.1,"error_rate":0.0,"updated_at":"2026-12-23T10:00:00Z"}],"next_cursor":null}
```

Reconciliation:

```json
{"window_start":"2026-12-23T09:00:00Z","window_end":"2026-12-23T10:00:00Z","source_count":1250,"analytics_count":1250,"missing":0,"duplicates":0,"difference":0,"match":true}
```

Error:

```json
{"error":{"code":"TELEMETRY_UNAVAILABLE","message":"The requested telemetry source is unavailable.","request_id":"req-7f123abc"}}
```

## Metrics and dependencies

Define metric units and aggregation windows in the service's OpenAPI description. `error_rate` is a ratio from 0 through 1; `latency_ms` is milliseconds; `data_freshness_seconds` is elapsed seconds from the newest eligible source observation to the processing watermark. Dependency edges point from a dependent service to the service it depends on; keep direction consistent.

Counts compared for a silent-data-failure diagnosis must use the same time bounds, eligibility filters, and ID semantics. If the service cannot provide an equivalent comparison, return an explicit capability-unavailable response instead of presenting incomparable values as a reconciliation.

## Permissions and validation

The credential must be unable to write, delete, deploy, restart, execute SQL, or change configuration. Restrict the token to these telemetry paths and enforce pagination/response-size limits. Validate a test integration with:

```sh
curl -fsS -H "Authorization: Bearer $NEDQ_REFERENCE_READ_ONLY_TOKEN" "$NEDQ_REFERENCE_URL/health"
curl -fsS -H "Authorization: Bearer $NEDQ_REFERENCE_READ_ONLY_TOKEN" "$NEDQ_REFERENCE_URL/api/v1/health"
curl -fsS -H "Authorization: Bearer $NEDQ_REFERENCE_READ_ONLY_TOKEN" "$NEDQ_REFERENCE_URL/api/v1/services?limit=10"
curl -fsS -H "Authorization: Bearer $NEDQ_REFERENCE_READ_ONLY_TOKEN" "$NEDQ_REFERENCE_URL/api/v1/shipments/reconciliation"
```

Then configure NEDQ in an authorised test environment and review the actual `/api/v1/systems` availability. No external interoperability claim should be made before this test completes.
