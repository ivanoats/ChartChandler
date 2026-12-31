"""Optional A6 audit of the selected S13 baseline, read-only and without responses."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from html.parser import HTMLParser
from itertools import combinations, product
import json
import math
import os
from pathlib import Path
import sqlite3
from unittest import TestCase, skipUnless

from PIL import Image
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from chart_chandler.contracts import digest
from chart_chandler.evaluate import atlas, editions, pilot_oracle, pipelines, print_stages

TRIAL = os.getenv("CHART_S13_TRIAL_RUNS")
COMPOSITIONS = ("folio", "frieze")


class ReaderPages(HTMLParser):
    """Read the displayed order independently from the deck JSON and renderer."""

    def __init__(self, html):
        super().__init__()
        self.articles = []
        self.answer_open = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.articles.append(dict(choices=[], sheets=[], questions=[], solutions=[], details=0))
        elif tag == "details":
            self.articles[-1]["details"] += 1
            self.answer_open = True
            if "open" in attrs:
                raise ValueError("Expected collapsed worked answer")
        elif tag == "img":
            self.articles[-1]["sheets"].append(attrs["src"])
        self.capture = {"li": "choices", "h2": "questions"}.get(tag)
        if attrs.get("class") == "explanation":
            if not self.answer_open:
                raise ValueError("Worked answer outside disclosure")
            self.capture = "solutions"

    def handle_data(self, data):
        if data.strip() and getattr(self, "capture", None):
            self.articles[-1][self.capture].append(data)

    def handle_endtag(self, tag):
        if tag == "details":
            self.answer_open = False
        self.capture = None


@skipUnless(TRIAL, "Set CHART_S13_TRIAL_RUNS to a completed pilot rehearsal directory")
class PilotSheets(TestCase):
    def test_every_task_can_be_resolved_on_delivered_frames(self):
        folder = Path(TRIAL).resolve() / "operator"
        registry = folder / "registry"
        evidence = json.loads((folder / "evidence.json").read_bytes())
        plan = json.loads((folder / "plan.json").read_bytes())
        version = plan["version"]
        self.assertIn(version, ("s13-plan-1", "s13-plan-2", "s13-plan-3", "s13-plan-4", "s13-plan-5", "s13-plan-6"))
        masked = version != "s13-plan-1"
        tasks = pilot_oracle.masked_cases() if masked else pilot_oracle.cases()
        name = "s13-masked.json" if masked else "s13.json"
        roster = json.loads((pilot_oracle.ROOT / "fixtures/oracles" / name).read_bytes())
        practice = []
        pairs = list(zip(roster, tasks, strict=True))
        compositions = {}
        factors = {}
        choices = pipelines.CHOICES
        if version == "s13-plan-6":
            self.assertEqual(plan["stages"], {k: list(v) for k, v in print_stages.CHOICES.items()})
            choices = choices | print_stages.CHOICES
        if version in ("s13-plan-5", "s13-plan-6"):
            self.assertEqual(plan["treatments"], {k: list(v) for k,v in pipelines.CHOICES.items()})
            factors = {b["id"]: {k: b[k] for k in choices} for b in plan["briefs"]}
        if version in ("s13-plan-4", "s13-plan-5", "s13-plan-6"):
            self.assertCountEqual(plan["compositions"], COMPOSITIONS)
            compositions = {b["id"]: b["composition"] for b in plan["briefs"]}
            self.assertEqual(Counter(compositions.values()), dict.fromkeys(COMPOSITIONS, 26))
        if version in ("s13-plan-3", "s13-plan-4", "s13-plan-5", "s13-plan-6"):
            practice = pilot_oracle.practice_cases()
            examples = json.loads((pilot_oracle.ROOT / "fixtures/oracles/s13-practice.json").read_bytes())
            self.assertIs(plan["practice_scored"], False)
            self.assertEqual(plan["practice_sha256"], digest(practice))
            self.assertEqual(plan["editions"], list(editions.EDITION))
            jobs = [(i, t, e, False) for i, t in pairs for e in editions.EDITION]
            jobs.extend((i, t, e, True) for i, t, e in zip(examples, practice, editions.EDITION, strict=True))
            pairs = []
            for item, task, edition, example in jobs:
                key = task["id"] + "-" + edition
                brief, = [b for b in plan["briefs"] if b["id"] == key]
                self.assertEqual((brief["task"], brief["edition"]), (task["id"], edition))
                self.assertIs(brief["practice"], example)
                request = dict(task["requirements"], edition=edition)
                if compositions:
                    request["composition"] = compositions[key]
                if factors:
                    request.update(factors[key])
                pairs.append((item, dict(task, id=key, requirements=request)))
            self.assertEqual(len(plan["briefs"]), 52)
        presented = set()
        self.assertCountEqual([record["brief"] for record in evidence], [task["id"] for _, task in pairs])
        uri = (registry / "jobs.sqlite3").as_uri() + "?mode=ro"
        db = self.enterContext(closing(sqlite3.connect(uri, uri=True)))
        for item, task in pairs:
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
                if factors:
                    key = stages["candidate"]["key"]
                    self.assertRegex(key, r"^[a-f0-9]{64}$")
                    candidate = base / "attempts" / key / "artifacts" / "candidate-manifest.json"
                    manifest = json.loads(candidate.read_bytes())
                    self.assertEqual(manifest["adapter"], factors[task["id"]]["pipeline"])
                    self.assertEqual(manifest["approved_spec_hash"], digest(spec))
                    self.assertEqual(manifest["fonts"], plan["fonts"][manifest["adapter"]][task["requirements"]["edition"]])
                art = base / "attempts" / stages["render"]["key"] / "artifacts"
                source = base / "attempts" / stages["source"]["key"] / "artifacts"
                if version == "s13-plan-6":
                    versions = atlas.read(art, "run.json")["versions"]
                    self.assertEqual(manifest["tools"], [dict(id=k, revision=v) for k, v in sorted(versions.items())])
                    print_stages.check_versions(task["requirements"], versions)
                    atlas.rasters(art, spec["print"], spec)
                    for stage, entry in stages.items():
                        if stage.startswith("render-"):
                            self.assertRegex(entry["key"], r"^[a-f0-9]{64}$")
                            previous = base / "attempts" / entry["key"] / "artifacts"
                            run = atlas.read(previous, "run.json")
                            self.assertEqual(run["spec_sha256"], digest(spec))
                            print_stages.check_versions(task["requirements"], run["versions"])
                refs = atlas.controls(spec, art, source)
                sheets = atlas.layout(spec, art, len(refs))
                if compositions:
                    self.assertTrue(all(s["composition"] == compositions[task["id"]] for s in sheets))
                    atlas.label_check(sheets, refs[0]["frame"])
                self.assertEqual(len(sheets), item["pages"])
                for name in ["atlas.pdf", *(f"page-{i:02}.png" for i in range(1, len(sheets)+1))]:
                    self.assertEqual(sha256((art / name).read_bytes()).hexdigest(), binding["artifacts"][name])
                if masked:
                    self.assertEqual(task["requirements"]["imprint"], "neutral")
                    atlas.check_imprint(art, sheets, spec["title"], refs[0]["request"]["family"])
                    self.assertEqual(record["sheets"], [f"page-{i:02}.png" for i in range(1, len(sheets)+1)])
                    for name in record["sheets"]:
                        with Image.open(art / name) as page:
                            fingerprint = sha256(page.convert("RGB").tobytes()).hexdigest()
                        self.assertNotIn(fingerprint, presented)
                        presented.add(fingerprint)
                atlas.check_marks(sheets, refs, spec["style"]["palette"])
                atlas.scale(sheets, refs, None)
                self.check_task(item, task, sheets, refs)

        if masked:
            self.check_orders(folder, evidence, tasks, practice, compositions, factors)

    def check_orders(self, folder, evidence, tasks, practice, compositions, factors):
        """Match the final reader files to independent keys and the verified map bytes."""
        assignments = json.loads((folder / "assignments.json").read_bytes())
        indexed = {t["id"]: t for t in tasks}
        examples = {t["id"]: t for t in practice}
        originals = {r["brief"]: r for r in evidence}
        positions, keys = defaultdict(list), defaultdict(list)
        styles, practice_positions = defaultdict(list), defaultdict(list)
        style_keys = defaultdict(list)
        composition_keys = defaultdict(list)
        codes = set()
        self.assertEqual(len(assignments), 48)
        if practice:
            warmup = json.loads((folder / "practice.json").read_bytes())
            self.assertEqual(len(warmup), 16)
            controls = json.loads((folder / "software-controls.json").read_bytes())
            self.assertCountEqual([a["code"] for a in controls["answers"]], [r["code"] for r in assignments])
        staged = any("rasterizer" in row for row in factors.values())
        choices = pipelines.CHOICES
        if staged:
            choices = choices | print_stages.CHOICES
            combo = Counter(tuple(row[k] for k in print_stages.CHOICES) for row in assignments)
            self.assertEqual(combo, dict.fromkeys(product(*print_stages.CHOICES.values()), 6))
            all_axes = {"composition": COMPOSITIONS, **choices}
            for a, b in combinations(all_axes, 2):
                counts = Counter((row[a], row[b]) for row in assignments)
                self.assertEqual(counts, dict.fromkeys(product(all_axes[a], all_axes[b]), 12), (a, b))
        if factors:
            axes = {"composition": COMPOSITIONS, **pipelines.CHOICES}
            joint = Counter(tuple(row[k] for k in axes) for row in assignments)
            self.assertEqual(joint, dict.fromkeys(product(*axes.values()), 3))
            for row in assignments + warmup:
                self.assertEqual({k: row[k] for k in choices},
                                 factors[row["brief"] + "-" + row["edition"]])
            for k, allowed in choices.items():
                for axis, values, target in (("edition", editions.EDITION, 6), ("brief", indexed, 2)):
                    for value in values:
                        self.assertEqual(Counter(r[k] for r in assignments if r[axis] == value),
                                         dict.fromkeys(allowed, target))
                for option in allowed:
                    self.assertEqual(Counter(r["order"].index(indexed[r["brief"]]["correct"])
                                             for r in assignments if r[k] == option), dict.fromkeys(range(4), 6))
        if compositions:
            for row in assignments + warmup:
                self.assertEqual(row["composition"], compositions[row["brief"] + "-" + row["edition"]])
            for key in indexed:
                self.assertEqual(Counter(r["composition"] for r in assignments if r["brief"] == key),
                                 dict.fromkeys(COMPOSITIONS, 2))
            for edition in editions.EDITION:
                self.assertEqual(Counter(r["composition"] for r in assignments if r["edition"] == edition),
                                 dict.fromkeys(COMPOSITIONS, 6))
            for a, b in combinations(editions.EDITION, 2):
                self.assertEqual(sum(compositions[key+"-"+a] == compositions[key+"-"+b] for key in indexed), 4)
        for n in range(1, 5):
            deck = folder.parent / "decks" / f"{n:02}"
            data = json.loads((deck / "deck.json").read_bytes())
            rows = [r for r in assignments if r["slot"] == f"sim-{n}"]
            self.assertCountEqual([r["brief"] for r in rows], list(indexed))
            if practice:
                self.assertEqual(set(data), {"practice", "items", "version"})
                expected = "s13-deck-5" if factors else "s13-deck-4" if compositions else "s13-deck-3"
                self.assertEqual(data["version"], "s13-deck-6" if staged else expected)
                html = (deck / "index.html").read_text()
                if compositions:
                    for text in [html, json.dumps(data)]:
                        self.assertNotRegex(text.lower(), r"\b(?:frieze|folio)\b|operator/|chart[\W_]*chandler")
                        if factors:
                            self.assertNotRegex(text.lower(), r"reportlab|pypdf|press pipeline|(?:round|diamond) symbols"
                                                              r"|(?:standard|alternative) inks")
                        if staged:
                            self.assertNotRegex(text.lower(), r"poppler|pdfium|pdftoppm|compositor|rasterizer"
                                                              r"|(?:atlas|survey) preparation|classic lettering")
                reader = ReaderPages(html)
                public = data["practice"] + data["items"]
                self.assertEqual(reader.articles, [
                    dict(questions=[item["question"]], choices=item["choices"], sheets=item["sheets"],
                         solutions=[item["solution"]] if "solution" in item else [], details=int("solution" in item))
                    for item in public])
                for task in tasks:
                    self.assertNotIn(task["rationale"], html)
                expected_files = {"index.html", "deck.json", *(path for item in public for path in item["sheets"])}
                self.assertEqual({str(f.relative_to(deck)) for f in deck.rglob("*") if f.is_file()}, expected_files)
                self.assertEqual(Counter(r["edition"] for r in rows), dict.fromkeys(editions.EDITION, 3))
                practice_rows = [r for r in warmup if r["slot"] == f"sim-{n}"]
                self.assertCountEqual([r["brief"] for r in practice_rows], list(examples))
                if factors:
                    for k, allowed in choices.items():
                        self.assertEqual(Counter(r[k] for r in rows), dict.fromkeys(allowed, 6))
                        self.assertEqual(Counter(r[k] for r in practice_rows), dict.fromkeys(allowed, 2))
                    if staged:
                        for a, b in combinations(print_stages.CHOICES, 2):
                            self.assertEqual(len({(r[a], r[b]) for r in practice_rows}), 4)
                    for a, b in combinations(pipelines.CHOICES, 2):
                        self.assertEqual(len({(r[a], r[b]) for r in practice_rows}), 4)
                if compositions:
                    self.assertEqual(Counter(r["composition"] for r in practice_rows), dict.fromkeys(COMPOSITIONS, 2))
                self.assertCountEqual([r["edition"] for r in practice_rows], list(editions.EDITION))
                for i, (item, row) in enumerate(zip(data["practice"], practice_rows, strict=True)):
                    key = row["brief"]
                    practice_positions[key].append(i)
                    original = originals[key + "-" + row["edition"]]
                    self.check_item(item, row, examples[key], original, deck, codes, practice=True)
            families, answers = [], []
            for i, (item, row) in enumerate(zip(data["items"], rows, strict=True)):
                key = row["brief"]
                task = indexed[key]
                if practice:
                    styles[key].append(row["edition"])
                original = originals[key + "-" + row["edition"] if practice else key]
                self.check_item(item, row, task, original, deck, codes)
                positions[key].append(i)
                families.append(task["family"])
                answers.append(item["choices"].index(task["choices"][task["correct"]]))
                keys[key].append(answers[-1])
                if practice:
                    style_keys[row["edition"]].append(answers[-1])
                if compositions:
                    composition_keys[row["composition"]].append(answers[-1])
            self.assertEqual(Counter(answers), dict.fromkeys(range(4), 3))
            self.assertTrue(all(a != b for a, b in zip(families, families[1:])))
            for start in range(0, 12, 4):
                self.assertEqual(len(set(families[start:start+4])), 4)
                if compositions:
                    self.assertEqual(Counter(r["composition"] for r in rows[start:start+4]),
                                     dict.fromkeys(COMPOSITIONS, 2))
                if factors:
                    self.assertEqual(Counter(r["pipeline"] for r in rows[start:start+4]),
                                     dict.fromkeys(pipelines.CHOICES["pipeline"], 2))
                if practice:
                    self.assertCountEqual([r["edition"] for r in rows[start:start+4]], list(editions.EDITION))
        for key in indexed:
            self.assertCountEqual(keys[key], range(4))
            self.assertCountEqual([p // 6 for p in positions[key]], [0, 0, 1, 1])
            self.assertEqual({p // 4 for p in positions[key]}, {0, 1, 2})
            if practice:
                self.assertCountEqual(styles[key], list(editions.EDITION))
        for choices in composition_keys.values():
            self.assertEqual(Counter(choices), dict.fromkeys(range(4), 6))
        for choices in style_keys.values():
            self.assertEqual(Counter(choices), dict.fromkeys(range(4), 3))
        for key in examples:
            self.assertCountEqual(practice_positions[key], range(4))

    def check_item(self, item, row, task, original, deck, codes, *, practice=False):
        self.assertRegex(item["code"], r"^[0-9a-f]{16}$")
        self.assertNotIn(item["code"], codes)
        codes.add(item["code"])
        self.assertCountEqual(row["order"], range(4))
        expected = dict(code=row["code"], task=task["requirements"]["purpose"],
                        audience=task["requirements"]["audience"], scale=task["scale"],
                        question=task["question"], choices=[task["choices"][j] for j in row["order"]],
                        sheets=[])
        if practice:
            self.assertIn(task["choices"][task["correct"]], task["rationale"])
            expected["solution"] = task["rationale"]
        for number, sheet in enumerate(original["sheets"], 1):
            path = f"maps/{item['code']}-{number:02}.png"
            expected["sheets"].append(path)
            self.assertEqual(sha256((deck / path).read_bytes()).hexdigest(),
                             original["binding"]["artifacts"][sheet])
        self.assertEqual(item, expected)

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
                edition = task["requirements"].get("edition", "field")
                casing = editions.EDITION[edition][2] / 2 + .05
                obscured = unary_union([
                    *(box(*mark["box"]).buffer(1) for mark in sheet["labels"] + sheet["symbols"]),
                    *(LineString(seg).buffer(casing) for seg in sheet["layers"]["route"]),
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
