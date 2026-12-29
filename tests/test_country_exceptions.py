"""A country exception is accepted in the column it was declared for, only (CR-97).

WHY THIS FILE EXISTS
    COUNTRY_EXCEPTIONS was one set read by every column normalise_countries
    holds to the registry, so a value declared for one was accepted in all of
    them: a driver could carry "Italy/Switzerland", declared for a person's
    nationality, and keep whatever nationality_code was typed beside it. No
    row in the data does that, so a build cannot show the refusal working.
    These tests put each exception in each column and see it refused in every
    one but its own.

    python3 -m unittest tests.test_country_exceptions
"""
import contextlib
import io
import sqlite3
import unittest

import build


def held(table, column, value, code=None):
    """A database of the held columns alone, one value in one of them."""
    con = sqlite3.connect(":memory:")
    cur = con.cursor()
    tables = {}
    for t, c in build.COUNTRY_COLUMNS:
        tables.setdefault(t, []).append(c)
    tables["drivers"].append("nationality_code")
    for t, columns in tables.items():
        cur.execute(f"CREATE TABLE {t} ({', '.join(columns)})")
    cur.execute(f"INSERT INTO {table} ({column}) VALUES (?)", (value,))
    if code is not None:
        cur.execute("UPDATE drivers SET nationality_code = ?", (code,))
    return cur


def normalise(cur):
    with contextlib.redirect_stdout(io.StringIO()):
        build.normalise_countries(cur)


class CountryExceptions(unittest.TestCase):
    def test_every_exception_names_a_held_column(self):
        # one declared for a column nothing holds would excuse nothing
        self.assertTrue(build.COUNTRY_EXCEPTIONS)
        self.assertLessEqual(set(build.COUNTRY_EXCEPTIONS),
                             set(build.COUNTRY_COLUMNS))

    def test_accepted_in_its_own_column_and_refused_in_the_rest(self):
        for own, values in build.COUNTRY_EXCEPTIONS.items():
            for value in values:
                for table, column in build.COUNTRY_COLUMNS:
                    accepted = value in build.COUNTRY_EXCEPTIONS.get(
                        (table, column), {})
                    self.assertTrue(accepted or (table, column) != own)
                    with self.subTest(value=value, column=f"{table}.{column}"):
                        cur = held(table, column, value)
                        if accepted:
                            normalise(cur)
                            self.assertEqual(cur.execute(
                                f"SELECT {column} FROM {table}").fetchall(),
                                [(value,)])
                        else:
                            with self.assertRaises(SystemExit) as refused:
                                normalise(cur)
                            self.assertIn(f"{table}.{column} holds {value!r}",
                                          str(refused.exception))

    def test_each_half_of_a_dual_is_spelled_one_way(self):
        # "Italy/UK" stood beside "Austria/United Kingdom" until CR-98. A
        # half is a registry name, bar the one short form build.py declares.
        registry = {name for _id, name, _a3, _dem
                    in build.HV.load_f1db_countries()}
        duals = [value for values in build.COUNTRY_EXCEPTIONS.values()
                 for value in values if "/" in value]
        self.assertTrue(duals)
        spelled = (registry - {"United States of America"}) | {"United States"}
        for value in duals:
            for half in value.split("/"):
                with self.subTest(value=value, half=half):
                    self.assertIn(half, spelled)

    def test_a_driver_cannot_carry_a_persons_exception(self):
        # the case the item was filed on, spelled out rather than derived
        with self.assertRaises(SystemExit):
            normalise(held("drivers", "nationality", "Italy/Switzerland", "XXX"))
        normalise(held("personnel", "nationality", "Italy/Switzerland"))

    def test_the_code_is_kept_for_a_drivers_exception_and_reset_otherwise(self):
        for nationality, typed, want in (("Rhodesia", "RHO", "RHO"),
                                         ("Germany", "GER", "DEU")):
            with self.subTest(nationality=nationality):
                cur = held("drivers", "nationality", nationality, typed)
                normalise(cur)
                self.assertEqual(
                    cur.execute("SELECT nationality_code FROM drivers").fetchall(),
                    [(want,)])


if __name__ == "__main__":
    unittest.main()
