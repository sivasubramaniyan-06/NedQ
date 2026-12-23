# NEDQ Design Summary

## Problem

Data platform incidents often appear first as an abnormal signal while their cause is hidden across services, pipelines, schemas, and data quality. Operators need to know what failed, where the failure began, which evidence supports that explanation, and what remains uncertain.

## Proposed solution

NEDQ accepts a signal and reads approved telemetry from an external platform. It compares observations, gathers additional relevant evidence, evaluates plausible failure domains, and returns an advisory diagnosis with supporting and contradicting evidence references. A local reference logistics platform provides a reproducible demonstration target.

## Architecture and workflow

The connector uses an explicit base URL, scoped read-only identity, request timeout, and bounded responses. A signal starts a time- and tool-budgeted investigation. Tool outputs are sanitised and assigned evidence IDs with source and retrieval timestamps. The diagnostic workflow assesses service health, pipeline state, logs, schema and data reconciliation where available. It reports uncertainty when observations do not distinguish causes.

The local mode is deterministic diagnostic logic, not a language model. A structured OpenAI adapter is implemented for diagnosis synthesis; live execution remains unverified. Provider output must be schema validated and every diagnosis claim checked against retrieved evidence IDs.

## Safety and privacy

NEDQ is read-only and advisory. It has no remediation tools, arbitrary SQL, shell, or unrestricted file access. The model cannot choose unregistered tools or arbitrary destinations. Logs are untrusted content, secrets and personal information are redacted, and the reference platform testing controller is separate from investigation telemetry.

## Evaluation

Controlled reference-platform faults can be introduced through an isolated controller. Ground truth belongs in the evaluation harness, outside the agent connector surface. Reported metrics must come from executed cases with sample counts; no benchmark result is claimed here unless the runner has produced it.

## Limitations

Diagnosis quality depends on the signal and available telemetry. The demo is not a production incident response system and does not repair infrastructure. Live AI behavior, external SwiftShip interoperability, and accuracy on held-out conditions must be validated with a configured provider and evaluation data.
