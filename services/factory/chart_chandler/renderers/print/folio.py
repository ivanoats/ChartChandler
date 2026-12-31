"""A high map frame with a caption block and a two-column reference key."""
from shapely.geometry import box

from ..atlas import BARS, LANDSCAPE, STROKES, Paper, _hatch


def _banks(ring, frame):
    """Discard the closing edges introduced by clipping water at the neatline."""
    sides = ((0, 0), (1, 0), (0, frame[0]), (1, frame[1]))
    run = []
    for a, b in zip(ring, ring[1:]):
        if any(abs(a[i]-v) < .001 and abs(b[i]-v) < .001 for i, v in sides):
            if run:
                yield run
                run = []
        else:
            if not run:
                run.append(a)
            run.append(b)
    if run:
        yield run


class FolioPaper(Paper):
    """Neutral print treatment. Points passed to line() are relative to the map."""
    top = 56
    road_casing = 2.75

    def area(self, coords, key):
        if key != "water":
            return super().area(coords, key)
        self.page.draw_polyline([self.offset(p) for p in coords], fill=self.palette[key],
                                color=None, close_path=True)
        for bank in _banks(coords, self.frame):
            self.line(bank, "paper", 2.8)
            self.line(bank, "stream", .8)

    def _running_head(self, plate, number, count):
        w, _ = plate.frame
        if plate.frame == LANDSCAPE:
            first = min(plate.stops, key=lambda s: s["km"])
            last = max(plate.stops, key=lambda s: s["km"])
            self.text(0, 46, f"{first['name']} to {last['name']}", 10, "Strong", fit=w-110)
        else:
            self.text(0, 46, f"Sheet {number:02} of {count:02}", 10, "Strong")
            # Show the same 20% overlap as the adjacent series frames.
            width = 56 / (1 + .8 * (count-1))
            for i in range(count):
                x = self.left + 88 + .8 * i * width
                self.page.draw_rect((x, 38, x+width, 47), color=self.palette["ink"], width=.5,
                                    fill=self.palette["ink"] if number == i+1 else None)
        self.text(w-14, 46, "Grid north up", 9, right=True)
        self.line([(w-9, -12), (w-5, -18), (w-1, -12)], "ink", 1)
        self.line([(w-5, -18), (w-5, -8)], "ink", 1)

    def _caption(self, title, plate):
        w, h = plate.frame
        bottom = self.top+h
        self.text(0, bottom+36, title, 25 if w < 400 else 32, "Title", fit=w-174)
        units = max(n for n in BARS if n/plate.metres <= 95)
        length = units / plate.metres
        self.text(0, bottom+56, f"1:{plate.scale:,}", 10, "Strong")
        self.line([(0, h+67), (length, h+67)], "ink", 2)
        for i in range(5):
            x = length*i/4
            self.line([(x, h+(62 if i in (0, 4) else 64)), (x, h+68)], "ink", .9)
        self.text(length+8, bottom+70, f"{units} m", 9, "Strong")

    def _key(self, plate):
        w, h = plate.frame
        keys = [("route", "Trail"), ("ink", "Stop"), ("road", "Road"), ("stream", "Stream"),
                ("contour", "Contour"), ("water", "Water"), ("woodland", "Woodland")]
        for index, (key, name) in enumerate(keys):
            col = 1 if key == "woodland" else index % 2
            x = w-144 + 72*col
            y = h+20 + 16*(index//2)
            path = [(x, y), (x+13, y)]
            if key == "route":
                self.trail(path)
            elif key == "ink":
                self.marker(self.offset((x+6.5, y)), key=True)
            elif key == "contour":
                self.contour(path)
            elif key in ("woodland", "water"):
                bounds = (x, y-4.5, x+13, y+4.5)
                self.page.draw_rect((*self.offset(bounds[:2]), *self.offset(bounds[2:])),
                                    color=self.palette["stream"] if key == "water" else None,
                                    fill=self.palette[key], width=.8)
                if key == "woodland":
                    if self.edition == "alpine":
                        self.bough(x+6.5, y)
                    if plate.hatch:
                        _hatch(self, box(*bounds))
            else:
                if key == "road":
                    self.line(path, "ink", self.road_casing)
                self.line(path, key, STROKES[key])
            self.text(x+17, self.top+y+3, name, 9, fit=55)

    def sheet(self, title, plate, number, count, *, neutral=False):
        if not neutral or not self.style:
            raise ValueError("Folio needs a neutral edition")
        self.frame = w, h = plate.frame
        self.tree_origin = plate.tree_origin
        self.page.draw_rect(self.page.rect, color=None, fill=self.palette["paper"])
        self._running_head(plate, number, count)
        plate.draw(self)
        self.page.draw_rect((*self.offset((0, 0)), *self.offset((w, h))),
                            color=self.palette["ink"], width=self.style.border)
        self.line([(w-160, h+13), (w-160, h+75)], "ink", .4)
        self._caption(title, plate)
        self._key(plate)
        self.line([(0, h+87), (w, h+87)], "ink", .6)
        self.text(0, h+159, "Synthetic test data", 8, "Strong")
        self.text(w, h+159, "Fictional geography  /  Not for navigation", 8, right=True)
