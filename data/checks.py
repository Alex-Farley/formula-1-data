# -*- coding: utf-8 -*-
"""
What each check compares, and the rows it compared (PM-15).

verify.py's checks are sentences. A sentence can say a check held; it cannot
say which rows it held for, or whether the thing it was held to came from
anywhere else. `checks` in f1.db says both, one row per column a check
constrains, and this is where the rows are declared. build.py writes them,
and the count of what each covers; verify.py collects the rows each check
really compared as it runs, and fails unless they are the rows `constrains`
returns (its last section). build.py writes the same answer on each row, as
`cross_checked` beside its confidence (PM-16).

    id              table.column.what_it_is_held_to
    name            the check, word for word as verify.py prints it
    tbl, field      the column whose value it constrains
    kind            'cross'        a second source gave the value and agreed
                    'arithmetic'   the database adds up
                    'referential'  an id names a row that exists
                    'temporal'     dates and seasons run in order
                    Only 'cross' is evidence about a VALUE: the rest hold
                    the database to itself, and a database can agree with
                    itself and be wrong throughout.
    value_source    for 'cross', the registry entry the stored value stands
                    on ...
    against_source  ... and the one it was compared with. Never the same
                    publisher: verify.py refuses two entries sharing a host.
    constrains      SQL returning the primary key of every row covered: the
                    rows where both sources gave the value AND THEY AGREE.
                    A row where they differ is not covered, and is in
                    `discrepancies` where the check files what it finds.
    note            what a reader of the row would otherwise get wrong

A check with no row here claims nothing. Most hold the database to itself, or
are about something other than a stored value - a licence, a document, a view.
A few do compare a value with a second source and are left out, so what this
list says a second source agreed with is a floor: leaving a check out can only
understate, and declaring one is the claim. Those known to be left out, and
why:

  races.f1db_layout_id      F1DB's length for the layout is held to the
                            register's within 0.15 km, and every difference
                            of 10 m or a turn to its discrepancies row, which
                            two layouts of the same figures both pass
  qualifying_formats        a period is held to whether F1DB's sheets carry
                            Q1 times, which settles knockout or not and
                            nothing else about the format
  race_weather_*            the report is of the race and the model is of the
                            day, so a dry race on a day with some rain is not
                            two sources agreeing
  drivers.born, .died       build.py fills a missing date from F1DB and
                            refuses a different one, and the row does not say
                            which of the two happened
  seasons.tyre_suppliers    the list was read against Wikipedia's table of tyre
                            makers and the row cites formula1.com, so no
                            entry is the one the value stands on
  drivers.entries, .starts, a figure is the source's on the day it was read, and
  .career_points            every one that differs from the count now is in
                            discrepancies; the row does not name the source
                            of each of the three
  race_entries.chassis_id,  build.py holds the entry lists' links to the car
  .constructor_id           articles, and to the constructors the race
                            harvest gives, and verify.py does not make either
                            comparison again
"""

# The season being run is left out wherever the season record - Wikipedia's
# season article, harvest/poles.txt - is one of the two sources. It lags F1DB
# by some races, build.py credits F1DB's own pole or fastest lap into the
# vacancy, and nothing in the row says that it did: comparing F1DB with
# itself is what this table exists not to count.
_SETTLED = "r.year < (SELECT MAX(year) FROM races WHERE status = 'completed')"

# A driver none of whose credits of a kind falls in the season being run, for
# the same reason, a column up: the total is only as independent as the
# credits it counts.
_NO_CREDIT_THIS_SEASON = """NOT EXISTS (
    SELECT 1 FROM race_entries e JOIN races r ON r.id = e.race_id
     WHERE e.driver_id = d.id AND e.{flag} = 1 AND NOT (""" + _SETTLED + """))"""

# drivers.<field> where the total `source_id` published equals the count.
_DRIVER_TOTAL = """SELECT d.id FROM drivers d
  JOIN claims c ON c.tbl = 'drivers' AND c.row_key = d.id AND c.field = '{field}_external'
 WHERE c.source_id = {source} AND CAST(c.value_given AS INTEGER) = d.{field}"""

_POLE_NAME = "pole and the fastest qualifier part company only where they should"
_CHAMPION_NAME = "every season's champion and runner-up match the final standings"
_SNAPSHOT_NAME = ("every points disagreement between the official snapshot and F1DB "
                  "is filed")
_TOTALS_NAME = ("every career total a source gives equals the race records' count, "
                "or the difference is filed")
_WINNER_NAME = ("every race winner is the one F1DB names, wherever F1DB has classified "
                "the race")
_LENGTH_NAME = "every length read from a formula1.com race page is F1DB's within 5 metres"

# The season's final table as F1DB gives it, which is what the seasons
# register is held to. 2025's final table is formula1.com's own, and the
# register cites formula1.com, so that year compares a publisher with itself.
_FINAL = """v_standings_final f ON f.year = s.year AND f.table_type = 'drivers'
       AND f.source LIKE '%f1db%'"""

# The winner a source other than F1DB established, in a race F1DB has rows for.
_WINNER = """SELECT id FROM race_entries e WHERE finish_position = 1 AND source_id = {source}
   AND EXISTS (SELECT 1 FROM race_entries f WHERE f.race_id = e.race_id AND f.source_id = 10)"""

# The official snapshot and F1DB's table after the same round, one entrant.
_SNAPSHOT = """FROM standings o JOIN standings f
    ON f.year = o.year AND f.table_type = o.table_type
   AND f.after_round = o.after_round AND f.basis = 'running' AND f.source_id = 10
   AND COALESCE(f.driver_id, f.constructor_id) = COALESCE(o.driver_id, o.constructor_id)
 WHERE o.basis = 'running' AND o.source_id = 7 AND ABS(f.points - o.points) <= 0.001"""

# (id, name, tbl, field, kind, value_source, against_source, constrains, note)
# The registry entries: 3 and 5 formula1.com, 6 its driver pages, 7 its
# results, 8 Wikipedia's season articles, 10 F1DB, 11 Wikipedia's car
# articles, 12 Jolpica.
CHECKS = [
    # ---------------------------------------------------------------- races
    ("race_entries.finish_position.season_article_winner_vs_f1db", _WINNER_NAME,
     "race_entries", "finish_position", "cross", 8, 10,
     _WINNER.format(source=8),
     "The winner's row and no other. The winner constrains which race a row "
     "describes, not where anybody else finished."),
    ("race_entries.finish_position.official_winner_vs_f1db", _WINNER_NAME,
     "race_entries", "finish_position", "cross", 7, 10,
     _WINNER.format(source=7),
     "The winner's row and no other, as above."),
    ("race_entries.pole.vs_f1db_qualifying", _POLE_NAME,
     "race_entries", "pole", "cross", 8, 10,
     f"""SELECT e.id FROM race_entries e JOIN races r ON r.id = e.race_id
  JOIN qualifying q ON q.race_id = e.race_id AND q.driver_id = e.driver_id
 WHERE e.pole = 1 AND q.position = 1 AND {_SETTLED}""",
     "The races where the pole-sitter was also the fastest qualifier. Where a "
     "penalty or a sprint set the grid the two name different drivers, both "
     "rightly, and neither is evidence for the other."),
    ("qualifying.position.vs_pole_record", _POLE_NAME,
     "qualifying", "position", "cross", 10, 8,
     f"""SELECT q.id FROM race_entries e JOIN races r ON r.id = e.race_id
  JOIN qualifying q ON q.race_id = e.race_id AND q.driver_id = e.driver_id
 WHERE e.pole = 1 AND q.position = 1 AND {_SETTLED}""",
     "First place on each sheet. Nothing held here from another source "
     "constrains second place or below, or any time on the sheet."),
    ("race_entries.grid.vs_pole_record",
     "the credited pole-sitter started elsewhere only in the one known race",
     "race_entries", "grid", "cross", 10, 8,
     f"""SELECT e.id FROM race_entries e JOIN races r ON r.id = e.race_id
 WHERE e.pole = 1 AND e.grid = 1 AND {_SETTLED}""",
     "First on the grid and no other slot."),
    ("race_entries.fastest_lap.vs_f1db",
     "every fastest lap the season record credits is F1DB's, or the disagreement is filed",
     "race_entries", "fastest_lap", "cross", 8, 10,
     f"""SELECT e.id FROM race_entries e JOIN races r ON r.id = e.race_id
 WHERE e.fastest_lap = 1 AND {_SETTLED}
   AND NOT EXISTS (SELECT 1 FROM discrepancies x
        WHERE x.kind = 'f1db-fastest-lap' AND x.row_key = CAST(e.race_id AS TEXT))""",
     "Who set it, not the time. The two races where F1DB has the lap shared with "
     "a driver the season record leaves out are open in discrepancies."),
    ("race_entries.fastest_lap.vs_lap_times",
     "the fastest lap derived from lap times matches the one already stored",
     "race_entries", "fastest_lap", "cross", 8, 12,
     """SELECT e.id FROM race_entries e WHERE e.fastest_lap = 1
   AND EXISTS (SELECT 1 FROM laps l WHERE l.race_id = e.race_id
        AND l.driver_id = e.driver_id AND l.is_fastest_lap = 1
        AND l.lap_seconds IS NOT NULL)""",
     "Covers nothing in the published database: per-lap times are Formula One "
     "Management's and `laps` ships empty, so this check passes there without "
     "comparing anything. It works on a local copy with the timing loaders."),

    # -------------------------------------------------------------- seasons
    ("seasons.drivers_champion.vs_f1db_standings", _CHAMPION_NAME,
     "seasons", "drivers_champion", "cross", 7, 10,
     f"""SELECT s.year FROM seasons s JOIN {_FINAL}
 WHERE f.position = 1 AND f.driver_id = s.drivers_champion""", None),
    ("seasons.champion_points.vs_f1db_standings", _CHAMPION_NAME,
     "seasons", "champion_points", "cross", 7, 10,
     f"""SELECT s.year FROM seasons s JOIN {_FINAL}
 WHERE f.position = 1 AND ABS(f.points - s.champion_points) <= 0.001""", None),
    ("seasons.runner_up.vs_f1db_standings", _CHAMPION_NAME,
     "seasons", "runner_up", "cross", 7, 10,
     f"""SELECT s.year FROM seasons s JOIN {_FINAL}
 WHERE f.position = 2 AND f.driver_id = s.runner_up""",
     "Who was second. The runner-up's points are not compared."),
    ("seasons.champion_wins.vs_race_winners",
     "champion_wins matches the race records in every season",
     "seasons", "champion_wins", "cross", 7, 8,
     """SELECT s.year FROM seasons s WHERE s.champion_wins =
   (SELECT COUNT(*) FROM race_entries e JOIN races r ON r.id = e.race_id
     WHERE r.year = s.year AND e.driver_id = s.drivers_champion
       AND e.finish_position = 1 AND e.source_id = 8)""",
     "To 2024. From 2025 the winners are formula1.com's, which is where the "
     "season's own figure is from."),
    ("standings.position.vs_seasons", _CHAMPION_NAME,
     "standings", "position", "cross", 10, 7,
     f"""SELECT f.id FROM seasons s JOIN {_FINAL}
 WHERE (f.position = 1 AND f.driver_id = s.drivers_champion)
    OR (f.position = 2 AND f.driver_id = s.runner_up)""",
     "The first two of each drivers' final table."),
    ("standings.points.vs_seasons", _CHAMPION_NAME,
     "standings", "points", "cross", 10, 7,
     f"""SELECT f.id FROM seasons s JOIN {_FINAL}
 WHERE f.position = 1 AND ABS(f.points - s.champion_points) <= 0.001""",
     "The champion's total in each drivers' final table."),
    ("standings.points.official_snapshot_vs_f1db", _SNAPSHOT_NAME,
     "standings", "points", "cross", 7, 10,
     "SELECT o.id " + _SNAPSHOT, None),
    ("standings.points.f1db_vs_official_snapshot", _SNAPSHOT_NAME,
     "standings", "points", "cross", 10, 7,
     "SELECT f.id " + _SNAPSHOT,
     "F1DB's running table after the one round the snapshot stands after."),

    # --------------------------------------------------------------- totals
    ("drivers.wins.vs_f1db_total", _TOTALS_NAME,
     "drivers", "wins", "cross", 8, 10,
     _DRIVER_TOTAL.format(field="wins", source=10) + """
   AND NOT EXISTS (SELECT 1 FROM race_entries e
        WHERE e.driver_id = d.id AND e.finish_position = 1 AND e.source_id = 10)""",
     "A count of winners the season articles name, and formula1.com from 2025. "
     "A driver with a win held on F1DB's word alone is left out."),
    ("drivers.poles.vs_f1db_total", _TOTALS_NAME,
     "drivers", "poles", "cross", 8, 10,
     _DRIVER_TOTAL.format(field="poles", source=10) + "\n   AND "
     + _NO_CREDIT_THIS_SEASON.format(flag="pole"), None),
    ("drivers.fastest_laps.vs_f1db_total", _TOTALS_NAME,
     "drivers", "fastest_laps", "cross", 8, 10,
     _DRIVER_TOTAL.format(field="fastest_laps", source=10) + "\n   AND "
     + _NO_CREDIT_THIS_SEASON.format(flag="fastest_lap"), None),
    ("drivers.wins.vs_official_total", _TOTALS_NAME,
     "drivers", "wins", "cross", 10, 6,
     _DRIVER_TOTAL.format(field="wins", source=6),
     "A count of winners F1DB names, whichever source each row cites."),
    ("drivers.poles.vs_official_total", _TOTALS_NAME,
     "drivers", "poles", "cross", 8, 6,
     _DRIVER_TOTAL.format(field="poles", source=6), None),
    ("drivers.podiums.vs_official_total",
     "no driver has fewer podiums than the official figure",
     "drivers", "podiums", "cross", 10, 6,
     _DRIVER_TOTAL.format(field="podiums", source=6),
     "The drivers whose count is the official figure exactly, not the ones it "
     "has since passed."),
    ("constructors.wins.vs_f1db_total",
     "every constructor still racing holds the win total F1DB publishes",
     "constructors", "wins", "cross", 8, 10,
     """SELECT c.id FROM constructors c WHERE (c.last_entry IS NULL OR c.active = 1)
   AND NOT EXISTS (SELECT 1 FROM race_entries e
        WHERE e.constructor_id = c.id AND e.finish_position = 1 AND e.source_id = 10)""",
     "A constructor still racing holds a count of its wins, so F1DB's total is "
     "a second one. A constructor with a win held on F1DB's word alone is left "
     "out."),

    # ----------------------------------------------------- cars and circuits
    ("chassis.published_wins.vs_race_records",
     "no chassis has more derived wins than its article publishes",
     "chassis", "published_wins", "cross", 11, 10,
     """SELECT c.id FROM chassis c WHERE c.published_wins = c.wins AND c.races > 0
   AND NOT EXISTS (SELECT 1 FROM race_entries e JOIN races r ON r.id = e.race_id
         LEFT JOIN season_entrants s ON s.year = r.year
                                    AND s.constructor_id = e.constructor_id
                                    AND s.chassis_ids IS NOT NULL
        WHERE e.chassis_id = c.id AND s.chassis_ids IS NOT c.id)""",
     "The chassis whose article gives exactly the wins counted here, and whose "
     "every entry was made in a season F1DB's lists give its constructor no "
     "other chassis. Where they give several, a car article may have said which "
     "was raced, and an article agreeing with an article is one source. The "
     "check itself refuses only a count above the article's; a count below it "
     "is not agreement."),
    ("chassis.aspiration.vs_f1db_engines",
     "every chassis's and car's aspiration agrees with an engine F1DB entered it with",
     "chassis", "aspiration", "cross", 11, 10,
     """SELECT c.id FROM chassis c WHERE EXISTS (SELECT 1 FROM season_entrants s
    WHERE instr('+' || s.chassis_ids || '+', '+' || c.id || '+')
      AND EXISTS (SELECT 1 FROM engines g WHERE g.aspiration = c.aspiration
           AND instr('+' || s.engine_ids || '+', '+' || g.id || '+')))""", None),
    ("cars.wins.vs_published_total",
     "fully linked cars match their published win total exactly",
     "cars", "wins", "cross", 10, 11,
     """SELECT c.id FROM cars c WHERE COALESCE(c.to_year, c.from_year) - c.from_year + 1 =
   (SELECT COUNT(*) FROM car_seasons s WHERE s.car_id = c.id AND s.corroborated = 1
       AND s.year BETWEEN c.from_year AND COALESCE(c.to_year, c.from_year))
   AND c.id <> 'alfa-158'""",
     "The cars F1DB's entry lists place in every season they raced, bar the "
     "Alfa Romeo 158, for which no published total is held. The totals are in "
     "data/cars.py and are not a column here."),
    ("circuits.length_km.weekend_page_vs_f1db", _LENGTH_NAME,
     "circuits", "length_km", "cross", 5, 10,
     "SELECT id FROM circuits WHERE source_id = 5", None),
    ("circuits.length_km.official_page_vs_f1db", _LENGTH_NAME,
     "circuits", "length_km", "cross", 3, 10,
     "SELECT id FROM circuits WHERE source_id = 3", None),
    ("season_entries.car_number.vs_f1db_number",
     "every entry number is the driver's permanent number, or the reigning champion's 1",
     "season_entries", "car_number", "cross", 3, 10,
     """SELECT e.id FROM season_entries e JOIN drivers d ON d.id = e.driver_id
 WHERE e.source_id = 3 AND e.car_number = d.permanent_number""",
     "The reigning champion's 1 is allowed by the rule and is not agreement."),

    # ------------------------------------------------------------- internal
    # The ones most easily read as more than they are. A total that equals a
    # count of this database's own rows says the count was done right.
    ("drivers.wins.sum", "every driver's wins, poles and fastest laps equal the race records",
     "drivers", "wins", "arithmetic", None, None, "SELECT id FROM drivers", None),
    ("drivers.poles.sum", "every driver's wins, poles and fastest laps equal the race records",
     "drivers", "poles", "arithmetic", None, None, "SELECT id FROM drivers", None),
    ("drivers.fastest_laps.sum",
     "every driver's wins, poles and fastest laps equal the race records",
     "drivers", "fastest_laps", "arithmetic", None, None, "SELECT id FROM drivers", None),
    ("constructors.wins.sum", "every constructor win total equals the number of races it won",
     "constructors", "wins", "arithmetic", None, None,
     "SELECT id FROM constructors WHERE wins IS NOT NULL",
     "Not a second source, though a team that has stopped holds a typed total: "
     "nothing records where that total was read."),
    ("circuits.gp_count.sum", "circuits.gp_count equals the races held there",
     "circuits", "gp_count", "arithmetic", None, None, "SELECT id FROM circuits", None),
    ("race_entries.constructor_id.in_its_seasons",
     "no entry is credited to a constructor that was not racing that season",
     "race_entries", "constructor_id", "temporal", None, None,
     """SELECT e.id FROM race_entries e JOIN constructors c ON c.id = e.constructor_id
 WHERE c.first_entry IS NOT NULL""", None),
    ("season_entrants.chassis_ids.registered",
     "every chassis and engine a season entrant lists is in its register",
     "season_entrants", "chassis_ids", "referential", None, None,
     "SELECT id FROM season_entrants WHERE chassis_ids IS NOT NULL",
     "F1DB's entry lists against F1DB's chassis register. The lists are what "
     "race_entries is held to, and no other source here constrains them."),
]

# The checks above that cover no row of the published database, with why. A
# check that compared nothing passes like any other, so one that comes to
# cover nothing without being named here fails the build - and so does one
# named here that has rows again.
COVERS_NOTHING = {
    "race_entries.fastest_lap.vs_lap_times":
        "laps is empty in the published database (AGENTS.md, [D-06])",
}

# The checks whose second source is a reading taken on one day, which later
# races overtake. A driver passes the total formula1.com gave him and the two
# no longer agree on it, so each of these comes to cover fewer rows and then
# none, on correct data and with nobody having changed anything. verify.py
# accepts a 0 from these and from no other check outside COVERS_NOTHING.
OVERTAKEN = {
    "drivers.wins.vs_official_total", "drivers.poles.vs_official_total",
    "drivers.podiums.vs_official_total",
    "standings.points.official_snapshot_vs_f1db",
    "standings.points.f1db_vs_official_snapshot",
}

# Columns whose value does not come from the source the row cites, so the
# row's source_id is not a test of value_source: a credit F1DB's row carries
# from the season record, a count over other rows, or a figure off the
# article spec_source names. On every other column verify.py holds each
# covered row's source_id to value_source.
NOT_THE_ROWS_SOURCE = {
    ("race_entries", "pole"): "the season record's credit, on a row F1DB may have given",
    ("race_entries", "fastest_lap"): "likewise",
    ("race_entries", "grid"): "F1DB's, on a row whose winner another source gave",
    ("drivers", "wins"): "a count of race_entries",
    ("drivers", "poles"): "a count of race_entries",
    ("drivers", "fastest_laps"): "a count of race_entries",
    ("drivers", "podiums"): "a count of race_entries",
    ("constructors", "wins"): "a count of race_entries",
    ("cars", "wins"): "a count of race_entries",
    ("chassis", "published_wins"): "the article spec_source names",
    ("chassis", "aspiration"): "the article spec_source names",
}
