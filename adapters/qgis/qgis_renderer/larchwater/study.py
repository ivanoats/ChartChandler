# SPDX-License-Identifier: GPL-3.0-only
"""Larchwater Basin, a bounded study outside production approval and QA."""
from hashlib import sha256
import json
from pathlib import Path

import contourpy
import numpy as np
from osgeo import gdal, ogr
from scipy import ndimage as ndi
from shapely.geometry import LineString
from qgis.core import Qgis
from qgis.PyQt.QtGui import QImage, QPainter, QPageSize, QPageLayout, QPdfWriter
from qgis.PyQt.QtCore import Qt, QSizeF, QMarginsF

from drawing import Draw, STYLES
from exchange import export, project
from landscape import W,H,water,network,settlement,relief,scenery,condition
from typefaces import SANS, SERIF



def heading(plate,number,km):
    """340 × 248 mm sheets with a 320 × 200 mm map frame."""
    p=plate.p
    s=plate.style
    p.fillRect(0,0,1700,1240,Qt.GlobalColor.white)
    def text(x,y,msg,size=18,**kwargs):
        plate.label(x,y,msg,size,c="#182f2d",font=kwargs.pop("font",SANS),
                    radius=0,align=kwargs.pop("align","left"),**kwargs)
    text(50,44,"CHART CHANDLER    /    FICTIONAL GEOGRAPHY",15,bold=True,track=2)
    text(50,91,"Larchwater Basin",45,font=SERIF)
    text(1650,43,f"PLATE   0{number}   /   03",16,bold=True,track=2,align="right")
    text(1650,90,s["title"],33,align="right",bold=True)
    plate.line([(53,1162),(105,1162)],s["rail"],12)
    plate.line([(53,1162),(105,1162)],s["trail"],6)
    text(120,1162,f"Larchwater Trail   ·   {km:.1f} km",19,bold=True)
    plate.line([(473,1162),(514,1162)],s['rim'],9)
    plate.line([(473,1162),(514,1162)],s['main'],5)
    text(530,1162,"Valley Road")
    plate.surface([(704,1168),(711,1154),(718,1168)],"#182f2d")
    text(730,1162,"Summit")
    if plate.atlas:
        text(872,1162,"300 m")
        for i,c in enumerate(["#bacfa2","#cedfa7","#a7c78c","#9db276","#d6bf81","#d49d67","#e3d3b2","#fffef5"]):
            plate.surface([(940+i*19,1152),(959+i*19,1152),(959+i*19,1172),(940+i*19,1172)],c)
        text(1105,1162,"1,500 m")
    else:
        text(872,1162,"100 m contours   /   2 km trail marks" if plate.night else "40 m contours   /   200 m index")
    text(1373,1161,"1 : 50,000",19,bold=True,align="right")
    plate.line([(1420,1162),(1620,1162)],"#182f2d",2,rounded=False)
    for i in range(3):
        x=1420+i*100
        plate.line([(x,1154),(x,1170)],"#182f2d",2)
        text(x,1190,["0","1","2 km"][i],15,align="center")
    text(50,1202,"North up    /    Synthetic terrain and features    /    Design proof only    /    Not for navigation",16)


def main():
    gdal.UseExceptions()
    ogr.UseExceptions()
    lake,_=water()
    streams=network(lake)
    z,wet,forest=relief(lake,streams)
    z,streams=condition(z,wet,streams)
    routes,trail,streets,buildings,fields=settlement(lake,streams)
    grid=contourpy.contour_generator(np.arange(W)+.5,np.arange(H)+.5,ndi.gaussian_filter(z,3.0))
    contours={i:[LineString(pts).simplify(.65) for pts in grid.lines(i) if len(pts)>18]
              for i in range(320,1460,20) if i%40==0 or i%100==0}
    layers=(lake,streams,routes,trail,streets,buildings,fields,contours)
    counts=export(z,*layers)
    pdf=QPdfWriter("Larchwater.pdf")
    pdf.setResolution(254)
    pdf.setTitle("Larchwater Basin · Three cartographic studies")
    pdf.setCreator("Chart Chandler")
    pdf.setPageSize(QPageSize(QSizeF(340,248),QPageSize.Unit.Millimeter,"Larchwater",
                              QPageSize.SizeMatchPolicy.ExactMatch))
    pdf.setPageMargins(QMarginsF(0,0,0,0),QPageLayout.Unit.Millimeter)
    print("Page in device pixels",pdf.width(),pdf.height())
    book=QPainter(pdf)
    labels={}
    try:
        for i,key in enumerate(STYLES,1):
            back=scenery(z,wet,forest,key)
            image=QImage(W*2,H*2,QImage.Format.Format_RGB32)
            image.setDotsPerMeterX(10000)
            image.setDotsPerMeterY(10000)
            painter=QPainter(image)
            painter.scale(2,2)
            plate=Draw(painter,key)
            try:
                plate.draw(lake,streams,z,routes,trail,streets,buildings,fields,contours,back)
            finally:
                painter.end()
            if not image.save(key+".png"):
                raise RuntimeError(key)
            image.scaledToWidth(1200,Qt.TransformationMode.SmoothTransformation).save(key+"-small.png")
            labels[key]=plate.labels
            if i>1:pdf.newPage()
            book.save()
            book.scale(2,2)
            page=Draw(book,key)
            heading(page,i,trail.length/100)
            book.translate(50,130)
            page.draw(lake,streams,z,routes,trail,streets,buildings,fields,contours,back)
            book.restore()
    finally:
        book.end()
    del pdf
    project(counts, STYLES)
    Path("labels.json").write_text(json.dumps(labels,indent=2))
    files={p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(Path.cwd().iterdir()) if p.is_file()
           and p.suffix in {".qgz",".tif",".gpkg",".png",".pgw",".pdf",".html",".json",".xml"}}
    manifest=dict(title="Larchwater Basin",purpose="Unapproved synthetic design comparison",
                  extent_m=[0,0,16000,10000],crs="Local engineering grid",
                  qgis=Qgis.QGIS_VERSION,gdal=gdal.VersionInfo("RELEASE_NAME"),
                  trail_length_m=round(trail.length*10,2),lake_area_km2=round(lake.area/10000,4),
                  counts=counts,styles=STYLES,sha256=files)
    Path("manifest.json").write_text(json.dumps(manifest,indent=2))
    return dict(qgis=manifest["qgis"], gdal=manifest["gdal"])
