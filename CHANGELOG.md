# Changelog

All notable changes to this repository. Dates are the merge dates on `main`.

## Unreleased

### Added

- Operator-only Semaphore transport and facade runner (`patch_agent/semaphore_transport.py`)
  with the `--allow-mutation` / `--allow-fleet` operator gates, plus Docker build and
  five-endpoint smoke verification (PR #44).
- Rollout-path Semaphore executor, automated evidence harvest
  (`patch_agent/auto_evidence.py`), corrected operator template IDs, git-mirror and SSH/API
  trap documentation (PR #43).
- Report/log audit for terminal run evidence (`patch_agent/report_audit.py`, S4.3 tooling).
- Canonical execution-path decision (`docs/execution-path.md`).
- Executable vulnerable-fixture lab procedure (`docs/fixture-setup.md`).

### Changed

- Teacher-platform service is `agent/` (factory app, per-tenant storage, business
  endpoints, non-root Dockerfile); the root-level scaffold from #39/#40 was retired.
- `requirements-agent.txt` pinned to the versions CI installs.

### Fixed

- Candidate source mapping from `apt-cache show` (PR #36).
- Advisory-cache converter from the Debian tracker (PR #37).
- Runbook blocker table, `semaphore/ids.json` policy wording, and Docker verification
  records (PR #44).

## v1.0.0 — 2026-12-08

- Educational Use License adopted for the six authors (`LICENSE`); tagged `v1.0.0` as
  dated proof of authorship. Educational use is permitted, including hosting in the ESTIN
  Noyau; commercial exploitation requires the written permission of all six authors.
