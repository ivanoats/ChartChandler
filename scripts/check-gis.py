"""Verify independent reader interoperability for a local geographic proof copy."""
import sys
from pathlib import Path

import geopandas as gpd
import pyogrio

root = Path(sys.argv[1])
data = gpd.read_file(root / "web/data.geojson", engine="pyogrio").set_index("id")
print(f"GeoPandas {gpd.__version__}, pyogrio {pyogrio.__version__}, GDAL {pyogrio.__gdal_version__}")
if data.crs.to_epsg() != 4326 or set(data.index) != {"route", "route-start", "route-end"}:
    raise ValueError("Unexpected web geometry")
for side in (".", "left", "right"):
    for layer, ids in (("route", ["route"]), ("points", ["route-start", "route-end"])):
        frame = gpd.read_file(root / "print" / side / "map.gpkg", layer=layer, engine="pyogrio").set_index("id")
        if frame.crs.to_epsg() != 3395 or sorted(frame.index) != sorted(ids):
            raise ValueError("Unexpected project layer")
        expected = data.loc[ids].to_crs(frame.crs)
        if not frame.loc[ids].geometry.geom_equals_exact(expected.geometry, tolerance=0.001).all():
            raise ValueError("Coordinate mismatch")
        print(side, layer, len(ids), "features match within 1 mm")
