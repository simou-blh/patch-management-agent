import copy

import pytest

from patch_agent.approval import plan_hash
from patch_agent.rollout import RolloutRefused, run_rollout

TS = "2026-11-29T10:00:00Z"
OLD, NEW = "1:1.0-1", "1:1.0-2"


def plan_of(hosts=("vm-01", "vm-02", "vm-03"), deferred_hosts=()):
    packages = []
    for h in hosts:
        if h in deferred_hosts:
            packages.append({"host": h, "name": "demo-package:amd64", "current_version": OLD,
                             "proposed_version": None, "action": "defer", "priority": "low",
                             "advisories": [], "reason": "deferred"})
        else:
            packages.append({"host": h, "name": "demo-package:amd64", "current_version": OLD,
                             "proposed_version": NEW, "action": "patch", "priority": "high",
                             "advisories": ["CVE-2026-0001"], "reason": "fix"})
    return {"run_id": "run-1", "targets": list(hosts), "canary": hosts[0], "packages": packages,
            "verification": ["x"], "recovery": {"snapshot": "s", "previous_packages": True, "config_backup": True}}


def state_of(plan, decision="approved"):
    return {"plan": plan, "plan_hash": plan_hash(plan), "decision": decision, "decided_at": None}


# ---- good stage results ------------------------------------------------------

def preflight_ok(host, status="ready"):
    return {"schema_version": 1, "collected_at": TS, "targets": [host], "hosts": {host: {
        "status": status, "collected_at": TS, "checks": [],
        "backup": {"status": "verified", "detail": "ok", "files": []},
        "recovery_artifacts": {"status": "verified", "detail": "ok", "artifacts": []},
        "blocking": [] if status == "ready" else ["disk is full"], "error": None}}}


def patch_ok(host, status="applied", after=NEW, error=None):
    return {"schema_version": 1, "collected_at": TS, "target": host,
            "packages": {"demo-package:amd64": {
                "name": "demo-package:amd64", "architecture": "amd64", "status": status, "detail": "d",
                "installed_before": OLD, "installed_after": after, "target_version": NEW, "action": "patch",
                "service_restart": [], "error": None}},
            "summary": {"total": 1, "applied": int(status == "applied"), "skipped": 0, "deferred": 0,
                        "failed": int(status == "failed")}, "error": error}


def verify_ok(host, status="pass", observed=NEW, health="pass"):
    return {"schema_version": 1, "collected_at": TS, "target": host,
            "packages": {"demo-package:amd64": {
                "name": "demo-package:amd64", "architecture": "amd64", "status": status, "detail": "d",
                "expected_version": NEW, "observed_version": observed,
                "version_check": {"name": "demo-package:amd64", "architecture": "amd64", "status": status,
                                  "detail": "d", "data": {}},
                "health_checks": [{"service": "ssh", "check": "tcp", "status": health, "detail": "d"}]}},
            "summary": {"total": 1, "passed": int(status == "pass"), "failed": int(status == "fail"), "error": 0},
            "error": None}


def recover_ok(host, repair="succeeded", manual=False, restored="succeeded"):
    return {"schema_version": 1, "collected_at": TS, "target": host,
            "diagnostics": {"dpkg_audit": {}, "apt_policy": {}, "service_status": {}},
            "repair": {"attempted": True, "command": "apt-get -s -f install", "dry_run": True,
                       "result": repair, "detail": "d"},
            "restoration": {"previous_packages": [{"name": "demo-package", "previous_version": OLD,
                                                   "architecture": "amd64", "attempted": True,
                                                   "result": restored, "detail": "d"}],
                            "config_backups": []},
            "manual_intervention": manual, "error": None}


class FakeExecutor:
    """Records every call; ``script[(stage, host)]`` overrides the default good result."""

    def __init__(self, script=None):
        self.script, self.calls = script or {}, []

    def _answer(self, stage, host, default):
        self.calls.append((stage, host))
        value = self.script.get((stage, host), default)
        if isinstance(value, Exception):
            raise value
        return value

    def preflight(self, host):
        return self._answer("preflight", host, preflight_ok(host))

    def patch(self, host, packages, canary):
        self.last_patch_args = (host, packages, canary)
        return self._answer("patch", host, patch_ok(host))

    def verify(self, host, packages):
        return self._answer("verify", host, verify_ok(host))

    def recover(self, host):
        return self._answer("recover", host, recover_ok(host))


def run(plan=None, script=None, **kw):
    plan = plan or plan_of()
    ex = FakeExecutor(script)
    state = kw.pop("state", None) or state_of(plan)
    return run_rollout(state, ex, expected_hash=kw.pop("expected_hash", state["plan_hash"])), ex


# ---- happy path ----------------------------------------------------------------

def test_full_rollout_runs_canary_first_then_hosts_in_order():
    report, ex = run()
    assert report["final_status"] == "completed" and report["skipped"] == []
    assert [h["host"] for h in report["hosts"]] == ["vm-01", "vm-02", "vm-03"]
    assert [h["role"] for h in report["hosts"]] == ["canary", "fleet", "fleet"]
    assert all(h["outcome"] == "succeeded" for h in report["hosts"])
    assert [c for c in ex.calls if c[1] == "vm-01"] == [("preflight", "vm-01"), ("patch", "vm-01"), ("verify", "vm-01")]
    assert ("recover", "vm-01") not in ex.calls


def test_canary_need_not_be_first_in_targets():
    plan = plan_of()
    plan["canary"] = "vm-03"
    report, _ = run(plan)
    assert [h["host"] for h in report["hosts"]] == ["vm-03", "vm-01", "vm-02"]


def test_only_patch_entries_of_that_host_are_sent_to_the_executor():
    plan = plan_of(("vm-01",))
    plan["packages"].append({"host": "vm-01", "name": "other:amd64", "current_version": "1", "proposed_version": None,
                             "action": "defer", "priority": "low", "advisories": [], "reason": "r"})
    _, ex = run(plan)
    host, packages, canary = ex.last_patch_args
    assert host == "vm-01" and canary is True and [p["name"] for p in packages] == ["demo-package:amd64"]


def test_host_with_only_deferred_entries_is_not_touched_and_does_not_stop_the_rollout():
    report, ex = run(plan_of(deferred_hosts=("vm-02",)))
    outcomes = {h["host"]: h["outcome"] for h in report["hosts"]}
    assert outcomes == {"vm-01": "succeeded", "vm-02": "nothing_to_patch", "vm-03": "succeeded"}
    assert not [c for c in ex.calls if c[1] == "vm-02"]
    assert report["final_status"] == "completed"


# ---- stop rules ----------------------------------------------------------------

def test_canary_patch_failure_recovers_once_and_skips_the_fleet():
    report, ex = run(script={("patch", "vm-01"): patch_ok("vm-01", status="failed", after=OLD)})
    assert report["final_status"] == "stopped" and report["stopped_at"] == "vm-01"
    assert report["hosts"][0]["outcome"] == "recovery_unverified"
    assert report["skipped"] == ["vm-02", "vm-03"]
    assert ex.calls.count(("recover", "vm-01")) == 1
    assert not [c for c in ex.calls if c[1] in ("vm-02", "vm-03")]
    assert ("verify", "vm-01") not in ex.calls


def test_verify_failure_triggers_recovery():
    report, ex = run(script={("verify", "vm-01"): verify_ok("vm-01", status="fail", observed=OLD)})
    assert report["hosts"][0]["reason"].startswith("verify:") and ("recover", "vm-01") in ex.calls


def test_failing_health_check_triggers_recovery():
    report, ex = run(script={("verify", "vm-01"): verify_ok("vm-01", health="fail")})
    assert report["final_status"] == "stopped" and ("recover", "vm-01") in ex.calls


def test_skipped_health_check_is_not_a_failure():
    report, _ = run(script={("verify", "vm-01"): verify_ok("vm-01", health="skipped")})
    assert report["final_status"] == "completed"


def test_failure_on_second_host_stops_before_the_third():
    report, ex = run(script={("verify", "vm-02"): verify_ok("vm-02", status="fail", observed=OLD)})
    assert [h["outcome"] for h in report["hosts"]] == ["succeeded", "recovery_unverified"]
    assert report["stopped_at"] == "vm-02" and report["skipped"] == ["vm-03"]
    assert not [c for c in ex.calls if c[1] == "vm-03"]


def test_preflight_block_changes_nothing_and_does_not_recover():
    report, ex = run(script={("preflight", "vm-01"): preflight_ok("vm-01", status="not_ready")})
    assert report["hosts"][0]["outcome"] == "blocked" and "disk is full" in report["reason"]
    assert [c[0] for c in ex.calls] == ["preflight"]
    assert report["skipped"] == ["vm-02", "vm-03"]


def test_patch_host_error_counts_as_failure():
    err = {"code": "unreachable", "message": "ssh down"}
    report, ex = run(script={("patch", "vm-01"): patch_ok("vm-01", error=err)})
    assert "ssh down" in report["reason"] and ("recover", "vm-01") in ex.calls


def test_applied_at_the_wrong_version_is_a_failure():
    report, _ = run(script={("patch", "vm-01"): patch_ok("vm-01", after="9.9")})
    assert report["final_status"] == "stopped"


def test_missing_package_entry_is_a_failure():
    bad = patch_ok("vm-01")
    bad["packages"] = {}
    bad["summary"]["total"] = 0
    report, _ = run(script={("patch", "vm-01"): bad})
    assert "no entry" in report["reason"]


def test_result_for_another_host_is_a_failure():
    report, _ = run(script={("patch", "vm-01"): patch_ok("vm-02")})
    assert "not vm-01" in report["reason"]


# ---- bad executors -------------------------------------------------------------

def test_executor_exception_in_patch_is_a_failure_not_a_crash():
    report, ex = run(script={("patch", "vm-01"): RuntimeError("boom")})
    assert "RuntimeError: boom" in report["reason"] and ("recover", "vm-01") in ex.calls


def test_executor_exception_in_preflight_blocks_without_recovery():
    report, ex = run(script={("preflight", "vm-01"): RuntimeError("boom")})
    assert report["hosts"][0]["outcome"] == "blocked" and ("recover", "vm-01") not in ex.calls


def test_schema_invalid_result_is_a_failure():
    bad = patch_ok("vm-01")
    del bad["summary"]
    report, _ = run(script={("patch", "vm-01"): bad})
    assert "patch result is invalid" in report["reason"]


# ---- recovery outcomes ---------------------------------------------------------

@pytest.mark.parametrize("recovery", [
    recover_ok("vm-01", repair="failed"), recover_ok("vm-01", manual=True), recover_ok("vm-01", restored="failed")])
def test_a_problem_reported_by_recovery_is_recovery_failed(recovery):
    report, _ = run(script={("patch", "vm-01"): patch_ok("vm-01", status="failed", after=OLD),
                            ("recover", "vm-01"): recovery})
    assert report["hosts"][0]["outcome"] == "recovery_failed"
    assert "manual intervention" in report["hosts"][0]["reason"]


def test_a_crashing_recovery_is_recovery_failed_and_not_retried():
    report, ex = run(script={("patch", "vm-01"): patch_ok("vm-01", status="failed", after=OLD),
                             ("recover", "vm-01"): RuntimeError("no ssh")})
    assert report["hosts"][0]["outcome"] == "recovery_failed" and ex.calls.count(("recover", "vm-01")) == 1


def test_results_of_every_stage_are_kept_in_the_report():
    report, _ = run(script={("verify", "vm-01"): verify_ok("vm-01", status="fail", observed=OLD)})
    assert set(report["hosts"][0]["results"]) == {"preflight", "patch", "verify", "recover"}


# ---- refusals ------------------------------------------------------------------

@pytest.mark.parametrize("decision", ["pending", "rejected"])
def test_unapproved_plan_is_refused_and_nothing_runs(decision):
    ex = FakeExecutor()
    state = state_of(plan_of(), decision)
    with pytest.raises(RolloutRefused, match="approval"):
        run_rollout(state, ex, expected_hash=state["plan_hash"])
    assert ex.calls == []


def test_plan_changed_after_approval_is_refused():
    state = state_of(plan_of())
    state["plan"]["packages"][0]["proposed_version"] = "9.9"
    ex = FakeExecutor()
    with pytest.raises(RolloutRefused, match="plan changed"):
        run_rollout(state, ex, expected_hash=state["plan_hash"])
    assert ex.calls == []


def test_hash_the_reviewer_approved_must_match():
    ex = FakeExecutor()
    with pytest.raises(RolloutRefused, match="plan changed"):
        run_rollout(state_of(plan_of()), ex, expected_hash="0" * 64)
    assert ex.calls == []


def test_invalid_plan_is_refused():
    plan = plan_of()
    plan["canary"] = 5
    with pytest.raises(RolloutRefused, match="invalid"):
        run_rollout(state_of(plan), FakeExecutor(), expected_hash=plan_hash(plan))


def test_canary_without_a_patch_action_is_refused():
    with pytest.raises(RolloutRefused, match="canary"):
        run(plan_of(deferred_hosts=("vm-01",)))


def test_state_and_plan_are_not_modified():
    state = state_of(plan_of())
    before = copy.deepcopy(state)
    run(state=state)
    assert state == before
