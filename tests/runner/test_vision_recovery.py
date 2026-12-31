"""Exercise the local receipt boundary with a fake runtime and throwaway records."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.agents import local_vision as vision
from chart_chandler.agents.answers import Saved
from chart_chandler.contracts import canonical, digest

MODEL = dict(provider="ollama", name="fixture:4b", revision="a"*64)
RUNTIME = "b"*64
REQUEST = dict(role="repair", instructions="Choose one", input=dict(sheet=1), image_sha256=None,
               schema=dict(properties=dict(action=dict(enum=["stop", "leaders"]))))
IDENTITY = dict(MODEL, revision=RUNTIME, options=dict(temperature=0), payload_sha256="c"*64)
ANSWER = dict(action="stop")


class VisionRecovery(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.answers = root / "answers"
        self.calls = root / "calls"
        self.call = self.calls / (digest(REQUEST) + ".call")
        self.response = self.call.with_suffix(".response")
        self.enterContext(patch("chart_chandler.agents.models._local", side_effect=AssertionError("Network access")))
        self.enterContext(patch.object(vision, "revision", return_value=(MODEL["revision"], RUNTIME)))
        self.runtime = self.enterContext(patch.object(vision.Ollama, "answer", return_value=(IDENTITY, ANSWER)))

    def adapter(self, model=MODEL, limit=1):
        return vision.LocalVision(model, {}, self.calls, limit, lambda: None)

    def test_restart_after_response_before_saved_at_limit(self):
        with (patch.object(Saved, "_save", side_effect=SystemExit),
              patch.object(vision, "_sync_dir", wraps=vision._sync_dir) as sync,
              self.assertRaises(SystemExit)):
            Saved(self.adapter(), self.answers).answer(REQUEST, None, 123)
        self.assertEqual(sync.call_count, 2)
        self.assertFalse(self.answers.exists())
        self.assertEqual(set(self.calls.iterdir()), {self.call, self.response})
        original = self.response.read_bytes()
        identity, answer = Saved(self.adapter(), self.answers).answer(REQUEST, None, 234)
        self.assertEqual(answer, ANSWER)
        self.assertEqual(identity["revision"], MODEL["revision"])
        self.assertEqual(identity["runtime_sha256"], RUNTIME)
        self.assertEqual(identity["transport_sha256"], digest(json.loads(self.call.read_bytes())))
        self.assertEqual(json.loads((self.answers / (digest(REQUEST)+".json")).read_bytes())["model"], identity)
        self.assertEqual(self.response.read_bytes(), original)
        with self.assertRaisesRegex(ValueError, "limit"):
            self.adapter().answer(dict(REQUEST, input=dict(sheet=2)), None, 345)
        self.runtime.assert_called_once()

    def test_interrupted_write_never_publishes_a_partial_reply_or_repeats_the_call(self):
        write = vision._write

        def interrupt(path, raw):
            if self.call.exists():
                write(path, raw[:5])
                raise SystemExit
            write(path, raw)

        with patch.object(vision, "_write", side_effect=interrupt), self.assertRaises(SystemExit):
            self.adapter().answer(REQUEST, None, 123)
        self.assertEqual(list(self.calls.iterdir()), [self.call])
        with self.assertRaisesRegex(ValueError, "Reserved call.*Preserve"):
            self.adapter(limit=2).answer(REQUEST, None, 234)
        self.runtime.assert_called_once()

    def test_changed_call_reply_or_model_never_reaches_saved(self):
        self.adapter().answer(REQUEST, None, 123)
        receipt = json.loads(self.call.read_bytes())
        raw = self.response.read_bytes()
        changed = json.loads(raw) | dict(answer=dict(action="leaders"))
        cases = [
            (canonical(receipt | dict(role="critic")), raw),
            (canonical(receipt), b"{"),
            (canonical(receipt), canonical(changed)),
            (canonical(receipt), vision._response(receipt, IDENTITY | dict(revision="d"*64), ANSWER)),
            (canonical(receipt), vision._response(receipt, IDENTITY, dict(action="erase"))),
            (canonical(receipt), vision._response(receipt | dict(request_sha256="f"*64), IDENTITY, ANSWER)),
        ]
        for index, (call, reply) in enumerate(cases):
            self.call.write_bytes(call)
            self.response.write_bytes(reply)
            with self.subTest(case=index), self.assertRaisesRegex(ValueError, "Reserved call.*Preserve"):
                Saved(self.adapter(limit=2), self.answers).answer(REQUEST, None, 234)
        self.response.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "Reserved call"):
            self.adapter(dict(MODEL, name="other:4b")).answer(REQUEST, None, 234)
        self.call.unlink()
        with self.assertRaisesRegex(ValueError, "Reserved call"):
            self.adapter().answer(REQUEST, None, 234)
        self.assertFalse(self.answers.exists())
        self.runtime.assert_called_once()
