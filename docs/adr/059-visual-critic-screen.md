# ADR-059 · Test stop association and walking route hierarchy

2027-01-01 · Proposed for [Phase 7.6](../implementation-plan.md#76-prove-that-each-agent-earns-its-place)

## Context

[Obstruction tests](055-critic-holdout.md) ask which label covers a feature. A map can keep every line clear while leaving the walker unsure which circle a name belongs to or which line to follow.

## Decision

Use a [separate visual screen](../visual-holdout.md) with two controlled changes. Move one name to a two-stop tie or weaken the walking route against the road. Pair each change with the same map before alteration. Preserve the existing obstruction protocol, scoring code and assignment pins.

Inspect each PDF’s page content stream and rendered pixels independently before releasing any questions. Compare the weakened route with a rendering of the original page after changing only the four approved color and width operators. Bind the visual assignment to its printer, verifier, scoring sources and selected dependencies. The inspection does not certify unchanged PDF resources, annotations or metadata. Give the critic a single image, the same two questions on every sheet and answer choices in varying order. Withhold coordinates, geometry and the companion sheet. Keep the assignment, evidence and conclusions private. The operator needs explicit approval of any model and budget under [ADR-045](045-paid-model-access.md). The shared scripts work offline.

## Limits

This measures detection of two specified cues. A reader might resolve a tie by elimination or follow a faint line by its casing and stops. Measuring one color and width change together cannot isolate the effect of either. The single-sheet PDF check shares the verifier’s rules and sees vector geometry. It is a diagnostic reference for this family. Passing only warrants another experiment. Neither a score nor a critic can authorize repair, map acceptance or publication.
