"""Optional A6 audit of the selected S13 baseline, read-only and without responses."""
from contextlib import closing
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sqlite3
from unittest import TestCase, skipUnless

from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from chart_chandler.contracts import digest
from chart_chandler.evaluate import atlas, pilot_oracle

TRIAL = os.getenv("CHART_S13_TRIAL_RUNS")


@skipUnless(TRIAL, "Set CHART_S13_TRIAL_RUNS to a completed pilot rehearsal directory")
class PilotSheets(TestCase):
    def test_every_task_can_be_resolved_on_delivered_frames(self):
        folder = Path(TRIAL).resolve() / "operator"
        registry = folder / "registry"
        evidence = json.loads((folder / "evidence.json").read_bytes())
        tasks = pilot_oracle.cases()
        roster = json.loads((pilot_oracle.ROOT / "fixtures/oracles/s13.json").read_bytes())
        self.assertCountEqual([record["brief"] for record in evidence], [task["id"] for task in tasks])
        uri = (registry / "jobs.sqlite3").as_uri() + "?mode=ro"
        db = self.enterContext(closing(sqlite3.connect(uri, uri=True)))
        for item, task in zip(roster, tasks, strict=True):
            with self.subTest(brief=task["id"]):
                record, = [r for r in evidence if r["brief"] == task["id"]]
                self.assertEqual(record["condition"], "deterministic")
                binding = record["binding"]
                job = binding["job_id"]
                self.assertRegex(job, r"^[a-f0-9]{32}$")
                done, = db.execute("SELECT done FROM jobs WHERE id=? AND state='BLOCKED'", (job,)).fetchone()
                stages = json.loads(done)
                self.assertEqual(stages["render"]["key"], binding["attempt_id"])
                for stage in ("render", "source"):
                    self.assertRegex(stages[stage]["key"], r"^[a-f0-9]{64}$")
                base = registry / job
                spec = json.loads((base / "spec.json").read_bytes())
                self.assertEqual(digest(spec), binding["spec_sha256"])
                self.assertEqual(json.loads(spec["restrictions"][-1])["answers"], task["requirements"])
                art = base / "attempts" / stages["render"]["key"] / "artifacts"
                source = base / "attempts" / stages["source"]["key"] / "artifacts"
                refs = atlas.controls(spec, art, source)
                sheets = atlas.print_sheets(art, spec, len(refs))
                self.assertEqual(len(sheets), item["pages"])
                for name in ["atlas.pdf", *(f"page-{i:02}.png" for i in range(1, len(sheets)+1))]:
                    self.assertEqual(sha256((art / name).read_bytes()).hexdigest(), binding["artifacts"][name])
                atlas.check_marks(sheets, refs, spec["style"]["palette"])
                atlas.scale(sheets, refs, None)
                self.check_task(item, task, sheets, refs)

    def check_task(self, item, task, sheets, refs):
        anchors = {}
        gaps = {}
        for sheet, ref in zip(sheets, refs, strict=True):
            self.assertEqual(ref["scale"], task["scale"])
            self.assertIn("Grid north up", sheet["text"])
            for name, point in ref["stops"].values():
                # check_marks verified a full label and a matching stop dot here.
                anchors.setdefault(name, {})[sheet["page"]] = Point(point)
            if task["family"] == "proximity":
                kind = item["kind"]
                self.assertIn(kind.title(), sheet["text"])
                # Remove potentially hidden linework before ranking. Compare in
                # ground metres because a distractor can be on another sheet.
                obscured = unary_union([
                    *(box(*mark["box"]).buffer(1) for mark in sheet["labels"] + sheet["symbols"]),
                    *(LineString(seg).buffer(2.3) for seg in sheet["layers"]["route"]),
                ])
                visible = unary_union([LineString(seg) for seg in sheet["layers"][kind]]).difference(obscured)
                for name, point in ref["stops"].values():
                    if name in task["choices"]:
                        gap = Point(point).distance(visible) / ref["unit"]
                        self.assertTrue(math.isfinite(gap))
                        gaps[name] = min(gaps.get(name, math.inf), gap)

        answer = task["choices"][task["correct"]]
        if task["family"] == "distance":
            first, second = anchors[item["from"]], anchors[item["to"]]
            shared = first.keys() & second.keys()
            self.assertTrue(shared, "A scale-bar comparison must fit on one sheet")
            for page in shared:
                metres = first[page].distance(second[page]) / refs[page-1]["unit"]
                self.assertAlmostEqual(metres, int(answer.split()[0]), delta=50)
            return
        self.assertTrue(set(task["choices"]) <= anchors.keys())
        if task["family"] == "orientation":
            shared = set.intersection(*(set(anchors[name]) for name in task["choices"]))
            self.assertTrue(shared, "All four northings must be comparable on one sheet")
            for page in shared:
                extreme = min if item["direction"] == "north" else max  # paper y increases down
                self.assertEqual(extreme(task["choices"], key=lambda n: anchors[n][page].y), answer)
        elif task["family"] == "proximity":
            self.assertEqual(set(gaps), set(task["choices"]))
            distances = sorted(gaps.values())
            self.assertEqual(min(gaps, key=gaps.get), answer)
            self.assertGreaterEqual((distances[1] - distances[0]) * 1000 / task["scale"], 5)
        else:
            self.assertIn(item["from"], anchors)
            self.assertIn(item["toward"], anchors)
            self.assertTrue(anchors[item["from"]].keys() & anchors[answer].keys())
