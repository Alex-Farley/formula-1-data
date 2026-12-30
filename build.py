#!/usr/bin/env python3
"""
Build f1.db from schema.sql and the data modules.

    python3 build.py

Idempotent: deletes and rebuilds the database each run.
"""
import html
import importlib
import json
import math
import os
import re
import sqlite3
import struct
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from data import seasons as S      # noqa: E402
from data import drivers as D      # noqa: E402
from data import teams as T        # noqa: E402
from data import circuits as C     # noqa: E402
from data import technical as X    # noqa: E402
from data import current as N      # noqa: E402
from data import people as P       # noqa: E402
from data import harvest as HV     # noqa: E402
from data import events as EV      # noqa: E402
from data import cars as CR        # noqa: E402
from data import radio as RA       # noqa: E402
from data import results as RS     # noqa: E402
from data import sessions as SS    # noqa: E402
from data import checks as K       # noqa: E402


def _tool(name):
    """A module from tools/, imported from beside this file. The directory
    goes on sys.path once, however many times a stage asks."""
    tools = os.path.join(HERE, "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    return importlib.import_module(name)


def _prose_figures():
    """tools/prose_figures.py, imported from beside this file."""
    return _tool("prose_figures")


def _standings_rule():
    """tools/standings_rule.py, imported from beside this file."""
    return _tool("standings_rule")


DB = os.path.join(HERE, "f1.db")
# The build writes here and moves the file into place only when every stage
# has run. It used to drop f1.db and build in place, so a stage that failed
# left a 581 KB fragment with 46 tables and no drivers where the committed
# 20 MB file had been - observed on 2026-09-11, and committed by a step that
# should have been gated on the build. The fragment is what verify.py would
# then check and what git status would then offer.
BUILD_DB = DB + ".tmp"

# Bumping this for a release means bumping `version` in CITATION.cff too:
# that is the citation GitHub hands a reader, nothing downstream reads it
# back, and a citation naming a version this repository does not build is
# invisible. tests/test_conventions.py fails `make ci` and CI's check job
# when the two drift.

VERSION = "2.29"

# The build date, as a CONSTANT and deliberately not date.today().
#
# f1.db is a pure function of these sources: the same inputs rebuild to the
# same bytes, which is what lets CI check that the committed artefacts match a
# fresh build, and what stops a rebuild that changed nothing from evicting
# every reader's cached copy of a twenty-megabyte file. A clock in the build
# would break all of that, and it would make the JSON exports differ every day.
#
# The cost is that somebody has to move it, and until this comment existed
# nobody did: it sat stranded in the middle of the geometry helpers and went
# four days stale, which the sitemap then published as lastmod on all 2,385
# pages. So the refresh workflow now bumps it whenever it commits a new
# harvest — the only time the data actually changes — and a hand edit to
# data/*.py should bump it too.
BUILT = "2026-12-07"


def _haversine(a, b):
    """Metres between two (lat, lon) pairs on the IUGG mean-radius sphere.

    Deliberately duplicated from tools/osm_geometry.py rather than imported.
    The point of re-measuring geometry at build time is to check the tool's
    arithmetic; sharing the tool's arithmetic would check nothing.
    """
    R = 6371008.8
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp = p2 - p1
    dl = math.radians(b[1] - a[1])
    h = (math.sin(dp / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2)
    return 2 * R * math.asin(math.sqrt(h))


def _lap_topology(lines, join_m=1.0):
    """Does this bag of ways form one closed lap?

    An OSM relation's members are UNORDERED, so the question cannot be asked by
    comparing the first coordinate to the last - that compares two arbitrary way
    ends. What a lap actually guarantees is that every way END meets another
    way's end, and that walking from any way returns to the start having used
    all of them.

    WHY ONE METRE. Ways in a relation share their junction nodes, so a real join
    is not "close", it is identical: across the 25 traces held here, 1,201 of
    1,208 way ends sit at exactly 0.000 m from another end. The seven that do
    not are 5.4 m to 63.4 m away, and every one of them is a genuine hole in the
    trace. A metre is far above serialisation noise and far below the smallest
    real gap, so it separates the two cleanly. A looser figure does not measure
    the same thing: at 30 m the Monaco and Montjuic holes read as joins.

    Returns (closes, loose_ends, used, walked_m).
    """
    def near(a, b):
        return _haversine((a[1], a[0]), (b[1], b[0])) <= join_m

    # Index by POSITION IN THIS LIST, not by way: a circuit traced as one
    # closed way is met by its own other end, and comparing way indices would
    # exclude exactly that pair and call a perfectly good loop two loose ends.
    ends = [l[0] for l in lines] + [l[-1] for l in lines]
    loose = sum(1 for i, p in enumerate(ends)
                if not any(j != i and near(p, q) for j, q in enumerate(ends)))

    # Walk: from the tail of the chain, take any unused way that starts or ends
    # there, reversing it if it is the far end that meets.
    used = [False] * len(lines)
    ring = list(lines[0])
    used[0] = True
    while True:
        tail = ring[-1]
        step = None
        for i, line in enumerate(lines):
            if used[i]:
                continue
            if near(tail, line[0]):
                step = (i, line)
                break
            if near(tail, line[-1]):
                step = (i, list(reversed(line)))
                break
        if step is None:
            break
        used[step[0]] = True
        ring.extend(step[1][1:])

    walked = sum(_haversine((a[1], a[0]), (b[1], b[0]))
                 for a, b in zip(ring, ring[1:]))
    closes = (loose == 0 and all(used) and near(ring[0], ring[-1]))
    return closes, loose, sum(used), walked

class _Build:
    """What passes from one stage of the build to the next.

    build() was one function of about nineteen hundred lines. Everything in it
    shared a single scope, so there were no seams: a stage could not be read on
    its own, moved, or reasoned about without holding the whole thing in your
    head, and the only way to learn what a stage depended on was to try taking
    it out.

    Splitting it needed one measurement — which names actually cross a stage
    boundary — and the answer is much shorter than the size of the function
    suggests. It is this list. Each stage pulls what it needs off this object
    and puts back what later stages read, which is precisely what the flat
    function did implicitly; the difference is that it is now written down:
    every name a stage reads off `b` is an input, every name it sets on `b` is
    an output, and a name it would only overwrite it does not read
    (tests/test_build_stages.py). Two names also change in place: stage 08
    adds the constructors it admits to known_cons, and race_for adds to
    skipped_rounds whenever a loader asks it for a round the calendar lacks.
    Whatever else a stage depends on is in the tables.

    The proof that the split changed nothing is that f1.db still builds to the
    same bytes.
    """

    con = None
    cur = None
    race_key = None
    known_cons = None
    f1db_drivers = None
    entrants = None
    lookup = None
    seen_cars = None
    driver_id = None
    race_for = None         # stage 16: (year, round, loader) -> races.id or None
    skipped_rounds = None   # what race_for passed over, printed in stage 44
    deferred_fastest_laps = None    # stage 17 -> 28
    credits = None          # stages 17, 23, 28: (race id, driver, field) -> source
    per_round = None        # stage 33 -> 33b: (year, round, driver) -> chassis


def _stage_00_open_the_database(b):
    """start a fresh database from schema.sql"""
    if os.path.exists(BUILD_DB):
        os.remove(BUILD_DB)
    con = sqlite3.connect(BUILD_DB)
    con.executescript(open(os.path.join(HERE, "schema.sql"), encoding="utf-8").read())
    cur = con.cursor()

    b.con = con
    b.cur = cur


def surrogate_id_tables(con):
    """Every table whose whole primary key is an INTEGER `id` — the ids the
    build hands out in insert order, and the ones that move when an insert
    order does. Read off the schema rather than written out: a list typed by
    hand is the thing that silently leaves a new table outside the identifier
    policy, the way a typed column list once dropped three columns of
    circuit_geometry."""
    out = set()
    for (name,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
            " AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
        pk = [c for c in con.execute("PRAGMA table_info(%s)" % name) if c[5]]
        if len(pk) == 1 and pk[0][1] == "id" and pk[0][2].upper() == "INTEGER":
            out.add(name)
    return out


def _identifier_policy(con):
    """The stable tables, as the string meta carries, having refused anything
    the policy does not account for. The natural keys are checked here, where
    only the schema exists, and written by natural_keys_note() once there are
    rows to read."""
    surrogate = surrogate_id_tables(con)
    undeclared = sorted(surrogate - set(N.ID_STABILITY))
    if undeclared:
        raise SystemExit(
            f"no identifier policy for {', '.join(undeclared)}: add each to "
            f"ID_STABILITY in data/current.py as 'stable' or 'unstable' before "
            f"the build can say whether a reader may keep its ids.")
    gone = sorted(set(N.ID_STABILITY) - surrogate)
    if gone:
        raise SystemExit(
            f"ID_STABILITY names {', '.join(gone)}, which has no surrogate "
            f"`id` in schema.sql: remove the entry, or correct the name.")

    stable = []
    for table in sorted(N.ID_STABILITY):
        stability, key = N.ID_STABILITY[table]
        if stability not in ("stable", "unstable"):
            raise SystemExit(f"ID_STABILITY['{table}'] is {stability!r}; it must "
                             f"be 'stable' or 'unstable'.")
        if stability == "stable":
            stable.append(table)
        if key:
            columns = {c[1] for c in con.execute("PRAGMA table_info(%s)" % table)}
            absent = [c for c in key if c not in columns]
            if absent:
                raise SystemExit(
                    f"ID_STABILITY['{table}'] names {', '.join(absent)} as part "
                    f"of the natural key, and {table} has no such column.")
    return ", ".join(stable)


def natural_keys_note(con):
    """meta.id_stability_keys: each declared natural key, with a `?` on every
    column that holds NULL, which is what meta.id_stability tells a reader the
    mark means (DA-53). Asked of the rows and not of the schema: a column that
    allows NULL and holds none loses nobody a row when it is joined with `=`."""
    keys = []
    for table in sorted(N.ID_STABILITY):
        key = N.ID_STABILITY[table][1]
        if key:
            marked = [c + "?" * con.execute(
                f"SELECT EXISTS (SELECT 1 FROM {table} WHERE {c} IS NULL)").fetchone()[0]
                for c in key]
            keys.append(f"{table}({', '.join(marked)})")
    return "; ".join(keys)


def _stage_01_meta_and_source_registry(b):
    """meta, the source registry and what each table is sourced to"""
    cur = b.cur

    # ---------------------------------------------------------- meta
    cur.executemany("INSERT INTO provenance VALUES (?,?,?,?)", N.PROVENANCE)
    # Each registry entry carries its licence twice: as the prose in
    # `licence`, written for a person, and as the machine-readable class in
    # SOURCE_LICENCE, which is what lets verify.py answer "may this row be
    # published?" without anyone reading a paragraph. An entry with no class
    # is a source nobody has judged, and that is a build failure rather than
    # a default, because the safe default is the one you never notice.
    cur.executemany("INSERT INTO source_authorities VALUES (?,?)", N.SOURCE_AUTHORITIES)
    registry = []
    for entry in N.SOURCE_REGISTRY:
        priority = entry[0]
        if priority not in N.SOURCE_LICENCE:
            raise SystemExit(
                f"source_registry entry {priority} ({entry[1]}) has no licence "
                f"class in SOURCE_LICENCE. Classify it before the build can "
                f"say what may be published.")
        registry.append(tuple(entry) + N.SOURCE_LICENCE[priority])
    cur.executemany(
        "INSERT INTO source_registry (priority, source, url, use, authority,"
        " licence, cadence, checkability, redistributable, share_alike,"
        " attribution_required, domains) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        registry)
    cur.executemany(
        "INSERT INTO source_patterns (source_id, pattern, note) VALUES (?,?,?)",
        N.SOURCE_PATTERNS)
    cur.executemany(
        "INSERT INTO table_provenance (tbl, source_id, unconstrained, note)"
        " VALUES (?,?,?,?)",
        N.TABLE_PROVENANCE)
    # Which ids a reader may keep (DA-04). Same shape as the licence classes
    # above: the build refuses a table nobody has classified rather than
    # assuming one, because the assumption is what goes unnoticed. This
    # string, and the natural keys stage 42 writes, are what verify.py checks
    # the declaration against, and what tools/readme_figures.py builds the
    # README's table from.
    stable_ids = _identifier_policy(b.con)

    cur.executemany("INSERT INTO meta VALUES (?,?)", [
        ("database_name", "F1 Verified Facts Project Memory Database"),
        ("version", VERSION),
        ("built", BUILT),
        ("verification_date", BUILT),
        ("missing_fact_policy", "Mark UNVERIFIED / NOT FOUND IN OFFICIAL SOURCES; never invent."),
        ("promotion_rule", "Never promote a fact to 'verified' without an official FIA or Formula 1 source."),
        # Both are overwritten in stage 42 - the span off the season
        # register, the note off the row counts - and a typed value here is
        # only ever the one that goes stale (SD-12, CR-07).
        ("coverage_seasons", "derived at the end of the build"),
        # The season in progress, from the one place it is written down. The
        # artefact carries it so verify.py, export_json.py and the renderers
        # read it rather than each repeating it (CR-07).
        ("current_season", str(N.CURRENT_SEASON)),
        # Overwritten from the row counts in stage 42; a typed sentence
        # here said "qualifying ... (not held)" beside 26,997 qualifying rows
        # for seven releases, and a bulk-data consumer reads this before
        # anything else.
        ("coverage_note", "derived at the end of the build"),
        ("id_stability", N.ID_STABILITY_NOTE),
        ("id_stability_stable", stable_ids),
        # Overwritten in stage 42: which key columns hold NULL is a fact about
        # rows, and there are none yet (DA-53).
        ("id_stability_keys", "derived at the end of the build"),
        # PM-47. The one part of this file that is not CC BY-SA, and the
        # columns it covers. A reader holding f1.db and nothing else can read
        # the grant off the file rather than having to find LICENSE-DATA.
        ("project_prose", N.PROJECT_PROSE_NOTE),
        ("project_prose_columns", ", ".join(N.PROJECT_PROSE_COLUMNS)),
        # DA-16. The columns NULL on every row, each with the reason, so a
        # reader holding only the file can tell a column nothing fills from
        # a fact nobody holds. verify.py holds the list to the database.
        ("empty_columns", empty_columns_note()),
    ])


def _stage_02_drivers(b):
    """the drivers data/ names one by one, from the champions to those known only for a podium"""
    cur = b.cur

    # ------------------------------------------------------- drivers
    for r in D.CHAMPIONS:
        (did, name, nat, code, born, died, first, last, entries, starts, wins,
         podiums, poles, fl, pts, titles, tyears, status, notes, conf) = r
        cur.execute("""INSERT INTO drivers (id, full_name, nationality, nationality_code,
            born, died, first_season, last_season, entries, starts, wins, podiums, poles,
            fastest_laps, career_points, titles, title_years, status, notes, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (did, name, nat, code, born, died, first, last, entries, starts, wins, podiums,
             poles, fl, pts, titles, tyears, status, notes, conf,
             "https://www.formula1.com/en/drivers"))

    for r in D.OTHER_DRIVERS:
        (did, name, nat, code, born, died, first, last, wins, poles, titles, status, notes, conf) = r
        cur.execute("""INSERT INTO drivers (id, full_name, nationality, nationality_code,
            born, died, first_season, last_season, wins, poles, titles, status, notes,
            confidence, source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (did, name, nat, code, born, died, first, last, wins, poles, titles, status,
             notes, conf, "https://www.formula1.com/en/drivers"))

    for r in HV.NEW_DRIVERS:
        (did, name, nat, code, born, died, first, last, wins, poles, titles,
         status, notes, conf) = r
        cur.execute("""INSERT INTO drivers (id, full_name, nationality, nationality_code,
            born, died, first_season, last_season, wins, poles, titles, status, notes,
            confidence, source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (did, name, nat, code, born, died, first, last, wins, poles, titles, status,
             notes, conf, HV.season_source(first)))

    for did, name, nat, code, year in HV.INDY_WINNERS:
        cur.execute("""INSERT INTO drivers (id, full_name, nationality, nationality_code,
            first_season, last_season, wins, titles, status, notes, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (did, name, nat, code, year, year, None, 0, "deceased", HV.INDY_NOTE,
             "reference", HV.season_source(year)))

    # notes is the page's lede and its meta description, so it holds only what
    # is said about the driver; how the row got here goes in provenance.
    for did, name, nat, code, note in HV.POLE_ONLY_DRIVERS:
        cur.execute("""INSERT INTO drivers (id, full_name, nationality,
            nationality_code, wins, titles, notes, provenance, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (did, name, nat, code, 0, 0, note or None, HV.POLE_ONLY_PROVENANCE,
             "medium",
             "https://en.wikipedia.org/wiki/List_of_Formula_One_polesitters"))

    # Drivers who reached a podium but never won, took pole or set a fastest
    # lap, so no earlier harvest had reason to add them.
    #
    # Their names and dates were first read from Jolpica. They are SOURCED to
    # F1DB, which holds all sixty-two under CC BY 4.0 where Jolpica's Ergast
    # lineage is CC BY-NC-SA, and the citation has to name where a
    # redistributable fact actually comes from. The mapping is not taken on
    # trust: F1DB must hold the driver and must give the same date of birth,
    # or the build stops. See PODIUM_ONLY_F1DB in data/results.py.
    f1db_drv = {r[0]: r for r in HV.load_f1db_drivers()}
    for lid, eid, name, nat, code, born in RS.PODIUM_ONLY_DRIVERS:
        f1db_id = RS.PODIUM_ONLY_F1DB.get(lid)
        if f1db_id is None:
            raise SystemExit(
                f"PODIUM_ONLY_DRIVERS holds {lid}, which PODIUM_ONLY_F1DB does "
                f"not map to an F1DB driver. Every row in the committed "
                f"database must cite a source that permits redistribution.")
        meta = f1db_drv.get(f1db_id)
        if meta is None:
            raise SystemExit(
                f"PODIUM_ONLY_F1DB maps {lid} to {f1db_id}, which is not in "
                f"harvest/f1db_drivers.txt. Rerun tools/f1db_fetch.py.")
        # The date of birth is what proves the two registers mean the same
        # person. The name cannot do it: F1DB files Jyrki Jarvilehto under his
        # racing name, and this register does not.
        if (meta[4] or None) != (born or None):
            raise SystemExit(
                f"PODIUM_ONLY_F1DB maps {lid} to {f1db_id}, but this register "
                f"has {born or 'no date'} and F1DB has {meta[4] or 'no date'}. "
                f"One of them is the wrong person.")
        cur.execute("""INSERT INTO drivers (id, full_name, nationality,
            nationality_code, born, wins, titles, provenance, confidence, source)
            VALUES (?,?,?,?,?,0,0,?,?,?)""",
            (lid, name, nat, code, born or None,
             "Added to the register from the podium harvest: reached a podium "
             "without ever winning a race, taking pole or setting a fastest lap.",
             HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))


def _stage_03_drivers_from_f1db(b):
    """drivers admitted from the F1DB register (data/drivers.py F1DB_DRIVERS)"""
    cur = b.cur

    # --- drivers admitted from the F1DB register (data/drivers.py
    # F1DB_DRIVERS). The ids are authored there; every attribute comes from
    # the generated harvest files, so nobody types six hundred names and no
    # driver appears without a reviewed line.
    known_drv = {r[0] for r in cur.execute("SELECT id FROM drivers")}
    f1db_drv = {r[0]: r for r in HV.load_f1db_drivers()}
    f1db_ctry = {r[0]: (r[1], r[2]) for r in HV.load_f1db_countries()}
    drv_years = {}
    for year, _e, _c, _em, f1db_id, rounds, test in HV.load_entrant_drivers():
        # `rounds` is the test, NOT the testDriver flag. F1DB's flag records
        # the driver's ROLE in the team, not whether they raced: Jack Aitken
        # is a Williams test driver for 2020 and has `rounds: 16`, because he
        # started the Sakhir Grand Prix in Russell's place. Franck Montagny
        # is flagged the same for 2006 and raced rounds 5-11 for Super Aguri.
        # A driver with rounds entered those rounds; a test driver with none
        # never entered.
        if not rounds:
            continue
        drv_years.setdefault(f1db_id, set()).add(year)
    # `status` below is anchored on N.CURRENT_SEASON, as constructors.active is
    # in stage 08: the one constant meta.current_season is written from (CR-39).
    # It was the latest year in these lists until then, because a constant
    # here had said 2026 and stood still: after the 2027 opener a driver whose
    # last entry was 2026 would have stayed active until someone edited the
    # number, and verify.py's grid check would have named the stale rows
    # without being able to name the cause (PM-29, from the review of #84).
    # CR-07 answered that another way. verify.py now fails a build whose
    # meta.current_season is not the latest season with a completed race, so
    # a constant left behind at a rollover is refused by name.
    #
    # The pin stays, because last_season is still the highest year in the
    # lists. That rests on F1DB writing `rounds` only for rounds actually run -
    # a pre-season entry list carries none, so the filter above drops it - and
    # the day that stops being true the build fails here, rather than giving a
    # driver a last season nobody has raced in.
    _entered = max(y for ys in drv_years.values() for y in ys)
    _raced = max(int(r["year"]) for r in HV.load_race_results())
    if _entered > _raced:
        raise SystemExit(
            f"the entry lists reach {_entered} but the classification "
            f"reaches {_raced}: F1DB has published rounds for a season with no "
            f"race run, and a driver's last season can no longer be read from "
            f"the entry lists. Decide what it means before building.")
    for f1db_id in D.F1DB_DRIVERS:
        if f1db_id in known_drv:
            raise SystemExit(
                f"F1DB_DRIVERS admits {f1db_id}, which the register already "
                f"holds. Remove it from the list.")
        meta = f1db_drv.get(f1db_id)
        if meta is None:
            raise SystemExit(f"F1DB_DRIVERS admits {f1db_id}, which is not in "
                             f"harvest/f1db_drivers.txt. Rerun "
                             f"tools/f1db_fetch.py.")
        yrs = drv_years.get(f1db_id)
        if not yrs:
            raise SystemExit(f"F1DB_DRIVERS admits {f1db_id}, which the entry "
                             f"lists show entering no championship race")
        _id, name, _first, _last, born, died, _abbr, nat_id = meta[:8]
        nat, code = f1db_ctry.get(nat_id, (None, None))
        cur.execute("""INSERT INTO drivers (id, full_name, nationality,
            nationality_code, born, died, first_season, last_season, titles,
            status, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,0,?,?,?)""",
            (f1db_id, name, nat, code, born, died, min(yrs), max(yrs),
             "deceased" if died else
             ("active" if max(yrs) >= N.CURRENT_SEASON else "retired"),
             HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))
        known_drv.add(f1db_id)

    # The Friday drivers (LV-03, data/drivers.py F1DB_PRACTICE_DRIVERS): in
    # a practice classification and in no race. Each guard is one way the
    # line could be wrong - a driver the entry lists show racing belongs in
    # F1DB_DRIVERS, and one no practice sheet names has nothing to be here
    # for.
    practice_years = {}
    for r in list(HV.load_practice()) + list(HV.load_sprint_qualifying()):
        practice_years.setdefault(r["driver_id"], set()).add(int(r["year"]))
    for f1db_id in D.F1DB_PRACTICE_DRIVERS:
        if f1db_id in known_drv:
            raise SystemExit(
                f"F1DB_PRACTICE_DRIVERS admits {f1db_id}, which the register "
                f"already holds. Remove it from the list.")
        if f1db_id in drv_years:
            raise SystemExit(
                f"F1DB_PRACTICE_DRIVERS admits {f1db_id}, which the entry "
                f"lists show entering a championship race: it belongs in "
                f"F1DB_DRIVERS.")
        meta = f1db_drv.get(f1db_id)
        yrs = practice_years.get(f1db_id)
        if meta is None or not yrs:
            raise SystemExit(
                f"F1DB_PRACTICE_DRIVERS admits {f1db_id}, which "
                f"{'harvest/f1db_drivers.txt does not hold' if meta is None else 'no practice or sprint qualifying sheet names'}. "
                f"Rerun tools/f1db_fetch.py, or remove the line.")
        _id, name, _first, _last, born, died, _abbr, nat_id = meta[:8]
        nat, code = f1db_ctry.get(nat_id, (None, None))
        cur.execute("""INSERT INTO drivers (id, full_name, nationality,
            nationality_code, born, died, first_season, last_season, titles,
            status, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,0,?,?,?)""",
            (f1db_id, name, nat, code, born, died, min(yrs), max(yrs),
             "deceased" if died else None,
             HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))
        known_drv.add(f1db_id)

    # Who each of them was (LV-08): a line written from the driver's own
    # article, which is the page's lede, and the article, which is its
    # citation. The row's `source` stays F1DB's, since the row's facts are;
    # the line's goes in driver_note_sources. A line for a driver the list
    # above does not admit has no row to describe.
    for f1db_id, (note, cited) in sorted(D.PRACTICE_DRIVER_NOTES.items()):
        if f1db_id not in D.F1DB_PRACTICE_DRIVERS:
            raise SystemExit(
                f"PRACTICE_DRIVER_NOTES describes {f1db_id}, whom "
                f"F1DB_PRACTICE_DRIVERS does not admit.")
        cur.execute("UPDATE drivers SET notes = ? WHERE id = ?",
                    (note, f1db_id))
        cur.execute("""INSERT INTO driver_note_sources (driver_id, source)
            VALUES (?, ?)""", (f1db_id, cited))

    # The wins / poles / fastest_laps just inserted are hand-entered from
    # reference records. Move them to the *_external columns now, before the
    # derived figures overwrite the main ones.
    cur.execute("""UPDATE drivers SET
        wins_external = wins, poles_external = poles,
        fastest_laps_external = fastest_laps,
        external_source = 'hand-entered from reference records'""")
    # These figures get no claim HERE. A claim is the value a source gave, and
    # the reference records they were typed from were never named: the row's
    # own source is not established as theirs - a list of polesitters
    # publishes no career wins - and entry 18 is for writing done here. Stage
    # 30 checks each one against a named source and claims, replaces or
    # removes it (PM-57, #624). Every figure below that a source DID give is
    # claimed where it arrives.
    # Fastest-lap totals for drivers whose hand-entered row carries none,
    # declared with their source so the derived figure has something to be
    # checked against. Fills a blank only.
    for did_, (fl_, src_) in sorted(HV.EXTERNAL_FASTEST_LAPS.items()):
        n = cur.execute("""UPDATE drivers SET fastest_laps_external = ?,
            external_source = COALESCE(external_source || '; ', '')
                              || 'fastest laps from ' || ?
            WHERE id = ? AND fastest_laps_external IS NULL""",
            (fl_, src_, did_)).rowcount
        if n != 1:
            raise SystemExit(f"external fastest laps: {did_} not applied")
        cur.execute("""INSERT INTO claims (tbl, row_key, field, value_given,
            source) VALUES ('drivers', ?, 'fastest_laps_external', ?, ?)""",
            (did_, str(fl_), src_))


def _stage_04_constructors_engine_makers_and_personnel(b):
    """constructors, engine manufacturers and eras, and personnel"""
    cur = b.cur

    # -------------------------------------------------- constructors
    for r in T.CONSTRUCTORS:
        (cid, name, full, country, base, first, last, wins, ct, dt, tyears,
         chain, active, notes, conf) = r
        if (last is None or active) and wins is not None:
            # A typed total for a team still racing is a copy of the race
            # records that goes stale with its next win, and verify.py's win
            # reconciliation then stops the refresh: McLaren's 205 did at
            # Norris's win of 2026-11-09 (CR-117, #1279). Stage 30 derives it.
            raise SystemExit(
                f"data/teams.py types {wins} wins for {cid}, which is still "
                f"racing (active, or last_entry None). Leave it None: the "
                f"build derives it from the race records.")
        cur.execute("""INSERT INTO constructors (id, name, full_name, country, base,
            first_entry, last_entry, wins, constructors_titles, drivers_titles, title_years,
            lineage_chain, active, notes, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (cid, name, full, country, base, first, last, wins, ct, dt, tyears, chain,
             active, notes, conf, "https://www.formula1.com/en/teams"))

    # Constructors that reached a podium but are not in the main register:
    # short-lived teams, and the pre-1961 marques that never won.
    #
    # Sourced to F1DB for the reason given against the podium-only drivers
    # above: these ten marques cited Jolpica, and F1DB holds every one of them
    # under a licence that permits redistribution. A marque has no date of
    # birth, so the build can only check that F1DB holds the id at all.
    f1db_cons = {r[0]: r for r in HV.load_f1db_constructors()}
    for cid, name, full, base, first, nat, notes, conf in RS.NEW_CONSTRUCTORS:
        f1db_id = RS.PODIUM_ONLY_CONSTRUCTORS_F1DB.get(cid)
        if f1db_id is None or f1db_id not in f1db_cons:
            raise SystemExit(
                f"NEW_CONSTRUCTORS holds {cid}, which PODIUM_ONLY_CONSTRUCTORS_F1DB "
                f"does not map to a constructor in harvest/f1db_constructors.txt. "
                f"Every row in the committed database must cite a source that "
                f"permits redistribution.")
        cur.execute("""INSERT INTO constructors (id, name, full_name, country,
            base, first_entry, wins, constructors_titles, drivers_titles,
            active, notes, confidence, source)
            VALUES (?,?,?,?,?,?,0,0,0,0,?,?,?)""",
            (cid, name, full, nat, base, first, notes, conf, HV.F1DB_SOURCE))

    for r in T.ENGINES:
        cur.execute("""INSERT INTO engine_manufacturers (id, name, country, first_year,
            last_year, wins, constructors_titles, drivers_titles, notes, confidence)
            VALUES (?,?,?,?,?,?,?,?,?,?)""", r)

    for r in T.ENGINE_ERAS:
        cur.execute("""INSERT INTO engine_eras (id, from_year, to_year, era_name, formula,
            aspiration, typical_config, approx_power_bhp, rev_limit, notes)
            VALUES (?,?,?,?,?,?,?,?,?,?)""", r)

    cur.executemany("""INSERT INTO personnel (id, full_name, nationality, role,
        active_from, active_to, associated_with, significance, confidence)
        VALUES (?,?,?,?,?,?,?,?,?)""", P.PERSONNEL)


def _stage_05_seasons(b):
    """seasons"""
    cur = b.cur

    # ------------------------------------------------------- seasons
    for r in S.SEASONS:
        (yr, rounds, champ, team, cpts, cwins, ru, rupts, cc, ccpts,
         formula, tyres, notes, conf) = r
        margin = round(cpts - rupts, 2) if (cpts is not None and rupts is not None) else None
        cur.execute("""INSERT INTO seasons (year, rounds, drivers_champion, champion_team,
            champion_points, champion_wins, runner_up, runner_up_points, margin,
            constructors_champion, constructors_points, engine_formula, tyre_suppliers,
            notes, confidence, source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (yr, rounds, champ, team, cpts, cwins, ru, rupts, margin, cc, ccpts,
             formula, tyres, notes, conf,
             S.SEASON_NOTES_SOURCE if cpts is not None
             else S.TITLE_DECIDED_SOURCES.get(yr, S.SEASON_NOTES_SOURCE)))


def _stage_06_circuits_and_layouts(b):
    """circuits, and the layouts each has had"""
    cur = b.cur

    # ------------------------------------------------------ circuits
    cur.executemany("INSERT INTO circuit_types VALUES (?,?)", C.CIRCUIT_TYPES)
    # Each row cites the page its values were read against (CR-111,
    # data/circuits.py); a circuit with none is refused rather than given a
    # citation nobody read.
    for r in C.CIRCUITS:
        (cid, name, official, loc, country, ctype, first, last, length, turns,
         direction, chars, notes, conf) = r
        if cid not in C.CIRCUIT_SOURCES:
            raise SystemExit(f"circuit {cid} has no entry in CIRCUIT_SOURCES in "
                             f"data/circuits.py: name the page it was read against.")
        cited = C.CIRCUIT_SOURCES[cid]
        cur.execute("""INSERT INTO circuits (id, name, official_name, locality, country,
            circuit_type, first_gp, last_gp, length_km, turns, direction, characteristics,
            notes, confidence, source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (cid, name, official, loc, country, ctype, first, last, length, turns,
             direction, chars, notes, conf, cited))

    for i, (cid, key, lname, fy, ty, byyear, length, turns, reason) in \
            enumerate(C.LAYOUTS, 1):
        cur.execute("""INSERT INTO circuit_layouts (id, circuit_id, layout_key,
            layout_name, from_year, to_year, by_year, length_km, turns,
            change_reason) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (i, cid, key, lname, fy, ty, byyear, length, turns, reason))


def _stage_07_cars(b):
    """the curated cars"""
    cur = b.cur

    # --- cars. Inserted in file order so that a car can reference the one it
    # supersedes, which is always listed before it.
    seen_cars = set()
    for c in CR.CARS:
        (cid, cons, desig, full, fy, ty, sup, designers, eng_id, eng_name, tyres,
         cfg, cc, asp, bhp, pnote, rev, ctype, gbox, susp, brakes,
         wt, wb, tf, tr, fuel, concept, innov, story, outcome,
         dt, ct, landmark, conf, sconf, src) = c
        if cid in seen_cars:
            raise SystemExit(f"duplicate car id {cid}")
        if sup and sup not in seen_cars:
            raise SystemExit(f"car {cid} supersedes {sup}, which is not listed above it")
        seen_cars.add(cid)
        cur.execute("""INSERT INTO cars (id, constructor_id, designation, full_name,
            from_year, to_year, supersedes_id, designers, engine_id, engine_name,
            tyres, engine_config, capacity_cc, aspiration, power_bhp, power_note,
            rev_limit_rpm, chassis_type, gearbox, suspension, brakes, weight_kg,
            wheelbase_mm, track_front_mm, track_rear_mm, fuel_capacity_l,
            concept, innovations, story, outcome, drivers_titles,
            constructors_titles, landmark, confidence, spec_confidence, source)
            VALUES (""" + ",".join("?" * 36) + ")",
            (cid, cons, desig, full, fy, ty, sup, designers, eng_id, eng_name,
             tyres, cfg, cc, asp, bhp, pnote, rev, ctype, gbox, susp, brakes,
             wt, wb, tf, tr, fuel, concept, innov, story, outcome, dt, ct,
             landmark, conf, sconf, src))

    # A figure withdrawn because it described the regulations rather than the
    # car must actually be gone, and the reason must be on the record.
    for car_id, field, old, reason in CR.WITHDRAWN:
        row = cur.execute(f"SELECT {field} FROM cars WHERE id=?",
                          (car_id,)).fetchone()
        if row is None:
            raise SystemExit(f"WITHDRAWN names unknown car {car_id}")
        if row[0] is not None:
            raise SystemExit(
                f"{car_id}.{field} is declared withdrawn but still holds "
                f"{row[0]}. Set it to None in data/cars.py.")
        _file_discrepancy(cur, "regulation", "cars", car_id, field,
                          _full_name(cur, "cars", car_id), str(old), None,
                          reason, "resolved", "withdrawn")

    known_cons = {r[0] for r in cur.execute("SELECT id FROM constructors")}

    b.known_cons = known_cons
    b.seen_cars = seen_cars


def _stage_08_constructors_from_f1db(b):
    """constructors admitted from the F1DB register (data/teams.py), and the lineage of each team"""
    cur = b.cur
    known_cons = b.known_cons

    # --- constructors admitted from the F1DB register (data/teams.py
    # F1DB_CONSTRUCTORS). The ids are authored there; every attribute comes
    # from the generated harvest files, so nobody types eighty-five team
    # names and no team appears without a reviewed line.
    f1db_names = {r[0]: (r[1], r[2], r[3]) for r in HV.load_f1db_constructors()}
    f1db_country = {r[0]: r[1] for r in HV.load_f1db_countries()}
    cons_years = {}
    for year, _e, f1db_cons, _em, _d, rounds, test in HV.load_entrant_drivers():
        # `rounds` is the test, NOT the testDriver flag. F1DB's flag records
        # the driver's ROLE in the team, not whether they raced: Jack Aitken
        # is a Williams test driver for 2020 and has `rounds: 16`, because he
        # started the Sakhir Grand Prix in Russell's place. Franck Montagny
        # is flagged the same for 2006 and raced rounds 5-11 for Super Aguri.
        # A driver with rounds entered those rounds; a test driver with none
        # never entered.
        if not rounds:
            continue
        cons_years.setdefault(f1db_cons, set()).add(year)
    for f1db_id in T.F1DB_CONSTRUCTORS:
        if f1db_id in known_cons:
            raise SystemExit(
                f"F1DB_CONSTRUCTORS admits {f1db_id}, which the register "
                f"already holds. Remove it from the list or rename the id.")
        if f1db_id in T.F1DB_CONSTRUCTOR_NON_MAPPING:
            raise SystemExit(f"{f1db_id} is both admitted and declared "
                             f"deliberately excluded")
        meta = f1db_names.get(f1db_id)
        if meta is None:
            raise SystemExit(f"F1DB_CONSTRUCTORS admits {f1db_id}, which is "
                             f"not in harvest/f1db_constructors.txt. Rerun "
                             f"tools/f1db_fetch.py.")
        yrs = cons_years.get(f1db_id)
        if not yrs:
            raise SystemExit(f"F1DB_CONSTRUCTORS admits {f1db_id}, which the "
                             f"entry lists show entering no championship race")
        name, full, country_id = meta
        cur.execute("""INSERT INTO constructors (id, name, full_name, country,
            first_entry, last_entry, wins, constructors_titles,
            drivers_titles, active, confidence, source)
            VALUES (?,?,?,?,?,?,NULL,0,0,?,?,?)""",
            (f1db_id, name, full, f1db_country.get(country_id),
             min(yrs), max(yrs),
             # N.CURRENT_SEASON, not the highest year in the entry lists:
             # CR-07 made meta.current_season the one anchor for anything
             # meaning "this season", and schema.sql says in as many words
             # that it is NOT a MAX() over them, because the register already
             # carries next season's calendar. The two are the same number
             # today, which is why this went unread; the day they part, a
             # MAX() calls a constructor retired in a season still being run.
             # verify.py now holds the flag to that season's entry list,
             # which constrains the hand-typed flags in data/teams.py as
             # well as these (CR-35).
             1 if max(yrs) >= N.CURRENT_SEASON else 0,
             HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))
        known_cons.add(f1db_id)

    # The lineage periods, here rather than with the register in stage 04:
    # a period names its constructors row, and some of those rows - Midland,
    # Spyker, Frank Williams Racing Cars - are the F1DB admissions above.
    for i, (chain, cname, seq, ent, cid, fy, ty, note) in enumerate(T.LINEAGE, 1):
        cur.execute("""INSERT INTO constructor_lineage
            (id, chain_id, chain_name, sequence, entity_name, constructor_id,
             from_year, to_year, note)
            VALUES (?,?,?,?,?,?,?,?,?)""", (i, chain, cname, seq, ent, cid, fy, ty, note))

    # Every chain data/teams.py names must resolve. A team it gives a chain
    # that LINEAGE does not hold never changed identity, and gets a chain of
    # one generated from its own row, so the link is never dangling and
    # `lineage` works for all of them.
    have = {r[0] for r in cur.execute("SELECT DISTINCT chain_id FROM constructor_lineage")}
    nid = cur.execute("SELECT COALESCE(MAX(id), 0) FROM constructor_lineage").fetchone()[0]
    for c in cur.execute("""SELECT id, name, lineage_chain, first_entry, last_entry
                             FROM constructors WHERE lineage_chain IS NOT NULL""").fetchall():
        if c[2] in have:
            continue
        nid += 1
        cur.execute("""INSERT INTO constructor_lineage (id, chain_id, chain_name,
            sequence, entity_name, constructor_id, from_year, to_year, note)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (nid, c[2], f"{c[1]}", 1, c[1], c[0], c[3], c[4],
             "Raced under a single identity throughout."))
        have.add(c[2])

    # constructors.lineage_chain is the chain this NAME most recently belonged
    # to: the chain of the latest lineage period naming the row. It is derived
    # here, now that every constructor exists - the F1DB admissions above
    # carry no chain, though Midland, Spyker and Frank Williams Racing Cars
    # are each a step in one. A chain typed in data/teams.py that disagrees is a
    # mistake in one place or the other, and the build says which.
    latest = {}
    for cid, chain in cur.execute("""SELECT constructor_id, chain_id
            FROM constructor_lineage ORDER BY from_year, sequence, id"""):
        latest[cid] = chain
    for cid, typed in cur.execute(
            "SELECT id, lineage_chain FROM constructors ORDER BY id").fetchall():
        derived = latest.get(cid)
        if typed is not None and typed != derived:
            raise SystemExit(
                f"data/teams.py gives {cid} the lineage chain {typed!r}, but the "
                f"latest LINEAGE period naming it is in {derived!r}. "
                f"lineage_chain is the chain of that period (schema.sql).")
        if typed is None and derived is not None:
            cur.execute("UPDATE constructors SET lineage_chain = ? WHERE id = ?",
                        (derived, cid))


def _stage_09_regulation_limits(b):
    """regulation limits, before the chassis whose weights are measured against them"""
    cur = b.cur

    # --- regulation limits. Loaded before the chassis register so the
    # register's weights can be measured against them.
    for i, (fy, ty, field, value, unit, note, conf, src) in \
            enumerate(X.REGULATION_LIMITS, 1):
        cur.execute("""INSERT INTO regulation_limits (id, from_year, to_year,
            field, value, unit, note, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (i, fy, ty, field, value, unit, note, conf, src))


def _stage_10_chassis_and_engines(b):
    """the chassis and engine registers, from F1DB, and the entrant lists read"""
    cur = b.cur
    known_cons = b.known_cons
    seen_cars = b.seen_cars

    # --- the chassis, engine and entrant register (F1DB, via
    # tools/f1db_fetch.py). Bulk rows: no person has touched them.
    known_eng = {r[0] for r in cur.execute("SELECT id FROM engine_manufacturers")}

    for eid, man, name, full, cap, cfg, asp in HV.load_engines():
        our_man = HV.constructor_for_f1db(man)
        cur.execute("""INSERT INTO engines (id, manufacturer_id,
            f1db_manufacturer_id, name, full_name, capacity_l, configuration,
            aspiration, confidence, source) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (eid, our_man if our_man in known_eng else None, man, name, full,
             float(cap) if cap else None, cfg,
             asp.replace("_", " ").lower() if asp else None,
             HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))

    entrants = HV.load_entrants()
    # seasons a chassis was entered, from the entry lists
    chassis_years = {}
    for year, _entrant, _cons, _eman, ch_ids, _eng, _tyres in entrants:
        for ch in ch_ids:
            chassis_years.setdefault(ch, set()).add(year)

    # chassis -> the curated car that covers it, from CAR_CHASSIS
    chassis_car = {}
    for car_id, ch_ids in CR.CAR_CHASSIS.items():
        for ch in ch_ids:
            if ch in chassis_car:
                raise SystemExit(
                    f"chassis {ch} is claimed by both {chassis_car[ch]} "
                    f"and {car_id}")
            chassis_car[ch] = car_id

    def _engine_split(row):
        """The engine name and configuration, parted where the page parted
        them (CD-54).

        Thirty-three modern infoboxes, when this was written, put a
        horizontal rule inside the engine field - "Honda RBPTH001<hr>1.6 L
        direct injection V6 ..." - to set the unit's name above a sentence
        describing it, and the harvest keeps the `<hr>` as the page wrote
        it. Some carry it at the end of the name and the sentence in the
        configuration field; some open the configuration field with it.
        Either way the name is what stands before the rule and the
        configuration what stands after.

        Where the page also fills its own configuration field (eight cars:
        "V6 (90°)", "V6"), that field comes first and the sentence follows
        it, after a semicolon. The sentence is not dropped: on five of the
        eight (the Haas VF-22, VF-24, VF-25 and VF-26 and the Sauber C45)
        it is the only place the page says the engine is a turbocharged
        1.6 L, and the aspiration, capacity and position columns are NULL.
        """
        name, cfg = row.get("engine_name"), row.get("engine_config")
        rest = None
        if name and "<hr>" in name:
            name, rest = (p.strip() or None for p in name.split("<hr>", 1))
        if cfg and cfg.startswith("<hr>"):
            cfg = cfg[len("<hr>"):].strip() or None
        cfg = "; ".join(p for p in (cfg, rest) if p) or None
        return {**row, "engine_name": name, "engine_config": cfg}

    def _plain(v):
        """A harvested value as plain text: no wikitext tag, no entity.

        The harvest strips the markup tools/wikispec_fetch.py understands and
        leaves the rest where it can be seen; this is where it is seen. Two
        survive into the infoboxes this build reads: `<nowiki>*</nowiki>`
        around a footnote star (Alfa Romeo 158/159's rear suspension), and
        `&nbsp;` and `&ndash;` written as entities, which are read as the
        characters they name - a non-breaking space as a space. Anything
        tag-shaped left after that stops the build - a new kind is handled here on purpose, never
        printed on a page - and verify.py holds every text column in the
        database to the same rule. A wikitext link's bracket the harvest
        left unpaired (HV.WIKILINK, CR-76) is removed here, as the credit
        rule removes one: the AMR22's fuel was read with its footnote, and
        a bracket of the footnote's link was left behind. The footnote is
        tools/wikispec_fetch.py's to drop, and it now does; the committed
        harvest predates that and still carries it.
        """
        if v is None:
            return None
        s = re.sub(r"</?nowiki>", "", v, flags=re.I)
        s = html.unescape(s)
        s = re.sub(r"\s+", " ", s).strip()
        if HV.MARKUP.search(s):
            raise SystemExit(f"harvest/car_specs.txt: markup in {v!r}; "
                             f"build.py's _plain() does not know it")
        s = " ".join(HV.WIKILINK.sub(" ", s).split())
        return s or None

    specs = {}
    for row in HV.one_designer_spelling(HV.load_car_specs()):
        row = {k: _plain(v) for k, v in _engine_split(row).items()}
        for ch in (row["chassis_ids"] or "").split("+"):
            if ch:
                specs[ch] = row

    def _int(v):
        return int(float(v)) if v else None

    def _float(v):
        return float(v) if v else None

    def _power_note(v):
        """A harvested power note that names no number is not a power figure.

        The infobox `power` field the harvest reads is meant to hold one, and
        number() already refuses to take a bhp figure out of a value with no
        digit in it. Where the article leaves the {{Racing car}} template's
        unfilled `NNN hp` placeholder in place, or answers with a
        cross-reference ("See Table") that does not travel with the value,
        the page states no power - so storing the text as a note contradicts
        the NULL beside it and puts "NNN hp" on the car's page. 45 chassis
        carried one when this was written.

        tools/wikispec_fetch.py drops the same notes as it harvests, and logs
        each one in harvest/car_specs.log. It is refused here as well because
        a harvest file is an input like any other: one written before the tool
        did so still carries them, and this check cannot be skipped.

        The digit is an ASCII one, because verify.py restates this rule as a
        GLOB and SQLite's character classes are ASCII. str.isdigit() is not:
        it is true of a superscript two and of full-width and Arabic-Indic
        digits, so using it here would admit a note verify.py then refuses.
        """
        return v if v and re.search(r"[0-9]", v) else None

    def _aspiration(v, first_year):
        """The infobox's turbo/na field, as schema.sql's vocabulary (AF-66).

        The harvest keeps what the page said, which is the same three states
        spelt some sixty ways, several with a rev limit or KERS carried along
        ("Naturally aspirated, 18,000 RPM limited with KERS"). Only the
        aspiration is kept; the rest was never this column's to hold.

        Two readings are refused rather than guessed. `N/A` (BRM P48) is
        "not applicable" as written and "naturally aspirated" as the page's
        `NA` rows use it - opposite answers - so it is NULL. A bare rev limit
        ("15,000 RPM limited") names no aspiration, whatever the era, so it
        is NULL too. ERS on a turbo is a turbocharged hybrid, as F1DB's
        engines have it; KERS on a normally aspirated V8 is not, as F1DB has
        those too. So is any turbo from 2014 on, whether or not the page says
        so: the formula has required the energy-recovery system since then,
        and "turbocharged" alone is a page naming the turbo and not the
        hybrid, not a car without one. Anything else unrecognised stops the
        build: a new spelling is added here on purpose, never passed
        through.
        """
        if not v:
            return None
        t = v.strip().lower().rstrip(".*")
        if t == "n/a" or re.fullmatch(r"[0-9,]+ rpm limited", t):
            return None
        if t == "gas turbine":
            return "gas turbine"
        if re.match(r"roots-type supercharger$", t):
            return "supercharged"
        if re.match(r"((single|twin)[- ])?turbo", t):
            return ("turbocharged hybrid"
                    if re.search(r"\bers\b", t) or (first_year or 0) >= 2014
                    else "turbocharged")
        if re.match(r"(naturally|normally)[- ]aspirated\b|na\b", t):
            return "naturally aspirated"
        raise SystemExit(f"harvest/car_specs.txt: aspiration {v!r} is not "
                         f"a spelling build.py's _aspiration() knows")

    def _engine_config(cfg, asp):
        """engine_config, with the rev figure the aspiration field carried.

        Three McLaren pages (MP4/6, MP4/7A, MP4/8) put the engine's maximum
        revs in the turbo/na field - "NA (max: 15000 rpm)" - where the Jordan
        193 and 194 put the same figure in the engine field. _aspiration()
        keeps only the aspiration, so the figure moves to engine_config,
        spelt as the Jordans have it, rather than being held nowhere. A rev
        *limit* ("18,000 RPM limited") is the formula's and is not moved.
        """
        i = asp.find("(max:") if asp else -1
        if i < 0:
            return cfg
        return f"{cfg} {asp[i:].strip()}" if cfg else asp[i:].strip()

    def _stated(v):
        """A lone '?' in an infobox field states nothing (BAR 002's fuel)."""
        return None if v is not None and v.strip() == "?" else v

    for ch_id, f1db_cons, name, full in HV.load_chassis():
        if ch_id in chassis_car and chassis_car[ch_id] not in seen_cars:
            raise SystemExit(f"CAR_CHASSIS names unknown car "
                             f"{chassis_car[ch_id]}")
        yrs = chassis_years.get(ch_id) or set()
        # The season matters here too: the Alfa Romeo C42 and C43 are F1DB
        # `alfa-romeo` chassis and Sauber cars.
        #
        # Every season the chassis raced must agree about which constructor
        # it belongs to. Taking one of them - the first, say - would silently
        # pick the wrong entity for a chassis that raced across a rename.
        # None does today; the build refuses rather than wait for one.
        _cands = {HV.constructor_for_f1db(f1db_cons, y) for y in yrs} or \
                 {HV.constructor_for_f1db(f1db_cons)}
        if len(_cands) > 1:
            raise SystemExit(
                f"chassis {ch_id} raced {min(yrs)}-{max(yrs)}, which spans a "
                f"constructor rename: {sorted(_cands)}. Split the chassis or "
                f"the mapping; do not let one season decide.")
        our_cons = _cands.pop()
        sp = specs.get(ch_id, {})
        cur.execute("""INSERT INTO chassis (id, constructor_id,
            f1db_constructor_id, name, full_name, car_id, first_year,
            last_year, seasons, article, designers, chassis_type, susp_front,
            susp_rear, engine_name, engine_config, aspiration,
            engine_position, gearbox, gears, brakes, fuel, tyres, capacity_cc,
            power_bhp, power_note, weight_kg, wheelbase_mm, track_front_mm,
            track_rear_mm, fuel_capacity_l, predecessor, successor,
            published_races, published_wins, published_poles, confidence,
            spec_source, source) VALUES (""" + ",".join("?" * 39) + ")",
            (ch_id, our_cons if our_cons in known_cons else None, f1db_cons,
             name, full, chassis_car.get(ch_id),
             min(yrs) if yrs else None, max(yrs) if yrs else None, len(yrs),
             sp.get("article"), sp.get("designers"), sp.get("chassis_type"),
             sp.get("susp_front"), sp.get("susp_rear"), sp.get("engine_name"),
             _engine_config(sp.get("engine_config"), sp.get("aspiration")),
             _aspiration(sp.get("aspiration"), min(yrs) if yrs else None),
             sp.get("engine_position"), sp.get("gearbox"), sp.get("gears"),
             sp.get("brakes"), _stated(sp.get("fuel")), sp.get("tyres"),
             _int(sp.get("capacity_cc")), _int(sp.get("power_bhp")),
             _power_note(sp.get("power_note")), _float(sp.get("weight_kg")),
             _int(sp.get("wheelbase_mm")), _int(sp.get("track_front_mm")),
             _int(sp.get("track_rear_mm")), _int(sp.get("fuel_l")),
             sp.get("predecessor"), sp.get("successor"),
             _int(sp.get("races")), _int(sp.get("wins")), _int(sp.get("poles")),
             HV.F1DB_CONFIDENCE,
             ("https://en.wikipedia.org/wiki/" +
              sp["article"].replace(" ", "_")) if sp.get("article") else None,
             HV.F1DB_SOURCE))

    # The published figures as claims (PM-14), citing the article that gave
    # them. The claim is what the column already is - the career the article
    # publishes for its subject, which for a family article is the family's -
    # and not that this chassis raced that often: the register cannot tell a
    # family article from a single-chassis one (variants with no article of
    # their own), so it does not try. What the claim adds is the column's
    # source: an F1DB row carrying Wikipedia's figures, which the row's own
    # source_id cannot say. Only a figure below the records' own count is a
    # disagreement, and _file_published_below_records files it (DA-38).
    for field in ("races", "wins", "poles"):
        cur.execute(f"""INSERT INTO claims (tbl, row_key, field, value_given,
            source) SELECT 'chassis', id, 'published_{field}',
                CAST(published_{field} AS TEXT), spec_source
            FROM chassis WHERE published_{field} IS NOT NULL""")

    b.entrants = entrants


def _stage_11_car_photographs(b):
    """the photograph of each accepted car article, and its credit"""
    cur = b.cur

    # --- the photograph of each accepted car article, and its credit
    #
    # No image is stored. What is stored is which file an article carries
    # and who must be credited for it. The harvest applied these checks
    # already; they run again here because a harvest file is an input like
    # any other, and a check belongs where the row is admitted rather than
    # only where it was written.
    known_articles = {r[0] for r in cur.execute(
        "SELECT DISTINCT article FROM chassis WHERE article IS NOT NULL")}
    article_images = HV.load_article_images()

    # What a model saw in the ones whose file name does not name the car
    # (PM-07). A verdict is about one file, so one on a file the article no
    # longer carries has lapsed: it is passed over and counted, never a stop,
    # because an article changing its photograph is an ordinary day.
    carried = {im.get("article"): im.get("file_name") for im in article_images
               if im.get("article") in known_articles}
    looks = [r for r in HV.load_image_looks()
             if carried.get(r["article"]) == r["file_name"]]
    cur.executemany("""INSERT INTO image_looks (article, file_name, verdict,
        seen, looked_by, looked_on) VALUES (:article, :file_name, :verdict,
        :seen, :looked_by, :looked_on)""", looks)
    no_car = {r["article"] for r in looks if r["verdict"] == "no_car"}

    img_rows = img_skipped = 0
    for im in article_images:
        article = im.get("article")
        # An image for an article no chassis claims describes nothing this
        # database holds. That is not an error in the file - the spec harvest
        # may have accepted an article the chassis linkage later dropped -
        # but it is not a row either.
        if article not in known_articles:
            img_skipped += 1
            continue
        # Nothing to show the reader of a car: the maintainer's ruling on
        # PM-07. image_looks keeps the file and what was seen in it.
        if article in no_car:
            continue
        # A local en.wikipedia.org upload is local BECAUSE it is non-free.
        if im.get("repository") != "shared":
            raise SystemExit(
                f"article_images: {article} points at a file hosted "
                f"{im.get('repository')!r}, not Wikimedia Commons. Only "
                f"Commons files may be linked; rerun "
                f"tools/wikimedia_images.py.")
        if not im.get("licence"):
            raise SystemExit(f"article_images: {article} states no licence.")
        # CC BY and CC BY-SA attribution is not optional. A file with no one
        # to attribute cannot be displayed, so it cannot be stored either.
        if not (im.get("artist") or im.get("credit")):
            raise SystemExit(
                f"article_images: {article} names no author for "
                f"{im.get('file_name')}. Rerun tools/wikimedia_images.py.")
        cur.execute("""INSERT INTO article_images (article, file_name,
            repository, licence, licence_url, artist, credit, description_url,
            thumb_url, width, height, name_matches, confidence)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (article, im["file_name"], im["repository"], im["licence"],
             im.get("licence_url"), im.get("artist"), im.get("credit"),
             im["description_url"], im.get("thumb_url") or None,
             int(im["width"]) if im.get("width") else None,
             int(im["height"]) if im.get("height") else None,
             1 if im.get("name_matches") == "1" else 0,
             "unverified"))
        img_rows += 1
    if img_rows:
        named = cur.execute("SELECT COUNT(*) FROM article_images "
                            "WHERE route = 'article' AND name_matches = 1"
                            ).fetchone()[0]
        print(f"  article images: {img_rows} rows, {img_skipped} for "
              f"articles no chassis claims; {named} name the car in the "
              f"file name and {img_rows - named} do not; {len(no_car)} "
              f"dropped, a model having seen no car in them")

    # --- the category route (AF-42): a chassis no article describes
    #
    # Keyed on the chassis, and held at 'catalogued', below 'unverified':
    # the claim is only that a Commons editor filed the file under a
    # category named for it. The same licence checks as above. A chassis
    # that has an article is the article route's, whatever its article
    # carries - two routes for one chassis would make the weaker one a
    # fallback nobody chose.
    bare_chassis = {r[0] for r in cur.execute(
        "SELECT id FROM chassis WHERE article IS NULL")}
    cat_rows = cat_skipped = 0
    for im in HV.load_category_images():
        cid = im.get("chassis_id")
        if cid not in bare_chassis:
            cat_skipped += 1
            continue
        # Commons answers 'local' about its own file; the harvest wrote
        # 'commons' only after checking the answer came from Commons for a
        # page in the File namespace. Anything else is not that check.
        if im.get("repository") != "commons":
            raise SystemExit(
                f"category_images: {cid} carries repository "
                f"{im.get('repository')!r}, not 'commons'. Rerun "
                f"tools/wikimedia_images.py --route category.")
        if not (im.get("category") or "").startswith("Category:"):
            raise SystemExit(f"category_images: {cid} names no category.")
        if not im.get("licence"):
            raise SystemExit(f"category_images: {cid} states no licence.")
        if not (im.get("artist") or im.get("credit")):
            raise SystemExit(
                f"category_images: {cid} names no author for "
                f"{im.get('file_name')}. Rerun tools/wikimedia_images.py "
                f"--route category.")
        if not im.get("description_url"):
            raise SystemExit(f"category_images: {cid} has no description page.")
        cur.execute("""INSERT INTO article_images (route, chassis_id,
            category, file_name, repository, licence, licence_url, artist,
            credit, description_url, thumb_url, width, height, name_matches,
            confidence)
            VALUES ('category',?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (cid, im["category"], im["file_name"], im["repository"],
             im["licence"], im.get("licence_url"), im.get("artist"),
             im.get("credit"), im["description_url"],
             im.get("thumb_url") or None,
             int(im["width"]) if im.get("width") else None,
             int(im["height"]) if im.get("height") else None,
             1 if im.get("name_matches") == "1" else 0,
             "catalogued"))
        cat_rows += 1
    if cat_rows or cat_skipped:
        print(f"  category images: {cat_rows} rows at 'catalogued', "
              f"{cat_skipped} for chassis that are not without an article")


def _stage_11b_circuit_articles_and_photographs(b):
    """the article of each circuit, its aerial photograph and its gallery"""
    cur = b.cur

    # --- which Wikipedia article describes each circuit (VD-47, VD-61)
    #
    # Read from one revision of the List of Formula One circuits and matched
    # on country, seasons and races held, never on the name; verify.py
    # checks every row against the register. Each value is a claim citing
    # that revision, because the circuit row's own source is formula1.com
    # and cannot say where the article came from.
    register = {r[0] for r in cur.execute("SELECT id FROM circuits")}
    mapped = {}
    for r in HV.load_circuit_articles():
        cid = r["circuit_id"]
        if cid not in register:
            raise SystemExit(f"circuit_articles: {cid} is not a circuit in "
                             f"the register. Rerun tools/circuit_articles.py.")
        if cid in mapped:
            raise SystemExit(f"circuit_articles: {cid} is mapped twice.")
        if not r.get("article") or not r.get("source"):
            raise SystemExit(f"circuit_articles: {cid} names no article or "
                             f"no source.")
        mapped[cid] = r
        cur.execute("UPDATE circuits SET article = ?, article_section = ? "
                    "WHERE id = ?", (r["article"], r.get("section"), cid))
        for field in ("article", "article_section"):
            value = r.get("section" if field == "article_section" else field)
            if value is not None:
                cur.execute("""INSERT INTO claims (tbl, row_key, field,
                    value_given, as_of, source) VALUES ('circuits',?,?,?,?,?)""",
                    (cid, field, value, r.get("as_of"), r["source"]))
    stale = sorted(set(HV.CIRCUIT_ARTICLE_NOT_THE_CIRCUIT) - set(mapped))
    if stale:
        raise SystemExit(f"CIRCUIT_ARTICLE_NOT_THE_CIRCUIT names "
                         f"{', '.join(stale)}, which no row maps.")

    # --- the circuit route: an aerial photograph of each circuit
    #
    # Keyed on the circuit, at 'unverified', the article route's rung on the
    # article route's claim. The harvest's checks run again here, and so
    # does the rule of 2026-09-30: a JPEG whose name says it is an aerial
    # photograph and names the circuit by a venue name, carrying no copyright
    # mark, from an article about the circuit as a whole.
    circ_rows = 0
    for im in HV.load_circuit_images():
        cid = im.get("circuit_id")
        r = mapped.get(cid)
        if r is None:
            raise SystemExit(f"circuit_images: {cid} has no mapped article. "
                             f"Rerun tools/wikimedia_images.py --route circuit.")
        if r.get("section") or cid in HV.CIRCUIT_ARTICLE_NOT_THE_CIRCUIT:
            raise SystemExit(
                f"circuit_images: {cid}'s article is not about the circuit "
                f"as a whole, so it takes no photograph.")
        f = im.get("file_name") or ""
        if not (f.lower().endswith(HV.CIRCUIT_PHOTOGRAPH_SUFFIX)
                and HV.CIRCUIT_PHOTOGRAPH.search(f)):
            raise SystemExit(f"circuit_images: {cid}'s {f} is not an aerial "
                             f"photograph by data/harvest.py "
                             f"CIRCUIT_PHOTOGRAPH.")
        if HV.CIRCUIT_PHOTOGRAPH_MARKED.search(f):
            raise SystemExit(f"circuit_images: {cid}'s {f} carries a "
                             f"copyright mark in its name.")
        name, official = cur.execute(
            "SELECT name, official_name FROM circuits WHERE id = ?",
            (cid,)).fetchone()
        forms = HV.circuit_name_forms(r["article"], r.get("linked_as"),
                                      name, official)
        if not HV.circuit_file_names(f, forms) or im.get("name_matches") != "1":
            raise SystemExit(f"circuit_images: {cid}'s {f} does not name the "
                             f"circuit by any of {forms}.")
        if im.get("repository") != "shared":
            raise SystemExit(
                f"circuit_images: {cid} points at a file hosted "
                f"{im.get('repository')!r}, not Wikimedia Commons.")
        if not im.get("licence"):
            raise SystemExit(f"circuit_images: {cid} states no licence.")
        if not (im.get("artist") or im.get("credit")):
            raise SystemExit(f"circuit_images: {cid} names no author for {f}.")
        if not im.get("description_url"):
            raise SystemExit(f"circuit_images: {cid} has no description page.")
        cur.execute("""INSERT INTO article_images (route, circuit_id,
            file_name, repository, licence, licence_url, artist, credit,
            description_url, thumb_url, width, height, name_matches,
            confidence)
            VALUES ('circuit',?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (cid, f, im["repository"], im["licence"], im.get("licence_url"),
             im.get("artist"), im.get("credit"), im["description_url"],
             im.get("thumb_url") or None,
             int(im["width"]) if im.get("width") else None,
             int(im["height"]) if im.get("height") else None,
             1, "unverified"))
        circ_rows += 1
    print(f"  circuit articles: {len(mapped)} of {len(register)} circuits "
          f"mapped; {circ_rows} carry an aerial photograph")

    # --- the circuit gallery route: more photographs of each circuit (AF-97)
    #
    # Keyed on the circuit, at 'catalogued', the race route's rung on the
    # race route's claim: a Commons editor filed the file under the
    # circuit's category. The harvest's rules run again here, as far as a
    # row can show them: the category came from the Wikidata item the
    # circuit's mapped article carries, or is the narrower one declared for
    # it, is named as the circuit is or declared, and is no other circuit's; the file's name names the circuit and
    # says nothing of being something else; no photograph is kept twice, or
    # is the one the circuit route took; and the licence and credit checks
    # the race route keeps. What else Commons files a file under is the
    # harvest's alone to read: harvest/circuit_gallery.log has it.
    sharing = {}
    for r in mapped.values():
        sharing.setdefault(r.get("wikidata_id"), []).append(r["circuit_id"])
    kept, owner, authors, twins = {}, {}, {}, {}
    for cid, f in cur.execute("""SELECT circuit_id, file_name
            FROM article_images WHERE route = 'circuit'""").fetchall():
        twins[cid, HV.circuit_gallery_twin_key(f)] = f
    for im in HV.load_circuit_gallery():
        cid, f = im.get("circuit_id"), im.get("file_name") or ""
        category = im.get("category") or ""
        where = f"circuit_gallery: {cid}"
        r = mapped.get(cid)
        if (r is None or r.get("section")
                or cid in HV.CIRCUIT_ARTICLE_NOT_THE_CIRCUIT):
            raise SystemExit(f"{where} has no mapped article about the "
                             f"circuit as a whole. Rerun tools/"
                             f"wikimedia_images.py --route circuit_gallery.")
        if not im.get("wikidata_id") or im["wikidata_id"] != r["wikidata_id"]:
            raise SystemExit(f"{where}'s category was read from "
                             f"{im.get('wikidata_id')}, not its article's "
                             f"item {r['wikidata_id']}.")
        narrower = HV.CIRCUIT_GALLERY_CATEGORY.get(cid)
        if narrower and category != narrower:
            raise SystemExit(f"{where} is taken from {category}, not the "
                             f"{narrower} declared for it.")
        if not narrower and len(sharing[r["wikidata_id"]]) > 1:
            raise SystemExit(f"{where} shares its Wikidata item with another "
                             f"circuit, so {category} does not say which of "
                             f"them {f} is of.")
        if (not category.startswith("Category:")
                or owner.setdefault(category, cid) != cid):
            raise SystemExit(f"{where}'s category {category!r} is no "
                             f"category, or another circuit's.")
        if kept.setdefault(cid, category) != category:
            raise SystemExit(f"{where} is taken from two categories.")
        name, official = cur.execute(
            "SELECT name, official_name FROM circuits WHERE id = ?",
            (cid,)).fetchone()
        why = HV.circuit_gallery_category_refusal(cid, category, r["article"],
                                                  name, official)
        if why:
            raise SystemExit(f"{where}'s category {category} {why}.")
        forms = HV.circuit_gallery_forms(category, r["article"], name,
                                         official)
        why = HV.circuit_gallery_name_refusal(f, forms)
        if why or im.get("name_matches") != "1":
            raise SystemExit(f"{where}'s {f} {why or 'is not marked as naming it'}.")
        if im.get("repository") != "commons":
            raise SystemExit(f"{where} carries repository "
                             f"{im.get('repository')!r}, not 'commons'.")
        if not im.get("licence"):
            raise SystemExit(f"{where} states no licence for {f}.")
        artist, credit = im.get("artist"), im.get("credit")
        if not HV.credit_shown(artist, credit):
            raise SystemExit(f"{where} names no author for {f}.")
        if (HV.CREDIT_BOILERPLATE.match(HV.credit_shown(artist, credit))
                or HV.clean_credit(artist, credit) != (artist, credit)):
            raise SystemExit(f"{where}'s {f} carries a credit the credit "
                             f"rule would change; rerun "
                             f"tools/wikimedia_images.py --credits.")
        if any(HV.CREDIT_PERMISSION.search(c or "") for c in (artist, credit)):
            raise SystemExit(f"{where}'s {f} is credited as uploaded on "
                             f"somebody else's permission.")
        if not im.get("description_url"):
            raise SystemExit(f"{where} has no description page for {f}.")
        twin = twins.setdefault((cid, HV.circuit_gallery_twin_key(f)), f)
        if twin != f:
            raise SystemExit(f"{where}'s {f} is a version of {twin}, which "
                             f"the circuit already keeps.")
        who = (cid, HV.circuit_gallery_author(artist, credit))
        authors[who] = authors.get(who, 0) + 1
        if authors[who] > HV.CIRCUIT_GALLERY_PER_AUTHOR:
            raise SystemExit(f"{where} keeps more than "
                             f"{HV.CIRCUIT_GALLERY_PER_AUTHOR} photographs "
                             f"by one photographer.")
        said = im.get("description")
        if said and HV.circuit_gallery_description(said, forms) != said:
            raise SystemExit(f"{where}'s {f} carries a description the "
                             f"harvest's rule would change.")
        cur.execute("""INSERT INTO article_images (route, circuit_id,
            category, file_name, repository, licence, licence_url, artist,
            credit, description_url, thumb_url, width, height, name_matches,
            description, confidence)
            VALUES ('circuit_gallery',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (cid, category, f, im["repository"], im["licence"],
             im.get("licence_url"), artist, credit, im["description_url"],
             im.get("thumb_url") or None,
             int(im["width"]) if im.get("width") else None,
             int(im["height"]) if im.get("height") else None,
             1, said, "catalogued"))
    crowded = [cid for cid, n in cur.execute("""SELECT circuit_id, COUNT(*)
        FROM article_images WHERE route = 'circuit_gallery'
        GROUP BY circuit_id""") if n > HV.CIRCUIT_GALLERY_KEPT]
    if crowded:
        raise SystemExit(f"circuit_gallery: {', '.join(crowded)} keep more "
                         f"than {HV.CIRCUIT_GALLERY_KEPT} photographs.")
    print(f"  circuit galleries: {sum(1 for _ in HV.load_circuit_gallery())} "
          f"photographs of {len(kept)} circuits, at 'catalogued'")


def _stage_12_circuit_centrelines(b):
    """circuit centrelines, re-measured before they are admitted"""
    cur = b.cur

    # --- circuit centrelines, re-measured before they are admitted
    #
    # The harvest compared its own measurement against the published length.
    # This measures the stored geometry AGAIN, here, offline, from the
    # coordinates actually being written. That is not belt and braces: the
    # tool could have measured one thing and serialised another, and the
    # failure this guards against - a naive member sum that puts Monaco 12%
    # long - looks perfectly reasonable in isolation.
    geom_tolerance = 0.02
    geom_rows = 0
    unclosed = []
    for g in HV.load_circuit_geometry():
        cid = g["circuit_id"]
        if not cur.execute("SELECT 1 FROM circuits WHERE id = ?",
                           (cid,)).fetchone():
            raise SystemExit(f"circuit_geometry: no circuit {cid!r}.")
        key = g.get("layout_key") or None
        if key and not cur.execute(
                "SELECT 1 FROM circuit_layouts WHERE circuit_id = ? "
                "AND layout_key = ?", (cid, key)).fetchone():
            raise SystemExit(
                f"circuit_geometry: {cid} names layout {key!r}, which is not "
                f"in circuit_layouts.")

        geo = json.loads(g["centreline"])
        if geo.get("type") != "MultiLineString":
            raise SystemExit(
                f"circuit_geometry: {cid} centreline is "
                f"{geo.get('type')!r}, expected MultiLineString.")
        # GeoJSON is lon,lat. Reading it as lat,lon would measure the same
        # length and put every circuit in the wrong place, so the order is
        # asserted rather than assumed.
        measured_m = 0.0
        for line in geo["coordinates"]:
            for a, b in zip(line, line[1:]):
                measured_m += _haversine((a[1], a[0]), (b[1], b[0]))
        measured = measured_m / 1000.0
        published = float(g["published_km"])
        delta = (measured - published) / published
        if abs(delta) > geom_tolerance:
            raise SystemExit(
                f"circuit_geometry: {cid} measures {measured:.3f} km against "
                f"a published {published:.3f} km ({delta * 100:+.1f}%), "
                f"outside {geom_tolerance * 100:.0f}%. The trace and the "
                f"length disagree; do not store it.")

        # Whether the ways form a lap is a different question from whether
        # they measure the right length, and the length cannot answer it: Las
        # Vegas is missing a way and still measures within 2%. Ask it here,
        # where the row is admitted, and store the answer - the circuit's own
        # page prints it as "closes into one lap" or as the count of loose
        # way ends, and says the length is the ways added up rather than a lap.
        closes, loose, used, walked = _lap_topology(geo["coordinates"])
        if not closes:
            unclosed.append(
                f"{cid} ({loose} loose end{'s' if loose != 1 else ''}, "
                f"{used}/{len(geo['coordinates'])} ways walked, "
                f"{(measured_m - walked) / 1000:.2f} km unaccounted)")

        cur.execute("""INSERT INTO circuit_geometry (circuit_id, layout_key,
            wikidata_id, osm_relation, centreline, measured_km, published_km,
            delta_pct, node_count, segment_count, loose_ends, closes,
            osm_timestamp, licence, confidence)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (cid, key, g["wikidata_id"], int(g["osm_relation"]),
             g["centreline"], round(measured, 4), published,
             round(delta * 100, 2),
             int(g["node_count"]) if g.get("node_count") else None,
             len(geo["coordinates"]), loose, 1 if closes else 0,
             g.get("osm_timestamp"), "ODbL-1.0", "reference"))
        geom_rows += 1
    if geom_rows:
        worst = cur.execute("SELECT MAX(ABS(delta_pct)) "
                            "FROM circuit_geometry").fetchone()[0]
        laps = cur.execute("SELECT COUNT(*) FROM circuit_geometry "
                           "WHERE closes = 1").fetchone()[0]
        print(f"  circuit geometry: {geom_rows} centrelines, all within "
              f"{geom_tolerance * 100:.0f}% of the published length "
              f"(worst {worst:+.2f}%)")
        print(f"    {laps} of {geom_rows} stitch into a closed lap")
        for line in unclosed:
            # Not fatal: an incomplete trace still has an honest length, and
            # that length is still published beside the stated one. It just
            # cannot be walked round as a lap, and the page says so.
            print(f"    does not close: {line}")

    _place_traces_on_photographs(cur)


def _place_traces_on_photographs(cur):
    """The track over the photograph (AF-96), checked before it is stored.

    No longer drawn: since AF-177 the site draws F1DB's outline over the
    photograph (_place_outlines_on_photographs), and these placings stay in
    f1-geometry.db until AF-179 removes them with OpenStreetMap.

    PHOTO_TRACE in data/harvest.py holds, per circuit, points on the middle
    of the track in its aerial photograph and the transform
    tools/photo_trace.py fitted onto them. Nothing here fits anything: the
    fit is a search, and the build stores only what passes arithmetic. A
    transform is stored when the circuit's photograph is still the file it
    was fitted on, at the size its points were marked in, and when every
    point lies within the tolerance of the line it draws, with no stretch of
    the lap far from a point. Otherwise the photograph is shown plain - a new
    photograph, a new stored size, a dropped or re-traced centreline is an
    ordinary refresh, not a broken build - and verify.py says which entry is
    not drawn.
    """
    placed = []
    for cid, entry in sorted(HV.PHOTO_TRACE.items()):
        # The entry's own shape is refused whether or not it is drawn.
        points = [tuple(p) for p in entry["points"]]
        if len(points) < HV.PHOTO_TRACE_MIN_POINTS:
            raise SystemExit(
                f"PHOTO_TRACE: {cid} marks {len(points)} points; a lap "
                f"needs {HV.PHOTO_TRACE_MIN_POINTS}.")
        if len(set(points)) != len(points):
            raise SystemExit(f"PHOTO_TRACE: {cid} marks a point twice; "
                             f"each point counts once.")
        traces = cur.execute(
            "SELECT layout_key, centreline FROM circuit_geometry "
            "WHERE circuit_id = ?", (cid,)).fetchall()
        if not traces:
            print(f"    not drawn over its photograph: {cid}, which has no "
                  f"centreline")
            continue
        if len(traces) != 1:
            raise SystemExit(
                f"PHOTO_TRACE: {cid} has {len(traces)} centrelines; a "
                f"placing is fitted to exactly one.")
        key, line = traces[0]
        photo = cur.execute(
            "SELECT file_name, width, height FROM article_images "
            "WHERE route = 'circuit' AND circuit_id = ?", (cid,)).fetchone()
        if photo is None or photo[0] != entry["file"]:
            print(f"    not drawn over its photograph: {cid}, whose "
                  f"photograph is no longer the file it was placed on")
            continue
        _, width, height = photo
        if (width, height) != tuple(entry["frame"]):
            print(f"    not drawn over its photograph: {cid}, stored at "
                  f"{width} x {height}, not the {entry['frame'][0]} x "
                  f"{entry['frame'][1]} its points were marked in")
            continue
        if not all(0 <= x <= width and 0 <= y <= height for x, y in points):
            raise SystemExit(f"PHOTO_TRACE: {cid} marks a point outside "
                             f"its {width} x {height} photograph.")
        lines = json.loads(line)["coordinates"]
        transform = entry["transform"]
        errors = HV.photo_trace_errors(transform, points, lines)
        gap = HV.photo_trace_gap(transform, points, lines)
        if max(errors) > HV.PHOTO_TRACE_TOLERANCE_PX:
            print(f"    not drawn over its photograph: {cid}, a point "
                  f"{max(errors):.1f} px from the line, beyond "
                  f"{HV.PHOTO_TRACE_TOLERANCE_PX} px")
            continue
        if gap > HV.PHOTO_TRACE_MAX_GAP * width:
            print(f"    not drawn over its photograph: {cid}, a stretch of "
                  f"the lap {gap:.0f} px from any point")
            continue
        cur.execute(
            """UPDATE circuit_geometry SET photo_file = ?, photo_points = ?,
               photo_transform = ?, photo_error_px = ?, photo_source_id = 18,
               photo_confidence = 'medium'
               WHERE circuit_id = ? AND layout_key IS ?""",
            (entry["file"], json.dumps([list(p) for p in points]),
             json.dumps(transform, sort_keys=True),
             round(max(errors), 2), cid, key))
        placed.append(f"{cid} ({max(errors):.1f} px)")
    if placed:
        print(f"    drawn over the photograph: {', '.join(placed)}")


def _stage_13_withdraw_figures_at_a_sourced_limit(b):
    """withdraw a chassis figure that restates a limit the database has a source for"""
    cur = b.cur

    # --- a regulation figure is not a measurement, part one
    #
    # Drop any harvested figure that exactly restates a limit this database
    # has a source for. tools/wikispec_fetch.py tests each chassis too, but
    # a family article is one row for several chassis, and the row keeps the
    # figure when it survives for any of them (DA-47) - so the BRM P160 and
    # P160B share a 550 that is the 1972 minimum and not 1971's. Doing it
    # here, against each chassis's own seasons, takes it from the P160B and
    # leaves it to the P160. The build is where the
    # guarantee belongs anyway: the harvest can be re-run by anyone, and
    # this cannot be skipped.
    #
    # The width limit is tested against the track because that is where an
    # article puts it: the McLaren MCL33's gives 2,000 mm at both ends, the
    # 2018 maximum for the whole car (DA-60).
    reg_by_year = {}
    for lo_, hi_, field_, val_, _u, _n, _c, _s in X.REGULATION_LIMITS:
        for y in range(lo_, (hi_ or lo_) + 1):
            reg_by_year.setdefault(y, {})[field_] = val_
    built_to = "which every car that season was built to."
    between = ("and a track, measured between the centres of the tyres, is "
               "narrower than the car.")
    for col, field_, what, why in (
            ("weight_kg", "minimum_weight_kg", "minimum", built_to),
            ("wheelbase_mm", "maximum_wheelbase_mm", "maximum", built_to),
            ("track_front_mm", "maximum_width_mm", "maximum width", between),
            ("track_rear_mm", "maximum_width_mm", "maximum width", between)):
        for cid_, val, lo_, hi_ in cur.execute(
                f"""SELECT id, {col}, first_year, last_year FROM chassis
                    WHERE {col} IS NOT NULL AND first_year IS NOT NULL""").fetchall():
            hit = [y for y in range(lo_, (hi_ or lo_) + 1)
                   if reg_by_year.get(y, {}).get(field_) == val]
            if hit:
                cur.execute(f"UPDATE chassis SET {col}=NULL WHERE id=?", (cid_,))
                _file_discrepancy(
                    cur, "regulation", "chassis", cid_, col,
                    _full_name(cur, "chassis", cid_), str(val), None,
                    f"{val:g} is the {hit[0]} regulation {what}, {why} It "
                    f"describes the rules, not this car.",
                    "resolved", "withdrawn")

    # And a figure the family article dates to another chassis's season, which
    # the test above cannot see: declared in data/cars.py, with why.
    for cid_, col, old, reason in CR.CHASSIS_WITHDRAWN:
        row = cur.execute(f"SELECT {col} FROM chassis WHERE id=?",
                          (cid_,)).fetchone()
        if row is None:
            raise SystemExit(f"CHASSIS_WITHDRAWN names unknown chassis {cid_}")
        if row[0] != old:
            raise SystemExit(
                f"CHASSIS_WITHDRAWN: {cid_}.{col} is declared as {old} and the "
                f"row holds {row[0]}. Read the article again, then correct or "
                f"remove the declaration in data/cars.py.")
        cur.execute(f"UPDATE chassis SET {col}=NULL WHERE id=?", (cid_,))
        _file_discrepancy(cur, "regulation", "chassis", cid_, col,
                          _full_name(cur, "chassis", cid_), str(old), None,
                          reason, "resolved", "withdrawn")


def _stage_14_withdraw_figures_a_grid_shares(b):
    """withdraw a chassis weight that three or more constructors quote for one season"""
    cur = b.cur

    # --- a regulation figure is not a measurement, part two
    #
    # regulation_limits catches only the years a limit has actually been
    # sourced for, and that series is full of holes on purpose: carrying a
    # value across a change no source records would invent one. Whole eras
    # are uncovered.
    #
    # The data closes them from the other direction. A figure that is
    # genuinely a measurement of one car is that car's alone; a figure that
    # three or more DIFFERENT CONSTRUCTORS all quote for cars racing in the
    # same season is the rule they were built to.
    #
    # Both qualifications are load-bearing, and each was learned by getting
    # it wrong:
    #
    #   * Constructors, not cars. The BRM P126, P133 and P138 share a
    #     wheelbase because they are one car evolved. Three cars from one
    #     constructor is evidence of nothing.
    #   * Per season, not per group. A minimum stays in force for years, so
    #     the cars quoting it need not overlap each other - 600 kg covers
    #     1995 to 2003. Requiring one year common to all of them made the
    #     test fire almost never. Counting per season also stops the reverse
    #     error: 620 kg was quoted by fourteen constructors, thirteen of them
    #     in 2010 and the fourteenth a 1955 Lancia, which keeps its figure
    #     because in 1955 nobody else shared it. (The 2010 limit is sourced
    #     now, so stage 13 clears that cluster first; the rule stands.)
    #   * Weight only. The test says "a figure a whole grid shares is the
    #     rule", which is sound only where a rule actually fixes that figure.
    #     Minimum weight has been fixed for the whole grid continuously since
    #     1961. Wheelbase has never been capped at all except for 2026, which
    #     regulation_limits already covers - so a shared wheelbase cannot be
    #     a regulation and must be something else. Running the test on it
    #     dropped 2,540 mm, 2,692 mm and 2,794 mm from fifteen cars, which
    #     are 100, 106 and 110 inches exactly: designers of that era worked
    #     in imperial and rounded to the same numbers. Those are real
    #     measurements and they are kept.
    for col, what in (("weight_kg", "minimum weight"),):
        rows_ = cur.execute(
            f"""SELECT id, {col}, f1db_constructor_id, first_year, last_year
                FROM chassis
                WHERE {col} IS NOT NULL AND first_year IS NOT NULL""").fetchall()
        # (value, season) -> constructors quoting it, and the chassis doing so
        by_year = {}
        for cid_, val, cons_, lo_, hi_ in rows_:
            for y in range(lo_, (hi_ or lo_) + 1):
                cons, ids = by_year.setdefault((val, y), (set(), set()))
                cons.add(cons_)
                ids.add(cid_)
        drop, evidence = set(), {}
        for (val, y), (cons, ids) in by_year.items():
            if len(cons) < 3:
                continue
            drop |= ids
            best = evidence.get(val)
            if best is None or len(cons) > best[1]:
                evidence[val] = (y, len(cons), len(ids))
        if drop:
            cur.executemany(f"UPDATE chassis SET {col}=NULL WHERE id=?",
                            [(c,) for c in sorted(drop)])
            for val, (y, ncons, nids) in sorted(evidence.items()):
                # No one row holds it - every chassis that quoted it - so
                # the row key is NULL and the subject says which.
                _file_discrepancy(
                    cur, "regulation", "chassis", None, col,
                    f"{nids} chassis quoting {val:g}", str(val), None,
                    f"{ncons} different constructors racing in {y} all quote "
                    f"{val:g} for this field. A figure a whole grid shares is "
                    f"the season's {what}, not a measurement of any one car, "
                    f"so it is not stored per chassis. The rule itself "
                    f"belongs in regulation_limits.",
                    "resolved", "withdrawn")


def _stage_14b_season_entrants(b):
    """who entered each season, under whose name, with which chassis, engines and tyres"""
    cur = b.cur
    known_cons = b.known_cons
    entrants = b.entrants

    known_years = {r[0] for r in cur.execute("SELECT year FROM seasons")}
    # The names a reader sees in place of the ids (UR-14), off F1DB's own
    # registers. An id with no name is refused rather than shown as a slug,
    # and a tyre name holding a '+' is refused because tyre_names is a
    # '+'-separated list read in step with tyre_ids.
    entrant_names = HV.load_f1db_entrant_names()
    tyre_names = HV.load_f1db_tyre_names()
    for tid, tname in tyre_names.items():
        if not tname:
            raise SystemExit(f"f1db_tyre_manufacturers.txt: {tid} has no name. "
                             f"Rerun tools/f1db_fetch.py.")
        if "+" in tname:
            raise SystemExit(f"f1db_tyre_manufacturers.txt: {tid}'s name "
                             f"{tname!r} holds the '+' that separates "
                             f"season_entrants.tyre_names")
    for i, (year, entrant, f1db_cons, eng_man, ch_ids, eng_ids, tyres) in \
            enumerate(entrants, 1):
        if year not in known_years:
            raise SystemExit(f"entrants.txt: season {year} is not in the "
                             f"season register")
        if not entrant_names.get(entrant):
            raise SystemExit(f"entrants.txt: entrant {entrant!r} ({year}) has "
                             f"no name in harvest/f1db_entrants.txt. Rerun "
                             f"tools/f1db_fetch.py.")
        unnamed = [t for t in tyres if t not in tyre_names]
        if unnamed:
            raise SystemExit(f"entrants.txt: tyre {', '.join(unnamed)} ({year}) "
                             f"has no name in harvest/f1db_tyre_manufacturers.txt. "
                             f"Rerun tools/f1db_fetch.py.")
        our_cons = HV.constructor_for_f1db(f1db_cons, year)
        cur.execute("""INSERT INTO season_entrants (id, year, entrant_id,
            f1db_constructor_id, constructor_id, engine_manufacturer_id,
            chassis_ids, chassis_count, engine_ids, tyre_ids, entrant_name,
            tyre_names, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (i, year, entrant, f1db_cons,
             our_cons if our_cons in known_cons else None, eng_man,
             "+".join(ch_ids) or None, len(ch_ids),
             "+".join(eng_ids) or None, "+".join(tyres) or None,
             entrant_names[entrant],
             "+".join(tyre_names[t] for t in tyres) or None,
             HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))


def _stage_14c_grands_prix(b):
    """the Grands Prix, as events the races are editions of"""
    cur = b.cur

    for gid, name, country, aliases, notes in EV.GRANDS_PRIX:
        cur.execute("""INSERT INTO grands_prix (id, name, country, aliases, notes,
            confidence) VALUES (?,?,?,?,?,?)""",
            (gid, name, country, ", ".join(aliases) or None, notes or None, "high"))


def _stage_15_rules_technology_and_safety(b):
    """regulation changes, innovations, safety, tyre makers, points and qualifying formats, tie-breaks, eras, glossary and governance"""
    cur = b.cur

    # ------------------------------------------- rules / tech / safety
    for i, (yr, cat, title, detail, impact) in enumerate(X.REGULATIONS, 1):
        cur.execute("""INSERT INTO regulation_changes (id, year, category, title, detail,
            impact, source) VALUES (?,?,?,?,?,?,?)""",
            (i, yr, cat, title, detail, impact, "https://www.fia.com/regulations/formula-1"))

    for i, r in enumerate(X.INNOVATIONS, 1):
        cur.execute("""INSERT INTO technical_innovations (id, year, innovation, originator,
            description, legacy, banned_year) VALUES (?,?,?,?,?,?,?)""", (i,) + r)

    for i, r in enumerate(X.SAFETY, 1):
        cur.execute("""INSERT INTO safety_milestones (id, year, milestone, trigger_event,
            description) VALUES (?,?,?,?,?)""", (i,) + r)

    for i, r in enumerate(X.TYRES, 1):
        cur.execute("""INSERT INTO tyre_suppliers (id, supplier, from_year, to_year,
            exclusive, notes) VALUES (?,?,?,?,?,?)""", (i,) + r)

    for i, (fy, ty, scoring, scale, *rest) in enumerate(X.POINTS, 1):
        cur.execute("""INSERT INTO points_systems (id, session, from_year, to_year,
            scoring, scale, win_points, fastest_lap, fastest_lap_points, dropped_scores,
            notes) VALUES (?,'race',?,?,?,?,?,?,?,?,?)""",
            (i, fy, ty, scoring, json.dumps(list(scale), separators=(",", ":")), *rest))

    # A sprint row has no fastest-lap point of its own - no sprint has ever
    # carried one - and has never dropped a result, so it says both in the
    # words the Grand Prix rows use for the same absence (DA-18), and its
    # fastest_lap_points is 0, which verify.py holds to the words.
    off = len(X.POINTS)
    for i, (fy, ty, scoring, scale, win, note) in enumerate(X.SPRINT_POINTS, off + 1):
        cur.execute("""INSERT INTO points_systems (id, session, from_year, to_year,
            scoring, scale, win_points, fastest_lap, fastest_lap_points, dropped_scores,
            notes) VALUES (?,'sprint',?,?,?,?,?,?,?,?,?)""",
            (i, fy, ty, scoring, json.dumps(list(scale), separators=(",", ":")), win,
             X.NO_FASTEST_LAP, 0, X.EVERY_RESULT_COUNTS, note))

    for i, r in enumerate(X.QUALIFYING_FORMATS, 1):
        cur.execute("""INSERT INTO qualifying_formats (id, session, from_year,
            from_round, to_year, format, sessions, rule_107, note, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?,'reference',?)""", (i,) + r)

    # Read from the FIA's own text, and 'reference' for the reason the
    # qualifying formats are: an official document, read by this project.
    for i, r in enumerate(X.TIE_BREAKS, 1):
        cur.execute("""INSERT INTO tie_breaks (id, from_year, to_year, countback,
            article, rule, confidence, source)
            VALUES (?,?,?,?,?,?,'reference',?)""", (i,) + r)

    # `records` is no longer loaded here: it is DERIVED in stage 31, after the
    # career figures it is computed from exist. See derive_records().

    for i, r in enumerate(X.ERAS, 1):
        cur.execute("""INSERT INTO eras (id, from_year, to_year, era_name, summary,
            dominant_teams, defining_features) VALUES (?,?,?,?,?,?,?)""", (i,) + r)

    cur.executemany("INSERT INTO glossary (term, category, definition) VALUES (?,?,?)",
                    X.GLOSSARY)

    for i, r in enumerate(X.GOVERNANCE, 1):
        cur.execute("""INSERT INTO governance (id, year, event, detail, significance)
            VALUES (?,?,?,?,?)""", (i,) + r)


def _calendar_weekend(dates):
    """An announced weekend as two ISO days, (date_from, date_to).

    A Grand Prix is a weekend and the calendar states it as a span - "12-14
    Mar 2027", or "30 Apr-02 May 2027" where it crosses a month - in the
    words formula1.com uses, which is how data/current.py keeps it. The
    database holds the two ends as dates rather than the words, so a check
    can read them (DA-15): the race is the last day of the span, which
    verify.py holds against date_iso and against the weekend's timetable.
    F1DB publishes a date_iso for every round it holds and overwrites the
    race day taken from here; a season F1DB has not reached yet - a calendar
    announced but not started - would otherwise carry no machine-readable
    day at all, which is exactly where a search engine wants a startDate.

    Strict on purpose: a span this cannot read is a typo in the calendar, not
    a date to guess at. The span never crosses a year in the calendar's own
    notation, so one that runs backwards is a typo too.
    """
    m = re.match(r"^(\d{1,2})(?:\s+([A-Za-z]{3}))?-(\d{1,2})\s+([A-Za-z]{3})"
                 r"\s+(\d{4})$", dates.strip())
    if not m:
        raise SystemExit(f"calendar: cannot read a weekend from {dates!r}")
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    first, first_mon, last, mon, year = m.groups()
    first_mon = first_mon or mon
    for name in (first_mon, mon):
        if name not in months:
            raise SystemExit(f"calendar: unknown month {name!r} in {dates!r}")
    date_from = f"{year}-{months.index(first_mon) + 1:02d}-{int(first):02d}"
    date_to = f"{year}-{months.index(mon) + 1:02d}-{int(last):02d}"
    if date_from > date_to:
        raise SystemExit(f"calendar: {dates!r} ends before it starts")
    return date_from, date_to


def _register_name(cur, kind, eid):
    """The name standings.entity carries for an entrant: the register's,
    drivers.full_name or constructors.name, on every row of every source.
    Both standings loaders take it from here, so one id cannot stand under
    two names in one season's tables (DA-29)."""
    row = cur.execute(
        "SELECT full_name FROM drivers WHERE id=?" if kind == "drivers"
        else "SELECT name FROM constructors WHERE id=?", (eid,)).fetchone()
    if row is None:
        raise SystemExit(f"standings: {kind} entrant {eid!r} is not in the "
                         f"register, so it has no name to stand under")
    return row[0]


def _stage_16_season_entries_races_and_sessions(b):
    """season entries, the typed standings, every race and the winner of each one run, and the current season's sessions"""
    cur = b.cur

    # -------------------------------------------------- current season
    for i, (cid, did, car, pu, num, role) in enumerate(N.ENTRIES_2026, 1):
        cur.execute("""INSERT INTO season_entries (id, year, constructor_id, driver_id,
            car, power_unit, car_number, role, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (i, N.CURRENT_SEASON, cid, did, car, pu, num, role,
             N.ENTRY_CONFIDENCE.get(did, "verified"),
             N.ENTRY_SOURCE.get(did, N.ENTRY_SOURCE_LIST)))

    # Every season before this one, from F1DB's entry lists (PM-10): one row
    # per driver line of an entrant block, the block being season_entrants'
    # row of the same (year, entrant, constructor, engine manufacturer). A
    # line with no rounds is a test driver who never entered, skipped as
    # every other reader of these lists skips it. What the lists do not give
    # per driver - the car, the engine maker's name, the number, a role - is
    # left NULL rather than spread from the block; schema.sql says why.
    # After the season's own rows, so their ids stay their place in
    # ENTRIES_2026.
    drivers_by_f1db, collisions = HV.resolve_f1db_drivers(
        dict(cur.execute("SELECT id, full_name FROM drivers")))
    if collisions:
        raise SystemExit(
            "two F1DB drivers normalise onto one register entry: "
            + "; ".join(f"{k} <- {v}" for k, v in collisions.items()))
    blocks = {(y, e, c, m): (sid, cons) for sid, y, e, c, m, cons in cur.execute(
        """SELECT id, year, entrant_id, f1db_constructor_id,
                  engine_manufacturer_id, constructor_id FROM season_entrants""")}
    eid = len(N.ENTRIES_2026)
    for (year, entrant, f1db_cons, eng_man, f1db_driver, rounds,
         _test) in HV.load_entrant_drivers():
        if year >= N.CURRENT_SEASON or not rounds:
            continue
        block = blocks.get((year, entrant, f1db_cons, eng_man))
        if block is None:
            raise SystemExit(
                f"entrant_drivers.txt: {f1db_driver} drives for {entrant} "
                f"({f1db_cons}, {eng_man}) in {year}, a block entrants.txt "
                f"does not hold. Rerun tools/f1db_fetch.py.")
        our_driver = drivers_by_f1db.get(f1db_driver)
        if our_driver is None:
            raise SystemExit(
                f"entrant_drivers.txt: {f1db_driver} entered rounds "
                f"{HV.format_rounds(rounds)} of {year} and is not in the "
                f"driver register")
        eid += 1
        cur.execute("""INSERT INTO season_entries (id, year, constructor_id,
            driver_id, role, rounds, season_entrant_id, confidence, source)
            VALUES (?,?,?,?,NULL,?,?,?,?)""",
            (eid, year, block[1], our_driver, HV.format_rounds(rounds),
             block[0], HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))

    # The official snapshot's moment, said once. after_round is the round it
    # stood after and snapshot_date the day it was published (DA-31); an
    # end-of-season table stands after the season's last round (DA-01) and
    # carries no date, because this build does not hold one for it.
    snap_date, snap_round = "2026-09-04", 12
    season_end = cur.execute("SELECT rounds FROM seasons WHERE year=?",
                             (N.PREVIOUS_SEASON,)).fetchone()[0]
    sid = 0
    for year, tbl, rows, dated, after, basis in (
            (N.CURRENT_SEASON, "drivers", N.DRIVER_STANDINGS_2026,
             snap_date, snap_round, "running"),
            (N.CURRENT_SEASON, "constructors", N.TEAM_STANDINGS_2026,
             snap_date, snap_round, "running"),
            (N.PREVIOUS_SEASON, "drivers", N.DRIVER_STANDINGS_2025,
             None, season_end, "final"),
            (N.PREVIOUS_SEASON, "constructors", N.TEAM_STANDINGS_2025,
             None, season_end, "final")):
        for row in rows:
            sid += 1
            if tbl == "drivers":
                pos, eid, team, pts = row
            else:
                pos, eid, pts = row
                team = None
            cur.execute("""INSERT INTO standings (id, year, table_type, position, entity,
                driver_id, constructor_id, team, points, after_round,
                basis, snapshot_date, confidence, source)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (sid, year, tbl, pos, _register_name(cur, tbl, eid),
                 eid if tbl == "drivers" else None,
                 eid if tbl == "constructors" else None,
                 team, pts, after, basis, dated, "verified",
                 N.f1_source(year, tbl)))

    # =================================================================
    # Races and race entries
    # =================================================================
    gp_map = EV.name_to_id()
    # Built with collision detection. Two drivers whose names normalise to the
    # same string would otherwise overwrite each other silently, and the
    # harvest would credit one with the other's results.
    lookup, _clash = {}, {}
    for _did, _name in cur.execute("SELECT id, full_name FROM drivers"):
        _k = HV._norm(_name)
        if _k in lookup:
            _clash.setdefault(_k, [lookup[_k]]).append(_did)
        lookup[_k] = _did
    _clash = {k: v for k, v in _clash.items() if k not in HV.DRIVER_ALIASES}
    if _clash:
        raise SystemExit("driver names collide under _norm(): " + "; ".join(
            f"{k!r} -> {v}" for k, v in _clash.items()))
    lookup.update(HV.DRIVER_ALIASES)

    def driver_id(name, where):
        did = lookup.get(HV._norm(name))
        if did is None:
            raise SystemExit(f"unmapped driver {name!r} at {where}")
        return did

    # one dict per race, from the two winner sources
    races = []
    for h in HV.load():
        races.append({
            "year": h["year"], "round": h["round"], "gp_name": h["gp_name"],
            "winners": [h["winner_name"]] + ([h["co_winner_name"]]
                                             if h["co_winner_name"] else []),
            "chassis": h["chassis"], "entrant": h["entrant"],
            "confidence": h["confidence"], "source": h["source"],
        })
    for (yr, rnd, gp, win, cons) in N.RACE_RESULTS:
        races.append({
            "year": yr, "round": rnd, "gp_name": gp, "winners": None,
            "winner_id": win, "constructor_id": cons, "chassis": None,
            "entrant": None, "confidence": "verified",
            "source": N.f1_source(yr, "races"),
        })

    # {year: {round: calendar row}} for every season data/current.py holds a
    # calendar for. Nothing below names a year: the next season arrives by
    # being added to N.CALENDARS, not by being written into this loader.
    cal = {yr: {r[0]: r for r in rows}
           for yr, (rows, _src) in sorted(N.CALENDARS.items())}
    race_key = {}
    rid = 0
    for r in races:
        rid += 1
        gid = gp_map.get(r["gp_name"])
        if gid is None:
            raise SystemExit(f"unmapped grand prix {r['gp_name']!r}")
        circuit = EV.SINGLE_CIRCUIT.get(gid)
        date_from = date_to = sprint = None
        if r["round"] in cal.get(r["year"], {}):
            c = cal[r["year"]][r["round"]]
            circuit, sprint = c[4], c[6]
            date_from, date_to = _calendar_weekend(c[5])
        cur.execute("""INSERT INTO races (id, year, round, gp_id, name_used,
            circuit_id, date_from, date_to, sprint, status, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (rid, r["year"], r["round"], gid, r["gp_name"], circuit, date_from,
             date_to, sprint or 0, "completed", r["confidence"], r["source"]))
        race_key[(r["year"], r["round"])] = rid

        # winner entries
        if r["winners"] is not None:
            cons = HV.constructor_id_for(r["chassis"], r["year"])
            if cons is None and HV._norm(r["chassis"]) not in HV.INDY_CHASSIS:
                raise SystemExit(f"unmapped constructor {r['chassis']!r}")
            shared = 1 if len(r["winners"]) > 1 else 0
            for nm in r["winners"]:
                cur.execute("""INSERT INTO race_entries (race_id, driver_id,
                    constructor_id, entrant, finish_position, shared_drive,
                    confidence, source) VALUES (?,?,?,?,?,?,?,?)""",
                    (rid, driver_id(nm, f"{r['year']} r{r['round']}"), cons,
                     r["entrant"], 1, shared, r["confidence"], r["source"]))
        else:
            cur.execute("""INSERT INTO race_entries (race_id, driver_id,
                constructor_id, finish_position, confidence, source)
                VALUES (?,?,?,?,?,?)""",
                (rid, r["winner_id"], r["constructor_id"], 1,
                 r["confidence"], r["source"]))

    # Calendar rounds not yet run: the event exists, with no entries. A
    # season announced but not started - 2027 as this is written - is all of
    # its rounds and nothing else.
    for year, (rows, src) in sorted(N.CALENDARS.items()):
        for c in rows:
            if (year, c[0]) in race_key:
                continue
            rid += 1
            gid = gp_map.get(c[1])
            if gid is None:
                raise SystemExit(f"unmapped grand prix {c[1]!r}")
            date_from, date_to = _calendar_weekend(c[5])
            cur.execute("""INSERT INTO races (id, year, round, gp_id, name_used,
                circuit_id, date_from, date_to, date_iso, sprint, status,
                confidence, source)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (rid, year, c[0], gid, c[1], c[4], date_from, date_to,
                 date_to, c[6], c[7], "verified", src))
            race_key[(year, c[0])] = rid

    # The weekend timetable, keyed to the races just written (LV-02). Every
    # session names its round, and a round with no race row is a typo here,
    # not a session to store.
    for rnd, kind, start_utc, zone in SS.SESSIONS_2026:
        rid = race_key.get((N.CURRENT_SEASON, rnd))
        if rid is None:
            raise SystemExit(
                f"sessions: {N.CURRENT_SEASON} round {rnd} has no race row")
        cur.execute("""INSERT INTO sessions (race_id, kind, name, start_utc, zone,
            confidence, source) VALUES (?,?,?,?,?,?,?)""",
            (rid, kind, SS.SESSION_NAMES[kind], start_utc, zone, "verified",
             SS.SESSIONS_SOURCE.format(slug=SS.WEEKENDS_2026[rnd][0])))

    # A calendar row whose country field carries a parenthesis is a declared
    # oddity - "Bahrain (hosted at Sepang, Malaysia)" - and the page rendered
    # a Bahrain Grand Prix at a Malaysian circuit with no explanation, because
    # this was the one authored field nothing read. It becomes the race's note,
    # which both renderers already show as the lede.
    for year, (rows, _src) in sorted(N.CALENDARS.items()):
        for c in rows:
            if "(" in c[2] and c[2].endswith(")"):
                aside = c[2][c[2].index("(") + 1:-1]
                cur.execute("""UPDATE races SET note = ? WHERE year = ? AND round = ?
                               AND note IS NULL""",
                            (f"The {c[1]} of {year} is {aside}.", year, c[0]))

    b.race_key = race_key
    b.lookup = lookup
    b.driver_id = driver_id

    # Every F1DB loader looks a harvest row's (year, round) up here. A round
    # inside a season this database holds but has no race for is F1DB
    # reaching the current season before the calendar does, and is skipped
    # and counted. A YEAR the season register does not hold is a different
    # thing: it is next season arriving, and skipping it silently is how the
    # Monday refresh would move BUILT and deploy a fresh build date over
    # frozen data - a synthetic 2027 result once rebuilt green with zero
    # 2027 rows. So that is refused, with the fix named.
    known_years = {r[0] for r in cur.execute("SELECT year FROM seasons")}
    # loader name -> the set of (year, round) it skipped: a set, because
    # three loaders look a round up once per row.
    skipped_rounds = {}

    def race_for(year, rnd, what):
        year, rnd = int(year), int(rnd)
        rid = race_key.get((year, rnd))
        if rid is None:
            if year not in known_years:
                raise SystemExit(
                    f"{what}: {year} round {rnd} is in the harvest but {year} is "
                    f"not in the season register. Add the season to data/ "
                    f"(seasons, calendar) before loading its results.")
            skipped_rounds.setdefault(what, set()).add((year, rnd))
        return rid

    b.race_for = race_for
    b.skipped_rounds = skipped_rounds


def _stage_17_poles_and_fastest_laps(b):
    """pole position and fastest lap, as attributes of an entry"""
    cur = b.cur
    race_key = b.race_key
    lookup = b.lookup
    driver_id = b.driver_id

    # --- pole position and fastest lap, as attributes of an entry
    # Each harvested row also carries the race winner, which must equal the
    # winner already recorded. A mismatch means the row describes a different
    # race and is rejected outright.
    restored = []
    # A name a restored share adds whose entry the classification has not
    # created yet waits for it (stage 28), rather than being inserted here.
    # An insert here takes an id ahead of every row stage 21 writes, and
    # race_entries is a table whose ids this database undertakes not to
    # renumber (ID_STABILITY): restoring the 1952 Italian share by insert
    # moved 1,727 of them (DA-39). The shares in SHARED_FASTEST_LAPS_INSERTED
    # were inserted here before that, and still are, because deferring them
    # now would move their own rows and 4,774 in all.
    stray = sorted(set(HV.SHARED_FASTEST_LAPS_INSERTED) - set(HV.SHARED_FASTEST_LAPS))
    if stray:
        raise SystemExit(
            f"SHARED_FASTEST_LAPS_INSERTED names {stray}, which "
            f"SHARED_FASTEST_LAPS does not hold")
    b.deferred_fastest_laps = []
    # Which source gave each pole and fastest-lap credit, noted where the
    # credit is written and turned into claims once stage 28 has made the
    # last of them (PM-55).
    b.credits = {}
    pole_rows = HV.load_poles()
    for h in pole_rows:
        rid = race_key.get((h["year"], h["round"]))
        if rid is None:
            raise SystemExit(f"pole harvest: no race at {h['year']} r{h['round']}")
        stored = cur.execute("""SELECT driver_id FROM race_entries
            WHERE race_id=? AND finish_position=1 ORDER BY id LIMIT 1""",
            (rid,)).fetchone()
        got = lookup.get(HV._norm(h["winner_check"].split("/")[0].strip()))
        if stored is None or got != stored[0]:
            raise SystemExit(
                f"pole harvest: winner mismatch at {h['year']} r{h['round']}: "
                f"harvest {h['winner_check']!r} vs stored "
                f"{stored[0] if stored else None!r}")

        def upsert(did, source=None, **fields):
            row = cur.execute("""SELECT id FROM race_entries
                WHERE race_id=? AND driver_id=?""", (rid, did)).fetchone()
            if row:
                sets = ", ".join(f"{k}=?" for k in fields)
                cur.execute(f"UPDATE race_entries SET {sets} WHERE id=?",
                            (*fields.values(), row[0]))
            else:
                cols = ", ".join(fields)
                qs = ",".join("?" * len(fields))
                cur.execute(f"""INSERT INTO race_entries (race_id, driver_id,
                    confidence, source, {cols}) VALUES (?,?,?,?,{qs})""",
                    (rid, did, "reference", source or h["source"],
                     *fields.values()))

        pole_names = HV.split_names(h["pole"])
        fl_names = HV.split_names(h["fastest_lap"])
        # `pole`, not `grid = 1`. The season record credits pole position;
        # where the car started is F1DB's grid, loaded later, and the two are
        # not the same fact (see WHAT 'POLE' MEANS HERE in schema.sql).
        if pole_names:
            did_ = driver_id(pole_names[0], f"pole {h['year']} r{h['round']}")
            upsert(did_, pole=1)
            b.credits[(rid, did_, "pole")] = h["source"]
        for nm in fl_names:
            did_ = driver_id(nm, f"fastest lap {h['year']} r{h['round']}")
            if h["shared_override"] and (h["year"], h["round"]) not in \
                    HV.SHARED_FASTEST_LAPS_INSERTED and cur.execute(
                    "SELECT 1 FROM race_entries WHERE race_id=? AND "
                    "driver_id=?", (rid, did_)).fetchone() is None:
                b.deferred_fastest_laps.append(
                    (h["year"], h["round"], rid, did_, len(fl_names),
                     h["fastest_lap_source"]))
                continue
            upsert(did_, source=h["fastest_lap_source"],
                   fastest_lap=1, fastest_lap_shared=len(fl_names))
            b.credits[(rid, did_, "fastest_lap")] = h["fastest_lap_source"]
        if h["shared_override"]:
            restored.append((h["year"], h["round"]))
    harvest_covers_every_completed_race(cur, race_key, pole_rows, "pole harvest")

    # The shared fastest laps load_poles() restored are a change to what the
    # harvest said, so each goes on the record as a resolved disagreement:
    # the single name the season table gave against the names the race
    # article gives, with the source.
    for yr_, rnd_ in sorted(restored):
        held_, names_, src_, why_ = HV.SHARED_FASTEST_LAPS[(yr_, rnd_)]
        _file_discrepancy(cur, "shared-fastest-lap", "race_entries",
                          _race_row_key(cur, yr_, rnd_),
                          "fastest_lap", f"{yr_} round {rnd_}", held_, names_,
                          f"{why_} Source: {src_}", "resolved",
                          "shared fastest lap restored")


def _stage_18_race_venues(b):
    """race venue, as circuit_id on the event"""
    cur = b.cur
    race_key = b.race_key
    lookup = b.lookup

    # --- race venue, as circuit_id on the event
    # Harvested from the same season articles, again carrying the winner so
    # each row self-validates. Two further checks apply: where the Grand Prix
    # has only ever used one circuit the harvested venue must be that circuit,
    # and where a circuit is already stored from the verified 2026 calendar
    # the harvest must agree with it.
    venue_rows = HV.load_venues()
    for h in venue_rows:
        rid = race_key.get((h["year"], h["round"]))
        if rid is None:
            raise SystemExit(f"venue harvest: no race at {h['year']} r{h['round']}")
        if h["circuit_id"] is None:
            raise SystemExit(
                f"venue harvest: unresolved venue {h['venue']!r} "
                f"at {h['year']} r{h['round']}")
        stored = cur.execute("""SELECT driver_id FROM race_entries
            WHERE race_id=? AND finish_position=1 ORDER BY id LIMIT 1""",
            (rid,)).fetchone()
        got = lookup.get(HV._norm(h["winner_check"].split("/")[0].strip()))
        if stored is None or got != stored[0]:
            raise SystemExit(
                f"venue harvest: winner mismatch at {h['year']} r{h['round']}: "
                f"harvest {h['winner_check']!r} vs stored "
                f"{stored[0] if stored else None!r}")
        gid, prior = cur.execute(
            "SELECT gp_id, circuit_id FROM races WHERE id=?", (rid,)).fetchone()
        single = EV.SINGLE_CIRCUIT.get(gid)
        if single and single != h["circuit_id"]:
            raise SystemExit(
                f"venue harvest: {h['year']} r{h['round']} {gid} is a "
                f"single-circuit event at {single} but harvest gives "
                f"{h['circuit_id']} ({h['venue']!r})")
        if prior and prior != h["circuit_id"]:
            raise SystemExit(
                f"venue harvest: {h['year']} r{h['round']} already stored as "
                f"{prior} but harvest gives {h['circuit_id']} ({h['venue']!r})")
        cur.execute("""UPDATE races SET circuit_id=?,
            source=COALESCE(source, ?) WHERE id=?""",
            (h["circuit_id"], h["source"], rid))
    harvest_covers_every_completed_race(cur, race_key, venue_rows, "venue harvest")


def _stage_19_race_layout_overrides(b):
    """races that used a layout other than the circuit's for that season"""
    cur = b.cur

    # --- races that used a layout other than the circuit's for that season
    for cid, key, yr, rnd in C.RACE_LAYOUTS:
        if not cur.execute("""SELECT 1 FROM circuit_layouts
                WHERE circuit_id=? AND layout_key=?""", (cid, key)).fetchone():
            raise SystemExit(f"race layout override: no layout {cid}:{key}")
        n = cur.execute("""UPDATE races SET layout_key=? WHERE year=? AND round=?
            AND circuit_id=?""", (key, yr, rnd, cid)).rowcount
        if n != 1:
            raise SystemExit(
                f"race layout override: no {cid} race at {yr} round {rnd}")


def _stage_20_podiums_from_a_harvest_file(b):
    """second and third place from harvest/podiums.txt, which the distributed build does not have"""
    cur = b.cur
    race_key = b.race_key

    # --- second and third place, from the Jolpica-F1 API
    # Checked three ways before anything is written:
    #   1. the race must exist in this database;
    #   2. the driver must resolve to a register entry - no invented drivers;
    #   3. the row must not claim a position the winner already holds, and no
    #      two drivers may claim the same position in the same race.
    # A driver who already has an entry (as pole-sitter or fastest-lap setter)
    # is UPDATED, not duplicated.
    dmap, unresolved = RS.build_driver_map(cur)
    if unresolved:
        raise SystemExit("podiums: unresolved driver ids: " + ", ".join(unresolved))

    claimed = {}
    applied = 0
    for h in RS.load():
        rid = race_key.get((h["year"], h["round"]))
        if rid is None:
            raise SystemExit(f"podiums: no race at {h['year']} r{h['round']}")
        did = dmap[h["driver_ergast"]]
        # Two drivers may legitimately share a position: they shared a car.
        # A shared drive has the same constructor and the same lap count -
        # Serafini and Ascari, second at Monza in 1950, are the first of them.
        # Anything else claiming a taken position is an error, not a share.
        key = (rid, h["position"])
        prev = claimed.get(key)
        shared = 0
        if prev:
            if prev["driver"] == did:
                raise SystemExit(
                    f"podiums: {h['year']} r{h['round']} lists {did} twice "
                    f"at position {h['position']}")
            if (prev["constructor"] != h["constructor_ergast"]
                    or prev["laps"] != h["laps"]):
                raise SystemExit(
                    f"podiums: {h['year']} r{h['round']} position "
                    f"{h['position']} claimed by {prev['driver']} and {did} "
                    f"in different cars - not a shared drive")
            shared = 1
            cur.execute("""UPDATE race_entries SET shared_drive=1
                WHERE race_id=? AND driver_id=?""", (rid, prev["driver"]))
        claimed[key] = {"driver": did, "constructor": h["constructor_ergast"],
                        "laps": h["laps"]}

        winner = cur.execute("""SELECT driver_id FROM race_entries
            WHERE race_id=? AND finish_position=1 ORDER BY id LIMIT 1""",
            (rid,)).fetchone()
        if winner and winner[0] == did:
            raise SystemExit(
                f"podiums: {h['year']} r{h['round']} says {did} finished "
                f"{h['position']}, but this database has him as the winner")

        # Grid is taken from this source EXCEPT where it is 1. Pole is
        # established by the pole harvest for every race it reaches, and it is a
        # single fact per race; this source hands the car's grid slot to every
        # driver who shared it, so accepting grid 1 here gave Farina a pole in
        # 1955 for a car Gonzalez had qualified.
        grid = h["grid"] if h["grid"] and h["grid"] > 1 else None

        cur.execute("""INSERT INTO race_entries (race_id, driver_id,
                constructor_id, finish_position, grid, classified, status,
                laps_completed, points, shared_drive, confidence, source)
            VALUES (?,?,?,?,?,1,?,?,?,?,?,?)
            ON CONFLICT (race_id, driver_id) DO UPDATE SET
                constructor_id  = COALESCE(excluded.constructor_id, constructor_id),
                -- A driver who shared two cars that both finished on the
                -- podium keeps the better result: race_entries is one row per
                -- driver per race and cannot hold two. The 1955 Argentine
                -- Grand Prix, run in extreme heat with drivers swapping cars,
                -- is the only race where this happens. It is in known_gaps.
                finish_position = MIN(COALESCE(finish_position, 99),
                                      excluded.finish_position),
                grid            = COALESCE(grid, excluded.grid),
                classified      = 1,
                status          = excluded.status,
                laps_completed  = excluded.laps_completed,
                points          = excluded.points,
                shared_drive    = MAX(shared_drive, excluded.shared_drive)""",
            (rid, did, h["constructor_id"], h["position"], grid,
             h["status"], h["laps"], h["points"], shared, h["confidence"],
             h["source"]))
        applied += 1
    # harvest/podiums.txt is empty in the distributed build: the full
    # classification comes from tools/ergast_load.py, which writes to the
    # database directly. The file path is kept so a harvested subset can be
    # loaded the same way, and so this loader's checks apply either way.
    if applied:
        print(f"  podiums: {applied} rows from harvest/podiums.txt")


def _stage_21_race_results(b):
    """the full classification of every race, from F1DB"""
    cur = b.cur

    # --- the full classification, qualifying and standings, from F1DB
    #
    # This is the block that closed known_gaps #2. The facts are the same ones
    # tools/ergast_load.py fetches from Jolpica, and the difference is the
    # licence: F1DB is CC BY 4.0, attribution only, so these rows can live in
    # the repository and ship in the built database. Jolpica's Ergast lineage
    # is CC BY-NC-SA, and a non-commercial clause is why the distributed
    # build held 2.1 rows per race for seven versions.
    #
    # Jolpica is not retired by this. It now loads on top and DISAGREES where
    # it disagrees, which is worth more than a second copy of the same rows.
    f1db_drivers, drv_collisions = HV.resolve_f1db_drivers(
        {r[0]: r[1] for r in cur.execute("SELECT id, full_name FROM drivers")})
    if drv_collisions:
        raise SystemExit(
            f"race results: {len(drv_collisions)} of our drivers are claimed "
            f"by more than one F1DB id, e.g. {list(drv_collisions.items())[:2]}")

    results_by_race = {}
    for row in HV.load_race_results():
        results_by_race.setdefault(
            (int(row["year"]), int(row["round"])), []).append(row)

    res_rows = res_skipped_driver = res_races = 0
    unknown_drivers = set()
    # (race_id, driver_id) -> the constructor of each F1DB row for it, for
    # the second-entry check after the loop.
    cars_entered = {}
    for (yr, rnd), rows in sorted(results_by_race.items()):
        rid = b.race_for(yr, rnd, "race results")
        if rid is None:
            continue

        # THE CHECK. The winner of this race is already established, from a
        # different source - the Wikipedia race-winner harvest, or
        # formula1.com for the seasons after it - wherever one of them has
        # been read for it. A round neither reaches has no `ours` and nothing
        # to compare, and loads on F1DB's word. If F1DB disagrees the race is
        # refused whole - never partially accepted, never nudged into a match.
        # A shared drive puts two drivers on position 1 and both are winners,
        # so this compares SETS: taking "the" winner would have made the 1956
        # Argentine and 1957 British Grands Prix look like disagreements when
        # both sources say the same thing.
        ours = {r[0] for r in cur.execute(
            "SELECT driver_id FROM race_entries WHERE race_id=? "
            "AND finish_position=1", (rid,))}
        theirs = set()
        for r in rows:
            if r["position"] == "1":
                did = f1db_drivers.get(r["driver_id"])
                if did:
                    theirs.add(did)
        if ours and theirs and ours != theirs:
            raise SystemExit(
                f"race results: {yr} r{rnd} - this database has "
                f"{sorted(ours)} as the winner, F1DB has {sorted(theirs)}. "
                f"The race is refused; resolve the disagreement before "
                f"loading it.")

        res_races += 1
        for r in rows:
            did = f1db_drivers.get(r["driver_id"])
            if not did:
                res_skipped_driver += 1
                unknown_drivers.add(r["driver_id"])
                continue
            cons = HV.constructor_for_f1db(r["constructor_id"], yr)
            if cons and not cur.execute("SELECT 1 FROM constructors WHERE id=?",
                                        (cons,)).fetchone():
                cons = None
            pos = int(r["position"]) if r["position"] else None
            # "PL" is a pit-lane start and is not a number; it is kept as text
            # rather than discarded.
            #
            # Grid 1 is taken as it comes. It used to be refused whenever the
            # pole harvest had already put a driver there, because `grid = 1`
            # then meant pole and a second claimant would have made
            # race_results emit the race twice. Pole is its own flag now, so
            # this column can say where every car started - including 2022
            # round 21, where the credited pole-sitter started eighth and the
            # sprint winner first, which the old rule recorded as a row with
            # grid = 1 and grid_text = '8'. verify.py holds the invariant
            # that at most one car starts from grid 1.
            grid_text = r["grid"] or None
            grid = int(r["grid"]) if r["grid"] and r["grid"].isdigit() else None
            cars_entered.setdefault((rid, did), []).append((yr, rnd, cons))
            cur.execute("""INSERT INTO race_entries (race_id, driver_id,
                    constructor_id, entrant, grid, grid_text,
                    finish_position, position_text, shared_drive, classified,
                    status, laps_completed, time, gap, points, confidence,
                    source)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT (race_id, driver_id) DO UPDATE SET
                    constructor_id  = COALESCE(constructor_id, excluded.constructor_id),
                    grid            = COALESCE(grid, excluded.grid),
                    grid_text       = COALESCE(grid_text, excluded.grid_text),
                    -- The winner check above has already passed, so a
                    -- position from here cannot contradict a stored one; it
                    -- can only fill a gap or agree.
                    finish_position = COALESCE(finish_position, excluded.finish_position),
                    position_text   = COALESCE(position_text, excluded.position_text),
                    shared_drive    = MAX(shared_drive, excluded.shared_drive),
                    classified      = COALESCE(classified, excluded.classified),
                    status          = COALESCE(status, excluded.status),
                    laps_completed  = COALESCE(laps_completed, excluded.laps_completed),
                    -- The time and gap (AF-157) are one F1DB row's pair,
                    -- and are only ever that of the row whose place and
                    -- laps the entry keeps: a shared drive's winner is a
                    -- driver's first row, and his second car's "+22 laps"
                    -- on it would be a gap to a place he did not finish
                    -- in. So the row that brings the place brings its pair,
                    -- replacing a placeless row's; and otherwise a later
                    -- row fills them only where neither is held yet and
                    -- its place and laps are the ones kept.
                    time            = CASE WHEN finish_position IS NULL
                                            AND excluded.finish_position IS NOT NULL
                                           THEN excluded.time
                                           WHEN time IS NULL AND gap IS NULL
                                            AND excluded.finish_position IS
                                                COALESCE(finish_position, excluded.finish_position)
                                            AND excluded.laps_completed IS
                                                COALESCE(laps_completed, excluded.laps_completed)
                                           THEN excluded.time ELSE time END,
                    gap             = CASE WHEN finish_position IS NULL
                                            AND excluded.finish_position IS NOT NULL
                                           THEN excluded.gap
                                           WHEN time IS NULL AND gap IS NULL
                                            AND excluded.finish_position IS
                                                COALESCE(finish_position, excluded.finish_position)
                                            AND excluded.laps_completed IS
                                                COALESCE(laps_completed, excluded.laps_completed)
                                           THEN excluded.gap ELSE gap END,
                    points          = COALESCE(points, excluded.points),
                    -- `source` names who established the FINISHING
                    -- POSITION. The pole harvest ran first and created a
                    -- bare row - a pole or fastest-lap flag and nothing
                    -- else - citing the season article; every other column
                    -- then arrived from here, and 1,136 pole rows cited
                    -- Wikipedia for F1DB's whole classification while the
                    -- row beneath them cited F1DB. A row with no position
                    -- yet takes this source with the position; a winner the
                    -- season harvest established keeps its own, and F1DB's
                    -- laps and points on it are the cross-checked detail.
                    -- Where that leaves a pole or fastest-lap credit from
                    -- another source, stage 28 files a claim (PM-55).
                    source          = CASE WHEN finish_position IS NULL
                                                AND laps_completed IS NULL
                                           THEN excluded.source ELSE source END""",
                (rid, did, cons, None, grid, grid_text, pos,
                 r["position_text"], 1 if r["shared_drive"] == "1" else 0,
                 1 if pos is not None else 0,
                 r["reason_retired"] or (r["position_text"]
                                         if pos is None else None),
                 int(r["laps"]) if r["laps"] else None,
                 HV.race_clock(r["time"]), r["gap"] or None,
                 float(r["points"]) if r["points"] else None,
                 HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))
            res_rows += 1

    # SECOND ENTRIES (CR-62). race_entries is one row per driver per race, so
    # a driver's later rows in one race land on the first through the ON
    # CONFLICT above and only fill its gaps - a shared drive, a car taken
    # over, a second car entered. Where the row not kept was another
    # constructor's car, the driver's record loses that car, and whether the
    # constructor still has the entry through a team-mate is something a
    # person has to look at - so each such row is declared by identity in
    # data/harvest.py SECOND_ENTRIES. A new one, or a
    # declaration F1DB no longer bears out, stops the build. Compared with
    # the STORED constructor, not F1DB's first row: a pole-harvest row
    # created before this stage may already have set it.
    merged = 0
    lost = set()
    for (rid, did), cars in cars_entered.items():
        if len(cars) < 2:
            continue
        merged += len(cars) - 1
        kept = cur.execute("SELECT constructor_id FROM race_entries "
                           "WHERE race_id=? AND driver_id=?", (rid, did)).fetchone()[0]
        lost.update((yr, rnd, did, cons) for yr, rnd, cons in cars
                    if cons and cons != kept)
    if res_rows and lost != set(HV.SECOND_ENTRIES):
        new = sorted(lost - set(HV.SECOND_ENTRIES))
        gone = sorted(set(HV.SECOND_ENTRIES) - lost)
        raise SystemExit(
            f"race results: a second entry for another constructor is "
            f"undeclared {new} or declared and no longer held {gone}. "
            f"race_entries keeps one row per driver per race; declare the "
            f"entry it cannot keep in data/harvest.py SECOND_ENTRIES, or "
            f"remove the declaration.")

    if res_rows:
        print(f"  race results: {res_rows} entries over {res_races} races "
              f"from F1DB; {res_skipped_driver} rows skipped for "
              f"{len(unknown_drivers)} unresolvable drivers; "
              f"{len(b.skipped_rounds.get('race results', ()))} rounds not yet "
              f"on the calendar; {merged} later rows merged into the driver's "
              f"entry, {len(lost)} of them another constructor's car (declared)")

    b.f1db_drivers = f1db_drivers


def _stage_22_sprint_results(b):
    """the sprint races, and the flag on each round that had one"""
    cur = b.cur
    f1db_drivers = b.f1db_drivers

    # --- the sprint races
    #
    # A sprint is a separate race on the weekend, not a session of the grand
    # prix, so it lands in its own table rather than as columns on the entry.
    # Its points count towards the championship, which is why the standings
    # already reflected sprints while nothing here recorded that they had
    # happened.
    #
    # The round is also FLAGGED here rather than being authored by hand. The
    # calendar carried sprint=1 for 2026 alone, so every sprint from 2021 to
    # 2025 was recorded as an ordinary weekend. Deriving the flag from the
    # presence of a classification means it cannot drift again: a round has a
    # sprint exactly when a sprint was run there.
    sprint_by_race = {}
    for row in HV.load_sprint_results():
        sprint_by_race.setdefault(
            (int(row["year"]), int(row["round"])), []).append(row)

    spr_rows = spr_races = spr_skipped = 0
    for (yr, rnd), rows in sorted(sprint_by_race.items()):
        rid = b.race_for(yr, rnd, "sprint results")
        if rid is None:
            continue
        spr_races += 1
        cur.execute("UPDATE races SET sprint=1 WHERE id=?", (rid,))
        for r in rows:
            did = f1db_drivers.get(r["driver_id"])
            if not did:
                spr_skipped += 1
                continue
            cons = HV.constructor_for_f1db(r["constructor_id"], yr)
            if cons and not cur.execute("SELECT 1 FROM constructors WHERE id=?",
                                        (cons,)).fetchone():
                cons = None
            pos = int(r["position"]) if r["position"] else None
            cur.execute("""INSERT INTO sprint_results (race_id, driver_id,
                    constructor_id, grid, finish_position, position_text,
                    status, laps_completed, time, gap, points, confidence,
                    source)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT (race_id, driver_id) DO NOTHING""",
                (rid, did, cons,
                 int(r["grid"]) if r["grid"] and r["grid"].isdigit() else None,
                 pos, r["position_text"],
                 r["reason_retired"] or (r["position_text"]
                                         if pos is None else None),
                 int(r["laps"]) if r["laps"] else None,
                 r["time"] or None, r["gap"] or None,
                 float(r["points"]) if r["points"] else None,
                 HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))
            spr_rows += 1

    # Deriving it means clearing it too. Setting the flag and never unsetting
    # it leaves a hand-authored sprint=1 on a round that turns out not to have
    # held one, which is the drift this is supposed to make impossible.
    # Completed rounds only: a 2026 round flagged before it has been run is
    # legitimately flagged and has no classification yet.
    cleared = cur.execute("""UPDATE races SET sprint = 0
        WHERE COALESCE(sprint, 0) = 1 AND status = 'completed'
          AND id NOT IN (SELECT DISTINCT race_id FROM sprint_results)""").rowcount
    if cleared:
        print(f"  sprint flag: {cleared} completed round(s) cleared - no sprint "
              f"classification exists for them")

    if spr_rows:
        flagged = cur.execute(
            "SELECT COUNT(*) FROM races WHERE sprint=1").fetchone()[0]
        print(f"  sprint races: {spr_rows} entries over {spr_races} sprints "
              f"from F1DB ({flagged} rounds flagged); {spr_skipped} rows "
              f"skipped for an unresolvable driver")

    _zero_below_the_paid_places(cur)


def _zero_below_the_paid_places(cur):
    """0, not NULL, for an entry the points system paid nothing.

    F1DB leaves the points field empty for a finisher outside the points and
    for an entry that did not finish, so thousands of entries held NULL - the
    value this database uses for *not established* - where what is
    established is that the rule paid them nothing. The line is
    points_systems.scale: a system pays as far down the order as its scale
    runs and no further, so every classified finisher below it scored 0
    (DA-08). It pays only a classified place, so every entry that was not
    classified - a retirement, a disqualification, a car that did not start
    or did not qualify - scored 0 as well (DA-36, the maintainer's ruling of
    2026-09-24). An unclassified entry is written only in a race or sprint
    that has a classification, since until one arrives nobody has been paid
    anything and nothing is established.

    Only a NULL is written. An entry that did score keeps F1DB's figure - a
    1950s fastest-lap point for a car that retired, or a championship car
    classified behind the Formula Two entries of a German Grand Prix. A
    finisher inside the paid places with no points is not this rule's: the
    scale says those places were paid, so what the race's own rules did to
    that entry - a shared drive, a Formula Two car, a second car not entered
    for the championship, a penalty - is a fact about the entry. Each is
    declared in data/harvest.py UNPAID_INSIDE_THE_PAID_PLACES with the cause
    its race's article states, which is written as the row's note and cited
    in `claims`, and the 0 that cause establishes goes with it (DA-37). Every
    row this touches is written here, after the last stage that inserts a
    race or sprint entry."""
    written = {}
    for table, sprint in (("race_entries", False), ("sprint_results", True)):
        for fy, ty, scale in cur.execute("""SELECT from_year, to_year, scale
                FROM points_systems WHERE session = ?
                ORDER BY id""", ("sprint" if sprint else "race",)).fetchall():
            below = cur.execute(f"""
                UPDATE {table} SET points = 0
                WHERE points IS NULL AND finish_position > ?
                  AND race_id IN (SELECT id FROM races WHERE year >= ?
                                  AND (? IS NULL OR year <= ?))""",
                (len(json.loads(scale)), fy, ty, ty)).rowcount
            unclassified = cur.execute(f"""
                UPDATE {table} SET points = 0
                WHERE points IS NULL AND finish_position IS NULL
                  AND race_id IN (SELECT id FROM races WHERE year >= ?
                                  AND (? IS NULL OR year <= ?))
                  AND EXISTS (SELECT 1 FROM {table} c
                              WHERE c.race_id = {table}.race_id
                                AND c.finish_position IS NOT NULL)""",
                (fy, ty, ty)).rowcount
            b, u = written.get(table, (0, 0))
            written[table] = (b + below, u + unclassified)
    (gb, gu), (sb, su) = (written.get("race_entries", (0, 0)),
                          written.get("sprint_results", (0, 0)))
    print(f"  points: 0 written for {gb} classified finishers below the last "
          f"place their points system paid and {gu} entries not classified; "
          f"sprints {sb} and {su}")

    # Inside the paid places, only where a declared cause says nothing was
    # paid. A name F1DB no longer bears out is refused rather than skipped:
    # the row gone, no longer classified, below the paid places (the scale
    # has already written it), or given points by F1DB after all.
    stale = []
    for (yr, rnd, did), (note, source) in sorted(
            HV.UNPAID_INSIDE_THE_PAID_PLACES.items()):
        row = cur.execute("""SELECT e.id, e.race_id, e.finish_position, e.points
            FROM race_entries e JOIN races r ON r.id = e.race_id
            WHERE r.year = ? AND r.round = ? AND e.driver_id = ?""",
            (yr, rnd, did)).fetchone()
        system = cur.execute("""SELECT scale FROM points_systems
            WHERE session = 'race' AND from_year <= ?
              AND (to_year IS NULL OR to_year >= ?)
            ORDER BY from_year DESC LIMIT 1""", (yr, yr)).fetchone()
        if (row is None or row[2] is None or row[3] is not None
                or system is None or row[2] > len(json.loads(system[0]))):
            stale.append(f"{yr} r{rnd} {did}")
            continue
        cur.execute("UPDATE race_entries SET points = 0, note = ? WHERE id = ?",
                    (note, row[0]))
        cur.execute("""INSERT INTO claims (tbl, row_key, field, value_given,
            source) VALUES ('race_entries', ?, 'note', ?, ?)""",
            (f"{row[1]}|{did}", note, source))
    if stale:
        raise SystemExit(
            "data/harvest.py UNPAID_INSIDE_THE_PAID_PLACES names "
            + ", ".join(stale) + ", which F1DB no longer gives as a classified "
            "finisher inside the paid places with no points. Read the row "
            "again and take the name out, or correct it.")
    print(f"  points: 0 and the stated cause written for "
          f"{len(HV.UNPAID_INSIDE_THE_PAID_PLACES)} finishers inside the paid "
          f"places whom the race's own rules did not pay")


def _stage_23_complete_the_rounds_with_a_result(b):
    """mark a round that has a result as run, and credit its pole where the harvest has none"""
    cur = b.cur

    # --- a round that has a result has been run
    #
    # The calendar in data/current.py authors a status per round, which is
    # right for a season that has not happened yet: "scheduled" is a claim
    # about the future and nothing else can supply it. But it goes stale the
    # moment a race is run, and a hand-edit is what stands between a result
    # arriving in the harvest and the site admitting the race took place.
    # That is a whole class of staleness the sources can settle themselves:
    # a round with a classification has been run, whatever the calendar was
    # authored to say.
    #
    # Only ever in that direction. A round with no result stays exactly as it
    # was authored, because the absence of a result is not evidence that a
    # race did not happen — it is far more often evidence that nobody has
    # harvested it yet.
    promoted = cur.execute("""UPDATE races SET status = 'completed'
        WHERE status != 'completed'
          AND EXISTS (SELECT 1 FROM race_entries e
                      WHERE e.race_id = races.id
                        AND e.finish_position IS NOT NULL)""").rowcount
    if promoted:
        print(f"  calendar: {promoted} round(s) promoted to completed "
              f"because a classification arrived for them")
    # The round just promoted is also the round the pole harvest has not
    # reached - harvest/poles.txt is hand-written and F1DB refreshes on a
    # schedule - so it has a classification and no credited pole, and the
    # site would publish a finished race with the field blank while every
    # pole cross-check silently skipped it (2026 round 13 sat in that state).
    # Credit the car F1DB puts at grid 1, which is what the season record
    # credits for every race since 1950 bar one. Only into a vacancy, and
    # only where exactly one car holds grid 1. It scans every completed race
    # rather than the promoted one, and sits here because a race is not
    # completed until this stage says so. A pole credited this way is
    # distinguishable as a pole in a race harvest/poles.txt has no row for,
    # and verify.py refuses one in any season but the current, so the
    # harvest still has to catch up.
    vacant = cur.execute("""SELECT id, race_id, driver_id FROM race_entries
        WHERE grid = 1
          AND race_id IN (SELECT id FROM races WHERE status = 'completed')
          AND NOT EXISTS (SELECT 1 FROM race_entries p
                          WHERE p.race_id = race_entries.race_id AND p.pole = 1)
          AND (SELECT COUNT(*) FROM race_entries g
               WHERE g.race_id = race_entries.race_id AND g.grid = 1) = 1
        ORDER BY id""").fetchall()
    for eid, rid, did in vacant:
        cur.execute("UPDATE race_entries SET pole = 1 WHERE id = ?", (eid,))
        b.credits[(rid, did, "pole")] = HV.F1DB_SOURCE
    if vacant:
        print(f"  calendar: {len(vacant)} pole(s) credited from grid 1 where "
              f"the harvest is silent")

    _claim_what_a_race_rows_page_does_not_hold(cur)


def _claim_what_a_race_rows_page_does_not_hold(cur):
    """a claim for each circuit, weekend and sprint its race row's `source` does not give

    CR-38. The row cites one page, and a completed round typed from
    formula1.com's results page takes its circuit and its weekend from the
    calendar, or its circuit from the season article where no calendar is
    held. A completed round's sprint flag is F1DB's whatever the row cites:
    stage 22 sets it from the sprint classification. CLAIM_EXCEPTIONS in
    data/current.py declares the four columns. The value claimed is the one
    the source gave, not a copy of the row's, so verify.py comparing the two
    compares something.
    """
    venues = {(h["year"], h["round"]): h for h in HV.load_venues()}
    calendar = {(yr, c[0]): (c, src) for yr, (rows, src) in N.CALENDARS.items()
                for c in rows}
    sprints = {(int(r["year"]), int(r["round"])) for r in HV.load_sprint_results()}
    claimed = 0
    for yr, rnd, status, source in cur.execute(
            "SELECT year, round, status, source FROM races ORDER BY id").fetchall():
        if (yr, rnd) in calendar:
            c, elsewhere = calendar[(yr, rnd)]
            date_from, date_to = _calendar_weekend(c[5])
            given = [("circuit_id", c[4]), ("date_from", date_from), ("date_to", date_to)]
        elif (yr, rnd) in venues:
            elsewhere = venues[(yr, rnd)]["source"]
            given = [("circuit_id", venues[(yr, rnd)]["circuit_id"])]
        else:
            raise SystemExit(f"race claims: neither a calendar nor the venue "
                             f"harvest gives {yr} round {rnd} its circuit")
        claims = [(f, v, elsewhere) for f, v in given if elsewhere != source]
        if status == "completed" and (yr, rnd) in sprints:
            claims.append(("sprint", "1", HV.F1DB_SOURCE))
        cur.executemany("""INSERT INTO claims (tbl, row_key, field, value_given,
            source) VALUES ('races', ?, ?, ?, ?)""",
            [(f"{yr}|{rnd}", f, v, src) for f, v, src in claims])
        claimed += len(claims)
    print(f"  races: {claimed} values claimed from a source other than the "
          f"one the race row cites")


def _one_qualifying_row_per_driver(yr, rnd, placed):
    """Stop the build if a qualifying sheet names one driver twice (CR-85).

    `placed` is [(driver id, position text)] for the sheet's rows whose driver
    the register holds. The id is this database's, so two F1DB drivers read as
    one are caught as well as one F1DB driver named twice. Two rows for one
    driver are a mislabelled row or two readings of one, and the table's key
    cannot tell which: until CR-85 it kept the first and an INSERT OR IGNORE
    dropped the other, and with it whoever that row was really about."""
    seen = {}
    for did, place in placed:
        seen.setdefault(did, []).append(place or "no place")
    twice = {did: places for did, places in seen.items() if len(places) > 1}
    if twice:
        raise SystemExit(
            f"qualifying: F1DB's sheet for {yr} round {rnd} names one driver "
            f"more than once: "
            + "; ".join(f"{did} at {', '.join(places)}"
                        for did, places in sorted(twice.items()))
            + ". One of the rows is somebody else's or a repeat; this build "
              "will not pick.")


def _stage_24_qualifying(b):
    """qualifying, checked against the pole already established"""
    cur = b.cur
    f1db_drivers = b.f1db_drivers

    # --- qualifying, checked against the pole already established
    qual_rows = qual_skipped = 0
    pole_disagreements = []
    quali_by_race = {}
    for row in HV.load_qualifying():
        quali_by_race.setdefault(
            (int(row["year"]), int(row["round"])), []).append(row)

    for (yr, rnd), rows in sorted(quali_by_race.items()):
        rid = b.race_for(yr, rnd, "qualifying")
        if rid is None:
            continue
        _one_qualifying_row_per_driver(
            yr, rnd, [(f1db_drivers[r["driver_id"]], r["position_text"])
                      for r in rows if f1db_drivers.get(r["driver_id"])])
        for r in rows:
            did = f1db_drivers.get(r["driver_id"])
            if not did:
                qual_skipped += 1
                continue
            cons = HV.constructor_for_f1db(r["constructor_id"], yr)
            if cons and not cur.execute("SELECT 1 FROM constructors WHERE id=?",
                                        (cons,)).fetchone():
                cons = None
            pos = int(r["position"]) if r["position"] else None
            cur.execute("""INSERT INTO qualifying (race_id,
                    driver_id, constructor_id, position, position_text,
                    driver_number, time, q1, q2, q3, gap, interval, laps,
                    confidence, source)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (rid, did, cons, pos, r["position_text"],
                 int(r["driver_number"]) if r["driver_number"] else None,
                 r["time"], r["q1"], r["q2"], r["q3"], r["gap"],
                 r["interval"], int(r["laps"]) if r["laps"] else None,
                 HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))
            qual_rows += cur.rowcount

        # The cross-check this table brings with it. Pole is held for every
        # race the Wikipedia pole harvest reaches, independently of F1DB, and
        # the fastest qualifier is usually that driver. Where they differ
        # nothing is recorded: a grid penalty or a sprint-set grid moves the
        # quickest driver off pole without making either source wrong about
        # the thing it describes, so this is a convention, not a
        # disagreement. verify.py pins the count and the race page shows both.
        stored_pole = cur.execute(
            "SELECT driver_id FROM race_entries WHERE race_id=? AND pole=1",
            (rid,)).fetchone()
        qp1 = cur.execute("SELECT driver_id FROM qualifying WHERE race_id=? "
                          "AND position=1", (rid,)).fetchone()
        if stored_pole and qp1 and stored_pole[0] != qp1[0]:
            pole_disagreements.append((yr, rnd, stored_pole[0], qp1[0]))

    if qual_rows:
        print(f"  qualifying: {qual_rows} rows over "
              f"{len(quali_by_race)} races; {qual_skipped} skipped for an "
              f"unresolvable driver; {len(pole_disagreements)} races where "
              f"the fastest qualifier is not the stored pole-sitter")


def _stage_24b_practice_and_sprint_qualifying(b):
    """practice and sprint qualifying, from F1DB"""
    cur = b.cur
    f1db_drivers = b.f1db_drivers

    # --- practice and sprint qualifying, from F1DB (LV-03)
    #
    # The two sessions of a weekend that set nothing the championship counts,
    # loaded the way qualifying is: same source, same licence, same driver
    # and constructor resolution, and a row whose driver the register cannot
    # place is counted and skipped rather than guessed. These are
    # classifications - one best lap per driver - and not the lap timing the
    # four empty tables are empty of.
    def num(v):
        return int(v) if v else None

    def constructor(cid, yr):
        cons = HV.constructor_for_f1db(cid, yr)
        if cons and not cur.execute("SELECT 1 FROM constructors WHERE id=?",
                                    (cons,)).fetchone():
            return None
        return cons

    practice = skipped = 0
    races = set()
    for r in HV.load_practice():
        yr, rnd = int(r["year"]), int(r["round"])
        rid = b.race_for(yr, rnd, "practice")
        if rid is None:
            continue
        did = f1db_drivers.get(r["driver_id"])
        if not did:
            skipped += 1
            continue
        cur.execute("""INSERT INTO practice (race_id, session, driver_id,
                constructor_id, position, position_text, driver_number, time,
                gap, interval, laps, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (rid, r["session"], did, constructor(r["constructor_id"], yr),
             num(r["position"]), r["position_text"] or None,
             num(r["driver_number"]), r["time"] or None, r["gap"] or None,
             r["interval"] or None, num(r["laps"]),
             HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))
        practice += 1
        races.add(rid)

    # Sprint qualifying belongs to a sprint weekend and to nothing else. A
    # row on a race the calendar does not hold as a sprint is one of the two
    # sources wrong about which weekend this was, and the build does not
    # choose between them.
    sq = sq_skipped = 0
    for r in HV.load_sprint_qualifying():
        yr, rnd = int(r["year"]), int(r["round"])
        rid = b.race_for(yr, rnd, "sprint qualifying")
        if rid is None:
            continue
        if not cur.execute("SELECT sprint FROM races WHERE id=?", (rid,)).fetchone()[0]:
            raise SystemExit(
                f"sprint qualifying: F1DB has a sprint qualifying session at "
                f"{yr} round {rnd}, which races does not hold as a sprint "
                f"weekend. One of the two is wrong; this build will not pick.")
        did = f1db_drivers.get(r["driver_id"])
        if not did:
            sq_skipped += 1
            continue
        cur.execute("""INSERT INTO sprint_qualifying (race_id, driver_id,
                constructor_id, position, position_text, driver_number, q1,
                q2, q3, gap, interval, laps, confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (rid, did, constructor(r["constructor_id"], yr),
             num(r["position"]), r["position_text"] or None,
             num(r["driver_number"]), r["q1"] or None, r["q2"] or None,
             r["q3"] or None, r["gap"] or None, r["interval"] or None,
             num(r["laps"]), HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))
        sq += 1

    # `practice_only` is derived, not stamped on F1DB_PRACTICE_DRIVERS. It
    # also needs no qualifying row: a driver who went no further than
    # pre-qualifying is not caught without it, since race_entries holds the
    # DNPQ rows, but a driver on a debut weekend caught between qualifying
    # and the race has a qualifying row and no race entry yet, and is not a
    # Friday driver (review of #714). The
    # register held two drivers with no race before LV-03, and Susie Wolff,
    # who ran FP1 in 2014 and 2015, is exactly this - Maria de Villota, who
    # tested and never ran a session, is not. So the flag is the fact it
    # names, for whoever it is true of. verify.py holds it both ways round.
    cur.execute("""UPDATE drivers SET practice_only =
        CASE WHEN NOT EXISTS (SELECT 1 FROM race_entries e WHERE e.driver_id = drivers.id)
              AND NOT EXISTS (SELECT 1 FROM qualifying q0 WHERE q0.driver_id = drivers.id)
              AND (EXISTS (SELECT 1 FROM practice p WHERE p.driver_id = drivers.id)
                   OR EXISTS (SELECT 1 FROM sprint_qualifying q WHERE q.driver_id = drivers.id))
             THEN 1 ELSE 0 END""")
    # A practice-only row with no seasons of its own takes them from the
    # sheets it is on, as the 53 admitted in stage 03 were given theirs.
    cur.execute("""UPDATE drivers SET
        first_season = (SELECT MIN(r.year) FROM practice p JOIN races r ON r.id = p.race_id
                         WHERE p.driver_id = drivers.id),
        last_season  = (SELECT MAX(r.year) FROM practice p JOIN races r ON r.id = p.race_id
                         WHERE p.driver_id = drivers.id)
        WHERE practice_only = 1 AND first_season IS NULL""")

    if practice or sq:
        print(f"  practice: {practice} rows over {len(races)} weekends, "
              f"{skipped} skipped for an unresolvable driver; sprint "
              f"qualifying: {sq} rows, {sq_skipped} skipped")


# The status_note of the register's and the race records' two readings of a
# career span (CD-25). A driver page shows these beside the open rows, and
# web/src/lib/disagreement.js names the same phrase, so it is one constant.
EACH_SIDE_RIGHT = "each side is right about something"


def _file_discrepancy(cur, kind, tbl, row_key, field, subject, stored,
                      derived, assessment, status, note=None):
    """File one row of `discrepancies`, and the one place its key is made
    (DA-09).

    `kind` is which two readings are compared - one word per filing site,
    and the schema's CHECK is the list - because one value can carry two
    disagreements: George Russell's poles hold a correction, and the first
    pole he takes after the external figure's date files the as-of lag on
    the same (tbl, row_key, field) (review finding, #661). `row_key` is spelt
    as schema.sql says: the row's key columns joined by '|', a leading part
    of them, or None for a figure no one row holds. The key follows from the
    four, so a row keeps its name for as long as it records the same fact.
    `status` is 'open', 'resolved' or 'explained' - the schema refuses any
    other - and `note` the phrase saying how. None goes in as NULL; the
    string 'NULL' is not a value.
    """
    key = (f"{tbl}.{field}[{row_key}]:{kind}" if row_key is not None
           else f"{tbl}.{field}[={stored}]:{kind}")
    cur.execute("""INSERT INTO discrepancies (key, kind, subject, tbl,
        row_key, field, stored_value, derived_value, assessment, status,
        status_note) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (key, kind, subject, tbl, row_key, field, stored, derived, assessment,
         status, note))


# The figures a curated car and its chassis both hold. Named rather than read
# off the two schemas, because the tables also share `races` and `wins`, which
# are derived from the race records and cannot disagree with anything.
CAR_CHASSIS_FIGURES = ("capacity_cc", "power_bhp", "weight_kg", "wheelbase_mm",
                       "track_front_mm", "track_rear_mm", "fuel_capacity_l")


def _file_car_chassis_disagreements(cur):
    """File every figure a car and its one chassis give differently (IA-28,
    IA-29).

    A car that is the whole of one chassis - exactly one names it as its
    design, under another id or the car's own - is one object with two rows,
    the same test wholeOfOneChassis() in web/src/queries/car.js makes. Its
    page shows the chassis's figure where there is one, so a
    figure the two rows disagree on is shown from one of them, and it is on
    the record here rather than picked silently. Each must be declared in
    CHASSIS_DISAGREEMENTS with its assessment: an undeclared one stops the
    build, and so does a declaration the rows no longer bear out."""
    declared = {}
    for car_id, field, why in CR.CHASSIS_DISAGREEMENTS:
        if field not in CAR_CHASSIS_FIGURES:
            raise SystemExit(f"CHASSIS_DISAGREEMENTS: {car_id}.{field} is not one "
                             f"of the figures compared, {', '.join(CAR_CHASSIS_FIGURES)}")
        if (car_id, field) in declared:
            raise SystemExit(f"CHASSIS_DISAGREEMENTS declares {car_id}.{field} twice")
        declared[(car_id, field)] = why
    found = {}
    for car_id, ch_id in cur.execute("""SELECT c.id, ch.id FROM cars c
            JOIN chassis ch ON ch.car_id = c.id
            WHERE (SELECT COUNT(*) FROM chassis x WHERE x.car_id = c.id) = 1
            ORDER BY c.id""").fetchall():
        for field in CAR_CHASSIS_FIGURES:
            ours = cur.execute(f"SELECT {field} FROM cars WHERE id=?", (car_id,)).fetchone()[0]
            theirs = cur.execute(f"SELECT {field} FROM chassis WHERE id=?", (ch_id,)).fetchone()[0]
            if ours is not None and theirs is not None and ours != theirs:
                found[(car_id, field)] = (ours, theirs)
    undeclared = sorted(set(found) - set(declared))
    if undeclared:
        raise SystemExit(
            "a car and its one chassis disagree, undeclared: "
            + "; ".join(f"{c}.{f} {found[(c, f)][0]} against {found[(c, f)][1]}"
                        for c, f in undeclared)
            + ". Declare each in data/cars.py CHASSIS_DISAGREEMENTS, with why.")
    stale = sorted(set(declared) - set(found))
    if stale:
        raise SystemExit(
            "CHASSIS_DISAGREEMENTS declares what the rows no longer disagree on: "
            + ", ".join(f"{c}.{f}" for c, f in stale)
            + ". Remove the declaration, or say what changed.")
    for (car_id, field), (ours, theirs) in sorted(found.items()):
        _file_discrepancy(cur, "car-chassis", "cars", car_id, field,
                          _full_name(cur, "cars", car_id), _points_text(ours),
                          _points_text(theirs), declared[(car_id, field)], "open")


def _file_session_sheet_disagreements(cur):
    """File every entry whose race result F1DB's own session sheets
    contradict (PM-62, #716).

    The three readings data/harvest.py SESSION_SHEET_DISAGREEMENTS describes,
    found from the rows: a DNPQ beside a qualifying row; a row on the
    pre-qualifying sheet and no qualifying row, placed above a driver who
    went through; and such a row, not so placed, beside a result that is
    neither DNPQ nor an exclusion. The sheets' reading is the derived value
    - DNQ, none for the second, where the sheets have him through and then
    give no result, and DNPQ. A sheet row with no place - an exclusion from
    pre-qualifying - is on the sheet, and is above nobody. Each must be
    declared with its assessment: an undeclared one stops the build, and so
    does a declaration the rows no longer bear out."""
    found = {}
    for yr, rnd, rid, did, text, qualified, on_sheet, pq in cur.execute("""
            SELECT r.year, r.round, e.race_id, e.driver_id, e.position_text,
                   EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = e.race_id
                           AND q.driver_id = e.driver_id),
                   EXISTS (SELECT 1 FROM practice p WHERE p.race_id = e.race_id
                           AND p.driver_id = e.driver_id AND p.session = 'pre_qualifying'),
                   (SELECT p.position FROM practice p WHERE p.race_id = e.race_id
                     AND p.driver_id = e.driver_id AND p.session = 'pre_qualifying')
              FROM race_entries e JOIN races r ON r.id = e.race_id
             ORDER BY r.year, r.round, e.driver_id""").fetchall():
        if text == "DNPQ" and qualified:
            found[(yr, rnd, did)] = (rid, text, "DNQ")
        elif not on_sheet or qualified:
            continue
        elif pq is not None and cur.execute("""SELECT 1 FROM practice p WHERE p.race_id = ?
                AND p.session = 'pre_qualifying' AND p.position > ?
                AND EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = p.race_id
                            AND q.driver_id = p.driver_id)""", (rid, pq)).fetchone():
            found[(yr, rnd, did)] = (rid, text, None)
        elif text not in ("DNPQ", "EX", "DSQ"):
            found[(yr, rnd, did)] = (rid, text, "DNPQ")
    declared = HV.SESSION_SHEET_DISAGREEMENTS
    undeclared = sorted(set(found) - set(declared))
    if undeclared:
        raise SystemExit(
            "F1DB's race result and its session sheets disagree, undeclared: "
            + "; ".join(f"{y} round {r} {d} ({found[(y, r, d)][1]})"
                        for y, r, d in undeclared)
            + ". Declare each in data/harvest.py SESSION_SHEET_DISAGREEMENTS, "
              "with what a second source says.")
    stale = sorted(set(declared) - set(found))
    if stale:
        raise SystemExit(
            "SESSION_SHEET_DISAGREEMENTS declares what the rows no longer "
            "contradict: " + ", ".join(f"{y} round {r} {d}" for y, r, d in stale)
            + ". Remove the declaration, or say what changed.")
    for (yr, rnd, did), (rid, text, sheets) in sorted(found.items()):
        status, note, why = declared[(yr, rnd, did)]
        _file_discrepancy(cur, "session-sheet", "race_entries", f"{rid}|{did}",
                          "position_text", f"{yr} round {rnd}", text, sheets,
                          why, status, note)


def _file_grid_sheet_disagreements(cur):
    """File every entry whose grid F1DB's race result and its own sheets give
    differently, as data/harvest.py GRID_SHEET_DISAGREEMENTS declares (PD-45,
    #520). The grid sheet is not harvested, so the build cannot find these;
    it holds each declaration to the stored grid and to the qualifying sheet,
    and stops at one the rows no longer bear out."""
    for (yr, rnd, did), (ours, theirs, status, note, why) in sorted(
            HV.GRID_SHEET_DISAGREEMENTS.items()):
        row = cur.execute("""SELECT e.race_id, e.grid, q.position
              FROM race_entries e JOIN races r ON r.id = e.race_id
              LEFT JOIN qualifying q ON q.race_id = e.race_id
                                    AND q.driver_id = e.driver_id
             WHERE r.year = ? AND r.round = ? AND e.driver_id = ?""",
            (yr, rnd, did)).fetchone()
        if row is None or (row[1], row[2]) != (ours, theirs):
            raise SystemExit(
                f"GRID_SHEET_DISAGREEMENTS declares {yr} round {rnd} {did} as grid "
                f"{ours} against {theirs} on the sheets, and the rows give "
                f"{'no entry' if row is None else f'{row[1]} against {row[2]}'}. "
                f"Remove the declaration, or say what changed.")
        _file_discrepancy(cur, "session-sheet", "race_entries", f"{row[0]}|{did}",
                          "grid", f"{yr} round {rnd}", str(ours), str(theirs),
                          why, status, note)


def _file_weather_disagreements(cur):
    """File every race whose reported weather and modelled day cannot both
    be true (AF-136), by data/harvest.py's rule: a wet race on a day the
    model holds no rain at the circuit, or a dry one on a heavy-precipitation
    day there. Open: neither source outranks the other here - a report can
    misremember, and a model can miss a shower or put one in the next
    valley - and a third reading, a contemporary race report, is what would
    settle one."""
    rows = cur.execute("""
        SELECT r.id, r.year, r.round, w.conditions, w.article,
               m.rain_mm, m.rain_hours, m.day
          FROM race_weather_reported w
          JOIN race_weather_modelled m ON m.race_id = w.race_id
          JOIN races r ON r.id = w.race_id
         WHERE (w.conditions = 'wet' AND m.rain_mm = 0)
            OR (w.conditions = 'dry' AND m.rain_mm >= ?)
         ORDER BY r.year, r.round""", (HV.WEATHER_HEAVY_MM,)).fetchall()
    for rid, yr, rnd, cond, article, mm, hours, day in rows:
        url = "https://en.wikipedia.org/wiki/" + article.replace(" ", "_")
        if cond == "wet":
            model = "no rain on the day, modelled"
            why = (f"The race's Wikipedia article reports rain or a wet "
                   f"track (race_weather_reported holds its words). ERA5's "
                   f"reanalysis of {day}, through Open-Meteo, holds no rain "
                   f"at all that day in the grid cell the circuit is in. A "
                   f"reanalysis can miss a shower over one track, and an "
                   f"article's phrase can misremember a race, so neither is "
                   f"overruled. Source: {url}; weather data by "
                   f"Open-Meteo.com, {HV.WEATHER_CREDIT_URL}")
        else:
            model = f"{_points_text(mm)} mm of rain on the day, modelled"
            why = (f"The race's Wikipedia article's words are read as dry: "
                   f"by data/harvest.py's rule, which finds no rain, showers "
                   f"or wet track in them, or by a reading declared there "
                   f"(race_weather_reported holds the words). ERA5's "
                   f"reanalysis of {day}, through Open-Meteo, holds "
                   f"{_points_text(mm)} mm of rain over "
                   f"{_points_text(hours)} hours of that day in the grid cell "
                   f"the circuit is in - a heavy-precipitation day, "
                   f"{_points_text(HV.WEATHER_HEAVY_MM)} mm or more. A daily "
                   f"total cannot say whether the rain fell during the race, "
                   f"and a grid cell is not the track, so neither is "
                   f"overruled. Source: {url}; weather data by "
                   f"Open-Meteo.com, {HV.WEATHER_CREDIT_URL}")
        _file_discrepancy(cur, "race-weather", "race_weather_reported",
                          str(rid), "conditions", f"{yr} round {rnd}", cond,
                          model, why, "open")
    return len(rows)


def _file_race_classification_disagreements(cur):
    """File every race result data/harvest.py
    RACE_CLASSIFICATION_DISAGREEMENTS says a second source classifies
    otherwise (DA-44, #753), on the race, where its page shows it.

    The second reading is in no table, so the rows cannot find these; the
    declaration is held to them instead. An entry the race records do not
    hold, or one whose result is no longer the one declared, stops the build,
    so a refresh that moves F1DB's reading reopens the question rather than
    filing the old answer beside the new value."""
    for (yr, rnd, did), (stored, other, status, note, why) in sorted(
            HV.RACE_CLASSIFICATION_DISAGREEMENTS.items()):
        row = cur.execute("""SELECT e.race_id, e.position_text FROM race_entries e
                JOIN races r ON r.id = e.race_id
               WHERE r.year = ? AND r.round = ? AND e.driver_id = ?""",
                          (yr, rnd, did)).fetchone()
        if row is None:
            raise SystemExit(
                f"RACE_CLASSIFICATION_DISAGREEMENTS names {yr} round {rnd} "
                f"{did}, and the race records hold no such entry.")
        if row[1] != stored:
            raise SystemExit(
                f"RACE_CLASSIFICATION_DISAGREEMENTS declares {yr} round {rnd} "
                f"{did} as {stored!r}, and the race records now hold "
                f"{row[1]!r}. Say what changed.")
        if other == stored:
            raise SystemExit(
                f"RACE_CLASSIFICATION_DISAGREEMENTS: {yr} round {rnd} {did} "
                f"gives the same reading twice, {stored!r}.")
        _file_discrepancy(cur, "race-classification", "race_entries",
                          f"{row[0]}|{did}", "position_text", f"{yr} round {rnd}",
                          stored, other, why, status, note)


def _table_words(year, table, after):
    """Which championship table a standings disagreement is about, in words:
    "2026 drivers' championship points after round 12"."""
    stage = "in the final table" if after is None else f"after round {after}"
    return f"{year} {table}' championship points {stage}"


def _full_name(cur, tbl, id_):
    """The display name of a driver, car or chassis, which is what a
    discrepancy's subject is. An id that names nothing stops the build: the
    INSERT ... SELECT this replaced filed no row for one, and said nothing."""
    row = cur.execute(f"SELECT full_name FROM {tbl} WHERE id=?", (id_,)).fetchone()
    if row is None:
        raise SystemExit(f"discrepancies: {tbl} has no row {id_!r} to file against")
    return row[0]


def _race_row_key(cur, year, rnd):
    """A race's entries as a discrepancy's row key: the race's id, which is
    the head of race_entries' natural key, and stable (ID_STABILITY)."""
    row = cur.execute("SELECT id FROM races WHERE year=? AND round=?",
                      (year, rnd)).fetchone()
    if row is None:
        raise SystemExit(f"discrepancies: no race {year} round {rnd} to file against")
    return str(row[0])


def _points_text(v):
    """A points figure, or any other, as a discrepancy row shows it: 104, not
    104.0."""
    return str(int(v)) if float(v).is_integer() else str(v)


def _race_seconds(text):
    """'2:24:01.612' or '1:23.456' as seconds; None for anything else."""
    try:
        parts = [float(p) for p in (text or "").split(":")]
    except ValueError:
        return None
    if not 1 < len(parts) <= 3:
        return None
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total


def _race_clock(seconds):
    h, rest = divmod(round(seconds * 1000), 3600000)
    m, rest = divmod(rest, 60000)
    return f"{h}:{m:02d}:{rest // 1000:02d}.{rest % 1000:03d}"


def _register_constructor(cur, f1db_id, yr):
    """This register's id for an F1DB constructor in a season, or None."""
    mapped = HV.constructor_for_f1db(f1db_id, yr)
    if mapped and cur.execute("SELECT 1 FROM constructors WHERE id=?",
                              (mapped,)).fetchone():
        return mapped
    return None


def _harvest_points(r):
    return float(r["points"]) if r["points"] not in (None, "") else 0.0


def _accounts_for(predicted, observed, tables):
    """Whether a change of points is the observed one exactly, on every
    entity of the tables the snapshot holds. formula1.com's two tables can
    stand after different rounds, and a change to a table this snapshot does
    not hold is not evidence either way (AF-39)."""
    held = {k: v for k, v in predicted.items() if k[0] in tables and abs(v) > 0.001}
    return held.keys() == observed.keys() and all(
        abs(held[k] - observed[k]) < 0.001 for k in observed)


def _one_penalty_explains(cur, yr, after, observed, tables, f1db_drivers):
    """The one race whose reclassification accounts for every points
    disagreement between an official snapshot and F1DB after the same round.

    `observed` maps (table_type, driver or constructor id) to official minus
    F1DB, and `tables` names the table types the snapshot holds. For each
    time penalty F1DB applied in a round up to `after`, the race is reordered
    without that one penalty - the finishers on the same lap re-sorted by
    time, each position keeping the points F1DB gave it - and the change in
    every driver's and constructor's points is compared with `observed`. Only
    an exact match on every entity is an explanation, and only a unique one
    is returned: this names a cause the build has checked, never a guess
    (AF-34). Returns a dict describing the race, or None.
    """
    by_round = {}
    for r in HV.load_race_results():
        if int(r["year"]) == yr and int(r["round"]) <= after:
            by_round.setdefault(int(r["round"]), []).append(r)

    found = []
    for rnd, rows in sorted(by_round.items()):
        for pen in rows:
            if not pen["time_penalty"] or not str(pen["position"]).isdigit():
                continue
            timed = [r for r in rows if str(r["position"]).isdigit()
                     and r["laps"] == pen["laps"]
                     and _race_seconds(r["time"]) is not None]
            timed.sort(key=lambda r: int(r["position"]))
            if pen not in timed or [_race_seconds(r["time"]) for r in timed] != sorted(
                    _race_seconds(r["time"]) for r in timed):
                continue
            unpenalised = _race_seconds(pen["time"]) - float(pen["time_penalty"])
            reordered = sorted(timed, key=lambda r: unpenalised if r is pen
                               else _race_seconds(r["time"]))
            if reordered == timed:
                continue
            slots = [int(r["position"]) for r in timed]
            at = {int(r["position"]): _harvest_points(r) for r in timed}
            predicted = {}
            moved = []
            for slot, r in zip(slots, reordered):
                delta = at[slot] - _harvest_points(r)
                if slot != int(r["position"]):
                    # Every driver who moves is named in the filed row, so an
                    # unresolvable one declines the explanation rather than
                    # failing the build later.
                    if not f1db_drivers.get(r["driver_id"]):
                        predicted = None
                        break
                    moved.append((r, slot))
                if not delta:
                    continue
                did = f1db_drivers.get(r["driver_id"])
                cid = _register_constructor(cur, r["constructor_id"], yr)
                if not did or not cid:
                    predicted = None
                    break
                for key in (("drivers", did), ("constructors", cid)):
                    predicted[key] = predicted.get(key, 0.0) + delta
            if predicted is None:
                continue
            if _accounts_for(predicted, observed, tables):
                found.append({"round": rnd, "penalised": pen,
                              "penalty": float(pen["time_penalty"]),
                              "unpenalised": unpenalised, "moved": moved})
    return found[0] if len(found) == 1 else None


def _declared_points(cur, yr, rnd, declared, f1db_drivers):
    """What a declared reclassification (data/current.py RECLASSIFICATIONS)
    does to the points: ({(table_type, id): change}, the first place it
    names). Each place keeps the points F1DB gave it and a driver the second
    order leaves out scores none. An order the harvest does not hold, or a
    pair that does not account for everybody who moves, stops the build."""
    def refuse(why):
        raise SystemExit(f"RECLASSIFICATIONS {yr} round {rnd}: {why}")

    before, after = declared["f1db"], declared["classified"]
    for field in ("why", "source"):
        if not (declared[field] or "").strip():
            refuse(f"no {field!r}. A declared cause says what happened and "
                   f"which document says so.")
    for order in (before, after):
        if not order or len(set(order)) != len(order):
            refuse("each order names at least one driver, and nobody twice.")
    if before == after:
        refuse("the two orders are the same.")
    rows = [r for r in HV.load_race_results()
            if int(r["year"]) == yr and int(r["round"]) == rnd]
    entered = {f1db_drivers.get(r["driver_id"]): r for r in rows}
    at = {}
    for r in rows:
        if str(r["position"]).isdigit():
            at.setdefault(int(r["position"]), []).append(r)
    strangers = [d for d in dict.fromkeys(before + after) if d not in entered]
    if strangers:
        refuse(f"F1DB's result has no entry for {', '.join(strangers)}.")
    if not str(entered[before[0]]["position"]).isdigit():
        refuse(f"F1DB does not classify {before[0]}, whom the first order opens with.")
    first = int(entered[before[0]]["position"])
    held = [f1db_drivers.get(r["driver_id"])
            for place in range(first, first + len(before)) for r in at.get(place, ())]
    if held != before:
        refuse(f"F1DB's order from {_ordinal(first)} is "
               f"{', '.join(str(d) for d in held)}, not {', '.join(before)}. "
               f"Say what changed.")
    if any(len(at.get(first + i, ())) != 1 for i in range(len(before))):
        refuse("the first order runs over a place F1DB gives to two drivers or "
               "to none, so what each place paid is not one figure.")
    for d in after:
        if d not in before and str(entered[d]["position"]).isdigit():
            refuse(f"{d} is classified {_ordinal(int(entered[d]['position']))} "
                   f"by F1DB and is not in the first order.")
    if len(before) != len(after) and first + len(before) - 1 != max(at):
        refuse(f"one order is longer, so everybody below moves: both run down to "
               f"F1DB's last classified finisher, {_ordinal(max(at))}.")

    pays = {place: _harvest_points(rs[0]) for place, rs in at.items()}
    for place in range(max(at) + 1, first + len(after)):
        if pays[max(at)]:
            refuse(f"F1DB classifies nobody {_ordinal(place)}, so what that place "
                   f"paid is not known.")
        pays[place] = 0.0
    scored = {d: pays[first + i] for i, d in enumerate(after)}
    change = {}
    for d in dict.fromkeys(before + after):
        delta = scored.get(d, 0.0) - _harvest_points(entered[d])
        if not delta:
            continue
        cid = _register_constructor(cur, entered[d]["constructor_id"], yr)
        if not cid:
            refuse(f"{d}'s constructor, {entered[d]['constructor_id']}, is not "
                   f"in the register.")
        for key in (("drivers", d), ("constructors", cid)):
            change[key] = change.get(key, 0.0) + delta
    return change, first


def _declared_causes(cur, unexplained, f1db_drivers):
    """{(year, round of the snapshot): cause} for each snapshot a declared
    reclassification accounts for (AF-39). `unexplained` maps the snapshots
    `_one_penalty_explains` found no cause for to (observed, tables). A
    declaration meets the standard a computed cause does - an exact match on
    every entity - and one that explains no snapshot stops the build. What
    that proves is the points: a place in the order that the tables cannot
    tell from another rests on the source."""
    causes = {}
    for (yr, rnd), declared in sorted(N.RECLASSIFICATIONS.items()):
        change, first = _declared_points(cur, yr, rnd, declared, f1db_drivers)
        explains = [snap for snap, (observed, tables) in unexplained.items()
                    if snap[0] == yr and snap[1] >= rnd
                    and _accounts_for(change, observed, tables)]
        if not explains:
            def said(points):
                return ", ".join(f"{eid} {v:+g}" for (_t, eid), v in
                                 sorted(points.items()) if abs(v) > 0.001) or "nothing"
            open_ = "; ".join(f"after round {a}: {said(o)}" for (y, a), (o, _t)
                              in sorted(unexplained.items()) if y == yr)
            raise SystemExit(
                f"RECLASSIFICATIONS {yr} round {rnd} accounts for no points "
                f"disagreement. Its orders move {said(change)}; the "
                f"disagreements still without a cause are "
                f"{open_ or 'none'}. Correct the orders, or remove the "
                f"declaration if the sources now agree or the build finds the "
                f"cause itself.")
        for snap in explains:
            if snap in causes:
                raise SystemExit(
                    f"RECLASSIFICATIONS: rounds {causes[snap]['round']} and {rnd} "
                    f"of {yr} each account for the table after round {snap[1]}, "
                    f"and the cause is one race. Remove the wrong one.")
            causes[snap] = {"round": rnd, "first": first, "declared": declared}
    return causes


def _stage_25_championship_standings(b):
    """championship standings, after every round and at season end"""
    cur = b.cur
    f1db_drivers = b.f1db_drivers

    # --- championship standings, after every round and at season end
    #
    # The hand-entered rows are loaded first and at 'verified' because they
    # come from formula1.com. F1DB fills everything they do not cover, and
    # where the two meet the F1DB row is not stored twice - it is CHECKED,
    # which is what makes the overlap worth having.
    std_rows = std_skipped = 0
    std_checked = std_conflicts = 0
    # Keyed on the season as well as the id, because the answer depends on
    # it: F1DB's `alfa-romeo` is this register's Alfa Romeo until 1985 and
    # Sauber from 2019. Keyed on the id alone, whichever season was read
    # first decided every other one, and all 109 constructors' rows of
    # 2019-2023 went in as `alfa-romeo` while the results of the same races
    # said `sauber` - one entrant under two ids in two tables (DA-28).
    f1db_cons = {}
    completed_seasons = {r[0] for r in cur.execute(
        """SELECT year FROM races GROUP BY year
           HAVING SUM(CASE WHEN status <> 'completed' THEN 1 ELSE 0 END) = 0""")}
    known_years = {r[0] for r in cur.execute("SELECT year FROM seasons")}
    last_round = dict(cur.execute("SELECT year, MAX(round) FROM races GROUP BY year"))
    conflicts = []
    # F1DB's season-level file for a season still being run: held here and
    # compared with F1DB's own table after its latest round, never stored.
    season_file = []
    for (yr, rnd, kind, pos, entity, engine, points) in (
            (r["year"], r["round"], r["table_type"], r["position"],
             r["entity_id"], r["engine_manufacturer_id"], r["points"])
            for r in HV.load_standings()):
        if int(yr) not in known_years:
            raise SystemExit(
                f"standings: {yr} is in the harvest but not in the season "
                f"register. Add the season to data/ before loading it.")
        yr = int(yr)
        after = int(rnd) if rnd else None
        if kind == "drivers":
            eid = f1db_drivers.get(entity)
        else:
            if (entity, yr) not in f1db_cons:
                f1db_cons[(entity, yr)] = HV.constructor_for_f1db(entity, yr)
            eid = f1db_cons[(entity, yr)]
            if eid and not cur.execute("SELECT 1 FROM constructors WHERE id=?",
                                       (eid,)).fetchone():
                eid = None
        if not eid:
            std_skipped += 1
            continue
        did = eid if kind == "drivers" else None
        cid = eid if kind == "constructors" else None
        # The engine is part of the constructors' championship entry, not a
        # decoration on it - losing it would merge two championship entries.
        # It is F1DB's own engine-manufacturer id, which is what the column
        # says it holds (DA-11). It used to be passed through the constructor
        # map and kept where the result happened to be an
        # engine_manufacturers id, which made the column's namespace depend
        # on a coincidence of spelling.
        engine_id = engine if kind == "constructors" and engine else None
        pts = float(points) if points not in (None, "") else None
        # A season-level file for a season still being run is not a FINAL
        # classification, it is the current one. Calling both 'final' put two
        # rows on the same key for 2026 and doubled every points total. It is
        # F1DB's running table after its latest round under another name,
        # so it is held to that table below and not stored beside it: two
        # rows of one source saying one thing are one fact twice (DA-01).
        if after:
            basis = "running"
        elif yr in completed_seasons:
            basis, after = "final", last_round[yr]
        else:
            season_file.append({
                "year": yr, "table_type": kind,
                "driver_id": did, "constructor_id": cid,
                "engine_id": engine_id, "points": pts,
                "position_text": str(pos) if pos else None})
            continue

        # The hand-entered rows predate this column and carry no engine, so
        # the overlap check matches on entity alone and only for the single
        # highest-placed entry - which is the one those rows describe.
        # ...and a mid-season snapshot is compared with F1DB's running table
        # AFTER THE SAME ROUND, which is the only like-for-like there is: the
        # snapshot's after_round says which round it stood after. Points only
        # accumulate, so a difference here is two sources disagreeing about
        # one classification, and it is recorded rather than resolved - after
        # the loop, where the disagreements of one snapshot can be read
        # together and traced to the race that causes them.
        existing = cur.execute("""SELECT points FROM standings
            WHERE year=? AND table_type=? AND driver_id IS ? AND constructor_id IS ?
              AND after_round=? AND basis=? AND source <> ? AND engine_id IS NULL""",
            (yr, kind, did, cid, after, basis, HV.F1DB_SOURCE)).fetchone()
        if existing is not None:
            std_checked += 1
            if (existing[0] is not None and pts is not None
                    and abs(existing[0] - pts) > 0.001):
                std_conflicts += 1
                conflicts.append((yr, kind, eid, None if basis == "final" else after,
                                  existing[0], pts, after))
            if basis == "final":
                continue

        cur.execute("""INSERT OR IGNORE INTO standings (year, table_type,
                position, position_text, entity, driver_id,
                constructor_id, engine_id, points, after_round, basis,
                confidence, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (yr, kind,
             int(pos) if str(pos).isdigit() else None, str(pos) if pos else None,
             _register_name(cur, kind, eid), did, cid,
             engine_id, pts, after, basis,
             HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))
        std_rows += cur.rowcount

    _file_points_disagreements(cur, conflicts, f1db_drivers)
    published = _latest_round_points(cur, season_file)
    std_corrected = _correct_standings_the_results_contradict(b)
    _hold_the_season_file_to_its_latest_round(cur, season_file, published)

    if std_rows:
        print(f"  standings: {std_rows} rows from F1DB; {std_checked} "
              f"end-of-season rows already held and checked "
              f"({std_conflicts} disagreed); {std_skipped} skipped for an "
              f"unresolvable entity"
              + (f"; {std_corrected} corrected against the results"
                 if std_corrected else ""))


def _correct_standings_the_results_contradict(b):
    """A standings round that repeats the round before it is a file that was
    not updated. That, and nothing else, is corrected here.

    2026 round 14: F1DB v2026.14.0 published round 13's constructor totals
    under round 14, all eleven of them, while its driver standings for the
    same round were current. Stored as published, the site said Mercedes had
    468 points when their two drivers had 503 between them.

    ONLY THE REPEAT IS CORRECTED. The first version corrected any figure the
    results contradicted, which meant an undeclared points deduction - a real
    decision by somebody, arriving without warning - would have been
    overwritten with this build's arithmetic and filed as though the source
    were wrong (review finding, #583). A disagreement that is not a repeated
    round stops the build and asks for a declaration, the same way an entity
    the results cannot reach does.

    What replaces a repeated figure is the sum of that entrant's race and
    sprint points over rounds 1..N, plus any decision declared in
    `data/current.py` - computed from the RESULTS and never from the previous
    round's stored total, so two consecutive stale rounds are each corrected
    to their own sum rather than one being built on the other.

    The published figure goes on the record in `discrepancies`. If correcting
    a round would reorder it, nothing is written: a position is a countback
    this build cannot do, and a person has to look.
    """
    cur = b.cur
    rule = _standings_rule()
    try:
        found = rule.violations(b.con)
    except rule.Unmappable as e:
        raise SystemExit(f"standings: {e}") from None
    if not found:
        return 0
    repeats, others = [], []
    for v in found:
        previous = cur.execute(
            """SELECT points FROM standings
                WHERE year=? AND table_type=? AND driver_id IS ?
                  AND constructor_id IS ? AND after_round=?
                  AND engine_id IS ? AND basis='running' AND source=?""",
            (v["year"], v["table_type"], v["driver_id"], v["constructor_id"],
             v["after_round"] - 1, v["engine_id"], HV.F1DB_SOURCE)).fetchone()
        if (previous and previous[0] is not None
                and abs(previous[0] - v["points"]) < 0.001):
            repeats.append(v)
        else:
            others.append(v)
    if others:
        raise SystemExit(
            "standings: "
            + "; ".join(rule.describe(v) for v in others[:4])
            + (f" (+{len(others) - 4} more)" if len(others) > 4 else "")
            + ". That is not a round repeating the one before it, so it is "
              "not a file that failed to update, and this build will not "
              "overwrite a figure a source published on its own arithmetic. "
              "A deduction, an exclusion or a re-entry is declared in "
              "STANDINGS_ADJUSTMENTS in data/current.py, with the round it "
              "took effect and why.")
    # F1DB's running rows only. A final row stands after the last round
    # too, and the official snapshot after its own, and neither is the file
    # that failed to update.
    for v in repeats:
        cur.execute(
            """UPDATE standings SET points = ?
                WHERE year=? AND table_type=? AND driver_id IS ?
                  AND constructor_id IS ? AND after_round=?
                  AND engine_id IS ? AND basis='running' AND source=?""",
            (v["expected"], v["year"], v["table_type"], v["driver_id"],
             v["constructor_id"], v["after_round"], v["engine_id"],
             HV.F1DB_SOURCE))
    corrected = len(repeats)
    for year, table, rnd in sorted({(v["year"], v["table_type"], v["after_round"])
                                    for v in repeats}):
        _refuse_a_reordered_round(cur, year, table, rnd)
        _file_a_standings_correction(
            cur, year, table, rnd,
            [v for v in repeats
             if (v["year"], v["table_type"], v["after_round"]) == (year, table, rnd)])
    left = rule.violations(b.con)
    if left:
        raise SystemExit(
            "standings: correcting against the results left "
            f"{len(left)} row(s) still wrong, beginning "
            f"{rule.describe(left[0])}. That is a fault in the correction "
            "itself, not a stale file; nothing further is written.")
    return corrected


def _refuse_a_reordered_round(cur, year, table, rnd):
    """The corrected points must leave the source's own order intact."""
    rows = cur.execute("""SELECT COALESCE(driver_id, constructor_id), position,
               points FROM standings
        WHERE year=? AND table_type=? AND after_round=? AND position IS NOT NULL
          AND basis='running' AND source=?
        ORDER BY position""", (year, table, rnd, HV.F1DB_SOURCE)).fetchall()
    by_points = sorted(rows, key=lambda r: -r[2] if r[2] is not None else 0)
    if [r[0] for r in rows] != [r[0] for r in by_points]:
        raise SystemExit(
            f"standings: correcting {year} {table} round {rnd} against the "
            "results puts the table in a different order from the one the "
            "source published. A position is a countback this build cannot "
            "do; a person has to look at it.")


def _file_a_standings_correction(cur, year, table, rnd, rows):
    """One discrepancies row per corrected round, naming what was published.

    Filed once, from the one pass, so `stored_value` is always what the source
    said and never an intermediate of this build's own (review finding, #583).
    """
    ident = _standings_rule().ident
    published = ", ".join(f"{ident(v)} {v['points']:g}" for v in rows)
    now = ", ".join(f"{ident(v)} {v['expected']:g}" for v in rows)
    # The whole table after the round - (year, table_type, after_round) is
    # the head of standings' key - since the repeat is the table's, not one
    # entrant's.
    _file_discrepancy(
        cur, "repeated-round", "standings", f"{year}|{table}|{rnd}", "points",
        f"{year} round {rnd}", published, now,
        f"{_table_words(year, table, rnd)}, repeated from round {rnd - 1}. "
        "F1DB's standings file for this round repeated the round before it "
        "while its own results for the round awarded points, so the table "
        "did not move for any entrant that scored. A running total is the "
        "sum of what the cars scored, so a repeated round cannot be right "
        "whatever the points system: what is stored is that sum, computed "
        "from this database's race and sprint results, and what the file "
        "said is the stored_value here. Expected to resolve itself upstream "
        "when the file is regenerated.",
        "open")


def _latest_round_row(cur, v):
    """F1DB's own row for this entry after the latest round it has counted
    that season, as (points, position_text), or None."""
    return cur.execute(
        """SELECT points, position_text FROM standings s
            WHERE s.year=? AND s.table_type=? AND s.driver_id IS ?
              AND s.constructor_id IS ?
              AND s.engine_id IS ? AND s.basis='running' AND s.source=?
              AND s.after_round = (SELECT MAX(x.after_round) FROM standings x
                                    WHERE x.year = s.year
                                      AND x.table_type = s.table_type
                                      AND x.basis='running' AND x.source = s.source)""",
        (v["year"], v["table_type"], v["driver_id"], v["constructor_id"],
         v["engine_id"], HV.F1DB_SOURCE)).fetchone()


def _latest_round_points(cur, season_file):
    """What the latest round said before the correction touched it."""
    return [(_latest_round_row(cur, v) or (None, None))[0] for v in season_file]


def _hold_the_season_file_to_its_latest_round(cur, season_file, published):
    """F1DB's season-level file for a season still being run is its running
    table after the latest round under another name. It is checked against
    that table and not stored beside it (DA-01).

    Until DA-01 it was stored, as a row with no after_round and `as_of =
    'current'`, and verify.py held it to exactly this: every one of the 34 in
    2026 matched the latest round in every column. Stored, it was the same
    fact twice in one source, and `after_round IS NULL` meant a finished
    season's classification in 1950-2025 and a running table in 2026.

    It agrees when the two list the same entries, both ways round, and each
    entry has the same position and either the figure the round now holds or
    the figure the round held before the correction put it back on the
    results: the season file lags the same way the per-round one does, and a
    lag the correction repaired is not a disagreement (review finding, #583).
    A figure neither file holds is the same figure. Anything else is two
    files of one source disagreeing about one table, a person has to look,
    and the build stops rather than keep either.
    """
    def same(a, b):
        return (a is None and b is None) or (
            a is not None and b is not None and abs(a - b) < 0.001)

    ident = _standings_rule().ident
    wrong = []
    for v, before in zip(season_file, published):
        row = _latest_round_row(cur, v)
        if row is None:
            wrong.append(f"{v['year']} {v['table_type']} {ident(v)}: "
                         f"in the season file and not in the latest round")
            continue
        now, position_text = row
        if position_text != v["position_text"] or not (
                same(now, v["points"]) or same(before, v["points"])):
            wrong.append(f"{v['year']} {v['table_type']} {ident(v)}: "
                         f"season file {v['position_text']} on {v['points']}, "
                         f"latest round {position_text} on {now}")
    # And the other way round: an entry the latest round holds and the
    # season file does not name.
    named = {(v["year"], v["table_type"], v["driver_id"], v["constructor_id"],
              v["engine_id"]) for v in season_file}
    for year, table in sorted({(v["year"], v["table_type"]) for v in season_file}):
        for did, cid, engine in cur.execute(
                """SELECT s.driver_id, s.constructor_id, s.engine_id FROM standings s
                    WHERE s.year=? AND s.table_type=? AND s.basis='running'
                      AND s.source=?
                      AND s.after_round = (SELECT MAX(x.after_round) FROM standings x
                                            WHERE x.year = s.year
                                              AND x.table_type = s.table_type
                                              AND x.basis='running'
                                              AND x.source = s.source)""",
                (year, table, HV.F1DB_SOURCE)):
            if (year, table, did, cid, engine) not in named:
                wrong.append(f"{year} {table} {did or cid}: in the latest round "
                             f"and not in the season file")
    if wrong:
        raise SystemExit(
            "standings: F1DB's season-level file disagrees with its own table "
            "after the latest round - " + "; ".join(wrong[:4])
            + (f" (+{len(wrong) - 4} more)" if len(wrong) > 4 else "")
            + ". The two are one table, so one of the files is wrong, and "
              "this build will not pick one.")


def _standings_row_key(yr, kind, after_round, basis, eid):
    """A discrepancy's row key on standings: the head of the table's natural
    key down to the entrant - year, table, the round it stands after, basis,
    and the id in the column its table names, so a constructor's leaves
    driver_id empty (DA-09, DA-31). It names both sources' rows for that
    entrant, as a disagreement between them should; `source` comes later in
    the key."""
    ids = [eid] if kind == "drivers" else ["", eid]
    return "|".join(str(p) for p in (yr, kind, after_round, basis, *ids))


def _file_points_disagreements(cur, conflicts, f1db_drivers):
    """One discrepancy per entity whose official and F1DB points differ, and
    - where one race accounts for all of a snapshot's differences - one on
    that race, which the points rows cite rather than restate (AF-34). The
    race is one the build finds, or one data/current.py RECLASSIFICATIONS
    declares and the build proves (AF-39)."""
    def name_of(kind, eid):
        row = cur.execute(
            "SELECT full_name FROM drivers WHERE id=?" if kind == "drivers"
            else "SELECT name FROM constructors WHERE id=?", (eid,)).fetchone()
        return row[0] if row else eid

    causes, unexplained, tables_at = {}, {}, {}
    for yr, after in sorted({(c[0], c[3]) for c in conflicts if c[3] is not None}):
        observed = {(kind, eid): official - f1db
                    for (y, kind, eid, a, official, f1db, _r) in conflicts
                    if (y, a) == (yr, after) and official is not None
                    and f1db is not None}
        tables = tables_at[(yr, after)] = {t for (t,) in cur.execute(
            """SELECT DISTINCT table_type FROM standings WHERE year=?
                 AND after_round=? AND basis='running' AND source <> ?""",
            (yr, after, HV.F1DB_SOURCE))}
        cause = _one_penalty_explains(cur, yr, after, observed, tables, f1db_drivers)
        if cause:
            causes[(yr, after)] = cause
        else:
            unexplained[(yr, after)] = (observed, tables)
    causes.update(_declared_causes(cur, unexplained, f1db_drivers))

    def listed(tables, verb="it lists"):
        return ("every " + " and ".join(
            w for t, w in (("drivers", "driver"), ("constructors", "constructor"))
            if t in tables) + f" {verb}")

    generic = ("formula1.com and F1DB give different championship points for "
               "the same entity at the same point in the season. The official "
               "figure is 'verified' and is not overwritten; v_standings_final "
               "shows whichever source's table has counted the most rounds, "
               "formula1.com's where both stand after the same round, and this "
               "row is what makes the difference visible.")
    for (yr, kind, eid, after, official, f1db, after_round) in conflicts:
        cause = causes.get((yr, after))
        if cause:
            race = cur.execute("SELECT name_used FROM races WHERE year=? AND round=?",
                               (yr, cause["round"])).fetchone()
            which = f"the {yr} {race[0]} (round {cause['round']})"
            if "declared" in cause:
                how = (f"scoring {which} in the second of the two finishing orders "
                       f"filed on it, and not in F1DB's,")
            else:
                pen = cause["penalised"]
                who = name_of("drivers", f1db_drivers[pen["driver_id"]])
                how = (f"reclassifying {which} without {who}'s "
                       f"{_points_text(cause['penalty'])}-second time penalty")
            text = (f"formula1.com's table after round {after} and F1DB's after the "
                    f"same round differ here, and the cause is one race: {how} "
                    f"reproduces formula1.com's table for "
                    f"{listed(tables_at[(yr, after)])}. The "
                    f"disagreement is filed on that race, '{yr} round "
                    f"{cause['round']}'; this row is its effect on the season total. "
                    f"The official figure is 'verified' and is not overwritten; "
                    f"v_standings_final shows whichever source's table has counted "
                    f"the most rounds.")
        else:
            text = generic
        # Subject is the display name, which is how a race page or a driver
        # page finds its disagreements; a constructor's page does the same on
        # constructors.name. The row key is the head of standings' own, which
        # names both sources' rows for that entity (_standings_row_key).
        # The field is the column, so the table and the round are said in
        # words at the head of the assessment: "points" alone on a driver's
        # page reads as a career total (review finding, #661).
        _file_discrepancy(cur, "final-table" if after is None else "running-table",
                          "standings",
                          _standings_row_key(yr, kind, after_round,
                                             "final" if after is None else "running", eid),
                          "points", name_of(kind, eid), _points_text(official),
                          _points_text(f1db), f"{_table_words(yr, kind, after)}. {text}",
                          "open")

    # One row per race, however many snapshots it is the cause of: the two
    # tables can stand after different rounds, and the race is one fact.
    by_race = {}
    for (yr, after), cause in sorted(causes.items()):
        by_race.setdefault((yr, cause["round"]), []).append((after, cause))
    for (yr, rnd), found in sorted(by_race.items()):
        afters = [after for after, _ in found]
        cause = found[0][1]
        n_points = sum(1 for c in conflicts if c[0] == yr and c[3] in afters)
        tables = set().union(*(tables_at[(yr, after)] for after in afters))
        proof = ("reproduces formula1.com's championship "
                 + (f"table after round {afters[0]} for {listed(tables)}, so the "
                    f"{n_points} points disagreements filed against that table"
                    if len(afters) == 1 else
                    f"tables after rounds {' and '.join(map(str, afters))} for "
                    f"{listed(tables, 'they list')}, so the {n_points} points "
                    f"disagreements filed against those tables")
                 + " are this one. The race entries hold F1DB's order.")
        if "declared" in cause:
            held, other, text = _declared_race_words(cause, name_of, proof)
        else:
            held, other, text = _penalty_race_words(cause, name_of, proof, f1db_drivers)
        _file_discrepancy(cur, "reclassification", "race_entries",
                          _race_row_key(cur, yr, rnd), "finish_position",
                          f"{yr} round {rnd}", ", ".join(held), ", ".join(other),
                          text, "open")


def _penalty_race_words(cause, name_of, proof, f1db_drivers):
    """The race row for a cause `_one_penalty_explains` found: F1DB's order,
    the other one, and the assessment."""
    pen = cause["penalised"]
    moved = sorted(cause["moved"], key=lambda m: int(m[0]["position"]))
    lo, hi = min(m[1] for m in moved), max(m[1] for m in moved)
    f1db_order = [name_of("drivers", f1db_drivers[r["driver_id"]]) for r, _ in moved]
    official_order = [name_of("drivers", f1db_drivers[r["driver_id"]])
                      for r, _ in sorted(moved, key=lambda m: m[1])]
    who = name_of("drivers", f1db_drivers[pen["driver_id"]])
    others = [n for n in f1db_order if n != who]
    slot = next(s for r, s in moved if r is pen)
    way = "down" if slot < int(pen["position"]) else "up"
    # The places, which the field used to name and a column cannot.
    return f1db_order, official_order, (
        f"Finishing order, {_ordinal(lo)} to {_ordinal(hi)}. "
        f"F1DB classifies {who} {_ordinal(int(pen['position']))} on "
        f"{pen['time']}, which includes a "
        f"{_points_text(cause['penalty'])}-second time penalty. Without it the "
        f"time is {_race_clock(cause['unpenalised'])}, "
        f"{_ordinal(slot)}, and "
        f"{', '.join(others[:-1]) + ' and ' + others[-1] if len(others) > 1 else others[0]} "
        f"each move {way} a place among the finishers timed on that lap. "
        f"Reclassifying this race that way, and nothing else, {proof} "
        f"Neither source says whether the penalty "
        f"stood - the FIA decision document for the event would - so this "
        f"stays open until it is read.")


def _declared_race_words(cause, name_of, proof):
    """The same for a cause data/current.py declares (AF-39)."""
    declared = cause["declared"]
    held, other = ([name_of("drivers", d) for d in declared[side]]
                   for side in ("f1db", "classified"))
    last = cause["first"] + max(len(held), len(other)) - 1
    places = (_ordinal(cause["first"]) if last == cause["first"]
              else f"{_ordinal(cause['first'])} to {_ordinal(last)}")
    alone = "".join(
        f" Only {whose} order classifies {n}."
        for whose, names, rest in (("F1DB's", held, other), ("the other", other, held))
        for n in names if n not in rest)
    return held, other, (
        f"Finishing order, {places}. {declared['why'].strip()}{alone} Scoring this "
        f"race in the second order, and nothing else, {proof} The points prove "
        f"only what a table can tell apart; the rest of the second order "
        f"rests on the source. "
        f"Source: {declared['source'].strip()}")


def _stage_26_pit_stops(b):
    """pit stops from F1DB, under their own source"""
    cur = b.cur
    f1db_drivers = b.f1db_drivers

    # --- pit stops from F1DB, under their own source
    #
    # The table is keyed on (race, source, driver, stop) precisely so that
    # F1DB, Jolpica and FastF1 can hold the same stop side by side and be
    # compared, rather than the last loader to run winning.
    pit_rows = pit_skipped = 0
    timed = 0
    stored = []
    for r in HV.load_f1db_pit_stops():
        rid = b.race_for(r["year"], r["round"], "pit stops")
        did = f1db_drivers.get(r["driver_id"])
        if rid is None or not did:
            pit_skipped += 1
            continue
        stored.append((r, rid, did))
    # Repeats are counted over the rows that reach the table, so an
    # undeclared repeat in a round not yet on the calendar, or for a driver
    # F1DB has and the register does not, is skipped with its rows rather
    # than refused (review of #1374).
    repeats = _pit_stop_repeats([r for r, _, _ in stored], HV.F1DB_PIT_STOP_REPEATS)
    ignored = {}
    for r, rid, did in stored:
        millis = _pit_millis(r)
        cur.execute("""INSERT OR IGNORE INTO pit_stops (race_id, driver_id,
                driver_key, stop_number, lap_number, pit_lane_seconds, source)
            VALUES (?,?,?,?,?,?,'f1db')""",
            (rid, did, did, int(r["stop"]) if r["stop"] else None,
             int(r["lap"]) if r["lap"] else None,
             millis / 1000 if millis is not None else None))
        pit_rows += cur.rowcount
        timed += cur.rowcount if millis is not None else 0
        if not cur.rowcount:
            race = (int(r["year"]), int(r["round"]))
            ignored[race] = ignored.get(race, 0) + 1
    # Every row the key turned away is a declared repeat, race by race, and
    # no other: a row lost to the key for any other reason - two F1DB
    # drivers read as one, say - is lost without a word, which is what
    # LV-13 found.
    if ignored != repeats:
        raise SystemExit(
            "pit stops: the F1DB rows the key turned away are not the "
            "declared repeats: "
            + "; ".join(f"{y} round {n} turned away {ignored.get((y, n), 0)}, "
                        f"repeats {repeats.get((y, n), 0)}"
                        for y, n in sorted(set(ignored) | set(repeats))
                        if ignored.get((y, n), 0) != repeats.get((y, n), 0)))
    if pit_rows:
        print(f"  pit stops: {pit_rows} rows from F1DB, {timed} with a "
              f"pit-lane time ({pit_skipped} skipped, "
              f"{sum(repeats.values())} declared repeats dropped)")


def _pit_stop_repeats(rows, declared):
    """{(year, round): rows repeating a stop already read}, for F1DB's pit
    stops, once it agrees with data/harvest.py F1DB_PIT_STOP_REPEATS
    (LV-13, #1159).

    A repeat is a row with a race, driver and stop already read, which the
    table's key keeps out. The build stops on a race whose count differs from
    the declaration - an undeclared repeat, a declaration no longer borne out,
    or a different number - and on a repeat that differs from the row it
    repeats, which is two readings of one stop rather than one read twice. A
    row with no stop number is not a repeat: the key holds each such row."""
    first, found, clashes = {}, {}, []
    for r in rows:
        if not r["stop"]:
            continue
        key = (int(r["year"]), int(r["round"]), r["driver_id"], int(r["stop"]))
        if key not in first:
            first[key] = r
        elif first[key] != r:
            clashes.append(key)
        else:
            found[key[:2]] = found.get(key[:2], 0) + 1
    if clashes:
        raise SystemExit(
            "pit stops: F1DB gives one stop two readings: "
            + "; ".join(f"{y} round {n} {d} stop {s}" for y, n, d, s in clashes)
            + ". Which is right is a choice for a second source, not the key.")
    wrong = [k for k in sorted(set(found) | set(declared))
             if found.get(k, 0) != declared.get(k, 0)]
    if wrong:
        raise SystemExit(
            "pit stops: F1DB's repeated stops differ from data/harvest.py "
            "F1DB_PIT_STOP_REPEATS: "
            + "; ".join(f"{y} round {n} repeats {found.get((y, n), 0)}, "
                        f"declared {declared.get((y, n), 0)}" for y, n in wrong)
            + ". Declare a repeat with what F1DB's file holds, or remove a "
              "declaration F1DB has corrected.")
    return found


def _pit_millis(r):
    """A pit stop's time in milliseconds, from F1DB's `time`.

    F1DB's schema calls `time` "the total time of the pit stop", and its
    `timeMillis` is that figure in milliseconds, worked out by F1DB's own
    build from `time` - which is why the YAML this harvest reads leaves
    `time_millis` empty, and why it is only the fallback here. It is the
    figure Jolpica publishes as a stop's `duration` - the two agree to the
    millisecond on 2025 Australia - and at over eight seconds on every row
    it is time in the pit lane, not the two or three seconds the car stood
    (docs/BUILD-NOTES.md, v2.11), so it goes in `pit_lane_seconds` and never
    `stationary_seconds` (AF-140). It is all the time in the pit lane: a
    car held there under a red flag or repaired there carries the wait,
    which is why hundreds of stops run past two minutes and schema.sql says
    so. It is written `ss.sss`, `m:ss.sss` or, once (2014 Britain),
    `h:mm:ss.sss`. Parsed in whole
    milliseconds, as F1DB parses it, so no float rounding moves a figure;
    a non-empty time that does not parse stops the build rather than
    becoming a NULL that reads as not established."""
    text = r["time"]
    if not text:
        return int(r["time_millis"]) if r["time_millis"] else None
    m = re.fullmatch(r"(?:(?:(\d+):)?(\d+):)?(\d+)\.(\d{3})", text)
    if not m:
        raise SystemExit(f"pit stops: F1DB time {text!r} at {r['year']} "
                         f"r{r['round']} {r['driver_id']} does not parse")
    h, mi, s, ms = (int(g) if g else 0 for g in m.groups())
    return ((h * 60 + mi) * 60 + s) * 1000 + ms


def _stage_27_notable_team_radio(b):
    """notable team radio: a small curated set, each checked against a written source"""
    cur = b.cur
    race_key = b.race_key

    # --- notable team radio. A small curated set, each checked against a
    # written source. The bulk radio index for 2018- is loaded separately by
    # tools/fastf1_load.py and is flagged notable=0.
    for (yr, rnd, did, speaker, channel, text, ctx, conf, src) in RA.NOTABLE_RADIO:
        rid = race_key.get((yr, rnd))
        if rid is None:
            raise SystemExit(f"notable radio: no race at {yr} r{rnd}")
        if did and not cur.execute("SELECT 1 FROM drivers WHERE id=?",
                                   (did,)).fetchone():
            raise SystemExit(f"notable radio: unknown driver {did}")
        cur.execute("""INSERT INTO team_radio (race_id, driver_id, speaker,
            channel, transcript, context, notable, confidence, source)
            VALUES (?,?,?,?,?,?,1,?,?)""",
            (rid, did, speaker, channel, text, ctx, conf, src))


def _stage_28_race_dates_and_missing_fastest_laps(b):
    """race dates, and the fastest lap where the harvest has none"""
    cur = b.cur
    f1db_drivers = b.f1db_drivers

    # --- the date each race was held
    #
    # 1,149 of 1,172 races carried no date, and the reason was structural
    # rather than factual: F1DB publishes one for every race back to
    # 1950-05-13, but it lives in the round's own race.yml and the results
    # loader only ever opened race-results.yml beside it. The file was there
    # the whole time and nothing read it. Every prerendered race page showed
    # "Dates -", and the SportsEvent JSON-LD could not emit startDate, which
    # is the one field a search engine most wants from an event.
    #
    # date_iso is set for EVERY race F1DB holds, over the calendar's last
    # day where a weekend was announced. The weekend itself - date_from and
    # date_to - is the calendar's and is not touched: F1DB states the race
    # day, not the days around it. Until DA-15 this also copied the day into
    # a `dates` display column wherever it was empty, which is how that
    # column came to be a duplicate on 98% of its rows.
    iso = 0
    for h in HV.load_race_dates():
        rid = b.race_for(h["year"], h["round"], "race dates")
        if rid is None:
            continue
        cur.execute("UPDATE races SET date_iso=? WHERE id=?", (h["date"], rid))
        iso += cur.rowcount

    # --- whether F1DB's calendar lists the round (SD-37)
    #
    # The site has to say when a race's result is late, at the reader's date
    # rather than a deploy's, and the rule decided on #786 has a half f1.db
    # did not carry: within a season F1DB's calendar holds, a round F1DB no
    # longer lists on its day is taken as cancelled or moved and is never
    # late. date_iso alone cannot say that - it is F1DB's day where F1DB
    # holds the round and the typed one otherwise, and nothing said which.
    # Read off the final date_iso, so it is the same test
    # .github/scripts/refresh_health.py makes against this database and the
    # harvest; schema.sql says what each value means.
    calendar = {(int(h["year"]), h["date"]) for h in HV.load_race_dates()}
    held_seasons = {year for year, _ in calendar}
    for rid, year, day in cur.execute(
            "SELECT id, year, date_iso FROM races").fetchall():
        listed = int((year, day) in calendar) if year in held_seasons else None
        cur.execute("UPDATE races SET on_f1db_calendar=? WHERE id=?",
                    (listed, rid))

    # --- the fastest lap, where the pole harvest has none
    #
    # Mirrors how grid 1 is handled above, and for the same reason.
    # race_entries.fastest_lap comes only from hand-written harvest/poles.txt
    # while the rest of a completed race refreshes from F1DB on a schedule,
    # so for a week after every Grand Prix a finished race has every other
    # field and a blank fastest lap. 2026 round 13 was sitting in exactly
    # that state.
    #
    # F1DB fills the VACANCY only. Where the harvest already names someone,
    # it keeps the slot - it is the older, hand-checked source - and a
    # disagreement is recorded rather than resolved quietly.
    # The shared-fastest-lap names stage 17 held back until the
    # classification had created their entries. One that still has none is
    # refused: the share names a driver this database does not hold in the
    # race, and an entry is not invented to carry it.
    for yr_, rnd_, rid, did, n, source in b.deferred_fastest_laps:
        if cur.execute("UPDATE race_entries SET fastest_lap=1, "
                       "fastest_lap_shared=? WHERE race_id=? AND driver_id=?",
                       (n, rid, did)).rowcount != 1:
            raise SystemExit(
                f"shared fastest lap {yr_} r{rnd_}: {did} has no entry in the "
                f"race after the classification load")
        b.credits[(rid, did, "fastest_lap")] = source

    fl_filled = 0
    fl_no_entry = 0
    fl_disagreements = []
    # F1DB writes a tie as several rows at position 1, so a race's fastest
    # lap is the set of its rows, and a share is how many there are.
    f1db_fl = {}
    for h in HV.load_fastest_laps():
        f1db_fl.setdefault((h["year"], h["round"]), []).append(h)
    for (yr_, rnd_), hs in f1db_fl.items():
        rid = b.race_for(yr_, rnd_, "fastest laps")
        if rid is None:
            continue
        held = [r[0] for r in cur.execute(
            "SELECT driver_id FROM race_entries WHERE race_id=? AND "
            "fastest_lap=1", (rid,))]
        if held:
            # One disagreement per race, whoever of F1DB's it names that the
            # harvest does not, so a tie never files the same key twice.
            missing = [d for d in (f1db_drivers.get(h["driver_id"]) for h in hs)
                       if d and d not in held]
            if missing:
                fl_disagreements.append(
                    (yr_, rnd_, " / ".join(held), " / ".join(missing), len(hs)))
            continue
        for h in hs:
            did = f1db_drivers.get(h["driver_id"])
            if not did:
                continue
            row = cur.execute("SELECT id FROM race_entries WHERE race_id=? AND "
                              "driver_id=?", (rid, did)).fetchone()
            if row is None:
                # F1DB names a driver this database has no entry for in that
                # race. Inventing the entry to hang a fastest lap on it would
                # be asserting a start nothing here supports, so it is counted
                # and skipped.
                fl_no_entry += 1
                continue
            cur.execute("UPDATE race_entries SET fastest_lap=1, "
                        "fastest_lap_shared=? WHERE id=?", (len(hs), row[0]))
            b.credits[(rid, did, "fastest_lap")] = HV.F1DB_SOURCE
            fl_filled += 1

    for yr_, rnd_, ours_, theirs_, shared_ in fl_disagreements:
        status_, note_, assessment_ = HV.FASTEST_LAP_DISAGREEMENTS.get(
            (int(yr_), int(rnd_)),
            ("open", None,
             f"F1DB records the fastest lap of the race as shared by "
             f"{shared_} drivers on the same time, and the pole harvest "
             f"credits fewer of them. The harvest keeps the slot because it is "
             f"hand-checked and older; the shared reading is recorded here so "
             f"somebody can look at it." if shared_ > 1 else
             "The pole harvest and F1DB name different drivers as setting "
             "the fastest lap of the race. Both are describing the same "
             "thing, so one of them is wrong. The harvest keeps the slot "
             "because it is hand-checked and older; the other reading is "
             "recorded here so somebody can look at it."))
        _file_discrepancy(cur, "f1db-fastest-lap", "race_entries",
                          _race_row_key(cur, int(yr_), int(rnd_)),
                          "fastest_lap", f"{yr_} round {rnd_}", ours_, theirs_,
                          assessment_, status_, note_)

    print(f"  race dates: {iso} ISO days from F1DB; fastest laps: "
          f"{fl_filled} filled, {len(fl_disagreements)} disagreements, "
          f"{fl_no_entry} with no matching entry")

    _claim_the_credits_a_rows_source_does_not_give(cur, b.credits)


def _claim_the_credits_a_rows_source_does_not_give(cur, credits):
    """a claim for each pole and fastest lap its entry's `source` does not give

    PM-55. An entry's `source` is who established its finishing position; the
    credits on it are the season article's, the race article's for a restored
    share, or F1DB's where the harvest names nobody. Here, because this is
    the stage that writes the last credit, and the stage that settles an
    entry's `source` (21) is behind it. `credits` was filled where each flag
    was, so a flag set somewhere that says no source stops the build.
    CLAIM_EXCEPTIONS in data/current.py declares the two columns.
    """
    claimed = {"pole": 0, "fastest_lap": 0}
    unnamed = []
    for rid, did, source, pole, fastest_lap in cur.execute(
            """SELECT race_id, driver_id, source, pole, fastest_lap
                 FROM race_entries WHERE pole = 1 OR fastest_lap = 1
                ORDER BY id""").fetchall():
        for field, credited in (("pole", pole), ("fastest_lap", fastest_lap)):
            if not credited:
                continue
            given_by = credits.get((rid, did, field))
            if given_by is None:
                unnamed.append(f"race {rid} {did} {field}")
            elif given_by != source:
                cur.execute("""INSERT INTO claims (tbl, row_key, field, value_given,
                    source) VALUES ('race_entries', ?, ?, '1', ?)""",
                    (f"{rid}|{did}", field, given_by))
                claimed[field] += 1
    if unnamed:
        raise SystemExit("race entry credits: no source was noted for "
                         + ", ".join(unnamed[:5]))
    print(f"  race entries: {claimed['pole']} poles and {claimed['fastest_lap']} "
          f"fastest laps claimed from a source other than the one the entry cites")


def _stage_29_official_career_figures(b):
    """career figures from the official driver pages"""
    cur = b.cur

    # --- career figures checked against the official driver pages.
    # Entries, starts and points are not derivable from the race records this
    # database holds, so they are stored directly. Wins, poles and - since
    # v2.7, when second and third place were harvested for every race -
    # PODIUMS are derivable, so the official figures go to the external
    # columns to be compared against the derived ones.
    for did, (entries, starts, wins, podiums, poles, pts) in D.VERIFIED_STATS.items():
        n = cur.execute("""UPDATE drivers SET entries=?, starts=?,
            podiums_external=?, career_points=?, stats_as_of=?,
            wins_external=?, poles_external=?,
            external_source=?, confidence='verified' WHERE id=?""",
            (entries, starts, podiums, pts, D.STATS_AS_OF, wins, poles,
             "formula1.com driver page, " + D.STATS_AS_OF, did)).rowcount
        if n != 1:
            raise SystemExit(f"VERIFIED_STATS: no driver row for {did!r}")
        # The claims follow the columns: the three figures this fetch gave
        # are claimed, dated, replacing whatever backed the column before.
        # The fastest-lap total, which it did not give, stays as it was -
        # typed, and unclaimed until stage 30 checks it against F1DB - and
        # stage 30 rewrites external_source to name both.
        for field, value in (("wins_external", wins), ("poles_external", poles),
                             ("podiums_external", podiums)):
            cur.execute("""DELETE FROM claims WHERE tbl = 'drivers'
                AND row_key = ? AND field = ?""", (did, field))
            if value is not None:
                cur.execute("""INSERT INTO claims (tbl, row_key, field,
                    value_given, as_of, source) VALUES ('drivers',?,?,?,?,?)""",
                    (did, field, str(value), D.STATS_AS_OF,
                     "https://www.formula1.com/en/drivers"))


def _stage_30_career_totals_and_known_gaps(b):
    """career totals counted from the race records and held to the outside figures, and the known gaps"""
    cur = b.cur

    # --- derived win totals
    # Fill constructor win counts that are not typed - every constructor
    # still racing among them, since stage 4 refuses a typed one (CR-117) -
    # and correct rows where the stored figure counted something other than
    # constructor wins. Every other stored figure was reconciled against the
    # derived count during construction; see verify.py.
    cur.execute("""UPDATE constructors SET wins = (
            SELECT COUNT(DISTINCT e.race_id) FROM race_entries e
              WHERE e.constructor_id = constructors.id AND e.finish_position = 1)
        WHERE wins IS NULL""")
    cur.execute("""UPDATE constructors SET wins = NULL,
        notes = notes || ' Its Grand Prix victories are credited to the Cooper and Lotus '
                      || 'chassis it entered, so it holds no constructor win total of its own.'
        WHERE id = 'rob-walker'""")
    # Racing Bulls is still racing, so its figure is the derived one, which
    # already leaves out the wins it took under earlier names; its own note in
    # data/teams.py says where they are credited, without a count that would
    # go stale at its next win (CR-120). Sauber has stopped, so its typed
    # figure, which counted its one, is corrected.
    cur.execute("UPDATE constructors SET wins = 0, notes = notes || ? WHERE id = 'sauber'",
                (" Its single victory is credited to BMW Sauber, the constructor name in "
                 "use in 2008.",))

    cur.execute("""UPDATE drivers SET wins = (
            SELECT COUNT(*) FROM race_entries e
            WHERE e.driver_id = drivers.id AND e.finish_position = 1)""")

    # The race records now cover every championship race, 1950-2026, so the
    # derived counts are the authoritative internal figure. Preserve whatever
    # was hand-entered or externally checked in the *_external columns first,
    # then overwrite the main columns from the race data.
    # Corrections to external figures that were checked and found wrong.
    for did, field, old, new, reason, new_source in HV.CORRECTIONS:
        n = cur.execute(f"""UPDATE drivers SET {field}_external = ?
            WHERE id = ? AND {field}_external = ?""", (new, did, old)).rowcount
        if n != 1:
            raise SystemExit(f"correction did not apply: {did} {field} {old}->{new}")
        # The claim moves with the column. A new source replaces the old one,
        # and the old value is on the record in `discrepancies` below; no new
        # source means the old one was mistyped and keeps its claim - or, for
        # a hand-typed figure, keeps having none.
        n = cur.execute("""UPDATE claims SET value_given = ?,
                source = COALESCE(?, source),
                as_of = CASE WHEN ? IS NULL THEN as_of END
            WHERE tbl = 'drivers' AND row_key = ? AND field = ?
              AND value_given = ?""",
            (str(new), new_source, new_source, did, f"{field}_external",
             str(old))).rowcount
        if n == 0 and new_source is not None:
            cur.execute("""INSERT INTO claims (tbl, row_key, field,
                value_given, source) VALUES ('drivers',?,?,?,?)""",
                (did, f"{field}_external", str(new), new_source))
        elif n > 1:
            raise SystemExit(f"correction: {n} claims back {did} {field} = {old}")

    _resource_typed_career_figures(cur, b.f1db_drivers)

    cur.execute("""UPDATE drivers SET poles = (
            SELECT COUNT(*) FROM race_entries e
            WHERE e.driver_id = drivers.id AND e.pole = 1)""")
    cur.execute("""UPDATE drivers SET fastest_laps = (
            SELECT COUNT(*) FROM race_entries e
            WHERE e.driver_id = drivers.id AND e.fastest_lap = 1)""")
    # Podiums are derivable ONLY when second and third places are present.
    # Without them, counting finish_position 1-3 would just be the win count
    # wearing a different name, so the authored figure is left alone and
    # drivers.podiums stays hand-entered, as it was before v2.7.
    have_podiums = cur.execute("""SELECT COUNT(*) FROM race_entries
        WHERE finish_position IN (2, 3)""").fetchone()[0]
    if have_podiums:
        cur.execute("""UPDATE drivers SET podiums = (
                SELECT COUNT(DISTINCT e.race_id) FROM race_entries e
                WHERE e.driver_id = drivers.id
                  AND e.finish_position BETWEEN 1 AND 3)""")
    else:
        cur.execute("UPDATE drivers SET podiums = podiums_external "
                    "WHERE podiums_external IS NOT NULL")
    # A driver the register holds with no span at all - the pole-only and
    # podium-only harvests insert none - takes it from the race records
    # (CR-104). A stored span is never overwritten here: where one differs
    # from the records it is a career-span row in discrepancies, and verify.py
    # holds the rest to MIN and MAX of the race years. An active driver is
    # left alone, since filling both ends would close the open span; one
    # typed with no first season fails verify.py instead.
    cur.execute("""UPDATE drivers SET
        first_season = (SELECT MIN(r.year) FROM race_entries e
            JOIN races r ON r.id = e.race_id WHERE e.driver_id = drivers.id),
        last_season  = (SELECT MAX(r.year) FROM race_entries e
            JOIN races r ON r.id = e.race_id WHERE e.driver_id = drivers.id)
        WHERE first_season IS NULL AND last_season IS NULL
          AND COALESCE(status, '') != 'active'
          AND EXISTS (SELECT 1 FROM race_entries e
                      WHERE e.driver_id = drivers.id)""")

    # Indianapolis winners: their championship span is exactly the years they
    # won, so take it from the race data rather than asserting it.
    for did, *_ in HV.INDY_WINNERS:
        cur.execute("""UPDATE drivers SET
            first_season = (SELECT MIN(r.year) FROM race_entries e
                JOIN races r ON r.id=e.race_id WHERE e.driver_id=?),
            last_season  = (SELECT MAX(r.year) FROM race_entries e
                JOIN races r ON r.id=e.race_id WHERE e.driver_id=?)
            WHERE id = ?""", (did, did, did))

    for i, key, field, area, state, reader, desc, res in HV.KNOWN_GAPS:
        cur.execute("""INSERT INTO known_gaps (id, key, field, area, state,
            reader, description, resolution)
            VALUES (?,?,?,?,?,?,?,?)""",
            (i, key, field, area, state, reader, desc, res))
    # A race's rows the refresh held back (AF-90, [D-56]): one open row each,
    # after the written ones, from harvest/held.txt. The rows themselves are
    # already out of the harvest file; this is the record that they are
    # missing and why. A hold that names no race is a hold of nothing.
    next_id = max(g[0] for g in HV.KNOWN_GAPS) + 1
    for k, held in enumerate(HV.load_held()):
        race = cur.execute("SELECT name_used FROM races WHERE year = ? AND round = ?",
                           held[1:3]).fetchone()
        if race is None:
            raise SystemExit(f"harvest/held.txt holds back {held[0]} for {held[1]} round "
                             f"{held[2]}, which is not a race in the register")
        cur.execute("""INSERT INTO known_gaps (id, key, field, area, state,
            reader, description, resolution) VALUES (?,?,?,?,?,?,?,?)""",
                    HV.held_gap(next_id + k, held, race[0]))
    # races_affected is left NULL here and measured in stage 42,
    # once the chassis links and the qualifying sheets it counts are loaded.

    # Record every stored-vs-derived difference, and assert that each one is
    # either explained by a known gap (the driver was still racing in a season
    # the harvest could not reach) or explicitly declared above.
    for i, (did, field, old, new, reason, _src) in enumerate(HV.CORRECTIONS, 1):
        _file_discrepancy(cur, "correction", "drivers", did, field,
                          _full_name(cur, "drivers", did), str(old), str(new),
                          reason, "resolved", "corrected")

    # Compare the externally sourced career figure against the figure derived
    # from the race records. Any difference must be declared; a new one fails
    # the build.
    declared = {(d, f): a for d, f, a in HV.DECLARED_DISCREPANCIES}
    for r in cur.execute("""SELECT id, full_name, wins, wins_external,
        poles, poles_external, fastest_laps, fastest_laps_external,
        last_season FROM drivers""").fetchall():
        for field, derived, external in (("wins", r[2], r[3]),
                                         ("poles", r[4], r[5]),
                                         ("fastest_laps", r[6], r[7])):
            if external is None or external == derived:
                continue
            key = (r[0], field)
            if key in declared:
                assessment, status, note = declared[key], "open", "needs official check"
            elif r[8] is None and external < derived:
                # still racing: the external figure was true on its as-of date
                # and the driver has added to it since
                assessment = ("Driver is still competing. The external figure was "
                              "correct on its as-of date; the derived figure includes "
                              "races run since. Not an error.")
                status, note = "explained", "external figure is older"
            else:
                raise SystemExit(
                    f"UNEXPLAINED discrepancy: {r[1]} {field} "
                    f"external {external}, derived {derived}")
            _file_discrepancy(cur, "external-figure", "drivers", r[0], field, r[1],
                              str(external), str(derived), assessment, status, note)

    _reconcile_stored_totals(cur)


# The career figures stored as a source gave them and never recounted (DA-16),
# which DA-42 compares with the race records' count of each.
STORED_TOTALS = ("entries", "starts", "career_points")


def stored_total_readings(cur, until=None):
    """{(driver_id, field): (stored, the race records' count)} for every
    stored entries, starts and career_points figure (DA-42).

    The records' entries are the rows race_entries holds for the driver, its
    starts those of them STARTED admits, and its points those rows' points
    and his sprint_results'. Points are held to two places on both sides,
    because the records hold a seventh of a point as 0.14. `until`, an ISO
    day, counts only the races run by then: what the records said on the
    date a dated figure was read."""
    dated = "" if until is None else "AND r.date_iso <= :until"
    out = {}
    for did, entries, starts, pts, n, s, p in cur.execute(f"""
            WITH e AS (SELECT e.driver_id, COUNT(*) AS n,
                              SUM(CASE WHEN {STARTED} THEN 1 ELSE 0 END) AS s,
                              TOTAL(e.points) AS p
                         FROM race_entries e JOIN races r ON r.id = e.race_id
                        WHERE 1 {dated} GROUP BY e.driver_id),
                 x AS (SELECT x.driver_id, TOTAL(x.points) AS p
                         FROM sprint_results x JOIN races r ON r.id = x.race_id
                        WHERE 1 {dated} GROUP BY x.driver_id)
            SELECT d.id, d.entries, d.starts, d.career_points,
                   COALESCE(e.n, 0), COALESCE(e.s, 0),
                   COALESCE(e.p, 0) + COALESCE(x.p, 0)
              FROM drivers d
              LEFT JOIN e ON e.driver_id = d.id
              LEFT JOIN x ON x.driver_id = d.id
             WHERE d.entries IS NOT NULL OR d.starts IS NOT NULL
                OR d.career_points IS NOT NULL
             ORDER BY d.id""", {"until": until}).fetchall():
        for field, stored, counted in (("entries", entries, n), ("starts", starts, s),
                                       ("career_points", pts, p)):
            if stored is not None:
                out[(did, field)] = ((round(stored, 2), round(counted, 2))
                                     if field == "career_points" else (stored, counted))
    return out


def _reconcile_stored_totals(cur):
    """The stored career figures against the race records (DA-42).

    Correct the typed figures no source gives, keeping the typed value on the
    record; then file every difference that remains, and refuse one nothing
    accounts for. data/harvest.py, above STORED_TOTALS_CORRECTED, says what
    accounts for one."""
    for did, field, typed, fixed, why in HV.STORED_TOTALS_CORRECTED:
        if field not in STORED_TOTALS:
            raise SystemExit(f"STORED_TOTALS_CORRECTED {did}: {field!r} is not a "
                             f"stored career figure")
        n = cur.execute(f"""UPDATE drivers SET {field} = ?
            WHERE id = ? AND ABS({field} - ?) < 0.001""", (fixed, did, typed)).rowcount
        if n != 1:
            raise SystemExit(f"STORED_TOTALS_CORRECTED {did} {field}: the row does "
                             f"not hold the typed {typed} it corrects")
        _file_discrepancy(cur, "correction", "drivers", did, field,
                          _full_name(cur, "drivers", did), _points_text(typed),
                          _points_text(fixed), why, "resolved", "corrected")

    declared = {}
    for did, field, stored, counted, status, note, why in HV.STORED_TOTALS_DECLARED:
        if (did, field) in declared:
            raise SystemExit(f"STORED_TOTALS_DECLARED declares {did} {field} twice")
        declared[(did, field)] = (stored, counted, status, note, why)
    # A dated figure - a current driver's, read from formula1.com on the day
    # stats_as_of gives - is compared with the records as they stood on that
    # day, so the races run since are never what explains a difference unless
    # they are the whole of it, and a declaration about one does not go stale
    # at the next race.
    as_of, then = {}, {}
    for did, stamp in cur.execute("""SELECT id, stats_as_of FROM drivers
            WHERE stats_as_of IS NOT NULL""").fetchall():
        day = re.match(r"\d{4}-\d{2}-\d{2}\b", stamp)
        if day is None:
            raise SystemExit(f"{did}: stats_as_of {stamp!r} does not open with its day")
        as_of[did] = (stamp, day.group(0))
    for day in sorted({d for _s, d in as_of.values()}):
        then[day] = stored_total_readings(cur, until=day)
    for (did, field), (stored, counted) in stored_total_readings(cur).items():
        declaration = declared.pop((did, field), None)
        if stored == counted:
            if declaration is not None:
                raise SystemExit(
                    f"STORED_TOTALS_DECLARED {did} {field}: declares {declaration[0]} "
                    f"against {declaration[1]}, and both now read {stored}")
            continue
        name = _full_name(cur, "drivers", did)
        # What the declaration's second figure is: the records then, for a
        # dated figure, and the records now for any other.
        compared = then[as_of[did][1]][(did, field)][1] if did in as_of else counted
        if declaration is not None:
            if declaration[:2] != (stored, compared):
                raise SystemExit(
                    f"STORED_TOTALS_DECLARED {did} {field}: declares {declaration[0]} "
                    f"against {declaration[1]}, and the database holds {stored} "
                    f"against the race records' {compared}. Read the reason again.")
            status, note, why = declaration[2:]
        elif did in as_of and compared == stored:
            status, note = "explained", "external figure is older"
            why = (f"Driver is still competing. The stored figure is formula1.com's, "
                   f"read on {as_of[did][0]}, and the race records counted to that "
                   f"day give the same; the difference is the races run since. "
                   f"Not an error.")
        else:
            dated = (f", {compared} counted to {as_of[did][1]}, the day the stored "
                     f"figure was read" if did in as_of else "")
            raise SystemExit(
                f"UNEXPLAINED: {name} {field} is stored as {stored}, and the race "
                f"records give {counted}{dated}. Correct it in "
                f"STORED_TOTALS_CORRECTED or declare it in STORED_TOTALS_DECLARED, "
                f"data/harvest.py.")
        _file_discrepancy(cur, "stored-total", "drivers", did, field, name,
                          _points_text(stored), _points_text(counted), why, status, note)
    if declared:
        raise SystemExit(f"STORED_TOTALS_DECLARED declares {sorted(declared)}, which "
                         f"no stored figure needed")


def _resource_typed_career_figures(cur, f1db_drivers):
    """The career figures typed from reference records nobody named, each
    checked against a named source (PM-57, #624).

    Every *_external figure still without a claim was typed into the data
    modules. F1DB's own published career total is the named source each is
    checked against; data/harvest.py, above RESOURCED_ELSEWHERE, says what
    each outcome does. After this no external figure is held without a claim,
    which verify.py holds without exception.

    `f1db_drivers` is stage 21's map, F1DB id -> ours: drivers.f1db_id is not
    written until stage 36.
    """
    release, totals = HV.load_f1db_driver_totals()
    f1db_of = {ours: theirs for theirs, ours in f1db_drivers.items()}
    elsewhere = dict(HV.RESOURCED_ELSEWHERE)
    no_source = set(HV.CAREER_FIGURES_NO_SOURCE)
    removed = set()

    def counted(did, field):
        """The count in the race records as they stand, read here because
        poles and fastest laps are not re-derived until after this runs."""
        flag = {"wins": "e.finish_position = 1", "poles": "e.pole = 1",
                "fastest_laps": "e.fastest_lap = 1"}[field]
        return cur.execute(f"""SELECT COUNT(*) FROM race_entries e
            WHERE e.driver_id = ? AND {flag}""", (did,)).fetchone()[0]

    def claim(did, col, value, source):
        cur.execute("""INSERT INTO claims (tbl, row_key, field, value_given,
            source) VALUES ('drivers', ?, ?, ?, ?)""", (did, col, str(value), source))

    rows = cur.execute("""SELECT id, full_name, status, wins_external,
        poles_external, fastest_laps_external FROM drivers ORDER BY id""").fetchall()
    for did, name, status, *typed_row in rows:
        given_row = totals.get(f1db_of.get(did))
        for i, field in enumerate(("wins", "poles", "fastest_laps")):
            col, typed = f"{field}_external", typed_row[i]
            if typed is None or cur.execute("""SELECT 1 FROM claims
                    WHERE tbl = 'drivers' AND row_key = ? AND field = ?""",
                    (did, col)).fetchone():
                continue
            given = given_row[i] if given_row else None
            declared = elsewhere.pop((did, field), None)
            if declared is not None:
                held, source, why = declared
                if held != typed or given is None or given == typed:
                    raise SystemExit(
                        f"RESOURCED_ELSEWHERE {did} {field}: declares {held} against "
                        f"F1DB's {given}, and the typed figure is {typed}")
                claim(did, col, typed, source)
                _file_discrepancy(cur, "f1db-career-total", "drivers", did, field,
                                  name, str(typed), str(given), why, "open",
                                  "sources differ")
            elif given is None:
                if (did, field) not in no_source:
                    raise SystemExit(
                        f"{name} {field}: typed {typed}, and F1DB holds no total "
                        f"for this driver. Find a named source, or list it in "
                        f"CAREER_FIGURES_NO_SOURCE beside known gap 17.")
                cur.execute(f"UPDATE drivers SET {col} = NULL WHERE id = ?", (did,))
                removed.add((did, field))
            elif given == typed:
                claim(did, col, typed, HV.F1DB_SOURCE)
            elif status == "active" and typed < given <= counted(did, field):
                # Still racing, typed on an earlier date, and the race records
                # have reached F1DB's figure: the driver added to the total.
                # The refresh fetches the totals for the release the records
                # came from (CR-69), so the two agree; the records may still
                # run ahead of F1DB's total, never behind it.
                cur.execute(f"UPDATE drivers SET {col} = ? WHERE id = ?", (given, did))
                claim(did, col, given, HV.F1DB_SOURCE)
                _file_discrepancy(
                    cur, "f1db-career-total", "drivers", did, field, name,
                    str(typed), str(given),
                    f"The typed {typed} came from reference records that were "
                    f"never named, and from an earlier date: the driver is still "
                    f"racing, and the race records reach F1DB's published career "
                    f"total, {release}, of {given}. F1DB's figure replaces the "
                    f"typed one as the one this column holds (PM-57).",
                    "resolved", "replaced by a named source")
            else:
                raise SystemExit(
                    f"UNDECLARED: {name} {field} was typed as {typed} and F1DB's "
                    f"published total is {given}. Read a second named source and "
                    f"declare it in RESOURCED_ELSEWHERE, or correct the figure.")
    if elsewhere:
        raise SystemExit(f"RESOURCED_ELSEWHERE declares {sorted(elsewhere)}, which "
                         f"no typed figure needed")
    if removed != no_source:
        raise SystemExit(f"CAREER_FIGURES_NO_SOURCE lists {sorted(no_source - removed)}, "
                         f"which the build did not remove")

    # external_source is the row's reading of what its claims now say: the
    # formula1.com fetch where one gave figures, otherwise the source of the
    # first figure, and each further source for the figures it gave. A row
    # with no external figure left has no external source.
    label = {HV.F1DB_SOURCE: f"F1DB career totals, {release}"}
    words = {"wins_external": "wins", "poles_external": "poles",
             "fastest_laps_external": "fastest laps", "podiums_external": "podiums"}
    by_row = {}
    for did, col, source in cur.execute("""SELECT row_key, field, source
            FROM claims WHERE tbl = 'drivers' ORDER BY row_key""").fetchall():
        by_row.setdefault(did, {})[col] = source
    for did, current in cur.execute("SELECT id, external_source FROM drivers").fetchall():
        claimed = by_row.get(did, {})
        if not claimed:
            cur.execute("UPDATE drivers SET external_source = NULL WHERE id = ?", (did,))
            continue
        ordered = [c for c in words if c in claimed]
        if current and current.startswith("formula1.com driver page"):
            head, lead = current.split(";")[0], "https://www.formula1.com/en/drivers"
        else:
            lead = claimed[ordered[0]]
            head = label.get(lead, lead)
        rest = [c for c in ordered if claimed[c] != lead]
        parts = [head]
        for source in dict.fromkeys(claimed[c] for c in rest):
            fields = " and ".join(words[c] for c in rest if claimed[c] == source)
            parts.append(f"{fields} from {label.get(source, source)}")
        cur.execute("UPDATE drivers SET external_source = ? WHERE id = ?",
                    ("; ".join(parts), did))


def _stage_30b_dates_of_birth_and_death(b):
    """dates of birth and death from F1DB, before the records read them"""
    cur = b.cur

    # --- a driver's dates from F1DB, where the row has none (PM-73)
    #
    # The drivers a season article or the polesitters' list introduced, and
    # those the podium harvest added, were inserted without the dates F1DB
    # states under the id they carry, so the facts artefact, which takes
    # F1DB's dates for the first two, knew more about them than f1.db did;
    # and a typed row can lack a death that happened after it was typed.
    # Where the row has a date it is compared, not overwritten: two dates for
    # one person mean one of the registers has the wrong person or the wrong
    # day, and the build stops. A death filled here makes the row `deceased`,
    # because a driver page shows no date of death under an `active` or
    # `retired` status.
    #
    # It runs here, and not with the rest of what F1DB publishes about a
    # driver in stage 36, because stage 31's age records count the drivers
    # with no date of birth and its posthumous-champion record reads the
    # dates of death: filled after them, the records would describe the
    # register as it was before. b.f1db_drivers is stage 21's map.
    f1db_drv = {r[0]: r for r in HV.load_f1db_drivers()}
    born_filled = died_filled = 0
    for f1db_id, our_id in sorted(b.f1db_drivers.items()):
        meta = f1db_drv.get(f1db_id)
        if meta is None:
            raise SystemExit(
                f"the driver map resolves {our_id} to {f1db_id}, which is not "
                f"in harvest/f1db_drivers.txt. Rerun tools/f1db_fetch.py.")
        f1db_born, f1db_died = meta[4], meta[5]
        row = cur.execute("SELECT born, died, status FROM drivers WHERE id = ?",
                          (our_id,)).fetchone()
        if row is None:
            raise SystemExit(f"the driver map resolves {our_id} to {f1db_id}, "
                             f"and the register holds no {our_id}.")
        born, died, status = row
        for what, ours, theirs in (("date of birth", born, f1db_born),
                                   ("date of death", died, f1db_died)):
            if ours and theirs and ours != theirs:
                raise SystemExit(
                    f"{our_id} has the {what} {ours} and F1DB gives {f1db_id} "
                    f"{theirs}. One of them is the wrong person or the wrong "
                    f"day: correct the row, or the mapping.")
        if not born and f1db_born:
            born = f1db_born
            born_filled += 1
        if not died and f1db_died:
            if status == "active":
                raise SystemExit(
                    f"{our_id} is active and F1DB gives {f1db_id} the date of "
                    f"death {f1db_died}. One of them is the wrong person.")
            died, status = f1db_died, "deceased"
            died_filled += 1
        cur.execute("UPDATE drivers SET born = ?, died = ?, status = ? WHERE id = ?",
                    (born, died, status, our_id))
    print(f"  driver dates: {born_filled} date(s) of birth and {died_filled} "
          f"of death filled from F1DB")

    # --- the status of a driver who raced, where the row has none (CR-110)
    #
    # The polesitters' list and the podium harvest state no status, and stage
    # 02 inserts POLE_ONLY_DRIVERS and PODIUM_ONLY_DRIVERS without one. It
    # follows from what the register now holds, by the rule stage 03 applies
    # to F1DB_DRIVERS: F1DB gives no death, and the last season
    # raced is the current one or it is not. It runs here because both halves
    # have to be in first - the span from stage 30, the death from just above.
    # A driver with no race entry keeps the blank: a status describes a racing
    # career, and a Friday driver's page says "practice only" instead (LV-03).
    n = cur.execute("""UPDATE drivers SET status =
            CASE WHEN last_season >= ? THEN 'active' ELSE 'retired' END
        WHERE status IS NULL AND died IS NULL AND last_season IS NOT NULL
          AND EXISTS (SELECT 1 FROM race_entries e
                      WHERE e.driver_id = drivers.id)""",
                    (N.CURRENT_SEASON,)).rowcount
    print(f"  driver status: {n} read from the last season raced")


def _stage_31_records(b):
    """the records table, derived from the race records"""
    cur = b.cur

    # --- the records table, derived (PD-03, DA-19)
    # Thirty rows were authored here from general knowledge, at 'medium',
    # with twenty-four spellings of as_of, and nothing in verify.py read them.
    # The page said Hamilton had 105 wins while drivers.wins, two tables over,
    # said 106. Each row is now a query over the tables the site's leaderboards
    # read - drivers.wins, seasons, race_entries, v_standings_final - and runs
    # here, after stage 30 has filled the derived career columns. as_of is the
    # last completed race the database holds, read off `races`, so a typed date
    # can never go stale; every row carries the tier of the race records it is
    # computed from, because a derivation cannot outrank its inputs.
    as_of = cur.execute(
        "SELECT MAX(date_iso) FROM races WHERE status = 'completed'").fetchone()[0]
    if not as_of:
        raise SystemExit("records: no completed race has a date; as_of cannot be derived")
    rows = derive_records(cur)
    family_of = record_families([r["key"] for r in rows])
    for i, r in enumerate(rows, 1):
        cur.execute("""INSERT INTO records (id, key, category, family, headline, record,
            holder, holder_table, holder_id, value, value_num, unit, detail, as_of, confidence)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,'reference')""",
            (i, r["key"], r["category"], family_of[r["key"]],
             1 if r["key"] in RECORD_HEADLINES else 0, r["record"], r["holder"],
             r["holder_table"], r["holder_id"], r["value"], r["value_num"], r["unit"],
             r["detail"], as_of))
    insert_record_rankings(cur, rows)
    # Every holder_id must be a row in the table it names, now, not in verify -
    # a record that points at nothing is a build defect, not a data finding.
    for r in cur.execute("""SELECT key, holder_table, holder_id FROM records
                            WHERE holder_id IS NOT NULL
                            UNION
                            SELECT r.key, r.holder_table, p.holder_id FROM record_rankings p
                              JOIN records r ON r.key = p.record_key
                             WHERE p.holder_id IS NOT NULL""").fetchall():
        if not cur.execute(f"SELECT 1 FROM {r[1]} WHERE id = ?", (r[2],)).fetchone():
            raise SystemExit(f"records: {r[0]} names {r[1]}.{r[2]}, which does not exist")
    print(f"  records: {len(rows)} derived, as of {as_of}")


def _stage_32_chassis_by_constructor_and_season(b):
    """rule one: link an entry to the only chassis its constructor ran that season"""
    cur = b.cur
    known_cons = b.known_cons
    entrants = b.entrants

    # --- link race entries to the CHASSIS that scored them
    #
    # known_gaps #3 has stood since v2.6: the chassis-per-race harvest was
    # abandoned because the winner cross-check does not constrain the
    # chassis. A 1952 trial returned "Ferrari 125 F2" for races Ascari won in
    # a Ferrari 500 and every winner still matched, because the winner says
    # which race a row describes and nothing at all about what he drove.
    #
    # The entry lists are the constraint that was missing. They are also not
    # a complete answer, and that limit is the whole design of this block:
    #
    #   F1DB records which chassis a constructor ran in a SEASON. It does not
    #   record which chassis ran in which ROUND.
    #
    # So a constructor-season constrains the chassis only when the entry
    # lists name exactly one for it across every entrant. Ferrari in 1952
    # names five - the 500 Ascari won everything in, plus a 125, a 166, a 212
    # and a 375S in other people's hands - and gets no link at all. That is
    # the correct answer for 1952 and it is the answer the abandoned harvest
    # should have given.
    season_chassis = {}
    for year, _entrant, f1db_cons, _eman, ch_ids, _eng, _tyres in entrants:
        our = HV.constructor_for_f1db(f1db_cons, year)
        if our in known_cons:
            season_chassis.setdefault((our, year), set()).update(ch_ids)
    unambiguous = {k: next(iter(v)) for k, v in season_chassis.items()
                   if len(v) == 1}

    # The check, before anything is written. CAR_SEASONS + CAR_CHASSIS are a
    # fact this database already holds, asserted by hand and already proved
    # against published win totals. Where F1DB's entry lists resolve the same
    # constructor-season to a single chassis, it must be one this database
    # already assigns to that car. A disagreement is not reconciled quietly;
    # it stops the build.
    for car_id, yr in CR.CAR_SEASONS:
        cons = cur.execute("SELECT constructor_id FROM cars WHERE id=?",
                           (car_id,)).fetchone()[0]
        found = unambiguous.get((cons, yr))
        if found and found not in CR.CAR_CHASSIS.get(car_id, ()):
            raise SystemExit(
                f"chassis linkage: the {yr} entry lists give {cons} exactly "
                f"one chassis, {found}, but CAR_SEASONS says that season "
                f"belongs to {car_id}, whose chassis are "
                f"{CR.CAR_CHASSIS.get(car_id)}")

    for (cons, yr), ch_id in unambiguous.items():
        cur.execute("""UPDATE race_entries SET chassis_id=?
            WHERE constructor_id=? AND race_id IN
                  (SELECT id FROM races WHERE year=?)""", (ch_id, cons, yr))


def _stage_33_chassis_by_driver_and_round(b):
    """rule two: link an entry to its chassis through the driver and the round"""
    cur = b.cur
    known_cons = b.known_cons
    entrants = b.entrants

    # --- rule two: resolve through the driver and the round
    #
    # The rule above asks what a CONSTRUCTOR ran in a SEASON, and gives up
    # whenever the answer is more than one. That is most of the 1950s and
    # 1960s, where a "constructor" was a name several privateers entered
    # several different chassis under.
    #
    # The drivers inside an entrant block carry rounds, though, and that is a
    # far sharper question: what did THIS ENTRANT run for THIS DRIVER in THIS
    # ROUND. Lotus in 1970 ran a 49C, a 72B and a 72C and settles nothing as a
    # constructor - but Garvey Team Lotus entered a 49C for Soler-Roig in
    # round 2 and nothing else, and that resolves. Only Rindt's entries stay
    # ambiguous, correctly: he moved from the 49C to the 72 mid-season.
    #
    # This rule never contradicts the first - a constructor-season with one
    # chassis has that chassis in every one of its entrant blocks - and the
    # build asserts as much rather than assuming it.
    drivers_by_f1db, collisions = HV.resolve_f1db_drivers(
        dict(cur.execute("SELECT id, full_name FROM drivers")))
    if collisions:
        raise SystemExit(
            "two F1DB drivers normalise onto one register entry: "
            + "; ".join(f"{k} <- {v}" for k, v in collisions.items()))

    # (year, entrant, constructor, engine manufacturer) -> its chassis list
    block_chassis = {}
    for year, entrant, f1db_cons, eng_man, ch_ids, _e, _t in entrants:
        block_chassis[(year, entrant, f1db_cons, eng_man)] = ch_ids

    # (year, round, our driver id) -> {chassis}, {our constructor id}
    per_round = {}
    for (year, entrant, f1db_cons, eng_man, f1db_driver, rounds,
         test) in HV.load_entrant_drivers():
        # `rounds` is the test, NOT the testDriver flag. F1DB's flag records
        # the driver's ROLE in the team, not whether they raced: Jack Aitken
        # is a Williams test driver for 2020 and has `rounds: 16`, because he
        # started the Sakhir Grand Prix in Russell's place. Franck Montagny
        # is flagged the same for 2006 and raced rounds 5-11 for Super Aguri.
        # A driver with rounds entered those rounds; a test driver with none
        # never entered.
        if not rounds:
            continue                    # a test driver did not enter a race
        our_driver = drivers_by_f1db.get(f1db_driver)
        if our_driver is None:
            continue                    # not in this register; never created
        ch = block_chassis.get((year, entrant, f1db_cons, eng_man), [])
        our_cons = HV.constructor_for_f1db(f1db_cons, year)
        for rnd in rounds:
            slot = per_round.setdefault((year, rnd, our_driver), (set(), set()))
            slot[0].update(ch)
            if our_cons in known_cons:
                slot[1].add(our_cons)

    # The check that has to pass before any of this is trusted.
    #
    # 1,164 race entries already carry a constructor, established by a
    # different route entirely - the Wikipedia race harvest. For every one of
    # them F1DB must agree. This is the constraining cross-check: it is the
    # entrant lists' answer to a question this database already knows the
    # answer to, on a thousand rows, before their answer is taken on the
    # rows where it does not.
    agreed = conflict = 0
    conflicts = []
    for eid_, year, rnd, did_, cons_ in cur.execute(
            """SELECT e.id, r.year, r.round, e.driver_id, e.constructor_id
               FROM race_entries e JOIN races r ON r.id = e.race_id
               WHERE e.constructor_id IS NOT NULL""").fetchall():
        found = per_round.get((year, rnd, did_))
        if not found or not found[1]:
            continue
        if cons_ in found[1]:
            agreed += 1
        else:
            conflict += 1
            if len(conflicts) < 8:
                conflicts.append(f"{year} r{rnd} {did_}: stored {cons_}, "
                                 f"entry list {sorted(found[1])}")
    if conflict:
        raise SystemExit(
            f"entrant lists disagree with the stored constructor on "
            f"{conflict} of {agreed + conflict} checked entries:\n  "
            + "\n  ".join(conflicts))
    if agreed < 800:
        raise SystemExit(
            f"only {agreed} race entries could be checked against the entry "
            f"lists; that is too few to trust the rest. Rerun "
            f"tools/f1db_fetch.py.")

    filled_cons = filled_chassis = 0
    for eid_, year, rnd, did_, cons_, ch_ in cur.execute(
            """SELECT e.id, r.year, r.round, e.driver_id, e.constructor_id,
                      e.chassis_id
               FROM race_entries e JOIN races r ON r.id = e.race_id""").fetchall():
        found = per_round.get((year, rnd, did_))
        if not found:
            continue
        chassis_set, cons_set = found
        if cons_ is None and len(cons_set) == 1:
            cur.execute("UPDATE race_entries SET constructor_id=? WHERE id=?",
                        (next(iter(cons_set)), eid_))
            filled_cons += 1
        if len(chassis_set) == 1:
            one = next(iter(chassis_set))
            if ch_ is not None and ch_ != one:
                raise SystemExit(
                    f"the two chassis rules disagree for {year} round {rnd} "
                    f"{did_}: season says {ch_}, entry list says {one}")
            if ch_ is None:
                cur.execute("UPDATE race_entries SET chassis_id=? WHERE id=?",
                            (one, eid_))
                filled_chassis += 1
    print(f"  entry lists: {agreed} stored constructors confirmed, "
          f"{filled_cons} filled, {filled_chassis} chassis resolved by round")
    b.per_round = {k: v[0] for k, v in per_round.items()}


def _chassis_forms(row):
    """A chassis register row's name and full name, folded for comparison:
    "72C" and "Lotus 72C" both, spaces and dashes out."""
    return {_fold_chassis(row[2]), _fold_chassis(row[3])} - {""}


def _fold_chassis(s):
    s = (s or "").replace("\u2013", "-").replace("\u2014", "-")
    return HV._norm(s).replace(" ", "")


def _chassis_stem(f):
    """A designation without a single letter after its last digit: 72C -> 72,
    PS04B -> PS04, and also 312T -> 312 and 308E -> 308, which name other
    cars. So it is used one step at a time only - between a chassis and the
    same name with one letter more - and never to join two names that each
    carry a letter, which would make the 312T one car with the 312B."""
    return f[:-1] if re.search(r"\d[a-z]$", f) else f


def _one_letter_apart(a, b):
    """True when one folded designation is the other with a single letter
    after its last digit: M23 and M23B, PS04 and PS04B."""
    return (a != b and (_chassis_stem(a) == b or _chassis_stem(b) == a))


# A car article's cell for a driver who was entered in the car but did not
# race it that round: practice only, test driver, did not arrive, withdrew,
# did not start, did not qualify or prequalify - a spare car, not a second
# car raced.
# Such a cell beside a classified result in another car is not a second car
# raced.
NOT_IN_THE_RACE = frozenset({"PO", "TD", "DNA", "WD", "DNP", "DNS", "DNQ",
                             "DNPQ"})


def _stage_33b_chassis_by_car_article(b):
    """rule three: link an entry to its chassis through the car article's results table"""
    cur = b.cur
    per_round = b.per_round

    # --- rule three: resolve through the car article (PM-09)
    #
    # Rule two leaves a (season, round, driver) NULL when the entrant ran
    # more than one chassis: Gold Leaf Team Lotus entered a 49C, a 72B and a
    # 72C in 1970 and F1DB does not say which raced where. A car's own
    # Wikipedia article does, in its results table: Rindt's row in the Lotus
    # 72 article is blank at Monaco, which he won in the 49C.
    # tools/wikichassis_fetch.py writes those tables out, and a row is taken
    # here only under three conditions:
    #
    #   1. Its driver is exactly one entry of that race, by name.
    #   2. Its result is that entry's classified result - a 1 for a win, Ret
    #      for a retirement. A row that puts the driver in the car with
    #      another result is not taken: a practice car, a shared drive or a
    #      misread column would read that way, and the result is what tells
    #      them apart from the car that raced. Where such a row puts the
    #      driver in another of the entrant's cars, the entry is left alone:
    #      a shared drive the race records hold as one entry reads that way.
    #   3. What it says the car was narrows the chassis F1DB's entry list
    #      gives that driver's entrant that season to exactly one. The car is
    #      the row's own chassis cell where the table has one and it names a
    #      chassis, and otherwise the article's: every chassis the spec
    #      harvest proved it describes, with their variants - an article on
    #      the M23 is one on the M23B, which F1DB enters separately. The
    #      harvest never introduces a chassis the entry list does not give
    #      that entrant; it only chooses among them.
    #
    # The check that has to pass first is the same shape as rule two's: on
    # every entry the first two rules already resolved, the article must name
    # the chassis they chose. Where it does not, F1DB stands, the article's
    # table for that season fills nothing, and the disagreement must be one
    # CHASSIS_ROUND_DISAGREEMENTS declares.
    register = {r[0]: r for r in HV.load_chassis()}
    by_cons = {}
    for cid, cons, *_ in register.values():
        by_cons.setdefault(cons, set()).add(cid)
    forms = {cid: _chassis_forms(r) for cid, r in register.items()}

    def family(ids):
        """The chassis and the constructor's chassis one letter from it."""
        out = set(ids)
        for x in ids:
            if x not in register:
                continue
            out |= {c for c in by_cons[register[x][1]]
                    if any(_one_letter_apart(f, g)
                           for f in forms[x] for g in forms[c])}
        return out

    article_cars = {}
    for row in HV.load_car_specs():
        article_cars[row["article"]] = family(set(row["chassis_ids"].split("+")))

    def siblings(ids):
        """The constructor's chassis that share a designation, less its last
        letter, with one of these: the M19C beside the M19A, the 72C beside
        the 72B - and the 312B beside the 312T, which is why this widens only
        what a fill must choose among and never what the check accepts."""
        out = set(ids)
        for x in ids:
            if x not in register:
                continue
            out |= {c for c in by_cons[register[x][1]]
                    if any(_chassis_stem(f) == _chassis_stem(g)
                           for f in forms[x] for g in forms[c])}
        return out

    def named(article, cell, candidates, wide=False):
        """The chassis a row says the driver raced. With `wide`, a row that
        names no chassis itself stands for the article's cars and every
        sibling of them: an article matched to the M19A alone is also the
        M19C's, and cannot tell a reader which raced."""
        car = article_cars.get(article, set())
        if wide:
            car = siblings(car)
        if not cell:
            return car
        universe = car | set(candidates)
        for cons in {register[c][1] for c in universe if c in register}:
            universe |= by_cons[cons]
        got = set()
        for line in cell.split("; "):
            f = _fold_chassis(line)
            exact = {c for c in universe if f in forms.get(c, ())}
            if exact:
                got |= exact
                continue
            # "72" for the 72B and the 72C; "PS04B" for F1DB's PS04.
            got |= {c for c in universe for g in forms.get(c, ())
                    if _one_letter_apart(f, g)}
        return got or car

    names = {did: HV._norm(n) for did, n in
             cur.execute("SELECT id, full_name FROM drivers")}
    aliases = {HV._norm(k): v for k, v in HV.DRIVER_ALIASES.items()}
    entries = {}
    for eid, year, rnd, did, pos, ch in cur.execute(
            """SELECT e.id, r.year, r.round, e.driver_id, e.position_text,
                      e.chassis_id
               FROM race_entries e JOIN races r ON r.id = e.race_id"""):
        entries.setdefault((year, rnd), []).append((eid, did, pos, ch))

    evidence = {}                       # entry -> [(article, cell)]
    elsewhere = {}                      # entry -> rows with another result
    for row in HV.load_chassis_rounds():
        year, rnd = int(row["year"]), int(row["round"])
        key = HV._norm(row["driver"])
        hits = [e for e in entries.get((year, rnd), [])
                if names.get(e[1]) == key or aliases.get(key) == e[1]]
        if len(hits) != 1:
            continue
        eid, did, pos, ch = hits[0]
        result = "DNF" if row["result"] == "Ret" else row["result"]
        if result != pos:
            if row["result"] not in NOT_IN_THE_RACE:
                elsewhere.setdefault(eid, []).append(
                    (row["article"], row["chassis"]))
            continue
        evidence.setdefault(eid, []).append(
            (row["article"], row["chassis"], year, rnd, did, ch))

    agreed, against = 0, {}
    for rows in evidence.values():
        for article, cell, year, rnd, did, ch in rows:
            candidates = per_round.get((year, rnd, did), set())
            if ch is not None:
                ok = ch in named(article, cell, candidates | {ch})
            elif candidates:
                ok = bool(named(article, cell, candidates) & candidates)
            else:
                continue
            if ok:
                agreed += ch is not None
            else:
                against.setdefault((article, year), []).append(
                    f"{year} r{rnd} {did}: entry list "
                    f"{ch or '/'.join(sorted(candidates))}, article "
                    f"{cell or 'its own car'}")

    declared = HV.CHASSIS_ROUND_DISAGREEMENTS
    undeclared = sorted(set(against) - set(declared))
    stale = sorted(set(declared) - set(against))
    if undeclared or stale:
        raise SystemExit(
            "chassis rounds: the car articles and the entry lists disagree "
            "where CHASSIS_ROUND_DISAGREEMENTS does not say so:\n  "
            + "\n  ".join(f"{a} {y}: {against[(a, y)][0]}"
                          + (f" (+{len(against[(a, y)]) - 1})"
                             if len(against[(a, y)]) > 1 else "")
                          for a, y in undeclared)
            + ("\nand declares disagreements the harvest no longer shows: "
               + ", ".join(f"{a} {y}" for a, y in stale) if stale else ""))
    if agreed < 10000:
        raise SystemExit(
            f"chassis rounds: only {agreed} resolved entries confirmed by the "
            f"car articles; that is too few to trust the rest. Rerun "
            f"tools/wikichassis_fetch.py.")

    filled = two_cars = 0
    for eid, rows in evidence.items():
        if rows[0][5] is not None:
            continue
        year, rnd, did = rows[0][2], rows[0][3], rows[0][4]
        candidates = per_round.get((year, rnd, did), set())
        chosen = set()
        for article, cell, *_ in rows:
            if (article, year) in declared:
                continue
            chosen |= named(article, cell, candidates, wide=True) & candidates
        # Another article putting the same driver in another of the
        # entrant's cars that round, with another result, is a second car
        # raced: Clark started the 1964 United States Grand Prix from pole in
        # one Lotus and was classified in another, and the race records hold
        # one entry for both. Which car the entry means is then not the
        # table's to say.
        other = set()
        for article, cell in elsewhere.get(eid, []):
            if (article, year) not in declared:
                other |= named(article, cell, candidates, wide=True) & candidates
        if other - chosen:
            two_cars += 1
            continue
        if len(chosen) == 1:
            cur.execute("UPDATE race_entries SET chassis_id=? WHERE id=?",
                        (chosen.pop(), eid))
            filled += 1
    print(f"  car articles: {agreed} resolved chassis confirmed, "
          f"{filled} filled by round, {two_cars} left for a second car "
          f"raced, {len(against)} article-seasons declared against the "
          f"entry lists")


def _stage_34_race_layouts_and_circuit_outlines(b):
    """the layout each race ran, and F1DB's drawing of every layout"""
    cur = b.cur

    # --- the layout each race ran, and the outline of every layout
    #
    # Two files from the same fetch. race_layouts.txt names the F1DB layout
    # each race ran; circuit_outlines.txt carries one SVG path per layout.
    # F1DB's circuit ids are not this register's - ten venues are spelt
    # differently and its one `nurburgring` is three circuits here - so an
    # outline's circuit_id is never read from F1DB. It is derived from the
    # races that ran the layout, which already carry the register's
    # circuit_id from the venue harvest, and a layout whose races sit at two
    # circuits here is refused rather than guessed.
    #
    # The outline is a drawing and the trace in circuit_geometry is a
    # measurement: different facts, different tables, and nothing here checks
    # one against the other.
    race_layouts = HV.load_race_layouts()
    outlines = HV.load_circuit_outlines()
    if not race_layouts or not outlines:
        print("  circuit outlines: harvest absent, nothing loaded")
        return

    ran = {}        # layout id -> the register's circuit ids of the races that ran it
    race_ids = {}   # layout id -> the ids of those races
    for h in race_layouts:
        rid = b.race_for(h["year"], h["round"], "race layouts")
        if rid is None:
            continue
        cid = cur.execute("SELECT circuit_id FROM races WHERE id=?", (rid,)).fetchone()[0]
        ran.setdefault(h["layout_id"], set()).add(cid)
        race_ids.setdefault(h["layout_id"], []).append(rid)

    inserted, unplaced = 0, []
    for o in outlines:
        lid = o["layout_id"]
        # The path is written into a `d` attribute on every page that draws
        # it. The fetch refused anything outside path syntax; so does this.
        if not re.fullmatch(HV.SVG_PATH_DATA, o["path"] or ""):
            raise SystemExit(
                f"circuit outline {lid}: the path holds a character outside SVG "
                f"path data and will not be stored")
        circuits = ran.get(lid, set()) - {None}
        if len(circuits) > 1:
            raise SystemExit(
                f"circuit outline {lid} (F1DB circuit {o['circuit_id']}) was run by "
                f"races at {', '.join(sorted(circuits))}: one F1DB layout, two "
                f"circuits here. Decide which before it is stored.")
        if not circuits:
            # Only races this register does not hold have run it.
            unplaced.append(lid)
            continue
        cur.execute("""INSERT INTO circuit_outlines (f1db_layout_id, circuit_id,
            f1db_circuit_id, length_km, turns, path, confidence, source)
            VALUES (?,?,?,?,?,?,?,?)""",
            (lid, circuits.pop(), o["circuit_id"],
             float(o["length_km"]) if o["length_km"] else None,
             int(o["turns"]) if o["turns"] else None,
             o["path"], HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))
        inserted += 1
        cur.executemany("UPDATE races SET f1db_layout_id=? WHERE id=?",
                        [(lid, rid) for rid in race_ids[lid]])
    tagged = cur.execute(
        "SELECT COUNT(*) FROM races WHERE f1db_layout_id IS NOT NULL").fetchone()[0]

    # --- which outline draws each of this register's layouts
    #
    # circuit_layouts is finer than F1DB's list in places (three Monza road
    # courses where F1DB has one) and coarser in others (one chicane era where
    # F1DB has two). Where every race in a row's span ran one F1DB layout, that
    # outline draws it. Where the span crosses two, nothing is chosen and the
    # column stays NULL - a race page draws the outline its own row names, so
    # the NULL costs a reader nothing. A one-off row (by_year = 0) is matched
    # through the races that name it; a timeline row through its years, less
    # any race that names a one-off, or Bahrain's 2010 endurance loop would
    # sit inside the Grand Prix circuit's span.
    drawn, split = 0, []
    for lid_, cid, key, fy, ty, by_year in cur.execute("""SELECT id, circuit_id,
            layout_key, from_year, to_year, by_year FROM circuit_layouts""").fetchall():
        if by_year:
            ids = cur.execute("""SELECT DISTINCT f1db_layout_id FROM races
                WHERE circuit_id=? AND layout_key IS NULL AND f1db_layout_id IS NOT NULL
                  AND year >= ? AND year <= COALESCE(?, 9999)""", (cid, fy, ty)).fetchall()
        else:
            ids = cur.execute("""SELECT DISTINCT f1db_layout_id FROM races
                WHERE circuit_id=? AND layout_key=? AND f1db_layout_id IS NOT NULL""",
                (cid, key)).fetchall()
        if len(ids) == 1:
            cur.execute("UPDATE circuit_layouts SET f1db_layout_id=? WHERE id=?",
                        (ids[0][0], lid_))
            drawn += 1
        elif len(ids) > 1:
            split.append(f"{cid}:{key}")
    print(f"  circuit outlines: {inserted} layouts from F1DB, {tagged} races name theirs, "
          f"{drawn} of this register's layouts drawn by one outline"
          + (f", {len(split)} span several ({', '.join(split)})" if split else "")
          + (f"; {len(unplaced)} outlines no race here ran, skipped: "
             f"{', '.join(unplaced)}" if unplaced else ""))

    _place_outlines_on_photographs(cur)


def _place_outlines_on_photographs(cur):
    """F1DB's outline over the photograph (AF-177), checked before it is stored.

    PHOTO_OUTLINE in data/harvest.py holds, per circuit, pairs of a point on
    the outline and the point marked by eye on the middle of the track in
    the photograph. The transform is the least-squares affine of the pairs,
    which is arithmetic, so the build fits it here rather than reading one.
    A placing is stored when the circuit's photograph is still the file it
    was placed on, at the size its points were marked in, when the outline
    it names is this circuit's and is still the drawing the pairs were read
    from (its path's digest), and when every marked point lies within the
    tolerance of its pair once placed. Otherwise the photograph is shown
    plain - a new photograph or a new stored size is an ordinary refresh,
    not a broken build - and verify.py says which entry is not drawn.
    """
    placed = []
    for cid, entry in sorted(HV.PHOTO_OUTLINE.items()):
        # The entry's own shape is refused whether or not it is drawn.
        pairs = [(tuple(o), tuple(p)) for o, p in entry["pairs"]]
        marks = [p for _, p in pairs]
        if len(pairs) < HV.PHOTO_OUTLINE_MIN_POINTS:
            raise SystemExit(
                f"PHOTO_OUTLINE: {cid} pairs {len(pairs)} points; a lap "
                f"needs {HV.PHOTO_OUTLINE_MIN_POINTS}.")
        if len(set(marks)) != len(marks):
            raise SystemExit(f"PHOTO_OUTLINE: {cid} marks a point twice; "
                             f"each point counts once.")
        if not all(0 <= x <= 500 and 0 <= y <= 500 for (x, y), _ in pairs):
            raise SystemExit(f"PHOTO_OUTLINE: {cid} pairs a point outside "
                             f"the outline's 500 x 500 box.")
        owner = cur.execute(
            "SELECT circuit_id, path FROM circuit_outlines "
            "WHERE f1db_layout_id = ?", (entry["layout"],)).fetchone()
        if owner is None or owner[0] != cid:
            raise SystemExit(
                f"PHOTO_OUTLINE: {cid} names outline {entry['layout']}, "
                f"which is not one of its own.")
        # The pairs' box points were read off one drawing. A redrawn
        # outline, or an entry moved to another layout, is not it.
        if HV.photo_outline_digest(owner[1]) != entry["drawing"]:
            print(f"    outline not drawn over its photograph: {cid}, whose "
                  f"outline {entry['layout']} is not the drawing it was "
                  f"placed with")
            continue
        photo = cur.execute(
            "SELECT file_name, width, height FROM article_images "
            "WHERE route = 'circuit' AND circuit_id = ?", (cid,)).fetchone()
        if photo is None or photo[0] != entry["file"]:
            print(f"    outline not drawn over its photograph: {cid}, whose "
                  f"photograph is no longer the file it was placed on")
            continue
        _, width, height = photo
        if (width, height) != tuple(entry["frame"]):
            print(f"    outline not drawn over its photograph: {cid}, stored "
                  f"at {width} x {height}, not the {entry['frame'][0]} x "
                  f"{entry['frame'][1]} its points were marked in")
            continue
        if not all(0 <= x <= width and 0 <= y <= height for x, y in marks):
            raise SystemExit(f"PHOTO_OUTLINE: {cid} marks a point outside "
                             f"its {width} x {height} photograph.")
        matrix = HV.photo_outline_transform(pairs)
        worst = max(HV.photo_outline_errors(matrix, pairs))
        if worst > HV.PHOTO_OUTLINE_TOLERANCE_PX:
            print(f"    outline not drawn over its photograph: {cid}, a point "
                  f"{worst:.1f} px from its paired point of the outline, beyond "
                  f"{HV.PHOTO_OUTLINE_TOLERANCE_PX:g} px")
            continue
        cur.execute(
            """UPDATE circuit_outlines SET photo_file = ?, photo_points = ?,
               photo_transform = ?, photo_error_px = ?, photo_source_id = 18,
               photo_confidence = 'medium'
               WHERE f1db_layout_id = ?""",
            (entry["file"], json.dumps([[list(o), list(p)] for o, p in pairs]),
             json.dumps(matrix), round(worst, 2), entry["layout"]))
        placed.append(f"{cid} ({worst:.1f} px)")
    if placed:
        print(f"    outline drawn over the photograph: {', '.join(placed)}")


def _stage_36_driver_facts_from_f1db(b):
    """what F1DB publishes about a driver, and the id it publishes it under"""
    cur = b.cur

    # --- what F1DB publishes about a driver, and the id it publishes it under
    #
    # The harvest read eight columns out of F1DB's driver register and the
    # build used seven. The abbreviation was fetched on every run and dropped
    # on the floor; the place of birth, the country of birth and the permanent
    # number were never fetched at all (PD-17). They are facts about a person
    # from one CC BY 4.0 source, and the three-letter code and the car number
    # are what a grid or a standings table is written with.
    #
    # This runs late and updates rather than inserting, because it has to
    # reach every driver the register holds and not only the ones admitted
    # from F1DB: `norris` was authored here and is `lando-norris` there, and
    # b.f1db_drivers - resolved in stage 21, which refuses a collision rather
    # than guessing - is what joins the two.
    #
    # f1db_id is the reconciliation key. Until now the only link between this
    # register and the largest source for it was a name match recomputed on
    # every read. Storing what it resolved to means a reader lining the two up
    # does not repeat the match, and means the schema's UNIQUE constraint
    # stands behind the one-to-one-ness that resolve_f1db_drivers checks.
    #
    # The dates of birth and death are not filled here but in stage 30b,
    # before the records are derived from them.
    f1db_drv = {r[0]: r for r in HV.load_f1db_drivers()}
    f1db_ctry = {r[0]: r[1] for r in HV.load_f1db_countries()}
    keyed = numbered = coded = 0
    for f1db_id, our_id in sorted(b.f1db_drivers.items()):
        meta = f1db_drv.get(f1db_id)
        if meta is None:
            raise SystemExit(
                f"the driver map resolves {our_id} to {f1db_id}, which is not "
                f"in harvest/f1db_drivers.txt. Rerun tools/f1db_fetch.py.")
        (_id, _name, _first, _last, _born, _died, abbr, _nat,
         place, born_country_id, number) = meta
        if f1db_id in D.F1DB_NUMBER_UNSETTLED:
            # F1DB's register against its own entries, declared in
            # data/drivers.py: stored NULL and filed open, and refused once
            # either reading moves, so the declaration cannot outlive the
            # disagreement it records.
            given, raced = D.F1DB_NUMBER_UNSETTLED[f1db_id]
            entered = {r[0] for r in cur.execute("""SELECT car_number
                FROM season_entries WHERE driver_id = ?""", (our_id,))}
            if number != str(given) or raced not in entered:
                raise SystemExit(
                    f"F1DB_NUMBER_UNSETTLED declares {f1db_id} as {given} in "
                    f"F1DB's register and {raced} in its entries; the harvest "
                    f"now gives {number or 'none'} and season_entries "
                    f"{sorted(n for n in entered if n is not None) or 'none'}. "
                    f"Update or remove the declaration in data/drivers.py.")
            _file_discrepancy(
                cur, "f1db-number", "drivers", our_id, "permanent_number",
                _full_name(cur, "drivers", our_id), str(given), str(raced),
                f"F1DB's driver register gives {given} as the permanent "
                f"number; F1DB's own entries give {raced}, the number it "
                f"enters the driver under for every session they drove. "
                f"Neither is established over the other, so no permanent "
                f"number is stored until they agree.",
                "open")
            number = None
        country = None
        if born_country_id:
            country = f1db_ctry.get(born_country_id)
            if country is None:
                raise SystemExit(
                    f"F1DB gives {f1db_id} a country of birth "
                    f"{born_country_id!r} that is not in "
                    f"harvest/f1db_countries.txt. Rerun tools/f1db_fetch.py.")
        cur.execute("""UPDATE drivers SET f1db_id = ?, abbreviation = ?,
            place_of_birth = ?, country_of_birth = ?, permanent_number = ?
            WHERE id = ?""",
            (f1db_id, abbr, place, country,
             int(number) if number else None, our_id))
        keyed += cur.rowcount
        numbered += 1 if number else 0
        coded += 1 if abbr else 0

    # THE CHECK on the number, and the reason it is worth storing. A permanent
    # number is the number the driver races under, so it has to be the number
    # the entry list gives them - with one exception the rule itself names:
    # the REIGNING champion may carry 1 instead. Lando Norris is entered as 1
    # for 2026 and his permanent number is 4, and that is the whole of the
    # divergence in the register. Anything else means the two sources disagree
    # about who is driving which car, which is not a thing to publish.
    #
    # "Reigning" is the whole of the escape, and it is read from title_years
    # rather than from titles > 0. Any title-holder would leave the one driver
    # the escape covers with a number nothing constrains in either direction -
    # a 1992 champion entered as 1 in 2026 would pass - which is a check that
    # stops checking exactly where it is used.
    #
    # One thing it cannot constrain, and the limit is in the data rather than
    # here: a driver actually carrying 1 has no entry number to check their
    # permanent number against, because the entry list records the 1. Their
    # number is held only by F1DB until they carry it again.
    for our_id, number, year, entered, title_years in cur.execute("""
            SELECT d.id, d.permanent_number, e.year, e.car_number, d.title_years
            FROM drivers d JOIN season_entries e ON e.driver_id = d.id
            WHERE d.permanent_number IS NOT NULL
              AND e.car_number IS NOT NULL
              AND e.car_number != d.permanent_number
            ORDER BY e.year, d.id""").fetchall():
        if entered == 1 and str(year - 1) in (title_years or "").split(","):
            continue
        raise SystemExit(
            f"{our_id} is entered with car number {entered} in {year} and "
            f"F1DB gives the permanent number {number}. Only the champion of "
            f"the season before may carry 1, and this driver's titles are "
            f"{title_years or 'none'}: one of the two numbers is wrong.")

    print(f"  f1db ids: {keyed} driver(s) keyed to the F1DB register, "
          f"{coded} with a three-letter code, {numbered} with a permanent number")


def _stage_36a_related_drivers(b):
    """which drivers F1DB says are related"""
    cur = b.cur

    # PD-46. After stage 36, because the rows are joined on the f1db_id it
    # stores: a relation is between two of F1DB's drivers, and that column is
    # the one-to-one key to them. A driver this register does not hold is
    # skipped with every relation that names them - nothing is created from a
    # bulk feed. What F1DB states is stored as stated, one side or both;
    # verify.py holds the sides to each other.
    ours = dict(cur.execute("SELECT f1db_id, id FROM drivers WHERE f1db_id IS NOT NULL"))
    register = {r[0] for r in HV.load_f1db_drivers()}
    rows, skipped = [], set()
    for f1db_id, related, relation in HV.load_f1db_driver_relations():
        if relation not in HV.RELATION_INVERSES:
            raise SystemExit(
                f"F1DB relates {f1db_id} to {related} as {relation!r}, a type "
                f"RELATION_INVERSES in data/harvest.py does not hold. Decide what "
                f"it means and what its other side is before storing it, there "
                f"and in driver_relations' CHECK in schema.sql.")
        for d in (f1db_id, related):
            if d not in register:
                raise SystemExit(
                    f"harvest/f1db_driver_relations.txt names {d}, which is not "
                    f"in harvest/f1db_drivers.txt. Rerun tools/f1db_fetch.py.")
        absent = {d for d in (f1db_id, related) if d not in ours}
        if absent:
            skipped |= absent
            continue
        rows.append((ours[f1db_id], ours[related], relation,
                     HV.F1DB_CONFIDENCE, HV.F1DB_SOURCE))
    cur.executemany("""INSERT INTO driver_relations (driver_id, related_driver_id,
        relation, confidence, source) VALUES (?,?,?,?,?)""", sorted(rows))
    print(f"  related drivers: {len(rows)} relation(s) between "
          f"{len({r[0] for r in rows} | {r[1] for r in rows})} drivers"
          + (f"; {len(skipped)} driver(s) not in the register: "
             + ", ".join(sorted(skipped)) if skipped else ""))


def _stage_36b_race_photographs(b):
    """the photographs filed under each race's Commons category"""
    cur = b.cur

    # --- the race route (PD-64): a race's own photographs
    #
    # After the races exist and their status is settled, which is why this is
    # a stage of its own and not a part of stage 11. Keyed on the race and
    # held at 'catalogued', the category route's rung on the category route's
    # claim: a Commons editor filed the file under the race's category. The
    # harvest's rules run again here, from the race as the build holds it:
    # the category is the one data/harvest.py race_category() names for that
    # season and name, never a title carried through from the file; the race
    # was run; the file is a JPEG whose name carries no copyright mark, says
    # nothing of being taken elsewhere or another year, and is no other kept
    # file's twin; the credit shown names somebody and claims nobody else's
    # permission; and the licence checks every route keeps.
    #
    # A row whose race has since been renamed, renumbered or is not this
    # build's completed race is passed over and counted, never a stop: the
    # harvest reads its races from the last build, so a stop here would ask
    # for a harvest that reads the same stale name back (the article route
    # passes over an article no chassis claims for the same reason). The
    # race loses its photographs until the next harvest; nothing it shows is
    # under another race's name.
    races = {(y, r): (rid, name, status) for rid, y, r, name, status in
             cur.execute("SELECT id, year, round, name_used, status FROM races")}
    kept, stale, per_race, twins = 0, 0, {}, set()
    for im in HV.load_race_images():
        try:
            key = (int(im.get("year") or ""), int(im.get("round") or ""))
        except ValueError:
            raise SystemExit(f"race_images: a row names no season and round: "
                             f"{im.get('file_name')}") from None
        rid, name, status = races.get(key, (None, None, None))
        if (rid is None or status != "completed"
                or im.get("category") != HV.race_category(key[0], name)):
            stale += 1
            continue
        f = im.get("file_name") or ""
        where = f"race_images: {key[0]} round {key[1]}"
        if not f.lower().endswith(HV.RACE_PHOTOGRAPH_SUFFIX):
            raise SystemExit(f"{where}'s {f} is not a JPEG photograph.")
        if HV.RACE_PHOTOGRAPH_MARKED.search(f):
            raise SystemExit(f"{where}'s {f} carries a copyright mark in its "
                             f"name.")
        if (HV.RACE_PHOTOGRAPH_ELSEWHERE.search(f)
                or HV.race_file_names_another_season(f, key[0])):
            raise SystemExit(f"{where}'s {f} says in its name that it was "
                             f"not taken at the race.")
        # Commons answers 'local' about its own file; the harvest wrote
        # 'commons' only after checking the answer came from Commons for a
        # page in the File namespace, as on the category route.
        if im.get("repository") != "commons":
            raise SystemExit(f"{where} carries repository "
                             f"{im.get('repository')!r}, not 'commons'.")
        if not im.get("licence"):
            raise SystemExit(f"{where} states no licence for {f}.")
        if not (im.get("artist") or im.get("credit")):
            raise SystemExit(f"{where} names no author for {f}.")
        shown = HV.credit_shown(im.get("artist"), im.get("credit"))
        if HV.CREDIT_BOILERPLATE.match(shown):
            raise SystemExit(f"{where}'s {f} would be credited {shown!r}, "
                             f"which names nobody.")
        # A licence paragraph as the credit, or the unknown-author value
        # where the credit names the source (CR-70): the harvest stores the
        # fields as clean_credit leaves them, so a row it would change is
        # one the harvest did not write.
        if HV.clean_credit(im.get("artist"), im.get("credit")) != (
                im.get("artist"), im.get("credit")):
            raise SystemExit(f"{where}'s {f} carries artist and credit the "
                             f"credit rule would change; rerun "
                             f"tools/wikimedia_images.py --credits.")
        if any(HV.CREDIT_PERMISSION.search(im.get(c) or "")
               for c in ("artist", "credit")):
            raise SystemExit(f"{where}'s {f} is credited as uploaded on "
                             f"somebody else's permission.")
        if (rid, HV.race_twin_key(f)) in twins:
            raise SystemExit(f"{where}'s {f} is a version of a photograph "
                             f"the race already keeps.")
        twins.add((rid, HV.race_twin_key(f)))
        if not im.get("description_url"):
            raise SystemExit(f"{where} has no description page for {f}.")
        per_race[rid] = per_race.get(rid, 0) + 1
        if per_race[rid] > HV.RACE_PHOTOGRAPHS_KEPT:
            raise SystemExit(f"{where} keeps more than "
                             f"{HV.RACE_PHOTOGRAPHS_KEPT} photographs.")
        cur.execute("""INSERT INTO article_images (route, race_id, category,
            file_name, repository, licence, licence_url, artist, credit,
            description_url, thumb_url, width, height, name_matches,
            confidence)
            VALUES ('race',?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (rid, im["category"], f, im["repository"], im["licence"],
             im.get("licence_url"), im.get("artist"), im.get("credit"),
             im["description_url"], im.get("thumb_url") or None,
             int(im["width"]) if im.get("width") else None,
             int(im["height"]) if im.get("height") else None,
             0, "catalogued"))
        kept += 1
    print(f"  race images: {kept} photographs of {len(per_race)} races, at "
          f"'catalogued'; {stale} for a race renamed, renumbered or not run "
          f"since the harvest")


def _stage_36c_race_weather(b):
    """race-day weather: the race article's report, and ERA5's model of the day"""
    cur = b.cur

    # AF-136. Two harvests, two tables, each row citing its own source:
    # what the race's article reports, read as wet or dry by
    # data/harvest.py's rule on every build, and ERA5's reanalysis of the
    # race's local day at the circuit, held at 'medium' because it is a
    # model's figure for a grid cell and not a measurement at the track.
    # Like the race photographs, the harvests read their races from the last
    # build, so a row whose race has since been renumbered or is not a
    # completed race of this build is passed over and counted, never a stop;
    # the race loses its weather until the next harvest. A reported row is
    # the race's only if its article is (data/harvest.py), and a modelled one
    # only if its day still is: a renumbered round fails one or the other.
    races = {(y, r): (rid, status, date_iso, cid, name, date_to)
             for rid, y, r, status, date_iso, cid, name, date_to
             in cur.execute("""SELECT id, year, round, status, date_iso,
                                      circuit_id, name_used, date_to FROM races""")}

    def race_of(row, where):
        try:
            key = (int(row.get("year") or ""), int(row.get("round") or ""))
        except ValueError:
            raise SystemExit(f"{where}: a row names no season and round") from None
        rid, status, *rest = races.get(key, (None,) * 6)
        return key, (rid if status == "completed" else None), *rest

    reported, stale = [], 0
    for row in HV.load_weather_reported():
        key, rid, _, _, name, _ = race_of(row, "race_weather_reported")
        if rid is None or not HV.weather_article_is_the_races(
                key[0], key[1], name, row.get("article") or ""):
            stale += 1
            continue
        phrase = row.get("reported")
        if not phrase or not row.get("article") or not row.get("revision"):
            raise SystemExit(f"race_weather_reported: {key[0]} round {key[1]} "
                             f"lacks its phrase, article or revision.")
        if HV.MARKUP.search(phrase) or HV.WIKILINK.search(phrase):
            raise SystemExit(f"race_weather_reported: {key[0]} round {key[1]}'s "
                             f"phrase carries markup: {phrase!r}")
        url = "https://en.wikipedia.org/wiki/" + row["article"].replace(" ", "_")
        reported.append((rid, phrase, HV.weather_reading(key[0], key[1], phrase),
                         row["article"], int(row["revision"]), url))
    # A declaration is about one phrase. One whose race has no row, or whose
    # article now says something else, has nothing left to overrule.
    held_by_race = {r[0]: r[1] for r in reported}
    for key, (phrase, _, _) in HV.WEATHER_READINGS.items():
        held = held_by_race.get(races.get(key, (None,))[0])
        if held != phrase:
            raise SystemExit(f"WEATHER_READINGS declares {key[0]} round {key[1]} "
                             f"as {phrase!r}, and the harvest holds {held!r}. "
                             f"Read the phrase again and redeclare or remove it.")
    cur.executemany("""INSERT INTO race_weather_reported (race_id, reported,
        conditions, article, revision, source) VALUES (?,?,?,?,?,?)""", reported)

    modelled, stale_m = [], 0
    for row in HV.load_weather_modelled():
        key, rid, date_iso, cid, _, date_to = race_of(row, "race_weather_modelled")
        # The day asked for must still be the race's local day: a race F1DB
        # has since re-dated was modelled on the wrong day.
        if rid is None or row.get("day") != HV.weather_day(
                date_iso, cid, N.RACE_DAY_AFTER_WEEKEND, date_to):
            stale_m += 1
            continue
        lat, lon = float(row["latitude"]), float(row["longitude"])
        figures = [float(row[c]) for c in ("air_max_c", "rain_mm", "rain_hours",
                                            "wind_max_kmh")]
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise SystemExit(f"race_weather_modelled: {key[0]} round {key[1]} "
                             f"is at no point on Earth: {lat}, {lon}")
        if figures[1] < 0 or not 0 <= figures[2] <= 24 or figures[3] < 0:
            raise SystemExit(f"race_weather_modelled: {key[0]} round {key[1]} "
                             f"holds an impossible day: {figures}")
        modelled.append((rid, row["day"], lat, lon, row["timezone"], *figures,
                         HV.weather_model_source(row["latitude"], row["longitude"],
                                                 row["day"])))
    cur.executemany("""INSERT INTO race_weather_modelled (race_id, day, latitude,
        longitude, timezone, air_max_c, rain_mm, rain_hours, wind_max_kmh,
        source) VALUES (?,?,?,?,?,?,?,?,?,?)""", modelled)
    # The credit the figures carry wherever they go, its year the harvest's
    # (AF-149): the race page and the facts artefact read it from here.
    if modelled:
        cur.execute("INSERT INTO meta VALUES (?,?)",
                    ("copernicus_credit", HV.copernicus_credit()))
    print(f"  race weather: {len(reported)} reported ({stale} passed over), "
          f"{len(modelled)} modelled ({stale_m} passed over)")


def _stage_36d_driver_portraits(b):
    """the portrait of each driver of the pilot season"""
    cur = b.cur

    # --- the driver route: an identification portrait (PD-18)
    #
    # Keyed on the driver, at 'unverified', the article route's rung. The
    # harvest's checks run again here: the article was matched on the date of
    # birth, so the date it was matched on must still be the register's; the
    # Commons category must name the driver, as the register or the article
    # spells them; and the file must be a photograph on Commons, freely
    # licensed, with somebody to credit. A row that fails either of the first
    # two is passed over and named here, not shown on a match that no longer
    # holds; verify.py's floor on driver_id then fails and says which harvest
    # to rerun.
    register = {did: (name, born) for did, name, born in
                cur.execute("SELECT id, full_name, born FROM drivers")}
    kept, stale = 0, []
    for im in HV.load_driver_images():
        did = im.get("driver_id")
        name, born = register.get(did, (None, None))
        if (name is None or not born or im.get("born") != born
                or not HV.driver_category_names(
                    im.get("category"),
                    HV.driver_name_forms(name, im.get("article")))):
            stale.append(did)
            continue
        f = im.get("file_name") or ""
        where = f"driver_images: {did}"
        if not f.lower().endswith(HV.DRIVER_PORTRAIT_SUFFIX):
            raise SystemExit(f"{where}'s {f} is not a JPEG.")
        if HV.CIRCUIT_PHOTOGRAPH_MARKED.search(f):
            raise SystemExit(f"{where}'s {f} carries a copyright mark in its "
                             f"name.")
        if im.get("repository") != "shared":
            raise SystemExit(f"{where} points at a file hosted "
                             f"{im.get('repository')!r}, not Wikimedia "
                             f"Commons.")
        if not im.get("licence"):
            raise SystemExit(f"{where} states no licence for {f}.")
        if not (im.get("artist") or im.get("credit")):
            raise SystemExit(f"{where} names no author for {f}.")
        if any(HV.CREDIT_PERMISSION.search(im.get(c) or "")
               for c in ("artist", "credit")):
            raise SystemExit(f"{where}'s {f} is credited as uploaded on "
                             f"somebody else's permission.")
        if not im.get("description_url"):
            raise SystemExit(f"{where} has no description page for {f}.")
        cur.execute("""INSERT INTO article_images (route, driver_id,
            category, file_name, repository, licence, licence_url, artist,
            credit, description_url, thumb_url, width, height, name_matches,
            confidence)
            VALUES ('driver',?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (did, im["category"], f, im["repository"], im["licence"],
             im.get("licence_url"), im.get("artist"), im.get("credit"),
             im["description_url"], im.get("thumb_url") or None,
             int(im["width"]) if im.get("width") else None,
             int(im["height"]) if im.get("height") else None,
             int(HV.driver_file_names(f, name)), "unverified"))
        kept += 1
    print(f"  driver portraits: {kept} at 'unverified'; {len(stale)} passed "
          f"over, their date of birth or category no longer the driver's"
          + (f" ({', '.join(map(str, stale))})" if stale else ""))


def _stage_37_link_entries_to_cars(b):
    """link race entries to the curated car that scored them"""
    cur = b.cur
    known_cons = b.known_cons
    entrants = b.entrants

    # --- link race entries to the curated car that scored them
    #
    # Two routes, and the precise one goes first.
    #
    # 1. Through the chassis. Where the chassis rules resolved one and
    #    that chassis belongs to a curated car, the car follows with no
    #    assumption at all.
    #
    # 2. CAR_SEASONS, the authored claim that every race a constructor won,
    #    took pole for or set fastest lap in that season was in this car.
    #    That claim is now CHECKED rather than trusted: it is applied only
    #    where the season's entry lists name no chassis outside the ones the
    #    car covers. Twelve of the forty-one pairs fail that test, and the
    #    cost of having trusted them shows up the moment poles can be
    #    attributed at all - McLaren ran the M23 and the M26 through 1976 and
    #    1977, and the blanket claim handed every one of Hunt's sixteen poles
    #    to the M23 against a published career fourteen.
    #
    # Where the claim is not corroborated and the chassis did not resolve,
    # the entry keeps no car. "We do not know whether that pole was an M23 or
    # an M26" is the true answer.
    cur.execute("""UPDATE race_entries SET car_id = (
        SELECT c.car_id FROM chassis c WHERE c.id = race_entries.chassis_id)
        WHERE chassis_id IS NOT NULL""")

    season_all = {}
    for year, _entrant, f1db_cons, _eman, ch_ids, _e, _t in entrants:
        our = HV.constructor_for_f1db(f1db_cons, year)
        if our in known_cons:
            season_all.setdefault((our, year), set()).update(ch_ids)

    uncorroborated = []
    for cid, yr in CR.CAR_SEASONS:
        row = cur.execute("""SELECT constructor_id, from_year, to_year
                             FROM cars WHERE id=?""", (cid,)).fetchone()
        if row is None:
            raise SystemExit(f"car season: unknown car {cid}")
        cons, fy, ty = row
        if (fy is not None and yr < fy) or (ty is not None and yr > ty):
            raise SystemExit(
                f"car season: {cid} asserted for {yr}, outside its {fy}-{ty} life")
        others = sorted(season_all.get((cons, yr), set())
                        - set(CR.CAR_CHASSIS.get(cid, ())))
        cur.execute("""INSERT INTO car_seasons (car_id, year, corroborated,
            other_chassis) VALUES (?,?,?,?)""",
            (cid, yr, 0 if others else 1, "+".join(others) or None))
        # The remainder is F1DB's: the entry lists name those chassis for the
        # constructor that season (PM-14). A NULL claim is the list naming
        # none beyond the car's, which is what `corroborated` = 1 means.
        cur.execute("""INSERT INTO claims (tbl, row_key, field, value_given,
            source) VALUES ('car_seasons', ?, 'other_chassis', ?, ?)""",
            (f"{cid}|{yr}", "+".join(others) or None, HV.F1DB_SOURCE))
        if others:
            uncorroborated.append((cid, yr, others))
            continue
        # Zero entries is legitimate: a car can race a season without winning,
        # taking pole or setting a fastest lap, and race_entries only holds
        # those. Lotus scored none of the three in 1971.
        cur.execute("""UPDATE race_entries SET car_id=? WHERE constructor_id=?
            AND car_id IS NULL
            AND race_id IN (SELECT id FROM races WHERE year=?)""",
            (cid, cons, yr))
    for cid, yr, others in uncorroborated:
        # The same (tbl, row_key, field) as the claim F1DB's side is filed
        # under above, so the two join.
        _file_discrepancy(
            cur, "car-season", "car_seasons", f"{cid}|{yr}", "other_chassis",
        f"{cid} {yr}",
            "one chassis", "+".join(others),
             f"CAR_SEASONS claims every {yr} result for this constructor was "
             f"in {cid}, but the season's entry lists also name "
             f"{', '.join(others)}. The blanket link is not applied; entries "
             f"that season get a car only where the entry lists resolved the "
             f"chassis itself.", "resolved", "claim not corroborated")

    print(f"  car linkage: {len(CR.CAR_SEASONS) - len(uncorroborated)} of "
          f"{len(CR.CAR_SEASONS)} CAR_SEASONS claims corroborated by the "
          f"entry lists")


def _stage_38_file_late_disagreements(b):
    """file the disagreements that can only be read off the loaded tables"""
    cur = b.cur

    _file_car_chassis_disagreements(cur)
    _file_session_sheet_disagreements(cur)
    _file_grid_sheet_disagreements(cur)
    _file_race_classification_disagreements(cur)
    weather_disagreements = _file_weather_disagreements(cur)
    print(f"  race weather: {weather_disagreements} reported readings the "
          f"model's day contradicts, filed open")

    # The two register spans the race records read differently, with the
    # reason beside the fact (CD-25). Not open: nothing is waiting to be
    # settled, both readings stand.
    for did, field, stored, derived, why in HV.EXPLAINED_SPANS:
        _file_discrepancy(cur, "career-span", "drivers", did, field,
                          _full_name(cur, "drivers", did), str(stored),
                          str(derived), why, "explained",
                          EACH_SIDE_RIGHT)
    # WK-12: a record against the figure Wikipedia's list gave on the day.
    # The record's side is read from `records` as it now stands. These,
    # WK-14's title credits, AF-94's tyre readings, AF-05's layout figures,
    # PM-72's licence readings and DA-38's published figures, in that order,
    # are the last discrepancies writes in STAGES, so a row added here moves
    # no existing id but those of the rows written after it in these six (the
    # PM-30 lesson).
    # Filed under the holder both named, so the row is shown on that page.
    for key, table, hid, listed, why, status, note in HV.RECORDS_LIST_READINGS:
        rec = cur.execute("SELECT record, holder, value FROM records WHERE key = ?",
                          (key,)).fetchone()
        if rec is None:
            raise SystemExit(f"RECORDS_LIST_READINGS: {key} is not a derived record")
        # A constructor's page asks for its name, as its records holder is.
        name = (_full_name(cur, table, hid) if table == "drivers" else
                (cur.execute("SELECT name FROM constructors WHERE id = ?", (hid,)).fetchone()
                 or [None])[0])
        if name is None:
            raise SystemExit(f"RECORDS_LIST_READINGS: {table} has no row {hid!r}")
        stored = f"{rec[0]}: {rec[2]}"
        if name not in rec[1].split(", "):
            stored += f", held by {rec[1]}"
            status, note = "resolved", "the record has passed to another holder"
        _file_discrepancy(cur, "records-list", "records", key, "value", name,
                          stored, listed, why, status, note)
    # WK-14: a drivers' title the list credits to another constructor than
    # the records do. The records' side is the race records' credit, read as
    # derive_records reads it: every constructor the champion scored for.
    for year, did, listed, why, status, note in HV.RECORDS_LIST_CREDITS:
        champ = cur.execute("SELECT drivers_champion FROM seasons WHERE year = ?",
                            (year,)).fetchone()
        if champ is None or champ[0] != did:
            raise SystemExit(f"RECORDS_LIST_CREDITS: {did} is not the {year} champion")
        teams = [n for (n,) in cur.execute("""SELECT c.name FROM race_entries e
              JOIN races r ON r.id = e.race_id JOIN constructors c ON c.id = e.constructor_id
             WHERE r.year = ? AND e.driver_id = ? GROUP BY c.id HAVING SUM(e.points) > 0
             ORDER BY c.name""", (year, did))]
        # Filed against the champion's titles: verify.py names a claim's row
        # by a key that is not renumbered, and takes an INTEGER primary key,
        # a season's year included, for a surrogate it will not name one by.
        # The reading is of a title the records credit to more than one
        # constructor; one that has come to be credited to a single one no
        # longer differs from the list, and its row is filed resolved.
        if len(teams) < 2:
            status, note = "resolved", "the records now credit one constructor"
        _file_discrepancy(cur, "records-list", "drivers", did, "titles",
                          _full_name(cur, "drivers", did),
                          f"{year} credited to " + " and ".join(teams), listed, why, status,
                          note)
    # AF-94: an entrant's tyres as another source lists them, where F1DB's
    # entry list names others. Written after WK-14's, so they
    # move no existing id. F1DB's side is the entrant's rows as they now
    # stand - an engine split is two rows, so their makers are pooled - and a
    # reading F1DB has come round to is filed resolved.
    for yr, eid, fcid, listed, why in S.TYRE_READINGS:
        held = cur.execute("""SELECT tyre_names, constructor_id FROM season_entrants
                              WHERE year = ? AND entrant_id = ? AND f1db_constructor_id = ?
                              ORDER BY id""", (yr, eid, fcid)).fetchall()
        cids = {c for _t, c in held}
        if not held or len(cids) != 1 or None in cids:
            raise SystemExit(f"TYRE_READINGS: {yr} {eid} {fcid} is not one constructor's "
                             f"entry in season_entrants")
        names = []
        for tnames, _c in held:
            names += [n for n in (tnames or "").split("+") if n and n not in names]
        name = cur.execute("SELECT name FROM constructors WHERE id = ?",
                           (cids.pop(),)).fetchone()[0]
        agree = set(names) == set(listed)
        _file_discrepancy(cur, "entrant-tyres", "season_entrants", f"{yr}|{eid}|{fcid}",
                          "tyre_names", name, " and ".join(names) or None,
                          " and ".join(listed), why,
                          "resolved" if agree else "open",
                          "the entry list now agrees" if agree else None)
    _file_layout_figures(cur)
    # PM-72: a driver's other racing licence. Written after the layout
    # figures, so it moves no id but the published figures' after it.
    for did, held, other, why in HV.NATIONALITY_READINGS:
        _file_discrepancy(cur, "licence-nationality", "drivers", did, "nationality",
                          _full_name(cur, "drivers", did), held, other, why,
                          "explained", "raced on two countries' licences")
    # DA-38: a car article's figure below the records' count. Written after
    # the licence readings, last of all, so it moves no existing id.
    _file_published_below_records(cur)


def _file_published_below_records(cur):
    """File every race, win and pole total a car article publishes that is below
    what the race records link to the chassis read from it (DA-38).

    data/cars.py, above PUBLISHED_BELOW_RECORDS, says why only below. Counted
    by article, over every chassis that names it, and only to the day the
    articles were read, so a race run since is never the difference and a
    refresh's new race cannot make one. Reading the articles again can: one
    not yet brought up to date after a race weekend is below the records until
    it is, and stops the build until it is declared or read again."""
    declared = {}
    for ch_id, field, published, counted, status, note, why in CR.PUBLISHED_BELOW_RECORDS:
        if field not in ("published_races", "published_wins", "published_poles"):
            raise SystemExit(f"PUBLISHED_BELOW_RECORDS: {ch_id} {field!r} is not a "
                             f"figure compared")
        row = cur.execute("SELECT article, full_name FROM chassis WHERE id = ?",
                          (ch_id,)).fetchone()
        if row is None or row[0] is None:
            raise SystemExit(f"PUBLISHED_BELOW_RECORDS: {ch_id} is no chassis read "
                             f"from an article")
        if (row[0], field) in declared:
            raise SystemExit(f"PUBLISHED_BELOW_RECORDS declares {row[0]} {field} twice")
        declared[(row[0], field)] = (ch_id, row[1], (published, counted), status, note, why)
    found = {}
    for article, kinds, races, wins, poles, started, won, on_pole in cur.execute(f"""
            WITH linked AS (
                SELECT c.article,
                       COUNT(DISTINCT CASE WHEN {STARTED} THEN e.race_id END) AS started,
                       COUNT(DISTINCT CASE WHEN e.finish_position = 1 THEN e.race_id END) AS won,
                       COUNT(DISTINCT CASE WHEN e.pole = 1 THEN e.race_id END) AS on_pole
                  FROM chassis c JOIN race_entries e ON e.chassis_id = c.id
                  JOIN races r ON r.id = e.race_id
                 WHERE c.article IS NOT NULL AND r.date_iso <= ?
                 GROUP BY c.article)
            SELECT c.article, COUNT(DISTINCT COALESCE(c.published_races, 'none') || '|'
                                          || COALESCE(c.published_wins, 'none') || '|'
                                          || COALESCE(c.published_poles, 'none')),
                   MAX(c.published_races), MAX(c.published_wins), MAX(c.published_poles),
                   l.started, l.won, l.on_pole
              FROM chassis c JOIN linked l ON l.article = c.article
             GROUP BY c.article""", (HV.car_specs_read_on(),)).fetchall():
        if kinds != 1:
            raise SystemExit(f"the chassis read from {article!r} carry different "
                             f"published figures; an article gives one")
        for field, published, counted in (("published_races", races, started),
                                          ("published_wins", wins, won),
                                          ("published_poles", poles, on_pole)):
            if published is not None and published < counted:
                found[(article, field)] = (published, counted)
    bad = [f"{a} {f} {found[(a, f)][0]} against {found[(a, f)][1]}, undeclared"
           for a, f in sorted(set(found) - set(declared))]
    bad += [f"{a} {f} declared, and no longer below the records"
            for a, f in sorted(set(declared) - set(found))]
    bad += [f"{a} {f} declared as {declared[(a, f)][2]}, now {found[(a, f)]}"
            for a, f in sorted(set(declared) & set(found))
            if declared[(a, f)][2] != found[(a, f)]]
    if bad:
        raise SystemExit("a car article publishes fewer than the race records link to "
                         "its chassis: " + "; ".join(bad)
                         + ". Settle each in data/cars.py PUBLISHED_BELOW_RECORDS.")
    for (_article, field), (ch_id, name, (published, counted), status, note, why) in \
            declared.items():
        _file_discrepancy(cur, "published-figure", "chassis", ch_id, field, name,
                          str(published), str(counted), why, status, note)


def _file_layout_figures(cur):
    """a layout's length or turns where F1DB gives another figure (AF-05)

    Written after the tyre readings, so the rows move no id but the licence
    readings' and the published figures' after them. The build files what data/circuits.py declares against the
    figure the layout row holds; whether the declarations are the
    disagreements there are is verify.py's to say, from its own comparison.
    """
    def held(cid, key, field):
        if field not in ("length_km", "turns"):
            raise SystemExit(f"layout figures: {cid} {key} {field!r} is not a layout's figure")
        row = cur.execute(f"""SELECT l.{field}, c.name || ', ' || l.layout_name
              FROM circuit_layouts l JOIN circuits c ON c.id = l.circuit_id
             WHERE l.circuit_id = ? AND l.layout_key = ?""", (cid, key)).fetchone()
        if row is None or row[0] is None:
            raise SystemExit(f"layout figures: {cid} {key} holds no {field} to compare")
        return row

    for cid, key, field, readings, why in C.LAYOUT_READINGS:
        value, subject = held(cid, key, field)
        _file_discrepancy(cur, "layout-figure", "circuit_layouts", f"{cid}|{key}", field,
                          subject, f"{value:g}", " and ".join(f"{x:g}" for x in readings),
                          why, "open")
    for cid, key, field, typed, fixed, why in C.LAYOUT_FIGURES_CORRECTED:
        value, subject = held(cid, key, field)
        if value != fixed:
            raise SystemExit(f"LAYOUT_FIGURES_CORRECTED {cid} {key} {field}: LAYOUTS holds "
                             f"{value:g}, not the corrected {fixed:g}")
        _file_discrepancy(cur, "layout-figure", "circuit_layouts", f"{cid}|{key}", field,
                          subject, f"{typed:g}", f"{fixed:g}", why, "resolved", "corrected")


def _stage_39_chassis_and_car_counts(b):
    """hold the chassis links to the entry lists, then count each chassis's and car's races"""
    cur = b.cur

    # A car's DESIGN life and its RACING life are different facts, and this
    # check used to conflate them. cars.from_year/to_year describe the works
    # car - the Ferrari 500 is 1952-1953, the two seasons it won everything.
    # The chassis register, built from the entry lists, records that the same
    # chassis was entered until 1957: Ecurie Francorchamps ran one in 1954,
    # Scarlatti in 1956, de Tomaso in 1957. Privateers racing last year's car
    # is not a data error, it is most of the 1950s and 1960s.
    #
    # So the hard check is against the CHASSIS register, which is the source
    # that actually knows when a chassis raced, and the gap against the
    # curated years is counted rather than fatal.
    bad = cur.execute("""SELECT r.year, e.driver_id, e.chassis_id,
            ch.first_year, ch.last_year
        FROM race_entries e
        JOIN chassis ch ON ch.id = e.chassis_id
        JOIN races r ON r.id = e.race_id
        WHERE ch.first_year IS NOT NULL
          AND (r.year < ch.first_year
               OR (ch.last_year IS NOT NULL AND r.year > ch.last_year))
        LIMIT 3""").fetchall()
    if bad:
        raise SystemExit(
            "chassis linkage: an entry is dated outside the seasons the "
            f"entry lists record that chassis as entered - {list(bad)}")

    privateer = cur.execute("""SELECT COUNT(*) FROM race_entries e
        JOIN cars c ON c.id = e.car_id
        JOIN races r ON r.id = e.race_id
        WHERE r.year < c.from_year
           OR (c.to_year IS NOT NULL AND r.year > c.to_year)""").fetchone()[0]
    if privateer:
        print(f"  car linkage: {privateer} entries run a car after its "
              f"curated years, inside the seasons the chassis register "
              f"allows - privateers on last year's machinery")


    # A chassis may not be credited with a race run outside the seasons the
    # entry lists record it in. This cannot fail given how the links are
    # made; it is here so that it cannot start failing silently later.
    bad = cur.execute("""SELECT e.id FROM race_entries e
        JOIN chassis c ON c.id = e.chassis_id JOIN races r ON r.id = e.race_id
        WHERE r.year < c.first_year OR r.year > c.last_year LIMIT 1""").fetchone()
    if bad:
        raise SystemExit("chassis linkage: an entry falls outside its "
                         "chassis's entered seasons")

    cur.execute("""UPDATE chassis SET
        races = (SELECT COUNT(DISTINCT e.race_id) FROM race_entries e
                 WHERE e.chassis_id = chassis.id),
        wins = (SELECT COUNT(DISTINCT e.race_id) FROM race_entries e
                WHERE e.chassis_id = chassis.id AND e.finish_position = 1)""")

    # The reconciliation. `wins` is counted from this database's own race
    # records through the linkage above; `published_wins` was read off the
    # car's Wikipedia article by a different route entirely. A chassis cannot
    # have won more races than its published career total, and one that has
    # means the linkage is wrong.
    over = cur.execute("""SELECT id, full_name, wins, published_wins
        FROM chassis WHERE published_wins IS NOT NULL AND wins > published_wins
        ORDER BY wins - published_wins DESC""").fetchall()
    for cid_, full_, derived_, published_ in over:
        # A family article publishes the family's total, so a single chassis
        # in a family can only ever come in under it. Exceeding it is a real
        # linkage error.
        raise SystemExit(
            f"chassis linkage: {full_} is credited with {derived_} wins from "
            f"the race records but its article publishes {published_}")

    cur.execute("""UPDATE cars SET
        races = (SELECT COUNT(DISTINCT e.race_id) FROM race_entries e
                 WHERE e.car_id = cars.id),
        wins = (SELECT COUNT(DISTINCT e.race_id) FROM race_entries e
                WHERE e.car_id = cars.id AND e.finish_position = 1),
        poles = (SELECT COUNT(DISTINCT e.race_id) FROM race_entries e
                 WHERE e.car_id = cars.id AND e.pole = 1),
        fastest_laps = (SELECT COUNT(DISTINCT e.race_id) FROM race_entries e
                        WHERE e.car_id = cars.id AND e.fastest_lap = 1)""")


def _stage_40_circuit_event_and_constructor_counts(b):
    """count the races of each circuit and Grand Prix, and the poles and last entry of each constructor"""
    cur = b.cur

    cur.execute("""UPDATE circuits SET gp_count = (
        SELECT COUNT(*) FROM races r WHERE r.circuit_id = circuits.id
                                      AND r.status = 'completed')""")
    cur.execute("""UPDATE grands_prix SET
        editions = (SELECT COUNT(*) FROM races r
                    WHERE r.gp_id = grands_prix.id AND r.status = 'completed'),
        first_held = (SELECT MIN(year) FROM races r WHERE r.gp_id = grands_prix.id),
        last_held  = (SELECT MAX(year) FROM races r WHERE r.gp_id = grands_prix.id),
        circuits_used = (SELECT GROUP_CONCAT(DISTINCT c.name) FROM races r
                         JOIN circuits c ON c.id = r.circuit_id
                         WHERE r.gp_id = grands_prix.id)""")
    cur.execute("""UPDATE constructors SET poles = (
        SELECT COUNT(*) FROM race_entries e
        WHERE e.constructor_id = constructors.id AND e.pole = 1)""")

    # constructors.last_entry is documented as "NULL = still competing", and
    # ten constructors that last raced between 1951 and 1997 carried NULL, so
    # a consumer following the comment got Talbot-Lago as a current team. For
    # a constructor the register marks inactive, the last season it has a race
    # entry in is the figure; an active one keeps NULL, which is now true.
    cur.execute("""UPDATE constructors SET last_entry = (
            SELECT MAX(r.year) FROM race_entries e JOIN races r ON r.id = e.race_id
             WHERE e.constructor_id = constructors.id)
        WHERE last_entry IS NULL AND active = 0
          AND EXISTS (SELECT 1 FROM race_entries e WHERE e.constructor_id = constructors.id)""")


def _stage_41_one_spelling_per_country_and_status(b):
    """one spelling for each country and each result status"""
    cur = b.cur

    normalise_countries(cur)
    normalise_result_statuses(cur)


def _stage_42_coverage_and_gap_counts(b):
    """what the database claims for itself in meta, and the races each known gap touches, measured"""
    cur = b.cur

    # The coverage claim inside the artefact is read off the season register,
    # so a new season cannot leave it saying last year's range (SD-12).
    lo, hi = cur.execute("SELECT MIN(year), MAX(year) FROM seasons").fetchone()
    cur.execute("UPDATE meta SET value = ? WHERE key = 'coverage_seasons'",
                (f"{lo}-{hi}",))
    if cur.rowcount != 1:
        raise SystemExit("meta.coverage_seasons is missing; the coverage claim "
                         "would silently keep whatever was typed")

    # The coverage note, from the counts, so it cannot say the database lacks
    # what it holds (CR-08, PD-24). One function, so verify.py rebuilds the
    # same string and compares it whole.
    cur.execute("UPDATE meta SET value = ? WHERE key = 'coverage_note'",
                (coverage_note(cur),))
    if cur.rowcount != 1:
        raise SystemExit("meta.coverage_note is missing")

    # The natural keys, each column that holds NULL marked `?` (DA-53).
    cur.execute("UPDATE meta SET value = ? WHERE key = 'id_stability_keys'",
                (natural_keys_note(b.con),))
    if cur.rowcount != 1:
        raise SystemExit("meta.id_stability_keys is missing")

    # A gap's race count is measured, never typed (DA-16, #210): each query
    # in data/harvest.py GAP_RACES counts the races its gap touches, run here
    # because the chassis links and qualifying sheets it counts are loaded by
    # the stages above, and re-run by verify.py. A gap with no query holds
    # NULL - not counted in races - where a typed 0 said no race was touched.
    for key, query in HV.GAP_RACES.items():
        n = cur.execute(query).fetchone()[0]
        if cur.execute("UPDATE known_gaps SET races_affected = ? WHERE key = ?",
                       (n, key)).rowcount != 1:
            raise SystemExit(f"GAP_RACES measures {key!r}, which is not a known gap")


def _stage_43_prose_figures(b):
    """expand the figures in the prose the database carries about itself"""
    con = b.con
    cur = b.cur

    # The same discipline for the prose the database carries about itself.
    # `source_registry` is read straight onto /data/sources, and its figures
    # were typed: 1,161 races and 27,555 entries against 1,163 and 27,504
    # held, with qualifying, standings and pit stops stale beside them,
    # because nothing recomputed them (CD-38, AF-63); `known_gaps` on
    # /data/quality had the same (CD-45). Each is now a {{fig:name}} token in
    # data/current.py or data/harvest.py that this expands off the counts,
    # here and not at insert time because the tables it counts are loaded by
    # the stages above. verify.py re-expands the literals and compares whole,
    # and refuses a token that survived into any text column.
    pf = _prose_figures()
    rewritten = pf.apply(cur)
    left = pf.survivors(con)
    if left:
        raise SystemExit(
            "a figure token reached the built database in "
            + "; ".join(f"{t}.{c} ({n} row(s))" for t, c, n in left)
            + ". Expand it by naming the column in tools/prose_figures.py PROSE.")
    print(f"  prose figures: {rewritten} row(s) rewritten from the counts")

def _stage_44_report_skipped_rounds(b):
    """print the rounds F1DB has and the calendar does not"""

    # Every loader's skipped rounds, in one place, so a round F1DB has and
    # the calendar does not is visible whichever loader met it first.
    for what, rounds in sorted(b.skipped_rounds.items()):
        print(f"  {what}: {len(rounds)} round(s) not yet on the calendar: "
              + ", ".join(f"{y} r{r}" for y, r in sorted(rounds)))


def _stage_45_source_ids_and_declared_claims(b):
    """resolve every citation to a registry entry, and refuse a claim nothing declares"""
    con = b.con
    cur = b.cur

    resolved = store_source_ids(con)
    print(f"  source_id: {resolved} rows across the tables carrying `source` "
          f"resolved to a registry entry")
    undeclared = [f"{t}.{f}" for t, f in cur.execute(
        "SELECT DISTINCT tbl, field FROM claims ORDER BY 1, 2")
        if (t, f) not in N.CLAIM_FIELDS and (t, f) not in N.CLAIM_EXCEPTIONS]
    if undeclared:
        raise SystemExit(
            "claims holds " + ", ".join(undeclared) + ", which neither CLAIM_FIELDS "
            "nor CLAIM_EXCEPTIONS in data/current.py declares. Name the column it backs.")
    print("  claims: " + ", ".join(
        f"{t} {n}" for t, n in cur.execute(
            "SELECT tbl, COUNT(*) FROM claims GROUP BY tbl ORDER BY tbl")))


def _stage_46_released_ids(b):
    """give back the surrogate ids a release published"""
    con = b.con

    # ------------------------------------------- the ids a release published
    #
    # DA-55. A surrogate id is handed out in insert order, so a row removed or
    # added mid-table renumbers every row after it, and between v2.26 and the
    # build that was to be v2.27 that moved 19,545 qualifying ids and 151
    # pit_stops ids the release had published as stable. Here, after every
    # loader, each table in ID_LEDGER_APPLIED gets its ids back from its
    # ledger in data/ids/ (tools/id_ledger.py); verify.py checks every stable
    # table against its ledger, these and the ones not rewritten alike.
    ledger = _tool("id_ledger")
    for table in N.ID_LEDGER_APPLIED:
        stability, key = N.ID_STABILITY.get(table, (None, None))
        if stability != "stable" or not key:
            raise SystemExit(f"ID_LEDGER_APPLIED names {table}, which ID_STABILITY "
                             f"does not declare stable with a natural key")
        held = ledger.read(table)
        if held is None:
            raise SystemExit(f"ID_LEDGER_APPLIED names {table}, which has no "
                             f"ledger at {os.path.relpath(ledger.path(table), HERE)}")
        if held[1] != tuple(key):
            raise SystemExit(f"{table}: the ledger is keyed on ({', '.join(held[1])}), "
                             f"ID_STABILITY on ({', '.join(key)})")
        moved = ledger.assign(con, table, key, held[2])
        print(f"  {table}: {moved:,} ids set apart from insert order, to keep the "
              f"ones releases up to {held[0]} published")


def _stage_47_source_ceiling(b):
    """lower a confidence typed above what the row's source supports"""
    cur = b.cur

    # ------------------------------------------- what a source supports
    #
    # The rule in docs/DERIVED-CONFIDENCE.md: a row stands no higher than the
    # authority of its source allows (AUTHORITY_TIERS). A tier typed in
    # data/*.py or carried by a loader below that is kept, because it is
    # somebody's doubt about the row and a source cannot settle it;
    # TIERS_BELOW says which those are, and verify.py holds the two together.
    #
    # A Wikipedia article supports `reference`, however settled its subject:
    # `high` is defined by official sources, and 58 rows of cars, circuits and
    # team radio stood there on an article until PM-16.
    #
    # Content with authority 'authored' has no external source to be compared
    # against and no check in verify.py that constrains a value, so it cannot
    # honestly sit above 'medium' - the tier that says "correct in substance,
    # confirm the figure before publication". Until v2.16 most of it sat at
    # 'high', which is may_publish = 1 and promised a citable official record
    # that does not exist. Two rows even sat at 'verified', against the
    # standing rule that nothing reaches 'verified' without an official
    # source.
    #
    # This runs after every loader, so it cannot be undone by one, and after
    # source_id is resolved, which it reads.
    rank = dict(cur.execute("SELECT confidence, rank FROM provenance").fetchall())
    declared = {t: (sid, un) for t, sid, un in cur.execute(
        "SELECT tbl, source_id, unconstrained FROM table_provenance").fetchall()}
    lowered = {}
    for (tbl,) in cur.execute("""SELECT name FROM sqlite_master WHERE type = 'table'
            AND name <> 'provenance' ORDER BY name""").fetchall():
        cols = {c[1] for c in cur.execute(f'PRAGMA table_info("{tbl}")')}
        if "confidence" not in cols:
            continue
        sid, unconstrained = declared.get(tbl, (None, 0))
        for authority, tiers in N.AUTHORITY_TIERS.items():
            top = (N.UNCONSTRAINED_TIERS if unconstrained else tiers)[0]
            above = [t for t in rank if rank[t] < rank[top]]
            cur.execute(f"""UPDATE "{tbl}" SET confidence = ?
                WHERE confidence IN ({",".join("?" * len(above))})
                  AND (SELECT authority FROM source_registry
                        WHERE id = {"source_id" if "source_id" in cols else "?"}) = ?""",
                [top, *above, *([] if "source_id" in cols else [sid]), authority])
            if cur.rowcount:
                lowered[(tbl, top)] = lowered.get((tbl, top), 0) + cur.rowcount
    print(f"  confidence: {sum(lowered.values())} rows lowered to what their source supports: "
          + ", ".join(f"{t} {n} to {top!r}" for (t, top), n in sorted(lowered.items())))


def _stage_48_checks_and_column_origins(b):
    """record what each check compares, and where each column has its values from"""
    con = b.con
    cur = b.cur

    # What each check compares and the rows it compared (PM-15). Here, after
    # every loader and after the ids are settled, because each row's SQL is
    # run once over the finished tables for its count. verify.py runs it
    # again and holds it to the rows the check itself compared.
    for id_, name, tbl, field, kind, value, against, constrains, note in K.CHECKS:
        covered = len(cur.execute(constrains).fetchall())
        cur.execute("""INSERT INTO checks (id, name, tbl, field, kind, value_source,
            against_source, constrains, rows_covered, note)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (id_, name, tbl, field, kind, value, against, constrains, covered, note))
    print(f"  checks: {len(K.CHECKS)} declared, "
          f"{sum(1 for c in K.CHECKS if c[4] == 'cross')} against a second source")

    # The same by row (PM-16): on every table a check there compares with a
    # second source, which columns of each row one agreed with.
    marked = store_cross_checked(con)
    print("  cross_checked: " + ", ".join(f"{t} {n}" for t, n in marked.items()))

    # Where each column has its values from (DA-30, #622): the facts
    # artefact's declaration, read column by column. Last, because it reads
    # every table's columns, this one's included; verify.py derives it again
    # and compares the whole table.
    rows = _tool("facts_artefact").origins(con)
    con.executemany("INSERT INTO column_origin (tbl, col, origin, via, rule) "
                    "VALUES (?, ?, ?, ?, ?)", rows)
    print(f"  column origins: {len(rows)} columns, "
          f"{sum(1 for r in rows if r[2] is None)} not established")


def _stage_48b_data_dictionary(b):
    """write down what a row of each table is, and what the schema says of each column"""
    con = b.con

    # DA-21. After 45, which gives `source_id` to the tables that carry
    # `source`: the columns are read from the database, and only the words
    # from schema.sql. verify.py derives it again and compares.
    with open(os.path.join(HERE, "schema.sql"), encoding="utf-8") as f:
        rows = _tool("data_dictionary").rows(con, f.read())
    con.executemany("INSERT INTO data_dictionary (tbl, position, col, kind, grain, "
                    "grain_key, type, nullable, description) VALUES (?,?,?,?,?,?,?,?,?)",
                    rows)
    held = [r for r in rows if r[3] == "table" and r[1]]
    print(f"  data dictionary: {len(rows)} rows, {sum(1 for r in held if r[8])} of "
          f"{len(held)} table columns described")


def _stage_99_finish(b):
    """commit, split the geometry out of f1.db, and reclaim the free pages"""
    con = b.con

    con.commit()

    # The ODbL centrelines leave f1.db here, before the VACUUM reclaims the
    # pages they occupied. Everything that checks them has already run.
    moved = split_geometry(con)
    if moved:
        print(f"  circuit geometry: {moved} centrelines moved to "
              f"{os.path.basename(GEOMETRY_DB)} — f1.db carries no "
              f"OpenStreetMap data")

    # The build writes and rewrites rows as sources layer on top of each
    # other, which leaves free pages behind. The web app fetches this file
    # whole, so reclaiming them is not housekeeping.
    con.execute("VACUUM")
    con.commit()


def store_source_ids(con):
    """Give every table carrying `source` a `source_id`, and fill it (DA-03).

    Until this, which registry entry a row belonged to - and so under what
    licence it may be redistributed - was answerable only in Python: a
    longest-prefix match on source_registry.url and then the regular
    expressions in source_patterns, which SQLite cannot evaluate. Storing the
    answer makes it a join.

    The tables are read from sqlite_master rather than listed, so a table
    that gains `source` gains this with it. source_registry is left out: its
    `source` is a source's name, not a citation. A value that resolves to
    nothing stops the build, because a row whose source nobody has assessed
    is a row whose licence nobody knows. verify.py re-resolves every value by
    its own copy of the rule and compares.
    """
    registry = con.execute(
        "SELECT id, url FROM source_registry WHERE url IS NOT NULL "
        "AND url <> ''").fetchall()
    patterns = [(re.compile(p), sid) for sid, p in con.execute(
        "SELECT source_id, pattern FROM source_patterns ORDER BY id")]

    def resolve(text):
        best = None
        for sid, url in registry:
            if text.startswith(url.rstrip("/")) and (
                    best is None or len(url) > len(best[1])):
                best = (sid, url)
        if best:
            return best[0]
        return next((sid for rx, sid in patterns if rx.match(text)), None)

    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' "
        "AND name <> 'source_registry' ORDER BY name")]
    written, unresolved = 0, []
    for table in tables:
        columns = [c[1] for c in con.execute(f'PRAGMA table_info("{table}")')]
        if "source" not in columns:
            continue
        if "source_id" not in columns:
            con.execute(f'ALTER TABLE "{table}" ADD COLUMN source_id '
                        f'INTEGER REFERENCES source_registry(id)')
        for (text,) in con.execute(
                f'SELECT DISTINCT source FROM "{table}" WHERE source IS NOT NULL '
                f"AND TRIM(source) <> ''").fetchall():
            sid = resolve(text)
            if sid is None:
                unresolved.append(f"{table}: {text}")
                continue
            written += con.execute(
                f'UPDATE "{table}" SET source_id = ? WHERE source = ?',
                (sid, text)).rowcount
    if unresolved:
        raise SystemExit(
            f"{len(unresolved)} source value(s) resolve to no registry entry, "
            f"e.g. {'; '.join(unresolved[:3])}. Add a pattern to "
            f"SOURCE_PATTERNS in data/current.py, or correct the citation.")
    return written


def store_cross_checked(con):
    """Give each table a cross check covers a `cross_checked`, and fill it (PM-16).

    `checks` holds, per column, SQL returning the rows a second source agreed
    with. This turns it round: per row, the columns, in the table's own order
    and separated by ', ', and NULL where there is none. It says nothing the
    `checks` rows do not; it is here so that a reader with a row in front of
    them has the answer beside its tier. Returns {table: rows marked}.
    """
    agreed = {}
    for table, field, constrains in con.execute(
            "SELECT tbl, field, constrains FROM checks WHERE kind = 'cross' "
            "ORDER BY id").fetchall():
        rows = agreed.setdefault(table, {})
        for (key,) in con.execute(constrains).fetchall():
            rows.setdefault(key, set()).add(field)
    for table, rows in sorted(agreed.items()):
        info = con.execute(f'PRAGMA table_info("{table}")').fetchall()
        (pk,) = [c[1] for c in info if c[5]]
        con.execute(f'ALTER TABLE "{table}" ADD COLUMN cross_checked TEXT')
        con.executemany(
            f'UPDATE "{table}" SET cross_checked = ? WHERE "{pk}" = ?',
            [(", ".join(c[1] for c in info if c[1] in fields), key)
             for key, fields in rows.items()])
    return {t: len(rows) for t, rows in sorted(agreed.items())}


GEOMETRY_DB = os.path.join(HERE, "f1-geometry.db")
BUILD_GEOMETRY_DB = GEOMETRY_DB + ".tmp"
# --------------------------------------------------------------- countries
#
# When this was written, three columns named a country - drivers.nationality,
# constructors.country and circuits.country - and they did not agree on how
# (seven are held now; COUNTRY_COLUMNS names them). The register
# held 116 drivers from the "United States of America" and 42 from the
# "United States", which are the same place; seven countries were coded twice
# (Germany as GER and DEU, the Netherlands as NED and NLD); and ten
# constructors had a DEMONYM where a country name belongs - "British",
# "French", "Italian", "Brazilian".
#
# That was visible, not cosmetic. The drivers page builds its nationality
# filter from the distinct values, so a reader got two United States to choose
# between, showing 42 drivers and 116. Grouped, the United States is the
# second-largest nationality in the sport at 158 - ahead of Italy - and the
# split hid it in second AND sixth place.
#
# WHY THE F1DB REGISTRY DECIDES IT
#     Either spelling would fix the split. What settles the direction is that
#     only one of them can be CHECKED: harvest/f1db_countries.txt is a real
#     registry of 249 countries under CC BY, so "is this a country?" has an
#     answer the build can compute. The sporting codes - GER, SUI, NED - are
#     what a broadcast uses and what a reader may expect, but they were typed
#     by hand and trace to nothing, so nothing could ever tell you one was
#     wrong. A vocabulary nothing can verify is how the split happened.
#
# Aliases are the values that MEAN a registry country and are spelled
# otherwise. Every one is a rename, never a reinterpretation.
COUNTRY_ALIASES = {
    "United States": "United States of America",
    # Demonyms found in constructors.country, where a country name belongs.
    "British": "United Kingdom",
    "French": "France",
    "Italian": "Italy",
    "Brazilian": "Brazil",
}

# Values that are NOT in the registry and must not be forced into it. Each is
# a deliberate answer to a question the registry cannot express, and each says
# why, so the next pass over this data does not quietly erase it.
#
# Declared under the (table, column) it was decided for, and accepted in that
# one only (CR-97). While this was one set for every column, a driver could
# have carried "Italy/Switzerland", declared for a person's nationality,
# unrefused - and kept whatever nationality_code was typed beside it, because
# the code is not reset from the registry for an exception.
#
# A value naming two countries joins two names with "/", each spelled as the
# registry spells it (CR-98), with one short form: "United States", the alias
# above, because "United States of America/United Kingdom" is wide enough to
# make the constructors table scroll sideways at 1280 px, where it fits.
# tests/test_country_exceptions.py holds every half to that.
COUNTRY_EXCEPTIONS = {
    ("drivers", "nationality"): {
        "Rhodesia":
            "John Love raced for Rhodesia, which no longer exists. F1DB "
            "records him as Zimbabwean, which is the modern state and the "
            "wrong answer for the era he raced in. Held deliberately since "
            "the podium-only register was re-sourced to F1DB; see "
            "PODIUM_ONLY_F1DB.",
    },
    ("constructors", "country"): {
        "Italy/United Kingdom":
            "A constructor based in two countries at once. The registry names "
            "one country per row and cannot say this.",
        "United States/United Kingdom":
            "As Italy/United Kingdom.",
        "Germany/Switzerland":
            "As Italy/United Kingdom.",
    },
    # CR-94.
    ("engine_manufacturers", "country"): {
        "United Kingdom/United States":
            "Ford Cosworth: an engine manufacturer recorded against two "
            "countries, a British engine builder's name joined to an American "
            "carmaker's. The registry names one country per row and cannot "
            "say this.",
        "Austria/United Kingdom":
            "As United Kingdom/United States: Red Bull Powertrains, the "
            "engine maker of a team recorded as Austrian and based in Milton "
            "Keynes.",
    },
    # CR-94.
    ("personnel", "nationality"): {
        "South Africa/United Kingdom":
            "Gordon Murray: a person recorded with two nationalities. The "
            "registry names one country per row and cannot say this.",
        "Italy/Switzerland":
            "As South Africa/United Kingdom: Mattia Binotto.",
    },
}

# The columns normalise_countries holds to the registry. A driver's country of
# birth joined them with PD-17, a Grand Prix's country with CR-89, and an
# engine manufacturer's country and a person's nationality with CR-94, because
# "United States of America" on one column and "United States" on another is
# the same split normalise_countries exists to prevent, one table further in.
# grands_prix.country is the Grand Prix's own country, not its venue's: San
# Marino's ran at Imola, in Italy, and the circuit's own country says that. It
# is F1DB's country for the event where F1DB gives one. F1DB gives none for
# two: the European Grand Prix, which moved between countries and is NULL, and
# the Pacific, whose two editions both ran in Japan and which keeps Japan.
COUNTRY_COLUMNS = (("drivers", "nationality"),
                   ("drivers", "country_of_birth"),
                   ("constructors", "country"),
                   ("circuits", "country"),
                   ("grands_prix", "country"),
                   ("engine_manufacturers", "country"),
                   ("personnel", "nationality"))


def normalise_countries(cur):
    """Put every country name into the F1DB registry's vocabulary.

    Renames the aliases, then sets each driver's nationality_code from the
    registry rather than from whoever typed the row. A value that is neither
    in the registry, an alias, nor an exception declared for its own column
    stops the build: it is either a new spelling of a country already here,
    which is the defect this function exists to prevent coming back, or a
    country nobody has looked at in that column.
    """
    registry = {name: alpha3 for _cid, name, alpha3, _dem in HV.load_f1db_countries()}
    renamed = coded = 0

    for table, column in COUNTRY_COLUMNS:
        declared = COUNTRY_EXCEPTIONS.get((table, column), {})
        for (value,) in cur.execute(
                f'SELECT DISTINCT "{column}" FROM "{table}" '
                f'WHERE "{column}" IS NOT NULL').fetchall():
            if value in declared or value in registry:
                continue
            target = COUNTRY_ALIASES.get(value)
            if target is None:
                raise SystemExit(
                    f"{table}.{column} holds {value!r}, which is not a country "
                    f"in harvest/f1db_countries.txt, not an alias in "
                    f"COUNTRY_ALIASES, and not an exception COUNTRY_EXCEPTIONS "
                    f"declares for {table}.{column}. Add it to one of them - a "
                    f"country spelled a second way is how the register split "
                    f"before.")
            if target not in registry:
                raise SystemExit(
                    f"COUNTRY_ALIASES maps {value!r} to {target!r}, which is "
                    f"not in the registry either.")
            cur.execute(f'UPDATE "{table}" SET "{column}" = ? '
                        f'WHERE "{column}" = ?', (target, value))
            renamed += cur.rowcount

    # The code comes from the registry, so the same country cannot be coded
    # two ways. A driver's declared exceptions keep whatever they were given:
    # the registry has no row for Rhodesia and RHO is the right code for it.
    declared = COUNTRY_EXCEPTIONS.get(("drivers", "nationality"), {})
    for (nationality,) in cur.execute(
            "SELECT DISTINCT nationality FROM drivers "
            "WHERE nationality IS NOT NULL").fetchall():
        if nationality in declared:
            continue
        cur.execute("UPDATE drivers SET nationality_code = ? "
                    "WHERE nationality = ? AND nationality_code IS NOT ?",
                    (registry[nationality], nationality, registry[nationality]))
        coded += cur.rowcount

    print(f"  countries: {renamed} value(s) renamed into the registry's "
          f"vocabulary, {coded} driver code(s) reset from it, "
          f"{sum(map(len, COUNTRY_EXCEPTIONS.values()))} declared exception(s)")


# The two tables whose `status` is a result's own wording - how a car finished
# or why it stopped - held to one vocabulary between them, so a reason is
# spelled one way whether the car stopped in a race or a sprint.
RESULT_STATUS_COLUMNS = (("race_entries", "status"), ("sprint_results", "status"))


def normalise_result_statuses(cur):
    """Give each result status one spelling, whatever its case (CR-138).

    F1DB has spelled one reason two ways: its 1982 round 3 brought 'Spun Off'
    for five cars beside the 'Spun off' every other such row holds, and
    anything that groups by status - the SQL console's question on what stops
    a car among them - then counted the five as a cause of their own. Within
    each group of values that differ only in case, every row takes the
    spelling most rows across both tables already hold; a tie takes the one
    that sorts first, so the result is a function of the sources alone. Values
    are matched by str.casefold(), which folds case and a few equivalences
    such as German sharp s; a value spelled differently in any other way is
    left as it stands, and verify.py holds the vocabulary to having no pair
    that casefold() matches.
    """
    counts = {}
    for table, column in RESULT_STATUS_COLUMNS:
        for value, n in cur.execute(
                f'SELECT "{column}", COUNT(*) FROM "{table}" '
                f'WHERE "{column}" IS NOT NULL GROUP BY "{column}"'):
            counts[value] = counts.get(value, 0) + n
    spellings = {}
    for value in counts:
        spellings.setdefault(value.casefold(), []).append(value)
    renamed = 0
    for forms in spellings.values():
        if len(forms) < 2:
            continue
        kept = min(forms, key=lambda v: (-counts[v], v))
        for table, column in RESULT_STATUS_COLUMNS:
            for value in forms:
                if value != kept:
                    cur.execute(f'UPDATE "{table}" SET "{column}" = ? '
                                f'WHERE "{column}" = ?', (kept, value))
                    renamed += cur.rowcount
    print(f"  result statuses: {renamed} row(s) respelled to the form most "
          f"rows hold, {sum(len(f) > 1 for f in spellings.values())} "
          f"case-only pair(s) folded")


def split_geometry(con):
    """Move the OpenStreetMap centrelines out of f1.db and into their own file.

    WHY THEY DO NOT SHIP IN f1.db
        OpenStreetMap is ODbL 1.0, which carries share-alike AND a database
        right. That is a different obligation from every other source here:
        CC BY (F1DB) asks only for credit, CC BY-SA (Wikipedia) reaches the
        prose taken from it, and neither says anything about the shape of the
        database around it. ODbL does. A database derived from an ODbL one is
        a Derivative Database, and publishing it means publishing the whole
        thing under ODbL.

        Twenty-five centrelines would then set the licence of 117,000 rows
        they have nothing to do with. So they are not in that database at all.

        ODbL draws the line this build relies on: a Collective Database - two
        independent databases distributed alongside each other - is NOT a
        Derivative Database, and the share-alike does not reach across. f1.db
        carries no OpenStreetMap data of any kind; f1-geometry.db carries
        nothing else, and is offered under ODbL. Take one, take both, and the
        obligation follows only the file it belongs to.

    WHY THE ROWS ARE BUILT AND THEN MOVED, RATHER THAN NEVER LOADED
        Everything that checks the geometry runs against the loaded rows -
        the re-measurement that catches Monaco's relation reading 12% long
        because it includes the pit lane, the layout_key resolution, the
        historic-layout refusal. Loading them, checking them and then moving
        them keeps every one of those checks exactly where it was.
    """
    columns = [c[1] for c in con.execute("PRAGMA table_info(circuit_geometry)")]
    rows = con.execute("SELECT * FROM circuit_geometry "
                       "ORDER BY circuit_id, layout_key").fetchall()
    if not rows:
        return 0

    if os.path.exists(BUILD_GEOMETRY_DB):
        os.remove(BUILD_GEOMETRY_DB)
    # The overlay's table is DERIVED from this build's schema, never restated
    # here. A hardcoded column list is a silent truncation waiting for the next
    # column: `segment_count`, `loose_ends` and `closes` were added to
    # circuit_geometry while this function had twelve columns written out, and
    # a copy that drops a column looks exactly like a copy that worked.
    #
    # The REFERENCES clauses go, because the overlay stands alone - there is no
    # circuits table beside it and no provenance ladder to point at.
    ddl = con.execute("SELECT sql FROM sqlite_master WHERE type='table' "
                      "AND name='circuit_geometry'").fetchone()[0]
    ddl = re.sub(r"\s+REFERENCES\s+\w+\s*\([^)]*\)", "", ddl)

    geo = sqlite3.connect(BUILD_GEOMETRY_DB)
    geo.executescript("""
        -- The circuit centrelines, traced from OpenStreetMap.
        --
        -- ODbL 1.0: https://opendatacommons.org/licenses/odbl/1-0/
        -- (c) OpenStreetMap contributors.
        --
        -- This file is a database in its own right, distributed ALONGSIDE
        -- f1.db rather than inside it. f1.db contains no OpenStreetMap data,
        -- so it is not a Derivative Database of this one and does not carry
        -- ODbL. Merging the two - which tools/geometry_overlay.py will do to
        -- a local copy - produces a database that does.
        --
        -- circuit_id matches circuits.id in f1.db. There is deliberately no
        -- foreign key: this file must stand on its own.
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
    """)
    geo.execute(ddl)
    placeholders = ",".join("?" * len(columns))
    geo.executemany(f"INSERT INTO circuit_geometry VALUES ({placeholders})", rows)
    geo.executemany("INSERT INTO meta VALUES (?,?)", [
        ("database_name", "F1 circuit centrelines (OpenStreetMap overlay)"),
        ("version", VERSION),
        ("built", BUILT),
        ("licence", "ODbL 1.0"),
        ("licence_url", "https://opendatacommons.org/licenses/odbl/1-0/"),
        ("attribution", "(c) OpenStreetMap contributors"),
        ("companion", "f1.db, which contains no OpenStreetMap data"),
        # A downloader holds this file and f1.db, not the repository, so the
        # command names where the script is and works on the two files as
        # they sit side by side. The script is standard library only.
        ("apply", "python3 geometry_overlay.py --apply --db f1.db "
                  "--geometry f1-geometry.db, with the script from "
                  "https://raw.githubusercontent.com/Alex-Farley/"
                  "formula-1-data/main/tools/geometry_overlay.py (in a "
                  "checkout: python3 tools/geometry_overlay.py --apply)"),
    ])
    geo.commit()
    geo.execute("VACUUM")
    geo.commit()
    geo.close()

    con.execute("DELETE FROM circuit_geometry")
    con.commit()
    return len(rows)


# In order, because the build is a sequence. The order is this list's, and the
# file defines the stages in the same order (tests/test_build_stages.py). A
# number is a stage's name in comments here and in verify.py, not a count: a
# stage added between two others takes a letter, and one retired leaves a gap,
# as 35 did when CR-12 split it into 37 to 48 and 99.
#
# A loader goes before 37. From there to 48 the stages link, count, check and
# rewrite what the loaders left, so rows arriving among them would miss a
# count, a source id or the source ceiling. 99 is last: it commits, moves the
# geometry out and runs the VACUUM, so a stage after it would write into a
# connection nothing commits.
STAGES = [
    _stage_00_open_the_database,
    _stage_01_meta_and_source_registry,
    _stage_02_drivers,
    _stage_03_drivers_from_f1db,
    _stage_04_constructors_engine_makers_and_personnel,
    _stage_05_seasons,
    _stage_06_circuits_and_layouts,
    _stage_07_cars,
    _stage_08_constructors_from_f1db,
    _stage_09_regulation_limits,
    _stage_10_chassis_and_engines,
    _stage_11_car_photographs,
    _stage_11b_circuit_articles_and_photographs,
    _stage_12_circuit_centrelines,
    _stage_13_withdraw_figures_at_a_sourced_limit,
    _stage_14_withdraw_figures_a_grid_shares,
    _stage_14b_season_entrants,
    _stage_14c_grands_prix,
    _stage_15_rules_technology_and_safety,
    _stage_16_season_entries_races_and_sessions,
    _stage_17_poles_and_fastest_laps,
    _stage_18_race_venues,
    _stage_19_race_layout_overrides,
    _stage_20_podiums_from_a_harvest_file,
    _stage_21_race_results,
    _stage_22_sprint_results,
    _stage_23_complete_the_rounds_with_a_result,
    _stage_24_qualifying,
    _stage_24b_practice_and_sprint_qualifying,
    _stage_25_championship_standings,
    _stage_26_pit_stops,
    _stage_27_notable_team_radio,
    _stage_28_race_dates_and_missing_fastest_laps,
    _stage_29_official_career_figures,
    _stage_30_career_totals_and_known_gaps,
    _stage_30b_dates_of_birth_and_death,
    _stage_31_records,
    _stage_32_chassis_by_constructor_and_season,
    _stage_33_chassis_by_driver_and_round,
    _stage_33b_chassis_by_car_article,
    _stage_34_race_layouts_and_circuit_outlines,
    _stage_36_driver_facts_from_f1db,
    _stage_36a_related_drivers,
    _stage_36b_race_photographs,
    _stage_36c_race_weather,
    _stage_36d_driver_portraits,
    _stage_37_link_entries_to_cars,
    _stage_38_file_late_disagreements,
    _stage_39_chassis_and_car_counts,
    _stage_40_circuit_event_and_constructor_counts,
    _stage_41_one_spelling_per_country_and_status,
    _stage_42_coverage_and_gap_counts,
    _stage_43_prose_figures,
    _stage_44_report_skipped_rounds,
    _stage_45_source_ids_and_declared_claims,
    _stage_46_released_ids,
    _stage_47_source_ceiling,
    _stage_48_checks_and_column_origins,
    _stage_48b_data_dictionary,
    _stage_99_finish,
]


def build():
    """Rebuild f1.db from schema.sql and the data modules, one stage at a time.

    STAGES is the build. Order matters throughout — a register has to exist
    before anything can reference it, and a harvest that fills a gap has to run
    after whatever might already have filled it — so the list is the schedule
    and not merely a collection.
    """
    b = _Build()
    for stage in STAGES:
        stage(b)
    return b.con


def report(con):
    cur = con.cursor()
    tables = [r[0] for r in cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    total = 0
    print(f"{'table':28} rows")
    print("-" * 36)
    for t in tables:
        n = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        total += n
        print(f"{t:28} {n:>5}")
    print("-" * 36)
    print(f"{'TOTAL':28} {total:>5}")
    views = [r[0] for r in cur.execute(
        "SELECT name FROM sqlite_master WHERE type='view' ORDER BY name")]
    print("\nviews:", ", ".join(views))


# The SQLite library that last wrote a database stamps its own version number
# into the file header, at bytes 96-99. Nothing reads it back, but it makes
# the artefact depend on which SQLite the builder happened to link: a copy
# built on a Mac against 3.51 and one built in CI against 3.45 differ in
# exactly those bytes and nothing else, and ci.yml compares the committed
# copy against a fresh build byte for byte. Pinned to the value every
# committed copy has carried, for the same reason BUILT is a constant - the
# database is a pure function of its sources, not of the machine.
SQLITE_HEADER_VERSION = 3045001


def harvest_covers_every_completed_race(cur, race_key, rows, what):
    """A hand-written harvest must have one row for every completed race it has
    reached, and no race twice.

    This replaced `applied != 1161`: a literal that had to be bumped by hand
    after every Grand Prix, in two places, or the build refused - and that
    caught a truncated file only by accident of its being the right number.
    The rule it was standing in for is the one stated here. A race after the
    harvest's last row is the week it has not caught up yet; that is what the
    vacancy fills in the F1DB loaders are for, and verify.py counts it.
    """
    seen = {}
    for h in rows:
        key = (int(h["year"]), int(h["round"]))
        seen[key] = seen.get(key, 0) + 1
    twice = sorted(k for k, n in seen.items() if n > 1)
    if twice:
        raise SystemExit(f"{what}: {len(twice)} race(s) appear twice, e.g. {twice[:3]}")
    if not seen:
        raise SystemExit(f"{what}: the harvest file is empty")
    last = max(seen)
    completed = {(y, r) for (y, r), rid in race_key.items()
                 if cur.execute("SELECT status FROM races WHERE id=?", (rid,)).fetchone()[0]
                 == "completed"}
    missing = sorted(k for k in completed if k <= last and k not in seen)
    if missing:
        raise SystemExit(f"{what}: no row for {len(missing)} completed race(s) before "
                         f"its last row {last}, e.g. {missing[:3]}")


def empty_columns_note():
    """meta.empty_columns: data/current.py EMPTY_COLUMNS as one string.

    One function, so verify.py builds the same string and compares it whole.
    """
    bad = [c for c, why in N.EMPTY_COLUMNS.items() if "; " in why or not why.strip()]
    if bad:
        raise SystemExit("EMPTY_COLUMNS: a reason is empty or contains '; ': "
                         + ", ".join(bad))
    return "; ".join(f"{c}: {why}" for c, why in sorted(N.EMPTY_COLUMNS.items()))


def coverage_note(cur):
    """What the database holds, read off the tables it describes.

    Prose only where nothing can drift; every figure is a count, including
    the fastest laps - 2021 Belgium has none, by declaration in known_gaps,
    and a note that said "of each" contradicted that two tables over.
    """
    def n(sql):
        return cur.execute(sql).fetchone()[0]
    lo, hi = cur.execute("SELECT MIN(year), MAX(year) FROM seasons").fetchone()
    completed = n("SELECT COUNT(*) FROM races WHERE status = 'completed'")
    classified = n("""SELECT COUNT(DISTINCT race_id) FROM race_entries
                      WHERE finish_position IS NOT NULL""")
    with_fl = n("""SELECT COUNT(DISTINCT race_id) FROM race_entries WHERE fastest_lap = 1""")
    with_pole = n("""SELECT COUNT(DISTINCT race_id) FROM race_entries WHERE pole = 1""")
    return (
        f"Held, {lo}-{hi}: {n('SELECT COUNT(*) FROM races'):,} championship races "
        f"({completed:,} run), with the winner of every run race, a pole for {with_pole:,} "
        f"and a fastest lap for {with_fl:,} of them; the full classification of "
        f"{classified:,} races in {n('SELECT COUNT(*) FROM race_entries'):,} race entries; "
        f"{n('SELECT COUNT(*) FROM qualifying'):,} qualifying rows; "
        f"{n('SELECT COUNT(*) FROM practice'):,} practice rows and "
        f"{n('SELECT COUNT(*) FROM sprint_qualifying'):,} sprint qualifying rows (each driver's best lap, not lap timing); "
        f"{n('SELECT COUNT(*) FROM standings'):,} championship standings rows after every round; "
        f"{n('SELECT COUNT(*) FROM sprint_results'):,} sprint classifications; "
        f"{n('SELECT COUNT(*) FROM pit_stops'):,} pit stops (lap, order and time in the pit lane); "
        f"{n('SELECT COUNT(DISTINCT driver_id) FROM race_entries'):,} drivers who entered a race and "
        f"{n('SELECT COUNT(*) FROM drivers WHERE practice_only = 1'):,} who drove only in practice, "
        f"{n('SELECT COUNT(*) FROM constructors'):,} constructors, "
        f"{n('SELECT COUNT(*) FROM chassis'):,} chassis, "
        f"{n('SELECT COUNT(*) FROM circuits'):,} circuits; the circuit of every race; "
        f"constructor lineage, engine formulae, regulation changes, points systems. "
        f"Not held: lap times, stints, race timing and race control messages - no source "
        f"publishes them under a licence that permits passing them on, see known_gaps. "
        f"Chassis specifications are thin for the modern era because teams do not "
        f"publish them. Every disagreement between sources is in discrepancies."
    )


# An entry counts as a start unless the source's result says it never did.
STARTED = ("COALESCE(e.position_text, '') NOT IN ('DNQ', 'DNPQ', 'DNS', 'DNP', 'EX')")
# The floor under the career win, pole, podium and fastest-lap rates (WK-09;
# the pole conversions take the list's own 5 and 10 poles): a driver or
# constructor with fewer starts - or entries, for a pole rate - is not ranked, because
# below it a handful of races decides the figure. It is the floor Wikipedia's
# List of Formula One driver records puts under its career percentage tables,
# so a figure here can be checked against the list's.
RATE_FLOOR = 15

STARTED_RULE = ("An entry counts as a start unless its result is DNQ, DNPQ, DNS, DNP "
                "or EX - did not qualify, pre-qualify, start or practise, or excluded "
                "before the start - so a pit-lane start counts and so does a "
                "retirement on the first lap.")


def _age(born, on):
    """Whole years and remaining days between two ISO dates, by the calendar."""
    b, d = date.fromisoformat(born), date.fromisoformat(on)
    years = d.year - b.year - ((d.month, d.day) < (b.month, b.day))
    try:
        anniversary = b.replace(year=b.year + years)
    except ValueError:            # born on 29 February
        anniversary = b.replace(year=b.year + years, day=28)
    return years, (d - anniversary).days


def _age_text(born, on):
    y, d = _age(born, on)
    return f"{y} years, {d} day{'s' if d != 1 else ''}"


def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _num(x):
    """A figure for display: 860.0 -> '860', 71.5 -> '71.5', 25.579 -> '25.579'."""
    if isinstance(x, float) and x.is_integer():
        x = int(x)
    return f"{x:,}" if isinstance(x, int) else f"{x:g}"


def _leaders(rows, biggest=True):
    """Every row sharing the best value; rows are (value, ...) tuples."""
    if not rows:
        return []
    best = max(r[0] for r in rows) if biggest else min(r[0] for r in rows)
    return [r for r in rows if r[0] == best]


def _through_ties(after, limit):
    """The first `limit` rows, and on through every row level with the last
    one kept (its figure, r[0]), so a figure shared at the limit is not
    shown as one holder's (WK-21)."""
    rest = after[:limit]
    if rest:
        rest += [r for r in after[limit:] if r[0] == rest[-1][0]]
    return rest


# A record's page lists the first ten places of its ranking (PD-61), and every
# row level with the tenth. A tie that would carry the list past RANKED_MOST is
# left off whole instead - never cut inside, which would pick by name - unless
# it is the only one there is.
RANKED = 10
RANKED_MOST = 20


def _ranked(rows):
    """The rows of `rows`, best first, that a record's ranking keeps."""
    kept = _through_ties(rows, RANKED)
    if len(kept) > RANKED_MOST:
        kept = [r for r in kept if r[0] != kept[-1][0]] or kept
    return kept


def _rest(rows, leaders, limit=3):
    """The rows after the leaders, for the detail's 'Next:'."""
    return _through_ties([r for r in rows if r not in leaders], limit)


def _also(rows, leaders, name_index, limit=3):
    """'Next: X on 91, Y on 71' - the rows after the leaders, for the detail,
    cut as _through_ties cuts them."""
    seen = {r[name_index] for r in leaders}
    after = [r for r in rows if r[name_index] not in seen]
    return ", ".join(f"{r[name_index]} on {_num(r[0])}" for r in _through_ties(after, limit))


# The family /records shows each record under, and the few it leads with
# (WK-08). The maintainer's ruling of 2026-09-24 takes every table the two
# Wikipedia records lists hold that the race records can derive - about 150
# more - and asks that the page grow more focused rather than longer: the
# headline records first, the rest in families, with the grouping in the data
# so the page is built from it and not from a hand list.
#
# A family is the statistic a record is a form of, so the batches still to
# come have somewhere to go: a win rate, a season's wins and the most wins at
# one Grand Prix are all Wins. Who holds it is `category`, and is not a family.
# The page shows the families in the order their first record is derived.
#
# Every derived key is in exactly one family. record_families() refuses a
# record in none, a key here that nothing derives, a key in two, and a
# headline that is not a derived record: a record with no family would fall
# off the page, which is built from this column.
RECORD_FAMILIES = {
    "Championships": (
        "most-drivers-titles", "posthumous-champion", "most-constructors-titles",
        "most-consecutive-constructors-titles", "closest-championship-margin",
        "most-wins-without-a-title", "most-consecutive-drivers-titles",
        "most-drivers-titles-with-one-constructor", "most-drivers-titles-by-constructor",
        "fewest-seasons-before-first-title", "most-seasons-before-first-title",
        "largest-gap-between-drivers-titles", "largest-gap-between-constructors-titles",
        "most-races-as-championship-leader", "most-consecutive-races-as-championship-leader",
    ),
    "Wins": (
        "most-wins", "highest-win-rate", "most-wins-in-a-season", "most-consecutive-wins",
        "most-entries-before-first-win", "most-constructor-wins",
        "most-constructor-wins-in-a-season", "highest-season-win-share-constructor",
        "most-races-without-a-win-constructor", "won-on-debut-constructor",
        "lowest-grid-position-for-a-winner", "most-wins-with-one-constructor",
        "highest-season-win-share-driver", "most-entries-without-a-win",
        "most-wins-at-one-grand-prix", "most-wins-from-pole", "most-pole-win-fastest-lap",
        "most-one-two-finishes", "most-consecutive-constructor-wins",
        "most-one-two-finishes-in-a-season", "most-consecutive-one-two-finishes",
        "most-consecutive-wins-at-one-grand-prix", "most-seasons-with-a-win",
        "most-consecutive-seasons-with-a-win", "most-constructor-seasons-with-a-win",
        "most-consecutive-constructor-seasons-with-a-win",
        "highest-pole-conversion", "highest-constructor-win-rate",
        "highest-pole-conversion-constructor", "most-consecutive-wins-from-season-start",
        "most-wins-in-first-season", "won-on-debut-driver",
        "most-races-before-first-win-constructor", "most-constructors-with-a-win",
        "most-circuits-with-a-win", "most-one-two-finishes-as-team-mates",
        "most-one-two-finishes-from-the-front-row-as-team-mates",
    ),
    "Pole positions": (
        "most-poles", "closest-pole-margin", "most-poles-in-a-season", "most-consecutive-poles",
        "most-constructor-poles", "most-constructor-poles-in-a-season",
        "most-consecutive-constructor-poles", "most-poles-at-one-grand-prix",
        "most-consecutive-poles-at-one-grand-prix", "most-seasons-with-a-pole",
        "most-consecutive-seasons-with-a-pole", "most-constructor-seasons-with-a-pole",
        "most-consecutive-constructor-seasons-with-a-pole",
        "highest-pole-rate", "highest-season-pole-share-driver",
        "highest-constructor-pole-rate", "highest-season-pole-share-constructor",
        "most-entries-before-first-pole", "most-entries-without-a-pole",
        "most-races-without-a-pole-constructor",
        "most-front-row-lockouts", "most-qualifying-one-twos",
        "most-constructors-with-a-pole", "most-circuits-with-a-pole",
        "most-front-rows-as-team-mates",
    ),
    "Podiums": (
        "most-podiums", "most-podiums-in-a-season", "most-consecutive-podiums",
        "most-podiums-without-a-win", "most-constructor-podiums",
        "most-consecutive-constructor-podiums", "most-seasons-with-a-podium",
        "most-consecutive-seasons-with-a-podium", "most-constructor-seasons-with-a-podium",
        "most-consecutive-constructor-seasons-with-a-podium",
        "highest-podium-rate", "highest-season-podium-share-driver",
        "most-entries-before-first-podium", "most-entries-without-a-podium",
        "most-races-without-a-podium-constructor",
        "most-constructor-podiums-in-a-season", "most-constructor-podiums-without-a-win",
        "most-constructors-with-a-podium", "most-circuits-with-a-podium",
    ),
    "Fastest laps": (
        "most-fastest-laps", "most-fastest-laps-in-a-season", "most-consecutive-fastest-laps",
        "most-fastest-laps-at-one-grand-prix", "most-seasons-with-a-fastest-lap",
        "most-consecutive-seasons-with-a-fastest-lap",
        "most-constructor-seasons-with-a-fastest-lap",
        "most-consecutive-constructor-seasons-with-a-fastest-lap",
        "highest-fastest-lap-rate", "highest-season-fastest-lap-share-driver",
        "highest-season-fastest-lap-share-constructor",
        "most-entries-before-first-fastest-lap", "most-entries-without-a-fastest-lap",
        "most-constructor-fastest-laps", "most-constructor-fastest-laps-in-a-season",
        "most-consecutive-constructor-fastest-laps",
    ),
    "Entries and starts": ("most-race-entries", "most-consecutive-starts",
                           "longest-career-span", "most-races-as-team-mates"),
    "Age": (
        "youngest-winner", "oldest-winner", "youngest-starter", "oldest-starter",
        "youngest-polesitter", "oldest-polesitter", "youngest-podium", "oldest-podium",
        "youngest-fastest-lap", "oldest-fastest-lap", "youngest-points-scorer",
        "oldest-points-scorer",
    ),
    "Points": ("most-constructor-points-in-a-season", "most-driver-points-in-a-season",
               "most-entries-before-first-points", "most-entries-without-points",
               "most-career-points", "most-points-finishes",
               "most-consecutive-points-finishes", "most-points-without-a-win"),
    "Races and circuits": ("longest-circuit", "fewest-classified-finishers", "fewest-starters",
                           "most-positions-gained-in-a-race"),
    "Sprints": ("most-sprint-wins", "most-sprint-podiums", "most-sprint-points",
                "most-sprint-poles"),
}

# The records /records leads with: the career totals a reader comes for, the
# two titles counts, and the season, run and age records the sport quotes
# most. A short table on purpose - verify.py holds it to fifteen - because
# the ruling asked for a page that leads, not one that lists.
RECORD_HEADLINES = (
    "most-drivers-titles", "most-wins", "most-poles", "most-podiums", "most-fastest-laps",
    "most-race-entries", "most-wins-in-a-season", "most-consecutive-wins",
    "youngest-winner", "oldest-winner", "most-constructors-titles", "most-constructor-wins",
)


def record_families(derived):
    """{key: family} for every derived record key, or SystemExit naming what
    RECORD_FAMILIES or RECORD_HEADLINES leaves undeclared or declares twice."""
    family_of, twice = {}, []
    for family, keys in RECORD_FAMILIES.items():
        for key in keys:
            if key in family_of:
                twice.append(f"{key} ({family_of[key]}, {family})")
            family_of.setdefault(key, family)
    unfiled = [k for k in derived if k not in family_of]
    stray = sorted(set(family_of) - set(derived))
    loose = sorted(set(RECORD_HEADLINES) - set(derived))
    for what, keys in (("in no family", unfiled), ("in two families", twice),
                       ("in a family but not derived", stray),
                       ("a headline but not derived", loose)):
        if keys:
            raise SystemExit(f"records: {what} (RECORD_FAMILIES, RECORD_HEADLINES): "
                             + ", ".join(keys))
    return family_of


def derive_records(cur, leave_out=frozenset()):
    """The rows of `records`, each one a query over the tables the site's
    leaderboards read, so the two cannot disagree.

    Every record here is one SQL query, or a short walk over one, with a stable
    `key`. The rule for each is in its `detail`, including what was excluded
    and why, so a reader can dispute the definition rather than the arithmetic.
    A tie holds every holder; one is never picked. What the database CANNOT
    derive - the youngest champion needs the clinching round - is not here,
    and is declared in known_gaps rather than typed in from memory; so is
    what it could and does not yet, the closest finish from the race times
    race_entries holds since AF-157.

    `leave_out` names records not to derive, for a database that does not
    hold what their definitions read: tools/facts_export.py runs these on
    the facts artefact, which has no circuit_layouts. A key named here that
    no guard below skips is refused, rather than derived anyway.

    Each dict's "ranking" is what `record_rankings` holds for the record: the
    leading places of the rows the record is read off (rank(), below). A
    record of consecutive races or titles keeps only its longest run, so its
    list is walked again for every run (rank_runs(), rank_title_runs()), and
    verify.py holds each list's first place to the record.

    Returns the rows in the order they are numbered, as dicts."""
    guarded = {"longest-circuit"}
    if set(leave_out) - guarded:
        raise SystemExit("derive_records: cannot leave out "
                         + ", ".join(sorted(set(leave_out) - guarded)))
    q = lambda sql, *a: cur.execute(sql, a).fetchall()   # noqa: E731
    out = []

    def add(key, category, record, holders, table, value_num, unit, value, detail):
        # holders: [(name, id)], every holder of a tie, never one picked. A
        # holder who ties with themself - the same figure in two seasons - is
        # one holder, named once; the detail says which seasons.
        seen = set()
        holders = [h for h in holders if not (h[1] in seen or seen.add(h[1]))]
        names = ", ".join(h[0] for h in holders)
        out.append(dict(key=key, category=category, record=record, holder=names,
                        holder_table=table,
                        holder_id=str(holders[0][1]) if len(holders) == 1 else None,
                        value_num=value_num, unit=unit, value=value, detail=detail))

    rankings = {}

    def rank(key, rows, note=None, figure=None, biggest=True):
        """`key`'s ranking, from every row it could be read off, best
        first: (value, name, id, ...) tuples, whose id is None or a tuple
        where the place is a pair's and not one holder's. `figure(row)` is the
        value for display and `note(row)` what it was taken over - a season, a
        race, a run's two ends. Level rows share a position, and the next one
        counts them: 1, 2, 2, 4."""
        figures = [r[0] for r in rows]
        if key in rankings or figures != sorted(figures, reverse=biggest):
            raise SystemExit(f"records: {key} is ranked twice, or its rows are not in order")
        places, position = [], 0
        for i, r in enumerate(_ranked(rows), 1):
            if not places or r[0] != places[-1]["value_num"]:
                position = i
            places.append(dict(position=position, holder=r[1],
                               holder_id=None if isinstance(r[2], tuple) else str(r[2]),
                               value=figure(r) if figure else _num(r[0]), value_num=r[0],
                               note=note(r) if note else None))
        rankings[key] = places

    def members(key, rows):
        """The ranking of a record that counts its holders - the drivers who
        won on debut - and ranks none of them: each (name, id, note), with no
        position and no figure."""
        rankings[key] = [dict(position=None, holder=name, holder_id=str(i), value=None,
                              value_num=None, note=note) for name, i, note in rows]

    def years(a, b):
        return str(a) if a == b else f"{a}-{b}"

    # The seasons a count of completed races spans: from the completed races,
    # not the seasons table, which holds the next season before a race of it
    # is run and so named one that had none (WK-27).
    lo, hi = q("SELECT MIN(year), MAX(year) FROM races WHERE status = 'completed'")[0]
    completed = q("SELECT COUNT(*) FROM races WHERE status = 'completed'")[0][0]
    decided = q("SELECT COUNT(*) FROM seasons WHERE drivers_champion IS NOT NULL")[0][0]
    race_name = lambda year, name: f"{year} {name}"                       # noqa: E731
    # A season whose tables are final. Having a champion is not that: a title
    # can be decided with rounds to run (LV-15), and a share of the races run
    # so far or a margin not yet final is no record.
    SEASON_OVER = ("s.drivers_champion IS NOT NULL AND NOT EXISTS "
                   "(SELECT 1 FROM races o WHERE o.year = s.year "
                   "AND o.status <> 'completed')")

    def tie_value(lead, single, part, figure=None, joiner=", "):
        """A record's value from its leading rows, each (figure, name, id, ...):
        `single(row)` when one row leads; when one holder leads in several -
        two seasons, two Grands Prix - the figure and every `part(row)`, because
        add() names that holder once and holds its id; '<figure> each' only
        when two or more holders share it."""
        figure = figure or _num(lead[0][0])
        if len(lead) == 1:
            return single(lead[0])
        if len({r[2] for r in lead}) == 1:
            return f"{figure}{joiner}" + " and ".join(part(r) for r in lead)
        return f"{figure} each"

    # ------------------------------------------------------------ drivers
    rows = q("""SELECT COUNT(*) n, d.full_name, d.id,
                       GROUP_CONCAT(s.year, ', ') yrs
                  FROM seasons s JOIN drivers d ON d.id = s.drivers_champion
                 GROUP BY d.id ORDER BY n DESC, d.full_name""")
    lead = _leaders(rows)
    rank("most-drivers-titles", rows, lambda r: r[3])
    add("most-drivers-titles", "drivers", "Most drivers' championships",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "titles",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        f"seasons.drivers_champion counted per driver over the {decided} decided "
        f"championships, {lo}-{q('SELECT MAX(year) FROM seasons WHERE drivers_champion IS NOT NULL')[0][0]}. "
        + "; ".join(f"{r[1]}: {r[3]}" for r in lead)
        + (f". Next: {_also(rows, lead, 1)}." if _also(rows, lead, 1) else "."))

    for key, col, record, unit, rule in (
        ("most-wins", "wins", "Most Grand Prix wins", "wins",
         "drivers.wins, which the build counts as the driver's race_entries rows with "
         "finish_position = 1, so a shared drive counts for both drivers"),
        ("most-poles", "poles", "Most pole positions", "poles",
         "drivers.poles, the count of race_entries rows with pole = 1: the driver the "
         "season record credits with pole, not always the car at grid 1"),
        ("most-podiums", "podiums", "Most podium finishes", "podiums",
         "drivers.podiums, the count of distinct races in which the driver was "
         "classified first, second or third"),
        ("most-fastest-laps", "fastest_laps", "Most fastest laps", "fastest laps",
         "drivers.fastest_laps, the count of race_entries rows with fastest_lap = 1; "
         "a fastest lap shared between drivers counts for each of them"),
    ):
        rows = q(f"SELECT {col}, full_name, id FROM drivers WHERE {col} IS NOT NULL "
                 f"ORDER BY {col} DESC, full_name")
        lead = _leaders(rows)
        rank(key, rows)
        add(key, "drivers", record, [(r[1], r[2]) for r in lead], "drivers",
            lead[0][0], unit, _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
            f"{rule}. verify.py holds the column equal to the race records for every "
            f"driver. Next: {_also(rows, lead, 1)}.")

    rows = q("""SELECT COUNT(*) n, d.full_name, d.id
                  FROM race_entries e JOIN drivers d ON d.id = e.driver_id
                 GROUP BY d.id ORDER BY n DESC, d.full_name""")
    lead = _leaders(rows)
    rank("most-race-entries", rows)
    add("most-race-entries", "drivers", "Most championship race entries",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "entries",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "One row per driver per championship race in race_entries, including entries "
        "that did not qualify, pre-qualify or start. Entries, not starts: drivers.starts "
        "is held only where formula1.com published it and is not derived here. "
        f"Next: {_also(rows, lead, 1)}.")

    rows = q(f"""SELECT ROUND(100.0 * d.wins / SUM({STARTED}), 2) pct, d.full_name, d.id,
                        d.wins, SUM({STARTED}) n
                   FROM race_entries e JOIN drivers d ON d.id = e.driver_id
                  GROUP BY d.id HAVING n >= ? ORDER BY pct DESC, d.full_name""", RATE_FLOOR)
    lead = _leaders(rows)
    rank("highest-win-rate", rows, lambda r: f"{r[3]} of {r[4]}", lambda r: f"{r[0]:.2f}%")
    add("highest-win-rate", "drivers", "Highest win rate", [(r[1], r[2]) for r in lead],
        "drivers", lead[0][0], "per cent",
        f"{lead[0][0]:.2f}% ({_num(lead[0][3])} wins from {_num(lead[0][4])} starts)",
        f"drivers.wins over the driver's starts, for drivers with at least {RATE_FLOOR} "
        f"starts. {STARTED_RULE} The floor is a choice, stated so it can be argued with: "
        f"below it a handful of races decides the figure, and {RATE_FLOOR} starts is the "
        f"floor Wikipedia's List of Formula One driver records uses, so the two can be "
        f"compared. Next: {_also(rows, lead, 1)}.")

    races_in = dict(q("SELECT year, COUNT(*) FROM races WHERE status = 'completed' GROUP BY year"))
    rows = q("""SELECT COUNT(*) n, d.full_name, d.id, r.year
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN drivers d ON d.id = e.driver_id
                 WHERE e.finish_position = 1
                 GROUP BY r.year, d.id ORDER BY n DESC, r.year, d.full_name""")
    lead = _leaders(rows)
    add("most-wins-in-a-season", "drivers", "Most wins in a season",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "wins",
        tie_value(lead, lambda r: f"{_num(r[0])} of the {races_in[r[3]]} races in {r[3]}",
                  lambda r: str(r[3]), joiner=", in "),
        "race_entries rows with finish_position = 1 per driver per season. "
        + "; ".join(f"{r[1]}, {r[3]}: {r[0]} of {races_in[r[3]]}" for r in lead)
        + ". Next: " + ", ".join(f"{r[1]} {r[0]} ({r[3]})" for r in _rest(rows, lead)) + ".")

    # A season's figure is set beside the races there were to take it from: all
    # of its races, or the ones run so far while it is still being run.
    running = {y for (y,) in q("SELECT DISTINCT year FROM races WHERE status <> 'completed'")}

    def of_season(r, word="of"):
        return (f"{word} the {_plural(races_in[r[3]], 'race')}"
                + (" run so far" if r[3] in running else "") + f" in {r[3]}")

    share = lambda r: f"{r[0]:.2f}%"                                      # noqa: E731

    rank("most-wins-in-a-season", rows, of_season)

    # Consecutive records walk every completed race in date order.
    run_order = q("""SELECT id, year, name_used FROM races WHERE status = 'completed'
                     ORDER BY date_iso, year, round""")

    def streak(where, who="e.driver_id"):
        """The longest run of consecutive completed races in which `who` has an
        entry meeting `where`, and every holder of a run that long, as
        [(id, (year, race), (year, race))]. A run carries over a winter and ends
        at the first race in which `who` does not meet it, entered or not."""
        hit = {}
        for rid, k in q(f"""SELECT e.race_id, {who} FROM race_entries e
                            WHERE {where} AND {who} IS NOT NULL"""):
            hit.setdefault(rid, set()).add(k)
        runs, best, holders = {}, 0, []
        for rid, year, name in run_order:
            now = hit.get(rid, set())
            for k in list(runs):
                if k not in now:
                    del runs[k]
            for k in sorted(now):
                n, start = runs.get(k, (0, (year, name)))
                runs[k] = (n + 1, start)
                if n + 1 > best:
                    best, holders = n + 1, []
                # One entry per holder: a second record-length run by the
                # same holder would otherwise list the name twice.
                if n + 1 == best and all(h[0] != k for h in holders):
                    holders.append((k, start, (year, name)))
        return best, holders

    names = dict(q("SELECT id, full_name FROM drivers"))
    team_names = dict(q("SELECT id, name FROM constructors"))

    def rank_runs(key, where, who="e.driver_id"):
        """The ranking of a streak() record: every run of consecutive
        completed races, a holder's second-longest as well as the longest,
        level runs in the order they began. streak() keeps the record's
        holders alone."""
        hit = {}
        for rid, k in q(f"""SELECT e.race_id, {who} FROM race_entries e
                            WHERE {where} AND {who} IS NOT NULL"""):
            hit.setdefault(rid, set()).add(k)
        label = names if who == "e.driver_id" else team_names
        going, runs = {}, []
        for i, (rid, *race) in enumerate([*run_order, (None, None, None)]):
            now = hit.get(rid, set())
            for k in [k for k in going if k not in now]:
                start, first, latest = going.pop(k)
                runs.append((i - start, label[k], k, start,
                             f"{race_name(*first)} to {race_name(*latest)}"
                             + (" (ongoing)" if rid is None else "")))
            for k in now:
                start, first, _ = going.get(k, (i, race, None))
                going[k] = (start, first, race)
        rank(key, sorted(runs, key=lambda r: (-r[0], r[3], r[1])), lambda r: r[4])

    best, holders = streak("e.finish_position = 1")
    rank_runs("most-consecutive-wins", "e.finish_position = 1")
    add("most-consecutive-wins", "drivers", "Most consecutive wins",
        [(names[h[0]], h[0]) for h in holders], "drivers", best, "wins",
        (f"{best}, {race_name(*holders[0][1])} to {race_name(*holders[0][2])}"
         if len(holders) == 1 else f"{best} each"),
        "Every completed championship race in date order (races.date_iso, then round), "
        "the Indianapolis 500 of 1950-60 included. A streak carries over a winter and "
        "ends at the first race the driver did not win, whether or not they entered it. "
        + "; ".join(f"{names[h[0]]}: {race_name(*h[1])} to {race_name(*h[2])}" for h in holders)
        + ".")

    rows = q("""WITH first_win AS (
                  SELECT e.driver_id, MIN(r.date_iso) d
                    FROM race_entries e JOIN races r ON r.id = e.race_id
                   WHERE e.finish_position = 1 GROUP BY e.driver_id)
                SELECT (SELECT COUNT(*) FROM race_entries e2 JOIN races r2 ON r2.id = e2.race_id
                         WHERE e2.driver_id = f.driver_id AND r2.date_iso < f.d) n,
                       d.full_name, d.id, r.year, r.name_used
                  FROM first_win f JOIN drivers d ON d.id = f.driver_id
                  JOIN races r ON r.date_iso = f.d
                  JOIN race_entries w ON w.race_id = r.id AND w.driver_id = f.driver_id
                                     AND w.finish_position = 1
                 ORDER BY n DESC, d.full_name""")
    lead = _leaders(rows)
    rank("most-entries-before-first-win", rows, lambda r: f"before the {race_name(r[3], r[4])}")
    add("most-entries-before-first-win", "drivers", "Most race entries before a first win",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "entries",
        (f"{_num(lead[0][0])}, before the {race_name(lead[0][3], lead[0][4])}"
         if len(lead) == 1 else f"{_num(lead[0][0])} each"),
        "For every driver with a win: the race_entries rows dated before the driver's "
        "first finish_position = 1, failures to qualify or start included. "
        f"Next: {_also(rows, lead, 1)}.")

    def by_age(key, record, where, biggest, verb, note=""):
        rows = q(f"""SELECT CAST(julianday(r.date_iso) - julianday(d.born) AS INTEGER) days,
                            d.full_name, d.id, r.year, r.name_used, d.born, r.date_iso
                       FROM race_entries e JOIN races r ON r.id = e.race_id
                       JOIN drivers d ON d.id = e.driver_id
                      WHERE {where} AND d.born IS NOT NULL AND r.date_iso IS NOT NULL
                      ORDER BY days {'DESC' if biggest else 'ASC'}, d.full_name""")
        # A driver's best alone: every later win of the youngest winner's is
        # by a driver older than he then was, and is not another place.
        placed = set()
        rank(key, [r for r in rows if not (r[2] in placed or placed.add(r[2]))],
             lambda r: race_name(r[3], r[4]), lambda r: _age_text(r[5], r[6]), biggest)
        lead = _leaders(rows, biggest)
        excluded = q(f"""SELECT COUNT(DISTINCT e.driver_id) FROM race_entries e
                          JOIN drivers d ON d.id = e.driver_id
                         WHERE {where} AND d.born IS NULL""")[0][0]
        add(key, "drivers", record, [(r[1], r[2]) for r in lead], "drivers",
            lead[0][0], "days",
            (f"{_age_text(lead[0][5], lead[0][6])}, {race_name(lead[0][3], lead[0][4])}"
             if len(lead) == 1 else f"{_num(lead[0][0])} days each"),
            f"drivers.born against races.date_iso for every entry that {verb}. "
            + (STARTED_RULE + " " if where == STARTED else "") + note
            + f"value_num is the age in days. {_plural(excluded, 'such driver')} "
              f"{'has' if excluded == 1 else 'have'} no birth date held and cannot be placed. "
            + "; ".join(f"{r[1]}: born {r[5]}, {verb} {r[6]}" for r in lead) + ".")

    for key, record, where, biggest, verb in (
        ("youngest-winner", "Youngest race winner", "e.finish_position = 1", False, "won"),
        ("oldest-winner", "Oldest race winner", "e.finish_position = 1", True, "won"),
        ("youngest-starter", "Youngest driver to start a race", STARTED, False, "started"),
        ("oldest-starter", "Oldest driver to start a race", STARTED, True, "started"),
    ):
        by_age(key, record, where, biggest, verb)

    rows = q("""SELECT s.year, d.full_name, d.id, d.died,
                       (SELECT MAX(date_iso) FROM races r
                         WHERE r.year = s.year AND r.status = 'completed') last_race
                  FROM seasons s JOIN drivers d ON d.id = s.drivers_champion
                 WHERE d.died IS NOT NULL
                   AND d.died < (SELECT MAX(date_iso) FROM races r
                                  WHERE r.year = s.year AND r.status = 'completed')
                 ORDER BY s.year""")
    members("posthumous-champion", [(r[1], r[2], f"{r[0]}, died {r[3]}") for r in rows])
    add("posthumous-champion", "drivers",
        "Champion crowned posthumously" + ("s" if len(rows) > 1 else ""),
        [(r[1], r[2]) for r in rows], "drivers", len(rows), "champions",
        f"{len(rows)} ({', '.join(str(r[0]) for r in rows)})",
        "seasons.drivers_champion whose drivers.died falls before the date of the last "
        f"completed race of the title season. {len(rows)} in {decided} championships: "
        + "; ".join(f"{r[1]} died {r[3]}, the {r[0]} season ended {r[4]}" for r in rows) + ".")

    # ------------------------------------------------------- constructors
    rows = q("""SELECT COUNT(*) n, c.name, c.id, GROUP_CONCAT(s.year, ', ') yrs
                  FROM seasons s JOIN constructors c ON c.id = s.constructors_champion
                 GROUP BY c.id ORDER BY n DESC, c.name""")
    lead = _leaders(rows)
    first_cc = q("SELECT MIN(year) FROM seasons WHERE constructors_champion IS NOT NULL")[0][0]
    rank("most-constructors-titles", rows, lambda r: r[3])
    add("most-constructors-titles", "constructors", "Most constructors' championships",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "titles",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        f"seasons.constructors_champion counted per constructor since the title began "
        f"in {first_cc}. " + "; ".join(f"{r[1]}: {r[3]}" for r in lead)
        + f". Next: {_also(rows, lead, 1)}.")

    def rank_title_runs(key, col, label):
        """Every run of titles in consecutive seasons, level runs in the
        order they began."""
        runs = []
        for year, k in q(f"SELECT year, {col} FROM seasons WHERE {col} IS NOT NULL ORDER BY year"):
            if runs and runs[-1][0] == k and runs[-1][2] == year - 1:
                runs[-1][2] = year
            else:
                runs.append([k, year, year])
        rank(key, sorted(((b - a + 1, label[k], k, a, b) for k, a, b in runs),
                         key=lambda r: (-r[0], r[3])), lambda r: years(r[3], r[4]))

    rank_title_runs("most-consecutive-constructors-titles", "constructors_champion", team_names)
    run, best, holders = None, 0, []
    for year, cid, name in q("""SELECT s.year, c.id, c.name FROM seasons s
                                JOIN constructors c ON c.id = s.constructors_champion
                                ORDER BY s.year"""):
        if run and run[0] == cid and run[2] == year - 1:
            run = (cid, run[1], year, name)
        else:
            run = (cid, year, year, name)
        n = run[2] - run[1] + 1
        # A run is appended the year it reaches the record length, and the
        # list is emptied the year any run passes it, so a run appears once.
        if n > best:
            best, holders = n, []
        if n == best and all(h[0] != cid for h in holders):
            holders.append(run)
    add("most-consecutive-constructors-titles", "constructors",
        "Most consecutive constructors' championships",
        [(h[3], h[0]) for h in holders], "constructors", best, "titles",
        (f"{best}, {holders[0][1]}-{holders[0][2]}" if len(holders) == 1 else f"{best} each"),
        "seasons.constructors_champion in year order; a run is unbroken while the same "
        "constructor id wins in consecutive seasons. "
        + "; ".join(f"{h[3]}: {h[1]}-{h[2]}" for h in holders) + ".")

    rows = q("SELECT wins, name, id FROM constructors WHERE wins IS NOT NULL ORDER BY wins DESC, name")
    lead = _leaders(rows)
    rank("most-constructor-wins", rows)
    add("most-constructor-wins", "constructors", "Most Grand Prix wins by a constructor",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "wins",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "constructors.wins: distinct races with a finish_position = 1 entry under the "
        "constructor name raced under. Lineage is not merged, so a team's wins under an "
        f"earlier name stay with that name. Next: {_also(rows, lead, 1)}.")

    rows = q("""SELECT COUNT(DISTINCT e.race_id) n, c.name, c.id, r.year
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN constructors c ON c.id = e.constructor_id
                 WHERE e.finish_position = 1
                 GROUP BY r.year, c.id ORDER BY n DESC, r.year, c.name""")
    lead = _leaders(rows)
    rank("most-constructor-wins-in-a-season", rows, of_season)
    add("most-constructor-wins-in-a-season", "constructors", "Most wins in a season by a constructor",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "wins",
        tie_value(lead, lambda r: f"{_num(r[0])} of the {races_in[r[3]]} races in {r[3]}",
                  lambda r: str(r[3]), joiner=", in "),
        "Distinct races with a finish_position = 1 entry per constructor per season, so a "
        "one-two counts once. "
        + "; ".join(f"{r[1]}, {r[3]}: {r[0]} of {races_in[r[3]]}" for r in lead)
        + ". Next: " + ", ".join(f"{r[1]} {r[0]} ({r[3]})" for r in _rest(rows, lead)) + ".")

    rows = q(f"""SELECT ROUND(100.0 * COUNT(DISTINCT e.race_id) /
                             (SELECT COUNT(*) FROM races x WHERE x.year = r.year
                                 AND x.status = 'completed'), 2) pct,
                       c.name, c.id, r.year, COUNT(DISTINCT e.race_id) w
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN constructors c ON c.id = e.constructor_id
                  JOIN seasons s ON s.year = r.year
                 WHERE e.finish_position = 1 AND {SEASON_OVER}
                 GROUP BY r.year, c.id ORDER BY pct DESC, r.year, c.name""")
    lead = _leaders(rows)
    share_of = lambda r: f"{r[4]} of {races_in[r[3]]}, {r[3]}"            # noqa: E731
    rank("highest-season-win-share-constructor", rows, share_of, share)
    add("highest-season-win-share-constructor", "constructors",
        "Highest share of a season's races won by a constructor",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "per cent",
        tie_value(lead, lambda r: f"{r[0]:.2f}% ({r[4]} of {races_in[r[3]]}, {r[3]})",
                  lambda r: str(r[3]), figure=f"{lead[0][0]:.2f}%", joiner=", in "),
        "Distinct races won by the constructor over the completed races of the season, "
        "the Indianapolis 500 of 1950-60 counted as a race; seasons still in progress are "
        "excluded. Next: "
        + ", ".join(f"{r[1]} {r[0]:.2f}% ({r[4]} of {races_in[r[3]]}, {r[3]})"
                    for r in _rest(rows, lead)) + ".")

    rows = q("""SELECT MAX(points) pts, entity, constructor_id, year FROM v_standings_final
                 WHERE table_type = 'constructors' AND points IS NOT NULL
                 GROUP BY year, constructor_id ORDER BY pts DESC, year""")
    lead = _leaders(rows)
    rank("most-constructor-points-in-a-season", rows, lambda r: str(r[3]))
    add("most-constructor-points-in-a-season", "constructors",
        "Most points in a season by a constructor",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "points",
        tie_value(lead, lambda r: f"{_num(r[0])}, {r[3]}", lambda r: str(r[3])),
        "The final constructors' table of every season (v_standings_final). Points systems "
        "differ across the years, so this is the nominal figure the official table "
        "shows, not a like-for-like measure. Next: "
        + ", ".join(f"{r[1]} {_num(r[0])} ({r[3]})" for r in _rest(rows, lead)) + ".")

    rows = q("""SELECT COUNT(DISTINCT e.race_id) n, c.name, c.id,
                       MIN(r.year) fy, MAX(r.year) ly
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN constructors c ON c.id = e.constructor_id
                 GROUP BY c.id
                HAVING SUM(CASE WHEN e.finish_position = 1 THEN 1 ELSE 0 END) = 0
                 ORDER BY n DESC, c.name""")
    lead = _leaders(rows)
    rank("most-races-without-a-win-constructor", rows, lambda r: years(r[3], r[4]))
    add("most-races-without-a-win-constructor", "constructors",
        "Most Grands Prix entered without a win by a constructor",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "races",
        (f"{_num(lead[0][0])}, {lead[0][3]}-{lead[0][4]}" if len(lead) == 1
         else f"{_num(lead[0][0])} each"),
        "Distinct races with a race_entries row under the constructor id and no "
        "finish_position = 1 under it. Counted by constructor id, as constructors.wins is, "
        "lineage not merged: an id is mostly one name but can span several - "
        "constructors.notes says where - and a win under another id of the same team does "
        "not end this one. Next: "
        + ", ".join(f"{r[1]} {r[0]} ({r[3]}-{r[4]})" for r in _rest(rows, lead)) + ".")

    rows = q("""WITH debut AS (
                  SELECT e.constructor_id, MIN(r.date_iso) d
                    FROM race_entries e JOIN races r ON r.id = e.race_id
                   WHERE e.constructor_id IS NOT NULL GROUP BY e.constructor_id)
                SELECT r.year, c.name, c.id, r.name_used
                  FROM debut f JOIN races r ON r.date_iso = f.d
                  JOIN race_entries e ON e.race_id = r.id AND e.constructor_id = f.constructor_id
                                     AND e.finish_position = 1
                  JOIN constructors c ON c.id = f.constructor_id
                 GROUP BY c.id ORDER BY r.date_iso""")
    first_race = q("SELECT MIN(date_iso) FROM races WHERE status = 'completed'")[0][0]
    no_cons = q("SELECT COUNT(*) FROM race_entries WHERE constructor_id IS NULL")[0][0]
    members("won-on-debut-constructor", [(r[1], r[2], race_name(r[0], r[3])) for r in rows])
    add("won-on-debut-constructor", "constructors", "Won on championship debut",
        [(r[1], r[2]) for r in rows], "constructors", len(rows), "constructors",
        f"{len(rows)} constructors",
        "A constructor id whose earliest race_entries row, by races.date_iso, is in a race "
        "it won. " + "; ".join(f"{r[1]}: {race_name(r[0], r[3])}" for r in rows)
        + f". The {race_name(*q('SELECT year, name_used FROM races WHERE date_iso = ?', first_race)[0])} "
          f"was the championship's first race, at which every constructor debuted. "
          f"{no_cons:,} entries carry no constructor id, most of them Indianapolis 500 "
          f"cars, and cannot count.")

    # -------------------------------------------------------------- races
    # The view is read once into a MATERIALIZED CTE and the CTE is joined to
    # itself. Joining v_standings_final to itself directly makes SQLite
    # re-evaluate the view's correlated fill subquery for every candidate
    # pair - 22 s of a 32 s build, for the same 76 rows.
    rows = q(f"""WITH top2 AS MATERIALIZED (
                  SELECT year, position, entity, driver_id, points FROM v_standings_final
                   WHERE table_type = 'drivers' AND position IN (1, 2))
                SELECT a.points - b.points m, a.entity, a.driver_id, a.year,
                       a.points, b.entity, b.points
                  FROM top2 a
                  JOIN top2 b ON b.year = a.year AND b.position = 2
                  JOIN seasons s ON s.year = a.year
                 WHERE a.position = 1
                   AND {SEASON_OVER}
                 ORDER BY m, a.year""")
    lead = _leaders(rows, biggest=False)
    rank("closest-championship-margin", rows, lambda r: f"{r[3]}, over {r[5]}", biggest=False)
    add("closest-championship-margin", "races", "Closest drivers' championship margin",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "points",
        tie_value(lead, lambda r: f"{_num(r[0])} point{'s' if r[0] != 1 else ''}, {r[3]}",
                  lambda r: str(r[3]), figure=f"{_num(lead[0][0])} points", joiner=", in "),
        "First minus second in the final drivers' table of every finished season "
        "(v_standings_final), with dropped scores as the official table applied them. "
        + "; ".join(f"{r[3]}: {r[1]} {_num(r[4])}, {r[5]} {_num(r[6])}" for r in lead)
        + ". Next: " + ", ".join(f"{r[3]} ({_num(r[0])}: {r[1]} over {r[5]})"
                                  for r in _rest(rows, lead)) + ".")

    rows = q("""SELECT CAST(SUBSTR(q.gap, 2) AS REAL) g, r.year || ' ' || r.name_used, r.id,
                       (SELECT d.full_name FROM qualifying p JOIN drivers d ON d.id = p.driver_id
                         WHERE p.race_id = r.id AND p.position = 1) p1,
                       d2.full_name p2, r.year, r.name_used
                  FROM qualifying q JOIN races r ON r.id = q.race_id
                  JOIN drivers d2 ON d2.id = q.driver_id
                 WHERE q.position = 2 AND q.gap GLOB '+[0-9]*.[0-9]*'
                   AND CAST(SUBSTR(q.gap, 2) AS REAL) > 0
                 ORDER BY g, r.date_iso""")
    lead = _leaders(rows, biggest=False)
    held = q("SELECT COUNT(*) FROM qualifying WHERE position = 2 AND gap GLOB '+[0-9]*.[0-9]*'")[0][0]
    ties = q("""SELECT COUNT(*) FROM qualifying WHERE position = 2
                  AND gap GLOB '+[0-9]*.[0-9]*' AND CAST(SUBSTR(gap, 2) AS REAL) = 0""")[0][0]
    rank("closest-pole-margin", rows, lambda r: f"{r[3]} over {r[4]}" if r[3] else None,
         lambda r: f"{r[0]:.3f}", biggest=False)
    add("closest-pole-margin", "races", "Closest pole position margin",
        [(r[1], r[2]) for r in lead], "races", lead[0][0], "seconds",
        f"{lead[0][0]:.3f} s" + (" each" if len(lead) > 1 else ""),
        f"The gap recorded against second place on the qualifying sheet (qualifying.gap), "
        f"held for {held:,} of the {completed:,} completed races and compared at the "
        f"precision the sheet published. {ties} sheets record an identical time for first "
        f"and second - a margin of zero at that precision - and are set aside as ties. "
        + "; ".join(f"{race_name(r[5], r[6])}: {r[3]} over {r[4]}" for r in lead) + ".")

    if "longest-circuit" not in leave_out:
        rows = q("""SELECT MAX(u.len) km, u.name, u.id FROM (
                      SELECT c.length_km len, c.name, c.id FROM circuits c
                      UNION ALL
                      SELECT l.length_km, c.name, c.id FROM circuit_layouts l
                        JOIN circuits c ON c.id = l.circuit_id) u
                     WHERE u.len IS NOT NULL
                       AND EXISTS (SELECT 1 FROM races r WHERE r.circuit_id = u.id
                                      AND r.status = 'completed')
                     GROUP BY u.id ORDER BY km DESC, u.name""")
        lead = _leaders(rows)
        rank("longest-circuit", rows)
        add("longest-circuit", "races", "Longest circuit used for a championship race",
            [(r[1], r[2]) for r in lead], "circuits", lead[0][0], "km",
            f"{_num(lead[0][0])} km" + (" each" if len(lead) > 1 else ""),
            "The greatest length_km held for a circuit that has staged a completed championship "
            "race, over circuits (the current figures) and circuit_layouts (historic "
            f"configurations, where held). Next: {_also(rows, lead, 1)}.")

    rows = q("""SELECT e.grid, d.full_name, d.id, r.year, r.name_used
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN drivers d ON d.id = e.driver_id
                 WHERE e.finish_position = 1 AND e.grid IS NOT NULL
                 ORDER BY e.grid DESC, r.date_iso""")
    lead = _leaders(rows)
    pl = q("""SELECT COUNT(*) FROM race_entries WHERE finish_position = 1
                AND grid IS NULL AND grid_text = 'PL'""")[0][0]
    nogrid = q("SELECT COUNT(*) FROM race_entries WHERE finish_position = 1 AND grid IS NULL")[0][0]
    rank("lowest-grid-position-for-a-winner", rows, lambda r: race_name(r[3], r[4]),
         lambda r: _ordinal(r[0]))
    add("lowest-grid-position-for-a-winner", "races", "Lowest grid position for a race winner",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "grid position",
        tie_value(lead, lambda r: f"{_ordinal(r[0])}, {race_name(r[3], r[4])}",
                  lambda r: race_name(r[3], r[4]), figure=_ordinal(lead[0][0])),
        "race_entries.grid of every finish_position = 1 entry. A pit-lane start "
        "(grid_text 'PL') has no grid slot and could not place; "
        + ("every winning entry has a grid slot held. " if nogrid == 0 else
           f"{_plural(pl, 'winner')} started from the pit lane and "
           f"{nogrid} winning {'entry lacks' if nogrid == 1 else 'entries lack'} a grid "
           f"slot, so cannot place. ")
        + "; ".join(f"{r[1]}: {race_name(r[3], r[4])}" for r in lead) + ".")

    rows = q("""SELECT SUM(e.classified = 1) n, r.year || ' ' || r.name_used, r.id
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                 WHERE r.status = 'completed'
                 GROUP BY r.id ORDER BY n, r.date_iso""")
    lead = _leaders(rows, biggest=False)
    rank("fewest-classified-finishers", rows, biggest=False)
    add("fewest-classified-finishers", "races", "Fewest classified finishers in a race",
        [(r[1], r[2]) for r in lead], "races", lead[0][0], "cars",
        f"{lead[0][0]} classified" + (" each" if len(lead) > 1 else ""),
        "race_entries.classified = 1 counted per completed race. A car still running at "
        "the flag but too far behind to be classified (NC) is not counted. "
        f"Next: {_also(rows, lead, 1)}.")

    rows = q(f"""SELECT SUM({STARTED}) n, r.year || ' ' || r.name_used, r.id
                   FROM race_entries e JOIN races r ON r.id = e.race_id
                  WHERE r.status = 'completed'
                  GROUP BY r.id ORDER BY n, r.date_iso""")
    lead = _leaders(rows, biggest=False)
    rank("fewest-starters", rows, biggest=False)
    add("fewest-starters", "races", "Fewest starters in a race",
        [(r[1], r[2]) for r in lead], "races", lead[0][0], "cars",
        f"{lead[0][0]} starters" + (" each" if len(lead) > 1 else ""),
        f"{STARTED_RULE} Counted per completed race, {lo}-{hi}, not only the modern era. "
        f"Next: {_also(rows, lead, 1)}.")

    # ================================================ from the records list
    # WK-06 read Wikipedia's lists of driver and constructor records against
    # this table; every record below is a headline one it holds that the race
    # records can derive. The lists' many variants - percentages, the same
    # Grand Prix, from the first race of a season - were ruled in on WK-08
    # (#643) and land in pieces, each appended at the end of this function.
    # Wikipedia is the checklist, never the source: each figure is
    # computed here, and agreed with the list's when the survey was taken
    # or, from WK-12 on, is filed in `discrepancies` beside the list's.
    # Appended after the first twenty-nine rather than filed into their
    # categories, so that no existing records.id moves (DA-26, #539); the
    # page orders by category, then id. What the list holds that the database
    # cannot derive is known_gaps #12.
    def season_value(lead, noun="races"):
        """'15 of the 19 races in 2011'; a tie across holders is 'N each', and
        one holder level with themself in two seasons names both."""
        return tie_value(lead, lambda r: f"{_num(r[0])} of the {races_in[r[3]]} {noun} in {r[3]}",
                         lambda r: str(r[3]), joiner=", in ")

    def season_detail(rule, rows, lead):
        return (f"{rule}. " + "; ".join(f"{r[1]}, {r[3]}: {r[0]} of {races_in[r[3]]}" for r in lead)
                + ". Next: " + ", ".join(f"{r[1]} {r[0]} ({r[3]})" for r in _rest(rows, lead)) + ".")

    def run_value(best, holders):
        return (f"{best}, {race_name(*holders[0][1])} to {race_name(*holders[0][2])}"
                if len(holders) == 1 else f"{best} each")

    def run_detail(rule, holders, names_of):
        return (f"{rule} Every completed championship race in date order, the Indianapolis "
                "500 of 1950-60 included; a run carries over a winter and ends at the first "
                "race that does not extend it, entered or not. "
                + "; ".join(f"{names_of[h[0]]}: {race_name(*h[1])} to {race_name(*h[2])}"
                            for h in holders) + ".")

    # ------------------------------------------------------------ drivers
    rows = q("""SELECT COUNT(*) n, d.full_name, d.id, c.name
                  FROM race_entries e JOIN drivers d ON d.id = e.driver_id
                  JOIN constructors c ON c.id = e.constructor_id
                 WHERE e.finish_position = 1
                 GROUP BY e.driver_id, e.constructor_id ORDER BY n DESC, d.full_name, c.name""")
    lead = _leaders(rows)
    rank("most-wins-with-one-constructor", rows, lambda r: f"with {r[3]}")
    add("most-wins-with-one-constructor", "drivers", "Most wins with one constructor",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "wins",
        tie_value(lead, lambda r: f"{_num(r[0])}, with {r[3]}", lambda r: r[3], joiner=", with "),
        "race_entries rows with finish_position = 1 per driver per constructor id, under the "
        "constructor name raced under: lineage is not merged, as it is not for "
        "constructors.wins. " + "; ".join(f"{r[1]} with {r[3]}" for r in lead)
        + ". Next: " + ", ".join(f"{r[1]} with {r[3]} {r[0]}" for r in _rest(rows, lead)) + ".")

    rows = q(f"""SELECT ROUND(100.0 * COUNT(*) /
                             (SELECT COUNT(*) FROM races x WHERE x.year = r.year
                                 AND x.status = 'completed'), 2) pct,
                       d.full_name, d.id, r.year, COUNT(*) w
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN drivers d ON d.id = e.driver_id
                  JOIN seasons s ON s.year = r.year
                 WHERE e.finish_position = 1 AND {SEASON_OVER}
                 GROUP BY r.year, d.id ORDER BY pct DESC, r.year, d.full_name""")
    lead = _leaders(rows)
    rank("highest-season-win-share-driver", rows, share_of, share)
    add("highest-season-win-share-driver", "drivers",
        "Highest share of a season's races won by a driver",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "per cent",
        tie_value(lead, lambda r: f"{r[0]:.2f}% ({r[4]} of {races_in[r[3]]}, {r[3]})",
                  lambda r: str(r[3]), figure=f"{lead[0][0]:.2f}%", joiner=", in "),
        "The driver's finish_position = 1 entries over the completed races of the season, "
        "the Indianapolis 500 of 1950-60 counted as a race and a shared drive counted for "
        "both drivers; seasons still in progress are excluded. Next: "
        + ", ".join(f"{r[1]} {r[0]:.2f}% ({r[4]} of {races_in[r[3]]}, {r[3]})"
                    for r in _rest(rows, lead)) + ".")

    rows = q("""SELECT COUNT(*) n, d.full_name, d.id, MIN(r.year), MAX(r.year)
                  FROM race_entries e JOIN drivers d ON d.id = e.driver_id
                  JOIN races r ON r.id = e.race_id
                 GROUP BY d.id
                HAVING SUM(CASE WHEN e.finish_position = 1 THEN 1 ELSE 0 END) = 0
                 ORDER BY n DESC, d.full_name""")
    lead = _leaders(rows)
    rank("most-entries-without-a-win", rows, lambda r: years(r[3], r[4]))
    add("most-entries-without-a-win", "drivers", "Most race entries without a win",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "entries",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "A driver's race_entries rows, failures to qualify or start included, for every "
        "driver with no finish_position = 1 entry. A driver still racing can end it. "
        f"Next: {_also(rows, lead, 1)}.")

    rows = q("""SELECT wins, full_name, id FROM drivers
                 WHERE wins IS NOT NULL AND titles = 0
                 ORDER BY wins DESC, full_name""")
    lead = _leaders(rows)
    rank("most-wins-without-a-title", rows)
    add("most-wins-without-a-title", "drivers", "Most wins without a drivers' championship",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "wins",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "drivers.wins for every driver whose drivers.titles is 0. A driver still racing "
        f"may yet win one. Next: {_also(rows, lead, 1)}.")

    def at_one_gp(where):
        """(n, driver, id, Grand Prix, [years]) for every driver and Grand Prix
        (races.gp_id) with an entry meeting `where`, most first: the event,
        wherever it was held, so a Grand Prix that moved circuit is one and two
        held in one season stay two."""
        at_gp = {}
        for name, did, gp, year, _ in q(f"""SELECT DISTINCT d.full_name, d.id, g.name, r.year, r.id
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN drivers d ON d.id = e.driver_id
                  JOIN grands_prix g ON g.id = r.gp_id
                 WHERE {where}
                 ORDER BY d.full_name, g.name, r.year"""):
            at_gp.setdefault((name, did, gp), []).append(year)
        return sorted(((len(y), k[0], k[1], k[2], y) for k, y in at_gp.items()),
                      key=lambda r: (-r[0], r[1], r[3]))

    rows = at_one_gp("e.finish_position = 1")
    lead = _leaders(rows)
    at_gp_years = lambda r: f"{r[3]}, {', '.join(map(str, r[4]))}"        # noqa: E731
    rank("most-wins-at-one-grand-prix", rows, at_gp_years)
    add("most-wins-at-one-grand-prix", "drivers", "Most wins at one Grand Prix",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "wins",
        tie_value(lead, lambda r: f"{_num(r[0])}, {r[3]}", lambda r: str(r[3])),
        "finish_position = 1 entries per driver per Grand Prix (races.gp_id): the event, "
        "wherever it was held, not the circuit. "
        + "; ".join(f"{r[1]}, {r[3]}: {', '.join(map(str, r[4]))}" for r in lead)
        + ". Next: " + ", ".join(f"{r[1]} {r[0]} ({r[3]})" for r in _rest(rows, lead)) + ".")

    for key, record, where, rule in (
        ("most-wins-from-pole", "Most wins from pole position", "e.pole = 1 AND e.finish_position = 1",
         "race_entries rows with pole = 1 and finish_position = 1: the driver the season "
         "record credits with pole, as drivers.poles counts it, winning that race"),
        ("most-pole-win-fastest-lap", "Most races with pole, win and fastest lap",
         "e.pole = 1 AND e.finish_position = 1 AND e.fastest_lap = 1",
         "race_entries rows with pole = 1, finish_position = 1 and fastest_lap = 1 together; "
         "a fastest lap shared with another driver counts. Leading every lap as well - the "
         "grand slam - needs the lap-by-lap leaders, which the database does not hold"),
    ):
        rows = q(f"""SELECT COUNT(*) n, d.full_name, d.id
                       FROM race_entries e JOIN drivers d ON d.id = e.driver_id
                      WHERE {where} GROUP BY d.id ORDER BY n DESC, d.full_name""")
        lead = _leaders(rows)
        rank(key, rows)
        add(key, "drivers", record, [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "races",
            _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
            f"{rule}. Next: {_also(rows, lead, 1)}.")

    for key, record, where, count, unit, rule in (
        ("most-poles-in-a-season", "Most pole positions in a season", "e.pole = 1",
         "COUNT(*)", "poles", "race_entries rows with pole = 1 per driver per season"),
        ("most-podiums-in-a-season", "Most podium finishes in a season", "e.finish_position <= 3",
         "COUNT(DISTINCT e.race_id)", "podiums",
         "Distinct races per driver per season in which the driver was classified first, "
         "second or third, as drivers.podiums counts them"),
        ("most-fastest-laps-in-a-season", "Most fastest laps in a season", "e.fastest_lap = 1",
         "COUNT(*)", "fastest laps",
         "race_entries rows with fastest_lap = 1 per driver per season; a fastest lap shared "
         "between drivers counts for each of them"),
    ):
        rows = q(f"""SELECT {count} n, d.full_name, d.id, r.year
                       FROM race_entries e JOIN races r ON r.id = e.race_id
                       JOIN drivers d ON d.id = e.driver_id
                      WHERE {where}
                      GROUP BY r.year, d.id ORDER BY n DESC, r.year, d.full_name""")
        lead = _leaders(rows)
        rank(key, rows, of_season)
        add(key, "drivers", record, [(r[1], r[2]) for r in lead], "drivers", lead[0][0], unit,
            season_value(lead), season_detail(rule, rows, lead))

    for key, record, where, unit, rule in (
        ("most-consecutive-poles", "Most consecutive pole positions", "e.pole = 1", "poles",
         "race_entries rows with pole = 1, as drivers.poles counts them."),
        ("most-consecutive-podiums", "Most consecutive podium finishes",
         "e.finish_position <= 3", "podiums",
         "Races in which the driver was classified first, second or third."),
        ("most-consecutive-fastest-laps", "Most consecutive fastest laps", "e.fastest_lap = 1",
         "fastest laps", "race_entries rows with fastest_lap = 1; a shared fastest lap counts."),
        ("most-consecutive-starts", "Most consecutive race starts", STARTED, "starts",
         STARTED_RULE),
    ):
        best, holders = streak(where)
        rank_runs(key, where)
        add(key, "drivers", record, [(names[h[0]], h[0]) for h in holders], "drivers", best, unit,
            run_value(best, holders), run_detail(rule, holders, names))

    rows = q("""SELECT d.podiums, d.full_name, d.id FROM drivers d
                 WHERE d.podiums IS NOT NULL AND d.wins = 0
                 ORDER BY d.podiums DESC, d.full_name""")
    lead = _leaders(rows)
    rank("most-podiums-without-a-win", rows)
    add("most-podiums-without-a-win", "drivers", "Most podium finishes without a win",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "podiums",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "drivers.podiums for every driver whose drivers.wins is 0. A driver still racing "
        f"can end it. Next: {_also(rows, lead, 1)}.")

    rows = q("""SELECT MAX(points) pts, entity, driver_id, year FROM v_standings_final
                 WHERE table_type = 'drivers' AND points IS NOT NULL
                 GROUP BY year, driver_id ORDER BY pts DESC, year""")
    lead = _leaders(rows)
    rank("most-driver-points-in-a-season", rows, lambda r: str(r[3]))
    add("most-driver-points-in-a-season", "drivers", "Most points in a season by a driver",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "points",
        tie_value(lead, lambda r: f"{_num(r[0])}, {r[3]}", lambda r: str(r[3])),
        "The final drivers' table of every season (v_standings_final). Points systems "
        "differ across the years, so this is the nominal figure the official table "
        "shows, not a like-for-like measure. Next: "
        + ", ".join(f"{r[1]} {_num(r[0])} ({r[3]})" for r in _rest(rows, lead)) + ".")

    run, best, holders = None, 0, []
    for year, did in q("""SELECT year, drivers_champion FROM seasons
                           WHERE drivers_champion IS NOT NULL ORDER BY year"""):
        run = ((did, run[1], year) if run and run[0] == did and run[2] == year - 1
               else (did, year, year))
        n = run[2] - run[1] + 1
        if n > best:
            best, holders = n, []
        if n == best and all(h[0] != did for h in holders):
            holders.append(run)
    rank_title_runs("most-consecutive-drivers-titles", "drivers_champion", names)
    add("most-consecutive-drivers-titles", "drivers", "Most consecutive drivers' championships",
        [(names[h[0]], h[0]) for h in holders], "drivers", best, "titles",
        (f"{best}, {holders[0][1]}-{holders[0][2]}" if len(holders) == 1 else f"{best} each"),
        "seasons.drivers_champion in year order; a run is unbroken while the same driver "
        "is champion in consecutive seasons. "
        + "; ".join(f"{names[h[0]]}: {h[1]}-{h[2]}" for h in holders) + ".")

    for key, record, where, biggest, verb in (
        ("youngest-polesitter", "Youngest driver on pole", "e.pole = 1", False,
         "was credited with pole"),
        ("oldest-polesitter", "Oldest driver on pole", "e.pole = 1", True,
         "was credited with pole"),
        ("youngest-podium", "Youngest driver on the podium", "e.finish_position <= 3", False,
         "finished in the first three"),
        ("oldest-podium", "Oldest driver on the podium", "e.finish_position <= 3", True,
         "finished in the first three"),
        ("youngest-fastest-lap", "Youngest driver to set a fastest lap", "e.fastest_lap = 1",
         False, "set the fastest lap"),
        ("oldest-fastest-lap", "Oldest driver to set a fastest lap", "e.fastest_lap = 1",
         True, "set the fastest lap"),
    ):
        by_age(key, record, where, biggest, verb)

    rows = q("""SELECT COUNT(*) n, d.full_name, d.id
                  FROM sprint_results s JOIN drivers d ON d.id = s.driver_id
                 WHERE s.finish_position = 1
                 GROUP BY d.id ORDER BY n DESC, d.full_name""")
    lead = _leaders(rows)
    held, first = q("""SELECT COUNT(DISTINCT s.race_id), MIN(r.year)
                         FROM sprint_results s JOIN races r ON r.id = s.race_id""")[0]
    rank("most-sprint-wins", rows)
    add("most-sprint-wins", "drivers", "Most sprint wins",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "wins",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        f"sprint_results rows with finish_position = 1, over the {held} sprints held since "
        f"{first}. A sprint is not a Grand Prix, so none of these is in drivers.wins. "
        f"Next: {_also(rows, lead, 1)}.")

    # WK-16: the sprint's podiums, points and poles, beside its wins. A sprint
    # pole is sprint grid position 1, as the ruling on WK-08 (#643) has it -
    # the car at the front of the sprint grid, not the fastest in sprint
    # qualifying - so the detail says so, and says whether the two have ever
    # differed in what the database holds.
    rows = q("""SELECT COUNT(*) n, d.full_name, d.id
                  FROM sprint_results s JOIN drivers d ON d.id = s.driver_id
                 WHERE s.finish_position <= 3
                 GROUP BY d.id ORDER BY n DESC, d.full_name""")
    lead = _leaders(rows)
    rank("most-sprint-podiums", rows)
    add("most-sprint-podiums", "drivers", "Most sprint podium finishes",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "podiums",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        f"sprint_results rows with finish_position 1, 2 or 3, over the {held} sprints held "
        f"since {first}. A sprint is not a Grand Prix, so none of these is in "
        f"drivers.podiums. Next: {_also(rows, lead, 1)}.")

    scales = q("""SELECT scoring, from_year, to_year FROM points_systems
                   WHERE session = 'sprint' ORDER BY from_year""")
    rows = q("""SELECT TOTAL(s.points) n, d.full_name, d.id
                  FROM sprint_results s JOIN drivers d ON d.id = s.driver_id
                 GROUP BY d.id HAVING n > 0 ORDER BY n DESC, d.full_name""")
    lead = _leaders(rows)
    rank("most-sprint-points", rows)
    add("most-sprint-points", "drivers", "Most points scored in sprints",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "points",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        f"sprint_results.points summed per driver, over the {held} sprints held since "
        f"{first}, scored "
        + ", then ".join(f"{s} ({a if b == a else f'{a}-{b}' if b else f'from {a}'})"
                         for s, a, b in scales)
        + ". Sprint points count towards the championship; race_entries.points does not "
        f"hold them. Next: {_also(rows, lead, 1)}.")

    rows = q("""SELECT COUNT(*) n, d.full_name, d.id
                  FROM sprint_results s JOIN drivers d ON d.id = s.driver_id
                 WHERE s.grid = 1
                 GROUP BY d.id ORDER BY n DESC, d.full_name""")
    lead = _leaders(rows)
    sq_held, sq_first, sq_apart = q("""SELECT COUNT(DISTINCT q.race_id), MIN(r.year),
            COUNT(DISTINCT CASE WHEN g.driver_id IS NULL OR g.driver_id <> q.driver_id
                                THEN q.race_id END)
          FROM sprint_qualifying q JOIN races r ON r.id = q.race_id
          LEFT JOIN sprint_results g ON g.race_id = q.race_id AND g.grid = 1
         WHERE q.position = 1""")[0]
    # One driver can hold both poles on a weekend - and where one session set
    # both grids, as Friday qualifying did in 2022, one result is both - so
    # the detail says how often, and in which seasons at every sprint, from
    # the data rather than by year.
    by_year = q("""SELECT r.year, COUNT(DISTINCT CASE WHEN e.id IS NOT NULL THEN s.race_id END),
                          COUNT(DISTINCT s.race_id)
          FROM sprint_results s JOIN races r ON r.id = s.race_id
          LEFT JOIN race_entries e ON e.race_id = s.race_id
                                  AND e.driver_id = s.driver_id AND e.pole = 1
         WHERE s.grid = 1 GROUP BY r.year""")
    both = sum(n for _, n, _ in by_year)
    every = ", ".join(str(y) for y, n, k in sorted(by_year) if n == k)
    rank("most-sprint-poles", rows)
    add("most-sprint-poles", "drivers", "Most sprint pole positions",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "poles",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        f"sprint_results rows with grid = 1, over the {held} sprints held since {first}: a "
        "sprint pole is the front of the sprint grid, as the ruling on WK-08 (#643) defines "
        "it, not first place in sprint qualifying, from which a grid penalty can move a "
        "driver back. "
        + (f"Of the {sq_held} sprints since {sq_first} whose sprint qualifying is held, the "
           "driver it classified first started from sprint pole in "
           + ("every one" if not sq_apart else f"all but {sq_apart}")
           + ". " if sq_held else "")
        + "A sprint pole is not a Grand Prix pole, which is what drivers.poles counts"
        + (f", but one driver can hold both on a weekend: at {both} of these sprints the "
           "driver on sprint pole was also credited with the Grand Prix pole"
           + (f", at every sprint in {every}" if every else "") + ". " if both else ". ")
        + f"Next: {_also(rows, lead, 1)}.")

    # ------------------------------------------------------- constructors
    # From race_entries, not constructors.poles: that column is filled at
    # stage 40, after this one.
    rows = q("""SELECT COUNT(*) n, c.name, c.id
                  FROM race_entries e JOIN constructors c ON c.id = e.constructor_id
                 WHERE e.pole = 1
                 GROUP BY c.id ORDER BY n DESC, c.name""")
    lead = _leaders(rows)
    rank("most-constructor-poles", rows)
    add("most-constructor-poles", "constructors", "Most pole positions by a constructor",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "poles",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "race_entries rows with pole = 1 under the constructor name raced under, lineage "
        "not merged, as constructors.poles counts them. An Indianapolis 500 pole of "
        f"1950-60 under no constructor id counts for none. Next: {_also(rows, lead, 1)}.")

    rows = q("""SELECT COUNT(DISTINCT e.race_id) n, c.name, c.id, r.year
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN constructors c ON c.id = e.constructor_id
                 WHERE e.pole = 1
                 GROUP BY r.year, c.id ORDER BY n DESC, r.year, c.name""")
    lead = _leaders(rows)
    rank("most-constructor-poles-in-a-season", rows, of_season)
    add("most-constructor-poles-in-a-season", "constructors",
        "Most pole positions in a season by a constructor",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "poles",
        season_value(lead),
        season_detail("Distinct races with a pole = 1 entry per constructor per season", rows, lead))

    rows = q("""SELECT COUNT(*) n, c.name, c.id FROM (
                  SELECT DISTINCT race_id, finish_position, constructor_id FROM race_entries
                   WHERE finish_position <= 3 AND constructor_id IS NOT NULL) p
                  JOIN constructors c ON c.id = p.constructor_id
                 GROUP BY c.id ORDER BY n DESC, c.name""")
    lead = _leaders(rows)
    rank("most-constructor-podiums", rows)
    add("most-constructor-podiums", "constructors", "Most podium places by a constructor",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "podiums",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "Places on the podium - first, second and third in each race - held under the "
        "constructor id, so a double podium counts twice and a shared drive once. Under the "
        f"constructor name raced under, lineage not merged. Next: {_also(rows, lead, 1)}.")

    rows = q("""SELECT COUNT(DISTINCT a.race_id) n, c.name, c.id
                  FROM race_entries a
                  JOIN race_entries b ON b.race_id = a.race_id AND b.finish_position = 2
                                     AND b.constructor_id = a.constructor_id
                  JOIN constructors c ON c.id = a.constructor_id
                 WHERE a.finish_position = 1
                 GROUP BY c.id ORDER BY n DESC, c.name""")
    lead = _leaders(rows)
    rank("most-one-two-finishes", rows)
    add("most-one-two-finishes", "constructors", "Most one-two finishes",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "races",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "Races in which the same constructor id holds both first and second place, counted "
        f"once per race. Next: {_also(rows, lead, 1)}.")

    for key, record, where, unit, rule in (
        ("most-consecutive-constructor-wins", "Most consecutive wins by a constructor",
         "e.finish_position = 1", "wins", "A finish_position = 1 entry under the constructor id."),
        ("most-consecutive-constructor-poles", "Most consecutive pole positions by a constructor",
         "e.pole = 1", "poles", "A pole = 1 entry under the constructor id."),
        ("most-consecutive-constructor-podiums", "Most consecutive races on the podium by a constructor",
         "e.finish_position <= 3", "races",
         "At least one entry classified in the first three under the constructor id."),
    ):
        best, holders = streak(where, "e.constructor_id")
        rank_runs(key, where, "e.constructor_id")
        add(key, "constructors", record, [(team_names[h[0]], h[0]) for h in holders],
            "constructors", best, unit, run_value(best, holders),
            run_detail(rule, holders, team_names))

    # The same Grand Prix (WK-10): poles and fastest laps at one, and runs of
    # wins and poles at one. Appended here so that no existing records.id moves.
    def gp_runs(where):
        """(n, driver, id, Grand Prix, [years], whether it takes in the latest
        edition) for every run of consecutive editions of one Grand Prix (races.gp_id) in which the driver has an
        entry meeting `where`, longest first. The editions are the Grand Prix's
        completed races in date order, so a year it was not held does not break
        a run; a run ends at the first edition the driver does not meet,
        entered or not."""
        hit = {}
        for rid, did in q(f"""SELECT e.race_id, e.driver_id FROM race_entries e
                              WHERE {where} AND e.driver_id IS NOT NULL"""):
            hit.setdefault(rid, set()).add(did)
        gp_names = dict(q("SELECT id, name FROM grands_prix"))
        editions = {}
        for rid, gp, year in q("""SELECT id, gp_id, year FROM races
                                  WHERE status = 'completed' ORDER BY date_iso, year, round"""):
            editions.setdefault(gp, []).append((rid, year))
        runs = []
        for gp, eds in editions.items():
            going = {}
            for rid, year in eds + [(None, None)]:
                now = hit.get(rid, set())
                for k in [k for k in going if k not in now]:
                    runs.append((len(going[k]), names[k], k, gp_names[gp], going.pop(k),
                                 rid is None))
                for k in now:
                    going.setdefault(k, []).append(year)
        return sorted(runs, key=lambda r: (-r[0], r[1], r[3], r[4][0]))

    def next_tier(rows, lead, fmt, most=4):
        """The rows at the figure after the leaders' - every one of them, or
        past `most` their number, since cutting inside a tie would pick by name."""
        rest = [r for r in rows if r[0] != lead[0][0]]
        tier = [r for r in rest if r[0] == rest[0][0]] if rest else []
        if not tier:
            return "none"
        if len(tier) > most:
            return f"{len(tier)} more at {_num(tier[0][0])}"
        return ", ".join(fmt(r) for r in tier)

    for key, record, where, unit, rule in (
        ("most-poles-at-one-grand-prix", "Most pole positions at one Grand Prix", "e.pole = 1",
         "poles", "pole = 1 entries per driver per Grand Prix (races.gp_id), as drivers.poles "
         "counts them: the event, wherever it was held, not the circuit"),
        ("most-fastest-laps-at-one-grand-prix", "Most fastest laps at one Grand Prix",
         "e.fastest_lap = 1", "fastest laps",
         "fastest_lap = 1 entries per driver per Grand Prix (races.gp_id), a shared fastest "
         "lap counting for each driver: the event, wherever it was held, not the circuit"),
    ):
        rows = at_one_gp(where)
        lead = _leaders(rows)
        rank(key, rows, at_gp_years)
        add(key, "drivers", record, [(r[1], r[2]) for r in lead], "drivers", lead[0][0], unit,
            tie_value(lead, lambda r: f"{_num(r[0])}, {r[3]}", lambda r: str(r[3])),
            f"{rule}. "
            + "; ".join(f"{r[1]}, {r[3]}: {', '.join(map(str, r[4]))}" for r in lead)
            + ". Next: " + next_tier(rows, lead, lambda r: f"{r[1]} {r[0]} ({r[3]})") + ".")

    span = lambda r: f"{r[3]} {r[4][0]}-{r[4][-1]}"                     # noqa: E731
    for key, record, where, unit, rule in (
        ("most-consecutive-wins-at-one-grand-prix", "Most consecutive wins at one Grand Prix",
         "e.finish_position = 1", "wins", "finish_position = 1 entries, a shared drive "
         "counting for both drivers"),
        ("most-consecutive-poles-at-one-grand-prix",
         "Most consecutive pole positions at one Grand Prix", "e.pole = 1", "poles",
         "pole = 1 entries, as drivers.poles counts them"),
    ):
        rows = gp_runs(where)
        lead = _leaders(rows)
        # Not 'ongoing', which a Grand Prix off the calendar may never be.
        rank(key, rows, lambda r: span(r) + (" (the latest held)" if r[5] else ""))
        add(key, "drivers", record, [(r[1], r[2]) for r in lead], "drivers", lead[0][0], unit,
            tie_value(lead, lambda r: f"{_num(r[0])}, {span(r)}", span),
            f"{rule}, in consecutive editions of one Grand Prix (races.gp_id), the event "
            "wherever it was held. The editions are its completed races in date order, so a "
            "year it was not held does not break a run; a run ends at the first edition the "
            "driver does not take, entered or not. "
            + "; ".join(f"{r[1]}, {r[3]}: {', '.join(map(str, r[4]))}" for r in lead)
            + ". Next: " + next_tier(rows, lead, lambda r: f"{r[1]} {r[0]} ({span(r)})") + ".")

    # Seasons (WK-13): the most seasons, and the most consecutive seasons, with
    # a win, a pole, a fastest lap and a podium, for drivers and constructors.
    # Appended here so that no existing records.id moves.
    run_years = [y for (y,) in q("""SELECT DISTINCT year FROM races
                                    WHERE status = 'completed' ORDER BY year""")]
    last = run_years[-1]
    # While the latest season is still being run, a run that ended the season
    # before can yet go on, so the detail says so rather than read as final.
    unfinished = q("""SELECT COUNT(*) FROM races
                      WHERE year = ? AND status <> 'completed'""", last)[0][0] > 0
    still_open = (f" {last} is still being run, so a run that ended in {last - 1} may "
                  "yet go on." if unfinished else "")

    def year_spans(years):
        """'2007-2021, 2024' - years in order, as runs of consecutive ones."""
        parts = []
        for y in years:
            if parts and parts[-1][1] == y - 1:
                parts[-1][1] = y
            else:
                parts.append([y, y])
        return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in parts)

    def by_season(where, who, names_of):
        """(totals, runs) for every holder with an entry meeting `where`:
        totals are (seasons, name, id, [years]), most first; runs are
        (length, name, id, [years]) for every run of consecutive championship
        seasons with one, longest first. A season with none breaks a run,
        entered or not."""
        hit = {}
        for k, year in q(f"""SELECT DISTINCT {who}, r.year FROM race_entries e
                               JOIN races r ON r.id = e.race_id
                              WHERE {where} AND {who} IS NOT NULL
                                AND r.status = 'completed'
                              ORDER BY r.year"""):
            hit.setdefault(k, []).append(year)
        totals = sorted(((len(y), names_of[k], k, y) for k, y in hit.items()),
                        key=lambda r: (-r[0], r[1]))
        runs = []
        for k, years in hit.items():
            have, run = set(years), []
            for y in run_years + [None]:
                if y in have:
                    run.append(y)
                elif run:
                    runs.append((len(run), names_of[k], k, run))
                    run = []
        return totals, sorted(runs, key=lambda r: (-r[0], r[1], r[3][0]))

    def season_span(r, ongoing=" (ongoing)"):
        return f"{r[3][0]}-{r[3][-1]}" + (ongoing if r[3][-1] == last else "")

    for what, unit, d_where, d_rule, c_where, c_rule in (
        ("a win", "seasons", "e.finish_position = 1",
         "finish_position = 1 entries, a shared drive counting for both drivers and the "
         "Indianapolis 500 of 1950-60 included",
         "e.finish_position = 1", "A finish_position = 1 entry under the constructor id"),
        ("a pole", "seasons", "e.pole = 1",
         "pole = 1 entries, as drivers.poles counts them, the Indianapolis 500 of 1950-60 "
         "included",
         "e.pole = 1", "A pole = 1 entry under the constructor id"),
        ("a fastest lap", "seasons", "e.fastest_lap = 1",
         "fastest_lap = 1 entries, a shared fastest lap counting for each driver and the "
         "Indianapolis 500 of 1950-60 included",
         "e.fastest_lap = 1", "A fastest_lap = 1 entry under the constructor id"),
        ("a podium", "seasons", "e.finish_position <= 3",
         "Entries classified first, second or third, as drivers.podiums counts them, the "
         "Indianapolis 500 of 1950-60 included",
         "e.finish_position <= 3",
         "An entry classified in the first three under the constructor id"),
    ):
        slug = what.replace(" ", "-")
        for cat, who, names_of, by, prefix, rule, where in (
            ("drivers", "e.driver_id", names, "", "", d_rule, d_where),
            ("constructors", "e.constructor_id", team_names, " by a constructor",
             "constructor-", c_rule + " (the name raced under, lineage not merged; an "
             "entry under no constructor id counts for none)", c_where),
        ):
            holder = "driver" if cat == "drivers" else "constructor"
            totals, runs = by_season(where, who, names_of)
            lead = _leaders(totals)
            rank(f"most-{prefix}seasons-with-{slug}", totals, lambda r: year_spans(r[3]))
            add(f"most-{prefix}seasons-with-{slug}", cat, f"Most seasons with {what}{by}",
                [(r[1], r[2]) for r in lead], cat, lead[0][0], unit,
                _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
                f"{rule}, counted once for each championship season with one. "
                + "; ".join(f"{r[1]}: {year_spans(r[3])}" for r in lead)
                + ". Next: " + next_tier(totals, lead, lambda r: f"{r[1]} {r[0]}") + ".")
            lead = _leaders(runs)
            rank(f"most-consecutive-{prefix}seasons-with-{slug}", runs, season_span)
            add(f"most-consecutive-{prefix}seasons-with-{slug}", cat,
                f"Most consecutive seasons with {what}{by}",
                [(r[1], r[2]) for r in lead], cat, lead[0][0], unit,
                tie_value(lead, lambda r: f"{_num(r[0])}, {season_span(r)}", season_span),
                f"{rule}, in consecutive championship seasons. A season without one ends "
                f"a run whether or not the {holder} entered it, and a run that reaches "
                f"{last}, the latest season with a completed race, is marked ongoing."
                f"{still_open} "
                + "; ".join(f"{r[1]}: {season_span(r)}" for r in lead)
                + ". Next: " + next_tier(
                    runs, lead, lambda r: f"{r[1]} {r[0]} ({season_span(r, ', ongoing')})")
                + ".")

    # WK-09: the share tables of Wikipedia's two lists of records - the
    # career rates, the season shares and pole-to-win conversion. Appended
    # after every older record so none is renumbered. A share is rounded to
    # two places, as the season win shares above are, and ranked on that.
    def pct_next(rows, lead, fmt, limit=3):
        """The rows after the leaders for the detail's 'Next:', running on
        through a tie at the cut so a shared figure is never shown as one
        holder's."""
        return ", ".join(fmt(r) for r in _rest(rows, lead, limit)) or "none"

    def held_by(lead, fmt):
        """Every leading row, named in the detail when the value says 'each';
        one holder leading in two seasons is named by the value already."""
        return "" if len({r[2] for r in lead}) == 1 else "Shared: " + "; ".join(fmt(r) for r in lead) + ". "

    def career_rate(key, cat, record, rows, noun, over, rule):
        # rows: (pct, name, id, count, base), best first.
        lead = _leaders(rows)
        rank(key, rows, lambda r: f"{r[3]} of {r[4]}", share)
        add(key, cat, record, [(r[1], r[2]) for r in lead], cat, lead[0][0], "per cent",
            (f"{lead[0][0]:.2f}% ({_num(lead[0][3])} {noun} from {_num(lead[0][4])} {over})"
             if len(lead) == 1 else f"{lead[0][0]:.2f}% each"),
            f"{rule} {held_by(lead, lambda r: f'{r[1]} ({r[3]} of {r[4]})')}Next: "
            + pct_next(rows, lead, lambda r: f"{r[1]} {r[0]:.2f}% ({r[3]} of {r[4]})") + ".")

    started_rule = (f"Drivers with fewer than {RATE_FLOOR} starts are not ranked: it is the "
                    f"floor Wikipedia's List of Formula One driver records uses, and below it "
                    f"a handful of races decides the figure. {STARTED_RULE}")
    for key, record, col, noun, rule in (
        ("highest-podium-rate", "Highest podium rate", "podiums", "podiums",
         "drivers.podiums - distinct races classified first, second or third, so a driver "
         "on the podium twice in one race in a shared car counts it once - over the "
         "driver's starts."),
        ("highest-fastest-lap-rate", "Highest fastest-lap rate", "fastest_laps",
         "fastest laps", "drivers.fastest_laps - a shared fastest lap counting for each "
         "driver - over the driver's starts."),
    ):
        rows = q(f"""SELECT ROUND(100.0 * d.{col} / SUM({STARTED}), 2) pct, d.full_name, d.id,
                            d.{col}, SUM({STARTED}) n
                       FROM race_entries e JOIN drivers d ON d.id = e.driver_id
                      WHERE d.{col} IS NOT NULL
                      GROUP BY d.id HAVING n >= ? ORDER BY pct DESC, d.full_name""",
                 RATE_FLOOR)
        career_rate(key, "drivers", record, rows, noun, "starts", f"{rule} {started_rule}")

    rows = q("""SELECT ROUND(100.0 * d.poles / COUNT(*), 2) pct, d.full_name, d.id,
                       d.poles, COUNT(*) n
                  FROM race_entries e JOIN drivers d ON d.id = e.driver_id
                 WHERE d.poles IS NOT NULL
                 GROUP BY d.id HAVING n >= ? ORDER BY pct DESC, d.full_name""", RATE_FLOOR)
    career_rate("highest-pole-rate", "drivers", "Highest pole position rate", rows, "poles",
                "entries",
                "drivers.poles over the driver's race_entries rows, for drivers with at least "
                f"{RATE_FLOOR} of them: entries, not starts, because pole is taken before the "
                "start and is kept by a driver who then does not start. Wikipedia's List of "
                "Formula One driver records also counts entries for this table, with the same "
                "floor. The race records do not hold every entry a source counts - an "
                "Indianapolis 500 non-qualifier has no row, nor has every entry that did not "
                "start - so a driver's entries here can be fewer; where a stored entries figure differs, the difference is a "
                "stored-total row in discrepancies.")

    rows = q("""SELECT ROUND(100.0 * SUM(CASE WHEN e.finish_position = 1 THEN 1 ELSE 0 END)
                             / COUNT(*), 2) pct, d.full_name, d.id,
                       SUM(CASE WHEN e.finish_position = 1 THEN 1 ELSE 0 END) w, COUNT(*) n
                  FROM race_entries e JOIN drivers d ON d.id = e.driver_id
                 WHERE e.pole = 1
                 GROUP BY d.id HAVING n >= 5 ORDER BY pct DESC, d.full_name""")
    career_rate("highest-pole-conversion", "drivers", "Highest share of poles converted to wins",
                rows, "wins", "poles",
                "The driver's pole = 1 entries, as drivers.poles counts them, that the same "
                "entry won (finish_position = 1), for drivers with at least 5 poles - the "
                "floor Wikipedia's List of Formula One driver records uses, below which one "
                "or two races decide the figure. A driver still racing can change it.")

    started_c = f"CASE WHEN {STARTED} THEN e.race_id END"
    rows = q(f"""SELECT ROUND(100.0 * COUNT(DISTINCT CASE WHEN e.finish_position = 1
                                                     THEN e.race_id END)
                              / COUNT(DISTINCT {started_c}), 2) pct, c.name, c.id,
                        COUNT(DISTINCT CASE WHEN e.finish_position = 1 THEN e.race_id END) w,
                        COUNT(DISTINCT {started_c}) n
                   FROM race_entries e JOIN constructors c ON c.id = e.constructor_id
                  GROUP BY c.id HAVING n >= ? ORDER BY pct DESC, c.name""", RATE_FLOOR)
    career_rate("highest-constructor-win-rate", "constructors",
                "Highest win rate by a constructor", rows, "wins", "starts",
                "Distinct races the constructor won over the distinct races in which at "
                f"least one of its cars started, for constructors with at least {RATE_FLOOR} "
                "starts - the drivers' floor; Wikipedia's List of Formula One constructor "
                "records sets none for this table. The name raced under, lineage not merged.")

    rows = q("""SELECT ROUND(100.0 * COUNT(DISTINCT CASE WHEN e.pole = 1 THEN e.race_id END)
                             / COUNT(DISTINCT e.race_id), 2) pct, c.name, c.id,
                       COUNT(DISTINCT CASE WHEN e.pole = 1 THEN e.race_id END) p,
                       COUNT(DISTINCT e.race_id) n
                  FROM race_entries e JOIN constructors c ON c.id = e.constructor_id
                 GROUP BY c.id HAVING n >= ? ORDER BY pct DESC, c.name""", RATE_FLOOR)
    career_rate("highest-constructor-pole-rate", "constructors",
                "Highest pole position rate by a constructor", rows, "poles", "entries",
                "Distinct races in which one of the constructor's cars took pole over the "
                "distinct races it entered, for constructors with at least "
                f"{RATE_FLOOR} entries - the drivers' floor. Wikipedia's List of Formula One "
                "constructor records sets none for this table, so its leader can be a "
                "constructor that entered a handful of races. The name raced under, lineage "
                "not merged.")

    rows = q("""WITH p AS (SELECT DISTINCT race_id, constructor_id FROM race_entries
                            WHERE pole = 1 AND constructor_id IS NOT NULL),
                     w AS (SELECT DISTINCT race_id, constructor_id FROM race_entries
                            WHERE finish_position = 1)
                SELECT ROUND(100.0 * COUNT(w.race_id) / COUNT(*), 2) pct, c.name, c.id,
                       COUNT(w.race_id) won, COUNT(*) n
                  FROM p LEFT JOIN w ON w.race_id = p.race_id
                                    AND w.constructor_id = p.constructor_id
                  JOIN constructors c ON c.id = p.constructor_id
                 GROUP BY c.id HAVING n >= 10 ORDER BY pct DESC, c.name""")
    career_rate("highest-pole-conversion-constructor", "constructors",
                "Highest share of poles converted to wins by a constructor", rows, "wins",
                "poles",
                "Distinct races in which one of the constructor's cars took pole and one of "
                "them won, whichever car it was, over the races in which it took pole, for "
                "constructors with at least 10 poles - the floor Wikipedia's List of Formula "
                "One constructor records uses. The name raced under, lineage not merged.")

    for key, cat, record, who, table, name, where, count, rule in (
        ("highest-season-pole-share-driver", "drivers",
         "Highest share of a season's pole positions taken by a driver",
         "d.id", "drivers d", "d.full_name", "e.pole = 1", "COUNT(*)",
         "The driver's pole = 1 entries, as drivers.poles counts them"),
        ("highest-season-podium-share-driver", "drivers",
         "Highest share of a season's races finished on the podium by a driver",
         "d.id", "drivers d", "d.full_name", "e.finish_position <= 3",
         "COUNT(DISTINCT e.race_id)",
         "Distinct races in which the driver was classified first, second or third, as "
         "drivers.podiums counts them"),
        ("highest-season-fastest-lap-share-driver", "drivers",
         "Highest share of a season's fastest laps set by a driver",
         "d.id", "drivers d", "d.full_name", "e.fastest_lap = 1", "COUNT(*)",
         "The driver's fastest_lap = 1 entries, a shared fastest lap counting for each "
         "driver"),
        ("highest-season-pole-share-constructor", "constructors",
         "Highest share of a season's pole positions taken by a constructor",
         "c.id", "constructors c", "c.name", "e.pole = 1", "COUNT(DISTINCT e.race_id)",
         "Distinct races in which one of the constructor's cars took pole"),
        ("highest-season-fastest-lap-share-constructor", "constructors",
         "Highest share of a season's fastest laps set by a constructor",
         "c.id", "constructors c", "c.name", "e.fastest_lap = 1", "COUNT(DISTINCT e.race_id)",
         "Distinct races in which one of the constructor's cars set the fastest lap, a "
         "shared fastest lap counting for each constructor"),
    ):
        key_col = "e.driver_id" if cat == "drivers" else "e.constructor_id"
        rows = q(f"""SELECT ROUND(100.0 * {count} /
                                 (SELECT COUNT(*) FROM races x WHERE x.year = r.year
                                     AND x.status = 'completed'), 2) pct,
                            {name}, {who}, r.year, {count} n
                       FROM race_entries e JOIN races r ON r.id = e.race_id
                       JOIN {table} ON {who} = {key_col}
                       JOIN seasons s ON s.year = r.year
                      WHERE {where} AND {SEASON_OVER}
                      GROUP BY r.year, {who} ORDER BY pct DESC, r.year, {name}""")
        lead = _leaders(rows)
        rank(key, rows, share_of, share)
        add(key, cat, record, [(r[1], r[2]) for r in lead], cat, lead[0][0], "per cent",
            tie_value(lead, lambda r: f"{r[0]:.2f}% ({r[4]} of {races_in[r[3]]}, {r[3]})",
                      lambda r: str(r[3]), figure=f"{lead[0][0]:.2f}%", joiner=", in "),
            f"{rule}, over the completed races of the season, the Indianapolis 500 of "
            f"1950-60 counted as a race; seasons still in progress are excluded. "
            + held_by(lead, lambda r: f"{r[1]} ({r[4]} of {races_in[r[3]]}, {r[3]})")
            + "Next: "
            + pct_next(rows, lead,
                       lambda r: f"{r[1]} {r[0]:.2f}% ({r[4]} of {races_in[r[3]]}, {r[3]})")
            + ".")

    # WK-11: from the first race of a season, and the first season - the run
    # of wins from round 1, the most wins in a driver's first season, and the
    # driver form of won-on-debut-constructor. Appended after every older
    # record so none is renumbered.
    won = {}
    for rid, d in q("SELECT race_id, driver_id FROM race_entries WHERE finish_position = 1"):
        won.setdefault(rid, set()).add(d)
    by_season = {}
    for rid, year, name in run_order:
        by_season.setdefault(year, []).append((rid, name))
    unrun = {y for (y,) in q("SELECT DISTINCT year FROM races WHERE status <> 'completed'")}
    rows = []
    for year, races in by_season.items():
        for d in won.get(races[0][0], ()):
            n = 0
            while n < len(races) and d in won.get(races[n][0], ()):
                n += 1
            # A run still unbroken at the last race run of a season with
            # rounds to come is not over, and the detail says so.
            rows.append((n, names[d], d, year, races[0][1], races[n - 1][1],
                         n == len(races) and year in unrun))
    rows.sort(key=lambda r: (-r[0], r[3], r[1]))
    lead = _leaders(rows)

    def from_round_one(r):
        return (f"{race_name(r[3], r[4])} to {race_name(r[3], r[5])}"
                + (", ongoing" if r[6] else ""))

    rank("most-consecutive-wins-from-season-start", rows, lambda r: (
        f"{race_name(r[3], r[4])} to {race_name(r[3], r[5])}" + (" (ongoing)" if r[6] else "")))
    add("most-consecutive-wins-from-season-start", "drivers",
        "Most consecutive wins from the first race of a season",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "wins",
        tie_value(lead, lambda r: f"{_num(r[0])}, {from_round_one(r)}",
                  lambda r: str(r[3]), joiner=", in "),
        "The completed championship races of each season in date order "
        "(races.date_iso, then round), the Indianapolis 500 of 1950-60 included: the "
        "races a driver won from the season's first before the first they did not win, "
        "whether or not they entered it. A run stops at the season's end, and a shared "
        "drive's win counts for both drivers. "
        # One driver level with themself in two seasons has a value of years
        # only, which held_by leaves to the value; the races go here instead.
        + (held_by(lead, lambda r: f"{r[1]}, {from_round_one(r)}")
           or ("Runs: " + "; ".join(from_round_one(r) for r in lead) + ". "
               if len(lead) > 1 else ""))
        + "Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {r[0]} ({from_round_one(r)})")
        + ".")

    def first_season_wins(where):
        return q(f"""WITH f AS (SELECT e.driver_id d, MIN(r.year) y
                                  FROM race_entries e JOIN races r ON r.id = e.race_id
                                 WHERE {where} GROUP BY e.driver_id)
                     SELECT COUNT(*) n, dr.full_name, dr.id, f.y
                       FROM f JOIN race_entries e ON e.driver_id = f.d
                       JOIN races r ON r.id = e.race_id AND r.year = f.y
                       JOIN drivers dr ON dr.id = f.d
                      WHERE e.finish_position = 1
                      GROUP BY f.d ORDER BY n DESC, f.y, dr.full_name""")

    rows = first_season_wins("1")
    lead = _leaders(rows)
    lead_started = _leaders(first_season_wins(STARTED))
    same_lead = sorted(r[:4] for r in lead) == sorted(r[:4] for r in lead_started)
    rank("most-wins-in-first-season", rows, of_season)
    add("most-wins-in-first-season", "drivers", "Most wins in a driver's first season",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "wins",
        season_value(lead),
        "race_entries rows with finish_position = 1 in the first season in which the "
        "driver has a championship race entry. An entry that did not qualify or start "
        "opens that season as much as a start does, as most-race-entries counts it; "
        + ("counted from a first start instead, the leaders are the same. "
           if same_lead else
           "counted from a first start instead, the leaders would be "
           + "; ".join(f"{r[1]}, {r[3]}: {r[0]}" for r in lead_started) + ". ")
        + "A shared drive's win counts for both drivers, and a first season still being "
          "run counts the races run so far. "
        + held_by(lead, lambda r: f"{r[1]}, {r[3]}: {r[0]} of {races_in[r[3]]}")
        + "Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {r[0]} ({r[3]})", limit=2)
        + ".")

    def won_on_debut(where):
        return q(f"""WITH f AS (SELECT e.driver_id d, MIN(r.date_iso) dt
                                  FROM race_entries e JOIN races r ON r.id = e.race_id
                                 WHERE {where} GROUP BY e.driver_id)
                     SELECT dr.full_name, dr.id, r.year, r.name_used
                       FROM f JOIN race_entries e ON e.driver_id = f.d
                                                 AND e.finish_position = 1
                       JOIN races r ON r.id = e.race_id AND r.date_iso = f.dt
                       JOIN drivers dr ON dr.id = f.d
                      GROUP BY f.d ORDER BY r.date_iso, dr.full_name""")

    rows = won_on_debut("1")
    started_rows = won_on_debut(STARTED)
    members("won-on-debut-driver", [(r[0], r[1], race_name(r[2], r[3])) for r in rows])
    add("won-on-debut-driver", "drivers", "Won on championship debut",
        [(r[0], r[1]) for r in rows], "drivers", len(rows), "drivers",
        _plural(len(rows), "driver"),
        "A driver whose earliest race_entries row, by races.date_iso, is in a race they "
        "won, as won-on-debut-constructor counts a constructor; a shared drive's win "
        "counts. " + "; ".join(f"{r[0]}: {race_name(r[2], r[3])}" for r in rows)
        + f". The {race_name(*q('SELECT year, name_used FROM races WHERE date_iso = ?', first_race)[0])} "
          "was the championship's first race, at which every driver in it debuted. An "
          "entry that did not qualify or start is a debut too; "
        + ("counted from a first start instead, the list is the same."
           if sorted(rows) == sorted(started_rows) else
           "counted from a first start instead, the list would be "
           + "; ".join(f"{r[0]}: {race_name(r[2], r[3])}" for r in started_rows) + "."))

    # WK-12: the 'before first' and 'without' tables. For drivers, the most
    # entries before a first pole, fastest lap, podium or points finish, and
    # the most without each, counted as most-entries-before-first-win and
    # most-entries-without-a-win count; for constructors, the most Grands
    # Prix entered before a first win and without a pole or a podium,
    # counted as most-races-without-a-win-constructor counts. Appended after
    # every older record so none is renumbered. Walked in Python over one
    # read of the entries, so an entry whose outcome is not held - a NULL
    # points figure - leaves its holder unplaced rather than read as nothing
    # scored. Where Wikipedia's lists gave another figure on the day,
    # data/harvest.py RECORDS_LIST_READINGS files it in `discrepancies`.
    ENTRY = ("driver", "team", "race", "year", "gp", "date", "started", "pole", "fl", "pos",
             "points")
    walk = [dict(zip(ENTRY, r), i=i) for i, r in enumerate(q(f"""
        SELECT e.driver_id, e.constructor_id, e.race_id, r.year, r.name_used, r.date_iso,
               {STARTED}, e.pole, e.fastest_lap, e.finish_position, e.points
          FROM race_entries e JOIN races r ON r.id = e.race_id
         ORDER BY r.date_iso, r.round, e.id"""))]
    TESTS = {
        "win": (lambda x: x["pos"] == 1, None),
        "pole": (lambda x: x["pole"] == 1, None),
        "fastest lap": (lambda x: x["fl"] == 1, None),
        "podium": (lambda x: x["pos"] is not None and x["pos"] <= 3, None),
        "points": (lambda x: x["points"] is not None and x["points"] > 0,
                   lambda x: x["points"] is None),
    }

    def before_first(who, what):
        """(n, name, id, started, year, Grand Prix, unplaced) for every holder
        of `who` with a `what`, most first: n is the entries - for a
        constructor, the distinct races entered - dated before the first race
        in which it had one, `started` the same with a car that started.
        `unplaced` counts the holders whose first could be earlier than it
        reads, an entry before it having no outcome held."""
        hit, unknown = TESTS[what]
        first = {}
        for x in walk:
            if x[who] is not None and hit(x) and x[who] not in first:
                first[x[who]] = x
        seen, unplaced = {}, set()
        for x in walk:
            f = first.get(x[who])
            if f is None or x["date"] >= f["date"]:
                continue
            if unknown and unknown(x):
                unplaced.add(x[who])
            n, s = seen.setdefault(x[who], (set(), set()))
            n.add(x["race"] if who == "team" else x["i"])
            if x["started"]:
                s.add(x["race"] if who == "team" else x["i"])
        label = names if who == "driver" else team_names
        rows = sorted(((len(seen.get(k, ((), ()))[0]), label[k], k,
                        len(seen.get(k, ((), ()))[1]), f["year"], f["gp"])
                       for k, f in first.items() if k not in unplaced),
                      key=lambda r: (-r[0], r[1]))
        return rows, len(unplaced)

    def without(who, what):
        """(n, name, id, started, first year, last year) for every holder of
        `who` with no `what` in any entry, most first, counted as
        before_first() counts; a holder with an entry whose outcome is not
        held is unplaced, and counted in the second value."""
        hit, unknown = TESTS[what]
        seen, struck, unplaced = {}, set(), set()
        for x in walk:
            k = x[who]
            if k is None:
                continue
            if hit(x):
                struck.add(k)
            if unknown and unknown(x):
                unplaced.add(k)
            n, s, years = seen.setdefault(k, (set(), set(), set()))
            n.add(x["race"] if who == "team" else x["i"])
            if x["started"]:
                s.add(x["race"] if who == "team" else x["i"])
            years.add(x["year"])
        label = names if who == "driver" else team_names
        rows = sorted(((len(v[0]), label[k], k, len(v[1]), min(v[2]), max(v[2]))
                       for k, v in seen.items() if k not in struck | unplaced),
                      key=lambda r: (-r[0], r[1]))
        return rows, len(unplaced - struck)

    def unplaced_note(n, who):
        return (f"{_plural(n, who)} with an entry whose points are not held (NULL) "
                f"{'is' if n == 1 else 'are'} not placed, since that entry may have scored. "
                if n else "")

    for key, record, what, noun, rule in (
        ("most-entries-before-first-pole", "Most race entries before a first pole position",
         "pole", "pole position", "pole = 1, the driver the season record credits with "
                                  "pole, as drivers.poles counts it"),
        ("most-entries-before-first-fastest-lap", "Most race entries before a first fastest lap",
         "fastest lap", "fastest lap",
         "fastest_lap = 1; a fastest lap shared with another driver counts"),
        ("most-entries-before-first-podium", "Most race entries before a first podium finish",
         "podium", "podium finish", "finish_position 1, 2 or 3"),
        ("most-entries-before-first-points", "Most race entries before a first points finish",
         "points", "points finish",
         "race_entries.points above 0, which takes in a 1950s point for fastest lap alone and "
         "a share of a shared drive's points; an entry paid nothing reads 0 (DA-36)"),
    ):
        rows, unplaced = before_first("driver", what)
        lead = _leaders(rows)
        rank(key, rows, lambda r: f"before the {race_name(r[4], r[5])}")
        add(key, "drivers", record, [(r[1], r[2]) for r in lead], "drivers", lead[0][0],
            "entries",
            (f"{_num(lead[0][0])}, before the {race_name(lead[0][4], lead[0][5])}"
             if len(lead) == 1 else f"{_num(lead[0][0])} each"),
            f"For every driver with a {noun}: the race_entries rows dated before the "
            f"driver's first entry with {rule}. Failures to qualify or start are entries, "
            "as most-entries-before-first-win counts them. "
            + "; ".join(f"{r[1]}: {_num(r[0])} entries, {_num(r[3])} of them starts, before "
                        f"the {race_name(r[4], r[5])}" for r in lead) + ". "
            + unplaced_note(unplaced, "driver")
            + "Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {_num(r[0])} "
                                                         f"({race_name(r[4], r[5])})") + ".")

    for key, record, what, rule in (
        ("most-entries-without-a-pole", "Most race entries without a pole position", "pole",
         "pole = 1, the credit drivers.poles counts"),
        ("most-entries-without-a-fastest-lap", "Most race entries without a fastest lap",
         "fastest lap", "fastest_lap = 1, a shared fastest lap included"),
        ("most-entries-without-a-podium", "Most race entries without a podium finish",
         "podium", "finish_position 1, 2 or 3"),
        ("most-entries-without-points", "Most race entries without a points finish", "points",
         "race_entries.points above 0; an entry paid nothing reads 0 (DA-36)"),
    ):
        rows, unplaced = without("driver", what)
        lead = _leaders(rows)
        rank(key, rows, lambda r: years(r[4], r[5]))
        add(key, "drivers", record, [(r[1], r[2]) for r in lead], "drivers", lead[0][0],
            "entries", _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
            "A driver's race_entries rows, failures to qualify or start included, as "
            f"most-entries-without-a-win counts them, for every driver none of whose entries "
            f"has {rule}. A driver still racing can end it. "
            + "; ".join(f"{r[1]}: {_num(r[0])} entries, {_num(r[3])} starts, {r[4]}-{r[5]}"
                        for r in lead) + ". "
            + unplaced_note(unplaced, "driver")
            + "Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {_num(r[0])}") + ".")

    rows, _ = before_first("team", "win")
    lead = _leaders(rows)
    rank("most-races-before-first-win-constructor", rows, lambda r: f"before the {race_name(r[4], r[5])}")
    add("most-races-before-first-win-constructor", "constructors",
        "Most Grands Prix entered before a first win by a constructor",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "races",
        (f"{_num(lead[0][0])}, before the {race_name(lead[0][4], lead[0][5])}"
         if len(lead) == 1 else f"{_num(lead[0][0])} each"),
        "For every constructor id with a win: the distinct races with a race_entries row "
        "under it dated before its first finish_position = 1. Counted by constructor id, as "
        "constructors.wins is, lineage not merged: an id is mostly one name but can span "
        "several - constructors.notes says where - and a win under an earlier id of the "
        "same team does not end this one. "
        + "; ".join(f"{r[1]}: {_num(r[0])} races, {_num(r[3])} of them with a car that "
                    f"started, before the {race_name(r[4], r[5])}" for r in lead) + ". "
        + "Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {_num(r[0])} "
                                                     f"({race_name(r[4], r[5])})") + ".")

    for key, record, what, rule in (
        ("most-races-without-a-pole-constructor",
         "Most Grands Prix entered without a pole position by a constructor", "pole",
         "pole = 1"),
        ("most-races-without-a-podium-constructor",
         "Most Grands Prix entered without a podium finish by a constructor", "podium",
         "finish_position 1, 2 or 3"),
    ):
        rows, _ = without("team", what)
        lead = _leaders(rows)
        rank(key, rows, lambda r: years(r[4], r[5]))
        add(key, "constructors", record, [(r[1], r[2]) for r in lead], "constructors",
            lead[0][0], "races",
            (f"{_num(lead[0][0])}, {lead[0][4]}-{lead[0][5]}" if len(lead) == 1
             else f"{_num(lead[0][0])} each"),
            f"Distinct races with a race_entries row under the constructor id and no entry "
            f"under it with {rule}, as most-races-without-a-win-constructor counts them. "
            "Lineage is not merged: an id is mostly one name but can span several - "
            f"constructors.notes says where - and a {what} under another id of the same team "
            "does not end this one. "
            + "; ".join(f"{r[1]}: {_num(r[0])} races, {_num(r[3])} of them with a car that "
                        f"started, {r[4]}-{r[5]}" for r in lead) + ". "
            + "Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {_num(r[0])} "
                                                         f"({r[4]}-{r[5]})") + ".")

    # WK-14: the shape of a championship career - the most drivers' titles
    # with one constructor and the drivers' titles counted by constructor,
    # the fewest and most seasons before a first title, and the largest gap
    # between two titles, a driver's and a constructor's. Appended after
    # every older record so none is renumbered. A drivers' title is credited
    # to every constructor under whose id the champion scored points in
    # race_entries that season, so a champion who scored for two counts for
    # both; a title-season entry of the champion's whose points are not held
    # stops the build, since it could be the one that scored, as does a
    # scoring entry with no constructor id. Where
    # Wikipedia's lists gave another figure on the day, data/harvest.py
    # RECORDS_LIST_READINGS files it in `discrepancies`.
    title_teams, split = {}, []
    for year, did in q("""SELECT year, drivers_champion FROM seasons
                           WHERE drivers_champion IS NOT NULL ORDER BY year"""):
        scored = q("""SELECT e.constructor_id, SUM(e.points), SUM(e.points IS NULL)
                        FROM race_entries e JOIN races r ON r.id = e.race_id
                       WHERE r.year = ? AND e.driver_id = ?
                       GROUP BY e.constructor_id ORDER BY e.constructor_id""", year, did)
        credited = [r for r in scored if r[1] is not None and r[1] > 0]
        # An entry with no constructor id that scored, or might have, has no
        # constructor to credit, and is refused like an entry with no points.
        if (any(r[2] for r in scored) or not credited
                or any(r[0] is None for r in credited)):
            raise SystemExit(f"records: {names[did]}'s {year} title cannot be credited to a "
                             "constructor - an entry's points or constructor are not held, "
                             "or none scored")
        title_teams[year] = (did, [r[0] for r in credited])
        if len(credited) > 1:
            split.append(f"{year}, {names[did]}: " + ", ".join(
                f"{team_names[r[0]]} {_num(r[1])} points" for r in credited))
    credit = ("A title is credited to every constructor under whose id the champion scored "
              "points in race_entries in the title season, counted by constructor id, lineage "
              "not merged"
              + (", so a champion who scored for two counts for both: " + "; ".join(split)
                 if split else "; a champion who scored for two would count for both") + ". ")
    by_pair, by_team = {}, {}
    for year, (did, teams) in title_teams.items():
        for k in teams:
            by_pair.setdefault((did, k), []).append(year)
            by_team.setdefault(k, []).append(year)

    rows = sorted(((len(ys), names[d], d, team_names[k], ys) for (d, k), ys in by_pair.items()),
                  key=lambda r: (-r[0], r[1], r[4]))
    lead = _leaders(rows)
    rank("most-drivers-titles-with-one-constructor", rows,
         lambda r: f"with {r[3]}, {', '.join(map(str, r[4]))}")
    add("most-drivers-titles-with-one-constructor", "drivers",
        "Most drivers' championships with one constructor", [(r[1], r[2]) for r in lead],
        "drivers", lead[0][0], "titles",
        tie_value(lead, lambda r: f"{_num(r[0])}, with {r[3]}", lambda r: r[3],
                  joiner=", with "),
        "seasons.drivers_champion counted per driver and constructor. " + credit
        + "; ".join(f"{r[1]} with {r[3]}: {', '.join(map(str, r[4]))}" for r in lead) + ". "
        + "Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {r[0]} with {r[3]}") + ".")

    rows = sorted(((len(ys), team_names[k], k, ys) for k, ys in by_team.items()),
                  key=lambda r: (-r[0], r[1]))
    lead = _leaders(rows)
    rank("most-drivers-titles-by-constructor", rows, lambda r: ", ".join(map(str, r[3])))
    add("most-drivers-titles-by-constructor", "constructors",
        "Most drivers' championships won with a constructor", [(r[1], r[2]) for r in lead],
        "constructors", lead[0][0], "titles",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        f"seasons.drivers_champion over the {decided} decided championships, each title "
        "counted for the champion's constructor. " + credit
        + "; ".join(f"{r[1]}: {', '.join(map(str, r[3]))}" for r in lead) + ". "
        + "Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {r[0]}") + ".")

    entered = {}
    for did, year in q("""SELECT DISTINCT e.driver_id, r.year FROM race_entries e
                           JOIN races r ON r.id = e.race_id WHERE e.driver_id IS NOT NULL"""):
        entered.setdefault(did, set()).add(year)
    first_title = {}
    for year, (did, _) in title_teams.items():
        first_title.setdefault(did, year)
    # (seasons, name, id, first season, first title)
    rows = [(len({y for y in entered[d] if y <= t}), names[d], d, min(entered[d]), t)
            for d, t in first_title.items()]
    seasons_rule = ("For every drivers' champion: the seasons in which race_entries holds an "
                    "entry for the driver, from the first to the season of the first title, "
                    "that one included. A season not entered is not counted, and one entered "
                    "for a single race is. ")
    from_lo = sorted((r for r in rows if r[3] == lo), key=lambda r: r[4])
    rows_f = sorted((r for r in rows if r[3] > lo), key=lambda r: (r[0], r[4]))
    lead = _leaders(rows_f, biggest=False)
    rank("fewest-seasons-before-first-title", rows_f, lambda r: years(r[3], r[4]),
         biggest=False)
    add("fewest-seasons-before-first-title", "drivers",
        "Fewest seasons before a first drivers' championship", [(r[1], r[2]) for r in lead],
        "drivers", lead[0][0], "seasons",
        (f"{_num(lead[0][0])}, {lead[0][3]}-{lead[0][4]}" if len(lead) == 1
         else f"{_num(lead[0][0])} each"),
        seasons_rule
        + (f"Left out: the drivers whose first season was {lo}, the championship's first, "
           "in which every driver was in a first championship season - "
           + ", ".join(f"{r[1]} ({r[0]}, champion {r[4]})" for r in from_lo) + ". "
           if from_lo else "")
        + "; ".join(f"{r[1]}: {r[3]}-{r[4]}" for r in lead) + ". "
        + "Next: " + pct_next(rows_f, lead, lambda r: f"{r[1]} {r[0]} ({r[3]}-{r[4]})") + ".")

    rows = sorted(rows, key=lambda r: (-r[0], r[4]))
    lead = _leaders(rows)
    rank("most-seasons-before-first-title", rows, lambda r: years(r[3], r[4]))
    add("most-seasons-before-first-title", "drivers",
        "Most seasons before a first drivers' championship", [(r[1], r[2]) for r in lead],
        "drivers", lead[0][0], "seasons",
        (f"{_num(lead[0][0])}, {lead[0][3]}-{lead[0][4]}" if len(lead) == 1
         else f"{_num(lead[0][0])} each"),
        seasons_rule
        + "; ".join(f"{r[1]}: {r[3]}-{r[4]}" for r in lead) + ". "
        + "Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {r[0]} ({r[3]}-{r[4]})") + ".")

    for key, col, record, label, rule in (
        ("largest-gap-between-drivers-titles", "drivers_champion",
         "Largest gap between two drivers' championships", names,
         "seasons.drivers_champion, for every driver with two titles or more"),
        ("largest-gap-between-constructors-titles", "constructors_champion",
         "Largest gap between two constructors' championships", team_names,
         "seasons.constructors_champion, for every constructor with two titles or more, "
         "counted by constructor id as most-constructors-titles counts it, lineage not "
         "merged"),
    ):
        held = {}
        for year, k in q(f"SELECT year, {col} FROM seasons WHERE {col} IS NOT NULL "
                         "ORDER BY year"):
            held.setdefault(k, []).append(year)
        decided_years = sorted(y for ys in held.values() for y in ys)
        # (seasons between, name, id, one title, the next)
        rows = sorted(((sum(1 for y in decided_years if a < y < b), label[k], k, a, b)
                       for k, ys in held.items() for a, b in zip(ys, ys[1:])),
                      key=lambda r: (-r[0], r[3], r[1]))
        lead = _leaders(rows)
        table = "drivers" if col == "drivers_champion" else "constructors"
        rank(key, rows, lambda r: f"{r[3]} to {r[4]}")
        add(key, table, record, [(r[1], r[2]) for r in lead], table,
            lead[0][0], "seasons",
            tie_value(lead, lambda r: f"{_num(r[0])}, {r[3]} to {r[4]}",
                      lambda r: f"{r[3]} to {r[4]}"),
            f"{rule}: the decided championships between one title and the next, neither "
            "counted, so titles in successive seasons are a gap of 0. "
            + "; ".join(f"{r[1]}: champion in {r[3]} and next in {r[4]}" for r in lead) + ". "
            + "Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {r[0]} ({r[3]} to {r[4]})")
            + ".")

    # WK-15: the constructor forms - one-twos in a season and in a row,
    # fastest laps in total, in a season and in a row, podiums in a season
    # and without a win - and the two front-row lockouts the ruling on WK-08
    # (#643) set: one on the starting grid, race_entries.grid 1 and 2 to one
    # constructor id, and one on qualifying, qualifying.position 1 and 2.
    # Appended after every older record so none is renumbered. Counted by
    # constructor id, lineage not merged, as the constructor records above
    # are. Where Wikipedia's constructor list gave another figure on the day,
    # data/harvest.py RECORDS_LIST_READINGS files it in `discrepancies`.
    def team_season(where, count="COUNT(DISTINCT e.race_id)"):
        """(n, name, id, year) per constructor per season, most first."""
        return q(f"""SELECT {count} n, c.name, c.id, r.year
                       FROM race_entries e JOIN races r ON r.id = e.race_id
                       JOIN constructors c ON c.id = e.constructor_id
                      WHERE {where}
                      GROUP BY r.year, c.id ORDER BY n DESC, r.year, c.name""")

    def team_season_detail(rule, rows, lead, noun):
        return (f"{rule}. " + "; ".join(f"{r[1]}, {r[3]}: {_plural(r[0], noun)} in the "
                                        f"{races_in[r[3]]} races" for r in lead)
                + ". Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {r[0]} ({r[3]})") + ".")

    one_two = ("e.finish_position = 1 AND EXISTS (SELECT 1 FROM race_entries b "
               "WHERE b.race_id = e.race_id AND b.finish_position = 2 "
               "AND b.constructor_id = e.constructor_id)")
    rows = team_season(one_two)
    lead = _leaders(rows)
    rank("most-one-two-finishes-in-a-season", rows, of_season)
    add("most-one-two-finishes-in-a-season", "constructors", "Most one-two finishes in a season",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "races", season_value(lead),
        team_season_detail("Races per constructor per season in which the same constructor id "
                           "holds both first and second place, as most-one-two-finishes counts "
                           "them", rows, lead, "one-two"))

    def every_run(where, best):
        """{constructor id: [(start, end)]}: every run of `best` consecutive
        completed races, walked as streak() walks them, so a holder with
        several record-length runs is shown with each, not with its first."""
        hit = {}
        for rid, k in q(f"""SELECT e.race_id, e.constructor_id FROM race_entries e
                            WHERE {where} AND e.constructor_id IS NOT NULL"""):
            hit.setdefault(rid, set()).add(k)
        going, found = {}, {}
        for rid, year, name in run_order + [(None, None, None)]:
            now = hit.get(rid, set())
            for k in [k for k in going if k not in now]:
                n, start, end = going.pop(k)
                if n == best:
                    found.setdefault(k, []).append((start, end))
            for k in now:
                n, start, _ = going.get(k, (0, (year, name), None))
                going[k] = (n + 1, start, (year, name))
        return found

    def team_run(key, record, where, rule):
        best, holders = streak(where, "e.constructor_id")
        runs = every_run(where, best)
        span = lambda r: f"{race_name(*r[0])} to {race_name(*r[1])}"      # noqa: E731
        value = (f"{best}, {span(runs[holders[0][0]][0])}"
                 if len(holders) == 1 and len(runs[holders[0][0]]) == 1
                 else f"{best}, in {len(runs[holders[0][0]])} runs" if len(holders) == 1
                 else f"{best} each")
        rank_runs(key, where, "e.constructor_id")
        add(key, "constructors", record, [(team_names[h[0]], h[0]) for h in holders],
            "constructors", best, "races", value,
            f"{rule} Every completed championship race in date order, the Indianapolis 500 "
            "of 1950-60 included; a run carries over a winter and ends at the first race "
            "that does not extend it, entered or not. Every run of that length: "
            + "; ".join(f"{team_names[h[0]]}, " + ", ".join(span(r) for r in runs[h[0]])
                        for h in holders) + ".")

    team_run("most-consecutive-one-two-finishes", "Most consecutive one-two finishes", one_two,
             "The same constructor id holding both first and second place, as "
             "most-one-two-finishes counts it.")

    # A fastest lap two drivers of one constructor shared counts once for it,
    # as a one-two counts once among its wins; shared with another
    # constructor's driver, it counts for each.
    rows = q("""SELECT COUNT(DISTINCT e.race_id) n, c.name, c.id, COUNT(*) k
                  FROM race_entries e JOIN constructors c ON c.id = e.constructor_id
                 WHERE e.fastest_lap = 1
                 GROUP BY c.id ORDER BY n DESC, c.name""")
    lead = _leaders(rows)
    doubled = [r for r in lead if r[3] > r[0]]
    rank("most-constructor-fastest-laps", rows)
    add("most-constructor-fastest-laps", "constructors", "Most fastest laps by a constructor",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "fastest laps",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "Distinct races with a fastest_lap = 1 entry under the constructor id, so a fastest "
        "lap two of its drivers shared counts once, and one shared with another constructor's "
        "driver counts for each. An Indianapolis 500 fastest lap of 1950-60 under no "
        "constructor id counts for none. "
        + "".join(f"{r[1]}: {_plural(r[3], 'fastest-lap credit')} in {r[0]} races. "
                  for r in doubled)
        + f"Next: {pct_next(rows, lead, lambda r: f'{r[1]} {_num(r[0])}')}.")

    rows = team_season("e.fastest_lap = 1")
    lead = _leaders(rows)
    rank("most-constructor-fastest-laps-in-a-season", rows, of_season)
    add("most-constructor-fastest-laps-in-a-season", "constructors",
        "Most fastest laps in a season by a constructor", [(r[1], r[2]) for r in lead],
        "constructors", lead[0][0], "fastest laps", season_value(lead),
        team_season_detail("Distinct races with a fastest_lap = 1 entry per constructor per "
                           "season, as most-constructor-fastest-laps counts them", rows, lead,
                           "fastest lap"))

    team_run("most-consecutive-constructor-fastest-laps",
             "Most consecutive fastest laps by a constructor", "e.fastest_lap = 1",
             "A fastest_lap = 1 entry under the constructor id; a shared fastest lap counts.")

    places = """SELECT DISTINCT race_id, finish_position, constructor_id FROM race_entries
                 WHERE finish_position <= 3 AND constructor_id IS NOT NULL"""
    rows = q(f"""SELECT COUNT(*) n, c.name, c.id, r.year FROM ({places}) p
                   JOIN races r ON r.id = p.race_id JOIN constructors c ON c.id = p.constructor_id
                  GROUP BY r.year, c.id ORDER BY n DESC, r.year, c.name""")
    lead = _leaders(rows)
    rank("most-constructor-podiums-in-a-season", rows,
         lambda r: of_season(r, "from"))
    add("most-constructor-podiums-in-a-season", "constructors",
        "Most podium places in a season by a constructor", [(r[1], r[2]) for r in lead],
        "constructors", lead[0][0], "podiums",
        tie_value(lead, lambda r: f"{_num(r[0])} in the {races_in[r[3]]} races of {r[3]}",
                  lambda r: str(r[3]), joiner=", in "),
        team_season_detail("Places on the podium per constructor per season, as "
                           "most-constructor-podiums counts them: a double podium counts twice "
                           "and a shared drive once", rows, lead, "podium place"))

    rows = q(f"""SELECT COUNT(*) n, c.name, c.id, MIN(r.year), MAX(r.year) FROM ({places}) p
                   JOIN races r ON r.id = p.race_id JOIN constructors c ON c.id = p.constructor_id
                  WHERE NOT EXISTS (SELECT 1 FROM race_entries w WHERE w.constructor_id = c.id
                                       AND w.finish_position = 1)
                  GROUP BY c.id ORDER BY n DESC, c.name""")
    lead = _leaders(rows)
    rank("most-constructor-podiums-without-a-win", rows, lambda r: years(r[3], r[4]))
    add("most-constructor-podiums-without-a-win", "constructors",
        "Most podium places by a constructor without a win", [(r[1], r[2]) for r in lead],
        "constructors", lead[0][0], "podiums",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "Places on the podium, as most-constructor-podiums counts them, for every constructor "
        "id with no finish_position = 1 entry. Lineage is not merged: an id is mostly one name "
        "but can span several - constructors.notes says where - and a win under another id of "
        "the same team does not end this one. A constructor still racing can end it. "
        + "; ".join(f"{r[1]}: {_plural(r[0], 'podium place')}, the first in {r[3]} and the "
                    f"last in {r[4]}" for r in lead)
        + ". Next: " + pct_next(rows, lead, lambda r: f"{r[1]} {_num(r[0])}") + ".")

    rows = q("""SELECT COUNT(DISTINCT a.race_id) n, c.name, c.id
                  FROM race_entries a
                  JOIN race_entries b ON b.race_id = a.race_id AND b.grid = 2
                                     AND b.constructor_id = a.constructor_id
                  JOIN constructors c ON c.id = a.constructor_id
                 WHERE a.grid = 1
                 GROUP BY c.id ORDER BY n DESC, c.name""")
    lead = _leaders(rows)
    rank("most-front-row-lockouts", rows)
    add("most-front-row-lockouts", "constructors", "Most front-row lockouts on the grid",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "races",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "Races in which the same constructor id holds race_entries.grid 1 and 2, the first two "
        "slots of the starting grid, as the ruling on WK-08 (#643) defines a lockout on the "
        "grid; one on qualifying is most-qualifying-one-twos. The grid is where the cars "
        "started, after any penalty, so a car that qualified on the front row and started "
        "elsewhere does not count. Until the 1973 German Grand Prix a front row could be two, "
        "three or four cars wide, as Wikipedia's List of Formula One constructor records "
        "notes; the record counts the first two slots throughout. "
        f"Next: {pct_next(rows, lead, lambda r: f'{r[1]} {_num(r[0])}')}.")

    held_q = q("""SELECT COUNT(*) FROM races r WHERE r.status = 'completed'
                    AND (SELECT COUNT(DISTINCT q.position) FROM qualifying q
                          WHERE q.race_id = r.id AND q.position IN (1, 2)) = 2""")[0][0]
    rows = q("""SELECT COUNT(DISTINCT a.race_id) n, c.name, c.id
                  FROM qualifying a
                  JOIN qualifying b ON b.race_id = a.race_id AND b.position = 2
                                   AND b.constructor_id = a.constructor_id
                  JOIN constructors c ON c.id = a.constructor_id
                 WHERE a.position = 1
                 GROUP BY c.id ORDER BY n DESC, c.name""")
    lead = _leaders(rows)
    rank("most-qualifying-one-twos", rows)
    add("most-qualifying-one-twos", "constructors", "Most one-two finishes in qualifying",
        [(r[1], r[2]) for r in lead], "constructors", lead[0][0], "races",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "Races in which the same constructor id holds qualifying.position 1 and 2, as the "
        "ruling on WK-08 (#643) defines a lockout in qualifying; the starting grid's is "
        "most-front-row-lockouts, which a grid penalty can make differ from this. "
        + (f"The qualifying table holds a first and second place for every one of the "
           f"{completed} completed races" if held_q == completed else
           f"The qualifying table holds a first and second place for {held_q} of the "
           f"{completed} completed races, and the record covers those")
        + ". An Indianapolis 500 of 1950-60 under no constructor id counts for none. "
        f"Next: {pct_next(rows, lead, lambda r: f'{r[1]} {_num(r[0])}')}.")

    # WK-17: the points-per-race families - career points, points finishes
    # and the longest run of them, the youngest and oldest scorer, and the
    # most points without a win. Appended after every older record so none is
    # renumbered. A points finish is a race_entries row with points above 0,
    # as most-entries-before-first-points has it; an unpaid entry reads 0
    # (DA-36). Points are summed as they were awarded in each season, never
    # rescaled to one system. Where Wikipedia's driver list gave another
    # figure on the day, data/harvest.py RECORDS_LIST_READINGS files it in
    # `discrepancies`.
    def unheld_note(tables, effect):
        """A sentence naming the drivers with a NULL points row in `tables`,
        and what that does to the figure; empty when there are none."""
        n = q("SELECT COUNT(DISTINCT driver_id) FROM ("
              + " UNION ".join(f"SELECT driver_id FROM {t} WHERE points IS NULL" for t in tables)
              + ")")[0][0]
        return (f" {_plural(n, 'driver')} with a row whose points are not held (NULL) "
                f"{'is' if n == 1 else 'are'} {effect}." if n else "")

    sum_note = unheld_note(("race_entries", "sprint_results"),
                           "counted on the points that are held, so may read low")
    race_note = unheld_note(("race_entries",),
                            "counted on the entries whose points are held, so may read low")
    age_note = unheld_note(("race_entries",),
                           "placed on the entries whose points are held, so the record may "
                           "not be the youngest or oldest such driver")
    career = """SELECT x.driver_id, TOTAL(x.points) p FROM (
                    SELECT driver_id, points FROM race_entries
                    UNION ALL SELECT driver_id, points FROM sprint_results) x
                 GROUP BY x.driver_id"""
    career_rule = ("race_entries.points and sprint_results.points summed per driver, the "
                   "count DA-42 holds a stored drivers.career_points against: each "
                   "season's points as they were awarded, so a career across two scoring "
                   "systems adds unlike points, not rescaled to one; a score the best-results "
                   "rule dropped from a championship total is counted, as is a shared drive's "
                   "share")
    # A points figure without thousands separators, as the discrepancy rows
    # show one, and to two places, since the records hold a seventh as 0.14.
    pts = lambda v: _points_text(round(v, 2))                             # noqa: E731
    rows = q(f"""SELECT c.p, d.full_name, d.id FROM ({career}) c
                   JOIN drivers d ON d.id = c.driver_id
                  WHERE c.p > 0 ORDER BY c.p DESC, d.full_name""")
    lead = _leaders(rows)
    rank("most-career-points", rows, figure=lambda r: pts(r[0]))
    add("most-career-points", "drivers", "Most career points",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "points",
        pts(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        f"{career_rule}.{sum_note} Next: {pct_next(rows, lead, lambda r: f'{r[1]} {pts(r[0])}')}.")

    def points_races(scored):
        return q(f"""SELECT COUNT(DISTINCT x.race_id) n, d.full_name, d.id
                       FROM ({scored}) x JOIN drivers d ON d.id = x.driver_id
                      GROUP BY d.id ORDER BY n DESC, d.full_name""")

    in_race = "SELECT race_id, driver_id FROM race_entries WHERE points > 0"
    rows = points_races(in_race)
    lead = _leaders(rows)
    # A Grand Prix weekend scored in the sprint alone is not a points finish
    # here, as it is not in most-consecutive-points-finishes; Wikipedia's
    # table of points-scoring races counts one, so the detail gives that
    # count beside the record's.
    weekend = points_races(f"{in_race} UNION SELECT race_id, driver_id FROM sprint_results "
                           "WHERE points > 0")
    lead_weekend = _leaders(weekend)
    rank("most-points-finishes", rows)
    add("most-points-finishes", "drivers", "Most points finishes",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "races",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "Distinct races in which one of the driver's race_entries rows has points above 0, "
        "which takes in a 1950s point for fastest lap alone and a share of a shared drive's "
        "points; an entry paid nothing reads 0 (DA-36). A sprint is not a Grand Prix, so a "
        "weekend that scored in the sprint alone is not counted; counted with those, the "
        "lead would be " + "; ".join(f"{r[1]} {_num(r[0])}" for r in lead_weekend)
        + f".{race_note} Next: {pct_next(rows, lead, lambda r: f'{r[1]} {_num(r[0])}')}.")

    best, holders = streak("e.points > 0")
    rank_runs("most-consecutive-points-finishes", "e.points > 0")
    add("most-consecutive-points-finishes", "drivers", "Most consecutive points finishes",
        [(names[h[0]], h[0]) for h in holders], "drivers", best, "races",
        run_value(best, holders),
        run_detail("Races in which the driver has a race_entries row with points above 0, as "
                   "most-points-finishes counts them; a race missed breaks the run, and a "
                   "sprint's points do not extend it." + race_note, holders, names))

    for key, record, biggest in (
        ("youngest-points-scorer", "Youngest driver to score points", False),
        ("oldest-points-scorer", "Oldest driver to score points", True),
    ):
        by_age(key, record, "e.points > 0", biggest, "scored points",
               "That is race_entries.points above 0, a 1950s point for fastest lap alone and "
               "a shared drive's share included; a sprint's points are not a race entry's "
               "and are not read." + age_note + " ")

    rows = q(f"""SELECT c.p, d.full_name, d.id FROM ({career}) c
                   JOIN drivers d ON d.id = c.driver_id
                  WHERE c.p > 0 AND d.wins = 0 ORDER BY c.p DESC, d.full_name""")
    lead = _leaders(rows)
    rank("most-points-without-a-win", rows, figure=lambda r: pts(r[0]))
    add("most-points-without-a-win", "drivers", "Most career points without a win",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "points",
        pts(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "Career points as most-career-points counts them, race and sprint, for every driver "
        "whose drivers.wins is 0. A sprint win is not a Grand Prix win and does not end it; "
        f"a Grand Prix win would, and a driver still racing may yet take one.{sum_note} "
        f"Next: {pct_next(rows, lead, lambda r: f'{r[1]} {pts(r[0])}')}.")

    # WK-18: the 'other' tables of the two lists that the race records can
    # derive - wins, poles and podiums with the most constructors and at the
    # most circuits, the longest span of a career, and the most places gained
    # in a race. Appended after every older record so none is renumbered.
    # Races as championship leader (WK-23) and the team-mate pairs (WK-25),
    # both below, were split from WK-18 on its reread into items of their
    # own, as was the worst finishing position, which needs a car running at the flag told from a
    # classified retirement. Where Wikipedia's driver list gave another figure on the
    # day, data/harvest.py RECORDS_LIST_READINGS files it in `discrepancies`.
    def most_distinct(where, col, label, join, first="MIN(r.date_iso)"):
        """(n, driver, id, [labels]) for every driver with an entry meeting
        `where`, n the distinct `col` among those entries and the labels in
        the order the driver first met it under each, most first."""
        seen = {}
        for did, name, lab, _ in q(f"""SELECT d.id, d.full_name, {label}, {first} f
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN drivers d ON d.id = e.driver_id {join}
                 WHERE {where} AND {col} IS NOT NULL
                 GROUP BY d.id, {col} ORDER BY d.id, f, {label}"""):
            seen.setdefault((did, name), []).append(lab)
        return sorted(((len(v), k[1], k[0], v) for k, v in seen.items()),
                      key=lambda r: (-r[0], r[1]))

    for what, where, rule in (
        ("win", "e.finish_position = 1",
         "race_entries rows with finish_position = 1, a shared drive counted for both drivers"),
        ("pole", "e.pole = 1",
         "race_entries rows with pole = 1, the driver the season record credits with pole, as "
         "drivers.poles counts them"),
        ("podium", "e.finish_position <= 3",
         "race_entries rows classified first, second or third, as drivers.podiums counts them"),
    ):
        unit = {"win": "wins", "pole": "poles", "podium": "podiums"}[what]
        record = {"win": "Grand Prix wins", "pole": "Pole positions",
                  "podium": "Podium finishes"}[what]
        rows = most_distinct(where, "e.constructor_id", "c.name",
                             "JOIN constructors c ON c.id = e.constructor_id")
        lead = _leaders(rows)
        # An entry under no constructor id cannot name one: said where any
        # such entry meets the rule, so a reader knows what the count leaves.
        unteamed, at_indy = q(f"""SELECT COUNT(*), TOTAL(r.gp_id = 'indianapolis-500')
                                    FROM race_entries e JOIN races r ON r.id = e.race_id
                                   WHERE {where} AND e.constructor_id IS NULL""")[0]
        rank(f"most-constructors-with-a-{what}", rows, lambda r: ", ".join(r[3]))
        add(f"most-constructors-with-a-{what}", "drivers",
            f"{record} with the most constructors",
            [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "constructors",
            _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
            f"Distinct constructor ids among a driver's {rule}. A constructor is counted under "
            "the name raced under: lineage is not merged, as it is not for constructors.wins, "
            "and a privately entered car counts under its constructor id, not its "
            "entrant. "
            + (f"{_num(unteamed)} such {'entry' if unteamed == 1 else 'entries'}"
               + (" - in the Indianapolis 500 of 1950-60 -" if at_indy == unteamed else "")
               + f" {'is' if unteamed == 1 else 'are'} under no constructor id and "
               f"count{'s' if unteamed == 1 else ''} for none. " if unteamed else "")
            + "; ".join(f"{r[1]}: {', '.join(r[3])}" for r in lead)
            + f". Next: {_also(rows, lead, 1)}.")

        rows = most_distinct(where, "r.circuit_id", "ci.name",
                             "JOIN circuits ci ON ci.id = r.circuit_id")
        lead = _leaders(rows)
        rank(f"most-circuits-with-a-{what}", rows)
        add(f"most-circuits-with-a-{what}", "drivers", f"{record} at the most circuits",
            [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "circuits",
            _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
            f"Distinct races.circuit_id among a driver's {rule}: the venue, whichever of its "
            "layouts was raced, so a circuit raced in two configurations is one, and a Grand "
            "Prix that moved is as many as the circuits it was held at. "
            + "; ".join(f"{r[1]}: {r[3][0]} first, {r[3][-1]} the {_ordinal(r[0])}"
                        for r in lead)
            + f". Next: {_also(rows, lead, 1)}.")

    first_last = {}
    for did, day, year, name in q(f"""SELECT e.driver_id, r.date_iso, r.year, r.name_used
              FROM race_entries e JOIN races r ON r.id = e.race_id
             WHERE {STARTED} AND r.status = 'completed' AND r.date_iso IS NOT NULL
             ORDER BY r.date_iso, r.round"""):
        first_last.setdefault(did, [(day, year, name)] * 2)[1] = (day, year, name)
    rows = sorted(((date.fromisoformat(v[-1][0]) - date.fromisoformat(v[0][0])).days,
                   names[did], did, v[0], v[-1]) for did, v in first_last.items())
    rows.sort(key=lambda r: (-r[0], r[1]))
    lead = _leaders(rows)
    span = lambda r: _age_text(r[3][0], r[4][0])                          # noqa: E731
    rank("longest-career-span", rows,
         lambda r: f"{race_name(*r[3][1:])} to {race_name(*r[4][1:])}", span)
    add("longest-career-span", "drivers", "Longest span between a first and a last start",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "days",
        (f"{span(lead[0])}, {race_name(*lead[0][3][1:])} to {race_name(*lead[0][4][1:])}"
         if len(lead) == 1 else f"{_num(lead[0][0])} days each"),
        "From the date of a driver's first start to the date of their last, counted by the "
        f"calendar; value_num is the span in days. {STARTED_RULE} The seasons between need "
        "not have been raced, and a driver still racing lengthens it with every start. "
        + "; ".join(f"{r[1]}: {race_name(*r[3][1:])} to {race_name(*r[4][1:])}" for r in lead)
        + ". Next: " + ", ".join(f"{r[1]} {span(r)}" for r in _rest(rows, lead)) + ".")

    rows = q("""SELECT e.grid - e.finish_position n, d.full_name, d.id, r.year, r.name_used,
                       e.grid, e.finish_position
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN drivers d ON d.id = e.driver_id
                 WHERE e.finish_position IS NOT NULL AND e.grid IS NOT NULL
                 ORDER BY n DESC, r.date_iso, d.full_name""")
    lead = _leaders(rows)
    no_slot, pit_lane = q("""SELECT COUNT(*), TOTAL(grid_text = 'PL') FROM race_entries
                               WHERE finish_position IS NOT NULL AND grid IS NULL""")[0]
    rank("most-positions-gained-in-a-race", rows, lambda r: (
        f"{_ordinal(r[5])} to {_ordinal(r[6])}, {race_name(r[3], r[4])}"))
    add("most-positions-gained-in-a-race", "races", "Most places gained in a race",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "places",
        tie_value(lead, lambda r: f"{_num(r[0])}, {_ordinal(r[5])} to {_ordinal(r[6])}, "
                                  f"{race_name(r[3], r[4])}",
                  lambda r: race_name(r[3], r[4])),
        "race_entries.grid less finish_position, for every classified entry with a grid "
        "slot held: a classified retirement counts at the place it was classified in, and a "
        "shared drive counts for each driver from the grid slot their row holds. "
        + (f"{_num(no_slot)} classified {'entry has' if no_slot == 1 else 'entries have'} "
           f"no grid slot held and cannot place, {_num(int(pit_lane))} of them a pit-lane "
           "start (grid_text 'PL'). " if no_slot else "")
        + "; ".join(f"{r[1]}: {_ordinal(r[5])} to {_ordinal(r[6])}, {race_name(r[3], r[4])}"
                    for r in lead)
        + ". Next: " + ", ".join(f"{r[1]} {_num(r[0])} ({race_name(r[3], r[4])})"
                                 for r in _rest(rows, lead)) + ".")

    # WK-23: races as drivers' championship leader, from the running drivers'
    # table after every completed round. The leader is whoever that table
    # places first, and where it places drivers level on points each of them
    # first, each leads - as Lewis Hamilton and Sebastian Vettel did after the
    # 2017 Chinese Grand Prix. Level on points, the order is F1DB's and not one
    # this database settles: the FIA's tie-break places drivers level at the
    # end of a season, `tie_breaks` holds no rule before 2009 (known_gaps #22),
    # and F1DB's order after a round is not a countback of race places
    # throughout - after the 1979 Belgian Grand Prix it places Jacques Laffite
    # and Jody Scheckter both first on 24, though Laffite had won twice to
    # Scheckter's once. The detail says in how many rounds that order decides
    # who leads. The points
    # are the ones the table counted, so a 1950s shared drive is already split
    # between its drivers and a season that counted only the best results has
    # already dropped the rest (Senna leads Prost 90 to 87 after the last round
    # of 1988). One table per round: F1DB's, and another source's only for a
    # round F1DB has not yet counted.
    tables = {}
    for year, rnd, src, did, pos, pts in q("""SELECT year, after_round, source, driver_id,
                                                     position, points
              FROM standings WHERE basis = 'running' AND table_type = 'drivers'
             ORDER BY source, driver_id"""):
        tables.setdefault((year, rnd), {}).setdefault(src, []).append((did, pos, pts))
    led, untabled, level, together = [], 0, 0, 0
    for year, rnd, name in q("""SELECT year, round, name_used FROM races
                                 WHERE status = 'completed' ORDER BY date_iso, year, round"""):
        held = tables.get((year, rnd), {})
        table = held.get(HV.F1DB_SOURCE) or (held[min(held)] if held else [])
        firsts = [did for did, pos, _ in table if pos == 1]
        top = max((pts for *_, pts in table if pts is not None), default=None)
        if top is not None and sum(pts == top for *_, pts in table) > 1:
            level += 1
            together += len(firsts) > 1
        untabled += not firsts
        led.append(((year, name), firsts))
    untabled_note = (f"{_plural(untabled, 'completed race')} {'has' if untabled == 1 else 'have'}"
                     " no running drivers' table and count for nobody. " if untabled else "")
    rule_from = q("SELECT MIN(from_year) FROM tie_breaks")[0][0]
    level_note = (f"In {_plural(level, 'round')} two or more drivers were level on the most "
                  f"points: the table separates them in {_num(level - together)} and places "
                  f"them first together in {_num(together)}. " if level else "")

    counts, shared, seasons = {}, {}, {}
    for (year, _), firsts in led:
        for did in firsts:
            counts[did] = counts.get(did, 0) + 1
            shared[did] = shared.get(did, 0) + (len(firsts) > 1)
            seasons.setdefault(did, set()).add(year)
    rows = sorted(((n, names[d], d) for d, n in counts.items()), key=lambda r: (-r[0], r[1]))
    lead = _leaders(rows)
    rank("most-races-as-championship-leader", rows)
    add("most-races-as-championship-leader", "drivers",
        "Most races as drivers' championship leader",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "races",
        _num(lead[0][0]) + (" each" if len(lead) > 1 else ""),
        "The completed championship races after which the driver stood first in the running "
        "drivers' standings (standings with basis 'running'), the Indianapolis 500 of 1950-60 "
        "included; drivers the table places first together each count as leading. Level on "
        "points, the order is F1DB's and not one this database settles: the FIA's tie-break "
        "places drivers level at the end of a season, the database holds "
        + (f"its rule only from {rule_from}" if rule_from else "none of its rules")
        + ", and F1DB's order after a round is not a countback of race places throughout. "
        f"{level_note}The points are the ones the table counted after that round, so a "
        "shared drive's are split between its drivers and a season that counted only a "
        f"driver's best results has already dropped the rest. {untabled_note}"
        + "; ".join(f"{r[1]}: {_plural(r[0], 'race')} in {_plural(len(seasons[r[2]]), 'season')}"
                    + (f", {_num(shared[r[2]])} of the races led jointly" if shared[r[2]] else "")
                    for r in lead)
        + f". Next: {_also(rows, lead, 1)}.")

    # A run: consecutive completed races, in date order, after each of which
    # the driver led. It carries over a winter, as the list's does, and a
    # completed race with no table ends every run, since nobody is known to
    # lead after it.
    best_run, runs, now = {}, [], {}
    for i, (race, firsts) in enumerate(led):
        for did in list(now):
            if did not in firsts:
                runs.append((now.pop(did), i))
        for did in firsts:
            now.setdefault(did, (did, i))
    runs += [(r, len(led)) for r in now.values()]
    for (did, start), stop in runs:
        n = stop - start
        if n > best_run.get(did, (0,))[0]:
            best_run[did] = (n, start, stop)
    every = sorted(((stop - start, names[d], d, start, stop) for (d, start), stop in runs),
                   key=lambda r: (-r[0], r[3], r[1]))
    rows = sorted(((n, names[d], d, a, b) for d, (n, a, b) in best_run.items()),
                  key=lambda r: (-r[0], r[1]))
    lead = _leaders(rows)
    run_text = lambda r: f"{race_name(*led[r[3]][0])} to {race_name(*led[r[4] - 1][0])}"  # noqa: E731

    def run_end(r):
        if r[4] == len(led):
            return "still held after the last race run"
        after = led[r[4]]
        if not after[1]:
            return f"the {race_name(*after[0])} has no table"
        return (f"the lead passed to {' and '.join(names[d] for d in after[1])} "
                f"at the {race_name(*after[0])}")

    rank("most-consecutive-races-as-championship-leader", every, lambda r: (
        run_text(r) + (" (ongoing)" if r[4] == len(led) else "")))
    add("most-consecutive-races-as-championship-leader", "drivers",
        "Most consecutive races as drivers' championship leader",
        [(r[1], r[2]) for r in lead], "drivers", lead[0][0], "races",
        (f"{_num(lead[0][0])}, {run_text(lead[0])}" if len(lead) == 1
         else f"{_num(lead[0][0])} each"),
        "Consecutive completed championship races, in date order (races.date_iso, then "
        "round), after each of which the driver stood first in the running drivers' "
        "standings, counted as most-races-as-championship-leader counts them. A run carries "
        "over a winter: leading after a season's last race and after the next season's first "
        f"continues it. {untabled_note}"
        + "; ".join(f"{r[1]}: {run_text(r)}, and {run_end(r)}" for r in lead)
        + ". Next: " + ", ".join(f"{r[1]} {_num(r[0])} ({run_text(r)})"
                                 for r in _rest(rows, lead)) + ".")

    # WK-25: team-mate pairs, from the Teammates table of Wikipedia's driver
    # list - races together, one-two finishes, front rows, and one-two
    # finishes from the front row. A pair is two drivers with entries under
    # one constructor id in one race, counted once per race. A constructor
    # running three cars makes three pairs. Two drivers who shared a car each
    # have an entry, so they are a pair in that race, and each pairs with the
    # constructor's other drivers. race_entries does not say who entered a
    # car, so a works car and a private one of the same constructor id are a
    # pair as well. An entry under no constructor id pairs with nobody. The
    # holder is two drivers, which `records` holds as it holds a tie; the
    # detail says it is one pair.
    started = {(rid, did) for rid, did in q(f"""SELECT e.race_id, e.driver_id
                                                 FROM race_entries e WHERE {STARTED}""")}
    race_when = {rid: (date, year) for rid, date, year in q("SELECT id, date_iso, year FROM races")}
    cars = {}
    for rid, cid, did, grid, fin in q("""SELECT race_id, constructor_id, driver_id, grid,
                                                finish_position
                                           FROM race_entries WHERE constructor_id IS NOT NULL"""):
        cars.setdefault((rid, cid), []).append((did, grid, fin))
    paired = {}   # (driver, driver) -> {measure: {race id: constructor id}}
    first_of = {}  # (driver, driver) -> {race id: the driver placed first}
    for (rid, cid), entries in cars.items():
        for i, a in enumerate(entries):
            for b in entries[i + 1:]:
                if a[0] == b[0]:
                    continue
                pair = tuple(sorted((a[0], b[0]), key=lambda d: (names[d], d)))
                held = paired.setdefault(pair, {})
                hit = {"together": True,
                       "started": (rid, a[0]) in started and (rid, b[0]) in started,
                       "one-two": {a[2], b[2]} == {1, 2},
                       "front row": {a[1], b[1]} == {1, 2}}
                hit["one-two from the front row"] = hit["one-two"] and hit["front row"]
                for measure, ok in hit.items():
                    if ok:
                        held.setdefault(measure, {})[rid] = cid
                if hit["one-two"]:
                    first_of.setdefault(pair, {})[rid] = a[0] if a[2] == 1 else b[0]

    def pair_name(pair):
        return " and ".join(names[d] for d in pair)

    def pair_where(races):
        """'Ferrari 2000-2005', or 'Brabham 1981 and McLaren 1984-1985': each
        constructor the pair's races were under, in the order of its first."""
        by_team = {}
        for rid, cid in sorted(races.items(), key=lambda x: race_when[x[0]]):
            by_team.setdefault(cid, []).append(race_when[rid][1])
        return " and ".join(f"{team_names[c]} {span}" for c, yrs in by_team.items()
                            for span in [str(yrs[0]) if yrs[0] == yrs[-1]
                                         else f"{yrs[0]}-{yrs[-1]}"])

    PAIR_RULE = ("A pair is two drivers with entries under one constructor id in the same "
                 "race, counted once per race: a constructor running three cars makes three "
                 "pairs, two drivers who shared a car are a pair in that race and each pairs "
                 "with the constructor's other drivers, and since race_entries does not say who "
                 "entered a car, a works car and a private one of the same constructor id are a "
                 "pair too. An entry under no constructor id pairs with nobody. ")

    def pair_record(key, record, measure, rule, said):
        rows = sorted(((len(h[measure]), pair_name(p), p) for p, h in paired.items()
                       if h.get(measure)), key=lambda r: (-r[0], r[1]))
        lead = _leaders(rows)
        rank(key, rows, lambda r: pair_where(paired[r[2]][measure]))
        holders = [(names[d], d) for r in lead for d in r[2]]
        teams = dict.fromkeys(c for _, c in sorted(paired[lead[0][2]][measure].items(),
                                                    key=lambda x: race_when[x[0]]))
        add(key, "drivers", record, holders, "drivers", lead[0][0], "races",
            (f"{_num(lead[0][0])}, at {' and '.join(team_names[c] for c in teams)}"
             if len(lead) == 1 else f"{_num(lead[0][0])} each"),
            f"{rule} {PAIR_RULE}"
            + ("The holder is one pair of drivers, not two drivers level on it: "
               if len(lead) == 1 else
               f"The holders are {_num(len(lead))} pairs level on it, not "
               f"{_num(len({h[1] for h in holders}))} drivers: ")
            + "; ".join(f"{r[1]}, {_plural(r[0], 'race')} at "
                        f"{pair_where(paired[r[2]][measure])}{said(r)}" for r in lead)
            + f". Next: {_also(rows, lead, 1)}.")

    pair_record("most-races-as-team-mates", "Most races as team-mates", "together",
                "Races in which both drivers have a race_entries row under the same "
                "constructor id. Entries, as most-race-entries counts them, so a race one of "
                "the two did not qualify for or did not start counts; the races both started "
                f"are given beside the holder's figure. {STARTED_RULE}",
                lambda r: f", both starting in {_num(len(paired[r[2]].get('started', {})))}")
    pair_record("most-one-two-finishes-as-team-mates", "Most one-two finishes as team-mates",
                "one-two",
                "Races in which the pair finished first and second, either way round "
                "(race_entries.finish_position 1 and 2), as most-one-two-finishes counts a "
                "constructor's.",
                lambda r: ", " + " and ".join(
                    f"{names[d]} first in {_num(n)}" for d, n in sorted(
                        ((d, sum(w == d for w in first_of[r[2]].values())) for d in r[2]),
                        key=lambda x: (-x[1], names[x[0]]))))
    FRONT_ROW = ("The grid is where the cars started, after any penalty, so a car that "
                 "qualified on the front row and started elsewhere, the pit lane included, "
                 "does not count. Until the 1973 German Grand Prix a front row could be two, "
                 "three or four cars wide; the record counts the first two slots throughout, "
                 "as most-front-row-lockouts does.")
    pair_record("most-front-rows-as-team-mates", "Most front rows as team-mates", "front row",
                "Races in which the pair started from race_entries.grid 1 and 2, the first two "
                f"slots of the starting grid, either way round. {FRONT_ROW}", lambda r: "")
    pair_record("most-one-two-finishes-from-the-front-row-as-team-mates",
                "Most one-two finishes from the front row as team-mates",
                "one-two from the front row",
                "Races in which the pair started from grid 1 and 2 and finished first and "
                "second, either way round each time, as most-front-rows-as-team-mates and "
                f"most-one-two-finishes-as-team-mates count them. {FRONT_ROW}", lambda r: "")

    unranked = [r["key"] for r in out if not rankings.get(r["key"])]
    if unranked or len(rankings) != len(out):
        raise SystemExit("records: derived with no ranking, or ranked and not derived: "
                         + ", ".join(unranked or sorted(set(rankings) - {r["key"] for r in out})))
    for r in out:
        r["ranking"] = rankings[r["key"]]
    return out


def insert_record_rankings(cur, derived):
    """`record_rankings`, from derive_records()'s rows. tools/facts_export.py
    writes the facts artefact's with it."""
    cur.executemany("""INSERT INTO record_rankings (record_key, place, position, holder,
        holder_id, value, value_num, note) VALUES (:key, :place, :position, :holder,
        :holder_id, :value, :value_num, :note)""",
        [dict(p, key=r["key"], place=i) for r in derived
         for i, p in enumerate(r["ranking"], 1)])


def pin_sqlite_header(path):
    with open(path, "r+b") as f:
        f.seek(96)
        f.write(struct.pack(">I", SQLITE_HEADER_VERSION))


if __name__ == "__main__":
    c = build()
    report(c)
    c.close()
    # Pin, then move into place: a build that raised anywhere above never
    # reaches this line and the committed files are as they were.
    # Both or neither: AGENTS.md's rule is that the two files ship together,
    # and a geometry stage that produced nothing would otherwise leave a
    # fresh f1.db beside the previous build's overlay.
    for tmp in (BUILD_DB, BUILD_GEOMETRY_DB):
        if not os.path.exists(tmp):
            raise SystemExit(f"{os.path.basename(tmp)} was not written; "
                             f"neither database has been replaced")
    for tmp, final in ((BUILD_DB, DB), (BUILD_GEOMETRY_DB, GEOMETRY_DB)):
        pin_sqlite_header(tmp)
        os.replace(tmp, final)
    print(f"\nWrote {DB}")

