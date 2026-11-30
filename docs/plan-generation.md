# Plan generation

`patch_agent.plan_generator.generate_plan(assessment, run_id=..., snapshot=...)` turns a
validated assessment result into a plan. It is a pure
function: no network, no clock, no evidence store, and nothing here submits or approves a
plan. The caller validates the assessment first (`validate_assessment_result`); the generator
only checks what it consumes, and validates its own output against `schemas/plan.schema.json`.

Acceptance by `ApprovalStore.submit` is conditional: `validate_plan` calls
`validate_evidence_readiness(evidence, targets=plan["targets"])`, so the plan targets must
match the evidence targets exactly. When the evidence lists a host with no decision (for
example a fully patched host), the generated plan is refused until open question Q2 is
settled one way or the other.

## Rules

- Only packages with an assessment decision become plan entries. Packages that are fixed or
  have no advisory need nothing and are left out.
- `validate_plan` requires package decisions for every target, so **targets are the hosts
  that have at least one decision**. A host that needs nothing is not a target. This differs
  from the evidence-target rule `validate_plan` enforces through
  `validate_evidence_readiness` (open question Q2): with a clean host in the evidence, the
  generated target set is narrower than the evidence target set and `submit` refuses the
  plan. Decide Q2 (widen the plan with defer entries, or relax the validator) before wiring
  the generator to `submit_plan`.
- `evidence_hosts` (optional) lists the hosts of the evidence the assessment came from. A host
  with no assessment result at all is refused instead of silently dropped.
- Nothing to patch is an explicit outcome: `NothingToPatch` (a `ValueError`) with a `deferred`
  list. A plan that only defers is never produced.
- Kernel packages (`linux-*`, `kernel*`) are always deferred, even if the assessment proposed
  a version, because `validate_plan` rejects kernel patches in the MVP.
- `advisories` lists the affected and uncertain findings of the package, sorted.
- Priority, reason and versions come from the assessment decision unchanged.
- The canary defaults to the first host (sorted) with a patch action. An explicit canary must
  have a patch action, because a canary that patches nothing validates nothing.
- Run id, snapshot name and verification lines are supplied by the caller. The verification
  default is two generic lines; Q1-Q4 answers may replace them.

## Not covered

Evidence freshness and candidate availability are still checked by `validate_plan` at submit
time. Tests here check the plan against the same structural rules, not against that function.
