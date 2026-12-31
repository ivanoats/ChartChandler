# ADR-038 · Respond to stream visibility concerns

2026-12-31 · Experimental decision for detached synthetic print proofs

The [first paired trial](../ai-cartographer.md#observations-from-the-first-paired-run) passed all machine checks after label repair. Four label backgrounds still interrupted streams. The reader task depends on seeing where the trail bends relative to those streams.

Extend [ADR-037](037-ai-proofs.md) for an expressly requested color print series with water. Bind `stream_review` to the draft before approval. A model cannot enable it. Keep ordinary proofs, worker repair policy, pilot treatments, independent checks and acceptance authority unchanged.

Start from leader placement. Require all nine machine checks to pass before seeking visual feedback. Keep each critic session independent. A concern and a measured issue must occur on the same sheet to offer a revision. This test cannot establish that the concern refers to that exact issue. Give the cartographer the findings and measurements so it can weigh the tradeoff or stop.

- Where a label covers a stream, allow a bounded placement search that keeps label backgrounds clear of streams.
- When labels cover streams or the trail or a symbol hides a crossing, also allow open stop rings and foreground streams. Match the key to the map.
- After rings, allow a narrow pale edge and fewer short leaders at crowded crossings. Flag a crossing within a stop radius or where over 8 pt of stream inside an 8 pt radius lies within 2.5 pt of the trail. These are heuristics for this print treatment.

Keep positions, features, type, page count and scale fixed. Rerun independent checks and fresh visual reviews on each revision. Permit at most two changes. Never infer a readable bend from a blue pixel or a successful check. Leave owner review and repeatability open.
