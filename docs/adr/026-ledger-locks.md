# ADR-026 · Keep job ledger locks short

2026-12-30 · Adopted for local synthetic work · Amends [ADR-024](024-planned-recovery.md)

## Context

Every ledger call, including reads, reserved the SQLite database for writing and gave up after five seconds. Owner review held that reservation while it checked and copied every artifact. A longer hold failed a running job at its next checkpoint with `OperationalError`, a terminal state. It could also end the heartbeat thread without a record, so the worker lost its lease.

## Decision

- Read job state in a plain read transaction. Opening an existing ledger does not reserve it.
- Assess reviews against an in-memory copy of the ledger. Take the jobs lock, then the draft lock, only to commit a new receipt. Under both locks, confirm that no decision exists, that the current and repeat job rows and events match the assessed copy, and that their files, approvals and revision link are still valid. This replaces the ADR-024 rule that kept the jobs transaction open during assessment. The other ADR-024 rules stand.
- Allow up to one lease with a five-second minimum for initial acquisition. Once claimed, a worker and its heartbeat wait only until the last committed lease expires. A pending renewal cannot extend that limit.
- Schedule the first heartbeat and every renewal one third of a lease after the expiry was calculated. A reader can delay commit past that point. In that case try immediately, still requiring a live committed lease and the same owner token.
- Retry lock acquisition at transaction start, the first deferred read and commit. Recheck authority before committing. If a reader keeps a write from committing, roll back on expiry and leave recovery to the next owner. Never replay a callback, event or rename as part of a lock retry.
- Never record a busy database as a job failure. If the wait runs out, the worker stops with `Busy`. The job can resume after its lease expires, under the existing retry charges.

Keep the rollback journal. The independent evaluator reads completed ledgers as immutable files and refuses one with a `-wal` file. In write-ahead mode that file exists whenever any client is connected, so a Studio request could block an evaluation.

## Consequences

A review can still delay a worker while it rehashes the final files under the lock. The worker waits instead of failing. A decision or ledger change made during assessment is caught at commit. The guarantees still assume one host, trusted local files and cooperating SQLite clients.
