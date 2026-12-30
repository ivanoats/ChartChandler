"""Independent controls for the synthetic trial profiles, physical sheets and job evidence."""
from contextlib import closing
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from chart_chandler import pdf_fixtures as pdf

from chart_chandler.contracts import digest
from chart_chandler.evaluate import atlas
from chart_chandler.evaluate.briefs import verify_group, verify_job
from chart_chandler.evaluate.pending import pending_report
from chart_chandler.evaluate.registry import _palette
from tests.acceptance.test_pending import fixture, STAMP


def overview(medium="print"):
    spec, candidate, original = fixture(medium)
    uri = "fixtures/copper-vale.geojson"
    spec.update(id="trial-copper-vale-woodland-" + medium, title="Copper Vale")
    spec["sources"][0].update(uri=uri, sha256=atlas.PINS[uri], snapshot="atlas-v1")
    spec["style"].update(profile_id="atlas-heath-v1", palette=_palette("atlas-heath-v1"))
    if medium == "print":
        spec["print"].update(trim_width_in=9, trim_height_in=7.25)
    ids = spec["acceptance_checks"]
    ids[ids.index("GEO-03")] = "LBL-01"
    for row in original["checks"]:
        if row["id"] == "GEO-03":
            row.update(id="LBL-01", verdict="fail")
    candidate.update(contract_profile="atlas-2", adapter="reportlab" if medium == "print" else "svg",
                     approved_spec_hash=digest(spec))
    return spec, candidate, original


class AtlasBriefTests(unittest.TestCase):
    def test_atlas_profile_preserves_failed_labels_and_forbids_promotions(self):
        for medium in ("print", "web"):
            spec, candidate, report = overview(medium)
            pending = pending_report(spec, candidate, report, created_at=STAMP)
            self.assertEqual(next(c for c in pending["checks"] if c["id"] == "LBL-01")["verdict"], "fail")
            for update in ({"adapter": "pyqgis"}, {"contract_profile": "legacy"},
                           {"adapter": "svg" if medium == "print" else "reportlab"}):
                with self.subTest(update=update), self.assertRaises(ValueError):
                    pending_report(spec, candidate | update, report, created_at=STAMP)
            forged = deepcopy(report)
            next(c for c in forged["checks"] if c["id"] == "VIS-01")["verdict"] = "pass"
            with self.assertRaisesRegex(ValueError, "Premature"):
                pending_report(spec, candidate, forged, created_at=STAMP)

    def test_physical_boxes_and_boundaries_follow_the_approved_brief(self):
        spec, _, _ = overview()
        directory = Path(self.enterContext(TemporaryDirectory()))
        with pdf.open() as doc:
            page = doc.new_page(width=666, height=540)
            page.set_trimbox(pdf.Rect(9, 9, 657, 531))
            page.insert_text((500, 160), "North Bluff", fontsize=11)
            page.insert_text((300, 455), "1:25,000", fontsize=11)
            doc.save(directory/"atlas.pdf")
        atlas.boxes(directory, spec)
        with self.assertRaisesRegex(ValueError, "trim"):
            atlas.boxes(directory)
        sheet, = atlas.print_sheets(directory, spec, 1)
        self.assertEqual([label["name"] for label in sheet["labels"]], ["North Bluff"])
        atlas.label_check([sheet], (0, 0, 540, 342))
        with self.assertRaisesRegex(atlas.PlacementDefect, "clipped"):
            atlas.label_check([sheet], atlas.FRAME)
        with self.assertRaisesRegex(ValueError, "settings"):
            atlas.trial(spec | {"print": spec["print"] | {"trim_width_in": 6}})

    def test_case_must_match_medium_treatment_and_source(self):
        spec, _, _ = overview("web")
        self.assertEqual(atlas.trial(spec), ("overview", 25000, 1))
        for key in ("juniper-wash-woodland-web", "copper-vale-woodland-print",
                    "copper-vale-crossings-web", "unknown-web"):
            with self.subTest(case=key), self.assertRaises(ValueError):
                atlas.trial(dict(spec, id="trial-" + key))
        spec["style"]["palette"]["route"] = "#000000"
        with self.assertRaisesRegex(ValueError, "treatment"):
            atlas.trial(spec)

    def test_physical_scale_rejects_stale_denominator_and_variable_zoom(self):
        unit = 72 / (.0254 * 40000)
        sheets = [dict(text=["1:40,000", "1000 m"], bars=[unit * 1000])]
        controls = [dict(scale=40000, unit=unit)]
        atlas.scale(sheets, controls, None)
        with self.assertRaisesRegex(ValueError, "denominator"):
            atlas.scale(sheets, [dict(scale=20000, unit=unit)], None)
        bars = [dict(label="500 m", length=unit*zoom*500, unit=zoom) for zoom in (1, 2, .6, 1.2)]
        atlas.scale(sheets, controls, dict(bars=bars))
        bars[-1]["length"] *= .65
        with self.assertRaisesRegex(ValueError, "bar length"):
            atlas.scale(sheets, controls, dict(bars=bars))


@unittest.skipUnless(os.getenv("CHART_ATLAS_TRIAL_RUNS"), "Needs a completed v0.3 atlas trial")
class TrialEvidenceTests(unittest.TestCase):
    def test_refuse_changed_web_map_and_missing_checkpoint_event(self):
        source = Path(os.environ["CHART_ATLAS_TRIAL_RUNS"])
        root = Path(self.enterContext(TemporaryDirectory()))
        for name in ("jobs.sqlite3", "drafts.sqlite3"):
            shutil.copyfile(source/name, root/name)
        with closing(sqlite3.connect(root/"jobs.sqlite3")) as db:
            jobs = [row[0] for row in db.execute("SELECT id FROM jobs")]
            job = next(j for j in jobs if atlas.read(source/j, "spec.json")["medium"] == "web")
            shutil.copytree(source/job, root/job)
            path = verify_job(root, job)["render"]/"index.html"
            before = path.read_bytes()
            path.write_bytes(before + b" ")
            with self.assertRaisesRegex(ValueError, "Changed render"):
                verify_job(root, job)
            path.write_bytes(before)
            with db:
                db.execute("DELETE FROM events WHERE job=? AND state='SELECTING'", (job,))
            with self.assertRaisesRegex(ValueError, "event trace"):
                verify_job(root, job)

    def test_complete_group_rejects_reused_ids_and_swapped_recovery(self):
        root = Path(os.environ["CHART_ATLAS_TRIAL_RUNS"])
        jobs = atlas.read(root, "jobs.json")
        self.assertEqual(len(verify_group(root, jobs)), 24)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            verify_group(root, jobs[:-1])
        with self.assertRaisesRegex(ValueError, "Reused"):
            verify_group(root, [dict(jobs[0], job=jobs[1]["job"]), *jobs[1:]])
        with self.assertRaisesRegex(ValueError, "recovery binding"):
            verify_group(root, [dict(item, interrupted=not item["interrupted"]) for item in jobs])
        mislabeled = [dict(item) for item in jobs]
        other = next(j for j in mislabeled if j["case"] != mislabeled[0]["case"]
                     and j["medium"] == mislabeled[0]["medium"]
                     and j["interrupted"] == mislabeled[0]["interrupted"])
        other["job"], mislabeled[0]["job"] = mislabeled[0]["job"], other["job"]
        with self.assertRaisesRegex(ValueError, "Wrong task binding"):
            verify_group(root, mislabeled)
