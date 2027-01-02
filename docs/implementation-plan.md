# Chart Chandler implementation plan

Revised 2026-12-31 · The [original vision](research-and-original-plan.md#1-original-request-and-product-vision) is a cartographer who can take a brief, make a map, inspect the result and improve it without prompting at each step. The first synthetic example now runs through two revisions and stops for human review. Keep the existing deterministic factory as a comparison and as the authority for geographic and technical checks.

This plan reconciles the original Linux review at `0c65b58` with [issue #2](https://github.com/ivanoats/ChartChandler/issues/2) and the work merged through `042ae73`. Prioritize the remaining ledger and lease risks while completing the S13 synthetic rehearsal. The four evaluation findings formed a parallel workstream, now [merged](#evaluation-work-alongside-phases-1-and-2). They left release policy unchanged.

## First priority · AI cartography

Use the same fictional trail and reader task throughout. Can walk leaders find each bend relative to a stream on two legible sheets? Compare the original and revised sheets at delivery size. [ADR-037](adr/037-ai-proofs.md) defines the first local experiment.

| Order | Build | Evidence required |
|---|---|---|
| A · Cartographer | Interpret a plain-language brief. Ask about missing facts, recommend a design, explain the tradeoffs and submit structured requirements to the existing planner. | An incomplete brief ends with questions. A supported brief yields reviewable draft files. Only a person can approve an exact draft. |
| B · Independent visual critic | Give a fresh session each rendered sheet and the reader task. Withhold producer reasoning, check results, answer keys and prior critiques. | Record the image digest, observation, location and uncertainty. Demonstrate both a visible defect and abstention. Compare critiques with independent measurements. |
| C · Autonomous repair | Have the cartographer interpret the criticism and measured failures, choose a permitted change, rerender and repeat both checks. Start with label placement. | Retain each attempt. Stop on unsafe changes, unresolved faults, exhausted budget or insufficient evidence. Show a corrected defect and a case requiring human judgment. |
| D · Production integration | Bring the proven loop into a versioned worker with durable advice, cancellation and recovery. Add an approved ChatGPT or Claude connection, cross-sheet review, web screenshots and more design tools. | Resume without duplicate calls or stale decisions. Reject authority drift. Compare time, cost, interventions, errors and reader outcomes with the scripted baseline before changing defaults. |

This experiment is the first working version of [Phase 7](#phase-7--put-agents-to-work-in-the-factory), which stays the plan for normal jobs. A leads to its brief and design agents, B to its review agent, C to its repair agent, and D is step 7.1.

A–C start with opt-in, detached print proofs using a local vision model or an operator-mediated exchange. A shared model with fresh conversations isolates context but can share blind spots. The Copper Vale benchmark pairs Codex and Claude Code through an explicit subscription option. Never send data off-device automatically. Paid model access is authorized as a product requirement in [ADR-045](adr/045-paid-model-access.md), subject to the software user’s explicit approval of the proposed model and budget for each run. CI uses replay only. Keep real datasets and publication out of this milestone. Approval for a changed brief, source, scale, style or feature set requires a new draft.

The [first local trial](ai-cartographer.md#first-synthetic-trial) exercised A–C on one synthetic brief. In the [stream visibility trial](ai-cartographer.md#stream-visibility-trial), Codex responded to Claude Code and cleared four labels from streams. The [enlarged crossing trial](ai-cartographer.md#enlarged-crossing-trial) added scale and framing choices. Claude could trace the Pine Flats bend, but flagged another crossing outside the measured candidates. The [paired trial](ai-cartographer.md#paired-crossing-trial) detected the crowded approach east of Gull Point and added a second detail beside Pine Flats. Next, compare location symbols with exact extent boxes at print size, check how walk leaders trace cropped approaches and test critic abstention on unreadable sheets.

## Supporting work

Keep safety and recovery fixes moving alongside A–C. Finish worker reliability before D. Additional pilot treatments and rubric calibration can wait. Retain the original Linux review at `0c65b58` and the four evaluation findings below as supporting work.

| Sequence | Result | Dependency |
|---|---|---|
| Baseline · S13 | Independently selectable geography, labels and rasterization with matched proofs, attachment checks and sealed replay | Synthetic inputs only, no recruitment |
| 1 · Worker | Read isolation, bounded contention handling, recoverable diagnostics and versioned local storage | Preserve contention, migration and late export tests |
| E1 and E2 · Measurement | Rubric agreement landed in [PR #19](https://github.com/ivanoats/ChartChandler/pull/19) and the second color metric in [PR #20](https://github.com/ivanoats/ChartChandler/pull/20) | Independent tests, synthetic scores only |
| E3 · Diversity | Within-brief comparisons in the operator report landed in [PR #21](https://github.com/ivanoats/ChartChandler/pull/21) | Built on E2 |
| E4 · Provenance | Offline advisory record, approved 2026-12-31, landed in [PR #23](https://github.com/ivanoats/ChartChandler/pull/23) | No live model access |
| 2 · Portability | Font reproducibility, Linux tests, local CI-equivalent checks | Verify remaining gaps after PR #6 |
| 3 · Documentation | Repository rules and link checks landed in [PR #7](https://github.com/ivanoats/ChartChandler/pull/7) | [One-command setup check](../README.md#quickstart) on clean Linux |
| 4 · Studio | Helpful errors, isolation, live status and correct coordinates | [Studio browser checks](../scripts/studio-smoke.mjs) |
| 5 · Simplification | Validated catalog and compatible job policies | [Worker compatibility](architecture.md#worker-policies) |
| 6 · First real map | One licensed, pinned dataset through both media | 5, owner review and explicit dataset approval |
| 7 · Agents | Agents that draft the brief, design the map, review it and repair it, while code draws the geography and a person decides | E4 for the record, E1 and E3 for measurement, and approval of a model and budget before any real call |
| 8 · Maps made elsewhere | [Proposed](#phase-8--review-and-improve-maps-made-elsewhere) review of existing maps, style suggestions for a web map codebase and help with its pull requests | [Boundary](adr/060-outside-maps.md) set. The agent parts wait for 7.3 and 7.6 |
| 9 · Hosted version | [A target](#phase-9--offer-a-hosted-version) since 2027-01-02: invite-only map review on a server beside the local version, with map making later | [Direction](adr/073-hosted-target.md) set. Each step waits for the owner's go-ahead, and the pilot for a provider and monthly cap |

Use feature branches from current main, separate commits and pull requests for review. Keep proof files, private rosters and local records out of Git. No recruitment, human responses or publication of evidence. Apart from the public website, deploy only the hosted version in Phase 9, after the owner approves its provider, cost and launch. Before any real call the software user approves the proposed model and run budget. Offer clearly labeled Fibonacci presets from 3 through 144 USD per map job. CI and automated tests use replay only. Never rewrite historical evidence. Record each changed result with its baseline, reason, tests and limitations. Run the factory suite, type checks, builds and relevant acceptance tests under [CONTRIBUTING](../CONTRIBUTING.md). Treat unavailable coverage explicitly.

## Phase 1 · Worker reliability

The worker now protects late export destinations, reports stage failures and supports [local registry maintenance](worker-maintenance.md). [ADR-065](adr/065-worker-maintenance.md) records the scope. The original regression cases follow.

### 1.1 Verify remaining ledger contention and recovery

[PR #1](https://github.com/ivanoats/ChartChandler/pull/1) introduced plain reads, in-memory review snapshots, live rechecks and busy handling. Keep the rollback journal and the approval protections in [ADR-026](adr/026-ledger-locks.md). The original five-second checkpoint and heartbeat failures are the regression baseline.

- Check every ledger consumer, including the immutable guide evaluator, against the new read hook. A completed guide must be inspectable without opening a writable database.
- Test a held lock longer than five seconds during both a checkpoint and a heartbeat with a longer valid lease. Include exclusive reads, writer reservation and a reader delaying commit. Both workers should finish without repeating the callback when authority remains valid.
- Bound waits by remaining authority. When contention outlives the lease, do not publish a stale checkpoint or mark the job failed. Demonstrate recovery and retain the interruption charges.
- Confirm that preparing a review cannot block an unrelated job. Test review status, a concurrent decision and a destination created during export. Recheck candidate and repeat hashes, authority and lineage at commit. Preserve the S14 race suite and idempotent receipts.

### 1.2 Record why a job failed (from code)

The event keeps a safe stage and reason. A private stack trace records where the failure occurred. Node and Chromium startup failures include setup guidance. See [diagnostics](worker-maintenance.md).

**Done when** a forced failure in each stage can be diagnosed from `status` and that file alone.

### 1.3 Clean up and version local data (from code)

- `enqueue` creates the job folder before the database row, so a crash between the two leaves an orphan folder.
- Cleanup preserves all registered runs, sealed rehearsals, review evidence and unresolved jobs. It requires confirmation of a specific preview.
- The two SQLite registries use version one and can open compatible version zero databases.

The `prune` command lists interrupted enqueues by default. It never initializes an absent ledger.

**Done when** `prune` finds an orphan folder, and a database made by today’s code opens after an upgrade.

## Evaluation work alongside phases 1 and 2

All four milestones merged by 2026-12-31. They left acceptance thresholds and release policy unchanged. The evidence is synthetic, and the rubric’s reliability among human readers remains unmeasured.

| Milestone | Merged | Decision record |
| --- | --- | --- |
| E1 · Rubric reliability | [PR #19](https://github.com/ivanoats/ChartChandler/pull/19) | [ADR-033](adr/033-rubric-reliability.md) |
| E2 · CIEDE2000 alongside CIE76 | [PR #20](https://github.com/ivanoats/ChartChandler/pull/20) | [ADR-034](adr/034-palette-measurement.md) |
| E3 · Visual convergence | [PR #21](https://github.com/ivanoats/ChartChandler/pull/21) | [ADR-035](adr/035-visual-convergence.md) |
| E4 · Advisory provenance | [PR #23](https://github.com/ivanoats/ChartChandler/pull/23) | [ADR-036](adr/036-advisory-provenance.md) |

E3 depended on the color metric from E2, and E4 had its own contract review. The sections below keep the scope each milestone was built to. Later changes must preserve independent vetoes, the four verdicts including unverified, A6 ownership of oracle expectations and blind seeded faults. Work stays in the Apache core. Leave the QGIS adapter unchanged.

### E1 · Measure rubric reliability before calibration

Landed in [PR #19](https://github.com/ivanoats/ChartChandler/pull/19). The [agreement guide](rubric-reliability.md) shows how to run it on generated scores. The [nine-dimension rubric](quality.md) and the four 1–5 pilot constructs are different instruments. The owner decision in [human review](human-review.md) retains its current authority. Synthetic slots cannot establish human agreement.

- Version the 0/1/2 scale with provenance marked provisional and uncalibrated. For the original nine-dimension protocol only, keep every applicable dimension at least 1, mean at least 1.5, no blocking fail and the owner requirement. Keep the four authority decisions under ADR-015 separate. Document applicability, single-reviewer uncertainty and the difference from the pilot scale.
- Store immutable scores keyed by candidate and artifact digest, rubric version, pseudonymous reviewer ID and scoring round. Prevent overwrites, self-pairs and cross-revision pairing. Flag missing applicable scores and disagreements as unresolved for calibration. Keep submissions independent and retain both records. No collection of human data in this phase.
- Report per-dimension paired counts, exact agreement, mean absolute step difference and chance-corrected agreement. Predeclare a coefficient appropriate to ordinal pairs and its weights. Resample whole artifacts with the existing seeded percentile convention. Report null intervals without variation and undefined coefficients when appropriate. Surface paired differences in review output and show “reliability unmeasured” for a single score.
- Verify identical scores, maximum disagreement, a single score, missing dimensions, revision changes and deterministic intervals using generated records. Ensure legacy single-owner decisions, hashes and thresholds do not change. Human calibration requires separate approval.

### E2 · Add CIEDE2000 alongside CIE76

Landed in [PR #20](https://github.com/ivanoats/ChartChandler/pull/20). At the review baseline, [design ranking](../services/factory/chart_chandler/design/registry.py) and [independent color QA](../services/factory/chart_chandler/evaluate/registry.py) used only CIE76.

- Report both ΔE76 and ΔE00 on every measured color pair. Record CIELAB conversion, reference white, formula version and kL = kC = kH = 1. Verify against published CIEDE2000 pairs including blue rotation and hue wrap, plus a neutral pair, a ranking reversal and a tie.
- Version the exploration record and dispatch verification by that version. Use unrounded ΔE00 for new candidate ordering and selection with the same stable baseline tie-break. Round only for display. Preserve the historical scoring path and original measurements in [experiments](experiments.md), including 10.41 ΔE76. Add the equivalents and explain any selection changes side by side.
- Retain existing CIE76 thresholds in CIE76 units and both grayscale lightness checks. A new threshold would need evidence and a separate decision. A6 independently verifies the metric and tests. No change to any blocking rule.

### E3 · Detect visual convergence within a brief

Landed in [PR #21](https://github.com/ivanoats/ChartChandler/pull/21) as a deterministic, offline, read-only evaluator. Group by the same task and geography. Keep the exact sheet-hash grouping. Compare palette roles with ΔE00, corresponding labels and symbols relative to their map frames, and frame positions on the page. Moving a frame alone should count once. State normalization, treatment of missing elements, near-duplicate thresholds and the effective design count definition. Preserve the distances so operators can inspect why candidates clustered.

Show per-brief pairwise summaries, the count of candidates with a close neighbor and effective distinct designs in a new operator report version. Test exact copies, a small hue or label shift, genuinely different layouts, order independence and repeatability. Low diversity prompts inspection only. Keep all results out of reader exports and leave sealed reports unchanged.

### E4 · Review advisory model provenance separately

The [frozen run schema](../spec/v0.3/run-manifest.schema.json) requires a null model. [PR #23](https://github.com/ivanoats/ChartChandler/pull/23) added a separate ADR and versioned successor and retained the frozen validator for old evidence. A deterministic record keeps null. Require model identity, immutable revision, prompt or configuration digest and explicit advisory-only status when populated. Document the digest domain, reject incomplete or malformed advice and prevent it from becoming a QA authority. Phase 7 later extends this record to design and repair decisions. Tests exercise valid, malformed and null examples and replay old fixtures. No model calls or model conditions are authorized.

The owner approved [ADR-036](adr/036-advisory-provenance.md) on 2026-12-31. The [v0.4 example](../tests/fixtures/provenance/valid.json) shows how to bind advice to frozen evidence. Model access is recorded in [ADR-045](adr/045-paid-model-access.md). The software user decides the model and spending limit for each run.

A–C keep separate, advisory-only records for model identity, request and response, candidate and evidence. External handoffs carry unverified attribution. Reject malformed replies before acting. For D, review a successor schema, preserve old validators and replay historical fixtures before enabling model-assisted jobs in the ledger.

## Phase 2 · Tests on Linux and in CI

[PR #6](https://github.com/ivanoats/ChartChandler/pull/6) merged the bundled Liberation 2.1.5 faces, synthetic CI trials, strict skip reporting, Python checks and scheduled dependency auditing. [ADR-027](adr/027-bundled-typefaces.md) documents the compatibility boundary. Preserve earlier hashes for historical profiles.

- Verify the standard print and web atlas on clean Linux and macOS using the same bundled file digests. Do not redistribute proprietary edition fonts. Keep optional S13 tools separate from the standard atlas.
- Exercise both painters, independent label search and geospatial calculations on public synthetic fixtures. A missing pinned macOS Poppler build must fail a requested Poppler run explicitly. Keep the private rehearsal, approval records and answer keys off CI. Record any optional skips narrowly and run those checks on the equipped Mac.
- Check the duration of browser installation separately from Studio and web benchmarks before deciding to cache Chromium. Keep QGIS checks separate and evaluate a pinned scheduled runner without changing the adapter in this workstream.
- Track Ruff, mypy and dependency-audit results against the current lockfiles. Verify reported Pillow issues before acting. Do not treat a historical audit as evidence of current safety.

The [portability checks](portability.md) now share a single entry point with CI. The standard atlas exercises bundled fonts in both media. Native QGIS and the private pilot stay separate.

## Phase 3 · Documentation and repository rules

[PR #7](https://github.com/ivanoats/ChartChandler/pull/7) merged the updated [agent instructions](../AGENTS.md), [architecture](architecture.md) and [status page](status.md). It separated local proof references from repository links and added a CI check for Markdown targets and headings. Keep those checks and the distinction between status and dated evidence.

The [quickstart](../README.md#quickstart) uses uv 0.12.5 or later to install Python 3.12.14 from scratch. A separate [Ubuntu job](../.github/workflows/ci.yml) tests that minimum and uv 0.14.0 using only managed Python and an empty cache. It runs the [setup check](../scripts/verify_setup.py) offline and exercises both saved HTML examples. See the [version boundary and reproduction notes](progress.md#phase-3-quickstart--2026-12-31-pacific).

## Phase 4 · Studio and web map

| Item | Implemented behavior |
| --- | --- |
| 4.1 Preview errors | An unreachable API returns a plain 502. Missing previews retain 404. Invalid bundles return 422. The planner keeps answers for retry. |
| 4.2 Live status | The selected run follows the event stream through stages, retries and terminal reasons. Completed renders and reports refresh automatically. |
| 4.3 Preview isolation | Both preview formats use script-only sandboxed frames and a restrictive response policy. |
| 4.4 Available areas | Studio offers Copper Vale and Juniper Wash. The CLI retains planning-only custom rectangles. |
| 4.5 Coordinates | The [web map](../apps/map-export/src/coordinates.ts) reads longitude first, displays latitude first and uses the correct hemisphere on either side of both axes. |
| 4.6 API address | One server setting, `CHART_CHANDLER_API_URL`, accepts only a loopback HTTP origin. |

The [web checks](../scripts/check_portability.py) run the production Studio against a temporary registry in Chromium. They exercise planning, disconnected operation, recovery, a failed job and a finished job. See [Phase 4 evidence](progress.md#phase-4-studio--2026-12-31-pacific).

## Phase 5 · Simplify the factory

The [source catalog](atlas.md#register-a-synthetic-route) supplies producer settings and Studio choices. The evaluator maintains independent expectations. A field-by-field test checks for drift. An ordinary synthetic route needs one registration, one GeoJSON file and independently verified controls.

The four [worker policies](architecture.md#worker-policies) share checkpoint, recovery and repair code. All four still serve distinct workflows. Keep each available for new and interrupted jobs. The journal used only in tests now lives with those tests. The runner and contract validators share canonical bytes and hash functions.

New Studio and CLI drafts carry the reviewed proposal in [MapSpec 0.2](adr/043-reviewed-mapspec.md). Existing profiles retain their original format. Installed Python packages stop before accepting web work that requires the checkout and Chromium.

**Acceptance** requires matching historical hashes, new-source coverage and recovery from old checkpoints. See [Phase 5 evidence](progress.md#phase-5-factory--2026-12-31-pacific).

## Phase 6 · First real map

The owner approved the [San Juan subset and its terms](salish-sources.md) on 2026-12-31. [ADR-044](adr/044-san-juan-proof.md) scopes the first map to a local orientation proof. Human review of the synthetic pair remains a separate open gate.

1. Choose a dataset with a clear open license, and record its source, date, license, required credit and hash.
2. Import it as a pinned local file. Do not add live downloads yet.
3. Handle broken shapes, missing names, mixed coordinate systems, large files and labels in other scripts.
4. Write the evaluator’s expected results from the original data, before looking at the rendered map.
5. Produce print and web versions, then have someone other than the author review them.

The public worker accepts only these two drafts. The ordinary runner policies still require synthetic inputs.

**Done when** both versions pass the independent checks, show the right credit and have a recorded human decision.

## Phase 7 · Put agents to work in the factory

The factory should coordinate agents to design, review and repair maps. Normal jobs still use rules. The separate [AI cartographer](ai-cartographer.md) tries agents on fictional proofs. A person decides whether a map is good.

Code keeps drawing the geography. An agent chooses how the map looks and what to fix, never where something is or what it is called.

The [replay workflow](visual-jobs.md) implements a bounded first pass under [ADR-046](adr/046-visual-repair.md). The user approves the proposed models and a combined USD cap per map job. Only a $0 replay can run. Intake and design use local rules, critique and repair use saved answers. The [public screening protocol](../fixtures/oracles/agent-trials.md) defines controls before any live trial. Automatic repair stays within label placement and leaders. Free-form design, measured model benefit and human comparisons remain open.

### Phase 7 checkpoint · 2027-01-01

Live model experiments in **7.6** are paused. The [offline reader](preference.md) now compares the [7.3 print designs](visual-jobs.md#compare-print-designs), clearance workflows and repairs without revealing their assignments. The [leader comparison](progress.md#shorter-leaders-on-juniper-wash--2026-12-31) improves the rules that a repair can use. An agent still has to beat this stronger baseline.

| Step | Working on synthetic maps | Still open |
| --- | --- | --- |
| 7.1 · Boundaries | Versioned visual jobs, saved answers, recovery, user-approved model and budget, [shared reservation simulation](visual-jobs.md#rehearse-concurrent-reservations), independent veto | Live dispatch in normal jobs and enforcing paid limits |
| 7.2 · Brief | Quoted requirements, questions, Studio confirmation and manual-entry parity on the [rehearsal](progress.md#phase-7--synthetic-print-rehearsal--2026-12-31) | Broader language, places and independent test cases |
| 7.3 · Design | [Versioned print choices](adr/066-print-design-alternatives.md) with bounded design fields, PDF comparison and independent source checks | Reader preference and time savings belong to 7.6 |
| 7.4 · Review | Replay of localized findings, a separate approved local capture path and stream interference reporting | Reliable detection on withheld faults and clean sheets |
| 7.5 · Repair | [Clearance-aware print alternatives](adr/067-press-clearance.md), alternate placement and leaders with independent recheck and fallback | Human preference and measured benefit belong to 7.6 |
| 7.6 · Evidence | [Blind print comparisons](preference.md), paired synthetic screens, per-stop comparisons and a [withheld critic set](critic-holdout.md) with a vector baseline and [local recorder](critic-holdout.md#capture-a-local-critic) | Model performance on withheld cases, blind preference and human time per map |

The [obstruction screen](critic-holdout.md) and [visual screen](visual-holdout.md) each pair 12 unseen maps containing known defects with clean controls. The second measures ambiguous stop association and weak route hierarchy without giving the critic coordinates. The [route competition screen](route-competition.md) adds 16 pairs with one fixed legend and a specific leg and competing layer to identify. The [open critique](open-map-judgment.md) asks for one priority across three route families without naming the defects. The [geographic context study](geographic-context.md) measures the actual point choice while holding label position fixed. Measure missed defects, wrong targets and false alarms before attempting repair. A separate repair comparison must check new faults and retained improvements. Each model needs its own approved proposal and USD cap. Keep the same assignment and prompts across models, with one isolated turn per map. Compare results only after both lists finish.

```mermaid
flowchart TD
  A[Plain-English request] --> B[Brief agent]
  B --> C{You confirm the requirements}
  C --> D[Design agent]
  D --> P{You approve the exact draft}
  P --> U{You approve models and USD per map job}
  U --> R[Code draws the map]
  R --> E[Independent checks, code]
  E -->|pass| V[Review agent]
  E -->|repairable fault| F[Repair agent]
  E -->|any other fault| H
  V -->|problem it can name| F
  F -->|allowed change| R
  F -->|limit reached or outside the approval| H
  V -->|nothing left to fix| H{You decide}
  H -->|revise the requirements| C
```

### Who does what

| Part | Decides | Cannot |
| --- | --- | --- |
| Brief agent | What the request asks for | Supply coordinates or guess a missing answer |
| Design agent | Layout, color, type, symbols, emphasis and which names matter most | Change a feature, name, position, source or scale |
| Drawing code | Nothing. It draws the approved geography and design | |
| Independent checks | Whether the map is correct. A failure is final for that version | Be overruled by an agent |
| Review agent | What looks wrong or hard to read, and whether to send the map back | Pass a failed check or approve a map |
| Repair agent | Which allowed change to try next | Go beyond the approved limits |
| Software user | The requirements, exact draft, proposed models, total USD per map job and final map decision | |

### 7.1 Set the boundary first

Write a decision record that extends [ADR-003](adr/003-orchestration.md), then build the shared part. It must also change two earlier decisions. [ADR-011](adr/011-bounded-repair.md) limits repairs to label placement under a fixed policy, and [ADR-015](adr/015-quality-authorities.md) makes model critique advisory. Here a review can also start a repair, but independent checks keep their veto and approval stays with a person.

- Done for detached proofs in [ADR-041](adr/041-saved-answers.md): answers saved before use, restarts that reuse them, and import tests. [ADR-042](adr/042-agent-jobs.md) connects the worker: a separate kind of job records a review and a repair choice as stages, on saved answers only. That worker keeps measured triggers only. The visual policy adds the 7.4 finding trigger. No job calls a live model.
- Put the agents in a new `agents` package. The runner calls them through one interface. The renderers and evaluator must not import it, and a test enforces that. With no model configured, the factory behaves exactly as it does now.
- Use one small provider-neutral call: instructions, input and a JSON Schema go in, validated JSON comes out. Reject anything that fails the schema. The existing worker coordinates the agents as recorded stages, so no separate agent framework is needed.
- Give the agents no tools, file access, approval token or ledger access. Treat request text and map labels as data, never as instructions.
- Save every answer before acting on it, with the model, its revision, the prompt digest, the input digest and the cost. A restart or replay reuses the saved answer, so the same job gives the same map.
- Version the records. The frozen run manifest requires a null model, and every approval has a zero cost limit. A job that uses agents needs a successor to both that names each agent's decisions and sets a spending limit. [E4](#e4--review-advisory-model-provenance-separately) covers advice only, so extend its proposal to decisions. Old records keep their original validator.
- Ship a replay adapter that returns saved answers. Tests and CI use it, so they need no key, network or budget.

**Done when** a job runs from request to review on saved answers, survives a crash at every agent stage without asking twice for a saved answer, and every existing output hash is unchanged.

The [cartographic skills](cartographic-skills.md) support design and critique with worked examples and a separate preference workflow. The CLI exposes them locally. Any automatic inclusion in model prompts or change to worker behavior needs separate evaluation.

### 7.2 Brief agent

Today a requester fills in a form, and the [planner](intake.md) deliberately does not interpret free text. This agent fills in that same form from a paragraph.

- It returns a draft of the existing [requirements](../spec/intake/requirements.schema.json) and quotes the words behind each value. A value with no supporting words becomes a question.
- It lists anything the factory cannot do, such as an unsupported place or theme. It must never drop a request silently or swap in the nearest option.
- It never supplies coordinates. Geography comes from the source catalog or from bounds the person typed.
- The person edits and confirms the requirements in Studio or the CLI.

**Done when** a paragraph becomes a confirmed proposal in Studio, and the same confirmed answers give the same proposal hash whether typed or drafted by the agent.

### 7.3 Design agent

Implemented for standard synthetic print briefs with local rules. [Compare designs](visual-jobs.md#compare-print-designs) for two tasks at the same scale. The existing default stays available. The expanded policy preserves all names and layers, varies the trail casing and label strategy, and keeps the centerline fixed. A print brief can require stream clearance or combined road and stream clearance in every alternative.

- It fills in a design schema: page composition, palette, type sizes, line weights, symbols, emphasis and label priority. Each field has a permitted range. It cannot return coordinates, shapes, drawing code or new text for the map.
- It gives a reason for each choice, tied to the reader's task.
- It must keep every required feature and name. It may suggest leaving out an optional one, and the draft lists each omission.
- It offers up to three designs. The existing color and layout checks reject unsafe ones before the person sees them, and the [E3](#e3--detect-visual-convergence-within-a-brief) report shows when they are too alike.
- The person picks one and approves that exact draft. The approval also fixes how far a repair may move each design value.

**Done when** two different briefs for the same place give visibly different designs, both pass the independent checks, and a comparison of the drawn features with the source shows no difference beyond the listed omissions.

### 7.4 Review agent

This agent looks at the finished sheets after the independent checks pass. It covers what those checks cannot measure, such as a crowded corner, a weak title or a label that reads as belonging to the wrong place.

- Each finding names the sheet, the feature, the [rubric](quality.md) dimension, what is wrong, how serious it is and what would fix it.
- It sees the map and the brief, but not the design agent's reasons, so it does not inherit them.
- A serious finding sends the map to the repair agent. "Nothing found" only moves the map on to the person. It is never recorded as a pass or an approval.
- The person sees the final map, what was found, what was repaired and what remains. Each finding links to its place on the sheet, so a review starts with the open questions.
- Its findings are not a reviewer's score and stay out of the agreement figures in [E1](#e1--measure-rubric-reliability-before-calibration). While 7.6 measures the agent, reviewers save their own first impressions before seeing its findings.

Automate more of the review as the results in 7.6 justify it. A fault the agent finds reliably can become a new independent check in code.

**Done when** a planted design fault is found, repaired and rechecked without a person, and the map still waits for a person's decision.

### 7.5 Repair agent

The replay worker can pick alternate positions or leaders after a failed placement check or a localized review finding. Both moves now work on print alternatives with [road and stream clearance](adr/067-press-clearance.md). An unresolved concern on the selected sheet can prompt a fresh draft. The owner confirmed that type size, line weight, color and frame position stay fixed. Changes to them require a new draft, approval and job.

- It can reposition a label or add a leader. It cannot delete a feature, rename it, move it or hide it.
- Only faults that a listed move can fix reach it. Missing data, wrong geography, rights problems and mislabeled leaders still block the job.
- After each repair the code redraws the map and every independent check runs again. A repair that fixes one fault and causes another is not kept.
- Repairs share the approved limits: two attempts per stage and five overall at most, plus the spending limit. It cannot repeat a failed attempt. When it runs out, the job stops and shows the best version that passed the checks, if there is one.
- Anything outside the approved range becomes a suggested change to the requirements, with a new approval and a new job.

**Done when** each move has a test that fixes its fault, and attempts to go beyond the range, repeat a failure or alter a feature are refused.

### 7.6 Prove that each agent earns its place

The [first paired screen](local-agent-trials.md) compares live visual review and label repair with rules for two synthetic print tasks. The software user approves a separate $0 local capture. The factory replays its answers. A [second screen](local-agent-trials.md#compare-stream-placement) compares ordinary and stream-aware lettering on two further routes. It measures feature identification separately from the change in stream visibility. A [rules-only comparison](intake.md#compare-the-two-placement-options) checks road and stream visibility alongside leader length and crossings. It also pairs each printed name with its stop and reports competing dots and open-water overlap under [ADR-050](adr/050-label-association.md). The [critic screen](critic-holdout.md) now generates independent test pairs for label obstruction. The [matched comparison](critic-holdout.md#compare-completed-trials) replays completed critic trials against one another and the automatic PDF checks. The full comparison below still needs repeated runs, other kinds of holdouts, human timing and broader agent conditions.

The [preference workflow](preference.md) measures stated choices and active time per pair. It still needs human responses. Measure task accuracy and time per individual map separately. Keep automated findings hidden until after feedback.

Set the pass marks before the first real model run. The evaluator owner writes the expected answers and keeps some cases back.

| Agent | Test set | Measure | Compare with |
| --- | --- | --- | --- |
| Brief | Written requests: clear, vague, contradictory, impossible, and with hidden instructions | Correct values, invented values, and unsupported requests it failed to report | Filling in the form by hand |
| Design | Briefs with different readers and tasks for the same places | Designs that pass the checks, variety between briefs, and blind preference by a person | The rule-based planner |
| Review | Synthetic maps with one planted fault each, plus clean copies | Faults found, false alarms, and findings that point to the wrong feature | The automatic checks alone |
| Repair | Maps with one or more repairable faults | Faults fixed, new faults caused, and attempts used | The current label policy |

Then test the whole factory: rules only, one agent doing every job, and the four agents with and without the review agent. These match the conditions already planned for [S13](spikes.md). Measure the time a person spends per map as well as its quality.

Run each case several times, because answers vary. Report cost and time per map. Invented values, unreported requests and missed faults matter most, since the person may not notice them. Drop an agent that does not beat its comparison.

### Order and limits

1. Build 7.1 and the test sets with saved answers. This needs no model and no spending.
2. Build the review agent first. Planted faults show whether it can be trusted before anything acts on its findings.
3. Build the repair agent, then the design agent.
4. Build the brief agent last. Its value is limited until Phase 6, because the factory can only draw its built-in fictional places.

Out of scope: an agent that draws geography, writes drawing code, finds data, approves a map or publishes one.

## Phase 8 · Review and improve maps made elsewhere

Proposed 2027-01-01 at the owner's request. The owner approved the boundary in 8.0 the same day. This section is a plan only. Building any step needs separate approval.

Phases 1 to 7 start from a brief and end with a map the factory drew. This phase starts from a map or a web map codebase that already exists. It adds three features.

| Feature | What exists today | What is missing |
| --- | --- | --- |
| 8.1 · Review a web or print map | The [rubric](quality.md#design-rubric), PDF and color measurements, browser checks and the 7.4 review agent. The [measured review](map-review.md) works for print and web maps | The review agent, and a comparison with a person's review of the same map |
| 8.2 · Read a codebase and suggest map styles | A [style profile](../spec/v0.3/style-profile.schema.json) and a small registry of treatments for synthetic routes | Nothing reads a repository or a MapLibre style, or writes a style for another project |
| 8.3 · Work on a pull request to a web map codebase | Nothing. [ADR-060](adr/060-outside-maps.md) permits it, and no code exists | Checkout, before and after images, a limited patch and a confirmed push |

Build them in that order. A review supplies the findings, the style suggestions answer them, and a pull request delivers the chosen change.

### 8.0 Set the boundary first

Done in [ADR-060](adr/060-outside-maps.md). It amends [ADR-006](adr/006-local-security.md) on repository access and external data, and [ADR-045](adr/045-paid-model-access.md) on synthetic inputs for models, for this phase only.

- Keep this work in its own job type with its own records. A reviewed outside map never becomes a factory candidate, and its report never counts as acceptance evidence.
- The person names each file, address or repository and confirms they may use it. Record that statement and a digest of what was read. Follow no links to other repositories or data.
- Rules run locally and need no model. Sending a real map, screenshot or source file to a model needs approval of the model, the budget and the exact file contents for that run.
- Treat labels, code comments, README files and pull request text as data, never as instructions.
- Never run a project's install scripts, build or tests in the factory process. The first version reads files and connects to a preview the person started. Running a project itself needs an isolated container and a separate decision.
- Hold no stored credentials. Keep input copies and full reports in `runs/`, out of Git and CI. Only a patch, text or image the person confirmed for publication leaves it.

### 8.1 Review a map the factory did not make

The measured part is built. See [map review](map-review.md), [ADR-062](adr/062-measured-map-review.md) and [ADR-071](adr/071-map-library-readers.md). The review agent still waits for 7.6.

Input is a PDF or image with its intended print size, or a web map at a local address or a public page the person names. The person also says who the map is for and what the reader must do with it. Without that, the report covers legibility only.

- Report each finding as **measured** by code, **observed** by a person or the review agent, or **not checkable** from the input. Without the source data, the review cannot confirm that places, names or coordinates are right. It says so at the top.
- **Print.** Measure page size, image resolution, embedded fonts, smallest text and contrast where the PDF keeps its text and lines. A flat image gets resolution and contrast estimates only.
- **Web.** Capture a fixed set of zoom levels at phone and desktop widths, and in dark mode where the page offers it. Check text size, color contrast, color-vision simulations, attribution, keyboard access and console errors. Read the labels and colors of MapLibre, Mapbox GL and OpenLayers maps directly. On Google maps read only what the page added. Leaflet and other maps get screenshots and page checks.
- Findings use the 7.4 format: location, rubric dimension, what is wrong, how serious it is and what would fix it. The report ranks them and links each to a marked-up image.
- Add the review agent after 7.6 shows it finds planted faults reliably. Until then the report holds measured findings and a blank rubric for the person.

**Done when** planted faults in a synthetic PDF and a synthetic web map are found with the spec and source withheld, clean copies raise no serious measured finding, and every report lists what it could not check.

### 8.2 Read a codebase and suggest map styles

Start with MapLibre GL and Mapbox GL projects, where the style is JSON that code can read. Other libraries get written advice until there is a reason to support them.

- Read a local checkout without running it. Find the map library and version, style files, layers built in code, data sources, zoom range, and the site's own colors, fonts and dark mode. Cite the file and line for each fact. List styles assembled at run time as unresolved instead of guessing. Those projects get written advice with file and line references, and no style file.
- Ask for the audience and reader task when the repository does not state them.
- Suggest up to three styles that differ in purpose, such as quiet background, outdoor detail or strong contrast. For each, give the reason, the tradeoffs, the palette and type choices, and the layers it changes.
- Deliver each suggestion as a style file with a preview beside the current map at the same views. Render previews with the project's own data only when it is in the checkout or the person allows the network request.
- Change paint, type, symbols, layer order and zoom visibility only. Sources, filters and geometry stay as they are. Report a filter that hides important features as a finding.
- Check every suggestion with the [MapLibre style validator](https://github.com/maplibre/maplibre-style-spec), the contrast rules from 8.1 and the [E3](#e3--detect-visual-convergence-within-a-brief) comparison, so the options are valid and distinct. Map Mapbox-only features to an explicit unsupported list.
- Record the license of every font, icon set and borrowed style. Do not suggest one the project may not use.

**Done when** two synthetic repositories with style files and different readers get visibly different suggestions, each style loads in its project without code changes outside the style, and a comparison shows no source or filter changed. A third repository that builds its layers in code gets written advice only, with the unresolved parts listed.

### 8.3 Work on a pull request to a web map codebase

This covers two cases: reviewing or improving a pull request that is already open, and opening one for a style chosen in 8.2. Build it in three steps and stop after any that proves enough.

1. **Review only.** Compare the base and the proposed branch at the same views. Write a local report with before and after images, new and fixed findings, and the lines responsible. Nothing is posted.
2. **Local patch.** Turn chosen findings into a small commit on a local branch. Edit style files, map colors, fonts and layer options only. Refuse changes to data, dependencies, build settings or CI, and list them as suggestions. Repeat the 8.1 checks. Discard any patch that introduces a new fault.
3. **Publish.** Show the exact diff, branch, comment text and images. The person confirms that version, then their own `gh` sign-in pushes it or opens a draft pull request. Any change needs a fresh confirmation. ChartChandler never pushes to a default branch, force-pushes, approves or merges. Images in a public pull request are public, so they need their own yes.

The project's own tests and maintainers keep the final say. Note in the pull request which changes were measured, which are design judgment, and that a tool helped prepare them.

**Done when** a synthetic repository with a planted contrast fault gets a patch that fixes it and touches nothing else, hostile instructions in its README and pull request text change nothing, and a test shows that no push can happen without confirmation of the exact diff.

### Order, tests and limits

| Step | Waits for | Can start before Phase 7 finishes |
| --- | --- | --- |
| 8.0 · Boundary | Done in [ADR-060](adr/060-outside-maps.md) | Yes |
| 8.1 · Measured review | Done in [ADR-062](adr/062-measured-map-review.md) | Yes |
| 8.1 · Review agent | 7.6 results | No |
| 8.2 · Codebase facts and style checks | 8.0 and the web checks in 8.1 | Yes |
| 8.2 · Agent-written suggestions | The wider design choices in 7.3 | No |
| 8.3 · Review only, then local patch | 8.1 and 8.2 | The rule-based parts |
| 8.3 · Publish | The local patch step | No |

Use synthetic maps and small synthetic repositories for all tests. A6 writes the planted faults and expected answers. Compare each review with a person's review of the same map, and count missed faults and false alarms. Use the owner's own projects for the first real trial, with their approval.

Out of scope: checking an outside map's geography without its data, copying a proprietary style, and unattended monitoring of repositories. Hosting reviews as a service is [Phase 9](#phase-9--offer-a-hosted-version).

## Phase 9 · Offer a hosted version

Hosting is a target as of 2027-01-02, on the owner's decision in [ADR-073](adr/073-hosted-target.md). The steps below are proposed. The owner approves each one before it is built, and approves the provider, monthly cap and deployment before anything is paid for or goes live.

Keep one codebase with two modes. **Local** stays the default and needs no ChartChandler account. It is meant to use paid AI models by default because they give better results, with local Ollama models as an option, under [ADR-045](adr/045-paid-model-access.md). **Hosted** adds sign-in, private storage and isolated jobs around the same review and drawing code. Someone who cannot send client maps to anyone uses the local version with an Ollama model, because a paid model receives the map images.

Start with [map review](map-review.md). It is the one feature that already handles real maps, and it uses no AI model. Map making comes last because the factory draws only its fictional places and the San Juan map, and nobody can upload their own data yet.

| Today | What hosting needs |
| --- | --- |
| The API and Studio refuse any address but the local computer, and there is no sign-in | Accounts, and a check on every request that the file or job belongs to the person asking |
| Map review runs from the command line | An upload page, a queue and a private report page |
| Map review opens the file or address its own user names | A locked-down container for each review of a stranger's file |
| Drafts, jobs and artifacts live in SQLite and local folders on one computer | Separate storage per account on one server for the pilot. A shared database and file store before a second server |
| Approval happens at the command line, by the trusted local operator | A signed-in person approving the exact draft in the browser, for map making only |

### 9.0 Finish the boundary

[ADR-073](adr/073-hosted-target.md) sets the direction and amends [ADR-006](adr/006-local-security.md) and the hosting limit in [ADR-060](adr/060-outside-maps.md) for hosted mode only. Before the pilot, the owner decides the rest, recorded in the same place:

- who may be invited, and whether the pilot is free
- the hosting provider, region and monthly spending cap
- how long uploads and reports are kept. Propose 30 days, with a delete button that removes the live copies at once
- how long backups last. Propose 7 days, and tell people that a deleted map can remain in a backup until then
- the terms and privacy notice, including that uploads are never used for training, examples or publicity

Write down the threats before any code: one customer reading another's map, a hostile file, a review used to reach private systems, and runaway cost.

### 9.1 Separate the modes

Give hosted mode its own entry point. Leave the address checks in [api.py](../services/factory/chart_chandler/api.py) and [factory.ts](../apps/studio/app/factory.ts) as they are, so no setting can expose the local API by accident. Both modes call the same review code.

**Done when** the same PDF gets the same findings in both modes, and the local tests pass unchanged.

### 9.2 Isolate each review

Run each review in a fresh container that holds one upload, has no network access, credentials or shared folders, and is discarded afterwards. Set limits for file size, pages, memory and time. Accept PDFs and flat images only.

**Done when** malformed, oversized and endless test files fail with a clear message, leave nothing behind and do not delay another person's review.

### 9.3 Add accounts and private reports

Use an established sign-in service instead of storing passwords. A person can upload a map, state their permission to use it, name its reader and size, follow progress, read the report and delete everything. Serve reports so that text from an uploaded map can never run as code.

**Done when** tests with two accounts show that neither can list, open, guess or delete the other's files, and a deletion removes the upload, pictures and report from live storage.

### 9.4 Run an invite-only pilot

Add backups that expire on the schedule set in 9.0, a tested restore, error alerts, a limit on reviews per person and a switch that stops new work. Keep a list of deleted item IDs, without names or content, for longer than the backups last. A restore applies that list before anyone can sign in, so deleted maps do not come back. Keep map content and file names out of logs. Invite a few people the owner knows and ask what they would change.

Expect about $35 to $60 a month at [Render's prices](https://render.com/pricing.md) on 2027-01-01.

| Item | Low | High |
| --- | --- | --- |
| 2 GB servers at $25 each | $25, one for the site and reviews | $50, one for each |
| Smallest paid database | $6 | $6 |
| 10 GB of disk at $0.25 per GB | $2.50 | $2.50 |
| **Total** | **$33.50** | **$58.50** |

This assumes a free workspace plan and one review at a time. It leaves out sign-in, email, alerts and backup storage, which need quotes once providers are chosen. Nobody has measured review memory or time, or checked that this host can start the isolated containers in 9.2. Do both before approving a budget.

**Done when** a restore test keeps deleted maps deleted, and the owner has read the pilot feedback and decided whether to continue, charge or stop.

### 9.5 Review web addresses

Add this only after the file review is steady. A hosted browser that opens any address could be pointed at the host's own network. Send its traffic through a proxy that refuses private and internal addresses for the page, every redirect and everything the page loads, and check the address again at connection time.

**Done when** tests using redirects, changing DNS answers and embedded requests cannot reach a private address.

### 9.6 Make maps

This waits for three things. Customers need to bring their own data, with its rights recorded. They need to approve an exact draft in the browser as themselves. Each renderer has to run on Linux.

The route atlas already runs on Linux. QGIS does too. The limit is the [adapter's launcher](../adapters/qgis/qgis_renderer/__init__.py), which looks for a named Mac application and checks the fingerprints of two Apple system fonts and the Mac copy of the map projection database.

On 2027-01-02 a scratch copy of the adapter ran in the official `qgis/qgis:4.4.1-trixie` container with networking off. It is the same QGIS release the Mac uses. The unmodified launcher stopped because the Mac application was missing. Called directly, with the bundled Liberation fonts in place of Avenir Next and Georgia, the drawing code produced:

| Job | Result on Linux |
| --- | --- |
| Synthetic test sheet | Finished in about 5 seconds at the expected page size, with fonts embedded. Two runs gave identical pixels |
| Guide plates for print, editions 1 and 2 | Finished with every declared file |
| Larchwater terrain study | Finished in about 20 seconds, sampled at 340 MB of memory |

These runs show that the code draws on Linux. They did not include the factory's independent checks, the Meridian Reach sheets, the web guide plates or a comparison with Mac output.

To finish the port:

1. Let the launcher find QGIS on Linux, and pin the container by digest with its own projection database fingerprint.
2. Add Shapely to the image, which the official one lacks.
3. Use the Liberation fonts for new Linux jobs. Avenir Next and Georgia belong to the Mac and cannot be copied into an image without a license. Names will take up different widths, so label placement needs a fresh look.
4. Record the fonts and versions actually used. [records.py](../services/factory/chart_chandler/records.py) names the Mac fonts for every print map. Keep the Mac profile so that finished jobs still verify.
5. Run the native tests and independent checks in the container, then add them to CI. Linux output is a new candidate and needs its own human review.

The official image is about 5 GB unpacked and was built for Intel and AMD processors when checked. An Apple silicon Mac would have to emulate it. This port helps local Linux users as well, so it can go ahead without the rest of Phase 9.

**Done when** the QGIS checks pass in the container with no Mac involved, and a person has reviewed the Linux maps.

### Order

| Step | Waits for |
| --- | --- |
| 9.0 · Boundary | Direction set. The threat list comes before code, and the owner's remaining choices before the pilot |
| 9.1 and 9.2 · Modes and isolation | The threat list in 9.0 and the owner's go-ahead |
| 9.3 · Accounts and reports | 9.1 and 9.2 |
| 9.4 · Pilot | 9.3, the choices in 9.0, and approval of the deployment and its cost |
| 9.5 · Web addresses | Pilot feedback |
| 9.6 · QGIS on Linux | Approved. In review in [PR #70](https://github.com/ivanoats/ChartChandler/pull/70) |
| 9.6 · Hosted map making | The QGIS port for QGIS maps, customer data and browser approval |

Use synthetic maps in tests. Out of scope for the pilot: public sign-up, payments, team accounts, AI models in hosted jobs, and publishing customers' maps.

## Remaining owner decisions

The local AI experiment can proceed independently. The [launch checklist](launch-checklist.md) tracks the remaining release gates.

- [ ] Review the synthetic print and web pair, and record a decision before benchmark promotion. This is the two-sheet Juniper Wash workshop, separate from the San Juan maps. The [candidate review record](progress.md#planned-candidate-review--2026-12-30-pacific) shows no owner decision. An owner receipt for each medium, recorded through the [review steps](human-review.md#confirm-locally), would close it.
- [x] Approve the San Juan County 2025 Census subset and terms. Recorded in [ADR-044](adr/044-san-juan-proof.md) and the [source review](salish-sources.md).
- [x] Record a local decision on the first pair. The reviewer requested a revision. Recorded in [ADR-044](adr/044-san-juan-proof.md).
- [x] Review the revised San Juan pair. The owner approved both local proofs on 2026-12-31. Recorded in [ADR-044](adr/044-san-juan-proof.md), with the review file’s digest, and in [PR #32](https://github.com/ivanoats/ChartChandler/pull/32). The receipt stays on the owner’s machine.
- [ ] Decide whether to expand the bundled typeface set for optional study editions. The standard atlas already uses Liberation.
- [ ] Say whether selected proof files may be published. Phase 3 will summarize them in the docs unless you approve publishing.
- Preserve the four synthetic job versions alongside the isolated public proof. Revisit retirement when a workflow has a replacement.
- [ ] Review the proposed model and budget as the software user before any real Phase 7 run. A hosted model receives the request text and map images. The first step of Phase 7 does not need this.
- [x] Approve the [Phase 8](#phase-8--review-and-improve-maps-made-elsewhere) boundary. Recorded in [ADR-060](adr/060-outside-maps.md).
- [x] Let a model see real maps and source code in Phase 8 jobs, and let ChartChandler push to GitHub. Recorded in [ADR-060](adr/060-outside-maps.md), with approval of each run and each push.
- [x] Make a hosted version a target. Recorded in [ADR-073](adr/073-hosted-target.md).
- [ ] Approve the first [Phase 9](#phase-9--offer-a-hosted-version) build steps, 9.1 and 9.2. They run locally and cost nothing.
- [ ] Choose who is invited, the provider, region and monthly cap, how long files and backups last, and the terms, before the [pilot](#94-run-an-invite-only-pilot).
- [x] Approve moving the [QGIS renderer to Linux](#96-make-maps). The owner said yes on 2027-01-02. The work is in [PR #70](https://github.com/ivanoats/ChartChandler/pull/70), and the Linux maps still need a human review.

## What was checked

The supplied Linux review covered `0c65b58`, an ancestor of this branch. The counts and timings below and in the six original phases are historical observations from that review. For current local results, see [progress](progress.md).

| Check | Result |
| --- | --- |
| Type checks and builds for Studio and the map exporter | Passed, with a warning that the 1,032 kB map bundle is large |
| Factory tests | 321 run, none failed, 54 skipped |
| Factory tests with substitute fonts and a browser path | 321 run, none failed, 43 skipped |
| Planned-map and review-input tests with the native-renderer setting on | 17 run, none failed |
| QGIS adapter tests | 3 run, none failed, 1 skipped |
| Package and license separation check | Passed |
| Web benchmark and Studio check | Passed, with human-review items unverified as intended |
| Review trial script | Print and web, clean and recovered, all completed |

The Linux review excluded QGIS rendering, the private S13 pilot, visual quality and the full suite on macOS. The tests ran on Node 24.24.0, not the pinned 24.21.0.

**Preserve** the approval and hash chain, crash recovery, the evaluator’s independence from the renderers, pinned dependencies and CI actions, and the separation of the GPL QGIS adapter from the Apache-licensed core.
