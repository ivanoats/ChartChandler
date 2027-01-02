# ADR-072 · Draw QGIS print maps on Linux

2027-01-02 · The owner approved the port. Review of the Linux maps is open

## Context

QGIS runs on Linux. The [adapter's launcher](../../adapters/qgis/qgis_renderer/__init__.py) did not. It looked for one Mac application and checked two Apple fonts and the Mac copy of the PROJ database. Those fonts cannot be copied into an image without a license. CI therefore never drew a native map.

## Decision

Keep the Mac runtime as it was and add a second one.

- Build [one image](../../docker/print.Dockerfile) from the official `qgis/qgis:4.4.1-trixie` container, pinned by digest. It is the same QGIS release as the Mac application. Add Shapely 2.2.0, which the official image lacks, from a hashed wheel. The image holds the factory and the adapter as separate programs under their own licenses. Build it locally or in CI and do not publish it.
- Letter Linux maps with six bundled [Liberation 2.1.5 files](../../assets/fonts/README.md). The launcher checks each file and the PROJ database by hash. It writes a font configuration listing one folder, so Qt cannot substitute another installed font.
- Refuse any QGIS version except 4.4.1, on both systems.
- Record what was used. A Linux renderer declares `typefaces: liberation-2.1.5` in its capabilities and its job result. The factory copies that set into the style and candidate records and refuses a job whose two stages disagree. Mac jobs declare nothing, which identifies the original Avenir Next and Georgia pair. Finished Mac jobs keep their records and checks.
- Typeset the field guide book with the same set as its plates.

## Consequences

Linux output is a new candidate and never inherits a Mac approval. The two systems use different versions of Qt, GDAL and PROJ, so compare repeated runs on one system only. [check_print.py](../../scripts/check_print.py) runs the native tests, interrupted and clean jobs, and the independent checks. CI runs it with networking off.

The image is amd64 only. It has no Chromium, so the web guide still needs a Mac with QGIS or a separate browser setup. A new image, font or QGIS release needs a new hash in the launcher and another look at the maps.
