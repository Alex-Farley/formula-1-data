"""The `checks` table is held to what the checks compared (PM-15).

A row of `checks` says that a second source agreed with these rows of this
column, and each row's `cross_checked` is read from it, so a row that says
more than its check did is worse than none. verify.py's last section is what
refuses one. Each test here copies the database the build last wrote, makes
one change that section exists to refuse, runs it with the section whose
checks report the rows, and asserts the named check is among the failures.

    python3 -m unittest tests.test_declared_checks
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from tests.test_verify_checks import ROOT, VERIFY, copy_database, failed_checks

sys.path.insert(0, ROOT)

from data import checks as K  # noqa: E402

LAST = "checks_say_what_they_cover"
ROWS = "every declared check compared exactly the rows it says it covers"
COUNT = "checks.rows_covered is the number of rows its SQL returns"
EMPTY = "a declared check covers no row only where data/checks.py says why"
HOSTS = "every cross check compares two publishers, neither of them this project"
CITED = "every row a cross check covers cites the source its value is said to stand on"
TABLE = "the checks table is data/checks.py, row for row"
KEYED = "every declared check covers rows of its table that hold a value, once each"
QUALI = "qualifying.position.vs_pole_record"

# (test name, the section whose checks report, the check that must fail, SQL)
MUTATIONS = [
    # The claim the prototype made: that a check on first place covers a sheet.
    ("a_check_credited_with_rows_it_did_not_compare", "pole_position", ROWS,
     "UPDATE checks SET constrains = 'SELECT id FROM qualifying "
     f"WHERE position IS NOT NULL' WHERE id = '{QUALI}'"),
    ("a_check_denied_rows_it_did_compare", "pole_position", ROWS,
     "UPDATE checks SET constrains = constrains || ' AND r.year > 1960' "
     f"WHERE id = '{QUALI}'"),
    # A car article's wins held to entries the same article placed: the Ferrari
    # 158's two were, and F1DB's lists do not say which Ferrari won them.
    ("a_chassis_an_article_placed", "the_chassis_register", ROWS,
     "UPDATE checks SET constrains = 'SELECT id FROM chassis WHERE published_wins = wins "
     "AND races > 0' WHERE id = 'chassis.published_wins.vs_race_records'"),
    # The rows move under a declaration nobody touched.
    ("a_winner_recited_to_f1db", "pole_position", ROWS,
     "UPDATE race_entries SET source_id = 10 WHERE finish_position = 1 AND race_id = "
     "(SELECT id FROM races WHERE year = 1988 AND round = 1)"),
    ("a_count_that_is_not_the_rows", "pole_position", COUNT,
     f"UPDATE checks SET rows_covered = 27214 WHERE id = '{QUALI}'"),
    ("a_check_that_came_to_compare_nothing", "pole_position", EMPTY,
     "UPDATE checks SET constrains = 'SELECT id FROM qualifying WHERE 0', "
     f"rows_covered = 0 WHERE id = '{QUALI}'"),
    # Two registry entries, one publisher.
    ("wikipedia_agreeing_with_wikipedia", "pole_position", HOSTS,
     f"UPDATE checks SET against_source = 11, value_source = 8 WHERE id = '{QUALI}'"),
    ("a_value_said_to_stand_on_another_source", "pole_position", CITED,
     f"UPDATE checks SET value_source = 6 WHERE id = '{QUALI}'"),
    ("a_row_counted_twice", "pole_position", KEYED,
     "UPDATE checks SET constrains = constrains || ' UNION ALL SELECT MIN(id) "
     f"FROM qualifying WHERE position = 1' WHERE id = '{QUALI}'"),
    ("a_check_nobody_declared", "pole_position", TABLE,
     "INSERT INTO checks SELECT 'drivers.born.vs_f1db', name, tbl, field, kind, "
     "value_source, against_source, constrains, rows_covered, note "
     f"FROM checks WHERE id = '{QUALI}'"),
]


def run(db, *sections):
    env = {k: v for k, v in os.environ.items() if k != "F1_LOCAL_TIMING"}
    proc = subprocess.run(
        [sys.executable, VERIFY, "--db", db, "--only", *sections, "--quiet"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=300, check=False)
    return proc.returncode, proc.stdout + proc.stderr


class TheDeclarationsAreHeld(unittest.TestCase):
    def database(self):
        tmp = tempfile.mkdtemp(prefix="lapledger-declared-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        return copy_database(tmp)

    def test_the_clean_copy_passes(self):
        for section in sorted({m[1] for m in MUTATIONS}):
            code, out = run(self.database(), section, LAST)
            self.assertEqual(code, 0, out[-2000:])

    def test_a_partial_run_does_not_fail_the_checks_that_did_not_run(self):
        code, out = run(self.database(), LAST)
        self.assertEqual(code, 0, out[-2000:])

    def assert_refused(self, section, name, sql):
        db = self.database()
        con = sqlite3.connect(db)
        changed = con.execute(sql).rowcount
        con.commit()
        con.close()
        self.assertGreater(changed, 0, f"the mutation changed no row: {sql}")
        code, out = run(db, section, LAST)
        self.assertEqual(code, 1, out[-2000:])
        self.assertIn(name, failed_checks(out), out[-2000:])

    def test_a_reading_the_season_has_overtaken_is_not_a_failure(self):
        """formula1.com's totals were read on one day. The last driver still
        on his passes it with his next podium, and the refresh that brings it
        is correct data."""
        db = self.database()
        con = sqlite3.connect(db)
        still = "status = 'active' AND podiums = podiums_external"
        con.execute("UPDATE claims SET value_given = value_given - 1 WHERE "
                    "tbl = 'drivers' AND field = 'podiums_external' AND row_key IN "
                    f"(SELECT id FROM drivers WHERE {still})")
        con.execute(f"UPDATE drivers SET podiums_external = podiums - 1 WHERE {still}")
        # What the build would then write beside his tier (PM-16).
        con.execute("UPDATE drivers SET cross_checked = replace(cross_checked, 'podiums, ', '')")
        con.execute("UPDATE checks SET rows_covered = 0 "
                    "WHERE id = 'drivers.podiums.vs_official_total'")
        con.commit()
        con.close()
        code, out = run(db, "finishing_order_and_podiums", LAST)
        self.assertEqual(code, 0, out[-2000:])

    def test_a_partial_match_is_no_agreement_on_the_whole_sheet(self):
        """The figure the table exists for: qualifying was read as
        cross-checked as a whole, and one row a race is."""
        con = sqlite3.connect(self.database())
        self.addCleanup(con.close)
        sql = next(c[7] for c in K.CHECKS if c[0] == QUALI)
        places = {p for (p,) in con.execute(
            f"SELECT position FROM qualifying WHERE id IN ({sql})")}
        self.assertEqual(places, {1})
        per_race = con.execute(f"""SELECT MAX(n) FROM (SELECT COUNT(*) AS n
            FROM qualifying WHERE id IN ({sql}) GROUP BY race_id)""").fetchone()[0]
        self.assertEqual(per_race, 1)


def _make(section, name, sql):
    def test(self):
        self.assert_refused(section, name, sql)
    test.__doc__ = f"{section}: {name}"
    return test


for _test, _section, _name, _sql in MUTATIONS:
    setattr(TheDeclarationsAreHeld, f"test_{_test}_is_refused", _make(_section, _name, _sql))


if __name__ == "__main__":
    unittest.main()
