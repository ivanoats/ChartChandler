# ADR-043 · Give reviewed proposals a versioned MapSpec field

2026-12-31 · Proposed for Phase 5 · Extends [ADR-021](021-planned-repairs.md)

## Context

MapSpec 0.1 put a machine-readable proposal at the end of a list intended for people. Reordering that list breaks the binding. Moving the binding in a saved draft would also invalidate the approval and downstream job history.

## Decision

Use a [0.2 overlay](../../spec/v0.2/mapspec.overlay.json) for new synthetic proposal drafts. Start from the [frozen 0.1 schema](../../spec/mapspec.schema.json), replace the properties named by the overlay and require `reviewed_proposal`. The factory and Studio apply the same rules. The new format accepts planned print and web drafts only.

Keep the `planned-1` object intact. It binds the original answers, both fingerprints, frame, scale, sheet count, type size and hatching. Restrictions remain readable. The factory rebuilds the proposal including its alternatives and compares the entire draft before registration and again at source validation. The evaluator checks the binding and layout using its own source and design controls. Each medium still requires separate approval.

## Compatibility

- Studio and `proposal-drafts` produce 0.2. Select `--mapspec-version 0.1` to reproduce a legacy proposal. The Python helper and unqualified v1 calculation retain the original default for existing callers and experiments.
- `POST /v1/proposal-drafts?version=0.2` returns `documents`, an array of canonical JSON strings in print then web order when both apply. Studio validates each and saves its original text. Re-encoding a decimal as an integer can change its hash.
- Read the location defined by the declared version. Reject mixed bindings and unexpected versions. A revision uses the parent's version so changing the envelope alone cannot count as a revision. No saved record is migrated.
- MapSpec versions and worker policies evolve separately. All four [worker contracts](../architecture.md#worker-policies) still have distinct callers. Keep their stage names, attempt keys, repair rules and job creation paths. Retirement needs a replacement for the affected workflow.
