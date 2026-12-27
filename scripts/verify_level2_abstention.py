"""Verify the two abstention demos against an isolated local stack."""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", default="http://127.0.0.1:8000")
    parser.add_argument("--reference", default="http://127.0.0.1:8100")
    parser.add_argument("--controller", default="http://127.0.0.1:8101")
    parser.add_argument("--output", default="docs/submission/abstention-results.json")
    args = parser.parse_args()
    if any(
        urlparse(url).hostname not in {"localhost", "127.0.0.1"}
        for url in (args.backend, args.reference, args.controller)
    ):
        parser.error("Only the local demonstration stack is supported")
    headers = {
        "X-Control-Token": os.environ.get(
            "REFERENCE_CONTROL_TOKEN", "local-demo-control-token"
        )
    }
    results = []
    with httpx.Client(timeout=20) as client:

        def get(url):
            response = client.get(url)
            response.raise_for_status()
            return response.json()

        def post(url, data, control=False):
            response = client.post(url, json=data, headers=headers if control else None)
            response.raise_for_status()
            return response.json()

        def wait(check, seconds=90):
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                value = check()
                if value:
                    return value
                time.sleep(1)
            raise TimeoutError("Timed out waiting for the local demo")

        api = args.backend + "/api/v1"
        controller = args.controller
        original_mode = get(api + "/monitor")["mode"]
        try:
            post(controller + "/control/reset", {"confirm": True}, True)
            post(api + "/monitor/mode", {"mode": "autonomous"})
            # Collect at least three complete eight second count intervals.
            print("Establishing the volume baseline...", flush=True)
            time.sleep(34)
            for fault, domain in (
                ("low_demand", "shipment_volume"),
                ("incomplete_evidence", "reconciliation"),
            ):
                started = datetime.now(UTC)
                post(controller + "/control/fault", {"name": fault}, True)

                def find_signal(domain=domain, started=started):
                    for signal in get(api + "/monitor")["active_signals"]:
                        if signal.get("domain") == domain:
                            inv = get(
                                api + "/investigations/" + signal["investigation_id"]
                            )
                            if datetime.fromisoformat(inv["created_at"]) >= started:
                                return inv["id"]
                    return None

                identifier = wait(find_signal)

                def finished(identifier=identifier):
                    inv = get(api + "/investigations/" + identifier)
                    if inv.get("intelligence", {}).get("status") in {
                        "review_ready",
                        "blocked",
                    }:
                        return inv
                    if inv["status"] in {"failed", "cancelled", "provider_unavailable"}:
                        return inv
                    return None

                inv = wait(finished)
                intelligence = inv["intelligence"]
                packages = get(api + "/approval-packages")
                package = next(
                    p for p in packages if p["investigation_id"] == identifier
                )
                recon = get(args.reference + "/api/v1/shipments/reconciliation")
                result = {
                    "scenario": fault,
                    "investigation_id": identifier,
                    "status": inv["status"],
                    "classification": intelligence.get("detection"),
                    "critic_status": (intelligence.get("critic") or {}).get("status"),
                    "package_status": package["status"],
                    "options": len(package["options"]),
                    "reconciliation_match": recon["match"],
                }
                results.append(result)
                print(fault, inv["status"], package["status"], flush=True)
                if package["status"] != "blocked" or package["options"]:
                    raise RuntimeError("An unsupported advisory was prepared")
                if fault == "low_demand" and (
                    not recon["match"]
                    or (intelligence.get("detection") or {}).get("classification")
                    != "false_alarm_for_processing_loss"
                ):
                    raise RuntimeError(
                        "Low demand was not distinguished from processing loss"
                    )
                if fault == "incomplete_evidence" and recon["match"]:
                    raise RuntimeError(
                        "Expected observed data loss in the synthetic reference"
                    )
                if fault == "incomplete_evidence" and inv["status"] != "insufficient_evidence":
                    raise RuntimeError("Missing mechanism should produce an explicit abstention")
                post(controller + "/control/reset", {"confirm": True}, True)
                wait(
                    lambda: get(args.reference + "/api/v1/shipments/reconciliation")[
                        "match"
                    ]
                )
        finally:
            post(controller + "/control/reset", {"confirm": True}, True)
            post(api + "/monitor/mode", {"mode": original_mode})
            output = Path(args.output)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
