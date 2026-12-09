"""Tests for the report/log audit (S4.3): synthetic reports and saved logs only."""

import json

import pytest

from patch_agent.report_audit import audit_report, load_logs, main

HASH = "a" * 64
TS = "2026-12-09T10:00:00Z"


def log_text_for(marker: str, envelope: dict) -> str:
    """Render an envelope as the ANSI-coloured log block the playbooks emit."""
    pretty = json.dumps({marker: envelope}, indent=2)
    return "\n".join(f"\x1b[0;32m{line}" for line in pretty.splitlines())


def job(host: str, stage: str, task_id: int, status: str = "succeeded") -> dict:
    return {
        "host": host, "stage": stage, "template": stage, "task_id": str(task_id),
        "status": status,
        "started_at": TS if status != "skipped" else None,
        "finished_at": TS if status in ("succeeded", "failed", "unknown") else None,
        "log_ref": f"/api/project/1/tasks/{task_id}/output",
    }


def succeeded_report() -> dict:
    return {
        "run_id": "audit-run", "timestamp": TS, "plan_hash": HASH, "approval": "approved",
        "final_status": "succeeded", "reason": "canary and fleet verified",
        "jobs": [job("vm-01", "preflight", 1), job("vm-01", "patch", 2),
                 job("vm-01", "verify", 3)],
        "recovery": [],
        "observed_versions": {"curl:amd64": "8.21.0-2"},
    }


def good_logs() -> dict:
    return {
        "1": log_text_for("fleet_preflight", {"hosts": {"vm-01": {"status": "ready"}}}),
        "2": log_text_for("host_patch", {"target": "vm-01"}),
        "3": log_text_for("host_verify", {
            "target": "vm-01",
            "packages": {"curl:amd64": {"observed_version": "8.21.0-2"}},
        }),
    }


def test_consistent_report_and_logs_have_no_problems():
    assert audit_report(succeeded_report(), good_logs()) == []


def test_missing_log_is_reported():
    logs = good_logs()
    del logs["2"]
    problems = audit_report(succeeded_report(), logs)
    assert problems and "no log for task 2" in problems[0]


def test_wrong_target_is_reported():
    logs = good_logs()
    logs["2"] = log_text_for("host_patch", {"target": "vm-02"})
    problems = audit_report(succeeded_report(), logs)
    assert any("not 'vm-01'" in problem for problem in problems)


def test_observed_version_mismatch_is_reported():
    logs = good_logs()
    logs["3"] = log_text_for("host_verify", {
        "target": "vm-01",
        "packages": {"curl:amd64": {"observed_version": "8.21.0-1"}},
    })
    problems = audit_report(succeeded_report(), logs)
    assert any("8.21.0-1" in problem and "8.21.0-2" in problem for problem in problems)


def test_missing_marker_is_reported():
    logs = good_logs()
    logs["2"] = "task finished without an envelope"
    problems = audit_report(succeeded_report(), logs)
    assert any("marker" in problem for problem in problems)


def test_skipped_jobs_need_no_log():
    report = succeeded_report()
    report["jobs"].append(job("vm-02", "preflight", 0, status="skipped"))
    report["jobs"][-1]["task_id"] = None
    assert audit_report(report, good_logs()) == []


def test_recovery_manual_intervention_must_match():
    report = {
        "run_id": "audit-run", "timestamp": TS, "plan_hash": HASH, "approval": "approved",
        "final_status": "failed", "reason": "patch failed",
        "jobs": [job("vm-01", "preflight", 1), job("vm-01", "patch", 2, status="failed"),
                 job("vm-01", "recover", 3, status="failed")],
        "recovery": [{"host": "vm-01", "status": "succeeded", "detail": "restored",
                      "manual_intervention": False}],
    }
    logs = good_logs()
    logs["3"] = log_text_for("host_recover", {"target": "vm-01", "manual_intervention": True})
    problems = audit_report(report, logs)
    assert any("manual_intervention=True" in problem for problem in problems)


def test_cli_writes_problems_and_exit_codes(tmp_path, capsys):
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps(succeeded_report()), encoding="utf-8")
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    for task_id, text in good_logs().items():
        (logs_dir / f"{task_id}.log").write_text(text, encoding="utf-8")

    assert main([str(report_path), "--logs", str(logs_dir)]) == 0
    assert "3 executed job(s)" in capsys.readouterr().out

    (logs_dir / "2.log").unlink()
    assert main([str(report_path), "--logs", str(logs_dir)]) == 1
    assert "no log for task 2" in capsys.readouterr().err
