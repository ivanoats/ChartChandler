# ADR-052 · Report covered streams on every print map

2026-12-31 · Proposed · Extends [ADR-048](048-stream-clearance.md)

## Context

The evaluator looked for names on top of streams only when a request turned on both `stream_clearance` and `road_clearance`. Both are off by default. An ordinary print map could pass every check with its labels covering the streams, and nothing in the report would say so. The maintainer expects covered streams to be checked all the time.

## Decision

Measure every print atlas that draws streams, including when the brief did not ask for water. Add one sentence to the GEO-02 observation with the number of stop names that cover a stream, the names and their pages. List at most 12 names and always give the full count.

A name covers a stream when its text box or its own printed background comes within 0.55 pt of the stream centerline, which is half the stroke. Use both the projected source and the printed strokes. When the combined clearance option is on, repeat the findings of its stricter check so that one sheet cannot carry two answers.

Keep this advisory. It does not change a verdict, start a repair or move a label. The clearance options still decide whether labels move and whether a covered stream blocks the map. Making it blocking would fail maps approved without the option.

Use the existing observation instead of a new check ID. Approved specifications list their required checks, and the pending review refuses a report with any other set.

## Limits

The report covers stop names on print atlases. It does not cover web maps, guides, leader lines or other marks that can hide a stream. Text boxes are slightly larger than the letters. A name can touch a stream that remains easy to follow, so a person still has to look.
