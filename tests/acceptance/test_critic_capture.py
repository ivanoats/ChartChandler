"""Check isolated capture against generated practice sheets and a transport double."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import canonical, digest, digest_bytes
from scripts import critic_capture as capture, critic_holdout as holdout


NAME = "fixture:4b"
REVISION = ("a" * 64, "b" * 64)
REVIEWER = "TEST DOUBLE"
OBSERVATION = "Test answer about printed labels."


class CriticCapture(TestCase):
    @classmethod
    def setUpClass(cls):
        workspace = cls.enterClassContext(TemporaryDirectory())
        cls.dataset = Path(workspace) / "practice"
        cls.pin, _ = holdout.build(cls.dataset, practice=True)
        cls.questions = [holdout.read(p) for p in sorted(cls.dataset.glob("[AB]/*/question.json"))]

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())) / "trial"
        self.enterContext(patch("chart_chandler.agents.models._local", side_effect=AssertionError("network")))
        self.check = self.enterContext(patch.object(capture.Ollama, "_check", autospec=True))
        self.runtime = self.enterContext(patch.object(capture.Ollama, "answer", autospec=True, side_effect=self.fake))
        self.revision = self.enterContext(patch.object(capture, "revision", return_value=REVISION))
        self.enterContext(patch.dict(os.environ))
        for key in ("CI", "GITHUB_ACTIONS"):
            os.environ.pop(key, None)
        self.expected = digest(capture.prepare(self.root, self.dataset, self.pin, NAME))
        self.check.assert_not_called()
        self.runtime.assert_not_called()
        self.assertFalse((self.root / "consent.json").exists())

    def fake(self, model, wire, png, deadline):
        self.assertEqual(model.name, NAME)
        self.assertEqual(model.revision, REVISION[1])
        identity = dict(provider="ollama", name=NAME, revision=REVISION[1], payload_sha256=digest(wire),
                        options=dict(temperature=0, num_ctx=4096, num_predict=512))
        answer = dict(verdict="clear", feature=None, kind=None, observation=OBSERVATION,
                      uncertainty="Small sheet.")
        return identity, dict(text=json.dumps(answer), complete=True)

    def start(self, **changes):
        options = dict(expected=self.expected, reviewer=REVIEWER, confirm=True)
        return capture.run(self.root, self.dataset, **(options | changes))

    def test_only_a_confirmed_matching_proposal_can_reserve(self):
        for marker in ("CI", "GITHUB_ACTIONS"):
            with patch.dict(os.environ, {marker: "1"}), self.assertRaises(ValueError):
                self.start()
        for change in (dict(confirm=False), dict(expected="0" * 64), dict(reviewer=" ")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.start(**change)
        self.revision.return_value = (REVISION[0], "c" * 64)
        with self.assertRaises(ValueError):
            self.start()
        self.revision.return_value = REVISION
        path = self.root / "proposal.json"
        forged = holdout.read(path) | dict(max_cost_usd_per_job=5)
        path.write_bytes(canonical(forged))
        with self.assertRaises(ValueError):
            self.start(expected=digest(forged))
        self.assertFalse((self.root / "consent.json").exists())
        self.assertFalse(list(self.root.glob("*.call")))
        self.check.assert_not_called()
        self.runtime.assert_not_called()

    def test_unavailable_daemon_does_not_spend_the_first_sheet(self):
        self.check.side_effect = ValueError("Local model unavailable or timed out")
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.start(limit=1)
        self.check.assert_called_once()
        self.assertIs(self.check.call_args.args[2], True)
        self.runtime.assert_not_called()
        self.assertFalse(list(self.root.glob("*.call")))
        self.check.side_effect = None
        resumed = self.start(limit=1)
        self.assertEqual((resumed["reserved"], resumed["answered"], resumed["missing"]), (1, 1, 0))
        self.runtime.assert_called_once()
        self.assertEqual(digest_bytes(self.runtime.call_args.args[2]), self.questions[0]["image_sha256"])

    def test_an_interrupted_schedule_cannot_move_or_change_reviewer(self):
        self.start(limit=1)
        with self.assertRaises(ValueError):
            self.start(reviewer="A DIFFERENT TEST DOUBLE")
        moved = self.root.rename(self.root.parent / "elsewhere")
        with self.assertRaises(ValueError):
            capture.run(moved, self.dataset, self.expected, REVIEWER, confirm=True)
        self.runtime.assert_called_once()

    def test_each_sheet_is_an_isolated_turn_with_no_answer_feedback(self):
        self.start(limit=1)
        self.runtime.assert_called_once()
        with self.assertRaises(ValueError):
            capture.report(self.root, self.dataset, self.expected)
        self.start()
        self.assertEqual(len({call.args[0] for call in self.runtime.call_args_list}), 6)
        for question, call in zip(self.questions, self.runtime.call_args_list, strict=True):
            _, wire, png, _ = call.args
            self.assertEqual(digest_bytes(png), question["image_sha256"])
            self.assertEqual(set(wire), {"instructions", "input", "schema"})
            self.assertEqual(wire["input"], {k: v for k, v in question["request"].items() if k != "answer"})
            for hidden in (question["id"], self.pin, holdout.PRACTICE, REVIEWER, OBSERVATION):
                self.assertNotIn(hidden.encode(), canonical(wire))
        self.check.side_effect = AssertionError("daemon access during scoring")
        with patch.object(capture, "revision", side_effect=AssertionError("model metadata during scoring")):
            report = capture.report(self.root, self.dataset, self.expected)
        self.assertEqual(report["report"]["controls"]["clear"], 3)
        self.assertEqual(report["report"]["faults"]["misses"], 3)
        self.assertFalse(report["report"]["screen"]["criteria_met"])
        self.assertEqual(report["activity"]["cost_usd"], 0)
        replies = sorted(self.root.glob("*.response"))
        self.assertEqual(len(replies), 6)
        replies[0].write_bytes(replies[1].read_bytes())
        with self.assertRaises(ValueError):
            capture.report(self.root, self.dataset, self.expected)
        self.assertEqual(self.runtime.call_count, 6)

    def test_a_packet_id_cannot_escape_the_trial_directory(self):
        packet = self.questions[0].copy()
        del packet["sha256"]
        packet["id"] = "../elsewhere"
        packet["sha256"] = digest(packet)
        with patch.object(holdout, "read", side_effect=[packet, *self.questions[1:]]), self.assertRaises(ValueError):
            capture._packets(self.dataset)

    def test_non_object_progress_blocks_resume(self):
        self.start(limit=1)
        (self.root / "progress.json").write_bytes(canonical([]))
        with self.assertRaises(ValueError):
            self.start()
        self.runtime.assert_called_once()

    def test_a_second_capture_cannot_reserve_while_the_directory_is_busy(self):
        def competing_capture(model, wire, png, deadline):
            self.runtime.side_effect = self.fake
            with self.assertRaisesRegex(ValueError, "busy"):
                self.start(limit=1)
            return self.fake(model, wire, png, deadline)

        self.runtime.side_effect = competing_capture
        self.assertEqual(self.start(limit=1)["reserved"], 1)
        self.runtime.assert_called_once()

    def test_runtime_drift_blocks_both_resume_and_completed_report(self):
        self.start(limit=1)
        with patch.object(capture, "_runtime_sha256", return_value="c" * 64), self.assertRaises(ValueError):
            self.start()
        self.runtime.assert_called_once()
        self.assertEqual(self.start()["answered"], 6)
        with patch.object(capture, "_runtime_sha256", return_value="c" * 64), self.assertRaises(ValueError):
            capture.report(self.root, self.dataset, self.expected)

    def test_malformed_and_truncated_replies_are_preserved_and_scored_invalid(self):
        replies = []

        def invalid_reply(model, wire, png, deadline):
            identity, reply = self.fake(model, wire, png, deadline)
            if not replies:
                reply["text"] = '  {"verdict": "clear", broken}\n'
            else:
                reply["complete"] = False
            replies.append(reply.copy())
            return identity, reply

        self.runtime.side_effect = invalid_reply
        self.start(limit=2)
        ids = [q["id"] for q in self.questions[:2]]
        self.assertEqual([holdout.read(self.root / (i + ".response"))["answer"] for i in ids], replies)
        self.runtime.side_effect = self.fake
        resumed = self.start()
        self.assertEqual((resumed["answered"], resumed["missing"], resumed["failures"]), (6, 0, {}))
        report = capture.report(self.root, self.dataset, self.expected)["report"]
        self.assertEqual({c["id"] for c in report["cases"] if c["outcome"] == "invalid"}, set(ids))
        self.assertFalse(report["screen"]["complete"])
        self.assertEqual([digest_bytes(c.args[2]) for c in self.runtime.call_args_list],
                         [q["image_sha256"] for q in self.questions])

    def test_transport_failure_without_a_reply_is_never_retried(self):
        self.runtime.side_effect = ValueError("Local model unavailable or timed out")
        with self.assertRaises(ValueError):
            self.start()
        failed = self.questions[0]["id"]
        self.assertEqual([p.stem for p in self.root.glob("*.failure")], [failed])
        self.runtime.side_effect = self.fake
        resumed = self.start()
        self.assertEqual((resumed["reserved"], resumed["answered"], resumed["missing"]), (6, 5, 1))
        self.assertEqual(set(resumed["failures"]), {failed})
        self.assertEqual([digest_bytes(c.args[2]) for c in self.runtime.call_args_list],
                         [q["image_sha256"] for q in self.questions])
        report = capture.report(self.root, self.dataset, self.expected)
        self.assertEqual(report["activity"]["failures"], resumed["failures"])
        self.assertEqual([c["id"] for c in report["report"]["cases"] if c["outcome"] == "missing"], [failed])

    def test_losing_the_last_reservation_and_reply_does_not_allow_reissue(self):
        self.start(limit=2)
        for suffix in (".call", ".response"):
            (self.root / (self.questions[1]["id"] + suffix)).unlink()
        with self.assertRaises(ValueError):
            self.start()
        self.assertEqual(self.runtime.call_count, 2)

    def test_two_crashes_before_progress_publication_still_allow_recovery(self):
        write = capture._write
        for number in (1, 2):
            def interrupt(path, record, target=number):
                if path.name == "progress.json" and record["reserved"] == target:
                    raise KeyboardInterrupt
                write(path, record)

            with patch.object(capture, "_write", interrupt), self.assertRaises(KeyboardInterrupt):
                self.start()
            self.assertEqual(len(list(self.root.glob("*.call"))), number)
            self.runtime.assert_not_called()
        resumed = self.start()
        self.assertEqual((resumed["reserved"], resumed["answered"], resumed["missing"]), (6, 4, 2))
        self.assertEqual([digest_bytes(c.args[2]) for c in self.runtime.call_args_list],
                         [q["image_sha256"] for q in self.questions[2:]])

    def test_crash_consumes_the_reservation_and_retains_missing_sheet(self):
        def crash(model, wire, png, deadline):
            if self.runtime.call_count == 2:
                raise KeyboardInterrupt
            return self.fake(model, wire, png, deadline)

        self.runtime.side_effect = crash
        with self.assertRaises(KeyboardInterrupt):
            self.start()
        self.assertEqual(len(list(self.root.glob("*.call"))), 2)
        self.assertEqual(len(list(self.root.glob("*.response"))), 1)
        resumed = self.start()
        self.assertEqual((resumed["reserved"], resumed["answered"], resumed["missing"]), (6, 5, 1))
        self.assertEqual(len({digest_bytes(c.args[2]) for c in self.runtime.call_args_list}), 6)
        report = capture.report(self.root, self.dataset, self.expected)["report"]
        self.assertEqual([c["id"] for c in report["cases"] if c["outcome"] == "missing"], [self.questions[1]["id"]])
        self.assertFalse(report["screen"]["complete"])
        self.assertEqual(self.runtime.call_count, 6)
