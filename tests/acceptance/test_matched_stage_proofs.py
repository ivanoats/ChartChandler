"""Independent matched Copper Vale checks. No reader roster or producer code."""
from contextlib import closing
from hashlib import sha256
from itertools import product
import json
import math
import os
from pathlib import Path
import sqlite3
from unittest import TestCase, skipUnless

from PIL import Image

from chart_chandler.contracts import digest
from chart_chandler.evaluate import atlas, print_stages

PROOFS = os.environ.get("CHART_S13_STAGE_PROOFS")
FAMILIES = {"overview": ("reportlab", 25000, 1), "series": ("press", 20000, 2)}


@skipUnless(PROOFS, "Set CHART_S13_STAGE_PROOFS to a completed matched Copper Vale gallery")
class MatchedStageProofs(TestCase):
    def test_matched_processing_and_delivered_sheets(self):
        root = Path(PROOFS).resolve()
        registry = root/"registry"
        plan = atlas.read(root, "plan.json")
        evidence = atlas.read(root, "evidence.json")
        self.assertEqual(len(plan), 16)
        self.assertEqual(len(evidence), 16)
        self.assertEqual(len({r["binding"]["job_id"] for r in evidence}), 16)
        db = self.enterContext(closing(sqlite3.connect((registry/"jobs.sqlite3").as_uri()+"?mode=ro", uri=True)))
        proofs = {}
        for key in product(FAMILIES, *print_stages.CHOICES.values()):
            name = "-".join(key)
            brief, = [b for b in plan if b["id"] == name]
            row, = [r for r in evidence if r["brief"] == name]
            family, *options = key
            engine, scale, pages = FAMILIES[family]
            expected = dict(audience="Day walkers", purpose="Follow the route between stops",
                            geography={"source": "copper-vale"}, page_budget=pages, medium="print",
                            needs=["paper", "water"], imprint="neutral", layout=family, composition="folio",
                            edition="field", pipeline=engine, inks="alternative", symbols="diamond",
                            **dict(zip(print_stages.CHOICES, options, strict=True)))
            self.assertEqual(brief["request"], expected)
            self.assertEqual((brief["scale"], brief["pages"]), (scale, pages))
            self.assertEqual((row["worker_state"], row["cost_usd"], row["model_calls"]), ("BLOCKED", 0, 0))
            proofs[key] = self.read_proof(registry, db, brief, row)
        for key, proof in proofs.items():
            family, preparation, lettering, rasterizer = key
            if rasterizer == "poppler":
                other = proofs[family, preparation, lettering, "pdfium"]
                self.assertEqual(proof["pdf"], other["pdf"])
                for a, b in zip(proof["rgb"], other["rgb"], strict=True):
                    self.assertNotEqual(a, b, key)
            if lettering == "compositor":
                other = proofs[family, preparation, "classic", rasterizer]
                self.assertEqual(proof["vertices"], other["vertices"])
                self.assertEqual(proof["labels"].keys(), other["labels"].keys())
                self.assertTrue(any(math.dist(point, other["labels"][k]) > .1
                                    for k, point in proof["labels"].items()), key)
            if preparation == "survey":
                other = proofs[family, "atlas", lettering, rasterizer]
                # Independent projection should agree geographically. It need not move any ink.
                self.assertEqual(proof["vertices"].keys(), other["vertices"].keys())
                for feature, points in proof["vertices"].items():
                    for a, b in zip(points, other["vertices"][feature], strict=True):
                        self.assertLessEqual(math.dist(a, b), 1, (key, feature))

    def read_proof(self, registry, db, brief, row):
        binding = row["binding"]
        job = binding["job_id"]
        self.assertRegex(job, r"^[a-f0-9]{32}$")
        base = registry/job
        done, = db.execute("SELECT done FROM jobs WHERE id=? AND state='BLOCKED'", (job,)).fetchone()
        stages = json.loads(done)
        self.assertEqual(stages["render"]["key"], binding["attempt_id"])
        for role in ("render", "source"):
            self.assertRegex(stages[role]["key"], r"^[a-f0-9]{64}$")
        art = base/"attempts"/stages["render"]["key"]/"artifacts"
        source = base/"attempts"/stages["source"]["key"]/"artifacts"
        spec = atlas.read(base, "spec.json")
        self.assertEqual(digest(spec), binding["spec_sha256"])
        self.assertEqual(digest(spec), brief["spec_sha256"])
        self.assertEqual(json.loads(spec["restrictions"][-1])["answers"], brief["request"])
        self.assertEqual(binding["artifacts"], {p.name: sha256(p.read_bytes()).hexdigest() for p in art.iterdir()})
        atlas.delivery(spec, art)
        atlas.provenance(spec, art, source)
        controls = atlas.controls(spec, art, source)
        sheets = atlas.layout(spec, art, len(controls))
        self.assertEqual(len(sheets), brief["pages"])
        atlas.check_marks(sheets, controls, spec["style"]["palette"])
        atlas.label_check(sheets, controls[0]["frame"])
        atlas.rasters(art, spec["print"], spec)
        self.assertEqual(row["sheets"], [f"page-{i+1:02}.png" for i in range(len(sheets))])
        pixels = []
        for name in row["sheets"]:
            with Image.open(art/name) as image:
                pixels.append(sha256(image.convert("RGB").tobytes()).digest())
        vertices = {f["id"]: [f["coordinates"]] if f["kind"] == "stop" else f["coordinates"]
                    for f in atlas.read(art, "atlas.json")["features"]}
        labels = {(s["page"], l["name"]): l["box"][:2] for s in sheets for l in s["labels"]}
        return dict(pdf=binding["artifacts"]["atlas.pdf"], rgb=pixels, vertices=vertices, labels=labels)
