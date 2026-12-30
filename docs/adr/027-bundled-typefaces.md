# ADR-027 · Bundle the atlas typefaces

2026-12-30 · Accepted for the synthetic route atlas · [Font files and hashes](../../assets/fonts/README.md)

## Context

The atlas measured labels with Arial and Georgia from a macOS system folder. Those files cannot be redistributed, so every atlas test was skipped on Linux and in CI. An operating system update could also change a map without any change here. The web map asked the reader's browser for Arial, so its labels could differ from the widths used to place them.

## Decision

Ship three unmodified Liberation 2.1.5 files under the SIL Open Font License. Liberation Sans is designed to match Arial's character widths. Liberation Serif replaces Georgia for print titles and is narrower. The renderer checks each file's SHA-256 before use and never falls back to a system font.

Print embeds subsets of all three. The web atlas embeds the label typeface in the page, which adds about 550 KB to each file, and its content policy allows fonts from `data:` only. Headings and controls on the web page still use the reader's fonts, and the candidate record says so.

Each new run records `fonts: liberation-2.1.5` among its tool versions. The style profile names Liberation Sans Bold, and the candidate manifest lists the file hashes.

## Existing jobs and approvals

A finished job that names Arial Bold is still checked against the old rule: no font set in its run record, and the system files' hashes. Its print records can therefore be verified only on a Mac that still has the same files, as before. The two sets cannot be mixed within a job.

`RENDER_CONTRACT` stays at `factory-0.3.1`. Changing it would invalidate the approval behind every existing job, including pairs waiting for owner review. An approval granted earlier but not yet rendered will therefore use the new typefaces. A job interrupted between selection and rendering during the upgrade stops with an error and must be enqueued again.

## Consequences

No independent expectation changed. The evaluator's reference values pass as they stand. Atlas tests now run wherever Python does. Browser tests also need Chromium and run with `CHART_BROWSER_TESTS=1`. The QGIS sheets, guidebook and Larchwater still use macOS fonts and are outside this decision.
