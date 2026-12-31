"""Offline protocol checks. Never use network access or real sign-ins in CI."""
import base64
import json
import os
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
from time import monotonic
from unittest import TestCase
from unittest.mock import patch

from scripts import copper_vale_cli as cli


def response(data):
    return CompletedProcess([], 0, json.dumps(data), "")


class CopperValeCLI(TestCase):
    @patch.object(cli, "invoke")
    def test_requires_explicit_opt_in(self, invoke):
        with patch("sys.argv", ["trial"]), patch("builtins.print"):
            cli.main()
        invoke.assert_not_called()

    @patch.object(cli, "invoke")
    def test_refuse_wrong_authentication(self, invoke):
        invoke.return_value = response("API key")
        with self.assertRaisesRegex(ValueError, "ChatGPT"):
            cli.subscriptions()
        invoke.side_effect = [response("Logged in using ChatGPT"),
                              response(dict(loggedIn=True, authMethod="api_key", apiProvider="firstParty"))]
        with self.assertRaisesRegex(ValueError, "Claude"):
            cli.subscriptions()

    @patch("subprocess.run", return_value=response({}))
    def test_process_has_no_inherited_provider_overrides(self, run):
        with patch.dict(os.environ, OPENAI_API_KEY="fake", ANTHROPIC_API_KEY="fake",
                        ANTHROPIC_BASE_URL="invalid", OPENAI_BASE_URL="invalid"):
            cli.invoke(["codex", "login", "status"])
        opts = run.call_args.kwargs
        self.assertFalse({"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_BASE_URL",
                          "ANTHROPIC_BASE_URL"}.intersection(opts["env"]))
        self.assertFalse(Path(opts["cwd"]).exists())

    @patch.object(cli, "invoke")
    def test_critic_receives_only_the_image_and_blind_prompt(self, invoke):
        request = dict(role="critic", input=dict(sheet=2), instructions="Assess", schema={},
                       private="HIDDEN", scope_sha256="HIDDEN")
        invoke.return_value = response(dict(type="result", subtype="success", result='{"verdict":"clear"}'))
        _, answer = cli.Critic().answer(request, b"sheet2", monotonic()+60)
        self.assertEqual(answer["verdict"], "clear")
        args, raw, timeout = invoke.call_args.args
        self.assertNotIn("HIDDEN", raw)
        self.assertEqual(args[args.index("--tools")+1], "")
        self.assertIn("--no-session-persistence", args)
        self.assertIn("--strict-mcp-config", args)
        self.assertLessEqual(timeout, 60)
        image, text = json.loads(raw)["message"]["content"]
        self.assertEqual(base64.b64decode(image["source"]["data"]), b"sheet2")
        self.assertIn("Assess", text["text"])
        invoke.return_value = response(dict(type="result", subtype="error", is_error=True))
        with self.assertRaises(ValueError):
            cli.Critic().answer(request, b"sheet2", monotonic()+60)

    @patch.object(cli, "invoke")
    def test_reject_changed_design_before_any_critique(self, invoke):
        invoke.return_value = response(dict(purpose="Find streams", audience="Walk leaders",
                                           needs=["paper", "water"], page_budget=2, priority="detail",
                                           question="", rationale="Show stream crossings.", source="copper-vale"))
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "Outside"):
            cli.trial(Path(tmp)/"demo")
        self.assertEqual(invoke.call_count, 1)
        self.assertIn("--ephemeral", invoke.call_args.args[0])
