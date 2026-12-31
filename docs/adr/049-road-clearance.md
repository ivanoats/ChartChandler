# ADR-049 · Keep roads and streams visible on printed maps

2026-12-31 · Proposed · Extends [ADR-048](048-stream-clearance.md)

## Context

A stop name can move off a stream and obscure the road that a reader uses to locate a crossing. Moving it farther away can also leave a long leader that looks like part of the road or follows the stream. A count of clear names alone misses both problems.

## Decision

Add `road_clearance` to the [intake requirements](../../spec/intake/requirements.schema.json). Its only permitted value is `true` and it requires `stream_clearance: true`. Both options are off by default. The existing restrictions on stream clearance still apply. The combined choice travels in the original answers, proposal digest and reviewed MapSpec. A change requires a fresh draft and approval. Preserve the existing placement algorithm for requests without the new field, including replay of the paired trials.

Use the full label backing when checking both networks. Preserve the trail, point symbols, frame, type and name association. Prefer short connections with few crossings and avoid tracing along a waterway. Keep the search finite. Record the requested renderer version and any fallback. A failed search must leave every stop available to the independent evaluator. Keep the repair budget and review authority unchanged.

## How the search works

Try direct labels within 16 print points and straight leaders up to 90 points. Exclude candidate rectangles touching either centerline buffered by 1.6 points. After scoring, keep up to 48 spatially distinct positions per stop and try additional attachment points on their near edges. Charge for line length, each contact with a road or stream, running close to linework and covering open water. Long lines incur an extra penalty beyond 45 points. These are design heuristics.

Place the most constrained stop first. Eliminate conflicting positions for all remaining stops and prune combinations that cannot improve the current sheet. If the 5,000-visit budget cuts off the search, record `limited:best` for the best complete layout found or `limited:retained` when no complete layout was found. If all available choices fail, record `no-fit:retained`. Both retained outcomes keep the original positions. Normal placement checks still apply. The two existing repair actions try direct alternatives and a finer grid with leaders respectively. A targeted move can only change its named stop.

## Evidence and limits

Measure labels and leaders in the delivered PDF against independently projected road and stream geometry. Inspect each sheet, including the longest leader and any crossing near another stop. Compare the same geography, scale, frame, type and layer selection. These measurements cannot establish reader preference. No model access or owner decision follows from selecting this option.
