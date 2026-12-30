"""Read one closed fixture. The archive binds the editorial brief to the GIS layers."""
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile
import json

from ..contracts import ROOT, validate

GUIDES = {"field-guide-v1": "larchwater", "field-guide-v2": "larchwater-2"}
ARCHIVE = "larchwater.zip"
SHA256 = "6441de396282e8bbabd614c57ca47ae3f1e1d07827b83b557e8cd69334db1a1f"
MEMBERS = ("larchwater.gpkg", "elevation.tif", "background.png", "brief.json")


def guide_snapshot(spec, root):
    from . import safe_read, LICENSE
    name = GUIDES[spec["style"]["profile_id"]]
    expected = json.loads((ROOT / "examples" / f"{name}-{spec['medium']}.json").read_bytes())
    if (spec != expected or spec["status"] != "draft" or spec["limits"]["max_cost_usd"] or
            spec["sources"] != [dict(id="synthetic", uri="fixtures/"+ARCHIVE, snapshot="larchwater-v1",
                                     sha256=SHA256, approval="approved", license=LICENSE)]):
        raise ValueError("Expected pinned synthetic guide draft")
    try:
        raw = safe_read(root, ARCHIVE)
    except OSError as error:
        raise ValueError("Cannot open guide fixture safely") from error
    if sha256(raw).hexdigest() != SHA256:
        raise ValueError("Guide source hash mismatch")
    manifest = dict(version="0.1", source=spec["sources"][0], crs="LOCAL_TEST_METRES",
                    extent=spec["geography"]["extent"],
                    features=["route","route-start","route-end","stops","streams","roads","terrain"])
    return validate("source-manifest", manifest), raw


def unpack(raw, target):
    if sha256(raw).hexdigest() != SHA256:
        raise ValueError("Unexpected guide archive")
    with ZipFile(BytesIO(raw)) as archive:
        if tuple(archive.namelist()) != MEMBERS:
            raise ValueError("Unexpected source files")
        for name in MEMBERS:
            with (target / name).open("xb") as out:
                out.write(archive.read(name))


def revision(guide):
    """Editorial corrections for the pinned Larchwater trail, kept out of the page template."""
    guide["landmarks_km"] = [1, 12]
    guide["stops"][0]["note"] = (
        "The trail runs beside Sable Road, crosses the river at 0.8 km and turns northeast "
        "away from the road near 1 km. It crosses Sable Creek at 2.2 km.")
    guide["stops"][1]["note"] = (
        "The trail turns northeast along the shore. In the book, follow it to the 6 km "
        "mark on the inside edge of the west sheet, then continue on the east sheet.")
    guide["stops"][3]["note"] = (
        "Above the switchbacks, the trail follows the ridge to the summit. Compare the "
        "closely spaced contours here with the gentler ground near the lake.")
    start = next(p for p in guide["profile"] if p["distance_m"] == 12000)
    rise = guide["profile"][-1]["elevation_m"] - start["elevation_m"]
    guide["feature_title"] = "The last climb"
    guide["profile_note"] = (
        f"From 12 km to Kestrel Tor, the trail rises about {rise:.0f} m in "
        f"{(guide['length_m']-12000)/1000:.1f} km.")
    guide["feature_text"] = (
        guide["profile_note"] + " Find the tight contours above the "
        "switchbacks on the east sheet.")
