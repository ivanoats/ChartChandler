# ADR-053 · Reduce leader crossings on dry layouts

2026-12-31 · Proposed · Extends [ADR-051](051-shoreline-clearance.md)

## Context

Keeping names off open water left 21 leader contacts with road and stream centerlines across 28 sheets. Nineteen were on overviews. A better position can require space already occupied by a neighboring name, even when that neighbor has no crossings of its own.

## Decision

Record `road_clearance` version `4` for new combined print renders. Preserve the first complete preferred layout as a fallback. Skip refinement on sheets with no leader contacts and on repair attempts. Keep existing water buffers, type size, stop coordinates, scale, frames and input contracts. The new evaluator reads versions 1 through 4. An older evaluator will reject version 4 even on sheets whose positions have not changed.

For each crossed leader, try closer grid spacing and up to 48 distinct alternatives that reduce contacts. A shorter first word can extend 0.15 em to the right of the second word, with the same padding and line spacing as the stepped form. Each candidate may displace one other name. Search those names together, preferring fewer contacts, then fewer moved names, then the original placement score. The second search has its own 5,000 visits and 2.5 million pair checks including blocker selection. Keep a complete improvement only if total contacts fall.

Compare roads and streams separately for each stop. Neither count may rise. Estimate the nearest competing dot at the name center, full text box edge, union of row edges and each row center. Keep positive margins positive with a rounding allowance. Limit additional loss on an already ambiguous measure to one em. If a leader grows, try to shorten it within one em of the new position, capped at 14 pt in each direction. Test at most 29 × 29 positions and four attachments per position with all other names fixed. The sheet budget reserves up to 4,096 grid slots, charging the entire square before scanning a name. If there is no room for the next square, keep the complete placement so far and report the limit. Both searches use 0.05 pt for rounding. Shortening must also preserve any smaller or negative margin already reached.

## Verification and limits

The [independent comparison](../quality.md) measures the PDF against projected geometry and saved version 3 per-stop limits. Earlier versions retain their own alignment and water checks. The grounded critic recognizes the stagger only for version 4. No label text or geographic identifier selects a placement rule.

A centerline contact can fall under a stop dot. The overlay shows its location for inspection. A positive association margin can be too small to read confidently. Compare longer displaced leaders and nearby names at print size. The [results](../progress.md#leader-crossings-across-layouts--2026-12-31) describe the remaining ambiguity. This bounded search cannot prove optimality or reader comprehension.
