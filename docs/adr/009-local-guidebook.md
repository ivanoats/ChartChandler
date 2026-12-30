# ADR-009 · Local field guide proofs

2026-12-27 · Implemented for synthetic evaluation

## Context

A guidebook has an ordered route, numbered places, an elevation profile, an overview and two adjacent sheets. The same route must also support interactive exploration. The original Larchwater study used a fictional engineering grid with metres and no position on Earth. Assigning an EPSG location would invent geographic information.

## Decision

Keep the existing MapSpec 0.1 and separate print and web drafts. Pin one archive containing a GeoPackage, a 10 m DEM, a relief background and the editorial brief. Bind its digest and rights to both drafts. The source adapter opens a fixed local file with the existing no-link policy and checks its digest before reading four named members. Only the two registered guide drafts can use this source.

Each design stage derives a guide plan. This records the sheet frames, match distance, ordered stops, heights, profile, totals and editorial text. Print and web independently render from the same inputs. The evaluator compares the plans, reference rasters, sheet crossings and actual output after clean and interrupted builds.

Use native QGIS Python, GDAL and Qt for cartographic plates and a QGIS project with relative data links. Use PyMuPDF in a separate factory Python process for reader-order pagination, embedded type, vector illustrations and the 300 dpi proofs. The parent worker monitors the child during compression so lease renewal, cancellation and the deadline stay active.

Use the offline local-grid viewer only for this class of fictional guide. A north-up image transform ties the profile, markers, sheet windows and scale bar to metres. ADR-004 still governs the WGS84 MapLibre example. The guide viewer needs neither a geographic projection nor a local server.

## Consequences

This is a reusable template for a single west-to-east crossing, two sheets and four ordered stops. It requires a prepared terrain grid, matching source layers and page-fitting text. The web plate has a fixed label density. Its symbols magnify with the image. The editable GIS geometry and layouts preserve the source, while label placement and book typography live in the rendering code.

Test decisions live in a fresh ledger. The comparison produces a proof with owner review outstanding. It confers no publication rights, production acceptance or permission to ingest another dataset. A new source requires its own review, input controls and independent observations. Revisit the template before supporting arbitrary sheet counts or geographic web delivery.
