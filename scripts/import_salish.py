"""Prepare the public San Juan subset from two already downloaded Census archives.

With the locked factory environment and GDAL on PATH, run
python scripts/import_salish.py EDGES.zip AREAWATER.zip NEW_DIRECTORY
and compare the resulting files with fixtures/public/. No network access required.
"""
import argparse
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from pyproj import CRS, Transformer
import shapely as geo

from chart_chandler.contracts import canonical, digest_bytes
from chart_chandler.data.salish import CREDIT, LICENSE, TERMINALS, TRADEMARK, WARNING, validate_collection

EDGES = "515d152f549013c41da4896098a41381aecfa2021023fd68c5ce9ec7d1cf0fea"
WATER = "324ca5ce27b295066aaf9b922b0eb597b1ddaf10b5d039fd2f2e32d29908a09a"
ENDPOINTS = {
    "friday-harbor": (-123.014296, 48.536102),
    "orcas": (-122.943784, 48.597588),
    "shaw": (-122.929813, 48.584425),
    "lopez": (-122.882907, 48.571179),
}
CENTER = (-122.946, 48.565)
SOURCE = "https://www2.census.gov/geo/tiger/TIGER2025/"


def read(path, pin, layer, field, code):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        raise ValueError("Expected a bounded local Census archive")
    with path.open("rb") as stream:
        raw = stream.read(2_000_001)
    if digest_bytes(raw) != pin:
        raise ValueError(f"Unexpected {layer} archive digest")
    stem = "tl_2025_53055_" + layer.lower()
    with TemporaryDirectory() as folder, ZipFile(io.BytesIO(raw)) as source:
        for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
            name = stem + suffix
            (Path(folder) / name).write_bytes(source.read(name))
        if not CRS.from_wkt(source.read(stem + ".prj").decode()).equals(CRS.from_epsg(4269), ignore_axis_order=True):
            raise ValueError("Expected NAD83 in both original layers")
        result = subprocess.run(["ogr2ogr", "-f", "GeoJSON", "-where", f"MTFCC = '{code}'",
                                 "-select", field, "/vsistdout/", stem + ".shp"],
                                cwd=folder, stdout=subprocess.PIPE, check=True, timeout=60)
    records = {}
    for feature in json.loads(result.stdout)["features"]:
        key = feature["properties"][field]
        g = geo.from_geojson(json.dumps(feature["geometry"]))
        if not key or key in records or not g.is_valid or g.is_empty or g.has_z or g.has_m:
            raise ValueError("Invalid Census geometry or identifier")
        records[key] = g
    return records, dict(layer=layer, url=SOURCE + layer + "/" + stem + ".zip", sha256=pin,
                         metadata=stem + ".shp.iso.xml", mtfcc=code, records=len(records))


def feature(key, g):
    # EPSG:1188 (NAD83 to WGS 84 (1)) is the zero-offset operation in this area.
    operation = Transformer.from_pipeline("urn:ogc:def:coordinateOperation:EPSG::1188")
    wgs84 = geo.transform(g, operation.transform, interleaved=False)
    properties = dict(kind="terminal", name=TERMINALS[key]) if key in TERMINALS else dict(kind=key)
    return dict(type="Feature", id=key, properties=properties, geometry=json.loads(geo.to_geojson(wgs84)))


def prepare(edges, water):
    routes, line_record = read(edges, EDGES, "EDGES", "TLID", "L4165")
    sea, area_record = read(water, WATER, "AREAWATER", "HYDROID", "H2051")
    project = Transformer.from_crs(4269, 26910, always_xy=True)
    inverse = Transformer.from_crs(26910, 4269, always_xy=True)
    x, y = project.transform(*CENTER)
    frame = geo.box(x-9525, y-5715, x+9525, y+5715)
    # Keep whole inter-island branches. Clipping mainland and international
    # branches instead would introduce two false endpoints at the frame.
    branches = geo.line_merge(geo.MultiLineString(list(routes.values())))
    network = geo.MultiLineString([line for line in branches.geoms
                                   if frame.covers(geo.transform(line, project.transform, interleaved=False))])
    line_record["selected_tlids"] = sorted(i for i, g in routes.items() if network.covers(g))
    if len(line_record["selected_tlids"]) != 29:
        raise ValueError("Unexpected inter-island topology")
    ocean = geo.transform(geo.union_all(list(sea.values())), project.transform, interleaved=False)
    land = frame.buffer(100, join_style="mitre").difference(ocean)
    geographic = geo.transform(land, inverse.transform, interleaved=False)
    land = geo.orient_polygons(geo.normalize(geo.set_precision(geographic, 1e-9, mode="pointwise")))
    features = [feature("land", land), feature("crossing", geo.normalize(network))]
    features.extend(feature(key, geo.Point(coords)) for key, coords in ENDPOINTS.items())
    collection = dict(type="FeatureCollection", features=features)
    validate_collection(collection)
    data = canonical(collection) + b"\n"
    provenance = dict(
        version="san-juan-1", publisher="U.S. Census Bureau", vintage=2025,
        county_fips="53055", retrieved="2026-12-31", archives=[line_record, area_record],
        license=LICENSE, credit=CREDIT, trademark=TRADEMARK, warning=WARNING,
        rights="https://www2.census.gov/geo/pdfs/maps-data/data/tiger/tgrshp2025/TGRSHP2025_TechDoc.pdf#page=12",
        source_crs="EPSG:4269", projected_crs="EPSG:26910", center_lon_lat=CENTER,
        data_sha256=digest_bytes(data), format="RFC 7946 GeoJSON, longitude and latitude",
        processing=[
            "Join L4165 edges at degree-two nodes. Keep complete branches inside the 19050 by 11430 m frame.",
            "Use degree-one endpoints as orientation markers. Terminal names are editorial labels.",
            "Subtract dissolved H2051 salt water from the frame with a 100 m margin. Inland water is omitted.",
            "Return land to NAD83 and round to nine decimal places. Use EPSG:1188 for WGS 84 output.",
        ],
        limitations="Statistical reference geometry only. Positions are approximate. No service or dock accuracy claim.",
    )
    return data, (json.dumps(provenance, ensure_ascii=False, indent=2) + "\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("edges", "water", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    data, provenance = prepare(args.edges, args.water)
    args.output.mkdir()
    for name, content in (("san-juan.geojson", data), ("san-juan.provenance.json", provenance)):
        with (args.output / name).open("xb") as stream:
            stream.write(content)
        print(name, digest_bytes(content))


if __name__ == "__main__":
    main()
