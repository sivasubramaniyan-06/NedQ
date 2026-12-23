# Implementation Plan

## P0 — Runnable evidence-backed demo
1. Define shared incident, evidence, investigation, and event contracts.
2. Implement FastAPI, persistence, read-only reference connector, signal detection, and bounded local diagnostic investigation.
3. Implement a reference logistics platform with live-generated telemetry and isolated fault injection.
4. Build a navigable React monitoring and investigation workspace using real API data.
5. Add integration contract, one-command Docker startup, and operator documentation.
6. Exercise the end-to-end failure path and report limitations.

## P1 — Reliability and polish
1. Provider adapter for live structured LLM use, with evidence validation and budget controls.
2. More complete tests, evaluation runner, evidence explorer, dependency map, and usage accounting.
3. Security review and production-oriented persistence/authentication hardening.

## Constraints
- Keep the reference platform's testing controller isolated from NEDQ connector routes.
- Local diagnostic mode must be transparent and must not imply LLM use.
- Prefer runnable functionality and honest evidence over broad but stubbed feature coverage.
