# ADR-061 · Hold the legend fixed when testing nearby linework

2027-01-01 · Proposed for [Phase 7.6](../implementation-plan.md#76-prove-that-each-agent-earns-its-place)

## Context

[ADR-059](059-visual-critic-screen.md) changes the walking route and its legend sample together. A critic can read the key to find a weak stroke. That leaves open whether it can find a particular stretch of route in competing detail.

## Decision

Use a separate [walking map screen](../route-competition.md). Hold the key, walking line and names fixed within each pair. Bring two existing roads or stream channels close to one leg. Keep a second, more distant group of each layer on a decoy leg in both maps. Keep the target groups farther away as well on controls. Ask which layer competes with the walk and where the walker first reaches that leg going east.

Require the paired verifier to identify the answer from the PDF geometry and visible ink independently of the printer. Match the displayed footer across the entire assignment. Give both members of each pair identical questions, separately and without coordinates. Split the pair across two lists and balance the two layers, four leg positions and two spacing treatments. Version 2 checks the median printed gap and the length of the crowded stretch. It records the verified position and spacing in the private key and reports hits by each. The exact-hit rule stays fixed.

Keep model access subject to [ADR-045](045-paid-model-access.md). The reusable procedure generates practice maps, creates fresh local assignments and grades recorded decisions offline. It grants no permission to send maps, make repairs, accept or publish results.

## Limits

Moving background paths creates a different fictional geography. It is a controlled test and would be inappropriate as a repair on real data. Distance and parallel length change together. This screen measures sensitivity to that combined cue, with the route still distinguishable by color. It cannot measure what readers miss, estimate time lost or settle whether a real walking guide needs revision. The single-PDF check uses the same geometric definitions as the paired verifier.
