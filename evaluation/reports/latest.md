# NEDQ blind evaluation

**Status:** not run. **Executed scenarios:** 0.

No NEDQ or reference controller HTTP scenarios were executed for this report. Metrics are unavailable; the passing mocked harness tests are not included as diagnostic results.

With the NEDQ API and isolated reference controller already running, execute:

```sh
.venv/bin/python evaluation/runner/evaluate.py
```

The command overwrites this report with observed results. It labels training and held-out suites separately, records each investigation runtime mode, and records controller methods separately from NEDQ API methods. The NEDQ response does not expose outbound telemetry HTTP methods, so that property remains unverified by this harness.
