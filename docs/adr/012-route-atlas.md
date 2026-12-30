# ADR-012 · Plan route atlases from registered geographic sources

2026-12-28 · Synthetic implementation

## Context

The Larchwater template uses a local grid, a fixed pair of sheets and four stops. A reusable planning test needs distinct route lengths and different waypoint densities, independent of the approved Larchwater candidates. Source acquisition remains subject to the existing owner decision.

## Decision

Use one MapSpec 0.1 draft per medium, built from a pinned WGS84 GeoJSON feature collection, a style profile and reviewed format limits. Use unique feature IDs and explicitly require every feature. Derive the geographic extent from the source. Project into one UTM zone and hemisphere. Fit the route to one through six north-up sheets from west to east. Start at 1:20,000 and choose the first scale that accommodates the full route. Overlap one fifth of the frame width. Include stops inset by at least eight percent along each axis. Reject plans with any unassigned stop.

Share the projected geometry and frames across vector print and offline SVG. Keep editable WGS84 GeoJSON with each candidate. This atlas requests PDF and PNG for print. The QGIS project and terrain-based elevation profile remain available in the separate field guide workflow.

## Boundaries

Copper Vale and Juniper Wash are entirely fictional. The registry and the independent evaluator each pin their inputs. Changing color, scope, data or intended medium requires a new draft. Only a permitted placement change under ADR-011 can reuse approval. Local operator review and approval stay separate from test decisions. Oblique or irregular atlas grids, arbitrary file imports and real geography remain outside this test.
