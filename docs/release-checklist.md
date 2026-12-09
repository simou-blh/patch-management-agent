# Release checklist (S4.5)

Status: prepared, **not executable yet**. S4.5 requires the live records from S3.5 and
S4.4 first. This page is the operator script for the final demonstration and tag; do not
claim a release before every box is backed by a dated `validation.md` entry.

## 1. Preconditions (live gates)

- [ ] S3.5 recorded: real successful and failed canary with recovery, through the merged
      execution path (`docs/execution-path.md`).
- [ ] S4.4 recorded: success, rejection, changed approval, preflight/canary/fleet/recovery
      failures, interrupted and duplicate runs; observed versions prove untouched hosts.
- [ ] S4.3 recorded: a terminal report reconciled with its Semaphore task logs
      (`python -m patch_agent.report_audit REPORT.json --logs LOGDIR`).
- [ ] No checkpoint is ticked from synthetic results; deployment remains blocked unless the
      sprint gates pass together.

## 2. Final verification (repo root)

```bash
python -m pytest -q
python scripts/check_artifacts.py
python scripts/update_progress.py --check
git diff --check
```

Expected: the full suite passes (Linux-only `dpkg --compare-versions` tests may skip on
Windows), artifacts and progress bars are current, no whitespace errors. CI must be green
on the release commit.

## 3. Docker and platform smoke

```bash
docker build -t patch-management-agent:release .
docker run --rm --entrypoint sh patch-management-agent:release -c \
  'ls -a /app; find /app -maxdepth 2 -name ".env*" -print'
docker run -d --rm -p 127.0.0.1:9000:9000 --name pa-release patch-management-agent:release
curl --fail http://127.0.0.1:9000/health
python scripts/agent_smoke.py --url http://127.0.0.1:9000
docker rm -f pa-release
```

Expected: the image contains no `.env`, `data/` or `agent-data/`; `/health` returns the
standard envelope with `execution_enabled: false`; all five mandatory endpoints pass.

## 4. Three-host demonstration

1. Run `inspect` through Semaphore; harvest with `python -m patch_agent.auto_evidence`.
2. Assess, submit a plan, review the hash, approve with the operator CLI.
3. Run the canonical transport on the canary with `--allow-mutation`; save the report and
   its task logs.
4. Re-run with a failing scenario and confirm bounded recovery on that host only.
5. Run the fleet with `--allow-fleet`; confirm later hosts are untouched after a failure.
6. Audit the final report against the saved logs (S4.3 command above).

Record every scenario in `validation.md` with the report path, task ids and dates; raw logs
stay outside Git.

## 5. Tag the tested release

Only after sections 1–4 are recorded:

```bash
git switch main
git pull --ff-only
git tag -a v1.1.0 -m "Patch Management Agent v1.1.0: execution path and live-verified canary/fleet demo"
git push origin v1.1.0
```

`v1.0.0` remains the license/authorship tag; do not move it.

## 6. Teacher-platform delivery

- Clone the repository into the platform repository (never commit `Seba/` or the extracted
  kernel; both are ignored).
- Set `agent.manifest.json` `team_name` and the container `base_url` for the platform, and
  configure `NOYAU_URL` / `AGENT_OPERATOR_TOKEN` through the platform environment only.
- Run `scripts/submit_agent.py` against the platform manifest schema and keep
  `AGENT_EXECUTION_ENABLED=0` until the platform operator explicitly enables execution.

## 7. Do not

- Do not claim live evidence from synthetic tests, mocks or Docker smoke alone.
- Do not enable fleet execution or remove the legacy executor before the live coordinator
  run is recorded.
- Do not include credentials, SSH keys, raw task logs or machine-specific paths in Git.
