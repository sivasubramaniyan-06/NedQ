# NEDQ 2.0 — Design summary

## Problem

A data platform can report healthy services while a transformation silently drops valid records. Service status alone cannot explain which records were affected, whether an apparent drop reflects real demand, or what intervention is justified.

## Solution

NEDQ is a read-only investigation and advisory workspace. It observes signals, gathers evidence through typed tools, compares hypotheses and reports uncertainty. Its Level 2 workflow reviews supporting and opposing observations, measures the potential scope, evaluates supported options in an isolated digital twin and stops at human approval.

~~~mermaid
flowchart LR
  Signal --> Engine[Investigation engine]
  Engine --> Registry[Read-only registry]
  Registry --> Reference[Reference telemetry]
  Engine --> Evidence[Evidence and scope review]
  Evidence --> Plan[Advisory planning]
  Plan --> Twin[Ephemeral DuckDB]
  Twin --> Critic[Independent review]
  Critic --> Gate[Human decision]
  Gate --> History[(NEDQ SQLite)]
  Controller[Separate demo controller] --> Reference
~~~

## Workflow and evidence

The existing Python engine coordinates detection, tool selection, hypothesis evaluation and diagnosis. Level 2 specialists review logs, data quality and dependency reachability using shared retrieved evidence. Events record actual state transitions and concise decisions. Each tool validates arguments, capability, access and budget. Evidence carries provenance and is sanitized before use.

The evidence review compares source, stage, unit, aggregation, sampling, eligibility and time window. Different scopes are incomparable; matching scopes with conflicting values or complete record identities require further investigation. Citation membership alone cannot establish causality.

## Digital twin and advisory gate

A bounded source and processed snapshot feeds registered operations in an in-memory DuckDB database with external access disabled. Fixed operations measure recovery, remaining missing records, duplicates, correctness and contract violations. The result includes assumptions and coverage. Missing representative data produces an unavailable result; success in the twin does not guarantee production recovery.

The planner produces evidence-linked options with prerequisites, risks, validation, success criteria and rollback considerations. A separate model critique is used when a supported live provider is configured; deterministic checks also enforce policy. A versioned package captures evidence, alternatives, impact and the critic's findings. Human decisions are stored in NEDQ only. No approval executes a monitored-system change.

## Innovation and limits

The combination of silent data detection, scope-aware contradiction checks and measured isolated simulations makes the recommendation reviewable. Impact distinguishes confirmed differences from potentially affected dependencies and unknown financial exposure.

The platform is synthetic. Snapshots are bounded, recommendation templates cover a limited set of mechanisms, and provider reliability and semantic causality remain limitations. See [evaluation](../EVALUATION_REPORT.md), [test results](../TEST_RESULTS.md) and [known limitations](../KNOWN_LIMITATIONS.md) for actual verification. This summary is designed for a four page layout; final pagination depends on the submission template.
