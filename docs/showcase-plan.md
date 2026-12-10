# Showcase plan: approaches and verification

Five ways to run and prove the project, ordered by realism. **Approach A is the primary
one to test now**; the others are fallbacks for time, machines, or debugging.

Common rule for every approach: `main` at `39c7918` or newer, clean `git status`, and no
secrets on screen.

## Approach A — real VMs + Semaphore + WSL (primary)

What it proves: the full operator flow on real Debian 12 hosts — inventory evidence, real
advisory assessment, approved canary, failure, recovery, sequential fleet, report audit.

Requirements: VMware Workstation, three Debian 12 VMs, Docker Desktop, WSL2 Kali/Ubuntu.

### A1. Lab

- `vm-01` 192.168.56.11, `vm-02` .12, `vm-03` .13; SSH user `vagrant`, key-based login,
  passwordless sudo, snapshots `baseline-before-fixture`.
- Network test from Windows and from the Semaphore container before anything else:

```powershell
Test-NetConnection 192.168.56.11 -Port 22
docker exec patch-management-agent-semaphore-1 bash -c \
  'timeout 3 bash -c "</dev/tcp/192.168.56.11/22" && echo reachable'
```

If the container cannot reach the VMs, switch the VMs to bridged networking or run Semaphore
with host networking; do not continue until this passes.

- Install the fixture (`openssh` `1:9.2p1-2+deb12u7` → `+deb12u10`, or `libzstd1`
  `1.5.4+dfsg2-5` → `+deb12u1`), cache the previous `.deb`, take snapshots. Details:
  `docs/fixture-setup.md`, `docs/vulnerable-fixture.md`.

### A2. Semaphore

```bash
docker compose -f compose.yml -f compose.lab.yml up -d semaphore
```

Create the project, key, inventory, repository and templates. For a real canary, use one
inventory + one template **per host** and a nested `ids.json`:

```json
{"project_id": 1,
 "templates": {"inspect": {"vm-01": 7, "vm-02": 8, "vm-03": 9},
               "preflight": {"vm-01": 10, "vm-02": 11, "vm-03": 12},
               "patch": {"vm-01": 13, "vm-02": 14, "vm-03": 15},
               "verify": {"vm-01": 16, "vm-02": 17, "vm-03": 18},
               "recover": {"vm-01": 19, "vm-02": 20, "vm-03": 21}}}
```

A flat map is accepted by older code but runs every host in one task (Semaphore API `limit`
bug); use the nested map for the showcase.

### A3. WSL operator sequence

Use `uv run --no-sync python` in place of `python` when the shell is not inside the project
venv. If `localhost:3000` is not reachable from WSL, use the Windows host IP or export
`SEMAPHORE_URL` for the Semaphore commands.

```bash
wsl -d kali-linux -u root
cd /root/patch-management-agent
git fetch origin && git pull --ff-only
git rev-parse --short HEAD          # expect 39c7918 or newer
git status --short                  # expect empty
export PATCH_AGENT_EVIDENCE_MAX_AGE_SECONDS=7200
export SEMAPHORE_ADMIN_PASSWORD="<from the local operator env>"

bash scripts/check_env.sh --live
bash scripts/collect_evidence.sh
python scripts/build_advisory_cache.py --packages openssh,libzstd
python scripts/build_assessment.py --evidence data/evidence.json \
  --advisories data/advisory-cache.json --output data/assessment.json
python scripts/build_plan.py --assessment data/assessment.json \
  --evidence data/evidence.json --run-id showcase-001 --canary vm-01 \
  --output data/plan.json
python -m patch_agent.operator show showcase-001
python -m patch_agent.operator approve showcase-001 --hash <reviewed hash>
python -m patch_agent.semaphore_transport showcase-001 --expected-hash <hash> \
  --base-url http://localhost:3000 --ids /path/to/ids.json --allow-mutation
python -m patch_agent.report_audit data/rollout-showcase-001.json --logs /path/to/logs
```

Expected, in order:

- `check_env`: live checks pass.
- `collect_evidence`: `Published validated inspection evidence`.
- cache: `advisories for N package(s)`.
- assessment: `assessment written`; plan: `plan written` and a hash.
- approval: decision `approved` at the reviewed hash.
- transport: report saved; `final_status` is `partial` (canary only) or `succeeded`
  (with `--allow-fleet`).
- audit: every executed job backed by its task log. Save each executed job's Semaphore task
  output as `<task_id>.log` in one directory before running `report_audit` (the Semaphore
  API path is `/api/project/<id>/tasks/<task_id>/output`).

For the failure/recovery segment, stop one fleet VM before `--allow-fleet`, show the run
stops and later hosts are untouched; then restart it and run the fleet.

## Approach B — Docker-only stand-in (no VMware)

What it proves: the same playbooks, coordinator, transport and reports without hypervisor
setup. We built and validated this already (Debian 12 containers `vm-01..03`, controller,
Semaphore), but the setup scripts are **not yet committed**. Use only if the VMware lab is
unavailable; the evidence must be labeled Docker stand-in, not the VirtualBox lab.

## Approach C — synthetic gates + agent contract (fast sanity)

What it proves: approval boundary, schemas, reports, and the five agent endpoints; no VMs.

```bash
python scripts/demo.py
docker build -t patch-management-agent .
docker run -d --name pa-demo -p 9000:9000 \
  -e AGENT_DATA_DIR=/data -e NOYAU_URL=http://host.docker.internal:8000 \
  patch-management-agent
python scripts/agent_smoke.py --url http://localhost:9000 \
  --tenant demo-tenant --key demo-key
```

Expected: `Demo passed` plus all `PASS` lines; smoke prints `health/service/activate/
status/exchange/deactivate` all ok. Use this before every recording to prove the code is
not broken.

## Approach D — automated Debian 12 cloud-image VMs

What it proves: same as A, without manual installers. Download
`debian-12-genericcloud-amd64.qcow2`, build a NoCloud seed ISO (user `vagrant`, SSH key,
hostname, network), convert to VMDK with `qemu-img` in a Debian container, and create three
VMware VMX files. Faster to reproduce, but the first build takes longer than cloning an
existing VM.

## Approach E — Vagrant/VirtualBox (original docs)

What it proves: the original team lab. Requires Vagrant + VirtualBox. Use
`docs/semaphore-setup.md` and `SETUP.md`; the same fixture, templates and operator sequence
as A.

## Technique matrix

| Technique | Command | Proves |
|---|---|---|
| Unit/contract tests | `python -m pytest -q` | code, schemas, gates |
| Artifact checks | `python scripts/check_artifacts.py` | JSON/YAML/manifest/workflow |
| Progress consistency | `python scripts/update_progress.py --check` | plan and README bars |
| Compose portability | `docker compose config` | base and lab override |
| Agent contract | `python scripts/agent_smoke.py ...` | five endpoints + envelope |
| Evidence import | `bash scripts/collect_evidence.sh` | real export, freshness, collector |
| Advisory cache | `python scripts/build_advisory_cache.py --packages ...` | real Debian tracker |
| Assessment | `python scripts/build_assessment.py ...` | real affected/fixed decisions |
| Plan + approval | `build_plan.py`, `operator approve` | hash-bound human approval |
| Canary | `semaphore_transport ... --allow-mutation` | per-host preflight/patch/verify |
| Failure/recovery | stop a VM, rerun fleet | stop rules, bounded recovery |
| Fleet | `... --allow-fleet` | sequential rollout, later hosts untouched |
| Report audit | `python -m patch_agent.report_audit ...` | report vs Semaphore logs |
| Noyau | `python scripts/submit_agent.py ...` | manifest, activation, webhook, purge |

## Before recording

```bash
git rev-parse --short HEAD
git status --short
python -m pytest -q
python scripts/check_artifacts.py
python scripts/update_progress.py --check
docker compose -f compose.yml -f compose.lab.yml config --quiet
```

All must pass. Do not record if the checkout is dirty, the agent is unreachable from
Semaphore, or the fixture/snapshots are missing.
