"""Independent WGS84 survey for planned, north-up synthetic print sheets."""
from cmath import sin as complex_sine
from itertools import pairwise
import math

from shapely import Polygon, clip_by_rect, get_parts

from ..data.catalog import FRAMES, SCALES


# WGS84 ellipsoid, Krüger series in the third flattening through n^4.
_F = 1 / 298.257223563
_E = math.sqrt(_F * (2 - _F))
_N = _F / (2 - _F)
_RADIUS = 6378137 / (1 + _N) * (1 + _N**2 / 4 + _N**4 / 64)
_ALPHA = (
    _N/2 - 2*_N**2/3 + 5*_N**3/16 + 41*_N**4/180,
    13*_N**2/48 - 3*_N**3/5 + 557*_N**4/1440,
    61*_N**3/240 - 103*_N**4/140,
    49561*_N**4/161280,
)


def project(collection, extent):
    """Forward transverse Mercator restricted to one ordinary six-degree UTM zone."""
    west, south, east, north = extent
    if not (-180 <= west < east <= 180 and -80 < south < north < 84):
        raise ValueError("Invalid survey extent")
    zone = int(west // 6) + 31
    meridian = 6 * zone - 183
    if east > meridian + 3 or south < 0 < north:
        raise ValueError("Survey crosses a zone or hemisphere")

    def utm(pair):
        lon, lat = pair
        if not (west <= lon <= east and south <= lat <= north):
            raise ValueError("Vertex outside survey bounds")
        phi, delta = math.radians(lat), math.radians(lon - meridian)
        # Isometric latitude to the conformal sphere, then the rectifying series.
        t = math.sinh(math.asinh(math.tan(phi)) - _E * math.atanh(_E * math.sin(phi)))
        c = math.cos(delta)
        z = complex(math.atan2(t, c), math.asinh(math.sin(delta) / math.hypot(t, c)))
        arc = z + sum(a * complex_sine(2*j*z) for j, a in enumerate(_ALPHA, 1))
        metres = arc * (0.9996 * _RADIUS)
        return [500000 + metres.imag, (10000000 if south < 0 else 0) + metres.real]

    features = []
    for item in collection["features"]:
        geometry = item["geometry"]
        kind, source = geometry["type"], geometry["coordinates"]
        if kind == "Point":
            coords = utm(source)
        elif kind in ("Polygon", "MultiPoint", "LineString"):
            if kind == "Polygon":
                source, = source
            coords = list(map(utm, source))
        else:
            raise ValueError("Unsupported survey geometry")
        features.append(dict(item["properties"], id=item["id"], coordinates=coords))
    return f"EPSG:{(32700 if south < 0 else 32600) + zone}", features


def sheets(route, stops, *, frame_in, scales, max_pages):
    """Search centred 80%-pitch windows by increasing scale denominator and count."""
    if type(max_pages) is not int or not 1 <= max_pages <= FRAMES["series"]["max_pages"]:
        raise ValueError("Invalid page budget")
    if len(frame_in) != 2 or not all(0 < x < math.inf for x in frame_in):
        raise ValueError("Invalid survey frame")
    scales = sorted(scales)
    if any(type(s) is not int or s not in SCALES for s in scales):
        raise ValueError("Unsupported survey scale")
    xs, ys = zip(*route, strict=True)
    mid_x, mid_y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    for scale in scales:
        w, h = (length * scale * 254 / 10000 for length in frame_in)
        if max(ys) - min(ys) > .84 * h:
            continue
        for count in range(1, max_pages + 1):
            if max(xs) - min(xs) > (.84 + .8*(count-1)) * w:
                continue
            result = []
            remaining = set(stops)
            for i in range(count):
                centre = mid_x + .4*w*(2*i + 1 - count)
                ids = [key for key, (x, y) in stops.items()
                       if abs(x-centre) <= .42*w and abs(y-mid_y) <= .42*h]
                remaining.difference_update(ids)
                result.append(dict(extent=[centre-w/2, mid_y-h/2, centre+w/2, mid_y+h/2],
                                   stops=ids, scale=scale))
            if not remaining:
                return result
    raise ValueError("Survey does not fit the permitted sheets")


def _interval(a, b, frame):
    """Liang–Barsky clipping. Keep segment fractions for continuous dash distances."""
    start, end = 0., 1.
    for p, q, limit in zip(a, b, frame, strict=True):
        if p == q:
            if not 0 <= p <= limit:
                return None
        else:
            low, high = sorted((-p / (q-p), (limit-p) / (q-p)))
            start, end = max(start, low), min(end, high)
            if start >= end:
                return None
    return start, end


def _runs(coords, frame):
    offset = 0.
    points = []
    for a, b in pairwise(coords):
        length = math.dist(a, b)
        if not length:
            continue
        limits = _interval(a, b, frame)
        if limits:
            start, end = limits
            if not points:
                distance = offset + start * length
                points.append(a if start == 0 else tuple(p + start*(q-p) for p, q in zip(a, b)))
            points.append(b if end == 1 else tuple(p + end*(q-p) for p, q in zip(a, b)))
        if points and (not limits or end < 1):
            yield points, distance
            points = []
        offset += length
    if points:
        yield points, distance


def _chainage(point, route):
    best = (math.inf, 0.)
    cumulative = 0.
    for (x, y), (u, v) in pairwise(route):
        dx, dy = u-x, v-y
        length = math.hypot(dx, dy)
        if not length:
            continue
        t = ((point[0]-x)*dx + (point[1]-y)*dy) / length**2
        t = min(1., max(0., t))
        best = min(best, (math.dist(point, (x+t*dx, y+t*dy)), cumulative + t*length))
        cumulative += length
    return best[1]


def prepare(features, page, hatch):
    """Build sheet-local paths, stop anchors and patterns registered in projected space."""
    frame = tuple(page["frame_pt"])
    scale = page["scale"]
    metres = scale * 254 / 720000
    left, bottom, right, top = page["extent"]
    if not (metres > 0 and math.dist(frame, ((right-left)/metres, (top-bottom)/metres)) <= .01):
        raise ValueError("Survey extent differs from sheet scale")

    def local(p):
        return (p[0]-left)/metres, (top-p[1])/metres

    route, = (f["coordinates"] for f in features if f["kind"] == "route")
    markers = {f["id"]: f for f in features if f["kind"] == "stop"}
    stops = []
    for key in page["stops"]:
        stop = markers[key]
        km = round(_chainage(stop["coordinates"], route)/1000, 2)
        stops.append(dict(id=key, name=stop["name"], point=local(stop["coordinates"]), km=km))

    paths = []
    phases = {"route": {}, "contour": {}}
    order = ("woodland", "contour", "water", "stream", "road", "route")
    layers = (f for f in features if f["kind"] != "stop")
    for item in sorted(layers, key=lambda f: order.index(f["kind"])):
        kind = item["kind"]
        coords = list(map(local, item["coordinates"]))
        if kind in ("water", "woodland"):
            # Clipping in page space can split a single bank into separate islets.
            region = clip_by_rect(Polygon(coords), 0, 0, *frame)
            for part in get_parts(region):
                if not part.is_valid or part.interiors:
                    raise ValueError("Unusable clipped survey area")
                paths.append((kind, list(part.exterior.coords)))
        else:
            for run, offset in _runs(coords, frame):
                paths.append((kind, run))
                if kind in phases:
                    phases[kind][run[0]] = offset % 4.5
    return dict(frame=frame, scale=scale, metres=metres, hatch=hatch,
                phase=((top-left)/metres) % 8, tree_origin=((-left/metres) % 15, (top/metres) % 15),
                paths=paths, stops=stops, trail_phase=phases["route"], contour_phase=phases["contour"])
