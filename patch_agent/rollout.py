"""Canary-first, sequential fleet rollout driven by an injected executor.

This module decides the order and the stop rules. It runs nothing itself: every stage goes
through an executor object, so it is testable without the lab and is not connected to
Semaphore, MCP or ``request_deployment``. Deployment stays blocked elsewhere; passing the
tests here proves the control flow only, not any live behaviour.

Flow for each host that has patch actions: preflight -> patch -> verify. A host that fails
patch or verify gets exactly one recovery run. The first host that is blocked or fails stops
the rollout and every later host is skipped. The canary always goes first, then the other
hosts in sorted order. Hosts whose plan entries are all deferred are recorded as
``nothing_to_patch`` and never touched.

The executor interface (each method returns the stage's result dict):

    preflight(host) -> preflight result v1 (fleet shape, with ``hosts[host]``)
    patch(host, packages, canary) -> patch result v1; ``packages`` are the host's plan entries
                                      with action "patch"
    verify(host, packages) -> verify result v1
    recover(host) -> recover result v1

Every result is validated against its schema. A malformed result or an executor exception
counts as a failure of that stage. Recovery runs after a patch or verify failure, never
after a preflight block (nothing was changed). Schema validity never proves recovery worked,
so a recovered host is reported as ``recovery_unverified``.
"""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from patch_agent.approval import plan_hash

ROOT = Path(__file__).resolve().parent.parent


def _validator(name):
    return Draft202012Validator(json.loads((ROOT / "schemas" / f"{name}.schema.json").read_text()))


VALIDATORS = {name: _validator(name) for name in ("plan", "preflight", "patch", "verify", "recover")}


class RolloutRefused(ValueError):
    """The rollout was not started: the plan is not approved, changed, or unusable."""


class StageFailure(Exception):
    """Internal: a stage failed. ``result`` is its validated result, if there was one."""

    def __init__(self, reason, result=None):
        super().__init__(reason)
        self.reason, self.result = reason, result


def _call(stage, fn, *args):
    try:
        result = fn(*args)
    except Exception as exc:  # any executor failure is a stage failure, never a crash
        raise StageFailure(f"{stage} raised {type(exc).__name__}: {exc}") from exc
    errors = sorted(VALIDATORS[stage].iter_errors(result), key=lambda e: list(e.path))
    if errors:
        raise StageFailure(f"{stage} result is invalid: {errors[0].message}")
    return result


def _preflight(executor, host):
    result = _call("preflight", executor.preflight, host)
    record = result["hosts"].get(host)
    if record is None or host not in result["targets"]:
        raise StageFailure("preflight result does not cover the host", result)
    if record["status"] != "ready":
        blocking = "; ".join(record["blocking"])
        raise StageFailure(f"host is {record['status']}: {blocking}", result)
    return result


def _patch(executor, host, packages, canary):
    result = _call("patch", executor.patch, host, packages, canary)
    if result["target"] != host:
        raise StageFailure(f"patch result is for {result['target']}, not {host}", result)
    if result["error"] is not None:
        raise StageFailure(f"patch host error: {result['error']['message']}", result)
    for package in packages:
        entry = result["packages"].get(package["name"])
        if entry is None:
            raise StageFailure(f"patch result has no entry for {package['name']}", result)
        if entry["status"] != "applied" or entry["installed_after"] != package["proposed_version"]:
            raise StageFailure(f"{package['name']} was not applied at {package['proposed_version']}", result)
    return result


def _verify(executor, host, packages):
    result = _call("verify", executor.verify, host, packages)
    if result["target"] != host:
        raise StageFailure(f"verify result is for {result['target']}, not {host}", result)
    if result["error"] is not None:
        raise StageFailure(f"verify host error: {result['error']['message']}", result)
    for package in packages:
        entry = result["packages"].get(package["name"])
        if entry is None:
            raise StageFailure(f"verify result has no entry for {package['name']}", result)
        if entry["status"] != "pass" or entry["observed_version"] != package["proposed_version"]:
            raise StageFailure(f"{package['name']} did not verify at {package['proposed_version']}", result)
        bad = [c for c in entry["health_checks"] if c["status"] in ("fail", "error")]
        if bad:
            raise StageFailure(f"health check {bad[0]['service']}/{bad[0]['check']} {bad[0]['status']}", result)
    return result


def _recover(executor, host):
    """One recovery run. Returns (ok, result_or_None, detail)."""
    try:
        result = _call("recover", executor.recover, host)
    except StageFailure as failure:
        return False, None, failure.reason
    if result["target"] != host:
        return False, result, f"recover result is for {result['target']}, not {host}"
    restoration = result["restoration"]
    failed = (result["error"] is not None or result["manual_intervention"]
              or result["repair"]["result"] == "failed"
              or any(p["result"] == "failed" for p in restoration["previous_packages"])
              or any(c["result"] == "failed" for c in restoration["config_backups"]))
    return (not failed), result, ("recovery reported a problem; manual intervention needed" if failed
                                  else "recovery reported no failure; not independently verified")


def _run_host(executor, host, packages, canary):
    record = {"host": host, "role": "canary" if canary else "fleet", "outcome": None,
              "reason": None, "results": {}}
    stage = "preflight"
    try:
        record["results"]["preflight"] = _preflight(executor, host)
        stage = "patch"
        record["results"]["patch"] = _patch(executor, host, packages, canary)
        stage = "verify"
        record["results"]["verify"] = _verify(executor, host, packages)
    except StageFailure as failure:
        if failure.result is not None:
            record["results"][stage] = failure.result
        record["reason"] = f"{stage}: {failure.reason}"
        if stage == "preflight":
            record["outcome"] = "blocked"
            return record
        ok, result, detail = _recover(executor, host)
        if result is not None:
            record["results"]["recover"] = result
        record["outcome"] = "recovery_unverified" if ok else "recovery_failed"
        record["reason"] += f" | recover: {detail}"
        return record
    record["outcome"] = "succeeded"
    return record


def run_rollout(state: dict, executor, *, expected_hash: str) -> dict:
    """Roll an approved plan out canary-first. ``state`` is ``ApprovalStore.status(run_id)``.

    Raises ``RolloutRefused`` unless the plan is approved, schema-valid and still has the
    hash the reviewer approved.
    """
    plan = state["plan"]
    if state["decision"] != "approved":
        raise RolloutRefused("human approval required")
    if plan_hash(plan) != state["plan_hash"] or state["plan_hash"] != expected_hash:
        raise RolloutRefused("plan changed; renewed review and approval required")
    errors = list(VALIDATORS["plan"].iter_errors(plan))
    if errors:
        raise RolloutRefused(f"plan is invalid: {errors[0].message}")

    by_host = {host: [p for p in plan["packages"] if p["host"] == host and p["action"] == "patch"]
               for host in plan["targets"]}
    canary = plan["canary"]
    if not by_host[canary]:
        raise RolloutRefused("the canary has nothing to patch; a canary must validate a patch")
    order = [canary] + sorted(h for h in plan["targets"] if h != canary)

    hosts, skipped, stopped_at, reason = [], [], None, None
    for host in order:
        if stopped_at is not None:
            skipped.append(host)
            continue
        if not by_host[host]:
            hosts.append({"host": host, "role": "fleet", "outcome": "nothing_to_patch",
                          "reason": "every plan entry for this host is deferred", "results": {}})
            continue
        record = _run_host(executor, host, by_host[host], host == canary)
        hosts.append(record)
        if record["outcome"] != "succeeded":
            stopped_at, reason = host, record["reason"]
    return {"run_id": plan["run_id"], "plan_hash": state["plan_hash"],
            "final_status": "stopped" if stopped_at else "completed",
            "stopped_at": stopped_at, "reason": reason, "hosts": hosts, "skipped": skipped}
