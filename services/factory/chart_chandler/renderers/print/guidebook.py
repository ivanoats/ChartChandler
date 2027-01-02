"""Eight-page sewn or saddle-stitched field guide, in reader order. Coordinates in points."""
import json
from pathlib import Path
from math import ceil
import sys

from ...pdf_support import Rect
from ..typefaces import BOOK, FONT_SET, typeface
from .vector import Font, Sheets


def rgb(hex_value):
    return tuple(c / 255 for c in bytes.fromhex(hex_value.lstrip('#')))


INK, RED, PAPER, GOLD, MUTE, LINE, WATER = map(rgb, [
    "163c35", "ce4227", "fffdf4", "f7c166", "485e55", "bccbbb", "3e89ab"])
TYPE = {"roman":"Georgia", "italic":"Georgia Italic", "sans":"Trebuchet MS",
        "bold":"Trebuchet MS Bold", "display":"Georgia Bold"}


def km(metres):
    return f"{metres / 1000:.1f} km"


def check_continuation(guide, key, labels):
    """Reject map labels under the continuation tab before compositing it."""
    edge = 0 if key == "east" else guide["frame_in"][0] * 72
    row = guide["continuation_y_pt"]
    tab = Rect(edge - 35, row - 20, edge + 35, row + 8)
    for name, (x, y, width, height) in labels:
        bounds = Rect(x, y, x + width, y + height) * (72 / 300)
        if tab.intersects(bounds):
            raise ValueError(f"{key} continuation would obscure {name}")


def book_fonts(typefaces=None):
    """Match the set that lettered the plates. None means the original Mac faces."""
    if typefaces is None:
        return {k: Font(fontfile=str(Path("/System/Library/Fonts/Supplemental") / (v+".ttf")))
                for k, v in TYPE.items()}
    if typefaces != FONT_SET:
        raise ValueError(f"Unknown typeface set {typefaces}")
    return {role: typeface(role, BOOK) for role in TYPE}


class Book:
    def __init__(self, guide, folder, typefaces=None):
        self.data = guide
        self.revised = guide.get("edition") == 2
        self.folder = folder
        self.stops = guide["stops"]
        self.length = guide["length_m"]
        self.fonts = book_fonts(typefaces)
        self.page = Sheets(folder/"guide.pdf", guide["title"]+" · Trail guide", self.fonts["sans"])

    def text(self, x, y, label, size=10, face="sans", color=INK, align="left", width=None):
        font = self.fonts[face]
        if width:
            size = min(size, width / font.text_length(label, fontsize=1))
        w = font.text_length(label, fontsize=size)
        x -= {"left":0, "right":w, "center":w/2}[align]
        if x < self.left-.1 or x+w > self.right+.1:
            raise ValueError(f"Outside live area on page {self.num}: {label}")
        self.page.text(x, y, label, font, size, color)

    def paragraph(self, x, y, msg, width, size=12, leading=17, face="roman", color=INK, end=None):
        line = ""
        for word in msg.split():
            candidate = (line+" "+word).strip()
            if self.fonts[face].text_length(candidate, fontsize=size) > width:
                self.text(x, y, line, size, face, color)
                y += leading
                line = word
            else:
                line = candidate
        if end and y > end:
            raise ValueError(f"Copy exceeds page {self.num} allocation")
        self.text(x, y, line, size, face, color)
        return y

    def line(self, a, b, color=LINE, width=.65):
        self.page.draw_line(a,b,color=color,width=width)

    def badge(self, x, y, i, radius=10):
        self.page.draw_circle((x,y),radius,color=PAPER,fill=RED,width=1.3)
        self.text(x,y+radius*.36,str(i),radius*1.05,"bold",PAPER,"center")

    def sheet(self, heading, section=None):
        self.num = self.page.start(heading)
        self.left = 68 if self.num%2 else 36
        self.right = self.left + 345.6
        self.page.draw_rect(self.page.rect,fill=PAPER if section else INK,color=None)
        if section:
            self.text(self.left,50,section.upper(),9,"bold",RED)
            self.text(self.right,50,f"{self.num:02d}   /   08",9,"bold",INK,"right")
            if self.num not in (4,5):
                self.line((self.left,62),(self.right,62))
                self.text(self.left,104,heading,29,"roman",width=345)
                self.line((self.left,593),(self.right,593))
                self.text(self.left,613,"Chart Chandler     /     Synthetic geography",9,"bold",MUTE)
                self.text(self.right,613,"Not for navigation",9,"sans",MUTE,"right")

    def image(self, name, x, y, w, h):
        self.page.image(self.folder/(name+".png"), x, y, w, h)

    def cover(self):
        g = self.data
        self.sheet(g["title"])
        l,r = self.left,self.right
        self.text(l,56,"CHART  CHANDLER     /     TRAIL  GUIDES",10,"bold",GOLD)
        self.text(r,56,"EDITION  02" if self.revised else "01",12,"bold",GOLD,"right")
        self.line((l,71),(r,71),GOLD,.8)
        first, _, last = g["title"].rpartition(" ")
        self.text(l,145,first,60,"display",PAPER,width=345)
        self.text(l,205,last,61,"italic",PAPER,width=345)
        # Bleed illustration preserves the full basin aspect ratio. Trace the real route on top.
        y = 247
        self.image("cover",0,y,450,281.25)
        xmin,ymin,xmax,ymax = g["frames"]["cover"]
        def locate(pt):
            return ((pt["x"]-xmin)*450/(xmax-xmin),y+(ymax-pt["y"])*281.25/(ymax-ymin))
        points = list(map(locate,g["profile"]))
        for col,w in [(PAPER,4.5),(RED,2.35)]:
            self.page.draw_polyline(points,color=col,width=w,line_join=1)
        for stop in self.stops:
            self.page.draw_circle(locate(stop),3.6,color=PAPER,fill=RED,width=1.5)
        self.text(l,570,self.stops[0]["name"]+" to "+self.stops[-1]["name"],21,"roman",PAPER,width=343)
        self.text(l,598,km(self.length)+"   /   Two trail sheets   /   Elevation profile",11,"bold",GOLD)
        self.text(l,619,"Fictional landscape   ·   Not for navigation",9,"sans",PAPER)

    def overview(self):
        g = self.data
        self.sheet(g["route_name"],"Orientation")
        l,r = self.left,self.right
        self.paragraph(l,134,g["intro"],345,end=185)
        self.image("overview",l,201,345.6,216)
        self.text(l,438,"NORTH UP",9,"bold")
        self.text(r,438,"Basin overview",10,"italic",MUTE,"right")
        unit = 345.6*1000/(g["frames"]["full"][2]-g["frames"]["full"][0])
        self.bar(l+102,434,unit,4)
        self.line((l,458),(r,458))
        for offset,title,value in [(0,"DISTANCE",km(self.length)),(124,"ASCENT",f"{g['ascent_m']:,} m"),
                                  (244,"DESCENT",f"{g['descent_m']:,} m")]:
            self.text(l+offset,483,title,9,"bold",RED)
            self.text(l+offset,510,value,19,"roman")
        self.paragraph(l,544,"Find the four numbered stops on page 3. Trace the trail across pages 4 and 5, then compare the elevation profile on page 6 with the map key on page 7.",344,10.8,15,"sans",MUTE,end=578)

    def waypoints(self):
        self.sheet("Along the trail","Route notes")
        l,r = self.left,self.right
        self.text(l,133,"Distances run from the start. Heights are in metres.",11,"italic",MUTE)
        for i,s in enumerate(self.stops):
            y=174+i*106
            if i:
                self.line((l+12,y-94),(l+12,y-17),LINE,1.5)
            self.badge(l+12,y-5,i+1,12)
            self.text(l+36,y,s["name"],18,"roman",width=188)
            self.text(r,y,f"{km(s['distance_m'])}   /   {s['elevation_m']:,.0f} m",10.5,"bold",RED,"right")
            self.paragraph(l+36,y+22,s["note"],308,11.5,16,"sans",end=y+59)

    def bar(self,x,y,unit,count):
        self.line((x,y),(x+unit*count,y),INK,1.6)
        for i in range(count+1):
            self.line((x+unit*i,y-3),(x+unit*i,y+3),INK,1)
        self.text(x-6,y+3,"0",8.5,"bold",align="right")
        self.text(x+unit*count+6,y+3,f"{count} km",8.5,"bold")

    def detail(self, east):
        g = self.data
        key = "east" if east else "west"
        title = g["sheet_titles"][int(east)]
        self.sheet(title, key+" sheet")
        l,r = self.left,self.right
        self.text(l,69,title,15,"roman",width=195)
        start,end = (g["seam_m"],self.length) if east else (0,g["seam_m"])
        self.text(r,68,f"{start/1000:.1f} – {km(end)}",10,"bold",align="right")
        w,h = (v*72 for v in g["frame_in"])
        self.image(key,l,78,w,h)
        if self.revised:
            check_continuation(g, key, json.loads((self.folder/"labels.json").read_bytes())[key])
            # Place the cue inside each frame, above the match line and outside the binding.
            y = 78+g["continuation_y_pt"]
            sign = 1 if east else -1
            x = l if east else r
            tail = x + sign*17
            self.page.draw_rect((min(x,tail),y-7,max(x,tail),y+7),color=None,fill=INK)
            self.line((x+sign*4,y),(x+sign*13,y),PAPER,1.25)
            mid = (x+tail)/2
            self.page.draw_polyline([(mid-1,y-3),(mid+2,y),(mid-1,y+3)],color=PAPER,width=1.25)
            tx = x+sign*17
            self.page.draw_rect((tx-17,y-19,tx+17,y-6),color=None,fill=INK)
            self.text(tx,y-10,km(g["seam_m"]),8.5,"bold",PAPER,"center")
        self.text(l,588,f"1:{g['scale']:,}",11,"bold")
        self.bar(l+96,584.5,72000/(.0254*g["scale"]),2)
        self.text(r,588,"North up",9,"bold",align="right")
        self.text(l,611,"40 m contours   /   200 m index",9,"sans",MUTE)
        self.text(r,611,("From west sheet  04" if east else "Continue on east sheet  05"),9,"bold",RED,"right")

    def elevation(self):
        self.sheet("Elevation profile","Terrain")
        g = self.data
        l,r = self.left,self.right
        prof = g["profile"]
        low = min(prof,key=lambda p:p["elevation_m"])
        high = max(prof,key=lambda p:p["elevation_m"])
        self.text(l,133,"One way   /   "+km(self.length)+"   /   Heights in metres",11,"italic",MUTE)
        floor = 200 * int(low["elevation_m"]//200)
        top = max(floor + 200, 200 * ceil(high["elevation_m"]/200))
        x0,x1,base = l+36,r-12,349
        def xy(d,h):
            return (x0+(x1-x0)*d/self.length,base-154*(h-floor)/(top-floor))
        for value in range(floor,top+1,200):
            x,y = xy(0,value)
            self.line((x,y),(x1,y))
            self.text(x-7,y+3,f"{value:,}",9,"sans",MUTE,"right")
        pts = [xy(p["distance_m"],p["elevation_m"]) for p in prof]
        self.page.draw_polyline([(x0,base),*pts,(x1,base)],color=None,fill=rgb("b9cfb7"),close_path=True)
        self.page.draw_polyline(pts,color=INK,width=1.1,line_join=1)
        for i,s in enumerate(self.stops):
            x,y = xy(s["distance_m"],s["elevation_m"])
            self.line((x,177),(x,y),RED,.6)
            self.badge(x,168,i+1)
            self.page.draw_circle((x,y),3.1,color=PAPER,fill=RED)
        if self.revised:
            split,_ = xy(g["seam_m"],floor)
            self.page.draw_line((split,181),(split,base),color=INK,width=1,dashes=(3, 3))
            self.text(split-5,186,"WEST",8.5,"bold",MUTE,"right")
            self.text(split+5,186,"EAST",8.5,"bold",MUTE)
            climb,_ = xy(g["landmarks_km"][-1]*1000,floor)
            self.line((climb,base+4),(x1,base+4),RED,2.5)
        for i in range(0,int(self.length/1000)+1,2):
            x,_ = xy(i*1000,floor)
            self.text(x,365,str(i),9,"bold",align="center")
        if self.revised:
            self.text(r,365,km(self.length),9,"bold",RED,"right")
        else:
            self.text(r,365,"km",9,"bold",align="right")
        self.text(l,398,"West and east sheets meet at "+km(g["seam_m"])+".",11,"bold",RED)
        self.line((l,416),(r,416))
        self.text(l,450,g["feature_title"],19,"roman")
        self.paragraph(l,475,g["feature_text"],345,11.5,16,end=510)
        self.paragraph(l,544,"Samples every 20 m on a 10 m terrain grid. Ascent and descent sum all changes between samples, including small undulations. The vertical scale is exaggerated.",345,10,14,"sans",MUTE,end=577)

    def legend(self):
        self.sheet("Map key","Symbols and scale")
        l,r = self.left,self.right
        x = l+19
        items = [
            ("Trail","Pale casing separates the line from roads and relief."),
            ("Numbered stop","Numbers follow the route from start to finish."),
            ("Valley road","Gold fill marks the main road through the basin."),
            ("Secondary road","Local roads have a lighter centre."),
            ("Stream and lake","Blue lines trace channels. Blue fills show open water."),
            ("Contours","Thin lines every 40 m. Heavy lines every 200 m."),
            ("Summit and village","A triangle marks a peak. A circle marks a settlement.")]
        if self.revised:
            items[1] = ("Numbered stop","Numbers also mark the starting village and summit.")
            items[6] = ("Village","An open circle marks a village such as Mica Landing.")
            items.extend([("Trail distance","A dot and leader mark distance from the start."),
                          ("Sheet change","Follow the matching arrows across the binding.")])
        for i,(title,note) in enumerate(items):
            y=136+i*44 if self.revised else 144+i*54
            a,b=(x-17,y),(x+17,y)
            if i==0:
                self.page.draw_rect((x-19,y-10,x+19,y+10),color=None,fill=rgb("c4dbb9"))
                self.line(a,b,PAPER,5)
                self.line(a,b,RED,3)
            elif i==1:
                self.badge(x,y,2)
            elif i in (2,3):
                self.line(a,b,rgb("925f3d"),5 if i==2 else 3.5)
                self.line(a,b,rgb("fbc568") if i==2 else PAPER,3.5 if i==2 else 2.2)
            elif i==4:
                self.line(a,b,WATER,1.4)
                self.page.draw_oval((x-3,y-7,x+17,y+7),color=WATER,fill=rgb("95c9df"))
            elif i==5:
                for j in [-1,0,1]:
                    self.line((x-17,y+5*j+2),(x+17,y+5*j-2),rgb("92532b"),.55 if j else 1.2)
            elif self.revised and i==6:
                self.page.draw_circle((x,y),3.4,fill=PAPER,color=INK,width=1.8)
            elif self.revised and i==7:
                self.line((x-10,y+6),(x-2,y-3),INK,.8)
                self.page.draw_circle((x-10,y+6),2,color=INK,fill=RED)
                self.text(x,y-1,"1 km",9,"bold",rgb("842e1a"))
            elif self.revised and i==8:
                self.page.draw_rect((x-9,y-7,x+9,y+7),color=None,fill=INK)
                self.line((x-5,y),(x+4,y),PAPER,1.25)
                self.page.draw_polyline([(x-1,y-3),(x+2,y),(x-1,y+3)],color=PAPER,width=1.25)
            else:
                self.page.draw_polyline([(x-15,y+4),(x-10,y-5),(x-5,y+4)],fill=INK,color=INK,close_path=True)
                self.page.draw_circle((x+10,y),3.4,fill=PAPER,color=INK,width=1.8)
            self.text(l+58,y-2,title,13,"roman")
            self.text(l+58,y+14,note,10.4,"sans",MUTE,width=287)
        self.line((l,512),(r,512))
        self.text(l,539,f"At actual size, 1 cm on a detail sheet covers {self.data['scale']/100:g} m.",11.8,"bold")
        self.paragraph(l,559,"Use the bar scale if the page has been resized. Both sheets are north up. Closely spaced contours indicate steeper ground.",345,10.5,14,"sans",MUTE,end=579)

    def back(self):
        self.sheet("About this guide")
        g = self.data
        l,r = self.left,self.right
        self.text(l,58,"CHART  CHANDLER     /     TRAIL  GUIDES",10,"bold",GOLD)
        self.line((l,75),(r,75),GOLD)
        self.text(l,125,g["title"],30,"roman",PAPER,width=345)
        self.text(l,155,"A fictional landscape",16,"italic",PAPER)
        # Schematic trace in a fixed-aspect inset, no extra terrain under the index.
        route = g["profile"]
        xmin,xmax = min(p["x"] for p in route),max(p["x"] for p in route)
        ymin,ymax = min(p["y"] for p in route),max(p["y"] for p in route)
        k = min(255/(xmax-xmin),198/(ymax-ymin))
        def pt(s):
            return (l+47+k*(s["x"]-xmin),205+k*(ymax-s["y"]))
        self.page.draw_polyline([pt(s) for s in route],color=GOLD,width=2.4,line_join=1)
        for i,s in enumerate(self.stops):
            x,y=pt(s)
            self.badge(x,y,i+1)
        self.line((l,451),(r,451),GOLD)
        self.paragraph(l,485,"This guide uses invented names, terrain and waterways. The local metre grid has no geographic location. All distances and heights describe the model.",345,12,18,"roman",PAPER,end=535)
        self.text(l,573,"Synthetic geography and maps by Chart Chandler",10,"bold",GOLD)
        self.text(l,598,"Design proof     /     Not for navigation",10,"sans",PAPER)

    def compose(self):
        self.cover()
        self.overview()
        self.waypoints()
        self.detail(False)
        self.detail(True)
        self.elevation()
        self.legend()
        self.back()
        self.page.save()

if __name__ == "__main__":
    Book(json.loads(Path("guide.json").read_bytes()), Path.cwd(), *sys.argv[1:]).compose()
