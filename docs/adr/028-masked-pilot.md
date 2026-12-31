# ADR-028 · Use one landscape per task and remove publisher cues

2026-12-30 · Accepted for local synthetic rehearsals · [Operator guide](../s13-pilot.md)

## Why change the first rehearsal

The [first S13 design](025-pilot-harness.md) presented twelve questions using five map sets on two routes. Separating similar questions still let a reader recognize a particular bend, stop or crossing. A publisher imprint on the print artwork, PDF properties, viewer header and local file path could identify the producer even with randomized item codes.

## Decisions

1. Give each of twelve tasks a distinct synthetic area. A2 generates deterministic landscapes and pins the input bytes. A6 separately pins each source, checks stop names and compares normalized route shapes in both directions. The private question roster stays outside Git, installed resources and producer inputs. A public checkout can reproduce the geography and use planned print intake. Running a scored rehearsal requires the local roster.
2. Keep four orders of the same twelve tasks. Use one order per exposure. Within an order, show each geography once and alternate task families. Across orders, place each task twice per half, at least once per third and once at each correct answer position. Forbid a second condition within a masked order until a separate comparison design addresses repeat exposure.
3. Carry an optional neutral imprint in the print request under [ADR-020](020-open-intake.md). The answer digest and [planned binding](021-planned-repairs.md) include it before approval. The renderer omits the publisher at composition time and removes identifying PDF properties. Retain the title, synthetic source, navigation warning, legend, scale and orientation. A6 checks the delivered pages and metadata as part of PRT-03. Ordinary jobs keep their existing imprint.
4. Verify the full inventory and recreate the viewer from approved sheet bytes before exporting one order into a fresh neutral temporary directory. Keep all private assignments, jobs, answers, software versions and receipts with the operator. A project path can disclose the producer even when the page itself is neutral.
5. Version this rehearsal separately. Preserve verification of version 1 evidence on a matching worker and toolchain. Never silently substitute the prior roster or export a branded order as a masked one.

## Remaining uncertainty

The map vocabulary, east–west trail corridors and task mechanics remain recognizable. The operator knows the producer. Removing explicit cues cannot establish that a reader could never infer it. The single deterministic condition supplies no evidence about comparative effectiveness. Any future human study still needs authorization, a plan for practice effects and checks on blinding, accessibility, consent, privacy and retention.
