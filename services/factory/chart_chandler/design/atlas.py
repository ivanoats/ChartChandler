"""Fit a north-up sequence of overlapping sheets to a projected route."""
import math

from pyproj import Transformer

# Physical inset 342 × 468 pt. Keep the same geographic windows on screen.
FRAME_IN = (4.75, 6.5)
OVERLAP = .2
MARGIN = .08
SCALES = (20000, 25000, 30000, 40000, 50000)


def project(collection, extent):
    """Only ordinary UTM work areas wholly inside one zone and hemisphere."""
    west, south, east, north = extent
    zone = math.floor((west + 180) / 6) + 1
    if not (-180 <= west < east <= zone * 6 - 180 <= 180
            and -80 < south < north < 84 and (south >= 0 or north <= 0)):
        raise ValueError("Choose one UTM zone and hemisphere")
    crs = f"EPSG:{(32600 if south >= 0 else 32700) + zone}"
    transform = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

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


def sheets(route, stops, *, frame_in=FRAME_IN, scales=SCALES, max_pages=6):
    """Take the most detailed permitted scale covering every stop within the page budget."""
    if type(max_pages) is not int or not 1 <= max_pages <= 6:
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


def layout(collection, extent, *, frame_in=FRAME_IN, scales=SCALES, max_pages=6):
    crs, features = project(collection, extent)
    route, = [f["coordinates"] for f in features if f["kind"] == "route"]
    stops = {f["id"]:f["coordinates"] for f in features if f["kind"] == "stop"}
    pages = sheets(route, stops, frame_in=frame_in, scales=scales, max_pages=max_pages)
    return dict(crs=crs, features=features, pages=pages)
