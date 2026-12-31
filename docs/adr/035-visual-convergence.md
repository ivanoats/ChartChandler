# ADR-035 · Compare visual diversity within a print brief

2026-12-30 · Adopted for offline inspection · Extends [ADR-025](025-pilot-harness.md), [ADR-032](032-independent-stages.md) and [ADR-034](034-palette-measurement.md)

## Decision

Keep the sealed rehearsal, original operator pages and reader files unchanged. After normal replay, derive a separate `s13-operator-2` supplement from the verified final PDFs and their ordered PNG hashes. Support guided plans 3 through 6 when their frozen environment and evidence still verify. Earlier plans have no matched editions. Reject a stale manifest, failed replay or unreadable measurements before writing a report. Practice tasks and superseded attempts do not enter this comparison.

Group by task ID and geographic source SHA-256. Stop if a group spans multiple scales. Within each group, retain the exact partition by ordered PNG digest tuple. Independently compare every pair using the [delivered marks](../../services/factory/chart_chandler/evaluate/diversity_marks.py). The [comparison](../../services/factory/chart_chandler/evaluate/diversity.py) uses provisional thresholds for inspection.

| Quantity | Coordinates and matching | Maximum for a close pair |
|---|---|---|
| Palette | Corresponding verified ink roles in sRGB, D65 CIELAB, CIEDE2000 with unit factors | 2 ΔE00 |
| Labels | Centre of each measured name box by sheet and stop ID | 0.01 |
| Symbols | Centre of each measured stop by sheet and stop ID | 0.005 and the same outer shape |
| Frame | Four corresponding corners by sheet in physical page coordinates, including bleed | 0.01 |

Match each stop to one label by name and one symbol centre within 0.10 PDF points of the independently projected anchor. Use the page origin and media size recorded by the PDF inspector. Missing or ambiguous matches stop measurement with the spec, sheet and stop ID.

Subtract the frame origin from each mark and divide x and y by the measured frame width and height. Clamp normalized mark coordinates at the boundary only for rounding errors up to 1e-9. Larger excursions stop measurement. The placement checks still use raw coordinates. Normalize the frame corners by page width and height. This counts a translation of the entire frame once. Use the largest Euclidean displacement in each category across sheets. Compare unrounded values, allowing 1e-12 on the ratio to each threshold for floating point noise. Keep all role and position distances in JSON. A missing page, role, name or stop prevents a close match. Recorded maxima use common elements only, with zero for an empty intersection and explicit paths for missing elements.

## Counts and limits

Count each candidate with any close neighbor once. To count effective designs, start with one cluster per candidate. The distance between two clusters is the largest ratio to a threshold across all cross-cluster pairs. Treat an ineligible pair as infinitely distant. Merge the closest eligible clusters, breaking ties by sorted IDs. Stop when no two clusters can merge. Count the remaining clusters. This complete-link rule keeps dissimilar endpoints separate even when both resemble an intermediate design.

The limits are engineering choices for small changes to map marks. They have no human calibration. Typeface, leader geometry, linework and marginalia may differ even when the measured features are close. A low count invites inspection of the linked maps. It changes no selection, repair, acceptance, human review or release decision.
