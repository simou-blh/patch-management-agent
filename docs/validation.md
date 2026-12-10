# Foundation validation — 2026-10-26

## Verified locally

- `python -m pytest -q`: **27 passed**, including actual stdio MCP subprocesses,
  the configured Python launch arguments, and the isolated approval CLI demo.
- `opencode mcp list`: **approval connected, fleet connected**. Project integration
  policies omit unrelated inherited MCP servers and skills.
- The project configuration validates against the live OpenCode v2 JSON schema.
- Real OpenCode/GPT-6 Luna smoke test: called `fleet_inventory_catalog` once and
  returned `vm-01`, `vm-02`, `vm-03`. These are configured names, not live VM evidence.
- `git diff --check`: passed. Compose configuration was also validated without
  starting services or pulling images.

The original connection failures came from launching `uv`, absent on this Windows
machine. MCP commands now use the available `python -m patch_agent...` directly.
The servers set `codemode: false` so the five native MCP tools remain available
while general code execution is denied. OpenCode v2 otherwise hides Code Mode tools
when `execute` is denied, even if their MCP servers are connected.

The CLI's unspecified model hit an OpenCode free-provider quota. Explicitly choosing
the user's existing `openai/gpt-6-luna` model worked; no provider credentials or global
configuration were changed. The successful test used a warmed regular OpenCode
session; standalone startup did not reliably produce a tool result and is not used
in the recommended command.

## Reproduce

```powershell
python -m pytest -q
python scripts/demo.py
opencode reload
opencode mcp list
opencode run --agent patch --model openai/gpt-6-luna "Use the fleet inventory catalog tool once to list configured hosts. Return those names only."
```

Use your own existing selected model if different. The model call consumes provider
usage; tests and the synthetic demo do not. Local smoke-test details are saved in
`data/opencode-smoke.json` and intentionally stay outside Git.

## Still unverified

Docker service startup, three real VMs, SSH/osquery against those machines, actual
APT/security evidence, canary patching, sequential rollout, and recovery. The lab
configuration is committed source for the team; provisioning and live environment
checks remain necessary before the first patching demonstration. See SETUP.md.

## Update 2026-10-31

Re-checked on Windows (Python 3.13.13 selected by uv, without WSL, Vagrant or Docker):

- `uv run python -m pytest -q`: **99 passed**. The suite has grown since the 27-test
  result above, which is kept as the 2026-10-26 record.
- `uv run python scripts/demo.py`: all gates passed, 4 schema-validated JSON reports.
- `uv run python scripts/update_progress.py --check`: README sprint bars are current.

The "Still unverified" list above is unchanged. See [runbook.md](runbook.md).

## Update 2026-11-06 — Sprint 1 CI, approval tests and live checklist

Sprint 1 work by Dhia Eddine LAGHROUR on branch `dhya/sprint1-ci-and-tests`.
Deployment remains blocked; no `plan.md` checkpoint is checked by this change.

### Mocked / synthetic / local results

Environment: Arch Linux, Python 3.14.9, isolated `.venv` with the pinned dependencies
(`mcp==2.3.0`, `jsonschema==4.26.0`, `pytest==9.1.1`, `PyYAML==6.0.3`).

| Check | Command | Result | Tag |
|---|---|---|---|
| Test suite (in-process/subprocess MCP, synthetic demo) | `python -m pytest -q` | **142 passed, 400 skipped** | `VERIFIED-LOCAL` |
| JSON/YAML artifact checks | `python scripts/check_artifacts.py` | "All JSON/YAML artifacts passed." | `VERIFIED-LOCAL` |
| Sprint progress bars | `python scripts/update_progress.py --check` | "README sprint bars are current." | `VERIFIED-LOCAL` |
| Whitespace errors | `git diff --check` | clean | `VERIFIED-LOCAL` |

The 400 skips are the `dpkg --compare-versions` cross-checks in
`tests/test_debversion_dpkg.py`; `dpkg` is unavailable on this Arch machine. The Ubuntu
CI runner executes them (see CI results below).

### CI results

| Check | Result | Tag |
|---|---|---|
| `.github/workflows/ci.yml` (pytest, artifact checks, progress check) | Success for commit `f9a76b8` — [run 42249355848](https://github.com/simou-blh/patch-management-agent/actions/runs/42249355848) | `VERIFIED-CI` |

`VERIFIED-CI` means the workflow ran on GitHub for commit `f9a76b8` and the linked
run concluded successfully. This documentation-only follow-up does not change any
checked artifact.

### Live results

| Check | Command | Result | Tag |
|---|---|---|---|
| SSH login to vm-01..vm-03 | `python scripts/check_env.py --live` | Not run; lab not up | `PENDING-LIVE` |
| osquery Debian 12 on all hosts | `python scripts/check_env.py --live` | Not run | `PENDING-LIVE` |
| Semaphore ping/auth | `SEMAPHORE_URL=... python scripts/check_env.py --live` | Not run | `PENDING-LIVE` |
| Read-only inspection job | Semaphore UI + agreed template IDs | Not configured (S1.2d) | `PENDING-LIVE` |

Semaphore auth is skipped, not failed, when `SEMAPHORE_API_TOKEN` is unset. The token
stays in the operator environment; it is never printed, stored in the repository or
passed as a tool argument.

### Freshness blocker

Freshness and completeness rejection is not implemented or tested: the v1 contract
validates structure only and deliberately accepts old collections and failed hosts as
diagnostics. Max-age/completeness rules and the operator-owned collector belong to
S1.2b/S1.3; until they are merged, no collected data can authorize a patch plan and
deployment stays blocked. `tests/test_collector_contract.py` only proves that a
partial-host collection is valid diagnostics but cannot be used as approval evidence.

### Progress

No checkpoint changed. S1.2a remains the only checked Sprint 1 item; this section records
verification only and does not modify `plan.md` or the README progress bars.

## Update 2026-11-07 — Evidence import and approval integration

Verified on Windows with the repository's Python 3.12 virtual environment:

- `python -m pytest -q`: **204 passed, 400 skipped**. Skips require Linux `dpkg`;
  no dependency versions were changed or downloaded.
- `python scripts/check_artifacts.py`: passed.
- `python scripts/update_progress.py --check`: passed; no new checkpoint is checked
  for this unmerged work.
- The suite exercises the operator import CLI and actual approval MCP subprocess,
  as well as the isolated synthetic demo. The demo now imports contract-v1 evidence
  before submitting plans; it still starts no VM, Ansible or Semaphore jobs.

Import/submission reject stale/future evidence, failed/missing or unrequested hosts,
legacy evidence maps and missing operator age policy. Tests also cover candidate
architecture isolation, concurrent import locking, older-result regression and an
interrupted atomic replacement preserving the previous collection.

The live producer/export and trusted Semaphore transport are still pending. The
existing inspection playbook does not emit v1 yet. An operator-owned import path
does not authenticate a file's provenance; only import actual trusted observations.
The team must agree the age limit before configuring the importer/MCP. Existing
SQLite plans remain intact, legacy evidence needs explicit archival/recollection,
and deployment remains blocked even after approval.

## Update 2026-11-13 — Re-check at main 4a9fd91

Re-checked on Windows at `main` commit `4a9fd91` (merge of PR #11 and the playbooks
branch). `uv sync` resolved 38 packages and updated 6, because `uv.lock` is not in Git.
Deployment remains blocked; no `plan.md` checkpoint is changed by this note.

| Check | Command | Result | Tag |
|---|---|---|---|
| Test suite | `uv run python -m pytest -q` | **344 passed, 400 skipped** (28.66 s) | `VERIFIED-LOCAL` |
| JSON/YAML artifact checks | `uv run python scripts/check_artifacts.py` | "All JSON/YAML artifacts passed." | `VERIFIED-LOCAL` |
| Sprint progress bars | `uv run python scripts/update_progress.py --check` | "README sprint bars are current." | `VERIFIED-LOCAL` |
| Synthetic demo | `uv run python scripts/demo.py` | All gates PASS, 4 schema-validated JSON reports | `VERIFIED-LOCAL` |

The 400 skips are the `dpkg --compare-versions` cross-checks, which need Linux `dpkg`.
The demo prints expected rejection messages on stderr (unknown host, unavailable
version); PowerShell may show them as `NativeCommandError`. The run still ends with
`Demo passed`. CI for this commit was not re-checked here.

Live checks (SSH/osquery on the three VMs, Semaphore, canary patching, rollout,
recovery) were not run and remain `PENDING-LIVE`.

## Update 2026-11-15 (collector verification)

Re-checked on Windows at `main` commit `c7ba285` with the repository's Python 3.12
virtual environment. This records the S1.3 verification for the merged collector
(PR #11). No live data is included and deployment stays blocked.

| Check | Command | Result | Tag |
|---|---|---|---|
| Test suite | `python -m pytest -q` | **427 passed, 400 skipped** (62 s) | `VERIFIED-LOCAL` |
| JSON/YAML artifact checks | `python scripts/check_artifacts.py` | "All JSON/YAML artifacts passed." | `VERIFIED-LOCAL` |
| Sprint progress bars | `python scripts/update_progress.py --check` | "README sprint bars are current." | `VERIFIED-LOCAL` |
| Whitespace errors | `git diff --check` | clean | `VERIFIED-LOCAL` |

The 400 skips are the `dpkg --compare-versions` cross-checks, which need Linux `dpkg`;
the Ubuntu CI runner executes them.

The operator import path rejects stale, future-dated, incomplete and failed-host
collections, legacy evidence maps, unrequested or unknown hosts, duplicate candidate
versions and cross-architecture approvals, and blocks a missing or invalid
`PATCH_AGENT_EVIDENCE_MAX_AGE_SECONDS`. Publication is locked, private and atomic, and
an older collection cannot replace a newer one. `submit_plan` applies the same
readiness checks before an approval is stored, so an approval cannot exist for evidence
that would be rejected at submission. `tests/test_collector.py`,
`tests/test_evidence_readiness.py` and `tests/test_collector_contract.py` cover these
paths; the synthetic demo imports contract-v1 evidence before submitting plans.

Correcting the 2026-11-07 note: `playbooks/inspect.yml` and
`playbooks/library/inspect_packages.py` now emit the contract-v1 envelope, covered by
`tests/test_inspect.py`. What is still pending is the live export from a Semaphore-run
inspection (S1.2d/S1.5c) and the team's age-policy value (S1.2b), so no collected data
is live evidence yet.

## Update 2026-11-22 (advisory and assessment contract verification)

Re-checked on Ubuntu 22.04 (WSL2) at `main` commit `83d5881` with a uv-managed Python
3.15.2 environment. This records the S1.4b and S1.4c verification for the merged
advisory-cache and assessment-result contracts (PR #7). No live data is included and
deployment stays blocked.

| Check | Command | Result | Tag |
|---|---|---|---|
| Test suite | `uv run python -m pytest -q` | **827 passed** (7 s) | `VERIFIED-LOCAL` |
| Contract and version tests | `uv run python -m pytest tests/test_assessment.py tests/test_debversion.py tests/test_debversion_dpkg.py -q -rs` | **515 passed, none skipped** | `VERIFIED-LOCAL` |
| JSON/YAML artifact checks | `uv run python scripts/check_artifacts.py` | "All JSON/YAML artifacts passed." | `VERIFIED-LOCAL` |
| Sprint progress bars | `uv run python scripts/update_progress.py --check` | "README sprint bars are current." | `VERIFIED-LOCAL` |
| Whitespace errors | `git diff --check` | clean | `VERIFIED-LOCAL` |

Unlike the Windows run recorded above, this run had Linux `dpkg` (1.21.1), so the 400
`dpkg --compare-versions` cross-checks executed instead of being skipped.

The advisory-cache validator rejects unknown fields, a `resolved` advisory without a
fixed version, an `open` or `undetermined` one with a fixed version, unparseable fixed
versions, duplicate advisory ids, impossible timestamps, and source URIs with
credentials, a query or a fragment. The assessment validator rejects findings whose
reason contradicts their status or the Debian ordering of the source version, results
whose status does not follow their findings, unparseable versions without a
`version_invalid` finding, patch decisions that do not resolve every affected finding or
that sit beside an uncertain finding, and records assessed before their inputs. Versions
are compared on the source package version, and inputs are bound by digests that reuse
`approval.canonical`. `tests/test_assessment.py` covers these paths with synthetic
fixtures in `tests/fixtures/assessment`.

Not yet done: the contracts are not read by `submit_plan` or any tool, the evidence digest
in the example is illustrative, and deriving `priority` from advisory urgency is left to
Sprint 2 (S2.2). The vulnerable-package fixture specification (S1.4d) is still pending, so
S1.4 itself stays unchecked.

## Update 2026-11-26 (S1.2c inspection playbook verification)

Re-checked on Windows at `raouf` branch (commit `f4e09ea` on top of merged playbook work
including commit `8af0e9d`). This records local verification for S1.2c: the fixed inspection
playbook emits the agreed versioned package/candidate/source/origin/timestamp/error fields,
with output validation tests. No live Semaphore job or live VM run is included here; S1.2d
covers the read-only inspection/verification template mapping and successful inspection job
demonstration. Deployment remains blocked.

| Check | Command | Result | Tag |
|---|---|---|---|
| Inspection and evidence contract tests | `uv run --no-sync python -m pytest tests/test_inspect.py tests/test_evidence.py -q` | **61 passed** | `VERIFIED-LOCAL` |

Observed in code/tests:
- `playbooks/inspect.yml` collects structured evidence via `inspect_packages`, normalizes
  per-host records, assembles a `schema_version: 1` fleet envelope with `collected_at`,
  `targets`, and `hosts`, and emits unreachable hosts as explicit `status: error` records.
- `playbooks/library/inspect_packages.py` runs only read-only `dpkg-query` and
  `apt-cache policy`, emits architecture-qualified package keys, installed/source mapping,
  candidate versions with merged repository origins, UTC timestamps, and sanitized error
  records.
- `tests/test_inspect.py` validates parsing, architecture filtering, origin normalization,
  unsupported-origin handling, contract-valid ok/error host records, and that the playbook
  emits v1 evidence without mutating hosts.

Not yet done: S1.2b producer/consumer agreement record, S1.2d read-only template mapping
and successful Semaphore inspection job demonstration, and live three-host evidence export.

## Update 2026-11-27 (live lab runs for Abderaouf's playbooks)

Live runs against vm-01/vm-02/vm-03 (Debian 12) from the Windows machine: playbooks run
through the local Semaphore (`inspect`, `verify` templates) and from a WSL Ansible
controller (ansible-core 2.22) for scenarios that need approved-plan variables. SSH uses
strict host-key checking against a `known_hosts` whose fingerprints were compared with each
VM console. Raw logs stay outside Git; results below are summaries. All emitted records
passed their contract validators (`patch_agent/{preflight,patch,verify,recover}.py`).
Tagged `VERIFIED-LIVE`.

Lab fixture: a refreshed package index showed a real pending security update. openssh
`1:9.2p1-2+deb12u7` (installed) -> `1:9.2p1-2+deb12u10`; the update also requires libssl3
and openssl `3.0.17-1~deb12u3` -> `3.0.22-1~deb12u2`. The installed libssl3/openssl version
is no longer published, so the approved rollback scope is the three openssh packages
(libraries only move forward). VM snapshots `baseline-before-fixture` allow a reset.

| Sprint | Scenario | Host(s) | Result |
|---|---|---|---|
| S1 | Semaphore `inspect` template; export imported by the collector | all | success, `ok=6/2/2`, evidence published; wrong targets and stale evidence rejected |
| S2 | Preflight with config backup and cached previous openssh `.deb` files | vm-01/02/03 | `ready`; backup and 3 artifacts `verified` |
| S2 | Approved target not offered (`deb12u99`) | vm-02 | `not_ready`, blocking `candidates`; gate stopped |
| S3 | Canary: preflight -> patch (deployment unblocked) -> verify | vm-01 | 5 packages applied, ssh restarted after install, verify 5/5 pass, TCP health pass |
| S3 | Plan omits libssl3/openssl (APT would expand scope) | vm-02 | patch refused with `scope_expansion`; no package changed |
| S4 | Injected verify failure (plan expects `deb12u9`) | vm-02 | verify failed -> recovery on vm-02 only: openssh restored to `deb12u7` in one APT transaction, `sshd_config` restored, follow-up verify 3/3 pass |
| S4 | Stop after failure | vm-03 | all 357 packages identical to the pre-rollout evidence |
| S4 | Sequential success: vm-02 then vm-03 | vm-02, vm-03 | each preflight `ready`, patch applied, verify 5/5 pass |

Code changes found necessary by these runs: patch simulates APT first and refuses changes
outside the approved packages/versions or any removal; recovery restores previous versions
in one bounded transaction; preflight caches only the approved rollback scope
(`preflight_cache_packages`); patch reports `changed` when it applied packages.

Not yet done: the rollout coordinator itself is Baha's (the sequence above was driven by the
operator host by host); Semaphore templates still run the playbooks committed on `main`,
which do not include these changes until they are merged.

## Update 2026-11-27 (live failure scenarios)

Second live pass on the same lab, focused on failure handling. Tagged `VERIFIED-LIVE`;
every emitted record passed its contract validator.

| Scenario | Host(s) | Result |
|---|---|---|
| All hosts powered off | all | every host gets an explicit `inspection_failed` record; verify/recover gates stop |
| One host down (vm-03) | all | vm-01/vm-02 report 357 packages, vm-03 an explicit error; verify stops at vm-03; collector rejects the evidence |
| dpkg lock held by another process | vm-01 | preflight `not_ready`, blocking `apt_locks` |
| Package unpacked but not configured | vm-02 | preflight blocks on `apt_health`; bounded repair (`apt-get install -f`) configures it; `dpkg --audit` clean; recovery reports no manual intervention |
| Local port 22 rejected (nft), version correct | vm-03 | verify fails on the TCP health check only; passes again once the rule is removed |
| Kernel package in an approved plan | vm-01 | patch refuses the plan |
| `--check` with deployment unblocked | vm-01 | every package `skipped`; openssh unchanged |

Bug found and fixed by the broken-package scenario: recovery decided manual intervention
from the `dpkg --audit` taken *before* its repair, so a successful repair was still
reported as manual. It now re-runs `dpkg --audit` after live recovery actions (result noted
in the repair detail) and flags manual intervention only for failures or issues that
remain. The recovery contract no longer rejects a successful repair without a package
restore; a manual-intervention record must instead show a failure, an error or
package-manager issues. The full happy-path scenario (23 checks) passed again afterwards,
and the Linux CI build passed with 841 tests.

## Update 2026-11-27 (Sprint 2 test batch on dhya/sprint2-3+review)

Review branch `dhya/sprint2-3+review` at merge `7e78843` integrates Abderaouf's
`origin/raouf` commits; his authorship is preserved. This section records only local
synthetic/contract checks. No live data is added, raw logs stay outside Git and
deployment remains blocked.

| Check | Command | Result | Tag |
|---|---|---|---|
| Full suite | `./.venv/bin/python -m pytest -q` | **452 passed, 400 skipped** | `VERIFIED-LOCAL` |
| JSON/YAML artifact checks | `python scripts/check_artifacts.py` | “All JSON/YAML artifacts passed.” | `VERIFIED-LOCAL` |
| Sprint progress bars | `python scripts/update_progress.py --check` | “README sprint bars are current.” | `VERIFIED-LOCAL` |
| Whitespace errors | `git diff --check` | clean | `VERIFIED-LOCAL` |
| GitHub Actions CI | `CI` workflow on Ubuntu 24.04 | Success for commit `44ac4f8` — [run 46041263367](https://github.com/simou-blh/patch-management-agent/actions/runs/46041263367); every step succeeded, including artifact, progress and test checks | `VERIFIED-CI` |

The 400 skips remain the `dpkg --compare-versions` cross-checks; the Ubuntu CI runner
executes them.

S1.5b is ticked in `plan.md` from already-merged work: PR #9, the recorded CI run and the
collector/readiness/partial-host tests. S2.5 is split into four unchecked substeps so its
remaining work can be reviewed separately.

S2.5a added four contract tests for Debian semantics: a revision suffix that does not
reach the fixed revision cannot be proposed (`test_revision_suffix_decides_the_source_comparison`),
tilde versions sort before the fix (`test_tilde_source_version_is_before_the_fix`), a
binary epoch does not override the source comparison
(`test_binary_epoch_does_not_override_the_source_comparison`) and epoch zero equals a
missing epoch (`test_epoch_zero_equals_a_missing_epoch_in_assessment`). Source mapping and
binary/source fixture tests were already present and were not duplicated.

S2.5b added scope-removal refusal and patch simulation/install timeout tests
(`tests/test_patch.py`). Dependency-expansion, invalid-policy and failed
backup/artifact coverage from the merged playbook work was audited and left intact.
A failed preflight still cannot block execution, because `submit_plan` does not consume
preflight evidence (S2.3, Wassim); no test pretends otherwise.

Sprint 3 groundwork added rejection of an unknown run ID (`tests/test_approval.py`) and
systemd health-check timeout and probe-failure paths (`tests/test_verify.py`). The
remaining Sprint 3 test work is blocked on real interfaces: changed template mapping and
duplicate runs need the execution facade (S3.1), and coordinator-level failure handling
and the extended report need S3.4. Live canary cases need lab access and Taha's run.

Not yet done: stale advisory-cache freshness and unavailable-fixed-version matching
(S2.2, Baha); the assessment-to-plan MCP integration (S2.5c); a real assessment (S2.5d);
live canary/recovery scenarios for this branch (S3.5). No checkpoint other than S1.5b is
ticked.

## Update 2026-11-27 (full-project branch)

Branch `dhya/full-project` adds the missing deterministic pipeline between the existing
contracts. Everything below is **synthetic/contract testing**; no live Semaphore task,
VM mutation or real advisory feed is included, and deployment remains blocked.

| Check | Command | Result | Tag |
|---|---|---|---|
| Full suite | `./.venv/bin/python -m pytest -q` | **504 passed, 400 skipped** | `VERIFIED-LOCAL` |
| JSON/YAML artifact checks | `python scripts/check_artifacts.py` | “All JSON/YAML artifacts passed.” | `VERIFIED-LOCAL` |
| Sprint progress bars | `python scripts/update_progress.py --check` | current | `VERIFIED-LOCAL` |
| Whitespace errors | `git diff --check` | clean | `VERIFIED-LOCAL` |
| CLI smoke test | `scripts/build_assessment.py` + `scripts/build_plan.py` | assessment written, plan hash printed, one patch decision | `VERIFIED-LOCAL` |

Added:

- `patch_agent/assessment_builder.py` — Debian source-version matching from evidence +
  advisory cache, producing validated `affected`/`fixed`/`uncertain`/
  `no_known_advisory` results and `patch`/`defer` decisions with exact versions
  (`tests/test_assessment_builder.py`, 11 tests).
- `patch_agent/planner.py` — assessment + evidence to a schema-valid plan, kernel patches
  converted to defers, evidence digest checked (`tests/test_planner.py`, 6 tests).
- `patch_agent/report.py` and an extended `schemas/report.schema.json` — terminal
  `blocked`/`succeeded`/`failed`/`partial`/`aborted` reports with job and recovery
  records (`tests/test_report.py`, 8 tests). The existing blocked report stays valid.
- `patch_agent/executor.py` — approval-bound facade with fixed logical-template mapping,
  duplicate-run blocking, revalidation before each stage, durable task/log records and
  per-host pending/running/succeeded/failed/skipped states that survive a reopened store
  (`tests/test_executor.py`, 10 tests). The transport is injected; no live Semaphore
  adapter is committed.
- `patch_agent/coordinator.py` — canary then sequential fleet, stop on first failure,
  recovery only on the affected host, fleet disabled by default
  (`tests/test_coordinator.py`, 7 tests).
- Approval gates: `validate_plan` and `submit_plan` consume operator-owned
  `assessment.json`/`preflight.json`; `PATCH_AGENT_REQUIRE_GATES=1` makes them mandatory.
  Assessment/evidence digest binding, exact proposed versions, preflight readiness and
  freshness are checked (`tests/test_plan_gates.py` 8 tests, `tests/test_mcp_gates.py`
  3 tests).
- `scripts/build_assessment.py`, `scripts/build_plan.py`, `README-FULL.md` and
  `docs/vulnerable-fixture.md`.

Not yet done: a live Semaphore transport adapter, a live runner for the coordinator, a
real advisory feed, a real assessment of lab evidence, and live canary/recovery through
the facade. Those remain Sprint 2/3/4 live gates; no synthetic result is presented as
live evidence.

## Update 2026-11-27 (teacher-platform agent contract)

The teacher Noyau contract is implemented as an independent FastAPI service under
`agent/`, with `agent.manifest.json`, `Dockerfile` and `requirements-agent.txt`. This is
local/contract testing; no Noyau instance, VM or Semaphore task is started here.

| Check | Command | Result | Tag |
|---|---|---|---|
| Full suite | `./.venv/bin/python -m pytest -q` | **522 passed, 400 skipped** | `VERIFIED-LOCAL` |
| Agent contract tests | `./.venv/bin/python -m pytest tests/agent -q` | **15 passed** | `VERIFIED-LOCAL` |
| Manifest schema | `tests/agent/test_submission.py` | valid manifest + flattened submission payload | `VERIFIED-LOCAL` |
| Docker image | `docker build -t patch-management-agent:test .` | build success; in-container `/health` returned the standard envelope | `VERIFIED-LOCAL` |
| Host port mapping | `curl` to the mapped port | blocked by the local Docker networking; the container health probe and in-container call passed | `NOT-VERIFIED` |
| JSON/YAML artifacts | `python scripts/check_artifacts.py` | pass | `VERIFIED-LOCAL` |

Implemented:

- `GET /health`, `POST /tenant/activate`, `POST /tenant/deactivate`,
  `GET /tenant/{tenant_id}/status`, `GET /config-schema`, and a safe
  `POST /exchange/notify` no-op.
- Standard `{status, data, error}` envelope on success and on HTTP/validation errors.
- Per-tenant hashed directories with evidence, advisories, assessment, preflight, plans
  and reports; deactivation removes the tenant directory and row.
- Tenant authentication from `X-Tenant-Id` + Bearer key; wrong tenant → 404, wrong key →
  403.
- Noyau webhook events: `patch_affected`, `patch_plan_ready`, `patch_preflight_blocked`,
  with severity mapping and failure tolerance.
- Business endpoints: evidence, advisories, assess, plans, preflight, status, and
  operator-only runs (disabled by default; 503 without a live runner).
- `scripts/submit_agent.py` maps the nested manifest to the Noyau’s flattened
  `AgentManifestSubmission`; `scripts/agent_smoke.py` checks the five mandatory routes.

Not yet done: a real Noyau integration run (certification/subscription), a live runner
adapter, and live lab evidence. The teacher reference kernel lives outside Git in
`Seba/`, which is ignored and never committed.

The core CI install already includes FastAPI/httpx/uvicorn (added with #39), so
`tests/agent/` runs there as well. The agent suite is verified locally with
`requirements-agent.txt` and by the Docker `/health` check.
## Update 2026-12-05 (Baha's Sprint 2 code: verification record)

Offline code merged since the 2026-11-27 records. Every result below is a local run on a
development machine (WSL2 Ubuntu, not a lab host). No `plan.md` checkpoint is ticked.

| Item | PR | Tests and checks |
|---|---|---|
| Advisory matching engine | #28 | 31 tests in `tests/test_matching.py`; 858 passed in the local suite at the time |
| Plan generator | #30 | 17 tests in `tests/test_plan_generator.py`, checked against the real plan schema |
| Canary-first rollout coordinator | #31 | 29 tests in `tests/test_rollout.py` with a fake executor and the real stage schemas |
| Fixture section 1 (public Debian data) | #32 | Docs only; versions and URLs checked against the Debian tracker and archives on 2026-11-30 |
| Candidate source from `apt-cache show` | #36 | 29 tests in `tests/test_inspect_sources.py`; 958 passed in the local suite. Real `apt-cache` output on the development machine: 627 packages, 1009 candidates, 1008 with a source |
| Advisory-cache converter | #37 | 29 tests in `tests/test_advisory_cache.py`; 987 passed in the local suite. Real tracker file (93 MB, saved 2026-11-29): 3842 source packages and 74424 advisories (resolved 62259, open 12035, undetermined 130); 0 adjusted, 0 skipped |

### Not verified

- No lab host has run the changed `inspect_packages.py`; candidate sources are untested in a
  Semaphore inspection job.
- No real assessment of lab evidence exists (S2.5d). The plan generator and the coordinator
  are not connected to `submit_plan`, MCP or Semaphore; the coordinator was only exercised
  with a fake executor, and it does not persist reports or handle timeouts.
- S2.2, S3.4, S4.1 and S1.4d stay unchecked: they need a recorded lab run (and, for S1.4d,
  the lab reset section). S1.2b still needs Abderaouf's and Meftah's confirmation.

## Update 2026-12-07 (noyau integration contract)

Verified the AGENT_INTEGRATION_CONTRACT v1.0 service (`main.py`, `agent.manifest.json`,
`Dockerfile`) consolidated from #39, together with the documentation refresh from #35 and
#38. All results below are local (Windows); none is live lab evidence. The root-level
scaffold recorded here is superseded later on the same day by the full `agent/` service
from `dhya/full-project` (see the 2026-11-27 teacher-platform entry above and the
integration entry below).

| Check | Command | Result | Tag |
|---|---|---|---|
| Full suite | `python -m pytest -q` | **595 passed, 400 skipped** (55 s) | `VERIFIED-LOCAL` |
| Agent contract tests | `python -m pytest tests/test_agent_contract.py -q` | **8 passed** | `VERIFIED-LOCAL` |
| JSON/YAML artifact checks | `python scripts/check_artifacts.py` | "All JSON/YAML artifacts passed." | `VERIFIED-LOCAL` |
| Sprint progress bars | `python scripts/update_progress.py --check` | "README sprint bars are current." | `VERIFIED-LOCAL` |
| Whitespace errors | `git diff --check` | clean | `VERIFIED-LOCAL` |

The service enforces the `{status, data, error}` envelope on success and on every error,
requires `X-Tenant-Id` on status/deactivate (missing header is a 400, a mismatch a 403),
stores the tenant key from a Bearer header, and skips the noyau webhook when no key is
stored while still recording the event locally. Contract tests cover the envelope, tenant
isolation, purge, status auth and both alert paths. The runtime dependencies in
`requirements.txt` are pinned to the versions CI installs.

Not verified: the Docker image build and runtime smoke test (the local Docker engine was
not running), and nothing ran on the lab. The scaffold's `agent.manifest.json` keeps the
placeholder `team_name`; the `agent/` service uses `IDK`.
Set the container `base_url` when the service is cloned into the platform repository. The 400 skips are the Linux-only `dpkg --compare-versions`
cross-checks. No `plan.md` checkpoint is ticked and deployment remains blocked.

## Update 2026-12-07 (full-project integration)

Merged `dhya/full-project` into `main`: assessment/plan pipeline (`assessment_builder.py`,
`planner.py`), approval gates on operator-owned assessment/preflight files, execution
facade (`executor.py`) with durable runs/jobs/host states, extended report contract,
canary/fleet coordinator, and the teacher-platform `agent/` service. The root-level
noyau scaffold from #39/#40 was retired; `agent/` is the single canonical service.

Verified locally (Windows, fastapi/httpx installed at the CI-pinned versions). No live
lab, Semaphore task or Noyau run is claimed here.

| Check | Command | Result | Tag |
|---|---|---|---|
| Full suite | `python -m pytest -q` | **657 passed, 400 skipped** (60 s) | `VERIFIED-LOCAL` |
| Agent suite | `python -m pytest tests/agent -q` | **15 passed** | `VERIFIED-LOCAL` |
| JSON/YAML artifacts (incl. agent manifest schema and Dockerfile rules) | `python scripts/check_artifacts.py` | "All JSON/YAML artifacts passed." | `VERIFIED-LOCAL` |
| Sprint progress bars | `python scripts/update_progress.py` then `--check` | regenerated: S1 60%, S2 75%, S3 80%, S4 40% | `VERIFIED-LOCAL` |
| Whitespace errors | `git diff --check` | clean | `VERIFIED-LOCAL` |
| Docker image build/runtime | not re-run here (local engine unavailable) | `NOT-VERIFIED` |

Not verified: Docker build/runtime in this session (Dhia's 2026-11-27 record documents a
successful build and in-container `/health`). Open items: converge the duplicate
assessment/plan/rollout modules (MCP path vs agent path), rebase Taha's #34 onto
`executor.py` and the extended report schema, and the live Semaphore/Noyau runs required
by S3.5, S4.4 and S4.5. The S3.1 tick relies on the injected transport; no live Semaphore
adapter is committed.

## Update 2026-12-08 (local checks and Docker smoke)

Local verification on Linux at `main` `d313e14` plus the newly added operator-only
Semaphore transport. No live lab, Semaphore task or Noyau run is claimed; no `plan.md`
checkpoint is ticked.

| Check | Command | Result | Tag |
|---|---|---|---|
| Full suite | `uv run --no-sync python -m pytest -q` | **693 passed, 400 skipped** (8 s; 657 before the new transport tests) | `VERIFIED-LOCAL` |
| New transport/runner tests | `python -m pytest tests/test_semaphore_transport.py -q` | **36 passed** (fake HTTP opener and fake facade; no network): transport, runner, a full canary/fleet coordinator run, `ExecutionFacade` start/refresh/blocked-mutation through the transport, and the operator CLI happy path plus its approval refusal | `VERIFIED-LOCAL` |
| JSON/YAML artifacts | `python scripts/check_artifacts.py` | "All JSON/YAML artifacts passed." | `VERIFIED-LOCAL` |
| Sprint progress bars | `python scripts/update_progress.py --check` | "README sprint bars are current." | `VERIFIED-LOCAL` |
| Whitespace errors | `git diff --check` | clean | `VERIFIED-LOCAL` |

Docker (local engine, `main` `d313e14`):

| Check | Command | Result | Tag |
|---|---|---|---|
| Image build | `docker build -t patch-management-agent:main .` | success | `VERIFIED-LOCAL` |
| No secrets in the image | `docker run --rm --entrypoint sh <image> -c 'ls -a /app; find /app -maxdepth 2 -name ".env*" ...'` | `/app` holds only `agent`, `agent.manifest.json`, `lab`, `patch_agent`, `policies`, `requirements-agent.txt`, `schemas`; no `.env`, `data/` or `agent-data/` | `VERIFIED-LOCAL` |
| Host-port mapping and health | `docker run -d -p 127.0.0.1:9000:9000 <image>`; `curl http://127.0.0.1:9000/health` | envelope `status=ok`, `version=1.0.0`, `execution_enabled=false` | `VERIFIED-LOCAL` |
| Five-endpoint contract | `python scripts/agent_smoke.py --url http://127.0.0.1:9000 ...` | health, config-schema, activate, status `running`, exchange/notify and deactivate (`data_purged=true`) all passed | `VERIFIED-LOCAL` |

Code added in this change: `patch_agent/semaphore_transport.py` — an operator-only
Semaphore HTTP transport for `ExecutionFacade` (`POST /api/project/{id}/tasks`, task
status/output, ANSI-stripped v1-envelope extraction keyed by the playbook markers
`fleet_preflight`/`host_patch`/`host_verify`/`host_recover`) plus `FacadeRunner`, which
binds it to the canary/fleet coordinator with arguments derived only from the stored
plan, published evidence and operator environment. The module also provides the operator
entry point `python -m patch_agent.semaphore_transport RUN_ID --expected-hash HASH
[--allow-mutation] [--allow-fleet]`, which requires an already-approved plan at exactly
that hash, reads credentials from `SEMAPHORE_API_TOKEN` or `SEMAPHORE_ADMIN_PASSWORD`,
keeps mutation and fleet rollout off unless the matching flags are passed, writes the
report under `PATCH_AGENT_DATA_DIR`, and prints no secret material. Offline tests cover
request shaping, status mapping, envelope extraction, approval-gate refusal, failed
tasks, timeouts and the CLI. **Not verified:** any live Semaphore call, the live
`environment`/`limit` task fields and the real playbook-variable contract. Live task
creation remains part of S3.5/S4.4/S4.5.

Documentation refreshed in this change: runbook blockers #1, #3, #4, #6, #7 and #11–#13;
`semaphore/ids.json` policy wording (committed, runtime IDs only, never model-supplied);
open questions Q1–Q4 and Q6–Q8 marked resolved/deferred with owners; AGENT_DELIVERY CI
coverage, branch and Docker wording aligned with `agent/` and `requirements-agent.txt`.

## Update 2026-12-09 (ultimate merge verification)

Verified the merge of PR #45 (content of #44 and #43) on `main` `a12dfb7`, locally on
Windows. This is a code/offline verification only; no live Semaphore, Noyau or lab run is
claimed and no `plan.md` checkpoint is ticked.

| Check | Command | Result | Tag |
|---|---|---|---|
| Full suite | `python -m pytest -q` | **707 passed, 400 skipped** (123 s) | `VERIFIED-LOCAL` |
| JSON/YAML artifacts | `python scripts/check_artifacts.py` | "All JSON/YAML artifacts passed." | `VERIFIED-LOCAL` |
| Sprint progress bars | `python scripts/update_progress.py --check` | "README sprint bars are current." | `VERIFIED-LOCAL` |
| Whitespace errors | `git diff --check` | clean | `VERIFIED-LOCAL` |
| CI | GitHub Actions on `a12dfb7` | CI #122 success | `VERIFIED-CI` |

The merge adds the operator-only Semaphore transport (`patch_agent/semaphore_transport.py`),
the rollout-path executor and automated evidence harvest (`patch_agent/semaphore_executor.py`,
`patch_agent/auto_evidence.py`), and the corrected operator template IDs. Docker build,
image-content and five-endpoint smoke results are recorded in the 2026-12-08 entry and were
not re-run here. Live task creation and the real playbook-variable contract remain
unverified; [execution-path.md](execution-path.md) records the canonical path decision and
the live runs still required.

## Update 2026-12-09 (Docker stand-in lab: fixture, Semaphore, canary and recovery)

The lab described here is a **Docker stand-in**, not the VirtualBox VMs: three Debian 12
containers named vm-01..vm-03 with SSH, driven by an Ansible controller container, plus a
local Semaphore v2.19.17 (project 1, templates inspect=1/preflight=2/patch=3/verify=4/recover=5)
cloning a local bare mirror of this repository. Raw task logs stay outside Git.

| Check | Command / task | Result | Tag |
|---|---|---|---|
| Fixture | OpenSSH downgraded to `1:9.2p1-2+deb12u7` and `libzstd1` to `1.5.4+dfsg2-5`; fixed candidates offered | Installed/candidate split confirmed on all three hosts | `VERIFIED-LAB` |
| Semaphore inspect | Template 1, task #8 | success, contract-v1 envelope for all three hosts | `VERIFIED-LAB` |
| Collector | `python -m patch_agent.collector` on the exported envelope | `data/evidence.json` published; stale/wrong-target rejection unchanged | `VERIFIED-LAB` |
| Advisory cache | `scripts/build_advisory_cache.py` | 94.5 MB Debian tracker; 3742 source packages | `VERIFIED-LAB` |
| Assessment and plan | `scripts/build_assessment.py`, `scripts/build_plan.py` | affected=243, fixed=102, no_known_advisory=108, uncertain=3; plan patches `libzstd1` on 3 hosts; hash `441f6236…` | `VERIFIED-LAB` |
| Approval | `python -m patch_agent.operator approve` | decision `approved` at the reviewed hash | `VERIFIED-LAB` |
| Preflight | `playbooks/preflight.yml` with backup and artifact caching | `ready` on all three hosts, backup and artifact `verified` | `VERIFIED-LAB` |
| Canary patch/verify | vm-01 only, `deployment_unblocked=true` | `libzstd1` applied `1.5.4+dfsg2-5` → `+deb12u1`, verify pass | `VERIFIED-LAB` |
| Failure and recovery | vm-02 verify fails on the wrong expected version, then recovery | package restored in one transaction, `sshd_config` restored from the backup, follow-up verify passes, `manual_intervention=false` | `VERIFIED-LAB` |
| Fleet | vm-02 then vm-03 patch/verify | both applied and verified; vm-03 was untouched during the earlier failure | `VERIFIED-LAB` |
| Facade transport | `python -m patch_agent.semaphore_transport lab-2026-12-09e --allow-mutation` | canary preflight/patch/verify succeeded as Semaphore tasks 21/22/23; report `partial` (fleet disabled) | `VERIFIED-LAB` |
| Report/log audit | `python -m patch_agent.report_audit` on report + task logs | **found a real mismatch**: Semaphore ignores the API `limit` (upstream issue #3029), so each task ran on every host and the envelope came from the last one | `VERIFIED-LAB` |
| Stage variable shapes | transport fix commit `6589561` | patch/verify/recover now send `action/expected_installed/target_version/architecture` and version-keyed candidates; 36 transport tests pass | `VERIFIED-LOCAL` |

Not verified: the VirtualBox lab, signed osquery installation, real Noyau integration, and
per-host isolation through the Semaphore API until the upstream `limit` bug is worked around
(host-specific inventories/templates are the candidate fix). The facade still blocks a
duplicate run (`run already exists`). Deployment and fleet execution remain blocked by
default.

## Update 2026-12-09 (facade fleet, per-host isolation and delivery)

Continues the Docker stand-in lab record. The upstream Semaphore API ignores the task
`limit` field (semaphoreui/semaphore#3029), so per-host isolation now uses one inventory
and one template per host: 3 inventories, 15 templates. `TemplateMap` accepts host maps
(`{"preflight": {"vm-01": 10, ...}}`), and the facade resolves `(stage, host)`; 47
executor/transport tests pass.

| Check | Result | Tag |
|---|---|---|
| Full fleet through the facade (`lab-2026-12-09f`, tasks 24–32) | `succeeded`; 9 executed jobs, each on its own host inventory | `VERIFIED-LAB` |
| Report/log audit, full report | `report lab-2026-12-09f: 9 executed job(s) backed by their logs` | `VERIFIED-LAB` |
| Canary-only report (`lab-2026-12-09g`, tasks 33–35) | `partial`; explicit skipped vm-02/vm-03; audit passes | `VERIFIED-LAB` |
| Failure stop (`lab-2026-12-09h`, vm-02 offline) | `partial`: vm-02 preflight failed, vm-03 untouched (`libzstd1` still `1.5.4+dfsg2-5`) | `VERIFIED-LAB` |
| Rejected approval | transport refused: plan must be approved at the expected hash | `VERIFIED-LAB` |
| Changed hash | transport refused with the same gate | `VERIFIED-LAB` |
| Interrupted / duplicate run | transport killed mid-run; rerun refused: `run already exists: lab-2026-12-09k` | `VERIFIED-LAB` |
| Recovery evidence | failed verification restored package and `sshd_config`; follow-up verify passed, `manual_intervention=false` | `VERIFIED-LAB` |
| Demo | `python scripts/demo.py` | `Demo passed`; 4 schema-validated reports | `VERIFIED-LOCAL` |
| Release | `v1.1.0` tag on the delivery commit | `VERIFIED-LOCAL` |

Not verified: the VirtualBox lab, signed osquery, real Noyau certification. Sprints 2 and 3
are complete; Sprint 4 completion is recorded here; Sprint 1 still needs signed osquery,
the four S1.2b signatures, the S1.2d mapping confirmation and the S1.5d team walkthrough.

## Update 2026-12-09 (Sprint 1 stand-in acceptance)

| Check | Result | Tag |
|---|---|---|
| osquery bootstrap with pinned SHA-256 `8ae0416d…` | installed and `osqueryi` reports Debian 12 on vm-01..03 | `VERIFIED-LAB` |
| Baselines | `docker commit` snapshots `patchlab-vm-01-baseline` … `-03-baseline` | `VERIFIED-LAB` |
| Read-only Semaphore job | `inspect` task #8 success, all hosts | `VERIFIED-LAB` |
| Sprint 1 walkthrough | `scripts/demo.py`: unapproved and approved deployments blocked; report artifacts valid | `VERIFIED-LOCAL` |
| Mapping transcript | [sprint1-template-mapping.md](sprint1-template-mapping.md) complete; runbook section 11 | `VERIFIED-LOCAL` |

Not verified: the VirtualBox lab and the real Noyau. S1.2b still needs the four owner
signatures; every other Sprint 1 checkpoint is evidenced.

## Update 2026-12-10 (Noyau end-to-end integration)

Verified against the teacher-provided Noyau v1 archive (FastAPI + PostgreSQL 16) running
locally, with our agent image built from this repository. This is the local Noyau, not the
teacher's live instance; details and commands are in [noyau-integration.md](noyau-integration.md).

| Check | Result | Tag |
|---|---|---|
| Noyau startup and admin login | OK, role `platform_admin` | `VERIFIED-NOYAU-LOCAL` |
| Agent image + `/health` | standard envelope, port 9000 | `VERIFIED-NOYAU-LOCAL` |
| Manifest submission via `scripts/submit_agent.py` | HTTP 200, agent `in_review` | `VERIFIED-NOYAU-LOCAL` |
| Admin certify + publish | OK, agent in catalogue | `VERIFIED-NOYAU-LOCAL` |
| Company signup + subscription | `active`; Noyau called `/tenant/activate` successfully | `VERIFIED-NOYAU-LOCAL` |
| Tenant status with Noyau key | `state: running` | `VERIFIED-NOYAU-LOCAL` |
| Webhook alert | `status: ok` with event id | `VERIFIED-NOYAU-LOCAL` |
| Cancel subscription | `Souscription annulée`; tenant directory purged; status rejected | `VERIFIED-NOYAU-LOCAL` |
| Raw manifest submission | HTTP 422 — the docs say raw, the code requires flattened fields; the adapter is required | `VERIFIED-NOYAU-LOCAL` |
| Duplicate submission | HTTP 400, slug already exists | `VERIFIED-NOYAU-LOCAL` |

The submission to the teacher's own Noyau remains a `POST /agents/submit` against their URL;
the command is in the guide.
