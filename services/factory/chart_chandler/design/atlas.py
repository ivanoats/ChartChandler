"""Fit a north-up sequence of overlapping sheets to a projected route."""
import math

from pyproj import Transformer

from ..data.catalog import CRS, FRAMES, PROJECTED_CRS, SCALES, SOURCE_BY_URI, SOURCES

# Keep the same physical series windows on screen.
FRAME_IN = tuple(pt / 72 for pt in FRAMES["series"]["frame_pt"])
MAX_PAGES = FRAMES["series"]["max_pages"]
OVERLAP = .2
MARGIN = .08


def project(collection, extent):
    """Only ordinary UTM work areas wholly inside one zone and hemisphere."""
    west, south, east, north = extent
    zone = math.floor((west + 180) / 6) + 1
    if not (-180 <= west < east <= zone * 6 - 180 <= 180
            and -80 < south < north < 84 and (south >= 0 or north <= 0)):
        raise ValueError("Choose one UTM zone and hemisphere")
    crs = f"EPSG:{(32600 if south >= 0 else 32700) + zone}"
    transform = Transformer.from_crs(CRS, crs, always_xy=True)

    def point(pair):
        return list(transform.transform(*pair, errcheck=True))

    features = []
    for f in collection["features"]:
        g = f["geometry"]
        coords = g["coordinates"]
        if g["type"] == "Polygon":
            coords, = coords
        xy = point(coords) if g["type"] == "Point" else [point(p) for p in coords]
        features.append(dict(id=f["id"], coordinates=xy, **f["properties"]))
    return crs, features


def sheets(route, stops, *, frame_in=FRAME_IN, scales=SCALES, max_pages=MAX_PAGES):
    """Take the most detailed permitted scale covering every stop within the page budget."""
    if type(max_pages) is not int or not 1 <= max_pages <= MAX_PAGES:
        raise ValueError("Invalid sheet budget")
    if len(frame_in) != 2 or any(not math.isfinite(v) or v <= 0 for v in frame_in):
        raise ValueError("Invalid frame dimensions")
    if any(type(n) is not int or n not in SCALES for n in scales):
        raise ValueError("Unknown atlas scale")
    xs, ys = zip(*route)
    dx, dy = max(xs)-min(xs), max(ys)-min(ys)
    cx, cy = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2
    for scale in sorted(set(scales)):
        w, h = [size*.0254*scale for size in frame_in]
        step = w*(1-OVERLAP)
        count = 1 + max(0, math.ceil((dx-w*(1-2*MARGIN))/step))
        if count > max_pages or dy > h*(1-2*MARGIN):
            continue
        pages = []
        for i in range(count):
            left = cx - (w + (count-1)*step)/2 + i*step
            ids = [key for key, (x,y) in stops.items()
                   if left + w*MARGIN <= x <= left + w*(1-MARGIN)
                   and abs(y-cy) <= h*(.5-MARGIN)]
            pages.append(dict(extent=[left, cy-h/2, left+w, cy+h/2], scale=scale, stops=ids))
        if set(stops) == {s for p in pages for s in p["stops"]}:
            return pages
    raise ValueError("Route exceeds the available scale or sheet count")


def layout(collection, extent, *, frame_in=FRAME_IN, scales=SCALES, max_pages=MAX_PAGES):
    crs, features = project(collection, extent)
    route, = [f["coordinates"] for f in features if f["kind"] == "route"]
    stops = {f["id"]:f["coordinates"] for f in features if f["kind"] == "stop"}
    pages = sheets(route, stops, frame_in=frame_in, scales=scales, max_pages=max_pages)
    return dict(crs=crs, features=features, pages=pages)


def standard_layout(collection, extent, uri):
    """Verify the default series. Trial and planned layouts use their own constraints."""
    slug = SOURCE_BY_URI.get(uri)
    if slug is None or SOURCES[slug]["group"] != "standard":
        raise ValueError("Expected a standard atlas source")
    source = SOURCES[slug]
    plan = layout(collection, extent)
    if (plan["crs"] != PROJECTED_CRS or len(plan["pages"]) != source["sheets"]
            or any(page["scale"] != source["scale"] for page in plan["pages"])):
        raise ValueError(f"Default layout differs from the atlas catalog for {slug}")
    return plan
