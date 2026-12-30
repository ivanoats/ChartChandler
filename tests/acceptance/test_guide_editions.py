"""Independent checks for mixed editions, editorial-only changes and the delivered proof."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from chart_chandler.evaluate import guide_pair


class EditionTests(unittest.TestCase):
    def test_mixed_or_unknown_editions_block(self):
        for stem, expected in (("larchwater", 1), ("larchwater-2", 2)):
            examples = {m:[dict(example=stem+"-"+m) for _ in range(2)] for m in ("print","web")}
            self.assertEqual(guide_pair._edition(examples), expected)
            other = "larchwater" if expected == 2 else "larchwater-2"
            for value in [other+"-web", stem+"-print", "larchwater-3-web", "../larchwater-web"]:
                with self.subTest(value=value), self.assertRaises(ValueError):
                    examples["web"][1]["example"] = value
                    guide_pair._edition(examples)

    def test_stop_copy_can_change_without_moving_a_feature(self):
        original = dict(frames={"west":[0,0,1,1]}, scale=40000, frame_in=[4.8,6.8],
                        route_name="Trail", seam_m=1, ascent_m=1, descent_m=1, length_m=2,
                        profile=[{"x":0,"y":1,"elevation_m":400,"distance_m":0}],
                        stops=[dict(name="Start",note="First",x=0,y=1,elevation_m=400,distance_m=0)])
        controls = guide_pair._geometry(original)
        revised = deepcopy(original)
        revised["stops"][0]["note"] = "Revised"
        self.assertEqual(guide_pair._geometry(revised), controls)
        for field in ("distance_m", "x", "y", "name", "elevation_m"):
            altered = deepcopy(revised)
            altered["stops"][0][field] = "Changed"
            self.assertNotEqual(guide_pair._geometry(altered), controls)
        revised["profile"][0]["y"] = 2
        self.assertNotEqual(guide_pair._geometry(revised), controls)

    def test_distinguish_encoding_from_visible_change(self):
        with TemporaryDirectory() as folder:
            a, b = Path(folder)/"a.png", Path(folder)/"b.png"
            image = Image.new("RGB", (40, 30), "white")
            image.save(a, compress_level=0)
            image.save(b, compress_level=9)
            self.assertNotEqual(a.read_bytes(),b.read_bytes())
            self.assertEqual(guide_pair._changed(a,b),0)
            image.putpixel((10,10), (255,255,254))
            image.save(b)
            self.assertEqual(guide_pair._changed(a,b),1)
            image.crop((0,0,30,30)).save(b)
            with self.assertRaisesRegex(ValueError, "Changed dimensions"):
                guide_pair._changed(a,b)
