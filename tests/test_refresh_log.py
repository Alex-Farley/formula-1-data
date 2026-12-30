"""What tools/refresh_log.py records of a refresh, and what may land (SD-23).

WHY THIS FILE EXISTS
    The line it writes is the only trace a refresh leaves on /changes and in
    the feed once the next one lands, and it is written with nobody watching.
    It fails quietly by counting the wrong thing: a build that renumbers its
    ids read as every row changing, or the new race's own rows read as
    corrections. And the file is JavaScript that a job holding no token hands
    to one that does, so problem() is a boundary, held here by what it
    refuses.

WHY DATABASES OF THEIR OWN
    The real f1.db moves with every refresh, as test_release_due.py says.
    The last class reads two committed files, and says why.

    python3 -m unittest tests.test_refresh_log
"""
import os
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tools import refresh_log as log  # noqa: E402

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE races (id INTEGER PRIMARY KEY, year INTEGER, round INTEGER, name_used TEXT,
                    date_iso TEXT);
CREATE TABLE race_entries (id INTEGER PRIMARY KEY, race_id INTEGER REFERENCES races(id),
                           driver_id TEXT, reason TEXT);
CREATE TABLE pit_stops (id INTEGER PRIMARY KEY, race_id INTEGER REFERENCES races(id),
                        driver_id TEXT, lap INTEGER);
CREATE TABLE standings (id INTEGER PRIMARY KEY, year INTEGER, after_round INTEGER,
                        driver_id TEXT, points REAL);
"""
META = [("id_stability_stable", "races, race_entries, pit_stops"), ("version", "2.27"),
        ("built", "2030-03-10")]
RACES = [(1, 2029, 9, "Abu Dhabi Grand Prix", "2029-12-02"),
         (2, 2030, 1, "Bahrain Grand Prix", "2030-03-02"),
         (3, 2030, 2, "São Paulo Grand Prix", "2030-03-09")]
ENTRIES = [(1, 1, "alpha", "Engine"), (2, 1, "beta", None), (3, 2, "alpha", None)]
STANDINGS = [(1, 2029, 9, "alpha", 25), (2, 2030, 1, "alpha", 25)]


class WhatARefreshMoved(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.old = self.write("old.db")

    def write(self, name, entries=ENTRIES, stops=(), standings=STANDINGS):
        path = os.path.join(self.dir.name, name)
        con = sqlite3.connect(path)
        con.executescript(SCHEMA)
        for table, rows in (("meta", META), ("races", RACES), ("race_entries", entries),
                            ("pit_stops", stops), ("standings", standings)):
            if rows:
                con.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * len(rows[0]))})", rows)
        con.commit()
        con.close()
        return path

    def test_a_new_result_is_named_and_its_own_rows_are_not_counted(self):
        new = self.write("new.db", ENTRIES + [(4, 3, "alpha", None), (5, 3, "beta", "Gearbox")],
                         [(1, 3, "alpha", 20)], STANDINGS + [(3, 2030, 2, "alpha", 50)])
        self.assertEqual(log.entry(self.old, new, "v2030.2.0"),
                         {"built": "2030-03-10", "version": "2.27", "f1db": "v2030.2.0",
                          "results": ["2030 São Paulo Grand Prix"], "moved": {}})

    def test_the_rows_of_other_races_are_counted_beside_it(self):
        new = self.write("new.db",
                         [(1, 1, "alpha", "Gearbox"), ENTRIES[1], ENTRIES[2], (4, 3, "beta", None)],
                         [(1, 1, "alpha", 20), (2, 1, "beta", 21)],
                         [(1, 2029, 9, "alpha", 18), (2, 2030, 1, "alpha", 18), (3, 2030, 2, "beta", 25)])
        found = log.entry(self.old, new, "v2030.2.0")
        self.assertEqual(found["results"], ["2030 São Paulo Grand Prix"])
        self.assertEqual(found["moved"], {"race_entries": 1, "pit_stops": 2, "standings": 2})

    def test_a_result_that_lands_in_two_parts_on_one_day_reads_as_one(self):
        # A hold (AF-90) keeps back part of a race and lifts the same day.
        # Whichever part lands first, none of it is another race's.
        rows = {"entries": ENTRIES + [(4, 3, "alpha", None)], "stops": [(1, 3, "alpha", 20)],
                "standings": STANDINGS + [(3, 2030, 2, "alpha", 50)]}
        whole = self.write("whole.db", **rows)
        at_once = log.recorded(module(), log.entry(self.old, whole, "v2030.2.0", module()))
        self.assertEqual(log.parse(at_once)[0]["moved"], {})
        for held in rows:
            with self.subTest(held=held):
                part = self.write(f"without-{held}.db", **{k: v for k, v in rows.items() if k != held})
                first = log.recorded(module(), log.entry(self.old, part, "v2030.2.0", module()))
                self.assertEqual(log.recorded(first, log.entry(part, whole, "v2030.2.0", first)), at_once)

    def test_a_result_that_arrives_after_a_later_round_s_takes_its_standings_with_it(self):
        later = [e for e in ENTRIES if e[1] != 2] + [(4, 3, "alpha", None)]
        old = self.write("later.db", later, standings=[STANDINGS[0], (3, 2030, 2, "alpha", 25)])
        new = self.write("both.db", later + [(3, 2, "alpha", None)],
                         standings=[STANDINGS[0], (2, 2030, 1, "alpha", 25), (3, 2030, 2, "alpha", 50)])
        found = log.entry(old, new, "v2030.2.0")
        self.assertEqual((found["results"], found["moved"]), (["2030 Bahrain Grand Prix"], {}))

    def test_a_removed_row_counts(self):
        new = self.write("new.db", [ENTRIES[0], ENTRIES[2]])
        self.assertEqual(log.moved(self.old, new), {"race_entries": 1})

    def test_ids_renumbered_are_not_a_change(self):
        new = self.write("new.db", [(id_ + 100, *rest) for id_, *rest in ENTRIES])
        self.assertEqual(log.moved(self.old, new), {})


def entry(day, results=(), moved=None, version="2.27"):
    return {"built": day, "version": version, "f1db": "v2030.1.0", "results": list(results),
            "moved": moved or {}}


def module(*entries):
    return "\n".join(["/** Prose. */", log.OPEN, *map(log.line, entries), log.CLOSE, ""])


class TheListItIsRecordedIn(unittest.TestCase):
    def test_the_newest_goes_on_top(self):
        old = module(entry("2030-01-01"))
        new = log.recorded(old, entry("2030-01-08", ["2030 São Paulo Grand Prix"]))
        self.assertEqual(new, module(entry("2030-01-08", ["2030 São Paulo Grand Prix"]), entry("2030-01-01")))
        self.assertIsNone(log.problem(new, old))

    def test_the_first_goes_in_an_empty_list(self):
        self.assertEqual(log.recorded(module(), entry("2030-01-01")), module(entry("2030-01-01")))

    def test_the_oldest_leaves_a_full_window(self):
        full = [entry(f"2030-01-{day:02d}") for day in range(log.WINDOW, 0, -1)]
        old = module(*full)
        new = log.recorded(old, entry("2030-02-01"))
        self.assertEqual(new, module(entry("2030-02-01"), *full[:-1]))
        self.assertEqual(len(log.parse(new)), log.WINDOW)
        self.assertIsNone(log.problem(new, old))

    def test_a_second_refresh_on_one_day_adds_to_the_first(self):
        old = module(entry("2030-01-08", ["2030 A Grand Prix"], {"pit_stops": 2, "standings": 1}),
                     entry("2030-01-01"))
        new = log.recorded(old, entry("2030-01-08", ["2030 B Grand Prix"], {"race_entries": 3, "pit_stops": 1}))
        self.assertEqual(new, module(
            entry("2030-01-08", ["2030 A Grand Prix", "2030 B Grand Prix"],
                  {"race_entries": 3, "pit_stops": 3, "standings": 1}), entry("2030-01-01")))
        self.assertIsNone(log.problem(new, old))

    def test_a_line_that_could_not_land_is_not_written(self):
        with self.assertRaises(SystemExit):
            log.recorded(module(), entry("2030-01-01", ["2030 <b>Grand Prix"]))


class WhatMayLand(unittest.TestCase):
    OLD = module(entry("2030-01-08"), entry("2030-01-01"))

    def refused(self, new):
        self.assertIsNotNone(log.problem(new, self.OLD), new)

    def test_text_outside_the_list(self):
        self.refused(self.OLD.replace("Prose", "Other prose"))
        self.refused(log.recorded(self.OLD, entry("2030-01-15")) + "\nalert(1)")

    def test_a_refresh_already_recorded(self):
        self.refused(module(entry("2030-01-15"), entry("2030-01-08", ["2030 Forged Grand Prix"]), entry("2030-01-01")))
        self.refused(module(entry("2030-01-15"), entry("2030-01-08")))
        self.refused(module(entry("2030-01-01")))
        self.refused(module())
        self.refused(module(entry("2030-01-22"), entry("2030-01-15"), entry("2030-01-08"), entry("2030-01-01")))

    def test_the_day_s_first_refresh_is_added_to_and_not_rewritten(self):
        top = entry("2030-01-08", ["2030 A Grand Prix"], {"pit_stops": 2})
        old = module(top, entry("2030-01-01"))
        for results, counts, lands in (
                (["2030 A Grand Prix", "2030 B Grand Prix"], {"pit_stops": 3}, True),
                (["2030 Forged Grand Prix"], {"pit_stops": 2}, False),
                ([], {"pit_stops": 2}, False),
                (["2030 A Grand Prix"], {"pit_stops": 1}, False),
                (["2030 A Grand Prix"], {}, False)):
            with self.subTest(results=results, counts=counts):
                new = module(entry("2030-01-08", results, counts), entry("2030-01-01"))
                self.assertEqual(log.problem(new, old) is None, lands)

    def test_a_line_that_is_not_the_data_the_tool_writes(self):
        good = log.line(entry("2030-01-15", ["2030 A Grand Prix"], {"practice": 2}))
        self.assertIsNone(log.problem(self.OLD.replace(log.OPEN, f"{log.OPEN}\n{good}"), self.OLD))
        for bad in ("  alert(1),",
                    good + " // and more",
                    good.replace('"2030-01-15"', "new Date()"),
                    good.replace("2030 A Grand Prix", "2030 <script>"),
                    good.replace('"practice": 2', '"practice": true'),
                    good.replace('"practice": 2', '"practice": -2'),
                    good.replace('"practice": 2', f'"practice": {log.MOST_ROWS + 1}'),
                    good.replace("2030-01-15", "2030-99-99"),
                    log.line(entry("2030-01-15", ["2030 A Grand Prix"] * (log.MOST_RACES + 1))),
                    good.replace('"practice"', '"__proto__"'),
                    good.replace('"moved": {', '"extra": 1, "moved": {'),
                    good.replace('"version": "2.27", ', ""),
                    good.replace('["2030 A Grand Prix"]', '"2030 A Grand Prix"'),
                    good.replace('"v2030.1.0"', "1"),
                    "  [],"):
            with self.subTest(line=bad):
                self.assertNotEqual(bad, good)
                self.refused(self.OLD.replace(log.OPEN, f"{log.OPEN}\n{bad}"))


class TheCommittedRecord(unittest.TestCase):
    """The harvest and the record beside it, both sources: a refresh landed by
    hand, which does not run refresh.yml, has to have run the tool too."""

    def test_the_newest_line_is_the_harvest_s_f1db_release(self):
        with open(os.path.join(ROOT, log.FILE), encoding="utf-8") as f:
            entries = log.parse(f.read())
        with open(os.path.join(ROOT, log.STAMPED), encoding="utf-8") as f:
            release = log.stamp(f.read())
        self.assertEqual(entries[0]["f1db"], release,
                         "the harvest is from a release the record does not have: with the refresh "
                         "built, run tools/refresh_log.py (--since the commit before it, once committed)")

    def test_every_line_is_one_the_tool_writes(self):
        with open(os.path.join(ROOT, log.FILE), encoding="utf-8") as f:
            rows = log.split(f.read())[1]
        self.assertEqual([row for row in rows if log._valid(row) is None], [])


if __name__ == "__main__":
    unittest.main()
