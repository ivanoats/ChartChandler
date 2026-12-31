"""V3 schedule and practice separation, including tests without private inputs."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from chart_chandler import pilot, pilot_preview
from chart_chandler.contracts import ROOT, digest
from chart_chandler.pilot_schedule import (EDITIONS, SLOTS, deck, job_key, practice_schedule,
                                             score, simulate, styled_schedule)
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve


class GuidedDesignTests(TestCase):
    def test_full_crossing_and_choice_balance_under_randomization(self):
        # Dummy identities keep the combinatorial test independent of the private key.
        data = [dict(id=str(i), family=str(i//3), correct=i%4,
                     requirements=dict(imprint="neutral", geography=dict(source=str(i)))) for i in range(12)]
        for seed in (*range(64), 13001, 2**32-1):
            rows = styled_schedule(data, seed)
            self.assertEqual(rows, styled_schedule(data[::-1], seed))
            self.assertEqual(len({r["code"] for r in rows}), 48)
            self.assertEqual(len({job_key(r) for r in rows}), 48)
            for slot in SLOTS:
                editions = [r["edition"] for r in rows if r["slot"] == slot]
                for i in range(0, 12, 4):
                    self.assertCountEqual(editions[i:i+4], EDITIONS)
                self.assertTrue(all(a != b for a, b in zip(editions, editions[1:])))
            for item in data:
                group = [r for r in rows if r["brief"] == item["id"]]
                self.assertCountEqual([r["edition"] for r in group], EDITIONS)
                self.assertCountEqual([r["order"].index(item["correct"]) for r in group], range(4))
            for axis in ("slot", "edition"):
                counts = Counter((r[axis], r["order"].index(data[int(r["brief"])]["correct"])) for r in rows)
                self.assertEqual(len(counts), 16)
                self.assertEqual(set(counts.values()), {3})

    def test_practice_never_scores_and_missing_inputs_stop(self):
        examples = practice_schedule(["t01", "t02", "t03", "t04"], 77)
        with self.assertRaisesRegex(ValueError, "cannot be scored"):
            score(examples, {}, [])
        with TemporaryDirectory() as tmp, patch.object(pilot.pilot_oracle, "ROOT", Path(tmp)):
            with self.assertRaisesRegex(ValueError, "private task roster"):
                pilot.plan()

    def test_style_is_bound_to_the_approved_request(self):
        answers = dict(geography={"source": "fox-reach"}, purpose="Trace the trail",
                       audience="Walkers", page_budget=2, needs=["orientation"])
        for options in (dict(edition="classic"), dict(edition="other", imprint="neutral"),
                        dict(medium="web"), dict(medium="both", imprint="neutral", edition="classic")):
            self.assertEqual(propose(dict(answers, **options))["status"], "needs_input")
        specs = [drafts(propose(dict(answers, imprint="neutral", edition=e)))[0] for e in EDITIONS]
        self.assertEqual(len({digest(s) for s in specs}), 4)
        altered = deepcopy(specs[0])
        altered["restrictions"][-1] = specs[1]["restrictions"][-1]
        with self.assertRaises(ValueError):
            resolve(altered)


@skipUnless(all((ROOT / "fixtures/oracles" / f"s13-{key}.json").is_file()
                for key in ("practice", "masked")), "Private guided pilot inputs")
class GuidedPilotTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol, cls.specs, cls.cases, cls.rows = pilot._freeze(13001, version_id=3)
        cls.examples = pilot._examples(cls.protocol)

    def test_practice_cannot_change_denominators_or_replace_a_scored_answer(self):
        self.assertEqual(len(self.specs), 52)
        self.assertFalse(self.protocol["practice_scored"])
        self.assertEqual(len(self.rows), 48)
        self.assertEqual(len(self.examples), 16)
        self.assertEqual(len({row["code"] for row in self.rows + self.examples}), 64)
        controls = pilot._controls(self.cases, self.rows, 13001)
        self.assertEqual(controls["analysis"]["counts"]["rows"], 48)
        answer = simulate(self.examples, self.cases, 13001)[0]
        with self.assertRaises(ValueError):
            score(self.rows, self.cases, [answer, *controls["answers"][1:]])

    def test_only_examples_receive_feedback(self):
        evidence = {(b["id"], "deterministic"): dict(sheets=["file.png"] * b["pages"])
                    for b in self.protocol["briefs"]}
        for slot in SLOTS:
            public = deck(self.rows, slot, self.cases, evidence, practice=self.examples)
            rendered = pilot_preview.html(public)
            self.assertEqual(public["version"], "s13-deck-3")
            self.assertEqual([len(public[k]) for k in ("practice", "items")], [4, 12])
            self.assertTrue(all(i["solution"] for i in public["practice"]))
            self.assertFalse(any("solution" in i for i in public["items"]))
            for case in self.cases.values():
                if case["id"].startswith("p"):
                    self.assertNotIn(case["rationale"], rendered)
            for change in ({"edition": "classic"}, {"solution": "Transit style"},
                           {"audience": "Chart Chandler"}, {"question": "Operator/registry"},
                           {"sheets": ["maps/named-source.png"]}):
                altered = deepcopy(public)
                altered["practice"][0].update(change)
                with self.subTest(slot=slot, change=change), self.assertRaises(ValueError):
                    pilot_preview.html(altered)
            without_solution = deepcopy(public)
            del without_solution["practice"][0]["solution"]
            with self.assertRaises(ValueError):
                pilot_preview.html(without_solution)
            public["items"][0]["solution"] = "Not allowed"
            with self.assertRaises(ValueError):
                pilot_preview.html(public)
