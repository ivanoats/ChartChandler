# ADR-066 · Choose print treatments from a reader brief

2027-01-01 · Proposed for [Phase 7.3](../implementation-plan.md#73-design-agent)

## Context

A walk leader looking for crossings and a nature club reading woodland edges can need different designs on exactly the same sheets. The original design agent mainly varies type size and monochrome printing. We need to see what changes on paper without giving advice authority over geographic content.

## Decision

Make the [expanded offer](../visual-jobs.md#compare-print-designs) opt-in. Preserve the original command and saved answers. The local design policy selects a composition, edition, ink set, type size, stop symbol and placement method from existing print capabilities. It scores separation of the reference colors for the task and explains the compromises. Enforce combinations as a unit in the answer schema. A combination includes the edition's actual typefaces and line weights. Every stop has the same priority to appear.

The rule for a brief requesting both water and woodland gives water priority only when the purpose includes the English word “crossing” or “crossings” and no recognized negative cue. Audience phrases such as “sharing”, “low vision” and “large print” can move a suggestion for bigger type to the first column. These cues cannot reliably interpret complex language. Keep the original answers visible.

Rebuild each request through the planner. Keep the sheet frames, scale, names, features, limits and reader requirements. Record rejected combinations and the failed planning, color or type check in each surviving offer. A change in geographic scope or page geometry invalidates the whole offer. Allow no invented map text, drawing commands, coordinates or omissions. Display proposed changes to the requirements separately. Use identical invented marks for the specimen sheet so the comparison itself never requires rendering an unapproved map.

Reconstruct the entire versioned offer at approval of advisory work. Bind the grant to both that record and the selected MapSpec. Only alternate label positions and leaders can change, at most once each and within the draft's limits. Preserve existing grants. Independent checks compare the actual print with the source. Measure diversity on verified output, separately within each task.

## Limits

This step uses local rules. It measures differences and retains evidence for the person who decides which design serves the reader. Reference color thresholds remain provisional. A font can fit and still obscure a stream. Inspect final label placement and the stream contact report. The experimental clearance path remains separate. Live model trials, web designs and automatic acceptance are outside this decision.
