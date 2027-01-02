# Chart Chandler progress log

> Names that start with `runs/` refer to proofs on the maintainer's Mac. They are not in this repository. Commit ids refer to private history from before the public release.

2026-12-31 · [San Juan Islands](salish-sources.md) · local proof

The owner approved the pinned Census subset and terms. A6 froze 29 crossing edges, four terminal positions and 770 land and water samples from the original archives before rendering. A second import matched both files byte for byte. The first independent design critique found cramped shoreline labels, ambiguous island names and small phone text. The revision moves Orcas and Shaw inland, spells out island names, enlarges terminal text on small screens and zooms to selected landings.

Two jobs per medium produced identical renders. Independent tests rejected changed source coordinates, label swaps, hidden credit, altered pixels and displaced crossings. Killing the process immediately before and after the render rename in both media preserved the clean output and evaluation on recovery. The individual reports leave RUN-01 and VIS-01 open.

The owner requested a revision after reviewing both media. The Census spur alone gives the wrong impression for the direct trip from Orcas to Friday Harbor. The revised edition shows a westward schematic arrow and preserves the southeast branch. The first receipt stays with the original files. It has no authority over the revision. The owner then reviewed and approved both revised local proofs. The decision is bound to the exact review digest and kept outside Git. The geographic check now rejects a reversed, invisible, detached or overland arrow and a missing schematic legend.

2026-12-30 Pacific time · macOS 27.3 arm64 · synthetic work only

**Visual diversity measured within each brief.** The [operator supplement](s13-pilot.md#compare-design-diversity) compared 48 final maps across 12 tasks in a fresh synthetic rehearsal. The four practice maps were excluded. Each task had four distinct ordered sheet sets and four effective designs under [ADR-035](adr/035-visual-convergence.md). None of the 72 pairs fell inside every limit. Each pair differed in palette, frame or symbol shape enough to separate it even without comparing labels. Sixteen pairs had label distances within the provisional limit. These counts cannot establish that readers perceive the editions as different.

**Stop names checked on the delivered map.** The [ADR-032 checks](adr/032-independent-stages.md) caught two swapped pairs on Reed Fen sheets even after the rasters and hashes were regenerated. Both lettering engines passed on 466 names across 77 S13 sheets. Six freshly rendered briefs passed on 11 print sheets and 22 browser views. The geometry sweep covered 504 combinations of source, layout, type size and face. It did not render every combination. Regenerate earlier ambiguous sheets before review.

**[ADR-023 implemented](adr-023-verification.md).** The 0.3.1 worker supersedes the PDF and native toolchain recorded for the earlier proofs below. Regenerate both media before reviewing a new candidate.

**Six atlas briefs verified.** The field proofs (`runs/reading-room-qt9gby8_`) compare four print scales and two layouts with their corresponding offline web maps. The [trial report](brief-trials.md) explains each choice.

**Active worker verified through QA.** The v0.3 diagnostic proof (`runs/candidate-6a3ed72a51`) includes the original records from all four jobs. See the [worker trial](worker-v0.3.md) for reproduction and review boundaries.

**Native print restored.** The new Meridian Reach proof (`runs/candidate-7ff472060e`) uses QGIS 4.4.1 and a fresh MapLibre run. Owner review remains open. The new comparison (`runs/treatments-c18haikb`) shows which styles the factory recommends for six reading tasks. The [Larchwater editions](guidebook.md#compare-editions) and Meridian Reach proofs remain separate. All use synthetic inputs.

## Meridian Reach evidence · 2026-12-27 Pacific

Extracted all 40 archive entries with exclusive creation. The existing local Git directory, Finder metadata and docs directory were preserved. No files collided. The ZIP SHA-256 was `cf9d4656b55695b2e5353f93002f332096458079e476dec89a0e2670c20d25a2`. The original MapSpec, three supplied example JSON files, planar geometry and two starter test modules remain unchanged. All 14 starter tests passed before implementation.

The integrated suite ran 79 tests in 65.124 seconds, with no failures or skips. The [README](../README.md) contains the commands and local directory bindings. Logs are local under `runs/`. The staging record in [verification](verification.md) predates this work.

| Spike | Observed outcome | Disposition |
|---|---|---|
| S1 | Two clean offline pnpm and uv installs, TypeScript checks and both Next and Vite builds. Started the loopback API and production studio, checked SSE cursor replay and preview at 1360 and 390 CSS pixels. | Keep Next for the studio. Vite proved the standalone export. No equivalent Vite studio or comparative footprint measurement yet. |
| S2 | Python Draft 2020-12 and Ajv agreed on 34 schema cases. Generated types compile. Tests reject changed approvals, nonfinite values, duplicate IDs, bad references and unauthorized inputs. | Python owns semantics and canonical hashes. A valid schema alone confers no authority. |
| S3 | The baseline recovered after process exit across the filesystem and database boundary. LangGraph replay and overlapping invocations duplicated writes without application safeguards. | Keep SQLite. See [experiments](orchestration-results.md). |
| S4 | Offscreen QGIS exported overview and two adjacent sheets for both input families. Reopened projects, inspected relative sources, fonts, 450 × 666 pt bleed, 432 × 648 pt trim, 1875 × 2775 pixels at 300 dpi and actual layout. | [Mac native verification](../tests/renderers/print/README.md). No Linux native claim. |
| S5 | Offline MapLibre loaded the route and terminals. Keyboard zoom, layer visibility, stop selection, attribution and browser errors were checked. GeoJSON transferred 478 bytes. A PMTiles tile took 1,551 bytes across three range requests. | [Keep GeoJSON for this scale](../tests/renderers/web/pmtiles.md). The Vite JavaScript chunk is about 1.03 MB before compression. |
| S6 | Independent probes rejected altered geometry, seam, scale, unsafe text, wrong boxes, missing credit, missing rights, bad hashes, deleted recovery event and false completion. | Visual check remains open. No benchmark was marked accepted. |
| S7 | Blocked browser writes, invalid host and forwarding headers, oversized or nonfinite JSON, unpinned inputs, path escapes, symlinks, paid budgets and stale approvals. Cancellation stopped native work without a partial deliverable. | Local trusted operator only. No arbitrary model tools, external acquisition or multi-user security claims. |
| S8 | Scripted interview and design tests cover five medium choices, ambiguity, revisions, three proposed treatments, hierarchy, optional omissions and required endpoints. | Structured planning works. The operator still supplies a MapSpec. A single muted style is rendered. |

## Meridian Reach

The invented route and both endpoint identities come from one WGS84 source, SHA-256 `8f74170d54551499fadd8efe39ba7ca5398d82036e8151864bb5778d6f8a9535`. Print uses EPSG:3395 at 1:12,500 for this near-equatorial example only. The original local metre grid remains a separate 1:10,000 layout test.

The independent comparison read both geographic ledgers, all four committed stage sets and the actual products. It verified two interrupted renders, identical decoded print pixels and identical web assets across reruns. Five coordinate comparisons per pair had zero measured displacement. The printed pages crossed the seam at 442.13 and 442.17 m against 442.30 m on the projected web route, inside the 1 m tolerance. A separate GeoPandas read of the three GeoPackages matched the web coordinates within 1 mm.

The benchmark folders are `runs/benchmark-b47hm9ls` for geographic print and `runs/benchmark-8s__fhsa` for web. The original grid runs are in `runs/benchmark-x8eot6dw`. The inspection copy is `runs/candidate-7a0ba4ed01`. Its manifest covers the two media, form and evidence. Browser verification confirmed that the three images loaded, grayscale toggled and downloading an untouched form preserved all bindings and left the decision empty.

## Toolchain

| Area | Verified versions |
|---|---|
| Workspace | Node 24.21.0 from nvm, pnpm 11.25.0, TypeScript 5.9.3, Next 16.5.3, React 19.3.1 |
| Web | Vite 8.4.6, MapLibre GL JS 5.24.2, Playwright 1.66.1, cached Chromium 160.0.8195.19 |
| Factory | uv 0.14.0, CPython 3.12.14, SQLite 3.53.1, FastAPI 0.169.1, Pydantic 2.14.4, uvicorn 0.58.0, jsonschema 4.26.0 |
| Geometry and QA | Shapely 2.2.0, pyproj 3.8.0, Pillow 13.0.0, PyMuPDF 2.3, pypdf 7.4.2 |
| Native QGIS | QGIS 4.4.1-Auckland, Python 3.12.11, Qt 6.11.3, GDAL 3.13.3, PROJ 9.9.0 |
| Homebrew | GDAL and OGR 3.13.4, PROJ 9.9.1, GEOS 3.15.1, Tippecanoe 2.79.0 |
| Optional reader | GeoPandas 1.2.1, pyogrio 0.13.0, GDAL 3.12.4 |

The shell defaults were Node 26.15.1 and Python 3.15.3. Use the pinned versions. The local Playwright browser needed `CHART_CHROMIUM="$HOME/Library/Caches/ms-playwright/chromium_headless_shell-1259/chrome-headless-shell-mac-arm64/chrome-headless-shell"` and permission to start outside the agent sandbox. An upstream SWIG deprecation warning appeared at Python shutdown. Dependency locks cover packages. The Mac apps, browser, fonts and CRS data have separate version or file checks.

## Remaining work at the Meridian Reach milestone

- Review the visual evidence before deciding whether this benchmark meets the provisional rubric. The sparse route exercises geometry and mechanics. It cannot calibrate dense labeling, complex terrain or general cartographic quality.
- Add more fully rendered design alternatives and a bounded repair policy for independently detected map defects. The current runner retries explicit transient faults and blocks failed QA. It has no unrestricted repair or model path.
- After synthetic acceptance, select an unrelated, openly licensed benchmark with explicit permission and a pinned snapshot. Keep the real-data path disabled until then.
- No commercial license, model provider, nonzero budget, remote, deployment or publication decision was made. All changes remain local. Historical archive notes do not define the current data scope.

## Larchwater design study

2026-12-27 Pacific time. Added [three comparison plates](larchwater.md) as a local design experiment outside the approved fixture list. The current folder is `runs/larchwater-rrhd9glv`. QGIS reopened all 15 layers. The study checks found 61, 39 and 41 non-overlapping text bounds in the survey, atlas and night styles. The sampled stream heights had no downstream increase. Offline Chromium passed the comparison, keyboard, grayscale and shared viewport tests from 320 to 1360 CSS pixels. These observations supplement the earlier benchmark. Production approval remains unchanged.

## Larchwater field guide · 2026-12-27 Pacific

The [guide workflow](guidebook.md) produced an eight-page book, GIS project and standalone interactive companion in `runs/guide-0x65kgkl/proof`. The separate local inspection archive is `runs/guide-0x65kgkl/Larchwater-guide.zip`. All 36 entries passed archive integrity and manifest verification. The cover, facing sheets, grayscale spread and joined map previews are outside the immutable job directories. The joined image preserves every pixel from both detail maps.

- The two print jobs and two web jobs ran through Factory with a shared pinned archive and separate synthetic decisions. In each medium one run recovered after a forced exit between renaming the render and committing it to SQLite. The paired evaluator confirmed identical rendered pages, web assets and profile data. It measures rendered strokes within two pixels of the sheet crossing. This tolerance accounts for the width and raster sampling of the trail. The source geometry remains unchanged.
- Independent inspection checked 673 height samples, 630 print plate controls, 210 PDF route controls, four waypoint positions in Chromium, physical scale bars, trim, bleed, margins, 300 dpi page parity and the editable project links. The web scale measured within 1 m at the tested zoom levels. The offline file viewer passed desktop and mobile checks from 320 to 1360 CSS pixels. The four labeled plates contain 129 non-overlapping text bounds.
- The first layout exposed a scale-bar conversion error. A negative test now rejects that error. The initial short-lease crash test lost the lease while compressing the PDF. The compositor now runs in a monitored child. A regression also caught the specialized template appearing among generic interview choices. Keeping it scoped to compatible guide drafts restored those three choices.
- The native regression suite passed 89 tests with no skips in 117.015 seconds on this Mac. The final suite log is `runs/guide-regression-final.log`. The existing SWIG shutdown warning and local-grid PROJ messages persist.
- The automated evidence is complete for this fixture. Owner cartographic review remains outstanding. Neither these artifacts nor Meridian Reach are recorded as accepted. No external input, deployment or paid service was used.

## Larchwater edition review · 2026-12-27 Pacific

An independent Codex reviewer scored [edition one](reviews/larchwater-01.md) 13/18. The first revision scored [16/18](reviews/larchwater-02-draft.md). The reviewer spotted a 600 m contour figure under the new sheet-change tab and a detached phone label at West Narrows. The factory now reserves the tab footprint before placement and prefers closer labels on the phone. Both paper and web notes identify the sheet change as a book instruction. The [final second edition](reviews/larchwater-02.md) scored 17/18. One point remains open for the interactive profile. The vertical scale changes relative to horizontal distance with window size. The printed caption explains vertical exaggeration more clearly.

- [ADR-010](adr/010-guide-editions.md) records the edition and comparison workflow. The final run is `runs/guide-62ihstu4`. Two interrupted jobs recovered. Their eight rendered pages and web assets matched the clean jobs. The independent cross-edition check found the same GeoPackage, DEM, world file, frames, scale, route data, stop positions and 673 profile samples as `runs/guide-0x65kgkl`. Book pages 1–7 changed. The back cover was unchanged.
- The comparison (`runs/editions-r_ph661o`) passed all 14 views, linked pan and zoom, keyboard slider, grayscale and browser widths from 320 through 1360 px. The review links to matched views. All four stop names measured 13 CSS px at 320 and 390 px viewport widths and 15 px at 1360 px. The revised companion also passed the offline guide interaction tests.
- The eight pairs in the comparison PDF matched the 16 source trims when rasterized at 72 dpi. All 40 payload hashes matched between the comparison ZIP, manifest and local folder. The print compositor guard rejected the earlier overlap when checked against the revised tab location. Recomposition with this guard produced eight identical 300 dpi page images. The PDF bytes differed. The print comparison measures rendered pages.
- The native suite passed 95 tests with no skips in 55.739 seconds. See `runs/revised-regression.log`. A SWIG deprecation warning persists. VIS-01 remains unverified until owner review. This local screen comparison did not test physical printing, binding or live assistive technology.

## Reading the interactive elevation profile · 2026-12-27 Pacific

The second edition now calculates its vertical scale from the same transforms that draw the trace. The first [profile review](reviews/larchwater-02-profile.md) raised accessibility and audience fit to 2/2. The reviewer also flagged a tablet case where a 0.99× ratio was technically accurate but distracting. In the final run, `runs/guide-ulw9lmuh`, a ratio that rounds to 1.0 at one decimal place reads as nearly equal scales. The locator shifts its scale bar to the upper left when the lower left would hide a stop in the route view.

The caption shares the print guide’s measured rise over the final 1.4 km. Browser tests measured the slope of the rendered trace independently of the plotting code. They checked the distance slider’s accessible description in the Chromium accessibility tree, keyboard interaction, all four stop names and screen widths from 320 through 1920 CSS pixels. A 390 × 844 screen showed 2.3× exaggeration and a 1920 × 640 screen showed 0.5× compression. A keyboard test and an accessibility tree inspection cannot establish live screen reader behavior.

The native suite passed 95 tests in 135.270 seconds with no skips. See `runs/profile-regression.log`. Both clean and interrupted builds passed their paired checks. The existing local-grid PROJ messages, font alias and SWIG warnings persist. This implements the existing ADR-010 treatment. The owner review gate remains open.

The [final independent review](reviews/larchwater-02-profile-final.md) confirmed 18/18 provisionally. The refreshed comparison (`runs/editions-fjnywpno`) includes both mobile profiles. All 14 viewer choices passed. The guide archive matched all 41 payload hashes and the comparison archive matched all 42. The eight printed page images and map rasters are unchanged from the previous second edition.

## Autonomous label repair · 2026-12-28 Pacific

[ADR-011](adr/011-bounded-repair.md) and [ADR-012](adr/012-route-atlas.md) cover the worker and sheet planner. The offline comparison (`runs/atlas-review-oe0ojarg`) was generated from `runs/atlas-jw96zpav`. See the [workflow](atlas.md) for regeneration and limits. Independent agents contributed planning, evaluation and visual critique. The producer retained the separate acceptance checks.

- Two fictional routes, three palettes, two media and two execution paths produced 24 jobs. All 12 interrupted jobs recovered after the first corrected render was renamed. The six paired reports verified equal final print pixels, web bytes and verdicts against the corresponding clean jobs. Copper Vale used two corrections per job and Juniper Wash used one. The second Copper Vale sheet stayed pixel-identical across attempts in every palette.
- The [screen critique](reviews/atlas-01.md) prompted a Water key, clearer road crossings, expanded crops and explicit all-sheet counts. The [recheck](reviews/atlas-02.md) confirmed those fixes. The new initial Fox Spring placement conflicted with Split Rock. The alternate search resolved that conflict while leaving part of a stream behind the name. Screen review and machine checks leave VIS-01 open. Each job is blocked pending review and each supplemental RUN-01 check passed.
- The native regression suite passed all 126 tests with no skips in 69.554 seconds. See `runs/atlas-refined-regression.log`. Shapely transform and SWIG deprecation warnings remain. The workspace typecheck and build passed with a Vite chunk size warning. Production Studio and the local API passed revision selection, print and web preview, narrow layout and event replay checks. The temporary servers stopped.
- Offline Chromium checked 42 comparison combinations, links and image dimensions, with additional narrow layouts at 390 and 320 CSS pixels. All 145 payload hashes matched the manifest and ZIP. The archive SHA-256 is `ddaca9e2e66d55b8a0273cff03424ce9d634c6d71f0b4a6d3c4bcc0960c21880`. Generated evidence stays outside Git. The local feature branch is `feature/cartographic-repair`.

## Handoff and contract freeze · 2026-12-29 Pacific

Compared the v0.3 folder and ZIP with `25ebf90` before changing the working tree. See the [assessment](handoff-v0.3.md). Commit `8acf817` records the ADR crosswalk. A separate read-only audit found a Python/Ajv discrepancy for terminal newlines. Commit `f3dfab6` fixes the Python interpretation of anchored patterns. Commit `dbf2ee3` isolates the versioned contracts and integrates A6's independent review checks.

| Gate | Current evidence |
|---|---|
| S1 | macOS arm64, Node 24.21.0, pnpm 11.25.0, TypeScript 5.9.3, Next 16.5.3, Python 3.12.14, uv 0.14.0. The first cold build could not find React in its offline store. Selecting the existing project store explicitly allowed two clean locked installs with 85 packages reused and zero downloads each. Typecheck, Next and Vite builds passed. CLI help and production Studio smoke passed, including SSE replay, revisions and both preview media. Temporary servers shut down. |
| S2 | 20 foundation, draft API and historical contract tests passed. Python and Ajv agreed on 41 MapSpec cases including terminal newlines in IDs, colors and hashes. Regenerating the declaration produced identical bytes. |
| S9 | Ten schemas, 224 structural parity cases and 16 dedicated tests including eight independent A6 cases passed. TypeScript compiled both generations. The [version inventory](../spec/v0.3/versions.json) SHA-256 is `8b29be5d69637cd6c64ff01c4d8e9833851f2cbd116fd2cb95cac242be9294bb`. The freeze covers one synthetic attempt per record. The new contracts have no execution or approval endpoint. |
| S4 | Initial native run had 124 passes and two QGIS subprocess exits with code −9. On retry the pinned app was missing under both Applications directories. Cause unknown. No installation, version substitution or change to the native checks. Fresh projected export and repeat/cancel checks remain open. |
| S5 and cross-media | The existing MapLibre adapter produced fresh clean and interrupted runs in `runs/benchmark-dh0fpmi1`. Rechecked the retained QGIS pair in `runs/benchmark-b47hm9ls`. RUN-01, GEO-02 and GEO-03 passed. Maximum coordinate error was 0 m. Seam comparisons were within 1 m. VIS-01 stays unverified. |
| Regression | 140 passed and the two native tests were explicitly skipped in the final 142-test run. Vite size, Shapely transform and SWIG warnings remain. |

The paired report (`runs/v03-pair.json`) SHA-256 is `3e9a8d1a06987f68b07f2b7f8b4ca40e6917e90ef6f4d084407362d59244b99b`. The local evidence inventory (`runs/v03-evidence-5c13f18069ec.json`) SHA-256 is `5c13f18069ec97f0ffd581a098f560da15cf412e13fc53d40b7f2a92133af78d`. It links each of the four render manifests and independent reports. All 34 native and web payload digests were checked. Individual records and the original Larchwater editions remain unchanged. The run logs are under `runs/v03-*` outside Git.

For this machine, use the pinned Node and Python environments, the local Chromium path described above and the existing project cache.

```sh
export UV_OFFLINE=1 NEXT_TELEMETRY_DISABLED=1
export npm_config_store_dir="$PWD/.pnpm-store" pnpm_config_store_dir="$PWD/.pnpm-store"
sh scripts/clean-build.sh
pnpm typecheck && pnpm build
node scripts/studio-smoke.mjs runs/atlas-jw96zpav
export CHART_PRINT_RUNS=runs/benchmark-b47hm9ls CHART_WEB_RUNS=runs/benchmark-dh0fpmi1
python -m unittest discover -s tests -v
python -m chart_chandler.evaluate.benchmark "$CHART_PRINT_RUNS" "$CHART_WEB_RUNS"
```

Follow the [S9 verification steps](contracts-v0.3.md#verify-without-changing-the-contracts). Once the pinned app is available, run the [native checks](../tests/renderers/print/README.md) and regenerate the print benchmark. Before claiming a v0.3 end-to-end result, integrate the registry, render adapters and durable candidate-bound review, then repeat independent checks. No model evaluation, human study, corpus acquisition or owner acceptance took place.

## Restored native print · 2026-12-29 Pacific

Restored QGIS 4.4.1 in the existing Homebrew cask target under `~/Applications` from the cached installer. No files were downloaded. The SHA-256 matched the cached Homebrew metadata, `f975372b6330fa7449f7aa7661865ff55c8e59209a319e7ad64baa62d5a4d94b`. The macOS signature check identified the Open Source Geospatial Foundation and Gatekeeper accepted the notarized developer ID. The pinned PROJ database and system fonts matched. QGIS reported 4.4.1-Auckland, Python 3.12.11, GDAL 3.13.3, Qt 6.11.3 and PROJ 9.9.0.

All six [native tests](../tests/renderers/print/README.md) passed in 66.127 seconds. The benchmark commands in the [workspace guide](../README.md) produced fresh isolated print and web pairs in `runs/benchmark-p5fhpugs` and `runs/benchmark-r4r5rnr1`. Each included a crash after the render rename and an uninterrupted job. Native exports reopened each QGZ with its two layers. The comparison (`runs/restore-pair.json`) passed RUN-01, GEO-02 and GEO-03. Its SHA-256 `3e9a8d1a06987f68b07f2b7f8b4ca40e6917e90ef6f4d084407362d59244b99b` matches the earlier geometric summary. The ledgers and four job IDs are new.

The unsigned review and overview PDF are local proofs. GeoPandas and pyogrio read the overview and both sheets and matched the web route and endpoints within 1 mm. Chromium checked all three pages, grayscale and unsigned review export. VIS-01 remains open. The earlier missing-app report describes the state before restoration.

## v0.3 synthetic experiments · 2026-12-29 Pacific

A0 integrated scoped work by A3, A6 and A7 against the frozen S9 contracts. The [experiment report](experiments.md) includes the tasks, outcomes, caveats and reproduction commands. [ADR-017](adr/017-synthetic-comparisons.md) limits how these results may be used.

- **Pending evidence.** Four newly verified print and web jobs each yielded eight linked records through QA. The manifest (`runs/pending-wy8quyuy`) covers 37 files. Its SHA-256 is `8afe962f8bbdf05a6247b0e8b2c4e3dda4cbcfa0b2a3ca47e922d47fe300c0ec`. A6 preserved every individual verdict. Paired evidence stays separate.
- **S10–S11.** The trail at North Bluff is visible again. Seed 731 produced identical plans, 15 matching PDFs including intermediate repairs, matching print pixels and matching web hashes across two 24-job runs. The first and second (`runs/treatments-6mnmw_xb`) comparisons used `runs/explore-6zgj0fwk` and `runs/explore-bkitjhqk`. Chromium verified 90 offline views at 320, 390 and 1380 CSS pixels. All 154 ZIP entries matched their local files. Archive SHA-256 is `13c168b8fcab3c1d4919717386cc37bcc9ca5ae31272f4f09a0d9944d561f85b`.
- **S12.** Each trial localized 36 of 36 injected print defects and cleared all 12 controls. Only the hashes of six artificially redacted scale samples varied. No diagnosis, repair or reader-success claim follows.
- **S14.** Twelve journal tests passed, including eight forced process exits during replay of externally pinned test records. The live worker still uses its existing authority and checkpoints.
- **Regression.** The native-enabled suite (`runs/v03-complete.log`) passed 168 tests in 67.354 seconds with no skips. Python and Ajv agreed on 224 cases across ten schemas. The declarations check and both TypeScript projects passed. Shapely and SWIG emitted deprecation warnings.

Next, verify the v0.3 record path during worker execution, including cancellation and restart, then repeat S3–S8. Independent human review and owner acceptance remain open. S13 recruitment, external data, model calls and paid work have not begun.

## Active v0.3 benchmark and browser trials · 2026-12-29 Pacific

A0 integrated A7 recovery, A6 independent checks and a separate real-worker fault harness on the local feature branch. [ADR-018](adr/018-pending-worker.md) limits execution to an opt-in synthetic benchmark. The [worker verification](worker-v0.3.md) documents all seven checkpoints. The earlier retrospective projections and legacy owner review remain available.

- The native-enabled regression run (`runs/retry-full.log`) passed 187 tests in 82.996 seconds without skips. All 224 parity cases across ten schemas passed. Both TypeScript projects and the frozen declaration check passed. SWIG and Shapely deprecation warnings remain.
- Four fresh Meridian Reach jobs, including two recovered renders, passed paired geographic and repeatability checks. The proof manifest covers 58 files and has SHA-256 `a2337a773da8f45835ff1effadd973d2bfcc3ccd8f51c8e7c15fdd22d45fd7d5`. The export (`runs/pending-d7dr76uj`) and proof have identical records. Chromium checked all 24 evidence links, diagnostic note downloads and layout at three widths. The legacy unsigned form also passed.
- The seven worker faults (`runs/worker-faults-j54dsr5m`) included a real interrupted web write. The worker charged one render retry and kept the fragment out of the final inventory. Approval withdrawal, altered selection, rewritten QA, budget exhaustion, cancellation and attempted legacy promotion were tested separately.
- The [blind browser trial](experiments.md#blind-web-trial) over the two synthetic atlases produced identical reports in A6's copy and the integrated checkout. Chromium 160.0.8195.19 detected and localized 150 of 150 faults and passed 60 controls. Report SHA-256 is `36f6e992913538d7b2c4311a20c86ecb8e07d2aacee5a6accc2cd5fc62ec08a6`.

Next, broaden the fixed selection to support additional approved briefs and layout families. Keep real review decisions out of the worker until the reviewer identity and recovery protocol have been agreed. No S13 recruitment, real data, model use or publishing occurred.

## Additional briefs and page families · 2026-12-30 Pacific

A3 and A2 registered and fitted six synthetic drafts per medium. A4 and A5 added the landscape frame and revised the label search. A6 measured the artifacts and independently verified the 24-job matrix. A0 integrated the [atlas profile](adr/019-atlas-profile.md), CLI, checkpoints and viewer. Local work started from `1abe9dd` on `feature/cartographic-repair`.

- All 12 interrupted jobs and 12 clean jobs in `runs/briefs-r_kdh4u_` reached the review stop. Product bytes across each repeat and frame plans across print and web matched. The independent checks covered 11 printed pages and 22 web frames. Recovery evidence stays separate from individual observations.
- The full regression suite (`runs/brief-final.log`) passed 207 tests without skips in 75.068 seconds. Python and Ajv agreed on 384 atlas cases and 224 existing cases. Both declaration checks, strict declaration compilation and workspace type checks passed. Shapely and SWIG deprecation warnings remain.
- The viewer passed 33 offline views, including selected-sheet links, keyboard operation and mobile stop zoom. The portable archive (`runs/reading-room-qt9gby8_.zip`) has 314 verified entries. SHA-256 is `d4b4e6eaf896273e4e8c5f61b740d5b067017b9b64ad85a572b7ec1f1d82a5aa`.
- The printed landscape trim is a trial choice. Small-screen labels at fit and short stream segments under some labels merit reader review. The next engineering step is to interpret new intake constraints before selecting a plan. Human approval, new data, external models and publication remain separate.

## Open intake · 2026-12-30 Pacific

Starting from `4477068`, A3 enumerated coverage, A5 built the Studio form and offline review, and A6 independently specified the controls in separate local copies. A0 integrated requirements, ranking, CLI, API, diagrams and tests in `7226c86`, `b826ca6` and `6c222a3`. See [ADR-020](adr/020-open-intake.md) and the [intake guide](intake.md).

- The final native suite (`runs/intake-final.log`) passed 231 tests without skips in 78.024 seconds, including QGIS and the existing worker regressions. TypeScript, the production build and both declaration checks passed. Existing SWIG deprecation and Vite bundle-size warnings remain.
- A6 reconstructed safe frame interiors, sampled 513 points on each of three independent area boundaries, compared route vertices to 1 mm in projected coordinates and checked stop membership. The 900-case matrix verified every feasible offer and every block across budgets, ranking preferences, layouts, frame widths and scale ceilings. Attempting to register an altered proposal as a draft failed.
- Chromium exercised the form (`runs/intake-screen-hoVguB`), mobile custom area, incomplete answers, conflicting constraints, revisions, same-origin controls and downloads using a temporary local registry. All three offline reviews were checked at 320 and 1260 pixels. The workshop JSON (`runs/planning-proofs`) has SHA-256 `2c40516855dac9a1b243489aa66fdc8038f972112b93b7fd5a63685ff844ccf4`.
- The proposal uses explicit needs and preserves the prose for review. Coverage proves geographic fit within the planner's frame model. Actual label placement, data rights for new areas and support for new designs remain open. Next, check whether a reviewed proposal can produce a supported draft per medium while preserving requester constraints and the independent approval boundary.

## Approved proposal trials · 2026-12-30 Pacific

From `5e5799b`, A3 implemented deterministic conversion, A4/A5 implemented type sizing, hatching and Studio downloads, and A6 independently calculated expected layouts and inspected delivered marks. A0 integrated the approval boundary, records, worker and recovery checks in `442f805`, `7ac44fc` and `78119d1`. See [ADR-021](adr/021-planned-repairs.md).

- The native regression run (`runs/bridge-full.log`) passed 252 tests without skips, including QGIS 4.4.1, offline Chromium and schema parity. After separating open plans from registered catalog initialization, 15 focused tests (`runs/bridge-final.log`) passed. Workspace type checks, builds and both declaration checks passed. Existing Shapely and SWIG deprecations and the web bundle-size warning remain.
- Studio preserved the original proposal bytes. Both downloaded drafts (`runs/intake-screen-cb9JYU`) resolved in Python. The API refused altered proposals, unmatched geography and cross-origin submissions. A6 rejected smaller stop names, missing or displaced hatching, wrong palettes and changed constraints even when artifact hashes were refreshed.
- Three synthetic pairs and one recovered print run produced 19 attempts. Each sibling pair kept identical atlas plans. Every final candidate passed its measured checks. Owner review and run-level evidence remain open in individual reports. The side-by-side review (`runs/proposal-trials-dbt_rhd9`) passed 52 local link checks and decoded ten PNGs at 320 and 1250 CSS pixels. The trial record has SHA-256 `282a165cb1717912eefe79756b3c08880af392d45364a9a232ef8bebafd719fd`.
- Next, bind a real review decision to the selected candidate and verify restart behavior with the agreed reviewer protocol. The synthetic test identity cannot supply that decision.

## Planned candidate review · 2026-12-30 Pacific

From `097b149`, A7 verified the full job history and A6 independently evaluated the decision and repeat evidence in `7c0d2a6`. A5 delivered the offline worksheet in `d46ca64`. A0 integrated the CLI, durable receipts and linked drafts in `7f7e2bf`. See [ADR-022](adr/022-candidate-review.md) and the [operator guide](human-review.md).

- Open the print review (`runs/human-proof-okdp6c6v`) and web review on the original machine. The four job IDs cover the workshop example with synthetic draft approvals. Print candidate `841e3248b7ba` and web candidate `3608e1166a6d` each have a byte-identical product set from a separate job interrupted after render rename. Both exports matched the live registry on readback. Both await human review. The registry contains zero owner decisions.
- Chromium opened the real two-sheet exports at 320 and 1320 CSS pixels, exercised local previews and verified exact downloads, interrupted notes and mismatched import refusal. A0 inspected the print and web screenshots. No external request was needed.
- The full native run (`runs/human-full.log`) passed 272 tests without skips, including the QGIS regressions and 224 schema parity cases. The final focused run (`runs/human-updated.log`) passed 21 tests including an additional CLI case. Both workspace type checks and both declaration checks passed. Existing Shapely and SWIG deprecation warnings remain.
- A6 reproduced two problems during integration. An export could damage another job's checkpoint and a retry without a durable recovery event could count as a clean control. Export now excludes job trees including aliased paths. A retry alone cannot qualify for either side of the repeat comparison.
- In temporary copies, process exits immediately before and after the receipt and revision commits produced one receipt and one successor across retries. A revised three-sheet web job used fresh synthetic authorization, showed the request and response and rejected the previous form. Approval simulation left the worker blocked and the independent report unchanged. No real judgment, reader study, packaging or publication took place.

Next, observe an owner review of the actual delivered sheets. Keep any requested change tied to its receipt and evaluate the new candidate independently. Before expanding acceptance, complete the remaining S14 fault matrix for planned jobs. A recovery trace cannot distinguish an interruption between completed stages from idle time.

## Planned interruption and recovery · 2026-12-30 Pacific

A7 built separate process and concurrency tests from `138a175`. A6 wrote independent acceptance checks and audited the integrated changes. A0 integrated the worker changes in `ea90ce8`, the native trial and acceptance checks in `9df6436` and the final receipt checks in `15ff6e0`. See [ADR-024](adr/024-planned-recovery.md) and the [S14 report and reproduction steps](s14-recovery.md).

- Forty runner checks (`runs/s14-runner.log`) passed, including 57 forced process exits. A7 reproduced a stale checkpoint during rename. The worker now rechecks authority, lease ownership and the deadline before publishing that checkpoint. Planned jobs record a between-stage takeover and exclude it from clean controls.
- Each Copper Vale medium survived six exits across two placement repairs. The native results (`runs/planned-faults-2nqkhod1`) have SHA-256 `39fdbf342945fd4eb550e13e9d5fa8dd4177e9b8b6541d63e560b879b416d906`. Independent readback of both new registries verified all 104 checkpoint manifests and file sets across eight jobs, both SQLite integrity checks and zero owner decisions. The existing Juniper Wash review registry was excluded.
- A6 identified stale draft metadata. A0 also reproduced a withdrawn approval during receipt creation. Rechecking both candidates with the draft registry reserved blocked the stale write. Decision checks (`runs/s14-decisions.log`) and the late repeat mutation (`runs/s14-repeat.log`) passed. Review simulations ran in disposable copies.
- The native regression suite (`runs/s14-full.log`) passed 292 tests without skips, including QGIS and 224 schema parity cases. After the receipt changes, the final focused S14 suite (`runs/s14-final.log`) passed 38 tests without skips, including three additional review cases. Both workspace type checks and both declaration checks passed. Existing Shapely and SWIG warnings remain.

The automated S14 matrix is complete for the planned synthetic workflow. A live reviewer interruption and accountable benchmark decision remain separate checklist items. Review the actual maps at delivery size. Any requested change requires a new draft and review under [ADR-022](adr/022-candidate-review.md).

## S13 pilot harness · 2026-12-30 Pacific

Open the operator report (`runs/s13-pilot-jlxm8ovd`) or see the [reproduction guide](s13-pilot.md), [measurement notes](research-pilot-methods.md) and [ADR-025](adr/025-pilot-harness.md). This milestone covers a software rehearsal. No recruitment, human responses, owner receipts, model calls or external costs were involved.

- A6 owned the twelve held-out tasks and A8 supplied the statistical controls in independent copies from `e4b117f`. A0 integrated them in `eeef4b7`. A5 supplied the offline viewer and A6 checked the final PDF marks in `3ae98e0`. A0 integrated the runner, verification and operator report in `e186222`.
- Each of 12 new jobs passed nine machine checks after a combined 31 attempts. All 12 stopped with visual review and repeatability unverified. Manifest replay (`runs/s13-verification.log`) checked 696 files and reconstructed the bindings, assignments, diagnostics and previews. This run used its own synthetic registry, separate from the pending Juniper Wash review.
- An initial regression exposed a 3–1 first-position split in a paired control. Rotation now follows brief identity across orders. The paired test checks a 2–2 split for every brief. A separate sweep checked answer positions across 258 seeds. A two-condition exercise matched 96 artificial rows into 48 pairs.
- Chromium checked four orders of 12 tasks and 23 sheet presentations each, keyboard navigation, local requests, phone layouts and all 20 operator links. The five map sets still repeat and the imprint identifies the producer. A6 flagged repeat exposure. A8 flagged the imprint and the single production condition.
- The 21 S13 tests (`runs/s13-focus-final.log`) and 316 native regression tests (`runs/s13-final.log`) passed without skips, including QGIS 4.4.1 and 224 parity cases across ten schemas. TypeScript checks passed in both apps, along with the S9 and atlas declaration checks. Existing Shapely and SWIG deprecation warnings remain.

## Phase 2 portability · 2026-12-31 Pacific

The [public checks](portability.md) use one local and CI command. At the `8ca985c` baseline whole test classes could skip. The new runner checks test IDs, reasons and prerequisites. It rejects missing listed tests and partially executed suites. An equipped Mac can require all tests to run.

On a fresh macOS arm64 worktree, A6 checked 24 clean and recovered atlas jobs, 66 embedded font subsets on 22 print pages and the embedded label font on 12 web maps. Swapping the bold PDF stream for regular failed as intended. Both print painters placed the eight synthetic controls at their projected positions. A4 exercised the original local edition faces, Poppler and QGIS 4.4.1 separately. A historical Copper Vale gallery failed the current nearest-stop check. A fresh 16-job gallery passed all 36 comparisons across 24 sheets. No renderer, adapter, source font or historical hash changed.

Ruff 0.17.8 and mypy 2.5.0 passed. The unfiltered audit of 74 Python packages (uv.lock SHA-256 prefix `f816170f32e0`) reported [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) in Pillow 13.0.0 with no fixed release listed. No project Python file imports ImageMath. The scheduled audit's existing exception remains limited to that advisory. Recheck it when updating Pillow. The pnpm audit (lock prefix `911ecfaf17a9`) reported no findings. These results are dated.

## S13 production stages · 2026-12-30 Pacific

The [local rehearsal](s13-pilot.md) now separates geographic preparation, placement and rasterization across two print writers. It covers four practice examples and twelve main questions in four orders. The independent check found five ambiguous direct labels in the first run. After revision, none of the 232 compositor names was closer to a different stop. The revised rehearsal used 56 attempts for 52 synthetic jobs. All remained blocked for review.

The four orders and the standalone export passed keyboard and narrow-screen checks. The operator can compare 36 pairs of sheets from the separate Copper Vale fixtures. See [ADR-032](adr/032-independent-stages.md) for the remaining shared inputs and the limits of this evidence. No human data was collected.

## E4 advisory provenance · 2026-12-31 Pacific

A0 implemented [ADR-036](adr/036-advisory-provenance.md) and its TypeScript checks. A6 independently authored the acceptance tests. The companion has its own v0.4 pin. Both Python and Ajv accepted the null and synthetic advisory examples and rejected the malformed one. Independent tests replayed frozen print and web bundles and rejected both companion variants even with replacement run pins. Changing one byte of any supplied material failed verification. The owner approved the offline record on 2026-12-31. No model condition ran.

## Phase 3 quickstart · 2026-12-31 Pacific

With the original checkout, `uv sync --project services/factory` could skip the parent Python pin and choose 3.13 on a fresh Mac. The factory now carries a matching `.python-version`. CI compares the two pins. A relative symlink would point outside the standalone source archive. The [quickstart](../README.md#quickstart) uses the same 3.12.14 interpreter as the development workflow. The package's Python compatibility range and the lockfile are unchanged.

The minimum for automatic installation is **uv 0.12.5**. The [release notes](https://github.com/astral-sh/uv/releases/tag/0.12.5) record the addition of CPython 3.12.14. In manual tests on macOS arm64 with separate empty caches and `UV_PYTHON_PREFERENCE=only-managed`, 0.12.4 could not locate that interpreter. Version 0.12.5 downloaded it, installed from the frozen lock and produced the two Juniper Wash proposals offline. With Python 3.12.14 already installed, even 0.11.32 could read the lock and produce a proposal.

The [Ubuntu 24.04 x86-64 run](https://github.com/ivanoats/ChartChandler/actions/runs/53003158611/job/164114167487) at `28f601b` downloaded managed Python 3.12.14 with uv 0.12.5 and passed both Juniper Wash examples after disabling uv network access. The [workflow](../.github/workflows/ci.yml) now repeats the cold install with both 0.12.5 and the full suite's pinned uv 0.14.0. Linux arm64 remains unverified.

A0 wrote the [setup check](../scripts/verify_setup.py). It checks the Python version, checkout, CLI and matching JSON and HTML for two sheets at 1:30,000 and one at 1:40,000. It uses temporary files and requires no approval, browser, QGIS or Node setup. A6 independently wrote [acceptance tests](../tests/acceptance/test_quickstart.py) for both budgets, an unrelated valid geography, incorrect environments, CLI failures and mismatched output. A5 checks the website’s copied commands against the README and CI. Full rendering and browser checks stay in the separate factory job.

## Phase 4 Studio · 2026-12-31 Pacific

Starting at `5ac9a89`, the Studio preview failed with a bare 500 while the API was stopped, and following a run required reloading the page. A5 implemented the event panel and the [coordinate formatter](../apps/map-export/src/coordinates.ts). A0 integrated the loopback setting, planning changes and preview handling under [ADR-001](adr/001-local-stack.md). No worker, approval or schema contract changed.

A6 independently exercised the [production Studio](../scripts/studio-smoke.mjs) in Chromium with a temporary registry on macOS. The missing API produced a plain 502. The same answers worked after startup. The browser exported both workshop drafts and planned Copper Vale at 320 pixels. A design failure in a disposable job showed the recorded exception type and last stage. A deliberately incomplete event batch was discarded. Starting a newer job exposed a selection race, fixed by binding the selected ID in the server route before subscribing. A completed Meridian Reach render remained blocked for independent checks.

The standard preview initially drew the controls without the route because the isolated worker could not read its script. The preview now supplies the worker from the verified checkpoint. The browser checks actual route and point features as well as readiness. A Copper Vale survey run exercised the original and repaired atlas sheets, print proofs and revision links. The [coordinate tests](../tests/renderers/web/coordinates.mjs) cover all quadrants, both axes and values that round to zero. These are synthetic workflow checks. They grant no approval.

After [PR #28 review](https://github.com/ivanoats/ChartChandler/pull/28#issuecomment-8261373499), the [preview tests](../tests/renderers/web/preview.mjs) check the built Vite entry, reordered attributes, module name collisions, unsafe inline content and the combined 8 MiB input limit. A temporary loopback fixture verified separate responses for a missing preview (404), invalid bundle (422) and unavailable local service (502). The browser also checks the five-second idle interval message and cursor precedence after reconnect. Invalid stop coordinates no longer produce a map target. The web step exercises both the standard map and repaired atlas.

## Phase 5 factory · 2026-12-31 Pacific

Starting from `2cdf4a6`, A2/A3 moved the 18 registrations, scales, frames, profiles and six trials into [one catalog](../spec/atlas-catalog.json). A temporary Red Valley registration exercised ordinary and planned production without editing the frozen intake schema. A6 separately added a fictional Ink Ridge route in a disposable copy, wrote its own controls and verified all four combinations of ordinary and planned print and web jobs. Each reached review after alternate placement cleared real overlaps. Neither temporary registration ships.

The Ink Ridge mobile view exposed a measurement error. Chromium fitted all 284 hatch cuts to a rounded viewport. Over 14,606 points, that changed their observed total by about 0.27 points. A6 now verifies the uniform SVG transform before converting length to page units. The [tests](../tests/acceptance/test_planned_atlas.py) reject missing, duplicated, shortened and distorted cuts.

A2/A3 compared 171 canonical producer payloads. A6 compared 26 legacy MapSpecs covering both standard routes in all three styles, the six trials and the workshop, each in both media. All 236 source, design and render files matched the earlier SHA-256 values on the same macOS toolchain. This comparison used a fixed synthetic approval digest to keep run manifests comparable. It excludes variable job identifiers, timestamps and human decisions. [Acceptance tests](../tests/acceptance/test_atlas_catalog.py) pin the historical specifications and check each catalog field against independent expectations.

A7 reopened SQLite jobs created with the earlier runner for all four production policies and the low-level 0.1 adapter. Interruptions before and after render rename and before terminal commit reproduced the original checkpoint digests. The [replay test](../tests/runner/test_worker_versions.py) keeps those pins. A0 integrated [MapSpec 0.2](adr/043-reviewed-mapspec.md), Studio downloads, version-preserving revision and installed-package checks. No worker was retired and no existing registry was migrated.

After [Claude’s review of PR #31](https://github.com/ivanoats/ChartChandler/pull/31#issuecomment-8262599808), the installed worker checks for web work before creating or claiming a job, even through the low-level runner. The isolated wheel refused both entry points and rendered the print control. Studio uses [generated fields](../spec/v0.2/mapspec.d.ts) from the overlay. Python and JavaScript agreed on valid drafts and rejected mixed versions and every missing binding field. Both Studio downloads registered as `NEEDS_APPROVAL` in a disposable store. With the same workshop answers, 0.1 and 0.2 produced identical offline HTML after one repair apiece.

The [first complete Linux trial on the review fixes](https://github.com/ivanoats/ChartChandler/actions/runs/53019857790/job/164170218277) exposed two assertions that treated a macOS projection digest as universal. The [portability checks](portability.md) now separate exact replay of the original 295 projected route vertices from verification of the live projection and its binding. The original MapSpec and binding digest expectations stay unchanged. Production coordinates and job hashes retain full precision.

## Phase 7 · Synthetic print rehearsal · 2026-12-31

Built from the merge of [PR #35](https://github.com/ivanoats/ChartChandler/pull/35) at `38ec72e`. [Studio and CLI](visual-jobs.md) draft quoted requirements. A Chromium check edited a Copper Vale audience and produced the same proposal as manual entry. On Juniper Wash, the water and woodland tasks produced Survey and Heath treatments on the same geography. The design tests render both, verify the independent review checkpoint and measure E3 within one brief. Optional presentation changes are explicit edits requiring approval.

The workshop rehearsal saved six scripted replies. A measured collision triggered alternate positions. A serious finding on sheet 1 then moved Willow Draw off a stream with a leader, leaving sheet 2 for inspection. We inspected both sheet 1 images. The selected candidate stopped for human review. A separate regression trial retained the earlier PDF. Tests also interrupted the worker after answers, resumed it, and rejected changes to model, proposal and target.

The [A6 screen](../fixtures/oracles/agent-trials.md) froze five brief cases and two map tasks. In the first public rules run the reader missed “sketchers” (10 of 11 values). After extending the audience vocabulary it recovered 11 of 11 without inventing values or losing unsupported requests on that same public set. This is development feedback. In a single two-map rules repetition, six collisions cleared, six stream-interference proxies remained and one new proxy appeared during repair. The baseline missed the preset pass marks. No withheld cases, live provider, human timing, blind preference or approval evidence was collected. No claim of model effectiveness.

## Paired local inference · 2026-12-31

Based on the merge of [PR #36](https://github.com/ivanoats/ChartChandler/pull/36) at `5501980`. [ADR-047](adr/047-local-agent-trials.md) separates local capture permission from the existing replay-only visual grant. The independent [paired screen](local-agent-trials.md) rechecks both selected maps, covers all scheduled slots and keeps failed captures, invalid evidence and abstentions visible.

The public checks use offline doubles. The local report links the selected print artifacts to the paired measurements. Keep operator decisions, local timing and all model outputs outside version control.

## 2026-12-31 · Stream clearance and printed names

After [PR #37](https://github.com/ivanoats/ChartChandler/pull/37), added two invented route sources and a [paired stream comparison](local-agent-trials.md#compare-stream-placement). The optional placement search protects the label backing and keeps safe names in place where possible. A separate local critic transport matches visible names and checks sheet references. [ADR-048](adr/048-stream-clearance.md) describes the intake extension and preserved defaults.

Offline tests exercise target confusion, missing labels, stale images, placement fallback and a partially completed schedule. Independent checks distinguish stream changes within each method from the difference between local and rules jobs. These checks do not establish human preference. Operator decisions, model responses and trial measurements stay local.

## 2026-12-31 · Road and stream placement

[ADR-049](adr/049-road-clearance.md) adds a print option in Studio and the CLI. The renderer searches for a compatible set of labels for the whole sheet. The independent checks inspect the printed name backgrounds, visible strokes, leader geometry and stop associations. The [rules-only comparison](intake.md#compare-the-two-placement-options) uses a fresh synthetic registry and links the sheets to their reports.

Local checks on Alder Fork and Basalt Brook found all 17 names clear of both networks across four sheets. Eight leaders totaled 395.5 print points. Two crossed a road and one crossed a stream. A second rendering in a fresh process reproduced all four PDFs and their rasters, including both stream-only controls. This checks repeatability on one machine. Reader judgments remain open.

A separate check varied the four standard routes, overview or series layout and 11 pt color or 14 pt monochrome type with a three-page budget. Fifteen of sixteen requests passed the placement checks. The large Juniper Wash overview at 1:40,000 stayed blocked. In the worker, a two-sheet 1:30,000 series also exhausted both repairs. A three-sheet 1:20,000 series kept the 14 pt type and passed placement on its first attempt. The planner does not change an approved page budget or scale to fit a label.

## 2026-12-31 · Which dot belongs to each name?

The [combined print search](adr/050-label-association.md) tries two lines at the original type size. The [offline comparison](intake.md#compare-the-two-placement-options) can highlight one stop in both versions of a sheet. The standard command compares the stream-only and combined options. For the local before-and-after check, we also verified the previous combined PDFs from [PR #39](https://github.com/ivanoats/ChartChandler/pull/39) and compared the same MapSpecs, features, frames and scales.

| Four synthetic sheets | Previous combined | Revised combined |
| --- | ---: | ---: |
| Names clear of road and stream strokes | 17 | 17 |
| Leaders | 8 | 4 |
| Total length in print points | 395.5 | 62.4 |
| Longest in print points | 79.1 | 18.3 |
| Road and stream contacts | 3 | 0 |
| Pairs flagged as tightly stacked | 2 | 0 |

West Shelf sits above its own dot without a leader. Fern Ford has a 17.7 pt leader on land. Scree Fan also avoids its previous crossing. All 17 label centers favor their own dots. Check Fern Steps at print size. Its text edge is closer to the neighboring dot, and the short leader distinguishes the two. The backgrounds of Fern Steps and Beech Run still overlap some open-water shading. No leader crosses that fill. Repeating the renders in a separate process reproduced the PDFs, rasters and measurements.

All sixteen combinations of four routes, overview or series and 11 pt color or 14 pt monochrome passed placement. Six overviews still had at least one leader contact with a network. Juniper Wash also passed the one-, two- and three-sheet worker checks at 14 pt without a retry. Its overview reached the search budget with a complete layout. Human review remains open.

## Open water and stop names · 2026-12-31

The [combined renderer](adr/051-shoreline-clearance.md) keeps the water visible beside Beech Run on Alder Fork and below Fern Steps on Basalt Brook. The comparison used the same source features, frames, sizes, scales and MapSpecs as [PR #40](https://github.com/ivanoats/ChartChandler/pull/40). The stream-only controls reproduced their previous files. The revised PDFs and page images also repeated byte for byte with a different hash seed.

| Four study sheets | Previous | Revised |
| --- | ---: | ---: |
| Beech Run background over open water (pt²) | 41.2 | 0 |
| Fern Steps background over open water (pt²) | 89.5 | 0 |
| Names whose center favors their own stop | 17/17 | 17/17 |
| Names whose nearest text edge favors their own stop | 16/17 | 17/17 |
| Leader contacts with roads or streams | 0 | 0 |
| Total length of four leaders (pt) | 62.4 | 105.2 |

Beech Run keeps its position without a leader. Fern Steps moves above its dot, with an 8.2 pt leader and a 6.0 pt center advantage. The neighboring Scree Fan leader grows from 14.0 to 60.9 pt. Its center favors the right dot by 7.5 pt but its nearest text edge favors it by just 0.22 pt. Trace that line at print size. The evaluator found no tight stacks and no water contact with any row, background or leader casing. The maps still await human review.

Across 16 other requests (four routes, overview and series, 11 pt color and 14 pt monochrome), all 28 sheets passed placement without a retry. Water under a background fell from 21 of 146 names to zero. No revised leader casing touches water. The number of leader contacts with road or stream centerlines rose from 8 to 21, across 10 requests instead of 6. More label centers favored another dot (18 versus 11), each with a leader. Fewer full text boxes had a nearer competing dot at their edge (17 versus 21). These tradeoffs warrant review before wider use. Juniper Wash also passed one-, two- and three-sheet worker checks at 14 pt without a retry.

| Route | Previous contacts | Revised contacts | Revised contacts on overviews |
| --- | ---: | ---: | ---: |
| Alder Fork | 1 | 8 | 7 |
| Basalt Brook | 2 | 4 | 4 |
| Copper Vale | 1 | 4 | 3 |
| Juniper Wash | 4 | 5 | 5 |

Overviews account for 19 of 21 contacts. The largest increase occurs on the 14 pt Alder Fork overview, from one to six. Each series with a crossing uses 14 pt type. Consider a larger scale when a reader needs to distinguish the leader from the stream.

## Leader crossings across layouts · 2026-12-31

The [second placement search](adr/053-leader-crossings.md) removed five of 21 road and stream contacts on the same 16 synthetic print requests used for the shoreline comparison. The two editions used identical MapSpecs, data, scales and frames. Only three overview PDFs changed. The other 13 PDFs matched byte for byte.

| Measure across 28 sheets | Version 3 | Version 4 |
| --- | ---: | ---: |
| Leader contacts with roads | 3 | 2 |
| Leader contacts with streams | 18 | 14 |
| Requests with a contact | 10 | 9 |
| Open-water contacts with lettering, backgrounds or cased leaders | 0 | 0 |
| Label centers closer to another dot | 18 | 16 |
| Full text boxes with a nearer competing dot at the edge | 17 | 15 |
| Leaders | 40 | 38 |
| Total leader length (pt) | 1,777.6 | 1,640.6 |
| Length near and parallel to a road or stream (pt) | 39.1 | 37.1 |

On the 11 pt Copper Vale overview, Copper Ford clears the road and its leader shortens from 86.0 to 32.7 pt. On 14 pt Alder Fork, West Shelf crosses the stream once instead of three times. Its center favors its own dot by 18.4 pt, up from 4.8 pt. On 14 pt Juniper Wash, Sage Hollow and Mule Creek sit beside their stops without leaders. This costs space at Dry Gulch and Rim Spur. Their leaders grow from 11.6 to 45.0 pt and from 38.7 to 82.7 pt respectively. Dry Gulch still favors its own dot at the center, but the advantage narrows from 5.3 to 2.0 pt. Its top word alone is 2.1 pt closer to another dot. Trace Rim Spur carefully. Its center is still closer to a competing dot by 30.9 pt.

The independent [layout comparison](quality.md) checks each of 146 printed names. Neither road nor stream contacts increased at any stop. Every previously positive center, edge and row association stayed positive. Every center nearer another stop had a leader. No name or background obstructed a road or stream. All 16 placements passed on the first attempt. Both Juniper Wash overviews and the 14 pt Copper Vale overview reached a search limit with a complete layout. The separate four study sheets covering Beech Run and Fern Steps retained identical PDFs and page images. These measurements leave human review open.

## Shorter leaders on Juniper Wash · 2026-12-31

Compared the [version 5 placement](adr/054-compact-leaders.md) with [PR #43](https://github.com/ivanoats/ChartChandler/pull/43) at `7226a94`. The 14 pt Juniper Wash overview at 1:40,000 was the only changed PDF in 16 matched requests. The other 15 PDFs matched byte for byte. The two editions share the same MapSpecs, source geometry, type, scale and frames.

| Juniper Wash overview | Version 4 | Version 5 |
| --- | ---: | ---: |
| Rim Spur leader (pt) | 82.71 | 59.99 |
| Dry Gulch leader (pt) | 45.04 | 24.16 |
| All six leaders (pt) | 331.13 | 287.52 |
| Near-parallel length (pt) | 14.60 | 9.81 |
| Stream contacts | 2 | 2 |
| Road contacts | 0 | 0 |

The first word of Dry Gulch now favors its own stop by 4.91 pt. It previously favored Mule Creek by 2.06 pt. Rim Spur still needs its leader. The center of the name is 29.65 pt closer to Sage Hollow, down from 30.88 pt. The center advantages of the two nearby direct labels narrowed from 21.06 to 16.78 pt at Sage Hollow and from 21.87 to 19.12 pt at Mule Creek. Read all four names together at print size. The printed rectangles have at least 4.05 pt of horizontal separation or 1.01 pt of vertical separation across the two pairs.

Across 28 sheets and 146 printed names, no positive association changed sign and no stop gained a crossing. The totals stayed at two road and 14 stream contacts. No text or background obstructed either network. No name, background or cased leader touched open water. The [independent comparison](quality.md) includes a separate check on each displaced leader. This rules-only result leaves reader judgment and model effectiveness open.

## Withheld critic evaluation · 2026-12-31

[Phase 7.6](critic-holdout.md) now has a repeatable practice set and a private assignment generator. The printer, paired PDF verifier and scorer were developed separately. The verifier exercised 200 development landscapes with each of three planted faults. All 600 pairs passed the independent geometry and lost-ink checks. An adversarial sheet with a stream drawn back on top of a name failed the visibility requirement as intended.

The vector detector and paired verifier share PDF conventions. Keep withheld results private. The [practice gallery](critic-holdout.md#try-the-public-examples) was checked offline at desktop and mobile widths. No live calls, map decisions, reader recruitment or change in repair authority.

## Local critic capture · 2026-12-31

The [recorder](critic-holdout.md#capture-a-local-critic) separates proposal, confirmed local capture and offline scoring. Independent tests used only temporary practice maps and an imitation transport. They checked image and question isolation, unapproved calls, model drift, changed storage locations, swapped replies and interrupted reservations. Two interruptions between a reservation and its progress update exposed a recovery gap. Restart now reconciles the outstanding reservation before attempting another sheet.

Review of [PR #50](https://github.com/ivanoats/ChartChandler/pull/50) added independent tests for competing recorders, invalid progress records, unsafe sheet identifiers, changed validation code and an unusable model reply. All five failed before the fixes and passed afterward. Capture now closes the temporary assignment before contacting the model and records handled failures separately from interruptions.

A follow-up test distinguishes an absent reply from malformed or truncated model text. The recorder preserves the latter as invalid. The decoder also checks contradictions in quoted names and possessives.

A reserved call with no recoverable reply counts as missing. It cannot earn credit or be repeated. A local model readiness check precedes reservation. Practice results cannot qualify a model. The test harness has no map approval or repair authority. Keep all assignment-specific proposals, responses and scores local.

## Matched critic comparison · 2027-01-01

The [offline comparison](critic-holdout.md#compare-completed-trials) reads a single pinned assignment and replays the supplied journals. Each method gets credit for a pair only if it identifies the fault and clears the matching control. [ADR-057](adr/057-matched-critic-comparison.md) records the limits.

Four independent acceptance tests passed with temporary practice sheets and imitation clients. They checked known differences in accuracy, an unanswered call, a malformed reply, an abstention, zero elapsed time and a run without any timing samples. Changing a saved report had no effect. Changing baseline or response evidence blocked the comparison. Neither output included individual case labels, packet IDs or observations. Keep actual assignments and reports private.

## Concurrent model budgets · 2027-01-01

Ten independent [budget rehearsal](visual-jobs.md#rehearse-concurrent-reservations) tests covered the job and shared ceilings, duplicate requests, competing workers, restart, lost receipts and conflicting settlement. The review added tests for a busy writer, interruption before commit and a second confirmation with a different timestamp. Three worker tests covered a critic and repair racing for the same job balance, loss of the receipt after commit, and different design offers that contain the same map. A separate local exercise used four spawned processes and eight synthetic jobs, submitting each request twice. A simulated $3 pool admitted exactly three $1 reservations. After reopening the registry, settling each for $0.25 left $0.75 spent and $2.25 available. No provider calls or money were involved in these accounting checks.

[ADR-058](adr/058-shared-budget-rehearsal.md) leaves normal workers on replay. The simulation does not establish distributed throughput or reconcile provider invoices.

## Visual reading tasks · 2027-01-01

The [visual screen](visual-holdout.md) adds two public practice pairs and a fresh private assignment generator to Phase 7.6. The print and evaluation agents separately checked 2,000 synthetic layouts and 200 rendered development pairs. The two practice images were inspected at 144 dpi. The first practice set for the older obstruction test reproduced with its pre-change pin.

Forty-four focused offline tests passed across both protocols, including the packet boundaries, rejection of partial changes, scoring and existing recorder and comparison tests. [ADR-059](adr/059-visual-critic-screen.md) limits interpretation to the controlled cues. Keep actual model responses, assignments and findings local.

Review added an even-pair requirement, source checks for the printer and verifier, and an exact raster comparison for the route and key. The evaluator passed 100 additional synthetic hierarchy pairs. Independent tests now reject a wrong pixel on the route and a locally hidden section.

## Open critique across route families · 2027-01-01

The [open critique](open-map-judgment.md) gives a visitor task and asks for one priority on a rail, ferry or trail map. A separate coding step masks the packet identity and keeps the critic’s exact feature field. Report disagreements and concerns outside the planted categories alongside the matched results.

The print agent checked 1,000 development layouts and the independent evaluator verified 240 rendered development pairs. All 20 new offline tests passed, including the assignment split, constant question, rendered changes, malformed observations, stale codes, scoring and replay. [ADR-063](adr/063-open-map-judgment.md) keeps the model assignment and findings private. The software cannot establish independent judgment from a pair of files alone.

Review added a separate unresolved outcome for disputed observations on both kinds of sheet. Version 2 blocks a passing screen on any disagreement, verifies route and casing clearance and rejects changed page boxes or annotations. All 27 focused tests passed. Preserve the original source revision to replay an earlier assignment.

## Competition along the walk · 2027-01-01

The [new screen](route-competition.md) tests two layers, four leg positions and two spacing treatments. An early practice control failed because crossing lines made the expected answer ambiguous. The printer now keeps close groups of roads and streams on two legs in each control, set back from the trail. Moving a group closer preserves the symbols, terrain, names and legend.

The print agent checked 1,000 synthetic layouts and the independent evaluator verified 128 rendered development pairs. The two older practice sets reproduced with their existing pins. The new public practice maps were inspected at 144 dpi. [ADR-061](adr/061-route-competition.md) limits the result to recognition of local visual competition. Keep assignments, answers and findings private.

Review added an explicit one-route check with missing and overprinted route regressions. Version 2 verifies printed gap and duration, the other network and changes outside the target leg. It rejects skewed combinations and reports hits by leg and spacing. The evaluator checked 4,096 development layouts and 160 rendered pairs. All 72 focused tests passed. Use the original source revision when replaying a saved version 1 assignment.

## Design for two tasks on the same sheets · 2027-01-01

The [print comparison](visual-jobs.md#compare-print-designs) holds Juniper Wash at two sheets and 1:30,000. The crossing brief leads with a key above the map, diamond stops and 11 pt names. The woodland brief puts the key below, uses tree symbols and keeps 14 pt names. All six examples reached human review in test registries. E3 measured three effective designs within each brief. Some names still cover streams. This establishes variety and leaves usefulness to readers.

The [independent tests](../tests/acceptance/test_design_alternatives.py) compare all six designs and a Copper Vale overview with source features. Across 13 atlas pages they check titles, stop names and symbols, then match the specimen lettering and line colors and widths to the printed marks. They also reject an omitted layer and tampered repair advice even if the record claims the older version. A separate exercise across two geographies and three tasks brought all 18 choices to the human gate. No person approved a map and no model ran. [ADR-066](adr/066-print-design-alternatives.md) records the boundaries.

Review caught a failure in targeted repairs that used the classic label coordinates for compositor text. The compositor now checks its own positions and collisions for the requested stop. A scripted worker replay moved one name on the first sheet and kept the second sheet identical. Direct moves, leaders, no available position, text that just fits and overview diagram dimensions have separate regression checks.

## Measured review of outside maps · 2027-01-01

Seven planted print faults and seven planted web faults were each found with the spec and source withheld. Clean copies raised no finding, including rotated, scaled and CMYK PDFs. The [tests](../tests/acceptance/test_outside_maps.py) hold the faults and expected findings.

The San Juan print and web maps were then reviewed as if they came from someone else. The first pass raised false alarms on both: a white casing read as a faint line, a "Source ·" credit was missed, and the keyboard check ignored the page's own zoom buttons. After those fixes the print map had no findings. The web map kept two moderate ones, island names at 11.2 px and a scale label at 11.6 px on a phone. No person has compared a review with their own yet.

The owner then named their own OpenLayers trail site for a trial. It raised one true but marginal finding, three green links at 4.46 to 1. The report rounded that to 4.5, which read as a pass, so contrast now shows two decimals. One phone picture mixed tiles from two zoom levels. All of them had loaded: OpenLayers sometimes stops drawing before old tiles are cleared, so a visitor can see the same seam. Checking it showed the review did not wait for slow tiles outside MapLibre and Mapbox, and now it does. OpenLayers styles still can't be read, so the map's own labels and colors stayed unchecked.

The owner then asked for Mapbox, MapLibre, OpenLayers and Google Maps. OpenLayers labels and colors are now read, and [ADR-071](adr/071-map-library-readers.md) says how. Six more synthetic pages run in CI. Three checks were done by hand on 2027-01-02, all with small local pages. Mapbox GL 1.13.3 was measured in full. Mapbox GL 3.37.1 was recognized, but draws nothing without an access token, so its labels and colors are untested. Google Maps 3.67 without an API key showed a real map, and the review read its zoom, credit, keyboard handling, marker label and an added line. It also showed that holding back all POST requests left the map gray. Google sometimes refused map pictures to a page without a key. On the owner's trail site the review recognized OpenLayers, drew every view and repeated the one finding about green links. It listed the picture tiles and the see-through site markers as unchecked.

## Geographic context and point choice · 2027-01-01

The [fixed-offset study](geographic-context.md) tests which point a reader associates with one name. It uses island and woodland triplets, mirrored extensions and aligned controls. The printer checked 10,000 development layouts. A6 verified 320 development sheets and added rejection tests for a shift away from the other point. The replay pin now includes the response validator.

All 19 focused offline tests passed. The study reports paired transitions so uncertainty changing to an incorrect choice stays visible. [ADR-064](adr/064-geographic-context.md) records the limits. Retain the original revision for older assignments and keep model evidence private.

Review added a second reference based on visible connections and bounded how far a patch can grow. Version 2 separates transitions to and from uncertainty, reports accuracy among left and right responses and identifies malformed replies containing a recognized choice. All 25 focused tests passed. The export test checks separate sheet folders and absence of PNG metadata.

## Cartographic skills · 2027-01-01

Added [six skills](cartographic-skills.md) to the checkout and core package. Each passed the skill format validator. An independent text-only walkthrough chose the intended guide for six synthetic requests. It distinguished a viewport from the actual plot and a reported preference from task performance. This was an instructional check, without live client trials or human feedback.

The CLI example produced three detached two-sheet designs at 1:30,000. The conflicting one-sheet request remained unresolved. The offline practice builder produced six paired examples. The existing Larchwater guide passed the offline browser check across widths of 320 to 1,920 CSS pixels. The 43 color and network clearance tests passed. A clean installation read all six guides without starting a job. Discovery in a particular agent client and improvements to reader outcomes remain unmeasured.

## Phase 1 worker maintenance · 2027-01-01

Based on the merge of #60 at `b2d654e`. A7 implemented private diagnostics and transactional registry upgrades in separate worktrees. A6 exercised the public interfaces in disposable registries and reproduced a late empty directory replacing a review destination. Export now holds the live decision read through a no-replace rename. A regression for the immutable guide ledger caught an assumption that historical events always carried a detail column.

The focused suite passed 20 tests across diagnostics, migration, pruning, independent maintenance and immutable guide reads. A simulated interrupted job resumed at design without running source again after upgrading. Empty copies of earlier pre-review table definitions also upgraded. Removal tests ran only in disposable registries. The public portability suite ran 921 tests with 34 expected skips and no failed files. Application builds, package checks and browser tests passed.

[ADR-065](adr/065-worker-maintenance.md) explains the privacy, retention and single-host assumptions. The review tests use simulated decisions. They do not close the human review gate.

Follow-up checks cover a competing opener at the draft WAL transition, a mixed pre-review ledger, an embedded NUL in a review folder name and the distinction between repair and later verification failures. All 30 focused migration, diagnostic and review tests passed. A missing receipt table still blocks any review-capable or unknown job version.

## Phase 7.5 · Print alternatives and clearance · 2027-01-01

After #61 and #62, [ADR-067](adr/067-press-clearance.md) connects the design offer to road and stream placement. A4 checked painted labels, A6 read the PDFs against independent source controls, and A7 exercised the worker. The first end-to-end run found that combining both sets of explanations exceeded a MapPlan assumption's 1,024-character limit. The new treatment now fits that limit. Replaying the two previous offers reproduced their design records, drafts and specimen PDFs byte for byte.

The [offline comparison](visual-jobs.md#compare-print-designs) ran 12 Juniper Wash jobs for two tasks at 1:30,000 with two sheets per job. Both woodland requests included water. All six joint designs passed machine checks on the first rendering. All 12 jobs stopped for review. Each set of three had three effective designs under E3.

| Task and edition | Names over streams, ordinary → joint | Joint leaders | Joint length in pt | Joint leader contacts with streams |
| --- | --- | --- | --- | --- |
| Crossings, Field | 4 → 0 | 4 | 86.9 | 0 |
| Crossings, Classic | 7 → 0 | 2 | 70.2 | 0 |
| Crossings, Transit | 5 → 0 | 4 | 190.1 | 1 |
| Woodland, Alpine | 5 → 0 | 4 | 190.1 | 1 |
| Woodland, Field | 10 → 0 | 4 | 190.1 | 1 |
| Woodland, Classic | 5 → 0 | 4 | 185.1 | 1 |

Each row counts 11 printed names including backgrounds. With joint clearance none touched roads, streams or open water. Leader contacts with streams rose from two to four. No joint leader crossed a road or touched open water. On the first Classic woodland sheet, the search reached its limit with a valid layout and retained it. Ordinary offers can use a different placement engine. A third arm held classic placement fixed across all six designs. On the first prints without clearance, 57 text boxes touched stream centerlines, one touched a road centerline and 25 touched water. All three counts fell to zero with clearance. These diagnostic first prints did not undergo repair or qualify as reviewed maps. Text box counts use different geometry and a different stage from the final stream reports above. The older 16-layout regression suite retained 16 centerline contacts across 28 sheets and 146 names.

The scripted Copper Vale replay restored a planted overlap to a passing layout with alternate positions. A later leader changed just the targeted page. An unresolved concern preserved the earlier eligible proof and prompted a new draft. A repeat, a feature edit and a clearance change were refused. These checks used disposable approvals and no live models. They establish neither a human preference nor permission to release a map.

PR #64 follow-up. A6 added seven stream-only placement faults and a control that keeps road and stream coverage advisory. Both press modes now reject detached names, overlapping backgrounds and obstructed leaders. Joint placement and independent evaluation include the painted shoreline beyond the water fill. Tests exercise both sides of the threshold for Folio, Classic Frieze and unoutlined Frieze. The six first prints retained the leader counts and lengths above with zero water contacts.

## Blind print comparisons · 2027-01-01

Reopened the closed Juniper Wash design run in private copies. Built and verified six clearance pairs, five repair pairs and four design pairs. Offline Chromium visited both sheets of all 15 pairs and exported disposable test responses. The independent scorer returned the expected tie counts and no decisive share. An altered first print in a test copy blocked extraction. No human preference, map approval, model call or time savings are claimed. See the [operator guide](preference.md).

The follow-up verified every embedded image against the scoring key, including a deliberately mispaired reader with a fresh receipt. All 27 focused tests passed. Offline Chromium reopened the three revised packets. At 800% zoom, the four design pairs aligned the top edges of their map frames within one CSS pixel. The accessibility tree exposed each sheet description. Those descriptions communicate the intended route and label positions. They cannot measure whether the visual treatment itself conveys the same information.

## Blind skill evaluation · 2027-01-02

Built the [offline study](skill-study.md) using four new fictional geographies. Each has three unbranded treatments at 1200 × 760. A6 independently fixed the answers. After desktop inspection we moved coastal labels clear of linework and corrected the paired view to show both maps side by side. The renderer checks all 84 label positions across twelve images.

Verified eight matched selector kits and sixteen reader files against separate receipts. A disposable Chromium rehearsal exported 64 scripted unsure choices. The scorer reported no decisive share. Test fixtures also exercised disagreement, interrupted submissions and identical maps. These checks cover the workflow only. No models, participants or map approvals were involved.
