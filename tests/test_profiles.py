"""Profiles only name things that exist: lockfile entries, files, and known keys."""

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
HOME_FILES = ROOT / "files/home"
LOCKFILE = yaml.safe_load((ROOT / "lockfile.yml").read_text())
PROFILES = {path.stem: yaml.safe_load(path.read_text()) or {} for path in sorted((ROOT / "profiles").glob("*.yml"))}
# The keys preflight merges are the only ones the playbook reads.
KNOWN_KEYS = set(re.findall(r"profile_data \| map\(attribute='(\w+)'", (ROOT / "tasks/preflight.yml").read_text()))


def named(key):
    """(profile, item) for every item that any profile lists under key."""
    return [(name, item) for name, data in PROFILES.items() for item in data.get(key) or []]


class ProfileTests(unittest.TestCase):
    def test_profiles_exist_and_preflight_keys_were_found(self):
        self.assertIn("base", PROFILES)
        self.assertIn("packages", KNOWN_KEYS)

    def test_only_known_keys(self):
        for name, data in PROFILES.items():
            with self.subTest(profile=name):
                self.assertIsInstance(data, dict)
                self.assertEqual(set(data) - KNOWN_KEYS, set(), "unknown key, or a typo")

    def test_lockfile_entries_exist(self):
        for key in ("binaries", "installers", "firefox_extensions"):
            for name, item in named(key):
                with self.subTest(profile=name, key=key, item=item):
                    self.assertIn(item, LOCKFILE.get(key) or {})

    def test_files_exist_under_files_home(self):
        for key in ("dotfiles", "seed_files"):
            for name, item in named(key):
                with self.subTest(profile=name, key=key, item=item):
                    self.assertTrue((HOME_FILES / item).is_file())

    def test_own_user_units_are_dotfiles(self):
        # A unit kept in this repo must be copied too. Units a package ships,
        # such as podman.socket, need no file here.
        dotfiles = {item for _, item in named("dotfiles")}
        for name, unit in named("user_services"):
            path = f".config/systemd/user/{unit}"
            if (HOME_FILES / path).exists():
                with self.subTest(profile=name, unit=unit):
                    self.assertIn(path, dotfiles)

    def test_gsettings_entries_are_complete(self):
        for name, entry in named("gsettings"):
            with self.subTest(profile=name, entry=entry):
                self.assertEqual({"schema", "key", "value"} - set(entry), set())
                self.assertIsInstance(entry["value"], str, "quote the value as gsettings prints it")

    def test_json_settings_entries_are_complete(self):
        for name, entry in named("json_settings"):
            with self.subTest(profile=name, entry=entry):
                self.assertEqual({"file", "key", "value"} - set(entry), set())
                self.assertFalse(entry["file"].startswith("/"), "file is relative to the home directory")


class LockfileTests(unittest.TestCase):
    def test_installers_are_complete(self):
        for name, spec in (LOCKFILE.get("installers") or {}).items():
            with self.subTest(installer=name):
                self.assertIn(spec.get("kind"), ("script", "rpm"))
                self.assertTrue(spec.get("url", "").startswith("https://"))
                if spec["kind"] == "script":
                    self.assertIn("creates", spec)
                else:
                    self.assertTrue({"package", "key", "fingerprint"} <= set(spec))
                    self.assertRegex(spec["fingerprint"].replace(" ", ""), r"^[0-9A-Fa-f]{40}$")

    def test_downloads_use_https(self):
        for section in ("binaries", "firefox_extensions"):
            for name, spec in (LOCKFILE.get(section) or {}).items():
                with self.subTest(section=section, entry=name):
                    self.assertTrue(spec["url"].startswith("https://"))


if __name__ == "__main__":
    unittest.main()
