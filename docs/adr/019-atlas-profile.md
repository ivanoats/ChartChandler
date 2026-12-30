# ADR-019 · Register an atlas profile for the pending worker

2026-12-30 · Adopted for synthetic trials · [Verification](../brief-trials.md)

The Meridian Reach profile assumes one route layer, geographic inputs transformed to Mercator, PyQGIS or MapLibre, and a 64-item inventory limit. Copper Vale and Juniper Wash have 72 and 75 feature records. An atlas needs an accurate transformation, a print frame and a label policy that accommodates many stops.

Keep MapSpec and the ten v0.3 schemas frozen. Derive four contracts from a versioned [local profile](../../spec/v0.3-atlas/profile.json). The profile binds the UTM transformation, required feature inventory, feature-to-symbol mapping, supported denominators, layouts and actual adapter. The four changed records require `contract_profile` equal to `atlas-1`. Feature arrays have a 128-item ceiling. Other contracts retain the original v0.3 schema. Resolve the profile only from a registered draft and the local adapter. The candidate cannot choose its validation rules.

The brief sets a page budget and any minimum ground coverage. The planner tries permitted scales in order of detail. It must cover the route and label every stop across the series. It rejects drift from the approved frame, denominator, palette, budget or page count. The browser uses the same projected geography with variable zoom. The renderer can place leaders during its bounded layout search. This selection happens before independent inspection. These pending jobs cannot automatically accept or repair a failed proof.

[ADR-018](018-pending-worker.md) still governs the seven checkpoints and approval boundary. A6 independently defines the expected scale, source, treatment, count and physical layout for each new case. Require verified pairs before assembling a review. General intake, review authority and new source rights remain outside this trial.
