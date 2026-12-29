"""A qualifying sheet that names one driver twice stops the build (CR-85, #998).

WHY THIS FILE EXISTS
    qualifying is keyed on (race, driver), and until CR-85 an INSERT OR
    IGNORE dropped a sheet's second row for a driver without a word: with
    Leclerc's P2 row relabelled as Verstappen's, the build published a sheet
    with no P2 and no Leclerc. These run the stage itself over a small sheet,
    so what is held is that the build refuses, not only that a helper would.

    python3 -m unittest tests.test_qualifying_repeats
"""
import io
import os
import sqlite3
import sys
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import build  # noqa: E402

FIELDS = ("year", "round", "position", "position_text", "driver_id", "constructor_id",
          "driver_number", "time", "q1", "q2", "q3", "gap", "interval", "laps")
REGISTER = {"ann": "ann", "bea": "bea", "bea-2": "bea"}


def row(place, driver, rnd="1"):
    return dict.fromkeys(FIELDS) | {"year": "2030", "round": rnd, "position": place,
                                    "position_text": place, "driver_id": driver}


def load(rows):
    """[(race, driver, place)] as the qualifying stage stores `rows`."""
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE constructors (id TEXT);
        CREATE TABLE race_entries (race_id INTEGER, driver_id TEXT, pole INTEGER);
        CREATE TABLE qualifying (race_id INTEGER, driver_id TEXT, constructor_id TEXT,
            position INTEGER, position_text TEXT, driver_number INTEGER, time TEXT, q1 TEXT,
            q2 TEXT, q3 TEXT, gap TEXT, interval TEXT, laps INTEGER, confidence TEXT,
            source TEXT, UNIQUE (race_id, driver_id));""")
    b = SimpleNamespace(cur=con.cursor(), f1db_drivers=REGISTER,
                        race_for=lambda year, rnd, what: rnd)
    with mock.patch.object(build.HV, "load_qualifying", lambda: rows), \
            mock.patch.object(build.HV, "constructor_for_f1db", lambda cid, year: None), \
            redirect_stdout(io.StringIO()):
        build._stage_24_qualifying(b)
    return con.execute("SELECT race_id, driver_id, position FROM qualifying "
                       "ORDER BY race_id, position").fetchall()


class QualifyingRepeats(unittest.TestCase):
    def test_a_sheet_of_different_drivers_is_stored(self):
        self.assertEqual(load([row("1", "ann"), row("2", "bea")]),
                         [(1, "ann", 1), (1, "bea", 2)])

    def test_one_driver_in_two_races_is_not_a_repeat(self):
        self.assertEqual(load([row("1", "ann"), row("1", "ann", rnd="2")]),
                         [(1, "ann", 1), (2, "ann", 1)])

    def test_a_driver_named_twice_stops_the_build_and_is_named(self):
        with self.assertRaises(SystemExit) as stop:
            load([row("1", "ann"), row("2", "ann"), row("3", "bea")])
        self.assertIn("2030 round 1", str(stop.exception))
        self.assertIn("ann at 1, 2", str(stop.exception))
        self.assertNotIn("bea", str(stop.exception))

    def test_two_f1db_drivers_read_as_one_stop_the_build(self):
        with self.assertRaises(SystemExit):
            load([row("1", "bea"), row("2", "bea-2")])

    def test_a_repeat_with_no_place_stops_the_build(self):
        with self.assertRaises(SystemExit):
            load([row("1", "ann"), row(None, "ann")])

    def test_drivers_the_register_does_not_hold_are_skipped_not_refused(self):
        self.assertEqual(load([row("1", "ann"), row("2", "new"), row("3", "new")]),
                         [(1, "ann", 1)])


if __name__ == "__main__":
    unittest.main()
