# ADR-021 · Carry approved intake constraints through atlas repair

2026-12-30 · Adopted for local synthetic work · [Operator workflow](../proposal-trials.md)

[ADR-020](020-open-intake.md) stops at advisory planning. A free-form task can fit the current atlas worker even when it has no registered brief. MapSpec v0.1 has no dedicated fields for a page ceiling, scale selection, reader needs or a proposed pair of media. A screenshot, a status string and a proposal hash alone cannot authorize work.

## Decision

Recompute the complete proposal from the original answers and demand canonical equality, including alternatives. Use the approved source registry and feature inventory. Accept only the selected design when it fits the current projection, scale, layout and type capabilities. Do not substitute a feasible alternative for an unsupported choice.

Generate one draft per medium. Preserve the frozen schema with a readable restriction and a final canonical JSON restriction tagged `planned-1`. Both siblings retain identical answers, answer and proposal hashes, family, sheet count, frame dimensions, reference scale, type size and hatch flag. The request hash links the drafts. Each draft's own hash covers its medium and the original binding. Regenerate and compare the whole specification during registration and source validation. No draft gets approval from its sibling.

Use a distinct local job version, `factory-0.3.0-planned`. Keep the v0.3 atlas schemas and [ADR-018](018-pending-worker.md) benchmark behavior unchanged. Select the worker from a verified draft and approval. Validate the source, projected pages, design and six planning records before using them. Candidate IDs incorporate the render attempt key. Each attempt receives a new independent assessment and a v0.3 report linked to that candidate.

Extend [ADR-011](011-bounded-repair.md) to preserve the render, candidate manifest, evaluation and evidence together. Charge the budget and archive those checkpoints in one SQLite transaction. Before replay, verify prior manifests, candidate linkage, independent reports and the allowed decision against the original placement policy. Only isolated measured label collisions or clipping can advance the placement strategy. Keep the scale, frame, layers, names, symbol treatment and requested type size fixed. A worker cannot accept its own result.

## Limits

The binding is an adapter convention inside an existing string array. A generic MapSpec consumer cannot enforce it without this resolver. Canonical hashes use Python JSON numeric representation, so Studio preserves the original proposal bytes. Newly supported sources or scales, materially different planning algorithms and altered proposals require renewed review. These records do not authorize publication, paid execution or a human review decision.
