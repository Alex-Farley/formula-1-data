"""The records a note claims: each claim shown moving, and verify.py on it.

PM-65. `tools/note_claims.py` declares the record claims in notes that a later
result could end, each with a query and the answer its sentence gives. A query
that could not move would guard nothing, so the first half moves every one of
them on a copy of f1.db held in memory, one change at a time, each undone
before the next. The second half runs the section as a separate process, as
test_verify_refuses does: a reworded note must fail it, and a result that ends
a record must warn and not fail.

Nothing here asserts that every claim holds in f1.db today. A race that ends
one is published with a warning, and must not fail the tests of the pull
request that carries it.

    python3 -m unittest tests.test_note_claims
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import note_claims as nc  # noqa: E402 - tools/ has to be on the path first

VERIFY = os.path.join(ROOT, "verify.py")
SOURCE_DB = os.path.join(ROOT, "f1.db")


def race(year, round_):
    return f"(SELECT id FROM races WHERE year = {year} AND round = {round_})"


def year(y):
    return f"(SELECT id FROM races WHERE year = {y})"


VERSTAPPEN_WINS_HIS_FIRST = ("UPDATE race_entries SET finish_position = 1 "
                             f"WHERE driver_id = 'verstappen' AND race_id = {race(2015, 1)}")

# (the rows whose claims it must move, the change)
MOVES = [
    ({"drivers baghetti"}, VERSTAPPEN_WINS_HIS_FIRST),
    ({"drivers gurney", "constructors eagle"},
     "UPDATE race_entries SET finish_position = 1 "
     "WHERE driver_id = 'surtees' AND constructor_id = 'surtees-team'"),
    ({"drivers brabham", "seasons 1966"},
     "UPDATE seasons SET drivers_champion = 'surtees', champion_team = 'surtees-team' "
     "WHERE year = 1971"),
    ({"drivers fangio"},
     "UPDATE seasons SET champion_team = CASE year WHEN 2019 THEN 'ferrari' "
     "ELSE 'williams' END WHERE year IN (2019, 2020)"),
    ({"drivers hamilton"}, "UPDATE seasons SET drivers_champion = 'hamilton' WHERE year = 2021"),
    ({"drivers alonso"},
     "UPDATE race_entries SET position_text = 'DNS' WHERE driver_id = 'alonso'"),
    ({"drivers gethin"},
     "UPDATE race_entries SET gap = '+0.001' "
     f"WHERE finish_position = 2 AND race_id = {race(2019, 1)}"),
    ({"drivers kubica"}, "UPDATE drivers SET nationality = 'Poland' WHERE id = 'norris'"),
    ({"drivers scarfiotti"}, "UPDATE drivers SET nationality = 'Italy' WHERE id = 'leclerc'"),
    ({"drivers gasly"},
     "UPDATE race_entries SET constructor_id = 'racing-bulls' "
     f"WHERE finish_position = 1 AND race_id = {race(2024, 1)}"),
    ({"constructors ferrari", "personnel enzo-ferrari"},
     "UPDATE race_entries SET constructor_id = 'haas' "
     f"WHERE constructor_id = 'ferrari' AND race_id IN {year(2019)}"),
    ({"constructors ferrari"},
     "UPDATE seasons SET constructors_champion = 'ferrari' WHERE year = 2024"),
    ({"constructors mclaren"}, "UPDATE constructors SET wins = 100000 WHERE id = 'mercedes'"),
    ({"constructors wolf"},
     "UPDATE race_entries SET finish_position = 1 "
     f"WHERE constructor_id = 'haas' AND race_id = {race(2016, 1)}"),
    ({"seasons 1953"},
     "UPDATE seasons SET drivers_champion = 'farina' WHERE year = 1951"),
    ({"seasons 1955", "circuits bremgarten"},
     "UPDATE circuits SET country = 'Switzerland' WHERE id = 'monza'"),
    ({"seasons 2002", "seasons 2013"},
     "UPDATE race_entries SET finish_position = 1 "
     f"WHERE driver_id = 'verstappen' AND race_id IN {year(2023)}"),
    ({"seasons 2027"}, "UPDATE races SET sprint = 1 WHERE year = 2024"),
    ({"circuits miami"},
     "UPDATE circuits SET country = 'Italy' WHERE id IN ('monaco', 'silverstone', 'spa', "
     "'hungaroring')"),
    ({"circuits monaco", "grands_prix monaco"},
     "UPDATE races SET gp_id = 'eifel' WHERE gp_id = 'monaco' AND year = 2019"),
    ({"circuits monza"},
     "UPDATE races SET circuit_id = 'imola' WHERE gp_id = 'italian' AND year = 2019"),
    ({"circuits hungaroring"},
     "UPDATE races SET circuit_id = 'imola' WHERE circuit_id = 'hungaroring' AND year = 2019"),
    ({"circuits yas-marina"},
     "UPDATE races SET circuit_id = 'imola' WHERE circuit_id = 'yas-marina' AND year = 2019"),
    ({"grands_prix british", "grands_prix italian"},
     "UPDATE races SET gp_id = 'eifel' WHERE gp_id = 'british' AND year = 2019"),
    ({"grands_prix french"},
     f"UPDATE races SET gp_id = 'french' WHERE id = {race(2024, 1)}"),
    # Every claim that reads a row of `records`, by changing who holds each.
    ({"drivers rindt", "drivers watson", "eras 9", "cars red-bull-rb19"},
     "UPDATE records SET holder_id = 'somebody', value = 'more', value_num = -1"),
]


def row(name):
    return name.split(":", 1)[0]


class EveryClaimCanMove(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = sqlite3.connect(":memory:")
        source = sqlite3.connect(f"file:{SOURCE_DB}?mode=ro", uri=True)
        source.backup(cls.con)
        source.close()

    @classmethod
    def tearDownClass(cls):
        cls.con.close()

    def answers(self):
        return {nc.name(c): {tuple(r) for r in self.con.execute(c[4])} for c in nc.CLAIMS}

    def moved(self, sql):
        """The claims whose answer this change alters, by name, and what
        outgrown() says of the database while it stands."""
        before = self.answers()
        self.con.execute("BEGIN")
        try:
            self.assertGreater(self.con.execute(sql).rowcount, 0, sql)
            after = self.answers()
            return {n for n in after if after[n] != before[n]}, nc.outgrown(self.con)
        finally:
            self.con.execute("ROLLBACK")

    def test_every_claim_moves_and_is_reported(self):
        seen = set()
        for rows, sql in MOVES:
            with self.subTest(sql=sql):
                moved, outgrown = self.moved(sql)
                self.assertLessEqual(rows, {row(n) for n in moved})
                for n in moved:
                    self.assertTrue(any(line.startswith(n) for line in outgrown), n)
                seen |= moved
        self.assertEqual(sorted({nc.name(c) for c in nc.CLAIMS} - seen), [])

    def test_no_two_claims_share_a_name(self):
        self.assertEqual(len({nc.name(c) for c in nc.CLAIMS}), len(nc.CLAIMS))

    def test_no_claim_expects_nothing(self):
        # An empty answer is what a query against the wrong rows gives too.
        self.assertEqual([nc.name(c) for c in nc.CLAIMS if not c[5]], [])


class TheSection(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lapledger-claims-")
        self.db = os.path.join(self.tmp, "f1.db")
        shutil.copyfile(SOURCE_DB, self.db)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_with(self, sql=None):
        if sql:
            con = sqlite3.connect(self.db)
            changed = con.execute(sql).rowcount
            con.commit()
            con.close()
            self.assertGreater(changed, 0, sql)
        proc = subprocess.run(
            [sys.executable, VERIFY, "--only", "note_claims", "--quiet", "--db", self.db],
            cwd=ROOT, capture_output=True, text=True, timeout=120, check=False)
        return proc.returncode, proc.stdout + proc.stderr

    def test_the_database_as_built_is_not_refused(self):
        code, out = self.run_with()
        self.assertEqual(code, 0, out)

    def test_a_result_that_ends_a_record_warns_and_is_not_refused(self):
        code, out = self.run_with(VERSTAPPEN_WINS_HIS_FIRST)
        self.assertEqual(code, 0, out)
        self.assertIn("[WARN] every record a note claims", out)
        self.assertIn("drivers baghetti", out)
        self.assertIn("verstappen", out)

    def test_a_note_reworded_without_its_claim_is_refused(self):
        code, out = self.run_with(
            "UPDATE drivers SET notes = REPLACE(notes, 'nobody has since', 'few have since') "
            "WHERE id = 'baghetti'")
        self.assertEqual(code, 1, out)
        self.assertIn("[FAIL] every record claim declared is a sentence of its note", out)
        self.assertIn("drivers baghetti", out)


if __name__ == "__main__":
    unittest.main()
