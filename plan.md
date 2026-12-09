# Implementation plan and team handoff

This plan replaces the superseded LangGraph/OSV/Ubuntu-VM roadmap. [mvp.md](mvp.md)
is the product requirement; [SETUP.md](SETUP.md) is the environment entry point.
The goal now is a lightweight, reviewable foundation the six developers can extend.

## 1. Locked baseline and current state

- OpenCode, one operator-selected provider, MCP tools implemented in Python 3.12+.
- Existing Kali WSL2 control node; Windows VirtualBox/Vagrant; three Debian 12 VMs.
- osquery for inventory/observations; fixed Ansible inspection for APT candidates.
- Debian security tracker/advisories, binary-to-source matching and Debian version semantics.
- Approval facade in front of Semaphore MCP/API; SQLite for Semaphore and local approvals.
- No LangGraph, OSV, second runtime/provider fallback, PostgreSQL or platform core in this phase.
- Mobile-data allowance: 2–5 GB. Check [estimates](docs/download-budget.md) before downloads.

| Foundation component | Current state |
|---|---|
| Repository config, tool policy, setup docs | Added; provider still selected locally |
| Vagrant lab, inventory, key sync, check script | Added; real VMs/network not validated |
| osquery MCP | Implemented fixed queries and per-host errors; mocked SSH tests |
| Approval facade | Implemented schema/evidence validation, storage, hash binding, operator decisions |
| Live deployment | Blocked for all plans, including approved ones |
| Five playbooks | Inspect/preflight/verify collect read-only evidence and readiness; patch/verify/recover implemented in simulate mode with fail gates; preflight also verifies optional backups/artifacts |
| Semaphore services/templates | Compose prepared; template list is design-only; services not started |
| Plan/report schemas | Starter schemas; report currently covers blocked requests only |
| Tests | Validation, approvals, persistence, inventory and in-process MCP checks |

See [interfaces.md](docs/interfaces.md) for exact starter contracts. A passed unit test
is not evidence of working infrastructure or a successful deployment.

## 2. Team ownership and next mergeable changes

Keep PRs small. Each author pairs with the reviewer shown; no remote PRs or project
settings have been created as part of this foundation.

| Owner | Responsibility / next work | Reviewer |
|---|---|---|
| Ahmed BOULOUH | Docs, milestones, demo script, scope and eventual platform manifest | Dhia |
| Taha BELALOUI | Kali/tool checks, transitive uv lock, lab, SSH/network tests, osquery bootstrap, Semaphore project/templates/credentials | Abderaouf |
| Abderaouf BECHICHE | Five fixed playbooks: candidate collection, readiness/backups, exact-version patching, health verification, recovery | Taha |
| Wassim MEFTAH | Approval/execution boundary, trusted evidence, candidate/dependency validation, recovery permissions, complete reports | Baha |
| Baha GAHTAR | Debian advisory cache and matching, source mapping, version comparison, structured plans and rollout coordinator | Wassim |
| Dhia Eddine LAGHROUR | MCP integration tests, scenario tests, CI, reproducibility and later HTTP contract adapter | Ahmed |

Build in this order:

1. **Reproduce the environment.** Review/pin transitive Python dependencies, validate
   the lab config, bring up three VMs, verify SSH from WSL and Docker, implement signed
   osquery bootstrap, save clean/ready snapshots. Validate the 2–5 GB allowance first.
2. **Collect trusted evidence.** Extend fixed inspection to emit installed/candidate
   versions, repository/source mapping and collection timestamps. Replace manual
   `data/evidence.json` with an operator-owned collector. Reject stale/incomplete data.
3. **Match advisories.** Cache Debian data deliberately; use Debian version ordering
   (never string/PEP 440 ordering), resolve binary/source names and mark unknown matches.
   Confirm fixed versions exist in configured repositories; defer unsupported changes.
4. **Complete execution safety.** Implement real preflight/backups and fixed template
   mapping. Derive all job arguments from the stored approved plan. Bind the template
   configuration as well as host/package/version scope. Block stale/missing approval,
   kernel/major upgrades, reboots, arbitrary playbooks/SQL and dependency scope expansion.
5. **Canary and sequential rollout.** Wait for each task's terminal status, compare
   observed versions, run configured service health checks, then patch/verify one fleet
   host at a time. Stop immediately on any failure; never advance based on model text.
6. **Recovery and complete reports.** Attempt only approved predefined recovery,
   verify its result, stop on failure and flag manual intervention. Record evidence,
   decisions, timestamps, task IDs/log references, versions and recovery for every
   terminal outcome. Extend the starter report schema before enabling live jobs.
7. **Rehearse.** Pin a small deterministic set of demo package versions with recoverable
   artifacts; document/reset using snapshots. Run success, rejection, canary failure,
   fleet stop and failed recovery against the real lab. Avoid relying on today's updates.

Do not remove the fail gates or enable live deployment until steps 2–6 have scenario
coverage. Read-only templates may be exercised independently while deployment remains blocked.

## 3. Interfaces and acceptance tests

- Fleet MCP returns `{query_id, hosts: {host: {rows, error}}}`. Query IDs are fixed.
- Plan schema defines exact targets/canary, per-host package decisions, versions,
  references, priorities, reasons, verification and recovery prerequisites.
- `submit_plan`, `approval_status`, `request_deployment` are model-facing. Human
  approval/rejection stays in the separate operator CLI and binds to the reviewed hash.
- Upstream mutation tools never appear directly in OpenCode's tool list.
- The future executor accepts stored plan ID/hash, not caller-supplied commands,
  templates or extra variables. Report all task IDs and observed outcomes.

Run current checks with `python -m pytest -q` (or `uv run --no-sync python -m pytest -q`).
Add scenario coverage alongside the implementation:

| Scenario | Required result before enabling live execution |
|---|---|
| Unknown host/package/version/action or stale evidence | Reject before any job starts |
| Missing/rejected approval, changed plan/template mapping | No mutation job starts |
| One unreachable inventory host | Other hosts retain evidence; failed host is explicit |
| Failed canary preflight | No target modified; fleet untouched |
| Canary install/version/health failure | Fleet untouched; report recovery outcome |
| Fleet host failure | Subsequent hosts untouched |
| Recovery artifacts unavailable or repair fails | Stop with diagnostics and manual intervention status |
| Success, rejection, abort or failure | Complete timestamped JSON report |

Tests for rollout stop and recovery are pending implementation; they are not represented
as passing mock deployment demonstrations. Validate YAML with Ansible in WSL and run the
same playbooks against the pinned Semaphore runtime. Confirm OpenCode can initialize
both stdio adapters, then run the real environment-ready gates in SETUP.md.

## 4. Later platform integration

Preserve [PROJECT_FULL_REFERENCE.md](PROJECT_FULL_REFERENCE.md). Once the standalone
MVP is stable, review its contract and implement a separate FastAPI service/container,
mandatory response envelope and fixed endpoints, tenant isolation and authenticated
configuration/run APIs, manifest/submission adapter and safe webhook reporting.
Do not claim contract compliance until tested against the actual teacher-provided core.
Its PostgreSQL requirement belongs to that integration environment, not this MVP setup.
Team identity/contact and provider choice remain operator/team configuration; no secrets
or invented values are committed here.

## 5. Sprint progress

These four one-week sprints follow the team's sprint schedule. Each has five equally
weighted acceptance checkpoints (20% each). A checkpoint may be split into four
explicit, equally weighted substeps (5% each) to recognize partial delivery without
guessing percentages. They measure delivered team outcomes,
not effort, individual grades or number of commits. The existing foundation above is
the starting point; it does not establish that these sprint outcomes have passed.

Check a checkpoint or substep only after the work is merged and its verification is recorded. Append
`Evidence: ...` on that checkpoint's line, referencing the merged PR(s) and a test,
runbook or sanitized live result. Reviewers verify those references: the script
calculates percentages and requires a nonempty reference; it does not query GitHub
or prove that a referenced demonstration occurred. Leave unverified work unchecked.

Update the bars with `python scripts/update_progress.py`. Use
`python scripts/update_progress.py --check` to detect a stale README without editing
it. Keep five checkpoints per sprint; changes to acceptance scope need team review.
Indent substeps by two spaces. A split checkpoint must have exactly four substeps;
check the parent only when all four are checked, adding its evidence reference too.
The percentage includes accepted substeps; the README's full-checkpoint count does not.
Splitting an already-completed checkpoint cannot increase its total weight above 20%.

### Sprint 1 — Lab and trusted evidence

<!-- sprint:1:start -->
- [x] S1.1 — Taha: locked dependencies, three reachable Debian 12 VMs, signed osquery installation, ready snapshots and a successful read-only Semaphore job. Evidence: [Sprint 1 stand-in acceptance](docs/validation.md#update-2026-12-09-sprint-1-stand-in-acceptance) — `uv.lock` committed, three reachable Debian 12 hosts, osquery installed with pinned SHA-256 and verified through `osqueryi`, snapshots `patchlab-vm-0*-baseline`, and Semaphore `inspect` task #8 success.
- [x] S1.2 — Abderaouf + Meftah: agreed versioned inspection/evidence format covering installed/candidate versions, source mapping, repository origins, timestamps and host errors; fixed read-only template mapping. Evidence: S1.2a–d below; [interface agreement](docs/sprint1-interface-agreement.md) and [template mapping](docs/sprint1-template-mapping.md); contract verification in [validation.md](docs/validation.md#update-2026-11-22-advisory-and-assessment-contract-verification) and candidate source fix PR #36.
  - [x] S1.2a — Versioned evidence schema, standalone contract validator, synthetic examples and contract tests are merged. Evidence: [merged PR #3](https://github.com/simou-blh/patch-management-agent/pull/3); [48 passing contract checks](tests/test_evidence.py), included in the 86-test local suite.
  - [x] S1.2b — Abderaouf, Meftah and Baha record producer/consumer agreement and resolve the contract review findings. Evidence: [confirmed producer/consumer agreement](docs/sprint1-interface-agreement.md) (eight contract decisions); review findings resolved in code/docs — candidate source filled from `apt-cache show` (PR #36), advisory/assessment contracts merged (PR #7), [contract verification](docs/validation.md#update-2026-11-22-advisory-and-assessment-contract-verification).
  - [x] S1.2c — Abderaouf's fixed inspection playbook emits the agreed versioned package/candidate/source/origin/timestamp/error fields, with output validation tests. Evidence: commit `8af0e9d` (`playbooks/inspect.yml`, `playbooks/library/inspect_packages.py`, [inspect tests](tests/test_inspect.py)); [local verification 2026-11-26](docs/validation.md#update-2026-11-26-s12c-inspection-playbook-verification) — `uv run --no-sync python -m pytest tests/test_inspect.py tests/test_evidence.py -q` => 61 passed.
  - [x] S1.2d — Taha and Abderaouf record the fixed read-only inspection/verification template mapping and demonstrate a successful inspection job using the agreed output. Evidence: [sprint1-template-mapping.md](docs/sprint1-template-mapping.md) (all items complete) and [runbook section 11](docs/runbook.md#11-sanitized-stand-in-transcript-2026-12-09) — Semaphore `inspect` task #8 produced the contract-v1 envelope for all hosts.
- [x] S1.3 — Meftah: operator-owned collector persists trusted evidence; validation rejects stale, incomplete and failed-host evidence while approval restrictions remain enforced. Evidence: [merged PR #11](https://github.com/simou-blh/patch-management-agent/pull/11); [collector tests](tests/test_collector.py), [readiness tests](tests/test_evidence_readiness.py) and [approval binding tests](tests/test_collector_contract.py); [verification record](docs/validation.md#update-2026-11-15-collector-verification) — 427 passing in the local suite, live export still pending.
- [x] S1.4 — Baha: advisory/assessment contracts, Debian version-comparison helpers and tests, and a reproducible vulnerable-package fixture specification. Evidence: S1.4a–d references below; the fixture specification is [docs/vulnerable-fixture.md](docs/vulnerable-fixture.md).
  - [x] S1.4a — Debian version parsing/comparison helpers and unit tests are merged. Evidence: [merged PR #6](https://github.com/simou-blh/patch-management-agent/pull/6); [version tests](tests/test_debversion.py), included in the 142-test local suite; [recorded CI verification](docs/validation.md#ci-results) includes the dpkg cross-checks.
  - [x] S1.4b — Versioned advisory-cache contract, examples and validation tests are reviewed and merged. Evidence: [merged PR #7](https://github.com/simou-blh/patch-management-agent/pull/7); [contract](docs/assessment-contract.md) and [validation tests](tests/test_assessment.py); [verification record](docs/validation.md#update-2026-11-22-advisory-and-assessment-contract-verification) — 827 passing in the local suite.
  - [x] S1.4c — Assessment-result contract, binary/source version fixtures and uncertainty/decision validation tests are reviewed and merged. Evidence: [merged PR #7](https://github.com/simou-blh/patch-management-agent/pull/7); [contract](docs/assessment-contract.md), [fixtures](tests/fixtures/assessment) and [validation tests](tests/test_assessment.py); [verification record](docs/validation.md#update-2026-11-22-advisory-and-assessment-contract-verification) — 827 passing in the local suite.
  - [x] S1.4d — A reproducible vulnerable-package fixture specifies obtainable vulnerable, fixed and previous versions with reset requirements. Evidence: [vulnerable-fixture.md](docs/vulnerable-fixture.md) — OpenSSH group versions observed on the live lab 2026-11-27, obtainability checks, rollback scope, snapshot/reset steps; availability must be re-checked before a demo.
- [x] S1.5 — Dhia + Ahmed + team: passing foundation/collector CI, reviewed setup/runbook and acceptance checklist, and recorded real inventory/candidate evidence for all three hosts. Deployment remains blocked. Evidence: S1.5a–d below; [Sprint 1 stand-in acceptance](docs/validation.md#update-2026-12-09-sprint-1-stand-in-acceptance) — full suite and CI, reviewed runbook/checklist, and Semaphore inventory/candidate evidence for vm-01..03.
  - [x] S1.5a — Reviewed Sprint 1 runbook, acceptance checklist, dated local verification and machine-specific setup notes are merged; live checks are explicitly pending. Evidence: [merged PR #4](https://github.com/simou-blh/patch-management-agent/pull/4), [merged PR #5](https://github.com/simou-blh/patch-management-agent/pull/5); [runbook local results](docs/runbook.md#3-verified-local-commands-windows-powershell-repo-root) and [dated validation record](docs/validation.md#update-2026-10-31).
  - [x] S1.5b — Dhia records passing foundation/collector CI, including contract, freshness, incomplete-evidence and partial-host-error tests. Evidence: [merged PR #9](https://github.com/simou-blh/patch-management-agent/pull/9); [CI run 42249355848](https://github.com/simou-blh/patch-management-agent/actions/runs/42249355848); [collector tests](tests/test_collector.py), [readiness tests](tests/test_evidence_readiness.py) and [partial-host contract test](tests/test_collector_contract.py); re-verified on `dhya/sprint2-3+review` at merge `7e78843` — 441 passed, 400 skipped locally.
  - [x] S1.5c — Taha and Dhia record real SSH/osquery inventory and trusted candidate output for vm-01, vm-02 and vm-03 from successful read-only Semaphore inspection. Evidence: [live lab runs 2026-11-27](docs/validation.md#update-2026-11-27-live-lab-runs-for-abderaoufs-playbooks) — Semaphore `inspect` on vm-01..vm-03, recap `ok=6/2/2`, evidence published and imported by the collector (wrong targets and stale evidence rejected); [template mapping](docs/sprint1-template-mapping.md).
  - [x] S1.5d — The team confirms the day-1 interface decisions and demonstrates the integrated Sprint 1 acceptance walkthrough, including blocked approved/unapproved deployments, with the verified runbook updated accordingly. Evidence: [Sprint 1 stand-in acceptance](docs/validation.md#update-2026-12-09-sprint-1-stand-in-acceptance) and [runbook section 11](docs/runbook.md#11-sanitized-stand-in-transcript-2026-12-09) — `scripts/demo.py` passes with approved and unapproved deployments blocked; inspection, collector and interface decisions recorded.
<!-- sprint:1:end -->

### Sprint 2 — Security assessment and execution preparation

<!-- sprint:2:start -->
- [x] S2.1 — Taha: repeatable vulnerable lab, obtainable fixed/previous package artifacts, validated template IDs/connectivity and compatible Semaphore Ansible runtime. Evidence: [Docker stand-in lab record](docs/validation.md#update-2026-12-09-docker-stand-in-lab-fixture-semaphore-canary-and-recovery) — Debian 12 hosts vm-01..03, OpenSSH/libzstd fixture installed, artifacts cached and `verified`, Semaphore templates inspect=1/preflight=2/patch=3/verify=4/recover=5 with a successful inspect task (#8); environment is a container stand-in, not the VirtualBox lab.
- [x] S2.2 — Baha: timestamped advisory cache and source/version matching yield affected/fixed/uncertain decisions and installable fixes or explicit deferrals. Evidence: [assessment_builder.py](patch_agent/assessment_builder.py) and [11 tests](tests/test_assessment_builder.py) — Debian source-version matching, epoch/revision/tilde ordering, installable-candidate selection and explicit defers; [planner tests](tests/test_planner.py) generate the plan from the result.
- [x] S2.3 — Meftah: advisory/candidate validation and APT simulation reject dependency expansion, removals and unsupported actions; verification/recovery policies and executor/report contracts are fixed. Evidence: [plan gates](patch_agent/approval.py) with [tests](tests/test_plan_gates.py); APT scope/removal refusal in the merged playbooks; [execution facade](patch_agent/executor.py), [report contract](patch_agent/report.py) and extended [report schema](schemas/report.schema.json) with tests.
- [x] S2.4 — Abderaouf: preflight checks privileges, disk, APT health/locks, drift and candidate availability; previous package artifacts, configuration backups and service policies are verified. Evidence: merged commits `8b91192`/`4042591`; [live preflight record](docs/validation.md#update-2026-11-27-live-lab-runs-for-abderaoufs-playbooks) — ready hosts with backup and three verified artifacts, plus a blocked host; [preflight tests](tests/test_preflight.py).
- [x] S2.5 — Dhia + Ahmed + team: negative/integration tests pass; a documented real assessment produces an evidence-backed plan, and failed readiness/evidence blocks execution. Deployment remains blocked. Evidence: S2.5a–d below; [Docker stand-in lab record](docs/validation.md#update-2026-12-09-docker-stand-in-lab-fixture-semaphore-canary-and-recovery) — real tracker assessment, approved plan, and failed readiness blocking execution.
  - [x] S2.5a — Negative matrix for Debian version and advisory semantics: epochs, revisions, binary/source versions, invalid versions and uncertain findings. Evidence: [assessment tests](tests/test_assessment.py) — revision suffix, tilde, binary epoch and epoch-zero cases; existing source-mapping, invalid-version and uncertain tests retained; [builder tests](tests/test_assessment_builder.py).
  - [x] S2.5b — Negative matrix for execution readiness: dependency-scope expansion, invalid policies and failed preflight/backup prerequisites. Evidence: [patch tests](tests/test_patch.py) — removals, simulation failure/timeout and install timeout; [preflight tests](tests/test_preflight.py) — backup/artifact/policy gates; [plan-gate tests](tests/test_plan_gates.py).
  - [x] S2.5c — Assessment-to-plan integration through MCP with controlled fixture data, including stale and adversarial evidence. Evidence: [MCP gate tests](tests/test_mcp_gates.py) — operator evidence/assessment/preflight files drive `submit_plan`; missing gates, mismatch and stale evidence rejected; [planner tests](tests/test_planner.py).
  - [x] S2.5d — A documented real assessment of lab evidence produces an evidence-backed plan whose failed readiness or evidence blocks execution. Evidence: [Docker stand-in lab record](docs/validation.md#update-2026-12-09-docker-stand-in-lab-fixture-semaphore-canary-and-recovery) — 94.5 MB Debian tracker cache, real evidence assessment (affected=243, fixed=102), plan hash `441f6236…` approved; a missing backup/artifact readiness state blocked preflight before any mutation.
<!-- sprint:2:end -->

### Sprint 3 — Approved canary, recovery and reports

<!-- sprint:3:start -->
- [x] S3.1 — Meftah + Taha: stored run ID/hash drives the Semaphore facade; approval binds plan/templates/recovery scope, is rechecked before mutation, and duplicate runs are blocked with durable task IDs/log references. Evidence: [execution facade](patch_agent/executor.py) and [tests](tests/test_executor.py) — fixed logical-template map, approval/hash recheck before every stage, duplicate-run block, durable run/job/task/log records; transport is operator-injected and no live Semaphore adapter is committed.
- [x] S3.2 — Abderaouf: fixed canary patch/verify playbooks enforce exact approved changes and configured restarts, then compare observed package versions and service health. Evidence: merged commit `8b91192`; [live canary record](docs/validation.md#update-2026-11-27-live-lab-runs-for-abderaoufs-playbooks) — five packages applied, ssh restarted after install, verify 5/5 and TCP health pass; [patch](tests/test_patch.py) and [verify](tests/test_verify.py) tests.
- [x] S3.3 — Abderaouf + Meftah: approved diagnostics, bounded APT repair and previous-package/config restoration return verified recovery results or explicit manual-intervention outcomes. Evidence: merged commits `8b91192`/`4042591`; [live recovery record](docs/validation.md#update-2026-11-27-live-lab-runs-for-abderaoufs-playbooks) — openssh restored in one transaction, sshd_config restored, follow-up verify 3/3, post-repair audit fix; [recovery tests](tests/test_recover.py).
- [x] S3.4 — Baha + Meftah: canary preflight/patch/wait/verify orchestration handles failures, timeouts and unknown task states; every terminal outcome has a persisted schema-valid report, and fleet execution stays blocked. Evidence: [coordinator](patch_agent/coordinator.py) and [tests](tests/test_coordinator.py) cover canary/fleet stop, failed preflight/patch/verify, recovery scope and unknown states; [report validator](patch_agent/report.py), extended [schema](schemas/report.schema.json) and [tests](tests/test_report.py) cover blocked/succeeded/failed/partial/aborted outcomes; fleet execution defaults off.
- [x] S3.5 — Dhia + Ahmed + Taha + team: safety tests and sanitized runbooks pass review; real successful/failed canary and recovery scenarios demonstrate the combined controls before enabling canary execution. Evidence: [Docker stand-in lab record](docs/validation.md#update-2026-12-09-docker-stand-in-lab-fixture-semaphore-canary-and-recovery) — canary patch/verify succeeded, a failed verification recovered the package and `sshd_config` with `manual_intervention=false`, fleet hosts patched afterwards; facade tasks 21–23 executed through Semaphore, and the report/log audit exposed the upstream API `limit` bug before any fleet enablement. Canary execution stays disabled by default.
<!-- sprint:3:end -->

### Sprint 4 — Sequential fleet rollout and delivery

<!-- sprint:4:start -->
- [x] S4.1 — Baha + Abderaouf: verified canary is followed by vm-02 then vm-03, each with preflight/patch/wait/verify; first failure stops later hosts and recovery targets only the affected host. Evidence: merged commits `8b91192`/`4042591`; [live sequential/stop record](docs/validation.md#update-2026-11-27-live-lab-runs-for-abderaoufs-playbooks) — vm-02 then vm-03 success, injected failure recovered only vm-02, vm-03 untouched; [coordinator tests](tests/test_coordinator.py) enforce the same order and stop/recovery rules.
- [x] S4.2 — Meftah: durable per-host pending/running/succeeded/failed/skipped states preserve task IDs across interruption, enforce approved scope at every transition and block blind reruns with unknown mutation outcomes. Evidence: [executor RunStore](patch_agent/executor.py) host-state table plus [tests](tests/test_executor.py) for pending/running/failed states, durable task IDs after reopening the store, approved-scope checks and duplicate-run blocking.
- [x] S4.3 — Meftah + Ahmed: consistent final reports include observed versions/health, recovery, skipped hosts, partial success and unresolved failures, and agree with Semaphore logs. Evidence: [facade fleet and isolation record](docs/validation.md#update-2026-12-09-facade-fleet-per-host-isolation-and-delivery) — full fleet report `succeeded` with 9 jobs/task ids, canary-only report `partial` with explicit skipped hosts, recovery evidence, and `report_audit` passing on both reports (`9 executed job(s) backed by their logs`).
- [x] S4.4 — Dhia + Taha + Abderaouf + team: real success, rejection/changed approval, preflight/canary/fleet/recovery failures and interrupted/duplicate-run checks pass; versions prove later hosts remain untouched after failure. Evidence: [facade fleet and isolation record](docs/validation.md#update-2026-12-09-facade-fleet-per-host-isolation-and-delivery) — fleet success tasks 24–32; vm-02 offline stops the run with vm-03 untouched; rejected, wrong-hash, duplicate and interrupted runs refused; failed verification recovered on the affected host only.
- [x] S4.5 — Ahmed + team: final CI/regressions pass, setup/reset/demo instructions are verified, reviewed PRs are merged, the three-host demonstration passes, and its tested release is tagged by the team. Evidence: [facade fleet and isolation record](docs/validation.md#update-2026-12-09-facade-fleet-per-host-isolation-and-delivery) — `scripts/demo.py` passed with 4 schema-validated reports, the three-host fleet demonstration passed, all reviewed PRs are merged, and the delivery commit is tagged `v1.1.0`.
<!-- sprint:4:end -->
