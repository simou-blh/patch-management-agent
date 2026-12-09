"""Offline tests for the operator-only Semaphore transport and coordinator runner.

No network, no VMs: the HTTP layer is a fake opener and the facade is a fake.
Live task creation, log extraction and the playbook variable contract remain a
lab gate.
"""

import json
import urllib.error

import pytest

from patch_agent.semaphore_transport import (
    FacadeRunner, SemaphoreError, SemaphoreHttp, SemaphoreTransport,
    extract_envelope, log_text)


class FakeResponse:
    def __init__(self, payload, headers=None):
        self.body = (payload if isinstance(payload, str) else json.dumps(payload)).encode()
        self.headers = headers or {}

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        return self.responses.pop(0)


def http_with(responses, **kwargs):
    opener = FakeOpener(responses)
    return SemaphoreHttp("http://semaphore.test", opener=opener, **kwargs), opener


def transport_with(responses, **kwargs):
    http, opener = http_with(responses, **kwargs)
    return SemaphoreTransport(http, 1), opener


# ---- SemaphoreTransport --------------------------------------------------------


def test_start_posts_the_fixed_template_and_host_scope():
    transport, opener = transport_with([FakeResponse({"id": 7})], token="token-1")
    result = transport.start(3, "vm-01", {"patch_canary": "true"})
    assert result == {"task_id": "7", "log_ref": "/project/1/history?t=7"}
    request = opener.requests[0]
    assert request.get_method() == "POST"
    assert request.full_url == "http://semaphore.test/api/project/1/tasks"
    assert request.get_header("Authorization") == "Bearer token-1"
    assert json.loads(request.data) == {
        "template_id": 3, "limit": "vm-01",
        "environment": json.dumps({"patch_canary": "true"}, sort_keys=True)}


def test_start_without_extra_vars_omits_environment():
    transport, opener = transport_with([FakeResponse({"id": 9})], token="t")
    transport.start(1, "vm-02", {})
    assert json.loads(opener.requests[0].data) == {"template_id": 1, "limit": "vm-02"}


@pytest.mark.parametrize("args", [
    (0, "vm-01", {}),
    ("3", "vm-01", {}),
    (3, "", {}),
    (3, "vm-01", ["not", "a", "dict"]),
])
def test_start_rejects_inputs_outside_the_fixed_contract(args):
    transport, opener = transport_with([], token="t")
    with pytest.raises(ValueError):
        transport.start(*args)
    assert opener.requests == []


def test_start_requires_a_numeric_task_id_from_semaphore():
    transport, _ = transport_with([FakeResponse({"id": "seven"})], token="t")
    with pytest.raises(SemaphoreError, match="no id"):
        transport.start(1, "vm-01", {})


@pytest.mark.parametrize("raw,expected", [
    ("waiting", "pending"), ("queued", "pending"), ("running", "running"),
    ("starting", "running"), ("success", "succeeded"), ("error", "failed"),
    ("stopped", "failed"), ("something-new", "something-new"),
])
def test_status_maps_semaphore_states_to_the_transport_vocabulary(raw, expected):
    transport, _ = transport_with([FakeResponse({"status": raw})], token="t")
    assert transport.status("7") == expected


def test_status_rejects_a_non_numeric_task_id():
    transport, opener = transport_with([], token="t")
    with pytest.raises(ValueError, match="numeric"):
        transport.status("task-7")
    assert opener.requests == []


def test_task_output_joins_lines_and_strips_ansi():
    transport, _ = transport_with([FakeResponse([
        {"output": "\x1b[0;32m\"host_patch\": {\n"},
        {"output": "\x1b[0m  \"target\": \"vm-01\"}\n"}])], token="t")
    text = transport.task_output("7")
    assert "\x1b" not in text
    assert text == '"host_patch": {\n  "target": "vm-01"}\n'


def test_extract_envelope_uses_the_last_marker_in_the_log():
    text = ('noise "host_patch": {"stale": true}\n'
            'more output\n"host_patch": {\n  "target": "vm-01", "error": null\n}\n')
    assert extract_envelope(text, "host_patch") == {"target": "vm-01", "error": None}


def test_log_text_accepts_dict_payloads_and_plain_strings():
    assert log_text({"output": [{"output": "a\x1b[0m"}, {"output": "b"}]}) == "ab"
    assert log_text("plain") == "plain"


def test_login_stores_the_session_cookie_for_later_calls():
    http, opener = http_with([
        FakeResponse({"ok": True}, headers={"Set-Cookie": "session=abc; Path=/"}),
        FakeResponse({"id": 1})], password="secret")
    http.login()
    assert json.loads(opener.requests[0].data) == {"auth": "admin", "password": "secret"}
    http.post("/api/project/1/tasks", {"template_id": 1})
    assert opener.requests[1].get_header("Cookie") == "session=abc"


def test_login_without_a_password_is_refused():
    http, opener = http_with([])
    with pytest.raises(ValueError, match="password"):
        http.login()
    assert opener.requests == []


def test_http_error_is_wrapped_without_credentials():
    class Raising:
        def __call__(self, request, timeout=None):
            raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", None, None)

    http = SemaphoreHttp("http://semaphore.test", token="secret-token", opener=Raising())
    with pytest.raises(SemaphoreError) as excinfo:
        http.get("/api/project/1/tasks/1")
    assert "HTTP 401" in str(excinfo.value)
    assert "secret-token" not in str(excinfo.value)


# ---- FacadeRunner --------------------------------------------------------------


class FakeFacade:
    """Minimal execution facade: records stages, returns scripted job states."""

    def __init__(self, states=("succeeded",), refusal=None):
        self.states = list(states)
        self.refusal = refusal
        self.started = []
        self._jobs = []
        self.runs = self

    def start_stage(self, run_id, host, stage, extra_vars):
        if self.refusal is not None:
            raise self.refusal
        task_id = str(len(self.started) + 1)
        self.started.append((host, stage, extra_vars))
        self._jobs.append({"task_id": task_id, "status": "running"})
        return {"task_id": task_id, "log_ref": f"/job/{task_id}"}

    def refresh(self, run_id):
        status = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        self._jobs[-1]["status"] = status
        return {}

    def jobs(self, run_id):
        return [dict(job) for job in self._jobs]


class FakeEnvelopes:
    def __init__(self, envelopes):
        self.envelopes = envelopes
        self.requested = []

    def extract_envelope(self, task_id, marker):
        self.requested.append((task_id, marker))
        return dict(self.envelopes[marker])


PREFLIGHT = {"schema_version": 1, "hosts": {"vm-01": {
    "status": "ready", "blocking": [],
    "backup": {"status": "ok", "files": [{"path": "/var/backups/curl.conf"}]}}}}


def runner(plan, evidence, facade=None, envelopes=None, **kwargs):
    facade = facade or FakeFacade()
    envelopes = envelopes or FakeEnvelopes({
        "fleet_preflight": PREFLIGHT,
        "host_patch": {"target": "vm-01", "error": None},
        "host_verify": {"target": "vm-01", "error": None},
        "host_recover": {"manual_intervention": False, "error": None}})
    subject = FacadeRunner(facade, envelopes, plan, evidence,
                           sleep=lambda seconds: None, **kwargs)
    return subject, facade, envelopes


def test_preflight_status_comes_from_the_host_record(plan, evidence):
    subject, facade, _ = runner(plan, evidence)
    result = subject.preflight("vm-01")
    assert result["status"] == "ready"
    assert facade.started == [("vm-01", "preflight", {})]


def test_patch_derives_scope_candidates_and_canary_from_the_plan(plan, evidence):
    subject, facade, envelopes = runner(plan, evidence)
    result = subject.patch("vm-02")
    assert result["status"] == "succeeded"
    host, stage, extra = facade.started[0]
    assert (host, stage) == ("vm-02", "patch")
    assert extra["patch_expectations"] == [{
        "name": "curl:amd64", "action": "patch", "architecture": "amd64",
        "expected_installed": "7.88.1-10", "target_version": "7.88.1-10+deb12u1"}]
    assert extra["patch_candidates"]["curl"]["7.88.1-10+deb12u1"]["architecture"] == "amd64"
    assert extra["patch_canary"] == "false"
    assert extra["deployment_unblocked"] == "true"
    assert envelopes.requested == [("1", "host_patch")]


def test_patch_marks_the_plan_canary(plan, evidence):
    subject, facade, _ = runner(plan, evidence)
    subject.patch(plan["canary"])
    assert facade.started[0][2]["patch_canary"] == "true"


def test_verify_sends_the_approved_versions(plan, evidence):
    subject, facade, _ = runner(plan, evidence)
    subject.verify("vm-03")
    _, stage, extra = facade.started[0]
    assert stage == "verify"
    assert extra["verify_expectations"] == [{
        "name": "curl:amd64", "architecture": "amd64",
        "expected_version": "7.88.1-10+deb12u1"}]


def test_recover_uses_the_approved_previous_versions_and_preflight_backups(plan, evidence):
    subject, facade, envelopes = runner(plan, evidence)
    subject.preflight("vm-01")
    subject.recover("vm-01")
    _, stage, extra = facade.started[-1]
    assert stage == "recover"
    assert extra["recover_previous_packages"] == [
        {"name": "curl:amd64", "previous_version": "7.88.1-10",
         "architecture": "amd64"}]
    assert extra["recover_config_paths"] == ["/var/backups/curl.conf"]
    assert extra["deployment_unblocked"] == "true"


def test_gate_refusal_becomes_a_failed_result_without_any_task(plan, evidence):
    subject, facade, envelopes = runner(
        plan, evidence, facade=FakeFacade(refusal=ValueError("approval gate refused")))
    result = subject.patch("vm-01")
    assert result["status"] == "failed"
    assert result["error"]["code"] == "patch_refused"
    assert envelopes.requested == []


def test_a_failed_task_without_an_error_envelope_gets_one(plan, evidence):
    subject, _, _ = runner(plan, evidence, facade=FakeFacade(states=("failed",)))
    result = subject.patch("vm-01")
    assert result["status"] == "failed"
    assert result["error"]["code"] == "patch_task_failed"


def test_manual_intervention_is_reported_by_recover(plan, evidence):
    envelopes = FakeEnvelopes({
        "host_recover": {"manual_intervention": True, "error": None}})
    subject, _, _ = runner(plan, evidence, envelopes=envelopes)
    result = subject.recover("vm-01")
    assert result["status"] == "manual_intervention"


def test_timeout_returns_a_failed_result(plan, evidence):
    ticks = iter([0.0, 0.0, 100.0])
    subject, facade, _ = runner(plan, evidence,
                                facade=FakeFacade(states=("running",)),
                                deadline=10.0, clock=lambda: next(ticks))
    result = subject.patch("vm-02")
    assert result["status"] == "failed"
    assert result["error"]["code"] == "patch_timeout"
    assert result["task_id"] == "1"


def test_coordinator_runs_the_whole_fleet_through_the_runner(plan, evidence):
    from patch_agent.approval import plan_hash
    from patch_agent.coordinator import Coordinator

    preflight = {"schema_version": 1, "hosts": {
        host: {"status": "ready", "blocking": [], "backup": {"status": "ok", "files": []}}
        for host in plan["targets"]}}
    envelopes = FakeEnvelopes({
        "fleet_preflight": preflight,
        "host_patch": {"target": "vm-01", "error": None},
        "host_verify": {"target": "vm-01", "error": None},
        "host_recover": {"manual_intervention": False, "error": None}})
    subject, facade, _ = runner(plan, evidence, envelopes=envelopes)

    report = Coordinator(subject).run(plan, plan_hash=plan_hash(plan), allow_fleet=True)

    assert report["final_status"] == "succeeded"
    assert len(report["jobs"]) == 9
    assert {job["host"] for job in report["jobs"]} == set(plan["targets"])
    assert all(job["status"] == "succeeded" for job in report["jobs"])
    assert [stage for host, stage, _ in facade.started[:3]] == \
        ["preflight", "patch", "verify"]


# ---- ExecutionFacade + SemaphoreTransport --------------------------------------


def approved_facade(tmp_path, plan, evidence, transport):
    from patch_agent.approval import ApprovalStore
    from patch_agent.executor import ExecutionFacade, RunStore, TemplateMap

    (tmp_path / "evidence.json").write_text(json.dumps(evidence), encoding="utf-8")
    store = ApprovalStore(tmp_path)
    state = store.submit(plan, evidence)
    store.decide(plan["run_id"], state["plan_hash"], "approved")
    facade = ExecutionFacade(
        store, RunStore(tmp_path), transport,
        TemplateMap({"inspect": 1, "preflight": 3, "patch": 4, "verify": 2, "recover": 5}))
    facade.begin(plan["run_id"], state["plan_hash"])
    return facade


def test_execution_facade_starts_and_tracks_a_semaphore_task(tmp_path, plan, evidence):
    http, opener = http_with([FakeResponse({"id": 5}),
                              FakeResponse({"status": "success"})], token="t")
    facade = approved_facade(tmp_path, plan, evidence, SemaphoreTransport(http, 1))

    started = facade.start_stage(plan["run_id"], "vm-01", "preflight")
    assert started == {"job_id": 1, "task_id": "5",
                       "log_ref": "/project/1/history?t=5"}
    facade.refresh(plan["run_id"])

    jobs = facade.runs.jobs(plan["run_id"])
    assert [(job["stage"], job["status"]) for job in jobs] == [("preflight", "succeeded")]
    assert facade.runs.host_states(plan["run_id"])[0]["status"] == "succeeded"
    # only the fixed preflight template and host limit crossed the wire
    assert json.loads(opener.requests[0].data) == {"template_id": 3, "limit": "vm-01"}


def test_execution_facade_blocks_mutation_before_any_semaphore_call(tmp_path, plan, evidence):
    http, opener = http_with([], token="t")
    facade = approved_facade(tmp_path, plan, evidence, SemaphoreTransport(http, 1))
    with pytest.raises(ValueError, match="mutation is blocked"):
        facade.start_stage(plan["run_id"], "vm-01", "patch")
    assert opener.requests == []


# ---- Operator CLI ---------------------------------------------------------------


def test_operator_cli_runs_an_approved_plan(tmp_path, plan, evidence, monkeypatch, capsys):
    from patch_agent import semaphore_transport as module
    from patch_agent.approval import local_store

    monkeypatch.setenv("PATCH_AGENT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SEMAPHORE_API_TOKEN", "token-123")
    monkeypatch.delenv("SEMAPHORE_ADMIN_PASSWORD", raising=False)

    store = local_store()
    state = store.submit(plan, evidence)
    store.decide(plan["run_id"], state["plan_hash"], "approved")
    (tmp_path / "evidence.json").write_text(json.dumps(evidence), encoding="utf-8")
    ids = tmp_path / "ids.json"
    ids.write_text(json.dumps({
        "project_id": 1,
        "templates": {"inspect": 1, "preflight": 3, "patch": 4, "verify": 2, "recover": 5}}),
        encoding="utf-8")

    preflight = {"schema_version": 1, "hosts": {
        host: {"status": "ready", "blocking": [],
               "backup": {"status": "ok", "files": []}}
        for host in plan["targets"]}}
    combined = "\n".join([
        '"fleet_preflight": ' + json.dumps(preflight),
        '"host_patch": {"target": "vm-01", "error": null}',
        '"host_verify": {"target": "vm-01", "error": null}'])

    class StubHttp:
        next_id = 0

        def __init__(self, *args, **kwargs):
            pass

        def login(self):
            raise AssertionError("token authentication must not log in")

        def post(self, path, body):
            StubHttp.next_id += 1
            return {"id": StubHttp.next_id}

        def get(self, path):
            if path.endswith("/output"):
                return combined
            return {"status": "success"}

    monkeypatch.setattr(module, "SemaphoreHttp", StubHttp)
    code = module.main([plan["run_id"], "--expected-hash", state["plan_hash"],
                        "--ids", str(ids), "--allow-mutation", "--allow-fleet"])

    assert code == 0
    report = json.loads((tmp_path / f"rollout-{plan['run_id']}.json").read_text())
    assert report["final_status"] == "succeeded"
    assert len(report["jobs"]) == 9
    assert "token-123" not in capsys.readouterr().out


def test_operator_cli_refuses_a_plan_without_approval(tmp_path, plan, evidence,
                                                      monkeypatch):
    from patch_agent import semaphore_transport as module
    from patch_agent.approval import local_store

    monkeypatch.setenv("PATCH_AGENT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SEMAPHORE_API_TOKEN", "token-123")
    store = local_store()
    state = store.submit(plan, evidence)  # still pending
    with pytest.raises(SystemExit, match="refused"):
        module.main([plan["run_id"], "--expected-hash", state["plan_hash"]])
