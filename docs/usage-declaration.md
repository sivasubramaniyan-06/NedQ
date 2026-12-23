# AI and Third-Party Usage Declaration

Update this declaration from the actual environment used for a submission. Do not list a provider as used solely because adapter code exists.

| Item | Declared value |
| --- | --- |
| Runtime diagnosis mode | Local diagnostic mode by default; verify from application configuration |
| Live model/provider | Structured OpenAI adapter implemented; live execution unverified until configured and exercised. Record exact provider and model here |
| Model and prompt versions | Record exact identifiers and prompt revision when available |
| SDK versions | Record from lockfile / installed package metadata |
| Input/output tokens | Record from provider metadata; otherwise unavailable |
| Tool calls | Record from investigation audit events |
| Random seeds | Record only if the exercised component uses randomness |
| External services | Record actual configured endpoints; never include credentials |
| Open-source dependencies | See backend and frontend manifests and their licenses |
| Generated data | Reference demo data should be synthetic and non-personal |

The local smoke evaluation report (`evaluation/reports/latest.json`) used deterministic local diagnostic mode and made no LLM calls.

Local diagnostic results must be labelled as deterministic rule-based results. Provider test doubles must be labelled separately from real provider calls. Current configuration uses `NEDQ_LLM_PROVIDER`, `NEDQ_OPENAI_API_KEY`, and `NEDQ_OPENAI_MODEL`.
