"""One fixed-scale drawing in top-left points for the sheet and offline viewer."""
from pyproj import Transformer
from shapely import box, transform
from shapely.geometry import shape

from ..data.salish import TERMINALS

METRES_PT = 75000 * .0254 / 72
# Editorial offsets in points from the Census line end to the name baseline.
OFFSETS = {"friday-harbor": (-111, 4), "orcas": (-4, -16), "shaw": (10, 23), "lopez": (11, 5)}


def plan(spec, collection):
    # Undo EPSG:1188 (zero angular offset here), then use the county's UTM zone.
    projection = Transformer.from_crs(4269, 26910, always_xy=True)
    cx, cy = projection.transform(-122.946, 48.565)

    def project(x, y):
        east, north = projection.transform(x, y)
        return 360 + (east - cx) / METRES_PT, 216 - (north - cy) / METRES_PT

    geometry = {f["id"]: transform(shape(f["geometry"]), project, interleaved=False)
                for f in collection["features"]}
    frame = box(0, 0, 720, 432)
    land = geometry["land"].intersection(frame)
    if any(p.interiors for p in land.geoms) or not frame.contains(geometry["crossing"]):
        raise ValueError("Unexpected island topology")
    stops = []
    for key, name in TERMINALS.items():
        x, y = geometry[key].coords[0]
        dx, dy = OFFSETS[key]
        stops.append(dict(id=key, name=name, x=x, y=y, left=x+dx, baseline=y+dy,
                          island=("San Juan" if key == "friday-harbor" else name) + " Island"))
    # This schematic direction cue is editorial ink. It is never added to the source network.
    orcas = geometry["orcas"].coords[0]
    departure = dict(
        path=[orcas, (363, 85), (357, 87), (335, 85)],
        head=[(326.82, 84.32), (338, 80), (337, 91)],
        legend="Orcas to Friday Harbor · direct departure west (schematic)",
        basis="Local review, corroborated by WSDOT Ferry Routes, San Juan Islands, object 16",
    )
    return dict(departure=departure, profile=spec["style"]["profile_id"], crs="EPSG:26910", denominator=75000,
                palette=spec["style"]["palette"], frame=[720, 432], bar=2000/METRES_PT,
                land=[list(p.exterior.coords) for p in land.geoms],
                paths=[list(line.coords) for line in geometry["crossing"].geoms], stops=stops,
                island_names=[(33, 398, "S A N   J U A N   I S L A N D"), (402, 37, "O R C A S   I S L A N D"),
                              (273, 195, "S H A W   I S L A N D"), (476, 343, "L O P E Z   I S L A N D")])
