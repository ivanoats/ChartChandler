# Architecture decision log
Commit ids in this log and in older records refer to private history from before the public release.

Date: 2026-12-27. Accepted means implementation direction for local prototype, not verified production readiness. Conditional choices have measurable spike gates.

| ID | Decision | Status | Revisit |
|---|---|---|---|
| [ADR-001](adr/001-local-stack.md) | TypeScript/Next.js studio, FastAPI/Python backend | Accepted direction | S1 |
| [ADR-002](adr/002-contracts.md) | Schema authority, approval and shared intent | Accepted | S2 |
| [ADR-003](adr/003-orchestration.md) | SQLite durable worker; conditional LangGraph | Accepted baseline; LangGraph provisional | S3 |
| [ADR-004](adr/004-renderers.md) | PyQGIS and MapLibre adapters, independent outputs | Provisional | S4/S5 |
| [ADR-005](adr/005-quality.md) | Independent evaluator, artifact-level gates | Accepted | S6 |
| [ADR-006](adr/006-local-security.md) | Local-only, zero-spend, no remote Git | Accepted; amended by ADR-045, ADR-060 and ADR-073 | S7 |
| [ADR-007](adr/007-toolchain.md) | pnpm/uv, native GIS isolation, lock files | Provisional | S1/S4 |

Supersedes the informal v0.1 decisions in archive/architecture-v0.1.md; independent QA, approval, adapter boundaries and no licensing decision retained. Record changes as new ADRs, never silently alter historical decisions. Owner still to decide licensing, model vendor, data permissions and the details of hosting. [ADR-073](adr/073-hosted-target.md) settled on 2027-01-02 that a hosted version is a target.

## Prototype disposition on 2026-12-27

[ADR-008](adr/008-synthetic-benchmark.md) records the synthetic benchmark, separate CLI approval and paired evidence. It applies to local test fixtures only. The [spike report](progress.md) covers S1 through S8. Keep the SQLite worker, native PyQGIS and static GeoJSON adapter for this workload. Retain the original ADRs and revisit the provisional choices for additional media, data volumes and operating systems.

## Local guidebook proof on 2026-12-27

[ADR-009](adr/009-local-guidebook.md) adds a reusable field guide template, a pinned synthetic archive and a local-grid web viewer. It preserves the independent sibling jobs and review policy in ADR-008. The geographic MapLibre path remains unchanged. See the [guidebook workflow](guidebook.md).

## Comparing guide editions on 2026-12-27

[ADR-010](adr/010-guide-editions.md) extends ADR-009 with separately identified editions, scale-dependent web labels, repeatable comparison views and independent checks that the mapped geography remains fixed. The [review workflow](guidebook.md#compare-editions) keeps the original proof available.

## Bounded repair on 2026-12-28

[ADR-011](adr/011-bounded-repair.md) records a local rendering loop with preserved candidates, shared retry limits and independent re-evaluation. Its first policy covers atlas name placement only.

## Geographic atlas planning on 2026-12-28

[ADR-012](adr/012-route-atlas.md) describes the shared UTM sheet plan and synthetic GeoJSON registry. The existing MapSpec and Larchwater controls remain unchanged.

## Local v0.3 reconciliation · 2026-12-29

The [handoff assessment](handoff-v0.3.md) preserves the original numbering and separates the new scope from deployed behavior. The following records govern local experiments. Wider integration depends on evidence.

| Package | Local decision | Scope |
|---|---|---|
| 008 | [013 · Intent contracts](adr/013-intent-contracts.md) | S9, isolated from the existing worker |
| 009 | [014 · Cartographic registry](adr/014-cartographic-registry.md) | Proposed for S10–11 |
| 010 | [015 · Review authority](adr/015-quality-authorities.md) | S9 boundary, S6/S12/S14 pending |
| 011 | [016 · Research provenance](adr/016-research-provenance.md) | Proposed for S13–14 |

The isolated [S9 contract inventory](../spec/v0.3/versions.json) was frozen in `dbf2ee3`. [Verification evidence](progress.md#handoff-and-contract-freeze--2026-12-29-pacific) covers structural parity and independent binding checks. Existing execution continues under the original contracts.

### Accepted companion to the frozen run · 2026-12-31

[ADR-036](adr/036-advisory-provenance.md) records the owner’s approval of a separate offline record for E4. It binds optional advice to an unchanged v0.3 run. The existing QA and human review authorities continue to use only frozen evidence.

## Synthetic comparisons · 2026-12-29

[ADR-017](adr/017-synthetic-comparisons.md) records the scope of the [S10–S12 trials, pending export and S14 replay](experiments.md). Single-plan execution remains the default. Independent inspection, comparison and replay do not grant acceptance.

[ADR-034](adr/034-palette-measurement.md) ranks new atlas comparisons by CIEDE2000. The evaluator checks both color metrics and replays earlier plans on their original CIE76 scale.

## Active synthetic worker · 2026-12-29

[ADR-018](adr/018-pending-worker.md) extends [ADR-017](adr/017-synthetic-comparisons.md) with opt-in checkpoints through independent QA on the two Meridian Reach fixtures. [Recovery and review checks](worker-v0.3.md) cover the active path. The default worker, operator approval and legacy review protocol keep their existing roles.

## Atlas trials · 2026-12-30

[ADR-019](adr/019-atlas-profile.md) registers six paired reader tasks under the [atlas profile](../spec/v0.3-atlas/profile.json). The [trial report](brief-trials.md) covers scale choice, physical frames, independent verification and remaining limitations. Existing v0.3 records and Meridian Reach review behavior remain unchanged.

## Open intake · 2026-12-30

[ADR-020](adr/020-open-intake.md) introduces a pre-approval design proposal from reader needs, a sheet budget and a pinned route or custom extent. The [planner](intake.md) ranks feasible layouts and asks for revisions when constraints conflict. No additions to the approved source list, worker profiles or review authority.

## Proposal execution and repair · 2026-12-30

[ADR-021](adr/021-planned-repairs.md) adds separately reviewed print and web MapSpecs and a distinct v0.3 worker for eligible proposals. [The trials](proposal-trials.md) preserve complete candidate evidence across bounded label repairs and an interrupted process. Existing synthetic benchmarks and review authority are unchanged.

## Candidate review and recovery · 2026-12-30

[ADR-022](adr/022-candidate-review.md) adds offline review and explicitly confirmed, replayable owner receipts to the planned synthetic atlas workflow. [Revision drafts](human-review.md) preserve the exact request and response and require new approval. The worker keeps its original evidence and terminal state.

[ADR-033](adr/033-rubric-reliability.md) adds separate synthetic score records and paired agreement estimates for the original nine dimensions. Owner receipts and independent vetoes remain unchanged.

## Core and renderer licensing · 2026-12-30

[ADR-023](adr/023-apache-core-gpl-adapter.md) applies Apache 2.0 to the core. The [separate GPLv3 adapter](../adapters/qgis/README.md) and [PDF migration](adr-023-verification.md) passed local synthetic checks. Distribution still requires rights and dependency review.

## Planned recovery and authority · 2026-12-30

[ADR-024](adr/024-planned-recovery.md) records between-stage lease handoffs, rejects ambiguous stage adoption and rechecks authority at checkpoint and review commit. The [S14 matrix](s14-recovery.md) covers bounded retries, duplicate claims and process termination on both sides of durable writes.

## Pilot evaluation rehearsal · 2026-12-30

[ADR-025](adr/025-pilot-harness.md) applies [ADR-016](adr/016-research-provenance.md) to a deterministic print baseline, evaluator-controlled map questions and read-only randomized decks. [S13](s13-pilot.md) exercises measurements on generated controls alone. Human study approval remains separate.

## Ledger locks · 2026-12-30

[ADR-026](adr/026-ledger-locks.md) moves review assessment outside the jobs lock, keeps a busy database from failing a job and amends the review locking in ADR-024.

## Bundled atlas typefaces · 2026-12-30

[ADR-027](adr/027-bundled-typefaces.md) replaces the macOS system fonts in the route atlas with [pinned Liberation files](../assets/fonts/README.md). Print and web record the same label typeface. Jobs made with the earlier fonts keep their original check.

## Masked pilot orders · 2026-12-30

[ADR-028](adr/028-masked-pilot.md) revises the [S13 rehearsal](s13-pilot.md) with one synthetic landscape per question, balanced positions across orders, a print imprint bound to the approved request and a verified standalone preview. No human study or comparison is authorized.

## Guided pilot orders · 2026-12-30

[ADR-029](adr/029-guided-pilot.md) rotates four print editions across the same twelve briefs and adds four worked examples on separate areas. Practice stays outside scoring. The [operator comparison](s13-pilot.md) stays outside the neutral preview. Recruitment remains on hold.

## Independent print layouts · 2026-12-30

[ADR-030](adr/030-independent-print-layouts.md) crosses two separately designed page compositions with four editions. Planned print jobs bind the selected treatment. A6 measures its delivered marks. [S13](s13-pilot.md) remains a one-producer software rehearsal with separate matched proofs for the operator.

## S13 rendering and visual cues · 2026-12-30

[ADR-031](adr/031-independent-pipelines.md) adds an independent PDF drawing path and crosses both renderers with both palette and symbol choices. One common raster export keeps PDF resource names outside the reader files. The factory remains a single production condition.

## Independent S13 production stages · 2026-12-30

[ADR-032](adr/032-independent-stages.md) separates survey, label placement and rasterization from the chosen PDF writer. Version 6 crosses the new choices with existing treatments. The pinned Poppler executable is local and optional outside this rehearsal. The reader sees neutral PNGs and the operator retains processing evidence.

## Visual convergence within a brief · 2026-12-30

[ADR-035](adr/035-visual-convergence.md) records a separate operator comparison for guided S13 rehearsals. A6 measures the delivered print marks and preserves exact sheet groups alongside provisional visual clusters. The sealed evidence and reader decks stay unchanged.

## AI cartography experiment · 2026-12-30

[ADR-037](adr/037-ai-proofs.md) isolates AI planning, per-sheet visual critique and bounded label repair from the deterministic worker and owner decisions.

## Stream visibility experiment · 2026-12-31

[ADR-038](adr/038-stream-review.md) lets a separately scoped synthetic proof respond to visual concerns about stream visibility after machine checks pass. The operator must opt in before the draft is created.

## Enlarged crossing details · 2026-12-31

[ADR-039](adr/039-crossing-insets.md) lets Codex select and frame one measured crossing per sheet in the Copper Vale proof. Claude Code reviews each new sheet independently.

## Paired crossing details · 2026-12-31

[ADR-040](adr/040-paired-insets.md) detects sustained crowding beyond a crossing and lets Codex add a second verified detail to the Copper Vale sheet that contains Pine Flats.

## Saved AI answers · 2026-12-31

[ADR-041](adr/041-saved-answers.md) saves each answer before an AI proof uses it, so an interrupted run resumes without asking again.

## Agent stages in jobs · 2026-12-31

[ADR-042](adr/042-agent-jobs.md) adds a kind of print job that records an agent's review and its choice of label repair. It replays saved answers, has a zero spending limit and still stops for a person.

## Reviewed proposal field · 2026-12-31

[ADR-043](adr/043-reviewed-mapspec.md) proposes MapSpec 0.2 for new proposal drafts. It keeps the reviewed plan separate from readable restrictions and preserves 0.1 approvals, revisions and job history.

## San Juan orientation proof · 2026-12-31

[ADR-044](adr/044-san-juan-proof.md) limits the first real-data worker to the owner-approved Census subset and two local drafts. Independent evaluation and a human decision remain separate from permission to use the source.

## Authorized model access · 2026-12-31

[ADR-045](adr/045-paid-model-access.md) permits paid model subscriptions, optional local inference and comparisons between hosted models on synthetic inputs. The software user approves the proposed model and budget before each real run. This changes the paid-model default in [ADR-006](adr/006-local-security.md) and preserves the zero spending limit in [ADR-042](adr/042-agent-jobs.md).

## Visual repair and model budgets · 2026-12-31

The owner confirmed the software user approves the proposed models and one combined budget in USD per map job. [ADR-045](adr/045-paid-model-access.md) records that unit. [ADR-046](adr/046-visual-repair.md) proposes a separate zero-cost worker for targeted sheet repairs, preserving the old triggers, independent vetoes and final human decision.

## Paired local trials · 2026-12-31

[ADR-047](adr/047-local-agent-trials.md) proposes a separately approved, zero-dollar local recorder for two synthetic print tasks. The software user confirms the drafts, roles, exact model revision, repeat count and combined per-job limit. The worker remains replay-only.

## Stream clearance and feature identification · 2026-12-31

[ADR-048](adr/048-stream-clearance.md) proposes an optional print placement constraint and a separate local comparison using printed stop names and sheet positions. The original trial protocol, placement defaults and stored job contracts remain available.

## Road and stream clearance · 2026-12-31

[ADR-049](adr/049-road-clearance.md) proposes a separate print option for keeping stop names off both networks. It preserves the previous stream-only drafts and calls for measuring leader length and crossings on the printed sheets.

## Printed label association · 2026-12-31

[ADR-050](adr/050-label-association.md) proposes keeping a two-word stop name together on a shared background when a single line needs a long or confusing leader. The combined renderer records version 2. The evaluator reads both versions and compares each printed name with its own and neighboring dots.

## Shoreline clearance · 2026-12-31

[ADR-051](adr/051-shoreline-clearance.md) proposes keeping names, their backgrounds and leader casings off open water in version 3 of the combined print renderer. Two adjoining backgrounds let a shoreline remain visible beside a shorter word. Earlier evidence keeps its original checks.

## Stream report on every print map · 2026-12-31

[ADR-052](adr/052-stream-report.md) proposes that the evaluator always name the stops whose labels cover a stream on a print atlas. The report never blocks a map or moves a label. The clearance options still decide that.

## Leader crossings across layouts · 2026-12-31

[ADR-053](adr/053-leader-crossings.md) proposes a second bounded search for combined print layouts. It can move a nearby name to clear a road or stream crossing while retaining dry backgrounds, dry leader casings and existing positive association margins. The independent comparison checks each stop on each sheet.

## Shorter leaders beside two-line names · 2026-12-31

[ADR-054](adr/054-compact-leaders.md) proposes moving two names together after a crossing reduction. Version 5 can fit one word beside another name's shorter row. The independent evaluator requires proof of clearance for each printed word and each background.

## Withheld critic evaluation · 2026-12-31

[ADR-055](adr/055-critic-holdout.md) proposes a local comparison on paired fictional trails. Keep the practice maps separate. Verify a single visible obstruction independently, split the twins between sessions and count misses, wrong targets and false alarms before considering repairs.

## Local critic capture · 2026-12-31

[ADR-056](adr/056-blind-critic-capture.md) proposes an opt-in local recorder for the paired label tests. A separate user decision binds each model and budget. The recorder checks one synthetic image per fresh conversation, consumes each reserved attempt once and delays scoring until both lists finish.

## Matched critic comparison · 2027-01-01

[ADR-057](adr/057-matched-critic-comparison.md) proposes offline comparison of distinct model revisions and the PDF checks on the same assignment. Count correct faults, controls and whole pairs separately. Keep all evidence and conclusions local.

## Concurrent budget rehearsal · 2027-01-01

[ADR-058](adr/058-shared-budget-rehearsal.md) proposes simulating shared reservations in the factory registry. Each request must fit the job and registry ceilings. Unknown outcomes keep their holds. Existing planning records still cannot start a paid job.

## Stop association and route hierarchy · 2027-01-01

[ADR-059](adr/059-visual-critic-screen.md) proposes testing a two-stop tie and a weaker walking route on a separate set of matched maps. Check visible changes in the PDF and image, withhold coordinates from the critic and score each task separately.

## Maps made elsewhere · 2027-01-01

[ADR-060](adr/060-outside-maps.md) sets the Phase 8 boundary. The owner allows a model to see real maps and source code, and allows pushes to GitHub, in Phase 8 jobs only. The software user approves each model run with its file list and confirms each exact push. Ordinary jobs and Phase 7 agents keep synthetic inputs.

## Open map critique · 2027-01-01

[ADR-063](adr/063-open-map-judgment.md) proposes asking for the visitor’s biggest obstacle without suggesting defects or listing place names. Two readers classify the volunteered evidence before comparison with the private key.

## Competition along the walk · 2027-01-01

[ADR-061](adr/061-route-competition.md) proposes isolating sustained competition on one walking leg while keeping the legend and walking symbols fixed. Grade the competing layer and the crowded leg separately and together.

## Print choices for a reader task · 2027-01-01

[ADR-066](adr/066-print-design-alternatives.md) proposes keeping sheet coverage fixed while varying typography, composition, palette, casing, stop symbols and placement. Bind the chosen draft and complete offer separately. Compare actual printed features with source geometry before human review.

## Measured review of outside maps · 2027-01-01

[ADR-062](adr/062-measured-map-review.md) proposes measuring a PDF, image or web map with no spec or source data. It uses its own package and record, lists everything it could not check, and never scores the rubric or supplies acceptance evidence.

[ADR-071](adr/071-map-library-readers.md) proposes reading each map library in its own way. OpenLayers labels are recorded as the map draws them. Google's own map is never read, and only what the page added is checked.

## Geographic grouping at a fixed offset · 2027-01-01

[ADR-064](adr/064-geographic-context.md) proposes testing which point readers choose when an island or woodland visually groups one of two identical symbols with a name. Verify unchanged foreground ink and compare each choice with the same map without that grouping.

## Cartographic skills · 2027-01-01

[ADR-069](adr/069-cartographic-skills.md) proposes six versioned, locally readable guides for agent-assisted design, specialist checks, independent critique and reader preference. The worker and approval flow stay unchanged.

## Worker maintenance

[ADR-065](adr/065-worker-maintenance.md) proposes versioned registries, private worker diagnostics, exclusive review export and confirmation of exact interrupted enqueue folders.

## Print alternatives and clearance · 2027-01-01

[ADR-067](adr/067-press-clearance.md) proposes carrying explicit clearance requirements through print design, approval and repair. The evaluator checks painted label edges and actual casings. The owner confirmed the repair boundary. Type size, line weight, color and frame position stay fixed after approval. Suggest a new draft for those changes.

## Reader preference · 2027-01-01

[ADR-068](adr/068-print-preference.md) proposes a separate offline comparison of verified print proofs. Keep the key private, hold back results until completion and preserve every approval and QA gate.

## Hosted version · 2027-01-02

[ADR-073](adr/073-hosted-target.md) makes hosting a product target beside the local version, on the owner's decision. Each build step, provider, monthly cost and deployment still needs the owner's approval.
