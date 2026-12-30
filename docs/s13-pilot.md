# S13 atlas reading rehearsal

The original task roster and answer-key tests are private. The public checkout includes the evaluation code and generated statistical controls. The reproduction steps below require the original local research workspace.

Open the [operator report](../runs/s13-pilot-jlxm8ovd/operator/index.html) to compare the twelve PDF candidates, inspect production evidence or open any task order. To see just the map questions, choose [01](../runs/s13-pilot-jlxm8ovd/decks/01/index.html), [02](../runs/s13-pilot-jlxm8ovd/decks/02/index.html), [03](../runs/s13-pilot-jlxm8ovd/decks/03/index.html) or [04](../runs/s13-pilot-jlxm8ovd/decks/04/index.html). These local files work offline. Use the arrow keys to change tasks and the sheet buttons to move through a series. Full size opens the original raster. Use the scale bar when viewing a resized sheet.

**No human study has started.** The previews accept no input beyond navigation. No responses are saved or sent. All answers, reading times and ratings in the calculation checks are generated. The factory times and repair counts come from real local jobs. [ADR-025](adr/025-pilot-harness.md) defines this boundary.

## What the rehearsal covers

Each family has three new reader briefs using both synthetic geographies. The [independent evaluator](../services/factory/chart_chandler/evaluate/pilot_oracle.py) computes the key from pinned geometry in projected metres. Only the requirements enter intake. The [delivered-sheet audit](../tests/acceptance/test_pilot_sheets.py) separately checks the final PDF frames, labels, symbols, scale and visible marks against those tasks.

| Reading task | What determines the answer |
|---|---|
| Sequence | Follow the route from a named stop in the stated direction, including across sheet boundaries. |
| Orientation | Compare stop centres along grid north. |
| Distance | Use the bar scale to estimate straight-line separation between two stops. |
| Proximity | Compare distances to the nearest road or stream. The audit also checks the ranking after removing potentially obscured linework. |

All four orders include each task once. Every four-task block includes all four purposes. Every choice position is correct three times in each order and once per question across orders. At least two other tasks separate returns to the same geography and scale. Codes hide the key and condition labels from the deck. The map imprint still identifies ChartChandler.

## Observed baseline

On 2026-12-30 the deterministic planner and atlas renderer ran with seed 13001. Each job allowed 1,200 seconds, two repairs per stage and five total, with zero external spend. No model ran. Three model conditions remain unavailable, as does a professional comparison with matched briefs and cleared rights.

| Print scale | Briefs | Layout |
|---|---:|---|
| 1:20,000 | 6 | Two or three sheets |
| 1:25,000 | 3 | Overview |
| 1:30,000 | 2 | Two sheets |
| 1:40,000 | 1 | Overview |

The 12 jobs took 150.394 seconds in aggregate across 31 attempts including 19 repairs. Each finished with nine machine checks passing. All remain `BLOCKED` with visual review (`VIS-01`) and repeatability (`RUN-01`) unverified. The synthetic test identity only authorizes production in the isolated registry. It cannot supply a human decision. The existing Juniper Wash review is separate.

Each order shows 23 sheets drawn from nine distinct PNGs in five map sets. The report marks reused sets with the same letter. The holdout is the reader brief. Copper Vale and Juniper Wash are familiar fixtures and repeated exposure could improve later answers. Treating the 48 generated rows as independent observations would overstate the evidence.

The [measurement notes](research-pilot-methods.md) explain provisional margins, variance across briefs, stratified resampling and agreement by dimension. Separate paired test fixtures exercise preference, comparison and sample size calculations. This single baseline supplies no paired estimates, recruitment target, quality verdict or superiority claim. Learning effects, masking, accessibility, meaningful margins, consent, privacy and retention need review before any separately authorized study.

## Reproduce locally

From the repository root with the locked factory environment and local Playwright browser installed, run the following commands. Keep the JSON receipt outside the new rehearsal directory. Its manifest digest is the independent reference for subsequent verification.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
mkdir -p runs
chart-chandler pilot-plan --seed 13001
receipt=$(mktemp runs/s13-receipt-XXXXXXXX)
chart-chandler pilot-rehearse --seed 13001 > "$receipt"
trial=$(jq -er .directory "$receipt")
pin=$(jq -er .manifest_sha256 "$receipt")
chart-chandler pilot-verify "$trial" --sha256 "$pin"
CHART_S13_TRIAL_RUNS="$trial" python -m unittest discover -s tests -p 'test_pilot*.py'
node tests/renderers/web/pilot-report.mjs "$trial/operator/index.html"
for order in 01 02 03 04; do
  node tests/renderers/web/pilot-preview.mjs "$trial/decks/$order/index.html"
done
```

Set `CHART_CHROMIUM` to a local Chromium executable if using a nondefault browser path. A fresh run gets new registry IDs, timings and hashes. The same seed fixes the presentation schedule in the pinned environment.

The [plan](../runs/s13-pilot-jlxm8ovd/operator/plan.json) freezes source rights, versions, task and specification digests, limits, seeds and analysis settings before job registration. Keep the assignments, [candidate evidence](../runs/s13-pilot-jlxm8ovd/operator/evidence.json) and [controls](../runs/s13-pilot-jlxm8ovd/operator/software-controls.json) in the private operator directory. A failed final machine check, missing evidence or exceeded budget stops the run. Inspect `operator/halt.json` for a handled failure. Treat any directory without a verified manifest as incomplete. Preserve the failure and start a fresh run.

Verification checks the [inventory](../runs/s13-pilot-jlxm8ovd/manifest.json), reproduces the plan and calculations, checks the job bindings in a disposable registry copy and rebuilds the decks and operator report for byte comparison. It does not rerender the atlas or grant acceptance. The separate PDF audit above checks whether the map questions still work on the delivered sheets.

The recorded run has 696 inventoried files. Its manifest SHA-256 is `6f06d530d25487e0aa040cf98b5a919adb30b5639670b821388cf4bafbf3b0b6`. Generated runs stay outside Git.
