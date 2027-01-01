# ADR-062 · Measure outside maps without a spec

2027-01-01 · Proposed · Implements the measured part of [step 8.1](../implementation-plan.md#81-review-a-map-the-factory-did-not-make) under [ADR-060](060-outside-maps.md)

## Context

The independent checks compare a candidate with an approved spec and known features. An outside map has neither. The factory's own PDF reader also refuses CMYK ink and rotated pages, because a factory sheet never has them. Other people's maps often do.

## Decision

- Keep the review in its own `outside` package with its own record, `outside-map-review-1`. The runner, evaluator and agents never import it, and it imports none of the runner, job or agent code. Tests check both.
- Read PDFs through PDFium, which handles rotation, CMYK and nested drawings. Measure contrast on rendered pixels against the color around the letters, so a halo counts.
- Collect web evidence in one browser script and judge it in Python. Find the ground under each label by hiding all words and comparing the two pictures. This works the same for page text and map labels.
- Find a MapLibre or Mapbox GL map by watching for a property both set while starting. This reaches maps inside a bundled app. It relies on a private name and can stop working in a later version. The review then says it could not read the style.
- List anything unmeasured. Never count it as a pass.
- Report only a person's scores in the rubric. The review agent waits for the results in step 7.6.

## Limits used

| Check | Serious | Moderate |
|---|---|---|
| Printed text | Under 5 pt | Under 6 pt |
| Screen text | Under 9 px | Under 12 px on the page, 11 px on the map |
| Text contrast | Under 3 to 1 | Under 4.5 to 1, or 3 to 1 for large text |
| Image at print size | Under 150 pixels per inch | Under 225 |
| Line width | | Under 0.2 pt |

The contrast limits follow [WCAG 2.2](https://www.w3.org/TR/WCAG22/#contrast-minimum). The others are provisional working limits and have not been tested with readers.

## Consequences

- Planted faults and clean copies, print and web, run in CI on synthetic maps only.
- A hand-drawn web map gets page checks. Its keyboard behavior is listed as unchecked unless it has zoom buttons.
- Comparing a review with a person's review of the same map is still open.
