# ADR-051 · Keep printed stop names clear of open water

2026-12-31 · Proposed · Extends [ADR-050](050-label-association.md)

## Context

At Fern Steps and Beech Run the lettering and its pale background obscured the shoreline. A score based on the area covered could favor that result over a longer leader. Requiring one rectangle for a two-line name also reserved space beside the shorter word, where the shoreline or a stream could otherwise remain visible.

## Decision

Record `road_clearance` version `3` for new combined print renders. Keep the request, map scale, frames, stop coordinates, type size and word order. Existing single-line and centered forms remain available. For two words, allow a stepped background made of two adjoining rectangles. Fit each to its own line with 0.05 em on each side. Keep baselines 1.15 em apart. A shorter bottom line aligns left and a shorter top line aligns right. Attach a leader to the printed edge of the row facing the stop.

Exclude open water when choosing positions. Buffer the water polygon by 0.15 pt for the placement boxes and 1.325 pt for the leader centerlines. The latter allows for a casing radius of 1.125 pt and a 0.2 pt gap. Check the full line including the part under the stop. Retain the search limits, direct-label association rules and independent review of fallback positions.

The search estimates the edge of the complete text box using the font’s approximate 1.12 em height. This favors names whose entire envelope clears competing dots. The evaluator reports that envelope separately from the union of the printed rows. A small positive margin establishes which dot is nearer, but says little about whether readers can tell. The comparison flags a row union edge advantage under 1 pt for inspection. This flag guides review and cannot confer acceptance. At Scree Fan the advantage is only 0.22 pt.

## Verification and limits

The evaluator reads both the projected geography and the PDF fills. It checks the text on each row, the actual backgrounds and the cased leaders for contact with either. It can request a placement retry through `LBL-01`. The renderer paints each clipped water polygon separately. Version 3 requires one continuous ring per fill and rejects compound paths, which can include holes. It excludes the legend below the frame. A missing row, wrong alignment or invalid water polygon is an evidence failure. The grounded critic separately checks that the printed rows belong together before offering a complete name as a target.

Historical versions 1 and 2 retain their original checks. Stream-only and default placements keep their previous behavior. A new combined render needs fresh evaluation and human review. In the [16-request comparison](../progress.md#open-water-and-stop-names--2026-12-31), requiring dry positions removed water overlap at 21 backgrounds. Leader crossings increased from 8 to 21 even after raising the cost per crossing. Label centers closer to a competing dot rose from 11 to 18 out of 146. Every such name had a leader. Inspect both the name and its neighbors using the [comparison](../intake.md#compare-the-two-placement-options).
