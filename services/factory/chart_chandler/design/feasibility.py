"""Enumerate physical atlas windows for intake, without selecting a reading task."""
import json

from ..contracts import ROOT
from ..data.atlas import CATALOG, inventory, read
from .atlas import SCALES, project, sheets

# A portrait series may fit on one sheet. A landscape overview must.
_FRAMES = {"series": ((342, 468), 6), "overview": ((540, 342), 1)}


def _rectangle(bbox):
    if (not isinstance(bbox, list) or len(bbox) != 4
            or any(type(v) not in (int, float) or not -180 <= v <= 180 for v in bbox)):
        raise ValueError("Supply four finite WGS84 numbers in [west, south, east, north] order.")
    west, south, east, north = bbox
    if not west < east or not -80 < south < north < 84:
        raise ValueError("Use west < east and -80 < south < north < 84 degrees.")
    zone_west = (west // 6) * 6
    if east > zone_west + 6 or south < 0 < north:
        raise ValueError("Keep the area within one six-degree UTM zone and one hemisphere.")

    # In a single UTM zone and hemisphere, eastings reach their extrema at
    # corners. The northing along a parallel also turns at the central
    # meridian. Include that exact longitude even for an asymmetric box.
    meridian = zone_west + 3
    longitudes = [west, east]
    if west < meridian < east:
        longitudes.insert(1, meridian)
    points = [[x, south] for x in longitudes] + [[x, north] for x in reversed(longitudes)]
    points.append([west, south])
    boundary = dict(id="bounds", properties={}, geometry=dict(type="MultiPoint", coordinates=points))
    crs, features = project({"features": [boundary]}, bbox)
    return crs, bbox.copy(), features[0]["coordinates"], {}


def _targets(geography):
    if isinstance(geography, dict) and set(geography) == {"bbox"}:
        return _rectangle(geography["bbox"])
    if not isinstance(geography, dict) or set(geography) != {"source"}:
        raise ValueError("Choose exactly one geography, a pinned source or a WGS84 bbox.")
    slug = geography["source"]
    if not isinstance(slug, str) or slug not in CATALOG:
        raise ValueError("Choose a pinned source from " + ", ".join(sorted(CATALOG)) + ".")
    collection = json.loads(read(slug, ROOT))
    _, extent = inventory(collection)
    crs, features = project(collection, extent)
    route, = [f["coordinates"] for f in features if f["kind"] == "route"]
    stops = {f["id"]: f["coordinates"] for f in features if f["kind"] == "stop"}
    return crs, extent, route, stops


def enumerate_layouts(geography: dict) -> dict:
    """Cover the pinned route and stops or the full requested rectangle.

    Return one minimum sheet count per feasible frame and scale. The caller
    applies page, scale and audience constraints before proposing a design.
    """
    crs, extent, targets, stops = _targets(geography)
    candidates = []
    for family, (frame, limit) in _FRAMES.items():
        inches = tuple(pt / 72 for pt in frame)
        for scale in SCALES:
            try:
                pages = sheets(targets, stops, frame_in=inches, scales=(scale,), max_pages=limit)
            except ValueError:
                # Trusted frame, scale and sheet limit. This combination cannot fit.
                continue
            candidates.append(dict(family=family, scale=scale, page_count=len(pages),
                                   frame_pt=list(frame), pages=pages))
    return dict(crs=crs, extent=extent, target_path=targets, candidates=candidates)
