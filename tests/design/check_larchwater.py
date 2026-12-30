"""Local design-study smoke checks. These do not grant QA acceptance."""
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import sys
from zipfile import ZipFile
import json

import geopandas as gpd
import numpy as np
from PIL import Image
from pypdf import PdfReader
from shapely.geometry import box,Point


def check(directory):
    manifest=json.loads((directory/"manifest.json").read_text())
    for name,expected in manifest["sha256"].items():
        assert sha256((directory/name).read_bytes()).hexdigest()==expected,name
    pdf=PdfReader(directory/"Larchwater.pdf")
    assert len(pdf.pages)==3
    for page in pdf.pages:
        assert abs(float(page.mediabox.width)*25.4/72-340)<.25
        assert abs(float(page.mediabox.height)*25.4/72-248)<.25
    with ZipFile(directory/"Larchwater.qgz") as archive:
        xml=archive.read("Larchwater.qgs")
        assert b"/Users/" not in xml and b"./larchwater.gpkg" in xml
    labels=json.loads((directory/"labels.json").read_text())
    for key in ["survey","atlas","night"]:
        with Image.open(directory/(key+".png")) as img:
            img.load()
            assert img.size==(3200,2000)
        boxes=[]
        for name,(x,y,w,h) in labels[key]:
            extent=box(x,y,x+w,y+h)
            assert box(0,0,1600,1000).covers(extent)
            boxes.append((name,extent))
        for (name,a),(name2,b) in combinations(boxes,2):
            assert a.disjoint(b),(key,name,name2)
        print(key,len(boxes),"non-overlapping label bounds")
    layers={}
    for name,n in manifest["counts"].items():
        g=layers[name]=gpd.read_file(directory/"larchwater.gpkg",layer=name)
        assert len(g)==n and g.is_valid.all(),name
    trail=layers["trail"].geometry[0]
    lake=layers["lake"].geometry[0]
    assert trail.is_simple and trail.disjoint(lake)
    assert all(r.disjoint(lake) for r in layers["roads"].geometry)
    for layer,place,point in [("summits","Kestrel Tor",-1),("villages","Alderford",0)]:
        frame=layers[layer]
        feature=frame[frame.name==place].geometry.iloc[0]
        assert feature.distance(Point(trail.coords[point]))<.001
    with Image.open(directory/"elevation.tif") as geotiff:
        z=np.array(geotiff)
        assert z.shape==(1000,1600) and np.isfinite(z).all()
    for _,peak in layers["summits"].iterrows():
        x,y=peak.geometry.coords[0]
        assert round(z[1000-round(y/10),round(x/10)])==peak.height_m
    uphill=[]
    for line in layers["streams"].geometry:
        xy=np.asarray(line.coords)
        heights=z[np.clip(1000-xy[:,1]/10,0,999).astype(int),np.clip(xy[:,0]/10,0,1599).astype(int)]
        uphill.append(float(max(heights-np.minimum.accumulate(heights))))
    assert max(uphill) < .01, max(uphill)
    print("Maximum local elevation reversal at stream vertices (m)",max(uphill))
    print("Source geometry, elevations, project references, label bounds and document dimensions checked.")


if __name__=="__main__":
    check(Path(sys.argv[1]))
