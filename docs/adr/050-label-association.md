# ADR-050 · Associate each printed name with its stop

2026-12-31 · Proposed · Extends [ADR-049](049-road-clearance.md)

## Context

A leader can cross a stream even when the lettering is clear. At West Shelf, the first combined placement also put the name below Alder Bend, closer to the wrong dot. At Fern Ford a long line crossed both open water and a road. Moving one name in isolation leaves too little room for its neighbors.

## Decision

Use version `2` of the combined road and stream renderer on new renders. Keep the existing request, source features, sheet frames, typeface, weight and point size. Leave stream-only placement and the ordinary atlas unchanged. Historical version `1` PDFs remain inspectable. Re-rendering a combined request can change the candidate and requires fresh checks and review.

For a two-word name, try a single line and a centered pair of lines with the same words in the same order. Space baselines 1.15 em apart. Use one rectangular background with 0.05 em on each side for the two-line form. Keep its full area at least 1.25 pt from a stream centerline, leaving 0.70 pt beyond the stroke. Retain the 1.6 pt road buffer for both forms and the 1.6 pt stream buffer for single lines.

Favor a single line when it fits. For a direct label, check the distance of each row’s center and estimated bounds to its own dot and the other dots. Require half an em of separation advantage in both tests. Keep unrelated names with substantially overlapping widths apart. Charge for a wrapped name, a leader crossing or following linework, a leader through water, water behind a name and a leader whose label center favors another dot. The two forms share 48 candidate positions per stop, plus alternative attachments. Keep the 5,000-visit sheet limit and also cap pair comparisons at 2,500,000 per search, including cache hits. Either limit uses the same fallback reporting and retry policy.

## Evidence and limits

The independent evaluator reconstructs a wrapped name from two centered lines on one measured background. It checks words, type, ink, baseline spacing, width and unique registration. The local critic reads the rendered PDF independently so a word on the second line cannot appear as a separate target. Missing or ambiguous targets on version 2 sheets stop the grounded critic before it reserves a call. No new model access follows from this change.

The [comparison](../intake.md#compare-the-two-placement-options) reports center and edge distances to competing dots, close pairs of names, line lengths, crossings and open water under leaders or backgrounds. On version 2 sheets, the evaluator flags tightly stacked names and direct names whose center or row center is at least as close to another stop. These placement failures can trigger repair even when the search kept the original layout. Other measures guide inspection. A leader can clarify an otherwise ambiguous edge distance. A finite search cannot guarantee a crossing-free sheet, and no score replaces the reader’s decision.
