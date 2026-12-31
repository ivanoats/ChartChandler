# From proposal to independent checks

> Names that start with `runs/` refer to proofs on the maintainer's Mac. They are not in this repository.

Open `index.html` in the local comparison (`runs/proposal-trials-dbt_rhd9`) to compare each first and last sheet. Expand Print or Web for the original files, intermediate attempts and independent reports. Select a sheet for the full-resolution PNG.

| Synthetic input | Selected design | Observed correction in both media |
|---|---|---|
| [Sketch workshop](../examples/intake/workshop.json) | Juniper Wash, 2 portrait sheets at 1:30,000, Ink, 14 pt stop names, hatched woodland | Alternate positions cleared three overlapping pairs. |
| [Trail class](../examples/intake/trail-class.json) | Copper Vale, 2 portrait sheets at 1:20,000, Field survey, 14 pt stop names | Alternate positions left collisions. Leader lines cleared the remaining conflicts. |
| [Tree cover](../examples/intake/tree-cover.json) | Copper Vale, 1 landscape overview at 1:25,000, Heath, 11 pt stop names | The second correction used leader lines. One of the two available sheets was enough. |

All seven jobs, including the restart trial, used isolated synthetic approvals. The linked sheets are candidates for review. Each job ended at `BLOCKED` with only the owner review and separate repeatability checks unverified. These observations concern measured labels, coverage and delivery. Reader performance and the suitability of the editorial choices still need human judgment.

## Prepare a review

Use **Prepare MapSpecs** under the proposed design in [Studio](intake.md#in-studio). Inspect the source, format, type, scale and repair limits. Download a separate draft for each medium. This step writes no registry record. Alternatively, run the following commands after [workspace setup](../README.md#set-up-the-workspace).

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
mkdir -p runs
out=$(mktemp -d runs/review-XXXXXX)
chart-chandler propose examples/intake/workshop.json --html "$out/design.html" > "$out/proposal.json"
chart-chandler proposal-drafts "$out/proposal.json" --output "$out/drafts"
chart-chandler draft "$out/drafts/print.mapspec.json"
```

Studio and the CLI generate [MapSpec 0.2](adr/043-reviewed-mapspec.md). Inspect `reviewed_proposal` for the original answers and design constraints. Use `--mapspec-version 0.1` only to reproduce the older format.

The conversion prints the canonical hash of each MapSpec. The last command registers the print draft and returns its registry ID and hash. Use `chart-chandler review DRAFT_ID` to inspect the stored specification. Compare the purpose, audience, permissions, every required layer, print geometry or web controls, limits and final restrictions against the proposal. Check that the displayed hash matches the intended sibling. Use the CLI approval command only after explicit reviewer authorization for that exact draft. Repeat registration and review separately for web.

After approval, `chart-chandler enqueue APPROVAL_ID` selects the proposal worker. `chart-chandler work JOB_ID` runs the stages. Use `chart-chandler status JOB_ID` and `chart-chandler events JOB_ID` to inspect the result. A review stop returns exit 1 from work. Check the actual reports before interpreting any blocked state. Studio compares original and revised atlas sheets from the local registry.

## When a draft is unavailable

- Keep the original proposal JSON. Editing the selected plan, alternatives or numeric representation can invalidate the binding. Revise the answers and regenerate the proposal.
- The current worker requires a [registered synthetic route](atlas.md#register-a-synthetic-route), EPSG:32626, an overview or portrait series and a denominator of 20,000, 25,000, 30,000 or 40,000. Bounding boxes without a pinned source and proposals at 1:50,000 remain advisory.
- The reference stop sizes are 11 or 14 points on paper and the corresponding SVG units on screen. The browser zoom changes the displayed size. New runs use ReportLab for print and standalone SVG for web. The separate Meridian Reach pipeline still uses QGIS and MapLibre.
- Only measured placement defects qualify for up to two corrections. Missing evidence, wrong type size, changed hatching, altered source or approval, and other blocking failures prevent automatic correction. Never change the request to resolve a collision.
- A proposal can establish physical fit. The free-text task and qualitative design principles still need a human check. No new source rights, geographic facts or accessibility certification follow from a successful trial.

## Reproduce the local comparison

With the pinned Python environment and local Playwright Chromium, run `python scripts/proposal_trials.py`. It reads only the three repository examples above and creates a fresh test registry under runs. The trial checks approval linkage, candidate files, independent findings and exact frame parity across media. It interrupts a separate Copper Vale print process immediately after the first repair transaction and compares every product hash with the uninterrupted job. Run `node tests/renderers/web/proposal-trials.mjs TRIAL_DIRECTORY` against the newly printed folder. The trial record preserves job IDs, attempt paths, evidence hashes and repair decisions.

The [architecture decision](adr/021-planned-repairs.md) explains the adapter and recovery rules.

## Decide on the rendered candidate

Use [candidate review](human-review.md) for the final attempt. The original comparison interrupted a process between stages. Its ledger alone cannot establish recovery of a pending checkpoint. The new review trial interrupts during the render commit and preserves a distinct recovery event.
