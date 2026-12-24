"""The Claude model check reads Vertex settings and reports only models that work."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("claude_models", ROOT / "files/claude_models.py")
claude_models = importlib.util.module_from_spec(spec)
spec.loader.exec_module(claude_models)

VERTEX_ENV = {
    "CLAUDE_CODE_USE_VERTEX": "1",
    "ANTHROPIC_VERTEX_PROJECT_ID": "example-project",
    "CLOUD_ML_REGION": "global",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "claude-opus-5-5",
}


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def settings(self, env):
        path = self.home / ".claude/settings.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"env": env}))

    def test_skips_when_claude_code_is_not_on_vertex(self):
        self.settings({"ANTHROPIC_DEFAULT_OPUS_MODEL": "claude-opus-5-5"})
        self.assertEqual(claude_models.check(self.home, ["claude-opus-5-6"], probe=self.fail)["notices"], [])

    def test_skips_models_already_pinned(self):
        self.settings(VERTEX_ENV)
        self.assertEqual(claude_models.check(self.home, ["claude-opus-5-5"], probe=self.fail)["models"], {})

    def test_reports_a_model_that_works_and_stays_quiet_about_blocked_ones(self):
        self.settings(VERTEX_ENV)
        statuses = {"claude-opus-5-6": 200, "claude-sonnet-5-6": 404, "claude-blocked": 400}

        def probe(url):
            model = url.rsplit("/", 1)[1].split(":")[0]
            return statuses[model], ""

        result = claude_models.check(self.home, list(statuses), probe=probe)
        self.assertEqual(len(result["notices"]), 1)
        self.assertIn("claude-opus-5-6", result["notices"][0])
        self.assertEqual(result["models"]["claude-opus-5-6"], "works")

    def test_reports_an_unexpected_error(self):
        self.settings(VERTEX_ENV)
        result = claude_models.check(self.home, ["claude-opus-5-6"], probe=lambda url: (401, "bad token"))
        self.assertIn("HTTP 401", result["notices"][0])

    def test_endpoint_uses_the_global_or_regional_host(self):
        self.assertTrue(
            claude_models.endpoint("example-project", "global", "m").startswith("https://aiplatform.googleapis.com/")
        )
        self.assertTrue(
            claude_models.endpoint("example-project", "us-east5", "m").startswith(
                "https://us-east5-aiplatform.googleapis.com/"
            )
        )

    def test_endpoint_refuses_odd_names(self):
        for args in (("x/../y", "global", "m"), ("example-project", "a/b", "m"), ("example-project", "global", "m?x")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                claude_models.endpoint(*args)


if __name__ == "__main__":
    unittest.main()
