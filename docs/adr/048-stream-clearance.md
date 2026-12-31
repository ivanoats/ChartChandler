# ADR-048 · Protect streams and identify printed labels

2026-12-31 · Proposed · Extends [ADR-047](047-local-agent-trials.md)

## Context

An entire sheet of names can move when a collision affects only two stops. A replacement that frees those stops can hide a stream elsewhere. Separately, a critic reading the right name can still return a different feature ID. We need separate measurements of placement and feature identification.

## Decision

Add the optional `stream_clearance` flag to the intake requirements schema. Only `true` is valid when present. Require a standard synthetic print request with water. Exclude neutral imprints, pilot material and the separate stream review and inset experiments. The answer becomes part of the proposal, MapSpec and approval hashes. Omission preserves earlier layouts, including replay.

Use the actual label backing at the requested type size. Search nearby direct positions and short leaders. Protect the route, stop symbols, name association and frame. Prefer to keep a safe original position. Try stream-clear solutions before allowing partial interference. Retain the earlier layout for independent checks if the bounded search fails. A targeted repair moves at most its named stop and must have a clear backing. Geographic coordinates, label text and symbols stay fixed. Record the renderer option in the version manifest.

The new local screen pairs ordinary and stream-aware placement on two additional public synthetic landscapes. Both use the same printed-name critic. Each treatment has a rules control with the same draft. Compare changes in stream obstruction separately for rules and local repairs. Neither task is a hidden evaluation case.

Only this new screen adds a sheet-specific index of printed stop names and approximate label centers to the local transport. Derive centers from the hashed PDF in percentages of the complete sheet, matching the raster provided to the critic. The model may select one visible name, a general feature, clear or abstain. Decode an unambiguous name to the approved stop ID. Contradictory names or page references on a concern produce an abstention. Preserve both the wire answer and decoded finding. Never send the evaluator’s fault list. The worker replays the same existing contracts.

## Boundaries

A distinct protocol digest, proposal version and grounding marker separate the screens. Local installations with a runner index must identify the selected nested manifest, with identical configuration and payload layers. Another listed runtime is outside the proposal. [ADR-045](045-paid-model-access.md) governs approval. No hosted calls, publication or acceptance. The screen remains at zero provider cost.

A clear backing does not guarantee unambiguous leader lines. A matching feature does not establish that the critic described the right fault. Keep the individual sheets, missing candidates, abstentions and false alarms visible. Only a person can accept a map.
