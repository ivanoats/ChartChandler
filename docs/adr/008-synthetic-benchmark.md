# ADR-008 Local synthetic benchmark and evidence

2026-12-27 · Implemented for the synthetic prototype. Owner review of visual criteria is pending.

## Context

The supplied MapSpec 0.1 examples mark their status as approved. The two original media also share an engineering grid that has no position on the Earth. Neither property provides authority to render a real map. A single output cannot establish repeatability or cross-medium agreement.

## Decision

Keep the schema and examples intact. Register immutable drafts and store separate CLI decisions in SQLite. Bind the exact canonical draft hash, input manifest hash, reviewer, timestamp and zero budget. Require an exact match to the database record on enqueue, resume and before packaging. This assumes a trusted local operator and filesystem. A hash alone cannot authenticate an owner.

Use the original local grid for layout tests. For a linked pair use two fictional Meridian Reach briefs sharing a pinned WGS84 snapshot, style and task. The print worker transforms longitude and latitude to World Mercator on this near-equatorial fixture. MapLibre reads the GeoJSON directly. Keep the [GeoJSON result](../../tests/renderers/web/pmtiles.md) specific to this data volume. Keep native Python isolated. Retain the leased worker after the [replay comparison](../orchestration-results.md).

For the benchmark, test-only approvals live in isolated temporary ledgers. Interrupt a real worker after rename, recover the attempt and compare with a second uninterrupted run in each medium. Store immutable individual evaluations. Verify the completed pair independently against actual artifacts and events. Assess the web route at the print seam, since the single continuous web view has no facing pages.

Only a separate, hash-bound human review can clear the last benchmark gate. Produce local candidate copies for inspection. A reviewed benchmark folder requires fresh automated evidence and an explicit owner decision. Keep individual job histories unchanged. The visual scoring threshold remains provisional. No automatic model approval or public release follows.

## Consequences

This is a bounded synthetic harness. A normal job has no automatic way to manufacture missing comparative or human evidence. Hold it at BLOCKED with its candidate intact. Distinguish transient retries from design repair. A new design that changes approved intent needs a new review. Revisit the fixture allowlist, general job grouping and review policy before ingestion of external data. Licensing, distribution, remote access and model providers remain undecided.
