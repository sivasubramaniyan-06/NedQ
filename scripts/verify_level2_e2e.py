"""Exercise the isolated local demo. The controller is never exposed to NEDQ.

Run with the local stack already running. Outputs contain synthetic evidence only.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", default="http://127.0.0.1:8000")
    parser.add_argument("--reference", default="http://127.0.0.1:8100")
    parser.add_argument("--controller", default="http://127.0.0.1:8101")
    parser.add_argument("--output", default="docs/submission")
    args = parser.parse_args()
    for url in (args.backend, args.reference, args.controller):
        if urlparse(url).hostname not in {"localhost", "127.0.0.1"}:
            parser.error("Only the local demonstration stack is supported")
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    headers = {
        "X-Control-Token": os.environ.get(
            "REFERENCE_CONTROL_TOKEN", "local-demo-control-token"
        )
    }
    with httpx.Client(timeout=20) as client:

        def get(url: str):
            response = client.get(url)
            response.raise_for_status()
            return response.json()

        def post(url: str, body: dict, *, control: bool = False):
            response = client.post(url, json=body, headers=headers if control else None)
            response.raise_for_status()
            return response.json()

        def wait(check, seconds: int = 90):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                value = check()
                if value:
                    return value
                time.sleep(1)
            raise TimeoutError("Timed out waiting for the local demo")

        api = args.backend + "/api/v1"
        post(args.controller + "/control/reset", {"confirm": True}, control=True)
        wait(
            lambda: get(args.reference + "/api/v1/shipments/reconciliation").get(
                "match"
            )
        )
        before = get(api + "/monitor")
        post(api + "/monitor/mode", {"mode": "autonomous"})
        try:
            post(
                args.controller + "/control/fault",
                {"name": "incorrect_filter"},
                control=True,
            )
            wait(
                lambda: (
                    not get(args.reference + "/api/v1/shipments/reconciliation").get(
                        "match"
                    )
                )
            )
            active = wait(
                lambda: next(
                    (
                        s
                        for s in get(api + "/monitor")["active_signals"]
                        if s.get("domain") == "reconciliation"
                    ),
                    None,
                )
            )
            identifier = active["investigation_id"]
            print("Investigation:", identifier, flush=True)

            def finished():
                current = get(api + "/investigations/" + identifier)
                if current.get("intelligence", {}).get("status") in {
                    "review_ready",
                    "blocked",
                }:
                    return current
                if current.get("status") in {
                    "failed",
                    "cancelled",
                    "provider_unavailable",
                }:
                    return current
                return None

            inv = wait(finished)
            if inv.get("status") != "completed":
                raise RuntimeError(
                    "Investigation did not complete: " + str(inv.get("status"))
                )
            package = post(api + "/approval-packages", {"investigation_id": identifier})
            print("Package:", package["id"], "status:", package["status"], flush=True)
            if package["status"] != "pending":
                raise RuntimeError("Advisory blocked: " + str(package.get("blockers")))
            decision = post(
                api + "/approval-packages/" + package["id"] + "/decisions",
                {
                    "action": "approve",
                    "version": package["version"],
                    "reviewer": "Demo reviewer",
                    "comment": "Reviewed the synthetic advisory; no change is executed.",
                },
            )
            for fmt in ("json", "html"):
                response = client.get(
                    api + "/approval-packages/" + package["id"] + "/export",
                    params={"format": fmt},
                )
                response.raise_for_status()
                (out / ("approval-package." + fmt)).write_text(
                    response.text, encoding="utf-8"
                )
            trace = {
                key: inv.get(key)
                for key in (
                    "id",
                    "status",
                    "mode",
                    "provider",
                    "model",
                    "tool_calls",
                    "llm_calls",
                    "token_usage",
                    "events",
                )
            }
            trace["intelligence"] = get(api + "/intelligence/" + identifier)
            (out / "investigation-trace.json").write_text(
                json.dumps(trace, indent=2), encoding="utf-8"
            )
            observed = get(args.reference + "/api/v1/shipments/reconciliation")
            if observed.get("match"):
                raise RuntimeError(
                    "Target unexpectedly recovered before controller reset"
                )
            print(
                "Decision:",
                decision["status"],
                "target remains mismatched:",
                not observed["match"],
                flush=True,
            )
        finally:
            post(args.controller + "/control/reset", {"confirm": True}, control=True)
            post(api + "/monitor/mode", {"mode": before["mode"]})
            wait(
                lambda: get(args.reference + "/api/v1/shipments/reconciliation").get(
                    "match"
                )
            )
            print("Reference recovery verified.", flush=True)


if __name__ == "__main__":
    main()
