#!/usr/bin/env python3
"""Set named keys in JSON settings files that their apps also write.

Only the listed keys change. Everything else in the file, including keys the
app adds later, stays as it is.
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path


def key_path(key):
    """A dotted string, or a list when a key itself contains a dot."""
    parts = key.split(".") if isinstance(key, str) else key
    if not isinstance(parts, list) or not parts or not all(isinstance(part, str) and part for part in parts):
        raise ValueError(f"refusing settings key {key!r}")
    return parts


def settings_file(home, relative):
    path = Path(relative)
    if not path.parts or path.is_absolute() or ".." in path.parts:
        raise ValueError(f"settings file must be a path inside the home directory: {relative!r}")
    return home / path


def same(left, right):
    # json.dumps tells true from 1, which == does not.
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def set_key(data, parts, value, label):
    """Set the value at parts. Return True when that changed data."""
    node = data
    for part in parts[:-1]:
        node = node.setdefault(part, {})
        if not isinstance(node, dict):
            raise ValueError(f"{label}: {part!r} holds a value, not an object")
    if parts[-1] in node and same(node[parts[-1]], value):
        return False
    node[parts[-1]] = value
    return True


def load(path):
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8").strip() or "{}")
    if not isinstance(data, dict):
        raise ValueError(f"{path} does not hold a JSON object")
    return data


def write(path, data):
    # Write through a symlink, and keep the file's mode. A new file is
    # private, because some of these files can hold tokens.
    path = path.resolve()
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
        os.chmod(temp, mode)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def apply(home, entries, check):
    files = {}
    seen = set()
    for entry in entries:
        path = settings_file(home, entry["file"])
        parts = key_path(entry["key"])
        label = f"{entry['file']} {'.'.join(parts)}"
        if (path, tuple(parts)) in seen:
            raise ValueError(f"{label} is listed twice")
        seen.add((path, tuple(parts)))
        files.setdefault(path, []).append((parts, entry["value"], entry.get("notice") or "", label))

    changed_files = []
    notices = []
    for path, items in files.items():
        data = load(path)
        changed = False
        for parts, value, notice, label in items:
            if set_key(data, parts, value, label):
                changed = True
                if notice and notice not in notices:
                    notices.append(notice)
        if changed:
            changed_files.append(str(path.relative_to(home)))
            if not check:
                write(path, data)
    return {"changed": bool(changed_files), "files": changed_files, "notices": notices}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--entries", required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    json.dump(apply(args.home, json.loads(args.entries), args.check), sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        json.dump({"changed": False, "files": [], "notices": [f"json_settings: {exc}"]}, sys.stdout)
        sys.stdout.write("\n")
        sys.exit(1)
