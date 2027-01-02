# ADR-071 · Read each map library in its own way

2027-01-02 · Proposed · Extends [ADR-062](062-measured-map-review.md)

## Context

The owner asked for the review to cover Mapbox, MapLibre, OpenLayers and Google Maps. Until now it read only MapLibre and Mapbox GL styles. The other two got page checks, so most of the map went unchecked.

The four libraries share no interface. MapLibre and Mapbox GL keep the style as data. OpenLayers keeps it as functions and decides while drawing which labels fit. Google does not publish how it draws its map, and its [terms](https://cloud.google.com/maps-platform/terms) say not to extract or store its map content.

## Decision

- Keep everything that depends on a library in `libraries.mjs`. The rest of the capture asks the same few questions of any map.
- **MapLibre and Mapbox GL.** Read the style as before. List an imported base map, such as Mapbox Standard, as unchecked, because Mapbox names none of its layers. Skip color comparison when the style has lights, which change the colors it names.
- **OpenLayers.** Record each piece of text as the map draws it. A label that OpenLayers left out is then never reported, and its size, color, halo and position are the drawn ones. Read line, point and area colors from the style of each feature in view. List pictures, tiles, heat maps, patterns and WebGL layers as unchecked.
- **Google Maps.** Use its public interface for the zoom level and for lines and areas the page added. Check marker labels, credit and keyboard access on the page. Never read names or colors from Google's own map, and list it as unchecked. Leave Google's buttons and credit out of the text checks, since a page may not restyle them.
- Let one POST request through: Google's `GetViewportInfo`, which asks which map pictures cover the view. Without it the map is a gray box. Every other request that sends data is still held back.

## Consequences

- Finding a map still relies on one private name in each library. If a name changes, the review falls back to page checks and says so.
- OpenLayers versions that draw each label as a small picture get their labels listed as unchecked.
- CI uses the real MapLibre and OpenLayers libraries, and a stand-in for Google. Checks against the real Google and Mapbox libraries are by hand, because they need a network, an account or a license that CI does not have.
- A report on a Google map holds pictures of it on the reviewer's computer. Google's terms do not mention screenshots. The [guide](../map-review.md#google-maps) says to delete the report after use.
