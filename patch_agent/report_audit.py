"""Audit a terminal report against the Semaphore task logs it cites (S4.3).

Operator-only and read-only: reads a report JSON produced by the execution path
and a directory of task logs (one ``<task_id>.log`` per cited job, raw text or
JSON-lines output) and checks that every executed job is backed by its log.

Checks performed:

- the report passes :func:`patch_agent.report.validate_report`;
- every non-skipped job has a task id and a matching log file;
- the stage marker is present and the emitted envelope belongs to the job's host;
- verify jobs report the same observed version as the report;
- recovery envelopes agree with the report's manual-intervention outcome.

It never contacts Semaphore, never mutates state, and is not a model-facing
tool. It does not prove that a run was successful; it only reconciles the report
with the logs the operator saved from the same tasks.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from patch_agent.report import validate_report
from patch_agent.semaphore_transport import (STAGE_MARKERS, extract_envelope,
                                             log_text)


def audit_report(report: dict, logs: dict[str, str]) -> list[str]:
    """Return the list of problems reconciling ``report`` with ``logs``.

    ``logs`` maps a task id (as a string) to the task's output text. An empty
    list means every executed job is backed by a consistent log.
    """
    validate_report(report)
    problems: list[str] = []
    recovery_by_host = {entry["host"]: entry for entry in report["recovery"]}

    for job in report["jobs"]:
        if job["status"] == "skipped":
            continue
        label = f"{job['host']} {job['stage']}"
        task_id = job.get("task_id")
        if not task_id:
            problems.append(f"{label}: no task id in the report")
            continue
        text = logs.get(str(task_id))
        if text is None:
            problems.append(f"{label}: no log for task {task_id}")
            continue
        marker = STAGE_MARKERS.get(job["stage"])
        if marker is None:
            continue
        cleaned = log_text(text)
        if marker not in cleaned:
            problems.append(f"{label}: stage marker {marker!r} missing from task {task_id}")
            continue
        try:
            envelope = extract_envelope(cleaned, marker)
        except (ValueError, TypeError) as exc:
            problems.append(f"{label}: task {task_id} envelope unreadable ({type(exc).__name__})")
            continue

        if job["stage"] == "preflight":
            if job["host"] not in envelope.get("hosts", {}):
                problems.append(f"{label}: task {task_id} does not cover {job['host']}")
        elif envelope.get("target") != job["host"]:
            problems.append(
                f"{label}: task {task_id} is for {envelope.get('target')!r}, not {job['host']!r}")

        if job["stage"] == "verify":
            observed = report.get("observed_versions", {})
            for name, entry in envelope.get("packages", {}).items():
                reported = observed.get(name)
                logged = entry.get("observed_version")
                if reported is not None and logged not in (None, reported):
                    problems.append(
                        f"{label}: {name} observed {logged!r} in the log, {reported!r} in the report")

        if job["stage"] == "recover":
            record = recovery_by_host.get(job["host"])
            manual = bool(envelope.get("manual_intervention"))
            if record is None:
                problems.append(f"{label}: recovery ran but the report has no recovery record")
            elif manual != (record.get("status") == "manual_intervention"):
                problems.append(
                    f"{label}: manual_intervention={manual} in the log disagrees with "
                    f"status {record.get('status')!r} in the report")

    return problems


def load_logs(directory: Path) -> dict[str, str]:
    """Read ``<task_id>.log`` files from ``directory``."""
    logs: dict[str, str] = {}
    for path in sorted(directory.glob("*.log")):
        logs[path.stem] = path.read_text(encoding="utf-8", errors="replace")
    return logs


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", help="report JSON written by the execution path")
    parser.add_argument("--logs", required=True,
                        help="directory containing <task_id>.log files")
    args = parser.parse_args(argv)

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    logs = load_logs(Path(args.logs))
    try:
        problems = audit_report(report, logs)
    except Exception as exc:  # noqa: BLE001 - report problems are operator output
        print(f"report is not valid: {exc}", file=sys.stderr)
        return 1
    if problems:
        print(f"{len(problems)} problem(s):", file=sys.stderr)
        for problem in problems:
            print(f"- {problem}", file=sys.stderr)
        return 1
    executed = sum(1 for job in report["jobs"] if job["status"] != "skipped")
    print(f"report {report['run_id']}: {executed} executed job(s) backed by their logs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
