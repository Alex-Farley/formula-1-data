"""A points disagreement's cause, found or declared, shown proved and refused.

WHY THIS FILE EXISTS
    formula1.com's championship table and F1DB's after the same round can
    differ because the two classify one race differently. The build could
    find that race only where the difference was one time penalty F1DB
    records, so a disqualification would have failed the build with a code
    change as its only way through (AF-39). It can be declared now, in
    data/current.py RECLASSIFICATIONS, and the declaration is held to the
    arithmetic a computed cause is.

    RECLASSIFICATIONS is empty while the one disagreement on the record is a
    time penalty, so nothing in the real database exercises that route. The
    season here is made up and small: one race, twelve entrants, six teams.
    The points each table holds are written out by hand rather than derived
    from the orders, because deriving them is what is under test.

    python3 -m unittest tests.test_reclassifications
"""
import os
import sqlite3
import unittest
from unittest import mock

import build
import verify
from data import harvest as HV

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YEAR, ROUND, AFTER = 2030, 4, 6
F1COM = "https://www.formula1.com/en/results/2030/drivers"
PAYS = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1, 0]
# d1 to d11 finish in that order and d12 is not classified. Teams are pairs:
# d1 and d2 drive for t1, d3 and d4 for t2, and so on to d11 and d12 for t6.
DRIVERS = [f"d{i}" for i in range(1, 13)]


def team(driver):
    return f"t{(int(driver[1:]) + 1) // 2}"


def name(driver):
    return f"Driver {driver[1:]}"


def race_rows(penalty=None):
    """The race as F1DB's harvest gives it. `penalty` is (driver, seconds):
    a time penalty already inside that driver's time. The finishers are five
    seconds apart."""
    rows = []
    for i, d in enumerate(DRIVERS):
        classified = i < len(PAYS)
        rows.append({
            "year": str(YEAR), "round": str(ROUND), "driver_id": d,
            "constructor_id": team(d), "position": str(i + 1) if classified else "DSQ",
            "points": str(PAYS[i]) if classified else "", "laps": "50" if classified else "9",
            "time": f"1:30:{i * 5:02d}.000" if classified else "",
            "time_penalty": str(penalty[1]) if penalty and penalty[0] == d else ""})
    return rows


def declared(f1db, classified, **other):
    return {"f1db": f1db, "classified": classified,
            "why": "The stewards changed the result.",
            "source": "https://www.fia.com/a-document", **other}


# Ninth disqualified: tenth and eleventh each move up one place. By hand:
# d9 loses his 2, d10 goes from 1 to 2, d11 from 0 to 1.
NINTH_OUT = declared(["d9", "d10", "d11"], ["d10", "d11"])
NINTH_OUT_DRIVERS = {"d9": -2, "d10": +1, "d11": +1}
NINTH_OUT_TEAMS = {"t5": -1, "t6": +1}


class ASeason(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)
        with open(os.path.join(ROOT, "schema.sql"), encoding="utf-8") as f:
            self.con.executescript(f.read())
        self.con.execute("PRAGMA foreign_keys=OFF")
        self.rows = race_rows()
        self.insert("races", id=77, year=YEAR, round=ROUND, name_used="Test Grand Prix")
        for d in DRIVERS:
            self.insert("drivers", id=d, full_name=name(d))
        for t in sorted({team(d) for d in DRIVERS}):
            self.insert("constructors", id=t, name=f"Team {t[1:]}")
        for i, d in enumerate(DRIVERS):
            self.insert("race_entries", race_id=77, driver_id=d, constructor_id=team(d),
                        finish_position=i + 1 if i < len(PAYS) else None,
                        points=PAYS[i] if i < len(PAYS) else 0)
        self.conflicts = []

    def insert(self, table, **known):
        """One row, with every other NOT NULL column filled by its type."""
        for _, col, ctype, notnull, default, pk in self.con.execute(
                f'PRAGMA table_info("{table}")').fetchall():
            if col not in known and notnull and default is None and not pk:
                known[col] = 1 if "INT" in ctype.upper() else "x"
        cols = ", ".join(known)
        self.con.execute(f"INSERT INTO {table} ({cols}) VALUES "
                         f"({','.join('?' * len(known))})", list(known.values()))

    def snapshot(self, table, official_minus_f1db, after=AFTER):
        """formula1.com's table after a round and F1DB's, every entity on 100
        points by F1DB, and the conflicts the standings loader would hand on."""
        column = "driver_id" if table == "drivers" else "constructor_id"
        for e in DRIVERS if table == "drivers" else sorted({team(d) for d in DRIVERS}):
            delta = official_minus_f1db.get(e, 0)
            for source, points in ((F1COM, 100 + delta), (HV.F1DB_SOURCE, 100)):
                self.insert("standings", year=YEAR, table_type=table, after_round=after,
                            basis="running", points=points, source=source, **{column: e})
            if delta:
                self.conflicts.append((YEAR, table, e, after, 100.0 + delta, 100.0, after))

    def file(self, declarations=None):
        self.declarations = declarations or {}
        with mock.patch.object(HV, "load_race_results", lambda: self.rows), \
                mock.patch.object(build.N, "RECLASSIFICATIONS", self.declarations):
            build._file_points_disagreements(
                self.con.cursor(), self.conflicts, {d: d for d in DRIVERS})

    def faults(self):
        return verify.points_cause_faults(self.con, self.declarations)

    def race_row(self):
        rows = self.con.execute(
            "SELECT subject, stored_value, derived_value, assessment FROM discrepancies "
            "WHERE kind = 'reclassification'").fetchall()
        self.assertEqual(len(rows), 1)
        return rows[0]

    def assert_proved(self):
        self.assertEqual(self.faults(), [])
        texts = [t for (t,) in self.con.execute(
            "SELECT assessment FROM discrepancies WHERE kind = 'running-table'")]
        self.assertEqual(len(texts), len(self.conflicts))
        for t in texts:
            self.assertIn(f"'{YEAR} round {ROUND}'", t)

    def assert_fault(self, words):
        found = self.faults()
        self.assertTrue(any(words in f for f in found), found)


class ADeclaredCauseIsProved(ASeason):
    def ninth_out(self):
        self.snapshot("drivers", NINTH_OUT_DRIVERS)
        self.snapshot("constructors", NINTH_OUT_TEAMS)

    def test_a_disqualification(self):
        self.ninth_out()
        self.file({(YEAR, ROUND): NINTH_OUT})
        self.assert_proved()
        subject, held, other, text = self.race_row()
        self.assertEqual((subject, held, other), (
            "2030 round 4", "Driver 9, Driver 10, Driver 11", "Driver 10, Driver 11"))
        self.assertIn("Finishing order, 9th to 11th.", text)
        self.assertIn("Only F1DB's order classifies Driver 9.", text)
        self.assertIn("The stewards changed the result.", text)
        self.assertIn("any other place in the second order rests on the source", text)
        self.assertIn("Source: https://www.fia.com/a-document", text)

    def test_a_driver_only_the_other_classification_holds(self):
        # d12, whom F1DB excludes, reinstated tenth: d10 and d11 drop a place.
        self.snapshot("drivers", {"d12": +1, "d10": -1})
        self.snapshot("constructors", {"t6": +1, "t5": -1})
        self.file({(YEAR, ROUND): declared(["d10", "d11"], ["d12", "d10", "d11"])})
        self.assert_proved()
        self.assertIn("Only the other order classifies Driver 12.", self.race_row()[3])

    def test_a_position_penalty(self):
        # d1 dropped two places: 25 to 15, and the two behind him gain.
        self.snapshot("drivers", {"d1": -10, "d2": +7, "d3": +3})
        self.snapshot("constructors", {"t1": -3, "t2": +3})
        self.file({(YEAR, ROUND): declared(["d1", "d2", "d3"], ["d2", "d3", "d1"])})
        self.assert_proved()

    def test_points_that_do_not_net_to_zero(self):
        # Ten finishers, so last place pays 1. Ninth out: he loses his 2,
        # tenth goes from 1 to 2, and nobody is left to take the 1.
        self.rows = [r for r in self.rows if r["driver_id"] != "d11"]
        self.con.execute("DELETE FROM race_entries WHERE driver_id = 'd11'")
        self.snapshot("drivers", {"d9": -2, "d10": +1})
        self.snapshot("constructors", {"t5": -1})
        self.file({(YEAR, ROUND): declared(["d9", "d10"], ["d10"])})
        self.assert_proved()

    def test_a_snapshot_of_the_constructors_table_alone(self):
        self.snapshot("constructors", NINTH_OUT_TEAMS)
        self.file({(YEAR, ROUND): NINTH_OUT})
        self.assert_proved()
        self.assertIn("for every constructor it lists", self.race_row()[3])

    def test_two_tables_after_different_rounds_are_one_race_row(self):
        self.snapshot("drivers", NINTH_OUT_DRIVERS, after=5)
        self.snapshot("constructors", NINTH_OUT_TEAMS, after=6)
        self.file({(YEAR, ROUND): NINTH_OUT})
        self.assert_proved()
        self.assertIn("tables after rounds 5 and 6 for every driver and constructor "
                      "they list, so the 5 points", self.race_row()[3])


class TheBuildRefusesADeclaration(ASeason):
    def assert_stops(self, declaration, words, key=(YEAR, ROUND)):
        self.snapshot("drivers", NINTH_OUT_DRIVERS)
        self.snapshot("constructors", NINTH_OUT_TEAMS)
        with self.assertRaises(SystemExit) as stop:
            self.file({key: declaration})
        self.assertIn(words, str(stop.exception))

    def test_whose_arithmetic_does_not_come_out(self):
        self.assert_stops(declared(["d10", "d11"], ["d11", "d10"]),
                          "accounts for no points disagreement")

    def test_that_the_sources_no_longer_need(self):
        with self.assertRaises(SystemExit) as stop:
            self.file({(YEAR, ROUND): NINTH_OUT})
        self.assertIn("without a cause are none", str(stop.exception))

    def test_whose_first_order_is_not_f1dbs(self):
        self.assert_stops(declared(["d9", "d11", "d10"], ["d11", "d10"]),
                          "F1DB's order from 9th is d9, d10, d11")

    def test_that_stops_short_of_the_finishers_who_move(self):
        self.assert_stops(declared(["d9", "d10"], ["d10"]), "one order is longer")

    def test_that_needs_a_place_f1db_paid_nobody_for(self):
        # Ten finishers, the last paid 1: what an eleventh earned is not in
        # F1DB's result, so it is not assumed to be nothing.
        self.rows = [r for r in self.rows if r["driver_id"] != "d11"]
        self.assert_stops(declared(["d10"], ["d12", "d10"]),
                          "what that place paid is not known")

    def test_that_moves_a_driver_classified_elsewhere(self):
        self.assert_stops(declared(["d9", "d10"], ["d8", "d9"]),
                          "d8 is classified 8th by F1DB")

    def test_that_names_nobody_in_the_race(self):
        self.assert_stops(declared(["d9", "d99"], ["d99", "d9"]), "no entry for d99")

    def test_with_an_empty_order(self):
        self.assert_stops(declared(["d11"], []), "at least one driver")

    def test_that_names_a_driver_twice(self):
        self.assert_stops(declared(["d9", "d10"], ["d10", "d10"]), "nobody twice")

    def test_whose_orders_are_the_same(self):
        self.assert_stops(declared(["d9", "d10"], ["d9", "d10"]), "are the same")

    def test_that_opens_with_a_driver_f1db_does_not_classify(self):
        self.assert_stops(declared(["d12", "d11"], ["d11", "d12"]),
                          "does not classify d12")

    def test_over_a_shared_place(self):
        # d10 shares ninth, so nobody is tenth and eleventh stands below.
        self.rows[9]["position"] = "9"
        self.assert_stops(declared(["d9", "d10"], ["d10", "d9"]),
                          "a place F1DB gives to two drivers or to none")

    def test_of_a_constructor_not_in_the_register(self):
        self.rows[8]["constructor_id"] = "t99"
        self.assert_stops(NINTH_OUT, "d9's constructor, t99")

    def test_of_a_race_after_the_table(self):
        self.snapshot("drivers", NINTH_OUT_DRIVERS, after=ROUND - 1)
        with self.assertRaises(SystemExit) as stop:
            self.file({(YEAR, ROUND): NINTH_OUT})
        self.assertIn("accounts for no points disagreement", str(stop.exception))

    def test_beside_another_that_explains_the_same_table(self):
        self.rows += [{**r, "round": str(ROUND + 1)} for r in self.rows]
        self.snapshot("drivers", NINTH_OUT_DRIVERS)
        with self.assertRaises(SystemExit) as stop:
            self.file({(YEAR, ROUND): NINTH_OUT, (YEAR, ROUND + 1): NINTH_OUT})
        self.assertIn("rounds 4 and 5 of 2030 each account", str(stop.exception))

    def test_with_no_source(self):
        self.assert_stops({**NINTH_OUT, "source": " "}, "no 'source'")

    def test_with_no_reason(self):
        self.assert_stops({**NINTH_OUT, "why": ""}, "no 'why'")

    def test_that_the_build_finds_by_itself(self):
        # d3's eleven seconds put him behind d2 and d1: without them he wins.
        self.rows = race_rows(penalty=("d3", 11))
        self.snapshot("drivers", {"d3": +10, "d1": -7, "d2": -3})
        self.snapshot("constructors", {"t2": +10, "t1": -10})
        self.file()
        self.assertEqual(self.faults(), [])
        self.con.execute("DELETE FROM discrepancies")
        with self.assertRaises(SystemExit) as stop:
            self.file({(YEAR, ROUND): declared(["d1", "d2", "d3"], ["d3", "d1", "d2"])})
        self.assertIn("finds the cause itself", str(stop.exception))


class TheCheckRefusesARecord(ASeason):
    def setUp(self):
        super().setUp()
        self.snapshot("drivers", NINTH_OUT_DRIVERS)
        self.snapshot("constructors", NINTH_OUT_TEAMS)

    def filed(self):
        self.file({(YEAR, ROUND): NINTH_OUT})
        self.assertEqual(self.faults(), [])

    def change(self, sql):
        self.assertGreater(self.con.execute(sql).rowcount, 0, sql)

    def test_with_no_cause_at_all(self):
        self.file()
        self.assert_fault("drivers and constructors net to zero and the rows do not "
                          "all cite one race (none)")

    def test_of_constructors_alone_with_no_cause(self):
        self.conflicts = [c for c in self.conflicts if c[1] == "constructors"]
        self.file()
        self.assert_fault("constructors net to zero")

    def test_whose_orders_are_another_change(self):
        self.filed()
        self.change("UPDATE discrepancies SET derived_value = "
                    "'Driver 11, Driver 10, Driver 9' WHERE kind = 'reclassification'")
        self.assert_fault("does not account for it")

    def test_whose_first_order_the_entries_do_not_hold(self):
        self.filed()
        self.change("UPDATE discrepancies SET stored_value = "
                    "'Driver 9, Driver 11, Driver 10' WHERE kind = 'reclassification'")
        self.assert_fault("an F1DB order the race entries do not hold")

    def test_whose_points_moved_since(self):
        self.filed()
        self.change("UPDATE discrepancies SET stored_value = '96' "
                    "WHERE kind = 'running-table' AND subject = 'Driver 9'")
        self.assert_fault("d9 -4, the orders give -2")

    def test_that_leaves_an_affected_entity_out(self):
        self.filed()
        self.change("DELETE FROM discrepancies "
                    "WHERE kind = 'running-table' AND subject = 'Team 5'")
        self.assert_fault("t5 +0, the orders give -1")

    def test_with_a_row_that_does_not_cite_the_race(self):
        self.filed()
        self.change("UPDATE discrepancies SET assessment = 'They differ.' "
                    "WHERE kind = 'running-table' AND subject = 'Driver 9'")
        self.assert_fault("do not all cite one race")

    def test_whose_race_row_is_closed(self):
        self.filed()
        self.change("UPDATE discrepancies SET status = 'resolved' "
                    "WHERE kind = 'reclassification'")
        self.assert_fault("carries no open finishing-order disagreement")

    def test_of_a_race_after_the_table(self):
        self.filed()
        self.change(f"UPDATE races SET round = {AFTER + 1} WHERE id = 77")
        self.change(f"UPDATE discrepancies SET subject = '{YEAR} round {AFTER + 1}' "
                    "WHERE kind = 'reclassification'")
        self.change("UPDATE discrepancies SET assessment = replace(assessment, "
                    f"'''{YEAR} round {ROUND}''', '''{YEAR} round {AFTER + 1}''') "
                    "WHERE kind = 'running-table'")
        self.assert_fault("it could follow")

    def test_of_a_race_no_points_row_cites(self):
        self.filed()
        self.change("DELETE FROM discrepancies WHERE kind = 'running-table'")
        self.assert_fault("no points row cites")

    def test_filed_under_another_race(self):
        self.filed()
        self.change("UPDATE discrepancies SET subject = '2030 round 3' "
                    "WHERE kind = 'reclassification'")
        self.assert_fault("is filed under '2030 round 3'")

    def test_that_is_not_the_one_declared(self):
        self.filed()
        self.declarations = {(YEAR, ROUND): declared(["d10", "d11"], ["d11", "d10"])}
        self.assert_fault("declared in RECLASSIFICATIONS and filed as")


class TheOrdersAreScoredFromTheEntries(ASeason):
    """verify.order_points, on each pair of orders it must not score."""

    def assert_unscored(self, held, other, words):
        change, why = verify.order_points(
            self.con, 77, *(", ".join(map(name, o)) for o in (held, other)))
        self.assertIsNone(change)
        self.assertIn(words, why)

    def test_a_pair_it_can_score(self):
        change, why = verify.order_points(
            self.con, 77, "Driver 9, Driver 10, Driver 11", "Driver 10, Driver 11")
        self.assertIsNone(why)
        self.assertEqual(change, {("drivers", "d9"): -2, ("drivers", "d10"): 1,
                                  ("drivers", "d11"): 1, ("constructors", "t5"): -1,
                                  ("constructors", "t6"): 1})

    def test_a_name_with_no_entry(self):
        self.assert_unscored(["d9", "d99"], ["d99", "d9"], "no entry in the race")

    def test_orders_that_are_the_same_or_repeat_a_name(self):
        for held, other in ((["d9", "d10"], ["d9", "d10"]),
                            (["d9", "d10"], ["d10", "d10"]),
                            (["d9", "d9"], ["d9", "d10"])):
            with self.subTest(held=held, other=other):
                self.assert_unscored(held, other, "two different orders")

    def test_points_not_established(self):
        self.con.execute("UPDATE race_entries SET points = NULL WHERE driver_id = 'd10'")
        self.assert_unscored(["d9", "d10"], ["d10", "d9"], "not established")

    def test_a_first_order_that_opens_unclassified(self):
        self.assert_unscored(["d12", "d11"], ["d11", "d12"], "do not hold")

    def test_a_shared_place(self):
        self.con.execute("UPDATE race_entries SET finish_position = 9 "
                         "WHERE driver_id = 'd8'")
        self.assert_unscored(["d9", "d10"], ["d10", "d9"], "do not hold")

    def test_a_driver_from_outside_the_first_order(self):
        self.assert_unscored(["d9", "d10"], ["d8", "d9"], "from a place outside")

    def test_finishers_below_left_out(self):
        self.assert_unscored(["d9", "d10"], ["d10"], "finishers below")

    def test_a_place_nobody_was_paid_for(self):
        self.con.execute("DELETE FROM race_entries WHERE driver_id = 'd11'")
        self.assert_unscored(["d10"], ["d12", "d10"], "nobody was paid for")


if __name__ == "__main__":
    unittest.main()
