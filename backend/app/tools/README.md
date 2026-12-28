# Read-only tool registry

`app.tools.registry` exposes two runtime functions:

```python
available_tools(capabilities: set[str] | None = None) -> list[ToolSpec]
await execute(name: str, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult
```

If `capabilities` is omitted, the registry advertises the built-in reference platform contract. For a target with partial capability discovery, pass its exact capability set so unsupported tools are omitted. The registry never accepts a destination URL as a model argument; HTTP calls go through a configured `ReferenceConnector` and static GET route mapping. `context` may contain a trusted connector, `capabilities`, `permissions`, `tool_history`, and current-investigation `evidence`.

`ToolSpec.provider_schema()` returns an OpenAI Chat Completions function tool with a strict Pydantic-derived JSON schema. Other providers can adapt the schema to their equivalent function declaration. Inputs reject extra fields. Tools carry one read permission (`target.read`), connector types, capability IDs, timeout, and output-byte limit.

`execute()` returns `ToolResult`: `status` is `ok`, `unavailable`, or `error`; `data` exists only for a successful read/check; `evidence` contains the evidence ID, source endpoint, tool, retrieval time, query summary, and sanitised bounded payload. HTTP 404/405/501 and missing capability are unavailable, while timeouts and other request errors are failures. Failed requests do not create evidence. Identical calls are permitted twice; the third call is blocked using the investigation's prior `tool_history`.

## Supported tool map

| Tool | Capability | Read route / operation |
| --- | --- | --- |
| `get_service_health` | `service_health` | `GET /api/v1/services` |
| `get_service_dependencies` | `service_dependencies` | `GET /api/v1/dependencies` |
| `get_service_metrics`, `get_error_rates` | `service_metrics` | `GET /api/v1/metrics` |
| `read_application_logs` | `application_logs` | `GET /api/v1/logs` |
| `get_pipeline_status` | `pipeline_status` | `GET /api/v1/pipelines` |
| `get_pipeline_runs` | `pipeline_runs` | `GET /api/v1/pipelines/{pipeline_id}/runs` |
| `get_pipeline_errors` | `pipeline_errors` | `GET /api/v1/pipelines/{pipeline_id}/errors` |
| `inspect_database_schema` | `database_schema` | `GET /api/v1/schema` |
| `compare_schema_versions` | `schema_history` | `GET /api/v1/schema/history` |
| `get_record_counts`, `reconcile_records` | `record_reconciliation` | `GET /api/v1/shipments/reconciliation` |
| `check_data_freshness`, `inspect_data_quality` | `data_quality` | `GET /api/v1/data-quality` |
| `get_recent_deployments` | `deployments` | `GET /api/v1/deployments` |
| `compare_time_windows` | `analytics_summary` | Two `GET /api/v1/analytics/summary` windows |
| `verify_evidence_consistency` | `local_evidence_context` | Current-investigation evidence only |

Commits, approved code diffs, and historical incidents are not registered because no corresponding safe connector exists. They must not be returned as synthetic observations.
