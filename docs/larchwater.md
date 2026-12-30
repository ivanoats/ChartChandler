# Larchwater Basin

A fictional cartographic study for comparing visual hierarchy. Trace the 13.4 km trail from Alderford over the river to West Narrows, then past Fern Bridge to Kestrel Tor. Look for the point where the switchbacks start. Can you follow the route without losing the shape of the valley?

## Compare the plates

Open `study.html` from the generated folder. The viewer works directly from disk. Use 1, 2 and 3 to switch maps without losing the current zoom. **Compare** places a draggable boundary between two maps. Focus it and use the arrow keys for fine adjustments. Grayscale shows how much of the hierarchy survives without hue. Zero restores the full extent.

| Treatment | Design choice | Where to look |
|---|---|---|
| Field survey | 40 m contour interval, labeled 200 m index contours, woodland tint, road casings and a vermilion trail | Around Alderford, does the trail separate from the highway and streets? Can you read the gradient on the final ascent? |
| Relief atlas | Elevation tints, oblique shading, serif labels and a plum route. Contours are omitted. | Follow the tributaries into the lake. Compare the higher ground south of Mica Landing with the low ground around the outlet. |
| Night trail | Dark shaded terrain, 100 m contours, fewer road labels and a gold trail marked every 2 km | Can you follow the turn around Fern Bridge and distinguish the distance ticks from named stops? |

The three plates use one 16 × 10 km north-up frame and the same source geometries. The three-page PDF uses 340 × 248 mm sheets with a 320 × 200 mm map frame at 1:50,000. Use actual size for the stated ratio. The bar scale follows uniform resizing. The overview PNGs are 3200 × 2000 pixels. Text on the PDF maps uses vector outlines.

## Geography and limits

The hand-shaped lake, route and valley courses share a local engineering grid. All names and coordinates are invented. The terrain uses seeded multi-scale ridges, valley envelopes and an elevation raster at 10 m spacing. Stream paths that cross divides are culled, and minor height reversals are corrected at sampled vertices. The blue tint along the lake margin is decorative. It carries no depth information.

The resulting study includes 58 stream and river features, 6 named summits, 3 settlements, 9 roads, 43 street segments, 228 buildings and 68 field parcels. It exercises label placement, drainage, road crossings, relief and figure–ground contrast. It has no Earth location and provides no navigational or hydrological assurance.

Open `Larchwater.qgz` with the companion files alongside it. The three styled plates are aligned raster references. Enable the editable sources group for 11 vector layers in `larchwater.gpkg` and the elevation raster. Adjust the design code to change placement and styling. QGIS may report that the local grid has no ellipsoid. Do not assign a real-world CRS.

## Rebuild and verify

Run from the project root using the locked factory and QGIS 4.4.1 environments described in the README. The generator prints the newly created folder. Set `STUDY` to that path. The optional GIS reader dependencies and Playwright browser are needed for the inspection commands.

```sh
uv run --project services/factory --frozen python scripts/larchwater.py
uv run --project services/factory --frozen --group gis-check python tests/design/check_larchwater.py "$STUDY"
node tests/renderers/web/study.mjs "$STUDY/study.html"
```

The local study uses the QGIS app's Python, GDAL and Qt drawing tools. The generator reopens the project, checks layer validity and records artifact hashes and style parameters. The checks cover the route endpoints, roads outside the lake, geometry validity, peak elevations, downstream sample heights, label bounds, page dimensions and viewer controls. They cannot assess ambiguous associations, legibility or aesthetic preference.

This design experiment is separate from the Meridian Reach acceptance benchmark. Its study folder has no owner approval. It changes neither production fixture permissions nor existing review evidence.
