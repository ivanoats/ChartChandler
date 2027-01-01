# ADR-054 · Shorten displaced leaders beside two-line names

2026-12-31 · Proposed · Extends [ADR-053](053-leader-crossings.md)

## Context

On the large-type Juniper Wash overview, removing two stream crossings freed Sage Hollow and Mule Creek from their leaders. The move lengthened the leaders at Rim Spur and Dry Gulch. A rectangle around both words reserves space beside a short first word even when the printed background leaves that corner empty.

## Decision

Record `road_clearance` version `5` on new combined print renders. Keep the same request, features, frame, scale, typeface, size, line spacing and padding. Older versions retain their own alignment and collision checks. This is a placement rule and grants no new model or approval authority.

After a crossing reduction and the existing shortening pass, look for a lengthened leader ending above its dot, beside a direct two-line name to its lower right. Only consider leaders with zero network contacts. Keep the other names fixed. Start with the largest increases in leader length. Try at most eight pairs on a sheet. Exhaustion keeps the complete layout and reports the existing placement limit.

- Move the direct neighbor by up to 2 pt on each axis on a quarter-point grid. Its shorter first word may end half an em, capped at 6 pt, past the second word. Both words must still clearly favor their own stop. Keep the neighbor direct.
- Try seven heights at the open corner, with at most four attachments to the near edge of the upper name. Allow a short first word to center on its own fitted background when it clears the geography. Keep at least 4 pt horizontally or 1 pt vertically between every pair of painted rows.
- Require at least one em of leader savings. Preserve positive association margins, keep the stronger of the original and displaced margins on an ambiguous upper name, retain the water and crossing checks and reject crowded stacks. Keep the prior positions when there is no qualifying pair.

## Independent verification

The PDF evaluator reconstructs both names from their own adjoining rectangles and checks the text inside each row. If whole-name rectangles intersect, both names need verified steps and the lower right one needs the wider offset. The evaluator checks all four row pairs, even when only the background envelopes intersect. Shape, symbol, leader, water and spacing checks still apply. The critic recognizes the new forms only on version 5 sheets.

The [comparison](../progress.md#shorter-leaders-on-juniper-wash--2026-12-31) measures both leaders separately and checks every printed name against the previous layouts. A shorter line cannot establish that readers follow it correctly. Trace the two adjacent pairs at print size before making a human decision.
