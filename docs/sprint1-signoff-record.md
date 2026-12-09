# Sprint 1 sign-off record (S1.2b and S1.2d)

Status: **awaiting signatures.** This page records the confirmations S1.2b and S1.2d need
before either checkpoint is ticked. It does not tick anything by itself. Deployment remains
blocked.

## 1. Decisions to confirm

| # | Decision | Source | Proposed value |
|---|---|---|---|
| 1 | Evidence freshness limit | S1.2b; runbook blocker 5 | `PATCH_AGENT_EVIDENCE_MAX_AGE_SECONDS=3600` (one hour, operator-owned; not model-chosen) |
| 2 | Producer/consumer agreement | S1.2b; [sprint1-interface-agreement.md](sprint1-interface-agreement.md) | Confirm the eight contract boundaries and decisions as written |
| 3 | Read-only template mapping | S1.2d; [sprint1-template-mapping.md](sprint1-template-mapping.md) | Confirm the logical-to-playbook mapping and the recorded `inspect`/`verify` demonstration |
| 4 | Contract review findings | S1.2b | Confirm no open finding remains; list any exception below |

## 2. Signatures

Each owner replies on the pull request with `+1, <full name>, <role>`. All four signatures
are required; joint ownership means no single owner can record the agreement alone.

| Owner | Role in the agreement | Signature (+1, name, date) |
|---|---|---|
| Abderaouf Bechiche | Inspection producer, template mapping | |
| Meftah Wassim Abdallah | Evidence consumer, freshness policy | |
| Baha Gahtar | Advisory/assessment consumer | |
| Taha Belaloui | Lab and Semaphore transport producer | |

## 3. Evidence to attach when ticking

After this page is merged with all four signatures:

- link the merged PR and the four confirming comments;
- record the agreed age-limit value in `SETUP.md` / the runbook environment table;
- link the merged inspection demonstration in `validation.md`;
- tick S1.2b and S1.2d in `plan.md` with `Evidence:` links, run
  `python scripts/update_progress.py`, then `--check`, and merge the tick as its own small
  docs change.

## 4. Exceptions

Record any exception, unresolved review finding or alternative age value here before
signing. An exception blocks the corresponding tick.
