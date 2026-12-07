# Merge plan for `dhya/full-project`

Status: PROPOSAL for team decision (2026-12-02). Read from `origin/main` at `6db8623` and
`origin/dhya/full-project` at `30b2433` (18 commits ahead, merge base `58bf4e2`). Nothing
here ticks a `plan.md` checkpoint.

## 1. What was checked

- A trial merge of the branch into `main` has no text conflicts.
- On the merged tree: 984 passed, 3 skipped, and `scripts/check_artifacts.py` passed.
  `main` alone: 929 passed. These are local, mocked results, not live evidence.
- The branch holds code and mocked tests only. Its S3/S4 work has no recorded live run.

## 2. Duplicates to settle first

Both lines of work cover the same three jobs. Keep one of each, then adapt the other side.

| Job | `main` | `dhya/full-project` |
|---|---|---|
| Assessment | `matching.py`: `assess(evidence, cache, assessed_at=)` | `assessment_builder.py`: `build_assessment(...)` |
| Plan | `plan_generator.py`: `generate_plan(...)`, `NothingToPatch` | `planner.py`: `build_plan(...)` |
| Rollout | `rollout.py`: `run_rollout(state, executor, expected_hash=)` | `coordinator.py`: `Coordinator(runner).run(plan, ...)` |

Proposed owner of each decision: Baha for the three jobs above (his code is already on
`main` and partially covers the unchecked S2.2/S4.1 work), with Dhia adapting `executor.py` and `report.py` to the
chosen interfaces.

## 3. Parts with no equivalent on `main`

| Part | Files | Closes |
|---|---|---|
| Extended report contract | `report.py`, `schemas/report.schema.json` | S3.4, S4.3; gaps 1-3 in [sprint3-contracts.md](sprint3-contracts.md) |
| Execution facade | `executor.py`, changes in `approval.py` and `approval_mcp.py` | S3.1 |
| Submission gate on assessment and preflight evidence | `tests/test_plan_gates.py`, `tests/test_mcp_gates.py` | S2.3, S2.5 (failed readiness blocks) |
| Per-host persisted state | `state` changes in the last commit `30b2433` | S4.2 |
| Locked dependencies | `uv.lock` | reproducible setup |
| Teacher-contract FastAPI agent | `agent/`, `requirements-agent.txt`, `docs/AGENT_DELIVERY.md` | superseded by the root-level `main.py`, `agent.manifest.json` and `Dockerfile` on `main`; compare against Dhia's copy and retire the duplicate instead of merging both |
| Docs | `vulnerable-fixture.md`, `SPRINT_EVIDENCE.md` | overlaps [fixture-setup.md](fixture-setup.md); reconcile |

## 4. Suggested PR order

1. Report contract + `report.py` (smallest, unblocks S3.4/S4.3).
2. Execution facade + approval changes, rebased on the report PR.
3. Submission gate on assessment and preflight evidence. Needs open question Q2
   ([plan-generation.md](plan-generation.md)) settled, otherwise clean hosts are refused.
4. Per-host persisted state, once the rollout implementation is chosen.
5. `uv.lock` (independent, any time).
6. No separate `agent/` import: the root-level noyau service already implements the contract; reconcile and retire Dhia's copy if it duplicates it.

Each PR should keep the existing rule from `AGENTS.md`: record mocked and live results
separately, and keep deployment blocked until the live sprint gates pass together.
