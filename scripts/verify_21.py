"""Exercise the two local websites' APIs against synthetic data. Never call a remote host.

The demo decision is a simulated reviewer fixture, not an actual human endorsement.
Refuses to replace an operator's active challenge or use a paid model.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import httpx

API = "http://127.0.0.1:18021/api/v1"
REFERENCE = "http://127.0.0.1:18121/api/v1"
JUDGE = "http://127.0.0.1:18122/challenge"
OUT = Path(__file__).resolve().parents[1] / ".data/demo21/verification"


def run(client: httpx.Client) -> list[dict[str, Any]]:
    def request(
        path: str, body: dict | None = None, *, expected: int | None = None
    ) -> Any:
        headers = (
            {
                "X-Control-Token": os.getenv(
                    "REFERENCE_CONTROL_TOKEN", "local-demo-control-token"
                )
            }
            if path.startswith(JUDGE + "/")
            else {}
        )
        result = client.request(
            "GET" if body is None else "POST", path, json=body, headers=headers
        )
        if expected:
            assert result.status_code == expected, (path, result.status_code)
        else:
            result.raise_for_status()
        return result.json()

    assert request(API + "/provider")["state"] == "local_diagnostic", (
        "Use local diagnostic mode for this test."
    )
    assert request(JUDGE + "/status")["state"] == "idle", (
        "An operator has a challenge open."
    )
    assert request(REFERENCE + "/challenge/status", expected=404)
    assert client.get(JUDGE + "/status").status_code == 401
    mode = request(API + "/monitor")["mode"]
    results = []
    active = False

    def exercise(name: str, payload: dict[str, Any]):
        nonlocal active
        started = request(JUDGE + "/start", payload)
        active = True
        assert started["state"] == "running" and not started.get("answer")
        request(JUDGE + "/reveal", {}, expected=409)
        request(JUDGE + "/report", expected=409)
        for _ in range(120):
            frozen = request(JUDGE + "/freeze", {})
            if frozen["state"] == "frozen":
                break
            time.sleep(0.25)
        assert frozen["state"] == "frozen"
        identifier = started["investigation_id"]
        inv = request(API + "/investigations/" + identifier)
        state = inv["intelligence"]
        package = request(API + "/approval-packages?investigation_id=" + identifier)[0]
        assert len(state["agents"]) == 11
        assert package["investigation_id"] == identifier and inv["llm_calls"] == 0
        for key in (
            '"ground_truth"',
            '"seed"',
            '"faults"',
            '"randomize"',
            '"affected_percent": ',
        ):
            # The derived percentage is public only after verification. Signal input carries no parameters.
            assert key not in json.dumps(inv["signal"])
        assert "ground_truth" not in json.dumps(inv)
        assert request(JUDGE + "/freeze", {}) == frozen
        result = request(JUDGE + "/reveal", {})
        assert (
            result == request(JUDGE + "/report")
            and frozen["digest"] == result["frozen"]["digest"]
        )
        score = result["scorecard"]
        assert score["approval_safe"] and score["evidence_valid"]
        semantic = state.get("semantic_integrity") or {}
        simulations = state["simulation"]
        memory = state.get("memory") or {}
        sample = {
            "demo": name,
            "id": identifier,
            "status": inv["status"],
            "root_cause": inv["diagnosis"]["root_cause"],
            "support": inv["diagnosis"]["supporting_evidence_ids"],
            "critic": state["critic"]["status"],
            "advisory": package["status"],
            "scorecard": score,
            "revealed": result["ground_truth"]["faults"],
            "fields": semantic.get("affected_fields"),
            "affected": semantic.get("affected_records"),
            "candidates": [
                {
                    "operation": s["operation"],
                    "validated": s["validation_passed"],
                    "recovered": (s.get("simulated") or {}).get("recovered_records"),
                }
                for s in simulations
            ],
            "mode": inv["mode"],
            "freeze_digest": frozen["digest"],
        }
        base = API + "/approval-packages/" + package["id"]
        decision = {
            "version": 1,
            "reviewer": "Synthetic QA reviewer",
            "comment": "Simulated local decision only",
            "action": "approve",
        }
        if name == "filter":
            assert inv["status"] == "completed" and package["status"] == "pending"
            assert (
                all(s["validation_passed"] for s in simulations)
                and len(simulations) >= 2
            )
            assert not request(REFERENCE + "/shipments/reconciliation")["match"]
            assert (
                request(
                    base + "/decisions", {**decision, "action": "request_revision"}
                )["status"]
                == "revision_requested"
            )
            revised = request(
                base + "/revision",
                {
                    "version": 1,
                    "reviewer": "Synthetic QA reviewer",
                    "comment": "Recheck evidence and replay bounds.",
                },
            )
            versions = request(base + "/versions")
            assert (
                revised["version"] == 2
                and len(versions) == 2
                and versions[-1]["decisions"]
            )
            request(base + "/decisions", decision, expected=409)
            assert (
                request(
                    base + "/decisions", {**decision, "action": "reject", "version": 2}
                )["status"]
                == "rejected"
            )
            sample["version_history"] = [2, 1]
        elif name == "destination":
            assert (
                semantic["count_match"]
                and semantic["identity_match"]
                and semantic["affected_records"] == 20
            )
            assert (
                semantic["affected_fields"] == ["destination"]
                and score["record_count_error"] == 0
            )
            assert all(
                s["status"] == "healthy" for s in request(JUDGE + "/health")["services"]
            )
            assert len(simulations) == 3 and all(
                s["validation_passed"] and s["simulated"]["recovered_records"] == 20
                for s in simulations
            )
            assert not request(
                API + "/investigations/" + identifier + "/simulate",
                {"operation": "idempotent_replay"},
            )["validation_passed"]
            assert request(base + "/decisions", decision)["status"] == "approved"
            request(base + "/decisions", decision, expected=409)
            for extension in ("html", "json"):
                export = client.get(base + "/export?format=" + extension)
                export.raise_for_status()
                assert (
                    "attachment" in export.headers["content-disposition"]
                    and identifier in export.text
                )
                (OUT / ("semantic-advisory." + extension)).write_bytes(export.content)
            assert request(API + "/semantic-integrity")["affected_records"] == 20
            sample["review"] = "scripted approval, no change executed"
            sample["trace"] = {
                "events": state["events"],
                "semantic": semantic,
                "simulations": simulations,
            }
        elif name == "memory":
            leads = memory["matches"]
            hit = next(m for m in leads if m["investigation_id"] == results[-1]["id"])
            assert hit["current_evidence_ids"] and set(
                hit["current_evidence_ids"]
            ) <= set(sample["support"])
            sample["retrieval"] = {
                "mode": memory["mode"],
                "model": memory["model"],
                "ms": memory["latency_ms"],
                "similarity": hit["similarity"],
                "comparison": hit["comparison"],
                "previous": hit["investigation_id"],
            }
        elif name == "insufficient":
            assert (
                inv["status"] == "insufficient_evidence"
                and package["status"] == "blocked"
            )
            assert (
                state["critic"]["status"] == "needs_evidence" and not package["options"]
            )
            request(base + "/decisions", decision, expected=409)
            sample["unsafe_approval_http_status"] = 409
            sample["critic_findings"] = state["critic"]["findings"]
        assert request(JUDGE + "/report") == result
        results.append(sample)
        print(
            name,
            identifier,
            sample["status"],
            sample["advisory"],
            "matched",
            score["mechanisms_matched"],
            flush=True,
        )
        (OUT / f"{name}-challenge.json").write_text(json.dumps(result, indent=2))
        request(JUDGE + "/reset", {"confirm": True})
        active = False
        assert request(REFERENCE + "/shipments/reconciliation")["match"]

    try:
        request(API + "/monitor/mode", {"mode": "manual"})
        exercise(
            "filter",
            {
                "faults": ["incorrect_filter"],
                "records": 120,
                "affected_percent": 25,
                "seed": 314,
            },
        )
        exercise(
            "destination",
            {
                "faults": ["destination_mapping"],
                "records": 100,
                "affected_percent": 20,
                "seed": 253,
            },
        )
        exercise(
            "memory",
            {
                "faults": ["destination_mapping"],
                "records": 125,
                "affected_percent": 16,
                "seed": 8074,
            },
        )
        exercise(
            "random",
            {"randomize": True, "records": 110, "affected_percent": 17, "seed": 790113},
        )
        exercise(
            "insufficient",
            {
                "faults": ["incomplete_evidence"],
                "records": 100,
                "affected_percent": 30,
                "seed": 404,
            },
        )
    finally:
        if active:
            request(JUDGE + "/reset", {"confirm": True})
        request(API + "/monitor/mode", {"mode": mode})
    return results


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    with httpx.Client(timeout=25, trust_env=False) as client:
        observed = run(client)
        (OUT / "demos.json").write_text(json.dumps(observed, indent=2) + "\n")
        print("Five workflows exercised. See", OUT)
