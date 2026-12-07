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
| Teacher-contract FastAPI agent | `agent/`, `requirements-agent.txt`, `docs/AGENT_DELIVERY.md` | integrated: `agent/` is the canonical service (factory app, non-root Dockerfile on port 9000, schema-checked manifest, delivery guide); the root-level scaffold from #39/#40 was retired |
| Docs | `vulnerable-fixture.md`, `SPRINT_EVIDENCE.md` | overlaps [fixture-setup.md](fixture-setup.md); reconcile |

## 4. Suggested PR order

1. Report contract + `report.py` (smallest, unblocks S3.4/S4.3).
2. Execution facade + approval changes, rebased on the report PR.
3. Submission gate on assessment and preflight evidence. Needs open question Q2
   ([plan-generation.md](plan-generation.md)) settled, otherwise clean hosts are refused.
4. Per-host persisted state, once the rollout implementation is chosen.
5. `uv.lock` (independent, any time).
6. Done: `agent/` is the canonical teacher service. Remaining: compare its business endpoints with the MCP path (see the outcome section below).

Each PR should keep the existing rule from `AGENTS.md`: record mocked and live results
separately, and keep deployment blocked until the live sprint gates pass together.

## 5. Integration outcome (2026-12-07)

The branch was merged into `main` with the conflicts resolved and the checks passing:

- `agent/` is the canonical teacher service; the root-level scaffold from #39/#40
  (`main.py`, `requirements.txt`, `tests/test_agent_contract.py`) was removed. The contract
  coverage lives in `tests/agent/`.
- `requirements-agent.txt` is pinned to the versions CI installs; `bearer()` accepts the
  Bearer scheme case-insensitively; `.env.example` documents `AGENT_DATA_DIR`,
  `NOYAU_URL` and the operator-only execution settings.
- `patch_agent/executor.py`, `report.py`, the extended `report.schema.json` and the
  approval gates are merged; `uv.lock` finally lands (runbook blocker 3).
- **Duplicate modules remain on purpose for now**: Baha's `matching.py`,
  `plan_generator.py`, `rollout.py` for the MCP path, and Dhia's
  `assessment_builder.py`, `planner.py`, `coordinator.py` used by the agent service and
  cited by the S2.2/S3.4/S4.1 ticks. Converging them is follow-up work, not a merge blocker.
- Taha's #34 (`semaphore_executor.py`, `report.schema.json`) must rebase onto
  `patch_agent/executor.py` and the extended report schema before it can merge.
