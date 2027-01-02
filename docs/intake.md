# Plan a map without a registered brief

> Names that start with `runs/` refer to proofs on the maintainer's Mac. They are not in this repository.

Start with a reader task and an audience in your own words. Select the needs that should affect the design, enter a maximum page count and choose a synthetic trail. The CLI also accepts a WGS84 rectangle for planning only. Chart Chandler compares the layouts, shows how the area fits and explains the recommendation. No brief ID or renderer selection is required.

## Try the three examples

| Input | Offline review | What to notice |
|---|---|---|
| [Sketch workshop](../examples/intake/workshop.json) | Two sheets (`runs/planning-proofs`) | A shared paper and tablet edition calls for Ink, 14 pt reference labels and a 1:30,000 series. The shaded band shows the join. |
| [Fictional district](../examples/intake/district.json) | One overview | With up to three pages available, prioritizing fewer sheets picks one web reference frame at 1:40,000. Switching to detail picks three at 1:20,000. The outline represents requested bounds. |
| [Conflicting limits](../examples/intake/conflict.json) | Two ways to revise | Juniper Wash cannot fit one sheet at 1:20,000. Keep the scale and allow three pages, or keep one page and allow 1:40,000. No compromise is applied automatically. |

The reviews open directly from disk on the original machine. Generated outputs are ignored by Git. Use synthetic requirements only.

## In Studio

After [workspace setup](../README.md#set-up-the-workspace), start the local API and Studio in separate terminals from the repository root.

```sh
uv run --project services/factory --frozen uvicorn chart_chandler.api:local_app --factory --no-proxy-headers --host 127.0.0.1 --port 8000
pnpm dev
```

Open [Plan a map](http://127.0.0.1:3000/plan). Set the task, audience, needs, geography and budget. Studio offers standard routes from the [synthetic catalog](atlas.md#register-a-synthetic-route), including Copper Vale and Juniper Wash. The [Studio setup instructions](../README.md#development-and-review) cover the local API address. Expand **Media, layout and scale limits** to add hard constraints. Choose **Propose design**. Save the answers and proposal JSON before changing a field. Edits clear the recommendation and cancel outstanding requests. The planner retains no session or history.

## Keep names off roads and streams

For a standard synthetic print map, choose **Waterways** and **Print**. Under **Media, layout and scale limits**, select **Keep labels clear of streams**, then **Also keep labels clear of roads**. A leader is the line connecting a displaced name to its stop. The planner favors short leaders with few crossings. Turning off stream clearance clears both choices.

In the JSON requirements, include `"water"` in `needs` and set both `stream_clearance` and `road_clearance` to `true`. Omit the latter to preserve the earlier stream-only placement. These choices require a new proposal and MapSpec. For Juniper Wash and Copper Vale, [compare print designs](visual-jobs.md#compare-print-designs) with the same clearance requirement across all options. They do not enable any model.

The combined search also keeps names and their leaders clear of open water. It can set two words on [two centered lines](adr/050-label-association.md) at the original size. Near a shoreline, a [stepped background](adr/051-shoreline-clearance.md) can leave space beside the shorter word. A [second search](adr/053-leader-crossings.md) can shift a neighboring name or stagger two words to clear more leader crossings. When that move lengthens a leader, [version 5](adr/054-compact-leaders.md) can fit the name into the open corner beside its neighbor. Check that each word reads with the correct name.

A dense sheet may lack room for every name. The independent evaluator checks the printed name backgrounds against both networks and checks each leader against its own stop. If the bounded placement retries cannot clear the conflicts, review the page budget or try a series at a larger scale. The worker keeps the specified type size and stop locations.

### Compare the two placement options

After [setup](../README.md#set-up-the-workspace), run the rules-only comparison from the repository root.

```sh
services/factory/.venv/bin/python scripts/compare_clearance.py
```

Open `index.html` in the directory printed first. The script uses the two synthetic waterway requests from the [paired screen](local-agent-trials.md#compare-stream-placement) in a new test registry. Each pair keeps the geography, scale, type and sheet frames fixed. Choose a stop name to highlight its text and dot on both maps. Dashed rings mark crossings with road and stream centerlines, including contacts under a dot. Choose the name again to hide the outlines. On sheet 1 of each map, check the shoreline at Beech Run on Alder Fork and Fern Steps on Basalt Brook. Trace both Fern Steps and Scree Fan to their dots. Check West Shelf on Alder Fork sheet 1 and Fern Ford on Basalt Brook sheet 2 at full size. Follow each road and stream past the stop. The expected end state is `BLOCKED` for human review and repeatability checks. Test records never approve a map.

The comparison counts text bounds touching centerlines. The combined option also checks the wider painted background against the road casing and stream stroke. Read `measurements.json` for per-sheet counts, total and maximum leader lengths, intersections including those under symbols, and lengths running within 3 pt and 15 degrees of either network. Under `details`, each sheet has `readings` keyed by name. A positive `center_margin_pt` means the center of the label is closer to its own dot than to the nearest alternative. The `margin_pt` value uses the outside of the full text box. For a two-line name, `text_margin_pt` uses the two individual text boxes together, excluding the space beside a shorter word. `row_center_margins_pt` reports the center advantage of each line. The comparison flags `text_margin_pt` below 1 pt. Inspect these names and pairs under `stacked_with`.
The fields `water_text_pt2` and `water_backing_pt2` measure open water under the printed rows and their backgrounds. Both use the union of projected water and the fills in the PDF, so the same patch of water counts once. `water_pt` measures leader centerline length over the same water. Read `water_hits`, `water_backings` and `water_leaders` for counts of contacts with projected or printed water on a sheet. These include touches with zero area or length and account for the full width of each leader’s white border. For older PDFs, malformed rings remain subject to shoreline registration but contribute no fill to these measurements. Versions 3 through 5 reject malformed rings and fills that extend across the frame, recognize water rectangles, verify opacity and treat water contact as a placement defect.

Check `stream_clearance_fallback` in the render manifest for each sheet and placement mode. In the combined search, `limited:best` means the search stopped with a complete layout and alternatives left to try. This can happen in the first search, during crossing reduction or while shortening longer leaders. The note covers the entire placement mode. It does not identify which pass stopped. The `limited:retained` and `no-fit:retained` outcomes keep the prior positions for independent checks. See [ADR-049](adr/049-road-clearance.md).

## From the command line

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
mkdir -p runs
out=$(mktemp -d runs/intake-XXXXXX)
chart-chandler propose examples/intake/workshop.json --html "$out/workshop.html" > "$out/workshop.json"
chart-chandler propose examples/intake/district.json --html "$out/district.html" > "$out/district.json"
chart-chandler propose examples/intake/conflict.json --html "$out/conflict.html" > "$out/conflict.json"
```

The last example intentionally exits 1. Use `-` for standard input. The optional HTML destination must be new. The CLI prints a JSON result for exit 0 (`proposed`) and exit 1 (`needs_input` or `blocked`). Exit 2 indicates an invocation, file or JSON error. Inputs are limited to 64 KiB of UTF-8 JSON. Duplicate keys and nonfinite numbers are refused.

## How to read the proposal

- **Purpose and audience** retain the original wording. The planner uses explicit needs as constraints. It does not parse free text for hidden instructions. State all essential needs in the controls, then check the proposal against the prose.
- **Needs** include orientation, water, woodland, monochrome, paper, interactive, large type and offline use. Paper requires print. Interaction requires web. Both together propose paired outputs. Automatic delivery otherwise defaults to print. Everything stays local. The broader `interview` command still covers graphics, GIS and workflow questions.
- **Style** starts from a registered palette. Monochrome takes precedence, with weight, shape and hatching cues. Woodland otherwise selects Heath. Field survey handles the remaining cases. Large type changes the proposed label size from 11 to 14 pt. Final label fit, accessibility and reader effectiveness require proofing.
- **Geography** in Studio selects a standard route with all stops. The CLI also accepts a WGS84 box in west, south, east, north order. Boxes must lie in one ordinary six-degree UTM zone and one hemisphere, strictly between 80° S and 84° N. Bounding-box proposals carry a null source hash. They require new data and rights review. The line diagram shows the projected trail or boundary within the sheet frames. It is a coverage aid only.
- **Planned print requests** in JSON can also select a [pilot landscape](../scripts/pilot_geographies.py) by its source slug, such as `reed-fen`. A print request with `"imprint": "neutral"` omits publisher marks while keeping the source credit and safety warning. Other print requests retain their ordinary imprint. The new sources and neutral option are print-only. See [ADR-028](adr/028-masked-pilot.md).
- **Print style** on a neutral JSON request can specify `"edition": "field"`, `"classic"`, `"transit"` or `"alpine"`. This selects lettering, trail casing, stop symbols and supporting marks. The planner still honors the reader’s palette and text requirements. Omit the edition for the original treatment. See [ADR-029](adr/029-guided-pilot.md).
- **Page composition** is optional for a neutral print edition. Set `"composition": "folio"` for a lower title, two-column key and outlined banks. Set `"composition": "frieze"` for an upper key, graduated frame and cased streams. The separate `layout` setting still selects the map frame and page series. Omitting composition retains the earlier template. See [ADR-030](adr/030-independent-print-layouts.md).
- **Rendering options** for a composed neutral print edition come as a group. Use `"pipeline": "press"` or `"reportlab"`, `"inks": "alternative"` or `"standard"`, and `"symbols": "diamond"` or `"round"`. Either engine can use any combination. Both Ink palettes stay monochrome. A partial group requires clarification. Omit all three to preserve the earlier plan. See [ADR-031](adr/031-independent-pipelines.md).
- **Production stages** on a complete neutral print treatment may be specified together. Choose `preparation` from `atlas` or `survey`, `lettering` from `classic` or `compositor`, and `rasterizer` from `pdfium` or `poppler`. Lettering selects label placement independently of the print edition. The worker checks for the pinned local Poppler executable before using it. Omitting all three retains the earlier behavior. See [ADR-032](adr/032-independent-stages.md).
- **Sheet budget** allows one to six reference views. A landscape overview uses a 7.5 × 4.75 inch map frame. The portrait series uses 4.75 × 6.5 inch frames arranged west to east with 20% overlap. Each frame reserves 8% along each edge. A series can fit on one sheet. North–south stacking and rotation are outside this planner.
- **Scale and width** use projected metres at the full reference frame width. A denominator ceiling of 30,000 permits 1:20,000, 1:25,000 and 1:30,000. The other planning scales are 1:40,000 and 1:50,000. The latter exceeds the current atlas worker profile. Screen zoom varies.
- **Priority** sorts by finest scale then fewest sheets, or by fewest sheets then finest scale. The overview wins exact ties. Every listed alternative satisfies the same hard limits. Blocked results give possible edits for review.

Each proposal includes the answer hash, reference profile hash, source hash when available, projected page extents, stop identities and next steps. The reference profile hash describes the starting style. Proposed overrides still need verification. [Prepare reviewable MapSpecs](proposal-trials.md) from an unchanged, eligible proposal. Each medium requires its own registration and explicit approval. See [ADR-020](adr/020-open-intake.md) and [ADR-021](adr/021-planned-repairs.md).

## Verify locally

```sh
python -m unittest discover -s tests/intake
python -m unittest tests.design.test_feasibility tests.acceptance.test_open_intake
pnpm typecheck
pnpm build
```

For the browser check use a fresh temporary `CHART_CHANDLER_ROOT` for the API on port 8000. Start the built Studio with `apps/studio/node_modules/.bin/next start apps/studio --hostname 127.0.0.1 --port 3219`. Run `node tests/renderers/web/intake.mjs "$out"` with local Playwright Chromium available. The script checks the Studio form, rejected origins, request limits, revisions, exports, diagrams and offline HTML at 320 and 1260 pixels. Stop both local processes afterward.
