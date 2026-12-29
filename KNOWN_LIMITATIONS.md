# Known limitations

- The logistics platform and its fault controller are synthetic. No FedEx, IITM or external SwiftShip production system has been connected or validated.
- Evidence ID validation checks membership and deterministic comparisons check scope. Neither establishes semantic causality. Confidence is not calibrated, and a human must review the mechanism and alternatives.
- The reference snapshot has a record limit. Large or incomplete windows cannot support a complete simulation. Simulated recovery is not guaranteed production recovery; performance and operational side effects are not represented.
- Recommendations are advisory templates supported by specific observed evidence. Unrecognized mechanisms may produce no recommendation or a blocked package.
- The live provider path requires an authorized configured model. A configured key does not prove connectivity. Provider errors and deterministic mode must be read from the actual run, not inferred from the provider name.
- NEDQ stores its own investigation and approval history in SQLite. The reference fixture reseeds on restart. Durable distributed jobs, production identity and access management, and enterprise retention are outside this local demo.
- The separate controller is intended only for synthetic local demonstrations. Its default token is for local use and must not be reused for external access.
- The 24-case synthetic evaluation reached 95.83% mechanism classification accuracy against an 85% project target. Citation membership does not verify claim meaning, and the fixed text heuristic remains a finite synthetic measure. Live provider failure rate was not measured.
- Gemini SDK configuration was smoke-tested against the live provider; 403 responses blocked successful Gemini inference. A separate Ollama `qwen3:1.7b` blind challenge completed live structured inference, but this does not verify hosted-provider behavior.
- Docker Compose configuration and startup were verified; all three services became healthy. This does not establish production deployment readiness.
- The evaluation suite is synthetic and the historic Level 1 scores are not Level 2 results. See [EVALUATION_REPORT.md](EVALUATION_REPORT.md) and [TEST_RESULTS.md](TEST_RESULTS.md) for measured runs and remaining verification.
