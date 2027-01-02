# Independent quality specification
A6 must implement measurable tests against artifacts and frozen independent ground truth. Every check: id, severity, observation, expected, tolerance, evidence, verdict (pass/fail/unverified/not_applicable). Any blocking fail or unverified blocks acceptance. Mark inapplicable only with an explicit reason. Good visual scores never excuse geographic or rights failures.

| ID | Check | Method / threshold |
|---|---|---|
| GEO-01 | CRS, axis order, extent | transform independent control points; fixture tolerance 1 m in local projected test, real tolerances specified by map purpose/source accuracy |
| GEO-02 | Geometry and presence | compare feature IDs and coordinates with independent approved inputs; no missing required feature, route continuity; documented generalization tolerance |
| GEO-03 | Neighbor seams | shared boundary intersection coordinates/feature IDs match within approved tolerance; label and symbol continuity inspect at same scale |
| GEO-04 | Scale | independently measure map frame and CRS distances; verify claimed scale or clearly identify variable scale |
| SRC-01 | Provenance | manifest links each used layer to approved dated source, license and checksum; verify actual files; unknown rights block |
| PRT-01 | PDF boxes | derive trim and bleed boxes from approved spec; fixture oracle: 432×648 pt trim, 450×666 pt bleed, 9 pt each edge; verify actual boxes ±0.5 pt and trim placement |
| PRT-02 | Raster | inspect decoded image width/height at least spec dimensions × DPI (fixture ≥1875×2775); verify intended physical size and DPI. For atlas sheets, require one opaque RGB frame without a transparency key and compare decoded samples with the PDF render |
| PRT-03 | Layout | inspect text/essential symbols against trim-relative safe boxes; use spec-defined safe areas (fixture binding ≥0.75 in, others ≥0.375 in); confirm recto/verso |
| WEB-01 | Web | independently load output, test required layers/legend, zoom, keyboard access, no missing data/console errors; compare feature data to reference |
| LBL-01 | Route atlas stop labels | inspect PDF text and browser bounds at fit for frame clipping, symbol intersections, overlapping names and direct names no closer to their own stop than to a neighbour. Check leader endpoints against stop and name under GEO-02. Only an isolated measured placement failure permits [bounded repair](adr/011-bounded-repair.md) |
| VIS-01 | Visual design | separate cartographic evaluation using rubric below, actual rendering and intended audience |
| RUN-01 | Repeatability | repeat with pinned inputs/config; compare semantic and visual output within documented tolerance; test interrupted resume |
| DEL-01 | Packaging | required files exist, open and hashes match; QGIS sources resolve from project package |

For [combined print clearance](adr/049-road-clearance.md), PRT-03 and GEO-02 verify the visible road casing, stream strokes, name backgrounds and leader associations. LBL-01 checks for obstructions and conflicting leaders. Only a placement failure with otherwise valid evidence can trigger repair. Count crossings outside stop dots separately from all centerline contacts. Inspect the original print size for parallel leaders that might look like tributaries. For [two-line lettering](adr/050-label-association.md), follow each name back to one symbol. Compare the nearest dot to both the text center and its edge. On version 2 through 5 sheets the complete direct name and each of its lines must center closer to their own dot. LBL-01 also flags two names that overlap horizontally by half the smaller width or more with a vertical gap below 0.75 em. This applies even to fallback placements. Check for two different names that could read as a single block. Inspect open-water shading separately from stream strokes.

For [version 3](adr/051-shoreline-clearance.md) and later, trace the shoreline past both words. LBL-01 checks the actual printed rows, their backgrounds and the full 2.25 pt leader casing against projected and printed water. A stream or shoreline may pass through the empty corner beside a short line. A touch on either printed rectangle still fails. Check whether a longer leader makes the next stop harder to identify.

For [version 4](adr/053-leader-crossings.md), compare each name on each sheet with the version 3 baseline. Allow no increase in road or stream contacts per name, no lost positive association margins and no wet placements. Inspect both rows of a staggered name. Its upper line ends 0.15 em beyond the lower line. Review any displaced neighbors as well as the cleared crossings.

For [version 5](adr/054-compact-leaders.md), trace the two words of each name separately before following its leader. Two adjacent names can share empty space only where the PDF proves that every pair of printed rows and backgrounds clears. Inspect the upper name and its direct neighbor together. Compare every stop with version 4 and keep the stricter earlier margin limits.

Run the full synthetic print comparison separately from the fast tests. It renders 16 requests at the first attempt and checks 146 names on 28 sheets. It compares each already ambiguous margin with its previous value to within 0.1 pt of additional loss. It also caps road and stream contacts separately, leader count and both total and maximum leader length at the [measured results](progress.md#leader-crossings-across-layouts--2026-12-31).

```sh
PYTHONPATH=services/factory uv run --project services/factory --locked python -m unittest tests.acceptance.verify_network_matrix
```

For [press editions with clearance](adr/067-press-clearance.md), inspect a wrapped name as a single stop. Include the Transit border or Frieze underline and the full width of road and stream casings. A leader crossing a stream is a separate observation from text covering it. Confirm that the name still belongs to the intended stop after each repair.

On every print atlas that draws streams, GEO-02 also says how many stop names cover a stream and lists them by page. This [report](adr/052-stream-report.md) does not need a clearance option and does not change a verdict. Read it before approving a map whose readers need the streams.

## Design rubric
Use the [cartographic design guide](cartography.md) to translate each dimension into an observation about the rendered map.

Score each dimension 0 (fails), 1 (needs revision), 2 (meets purpose): visual hierarchy, figure-ground, legibility/label collision, information selection and generalization, symbology and legend consistency, typography/layout, terrain contrast, edge matching where applicable, accessibility and audience fit. Provide annotated evidence and a remedy. MVP proposal: every applicable dimension ≥1, average ≥1.5, no blocking fail; owner review required on generic benchmark. These thresholds need calibration using reference maps. Use model critique as triage, not sole authority. Review actual output at delivery size, grayscale and appropriate color-vision simulations. Do not use a single pixel-similarity score as proof of quality.

The [versioned instrument](../spec/rubric/rubric-1.json) is provisional and uncalibrated. A single reviewer’s score carries unquantified error. The [synthetic reliability report](rubric-reliability.md) measures agreement on generated controls only. Neither a high coefficient nor complete agreement establishes that a map is correct or useful.

## Knowledge base v0
Start with purpose and foreground subject. Simplify background, suppress non-task labels, differentiate waterways and land, reserve strong contrast for route and essential destinations. Scale controls detail; generalize without misleading topology. Verify projection, coordinate order, units and datum. Relief supports orientation without overpowering labels. Align adjacent sheets with explicit shared data, geometry and style. Prefer accessible redundant encoding over color alone. Every layer needs a purpose and source. Reference maps are user-provided or licensed; record influence as general stylistic traits, not copied proprietary design.
## Current coverage

The original nine contract tests remain unchanged. The synthetic engineering grid tests print geometry and layout. The invented WGS84 fixture supports a geographic print and web pair. The [review protocol](../tests/acceptance/review.md) describes independent artifact probes, the crash-recovery comparison and visual evidence. The [progress report](progress.md) distinguishes tested behavior from open work. No fixture represents real-world navigation data.

## v0.3 evidence

For new contracts, report geographic integrity, cartographic craft, aesthetic quality and communication effectiveness separately. Report operational and rights checks across dimensions. Inspect visibility, ordering, truthful legends and accessible encodings at delivery scale. Record the affected element, detection, evidence, proposed cause, uncertainty and suggested repair separately. Aesthetic ratings are diagnostic. Measure reader success independently under an authorized protocol.

[ADR-015](adr/015-quality-authorities.md) keeps independent vetoes and requires a fresh decision for a changed candidate. A6 owns the expected checks. Missing evidence, an unbound review or a blocking failure prevents promotion. Keep legacy scoring for its original protocol only.

For a planned synthetic atlas, follow the [owner review procedure](human-review.md). Use the final sheets at delivery size and identify the feature and sheet in each observation. Check the independent findings before deciding. Keep unresolved issues visible in a rejection or revision request. A matching recovered job supplies repeatability evidence only. It cannot establish visual quality.

## Review agent evaluation

The [withheld critic screen](critic-holdout.md) checks whether a saved answer identifies both the affected stop and the obscured feature class. Use a fresh set after development. A6 verifies both the PDF geometry and the visible loss of ink. The vector comparison reads one sheet at a time. Neither the score nor a clear control supplies a human judgment or changes a QA verdict.
