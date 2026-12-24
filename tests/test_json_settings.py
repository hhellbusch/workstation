"""json_settings changes only the keys it names, and only when they differ."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("json_settings", ROOT / "files/json_settings.py")
json_settings = importlib.util.module_from_spec(spec)
spec.loader.exec_module(json_settings)


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.file = self.home / ".claude/settings.json"

    def tearDown(self):
        self.tmp.cleanup()

    def apply(self, entries, check=False):
        return json_settings.apply(self.home, entries, check)

    def read(self):
        return json.loads(self.file.read_text())

    def test_creates_a_private_file_with_nested_keys(self):
        result = self.apply([{"file": ".claude/settings.json", "key": "env.MODEL", "value": "a"}])
        self.assertEqual(result["files"], [".claude/settings.json"])
        self.assertEqual(self.read(), {"env": {"MODEL": "a"}})
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)

    def test_leaves_other_keys_and_the_file_mode_alone(self):
        self.file.parent.mkdir()
        self.file.write_text(json.dumps({"theme": "auto", "env": {"OTHER": "x", "MODEL": "old"}}))
        self.file.chmod(0o644)
        self.apply([{"file": ".claude/settings.json", "key": "env.MODEL", "value": "new"}])
        self.assertEqual(self.read(), {"theme": "auto", "env": {"OTHER": "x", "MODEL": "new"}})
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o644)

    def test_second_run_changes_nothing(self):
        entries = [{"file": ".claude/settings.json", "key": "a.b", "value": [1, 2]}]
        self.assertTrue(self.apply(entries)["changed"])
        self.assertFalse(self.apply(entries)["changed"])

    def test_check_mode_reports_without_writing(self):
        result = self.apply([{"file": ".claude/settings.json", "key": "a", "value": 1}], check=True)
        self.assertTrue(result["changed"])
        self.assertFalse(self.file.exists())

    def test_list_key_allows_dots_in_a_name(self):
        self.apply([{"file": ".claude/settings.json", "key": ["modelSettings", "model-5.6", "effort"], "value": "high"}])
        self.assertEqual(self.read(), {"modelSettings": {"model-5.6": {"effort": "high"}}})

    def test_true_and_one_differ(self):
        self.file.parent.mkdir()
        self.file.write_text(json.dumps({"flag": 1}))
        self.assertTrue(self.apply([{"file": ".claude/settings.json", "key": "flag", "value": True}])["changed"])

    def test_notice_only_when_its_entry_changed(self):
        entries = [
            {"file": ".claude/settings.json", "key": "a", "value": 1, "notice": "restart"},
            {"file": ".claude/settings.json", "key": "b", "value": 2, "notice": "other"},
        ]
        self.assertEqual(self.apply(entries)["notices"], ["restart", "other"])
        entries[0]["value"] = 3
        self.assertEqual(self.apply(entries)["notices"], ["restart"])

    def test_refuses_paths_outside_home(self):
        for path in ("../x.json", "/etc/x.json", ""):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.apply([{"file": path, "key": "a", "value": 1}])

    def test_refuses_a_key_listed_twice(self):
        entry = {"file": ".claude/settings.json", "key": "a", "value": 1}
        with self.assertRaises(ValueError):
            self.apply([entry, dict(entry, value=2)])

    def test_refuses_to_replace_a_value_with_an_object(self):
        self.file.parent.mkdir()
        self.file.write_text(json.dumps({"env": "text"}))
        with self.assertRaises(ValueError):
            self.apply([{"file": ".claude/settings.json", "key": "env.MODEL", "value": "a"}])
        self.assertEqual(self.read(), {"env": "text"})


if __name__ == "__main__":
    unittest.main()
