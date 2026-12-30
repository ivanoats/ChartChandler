# Larchwater Basin • first edition

Independent visual critique by Codex, 28 December 2026 UTC. The audience is walkers learning to read topographic maps. I followed the fictional trail from Alderford to Kestrel Tor and tried to locate the hardest part of the climb.

**Revise before owner review.** My provisional VIS-01 score is **13/18, mean 1.44**. Every dimension reaches 1, but the proposed mean threshold is 1.5. VIS-01 remains unverified. No owner sign-off or acceptance is implied.

## Changes in priority order

1. **Make the phone map readable at first glance.** In the [390 × 1316 capture](../../runs/guide-0x65kgkl/map-mobile.png), look at Alderford around (64, 464) and Kestrel Tor near (328, 256). The stop names are only about five pixels high. The ring around 1 cuts into its label. Start with the simpler overview treatment, place the four badges and names at screen size, and reserve space for the active ring. Reveal minor names and contour figures as the reader zooms. Keep the list and profile available. In the [1360 × 900 capture](../../runs/guide-0x65kgkl/map-wide.png), omit partial context labels at the left edge and under the scale and key.
2. **Explain the first turn.** On [page 4](../../runs/guide-0x65kgkl/proof/print/page-04.png), the Sable Road type crosses Wren Creek near (410, 1940), and the trail covers the road south of the bend. At 50 m intervals through the first 700 m, the two centerlines are within 6.1 m of each other, about 0.15 mm on paper. A walker could miss that the two run together. Shift the road and stream names apart and add a short note at stop 1 about turning northeast away from Sable Road beyond the river. Keep both geometries intact.
3. **Teach the climb with one comparison.** On [page 6](../../runs/guide-0x65kgkl/profile.jpg), the last numbered distance is 12. Label the end at 13.4 km and connect the steepening trace to the closely spaced contours below stop 4 on page 5. The model rises from 652 m at 12 km to 1,141 m at the summit, a net rise of about 490 m in just 1.4 km. Distinguish this from the 1,414 m cumulative ascent on page 2. A dashed rule at 6 km could link the profile to the sheet change.
4. **Use the printed marks in the key.** The triangle on [page 7](../../runs/guide-0x65kgkl/profile.jpg) sends readers looking for a symbol absent from the two detail sheets. Use Mica Landing as the open-circle example. Explain that numbered stops take precedence at Alderford and Kestrel Tor. Keep the summit triangle for the wider web geography where Fox Crag uses it.

## VIS-01 observations

| Dimension | Score | Evidence and recommendation |
|---|---|---|
| Visual hierarchy | 2 | The [overview](../../runs/guide-0x65kgkl/notes.jpg) gives the trail first priority. The four numbers lead directly into the facing notes. Keep that order. |
| Figure–ground | 2 | On the [grayscale spread](../../runs/guide-0x65kgkl/gray.jpg) the trail keeps a dark center and pale edge, the reverse of the roads. Preserve this distinction. |
| Legibility and placement | 1 | Phone stop labels shrink, and the road and stream names compete on page 4. See changes 1 and 2. |
| Information selection and generalization | 1 | Page 2 drops the street grid and contours effectively. The phone route view retains even remote summits and minor channels at a scale where the stop names barely resolve. Apply the same reduction there. |
| Symbols and legend | 1 | The trail and contour keys explain the principal marks. The peak example needs a visible referent or a replacement. See change 4. |
| Typography, layout and marginalia | 1 | The facing notes and consistent scales are easy to scan. The profile ends with a unit in place of a terminal distance. See change 3. |
| Terrain contrast | 2 | The quiet relief leaves the tight upper contours visible behind the turns on page 5. Keep this lighter treatment for detail sheets. |
| Edge matching | 2 | The [joined plates](../../runs/guide-0x65kgkl/joined.png) carry route, coast and contours cleanly across the join. On the [spread](../../runs/guide-0x65kgkl/spread.jpg) the trail meets both edges at the same height. Consider paired continuation ticks at that height to ease the jump across the binding. |
| Accessibility and audience fit | 1 | Numbered notes and the grayscale route work well. The phone map makes beginners depend on the list. Add readable badges and a short explanation of how to follow the profile by keyboard. |

## Review conditions and handoff

I examined the supplied color page previews, full-resolution page 4, joined plates, grayscale spread and three web captures including the [summit detail](../../runs/guide-0x65kgkl/map-stop.png). I checked the [PDF](../../runs/guide-0x65kgkl/proof/print/guide.pdf) page boxes and extracted text with pdfinfo and pdftotext. Trim is 6 × 9 inches. I read the profile with jq and sampled the road and trail from the GeoPackage with SQLite and Shapely. This was a screen review. Actual-size paper, binding loss, simulated color deficiencies, live keyboard and assistive technology behavior, and QGIS relocation remain outside this review.

The base is [guide-0x65kgkl](../../runs/guide-0x65kgkl/proof/manifest.json), MapSpec 0.1, field-guide-v1, ADR-009. Clean print job `9870519911994b76ba6ca776f3c9dde7` and clean web job `1563519cbeea4620b5fe74ec6b365510` match the proof files. SHA-256 digests from shasum follow.

| Artifact | SHA-256 |
|---|---|
| guide.pdf | `796008b0e03e691631385311a10f218c44dd1d497465fd315f6db0fddb7b9ede` |
| index.html | `b5afd7fc24da68a27fbc2176a0e6712230b9e787cebf1c4ed66edfacbf1eeef7` |
| web/full.png | `1f870a74975d4716978a514e7dddb61ddfcad19ae5c3f575f1ff77db514de3b0` |
| proof/manifest.json | `1b70568dda36602fa094edde2a09b634797b6ae28c6b491abdbfb55f8b565eaa` |

Only this critique was added. The integration lead can route the revisions to the print and web owners. Review a fresh proof separately before any owner decision.
