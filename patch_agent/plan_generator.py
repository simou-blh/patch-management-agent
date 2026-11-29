"""Turn a validated assessment result into a patch plan that ApprovalStore.submit accepts.

A pure function: no network, no clock, no evidence store. The caller supplies the run id,
the recovery snapshot name and (optionally) the canary. The assessment must already have
passed ``validate_assessment_result``; this module only checks what it consumes.

What the plan contains (rules from the open-questions answers):
- Only packages with an assessment decision become plan entries. Fixed packages and
  packages without advisories need nothing and are left out.
- A host with no decision cannot be a plan target (``validate_plan`` requires package
  decisions for every target), so targets are the hosts that have decisions.
- "Nothing to patch" is an explicit outcome (``NothingToPatch``), never an empty plan.
- Kernel packages are always deferred in the MVP, whatever the assessment proposed.
"""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
PLAN_VALIDATOR = Draft202012Validator(json.loads((ROOT / "schemas/plan.schema.json").read_text()))

DEFAULT_VERIFICATION = (
    "installed version equals the proposed version on every patched package",
    "configured service health checks pass",
)
KERNEL_PREFIXES = ("linux-", "kernel")  # same rule as approval.validate_plan


class NothingToPatch(ValueError):
    """The assessment contains no patch action. ``deferred`` lists what was deferred."""

    def __init__(self, deferred):
        self.deferred = deferred
        super().__init__(
            "nothing to patch: the assessment has no patch decision"
            + (f" ({len(deferred)} package(s) deferred)" if deferred else ""))


def _entry(result: dict) -> dict:
    decision = result["decision"]
    advisories = sorted({f["advisory_id"] for f in result["findings"]
                         if f["status"] in ("affected", "uncertain")})
    name, action = result["package"], decision["action"]
    proposed, reason = decision["proposed_version"], decision["reason"]
    if action == "patch" and name.startswith(KERNEL_PREFIXES):
        action, proposed = "defer", None
        reason = f"Kernel changes are deferred in the MVP. {reason}"
    return {"host": result["host"], "name": name, "current_version": result["installed"],
            "proposed_version": proposed, "action": action, "priority": decision["priority"],
            "advisories": advisories, "reason": reason}


def generate_plan(assessment: dict, *, run_id: str, snapshot: str, canary: str | None = None,
                  verification=DEFAULT_VERIFICATION, previous_packages: bool = True,
                  config_backup: bool = True, evidence_hosts=None) -> dict:
    """Build a plan from ``assessment``.

    ``canary`` defaults to the first host (sorted) that has a patch action. ``evidence_hosts``
    optionally lists the hosts of the evidence the assessment was built from; a host with no
    assessment result at all is refused instead of silently dropped.
    """
    results = assessment.get("results")
    if not isinstance(results, list):
        raise ValueError("assessment has no results list")
    if evidence_hosts is not None:
        missing = sorted(set(evidence_hosts) - {r["host"] for r in results})
        if missing:
            raise ValueError(f"assessment has no result for evidence host(s): {', '.join(missing)}")

    entries = sorted((_entry(r) for r in results if r["decision"] is not None),
                     key=lambda e: (e["host"], e["name"]))
    if not any(e["action"] == "patch" for e in entries):
        raise NothingToPatch([(e["host"], e["name"], e["reason"]) for e in entries])

    targets = sorted({e["host"] for e in entries})
    if canary is None:
        canary = next(h for h in targets if any(e["host"] == h and e["action"] == "patch" for e in entries))
    elif canary not in targets:
        raise ValueError(f"canary {canary!r} has no package decision in this assessment")
    elif not any(e["host"] == canary and e["action"] == "patch" for e in entries):
        raise ValueError(f"canary {canary!r} has nothing to patch; choose a host with a patch action")

    plan = {"run_id": run_id, "targets": targets, "canary": canary, "packages": entries,
            "verification": list(verification),
            "recovery": {"snapshot": snapshot, "previous_packages": previous_packages,
                         "config_backup": config_backup}}
    PLAN_VALIDATOR.validate(plan)
    return plan
