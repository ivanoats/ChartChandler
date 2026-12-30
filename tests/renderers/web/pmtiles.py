"""Compare one local fixture with a PMTiles archive. No external requests."""
from contextlib import closing
import gzip
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[3]
TILE = ["16", "27305", "32767"]  # contains the western endpoint
ARCHIVE = "fixture.pmtiles"


def compare(raw, work):
    source = json.loads(raw)
    expected = {f["id"] for f in source["features"]}
    points = {f["id"]: f["geometry"]["coordinates"] for f in source["features"]
              if f["geometry"]["type"] == "Point"}
    # MVT feature IDs must be numeric. Preserve string identity as a property.
    for feature in source["features"]:
        if feature.pop("id") != feature["properties"]["id"]:
            raise ValueError("Missing or inconsistent feature identity")
    (work / "fixture.geojson").write_text(json.dumps(source))
    subprocess.run([
        "tippecanoe", "--quiet", "--no-tile-stats", "--no-simplification",
        "-r1", "-Z12", "-z16", "-l", "geography", "-o", ARCHIVE, "fixture.geojson",
    ], cwd=work, check=True, timeout=30)
    packed = (work / ARCHIVE).read_bytes()
    decoded = json.loads(subprocess.check_output(["tippecanoe-decode", ARCHIVE], cwd=work, timeout=10))
    for zoom in range(12, 17):
        features = [f for tile in decoded["features"] if tile["properties"]["zoom"] == zoom
                    for layer in tile["features"] for f in layer["features"]]
        if expected != {f["properties"]["id"] for f in features}:
            raise ValueError(f"Feature property mismatch at zoom {zoom}")
        # Approximate metres near the equator. Decode reports six decimal places.
        errors = []
        for feature in features:
            name = feature["properties"]["id"]
            if name in points:
                lon, lat = feature["geometry"]["coordinates"]
                x, y = points[name]
                errors.append(math.hypot((lon - x) * 111319, (lat - y) * 110574))
        print(f"z{zoom} maximum decoded endpoint displacement {max(errors):.2f} m")
    print(f"GeoJSON {len(raw)} bytes, gzip {len(gzip.compress(raw, mtime=0))} bytes")
    print(f"PMTiles {len(packed)} bytes, {len(decoded['features'])} addressed tiles")
    print("Feature IDs retained in properties across zooms 12–16")
    files = {"/" + ARCHIVE: packed, "/fixture.geojson": raw}
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path not in files:
                self.send_error(404)
                return
            body = files[self.path]
            header = self.headers.get("Range")
            code = 200
            if header:
                match = re.fullmatch(r"bytes=(\d+)-(\d*)", header)
                if not match:
                    self.send_error(416)
                    return
                start = int(match[1])
                end = min(int(match[2] or len(body)), len(body) - 1)
                if start > end:
                    self.send_error(416)
                    return
                size = len(body)
                body = body[start:end + 1]
                code = 206
            requests.append((self.path, code, header, len(body)))
            self.send_response(code)
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with closing(HTTPConnection(*server.server_address, timeout=5)) as connection:
                connection.request("GET", "/fixture.geojson")
                if connection.getresponse().read() != raw:
                    raise ValueError("GeoJSON changed during transfer")
            url = f"http://127.0.0.1:{server.server_port}/{ARCHIVE}"
            local, served = [subprocess.check_output(["pmtiles", "tile", path, *TILE],
                                                      cwd=work, timeout=10) for path in (ARCHIVE, url)]
            if not local or local != served:
                raise ValueError("Range transport changed tile contents")
        finally:
            server.shutdown()
            thread.join()
    for record in requests:
        print(*record)
    if not requests[1:] or any(code != 206 for _, code, _, _ in requests[1:]):
        raise ValueError("Expected range requests")
    print(f"PMTiles transfer {sum(r[3] for r in requests[1:])} bytes for one tile")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as stage:
        compare((ROOT / "fixtures/fictional.geojson").read_bytes(), Path(stage))
