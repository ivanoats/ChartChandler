# SPDX-License-Identifier: GPL-3.0-only
"""Survey guide plate adapter for north-up metre grids. Run with QGIS Python."""
import json
import math
from pathlib import Path
import sys

import numpy as np
from osgeo import gdal, ogr
from qgis.PyQt.QtCore import Qt, QPointF, QRectF
from qgis.PyQt.QtGui import (QColor, QFont, QGuiApplication, QImage, QPainter,
                             QPainterPath, QPen, QPolygonF, QTransform)
from shapely import from_wkb, STRtree
from shapely.affinity import affine_transform
from shapely.geometry import Point, Polygon, box

from typefaces import SANS, SERIF

INK = "#163c35"
PAPER = "#fffdf4"
TRAIL = "#ce4227"
BANK = "#326f91"
CONTOUR = "#92532b"
RIM = "#925f3d"


def tint(dem):
    """A warmer and more strongly modelled relief for the unlettered cover."""
    with gdal.Open(dem) as ds:
        h = ds.ReadAsArray().astype("f")
        cell = ds.GetGeoTransform()[1]
    y, x = np.gradient(h / cell)
    light = (.56*y + .68*x + .8) / np.sqrt(1.414*(x*x+y*y+1)) - .67
    stops = [300, 420, 650, 900, 1120, 1500]
    ramp = [[129,170,126], [167,192,134], [109,158,123], [177,177,115],
            [222,171,110], [248,239,208]]
    rgb = np.dstack([np.interp(h, stops, channel) for channel in zip(*ramp)])
    rgb += light[..., None] * [128,125,102]
    data = np.ascontiguousarray(np.clip(rgb,0,255),dtype=np.uint8)
    height, width = h.shape
    return QImage(data.data,width,height,3*width,QImage.Format.Format_RGB888).copy()


def read_layers(path):
    layers = {}
    with ogr.Open(path, 0) as source:
        for layer in source:
            layers[layer.GetName()] = [
                (f["name"], f["height_m"], from_wkb(bytes(f.GetGeometryRef().ExportToWkb())))
                for f in layer]
    return layers


def points(seq):
    return QPolygonF([QPointF(x,y) for x,y in seq])


def text_path(name, size, bold, italic, tracking):
    face = QFont(SERIF if italic else SANS)
    face.setBold(bold)
    face.setItalic(italic)
    face.setPixelSize(size)
    face.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, tracking)
    path = QPainterPath()
    path.addText(QPointF(0,0),face,name)
    return path


class Plate:
    def __init__(self, frame, size, bounds, layers, background, kind, edition=1):
        self.kind = kind
        self.revised = edition == 2
        self.screen = []
        self.scale = size[0]/(frame[2]-frame[0])
        w,h = size
        self.canvas = QImage(w,h,QImage.Format.Format_RGB32)
        self.canvas.setDotsPerMeterX(11811)
        self.canvas.setDotsPerMeterY(11811)
        self.p = p = QPainter(self.canvas)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        x0,y0,x1,y1 = frame
        scale = w/(x1-x0)
        if abs(h/(y1-y0)/scale-1) > 1e-5:
            raise ValueError("Map frame changes aspect ratio")
        self.matrix = [scale,0,0,-scale,-x0*scale,y1*scale]
        a,b,c,d = bounds
        p.drawImage(QRectF((a-x0)*scale,(y1-d)*scale,(c-a)*scale,(d-b)*scale),background)
        # Stable rank in source order encodes road and channel classes.
        # Retain ranks for off-page features so widths match adjoining plates.
        self.layers = {
            k:[(name,z,affine_transform(g,self.matrix)) for name,z,g in rows
               if k in {"streams","roads","parcels"} or g.intersects(box(*frame))]
            for k,rows in layers.items()}
        self.allowed = box(16,16,w-16,h-16)
        self.occupied = []
        self.labels = []
        self.overview = kind in {"overview", "locator"}
        self.cover = kind == "cover"

    def stroke(self, coords, ink, width, alpha=1):
        color = QColor(ink)
        color.setAlphaF(alpha)
        pen = QPen(color,width)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        self.p.setPen(pen)
        self.p.drawPolyline(points(coords))

    def fill(self, coords, ink, alpha=1):
        color = QColor(ink)
        color.setAlphaF(alpha)
        self.p.setPen(Qt.PenStyle.NoPen)
        self.p.setBrush(color)
        self.p.drawPolygon(points(coords))

    def base(self):
        layers = self.layers
        if not self.overview and not self.cover:
            for i,(_,_,f) in enumerate(layers["parcels"]):
                self.fill(f.exterior.coords, ("#edcf89","#c3ce7a")[i%2], .54)
        if not self.overview:
            for _,z,chain in layers["contours"]:
                if z%40:
                    continue
                major = z%200 == 0
                self.stroke(chain.coords,CONTOUR,2.7 if major else 1.55,
                            (.65 if major else .41)*(.56 if self.cover else 1))
        factor = .52 if self.kind == "overview" else 1
        for i,(name,_,g) in enumerate(layers["streams"]):
            if self.kind == "locator" and not name:
                continue
            width = (24 if i==0 else 15 if i==1 else 6 if name else 3.2)*factor
            if i<2:
                self.stroke(g.coords,BANK,width+3*factor)
            self.stroke(g.coords,("#338da0" if self.cover else "#95c9df") if i<2 else "#3e89ab",width)
        for _,_,lake in layers["lake"]:
            if self.cover:
                path = QPainterPath()
                for ring in [lake.exterior,*lake.interiors]:
                    path.addPolygon(points(ring.coords))
                self.p.fillPath(path,QColor("#338da0"))
            for ring in [lake.exterior,*lake.interiors]:
                self.stroke(ring.coords,BANK,3.4*factor)
        if self.cover:
            return
        if not self.overview:
            for _,_,g in layers["streets"]:
                self.stroke(g.coords,RIM,6,.69)
                self.stroke(g.coords,PAPER,4)
        for inner in [False,True]:
            for i,(_,_,road) in enumerate(layers["roads"]):
                if self.kind == "locator" and i > 1:
                    continue
                color = ("#fbc568" if i==0 else PAPER) if inner else RIM
                width = (13 if i==0 else 7) if inner else (19 if i==0 else 11)
                self.stroke(road.coords,color,width*factor)
        if not self.overview:
            for _,_,block in layers["buildings"]:
                self.fill(block.exterior.coords,"#55453a", .78)
        self.trail = layers["trail"][0][2]
        outer, inner = (16,9) if self.overview else (20,12)
        if self.revised:
            outer, inner = ((31,18) if self.kind == "locator" else
                            (17,10) if self.overview else (23,13))
        self.stroke(self.trail.coords,PAPER,outer)
        self.stroke(self.trail.coords,TRAIL,inner)
        self.barriers = STRtree([g for _,_,g in layers["streams"]])

    def place(self,text,size,candidates,*,ink=INK,bold=False,italic=False,
              spacing=0,halo=5,marker=False,role=None):
        path = text_path(text,size,bold,italic,spacing)
        rect = path.boundingRect()
        for x,y,angle,align in candidates:
            anchor = {"left":rect.left(),"center":rect.center().x(),"right":rect.right()}[align]
            move = QTransform().translate(x,y).rotate(angle).translate(-anchor,-rect.center().y())
            shape = move.map(path)
            r = shape.boundingRect()
            area = box(r.left(),r.top(),r.right(),r.bottom())
            if not self.allowed.contains(area):
                continue
            if not marker and (self.trail.distance(area)<17 or any(
                    area.distance(g)<14 for g in self.occupied)):
                continue
            if self.revised and role == "roads":
                corners = [move.map(p) for p in (rect.topLeft(),rect.topRight(),
                                                  rect.bottomRight(),rect.bottomLeft())]
                footprint = Polygon([(p.x(),p.y()) for p in corners])
                if len(self.barriers.query(footprint.buffer(8),predicate="intersects")):
                    continue
            if halo:
                pen = QPen(QColor(255,253,244,228),2*halo)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                self.p.strokePath(shape,pen)
            self.p.fillPath(shape,QColor(ink))
            self.labels.append([text,[round(n,2) for n in r.getRect()]])
            if self.revised and self.kind == "full" and role:
                self.screen.append(dict(text=text, role=role, angle=round(angle,2),
                                        u=round(r.center().x(),2),v=round(r.center().y(),2)))
            self.occupied.append(area)
            return True
        return False

    def markers(self, stops):
        def adjacent(x,y,r):
            for dx,dy,a in [(r,0,"left"),(-r,0,"right"),(0,r+18,"center"),
                            (0,-r-18,"center"),(r,r,"left"),(-r,r,"right"),
                            (r,-r,"left"),(-r,-r,"right")]:
                yield x+dx,y+dy,0,a
        for i,stop in enumerate(stops,1):
            pt = affine_transform(Point(stop["x"],stop["y"]),self.matrix)
            if not self.allowed.contains(pt):
                continue
            x,y = pt.coords[0]
            self.p.setBrush(QColor(TRAIL))
            self.p.setPen(QPen(QColor(PAPER),6))
            self.p.drawEllipse(QPointF(x,y),27,27)
            if self.kind == "locator":
                continue
            self.place(str(i),35,[(x,y,0,"center")],ink=PAPER,bold=True,halo=0,marker=True)
            self.occupied.append(pt.buffer(30))
            if not self.place(stop["name"],40 if self.overview else 48,
                              adjacent(x,y,46),bold=True,halo=7):
                raise ValueError(f"Unable to place waypoint {i}")
        if self.kind=="locator":
            return
        for layer in ["villages","summits"]:
            for name,z,pt in self.layers[layer]:
                if any(s["name"]==name for s in stops) or not self.allowed.contains(pt):
                    continue
                x,y = pt.coords[0]
                if self.overview and z:
                    continue
                if self.place(f"{name}  {z:,} m" if z else name,
                              32 if self.overview else 36 if z else 43,adjacent(x,y,29),bold=True,role=layer):
                    if self.revised and self.kind == "full":
                        self.screen[-1].update(u=x,v=y)
                    if z:
                        self.fill([(x-15,y+12),(x,y-16),(x+15,y+12)],INK)
                    else:
                        self.p.setPen(QPen(QColor(INK),6))
                        self.p.setBrush(QColor(PAPER))
                        self.p.drawEllipse(QPointF(x,y),11,11)
                    self.occupied.append(pt.buffer(18))

    def names(self):
        for name,_,lake in self.layers["lake"]:
            local = lake.intersection(self.allowed)
            if local.area < 30000:
                continue
            centre = local.centroid
            corners = list(local.minimum_rotated_rectangle.exterior.coords)
            a,b = max(zip(corners,corners[1:]),key=lambda pair:math.dist(*pair))
            direction = math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))
            angle = (direction+90)%180-90
            self.place(name,40 if self.overview else 69,
                       [(centre.x,centre.y,angle,"center")],ink="#145778",italic=True,
                       spacing=4 if self.overview else 9,halo=0,role="lake")
        if self.overview:
            return
        # Index numbers must not be mistaken for road or stream annotations.
        banks = STRtree([g for key in ("streams","lake","roads") for _,_,g in self.layers[key]])
        order = ["roads","streams","contours"] if self.revised else ["streams","roads","contours"]
        for key in order:
            contour = key=="contours"
            water = key=="streams"
            previous = []
            for name,z,g in self.layers[key]:
                if contour:
                    if z%200:
                        continue
                    name = str(z)
                if not name:
                    continue
                width = len(name)*18
                options = []
                for d in np.arange(width*.5,g.length-width*.5,48):
                    pt = g.interpolate(d)
                    if not self.allowed.contains(pt):
                        continue
                    a,b = (g.interpolate(d+u) for u in (-width*.5,width*.5))
                    angle = (math.degrees(math.atan2(b.y-a.y,b.x-a.x))+90)%180-90
                    if abs(angle)>74 or a.distance(b)<.86*width:
                        continue
                    score = a.distance(b)/width - abs(angle)/550
                    if self.revised and not contour:
                        score -= pt.distance(self.trail)/4000
                    options.append((-score,pt.x,pt.y,angle))
                for _,x,y,angle in sorted(options):
                    if contour and len(banks.query(box(x-47,y-47,x+47,y+47),predicate="intersects")):
                        continue
                    if contour and any(math.hypot(x-a,y-b)<425 for a,b in previous):
                        continue
                    theta = math.radians(angle)
                    choices = [(x-math.sin(theta)*d,y+math.cos(theta)*d,angle,"center")
                               for d in ([0] if contour else [-38,38,-55,55,-76,76] if self.revised else [-38,38])]
                    if self.place(name,(33 if contour else 38 if water else 35) if self.revised else (29 if contour else 36 if water else 31),
                                  choices,ink="#744127" if contour else "#135a80" if water else INK,
                                  italic=water,bold=not water,halo=4,role=key):
                        if not contour:
                            break
                        previous.append((x,y))

    def distance_marks(self):
        # Reference the particular bends discussed in the route notes and profile.
        for km in self.landmarks:
            at = km*1000*self.scale
            if at >= self.trail.length:
                continue
            pt = self.trail.interpolate(at)
            if not self.allowed.contains(pt):
                continue
            x,y = pt.coords[0]
            for dx,dy in [(80,-45),(-80,45),(-80,-45),(80,45),(0,-70),(0,72)]:
                align = "left" if dx>0 else "right" if dx<0 else "center"
                if self.place(f"{km} km",38,[(x+dx,y+dy,0,align)],ink="#842e1a",
                              bold=True,halo=6):
                    end=(x+dx*.88,y+dy*.88)
                    for c,w in [(PAPER,7),(INK,3)]:
                        self.stroke([(x,y),end],c,w)
                    for radius,fill in [(13,PAPER),(11,INK),(7,TRAIL)]:
                        self.p.setPen(Qt.PenStyle.NoPen)
                        self.p.setBrush(QColor(fill))
                        self.p.drawEllipse(QPointF(x,y),radius,radius)
                    self.occupied.append(pt.buffer(12))
                    break

    def draw(self, stops, destination, landmarks=()):
        self.landmarks = landmarks
        try:
            self.base()
            if not self.cover:
                if self.revised and self.kind == "full":
                    clean = self.canvas.copy()
                    p = QPainter(clean)
                    p.setRenderHint(QPainter.RenderHint.Antialiasing)
                    p.setBrush(QColor(TRAIL))
                    p.setPen(QPen(QColor(PAPER),6))
                    for stop in stops:
                        loc = affine_transform(Point(stop["x"],stop["y"]),self.matrix)
                        p.drawEllipse(QPointF(loc.x,loc.y),27,27)
                    p.end()
                    if not clean.save("context.png"):
                        raise OSError("context.png")
                self.markers(stops)
                if self.kind in {"west","east"} and self.revised:
                    self.distance_marks()
                if self.kind != "locator":
                    self.names()
        finally:
            self.p.end()
        if not self.canvas.save(destination):
            raise OSError(destination)
        return self.labels


def render(plan):
    gdal.UseExceptions()
    ogr.UseExceptions()
    layers = read_layers(plan["gpkg"])
    frames = plan["frames"]
    base = QImage(plan["background"])
    if base.isNull():
        raise ValueError("Missing relief")
    # Keep identical source ranks and tints on both sides of a join.
    cover = tint(plan["dem"])
    if cover.size() != base.size():
        raise ValueError("DEM and north-up relief must share a grid")
    painter = QPainter(base)
    painter.setOpacity(.17)
    painter.drawImage(0,0,cover)
    painter.end()
    labels = {}
    detail = tuple(round(n*300) for n in plan["frame_in"])
    grid = base.width(), base.height()
    large = tuple(n*3 for n in grid)
    sheets = [("overview",grid), ("west",detail), ("east",detail),
              ("full",large), ("cover",large)]
    if plan.get("edition") == 2:
        sheets.append(("locator",large))
    for key,size in sheets:
        if plan.get("medium") == "web" and key not in {"full","locator"}:
            continue
        image = cover if key=="cover" else base
        sheet = Plate(frames.get(key,frames["full"]),size,frames["full"],layers,image,key,plan.get("edition",1))
        if sheet.revised and key in {"west","east"}:
            edge = 0 if key == "east" else size[0]
            row = plan["continuation_y_pt"] * 300/72
            sheet.occupied.append(box(edge-35*300/72,row-20*300/72,edge+35*300/72,row+8*300/72))
        labels[key] = sheet.draw(plan["stops"],key+".png",plan.get("landmarks_km",()))
        if sheet.screen:
            Path("screen.json").write_text(json.dumps(sheet.screen,ensure_ascii=False))
    Path("labels.json").write_text(json.dumps(labels,indent=2,ensure_ascii=False))


if __name__ == "__main__":
    app = QGuiApplication([])
    render(json.loads(Path(sys.argv[1]).read_bytes()))
