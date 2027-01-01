# ADR-051 · Keep printed stop names clear of open water

2026-12-31 · Proposed · Extends [ADR-050](050-label-association.md)

## Context

At Fern Steps and Beech Run the lettering and its pale background obscured the shoreline. A score based on the area covered could favor that result over a longer leader. Requiring one rectangle for a two-line name also reserved space beside the shorter word, where the shoreline or a stream could otherwise remain visible.

## Decision

Record `road_clearance` version `3` for new combined print renders. Keep the request, map scale, frames, stop coordinates, type size and word order. Existing single-line and centered forms remain available. For two words, allow a stepped background made of two adjoining rectangles. Fit each to its own line with 0.05 em on each side. Keep baselines 1.15 em apart. A shorter bottom line aligns left and a shorter top line aligns right. Attach a leader to the printed edge of the row facing the stop.

Exclude open water when choosing positions. Buffer the water polygon by 0.15 pt for the placement boxes and 1.325 pt for the leader centerlines. The latter allows for a casing radius of 1.125 pt and a 0.2 pt gap. Check the full line including the part under the stop. Retain the search limits, direct-label association rules and independent review of fallback positions.

## Verification and limits

The evaluator reads both the projected geography and the PDF fills. It checks the text on each row, the actual backgrounds and the cased leaders for contact with either. It can request a placement retry through `LBL-01`. A missing row, wrong alignment or invalid water polygon is an evidence failure. The grounded critic separately checks that the printed rows belong together before offering a complete name as a target.

Historical versions 1 and 2 retain their original checks. Stream-only and default placements keep their previous behavior. A new combined render needs fresh evaluation and human review. A dry position can require a longer leader or a crossing elsewhere. Inspect both the name and its neighbors using the [comparison](../intake.md#compare-the-two-placement-options).
