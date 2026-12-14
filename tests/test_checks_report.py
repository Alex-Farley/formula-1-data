"""checks.txt, the list of every check's result the site serves (AF-02).

WHY THIS FILE EXISTS
    verify.py writes checks.txt under --write-checks and, on any other full
    run, fails when the committed copy is not the list that run produced.
    Every build since has been against a copy that matches, so a comparison
    that passed whatever it was given would read exactly like one that
    works. These tests hand served_checks a stale list and a missing one and
    see each refused, see a written list pass, see F1_LOCAL_TIMING keep a
    list from being written, and hold the format to what the file promises
    a reader. No test here reads f1.db or the committed checks.txt.

    python3 -m unittest tests.test_checks_report
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import verify

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

RESULTS = [
    ("REFERENTIAL INTEGRITY", "PASS", "foreign keys resolve", "0 orphans"),
    ("REFERENTIAL INTEGRITY", "WARN", "every circuit has hosted a race", "1 with\nnone"),
    ("COVERAGE", "FAIL", "every season present", "1951"),
    ("COVERAGE", "PASS", "no constructors' champion before 1958", ""),
]


class TheList(unittest.TestCase):
    def setUp(self):
        self.text = verify.checks_report(RESULTS, "9.9", "2099-12-31")
        self.lines = self.text.split("\n")

    def test_the_header_names_the_build_and_counts_each_result(self):
        self.assertEqual(self.lines[0], "Lap Ledger: what verify.py said of f1.db v9.9, built 2099-12-31")
        self.assertEqual(self.lines[1], "4 checks: 2 passed, 1 warned, 1 failed.")

    def test_each_heading_once_above_its_checks_in_run_order(self):
        body = self.lines[self.lines.index("REFERENTIAL INTEGRITY"):]
        self.assertEqual(body, [
            "REFERENTIAL INTEGRITY",
            "  PASS  foreign keys resolve",
            "  WARN  every circuit has hosted a race — 1 with none",
            "",
            "COVERAGE",
            "  FAIL  every season present — 1951",
            "  PASS  no constructors' champion before 1958",
            "",
        ])

    def test_a_pass_carries_no_detail(self):
        # The detail beside a PASS is a count that would move the file on
        # every data change; only what a check that did not hold found is kept.
        self.assertNotIn("0 orphans", self.text)


class TheComparison(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "checks.txt")
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE meta (key TEXT, value TEXT)")
        con.executemany("INSERT INTO meta VALUES (?, ?)", [("version", "9.9"), ("built", "2099-12-31")])
        self.patches = [
            mock.patch.object(verify, "con", con),
            mock.patch.object(verify, "CHECKS", self.path),
            mock.patch.object(verify, "RESULTS", list(RESULTS)),
            mock.patch.object(verify, "fails", []),
            mock.patch.object(verify, "warns", []),
            mock.patch.object(verify, "LOCAL_TIMING", False),
            mock.patch("builtins.print"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.dir.cleanup()

    def test_a_missing_list_fails(self):
        verify.served_checks(write=False)
        self.assertEqual(len(verify.fails), 1)

    def test_a_stale_list_fails(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(verify.checks_report(RESULTS[:-1], "9.9", "2099-12-31"))
        verify.served_checks(write=False)
        self.assertEqual(len(verify.fails), 1)

    def test_the_list_written_is_the_list_held(self):
        verify.served_checks(write=True)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(f.read(), verify.checks_report(RESULTS, "9.9", "2099-12-31"))
        verify.served_checks(write=False)
        self.assertEqual(verify.fails, [])

    def test_local_timing_writes_nothing_and_only_warns(self):
        with mock.patch.object(verify, "LOCAL_TIMING", True):
            verify.served_checks(write=True)
            self.assertFalse(os.path.exists(self.path))
            verify.served_checks(write=False)
        self.assertEqual((len(verify.fails), len(verify.warns)), (0, 1))


class OnlyAFullRunWrites(unittest.TestCase):
    def test_a_subset_is_refused(self):
        for extra in (["--only", "coverage"], ["--redistribution-only"],
                      ["--db", os.path.join(ROOT, "f1.db")]):
            with self.subTest(extra=extra):
                r = subprocess.run([sys.executable, os.path.join(ROOT, "verify.py"),
                                    "--write-checks", *extra],
                                   capture_output=True, text=True, check=False)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("--write-checks needs a full run", r.stderr)


if __name__ == "__main__":
    unittest.main()
