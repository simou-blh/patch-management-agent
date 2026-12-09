# Vulnerable-package fixture: setup, reset and recovery

Status: executable operator procedure. The chosen lab fixture is the **OpenSSH group**,
specified with obtainability and rollback scope in
[vulnerable-fixture.md](vulnerable-fixture.md). The `rsync` entry in section 1 is a public
alternative if the OpenSSH versions are no longer offered. Values marked *record during the
run* are operator evidence and stay outside Git. Nothing here is live evidence until the run
is recorded in [validation.md](validation.md).

## 1. Fixture package

### Chosen fixture: OpenSSH group (from the 2026-11-27 live lab)

| Field | Value |
|---|---|
| Packages (architecture-qualified) | `openssh-server`, `openssh-client`, `openssh-sftp-server` |
| Release | Debian 12 (bookworm) |
| Previous (vulnerable) version | `1:9.2p1-2+deb12u7` |
| Fixed version | `1:9.2p1-2+deb12u10` |
| Advisory | Debian security update for the OpenSSH source package; the tracker and `apt-cache policy` confirm the fixed version |
| Dependencies | `libssl3` and `openssl` `3.0.17-1~deb12u3` → `3.0.22-1~deb12u2`; forward-only, never in the rollback set |
| Rollback scope | The three OpenSSH binaries only; configuration rollback uses the `sshd_config` backup |

Full commands, availability notes and acceptance checks: [vulnerable-fixture.md](vulnerable-fixture.md).

### Alternative public fixture: rsync (if OpenSSH is unavailable)

| Field | Value |
|---|---|
| Package | `rsync:amd64` |
| Previous (vulnerable) version | `3.2.7-1+deb12u6` (suite `bookworm`) |
| Fixed version | `3.5.0+ds1-0+deb12u1` (suite `bookworm-security`) |
| Advisory | CVE-2026-70458 (tracker also lists CVE-2026-70459 to CVE-2026-70464 fixed in the same version) |
| Obtainable from | `http://deb.debian.org/debian/pool/main/r/rsync/rsync_3.2.7-1+deb12u6_amd64.deb` and `http://security.debian.org/debian-security/pool/updates/main/r/rsync/rsync_3.5.0+ds1-0+deb12u1_amd64.deb` (both HTTP 200 on 2026-11-30) |

## 2. Lab baseline

Snapshot every VM as `baseline-before-fixture` before installing or upgrading anything.

| Host | Role | Snapshot name | Installed version at baseline | Recorded by |
|---|---|---|---|---|
| vm-01 | canary | `baseline-before-fixture` | `1:9.2p1-2+deb12u7` | record during the run |
| vm-02 | fleet | `baseline-before-fixture` | `1:9.2p1-2+deb12u7` | record during the run |
| vm-03 | fleet | `baseline-before-fixture` | `1:9.2p1-2+deb12u7` | record during the run |

Verify the baseline on each host:

```bash
dpkg-query -W -f='${Package}\t${Version}\t${Architecture}\n' \
    openssh-server openssh-client openssh-sftp-server libssl3 openssl
apt-cache policy openssh-server
```

Expected: the installed OpenSSH version is `1:9.2p1-2+deb12u7` and the candidate is
`1:9.2p1-2+deb12u10`. If the installed version differs, do not edit the plan by hand:
rebuild the fixture from the then-current security update and record the new versions.

## 3. Reset procedure

Run from the Windows lab directory (`C:\lab`) or the equivalent WSL path.

1. Restore the baseline on every host (this discards all guest changes):
   ```bash
   vagrant snapshot restore vm-01 baseline-before-fixture
   vagrant snapshot restore vm-02 baseline-before-fixture
   vagrant snapshot restore vm-03 baseline-before-fixture
   ```
   If the snapshot was taken with a different name, use that name; never reuse a host that
   was not restored.
2. Confirm the installed versions equal the baseline (section 2 command). Expected:
   `1:9.2p1-2+deb12u7` on all three hosts.
3. Confirm SSH and Semaphore connectivity:
   ```bash
   ansible all -i inventory.ini -m ansible.builtin.ping
   curl --fail http://localhost:3000/api/ping
   python scripts/check_env.py --live
   ```
4. Record the reset duration and any host that needed a manual repair (record during the
   run). Remove cached `.deb` files and previous `data/` artifacts before the next scenario.

## 4. Recovery prerequisites

Cache the previous OpenSSH binaries for rollback (on each VM, before the patch stage):

```bash
apt-get download openssh-server=1:9.2p1-2+deb12u7 \
    openssh-client=1:9.2p1-2+deb12u7 \
    openssh-sftp-server=1:9.2p1-2+deb12u7
sha256sum openssh-*.deb > SHA256SUMS
```

Record the artifact directory and SHA-256 values outside Git (*record during the run*).

Preflight must be given the operator-owned values; expected outcome is `ready` with the
configuration backup and all three artifacts `verified`:

```yaml
preflight_expectations: <plan expectations>
preflight_backup_root: <operator path>
preflight_config_paths: ["/etc/ssh/sshd_config"]
preflight_recovery_artifact_dir: <operator path>
preflight_cache_previous: true
preflight_cache_packages: ["openssh-server", "openssh-client", "openssh-sftp-server"]
```

`libssl3`/`openssl` are intentionally not in `preflight_cache_packages`: they only move
forward and their previous versions may no longer be published.

## 5. Checks after reset

| Check | Command | Expected output | Recorded by |
|---|---|---|---|
| Installed version | `dpkg-query -W -f='${Version}\n' openssh-server` | `1:9.2p1-2+deb12u7` | record during the run |
| Candidate version | `apt-cache policy openssh-server` | candidate `1:9.2p1-2+deb12u10` | record during the run |
| Dependency versions | `dpkg-query -W -f='${Version}\n' libssl3 openssl` | `3.0.17-1~deb12u3` | record during the run |
| Read-only inspection | Semaphore `inspect` template | all three hosts `status: ok`; evidence imported by the collector | record during the run |
| Reset duration | operator timer | *record during the run* | record during the run |

## 6. Known blockers

- The fixture procedure has not yet been executed end to end through the merged Semaphore
  transport; S2.1 and S3.5 stay open until the run is recorded in
  [validation.md](validation.md).
- If a fixed version is no longer offered, rebuild the fixture from the then-current
  security update; never substitute a synthetic package or fabricated version.
