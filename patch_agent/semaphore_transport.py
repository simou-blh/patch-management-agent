"""Operator-only Semaphore transport and coordinator runner.

The execution facade never accepts template IDs, playbooks or commands from the
model. This module turns the facade's fixed ``(template, host, extra_vars)``
stage requests into Semaphore tasks, reports their status, and extracts the v1
envelope each playbook prints after its stage marker.

``FacadeRunner`` binds the transport to the canary/fleet coordinator: one facade
stage per coordinator call, with arguments derived from the stored plan,
published evidence and operator-owned environment only. It is not a model-facing
tool and it never logs credentials.

API shape (Semaphore v2): ``POST /api/project/{id}/tasks``,
``GET /api/project/{id}/tasks/{task}`` and
``GET /api/project/{id}/tasks/{task}/output``; authentication is an API token
(``Authorization: Bearer``) or an admin login that stores the session cookie.

Limits of this verification: the HTTP calls are exercised with a fake opener in
``tests/test_semaphore_transport.py``. No live Semaphore run is claimed here;
live task creation, log-envelope extraction and the playbook variable contract
remain a lab gate.
"""

import json
import re
import time
import urllib.error
import urllib.request

ANSI = re.compile(r"\x1b\[[0-9;]*m")

# Markers printed by the fixed playbooks before their v1 envelope.
STAGE_MARKERS = {
    "preflight": "fleet_preflight",
    "patch": "host_patch",
    "verify": "host_verify",
    "recover": "host_recover",
}

# Semaphore task states -> the facade's transport vocabulary.
STATUS = {
    "success": "succeeded", "succeeded": "succeeded", "ok": "succeeded",
    "error": "failed", "failed": "failed", "stopped": "failed",
    "canceled": "failed", "cancelled": "failed",
    "running": "running", "starting": "running",
    "waiting": "pending", "queued": "pending", "pending": "pending",
}
TERMINAL = ("succeeded", "failed", "unknown")


class SemaphoreError(RuntimeError):
    """The Semaphore request failed. Messages carry no credential material."""


def log_text(raw):
    """Normalize a task-output payload to plain log text (ANSI stripped)."""
    parsed = raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (TypeError, ValueError):
            parsed = None
    text = raw
    if isinstance(parsed, list):
        text = "".join(entry.get("output", "") for entry in parsed
                       if isinstance(entry, dict))
    elif isinstance(parsed, dict) and isinstance(parsed.get("output"), list):
        text = "".join(entry.get("output", "") for entry in parsed["output"]
                       if isinstance(entry, dict))
    return ANSI.sub("", str(text))


def extract_envelope(text, marker):
    """Extract the JSON object printed after ``marker`` in a task log."""
    start = text.rindex(marker)
    brace = text.index("{", start)
    envelope, _ = json.JSONDecoder().raw_decode(text[brace:])
    if not isinstance(envelope, dict):
        raise SemaphoreError(f"output after {marker} is not an object")
    return envelope


class SemaphoreHttp:
    """stdlib-only HTTP client; one login or an API token, JSON in and out."""

    def __init__(self, base_url, *, token=None, admin="admin", password=None,
                 timeout=30.0, opener=urllib.request.urlopen):
        self.base = base_url.rstrip("/")
        self.token, self.admin, self.password = token, admin, password
        self.timeout, self.opener = timeout, opener
        self.cookie = None

    def _request(self, method, path, body=None):
        request = urllib.request.Request(
            f"{self.base}{path}",
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            method=method)
        request.add_header("Content-Type", "application/json")
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")
        if self.cookie:
            request.add_header("Cookie", self.cookie)
        try:
            with self.opener(request, timeout=self.timeout) as response:
                set_cookie = response.headers.get("Set-Cookie")
                if set_cookie:
                    self.cookie = set_cookie.split(";")[0]
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raise SemaphoreError(f"{method} {path}: HTTP {exc.code}") from None
        except urllib.error.URLError as exc:
            raise SemaphoreError(f"{method} {path}: {exc.reason}") from None
        return json.loads(raw) if raw.strip() else None

    def login(self):
        if not self.password:
            raise ValueError("Semaphore login requires a password or an API token")
        self._request("POST", "/api/auth/login",
                      {"auth": self.admin, "password": self.password})

    def get(self, path):
        return self._request("GET", path)

    def post(self, path, body):
        return self._request("POST", path, body)


class SemaphoreTransport:
    """The facade's injected transport, backed by one Semaphore project."""

    def __init__(self, http, project_id):
        if not isinstance(project_id, int) or project_id <= 0:
            raise ValueError("project id must be a positive integer")
        self.http = http
        self.project_id = project_id

    def start(self, template, host, extra_vars):
        """Start one task for one host; return its task id and log reference."""
        if not isinstance(template, int) or template <= 0:
            raise ValueError("template id must be a positive integer")
        if not isinstance(host, str) or not host:
            raise ValueError("host is required")
        if extra_vars is not None and not isinstance(extra_vars, dict):
            raise ValueError("extra_vars must be an object")
        body = {"template_id": template, "limit": host}
        if extra_vars:
            body["environment"] = json.dumps(extra_vars, sort_keys=True)
        task = self.http.post(f"/api/project/{self.project_id}/tasks", body)
        task_id = task.get("id") if isinstance(task, dict) else None
        if not isinstance(task_id, int):
            raise SemaphoreError("task creation returned no id")
        return {"task_id": str(task_id),
                "log_ref": f"/project/{self.project_id}/history?t={task_id}"}

    def status(self, task_id):
        """Return the task state in the facade's vocabulary."""
        numeric = self._task_id(task_id)
        state = self.http.get(f"/api/project/{self.project_id}/tasks/{numeric}")
        raw = str(state.get("status", "")).lower() if isinstance(state, dict) else ""
        return STATUS.get(raw, raw or "unknown")

    def task_output(self, task_id):
        """Return the task log as text with ANSI escapes stripped."""
        numeric = self._task_id(task_id)
        payload = self.http.get(f"/api/project/{self.project_id}/tasks/{numeric}/output")
        return log_text(payload if isinstance(payload, str) else json.dumps(payload))

    def extract_envelope(self, task_id, marker):
        """Return the v1 envelope printed after ``marker`` in the task log."""
        return extract_envelope(self.task_output(task_id), marker)

    def _task_id(self, task_id):
        try:
            return int(task_id)
        except (TypeError, ValueError):
            raise ValueError("task id must be numeric") from None


class FacadeRunner:
    """Coordinator runner: one execution-facade stage per coordinator call.

    Every call re-checks approval through the facade before it starts a task, so
    a revoked or changed approval never reaches Semaphore. Exceptions become
    failed stage results so the coordinator records a report instead of
    crashing; they never start a task by themselves.
    """

    def __init__(self, facade, transport, plan, evidence, *, run_id=None,
                 preflight_env=None, recover_env=None, poll_interval=5.0,
                 deadline=900.0, sleep=time.sleep, clock=time.monotonic):
        self.facade = facade
        self.transport = transport
        self.plan = plan
        self.evidence = evidence
        self.run_id = run_id or plan["run_id"]
        self.preflight_env = dict(preflight_env or {})
        self.recover_env = dict(recover_env or {})
        self.poll_interval = poll_interval
        self.deadline = deadline
        self.sleep = sleep
        self.clock = clock
        self.entries = {host: [entry for entry in plan["packages"]
                               if entry["host"] == host and entry["action"] == "patch"]
                        for host in plan["targets"]}
        self._preflight = {}

    def preflight(self, host):
        return self._run(host, "preflight", dict(self.preflight_env))

    def patch(self, host):
        extra = {
            "patch_expectations": [
                {"name": entry["name"], "action": "patch",
                 "architecture": self._architecture(host, entry["name"]),
                 "expected_installed": entry["current_version"],
                 "target_version": entry["proposed_version"]}
                for entry in self.entries[host]],
            "patch_candidates": self._candidates(host),
            "patch_canary": "true" if host == self.plan["canary"] else "false",
            "deployment_unblocked": "true",
        }
        return self._run(host, "patch", extra)

    def verify(self, host):
        extra = {
            "verify_expectations": [
                {"name": entry["name"],
                 "architecture": self._architecture(host, entry["name"]),
                 "expected_version": entry["proposed_version"]}
                for entry in self.entries[host]],
            "deployment_unblocked": "true",
        }
        return self._run(host, "verify", extra)

    def recover(self, host):
        env = dict(self.recover_env)
        env.setdefault("deployment_unblocked", "true")
        env.setdefault("recover_previous_packages", [
            {"name": entry["name"],
             "previous_version": entry["current_version"],
             "architecture": self._architecture(host, entry["name"])}
            for entry in self.entries[host]])
        backup = self._preflight.get(host, {}).get("hosts", {}).get(host, {}).get("backup", {})
        files = backup.get("files", []) if isinstance(backup, dict) else []
        paths = [item["path"] for item in files
                 if isinstance(item, dict) and item.get("path")]
        if paths:
            env.setdefault("recover_config_paths", paths)
        return self._run(host, "recover", env)

    # ---- internals -----------------------------------------------------------

    def _candidates(self, host):
        """Candidate versions in the shape the patch module expects.

        ``{package: {version: {architecture}}}``; the evidence stores a list.
        """
        packages = self.evidence["hosts"][host]["packages"]
        out = {}
        for entry in self.entries[host]:
            name = entry["name"]
            record = packages.get(name) or packages.get(f"{name}:amd64")
            if record is not None:
                out[name.partition(":")[0]] = {
                    candidate["version"]: {
                        "architecture": self._architecture(host, name)}
                    for candidate in record["candidates"]
                }
        return out

    def _architecture(self, host, name):
        """Architecture-qualified plan/evidence names carry the architecture."""
        if ":" in name:
            return name.partition(":")[2]
        packages = self.evidence["hosts"][host]["packages"]
        key = next((item for item in packages if item.startswith(name + ":")), None)
        return key.partition(":")[2] if key else "amd64"

    def _run(self, host, stage, extra_vars):
        try:
            started = self.facade.start_stage(self.run_id, host, stage, extra_vars)
        except Exception as exc:  # refusal before any task exists
            return {"status": "failed", "host": host, "stage": stage,
                    "error": {"code": f"{stage}_refused", "message": str(exc)}}
        task_id = started["task_id"]
        deadline = self.clock() + self.deadline
        job = None
        while True:
            self.facade.refresh(self.run_id)
            job = next((item for item in self.facade.runs.jobs(self.run_id)
                        if item["task_id"] == task_id), None)
            if job is not None and job["status"] in TERMINAL:
                break
            if self.clock() > deadline:
                return {"status": "failed", "host": host, "stage": stage,
                        "task_id": task_id, "log_ref": started.get("log_ref"),
                        "error": {"code": f"{stage}_timeout",
                                  "message": f"task {task_id} never reached a terminal state"}}
            self.sleep(self.poll_interval)

        try:
            envelope = self.transport.extract_envelope(task_id, STAGE_MARKERS[stage])
        except Exception as exc:
            return {"status": "failed", "host": host, "stage": stage,
                    "task_id": task_id, "log_ref": started.get("log_ref"),
                    "error": {"code": f"{stage}_output_unreadable", "message": str(exc)}}

        failed = job["status"] != "succeeded"
        if failed and envelope.get("error") is None:
            envelope["error"] = {"code": f"{stage}_task_failed",
                                 "message": f"task ended in state {job['status']}"}
        envelope["status"] = "failed" if failed else "succeeded"
        envelope["task_id"] = task_id
        envelope["log_ref"] = started.get("log_ref")
        if stage == "preflight":
            record = envelope.get("hosts", {}).get(host, {})
            envelope["status"] = "failed" if failed else record.get("status", "failed")
            self._preflight[host] = envelope
        elif stage == "recover" and envelope.get("manual_intervention"):
            envelope["status"] = "manual_intervention"
        return envelope


def main(argv=None):
    """Operator CLI: run one approved plan through the fixed Semaphore templates.

        python -m patch_agent.semaphore_transport RUN_ID --expected-hash HASH \\
            [--allow-mutation] [--allow-fleet]

    The plan must already be approved by ``python -m patch_agent.operator`` at
    exactly ``--expected-hash``. Mutation and fleet rollout stay off unless the
    operator passes the matching flags. Credentials come from
    ``SEMAPHORE_API_TOKEN`` or ``SEMAPHORE_ADMIN_PASSWORD``; nothing secret is
    printed. The report is written under ``PATCH_AGENT_DATA_DIR``.
    """
    import argparse
    import os
    from pathlib import Path

    from patch_agent.approval import data_directory, local_store, plan_hash
    from patch_agent.coordinator import Coordinator
    from patch_agent.evidence import evidence_max_age, validate_evidence_readiness
    from patch_agent.executor import ExecutionFacade, RunStore, TemplateMap

    parser = argparse.ArgumentParser(
        prog="python -m patch_agent.semaphore_transport",
        description="Run an approved plan through the fixed Semaphore templates.")
    parser.add_argument("run_id")
    parser.add_argument("--expected-hash", required=True,
                        help="the plan hash the human reviewer approved")
    parser.add_argument("--base-url",
                        default=os.environ.get("SEMAPHORE_URL", "http://localhost:3000"))
    parser.add_argument("--project-id", type=int, default=None,
                        help="defaults to project_id in --ids")
    parser.add_argument("--ids", default="semaphore/ids.json",
                        help="operator-owned template map (runtime IDs only)")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--poll-interval", type=float, default=5.0)
    parser.add_argument("--deadline", type=float, default=900.0)
    parser.add_argument("--allow-mutation", action="store_true",
                        help="required for the patch and recover stages")
    parser.add_argument("--allow-fleet", action="store_true",
                        help="required to roll past the canary")
    args = parser.parse_args(argv)

    store = local_store()
    try:
        state = store.status(args.run_id)
    except ValueError as exc:
        raise SystemExit(f"refused: {exc}") from None
    plan = state["plan"]
    if (state["decision"] != "approved" or plan_hash(plan) != state["plan_hash"]
            or state["plan_hash"] != args.expected_hash):
        raise SystemExit("refused: the plan must be approved at exactly the expected hash")

    ids_path = Path(args.ids)
    if not ids_path.is_file():
        raise SystemExit(f"refused: template map not found: {ids_path}")
    ids = json.loads(ids_path.read_text(encoding="utf-8"))
    project_id = args.project_id if args.project_id is not None else ids["project_id"]
    templates = TemplateMap(ids["templates"])

    evidence_path = data_directory() / "evidence.json"
    if not evidence_path.is_file():
        raise SystemExit("refused: operator evidence.json is required")
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    validate_evidence_readiness(evidence, targets=list(plan["targets"]),
                                max_age=evidence_max_age())

    token = os.environ.get("SEMAPHORE_API_TOKEN")
    password = None if token else os.environ.get("SEMAPHORE_ADMIN_PASSWORD")
    if not token and not password:
        raise SystemExit("refused: set SEMAPHORE_API_TOKEN or SEMAPHORE_ADMIN_PASSWORD")
    http = SemaphoreHttp(args.base_url, token=token, password=password,
                         timeout=args.timeout)
    if not token:
        http.login()
    transport = SemaphoreTransport(http, project_id)

    facade = ExecutionFacade(store, RunStore(data_directory()), transport,
                             templates, allow_mutation=args.allow_mutation)
    try:
        facade.begin(args.run_id, state["plan_hash"])
    except ValueError as exc:
        raise SystemExit(f"refused: {exc}") from None

    runner = FacadeRunner(facade, transport, plan, evidence,
                          poll_interval=args.poll_interval, deadline=args.deadline)
    report = Coordinator(runner).run(
        plan, plan_hash=state["plan_hash"], approval=state["decision"],
        allow_fleet=args.allow_fleet)
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    output = data_directory() / f"rollout-{args.run_id}.json"
    output.write_text(payload, encoding="utf-8")
    print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
