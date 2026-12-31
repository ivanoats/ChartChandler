# Synthetic route atlases and autonomous repair

> Names that start with `runs/` refer to proofs on the maintainer's Mac. They are not in this repository.

The latest results are in the task comparison (`runs/treatments-c18haikb`), which includes the corrected trail at North Bluff, Copper Vale sheet 2. The [experiment notes](experiments.md) explain the change and the limits of these tests.

The following review predates that correction. It describes the offline review in `runs/atlas-review-oe0ojarg`. Use the commands below to generate your own.

## Inspect a repair

Look at **Aspen Terrace**, **Quarry Steps** and **Copper Ford** on Copper Vale sheet 1. All three names competed for the same space. The first search could not find enough room beside the symbols. The second allowed leaders. Use the comparison menu to inspect the intermediate attempt. Switch to sheet 2 to see a sheet that stayed unchanged.

On Juniper Wash, start with **Split Rock** and **Fox Spring** on sheet 1. All three sheets had collisions. Alternate positions resolved them in one correction. Each page comparison includes the whole atlas result underneath. Expand **Independent checks and recovery** for the print and browser reports. The PDF and Map links open the selected sheet in the corresponding attempt. Use the GeoJSON link to inspect the editable source.

| Fixture | Projected route | Stops | Sheets | Initial conflicts | Successful strategy |
|---|---:|---:|---:|---|---|
| Copper Vale | 4.71 km | 8 | 2 | Aspen Terrace, Quarry Steps and Copper Ford | Leader lines |
| Juniper Wash | 7.57 km | 11 | 3 | Split Rock and Fox Spring, Raven Ridge and Rim Spur, Mesa View and Juniper Pass | Alternate positions |

The survey, ink and heath palettes use the same geometry. The atlas covers each route with overlapping 6 × 9 inch pages at 1:20,000. Compare each 500 m scale bar with 25 mm at actual size. Both source collections are invented. Contour-like lines illustrate valley form and have no elevation values or measured interval. Map distances are planar UTM distances. These files have no navigational use.

## Run locally

Use the [workspace setup](../README.md#set-up-the-workspace) with the locked Python environment and local Playwright Chromium. The [typefaces](../assets/fonts/README.md) are in the repository. The synthetic harness creates a new isolated directory and uses test decisions only. Its first line gives the run directory. Substitute the new paths for the examples in subsequent commands.

```sh
uv run --project services/factory --frozen python scripts/atlas.py
uv run --project services/factory --frozen python scripts/atlas_review.py runs/atlas-jw96zpav
node tests/renderers/web/atlas-review.mjs runs/atlas-review-oe0ojarg/index.html
```

Limit the first command with `--source copper-vale --style atlas-survey-v1` for a four-job smoke test. The default tests both valleys and all three palettes. Run the review command after the workers finish. It refuses ledgers with active journals. It creates a separate directory and ZIP. The ZIP includes the original, intermediate and final print and web views, editable data, per-attempt evaluations, paired evidence and a file manifest. Keep the original run directory for a full ledger audit.

To inspect the actual Studio with isolated copies, build it and use the existing smoke harness. It starts local servers on temporary loopback ports, then stops them.

```sh
pnpm build
node scripts/studio-smoke.mjs runs/atlas-jw96zpav
```

## Prepare a draft without starting a job

```sh
uv run --project services/factory --frozen chart-chandler atlas-draft copper-vale --medium print --style atlas-survey-v1
```

The command prints a standard MapSpec draft. It grants no execution rights. Use the existing CLI draft, review, approve, enqueue and work commands for a separately reviewed operator job. The approved limits may be reduced before registration. Zero disables repairs. A blocked job retains its evidence. Check status and events for the chosen placements, prior manifest hashes and repair counts.

## How the factory decides

1. [Source policy](../services/factory/chart_chandler/data/atlas.py) opens a registered synthetic fixture by digest. It checks feature identity, geometry, stop alignment, rights and approved style. The [fixture generator](../scripts/atlas_fixtures.py) documents provenance and refuses to overwrite files.
2. [Sheet planning](../services/factory/chart_chandler/design/atlas.py) selects the first fitting scale from 1:20,000 to 1:50,000. It fits one row of up to six sheets with 20% overlap. Every stop must fit at least one inset frame. Adjacent sheets can repeat a stop.
3. [Rendering](../services/factory/chart_chandler/renderers/atlas.py) draws identical projected paths in PDF and SVG. The first pass tries a preferred offset for each name and favors positions clear of roads. A correction may search alternative offsets, then allow leaders. The search stops after 5,000 candidate trials per sheet. It leaves unresolved names visible for evaluation. Within an affected sheet, other names may move to make space.
4. [Independent inspection](../services/factory/chart_chandler/evaluate/atlas.py) reprojects the frozen GeoJSON, checks the rendered marks, compares PDF and PNG pixels and measures label bounds against the frame, other names and stop symbols. Browser checks run offline at 390 and 1280 CSS pixels. The [worker policy](../services/factory/chart_chandler/workflow.py) requires an isolated LBL-01 failure and permits only the two named strategies. An incomplete machine observation cannot trigger repair.
5. [The paired evaluator](../services/factory/chart_chandler/evaluate/atlas_pair.py) checks the ledger, approval record, archive hashes, events, shared geography, repeated results and recovery after the first revised render. The supplemental RUN-01 result does not change individual histories. VIS-01 still needs owner review.

## Independent critique

The [first critique](reviews/atlas-01.md) led to a Water swatch, road-aware placement, whole-name comparison crops and captions that distinguish atlas results from sheet changes. The [follow-up](reviews/atlas-02.md) confirmed those changes on screen. The Fox Spring backing still covers a short section of stream. Keeping hydrography visible near road crossings is a useful next placement test. The current label check measures text against other labels, symbols and the frame.

## Limits and next work

The general planner is tested on two pinned sources in the same UTM zone. A new source requires approved rights, registration and independent controls. These atlases provide editable GeoJSON. The specialist Larchwater renderer still supplies a QGIS project, DEM and book pages. The new label policy does not run on that renderer. The current web atlas uses fixed SVG coordinates. A fitted 320 px viewport reduces 11-unit lettering to about 9.4 CSS pixels. The stop list and zoom provide a larger view. Paper, assistive technology and the visual suitability of each treatment remain separate review tasks.

## Register a synthetic route

1. Put one invented `<slug>.geojson` in `fixtures/`. Follow the existing atlas inventory, including one west-to-east trail, attached stops and named endpoints. Use WGS84 coordinates in the supported UTM zone. Record the SHA-256 of the file bytes.
2. Add one `standard` entry to [the catalog](../spec/atlas-catalog.json) with the title, file, digest, default series scale and sheet count. Leave the six historical trials unchanged. The [loader](../services/factory/chart_chandler/data/catalog.py) validates the registrations at startup. Restart the factory and rebuild Studio to pick up changes. Pilot and practice entries stay out of the selector.
3. Have an independent evaluator register the expected source group, scale, sheet count and file digest in [the evaluator controls](../services/factory/chart_chandler/evaluate/atlas.py). Check the map against the actual source. The evaluator never takes expected results from the producer catalog.
4. Run `services/factory/.venv/bin/python scripts/check_portability.py` in the [prepared workspace](../README.md#set-up-the-workspace). The [drift check](../tests/acceptance/test_atlas_catalog.py) names any differing field. The [producer tests](../tests/data/test_atlas_catalog.py) recalculate the default series and exercise a temporary extra registration.

The catalog supplies the live source allowlist when the factory loads the frozen intake schema. Standalone readers of the original schema see its historical list. A catalog entry grants no rights, job approval or permission to use real data.
