# ADR-024 · Record planned job handoffs and recheck authority at commit

2026-12-30 · Adopted for local synthetic work · [S14 results](../s14-recovery.md) · Review locking amended by [ADR-026](026-ledger-locks.md)

## Context

[ADR-018](018-pending-worker.md) covers callback retries and durable renames. [ADR-021](021-planned-repairs.md) adds repair archives. [ADR-022](022-candidate-review.md) requires both a clean control and a recovered job. A worker can lose its lease between committed stages without leaving a partial write. A slow rename or a review calculation may also outlive its authority.

## Decision

Preserve existing records. On takeover of an expired planned lease between stages, append a `resume` event in the same transaction as the claim. Keep the prior state. A resume is valid immediately after queueing, a checkpoint, a scheduled repair or another such handoff. Charge nothing. A worker that loses an incomplete callback incurs a bounded `retry`. Only an outstanding, verifiable rename intent permits `recover`. Never rerun a stage over an existing destination that lacks a valid intent.

For the review pair, a validated recovered intent counts as positive recovery evidence. An otherwise complete run with only retries or between-stage handoffs cannot be used as either control. Earlier traces cannot reveal unrecorded handoffs. Do not add retrospective events or rewrite existing receipts.

Before committing an evidence checkpoint, recheck the original approval and specification after any move and directory sync, then recheck the worker lease and deadline. The approval must agree with both the registered draft digest and the actual draft. Only numeric zero is a valid cost ceiling. This worker check reads the separate draft registry without reserving it. Later stages and review revalidate authority.

For new owner receipts, keep the jobs transaction open while assessing the candidate. Take a short write reservation on the draft registry after assessment. Under both locks, recheck the current and repeat files, approvals and revision link. Keep that reservation until the jobs transaction commits or rolls back. The job ledger is the sole receipt writer. The separate draft registry has no receipt side effect.

## Consequences

Recovery preserves the distinction between repeated computation and repeated publication of a result. Work with no durable output intent may run again within budget. Partial files stay outside the committed attempts. The extra checks add local I/O and serialize confirmation briefly. The guarantees assume trusted local files, cooperating SQLite clients and the existing single-host worker. Process termination tests do not establish power-loss durability or approval by a human.
