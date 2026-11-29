import copy

import pytest

from patch_agent.approval import plan_hash
from patch_agent.plan_generator import NothingToPatch, PLAN_VALIDATOR, generate_plan

DEMO = "demo-package:amd64"


def finding(advisory_id="CVE-2026-0001", status="affected", urgency="high"):
    return {"advisory_id": advisory_id, "status": status, "fixed_version": "1:1.0-2",
            "urgency": urgency, "reason": "installed_before_fix"}


def patch_result(host="vm-01", package=DEMO, installed="1:1.0-1", proposed="1:1.0-2", priority="high",
                 findings=None):
    return {"host": host, "package": package, "installed": installed,
            "source": {"name": "demo-source", "version": installed}, "status": "affected",
            "findings": findings if findings is not None else [finding()],
            "decision": {"action": "patch", "proposed_version": proposed, "proposed_source_version": proposed,
                         "priority": priority, "reason": f"Candidate {proposed} resolves it."}}


def defer_result(host="vm-01", package="other:amd64", reason="No fixed version is published."):
    return {"host": host, "package": package, "installed": "2.0-1",
            "source": {"name": "other", "version": "2.0-1"}, "status": "affected",
            "findings": [finding("CVE-2026-0002")],
            "decision": {"action": "defer", "proposed_version": None, "proposed_source_version": None,
                         "priority": "low", "reason": reason}}


def clean_result(host="vm-02", package="clean:amd64"):
    return {"host": host, "package": package, "installed": "4.2-1",
            "source": {"name": "clean", "version": "4.2-1"}, "status": "no_known_advisory",
            "findings": [], "decision": None}


def assessment(*results):
    return {"schema_version": 1, "results": list(results)}


def check_like_validate_plan(plan, evidence_packages):
    """The structural rules of approval.validate_plan, minus evidence freshness."""
    PLAN_VALIDATOR.validate(plan)
    targets = set(plan["targets"])
    assert plan["canary"] in targets
    seen = set()
    for p in plan["packages"]:
        assert p["host"] in targets and (p["host"], p["name"]) not in seen
        seen.add((p["host"], p["name"]))
        known = evidence_packages[(p["host"], p["name"])]
        assert known["installed"] == p["current_version"]
        if p["action"] == "patch":
            assert not p["name"].startswith(("linux-", "kernel"))
            assert p["proposed_version"] in {c["version"] for c in known["candidates"]}
        else:
            assert p["proposed_version"] is None
    assert {p["host"] for p in plan["packages"]} == targets


def evidence_for(*results):
    return {(r["host"], r["package"]): {"installed": r["installed"], "candidates": (
        [{"version": r["decision"]["proposed_version"]}] if r["decision"] and r["decision"]["proposed_version"] else [])}
        for r in results}


def test_patch_decision_becomes_a_valid_plan_entry():
    r = patch_result()
    plan = generate_plan(assessment(r), run_id="run-1", snapshot="baseline-1")
    assert plan["packages"] == [{"host": "vm-01", "name": DEMO, "current_version": "1:1.0-1",
                                 "proposed_version": "1:1.0-2", "action": "patch", "priority": "high",
                                 "advisories": ["CVE-2026-0001"], "reason": "Candidate 1:1.0-2 resolves it."}]
    assert (plan["targets"], plan["canary"]) == (["vm-01"], "vm-01")
    assert plan["recovery"] == {"snapshot": "baseline-1", "previous_packages": True, "config_backup": True}
    check_like_validate_plan(plan, evidence_for(r))


def test_deferrals_are_kept_with_null_version():
    a, b = patch_result(), defer_result()
    plan = generate_plan(assessment(a, b), run_id="run-1", snapshot="s")
    deferred = [p for p in plan["packages"] if p["action"] == "defer"]
    assert deferred[0]["proposed_version"] is None and deferred[0]["priority"] == "low"
    check_like_validate_plan(plan, evidence_for(a, b))


def test_fixed_and_clean_packages_are_left_out_and_their_hosts_are_not_targets():
    a, c = patch_result(), clean_result()
    plan = generate_plan(assessment(a, c), run_id="run-1", snapshot="s")
    assert plan["targets"] == ["vm-01"]
    assert all(p["name"] != "clean:amd64" for p in plan["packages"])


def test_only_uncertain_and_affected_findings_become_advisories():
    r = patch_result(findings=[finding("CVE-2026-0009"), finding("CVE-2026-0003", "fixed"),
                               finding("CVE-2026-0001", "uncertain")])
    plan = generate_plan(assessment(r), run_id="run-1", snapshot="s")
    assert plan["packages"][0]["advisories"] == ["CVE-2026-0001", "CVE-2026-0009"]


def test_kernel_patch_is_forced_to_defer():
    r = patch_result(package="linux-image-amd64")
    other = patch_result(host="vm-01")
    plan = generate_plan(assessment(r, other), run_id="run-1", snapshot="s")
    kernel = next(p for p in plan["packages"] if p["name"] == "linux-image-amd64")
    assert kernel["action"] == "defer" and kernel["proposed_version"] is None
    assert kernel["reason"].startswith("Kernel changes are deferred in the MVP.")
    check_like_validate_plan(plan, evidence_for(r, other))


def test_nothing_to_patch_is_an_explicit_outcome():
    with pytest.raises(NothingToPatch) as info:
        generate_plan(assessment(clean_result()), run_id="run-1", snapshot="s")
    assert info.value.deferred == []
    with pytest.raises(NothingToPatch) as info:
        generate_plan(assessment(defer_result()), run_id="run-1", snapshot="s")
    assert info.value.deferred[0][:2] == ("vm-01", "other:amd64")
    with pytest.raises(NothingToPatch):  # a kernel-only patch is deferred, so nothing is left
        generate_plan(assessment(patch_result(package="linux-image-amd64")), run_id="run-1", snapshot="s")


def test_canary_defaults_to_first_host_with_a_patch_action():
    a = defer_result(host="vm-01")
    b, c = patch_result(host="vm-02"), patch_result(host="vm-03")
    plan = generate_plan(assessment(c, b, a), run_id="run-1", snapshot="s")
    assert plan["targets"] == ["vm-01", "vm-02", "vm-03"] and plan["canary"] == "vm-02"


def test_explicit_canary_must_have_a_patch_action():
    a, b = defer_result(host="vm-01"), patch_result(host="vm-02")
    assert generate_plan(assessment(a, b), run_id="r", snapshot="s", canary="vm-02")["canary"] == "vm-02"
    with pytest.raises(ValueError, match="nothing to patch"):
        generate_plan(assessment(a, b), run_id="r", snapshot="s", canary="vm-01")
    with pytest.raises(ValueError, match="no package decision"):
        generate_plan(assessment(a, b), run_id="r", snapshot="s", canary="vm-09")


def test_host_without_any_assessment_result_is_refused_when_evidence_hosts_are_given():
    with pytest.raises(ValueError, match="vm-02"):
        generate_plan(assessment(patch_result()), run_id="r", snapshot="s", evidence_hosts=["vm-01", "vm-02"])
    generate_plan(assessment(patch_result(), clean_result()), run_id="r", snapshot="s",
                  evidence_hosts=["vm-01", "vm-02"])


@pytest.mark.parametrize("run_id", ["", "bad id", "-x", "x" * 65])
def test_invalid_run_id_is_refused(run_id):
    with pytest.raises(Exception):
        generate_plan(assessment(patch_result()), run_id=run_id, snapshot="s")


def test_empty_snapshot_name_is_refused():
    with pytest.raises(Exception):
        generate_plan(assessment(patch_result()), run_id="r", snapshot="")


def test_output_is_deterministic_and_independent_of_result_order():
    a, b = patch_result(host="vm-02"), patch_result(host="vm-01")
    one = generate_plan(assessment(a, b), run_id="r", snapshot="s")
    two = generate_plan(assessment(b, a), run_id="r", snapshot="s")
    assert one == two and plan_hash(one) == plan_hash(two)


def test_input_is_not_modified():
    data = assessment(patch_result(), defer_result())
    before = copy.deepcopy(data)
    generate_plan(data, run_id="r", snapshot="s")
    assert data == before


def test_malformed_assessment_is_refused():
    with pytest.raises(ValueError):
        generate_plan({"schema_version": 1}, run_id="r", snapshot="s")
