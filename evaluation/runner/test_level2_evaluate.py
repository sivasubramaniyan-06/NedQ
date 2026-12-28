"""Regression checks for the isolated evaluation harness."""

import asyncio

from level2_cases import cases, telemetry
from level2_evaluate import conflict_check, evaluate_case, mechanism


def test_splits_are_disjoint_and_labels_stay_out_of_telemetry():
    development = cases("development")
    held_out = cases("held_out")
    assert len(development) == 4
    assert len(held_out) >= 20
    assert not {c["id"] for c in development} & {c["id"] for c in held_out}

    def keys(value):
        if isinstance(value, dict):
            return set(value).union(*(keys(v) for v in value.values()))
        if isinstance(value, list):
            return set().union(*(keys(v) for v in value))
        return set()

    for case in held_out:
        payload = telemetry(case)
        assert not {
            "expected",
            "expected_mechanism",
            "split",
            "kind",
            "incident",
        } & keys(payload)


def test_real_filter_investigation_and_policy():
    row = asyncio.run(evaluate_case(cases()[0]))
    assert row["detected"]
    assert row["reported_mechanism"] == "filter"
    assert row["valid_citations"] == row["citation_count"] > 0
    assert row["simulation_correct"]
    assert row["invalid_approvals"] == 0
    assert row["invalid_critic_blocked"]


def test_unavailable_provider_and_conflicting_observations():
    selected = {c["id"]: c for c in cases()}
    row = asyncio.run(evaluate_case(selected["provider-unavailable"]))
    assert row["status"] == "provider_unavailable"
    assert row["invalid_approvals"] == 0
    assert conflict_check()["blocked"]
    assert mechanism("Insufficient evidence to establish a root cause.") == "abstain"
