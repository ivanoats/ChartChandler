# ADR-010 · Compare field guide editions

2026-12-27 · Implemented for local synthetic evaluation

## Context

The first Larchwater review found that a fixed label layer made the four principal names hard to read on phones. The print key and profile also needed changes. To judge a revision, the reviewer needs both old and new artifacts, the same geography and corresponding views at the same scale.

## Decision

Extend [ADR-009](009-local-guidebook.md) with a second registered treatment. Give each edition its own print and web drafts and record their identities through approval and execution. Keep the original defaults and source digest. Derive editorial cues and label placement in the guide design and render stages. Reserve space for the continuation symbol before placing labels and check for conflicts again at page composition.

On the revised web map, use separate locator and detail rasters, anchor names to ground positions and measure type in screen pixels. Keep the full labeled reference available. The two density levels and placement rules are tuned to this template.

Compare completed runs in a fresh local directory. The evaluator checks the job ledgers, manifests and shared physical controls before the viewer imports any pages. The viewer uses corresponding printed sheets, PDF details and same-size browser captures. Create both halves of the PDF from the source trim boxes at actual size. Keep authored review findings distinct from measured differences and from owner acceptance.

## Consequences

The comparison is reproducible from the two run folders and a review document. Archive both runs to retain complete ledgers and independent verification inputs. The portable review ZIP contains the viewer, reports, books and maps. The review text refers to specific proofs and must be revisited when either changes. Page pixels and map semantics are the repeatability criteria. PDF container bytes can differ between builds.

The [first](../reviews/larchwater-01.md) and [revised](../reviews/larchwater-02.md) AI critiques inform owner review. Neither changes VIS-01 or permits publication. New datasets still need separate source permissions and controls.
