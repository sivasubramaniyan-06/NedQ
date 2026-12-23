# Connecting an External Platform

1. Implement the telemetry routes in [`contracts/swiftship-integration.md`](../contracts/swiftship-integration.md), or provide equivalent routes with an explicit endpoint mapping.
2. Create a dedicated read-only service identity. Restrict it to the required GET operations and aggregate telemetry.
3. Configure the base URL and, if required, `NEDQ_REFERENCE_READ_ONLY_TOKEN` on the NEDQ server. The connector sends this as a bearer header. Do not put secrets in a browser request, connection JSON checked into source, or incident payload. A live SwiftShip connection has not been tested.
4. Use UTC timestamps, bounded paginated lists, stable opaque IDs, and sanitised error messages.
5. Validate the connection and capability set using an authorised non-production target. A missing endpoint should appear as unavailable evidence, not as a diagnosis.
6. Run a harmless known telemetry check, then a controlled non-production failure. Confirm all investigation traffic is read-only and that evidence references point to retrieved observations.

NEDQ should not need a platform-specific diagnosis branch. Adapt the connector mapping and normalise upstream payloads into the common signal, evidence, service, and dependency contracts.
