# NEDQ 2.1 technology map

These are the local development versions used for this upgrade. The Python project manifests specify compatible ranges. The frontend uses the npm lockfile and the optional memory installation pins its own dependencies. See the [baseline audit](BASELINE_AUDIT.md) for the initial environment.

| Layer | Components | Responsibility |
| --- | --- | --- |
| Runtime | Python 3.12.14, asyncio, macOS arm64 | Bounded tool calls, monitoring, cooperative cancellation and parallel evidence review. Both Python projects declare Python 3.11 or later. |
| Investigation API | FastAPI 0.169.0, Uvicorn 0.58.0, Pydantic 2.14.4, pydantic-settings 2.16.4 | Validate request models, expose investigation and review endpoints, stream events and load server configuration. |
| Telemetry | HTTPX 0.29.0, custom tool registry, synthetic logistics service | Map capabilities to fixed HTTP GET paths, restrict parameters and preserve source, retrieval time and evidence IDs. |
| Reasoning | Custom Python engine, google-genai 3.12.0, OpenAI SDK 2.54.0, Ollama HTTP adapter | Local diagnostics, optional structured model steps and critic review, hybrid fallback and usage accounting. See [actual provider results](LIVE_AI_VERIFICATION.md). |
| Data checks | Pydantic, Python counters, timestamp and numeric comparisons | Apply the versioned shipment contract to unique matched identities. Show source and processed category shares and uncertain scope. |
| Simulation | DuckDB 1.5.6 and registered Python transformations | Copy input, evaluate allowed changes, compare identities and violations, then close the temporary database. |
| Durable state | SQLite 3.53.4 | Keep evidence and advisory history in NEDQ. The separate synthetic reference service uses its own database. |
| Local retrieval | Sentence Transformers MiniLM ONNX export, ONNX Runtime 1.22.1 CPU, tokenizers 0.21.4, NumPy 2.2.6, huggingface-hub 0.34.4 | Fetch pinned model assets during setup, encode sanitized text locally and rank the exact SQLite vector scan by cosine similarity. Keyword cosine fallback uses Python. |
| Dashboard | Node 26.15.0, React and React DOM 18.3.1, TypeScript 5.7.3, Vite 6.4.6, Recharts 2.15.4, Lucide React 0.468.0 | Seventeen views, charts, an interactive specialist graph made with React and SVG, saved event replay and advisory review. |
| Challenge console | Separate FastAPI process, HTML, CSS, browser JavaScript, HTTPX | Authenticate operator requests, create synthetic observations, freeze a diagnosis, reveal private expectations and export a JSON scorecard. |
| Verification | pytest 8.4.2, pytest-asyncio 0.26.0, Ruff 0.17.8, ESLint 9.39.5, TypeScript and Playwright 1.66.1 | Exercise Python components, validate source, build the frontend and check browser behavior. |
| Packaging | Native launcher and Docker Compose configuration | Start loopback services and keep application and reference storage separate. See [verification notes](REGRESSION_RESULTS.md) for runtime coverage. |

## Decisions and trade-offs

- **An explicit orchestrator** keeps the existing event history, budgets and capability checks visible. Eleven specialist roles share a run record. Most work is deterministic, and independent evidence reviews can run concurrently.
- **A fixed-size graph** lets the UI render clickable nodes and event replay directly in React and SVG. Service reachability is a traversal of the measured dependency edges. It cannot establish a downstream outage by itself.
- **A small exact vector scan** is easy to rebuild and invalidate. Search cost grows with the number of reviewed incidents. [The benchmark](INCIDENT_MEMORY.md) measures a small corpus, and its warm timing excludes SQLite eligibility checks.
- **Explicit Python rules** make conversions, missing inputs and thresholds inspectable. The exact demo exchange factor and region mapping belong to the synthetic contract. A deployment would need independently maintained business definitions.
- **Local simulation** works from complete, bounded snapshots. The native demo accepts at most 1,000 source and 1,000 output rows per registered read. The simulation model can represent up to 10,000 per side for direct supplied snapshots. This distinction matters when estimating coverage.

The native deployment verified local MiniLM inference. The default backend image omits the optional model and uses keyword cosine. Compose startup, networking and persistence were checked with isolated host ports.

## Data and permissions

The launcher starts the Vite dashboard on 15174, NEDQ API on 18021, reference API on 18121 and challenge console on 18122. NEDQ's reference connector has a configured origin, fixed read paths, timeouts and output limits. The controller uses its own access header. The investigation engine has neither an operator tool nor a remediation executor.

The backend defaults to 20 tool calls, 10 model steps, 120 seconds for the investigation engine and two identical tool calls. Adapter retries and separate review steps can affect actual request counts and end-to-end time. Read the per-run usage and tool history. Model calls can consume provider quota when explicitly configured. [Memory setup](HUGGINGFACE_SETUP.md) explains the optional on-disk model and fallback. The browser never needs a language-model API key.

| Implementation | Code |
| --- | --- |
| Setup and launch | [Native launcher](../../scripts/start-21), [Compose](../../docker-compose.yml), [Python backend](../../backend/pyproject.toml), [reference service](../../reference-platform/pyproject.toml), [frontend lockfile](../../frontend/package-lock.json), [memory pins](../../backend/requirements-memory.txt) |
| Routing and evidence | [Runtime](../../backend/app/runtime.py), [adaptive engine](../../backend/app/agent/engine.py), [specialist workflow](../../backend/app/intelligence/workflow.py), [registry](../../backend/app/tools/registry.py), [review](../../backend/app/evidence_review/review.py) |
| Analysis and storage | [Contract](../../backend/app/semantic.py), [simulation](../../backend/app/simulation/twin.py), [approval policy](../../backend/app/approval/service.py), [memory index](../../backend/app/memory/store.py), [persistence](../../backend/app/storage.py) |
| Interfaces | [Dashboard](../../frontend/src/App.tsx), [agent graph](../../frontend/src/ControlRoom.tsx), [console](../../reference-platform/reference_platform/challenge.html), [judge workflow](../../reference-platform/reference_platform/judge.py) |
