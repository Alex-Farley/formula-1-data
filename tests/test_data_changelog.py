"""What tools/data_changelog.py writes at the top of a release's notes.

WHY THIS FILE EXISTS
    The section answers "should I take the new version?" (SD-26), and it
    fails quietly in two ways: a count that reads the wrong side of the
    comparison tells a dependant nothing moved when it did, and a previous
    release chosen by string order rather than by version - v2.9 after
    v2.10 - compares against the wrong database without saying so.
    release_due.compare() is the judgement and tests/test_release_due.py
    holds it; this holds what is said about it.

WHY DATABASES OF THEIR OWN
    The real f1.db moves with every refresh, as test_release_due.py says.

    python3 -m unittest tests.test_data_changelog
"""
import contextlib
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import data_changelog, release_due  # noqa: E402

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE races (id INTEGER PRIMARY KEY, year INTEGER, round INTEGER, name_used TEXT,
                    date_iso TEXT);
CREATE TABLE race_entries (id INTEGER PRIMARY KEY, race_id INTEGER REFERENCES races(id),
                           driver_id TEXT, finish_position INTEGER);
CREATE TABLE glossary (term TEXT PRIMARY KEY, definition TEXT);
CREATE TABLE drivers (id TEXT PRIMARY KEY, wins INTEGER);
"""
META = [("id_stability_stable", "races, race_entries"), ("version", "2.27"),
        ("built", "2030-03-10")]
RACES = [(1, 2030, 1, "Bahrain Grand Prix", "2030-03-02"),
         (2, 2030, 2, "Saudi Arabian Grand Prix", "2030-03-09"),
         (3, 2030, 3, "Australian Grand Prix", "2030-03-23")]
ENTRIES = [(1, 1, "alpha", 1), (2, 1, "beta", 2)]
GLOSSARY = [("pole", "First on the grid.")]
DRIVERS = [("alpha", 1), ("beta", 0)]


class Fixture(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.old = self.write("old.db")

    def write(self, name, schema="", meta=META, races=RACES, entries=ENTRIES, glossary=GLOSSARY,
              drivers=DRIVERS):
        path = os.path.join(self.dir.name, name)
        con = sqlite3.connect(path)
        con.executescript(SCHEMA + schema)
        con.executemany("INSERT INTO meta VALUES (?, ?)", meta)
        con.executemany("INSERT INTO races VALUES (?, ?, ?, ?, ?)", races)
        con.executemany("INSERT INTO drivers VALUES (?, ?)", drivers)
        con.executemany("INSERT INTO race_entries VALUES (?, ?, ?, ?)", entries)
        con.executemany("INSERT INTO glossary (term, definition) VALUES (?, ?)", glossary)
        con.commit()
        con.close()
        return path

    def section(self, headline=None, **new):
        path = self.write(f"new{len(os.listdir(self.dir.name))}.db", **new)
        diff = release_due.compare(self.old, path)
        return "\n".join(data_changelog.notes(
            "v2.27", diff, data_changelog.new_races(self.old, path), headline))

    def line(self, text, label):
        found = [ln for ln in text.splitlines() if ln.startswith(f"- **{label}.**")]
        self.assertEqual(len(found), 1, text)
        return found[0]


class ThePreviousRelease(unittest.TestCase):
    def test_by_version_not_by_string(self):
        tags = ["v2.9", "v2.10", "v2.11", "v2.8"]
        self.assertEqual(data_changelog.previous_tag("v2.11", tags), "v2.10")
        self.assertEqual(data_changelog.previous_tag("v2.10", tags), "v2.9")

    def test_a_newer_tag_is_not_the_previous_one(self):
        # A manual run publishing an old tag compares with the one before
        # it, not with the newest.
        self.assertEqual(data_changelog.previous_tag("v2.9", ["v2.8", "v2.9", "v2.10"]), "v2.8")

    def test_a_name_that_is_not_a_version_is_passed_over(self):
        self.assertEqual(data_changelog.previous_tag("v3.0", ["v2.x", "nightly", "v2.27"]), "v2.27")

    def test_the_first_release_has_none(self):
        self.assertIsNone(data_changelog.previous_tag("v1.0", ["v1.0", "v1.1"]))
        self.assertIsNone(data_changelog.previous_tag("latest", ["v1.0"]))


class NothingMoved(Fixture):
    def test_says_so_on_every_line_and_lists_no_table(self):
        text = self.section()
        self.assertIn("No more races with results: 1, as in v2.27.", self.line(text, "Results"))
        self.assertIn("Rows moved in 0 of the 5 tables", self.line(text, "Tables"))
        self.assertIn("no table or column was added or removed", self.line(text, "Tables"))
        self.assertIn("No row that v2.27 held in a core table", self.line(text, "Corrections"))
        self.assertNotIn("<details>", text)

    def test_a_bumped_version_and_a_dated_build_are_not_movement(self):
        text = self.section(meta=[("id_stability_stable", "races, race_entries"),
                                  ("version", "2.28"), ("built", "2030-04-01")])
        self.assertIn("Rows moved in 0 of", self.line(text, "Tables"))


class Moved(Fixture):
    def test_a_new_result_names_the_race(self):
        text = self.section(entries=ENTRIES + [(3, 3, "alpha", 1)])
        self.assertEqual(self.line(text, "Results"),
                         "- **Results.** 1 more race with results, 2 in all against 1: "
                         "2030 Australian Grand Prix.")
        self.assertIn("| `race_entries` | 1 | 0 |", text)
        self.assertIn("No row that v2.27 held", self.line(text, "Corrections"))

    def test_past_four_races_the_rest_are_counted(self):
        races = RACES + [(i, 2030, i, f"Race {i}", f"2030-04-0{i}") for i in range(4, 8)]
        entries = ENTRIES + [(10 + i, i, "alpha", 1) for i in range(2, 8)]
        self.old = self.write("older.db", races=races)
        text = self.section(races=races, entries=entries)
        self.assertIn("6 more races with results", self.line(text, "Results"))
        self.assertTrue(self.line(text, "Results").endswith(
            ": 2030 Saudi Arabian Grand Prix, 2030 Australian Grand Prix, 2030 Race 4, "
            "2030 Race 5 and 2 more."), text)

    def test_a_correction_counts_once_on_each_side(self):
        text = self.section(entries=[(1, 1, "alpha", 1), (2, 1, "beta", 3)])
        self.assertIn("1 row that v2.27 held in a core table changed or gone",
                      self.line(text, "Corrections"))
        self.assertIn("`race_entries` 1", self.line(text, "Corrections"))
        self.assertIn("| `race_entries` | 1 | 1 |", text)
        # With no new result, career figures cannot be what moved.
        self.assertNotIn("career figures", text)

    def test_with_a_new_result_the_caveat_names_only_the_career_tables(self):
        # A changed result beside a new one: the race_entries row is no
        # career figure, and the caveat must not cover it.
        text = self.section(entries=[(1, 1, "alpha", 1), (2, 1, "beta", 3), (3, 3, "alpha", 1)],
                            drivers=[("alpha", 2), ("beta", 0)])
        line = self.line(text, "Corrections")
        self.assertIn("`drivers` 1, `race_entries` 1.", line)
        self.assertTrue(line.endswith(
            " The `drivers` rows carry career figures, which move with each new result, so "
            "part of that count may be that."), line)
        self.assertNotIn("`race_entries` row", line)

    def test_with_no_career_table_corrected_there_is_no_caveat(self):
        text = self.section(entries=[(1, 1, "alpha", 1), (2, 1, "beta", 3), (3, 3, "alpha", 1)])
        self.assertNotIn("career figures", text)

    def test_a_renumbered_round_does_not_name_a_race_that_had_results(self):
        # F1DB renumbers rounds after a dropped one. Saudi Arabia had results
        # at round 2 and is round 1 now; Bahrain, dropped, moves to the end;
        # Australia takes round 2 and has results for the first time.
        self.old = self.write("older.db", entries=[(1, 2, "alpha", 1)])
        races = [(1, 2030, 3, "Bahrain Grand Prix", "2030-12-01"),
                 (2, 2030, 1, "Saudi Arabian Grand Prix", "2030-03-09"),
                 (3, 2030, 2, "Australian Grand Prix", "2030-03-23")]
        text = self.section(races=races, entries=[(1, 2, "alpha", 1), (2, 3, "alpha", 1)])
        self.assertTrue(self.line(text, "Results").endswith(": 2030 Australian Grand Prix."),
                        text)

    def test_where_race_ids_are_not_stable_the_day_matches_them(self):
        # Neither copy undertakes to keep race ids, and every id moved.
        meta = [("id_stability_stable", "race_entries")] + META[1:]
        self.old = self.write("older.db", meta=meta)
        races = [(10 + i, *rest) for i, *rest in RACES]
        text = self.section(meta=meta, races=races,
                            entries=[(1, 11, "alpha", 1), (2, 11, "beta", 2), (3, 12, "alpha", 1)])
        self.assertTrue(self.line(text, "Results").endswith(": 2030 Saudi Arabian Grand Prix."),
                        text)

    def test_a_table_outside_core_moves_but_corrects_nothing(self):
        text = self.section(glossary=[("pole", "Fastest in qualifying.")])
        self.assertIn("Rows moved in 1 of the 5 tables", self.line(text, "Tables"))
        self.assertIn("| `glossary` | 1 | 1 |", text)
        self.assertIn("No row that v2.27 held", self.line(text, "Corrections"))

    def test_the_schema_moving_is_named(self):
        text = self.section(schema="CREATE TABLE tie_breaks (key TEXT PRIMARY KEY);"
                                   "ALTER TABLE glossary ADD COLUMN seen TEXT;")
        self.assertIn("the schema moved: +1 table (tie_breaks); +1 column (glossary.seen)",
                      self.line(text, "Tables"))


class TheHeadline(Fixture):
    def test_leads_the_section_when_there_is_one(self):
        lines = self.section(headline="  v2.28: the season, finished ").splitlines()
        self.assertEqual(lines[0], "## What moved in the data since v2.27")
        self.assertEqual(lines[2], "**v2.28: the season, finished**")

    def test_is_absent_when_there_is_none(self):
        self.assertNotIn("**\n", self.section(headline=""))
        self.assertTrue(self.section(headline="").splitlines()[2].startswith("- **Results.**"))

    def test_carries_no_angle_bracket(self):
        self.assertIn("**v2.28: a b**", self.section(headline="v2.28: <a> b"))


class TheCommandLine(Fixture):
    def run_main(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            status = data_changelog.main(list(argv))
        return status, out.getvalue()

    def test_compares_two_files(self):
        new = self.write("new.db", entries=ENTRIES + [(3, 3, "alpha", 1)])
        status, out = self.run_main("notes", "--since", "v2.27", "--old", self.old, "--new", new)
        self.assertEqual(status, 0)
        self.assertIn("2030 Australian Grand Prix", out)

    def test_no_earlier_release_is_said_not_compared(self):
        status, out = self.run_main("notes", "--since", "", "--old", "", "--new", self.old,
                                    "--headline", "v1.0: the first")
        self.assertEqual(status, 0)
        self.assertEqual(out.splitlines(), [
            "## What moved in the data in this release", "", "**v1.0: the first**", "",
            "Not compared: there is no earlier release to compare it with."])

    def test_an_unreadable_previous_database_is_said_not_compared(self):
        status, out = self.run_main("notes", "--since", "v2.27", "--old",
                                    os.path.join(self.dir.name, "absent.db"), "--new", self.old)
        self.assertEqual(status, 0)
        self.assertIn("Not compared: the f1.db committed at v2.27 could not be read.", out)

    def test_previous_reads_names_from_stdin(self):
        with _stdin("v2.9\nv2.10\nv2.11\n"):
            status, out = self.run_main("previous", "v2.11")
        self.assertEqual((status, out), (0, "v2.10\n"))


@contextlib.contextmanager
def _stdin(text):
    saved = sys.stdin
    sys.stdin = io.StringIO(text)
    try:
        yield
    finally:
        sys.stdin = saved


if __name__ == "__main__":
    unittest.main()
