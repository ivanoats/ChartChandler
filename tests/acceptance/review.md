# Independent review of a candidate

Use a fresh record per candidate. Keep notes outside the candidate folder. Record the job ID, artifact SHA-256 digests, brief, intended reader and task, reviewer and date. Include the relevant page or zoom, display dimensions or print size, color mode, annotated detail and a specific remedy for every issue.

## What to inspect

Print the PDF at actual size, check trim and binding, and line up adjacent sheets. Compare the PNG at the intended size. Open the editable project in an isolated, offline QGIS session and verify layer references after relocation. For the web map, check wide and narrow views, keyboard-only operation, focus order, zoom, reset and the stop list. Repeat visual inspection in grayscale and with color-vision simulations. Use the [cartographic design guide](../../docs/cartography.md) and [quality thresholds](../../docs/quality.md).

| Dimension | Evidence question |
|---|---|
| Visual hierarchy | Can a reader find the route first, then both terminals? |
| Figure–ground | Does the route stay distinct across the whole map? |
| Legibility and label placement | Are the smallest labels readable and unambiguously attached, with no collisions? |
| Selection and generalization | Does every retained layer help the task? Have simplification and omissions preserved the geography? |
| Symbols and legend | Do perceptual variables convey the intended order or category? Do the key, units and marks agree? |
| Typography, composition and marginalia | Are title, scale, source, date, limitations and uncertainty readable with a clear hierarchy? |
| Terrain contrast | Does relief aid orientation without competing with foreground marks? |
| Edge matching | Do line weights, labels and crossings stay consistent at the neatline? |
| Accessibility and audience fit | Can a reader perform the task without color or a pointing device? What could they misunderstand? |

For each row record 0 for failure, 1 for revision or 2 for meeting the purpose. Explain any inapplicable row. The provisional threshold requires every applicable score to be at least 1 and a mean of at least 1.5. Record the decision and owner's explicit sign-off separately. A high score cannot waive a blocking check. The evaluator leaves VIS-01 unverified pending independent review. A producer-supplied review file has no authority.

## Scope of the probes

Run `PYTHONPATH=services/factory uv run --project services/factory python -m unittest discover -s tests/acceptance -v` from the project root. The small in-memory test datasets exercise individual probes. They do not qualify as deliverables.

The single-sheet print fixture uses a centered 1 km engineering grid at 1:10,000. The optional facing pair splits it at 500 m. The evaluator measures intersections of PDF strokes with the frame in points, converts to metres, and checks both against (500, 400) and each other. This tests the vectors. Inspect clip masks, overprinting and visual continuity on the actual spread. Project checks read QGZ layer paths and decode GeoPackage features independently. A native project reopen remains a separate check.

For an offline web candidate, run `node tests/acceptance/web.mjs path/to/artifacts` with Playwright Chromium available or set `CHART_CHROMIUM` to the local executable. The probe intercepts requests at a synthetic loopback origin. It verifies the rendered layer query, a canvas change, attribution and keyboard interactions. It covers the local test adapter only. Do not open untrusted bundles. Browser launch failures leave checks unverified.

Compare independent print directories using `chart_chandler.evaluate.compare_print_runs(primary, repeat)`. This compares pinned inputs and versions, exact feature controls, labels, decoded PNG pixels and PDFs rasterized at 144 dpi on the same machine. Retain the separate kill/restart event trace and artifact hashes. Repetition alone cannot establish crash recovery. Single-run reports leave RUN-01 unverified.

## Geographic sibling controls

The invented WGS84 pair uses a separate print grid at 1:12,500 in World Mercator (EPSG:3395). Independent expected easting and northing use the WGS84 ellipsoid with semi-major axis 6378137 m and flattening 1/298.257223563. For radians λ and φ and eccentricity e, use x = aλ and y = a(atanh(sin φ) − e atanh(e sin φ)). These frozen controls are independent of renderer output. Both printed sheets must intersect the common edge at (−3339584.724, 442.297) metres within 1 m. The single web view has no physical sheet edges. Its route includes the equivalent vertex at (−30°, 0.004°), which is verified by GEO-02. This alone does not prove adjacent rendered views.

Use `chart_chandler.evaluate.compare_media(print_artifacts, web_artifacts)` to compare the actual GeoPackage and GeoJSON, including that vertex and both endpoint features. The function tests positions and identities. Approval, snapshot hashes, browser visibility, style, and human interpretation are separate gates.

## Comparing complete benchmarks

Run `scripts/benchmark.py` twice with the locked factory Python, once with `--example fictional-print` and once with `--example fictional-web`. Set `CHART_PRINT_RUNS` and `CHART_WEB_RUNS` to the respective completed local benchmark directories. Set `CHART_CHROMIUM` if the Playwright browser is installed in a custom location. Use trusted local outputs only.

```sh
uv run --project services/factory python -m chart_chandler.evaluate.benchmark "$CHART_PRINT_RUNS" "$CHART_WEB_RUNS"
uv run --project services/factory python -m unittest discover -s tests/acceptance -v
```

The comparison opens the ledgers read-only. It verifies that each medium produced a recovered job followed by a clean run, checks every checkpoint and its files, and reruns independent evaluation including offline Chromium. It measures the delivered web route at the common meridian against each plotted seam. This is evidence for the pair, and does not alter the original reports. Exit zero means the automated comparison passed. The supplemental report still records VIS-01 as unverified and acceptance as false.
