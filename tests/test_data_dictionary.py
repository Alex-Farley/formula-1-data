"""How a comment in schema.sql finds its row in data_dictionary (DA-21).

verify.py's WHAT A ROW IS section holds the table to the database and to
schema.sql; this checks the reading itself, on a schema small enough to see
whole: which column a comment is given to, and what the build refuses.

    python3 -m unittest tests.test_data_dictionary
"""
import os
import sqlite3
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import data_dictionary as dd  # noqa: E402

HEAD = """-- =====================
-- The schema
--
-- Every fact table carries:
--   confidence  how sure
--               it is
--   source      where it was checked
--   source_id   the entry it resolves to
--   cross_checked  what was checked
--
--   high = sure
-- =====================

PRAGMA foreign_keys = ON;
"""

BODY = """
-- ------------------------------- cars
-- A car.
--
-- -----
-- Not a season.
--
-- Grain: one row per
-- car. Key: maker, name.
CREATE TABLE cars (
    -- who built it
    maker       TEXT NOT NULL,         -- a name, or 'x -- y'
                                       -- run on
    name        TEXT CHECK (name <> '-- no comment'),
    -- covers both
    -- of these
    wins        INTEGER,
    poles       INTEGER,
    colour      TEXT CHECK (colour IN (
                    'red',             -- Italy
                    'green')),         -- Britain
    confidence  TEXT,
    source      TEXT,                  -- its own words
    -- of the table
    PRIMARY KEY (maker, name)
    -- the last word
);

-- Why the index is there.
CREATE INDEX idx_cars ON cars(wins);

-- The winners.
CREATE VIEW v_winners AS
-- inside the SQL; a semicolon does not end it
SELECT name, wins + 1 AS more FROM cars;
"""


def described(schema, alter=()):
    con = sqlite3.connect(":memory:")
    con.executescript(schema)
    for statement in alter:
        con.execute(statement)
    try:
        return {(r[0], r[2]): r for r in dd.rows(con, schema)}
    finally:
        con.close()


class WhereACommentGoes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = described(HEAD + BODY, ["ALTER TABLE cars ADD COLUMN source_id INTEGER"])

    def says(self, tbl, col=None):
        return self.rows[tbl, col][8]

    def test_the_head_of_the_file_is_the_databases(self):
        self.assertTrue(self.says("f1.db").startswith("The schema\n\nEvery fact table"))
        self.assertEqual(self.rows["f1.db", None][:4], ("f1.db", 0, None, "database"))

    def test_a_table_has_the_comment_above_it_its_constraints_and_its_indexes(self):
        self.assertEqual(self.says("cars"), "A car.\n\nNot a season.\n\n"
                                            "PRIMARY KEY (maker, name):\nof the table\n\n"
                                            "the last word\n\n"
                                            "The index idx_cars:\nWhy the index is there.")

    def test_the_grain_is_read_out_of_that_comment(self):
        self.assertEqual(self.rows["cars", None][4:6], ("one row per car", "maker, name"))

    def test_a_column_has_what_is_above_beside_and_under_it(self):
        self.assertEqual(self.says("cars", "maker"),
                         "who built it\n\na name, or 'x -- y'\nrun on")

    def test_a_comment_over_several_columns_is_on_the_first(self):
        self.assertEqual(self.says("cars", "wins"), "covers both\nof these")
        self.assertIsNone(self.says("cars", "poles"))

    def test_dashes_in_a_string_are_not_a_comment(self):
        self.assertIsNone(self.says("cars", "name"))

    def test_a_comment_on_one_value_of_a_list_names_the_value(self):
        self.assertEqual(self.says("cars", "colour"), "'red': Italy\n\n'green': Britain")

    def test_the_shared_columns_have_the_heads_words_unless_they_have_their_own(self):
        self.assertEqual(self.says("cars", "confidence"), "how sure\nit is")
        self.assertEqual(self.says("cars", "source"), "its own words")
        self.assertEqual(self.says("cars", "source_id"), "the entry it resolves to")

    def test_a_view_has_the_comment_above_it_and_not_the_one_inside(self):
        self.assertEqual(self.says("v_winners"), "The winners.")
        self.assertIsNone(self.rows["v_winners", None][4])

    def test_types_and_nullability_are_the_databases(self):
        self.assertEqual(self.rows["cars", "maker"][6:8], ("TEXT", 0))
        self.assertEqual(self.rows["cars", "name"][6:8], ("TEXT", 0))   # in the key
        self.assertEqual(self.rows["cars", "wins"][6:8], ("INTEGER", 1))
        self.assertEqual(self.rows["v_winners", "name"][6:8], ("TEXT", None))
        self.assertEqual(self.rows["v_winners", "more"][6:8], (None, None))


class WhatTheBuildRefuses(unittest.TestCase):
    def refused(self, body, message):
        with self.assertRaisesRegex(SystemExit, message):
            described(HEAD + body)

    def test_a_table_that_does_not_state_its_grain(self):
        self.refused("-- A car.\nCREATE TABLE cars (id INTEGER);\n",
                     "cars does not say what one row")

    def test_a_grain_keyed_on_no_column(self):
        self.refused("-- Grain: one row per car. Key: name.\nCREATE TABLE cars (\n"
                     "    id INTEGER\n);\n", "keyed on name")

    def test_a_comment_cut_off_from_its_statement(self):
        table = "-- Grain: one row per car. Key: id.\nCREATE TABLE cars (\n    id INTEGER\n);\n"
        self.refused("-- About something else.\n\n" + table, "cut off from cars")
        self.refused("-- About something else.\n-- ------- cars\n" + table,
                     "cut off from cars")

    def test_a_comment_that_lines_up_with_nothing(self):
        # As chassis.constructor_id's did, whose second line was read as the
        # next column's: its first has no more of it on the line below.
        self.refused("-- Grain: one row per car. Key: id.\nCREATE TABLE cars (\n"
                     "    id INTEGER,   -- NULL where this\n"
                     "                       -- database has none\n"
                     "    name TEXT\n);\n", "lines up with neither")

    def test_a_head_that_stops_describing_the_shared_columns(self):
        with self.assertRaisesRegex(SystemExit, "no longer says"):
            described(HEAD.replace("Every fact table carries:", "Some do:") + BODY)


if __name__ == "__main__":
    unittest.main()
