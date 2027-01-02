# ADR-064 · Hold label position fixed while changing geographic grouping

2027-01-01 · Proposed for [Phase 7.6](../implementation-plan.md#76-prove-that-each-agent-earns-its-place)

## Context

The [open critique](063-open-map-judgment.md) asks which issue matters most. A reader can notice an offset, still match the name to its point and report no concern. Comparing different places and offsets cannot isolate the effect of a shared island or woodland.

## Decision

Use [matched triplets](../geographic-context.md) and ask directly which point the name identifies. Provide a way to express uncertainty. Keep the two symbols and one name in exactly the same positions throughout each triplet. A local area can extend behind the name from the intended point, from its neighbor or from neither. A separate control aligns the name with one point. A6 checks visible grouping and fixed offsets before the operator releases an image.

Compare two single-sheet rules. One picks the nearest point. The other follows the visible fill to the label and abstains without a unique connection. Score changes in answers within each triplet. Distinguish wrong choices from uncertainty, retain missing and invalid responses and compare both changes against the neutral image. The private assignment and all observations remain local except for individually authorized synthetic inputs under [ADR-045](045-paid-model-access.md).

## Limits

The intended point is slightly closer by construction. The geometry check has exact coordinates and can recover that answer without using the background. With conflicting cues, a different reading may be plausible. The result describes sensitivity to grouping and cannot decide what a person sees or authorize repair, publication or acceptance. Changing the geography is a synthetic experiment only.
