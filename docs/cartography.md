# Cartographic design

Start with one sentence about what a reader needs to see or decide. Then name the first thing they should notice, the second thing, and the background they need for orientation. For example, “Trace the route from start to end, then locate the two stops.” If the most prominent mark answers a different question, change the design.

## From brief to map

| Decision | Design practice | Review at the intended size |
|---|---|---|
| Selection and generalization | Retain essential features. Select, simplify, aggregate or displace context according to scale. Record tolerances in ground units. | Follow the route through junctions and sheet edges. Check that simplification preserved connectivity, crossings, relative position and meaningful bends. |
| Projection and framing | Choose a projection for the property that matters, such as area, distance or direction. Give the subject room without losing nearby reference features. | Check distortion across the extent. Measure the scale bar. Identify variable scale where appropriate. Include an inset or north arrow only when it resolves an orientation problem. |
| Visual hierarchy and figure–ground | Establish foreground, supporting features and ground through lightness, line weight, edge contrast and spacing. Use a casing where the route crosses a busy background. | Squint at the whole map. The focal feature should be continuous and distinct. Inspect again in grayscale. Keep shaded relief quiet enough that it cannot be mistaken for a data layer. |
| Visual variables | Use hue or shape for categories, ordered lightness for magnitude, and proportional area for amounts. Reserve diverging palettes for a meaningful midpoint. | Check legend order, units, class breaks, missing values and outliers. Distinguish zero from no data. Give critical distinctions a second cue such as shape or dash pattern. |
| Typography and placement | Rank labels by importance. Offset point labels consistently, follow gentle curves for line labels and use measured tracking for areas. Prefer clear space over heavy halos. | Read the smallest required label. Look for collisions, ambiguous associations, upside-down text, clipped ascenders and duplicate names at seams. Test long names and diacritics. |
| Composition and marginalia | Balance map, title, legend, scale, sources and supporting text with intentional negative space. Match legend symbols to the map. | Check the actual trim, gutter and binding on facing pages. On small screens, keep controls clear of critical features. Verify attribution, date, limitations and relevant uncertainty. |
| Elevation profiles | Compare the plotted length of a metre vertically with a metre horizontally. Explain how stretching or compressing height changes apparent slope. Pair that explanation with a measured rise over a stated distance. | Resize the plot and check both axes against the caption. Verify the rise from the two endpoint samples and distinguish it from cumulative ascent. Make the caption available to keyboard and screen reader users. |

## Style as a reusable decision

A style profile records the audience, delivery conditions, type hierarchy, palette, stroke widths, symbol vocabulary, label priorities and scale ranges. Record why each choice helps the task. Separate a preferred look from rules that preserve geographic meaning. A personal preference for muted colors can apply to the ground while the route still needs strong contrast.

Consider three treatments for the same fictional route.

- **Field reference** uses a dark, cased line, open ground, distinct terminal symbols and direct labels. Prioritize quick tracing and photocopy legibility.
- **Explanatory graphic** reduces context, places labels next to their subjects and reserves space for a short takeaway. Avoid implying a geographic scale if the geometry is schematic.
- **Exploration** keeps the route visible across zooms and reveals secondary labels progressively. Provide a keyboard-operable stop list and a way to restore the full extent.

These are design directions. The implemented adapters support a subset. A reference map may inform broad traits such as low chroma or restrained type. Record its provenance and permissions. Do not copy artwork, proprietary symbols or unlicensed fonts.

## The same intent in two media

A printed spread needs a common scale and matching intersections at the neatline. Keep shared features and line weights consistent across both sheets. Move labels away from the binding without moving the feature. A web view can change scale and label density as the reader zooms. Its legend and accessible text should still identify the same features and relationships. Compare identities and coordinates before judging stylistic similarity.

The planar grid tests physical layout and seams. A separate pair, Meridian Reach, uses one invented WGS84 source for both media. The evaluator projects the web vertices, checks them against the printed project’s GeoPackage and compares their crossing with the two PDF neatlines.

## Compare a more complex landscape

The [Larchwater Basin study](larchwater.md) holds geography constant while changing color, type, symbol hierarchy, generalization and relief. Try tracing the route, finding a valley divide and identifying the road crossing at Alderford. Record which style helps with each task.

## Review record

For each candidate, retain the purpose and audience, viewing conditions, prioritized layer list, omissions and reasons, scale and projection choices, style profile and alternatives, and the evidence behind each review score. Include a marked-up detail where a change is needed. Review a print proof at actual size and a web map at narrow and wide widths, with keyboard, grayscale and color-vision checks. Record what a reader could misunderstand and the smallest change that would fix it.

Use the [quality rubric](quality.md) for scores and the [independent review protocol](../tests/acceptance/review.md) for evidence. A score cannot waive a missing feature, unverified source permission or incorrect scale. The owner decides visual suitability for a benchmark.

## Review the guidebook

Use the [Larchwater guidebook](guidebook.md) to compare a reduced overview, two facing survey sheets and a continuous web view. At actual size, follow the turn near Sable Road and trace the route through the binding. Then compare the spacing of the contours near Kestrel Tor with the climb on the elevation profile. Check the grayscale spread for any place where the secondary roads could be mistaken for the trail.
