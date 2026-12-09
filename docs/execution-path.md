# Execution path decision

Status: accepted 2026-12-09 after PR #45 merged. This page records which execution
implementation is canonical, why, and what a live run must prove before the alternative is
removed. Nothing here enables deployment; mutation and fleet rollout stay off unless the
operator passes `--allow-mutation` / `--allow-fleet`.

## Decision

| Layer | Canonical | Retained alternative |
|---|---|---|
| Semaphore transport + rollout driver | `patch_agent.semaphore_transport` — `SemaphoreTransport` + `FacadeRunner` + `Coordinator` | `patch_agent.semaphore_executor` — rollout-path executor over `rollout.run_rollout` |
| Durable execution state | `patch_agent.executor` — `ExecutionFacade` + `RunStore` (runs, jobs, host states) | none |
| Evidence harvest | `patch_agent.auto_evidence` — latest successful `inspect` task through the collector | none |
| Report contract | `schemas/report.schema.json` — one schema for blocked and live reports | both shapers must validate against it |

The canonical operator command is:

```bash
python -m patch_agent.semaphore_transport RUN_ID --expected-hash HASH \
    [--allow-mutation] [--allow-fleet]
```

Both implementations are operator-only, derive every task argument from the stored
approved plan plus published evidence, and refuse before mutation when the approval or
plan hash changed. Neither is a model-facing tool.

## Why the facade path is canonical

- It is the path the S3.1 checkpoint describes: a stored run id and hash drive the facade,
  approval is rechecked per stage, and duplicate runs are blocked through `RunStore`.
- It records durable `runs` / `jobs` / `host_states` rows, which S4.2 and S4.3 need.
- Its Docker build, image-content check and five-endpoint smoke are recorded in the
  2026-12-08 validation entry.

`patch_agent.semaphore_executor` stays because its tests cover the rollout interface and
its `build_report` maps rollout output onto the same report schema. It must not be extended;
remove it after a live coordinator run through the canonical path is recorded.

## What a live run must prove (S3.5 / S4.4)

1. `inspect` through Semaphore, then `python -m patch_agent.auto_evidence` publishes fresh
   evidence.
2. Assessment, plan submission and operator approval at a reviewed hash.
3. `python -m patch_agent.semaphore_transport RUN_ID --expected-hash HASH --allow-mutation`
   on the canary; every job in the report carries its Semaphore task id and log reference.
4. A failing canary: recovery runs once, the report is schema-valid, and later hosts are
   skipped.
5. A fleet run with `--allow-fleet`; observed versions prove untouched hosts.
6. Report jobs and observed versions agree with the Semaphore task logs (see the
   report/log audit work under S4.3).

Until those runs are recorded in `validation.md`, S3.5, S4.3, S4.4 and S4.5 stay open and
deployment remains blocked.
