"""What a model saw in the car photographs (PM-07): the file's shape, and what
build.py does with a verdict.

    python3 -m unittest tests.test_image_looks
"""
import contextlib
import io
import os
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import build  # noqa: E402
from data import harvest as H  # noqa: E402

HEADER = "# article|file_name|verdict|seen|looked_by|looked_on\n"


class TheFileSaysWhatItMust(unittest.TestCase):
    def load(self, *rows):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "image_looks.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write(HEADER + "".join(r + "\n" for r in rows))
            return H.load_image_looks(path)

    def test_a_good_row_is_read(self):
        rows = self.load("A 1|File:A.jpg|shows_car||some-model|2026-12-30",
                         "B 2|File:B.jpg|no_car|A drawing|some-model|2026-12-30")
        self.assertEqual([(r["article"], r["verdict"], r["seen"]) for r in rows],
                         [("A 1", "shows_car", None), ("B 2", "no_car", "A drawing")])

    def test_each_fault_stops_the_build(self):
        good = "A 1|File:A.jpg|shows_car||some-model|2026-12-30"
        for why, *rows in (
                ("two verdicts", good, good),
                ("has the verdict", "A 1|File:A.jpg|car||some-model|2026-12-30"),
                ("what was seen", "A 1|File:A.jpg|no_car||some-model|2026-12-30"),
                ("what was seen", "A 1|File:A.jpg|cannot_tell||some-model|2026-12-30"),
                ("which model", "A 1|File:A.jpg|shows_car|||2026-12-30"),
                ("what day", "A 1|File:A.jpg|shows_car||some-model|December"),
                ("no file", "A 1||shows_car||some-model|2026-12-30")):
            with self.assertRaisesRegex(SystemExit, why):
                self.load(*rows)


class AVerdictHasOneConsequence(unittest.TestCase):
    """The build's own stage, over a database of four articles."""

    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        with open(os.path.join(ROOT, "schema.sql"), encoding="utf-8") as f:
            self.con.executescript(f.read())
        self.con.execute("PRAGMA foreign_keys = OFF")
        need = [c[1] for c in self.con.execute("PRAGMA table_info(chassis)")
                if c[3] and c[4] is None and c[1] not in ("id", "article")]
        for i, article in enumerate(("Seen", "Empty", "Moved", "Unsure")):
            cols = ["id", "article", *need]
            self.con.execute(
                f"INSERT INTO chassis ({','.join(cols)}) "
                f"VALUES ({','.join('?' * len(cols))})",
                [f"c{i}", article, *([f"x{i}"] * len(need))])

    def tearDown(self):
        self.con.close()

    def run_stage(self):
        images = [{"article": a, "file_name": f"File:{a}.jpg", "repository": "shared",
                   "licence": "CC0", "artist": "Somebody", "name_matches": "0",
                   "description_url": "https://commons.wikimedia.org/wiki/File:X"}
                  for a in ("Seen", "Empty", "Moved", "Unsure")]
        look = {"seen": "said", "looked_by": "some-model", "looked_on": "2026-12-30"}
        looks = [dict(look, article="Seen", file_name="File:Seen.jpg", verdict="shows_car"),
                 dict(look, article="Empty", file_name="File:Empty.jpg", verdict="no_car"),
                 # The article led with another file when the model looked.
                 dict(look, article="Moved", file_name="File:Old.jpg", verdict="no_car"),
                 dict(look, article="Unsure", file_name="File:Unsure.jpg",
                      verdict="cannot_tell")]
        with mock.patch.object(build.HV, "load_article_images", lambda: images), \
                mock.patch.object(build.HV, "load_image_looks", lambda: looks), \
                mock.patch.object(build.HV, "load_category_images", list), \
                contextlib.redirect_stdout(io.StringIO()):
            build._stage_11_car_photographs(types.SimpleNamespace(cur=self.con.cursor()))

    def test_no_car_drops_the_photograph_and_nothing_else_does(self):
        self.run_stage()
        held = dict(self.con.execute("SELECT article, confidence FROM article_images"))
        self.assertEqual(held, {"Seen": "unverified", "Moved": "unverified",
                                "Unsure": "unverified"})

    def test_a_verdict_on_another_file_has_lapsed(self):
        self.run_stage()
        self.assertEqual({a for (a,) in self.con.execute("SELECT article FROM image_looks")},
                         {"Seen", "Empty", "Unsure"})

    def test_the_list_puts_the_unlooked_first_and_the_seen_last(self):
        self.run_stage()
        self.assertEqual(self.con.execute(
            "SELECT article, model_verdict FROM v_images_to_check").fetchall(),
            [("Moved", None), ("Unsure", "cannot_tell"), ("Seen", "shows_car")])


if __name__ == "__main__":
    unittest.main()
