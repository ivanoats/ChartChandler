"""The critic sees only the current sheet's printed names and type coordinates."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from chart_chandler.agents import local_vision as vision
from chart_chandler.contracts import canonical, digest, digest_bytes, validator


MODEL = dict(provider="ollama", name="fixture:4b", revision="a"*64)
NAMES = {"stop-1": "Fox Spring", "stop-2": "East Bend", "stop-3": "Twin Peak", "stop-4": "Dry Gulch",
         "stop-5": "Bend", "stop-6": "Old Mill"}
ISSUE = dict(finding="serious:stop:Fox Spring", location="Fox Spring",
             dimension="legibility_and_label_placement", observation="Type covers stream",
             remedy="Move the type", uncertainty="Fine lines")


class Grounding(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("chart_chandler.agents.models._local", side_effect=AssertionError("Network call")))
        self.enterContext(patch.object(vision, "revision", return_value=(MODEL["revision"], MODEL["revision"])))
        self.runtime = self.enterContext(patch.object(vision.Ollama, "answer", return_value=(MODEL, ISSUE)))
        self.pdf = self.root / "atlas.pdf"
        canvas = Canvas(str(self.pdf), pagesize=(400, 200))
        for name, x, y in [("Fox Spring", 100, 150), ("East Bend", 300, 140),
                           ("Twin Peak", 90, 80), ("Twin Peak", 310, 80), ("Old Mill", 200, 30)]:
            canvas.drawCentredString(x, y, name)
        canvas.showPage()
        canvas.drawString(90, 75, "Dry Gulch")
        canvas.save()
        img = BytesIO()
        Image.new("RGB", (800, 400)).save(img, "PNG")
        self.png = img.getvalue()
        hashes = {"atlas.pdf": digest_bytes(self.pdf.read_bytes()), "page-01.png": digest_bytes(self.png),
                  "page-02.png": digest_bytes(b"other image")}
        (self.root / "run.json").write_bytes(canonical(dict(sha256=hashes)))
        schema = deepcopy(validator("agents/run-manifest-v2").schema["properties"]["findings"]["items"])
        schema["properties"].pop("sheet")
        schema["required"].remove("sheet")
        stops = ["stop-1", "stop-2", "stop-3", "stop-4"]
        schema["properties"]["feature"] = dict(enum=[None, "sheet", "route", "legend", "title", *stops])
        self.request = dict(role="critic", input=dict(sheet=1, stops=stops), instructions="Inspect the sheet",
                            schema=schema, image_sha256=hashes["page-01.png"])
        self.adapter = vision.LocalVision(MODEL, NAMES, self.root / "calls", 2, lambda: None, grounded=True)
        self.adapter.set_sheet(1, self.pdf)

    def test_positions_and_exact_target_survive_receipt_recovery(self):
        original = deepcopy(self.request)
        identity, answer = self.adapter.answer(self.request, self.png, 123)
        wire = self.runtime.call_args.args[0]
        self.assertEqual(self.request, original)
        self.assertEqual(identity["grounding"], "printed-names-1")
        self.assertEqual(answer["feature"], "stop-1")
        self.assertEqual(answer["severity"], "serious")
        centers = wire["input"]["label_centers_percent"]
        # Twin Peak is repeated, Dry Gulch is off-sheet and Old Mill isn't granted.
        self.assertEqual(set(centers), {"Fox Spring", "East Bend"})
        self.assertAlmostEqual(centers["Fox Spring"][0], 25)
        self.assertAlmostEqual(centers["Fox Spring"][1], 25, delta=3)
        self.assertAlmostEqual(centers["East Bend"][0], 75)
        for excluded in [*NAMES, "Twin Peak", "Old Mill", "Dry Gulch"]:
            self.assertNotIn(excluded, json.dumps(wire))
        receipt = json.loads((self.adapter.folder / (digest(self.request) + ".call")).read_bytes())
        self.assertEqual(receipt["pdf_sha256"], digest_bytes(self.pdf.read_bytes()))
        self.assertEqual(receipt["wire"], wire)
        self.assertEqual(identity["transport_sha256"], digest(receipt))
        self.assertEqual(self.adapter.answer(self.request, self.png, 234), (identity, answer))
        self.runtime.assert_called_once()

    def test_conflicting_missing_and_off_sheet_mentions_abstain_without_retargeting(self):
        wire = vision._wire(self.request, NAMES, positions={"Fox Spring": [24, 22], "East Bend": [75, 30]})
        for changed in (dict(finding="minor:route"), dict(location="East Bend"), dict(location="upper right"),
                        dict(location="Fox Spring’s Ford"), dict(location="Fox Spring-east"),
                        dict(observation="Also Dry Gulch"), dict(remedy="Move East Bend instead"),
                        dict(uncertainty="Maybe East Bend"), dict(location="Fox Spring, sheet 02")):
            with self.subTest(changed=changed):
                answer = vision._decode(self.request, wire, ISSUE | changed, names=NAMES)
                self.assertEqual((answer["verdict"], answer["severity"], answer["feature"]), ("abstain", "none", None))
        for target in ("title", "legend", "sheet", "route"):
            generic = dict(ISSUE, finding=f"minor:{target}", location="upper edge")
            self.assertEqual(vision._decode(self.request, wire, generic, names=NAMES)["feature"], target)
        # 'Bend' is a separate stop elsewhere in the atlas.
        east = dict(ISSUE, finding="serious:stop:East Bend", location="east bend, west of the trail")
        self.assertEqual(vision._decode(self.request, wire, east, names=NAMES)["feature"], "stop-2")
        with self.assertRaisesRegex(ValueError, "Invalid local structured"):
            vision._decode(self.request, wire, dict(ISSUE, finding="minor:stop:Dry Gulch"), names=NAMES)

    def test_multi_line_stop_is_one_target_only_with_one_matching_background(self):
        def names(*, offset=0, copies=1, backing=True, pad_error=0, version="3"):
            canvas = Canvas(str(self.pdf), pagesize=(400, 200))
            size = 11
            canvas.setFont("Helvetica-Bold", size)
            for x in (100, 200)[:copies]:
                width = max(canvas.stringWidth(line, "Helvetica-Bold", size) for line in ("East", "Bend"))
                if backing:
                    height = 14 + size * 1.15
                    canvas.rect(x-width/2-size*.05, 100-height/2, width+size*.1+pad_error, height, stroke=0, fill=1)
                canvas.drawCentredString(x, 100-3.8+size*.575, "East")
                canvas.drawCentredString(x+offset, 100-3.8-size*.575, "Bend")
            canvas.save()
            run = json.loads((self.root / "run.json").read_bytes())
            run["sha256"]["atlas.pdf"] = digest_bytes(self.pdf.read_bytes())
            run["versions"] = {"road_clearance": version}
            (self.root / "run.json").write_bytes(canonical(run))
            self.adapter.set_sheet(1, self.pdf)
            return self.adapter.sheet[-1]

        targets = names()
        self.assertEqual(names(version="2"), targets)
        self.assertEqual(names(version="2", pad_error=.25), {})
        self.assertEqual(set(targets), {"East Bend"})
        self.assertEqual(targets["East Bend"][0], 25)
        self.assertAlmostEqual(targets["East Bend"][1], 50, delta=1)
        self.assertEqual(names(backing=False), {})
        self.assertEqual(names(offset=1), {})
        self.assertEqual(names(copies=2), {"East Bend": None})
        request = deepcopy(self.request)
        request["input"]["stops"] = ["stop-2"]
        self.assertEqual(names(pad_error=.25), {})
        with self.assertRaisesRegex(ValueError, "Sheet 1 grounded 0 of 1 stop names"):
            self.adapter.answer(request, self.png, 123)
        self.runtime.assert_not_called()
        self.assertFalse(list(self.adapter.folder.iterdir()))

        names()
        self.runtime.return_value = MODEL, dict(ISSUE, finding="serious:stop:East Bend", location="East Bend")
        _, answer = self.adapter.answer(request, self.png, 123)
        self.assertEqual(answer["feature"], "stop-2")
        self.runtime.assert_called_once()

    def test_centered_rows_accept_pdf_roundoff_only(self):
        # Two 11 pt lines in the Copper Vale PDF acquire slightly different
        # heights after PDF coordinates are converted to page coordinates.
        mask = dict(fill=True, stroke=False, x0=0, x1=21.1, width=21.1, top=0, bottom=26.65, height=26.65)
        page = SimpleNamespace(rects=[mask])
        top = dict(text="Gull", fontname="Bold", size=11, x0=2.55, x1=18.55, top=2, bottom=13)
        bottom = dict(top, text="Point", x0=.55, x1=20.55, top=14.65, bottom=25.65)

        def read(size):
            words = [top, dict(bottom, size=size)]
            return [row["text"] for row in vision._backed_names(page, words, clearance="4")]

        self.assertEqual(read(10.999999999999972), ["Gull Point"])
        self.assertEqual(read(10.999), [])

    def test_stepped_name_requires_two_registered_rows_and_matching_version(self):
        def names(*, offset=0, gap=0, pad_error=0, version="3", right=False, centered=False):
            canvas = Canvas(str(self.pdf), pagesize=(400, 200))
            canvas.setFont("Helvetica-Bold", 11)
            height = 7 + 11*.575
            words = ("Red", "Spring") if right else ("Meadow", "Run")
            for i, text in enumerate(words):
                width = canvas.stringWidth(text, "Helvetica-Bold", 11)
                x = (150-width if right else 100) + offset*i
                if centered:
                    x = 150-width/2 + offset*i
                canvas.rect(x-.55, 100-i*(height+gap), width+1.1+i*pad_error, height, stroke=0, fill=1)
                canvas.drawString(x, 100-3.8+(.5-i)*11*1.15, text)
            canvas.save()
            run = json.loads((self.root / "run.json").read_bytes())
            run["sha256"]["atlas.pdf"] = digest_bytes(self.pdf.read_bytes())
            run["versions"] = {"road_clearance": version}
            (self.root / "run.json").write_bytes(canonical(run))
            self.adapter.set_sheet(1, self.pdf)
            return self.adapter.sheet[-1]

        self.adapter.names = {"stop-1": "Meadow Run", "stop-2": "Meadow", "stop-3": "Run", "stop-4": "Red Spring"}
        self.assertEqual(set(names()), {"Meadow Run"})
        self.assertEqual(set(names(right=True)), {"Red Spring"})
        self.assertEqual(names(right=True, offset=.1), {})
        # For the staggered form the bottom right edge is inset by .15 em.
        stagger = dict(right=True, offset=-.15*11)
        self.assertEqual(names(**stagger), {})
        self.assertEqual(set(names(**stagger, version="4")), {"Red Spring"})
        self.assertEqual(set(names(**stagger, version="5")), {"Red Spring"})
        self.assertEqual(set(names(right=True, offset=-5.5, version="5")), {"Red Spring"})
        self.assertEqual(names(right=True, offset=-5.5, version="4"), {})
        self.assertEqual(names(right=True, offset=-6, version="5"), {})
        self.assertEqual(set(names(centered=True, right=True, version="5")), {"Red Spring"})
        self.assertEqual(names(centered=True, right=True, version="4"), {})
        self.assertEqual(names(centered=True, right=True, offset=.1, version="5"), {})
        self.assertEqual(names(centered=True, version="5"), {})
        self.assertEqual(names(right=True, offset=-1.7, version="4"), {})
        self.assertEqual(names(right=True, offset=1.65, version="4"), {})
        self.assertEqual(names(offset=-1.65, version="4"), {})
        self.assertEqual(names(version="4"), names())
        self.assertEqual(names(right=True, version="4"), names(right=True))
        self.assertEqual(names(version="2"), {})
        self.assertEqual(names(offset=.5), {})
        self.assertEqual(names(gap=.15), {})
        self.assertEqual(names(pad_error=.25), {})
        self.runtime.assert_not_called()

    def test_empty_corner_registration_is_scoped_to_version_five(self):
        lower = dict(x0=0., x1=24., width=24.)
        # The v4 reader checked right edges only, including narrow rows.
        tiny = dict(x0=24.65, x1=25.65, width=1.)
        self.assertTrue(vision._aligned_steps(tiny, lower, 11, "4"))
        self.assertFalse(vision._aligned_steps(tiny, lower, 11, "5"))
        for drift, expected in ((.0009, True), (.0011, False)):
            top = dict(x0=4+drift, x1=20+drift, width=16.)
            self.assertEqual(vision._aligned_steps(top, lower, 11, "5"), expected)

    def test_duplicate_catalog_names_are_unselectable(self):
        names = NAMES | {"stop-2": "Fox Spring"}
        wire = vision._wire(self.request, names, positions={"Fox Spring": [25, 24]})
        self.assertNotIn("Fox Spring", json.dumps(wire))
        self.assertEqual(vision._decode(self.request, wire, dict(ISSUE, finding="abstain"), names=names)["verdict"],
                         "abstain")

    def test_sheet_pdf_and_image_binding_precedes_dispatch(self):
        self.adapter.set_sheet(2, self.pdf)
        with self.assertRaisesRegex(ValueError, "grounded sheet"):
            self.adapter.answer(self.request, self.png, 123)
        with self.assertRaisesRegex(ValueError, "grounded sheet"):
            self.adapter.answer(dict(self.request, input=dict(self.request["input"], sheet=2)), self.png, 123)
        self.pdf.write_bytes(self.pdf.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "PDF changed"):
            self.adapter.set_sheet(1, self.pdf)
        with self.assertRaisesRegex(ValueError, "grounded sheet"):
            self.adapter.answer(self.request, self.png, 123)
        self.runtime.assert_not_called()
        self.assertFalse(list(self.adapter.folder.iterdir()))

    def test_grounded_repair_identity_and_legacy_isolation(self):
        self.runtime.return_value = MODEL, dict(action="stop")
        request = dict(role="repair", image_sha256=None, input={}, instructions="Choose",
                       schema=dict(properties=dict(action=dict(enum=["stop"]))))
        identity, _ = self.adapter.answer(request, None, 123)
        self.assertEqual(identity["grounding"], "printed-names-1")
        old = vision.LocalVision(MODEL, NAMES, self.adapter.folder, 2, lambda: None)
        with self.assertRaisesRegex(ValueError, "reservation"):
            old.answer(request, None, 123)
        self.runtime.assert_called_once()
