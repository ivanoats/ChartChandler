# Chart Chandler implementation plan

Revised 2026-12-30 · Local working plan based on the supplied Linux review and four evaluation findings

This plan reconciles the original Linux review at `0c65b58` with [issue #2](https://github.com/ivanoats/ChartChandler/issues/2) and the work merged through `604be9d`. Prioritize the remaining ledger and lease risks while completing the S13 synthetic rehearsal. The four evaluation findings add a parallel workstream. They leave release policy unchanged.

## Order of work

| Sequence | Result | Dependency |
|---|---|---|
| In progress · S13 | Independently selectable geography, labels and rasterization with matched proofs, attachment checks and sealed replay | Synthetic inputs only, no recruitment |
| 1 · Worker | Read isolation, bounded contention handling, recoverable diagnostics and versioned local storage | Finish the 1.1 follow-up and preserve race tests |
| E1 and E2 · Measurement | Instrument the rubric and compare color metrics in separate changes | Independent tests, synthetic scores only |
| E3 · Diversity | Within-brief comparisons in the operator report | E2 |
| E4 · Provenance | Review a nullable advisory record in isolation | Separate schema decision before adoption |
| 2 · Portability | Font reproducibility, Linux tests, local CI-equivalent checks | Verify remaining gaps after PR #6 |
| 3 · Documentation | Current instructions, architecture, status and portable evidence | Can proceed alongside 1 and 2 |
| 4 · Studio | Helpful errors, isolation, live status and correct coordinates | Live status depends on 1 |
| 5 · Simplification | Validated catalog and compatible job policies | 2 and a retirement decision |
| 6 · First real map | One licensed, pinned dataset through both media | 5, owner review and explicit dataset approval |
| 7 · AI helpers | A brief assistant and an advisory map critic, both optional | E4 for the record, E1 for the critic, and approval of a model and budget before any real call |

Use feature branches from current main, separate commits and pull requests for review. Keep proof files, private rosters and local records out of Git. No deployments, paid calls, recruitment, human responses or publication of evidence. Never rewrite historical evidence. Record each changed result with its baseline, reason, tests and limitations. Run the factory suite, type checks, builds and relevant acceptance tests under [CONTRIBUTING](../CONTRIBUTING.md). Treat unavailable coverage explicitly.

## Phase 1 · Worker reliability

The initial lock fix is merged. Most remaining work is in [runner/\_\_init\_\_.py](../services/factory/chart_chandler/runner/__init__.py) and [human\_review.py](../services/factory/chart_chandler/human_review.py).

### 1.1 Verify remaining ledger contention and recovery

[PR #1](https://github.com/ivanoats/ChartChandler/pull/1) introduced plain reads, in-memory review snapshots, live rechecks and busy handling. Keep the rollback journal and the approval protections in [ADR-026](adr/026-ledger-locks.md). The original five-second checkpoint and heartbeat failures are the regression baseline.

- Check every ledger consumer, including the immutable guide evaluator, against the new read hook. A completed guide must be inspectable without opening a writable database.
- Test a held lock longer than five seconds during both a checkpoint and a heartbeat with a longer valid lease. Include exclusive reads, writer reservation and a reader delaying commit. Both workers should finish without repeating the callback when authority remains valid.
- Bound waits by remaining authority. When contention outlives the lease, do not publish a stale checkpoint or mark the job failed. Demonstrate recovery and retain the interruption charges.
- Confirm that preparing a review cannot block an unrelated job. Test review status, a concurrent decision and a destination created during export. Recheck candidate and repeat hashes, authority and lineage at commit. Preserve the S14 race suite and idempotent receipts.

### 1.2 Record why a job failed (from code)

The job history stores only the error type, such as `ValueError`. Save the message and stack trace in a private file in the job folder, and put a short safe message in the event. Redact credentials, file contents and identifying paths. Keep tracebacks outside user-facing artifacts. The browser check also reported only “unverified” when Chromium was missing.

**Done when** a forced failure in each stage can be diagnosed from `status` and that file alone.

### 1.3 Clean up and version local data (from code)

- `enqueue` creates the job folder before the database row, so a crash between the two leaves an orphan folder.
- Nothing removes old runs. Measure the current footprint before proposing cleanup. Preserve sealed rehearsals, review evidence and unresolved runs. Require explicit authorization before deletion.
- The SQLite files have no schema version, so any future column change has no upgrade path.

Add a `prune` command that lists what it would delete by default and never touches reviewed or active jobs. Add a `user_version` check with small migrations.

**Done when** `prune` finds an orphan folder, and a database made by today’s code opens after an upgrade.

## Evaluation work alongside phases 1 and 2

Keep four separately reviewable local milestones. Findings 1 and 2 can proceed in parallel after the reliability work is under test. Finding 3 depends on the verified color metric. Finding 4 has its own contract review. Preserve independent vetoes, the four verdicts including unverified, A6 ownership of oracle expectations and blind seeded faults. Work stays in the Apache core. Leave the QGIS adapter unchanged.

### E1 · Measure rubric reliability before calibration

The [nine-dimension rubric](quality.md) and the four 1–5 pilot constructs are different instruments. The owner decision in [human review](human-review.md) retains its current authority. Synthetic slots cannot establish human agreement.

- Version the 0/1/2 scale with provenance marked provisional and uncalibrated. For the original nine-dimension protocol only, keep every applicable dimension at least 1, mean at least 1.5, no blocking fail and the owner requirement. Keep the four authority decisions under ADR-015 separate. Document applicability, single-reviewer uncertainty and the difference from the pilot scale.
- Store immutable scores keyed by candidate and artifact digest, rubric version, pseudonymous reviewer ID and scoring round. Prevent overwrites, self-pairs and cross-revision pairing. Flag missing applicable scores and disagreements as unresolved for calibration. Keep submissions independent and retain both records. No collection of human data in this phase.
- Report per-dimension paired counts, exact agreement, mean absolute step difference and chance-corrected agreement. Predeclare a coefficient appropriate to ordinal pairs and its weights. Resample whole artifacts with the existing seeded percentile convention. Report null intervals without variation and undefined coefficients when appropriate. Surface paired differences in review output and show “reliability unmeasured” for a single score.
- Verify identical scores, maximum disagreement, a single score, missing dimensions, revision changes and deterministic intervals using generated records. Ensure legacy single-owner decisions, hashes and thresholds do not change. Human calibration requires separate approval.

### E2 · Add CIEDE2000 alongside CIE76

[Design ranking](../services/factory/chart_chandler/design/registry.py) and [independent color QA](../services/factory/chart_chandler/evaluate/registry.py) still use CIE76 at the review baseline.

- Report both ΔE76 and ΔE00 on every measured color pair. Record CIELAB conversion, reference white, formula version and kL = kC = kH = 1. Verify against published CIEDE2000 pairs including blue rotation and hue wrap, plus a neutral pair, a ranking reversal and a tie.
- Version the exploration record and dispatch verification by that version. Use unrounded ΔE00 for new candidate ordering and selection with the same stable baseline tie-break. Round only for display. Preserve the historical scoring path and original measurements in [experiments](experiments.md), including 10.41 ΔE76. Add the equivalents and explain any selection changes side by side.
- Retain existing CIE76 thresholds in CIE76 units and both grayscale lightness checks. A new threshold would need evidence and a separate decision. A6 independently verifies the metric and tests. No change to any blocking rule.

### E3 · Detect visual convergence within a brief

After E2, add a deterministic, offline, read-only evaluator. Group by the same task and geography. Keep the exact sheet-hash grouping. Compare palette roles with ΔE00, corresponding labels and symbols relative to their map frames, and frame positions on the page. Moving a frame alone should count once. State normalization, treatment of missing elements, near-duplicate thresholds and the effective design count definition. Preserve the distances so operators can inspect why candidates clustered.

Show per-brief pairwise summaries, the count of candidates with a close neighbor and effective distinct designs in a new operator report version. Test exact copies, a small hue or label shift, genuinely different layouts, order independence and repeatability. Low diversity prompts inspection only. Keep all results out of reader exports and leave sealed reports unchanged.

### E4 · Review advisory model provenance separately

The [frozen run schema](../spec/v0.3/run-manifest.schema.json) requires a null model. Propose a separate ADR and versioned successor retaining the frozen validator for old evidence. A deterministic record keeps null. Require model identity, immutable revision, prompt or configuration digest and explicit advisory-only status when populated. Document the digest domain, reject incomplete or malformed advice and prevent it from becoming a QA authority. Exercise valid, malformed and null examples and replay old fixtures before adoption. No model calls or model conditions are authorized.

## Phase 2 · Tests on Linux and in CI

[PR #6](https://github.com/ivanoats/ChartChandler/pull/6) merged the bundled Liberation 2.1.5 faces, synthetic CI trials, strict skip reporting, Python checks and scheduled dependency auditing. [ADR-027](adr/027-bundled-typefaces.md) documents the compatibility boundary. Preserve earlier hashes for historical profiles.

- Verify the standard print and web atlas on clean Linux and macOS using the same bundled file digests. Do not redistribute proprietary edition fonts. Keep optional S13 tools separate from the standard atlas.
- Exercise both painters, independent label search and geospatial calculations on public synthetic fixtures. A missing pinned macOS Poppler build must fail a requested Poppler run explicitly. Keep the private rehearsal, approval records and answer keys off CI. Record any optional skips narrowly and run those checks on the equipped Mac.
- Check the duration of browser installation separately from Studio and web benchmarks before deciding to cache Chromium. Keep QGIS checks separate and evaluate a pinned scheduled runner without changing the adapter in this workstream.
- Track Ruff, mypy and dependency-audit results against the current lockfiles. Verify reported Pillow issues before acting. Do not treat a historical audit as evidence of current safety.

## Phase 3 · Documentation and repository rules

Reconcile the documentation with the current public branch and keep project-specific approval boundaries clear.

1. **Correct [AGENTS.md](../AGENTS.md).** Keep the local-only rules in force. Clarify that the QGIS adapter lives in `adapters/qgis/` while atlas print rendering remains in the core. A remote name conveys no authorization to publish. Keep the rules on client data, paid services and the independent evaluator.
2. **Rewrite [architecture.md](../docs/architecture.md) as the current state.** It is titled v0.2 and still lists finished work as planned. Add one diagram of the pipeline and the three job versions.
3. **Fix links that only work on your Mac.** The review counted 161 Markdown links into `runs/`, which Git ignores, and about 29 references to commits outside the public history. Recount before editing. Keep local evidence references in the historical log, provide portable summaries and distinguish workspace-only links in the link checker. Publication remains separately gated.
4. **Check the updated quickstart in [README.md](../README.md).** Verify the minimum uv version on clean machines. The reported 0.11.32 failure alone does not establish a minimum. Give Linux steps and one command that proves the setup works.
5. **Split history from status.** Keep `progress.md` as the log and add a short status page with what works, what is experimental and what is next.

**Done when** a link check runs in CI with no broken links, and the README steps work on a clean Linux machine.

## Phase 4 · Studio and web map

Studio works on the happy path but gives little help when something is wrong.

| Item | Problem | Change |
| --- | --- | --- |
| 4.1 Preview errors (reproduced) | The preview returns a bare 500 when the factory API is not running | Catch the failed request and return 502 with a plain message |
| 4.2 Live status (from code) | The page does not refresh, although the API already has an event stream | Subscribe to the stream and show each stage and failure reason |
| 4.3 Preview isolation (from code) | The atlas preview frame is sandboxed and the standard one is not | Sandbox both and tighten the content security policy |
| 4.4 Impossible requests (from code) | The planning form accepts custom map bounds that no source can satisfy | Offer only available areas until Phase 6 |
| 4.5 Coordinates (from code) | [main.ts](../apps/map-export/src/main.ts) always writes “° N” and “° W”, which is wrong for the south and east | Choose the letter from the sign, with tests in all four quadrants |
| 4.6 API address (from code) | The address is fixed at `127.0.0.1:8000` in several places | Read one setting, still limited to the local machine |

Item 4.5 has no effect on today’s fictional maps, but it must be fixed before any real location is used.

**Done when** browser tests in CI cover the planning form, an offline API, a failed job and a finished job.

## Phase 5 · Simplify the factory

Adding one map source today means editing about ten files, so this comes before real data.

1. **Create one source catalog.** File names, hashes, coordinate systems, scales, sheet counts and palettes are repeated across the data, design, intake and Studio code. Move them to one validated file that the producers and Studio read. The evaluator must keep its own copy, because its independence is the point. Add a test that reports any difference between the two.
2. **Retire old job versions.** Three generations (`0.3.1`, `-pending` and `-planned`) share one function of about 200 lines, `Runner._work`. Split it into a common loop and one small policy per version. Then stop creating new jobs with the versions you no longer need, but keep them readable.
3. **Give the reviewed proposal its own field.** It is stored as JSON text in the last entry of the map’s `restrictions` list, a limit that ADR-021 already admits. The schemas in `spec/` are frozen, so this needs a new schema version and a decision record.
4. **Remove leftovers.** `ReviewJournal` in `runner/review.py` is used only by its own tests. The runner also has its own copies of the hashing helpers in `contracts.py`.
5. **Finish or limit the installed package.** From the code, web rendering and browser checks need files that the installed Python package does not include. Either include them or fail early with a clear message.

**Done when** a new synthetic source can be added with one catalog entry, one data file and separately written evaluator expectations. Every existing output hash must stay the same for a replay of an unchanged historical profile.

## Phase 6 · First real map

The largest product gap is that the factory can only draw the fictional places built into it. Close it with one small public dataset, not a general importer.

1. Choose a dataset with a clear open license, and record its source, date, license, required credit and hash.
2. Import it as a pinned local file. Do not add live downloads yet.
3. Handle broken shapes, missing names, mixed coordinate systems, large files and labels in other scripts.
4. Write the evaluator’s expected results from the original data, before looking at the rendered map.
5. Produce print and web versions, then have someone other than the author review them.

The runner refuses anything not marked synthetic. Relax that check only for the approved dataset, through a decision record.

**Done when** both versions pass the independent checks, show the right credit and have a recorded human decision.

## Phase 7 · Add AI at both ends of the factory

No model runs in the factory today. Every step from proposal to evaluation is rule-based Python. This phase adds two optional helpers: one turns a plain-English request into requirements, the other critiques the finished map. Drawing, geography and pass or fail checks stay rule-based, so a model cannot invent a place or approve its own work.

This is a plan only. It authorizes no model calls, spending or new dependencies.

```mermaid
flowchart LR
  A[Plain-English request] --> B[Brief assistant, AI]
  B --> C{You confirm the requirements}
  C --> D[Planner, worker and evaluator, unchanged]
  D --> E[Map critic, AI]
  D --> F{You decide}
  E -->|advice only| F
  F -->|revise the requirements| C
```

### 7.1 Set the boundary first

Write a decision record that extends [ADR-003](adr/003-orchestration.md) and [ADR-015](adr/015-quality-authorities.md), then build the shared part.

- Put the helpers in a new `assist` package. The runner, renderers and evaluator must not import it, and a test enforces that. With no model configured, the factory behaves exactly as it does now.
- Use one small provider-neutral call: instructions, input and a JSON Schema go in, validated JSON comes out. Reject anything that fails the schema. Two single calls do not need an agent framework.
- Give the model no tools, file access, approval token or ledger access. Treat request text and map labels as data, never as instructions.
- Save each answer beside the job as advice, with the model, its revision, the prompt digest, the input digest and the cost. Use the record from [E4](#e4--review-advisory-model-provenance-separately). The frozen run manifest keeps its null model and zero cost, because no model takes part in the run.
- Ship a replay adapter that returns saved answers. Tests and CI use it, so they need no key, network or budget.

**Done when** the replay adapter works end to end and every existing output hash is unchanged.

### 7.2 Brief assistant

Today a requester fills in a form, and the [planner](intake.md) deliberately does not interpret free text. The assistant fills in that same form from a paragraph.

- It returns a draft of the existing [requirements](../spec/intake/requirements.schema.json) and quotes the words behind each value. A value with no supporting words becomes a question.
- It lists anything the factory cannot do, such as an unsupported place or theme. It must never drop a request silently or swap in the nearest option.
- It never supplies coordinates. Geography comes from the source catalog or from bounds the person typed.
- The person edits and confirms the requirements in Studio or the CLI. The planner, draft and approval steps then run as they do now.

**Done when** a paragraph becomes a confirmed proposal in Studio, and the same confirmed answers give the same proposal hash whether typed or drafted by the assistant.

### 7.3 Map critic

The critic looks at the final sheets after the automatic checks finish and comments on design.

- Each comment names the sheet, the feature, the [rubric](quality.md) dimension, what is wrong and a suggested change.
- It cannot change a check, a score or a job's state. Its comments are not a reviewer's score and stay out of the agreement figures in [E1](#e1--measure-rubric-reliability-before-calibration).
- Show the comments only after the reviewer has saved their own first impressions, so the model does not steer them.
- A suggestion can only become a revised set of requirements. That means a new proposal, a new approval and a new job. The worker's bounded label repair keeps its fixed rules.

**Done when** a reviewer can read the advice next to the map, and deleting it changes no verdict, hash or decision.

### 7.4 Prove that each helper earns its place

Set the pass marks before the first real model run. The evaluator owner writes the expected answers and keeps some cases back.

| Helper | Test set | Measure |
| --- | --- | --- |
| Brief assistant | Written requests: clear, vague, contradictory, impossible, and with hidden instructions | Correct values, invented values, and unsupported requests it failed to report |
| Map critic | Synthetic maps with one planted fault each, plus clean copies | Faults found, false alarms, and comments that point to the wrong feature |

Run each case several times, because answers vary. Report cost and time per map. Invented values and unreported requests matter most, since the person may not notice them. Compare the assistant with filling in the form by hand, and the critic with the automatic checks alone. Drop a helper that does not beat its comparison.

### Order and limits

1. Build 7.1 and the test sets with saved answers. This needs no model and no spending.
2. Build the brief assistant. Its value is limited until Phase 6, because the factory can only draw its two fictional places.
3. Build the critic after E1 has settled the rubric.

Out of scope: a model that draws maps or writes drawing code, finds data, picks its own repairs or runs several agents together. Reconsider more agents only if one call falls short on these tests.

## Remaining owner decisions

None of these block Phase 1. The [launch checklist](launch-checklist.md) already holds the first two open.

- [ ] Review the synthetic print and web pair, and record a decision. This opens Phase 6.
- [ ] Choose the first public dataset and approve its license. This also opens Phase 6.
- [ ] Decide whether to expand the bundled typeface set for optional study editions. The standard atlas already uses Liberation.
- [ ] Say whether selected proof files may be published. Phase 3 will summarize them in the docs unless you approve publishing.
- [ ] Decide which old job versions may stop accepting new jobs. This is needed for Phase 5.
- [ ] Choose a local or hosted model for Phase 7, and a spending limit if hosted. A hosted model receives the request text and map images. The first step of Phase 7 does not need this.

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
