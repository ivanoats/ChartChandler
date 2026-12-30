# Larchwater Basin • interactive elevation profile

Independent VIS-01 review by Codex, 28 December 2026 UTC. The reader is a walker learning to interpret terrain. I checked whether someone comparing the graph with the contours could identify the final climb and understand why it looks different on different screens.

**Provisional 18/18, mean 2.00.** Accessibility and audience fit improves from 1 to 2. The other eight scores stand. The [previous review](larchwater-02.md) identified one gap in the web guide. The caption now explains the apparent slope and quantifies the climb. This clears the proposed visual threshold. Owner approval remains separate, VIS-01 remains unverified and the [proof manifest](../../runs/guide-hjy5tz6d/proof/manifest.json) still records acceptance as false.

## Accuracy across screen sizes

I divided the vertical pixels per kilometre by the horizontal pixels per kilometre, using the visible graph axes and the model’s 13.43183 km distance. All six captions agree at their displayed precision. The [underlying profile](../../runs/guide-hjy5tz6d/proof/web/guide.json) rises from 651.57 m at 12 km to 1,141.42 m at the summit. The net rise of 489.85 m over 1.43183 km supports “about 490 m in 1.4 km.”

| View width | Plot width × height in pixels | Vertical range | Calculated ratio | Caption |
|---|---|---|---|---|
| [320](../../runs/guide-hjy5tz6d/view-320.png) | 205 × 72 | 0–1,500 m | 3.145 | [3.1× exaggeration](../../runs/guide-hjy5tz6d/profile-320.png) |
| [390](../../runs/guide-hjy5tz6d/view-390.png) | 275 × 72 | 0–1,500 m | 2.344 | [2.3× exaggeration](../../runs/guide-hjy5tz6d/profile-390.png) |
| [1024](../../runs/guide-hjy5tz6d/view-1024.png) | 584 × 90 | 200–1,200 m | 2.070 | [2.1× exaggeration](../../runs/guide-hjy5tz6d/profile-1024.png) |
| [1280](../../runs/guide-hjy5tz6d/view-1280.png) | 786 × 89 | 200–1,200 m | 1.521 | [1.5× exaggeration](../../runs/guide-hjy5tz6d/profile-1280.png) |
| [1360](../../runs/guide-hjy5tz6d/view-1360.png) | 841 × 111 | 200–1,200 m | 1.773 | [1.8× exaggeration](../../runs/guide-hjy5tz6d/profile-1360.png) |
| [1920 × 640](../../runs/guide-hjy5tz6d/view-1920.png) | 1,372 × 75 | 0–1,500 m | 0.489 | [Compression to 0.5×](../../runs/guide-hjy5tz6d/profile-1920.png) |

The [additional 768 px capture](../../runs/guide-hjy5tz6d/map-profile-768.png) accurately reports 0.99×. At that small difference, “Height and distance use nearly the same scale” would be more helpful to a beginner. This is an optional wording refinement.

## VIS-01 observations

| Dimension | Score | Evidence |
|---|---|---|
| Visual hierarchy | 2 | The route and numbered stops still lead. The bold scale explanation sits immediately below the graph. |
| Figure–ground | 2 | The dark profile line remains visible against its pale fill. The [grayscale spread](../../runs/guide-hjy5tz6d/gray.jpg) preserves the trail casing. |
| Legibility and placement | 2 | At 320 px the caption wraps to three lines without clipping. At 1024 px the scale bar sits above Alderford, leaving the first stop clear. |
| Selection and generalization | 2 | Narrow widths reduce horizontal tick density and preserve the end distance. The last climb gives readers a concrete comparison even where the 12 km tick is omitted. |
| Symbols and legend | 2 | The [selected summit](../../runs/guide-hjy5tz6d/map-stop.png) matches the graph endpoint, waypoint 4 and the 1,141 m readout. |
| Typography, layout and marginalia | 2 | The distance readout, caption, keyboard help and full-map link remain distinct. At 1280 px the link wraps alone but remains legible. No controls overlap the profile. |
| Terrain contrast | 2 | The caption links the last climb to the tight contours below Kestrel Tor. At 1920 × 640 it correctly explains why the graph looks gentler. |
| Edge matching | 2 | The unchanged [facing sheets](../../runs/guide-hjy5tz6d/spread.jpg) retain the 6 km handoff and the matching [print profile](../../runs/guide-hjy5tz6d/profile.jpg). |
| Accessibility and audience fit | 2 | The text gives both the direction of distortion and a real distance and height comparison. The range input references the caption and keyboard help through `aria-describedby`. |

## Evidence and limits

I compared all six full-page captures and six profile details with the previews using cmp. All twelve matched byte for byte. The rebuilt [web guide](../../runs/guide-hjy5tz6d/proof/web/index.html) and its three map images also matched the preview files. All eight page PNGs matched the prior print set, and both PDFs produced identical 96 dpi raster output with pdftoppm. The [web evaluator](../../runs/guide-hjy5tz6d/proof/web-evaluation.json) reports passing Chromium keyboard probes. I inspected the markup and screenshots. I did not independently exercise a screen reader, keyboard, live resizing, color-vision simulation, physical device or printed binding.

MapSpec 0.1 and ADR-009 apply. Clean jobs are `2756161930f543c7a62cffe0cabd0e22` for print and `4819c37c6a1d413392837a121b63cf69` for web. I verified SHA-256 values with shasum.

| Artifact | SHA-256 |
|---|---|
| guide.pdf | `ae1b128d56db9c14e9c74fa66d272d1bd90873fe23ac10e32b75a89921b67350` |
| web/index.html | `c0c3bc6317ccf652ac5d092c9614e8d98b2b0cf6940b2c01312b74ecc6da9f85` |
| proof/manifest.json | `c376c1415ce35c2734ca7fd5320820067e2556cea0369802357fb9b9fbff8720` |

Only this review record was added. The integration lead can present the candidate for owner review.
