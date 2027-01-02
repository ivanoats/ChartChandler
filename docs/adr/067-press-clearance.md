# ADR-067 · Keep print alternatives clear of roads and streams

2027-01-01 · Proposed for [Phase 7.5](../implementation-plan.md#75-repair-agent)

## Context

A walk leader needs to see where the trail crosses a stream. An otherwise eligible [print design](066-print-design-alternatives.md) can cover that crossing. Moving the label after approval must preserve both the reader's requirements and the chosen design.

## Decision

Carry the requested clearance into every offered draft. Limit the combination to synthetic Juniper Wash and Copper Vale print briefs with water, neutral press editions, atlas preparation, classic placement and PDFium. Keep both the ordinary designs and the earlier standalone placement workflow available. Do not silently add water, enable clearance, substitute a different edition or drop a requested layer to make an offer possible.

Keep the edition's type, casing, key and symbols. Allow the existing [two-line placement](054-compact-leaders.md) at the same size. Account for the outer edge of a Transit box or a Frieze underline and the widest road, stream and trail surrounds. Measure the actual rows and backgrounds in the PDF, including unpainted corners between adjoining rows. Check the source geometry and the printed strokes independently of the placement search. Both press modes check the spacing of printed backgrounds, the distance of each name from its stop and whether a leader obstructs other names, stops or the trail. A stream-only request keeps network coverage advisory. Joint clearance makes interference with either network a placement defect. Joint clearance also protects the outer edge of shoreline ink from names and leader casings. Folio adds 0.4 pt outside the fill, Classic Frieze adds 0.275 pt and other Frieze sheets have no rim. Count leader contacts with roads and streams separately.

The owner confirmed the repair boundary in [ADR-046](046-visual-repair.md). Type size, line weight, color and frame position stay fixed. Suggest a new draft, approval and job for any such change. The selected MapSpec and the complete offer stay bound to the grant. An alternate placement and a leader can each be tried once within the existing job limits. Every attempt gets independent checks. A serious concern that survives on the selected sheet can require a new draft even if a later sheet exists. Show that advice on the selected proof. No permission to switch designs or approve a map follows from this decision.

## Limits

The trials use synthetic maps, scripted review and disposable test approvals. They measure coverage and exercise recovery of a better earlier proof. They cannot show whether readers prefer a design, whether a live critic notices the problem, or whether every brief admits a clear placement. In the six Juniper Wash comparisons, leader contacts with streams rose from two to four. The Classic woodland search stopped at its limit on the first sheet. The render manifest records that fallback as `1:preferred:limited:best`. A limit alone is diagnostic. The evaluator checks the resulting layout as usual and can still reject a defect. A fine rule can run between two words of a stepped Transit label. Check that the reader sees one name. Web, survey layouts, insets and separate stream review are outside this combination.
