"""Operator-only Semaphore executor implementing the rollout interface.

Canonical-path note: this rollout-path executor is retained as an alternative; the
canonical operator path is ``patch_agent.semaphore_transport`` (ExecutionFacade +
Coordinator, see docs/execution-path.md). Do not extend this module.

Bridges ``patch_agent.rollout.run_rollout`` to the real templates: every stage
becomes one Semaphore task (per-host ``limit``) whose emitted v1 envelope is
extracted from the task log, ANSI-stripped, and returned to the coordinator,
which re-validates it against the stage schema.

Trust rules implemented here:

- Task arguments are derived exclusively from the stored approved plan (re-read
  through ``ApprovalStore.status``) and the published evidence. The model never
  supplies task arguments, and this module is not a model-facing tool.
- Before the first mutating stage (patch) and again before recovery, the
  approval state is re-read: it must be ``approved`` with the hash the reviewer
  approved. A refusal raises before anything runs; the coordinator records it
  as a stage failure and stops the rollout. Note for the owner: rollout
  currently models a mid-run gate refusal as ``recovery_failed`` (it attempts
  recovery, whose own gate refuses too); nothing is ever mutated in that path.
- ``deployment_unblocked`` is sent to the playbooks as a trusted, derived flag
  only after that re-check. Preflight never receives it.

Transport is injected: any object with ``login()``, ``get(path)`` and
``post(path, body)``. Tests inject a fake; live use builds
``SemaphoreHttp`` from operator environment variables
(``SEMAPHORE_URL``, ``SEMAPHORE_ADMIN_PASSWORD``). Implementation-time probe
for the owner: confirm the live task-create endpoint accepts the
``environment`` JSON string used here (Q1 in docs/executor-design.md).
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from patch_agent.approval import plan_hash
from patch_agent.rollout import run_rollout

ANSI = re.compile(r"\x1b\[[0-9;]*m")
STAGE_MARKERS = {"preflight": "fleet_preflight", "patch": "host_patch",
                 "verify": "host_verify", "recover": "host_recover"}
TERMINAL = {"success", "error", "failed", "stopped", "timeout", "cancelled"}


def _log_text(raw) -> str:
    """Normalize a task-output payload to plain log text (ANSI stripped)."""
    text = raw
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        parsed = None
    if isinstance(parsed, list):
        text = "".join(entry.get("output", "") for entry in parsed
                       if isinstance(entry, dict))
    elif isinstance(parsed, dict):
        inner = parsed.get("output")
        if isinstance(inner, list):
            text = "".join(entry.get("output", "") for entry in inner
                           if isinstance(entry, dict))
    return ANSI.sub("", text)


def _extract_envelope(text: str, marker: str) -> dict:
    """Extract the emitted v1 envelope that follows ``marker`` in the log."""
    start = text.rindex(marker)
    brace = text.index("{", start)
    envelope, _ = json.JSONDecoder().raw_decode(text[brace:])
    return envelope


class SemaphoreHttp:
    """stdlib-only HTTP client: one login, then cookie-carried JSON calls."""

    def __init__(self, base_url: str, admin: str, password: str, timeout: float = 30.0):
        self.base = base_url.rstrip("/")
        self.admin, self.password, self.timeout = admin, password, timeout
        self.cookie: str | None = None

    def _request(self, method: str, path: str, body=None):
        request = urllib.request.Request(
            f"{self.base}{path}",
            data=json.dumps(body).encode() if body is not None else None,
            method=method)
        request.add_header("Content-Type", "application/json")
        if self.cookie:
            request.add_header("Cookie", self.cookie)
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            set_cookie = response.headers.get("Set-Cookie")
            if set_cookie:
                self.cookie = set_cookie.split(";")[0]
            raw = response.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else None

    def login(self):
        self._request("POST", "/api/auth/login",
                      {"auth": self.admin, "password": self.password})

    def get(self, path: str):
        return self._request("GET", path)

    def post(self, path: str, body: dict):
        return self._request("POST", path, body)


class SemaphoreExecutor:
    """Runs one approved plan through the five fixed templates.

    ``templates`` is the operator-owned mapping (``semaphore/ids.json`` shape).
    ``evidence`` is the published, freshness-gated evidence file (used only to
    hand the patch stage the candidate versions it revalidates against).
    ``preflight_env``/``recover_env`` are operator-configured playbook inputs
    (backup roots, config paths, recovery artifacts) — never model content.
    """

    def __init__(self, http, project_id: int, templates: dict, store, run_id: str,
                 expected_hash: str, evidence: dict, *,
                 preflight_env: dict | None = None, recover_env: dict | None = None):
        self.http = http
        self.project_id = project_id
        self.templates = templates
        self.store = store
        self.run_id = run_id
        self.expected_hash = expected_hash
        self.evidence = evidence
        self.preflight_env = dict(preflight_env or {})
        self.recover_env = dict(recover_env or {})
        self.poll_interval = 5.0
        self.poll_deadline = 900.0
        self._patch_entries: dict[str, list] = {}
        self._preflight_results: dict[str, dict] = {}
        self.stage_jobs: list[dict] = []
        self._plan_state = None

    # ---- internal machinery -------------------------------------------------

    def _gate(self):
        """Re-read approval before a mutating stage; refuse anything else."""
        state = self.store.status(self.run_id)
        if state["decision"] != "approved":
            raise ValueError("approval gate refused: human approval required")
        if plan_hash(state["plan"]) != state["plan_hash"] or state["plan_hash"] != self.expected_hash:
            raise ValueError("approval gate refused: plan changed; renewed review required")

    def _task(self, stage: str, template_name: str, host: str, limit: str, env: dict) -> dict:
        template_id = self.templates[template_name]
        body = {"template_id": template_id, "limit": limit}
        if env:
            body["environment"] = json.dumps(env)
        task = self.http.post(f"/api/project/{self.project_id}/tasks", body)
        task_id = str(task["id"])
        deadline = time.monotonic() + self.poll_deadline
        state = None
        while True:
            state = self.http.get(f"/api/project/{self.project_id}/tasks/{task_id}")
            if state.get("status") in TERMINAL:
                break
            if time.monotonic() > deadline:
                raise TimeoutError(f"{stage} task {task_id} never reached a terminal state")
            time.sleep(self.poll_interval)
        output = self.http.get(f"/api/project/{self.project_id}/tasks/{task_id}/output")
        text = _log_text(output if isinstance(output, str) else json.dumps(output))
        envelope = _extract_envelope(text, STAGE_MARKERS[stage])
        if state.get("status") != "success" and envelope.get("error") is None:
            # A failed run must carry its reason; an empty success-shaped
            # envelope from a failed task would hide the failure.
            envelope.setdefault("error", {
                "code": f"{stage}_task_failed", "message": f"task ended in state {state.get('status')}"})
        self.stage_jobs.append({
            "host": host, "stage": stage, "template": template_name,
            "task_id": task_id,
            "status": {"success": "succeeded", "error": "failed"}.get(state.get("status"), "unknown"),
            "started_at": state.get("start"), "finished_at": state.get("end"),
            "log_ref": f"/api/project/{self.project_id}/tasks/{task_id}/output",
        })
        return envelope

    def _evidence_candidates(self, host: str, entries: list) -> dict:
        packages = self.evidence["hosts"][host]["packages"]
        out = {}
        for entry in entries:
            name = entry["name"]
            record = packages.get(name) or packages.get(f"{name}:amd64")
            if record is not None:
                out[name] = {"installed": record["installed"], "candidates": record["candidates"]}
        return out

    # ---- the rollout interface ---------------------------------------------

    def _plan(self) -> dict:
        """The stored approved plan (the rollout already hash-gated it)."""
        if self._plan_state is None:
            self._plan_state = self.store.status(self.run_id)
        return self._plan_state["plan"]

    def _architecture(self, host: str, name: str) -> str:
        """Derive the package architecture from the evidence package id."""
        packages = self.evidence["hosts"][host]["packages"]
        key = next((k for k in packages if k == name or k.startswith(name + ":")), None)
        return key.partition(":")[2] if key and ":" in key else "amd64"

    def _module_expectations(self, host: str, packages: list) -> list:
        """Plan entries in the shape the preflight/patch modules normalise."""
        return [
            {
                "name": entry["name"],
                "action": entry.get("action", "patch"),
                "architecture": self._architecture(host, entry["name"]),
                "expected_installed": entry["current_version"],
                "target_version": entry["proposed_version"],
            }
            for entry in packages
        ]

    def preflight(self, host: str) -> dict:
        env = dict(self.preflight_env)
        entries = [p for p in self._plan()["packages"]
                   if p["host"] == host and p["action"] == "patch"]
        env.setdefault("preflight_expectations", self._module_expectations(host, entries))
        self._patch_entries[host] = entries
        result = self._task("preflight", "preflight", host, host, env)
        self._preflight_results[host] = result
        return result

    def patch(self, host: str, packages: list, canary: bool) -> dict:
        self._gate()
        self._patch_entries[host] = packages
        env = {
            "patch_expectations": self._module_expectations(host, packages),
            "patch_candidates": self._evidence_candidates(host, packages),
            "patch_canary": "true" if canary else "false",
            "deployment_unblocked": "true",
        }
        return self._task("patch", "patch", host, host, env)

    def verify(self, host: str, packages: list) -> dict:
        env = {
            "verify_expectations": [
                {"name": p["name"], "architecture": self._architecture(host, p["name"]),
                 "expected_version": p["proposed_version"]} for p in packages],
            "deployment_unblocked": "true",
        }
        return self._task("verify", "verify", host, host, env)

    def recover(self, host: str) -> dict:
        self._gate()
        env = dict(self.recover_env)
        env.setdefault("deployment_unblocked", "true")
        entries = self._patch_entries.get(host, [])
        env.setdefault("recover_previous_packages", [
            {"name": p["name"], "previous_version": p["current_version"],
             "architecture": self._architecture(host, p["name"])} for p in entries])
        preflight = self._preflight_results.get(host, {})
        backup = preflight.get("hosts", {}).get(host, {}).get("backup", {})
        files = backup.get("files", []) if isinstance(backup, dict) else []
        if files and "recover_config_paths" not in env:
            paths = [f["path"] for f in files if isinstance(f, dict) and f.get("path")]
            if paths:
                env["recover_config_paths"] = paths
        return self._task("recover", "recover", host, host, env)


def build_report(state: dict, expected_hash: str, rollout: dict, executor=None) -> dict:
    """Shape the coordinator's rollout report into the team's report schema.

    Final-status vocabulary: completed→succeeded; stopped→partial when some
    hosts succeeded, aborted when the stop happened at a preflight block (no
    mutation), failed otherwise. ``jobs`` carries durable evidence for every
    executed stage (task id, timestamps, log ref) plus explicit ``skipped``
    entries for stages that never ran; ``recovery`` and ``observed_versions``
    are derived from the stage envelopes. The rollout's ``hosts/skipped/
    stopped_at`` detail is intentionally not a schema field — it survives in
    the job records.
    """
    hosts = rollout.get("hosts", [])
    succeeded = sum(1 for record in hosts if record.get("outcome") == "succeeded")
    final = rollout.get("final_status")
    if final == "completed":
        status = "succeeded"
    elif final == "stopped":
        stopped_outcome = next((h.get("outcome") for h in reversed(hosts)
                                if h.get("host") == rollout.get("stopped_at")), None)
        if succeeded > 0:
            status = "partial"
        elif stopped_outcome == "blocked":
            status = "aborted"
        else:
            status = "failed"
    else:
        status = "aborted"
    reason = rollout.get("reason") or ("rollout completed on every host"
                                       if final == "completed" else "rollout stopped")

    executed = {(job["host"], job["stage"]): job
                for job in (executor.stage_jobs if executor is not None else [])}
    jobs = []
    for host in state["plan"]["targets"]:
        results = next((h.get("results", {}) for h in hosts if h.get("host") == host), {})
        for stage in ("preflight", "patch", "verify", "recover"):
            job = executed.get((host, stage))
            if job is not None:
                jobs.append(job)
            else:
                jobs.append({"host": host, "stage": stage, "template": stage,
                             "task_id": None, "status": "skipped",
                             "started_at": None, "finished_at": None, "log_ref": None})

    recoveries, observed = [], {}
    for record in hosts:
        results = record.get("results", {})
        if "recover" in results:
            r = results["recover"]
            restoration = r.get("restoration", {})
            failed = (r.get("error") is not None
                      or r.get("repair", {}).get("result") == "failed"
                      or any(p.get("result") == "failed" for p in restoration.get("previous_packages", []))
                      or any(c.get("result") == "failed" for c in restoration.get("config_backups", [])))
            manual = bool(r.get("manual_intervention"))
            recoveries.append({
                "host": r["target"],
                "status": "manual_intervention" if manual else "failed" if failed else "succeeded",
                "detail": (r.get("error") or {}).get("message", "recovery executed"),
                "manual_intervention": manual,
            })
        for name, entry in results.get("verify", {}).get("packages", {}).items():
            observed[name] = entry.get("observed_version", "")

    enriched = {
        "run_id": rollout.get("run_id", state["plan"]["run_id"]),
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plan_hash": rollout.get("plan_hash", state["plan_hash"]),
        "expected_hash": expected_hash,
        "approval": state["decision"],
        "final_status": status,
        "reason": reason,
        "jobs": jobs,
        "recovery": recoveries,
        "observed_versions": observed,
    }
    return enriched


def main(argv=None) -> int:
    """Operator CLI: python -m patch_agent.semaphore_executor RUN_ID --expected-hash HASH"""
    import argparse
    import os
    from pathlib import Path

    from patch_agent.approval import data_directory, local_store
    from patch_agent.evidence import evidence_max_age, validate_evidence_readiness

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id")
    parser.add_argument("--expected-hash", required=True,
                        help="the plan hash the human reviewer approved")
    parser.add_argument("--base-url", default=os.environ.get("SEMAPHORE_URL", "http://localhost:3000"))
    parser.add_argument("--admin", default="admin")
    parser.add_argument("--password", default=os.environ.get("SEMAPHORE_ADMIN_PASSWORD", ""))
    parser.add_argument("--project-id", type=int, default=1)
    parser.add_argument("--ids", default=str(Path(__file__).resolve().parent.parent / "semaphore" / "ids.json"))
    args = parser.parse_args(argv)
    if not args.password:
        parser.error("set SEMAPHORE_ADMIN_PASSWORD in the operator environment")

    store = local_store()
    state = store.status(args.run_id)
    plan = state["plan"]

    evidence_path = data_directory() / "evidence.json"
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    validate_evidence_readiness(evidence, targets=plan["targets"], max_age=evidence_max_age())

    templates = json.loads(Path(args.ids).read_text(encoding="utf-8"))["templates"]
    http = SemaphoreHttp(args.base_url, args.admin, args.password)
    http.login()
    executor = SemaphoreExecutor(http, args.project_id, templates, store,
                                 args.run_id, args.expected_hash, evidence)
    try:
        rollout = run_rollout(state, executor, expected_hash=args.expected_hash)
    except Exception as exc:  # refused rollouts still produce a report
        parser.exit(1, f"Rollout refused: {exc}\n")
    report = build_report(state, args.expected_hash, rollout, executor)
    payload = json.dumps(report, ensure_ascii=True, indent=2) + "\n"
    print(payload)
    out = data_directory() / f"rollout-{args.run_id}.json"
    out.write_text(payload, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
