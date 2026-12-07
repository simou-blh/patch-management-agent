# Sprint 2 acceptance checklist

Status of the Sprint 2 outcomes in [plan.md](../plan.md), refreshed from `main` at commit
`6db8623` and the project documents (2026-12-02; previous read: `f4e09ea`, 2026-11-26). This page records evidence; it does not
tick any `plan.md` item. A box there is ticked only after merged work and a recorded
`Evidence:` reference. Mocked/synthetic and live evidence are kept in separate columns.
Deployment remains blocked.

Completion gate (Sprint 2 plan): a known vulnerable package produces an evidence-backed,
installable patch plan; stale or invalid evidence and failed preflight block execution;
recovery prerequisites are verified; deployment stays blocked.

## 1. Checklist

| Item | Outcome | Mocked/synthetic evidence | Live evidence |
|---|---|---|---|
| S2.1 | Repeatable vulnerable lab, obtainable fixed/previous package artifacts, validated template IDs and connectivity, compatible Semaphore Ansible runtime | Fixture package chosen and sourced from public Debian data ([fixture-setup.md](fixture-setup.md) section 1: `rsync:amd64`, `3.2.7-1+deb12u6` -> `3.5.0+ds1-0+deb12u1`, checked 2026-11-30). Lab-side values in that file are still `TODO` | `VERIFIED-LIVE` in [validation.md](validation.md) (2026-11-27): Semaphore `inspect`/`verify` templates ran on vm-01..vm-03, snapshots `baseline-before-fixture` exist, template IDs in [sprint1-template-mapping.md](sprint1-template-mapping.md). The live fixture was a real openssh update, not the `rsync` fixture. Still open: the `rsync` fixture installed and cached on the lab, reset steps recorded, and `preflight`/`patch`/`recover` run through Semaphore (live runs used a WSL Ansible controller) |
| S2.2 | Timestamped advisory cache and source/version matching give affected/fixed/uncertain decisions and installable fixes or explicit deferrals | `patch_agent/matching.py` (`assess()`), `plan_generator.py` and the advisory-cache converter are merged as offline code (PRs #28, #30, #37), tested with synthetic and public tracker data; Debian version helpers (PR #6) and contracts (PR #7) were merged earlier; S2.5a added epoch, tilde and revision tests. Still missing: stale advisory-cache freshness and unavailable-fixed-version cases ([validation.md](validation.md)) | None yet. No assessment of real lab evidence has been run |
| S2.3 | Advisory/candidate validation and APT simulation reject dependency expansion, removals and unsupported actions; verification/recovery policies and executor/report contracts are fixed | Service policy, schemas and validator are on main. `patch_packages` simulates APT first and refuses scope expansion or removals (`tests/test_patch.py`). `submit_plan` still does not consume assessment or preflight evidence, and `report.schema.json` is still blocked-only ([sprint3-contracts.md](sprint3-contracts.md) gaps 1-3). Both are addressed on the unmerged branch `dhya/full-project` | `VERIFIED-LIVE` (2026-11-27): a plan omitting libssl3/openssl is refused with `scope_expansion` on vm-02; a kernel package in a plan is refused on vm-01 |
| S2.4 | Preflight checks privileges, disk, APT health/locks, drift and candidate availability; previous artifacts, configuration backups and service policies are verified | Preflight playbook, module, schema, `patch_agent/preflight.py` and `tests/test_preflight.py` are on main; local suite 929 passed on 2026-12-02. A host is `ready` only if every check passes and backup and recovery artifacts are `verified` | `VERIFIED-LIVE` in [validation.md](validation.md) (2026-11-27): `ready` on vm-01..vm-03 with config backup and 3 cached artifacts; `not_ready` for an unavailable target (vm-02), a held dpkg lock (vm-01) and an unconfigured package (vm-02). Caveat: the playbooks changed after that run and Semaphore templates run what is merged on `main` |
| S2.5 | Negative and integration tests pass; a documented real assessment produces an evidence-backed plan; failed readiness or evidence blocks execution | Evidence side: stale/future evidence, failed or missing hosts, legacy maps and a missing age policy are rejected. `generate_plan()` and `tests/test_plan_generator.py` are on main ([plan-generation.md](plan-generation.md)); S2.5a/S2.5b tests merged via PR #33. Open: S2.5c (assessment-to-plan through MCP) and open question Q2 (clean hosts vs evidence targets). Failed readiness still cannot block `submit_plan` on `main` | None yet. S2.5d needs a real assessment of lab evidence |

## 2. Ahmed's Sprint 2 documentation

| Deliverable | State |
|---|---|
| Assessment-to-approval workflow and exact plan fields | [assessment-workflow.md](assessment-workflow.md), merged (PR #13) |
| Patch/defer examples with sanitized reasons | [plan-examples.md](plan-examples.md), merged (PR #14). Synthetic, taken from the demo plan; not from a real assessment |
| Fixture setup, reset and recovery prerequisites | Template in [fixture-setup.md](fixture-setup.md) (PR #22); section 1 filled with public Debian data (PR #32); lab values pending from the S2.1 owner (Taha). Requirements are in runbook section 8.3 |
| Interface consistency review | Done 2026-11-26 for `interfaces.md`, `assessment-contract.md`, `evidence-contract.md` and `plan.schema.json`. Fixes in PR #21; open questions in `assessment-workflow.md` section 5 |

The two new documents are linked above.

## 3. Checks to repeat before a Sprint 2 PR

Local (Windows PowerShell, repo root):

    uv run python -m pytest -q
    uv run python scripts/check_artifacts.py
    uv run python scripts/update_progress.py --check
    git diff --check

Live (`PENDING-LIVE`, run on the lab machine, results recorded separately):

- A known vulnerable package, with obtainable fixed and previous versions, is installed on vm-01.
- A read-only Semaphore preflight template completes a task.
- Preflight reports a ready host, and a blocked host when artifacts or backups are missing.
- A real assessment of real evidence produces a plan that `submit_plan` accepts.
- Stale evidence from a real export is rejected.
- Approved and unapproved deployment requests both remain blocked.
