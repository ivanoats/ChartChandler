---
name: cartographic-terrain
description: Design or check ChartChandler relief, hillshade, contours and trail profiles. Use for slope interpretation, terrain contrast, ascent, route distance and responsive vertical exaggeration.
metadata:
  version: "1.0.0"
---

# Make terrain readable

Identify the question first. A walker locating the final climb needs measurable height and distance. An atlas reader locating a divide may benefit more from continuous shaded relief. State what the available evidence supports before describing slopes.

## Read the land

- For a synthetic map, check horizontal and vertical units, coordinate system, elevation source, sampling interval, resolution and missing cells. Report unknowns. Keep the fictional Larchwater grid local. A decorative lake tint conveys no depth.
- Select a contour interval that separates lines at delivery size. Give index contours distinct weight and legible elevations. Check continuity and index values across sheets. Where a stream cuts a valley, compare upstream-pointing contour bends with the drainage direction and nearby elevations. Closer contours indicate steeper terrain only at comparable intervals and scales.
- Keep illumination consistent across the spread. Inspect ridges and valleys against elevations for apparent inversion. Check both lit and shadowed slopes in grayscale. Trace the route through switchbacks, stream crossings and the gutter. Reduce distracting texture in a proposed design before obscuring the route with heavier marks.
- In the [Larchwater terrain study](../../../docs/larchwater.md), compare Field survey’s 40 m contours and 200 m index lines with Relief atlas’s tints and oblique shading. The latter omits contours. Neither the three study plates nor their intervals are defaults for other jobs. Where sources lack elevations, withhold quantitative slope claims.

## Verify a profile

Measure the inner plot between axis ticks on the delivered PDF or screen. Use one physical unit for both drawing dimensions and convert both ground spans to metres. Use the displayed axis limits, including padding. Exclude margins and tick labels.

```text
vertical exaggeration = (plot height / elevation span) / (plot width / horizontal distance span)
net rise = end elevation − start elevation
mean grade (%) = 100 × net rise / horizontal distance along the route
```

Use positive, finite dimensions and spans. With missing units, a zero span or an unreadable axis, identify the measurement still needed. A ratio above one stretches height. Below one it compresses height. Near unity, avoid implying meaningful distortion from rounding. For nonlinear axes a single global ratio can mislead.

Distinguish cumulative ascent (sum of positive changes along sampled elevations) from net rise and maximum local grade. Check sampling and smoothing before comparing totals. Use the same route distance for the graph cursor, stop and map marker. Check the keyboard path and accessible caption, including the actual rise and distance. Recheck the ratio after a resize or change in either displayed range.

## Worked example

The [guidebook](../../../docs/guidebook.md) uses planar trail distance and a synthetic 10 m elevation grid. At 390 px viewport width the plot measures 275 × 72 px across 13,431.83 m and 0–1,500 m elevation. The ratio is (72 / 1,500) ÷ (275 / 13,431.83) ≈ 2.34. A caption of 2.3× exaggeration fits. From 12 km to the endpoint the trail rises from 651.57 m to 1,141.42 m, about 490 m in 1.43 km. Stretching the drawing leaves that rise unchanged.

If an existing local guide proof and browser prerequisites are available, run this from the repository root with GUIDE set to the generated guide directory.

```sh
node tests/renderers/web/guide.mjs "$GUIDE/proof/web/index.html"
```

Report the artifact, page or viewport, measured axes, calculation, expected caption and any remaining uncertainty. Separate prior [profile measurements](../../../docs/reviews/larchwater-02-profile.md) from checks you ran. Use only local synthetic material. No model calls, downloads, owner verdicts or publication. Propose a fresh draft for styling, terrain, profile or framing changes. Leave approved proofs untouched.

## Practice

The same profile fills 1,372 × 75 px on a wide display with both axis ranges unchanged. A reviewer calls it steeper because the summit is high. Recalculate from the plot. Expect roughly 0.49× compression, a shallower apparent slope and the same endpoint rise. A retained 2.3× caption would be stale.
