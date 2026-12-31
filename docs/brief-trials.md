# Six reading tasks through the v0.3 worker

> Names that start with `runs/` refer to proofs on the maintainer's Mac. They are not in this repository.

The field proofs are in `runs/reading-room-qt9gby8_`, with a portable ZIP beside them. Open index.html. Choose a valley and a task. The print PDF and interactive map open on the selected sheet. Expand the design and checks below the map for the candidate manifest, intent, source, style, plan and independent QA for each run.

## What to compare

| Valley | Reader task | Treatment | Print scale | Layout |
|---|---|---|---|---|
| Copper Vale | Locate stream crossings near Pine Flats | Field survey | 1:20,000 | 2 portrait sheets |
| Copper Vale | Compare woodland edges near Mill Gate and Copper Ford | Heath | 1:25,000 | 1 landscape overview |
| Copper Vale | Continue through Rail Cut using a photocopy | Ink | 1:25,000 | 2 portrait sheets |
| Juniper Wash | Trace streams across a two-page spread | Field survey | 1:30,000 | 2 portrait sheets |
| Juniper Wash | Compare woodland proximity at three stops | Heath | 1:20,000 | 3 portrait sheets |
| Juniper Wash | Follow Raven Ridge to Sage Hollow in grayscale | Ink | 1:40,000 | 1 landscape overview |

The two Copper Vale editions at 1:25,000 show how page shape affects coverage at the same scale. The 9 × 7.25 inch overview fits the entire trail in a 540 × 342 point frame. The 6 × 9 inch field pages use a 342 × 468 point frame and repeat 20% of the map across the join. The monochrome brief calls for at least 3 km per page. At 1:20,000 its portrait frame would show only 2.413 km. At 1:25,000 it shows 3.016 km.

These are proposed page budgets and synthetic reading tasks. New runs use ReportLab for vector PDF and PDFium for 300 dpi PNG, plus a standalone SVG map with zoom, pan, a stop list and keyboard controls. The denominator describes print at actual size. On screen, use the live scale bar. The [Meridian Reach proof](worker-v0.3.md) retains the native QGIS and MapLibre path.

## Evidence and limits

Each of six tasks ran as separate print and web jobs, once uninterrupted and once with a forced process exit after the render rename. All 24 reached the review gate. Independent inspection checked 11 print frames and the same frames at 390 and 1280 CSS pixels. It compared projected features against pinned WGS84 sources, checked labels, margins, map scales and PDF raster parity, and exercised web controls. A6 verified that repeated products were byte-identical within each medium. The shared atlas plan matched across media. Each job keeps its own identifiers, timestamps and original findings. The comparison preserves their bindings.

All 33 viewer checks at 320, 390 and 1360 CSS pixels passed. Labels in a fitted landscape overview are small on narrow phones. Selecting a stop zooms to 2.7× on mobile. The new layout search avoids roads and the trail and penalizes obscured streams. Some short stream segments pass under label backgrounds. Inspect these areas before judging reader performance. The contour-like lines have no measured interval. All geography is fictional.

Individual RUN-01 and VIS-01 observations remain unverified. Recovery is checked separately from the individual reports. No human acceptance, reader study, model judgment or publication occurred. The earlier [blind fault trials](experiments.md) cover their own pinned editions.

## Reproduce locally

Use the [workspace setup](../README.md#set-up-the-workspace) with the pinned Python, Node and local Chromium. The first command only prints a draft. The trial command creates a fresh isolated ledger and synthetic test approvals. Substitute the two newly printed directories when repeating these steps.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
chart-chandler brief-draft copper-vale-woodland --medium print
python scripts/brief_trials.py
export CHART_ATLAS_TRIAL_RUNS=runs/briefs-r_kdh4u_
python scripts/brief_review.py "$CHART_ATLAS_TRIAL_RUNS"
node tests/renderers/web/briefs.mjs runs/reading-room-qt9gby8_
node scripts/s9-types.mjs
node scripts/atlas-types.mjs
python -m unittest tests.design.test_briefs tests.renderers.test_brief_layouts tests.test_atlas_contracts tests.acceptance.test_brief_checks
```

Keep the variable above when running the [full suite](worker-v0.3.md#reproduce-locally) with both earlier benchmark pairs. The generated outputs and ledgers remain outside Git.

## Adding another registered brief

1. Define the task, audience and applicable constraints in the [reading task registry](../services/factory/chart_chandler/design/registry.py). Keep the geographic input and rights pinned.
2. Add the page budget, minimum width and intended denominator in the [brief planner](../services/factory/chart_chandler/design/briefs.py). Verify that the most detailed feasible plan satisfies those constraints. A changed material choice requires a new approved draft.
3. Have A6 derive the independent controls from the source and the brief. The [matrix verifier](../services/factory/chart_chandler/evaluate/briefs.py) requires the complete set. Add negative tests for changes to scale, coverage or meaning.
4. Recheck the [contract profile](adr/019-atlas-profile.md) if new capabilities or units are needed. Rebuild the paired evidence and inspect the actual maps. The current viewer groups one brief per valley and task. Extend its controls for new task types.
