"""
What the career-totals fetch accepts from F1DB's released CSV, offline.

F1DB leaves `bestStartingGridPosition` blank for a driver who never had a
place on a grid, and that blank has to arrive as one (PD-45, #520); a blank
count is a file that changed shape, and stops the fetch.
"""
import io
import os
import sys
import unittest
import zipfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import f1db_totals_fetch as T  # noqa: E402

COLUMNS = ["id"] + [c for _f, c in T.FIELDS]


def zipped(*rows):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(T.MEMBER, "\n".join(",".join(r) for r in (COLUMNS, *rows)) + "\n")
    return out.getvalue()


class TotalRows(unittest.TestCase):
    def test_the_figures_come_in_the_order_the_file_states(self):
        self.assertEqual(T.total_rows(zipped(["a-driver", "1", "2", "3", "4", "500"])),
                         ["a-driver|1|2|3|4|500"])

    def test_no_place_on_a_grid_is_a_blank_and_not_a_nought(self):
        self.assertEqual(T.total_rows(zipped(["a-driver", "0", "0", "0", "", "0"])),
                         ["a-driver|0|0|0||0"])

    def test_a_blank_count_is_refused(self):
        for i, (field, _c) in enumerate(T.FIELDS, 1):
            if field in T.MAY_BE_BLANK:
                continue
            row = ["a-driver", "0", "0", "0", "1", "0"]
            row[i] = ""
            with self.subTest(field=field), self.assertRaises(SystemExit):
                T.total_rows(zipped(row))


if __name__ == "__main__":
    unittest.main()
