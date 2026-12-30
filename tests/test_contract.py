"""Independent starter contract tests. Not a renderer or production QA."""
import copy
import hashlib
import json
import math
from pathlib import Path
import unittest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
def load(rel):
    return json.loads((ROOT / rel).read_text())
SCHEMA = load("spec/mapspec.schema.json")
V = Draft202012Validator(SCHEMA)

def ready_errors(s):
    errors = []
    geo = s["geography"]
    e = geo["extent"]
    if e is not None and not (e[0] < e[2] and e[1] < e[3]):
        errors.append("extent_order")
    ids = [source["id"] for source in s["sources"]]
    if len(set(ids)) != len(ids):
        errors.append("duplicate_source")
    layerids = [layer["id"] for layer in s["layers"]]
    if len(set(layerids)) != len(layerids):
        errors.append("duplicate_layer")
    if any(layer["source_id"] not in ids for layer in s["layers"]):
        errors.append("missing_source_reference")
    if (s["medium"] == "print") != (s["print"] is not None):
        errors.append("print_config")
    if (s["medium"] == "web") != (s["web"] is not None):
        errors.append("web_config")
    if s["medium"] == "web" and s["web"] and not s["web"]["keyboard_access"]:
        errors.append("keyboard_access")
    mandatory = {"GEO-01","GEO-02","GEO-04","SRC-01","VIS-01","RUN-01","DEL-01"}
    if s["medium"] == "print":
        mandatory |= {"PRT-01","PRT-02","PRT-03"}
    if s["medium"] == "web":
        mandatory.add("WEB-01")
    if not mandatory.issubset(s["acceptance_checks"]):
        errors.append("missing_checks")
    if s["status"] != "approved":
        errors.append("approval_required")
    if any(geo[k] is None for k in ("crs","extent","tolerance_m")):
        errors.append("incomplete_geography")
    if not s["synthetic"] and geo["crs"] == "LOCAL_TEST_METRES":
        errors.append("synthetic_crs")
    for src in s["sources"]:
        if src["approval"] != "approved" or any(src[k] is None for k in ("uri","license","snapshot","sha256")):
            errors.append("source_approval")
    if s["print"] and s["print"]["binding_side"] is None:
        errors.append("binding_side")
    return errors

def seam_y(route, x):
    """Reference intersection for simple crossing segments in synthetic fixture."""
    ys = set()
    for (x1,y1),(x2,y2) in zip(route,route[1:]):
        if x1 != x2 and min(x1,x2) <= x <= max(x1,x2):
            ys.add(y1 + (x-x1)*(y2-y1)/(x2-x1))
    return sorted(ys)

def points_match(expected, actual, tolerance):
    return expected.keys() == actual.keys() and all(math.dist(expected[key],actual[key]) <= tolerance for key in expected)

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.s = load("examples/synthetic-print.json")
    def test_schema(self):
        Draft202012Validator.check_schema(SCHEMA)
        for path in (ROOT/"examples").glob("*.json"):
            V.validate(json.loads(path.read_text()))
    def test_ready_synthetic(self):
        self.assertEqual(ready_errors(self.s), [])
        self.assertEqual(ready_errors(load("examples/synthetic-web.json")), [])
    def test_real_draft_blocked(self):
        errors = ready_errors(load("examples/generic-public-data-draft.json"))
        self.assertTrue({"approval_required","incomplete_geography","source_approval","binding_side"}.issubset(errors))
    def test_adversarial(self):
        cases = [
            ("extent_order",lambda s: s["geography"].update(extent=[100,100,0,0])),
            ("missing_source_reference",lambda s: s["layers"][0].update(source_id="invented")),
            ("source_approval",lambda s: s["sources"][0].update(license=None)),
            ("print_config",lambda s: s.update(print=None)),
            ("missing_checks",lambda s: s["acceptance_checks"].remove("PRT-01")),
            ("synthetic_crs",lambda s: s.update(synthetic=False)),
            ("approval_required",lambda s: s.update(status="draft")),
            ("binding_side",lambda s: s["print"].update(binding_side=None)),
        ]
        for expected,mutate in cases:
            with self.subTest(expected=expected):
                candidate = copy.deepcopy(self.s); mutate(candidate)
                V.validate(candidate)
                self.assertIn(expected, ready_errors(candidate))
    def test_invalid_dpi(self):
        self.s["print"]["dpi"] = 72
        self.assertFalse(V.is_valid(self.s))
    def test_fixture_hash(self):
        src = self.s["sources"][0]
        self.assertEqual(hashlib.sha256((ROOT/src["uri"]).read_bytes()).hexdigest(),src["sha256"])
    def test_print_math_against_fixed_oracle(self):
        p = self.s["print"]
        w,h=(p["trim_width_in"]+2*p["bleed_in"],p["trim_height_in"]+2*p["bleed_in"])
        self.assertEqual((w*72,h*72),(450,666))
        self.assertEqual((w*p["dpi"],h*p["dpi"]),(1875,2775))
        self.assertEqual(p["bleed_in"]*72,9)
    def test_synthetic_seam_oracle(self):
        fixture=load("fixtures/synthetic-geometry.json")
        route=fixture["route"]
        self.assertEqual(seam_y(route,500),[400])
        self.assertNotEqual(seam_y([[100,200],[500,430],[900,600]],500),[400])
    def test_independent_feature_oracle(self):
        expected={"route-start":[100,200],"route-end":[900,600]}
        actual=load("fixtures/synthetic-geometry.json")["required_features"]
        self.assertTrue(points_match(expected,actual,1))
        self.assertFalse(points_match(expected,{"route-start":[100,200]},1))
        self.assertFalse(points_match(expected,{"route-start":[102,200],"route-end":[900,600]},1))
if __name__ == "__main__":
    unittest.main()
