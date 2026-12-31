# Chart Chandler architecture v0.2

The original design below describes the starting point. See [ADR-008](adr/008-synthetic-benchmark.md) and [current implementation](progress.md) for verified behavior. The API serves drafts, read-only job status, replayable events and checkpointed previews. CLI commands own approval, work and cancellation. Benchmark review stays outside individual jobs.
The public repository contains the source for a general-purpose local factory. Running it requires no client data, cloud deployment or paid service.

## Current rendering boundary

Under [ADR-023](adr-023-verification.md), the Apache-2.0 factory measures type and composes vector pages with ReportLab. The independent evaluator inspects delivered PDFs and pixels. The native renderer is a separate GPL-3.0-only program. The factory checks its capabilities, stages a [map-batch-1 job](../adapters/qgis/README.md) and verifies the declared output files before checkpointing them. The adapter receives no approval record or job ledger.

## System boundaries

- TypeScript Next.js App Router studio, React, accessible native controls, MapLibre GL JS preview. Server-side API proxy, loopback binding, no direct browser access to Python. Astro is an optional future content/marketing site. Output web maps are independently packaged static apps (Vite/MapLibre), not the factory studio.
- Python FastAPI/Pydantic application boundary, uv, separate job worker; no long-running renders inside HTTP requests. Shared JSON Schema Draft 2020-12 is the source of truth; validate with Python jsonschema and Ajv 2020 in TypeScript, generate TypeScript types after parity spike.
- Python geospatial pipeline: GDAL/OGR, GeoPandas, Shapely, pyproj; use GeoPackage and GeoJSON as exchange formats. PyQGIS is an isolated renderer process using QGIS-managed Python and pinned fonts/PROJ data. Do not pip-install QGIS into the ordinary API environment. PMTiles/Tippecanoe optional for large web datasets; MapLibre serves GeoJSON for small jobs. OpenLayers is a candidate for richer editing/projection use cases; no mandatory second renderer.
- SQLite job registry on local disk; one dispatcher/one renderer initially. Filesystem immutable artifacts, atomic staging/rename, SHA-256, durable events, explicit checkpoint. No PostGIS, Redis, Kubernetes, remote object storage or hosted model dependency in MVP.
- Provider-neutral model interface; optional model proposes clarifications, plan, style/repair. Deterministic validation and tool allowlists remain authoritative. No arbitrary generated scripts or shell execution. LangGraph may coordinate adaptive reasoning within a stage after its spike; never owns the job ledger.

```mermaid
flowchart TD
  U[Requester] --> S[Next.js studio / CLI]
  S --> A[FastAPI contracts]
  A --> D[(SQLite job state)]
  D --> W[Separate Python worker]
  W --> I[Intake / planning / design]
  W --> G[Geospatial pipeline]
  G --> P[PyQGIS print/GIS adapter]
  G --> M[MapLibre static web adapter]
  P --> F[Immutable artifact directory]
  M --> F
  F --> Q[Independent evaluator]
  Q --> D
  D --> S
```

## Contracts and lifecycle

Preserve MapSpec v0.1 exactly; each spec targets one medium. For a multi-output job group, use linked independently approved sibling specs referencing shared input snapshot and style profile; migrate to explicit multi-output schema only via ADR. Do not equate status=approved in a JSON file with owner authorization. Approval is a separate record binding immutable stored spec hash, approved input rights, budget, identity and timestamp; changing scope invalidates it. v0.2 draft registry computes SHA-256 of canonical Python JSON bytes; only server hashes are authoritative. Upgrade canonicalization/version before distributed hashing. A0 owns proposals for MapPlan, SourceManifest, DesignPlan, RunManifest and QAReport JSON schemas.

API foundation: GET /health, GET /v1/drafts, GET /v1/drafts/{id}, POST /v1/drafts (draft only, 201). Invalid schema 422; unknown id 404. Execution disabled. Planned: approve, enqueue, job status, event stream (SSE with cursor), cancel, artifacts, independent evaluation endpoints. No publication endpoint. Studio server fetches the loopback draft list. Future write proxy needs origin/CSRF and payload size enforcement. API not authenticated, never expose off-device; production access requires a separate ADR. Local user and process are trusted only for prototype; use a least-privilege sandbox for data/model tools, access allowlists, resource limits; retrieved text is untrusted.

State: DRAFT -> NEEDS_APPROVAL -> APPROVED -> SOURCING -> DESIGNING -> RENDERING -> EVALUATING -> ACCEPTED -> PACKAGED. Failure states BLOCKED, FAILED, CANCELLED; repair returns to earliest affected stage, bounded. No bypass of evaluator. Worker claims job with transactional lease and heartbeat; expiration allows recovery after verifying prior input and artifact hashes. Idempotency key derived from job, approved spec hash, stage, input manifest hash and adapter version. Journal stage result and events in SQLite transaction; artifact writes go to unique attempt directory, validate, fsync/atomic rename before DB commit. Crash between rename and commit: reconcile by hash or quarantine, never blindly rerender side effects. Keep valid prior output, distinguish candidate vs accepted. Cancellation cooperative with subprocess terminate/kill after deadline; checkpoint and do not publish partial output. Retries limited to transient errors; missing rights, unknown cost, malformed geography block. No paid calls by default; zero budget, 1200 s target, two repairs per stage, five total.

Planned artifact tree: runs/<job-id>/spec.json, approval.json, sources.json, design.json, attempts/<attempt-id>/{manifest.json, artifacts/, evaluation.json}. Job IDs server-generated; reject traversal and symlink escapes, never open user URI without source policy. Record tool versions, source hashes, CRS, attribution, output paths, file checksums, QA evidence. Evaluator receives immutable inputs and candidate output read-only, writes its own report. Human review of visual meaning required for benchmark.

## Development and operations

One monorepo: apps/studio, services/factory, spec, tests, fixtures, docs. Local-first on macOS; Python API and native QGIS may use distinct environments. Pin actual tested versions and dependency locks, Node LTS, pnpm, uv; record Apple Silicon and Linux test results. The pnpm and uv lockfiles are verified for this Mac. Native applications require separate checks. Local CI-equivalent commands before any remote CI. Only create local branches/worktrees after owner decides local repository setup; no GitHub actions now. Keep credentials/data out of source. Tests: contract, unit, integration, fault injection, browser/a11y, artifact-level evaluation; renderer reference fixtures frozen and controlled by A6. No deployment or live model. See ADL, ADRs and work orders.

## Local field guides

[ADR-009](adr/009-local-guidebook.md) extends the synthetic worker with sibling field guide jobs. See [the guide workflow](guidebook.md) for the source archive, plan, native map plates, monitored PDF compositor, engineering-grid web viewer and independent comparison. The original single-route adapters still handle the earlier fixtures.

## Route atlases and repair

[ADR-012](adr/012-route-atlas.md) adds a projected sheet plan for registered routes. The [atlas workflow](atlas.md) uses the existing approval, job and evaluation boundaries. Under [ADR-011](adr/011-bounded-repair.md), the worker can return from evaluation to rendering with a new placement strategy. It archives the prior render and report together, records the decision and charges the shared retry counters before continuing. The Studio can compare current and archived sheets from the same job. A changed brief requires fresh approval.

## Versioned contracts

The [v0.3 work order](contracts-v0.3.md) extends the local prototype. The original API plan above predates the read-only job, preview and event routes. Draft creation remains the only HTTP write. CLI approvals and SQLite continue to govern execution under the original schemas. [ADR-013](adr/013-intent-contracts.md) isolates the new records from these paths. See [reconciliation](handoff-v0.3.md) for numbering and migration boundaries.

## Local intake

[ADR-020](adr/020-open-intake.md) adds a stateless calculation. Studio serves `/plan` and forwards same-origin JSON through `POST /plan/propose` to the fixed loopback `POST /v1/proposals` endpoint. The CLI calls the same planner without opening the job registry. Both use the [proposal contract](../spec/intake/proposal.schema.json). The planner reads only registered local sources or computes coverage from supplied bounds. Draft creation remains the only persistent HTTP write.

## Reviewable proposals

Under [ADR-021](adr/021-planned-repairs.md), Studio can also send an unchanged proposal through `POST /plan/drafts` to the local `POST /v1/proposal-drafts` calculation. The CLI exposes the same conversion through `proposal-drafts`. Registration and approval stay separate. The planned worker keeps three shared checkpoints for source, design and selection. Each candidate has four more for rendering, candidate identity, independent evaluation and v0.3 evidence. Previous attempts remain addressable by numbered suffix.

For planned synthetic jobs, [ADR-022](adr/022-candidate-review.md) adds a CLI-only decision record keyed to the job and exact candidate, separate from the worker state. The job ledger stores the receipt. The draft registry stores an optional successor linked to the request by receipt hash. Neither the browser nor the repair worker grants owner authority.

[ADR-024](adr/024-planned-recovery.md) distinguishes a planned lease takeover between stages (`resume`), an incomplete callback (`retry`) and adoption of a durable intent (`recover`). A receipt writer takes the jobs lock first and briefly reserves the draft registry during final verification and commit. See [S14 recovery](s14-recovery.md).

[ADR-025](adr/025-pilot-harness.md) adds three local pilot commands before the normal CLI opens its registry. The planner receives requirements only. A6 keeps question keys separate. Each rehearsal records a frozen plan, executes approved synthetic test jobs in a new registry, checks final evidence and exports read-only decks. Verification reads a separate manifest pin and reconstructs the evidence and decks in a temporary copy.

Under [ADR-028](adr/028-masked-pilot.md), planned print intake can request a neutral imprint. The worker verifies the request before rendering, and the evaluator checks the PDF and PNG imprint separately from the factory’s private provenance. The version 2 pilot adds one distinct landscape per task. The local `pilot-preview` command replays a verified run and copies a single regenerated order to a neutral directory.

[ADR-029](adr/029-guided-pilot.md) adds a neutral print edition to the approved requirements. The renderer measures and paints the selected fonts and symbols. A6 checks the delivered artwork against independent expectations. S13 version 3 creates 48 scored candidates and four separate worked examples through the planned worker. Only the 48 scored assignments enter the generated measurement controls. Replay verifies both assignments, both operator pages and all four exported orders before copying one standalone viewer.

[ADR-030](adr/030-independent-print-layouts.md) separates the overview or series frame from its position and supporting graphics on the physical page. Two independent subclasses of the print canvas compose approved sheets. The evaluator reconstructs the frame and measures symbols against its own expected coordinates. Version 4 binds order, composition and edition in the operator records. Reader files omit the design names. The matched Copper Vale proofs use a separate registry and no private task inputs.

[ADR-031](adr/031-independent-pipelines.md) keeps geometry and placement in the atlas planner. Planned neutral editions can send the same geographic inputs to ReportLab or to Press, which measures standard PDF fonts and writes its own vector marks. Palette and symbol selection are independent of that dispatch. Version 5 freezes all three choices per job. Independent checks inspect the delivered pages and their registered adapter. Reader export shares the pinned rasterizer and excludes private PDFs. Earlier plans replay under their own versions.

[ADR-032](adr/032-independent-stages.md) binds geographic preparation at proposal time. Survey computes its own projected features and feasible windows, then clips and registers paths in sheet space. Either set of prepared paths can use the original label search or the independent compositor. Both vector writers accept either PDFium or the pinned local Poppler adapter. Candidate checks verify stage identity and decoded page pixels through repairs. Earlier plans retain their versioned replay paths.
