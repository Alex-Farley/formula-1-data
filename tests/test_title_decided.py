"""A title decided with rounds to run: the arithmetic, and verify.py on it.

LV-15. A season can have its champion before its last round, and the database
then holds that name while every final figure stays NULL. `tools/title_decided.py`
is the arithmetic; the second half copies f1.db, puts a finished season back
to rounds to run, moves one thing and runs the section as a separate process,
as test_verify_refuses does, so a check that stopped reading its own result
would show.

    python3 -m unittest tests.test_title_decided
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
from title_decided import (RACE_PLACES, decided, leader_beyond_reach, still_running,  # noqa: E402
                            unrecorded)

VERIFY = os.path.join(ROOT, "verify.py")
SOURCE_DB = os.path.join(ROOT, "f1.db")
SCALE = "[25,18,15,12,10,8,6,4,2,1]"
EVERY = "Every result counts"


def season(rounds=5, run=3, sprints=(), dropped=EVERY, after=3, drivers=None, teams=None,
           scale=SCALE, rule=None, results=()):
    """An in-memory season: `rounds` on the calendar and `run` of them run,
    with the tables title_decided.py reads and nothing else. `rule` is the
    countback of a tie_breaks row covering it, if any, and `results` each
    round's (driver, team, place) finishes, from round 1."""
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE races (id INTEGER PRIMARY KEY, year, round, status, sprint);
        CREATE TABLE tie_breaks (from_year, to_year, countback);
        CREATE TABLE race_entries (race_id, driver_id, constructor_id, finish_position);
        CREATE TABLE points_systems (session, from_year, to_year, win_points,
                                     fastest_lap_points, dropped_scores, scale);
        CREATE TABLE standings (year, basis, after_round);
        CREATE TABLE v_standings_final (year, table_type, position, driver_id,
                                        constructor_id, points);
    """)
    for n in range(1, rounds + 1):
        con.execute("INSERT INTO races (id, year, round, status, sprint) VALUES (?, 2026, ?, ?, ?)",
                    (n, n, "completed" if n <= run else "scheduled", int(n in sprints)))
    if rule is not None:
        con.execute("INSERT INTO tie_breaks VALUES (2021, 2026, ?)", (rule,))
    for n, finishes in enumerate(results, 1):
        con.executemany("INSERT INTO race_entries VALUES (?, ?, ?, ?)",
                        [(n, who, team, place) for who, team, place in finishes])
    con.execute("INSERT INTO points_systems VALUES ('race', 2025, NULL, 25, 0, ?, ?)",
                (dropped, scale))
    con.execute("INSERT INTO points_systems VALUES ('sprint', 2022, NULL, 8, 0, ?, ?)",
                (EVERY, "[8,7,6]"))
    con.execute("INSERT INTO standings VALUES (2026, 'running', ?)", (after,))
    for i, (who, points) in enumerate(drivers or [("a", 110), ("b", 30)], 1):
        con.execute("INSERT INTO v_standings_final VALUES (2026, 'drivers', ?, ?, NULL, ?)",
                    (i, who, points))
    for i, (who, points) in enumerate(teams or [("x", 200), ("y", 120)], 1):
        con.execute("INSERT INTO v_standings_final VALUES (2026, 'constructors', ?, NULL, ?, ?)",
                    (i, who, points))
    return con


class TheArithmetic(unittest.TestCase):
    def test_a_rival_who_can_only_draw_level_is_still_in(self):
        self.assertEqual(leader_beyond_reach([("a", 100), ("b", 49)], 50), "a")
        self.assertIsNone(leader_beyond_reach([("a", 100), ("b", 50)], 50))

    def test_the_table_need_not_arrive_in_order(self):
        self.assertEqual(leader_beyond_reach([("b", 10), ("a", 100), ("c", 40)], 50), "a")

    def test_a_rival_who_can_only_draw_level_is_out_only_on_a_countback_they_lose(self):
        table = [("a", 100), ("b", 50), ("c", 20)]
        self.assertEqual(leader_beyond_reach(table, 50, lambda rival, leader: True), "a")
        self.assertIsNone(leader_beyond_reach(table, 50, lambda rival, leader: False))
        self.assertIsNone(leader_beyond_reach(table, 50, lambda rival, leader: None))
        # Asked only of the rival who can draw level, against the leader.
        asked = []
        leader_beyond_reach(table, 50, lambda rival, leader: asked.append((rival, leader)) or True)
        self.assertEqual(asked, [("b", "a")])
        # A rival within reach is in, whatever the countback says of another.
        self.assertIsNone(leader_beyond_reach([("a", 100), ("b", 50), ("c", 60)], 50,
                                              lambda rival, leader: True))

    def test_nobody_to_beat_or_nothing_to_measure_against_decides_nothing(self):
        self.assertIsNone(leader_beyond_reach([("a", 100)], 50))
        self.assertIsNone(leader_beyond_reach([("a", 100), ("b", 0)], None))

    def test_a_season_decided_before_its_last_round(self):
        # Two rounds left: 50 to a driver, 86 to a team a one-two in each.
        self.assertEqual(decided(season(), 2026), {"drivers": "a", "constructors": None})

    def test_both_titles_at_once(self):
        con = season(teams=[("x", 300), ("y", 120)])
        self.assertEqual(decided(con, 2026), {"drivers": "a", "constructors": "x"})

    def test_a_sprint_still_to_run_counts(self):
        # 50 and a sprint win of 8 against a lead of 55: decided without it.
        con = season(drivers=[("a", 85), ("b", 30)], sprints=(5,))
        self.assertIsNone(decided(con, 2026)["drivers"])
        con = season(drivers=[("a", 85), ("b", 30)])
        self.assertEqual(decided(con, 2026)["drivers"], "a")

    def test_a_season_the_arithmetic_cannot_price_declines(self):
        self.assertIsNone(decided(season(dropped="Best 11 results"), 2026))
        self.assertIsNone(decided(season(after=2), 2026), "standings behind the calendar")
        self.assertIsNone(decided(season(run=5, after=5), 2026), "no round left")

    def test_a_scale_short_of_two_places_declines_the_team_title_alone(self):
        answer = decided(season(scale="[25]", teams=[("x", 300), ("y", 120)]), 2026)
        self.assertEqual(answer, {"drivers": "a", "constructors": None})

    # AF-176. Two rounds left, 50 to a driver and 86 to a team: B and Y are
    # exactly that far behind, so each draws level only by winning both -
    # and for Y, taking second too - and the countback settles it.
    LEVEL = {"drivers": [("a", 100), ("b", 50)], "teams": [("x", 200), ("y", 114)]}
    A_WINS = [[("a", "x", 1), ("c", "x", 2), ("b", "y", 3)]] * 3

    def test_a_countback_the_rival_would_lose_decides_the_title(self):
        con = season(**self.LEVEL, rule=RACE_PLACES, results=self.A_WINS)
        # B: 2 wins to come against A's 3. Y: 2 first and 2 second places to
        # come against X's 3 of each.
        self.assertEqual(decided(con, 2026), {"drivers": "a", "constructors": "x"})

    def test_a_countback_the_rival_would_win_leaves_them_in(self):
        results = [[("b", "y", 1), ("a", "x", 2)], [("a", "x", 1), ("b", "y", 2)],
                   [("a", "x", 1), ("b", "y", 2)]]
        con = season(**self.LEVEL, rule=RACE_PLACES, results=results)
        # B: 1 win and 2 to come against A's 2; Y likewise.
        self.assertEqual(decided(con, 2026), {"drivers": None, "constructors": None})

    def test_a_countback_level_on_every_place_that_scores_leaves_them_in(self):
        # B's 2 wins to come against A's 2, then 1 second place each.
        results = [[("a", "x", 1), ("b", "y", 2)], [("a", "x", 1), ("c", "z", 2)],
                   [("c", "z", 1), ("a", "x", 2)]]
        con = season(drivers=self.LEVEL["drivers"], rule=RACE_PLACES, results=results)
        self.assertIsNone(decided(con, 2026)["drivers"])

    def test_a_countback_that_cannot_be_counted_leaves_them_in(self):
        no_rule = season(**self.LEVEL, results=self.A_WINS)
        self.assertEqual(decided(no_rule, 2026), {"drivers": None, "constructors": None})
        another = season(**self.LEVEL, rule="qualifying", results=self.A_WINS)
        self.assertEqual(decided(another, 2026), {"drivers": None, "constructors": None})
        short = season(**self.LEVEL, rule=RACE_PLACES, results=self.A_WINS, scale="[25]")
        self.assertIsNone(decided(short, 2026)["drivers"])

    def test_a_round_run_with_no_winner_leaves_them_in(self):
        # Four run, two left. B won round 2, whose result is not held yet:
        # counted as nobody's, A would have 2 wins and a second place to B's
        # 2 wins to come, and be wrongly put clear.
        results = [[("a", "x", 1)], [], [("a", "x", 1)], [("c", "z", 1), ("a", "x", 2)]]
        con = season(rounds=6, run=4, after=4, drivers=self.LEVEL["drivers"],
                     rule=RACE_PLACES, results=results)
        self.assertIsNone(decided(con, 2026)["drivers"])
        # Held, and B's: 3 wins to A's 2. Held, and A's: A's, 3 to 2.
        for winner, team, champion in (("b", "y", None), ("a", "x", "a")):
            held = [results[0], [(winner, team, 1)], *results[2:]]
            con = season(rounds=6, run=4, after=4, drivers=self.LEVEL["drivers"],
                         rule=RACE_PLACES, results=held)
            self.assertEqual(decided(con, 2026)["drivers"], champion, winner)

    def test_a_team_drawing_level_gains_a_second_place_a_round_too(self):
        # Y draws level only with a one-two in both rounds left: 2 wins to
        # X's 2, then Y's 1 second place and 2 to come against X's 2.
        results = [[("p", "x", 1), ("q", "x", 2)], [("p", "x", 1), ("r", "y", 2)],
                   [("s", "z", 1), ("q", "x", 2)]]
        con = season(**self.LEVEL, rule=RACE_PLACES, results=results)
        self.assertIsNone(decided(con, 2026)["constructors"])
        # Level on wins and second places, 2 and 2, X's third place settles it.
        results = [[("p", "x", 1), ("q", "x", 2)], [("p", "x", 1), ("q", "x", 2)],
                   [("s", "z", 1), ("t", "w", 2), ("q", "x", 3)]]
        con = season(**self.LEVEL, rule=RACE_PLACES, results=results)
        self.assertEqual(decided(con, 2026)["constructors"], "x")

    def test_the_countback_counts_only_places_the_scale_pays_and_only_this_season(self):
        # Level on wins and second places, and A's third place wins it -
        # where the scale pays a third place, and not where it pays two.
        results = [[("a", "x", 1), ("b", "y", 2)], [("a", "x", 1), ("c", "z", 2)],
                   [("c", "z", 1), ("a", "x", 2)], [("c", "z", 1), ("a", "x", 3)]]
        for scale, champion in ((SCALE, "a"), ("[25,18]", None)):
            con = season(rounds=6, run=4, after=4, drivers=self.LEVEL["drivers"],
                         rule=RACE_PLACES, results=results, scale=scale)
            self.assertEqual(decided(con, 2026)["drivers"], champion, scale)
        con = season(drivers=self.LEVEL["drivers"], rule=RACE_PLACES, results=self.A_WINS)
        con.execute("INSERT INTO races (id, year, round, status, sprint) VALUES (99, 2025, 1, 'completed', 0)")
        con.execute("INSERT INTO race_entries VALUES (99, 'b', 'y', 1)")
        con.execute("INSERT INTO race_entries VALUES (99, 'b', 'y', 1)")
        self.assertEqual(decided(con, 2026)["drivers"], "a")

    def test_unrecorded_names_a_decided_title_seasons_does_not_hold(self):
        con = season(teams=[("x", 300), ("y", 120)])
        con.execute("CREATE TABLE seasons (year, drivers_champion, constructors_champion)")
        con.execute("INSERT INTO seasons VALUES (2026, NULL, NULL)")
        self.assertEqual(unrecorded(con), [(2026, "drivers", "a"), (2026, "constructors", "x")])
        con.execute("UPDATE seasons SET constructors_champion = 'x'")
        self.assertEqual(unrecorded(con), [(2026, "drivers", "a")])
        con.execute("UPDATE seasons SET drivers_champion = 'a'")
        self.assertEqual(unrecorded(con), [])

    def test_unrecorded_asks_nothing_of_a_season_the_arithmetic_declines(self):
        con = season(dropped="Best 11 results")
        con.execute("CREATE TABLE seasons (year, drivers_champion, constructors_champion)")
        con.execute("INSERT INTO seasons VALUES (2026, NULL, NULL)")
        self.assertEqual(unrecorded(con), [])

    def test_only_a_season_part_run_is_being_run(self):
        con = season()
        con.execute("INSERT INTO races (year, round, status, sprint) VALUES (2025, 1, 'completed', 0)")
        con.execute("INSERT INTO races (year, round, status, sprint) VALUES (2027, 1, 'scheduled', 0)")
        self.assertEqual(still_running(con), [2026])


class TheGate(unittest.TestCase):
    """verify.py over a copy of f1.db with 2023 put back to round 19 of 22,
    with Verstappen out of everyone's reach, so the cases do not depend on
    which season the committed database happens to be running."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="lapledger-title-")
        cls.db = os.path.join(cls.tmp, "f1.db")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_section(self, change="SELECT 1", *args, run_to=19):
        shutil.copyfile(SOURCE_DB, self.db)
        con = sqlite3.connect(self.db)
        con.execute("UPDATE races SET status = 'scheduled' WHERE year = 2023 AND round > ?",
                    (run_to,))
        con.execute("""DELETE FROM standings WHERE year = 2023
                        AND (basis = 'final' OR after_round > ?)""", (run_to,))
        con.execute("""UPDATE seasons SET champion_points = NULL, champion_wins = NULL,
                         runner_up = NULL, runner_up_points = NULL, margin = NULL,
                         constructors_points = NULL WHERE year = 2023""")
        con.execute(change, args)
        con.commit()
        con.close()
        proc = subprocess.run(
            [sys.executable, VERIFY, "--db", self.db, "--only", "decided before"],
            cwd=ROOT, capture_output=True, text=True, timeout=120, check=False)
        return proc.stdout + proc.stderr

    def test_a_decided_champion_and_null_figures_pass(self):
        out = self.run_section()
        self.assertIn("[PASS] a champion recorded before the last round", out)
        self.assertIn("[PASS] a season's final figures wait", out)

    def test_a_champion_within_a_rivals_reach_is_refused(self):
        out = self.run_section("UPDATE seasons SET drivers_champion = 'perez' WHERE year = 2023")
        self.assertIn("[FAIL] a champion recorded before the last round", out)
        self.assertIn("perez recorded, the arithmetic has verstappen", out)

    def test_a_champion_nobody_has_decided_is_refused(self):
        # Round 5 of 22: the arithmetic has nobody, so naming even the man
        # who went on to win it is a claim the rows do not yet carry.
        out = self.run_section(run_to=5)
        self.assertIn("[FAIL] a champion recorded before the last round", out)
        self.assertIn("verstappen recorded, the arithmetic has nobody", out)

    def test_a_final_figure_before_the_last_round_is_refused(self):
        out = self.run_section("UPDATE seasons SET champion_points = 575 WHERE year = 2023")
        self.assertIn("[FAIL] a season's final figures wait", out)
        self.assertIn("2023 champion_points", out)

    def test_a_decided_title_left_unrecorded_warns_and_does_not_fail(self):
        out = self.run_section("UPDATE seasons SET drivers_champion = NULL WHERE year = 2023")
        self.assertIn("[WARN] every title the arithmetic has decided", out)
        self.assertIn("2023 drivers: verstappen - record it in data/seasons.py", out)
        self.assertNotIn("[FAIL]", out)


class TheFinishedSeason(unittest.TestCase):
    """The row's far end: every round run and only a name on it."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="lapledger-season-")
        cls.db = os.path.join(cls.tmp, "f1.db")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_section(self, year):
        shutil.copyfile(SOURCE_DB, self.db)
        con = sqlite3.connect(self.db)
        con.execute("UPDATE races SET status = 'completed' WHERE year = ?", (year,))
        con.execute("UPDATE seasons SET champion_points = NULL, runner_up = NULL WHERE year = ?",
                    (year,))
        con.commit()
        con.close()
        proc = subprocess.run(
            [sys.executable, VERIFY, "--db", self.db, "--only", "decided before"],
            cwd=ROOT, capture_output=True, text=True, timeout=120, check=False)
        return proc.stdout + proc.stderr

    def current(self):
        con = sqlite3.connect(SOURCE_DB)
        try:
            return int(con.execute(
                "SELECT value FROM meta WHERE key = 'current_season'").fetchone()[0])
        finally:
            con.close()

    def test_a_past_season_with_a_name_alone_fails(self):
        out = self.run_section(self.current() - 1)
        self.assertIn("[FAIL] a season past has its champions and final figures", out)

    def test_the_current_season_just_finished_warns_and_does_not_fail(self):
        year = self.current()
        out = self.run_section(year)
        self.assertIn("[WARN] a season fully run has its champions and final figures", out)
        self.assertIn(f"{year} champion_points", out)
        self.assertNotIn("[FAIL] a season past", out)


if __name__ == "__main__":
    unittest.main()
