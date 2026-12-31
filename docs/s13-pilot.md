# S13 atlas reading rehearsal

[Measurement plan](research-pilot-methods.md) · [Reproduce the local rehearsal](#reproduce-the-local-rehearsal) · [Matched proof generator](../scripts/pilot_stages.py)

**This is a local software rehearsal.** No reviewers were recruited and no answers were collected. Reading times, ratings and responses in the calculation checks are artificial. The production timings, repairs and map checks come from local factory jobs. No release or human study has been approved.

## Inspect one order without publisher cues

The style comparison and report are operator tools. They reveal all twelve maps, and their file paths identify the project. To experience a first exposure, start with a single standalone order. First create a local rehearsal and keep the receipt as described below. In the same shell, use the saved receipt to export a single order.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
trial=$(jq -er .directory "$receipt")
pin=$(jq -er .manifest_sha256 "$receipt")
chart-chandler pilot-preview "$trial" --sha256 "$pin" --order 1
```

Open the returned `preview` file. The command verifies the rehearsal and copies only the regenerated HTML, public task JSON and 23 PNGs to a fresh temporary directory. The standalone view never links back to the operator. The operating system can clear temporary files. Repeat the command to recreate the preview.

Try four practice questions. Reveal each worked explanation after making a choice mentally. Select **Begin tasks** after the fourth example or **Skip practice** earlier. Once the main set starts you cannot page back into practice. Reloading restarts the viewer. The twelve main tasks show no answers.

Use the arrow keys to change tasks and the sheet buttons to follow the trail across a join. **Full size** opens the original 300 dpi PNG. Use the scale bar on a resized screen. Nothing records clicks, answers or time. The four orders use the same tasks and are alternatives for a single exposure.

## Compare design diversity

Use the receipt saved during the [local rehearsal](#reproduce-the-local-rehearsal). This operator command verifies the manifest and replays the original checks in a disposable registry. It writes a new private directory next to the rehearsal. Keep the two folders together so the original sheet images and PDF links work.

```sh
trial=$(jq -er .directory "$receipt")
pin=$(jq -er .manifest_sha256 "$receipt")
comparison=$(mktemp runs/diversity-receipt-XXXXXXXX)
chart-chandler pilot-diversity "$trial" --sha256 "$pin" > "$comparison"
jq -r '.report, .measurements' "$comparison"
node tests/renderers/web/pilot-diversity.mjs "$(jq -er .report "$comparison")"
```

Keep the report folder and the sealed study folder side by side under their original names. The images and PDF links use relative paths. Open the returned HTML report to compare each set of four final editions. The first sheet links to the whole PDF. Read each row as the largest differences across **all** sheets. The JSON file retains the measurements for individual roles, stops and frames. Only maps for the same task and source are paired. The comparison stops if their scales differ. The four practice maps stay outside the comparison.

An exact set has the same ordered PNG hashes. A close pair meets every [visual threshold](adr/035-visual-convergence.md). The neighbor count includes every map with a close match, even if it could fit into more than one group. The effective count groups editions only when all pairs in a group are close. Inspect groups with little variation before choosing examples. These are provisional indicators. They cannot establish perceptual equivalence or approve a design.

This supplement requires guided plans 3–6, matching private inputs and a compatible environment. Keep the sealed report and reader decks as they were. Never distribute the operator directory to readers.

## Inspect geographic preparation, label placement and rasterization

Compare the new Copper Vale proofs. Choose one stage and a sheet. Select either map to enlarge both around the same point. Pan with the arrow keys and use Escape to fit both sheets again. The links open the original PNG or PDF.

- **Geographic preparation** compares the original atlas path with a separate survey calculation. Inspect the trail crossing the edges of the two adjoining sheets. Both calculations should put the trail and stops in the same place. A noticeable displacement would be a defect.
- **Label placement** compares the original placement search with a compositor that weighs groups of candidate positions. Inspect the cluster around Copper Ford, paying attention to the stream and the nearby names.
- **Rasterization** compares PDFium with Poppler using the same PDF bytes. Look closely at small lettering, contour dashes and the edges of diamond stops. Screen scaling can obscure these differences.

The overview uses ReportLab at 1:25,000. The west and east sheets use Press at 1:20,000. Compare left and right on a single sheet to isolate one stage. Check the [measurement plan](research-pilot-methods.md) for the limits of comparisons across orders.

## Compare rendering, palettes and symbols

Open the Copper Vale comparison after exploring the standalone viewer. These are separate operator proofs. All 24 maps show the same route in the Field edition and Folio layout at 1:25,000. Choose the reader profile and the two settings to hold fixed. Then compare the pair at full size.

- **Renderer** changes how the page is drawn. ReportLab embeds Trebuchet. Press writes its own PDF paths and text using standard PDF fonts. Check label widths and the space between lettering and symbols. The same placement rules can yield different positions.
- **Palette** changes the role colors within the profile. Compare how readily the trail stands out from streams on Survey, how the woods recede on Woodland, and the separation of roads and water in Monochrome.
- **Symbols** changes round stops and continuous contours to diamond stops and dashed contours. Compare the key against the actual linework.

The reader can open the factory's full-resolution PNGs. The operator can open PDFs whose font resources identify the drawing path. Press uses standard faces that other viewers may substitute.

## Two independently designed layouts

Compare Copper Vale side by side. Select an edition and sheet to hold the scale, data and type family constant as you compare the two compositions. Zoom into the full-size maps to compare shorelines and stream crossings. The twelve pairs span four editions, one overview and both pages of a series. Copper Vale is separate from all reader tasks.

- **Folio** puts the map first, with the title and a two-column legend below it. Fine outlines follow the banks and stop at the map edge. The heavier road outline matches the key.
- **Frieze** groups the title, legend and scale above the frame. Each alternating border segment spans one full scale-bar length. A light casing separates streams from the surrounding terrain.

The main comparison shows the four versions that actually appeared across orders for each scored landscape. Composition, edition, renderer, palette, symbols and all three processing stages can change. Within one order, each block of four has two of each composition. Each main question uses each composition twice across orders. All four styles occur six times in each composition across the 48 assignments. The four practice questions split evenly between the layouts.

## Four print styles

Use the operator comparison after trying the viewer. Select any of the twelve main landscapes and open its PDFs for print-size details. The brief still sets the scale, color requirements, frame and label size. The two pipelines use different typefaces.

| Edition | What to look for |
|---|---|
| Field | Sans serif lettering, solid stops and a continuous trail |
| Classic | Italic heading, serif labels and a fine stitched line following the trail across joins |
| Transit | Heavy heading, boxed labels, open stops and a double trail casing |
| Alpine | Condensed or slanted title and woodland chevrons aligned across sheets |

Four new practice areas illustrate sequence, orientation, distance and proximity. Each has a different style. Practice order rotates, and the choices are shuffled. The practice maps add five sheets to the eighteen in each main set. None contributes to the 48 generated observations.

## What changed

| Measure | Original | Masked | Guided | Two layouts | Two renderers | Independent stages |
|---|---:|---:|---:|---:|---:| ---: |
| Worked examples per order | 0 | 0 | 4 | 4 | 4 | 4 |
| Main tasks per order | 12 | 12 | 12 | 12 | 12 | 12 |
| Distinct landscapes per order | 2 | 12 | 16 | 16 | 16 | 16 |
| Distinct map sets across orders | 5 | 12 | 52 | 52 | 52 | 52 |
| Publisher marks on sheets | Yes | No | No | No | No | No |
| Standalone neutral viewer | No | Yes | Yes | Yes | Yes | Yes |
| Drawing pipelines | 1 | 1 | 1 | 1 | 2 | 2 |
| Options per processing stage | 1 | 1 | 1 | 1 | 1 | 2 |

[A2’s generator](../scripts/pilot_geographies.py) varies the trail alignment, channel widths, tributaries, relief, woods and roads. The twelve areas have disjoint extents and 108 distinct stop names. They share no stop names with Copper Vale or Juniper Wash. The [independent evaluator](../services/factory/chart_chandler/evaluate/pilot_oracle.py) rejects renamed copies of the same route by comparing distances along normalized shapes, including reversed routes. All maps still depict fictional east–west trail corridors.

Each of the four reading tasks has three briefs. Each print scale appears three times across the twelve briefs. Six maps are single-sheet overviews and six are two-sheet series.

| Task | Evidence checked on the delivered sheets |
|---|---|
| Sequence | Trace ordered stops in the question’s direction, including across a join. |
| Orientation | Compare stop centres along grid north. |
| Distance | Estimate straight-line separation using the scale bar. |
| Proximity | Compare distance to the nearest stream or road after accounting for linework obscured by labels and symbols. |

Each four-task block in the main set contains all four purposes and all four styles. Adjacent tasks always differ in both purpose and style. Each question uses each style once across orders. Across orders, each task appears twice in each half and at least once in each third. Each choice position is correct three times per order, three times per style and once per task across orders. These controls reduce repeated exposure and balance practice and fatigue across positions. They cannot rule out learning the map style or question format.

Only the deterministic condition ran. Shared source geometry, typography conventions, design constraints and notices might still identify the producer. No model or professional reference comparison was available. [ADR-032](adr/032-independent-stages.md) records the limits. The [measurement notes](research-pilot-methods.md) explain provisional margins, resampling and agreement. Generated results cannot establish human performance, the required sample size or a winner.

## Reproduce the local rehearsal

Ordinary atlas maps keep the [bundled Liberation faces](adr/027-bundled-typefaces.md). Special ReportLab study editions require local macOS Supplemental fonts. These fonts are excluded from the package. Version 6 uses the [pinned local Poppler executable](../services/factory/chart_chandler/renderers/print/poppler.py). The operator checks its SHA-256 before planning. A missing or changed executable blocks the rehearsal. The other rasterizer is PDFium. Earlier rehearsals require their own recorded dependencies.

The [source catalog](../services/factory/chart_chandler/data/atlas.py) and generator ship separately from the private evaluation tasks. The local research workspace needs `fixtures/oracles/s13-masked.json` and `fixtures/oracles/s13-practice.json` matching their A6 pins. The original roster is used only for legacy verification. A checkout without the matching file refuses to run the rehearsal. Generated evidence stays outside Git.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
mkdir -p runs
chart-chandler pilot-plan --seed 13001
receipt=$(mktemp runs/s13-receipt-XXXXXXXX)
chart-chandler pilot-rehearse --seed 13001 > "$receipt"
trial=$(jq -er .directory "$receipt")
pin=$(jq -er .manifest_sha256 "$receipt")
chart-chandler pilot-verify "$trial" --sha256 "$pin"
CHART_S13_TRIAL_RUNS="$trial" python -m unittest discover -s tests -p '*pilot*.py'
CHART_S13_ATTACHMENT_RUNS="$trial" python -m unittest tests.acceptance.test_label_attachments -v
node tests/renderers/web/pilot-report.mjs "$trial/operator/index.html"
for order in 01 02 03 04; do
  node tests/renderers/web/pilot-preview.mjs "$trial/decks/$order/index.html"
done
```

Keep the receipt outside the rehearsal folder. Set `CHART_CHROMIUM` for a nondefault local Chromium executable. New runs get new IDs, elapsed times and hashes. The seed reproduces ordering in the same environment. Preserve failures for diagnosis. A handled failure writes `operator/halt.json`. A directory without a verified manifest is incomplete.

To reproduce the 36 stage comparisons, run `python -m scripts.pilot_stages` from the repository root. Set `directory` to the first output line. After all 16 jobs finish, check the matched sheets and browser controls.

```sh
CHART_S13_STAGE_PROOFS="$directory" python -m unittest tests.acceptance.test_matched_stage_proofs -v
node tests/renderers/web/pilot-stages.mjs "$directory/index.html"
```

To reproduce the earlier 36 renderer, palette and symbol comparisons, run `python -m scripts.pilot_pipelines` in the factory environment. Set `directory` to the first output line. After all 24 jobs finish, run `node tests/renderers/web/pilot-pipelines.mjs "$directory/index.html"`. This uses Copper Vale and needs no private roster.

To regenerate just the layout pairs, run `python scripts/pilot_layouts.py` in the factory environment. The first output line identifies a fresh directory. Open its `index.html` after all 16 synthetic jobs complete. Verify the comparison with `node tests/renderers/web/pilot-layouts.mjs "$directory/index.html"`, setting `directory` to that first line. This command needs no private roster.
