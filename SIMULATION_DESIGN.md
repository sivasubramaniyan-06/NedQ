# Simulation design

The digital twin compares a proposed operation against a bounded snapshot of the relevant records. It runs fixed Python transformations and fixed comparison SQL in an ephemeral in-memory DuckDB connection with external access disabled, one thread and a memory limit. The runtime accepts typed operations, never SQL or commands.

Registered operations cover filter correction, schema mapping compatibility, duplicate handling, missing-record reconciliation, idempotent replay, freshness replay, type conversion and null handling. Each requires the relevant fields or contract; unsupported or incomplete inputs return an unavailable/rejected result. A snapshot must identify its eligibility window, totals, observation time and evidence provenance. The reference connector limits the retrieved records; an incomplete snapshot cannot establish full recovery.

Results compare baseline and simulated record identities, recovered and remaining records, duplicates, unexpected records, invalid records and contract violations. Duration, coverage, assumptions and limitations accompany results. Freshness measurements use snapshot timestamps when supplied. These are measurements of the supplied snapshot and operation, not predictions of production success or operational cost.

No simulation connects to the monitored target or controller. A supported operation may still fail validation. A human must review real change risk and independently validate any eventual change outside NEDQ.
