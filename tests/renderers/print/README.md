# S4 native print verification

Run from the workspace root after syncing the factory environment. Install the [separate GPLv3 renderer](../../../adapters/qgis/README.md) on PATH or explicitly select the checked-out executable as shown. Use the same export before running native guide, benchmark and study commands.

```sh
export CHART_CHANDLER_RENDERER="$PWD/adapters/qgis/chart-render"
CHART_CHANDLER_NATIVE=1 PYTHONPATH=services/factory \
  services/factory/.venv/bin/python -m unittest discover -s tests/renderers/print -v
```

On Linux, use the [print container](../../../docs/portability.md#native-print-in-a-container). The dated results below are from the Mac runtime. Linux maps use other fonts, so their checksums differ.

On 2026-12-27 (Pacific time), macOS 27.3 arm64, the three original grid tests passed in 28.195 seconds. The two guard tests also run without QGIS. The native tests require QGIS-final-4_4_1.app in `~/Applications` or `/Applications`. The grid integration test compares two exports of the overview and both facing sheets, checks the PDF font streams and relative project references, then interrupts the second subprocess of another run. The cancellation test left the output directory empty.

The standalone QGIS process reported 4.4.1-Auckland with Python 3.12.11, Qt 6.11.3, GDAL 3.13.3 and PROJ 9.9.0. It uses a fresh local profile, offscreen Qt and disabled PROJ network access. The adapter pins the bundled PROJ database and macOS Avenir Next and Georgia font file checksums. Review replacements after OS or QGIS changes. No font files are bundled with the source. The PDF contains embedded fonts for this local test. No external redistribution decision was made.

The single layout family under test is the synthetic 6 × 9 inch fixture, 0.125 inch bleed, 300 DPI. The page measures 450 × 666 pt and trim runs from (9, 9) to (441, 657) pt. The PNG dimensions are 1875 × 2775. Native layout export retains vector paths and selectable text. The factory adds PDF trim and bleed boxes. The engineering CRS has no ellipsoid, so PROJ emits diagnostic messages about geographic conversion. No transformation to a real geographic CRS is appropriate. The overview frame measures 100 × 100 mm. The two 50 × 100 mm frames clip the same source at x = 500 m with opposite binding margins. Each editable QGZ references its adjacent GeoPackage.

Decoded PNG pixels and PDF pages rasterized at 150 DPI matched exactly across both exports. Embedded identifiers, timestamps and native serialization may vary, so record checksums for each run. One local candidate had the following PNG SHA-256 values.

| Sheet | SHA-256 |
|---|---|
| Overview | `d0b4360f18a4e4a552f01f56ef5915e3c22b763120691c7ff6a79b16621151ce` |
| Left | `267844e17e137ad3929deace69e54993cc95c5b4e48a0145ec5edc4058ba5dd5` |
| Right | `6cfa5c6d59a2e1899b0b6a30419bb94ae4e26001d0148ae8d4f92954dcb5fc7c` |

These producer tests exercise ADR-004 and ADR-007. Independent review under ADR-005 remains mandatory. The adapter does not authorize a run, grant rights, evaluate its own geographic accuracy or accept a map.

## Geographic sibling

The additional Meridian Reach test consumes the same fictional WGS84 GeoJSON as the interactive map. Longitude and latitude are explicitly interpreted in GeoJSON order. The native worker converts coordinates to EPSG:3395 (ellipsoidal World Mercator). This fixture lies within 0.01 degrees of the true-scale equator and crosses a UTM zone boundary. The projection choice is specific to these controls. The printed overview uses 1:12500 with a frame about 89.056 × 88.459 mm. Both facing sheets meet at longitude −30 degrees, with projected crossing coordinates approximately (−3339584.724, 442.297) m.

The geographic tests reject switched axes and accidental use of the local grid renderer. The native test repeats the geographic export and compares decoded pixels, checks the GeoPackage CRS and reads the expected title, scale and endpoint labels from the PDF. A candidate overview PNG SHA-256 was `308bafdfda3ef14d5f2d2ac77d63359b1a3a51e912e2bacee0ab72852012342e`.
