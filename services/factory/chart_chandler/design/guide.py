"""Metric trail guides. Derive the profile, sheet index and waypoints once per medium."""
import json
import math
import sqlite3
from contextlib import closing
from itertools import pairwise

from PIL import Image
from shapely import from_wkb
from shapely.geometry import box, LineString


def read_feature(db, table, name=None):
    if table not in {"trail", "villages", "summits", "stops"}:
        raise ValueError("Unexpected guide feature class")
    sql = f"SELECT name, geom FROM {table}"
    if name is None:
        rows = db.execute(sql).fetchall()
    else:
        rows = db.execute(sql + " WHERE name=?", (name,)).fetchall()
    (label, blob), = rows
    if blob[:2] != b"GP":
        raise ValueError("Expected GeoPackage geometry")
    size = (0, 32, 48, 48, 64)[(blob[3] >> 1) & 7]
    return label, from_wkb(blob[8 + size:])


def spread(brief, route):
    x, y = brief["seam_x"], brief["south_y"]
    w, h = [round(v * .0254 * brief["scale"], 5) for v in brief["frame_in"]]
    top = round(y + h, 5)
    area = box(x-w, y, x+w, top)
    if not box(*brief["extent"]).covers(area) or not area.contains(route):
        raise ValueError("Spread does not fit the source or route")
    match = route.intersection(LineString([(x, y), (x, top)]))
    if match.geom_type != "Point" or match.is_empty or not route.coords[0][0] < x < route.coords[-1][0]:
        raise ValueError("Template requires a single west-to-east crossing")
    return dict(full=brief["extent"], cover=brief["extent"], overview=brief["extent"],
                west=[round(x-w, 5), y, x, top], east=[x, y, round(x+w, 5), top]), route.project(match)


def build_guide(title, source, gpkg="larchwater.gpkg", *, profile_id="field-guide-v1"):
    brief = json.loads((source / "brief.json").read_bytes())
    with closing(sqlite3.connect((source / gpkg).resolve().as_uri() + "?immutable=1", uri=True)) as db:
        name, route = read_feature(db, "trail")
        places = [(read_feature(db, kind, tag)[1], tag, note) for kind, tag, note in brief["stops"]]
    if not route.is_simple or route.geom_type != "LineString":
        raise ValueError("Expected an unambiguous trail")
    frames, crossing = spread(brief, route)
    xmin, ymin, xmax, ymax = frames["full"]
    with Image.open(source / "elevation.tif") as dem:
        if dem.mode != "F" or tuple(dem.tag_v2[33550])[:2] != ((xmax-xmin)/dem.width, (ymax-ymin)/dem.height) or tuple(dem.tag_v2[33922])[:5] != (0,0,0,xmin,ymax):
            raise ValueError("Elevation grid does not match extent")

        def sample(distance, pt=None):
            pt = pt if pt is not None else route.interpolate(distance)
            col = int((pt.x-xmin) * dem.width / (xmax-xmin))
            row = int((ymax-pt.y) * dem.height / (ymax-ymin))
            height = dem.getpixel((col,row))
            if not math.isfinite(height):
                raise ValueError("Missing elevation")
            return dict(distance_m=round(distance, 3), x=round(pt.x, 3),
                        y=round(pt.y, 3), elevation_m=round(height, 2))

        profile = [sample(d) for d in range(0, math.ceil(route.length), 20)] + [sample(route.length)]
        stops = [dict(sample(route.project(pt), pt), name=tag, note=note) for pt,tag,note in places]
    if (len(stops) != 4 or any(pt.distance(route) > 1 for pt,_,_ in places)
            or stops[0]["distance_m"] or stops[-1]["distance_m"] != profile[-1]["distance_m"]
            or not stops[1]["distance_m"] < crossing < stops[2]["distance_m"]):
        raise ValueError("Expected two ordered stops on each sheet, including endpoints")
    changes = [b["elevation_m"] - a["elevation_m"] for a,b in pairwise(profile)]
    guide = dict(title=title, route_name=name, frames=frames, scale=brief["scale"],
                frame_in=brief["frame_in"], seam_m=round(crossing,3), profile=profile, stops=stops,
                length_m=profile[-1]["distance_m"], ascent_m=round(sum(max(0,v) for v in changes)),
                descent_m=round(sum(max(0,-v) for v in changes)),
                **{k:brief[k] for k in ("sheet_titles","intro","feature_title","feature_text")})

    if profile_id == "field-guide-v2":
        from ..data.guide import revision
        seam_y = route.interpolate(crossing).y
        # Reserve the entire continuation tab before any labels are placed.
        top = frames["west"][3]
        cue_y = (top-seam_y)*72/(.0254*brief["scale"])-23
        guide.update(edition=2, seam_y=seam_y, continuation_y_pt=cue_y)
        revision(guide)
    return guide
