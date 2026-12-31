"""Mutation controls independent of the production pipeline or private rosters."""
import json
from types import SimpleNamespace
from unittest import TestCase

from shapely.geometry import LineString

from chart_chandler.contracts import canonical, digest
from chart_chandler.evaluate import pipelines
from chart_chandler.evaluate.pending import pending_report
from tests.acceptance.test_planned_atlas import fixture, STAMP
from chart_chandler.pdf_support import Point, Rect


class TreatmentControls(TestCase):
    def test_ink_families_and_incomplete_bindings(self):
        answers = dict(inks="alternative", symbols="diamond", pipeline="press", composition="folio")
        for key in answers:
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                pipelines.palette({k: v for k, v in answers.items() if k != key}, "atlas-survey-v1")
        for profile in ("atlas-survey-v1", "atlas-heath-v1", "atlas-ink-v1"):
            standard, alt = pipelines.palette({}, profile), pipelines.palette(answers, profile)
            self.assertEqual(set(standard), set(alt))
            self.assertTrue(all(standard[k] != alt[k] for k in standard if k != "road"))
            self.assertEqual(len(set(alt.values())), len(alt))
            if profile == "atlas-ink-v1":
                self.assertTrue(all(len(set(bytes.fromhex(v[1:]))) == 1 for v in alt.values()))

    def test_palette_must_be_painted_and_unbranded(self):
        colors = dict(paper="#FFFFFF", land="#FF0000")
        frame, page = Rect(1, 1, 19, 19), Rect(0, 0, 20, 20)
        marks = [dict(rect=page, fill=(1, 1, 1), fill_opacity=1), dict(rect=frame, fill=(1, 0, 0), fill_opacity=1)]
        sheet = SimpleNamespace(marks=SimpleNamespace(spans=[]), rect=page, get_drawings=lambda: marks)
        pipelines.check_colors(sheet, colors, frame)
        for index in range(2):
            orig = marks[index]
            for change in (dict(fill=(0, 0, 0)), dict(fill_opacity=.8)):
                marks[index] = dict(orig, **change)
                with self.assertRaisesRegex(ValueError, "background"):
                    pipelines.check_colors(sheet, colors, frame)
            marks[index] = orig
        sheet.marks.spans.append(dict(text="Press pipeline"))
        with self.assertRaisesRegex(ValueError, "cue"):
            pipelines.check_colors(sheet, colors, frame)

    def test_candidate_adapter_cannot_override_approved_treatment(self):
        for engine, other in (("press", "reportlab"), ("reportlab", "press")):
            spec, candidate, original = fixture()
            binding = json.loads(spec["restrictions"][-1])
            answers = binding["answers"]
            answers.update(imprint="neutral", edition="classic", composition="folio",
                           inks="alternative", symbols="diamond", pipeline=engine)
            binding["answers_sha256"] = digest(answers)
            spec["id"] = f"planned-{digest(answers)}-print"
            spec["restrictions"][-1] = canonical(binding).decode()
            spec["style"]["palette"] = pipelines.palette(answers, "atlas-ink-v1")
            candidate.update(adapter=engine, approved_spec_hash=digest(spec))
            result = pending_report(spec, candidate, original, created_at=STAMP)
            self.assertEqual(result["candidate_hash"], digest(candidate))
            with self.assertRaisesRegex(ValueError, "adapter"):
                pending_report(spec, dict(candidate, adapter=other), original, created_at=STAMP)
            spec["style"]["palette"] = pipelines.palette({}, "atlas-ink-v1")
            candidate["approved_spec_hash"] = digest(spec)
            with self.assertRaisesRegex(ValueError, "treatment"):
                pending_report(spec, candidate, original, created_at=STAMP)

    def test_wrong_standard_face_or_substitution(self):
        fonts = {}
        for name in ("Helvetica", "Helvetica-Bold"):
            record = {"/BaseFont": "/" + name, "/Subtype": "/Type1", "/Encoding": "/WinAnsiEncoding"}
            fonts[name] = SimpleNamespace(get_object=lambda rec=record: rec)
        sheet = SimpleNamespace(page={"/Resources": {"/Font": fonts}})
        self.assertEqual(pipelines.check_fonts(sheet, "field", "press"), ("Helvetica-Bold", "Helvetica-Bold"))
        for edition, pipeline in (("field", "reportlab"), ("classic", "press")):
            with self.assertRaisesRegex(ValueError, "font"):
                pipelines.check_fonts(sheet, edition, pipeline)
        record["/FontDescriptor"] = {"/FontFile2": "substitute"}
        with self.assertRaisesRegex(ValueError, "font"):
            pipelines.check_fonts(sheet, "field", "press")

    def test_diamond_surround_aperture_and_edges(self):
        centre, paper = (20, 20), (1, 1, 1)
        points = [Point(20, 16), Point(24, 20), Point(20, 24), Point(16, 20)]
        edges = [("l", p, points[(i+1)%4]) for i, p in enumerate(points)]
        mark = dict(items=edges, stroke_opacity=0)
        halo = dict(items=edges, stroke_opacity=1, fill_opacity=0, color=paper, width=1.4, dash=None)
        pipelines.stop_path(mark, "diamond", 4, centre, True, paper, halo)
        for earlier in (None, dict(halo, width=.9), dict(halo, color=(0, 0, 0)),
                        dict(halo, dash=([1, 2], 0)), dict(halo, items=edges[:-1])):
            with self.assertRaisesRegex(ValueError, "surround"):
                pipelines.stop_path(mark, "diamond", 4, centre, True, paper, earlier)
        for changed in ([*edges[1:], edges[1]], edges[::-1], edges[:-1]):
            with self.assertRaises(ValueError):
                pipelines.stop_path(dict(mark, items=changed), "diamond", 4, centre, False, paper)
        for shape, radius in (("round", 4), ("diamond", 2.4)):
            with self.assertRaises(ValueError):
                pipelines.stop_path(mark, shape, radius, centre, False, paper)

    def test_contour_period_and_overlap_registration(self):
        mark = dict(dash=([3, 1.5], 0), stroke_opacity=1)
        self.assertEqual(pipelines.contour(mark, "diamond", key=True), 0)
        for dashed in ([3, 1], [3], []):
            with self.assertRaisesRegex(ValueError, "contour"):
                pipelines.contour(dict(mark, dash=(dashed, 0)), "diamond")
        with self.assertRaisesRegex(ValueError, "contour"):
            pipelines.contour(mark, "round")
        with self.assertRaisesRegex(ValueError, "contour"):
            pipelines.contour(dict(mark, dash=([3, 1.5], 2)), "diamond", key=True)
        control = dict(contours=[LineString([(-5, 10), (10, 10)])])
        pipelines.registration(dict(contours=[((0, 10), .5)]), control)
        with self.assertRaisesRegex(ValueError, "phase"):
            pipelines.registration(dict(contours=[((0, 10), 0)]), control)
