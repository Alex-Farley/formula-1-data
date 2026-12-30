"""A tier is what its source supports, and says beside it what was checked (PM-16).

The build lowers a row typed above the tier its source's authority supports,
and writes in `cross_checked` which of its columns a second source agreed
with. verify.py holds both on the finished rows. Each test copies the
database, makes one change those checks exist to refuse, and asserts the
named check is among the failures.

    python3 -m unittest tests.test_tier_ceiling
"""
import contextlib
import io
import shutil
import sqlite3
import sys
import tempfile
import unittest
from types import SimpleNamespace

from tests.test_verify_checks import ROOT, copy_database, failed_checks, run_section

sys.path.insert(0, ROOT)

import build  # noqa: E402

ABOVE = "no row stands above the tier its source supports"
BELOW = "every row below the tier its source supports is declared, with why"
IDLE = "every tier declared below its source's is one some row stands at"
AGREED = "every row says which of its columns a second source agreed with"

# (test name, the section, the check that must fail, SQL)
MUTATIONS = [
    # As data/cars.py types it: a Wikipedia article at the tier official
    # sources define.
    ("an_article_at_high", "tiers_follow_sources", ABOVE,
     "UPDATE cars SET confidence = 'high' WHERE id = 'ferrari-500'"),
    ("a_f1db_row_at_verified", "tiers_follow_sources", ABOVE,
     "UPDATE practice SET confidence = 'verified' WHERE id = (SELECT MIN(id) FROM practice)"),
    ("a_table_with_no_source_column_above_its_provenance", "tiers_follow_sources", ABOVE,
     "UPDATE glossary SET confidence = 'reference'"),
    ("an_unconstrained_table_at_its_sources_tier", "tiers_follow_sources", ABOVE,
     "UPDATE article_images SET confidence = 'reference' WHERE rowid = 1"),
    # The ruling of 2026-12-30: a row of F1DB's nothing here checks stays at
    # `reference`.
    ("an_unchecked_f1db_row_moved_to_medium", "tiers_follow_sources", BELOW,
     "UPDATE practice SET confidence = 'medium' WHERE id = (SELECT MIN(id) FROM practice)"),
    ("a_declared_tier_no_row_stands_at", "tiers_follow_sources", IDLE,
     "UPDATE race_weather_modelled SET confidence = 'reference'"),
    ("a_row_said_to_be_checked_that_was_not", "checks_say_what_they_cover", AGREED,
     "UPDATE qualifying SET cross_checked = 'position' "
     "WHERE id = (SELECT MIN(id) FROM qualifying WHERE position = 5)"),
    ("a_checked_row_that_does_not_say_so", "checks_say_what_they_cover", AGREED,
     "UPDATE seasons SET cross_checked = NULL WHERE year = 1988"),
    ("a_column_left_out_of_what_was_checked", "checks_say_what_they_cover", AGREED,
     "UPDATE seasons SET cross_checked = 'drivers_champion' WHERE year = 1988"),
    ("a_table_nothing_compares_that_carries_it", "checks_say_what_they_cover", AGREED,
     "ALTER TABLE practice ADD COLUMN cross_checked TEXT"),
]


class TheTierAndTheCoverage(unittest.TestCase):
    def database(self):
        tmp = tempfile.mkdtemp(prefix="lapledger-ceiling-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        return copy_database(tmp)

    def test_the_clean_copy_passes(self):
        for section in sorted({m[1] for m in MUTATIONS}):
            code, out = run_section(self.database(), section)
            self.assertEqual(code, 0, out[-2000:])

    def test_the_build_lowers_what_a_source_does_not_support_and_nothing_else(self):
        con = sqlite3.connect(self.database())
        self.addCleanup(con.close)
        held = "SELECT id, confidence FROM {} ORDER BY id"
        before = {t: con.execute(held.format(t)).fetchall() for t in ("cars", "drivers", "eras")}
        con.execute("UPDATE cars SET confidence = 'high'")
        con.execute("UPDATE eras SET confidence = 'verified'")
        with contextlib.redirect_stdout(io.StringIO()):
            build._stage_47_source_ceiling(SimpleNamespace(cur=con.cursor()))
        # The drivers typed at `medium` on an official source are still there.
        self.assertIn("medium", {c for _, c in before["drivers"]})
        for table, rows in before.items():
            self.assertEqual(con.execute(held.format(table)).fetchall(), rows, table)


def _make(section, name, sql):
    def test(self):
        db = self.database()
        con = sqlite3.connect(db)
        before = con.total_changes
        con.execute(sql)
        if not sql.startswith("ALTER"):
            self.assertGreater(con.total_changes, before, f"the mutation changed no row: {sql}")
        con.commit()
        con.close()
        code, out = run_section(db, section)
        self.assertEqual(code, 1, out[-2000:])
        self.assertIn(name, failed_checks(out), out[-2000:])
    return test


for _name, _section, _check, _sql in MUTATIONS:
    setattr(TheTierAndTheCoverage, f"test_refuses_{_name}", _make(_section, _check, _sql))


if __name__ == "__main__":
    unittest.main()
