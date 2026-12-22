# -*- coding: utf-8 -*-
"""
How tools/wikichassis_fetch.py reads a car article's results table (PM-09).

WHY THIS FILE EXISTS
    The harvest runs only against the live API, and the committed file shows
    what it read, not what it would make of a table laid out another way. The
    round of every cell is taken from the race its column header links to,
    never from the column's position, and a header that links to no round is
    refused with every cell under it; a non-championship table is never read.
    Each of those is a way for a result to land on the wrong round, and the
    build's agreement check would only catch it where the results differ.

    python3 -m unittest discover -s tests
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "tools"))

import wikichassis_fetch as WC  # noqa: E402

# (year, folded race name) -> round, as main() builds it from races.txt.
ROUNDS = {(1970, "south african grand prix"): 1,
          (1970, "spanish grand prix"): 2,
          (1970, "monaco grand prix"): 3,
          (1970, "belgian grand prix"): 4}

TABLE = """
==Complete Formula One World Championship results==
{| class="wikitable"
|-
! Year
! Chassis
! Entrant
! Drivers
! 1
! 2
! 3
! Points
|-
!rowspan="4"| {{F1|1970}}
|rowspan="4"| [[Lotus 49C|49C]]<br>[[Lotus 72C|72C]]
|rowspan="4"| [[Team Lotus]]
|
| [[1970 South African Grand Prix|RSA]]
| [[1970 Monaco Grand Prix|MON]]
| [[1970 Belgian Grand Prix|BEL]]
|rowspan="4"| 59
|-
| [[Jochen Rindt]]
|style="background:#efcfff;"| Ret
|style="background:#ffffbf;"| '''1'''{{ref|a|1}}
|
|-
| [[John Miles (racing driver)|John Miles]]
|
| DNQ
| style="background:#efcfff;" | Ret
|-
| [[Jack Fairman]]<br>[[Stirling Moss]]
| 4
|
|
|}

==Non-championship results==
{| class="wikitable"
|-
! Year
! Drivers
! 1
|-
! {{F1|1970}}
|
| [[1970 Spanish Grand Prix|ESP]]
|-
| [[Jochen Rindt]]
| 1
|}
"""


class ReadArticle(unittest.TestCase):

    def setUp(self):
        self.log = []
        self.rows = WC.read_article("Lotus 49", TABLE, ROUNDS, self.log)

    def test_the_round_is_the_race_the_header_links_to(self):
        # The second column links to Monaco, round 3, not round 2: a table
        # that leaves out a race the car did not run moves its columns.
        self.assertIn((1970, 3, "Jochen Rindt", "49C; 72C", "1"), self.rows)
        self.assertIn((1970, 1, "Jochen Rindt", "49C; 72C", "Ret"), self.rows)
        self.assertIn((1970, 4, "John Miles", "49C; 72C", "Ret"), self.rows)
        self.assertNotIn(2, {r[1] for r in self.rows})

    def test_a_blank_cell_is_no_row(self):
        self.assertFalse([r for r in self.rows
                          if r[2] == "Jochen Rindt" and r[1] == 4])

    def test_a_shared_drive_names_both(self):
        self.assertIn((1970, 1, "Jack Fairman; Stirling Moss", "49C; 72C", "4"),
                      self.rows)

    def test_the_non_championship_table_is_not_read(self):
        # Its race is a 1970 round here, so only the heading keeps it out.
        self.assertEqual(len(self.rows), 5, self.rows)

    def test_a_header_naming_no_round_is_refused(self):
        rounds = dict(ROUNDS)
        del rounds[(1970, "monaco grand prix")]
        log = []
        rows = WC.read_article("Lotus 49", TABLE, rounds, log)
        self.assertNotIn(3, {r[1] for r in rows})
        self.assertTrue(any("1970 Monaco Grand Prix" in line for line in log), log)


if __name__ == "__main__":
    unittest.main()
