# Vulnerable-package fixture: setup, reset and recovery

Status: TEMPLATE. Section 1 holds public Debian data (Baha, checked 2026-11-30 against the
Debian security tracker and the Debian archives). Every other `TODO` is a lab value the
S2.1 owner (Taha) must supply.
Requirements come from [runbook.md](runbook.md) section 8.3. Nothing here is
live evidence until a run is recorded in [validation.md](validation.md).

## 1. Fixture package

| Field | Value |
|---|---|
| Package (architecture-qualified) | `rsync:amd64` (the source builds a single `rsync` binary package) |
| Release | Debian 12 (bookworm) |
| Previous (vulnerable) version | `3.2.7-1+deb12u6` (suite `bookworm`) |
| Fixed version | `3.5.0+ds1-0+deb12u1` (suite `bookworm-security`) |
| Advisory / CVE | CVE-2026-70458: rsync before 3.5.0, out-of-bounds write (hard-link handling). The tracker lists CVE-2026-70459 to CVE-2026-70464 as fixed in the same version. Urgency in the tracker: not yet assigned. |
| Source package and source version | `rsync`; source version `3.2.7-1+deb12u6` (vulnerable) and `3.5.0+ds1-0+deb12u1` (fixed). The `.deb` file names carry the same versions, so binary and source versions are equal. |
| Where both versions are obtained | Vulnerable: `http://deb.debian.org/debian/pool/main/r/rsync/rsync_3.2.7-1+deb12u6_amd64.deb`. Fixed: `http://security.debian.org/debian-security/pool/updates/main/r/rsync/rsync_3.5.0+ds1-0+deb12u1_amd64.deb`. Both answered HTTP 200 on 2026-11-30. |
| How long both stay obtainable | Not guaranteed. The main mirror may drop the vulnerable version when a point release folds the security fix into `bookworm`, and the security pool may drop the fixed version once it is superseded. `snapshot.debian.org` lists the vulnerable binary (checked 2026-11-30); the fixed one was not checked there. The lab must cache both `.deb` files and their SHA-256 values (section 4). |

## 2. Lab baseline

| Host | Role | Snapshot name | Installed version at baseline |
|---|---|---|---|
| vm-01 | canary | TODO | TODO (previous) |
| vm-02 | fleet | TODO | TODO (previous) |
| vm-03 | fleet | TODO | TODO (previous) |

## 3. Reset procedure

1. TODO: restore the baseline snapshot on each host.
2. TODO: check the installed version equals the previous version.
3. TODO: check SSH keys, fingerprints and Semaphore connectivity.
4. TODO: record the time the reset takes.

## 4. Recovery prerequisites

- Previous package artifact cached at: TODO
- Configuration backups stored at: TODO
- Preflight must report `ready` for: privileges, disk space, APT locks,
  installed-version drift, candidate availability.

## 5. Checks after reset

| Check | Command | Expected output | Recorded by |
|---|---|---|---|
| Installed version | TODO | previous version | TODO |
| Candidate version | TODO | fixed version | TODO |

## 6. Known blockers

- The lab has not been brought up (see runbook blockers and
  [sprint2-checklist.md](sprint2-checklist.md) S2.1).