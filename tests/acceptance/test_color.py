"""A6 swatch controls. Both implementations are subjects of the same published checks."""
from copy import deepcopy
from math import dist
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import digest
from chart_chandler.design import color as planner_color, registry as planner
from chart_chandler.evaluate import color, registry


# Sharma, Wu & Dalal (2005), supplementary Lab pairs and rounded differences.
# https://hajim.rochester.edu/ece/sites/gsharma/ciede2000/dataNprograms/ciede2000testdata.txt
# Blue rotation, zero chroma, both sides of 180°, and lightness/chroma scaling.
BLUE = (50, 0, -82.7485)
A = (50, 2.49, -.001)
B = (50, -.001, 2.49)
C = (50, 2.5, 0)
REFERENCES = (
    ((50, 2.6772, -79.7751), BLUE, 2.0425),
    ((50, 3.1571, -77.2803), BLUE, 2.8615),
    ((50, 2.8361, -74.02), BLUE, 3.4412),
    ((50, -1.3802, -84.2814), BLUE, 1),
    ((50, -1.1848, -84.8006), BLUE, 1),
    ((50, -.9009, -85.5211), BLUE, 1),
    ((50, 0, 0), (50, -1, 2), 2.3669),
    ((50, -1, 2), (50, 0, 0), 2.3669),
    (A, (50, -2.49, .0009), 7.1792),
    (A, (50, -2.49, .001), 7.1792),
    (A, (50, -2.49, .0011), 7.2195),
    (A, (50, -2.49, .0012), 7.2195),
    (B, (50, .0009, -2.49), 4.8045),
    (B, (50, .001, -2.49), 4.8045),
    (B, (50, .0011, -2.49), 4.7461),
    (C, (50, 0, -2.5), 4.3065),
    (C, (73, 25, -18), 27.1492),
    (C, (61, -5, 29), 22.8977),
    (C, (56, -27, -3), 31.9030),
    (C, (58, 24, 15), 19.4535),
    (C, (50, 3.1736, .5854), 1),
    (C, (50, 3.2972, 0), 1),
    (C, (50, 1.8634, .5757), 1),
    (C, (50, 3.2592, .335), 1),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
    ((63.0109, -31.0961, -5.8663), (62.8187, -29.7946, -4.0864), 1.2630),
    ((61.2901, 3.7196, -5.3901), (61.4292, 2.248, -4.962), 1.8731),
    ((35.0831, -44.1164, 3.7933), (35.0232, -40.0716, 1.5901), 1.8645),
    ((22.7233, 20.0904, -46.694), (23.0331, 14.973, -42.5619), 2.0373),
    ((36.4612, 47.858, 18.3852), (36.2715, 50.5065, 21.2231), 1.4146),
    ((90.8027, -2.0831, 1.441), (91.1528, -1.6435, .0447), 1.4441),
    ((90.9257, -.5406, -.9208), (88.6381, -.8985, -.7239), 1.5381),
    ((6.7747, -.2908, -2.4247), (5.8714, -.0985, -2.2286), .6377),
    ((2.0776, .0795, -1.135), (.9033, -.0636, -.5514), .9082),
)
LEGACY = "atlas-exploration-1"


class ColorTests(TestCase):
    def test_published_pairs_in_both_directions(self):
        for implementation in (color, planner_color):
            for index, (first, second, expected) in enumerate(REFERENCES, 1):
                with self.subTest(module=implementation.__name__, pair=index):
                    for a, b in ((first, second), (second, first)):
                        self.assertAlmostEqual(implementation.delta_e00(a, b), expected, delta=.00005)
            a, b = (49, 0, 0), (51, 0, 0)
            self.assertEqual(implementation.delta_e00(a, a), 0)
            self.assertEqual(implementation.delta_e00(a, b), dist(a, b))

    def test_all_simulations_and_original_lightness_controls(self):
        for profile in planner.profiles():
            old = registry.inspect_profile(profile, version=LEGACY)
            current = registry.inspect_profile(profile)
            self.assertEqual(current["verdict"], "pass")
            self.assertFalse(current["accepted"])
            self.assertEqual(current["colorimetry"], dict(conversion="sRGB to CIELAB", white="D65",
                                                         ranking="CIEDE2000", comparison="CIE76", kL=1, kC=1, kH=1))
            for mode, row in current["palette"].items():
                with self.subTest(profile=profile["profile_id"], mode=mode):
                    for pair in ("route_stream", "land_woodland", "water_woodland", "ink_paper"):
                        self.assertGreater(row[pair + "_delta_e00"], 0)
                        self.assertGreater(row[pair + "_delta_e76"], 0)
                        if pair != "ink_paper":
                            self.assertEqual(round(row[pair + "_delta_e76"], 2), old["palette"][mode][pair + "_deltaE"])
                    for name in ("route_land_deltaL", "water_woodland_gray_deltaL"):
                        self.assertEqual(row[name], old["palette"][mode][name])

    def test_water_and_woodland_reverse_rank_on_real_swatches(self):
        survey = registry.palette_metrics(registry._palette("atlas-survey-v1"))["unaltered"]
        heath = registry.palette_metrics(registry._palette("atlas-heath-v1"))["unaltered"]
        self.assertEqual(round(survey["land_woodland_delta_e76"], 2), 10.41)
        self.assertLess(survey["water_woodland_delta_e76"], heath["water_woodland_delta_e76"])
        self.assertGreater(survey["water_woodland_delta_e00"], heath["water_woodland_delta_e00"])

    def test_pre_change_records_and_new_scores(self):
        # Captured at 308b076. Omit only the machine-projected pages and
        # their enclosing digest from the cross-platform planning control.
        reports = [registry.inspect_profile(p, version=LEGACY) for p in planner.profiles()]
        self.assertEqual(digest(reports), "f433f7f14dc6f30bc65ff63947f85fd8630371393a5cfbb8cafa93423f10a719")
        historical = []
        for brief in planner.briefs():
            for limit in (1, 2, 3):
                old = planner.explore(brief, seed=731, version=LEGACY, limit=limit)
                historical.append({k: v for k, v in old.items() if k not in ("pages", "plan_sha256")})
                current = planner.explore(brief, seed=731, limit=limit)
                self.assertEqual(current["version"], "atlas-exploration-2")
                for plan in (old, current):
                    planner.verify(plan)
                    registry.verify_colors(plan)
                self.assertEqual(current["selected"], old["selected"])
        self.assertEqual(digest(historical), "994badc1186e2892f36c40dea43e04085bcbaeb16feea712f10bee1a03bfc095")

    def test_planner_cannot_validate_its_own_wrong_metric(self):
        with patch.object(planner, "delta_e00", return_value=1):
            plan = planner.explore(planner.briefs()[1])
            planner.verify(plan)
            with self.assertRaisesRegex(ValueError, "Wrong palette selection"):
                registry.verify_colors(plan)

    def test_series_override_and_candidate_limit(self):
        pinned = planner.explore(planner.briefs()[1], series_profile="atlas-survey-v1")
        registry.verify_colors(pinned)
        for invalid in (0, True, 4):
            with self.assertRaises(ValueError):
                registry.verify_colors(pinned | {"limit": invalid})

    def test_rehashed_misreported_measurements_and_decisions(self):
        plan = planner.explore(planner.briefs()[0], limit=2)
        for field, value in (("delta_e76", 1), ("delta_e00", 0), ("profile_id", "atlas-ink-v1"),
                             ("selected", "atlas-heath-v1"), ("kC", 2), ("version", LEGACY)):
            changed = deepcopy(plan)
            target = changed if field in plan else (
                changed["colorimetry"] if field == "kC" else changed["candidates"][0])
            target[field] = value
            changed["plan_sha256"] = digest({k: v for k, v in changed.items() if k != "plan_sha256"})
            for verify in (registry.verify_colors, planner.verify):
                with self.subTest(field=field, verify=verify.__name__), self.assertRaises(ValueError):
                    verify(changed)
