"""verify.py's licence section, shown classing an archived page by its publisher.

WHY THIS FILE EXISTS
    WK-07 cites Sporting Regulations issues the FIA has taken down, at the
    Internet Archive's copies of the FIA's own addresses. A citation's class
    is read from its host, and web.archive.org holds copies of everybody's
    pages, so the class has to come from the archived address: if the
    archive's host ever carried one, a page of a source classed `no` could be
    cited through it. Each test copies f1.db, points one row at an archived
    address and runs that section as a separate process.

    python3 -m unittest tests.test_archived_source
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, "verify.py")
SOURCE_DB = os.path.join(ROOT, "f1.db")
ARCHIVE = "https://web.archive.org/web/20050119232202/"


class AnArchivedPageIsItsPublishers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lapledger-archive-")
        self.db = os.path.join(self.tmp, "f1.db")
        shutil.copyfile(SOURCE_DB, self.db)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def cite(self, address):
        """Point one row at `address`; source_id goes, as it was the old one's."""
        con = sqlite3.connect(self.db)
        con.execute("PRAGMA foreign_keys=OFF")
        con.execute("UPDATE regulation_limits SET source = ?, source_id = NULL WHERE id = "
                    "(SELECT MIN(id) FROM regulation_limits)", (ARCHIVE + address,))
        con.commit()
        con.close()

    def run_section(self):
        env = {k: v for k, v in os.environ.items() if k != "F1_LOCAL_TIMING"}
        proc = subprocess.run(
            [sys.executable, VERIFY, "--only", "redistribution", "--quiet", "--db", self.db],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=120, check=False)
        return proc.returncode, proc.stdout + proc.stderr

    def assertRefused(self, check_name):
        code, out = self.run_section()
        self.assertEqual(code, 1, f"the section passed a database it must refuse:\n{out}")
        self.assertIn(f"[FAIL] {check_name}", out)

    def test_an_archived_fia_page_passes(self):
        self.cite("http://www.fia.com/resources/documents/1195189551__F1_Sport_Reg_a.pdf")
        code, out = self.run_section()
        self.assertEqual(code, 0, out)

    def test_an_archived_page_of_an_unregistered_site_is_unclassified(self):
        self.cite("http://example.com/2005_F1_Sporting_Regulations.pdf")
        self.assertRefused("every cited source is one the registry classifies")

    def test_an_archived_page_of_a_forbidden_source_is_forbidden(self):
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO source_registry (id, priority, source, url, redistributable, "
                    "share_alike, attribution_required, domains) VALUES "
                    "(999, 999, 'A forbidden site', 'https://forbidden.example', 'no', 0, 0, "
                    "'forbidden.example')")
        con.commit()
        con.close()
        self.cite("http://www.forbidden.example/page")
        self.assertRefused("no row cites a source that may not be redistributed")


if __name__ == "__main__":
    unittest.main()
