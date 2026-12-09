# Sprint 1 runbook

Operational companion to [SETUP.md](../SETUP.md). It does not repeat the full
installation steps; it records what was actually run, on which machine, and what is
still unverified. Requirements: [mvp.md](../mvp.md). Roadmap: [plan.md](../plan.md).

Deployment stays blocked for all of Sprint 1.

## 1. Status legend

| Tag | Meaning |
|---|---|
| `VERIFIED-LOCAL` | Run on a developer machine; output recorded below. No VMs, Docker or network lab needed. |
| `PENDING-LIVE` | Needs the real lab (VMs, SSH, osquery, Semaphore). Owned by the person named; do not treat as passing. |

Mocked/synthetic results and live results are recorded separately (see the
acceptance checklist in section 10).

## 2. Environments

| Role | Machine | Tooling |
|---|---|---|
| Docs, unit tests, synthetic demo | Windows native, no WSL/VirtualBox/Vagrant/Docker | Python (uv selects 3.13), uv, Git, OpenCode |
| Lab, SSH, osquery, Semaphore | Kali WSL2 control node + Windows VirtualBox/Vagrant | See [SETUP.md](../SETUP.md) sections 2-5 |

A machine without WSL or VirtualBox can still run everything tagged `VERIFIED-LOCAL`.
Do not install WSL, VirtualBox or Docker only to work on documentation.

## 3. Verified local commands (Windows PowerShell, repo root)

Re-checked 2026-12-08 on Linux at `main` `d313e14`: `python -m pytest -q` =>
**693 passed, 400 skipped** (657 before the Semaphore transport tests); `scripts/check_artifacts.py` and
`scripts/update_progress.py --check` pass; the Docker image builds, contains no
`.env`, maps `127.0.0.1:9000:9000`, answers `/health` and passes the five-endpoint
smoke test (see [validation.md](validation.md#update-2026-12-08-local-checks-and-docker-smoke)).
The 2026-11-27 results below are kept as recorded.

```powershell
uv sync
uv run python -m pytest -q
uv run python scripts/check_artifacts.py
uv run python scripts/update_progress.py --check
uv run python scripts/demo.py
```

| Command | Result | Tag |
|---|---|---|
| `uv sync` | 38 packages resolved; 6 updated because `uv.lock` is not in Git | `VERIFIED-LOCAL` |
| `uv run python -m pytest -q` | 427 passed, 400 skipped | `VERIFIED-LOCAL` |
| `uv run python scripts/check_artifacts.py` | "All JSON/YAML artifacts passed." | `VERIFIED-LOCAL` |
| `uv run python scripts/update_progress.py --check` | "README sprint bars are current." | `VERIFIED-LOCAL` |
| `uv run python scripts/demo.py` | All gates PASS, starting with the contract-v1 evidence import; 4 schema-validated JSON reports under `data/demo-*` | `VERIFIED-LOCAL` |

Notes:

- `uv sync` creates an untracked `uv.lock`. Reviewing and committing it belongs to
  the S1.1 owner; do not add it to unrelated PRs.
- The `uv` hardlink warning on some drives is harmless; set `UV_LINK_MODE=copy` to hide it.
- `scripts/check_env.sh` is bash and runs only in WSL.
- The 400 skipped tests are the `dpkg --compare-versions` cross-checks. They need
  Linux `dpkg`, so they are skipped on Windows and run in CI.

## 4. Expected noise in the synthetic demo

`scripts/demo.py` deliberately sends a request for an unknown host and an
unavailable package version. The MCP servers refuse them and print, for example,
`Tool 'query_fleet' failed: ... unknown inventory host` on stderr. PowerShell can
show this as a `NativeCommandError`. The matching lines in the demo output start
with `PASS`, and the run ends with `Demo passed`. This is the intended rejection,
not a failure.

The demo needs no LLM, downloads, Docker or VMs, and does not demonstrate live patching.

## 5. Environment variables and local settings

None of these values belong in Git or in model context.

| Name | Used by | Set by | Notes |
|---|---|---|---|
| `SEMAPHORE_ADMIN_PASSWORD` | `compose.yml`, service `semaphore` | Lab owner (Taha) | Required; Compose refuses to start without it. Lives in `.env`. |
| `SEMAPHORE_ACCESS_KEY_ENCRYPTION` | `compose.yml`, service `semaphore` | Lab owner (Taha) | Required; 32 random bytes, base64. Generate with the command in `.env.example`. |
| `SEMAPHORE_API_TOKEN` | `compose.yml`, profile `upstream` only | Lab owner (Taha) | Created in the Semaphore UI after first startup. Needed only to test the upstream MCP transport; never registered with OpenCode. |
| `PATCH_AGENT_DATA_DIR` | MCP servers and operator CLI | Operator | Moves the state/evidence directory away from `data/`. Never a tool argument. `scripts/demo.py` uses it for its `data/demo-*` folders. |
| `PATCH_AGENT_EVIDENCE_MAX_AGE_SECONDS` | Operator collector and `submit_plan` | Operator | Required positive integer. No default, and the model cannot choose it; import and plan submission are blocked without it. The team still has to agree the value (S1.2b). |
| `UV_LINK_MODE` | uv | Optional | `copy` hides the hardlink warning on cross-filesystem installs. |
| Model provider credentials | OpenCode `/connect` | Each developer | One provider only. Stored in OpenCode's local credential store, outside the repo. |

Other fixed local settings (committed, operator-owned, keep in sync):

- `lab/hosts.json` and `inventory.ini`: `vm-01` canary `192.168.56.11`, `vm-02` fleet
  `192.168.56.12`, `vm-03` fleet `192.168.56.13`, user `vagrant`, keys under
  `~/.ssh/patch-lab/`.
- `data/evidence.json`: written only by the operator collector
  (`python -m patch_agent.collector EXPORT.json --targets vm-01 vm-02 vm-03`) from a
  contract-v1 export; see [interfaces.md](interfaces.md).
- Semaphore UI `http://localhost:3000`; optional upstream MCP `http://localhost:8500/mcp`.

## 6. Owners and reviewers

From [plan.md](../plan.md). Each owner is paired with the reviewer shown, and PRs go
to `main` through a branch; no direct pushes.

| Owner | Sprint 1 expected result | Reviewer |
|---|---|---|
| Taha BELALOUI | Locked dependencies, three reachable Debian 12 VMs, signed osquery, Semaphore read-only job succeeds | Abderaouf |
| Abderaouf BECHICHE | Structured inspection results from all three hosts; fixed template mapping | Taha |
| Wassim MEFTAH | Collector writes trusted evidence accepted by plan validation; invalid evidence rejected | Baha |
| Baha GAHTAR | Assessment interfaces, tested Debian version helpers, package-fixture specification | Wassim |
| Dhia Eddine LAGHROUR | Passing foundation/collector CI; recorded environment-check results (mocked and live kept separate) | Ahmed |
| Ahmed BOULOUH | Tested runbook, owner/reviewer and interface decisions recorded, agreed sprint acceptance checklist, demo and fixture/reset drafts | Dhia |

## 7. Day-1 interface decisions

Status: **proposed, pending team confirmation.** These restate what the repository
and the sprint plan already imply. Each owner confirms or corrects their line in the
PR review; nothing here changes code.

| # | Decision | Source | Confirm with |
|---|---|---|---|
| 1 | Evidence format is the versioned contract v1 ([evidence-contract.md](evidence-contract.md), S1.2a merged). The operator importer and `submit_plan` consume it (PR #11); a Semaphore-run export is still pending. | plan.md S1.2 | Abderaouf, Wassim, Baha |
| 2 | The plan-validation input is a v1 export imported by the operator collector into `data/evidence.json` (PR #11). The legacy manual map is rejected; no silent migration or invented timestamps. | evidence-contract.md | Wassim |
| 3 | Inspection, preflight and verification templates are read-only; patch, verify and recover are simulate-only. Deployment_unblocked defaults to false. | plan.md section 1 | Abderaouf, Taha |
| 4 | Template IDs are agreed between Taha and Abderaouf and recorded in the operator-owned `semaphore/ids.json` (runtime IDs only, never secrets). Only operator-run processes read it; template IDs never come from the model, plan content or tool arguments. | plan.md S1.2d, SETUP.md | Taha, Abderaouf |
| 5 | Mocked/synthetic results and live results are recorded in separate places and never merged into one pass/fail claim. | Sprint 1 PDF (Dhia) | Dhia |
| 6 | A plan checkbox is ticked only after merged work plus an `Evidence:` reference. This runbook does not tick any. | AGENTS.md, plan.md section 5 | Whole team |
| 7 | Deployment requests stay blocked for every plan, including approved ones, for all of Sprint 1. | interfaces.md | Whole team |

## 8. Demo walkthrough (target script)

Steps follow the Demonstration section of [mvp.md](../mvp.md). Only the steps tagged
`VERIFIED-LOCAL` can be shown today, and they use synthetic data.

| # | Step | Tag | How / who |
|---|---|---|---|
| 1 | Three Debian VMs with controlled pending security updates | `PENDING-LIVE` | Taha (lab, Sprint 1-2); fixture spec from Baha |
| 2 | Collect inventory and advisory evidence | `PENDING-LIVE` | Inventory over SSH/osquery: Sprint 1 gate. Advisory matching: Sprint 2 (Baha) |
| 3 | Display the plan | `VERIFIED-LOCAL` (synthetic) | `demo.py` submits a plan and prints its pending state and SHA-256. Prioritization from real evidence is Sprint 2 |
| 4 | Reject a plan; show no deployment occurs | `VERIFIED-LOCAL` (synthetic) | `demo.py`: "Operator rejection ... no jobs started" |
| 5 | Approve a plan | `VERIFIED-LOCAL` (synthetic) | `demo.py`: operator CLI approves the exact hash; approved deployment is still blocked |
| 6 | Patch and verify the canary | `PENDING-LIVE` | Sprint 3 |
| 7 | Patch and verify vm-02 then vm-03 sequentially | `PENDING-LIVE` | Sprint 4 |
| 8 | Controlled failure scenario | `PENDING-LIVE` | Sprints 3-4 (Dhia injects, Abderaouf/Taha support) |
| 9 | Rollout stops, recovery runs | `PENDING-LIVE` | Sprints 3-4 |
| 10 | Inspect JSON report and Semaphore logs | `PENDING-LIVE` for the full report; blocked-request reports exist locally | Sprint 3-4 (Wassim, Ahmed) |

### 8.1 Show the verified part (steps 3-5)

```powershell
uv run python scripts/demo.py
Get-ChildItem data -Directory | Sort-Object LastWriteTime | Select-Object -Last 1
```

The second command finds the newest `data/demo-*` folder, which holds the readable,
schema-validated JSON reports. The demo output lines to point out, in order:

1. `Operator evidence import`: synthetic contract-v1 evidence is validated and published (not live evidence).
2. `Unknown host rejected`: queries are refused before SSH.
3. `Approval tool boundary`: the model has no approve/reject tool.
4. `Invalid version rejected`: a version missing from trusted candidates is refused.
5. `Plan submitted`: the plan is stored as pending with its SHA-256.
6. `Unapproved deployment blocked`, `Operator CLI approval`, `Approved deployment blocked`.
7. `Changed plan invalidates approval`, `Stale hash blocked`.
8. `Operator rejection`, then `Report artifacts: 4 schema-validated JSON reports`.

For a manual operator session against your own data directory (a plan must already be
submitted and the hash reviewed):

```powershell
uv run python -m patch_agent.operator show RUN_ID
uv run python -m patch_agent.operator approve RUN_ID --hash REVIEWED_SHA256
uv run python -m patch_agent.operator reject RUN_ID --hash REVIEWED_SHA256
```

Exact plan fields are defined in `schemas/plan.schema.json`. Sanitized plan examples
with patch/defer reasons are Sprint 2 documentation work and are not written yet.

### 8.2 Failure scenarios to demonstrate later (all `PENDING-LIVE`)

Expected results come from the acceptance criteria in [mvp.md](../mvp.md) and the
scenario table in [plan.md](../plan.md). None runs against a real lab yet.

| Scenario | Expected result |
|---|---|
| Missing or rejected approval | No deployment job starts |
| Changed approved plan | Blocked until renewed approval |
| One unreachable inventory host | Other hosts keep their evidence; the failed host is explicit |
| Failed canary preflight | Target unmodified; fleet untouched; reason reported |
| Canary install or health failure | Fleet untouched; recovery attempted and reported |
| Fleet host failure | No later host is patched |
| Recovery failure | Stops with diagnostics and an explicit manual-intervention status |
| Any terminal outcome | A JSON report is generated |

### 8.3 Fixture and reset requirements

- Three Debian 12 VMs from the pinned `bento/debian-12` box (version in `lab/Vagrantfile`),
  one CPU and 768 MB RAM each, created by Vagrant from Windows `C:\lab`.
- Snapshots: `clean` after first boot and `ready` after SSH and osquery work on all three.
  Restoring a snapshot discards every guest change made since it was taken.
- Demo packages: a small, pinned, vulnerable-package fixture whose fixed and previous
  versions remain obtainable (specified by Baha in Sprint 1, built by Taha in Sprint 2).
  Do not rely on whatever updates are pending on the day.
- Reset between scenarios: restore the snapshot, then re-run the read-only environment
  check. Record task IDs and outcomes for each scenario.
- Never use synthetic test versions as live evidence.

## 9. Open blockers

| # | Blocker | Owner | Notes |
|---|---|---|---|
| 1 | **Resolved:** live lab runs are recorded in [validation.md](validation.md) — the Semaphore `inspect` job and collector import, plus preflight/patch/verify/recover scenarios on 2026-11-27 (summaries only; raw logs stay outside Git). Remaining live gate: no live Semaphore run exercises the committed transport adapter yet. | Taha, Dhia | S1.1 stays open for the signed-osquery and snapshot evidence in #2. |
| 2 | Bootstrap with pinned SHA-256 is merged in [PR #8](https://github.com/simou-blh/patch-management-agent/pull/8); signed-package verification and real VM installation remain unverified. | Taha | Operator command: see [SETUP.md section 4](../SETUP.md#4-ssh-and-osquery). Required before accepting S1.1. |
| 3 | **Resolved:** transitive Python dependencies are locked in Git: `uv.lock` was committed (commit `4cd3a6a`, "Lock Python dependencies with uv"). | Taha | — |
| 4 | **Resolved for inspection:** `inspect.yml` emits contract v1 (S1.2c merged), and the 2026-11-27 Semaphore `inspect` run exported evidence the collector imported (wrong targets and stale evidence rejected). Trusted Semaphore transport for the mutating stages is unverified (adapter committed; no live run yet). | Abderaouf, Wassim, Taha | S1.5c (osquery inventory and trusted candidates) still needs its owner's live recording. |
| 5 | Import/submission enforce freshness and complete successful host results; the operator age limit and producer/consumer agreement still need team confirmation. | Wassim | Explicit policy is required (S1.2b); see [SETUP.md](../SETUP.md) for configuration and legacy-file handling. |
| 6 | Template IDs are recorded in `semaphore/ids.json` (committed; runtime IDs only, never secrets). `inspect` and `verify` templates ran live; `preflight`/`patch`/`recover` live scenarios ran from the WSL Ansible controller, not yet through their Semaphore templates. | Taha, Abderaouf | S1.2d: record the mapping and demonstrate the inspection/verification templates with the agreed output. |
| 7 | Debian helpers (PR #6), advisory/assessment contracts (PR #7), matching engine, plan generator, rollout coordinator and advisory-cache converter are merged; matching and the converter are verified against real tracker data (2026-12-05 record). The vulnerable-package fixture has only its public section 1 and no lab reset section. | Baha, Taha | S2.1 (fixture) and S2.5d (real assessment of lab evidence) remain. |
| 8 | Box availability: the pinned Bento version must still be downloadable when the lab is built, and its real size is unmeasured. | Taha | Check before downloading; see [download-budget.md](download-budget.md). |
| 9 | **Resolved:** verification results are dated and installed-tool notes identify the original machine. | Ahmed | [PR #5](https://github.com/simou-blh/patch-management-agent/pull/5) merged on 2026-11-04; the original validation record remains preserved. |
| 10 | `scripts/check_env.sh` is bash and only runs in WSL. `scripts/check_env.py` is the Python equivalent: by default it checks tools, and with `--live` it also checks Docker, Ansible, osquery, SSH and Semaphore. Whether `--live` passes on the lab machine is not recorded yet. | Dhia | Record live check results from the lab machine. |
| 11 | **Resolved:** live preflight is recorded (2026-11-27): ready hosts with backup and three verified artifacts, plus a blocked host (`not_ready`, blocking `candidates`). S2.4 is ticked with that evidence. | Abderaouf | — |
| 12 | **Resolved for the playbooks:** patch, verify and recovery ran live on 2026-11-27 (canary applied and verified 5/5, recovery restored and re-verified, scope expansion refused). Remaining: drive them through the execution facade and the committed Semaphore transport with the operator enabling mutation. | Abderaouf, Meftah | S3.5 remains the combined-control demonstration. |
| 13 | **Resolved for playbooks and sequence:** the operator-driven sequential success and stop/recovery records exist (2026-11-27) and the coordinator code enforces the same order and stop rules with tests (S4.1 ticked). Remaining: a coordinator-driven live rollout through the transport adapter. | Abderaouf, Baha, Dhia | S4.4/S4.5 live demonstration pending. |

## 10. Sprint 1 acceptance checklist

This checklist records what each Sprint 1 outcome needs and what evidence exists.
It does not tick [plan.md](../plan.md) items. A box there is ticked only after merged
work and a recorded `Evidence:` reference.

Completion gate (from the Sprint 1 plan): real inventory works on vm-01, vm-02 and
vm-03; Semaphore inspection produces trusted candidate evidence; CI passes;
deployment remains blocked.

| Item | Outcome | Mocked/synthetic evidence | Live evidence |
|---|---|---|---|
| S1.1 | Locked dependencies, three reachable VMs, signed osquery, snapshots, read-only Semaphore job | Not applicable | None yet |
| S1.2 | Agreed evidence format; fixed inspection emits it; template mapping and a successful inspection job | Contract v1 validator, fixtures and tests merged (S1.2a); `inspect.yml` v1 producer and parser/contract tests pass locally (S1.2c code) | None yet |
| S1.3 | Operator-owned collector; stale, incomplete and failed-host evidence rejected | Import/publication and approval readiness checks have synthetic coverage; live producer/transport integration remains pending | None yet |
| S1.4 | Advisory/assessment contracts, Debian version helpers with tests, vulnerable-package fixture spec | Version helpers and tests merged in PR #6 (S1.4a); contracts and vulnerable-package fixture remain pending | None yet |
| S1.5 | Passing CI, reviewed runbook and acceptance checklist, real inventory/candidate evidence for all three hosts | Runbook and dated validation/setup corrections merged in PRs #4/#5 (S1.5a). Recorded 2026-10-31: 99 local tests, synthetic demo and progress check passed. CI and interface confirmation remain pending. | None yet |

Local checks to repeat before any Sprint 1 PR (Windows PowerShell, repo root):

```powershell
uv run python -m pytest -q
uv run python scripts/update_progress.py --check
git diff --check
```

Live checks (`PENDING-LIVE`, run on the lab machine, results recorded separately):

- Windows `vagrant status`: three Debian machines running.
- WSL `ansible all -m ping`: three pongs with verified SSH host keys.
- osquery reports Debian 12 on all three machines.
- Semaphore answers; a read-only inspection template completes a task.
- OpenCode lists both local adapters and returns per-host read-only inventory.
- Approved and unapproved deployment requests both remain blocked.

## 11. Sanitized stand-in transcript (2026-12-09)

Commands actually run against the Docker stand-in lab (three Debian 12 containers
vm-01..03). Raw logs stay outside Git; details and results are in
[validation.md](validation.md#update-2026-12-09-sprint-1-stand-in-acceptance).

- Semaphore `inspect` template: task #8 success, recap `ok=6/2/2`, contract-v1 envelope for
  all three hosts; collector published `data/evidence.json`.
- Advisory cache from the Debian tracker, assessment and plan generation; operator
  approval at hash `441f6236…`.
- Preflight with configuration backup and cached rollback artifact: `ready` on all hosts.
- Canary patch/verify, a failed verification with successful bounded recovery
  (package and `sshd_config`), then fleet patch/verify.
- Facade fleet through Semaphore: tasks 24–32, report `succeeded`,
  `report_audit` matched every job to its task log; failure stop with vm-03 untouched;
  rejected, wrong-hash, duplicate and interrupted runs refused.
- `setup/osquery_bootstrap.yml`: pinned SHA-256 install, `osqueryi` Debian 12 verification
  on all hosts; snapshots `patchlab-vm-01-baseline` … `-03-baseline`.
- `python scripts/demo.py`: `Demo passed`, 4 schema-validated reports.
