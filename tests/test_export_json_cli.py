"""export_json.py reads its arguments before it opens or writes anything.

WHY THIS FILE EXISTS
    `python3 export_json.py --help` once ignored the flag and ran the whole
    export, writing f1_database.json - some 25 MB, gitignored - into the
    checkout of whoever asked for the usage text (CR-107). The script is run
    here from a copy in an empty directory, with no f1.db beside it: had it
    got as far as sqlite3.connect, that call would have created an empty f1.db
    there, so "nothing was written" is checked on the directory itself.

    It also had no licence refusal, so on a local copy a loader had written
    into it exported the loader's rows (CR-66). Each refusal test runs it
    beside a copy of f1.db with ONE thing planted, and asserts that it names
    the table and leaves no JSON behind.

    And the full export carried fia_regulation_issues_2026, read from `meta`
    keys nothing wrote, so every release that had the file shipped the key as
    {} (CR-106). A key may be empty only where it is a table that is.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ArgumentsComeFirst(unittest.TestCase):
    def run_copy(self, *args):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy(os.path.join(ROOT, "export_json.py"), tmp)
            done = subprocess.run([sys.executable, os.path.join(tmp, "export_json.py"), *args],
                                  capture_output=True, text=True, check=False)
            return done, sorted(os.listdir(tmp))

    def test_help_prints_the_usage_and_writes_nothing(self):
        done, left = self.run_copy("--help")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("usage: export_json.py", done.stdout)
        self.assertIn("--compat", done.stdout)
        self.assertEqual(left, ["export_json.py"])

    def test_an_argument_it_does_not_take_is_refused_before_any_write(self):
        done, left = self.run_copy("--compact")
        self.assertEqual(done.returncode, 2)
        self.assertIn("unrecognized arguments: --compact", done.stderr)
        self.assertEqual(left, ["export_json.py"])


class NothingIsExportedEmpty(unittest.TestCase):
    def test_a_key_is_empty_only_where_its_table_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "tools"))
            shutil.copy(os.path.join(ROOT, "export_json.py"), tmp)
            shutil.copy(os.path.join(ROOT, "tools", "publishable.py"),
                        os.path.join(tmp, "tools"))
            shutil.copy(os.path.join(ROOT, "f1.db"), tmp)
            done = subprocess.run([sys.executable, os.path.join(tmp, "export_json.py")],
                                  capture_output=True, text=True, check=False)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            with open(os.path.join(tmp, "f1_database.json"), encoding="utf-8") as f:
                out = json.load(f)
            con = sqlite3.connect(os.path.join(tmp, "f1.db"))
            tables = {r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'")}
            empty = {t for t in tables & set(out)
                     if not con.execute(f"SELECT EXISTS (SELECT 1 FROM {t})").fetchone()[0]}
            con.close()
        self.assertIn("races", out)
        self.assertEqual({k for k, v in out.items() if not v}, empty)


class ALocalCopyIsRefused(unittest.TestCase):
    def assertRefused(self, table, why, sql):
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "tools"))
            shutil.copy(os.path.join(ROOT, "export_json.py"), tmp)
            shutil.copy(os.path.join(ROOT, "tools", "publishable.py"),
                        os.path.join(tmp, "tools"))
            shutil.copy(os.path.join(ROOT, "f1.db"), tmp)
            con = sqlite3.connect(os.path.join(tmp, "f1.db"))
            planted = con.execute(sql).rowcount
            con.commit()
            con.close()
            self.assertEqual(planted, 1, "the test planted nothing")
            done = subprocess.run([sys.executable, os.path.join(tmp, "export_json.py"),
                                   "--compat"], capture_output=True, text=True, check=False)
            left = [f for f in os.listdir(tmp) if f.endswith(".json")]
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(f"REFUSED: {table} holds", done.stderr)
        # The rule's own words: a planted lap also cites a source with no
        # stored id, so the table's name alone would not say which rule fired.
        self.assertIn(why, done.stderr)
        self.assertEqual(left, [])

    def test_a_lap_of_fom_owned_timing(self):
        self.assertRefused("laps", "FOM-owned timing", """INSERT INTO laps (race_id, driver_key, lap_number, source)
            VALUES ((SELECT MIN(id) FROM races), 'x', 1, 'fastf1')""")

    def test_a_race_entry_a_loader_re_cited(self):
        self.assertRefused("race_entries", "a source that may not be passed on", """
            UPDATE race_entries SET source_id = NULL,
            source = 'https://api.jolpi.ca/ergast/f1/2024/results/'
            WHERE id = (SELECT MAX(id) FROM race_entries)""")

    def test_a_merged_odbl_centreline(self):
        self.assertRefused("circuit_geometry", "OpenStreetMap centrelines", """
            INSERT INTO circuit_geometry (circuit_id, wikidata_id, osm_relation,
                centreline, measured_km, published_km, delta_pct)
            VALUES ('monza', 'Q171400', 1, '{}', 5.7, 5.793, -1.6)""")

    def test_a_position_read_from_jolpica(self):
        # CR-65: the row cites nothing, so only its kind gives it away.
        self.assertRefused("discrepancies", "read from Jolpica-F1", """
            INSERT INTO discrepancies (key, kind, subject,
            tbl, row_key, field, stored_value, derived_value, assessment)
            VALUES ('planted', 'jolpica-result', 'x', 'race_entries', '1|x',
                    'finish_position', '1', '2', 'x')""")


if __name__ == "__main__":
    unittest.main()
