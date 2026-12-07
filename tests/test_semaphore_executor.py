"""Executor tests with a fake Semaphore transport: no network, no VMs.

Covers the binding (per-host limit, plan-derived environment, approval gate),
envelope extraction (ANSI stripping), terminal-status handling and the v2
report schema. Live behaviour is a separate acceptance gate.
"""

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from patch_agent.approval import plan_hash
from patch_agent.semaphore_executor import (SemaphoreExecutor, build_report,
                                            _log_text)

ROOT = Path(__file__).resolve().parent.parent


def plan():
    return {
        "run_id": "exec-test-run",
        "targets": ["vm-01", "vm-02"],
        "canary": "vm-01",
        "packages": [
            {"host": "vm-01", "name": "curl", "current_version": "8.21.0-1",
             "proposed_version": "8.21.0-2", "action": "patch", "priority": "high",
             "advisories": ["CVE-TEST-1"], "reason": "test"},
            {"host": "vm-02", "name": "curl", "current_version": "8.21.0-1",
             "proposed_version": None, "action": "defer", "priority": "low",
             "advisories": [], "reason": "test defer"},
        ],
        "verification": ["version recheck"],
        "recovery": {"snapshot": "ready", "previous_packages": True, "config_backup": True},
    }


def evidence():
    return {"schema_version": 1, "collected_at": "2026-11-30T15:00:00Z",
            "targets": ["vm-01", "vm-02"],
            "hosts": {
                "vm-01": {"status": "ok", "collected_at": "2026-11-30T15:00:00Z", "error": None,
                          "packages": {"curl:amd64": {
                              "installed": "8.21.0-1",
                              "source": {"name": "curl", "version": "8.21.0-1"},
                              "candidates": [{"version": "8.21.0-2", "source": None,
                                              "origins": [{"uri": "https://deb.debian.org/debian",
                                                           "suite": "bookworm-security", "component": "main"}]}]}}},
                "vm-02": {"status": "ok", "collected_at": "2026-11-30T15:00:00Z", "error": None,
                          "packages": {"curl:amd64": {
                              "installed": "8.21.0-1",
                              "source": {"name": "curl", "version": "8.21.0-1"},
                              "candidates": [{"version": "8.21.0-2", "source": None,
                                              "origins": [{"uri": "https://deb.debian.org/debian",
                                                           "suite": "bookworm-security", "component": "main"}]}]}}}}}


TEMPLATES = {"inspect": 1, "patch": 2, "preflight": 3, "recover": 4, "verify": 5}


class FakeStore:
    def __init__(self, decision="approved", plan_override=None):
        self._plan = plan_override or plan()
        self._decision = decision

    def status(self, run_id):
        return {"plan": self._plan, "plan_hash": plan_hash(self._plan),
                "decision": self._decision, "decided_at": "2026-11-30T15:30:00Z"}


class FakeHttp:
    """Records calls; returns scripted responses by (method, path pattern)."""

    def __init__(self):
        self.calls = []
        self.task_id = 7
        self.status_sequence = ["running", "success"]
        self.lines = []

    def login(self):
        self.calls.append(("POST", "/api/auth/login", None))

    def get(self, path):
        self.calls.append(("GET", path, None))
        if "/output" in path:
            payload = [{"id": 0, "task_id": 7, "time": "2026-11-30T15:40:00Z",
                        "output": line} for line in self.lines]
            return json.dumps(payload)
        return {"id": self.task_id, "status": self.status_sequence.pop(0)
                if self.status_sequence else "success"}

    def post(self, path, body):
        self.calls.append(("POST", path, body))
        return {"id": self.task_id}

    def posted_bodies(self, path_contains):
        return [c[2] for c in self.calls if c[0] == "POST" and path_contains in c[1]]


def lines_with(marker, envelope):
    """Render an emitted envelope as ANSI-colored log lines."""
    import re
    pretty = json.dumps({marker: envelope}, indent=2)
    return [f"\x1b[0;32m{line}" for line in pretty.splitlines()]


def make_executor(store=None, http=None):
    http = http or FakeHttp()
    store = store or FakeStore()
    executor = SemaphoreExecutor(http, 1, TEMPLATES, store, "exec-test-run",
                                 plan_hash(plan()), evidence())
    return executor, http, store


def preflight_envelope():
    return {"schema_version": 1, "collected_at": "2026-11-30T16:00:00Z",
            "targets": ["vm-01"],
            "hosts": {"vm-01": {"status": "ready", "collected_at": "2026-11-30T16:00:00Z",
                                "checks": [], "blocking": [],
                                "backup": {"status": "ok", "detail": "backed up",
                                           "files": [{"path": "/var/backups/curl.conf"}]},
                                "recovery_artifacts": {"status": "ok", "detail": "cached",
                                                       "artifacts": []},
                                "error": None}}}


def patch_envelope():
    return {"schema_version": 1, "collected_at": "2026-11-30T16:05:00Z", "target": "vm-01",
            "canary": True,
            "packages": {"curl": {"status": "applied", "installed_after": "8.21.0-2"}},
            "summary": {"total": 1, "applied": 1, "skipped": 0, "deferred": 0, "failed": 0},
            "error": None}


def verify_envelope():
    return {"schema_version": 1, "collected_at": "2026-11-30T16:10:00Z", "target": "vm-01",
            "packages": {"curl": {"status": "pass", "observed_version": "8.21.0-2",
                                  "health_checks": [{"service": "curl", "check": "version",
                                                     "status": "pass"}]}},
            "summary": {"total": 1, "passed": 1, "failed": 0, "error": 0},
            "error": None}


def test_preflight_task_scopes_to_host_and_passes_envelope_through():
    executor, http, _ = make_executor()
    http.lines = lines_with("fleet_preflight", preflight_envelope())
    result = executor.preflight("vm-01")
    assert result["hosts"]["vm-01"]["status"] == "ready"
    body = http.posted_bodies("/tasks")[0]
    assert body["template_id"] == 3 and body["limit"] == "vm-01"
    env = json.loads(body["environment"])
    assert env["preflight_expectations"] == [{"name": "curl", "action": "patch",
                                              "architecture": "amd64",
                                              "expected_installed": "8.21.0-1",
                                              "target_version": "8.21.0-2"}]


def test_patch_derives_arguments_from_the_stored_plan():
    executor, http, store = make_executor()
    http.lines = lines_with("host_patch", patch_envelope())
    before = len(http.calls)
    packages = [p for p in plan()["packages"] if p["host"] == "vm-01" and p["action"] == "patch"]
    result = executor.patch("vm-01", packages, True)
    assert result["packages"]["curl"]["installed_after"] == "8.21.0-2"
    body = http.posted_bodies("/tasks")[0]
    assert body["template_id"] == 2 and body["limit"] == "vm-01"
    env = json.loads(body["environment"])
    assert env["patch_expectations"] == [{"name": "curl", "action": "patch",
                                          "architecture": "amd64",
                                          "expected_installed": "8.21.0-1",
                                          "target_version": "8.21.0-2"}]
    assert env["patch_candidates"]["curl"]["candidates"][0]["version"] == "8.21.0-2"
    assert env["patch_canary"] == "true" and env["deployment_unblocked"] == "true"
    # the gate re-read the approval state before the mutating call
    assert store.status("exec-test-run")["decision"] == "approved"
    assert len(http.calls) > before


def test_patch_refuses_when_approval_is_missing_and_never_posts_a_task():
    executor, http, _ = make_executor(store=FakeStore(decision="pending"))
    packages = [p for p in plan()["packages"] if p["host"] == "vm-01" and p["action"] == "patch"]
    with pytest.raises(ValueError, match="approval gate refused"):
        executor.patch("vm-01", packages, True)
    assert http.posted_bodies("/tasks") == []


def test_patch_refuses_when_the_plan_hash_changed():
    store = FakeStore()
    tampered = plan()
    tampered["packages"][0]["reason"] = "tampered after review"
    store._plan = tampered  # status still reports the originally approved hash
    executor, http, _ = make_executor(store=store)
    packages = [p for p in plan()["packages"] if p["host"] == "vm-01" and p["action"] == "patch"]
    with pytest.raises(ValueError, match="plan changed"):
        executor.patch("vm-01", packages, True)
    assert http.posted_bodies("/tasks") == []


def test_verify_sends_expectations_and_returns_envelope():
    executor, http, _ = make_executor()
    http.lines = lines_with("host_verify", verify_envelope())
    packages = [p for p in plan()["packages"] if p["host"] == "vm-01" and p["action"] == "patch"]
    result = executor.verify("vm-01", packages)
    assert result["packages"]["curl"]["status"] == "pass"
    body = http.posted_bodies("/tasks")[0]
    env = json.loads(body["environment"])
    assert body["template_id"] == 5 and body["limit"] == "vm-01"
    assert env["verify_expectations"] == [{"name": "curl", "architecture": "amd64",
                                           "expected_version": "8.21.0-2"}]
    assert env["deployment_unblocked"] == "true"


def test_recover_derivations_come_from_stashed_stages():
    executor, http, _ = make_executor()
    http.status_sequence = ["running", "success"] * 3
    http.lines = lines_with("fleet_preflight", preflight_envelope())
    executor.preflight("vm-01")
    http.lines = lines_with("host_patch", patch_envelope())
    packages = [p for p in plan()["packages"] if p["host"] == "vm-01" and p["action"] == "patch"]
    executor.patch("vm-01", packages, True)
    packages = [p for p in plan()["packages"] if p["host"] == "vm-01" and p["action"] == "patch"]
    executor.patch("vm-01", packages, True)
    http.lines = lines_with("host_recover", {
        "schema_version": 1, "collected_at": "2026-11-30T16:20:00Z", "target": "vm-01",
        "diagnostics": {}, "repair": {"attempted": True, "command": "apt", "dry_run": False,
                                      "result": "ok", "detail": ""},
        "restoration": {"previous_packages": [{"name": "curl", "version": "8.21.0-1",
                                               "result": "restored"}],
                        "config_backups": [{"path": "/var/backups/curl.conf", "result": "restored"}]},
        "manual_intervention": False, "error": None})
    result = executor.recover("vm-01")
    assert result["manual_intervention"] is False
    body = http.posted_bodies("/tasks")[-1]
    env = json.loads(body["environment"])
    assert env["recover_previous_packages"] == [{"name": "curl", "previous_version": "8.21.0-1",
                                                 "architecture": "amd64"}]
    assert env["recover_config_paths"] == ["/var/backups/curl.conf"]


def test_failed_task_with_error_envelope_is_returned_not_swallowed():
    executor, http, _ = make_executor()
    envelope = patch_envelope()
    envelope["error"] = {"code": "apt_error", "message": "dpkg locked"}
    envelope["summary"]["failed"] = 1
    http.status_sequence = ["running", "error"]
    http.lines = lines_with("host_patch", envelope)
    result = executor.patch("vm-01", [{"name": "curl", "current_version": "8.21.0-1",
                                       "proposed_version": "8.21.0-2"}], True)
    assert result["error"]["code"] == "apt_error"


def test_failed_task_without_envelope_raises():
    executor, http, _ = make_executor()
    http.status_sequence = ["error"]
    http.lines = ["fatal: unable to access"]
    with pytest.raises(ValueError):
        executor.patch("vm-01", [{"name": "curl", "current_version": "8.21.0-1",
                                  "proposed_version": "8.21.0-2"}], True)


def test_ansi_is_stripped_before_extraction():
    text = _log_text(json.dumps([{"output": "\x1b[0m\x1b[0;32m\"host_patch\": {\"target\": \"vm-01\"}"}]))
    assert "\x1b" not in text
    envelope = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
    assert envelope == {"target": "vm-01"}


def test_build_report_satisfies_the_team_schema():
    schema = json.loads((ROOT / "schemas" / "report.schema.json").read_text())
    validator = Draft202012Validator(schema)
    state = FakeStore().status("exec-test-run")
    executor, http, _ = make_executor()
    http.status_sequence = ["running", "success"] * 4
    http.lines = lines_with("fleet_preflight", preflight_envelope())
    executor.preflight("vm-01")
    http.lines = lines_with("host_patch", patch_envelope())
    packages = [p for p in plan()["packages"] if p["host"] == "vm-01" and p["action"] == "patch"]
    executor.patch("vm-01", packages, True)
    http.lines = lines_with("host_verify", verify_envelope())
    executor.verify("vm-01", packages)

    rollout = {"run_id": "exec-test-run", "plan_hash": plan_hash(plan()),
               "final_status": "completed", "stopped_at": None, "reason": None,
               "hosts": [{"host": "vm-01", "role": "canary", "outcome": "succeeded",
                          "reason": None, "results": {
                              "preflight": preflight_envelope(),
                              "patch": patch_envelope(),
                              "verify": verify_envelope()}}],
               "skipped": ["vm-02"]}
    report = build_report(state, plan_hash(plan()), rollout, executor)
    assert list(validator.iter_errors(report)) == []
    assert report["final_status"] == "succeeded"
    assert len(report["jobs"]) == 8                       # 4 executed + 4 skipped for vm-02
    assert [j for j in report["jobs"] if j["status"] == "succeeded"]
    assert [j for j in report["jobs"] if j["status"] == "skipped"]
    assert report["observed_versions"]["curl"] == "8.21.0-2"

    blocked = {"run_id": "r", "timestamp": "2026-11-30T16:00:00Z",
               "plan_hash": plan_hash(plan()), "approval": "pending",
               "final_status": "blocked", "reason": "human approval required",
               "jobs": [], "recovery": []}
    assert list(validator.iter_errors(blocked)) == []
    assert list(validator.iter_errors(report)) == []  # the enriched report revalidates too
