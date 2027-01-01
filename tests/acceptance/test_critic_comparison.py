"""A6. Compare throwaway practice journals with known, different outcomes on paired sheets."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import canonical, digest, digest_bytes
from scripts import critic_capture as capture, critic_holdout as holdout
from scripts.critic_comparison import compare, markdown


# Each row gives the fault answer and the control answer, respectively.
LEFT = {"stream": ("concern", "clear"), "road": ("concern", "concern"), "water": ("clear", "clear")}
RIGHT = {"stream": ("concern", "concern"), "road": ("missing", "clear"), "water": ("invalid", "abstain")}


def journal(root, dataset, pin, questions, name, runtime, script, limit=None):
    elapsed = 0

    def answer(model, wire, png, deadline):
        nonlocal elapsed
        case, fault = questions[digest_bytes(png)]
        elapsed += 2 if case["kind"] else 0
        verdict = script[fault["kind"]][int(case["kind"] is None)]
        if verdict == "missing":
            raise TimeoutError("Test interruption")
        target = fault["target"] if verdict == "concern" else None
        reply = dict(verdict=verdict, feature=target, kind=fault["kind"] if target else None,
                     observation="Fixture observation", uncertainty="Fixture uncertainty")
        identity = dict(name=model.name, provider="ollama", revision=runtime, payload_sha256=digest(wire))
        text = "{Fixture malformed reply" if verdict == "invalid" else json.dumps(reply)
        return identity, dict(text=text, complete=True)

    folder = root / name
    with (patch.object(capture, "revision", return_value=(digest(name), runtime)),
          patch.object(capture, "monotonic", side_effect=lambda: elapsed),
          patch.object(capture.Ollama, "_check"),
          patch.object(capture.Ollama, "answer", autospec=True, side_effect=answer)):
        proposal = digest(capture.prepare(folder, dataset, pin, name + ":fixture"))
        args = folder, dataset, proposal, "TEST DOUBLE"
        try:
            capture.run(*args, confirm=True, limit=limit)
        except TimeoutError:
            capture.run(*args, confirm=True)
    return folder, proposal


def counts(both, left_only, right_only, neither):
    return dict(both=both, left_only=left_only, right_only=right_only, neither=neither)


class CriticComparison(TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.enterClassContext(patch.object(capture.models, "_local", side_effect=AssertionError("network")))
        cls.dataset = root / "practice"
        cls.pin, _ = holdout.build(cls.dataset, practice=True)
        key = holdout.read(cls.dataset / "private/key.json")
        faults = {case["pair"]: case for case in key if case["kind"]}
        questions = {}
        for case in key:
            (png,) = cls.dataset.glob(f"[AB]/{case['id']}/map.png")
            questions[digest_bytes(png.read_bytes())] = case, faults[case["pair"]]
        cls.image_digests = tuple(questions)
        cls.cases = key
        with patch.dict(os.environ):
            for flag in ("CI", "GITHUB_ACTIONS"):
                os.environ.pop(flag, None)
            args = root, cls.dataset, cls.pin, questions
            cls.left = journal(*args, "left", digest("one"), LEFT)
            cls.right = journal(*args, "right", digest("two"), RIGHT)
            cls.alias = journal(*args, "alias", digest("one"), LEFT)
            cls.pending = journal(*args, "pending", digest("three"), LEFT, limit=1)

    def setUp(self):
        for target, method in ((capture, "revision"), (capture.Ollama, "answer")):
            self.enterContext(patch.object(target, method, side_effect=AssertionError("offline only")))

    def test_replays_journals_offline_and_counts_both_twins_for_pair_credit(self):
        fake = self.left[0] / "report.json"
        fake.write_bytes(canonical({"report": {"screen": {"criteria_met": True}}}))
        self.addCleanup(fake.unlink)
        result = compare(self.dataset, self.pin, [self.left, self.right])
        self.assertEqual((result["mode"], result["pin"]), ("practice", self.pin))
        self.assertEqual(result["baseline"]["pairs"], dict(total=3, correct=3, accuracy=1))
        self.assertFalse(result["baseline"]["screen"]["criteria_met"])
        left, right = result["trials"]
        for trial, (root, proposal) in zip((left, right), (self.left, self.right), strict=True):
            self.assertEqual(trial["proposal_sha256"], proposal)
            self.assertEqual(trial["model"], holdout.read(root / "proposal.json")["model"])
            self.assertEqual(trial["cost_usd_per_job"], 0)
            self.assertFalse(trial["score"]["screen"]["criteria_met"])
        self.assertNotEqual(left["answers_sha256"], right["answers_sha256"])
        self.assertEqual(left["timing"], dict(measured=6, missing=0, total_seconds=6, mean_seconds=1))
        self.assertEqual(right["timing"], dict(measured=5, missing=1, total_seconds=4, mean_seconds=.8))
        self.assertEqual(left["score"]["faults"]["recall"], 2/3)
        score = right["score"]
        self.assertEqual(score["faults"]["recall"], 1/3)
        self.assertEqual(score["by_kind"]["road"]["missing"], 1)
        self.assertEqual(score["by_kind"]["water"]["invalid"], 1)
        self.assertEqual(score["controls"]["abstained"], 1)
        self.assertEqual(score["controls"]["false_alarm_rate"], 1/3)
        self.assertFalse(score["screen"]["complete"])
        first, second, paired = result["comparisons"]
        self.assertEqual((first["left"], first["right"]), ("baseline", self.left[1]))
        self.assertEqual((second["left"], second["right"]), ("baseline", self.right[1]))
        self.assertEqual(first["pairs"], counts(1, 2, 0, 0))
        self.assertEqual(second["faults"], counts(1, 2, 0, 0))
        self.assertEqual((paired["left"], paired["right"]), (self.left[1], self.right[1]))
        self.assertEqual(paired["faults"], counts(1, 1, 0, 1))
        self.assertEqual(paired["controls"], counts(0, 2, 1, 0))
        self.assertEqual(paired["pairs"], counts(0, 1, 0, 2))
        summary = markdown(result)
        self.assertIn("practice", summary)
        self.assertIn(self.pin, summary)
        self.assertIn("| 1/3 | 1/1 | 0/1 | 0/1 | 1/3 | 1 | 0/3 | No |", summary)
        self.assertIn("| Timed | Untimed | Mean s |", summary)
        self.assertIn("| 0 | 0 | 1 | 1 | 1 | 5 | 1 | 0.80 |", summary)
        self.assertIn("| pairs | 0 | 1 | 0 | 2 |", summary)
        for output in (canonical(result).decode(), summary):
            for text in ("Fixture observation", "Fixture uncertainty", "Fixture malformed reply", *self.image_digests):
                self.assertNotIn(text, output)
            for case in self.cases:
                self.assertNotIn(case["id"], output)
                self.assertNotIn(case["pair"], output)
                self.assertNotIn(case["sha256"], output)
                for name in case["names"]:
                    self.assertNotIn(name, output)

    def test_missing_responses_have_no_mean_time_in_either_format(self):
        # All six slots were reserved. Simulate loss of every reply after dispatch.
        for response in self.left[0].glob("*.response"):
            saved = response.rename(response.with_suffix(".saved"))
            self.addCleanup(saved.rename, response)
        result = compare(self.dataset, self.pin, [self.left])
        trial, = result["trials"]
        self.assertEqual(trial["timing"], dict(measured=0, missing=6, total_seconds=0, mean_seconds=None))
        self.assertEqual(trial["score"]["controls"]["missing"], 3)
        self.assertEqual(trial["score"]["faults"]["missing"], 3)
        self.assertIn("| 0 | 0 | 0 | 0 | 6 | 0 | 6 | — |", markdown(result))

    def test_rejects_unmatched_proposals_repeated_weights_and_pending_attempts(self):
        wrong = self.left[0], self.right[1]
        for trials in ([], [wrong], [self.left, self.left], [self.left, self.alias], [self.left, self.pending]):
            with self.subTest(trials=trials), self.assertRaises(ValueError):
                compare(self.dataset, self.pin, trials)
        with self.assertRaises(ValueError):
            compare(self.dataset, digest("another assignment"), [self.left])

    def test_single_model_comparison_rechecks_baseline_and_captured_bytes(self):
        trials = [self.left]
        result = compare(self.dataset, self.pin, trials)
        self.assertEqual(len(result["comparisons"]), 1)
        first, second = sorted(self.left[0].glob("*.response"))[:2]
        baseline = self.dataset / "private/baseline.json"
        for path, altered in ((baseline, b"{}"), (first, second.read_bytes())):
            original = path.read_bytes()
            try:
                path.write_bytes(altered)
                with self.subTest(file=path.name), self.assertRaises(ValueError):
                    compare(self.dataset, self.pin, trials)
            finally:
                path.write_bytes(original)
