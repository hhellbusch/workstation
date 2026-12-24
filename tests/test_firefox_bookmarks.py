"""Stock-bookmark cleanup removes skeleton bookmarks and leaves yours alone."""

import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("firefox_apply", ROOT / "files/firefox/apply.py")
apply = importlib.util.module_from_spec(spec)
spec.loader.exec_module(apply)

STOCK_URLS = {
    "https://stock.example/a",
    "https://stock.example/b/",
    "https://stock.example/history-only",
}
STOCK_FOLDERS = {"Red Hat"}

# A cut-down places.sqlite: the root folders, your own "Red Hat" folder that
# mixes a personal bookmark with a stock one, a stock folder with the same
# title, a stock bookmark on the toolbar, a stock bookmark inside another
# folder of yours, and a stock URL that is only in history.
SCHEMA = """
CREATE TABLE moz_places (id INTEGER PRIMARY KEY, url TEXT);
CREATE TABLE moz_bookmarks (
    id INTEGER PRIMARY KEY, type INT, fk INT, parent INT, title TEXT, guid TEXT
);
INSERT INTO moz_places VALUES
    (1, 'https://stock.example/a'),
    (2, 'https://stock.example/b'),
    (3, 'https://my.personal.example/notes'),
    (4, 'https://stock.example/history-only');
INSERT INTO moz_bookmarks VALUES
    (1, 2, NULL, 0, '', 'root________'),
    (2, 2, NULL, 1, 'menu', 'menu________'),
    (3, 2, NULL, 1, 'toolbar', 'toolbar_____'),
    (4, 2, NULL, 1, 'unfiled', 'unfiled_____'),
    (10, 2, NULL, 3, 'Red Hat', 'userfolder01'),
    (11, 1, 3, 10, 'notes', 'bookmark0011'),
    (12, 1, 1, 10, 'a', 'bookmark0012'),
    (20, 2, NULL, 2, 'Red Hat', 'stockfolder1'),
    (21, 1, 1, 20, 'a', 'bookmark0021'),
    (22, 1, 2, 20, 'b', 'bookmark0022'),
    (30, 1, 2, 3, 'b', 'bookmark0030'),
    (40, 2, NULL, 4, 'Mine', 'minefolder01'),
    (41, 1, 1, 40, 'a', 'bookmark0041');
"""


class StockBookmarkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "places.sqlite"
        connection = sqlite3.connect(self.db)
        connection.executescript(SCHEMA)
        connection.commit()
        connection.close()

    def tearDown(self):
        self.tmp.cleanup()

    def remaining_ids(self):
        connection = sqlite3.connect(self.db)
        try:
            return {row[0] for row in connection.execute("SELECT id FROM moz_bookmarks")}
        finally:
            connection.close()

    def test_removes_only_skeleton_items_under_a_root(self):
        removed = apply.clear_stock_bookmarks(self.db, STOCK_URLS, STOCK_FOLDERS)
        self.assertEqual(removed, 2)
        left = self.remaining_ids()
        self.assertTrue({10, 11, 12, 40, 41} <= left, "your folders and bookmarks stay")
        self.assertFalse({20, 21, 22, 30} & left, "the stock folder and bookmark go")

    def test_history_alone_does_not_count_as_present(self):
        self.assertTrue(apply.stock_bookmarks_present(self.db, STOCK_URLS, STOCK_FOLDERS))
        apply.clear_stock_bookmarks(self.db, STOCK_URLS, STOCK_FOLDERS)
        self.assertFalse(apply.stock_bookmarks_present(self.db, STOCK_URLS, STOCK_FOLDERS))

    def test_detects_and_refuses_while_the_database_is_locked(self):
        # Firefox holds places.sqlite with an exclusive lock while it runs.
        lock = sqlite3.connect(self.db, isolation_level=None)
        lock.execute("PRAGMA locking_mode=EXCLUSIVE")
        lock.execute("BEGIN EXCLUSIVE")
        try:
            self.assertTrue(apply.stock_bookmarks_present(self.db, STOCK_URLS, STOCK_FOLDERS))
            with self.assertRaises(sqlite3.DatabaseError):
                apply.clear_stock_bookmarks(self.db, STOCK_URLS, STOCK_FOLDERS)
        finally:
            lock.execute("ROLLBACK")
            lock.close()
        self.assertTrue({20, 30} <= self.remaining_ids(), "nothing removed under the lock")


if __name__ == "__main__":
    unittest.main()
