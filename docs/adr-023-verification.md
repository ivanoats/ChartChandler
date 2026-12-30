# ADR-023 implementation and verification

2026-12-30 · Factory 0.3.1 · Local synthetic proofs · Owner review open

## What ships together

| Component | License for original code | Boundary |
| --- | --- | --- |
| Factory, CLI, Studio, web exporter and shared specifications | [Apache-2.0](../LICENSE) | The Python package includes runtime schemas, synthetic inputs, templates and independent checks. Studio and MapLibre builds still use the JS workspace. |
| [QGIS renderer](../adapters/qgis/README.md) | [GPL-3.0-only](../adapters/qgis/LICENSE) | Separate source archive, wheel and command. Requires the local QGIS installation for sheets, both guide media and the Larchwater study. |

The factory asks the configured executable for capabilities before sending a `map-batch-1` job. Each job uses a fresh directory. The renderer reads local files, writes artifacts and declares their names and tool versions. The factory checks paths and declarations, hashes the artifacts and runs independent QA. No QGIS or Qt modules load into the factory. A substitute renderer, a missing executable and incompatible responses are covered by [boundary tests](../tests/renderers/print/test_batch.py).

The atlas works without the renderer. ReportLab measures the shared print and SVG labels and draws vector pages. pypdf handles page boxes, merging and outlines. PDFium paints each page at its full physical resolution before cropping, so details match the corresponding pixels in a full proof. The [independent reader](../services/factory/chart_chandler/evaluate/pdf.py) uses pdfminer.six and pdfplumber to inspect glyphs, opacity, paths and image placement. It checks the delivered artifact independently of the producer's layout plan.

## Upgrading

Rebuild the web exporter using the [workspace instructions](../README.md#set-up-the-workspace). Web candidates carry the Apache text with the viewer code. MapLibre exports also include Vite's dependency notices in `assets/licenses.txt`. The factory rejects an outdated build missing those notices.

Preserve earlier proofs and approvals as historical evidence. New jobs use the 0.3.1 worker family and the [atlas-2 profile](../spec/v0.3-atlas/profile.json) where applicable. The base MapSpec and ten v0.3 contracts are unchanged. Review the draft again and issue a fresh approval. The worker checks a separate approval binding and refuses older jobs before changing their ledger. PDF bytes can change across engines. Repeatability compares fresh runs on the same toolchain.

## What we checked

| Trial | Local result |
| --- | --- |
| Meridian Reach | Three sheets matched on repeated renders. GeoPandas and pyogrio matched the route and both endpoints to the web geometry within 1 mm in each GeoPackage. |
| Six print and web briefs | All 24 clean and interrupted jobs completed through automated inspection. Both portrait and landscape proofs retain their 300 dpi dimensions. |
| Blind print challenge | Detected and localized 36 of 36 seeded faults. All 12 controls passed. Tests include invisible text, covered symbols and a replaced scale denominator. |
| Blind web challenge | All 210 Chromium screenshot hashes matched the prior edition. Detected and localized 150 of 150 faults. All 60 controls passed. The evaluator pins both sets of files and rejects mixed editions. |
| Larchwater | Both guide editions passed clean and interrupted runs in both media. The paired PDF has eight bookmarked pages. The offline comparison passed 14 views, synchronized navigation and grayscale checks. |
| S13 pilot | The rehearsal completed 12 briefs in 31 attempts. Independent checks resolved all 12 tasks on the final frames. The offline deck showed 23 map sheets. No readers participated. |
| Recovery | Print and web matched their controls after [S14 interruptions](s14-recovery.md). The review forms retained the candidate bindings. |
| Packaging | Both source archives and wheels had the expected license text and metadata. The standalone renderer wheel advertised all three operations in its own environment. An isolated core install produced a Juniper Wash print atlas without PyMuPDF, QGIS, the adapter or PyQt. It stopped for human review. |

The integration run passed 317 checks and skipped the pilot sheet audit until its rehearsal was ready. The follow-up ran that audit and all eight pilot tests. Across the two runs, all 326 distinct factory tests passed. The three standalone adapter tests and two clean offline workspace builds also passed.

## Reproduce

Follow the [workspace setup](../README.md#set-up-the-workspace), including native prerequisites and Chromium. Select the checked-out renderer and use the factory Python. The distribution check needs cached build dependencies and wheels. The installed CLI stores jobs under the working directory by default. Set `CHART_CHANDLER_ROOT` to override it.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
export CHART_CHANDLER_RENDERER="$PWD/adapters/qgis/chart-render"
export CHART_CHANDLER_NATIVE=1
python scripts/check_distributions.py
python -m unittest discover -s adapters/qgis/tests -v
node scripts/s9-types.mjs
node scripts/atlas-types.mjs
python scripts/atlas_experiment.py
# Use the treatments directory printed by the experiment.
node tests/acceptance/atlas_blind.mjs "$TREATMENTS"
```

Generate fresh [benchmark](../README.md#repeat-the-local-benchmark), [pending worker](worker-v0.3.md), [brief](brief-trials.md) and [review](human-review.md) runs. In the private research workspace only, run `chart-chandler pilot-rehearse` for the S13 controls and set `CHART_S13_TRIAL_RUNS` to its new directory. Set the other trial environment variables before running `python -m unittest discover -s tests -v`. Recheck [both guides](guidebook.md#compare-editions) and the [recovery matrix](s14-recovery.md) separately.

## Limits

These checks cover the local synthetic fixtures and installed macOS fonts. They do not establish reader preference, field accuracy or owner acceptance. The fixtures retain their recorded testing permissions. The packages do not bundle QGIS or system fonts.

Before publication, review the actual distribution and coupling under [ADR-023](adr/023-apache-core-gpl-adapter.md), confirm contributor and input rights, check font embedding and third-party notices, and supply the corresponding adapter source and build instructions. Maintainers control official releases. Anyone may offer independent services without implying project endorsement. This verification grants no release approval.
