# ADR-049 · Keep roads and streams visible on printed maps

2026-12-31 · Proposed · Extends [ADR-048](048-stream-clearance.md)

## Context

A stop name can move off a stream and obscure the road that a reader uses to locate a crossing. Moving it farther away can also leave a long leader that looks like part of the road or follows the stream. A count of clear names alone misses both problems.

## Decision

Add `road_clearance` to the [intake requirements](../../spec/intake/requirements.schema.json). Its only permitted value is `true` and it requires `stream_clearance: true`. Both options are off by default. The existing restrictions on stream clearance still apply. The combined choice travels in the original answers, proposal digest and reviewed MapSpec. A change requires a fresh draft and approval. Preserve the existing placement algorithm for requests without the new field, including replay of the paired trials.

Use the full label backing when checking both networks. Preserve the trail, point symbols, frame, type and name association. Prefer short connections with few crossings and avoid tracing along a waterway. Keep the search finite. Record the requested renderer version and any fallback. A failed search must leave every stop available to the independent evaluator. Keep the repair budget and review authority unchanged.

## Evidence and limits

Measure labels and leaders in the delivered PDF against independently projected road and stream geometry. Inspect each sheet, including the longest leader and any crossing near another stop. Compare the same geography, scale, frame, type and layer selection. These measurements cannot establish reader preference. No model access or owner decision follows from selecting this option.
