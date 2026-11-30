# Rollout coordinator

`patch_agent.rollout.run_rollout(state, executor, expected_hash=...)` decides the order and
stop rules of a canary-first rollout. It runs nothing itself: every stage goes through an
injected executor. It is **not connected** to Semaphore, MCP or `request_deployment`, and
deployment stays blocked. Passing its tests proves control flow only; it ticks no S3.4 or S4.1
checkpoint, which need a recorded live run.

## Entry conditions

`state` is the dict from `ApprovalStore.status(run_id)`. The rollout is refused
(`RolloutRefused`) unless the decision is `approved`, the plan still hashes to
`state["plan_hash"]` and to `expected_hash` (the hash the reviewer approved), and the plan is
valid. A canary with no patch action is refused.

## Flow

Order: the canary, then the other hosts sorted. Per host with patch actions:
preflight, patch, verify. Hosts whose entries are all deferred are `nothing_to_patch` and are
never touched.

| Event | Outcome | Next |
|---|---|---|
| Preflight not `ready`, or preflight fails | `blocked` (nothing changed, no recovery) | stop, skip the rest |
| Patch or verify fails | one recovery run | stop, skip the rest |
| Recovery reports no failure | `recovery_unverified` | stop |
| Recovery fails, raises or asks for manual intervention | `recovery_failed` | stop |
| Verify passes | `succeeded` | next host |

Recovery is attempted once per host, never looped. A schema-valid recovery result does not
prove recovery worked, which is why the outcome is `recovery_unverified`.

## Failure detection

A stage fails if the executor raises, the result does not match its schema, the result is for
another host, or the host-level `error` is set. Patch fails unless every planned package is
`applied` at its proposed version. Verify fails unless every planned package is `pass` at its
proposed version and no health check is `fail` or `error` (`skipped` is accepted).
Recovery is a problem if `error` is set, `manual_intervention` is true, the repair failed, or
any package or config restoration failed.

## Result

`{run_id, plan_hash, final_status (completed | stopped), stopped_at, reason, hosts, skipped}`.
Each host record keeps its validated stage results. This is not the `report.schema.json`
shape, which is fixed to blocked reports and must be extended first (see sprint3-contracts.md,
gap 1). Linking results to a run (gap 3) is done here by the coordinator, not by the stage
results, which carry no run id.

## Executor interface

    preflight(host)                  -> preflight result v1
    patch(host, packages, canary)    -> patch result v1   (packages: the host's plan entries to patch)
    verify(host, packages)           -> verify result v1
    recover(host)                    -> recover result v1
