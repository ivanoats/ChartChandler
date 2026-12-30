# Larchwater Basin field guide

Trace the trail from Alderford to Kestrel Tor. The book and the interactive profile follow the same 13.43 km line. The lake, settlements, topography and route are fictional. Treat this as a local design proof.

## Inspect the proof

Open the PDF in reader order with the cover by itself and even-numbered pages on the left. Print at actual size for the detail scales. Trim to 6 × 9 inches after allowing for ⅛ inch bleed on each side. At 1:40,000 the 2 km bar measures 50 mm.

| Pages | Reader task |
|---|---|
| 1–2 | Locate the trail in the whole basin and compare total climb with descent. |
| 3 | Find the four numbered stops and read distances from the start. |
| 4–5 | Trace the west and east sheets across the binding at 6.00 km. Check the trail against Sable Road, the lake margin and the switchbacks. |
| 6–7 | Compare the slope of the elevation trace with the contour spacing and use the key to distinguish roads, streams and the trail. |
| 8 | Check the schematic sequence and the limits of the invented geography. |

Open `proof/web/index.html` directly from disk. Keep all the accompanying PNGs beside it. Select a waypoint, tap a point on the trail or drag the profile cursor. With the map focused, use + and − to zoom, the arrow keys to pan and 0 to reset. With the profile focused, use the arrows or Home and End. West and East fit the corresponding paper extents with extra context when the viewport is wider.

### Read the interactive profile

In the [updated second edition](../runs/guide-ulw9lmuh/proof/web/index.html), the caption below the graph compares the vertical and horizontal lengths of the same 1,000 m at the current window size. At [390 × 844](../runs/guide-ulw9lmuh/profile-390.png) a vertical metre takes 2.3 times as much screen space. At [1920 × 640](../runs/guide-ulw9lmuh/profile-1920.png) it takes about half as much. The climb itself stays the same. The trail rises about 490 m from 12 km to Kestrel Tor over a horizontal trail distance of 1.4 km. Page 6 and the web caption use the same sentence derived from the profile.

The graph redraws the caption from its coordinate transforms. When the ratio rounds to 1.0 at one decimal place, the [tablet view](../runs/guide-ulw9lmuh/map-profile-768.png) describes height and distance as nearly the same scale. The distance slider references that caption and its keyboard instructions through `aria-describedby`. Run `node tests/renderers/web/guide.mjs runs/guide-ulw9lmuh/proof/web/index.html` to compare the scale with measurements from the rendered line. Substitute a new proof path after rebuilding.

Open a working copy of `proof/print/guide.qgz` with its companion files. The full map is a georeferenced raster reference. The **Editable geography** group has 11 vector layers and the DEM. The two layouts reproduce the sheet extents. The reference labels are baked into the map. Render again to change type, label placement or text. The local grid has no ellipsoid, so PROJ can issue warnings during project export.

## Reproduce locally

Use the [locked workspace and QGIS prerequisites](../README.md#set-up-the-workspace). Set `CHART_CHROMIUM` if Playwright needs the path to an installed Chromium executable. Run from the repository root.

```sh
uv run --project services/factory --frozen python scripts/guidebook.py
```

The command prints a new directory under `runs/` and finally its proof path. It uses the same Factory, DraftStore, approval records, SQLite runner and four stage checkpoints as the CLI. The reviewer is a synthetic test identity in the new ledger. Both media run twice. The first process exits after the render directory rename, then a fresh worker recovers it. A clean run provides the comparison. The isolated renderer and browser access local files only.

The independent evaluator measures the physical bars, page boxes, safe areas, decoded page pixels, map ink, source samples, dynamic web scale and browser pin positions. The paired check validates the recovery traces, hashes, common profile and crossings. Individual jobs remain blocked. The supplemental `proof/comparison.json` records repeatability and cross-medium evidence separately. The proof manifest has `accepted: false`. Review the [cartography](cartography.md) and [quality rubric](quality.md) at actual size before a visual decision.

## Adapt the template

- Start with the [print](../examples/larchwater-print.json) and [web](../examples/larchwater-web.json) specifications. Their registered source is [the frozen archive](../fixtures/larchwater.zip). Inspect the editorial inputs with `unzip -p fixtures/larchwater.zip brief.json`. The archive binds the copy, layer identities and terrain. The original [three-style study](larchwater.md) remains separate.
- [Design](../services/factory/chart_chandler/design/guide.py) takes the split easting, southern edge, frame inches, scale, names and copy from the brief. It derives the shared edge and projects the stops onto the route. It rejects a route outside the spread, multiple crossings and detached stops. A test uses a second extent and scale.
- Distances are planar. Elevations come from the containing 10 m cell every 20 m along the line plus the endpoint. Positive and negative increments are summed separately without smoothing. Totals are sensitive to sampling and synthetic terrain noise.
- [Plates](../adapters/qgis/qgis_renderer/guide_plates.py) prioritize numbered stops, then other named features and contour figures. They use common stroke widths, obstacle checks, independent label placement and a reduced overview. The first road is the primary road. The first two channels are the river and major fork. Preserve those source ranks when preparing a compatible fixture.
- [Book layout](../services/factory/chart_chandler/renderers/print/guidebook.py) owns typography, page rhythm, safe margins, facing map frames, key and profile. [The web template](../apps/map-export/guide.html) consumes the same plan in a local image viewer. Neither template needs place names in its code.
- [Source registration](../services/factory/chart_chandler/data/guide.py) and [independent controls](../services/factory/chart_chandler/evaluate/guide.py) are deliberately specific to this fixture. Future datasets require separate permissions, pinned inputs, matching schema and independent control points. The general intake still offers its three broadly compatible treatments.

## Working proofs on this Mac

The original run is `runs/guide-0x65kgkl`. Open [the book](../runs/guide-0x65kgkl/proof/print/guide.pdf), [the offline map](../runs/guide-0x65kgkl/proof/web/index.html) or [the comparison report](../runs/guide-0x65kgkl/proof/comparison.json). The [overview and notes](../runs/guide-0x65kgkl/notes.jpg), [printed spread](../runs/guide-0x65kgkl/spread.jpg), [grayscale spread](../runs/guide-0x65kgkl/gray.jpg), [joined sheets](../runs/guide-0x65kgkl/joined.png) and [profile and key](../runs/guide-0x65kgkl/profile.jpg) are review aids. The joined sheets omit all page furniture. The PDF supplies the physical scale and margins. Each new run generates a different directory.

## Compare editions

Open the [local comparison](../runs/editions-fjnywpno/index.html), [illustrated critique](../runs/editions-fjnywpno/critique.html) or [paired PDF](../runs/editions-fjnywpno/side-by-side.pdf). The original is on the left. Select **Detail · Sable Road** to compare the first turn. Try **Phone map · 390 px** to see the effect of changing type size and detail density. Both halves pan and zoom together. Swipe aligns the images under a movable divider. Grayscale helps check the trail against roads and relief.

The book pairs are trimmed to 6 × 9 inches per half. Each comparison sheet measures 12.5 × 9.79 inches. Use the separate [revised book](../runs/guide-ulw9lmuh/proof/print/guide.pdf) for printing with bleed. The web comparisons use matched screenshots. Use the Map links for live interaction. Keep the revised [viewer](../runs/guide-ulw9lmuh/proof/web/index.html) together with all its PNG files. Below 0.065 CSS pixels per metre the map uses a simplified locator. Stop names stay at 13 px on narrow maps and 15 px on wider maps.

### Rebuild

Use the setup above. The original is the default. Generate the new treatment with the [second print draft](../examples/larchwater-2-print.json) and [second web draft](../examples/larchwater-2-web.json) through the same worker.

```sh
uv run --project services/factory --frozen python scripts/guidebook.py --edition 2
```

For the two reviewed runs, use their parent directories, including the job ledgers. Replace these arguments for new proofs. Check the supplied review against those proofs or supply a new local HTML review. The report is copied as critique.html and can link directly to the viewer, for example with `index.html?view=turn.png`.

```sh
uv run --project services/factory --frozen python scripts/compare_guides.py \
  runs/guide-0x65kgkl runs/guide-ulw9lmuh apps/map-export/larchwater-review.html
node tests/renderers/web/compare.mjs runs/editions-fjnywpno/index.html
```

The last line of the Python command gives the new comparison folder. Substitute that path in the browser test. Open index.html directly from disk or extract the entire sibling ZIP first. The comparison includes [measured evidence](../runs/editions-fjnywpno/evidence.json). The [first critique](reviews/larchwater-01.md), [intermediate findings](reviews/larchwater-02-draft.md), [second edition critique](reviews/larchwater-02.md), [interactive profile review](reviews/larchwater-02-profile.md) and [final addendum](reviews/larchwater-02-profile-final.md) record the independent review history.
