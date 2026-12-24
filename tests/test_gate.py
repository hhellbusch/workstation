"""The gate stops for Cursor but lets the run continue while Firefox is open."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gate", ROOT / "files/gate.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

QUIT = "Quit Cursor, then run the bootstrap again."
OPEN = "Open it once."


class BlockerTests(unittest.TestCase):
    def test_nothing_pending_passes(self):
        self.assertIsNone(gate.blocker({"pending": [], "running": True}, QUIT, OPEN))

    def test_cursor_open_with_pending_changes_stops(self):
        action, message = gate.blocker({"pending": ["entry"], "running": True}, QUIT, OPEN)
        self.assertEqual(action, "abort")
        self.assertIn("entry", message)

    def test_firefox_open_with_pending_changes_passes(self):
        status = {"pending": ["user.js", "stock bookmarks"], "running": True}
        self.assertIsNone(gate.blocker(status, None, OPEN))

    def test_app_never_opened_pauses(self):
        status = {"pending": [], "needs_profile": True, "running": False}
        self.assertEqual(gate.blocker(status, None, OPEN), ("pause", OPEN))

    def test_failed_check_stops(self):
        status = {"action": "abort", "message": "apply.py failed"}
        self.assertEqual(gate.blocker(status, None, OPEN), ("abort", "apply.py failed"))


if __name__ == "__main__":
    unittest.main()
