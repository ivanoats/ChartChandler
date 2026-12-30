# S5 GeoJSON and PMTiles comparison

The Meridian Reach web adapter should keep GeoJSON for this three-feature input. A single GeoJSON request transferred **478 bytes** and provided the full route and both points. Fetching a single tile with the installed PMTiles CLI transferred **1,551 bytes** over three requests. A larger dataset with a small visible fraction could justify a separate benchmark.

## Reproduction

Run from the workspace root with the local `tippecanoe`, `tippecanoe-decode` and `pmtiles` binaries on PATH. The script uses only the Python standard library. Temporary files are discarded and the test server binds to an ephemeral port on 127.0.0.1. It serves only the two test payloads and shuts down automatically.

```sh
services/factory/.venv/bin/python tests/renderers/web/pmtiles.py
```

Measured 2026-12-27 Pacific time on arm64 macOS 27.3 with Python 3.12.14, Tippecanoe 2.79.0 and Homebrew pmtiles 1.31.2. The CLI reports a development build, so its executable SHA-256 is recorded here as `ddd6019d1dc6ee01a38414b89d062f9b4307008c1897f2086c4a353012c18f90`. The source is `fixtures/fictional.geojson`, SHA-256 `8f74170d54551499fadd8efe39ba7ca5398d82036e8151864bb5778d6f8a9535`.

## Observations

Tippecanoe generated nine addressed tiles across zooms 12–16. The entire archive occupied 1,396 bytes. The first PMTiles range request covered the entire small archive. That client fetched the directory and tile separately afterward. The returned tile matched the same tile read from disk byte for byte.

| Resource | Request range | Status | Response body bytes |
|---|---|---|---|
| Full GeoJSON | None | 200 | 478 |
| PMTiles header | 0–16383 | 206 | 1,396 |
| PMTiles root directory | 127–186 | 206 | 60 |
| PMTiles tile 16/27305/32767 | 1301–1395 | 206 | 95 |

These are response body sizes for local CLI requests, excluding HTTP headers, browser caching and client library code. Gzip of the source would be 205 bytes. No compression was applied to the HTTP responses. The sample represents one tile, not a full web map viewport.

MVT feature identifiers are numeric. The test therefore retains the original string identifiers under `properties.id` in a temporary conversion input. All three identifiers survived at every zoom. Decoded endpoint differences near the equator were about 0.91, 0.71, 0.40, 0.11 and 0.00 metres respectively, subject to the decoder's six-decimal rounding. Lower zoom quantization leaves little margin against this fixture's one-metre tolerance. This comparison does not certify geometry after tile clipping or replace independent acceptance.
