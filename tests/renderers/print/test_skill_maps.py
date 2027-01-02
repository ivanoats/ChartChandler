"""Public synthetic plates exercise the same geography across treatments."""
from io import BytesIO
from itertools import pairwise
from unittest import TestCase
from unittest.mock import patch

from PIL import Image, ImageFont
from shapely import LineString, Point, Polygon, box

from chart_chandler.renderers.print import skill_maps


class SkillMaps(TestCase):
    def test_route_and_labels_stay_fixed_across_styles(self):
        scenes = skill_maps.scenes()
        self.assertEqual(len({scene["id"] for scene in scenes}), 4)
        outputs = set()
        for scene in scenes:
            for style in range(3):
                with patch.object(skill_maps, "_text", wraps=skill_maps._text) as lettering:
                    raw = skill_maps.render(scene, style)
                labels = [call.args[3] for call in lettering.call_args_list]
                self.assertEqual(labels, [s[0] for s in scene["stops"]] +
                                 ["Route and stops", "Road", "Water", "Woods", "N"])
                with Image.open(BytesIO(raw)) as image:
                    self.assertEqual((image.format, image.mode, image.size), ("PNG", "RGB", (1200, 760)))
                    self.assertFalse(image.info)
                    for _, x, y in scene["stops"]:
                        self.assertEqual(image.getpixel((x, y)), (255, 255, 255))
                        self.assertLess(max(image.getpixel((x, y - 13))), 210)
                outputs.add(raw)
        self.assertEqual(len(outputs), 12)
        self.assertIn(skill_maps.render(scenes[0], 1), outputs)

    def test_label_boxes_including_halos_clear_geography(self):
        for scene in skill_maps.scenes():
            plate = skill_maps._PLATES[scene["id"]]
            stops = scene["stops"]
            legs = zip(pairwise(stops), plate.bends, strict=True)
            route = LineString([point for (start, end), bend in legs
                                for point in skill_maps._smooth([start[1:], bend, end[1:]])])
            left = [(x, y-r) for x, y, r in plate.water]
            right = [(x, y+r) for x, y, r in reversed(plate.water)]
            water = Polygon(skill_maps._smooth(left + right))
            road = LineString(skill_maps._smooth(plate.road))
            for palette in skill_maps._STYLES:
                face = skill_maps.font_bytes(palette.face)
                font = ImageFont.truetype(BytesIO(face), palette.size*2)
                for (name, x, y), (dx, dy) in zip(stops, plate.offsets, strict=True):
                    with self.subTest(stop=name, face=palette.face):
                        # The source drawing is at twice the final resolution.
                        a, b, c, d = font.getbbox(name, anchor="mm", stroke_width=6)
                        u, v = x+dx, y+dy
                        bounds = box(u+a/2, v+b/2, u+c/2, v+d/2)
                        self.assertTrue(box(0, 0, 1200, 676).contains(bounds))
                        self.assertGreater(bounds.distance(Point(x, y)), 15)
                        self.assertGreater(bounds.distance(route), (palette.weight+7)/2)
                        self.assertGreater(bounds.distance(road), 13/4)
                        self.assertGreater(bounds.distance(water), 1)

    def test_reject_unknown_treatments_and_changed_scenes(self):
        scene = skill_maps.scenes()[0]
        for style in (True, -1, 3, 2.0, "1"):
            with self.assertRaises(ValueError):
                skill_maps.render(scene, style)
        scene["stops"].reverse()
        with self.assertRaises(ValueError):
            skill_maps.render(scene, 0)
