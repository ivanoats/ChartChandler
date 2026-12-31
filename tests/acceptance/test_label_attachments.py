"""Audit both lettering engines and the blocking name-to-symbol checks on the S13 v6 sheets."""
from contextlib import closing
import json
from math import dist
import os
from pathlib import Path
import sqlite3
from unittest import TestCase, skipUnless

from shapely.geometry import Point, box

from chart_chandler.contracts import digest
from chart_chandler.evaluate import atlas, compositions, pdf

RUN = os.getenv("CHART_S13_ATTACHMENT_RUNS")


def has_leader(drawings, origin, bounds, palette):
    """Exclude only a painted leader from this symbol to this name's backing."""
    def stroke(mark, role, width):
        rgb = [v/255 for v in bytes.fromhex(palette[role][1:])]
        return (mark["stroke_opacity"] == 1 and abs(mark["width"]-width) < .01
                and dist(rgb, mark["color"]) < .001 and not (mark["dash"] or ([], 0))[0])

    for back, line in zip(drawings, drawings[1:]):
        if (len(line["items"]) == 1 and line["items"][0][0] == "l"
                and line["items"] == back["items"] and stroke(back, "paper", 2.25)
                and stroke(line, "ink", .75)):
            _, start, end = line["items"][0]
            if dist(origin, start) < .1 and bounds.distance(Point(end)) <= 6:
                return True
    return False


@skipUnless(RUN, "Set CHART_S13_ATTACHMENT_RUNS to the revised S13 v6 rehearsal")
class LabelAttachments(TestCase):
    def test_main(self):
        self.check_population(practice=False, jobs=48)

    def test_practice(self):
        self.check_population(practice=True, jobs=4)

    def check_population(self, *, practice, jobs):
        root = Path(RUN).resolve()/"operator"
        registry = root/"registry"
        db = self.enterContext(closing(sqlite3.connect((registry/"jobs.sqlite3").as_uri()+"?mode=ro", uri=True)))
        plan = atlas.read(root, "plan.json")
        self.assertEqual(plan["version"], "s13-plan-6")
        self.assertEqual(len(plan["briefs"]), 52)
        evidence = atlas.read(root, "evidence.json")
        self.assertCountEqual([r["brief"] for r in evidence], [b["id"] for b in plan["briefs"]])
        selected = {b["id"]: b for b in plan["briefs"] if b["practice"] is practice}
        self.assertEqual(len(selected), jobs)
        for engine in ("classic", "compositor"):
            self.assertEqual(sum(b["lettering"] == engine for b in selected.values()), jobs // 2)
        issues = []
        direct = linked = pages = 0
        for key, brief in selected.items():
            record, = [r for r in evidence if r["brief"] == key]
            stamp = record["binding"]
            self.assertRegex(stamp["job_id"], r"^[a-f0-9]{32}$")
            base = registry/stamp["job_id"]
            done, = db.execute("SELECT done FROM jobs WHERE id=? AND state='BLOCKED'", (stamp["job_id"],)).fetchone()
            stages = json.loads(done)
            self.assertEqual(stages["render"]["key"], stamp["attempt_id"])
            for role in ("source", "render"):
                self.assertRegex(stages[role]["key"], r"^[a-f0-9]{64}$")
            art = base/"attempts"/stamp["attempt_id"]/"artifacts"
            source = base/"attempts"/stages["source"]["key"]/"artifacts"
            spec = atlas.read(base, "spec.json")
            self.assertEqual(digest(spec), brief["spec_sha256"])
            self.assertEqual(digest(spec), stamp["spec_sha256"])
            self.assertEqual(atlas.digest(art/"atlas.pdf"), stamp["artifacts"]["atlas.pdf"])
            atlas.delivery(spec, art)
            controls = atlas.controls(spec, art, source)
            sheets = atlas.layout(spec, art, len(controls))
            atlas.check_marks(sheets, controls, spec["style"]["palette"])
            atlas.label_check(sheets, controls[0]["frame"])
            self.assertEqual(controls[0]["request"]["answers"]["lettering"], brief["lettering"])
            with pdf.open(art/"atlas.pdf") as doc:
                for sheet, ref, page in zip(sheets, controls, doc, strict=True):
                    pages += 1
                    n = sheet["page"]
                    top = compositions.placement(sheet["composition"], *ref["frame"][2:]).top
                    left = 63 if n % 2 else 36
                    # Match by independent projected anchors, then use actual printed centres.
                    centres = [((x+u)/2, (y+v)/2) for symbol in sheet["symbols"] for x,y,u,v in [symbol["box"]]]
                    points = {name: min(centres, key=lambda p: dist(p, xy)) for name, xy in ref["stops"].values()}
                    self.assertEqual(len(set(points.values())), len(centres))
                    drawings = page.get_drawings()
                    for label in sheet["labels"]:
                        name = label["name"]
                        x, y = points[name]
                        a, b, c, d = label["box"]
                        if has_leader(drawings, (left+x, top+y), box(left+a, top+b, left+c, top+d),
                                      spec["style"]["palette"]):
                            linked += 1
                            continue
                        direct += 1
                        bounds = box(a, b, c, d)
                        own = bounds.distance(Point(x, y))
                        nearer = [(bounds.distance(Point(pt)), other) for other, pt in points.items() if other != name]
                        if nearer and min(nearer)[0] <= own:
                            gap, other = min(nearer)
                            issues.append(f"{key} page {n}: {name} {own:.3f} pt, {other} {gap:.3f} pt")
        group = "Practice" if practice else "Main"
        print(f"{group} · {jobs} jobs, {pages} pages, {direct} direct, {linked} leaders, {len(issues)} closer elsewhere")
        self.assertGreater(direct, 0)
        self.assertFalse(issues, "\n".join(issues))
