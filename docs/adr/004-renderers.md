# ADR-004: multiple cartographic adapters
Date 2026-12-27 | Provisional
Context: medium follows user intent; interactive tiles cannot stand in for print layout or full GIS.
Decision: PyQGIS standalone print layout/export + editable QGZ/GPKG [R13,R14]; separate process. MapLibre GL JS + GeoJSON for web, PMTiles protocol for tiled outputs [R15]; optional Tippecanoe after scale evidence. GDAL/OGR, pyproj and Shapely/GeoPandas prepare authoritative vectors/rasters. OpenLayers alternative for richer GIS editing or non-WebMercator needs. Native browser map is preview only; no screenshot as print master. PDF/PNG output may require PDF box/font postprocessing with independent verification.
Consequences: shared semantic design intent but renderer-specific layouts; style crosswalk and edge matching tested, no promise of pixel equality. S4 tests macOS ARM64 QGIS, headless rendering, fonts, trim/bleed; S5 proves portable offline web map with georeferenced fictional data, not local metre grid.
