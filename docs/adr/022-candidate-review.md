# ADR-022 · Bind local owner decisions to the reviewed atlas

2026-12-30 · Adopted for planned synthetic jobs · [Operator guide](../human-review.md)

[ADR-015](015-quality-authorities.md) requires independent vetoes and a fresh review for each attempt. [ADR-021](021-planned-repairs.md) preserves several plausible renderings of the same request. A job ID, a screenshot or an approved MapSpec alone cannot distinguish those renderings.

## Decision

Accept only the final, completed review stop of a planned job. Replay its live approval, immutable inputs, stage keys, manifests, all archived repairs, independent checks and event sequence before export, confirmation and receipt readback. Bind the job, medium, specification and approval hashes, attempt ID, candidate and pending QA hashes and every artifact checksum. Export unsigned files for local inspection. The operator must explicitly confirm a completed review in the CLI. Use the local OS account and UTC clock. Browser, worker and API have no decision endpoint.

Require separate observations on geographic integrity, cartographic craft, aesthetic quality and communication effectiveness. An owner can reject or request a specific revision without a passing result. Approval additionally requires all measured gates to pass and identical delivered products across two independently verified jobs with matching inputs and settings. Exactly one job must have recovered a durable stage intent. A retry alone proves neither recovery nor an uninterrupted control.

Keep the worker at its existing stop. For approval, derive an assessed report from the pending QA, filling only the visual and repeatability findings. Preserve all original records. The receipt keeps the form, original pins, event digests, effective QA and v0.3 benchmark decision together. Never treat this as release permission.

## Recovery and revisions

Use one SQLite transaction in the job ledger for each immutable receipt. A repeated identical submission by the same local account returns the original result. A conflict cannot overwrite it. A revision request remains open until a changed proposal yields a separately registered draft for the same source and medium. Store one successor and its parent receipt hash, exact request, response, draft ID and new specification hash together in the draft registry. Repeating that operation after a crash returns the same draft. Approval and execution are separate, explicit steps. Free text cannot trigger commands or change the repair budget.

This assumes one trusted local operator and local databases. A checksum detects mismatched records. It provides no authentication against someone who can rewrite both registries or act as the operator. There is no cross-machine signing, review transfer, owner impersonation by a model, automatic packaging or reader-study authorization. A new source, a different medium or a competing revision starts a separate proposal. The original Meridian Reach protocol remains separate.
