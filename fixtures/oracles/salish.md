# San Juan County reference controls

A6 recorded `salish.json` before viewing producer code or proofs. Its SHA-256 is
`23fc4ca2b785beaadcdc4e8ea22cc2be932e5d058e003ac0b77643a069b2b7ef`.
The original inputs are the U.S. Census Bureau's 2025 TIGER/Line®
[EDGES](https://www2.census.gov/geo/tiger/TIGER2025/EDGES/tl_2025_53055_edges.zip)
and [AREAWATER](https://www2.census.gov/geo/tiger/TIGER2025/AREAWATER/tl_2025_53055_areawater.zip)
archives. Their ZIP digests are in the controls. TIGER/Line® is a registered
trademark of the U.S. Census Bureau.

## Reproducing the measurements

1. Read the original shapefiles with OGR in EPSG:4269. Select EDGES with
   MTFCC L4165. Merge lines at degree-two nodes. Exclude the external branches
   ending at (−123.246685, 48.631197) and (−122.744479, 48.526026). Keep each
   complete original edge covered by a remaining branch. Preserve all vertices
   by TLID. This yields 29 edges. The four names are editorial labels assigned
   to endpoints. Census geometry does not attest current ferry service.
2. Transform the center (−122.946, 48.565), vertices and endpoints to EPSG:26910
   with longitude first. Subtract the center, divide by 26.45833333333333 metres
   per point (1:75,000), reverse northing to increase downwards, add (360,216),
   and round to four decimals. Coordinates use the map's upper left corner.
3. Union the H2051 saltwater records **before** projecting the boundary.
   Subtract this water from the 720 × 432 point frame and measure the land
   area. Sample both classes on an 18 point grid starting at (9,9), removing
   points within four points of a land boundary or selected edge. The 369
   land and 401 sea probes allow comparisons with rendered pixels independent
   of path order, joins, fonts and antialiasing.
4. Compare decoded print and web marks to these same controls. A majority of
   matching pixels alone cannot establish route alignment. Inspect the
   complete crossing network and terminal coordinates separately.

This tests fidelity to statistical source geometry. It cannot establish
navigability, sailing schedules, dock positions or current operational status.
The evaluator never records a human decision.
