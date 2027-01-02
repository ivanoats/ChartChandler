# QGIS batch renderer

This standalone program renders synthetic sheets, guide plates and a fictional terrain study. It has no dependency on the ChartChandler factory. It does not approve jobs or grant data rights.

## Install and verify

The launcher uses standard Python 3.9 or later. Rendering needs one of two pinned runtimes.

**macOS.** Install `QGIS-final-4_4_1.app` in `~/Applications` or `/Applications`. Its Python provides QGIS, PyQt6, GDAL, NumPy, Shapely, SciPy and contourpy. The launcher checks its PROJ database and the system Georgia and Avenir Next fonts.

**Linux, amd64.** The launcher expects QGIS 4.4.1 from the official `qgis/qgis:4.4.1-trixie` image, Shapely for `/usr/bin/python3`, and six Liberation 2.1.5 fonts in `/usr/share/fonts/truetype/liberation`. It checks the fonts and `/usr/share/proj/proj.db`, and hides every other installed font. ChartChandler's `docker/print.Dockerfile` builds this runtime.

Both select offscreen Qt, disable PROJ networking, start a fresh profile and refuse any other QGIS version. No fonts, GIS runtime, Python wheels or data services are bundled.

Run the following from the unpacked adapter directory. On a Mac the source launcher needs the developer tools Python. Alternatively install this directory into its own environment with `pip install .` to get the `chart-render` command.

```sh
./chart-render --capabilities
CHART_CHANDLER_NATIVE=1 python3 -m unittest discover -s tests -v
renderer="$PWD/chart-render"
work=$(mktemp -d)
cp tests/fixture/*.json "$work/"
(cd "$work" && "$renderer" job.json && cat result.json)
```

Run `uv build` here to make the independent wheel and source archive. Distribute corresponding source with any binary release. The source archive includes the launcher, build metadata, test fixture and all native scripts. Supply the wheel and source separately from any Apache core distribution.

## File protocol

Call a trusted executable with `--capabilities` and require JSON with `protocol` equal to `map-batch-1` and the requested operation in `operations`. On Linux the reply also has `typefaces`, naming the font set. The same key appears in the `versions` object of each Linux result. Mac replies omit it. Then run `chart-render job.json` in a new private working directory containing only the request and its named input files. Supply trusted local synthetic fixtures only. The application processes data with native libraries and provides no sandbox for untrusted files.

The UTF-8 request has `protocol`, `operation`, and an ordered array of fixed relative filenames in `inputs`. The operation determines the other fields. Do not send credentials, job state, Python objects, expressions or approvals.

- **sheet** uses [the sample request](tests/fixture/job.json) and [local metre grid](tests/fixture/geometry.json). Choose `overview`, `left` or `right` for `sheet`. The alternate WGS84 fixture uses `geometry.geojson` with route, route-start and route-end features, title Meridian Reach, CRS EPSG:4326, extent [-30.005, 0, -29.995, 0.01] and scale denominator 12500. Output consists of map.pdf, map.png, map.gpkg and map.qgz. A consumer can add trim and bleed boxes to the raw PDF.
- **plates** requires `larchwater.gpkg`, `elevation.tif`, `background.png` in that order and `crs` equal to `LOCAL_TEST_METRES`. The layout object supplies title, medium (print or web), edition (1 or 2), scale denominator 40000, frame_in [4.8, 6.8], frames (full, west, east, cover and overview extents in metres) and ordered stops (name, x and y). Edition 2 adds continuation_y_pt and landmarks_km. Both media receive full.png and labels.json. Edition 2 adds context.png, locator.png and screen.json. Print adds west, east, overview and cover PNGs, guide.qgz and full.pgw alongside the staged terrain and vector sources.
- **study** takes an empty inputs array and generates Larchwater.pdf, Larchwater.qgz, terrain, vectors, three reference plates, label bounds and a manifest. A separate consumer may add a viewer.

A successful exit produces `result.json` with the matching protocol and operation, a string-to-string versions object and a sorted files array naming every regular file inside `artifacts/`. Preserve diagnostics on stderr. Treat missing files, links, malformed declarations, interruption and nonzero exit as failures. Discard the private workspace including `.renderer-home` after consuming the requested artifacts. Reusing an old work directory fails.

## Licensing

Copyright 2026 ChartChandler contributors. The adapter is licensed under [GNU GPL version 3 only](LICENSE), without warranty. The original native exporter, guide plates and Larchwater drawing modules were separated on 2026-12-30. The new launcher, file interface and standalone tests use the same license. QGIS, Qt, PyQt, system fonts and other installed dependencies retain their own terms.
