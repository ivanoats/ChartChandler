"""A6 supplemental evidence from four checkpointed jobs in one quiescent ledger."""
from contextlib import closing, contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from PIL import Image, ImageChops
from shapely.geometry import LineString

from chart_chandler.contracts import ROOT, digest as canonical_hash, validate
from chart_chandler.evaluate import digest, local
from chart_chandler.evaluate.benchmark import _events, _stage
from chart_chandler.evaluate.guide import page_rasters, read, red, require, route
from chart_chandler.runner import Runner


class _Ledger(Runner):
    """Use Runner.artifact without creating or updating any database objects."""
    def __init__(self, directory, db):
        self.runs, self.db = directory, db

    @contextmanager
    def _transaction(self):
        yield self.db


def _edition(results):
    for stem, version in (("larchwater", 1), ("larchwater-2", 2)):
        if all(row["example"] == f"{stem}-{medium}" for medium in ("print", "web")
               for row in results[medium]):
            return version
    raise ValueError("Unknown or mixed guide editions")


def _verified(ledger, result, medium, interrupted, edition):
    name = ("larchwater-" if edition == 1 else "larchwater-2-") + medium
    profile = f"field-guide-v{edition}"
    job = result["id"]
    require(re.fullmatch("[0-9a-f]{32}", job), "Invalid job identifier")
    row = ledger.db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
    require(row and row["state"] == "BLOCKED" and row["pending"] is None
            and result["interrupted"] is interrupted and result["example"] == name,
            "Unexpected job or recovery status")
    require(all(result[k] == v for k, v in ledger.status(job).items()), "Result does not match ledger")
    _events([(event["state"], event["detail"]) for event in ledger.events(job)], interrupted)

    base = ledger.runs / job
    require(not base.is_symlink() and not (base / "attempts").is_symlink(), "Linked attempts")
    spec, approval = read(base, "spec.json"), read(base, "approval.json")
    require(spec == read(ROOT / "examples", name + ".json")
            and spec["id"] == name.replace("-", "_") and spec["medium"] == medium
            and spec["style"]["profile_id"] == profile
            and digest(base / "spec.json") == row["spec_hash"] == approval["spec_sha256"]
            and digest(base / "approval.json") == row["approval_hash"]
            and approval["max_cost_usd"] == 0, "Unexpected spec or approval")
    done = json.loads(row["done"])
    require(set(done) == {"source", "design", "render", "evaluate"}
            and {p.name for p in (base / "attempts").iterdir()} == {v["key"] for v in done.values()},
            "Incomplete or extra stage")
    stages = {key: _stage(base, key, row, entry) for key, entry in done.items()}

    def artifact(stage, name):
        return json.loads(ledger.artifact(job, stage, name))

    report = validate("qa-report", artifact("evaluate", "evaluation.json"))
    checks = {c["id"]: c["verdict"] for c in report["checks"] if c["severity"] == "blocking"}
    pending = {"VIS-01", "RUN-01"} | ({"GEO-03"} if medium == "web" else set())
    require(not report["accepted"] and checks == result["checks"]
            and set(spec["acceptance_checks"]) | pending <= checks.keys()
            and len(checks) == len(report["checks"])
            and all(v == ("unverified" if k in pending else "pass") for k, v in checks.items()),
            "Missing, altered or unresolved automatic evidence")
    run = validate("run-manifest", artifact("render", "run.json"))
    sources = artifact("source", "sources.json")
    require(run["versions"]["guide"] == profile and artifact("design", "design.json")["profile"] == profile,
            "Guide renderer and design differ from the requested edition")
    require(run["spec_sha256"] == row["spec_hash"] and run["approval_sha256"] == row["approval_hash"]
            and run["source_sha256"] == canonical_hash(sources) == approval["source_sha256"]
            and sources["source"] == spec["sources"][0]
            and run["design_sha256"] == canonical_hash(artifact("design", "design.json"))
            and artifact("render", "guide.json") == artifact("design", "guide.json"),
            "Checkpoint inputs differ from delivered guide")
    manifest = read(stages["render"].parent, "manifest.json")
    require(set(manifest["files"]) == set(run["sha256"]) | {"run.json"}, "Missing render digests")
    for name, expected in run["sha256"].items():
        require(sha256(ledger.artifact(job, "render", name)).hexdigest() == expected,
                f"Altered output {name}")
    if medium == "print":
        page_rasters(stages["render"], spec["print"])
    return stages, run


def _crossing(printed, web, plate="full.png"):
    """Compare the center of the trail on the two sides of the same x coordinate."""
    x = 7200
    y = route(printed["source"]).intersection(LineString([(x, 3000), (x, 9908.8)])).y

    def center(folder, name, column, top, metres_per_pixel):
        with Image.open(local(folder["render"], name), formats=["PNG"]) as raster:
            strip = raster.crop((column, 0, column+1, raster.height)).convert("RGB")
            ys = [i for i, c in enumerate(strip.get_flattened_data()) if red(c)]
            require(ys and len(ys) == ys[-1] - ys[0] + 1, f"Ambiguous crossing on {name}")
            return top - (ys[0] + ys[-1] + 1) * .5 * metres_per_pixel

    rows = []
    for i, (name, col) in enumerate([("west.png", 1439), ("east.png", 0)]):
        sheet = center(printed, name, col, 9908.8, 4876.8/1440)
        browser = center(web, plate, 2159+i, 10000, 16000/4800)
        require(max(abs(sheet - y), abs(browser - y), abs(sheet - browser)) <= 6.8,
                f"Discontinuous crossing on {name}")
        rows.append(f"{sheet:.1f}/{browser:.1f}")
    return f"At {x} m easting, source {y:.1f} m, print/web west and east {' and '.join(rows)} m"


def compare_guides(directory: Path, results: dict) -> dict:
    """Raise on any unresolved automatic condition. Keep owner review independent."""
    path = local(directory, "jobs.sqlite3")
    require(not any(Path(str(path)+s).exists() for s in ("-wal", "-journal")), "Ledger in use")
    require(set(results) == {"print", "web"} and all(len(pair) == 2 for pair in results.values()),
            "Expected two print and two web jobs")
    edition = _edition(results)
    ids = {r["id"] for pair in results.values() for r in pair}
    require(len(ids) == 4, "Reused job")
    pairs = {}
    with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
        db.row_factory = sqlite3.Row
        ledger = _Ledger(directory, db)
        for medium, pair in results.items():
            (first, a), (second, b) = [_verified(ledger, r, medium, i == 0, edition) for i, r in enumerate(pair)]
            for key in ("spec_sha256", "source_sha256", "design_sha256", "versions"):
                require(a[key] == b[key], f"{medium} {key} changed")
            # PDF and QGZ container metadata can vary. Compare rendered pages and the
            # georeferenced plates, plus all other inputs to the document.
            for run in [a, b]:
                require(set(run["sha256"]) == set(a["sha256"]), "Changed asset inventory")
            for name, value in a["sha256"].items():
                if medium == "print" and name in {"guide.pdf", "guide.qgz"}:
                    continue
                require(value == b["sha256"][name], f"{medium} changed {name}")
            pairs[medium] = (first, second)
    for printed, web in zip(pairs["print"], pairs["web"]):
        for stage, name in [("source","sources.json"), ("render","guide.json"), ("render","full.png")]:
            require(digest(printed[stage]/name) == digest(web[stage]/name), f"Media differ on {name}")
        crossing = _crossing(printed, web)
        if edition == 2:
            for plate in ("context.png", "locator.png"):
                require(digest(local(printed["render"], plate)) == digest(local(web["render"], plate)),
                        f"Media differ on {plate}")
                crossing += f". Web {plate}. " + _crossing(printed, web, plate)
    checks = []
    for key, expected, observed, tolerance in [
        ("RUN-01", "Recovered and baseline outputs agree",
         "Four jobs, two verified recoveries, matching print pixels and identical web assets", "exact"),
        ("GEO-02", "Shared source, profile, waypoints and plate",
         "Identical source manifests, guide.json and full.png in both pairs", "exact"),
        ("GEO-03", "Map agrees with both sides of the sheet join", crossing, "6.8 m, two raster pixels"),
        ("VIS-01", "Owner review", "Independent visual evidence pending", "rubric"),
    ]:
        checks.append(dict(id=key, expected=expected, observation=observed, tolerance=tolerance,
                           evidence="SQLite events, four job records and verified artifacts",
                           severity="blocking", verdict="unverified" if key == "VIS-01" else "pass"))
    return validate("qa-report", dict(version="0.1", accepted=False, checks=checks))


def _proof(directory, edition):
    """Bind the inspection copy and untrimmed joined preview to the verified clean jobs."""
    results = read(directory, "results.json")
    require(_edition(results) == edition, "Unexpected edition order")
    observed = compare_guides(directory, results)
    proof = directory / "proof"
    require(read(proof, "comparison.json") == observed, "Changed paired report")
    manifest = read(proof, "manifest.json")
    require(manifest["accepted"] is False, "Unexpected acceptance claim")
    files = {"comparison.json": digest(proof / "comparison.json")}
    for medium, jobs in results.items():
        clean = jobs[1]
        outputs = clean["outputs"]
        for stage, name in [("source", "sources.json"), ("design", "design.json"),
                            ("evaluate", "evaluation.json")]:
            files[f"{medium}-{name}"] = digest(local(directory / outputs[stage], name))
        files[f"{medium}-spec.json"] = digest(local(directory / clean["id"], "spec.json"))
        for path in (directory / outputs["render"]).iterdir():
            files[f"{medium}/{path.name}"] = digest(path)
    require(files == manifest["sha256"], "Proof inventory differs from the clean jobs")
    for name, expected in files.items():
        path = proof / name
        require(digest(local(path.parent, path.name)) == expected, f"Changed proof file {name}")
    with Image.open(local(directory, "joined.png"), formats=["PNG"]) as joined:
        require(joined.size == (2880, 2040) and joined.mode == "RGB", "Wrong joined proof format")
        for x, side in [(0, "west"), (1440, "east")]:
            with Image.open(proof / "print" / (side+".png")) as sheet:
                half = joined.crop((x, 0, x+1440, 2040))
                require(half.tobytes() == sheet.convert("RGB").tobytes(), "Wrong joined map")
    return dict(edition=edition, manifest_sha256=digest(proof / "manifest.json"),
                joined_sha256=digest(directory / "joined.png"),
                jobs={key:[job["id"] for job in pair] for key,pair in results.items()})


def _geometry(plan):
    controls = {k:plan[k] for k in ("frames", "scale", "frame_in", "seam_m", "route_name",
                                    "ascent_m", "descent_m", "length_m", "profile")}
    controls["stops"] = [{k:item[k] for k in ("name", "x", "y", "distance_m", "elevation_m")}
                         for item in plan["stops"]]
    return controls


def _changed(first, second):
    """Count exact RGB changes. Differences establish a revision, never visual quality."""
    with Image.open(first, formats=["PNG"]) as a, Image.open(second, formats=["PNG"]) as b:
        require(a.size == b.size, "Changed dimensions")
        r, g, blue = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).split()
        same = ImageChops.lighter(ImageChops.lighter(r, g), blue).histogram()[0]
        return a.width*a.height - same


def compare_editions(first: Path, second: Path) -> dict:
    """Compare two complete run roots including proof/ and the joined map preview."""
    editions = [_proof(first, 1), _proof(second, 2)]
    a, b = (root / "proof" / "print" for root in [first, second])
    for file in ("larchwater.gpkg", "elevation.tif", "full.pgw"):
        require(digest(a / file) == digest(b / file), f"Changed geographic source {file}")
    source = read(first / "proof", "print-sources.json")
    require(source == read(second / "proof", "print-sources.json"), "Changed source manifest")
    controls = _geometry(read(a, "guide.json"))
    require(controls == _geometry(read(b, "guide.json")), "Changed guide geography")
    changed = {k: _changed(a / (k+".png"), b / (k+".png"))
               for k in ("overview", "west", "east", "full")}
    require(all(changed[k] > 0 for k in ("west", "east", "full")), "No visible map revision")
    pages = []
    for number in range(1, 9):
        name = f"page-{number:02d}.png"
        if _changed(a / name, b / name):
            pages.append(number)
    require({4, 5} <= set(pages), "Unchanged printed spread")
    return dict(accepted=False, editions=editions, source_sha256=source["source"]["sha256"],
                preserved=["GeoPackage", "DEM", "world file", *controls.keys()],
                profile_samples=len(controls["profile"]), changed_pixels=changed, changed_pages=pages,
                note="Counts describe pixel differences only. Owner review remains open.")
