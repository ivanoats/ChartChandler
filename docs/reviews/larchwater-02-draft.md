# Larchwater Basin • second edition

Independent VIS-01 rescore by Codex, 28 December 2026 UTC. I followed the trail from Alderford to Kestrel Tor as a walker learning to read contours. This review concerns [the second proof](../../runs/guide-3a3p61_0/proof/manifest.json) only.

**Provisional score of 16/18, mean 1.78.** The score clears the proposed numerical threshold and improves on the [first edition’s 13/18](larchwater-01.md). Two details still need revision. The owner has yet to review the result. VIS-01 remains unverified.

## Remaining work

1. **Reserve space for the 6 km tag.** On the [west sheet](../../runs/guide-3a3p61_0/proof/print/page-04.png), the green tag cuts into the last zero of the brown 600 m contour label. At 300 dpi, inspect the area starting 1,260 pixels from the left and 1,270 from the top, 400 × 405 pixels. Shift or omit that contour label and include the tag footprint in label placement. Keep the matching arrows and route geometry.
2. **Keep stop 2 attached to the north shore.** At 390 px the West Narrows name lands beyond the south shore by the road, diagonally below the correct badge. At 320 px the name sits immediately beside the badge. Prefer the closer position where possible or draw a short leader when a name must cross the water. In the web notes, introduce the sheet-change instruction with “In the book” so the reader knows where to look for the inside edge.

## Scores and evidence

| Dimension | Score | Observation |
|---|---|---|
| Visual hierarchy | 2 | The [overview and notes](../../runs/guide-3a3p61_0/notes.jpg) establish the two terminals, then the intermediate stops. The web route now shows that same sequence clearly at phone width. |
| Figure–ground | 2 | The [grayscale spread](../../runs/guide-3a3p61_0/gray.jpg) preserves the contrast between the dark-centered trail and light-centered roads. The 1 km mark clarifies where the paths diverge. |
| Legibility and placement | 1 | Wren Creek and Sable Road now have separate label positions, and the phone selection ring clears Alderford. The clipped contour figure and displaced stop 2 name remain. |
| Selection and generalization | 2 | The narrow view leaves out minor roads and fine contours. Relief, water and the main valley road give enough context to trace the bends. |
| Symbols and legend | 2 | [Page 7](../../runs/guide-3a3p61_0/profile.jpg) explains the numbered village and summit, gives Mica Landing as the open-circle example and matches the new distance and sheet-change symbols. |
| Typography, layout and marginalia | 2 | Page 6 now labels the 13.4 km endpoint. Its dashed 6 km rule is distinct from the four stop lines. The final 1.4 km has a separate annotation and a matching 12 km mark on page 5. |
| Terrain contrast | 2 | Page 5 keeps the tight contours above the switchbacks visible. Page 6 connects them to about 490 m of net rise, giving readers a concrete test of slope interpretation. |
| Edge matching | 2 | In the [spread](../../runs/guide-3a3p61_0/spread.jpg) the trail meets both edges at the same height with consistent weight. The paired arrows and profile rule make it easier to resume on the east sheet. |
| Accessibility and audience fit | 1 | Numbered stops and keyboard instructions improve the experience. The continuous web map still tells a reader to find an inside page edge. Distinguish book directions from web directions. |

## Conditions and provenance

I used pdfinfo and pdftotext on the eight-page [PDF](../../runs/guide-3a3p61_0/proof/print/guide.pdf), rendered pages 2–7 at 135 dpi with pdftoppm and checked the page 4 overlap at 300 dpi. Trim is 6 × 9 inches. I inspected the supplied grayscale spread and color browser captures. The [320 px view](../../runs/draft-views/b/view-narrow.png) is a supporting draft. Its HTML has different secondary label anchors from the proof. Physical printing and binding, color-vision simulation, live keyboard and assistive technology, and QGIS reopening remain outside this screen review.

MapSpec 0.1, ADR-009. Print job `e1c25a049bae44eea34ac9c77a619db3`, web job `265428dd927a4927b0f66c10adb3ac18`. SHA-256 values verified with shasum follow.

| File | SHA-256 |
|---|---|
| guide.pdf | `a8e01de194fcc72d1142c07a88efb291a1e7d960870ac95ef2259d1b19607855` |
| web/index.html | `7df6c694f12aa624a49fbc6e81c680320dca1624bcb9855803d1a7572edf4f23` |
| proof/manifest.json | `8fd36a1c26417ddb68bdecb19b5b5d6cb33de9f27b9f6afad015d5656f07d76a` |

Only this critique was added. The integration lead owns follow-up and should review any new rendering separately.
