# SPDX-License-Identifier: GPL-3.0-only
"""Paint a local design plate from the same feature set at any device scale."""
import math
import numpy as np
from qgis.PyQt.QtCore import Qt, QPointF, QRectF
from qgis.PyQt.QtGui import (QBrush,QPainter,QPainterPath,QImage,QPen,QFont,
                             QPolygonF,QColor)
from landscape import W, H, PEAKS, VILLAGES, box, Point, unary_union

STYLES = {
    "survey":dict(title="Field survey",ink="#203728",paper="#fffbed",forest="#4c7540",
        shore="#3078a0",water="#20648b",trail="#d53817",rail="#fffdf1",main="#ffcb68",
        rim="#925c31",lane="#fffdf1",house="#544437",minor="#4887a9",index="#975d35",
        font="Avenir Next", peak="Avenir Next",lake="#12547d",width=5.1),
    "atlas":dict(title="Relief atlas",ink="#272f21",paper="#f9f2d7",forest="#41542f",
        shore="#14647c",water="#125572",trail="#692247",rail="#fff5dc",main="#f9e8bb",
        rim="#905133",lane="#f6e6b9",house="#7d4433",minor="#2c8295",index="#845738",
        font="Georgia",peak="Georgia",lake="#f4f5d9",width=4.8),
    "night":dict(title="Night trail",ink="#f4f1de",paper="#142737",forest="#b3cbc4",
        shore="#67d7da",water="#9de4ed",trail="#ffd455",rail="#122334",main="#bdccd0",
        rim="#122439",lane="#839aa6",house="#bfccca",minor="#54b4cb",index="#9eb3b9",
        font="Avenir Next",peak="Avenir Next",lake="#ddffff",width=6.0),
}


def poly(points):
    return QPolygonF([QPointF(float(x),float(y)) for x,y in points])


def color(c,alpha):
    value=QColor(c)
    value.setAlphaF(alpha)
    return value


class Draw:
    def __init__(self,painter,kind):
        self.p=painter
        self.style=STYLES[kind]
        self.kind=kind
        self.night=kind=="night"
        self.atlas=kind=="atlas"
        self.ink=self.style["ink"]
        self.paper=self.style["paper"]
        self.labels=[]

    def pen(self,c,width=1,alpha=1,rounded=True):
        if not c:
            self.p.setPen(Qt.PenStyle.NoPen)
        else:
            a=QPen(color(c,alpha),width)
            a.setCapStyle(Qt.PenCapStyle.RoundCap if rounded else Qt.PenCapStyle.FlatCap)
            a.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            self.p.setPen(a)

    def line(self,points,c,w=1,alpha=1,rounded=True):
        self.pen(c,w,alpha,rounded)
        self.p.drawPolyline(poly(points))

    def surface(self,points,c,alpha=1,edge=None,w=1):
        self.pen(edge,w)
        self.p.setBrush(QBrush(color(c,alpha)))
        self.p.drawPolygon(poly(points))
        self.p.setBrush(Qt.BrushStyle.NoBrush)

    def dot(self,x,y,r,fill,stroke,width=1):
        self.pen(stroke,width)
        self.p.setBrush(QBrush(QColor(fill)))
        self.p.drawEllipse(QPointF(x,y),r,r)
        self.p.setBrush(Qt.BrushStyle.NoBrush)

    def label(self,x,y,name,size,*,font=None,bold=False,italic=False,c=None,halo=None,
              radius=3,alpha=.86,align="center",rotate=0,track=0):
        face = QFont(font or self.style["font"])
        face.setPixelSize(size)
        face.setBold(bold)
        face.setItalic(italic)
        face.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,track)
        path = QPainterPath()
        path.addText(QPointF(0,0),face,name)
        rect=path.boundingRect()
        anchor={"left":rect.left(),"center":rect.center().x(),"right":rect.right()}[align]
        self.p.save()
        self.p.translate(x,y)
        self.p.rotate(rotate)
        self.p.translate(-anchor,-rect.center().y())
        if radius:
            self.pen(halo or self.paper, radius*2, alpha)
            self.p.drawPath(path)
        self.p.fillPath(path,QBrush(QColor(c or self.ink)))
        bounds=self.p.transform().mapRect(rect)
        self.labels.append((name,[round(v/2,1) for v in bounds.getRect()]))
        self.p.restore()

    def draw(self,lake,streams,z,roads,trail,streets,houses,fields,contours,back):
        s=self.style
        p=self.p
        p.save()
        p.setClipRect(QRectF(0,0,W,H))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        img=QImage(back.data,W,H,3*W,QImage.Format.Format_RGB888)
        p.drawImage(0,0,img)
        if not self.night:
            for i,f in enumerate(fields):
                self.surface(f.exterior.coords,["#e6d699","#b6c579","#f3e6ad","#b4cc90"][i%4],
                             .45 if not self.atlas else .26)
        if not self.atlas:
            for h,chains in contours.items():
                if self.night and h%100 or not self.night and h%40:continue
                major=h%200==0
                for chain in chains:
                    self.line(chain.coords,s['index'],1.13 if major else .67,
                              (.38 if major else .2) if self.night else (.63 if major else .39))
        for _,(line,a,b,width) in streams[::-1]:
            if width>=5:
                self.line(line.coords,s["shore"],width+1.8)
                self.line(line.coords,["#9bcee4","#48aebc","#227a99"][list(STYLES).index(self.kind)],width)
            else:
                self.line(line.coords,s["minor"],width*(.80 if self.atlas else .92),
                          1 if width>=2 else (.61 if self.night else .87))
        for ring in [lake.exterior,*lake.interiors]:
            self.line(ring.coords,s["shore"],1.6)

        for r in streets:
            self.line(r.coords,s["rim"],2.45,.6)
            self.line(r.coords,s["lane"],1.65)
        for i,(_,r) in enumerate(roads):
            self.line(r.coords,s["rim"],8.6 if i==0 else 4.8,.94)
        for i,(_,r) in enumerate(roads):
            self.line(r.coords,s['main'] if i==0 else s["lane"],5.5 if i==0 else 3.1)
        for b in houses:
            self.surface(b.exterior.coords,s['house'],.82 if not self.night else .68)
        for i,(_,r) in enumerate(roads):
            for _,(stream,_,_,width) in streams[:8]:
                if width<2.2:continue
                cross=r.intersection(stream)
                if cross.is_empty or cross.geom_type!='Point':continue
                at=r.project(cross)
                half=width*.5+4
                ab=[r.interpolate(max(0,at+sign*half)).coords[0] for sign in (-1,1)]
                self.line(ab,self.ink,10 if i==0 else 7,rounded=False)
                self.line(ab,s['main'] if i==0 else s['lane'],6 if i==0 else 3.4,rounded=False)
        self.line(trail.coords,s["rail"],s["width"]+4,.97)
        self.line(trail.coords,s["trail"],s["width"])
        self.names(z)
        obstacles=[box(x,y,x+w,y+h).buffer(9) for _,(x,y,w,h) in self.labels]
        occupied = unary_union([lake,trail,*[g for _,g in roads],*[g for _,(g,*_) in streams],*obstacles])
        if self.kind=="survey":
            # Place elevation figures on relatively straight stretches of index lines.
            placed=[]
            for height,chains in contours.items():
                if height % 200:continue
                for chain in sorted(chains,key=lambda g:-g.length):
                    for u in np.arange(32,chain.length-32,61):
                        pt=chain.interpolate(u)
                        x,y=pt.coords[0]
                        if not (42<x<W-42 and 38<y<H-38) or occupied.distance(pt)<21:
                            continue
                        if any(pt.distance(prev)<155 for prev in placed):continue
                        a,b=(chain.interpolate(v) for v in (u-17,u+17))
                        if a.distance(b)<33:continue
                        rot=(math.degrees(math.atan2(b.y-a.y,b.x-a.x))+90)%180-90
                        if abs(rot)>65:continue
                        self.label(x,y,str(height),13,font="Avenir Next",c="#7c4d25",
                                   radius=2,bold=True,rotate=rot)
                        placed.append(pt)
        elif self.night:
            for km in range(2,14,2):
                marker=trail.interpolate(km*100)
                x,y=marker.coords[0]
                self.dot(x,y,5,s["rail"],s["trail"],2.5)
                for dx,dy in [(0,-23),(0,23),(-32,0),(32,0),(-25,-21),(25,21)]:
                    around=box(x+dx-20,y+dy-7,x+dx+20,y+dy+7)
                    if not around.intersects(occupied):
                        self.label(x+dx,y+dy,f"{km} km",13,c=s["trail"],bold=True,radius=3)
                        break
                else:
                    self.label(x+18,y+29,f"{km} km",13,c=s["trail"],bold=True,radius=3)
        p.restore()

    def names(self,z):
        s=self.style
        water=s["water"]
        # Directly associate names with their features at the target print size.
        self.label(946,424,"Larchwater",36 if not self.night else 33,
                   font="Georgia" if not self.night else "Avenir Next",
                   italic=not self.night,rotate=-19,track=3.8,c=s["lake"],radius=0)
        self.label(793,506,"Skerry I.",14,italic=True,rotate=-14,c=s['lake'],radius=0)
        self.label(1095,390,"Tern I.",14,italic=True,rotate=-14,c=s['lake'],radius=0)
        for x,y,text,angle in [(180,275,"Wren Creek",41),(384,240,"Sable Creek",71),
                (900,133,"Fern Burn",-68),(1412,164,"North Fork",-38),
                (540,794,"Tern Beck",34),(976,839,"Mica Brook",-78),
                (1386,643,"Split Creek",43),(132,682,"Larchwater River",-17)]:
            self.label(x,y,text,19 if 'River' in text or 'Fork' in text else 16,
                       italic=True,font="Georgia",rotate=angle,c=water,track=1.3,radius=2.6)
        for x,y,text,angle in [(526,191,"THE RAMPARTS",-19),(1271,803,"SPLIT RIDGE",-53),
                                (749,679,"LARCHWOOD",10)]:
            self.label(x,y,text,18 if not self.atlas else 21,c=s["forest"],font=s["peak"],
                       track=4,rotate=angle,radius=2.1,alpha=.61)
        for i,(name,x,y) in enumerate(PEAKS):
            level=round(z[y,x])
            if i in (0,1,2,4):
                tx,align=x+18,"left"
            else:
                tx,align=x-18,"right"
            self.surface([(x-8,y+6),(x,y-9),(x+8,y+6)],self.ink,edge=self.paper,w=2)
            self.label(tx,y-5,name,21 if self.atlas else 19,bold=True,align=align,font=s["peak"])
            self.label(tx,y+17,f"{level:,} m",15,align=align,font="Avenir Next",bold=True)
        for i,((name,x,y),(tx,ty)) in enumerate(zip(VILLAGES,[(300,721),(915,621),(1388,363)])):
            if i:self.dot(x,y,5.5,self.paper,self.ink,3)
            self.label(tx,ty,name,29 if i==0 else 24,bold=True,track=.3,radius=4)
        for x,y,value in [(91,804,"12"),(754,580,"12"),(1515,187,"12")]:
            self.p.setBrush(QBrush(QColor(self.paper)))
            self.pen(self.ink,1.8)
            self.p.drawRoundedRect(QRectF(x-15,y-11,30,22),5,5)
            self.p.setBrush(Qt.BrushStyle.NoBrush)
            self.label(x,y,value,14,font="Avenir Next",bold=True,radius=0)
        if not self.night:
            for x,y,name,angle in [(645,639,"Valley Road",-12),(885,885,"Landing Rd",75),
                                (242,481,"Sable Rd",45),(1476,505,"Split Road",-9)]:
                self.label(x,y,name,14,rotate=angle,track=.8,bold=True,radius=2)
        self.line([(579,475),(590,523)],self.paper,3.4,.86)
        self.line([(579,475),(590,523)],self.ink,1.15)
        self.dot(354,645,9,s["trail"],s["rail"],3.2)
        self.dot(354,645,3.2,s["rail"],s["rail"])
        for x,y,name,tx,ty in [(591,531,"West Narrows",571,461),
                               (836,283,"Fern Bridge",799,257)]:
            self.dot(x,y,6.4,s["rail"],s["trail"],3.4)
            self.label(tx,ty,name,17,bold=True,radius=3.2)
        self.label(699,391,"Larchwater Trail",17,rotate=-30,bold=True,
                   c="#993115" if self.kind=="survey" else s["trail"],halo=s["rail"],radius=3.2)
