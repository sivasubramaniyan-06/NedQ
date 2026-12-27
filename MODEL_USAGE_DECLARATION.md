# Model and third-party usage declaration

## Level 2 configuration

The default provider is `local_diagnostic`: a deterministic policy with no language model and zero model tokens. Gemini, OpenAI and Ollama adapters are available through the existing provider abstraction when separately configured. Hybrid mode gathers local evidence before requesting model review. A configured model name is not evidence of a successful call.

The independent critic uses a separate structured request for supported live providers; deterministic evidence and approval checks remain active. Consult the investigation's usage and advisory package for actual model, tool and token counters. Provider responses and telemetry are treated as untrusted. The stored trace contains selected actions and concise justifications, not private model reasoning.

Configure server-side with `NEDQ_LLM_PROVIDER` and the matching model and credential settings in [QUICKSTART.md](QUICKSTART.md). Prompt instructions and structured schemas live in `backend/app/providers/` and `backend/app/intelligence/workflow.py`. Settings come from the environment and the ignored local `.env`. The local synthetic fixture and evaluation cases supply deterministic data where specified; do not assume a fixed model sampling seed unless recorded by the provider.

Model requests reserve a conservative token allowance before execution. Configure `NEDQ_MAX_MODEL_TOKENS` and `NEDQ_MAX_MODEL_OUTPUT_TOKENS` to change the limits. An optional `NEDQ_MAX_MODEL_COST_USD` requires explicit `NEDQ_MODEL_INPUT_USD_PER_MILLION` and `NEDQ_MODEL_OUTPUT_USD_PER_MILLION` prices. Reservations cover up to three attempts and use prompt bytes as an estimate; they are not provider invoices. Actual reported tokens remain separate.

## Prior verified runs

The earlier Level 1 comparison used Google Gemini `gemini-3.5-flash-lite` and recorded provider failures. Exact request and token totals are preserved in [docs/usage-declaration.md](docs/usage-declaration.md) and [the comparison report](evaluation/reports/hybrid-fresh-comparison.md). Those measurements do not verify Level 2 live criticism. Consult [TEST_RESULTS.md](TEST_RESULTS.md) for Level 2 runs.

## Services and dependencies

The local reference platform, FastAPI backend, SQLite, DuckDB, React and TypeScript are used for the demo. Package versions are pinned in the Python requirements lockfiles and frontend package lock. Provider SDKs connect to the configured external model service only when selected. No external enterprise platform or real customer dataset is required. No credentials are included in this declaration.
