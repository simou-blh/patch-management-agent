"""Tests for the automated evidence harvest (fake HTTP, no network).

Covers: task selection (latest SUCCESSFUL inspect run only), envelope
extraction with ANSI stripping, contract validation, and publishing through
the real collector path into an isolated data directory.
"""

import json
from pathlib import Path

import pytest

from patch_agent.auto_evidence import harvest_latest
from patch_agent.collector import publish_evidence
from patch_agent.evidence import validate_evidence_contract

ROOT = Path(__file__).resolve().parent.parent


def envelope(collected_at="2026-12-07T13:36:05Z"):
    pkg = {"installed": "8.21.0-1", "source": {"name": "curl", "version": "8.21.0-1"},
           "candidates": [{"version": "8.21.0-2", "source": None,
                           "origins": [{"uri": "https://deb.debian.org/debian",
                                        "suite": "bookworm-security", "component": "main"}]}]}
    return {"schema_version": 1, "collected_at": collected_at,
            "targets": ["vm-01", "vm-02"],
            "hosts": {name: {"status": "ok", "collected_at": collected_at,
                             "packages": {"curl:amd64": pkg}, "error": None}
                      for name in ("vm-01", "vm-02")}}


class FakeHttp:
    def __init__(self, tasks, outputs):
        self.tasks, self.outputs = tasks, outputs
        self.fetched = []

    def get(self, path):
        self.fetched.append(path)
        if path.endswith("/tasks"):
            return self.tasks
        if "/output" in path:
            task_id = int(path.split("/tasks/")[1].split("/")[0])
            return json.dumps([{"id": 0, "task_id": task_id, "time": "t",
                                "output": line} for line in self.outputs[task_id]])
        raise AssertionError(f"unexpected GET {path}")


def ansi_lines(envelope):
    pretty = json.dumps({"fleet_evidence": envelope}, indent=2)
    return [f"\x1b[0;32m{line}" for line in pretty.splitlines()]


def task(task_id, template_id, status, commit="abcdef123456"):
    return {"id": task_id, "template_id": template_id, "status": status,
            "commit_hash": commit, "created": "2026-12-07T13:00:00Z"}


INSPECT = 1  # ids.json binding under test


def test_harvest_picks_latest_successful_inspect_only():
    runs = [task(10, INSPECT, "error"),            # failed inspect — skipped
            task(11, 2, "success"),                # patch run — different template
            task(12, INSPECT, "success", commit="feed0001"),
            task(13, INSPECT, "running"),          # not terminal — skipped
            task(14, INSPECT, "success", commit="feed0002")]
    outputs = {12: ansi_lines(envelope()), 14: ansi_lines(envelope())}
    http = FakeHttp(runs, outputs)

    picked, env = harvest_latest(http, 1, INSPECT)
    assert picked["id"] == 14 and picked["commit_hash"] == "feed0002"
    assert len(http.fetched) == 2                     # list + one output fetch
    validate_evidence_contract(env)
    assert env["hosts"]["vm-01"]["status"] == "ok"


def test_harvest_refuses_when_no_successful_inspect_exists():
    tasks = [task(10, INSPECT, "error"), task(11, 2, "success")]
    with pytest.raises(ValueError, match="no successful inspect run"):
        harvest_latest(FakeHttp(tasks, {}), 1, INSPECT)


def test_harvest_rejects_envelope_that_breaks_the_contract():
    bad = envelope()
    del bad["hosts"]["vm-01"]["error"]                # ok hosts must carry error: null
    tasks = [task(20, INSPECT, "success")]
    with pytest.raises(Exception):
        harvest_latest(FakeHttp(tasks, {20: ansi_lines(bad)}), 1, INSPECT)


def test_harvest_publishes_through_the_real_collector(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    monkeypatch.setenv("PATCH_AGENT_EVIDENCE_MAX_AGE_SECONDS", "3600")
    monkeypatch.setenv("PATCH_AGENT_DATA_DIR", str(tmp_path))
    fresh = (datetime.now(timezone.utc) - timedelta(seconds=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    tasks = [task(30, INSPECT, "success", commit="cafe0001")]
    http = FakeHttp(tasks, {30: ansi_lines(envelope(fresh))})

    _, env = harvest_latest(http, 1, INSPECT)
    published = publish_evidence(env, targets=env["targets"], directory=tmp_path)
    assert published.name == "evidence.json"
    on_disk = json.loads(published.read_text(encoding="utf-8"))
    assert on_disk["collected_at"] == fresh
    assert set(on_disk["targets"]) == {"vm-01", "vm-02"}
