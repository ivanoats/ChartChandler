# ADR-058 · Rehearse a shared model budget before dispatch

2027-01-01 · Proposed experiment for [Phase 7.1](../implementation-plan.md) under [ADR-045](045-paid-model-access.md)

## Context

An operator can approve a combined model budget for a map. Two workers can each read the same remaining balance before either reserves it. A worker can also lose its receipt after a reservation commits. Before allowing paid jobs we need to reproduce both situations locally without sending a map or authorizing a charge.

## Decision

Use a separate, opt-in simulation in the existing factory registry. Normal jobs, grants and approval schemas stay unchanged. A positive planning decision has no execution authority. The experiment has no provider or job queue connection.

- One registry has a fixed whole-dollar pool. Each draft approval stands for one simulated job. Reconstruct the proposal and compare its digest with the independently supplied pin. Bind the first reservation to that exact decision, including the original reviewer, timestamp and design offer when present. Save the decision outside the registry. Reconfirming after restart produces a different record and cannot reset this job.
- Represent amounts as integers in millionths of a US dollar. Reserve a positive worst-case amount under both limits. Include all roles and previous attempts. Check the remaining balance and insert the reservation in one SQLite write transaction.
- Identify each request by draft approval and a stable digest supplied by the caller. Refuse duplicates even after settlement. Recover a lost receipt with a read-only lookup. An unresolved attempt keeps its full reservation across restarts.
- Use only a simulated final amount to settle a receipt. An identical replay is safe. A conflict or a value above the reservation is an error. Never release funds because a worker timed out.

## Limits

This tests accounting on one computer. The caller supplies the decision, request identity and simulated amounts. Receipts are public identifiers within the trusted registry. Anyone with access can look them up. They confer no authority to dispatch or settle real charges. The four-process exercise was a one-off local check. The repeatable tests use competing connections to the same SQLite file. The rehearsal cannot authenticate a person, verify a price or prevent two registries from independently allocating the same funds. It serializes local writes. It does not offer distributed locking, billing enforcement, a spending grant or a server.

A production design needs separate review of service credentials, authenticated approvals, data boundaries, provider limits and recovery of unknown charges. See the [server requirements](../architecture.md#what-would-change-on-a-server).
