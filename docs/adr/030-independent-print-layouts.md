# ADR-030 · Cross independently designed layouts with the four print editions

2026-12-30 · Accepted for local synthetic rehearsals · [Operator guide](../s13-pilot.md)

## Problem

[ADR-029](029-guided-pilot.md) varied type, trail and stop symbols. The position of the title, map, scale and key still identified a common template. Making a single layout synonymous with one style or one kind of question could introduce a new cue.

## Decision

Two design agents each composed a print page and chose its supporting linework in separate copies of the same base revision. Both received the same constraints on safe margins, data, scale, palette, edition, required notices and legibility. Integration assigned different frame positions, coordinated the line treatments to avoid duplication and kept the designs in separate renderer modules. A third agent owns the checks.

| Property | Folio | Frieze |
|---|---|---|
| Map top, in points from the page edge | 56 | 128 |
| Title and key | Lower caption and two columns | Reversed masthead and horizontal strip above the map |
| Orientation and distance | Running head, north arrow and scale below the title | North arrow, upper scale and graduated map borders |
| Supporting linework | Cased shorelines and heavier road edges | Light stream casings and a fine rule under unboxed labels |

The optional neutral print input `composition` requires an `edition`. The existing `layout` selects an overview or a series and still controls the dimensions, joins and page count. Composition acts on the physical page. Its selection enters the approved request, execution checks and design decisions. Label repair cannot select another design. Omitting composition preserves the previous rendering.

S13 version 4 uses each question once per order and each edition once per question across four orders. Each composition occurs twice per four-question block, twice per task across orders and six times per edition overall. Each unordered pair of editions shares a layout on four landscapes. The correct choice occupies each position six times per composition. Practice has two examples in each layout, rotated through the four orders, with no feedback in the main set. Replay still recognizes versions 1–3.

A6 reads the exported pages against independent positions, font and stroke measurements. The checks include actual river banks with artificial clip edges excluded, alignment between distance graduations and the scale bar, endpoints along the projected route, legend samples and attribution. Layout identifiers belong only in operator records and comparisons. Separate matched proofs on Copper Vale hold the edition and geometry constant while changing composition. These proofs never enter an order.

## Interpretation

Both designs use the same deterministic factory, data conventions, palettes, stop grammar, viewer and safety disclosures. Both agents’ designs run through that shared pipeline. No professional reference or second producer condition was added. No human recognition rate, learning effect, preference or quality advantage has been measured. The [research gates](016-research-provenance.md) and [human review requirements](029-guided-pilot.md) remain in force.
