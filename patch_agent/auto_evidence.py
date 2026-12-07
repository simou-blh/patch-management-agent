"""Operator-only automation: publish evidence from the latest successful inspect run.

One command replaces the manual ritual (run inspect in Semaphore → fetch the
task log → extract the envelope → import via the collector):

    python -m patch_agent.auto_evidence

It logs into Semaphore, finds the latest *successful* run of the inspect
template (bound through ``semaphore/ids.json``), extracts the emitted
contract-v1 ``fleet_evidence`` envelope from that task's log, validates it and
publishes it through ``patch_agent.collector.publish_evidence`` — with the same
lock, atomic replace, freshness and no-older-overwrite guarantees.

Trust model: the human triggers the harvest; the validation gates are the
collector's. This module never approves anything and is never a model tool.
The task's commit hash is printed for traceability (which mirror commit the
evidence was produced from).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from patch_agent.collector import publish_evidence, read_evidence
from patch_agent.evidence import validate_evidence_contract
from patch_agent.semaphore_executor import SemaphoreHttp, _extract_envelope, _log_text

ROOT = Path(__file__).resolve().parent.parent
INSPECT_MARKER = "fleet_evidence"


def _load_templates(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))["templates"]


def harvest_latest(http, project_id: int, inspect_template_id: int) -> tuple[dict, dict]:
    """Find the latest successful inspect task and extract its evidence envelope.

    Returns (task, envelope). Raises ValueError when no successful inspect run
    exists or the log carries no envelope.
    """
    tasks = http.get(f"/api/project/{project_id}/tasks")
    candidates = [t for t in tasks
                  if t.get("template_id") == inspect_template_id
                  and t.get("status") == "success"]
    if not candidates:
        raise ValueError("no successful inspect run found; run the inspect template first")
    task = max(candidates, key=lambda t: t["id"])

    output = http.get(f"/api/project/{project_id}/tasks/{task['id']}/output")
    text = _log_text(output if isinstance(output, str) else json.dumps(output))
    envelope = _extract_envelope(text, INSPECT_MARKER)
    validate_evidence_contract(envelope)
    return task, envelope


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.environ.get("SEMAPHORE_URL", "http://localhost:3000"))
    parser.add_argument("--admin", default="admin")
    parser.add_argument("--password", default=os.environ.get("SEMAPHORE_ADMIN_PASSWORD", ""))
    parser.add_argument("--project-id", type=int, default=1)
    parser.add_argument("--ids", default=str(ROOT / "semaphore" / "ids.json"))
    parser.add_argument("--export", default=None,
                        help="also write the raw envelope to this path")
    args = parser.parse_args(argv)
    if not args.password:
        parser.error("set SEMAPHORE_ADMIN_PASSWORD in the operator environment")

    templates = _load_templates(Path(args.ids))
    http = SemaphoreHttp(args.base_url, args.admin, args.password)
    http.login()

    task, envelope = harvest_latest(http, args.project_id, templates["inspect"])
    published = publish_evidence(envelope, targets=envelope["targets"])

    print(f"harvested task {task['id']} (commit {task.get('commit_hash', '?')[:12]}, "
          f"status {task['status']})")
    print(f"collected_at: {envelope['collected_at']}")
    for name, record in envelope["hosts"].items():
        print(f"  {name}: status={record['status']} packages={len(record['packages'])}")
    if args.export:
        Path(args.export).write_text(
            json.dumps(envelope, ensure_ascii=True, allow_nan=False, indent=2) + "\n",
            encoding="utf-8")
        print(f"export written: {args.export}")
    print(f"published: {published}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
