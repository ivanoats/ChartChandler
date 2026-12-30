# Larchwater Basin • revised second edition

Independent review by Codex, 28 December 2026 UTC. I followed the fictional trail from village to summit and used the map to explain where the toughest climb begins. The intended readers are walkers learning to interpret topography.

**Provisional VIS-01 score of 17/18, mean 1.89.** The first edition scored [13/18](larchwater-01.md). The [intermediate proof](larchwater-02-draft.md) scored 16/18. This [revised candidate](../../runs/guide-62ihstu4/proof/manifest.json) clears the proposed numerical thresholds. The owner has yet to decide visual suitability. VIS-01 remains unverified.

## What changed for the reader

- **The first turn is now easy to explain.** On [page 4](../../runs/guide-62ihstu4/proof/print/page-04.png) Wren Creek and Sable Road have separate labels. The 1 km leader lands at the bend where the trail leaves the road. The note on page 3 places the river crossing just before it.
- **The spread and the profile agree.** The west sheet’s 600 m contour figure now sits well left of the 6 km tag. The paired arrows match the dashed rule on page 6. The stop 2 note explicitly identifies the sheet change as a book instruction.
- **The phone map can stand on its own.** The [390 px view](../../runs/guide-62ihstu4/view-mobile.png) keeps all four numbered badges and names readable. The West Narrows name now begins close to stop 2. Alderford clears the selection ring.

## VIS-01 observations

| Dimension | Score | Evidence and recommendation |
|---|---|---|
| Visual hierarchy | 2 | The overview on page 2 and the web route both lead with the cased trail, then the four stops. Retain this shared sequence. |
| Figure–ground | 2 | In [grayscale](../../runs/guide-62ihstu4/gray.jpg), the dark trail with pale edges stays distinct from the light-centered roads past Alderford and below the lake. |
| Legibility and placement | 2 | The page 4 overlap is resolved. At phone width, the names beside the first and last badges are legible without zoom. |
| Selection and generalization | 2 | The phone view drops minor terrain detail. The [wide view](../../runs/guide-62ihstu4/view-wide.png) brings back the contours without crowding the four principal names. |
| Symbols and legend | 2 | [Page 7](../../runs/guide-62ihstu4/profile.jpg) keys both the distance leader and sheet arrow. Its open-circle example corresponds to Mica Landing, while numbered stops identify the village and summit on the trail. |
| Typography, layout and marginalia | 2 | The 13.4 km endpoint, separate sheet divider and marked last stretch on page 6 answer different reading tasks without colliding. |
| Terrain contrast | 2 | The 12 km leader on page 5 connects the tight upper contours to the last 490 m of net rise on page 6. The shaded relief stays behind the trail. |
| Edge matching | 2 | The facing maps maintain consistent route weight and matching crossing heights. Both arrows guide the eye across the binding without covering the line. |
| Accessibility and audience fit | 1 | Numbered stops and visible keyboard hints help. The web graph changes proportions with screen width. Beginners could take the apparent angle as the true slope. Carry over the print explanation of vertical exaggeration. |

## One remaining improvement

Put a short caption near the web profile. For example, “The vertical scale is exaggerated. From 12 km to the summit, the trail rises about 490 m in 1.4 km.” This gives phone readers the same comparison as the printed guide. Check the caption at 320 px and in the wide layout.

## Conditions and handoff

I inspected the [PDF](../../runs/guide-62ihstu4/proof/print/guide.pdf) on screen with pdftoppm, inspected the grayscale sheets and compared the eight page PNGs with cmp. Each recovered page matched its clean counterpart. I reviewed browser captures at [320](../../runs/guide-62ihstu4/view-narrow.png), 390 and 1360 pixels wide. The [web evaluator](../../runs/guide-62ihstu4/proof/web-evaluation.json) reports passing Chromium keyboard probes. Physical printing at 6 × 9 inches, binding loss, color-vision simulation, live assistive technology, keyboard interaction and QGIS relocation remain outside this critique.

MapSpec 0.1, ADR-009. Clean jobs are `8b94b5cb73d0493ea2660c96c1f3367d` for print and `0b5041962f9a4a809a6fc6ab69fdda41` for web. SHA-256 values verified with shasum follow.

| Artifact | SHA-256 |
|---|---|
| guide.pdf | `c4409551c4834f6a2642115065d2b502ab706e89581b23f297ba8fa2db4f23af` |
| web/index.html | `91d4725bb54b5b47bcffac22fa84be556a5429e984607dd8b92afa301906c126` |
| proof/manifest.json | `f43adfcd2a5aceaea92cc6cff2d53427dcc4cc5b3d0ec40bcd8637e8e746b69f` |

The integration lead can submit the candidate for owner review. Only the review record changed.
