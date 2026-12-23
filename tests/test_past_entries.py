"""The checks on the seasons before this one's entry lists, shown refusing
what they exist to refuse (PM-10).

WHY THIS FILE EXISTS
    Every season before the one in progress is F1DB's entry lists in
    season_entries, and verify.py's ENTRIES section holds them five ways:
    line for line against the harvest file, to the columns those lists give,
    against the race records - by constructor and, through the chassis, by
    block - and to the rounds each season ran. Run only
    against the database the same build just wrote, each would pass however
    it was written, so each test copies f1.db, plants one wrong value, runs
    the section as a separate process and asserts it names the check. The
    first test runs the untouched copy, so a section that refused everything
    could not pass either.

    python3 -m unittest tests.test_past_entries
"""
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, "verify.py")
SOURCE_DB = os.path.join(ROOT, "f1.db")

LINES = r"\[FAIL\] every season before \d+ holds F1DB's entry lists, line for line"
ONLY = r"\[FAIL\] every entry before \d+ carries only what F1DB's lists give"
COVER = r"\[FAIL\] every race entry before \d+ is on that season's entry list"
RUN = r"\[FAIL\] every round an entry list before \d+ names was run"
BLOCK = r"\[FAIL\] every race entry's chassis before \d+ is its entry-list block's"
ANY = "|".join((LINES, ONLY, COVER, RUN, BLOCK))


class ThePastEntryChecks(unittest.TestCase):
    def setUp(self):
        if not os.path.exists(SOURCE_DB):
            self.skipTest("f1.db has not been built")
        self.tmp = tempfile.mkdtemp(prefix="lapledger-past-entries-")
        self.db = os.path.join(self.tmp, "f1.db")
        shutil.copyfile(SOURCE_DB, self.db)
        con = sqlite3.connect(self.db)
        # A driver who raced a whole season for one entrant with a
        # constructor in the register, read from the copy rather than named,
        # so a later harvest cannot leave the tests planting into nothing.
        self.row = con.execute("""
            SELECT e.id, e.year, e.driver_id, e.constructor_id, e.rounds
              FROM season_entries e
              JOIN races r ON r.year = e.year
             WHERE e.year < (SELECT CAST(value AS INTEGER) FROM meta
                              WHERE key = 'current_season')
               AND e.constructor_id IS NOT NULL AND e.rounds LIKE '1-%'
               AND e.rounds NOT LIKE '%,%'
             GROUP BY e.id
            HAVING e.rounds = '1-' || MAX(r.round)
             ORDER BY e.year DESC, e.id LIMIT 1""").fetchone()
        con.close()
        self.assertIsNotNone(self.row, "no whole-season entry to plant into")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_section(self):
        proc = subprocess.run(
            [sys.executable, VERIFY, "--only", "entries", "--quiet", "--db", self.db],
            cwd=ROOT, capture_output=True, text=True, timeout=180, check=False)
        return proc.stdout + proc.stderr

    def execute(self, sql, args=()):
        con = sqlite3.connect(self.db)
        con.execute(sql, args)
        con.commit()
        con.close()

    def test_the_lists_as_built_pass(self):
        self.assertIsNone(re.search(ANY, self.run_section()))

    def test_a_dropped_line_is_refused(self):
        self.execute("DELETE FROM season_entries WHERE id = ?", (self.row[0],))
        out = self.run_section()
        self.assertRegex(out, LINES)
        # And the race records miss it on their own: the driver's rounds are
        # now on no list.
        self.assertRegex(out, COVER)

    def test_a_round_taken_away_is_refused(self):
        last = int(self.row[4].split("-")[1])
        self.execute("UPDATE season_entries SET rounds = ? WHERE id = ?",
                     (f"1-{last - 1}", self.row[0]))
        out = self.run_section()
        self.assertRegex(out, LINES)
        self.assertRegex(out, COVER)

    def test_a_round_the_season_did_not_run_is_refused(self):
        last = int(self.row[4].split("-")[1])
        self.execute("UPDATE season_entries SET rounds = ? WHERE id = ?",
                     (f"1-{last + 1}", self.row[0]))
        self.assertRegex(self.run_section(), RUN)

    def test_a_car_spread_from_the_block_is_refused(self):
        self.execute("UPDATE season_entries SET car = 'some car' WHERE id = ?",
                     (self.row[0],))
        self.assertRegex(self.run_section(), ONLY)

    def test_a_role_is_refused(self):
        self.execute("UPDATE season_entries SET role = 'race' WHERE id = ?",
                     (self.row[0],))
        self.assertRegex(self.run_section(), ONLY)

    def test_another_constructor_is_refused(self):
        other = "ferrari" if self.row[3] != "ferrari" else "mclaren"
        self.execute("UPDATE season_entries SET constructor_id = ? WHERE id = ?",
                     (other, self.row[0]))
        out = self.run_section()
        self.assertRegex(out, ONLY)
        self.assertRegex(out, COVER)

    def test_a_race_entry_off_the_list_is_refused(self):
        # The race record moved, the list did not: the check reads both.
        other = "ferrari" if self.row[3] != "ferrari" else "mclaren"
        self.execute("""UPDATE race_entries SET constructor_id = ?
                         WHERE driver_id = ? AND race_id =
                               (SELECT id FROM races WHERE year = ? AND round = 1)""",
                     (other, self.row[2], self.row[1]))
        out = self.run_section()
        self.assertRegex(out, COVER)
        self.assertNotRegex(out, LINES)

    def test_a_row_moved_to_a_sibling_block_is_refused(self):
        # The same constructor, the same season, another block whose chassis
        # list shares nothing with this one's: the constructor still agrees,
        # so only the chassis can tell.
        con = sqlite3.connect(self.db)
        moved = con.execute("""
            SELECT e.id, o.id FROM season_entries e
              JOIN season_entrants s ON s.id = e.season_entrant_id
              JOIN season_entrants o ON o.year = s.year AND o.id <> s.id
                   AND o.constructor_id = s.constructor_id
             WHERE e.year < (SELECT CAST(value AS INTEGER) FROM meta
                              WHERE key = 'current_season')
               AND s.chassis_ids NOT LIKE '%+%' AND o.chassis_ids NOT LIKE '%+%'
               AND s.chassis_ids <> o.chassis_ids
               AND EXISTS (SELECT 1 FROM race_entries x JOIN races r ON r.id = x.race_id
                            WHERE r.year = e.year AND x.driver_id = e.driver_id
                              AND x.chassis_id = s.chassis_ids)
               AND NOT EXISTS (SELECT 1 FROM season_entries f
                                WHERE f.year = e.year AND f.driver_id = e.driver_id
                                  AND f.id <> e.id)
             ORDER BY e.year DESC, e.id LIMIT 1""").fetchone()
        con.close()
        self.assertIsNotNone(moved, "no row with a sibling block to move it to")
        self.execute("UPDATE season_entries SET season_entrant_id = ? WHERE id = ?",
                     (moved[1], moved[0]))
        out = self.run_section()
        self.assertRegex(out, BLOCK)
        self.assertNotRegex(out, COVER)


if __name__ == "__main__":
    unittest.main()
