# ADR-065 · Preserve job evidence during maintenance

Proposed · Phase 1 · Extends [ADR-026](026-ledger-locks.md).

## Decision

The local worker uses a jobs ledger and a separate draft registry. Version their SQLite schemas independently of MapSpec and the worker policy. A writable opener checks the core table definitions, rechecks under a write reservation and upgrades a known version zero file to version one in one transaction. Preserve the jobs rollback journal and the drafts WAL. Leave read-only evidence readers and historical checksums alone. A future version or incompatible core definition blocks opening that file.

Record a safe exception summary with its stage in the terminal event. Keep a restricted stack trace outside the published artifacts. The diagnostic filename in the committed event identifies the relevant trace. Never log arbitrary exception text, chained exceptions, source lines or local variables. These may contain credentials, file contents or identifying paths. Once eight diagnostic files exist for a job, retain the summary alone. Treat an unreadable failure record as unavailable. A missing trace must not obscure the original failure. Review stops and contention keep their existing semantics.

Review export uses the existing ledger snapshot for expensive work. The final decision check and exclusive rename share a short live read. In the jobs rollback journal this prevents a concurrent decision from committing until publication finishes. The rename resolves both names relative to a single open parent directory descriptor. If the operating system cannot publish without replacing an existing destination, fail closed.

## Retention

The local runs tree includes studies, proof exports, live work and approval evidence. Neither age nor a terminal state establishes that a job is disposable. Keep every registered job. Limit [cleanup](../worker-maintenance.md) to interrupted enqueue folders. Require an explicit confirmation of the exact preview. Lock the runs directory across enqueue and commit so a simultaneous cleanup cannot mistake a pending job for an orphan.

This assumes cooperating processes on a single trusted local filesystem. It does not coordinate older worker versions, hostile writers or network storage. A crash while saving a trace can leave an unreferenced file. Cleanup keeps that file. Deletion of multiple orphans is not atomic. After an interruption, inspect a fresh preview.
