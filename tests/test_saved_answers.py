"""Restarts on saved answers. Model doubles only, with no network or sign-in."""
import ast
from importlib.util import resolve_name
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import cli
from chart_chandler.agents.answers import Saved
from chart_chandler.agents.models import Ollama, ask
from chart_chandler.agents.proof import proof
from chart_chandler.contracts import ROOT, digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import Factory

CORE = ROOT / "services/factory/chart_chandler"
SCHEMA = dict(type="object", properties=dict(ok=dict(type="boolean")), required=["ok"])
REQUEST = dict(role="critic", input=dict(sheet=1))
CRITIQUE = dict(verdict="abstain", observation="Cannot see the name clearly",
                uncertainty="Small text", location="Upper left")
DECISION = dict(action="alternates", reason="Give crowded names more space.")


class Interrupted(Exception):
    pass


class Double:
    """Answer by role and count calls. Stop before call number `stop`."""
    name = "double:v1"

    def __init__(self, answer=None, stop=None):
        self.fixed, self.stop, self.calls = answer, stop, []

    def answer(self, request, png, deadline):
        if len(self.calls) == self.stop:
            raise Interrupted
        self.calls.append(request)
        if self.fixed is not None:
            return dict(provider="test-double"), self.fixed
        return dict(provider="test-double"), CRITIQUE if request["role"] == "critic" else DECISION


class SavedAnswerTests(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.answers = self.base / "answers"

    def turn(self, model, request=REQUEST):
        return Saved(model, self.answers).answer(request, None, monotonic() + 10)

    def test_same_request_is_asked_once(self):
        model = Double(dict(ok=True))
        first = self.turn(model)
        again = self.turn(model)
        self.assertEqual(first, again)
        self.assertEqual(len(model.calls), 1)
        self.turn(model, dict(REQUEST, input=dict(sheet=2)))
        self.assertEqual(len(model.calls), 2)
        self.assertEqual({p.stat().st_mode & 0o77 for p in [self.answers, *self.answers.iterdir()]}, {0})

    def test_invalid_advice_is_saved_and_refused_again(self):
        model = Double(dict(approved=True))
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "Invalid critic advice"):
                ask(Saved(model, self.answers), "critic", "Look", {}, SCHEMA, [], monotonic() + 10)
        self.assertEqual(len(model.calls), 1)

    def test_damaged_or_foreign_answers_stop_without_a_call(self):
        self.turn(Double(dict(ok=True)))
        path, = self.answers.iterdir()
        raw = path.read_bytes()
        record = json.loads(raw)
        model = Double(dict(ok=False))
        for bad in (b"", b"[]", raw[:-1], raw + b"\n", raw.replace(b"true", b"false"), b"[" * 100_000,
                    json.dumps(record | {"version": "other"}).encode()):
            path.write_bytes(bad)
            with self.subTest(bad=bad[:20]), self.assertRaisesRegex(ValueError, "changed"):
                self.turn(model)
        path.write_bytes(raw)
        model.name = "other:v1"
        with self.assertRaisesRegex(ValueError, "Another model"):
            self.turn(model)
        path.rename(self.base / "elsewhere")
        for target in (self.base / "elsewhere", self.base / "missing"):
            path.symlink_to(target)
            with self.assertRaisesRegex(ValueError, "regular"):
                self.turn(model)
            path.unlink()
        self.assertEqual(model.calls, [])

    def test_first_of_two_racing_answers_is_kept(self):
        test = self

        class Slow(Double):
            def answer(self, request, png, deadline):
                test.turn(Winner(dict(ok=True)))
                return super().answer(request, png, deadline)

        class Winner(Double):
            pass

        Winner.__name__ = "Slow"
        self.assertEqual(self.turn(Slow(dict(ok=False)))[1], dict(ok=True))
        self.assertEqual(len(list(self.answers.iterdir())), 1)

    @patch("chart_chandler.agents.models._local")
    def test_resumed_run_refuses_different_weights(self, local):
        def tags(letter):
            return dict(models=[dict(name="demo:v1", size=1, digest=letter*64)])
        reply = dict(model="demo:v1", done_reason="stop", message=dict(content='{"ok":true}'))
        request = dict(REQUEST, instructions="Look", schema=SCHEMA)
        local.side_effect = [tags("a"), reply, tags("a")]
        self.turn(Ollama("demo:v1"), request)
        restarted = Ollama("demo:v1")
        self.turn(restarted, request)
        self.assertEqual(local.call_count, 3)
        local.side_effect = [tags("b")]
        with self.assertRaisesRegex(ValueError, "model changed"):
            self.turn(restarted, dict(request, input=dict(sheet=2)))

    def test_killed_save_leaves_a_whole_answer_or_none(self):
        script = """
import os, sys
from pathlib import Path
from time import monotonic
from tests.test_saved_answers import Double, REQUEST
from chart_chandler.agents.answers import Saved
folder, stop, seen = sys.argv[1], int(sys.argv[2]), 0
def step(event, args):
    global seen
    if event in ("open", "os.link", "os.remove", "os.mkdir") and folder in str(args[0]):
        seen += 1
        if seen == stop:
            os._exit(9)
model = Double(dict(ok=True))
sys.addaudithook(step)
Saved(model, Path(folder)).answer(REQUEST, None, monotonic() + 10)
print(len(model.calls))
"""
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(CORE.parent), str(ROOT)]))

        def run(folder, stop):
            return subprocess.run([sys.executable, "-c", script, str(folder), str(stop)],
                                  env=env, cwd=ROOT, capture_output=True, text=True)
        outcomes = set()
        for stop in range(1, 20):
            folder = self.base / f"kill-{stop}"
            result = run(folder, stop)
            if result.returncode == 0:
                break
            self.assertEqual(result.returncode, 9, result.stderr)
            saved = bool(list(folder.glob("*.json")))
            again = run(folder, 0)
            self.assertEqual(again.stdout.strip(), "0" if saved else "1", again.stderr)
            outcomes.add(saved)
        else:
            self.fail("The save never finished")
        self.assertEqual(outcomes, {True, False})

    def approved(self):
        factory = Factory(self.base / "test-registry")
        spec = drafts(propose(json.loads((ROOT / "examples/intake/workshop.json").read_bytes())))[0]
        entry = factory.store.create(spec)
        return factory, factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE · synthetic test")["id"]

    def test_proof_stopped_at_every_turn_finishes_with_the_same_files(self):
        factory, approval = self.approved()

        def run(model, output, answers):
            saved = Saved(model, answers)
            return proof(factory, approval, saved, saved, output)
        whole = Double()
        expected = run(whole, self.base / "whole", self.base / "whole-answers")
        self.assertEqual(len(whole.calls), 5)
        calls = []
        for turn in range(4):
            model = Double(stop=1)
            with self.assertRaises(Interrupted):
                run(model, self.base / f"stopped-{turn}", self.answers)
            calls += model.calls
        last = Double(stop=1)
        self.assertEqual(run(last, self.base / "resumed", self.answers), expected)
        self.assertEqual(calls + last.calls, whole.calls)

        def files(folder):
            return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*")
                    if p.is_file() and p.suffix in (".pdf", ".png") or p.name in ("advice.json", "summary.json")}
        self.assertEqual(files(self.base / "resumed"), files(self.base / "whole"))

    def test_repeating_an_interrupted_command_resumes_it(self):
        factory, approval = self.approved()
        output = self.base / "proof"
        models = [Double(stop=2), Double()]
        with (patch.object(cli, "Factory", return_value=factory), patch("builtins.print"),
              patch("chart_chandler.agents.models.Ollama", side_effect=models),
              patch("sys.argv", ["chart-chandler", "ai-proof", approval, "--model", "double:v1", "--output", str(output)])):
            with self.assertRaises(Interrupted):
                cli.main()
            self.assertFalse(output.exists())
            self.assertEqual(cli.main(), 0)
            self.assertEqual(cli.main(), 2)
        self.assertEqual([len(m.calls) for m in models], [2, 3])
        self.assertTrue((output / "summary.json").is_file())


def imports(path):
    """Direct imports as absolute names. Dynamic imports still need review."""
    package = ".".join(path.parent.relative_to(CORE.parent).parts)
    for node in ast.walk(ast.parse(path.read_bytes())):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = resolve_name("." * node.level + (node.module or ""), package) if node.level else node.module
            yield from (module, *(f"{module}.{alias.name}" for alias in node.names))


class BoundaryTests(TestCase):
    def test_only_the_cli_and_local_brief_endpoint_import_agents(self):
        users = {path.relative_to(CORE).as_posix() for path in CORE.rglob("*.py")
                 if any(name.startswith("chart_chandler.agents") for name in imports(path))}
        self.assertEqual({u for u in users if not u.startswith("agents/")},
                         {"cli.py", "agent_cli.py", "api.py"})
        api_imports = {name for name in imports(CORE / "api.py") if name.startswith("chart_chandler.agents")}
        self.assertIn("chart_chandler.agents.brief", api_imports)
        self.assertTrue(all(name.split(".")[:3] == ["chart_chandler", "agents", "brief"] for name in api_imports))

    def test_normal_jobs_never_load_agents(self):
        code = ("import sys, chart_chandler.api, chart_chandler.cli, chart_chandler.workflow\n"
                "assert not [m for m in sys.modules if m.startswith('chart_chandler.agents')]")
        subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True,
                       env=dict(os.environ, PYTHONPATH=str(CORE.parent)))
