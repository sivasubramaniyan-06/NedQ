# Questions for the live review

## Can services be healthy while shipments are wrong?

Yes. Run the [destination challenge](BLIND_CHALLENGE_GUIDE.md) with 100 shipments and 20% affected. Ask the investigator to show service status, counts and ID agreement first, then the R02 destination finding, evidence ID and affected regions. Compare with the expected count only after the answer freezes.

## How do you distinguish low demand from lost records?

A drop in source bookings can be genuine. NEDQ checks whether the same eligible records arrived downstream within a comparable time window. Matching identities counter a processing-loss explanation. A mismatch can still leave the initiating cause unknown.

## What proves the root cause?

Each supported link should point to observations returned for that run. A structured exclusion count and corresponding reconciliation loss can support a filtering mechanism. A count shortfall alone cannot establish a faulty filter. A field divergence can establish a wrong value without revealing the person, deployment or code line responsible.

## What if the business deliberately transforms a field?

A versioned contract describes allowed transformations and required inputs. The teaching contract converts kilograms to pounds, converts USD to INR using a fixed factor and recomputes line totals. Without a recognized contract or comparable records, the report exposes uncertainty. Check the contract version before accepting a conclusion.

## Why use a language model at all?

A configured model can propose competing explanations, request approved reads, interpret evidence and generate a structured diagnosis. A separate structured request can challenge the recommendation. Exact identity and conversion checks stay deterministic. The [provider verification](LIVE_AI_VERIFICATION.md) records a failed Gemini smoke test, so the demonstrated local reasoning must be described as deterministic.

## Was a real model used for memory?

Yes. The [local MiniLM setup](HUGGINGFACE_SETUP.md) produced 384-component vectors. The [retrieval benchmark](INCIDENT_MEMORY.md) found the relevant record in the top three on 17 of 17 positive queries, but the first result was wrong twice. A false match also occurred on one of three unrelated controls. These results characterize that small corpus.

## Could historical memory contaminate an investigation?

The lookup runs after an independently supported diagnosis. It excludes the current investigation and checks whether an old option also has current evidence. A similarity score suggests a lead. Current citations remain necessary. Exclude test runs from enrollment and disable memory during independent evaluation. Removing a memory item excludes it from future rebuilds while preserving the original advisory history.

## Can a log line or model response run a command?

No execution tool is available. The registry validates the tool name and arguments against advertised capabilities and approved read paths. Simulation accepts typed operations. Treat text as untrusted even when cited. Redaction is pattern-based, so the demo uses synthetic data only.

## Could a simulation pass with the wrong city?

A semantic snapshot with a supported contract must pass field checks too. Replay cannot repair a wrong destination merely by seeing the ID already present. Compare its remaining errors against the destination correction. Inspect the assumptions for older snapshots, which may support only identity, type and null checks.

## Does approving fix the reference system?

Approval persists a reviewer decision and can make a reviewed advisory eligible for memory. No repair is executed. Check the live snapshot before and after approval, then use the separate judge console to reset traffic. An already finalized version cannot be approved again. A stale, unsupported or conflicted package must be investigated or revised.

## How is the challenge kept blind?

The controller owns the seed, chosen faults, expected fields and answer key. It publishes synthetic observations and starts a run using an ordinary signal ID or a neutral request. The console captures the completed answer and its digest before enabling reveal. The backend has no registered challenge tool. This demonstration assumes a trusted local host and does not provide isolation from its administrator.

## Can the scorecard be wrong?

Yes. The automatic evaluator checks returned IDs and compares diagnosis text against a defined vocabulary. A plausible paraphrase could be missed and a misleading phrase could match. Field and count metrics can be unavailable. Inspect the observations and reported scope to evaluate causal support. Keep both successful and unsuccessful reports.

## What would you change for production?

Start with authenticated reviewers, separate operator and investigation security domains, enforceable network rules, source-specific least-privilege credentials, approved retention policies and stronger data minimization. Validate contracts with domain owners, benchmark larger datasets and test provider availability and contention. Add connectors only when their read permissions, evidence provenance and failure behavior can be verified.
