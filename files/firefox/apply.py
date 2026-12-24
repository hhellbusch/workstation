#!/usr/bin/env python3
"""Write Firefox user.js, install missing add-ons, and remove skeleton bookmarks.

Firefox can stay open. It reads user.js and new add-on files only at startup,
so those changes wait for a restart. It holds places.sqlite open, so stock
bookmarks are left for a run while Firefox is closed. Firefox updates
installed add-ons itself, so an add-on that is already there is left alone.
"""

import argparse
import configparser
import json
import sqlite3
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT_GUIDS = {
    "root________",
    "menu________",
    "toolbar_____",
    "unfiled_____",
    "mobile______",
}
ROOT_TITLES = {
    "Bookmarks Toolbar",
    "Bookmarks Menu",
    "Other Bookmarks",
    "Mobile Bookmarks",
}


class StockBookmarks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls = set()
        self.folders = set()
        self._capture = None
        self._text = []
        self._personal_toolbar = False

    def handle_starttag(self, tag, attrs):
        attributes = {key.lower(): value for key, value in attrs}
        if tag == "h3":
            self._capture = "h3"
            self._text = []
            self._personal_toolbar = attributes.get("personal_toolbar_folder") == "true"
        elif tag == "a" and attributes.get("href"):
            self._capture = "a"
            self._text = []
            self.urls.add(attributes["href"].strip())

    def handle_endtag(self, tag):
        if tag != self._capture:
            return
        title = " ".join("".join(self._text).split())
        if tag == "h3" and title and not self._personal_toolbar and title not in ROOT_TITLES:
            self.folders.add(title)
        self._capture = None
        self._text = []

    def handle_data(self, data):
        if self._capture:
            self._text.append(data)


def firefox_is_running():
    proc = Path("/proc")
    if not proc.is_dir():
        return False
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            command = (entry / "comm").read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if command in {"firefox", "firefox-bin"}:
            return True
    return False


def profile_directories(home):
    profiles = []
    for ini_path in (
        home / ".config/mozilla/firefox/profiles.ini",
        home / ".mozilla/firefox/profiles.ini",
    ):
        if not ini_path.is_file():
            continue
        parser = configparser.ConfigParser()
        parser.read(ini_path)
        for section in parser.sections():
            if not parser.has_option(section, "Path"):
                continue
            path = Path(parser.get(section, "Path"))
            if parser.get(section, "IsRelative", fallback="1") == "1":
                path = ini_path.parent / path
            if path.is_dir():
                profiles.append(path)
    return profiles


def load_stock(path):
    parser = StockBookmarks()
    parser.feed(Path(path).read_text(encoding="utf-8", errors="replace"))
    return parser.urls, parser.folders


def normalized(url):
    return url.rstrip("/")


def delete_folder(connection, folder_id):
    children = connection.execute(
        "SELECT id, type FROM moz_bookmarks WHERE parent = ?",
        (folder_id,),
    ).fetchall()
    for child_id, child_type in children:
        if child_type == 2:
            delete_folder(connection, child_id)
        else:
            connection.execute("DELETE FROM moz_bookmarks WHERE id = ?", (child_id,))
    connection.execute("DELETE FROM moz_bookmarks WHERE id = ?", (folder_id,))


def subtree_is_stock(connection, folder_id, wanted):
    rows = connection.execute(
        """
        SELECT moz_bookmarks.id, moz_bookmarks.type, moz_places.url
        FROM moz_bookmarks
        LEFT JOIN moz_places ON moz_places.id = moz_bookmarks.fk
        WHERE moz_bookmarks.parent = ?
        """,
        (folder_id,),
    ).fetchall()
    for child_id, child_type, url in rows:
        if child_type == 1 and not (url and normalized(url) in wanted):
            return False
        if child_type == 2 and not subtree_is_stock(connection, child_id, wanted):
            return False
    return True


def stock_items(connection, urls, folders):
    """Skeleton folders and bookmarks that sit directly under a root folder.

    A folder counts only when everything inside it is a skeleton bookmark, so a
    folder of your own that shares a skeleton title is left alone. Bookmarks
    deeper in your own folders are left alone too.
    """
    wanted = {normalized(url) for url in urls if url}
    guids = sorted(ROOT_GUIDS)
    guid_marks = ",".join("?" * len(guids))
    roots = [
        row[0]
        for row in connection.execute(
            f"SELECT id FROM moz_bookmarks WHERE guid IN ({guid_marks})", guids
        ).fetchall()
    ]
    if not roots:
        return []
    root_marks = ",".join("?" * len(roots))
    rows = connection.execute(
        f"""
        SELECT moz_bookmarks.id, moz_bookmarks.type, moz_bookmarks.title,
               moz_bookmarks.guid, moz_places.url
        FROM moz_bookmarks
        LEFT JOIN moz_places ON moz_places.id = moz_bookmarks.fk
        WHERE moz_bookmarks.parent IN ({root_marks})
        """,
        roots,
    ).fetchall()
    items = []
    for item_id, item_type, title, guid, url in rows:
        if guid in ROOT_GUIDS:
            continue
        if item_type == 2 and title in folders and subtree_is_stock(connection, item_id, wanted):
            items.append((item_id, item_type))
        elif item_type == 1 and url and normalized(url) in wanted:
            items.append((item_id, item_type))
    return items


def clear_stock_bookmarks(database, urls, folders):
    connection = sqlite3.connect(database, timeout=1)
    try:
        connection.execute("BEGIN IMMEDIATE")
        items = stock_items(connection, urls, folders)
        for item_id, item_type in items:
            if item_type == 2:
                delete_folder(connection, item_id)
            else:
                connection.execute("DELETE FROM moz_bookmarks WHERE id = ?", (item_id,))
        connection.commit()
        return len(items)
    except sqlite3.DatabaseError:
        connection.rollback()
        raise
    finally:
        connection.close()


def firefox_installed():
    return any(path.exists() for path in (Path("/usr/bin/firefox"), Path("/usr/lib64/firefox/firefox")))


def stock_bookmarks_present(database, urls, folders):
    # immutable=1 reads the file even while Firefox holds its lock. It skips the
    # write-ahead log, so the answer can lag Firefox's latest changes. It only
    # decides whether to print a notice.
    try:
        connection = sqlite3.connect(f"{Path(database).as_uri()}?immutable=1", uri=True)
    except sqlite3.Error:
        return None
    try:
        return bool(stock_items(connection, urls, folders))
    except sqlite3.Error:
        return None
    finally:
        connection.close()


def extension_missing(profile, extension):
    source = Path(extension["path"])
    destination = profile / "extensions" / f"{extension['id']}.xpi"
    return source.is_file() and not destination.is_file()


def install_extensions(profile, extensions):
    destination_dir = profile / "extensions"
    changed = False
    for extension in extensions:
        if not extension_missing(profile, extension):
            continue
        source = Path(extension["path"])
        destination = destination_dir / f"{extension['id']}.xpi"
        destination_dir.mkdir(mode=0o755, exist_ok=True)
        destination.write_bytes(source.read_bytes())
        destination.chmod(0o644)
        changed = True
    return changed


def write_user_js(profile, source):
    destination = profile / "user.js"
    contents = source.read_text(encoding="utf-8")
    if destination.is_file() and destination.read_text(encoding="utf-8") == contents:
        return False
    destination.write_text(contents, encoding="utf-8")
    destination.chmod(0o644)
    return True


def load_extensions(manifest):
    if manifest is None or not manifest.is_file():
        return []
    return json.loads(manifest.read_text(encoding="utf-8")).get("extensions", [])


def firefox_report(home, user_js, stock_html, manifest):
    profiles = profile_directories(home)
    extensions = load_extensions(manifest)
    stock_urls, stock_folders = set(), set()
    if stock_html and stock_html.is_file():
        stock_urls, stock_folders = load_stock(stock_html)
    pending = []
    if profiles and user_js.is_file():
        desired = user_js.read_text(encoding="utf-8")
        if any((profile / "user.js").read_text(encoding="utf-8") != desired
               if (profile / "user.js").is_file() else True
               for profile in profiles):
            pending.append("user.js")
    for extension in extensions:
        if any(extension_missing(profile, extension) for profile in profiles):
            pending.append(extension["id"])
    if profiles and (stock_urls or stock_folders):
        for profile in profiles:
            database = profile / "places.sqlite"
            if not database.is_file():
                continue
            if stock_bookmarks_present(database, stock_urls, stock_folders):
                pending.append("stock bookmarks")
                break
    return {
        "pending": pending,
        "needs_profile": firefox_installed() and not profiles,
        "running": firefox_is_running(),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-js", required=True, type=Path)
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--stock-html", type=Path)
    parser.add_argument("--extensions-manifest", type=Path)
    parser.add_argument("--pending", action="store_true")
    args = parser.parse_args()

    report = firefox_report(args.home, args.user_js, args.stock_html, args.extensions_manifest)
    if args.pending:
        json.dump(report, sys.stdout)
        sys.stdout.write("\n")
        return 0

    if report["needs_profile"]:
        # The gate stops the run earlier unless Firefox is running, for example
        # a Flatpak Firefox, whose profile lives elsewhere.
        json.dump(
            {
                "changed": False,
                "notices": [
                    "Firefox settings were skipped: no profile under ~/.mozilla or "
                    "~/.config/mozilla. Open the Fedora Firefox once, then run the bootstrap again."
                ],
            },
            sys.stdout,
        )
        sys.stdout.write("\n")
        return 0

    notices = []
    bookmarks_notice = "Quit Firefox and run the bootstrap again to remove the stock bookmarks."
    changed = False
    profiles = profile_directories(args.home)
    if not profiles:
        json.dump({"changed": False, "notices": notices}, sys.stdout)
        sys.stdout.write("\n")
        return 0

    for profile in profiles:
        if write_user_js(profile, args.user_js):
            changed = True

    extensions = load_extensions(args.extensions_manifest)
    for profile in profiles:
        if extensions and install_extensions(profile, extensions):
            changed = True

    if changed and report["running"]:
        notices.append("Restart Firefox to load the new settings and add-ons.")

    stock_urls, stock_folders = set(), set()
    if args.stock_html and args.stock_html.is_file():
        stock_urls, stock_folders = load_stock(args.stock_html)

    if (stock_urls or stock_folders) and report["running"]:
        if "stock bookmarks" in report["pending"]:
            notices.append(bookmarks_notice)
    elif stock_urls or stock_folders:
        for profile in profiles:
            database = profile / "places.sqlite"
            if not database.is_file():
                continue
            try:
                removed = clear_stock_bookmarks(database, stock_urls, stock_folders)
            except sqlite3.DatabaseError:
                notices.append(bookmarks_notice)
                break
            if removed:
                changed = True

    json.dump({"changed": changed, "notices": notices}, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
