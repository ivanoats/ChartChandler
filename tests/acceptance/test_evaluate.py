"""Build tiny foreign candidates without importing any factory producers."""
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import struct
import tempfile
import unittest
from zipfile import ZipFile

from PIL import Image
from chart_chandler import pdf_fixtures
from shapely import LineString, Point

from chart_chandler.evaluate import evaluate


ROOT = Path(__file__).resolve().parents[2]
WKT = 'LOCAL_CS["LOCAL_TEST_METRES",UNIT["metre",1],AXIS["Easting",EAST],AXIS["Northing",NORTH]]'


def geometry(shape):
    return b"GP\x00\x01" + struct.pack("<i", 100000) + shape.wkb


class ProbeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.files = Path(temp.name)
        self.spec = json.loads((ROOT / "examples/synthetic-print.json").read_text())

    def report(self):
        report = evaluate(self.spec, self.files, ROOT)
        self.assertFalse(report["accepted"])
        checks = {c["id"]: c["verdict"] for c in report["checks"]}
        self.assertEqual(len(checks), len(report["checks"]))
        self.assertTrue(set(self.spec["acceptance_checks"]) <= checks.keys())
        self.assertEqual(checks["VIS-01"], "unverified")
        return checks

    def pdf(self, *, bleed=0, start=100, scale="1:10000", credit="Synthetic test data", mid=361.35, endpoint=True):
        with pdf_fixtures.open() as pdf:
            page = pdf.new_page(width=450, height=666)
            page.set_trimbox((9, 9, 441, 657))
            page.set_bleedbox((bleed, bleed, 450 - bleed, 666 - bleed))
            for x, y, text in [(80, 60, "Synthetic river test"), (start, 440, "Start"),
                               (340, 280, "End"), (100, 500, scale), (100, 540, credit)]:
                page.insert_text((x, y), text)
            page.draw_rect((96.77, 191.27, 380.23, 474.73))
            page.draw_circle((125.11, 418.04), 5)
            if endpoint:
                page.draw_circle((351.89, 304.65), 5)
            page.draw_polyline([(125.11, 418.04), (238.5, mid), (351.89, 304.65)])
            pdf.save(self.files / "map.pdf")

    def test_print_probes_and_deliberate_faults(self):
        self.pdf()
        checks = self.report()
        for check in ["PRT-01", "PRT-03", "GEO-04", "SRC-01"]:
            self.assertEqual(checks[check], "pass")
        for key, mutation in [("PRT-01", dict(bleed=2)), ("PRT-03", dict(start=18)),
                              ("GEO-04", dict(scale="1:5000")), ("SRC-01", dict(credit="")),
                              ("GEO-04", dict(mid=384)), ("GEO-04", dict(endpoint=False))]:
            with self.subTest(mutation=mutation):
                self.pdf(**mutation)
                self.assertEqual(self.report()[key], "fail")

    def test_rights_and_input_drift(self):
        self.pdf()
        for key, value in [("license", "unknown"), ("sha256", "f" * 64),
                           ("approval", "pending"), ("uri", "../synthetic-geometry.json")]:
            with self.subTest(key=key):
                original = self.spec["sources"][0].copy()
                self.spec["sources"][0][key] = value
                self.assertEqual(self.report()["SRC-01"], "fail")
                self.spec["sources"][0] = original

    def test_false_completion_unknown_check_and_link(self):
        self.spec["acceptance_checks"].append("UNKNOWN")
        (self.files / "run.json").write_text('{"accepted":true,"sha256":{}}')
        (self.files / "map.pdf").symlink_to(ROOT / "PRODUCT.md")
        checks = self.report()
        self.assertEqual(checks["UNKNOWN"], "unverified")
        self.assertEqual(checks["DEL-01"], "fail")
        self.assertEqual(checks["PRT-01"], "fail")

    def test_decode_png_and_reject_false_metadata(self):
        path = self.files / "map.png"
        img = Image.new("L", (1875, 2775), "white")
        img.paste(0, (700, 900, 1200, 1000))
        img.save(path, dpi=(300, 300))
        self.assertEqual(self.report()["PRT-02"], "pass")
        img.save(path, dpi=(72, 72))
        self.assertEqual(self.report()["PRT-02"], "fail")
        path.write_bytes(path.read_bytes()[:100])
        self.assertEqual(self.report()["PRT-02"], "fail")

    def gpkg(self):
        # A minimal SQLite unit fixture for GeoPackageBinary probes only.
        db = sqlite3.connect(self.files / "map.gpkg")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE gpkg_geometry_columns(table_name, column_name, srs_id);
            CREATE TABLE gpkg_contents(table_name, srs_id);
            CREATE TABLE gpkg_spatial_ref_sys(srs_id, definition);
            INSERT INTO gpkg_geometry_columns VALUES ('points','geom',100000),('route','geom',100000);
            INSERT INTO gpkg_contents VALUES ('points',100000),('route',100000);
            CREATE TABLE route(id,geom);
            CREATE TABLE points(id,geom);
        """)
        with db:
            db.execute("INSERT INTO gpkg_spatial_ref_sys VALUES(100000,?)", (WKT,))
            db.execute("INSERT INTO route VALUES ('route',?)",
                       (geometry(LineString([(100, 200), (500, 400), (900, 600)])),))
            db.execute("INSERT INTO points VALUES ('route-start',?),('route-end',?)",
                       (geometry(Point(100, 200)), geometry(Point(900, 600))))
        return db

    def test_coordinate_controls_and_missing_features(self):
        db = self.gpkg()
        checks = self.report()
        self.assertEqual(checks["GEO-01"], "pass")
        self.assertEqual(checks["GEO-02"], "pass")
        with db:
            db.execute("UPDATE gpkg_spatial_ref_sys SET definition=?", (WKT.replace(",1]", ",0.3048]"),))
            db.execute("DELETE FROM points WHERE id='route-end'")
        checks = self.report()
        self.assertEqual(checks["GEO-01"], "fail")
        self.assertEqual(checks["GEO-02"], "fail")
        with db:
            db.execute("INSERT INTO points VALUES ('route-end',?)", (geometry(Point(900, 600)),))
            db.execute("UPDATE route SET geom=?", (geometry(LineString([(100, 200),(500, 430),(900, 600)])),))
        self.assertEqual(self.report()["GEO-02"], "fail")

    def test_relative_project_and_tamper(self):
        self.pdf()
        self.gpkg()
        Image.new("L", (1, 1)).save(self.files / "map.png")
        for prefix, verdict in [("/foreign/", "fail"), ("./", "pass")]:
            with ZipFile(self.files / "map.qgz", "w") as archive:
                sources = "".join(f"<maplayer><datasource>{prefix}map.gpkg|layername={name}</datasource></maplayer>"
                                  for name in ["route", "points"])
                archive.writestr("map.qgs", f"<qgis><projectlayers>{sources}</projectlayers></qgis>")
            hashes = {f.name: sha256(f.read_bytes()).hexdigest() for f in self.files.glob("map.*")}
            (self.files / "run.json").write_text(json.dumps({"sha256": hashes}))
            self.assertEqual(self.report()["DEL-01"], verdict)
        (self.files / "map.gpkg").write_bytes(b"changed")
        self.assertEqual(self.report()["DEL-01"], "fail")

    def test_geographic_fixture_axis_order_and_control_points(self):
        self.spec = json.loads((ROOT / "examples/fictional-web.json").read_text())
        data = json.loads((ROOT / "fixtures/fictional.geojson").read_text())
        path = self.files / "data.geojson"
        path.write_text(json.dumps(data))
        self.assertEqual(self.report()["GEO-02"], "pass")
        data["features"][0]["geometry"]["coordinates"][1].reverse()
        path.write_text(json.dumps(data))
        self.assertEqual(self.report()["GEO-02"], "fail")
        self.spec["geography"]["crs"] = "LOCAL_TEST_METRES"
        self.assertEqual(self.report()["GEO-01"], "fail")

    def test_measured_sheet_seam(self):
        def half(side, offset):
            root = self.files / side
            root.mkdir(exist_ok=True)
            with pdf_fixtures.open() as pdf:
                page = pdf.new_page(width=450, height=666)
                page.set_trimbox((9, 9, 441, 657))
                page.set_bleedbox((0, 0, 450, 666))
                tag, cx, sign = ("Start", 211.5, 1) if side == "left" else ("End", 238.5, -1)
                page.insert_text((90, 100), "Synthetic river test " + tag + " 1:10000")
                page.draw_rect((cx - 70.866, 191.268, cx + 70.866, 474.732))
                x = cx + sign * 70.866
                y = 361.346 + offset
                page.draw_line((x - 50, y + 25), (x + 50, y - 25))
                pdf.save(root / "map.pdf")

        half("left", 0)
        half("right", 0)
        self.assertEqual(self.report()["GEO-03"], "pass")
        half("right", 5)
        self.assertEqual(self.report()["GEO-03"], "fail")

    def test_actual_mapped_features_share_a_geography(self):
        from chart_chandler.evaluate import compare_media
        db = self.gpkg()
        path = self.files / "data.geojson"
        path.write_bytes((ROOT / "fixtures/fictional.geojson").read_bytes())
        self.assertEqual(compare_media(self.files, self.files)["verdict"], "fail")
        from pyproj import CRS
        controls = json.loads((ROOT / "fixtures/oracles/synthetic.json").read_text())["projected"]
        with db:
            db.execute("UPDATE gpkg_spatial_ref_sys SET definition=?", (CRS.from_epsg(3395).to_wkt(),))
            db.execute("UPDATE route SET geom=?", (geometry(LineString(controls["route"])),))
            for key, pt in [("route-start", controls["route"][0]), ("route-end", controls["route"][-1])]:
                db.execute("UPDATE points SET geom=? WHERE id=?", (geometry(Point(pt)), key))
        self.assertEqual(compare_media(self.files, self.files)["verdict"], "pass")
        bad = json.loads(path.read_text())
        bad["features"][0]["geometry"]["coordinates"][1][1] += 0.001
        path.write_text(json.dumps(bad))
        self.assertEqual(compare_media(self.files, self.files)["verdict"], "fail")
