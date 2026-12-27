# NEDQ architecture

```mermaid
flowchart LR
  UI[React workspace] --> API[FastAPI / NEDQ]
  API --> ORCH[Investigation orchestrator]
  ORCH --> REG[Typed read-only registry]
  REG --> REF[Reference telemetry API]
  ORCH --> EV[Sanitized evidence and scope review]
  EV --> SPEC[Specialist reviews]
  SPEC --> PLAN[Advisory options]
  PLAN --> SIM[Ephemeral DuckDB simulation]
  SIM --> CRIT[Independent critic and policy]
  CRIT --> GATE[Versioned human decision]
  GATE --> DB[(NEDQ SQLite)]
  ORCH --> DB
  CTRL[Separate demo controller] --> REF
```

NEDQ receives the configured telemetry URL only. The controller is an operator tool for the synthetic reference platform and is outside the registry. No approval action connects to the monitored system. NEDQ writes its own investigation and advisory records to SQLite.

The investigation engine chooses from approved read tools, records sanitized evidence and checks citation membership. Specialist reviews share that evidence. When supported, a snapshot feeds fixed simulation operations in a separate in-memory database; the critic and backend policy decide whether an advisory can be reviewed. Model providers can propose structured reasoning, but they cannot supply new endpoints, SQL or executable commands.

The reference platform and NEDQ are separate processes. Docker Compose binds the four local endpoints to loopback. The demonstration fixture reseeds on process start; NEDQ's named volume retains its own SQLite history. See [SECURITY_AND_SAFETY.md](SECURITY_AND_SAFETY.md) for the trust boundaries.
