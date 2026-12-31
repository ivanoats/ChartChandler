"""A ribbon of map-reading tools above a plate with distance graduations."""
from shapely.geometry import box

from ..atlas import BARS, LANDSCAPE, STROKES, Paper, _hatch


class FriezePaper(Paper):
    top = 128

    def line(self, coords, key, width):
        # Give every tributary a light bank where it crosses relief or vegetation.
        if key == "stream" and width == STROKES["stream"]:
            super().line(coords, "paper", 2.15)
        super().line(coords, key, width)

    def stop(self, stop, label):
        super().stop(stop, label)
        if self.edition != "transit":
            # Repeat the fine rule of the frieze on the label backing.
            x, _, x1, y = label.bounds
            self.line([(x, y-1), (x1, y-1)], "ink", .45)

    def _masthead(self, title, plate, number, count):
        w, _ = plate.frame
        p, left = self.page, self.left
        p.draw_rect((left, 36, left+w, 68), color=None, fill=self.palette["ink"])
        overview = plate.frame == LANDSCAPE
        self.text(9, 58, title, 19 if self.edition == "transit" else 20, "Title", fit=w/2-18 if overview else w-118, color="paper")
        if overview:
            start, finish = min(plate.stops, key=lambda s:s["km"]), max(plate.stops, key=lambda s:s["km"])
            self.text(w-9, 56, f"{start['name']} to {finish['name']}", 11, "Strong",
                      right=True, fit=w/2-9, color="paper")
        else:
            self.text(w-9, 55, f"SHEET   {number:02}   /   {count:02}", 10, "Strong",
                      right=True, color="paper")
            # A tab per sheet doubles as a position indicator in a series.
            pitch = 76 / count
            for i in range(count):
                x = left+w-85 + pitch*i
                p.draw_rect((x, 60, x+pitch-3, 62), color=self.palette["paper"], width=.4,
                            fill=self.palette["paper"] if i == number-1 else None)

    def _measure(self, plate):
        w, _ = plate.frame
        p, ink, left = self.page, self.palette["ink"], self.left
        units = max(n for n in BARS if n/plate.metres <= 95)
        length = units/plate.metres
        p.draw_line((left, 82), (left+length, 82), color=ink, width=2)
        for i in range(5):
            x = left+i*length/4
            p.draw_line((x, 78 if i%2 == 0 else 80), (x, 85), color=ink, width=.85)
        self.text(length+6, 85, f"{units} m", 9, "Strong")
        self.text(w/2-15, 85, f"1:{plate.scale:,}", 10, "Strong")
        self.text(w, 85, "Grid north up", 9, right=True)
        x = left+w-self.fonts["Sans"].text_length("Grid north up", fontsize=9)-9
        p.draw_polyline([(x-3, 86), (x, 76), (x+3, 86), (x, 83)],
                        color=None, fill=ink, close_path=True)
        p.draw_line((left, 95), (left+w, 95), color=ink, width=.45)
        return length

    def _key(self, plate):
        w, _ = plate.frame
        items = [("route", "Trail"), ("ink", "Stop"), ("road", "Road"), ("stream", "Stream"),
                 ("water", "Water"), ("contour", "Contour"), ("woodland", "Woodland")]
        widths = [16 + self.fonts["Sans"].text_length(name, fontsize=9) for _, name in items]
        gap = (w-sum(widths))/(len(items)-1)
        x, y = 0, 110-self.top
        for (key, name), advance in zip(items, widths):
            if key == "ink":
                self.marker((self.left+x+6, 110), key=True)
            elif key == "route":
                self.trail([(x, y), (x+13, y)])
            elif key == "contour":
                self.contour([(x, y), (x+13, y)])
            elif key in ("water", "woodland"):
                rim = self.palette["stream"] if key == "water" and self.edition == "classic" else None
                self.page.draw_rect((self.left+x, 105, self.left+x+13, 114),
                                    color=rim, width=.55, fill=self.palette[key])
                if key == "woodland":
                    if self.edition == "alpine":
                        self.bough(x+6.5, y-.5)
                    if plate.hatch:
                        _hatch(self, box(x, y-5, x+13, y+4))
            else:
                if key == "road":
                    self.line([(x, y), (x+13, y)], "ink", self.road_casing)
                self.line([(x, y), (x+13, y)], key, STROKES[key])
            self.text(x+16, 113, name, 9)
            x += advance + gap

    def _frame(self, plate, length):
        # Each segment spans one scale bar. Centre the longest odd train
        # of whole intervals so both ends close with a solid block.
        w, h = plate.frame
        left, ink = self.left, self.palette["ink"]
        self.page.draw_rect((left, self.top, left+w, self.top+h), color=ink, width=self.style.border)
        count = int(w/length)
        if count % 2 == 0:
            count -= 1
        start = left + (w-count*length)/2
        for y in (self.top-4, self.top+h+2):
            for i in range(count):
                self.page.draw_rect((start+i*length, y, start+(i+1)*length, y+2),
                                    color=ink, fill=ink if i%2 == 0 else None, width=.45)

    def sheet(self, title, plate, number, count, *, neutral=False):
        if not neutral or not self.style:
            raise ValueError("Frieze requires a neutral print edition")
        self.page.draw_rect(self.page.rect, color=None, fill=self.palette["paper"])
        self._masthead(title, plate, number, count)
        length = self._measure(plate)
        self._key(plate)
        self.tree_origin = plate.tree_origin
        plate.draw(self)
        self._frame(plate, length)
        w, h = plate.frame
        self.text(0, h+152, "Synthetic test data", 8, "Strong")
        self.text(w, h+152, "Fictional geography  /  Not for navigation", 8, right=True)
