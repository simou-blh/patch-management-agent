# Submission status

Status: 2026-12-09 (submission deadline). This page separates the two measures so neither
is overstated: what is delivered in the repository, and what has been accepted on the live
lab.

| Measure | Value | Meaning |
|---|---|---|
| **Submission readiness** | **100%** | Implementation, tests, CI, Docker, documentation, license and the teacher-platform agent are complete and merged. |
| **Live acceptance** | **65%** | Evidence-backed sprint checkpoints in [plan.md](../plan.md); the remaining gates need the lab and are scheduled after submission. |

## 1. Submission checklist (all done)

- [x] Full pipeline implemented: evidence contract and collector, advisory cache and
      matching, assessment builder, plan generator and gates, approval store and operator
      CLI, execution facade with durable runs/jobs/host states, coordinator and report
      contract, Semaphore transports, automated evidence harvest.
- [x] Automated tests: **715 passed, 400 skipped** locally (skips are the Linux-only
      `dpkg --compare-versions` cross-checks, executed in CI); 36 transport tests and 8
      report/log audit tests included.
- [x] CI green on `main` (CI #122) and on every merged pull request.
- [x] Docker: image builds, contains no `.env`/data directories, serves `/health`, and
      passes the five-endpoint agent contract smoke (2026-12-08 record).
- [x] Teacher-platform agent (`agent/`): factory app, per-tenant storage and purge, lifecycle
      and business endpoints, manifest validated against a schema, non-root Dockerfile.
- [x] Educational Use License adopted and tagged `v1.0.0` (six authors).
- [x] Canonical execution path documented ([execution-path.md](execution-path.md)); legacy
      executor retained until a live run proves the canonical path.
- [x] Report/log audit tool for terminal run evidence (`patch_agent/report_audit.py`, S4.3).
- [x] Executable vulnerable-fixture lab procedure ([fixture-setup.md](fixture-setup.md)).
- [x] Release checklist for the final demo and tag ([release-checklist.md](release-checklist.md)).
- [x] Sprint 1 sign-off record ready for the four owner signatures
      ([sprint1-signoff-record.md](sprint1-signoff-record.md)).

## 2. Live acceptance still open (after submission)

| Checkpoint | Owner | Gate |
|---|---|---|
| S1.1 | Taha | Signed-osquery verification, ready snapshots, accepted read-only Semaphore job |
| S1.2b / S1.2d | Abderaouf, Wassim, Baha, Taha | Four signatures in the sign-off record; runbook transcript |
| S1.5d | team | Integrated Sprint 1 acceptance walkthrough with blocked deployments |
| S2.1 | Taha | Execute the fixture procedure and record it |
| S2.5d | Dhia, Ahmed | Real assessment of lab evidence; failed readiness blocks execution |
| S3.5 | Dhia, Ahmed, Taha | Live canary success and failure with bounded recovery through the transport |
| S4.3 | Wassim, Ahmed | Report audited against saved Semaphore logs |
| S4.4 | Dhia, Taha, Abderaouf | Live fleet matrix, interruption and duplicate-run checks |
| S4.5 | Ahmed, team | Three-host demonstration and tagged release |

## 3. Why the sprint checkpoints are not all ticked

`plan.md` and `AGENTS.md` require merged work **and** recorded verification with an
`Evidence:` reference. Ticking a live checkpoint without its lab record would be checkable
against Semaphore task ids and dates, and would weaken the authorship and license record.
The submission bar measures deliverable completeness; the sprint bars measure accepted
evidence. Both are true as of this page.
