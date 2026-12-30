#!/usr/bin/env python3
"""
Integrity and consistency checks on the DATA. Exit code 1 if any FAIL.

This was 1,600 lines of top-level script: the connection opened at import,
every check ran on every invocation, and there was no way to ask for one
section. Working on a check meant re-running all of them to see it.

The checks are unchanged and run in the same order — each section below is
exactly the block that used to sit under its heading. What is new is that they
are named, so they can be listed and filtered:

    python3 verify.py                       every section, as before
    python3 verify.py --list                what the sections are called
    python3 verify.py --only pole           the sections matching "pole"
    python3 verify.py --only cars circuits  several
    python3 verify.py --write-checks        every section, and write checks.txt

--only is for working on a check, never for deciding whether the data is
sound: a subset that passes says nothing about the rest, so the summary names
the scope and CI runs the lot.

checks.txt is what a full run said, check by check, and lapledger.org serves
it beside the database (AF-02). `make all` writes it with --write-checks;
every other full run against the f1.db beside this file - CI's included -
compares its own list with the committed one and fails when they differ
(warns, under F1_LOCAL_TIMING=1), so the list a reader is served is the one
the gate produced. See
served_checks() below.

For tests of the CODE — the name matching, the lap arithmetic — see tests/.
This file checks what came out; those check what does the work. Some of them
also run sections of this file against a copy of f1.db with one value made
wrong, to show a check failing on what it exists to refuse:
tests/test_verify_checks.py samples a dozen sections that way (CR-03).
"""
import contextlib
import importlib
import io
import json
import os
import re
import sqlite3
import sys
import unicodedata
from collections import Counter
from datetime import date
from fractions import Fraction
from urllib.parse import urlparse


def _tool(name):
    """A module from tools/, imported from beside this file. The directory
    goes on sys.path once, however many times a section asks."""
    tools = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    return importlib.import_module(name)


def _is_formula1_source(source):
    """True if source is a URL whose hostname is formula1.com or its subdomain."""
    host = urlparse(source).hostname
    if not host:
        return False
    host = host.lower()
    return host == "formula1.com" or host.endswith(".formula1.com")


def _lede_figures():
    """tools/lede_figures.py, imported from beside this file."""
    return _tool("lede_figures")


def _prose_figures():
    """tools/prose_figures.py, imported from beside this file."""
    return _tool("prose_figures")

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "f1.db")

# Set F1_LOCAL_TIMING=1 when you have deliberately loaded FOM-owned timing onto
# a LOCAL copy. It downgrades the licence section from failure to warning: the
# load is legitimate, the resulting file is simply not yours to publish. Never
# set it in CI, and never commit a database built with it.
LOCAL_TIMING = os.environ.get("F1_LOCAL_TIMING") == "1"

con = None

# The OpenStreetMap centrelines live in their own database beside this one —
# ODbL carries share-alike and a database right, and keeping them out of f1.db
# is what stops twenty-five rows setting the licence of 117,000. See
# split_geometry() in build.py. They still have to be CHECKED, so the overlay is
# attached when it exists and the geometry section reads through GEO.
GEO = "circuit_geometry"
fails, warns = [], []
passes = 0
# Every check and warning as it is called - (section heading, PASS | WARN |
# FAIL, name, detail) - which is what checks.txt is written from (AF-02).
RESULTS = []
_section_now = None

# Four values used to be assigned in one section and read in a later one, so a
# section could only run after the ones above it. That was invisible while this
# was one script and becomes a crash the moment a section can be asked for on
# its own. They are recreated where they are needed and remembered here, so the
# whole run still does the work once.
_memo = {}


def _once(key, make):
    if key not in _memo:
        _memo[key] = make()
    return _memo[key]


def winners_in(year):
    """Driver -> wins for one season, counted from the entries."""
    return _once(f"winners{year}", lambda: Counter(
        r[0] for r in con.execute(
            """SELECT e.driver_id FROM race_entries e JOIN races r ON r.id = e.race_id
                WHERE r.year = ? AND e.finish_position = 1""", (year,))))


def season_in_progress():
    """The season being run: the latest with a round already completed.

    Not MAX(year), which stops being the same thing the moment a calendar is
    announced for a season that has not started. A season whose every round
    is still scheduled has run nothing, holds no entries and no standings,
    and must not be the yardstick any "how far has the current season got"
    check measures against.
    """
    return _once("in_progress", lambda: con.execute(
        "SELECT MAX(year) FROM races WHERE status = 'completed'").fetchone()[0])


def declared_season():
    """meta.current_season: the season data/current.py says is being run.

    A separate claim from season_in_progress(), which counts what the rows
    actually show, and the two are compared rather than one being derived
    from the other (CR-07). That comparison is what makes the constant safe
    to read everywhere else: a season rolled over in the data but not in
    data/current.py, or the reverse, fails the build instead of leaving half
    the file talking about last year.
    """
    row = _once("declared_season", lambda: con.execute(
        "SELECT value FROM meta WHERE key = 'current_season'").fetchone())
    return int(row[0]) if row else None


def recent_seasons():
    """The season being run and the one before it.

    The pair the hand-entered classification covers: last season's is final,
    this season's stands after a round. Several checks run over both, and
    each of them used to name the two years (CR-07).
    """
    current = season_in_progress()
    return (current - 1, current)


def last_season():
    """The last season the register holds, run or not."""
    return _once("last_season", lambda: con.execute(
        "SELECT MAX(year) FROM seasons").fetchone()[0])


def entry_count():
    return _once("entries", lambda: con.execute(
        "SELECT COUNT(*) FROM race_entries").fetchone()[0])


def harvest_module():
    from data import harvest
    return harvest


def cars_module():
    from data import cars
    return cars


def held_races(file_):
    """(year, round) of each race whose rows of harvest/<file_> the refresh
    held back (AF-90, [D-56]). A check that every completed race has a row
    of that file passes over these and only these: the rows failed a check
    and were left out, and the known_gaps row the build made of the hold
    says so, and the known_gaps section holds that row to its line."""
    return {(y, r) for f, y, r, _n, _w in harvest_module().load_held() if f == file_}


# name -> (heading, function), in definition order, which is run order.
SECTIONS = {}


def section(title):
    def wrap(fn):
        SECTIONS[fn.__name__] = (title, fn)
        return fn
    return wrap


# Declared check -> (the name it ran under, whether it held, the primary keys
# of the rows it compared and found in agreement). See check()'s `covers` and
# the last section.
COVERED = {}
# True when --only or --redistribution-only left sections out of this run.
PARTIAL = False


def check(name, ok, detail="", covers=None):
    """Print one check and record its result.

    `covers` is {id: keys} for a check declared in data/checks.py (PM-15): the
    primary key of every row this run compared and found in agreement, taken
    from the comparison itself and not from the SQL the declaration states.
    checks_say_what_they_cover() holds the two to each other.
    """
    global passes
    for id_, keys in (covers or {}).items():
        COVERED[id_] = (name, bool(ok), set(keys))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    RESULTS.append((_section_now, "PASS" if ok else "FAIL", name, detail))
    if ok:
        passes += 1
    else:
        fails.append(name)


def value_or_none(key):
    """A `meta` value, or None where the build never wrote one — so a missing
    row reads as a failed check rather than a crash inside it."""
    row = con.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def warn(name, ok, detail=""):
    print(f"  [{'ok  ' if ok else 'WARN'}] {name}" + (f" — {detail}" if detail else ""))
    # A warning that holds is a check that passed; it is the reader's PASS.
    RESULTS.append((_section_now, "PASS" if ok else "WARN", name, detail))
    if not ok:
        warns.append(name)


@section('REFERENTIAL INTEGRITY')
def referential_integrity():
    fk = con.execute("PRAGMA foreign_key_check").fetchall()
    check("foreign keys resolve", not fk, f"{len(fk)} violations" if fk else "")

    for tbl, col, ref in [("seasons", "drivers_champion", "drivers"),
                          ("seasons", "runner_up", "drivers"),
                          ("seasons", "champion_team", "constructors"),
                          ("seasons", "constructors_champion", "constructors"),
                          ("season_entries", "driver_id", "drivers"),
                          ("season_entries", "constructor_id", "constructors"),
                          ("race_entries", "driver_id", "drivers"),
                          ("race_entries", "constructor_id", "constructors"),
                          ("races", "circuit_id", "circuits"),
                          ("races", "gp_id", "grands_prix"),
                          ("circuit_layouts", "circuit_id", "circuits")]:
        bad = con.execute(f"""SELECT COUNT(*) FROM {tbl} t WHERE t.{col} IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM {ref} r WHERE r.id = t.{col})""").fetchone()[0]
        check(f"{tbl}.{col} -> {ref}", bad == 0, f"{bad} orphans")


@section('COVERAGE')
def coverage():
    yrs = [r[0] for r in con.execute("SELECT year FROM seasons ORDER BY year")]
    last = last_season()
    missing = [y for y in range(1950, last + 1) if y not in yrs]
    check(f"every season 1950-{last} present", not missing, str(missing))
    # The one place the typed season and the built one are put beside each
    # other. Everything below reads season_in_progress(); this is what says
    # the constant data/current.py loaded the grid, the timetable and the
    # standings from is the same season those rows landed in (CR-07).
    current = season_in_progress()
    check("meta.current_season is the season the rows are in",
          declared_season() == current,
          f"meta says {declared_season()}, the races say {current}")
    # The two views read meta.current_season, so it has to name a season the
    # entry list actually covers. Deliberately "covers" and not "is the only
    # one": the register already carries next season's calendar, and an
    # announced grid should be an addition rather than a build failure.
    entry_years = [r[0] for r in con.execute(
        "SELECT DISTINCT year FROM season_entries ORDER BY year")]
    check("meta.current_season is a season the entry list covers",
          current in entry_years, f"entries for {entry_years}")
    # meta.coverage_seasons is derived in build.py stage 42, off the same
    # register. Until now nothing checked it directly - a skipped stage was
    # caught only through coverage_note, one transitive step away.
    lo, hi = con.execute("SELECT MIN(year), MAX(year) FROM seasons").fetchone()
    span = con.execute(
        "SELECT value FROM meta WHERE key = 'coverage_seasons'").fetchone()[0]
    check("meta.coverage_seasons is the span the register holds",
          span == f"{lo}-{hi}", f"meta says {span}, the register runs {lo}-{hi}")
    nochamp = [r[0] for r in con.execute(
        "SELECT year FROM seasons WHERE drivers_champion IS NULL AND year < ?",
        (current,))]
    check("every completed season has a champion", not nochamp, str(nochamp))
    nocc = [r[0] for r in con.execute(
        """SELECT year FROM seasons WHERE constructors_champion IS NULL
           AND year BETWEEN 1958 AND ?""", (current - 1,))]
    check("every season from 1958 has a constructors' champion", not nocc, str(nocc))
    pre58 = con.execute(
        "SELECT COUNT(*) FROM seasons WHERE year<1958 AND constructors_champion IS NOT NULL"
    ).fetchone()[0]
    check("no constructors' champion before 1958", pre58 == 0)


@section('TITLES DECIDED BEFORE THE LAST ROUND')
def titles_decided_before_the_last_round():
    # A title can be on the record with rounds still to run (LV-15). The check
    # asks that of the arithmetic, not of the source that says so: nobody can
    # reach the recorded champion, or draw level and win the countback, and
    # everything about the season that is not final yet is still NULL.
    # Nothing here loosens the checks of a finished season, which run on the
    # same row once its figures are in.
    title_decided = _tool("title_decided")
    fields = {"drivers": ("drivers_champion", "champion_points", "champion_wins",
                          "runner_up", "runner_up_points", "margin"),
              "constructors": ("constructors_champion", "constructors_points")}
    wrong, early = [], []
    for year in title_decided.still_running(con):
        row = con.execute("SELECT * FROM seasons WHERE year = ?", (year,)).fetchone()
        answer = title_decided.decided(con, year)
        for kind, (column, *final) in fields.items():
            early += [f"{year} {name}" for name in final if row[name] is not None]
            held = row[column]
            # The standings behind the calendar or a season the arithmetic
            # will not price says nothing either way: answer is None.
            if answer is None:
                continue
            # A rival who can at best draw level is counted back on the
            # season's own rule from tie_breaks (AF-176), independently of the
            # season page's count (AF-137). Where the countback cannot be
            # counted the rival stays in, so a champion recorded on a tie
            # nobody here can settle is refused, at the commit naming them.
            if held is not None and answer[kind] != held:
                wrong.append(f"{year} {kind}: {held} recorded, "
                             f"the arithmetic has {answer[kind] or 'nobody'}")
    check("a champion recorded before the last round is out of every rival's reach",
          not wrong, "; ".join(wrong))
    check("a season's final figures wait for its last round", not early,
          "; ".join(early))
    # A warning and not a failure: refresh.yml runs this gate unattended, and
    # a failure here would hold back the race that decided the title until
    # somebody had sourced the sentence saying so. A warning prints only in
    # the job log, so refresh.yml's `report` job asks the same question of
    # the committed f1.db through the same function and keeps an issue open
    # while it finds one (LV-16).
    missing = [f"{year} {kind}: {ident} - record it in data/seasons.py, with a source"
               for year, kind, ident in title_decided.unrecorded(con)]
    warn("every title the arithmetic has decided is on the record", not missing,
         "; ".join(missing))

    # The other end of the same row. A name alone must not pass for a finished
    # season: a warning while the last round is fresh, for the reason above,
    # and a failure once the register has moved on to another season.
    current = season_in_progress()
    unfilled = []
    for row in con.execute("""SELECT * FROM seasons s
            WHERE EXISTS (SELECT 1 FROM races r WHERE r.year = s.year)
              AND NOT EXISTS (SELECT 1 FROM races r WHERE r.year = s.year
                               AND r.status <> 'completed')"""):
        held = (*fields["drivers"], *(fields["constructors"] if row["year"] >= 1958 else ()))
        unfilled += [(row["year"], name) for name in held if row[name] is None]
    check("a season past has its champions and final figures",
          not [gap for gap in unfilled if gap[0] < current],
          "; ".join(f"{y} {n}" for y, n in unfilled if y < current))
    warn("a season fully run has its champions and final figures", not unfilled,
         "; ".join(f"{y} {n}" for y, n in unfilled)
         + (" - fill the row in data/seasons.py" if unfilled else ""))


@section('CROSS-TABULATION: title counts vs season records')
def cross_tabulation_title_counts_vs_season_records():
    from_seasons = Counter(r[0] for r in con.execute(
        "SELECT drivers_champion FROM seasons WHERE drivers_champion IS NOT NULL"))
    mismatch = []
    for did, n in from_seasons.items():
        stored = con.execute("SELECT titles, full_name FROM drivers WHERE id=?", (did,)).fetchone()
        if stored["titles"] != n:
            mismatch.append(f"{stored['full_name']}: seasons say {n}, driver row says {stored['titles']}")
    check("driver title counts agree with the seasons table", not mismatch, "; ".join(mismatch))

    extra = con.execute("""SELECT full_name, titles FROM drivers WHERE titles>0
        AND id NOT IN (SELECT drivers_champion FROM seasons WHERE drivers_champion IS NOT NULL)"""
    ).fetchall()
    check("no driver claims a title with no season behind it", not extra,
          "; ".join(f"{r['full_name']} ({r['titles']})" for r in extra))

    ct = Counter(r[0] for r in con.execute(
        "SELECT constructors_champion FROM seasons WHERE constructors_champion IS NOT NULL"))
    cmis = []
    for cid, n in ct.items():
        row = con.execute("SELECT name, constructors_titles FROM constructors WHERE id=?",
                          (cid,)).fetchone()
        if row["constructors_titles"] != n:
            cmis.append(f"{row['name']}: seasons say {n}, row says {row['constructors_titles']}")
    check("constructor title counts agree with the seasons table", not cmis, "; ".join(cmis))

    # A drivers' title counts for the team the champion drove for, which is
    # the season's champion_team - also for a season whose title was decided
    # before its last round, because the row already names the team. Every
    # constructor is compared, so a row claiming titles that no season
    # names fails as well as a row short of one (CR-115).
    dt = Counter(r[0] for r in con.execute(
        "SELECT champion_team FROM seasons WHERE champion_team IS NOT NULL"))
    dmis = [f"{r['name']}: seasons say {dt[r['id']]}, row says {r['drivers_titles']}"
            for r in con.execute("SELECT id, name, drivers_titles FROM constructors")
            if (r["drivers_titles"] or 0) != dt[r["id"]]]
    check("constructor drivers'-title counts agree with seasons.champion_team",
          not dmis, "; ".join(dmis))

    # An engine maker's two title columns, counted from the race records
    # rather than typed (CR-114): Mercedes once read 10 drivers' titles where
    # the seasons make 15, and Matra held the 1969 titles, which F1DB
    # credits to a Ford engine. A constructors' title is the engine of the champion's
    # last standings row at the top, since the title is a chassis-engine
    # combination's; a drivers' title is the engine of the champion's race
    # entries for seasons.champion_team, the team the check above credits.
    # The F1DB ids each maker counts under, and the titles of engines the
    # register does not hold, are declared in data/teams.py.
    from data import teams as _TM
    makers = {r["id"]: r for r in con.execute(
        "SELECT id, name, constructors_titles, drivers_titles FROM engine_manufacturers")}
    owner = {}
    for eid, ids in _TM.ENGINE_F1DB_IDS.items():
        for f in ids:
            owner.setdefault(f, []).append(eid)
    raced = {r[0] for r in con.execute("SELECT f1db_manufacturer_id FROM engines")}
    unmapped = (sorted(set(makers) ^ set(_TM.ENGINE_F1DB_IDS))
                + [f"{f} ({', '.join(o)})" for f, o in owner.items() if len(o) > 1]
                + [f"{f} (not an F1DB engine id)" for f in owner if f not in raced])
    check("every engine maker counts its titles under F1DB ids no other maker holds",
          not unmapped, "; ".join(unmapped))

    unfound = []
    by_cons = Counter()
    for year, champ in con.execute("""SELECT year, constructors_champion FROM seasons
            WHERE constructors_champion IS NOT NULL"""):
        top = """FROM standings WHERE table_type = 'constructors' AND year = ?
                   AND constructor_id = ? AND position = 1 AND engine_id IS NOT NULL"""
        engs = {r[0] for r in con.execute(
            f"SELECT engine_id {top} AND after_round = (SELECT MAX(after_round) {top})",
            (year, champ, year, champ))}
        if len(engs) == 1:
            by_cons[engs.pop()] += 1
        else:
            unfound.append(f"{year} constructors' {champ}: {sorted(engs)}")
    harvest = harvest_module()
    f1db_drivers, _ = harvest.resolve_f1db_drivers(
        {r[0]: r[1] for r in con.execute("SELECT id, full_name FROM drivers")})
    champs = {y: (d, t) for y, d, t in con.execute("""SELECT year, drivers_champion,
            champion_team FROM seasons WHERE drivers_champion IS NOT NULL""")}
    driven = {}
    for r in harvest.load_race_results():
        y = int(r["year"])
        if (y in champs and f1db_drivers.get(r["driver_id"]) == champs[y][0]
                and harvest.constructor_for_f1db(r["constructor_id"], y) == champs[y][1]):
            driven.setdefault(y, set()).add(r["engine_manufacturer_id"])
    by_drv = Counter()
    for y, (did, team) in sorted(champs.items()):
        engs = driven.get(y, set())
        if len(engs) == 1:
            by_drv[next(iter(engs))] += 1
        else:
            unfound.append(f"{y} drivers' {did} for {team}: {sorted(engs)}")
    check("every title's engine is found in the race records, and only one",
          not unfound and bool(by_cons) and bool(by_drv),
          "; ".join(unfound) if unfound else
          f"{sum(by_cons.values())} constructors' and {sum(by_drv.values())} drivers' titles")

    emis = []
    for eid, r in makers.items():
        ids = _TM.ENGINE_F1DB_IDS.get(eid, ())
        got = (sum(by_cons[f] for f in ids), sum(by_drv[f] for f in ids))
        if (r["constructors_titles"], r["drivers_titles"]) != got:
            emis.append(f"{r['name']}: race records say {got[0]} constructors' and "
                        f"{got[1]} drivers', row says {r['constructors_titles']} and "
                        f"{r['drivers_titles']}")
    check("engine maker title counts agree with the race records", not emis, "; ".join(emis))
    stray = {f: (by_cons[f], by_drv[f]) for f in set(by_cons) | set(by_drv) if f not in owner}
    check("the titles of engines the register does not hold are the ones declared",
          stray == _TM.ENGINE_TITLES_UNREGISTERED,
          f"{stray} against {_TM.ENGINE_TITLES_UNREGISTERED} declared")


@section('TITLE-YEAR STRINGS')
def title_year_strings():
    bad = []
    for r in con.execute("SELECT id, full_name, titles, title_years FROM drivers WHERE titles>0"):
        yrs_listed = [int(y) for y in (r["title_years"] or "").split(",") if y.strip()]
        if len(yrs_listed) != r["titles"]:
            bad.append(f"{r['full_name']}: {r['titles']} titles, {len(yrs_listed)} years listed")
        for y in yrs_listed:
            got = con.execute("SELECT drivers_champion FROM seasons WHERE year=?", (y,)).fetchone()
            if not got or got[0] != r["id"]:
                bad.append(f"{r['full_name']} claims {y} but seasons disagree")
    check("title_years match the seasons table exactly", not bad, "; ".join(bad))


@section('DUPLICATES AND UNIQUENESS')
def duplicates_and_uniqueness():
    for tbl in ("drivers", "constructors", "circuits", "grands_prix", "personnel"):
        n = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        u = con.execute(f"SELECT COUNT(DISTINCT id) FROM {tbl}").fetchone()[0]
        check(f"{tbl} ids unique", n == u, f"{n} rows, {u} ids")
    dupname = con.execute("""SELECT full_name, COUNT(*) n FROM drivers
        GROUP BY lower(full_name) HAVING n>1""").fetchall()
    warn("no duplicate driver names", not dupname,
         "; ".join(f"{r['full_name']} x{r['n']}" for r in dupname))


@section('ARITHMETIC')
def arithmetic():
    bad = con.execute("""SELECT year, champion_points, runner_up_points, margin FROM seasons
        WHERE champion_points IS NOT NULL AND runner_up_points IS NOT NULL
          AND ABS(margin - (champion_points - runner_up_points)) > 0.001""").fetchall()
    check("season margins equal champion minus runner-up", not bad,
          "; ".join(str(r["year"]) for r in bad))
    neg = con.execute("SELECT year FROM seasons WHERE margin < 0").fetchall()
    check("no champion scored fewer points than the runner-up", not neg,
          "; ".join(str(r["year"]) for r in neg))


def order_points(db, race_id, held, other):
    """({(table_type, id): change in points}, None) for a race scored in the
    second of two finishing orders instead of the first, or (None, why it
    cannot be).

    held, other   the orders as a 'reclassification' row stores them, drivers'
                  names joined by ", ", from the same place down

    Done from race_entries, and apart from build.py's own sum over the
    harvest, because this is what holds a declared cause to its arithmetic
    (AF-39): the first order must be the one the race entries hold, the pair
    must account for everybody who moves, and each place keeps the points the
    entry in it scored."""
    entries = {name: (did, cid, pos, pts) for name, did, cid, pos, pts in db.execute(
        """SELECT d.full_name, e.driver_id, e.constructor_id, e.finish_position,
                  e.points
             FROM race_entries e JOIN drivers d ON d.id = e.driver_id
            WHERE e.race_id = ?""", (race_id,))}
    was, now = ((order or "").split(", ") for order in (held, other))
    named = list(dict.fromkeys(was + now))
    missing = [n for n in named if n not in entries]
    if missing:
        return None, f"names {missing[0]!r}, who has no entry in the race"
    if was == now or len(set(was)) != len(was) or len(set(now)) != len(now):
        return None, "does not hold two different orders of distinct drivers"
    unscored = [n for n in named if entries[n][3] is None]
    if unscored:
        return None, f"names {unscored[0]}, whose points are not established"
    paid = {}
    for _did, _cid, pos, pts in entries.values():
        if pos is not None:
            paid.setdefault(pos, []).append(pts)
    first = entries[was[0]][2]
    if first is None or any(entries[n][2] != first + i or len(paid[first + i]) != 1
                            for i, n in enumerate(was)):
        return None, "gives an F1DB order the race entries do not hold"
    placed = [n for n in now if n not in was and entries[n][2] is not None]
    if placed:
        return None, f"moves {placed[0]} from a place outside the first order"
    last = max(paid)
    if len(was) != len(now) and first + len(was) - 1 != last:
        return None, "leaves out finishers below, who move too"
    if first + len(now) - 1 > last and paid[last][0] != 0:
        return None, "uses a place nobody was paid for"
    score = {n: paid[first + i][0] if first + i <= last else 0.0
             for i, n in enumerate(now)}
    change = {}
    for n in named:
        did, cid, _pos, pts = entries[n]
        for key in (("drivers", did), ("constructors", cid)):
            change[key] = change.get(key, 0.0) + score.get(n, 0.0) - pts
    return {k: d for k, d in change.items() if abs(d) > 0.001}, None


def points_cause_faults(db, declared):
    """What is wrong with the causes filed for the points disagreements
    between formula1.com's running tables and F1DB's.

    declared   data/current.py RECLASSIFICATIONS

    Points that net to zero, in the drivers' table or the constructors', moved
    within some race: that is a reclassification and not a scoring
    difference. Such a snapshot must cite one race, on every row. Any race
    cited, whether or not the points net to zero, must carry one open
    finishing-order disagreement, and the two orders in it must
    produce the observed difference exactly, on every entity of the tables the
    snapshot holds (AF-34, AF-39). The constructors' table used to be read
    only beside the drivers', and the orders never."""
    faults = []
    # A snapshot is (year, the round it stands after), the head of the row
    # key. Only running tables are snapshots: a final table's disagreement
    # is filed as its own kind and is not traced to a race.
    groups = {}
    for row_key, stored, derived, text in db.execute("""
            SELECT row_key, stored_value, derived_value, assessment
              FROM discrepancies
             WHERE kind = 'running-table' AND tbl = 'standings'
               AND field = 'points' AND status = 'open'"""):
        yr, kind, after, _basis, *ids = row_key.split("|")
        groups.setdefault((int(yr), int(after)), []).append(
            ((kind, ids[-1]), float(stored) - float(derived), text or ""))
    filed = {}
    for subject, rk, held, other, yr, rnd in db.execute("""
            SELECT x.subject, x.row_key, x.stored_value, x.derived_value,
                   r.year, r.round
              FROM discrepancies x
              LEFT JOIN races r ON CAST(r.id AS TEXT) = x.row_key
             WHERE x.kind = 'reclassification' AND x.tbl = 'race_entries'
               AND x.field = 'finish_position' AND x.status = 'open'"""):
        if subject != f"{yr} round {rnd}":
            faults.append(f"a finishing-order disagreement on race {rk} is filed "
                          f"under {subject!r}")
        filed[subject] = (rk, held, other)
    all_cited = set()
    for (yr, after), rows in sorted(groups.items()):
        where = f"{yr} after round {after}"
        cites = [set(re.findall(rf"'({yr} round \d+)'", text)) for _k, _d, text in rows]
        cited = set().union(*cites)
        all_cited |= cited
        level = [t for t in ("drivers", "constructors")
                 if any(k[0] == t for k, _d, _x in rows)
                 and abs(sum(d for k, d, _x in rows if k[0] == t)) < 0.001]
        if not cited and not level:
            continue
        if len(cited) != 1 or any(c != cited for c in cites):
            faults.append(f"{where}: " + (f"{' and '.join(level)} net to zero"
                                          if level else "one cause")
                          + f" and the rows do not all cite one race "
                            f"({', '.join(sorted(cited)) or 'none'})")
            continue
        race = next(iter(cited))
        if int(race.rsplit(" ", 1)[1]) > after or race not in filed:
            faults.append(f"{where}: cites {race}, which carries no open "
                          f"finishing-order disagreement it could follow")
            continue
        change, why = order_points(db, *filed[race])
        if why:
            faults.append(f"{race}: the finishing-order disagreement {why}")
            continue
        tables = {t for t, source in db.execute(
            """SELECT DISTINCT table_type, source FROM standings WHERE year = ?
                 AND after_round = ? AND basis = 'running'""", (yr, after))
            if _is_formula1_source(source)}
        change = {k: d for k, d in change.items() if k[0] in tables}
        observed = {k: d for k, d, _x in rows}
        wrong = [f"{k[1]} {observed.get(k, 0.0):+g}, the orders give "
                 f"{change.get(k, 0.0):+g}" for k in sorted(observed.keys() | change.keys())
                 if abs(observed.get(k, 0.0) - change.get(k, 0.0)) > 0.001]
        if wrong:
            faults.append(f"{where}: {race} does not account for it - "
                          + ", ".join(wrong[:3]))
    faults += [f"{race}: carries a finishing-order disagreement no points row cites"
               for race in sorted(set(filed) - all_cited)]
    # Every declaration is on the record as declared. The other way round
    # is not asked: a computed cause is a row with no declaration.
    names = dict(db.execute("SELECT id, full_name FROM drivers"))
    for (yr, rnd), d in sorted(declared.items()):
        want = tuple(", ".join(names.get(i, i) for i in d[side])
                     for side in ("f1db", "classified"))
        got = filed.get(f"{yr} round {rnd}")
        if got is None or got[1:] != want:
            faults.append(f"{yr} round {rnd}: declared in RECLASSIFICATIONS and "
                          f"filed as {got[1:] if got else 'nothing'}")
    return faults


@section('STANDINGS')
def standings():
    # Every check here is scoped to ONE classification. The table now holds the
    # standings after every round of every season back to 1950 as well as the
    # official end-of-season rows, so an unscoped query mixes 77 seasons of
    # running totals together and every position looks like a 1.
    #
    # `basis` names the classification - 'final' for an end-of-season table,
    # 'running' for the total after `after_round` - and every row carries
    # both (DA-01). The hand-entered rows are the ones with a source of
    # formula1.com, one table per season, and those are what these checks
    # are about.
    # Scoped by SOURCE, not by shape. These checks are about the classification
    # formula1.com publishes, and F1DB holds its own table for the same
    # season - a correct second opinion, not a duplicate to trip over.
    one_table = con.execute("""SELECT year, table_type, COUNT(DISTINCT after_round)
        FROM standings WHERE source LIKE '%formula1.com%'
        GROUP BY year, table_type HAVING COUNT(DISTINCT after_round) > 1""").fetchall()
    check("formula1.com's rows are one table per season", not one_table,
          "; ".join(f"{r[0]} {r[1]}: {r[2]} rounds" for r in one_table))
    OFFICIAL = ("SELECT position, points FROM standings "
                "WHERE year=? AND table_type=? "
                "AND source LIKE '%formula1.com%' ORDER BY position")
    for y in recent_seasons():
        for t in ("drivers", "constructors"):
            rows = con.execute(OFFICIAL, (y, t)).fetchall()
            pos = [r[0] for r in rows]
            check(f"{y} {t} standings positions are 1..n with no gaps",
                  pos == list(range(1, len(pos) + 1)), str(pos[:5]))
            pts = [r[1] for r in rows]
            check(f"{y} {t} points are non-increasing down the order",
                  all(pts[i] >= pts[i + 1] for i in range(len(pts) - 1)))

    for y in recent_seasons():
        d = con.execute("""SELECT SUM(points) FROM standings WHERE year=?
            AND table_type='drivers'
            AND source LIKE '%formula1.com%'""", (y,)).fetchone()[0]
        c = con.execute("""SELECT SUM(points) FROM standings WHERE year=?
            AND table_type='constructors'
            AND source LIKE '%formula1.com%'""", (y,)).fetchone()[0]
        check(f"{y} driver points total equals constructor points total", d == c,
              f"drivers {d}, constructors {c}")

    # The check the whole per-round load is worth having. `seasons` holds the
    # champion, the runner-up and both their point totals for every season run,
    # entered independently of F1DB. The final standings table must reproduce
    # the champion, the champion's points and the runner-up, every year -
    # which is a far stronger test than one season's. The runner-up's points
    # are not compared here.
    season_rows = con.execute("""SELECT year, drivers_champion, champion_points,
        runner_up, runner_up_points FROM seasons
        WHERE drivers_champion IS NOT NULL AND champion_points IS NOT NULL
        ORDER BY year""").fetchall()
    # One read of the view, not one per season: a year filter is not pushed
    # into its window and CTEs, so each per-year query evaluated all of it.
    top_two = {}
    for r in con.execute("""SELECT id, year, driver_id, points, source
             FROM v_standings_final
            WHERE table_type='drivers' AND position IS NOT NULL
            ORDER BY year, position"""):
        top = top_two.setdefault(r["year"], [])
        if len(top) < 2:
            top.append(r)
    mismatch, compared = [], 0
    # Which seasons, and which rows of the final tables, a second publisher
    # agreed on (PM-15). `seasons` cites formula1.com, so a table that is
    # formula1.com's own compares it with itself and counts for nothing.
    agreed = {k: set() for k in ("champion", "points", "runner_up", "rows", "first")}
    for sr in season_rows:
        top = top_two.get(sr["year"], [])
        if len(top) < 2:
            continue
        compared += 1
        if not _is_formula1_source(top[0]["source"]):
            if top[0]["driver_id"] == sr["drivers_champion"]:
                agreed["champion"].add(sr["year"])
                agreed["rows"].add(top[0]["id"])
            if abs((top[0]["points"] or -1) - sr["champion_points"]) <= 0.001:
                agreed["points"].add(sr["year"])
                agreed["first"].add(top[0]["id"])
            if top[1]["driver_id"] == sr["runner_up"]:
                agreed["runner_up"].add(sr["year"])
                agreed["rows"].add(top[1]["id"])
        if (top[0]["driver_id"] != sr["drivers_champion"]
                or abs((top[0]["points"] or -1) - sr["champion_points"]) > 0.001):
            mismatch.append(f"{sr['year']} champion: seasons says "
                            f"{sr['drivers_champion']} on {sr['champion_points']}, "
                            f"standings says {top[0]['driver_id']} on "
                            f"{top[0]['points']}")
        elif (sr["runner_up"] and top[1]["driver_id"] != sr["runner_up"]):
            mismatch.append(f"{sr['year']} runner-up: seasons says "
                            f"{sr['runner_up']}, standings says "
                            f"{top[1]['driver_id']}")
    check("every season's champion and runner-up match the final standings",
          not mismatch, f"{compared} seasons compared"
          if not mismatch else "; ".join(mismatch[:3]),
          covers={"seasons.drivers_champion.vs_f1db_standings": agreed["champion"],
                  "seasons.champion_points.vs_f1db_standings": agreed["points"],
                  "seasons.runner_up.vs_f1db_standings": agreed["runner_up"],
                  "standings.position.vs_seasons": agreed["rows"],
                  "standings.points.vs_seasons": agreed["first"]})

    # A final row stands after the season's last round (DA-01); `as_of`
    # said 'final' beside it until it was retired after v2.24 (DA-31).
    early = con.execute("""SELECT year, table_type, COUNT(*) FROM standings s
         WHERE s.basis = 'final' AND s.after_round IS NOT
               (SELECT MAX(r.round) FROM races r WHERE r.year = s.year)
         GROUP BY 1, 2""").fetchall()
    check("every final standings row stands after its season's last round",
          not early, "; ".join(f"{r[0]} {r[1]} x{r[2]}" for r in early[:3]))
    # snapshot_date is the one thing `as_of` said that after_round and basis
    # do not: the day an official snapshot was published. Only a source that
    # dates its table gives one - formula1.com's running snapshot - so a date
    # anywhere else is a date nobody published, and two in one table would
    # be two snapshots under one after_round. And the date must fall where
    # the round puts it: on or after the race the table stands after, and
    # before the next one, or the table has counted a round it says it has
    # not. That is the value constrained, which the old prose check on
    # '(after round N)' was.
    undated = [tuple(r) for r in con.execute("""SELECT year, table_type,
               COUNT(DISTINCT snapshot_date), SUM(snapshot_date IS NULL)
          FROM standings WHERE basis = 'running' AND source LIKE '%formula1.com%'
         GROUP BY year, table_type
        HAVING COUNT(DISTINCT snapshot_date) <> 1 OR SUM(snapshot_date IS NULL) > 0""")]
    stray_dates = con.execute("""SELECT COUNT(*) FROM standings
         WHERE snapshot_date IS NOT NULL
           AND NOT (basis = 'running' AND source LIKE '%formula1.com%')""").fetchone()[0]
    check("every official snapshot carries one publication date, and no other row one",
          not undated and stray_dates == 0,
          "; ".join(f"{r[0]} {r[1]}: {r[2]} dates, {r[3]} rows undated" for r in undated[:3])
          + (f"; {stray_dates} other rows dated" if stray_dates else ""))
    misdated = con.execute("""SELECT DISTINCT s.year, s.table_type, s.after_round,
               s.snapshot_date, a.date_iso, n.date_iso FROM standings s
          LEFT JOIN races a ON a.year = s.year AND a.round = s.after_round
          LEFT JOIN races n ON n.year = s.year AND n.round = s.after_round + 1
         WHERE s.snapshot_date IS NOT NULL
           AND NOT COALESCE(s.snapshot_date >= a.date_iso
                            AND (n.date_iso IS NULL OR s.snapshot_date < n.date_iso), 0)
        """).fetchall()
    check("every snapshot's date falls between the round it stands after and the next",
          not misdated, "; ".join(f"{r[0]} {r[1]} after round {r[2]} dated {r[3]}, "
                                  f"races {r[4]} and {r[5]}" for r in misdated[:3]))

    # Which rows are a season's table, read here independently of the view:
    # a finished season's final rows, otherwise each source's running rows
    # after the last round that source has counted. Everything below that
    # asks what the view should hold asks this, in Python, and not the view's
    # own SQL.
    finished = {(r[0], r[1]) for r in con.execute(
        "SELECT DISTINCT year, table_type FROM standings WHERE basis = 'final'")}
    reach = {(r[0], r[1], r[2]): r[3] for r in con.execute(
        """SELECT year, table_type, source, MAX(after_round) FROM standings
            WHERE basis = 'running' GROUP BY year, table_type, source""")}
    # One key per entrant across both tables: the table_type in front of the
    # id is what keeps the four ids that are both a driver and a constructor
    # apart (DA-10).
    def eid(r):
        return r["driver_id"] or r["constructor_id"]

    classified = {}
    for r in con.execute("""SELECT id, year, table_type, driver_id, constructor_id,
            engine_id, position, position_text, team, after_round, basis, source
            FROM standings"""):
        season_ = (r["year"], r["table_type"])
        if (r["basis"] == "final" if season_ in finished
                else r["after_round"] == reach[season_ + (r["source"],)]):
            classified.setdefault(season_ + (eid(r),), []).append(r)
    view_rows = con.execute("SELECT * FROM v_standings_final").fetchall()

    # v_standings_final is the answer to "who finished where" and is what the
    # exports and the pages read. Its one job is to fold two sources' rows for
    # one entity into one without folding one source's two entries; the first
    # check is that fold, the second that nothing fell out of it.
    two = con.execute("""SELECT COUNT(*) FROM (
        SELECT year, table_type, driver_id, constructor_id FROM v_standings_final
        GROUP BY 1, 2, 3, 4 HAVING COUNT(DISTINCT source) > 1)""").fetchone()[0]
    check("v_standings_final shows each entity from one source", two == 0,
          f"{two} entity-seasons from two sources")
    lost = len(set(classified) - {(f["year"], f["table_type"], eid(f))
                                  for f in view_rows})
    check("v_standings_final keeps every entity the final table holds", lost == 0,
          f"{lost} entity-seasons dropped")
    # A table is one moment. Where every row of one source outranks the other
    # this holds by construction; an entity only one source lists would put
    # it on that source's round beside everyone else's, and the table would
    # read as one table after two different rounds - which as_of used to mix
    # without anything saying so (review finding on #39).
    mixed = con.execute("""SELECT year, table_type, GROUP_CONCAT(DISTINCT after_round)
        FROM v_standings_final GROUP BY year, table_type
        HAVING COUNT(DISTINCT after_round) > 1""").fetchall()
    check("each season's table in v_standings_final stands after one round",
          not mixed, "; ".join(f"{r[0]} {r[1]}: rounds {r[2]}" for r in mixed[:3]))
    for y in recent_seasons():
        n, d = con.execute("""SELECT COUNT(*), COUNT(DISTINCT driver_id)
            FROM v_standings_final WHERE year=? AND table_type='drivers'""",
            (y,)).fetchone()
        check(f"{y} drivers' final table is one row per driver", n == d,
              f"{n} rows, {d} drivers")

    # WHICH row survives, not just how many: the one whose table has counted
    # the most rounds, and formula1.com's where both stand after the same
    # round. A front-end review flipped the view's ORDER BY on a copy and every
    # count-based check still passed while Antonelli showed 242 instead of 267.
    # The rule this replaced - "the larger total" - kept Gasly and Alpine on a
    # round-12 snapshot beside a round-14 table (AF-35), and this check passed
    # it, because it tested the rule rather than what the rule is for. So the
    # moment each row stands at is its after_round, on the rows the season's
    # table is read from above.
    counted = {}
    for key_, rows_ in classified.items():
        for r in rows_:
            counted.setdefault(key_, {})[r["source"]] = r["after_round"]
    stale = []
    for yr_, kind_, eid_, src_ in con.execute(
            """SELECT DISTINCT year, table_type, COALESCE(driver_id, constructor_id),
                      source FROM v_standings_final"""):
        by_src = counted.get((yr_, kind_, eid_), {})
        best = max((n for n in by_src.values() if n is not None), default=None)
        kept = by_src.get(src_)
        official = [s for s, n in by_src.items() if n == best and _is_formula1_source(s)]
        if best is not None and (kept != best or (official and src_ not in official)):
            stale.append(f"{yr_} {kind_} {eid_}: kept {src_} at round {kept}, "
                         f"another source stands after round {best}")
    check("v_standings_final keeps the source that has counted the most rounds",
          not stale, "; ".join(stale[:3]))
    # And the fill, every column of every row, derived again here: a blank in
    # the kept row takes the other source's value where the other source
    # holds exactly one row for the entity, and stays blank where it holds
    # none or two. The lowest id of two was the rule until DA-01, which would
    # have given both of a two-entry source's kept rows the first entry's
    # position and engine; the second half of this check is what refuses it.
    misfilled = []
    for f in view_rows:
        rows_ = classified.get((f["year"], f["table_type"], eid(f)), [])
        own = next((r for r in rows_ if r["id"] == f["id"]), None)
        others = [r for r in rows_ if r["source"] != f["source"]]
        one = others[0] if len(others) == 1 else None
        for col in ("position", "position_text", "engine_id", "team"):
            want = (own[col] if own is not None and own[col] is not None
                    else one[col] if one is not None else None)
            if own is None or f[col] != want:
                misfilled.append(f"{f['year']} {f['table_type']} {eid(f)} "
                                 f"{col}: {f[col]!r}, should be {want!r}")
    check("v_standings_final fills a blank from the other source's one row, "
          "and only from that", not misfilled, "; ".join(misfilled[:3]))

    # The other half of the contract. Folding two sources must not fold one
    # source's two entries: for every entity-season the view holds exactly as
    # many rows as the kept source holds in the table. A view rewritten to one
    # row per entity passes every check above and silently erases 2018 Force
    # India's excluded entry and two of Cooper's three 1960 engines; this is
    # the check that refuses it, and the two are pinned by name as well.
    in_view = Counter((f["year"], f["table_type"], eid(f), f["source"])
                      for f in view_rows)
    folded = sum(1 for (y_, t_, e_, s_), n_ in in_view.items()
                 if n_ != sum(1 for r in classified.get((y_, t_, e_), [])
                              if r["source"] == s_))
    check("v_standings_final keeps every entry the kept source asserts",
          folded == 0, f"{folded} entity-seasons with a different row count")

    # The check that constrains the VALUE and not the rule. The fold assumes
    # the sources agree at any one round; where the official snapshot and
    # F1DB's table after the same round differ, that is a disagreement the
    # build must have filed, or a new one has arrived.
    unfiled, snap_agreed, f1db_agreed = [], set(), set()
    pts_text = lambda v: str(int(v)) if float(v).is_integer() else str(v)  # noqa: E731
    for yr_, kind_, eid_, snap_, rnd_, sid_ in con.execute("""
        SELECT s.year, s.table_type, COALESCE(s.driver_id, s.constructor_id),
               s.points, s.after_round, s.id
          FROM standings s
         WHERE s.basis = 'running' AND s.source LIKE '%formula1.com%'"""):
        f1db_ = con.execute("""SELECT points, id FROM standings
            WHERE year=? AND table_type=? AND COALESCE(driver_id, constructor_id)=?
              AND after_round=?
              AND basis = 'running' AND source LIKE '%f1db%'""",
            (yr_, kind_, eid_, rnd_)).fetchone()
        if f1db_ and f1db_[0] is not None and abs(f1db_[0] - snap_) <= 0.001:
            snap_agreed.add(sid_)
            f1db_agreed.add(f1db_[1])
        elif f1db_ and f1db_[0] is not None:
            subj_ = con.execute(
                "SELECT full_name FROM drivers WHERE id=?" if kind_ == "drivers"
                else "SELECT name FROM constructors WHERE id=?", (eid_,)).fetchone()
            # Open, and about this entity: a tidying pass that marked one
            # resolved would take it off the page, and this is what says so.
            filed = con.execute("""SELECT 1 FROM discrepancies
                WHERE kind = 'running-table' AND tbl = 'standings'
                  AND row_key = ? AND field = 'points'
                  AND subject = ? AND stored_value = ?
                  AND derived_value = ? AND status = 'open'""",
                (f"{yr_}|{kind_}|{rnd_}|running|"
                 + (eid_ if kind_ == "drivers" else f"|{eid_}"),
                 subj_[0] if subj_ else eid_,
                 pts_text(snap_), pts_text(f1db_[0]))).fetchone()
            if not filed:
                unfiled.append(f"{yr_} {kind_} {eid_} {snap_} v {f1db_[0]}")
    check("every points disagreement between the official snapshot and F1DB is filed",
          not unfiled, "; ".join(unfiled[:3]),
          covers={"standings.points.official_snapshot_vs_f1db": snap_agreed,
                  "standings.points.f1db_vs_official_snapshot": f1db_agreed})
    # Its counterpart (AF-34): where one race is the cause, it is filed on the
    # race - otherwise the cause is there nine times over as season totals and
    # nowhere on the race - and the orders filed there prove it (AF-39).
    from data.current import RECLASSIFICATIONS
    uncaused = points_cause_faults(con, RECLASSIFICATIONS)
    check("a points disagreement caused by one race is filed on that race, whose "
          "two orders account for it exactly",
          not uncaused, "; ".join(uncaused[:3]))
    # The view is a classification: positions 1..n, points non-increasing.
    for y in recent_seasons():
        for t in ("drivers", "constructors"):
            rows = con.execute("""SELECT position, points FROM v_standings_final
                WHERE year=? AND table_type=? AND position IS NOT NULL
                ORDER BY position""", (y, t)).fetchall()
            pos = [r[0] for r in rows]
            check(f"v_standings_final {y} {t} positions are 1..n with no gaps",
                  pos == list(range(1, len(pos) + 1)), str(pos[:5]))
            pts_ = [r[1] for r in rows]
            check(f"v_standings_final {y} {t} points are non-increasing",
                  all(pts_[i] >= pts_[i + 1] for i in range(len(pts_) - 1)))
    # A season built from two sources need not balance where they disagree;
    # it is worth knowing when it does not.
    for y in recent_seasons():
        d_, c_ = (con.execute("""SELECT SUM(points) FROM v_standings_final
            WHERE year=? AND table_type=?""", (y, t)).fetchone()[0]
                  for t in ("drivers", "constructors"))
        warn(f"{y} published drivers' and constructors' totals agree",
             d_ == c_, "" if d_ == c_ else
             f"drivers {d_}, constructors {c_} - the sources disagree, see discrepancies")
    # The new unique index makes INSERT OR IGNORE able to drop a row silently;
    # the floor under standings in the_full_classification is what would say so.
    for yr_, eid_, want_ in ((2018, "force-india", 2), (1960, "cooper", 3)):
        got_ = con.execute("""SELECT COUNT(*) FROM v_standings_final
            WHERE year=? AND table_type='constructors' AND constructor_id=?""",
            (yr_, eid_)).fetchone()[0]
        check(f"{yr_} {eid_} keeps its {want_} entries in the final table",
              got_ == want_, f"{got_} rows")
    # The table-level UNIQUE is gone (DA-01): once after_round was filled it
    # refused the 2018 pair above, and ux_standings_identity carries
    # position_text for exactly that pair. Which leaves position_text able to
    # tell ANY two rows apart - a running row loaded twice with its position
    # changed would stand twice and no count would notice. So the key without
    # it must break for that one declared pair and nothing else.
    apart = [tuple(r) for r in con.execute("""SELECT year, table_type,
               COALESCE(driver_id, constructor_id), basis
        FROM standings
        GROUP BY year, table_type, after_round, basis, driver_id, constructor_id,
                 COALESCE(engine_id, ''), source
        HAVING COUNT(*) > 1""")]
    check("only 2018 Force India's final pair needs position_text to tell two rows apart",
          apart == [(2018, "constructors", "force-india", "final")],
          "; ".join(" ".join(map(str, r)) for r in apart[:3]))
    # engine_id is F1DB's namespace, and the column comment says so (DA-11).
    # A value from anywhere else - this database's own engine_manufacturers
    # ids, say, which spell Ferrari 'ferrari-eng' - would make a join on
    # engines drop the row in silence.
    stray = con.execute("""SELECT COUNT(*), GROUP_CONCAT(DISTINCT engine_id)
        FROM standings WHERE engine_id IS NOT NULL
          AND engine_id NOT IN (SELECT f1db_manufacturer_id FROM engines)"""
        ).fetchone()
    check("every standings engine_id is an F1DB engine-manufacturer id",
          stray[0] == 0, f"{stray[0]} rows: {stray[1]}")
    # entity is the register's name for the entrant, on every row of every
    # source (DA-29). The formula1.com final row once said 'Kick Sauber' where
    # every F1DB round said 'Sauber', so one season's tables named one team
    # two ways. Equality with the register is stronger than one name per
    # (year, table_type, id), and is the rule both loaders follow.
    named = con.execute("""SELECT s.year, s.table_type,
               COALESCE(s.driver_id, s.constructor_id), s.entity,
               COALESCE(d.full_name, c.name)
        FROM standings s
        LEFT JOIN drivers d ON s.table_type = 'drivers' AND d.id = s.driver_id
        LEFT JOIN constructors c ON s.table_type = 'constructors'
                                AND c.id = s.constructor_id
        WHERE s.entity IS NOT COALESCE(d.full_name, c.name)""").fetchall()
    check("every standings entity is the register's name for its entrant",
          not named, f"{len(named)} rows: " + "; ".join(
              f"{y} {t} {i}: {e!r}, register {r!r}"
              for y, t, i, e, r in named[:4]))


@section('STANDINGS ARE THE SUM OF THE RESULTS')
def standings_are_the_sum_of_the_results():
    """A running championship total is what the entrant scored in the rounds
    up to it. It is the only cross-check that can see a standings file which
    was not updated - comparing one source's table with another source's
    table cannot, and for 2026 round 14 did not: F1DB published round 13's
    constructor totals under round 14 and the site showed Mercedes on 468
    while their drivers held 503 between them.

    What this constrains, said plainly, because the honest answer is not the
    flattering one. `build.py` corrects a round that repeats the one before
    it and stops the build on any other disagreement, so a database this
    build produced cannot fail the first check here: it either agrees or the
    build never finished. Its work is against an artefact edited by hand or
    merged rather than rebuilt - which `AGENTS.md` forbids and `ci.yml`
    compares for - and against the rule being weakened later, which the
    declaration checks below are the whole point of. The count of rows
    compared is printed rather than written down, because a figure typed into
    a docstring is one nobody re-measures.

    The floors, the six declared adjustments, the one alias and the
    multi-engine exemption are in `data/current.py`. An entity whose results
    cannot be found at all stops the build rather than being skipped: 104
    rows sat in that state under the first version of this check and could
    not have failed it however wrong they were.
    """
    standings_rule = _tool("standings_rule")

    from data.current import (STANDINGS_ACCUMULATE_FROM,
                              STANDINGS_ADJUSTMENTS)

    try:
        bad = standings_rule.violations(con)
    except standings_rule.Unmappable as e:
        check("every championship table joins to the results it is the sum of",
              False, str(e))
        return
    compared = con.execute(
        f"""SELECT COUNT(*) FROM standings s WHERE {standings_rule.SCOPE}
             AND s.points IS NOT NULL
             AND COALESCE(s.driver_id, s.constructor_id) IS NOT NULL
             AND s.year >= (CASE s.table_type WHEN 'drivers' THEN ? ELSE ? END)""",
        (STANDINGS_ACCUMULATE_FROM["drivers"],
         STANDINGS_ACCUMULATE_FROM["constructors"])).fetchone()[0]
    check("every championship table joins to the results it is the sum of", True,
          f"{compared:,} rows in the rule's scope")
    check("every championship total is the sum of what the cars scored",
          not bad,
          ("; ".join(standings_rule.describe(v) for v in bad[:4])
           + (f" (+{len(bad) - 4} more)" if len(bad) > 4 else "")) if bad else "")

    # A declaration is only worth something while it still describes
    # something. An adjustment nobody needs is a claim about this database
    # that has quietly stopped being true, and the next one is written by
    # copying it.
    # One derivation for all six: with no adjustments declared, every row an
    # adjustment exists for must appear. Six separate runs asked the same
    # question six times and cost 40 seconds of the build's gate.
    undeclared = standings_rule.violations(con, adjustments={})
    needed = {(v["table_type"], v["year"], standings_rule.ident(v)) for v in undeclared}
    unused = [f"{t} {y} {e}" for (t, y, e) in STANDINGS_ADJUSTMENTS
              if (t, y, e) not in needed]
    check("every declared adjustment is still one", not unused, ", ".join(unused))

    # The one exemption with nothing above it to keep it honest: a
    # constructor that takes a second engine mid-season leaves the rule for
    # its whole season, and nothing would say so. Pinned to its measured size
    # so that growing it is a decision (review finding, #583).
    from data.current import STANDINGS_MULTI_ENGINE_UNCHECKED as unchecked
    seasons, rows = con.execute(
        f"""WITH multi AS (
             SELECT year, constructor_id FROM standings
              WHERE table_type='constructors' AND {standings_rule.SCOPE}
              GROUP BY year, constructor_id
             HAVING COUNT(DISTINCT COALESCE(engine_id, '')) > 1)
           SELECT (SELECT COUNT(*) FROM multi),
                  (SELECT COUNT(*) FROM standings s JOIN multi m
                     ON m.year = s.year AND m.constructor_id = s.constructor_id
                    WHERE s.table_type='constructors'
                      AND {standings_rule.SCOPE})""").fetchone()
    check("the multi-engine exemption is the size it is declared to be",
          (seasons, rows) == (unchecked["entity_seasons"], unchecked["rows"]),
          f"{seasons} entity-seasons and {rows} rows against "
          f"{unchecked['entity_seasons']} and {unchecked['rows']} declared")

    # And the floors, the same way round: the season before each one must hold
    # a row the rule would refuse, or the floor is later than its evidence.
    for table, floor in STANDINGS_ACCUMULATE_FROM.items():
        below = standings_rule.violations(con, floors={table: 0}, adjustments={})
        earlier = [v for v in below
                   if v["table_type"] == table and v["year"] < floor]
        check(f"{table} standings are the plain sum from {floor} and not before",
              bool(earlier),
              f"nothing before {floor} disagrees, so the floor is later than "
              f"the evidence for it" if not earlier
              else f"last is {max(v['year'] for v in earlier)}")


@section('RACE RESULTS')
def race_results():
    w26 = winners_in(season_in_progress())
    # The last season in the database is the one still being run, and how many of
    # its rounds have happened is a fact that changes every other weekend. Asserting
    # a number here would mean a hand-edit stood between a harvest refresh and the
    # season moving on, so what is asserted instead is the SHAPE the season must
    # have whatever week it is: rounds are completed in order, from the first, and
    # never more of them than the calendar holds.
    # The season still being run, which is not necessarily the last one in
    # the database: a calendar announced for a season that has not started
    # has run none of its rounds and would fail every shape check below.
    CURRENT = season_in_progress()
    for y in (CURRENT - 1, CURRENT):
        got = con.execute("""SELECT COUNT(*) FROM races
            WHERE year=? AND status='completed'""", (y,)).fetchone()[0]
        scheduled = con.execute("SELECT rounds FROM seasons WHERE year=?",
                                (y,)).fetchone()[0]
        if y == CURRENT:
            check(f"{y} has run no more rounds than its calendar holds",
                  got <= scheduled, f"{got} completed of {scheduled}")
        else:
            check(f"{y} has {scheduled} completed races", got == scheduled,
                  f"got {got}")
        rounds = [r[0] for r in con.execute("""SELECT round FROM races
            WHERE year=? AND status='completed' ORDER BY round""", (y,))]
        check(f"{y} completed rounds run 1..{got} with no gaps",
              rounds == list(range(1, got + 1)))

    # The season before the one being run: complete, so its tally is a fixed
    # number, and 24 stays written out because it is the fact being checked.
    PREVIOUS = CURRENT - 1
    w25 = winners_in(PREVIOUS)
    check(f"{PREVIOUS} win tally sums to 24", sum(w25.values()) == 24)
    print(f"        {PREVIOUS} winners:", ", ".join(f"{k} {v}" for k, v in w25.most_common()))
    print(f"        {CURRENT} winners:", ", ".join(f"{k} {v}" for k, v in w26.most_common()))

    # the previous season's champion must have won at least one race that year
    c25id = con.execute("SELECT drivers_champion FROM seasons WHERE year=?",
                        (PREVIOUS,)).fetchone()[0]
    check(f"{PREVIOUS} champion appears in the {PREVIOUS} race winners", c25id in w25)

    # Every code a results table prints in place of a number - DNQ, NC, PL -
    # is a glossary term, in the source's own spelling (CD-09). The codes are
    # printed verbatim on every classification, and the site links each
    # results table's Pos, Result or Championship header to the glossary's
    # results category (the one mark covers the Grid column's PL); a code the
    # glossary does not hold would be a link to a page that does not define
    # it. Read from the tables rather than listed here, so the next code a
    # harvest brings in fails this until data/technical.py defines it.
    printed = {}
    for table, column in (("race_entries", "position_text"), ("race_entries", "grid_text"),
                          ("sprint_results", "position_text"), ("qualifying", "position_text"),
                          ("standings", "position_text")):
        for (code,) in con.execute(
                f"SELECT DISTINCT {column} FROM {table} "
                f"WHERE {column} IS NOT NULL AND CAST({column} AS TEXT) GLOB '*[^0-9]*'"):
            printed.setdefault(code, []).append(f"{table}.{column}")
    defined = {t for (t,) in con.execute("SELECT term FROM glossary WHERE category = 'results'")}
    undefined = sorted(set(printed) - defined)
    check("every results code the tables print is defined in the glossary",
          bool(printed) and not undefined,
          "; ".join(f"{c} ({', '.join(printed[c])})" for c in undefined))


@section('HARVESTED RACE RESULTS')
def harvested_race_results():
    yrs = [r[0] for r in con.execute("SELECT DISTINCT year FROM races ORDER BY year")]
    last = last_season()
    check(f"races cover every season 1950-{last}",
          yrs == list(range(1950, last + 1)), f"{len(yrs)} seasons")

    bad = []
    for y, n in con.execute("""SELECT year, COUNT(*) FROM races
        WHERE status='completed' GROUP BY year"""):
        stored = con.execute("SELECT rounds FROM seasons WHERE year=?", (y,)).fetchone()[0]
        # A finished season must match the calendar it ran. A season still
        # being run is checked against itself — it can be short of its calendar,
        # never past it — because "how many rounds have been run by now" is not a
        # constant and does not belong in a source file. Asked of the year
        # rather than of MAX(year), so an announced calendar sitting above it
        # does not turn the season in progress into a finished one.
        unrun = con.execute("""SELECT COUNT(*) FROM races
            WHERE year = ? AND status != 'completed'""", (y,)).fetchone()[0]
        if unrun:
            expected = n if n <= stored else stored
        else:
            expected = stored
        if n != expected:
            bad.append(f"{y}: {n} completed vs {expected} rounds")
    check("completed race count per season matches the rounds recorded",
          not bad, "; ".join(bad))

    bad = []
    for y in yrs:
        rs = [r[0] for r in con.execute(
            "SELECT round FROM races WHERE year=? ORDER BY round", (y,))]
        if rs != list(range(1, len(rs) + 1)):
            bad.append(str(y))
    check("rounds are contiguous 1..n in every season", not bad, "; ".join(bad))

    orphan = con.execute("""SELECT COUNT(*) FROM races r WHERE r.status='completed'
        AND NOT EXISTS (SELECT 1 FROM race_entries e
                        WHERE e.race_id=r.id AND e.finish_position=1)""").fetchone()[0]
    check("every completed race has a winner", orphan == 0, f"{orphan} without")

    nocons = con.execute("""SELECT COUNT(*) FROM race_entries e
        WHERE e.finish_position=1 AND e.constructor_id IS NULL""").fetchone()[0]
    check("only the Indianapolis 500 winners lack a constructor", nocons == 11,
          f"{nocons} (expected 11: Indy 1950-1960)")
    indy = con.execute("""SELECT COUNT(*) FROM race_entries e JOIN races r ON r.id=e.race_id
        WHERE e.finish_position=1 AND e.constructor_id IS NULL
          AND r.gp_id='indianapolis-500'""").fetchone()[0]
    check("all constructor-less winners are Indianapolis 500s", indy == nocons)

    # Shared drives. This used to assert a count of exactly 3, which was the
    # number the winner harvest happened to record - a constant, not a property.
    # The full classification finds 42 races with a shared car, which is correct:
    # sharing was routine in the 1950s and only died out in the 1960s. So check
    # what is actually true of a shared drive instead of how many there are.
    shared_races = con.execute("""SELECT COUNT(DISTINCT race_id) FROM race_entries
        WHERE shared_drive = 1""").fetchone()[0]
    late = con.execute("""SELECT r.year, r.name_used FROM races r
        JOIN race_entries e ON e.race_id = r.id AND e.shared_drive = 1
        WHERE r.year > 1964 GROUP BY r.id ORDER BY r.year""").fetchall()
    check("no shared drive after 1964, when the practice ended", not late,
          "; ".join(f"{r[0]} {r[1]}" for r in late))
    noplace = con.execute("""SELECT COUNT(*) FROM race_entries
        WHERE shared_drive = 1 AND finish_position IS NULL""").fetchone()[0]
    check("every shared drive is a classified finish", noplace == 0,
          f"{noplace} with no position")
    print(f"  [info] {shared_races} races have a shared car. The two drivers are "
          f"not always both present: this register holds a few hundred of the "
          f"~780 who have started a Grand Prix, so a co-driver outside it is "
          f"skipped rather than invented")


@section('WIN TALLIES: stored figures vs figures derived from race results')
def win_tallies_stored_figures_vs_figures_derived_from_r():
    bad = []
    for r in con.execute("""SELECT id, full_name, wins FROM drivers WHERE wins IS NOT NULL"""):
        d = con.execute("""SELECT COUNT(*) FROM race_entries
            WHERE driver_id=? AND finish_position=1""", (r["id"],)).fetchone()[0]
        if r["wins"] != d:
            bad.append(f"{r['full_name']}: stored {r['wins']}, derived {d}")
    check("every driver win total equals the number of races they won", not bad,
          "; ".join(bad))

    bad, counted = [], set()
    for r in con.execute("""SELECT id, name, wins FROM constructors WHERE wins IS NOT NULL"""):
        d = con.execute("""SELECT COUNT(DISTINCT race_id) FROM race_entries
            WHERE constructor_id=? AND finish_position=1""", (r["id"],)).fetchone()[0]
        if r["wins"] != d:
            bad.append(f"{r['name']}: stored {r['wins']}, derived {d}")
        else:
            counted.add(r["id"])
    check("every constructor win total equals the number of races it won", not bad,
          "; ".join(bad), covers={"constructors.wins.sum": counted})

    # A constructor still racing has no typed total to hold to the records -
    # build.py derives it, and refuses a typed one, because a typed one went
    # stale with the next win and stopped the refresh (CR-117, #1279). So its
    # derived total is held to F1DB's published one instead, from the release
    # the harvest was read from: the race records against a total someone
    # else counted, not against themselves. F1DB's ids are summed onto this
    # register's through the mapping the race records were loaded with; an id
    # whose meaning depends on the season cannot be apportioned that way, so
    # a constructor still racing that one maps onto by season fails here.
    harvest = harvest_module()
    release, published = harvest.load_f1db_constructor_totals()
    harvested = harvest.f1db_harvest_release()
    check("F1DB's constructor totals are from the release the harvest was read from",
          release == harvested, "" if release == harvested else
          f"totals {release}, harvest {harvested}: rerun tools/f1db_totals_fetch.py")
    onto = {}
    for f1db_id, w in published.items():
        onto.setdefault(harvest.constructor_for_f1db(f1db_id), []).append(w)
    by_season = {t for spans in harvest.F1DB_CONSTRUCTORS_BY_YEAR.values()
                 for _lo, _hi, t in spans}
    racing = con.execute("""SELECT id, name, wins FROM constructors
        WHERE last_entry IS NULL OR active = 1 ORDER BY id""").fetchall()
    # A total that counts a win F1DB alone has given is F1DB's against F1DB's
    # own, and is not counted as covered (PM-15).
    f1db_word = {c for (c,) in con.execute("""SELECT DISTINCT constructor_id
        FROM race_entries WHERE finish_position = 1 AND source = ?""",
        (harvest.F1DB_SOURCE,))}
    bad, agreed = [], set()
    for r in racing:
        if r["id"] in by_season:
            bad.append(f"{r['name']}: F1DB's total for it is split by season")
        elif r["id"] not in onto:
            bad.append(f"{r['name']}: F1DB {release} publishes no total")
        elif r["wins"] != sum(onto[r["id"]]):
            bad.append(f"{r['name']}: F1DB {release} publishes {sum(onto[r['id']])}, "
                       f"got {r['wins']}")
        elif r["id"] not in f1db_word:
            agreed.add(r["id"])
    check("every constructor still racing holds the win total F1DB publishes",
          bool(racing) and not bad,
          "; ".join(bad) if racing else "no constructor is still racing",
          covers={"constructors.wins.vs_f1db_total": agreed})

    # A race entry's constructor must have been entering races that season. This
    # check did not exist until the constructor register was extended, and its
    # absence is why Zhou Guanyu's fastest laps at Suzuka 2022 and Bahrain 2023
    # sat against Alfa Romeo - a constructor whose last entry was 1985 - for as
    # long as they did. F1DB's `alfa-romeo` covers the 1950-51 works team, the
    # 1979-85 works return, and the name Sauber raced under from 2019; this
    # register's covers only the first two.
    era = con.execute("""SELECT r.year, c.name, c.first_entry, c.last_entry,
            COUNT(*) n
        FROM race_entries e JOIN races r ON r.id = e.race_id
        JOIN constructors c ON c.id = e.constructor_id
        WHERE c.first_entry IS NOT NULL
          AND (r.year < c.first_entry
               OR (c.last_entry IS NOT NULL AND r.year > c.last_entry))
        GROUP BY r.year, c.id ORDER BY r.year""").fetchall()
    check("no entry is credited to a constructor that was not racing that season",
          not era,
          "; ".join(f"{r[0]}: {r[1]} ({r[2]}-{r[3]}) x{r[4]}" for r in era[:5]),
          covers={"race_entries.constructor_id.in_its_seasons": {
              r[0] for r in con.execute("""SELECT e.id, r.year, c.first_entry, c.last_entry
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN constructors c ON c.id = e.constructor_id""")
              if r[2] is not None and r[2] <= r[1] and (r[3] is None or r[1] <= r[3])}})

    # And the championship table names the same entrant the results do. The
    # two are loaded from different F1DB files through the same mapping, and
    # for 2019-2023 they disagreed: standings said `alfa-romeo`, the results
    # `sauber`, because the standings loader cached the mapping on the id
    # alone and whichever season came first answered for all of them. A
    # reader saw Alfa Romeo in the table and Sauber in the results of the
    # same season, and a join on the id found nothing (DA-28). Every row, in
    # every season and both tables, and no exceptions to declare. A row with
    # no id at all joins nothing either, so it fails here rather than being
    # passed over: the F1DB loader skips what it cannot resolve, but a
    # hand-entered row could still arrive without one (review finding, #594).
    split = con.execute("""SELECT s.year, s.table_type,
               COALESCE(s.driver_id, s.constructor_id,
                        '(no id: ' || s.entity || ')'), COUNT(*)
        FROM standings s
        WHERE NOT EXISTS (
              SELECT 1 FROM race_entries e JOIN races r ON r.id = e.race_id
              WHERE r.year = s.year
                AND (CASE s.table_type WHEN 'drivers' THEN e.driver_id = s.driver_id
                                       ELSE e.constructor_id = s.constructor_id END))
        GROUP BY s.year, s.table_type, s.driver_id, s.constructor_id
        ORDER BY s.year""").fetchall()
    check("every championship-table entrant has a race entry under the same id "
          "that season", not split,
          "; ".join(f"{r[0]} {r[1]} {r[2]} x{r[3]}" for r in split[:5]))

    total = con.execute("SELECT COUNT(*) FROM races WHERE status='completed'").fetchone()[0]
    credits = con.execute("""SELECT COUNT(*) FROM race_entries
        WHERE finish_position = 1""").fetchone()[0]
    print(f"        {total} races, {credits} win credits, "
          f"{con.execute('SELECT COUNT(DISTINCT driver_id) FROM race_entries WHERE finish_position=1').fetchone()[0]}"
          " distinct winners")


@section('POLE POSITION AND FASTEST LAP')
def pole_position_and_fastest_lap():
    done = con.execute("SELECT COUNT(*) FROM races WHERE status='completed'").fetchone()[0]
    # Not a literal. Two independent definitions of "this race happened" — the
    # calendar's status, and the existence of a classification — have to agree,
    # which is a stronger statement than a number somebody remembered to update,
    # and it survives the season moving on.
    classified = con.execute("""SELECT COUNT(DISTINCT race_id) FROM race_entries
        WHERE finish_position IS NOT NULL""").fetchone()[0]
    check("every completed race has a classification, and vice versa",
          done == classified, f"{done} completed, {classified} with results")
    # Pole and fastest lap do NOT arrive with the classification. The result
    # harvest is F1DB; pole and fastest lap are their own harvests, so a race that
    # has just been run lands here with a full finishing order and neither of
    # those two facts until the next harvest catches up. That is a lag, not a
    # defect, and it is confined to the season in progress — so the assertion is
    # that every OLDER race has them, and the current season's stragglers are
    # named in a warning rather than failing a build.
    # The season being run, not MAX(year) FROM races: the lag this warning
    # exists to tolerate is in the season being harvested, and a calendar
    # announced above it holds no completed race to straggle. Read from the
    # calendar, the window would close on the season that needs it - the next
    # current-season race to land without its pole harvest would fail the build instead
    # of being named here.
    CURRENT_YEAR = season_in_progress()

    def _missing(column):
        return [(r[0], r[1]) for r in con.execute(f"""
            SELECT r.year, r.round FROM races r WHERE r.status = 'completed'
              AND NOT EXISTS (SELECT 1 FROM race_entries e
                              WHERE e.race_id = r.id AND e.{column} = 1)
            ORDER BY r.year, r.round""")]

    nopole = _missing("pole")
    settled = [x for x in nopole if x[0] != CURRENT_YEAR]
    check("pole recorded for every completed race before the current season",
          not settled, "; ".join(f"{y} r{r}" for y, r in settled[:5]))
    warn(f"pole recorded for every {CURRENT_YEAR} race run so far",
         not [x for x in nopole if x[0] == CURRENT_YEAR],
         "; ".join(f"r{r}" for y, r in nopole if y == CURRENT_YEAR))

    # 2021 Belgium is the one settled race with no fastest lap: two laps behind
    # the safety car, no racing lap set, so there is nothing to record. It is
    # declared in known_gaps, whose race count is now that gap's measure of
    # this same set (DA-16) - so the count is checked by re-running the
    # measure, below, and this pins the set itself to the one race.
    nofl = _missing("fastest_lap")
    settled_fl = [x for x in nofl if x[0] != CURRENT_YEAR]
    check("the only settled race without a fastest lap is 2021 Belgium",
          settled_fl == [(2021, 12)], str(settled_fl))
    warn(f"fastest lap recorded for every {CURRENT_YEAR} race run so far",
         not [x for x in nofl if x[0] == CURRENT_YEAR],
         "; ".join(f"r{r}" for y, r in nofl if y == CURRENT_YEAR))

    orph = con.execute("""SELECT COUNT(*) FROM race_entries e
        WHERE NOT EXISTS (SELECT 1 FROM drivers d WHERE d.id = e.driver_id)""").fetchone()[0]
    check("every entry resolves to a driver", orph == 0, f"{orph} orphans")
    orph = con.execute("""SELECT COUNT(*) FROM race_entries e
        WHERE NOT EXISTS (SELECT 1 FROM races r WHERE r.id = e.race_id)""").fetchone()[0]
    check("every entry resolves to a race", orph == 0, f"{orph} orphans")
    orph = con.execute("""SELECT COUNT(*) FROM races r
        WHERE NOT EXISTS (SELECT 1 FROM grands_prix g WHERE g.id = r.gp_id)""").fetchone()[0]
    check("every race resolves to a grand prix", orph == 0, f"{orph} orphans")
    orph = con.execute("""SELECT COUNT(*) FROM races r WHERE r.circuit_id IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM circuits c WHERE c.id = r.circuit_id)""").fetchone()[0]
    check("every race circuit resolves", orph == 0, f"{orph} orphans")

    dup = con.execute("""SELECT race_id, driver_id, COUNT(*) n FROM race_entries
        GROUP BY 1,2 HAVING n > 1""").fetchall()
    check("a driver appears at most once per race", not dup, f"{len(dup)} duplicates")

    multi = con.execute("""SELECT race_id, COUNT(*) n FROM race_entries
        WHERE pole = 1 GROUP BY race_id HAVING n > 1""").fetchall()
    check("no race has two drivers on pole", not multi, f"{len(multi)} races")
    front = con.execute("""SELECT race_id, COUNT(*) n FROM race_entries
        WHERE grid = 1 GROUP BY race_id HAVING n > 1""").fetchall()
    check("no race has two cars at grid 1", not front, f"{len(front)} races")

    # race_results.pole_id is a VIEW over race_entries.pole = 1, so a completed
    # race with no credited pole has no pole at all -- not a blank waiting to be
    # filled but a race the site publishes with the field empty, which every
    # pole cross-check silently skips. The pole harvest is hand-written and lags
    # F1DB by about a week after each Grand Prix; build.py credits F1DB's grid 1
    # into that vacancy, and this is the check that it did.
    nopole = con.execute("""SELECT r.year, r.round FROM races r
        WHERE r.status = 'completed'
          AND NOT EXISTS (SELECT 1 FROM race_entries e
                          WHERE e.race_id = r.id AND e.pole = 1)
        ORDER BY r.year, r.round""").fetchall()
    check("every completed race has a credited pole-sitter",
          not nopole, "; ".join(f"{y} r{r}" for y, r in nopole[:5]))

    # Pole and grid 1 are two columns because they are two facts, and they name
    # different drivers in exactly three completed races, each for a reason the
    # schema states: 1996 r9 and 2021 r5, where the pole-sitter never started
    # and grid 1 stayed empty; and 2022 r21, a sprint weekend where the season
    # record credits the fastest qualifier while the sprint winner started
    # first. Pinned so that a fourth arrives as a question.
    nogrid = [tuple(r) for r in con.execute("""SELECT r.year, r.round FROM races r
        WHERE r.status = 'completed'
          AND NOT EXISTS (SELECT 1 FROM race_entries e
                          WHERE e.race_id = r.id AND e.grid = 1)
        ORDER BY r.year, r.round""")]
    check("grid 1 is empty only where the pole-sitter did not start",
          nogrid == [(1996, 9), (2021, 5)],
          "; ".join(f"{y} r{r}" for y, r in nogrid[:5]))
    apart = [tuple(r) for r in con.execute("""SELECT r.year, r.round FROM races r
        JOIN race_entries e ON e.race_id = r.id AND e.pole = 1
        WHERE e.grid IS NOT NULL AND e.grid != 1
        ORDER BY r.year, r.round""")]
    # The rows a second source agreed on (PM-15): a pole the season record
    # credits, read from its harvest file and not from the flag on the row,
    # against F1DB's grid and F1DB's qualifying sheet. The season being run is
    # left out, as the declarations say: some of its poles are F1DB's grid 1.
    lookup = {(y, rn, d): (e, g, q, qp) for y, rn, d, e, g, q, qp in con.execute(
        """SELECT r.year, r.round, e.driver_id, e.id, e.grid, q.id, q.position
             FROM race_entries e JOIN races r ON r.id = e.race_id
             LEFT JOIN qualifying q ON q.race_id = e.race_id AND q.driver_id = e.driver_id
            WHERE e.pole = 1 AND r.year < ?""", (CURRENT_YEAR,))}
    recorded = {(h["year"], h["round"]) for h in harvest_module().load_poles() if h["pole"]}
    from_record = [v for (y, rn, _d), v in lookup.items() if (y, rn) in recorded]
    check("the credited pole-sitter started elsewhere only in the one known race",
          apart == [(2022, 21)], "; ".join(f"{y} r{r}" for y, r in apart[:5]),
          covers={"race_entries.grid.vs_pole_record": {
              e for e, g, _q, _p in from_record if g == 1}})
    # `apart` skips a NULL grid, which is what lets those two through - so a
    # pole-sitter with no grid at all, in a race where someone else holds
    # grid 1, would slip both checks. Pinned to the same two races.
    nullgrid = [tuple(r) for r in con.execute("""SELECT r.year, r.round FROM races r
        JOIN race_entries e ON e.race_id = r.id AND e.pole = 1
        WHERE e.grid IS NULL ORDER BY r.year, r.round""")]
    check("the pole-sitter has no grid slot only where they did not start",
          nullgrid == [(1996, 9), (2021, 5)],
          "; ".join(f"{y} r{r}" for y, r in nullgrid[:5]))

    # A pole the build credited from F1DB's grid 1 because the hand-written
    # harvest had not reached the race yet: a pole in a race harvest/poles.txt
    # has no row for. The count is printed, and one outside the current
    # season fails, so the harvest still has to catch up rather than the gap
    # filling itself for good.
    # Races the harvest actually credits a pole for: a row with '?' in the
    # pole field is in the file and credits nobody, and would otherwise hide
    # an inferred pole in plain sight.
    harvested = {(h["year"], h["round"]) for h in harvest_module().load_poles() if h["pole"]}
    inferred = [tuple(r) for r in con.execute("""SELECT r.year, r.round FROM races r
        JOIN race_entries e ON e.race_id = r.id AND e.pole = 1
        ORDER BY r.year, r.round""") if tuple(r) not in harvested]
    current = season_in_progress()
    settled_inferred = [x for x in inferred if x[0] != current]
    check("a pole credited from grid 1 rather than the season record is only ever in the current season",
          not settled_inferred, "; ".join(f"{y} r{r}" for y, r in settled_inferred[:5]))
    warn("every pole comes from the season record",
         not inferred,
         f"{len(inferred)} credited from F1DB's grid 1 awaiting the harvest: "
         + "; ".join(f"{y} r{r}" for y, r in inferred[:5]))

    # The 14 races where the credited pole-sitter was not the fastest qualifier.
    # Every one is a penalty or a grid set by a sprint, and both columns are
    # true of what they describe; the race page shows both. Not a disagreement
    # between sources, so not in `discrepancies` -- the count is pinned here
    # instead, so a fifteenth arrives as a question rather than as noise. The
    # fourteenth is Las Vegas in 2026: Antonelli fastest in qualifying and
    # sixth on the grid, which bears out the five-place drop for a new
    # combustion engine reported beforehand (AF-186, #1443;
    # https://www.planetf1.com/news/fia-kimi-antonelli-las-vegas-grand-prix-
    # 2026-grid-penalty), and Verstappen on grid 1.
    split = con.execute("""SELECT COUNT(*) FROM (
        SELECT r.id FROM races r
         WHERE r.status = 'completed'
           AND (SELECT e.driver_id FROM race_entries e
                 WHERE e.race_id = r.id AND e.pole = 1) IS NOT NULL
           AND (SELECT q.driver_id FROM qualifying q
                 WHERE q.race_id = r.id AND q.position = 1) IS NOT NULL
           AND (SELECT e.driver_id FROM race_entries e
                 WHERE e.race_id = r.id AND e.pole = 1)
            != (SELECT q.driver_id FROM qualifying q
                 WHERE q.race_id = r.id AND q.position = 1))""").fetchone()[0]
    check("pole and the fastest qualifier part company only where they should",
          split == 14, f"{split} races (14 known: penalties and sprint-set grids)",
          covers={"race_entries.pole.vs_f1db_qualifying": {
                      e for e, _g, _q, p in from_record if p == 1},
                  "qualifying.position.vs_pole_record": {
                      q for _e, _g, q, p in from_record if p == 1}})

    # build.py refuses a race whose winner F1DB gives differently, and files a
    # fastest lap F1DB gives differently, and until PM-15 nothing here read
    # either back: the two comparisons the race records rest on were the
    # build's word. Both again, from the harvest files. A winner or a fastest
    # lap F1DB alone has given is not compared with F1DB, so it is not counted
    # as covered.
    HV = harvest_module()
    ours_by_f1db = dict(con.execute(
        "SELECT f1db_id, id FROM drivers WHERE f1db_id IS NOT NULL").fetchall())
    theirs = {}
    for h in HV.load_race_results():
        if h["position"] == "1":
            theirs.setdefault((int(h["year"]), int(h["round"])), set()).add(
                ours_by_f1db.get(h["driver_id"], h["driver_id"]))
    held, article, official = {}, set(), set()
    for y, rn, d, eid_, src in con.execute("""SELECT r.year, r.round, e.driver_id, e.id,
            e.source FROM race_entries e JOIN races r ON r.id = e.race_id
            WHERE e.finish_position = 1"""):
        held.setdefault((y, rn), set()).add(d)
        if src != HV.F1DB_SOURCE and d in theirs.get((y, rn), ()):
            (official if _is_formula1_source(src) else article).add(eid_)
    # A race F1DB has not classified yet is not compared, as in build.py.
    bad = [f"{y} r{rn}: {sorted(ds)}, F1DB {sorted(theirs[(y, rn)])}"
           for (y, rn), ds in sorted(held.items())
           if (y, rn) in theirs and ds != theirs[(y, rn)]]
    check("every race winner is the one F1DB names, wherever F1DB has classified the race",
          bool(article) and not bad, "; ".join(bad[:5]),
          covers={"race_entries.finish_position.season_article_winner_vs_f1db": article,
                  "race_entries.finish_position.official_winner_vs_f1db": official})
    theirs = {}
    for h in HV.load_fastest_laps():
        theirs.setdefault((int(h["year"]), int(h["round"])), set()).add(
            ours_by_f1db.get(h["driver_id"], h["driver_id"]))
    recorded = {(h["year"], h["round"]) for h in HV.load_poles() if h["fastest_lap"]}
    filed = {k for (k,) in con.execute("""SELECT row_key FROM discrepancies
        WHERE kind = 'f1db-fastest-lap' AND tbl = 'race_entries' AND field = 'fastest_lap'""")}
    bad, agreed = [], set()
    for y, rn, rid, d, eid_ in con.execute("""SELECT r.year, r.round, r.id, e.driver_id, e.id
            FROM race_entries e JOIN races r ON r.id = e.race_id
            WHERE e.fastest_lap = 1 ORDER BY r.year, r.round"""):
        if (y, rn) not in recorded:
            continue
        if d in theirs.get((y, rn), ()):
            # Two races are filed because F1DB has the lap shared with a
            # driver the season record leaves out. Its naming ours as well is
            # not agreement while that is open.
            if y < CURRENT_YEAR and str(rid) not in filed:
                agreed.add(eid_)
        elif str(rid) not in filed:
            bad.append(f"{y} r{rn}: {d}, F1DB {sorted(theirs.get((y, rn), ()))}")
    check("every fastest lap the season record credits is F1DB's, or the "
          "disagreement is filed", bool(agreed) and not bad, "; ".join(bad[:5]),
          covers={"race_entries.fastest_lap.vs_f1db": agreed})

    multi = con.execute("""SELECT race_id, COUNT(*) n FROM race_entries
        WHERE finish_position = 1 GROUP BY race_id HAVING n > 1""").fetchall()
    bad = [m for m in multi if con.execute("""SELECT COUNT(*) FROM race_entries
        WHERE race_id=? AND finish_position=1 AND shared_drive=0""",
        (m[0],)).fetchone()[0] > 1]
    check("a race has one winner, unless the drive was shared", not bad, f"{len(bad)} races")
    check("the shared drives are the three known ones", len(multi) == 3, f"{len(multi)}")

    # Six from the season tables, and three the tables rendered as one name
    # until the race articles were read: 1952 Italy (two drivers), 1960
    # Belgium (three) and 1969 Canada (two). See SHARED_FASTEST_LAPS in
    # data/harvest.py.
    shared = con.execute("""SELECT COUNT(DISTINCT race_id) FROM race_entries
        WHERE fastest_lap = 1 AND fastest_lap_shared > 1""").fetchone()[0]
    check("shared fastest laps are recorded as such", shared == 9, f"{shared} races")

    # the name a race carried must be a known name for the event it points at
    bad = []
    import sys as _s; _s.path.insert(0, os.path.dirname(DB))
    from data import events as _EV
    _m = _EV.name_to_id()
    for r in con.execute("SELECT year, round, name_used, gp_id FROM races"):
        if _m.get(r["name_used"]) != r["gp_id"]:
            bad.append(f"{r['year']} r{r['round']} {r['name_used']}")
    check("every race name resolves to the event it is linked to", not bad,
          "; ".join(bad[:5]))

    # A gap's race count is measured, never typed (DA-16, #210). It used to
    # be typed and checked only where the field was circuit_id or date_iso,
    # which no gap named, so twelve rows said 0 - including one whose own
    # note counted 287 races. Each count is re-measured here by the query
    # build.py filled it from; a gap with no query must hold NULL, not a
    # number nobody can reproduce. A measured open or position gap must
    # touch at least one race - at 0 it has closed, or its query no longer
    # finds it - and a measured closed one none.
    measures = harvest_module().GAP_RACES
    stale, unmeasured, wrong_state = [], [], []
    rows_ = con.execute("SELECT key, state, races_affected FROM known_gaps").fetchall()
    keys_ = {g["key"] for g in rows_}
    for g in rows_:
        query = measures.get(g["key"])
        if query is None:
            if g["races_affected"] is not None:
                unmeasured.append(f"{g['key']} ({g['races_affected']})")
            continue
        actual = con.execute(query).fetchone()[0]
        if actual != g["races_affected"]:
            stale.append(f"{g['key']}: holds {g['races_affected']}, measures {actual}")
        if (actual == 0) != (g["state"] == "closed"):
            wrong_state.append(f"{g['key']}: {g['state']}, {actual} races")
    # The local timing loaders write after build.py has measured, so under
    # F1_LOCAL_TIMING the lap and race-timing counts are stale by design.
    (warn if LOCAL_TIMING else check)(
        "every gap's race count is its measure, re-run", not stale, "; ".join(stale))
    check("a gap with no measure holds no race count", not unmeasured,
          "; ".join(unmeasured))
    orphans = sorted(set(measures) - keys_)
    check("every measure in GAP_RACES names a known gap", not orphans,
          ", ".join(orphans))
    check("a measured gap touches races exactly when it is not closed",
          not wrong_state, "; ".join(wrong_state))

    # The register carries three states and the site counts one of them. Every
    # row must say which it is in and give a reader the one-paragraph version;
    # a closed row must say when it closed - a version or a pull request - so
    # the closure is on the record rather than the row quietly gone. The
    # homepage, /data and the README's open-gaps figure all read v_open_gaps,
    # so the view is checked against the table it filters, and the README span
    # that states the figure is checked against the same count in
    # readme_figures() below.
    gaps_ = con.execute("SELECT id, state, reader, resolution FROM known_gaps").fetchall()
    bad = [str(g["id"]) for g in gaps_ if not (g["reader"] or "").strip()]
    check("every known gap has a reader sentence", not bad, ", ".join(f"#{b}" for b in bad))
    bad = [str(g["id"]) for g in gaps_ if g["state"] == "closed"
           and not re.search(r"\bv\d+\.\d+\b|#\d+", g["resolution"] or "")]
    check("every closed gap's resolution says which version or PR closed it",
          not bad, ", ".join(f"#{b}" for b in bad))
    # The four tables the redistribution gate keeps empty cannot be open gaps:
    # an absence by decision is a position. Pins the classification to the
    # rule that makes it, rather than to a count.
    fom = ("laps", "stints", "race_timing", "race_control_messages")
    bad = [f"#{g['id']} {g['field']}" for g in con.execute(
        "SELECT id, field, state FROM known_gaps") if g["field"] in fom and g["state"] != "position"]
    check("a gap about a table kept empty by licence is filed as a position, not as open",
          not bad, ", ".join(bad))
    # The closed rows must be closed in the data too: the thing each says was
    # missing is present. Two are closed today, and each has its own test.
    # A race whose fastest lap the refresh is holding back (AF-90) is open in
    # its own row, so it is not a closed gap reopened.
    fl_held = held_races("fastest_laps.txt")
    fl_missing = sum(1 for r in con.execute("""SELECT r.year, r.round FROM races r
        WHERE r.status = 'completed'
        AND NOT EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id AND e.fastest_lap = 1)
        AND NOT (r.year = 2021 AND r.round = 12)""") if tuple(r) not in fl_held)
    no_entries = con.execute("""SELECT COUNT(*) FROM races r WHERE r.status = 'completed'
        AND NOT EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id)""").fetchone()[0]
    # Pinned to the two fields tested above: a third row marked closed without
    # a test of its own fails here, which is the point.
    closed_fields = {r[0] for r in con.execute("SELECT field FROM known_gaps WHERE state = 'closed'")}
    check("the closed gaps are closed in the data: fastest laps and entries cover every completed race",
          fl_missing == 0 and no_entries == 0 and closed_fields <= {"fastest_lap", "finish_position"},
          f"{fl_missing} races without a fastest lap, {no_entries} without entries; closed: {sorted(closed_fields)}")
    # The ids are written in data/harvest.py, not counted from the list
    # (PM-30): they must be 1..N with no gap or repeat, and every
    # `known_gaps #N` written anywhere in the tree - code, schema, docs, the
    # site - must name a row that exists. A citation that names the wrong
    # existing row is still a human's to catch; a citation of a row that is
    # not there is not.
    _ids = [r[0] for r in con.execute("SELECT id FROM known_gaps ORDER BY id")]
    check("known_gaps ids are 1..N, written and contiguous",
          _ids == list(range(1, len(_ids) + 1)), ", ".join(map(str, _ids)))
    # DA-24. The id is a number in a list; the key is what a reader cites a
    # gap by, so it is a word they can type. ID_STABILITY publishes it, which
    # is what holds it to one row.
    _bad_keys = [k for (k,) in con.execute("SELECT key FROM known_gaps")
                 if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", k or "")]
    check("every known gap's key is lower-case words and digits joined by hyphens",
          not _bad_keys, ", ".join(_bad_keys[:4]))
    _here = os.path.dirname(os.path.abspath(__file__))
    _cited = {}
    for root, dirs, files in os.walk(_here):
        dirs[:] = [d for d in dirs if d not in ("node_modules", ".git", "dist", ".f1dbcache", "__pycache__")]
        for fn in files:
            if not fn.endswith((".py", ".sql", ".md", ".js", ".jsx", ".mjs", ".yml", ".txt")):
                continue
            path = os.path.join(root, fn)
            try:
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
            except (UnicodeDecodeError, OSError):
                continue
            for m in re.finditer(r"known_gaps\s*#(\d+)", text):
                _cited.setdefault(int(m.group(1)), set()).add(os.path.relpath(path, _here))
    _dangling = {n: files for n, files in _cited.items() if n not in set(_ids)}
    check("every known_gaps #N cited in the tree names a row that exists",
          not _dangling, "; ".join(f"#{n} in {', '.join(sorted(f))}" for n, f in sorted(_dangling.items())))
    print(f"  [info] known_gaps cited by number in {sum(len(f) for f in _cited.values())} places across the tree")

    # AF-90 [D-56]. A hold - one race's new rows that the refresh left out
    # because they failed a check - is a line of harvest/held.txt, and the
    # build makes it the open row after every row data/harvest.py writes.
    # Rebuilt here from the line and compared whole, so a hold cannot be
    # recorded without the row, the row cannot outlive the hold, and the
    # passes the coverage checks give a held race (held_races()) follow
    # from a row a reader is shown. Only for the season being run, or the
    # one after it: a refresh adds rows to no other, so a hold of an older
    # race is not one the refresh made. The season after, because a season
    # is "being run" only once a race of it is classified, and the opening
    # weekend's practice and qualifying arrive before that.
    hv = harvest_module()
    held = hv.load_held()
    written = max(g[0] for g in hv.KNOWN_GAPS)
    want, not_races = [], []
    for k, h in enumerate(held):
        race = con.execute("SELECT name_used FROM races WHERE year = ? AND round = ?",
                           h[1:3]).fetchone()
        if race is None:
            not_races.append(f"{h[0]} {h[1]} r{h[2]}")
            continue
        want.append(hv.held_gap(written + 1 + k, h, race[0]))
    got = [tuple(r) for r in con.execute(
        """SELECT id, key, field, area, state, reader, description, resolution
             FROM known_gaps WHERE id > ? ORDER BY id""", (written,))]
    check("every hold in harvest/held.txt is an open known_gaps row, word for word, "
          "after the written ones, and no other row follows them",
          got == want and not not_races,
          "; ".join(not_races) or f"{len(got)} row(s) after #{written}, {len(held)} hold(s)")
    running = season_in_progress()
    stale = [f"{h[0]} {h[1]} r{h[2]}" for h in held if h[1] not in (running, running + 1)]
    check("a hold is of a race in the season being run, or its opening weekend's successor",
          not stale, "; ".join(stale))
    open_ = con.execute("SELECT COUNT(*) FROM v_open_gaps").fetchone()[0]
    print(f"  [info] known_gaps: {open_} open, "
          + ", ".join(f"{n} {s}" for s, n in con.execute(
              "SELECT state, COUNT(*) FROM known_gaps WHERE state != 'open' GROUP BY state"))
          + f", {len(gaps_)} rows; the README's open figure is checked in readme_figures()")


@section('STRUCTURE')
def structure():
    u = con.execute("""SELECT COUNT(*) FROM (SELECT year, round FROM races
        GROUP BY year, round HAVING COUNT(*) > 1)""").fetchone()[0]
    check("(year, round) is unique across races", u == 0, f"{u} duplicates")
    bad = con.execute("""SELECT COUNT(*) FROM constructors c
        WHERE c.lineage_chain IS NOT NULL AND NOT EXISTS
          (SELECT 1 FROM constructor_lineage l WHERE l.chain_id = c.lineage_chain)"""
    ).fetchone()[0]
    check("every lineage chain a constructor names exists", bad == 0, f"{bad} dangling")
    bad = con.execute("""SELECT COUNT(*) FROM seasons s WHERE s.champion_wins IS NOT NULL
      AND s.champion_wins != (SELECT COUNT(*) FROM race_entries e JOIN races r
          ON r.id = e.race_id WHERE r.year = s.year AND e.finish_position = 1
          AND e.driver_id = s.drivers_champion)""").fetchone()[0]
    # From 2025 the winners are formula1.com's rows, and so is the season's own
    # figure, so those seasons agree with themselves (PM-15).
    tally = {}
    for y, champion, stored, src in con.execute("""SELECT s.year, s.drivers_champion,
            s.champion_wins, e.source FROM seasons s
            JOIN races r ON r.year = s.year
            JOIN race_entries e ON e.race_id = r.id AND e.finish_position = 1
                               AND e.driver_id = s.drivers_champion
            WHERE s.champion_wins IS NOT NULL"""):
        tally.setdefault((y, stored), []).append(
            src != harvest_module().F1DB_SOURCE and not _is_formula1_source(src))
    check("champion_wins matches the race records in every season", bad == 0,
          f"{bad} seasons",
          covers={"seasons.champion_wins.vs_race_winners": {
              y for (y, stored), ours in tally.items() if all(ours) and len(ours) == stored}})


@section('EMPTY COLUMNS ARE DECLARED')
def empty_columns_are_declared():
    """A column NULL on every row of a table that has rows is declared in
    data/current.py EMPTY_COLUMNS with its reason, and published in
    meta.empty_columns (DA-16, #210). The set is derived here from the
    database, not listed: an undeclared empty column is one a reader cannot
    tell from a fact nobody holds, and a declared one that holds values is a
    reason that has stopped being true. A local F1_LOCAL_TIMING build fills
    the timing and radio columns on purpose, and gives the timing tables
    rows whose other columns its loaders leave NULL, so there both are
    warnings."""
    import build
    from data import current as _N

    empty, columns = set(), set()
    for (t,) in con.execute("""SELECT name FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"""):
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{t}")')]
        columns.update(f"{t}.{c}" for c in cols)
        if not con.execute(f'SELECT 1 FROM "{t}" LIMIT 1').fetchone():
            continue
        for c in cols:
            if not con.execute(f'SELECT 1 FROM "{t}" WHERE "{c}" IS NOT NULL LIMIT 1').fetchone():
                empty.add(f"{t}.{c}")
    declared = set(_N.EMPTY_COLUMNS)
    missing = sorted(declared - columns)
    check("every column EMPTY_COLUMNS declares exists", not missing, ", ".join(missing))
    undeclared = sorted(empty - declared)
    (warn if LOCAL_TIMING else check)(
          "every column NULL on every row is declared in EMPTY_COLUMNS",
          not undeclared, ", ".join(undeclared) if undeclared else f"{len(empty)} declared")
    filled = sorted((declared & columns) - empty)
    (warn if LOCAL_TIMING else check)(
        "no column EMPTY_COLUMNS declares holds a value", not filled,
        ", ".join(filled))
    published = value_or_none("empty_columns")
    check("meta.empty_columns publishes the declaration with its reasons",
          published == build.empty_columns_note())


@section('IDENTIFIER STABILITY')
def identifier_stability():
    """Which ids a reader may keep (DA-04). The policy is declared in
    data/current.py and published in `meta`; this checks it against the
    database it describes. A published natural key that does not identify one
    row is worse than none at all — a reader joining on it silently doubles
    their rows instead of failing."""
    import build
    from data import current as _N

    surrogate = build.surrogate_id_tables(con)
    undeclared = sorted(surrogate - set(_N.ID_STABILITY))
    check("every surrogate id is classified stable or unstable", not undeclared,
          f"{', '.join(undeclared)} not in ID_STABILITY" if undeclared
          else f"{len(surrogate)} tables")

    # The artefact's own claim, against the declaration it was built from: a
    # database whose meta named a table the policy no longer does would be
    # promising stability on nobody's behalf.
    declared = ", ".join(sorted(t for t, (s, _k) in _N.ID_STABILITY.items()
                                if s == "stable"))
    published = value_or_none("id_stability_stable")
    check("meta.id_stability_stable names exactly the tables declared stable",
          published == declared,
          "" if published == declared else
          f"meta says {published!r}, ID_STABILITY says {declared!r}")

    keys = {t: k for t, (_s, k) in _N.ID_STABILITY.items() if k}
    declared_keys = "; ".join(f"{t}({', '.join(keys[t])})" for t in sorted(keys))
    published_keys = value_or_none("id_stability_keys") or ""
    unmarked = published_keys.replace("?", "")
    check("meta.id_stability_keys publishes every declared natural key",
          unmarked == declared_keys,
          "" if unmarked == declared_keys else
          f"meta says {published_keys!r}, ID_STABILITY says {declared_keys!r}")

    # DA-53: the `?` meta.id_stability explains, against the rows. A column
    # that holds NULL and is not marked is one a reader joins with `=` and
    # loses rows on. Counted column by column here rather than through the
    # build's natural_keys_note(), so a fault in that is not a fault in this,
    # and compared whole, so a mark anywhere else in the string fails too.
    def marked(table, column):
        nulls = con.execute(f"SELECT COUNT(*) - COUNT({column}) FROM {table}").fetchone()[0]
        return column + ("?" if nulls else "")

    marked_keys = "; ".join(f"{t}({', '.join(marked(t, c) for c in keys[t])})"
                            for t in sorted(keys))
    check("meta.id_stability_keys marks `?` on each key column that holds NULL, and no other",
          published_keys == marked_keys,
          "" if published_keys == marked_keys else
          f"meta says {published_keys!r}, the rows say {marked_keys!r}")

    check("meta.id_stability states the policy",
          value_or_none("id_stability") == _N.ID_STABILITY_NOTE)

    # GROUP BY treats two NULLs as one group, which is the comparison a reader
    # joining on a key with a nullable column in SQLite would have to make;
    # `=` would not, so this is the stricter of the two readings.
    for table in sorted(keys):
        cols = ", ".join(keys[table])
        dup = con.execute(f"""SELECT COUNT(*) FROM (SELECT {cols} FROM {table}
            GROUP BY {cols} HAVING COUNT(*) > 1)""").fetchone()[0]
        check(f"{table} natural key ({cols}) identifies one row", dup == 0,
              "" if not dup else f"{dup} key(s) on more than one row")

    # DA-55: the undertaking, measured. Every stable table has a ledger of the
    # ids the releases published, by natural key (tools/id_ledger.py), and no
    # row may hold another id than its key's there, nor an id the ledger gives
    # another key. Read row by row here rather than through the build's
    # assignment, so a fault in that is not a fault in this.
    id_ledger = _tool("id_ledger")
    root = os.path.dirname(os.path.abspath(__file__))
    stable = {t: k for t, (s, k) in _N.ID_STABILITY.items() if s == "stable"}
    on_disk = sorted(f[:-4] for f in os.listdir(id_ledger.LEDGERS) if f.endswith(".txt"))
    check("every ledger in data/ids/ is a stable table's",
          set(on_disk) <= set(stable),
          ", ".join(sorted(set(on_disk) - set(stable))))
    releases = set()
    for table in sorted(stable):
        got = id_ledger.read(table)
        if got is None:
            check(f"{table} has an id ledger", False,
                  f"no {os.path.relpath(id_ledger.path(table), root)}: "
                  f"python3 tools/id_ledger.py --write")
            continue
        release, columns, ids = got
        releases.add(release)
        check(f"{table} ledger is keyed on its natural key",
              columns == tuple(stable[table] or ()),
              f"ledger ({', '.join(columns)}), ID_STABILITY "
              f"({', '.join(stable[table] or ())})")
        moved, reused = id_ledger.departures(
            id_ledger.held(con, table, columns), ids)
        check(f"{table} ids are the ones the releases up to {release} published",
              not moved,
              f"{len(moved):,} moved, e.g. " + "; ".join(
                  f"{list(k)} {was} -> {now}" for now, k, was in moved[:3]))
        # A local timing load inserts pit stops after the build, at the
        # table's highest id plus one, which is a retired id wherever the
        # ledger's highest row has gone; that copy is not the one to publish.
        (warn if LOCAL_TIMING and table == "pit_stops" else check)(
              f"{table} gives no published id to another key", not reused,
              f"{len(reused):,}, e.g. " + "; ".join(
                  f"{rid} was {list(was)}, now {list(k)}" for rid, k, was in reused[:3]))
    check("every ledger names the same release", len(releases) <= 1,
          ", ".join(sorted(releases)))

    # A table whose ids the build rewrites after its loader must be one no
    # other row cites by id: a foreign key, or a register row filed against
    # one of its rows by row_key, would be left naming the old id.
    for table in _N.ID_LEDGER_APPLIED:
        citing = [t for (t,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name").fetchall()
            if any(fk[2] == table for fk in con.execute(
                f"PRAGMA foreign_key_list('{t}')"))]
        filed = [r[0] for r in con.execute(
            "SELECT 'discrepancies' FROM discrepancies WHERE tbl = ? UNION "
            "SELECT 'claims' FROM claims WHERE tbl = ?", (table, table))]
        check(f"{table} ids are cited by no other row, so the build may hand "
              f"them back", not citing and not filed,
              ", ".join(citing + filed))


@section('EXTERNAL FIGURES VS THE RACE RECORDS')
def external_figures_vs_the_race_records():
    bad = con.execute("""SELECT COUNT(*) FROM discrepancies
        WHERE status = 'undeclared'""").fetchone()[0]
    check("every external-vs-derived difference is accounted for", bad == 0,
          f"{bad} undeclared")

    # wins, poles and fastest laps must equal what the race records say, for
    # every driver, without exception - they are derived from them
    derived = {r["driver_id"]: (r["w"], r["p"], r["f"]) for r in con.execute("""
        SELECT driver_id,
               SUM(CASE WHEN finish_position = 1 THEN 1 ELSE 0 END) AS w,
               SUM(CASE WHEN pole = 1 THEN 1 ELSE 0 END) AS p,
               SUM(fastest_lap) AS f
        FROM race_entries GROUP BY driver_id""")}
    bad, summed = [], {"wins": set(), "poles": set(), "fastest_laps": set()}
    for r in con.execute("SELECT id, full_name, wins, poles, fastest_laps FROM drivers"):
        w, p, f = derived.get(r["id"], (0, 0, 0))
        for field, n in (("wins", w), ("poles", p), ("fastest_laps", f)):
            if r[field] == n:
                summed[field].add(r["id"])
        if (r["wins"], r["poles"], r["fastest_laps"]) != (w, p, f):
            bad.append(f"{r['full_name']} ({r['wins']},{r['poles']},{r['fastest_laps']}"
                       f" vs {w},{p},{f})")
    check("every driver's wins, poles and fastest laps equal the race records",
          not bad, "; ".join(bad[:6]),
          covers={f"drivers.{field}.sum": ids for field, ids in summed.items()})

    # The same counts against each total a source gives (PM-15). The first
    # check of this section reads a status the build wrote; this makes the
    # comparison, and where the two differ asks for the row that says so. A
    # total agrees with F1DB for something only where nothing it counts is
    # F1DB's own word, so a win on an F1DB row, or a pole or fastest lap of
    # the season being run, which build.py may have credited from F1DB, keeps
    # the driver out of what is counted as covered.
    leaned = {"wins": set(), "poles": set(), "fastest_laps": set()}
    f1db_url = harvest_module().F1DB_SOURCE
    for d, y, won, pole, fl, src in con.execute("""SELECT e.driver_id, r.year,
            e.finish_position = 1, e.pole, e.fastest_lap, e.source
            FROM race_entries e JOIN races r ON r.id = e.race_id
            WHERE e.finish_position = 1 OR e.pole = 1 OR e.fastest_lap = 1"""):
        if won and src == f1db_url:
            leaned["wins"].add(d)
        if y == season_in_progress():
            if pole:
                leaned["poles"].add(d)
            if fl:
                leaned["fastest_laps"].add(d)
    explained = {(k, f): (s, v) for k, f, s, v in con.execute("""SELECT row_key, field,
        stored_value, derived_value FROM discrepancies
        WHERE kind = 'external-figure' AND tbl = 'drivers'""")}
    # Every field of each, so a check none of whose rows agree any more still
    # reports that it ran and found none.
    bad = []
    by_f1db = {f: set() for f in ("wins", "poles", "fastest_laps")}
    by_official = {f: set() for f in ("wins", "poles")}
    for d, field, given, src in con.execute("""SELECT row_key, field, value_given, source
            FROM claims WHERE tbl = 'drivers' AND field IN
            ('wins_external', 'poles_external', 'fastest_laps_external')"""):
        field = field.removesuffix("_external")
        counted = derived.get(d, (0, 0, 0))[("wins", "poles", "fastest_laps").index(field)]
        if int(given) != counted:
            if explained.get((d, field)) != (given, str(counted)):
                bad.append(f"{d} {field}: {given} given, {counted} counted")
        elif src == f1db_url:
            if d not in leaned[field]:
                by_f1db[field].add(d)
        elif _is_formula1_source(src):
            by_official.setdefault(field, set()).add(d)
    check("every career total a source gives equals the race records' count, or the "
          "difference is filed", not bad, "; ".join(bad[:6]),
          covers={**{f"drivers.{f}.vs_f1db_total": ids for f, ids in by_f1db.items()},
                  **{f"drivers.{f}.vs_official_total": ids for f, ids in by_official.items()}})

    # The figures stored as a source gave them, never recounted (DA-42):
    # every one that differs from the race records' count is a 'stored-total'
    # row carrying both, and no such row stands where the two agree. Counted
    # here, not through build.stored_total_readings, so a fault in one is not
    # a fault in both; only the rule for a start is shared, as it is with
    # the front end.
    import build
    _differ = {}
    for r in con.execute(f"""SELECT d.id, d.entries, d.starts, d.career_points,
            (SELECT COUNT(*) FROM race_entries e WHERE e.driver_id = d.id) AS n,
            (SELECT COUNT(*) FROM race_entries e
              WHERE e.driver_id = d.id AND {build.STARTED}) AS s,
            (SELECT TOTAL(e.points) FROM race_entries e WHERE e.driver_id = d.id)
          + (SELECT TOTAL(x.points) FROM sprint_results x WHERE x.driver_id = d.id) AS p
          FROM drivers d WHERE d.entries IS NOT NULL OR d.starts IS NOT NULL
            OR d.career_points IS NOT NULL"""):
        for field, stored, counted in (("entries", r["entries"], r["n"]),
                                       ("starts", r["starts"], r["s"]),
                                       ("career_points", r["career_points"], r["p"])):
            if stored is not None and round(stored, 2) != round(counted, 2):
                _differ[(r["id"], field)] = (build._points_text(round(stored, 2)),
                                             build._points_text(round(counted, 2)))
    _filed = {(r[0], r[1]): (r[2], r[3]) for r in con.execute("""
        SELECT row_key, field, stored_value, derived_value FROM discrepancies
         WHERE kind = 'stored-total' AND tbl = 'drivers'""")}
    _bad = [f"{d} {f} {a} against {b}: " + ("not filed" if (d, f) not in _filed
            else f"filed as {_filed[(d, f)]}")
            for (d, f), (a, b) in sorted(_differ.items()) if _filed.get((d, f)) != (a, b)]
    _bad += [f"{d} {f} filed, but the figure agrees with the race records"
             for d, f in sorted(set(_filed) - set(_differ))]
    check("every stored entries, starts or points figure that differs from the race "
          "records is filed carrying both", not _bad, "; ".join(_bad[:4]))
    # 'External figure is older' is a claim about the races run since the
    # figure was read, and is held to be the whole of the difference: the
    # race records counted to that day give the stored figure exactly.
    _bad = []
    for did, field, stored, stamp in con.execute("""SELECT x.row_key, x.field,
            x.stored_value, d.stats_as_of FROM discrepancies x
            JOIN drivers d ON d.id = x.row_key
           WHERE x.kind = 'stored-total' AND x.status_note = 'external figure is older'"""):
        day = re.match(r"\d{4}-\d{2}-\d{2}\b", stamp or "")
        if day is None:
            _bad.append(f"{did} {field}: no day the figure was read")
            continue
        then = con.execute(f"""SELECT
            (SELECT {"COUNT(*)" if field == "entries" else
                     f"SUM(CASE WHEN {build.STARTED} THEN 1 ELSE 0 END)"
                     if field == "starts" else "TOTAL(e.points)"}
               FROM race_entries e JOIN races r ON r.id = e.race_id
              WHERE e.driver_id = :d AND r.date_iso <= :day)
          + (SELECT {"TOTAL(x.points)" if field == "career_points" else "0"}
               FROM sprint_results x JOIN races r ON r.id = x.race_id
              WHERE x.driver_id = :d AND r.date_iso <= :day)""",
            {"d": did, "day": day.group(0)}).fetchone()[0] or 0
        if build._points_text(round(then, 2)) != stored:
            _bad.append(f"{did} {field}: stored {stored}, the records on "
                        f"{day.group(0)} {build._points_text(round(then, 2))}")
    check("every stored figure explained as older equals the race records on the day "
          "it was read", not _bad, "; ".join(_bad[:4]))
    # A corrected figure holds its correction, and the typed value it
    # replaced stays on the record beside it.
    _bad = []
    for did, field, typed, fixed, _why in harvest_module().STORED_TOTALS_CORRECTED:
        if field not in build.STORED_TOTALS:
            _bad.append(f"{did} {field}: not a stored career figure")
            continue
        held = con.execute(f"SELECT {field} FROM drivers WHERE id = ?", (did,)).fetchone()
        row = con.execute("""SELECT stored_value, derived_value, status FROM discrepancies
            WHERE kind = 'correction' AND tbl = 'drivers' AND row_key = ?
              AND field = ?""", (did, field)).fetchone()
        if held is None or held[0] is None or abs(held[0] - fixed) > 0.001:
            _bad.append(f"{did} {field} holds {held and held[0]}, not {fixed}")
        if row is None or tuple(row) != (build._points_text(typed),
                                         build._points_text(fixed), "resolved"):
            _bad.append(f"{did} {field}: correction filed as {row and tuple(row)}")
    check("every corrected stored figure holds its correction, with the typed one on "
          "the record", not _bad, "; ".join(_bad[:4]))
    # A race result a second source classifies otherwise (DA-44, #753): each
    # declaration is one 'race-classification' row, filed on its race, whose
    # stored value is the entry's result as the race records hold it now and
    # whose other reading differs from it. And a career row that says its
    # disagreement "is open on the race, YYYY round N" names a race with an
    # open row, so the pointer a reader follows from the driver page leads
    # somewhere.
    _bad = []
    _rc = {}
    for key, subject, rk, sv, dv, held, y, r, d in con.execute("""
            SELECT x.key, x.subject, x.row_key, x.stored_value, x.derived_value,
                   e.position_text, rr.year, rr.round, e.driver_id
              FROM discrepancies x
              LEFT JOIN race_entries e
                ON CAST(e.race_id AS TEXT) || '|' || e.driver_id = x.row_key
              LEFT JOIN races rr ON rr.id = e.race_id
             WHERE x.kind = 'race-classification'"""):
        if d is None:
            _bad.append(f"{key}: names no race entry")
            continue
        _rc[(y, r, d)] = (sv, dv)
        if subject != f"{y} round {r}":
            _bad.append(f"{key}: filed on {subject!r}, not its race")
        if sv != held:
            _bad.append(f"{key}: holds {sv!r}, the entry {held!r}")
        if dv is None or dv == sv:
            _bad.append(f"{key}: no second reading")
    _declared = {k: v[:2] for k, v in
                 harvest_module().RACE_CLASSIFICATION_DISAGREEMENTS.items()}
    _bad += [f"{y} r{r} {d}: declared {_declared[(y, r, d)]}, filed "
             + ("nothing" if (y, r, d) not in _rc else str(_rc[(y, r, d)]))
             for (y, r, d) in sorted(_declared) if _rc.get((y, r, d)) != _declared[(y, r, d)]]
    _bad += [f"{y} r{r} {d}: filed, not declared" for (y, r, d)
             in sorted(set(_rc) - set(_declared))]
    for key, why in con.execute("SELECT key, assessment FROM discrepancies "
                                "WHERE tbl = 'drivers'"):
        for m in re.finditer(r"open on the race, (\d{4}) round (\d+)", why or ""):
            if not con.execute("SELECT 1 FROM discrepancies WHERE status = 'open' "
                               "AND subject = ?", (f"{m.group(1)} round {m.group(2)}",)
                               ).fetchone():
                _bad.append(f"{key}: no open row on {m.group(1)} round {m.group(2)}")
    check("every race result a second source classifies otherwise is filed on its race, "
          "as stored, and every career row pointing at a race finds it", not _bad,
          "; ".join(_bad[:4]))

    n = con.execute("SELECT COUNT(*) FROM drivers WHERE wins_external IS NOT NULL").fetchone()[0]
    d = con.execute("SELECT COUNT(*) FROM discrepancies").fetchone()[0]
    print(f"        {n} drivers compared on three fields; {d} differences, all accounted for")

    openn = con.execute("SELECT COUNT(*) FROM discrepancies WHERE status = 'open'").fetchone()[0]
    warn("no open discrepancies awaiting an official check", openn == 0,
         f"{openn} open - see the discrepancies table")

    # `subject` is free text, and the front end joins on it: a race page asks for
    # the subject 'YYYY round N' it builds from its own year and round, a driver
    # page for the driver's full_name. Those queries fail SAFE - a subject whose
    # shape changed yields no rows rather than wrong ones - and that is exactly
    # the problem, because the disagreement would simply stop being shown and
    # nothing would say so. This is the check that makes the quiet join safe to
    # rely on: a subject that names no race, or no driver, is refused here.
    unresolved = []
    for did, subject, tbl, row_key in con.execute(
            "SELECT id, subject, tbl, row_key FROM discrepancies WHERE status = 'open' "
            "OR (status = 'explained' AND status_note = ?)", (build.EACH_SIDE_RIGHT,)):
        m = re.fullmatch(r"(\d{4}) round (\d+)", subject or "")
        if m:
            if not con.execute("SELECT 1 FROM races WHERE year=? AND round=?",
                               (int(m.group(1)), int(m.group(2)))).fetchone():
                unresolved.append(f"#{did} '{subject}' names no race")
        elif con.execute("SELECT 1 FROM drivers WHERE full_name=?",
                         (subject,)).fetchone():
            pass
        elif con.execute("SELECT 1 FROM constructors WHERE name=?",
                         (subject,)).fetchone():
            pass
        # A car's page asks for the rows filed against its curated row by
        # that row's id (IA-28), so the row key must name a car, and the
        # subject must be that car's name - or the row is shown on one car's
        # page under another's.
        elif tbl == "cars":
            if not con.execute("SELECT 1 FROM cars WHERE id=? AND full_name=?",
                               (row_key, subject)).fetchone():
                unresolved.append(f"#{did} '{subject}' is not the name of car {row_key!r}")
        # And for the rows filed against a chassis it covers, by that
        # chassis's id (DA-38).
        elif tbl == "chassis":
            if not con.execute("SELECT 1 FROM chassis WHERE id=? AND full_name=?",
                               (row_key, subject)).fetchone():
                unresolved.append(f"#{did} '{subject}' is not the name of chassis {row_key!r}")
        # A circuit's page asks for the rows filed against its layouts, by
        # the circuit's id at the head of the row key (AF-05), and the
        # subject is the circuit's name and the layout's.
        elif tbl == "circuit_layouts":
            if not con.execute("""SELECT 1 FROM circuit_layouts l
                    JOIN circuits c ON c.id = l.circuit_id
                    WHERE l.circuit_id || '|' || l.layout_key = ?
                      AND c.name || ', ' || l.layout_name = ?""",
                               (row_key, subject)).fetchone():
                unresolved.append(f"#{did} '{subject}' is not the name of layout {row_key!r}")
        else:
            unresolved.append(f"#{did} '{subject}' joins to nothing a reader can reach")
    check("every recorded disagreement the site shows can be shown beside the fact it is about",
          not unresolved, "; ".join(unresolved[:4]))

    # Spot-check a sample of headline career records against official figures.
    # A typed figure is held only for a driver who can no longer change it -
    # retired or deceased. A driver still racing changes it with every win,
    # pole or fastest lap: Verstappen's typed (71, 48, 37) stopped every
    # refresh from 2026-10-02 on correct data (CR-69, #785). So a driver still
    # racing, or one with no typed figure (None), is held to F1DB's own
    # published career total from the release the harvest was read from,
    # never to a literal; tools/f1db_totals_fetch.py writes it in the same
    # refresh run that moves the harvest.
    KNOWN = {"Sir Lewis Hamilton": None, "Michael Schumacher": (91, 68, 77),
             "Ayrton Senna": (41, 65, 19), "Alain Prost": (51, 33, 41),
             "Juan Manuel Fangio": (24, 29, 23), "Jim Clark": (25, 33, 28),
             "Sebastian Vettel": (53, 57, 38), "Max Verstappen": None,
             "Nigel Mansell": (31, 32, 30), "Sir Jackie Stewart": (27, 17, 15)}
    harvest = harvest_module()
    release, totals = harvest.load_f1db_driver_totals()
    harvested = harvest.f1db_harvest_release()
    check("F1DB's career totals are from the release the harvest was read from",
          release == harvested, f"totals {release}, harvest {harvested}: rerun "
          f"tools/f1db_totals_fetch.py")
    bad = []
    for name, typed in KNOWN.items():
        r = con.execute("""SELECT status, f1db_id, wins, poles, fastest_laps
            FROM drivers WHERE full_name = ?""", (name,)).fetchone()
        if r is None:
            bad.append(f"{name}: not in drivers")
            continue
        got = (r["wins"], r["poles"], r["fastest_laps"])
        if typed is not None and r["status"] in ("retired", "deceased"):
            if got != typed:
                bad.append(f"{name}: expected {typed}, got {got}")
        elif totals.get(r["f1db_id"] or "") is None:
            bad.append(f"{name}: F1DB {release} publishes no career total")
        elif got != totals[r["f1db_id"]]:
            bad.append(f"{name}: F1DB {release} publishes {totals[r['f1db_id']]}, got {got}")
    check("headline career records match the official figures: typed for a "
          "retired driver, F1DB's published total for one still racing", not bad,
          "; ".join(bad))

    # Two more figures F1DB computes per driver, against the race records
    # (PD-45, #520). Nearly every entry is F1DB's own row, so this is not a
    # second source on a result: it is F1DB's sum against this build's, and
    # what it catches is the build's doing - an entry dropped, merged wrongly
    # or resolved to another driver. Every driver keyed to F1DB is held, and
    # so is every F1DB driver the register does not hold, who must have no
    # race lap or grid place to lose.
    figures = harvest.load_f1db_driver_grid_laps()
    ours = {r["f1db_id"]: r for r in con.execute("""SELECT d.id, d.f1db_id, d.status,
            MIN(e.grid) AS grid, CAST(TOTAL(e.laps_completed) AS INTEGER) AS laps
            FROM drivers d LEFT JOIN race_entries e ON e.driver_id = d.id
            WHERE d.f1db_id IS NOT NULL GROUP BY d.id""")}
    lap_bad = [f"{r['id']}: F1DB publishes no figures" for k, r in ours.items()
               if k not in figures]
    lap_bad += [f"{k}: {laps} laps in F1DB, no driver here"
                for k, (_grid, laps) in figures.items() if k not in ours and laps]
    lap_bad += [f"{r['id']}: {r['laps']} laps in the race records, F1DB publishes "
                f"{figures[k][1]}" for k, r in ours.items()
                if k in figures and r["laps"] != figures[k][1]]
    check("every driver's race laps add up to the total F1DB publishes",
          bool(ours) and not lap_bad, "; ".join(sorted(lap_bad)[:6]))

    # The best grid place is a warning for a driver still racing: one whose
    # best place on a grid sheet was in a race he then started from the pit
    # lane differs from F1DB, correctly, and a refresh that brings that race
    # is not to be stopped by it. For everyone else a difference is declared
    # or it fails.
    declared = harvest.BEST_GRID_DIFFERENCES
    grid_bad, racing = [], []
    grid_bad += [f"{k}: grid {grid} in F1DB, no driver here"
                 for k, (grid, _laps) in figures.items() if k not in ours and grid]
    differ = {r["id"]: (r["grid"], figures[k][0]) for k, r in ours.items()
              if k in figures and r["grid"] != figures[k][0]}
    status = {r["id"]: r["status"] for r in ours.values()}
    for did, (here, there) in sorted(differ.items()):
        if did in declared and declared[did][:2] == (here, there):
            continue
        (racing if status[did] == "active" else grid_bad).append(
            f"{did}: {here} in the race records, F1DB publishes {there}")
    grid_bad += [f"{did}: declared to differ, and does not"
                 for did in sorted(set(declared) - set(differ))]
    check("every driver's best grid position is the one F1DB publishes, or the "
          "difference is declared", bool(ours) and not grid_bad, "; ".join(grid_bad[:6]))
    warn("no driver still racing has a best grid position F1DB gives differently",
         not racing, "; ".join(racing[:6]))

    slams = con.execute("SELECT COUNT(*) FROM v_grand_slams").fetchone()[0]
    check("grand slams (pole + win + fastest lap) found", slams > 100, f"{slams}")


@section('RECORDS ARE DERIVED, AND RECOMPUTED HERE BY ANOTHER ROUTE')
def records_are_derived():
    # Thirty authored rows sat here at 'medium' with nothing reading them, and
    # one said Hamilton had 105 wins beside a drivers.wins of 106. Every row is
    # now derived in build.py; this section is what makes that claim checkable.
    # Each recomputation below deliberately takes a DIFFERENT route from the
    # build's - the race_results view instead of race_entries, the stored
    # drivers.titles column instead of a count over seasons, seasons.margin
    # instead of the standings - because re-running the same query says nothing
    # of whether the query is right. What it does say, that nothing the query
    # reads changed after stage 31 ran it, is records_are_current(), below.
    rows = {r["key"]: r for r in con.execute("SELECT * FROM records")}
    # 29 shipped at v2.23; WK-06 added the 31 more that Wikipedia's lists of
    # driver and constructor records hold and the race records can derive, and
    # WK-10 the four same-Grand-Prix tables, WK-13 the sixteen seasons
    # tables, WK-16 the sprint's podiums, points and poles, WK-09 the
    # twelve share tables, WK-11 the three from the first race of a
    # season and the first season, WK-12 the eleven 'before first' and
    # 'without' tables, WK-14 the six of a championship career's shape,
    # WK-15 the nine constructor forms and front-row lockouts, WK-17 the six
    # points-per-race tables, WK-18 the eight 'other' tables, WK-23 the
    # two of races as championship leader, and WK-25 the four of team-mate
    # pairs.
    # A derivation that silently drops one fails here.
    FLOOR = 144
    check(f"the records table holds at least {FLOOR} derived rows", len(rows) >= FLOOR,
          f"{len(rows)}")

    # WK-08: /records is built from `family` and `headline`, so a record with
    # a blank family has no section to be shown in, and a headline table that
    # grows past a screenful is the ~210-row wall the ruling turned down, in
    # another place.
    blank = [k for k, r in rows.items() if not (r["family"] or "").strip()]
    check("every record is filed under a family", not blank, ", ".join(blank[:4]))
    lead = sum(r["headline"] for r in rows.values())
    check("the headline records are few enough to lead /records (1 to 15)",
          1 <= lead <= 15, f"{lead}")

    as_of = con.execute(
        "SELECT MAX(date_iso) FROM races WHERE status = 'completed'").fetchone()[0]
    stale = [k for k, r in rows.items() if r["as_of"] != as_of]
    check("every record is as of the last completed race the database holds",
          not stale, f"coverage ends {as_of}; " + ", ".join(stale[:4]))

    off_ladder = con.execute("""SELECT COUNT(*) FROM records
        WHERE confidence NOT IN (SELECT confidence FROM provenance)""").fetchone()[0]
    check("no record carries a confidence outside the ladder", off_ladder == 0)
    above = con.execute("""SELECT COUNT(*) FROM records r JOIN provenance p ON p.confidence = r.confidence
        WHERE p.rank < (SELECT rank FROM provenance WHERE confidence = 'reference')""").fetchone()[0]
    check("no record outranks the race records it is computed from", above == 0,
          f"{above} above 'reference'")

    # A tie holds every holder and names none as THE holder; a single holder is
    # always keyed. holder_id must be a row in the table it says it is.
    mis = [k for k, r in rows.items()
           if (r["holder_id"] is None) != (", " in r["holder"])]
    check("holder_id is NULL exactly when the record is shared", not mis, ", ".join(mis))
    dangling = []
    for k, r in rows.items():
        if r["holder_id"] is not None and not con.execute(
                f'SELECT 1 FROM "{r["holder_table"]}" WHERE id = ?', (r["holder_id"],)).fetchone():
            dangling.append(f"{k} -> {r['holder_table']}.{r['holder_id']}")
    check("every holder_id is a row in its holder_table", not dangling, "; ".join(dangling))

    def same(key, derived_value, derived_holder=None, what=""):
        r = rows.get(key)
        if r is None:
            check(f"records.{key} is present", False, "no such key")
            return
        ok = abs(r["value_num"] - derived_value) < 1e-9
        detail = f"stored {r['value_num']:g}, recomputed {derived_value:g}"
        if derived_holder is not None:
            ok = ok and r["holder_id"] == derived_holder
            detail += f"; holder {r['holder_id']} vs {derived_holder}"
        check(f"records.{key} agrees with {what}", ok, detail)

    # 1. Most wins, via the race_results view (winner and co-winner columns).
    w = con.execute("""SELECT d, COUNT(*) n FROM (
            SELECT winner_id d FROM race_results WHERE winner_id IS NOT NULL
            UNION ALL SELECT co_winner_id FROM race_results WHERE co_winner_id IS NOT NULL)
        GROUP BY d ORDER BY n DESC LIMIT 1""").fetchone()
    same("most-wins", w["n"], w["d"], "the race_results view")

    # 2/3. Most titles, via the stored per-driver and per-constructor columns.
    t = con.execute("SELECT MAX(titles) m FROM drivers").fetchone()["m"]
    holders = sorted(r[0] for r in con.execute(
        "SELECT full_name FROM drivers WHERE titles = ?", (t,)))
    r = rows.get("most-drivers-titles")
    check("records.most-drivers-titles agrees with drivers.titles",
          r is not None and r["value_num"] == t
          and sorted(r["holder"].split(", ")) == holders,
          f"{t}: {', '.join(holders)}")
    ct = con.execute("""SELECT id, constructors_titles FROM constructors
        ORDER BY constructors_titles DESC LIMIT 1""").fetchone()
    same("most-constructors-titles", ct["constructors_titles"], ct["id"],
         "constructors.constructors_titles")

    # 4. Most wins in a season, via race_results grouped by year.
    # WHERE winner_id IS NOT NULL: race_results carries a row for a race that
    # has not been run, so without it a calendar long enough - 24 announced
    # rounds - wins this ordering as a season of NULLs.
    sw = con.execute("""SELECT winner_id, year, COUNT(*) n FROM race_results
        WHERE winner_id IS NOT NULL
        GROUP BY year, winner_id ORDER BY n DESC LIMIT 1""").fetchone()
    same("most-wins-in-a-season", sw["n"], sw["winner_id"], "race_results by season")

    # 5. Closest title margin, via the stored seasons.margin column.
    m = con.execute("""SELECT year, margin, drivers_champion FROM seasons
        WHERE margin IS NOT NULL ORDER BY margin LIMIT 1""").fetchone()
    same("closest-championship-margin", m["margin"], m["drivers_champion"], "seasons.margin")

    # 6. Consecutive constructors' titles, as a gaps-and-islands query.
    run = con.execute("""SELECT constructors_champion c, COUNT(*) n FROM (
            SELECT year, constructors_champion,
                   year - ROW_NUMBER() OVER (PARTITION BY constructors_champion ORDER BY year) grp
              FROM seasons WHERE constructors_champion IS NOT NULL)
        GROUP BY c, grp ORDER BY n DESC LIMIT 1""").fetchone()
    same("most-consecutive-constructors-titles", run["n"], run["c"], "a window query over seasons")

    # 7. Fewest classified, counting numeric position_text rather than the flag.
    fc = con.execute("""SELECT race_id, SUM(position_text GLOB '[0-9]*') n FROM race_entries
        GROUP BY race_id ORDER BY n LIMIT 1""").fetchone()
    same("fewest-classified-finishers", fc["n"], str(fc["race_id"]), "position_text")

    # 8. Lowest grid for a winner, through race_results.winner_id.
    g = con.execute("""SELECT rr.winner_id, e.grid FROM race_results rr
        JOIN races r ON r.year = rr.year AND r.round = rr.round
        JOIN race_entries e ON e.race_id = r.id AND e.driver_id = rr.winner_id
        WHERE e.grid IS NOT NULL ORDER BY e.grid DESC LIMIT 1""").fetchone()
    same("lowest-grid-position-for-a-winner", g["grid"], g["winner_id"], "race_results and the grid")

    # 9. Longest circuit, from circuits alone (the build also reads the layouts).
    c = con.execute("""SELECT id, length_km FROM circuits WHERE gp_count > 0
        ORDER BY length_km DESC LIMIT 1""").fetchone()
    same("longest-circuit", c["length_km"], c["id"], "circuits.length_km")

    # 10. The career and conversion rates (WK-09) apply the floor their detail
    # states, recomputed with the wins from race_results' winner and
    # co-winner columns and the poles from its pole_id - the build reads
    # drivers.wins and race_entries.pole - and starts as the entries whose
    # result is not one of the five non-starts. Every holder of the top
    # share, since a record may be shared. The shares are compared as exact
    # fractions, and the stored two-place figure to within half a hundredth,
    # since Python's round() and SQLite's ROUND() part on a half.
    def top_share(rated, table, name):
        # The best share in {holder id: Fraction} and every holder's name;
        # (None, []) for an empty set, which the caller's check then fails.
        top = max(rated.values(), default=None)
        ids = sorted(k for k, v in rated.items() if v == top)
        return top, sorted(w[0] for w in con.execute(
            f"SELECT {name} FROM {table} WHERE id IN ({','.join('?' * len(ids))})", ids))

    def rate_top(key, per, unit, table="drivers", name="full_name"):
        # per: {holder id: (count, base)}; the floor is read off the detail.
        r = rows.get(key)
        m_ = re.search(rf"at least (\d+) {unit}", r["detail"]) if r else None
        floor = int(m_.group(1)) if m_ else None
        rated = {k: Fraction(100 * n, b) for k, (n, b) in per.items()
                 if floor is not None and b >= floor}
        top, want = top_share(rated, table, name)
        got = sorted(r["holder"].split(", ")) if r else []
        check(f"records.{key} applies the floor its detail states",
              r is not None and top is not None and abs(r["value_num"] - top) <= 0.005
              and got == want, f"floor {floor}, {float(top or 0):.4f}: {', '.join(want)}")
    starts = Counter(d for (d,) in con.execute("""SELECT driver_id FROM race_entries
        WHERE position_text IS NULL
           OR position_text NOT IN ('DNQ', 'DNPQ', 'DNS', 'DNP', 'EX')"""))
    wins = Counter(d for (d,) in con.execute("""SELECT winner_id FROM race_results
        WHERE winner_id IS NOT NULL
        UNION ALL SELECT co_winner_id FROM race_results WHERE co_winner_id IS NOT NULL"""))
    rate_top("highest-win-rate", {d: (wins[d], n) for d, n in starts.items()}, "starts")
    conv = {}
    for d, won in con.execute("""SELECT pole_id, pole_id IN (winner_id, co_winner_id)
            FROM race_results WHERE pole_id IS NOT NULL"""):
        n, b = conv.get(d, (0, 0))
        conv[d] = (n + (won or 0), b + 1)
    rate_top("highest-pole-conversion", conv, "poles")
    # A constructor's wins from race_results.constructor_id, which names the
    # winning car's; its starts as distinct races with one of its cars started.
    c_wins = Counter(c for (c,) in con.execute(
        "SELECT constructor_id FROM race_results WHERE constructor_id IS NOT NULL"))
    c_starts = dict(con.execute("""SELECT constructor_id, COUNT(DISTINCT race_id)
        FROM race_entries WHERE constructor_id IS NOT NULL
          AND (position_text IS NULL
               OR position_text NOT IN ('DNQ', 'DNPQ', 'DNS', 'DNP', 'EX'))
        GROUP BY constructor_id""").fetchall())
    rate_top("highest-constructor-win-rate", {c: (c_wins[c], n) for c, n in c_starts.items()},
             "starts", "constructors", "name")

    # 10b. A season's share of the poles (WK-09), through race_results.pole_id
    # by year - the build counts race_entries rows with pole = 1 - over the
    # completed races of every season that is over. Every holder of the top
    # share.
    sp = con.execute("""SELECT rr.pole_id d, rr.year, COUNT(*) n,
            (SELECT COUNT(*) FROM races x WHERE x.year = rr.year
                AND x.status = 'completed') t
          FROM race_results rr JOIN seasons s ON s.year = rr.year
         WHERE rr.pole_id IS NOT NULL AND s.drivers_champion IS NOT NULL
           AND NOT EXISTS (SELECT 1 FROM races o WHERE o.year = rr.year
                            AND o.status <> 'completed')
         GROUP BY rr.year, rr.pole_id""").fetchall()
    best = {}
    for x in sp:
        share = Fraction(100 * x["n"], x["t"])
        best[x["d"]] = max(best.get(x["d"], share), share)
    top, want = top_share(best, "drivers", "full_name")
    r = rows.get("highest-season-pole-share-driver")
    got = sorted(r["holder"].split(", ")) if r else []
    check("records.highest-season-pole-share-driver agrees with race_results.pole_id by season",
          r is not None and top is not None and abs(r["value_num"] - top) <= 0.005
          and got == want, f"{float(top or 0):.4f}: {', '.join(want)}")

    # 11. Wins from pole, through race_results' pole and winner columns.
    wp = con.execute("""SELECT d, COUNT(*) n FROM (
            SELECT winner_id d FROM race_results WHERE winner_id = pole_id
            UNION ALL SELECT co_winner_id FROM race_results WHERE co_winner_id = pole_id)
        GROUP BY d ORDER BY n DESC LIMIT 1""").fetchone()
    same("most-wins-from-pole", wp["n"], wp["d"], "race_results' pole and winner")

    # 12. Poles in a season, through race_results.pole_id by year.
    ps = con.execute("""SELECT pole_id, COUNT(*) n FROM race_results
        WHERE pole_id IS NOT NULL GROUP BY year, pole_id ORDER BY n DESC LIMIT 1""").fetchone()
    same("most-poles-in-a-season", ps["n"], ps["pole_id"], "race_results by season")

    # 13. Wins at one Grand Prix, through race_results by gp_id.
    wg = con.execute("""SELECT d, COUNT(*) n FROM (
            SELECT winner_id d, gp_id FROM race_results WHERE winner_id IS NOT NULL
            UNION ALL SELECT co_winner_id, gp_id FROM race_results WHERE co_winner_id IS NOT NULL)
        GROUP BY d, gp_id ORDER BY n DESC LIMIT 1""").fetchone()
    same("most-wins-at-one-grand-prix", wg["n"], wg["d"], "race_results by Grand Prix")

    # 14. Consecutive drivers' titles, as a gaps-and-islands query.
    dt = con.execute("""SELECT drivers_champion c, COUNT(*) n FROM (
            SELECT year, drivers_champion,
                   year - ROW_NUMBER() OVER (PARTITION BY drivers_champion ORDER BY year) grp
              FROM seasons WHERE drivers_champion IS NOT NULL)
        GROUP BY c, grp ORDER BY n DESC LIMIT 1""").fetchone()
    same("most-consecutive-drivers-titles", dt["n"], dt["c"], "a window query over seasons")

    # 15. Consecutive poles, as gaps and islands over the completed races in
    # date order - the build walks the races in Python instead. Every holder
    # of the longest run, since the record may be shared.
    runs = con.execute("""WITH o AS (
            SELECT rr.pole_id p, ROW_NUMBER() OVER (ORDER BY r.date_iso, r.year, r.round) i
              FROM race_results rr JOIN races r ON r.id = rr.id WHERE r.status = 'completed'),
          g AS (SELECT p, i - ROW_NUMBER() OVER (PARTITION BY p ORDER BY i) grp
                  FROM o WHERE p IS NOT NULL)
        SELECT p, COUNT(*) n FROM g GROUP BY p, grp""").fetchall()
    top = max(r["n"] for r in runs)
    run_holders = sorted({r["p"] for r in runs if r["n"] == top})
    r = rows.get("most-consecutive-poles")
    got = sorted(r["holder"].split(", ")) if r else []
    want = sorted(w[0] for w in con.execute(f"""SELECT full_name FROM drivers WHERE id IN
        ({','.join('?' * len(run_holders))})""", run_holders))
    check("records.most-consecutive-poles agrees with a window query over race_results",
          r is not None and r["value_num"] == top and got == want,
          f"{top}: {', '.join(run_holders)}")

    # 16. The constructors' poles record against constructors.poles, which a
    # later stage fills by its own query.
    cp = con.execute("""SELECT id, poles FROM constructors
        ORDER BY poles DESC LIMIT 1""").fetchone()
    same("most-constructor-poles", cp["poles"], cp["id"], "constructors.poles")

    # 17. Poles at one Grand Prix, through race_results.pole_id by gp_id - the
    # build counts race_entries rows with pole = 1.
    # Every holder of the most, since the record may be shared.
    pg = con.execute("""SELECT pole_id, COUNT(*) n FROM race_results
        WHERE pole_id IS NOT NULL GROUP BY pole_id, gp_id""").fetchall()
    top = max(r["n"] for r in pg)
    ids = sorted({r["pole_id"] for r in pg if r["n"] == top})
    want = sorted(w[0] for w in con.execute(
        f"SELECT full_name FROM drivers WHERE id IN ({','.join('?' * len(ids))})", ids))
    r = rows.get("most-poles-at-one-grand-prix")
    got = sorted(r["holder"].split(", ")) if r else []
    check("records.most-poles-at-one-grand-prix agrees with race_results by Grand Prix",
          r is not None and r["value_num"] == top and got == want,
          f"{top}: {', '.join(want)}")

    # 18/19. Runs at one Grand Prix, as gaps and islands over each Grand Prix's
    # completed editions - the build walks them in Python. A year the Grand
    # Prix was not held has no row, so it does not break a run. Every holder
    # of the longest, since the record may be shared.
    def gp_run_holders(hits):
        # hits: (race id, driver id d) for every race a driver took.
        runs = con.execute(f"""WITH o AS (
                SELECT id, gp_id g, ROW_NUMBER() OVER (
                           PARTITION BY gp_id ORDER BY date_iso, year, round) i
                  FROM races WHERE status = 'completed'),
              h AS (SELECT o.g, o.i, x.d FROM o JOIN ({hits}) x ON x.id = o.id
                     WHERE x.d IS NOT NULL),
              k AS (SELECT d, g, i - ROW_NUMBER() OVER (PARTITION BY d, g ORDER BY i) grp
                      FROM h)
            SELECT d, COUNT(*) n FROM k GROUP BY d, g, grp""").fetchall()
        top = max(r["n"] for r in runs)
        ids = sorted({r["d"] for r in runs if r["n"] == top})
        return top, sorted(w[0] for w in con.execute(
            f"SELECT full_name FROM drivers WHERE id IN ({','.join('?' * len(ids))})", ids))
    for key, hits, what in (
        ("most-consecutive-poles-at-one-grand-prix", "SELECT id, pole_id d FROM race_results",
         "race_results.pole_id"),
        ("most-consecutive-wins-at-one-grand-prix",
         "SELECT id, winner_id d FROM race_results "
         "UNION ALL SELECT id, co_winner_id FROM race_results",
         "race_results' winner and co-winner"),
    ):
        top, want = gp_run_holders(hits)
        r = rows.get(key)
        got = sorted(r["holder"].split(", ")) if r else []
        check(f"records.{key} agrees with a window query over {what}",
              r is not None and r["value_num"] == top and got == want,
              f"{top}: {', '.join(want)}")

    # 20-25. Seasons with a win or a pole, and runs of them, from race_results
    # (the winner, co-winner and polesitter columns, and the winning
    # constructor) - the build reads race_entries. A run is gaps and islands on
    # the year, which holds because every year from 1950 is a championship
    # season; the build walks the seasons in Python. Every holder of the top
    # figure, since a record may be shared.
    def season_holders(hits, runs, table, name):
        # hits: (year, holder id d) for every race the holder took.
        per = (f"""SELECT d, year - ROW_NUMBER() OVER (PARTITION BY d ORDER BY year) grp
                     FROM (SELECT DISTINCT year, d FROM ({hits}) WHERE d IS NOT NULL)"""
               if runs else f"SELECT DISTINCT d, year grp FROM ({hits}) WHERE d IS NOT NULL")
        got = con.execute(f"""SELECT d, COUNT(*) n FROM ({per})
                              GROUP BY d{', grp' if runs else ''}""").fetchall()
        top = max(r["n"] for r in got)
        ids = sorted({r["d"] for r in got if r["n"] == top})
        return top, sorted(w[0] for w in con.execute(
            f"SELECT {name} FROM {table} WHERE id IN ({','.join('?' * len(ids))})", ids))
    won = ("SELECT year, winner_id d FROM race_results "
           "UNION ALL SELECT year, co_winner_id FROM race_results")
    for key, hits, runs, table, name, what in (
        ("most-seasons-with-a-win", won, False, "drivers", "full_name",
         "race_results' winner and co-winner"),
        ("most-consecutive-seasons-with-a-win", won, True, "drivers", "full_name",
         "race_results' winner and co-winner"),
        ("most-seasons-with-a-pole", "SELECT year, pole_id d FROM race_results", False,
         "drivers", "full_name", "race_results.pole_id"),
        ("most-consecutive-seasons-with-a-pole", "SELECT year, pole_id d FROM race_results",
         True, "drivers", "full_name", "race_results.pole_id"),
        ("most-constructor-seasons-with-a-win",
         "SELECT year, constructor_id d FROM race_results", False, "constructors", "name",
         "race_results.constructor_id"),
        ("most-consecutive-constructor-seasons-with-a-win",
         "SELECT year, constructor_id d FROM race_results", True, "constructors", "name",
         "race_results.constructor_id"),
    ):
        top, want = season_holders(hits, runs, table, name)
        r = rows.get(key)
        got = sorted(r["holder"].split(", ")) if r else []
        check(f"records.{key} agrees with {'a window query over ' if runs else ''}{what}",
              r is not None and r["value_num"] == top and got == want,
              f"{top}: {', '.join(want)}")

    # 26/27. WK-16's sprint podiums through position_text, where the build
    # reads finish_position, and sprint points through the points_systems
    # scale applied to each finishing position, where the build sums the
    # stored points. Every holder of the top figure, since a record may be
    # shared.
    def sprint_top(per_driver, key, what):
        top = max(per_driver.values(), default=None)
        ids = sorted(d for d, n in per_driver.items() if n == top)
        want = sorted(w[0] for w in con.execute(
            f"SELECT full_name FROM drivers WHERE id IN ({','.join('?' * len(ids))})", ids))
        r = rows.get(key)
        got = sorted(r["holder"].split(", ")) if r else []
        check(f"records.{key} agrees with {what}",
              r is not None and top is not None and r["value_num"] == top and got == want,
              f"{top}: {', '.join(want)}")
    pod = Counter(d for (d,) in con.execute(
        "SELECT driver_id FROM sprint_results WHERE position_text IN ('1', '2', '3')"))
    sprint_top(pod, "most-sprint-podiums", "sprint_results.position_text")
    systems = [(r["from_year"], r["to_year"], json.loads(r["scale"])) for r in con.execute(
        "SELECT from_year, to_year, scale FROM points_systems WHERE session = 'sprint'")]
    pts, unscaled = Counter(), set()
    for did, year, pos in con.execute("""SELECT s.driver_id, r.year, s.finish_position
            FROM sprint_results s JOIN races r ON r.id = s.race_id
           WHERE s.finish_position IS NOT NULL"""):
        scale = [sc for a, b, sc in systems if a <= year <= (b or year)]
        if len(scale) != 1:
            unscaled.add(year)
        elif pos <= len(scale[0]):
            pts[did] += scale[0][pos - 1]
    check("every season with a sprint classification has exactly one sprint points scale",
          not unscaled, ", ".join(map(str, sorted(unscaled))))
    sprint_top(pts, "most-sprint-points", "the sprint points scale applied to each finish")

    # WK-11. The build counts race_entries rows with finish_position = 1 and
    # walks the runs in Python; these read the winners from the race_results
    # view instead, and find the runs and the debuts with window queries.
    # Every holder is compared, since each record may be shared.
    def same_holders(key, value, ids, what):
        r = rows.get(key)
        want = sorted({n for (n,) in con.execute(
            f"SELECT full_name FROM drivers WHERE id IN ({','.join('?' * len(ids))})",
            sorted(ids))})
        got = sorted(r["holder"].split(", ")) if r else []
        check(f"records.{key} agrees with {what}",
              r is not None and r["value_num"] == value and got == want,
              f"recomputed {value}: {', '.join(want)}; stored "
              + (f"{r['value_num']:g}: {r['holder']}" if r else "nothing"))

    WINNERS = """SELECT rr.id, winner_id d FROM race_results rr WHERE winner_id IS NOT NULL
                 UNION ALL
                 SELECT rr.id, co_winner_id FROM race_results rr WHERE co_winner_id IS NOT NULL"""
    runs = con.execute(f"""WITH o AS (
            SELECT r.id, r.year, ROW_NUMBER() OVER (PARTITION BY r.year
                                                    ORDER BY r.date_iso, r.round) i
              FROM races r WHERE r.status = 'completed'),
          g AS (SELECT o.year, w.d, o.i - ROW_NUMBER() OVER (PARTITION BY o.year, w.d
                                                              ORDER BY o.i) grp
                  FROM o JOIN ({WINNERS}) w ON w.id = o.id)
        SELECT d, COUNT(*) n FROM g WHERE grp = 0 GROUP BY year, d""").fetchall()
    top = max(r["n"] for r in runs)
    same_holders("most-consecutive-wins-from-season-start", top,
                 {r["d"] for r in runs if r["n"] == top},
                 "a window query over race_results by season")

    firsts = con.execute(f"""WITH f AS (
            SELECT e.driver_id d, MIN(r.year) y FROM race_entries e
              JOIN races r ON r.id = e.race_id GROUP BY e.driver_id)
        SELECT w.d, COUNT(*) n FROM ({WINNERS}) w JOIN races r ON r.id = w.id
          JOIN f ON f.d = w.d AND f.y = r.year GROUP BY w.d""").fetchall()
    top = max(r["n"] for r in firsts)
    same_holders("most-wins-in-first-season", top, {r["d"] for r in firsts if r["n"] == top},
                 "race_results winners in each driver's first year of entries")

    debut = {r["d"] for r in con.execute(f"""WITH e AS (
            SELECT e.driver_id d, e.race_id,
                   RANK() OVER (PARTITION BY e.driver_id ORDER BY r.date_iso) k
              FROM race_entries e JOIN races r ON r.id = e.race_id)
        SELECT DISTINCT e.d FROM e JOIN ({WINNERS}) w ON w.id = e.race_id AND w.d = e.d
         WHERE e.k = 1""")}
    same_holders("won-on-debut-driver", len(debut), debut,
                 "a ranking of each driver's entries against race_results winners")

    # WK-12. The build walks the entries in Python; these number each
    # driver's entries with a window, read 'without' off the career columns
    # and the season points view, and take a constructor's wins from the
    # race_results view. Every holder is compared.
    def same_set(key, value, ids, table, name_col, what):
        r = rows.get(key)
        want = sorted({n for (n,) in con.execute(
            f"SELECT {name_col} FROM {table} WHERE id IN ({','.join('?' * len(ids))})",
            sorted(ids))})
        got = sorted(r["holder"].split(", ")) if r else []
        check(f"records.{key} agrees with {what}",
              r is not None and bool(ids) and r["value_num"] == value and got == want,
              f"recomputed {value}: {', '.join(want)}; stored "
              + (f"{r['value_num']:g}: {r['holder']}" if r else "nothing"))

    def top(found):
        best = max((n for _, n in found), default=None)
        return best, {k for k, n in found if n == best}

    for key, hit in (("most-entries-before-first-pole", "e.pole = 1"),
                     ("most-entries-before-first-fastest-lap", "e.fastest_lap = 1"),
                     ("most-entries-before-first-podium", "e.position_text IN ('1', '2', '3')"),
                     ("most-entries-before-first-points", "e.points > 0")):
        # RANK() - 1 is the count of the driver's entries in earlier races.
        found = con.execute(f"""WITH n AS (
                SELECT e.driver_id d, e.pole, e.fastest_lap, e.position_text, e.points,
                       RANK() OVER (PARTITION BY e.driver_id ORDER BY r.date_iso) - 1 k
                  FROM race_entries e JOIN races r ON r.id = e.race_id)
            SELECT d, MIN(k) FROM n e WHERE {hit} GROUP BY d""").fetchall()
        same_set(key, *top(found), "drivers", "full_name",
                 "a ranking of each driver's entries by date")

    for key, col in (("most-entries-without-a-pole", "poles"),
                     ("most-entries-without-a-fastest-lap", "fastest_laps"),
                     ("most-entries-without-a-podium", "podiums")):
        found = con.execute(f"""SELECT d.id, COUNT(*) FROM drivers d
            JOIN race_entries e ON e.driver_id = d.id
            WHERE d.{col} = 0 GROUP BY d.id""").fetchall()
        same_set(key, *top(found), "drivers", "full_name", f"drivers.{col} = 0")
    # The view's season sum skips a NULL entry, so a driver with one is
    # left out here, as the build leaves them unplaced.
    found = con.execute("""SELECT driver_id, SUM(entries) FROM v_driver_season_points
        WHERE driver_id NOT IN (SELECT driver_id FROM race_entries WHERE points IS NULL)
        GROUP BY driver_id
        HAVING COUNT(race_points) = COUNT(*) AND SUM(race_points) = 0""").fetchall()
    same_set("most-entries-without-points", *top(found), "drivers", "full_name",
             "v_driver_season_points, every season's race points 0")

    found = con.execute("""WITH w AS (
            SELECT rr.constructor_id c, MIN(r.date_iso) dt FROM race_results rr
              JOIN races r ON r.id = rr.id WHERE rr.constructor_id IS NOT NULL GROUP BY 1)
        SELECT w.c, COUNT(DISTINCT e.race_id) FROM w
          LEFT JOIN race_entries e ON e.constructor_id = w.c
           AND e.race_id IN (SELECT id FROM races WHERE date_iso < w.dt)
         GROUP BY w.c""").fetchall()
    same_set("most-races-before-first-win-constructor", *top(found), "constructors", "name",
             "the race_results view's winning constructors")
    for key, hit in (("most-races-without-a-pole-constructor", "pole = 1"),
                     ("most-races-without-a-podium-constructor",
                      "position_text IN ('1', '2', '3')")):
        found = con.execute(f"""SELECT constructor_id, COUNT(DISTINCT race_id) FROM race_entries
            WHERE constructor_id IS NOT NULL GROUP BY constructor_id
            HAVING SUM({hit}) = 0""").fetchall()
        same_set(key, *top(found), "constructors", "name", f"no entry with {hit}")

    # WK-14. The build walks the champions in Python; these credit each title
    # in one SQL grouping, number the titles with a window, and count the
    # seasons from the race records' years. Every holder is compared.
    credited = con.execute("""SELECT s.year, s.drivers_champion d, e.constructor_id c,
            s.champion_team
          FROM seasons s JOIN races r ON r.year = s.year
          JOIN race_entries e ON e.race_id = r.id AND e.driver_id = s.drivers_champion
         WHERE e.constructor_id IS NOT NULL
         GROUP BY s.year, e.constructor_id HAVING SUM(e.points) > 0""").fetchall()
    # seasons.champion_team is typed in data/seasons.py, not derived: it has
    # to be one of the constructors the race records credit.
    typed = {r[0]: r[3] for r in credited}
    wrong = sorted(y for y, t in typed.items()
                   if t not in {r["c"] for r in credited if r[0] == y})
    titled = con.execute("SELECT COUNT(*) FROM seasons WHERE drivers_champion IS NOT NULL"
                         ).fetchone()[0]
    check("every drivers' title is credited to a constructor, its seasons.champion_team "
          "among them", len(typed) == titled and not wrong,
          f"{len(typed)} of {titled} titles credited"
          + (f"; champion_team not credited in {', '.join(map(str, wrong))}" if wrong else ""))
    pairs = {}
    for r in credited:
        pairs[(r["d"], r["c"])] = pairs.get((r["d"], r["c"]), 0) + 1
    best = max(pairs.values(), default=None)
    same_set("most-drivers-titles-with-one-constructor", best,
             {d for (d, _), n in pairs.items() if n == best}, "drivers", "full_name",
             "a grouping of the champions' scoring entries by constructor")
    teams = {}
    for r in credited:
        teams[r["c"]] = teams.get(r["c"], 0) + 1
    same_set("most-drivers-titles-by-constructor", *top(list(teams.items())),
             "constructors", "name", "a grouping of the champions' scoring entries")

    before = con.execute("""WITH t AS (SELECT drivers_champion d, MIN(year) y FROM seasons
                               WHERE drivers_champion IS NOT NULL GROUP BY 1)
        SELECT t.d, COUNT(DISTINCT r.year), MIN(r.year) FROM t
          JOIN race_entries e ON e.driver_id = t.d
          JOIN races r ON r.id = e.race_id AND r.year <= t.y GROUP BY t.d""").fetchall()
    first_year = con.execute("SELECT MIN(year) FROM seasons").fetchone()[0]
    fewest = min(n for _, n, f in before if f > first_year)
    same_set("fewest-seasons-before-first-title", fewest,
             {d for d, n, f in before if f > first_year and n == fewest}, "drivers",
             "full_name", f"a count of the race records' seasons, from after {first_year}")
    same_set("most-seasons-before-first-title", *top([(d, n) for d, n, _ in before]),
             "drivers", "full_name", "a count of the race records' seasons")

    for key, col, table in (("largest-gap-between-drivers-titles", "drivers_champion",
                             "drivers"),
                            ("largest-gap-between-constructors-titles",
                             "constructors_champion", "constructors")):
        found = con.execute(f"""SELECT k, g FROM (
                SELECT {col} k, year - LAG(year) OVER (PARTITION BY {col} ORDER BY year) - 1 g
                  FROM seasons WHERE {col} IS NOT NULL) WHERE g IS NOT NULL""").fetchall()
        same_set(key, *top(found), table, "full_name" if table == "drivers" else "name",
                 f"the years between one seasons.{col} title and the next")

    # WK-15. The build counts finish_position, grid and qualifying.position
    # and walks the runs in Python; these read position_text and grid_text,
    # count races per constructor with a correlated subquery, take the runs
    # with a window and the wins from the stored constructors.wins. Every
    # holder is compared.
    def pair_sql(tbl, col):
        return f"""SELECT DISTINCT x.race_id, x.constructor_id c FROM {tbl} x
              JOIN {tbl} y ON y.race_id = x.race_id AND y.{col} = '2'
                          AND y.constructor_id = x.constructor_id
             WHERE x.{col} = '1' AND x.constructor_id IS NOT NULL"""

    def text_pair(tbl, col):
        return con.execute(pair_sql(tbl, col)).fetchall()

    one_twos = text_pair("race_entries", "position_text")
    year_of = dict(con.execute("SELECT id, year FROM races").fetchall())
    per_season = {}
    for race, c in one_twos:
        per_season[(year_of[race], c)] = per_season.get((year_of[race], c), 0) + 1
    same_set("most-one-two-finishes-in-a-season",
             *top([(c, n) for (_, c), n in per_season.items()]), "constructors", "name",
             "position_text 1 and 2 to one constructor, by season")
    for key, label, pairs in (
            ("most-front-row-lockouts", "grid_text 1 and 2 to one constructor",
             text_pair("race_entries", "grid_text")),
            ("most-qualifying-one-twos", "qualifying.position_text 1 and 2 to one constructor",
             text_pair("qualifying", "position_text"))):
        count = {}
        for _, c in pairs:
            count[c] = count.get(c, 0) + 1
        same_set(key, *top(list(count.items())), "constructors", "name", label)

    # The ruling on #643: the qualifying record covers what qualifying holds,
    # and says so. Counted here by position_text, race by race; a shortfall
    # is a known_gaps row to write, which is a person's to word, so it warns.
    n_done = con.execute("SELECT COUNT(*) FROM races WHERE status = 'completed'").fetchone()[0]
    q_held = con.execute("""SELECT COUNT(*) FROM races r WHERE r.status = 'completed'
        AND EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = r.id AND q.position_text = '1')
        AND EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = r.id AND q.position_text = '2')"""
                         ).fetchone()[0]
    said = (f"every one of the {n_done} completed races" if q_held == n_done
            else f"for {q_held} of the {n_done} completed races")
    r = rows.get("most-qualifying-one-twos")
    check("records.most-qualifying-one-twos states the qualifying it covers",
          r is not None and said in r["detail"], said)
    warn("qualifying holds a first and second place for every completed race (#643: "
         "a shortfall is a known_gaps row)", q_held == n_done, f"{q_held} of {n_done}")

    def team_runs(hits):
        # hits: SQL giving (race_id, c), one row per race and constructor.
        return top(con.execute(f"""WITH o AS (
                SELECT id, ROW_NUMBER() OVER (ORDER BY date_iso, year, round) i
                  FROM races WHERE status = 'completed'),
              g AS (SELECT h.c, o.i - ROW_NUMBER() OVER (PARTITION BY h.c ORDER BY o.i) grp
                      FROM ({hits}) h JOIN o ON o.id = h.race_id)
            SELECT c, COUNT(*) FROM g GROUP BY c, grp""").fetchall())

    same_set("most-consecutive-one-two-finishes",
             *team_runs(pair_sql("race_entries", "position_text")), "constructors",
             "name", "a window over position_text 1 and 2 to one constructor")
    same_set("most-consecutive-constructor-fastest-laps",
             *team_runs("""SELECT DISTINCT race_id, constructor_id c FROM race_entries
                            WHERE fastest_lap = 1 AND constructor_id IS NOT NULL"""),
             "constructors", "name", "a window over the fastest_lap entries")
    found = con.execute("""SELECT c.id, (SELECT COUNT(*) FROM races r WHERE EXISTS (
            SELECT 1 FROM race_entries e WHERE e.race_id = r.id AND e.constructor_id = c.id
               AND e.fastest_lap = 1)) FROM constructors c""").fetchall()
    same_set("most-constructor-fastest-laps", *top(found), "constructors", "name",
             "races with a fastest_lap entry, per constructor")
    found = con.execute("""SELECT c.id, r.year, COUNT(*) FROM constructors c JOIN races r
         WHERE EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id
                          AND e.constructor_id = c.id AND e.fastest_lap = 1)
         GROUP BY c.id, r.year""").fetchall()
    same_set("most-constructor-fastest-laps-in-a-season",
             *top([(c, n) for c, _, n in found]), "constructors", "name",
             "races with a fastest_lap entry, per constructor and season")
    places = """SELECT DISTINCT race_id, position_text, constructor_id FROM race_entries
                  WHERE position_text IN ('1', '2', '3') AND constructor_id IS NOT NULL"""
    found = con.execute(f"""SELECT p.constructor_id, COUNT(*) FROM ({places}) p
          JOIN races r ON r.id = p.race_id GROUP BY p.constructor_id, r.year""").fetchall()
    same_set("most-constructor-podiums-in-a-season", *top(found), "constructors", "name",
             "podium places by position_text, per constructor and season")
    found = con.execute(f"""SELECT p.constructor_id, COUNT(*) FROM ({places}) p
          JOIN constructors c ON c.id = p.constructor_id
         WHERE c.wins = 0 GROUP BY p.constructor_id""").fetchall()
    same_set("most-constructor-podiums-without-a-win", *top(found), "constructors", "name",
             "podium places by position_text where constructors.wins is 0")

    # WK-17. The build sums race_entries and sprint_results in one union,
    # counts distinct races with points, walks the runs in Python and takes
    # the ages from julianday(); these sum v_driver_season_points' seasons,
    # take the winless from the race_results view, group each driver's
    # entries by race, number the runs with a window and count the ages by
    # the calendar in Python. Points are compared to two places, as the
    # records hold a seventh as 0.14. Every holder is compared.
    def same_points(key, found, what):
        r = rows.get(key)
        best = max((round(n, 2) for _, n in found), default=None)
        ids = {k for k, n in found if round(n, 2) == best}
        want = sorted({n for (n,) in con.execute(
            f"SELECT full_name FROM drivers WHERE id IN ({','.join('?' * len(ids))})",
            sorted(ids))})
        got = sorted(r["holder"].split(", ")) if r else []
        check(f"records.{key} agrees with {what}",
              r is not None and bool(ids) and round(r["value_num"], 2) == best and got == want,
              f"recomputed {best}: {', '.join(want)}; stored "
              + (f"{r['value_num']:g}: {r['holder']}" if r else "nothing"))

    season_sums = con.execute("""SELECT driver_id, SUM(points) FROM v_driver_season_points
        GROUP BY driver_id HAVING SUM(points) > 0""").fetchall()
    same_points("most-career-points", season_sums, "v_driver_season_points summed by season")
    winners = {d for (d,) in con.execute("""SELECT winner_id FROM race_results
        WHERE winner_id IS NOT NULL
        UNION SELECT co_winner_id FROM race_results WHERE co_winner_id IS NOT NULL""")}
    same_points("most-points-without-a-win", [(d, n) for d, n in season_sums if d not in winners],
                "v_driver_season_points for drivers the race_results view names no winner")
    found = con.execute("""SELECT driver_id, COUNT(*) FROM (
            SELECT driver_id, race_id FROM race_entries
             GROUP BY driver_id, race_id HAVING SUM(points) > 0)
        GROUP BY driver_id""").fetchall()
    same_set("most-points-finishes", *top(found), "drivers", "full_name",
             "each driver's entries grouped by race")
    same_set("most-consecutive-points-finishes", *top(con.execute("""WITH o AS (
            SELECT id, ROW_NUMBER() OVER (ORDER BY date_iso, year, round) i
              FROM races WHERE status = 'completed'),
          h AS (SELECT DISTINCT race_id, driver_id d FROM race_entries WHERE points > 0),
          g AS (SELECT h.d, o.i - ROW_NUMBER() OVER (PARTITION BY h.d ORDER BY o.i) grp
                  FROM h JOIN o ON o.id = h.race_id)
        SELECT d, COUNT(*) FROM g GROUP BY d, grp""").fetchall()),
             "drivers", "full_name", "a window query over the races with points")
    ages = [((date.fromisoformat(day) - date.fromisoformat(born)).days, d)
            for d, born, day in con.execute("""SELECT e.driver_id, dr.born, r.date_iso
                FROM race_entries e JOIN races r ON r.id = e.race_id
                JOIN drivers dr ON dr.id = e.driver_id
               WHERE e.points > 0 AND dr.born IS NOT NULL AND r.date_iso IS NOT NULL""")]
    for key, pick in (("youngest-points-scorer", min), ("oldest-points-scorer", max)):
        age = pick((a for a, _ in ages), default=None)
        same_set(key, age, {d for a, d in ages if a == age}, "drivers", "full_name",
                 "each scoring entry's age counted by the calendar")

    # WK-18. The build counts distinct constructor and circuit ids in SQL,
    # takes a career's span by the calendar in Python and the places gained
    # from grid and finish_position; these gather the sets in Python from
    # position_text, take the span with julianday() and the places from
    # grid_text and position_text. Every holder is compared.
    for what, hit in (("win", "e.position_text = '1'"), ("pole", "e.pole = 1"),
                      ("podium", "e.position_text IN ('1', '2', '3')")):
        teams, venues = {}, {}
        for d, c, v in con.execute(f"""SELECT e.driver_id, e.constructor_id, r.circuit_id
                FROM race_entries e JOIN races r ON r.id = e.race_id WHERE {hit}"""):
            if c is not None:
                teams.setdefault(d, set()).add(c)
            if v is not None:
                venues.setdefault(d, set()).add(v)
        for key, found in ((f"most-constructors-with-a-{what}", teams),
                           (f"most-circuits-with-a-{what}", venues)):
            same_set(key, *top([(d, len(v)) for d, v in found.items()]), "drivers",
                     "full_name", f"the {what}s' distinct ids gathered in Python")
    same_set("longest-career-span", *top(con.execute("""SELECT e.driver_id,
            CAST(julianday(MAX(r.date_iso)) - julianday(MIN(r.date_iso)) AS INTEGER)
          FROM race_entries e JOIN races r ON r.id = e.race_id
         WHERE COALESCE(e.position_text, '') NOT IN ('DNQ', 'DNPQ', 'DNS', 'DNP', 'EX')
           AND r.status = 'completed'
         GROUP BY e.driver_id""").fetchall()),
             "drivers", "full_name", "julianday() over each driver's starts")
    same_set("most-positions-gained-in-a-race", *top(con.execute("""SELECT driver_id,
            CAST(grid_text AS INTEGER) - CAST(position_text AS INTEGER)
          FROM race_entries WHERE grid_text GLOB '[0-9]*' AND position_text GLOB '[0-9]*'
        """).fetchall()), "drivers", "full_name", "grid_text against position_text")

    # WK-23. The build takes the running table's first place after each
    # round and walks the races in Python; this finds the leader as the
    # driver on the round's most points whom no driver on as many is placed
    # ahead of, picks each round's table by window, and counts the runs as
    # islands of consecutive race numbers, all in SQL. Where one driver has
    # the most points outright the leader comes from the points alone; where
    # drivers are level on them the record takes F1DB's order by definition,
    # so this reads it too, and the detail's count of those rounds, from the
    # points alone, is checked below.
    f1db = {"f1db": harvest_module().F1DB_SOURCE}
    same_set("most-races-as-championship-leader", *top(con.execute(
        CHAMPIONSHIP_LEADERS + " SELECT d, COUNT(*) FROM led GROUP BY d", f1db).fetchall()),
        "drivers", "full_name", "the running tables' leaders found in SQL")
    same_set("most-consecutive-races-as-championship-leader", *top(con.execute(
        CHAMPIONSHIP_LEADERS + """, run AS (SELECT d, g - ROW_NUMBER() OVER (PARTITION BY d ORDER BY g) i
                                FROM led)
        SELECT d, COUNT(*) FROM run GROUP BY d, i""", f1db).fetchall()),
        "drivers", "full_name", "islands of consecutive races in SQL")
    level, together = con.execute(CHAMPIONSHIP_LEADERS + """,
        n AS (SELECT year, after_round, SUM(points = top) k FROM t GROUP BY year, after_round),
        j AS (SELECT g FROM led GROUP BY g HAVING COUNT(*) > 1)
        SELECT COUNT(*), (SELECT COUNT(*) FROM j)
          FROM n JOIN g ON g.year = n.year AND g.round = n.after_round
         WHERE k > 1""", f1db).fetchone()
    said = (f"In {level} round{'' if level == 1 else 's'} two or more drivers were level on "
            f"the most points: the table separates them in {level - together:,} and places "
            f"them first together in {together:,}. ")
    detail = rows.get("most-races-as-championship-leader", {"detail": ""})["detail"]
    check("records.most-races-as-championship-leader says how many rounds were level on the "
          "most points, and how the table placed them", level > 0 and said in detail,
          f"recomputed {level} level, {together} led together")

    # WK-25. The build groups each race's entries by constructor in Python
    # and reads grid and finish_position; this pairs them with a self-join in
    # SQL and reads grid_text and position_text, as published. The holder is
    # a pair, so the value and the whole sentence naming the holding pairs -
    # each pair's figure, constructors and seasons, the races both started
    # and who was first - are rebuilt here from the join's own rows and
    # compared whole.
    full = dict(con.execute("SELECT id, full_name FROM drivers").fetchall())
    joined = con.execute("""
        SELECT a.race_id, a.driver_id x, b.driver_id y, a.grid_text ga, b.grid_text gb,
               a.position_text pa, b.position_text pb, c.name, r.year, r.date_iso
          FROM race_entries a JOIN race_entries b ON b.race_id = a.race_id
           AND b.constructor_id = a.constructor_id AND b.driver_id > a.driver_id
          JOIN constructors c ON c.id = a.constructor_id JOIN races r ON r.id = a.race_id
         ORDER BY r.date_iso, a.race_id""").fetchall()
    not_started = ("DNQ", "DNPQ", "DNS", "DNP", "EX")
    one_two = lambda t: {t["pa"], t["pb"]} == {"1", "2"}         # noqa: E731
    front = lambda t: {t["ga"], t["gb"]} == {"1", "2"}           # noqa: E731

    def both_started(p, ts):
        return f", both starting in {sum(t['pa'] not in not_started and t['pb'] not in not_started for t in ts):,}"

    def who_first(p, ts):
        firsts = [(d, sum((t["x"] if t["pa"] == "1" else t["y"]) == d for t in ts)) for d in p]
        return ", " + " and ".join(f"{full[d]} first in {n:,}" for d, n in
                                   sorted(firsts, key=lambda f: (-f[1], full[f[0]])))

    for key, hit, said in (("most-races-as-team-mates", lambda t: True, both_started),
                           ("most-one-two-finishes-as-team-mates", one_two, who_first),
                           ("most-front-rows-as-team-mates", front, lambda p, ts: ""),
                           ("most-one-two-finishes-from-the-front-row-as-team-mates",
                            lambda t: one_two(t) and front(t), lambda p, ts: "")):
        races = {}
        for t in joined:
            if hit(t):
                races.setdefault((t["x"], t["y"]), {}).setdefault(t["race_id"], t)
        best, pairs = top([(p, len(rs)) for p, rs in races.items()])
        same_set(key, best, {d for p in pairs for d in p}, "drivers", "full_name",
                 "a self-join of race_entries in SQL")
        parts = []
        for p in sorted(pairs, key=lambda p: " and ".join(sorted(full[d] for d in p))):
            ts = list(races[p].values())
            teams = {}
            for t in ts:
                teams.setdefault(t["name"], []).append(t["year"])
            where = " and ".join(f"{c} {ys[0]}" + ("" if ys[0] == ys[-1] else f"-{ys[-1]}")
                                 for c, ys in teams.items())
            parts.append(" and ".join(full[d] for d in sorted(p, key=lambda d: (full[d], d)))
                         + f", {best:,} race{'' if best == 1 else 's'} at {where}"
                         + said(p, ts))
        drivers = {d for p in pairs for d in p}
        lead_in = ("The holder is one pair of drivers, not two drivers level on it: "
                   if len(pairs) == 1 else
                   f"The holders are {len(pairs):,} pairs level on it, not "
                   f"{len(drivers):,} drivers: ")
        sentence = lead_in + "; ".join(parts) + ". Next: "
        value = (f"{best:,}, at " + " and ".join(teams) if len(pairs) == 1
                 else f"{best:,} each")
        r = rows.get(key, {"detail": "", "value": ""})
        check(f"records.{key} names its pair{'' if len(pairs) == 1 else 's'} as the race "
              "records do: figure, constructors and seasons, and what the detail adds",
              bool(pairs) and sentence in r["detail"] and r["value"] == value,
              f"recomputed {value!r}: {sentence}")

    # A reading of Wikipedia's lists is filed against the record as it now
    # stands: every declared reading is a row, and its stored side is the
    # record's holder and value, so a record that moves takes its row along.
    declared = {k for k, *_ in harvest_module().RECORDS_LIST_READINGS}
    filed = {r["row_key"]: r for r in con.execute(
        "SELECT * FROM discrepancies WHERE kind = 'records-list' AND tbl = 'records'")}

    def as_stands(k, subject):
        held = subject in rows[k]["holder"].split(", ")
        return (f"{rows[k]['record']}: {rows[k]['value']}"
                + ("" if held else f", held by {rows[k]['holder']}"),
                held)
    stale = sorted(k for k, r in filed.items()
                   if k not in rows
                   or (r["stored_value"], r["status"] != "resolved")
                   != as_stands(k, r["subject"]))
    check("every records-list reading is filed against the record as it stands",
          set(filed) == declared and not stale,
          f"declared {len(declared)}, filed {len(filed)}"
          + (f"; not as the record stands: {', '.join(stale)}" if stale else ""))
    # WK-14's readings of a title's credit, against the grouping above.
    names_of = {r[0]: r[1] for r in con.execute("SELECT id, name FROM constructors")}
    want = {d: f"{y} credited to " + " and ".join(sorted(names_of[r["c"]] for r in credited
                                                         if r[0] == y))
            for y, d, *_ in harvest_module().RECORDS_LIST_CREDITS}
    got = {r[0]: r[1] for r in con.execute("""SELECT row_key, stored_value FROM discrepancies
        WHERE kind = 'records-list' AND tbl = 'drivers'""")}
    check("every records-list title credit is filed with the race records' credit",
          bool(want) and got == want, f"declared {want}, filed {got}")
    # AF-94: an entrant's tyres as a second source lists them, filed against
    # the entrant's entry list as it now stands, and resolved once the list
    # names the same makers.
    from data import seasons as _S
    want = {}
    for yr, eid, fcid, listed, _why in _S.TYRE_READINGS:
        names = []
        for (tn,) in con.execute("""SELECT tyre_names FROM season_entrants
                WHERE year = ? AND entrant_id = ? AND f1db_constructor_id = ?
                ORDER BY id""", (yr, eid, fcid)):
            names += [n for n in (tn or "").split("+") if n and n not in names]
        want[f"{yr}|{eid}|{fcid}"] = (" and ".join(names) or None, " and ".join(listed),
                                      "resolved" if set(names) == set(listed) else "open")
    got = {r[0]: (r[1], r[2], r[3]) for r in con.execute("""SELECT row_key, stored_value,
        derived_value, status FROM discrepancies WHERE kind = 'entrant-tyres'""")}
    check("every entrant-tyres reading is filed against the entry list as it stands",
          bool(want) and got == want, f"declared {want}, filed {got}")

    dist = con.execute("""SELECT category, COUNT(*) n FROM records
        GROUP BY category ORDER BY category""").fetchall()
    print("        " + ", ".join(f"{d['category']}={d['n']}" for d in dist)
          + f"; as of {as_of}")


# The drivers' championship leader after each round, for the two records of
# them in records_are_derived() and their rankings below (WK-23). Takes :f1db.
CHAMPIONSHIP_LEADERS = """WITH g AS (
            SELECT year, round, ROW_NUMBER() OVER (ORDER BY date_iso, year, round) g
              FROM races WHERE status = 'completed'),
        pick AS (
            SELECT year, after_round, source, ROW_NUMBER() OVER (
                     PARTITION BY year, after_round
                     ORDER BY source = :f1db DESC, source) k
              FROM standings WHERE basis = 'running' AND table_type = 'drivers'
             GROUP BY year, after_round, source),
        t AS (
            SELECT s.year, s.after_round, s.driver_id, s.points, s.position,
                   MAX(s.points) OVER (PARTITION BY s.year, s.after_round) top
              FROM standings s JOIN pick p ON p.year = s.year
               AND p.after_round = s.after_round AND p.source = s.source AND p.k = 1
             WHERE s.basis = 'running' AND s.table_type = 'drivers'),
        led AS (
            SELECT g.g, t.driver_id d FROM t JOIN g ON g.year = t.year
               AND g.round = t.after_round
             WHERE t.points = t.top AND t.position = (
                   SELECT MIN(u.position) FROM t u WHERE u.year = t.year
                      AND u.after_round = t.after_round AND u.points = u.top))"""


def _record_recounts():
    """{record key: [(holder id, figure, said)]}: every place each record
    could rank, best or not, recounted for the section below. `said` is the
    place's whole note - the season, the race, a run's two ends - or None where
    it has none. A holder may be a pair, as a frozenset; a record that counts its
    holders and ranks none gives them with a figure of None.

    A different route from build.py's, which groups race_entries in SQL and
    reads finish_position, grid and the stored career columns: this walks one
    read of the entries in Python, on position_text and grid_text. The rule is
    what is recounted. A value held in one column alone is read from it here
    as there: an entry's pole, fastest lap and points, the champions and the
    runners-up, a season's margin and final table, a qualifying gap, a sprint's
    grid, a circuit's length and a driver's dates of birth and death. A run of
    titles is named by its years alone, open or not, as its record is."""
    done = [(r["id"], r["year"], f"{r['year']} {r['name_used']}", r["gp"], r["date_iso"])
            for r in con.execute("""SELECT r.*, g.name gp FROM races r
                LEFT JOIN grands_prix g ON g.id = r.gp_id
               WHERE r.status = 'completed' ORDER BY r.date_iso, r.year, r.round""")]
    order = [r[0] for r in done]
    year = {r[0]: r[1] for r in done}
    race = {r[0]: r[2] for r in done}
    gp = {r[0]: r[3] for r in done}
    day = {r[0]: r[4] for r in done}
    held = Counter(year.values())
    unfinished = {y for (y,) in con.execute(
        "SELECT DISTINCT year FROM races WHERE status <> 'completed'")}
    champions = {t: con.execute(f"SELECT year, {t}_champion FROM seasons WHERE {t}_champion "
                                "IS NOT NULL ORDER BY year").fetchall()
                 for t in ("drivers", "constructors")}
    over = {y for y, _ in champions["drivers"]} - unfinished
    team = dict(con.execute("SELECT id, name FROM constructors").fetchall())
    entries = [e for e in con.execute("""SELECT race_id, driver_id, constructor_id,
        position_text, grid_text, pole, fastest_lap, points FROM race_entries""") if e[0] in year]
    TESTS = {"win": lambda e: e[3] == "1", "podium": lambda e: e[3] in ("1", "2", "3"),
             "pole": lambda e: e[5] == 1, "fastest-lap": lambda e: e[6] == 1,
             "points": lambda e: e[7] is not None and e[7] > 0,
             "start": lambda e: e[3] not in ("DNQ", "DNPQ", "DNS", "DNP", "EX"),
             "entry": lambda e: True}
    # (what, 'd' or 'c') -> {(holder id, race id)}
    hits = {(what, who): {(e[at], e[0]) for e in entries if e[at] is not None and test(e)}
            for what, test in TESTS.items() for who, at in (("d", 1), ("c", 2))}

    def percent(n, of):
        # To two places, a half rounded up as SQLite's ROUND() does: 40.625
        # is 40.63, where Python's round() gives 40.62.
        return int(Fraction(10000 * n, of) + Fraction(1, 2)) / 100

    def tally(pairs, note=None):
        # note: {holder id: the note its place carries}, for a list with any.
        return [(h, n, note[h] if note else None)
                for h, n in Counter(h for h, _ in pairs).items()]

    def per_season(pairs):
        return Counter((h, year[r]) for h, r in pairs).items()

    def by_season(pairs, word="of"):
        return [(h, n, f"{word} the {held[y]} race{'' if held[y] == 1 else 's'}"
                       f"{' run so far' if y in unfinished else ''} in {y}")
                for (h, y), n in per_season(pairs)]

    def of_season(pairs):
        return [(h, percent(n, held[y]), f"{n} of {held[y]}, {y}")
                for (h, y), n in per_season(pairs) if y in over]

    def rate(pairs, base, floor):
        n, of = Counter(h for h, _ in pairs), Counter(h for h, _ in base)
        return [(h, percent(n[h], b), f"{n[h]} of {b}")
                for h, b in of.items() if b >= floor]

    def islands(held_at, last):
        # Runs in a holder's sorted positions: [(first, last, ongoing)].
        out = []
        for at in sorted(held_at):
            if out and out[-1][1] == at - 1:
                out[-1][1] = at
            else:
                out.append([at, at])
        return [(a, b, b == last) for a, b in out]

    def grouped(pairs, key=lambda r: r):
        out = {}
        for h, r in pairs:
            out.setdefault(h, set()).add(key(r))
        return out

    def ends(a, b, ongoing, dash=" to "):
        return (f"{a}{dash}{b}") + (" (ongoing)" if ongoing else "")

    def race_runs(pairs):
        at = {r: i for i, r in enumerate(order)}
        out = []
        for h, races in grouped(pairs).items():
            for a, b, going in islands({at[r] for r in races}, len(order) - 1):
                out.append((h, b - a + 1, ends(race[order[a]], race[order[b]], going)))
        return out

    def season_runs(pairs):
        return [(h, b - a + 1, ends(a, b, going, "-"))
                for h, years in grouped(pairs, lambda r: year[r]).items()
                for a, b, going in islands(years, max(held))]

    def in_seasons(pairs):
        # The seasons with one, and which: '2007-2021, 2024'.
        ys = grouped(pairs, lambda r: year[r])
        return [(h, len(y), ", ".join(str(a) if a == b else f"{a}-{b}"
                                      for a, b, _ in islands(y, None))) for h, y in ys.items()]

    def gp_pairs(pairs):
        out = {}
        for h, r in pairs:
            out.setdefault((h, gp[r]), []).append(year[r])
        return [(h, len(ys), f"{g}, {', '.join(map(str, sorted(ys)))}")
                for (h, g), ys in out.items() if g]

    def gp_runs(pairs):
        editions = {}
        for r in order:
            editions.setdefault(gp[r], []).append(r)
        out = []
        for g, eds in editions.items():
            here = {r: i for i, r in enumerate(eds)}
            for h, races in grouped((h, r) for h, r in pairs if r in here).items():
                for a, b, latest in islands({here[r] for r in races}, len(eds) - 1):
                    out.append((h, b - a + 1, f"{g} {year[eds[a]]}-{year[eds[b]]}"
                                + (" (the latest held)" if latest else "")))
        return out

    def opening_runs(pairs):
        calendar = {}
        for r in order:
            calendar.setdefault(year[r], []).append(r)
        out = []
        for h, races in grouped(pairs).items():
            for eds in calendar.values():
                n = next((i for i, r in enumerate(eds) if r not in races), len(eds))
                if n:
                    out.append((h, n, ends(race[eds[0]], race[eds[n - 1]],
                                           n == len(eds) and year[eds[0]] in unfinished)))
        return out

    def first_of(pairs, pick=min):
        return {h: pick(races, key=lambda r: (day[r], race[r]))
                for h, races in grouped(pairs).items()}

    def before_first(what, who):
        first = first_of(hits[what, who])
        unheld = {e[1] for e in entries if e[7] is None and e[1] in first
                  and day[e[0]] < day[first[e[1]]]} if what == "points" else set()
        n = Counter(h for h, r in hits["entry", who] if h in first and day[r] < day[first[h]])
        return [(h, n[h], f"before the {race[r]}") for h, r in first.items() if h not in unheld]

    def without(what, who, pairs=None):
        hit = {h for h, _ in hits[what, who]}
        unheld = {e[1] for e in entries if e[7] is None} if what == "points" else set()
        out = []
        for h, races in grouped(pairs or hits["entry", who]).items():
            if h not in hit | unheld:
                ys = {year[r if pairs is None else r[0]] for r in races}
                out.append((h, len(races), ends(min(ys), max(ys), False, "-")
                            if len(ys) > 1 else str(*ys)))
        return out

    born = dict(con.execute("SELECT id, born FROM drivers WHERE born IS NOT NULL").fetchall())

    def ages(what, pick):
        return [(d, (date.fromisoformat(day[r]) - date.fromisoformat(born[d])).days, race[r])
                for d, r in first_of(hits[what, "d"], pick).items() if d in born]

    R = {"most-consecutive-starts": race_runs(hits["start", "d"]),
         "most-race-entries": tally(hits["entry", "d"]),
         "most-points-finishes": tally(hits["points", "d"]),
         "most-consecutive-points-finishes": race_runs(hits["points", "d"]),
         "highest-win-rate": rate(hits["win", "d"], hits["start", "d"], 15),
         "highest-podium-rate": rate(hits["podium", "d"], hits["start", "d"], 15),
         "highest-fastest-lap-rate": rate(hits["fastest-lap", "d"], hits["start", "d"], 15),
         "highest-pole-rate": rate(hits["pole", "d"], hits["entry", "d"], 15),
         "highest-constructor-win-rate": rate(hits["win", "c"], hits["start", "c"], 15),
         "highest-constructor-pole-rate": rate(hits["pole", "c"], hits["entry", "c"], 15),
         "highest-pole-conversion": rate(hits["win", "d"] & hits["pole", "d"],
                                         hits["pole", "d"], 5),
         "highest-pole-conversion-constructor": rate(hits["win", "c"] & hits["pole", "c"],
                                                     hits["pole", "c"], 10),
         "most-wins-from-pole": tally(hits["win", "d"] & hits["pole", "d"]),
         "most-pole-win-fastest-lap": tally(hits["win", "d"] & hits["pole", "d"]
                                            & hits["fastest-lap", "d"]),
         "highest-season-win-share-driver": of_season(hits["win", "d"]),
         "highest-season-win-share-constructor": of_season(hits["win", "c"]),
         "highest-season-podium-share-driver": of_season(hits["podium", "d"]),
         "most-consecutive-wins-from-season-start": opening_runs(hits["win", "d"]),
         "most-wins-without-a-title": [x for x in tally(hits["win", "d"])
                                       if x[0] not in {d for _, d in champions["drivers"]}],
         "most-podiums-without-a-win": [x for x in tally(hits["podium", "d"])
                                        if x[0] not in {d for d, _ in hits["win", "d"]}]}
    for what, many in (("win", "wins"), ("pole", "poles"), ("podium", "podiums"),
                       ("fastest-lap", "fastest-laps")):
        d, c = hits[what, "d"], hits[what, "c"]
        if what == "podium":
            # A constructor's podiums are places, so two cars count twice.
            places = {(e[2], (e[0], e[3])) for e in entries
                      if e[2] is not None and TESTS["podium"](e)}
            c_all = tally(places)
            c_season = by_season(((c, r) for c, (r, _) in places), "from")
            R["most-constructor-podiums-without-a-win"] = without("win", "c", places)
        else:
            c_all, c_season = tally(c), by_season(c)
        R.update({
            f"most-{many}": tally(d), f"most-constructor-{many}": c_all,
            f"most-{many}-in-a-season": by_season(d),
            f"most-constructor-{many}-in-a-season": c_season,
            f"most-consecutive-{many}": race_runs(d),
            f"most-consecutive-constructor-{many}": race_runs(c),
            f"most-entries-before-first-{what}": before_first(what, "d"),
            f"most-entries-without-a-{what}": without(what, "d"),
            f"most-seasons-with-a-{what}": in_seasons(d),
            f"most-consecutive-seasons-with-a-{what}": season_runs(d),
            f"most-constructor-seasons-with-a-{what}": in_seasons(c),
            f"most-consecutive-constructor-seasons-with-a-{what}": season_runs(c)})
        if what != "podium":
            R[f"most-{many}-at-one-grand-prix"] = gp_pairs(d)
        if what in ("win", "pole"):
            R[f"most-consecutive-{many}-at-one-grand-prix"] = gp_runs(d)
        if what in ("pole", "fastest-lap"):
            R[f"highest-season-{what}-share-driver"] = of_season(d)
            R[f"highest-season-{what}-share-constructor"] = of_season(c)
        if what != "fastest-lap":
            venue = dict(con.execute("SELECT id, circuit_id FROM races").fetchall())
            at = {(h, venue[r]) for h, r in d if venue[r] is not None}
            R[f"most-circuits-with-a-{what}"] = tally(at)
            # Each constructor from the driver's first race with one for it.
            with_ = {}
            for e in entries:
                if e[2] is not None and TESTS[what](e):
                    met = (day[e[0]], team[e[2]])
                    teams = with_.setdefault(e[1], {})
                    teams[e[2]] = min(met, teams.get(e[2], met))
            R[f"most-constructors-with-a-{what}"] = [
                (h, len(ts), ", ".join(name for _, name in sorted(ts.values())))
                for h, ts in with_.items()]
    R["most-entries-before-first-points"] = before_first("points", "d")
    R["most-entries-without-points"] = without("points", "d")
    R["most-races-before-first-win-constructor"] = before_first("win", "c")
    for what in ("win", "pole", "podium"):
        R[f"most-races-without-a-{what}-constructor"] = without(what, "c")
    for noun, what in (("winner", "win"), ("starter", "start"), ("polesitter", "pole"),
                       ("podium", "podium"), ("fastest-lap", "fastest-lap"),
                       ("points-scorer", "points")):
        R[f"youngest-{noun}"], R[f"oldest-{noun}"] = ages(what, min), ages(what, max)
    first, last = first_of(hits["start", "d"]), first_of(hits["start", "d"], max)
    R["longest-career-span"] = [
        (d, (date.fromisoformat(day[last[d]]) - date.fromisoformat(day[r])).days,
         f"{race[r]} to {race[last[d]]}") for d, r in first.items()]
    # First seasons and debuts, of an entry whether or not it started.
    debut = first_of(hits["entry", "d"])
    R["most-wins-in-first-season"] = by_season(
        {(d, r) for d, r in hits["win", "d"] if year[r] == year[debut[d]]})
    for key, who in (("won-on-debut-driver", "d"), ("won-on-debut-constructor", "c")):
        began = first_of(hits["entry", who])
        R[key] = [(h, None, race[r]) for h, r in hits["win", who] if day[r] == day[began[h]]]
    # A race's own figures.
    def whole(text):
        return int(text) if text and text.isdigit() else None

    def nth(text):
        teen = len(text) > 1 and text[-2] == "1"
        return text + ("th" if teen else {"1": "st", "2": "nd", "3": "rd"}.get(text[-1], "th"))
    R["fewest-classified-finishers"] = [(str(r), sum(whole(p) is not None for p in ps), None)
                                        for r, ps in texts_by_race(entries).items()]
    R["fewest-starters"] = [(str(r), n, None) for r, n in
                            Counter(e[0] for e in entries if TESTS["start"](e)).items()]
    R["lowest-grid-position-for-a-winner"] = [
        (e[1], whole(e[4]), race[e[0]]) for e in entries if e[3] == "1" and whole(e[4])]
    R["most-positions-gained-in-a-race"] = [
        (e[1], whole(e[4]) - whole(e[3]), f"{nth(e[4])} to {nth(e[3])}, {race[e[0]]}")
        for e in entries if whole(e[4]) and whole(e[3])]
    R["most-wins-with-one-constructor"] = [
        (d, n, f"with {team[c]}") for (d, c), n in
        Counter((e[1], e[2]) for e in entries if e[3] == "1" and e[2] is not None).items()]
    # Two cars of one constructor in the first two places of a list of
    # (race, constructor, place) - the race, the grid, qualifying.
    def one_twos(rows):
        at = {}
        for r, c, p in rows:
            if c is not None and p in ("1", "2"):
                at.setdefault((r, p), set()).add(c)
        return {(c, r) for (r, p), cs in at.items() if p == "1"
                for c in cs & at.get((r, "2"), set())}
    pairs = one_twos((e[0], e[2], e[3]) for e in entries)
    R["most-one-two-finishes"] = tally(pairs)
    R["most-one-two-finishes-in-a-season"] = by_season(pairs)
    R["most-consecutive-one-two-finishes"] = race_runs(pairs)
    R["most-front-row-lockouts"] = tally(one_twos((e[0], e[2], e[4]) for e in entries))
    R["most-qualifying-one-twos"] = tally(one_twos(con.execute(
        "SELECT race_id, constructor_id, position_text FROM qualifying").fetchall()))
    driver = dict(con.execute("SELECT id, full_name FROM drivers").fetchall())
    on_pole = {r: driver.get(d) for r, d in con.execute(
        "SELECT race_id, driver_id FROM qualifying WHERE position_text = '1'")}
    R["closest-pole-margin"] = [
        (str(r), float(g[1:]), f"{on_pole[r]} over {driver[d]}" if on_pole.get(r) else None)
        for r, g, d in con.execute(
            "SELECT race_id, gap, driver_id FROM qualifying WHERE position_text = '2'")
        if re.fullmatch(r"\+\d+\.\d+", g or "") and float(g[1:]) > 0]
    lengths = {}
    raced = {c for (c,) in con.execute(
        "SELECT circuit_id FROM races WHERE status = 'completed'")}
    for c, km in con.execute("""SELECT id, length_km FROM circuits
            UNION ALL SELECT circuit_id, length_km FROM circuit_layouts"""):
        if km is not None and c in raced:
            lengths[c] = max(km, lengths.get(c, 0))
    R["longest-circuit"] = [(c, km, None) for c, km in lengths.items()]
    # Championships.
    for kind, key in (("drivers", "most-drivers-titles"),
                      ("constructors", "most-constructors-titles")):
        won = [(h, y) for y, h in champions[kind]]
        R[key] = tally(won, {h: ", ".join(map(str, sorted(ys)))
                             for h, ys in grouped(won).items()})
        R[f"most-consecutive-{kind}-titles"] = [
            (h, b - a + 1, ends(a, b, False, "-") if a != b else str(a))
            for h, ys in grouped(won).items() for a, b, _ in islands(ys, None)]
        decided = [y for y, _ in champions[kind]]
        R[f"largest-gap-between-{kind}-titles"] = [
            (h, sum(a < y < b for y in decided), f"{a} to {b}")
            for h, ys in grouped(won).items() for a, b in zip(sorted(ys), sorted(ys)[1:])]
    scored = Counter()
    champion = dict(champions["drivers"])
    for e in entries:
        if champion.get(year[e[0]]) == e[1] and e[7]:
            scored[e[1], e[2], year[e[0]]] += e[7]
    listed = lambda ys: ", ".join(map(str, sorted(ys)))                   # noqa: E731
    R["most-drivers-titles-with-one-constructor"] = [
        (d, len(ys), f"with {team[c]}, {listed(ys)}")
        for (d, c), ys in grouped(((d, c), y) for d, c, y in scored).items()]
    R["most-drivers-titles-by-constructor"] = [
        (c, len(ys), listed(ys)) for c, ys in grouped((c, y) for _, c, y in scored).items()]
    title = {}
    for y, d in champions["drivers"]:
        title.setdefault(d, y)
    seasons = [(d, sorted(y for y in ys if y <= title[d]))
               for d, ys in grouped(hits["entry", "d"], lambda r: year[r]).items() if d in title]
    R["most-seasons-before-first-title"] = [(d, len(ys), f"{ys[0]}-{ys[-1]}" if ys[0] != ys[-1]
                                             else str(ys[0])) for d, ys in seasons]
    R["fewest-seasons-before-first-title"] = [
        (d, len(ys), f"{ys[0]}-{ys[-1]}") for d, ys in seasons if ys[0] > min(held)]
    R["closest-championship-margin"] = [
        (d, m, f"{y}, over {driver.get(second)}") for y, d, second, m in con.execute(
            """SELECT year, drivers_champion, runner_up, margin FROM seasons
                WHERE margin IS NOT NULL""") if y in over]
    R["posthumous-champion"] = [
        (d, None, f"{y}, died {died}") for y, d, died in con.execute(
            """SELECT s.year, d.id, d.died FROM seasons s
                 JOIN drivers d ON d.id = s.drivers_champion WHERE d.died IS NOT NULL""")
        if died < max(day[r] for r in order if year[r] == y)]
    for kind, col, key in (("drivers", "driver_id", "most-driver-points-in-a-season"),
                           ("constructors", "constructor_id",
                            "most-constructor-points-in-a-season")):
        best = {}
        for h, y, p in con.execute(f"""SELECT {col}, year, points FROM v_standings_final
                WHERE table_type = '{kind}' AND points IS NOT NULL AND {col} IS NOT NULL"""):
            best[h, y] = max(p, best.get((h, y), p))
        R[key] = [(h, p, str(y)) for (h, y), p in best.items()]
    f1db = {"f1db": harvest_module().F1DB_SOURCE}
    led = {(d, order[g - 1]) for d, g in con.execute(
        CHAMPIONSHIP_LEADERS + " SELECT d, g FROM led", f1db)}
    R["most-races-as-championship-leader"] = tally(led)
    # The ranking holds each driver's every run, so these are not merged.
    R["most-consecutive-races-as-championship-leader"] = race_runs(led)
    career = [(d, p, None) for d, p in con.execute(
        """SELECT driver_id, SUM(points) FROM v_driver_season_points
            GROUP BY driver_id HAVING SUM(points) > 0""")]
    R["most-career-points"] = career
    R["most-points-without-a-win"] = [x for x in career
                                      if x[0] not in {d for d, _ in hits["win", "d"]}]
    sprints = con.execute(
        "SELECT driver_id, race_id, position_text, grid, points FROM sprint_results").fetchall()
    R["most-sprint-wins"] = tally([s[:2] for s in sprints if s[2] == "1"])
    R["most-sprint-podiums"] = tally([s[:2] for s in sprints if s[2] in ("1", "2", "3")])
    R["most-sprint-poles"] = tally([s[:2] for s in sprints if s[3] == 1])
    points = Counter()
    for s in sprints:
        points[s[0]] += s[4] or 0
    R["most-sprint-points"] = [(d, p, None) for d, p in points.items() if p]
    # Team-mates: two drivers under one constructor in one race.
    cars = {}
    for e in entries:
        if e[2] is not None:
            cars.setdefault((e[0], e[2]), []).append(e)
    together = {}
    for (r, c), es in cars.items():
        for i, a in enumerate(es):
            for b in es[i + 1:]:
                if a[1] == b[1]:
                    continue
                pair, front, first_two = (frozenset((a[1], b[1])), {a[4], b[4]} == {"1", "2"},
                                          {a[3], b[3]} == {"1", "2"})
                for key, ok in (("most-races-as-team-mates", True),
                                ("most-one-two-finishes-as-team-mates", first_two),
                                ("most-front-rows-as-team-mates", front),
                                ("most-one-two-finishes-from-the-front-row-as-team-mates",
                                 front and first_two)):
                    if ok:
                        together.setdefault(key, {}).setdefault(pair, {})[r] = c

    def at_teams(races):
        # {race: constructor} -> 'Brabham 1981 and McLaren 1984-1985'.
        spans = {}
        for r in sorted(races, key=order.index):
            spans.setdefault(races[r], []).append(year[r])
        return " and ".join(f"{team[c]} {ys[0]}" + ("" if ys[0] == ys[-1] else f"-{ys[-1]}")
                            for c, ys in spans.items())
    for key, pairs in together.items():
        R[key] = [(pair, len(races), at_teams(races)) for pair, races in pairs.items()]
    return R


def texts_by_race(entries):
    """{race id: [position_text]}, for every race with an entry."""
    out = {}
    for e in entries:
        out.setdefault(e[0], []).append(e[3])
    return out


@section('THE RANKED LIST BEHIND EACH RECORD, RECOUNTED FROM THE RACE RECORDS')
def record_rankings_are_recounted():
    # PD-61. A record's page lists its first ten places, and build.py reads
    # them off the rows it reads the record off - so a wrong rule would give
    # a list that agrees with a wrong record. Every list is recounted here,
    # place by place, and compared whole: whose it is, the figure, the rank,
    # and every word of the note, a place with none included.
    records = {r["key"]: r for r in con.execute("SELECT * FROM records")}
    lists = {}
    for p in con.execute("SELECT * FROM record_rankings ORDER BY record_key, place"):
        lists.setdefault(p["record_key"], []).append(p)
    none = sorted(set(records) - set(lists))
    check("every record has a ranked list behind it", bool(records) and not none,
          f"{len(lists)} of {len(records)}" + (f"; none for {', '.join(none[:5])}" if none else ""))
    gaps = [k for k, ps in lists.items() if [p["place"] for p in ps] != list(range(1, len(ps) + 1))]
    check("each list's places run 1, 2, 3 with none missing", not gaps, ", ".join(gaps[:5]))

    # The front of the list is the record: its figure, and its holders in full.
    names = {t: {str(i): n for i, n in con.execute(f"SELECT id, {col} FROM {t}")}
             for t, col in (("drivers", "full_name"), ("constructors", "name"),
                            ("circuits", "name"), ("races", "year || ' ' || name_used"))}
    apart, misnamed = [], []
    for k, ps in lists.items():
        r = records[k]
        first = [p for p in ps if p["position"] in (1, None)]
        holders = {h for p in first for h in (p["holder"].split(" and ") if k.endswith("team-mates")
                                              else [p["holder"]])}
        figure = {p["value_num"] for p in first}
        if holders != set(r["holder"].split(", ")) or (
                figure != {r["value_num"]} if first[0]["position"] else
                len(ps) != r["value_num"]):
            apart.append(k)
        misnamed += [f"{k} {p['place']}" for p in ps if p["holder_id"] is not None
                     and names[r["holder_table"]].get(p["holder_id"]) != p["holder"]]
    check("the first place of each list is the record: its figure and every holder",
          not apart, ", ".join(apart[:5]))
    check("every place names the holder its holder_id is the row of", not misnamed,
          ", ".join(misnamed[:5]))

    # What a place shows is its comparable figure: '25.801', '22nd', '47.06%',
    # and an age or a span in years and days to within the leap days, which
    # put a count of whole years as much as two days off.
    def shown(p):
        spell = re.fullmatch(r"(\d+) years?, (\d+) days?", p["value"])
        if spell:
            return abs(int(spell[1]) * 365.25 + int(spell[2]) - p["value_num"]) < 2
        lead = re.match(r"[\d,]+(?:\.\d+)?", p["value"])
        return lead is not None and abs(float(lead[0].replace(",", "")) - p["value_num"]) < 0.006
    unlike = [f"{k} {p['place']}: {p['value']}" for k, ps in lists.items() for p in ps
              if p["position"] is not None and not shown(p)]
    check("every place shows the figure it is ranked on", not unlike, "; ".join(unlike[:5]))

    recounted = _record_recounts()
    missed = sorted(set(records) ^ set(recounted))
    check("every record's list is recounted, and nothing else is", not missed,
          ", ".join(missed[:5]))

    def agrees(key):
        found, ps = recounted.get(key, []), lists.get(key, [])
        low = key.startswith(("fewest-", "closest-", "youngest-"))
        # Ten places and all level with the tenth, unless that is past twenty
        # and there is something ahead of the tie to leave.
        figures = sorted((round(f, 3) for _, f, _ in found if f is not None), reverse=not low)
        keep = figures[:10] and [f for f in figures
                                 if (f <= figures[:10][-1] if low else f >= figures[:10][-1])]
        if len(keep) > 20:
            keep = [f for f in keep if f != keep[-1]] or keep
        want = [(h, None if f is None else round(f, 3), said) for h, f, said in found
                if f is None or round(f, 3) in set(keep)]
        ids = {n: i for i, n in names["drivers"].items()}
        for p in ps:
            who = p["holder_id"] or frozenset(ids.get(n) for n in p["holder"].split(" and "))
            figure = None if p["value_num"] is None else round(p["value_num"], 3)
            rank = None if figure is None else 1 + sum(
                f < figure if low else f > figure for f in figures)
            if (who, figure, p["note"]) not in want or p["position"] != rank:
                return f"{key} {p['place']}: {p['holder']} {p['value']} ({p['note']})"
            want.remove((who, figure, p["note"]))
        return f"{key}: {len(want)} not listed" if want or not ps else None

    families = {}
    for k, r in records.items():
        families.setdefault(r["family"], []).append(k)
    for family, keys in families.items():
        wrong = [w for w in map(agrees, keys) if w]
        check(f"the {len(keys)} ranked lists under {family} are the race records'",
              not wrong, "; ".join(wrong[:3]))


@section('RECORDS ARE WHAT THE FINISHED DATABASE DERIVES')
def records_are_current():
    # CR-109. Stage 31 derives the records part-way through the build, so a
    # later stage that changes a row they read leaves them stale. The two
    # sections above recount the figures and the lists, but look only for a
    # phrase in the `detail` of a few records: while #1170 was in review,
    # the age records still counted drivers with no birth date held after
    # stage 36 had filled every one, and the build was green. So build.py's
    # own derivation is run again here, over the finished database, and every
    # column it gives is compared with the stored row. The same route on
    # purpose: a wrong rule agrees with itself here, and is for the two
    # sections above to catch.
    import build
    cur = con.cursor()
    cur.row_factory = None      # the plain tuples the build derives from
    derived = {r["key"]: r for r in build.derive_records(cur)}
    stored = {r["key"]: r for r in con.execute("SELECT * FROM records")}
    apart = sorted(set(stored) ^ set(derived))
    check("the records stored are the records the finished database derives",
          bool(derived) and not apart, ", ".join(apart[:5]) or f"{len(derived)}")

    both = [k for k in derived if k in stored]

    def differ(was, now):
        # A `detail` runs to several sentences, so it is shown from just
        # before the first character that differs.
        if isinstance(was, str) and isinstance(now, str):
            at = max(0, len(os.path.commonprefix([was, now])) - 40)
            was, now = was[at:at + 120], now[at:at + 120]
        return f"stored {was!r}, derived {now!r}"

    stale = [f"{k}.{c}: {differ(stored[k][c], v)}"
             for k in both for c, v in derived[k].items()
             if c != "ranking" and stored[k][c] != v]
    check("every record's holder, value and detail are what the finished database derives",
          not stale, "; ".join(stale[:3]))

    lists = {}
    for p in con.execute("SELECT * FROM record_rankings ORDER BY record_key, place"):
        lists.setdefault(p["record_key"], []).append(p)
    moved = []
    for k in both:
        now, then = derived[k]["ranking"], lists.get(k, [])
        if len(now) != len(then):
            moved.append(f"{k}: {len(then)} places stored, {len(now)} derived")
        moved += [f"{k} {i}.{c}: {differ(s[c], v)}"
                  for i, (s, d) in enumerate(zip(then, now), 1)
                  for c, v in d.items() if s[c] != v]
    check("every place in a record's ranked list is what the finished database derives",
          not moved, "; ".join(moved[:3]))


@section('CALENDAR')
def calendar():
    # The year comes from the data; the shape of the season - 23 rounds, six
    # sprints - stays written out, because that is the fact being checked and
    # a new season has to be read off a source and re-typed, not inherited.
    CURRENT = season_in_progress()
    w26 = winners_in(CURRENT)
    rounds = [r[0] for r in con.execute(
        "SELECT round FROM races WHERE year=? ORDER BY round", (CURRENT,))]
    check(f"{CURRENT} calendar rounds are 1..23", rounds == list(range(1, 24)))
    sprints = con.execute(
        "SELECT COUNT(*) FROM races WHERE year=? AND sprint=1",
        (CURRENT,)).fetchone()[0]
    check(f"{CURRENT} has six sprint events", sprints == 6, f"got {sprints}")
    completed = con.execute("""SELECT COUNT(*) FROM races
        WHERE year=? AND status='completed'""", (CURRENT,)).fetchone()[0]
    check(f"completed {CURRENT} rounds match the recorded results",
          completed == sum(w26.values()),
          f"completed {completed}, results {sum(w26.values())}")

    for y in recent_seasons():
        cw = con.execute("SELECT drivers_champion, champion_wins FROM seasons WHERE year=?",
                         (y,)).fetchone()
        if cw["drivers_champion"] and cw["champion_wins"] is not None:
            actual = con.execute("""SELECT COUNT(*) FROM race_entries e
                JOIN races r ON r.id=e.race_id
                WHERE r.year=? AND e.driver_id=? AND e.finish_position=1""",
                (y, cw["drivers_champion"])).fetchone()[0]
            check(f"{y} champion_wins matches the race records",
                  cw["champion_wins"] == actual, f"stored {cw['champion_wins']}, counted {actual}")
    nocirc = con.execute(
        "SELECT COUNT(*) FROM races WHERE year=? AND circuit_id IS NULL",
        (CURRENT,)).fetchone()[0]
    check(f"every {CURRENT} round maps to a circuit", nocirc == 0, f"{nocirc} unmapped")

    # A race that has been run happened on a day, and until v2.18 this
    # database could not say which for 1,149 of them: F1DB publishes a date
    # for every race back to 1950-05-13, but it lives in the round's own
    # race.yml and the results loader only ever read race-results.yml beside
    # it. Every race page showed "Dates -" and the SportsEvent JSON-LD could
    # not emit startDate, which is the one field a search engine most wants
    # from an event.
    #
    # Checked against having a WINNER rather than status='completed',
    # because that is the same definition the fastest-lap check above uses
    # and it cannot be satisfied by a status field alone.
    undated = con.execute("""SELECT COUNT(*) FROM races r
        WHERE r.date_iso IS NULL
          AND EXISTS (SELECT 1 FROM race_entries e
                      WHERE e.race_id = r.id AND e.finish_position = 1)""").fetchone()[0]
    check("every completed race has a date", undated == 0,
          f"{undated} completed races carry none")

    # date_iso is set for every race, run or not: F1DB's day where F1DB holds
    # the round, the announced weekend's last day where it does not yet. A
    # scheduled race is exactly where a search engine wants a startDate.
    noiso = con.execute(
        "SELECT COUNT(*) FROM races WHERE date_iso IS NULL").fetchone()[0]
    check("every race has an ISO date", noiso == 0, f"{noiso} carry none")

    # The shape alone let a day that is not one through: 2019-02-30 matches
    # the pattern, and tests/test_verify_checks.py found it passing (CR-03).
    # SQLite's date() rolls an impossible day over to a real one, so a value
    # that does not survive it unchanged is not a day.
    badiso = con.execute("""SELECT COUNT(*) FROM races
        WHERE date_iso IS NOT NULL
          AND (date_iso NOT GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'
               OR date(date_iso) IS NOT date_iso)""").fetchone()[0]
    check("every ISO race date is a well-formed day", badiso == 0,
          f"{badiso} malformed")

    # Whether F1DB's calendar lists a round (SD-37) is the half of the
    # late-results rule that refresh_health.py reads from the harvest and the
    # site reads from races.on_f1db_calendar, so it is recomputed from the
    # harvest here and compared row for row. A column drifted from
    # harvest/race_dates.txt would tell a reader that a cancelled round was
    # late, or say nothing about a late one.
    _calendar = {(int(h["year"]), h["date"])
                 for h in harvest_module().load_race_dates()}
    _held = {year for year, _ in _calendar}
    _listed = []
    for year, rnd, day, got in con.execute(
            "SELECT year, round, date_iso, on_f1db_calendar FROM races "
            "ORDER BY year, round"):
        want = int((year, day) in _calendar) if year in _held else None
        if got != want:
            _listed.append(f"{year} r{rnd}: {got}, the harvest says {want}")
    check("every race says whether F1DB's calendar lists it, as the harvest does",
          not _listed, "; ".join(_listed[:4]))

    # The weekend (DA-15). date_from and date_to were one display string,
    # `dates`, that held an ISO day on 98% of rows and a range on the rest,
    # and no check could read the range - which is how Las Vegas 2026 stood
    # with a race day outside its own weekend and nothing said why. Now both
    # ends are days, so they are held to each other and to the race.
    half = con.execute("""SELECT COUNT(*) FROM races
        WHERE (date_from IS NULL) <> (date_to IS NULL)""").fetchone()[0]
    check("a weekend has both ends or neither", half == 0, f"{half} have one")
    badend = con.execute("""SELECT COUNT(*) FROM races
        WHERE date_from IS NOT NULL
          AND (date_from NOT GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'
               OR date_to NOT GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'
               OR date(date_from) IS NOT date_from
               OR date(date_to) IS NOT date_to)""").fetchone()[0]
    check("every weekend's ends are real days", badend == 0, f"{badend} are not")
    # A weekend runs forwards and is a weekend: Friday to Sunday is two days
    # on, and a Thursday start - Monaco's, until 2022 - is three.
    long_ = [f"{r[0]} r{r[1]}: {r[2]} to {r[3]}" for r in con.execute("""
        SELECT year, round, date_from, date_to FROM races
        WHERE date_from IS NOT NULL
          AND NOT julianday(date_to) - julianday(date_from) BETWEEN 0 AND 3
        ORDER BY year, round""")]
    check("every weekend runs forwards over four days at most", not long_,
          "; ".join(long_[:4]))
    unstated = con.execute("""SELECT COUNT(*) FROM races
        WHERE status = 'scheduled' AND date_from IS NULL""").fetchone()[0]
    check("every race still to come states its weekend", unstated == 0,
          f"{unstated} do not")
    # The race is the weekend's last day. A round with a timetable is held to
    # its sessions below instead, because there the two can rightly differ:
    # the timetable proves date_to is the local day and date_iso the UTC one.
    # Without one, the day after is allowed only at a circuit declared in
    # data/current.py RACE_DAY_AFTER_WEEKEND, whose race runs past midnight
    # UTC - F1DB lists a season before its timetable can be held, and its day
    # for Las Vegas is the Sunday.
    from data import current as _N
    after = sorted(_N.RACE_DAY_AFTER_WEEKEND)
    unknown = [c for c in after if con.execute(
        "SELECT 1 FROM circuits WHERE id = ?", (c,)).fetchone() is None]
    check("every circuit whose race day may follow its weekend is in the register",
          not unknown, ", ".join(unknown))
    # Built only when something is declared, and never NULL: `x IN (NULL)`
    # and `NULL IN (...)` are NULL, and NOT (NULL AND TRUE) would drop the
    # very row this refuses - an empty declaration or a race with no circuit
    # would admit the day after at any circuit (review of #737).
    exempt = ("AND NOT (r.circuit_id IS NOT NULL AND r.circuit_id IN ("
              + ", ".join("?" * len(after))
              + ") AND r.date_iso IS date(r.date_to, '+1 day'))") if after else ""
    outside = [f"{r[0]} r{r[1]}: {r[2]}, weekend ends {r[3]}" for r in con.execute(f"""
        SELECT r.year, r.round, r.date_iso, r.date_to FROM races r
        WHERE r.date_to IS NOT NULL AND r.date_iso IS NOT r.date_to
          {exempt}
          AND NOT EXISTS (SELECT 1 FROM sessions s
                          WHERE s.race_id = r.id AND s.kind = 'race')
        ORDER BY r.year, r.round""", after)]
    check("the race day is the last day of its weekend, or the next at a declared circuit",
          not outside, "; ".join(outside[:4]))

    # `note` is the standfirst of a race's page and part of its meta
    # description (CD-03), which is the job drivers.notes does on a driver's,
    # so it is held to the driver's rule: a figure the page derives - its
    # entry count, the classified count beside it, the count on every section
    # heading - belongs to the strip of tiles under the lede, where it is
    # recomputed from the records every build and cannot go stale. Amon's note
    # said 96 starts beside a strip that counted 108 (CD-21, CD-23), and
    # nothing applied that rule to the largest page type until now (AF-63).
    # The reading is figure() in tools/lede_figures.py, the same one the
    # driver check calls, proved by tests/test_lede_figures.py on both of CI's
    # interpreters; the subset-figure machinery beside it totals a career and
    # has no subset to count here. It is a driver's vocabulary applied to race
    # prose, so it is the conservative way round, and wider than a race page's
    # own figures on two axes: "races" is one of its nouns, so "one of three
    # races held at Sebring" is caught; and it allows two words between the
    # number and the noun, which on a driver note always describes the driver
    # and on a race note need not - "six drivers scored points" is caught as
    # "six drivers scored points". Both fail loudly at build time and both
    # cost a rewording, which is the right way for this to be wrong.
    _rfigure = _lede_figures().figure
    _rtyped = [f"{r[1]} r{r[2]} ({_f})" for r in con.execute(
        "SELECT id, year, round, note FROM races WHERE note IS NOT NULL ORDER BY id")
        if (_f := _rfigure(r[3]))]
    check("no race note states a figure the page derives",
          not _rtyped, "; ".join(_rtyped[:6]))


@section('ENTRIES')
def entries():
    # Same rule as CALENDAR: the year is read, 22 seats and 11 teams are not.
    CURRENT = season_in_progress()
    n = con.execute("""SELECT COUNT(*) FROM season_entries WHERE year=?
        AND role='race'""", (CURRENT,)).fetchone()[0]
    check(f"{CURRENT} has 22 race seats", n == 22, f"got {n}")
    teams = con.execute("""SELECT COUNT(DISTINCT constructor_id) FROM season_entries
        WHERE year=? AND role='race'""", (CURRENT,)).fetchone()[0]
    check(f"{CURRENT} has 11 teams", teams == 11, f"got {teams}")
    percar = con.execute("""SELECT constructor_id, COUNT(*) n FROM season_entries
        WHERE year=? AND role='race' GROUP BY constructor_id HAVING n != 2""",
        (CURRENT,)).fetchall()
    check(f"every {CURRENT} team has exactly two race drivers", not percar,
          "; ".join(r["constructor_id"] for r in percar))
    dupnum = con.execute("""SELECT car_number, COUNT(*) n FROM season_entries
        WHERE year=? AND role='race' GROUP BY car_number HAVING n>1""",
        (CURRENT,)).fetchall()
    check(f"{CURRENT} car numbers are unique", not dupnum)
    missing = con.execute("""SELECT entity FROM standings WHERE year=?1
        AND table_type='drivers' AND driver_id NOT IN
        (SELECT driver_id FROM season_entries WHERE year=?1)""",
        (CURRENT,)).fetchall()
    check(f"every {CURRENT} driver in the standings has an entry", not missing,
          "; ".join(r[0] for r in missing))
    # A substitute's row is typed in from a result, and no other check reads
    # it: car_number is compared only with a permanent number, which a
    # substitute need not have. So its team and number are held to the race
    # records and the practice sheets, and its car to the team's race seats.
    loose = con.execute("""SELECT e.driver_id FROM season_entries e
        WHERE e.year=?1 AND e.role='substitute' AND NOT (
          EXISTS (SELECT 1 FROM race_entries x JOIN races r ON r.id=x.race_id
                   WHERE r.year=e.year AND x.driver_id=e.driver_id
                     AND x.constructor_id=e.constructor_id)
          AND EXISTS (SELECT 1 FROM practice p JOIN races r ON r.id=p.race_id
                       WHERE r.year=e.year AND p.driver_id=e.driver_id
                         AND p.constructor_id=e.constructor_id
                         AND p.driver_number=e.car_number)
          AND EXISTS (SELECT 1 FROM season_entries s
                       WHERE s.year=e.year AND s.role='race'
                         AND s.constructor_id=e.constructor_id AND s.car=e.car))
        """, (CURRENT,)).fetchall()
    check(f"every {CURRENT} substitute raced for its team, in its number and car",
          not loose, "; ".join(r[0] for r in loose))
    # And keeps its source's tier: a substitute is typed from F1DB, not read
    # off formula1.com's list, so it is `reference` (ENTRY_CONFIDENCE in
    # data/current.py), never the list's `verified`.
    overtier = [r[0] for r in con.execute("""SELECT driver_id FROM season_entries
        WHERE year=? AND role='substitute' AND confidence != 'reference'""",
        (CURRENT,))]
    check(f"every {CURRENT} substitute carries its source's tier, reference",
          not overtier, ", ".join(overtier))

    # PM-10. Every season before this one is F1DB's entry lists, read here
    # from the harvest file and compared whole. It goes through the same
    # loader and driver map as build.py, so it guards the build's handling of
    # the lines and not the harvest itself; the race records below are the
    # check from outside:
    # each driver line that entered a round is one row, under its own block
    # and with its own rounds, and nothing else is a row. A line dropped,
    # doubled, moved to another entrant or given another round fails it.
    _HV = harvest_module()
    _dmap, _ = _HV.resolve_f1db_drivers(
        dict(con.execute("SELECT id, full_name FROM drivers")))
    _want = Counter(
        (_y, _e, _c, _m, _dmap.get(_d), frozenset(_rounds))
        for _y, _e, _c, _m, _d, _rounds, _t in _HV.load_entrant_drivers()
        if _y < CURRENT and _rounds)
    _got = Counter(
        (r[0], r[1], r[2], r[3], r[4], frozenset(_HV.parse_rounds(r[5])))
        for r in con.execute("""SELECT e.year, s.entrant_id, s.f1db_constructor_id,
                s.engine_manufacturer_id, e.driver_id, e.rounds
            FROM season_entries e LEFT JOIN season_entrants s
              ON s.id = e.season_entrant_id AND s.year = e.year
            WHERE e.year < ?""", (CURRENT,)))
    _off = [f"{k[0]} {k[1]} {k[4]}: F1DB {_want[k]}, stored {_got[k]}"
            for k in sorted(set(_want) | set(_got), key=str)
            if _want[k] != _got[k]]
    check(f"every season before {CURRENT} holds F1DB's entry lists, line for line",
          bool(_want) and not _off,
          f"{len(_off)} differ, e.g. " + "; ".join(_off[:4]) if _off else
          "no line to compare")
    # The columns those lists do not give per driver stay NULL, and the row
    # takes its block's constructor and F1DB's source and tier.
    _spread = [f"{r[0]} {r[1]}" for r in con.execute("""
        SELECT e.year, e.driver_id FROM season_entries e
          JOIN season_entrants s ON s.id = e.season_entrant_id
         WHERE e.year < ? AND (e.car IS NOT NULL OR e.power_unit IS NOT NULL
               OR e.car_number IS NOT NULL OR e.role IS NOT NULL
               OR e.constructor_id IS NOT s.constructor_id
               OR e.source IS NOT s.source OR e.confidence IS NOT s.confidence)""",
        (CURRENT,))]
    check(f"every entry before {CURRENT} carries only what F1DB's lists give",
          not _spread, f"{len(_spread)} rows, e.g. " + "; ".join(_spread[:4]))
    # And the constraining check, against a table built by another route: the
    # race records. Every race entry before this season is a driver the entry
    # list names for that round, for that constructor where both name one,
    # and every round a list names is a round the season ran.
    _cover, _rounds_of = {}, {}
    for _y, _r in con.execute("SELECT year, round FROM races WHERE year < ?", (CURRENT,)):
        _rounds_of.setdefault(_y, set()).add(_r)
    _beyond = []
    for _y, _d, _c, _rs in con.execute("""SELECT year, driver_id, constructor_id,
            rounds FROM season_entries WHERE year < ?""", (CURRENT,)):
        for _r in _HV.parse_rounds(_rs):
            _cover.setdefault((_y, _r, _d), set()).add(_c)
            if _r not in _rounds_of.get(_y, ()):
                _beyond.append(f"{_y} r{_r} {_d}")
    _uncovered = [f"{_y} r{_r} {_d}" for _y, _r, _d, _c in con.execute("""
        SELECT r.year, r.round, x.driver_id, x.constructor_id
          FROM race_entries x JOIN races r ON r.id = x.race_id
         WHERE r.year < ?""", (CURRENT,))
        if (_y, _r, _d) not in _cover
        or (_c is not None and _c not in _cover[(_y, _r, _d)])]
    check(f"every race entry before {CURRENT} is on that season's entry list",
          not _uncovered, f"{len(_uncovered)}, e.g. " + "; ".join(_uncovered[:4]))
    check(f"every round an entry list before {CURRENT} names was run",
          not _beyond, "; ".join(_beyond[:4]))
    # And the block, which the constructor alone does not fix: a customer
    # Cooper or a privateer Ferrari is one of several blocks of the same
    # constructor that season, some on another engine. The chassis a race
    # entry carries has to be in the chassis list of a block that names the
    # driver for that round. An entry with no chassis says nothing here, and
    # two sibling blocks that share a chassis - one design on two engines -
    # are not told apart by it.
    _block_chassis = {}
    for _y, _d, _rs, _ch in con.execute("""SELECT e.year, e.driver_id, e.rounds,
            s.chassis_ids FROM season_entries e
            JOIN season_entrants s ON s.id = e.season_entrant_id
           WHERE e.year < ?""", (CURRENT,)):
        for _r in _HV.parse_rounds(_rs):
            _block_chassis.setdefault((_y, _r, _d), set()).update(
                (_ch or "").split("+"))
    _offblock = [f"{_y} r{_r} {_d} in {_ch}" for _y, _r, _d, _ch in con.execute("""
        SELECT r.year, r.round, x.driver_id, x.chassis_id
          FROM race_entries x JOIN races r ON r.id = x.race_id
         WHERE r.year < ? AND x.chassis_id IS NOT NULL""", (CURRENT,))
        if _ch not in _block_chassis.get((_y, _r, _d), ())]
    check(f"every race entry's chassis before {CURRENT} is its entry-list block's",
          not _offblock, f"{len(_offblock)}, e.g. " + "; ".join(_offblock[:4]))


@section('DRIVERS WHO ARE RELATED')
def driver_relations():
    # PD-46. The harvest is read again here and joined on the stored f1db_id.
    HV = harvest_module()
    stated = [tuple(r) for r in HV.load_f1db_driver_relations()]
    ours, racing, born = {}, set(), {}
    for r in con.execute("SELECT id, f1db_id, status, born FROM drivers"):
        born[r["id"]] = r["born"]
        if r["f1db_id"]:
            ours[r["f1db_id"]] = r["id"]
        if r["status"] == "active":
            racing.add(r["id"])
    want = {(ours[a], ours[b], t) for a, b, t in stated if a in ours and b in ours}
    held = {tuple(r) for r in con.execute(
        "SELECT driver_id, related_driver_id, relation FROM driver_relations")}
    check("every relation F1DB states between two drivers of the register is held, "
          "and no other", bool(held) and held == want,
          "; ".join(" ".join(r) for r in sorted(held ^ want)[:4]) or f"{len(held)} rows")

    # A relation may be left out only for a driver the register has no reason
    # to hold. Two related drivers folded into one entry - Nelson Piquet Jr
    # once had his father's 23 wins that way - leave the other F1DB id with
    # no row, and without this the relation that says they are two people
    # would be left out in silence.
    raced = {r[4] for r in HV.load_entrant_drivers() if r[5]}
    lost = sorted({d for r in stated for d in r[:2]} & raced - set(ours))
    check("every related driver who entered a championship race has an entry of "
          "their own", bool(stated) and not lost, ", ".join(lost[:6]))

    # Which way round a relation reads. Fifteen years a generation is a limit
    # on what is possible, not a finding about anyone.
    apart = {"PARENT": 15, "GRANDPARENT": 30, "CHILD": -15, "GRANDCHILD": -30}
    bad, read = [], 0
    for d, other, t in sorted(held):
        if t not in apart or not (born.get(d) and born.get(other)):
            continue
        read += 1
        years = int(born[d][:4]) - int(born[other][:4])
        if (years < apart[t]) if apart[t] > 0 else (years > apart[t]):
            bad.append(f"{other} (b. {born[other]}) as {t} of {d} (b. {born[d]})")
    check("every parent and grandparent was born a generation or two before",
          read > 0 and not bad, "; ".join(bad[:4]) or f"{read} rows")

    # The two sides of a relation. F1DB states each on its own driver's entry,
    # so one can be missing or say something else. A type with no other side
    # in F1DB's vocabulary (RELATION_INVERSES) is not asked for one. The next
    # release can add a driver still racing with one side unwritten, or write
    # a side declared missing, and neither is to stop a refresh (CR-69): those
    # two warn. Two sides that contradict each other fail whoever they are, and
    # so does a side unwritten between two drivers no longer racing, until
    # ONE_SIDED_RELATIONS names it.
    declared = {(ours.get(a), ours.get(b), t) for a, b, t in HV.ONE_SIDED_RELATIONS}
    alone = {(d, o, t) for d, o, t in held if HV.RELATION_INVERSES.get(t)
             and (o, d, HV.RELATION_INVERSES[t]) not in held}
    named = {(d, o) for d, o, _t in held}
    new = {r for r in alone - declared if racing & set(r[:2]) and (r[1], r[0]) not in named}
    check("every relation is stated from both sides, or the missing side is declared",
          bool(held) and not alone - declared - new,
          "; ".join(" ".join(r) for r in sorted(alone - declared - new)[:4]))
    warn("no relation of a driver still racing waits for its other side", not new,
         "; ".join(" ".join(r) for r in sorted(new)[:4])
         + " - ONE_SIDED_RELATIONS in data/harvest.py")
    warn("every side declared missing is still missing", not declared - alone,
         "; ".join(" ".join(str(v) for v in r) for r in sorted(declared - alone, key=str)[:4])
         + " - ONE_SIDED_RELATIONS in data/harvest.py")


@section('TIMELINE SANITY')
def timeline_sanity():
    bad = con.execute("""SELECT full_name, born, died FROM drivers
        WHERE born IS NOT NULL AND died IS NOT NULL AND died < born""").fetchall()
    check("nobody died before they were born", not bad)
    # A driver keyed to F1DB has F1DB's dates wherever F1DB states one, read
    # here from the harvest file rather than from build.py's stage 30b, which
    # fills a missing date and refuses a different one (PM-73).
    f1db = {r[0]: r for r in harvest_module().load_f1db_drivers()}
    bad = []
    for r in con.execute("SELECT id, f1db_id, born, died FROM drivers "
                         "WHERE f1db_id IS NOT NULL"):
        meta = f1db.get(r["f1db_id"])
        for col, i in (("born", 4), ("died", 5)):
            if meta is not None and meta[i] and r[col] != meta[i]:
                bad.append(f"{r['id']} {col} {r[col] or 'none'}, F1DB {meta[i]}")
    check("every driver keyed to F1DB has the dates of birth and death F1DB "
          "gives", not bad, f"{len(bad)}: " + "; ".join(bad[:5]) if bad else "")
    bad = con.execute("""SELECT id FROM drivers WHERE died IS NOT NULL
        AND (status IS NULL OR status != 'deceased')""").fetchall()
    check("every driver with a date of death is deceased", not bad,
          ", ".join(r["id"] for r in bad))
    bad = con.execute("""SELECT full_name, first_season, last_season FROM drivers
        WHERE last_season IS NOT NULL AND first_season IS NOT NULL
        AND last_season < first_season""").fetchall()
    check("driver careers run forwards", not bad,
          "; ".join(r["full_name"] for r in bad))
    bad = con.execute("""SELECT name, first_entry, last_entry FROM constructors
        WHERE last_entry IS NOT NULL AND last_entry < first_entry""").fetchall()
    check("constructor entries run forwards", not bad,
          "; ".join(r["name"] for r in bad))
    bad = con.execute("""SELECT name, first_gp, last_gp FROM circuits
        WHERE last_gp IS NOT NULL AND last_gp < first_gp""").fetchall()
    check("circuit usage runs forwards", not bad, "; ".join(r["name"] for r in bad))
    bad = con.execute("""SELECT full_name, born, first_season FROM drivers
        WHERE born IS NOT NULL AND first_season IS NOT NULL
        AND CAST(substr(born,1,4) AS INTEGER) + 16 > first_season""").fetchall()
    check("nobody started before turning 16", not bad,
          "; ".join(f"{r['full_name']} b.{r['born']} debut {r['first_season']}" for r in bad))
    bad = con.execute("""SELECT id, from_year, to_year FROM constructor_lineage
        WHERE to_year IS NOT NULL AND to_year < from_year""").fetchall()
    check("lineage periods run forwards", not bad)


@section('LINEAGE: A RACE ENTRY IN EXACTLY ONE PERIOD')
def lineage_periods():
    # constructors.lineage_chain is one value per NAME, and names are reused:
    # counted through it, Renault's 1977-85 entries sat in the Enstone chain,
    # which was Toleman then, and Mercedes 1954-55 and Honda 1964-68 in
    # Brackley's, which began with Tyrrell in 1970 (DA-02). The period is the
    # link - constructor_id and a span of years - and these hold it both ways.
    #
    # Every race entry under a constructor that any period names lies inside
    # exactly one of that constructor's periods: none drops the entry from
    # its chain, two count it twice.
    bad = con.execute("""
        SELECT e.constructor_id, r.year, COUNT(l.id) AS hits
          FROM race_entries e JOIN races r ON r.id = e.race_id
          LEFT JOIN constructor_lineage l
            ON l.constructor_id = e.constructor_id
           AND r.year >= l.from_year AND r.year <= COALESCE(l.to_year, r.year)
         WHERE e.constructor_id IN (SELECT constructor_id FROM constructor_lineage)
         GROUP BY e.id HAVING COUNT(l.id) != 1""").fetchall()
    spans = {}
    for r in bad:
        k = (r["constructor_id"], "no period" if r["hits"] == 0 else f"{r['hits']} periods")
        spans.setdefault(k, []).append(r["year"])
    check("every race entry under a chained constructor lies in exactly one of its "
          "lineage periods", not bad,
          f"{len(bad)} entries: " + "; ".join(
              f"{c} {min(y)}-{max(y)} ({len(y)}, {why})"
              for (c, why), y in sorted(spans.items())))
    # And the other way: every period holds at least one race entry of its
    # constructor, so a constructor_id pointing at the wrong team of the same
    # name - Team Lotus 2011 at the `lotus` of 1958-94 - fails rather than
    # quietly covering nothing. A constructor with no race entry at all (Rob
    # Walker, an entrant of other makers' cars) has nothing to place.
    bad = con.execute("""
        SELECT l.chain_id, l.entity_name, l.constructor_id, l.from_year, l.to_year
          FROM constructor_lineage l
         WHERE EXISTS (SELECT 1 FROM race_entries e WHERE e.constructor_id = l.constructor_id)
           AND NOT EXISTS (
               SELECT 1 FROM race_entries e JOIN races r ON r.id = e.race_id
                WHERE e.constructor_id = l.constructor_id
                  AND r.year >= l.from_year
                  AND r.year <= COALESCE(l.to_year, r.year))""").fetchall()
    check("every lineage period holds a race entry of its constructor", not bad,
          "; ".join(f"{r['chain_id']} {r['entity_name']} {r['from_year']}-"
                    f"{r['to_year'] or ''} as {r['constructor_id']}" for r in bad))
    # "At least one" lets a period be drawn too wide: Renault's at Enstone
    # moved back to 1995 still held its entries of 2002-11 (DA-34). So its
    # years are its constructor's first and last season inside it. A period
    # that also covers seasons in other makers' cars, which its constructor id
    # does not hold, is declared with the names its team entered under, whose
    # seasons count too. An open period's end is not a year: its constructor is still racing.
    from data import teams as _TM
    raced, entered = {}, {}
    for cid, year in con.execute("""SELECT DISTINCT e.constructor_id, r.year
            FROM race_entries e JOIN races r ON r.id = e.race_id"""):
        raced.setdefault(cid, set()).add(year)
    for name, year in con.execute("SELECT DISTINCT entrant_name, year FROM season_entrants"):
        entered.setdefault(name, set()).add(year)
    undescribed = dict(_TM.LINEAGE_ENTRANTS)
    bad = []
    for r in con.execute("""
        SELECT l.chain_id, l.sequence, l.entity_name, l.constructor_id,
               l.from_year, l.to_year, c.active
          FROM constructor_lineage l JOIN constructors c ON c.id = l.constructor_id
         ORDER BY l.chain_id, l.sequence""").fetchall():
        what = f"{r['chain_id']} {r['entity_name']} {r['from_year']}-{r['to_year'] or ''}"
        if r["from_year"] is None:
            bad.append(f"{what}: no first year")
            continue
        own = {y for y in raced.get(r["constructor_id"], ())
               if r["from_year"] <= y <= (r["to_year"] or y)}
        names, _why = undescribed.pop((r["chain_id"], r["sequence"]), ((), None))
        nobody = [n for n in names if n not in entered]
        if nobody:
            bad.append(f"{what}: no season entered as {', '.join(nobody)}")
        years = own.union(*(entered.get(n, ()) for n in names))
        if not years:
            bad.append(f"{what}: no race entry, and no entrant declared")
            continue
        if names and own and (min(own), max(own)) == (min(years), max(years)):
            bad.append(f"{what}: entrants declared, and its own entries span the same years")
        if min(years) != r["from_year"]:
            bad.append(f"{what}: first raced in {min(years)}")
        if r["to_year"] is None and not r["active"]:
            bad.append(f"{what}: open, but its constructor stopped in {max(years)}")
        elif r["to_year"] is not None and max(years) != r["to_year"]:
            bad.append(f"{what}: last raced in {max(years)}")
    bad += [f"{chain} {seq}: entrants declared for no period"
            for chain, seq in sorted(undescribed)]
    check("every lineage period's years are the first and last its team raced in it",
          not bad, "; ".join(bad))
    # lineage_chain, re-derived: the chain of the latest period naming the
    # row, and NULL only where none does.
    bad = con.execute("""
        SELECT c.id, c.lineage_chain,
               (SELECT l.chain_id FROM constructor_lineage l
                 WHERE l.constructor_id = c.id
                 ORDER BY l.from_year DESC, l.sequence DESC, l.id DESC LIMIT 1) AS derived
          FROM constructors c""").fetchall()
    bad = [r for r in bad if r["lineage_chain"] != r["derived"]]
    check("constructors.lineage_chain is the chain of its latest lineage period", not bad,
          "; ".join(f"{r['id']}: {r['lineage_chain']} not {r['derived']}" for r in bad))
    # A NULL chain means "not researched" (schema.sql), which only the gap
    # row tells a reader of the data. So the row is open while any
    # constructor has no chain, and not once every one has (DA-33).
    unchained = con.execute(
        "SELECT COUNT(*) FROM constructors WHERE lineage_chain IS NULL").fetchone()[0]
    declared = con.execute("""SELECT COUNT(*) FROM known_gaps
        WHERE key = 'constructor-lineage-not-researched' AND state = 'open'""").fetchone()[0]
    check("constructors with no lineage chain are declared an open known gap, "
          "for as long as there are any", declared == (1 if unchained else 0),
          f"{unchained} with no chain, {declared} open gap row(s)")


@section('POINTS SYSTEMS: THE FIGURES AGAINST THE PROSE')
def points_systems_figures():
    """`win_points` and `fastest_lap_points` say as numbers what `scoring` and
    `fastest_lap` say as sentences, so that a query can add a season's maximum
    up (known_gaps #12). Nothing but this section stops the two drifting: the
    season page's "who can still win" is arithmetic on these figures, and a
    reworded sentence that left them behind would publish a wrong claim about
    a live championship rather than merely look untidy."""
    rows = con.execute("""SELECT id, session, from_year, to_year, scoring, scale,
        win_points, fastest_lap, fastest_lap_points, dropped_scores
        FROM points_systems ORDER BY id""").fetchall()

    # `scale` is the rule the build reads to write 0 below the paid places
    # (DA-08), so it is held to the sentence as a whole: the same figures in
    # the same order, as many of them as the "top n" the sentence ends on,
    # opening on win_points, and never paying a place more than the one above.
    WORDS = {"three": 3, "five": 5, "six": 6, "eight": 8, "ten": 10}
    bad = []
    for r in rows:
        head = r["scoring"]
        try:
            scale = json.loads(r["scale"])
        except ValueError:
            bad.append(f"#{r['id']} scale {r['scale']!r} is not JSON")
            continue
        m = re.fullmatch(r"([\d-]+) to the top (\w+)", head)
        if not m:
            bad.append(f"#{r['id']} {r['scoring']!r} is not 'a-b-c to the top n'")
            continue
        said = [int(x) for x in m.group(1).split("-")]
        if (not isinstance(scale, list) or scale != said
                or WORDS.get(m.group(2)) != len(scale)
                or scale[0] != r["win_points"]
                or any(a < b for a, b in zip(scale, scale[1:]))):
            bad.append(f"#{r['id']} scale {r['scale']} against {r['scoring']!r}, "
                       f"win_points {r['win_points']}")
    check("scale is the scoring rule figure by figure, as long as its 'top n'",
          not bad, "; ".join(bad))

    bad = []
    for r in rows:
        head = r["scoring"]
        lead = re.match(r"\d+", head)
        said = int(lead.group()) if lead else None
        if said != r["win_points"]:
            bad.append(f"#{r['id']} {r['scoring']!r} opens on "
                       f"{said if said is not None else 'no figure'}, win_points is {r['win_points']}")
    check("win_points is the leading figure of the scoring rule it sits beside",
          not bad, "; ".join(bad))

    # The sentence opens on the figure - '1 point, shared equally if tied' -
    # or says 'No point', which is what every row without the rule says,
    # sprint rows included (DA-18). Until then those rows said the string
    # 'None' or held NULL, two spellings of one absence in one column.
    bad = []
    for r in rows:
        m = re.match(r"(\d+) points?\b", r["fastest_lap"] or "")
        said = int(m.group(1)) if m else (0 if r["fastest_lap"] == "No point" else None)
        if said != r["fastest_lap_points"]:
            bad.append(f"#{r['id']} fastest_lap={r['fastest_lap']!r} but "
                       f"fastest_lap_points={r['fastest_lap_points']}")
    check("fastest_lap_points is the figure its fastest-lap rule opens on, "
          "or 0 where it says 'No point'", not bad, "; ".join(bad))

    # The season page runs its title arithmetic only under 'Every result
    # counts' (season.js, titlePermutations), so that exact spelling is what
    # every system without dropped scores must say, and no system with them
    # may say it. The eras page's note beside the table says the dropping
    # ended with 1990, which is the line held here.
    bad = [f"#{r['id']} {r['session']} {r['from_year']}: {r['dropped_scores']!r}"
           for r in rows
           if (r["dropped_scores"] == "Every result counts")
           != (r["session"] == "sprint" or r["from_year"] >= 1991)]
    check("dropped_scores says 'Every result counts' exactly where no result was "
          "dropped - every sprint and every season from 1991", not bad, "; ".join(bad))

    bad = [f"#{r['id']} {c}" for r in rows for c in ("fastest_lap", "dropped_scores")
           if r[c] in (None, "", "None")]
    check("no points system leaves a rule blank or says 'None' for it",
          not bad, "; ".join(bad))

    bad = [f"#{r['id']}" for r in rows if r["fastest_lap_points"] not in (0, 1)]
    check("no fastest lap has ever been worth more than a point", not bad, "; ".join(bad))

    bad = [f"#{r['id']}" for r in rows
           if r["session"] == "sprint" and r["fastest_lap_points"] != 0]
    check("no sprint carries a fastest-lap point", not bad, "; ".join(bad))

    # The season page picks one system per season with ORDER BY from_year DESC
    # LIMIT 1. That is the right row only while the periods neither overlap nor
    # leave a hole, which is what these two check for every season the register
    # holds - including the seasons scheduled but not yet run.
    # The figures above are checked against the sentence beside them, which is
    # the same tuple said twice. This one is not: it asks the race records what
    # a win was actually paid, which is the only check here that could catch an
    # authored pair where both halves are wrong together. The cap is the win
    # plus the fastest lap because a winner can take both.
    #
    # 2014 is the one season over it, and deliberately: Abu Dhabi paid double
    # points that year, a one-race rule the period table has no row shape for
    # and `scoring` has never mentioned. It is declared here rather than
    # smoothed away, and it is why win_points is a maximum for a normal race
    # and not a promise about every race of the period.
    DOUBLE_POINTS = {2014: 50.0}
    over = []
    for r in con.execute("""SELECT r.year AS year, MAX(e.points) AS most
        FROM race_entries e JOIN races r ON r.id = e.race_id
        WHERE e.finish_position = 1 AND e.points IS NOT NULL
        GROUP BY r.year ORDER BY r.year"""):
        cap = con.execute("""SELECT win_points + fastest_lap_points FROM points_systems
            WHERE session = 'race' AND from_year <= ? AND (to_year IS NULL OR to_year >= ?)
            ORDER BY from_year DESC LIMIT 1""", (r["year"], r["year"])).fetchone()
        if cap is None:
            over.append(f"{r['year']}: no points system covers it")
        elif r["most"] > cap[0] and DOUBLE_POINTS.get(r["year"]) != r["most"]:
            over.append(f"{r['year']}: a winner scored {r['most']}, the system pays at most {cap[0]}")
    check("no winner scored more than the season's win and fastest-lap points, "
          "bar 2014's double-points finale", not over, "; ".join(over))
    check("2014 Abu Dhabi is still the double-points race the exception is for",
          con.execute("""SELECT MAX(e.points) FROM race_entries e JOIN races r ON r.id = e.race_id
              WHERE r.year = 2014 AND e.finish_position = 1""").fetchone()[0] == DOUBLE_POINTS[2014])

    for kind, want in (("grand prix", 1), ("sprint", None)):
        gaps = []
        for year in range(1950, last_season() + 1):
            n = sum(1 for r in rows
                    if (r["session"] == "sprint") == (kind == "sprint")
                    and r["from_year"] <= year
                    and (r["to_year"] is None or r["to_year"] >= year))
            if n > 1 or (want is not None and n != want):
                gaps.append(f"{year}: {n}")
        check(f"every season is covered by at most one {kind} points system"
              + (" and no fewer" if want else ""),
              not gaps, "; ".join(gaps))


@section('QUALIFYING FORMATS: THE PERIODS AGAINST THE SHEETS')
def qualifying_formats_periods():
    """`qualifying_formats` says how each grid was set from 1996 (WK-01), in
    periods that start at a round of a season. The periods are only useful if
    they tile - one per round, no hole, no overlap - and their two checkable
    claims are held to data read by other routes: a knockout period to the
    Q1/Q2/Q3 times F1DB's qualifying sheets carry, and the 107% column to the
    FIA-read regulation_limits rows."""
    rows = con.execute("""SELECT id, session, from_year, from_round, to_year, format,
        sessions, rule_107, note, source FROM qualifying_formats
        ORDER BY session, from_year, from_round""").fetchall()
    rounds = {(r["year"], r["round"]): r["name_used"] for r in con.execute(
        "SELECT year, round, name_used FROM races")}
    first_sprint = con.execute("SELECT MIN(year) FROM races WHERE sprint = 1").fetchone()[0]

    # Tiling: each period begins where the one before it ended, and the last
    # is still running. A period that begins after round 1 shares its first
    # season with the one before.
    bad = []
    for session, begin in (("race", 1996), ("sprint", first_sprint)):
        ps = [r for r in rows if r["session"] == session]
        if not ps or (ps[0]["from_year"], ps[0]["from_round"]) != (begin, 1):
            bad.append(f"{session} does not open at {begin} round 1")
        for a, b in zip(ps, ps[1:]):
            want = a["to_year"] if b["from_round"] > 1 else (a["to_year"] or 0) + 1
            if a["to_year"] is None or b["from_year"] != want:
                bad.append(f"#{a['id']} to {a['to_year']} then #{b['id']} "
                           f"from {b['from_year']} r{b['from_round']}")
        if ps and ps[-1]["to_year"] is not None:
            bad.append(f"{session}'s last period ends in {ps[-1]['to_year']}")
    check("the qualifying periods tile each session with no hole or overlap, "
          "the race from 1996 and the sprint from its first season", not bad, "; ".join(bad))

    # A period that starts mid-season names the event it started at.
    bad = [f"#{r['id']} {r['from_year']} r{r['from_round']}" for r in rows
           if r["from_round"] > 1 and (rounds.get((r["from_year"], r["from_round"])) is None
                                       or rounds[(r["from_year"], r["from_round"])] not in r["note"])]
    check("a qualifying period starting mid-season names the Grand Prix at that round",
          not bad, "; ".join(bad))

    def period(year, rnd, session="race"):
        hit = None
        for r in rows:
            if r["session"] == session and (r["from_year"], r["from_round"]) <= (year, rnd):
                hit = r
        return hit if hit and (hit["to_year"] is None or hit["to_year"] >= year) else None

    # A knockout leaves Q1/Q2/Q3 times on the sheet and nothing else does.
    bad = []
    for q in con.execute("""SELECT r.year, r.round, MAX(q.q1 IS NOT NULL) AS split
            FROM qualifying q JOIN races r ON r.id = q.race_id
            WHERE r.year >= 1996 GROUP BY r.id ORDER BY r.year, r.round"""):
        p = period(q["year"], q["round"])
        if p is None:
            bad.append(f"{q['year']} r{q['round']}: no period")
        elif bool(q["split"]) != p["format"].startswith("knockout"):
            bad.append(f"{q['year']} r{q['round']}: {p['format']}, "
                       f"{'Q1 times' if q['split'] else 'no Q1 times'} on the sheet")
    check("every qualifying sheet from 1996 has Q1/Q2/Q3 times exactly where "
          "its period is a knockout", not bad, "; ".join(bad[:6]))

    # `sessions` counts the sessions whose times made the grid, and only an
    # aggregate adds two together.
    bad = [f"#{r['id']} {r['format']}: {r['sessions']}" for r in rows
           if (r["sessions"] == 2) != r["format"].endswith("aggregate")
           or r["sessions"] not in (1, 2)]
    check("qualifying_formats counts two sessions exactly where the grid was an aggregate",
          not bad, "; ".join(bad))

    # rule_107 is read only from the FIA's Sporting Regulations: it is set on
    # every row citing an fia.com document and NULL on every other, which is
    # the span known_gaps #19 declares.
    # The FIA's own copy, or the Internet Archive's of the FIA's own address.
    fia = re.compile(r"(https://web\.archive\.org/web/\d{14}/)?"
                     r"https?://([a-z0-9]+\.)?fia\.com/")
    bad = [f"#{r['id']} {r['from_year']} r{r['from_round']}" for r in rows
           if (r["rule_107"] is not None) != bool(fia.match(r["source"]))]
    check("rule_107 is set exactly on the qualifying periods read from the FIA's regulations",
          not bad, "; ".join(bad))

    # The 107% column against the FIA's own text, where this database has read it.
    bad = []
    for lim in con.execute("""SELECT from_year, to_year FROM regulation_limits
            WHERE field = 'qualifying_107_pct'"""):
        for year in range(lim["from_year"], lim["to_year"] + 1):
            p = period(year, 1)
            if p is None or p["rule_107"] != 1:
                bad.append(str(year))
    check("rule_107 is set in every season regulation_limits holds a 107% rule for",
          not bad, ", ".join(bad))

    # Every season with a sprint has a sprint period, and the 1996 floor is a
    # declared gap rather than an unexplained start.
    bad = [str(y) for (y,) in con.execute("SELECT DISTINCT year FROM races WHERE sprint = 1")
           if period(y, 1, "sprint") is None]
    check("every season with a sprint has a sprint qualifying period", not bad, ", ".join(bad))
    check("known_gaps declares the qualifying formats before 1996",
          con.execute("""SELECT COUNT(*) FROM known_gaps WHERE field = 'qualifying_formats'
              AND key = 'qualifying-format-before-1996' AND state = 'open'""").fetchone()[0] == 1)
    unread = any(r["rule_107"] is None for r in rows)
    check("known_gaps declares the unread 107% column exactly while a period holds NULL",
          con.execute("""SELECT COUNT(*) FROM known_gaps WHERE field = 'qualifying_formats.rule_107'
              AND key = 'qualifying-107-before-2009' AND state = 'open'""").fetchone()[0] == int(unread))
    # The two tables read the 107% rule from the same issues, so a season one
    # of them has is a season the other has too, up to the last issue read: a
    # qualifying period still running reaches past it.
    limited = {y for a, b in con.execute("""SELECT from_year, to_year FROM regulation_limits
                   WHERE field = 'qualifying_107_pct'""") for y in range(a, b + 1)}
    ruled = {y for (y,) in con.execute("SELECT DISTINCT year FROM races WHERE year >= 1996")
             for p in (period(y, 1),) if p is not None and p["rule_107"] == 1}
    missing = sorted(y for y in ruled - limited if y <= max(limited, default=0))
    check("regulation_limits holds a 107% rule for every season rule_107 is set in",
          bool(limited) and not missing, ", ".join(str(y) for y in missing))


@section('TIE BREAKS: THE RULE AGAINST THE FINAL TABLES')
def tie_breaks_against_the_final_tables():
    """`tie_breaks` says how a tie on points at the end of a season is
    settled (AF-137), and the season page reads it to say who a rival who can
    at best draw level would lose or win the title to, as a race's page and
    TITLES DECIDED BEFORE THE LAST ROUND do (AF-176). The periods are only
    useful if they tile, and the reading the page relies on - a count of
    Grand Prix places, first places before second places, with a sprint's
    places left out - is held to every finished season a period covers:
    where two drivers or two constructors finished level on points, the one
    placed higher must have the more first places, or as many and more
    second places, and so on down the order. Counting a sprint's places as
    well puts five of the ties from 2023 to 2025 in the wrong order, so the
    check tells the two readings apart."""
    rows = con.execute("""SELECT id, from_year, to_year, countback, source
        FROM tie_breaks ORDER BY from_year""").fetchall()
    bad = [f"#{a['id']} to {a['to_year']} then #{b['id']} from {b['from_year']}"
           for a, b in zip(rows, rows[1:]) if b["from_year"] != a["to_year"] + 1]
    check("the tie-break periods tile from the first with no hole or overlap",
          bool(rows) and not bad, "; ".join(bad) if rows else "no rows")
    fia = re.compile(r"https://(www|argent)\.fia\.com/")
    bad = [f"#{r['id']}" for r in rows if not fia.match(r["source"])]
    check("every tie-break period cites the FIA's own text", not bad, ", ".join(bad))
    # A warning: a new season's issue has to be read before its row can be
    # written, and the page declines the countback until it is.
    run = season_in_progress()
    warn("the season being run has a tie-break period",
         any(r["from_year"] <= run <= r["to_year"] for r in rows), str(run))
    check("known_gaps declares the tie-break before the first period read",
          con.execute("""SELECT COUNT(*) FROM known_gaps WHERE field = 'tie_breaks'
              AND key = 'tie-break-before-2009' AND state = 'open'""").fetchone()[0]
          == int(bool(rows) and rows[0]["from_year"] > 1950))

    def places(year, column, ident):
        return dict(con.execute(f"""SELECT e.finish_position, COUNT(*)
            FROM race_entries e JOIN races r ON r.id = e.race_id
            WHERE r.year = ? AND e.{column} = ? AND e.finish_position IS NOT NULL
            GROUP BY e.finish_position""", (year, ident)).fetchall())

    held, level, wrong, by_period = 0, 0, [], {}
    for r in rows:
        before = held
        if r["countback"] != "race places":
            wrong.append(f"#{r['id']}: {r['countback']!r} is not a count this check knows")
            continue
        for year in range(r["from_year"], r["to_year"] + 1):
            for kind, column in (("drivers", "driver_id"), ("constructors", "constructor_id")):
                table = con.execute(f"""SELECT position, entity, points, {column} AS who
                    FROM v_standings_final
                    WHERE year = ? AND table_type = ? AND basis = 'final'
                      AND position IS NOT NULL AND points IS NOT NULL
                    ORDER BY position""", (year, kind)).fetchall()
                for a, b in zip(table, table[1:]):
                    if a["points"] != b["points"] or a["who"] is None or b["who"] is None:
                        continue
                    pa, pb = places(year, column, a["who"]), places(year, column, b["who"])
                    deepest = max([*pa, *pb], default=0)
                    va = [pa.get(p, 0) for p in range(1, deepest + 1)]
                    vb = [pb.get(p, 0) for p in range(1, deepest + 1)]
                    if va == vb:
                        level += 1
                    elif va > vb:
                        held += 1
                    else:
                        wrong.append(f"{year} {kind}: {a['entity']} placed above "
                                     f"{b['entity']} on {a['points']:g}")
        by_period[r["id"]] = held - before
    check("every tie on points in a finished season a tie-break period covers is "
          "placed by its count of Grand Prix places", held > 0 and not wrong,
          "; ".join(wrong[:4]) if wrong or held else "no tie to hold it to")
    print(f"  [info] {held} ties on points placed by the count; {level} level on "
          f"every place, which the count does not settle")
    # A period no finished tie has tested stands on the reading of its text
    # alone, which is worth seeing: the season being run's, until it ends.
    print("  [info] ties held by period: " + ", ".join(
        f"#{r['id']} {r['from_year']}-{r['to_year']} {by_period.get(r['id'], 0)}" for r in rows))


@section('FINISHING ORDER AND PODIUMS')
def finishing_order_and_podiums():
    n_pod = con.execute("""SELECT COUNT(*) FROM race_entries
        WHERE finish_position IN (2, 3)""").fetchone()[0]
    n_field = con.execute("""SELECT COUNT(*) FROM race_entries
        WHERE finish_position > 3""").fetchone()[0]
    races_with_pod = con.execute("""SELECT COUNT(DISTINCT race_id) FROM race_entries
        WHERE finish_position IN (2, 3)""").fetchone()[0]
    held = con.execute("SELECT COUNT(*) FROM races WHERE status='completed'").fetchone()[0]
    print(f"  [info] {n_pod} second/third places across {races_with_pod} of "
          f"{held} races; {n_field} finishers below third")
    if not n_pod:
        print("  [info] no classification loaded - run tools/ergast_load.py")

    # Structural checks. All hold whether the classification is loaded or not.
    bad = con.execute("""SELECT COUNT(*) FROM (
        SELECT race_id, finish_position FROM race_entries
        WHERE finish_position IS NOT NULL
        GROUP BY race_id, finish_position
        HAVING COUNT(*) > SUM(shared_drive) + 1)""").fetchone()[0]
    check("no finishing position is claimed twice except by a shared drive",
          bad == 0, f"{bad} positions")

    bad = con.execute("""SELECT COUNT(*) FROM race_entries
        WHERE finish_position IS NOT NULL AND finish_position < 1""").fetchone()[0]
    check("finishing positions are positive", bad == 0, f"{bad} bad")

    bad = con.execute("""SELECT COUNT(*) FROM race_entries e JOIN races r
        ON r.id = e.race_id WHERE r.status != 'completed'
        AND e.finish_position IS NOT NULL""").fetchone()[0]
    check("no result is recorded against an unrun race", bad == 0, f"{bad} rows")

    # Every race that has a second place must have a first.
    bad = con.execute("""SELECT COUNT(DISTINCT e.race_id) FROM race_entries e
        WHERE e.finish_position = 2 AND NOT EXISTS (
            SELECT 1 FROM race_entries w WHERE w.race_id = e.race_id
              AND w.finish_position = 1)""").fetchone()[0]
    check("every race with a second place has a winner", bad == 0, f"{bad} races")

    # THE reconciliation. Derived podium counts against the official figures.
    # This is the check that caught fabricated rows during the v2.7 harvest, and
    # it is the reason the podium data can be trusted at all.
    if n_pod:
        rows = con.execute("""SELECT id, full_name, podiums, podiums_external, status
            FROM drivers WHERE podiums_external IS NOT NULL
            ORDER BY podiums_external DESC""").fetchall()
        over, under = [], []
        for r in rows:
            d = r["podiums"] - r["podiums_external"]
            if d < 0:
                under.append(f"{r['full_name']} {r['podiums']} vs {r['podiums_external']}")
            elif d > 0 and r["status"] != "active":
                over.append(f"{r['full_name']} {r['podiums']} vs {r['podiums_external']}")
        # A retired driver's total cannot move; an active driver's can only grow
        # past a figure captured earlier in the season.
        check("no driver has fewer podiums than the official figure", not under,
              "; ".join(under),
              covers={"drivers.podiums.vs_official_total": {
                  r["id"] for r in rows if r["podiums"] == r["podiums_external"]}})
        check("no retired driver has more podiums than the official figure",
              not over, "; ".join(over))
        exact = sum(1 for r in rows if r["podiums"] == r["podiums_external"])
        print(f"  [info] {exact} of {len(rows)} drivers match their official "
              f"podium count exactly")
    else:
        warn("podium reconciliation ran", False,
             "no classification loaded, so the strongest check on this data "
             "is not running - see tools/ergast_load.py")

    bad = con.execute("""SELECT COUNT(*) FROM drivers d WHERE d.practice_only = 0
        AND NOT EXISTS (SELECT 1 FROM race_entries e WHERE e.driver_id = d.id)"""
        ).fetchone()[0]
    print(f"  [info] {bad} drivers in the register have no race entry yet "
          f"(they gain one when the classification loads; the practice-only "
          f"drivers never will, and are not counted here)")


@section('CARS')
def cars():
    _CR = cars_module()
    tot = entry_count()
    # The (car, year) pairs the season entry lists actually corroborate, which is
    # what decides whether a car's derived win count must EQUAL its published one
    # or merely not exceed it.
    _corroborated = {(r[0], r[1]) for r in con.execute(
        "SELECT car_id, year FROM car_seasons WHERE corroborated = 1")}
    nc = con.execute("SELECT COUNT(*) FROM cars").fetchone()[0]
    lm = con.execute("SELECT COUNT(*) FROM cars WHERE landmark=1").fetchone()[0]
    print(f"  [info] {nc} cars in the register, {lm} with a full deep dive")

    bad = con.execute("""SELECT c.id FROM cars c WHERE c.supersedes_id IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM cars p WHERE p.id = c.supersedes_id)""").fetchall()
    check("every supersedes_id resolves", not bad, ", ".join(r[0] for r in bad))

    bad = con.execute("""SELECT c.id FROM cars c JOIN cars p ON p.id = c.supersedes_id
        WHERE c.from_year < p.from_year""").fetchall()
    check("a car does not predate the one it supersedes", not bad,
          ", ".join(r[0] for r in bad))

    bad = con.execute("""SELECT COUNT(*) FROM cars
        WHERE to_year IS NOT NULL AND to_year < from_year""").fetchone()[0]
    check("car years run forwards", bad == 0, f"{bad} reversed")

    # An entry can only carry a car the constructor actually built, in a year the
    # car existed.
    bad = con.execute("""SELECT COUNT(*) FROM race_entries e JOIN cars c ON c.id=e.car_id
        WHERE e.constructor_id IS NOT NULL AND e.constructor_id != c.constructor_id"""
        ).fetchone()[0]
    check("linked cars belong to the entry's constructor", bad == 0, f"{bad} wrong")

    # A car's DESIGN life is not its RACING life. cars.from_year/to_year describe
    # the works car; privateers ran the same chassis for years afterwards, and the
    # chassis register - built from the entry lists - is the source that knows it.
    # The Ferrari 500 is a 1952-53 car that was still entered in 1957.
    bad = con.execute("""SELECT r.year, e.driver_id, e.chassis_id,
            ch.first_year, ch.last_year
        FROM race_entries e
        JOIN chassis ch ON ch.id = e.chassis_id
        JOIN races r ON r.id = e.race_id
        WHERE ch.first_year IS NOT NULL
          AND (r.year < ch.first_year
               OR (ch.last_year IS NOT NULL AND r.year > ch.last_year))
        LIMIT 5""").fetchall()
    check("no entry is dated outside the seasons its chassis was entered", not bad,
          "; ".join(f"{r[0]} {r[1]} ({r[2]}-{r[3]})" for r in bad))

    # The strongest car check. A car cannot have won more races than the number
    # published on its own reference page; and where every year it raced is
    # linked, the derived total must EQUAL the published one.
    #
    # Poles used to be a lower bound and nothing more. The pole harvest recorded
    # who took pole but not what they drove, so 1,260 entries carried no
    # constructor and could not reach a car at all. The season entry lists supply
    # that constructor now, and a fully linked car's pole count must match its
    # published figure exactly, on the same terms as its wins.
    over, neq, npeq, checked, matched = [], [], [], 0, set()
    for cid, (ew, ep) in _CR.EXPECTED.items():
        row = con.execute("""SELECT wins, poles, from_year, to_year FROM cars
                             WHERE id=?""", (cid,)).fetchone()
        if row is None:
            over.append(f"{cid}: not in the register")
            continue
        w, p, fy, ty = row
        complete = _CR.seasons_complete(cid, fy, ty, _corroborated)
        if ew is not None:
            checked += 1
            if w > ew:
                over.append(f"{cid}: derived {w} wins, published {ew}")
            elif complete and w != ew:
                neq.append(f"{cid}: all seasons linked but {w} wins, published {ew}")
            elif complete:
                matched.add(cid)
        if ep is not None:
            if p > ep:
                over.append(f"{cid}: derived {p} poles, published {ep}")
            elif complete and p != ep:
                npeq.append(f"{cid}: all seasons linked but {p} poles, "
                            f"published {ep}")
    check("no car has more wins or poles than its published total", not over,
          "; ".join(over))
    check("fully linked cars match their published win total exactly", not neq,
          "; ".join(neq), covers={"cars.wins.vs_published_total": matched})
    check("fully linked cars match their published pole total exactly", not npeq,
          "; ".join(npeq))
    pmatch = sum(1 for cid, (_w, ep) in _CR.EXPECTED.items() if ep is not None
                 and (con.execute("SELECT poles FROM cars WHERE id=?",
                                  (cid,)).fetchone() or [None])[0] == ep)
    print(f"  [info] {pmatch} cars match their published pole total exactly; "
          f"before the entry lists supplied the missing constructors, none could")
    ncomplete = sum(1 for cid in _CR.EXPECTED
                    if (lambda r: r and _CR.seasons_complete(
                            cid, r[0], r[1], _corroborated))(
                        con.execute("SELECT from_year,to_year FROM cars WHERE id=?",
                                    (cid,)).fetchone()))
    uncorr = con.execute(
        "SELECT COUNT(*) FROM car_seasons WHERE corroborated = 0").fetchone()[0]
    print(f"  [info] {uncorr} of "
          f"{con.execute('SELECT COUNT(*) FROM car_seasons').fetchone()[0]} "
          f"CAR_SEASONS claims are not corroborated by the entry lists, so the "
          f"blanket link is withheld for those seasons")
    print(f"  [info] {checked} cars compared against published figures, "
          f"{ncomplete} of them fully linked")

    linked = con.execute("SELECT COUNT(*) FROM race_entries WHERE car_id IS NOT NULL"
                         ).fetchone()[0]
    print(f"  [info] {linked} of {tot} race entries linked to a car "
          f"({100 * linked / tot:.0f}%)")


@section('THE DRIVER REGISTER')
def the_driver_register():
    _HV = harvest_module()
    from data import results as _RS
    _drv_years = {}
    for _y, _e, _c, _em, _d, _rounds, _t in _HV.load_entrant_drivers():
        if _rounds:
            _drv_years.setdefault(_d, set()).add(_y)
    _ourd = {r[0] for r in con.execute("SELECT id FROM drivers")}
    _dmap, _dcoll = _HV.resolve_f1db_drivers(
        dict(con.execute("SELECT id, full_name FROM drivers")))
    check("no two F1DB drivers normalise onto one register entry", not _dcoll,
          "; ".join(f"{k} <- {v}" for k, v in list(_dcoll.items())[:4]))

    # Every driver F1DB records entering a championship race must be in the
    # register. Unlike constructors there is no Indianapolis exclusion: this
    # project has counted an Indianapolis start in 1950-60 as a World
    # Championship start since v2.1, when the ten Indianapolis winners were
    # added, and 73 of the drivers admitted here entered nothing else.
    _dgap = [d for d in _drv_years if d not in _dmap]
    check("every driver that entered a championship race is in the register",
          not _dgap, "; ".join(sorted(_dgap)[:6]))
    _admitted_d = con.execute("""SELECT COUNT(*) FROM drivers
        WHERE confidence = 'reference' AND source LIKE '%f1db%'""").fetchone()[0]
    print(f"  [info] {len(_ourd)} drivers, {_admitted_d} of them admitted from "
          f"the F1DB register; {len(_RS.DRIVER_NON_MAPPING)} Jolpica drivers are "
          f"declared as a source disagreement rather than created")

    # --- what the register keeps from F1DB about the person (PD-17). The id
    # first: a stored key that no longer agrees with the match it was written
    # from is worse than no key at all, because nothing about it looks wrong.
    _stored = dict(con.execute(
        "SELECT id, f1db_id FROM drivers WHERE f1db_id IS NOT NULL"))
    _resolved = {_our: _f1 for _f1, _our in _dmap.items()}
    _differ = sorted(d for d in set(_stored) | set(_resolved)
                     if _stored.get(d) != _resolved.get(d))
    check("every driver the F1DB match resolves stores the id it resolved to",
          not _differ,
          "; ".join(f"{d}: stored {_stored.get(d)}, resolves to {_resolved.get(d)}"
                    for d in _differ[:4]))

    _abbr_bad = [r[0] for r in con.execute("""SELECT id FROM drivers
        WHERE abbreviation IS NOT NULL
          AND (LENGTH(abbreviation) != 3 OR abbreviation != UPPER(abbreviation))""")]
    check("every three-letter code is three capital letters",
          not _abbr_bad, ", ".join(_abbr_bad[:6]))

    _num_bad = [f"{r[0]}: {r[1]}" for r in con.execute("""SELECT id, permanent_number
        FROM drivers WHERE permanent_number IS NOT NULL
          AND (permanent_number < 1 OR permanent_number > 99)""")]
    check("every permanent number is one a car may carry",
          not _num_bad, ", ".join(_num_bad[:6]))

    # Two drivers cannot race the same number, so two rows cannot hold it.
    # F1DB clears the field when a driver stops racing - Daniel Ricciardo has
    # none - which is what keeps this true upstream as numbers are reassigned.
    _num_dupe = [f"{r[0]} ({r[1]})" for r in con.execute("""SELECT permanent_number,
        GROUP_CONCAT(id, ', '), COUNT(*) n FROM drivers
        WHERE permanent_number IS NOT NULL
        GROUP BY permanent_number HAVING n > 1""")]
    check("no two drivers hold the same permanent number",
          not _num_dupe, "; ".join(_num_dupe[:4]))

    # The number F1DB publishes against the number the entry list gives, with
    # the one exception the rule itself names: the REIGNING champion may carry
    # 1. Lando Norris is entered as 1 for 2026 and his permanent number is 4.
    # Read from title_years and not from titles > 0, or the one driver the
    # escape covers has a number nothing constrains. build.py stops on
    # anything else; this is the gate that says so.
    _num_vs_entry = [f"{_r[0]} has {_r[1]}, entered as {_r[3]} in {_r[2]}"
                     for _r in con.execute("""SELECT d.id, d.permanent_number,
            e.year, e.car_number, d.title_years
        FROM drivers d JOIN season_entries e ON e.driver_id = d.id
        WHERE d.permanent_number IS NOT NULL AND e.car_number IS NOT NULL
          AND e.car_number != d.permanent_number
        ORDER BY e.year, d.id""")
                     if not (_r[3] == 1
                             and str(_r[2] - 1) in (_r[4] or "").split(","))]
    _own = dict(con.execute("SELECT id, permanent_number FROM drivers").fetchall())
    check("every entry number is the driver's permanent number, or the "
          "reigning champion's 1",
          not _num_vs_entry, "; ".join(_num_vs_entry[:4]),
          covers={"season_entries.car_number.vs_f1db_number": {
              i for i, d, n, src in con.execute(
                  "SELECT id, driver_id, car_number, source FROM season_entries")
              if n is not None and n == _own.get(d) and _is_formula1_source(src)}})

    # Where F1DB's register and its own entries disagree on the number, the
    # declaration in data/drivers.py withholds it and files the two readings
    # (build.py stage 36). Each declared driver holds no number and one open
    # row; each such row is declared.
    from data import drivers as _DR
    _unsettled = {_dmap.get(f, f): v
                  for f, v in _DR.F1DB_NUMBER_UNSETTLED.items()}
    _num_rows = {r[0]: (r[1], r[2], r[3]) for r in con.execute("""SELECT
        row_key, stored_value, derived_value, status FROM discrepancies
        WHERE kind = 'f1db-number'""")}
    _num_held = {r[0]: r[1] for r in con.execute(
        "SELECT id, permanent_number FROM drivers")}
    _num_unfiled = [f"{d}: {_num_rows.get(d)}, number {_num_held.get(d, 'no row')}"
                    for d, (g, n) in _unsettled.items()
                    if _num_rows.get(d) != (str(g), str(n), "open")
                    or _num_held.get(d, "no row") is not None]
    _num_unfiled += [f"{d}: undeclared" for d in _num_rows if d not in _unsettled]
    check("every number F1DB contradicts itself on is withheld and filed open",
          not _num_unfiled, "; ".join(_num_unfiled[:4]))

    # A driver's nationality is the one F1DB's register gives, or a declared
    # exception to the country vocabulary: Rhodesia, which F1DB has as
    # Zimbabwe (PM-72). For a driver declared to have raced on two countries'
    # licences F1DB may give either. Compared here rather than left to the
    # facts artefact, which only compares the drivers it rebuilds. And the
    # second licence is filed beside the nationality held.
    import build
    f1db = {r[0]: r for r in harvest_module().load_f1db_drivers()}
    _countries = {r[0]: r[1] for r in harvest_module().load_f1db_countries()}
    _nat = {r[0]: (r[1], r[2]) for r in con.execute(
        "SELECT id, nationality, f1db_id FROM drivers")}
    _two = {d: {held, other} for d, held, other, _why
            in harvest_module().NATIONALITY_READINGS}
    _off = [f"{d}: {n}, F1DB {_countries.get(f1db[f][7])}"
            for d, (n, f) in sorted(_nat.items())
            if f in f1db
            and n not in build.COUNTRY_EXCEPTIONS.get(("drivers", "nationality"), {})
            and n != _countries.get(f1db[f][7])
            and not {n, _countries.get(f1db[f][7])} <= _two.get(d, set())]
    check("every driver's nationality is F1DB's, or the difference is declared",
          not _off, "; ".join(_off[:4]))
    # schema.sql tells a reader that the columns F1DB fills are F1DB's on
    # every row, whatever the row cites (DA-23). Held here from the harvest
    # file: what the register gives for the driver the row is keyed to, and
    # nothing on a row keyed to none. The key itself is held above. A number
    # F1DB contradicts itself on is withheld, and held above too.
    _theirs = []
    for r in con.execute("""SELECT id, f1db_id, abbreviation, permanent_number,
            place_of_birth, country_of_birth FROM drivers"""):
        m = f1db.get(r["f1db_id"])
        given = (None, None, None, None) if m is None else (
            m[6] or None,
            int(m[10]) if m[10] and r["id"] not in _unsettled else None,
            m[8] or None, _countries.get(m[9]))
        if tuple(r)[2:] != given:
            _theirs.append(f"{r['id']}: {tuple(r)[2:]}, F1DB {given}")
    check("the code, number and place and country of birth on every driver are "
          "F1DB's, whatever the row cites", bool(f1db) and not _theirs,
          "; ".join(_theirs[:3]))
    _lic = {r[0]: tuple(r[1:]) for r in con.execute("""SELECT row_key,
        stored_value, derived_value, status FROM discrepancies
        WHERE kind = 'licence-nationality'""")}
    _lic_want = {d: (held, other, "explained") for d, held, other, _why
                 in harvest_module().NATIONALITY_READINGS}
    _lic_bad = [f"{d}: filed {_lic.get(d)}, declared {_lic_want.get(d)}, the row "
                f"holds {_nat.get(d, (None,))[0]}"
                for d in sorted(set(_lic) | set(_lic_want))
                if _lic.get(d) != _lic_want.get(d)
                or _lic[d][0] != _nat.get(d, (None,))[0] or _lic[d][1] == _lic[d][0]]
    check("every driver declared to have raced on a second country's licence has it "
          "filed beside the nationality held", not _lic_bad, "; ".join(_lic_bad[:4]))

    _keyed, _coded, _numbered, _placed = con.execute("""SELECT COUNT(f1db_id),
        COUNT(abbreviation), COUNT(permanent_number), COUNT(place_of_birth)
        FROM drivers""").fetchone()
    print(f"  [info] {_keyed} drivers keyed to F1DB, {_coded} with a "
          f"three-letter code, {_placed} with a place of birth, "
          f"{_numbered} with a permanent number")
    _dupe = con.execute("""SELECT full_name, COUNT(*) n FROM drivers
        GROUP BY LOWER(full_name) HAVING n > 1""").fetchall()
    check("no two register rows share a driver's full name", not _dupe,
          "; ".join(f"{r[0]} x{r[1]}" for r in _dupe[:4]))

    # notes is read as the page's lede and its meta description. How the row
    # entered the register belongs in provenance, and a figure the page
    # derives belongs to the strip beside the lede, where it cannot go stale:
    # Amon's note said 96 starts beside a strip that counted 108.
    _prov = [r[0] for r in con.execute("""SELECT id FROM drivers
        WHERE notes LIKE 'Added %' OR notes LIKE '% harvest%' ORDER BY id""")]
    check("no driver note opens with how the row entered the register",
          not _prov, "; ".join(_prov[:6]))
    # The figure the note must not state - what it is, and why - is
    # figure() in tools/lede_figures.py, with its own unit test, so both of
    # CI's interpreters prove what it matches rather than merely that it
    # compiles (CD-21, CD-23).
    _figure = _lede_figures().figure
    _typed = [f"{r[0]} ({_f})" for r in con.execute(
        "SELECT id, notes FROM drivers WHERE notes IS NOT NULL ORDER BY id")
        if (_f := _figure(r[1]))]
    check("no driver note states a figure the page derives",
          not _typed, "; ".join(_typed[:6]))
    # A note's citation is for a note (LV-08). The driver page lists every
    # source behind it, driver_note_sources among them, so a citation for a
    # driver with no note would name an article nothing on the page came from.
    _uncited = [r[0] for r in con.execute("""SELECT s.driver_id
        FROM driver_note_sources s JOIN drivers d ON d.id = s.driver_id
        WHERE d.notes IS NULL OR TRIM(d.notes) = '' ORDER BY 1""")]
    check("every driver note citation is for a written note", not _uncited,
          "; ".join(_uncited[:6]))
    # And every Friday driver's page says who they were, rather than only
    # what the practice sheets show. A driver a later refresh admits arrives
    # without a line, and the line needs a source before it is written, so
    # this warns rather than holding up the refresh: the answer is a line in
    # PRACTICE_DRIVER_NOTES, or a known_gaps row where no source describes
    # the driver.
    _unwritten = [r[0] for r in con.execute("""SELECT id FROM drivers
        WHERE practice_only = 1 AND (notes IS NULL OR TRIM(notes) = '')
        ORDER BY id""")]
    warn("every practice-only driver's page says who they were",
         not _unwritten, "; ".join(_unwritten[:6]))
    # The figures that check leaves alone on purpose - "Six Monaco wins" - name
    # a subset of a career, and nothing totalled them until now (CD-24). Where
    # the place is a Grand Prix the race records count it, from race_entries,
    # the table the strip beside the note derives from; where no Grand Prix
    # carries the name (Le Mans is not a championship race; "three Imola wins"
    # names a circuit, and is reworded to the Grand Prix instead), the note
    # declares it here, and an undeclared place fails rather than riding
    # along. The map is the Grand Prix name minus "Grand Prix", so a plain
    # adjective - "European", "Pacific" - is read as that Grand Prix and
    # nothing else.
    _gps = {}
    for gp_id, gp_name in con.execute("SELECT DISTINCT gp_id, gp_name FROM race_results"):
        _gps[gp_id.lower()] = gp_id
        _gps[re.sub(r"\s+grand prix$", "", gp_name.lower())] = gp_id
    _no_grand_prix_counts_it = {("ickx", "Le Mans")}
    _subset_count = {
        "wins": "e.finish_position = 1", "victories": "e.finish_position = 1",
        "poles": "e.pole = 1", "podiums": "e.finish_position <= 3",
    }
    _lf = _lede_figures()
    _wrong, _undeclared, _seen = [], [], 0
    for did, note in con.execute("SELECT id, notes FROM drivers WHERE notes IS NOT NULL ORDER BY id"):
        for n, place, noun in _lf.subset_figures(note):
            _seen += 1
            gp = _gps.get(re.sub(r"\s+(grand prix|gp)$", "", place.lower()))
            if gp is None:
                if (did, place) not in _no_grand_prix_counts_it:
                    _undeclared.append(f"{did}: {n} {place} {noun}")
                continue
            got = con.execute(f"""SELECT COUNT(*) FROM race_entries e JOIN races r ON r.id = e.race_id
                WHERE r.gp_id = :gp AND e.driver_id = :driver AND {_subset_count[noun]}""",
                {"gp": gp, "driver": did}).fetchone()[0]
            if got != n:
                _wrong.append(f"{did}: note says {n} {place} {noun}, the records count {got}")
    check("every subset figure in a driver note counts against the race records",
          not _wrong, "; ".join(_wrong[:4]))
    check("every subset figure in a driver note names a Grand Prix or is declared",
          not _undeclared, "; ".join(_undeclared[:4]))
    print(f"  [info] {_seen} subset figures in driver notes, "
          f"{len(_no_grand_prix_counts_it)} declared with no Grand Prix to count them")
    # The register's first and last season against the race records'. They
    # differ for two drivers, and each side is right about something: Cevert's
    # first entry is the 1969 German Grand Prix, driven in a Formula 2 Tecno,
    # and the register's 1970 is his Formula One debut; Rossi's 2014 was
    # practice only, and the records' first entry is 2015. The driver page
    # shows both where they differ (CD-22); a third case must be read the same
    # way before it rides along. A NULL last_season is an open span - still
    # driving - and makes no claim about the last year, the same predicate
    # seasonsNote() applies in web/src/queries/driver.js.
    _span = {r[0] for r in con.execute("""SELECT d.id FROM drivers d
        JOIN (SELECT e.driver_id, MIN(r.year) fy, MAX(r.year) ly FROM race_entries e
                JOIN races r ON r.id = e.race_id GROUP BY e.driver_id) x ON x.driver_id = d.id
        WHERE (d.first_season IS NOT NULL AND d.first_season != x.fy)
           OR (d.last_season IS NOT NULL AND d.last_season != x.ly)""")}
    # The declaration is the discrepancies row that explains it (CD-25), so
    # the pin and the reader's explanation cannot drift apart; the row's two
    # figures must also be the register's and the records'.
    # Either end of the span may be declared (CD-26): a row's field names
    # the end, and its two figures must be that end's register value and
    # the records' MIN or MAX year.
    _explained = {}
    import build
    for did, field, sv, dv in con.execute("""SELECT d.id, x.field, x.stored_value, x.derived_value
        FROM discrepancies x JOIN drivers d ON d.id = x.row_key
        WHERE x.kind = 'career-span' AND x.tbl = 'drivers'
          AND x.field IN ('first_season', 'last_season')
          AND x.status = 'explained' AND x.status_note = ?""", (build.EACH_SIDE_RIGHT,)):
        _explained.setdefault(did, []).append((field, sv, dv))
    _declared = set(_explained)
    _agg = {"first_season": "MIN", "last_season": "MAX"}
    _bad_rows = [f"{d} {field}: row says {sv}/{dv}" for d, rows_ in _explained.items()
                 for field, sv, dv in rows_
                 if con.execute(f"""SELECT NOT (d.{field} = ? AND
                        (SELECT {_agg[field]}(r.year) FROM race_entries e JOIN races r ON r.id = e.race_id
                          WHERE e.driver_id = d.id) = ?) FROM drivers d WHERE d.id = ?""",
                     (int(sv), int(dv), d)).fetchone()[0]]
    # WK-12's readings of Wikipedia's records lists are written after them,
    # then AF-94's tyre readings, AF-05's layout figures, PM-72's licence
    # readings and DA-38's published figures, so the spans end where those
    # begin.
    from data import circuits as _C, seasons as _S
    _n_list = (len(harvest_module().RECORDS_LIST_READINGS)
               + len(harvest_module().RECORDS_LIST_CREDITS)
               + len(_S.TYRE_READINGS)
               + len(_C.LAYOUT_READINGS) + len(_C.LAYOUT_FIGURES_CORRECTED)
               + len(harvest_module().NATIONALITY_READINGS)
               + len(cars_module().PUBLISHED_BELOW_RECORDS))
    _top = con.execute("SELECT MAX(id) FROM discrepancies").fetchone()[0] - _n_list
    _exp_ids = sorted(r[0] for r in con.execute("""SELECT id FROM discrepancies
        WHERE status = 'explained' AND status_note = ?""", (build.EACH_SIDE_RIGHT,)))
    _n_exp = len(harvest_module().EXPLAINED_SPANS)
    check("the explained span rows are the last discrepancies written before the records-list "
          "readings, so adding one moves no id but theirs",
          len(_exp_ids) == _n_exp and _exp_ids == list(range(_top - _n_exp + 1, _top + 1)),
          f"ids {_exp_ids} of {_n_exp} declared, max {_top}")
    check("each explained span row carries the register's and the records' figure for its end",
          not _bad_rows, "; ".join(_bad_rows))
    # The register's `active` against the grid the drivers page derives - an
    # entry in the latest completed season (IX-17). In season, an active
    # driver with no entry is a stale register row and fails. In pre-season -
    # a later year on the calendar with nothing completed yet - the register
    # describes a grid the race records cannot confirm (Bottas, Perez and
    # Lindblad were signed for 2026 before its opener), so the same comparison
    # is only reported; the rule is derived from the calendar, not from a list
    # of names. A driver who entered and is no longer active is a mid-season
    # replacement (Doohan in 2025) and is reported in either window, because
    # the data is right both ways.
    _latest = con.execute("SELECT MAX(year) FROM races WHERE status = 'completed'").fetchone()[0]
    _calendar = con.execute("SELECT MAX(year) FROM races").fetchone()[0]
    _active = {r[0] for r in con.execute("SELECT id FROM drivers WHERE status = 'active'")}
    _grid = {r[0] for r in con.execute("""SELECT DISTINCT e.driver_id FROM race_entries e
        JOIN races r ON r.id = e.race_id WHERE r.year = ?""", (_latest,))}
    # In season while the season being run still has rounds to run. The test
    # was _calendar == _latest alone, which said the same thing only while the
    # last calendar in the register WAS that season: announce the next one and
    # every mid-season build reads as pre-season, downgrading this check to a
    # warning for the rest of the year. The pre-season window is the gap
    # between a season's last race and the next season's first, and it opens
    # when the season being run has finished, not when the next is published.
    _unrun = con.execute("""SELECT COUNT(*) FROM races
        WHERE year = ? AND status != 'completed'""", (_latest,)).fetchone()[0]
    _in_season = _calendar == _latest or _unrun > 0
    (check if _in_season else warn)(
        f"every active driver has an entry in {_latest}"
        + ("" if _in_season else f" (pre-season: {_calendar} has no completed race yet)"),
        _active <= _grid,
        "active without an entry: " + (", ".join(sorted(_active - _grid)) or "none"))
    warn(f"every driver entered in {_latest} is still active", _grid <= _active,
         "entered, no longer active: " + (", ".join(sorted(_grid - _active)) or "none"))
    check("the register's seasons differ from the race records' only for the drivers with an explained row",
          _span == _declared,
          "undeclared: " + (", ".join(sorted(_span - _declared)) or "none")
          + "; no longer differing: " + (", ".join(sorted(_declared - _span)) or "none"))
    # The check above passes over a NULL, so a driver with race entries and no
    # span at all - 62 podium-only drivers once (CR-104) - escaped it, and the
    # register printed an em dash for seasons the records establish. A NULL
    # last_season is an open span, which only an active driver has.
    _unspanned = [r[0] for r in con.execute("""SELECT d.id FROM drivers d
        WHERE EXISTS (SELECT 1 FROM race_entries e WHERE e.driver_id = d.id)
          AND (d.first_season IS NULL
               OR (d.last_season IS NULL AND COALESCE(d.status, '') != 'active'))
        ORDER BY d.id""")]
    check("every driver with a race entry has a first season, and a last one unless active",
          not _unspanned, f"{len(_unspanned)}: " + ", ".join(_unspanned[:6]))


@section('THE WEEKEND TIMETABLE')
def the_weekend_timetable():
    """sessions: the current season's timetable against the calendar it hangs from."""
    import datetime as _dt
    import zoneinfo as _zi
    CURRENT = season_in_progress()
    stray = con.execute("""SELECT COUNT(*) FROM sessions
        WHERE race_id NOT IN (SELECT id FROM races WHERE year = ?)""",
        (CURRENT,)).fetchone()[0]
    check("sessions holds the season in progress and nothing else", stray == 0,
          f"{stray} rows outside {CURRENT}")
    unz = con.execute("SELECT COUNT(*) FROM sessions WHERE start_utc NOT GLOB '????-??-??T??:??Z'").fetchone()[0]
    check("every session start is YYYY-MM-DDTHH:MMZ, so a browser reads it as UTC", unz == 0, f"{unz} rows")
    rows = con.execute("""SELECT r.round, r.sprint, r.date_to, r.date_iso, s.kind, s.start_utc, s.zone
        FROM sessions s JOIN races r ON r.id = s.race_id WHERE r.year = ?
        ORDER BY r.round, s.start_utc""", (CURRENT,)).fetchall()
    by_round = {}
    for rnd, sprint, date_to, date_iso, kind, start, zone in rows:
        by_round.setdefault(rnd, []).append((sprint, (date_to, date_iso), kind, start, zone))
    rounds = {r[0] for r in con.execute(
        "SELECT round FROM races WHERE year = ?", (CURRENT,))}
    check(f"every {CURRENT} round has a timetable", set(by_round) == rounds,
          "missing: " + (", ".join(map(str, sorted(rounds - set(by_round)))) or "none"))
    # The set of sessions is what the sprint flag says it is: a weekend that
    # says sprint and has three practices, or the reverse, is a flag or a
    # timetable copied from the wrong page.
    SPRINT = {"fp1", "sprint_qualifying", "sprint", "qualifying", "race"}
    PLAIN = {"fp1", "fp2", "fp3", "qualifying", "race"}
    bad = [f"r{rnd}" for rnd, ss in by_round.items()
           if {k for _, _, k, _, _ in ss} != (SPRINT if ss[0][0] else PLAIN)]
    check("each weekend's sessions are the five its sprint flag implies", not bad, ", ".join(bad))
    # In running order, and every start parses.
    order = [f"r{rnd}" for rnd, ss in by_round.items()
             if [k for _, _, k, _, _ in ss] != (["fp1", "sprint_qualifying", "sprint", "qualifying", "race"]
                                                 if ss[0][0] else ["fp1", "fp2", "fp3", "qualifying", "race"])]
    check("each weekend's sessions run in the order they are named", not order, ", ".join(order))
    # The race's local day is the last day of the weekend the calendar states,
    # which is what proves the UTC reading and the zone together: Las Vegas
    # races on a Saturday evening that is Sunday in UTC. And its UTC day is
    # date_iso, F1DB's day - which is why Las Vegas's date_iso is the day
    # after its weekend ends, and the only reason one may be (DA-15).
    wrong, badzone, utc_day = [], [], []
    for rnd, ss in by_round.items():
        for sprint, (date_to, date_iso), kind, start, zone in ss:
            if kind != "race":
                continue
            try:
                tz = _zi.ZoneInfo(zone)
            except Exception:
                badzone.append(f"r{rnd} {zone}"); continue
            utc = _dt.datetime.fromisoformat(start.rstrip("Z")).replace(tzinfo=_dt.timezone.utc)
            local = utc.astimezone(tz)
            if date_to is None:
                wrong.append(f"r{rnd}: races.date_to is NULL"); continue
            if local.date().isoformat() != date_to:
                wrong.append(f"r{rnd}: race {start}Z is {local.date()} in {zone}, the weekend ends {date_to}")
            if utc.date().isoformat() != date_iso:
                utc_day.append(f"r{rnd}: race {start}Z, date_iso {date_iso}")
    check("every zone is an IANA tz database name", not badzone, ", ".join(badzone))
    check("each race's local day is the last day of its weekend", not wrong, "; ".join(wrong[:4]))
    check("each race's UTC day is its date_iso", not utc_day, "; ".join(utc_day[:4]))
    print(f"  [info] {len(rows)} sessions across {len(by_round)} weekends")


@section('RACE-DAY WEATHER')
def race_day_weather():
    """race_weather_reported and race_weather_modelled (AF-136): each row
    against its race, its rule and the request it cites, and the
    disagreements between them against the ones filed."""
    H = harvest_module()
    from data import current as _N
    stray = con.execute("""SELECT COUNT(*) FROM (
        SELECT race_id FROM race_weather_reported UNION ALL
        SELECT race_id FROM race_weather_modelled)
        WHERE race_id NOT IN (SELECT id FROM races WHERE status = 'completed')""").fetchone()[0]
    check("race weather is held only for races that have been run", stray == 0,
          f"{stray} rows")
    # The reading is the rule's, from the words stored beside it: a value
    # edited in f1.db, or a rule changed without a rebuild, fails here.
    misread = [f"{y} round {r}: {c!r} for {w!r}" for y, r, w, c in con.execute("""
        SELECT r.year, r.round, w.reported, w.conditions
          FROM race_weather_reported w JOIN races r ON r.id = w.race_id""")
        if H.weather_reading(y, r, w) != c]
    check("every reported race's wet or dry is data/harvest.py's reading of its words",
          not misread, "; ".join(misread[:5]))
    # A row whose reading is not the rule's - wet, dry and NULL alike - is
    # declared in WEATHER_READINGS, and every declaration overrules a row.
    # The rule is spelt out here with the two expressions, not called
    # through weather_rule(), so a declaration the rule now agrees with -
    # one nobody needs - is caught rather than trusted.
    def by_rule(words):
        if H.WEATHER_WET.search(words):
            return "wet"
        return "dry" if H.WEATHER_STATED.search(words) else None
    overruled = {(y, r) for y, r, w, c in con.execute("""
        SELECT r.year, r.round, w.reported, w.conditions
          FROM race_weather_reported w JOIN races r ON r.id = w.race_id""")
        if c != by_rule(w)}
    check("the reported readings that overrule the words are exactly the declared ones",
          overruled == set(H.WEATHER_READINGS),
          f"undeclared {sorted(overruled - set(H.WEATHER_READINGS))}, "
          f"declared and unused {sorted(set(H.WEATHER_READINGS) - overruled)}")
    unpinned = con.execute("""SELECT COUNT(*) FROM race_weather_reported
        WHERE revision <= 0 OR source <> 'https://en.wikipedia.org/wiki/'
                                       || REPLACE(article, ' ', '_')""").fetchone()[0]
    check("every reported row cites the article it names, at a revision", unpinned == 0,
          f"{unpinned} rows")
    foreign = [f"{y} round {r}: {a}" for y, r, n, a in con.execute("""
        SELECT r.year, r.round, r.name_used, w.article
          FROM race_weather_reported w JOIN races r ON r.id = w.race_id""")
        if not H.weather_article_is_the_races(y, r, n, a)]
    check("every reported row's article is its own race's", not foreign,
          "; ".join(foreign[:5]))
    # The modelled day is the race's local day, and the row cites the very
    # request that asked for it.
    wrong_day, wrong_url, odd = [], [], []
    for y, r, d, dto, cid, day, lat, lon, src, t, mm, hrs, wind in con.execute("""
        SELECT r.year, r.round, r.date_iso, r.date_to, r.circuit_id, m.day, m.latitude,
               m.longitude, m.source, m.air_max_c, m.rain_mm, m.rain_hours,
               m.wind_max_kmh
          FROM race_weather_modelled m JOIN races r ON r.id = m.race_id"""):
        if day != H.weather_day(d, cid, _N.RACE_DAY_AFTER_WEEKEND, dto):
            wrong_day.append(f"{y} round {r}: {day} for {d}")
        if src != H.weather_model_source(lat, lon, day):
            wrong_url.append(f"{y} round {r}")
        # Bounds of the possible, not of the likely: the hottest and coldest
        # air ever measured, a day's hours, and no negative rain or wind.
        if not (-90 < t < 57 and mm >= 0 and 0 <= hrs <= 24 and wind >= 0):
            odd.append(f"{y} round {r}: {t} C, {mm} mm, {hrs} h, {wind} km/h")
    check("every modelled row is the race's local day", not wrong_day,
          "; ".join(wrong_day[:5]))
    check("every modelled row cites the model, point and day it was asked for", not wrong_url,
          f"{len(wrong_url)}: " + ", ".join(wrong_url[:5]))
    check("every modelled day is a possible day", not odd, "; ".join(odd[:5]))
    # The Copernicus credit the figures carry (AF-149, ruled on #1200): its
    # year is the harvest file's, read again here, and it is the credit
    # ATTRIBUTION.md gives - in its Open-Meteo section and in the attribution
    # text - and LICENSE-DATA quotes, word for word. The race page and the
    # facts artefact read it from meta, so this is the check on them too.
    held = con.execute("SELECT value FROM meta WHERE key = 'copernicus_credit'").fetchone()
    held = held and held[0]
    modelled_n = con.execute("SELECT COUNT(*) FROM race_weather_modelled").fetchone()[0]
    want = H.copernicus_credit() if modelled_n else None
    check("meta.copernicus_credit is the credit with the harvest's year", held == want,
          f"holds {held!r}, the harvest gives {want!r}")
    if want:
        here = os.path.dirname(os.path.abspath(__file__))
        # Exactly as many as each holds, so a copy added where
        # readme_figures.py cannot rewrite it fails rather than going stale.
        for doc, times in (("ATTRIBUTION.md", 2), ("LICENSE-DATA", 1)):
            with open(os.path.join(here, doc), encoding="utf-8") as f:
                folded = " ".join(re.sub(r"(?m)^>", "", f.read()).split())
            check(f"{doc} gives the Copernicus credit word for word, the harvest's year in it",
                  folded.count(want) == times,
                  f"{folded.count(want)} of {times} places")
    # The disagreements, recomputed here by their own query, against the ones
    # build.py filed: none missing, none extra, and each still about what it
    # names.
    expected = {str(rid): cond for rid, cond in con.execute("""
        SELECT w.race_id, w.conditions FROM race_weather_reported w
          JOIN race_weather_modelled m USING (race_id)
         WHERE CASE w.conditions WHEN 'wet' THEN m.rain_mm <= 0
                                 WHEN 'dry' THEN m.rain_mm >= ? END""",
        (H.WEATHER_HEAVY_MM,))}
    filed = {k: v for k, v in con.execute("""SELECT row_key, stored_value
        FROM discrepancies WHERE kind = 'race-weather'
         AND tbl = 'race_weather_reported' AND field = 'conditions'
         AND status = 'open'""")}
    total = con.execute("SELECT COUNT(*) FROM discrepancies WHERE kind = 'race-weather'").fetchone()[0]
    check("the race-weather disagreements filed are exactly the ones the two tables hold",
          filed == expected and total == len(filed),
          f"{len(expected)} expected, {len(filed)} filed of {total}")


def base_country_faults(rows, registry):
    """Each constructor whose base does not end in a registry country.

    rows      (id, base) pairs; a NULL base is not established and passes
    registry  the country names of harvest/f1db_countries.txt

    constructors.base is free text, "town[, county], country", and nothing
    in the build renames inside it the way normalise_countries renames a
    country column - so seven rows spelled their country "UK" or "United
    States" beside the registry's "United Kingdom" and "United States of
    America" (CR-77). A base's last comma-separated part is held to the
    same vocabulary as the seven columns normalise_countries holds to the
    registry, or the eyebrow that drops a base's country when it repeats
    the constructor's cannot drop it. The
    part is taken as it stands after the last ", ", unstripped, because
    that eyebrow matches the exact suffix: "Kannapolis,United States of
    America" or a trailing space would pass a stripped test and still show
    the country twice."""
    return [f"{cid}: {base!r}" for cid, base in rows
            if base is not None and base.rpartition(", ")[2] not in registry]


@section('THE CONSTRUCTOR REGISTER')
def the_constructor_register():
    _HV = harvest_module()
    from data import teams as _T
    import collections as _coll
    _indy = {(y, r) for y, r in con.execute(
        "SELECT year, round FROM races WHERE gp_id='indianapolis-500'")}
    _ent = _coll.defaultdict(set)
    for _y, _e, _c, _em, _d, _rounds, _test in _HV.load_entrant_drivers():
        # rounds, not the testDriver flag - see the note in build.py
        for _r in _rounds:
            _ent[_c].add((_y, _r))
    _ours = {r[0] for r in con.execute("SELECT id FROM constructors")}

    # The admission test, asserted rather than assumed. Every constructor F1DB
    # records entering a championship race that was NOT the Indianapolis 500 must
    # be in this register, aliased to a team that is, or declared as a deliberate
    # exclusion. Nothing may simply be absent - which is how Ensign started 133
    # Grands Prix without a row here.
    # Every SEASON must resolve, not just one of them. An id whose meaning
    # changes part-way - `alfa-romeo` is the register's own constructor until
    # 1985 and Sauber's branding from 2019 - can have one season land in the
    # register while another lands nowhere. Testing only the last season would
    # pass on that.
    _gap = []
    for _c, _slots in _ent.items():
        if not (_slots - _indy):
            continue                       # Indianapolis-only, correctly excluded
        if _c in _T.F1DB_CONSTRUCTOR_ALIASES or _c in _T.F1DB_CONSTRUCTOR_NON_MAPPING:
            continue
        _unresolved = sorted({_y for _y, _ in _slots
                              if _HV.constructor_for_f1db(_c, _y) not in _ours})
        if _unresolved:
            _gap.append(f"{_c} ({len(_unresolved)} season(s): "
                        f"{_unresolved[0]}-{_unresolved[-1]})")
    check("every constructor that entered a non-Indianapolis race is in the "
          "register, aliased, or declared", not _gap, "; ".join(sorted(_gap)[:6]))

    _bad_alias = [k for k, v in _T.F1DB_CONSTRUCTOR_ALIASES.items() if v not in _ours]
    check("every constructor alias points at a team in the register",
          not _bad_alias, "; ".join(_bad_alias))
    _both = set(_T.F1DB_CONSTRUCTORS) & set(_T.F1DB_CONSTRUCTOR_ALIASES)
    _both |= set(_T.F1DB_CONSTRUCTORS) & set(_T.F1DB_CONSTRUCTOR_NON_MAPPING)
    check("no constructor is both admitted and aliased or excluded", not _both,
          "; ".join(sorted(_both)))

    # DA-22: the key to F1DB's constructors, v_constructor_f1db_ids. It is
    # drawn from season_entrants, so it is held here to the race entries,
    # which are loaded from another file: the constructor an entry is stored
    # under has to be one the view gives for F1DB's result of that driver in
    # that race - or none, where the view gives none. It is read from the
    # entry's side because F1DB has two results where a driver was in two cars
    # and an entry here is one: Moss at Aintree in 1961 is stored under Lotus,
    # and his Ferguson is not looked for.
    _periods = [tuple(r) for r in con.execute("""SELECT f1db_constructor_id,
        constructor_id, from_year, to_year FROM v_constructor_f1db_ids""")]
    _by_f1db, _by_ours = _coll.defaultdict(list), _coll.defaultdict(list)
    for _f, _o, _lo, _hi in _periods:
        for _y in range(_lo, _hi + 1):
            _by_f1db[_f, _y].append(_o)
            _by_ours[_o, _y].append(_f)
    _twice = [f"{k} in {y}: {', '.join(sorted(v))}" for by in (_by_f1db, _by_ours)
              for (k, y), v in sorted(by.items()) if len(v) > 1]
    check("no season gives an F1DB constructor two constructors here, or one here "
          "two of F1DB's", bool(_periods) and not _twice, "; ".join(_twice[:4]))
    _drv = dict(con.execute(
        "SELECT f1db_id, id FROM drivers WHERE f1db_id IS NOT NULL").fetchall())
    _theirs = _coll.defaultdict(set)
    for _h in _HV.load_race_results():
        _y = int(_h["year"])
        _theirs[_y, int(_h["round"]), _drv.get(_h["driver_id"])].update(
            _by_f1db.get((_h["constructor_id"], _y)) or [None])
    _read, _unread, _wrong = 0, 0, []
    for _y, _r, _d, _o in con.execute("""SELECT r.year, r.round, e.driver_id,
            e.constructor_id FROM race_entries e JOIN races r ON r.id = e.race_id"""):
        _got = _theirs.get((_y, _r, _d))
        if _got is None:
            _unread += 1
            continue
        _read += 1
        if _o not in _got:
            _wrong.append(f"{_y} R{_r} {_d}: stored {_o}, the view gives "
                          f"{', '.join(sorted(map(str, _got)))}")
    check("every race entry F1DB has a result for is under a constructor "
          "v_constructor_f1db_ids gives for it, or none where it gives none", _read > 0 and not _wrong,
          "; ".join(_wrong[:4]) or f"{_read} entries")
    print(f"  [info] v_constructor_f1db_ids: {_read} race entries held to F1DB's "
          f"results, {_unread} with no F1DB result to hold them to")
    _keyless = _ours - {p[1] for p in _periods}
    check("every constructor has an F1DB id, or a declared reason for having none",
          _keyless == set(_HV.F1DB_NON_MAPPING),
          "; ".join(sorted(_keyless ^ set(_HV.F1DB_NON_MAPPING))[:6])
          + " - F1DB_NON_MAPPING in data/harvest.py")

    _base = base_country_faults(
        con.execute("SELECT id, base FROM constructors ORDER BY id").fetchall(),
        {name for _cid, name, _a3, _dem in _HV.load_f1db_countries()})
    check("every constructor's base ends in a country the F1DB registry names",
          not _base, "; ".join(_base[:6]))
    _admitted = con.execute("""SELECT COUNT(*) FROM constructors
        WHERE confidence = 'reference' AND source LIKE '%f1db%'""").fetchone()[0]
    print(f"  [info] {len(_ours)} constructors, {_admitted} of them admitted from "
          f"the F1DB register; {len(_T.F1DB_CONSTRUCTOR_ALIASES)} aliases and "
          f"{len(_T.F1DB_CONSTRUCTOR_NON_MAPPING)} declared exclusion(s)")
    _unmapped = con.execute("""SELECT COUNT(DISTINCT f1db_constructor_id)
        FROM season_entrants WHERE constructor_id IS NULL""").fetchone()[0]
    print(f"  [info] {_unmapped} F1DB constructors remain unmapped; all but the "
          f"declared exclusion are Indianapolis 500 chassis makers, which this "
          f"project has never counted as Formula One constructors")


@section('THE CHASSIS REGISTER')
def the_chassis_register():
    _CR = cars_module()
    tot = entry_count()
    nch = con.execute("SELECT COUNT(*) FROM chassis").fetchone()[0]
    neng = con.execute("SELECT COUNT(*) FROM engines").fetchone()[0]
    nent = con.execute("SELECT COUNT(*) FROM season_entrants").fetchone()[0]
    nspec = con.execute("SELECT COUNT(*) FROM chassis WHERE article IS NOT NULL").fetchone()[0]
    print(f"  [info] {nch} chassis, {neng} engines, {nent} season entrant rows; "
          f"{nspec} chassis carry harvested specifications")

    # UR-14: the season page shows these names where it used to print the
    # slugs. An empty name, or a name that is only the id again, is a slug
    # by another route; a tyre list whose names have fallen out of step with
    # its ids names the wrong tyre. build.py refuses each of these on the way
    # in, and this holds the database it wrote to the same rule.
    _bad_names = []
    for sid, eid, ename, tids, tnames in con.execute(
            """SELECT id, entrant_id, entrant_name, tyre_ids, tyre_names
               FROM season_entrants"""):
        if not (ename or "").strip() or ename == eid:
            _bad_names.append(f"#{sid} {eid}: entrant_name {ename!r}")
        if len((tids or "").split("+")) != len((tnames or "").split("+")) \
                or (tids is None) != (tnames is None) \
                or any(not n.strip() or n == t for t, n in
                       zip((tids or "").split("+"), (tnames or "").split("+")) if tids):
            _bad_names.append(f"#{sid} {eid}: tyres {tids!r} named {tnames!r}")
    check("every season entrant carries its entrant's name and a name for each tyre, in step",
          not _bad_names, "; ".join(_bad_names[:5]))
    # AF-94: a season's tyre suppliers, authored in data/seasons.py, are
    # exactly the makers its entry lists put an entrant on - in alphabetical
    # order, each once, with "(sole supplier)" after a list of one and no
    # other. The two were written apart and disagreed in 43 season-and-maker
    # pairs before anything compared them. A season with no entrant row yet, one not run,
    # has nothing to hold its list to.
    _sole = " (sole supplier)"
    _entered = {}
    for _yr, _tn in con.execute("SELECT year, tyre_names FROM season_entrants"):
        _entered.setdefault(_yr, set()).update(n for n in (_tn or "").split("+") if n)
    _tyres_off, _compared = [], 0
    for _yr, _listed in con.execute("SELECT year, tyre_suppliers FROM seasons ORDER BY year"):
        if _yr not in _entered:
            continue
        _compared += 1
        _text = _listed or ""
        _is_sole = _text.endswith(_sole)
        _makers = (_text[:-len(_sole)] if _is_sole else _text).split(", ") if _text else []
        if (set(_makers) != _entered[_yr] or _makers != sorted(set(_makers))
                or _is_sole != (len(_makers) == 1)):
            _tyres_off.append(f"{_yr} lists {_listed!r}, its entry lists "
                              f"{', '.join(sorted(_entered[_yr]))}")
    check("every season's tyre suppliers are the makers its entry lists name",
          _compared == len(_entered) and _compared > 0 and not _tyres_off,
          f"{_compared} seasons compared of {len(_entered)} entered; "
          + "; ".join(_tyres_off[:5]))
    # The season page names the chassis and engines off their registers, so
    # an id in either list with no register row would be shown as the slug.
    _ch_ids = {r[0] for r in con.execute("SELECT id FROM chassis")}
    _en_ids = {r[0] for r in con.execute("SELECT id FROM engines")}
    _unreg, _reg = set(), set()
    for _sid, _chs, _ens in con.execute(
            "SELECT id, chassis_ids, engine_ids FROM season_entrants"):
        if _chs and set(_chs.split("+")) <= _ch_ids:
            _reg.add(_sid)
        _unreg |= {f"chassis {c}" for c in (_chs or "").split("+") if _chs and c not in _ch_ids}
        _unreg |= {f"engine {e}" for e in (_ens or "").split("+") if _ens and e not in _en_ids}
    check("every chassis and engine a season entrant lists is in its register",
          not _unreg, "; ".join(sorted(_unreg)[:5]),
          covers={"season_entrants.chassis_ids.registered": _reg})

    # Every chassis id in CAR_CHASSIS must exist, belong to the car's constructor,
    # be claimed by only one car, not have raced before the car existed, and
    # not have raced after it except in the declared privateer cases. A typo
    # cannot survive all five.
    reg = {r["id"]: r for r in con.execute("SELECT * FROM chassis")}
    missing, wrongcons, outside, late, twice = [], [], [], [], []
    claimed = {}
    for car_id, ch_ids in _CR.CAR_CHASSIS.items():
        car = con.execute("SELECT constructor_id, from_year, to_year FROM cars "
                          "WHERE id=?", (car_id,)).fetchone()
        for ch in ch_ids:
            if ch not in reg:
                missing.append(f"{car_id}:{ch}")
                continue
            if ch in claimed:
                twice.append(f"{ch} ({claimed[ch]} and {car_id})")
            claimed[ch] = car_id
            if reg[ch]["constructor_id"] != car["constructor_id"]:
                wrongcons.append(f"{ch} is {reg[ch]['constructor_id']}, "
                                 f"{car_id} is {car['constructor_id']}")
            fy, ly = reg[ch]["first_year"], reg[ch]["last_year"]
            if fy is not None and fy < car["from_year"]:
                outside.append(f"{ch} was entered in {fy}, before {car_id} "
                               f"existed ({car['from_year']})")
            if ly is not None and ly > (car["to_year"] or car["from_year"]):
                late.append(f"{ch} last entered {ly}, {car_id} lived "
                            f"{car['from_year']}-{car['to_year']}")
    check("every chassis a car claims is in the register", not missing,
          "; ".join(missing))
    check("a claimed chassis belongs to the car's constructor", not wrongcons,
          "; ".join(wrongcons))
    check("no chassis is claimed by two cars", not twice, "; ".join(twice))
    check("no claimed chassis was entered before its car existed", not outside,
          "; ".join(outside))
    # A chassis outliving the car's authored life is normal and not an error. The
    # two fields mean different things: `cars.to_year` is the works career, and
    # the entry lists record every entry including the privateers who bought the
    # thing afterwards. Ferrari 500s were still being entered in 1957, four years
    # after the works team moved on. This was a warning for three versions
    # (PM-20) before the register rows were read: de Tomaso's Ferrari 500 in
    # 1957, Dochnal's and Blokdyk's Cooper T51s in 1963, Courage's and Irwin's
    # Lotus 25s in 1967 are all real entries. Pinned by identity, so a fourth
    # case - a privateer, or a CAR_CHASSIS typo pointing at a chassis raced
    # after the works career, which `outside` cannot see - is read before it
    # rides along.
    # The year is pinned with the chassis: a register harvest that moved
    # lotus-25's last entry to 1985 would otherwise pass unread.
    _late_cars = {(m.group(1), int(m.group(2))) for m in
                  (re.match(r"(\S+) last entered (\d{4})", entry) for entry in late) if m}
    _late_declared = {("ferrari-500", 1957), ("cooper-t51", 1963), ("lotus-25", 1967)}
    _fmt_late = lambda pairs: ", ".join(f"{c} {y}" for c, y in sorted(pairs)) or "none"
    check("the chassis entered after their car's works career are the three declared privateer cases",
          _late_cars == _late_declared,
          f"undeclared: {_fmt_late(_late_cars - _late_declared)}; "
          f"no longer late: {_fmt_late(_late_declared - _late_cars)}")
    print(f"  [info] the 29 curated cars cover {len(claimed)} register chassis")

    # A car that is the whole of one chassis shows each figure from the
    # chassis where it has one (IA-28, IA-29), so every figure the
    # two rows give differently must be an open disagreement carrying both,
    # and every such row must still be one: the car's figure stored, the
    # chassis's derived, read here from the two tables, not from the build.
    import build
    _copies = con.execute("""SELECT c.id, ch.id FROM cars c
        JOIN chassis ch ON ch.car_id = c.id
        WHERE (SELECT COUNT(*) FROM chassis x WHERE x.car_id = c.id) = 1""").fetchall()
    _differ = {}
    for car_id, ch_id in _copies:
        for field in build.CAR_CHASSIS_FIGURES:
            ours = con.execute(f"SELECT {field} FROM cars WHERE id=?", (car_id,)).fetchone()[0]
            theirs = con.execute(f"SELECT {field} FROM chassis WHERE id=?", (ch_id,)).fetchone()[0]
            if ours is not None and theirs is not None and ours != theirs:
                _differ[(car_id, field)] = (build._points_text(ours), build._points_text(theirs))
    _filed = {(r[0], r[1]): (r[2], r[3], r[4]) for r in con.execute(
        """SELECT row_key, field, stored_value, derived_value, status FROM discrepancies
           WHERE kind = 'car-chassis'""")}
    _bad = [f"{c}.{f} {a} against {b}: " + ("not filed" if (c, f) not in _filed else
            f"filed as {_filed[(c, f)]}")
            for (c, f), (a, b) in sorted(_differ.items()) if _filed.get((c, f)) != (a, b, "open")]
    _bad += [f"{c}.{f} filed, but the rows do not disagree on it"
             for c, f in sorted(set(_filed) - set(_differ))]
    check("every figure a car and its one chassis give differently is an open disagreement carrying both",
          not _bad, "; ".join(_bad))
    # The set above, build.py's and wholeOfOneChassis() in queries/car.js all
    # count only the chassis that name a car, so they describe the page only
    # while a chassis that shares a car's id names that car: otherwise
    # /cars/<id> would show one chassis and be compared against another.
    _astray = [r[0] for r in con.execute("""SELECT ch.id FROM chassis ch
        JOIN cars c ON c.id = ch.id WHERE ch.car_id IS NOT c.id ORDER BY ch.id""")]
    check("a chassis that shares a car's id names that car as its design",
          not _astray, ", ".join(_astray))

    bad = con.execute("""SELECT COUNT(*) FROM chassis c WHERE c.car_id IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM cars x WHERE x.id = c.car_id)""").fetchone()[0]
    check("chassis.car_id -> cars", bad == 0, f"{bad} orphans")
    bad = con.execute("""SELECT COUNT(*) FROM race_entries e WHERE e.chassis_id
        IS NOT NULL AND NOT EXISTS
        (SELECT 1 FROM chassis c WHERE c.id = e.chassis_id)""").fetchone()[0]
    check("race_entries.chassis_id -> chassis", bad == 0, f"{bad} orphans")
    bad = con.execute("""SELECT COUNT(*) FROM race_entries e
        JOIN chassis c ON c.id = e.chassis_id
        WHERE c.constructor_id IS NOT NULL
          AND c.constructor_id <> e.constructor_id""").fetchone()[0]
    check("a linked chassis belongs to the entry's constructor", bad == 0,
          f"{bad} wrong")
    bad = con.execute("""SELECT COUNT(*) FROM race_entries e
        JOIN chassis c ON c.id = e.chassis_id JOIN races r ON r.id = e.race_id
        WHERE r.year < c.first_year OR r.year > c.last_year""").fetchone()[0]
    check("a linked chassis was entered in that season", bad == 0,
          f"{bad} outside")

    # Whichever rule made a link, the chassis must be one the entry lists
    # actually record for that constructor in that season. Rule one resolves a
    # constructor-season that names exactly one chassis; rule two resolves a
    # (season, round, driver) whose entrant names exactly one, which reaches into
    # seasons the first cannot; rule three narrows an entrant that names several
    # to one through the car's own article (PM-09). None may ever produce a
    # chassis the source does not put in that constructor's hands that year.
    # Where the entry names a constructor this register holds, the chassis must
    # be in THAT constructor's list. Where it does not - an Indianapolis chassis
    # maker, or one of the 67 F1 constructors this register still lacks - the
    # chassis must at least be in some entry list for that season, because the
    # entry that resolved it was matched on driver and round rather than on a
    # constructor id.
    stray = con.execute("""
        SELECT COUNT(*) FROM race_entries e JOIN races r ON r.id = e.race_id
        WHERE e.chassis_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM season_entrants se
            WHERE se.year = r.year
              AND (se.constructor_id = e.constructor_id
                   OR e.constructor_id IS NULL)
              AND ('+' || se.chassis_ids || '+') LIKE ('%+' || e.chassis_id || '+%'))
        """).fetchone()[0]
    check("every linked chassis is in an entry list for that season, and for "
          "that constructor where one is known", stray == 0, f"{stray} entries")

    # Rule two fills constructor_id on entries the pole and fastest-lap harvests
    # left blank. It is trusted there only because it was checked where the
    # answer was already known: the constructor F1DB gives must equal the one
    # the Wikipedia race harvest established, on every entry that has one.
    # build.py fails outright on a disagreement; this counts the agreement.
    nocons = con.execute("""SELECT COUNT(*) FROM race_entries
        WHERE constructor_id IS NULL""").fetchone()[0]
    print(f"  [info] {tot - nocons} of {tot} race entries carry a constructor; "
          f"{nocons} still do not")

    # The reconciliation: derived from this database's race records, against the
    # figure published on the car's own article and read by a different route.
    over = con.execute("""SELECT full_name, wins, published_wins FROM chassis
        WHERE published_wins IS NOT NULL AND wins > published_wins""").fetchall()
    # Agreement is the two counts being equal, on a chassis some entry is
    # linked to: none won and none linked is a count of nothing (PM-15). And
    # every link has to be F1DB's, which it is where the entry lists, read
    # here from the harvest file, give the constructor one chassis that
    # season. Where they give several build.py may have taken the choice from
    # the car's own article, which is where the published total is from too.
    ran = {}
    for y, _ent, cons, _eng, chs, *_ in harvest_module().load_entrants():
        ran.setdefault((y, harvest_module().constructor_for_f1db(cons, y)), set()).update(chs)
    won, chosen = {}, set()
    for ch, y, cons, pos in con.execute("""SELECT e.chassis_id, r.year, e.constructor_id,
            e.finish_position FROM race_entries e JOIN races r ON r.id = e.race_id
            WHERE e.chassis_id IS NOT NULL"""):
        won[ch] = won.get(ch, 0) + (pos == 1)
        if ran.get((y, cons)) != {ch}:
            chosen.add(ch)
    check("no chassis has more derived wins than its article publishes", not over,
          "; ".join(f"{r[0]} {r[1]}>{r[2]}" for r in over),
          covers={"chassis.published_wins.vs_race_records": {
              i for i, p in con.execute("SELECT id, published_wins FROM chassis")
              if p is not None and won.get(i) == p and i not in chosen}})
    cmp_ = con.execute("""SELECT COUNT(*) FROM chassis
        WHERE published_wins IS NOT NULL AND wins > 0""").fetchone()[0]
    exact = con.execute("""SELECT COUNT(*) FROM chassis
        WHERE published_wins IS NOT NULL AND wins > 0
          AND wins = published_wins""").fetchone()[0]
    print(f"  [info] {cmp_} chassis have both a derived and a published win "
          f"count; {exact} agree exactly")

    # A published total above the records' may be a wider subject's, or count
    # races entered and not started, and is only counted; one below what is
    # linked to the article's chassis is a disagreement whatever the subject
    # (DA-38). Every one is a row carrying
    # both figures, on one chassis of the article, and no other row stands.
    # Counted here entry by entry, not through the build's query; only the
    # rule for a start is shared.
    import build
    _day = harvest_module().car_specs_read_on()
    _of = {r[0]: r[1:] for r in con.execute("""SELECT id, article, published_races,
        published_wins, published_poles FROM chassis WHERE article IS NOT NULL""")}
    _seen = {}
    for ch, race, *did in con.execute(f"""SELECT e.chassis_id, e.race_id, {build.STARTED},
            e.finish_position = 1, e.pole FROM race_entries e JOIN races r ON r.id = e.race_id
            WHERE e.chassis_id IS NOT NULL AND r.date_iso <= ?""", (_day,)):
        if ch in _of:
            at = _seen.setdefault(_of[ch][0], (set(), set(), set()))
            for races_of, yes in zip(at, did):
                if yes:
                    races_of.add(race)
    _want, _above = {}, 0
    for article, *totals in sorted(set(_of.values()), key=str):
        for field, given, linked in zip(("published_races", "published_wins", "published_poles"),
                                        totals, _seen.get(article, ((), (), ()))):
            if given is not None and given < len(linked):
                _want[(article, field)] = (str(given), str(len(linked)))
            _above += given is not None and given > len(linked)
    _got = {}
    for ch, field, sv, dv in con.execute("""SELECT row_key, field, stored_value,
            derived_value FROM discrepancies WHERE kind = 'published-figure'"""):
        _got.setdefault((_of.get(ch, (ch,))[0], field), []).append((sv, dv))
    _bad = [f"{a} {f}: {_want.get((a, f), 'not below the records')}, filed "
            f"{_got.get((a, f), 'nowhere')}"
            for a, f in sorted(set(_want) | set(_got))
            if _got.get((a, f)) != [_want.get((a, f))]]
    check("every race, win or pole total a car article publishes below the race records' "
          "count for its chassis is filed carrying both", bool(_want) and not _bad,
          "; ".join(_bad[:4]))
    print(f"  [info] {len(_want)} published race, win and pole totals are below the race "
          f"records' and filed; {_above} are above them, which a family's article, a race "
          f"entered and not started or an entry with no chassis can explain; not read one by one")

    # A car and the chassis it covers hold some of the same figures, reached by
    # different routes. Where both are present they must agree.
    dis = con.execute("""SELECT c.full_name, ch.full_name, c.capacity_cc,
            ch.capacity_cc FROM cars c JOIN chassis ch ON ch.car_id = c.id
        WHERE c.capacity_cc IS NOT NULL AND ch.capacity_cc IS NOT NULL
          AND ABS(c.capacity_cc - ch.capacity_cc) > 5""").fetchall()
    warn("the curated and harvested engine capacities agree", not dis,
         "; ".join(f"{r[0]}: {r[2]} vs {r[1]} {r[3]}" for r in dis[:4]))

    lk = con.execute("SELECT COUNT(*) FROM race_entries WHERE chassis_id IS NOT NULL"
                     ).fetchone()[0]
    wonk = con.execute("""SELECT COUNT(DISTINCT race_id) FROM race_entries
        WHERE chassis_id IS NOT NULL AND finish_position = 1""").fetchone()[0]
    nrace = con.execute("SELECT COUNT(*) FROM races WHERE status='completed'"
                        ).fetchone()[0]
    print(f"  [info] {lk} of {tot} race entries linked to a chassis "
          f"({100 * lk / tot:.0f}%); the winning chassis is known for "
          f"{wonk} of {nrace} races ({100 * wonk / nrace:.0f}%)")

    # A regulation limit may not be sitting in a per-car field pretending to be a
    # measurement. This is the check the 2026 rows exist to make possible.
    lim = {}
    for r in con.execute("SELECT from_year, to_year, field, value FROM regulation_limits"):
        for y in range(r[0], r[1] + 1):
            lim.setdefault(y, {})[r[2]] = r[3]
    leaked = []
    for tbl, yl, yh in (("cars", "from_year", "to_year"),
                        ("chassis", "first_year", "last_year")):
        # A track at the maximum width is the limit too: it is measured
        # between tyre centres, so it is narrower than the car (DA-60).
        for col, field in (("weight_kg", "minimum_weight_kg"),
                           ("wheelbase_mm", "maximum_wheelbase_mm"),
                           ("track_front_mm", "maximum_width_mm"),
                           ("track_rear_mm", "maximum_width_mm")):
            for cid, lo, hi, v in con.execute(
                    f"""SELECT id, {yl}, {yh}, {col} FROM {tbl}
                        WHERE {yl} IS NOT NULL AND {col} IS NOT NULL"""):
                for y in range(lo, (hi or lo) + 1):
                    if lim.get(y, {}).get(field) == v:
                        leaked.append(f"{tbl}.{cid} {col} {v} = the {y} {field}")
    check("no regulation limit is stored as a car's own figure", not leaked,
          "; ".join(leaked[:4]))
    # And the record says so the other way round: a row filed as withdrawn
    # from one car or chassis is NULL there. The check above cannot see a
    # figure withdrawn because it was another season's (CHASSIS_WITHDRAWN in
    # data/cars.py), since no limit of the chassis's own season equals it.
    gone = con.execute("""SELECT tbl, row_key, field FROM discrepancies
        WHERE kind = 'regulation' AND status_note = 'withdrawn'
          AND row_key IS NOT NULL""").fetchall()
    back = []
    for tbl, rk, field in gone:
        held = con.execute(f"SELECT {field} FROM {tbl} WHERE id = ?", (rk,)).fetchone()
        if held is None or held[0] is not None:
            back.append(f"{tbl}.{rk} {field}: " + ("no such row" if held is None else str(held[0])))
    check("every figure withdrawn as the regulations' own is gone from its row",
          gone and not back, f"{len(gone)} withdrawn" + ("; " if back else "") + "; ".join(back[:4]))
    # The harvested power note is the article's own `power` field, which is
    # meant to state a figure. One with no digit in it states none - the
    # {{Racing car}} template's unfilled `NNN hp` placeholder, or a "See
    # Table" pointing at a section of the article that does not come with the
    # value - and power_bhp beside it is already NULL, because number()
    # refuses the same string. build.py drops it; this is what says so.
    # cars.power_note is curated prose, not a harvested field, and is not
    # held to this: "peak power was never published" is a good note.
    empty = [r[0] for r in con.execute(
        """SELECT full_name FROM chassis WHERE power_note IS NOT NULL
             AND power_note NOT GLOB '*[0-9]*'""")]
    check("no harvested power note names a power without a number", not empty,
          f"{len(empty)}: " + "; ".join(empty[:4]))
    # No text value holds markup (CD-54): a tag or an entity in a column is
    # printed as written on the page and in its meta description, as the
    # modern chassis printed "<hr>" in their engine. Every table and every column,
    # read from the schema rather than listed, so a table added later is
    # held to it without being named here. LIKE narrows; the pattern decides.
    # A wikitext link's bracket a harvest left unpaired (CR-76) is printed
    # the same way - "Petronas E10Aramco]] branding" - and is the second
    # check, in the same walk; a template Commons could not fill in (CR-81),
    # "Author {{{photographer}}} Error in template", is the third. A value
    # that parses as JSON is exempt from those two: "]]" and "}}}" are JSON's
    # own syntax for a nested array and a nested object.
    marked, linked, unfilled = [], [], []
    _mk, _wl = harvest_module().MARKUP, harvest_module().WIKILINK
    _tr = harvest_module().TEMPLATE_RESIDUE

    def _is_json(v):
        try:
            json.loads(v)
        except ValueError:
            return False
        return True

    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                            "AND name NOT LIKE 'sqlite_%'").fetchall():
        for c in [r[1] for r in con.execute(f'PRAGMA table_info("{t}")')]:
            for (v,) in con.execute(
                    f"""SELECT "{c}" FROM "{t}" WHERE typeof("{c}") = 'text'
                         AND ("{c}" LIKE '%<%' OR "{c}" LIKE '%&%;%'
                              OR "{c}" LIKE '%[[%' OR "{c}" LIKE '%]]%'
                              OR "{c}" LIKE ? OR "{c}" LIKE ?
                              OR "{c}" LIKE ?)""",
                    ("%{{{%", "%}}}%", "%error in template%")):
                if _mk.search(v):
                    marked.append(f"{t}.{c}: {v[:50]!r}")
                if _wl.search(v) and not _is_json(v):
                    linked.append(f"{t}.{c}: {v[:50]!r}")
                if _tr.search(v) and not _is_json(v):
                    unfilled.append(f"{t}.{c}: {v[:50]!r}")
    check("no text column holds markup", not marked,
          f"{len(marked)}: " + "; ".join(marked[:4]))
    check("no text column holds a wiki link's bracket", not linked,
          f"{len(linked)}: " + "; ".join(linked[:4]))
    check("no text column holds a template left unfilled", not unfilled,
          f"{len(unfilled)}: " + "; ".join(unfilled[:4]))
    # A chassis field that lists several items parts them one way, "; "
    # (CD-60). An infobox parts them with a list template or with a <br>,
    # and the harvest kept the space, comma or semicolon beside the <br>, so
    # one car's designers read "A; B" and the next one's "A ; B" or
    # "A; ; B". Every column, read from the schema.
    parted = []
    for c in [r[1] for r in con.execute("PRAGMA table_info(chassis)")]:
        for cid, v in con.execute(
                f"""SELECT id, "{c}" FROM chassis
                    WHERE typeof("{c}") = 'text' AND "{c}" LIKE '%;%'"""):
            if re.search(r"[\s,;];|;(?! [^\s,;])", v):
                parted.append(f"{cid}.{c}: {v[:50]!r}")
    check("every list in a chassis field is separated by '; ' alone", not parted,
          f"{len(parted)}: " + "; ".join(parted[:4]))
    # Loic Bigois on one car and Loïc Bigois on the rest is one man to a
    # reader and two to a query (CR-83). Names are compared with accents,
    # case and punctuation set aside. A role in brackets is not the name: it is
    # taken off from the inside out, "(Chief Designer (chassis))", and one the
    # page never closed runs to the end of its item. Two names a page joins
    # with "and", or with nothing, are compared as one.
    spelt = {}
    for (held,) in con.execute(
            "SELECT designers FROM chassis WHERE designers IS NOT NULL "
            "UNION ALL SELECT designers FROM cars WHERE designers IS NOT NULL"):
        nested = 1
        while nested:
            held, nested = re.subn(r"\([^()]*\)", "", held)
        for name in re.split(r"[;,]", re.sub(r"\([^;]*", "", held)):
            name = " ".join(name.split())
            key = "".join(ch for ch in unicodedata.normalize("NFKD", name).casefold()
                          if ch.isalnum())
            if key:
                spelt.setdefault(key, set()).add(name)
    split = sorted(" / ".join(sorted(v)) for v in spelt.values() if len(v) > 1)
    check("no designer is spelt two ways that differ only by an accent, a hyphen "
          "or a capital", spelt and not split,
          f"{len(split)} of {len(spelt)} names: " + "; ".join(split[:4]))
    overlaps = []
    for field in [r[0] for r in con.execute("SELECT DISTINCT field FROM regulation_limits")]:
        spans = con.execute("SELECT from_year, to_year FROM regulation_limits WHERE field = ? "
                            "ORDER BY from_year", (field,)).fetchall()
        for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
            if b0 <= a1:
                overlaps.append(f"{field} {a0}-{a1} and {b0}-{b1}")
    check("no two spans of one regulation limit overlap", not overlaps, "; ".join(overlaps[:4]))
    # The regulations set a cap before the year is raced, so one year beyond
    # the register may carry a figure; none before 2021, none further on. The
    # two bounds were one MAX(year) FROM seasons while the last season in the
    # register was also the one being run. A calendar announced above it parts
    # them: read from the register alone, next year's OPTIONAL figure becomes
    # a required one the moment its calendar lands, which is the reverse of
    # what this check says. Required runs to the season being RUN; the slack
    # runs one year past whatever the register holds.
    run = season_in_progress()
    ahead = con.execute("SELECT MAX(year) FROM seasons").fetchone()[0]
    capped = {y for y in lim if "cost_cap_usd" in lim[y]}
    required, allowed = set(range(2021, run + 1)), set(range(2021, ahead + 2))
    check("the cost cap has a figure for every year from 2021 to the current season",
          required <= capped <= allowed,
          f"missing {sorted(required - capped)}, unexpected {sorted(capped - allowed)}")
    # The one other place a cap figure is written is the 2026 regulation_changes
    # row, in prose. It has to agree with the schedule, or one of them is wrong.
    prose = con.execute("SELECT detail FROM regulation_changes WHERE year = 2026 "
                        "AND category = 'financial'").fetchone()
    cap26 = lim.get(2026, {}).get("cost_cap_usd")
    cap25 = lim.get(2025, {}).get("cost_cap_usd")
    per26 = lim.get(2026, {}).get("cost_cap_per_competition_usd")
    check("the 2026 cost cap prose repeats the schedule's figures",
          bool(prose) and cap26 and cap25 and per26
          and all(f"US${v:,.0f}" in prose[0] for v in (cap26, cap25, per26)),
          (prose or ("no row",))[0][:80])
    # The season grid view: one row per season, and its figures pinned to
    # direct counts the view could get wrong - a year offset, a dropped
    # population - rather than to bounds it satisfies by construction. The
    # review of #73 showed the first cut's bounds were identities.
    nseasons = con.execute("SELECT COUNT(*) FROM seasons").fetchone()[0]
    ngrid = con.execute("SELECT COUNT(*) FROM v_season_grid").fetchone()[0]
    check("v_season_grid has one row per season", ngrid == nseasons, f"{ngrid} vs {nseasons}")
    wrong = []
    SAMPLE = (1950, 1959, 1994, season_in_progress())
    for year in SAMPLE:
        g = con.execute("SELECT * FROM v_season_grid WHERE year = ?", (year,)).fetchone()
        direct = con.execute("""SELECT
            (SELECT COUNT(DISTINCT e.driver_id) FROM race_entries e JOIN races r ON r.id = e.race_id
              WHERE r.year = ?1),
            (SELECT COUNT(DISTINCT f1db_constructor_id) FROM season_entrants WHERE year = ?1),
            (SELECT COUNT(DISTINCT engine_manufacturer_id) FROM season_entrants
              WHERE year = ?1 AND engine_manufacturer_id IS NOT NULL),
            (SELECT COUNT(*) FROM races WHERE year = ?1 AND status = 'completed')""",
            (year,)).fetchone()
        got = (g["drivers"], g["constructors"], g["engine_manufacturers"], g["races_run"])
        if got != tuple(direct):
            wrong.append(f"{year}: view {got}, direct {tuple(direct)}")
    check("v_season_grid agrees with direct counts for "
          + ", ".join(map(str, SAMPLE[:-1])) + f" and {SAMPLE[-1]}",
          not wrong, "; ".join(wrong))
    # And the one fact about the Indianapolis era the first cut got wrong: in
    # 1950 more constructors entered than the curated register names.
    g50 = con.execute("SELECT constructors FROM v_season_grid WHERE year = 1950").fetchone()[0]
    check("1950's grid counts the Indianapolis builders among its constructors", g50 >= 20, f"{g50}")
    bad = [f"{r[0]}: {r[1]} engine makers, {r[2]} constructors" for r in con.execute(
        "SELECT year, engine_manufacturers, constructors FROM v_season_grid "
        "WHERE engine_manufacturers > constructors * 2")]
    check("no season shows more than twice as many engine makers as constructors", not bad, "; ".join(bad[:4]))
    # One of the weekend limits the race records can test: no classified
    # finisher in a season the rule covers completed less than 90% of the
    # winner's laps. The rule is read from the table, so a wrong figure fails.
    pct = con.execute("SELECT value, from_year, to_year FROM regulation_limits "
                      "WHERE field = 'classification_min_distance_pct'").fetchall()
    under = 0
    for value, y0, y1 in pct:
        under += con.execute("""SELECT COUNT(*) FROM race_entries e JOIN races r ON r.id = e.race_id
            JOIN race_entries w ON w.race_id = r.id AND w.finish_position = 1
            WHERE r.year BETWEEN ? AND ? AND e.finish_position IS NOT NULL
              AND e.laps_completed IS NOT NULL AND w.laps_completed IS NOT NULL
              AND e.laps_completed < CAST(w.laps_completed * ? / 100 AS INTEGER)""",
            (y0, y1, value)).fetchone()[0]
    check("no classified finisher fell below the season's classification threshold",
          pct and under == 0, f"{under} classified below the threshold in {len(pct)} span(s)")
    # The rule is read season by season, so a season no issue was found for is a
    # hole, and the holes are declared (WK-07). The gap names which: those before
    # 1997, and 1999. The season being run is read only if it has a row, so a new
    # season's first race does not stop a refresh.
    covered = {y for _, y0, y1 in pct for y in range(y0, y1 + 1)}
    holes = [y for (y,) in con.execute("SELECT year FROM seasons WHERE year <= ?",
                                       (max([run - 1, *covered]),)) if y not in covered]
    undeclared = [y for y in holes if y >= 1997 and y != 1999]
    check("known_gaps declares the seasons no classification threshold was read for",
          con.execute("""SELECT COUNT(*) FROM known_gaps WHERE field = 'regulation_limits'
              AND key = 'weekend-limits-before-1997' AND state = 'open'""").fetchone()[0]
          == int(bool(holes)) and not undeclared,
          f"{len(holes)} season(s) without one" + (f", undeclared: {undeclared}" if undeclared else ""))
    nlim = con.execute("SELECT COUNT(*) FROM regulation_limits").fetchone()[0]
    print(f"  [info] {nlim} regulation limits recorded, covering "
          + ", ".join(str(r[0]) for r in con.execute(
              "SELECT DISTINCT field FROM regulation_limits ORDER BY field")))


@section('PRACTICE AND SPRINT QUALIFYING (LV-03)')
def practice_and_sprint_qualifying():
    F1DB = "https://github.com/f1db/f1db"
    for t in ("practice", "sprint_qualifying"):
        n_ = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  [info] {t:<22} {n_} rows")
        # The licence the rows ship under is F1DB's; a row from anywhere else
        # is a row this project has no licence for. pit_stops is held the
        # same way in REDISTRIBUTION.
        bad = con.execute(f"SELECT COUNT(*) FROM {t} WHERE source IS NOT ?",
                          (F1DB,)).fetchone()[0]
        check(f"every {t} row cites F1DB", bad == 0, f"{bad} cite another source")

    # Qualifying is held to its sheet by the next two groups of checks, as
    # the other two are (CR-85): build.py used to drop a row that named a
    # driver twice, and the place it left empty failed nothing.
    #
    # What the harvest holds per session, against what loaded. A session the
    # build took fewer rows of had a driver the register does not place - a
    # Friday driver with no line in F1DB_PRACTICE_DRIVERS yet, or in
    # qualifying a new driver with none in F1DB_DRIVERS - and that is a
    # line to add, not a reason to hold up a refresh carrying a race's
    # results: it warns, and its places are exempt from the gap check below.
    here = os.path.dirname(os.path.abspath(__file__))
    held = {}
    # Each table, the SQL naming a row's session, and the file it is read
    # from. Two of the three hold one session a weekend, named here.
    SHEETS = (("practice", "p.session", "practice.txt"),
              ("sprint_qualifying", "'sq'", "sprint_qualifying.txt"),
              ("qualifying", "'q'", "qualifying.txt"))
    for t, sess, fname in SHEETS:
        path = os.path.join(here, "harvest", fname)
        counts = Counter()
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    if not line.strip() or line.startswith("#"):
                        continue
                    part = line.split("|")
                    session = part[2] if t == "practice" else sess.strip("'")
                    counts[(int(part[0]), int(part[1]), session)] += 1
        held[t] = counts
    short = {}
    for t, sess, _ in SHEETS:
        stored = Counter({(y, r, s_): n for y, r, s_, n in con.execute(
            f"""SELECT r.year, r.round, {sess}, COUNT(*) FROM {t} p
                JOIN races r ON r.id = p.race_id GROUP BY 1, 2, 3""")})
        short[t] = {k for k, n in held[t].items() if stored.get(k, 0) < n}
        warn(f"every {t} row in the harvest is loaded", not short[t],
             "" if not short[t] else
             f"{sum(held[t][k] - stored.get(k, 0) for k in short[t])} rows short in "
             f"{', '.join(f'{y} r{r} {s_}' for y, r, s_ in sorted(short[t])[:4])}: a "
             f"driver the register does not hold (add them to "
             f"{'F1DB_DRIVERS' if t == 'qualifying' else 'F1DB_PRACTICE_DRIVERS'} "
             f"in data/drivers.py), or a round races does not")

    # One place per driver per session, never two drivers on one; and the
    # classified places run 1..n with no hole - except in a session the
    # warning above names, where the hole is the driver it is about. Only the
    # hole is excused there: a repeat in a short session is still the sheet
    # wrong (review of #707).
    for t, sess, _ in SHEETS:
        # Three qualifying sheets F1DB publishes with two drivers on one
        # place, declared as published, by the place and how many are on it
        # (CR-85): Bianchi and Reventlow 15th in Belgium in 1960, Marsh and
        # Bianchi 22nd there in 1961, and Grosjean and Gasly 19th in Mexico
        # in 2017. A declaration F1DB has corrected is refused too.
        SHEET_REPEATS = {"qualifying": {(1960, 5, "q"): {15: 2}, (1961, 3, "q"): {22: 2},
                                        (2017, 18, "q"): {19: 2}}}
        declared = SHEET_REPEATS.get(t, {})
        shared = {}
        for y, r_, s_, pos, n_ in con.execute(f"""SELECT r.year, r.round, {sess},
                p.position, COUNT(*) FROM {t} p JOIN races r ON r.id = p.race_id
                WHERE p.position IS NOT NULL GROUP BY p.race_id, 3, p.position
                HAVING COUNT(*) > 1"""):
            shared.setdefault((y, r_, s_), {})[pos] = n_
        repeats = sorted(k for k in set(shared) | set(declared)
                         if shared.get(k) != declared.get(k))
        check(f"no {t} session puts two drivers on one place"
              + (f", bar the {len(declared)} F1DB publishes that way" if declared else ""), not repeats,
              f"{len(repeats)} sessions"
              + "".join(f", {y} r{r_}" for y, r_, _ in repeats[:4]))
        # Five sheets F1DB publishes with a place missing, declared as
        # published: the 1984 Portuguese warm-up has no P18 and the 1992
        # Hungarian pre-qualifying no P4; and in qualifying the 1952 German
        # sheet has no P28 or P31, and the Belgian ones of 1960 and 1961 miss
        # the place beside the one they give twice. The build dropped nothing
        # - the harvest has the same rows - so the warning above cannot excuse
        # them. Declared by the place, not the session, so any other hole on
        # those sheets is still refused (review of #714).
        SHEET_HOLES = {
            "practice": {(1984, 16, "warm_up"): {18}, (1992, 11, "pre_qualifying"): {4}},
            "qualifying": {(1952, 6, "q"): {28, 31}, (1960, 5, "q"): {16}, (1961, 3, "q"): {21}},
        }.get(t, {})
        places = {}
        for y, r_, s_, pos in con.execute(f"""SELECT r.year, r.round, {sess}, p.position
                FROM {t} p JOIN races r ON r.id = p.race_id WHERE p.position IS NOT NULL"""):
            places.setdefault((y, r_, s_), set()).add(pos)
        holes = [k for k, got in places.items()
                 if min(got) < 1
                 or (k not in short[t]
                     and set(range(1, max(got) + 1)) - got != SHEET_HOLES.get(k, set()))]
        bar = f", bar the {len(SHEET_HOLES)} F1DB publishes with one" if SHEET_HOLES else ""
        check(f"every {t} session's places run from 1 with no gap{bar}",
              not holes, f"{len(holes)} sessions")

    # THE VALUES. The checks above hold for any shuffle of drivers and times;
    # these do not (review of #185). Within a session a later place is never
    # quicker, an untimed driver sits below every timed one, and the gap F1DB
    # prints is the lap minus the leader's to the millisecond - so a column
    # shifted in the fetch, or a time on the wrong driver, fails here.
    def secs(t_):
        m_ = re.fullmatch(r"(?:(\d+):)?(\d+)\.(\d+)", t_ or "")
        return None if not m_ else (int(m_.group(1) or 0) * 60 + int(m_.group(2))
                                   + int(m_.group(3).ljust(3, "0")[:3]) / 1000)
    sessions_ = {}
    for rid, sess_, pos, t_, gap, itv in con.execute(
            """SELECT race_id, session, position, time, gap, interval FROM practice
                WHERE position IS NOT NULL ORDER BY race_id, session, position"""):
        sessions_.setdefault((rid, sess_), []).append((pos, t_, gap, itv))
    # A gap is measured from P1 and an interval from the place above, so
    # each is checked only where that row is on the sheet: a session the
    # warning names may be missing the very driver either is measured to.
    order_bad = gap_bad = interval_bad = 0
    for sheet in sessions_.values():
        last = lead = None
        last_pos = None
        untimed = False
        for pos, t_, gap, itv in sheet:
            v = secs(t_)
            if v is None:
                untimed = True
                last_pos = None
                continue
            if untimed or (last is not None and v < last - 1e-9):
                order_bad += 1
            g = secs(gap[1:]) if gap and gap.startswith("+") else None
            if g is not None and lead is not None and abs((v - lead) - g) > 0.0005:
                gap_bad += 1
            i_ = secs(itv[1:]) if itv and itv.startswith("+") else None
            if i_ is not None and last_pos == pos - 1 and abs((v - last) - i_) > 0.0005:
                interval_bad += 1
            last, last_pos = v, pos
            if lead is None and pos == 1:
                lead = v
    check("within every practice session a later place is never quicker, "
          "and no timed driver sits below an untimed one", order_bad == 0,
          f"{order_bad} rows out of order")
    check("every practice gap is the lap minus the leader's", gap_bad == 0,
          f"{gap_bad} gaps disagree")
    check("every practice interval is the lap minus the car ahead's",
          interval_bad == 0, f"{interval_bad} intervals disagree")

    # Sprint qualifying is knockout-shaped: the drivers with an SQ3 time
    # head the sheet, then those whose last time is SQ2, then SQ1, then
    # none; within SQ3 a later place is never quicker; and the gap is the
    # SQ3 lap minus the leader's. So a segment column shifted in the fetch,
    # or a time on the wrong driver, fails. One sheet is published out of
    # that shape and is declared as published: Miami 2026, where F1DB
    # classifies Alexander Albon 19th with an SQ2 time on the sheet. The
    # reason is published (LV-08): after the session his SQ1 lap was deleted
    # for exceeding track limits, and as that lap was what took him into SQ2,
    # his SQ2 times went with it and he was classified behind the drivers
    # eliminated in SQ1 (https://en.wikipedia.org/wiki/2026_Miami_Grand_Prix,
    # "Sprint qualifying report"). The sheet keeps the SQ2 lap the deletion
    # voided, so the row stays declared.
    SQ_SHAPE_EXCEPTIONS = {(2026, 4, "albon")}
    # And within each band the times run in order - SQ2 by the SQ2 lap, SQ1
    # by the SQ1 lap - so the half of a sheet below SQ3 is held too (second
    # review of #707). One sheet orders its SQ1 band otherwise, declared as
    # published: Spa 2023, where F1DB classifies Albon, Sargeant and Stroll
    # 12th to 14th with no SQ2 time, above Alonso's quicker SQ1 lap in 15th.
    # None of the four is an SQ1 eliminee (LV-08): all four went through to
    # SQ2 and set no time there, the segment being red-flagged after Stroll
    # crashed on his out-lap, so they hold SQ2's places and the band check
    # reads them as SQ1's only because no SQ2 lap is on the sheet
    # (https://en.wikipedia.org/wiki/2023_Belgian_Grand_Prix, "Sprint
    # shootout report", whose classification gives all four "No time" in
    # SQ2). Why they are ordered among themselves otherwise than by SQ1 lap
    # nothing this project can cite says, so the declaration stands.
    # Alonso alone is excepted, so the three above him are still held to
    # their own order - one row declared hides less than three.
    SQ_ORDER_EXCEPTIONS = {(2023, 12, "alonso")}
    sq_sheets = {}
    for yr, rnd, pos, driver, q1, q2, q3, gap, itv in con.execute(
            """SELECT r.year, r.round, q.position, q.driver_id, q.q1, q.q2, q.q3,
                      q.gap, q.interval
                 FROM sprint_qualifying q JOIN races r ON r.id = q.race_id
                WHERE q.position IS NOT NULL ORDER BY r.year, r.round, q.position"""):
        sq_sheets.setdefault((yr, rnd), []).append((pos, driver, q1, q2, q3, gap, itv))
    shape_bad, sq_order_bad, sq_gap_bad, sq_interval_bad, band_bad = [], 0, 0, 0, []
    for (yr, rnd), sheet in sq_sheets.items():
        seg = [3 if q3 else 2 if q2 else 1 if q1 else 0
               for _p, d, q1, q2, q3, _g, _i in sheet if (yr, rnd, d) not in SQ_SHAPE_EXCEPTIONS]
        if seg != sorted(seg, reverse=True):
            shape_bad.append(f"{yr} r{rnd}")
        top = [(p_, secs(q3), gap, itv) for p_, _d, _q1, _q2, q3, gap, itv in sheet if q3]
        last = last_pos = None
        for p_, v, gap, itv in top:
            if last is not None and v < last - 1e-9:
                sq_order_bad += 1
            g = secs(gap[1:]) if gap and gap.startswith("+") else None
            if g is not None and top[0][0] == 1 and abs((v - top[0][1]) - g) > 0.0005:
                sq_gap_bad += 1
            i_ = secs(itv[1:]) if itv and itv.startswith("+") else None
            if i_ is not None and last_pos == p_ - 1 and abs((v - last) - i_) > 0.0005:
                sq_interval_bad += 1
            last, last_pos = v, p_
        for band, col in ((2, 3), (1, 2)):
            last = None
            for row in sheet:
                d, q1, q2, q3 = row[1], row[2], row[3], row[4]
                if (yr, rnd, d) in SQ_SHAPE_EXCEPTIONS | SQ_ORDER_EXCEPTIONS:
                    continue
                if (3 if q3 else 2 if q2 else 1 if q1 else 0) != band:
                    continue
                v = secs(row[col])
                if last is not None and v < last - 1e-9:
                    band_bad.append(f"{yr} r{rnd} SQ{band} {d}")
                last = v
    check("every sprint qualifying sheet is knockout-shaped, SQ3 first",
          not shape_bad, ", ".join(shape_bad[:4]))
    check("within SQ3 a later place is never quicker", sq_order_bad == 0,
          f"{sq_order_bad} rows out of order")
    check("every sprint qualifying gap is the SQ3 lap minus the leader's",
          sq_gap_bad == 0, f"{sq_gap_bad} gaps disagree")
    check("every SQ3 interval is the lap minus the car ahead's",
          sq_interval_bad == 0, f"{sq_interval_bad} intervals disagree")
    check("within the SQ2 and SQ1 bands a later place is never quicker",
          not band_bad, ", ".join(band_bad[:4]))

    # The laps of the drivers who went through, which no band holds: every
    # SQ3 driver's SQ2 lap is quicker than every SQ2 eliminee's (the gaps
    # of #707's third review). Four drivers are published with an SQ2 lap
    # quicker than drivers who went through, and none of them was eliminated
    # in SQ2 (LV-08, AF-88): each went through to SQ3, set no time there and
    # is classified in SQ3's places - Alonso 9th at Qatar 2023, Leclerc 10th
    # at Austria 2024, Bearman 10th at Sao Paulo 2024, Hadjar 9th at
    # Singapore 2026. The Wikipedia article on each of those Grands Prix
    # gives the driver "No time" in SQ3 in its sprint qualifying
    # classification (2023_Qatar_Grand_Prix, 2024_Austrian_Grand_Prix,
    # 2024_S%C3%A3o_Paulo_Grand_Prix, 2026_Singapore_Grand_Prix). This check
    # reads a driver with no SQ3 lap as an SQ2 eliminee, so each is declared
    # as published, one row each, so the rest of each sheet is still held
    # (review of #712). Gasly, 10th at Singapore 2026 with no SQ3 time
    # either, has an SQ2 lap slower than every driver who went through, so
    # is not declared. Why each set no SQ3 time none of the four says.
    SQ_CUT_EXCEPTIONS = {(2023, 17, "alonso"), (2024, 11, "leclerc"), (2024, 21, "bearman"),
                         (2026, 17, "hadjar")}
    cut_bad = []
    for (yr, rnd), sheet in sq_sheets.items():
        through = [secs(q2) for _p, _d, _q1, q2, q3, _g, _i in sheet if q3 and q2]
        out = [secs(q2) for _p, d, _q1, q2, q3, _g, _i in sheet
               if q2 and not q3 and (yr, rnd, d) not in SQ_CUT_EXCEPTIONS]
        if through and out and max(through) > min(out) + 1e-9:
            cut_bad.append(f"{yr} r{rnd}")
    check("every SQ3 driver's SQ2 lap beats every SQ2 eliminee's",
          not cut_bad, ", ".join(cut_bad[:4]))

    # Who drove for whom, against a second table: a driver's team in practice
    # is their team in that weekend's race. The one exception is a real one,
    # declared: Nyck de Vries ran FP1 at Monza in 2022 for Aston Martin, and
    # raced there for Williams in Alexander Albon's place.
    PRACTICE_TEAM_EXCEPTIONS = {(2022, 16, "fp1", "nyck-de-vries"),
                                # Monza 1978: Harald Ertl ran an Ensign in
                                # pre-qualifying (DNPQ), then an ATS in
                                # qualifying (DNQ). race_entries keeps the
                                # ATS row (data/harvest.py SECOND_ENTRIES).
                                (1978, 14, "pre_qualifying", "harald-ertl")}
    # The check above reaches only drivers who raced. This one reaches every
    # row, the Friday drivers' included: a team in practice is a team entered
    # for that weekend - in the race, or in qualifying, which holds HRT at
    # Melbourne in 2011, outside 107% and so in no race. A weekend with
    # neither yet is one the refresh has caught mid-way, and is not held to
    # a list that does not exist.
    wrong = con.execute("""SELECT r.year, r.round, p.session, p.driver_id FROM practice p
        JOIN races r ON r.id = p.race_id
        WHERE (EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = p.race_id)
               OR EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = p.race_id))
          AND NOT EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = p.race_id
                          AND e.constructor_id = p.constructor_id)
          AND NOT EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = p.race_id
                          AND q.constructor_id = p.constructor_id)""").fetchall()
    check("every practice team was entered for that weekend", not wrong,
          ", ".join(f"{y} r{r} {s_} {d}" for y, r, s_, d in wrong[:4]))

    # Who holds which place in the two old sessions, against the race
    # records (review of #714): the checks above tie a place to its lap, not
    # a driver to the place. In pre-qualifying, nobody who failed it sits
    # above a driver who went through - "went through" being a qualifying
    # row that weekend, which is what going through means, rather than the
    # race result, which F1DB has got wrong: Caffi at the Hungaroring in 1991
    # was DNQ there with no qualifying row (review of #714), and Brancatelli
    # at Monaco in 1979 DNPQ with one, until F1DB v2026.21.0 corrected both
    # (AF-186, #1443). Any such contradiction is filed in `discrepancies`,
    # kind 'session-sheet' (PM-62, #716). One sheet is
    # published out of this order, declared as published: Mexico 1990, where
    # Moreno is 3rd with no qualifying row, above Suzuki, who went through -
    # disqualified in qualifying for a push start, which the race result
    # gives as DSQ and his 'session-sheet' row explains. And the warm-up was
    # run by the race's entrants: nobody on a warm-up sheet failed to
    # qualify.
    PREQUAL_ORDER_EXCEPTIONS = {(1990, 6, "moreno")}
    above = [k for k in con.execute("""
        WITH pq AS (SELECT p.race_id, p.position, p.driver_id,
                           EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = p.race_id
                                   AND q.driver_id = p.driver_id) AS through
                      FROM practice p
                     WHERE p.session = 'pre_qualifying' AND p.position IS NOT NULL)
        SELECT DISTINCT r.year, r.round, a.driver_id FROM pq a
          JOIN pq b ON b.race_id = a.race_id AND a.position < b.position
          JOIN races r ON r.id = a.race_id
         WHERE a.through = 0 AND b.through = 1""")
             if tuple(k) not in PREQUAL_ORDER_EXCEPTIONS]
    check("in pre-qualifying, nobody who failed it sits above a driver who went through",
          not above, ", ".join(f"{y} r{r} {d}" for y, r, d in above[:4]))
    # The declarations behind those words are rows a reader can find: each
    # one F1DB's race result and its sheets disagree on has its row (the key
    # is unique, so one), with the race result as stored, and the exception
    # above is one of them.
    # The sheets' reading is recomputed here, not read back: DNQ where he
    # has a qualifying row; with none, no result where a driver he sits
    # above went through, and DNPQ otherwise.
    sheet_rows, sheet_bad = {}, []
    for key, y, r, d, sv, dv, stored, want in con.execute("""
        SELECT x.key, r.year, r.round, e.driver_id, x.stored_value, x.derived_value,
               e.position_text,
               CASE WHEN EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = e.race_id
                                 AND q.driver_id = e.driver_id) THEN 'DNQ'
                    WHEN EXISTS (SELECT 1 FROM practice a JOIN practice b
                                   ON b.race_id = a.race_id AND b.session = a.session
                                  AND b.position > a.position
                                  WHERE a.race_id = e.race_id AND a.driver_id = e.driver_id
                                    AND a.session = 'pre_qualifying'
                                    AND EXISTS (SELECT 1 FROM qualifying q
                                                WHERE q.race_id = b.race_id
                                                  AND q.driver_id = b.driver_id))
                         THEN NULL
                    ELSE 'DNPQ' END
          FROM discrepancies x
          LEFT JOIN race_entries e ON CAST(e.race_id AS TEXT) || '|' || e.driver_id = x.row_key
          LEFT JOIN races r ON r.id = e.race_id
         WHERE x.kind = 'session-sheet' AND x.field != 'grid'""").fetchall():
        if d is None:
            sheet_bad.append(f"{key}: names no race entry")
            continue
        sheet_rows[(y, r, d)] = sv
        if sv != stored:
            sheet_bad.append(f"{y} r{r} {d}: row holds {sv!r}, the race result {stored!r}")
        if dv != want:
            sheet_bad.append(f"{y} r{r} {d}: row reads the sheets as {dv!r}, they give {want!r}")
    sheet_bad += sorted(f"{y} r{r} {d}: declared and filed differ" for (y, r, d) in
                        set(harvest_module().SESSION_SHEET_DISAGREEMENTS) ^ set(sheet_rows))
    sheet_bad += [f"{y} r{r} {d}: no session-sheet row"
                  for y, r, d in PREQUAL_ORDER_EXCEPTIONS if (y, r, d) not in sheet_rows]
    check("every race result F1DB's sheets contradict is filed, as stored",
          not sheet_bad, "; ".join(sheet_bad[:4]))
    # The same kind about a grid (PD-45). The check above reads every other
    # row of the kind; these are held here. Each declared one is filed, the
    # stored value the entry's grid and the other its qualifying place, both
    # read from the rows rather than from the declaration.
    grid_rows = {(y, r, d): (sv, dv, str(g), str(q)) for y, r, d, sv, dv, g, q in
                 con.execute("""SELECT r.year, r.round, e.driver_id,
                        x.stored_value, x.derived_value, e.grid, q.position
          FROM discrepancies x
          LEFT JOIN race_entries e ON CAST(e.race_id AS TEXT) || '|' || e.driver_id = x.row_key
          LEFT JOIN races r ON r.id = e.race_id
          LEFT JOIN qualifying q ON q.race_id = e.race_id AND q.driver_id = e.driver_id
         WHERE x.kind = 'session-sheet' AND x.field = 'grid'""")}
    grid_bad = [f"{y} r{r} {d}: filed {sv} against {dv}, the rows give {g} and {q}"
                for (y, r, d), (sv, dv, g, q) in grid_rows.items()
                if (sv, dv) != (g, q) or g == q]
    grid_bad += [f"{y} r{r} {d}: declared and filed differ" for y, r, d in
                 set(harvest_module().GRID_SHEET_DISAGREEMENTS) ^ set(grid_rows)]
    check("every declared grid F1DB's sheets give differently is filed, as stored",
          not grid_bad, "; ".join(sorted(grid_bad)[:4]))
    not_entrants = con.execute("""SELECT COUNT(*) FROM practice p
        LEFT JOIN race_entries e ON e.race_id = p.race_id AND e.driver_id = p.driver_id
        WHERE p.session = 'warm_up'
          AND (e.id IS NULL OR e.position_text IN ('DNQ', 'DNPQ', 'EX', 'DNP'))""").fetchone()[0]
    check("everyone on a warm-up sheet qualified for that race", not_entrants == 0,
          f"{not_entrants} rows")

    # How many cars a team ran: no more than it entered in the race, and
    # one more in FP1 and FP2 in 2004-2006, when a team could run a third
    # car on Friday - the sheets show it on no Saturday (review of #712).
    # Two sessions are published otherwise and are declared as published:
    # Spa 2014 FP1, Force India with three drivers on the sheet and two race
    # entries, and Melbourne 2024 FP1, Williams with two drivers and one
    # race entry. A team with no race entry is not capped, which is the
    # Friday case - the race not yet run - and HRT at Melbourne 2011, in
    # qualifying and no race.
    CARS_EXCEPTIONS = {(2014, 13, "fp1", "force-india"), (2024, 3, "fp1", "williams")}
    over = [k for k in con.execute("""SELECT r.year, r.round, p.session, p.constructor_id
        FROM practice p JOIN races r ON r.id = p.race_id
        GROUP BY p.race_id, p.session, p.constructor_id
        HAVING (SELECT COUNT(*) FROM race_entries e WHERE e.race_id = p.race_id
                AND e.constructor_id = p.constructor_id) > 0
           AND COUNT(*) > (SELECT COUNT(*) FROM race_entries e WHERE e.race_id = p.race_id
                           AND e.constructor_id = p.constructor_id)
                          + (CASE WHEN r.year BETWEEN 2004 AND 2006
                                  AND p.session IN ('fp1', 'fp2') THEN 1 ELSE 0 END)""")
            if tuple(k) not in CARS_EXCEPTIONS]
    check("no team ran more cars in a practice session than it entered",
          not over, ", ".join(f"{y} r{r} {s_} {c}" for y, r, s_, c in over[:4]))

    # One number per car in a session, and a driver who also qualified that
    # weekend carries their qualifying number - except three who are on
    # Friday's sheets under one number and the qualifying sheet under
    # another, declared as published session by session so their Saturday
    # rows are still held (review of #712): Glock (Canada 2004, FP1 and
    # FP2), Zonta (USA 2005, FP1 and FP2) and de Vries (Monza 2022, FP1, for
    # Aston Martin; Williams after).
    repeated = con.execute("""SELECT COUNT(*) FROM (SELECT 1 FROM practice
        WHERE driver_number IS NOT NULL GROUP BY race_id, session, driver_number
        HAVING COUNT(*) > 1)""").fetchone()[0]
    check("no two drivers carry one number in a practice session", repeated == 0,
          f"{repeated} sessions")
    NUMBER_EXCEPTIONS = {(2004, 8, "fp1", "glock"), (2004, 8, "fp2", "glock"),
                         (2005, 9, "fp1", "ricardo-zonta"), (2005, 9, "fp2", "ricardo-zonta"),
                         (2022, 16, "fp1", "nyck-de-vries"),
                         # Ertl's Ensign number in pre-qualifying (DNPQ), his ATS one in qualifying.
                         (1978, 14, "pre_qualifying", "harald-ertl")}
    renumbered = [k for k in con.execute("""SELECT r.year, r.round, p.session, p.driver_id
        FROM practice p JOIN races r ON r.id = p.race_id
        JOIN qualifying q ON q.race_id = p.race_id AND q.driver_id = p.driver_id
        WHERE p.driver_number IS NOT q.driver_number""") if tuple(k) not in NUMBER_EXCEPTIONS]
    check("a driver's practice number is their qualifying number that weekend",
          not renumbered, ", ".join(f"{y} r{r} {s_} {d}" for y, r, s_, d in renumbered[:4]))

    # Laps: F1DB holds them from 1994, and a timed lap means at least one.
    no_laps = con.execute("""SELECT COUNT(*) FROM practice p JOIN races r ON r.id = p.race_id
        WHERE r.year >= 1994 AND p.time IS NOT NULL AND (p.laps IS NULL OR p.laps < 1)""").fetchone()[0]
    check("every timed practice row from 1994 ran at least one lap", no_laps == 0,
          f"{no_laps} rows")
    # Qualifying is held to the race the same way (PM-89), NULL included: a
    # qualifying row with no constructor beside a race entry with one is a
    # disagreement too. One is declared. At the 1950 Indianapolis 500 F1DB
    # enters Fred Agabashian twice: first in Henry Banks's Maserati, a
    # shared drive, then in his own Kurtis Kraft, which he qualified second
    # and in which F1DB's qualifying sheet places him. race_entries keeps the
    # first row's car (data/harvest.py SECOND_ENTRIES, which leaves out a make
    # the register does not hold), and fills that row's empty grid, laps and
    # retirement from the Kurtis Kraft's; qualifying names Kurtis Kraft, which
    # the register does not hold, so its row has no constructor. Neither
    # constructor contradicts F1DB: each is the car of the row it came from.
    QUALIFYING_TEAM_EXCEPTIONS = {(1950, 3, "qualifying", "agabashian")}
    differ = {}
    for t, sess, declared in (("practice", "p.session", PRACTICE_TEAM_EXCEPTIONS),
                              ("sprint_qualifying", "'sq'", PRACTICE_TEAM_EXCEPTIONS),
                              ("qualifying", "'qualifying'", QUALIFYING_TEAM_EXCEPTIONS)):
        differ[t] = [tuple(k) for k in con.execute(f"""SELECT r.year, r.round, {sess}, p.driver_id
            FROM {t} p JOIN races r ON r.id = p.race_id
            JOIN race_entries e ON e.race_id = p.race_id AND e.driver_id = p.driver_id
            WHERE p.constructor_id IS NOT e.constructor_id""")]
        wrong = [k for k in differ[t] if k not in declared]
        check(f"every {t} driver's team is their team in that weekend's race",
              not wrong, ", ".join(f"{y} r{r} {s_} {d}" for y, r, s_, d in wrong[:4]))
    stale = sorted(QUALIFYING_TEAM_EXCEPTIONS - set(differ["qualifying"]))
    check("every declared qualifying team exception is one the data still holds",
          not stale, ", ".join(f"{y} r{r} {d}" for y, r, _s, d in stale))

    bad = con.execute("""SELECT COUNT(DISTINCT q.race_id) FROM sprint_qualifying q
        JOIN races r ON r.id = q.race_id WHERE r.sprint != 1""").fetchone()[0]
    check("sprint qualifying is held only on a sprint weekend", bad == 0,
          f"{bad} races")

    # Where the weekend has a timetable, a practice session the timetable does
    # not hold is one of two sources wrong about the weekend - a sprint
    # weekend has no FP2 or FP3.
    bad = con.execute("""SELECT COUNT(*) FROM (SELECT DISTINCT p.race_id, p.session
        FROM practice p WHERE EXISTS (SELECT 1 FROM sessions s WHERE s.race_id = p.race_id)
        AND NOT EXISTS (SELECT 1 FROM sessions s WHERE s.race_id = p.race_id
                        AND s.kind = p.session))""").fetchone()[0]
    check("every practice session on a timetabled weekend is on its timetable",
          bad == 0, f"{bad} sessions")

    # The flag is the fact it names, both ways round.
    wrong = con.execute("""SELECT id FROM drivers WHERE practice_only !=
        CASE WHEN NOT EXISTS (SELECT 1 FROM race_entries e WHERE e.driver_id = drivers.id)
              AND NOT EXISTS (SELECT 1 FROM qualifying q0 WHERE q0.driver_id = drivers.id)
              AND (EXISTS (SELECT 1 FROM practice p WHERE p.driver_id = drivers.id)
                   OR EXISTS (SELECT 1 FROM sprint_qualifying q WHERE q.driver_id = drivers.id))
             THEN 1 ELSE 0 END""").fetchall()
    check("practice_only is exactly the drivers with a practice session, no race entry and no qualifying row",
          not wrong, ", ".join(r[0] for r in wrong[:5]))
    bad = con.execute("""SELECT COUNT(*) FROM drivers
        WHERE practice_only = 1 AND status = 'active'""").fetchone()[0]
    check("no practice-only driver is held active", bad == 0, f"{bad} drivers")
    # A status describes a racing career (CR-110), so its absence means one
    # thing: a living driver with no race entry. Susie Wolff is the one typed
    # otherwise: her row in data/drivers.py says retired.
    blank = [r[0] for r in con.execute("""SELECT id FROM drivers d
        WHERE status IS NULL AND EXISTS
              (SELECT 1 FROM race_entries e WHERE e.driver_id = d.id)
        ORDER BY id""")]
    check("every driver with a race entry has a status", not blank,
          f"{len(blank)}: " + ", ".join(blank[:6]))
    typed = {r[0] for r in con.execute("""SELECT id FROM drivers
        WHERE practice_only = 1 AND died IS NULL AND status IS NOT NULL""")}
    check("a living practice-only driver has no status, but for the one declared",
          typed == {"wolff-s"}, ", ".join(sorted(typed ^ {"wolff-s"})))



@section('TIMING AND RADIO')
def timing_and_radio():
    for t in ("race_timing", "laps", "stints", "pit_stops",
              "race_control_messages", "team_radio"):
        n_ = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  [info] {t:<22} {n_} rows")
    # These tables are filled by tools/fastf1_load.py, which needs network access.
    # Every check below holds whether they are empty or full.
    bad = con.execute("""SELECT COUNT(*) FROM laps l WHERE NOT EXISTS
        (SELECT 1 FROM races r WHERE r.id = l.race_id)""").fetchone()[0]
    check("every lap belongs to a race", bad == 0, f"{bad} orphans")
    bad = con.execute("""SELECT COUNT(*) FROM laps
        WHERE lap_seconds IS NOT NULL AND lap_seconds <= 0""").fetchone()[0]
    check("lap times are positive", bad == 0, f"{bad} at or below zero")

    # A lap over fifteen minutes is not implausible, it is a red flag: the
    # suspension is recorded inside the lap it happened on. The 2011 Canadian
    # Grand Prix, the longest race in the sport's history, has a lap 25 of two
    # hours and five minutes. What WOULD be implausible is a driver having many
    # of them in one race, because that would mean the race was stopped more
    # times than any race ever has been.
    worst = con.execute("""SELECT MAX(n) FROM (SELECT COUNT(*) n FROM laps
        WHERE lap_seconds > 900 GROUP BY race_id, driver_key)""").fetchone()[0] or 0
    check("no driver has more long laps than a race has had red flags",
          worst <= 4, f"one driver has {worst} laps over 15 minutes in one race")
    longr = con.execute("""SELECT COUNT(DISTINCT race_id) FROM laps
        WHERE lap_seconds > 900""").fetchone()[0]
    if longr:
        print(f"  [info] {longr} races contain a lap over 15 minutes; every one "
              f"is a red flag recorded inside the lap it interrupted")

    # Each source reaches back as far as it reaches and no further. FastF1 reads
    # the F1 live timing API, which begins in 2018 and for which nothing earlier
    # exists. Jolpica's dump has per-lap times from 1996 - twenty-two seasons
    # further back - and pit stops from 2011.
    for src, first, what in (("fastf1", 2018, "the live timing API"),
                             ("jolpica", 1996, "Jolpica's dump")):
        bad = con.execute("""SELECT COUNT(*) FROM laps l JOIN races r
            ON r.id = l.race_id WHERE l.source = ? AND r.year < ?""",
            (src, first)).fetchone()[0]
        check(f"no {src} lap predates {first}, where {what} starts", bad == 0,
              f"{bad} rows")
    bad = con.execute("""SELECT COUNT(*) FROM pit_stops p JOIN races r
        ON r.id = p.race_id WHERE p.source = 'jolpica' AND r.year < 2011"""
        ).fetchone()[0]
    check("no jolpica pit stop predates 2011", bad == 0, f"{bad} rows")

    # Where two independent sources cover the same race, they must agree about
    # how many laps each driver ran. This is the reason both are allowed to hold
    # the same race rather than one overwriting the other.
    disagree = con.execute("""
        SELECT COUNT(*) FROM (
            SELECT l.race_id, l.driver_id
            FROM laps l WHERE l.driver_id IS NOT NULL
            GROUP BY l.race_id, l.driver_id
            HAVING COUNT(DISTINCT l.source) > 1
               AND COUNT(*) FILTER (WHERE l.source = 'fastf1')
                 <> COUNT(*) FILTER (WHERE l.source = 'jolpica'))""").fetchone()[0]
    check("where two sources hold the same race they agree on the lap count",
          disagree == 0, f"{disagree} driver-races differ")
    both = con.execute("""SELECT COUNT(*) FROM (SELECT race_id FROM laps
        GROUP BY race_id HAVING COUNT(DISTINCT source) > 1)""").fetchone()[0]
    print(f"  [info] {both} races are covered by both FastF1 and Jolpica and can "
          f"be compared lap for lap")

    # The strongest thing the lap data does: it re-derives a fact this database
    # already holds, by a route that shares nothing with how it was established.
    #
    # race_entries.fastest_lap came from the Wikipedia pole and fastest-lap
    # harvest. The laps came from Jolpica's dump. Take the quickest lap each
    # source FLAGS as an entry's fastest, and the driver it names must be the
    # driver already stored.
    #
    # Use the flag, not the raw minimum. At the 2021 Portuguese Grand Prix
    # Verstappen's 1:19.849 is the quickest time in the file and Bottas's
    # 1:19.865 is the one flagged - because Verstappen's was struck for track
    # limits. Ranking on time alone reports five disagreements, all of which are
    # this. Ranking on the flag reports none.
    fl_bad = con.execute("""
        WITH flagged AS (
            SELECT race_id, driver_id, lap_seconds,
                   ROW_NUMBER() OVER (PARTITION BY race_id ORDER BY lap_seconds) rn
            FROM laps WHERE is_fastest_lap = 1 AND lap_seconds IS NOT NULL
                        AND driver_id IS NOT NULL)
        SELECT r.year, r.name_used, f.driver_id, e.driver_id
        FROM flagged f JOIN races r ON r.id = f.race_id
        JOIN race_entries e ON e.race_id = f.race_id AND e.fastest_lap = 1
        WHERE f.rn = 1 AND f.driver_id <> e.driver_id
        ORDER BY r.year""").fetchall()
    # Exactly the population the check above compares - same three conditions.
    # Counting a wider one would let the "they agree on all of them" line below
    # include races the check never looked at, and that line is quoted in the
    # README and the build notes.
    fl_n = con.execute("""SELECT COUNT(DISTINCT l.race_id) FROM laps l
        JOIN race_entries e ON e.race_id = l.race_id AND e.fastest_lap = 1
        WHERE l.is_fastest_lap = 1 AND l.lap_seconds IS NOT NULL
          AND l.driver_id IS NOT NULL""").fetchone()[0]
    flagged = {tuple(r) for r in con.execute("""SELECT race_id, driver_id FROM laps
        WHERE is_fastest_lap = 1 AND lap_seconds IS NOT NULL""")}
    check("the fastest lap derived from lap times matches the one already stored",
          not fl_bad,
          "; ".join(f"{r[0]} {r[1]}: laps say {r[2]}, stored {r[3]}"
                    for r in fl_bad[:5]),
          covers={"race_entries.fastest_lap.vs_lap_times": {
              i for i, rid, d in con.execute("""SELECT id, race_id, driver_id
                  FROM race_entries WHERE fastest_lap = 1""") if (rid, d) in flagged}})
    if fl_n:
        print(f"  [info] {fl_n} races have both a stored fastest-lap setter and "
              f"per-lap times; the two agree on all of them")
    bad = con.execute("""SELECT COUNT(*) FROM stints
        WHERE lap_end IS NOT NULL AND lap_start IS NOT NULL AND lap_end < lap_start"""
        ).fetchone()[0]
    check("stints run forwards", bad == 0, f"{bad} reversed")
    bad = con.execute("""SELECT COUNT(*) FROM team_radio
        WHERE notable = 0 AND audio_url IS NULL AND transcript IS NULL""").fetchone()[0]
    check("every radio row has a clip or a transcript", bad == 0, f"{bad} empty")
    bad = con.execute("""SELECT COUNT(*) FROM race_timing t WHERE
        (t.pole_seconds IS NOT NULL AND t.fastest_lap_seconds IS NOT NULL
         AND t.fastest_lap_seconds < t.pole_seconds * 0.9)""").fetchone()[0]
    check("a race fastest lap is not wildly quicker than pole", bad == 0, f"{bad} suspect")


@section('CIRCUITS AND VENUES')
def circuits_and_venues():
    n, nul = con.execute(
        "SELECT COUNT(*), SUM(circuit_id IS NULL) FROM races").fetchone()
    check("every race has a circuit", nul == 0, f"{nul} of {n} races with no circuit")

    # The authored first_gp/last_gp on a circuit must agree with the race records.
    # last_gp NULL means "still in use", so the last race there must be recent.
    bad = []
    for r in con.execute("""SELECT c.id, c.first_gp, c.last_gp,
            MIN(r.year) mn, MAX(r.year) mx, COUNT(r.id) n
        FROM circuits c LEFT JOIN races r ON r.circuit_id = c.id
        GROUP BY c.id ORDER BY c.id"""):
        # races here include rounds already on a published calendar
        if r["n"] == 0:
            if r["first_gp"] is not None or r["last_gp"] is not None:
                bad.append(f"{r['id']}: no races but dated {r['first_gp']}-{r['last_gp']}")
            continue
        if r["first_gp"] != r["mn"]:
            bad.append(f"{r['id']}: first_gp {r['first_gp']} vs first race {r['mn']}")
        # Open-ended means still in use: on this season's calendar or the
        # previous one. Counted back from the season being run, not from a
        # typed year that would have quietly let a lapsed venue stay open
        # (CR-07).
        if r["last_gp"] is None and r["mx"] < season_in_progress() - 1:
            bad.append(f"{r['id']}: open-ended but last race {r['mx']}")
        if r["last_gp"] is not None and r["last_gp"] != r["mx"]:
            bad.append(f"{r['id']}: last_gp {r['last_gp']} vs last race {r['mx']}")
    check("circuit first/last GP agree with the race records", not bad, "; ".join(bad))

    bad = con.execute("""SELECT COUNT(*) FROM circuits c WHERE c.gp_count !=
        (SELECT COUNT(*) FROM races r WHERE r.circuit_id = c.id
                                      AND r.status = 'completed')""").fetchone()[0]
    held_at = Counter(c for (c,) in con.execute(
        "SELECT circuit_id FROM races WHERE status = 'completed'"))
    check("circuits.gp_count equals the races held there", bad == 0, f"{bad} wrong",
          covers={"circuits.gp_count.sum": {
              i for i, n_gp in con.execute("SELECT id, gp_count FROM circuits")
              if n_gp == held_at[i]}})

    held, sched = con.execute("""SELECT SUM(gp_count),
        (SELECT COUNT(*) FROM races WHERE status != 'completed') FROM circuits""").fetchone()
    check("circuit race counts sum to the race table", held + sched == n,
          f"{held} held + {sched} scheduled vs {n} races")

    # CR-111 (#1184): a circuit formula1.com describes cites its page for the
    # latest season whose calendar it was on when read, which the length was
    # read against, and the rest the revision of their article read for
    # theirs (CR-130, #1437). Read from the data module rather than the row,
    # so a build that copied the wrong page is caught, and the page is held to the race
    # records: to a season whose calendar holds the circuit and that has
    # begun, and, where that season's sessions cite a page for the weekend,
    # to that page, so a slug naming another circuit fails. Sessions are held
    # for 2026 alone, so a page of an earlier season has its slug unchecked
    # here; its length is still held to F1DB's below. Not to the latest
    # season, which a refresh moves on without a page being read again.
    from data import circuits as C
    from urllib.parse import unquote
    race_page = re.compile(r"^https://www\.formula1\.com/en/racing/(\d{4})/[a-z-]+$")
    revision = re.compile(r"^https://en\.wikipedia\.org/w/index\.php\?title=([^&]+)&oldid=\d+$")
    f1com = {i for (i,) in con.execute(
        "SELECT id FROM source_registry WHERE domains = 'formula1.com'")}
    # The per-circuit articles' entry: the one the layout timelines declare.
    articles_id = con.execute("SELECT source_id FROM table_provenance "
                              "WHERE tbl = 'circuit_layouts'").fetchone()[0]
    listed = {a for (a,) in con.execute(
        "SELECT DISTINCT article FROM circuits WHERE article IS NOT NULL")}
    from_2019 = {cid for (cid,) in con.execute(
        "SELECT DISTINCT circuit_id FROM races WHERE year >= 2019")}
    bad, on_article = [], set()
    for r in con.execute("SELECT id, source, source_id, article FROM circuits ORDER BY id"):
        cid, src = r["id"], r["source"]
        given = C.CIRCUIT_SOURCES.get(cid)
        if given is None:
            bad.append(f"{cid}: cites {src}, which data/circuits.py does not give it")
            continue
        w = revision.match(given)
        if w:
            # The article the list links for the circuit, or for the
            # Sudschleife, which it does not list, one it links for another.
            title = unquote(w.group(1)).replace("_", " ")
            on_article.add(cid)
            if src != given or r["source_id"] != articles_id:
                bad.append(f"{cid}: cites {src} (source {r['source_id']}), not {given}")
            elif title != r["article"] and (r["article"] is not None or title not in listed):
                bad.append(f"{cid}: cites the article {title!r}, not its own {r['article']!r}")
            elif cid in from_2019:
                bad.append(f"{cid}: raced from 2019, which formula1.com describes, "
                           f"but cites its article")
            continue
        m = race_page.match(given)
        if src != given or not m or r["source_id"] not in f1com:
            bad.append(f"{cid}: cites {src} (source {r['source_id']}), not {given}")
            continue
        year = int(m.group(1))
        if year > season_in_progress() or not con.execute(
                "SELECT 1 FROM races WHERE circuit_id = ? AND year = ?",
                (cid, year)).fetchone():
            bad.append(f"{cid}: cites the {year} page, a season whose calendar "
                       f"does not hold it or that has not begun")
            continue
        weekend = {s for (s,) in con.execute("""SELECT DISTINCT s.source FROM sessions s
            JOIN races x ON x.id = s.race_id WHERE x.circuit_id = ? AND x.year = ?""",
            (cid, year))}
        if weekend and given not in weekend:
            bad.append(f"{cid}: cites {given}, its {year} sessions cite {sorted(weekend)}")
    # The layout each article row was read for, and the rows whose article
    # gives no figure the register keeps instead, are declared for those
    # rows and no others.
    bad += [f"{cid}: ARTICLE_LAYOUTS names it, but it does not cite its article"
            for cid in sorted(set(C.ARTICLE_LAYOUTS) - on_article)]
    bad += [f"{cid}: cites its article, but ARTICLE_LAYOUTS names no layout read"
            for cid in sorted(on_article - set(C.ARTICLE_LAYOUTS))]
    bad += [f"{cid}: NOT_ON_PAGE names it, but it does not cite its article"
            for cid in sorted(set(C.NOT_ON_PAGE) - on_article)]
    check("every circuit cites the page it was read against: formula1.com's race page "
          "from 2019, its article before", not bad, "; ".join(bad[:4]))
    # The pattern resolving those revisions to the per-circuit articles takes
    # any article's revision, so no other table may cite one that way.
    stray = []
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                            "AND name <> 'circuits'"):
        if "source" not in [c[1] for c in con.execute(f'PRAGMA table_info("{t}")')]:
            continue
        stray += [f"{t}: {v}" for (v,) in con.execute(
            f'SELECT DISTINCT source FROM "{t}" WHERE source IS NOT NULL')
            if revision.match(v) and "title=List_of_Formula_One_circuits&" not in v]
    check("no table but circuits cites an article revision the circuit pattern resolves",
          not stray, "; ".join(stray[:4]))
    print(f"  [info] {len(C.CIRCUIT_SOURCES) - len(on_article)} circuits cite their "
          f"formula1.com race page; {len(on_article)} the revision of their article")

    # The length on a row citing a race page, against F1DB's for the layout
    # the circuit's latest completed race ran: two sources, measured apart.
    # All 33 agreed within 2 metres when read, and the three figures the
    # pages replaced were 8 to 58 metres out.
    # The latest completed race is found first and its outline joined after,
    # so a layout with no outline fails rather than an older race's standing
    # in. A failure after a refresh may mean F1DB has a newer layout than the
    # page was read for: read the page again before deciding which is wrong.
    bad, measured = [], {}
    cites = dict(con.execute("SELECT id, source_id FROM circuits").fetchall())
    for cid in sorted(set(C.CIRCUIT_SOURCES) - on_article):
        row = con.execute("""SELECT c.length_km, o.length_km FROM circuits c
            JOIN (SELECT f1db_layout_id FROM races WHERE circuit_id = ?
                  AND status = 'completed' ORDER BY year DESC, round DESC LIMIT 1) r
            LEFT JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
            WHERE c.id = ?""", (cid, cid)).fetchone()
        if row is None or row[1] is None or abs(row[0] - row[1]) > 0.005:
            bad.append(f"{cid}: {row[0] if row else '?'} km against F1DB's "
                       f"{row[1] if row and row[1] is not None else 'nothing'} "
                       f"- read the page again, or record the disagreement")
        else:
            measured.setdefault(cites[cid], set()).add(cid)
    check("every length read from a formula1.com race page is F1DB's within 5 metres",
          not bad, "; ".join(bad[:4]),
          covers={"circuits.length_km.weekend_page_vs_f1db": measured.get(5, ()),
                  "circuits.length_km.official_page_vs_f1db": measured.get(3, ())})

    # Where a circuit has layout rows at all, they must form a complete,
    # non-overlapping timeline of the configurations used for championship races.
    bad = con.execute("""SELECT COUNT(*) FROM circuit_layouts a
        JOIN circuit_layouts b ON a.circuit_id = b.circuit_id AND a.id < b.id
        WHERE a.by_year = 1 AND b.by_year = 1
          AND a.from_year <= COALESCE(b.to_year, 9999)
          AND b.from_year <= COALESCE(a.to_year, 9999)""").fetchone()[0]
    check("the by-year layout timelines do not overlap", bad == 0,
          f"{bad} overlapping pairs")

    bad = con.execute("""SELECT r.year, r.round, r.circuit_id FROM races r
        WHERE r.circuit_id IN (SELECT circuit_id FROM circuit_layouts)
          AND NOT EXISTS (SELECT 1 FROM circuit_layouts l
              WHERE l.circuit_id = r.circuit_id AND l.by_year = 1
                AND r.year >= l.from_year
                AND (l.to_year IS NULL OR r.year <= l.to_year))""").fetchall()
    check("every race at a multi-layout circuit falls in the timeline", not bad,
          "; ".join(f"{r['year']} r{r['round']} {r['circuit_id']}" for r in bad[:6]))

    # Every race must resolve to exactly one layout, whether by its override key
    # or by the timeline. v_race_venues would silently duplicate a race otherwise.
    dup = con.execute("""SELECT COUNT(*) FROM (SELECT race_id FROM v_race_venues
        GROUP BY race_id HAVING COUNT(*) > 1)""").fetchone()[0]
    check("v_race_venues returns one row per race", dup == 0, f"{dup} duplicated")
    check("v_race_venues covers every race",
          con.execute("SELECT COUNT(*) FROM v_race_venues").fetchone()[0] == n)
    # A figure the layout does not hold is NULL in the view (CR-119). It fell
    # back to the circuit's current one, so Silverstone's 1950 race read 18
    # turns "as raced". The layout is found here from the race, not read back
    # from the view.
    as_raced, blank, bad = 0, 0, []
    for y, rd, cid, key, fig, km, turns in con.execute("""SELECT r.year, r.round,
            r.circuit_id, r.layout_key, v.figures, v.length_km, v.turns
            FROM races r JOIN v_race_venues v ON v.race_id = r.id""").fetchall():
        held = con.execute("""SELECT length_km, turns FROM circuit_layouts
            WHERE circuit_id = ? AND CASE WHEN ? IS NOT NULL THEN layout_key = ?
              ELSE by_year = 1 AND ? BETWEEN from_year AND COALESCE(to_year, 9999) END""",
            (cid, key, key, y)).fetchone()
        if (fig == "as raced") != (held is not None):
            bad.append(f"{y} r{rd}: {fig!r}, layout {held and tuple(held)}")
        elif held is not None:
            as_raced += 1
            blank += None in tuple(held)
            if (km, turns) != tuple(held):
                bad.append(f"{y} r{rd}: {km} km, {turns} turns; the layout {tuple(held)}")
    check("every figure v_race_venues gives as raced is the layout's own, and blank where "
          "the layout holds none", as_raced > 0 and not bad, "; ".join(bad[:4]))
    print(f"  [info] {as_raced} races read as raced, {blank} of them with a figure the "
          f"layout does not hold")

    bad = con.execute("""SELECT circuit_id, layout_key FROM circuit_layouts l
        WHERE by_year = 0 AND NOT EXISTS (SELECT 1 FROM races r
            WHERE r.circuit_id = l.circuit_id AND r.layout_key = l.layout_key)""").fetchall()
    check("every one-off layout is claimed by a race", not bad,
          "; ".join(f"{r[0]}:{r[1]}" for r in bad))

    bad = con.execute("""SELECT COUNT(*) FROM races r WHERE r.layout_key IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM circuit_layouts l
            WHERE l.circuit_id = r.circuit_id AND l.layout_key = r.layout_key)""").fetchone()[0]
    check("every race layout override resolves", bad == 0, f"{bad} dangling")

    bad = con.execute("""SELECT COUNT(*) FROM circuit_layouts l WHERE by_year = 1
        AND NOT EXISTS (SELECT 1 FROM races r WHERE r.circuit_id = l.circuit_id
           AND r.year >= l.from_year
           AND (l.to_year IS NULL OR r.year <= l.to_year))""").fetchone()[0]
    warn("every layout hosted at least one championship race", bad == 0,
         f"{bad} unused layouts")

    # --- the F1DB outlines (AF-03). A drawing of every layout, keyed by
    # F1DB's id, with circuit_id derived in build.py from the races that ran
    # it. The trace in circuit_geometry is a different fact and is not
    # compared with it; F1DB's length for the layout is compared with the
    # register's, below, because that is what catches the wrong layout. The
    # path goes into an attribute on every page that draws it, so its syntax
    # is checked here as well as at the fetch.
    completed, undrawn = con.execute("""SELECT COUNT(*), SUM(f1db_layout_id IS NULL)
        FROM races WHERE status = 'completed'""").fetchone()
    check("every completed race names the F1DB layout it ran", not undrawn,
          f"{undrawn} of {completed} without one")
    sched, sched_undrawn = con.execute("""SELECT COUNT(*), SUM(f1db_layout_id IS NULL)
        FROM races WHERE status != 'completed'""").fetchone()
    warn("every scheduled race names the F1DB layout it will run", not sched_undrawn,
         f"{sched_undrawn} of {sched} without one; F1DB publishes a round's layout "
         f"with its calendar, so this closes on a refresh")
    bad = con.execute("""SELECT COUNT(*) FROM races r JOIN circuit_outlines o
        ON o.f1db_layout_id = r.f1db_layout_id WHERE o.circuit_id <> r.circuit_id""").fetchone()[0]
    check("no race is drawn with another circuit's outline", bad == 0, f"{bad} races")
    bad = con.execute("""SELECT COUNT(*) FROM circuit_layouts l JOIN circuit_outlines o
        ON o.f1db_layout_id = l.f1db_layout_id WHERE o.circuit_id <> l.circuit_id""").fetchone()[0]
    check("no layout is drawn with another circuit's outline", bad == 0, f"{bad} layouts")
    paths = con.execute("SELECT f1db_layout_id, path FROM circuit_outlines").fetchall()
    bad = [lid for lid, d in paths if not re.fullmatch(harvest_module().SVG_PATH_DATA, d or "")]
    check("every outline is SVG path data and nothing else", not bad, ", ".join(bad[:5]))
    # A path is stored bare, and one F1DB asset positioned its path with a
    # transform on the element: stored as written it drew an empty, credited
    # figure on two pages, and no check saw it (PR #273). The fetch applies
    # the translate; this is where a drawing that landed outside its box
    # would show.
    bad = [lid for lid, d in paths if not harvest_module().svg_path_in_box(d or "")]
    check("every outline lies inside its 500-unit box", not bad, ", ".join(bad[:5]))
    bad = con.execute("""SELECT COUNT(*) FROM circuits c WHERE EXISTS
        (SELECT 1 FROM races r WHERE r.circuit_id = c.id) AND NOT EXISTS
        (SELECT 1 FROM circuit_outlines o WHERE o.circuit_id = c.id)""").fetchone()[0]
    check("every circuit that has hosted a race has an outline", bad == 0,
          f"{bad} circuits without one")
    bad = con.execute("""SELECT COUNT(*) FROM circuit_outlines o WHERE NOT EXISTS
        (SELECT 1 FROM races r WHERE r.f1db_layout_id = o.f1db_layout_id)""").fetchone()[0]
    check("every outline was run by a race here", bad == 0, f"{bad} outlines")
    # DA-22: what lets circuit_outlines stand as the key to F1DB's circuits,
    # in place of a column on `circuits`. The other way round is not so:
    # F1DB's nurburgring is more than one circuit here.
    bad = [f"{r[0]}: {r[1]}" for r in con.execute("""SELECT circuit_id,
        GROUP_CONCAT(DISTINCT f1db_circuit_id) FROM circuit_outlines
        GROUP BY circuit_id HAVING COUNT(DISTINCT f1db_circuit_id) > 1""")]
    check("no circuit's outlines are from two F1DB circuits", not bad, "; ".join(bad[:4]))
    # The wrong layout of the right circuit passes everything above: one
    # race_layouts.txt row moved from spa-francorchamps-1 to -4 built clean
    # and drew the 7 km Spa for 1955 (PR #273's review). Where the register
    # knows the length actually raced - v_race_venues, figures = 'as raced' -
    # F1DB's figure for the layout the race names must agree with it. 483
    # races today, the worst 0.087 km apart (Interlagos 7.960 v 7.873), so
    # 0.15 km lets two measurements of one circuit through and stops a
    # layout of another length. It constrains no more than that: a race
    # reported at the current layout is not reached, and two F1DB layouts of
    # one circuit at the same length (montreal-1 and -2) swap unseen. The id
    # itself is F1DB's own circuitLayoutId, refreshed with the calendar, and
    # what this leaves unchecked is known_gaps #21, which counts the races.
    bad = con.execute("""SELECT r.year, r.round, r.f1db_layout_id, v.length_km, o.length_km
        FROM races r JOIN v_race_venues v ON v.race_id = r.id
        JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
        WHERE v.figures = 'as raced' AND v.length_km IS NOT NULL AND o.length_km IS NOT NULL
          AND ABS(v.length_km - o.length_km) > 0.15""").fetchall()
    check("every race's F1DB layout is the length the register says it raced, within 0.15 km",
          not bad, "; ".join(f"{y} r{rd} {lid}: {a} v {b} km" for y, rd, lid, a, b in bad[:4]))
    # And under that 0.15 km, every reading of F1DB's that differs from the
    # register's by 10 metres or a turn is a `discrepancies` row (AF-05). The
    # two sides are compared again here, race by race, and held to the rows:
    # a reading with no row fails. Two cases only warn: a reading that only the
    # season being run, or a later one, gives, and a row whose reading F1DB no
    # longer gives. A layout added with the calendar and a figure F1DB has
    # corrected are correct data, and correct data does not stop a refresh
    # (CR-69).
    now = season_in_progress()
    held, readings = {}, {}
    for cid, key, y, *pair in con.execute("""SELECT l.circuit_id, l.layout_key, r.year,
            l.length_km, o.length_km, l.turns, o.turns
            FROM races r JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
            JOIN circuit_layouts l ON l.circuit_id = r.circuit_id
             AND CASE WHEN r.layout_key IS NOT NULL THEN l.layout_key = r.layout_key
                 ELSE l.by_year = 1 AND r.year BETWEEN l.from_year
                      AND COALESCE(l.to_year, 9999) END"""):
        for field, ours, theirs, apart in (("length_km", *pair[:2], 0.01),
                                           ("turns", *pair[2:], 1)):
            at = (f"{cid}|{key}", field)
            held[at] = ours
            if None not in (ours, theirs) and round(abs(ours - theirs), 3) >= apart:
                first = readings.setdefault(at, {})
                first[theirs] = min(y, first.get(theirs, y))
    filed, fixed = {}, {}
    for rk, field, sv, dv, status in con.execute("""SELECT row_key, field, stored_value,
            derived_value, status FROM discrepancies WHERE kind = 'layout-figure'"""):
        (fixed if status == "resolved" else filed)[(rk, field)] = (sv, dv)
    bad, new, gone = [], [], []
    for at in sorted(set(readings) | set(filed)):
        there = readings.get(at, {})
        sv, dv = filed.get(at, (None, ""))
        on_file = {float(x) for x in dv.split(" and ") if x}
        if sv is not None and float(sv) != held.get(at):
            bad.append(f"{at[0]} {at[1]}: filed as {sv}, the layout holds {held.get(at)}")
        gone += [f"{at[0]} {at[1]}: {x:g} filed, no race gives it"
                 for x in sorted(on_file - set(there))]
        for x in sorted(set(there) - on_file):
            (bad if there[x] < now else new).append(
                f"{at[0]} {at[1]}: {held[at]:g} v F1DB's {x:g} from {there[x]}, not filed")
    check("every layout length and turn count F1DB gives differently is on the record", bool(filed) and not bad, "; ".join(bad[:4]))
    warn("no layout figure of the season being run waits to be filed", not new,
         "; ".join(new[:4]) + " - LAYOUT_READINGS in data/circuits.py")
    warn("every layout reading on the record is one F1DB still gives", not gone,
         "; ".join(gone[:4]) + " - LAYOUT_READINGS in data/circuits.py")
    from data import circuits as _C
    want = {(f"{cid}|{key}", field): (f"{typed:g}", f"{fixed_:g}")
            for cid, key, field, typed, fixed_, _why in _C.LAYOUT_FIGURES_CORRECTED}
    bad = [f"{at}: declared {want.get(at)}, filed {fixed.get(at)}"
           for at in sorted(set(want) | set(fixed)) if want.get(at) != fixed.get(at)]
    bad += [f"{at}: holds {held.get(at)}, corrected to {was[1]}"
            for at, was in fixed.items() if held.get(at) != float(was[1])]
    check("every corrected layout figure holds its correction, with the typed one on the "
          "record", bool(want) and not bad, "; ".join(bad[:4]))
    outlines, drawn, split = con.execute("""SELECT
        (SELECT COUNT(*) FROM circuit_outlines),
        SUM(f1db_layout_id IS NOT NULL), SUM(f1db_layout_id IS NULL) FROM circuit_layouts""").fetchone()
    print(f"  [info] {outlines} F1DB outlines; {drawn} of this register's {drawn + split} "
          f"layouts are drawn by one, {split} span several F1DB layouts")

    # F1DB's outline over the photograph (AF-177). The build stores a placing
    # only when it passes; this fits the transform again from the stored
    # pairs, re-measures every pair, and holds the placing to PHOTO_OUTLINE,
    # to the drawing its pairs were read from (the path's digest), to the
    # file and frame it was marked on, to the source it is (18,
    # written for this project) and to the ceiling that source carries.
    H = harvest_module()
    bad_photo, placed = [], {}
    for (lid, cid, path, pfile, ppoints, ptransform, perror, psource,
         pconf) in con.execute("""SELECT f1db_layout_id, circuit_id, path,
            photo_file, photo_points, photo_transform, photo_error_px,
            photo_source_id, photo_confidence FROM circuit_outlines"""):
        held = [v is not None for v in (pfile, ppoints, ptransform, perror,
                                        psource, pconf)]
        if not any(held):
            continue
        if not all(held):
            bad_photo.append(f"{lid} holds some photo_ columns and not others")
            continue
        if cid in placed:
            bad_photo.append(f"{cid} is placed twice")
        placed[cid] = lid
        pairs = [(tuple(o), tuple(p)) for o, p in json.loads(ppoints)]
        entry = H.PHOTO_OUTLINE.get(cid)
        if (entry is None or entry["file"] != pfile or entry["layout"] != lid
                or pairs != [(tuple(o), tuple(p)) for o, p in entry["pairs"]]):
            bad_photo.append(f"{cid}'s placing is not PHOTO_OUTLINE's")
            continue
        # The pairs' box points lie on the drawing they were read from; a
        # placing over any other path would pass every distance below.
        if H.photo_outline_digest(path) != entry["drawing"]:
            bad_photo.append(f"{cid} is placed over a drawing of {lid} that "
                             f"is not the one its pairs were read from")
        photo = con.execute(
            "SELECT file_name, width, height FROM article_images "
            "WHERE route = 'circuit' AND circuit_id = ?", (cid,)).fetchone()
        if photo is None or photo[0] != pfile:
            bad_photo.append(f"{cid} is placed on {pfile}, which is not its "
                             f"photograph")
            continue
        if (photo[1], photo[2]) != tuple(entry["frame"]):
            bad_photo.append(f"{cid} is placed in a {entry['frame']} frame on a "
                             f"photograph stored at {photo[1]} x {photo[2]}")
        marks = [p for _, p in pairs]
        if not all(0 <= x <= photo[1] and 0 <= y <= photo[2] for x, y in marks):
            bad_photo.append(f"{cid} marks a point outside its photograph")
        if len(set(marks)) != len(marks):
            bad_photo.append(f"{cid} marks a point twice")
        if len(pairs) < H.PHOTO_OUTLINE_MIN_POINTS:
            bad_photo.append(f"{cid} pairs {len(pairs)} points")
        matrix = H.photo_outline_transform(pairs)
        if json.loads(ptransform) != matrix:
            bad_photo.append(f"{cid} stores a transform its pairs do not fit")
        errors = H.photo_outline_errors(matrix, pairs)
        if max(errors) > H.PHOTO_OUTLINE_TOLERANCE_PX:
            bad_photo.append(f"{cid} has a point {max(errors):.1f} px from its "
                             f"paired point of the outline")
        if round(max(errors), 2) != perror:
            bad_photo.append(f"{cid} stores {perror} px, re-measures "
                             f"{max(errors):.2f}")
        if psource != 18:
            bad_photo.append(f"{cid} cites source {psource}")
        rank = con.execute("SELECT rank FROM provenance WHERE confidence = ?",
                           (pconf,)).fetchone()
        if rank is None or rank[0] < 4:
            bad_photo.append(f"{cid} is placed at {pconf!r}, above medium")
    check("every outline drawn over a photograph is placed within "
          f"{H.PHOTO_OUTLINE_TOLERANCE_PX:g} px of its marked points, on the "
          "file it was marked on",
          not bad_photo,
          "; ".join(bad_photo[:3]) if bad_photo else
          f"{len(placed)} of {len(H.PHOTO_OUTLINE)} placings drawn")
    # A placing the build declined - a new photograph, a new stored size -
    # leaves the photograph plain. That is the right page, and a placing to
    # redo.
    undrawn = sorted(set(H.PHOTO_OUTLINE) - set(placed))
    warn("every outline placed on a photograph is drawn", not undrawn,
         ", ".join(undrawn))

    # A Grand Prix that has only ever run at one circuit must not have picked up
    # a second one; the register in data/events.py depends on that staying true.
    bad = con.execute("""SELECT gp_id, COUNT(DISTINCT circuit_id) n,
            GROUP_CONCAT(DISTINCT circuit_id) ids FROM races
        GROUP BY gp_id HAVING n > 1""").fetchall()
    print(f"  [info] {len(bad)} Grands Prix have used more than one circuit")

    bad = con.execute("""SELECT COUNT(*) FROM circuits c WHERE NOT EXISTS
        (SELECT 1 FROM races r WHERE r.circuit_id = c.id)""").fetchone()[0]
    warn("every circuit in the register has hosted a race", bad == 0,
         f"{bad} with none (expected: 1, the Nurburgring Sudschleife, "
         f"plus any venue on a future calendar)")


CIRCUIT_LIST_SOURCE = re.compile(
    r"https://en\.wikipedia\.org/w/index\.php\?title=List_of_Formula_One_circuits&oldid=\d+")


def _list_seasons(text):
    """'1951-1954,1956' -> {1951, 1952, 1953, 1954, 1956}. None if it does
    not read, which the check reports rather than skipping."""
    years = set()
    for part in (text or "").split(","):
        m = re.fullmatch(r"(\d{4})(?:-(\d{4}))?", part.strip())
        if not m:
            return None
        years.update(range(int(m.group(1)), int(m.group(2) or m.group(1)) + 1))
    return years or None


def circuit_article_faults(rows, register, declared):
    """The checks on harvest/circuit_articles.txt, as data, so that a test
    can show each one refusing (tests/test_circuit_articles.py).

    rows      the harvest's rows, as data/harvest.py reads them
    register  circuit_id -> (country, [(year, date_iso) of each completed
              race], number of races still scheduled)
    declared  splits, historic, aliases, gaps (circuit_id -> known_gaps key),
              gap_keys (the known_gaps keys in the database), admitted
              (circuit_id -> Wikidata id), wrong (circuit_id -> (the admitted
              id known to be wrong, the article's right one))

    Returns ({check name: [faults]}, [circuits waiting on a later list]),
    every name present, so a check with no faults is a pass and not an
    absence. The only circuit let off unmapped and undeclared is one whose
    every race is after the list's date or still to be run: a new venue the
    next harvest will reach. A circuit with no race at all is not one of
    those - it must be declared. The arithmetic is this file's own:
    tools/circuit_articles.py matched the rows, and sharing its code would
    check nothing.
    """
    names = ["every row names one circuit in the register, once",
             "every row cites a permanent revision of the list",
             "every circuit is mapped or declared, unless all its races postdate the list",
             "no declared circuit is also mapped, and each declaration has its known_gaps row",
             "every mapped circuit is in the country its list row names",
             "every list row's seasons and races are its circuits' own",
             "every list row's country, seasons and races fit no other circuit",
             "only a declared split shares one list row",
             "no two list rows name the same article",
             "every article is the Wikidata entity admitted for its circuit"]
    f = {n: [] for n in names}
    splits = {frozenset(s) for s in declared["splits"]}

    seen = Counter(r["circuit_id"] for r in rows)
    f[names[0]] += [f"{c} is not a circuit" for c in seen if c not in register]
    f[names[0]] += [f"{c} has {n} rows" for c, n in seen.items() if n > 1]
    rows = [r for r in rows if r["circuit_id"] in register]

    for r in rows:
        if not CIRCUIT_LIST_SOURCE.fullmatch(r["source"] or "") or \
                not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["as_of"] or ""):
            f[names[1]].append(r["circuit_id"])
    latest = max((r["as_of"] or "" for r in rows), default="")

    mapped = {r["circuit_id"] for r in rows}
    waiting = []
    for cid, (_, races, scheduled) in sorted(register.items()):
        if cid in mapped or cid in declared["gaps"]:
            continue
        if (races or scheduled) and not any(d and d <= latest for _, d in races):
            waiting.append(cid)
        else:
            f[names[2]].append(cid)
    for cid, key in sorted(declared["gaps"].items()):
        if cid in mapped:
            f[names[3]].append(f"{cid} is mapped and declared")
        if key not in declared["gap_keys"]:
            f[names[3]].append(f"{cid}: no known_gaps row {key}")
        if cid not in register:
            f[names[3]].append(f"{cid} is not a circuit")

    for r in rows:
        said = declared["historic"].get(r["country"], r["country"])
        said = declared["aliases"].get(said, said)
        if said != register[r["circuit_id"]][0]:
            f[names[4]].append(f"{r['circuit_id']}: list {r['country']}, "
                               f"register {register[r['circuit_id']][0]}")

    by_row = {}
    for r in rows:
        by_row.setdefault((r["source"], r["linked_as"]), []).append(r)
    for (_, linked), group in sorted(by_row.items()):
        cids = frozenset(r["circuit_id"] for r in group)
        if len(cids) > 1 and cids not in splits:
            f[names[7]].append(f"{linked}: {', '.join(sorted(cids))}")
        if len({(r["article"], r["seasons"], r["held"], r["as_of"]) for r in group}) > 1:
            f[names[5]].append(f"{linked}: its rows disagree with each other")
            continue
        r0 = group[0]
        listed = _list_seasons(r0["seasons"])
        races = [(y, d) for c in cids for y, d in register[c][1]
                 if d and d <= r0["as_of"]]
        ours = {y for y, _ in races}
        if listed is None or listed != ours or str(len(races)) != r0["held"]:
            f[names[5]].append(
                f"{linked}: list {r0['seasons']} ({r0['held']} races), register "
                f"{len(ours)} seasons ({len(races)} races) to {r0['as_of']}")
    grouped = {frozenset(r["circuit_id"] for r in g) for g in by_row.values()}
    f[names[7]] += [f"declared split {', '.join(sorted(s))} is not one list row"
                    for s in sorted(splits, key=sorted) if s not in grouped]

    # The row's facts must pick out its circuits and nothing else in the
    # register: a circuit that shared them would have been as good a match.
    units = [frozenset([c]) for c in register] + list(splits)
    for (_, linked), group in sorted(by_row.items()):
        r0, cids = group[0], frozenset(r["circuit_id"] for r in group)
        said = declared["historic"].get(r0["country"], r0["country"])
        said = declared["aliases"].get(said, said)
        listed = _list_seasons(r0["seasons"])
        others = []
        for u in units:
            if u == cids:
                continue
            races = [(y, d) for c in u for y, d in register[c][1] if d and d <= r0["as_of"]]
            if {register[c][0] for c in u} == {said} and {y for y, _ in races} == listed \
                    and str(len(races)) == r0["held"]:
                others.append("+".join(sorted(u)))
        if others:
            f[names[6]].append(f"{linked}: fits {', '.join(others)} as well")

    articles = Counter(g[0]["article"] for g in by_row.values())
    f[names[8]] += [f"{a}: {n} rows" for a, n in articles.items() if n > 1]

    # Where the admitted id is declared wrong, the article is held to the
    # right one the declaration names, so the row keeps an independent check.
    for r in rows:
        cid, got = r["circuit_id"], r["wikidata_id"]
        want = declared["admitted"].get(cid)
        if want is None:
            continue
        wrong, right = declared["wrong"].get(cid, (None, None))
        if wrong == want:
            want = right
        if got != want:
            f[names[9]].append(f"{cid}: article {got or 'none'}, expected {want}")
    for cid, (wrong, _) in sorted(declared["wrong"].items()):
        if declared["admitted"].get(cid) != wrong:
            f[names[9]].append(f"{cid}: declared wrong as {wrong}, which is no longer "
                               f"admitted - delete the declaration")
    return f, waiting


@section('CIRCUIT ARTICLES')
def circuit_articles():
    """VD-47 (#420). Which Wikipedia article describes each circuit, read
    from the List of Formula One circuits and matched on country, seasons
    and races held. build.py loads it into circuits.article and
    circuits.article_section (VD-61); a wrong row would put a photograph
    of the wrong place on a circuit page under someone else's name."""
    import build
    from data import circuits as C
    H = harvest_module()
    rows = H.load_circuit_articles()
    check("the circuit-article harvest is present", bool(rows),
          "" if rows else "harvest/circuit_articles.txt is empty or missing")
    if not rows:
        return
    register = {cid: [country, [], 0] for cid, country in
                con.execute("SELECT id, country FROM circuits")}
    for cid, year, d, status in con.execute(
            "SELECT circuit_id, year, date_iso, status FROM races"):
        if status == "completed":
            register[cid][1].append((year, d))
        else:
            register[cid][2] += 1
    declared = {
        "splits": H.CIRCUIT_ARTICLE_SPLITS,
        "historic": H.HISTORIC_COUNTRIES,
        "aliases": build.COUNTRY_ALIASES,
        "gaps": H.CIRCUIT_ARTICLE_GAPS,
        "gap_keys": {k for (k,) in con.execute("SELECT key FROM known_gaps")},
        "admitted": {cid: q for cid, (q, _) in C.WIKIDATA_CIRCUITS.items()},
        "wrong": H.CIRCUIT_WIKIDATA_WRONG,
    }
    faults, later = circuit_article_faults(rows, register, declared)
    for name, found in faults.items():
        check(name, not found, "; ".join(found[:5]))

    # The loaded columns are the file, row for row, read here from the file
    # rather than from the build that copied it: a circuit the file maps
    # holds its article and section, and one it does not holds neither.
    want = {r["circuit_id"]: (r["article"], r["section"]) for r in rows}
    off = [f"{cid}: {(a, s)} not {want.get(cid, (None, None))}"
           for cid, a, s in con.execute(
               "SELECT id, article, article_section FROM circuits ORDER BY id")
           if (a, s) != want.get(cid, (None, None))]
    check("circuits.article and article_section are the harvest's mapping",
          not off, "; ".join(off[:3]))
    # A declared not-the-circuit row is a statement about a mapped row; one
    # whose row has gone is a declaration nothing reads.
    stale = sorted(set(H.CIRCUIT_ARTICLE_NOT_THE_CIRCUIT) - set(want))
    check("every circuit declared not to be its article's subject is mapped",
          not stale, ", ".join(stale))
    warn("every circuit in the register is mapped or declared", not later,
         f"{', '.join(later)}: no completed race by the list's date - rerun "
         f"tools/circuit_articles.py once it has one" if later else "")
    print(f"  [info] {len(rows)} of {len(register)} circuits mapped to an article; "
          f"{sum(1 for r in rows if r['section'])} to a section of one")


@section('OVERLAP CHECKS')
def overlap_checks():
    rows = con.execute("""SELECT chain_id, entity_name, from_year, to_year
        FROM constructor_lineage ORDER BY chain_id, sequence""").fetchall()
    overlap = []
    prev = None
    for r in rows:
        if prev and prev["chain_id"] == r["chain_id"]:
            pend = prev["to_year"] or 9999
            if r["from_year"] < pend:
                overlap.append(f"{r['chain_id']}: {prev['entity_name']} ends {pend}, "
                               f"{r['entity_name']} starts {r['from_year']}")
        prev = r
    warn("lineage periods do not overlap", not overlap, "; ".join(overlap))


@section('CONFIDENCE DISTRIBUTION')
def confidence_distribution():
    for tbl in ("drivers", "constructors", "circuits", "seasons"):
        dist = con.execute(f"""SELECT confidence, COUNT(*) n FROM {tbl}
            GROUP BY confidence ORDER BY n DESC""").fetchall()
        print(f"  {tbl:<14}" + "  ".join(f"{r['confidence']}={r['n']}" for r in dist))
    bad = con.execute("""SELECT COUNT(*) FROM drivers
        WHERE confidence NOT IN (SELECT confidence FROM provenance)""").fetchone()[0]
    check("all confidence values are in the provenance ladder", bad == 0)

    # ---------------------------------------------------------------------------
    # ---------------------------------------------------------------------------


@section('PROVENANCE RESOLVES')
def provenance_resolves():
    # A tier is only worth anything if the database can say where the row came
    # from. These checks are the v2.16 instalment of
    # docs/DERIVED-CONFIDENCE.md: every row must reach a registry entry, by its
    # own `source` or by its table's, and authored content must stay at or
    # below 'medium' because nothing can contradict it.
    reg = con.execute("SELECT id, url, authority FROM source_registry").fetchall()
    pat = con.execute("""SELECT p.pattern, p.source_id, s.authority
        FROM source_patterns p JOIN source_registry s ON s.id = p.source_id
        ORDER BY p.id""").fetchall()

    def resolve(url):
        """The longest matching registry url wins, then the patterns in order."""
        best = None
        for r in reg:
            if r["url"] and url.startswith(r["url"].rstrip("/")):
                if best is None or len(r["url"]) > len(best["url"]):
                    best = r
        if best:
            return best["id"], best["authority"]
        for p in pat:
            if re.match(p["pattern"], url):
                return p["source_id"], p["authority"]
        return None, None

    conf_tables = []
    for (t,) in con.execute("""SELECT name FROM sqlite_master WHERE type='table'
                               AND name <> 'provenance' ORDER BY name"""):
        cols = [c[1] for c in con.execute(f'PRAGMA table_info("{t}")')]
        if "confidence" in cols:
            conf_tables.append((t, "source" in cols))

    unresolved, seen_forbidden = [], []
    for t, has_source in conf_tables:
        if not has_source:
            continue
        for r in con.execute(f'SELECT DISTINCT source FROM "{t}" WHERE source IS NOT NULL'):
            sid, auth = resolve(r[0])
            if sid is None:
                unresolved.append(f"{t}: {r[0]}")
            elif auth == "forbidden":
                seen_forbidden.append(f"{t}: {r[0]}")
    check("every source resolves to a registry entry", not unresolved,
          f"{len(unresolved)} unresolved, e.g. " + "; ".join(unresolved[:3]))
    check("no row cites a forbidden source", not seen_forbidden,
          "; ".join(seen_forbidden[:3]))

    nosource = [t for t, has_source in conf_tables if not has_source
                and not con.execute("SELECT 1 FROM table_provenance WHERE tbl=?",
                                    (t,)).fetchone()]
    check("every table carrying confidence declares a provenance", not nosource,
          "; ".join(nosource))

    over = []
    for (t,) in con.execute("""SELECT tp.tbl FROM table_provenance tp
            JOIN source_registry s ON s.id = tp.source_id
            WHERE s.authority = 'authored'"""):
        n = con.execute(f"""SELECT COUNT(*) FROM "{t}" WHERE confidence IN
            (SELECT confidence FROM provenance WHERE rank < 4)""").fetchone()[0]
        if n:
            over.append(f"{t}: {n}")
    check("no authored row sits above 'medium'", not over, "; ".join(over))

    # PM-07. The same of a model's reading, one rung lower.
    over, read = [], 0
    for (t,) in con.execute("""SELECT tp.tbl FROM table_provenance tp
            JOIN source_registry s ON s.id = tp.source_id
            WHERE s.authority = 'model'"""):
        n, high = con.execute(f"""SELECT COUNT(*), COALESCE(SUM(confidence IN
            (SELECT confidence FROM provenance WHERE rank < 5)), 0)
            FROM "{t}\"""").fetchone()
        read += n
        if high:
            over.append(f"{t}: {high}")
    check("no row resting on a model's reading sits above 'unverified'",
          read > 0 and not over, "; ".join(over) or f"{read} rows")

    auth = con.execute("""SELECT s.authority, COUNT(*) n FROM table_provenance tp
        JOIN source_registry s ON s.id = tp.source_id
        GROUP BY 1 ORDER BY n DESC""").fetchall()
    print("        table provenance: " +
          ", ".join(f"{r['authority']}={r['n']}" for r in auth))

    # DA-03. The build now STORES what a row's source resolves to, so "which
    # source, under what licence" is a join. The checks above read only the
    # tables carrying `confidence`, which is how pit_stops' 22,506 rows sat
    # unresolved behind a passing check: it has `source` and no `confidence`.
    # These read every table carrying `source`, and hold the stored answer to
    # this section's own copy of the rule.
    sourced = []
    for (t,) in con.execute("""SELECT name FROM sqlite_master WHERE type='table'
                               AND name <> 'source_registry' ORDER BY name"""):
        cols = [c[1] for c in con.execute(f'PRAGMA table_info("{t}")')]
        if "source" in cols:
            sourced.append((t, "source_id" in cols))
    missing = [t for t, has in sourced if not has]
    check("every table carrying `source` carries `source_id`", not missing,
          ", ".join(missing))

    # Rows a local loader added after the build have a source and no id,
    # which is the same state F1_LOCAL_TIMING already downgrades: the copy
    # is fine to hold and not the file to publish.
    verdict = warn if LOCAL_TIMING else check
    wrong, blank, spurious, total = [], [], [], 0
    for t, has in sourced:
        if not has:
            continue
        for r in con.execute(f"""SELECT source, source_id, COUNT(*) n FROM "{t}"
                                 GROUP BY source, source_id"""):
            text = (r["source"] or "").strip()
            if not text:
                if r["source_id"] is not None:
                    spurious.append(f"{t}: {r['n']} row(s)")
                continue
            total += r["n"]
            if r["source_id"] is None:
                blank.append(f"{t}: {r['n']} row(s) cite {text}")
            elif r["source_id"] != resolve(r["source"])[0]:
                wrong.append(f"{t}: {text} stored as {r['source_id']}, "
                             f"resolves to {resolve(r['source'])[0]}")
    verdict("every row with a source has its source_id", not blank,
            "; ".join(blank[:3]))
    # This copy of the rule is the build's, restated, so what it catches is
    # drift: a `source` written after store_source_ids ran, or the two copies
    # diverging. The independent route to a row's terms is the host reading
    # in REDISTRIBUTION, which is held to the stored id there.
    check("every stored source_id is the entry its source resolves to",
          not wrong, "; ".join(wrong[:3]))
    check("no row without a source carries a source_id", not spurious,
          "; ".join(spurious[:3]))
    print(f"        source_id: {total:,} sourced rows across "
          f"{sum(1 for _, has in sourced if has)} tables")

    # The use the column was stored for. f1.db carries no OpenStreetMap data
    # - the centrelines ship beside it as f1-geometry.db, under ODbL - and
    # with source_id that is one query over every sourced table, not a
    # property of circuit_geometry alone.
    osm = [r[0] for r in con.execute(
        "SELECT id FROM source_registry "
        "WHERE ',' || domains || ',' LIKE '%,openstreetmap.org,%'")]
    cite = []
    for t, has in sourced:
        if has and osm:
            n = con.execute(
                f'SELECT COUNT(*) FROM "{t}" WHERE source_id IN '
                f'({",".join("?" * len(osm))})', osm).fetchone()[0]
            if n:
                cite.append(f"{t}: {n}")
    check("no sourced row in f1.db cites OpenStreetMap", bool(osm) and not cite,
          "; ".join(cite) if osm else "the registry names no OpenStreetMap entry")

    # CR-36. formula1.com publishes one results page and one racing page per
    # season, and source_patterns prefix-matches the host, so a row citing
    # another season's page resolves, carries the right source_id and passed
    # every check above: 31 rows of the 2025 classification cited the 2026
    # page until CR-34. The build now writes the year in from the row, which
    # is right by construction; this holds it. Only the season-scoped paths
    # are read - an announcement article, such as the 2027 calendar's, has
    # no season in its URL. The tables are found, not named: any that cites
    # such a page and has no year to hold it to fails rather than escapes.
    season_page = re.compile(
        r"^https://www\.formula1\.com/en/(?:results|racing)/([^/?#]+)")
    off_season, yearless, held = [], [], 0
    for t, _ in sourced:
        cols = [c[1] for c in con.execute(f'PRAGMA table_info("{t}")')]
        if "year" in cols:
            rows = con.execute(f"""SELECT year, source, COUNT(*) n FROM "{t}"
                WHERE source LIKE '%formula1.com/en/%' GROUP BY 1, 2""")
        elif t == "circuits":
            # A circuit has no season of its own: it cites the page of a
            # weekend there (CR-111), so it is held to a season whose calendar
            # holds it - the page's own where it does, its last where not.
            rows = []
            for cid, src in con.execute(
                    "SELECT id, source FROM circuits WHERE source LIKE '%formula1.com/en/%'"):
                m = season_page.match(src)
                years = {y for (y,) in con.execute(
                    "SELECT DISTINCT year FROM races WHERE circuit_id = ?", (cid,))}
                year = int(m.group(1)) if m and m.group(1).isdigit() \
                    and int(m.group(1)) in years else max(years, default=None)
                rows.append((year, src, 1))
        elif "race_id" in cols:
            rows = con.execute(f"""SELECT r.year, x.source, COUNT(*) n
                FROM "{t}" x LEFT JOIN races r ON r.id = x.race_id
                WHERE x.source LIKE '%formula1.com/en/%' GROUP BY 1, 2""")
        elif t == "claims":
            # A claim about a race is keyed 'year|round' (CR-38). One about
            # anything else has no season, so a season page fails it.
            rows = con.execute("""SELECT r.year, x.source, COUNT(*) n
                FROM claims x LEFT JOIN races r ON x.tbl = 'races'
                 AND x.row_key = r.year || '|' || r.round
                WHERE x.source LIKE '%formula1.com/en/%' GROUP BY 1, 2""")
        else:
            rows = con.execute(f"""SELECT NULL, source, COUNT(*) n FROM "{t}"
                WHERE source LIKE '%formula1.com/en/%' GROUP BY 1, 2""")
        for year, src, n in rows:
            m = season_page.match(src)
            if not m:
                continue
            if year is None:
                yearless.append(f"{t}: {n} row(s) cite {src}")
                continue
            held += n
            if m.group(1) != str(year):
                off_season.append(f"{t} {year}: {n} row(s) cite {src}")
    wrong_season = off_season + yearless
    check("every formula1.com season page is cited by its own season's rows",
          held > 0 and not wrong_season,
          "; ".join(wrong_season[:3]) if wrong_season
          else "" if held else "no row cites a formula1.com season page")
    print(f"        formula1.com season pages: {held:,} rows held to their year")


@section('A TIER IS WHAT ITS SOURCE SUPPORTS')
def tiers_follow_sources():
    """PM-16. A row's tier is read off the authority of its source, and every
    row that stands anywhere else is declared with why (data/current.py,
    TIERS_BELOW). The build lowers what was typed too high; this reads the
    finished rows, by the two routes provenance_resolves reads, and refuses a
    tier neither gives. A tier above the source's can never be declared.
    """
    from data import current as N
    rank = dict(con.execute("SELECT confidence, rank FROM provenance").fetchall())
    authority = dict(con.execute("SELECT id, authority FROM source_registry").fetchall())
    declared = {t: (sid, un) for t, sid, un in con.execute(
        "SELECT tbl, source_id, unconstrained FROM table_provenance")}
    above, undeclared, read, used = [], [], 0, set()
    for (t,) in con.execute("""SELECT name FROM sqlite_master WHERE type='table'
                               AND name <> 'provenance' ORDER BY name"""):
        cols = {c[1] for c in con.execute(f'PRAGMA table_info("{t}")')}
        if "confidence" not in cols:
            continue
        sid, unconstrained = declared.get(t, (None, 0))
        for tier, own, n in con.execute(
                f"""SELECT confidence, {"source_id" if "source_id" in cols else "NULL"},
                           COUNT(*) FROM "{t}" GROUP BY 1, 2"""):
            read += n
            auth = authority.get(own if "source_id" in cols else sid)
            tiers = N.UNCONSTRAINED_TIERS if unconstrained else N.AUTHORITY_TIERS.get(auth, ())
            if tier in tiers:
                continue
            said = f"{t}: {n} {auth or 'unsourced'} at {tier}"
            if not tiers or rank.get(tier, 0) < rank[tiers[0]]:
                above.append(said)
            elif (t, auth, tier) in N.TIERS_BELOW:
                used.add((t, auth, tier))
            else:
                undeclared.append(said)
    # A local loader's rows cite a source the build never resolved.
    verdict = warn if LOCAL_TIMING else check
    verdict("no row stands above the tier its source supports", read > 0 and not above,
            "; ".join(above[:4]))
    verdict("every row below the tier its source supports is declared, with why",
            read > 0 and not undeclared, "; ".join(undeclared[:4]))
    idle = sorted(set(N.TIERS_BELOW) - used)
    check("every tier declared below its source's is one some row stands at", not idle,
          "; ".join(f"{t}: {a} at {c}" for t, a, c in idle[:4]))
    print(f"        {read:,} rows read; {len(used)} declared kinds stand below their source")


@section('TIER DEFINITIONS NAME THEIR SOURCES')
def tier_sources():
    # DA-05. A tier's definition is what reaches the site, both exports and
    # f1_compat.json, and the one for 'reference' named Wikipedia's season
    # tables for years while F1DB supplied nearly every row at that tier.
    # PROVENANCE_SOURCES declares, per tier whose definition names registry
    # entries, the words it names each by. Held both ways: every name is in
    # the definition as shipped, and the declared sources are exactly the
    # ones the tier's rows resolve to - by source_id, or by table_provenance
    # for a table with no `source` column, the same two routes
    # provenance_resolves reads. A phrase is matched as text, and nothing
    # here reads what the definition says about cross-checking.
    from data.current import PROVENANCE_SOURCES as declared
    defs = {r["confidence"]: r["definition"]
            for r in con.execute("SELECT confidence, definition FROM provenance")}
    names = {r["id"]: r["source"]
             for r in con.execute("SELECT id, source FROM source_registry")}

    off = sorted(t for t in declared if t not in defs)
    check("every tier declaring its sources is on the ladder", not off, ", ".join(off))
    unnamed = [f"{tier}: {phrase!r}" for tier, named in declared.items()
               for phrase in named.values()
               if tier in defs and phrase not in defs[tier]]
    check("every source a tier declares is named in its definition", not unnamed,
          "; ".join(unnamed))

    cited = {tier: Counter() for tier in declared}
    uncited = []
    tiers = list(declared)
    marks = ",".join("?" * len(tiers))
    for (t,) in con.execute("""SELECT name FROM sqlite_master WHERE type='table'
                               AND name <> 'provenance' ORDER BY name"""):
        cols = {c[1] for c in con.execute(f'PRAGMA table_info("{t}")')}
        if "confidence" not in cols:
            continue
        if "source_id" in cols:
            rows = con.execute(f"""SELECT confidence, source_id, COUNT(*) FROM "{t}"
                WHERE confidence IN ({marks}) GROUP BY 1, 2""", tiers).fetchall()
        else:
            tp = con.execute("SELECT source_id FROM table_provenance WHERE tbl = ?",
                             (t,)).fetchone()
            rows = con.execute(f"""SELECT confidence, ?, COUNT(*) FROM "{t}"
                WHERE confidence IN ({marks}) GROUP BY 1""",
                [tp[0] if tp else None, *tiers]).fetchall()
        for tier, sid, n in rows:
            if sid is None:
                uncited.append(f"{t}: {n} at {tier}")
            else:
                cited[tier][sid] += n

    # A row a local loader added after the build carries a source and no id,
    # the state F1_LOCAL_TIMING already downgrades in provenance_resolves; a
    # timing loader's rows land at 'reference' from a source this map does
    # not name, which is right for a copy nobody publishes.
    verdict = warn if LOCAL_TIMING else check
    verdict("every row at a tier that names its sources cites one", not uncited,
            "; ".join(uncited[:3]))
    extra = [f"{tier}: {names.get(sid, sid)} ({n:,} rows)"
             for tier, c in cited.items() for sid, n in c.most_common()
             if sid not in declared[tier]]
    verdict("every source a tier's rows cite is named in its definition", not extra,
            "; ".join(extra))
    idle = [f"{tier}: {names.get(sid, sid)}" for tier, named in declared.items()
            for sid in named if not cited[tier][sid]]
    check("every source a tier's definition names is cited at that tier", not idle,
          "; ".join(idle))
    for tier, c in cited.items():
        print(f"        {tier}: " + ", ".join(
            f"{names.get(sid, sid)}={n:,}" for sid, n in c.most_common()))


@section('A DEFINED VALUE IS USED AS ITS DEFINITION SAYS')
def vocabulary_definitions():
    # DA-41. The foreign keys hold the spelling of an authority and of a
    # circuit type. These hold the definitions to the rows, where one says
    # something of them. provenance_resolves holds the other three authorities'
    # (nothing cites a forbidden source, nothing authored is above 'medium',
    # nothing a model read is above 'unverified').
    from data.circuits import CIRCUIT_TYPES_NAME as named
    over, read = [], 0
    for (t,) in con.execute("""SELECT name FROM sqlite_master WHERE type='table'
                               AND name <> 'provenance' ORDER BY name"""):
        cols = {c[1] for c in con.execute(f'PRAGMA table_info("{t}")')}
        if "confidence" not in cols:
            continue
        sid = ("x.source_id" if "source_id" in cols else
               f"(SELECT source_id FROM table_provenance WHERE tbl = '{t}')")
        for auth, n in con.execute(f"""SELECT s.authority, COUNT(*) FROM "{t}" x
                LEFT JOIN source_registry s ON s.id = {sid}
                WHERE x.confidence = 'verified' GROUP BY 1"""):
            read += n
            if auth != "official":
                over.append(f"{t}: {n} on {auth or 'no registry entry'}")
    check("every 'verified' row rests on an official source", read > 0 and not over,
          "; ".join(over[:4]) or f"{read} rows")

    defs = dict(con.execute("SELECT circuit_type, definition FROM circuit_types").fetchall())
    kind = dict(con.execute("SELECT id, circuit_type FROM circuits").fetchall())
    off = [f"{t}: {words}" for t, circuits in named.items()
           for cid, words in circuits.items()
           if words not in defs.get(t, "") or kind.get(cid) != t]
    check("every circuit a type's definition names is of that type", not off, "; ".join(off))
    bare = sorted(set(defs) - set(kind.values()))
    check("'road' is the one circuit type no circuit has, as its definition says",
          bare == ["road"], ", ".join(bare) or "every type is used")

    # What the definitions say of F1DB's classes: its road and street
    # circuits, reached through the layout each circuit's races ran.
    fa = _tool("facts_artefact")
    owner = {o["layout_id"]: o["circuit_id"] for o in fa._f1db("circuit_outlines.txt")}
    theirs = {e["circuit_id"]: e["type"] for e in fa._f1db("f1db_circuits.txt")}
    f1db = {"ROAD": set(), "STREET": set()}
    for cid, layout in con.execute("SELECT DISTINCT circuit_id, f1db_layout_id FROM races "
                                   "WHERE f1db_layout_id IS NOT NULL"):
        f1db.get(theirs.get(owner.get(layout)), set()).add(cid)
    off = [f"{cid}: road there, {kind.get(cid)} here" for cid in sorted(f1db["ROAD"])
           if kind.get(cid) not in ("permanent", "hybrid")]
    off += [f"{cid}: street there, {kind.get(cid)} here" for cid in sorted(f1db["STREET"])
            if kind.get(cid) not in ("street", "hybrid") and cid != "monsanto"]
    off += [f"{cid} is not a {cls} circuit there" for cls, cids in (
                ("ROAD", ("reims", "pescara", "zeltweg", "sebring")), ("STREET", ("monsanto",)))
            for cid in cids if cid not in f1db[cls]]
    check("F1DB's road and street circuits are of the types the definitions give them",
          not off, "; ".join(off[:6])
          or f"{len(f1db['ROAD'])} road, {len(f1db['STREET'])} street")


# ---------------------------------------------------------------------------
# CLAIMS
#
# PM-14. `claims` holds, per column of a row, the value each source gave -
# the one shape for what the encodings recorded several ways. Three things
# make it worth trusting: every kind of claim is declared, every column it
# backs is exactly its claims in both directions, and the source each claim
# cites is held to the data module that says where the value came from, not
# only to the build that copied it. The columns CLAIM_EXCEPTIONS declares are
# backed only where the row's own source does not give the value, and there
# the set of claims is what is held, whole, to the data modules (CR-38,
# PM-55).
# ---------------------------------------------------------------------------
def claim_key_columns(table):
    """The columns a claim's row_key joins, in key order, or None.

    The primary key, unless it is a bare INTEGER id: those are the build's
    business and may be renumbered (README, "which ids a reader may keep"),
    and a claim keyed on one would silently re-point at another row. Such a
    table is keyed instead by the natural key ID_STABILITY publishes for it,
    which is how `discrepancies` already names its rows (DA-37).
    """
    from data import current as _N
    info = con.execute(f'PRAGMA table_info("{table}")').fetchall()
    pk = [r["name"] for r in sorted(info, key=lambda r: r["pk"]) if r["pk"]]
    if pk and not (len(pk) == 1 and next(
            r for r in info if r["name"] == pk[0])["type"].upper() == "INTEGER"):
        return pk
    natural = (_N.ID_STABILITY.get(table) or (None, None))[1]
    return list(natural) if natural else None


@section('CLAIMS')
def claims():
    from data import current as _N
    from data import drivers as _D
    harvest = harvest_module()

    # Which driver figures a source is NAMED for, from the modules that say
    # so rather than from the build that copied them: the two fetched
    # fastest-lap totals, formula1.com for the three figures its driver pages
    # gave, the corrections that replaced a figure with another source's, and
    # the typed figures a second source was read for where F1DB differs.
    # Every other external figure was typed from reference records nobody
    # named, and cites F1DB's published career total, which it must equal
    # (PM-57, #624).
    named = {}
    for did, (_n, src) in harvest.EXTERNAL_FASTEST_LAPS.items():
        named[(did, "fastest_laps_external")] = src
    for did, figures in _D.VERIFIED_STATS.items():
        _entries, _starts, wins, podiums, poles, _pts = figures
        for f, v in (("wins", wins), ("poles", poles), ("podiums", podiums)):
            if v is not None:
                named[(did, f"{f}_external")] = "https://www.formula1.com/en/drivers"
    for did, f, *_rest, src in harvest.CORRECTIONS:
        if src is not None:
            named[(did, f"{f}_external")] = src
    for (did, f), (_typed, src, _why) in harvest.RESOURCED_ELSEWHERE.items():
        named[(did, f"{f}_external")] = src

    held = {(r[0], r[1]): r[2] for r in con.execute(
        "SELECT tbl, field, COUNT(*) FROM claims GROUP BY tbl, field")}
    declared = {**_N.CLAIM_FIELDS, **_N.CLAIM_EXCEPTIONS}
    both = sorted(f"{t}.{f}" for t, f in set(_N.CLAIM_FIELDS) & set(_N.CLAIM_EXCEPTIONS))
    check("no column is declared backed both in full and by exception", not both,
          ", ".join(both))
    undeclared = sorted(f"{t}.{f}" for t, f in held if (t, f) not in declared)
    check("every claim is of a kind CLAIM_FIELDS or CLAIM_EXCEPTIONS declares",
          not undeclared, ", ".join(undeclared))
    empty = sorted(f"{t}.{f}" for t, f in declared if (t, f) not in held)
    check("every kind CLAIM_FIELDS or CLAIM_EXCEPTIONS declares holds a claim",
          not empty, ", ".join(empty))

    # A claim names a column of a row. One that names no column, no row, or
    # two rows is worse than none.
    unkeyed, nocolumn, dangling, keyed = [], [], [], {}
    for t, f in sorted(declared):
        exists = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                             "AND name=?", (t,)).fetchone()
        key = claim_key_columns(t) if exists else None
        if key is None:
            unkeyed.append(t)
            continue
        if f not in [c[1] for c in con.execute(f'PRAGMA table_info("{t}")')]:
            nocolumn.append(f"{t}.{f}")
            continue
        expr = " || '|' || ".join(f'CAST(x."{c}" AS TEXT)' for c in key)
        # The keys are read once a table, not searched for once a claim: a
        # joined key has no index, and race_entries is scanned for each.
        if t not in keyed:
            keyed[t] = Counter(k for (k,) in con.execute(f'SELECT {expr} FROM "{t}" x'))
        n = sum(1 for (k,) in con.execute(
            "SELECT row_key FROM claims WHERE tbl = ? AND field = ?", (t, f))
            if keyed[t][k] != 1)
        if n:
            dangling.append(f"{t}.{f}: {n}")
            continue

        # The column is exactly its claims: no row holds two, no claim
        # disagrees with the value the row holds, and no value is held
        # without one. A NULL claim may stand for a NULL value - a source
        # consulted that named nothing - and matches it by IS.
        two = con.execute("""SELECT COUNT(*) FROM (SELECT 1 FROM claims
            WHERE tbl = ? AND field = ? GROUP BY row_key HAVING COUNT(*) > 1)""",
            (t, f)).fetchone()[0]
        # CROSS JOIN is SQLite's way to fix the order: the table's rows first,
        # each finding its claims by their key.
        differ = con.execute(f"""SELECT COUNT(*) FROM "{t}" x CROSS JOIN claims c
            ON {expr} = c.row_key WHERE c.tbl = ? AND c.field = ?
            AND c.value_given IS NOT CAST(x."{f}" AS TEXT)""", (t, f)).fetchone()[0]
        if (t, f) in _N.CLAIM_EXCEPTIONS:
            # A value with no claim is the row's source's, so a claim citing
            # that same source is no exception. Which values must have one
            # is held below, from the data modules.
            same = con.execute(f"""SELECT COUNT(*) FROM "{t}" x CROSS JOIN claims c
                ON {expr} = c.row_key WHERE c.tbl = ? AND c.field = ?
                AND c.source IS x.source""", (t, f)).fetchone()[0]
            check(f"every {t}.{f} claim is the row's value, from a source the "
                  f"row does not cite", not (two or differ or same),
                  f"{two} rows with two, {differ} disagreeing, {same} citing the row's own")
            continue
        without = [r[0] for r in con.execute(f"""SELECT {expr} FROM "{t}" x
            WHERE x."{f}" IS NOT NULL AND NOT EXISTS (SELECT 1 FROM claims c
                WHERE c.tbl = ? AND c.field = ? AND c.row_key = {expr})""", (t, f))]
        bare = len(without)
        check(f"{t}.{f} is exactly its claims", not (two or differ or bare),
              f"{two} rows with two, {differ} disagreeing, {bare} values with none")
    check("every declared column's table has a key a claim can name",
          not unkeyed, ", ".join(unkeyed))
    check("every declared kind names a column of its table", not nocolumn,
          ", ".join(nocolumn))
    check("every claim's row_key names exactly one row", not dangling,
          "; ".join(dangling))

    # CR-38. Which race values the row's own source does not give, worked
    # out from the modules rather than from the build: the calendar's circuit
    # and weekend on a round of a season a calendar is held for, the venue
    # harvest's circuit on any other, and the sprint of a completed round
    # F1DB classifies one for. A claim missing from these, or beyond them, or
    # citing another source, fails - so a value with no claim is one the
    # row's own source gives.
    venue_page = {(h["year"], h["round"]): h["source"] for h in harvest.load_venues()}
    sprints = {(int(r["year"]), int(r["round"])) for r in harvest.load_sprint_results()}
    want, unplaced, undated = set(), [], []
    for r in con.execute("SELECT year, round, status, source, date_from, date_to FROM races"):
        yr, rnd = r["year"], r["round"]
        rows, page = _N.CALENDARS.get(yr, ((), None))
        if any(c[0] == rnd for c in rows):
            fields = ("circuit_id", "date_from", "date_to")
        else:
            fields, page = ("circuit_id",), venue_page.get((yr, rnd))
            if r["date_from"] is not None or r["date_to"] is not None:
                undated.append(f"{yr}|{rnd}")
        if page is None:
            unplaced.append(f"{yr}|{rnd}")
        elif page != r["source"]:
            want |= {(f"{yr}|{rnd}", f, page) for f in fields}
        if r["status"] == "completed" and (yr, rnd) in sprints:
            want.add((f"{yr}|{rnd}", "sprint", harvest.F1DB_SOURCE))
    have = {tuple(r) for r in con.execute(
        "SELECT row_key, field, source FROM claims WHERE tbl = 'races'")}
    off = ([f"{k} {f}: no claim citing {s}" for k, f, s in sorted(want - have)]
           + [f"{k} {f}: a claim citing {s}" for k, f, s in sorted(have - want)]
           + [f"{k}: no source gives its circuit" for k in unplaced]
           + [f"{k}: a weekend, and no calendar held here gives one" for k in undated])
    check("every circuit, weekend and sprint a race row's own source does not "
          "give is a claim citing the one that does, and no other is",
          bool(want) and not off, "; ".join(off[:3]))

    # PM-55. The same for the pole and fastest-lap credits, from the harvest
    # files: the driver harvest/poles.txt names is credited by the article its
    # row was read from, and where it names nobody F1DB credits its grid 1
    # with pole and its fastest-lap classification's first. A credit neither
    # gives that driver has no source at all, and fails here too. A warning
    # under F1_LOCAL_TIMING, since a local loader re-cites the entries it
    # changes (tools/loader_citation.py) and files no claim for the credits
    # it left on them.
    names = {}
    for did, name in con.execute("SELECT id, full_name FROM drivers"):
        names.setdefault(harvest._norm(name), set()).add(did)
    names.update({k: {v} for k, v in harvest.DRIVER_ALIASES.items()})
    ours = dict(con.execute(
        "SELECT f1db_id, id FROM drivers WHERE f1db_id IS NOT NULL").fetchall())
    given = {}
    for h in harvest.load_poles():
        for f, who, src in (("pole", harvest.split_names(h["pole"])[:1], h["source"]),
                            ("fastest_lap", harvest.split_names(h["fastest_lap"]),
                             h["fastest_lap_source"])):
            if who:
                given[(h["year"], h["round"], f)] = (src, set().union(
                    *(names.get(harvest._norm(n), set()) for n in who)))
    f1db_credits = {}
    for f, rows in (("pole", [h for h in harvest.load_race_results() if h["grid"] == "1"]),
                    ("fastest_lap", harvest.load_fastest_laps())):
        for h in rows:
            f1db_credits.setdefault((int(h["year"]), int(h["round"]), f), set()).add(
                ours.get(h["driver_id"]))
    for k, who in f1db_credits.items():
        given.setdefault(k, (harvest.F1DB_SOURCE, who))
    want, unnamed = set(), []
    for f in ("pole", "fastest_lap"):
        for r in con.execute(f"""SELECT r.year, r.round, e.race_id, e.driver_id, e.source
                FROM race_entries e JOIN races r ON r.id = e.race_id
                WHERE e.{f} = 1 ORDER BY e.id"""):
            src, who = given.get((r["year"], r["round"], f), (None, ()))
            if r["driver_id"] not in who:
                unnamed.append(f"{r['year']} r{r['round']} {r['driver_id']} {f}")
            elif src != r["source"]:
                want.add((f"{r['race_id']}|{r['driver_id']}", f, src))
    have = {tuple(r) for r in con.execute("""SELECT row_key, field, source FROM claims
        WHERE tbl = 'race_entries' AND field IN ('pole', 'fastest_lap')""")}
    off = ([f"{k} {f}: no claim citing {s}" for k, f, s in sorted(want - have)]
           + [f"{k} {f}: a claim citing {s}" for k, f, s in sorted(have - want)]
           + [f"{x}: no source gives it" for x in unnamed])
    (warn if LOCAL_TIMING else check)(
        "every pole and fastest lap a race entry's own source does not give is "
        "a claim citing the one that does, and no other is",
        bool(want) and not off, "; ".join(off[:3]))

    # The driver claims are the named figures, each citing the source its
    # module names, and the rest - the typed figures - cite F1DB's published
    # career total and hold exactly it, read here from the harvest file rather
    # than from the build that copied it.
    claimed = {(r["row_key"], r["field"]): (r["source"], r["value_given"]) for r in con.execute(
        "SELECT row_key, field, source, value_given FROM claims WHERE tbl = 'drivers'")}
    stray = sorted(f"{k[0]}.{k[1]} has no claim" for k in set(named) - set(claimed))
    stray += sorted(f"{k[0]}.{k[1]} cites {claimed[k][0]}" for k in set(claimed) & set(named)
                    if claimed[k][0] != named[k])
    release, totals = harvest.load_f1db_driver_totals()
    f1db_ids = dict(con.execute("SELECT id, f1db_id FROM drivers").fetchall())
    column = {"wins_external": 0, "poles_external": 1, "fastest_laps_external": 2}
    f1db = [k for k in set(claimed) - set(named)]
    for did, f in sorted(f1db):
        source, value = claimed[(did, f)]
        total = totals.get(f1db_ids.get(did) or "")
        if source != harvest.F1DB_SOURCE or f not in column or total is None:
            stray.append(f"{did}.{f} cites {source}, which no module names for it")
        elif value != str(total[column[f]]):
            stray.append(f"{did}.{f} is {value}; F1DB {release} publishes {total[column[f]]}")
    check("every driver claim is a figure its data module names a source for, "
          "citing that source, or F1DB's published career total, equal to it",
          not stray, "; ".join(stray[:3]))
    kept = [f"{did}.{f}" for did, f in harvest.CAREER_FIGURES_NO_SOURCE
            if con.execute(f'SELECT "{f}_external" FROM drivers WHERE id = ?',
                           (did,)).fetchone()[0] is not None]
    check("every typed career figure no named source gives is removed (known gap 17)",
          not kept, ", ".join(kept))
    # The disagreements the re-sourcing files, held from the modules rather
    # than from the build that filed them: a declared second source is an open
    # row, typed figure against F1DB's; a typed figure F1DB's replaced is a
    # resolved one, typed against the figure the column now holds. A row
    # missing, or a row neither of these accounts for, fails.
    typed = {}
    for r in _D.CHAMPIONS:
        typed.update({(r[0], "wins"): r[10], (r[0], "poles"): r[12],
                      (r[0], "fastest_laps"): r[13]})
    for r in (*_D.OTHER_DRIVERS, *harvest.NEW_DRIVERS):
        typed.update({(r[0], "wins"): r[8], (r[0], "poles"): r[9]})
    want = {}
    for (did, f), (held, _src, _why) in harvest.RESOURCED_ELSEWHERE.items():
        total = totals.get(f1db_ids.get(did) or "")
        want[(did, f)] = (str(held), str(total[column[f"{f}_external"]]) if total else None, "open")
    for did, f in f1db:
        field = f[:-len("_external")]
        t = typed.get((did, field))
        if t is not None and str(t) != claimed[(did, f)][1]:
            want[(did, field)] = (str(t), claimed[(did, f)][1], "resolved")
    have = {(r["row_key"], r["field"]): (r["stored_value"], r["derived_value"], r["status"])
            for r in con.execute("""SELECT row_key, field, stored_value, derived_value,
                status FROM discrepancies WHERE kind = 'f1db-career-total'""")}
    off = sorted(f"{k[0]}.{k[1]}: {have.get(k)} not {want.get(k)}"
                 for k in set(want) | set(have) if have.get(k) != want.get(k))
    check("every typed figure F1DB replaced, and every one a second source kept, "
          "is a disagreement on the record", bool(want) and not off, "; ".join(off[:3]))
    print(f"        drivers: {len(f1db)} typed figures cite F1DB's career totals "
          f"({release}); {len(harvest.CAREER_FIGURES_NO_SOURCE)} no named source "
          f"gives are removed (#624)")

    wrong_source = con.execute("""SELECT COUNT(*) FROM claims cl
        JOIN chassis c ON c.id = cl.row_key
        WHERE cl.tbl = 'chassis' AND cl.source IS NOT c.spec_source""").fetchone()[0]
    check("every chassis claim cites the article its figures came from",
          wrong_source == 0, f"{wrong_source} do not")

    # The car-season claims against the entry lists themselves, as f1.db holds
    # them in season_entrants - the check that the claimed remainder is what
    # F1DB named, not only that the columns agree with a list written in the
    # same loop.
    bad = []
    rows = con.execute("""SELECT s.car_id, s.year, c.constructor_id,
            cl.value_given, cl.row_key AS claimed
        FROM car_seasons s JOIN cars c ON c.id = s.car_id
        LEFT JOIN claims cl ON cl.tbl = 'car_seasons' AND cl.field = 'other_chassis'
             AND cl.row_key = s.car_id || '|' || s.year""").fetchall()
    for r in rows:
        listed = set()
        for (ids,) in con.execute("""SELECT chassis_ids FROM season_entrants
                WHERE constructor_id = ? AND year = ?""", (r["constructor_id"], r["year"])):
            listed.update(filter(None, (ids or "").split("+")))
        covered = {c[0] for c in con.execute(
            "SELECT id FROM chassis WHERE car_id = ?", (r["car_id"],))}
        if r["claimed"] is None:
            bad.append(f"{r['car_id']} {r['year']}: no claim")
        elif r["value_given"] != ("+".join(sorted(listed - covered)) or None):
            bad.append(f"{r['car_id']} {r['year']}")
    uncorroborated = con.execute("""SELECT COUNT(*) FROM car_seasons
        WHERE corroborated IS NOT (other_chassis IS NULL)""").fetchone()[0]
    check("every car season has a claim, and its remainder is what "
          "season_entrants names beyond the car",
          bool(rows) and not bad, "; ".join(bad[:3]) or f"{len(rows)} seasons")
    check("car_seasons.corroborated is 1 exactly where the remainder is empty",
          uncorroborated == 0, f"{uncorroborated} disagree")

    by_source = con.execute("""SELECT s.source, COUNT(*) n FROM claims c
        JOIN source_registry s ON s.id = c.source_id
        GROUP BY s.id ORDER BY n DESC""").fetchall()
    print("        claims by source: " +
          "; ".join(f"{r['source']} {r['n']}" for r in by_source))


@section('A DISAGREEMENT NAMES THE VALUE IT IS ABOUT')
def a_disagreement_names_the_value_it_is_about():
    """DA-09. `subject` is display text in five shapes and `field` used three
    vocabularies, so nothing outside this file could join a disagreement to
    the value it is about. (tbl, row_key, field) is that join, spelt the way
    `claims` spells it, and this holds it to the database: the table exists,
    the field is one of its columns, and the row key names at least one of
    its rows. The columns are read from the schema, never listed here."""
    tables = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")}
    rows = con.execute("""SELECT id, key, kind, tbl, row_key, field, stored_value,
        derived_value FROM discrepancies ORDER BY id""").fetchall()
    notable, nocolumn, dangling, misnamed = [], [], [], []
    for r in rows:
        if r["tbl"] not in tables:
            notable.append(f"#{r['id']} {r['tbl']}")
            continue
        cols = [c[1] for c in con.execute(f'PRAGMA table_info("{r["tbl"]}")')]
        if r["field"] not in cols:
            nocolumn.append(f"#{r['id']} {r['tbl']}.{r['field']}")
        want = (f"{r['tbl']}.{r['field']}[{r['row_key']}]:{r['kind']}"
                if r["row_key"] is not None
                else f"{r['tbl']}.{r['field']}[={r['stored_value']}]:{r['kind']}")
        if r["key"] != want:
            misnamed.append(f"#{r['id']} {r['key']!r}, not {want!r}")
        if r["row_key"] is None:
            continue
        # The primary key where it is not a bare integer id, as a claim's
        # is, and otherwise the natural key the identifier policy publishes.
        # A row key may name only the head of it: a race's entries, a
        # standings table after one round.
        key = claim_key_columns(r["tbl"]) or []
        parts = r["row_key"].split("|")
        if not key or len(parts) > len(key):
            dangling.append(f"#{r['id']} {r['tbl']} [{r['row_key']}]: "
                            f"{'no key to name a row by' if not key else 'longer than its key'}")
            continue
        # An empty part names a NULL, as an empty field does in the harvest
        # files: a constructors' standings row leaves driver_id empty, the
        # column its table does not use (DA-31).
        where = " AND ".join(f'CAST("{c}" AS TEXT) IS ?' for c in key[:len(parts)])
        if not con.execute(f'SELECT 1 FROM "{r["tbl"]}" WHERE {where} LIMIT 1',
                           [p if p != "" else None for p in parts]).fetchone():
            dangling.append(f"#{r['id']} {r['tbl']} [{r['row_key']}]")
    check("every disagreement names a table the database holds", not notable,
          "; ".join(notable[:4]))
    check("every disagreement's field is a column of its table", not nocolumn,
          "; ".join(nocolumn[:4]))
    check("every disagreement's row key names a row of its table", not dangling,
          "; ".join(dangling[:4]))
    check("every disagreement's key is made from what it is about", not misnamed,
          "; ".join(misnamed[:4]))
    # The absence of a value is NULL. The literal string, which every
    # withdrawn figure's row used to carry, read as a value to anything that
    # did not know the convention.
    lit = con.execute("""SELECT COUNT(*) FROM discrepancies
        WHERE stored_value = 'NULL' OR derived_value = 'NULL'""").fetchone()[0]
    check("no disagreement holds the string 'NULL' for an absent value", lit == 0,
          f"{lit} rows")
    print(f"  [info] discrepancies: {len(rows)} rows, "
          + ", ".join(f"{n} {t}" for t, n in con.execute(
              "SELECT status, COUNT(*) FROM discrepancies GROUP BY status ORDER BY status")))


@section('THE FULL CLASSIFICATION')
def the_full_classification():
    # race_entries is no longer the winner, the pole-sitter and the fastest-lap
    # setter. It is every entry of every race, in the COMMITTED build, because
    # F1DB is CC BY and Jolpica is CC BY-NC-SA.
    ncls = con.execute("SELECT COUNT(*) FROM race_entries").fetchone()[0]
    nqual = con.execute("SELECT COUNT(*) FROM qualifying").fetchone()[0]
    nstand = con.execute("SELECT COUNT(*) FROM standings").fetchone()[0]

    # `source` names who established the FINISHING POSITION. The season
    # harvest (and formula1.com for 2025-26) establishes race winners, and
    # F1DB then fills their laps and points as a cross-checked detail; every
    # other row's position is F1DB's, so a non-winner carrying F1DB's laps
    # must cite F1DB. 1,136 pole rows cited the season article for F1DB's
    # whole classification until the upsert took the source with the
    # position. The pole and fastest-lap flags are the declared exception.
    # Stated as the rule itself: the only rows not F1DB's are winners.
    mixed = con.execute("""SELECT COUNT(*) FROM race_entries
        WHERE source <> ? AND finish_position IS NOT 1""",
        (harvest_module().F1DB_SOURCE,)).fetchone()[0]
    check("every race entry that is not a winner's cites F1DB", mixed == 0,
          f"{mixed} non-winner rows cite another source")

    # known_gaps names the tables that are EMPTY in the distributed database.
    # #5 named pit_stops and team_radio while they held 22,481 and 6 rows; the
    # register that exists to be honest about absence was wrong about
    # presence. In every gap, every table named in a sentence carrying the
    # word EMPTY must be empty.
    tables_ = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    named, full = set(), set()
    for (desc,) in con.execute("SELECT description FROM known_gaps"):
        for sentence in re.split(r"(?<=[.;])\s+", desc or ""):
            if "EMPTY" not in sentence:
                continue
            for t in re.findall(r"[A-Za-z_]+", sentence):
                if t in tables_:
                    named.add(t)
                    if con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]:
                        full.add(t)
    check("every table known_gaps calls empty is empty", bool(named) and not full,
          f"{', '.join(sorted(named))} named; {', '.join(sorted(full)) or 'none'} not empty")

    # meta.coverage_note is the build's coverage_note() over the counts. It is
    # rebuilt here and compared whole, so a note whose eleven other figures
    # were wrong could not pass on the strength of one.
    import build as _build
    note_ = con.execute("SELECT value FROM meta WHERE key = 'coverage_note'").fetchone()[0]
    check("meta.coverage_note is what the counts say", note_ == _build.coverage_note(con.cursor()),
          note_[:80])

    # known_gaps says qualifying is held for every completed race; hold it -
    # bar a race whose qualifying the refresh is holding back (AF-90), which
    # has an open known_gaps row of its own.
    q_held = held_races("qualifying.txt")
    noqual = sum(1 for r in con.execute("""SELECT r.year, r.round FROM races r
        WHERE r.status = 'completed'
        AND NOT EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = r.id)""")
        if tuple(r) not in q_held)
    check("every completed race has a qualifying classification", noqual == 0,
          f"{noqual} completed races without one")

    # direction is a CHECK constraint in schema.sql since v2.22, so a drifted
    # value is refused at insert; this only confirms the one that drifted is
    # gone, because it had a filter miss a circuit.
    check("every circuit's direction is one of the two spellings",
          con.execute("""SELECT COUNT(*) FROM circuits WHERE direction IS NOT NULL
              AND direction NOT IN ('clockwise', 'anti-clockwise')""").fetchone()[0] == 0)

    # aspiration is a CHECK too (DA-13), which holds the spelling and not the
    # fact. build.py's _aspiration() reads sixty harvested spellings into
    # chassis.aspiration, and a rule in it that read one the wrong way round
    # would pass the CHECK. F1DB is the second source: every chassis is
    # entered with its engines in season_entrants, and engines.aspiration is
    # F1DB's. A chassis must agree with at least one engine it was entered
    # with - "at least one" because an entrant row lists its chassis and its
    # engines without pairing them. An engine F1DB leaves NULL (the Lotus
    # 56B's turbine) settles nothing either way. A curated car in
    # data/teams.py is held to the engines of the chassis linked to it, so
    # both tables answer to the same source. build.py reads every turbo from
    # 2014 on as a hybrid, so the two agree exactly and nothing is excused.
    _eng = dict(con.execute("SELECT id, aspiration FROM engines"))
    _with = {}
    for _chs, _engs in con.execute("""SELECT chassis_ids, engine_ids FROM season_entrants
            WHERE chassis_ids IS NOT NULL AND engine_ids IS NOT NULL"""):
        for _ch in _chs.split("+"):
            _with.setdefault(_ch, set()).update(
                _eng.get(e) for e in _engs.split("+") if _eng.get(e))
    _asp, _asp_agreed = [], set()
    for _id, _a in con.execute("SELECT id, aspiration FROM chassis"):
        if _a in _with.get(_id, ()):
            _asp_agreed.add(_id)
    for _name, _a, _chs in con.execute("""
            SELECT full_name, aspiration, id FROM chassis WHERE aspiration IS NOT NULL
            UNION ALL
            SELECT c.full_name, c.aspiration, group_concat(ch.id, '+')
              FROM cars c JOIN chassis ch ON ch.car_id = c.id
             WHERE c.aspiration IS NOT NULL GROUP BY c.id
            ORDER BY 1"""):
        _f1db = set().union(*(_with.get(_ch, set()) for _ch in _chs.split("+")))
        if _f1db and _a not in _f1db:
            _asp.append(f"{_name}: {_a}, F1DB {'/'.join(sorted(_f1db))}")
    check("every chassis's and car's aspiration agrees with an engine F1DB entered it with",
          not _asp, "; ".join(_asp[:5]) + (f" (+{len(_asp) - 5})" if len(_asp) > 5 else ""),
          covers={"chassis.aspiration.vs_f1db_engines": _asp_agreed})

    # constructors.last_entry: NULL means still competing, so no inactive
    # constructor with a race entry may carry it, and no active one may not.
    bad_last = con.execute("""SELECT COUNT(*) FROM constructors c
        WHERE (c.active = 0 AND c.last_entry IS NULL
               AND EXISTS (SELECT 1 FROM race_entries e WHERE e.constructor_id = c.id))
           OR (c.active = 1 AND c.last_entry IS NOT NULL)""").fetchone()[0]
    check("constructors.last_entry is NULL exactly for the still-competing", bad_last == 0,
          f"{bad_last} constructors disagree with their active flag")

    # constructors.active against the season the build declares it is in -
    # the same statement the drivers' register gets above, which constructors
    # never had. Without it `active` was only as good as the number whoever
    # wrote the row had in mind: the eleven current entrants type it by hand
    # in data/teams.py, the rest take it from stage 08, and nothing compared
    # either with the grid. The comparator is season_entries at
    # meta.current_season, the anchor CR-07 settled on and the one
    # /constructors' "on the grid" chip reads; a MAX() over season_entries
    # would move to next season's grid the day one is carried.
    #
    # Both directions are hard, unlike the drivers' pair: season_entries is
    # the declared entry list rather than the race records, so a constructor
    # in it that is not active, or active and not in it, is a register row
    # nobody moved when the season did (CR-35).
    _cur = declared_season()
    _act = {r[0] for r in con.execute("SELECT id FROM constructors WHERE active = 1")}
    _ent = {r[0] for r in con.execute(
        "SELECT DISTINCT constructor_id FROM season_entries WHERE year = ?",
        (_cur,)) if r[0] is not None}
    check(f"constructors.active is exactly the {_cur} entry list",
          _act == _ent,
          "active without an entry: " + (", ".join(sorted(_act - _ent)) or "none")
          + "; entered but not active: " + (", ".join(sorted(_ent - _act)) or "none"))

    # A FLOOR UNDER EVERY BULK TABLE. data/harvest.py's _read_named returns []
    # for a missing generated file by design, from when those files were a
    # local extra; they are now 93% of the rows, and the checks below are
    # guarded on the table being non-empty, so a database built with
    # standings.txt deleted - 34,498 rows gone - passed every gate. Each
    # figure is the count at v2.22; raise one when a harvest legitimately adds
    # rows, never lower it. A harvest that shrinks has to be looked at.
    # precheck.sh refuses a lowered or removed floor, here or anywhere a name
    # holds FLOOR, unless the PR body names it and the ruling (AF-103).
    FLOORS = (
        ("race_entries", 27482), ("qualifying", 26997), ("standings", 34563),
        ("pit_stops", 22481), ("sprint_results", 590), ("season_entrants", 1925),
        ("chassis", 1153), ("engines", 424),
        # LV-03's two, at F1DB v2026.15.1 when they arrived; practice raised
        # when the warm-up and pre-qualifying joined it.
        ("practice", 49664), ("sprint_qualifying", 466),
        # and at its count on arrival (PD-46)
        ("driver_relations", 86),
    )
    for table, floor in FLOORS:
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        check(f"{table} holds at least the {floor:,} rows of the last release",
              n >= floor, f"{n:,} rows")
    # Two harvests fill COLUMNS rather than tables, so a row floor does not
    # see them. When the review of CR-01 filed this (CR-21), deleting
    # harvest/car_specs.txt or harvest/article_images.txt built and verified
    # clean; since #60 the README's figure spans catch it indirectly, which
    # invites "fixing" the README. A floor names the harvest. Same rule: the
    # count at v2.22, raised when a harvest legitimately adds, never lowered.
    # PM-68 lowered two, by the maintainer's ruling of 2026-10-08 on #838.
    # weight_kg 204 -> 201: BRM P160's infobox gives "550 kg; 573 kg
    # (P160E)", the old parse kept the last item, so P160, P160B and P160C
    # carried the P160E's weight; read in order, 550 is the 1972 regulation
    # minimum, which the harvest drops. chassis_id 119 -> 118: Wikipedia has
    # since published a Brabham BT33 article, whose lead image names no
    # author and is refused, and an article takes a chassis off the category
    # route. Both are what the source now says, not a lost harvest.
    # PM-77 lowered weight_kg 201 -> 197, by the maintainer's ruling of
    # 2026-10-23 on #1085: the 2020 and 2023 minimums joined
    # regulation_limits, so build.py withdraws the 746 kg of mercedes-f1-w11
    # and mclaren-mcl35 and the 798 kg of alfa-romeo-c43 and mclaren-mcl60.
    # The harvest still carries all four; it has not shrunk.
    # DA-47 raised it 197 -> 199: a limit is taken from the chassis it bound
    # and not from the others on its article, so the BRM P160 (1971) has its
    # 550 kg, the 1972 minimum, and the Ligier JS17 (1981) its 580, 1982's
    # and 5 kg under its own season's: what the page gives, not proved a
    # measurement.
    # Lowered 199 -> 194 by the maintainer's rulings of 2026-12-30, five
    # weights that are a season's minimum: on #1086 (PM-78) the 605 kg of
    # renault-r25 and ferrari-f2004m, 2005's in qualifying; on #1163 (PM-82)
    # the 752 kg of aston-martin-amr21, 2021's, and the 746 of mclaren-mcl35m,
    # 2020's; on #1088 (CR-101) the 691 of marussia-mr03b, 2014's. The harvest
    # still carries all five; it has not shrunk.
    COLUMN_FLOORS = (
        ("chassis", "weight_kg", 194, "harvest/car_specs.txt"),
        ("chassis", "wheelbase_mm", 346, "harvest/car_specs.txt"),
        # DA-59's: the infobox renamed `engine name`, and a harvest that
        # looked only for the old name would have emptied this column on
        # nearly every chassis, with the two above still at their floors.
        ("chassis", "engine_name", 796, "harvest/car_specs.txt"),
        # `article` is filled only on the article route, `chassis_id` only on
        # the category route (AF-42), so each floor names one harvest.
        # PM-07 lowered it 623 -> 621, by the maintainer's ruling of
        # 2026-12-30 on #241: a photograph a model saw no car in is dropped,
        # and there were two. The harvest still carries both.
        ("article_images", "article", 621, "harvest/article_images.txt"),
        ("article_images", "chassis_id", 118, "harvest/category_images.txt"),
        # VD-61's two: `circuits.article` is filled from the mapping, and
        # `circuit_id` on the circuit route, 19 rows, and on AF-97's gallery,
        # 222, so either file lost or short falls under their sum.
        ("article_images", "circuit_id", 241,
         "harvest/circuit_images.txt and harvest/circuit_gallery.txt"),
        # PD-64's: `race_id` is filled only on the race route. 3911 -> 3916
        # on LV-09's rerun (2026-10-08): six of 2026 Bahrain, run since, and
        # one 2000 United States file that Commons now redirects to another
        # it already held; 2026 round 7's one row moved to round 14 with the
        # name, its category being Madrid's race.
        ("article_images", "race_id", 3916, "harvest/race_images.txt"),
        # PD-18's: `driver_id` is filled only on the driver route.
        ("article_images", "driver_id", 25, "harvest/driver_images.txt"),
        ("circuits", "article", 79, "harvest/circuit_articles.txt"),
        # AF-140's, at the count it arrived with: every F1DB stop but one
        # (1994 r10, where F1DB gives no time) carries its pit-lane time,
        # which build.py read from an empty column until then.
        ("pit_stops", "pit_lane_seconds", 22654, "harvest/f1db_pit_stops.txt"),
    )
    for table, column, floor, source in COLUMN_FLOORS:
        n = con.execute(f"SELECT COUNT({column}) FROM {table}").fetchone()[0]
        check(f"{table}.{column} is filled at least {floor:,} times, as {source} fills it",
              n >= floor, f"{n:,} filled")
    # The floor counts F1DB's pit-lane times; this reads them (AF-140). The
    # shortest is 8.757 s and the median about 25, so a figure stored in
    # milliseconds or minutes, or a stationary time, fails one side or the
    # other. Red-flag waits run to an hour, which is why the median and not
    # the mean or the longest is what is held.
    lane = [r[0] for r in con.execute("""SELECT pit_lane_seconds FROM pit_stops
        WHERE source = 'f1db' AND pit_lane_seconds IS NOT NULL
        ORDER BY pit_lane_seconds""")]
    median = lane[len(lane) // 2] if lane else None
    check("every F1DB pit-lane time is at least 5 s, and their median 15-40 s",
          bool(lane) and lane[0] >= 5 and 15 <= median <= 40,
          f"shortest {lane[0]}, median {median}" if lane else "none")
    # Fastest laps live in a column, and the F1DB file fills vacancies only,
    # so a floor on the count is one row wide. Per race instead: every
    # completed race carries a credit, bar the one known_gaps declares (2021
    # Belgium, where no racing lap was run) and any whose fastest lap the
    # refresh is holding back (AF-90), which has an open row of its own.
    fl_held = held_races("fastest_laps.txt")
    uncredited = [tuple(r) for r in con.execute("""SELECT r.year, r.round FROM races r
        WHERE r.status = 'completed'
          AND NOT EXISTS (SELECT 1 FROM race_entries e
                          WHERE e.race_id = r.id AND e.fastest_lap = 1)
        ORDER BY r.year, r.round""") if tuple(r) not in fl_held]
    check("every completed race carries a fastest-lap credit, bar 2021 Belgium",
          uncredited == [(2021, 12)], "; ".join(f"{y} r{r}" for y, r in uncredited[:4]))
    print(f"  [info] {ncls} race entries, {nqual} qualifying rows, "
          f"{nstand} standings rows")

    races_done = con.execute(
        "SELECT COUNT(*) FROM races WHERE status='completed'").fetchone()[0]
    covered = con.execute("""SELECT COUNT(DISTINCT e.race_id) FROM race_entries e
        JOIN races r ON r.id = e.race_id WHERE r.status='completed'
          AND e.finish_position IS NOT NULL""").fetchone()[0]
    check("every completed race has a classified finisher",
          covered == races_done, f"{covered} of {races_done}")

    # An integer result and a code are mutually exclusive by construction. If one
    # ever drifts from the other, every count of finishers is wrong.
    bad = con.execute("""SELECT COUNT(*) FROM race_entries
        WHERE (finish_position IS NOT NULL
               AND position_text IS NOT NULL
               AND position_text <> CAST(finish_position AS TEXT))
           OR (finish_position IS NULL AND position_text GLOB '[0-9]*')""").fetchone()[0]
    check("finish_position and position_text never contradict each other", bad == 0)

    # A position can only be held twice when the car was shared, and the schema
    # has no other way to say it.
    dup = con.execute("""SELECT r.year, r.round, e.finish_position, COUNT(*) n
        FROM race_entries e JOIN races r ON r.id = e.race_id
        WHERE e.finish_position IS NOT NULL
        GROUP BY e.race_id, e.finish_position HAVING n > 1
          AND SUM(e.shared_drive) < n""").fetchall()
    check("no two drivers hold one finishing position unless they shared the car",
          not dup, "; ".join(f"{d[0]} r{d[1]} P{d[2]}" for d in dup[:3]))

    nshared = con.execute("SELECT COUNT(*) FROM race_entries "
                          "WHERE shared_drive=1").fetchone()[0]
    late = con.execute("""SELECT COUNT(*) FROM race_entries e
        JOIN races r ON r.id = e.race_id
        WHERE e.shared_drive=1 AND r.year > 1964""").fetchone()[0]
    check("no shared drive is recorded after the practice ended in 1964",
          late == 0, f"{nshared} shared entries, all 1950-1964")

    # The vocabulary is closed. A new code appearing means the source changed its
    # mind about how to say something, which is worth knowing before it is stored.
    codes = {r[0] for r in con.execute(
        "SELECT DISTINCT position_text FROM race_entries "
        "WHERE position_text IS NOT NULL AND position_text NOT GLOB '[0-9]*'")}
    check("every non-numeric result code is one this database knows",
          codes <= {"NC", "DNF", "DNQ", "DNPQ", "DNP", "DNS", "DSQ", "EX"},
          ", ".join(sorted(codes)))

    # One reason, one spelling (CR-138): 'Spun Off' beside 'Spun off' made
    # five cars a retirement cause of their own wherever status is grouped.
    # Read across both tables the build folds together, from the rows, not
    # from build.normalise_result_statuses.
    import build
    spelled = {}
    for table, column in build.RESULT_STATUS_COLUMNS:
        for (value,) in con.execute(
                f'SELECT DISTINCT "{column}" FROM "{table}" '
                f'WHERE "{column}" IS NOT NULL'):
            spelled.setdefault(value.casefold(), set()).add(value)
    pairs = sorted(" / ".join(sorted(f)) for f in spelled.values() if len(f) > 1)
    check("no two result statuses are one value under casefold()",
          not pairs, "; ".join(pairs[:3]) or f"{len(spelled)} statuses")

    if nqual:
        # A qualifying row with no race entry is a car that took part in the
        # weekend and is missing from the classification. Two are declared:
        # the HRTs that failed the 107 per cent rule at Melbourne in 2011,
        # which F1DB's qualifying holds and its classification omits
        # (known_gaps, race_entries). Pinned by identity, not by count, so a
        # third such row fails rather than riding along.
        orphan = {(r[0], r[1], r[2]) for r in con.execute("""
            SELECT r.year, r.round, q.driver_id FROM qualifying q
              JOIN races r ON r.id = q.race_id
             WHERE NOT EXISTS (SELECT 1 FROM race_entries e
                               WHERE e.race_id = q.race_id
                                 AND e.driver_id = q.driver_id)""")}
        declared = {(2011, 1, "vitantonio-liuzzi"), (2011, 1, "narain-karthikeyan")}
        _fmt = lambda rows: ", ".join(f"{y} r{r} {d}" for y, r, d in sorted(rows)) or "none"
        # The detail says which way it failed: a new orphan is a regression to
        # read; the declared pair gaining entries is F1DB closing the gap, and
        # the row's state, this set and the closed-gap test in known_gaps()
        # then move together.
        check("every qualifying row without a race entry is the declared 2011 Melbourne pair",
              orphan == declared,
              f"unexpected: {_fmt(orphan - declared)}; no longer orphaned, close the gap: "
              f"{_fmt(declared - orphan)}")
        # Pinned to the row itself, not to a count: a second, unrelated open
        # race_entries gap is not a failure, and a different row swapped in is.
        gap_declared = con.execute("""SELECT COUNT(*) FROM known_gaps
            WHERE field = 'race_entries' AND state = 'open'
              AND area LIKE '%2011 Australian Grand Prix%107 per cent%'""").fetchone()[0]
        check("the 2011 Melbourne pair is an open row in known_gaps", gap_declared == 1,
              f"{gap_declared} matching open row{'' if gap_declared == 1 else 's'}")

        # Pre-knockout qualifying is one time; the knockout era is three segments
        # and no single time. Neither is back-filled from the other, and a row
        # carrying both would mean it had been.
        both = con.execute("""SELECT COUNT(*) FROM qualifying
            WHERE time IS NOT NULL AND q1 IS NOT NULL""").fetchone()[0]
        check("no qualifying row invents a single time for a knockout session",
              both == 0)

    if nstand:
        # The championship is contested by a chassis-ENGINE combination, and
        # 1960 is the case that proves it: Cooper-Climax won with 48 points while
        # Cooper-Maserati and Cooper-Castellotti tied for fifth on 3.
        multi = con.execute("""SELECT COUNT(*) FROM (
            SELECT year, constructor_id FROM standings
            WHERE table_type='constructors' AND basis = 'final'
              AND engine_id IS NOT NULL
            GROUP BY year, constructor_id HAVING COUNT(DISTINCT engine_id) > 1)"""
            ).fetchone()[0]
        multi_view = con.execute("""SELECT COUNT(*) FROM (
            SELECT year, constructor_id FROM v_standings_final
            WHERE table_type='constructors' AND basis = 'final'
              AND engine_id IS NOT NULL
            GROUP BY year, constructor_id HAVING COUNT(DISTINCT engine_id) > 1)"""
            ).fetchone()[0]
        check("constructors entered under more than one engine are kept apart",
              multi > 0 and multi == multi_view,
              f"{multi} constructor-seasons in the table, {multi_view} in the view")

        # A points total that rises as you go down the order is a sorting error,
        # and it is the failure mode that hid an excluded champion.
        bad_order = []
        for yr, tt in con.execute("""SELECT DISTINCT year, table_type
                FROM standings WHERE basis = 'final'
                  AND source LIKE '%f1db%' ORDER BY year"""):
            rows = con.execute("""SELECT points FROM standings
                WHERE year=? AND table_type=? AND basis = 'final'
                  AND position IS NOT NULL AND source LIKE '%f1db%'
                ORDER BY position""", (yr, tt)).fetchall()
            pts = [r[0] for r in rows if r[0] is not None]
            if any(pts[i] < pts[i + 1] - 0.001 for i in range(len(pts) - 1)):
                bad_order.append(f"{yr} {tt}")
        check("every final standings table runs from most points to fewest",
              not bad_order, "; ".join(bad_order[:3]))


# ---------------------------------------------------------------------------
# REDISTRIBUTION
#
# Six tables can hold timing this project is not permitted to publish. Per-lap
# timing, stints, pit stops, race control and the team radio index come from
# the Formula 1 live timing API via FastF1, whose guidance is personal and
# non-commercial use, or from Jolpica, whose Ergast lineage is CC BY-NC-SA.
# Both are loaded onto a LOCAL copy by tools/ and neither is committed. See
# LICENSE-DATA and ATTRIBUTION.md.
#
# That policy has always been true and was never enforced. It lived in a
# sentence in a licence file and in the habit of not running the loaders
# before a commit, which is not a control - `git add f1.db` after an
# afternoon with --timing is an ordinary mistake with a licence breach on the
# other side of it. This section is the control.
#
# The empty tables are checked for being EMPTY. pit_stops and team_radio are
# checked by SOURCE, because both legitimately hold rows from elsewhere:
# F1DB's pit stops under CC BY, and six radio exchanges quoted from
# Wikipedia articles. discrepancies is checked by KIND: its rows cite nothing,
# and one kind of them is written only by the Jolpica loader.
# ---------------------------------------------------------------------------
@section('REDISTRIBUTION')
def redistribution():
    verdict = warn if LOCAL_TIMING else check
    if LOCAL_TIMING:
        print("  [info] F1_LOCAL_TIMING=1 - this database may hold FOM-owned "
              "timing. It is not publishable and must not be committed.")

    for table, what in (
            ("laps", "per-lap timing"),
            ("stints", "tyre stints"),
            ("race_timing", "race timing summaries"),
            ("race_control_messages", "race control messages")):
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        verdict(f"{table} holds no FOM-owned {what}", n == 0, f"{n} rows")

    # 'f1db' is the only pit stop source that may be published. The loaders
    # write 'jolpica' and 'fastf1', and both are barred.
    bad = con.execute("""SELECT source, COUNT(*) n FROM pit_stops
        WHERE source IS NOT NULL AND source <> 'f1db'
        GROUP BY source""").fetchall()
    verdict("every pit stop comes from F1DB", not bad,
            "; ".join(f"{r['n']} from {r['source']}" for r in bad))

    # The six committed exchanges are quoted from Wikipedia race articles.
    # A radio row indexed from the live timing API is FOM's audio.
    bad = con.execute("""SELECT COUNT(*) FROM team_radio
        WHERE source = 'fastf1'""").fetchone()[0]
    verdict("no team radio row was indexed from the live timing API",
            bad == 0, f"{bad} rows")

    # discrepancies has no citation column, so the class rule below cannot see
    # a row of it. tools/ergast_load.py files each finishing position Jolpica
    # reads otherwise here, with Jolpica's value in derived_value, and the
    # kind is what says where it came from (CR-65).
    bad = con.execute("""SELECT COUNT(*) FROM discrepancies
        WHERE kind = 'jolpica-result'""").fetchone()[0]
    verdict("no discrepancies row holds a position read from Jolpica",
            bad == 0, f"{bad} rows")

    # OpenStreetMap is ODbL: share-alike AND a database right. A database
    # derived from it is a Derivative Database and must itself be published
    # under ODbL, which would let twenty-five centrelines set the licence of
    # 117,000 rows that have nothing to do with them. So f1.db carries none
    # of it, and the centrelines ship as f1-geometry.db beside it - two
    # independent databases, which ODbL calls a Collective Database and
    # explicitly does not treat as derivative.
    #
    # A local copy with the overlay merged in (tools/geometry_overlay.py
    # --apply) is a Derivative Database and is fine to hold; it is simply not
    # the file to publish. F1_LOCAL_TIMING says this copy is one of those.
    n = con.execute("SELECT COUNT(*) FROM main.circuit_geometry").fetchone()[0]
    verdict("f1.db carries no ODbL geometry — it ships as f1-geometry.db",
            n == 0, f"{n} rows")

    # ---------------------------------------------------------------- classes
    #
    # The tables above are the ones a loader can fill by accident. This is the
    # general rule underneath them: EVERY row that cites a source at all must
    # cite one the registry says may be published.
    #
    # It is the rule that item 1 of the commercial-readiness pass applied by
    # hand. Seventy-two rows cited Jolpica, whose Ergast lineage is
    # CC BY-NC-SA, and nothing could see it - knowing the licence of a row
    # meant reading a paragraph in source_registry and recognising which of
    # sixteen sources a URL belonged to. Fixing the instances is worth little
    # if the next one arrives the same way, so the class is now a column and
    # this resolves every row against it.
    #
    # 'facts-only' passes. This database cites the official sources as the
    # AUTHORITY for a fact - a race winner, a circuit length, a points total -
    # and holds none of their prose. Facts are not copyrightable and restating
    # them is not redistribution. What that class forbids is copying their
    # expression, which no row here does; docs/COMMERCIAL-READINESS.md records
    # the reading that established it.
    registry = con.execute(
        "SELECT priority, source, redistributable, share_alike, "
        "attribution_required, domains FROM source_registry "
        "WHERE domains IS NOT NULL").fetchall()

    # Several entries may share a host - five of them are formula1.com, two
    # are en.wikipedia.org. Where they do, they must agree, or the class a row
    # resolves to would depend on which entry was read first.
    seen, disagree = {}, []
    for row in registry:
        for domain in (d.strip() for d in row["domains"].split(",")):
            if not domain:
                continue
            terms = (row["redistributable"], row["share_alike"],
                     row["attribution_required"])
            if seen.setdefault(domain, (terms, row["source"]))[0] != terms:
                disagree.append(f"{domain}: {row['source']} vs {seen[domain][1]}")
    check("registry entries sharing a host agree on what it permits",
          not disagree, "; ".join(disagree))
    classes = {domain: terms for domain, (terms, _) in seen.items()}

    def resolve(value):
        """The licence class a row's `source` falls under, or None."""
        text = str(value).strip()
        # A page read at the Internet Archive is the property of whoever
        # published it, so the archived address decides the class and the
        # archive's own host never does: an archived copy of a `no` source is
        # forbidden, and of an unregistered one unclassified (WK-07).
        text = re.sub(r"^https?://web\.archive\.org/web/\d{14}/(?=https?://)", "", text)
        host = re.match(r"https?://([^/]+)", text)
        key = host.group(1).lower() if host else text.lower()
        if key in classes:
            return classes[key]
        # www.formula1.com -> formula1.com, api.openstreetmap.org -> ...
        return next((terms for domain, terms in classes.items()
                     if key.endswith("." + domain)), None)

    unknown, forbidden = [], []
    for (table,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name <> 'source_registry' ORDER BY name").fetchall():
        columns = [c[1] for c in con.execute('PRAGMA table_info("%s")' % table)]
        if "source" not in columns:
            continue
        rows = con.execute(
            'SELECT source, COUNT(*) FROM "%s" WHERE source IS NOT NULL '
            "AND TRIM(source) <> '' GROUP BY source" % table).fetchall()
        for value, n in rows:
            terms = resolve(value)
            if terms is None:
                unknown.append(f"{table}: {n} row(s) cite {value}")
            elif terms[0] == "no":
                forbidden.append(f"{table}: {n} row(s) cite {value}")

    # An unrecognised source is not a pass. It is a row whose licence nobody
    # has decided, which is the state every problem this pass fixed began in.
    check("every cited source is one the registry classifies",
          not unknown, "; ".join(unknown[:4]))

    # Two routes to a row's licence now exist - the host its citation names,
    # read here, and the source_id the build stored by prefix and pattern
    # (DA-03) - and a reader may take either. They must give the same terms,
    # or which one was read would decide what a reader may do with the row.
    terms_of = {r[0]: (r[1], r[2], r[3]) for r in con.execute(
        "SELECT id, redistributable, share_alike, attribution_required "
        "FROM source_registry")}
    split = []
    for (table,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name <> 'source_registry' ORDER BY name").fetchall():
        columns = [c[1] for c in con.execute('PRAGMA table_info("%s")' % table)]
        if "source" not in columns or "source_id" not in columns:
            continue
        for value, sid, n in con.execute(
                'SELECT source, source_id, COUNT(*) FROM "%s" WHERE source_id '
                "IS NOT NULL GROUP BY source, source_id" % table).fetchall():
            if resolve(value) != terms_of.get(sid):
                split.append(f"{table}: {n} row(s) cite {value}")
    check("every stored source_id carries the licence its citation's host does",
          not split, "; ".join(split[:4]))
    verdict("no row cites a source that may not be redistributed",
            not forbidden, "; ".join(forbidden[:4]))


# ---------------------------------------------------------------------------
# THE PROJECT'S OWN PROSE
#
# PM-47. One part of this file is not CC BY-SA: the columns named in
# PROJECT_PROSE_COLUMNS, which were written here and owe share-alike to
# nobody. A licence grant is only as good as its list of what it covers, and
# a CC BY grant cannot be taken back from a copy already made — so what this
# section checks is that the list, the database and the two licence documents
# say the same thing, that nothing sourced has drifted onto the list,
# (PM-49) that every granted column of an authored table is still the text
# the prose pass read as original, and (PM-50) that the site never states the
# grant without saying how far it reaches.
# ---------------------------------------------------------------------------
# PM-50 (#576). Where the site states the grant. site.js holds the words
# /about and /data's list of documents print; Data.jsx and prerender.js write
# /data's licence paragraph, once for each renderer. The defect PM-47's review
# caught was here, not in either licence document: /about offering "this
# project's own writing under CC BY 4.0" with no scope, in nearly the words
# source_registry entry 18 uses for tables the grant deliberately left out.
#
# Each page with the number of grant sentences found on it at PM-50, as a
# floor: a reading that finds none passes on everything, so one of these that
# stops being found - rephrased past _OWN_WRITING, cut by a quotation, moved -
# fails rather than going unread. Per page, so a sentence added on one cannot
# stand in for one lost on another.
GRANT_PAGES = {"web/src/lib/site.js": 2, "web/src/pages/Data.jsx": 1,
               "web/scripts/prerender.js": 1}

# A sentence about what this project wrote. The net is these words, which is
# how every statement of the grant is phrased today; one that names the
# project's writing in none of them is not read.
_OWN_WRITING = re.compile(r"project|own writing|\bwrote\b", re.IGNORECASE)


def source_sentences(source):
    """The sentences of a front-end source file, read as the text it prints.

    Adjacent string literals joined by `+` become one string, the JSX spacer
    {' '} a space, \\u2019 and \\u2014 the characters they escape, and every
    run of white space one space. A sentence then ends at a full stop before
    a capital or markup, or where a string literal closes into a comma, a
    bracket or a parenthesis. Code and comments come along as text, and a
    run of code read as a sentence costs a false alarm, which is the
    direction a licence check should err in. A cut can err the other way: a
    quotation closing into a comma or a bracket inside a sentence -
    `(see "LICENSE-DATA")` - ends it there, and a grant on the far side of
    the cut goes unread. GRANT_PAGES' floors are what catch that for the
    sentences the site states today."""
    t = source.replace("\\u2019", "\u2019").replace("\\u2014", "\u2014")
    t = re.sub(r"(['\"])\s*\+\s*\1", "", t)
    t = t.replace("{' '}", " ")
    t = re.sub(r"\s+", " ", t)
    return [x.strip() for x in
            re.split(r"(?<=\.)\s+(?=[A-Z<{`'\"])|['\"`]\s*[,)\]]", t)]


def grant_scope_faults(source, granted, authored):
    """Each sentence of `source` that puts this project's writing under
    CC BY 4.0 without saying which of it.

    granted   the authored tables the grant reaches (PM-49)
    authored  the authored tables there are

    The site states the scope in words rather than column names: the
    reading of each disagreement, the account of each gap, and the prose of
    `granted` of the `authored` reference tables. A grant sentence missing
    any of the three, or stating a different pair of figures, is a fault -
    a reader cannot tell from it that the rest of entry 18 stays CC BY-SA.
    A sentence that names the facts artefact's CC BY 4.0 and not this
    project's writing is not a grant of it, and is not read.

    What it looks for is the scope's presence, not a wider grant's absence:
    "everything this project wrote is CC BY 4.0, with its reading of each
    disagreement, ..." names all three parts and passes, though it grants
    all twelve tables. Reading for that is reading prose for meaning, which
    a pattern does not do; a reviewer of the sentence does."""
    lf = _lede_figures()
    tables = re.compile(rf"prose of (?P<n>{lf.CARDINAL}) of its "
                        rf"(?P<m>{lf.CARDINAL}) reference tables", re.IGNORECASE)
    faults = []
    for sentence in source_sentences(source):
        if "CC BY 4.0" not in sentence or not _OWN_WRITING.search(sentence):
            continue
        lacks = [what for what, pattern in (
            ("the disagreements", r"reading of (?:each|every) disagreement"),
            ("the gaps", r"account of (?:each|every) gap"),
            ("the reference tables", tables.pattern))
            if not re.search(pattern, sentence, re.IGNORECASE)]
        m = tables.search(sentence)
        said = (lf.number(m["n"]), lf.number(m["m"])) if m else None
        quoted = sentence if len(sentence) <= 90 else sentence[:87] + "..."
        if lacks:
            faults.append(f"names none of {', '.join(lacks)}: {quoted!r}")
        elif said != (granted, authored):
            faults.append(f"says {m['n']} of {m['m']} reference tables, and the "
                          f"grant is {granted} of {authored}: {quoted!r}")
    return faults


@section("THE PROJECT'S OWN PROSE")
def project_prose():
    from data import current as _N

    declared = list(_N.PROJECT_PROSE_COLUMNS)

    # The tables whose provenance is this project's own writing: source
    # registry entry 18, found by its authority rather than its number.
    authored = {t for (t,) in con.execute(
        "SELECT p.tbl FROM table_provenance p JOIN source_registry s "
        "ON s.id = p.source_id WHERE s.authority = 'authored'")}

    # A grant naming a column that does not exist grants nothing, and a
    # renamed column would leave it pointing at nothing without a word.
    missing, sourced, granted_authored = [], [], {}
    for name in declared:
        table, _, column = name.partition(".")
        cols = [c[1] for c in con.execute(f'PRAGMA table_info("{table}")')]
        if column not in cols:
            missing.append(name)
        # Deliberately strict: a table that cites a source may hold prose
        # somebody else wrote, and only a table with no external source at
        # all may be granted. An authored table is the one kind with a
        # provenance row that qualifies, and only on the evidence below.
        elif "source" in cols:
            sourced.append(name)
        elif table in authored:
            granted_authored.setdefault(table, []).append(column)
        elif con.execute(
                "SELECT 1 FROM table_provenance WHERE tbl = ?", (table,)).fetchone():
            sourced.append(name)
    check("every column offered under CC BY 4.0 exists", not missing,
          ", ".join(missing))
    check("no column offered under CC BY 4.0 sits in a table that cites a source",
          not sourced, ", ".join(sourced))

    # PM-49 (#573). "Written for this project" was a claim until the prose
    # pass (PM-17, #249) measured it against Wikipedia, and the ruling grants
    # an authored table only if every prose field in it is labelled original,
    # whole or not at all. So a granted authored table must grant exactly the
    # columns the pass measures in it, and every field in them must be the
    # text the pass labelled original - by its hash, with the label the
    # screen's own figures and the pass's declared readings give, so neither
    # a field rewritten since nor a careless edit to docs/prose_pass.tsv
    # stands as evidence. (A hash retyped by hand to match new text would
    # pass offline; only rerunning the pass catches that, and the file's
    # header forbids editing it.) A field that fails here is read again by the pass, or
    # comes off the grant by a person's decision; the grant is never kept by
    # loosening this.
    pp = _tool("prose_pass")
    labels, readings = pp.read_labels(), pp.readings()
    partial = []
    for table, cols_ in sorted(granted_authored.items()):
        measured = pp.TABLES.get(table, ([],))[0]
        if sorted(cols_) != sorted(measured):
            partial.append(f"{table} grants {', '.join(cols_)} of "
                           f"{', '.join(measured) or 'nothing the pass measures'}")
    unproven = []
    for table, key, col, text in pp.fields(con):
        if col not in granted_authored.get(table, ()):
            continue
        r = labels.get((table, key, col))
        if r is None:
            why = "never labelled"
        elif r["text_sha"] != pp.sha(text):
            why = "changed since labelled"
        elif (r["label"], r["why"]) != readings.get((table, key, col), (r["screen"], "")) \
                or r["screen"] != pp.label(int(r["run"]), float(r["c4"])):
            why = "label disagrees with READ or the screen"
        elif r["label"] != "original":
            why = f"labelled {r['label']}"
        else:
            continue
        unproven.append(f"{table}.{col} {key} ({why})")
    print(f"  [info] {sum(map(len, granted_authored.values()))} columns of "
          f"{len(granted_authored)} authored tables granted on the prose pass")
    check("an authored table is granted whole: every column the prose pass measures",
          not partial, "; ".join(partial))
    check("every granted field of an authored table is the text the prose pass read as original",
          not unproven,
          f"{len(unproven)}: " + ", ".join(unproven[:6]) if unproven else "")

    # PM-93 (#1415). The labels are the evidence any later grant, and any
    # reading of the share-alike, rests on, so they are held current for
    # every field the pass measures and not only the granted ones: the check
    # above saw only those, and by PM-93 24 fields outside the grant were
    # stale, unlabelled or gone without a build failing. A field written, rewritten or removed
    # is relabelled (tools/prose_pass.py, for that row alone) in the same change.
    behind = [f"{len(items)} {what}: " + ", ".join(items[:4])
              for what, items in pp.faults(con) if items]
    check("every field the prose pass measures carries a current label",
          not behind, "; ".join(behind))

    # The grant travels inside the file: a reader with f1.db and no repository
    # still holds the terms.
    published = value_or_none("project_prose_columns")
    expected = ", ".join(declared)
    check("meta.project_prose_columns publishes every column granted",
          published == expected,
          "" if published == expected else f"meta says {published!r}")
    check("meta.project_prose states the grant",
          value_or_none("project_prose") == _N.PROJECT_PROSE_NOTE)

    # And it is named where a reader looks for a licence. LICENSE-DATA is
    # served at lapledger.org/LICENSE-DATA; ATTRIBUTION.md beside it. These
    # two documents are what a reader takes the grant FROM, so they are
    # checked in both directions: a column granted here and missing there
    # would leave a reader unable to find the terms, and a column offered
    # there and not granted here would widen the grant in prose alone, which
    # is the direction nobody could see and no build could refuse.
    here = os.path.dirname(os.path.abspath(__file__))
    columns = {t: [c[1] for c in con.execute(f'PRAGMA table_info("{t}")')]
               for (t,) in con.execute(
                   "SELECT name FROM sqlite_master WHERE type = 'table'")}
    for doc, heading in (("LICENSE-DATA", "## The project's own writing"),
                         ("ATTRIBUTION.md", "## What this project wrote")):
        try:
            with open(os.path.join(here, doc), encoding="utf-8") as f:
                text = f.read()
        except OSError as e:
            check(f"{doc} is readable", False, str(e))
            continue
        absent = [c for c in declared if c not in text]
        check(f"{doc} names every column offered under CC BY 4.0",
              not absent, ", ".join(absent))

        # The section is found by its heading, and a heading that has been
        # renamed fails here rather than leaving the section unread: a check
        # that cannot find its subject passes on everything.
        found = text.count(heading)
        check(f"{doc} states the grant under one heading", found == 1,
              "" if found == 1 else f"{found} headings matching {heading!r}")
        if found != 1:
            continue
        section_ = text.split(heading, 1)[1].split("\n## ", 1)[0]
        # `table.column` in that section, and only where both halves are real
        # - `meta.project_prose` names a key, not a column, and is not one of
        # these. Digits are in the class because the schema has column names
        # that carry them (qualifying.q1, drivers.f1db_id); a column named in prose
        # rather than in backticks is not caught, which is how neither
        # document writes one (PM-50).
        offered = [f"{t}.{c}" for t, c in
                   re.findall(r"`([a-z0-9_]+)\.([a-z0-9_]+)`", section_)
                   if c in columns.get(t, ())]
        wider = sorted(set(offered) - set(declared))
        check(f"{doc} offers no column that PROJECT_PROSE_COLUMNS does not",
              not wider, ", ".join(wider))

    # And where the site says it (PM-50): every sentence on it that puts this
    # project's writing under CC BY 4.0 says which of it, with the figures
    # the grant has.
    for page, floor in GRANT_PAGES.items():
        try:
            with open(os.path.join(here, page), encoding="utf-8") as f:
                source = f.read()
        except OSError as e:
            check(f"{page} is readable", False, str(e))
            continue
        stated = sum("CC BY 4.0" in x and bool(_OWN_WRITING.search(x))
                     for x in source_sentences(source))
        check(f"{page} states the grant where it did at PM-50 "
              f"(at least {floor} sentence{'s' if floor > 1 else ''})",
              stated >= floor, f"{stated} found")
        faults = grant_scope_faults(source, len(granted_authored), len(authored))
        check(f"{page} scopes every CC BY 4.0 grant of this project's writing",
              not faults, "; ".join(faults))


# ---------------------------------------------------------------------------
# THE FACTS ARTEFACT
#
# PD-53 (#741), piece 2 of PD-41 (#481). The CC BY 4.0 facts artefact that
# PD-54 publishes beside f1.db carries the set tools/facts_artefact.py
# declares, and the declaration is derived - from source_id, table_provenance,
# the prose pass's labels and the claims - rather than listed. What this
# section holds is that the derivation leaves nothing share-alike, nothing
# unclassified and no prose in the set, and that the race rows the ruling of
# 2026-10-08 rebuilds from F1DB differ from f1.db only where the rules say
# they must. A grant of CC BY cannot be taken back from a copy, so every
# failure here is a row or a column that must not go out, not a style point.
# ---------------------------------------------------------------------------
@section("THE FACTS ARTEFACT")
def facts_artefact():
    fa = _tool("facts_artefact")
    decl = fa.declare(con)
    reg = fa.registry(con)
    carried = fa.carried_sources(con)
    grant = fa.granted()
    cols_of = {t: [c[1] for c in con.execute(f'PRAGMA table_info("{t}")')] for t in decl}

    # Named here as well as there, so that narrowing the declaration fails.
    fom = [t for t in ("laps", "stints", "race_timing", "race_control_messages")
           if decl.get(t, {}).get("rows") != "none"]
    check("the facts artefact leaves out the four FOM timing tables by name", not fom,
          ", ".join(fom))

    undeclared = sorted(t for t, d in decl.items() if d["rows"] is None)
    check("every table has a declared place in the facts artefact", not undeclared,
          ", ".join(undeclared))

    # A declaration naming nothing declares nothing, and a renamed column
    # would leave it pointing at nothing without a word.
    stale = [t for t in list(fa.APPARATUS) + list(fa.UNSOURCED) + list(fa.RESOURCED)
             + list(fa.SPANS) if t not in decl]
    for name in list(fa.UNGRANTED) + list(fa.KEYED) + [
            k for k in fa.RECOUNTED if "." in k]:
        t, _, c = name.partition(".")
        if c not in cols_of.get(t, ()):
            stale.append(name)
    for t, (governs, first, last) in fa.SPANS.items():
        stale += [f"{t}.{c}" for c in (governs, first, last) if c not in cols_of.get(t, ())]
    for name in fa.KEYED:
        t, _, c = name.partition(".")
        if any(f[3] == c for f in con.execute(f'PRAGMA foreign_key_list("{t}")')):
            stale.append(f"{name} (the schema keys it already)")
    for t, spec in fa.UNSOURCED.items():
        stale += [f"{t}.{c}" for c in spec["own"] + list(spec["about"] or ())
                  if c not in cols_of.get(t, ())]
    stale += [f"{c} (no table has it)" for c in fa.ROW_APPARATUS
              if not any(c in cols for cols in cols_of.values())]
    stale += [f"race_entries.{c}" for c in fa.SHARED_DRIVE_BLANKS
              if c not in cols_of["race_entries"]]
    for t, spec in fa.RESOURCED.items():
        stale += [f"{t} {k} (left_out)" for k in spec.get("left_out", {})
                  if not con.execute(f'SELECT 1 FROM "{t}" WHERE id = ?', (k,)).fetchone()]
    check("every facts-artefact declaration names a table and column that exist",
          not stale, ", ".join(stale))

    # Sources. Every row carried as stored cites a source the registry
    # classifies as redistributable with no share-alike; every table carried
    # whole has a provenance row saying the same, or is authored and granted.
    unclassified, barred = [], []
    tp = dict(con.execute("SELECT tbl, source_id FROM table_provenance").fetchall())
    for t, d in decl.items():
        if d["rows"] == "by source":
            for sid, n in con.execute(f'SELECT source_id, COUNT(*) FROM "{t}" '
                                      f'GROUP BY source_id'):
                if sid not in reg or reg[sid]["redistributable"] not in ("yes", "facts-only", "no"):
                    unclassified.append(f"{t}: {n} rows citing {sid}")
        elif d["rows"] == "all" and t in tp:
            s = reg.get(tp[t])
            if s is None:
                unclassified.append(f"{t}: provenance {tp[t]}")
            elif tp[t] not in carried and s["authority"] != "authored":
                barred.append(f"{t}: provenance {tp[t]}")
    check("no row the facts artefact carries cites an unclassified source",
          not unclassified, "; ".join(unclassified[:4]))
    check("no table the facts artefact carries whole has a share-alike or barred provenance",
          not barred, "; ".join(barred))
    # An authored table is carried when the grant covers every column the
    # prose pass measures in it, which a table the pass does not measure
    # passes on nothing; and the artefact's registry gives the authored
    # source no share-alike on the strength of that grant (PD-67).
    unmeasured = sorted(t for t, d in decl.items()
                        if d["rows"] == "all" and t in tp and tp[t] in reg
                        and reg[tp[t]]["authority"] == "authored" and not fa.measured(t))
    check("every authored table the facts artefact carries is one the prose pass measures",
          not unmeasured, ", ".join(unmeasured))

    # The rebuild: every share-alike row of a table it covers is rebuilt, so
    # none goes out as stored.
    rebuilt = fa.rebuild(con)
    ids = ",".join(str(i) for i in sorted(carried))
    unbuilt, left = [], []
    for t, spec in fa.RESOURCED.items():
        for (rid,) in con.execute(f'SELECT id FROM "{t}" WHERE source_id NOT IN ({ids})'):
            if rid in spec.get("left_out", {}):
                continue
            row = rebuilt[t].get(rid)
            if row is None or row.get("source_id") != fa.f1db_source(con):
                unbuilt.append(f"{t} {rid}")
        # A row left out is one the rebuild cannot reach and the declaration
        # does not carry: share-alike, and not rebuilt or selected.
        for rid in spec.get("left_out", {}):
            got = con.execute(f'SELECT source_id FROM "{t}" WHERE id = ?', (rid,)).fetchone()
            sel = con.execute(f'SELECT COUNT(*) FROM "{t}" WHERE id = ? AND {decl[t]["where"]}',
                              (rid,)).fetchone()[0]
            if got is None or got[0] in carried or rid in rebuilt[t] or sel:
                left.append(f"{t} {rid}")
    print(f"  [info] {sum(1 for d in decl.values() if d['rows'] not in (None, 'none'))} of "
          f"{len(decl)} tables carried; "
          + ", ".join(f"{len([r for r in rebuilt[t].values() if 'source_id' in r])} {t}"
                      for t in fa.RESOURCED) + " rows rebuilt from F1DB")
    barred_ids = {i for i, x in reg.items() if x["redistributable"] not in ("yes", "facts-only")}
    unfiltered = [t for t in fa.RESOURCED if not decl[t]["where"] or any(
        str(i) in re.findall(r"\d+", decl[t]["where"]) for i in barred_ids)]
    check("every table the facts artefact rebuilds selects its rows by source class",
          not unfiltered, ", ".join(unfiltered))
    check("every share-alike row of a table the facts artefact rebuilds is rebuilt from F1DB",
          not unbuilt, f"{len(unbuilt)}: " + ", ".join(unbuilt[:6]) if unbuilt else "")
    check("every row a rebuilt table leaves out is share-alike, and neither rebuilt nor carried",
          not left, ", ".join(left))
    # A circuit left out held no race here, so no race the artefact carries
    # names it and no F1DB layout reaches it, which is how the rebuild finds
    # a circuit.
    raced = [cid for cid in fa.RESOURCED["circuits"].get("left_out", {})
             if con.execute("SELECT 1 FROM races WHERE circuit_id = ?", (cid,)).fetchone()]
    check("every circuit the facts artefact leaves out held no race", not raced,
          ", ".join(raced))

    # Every column of a rebuilt table is classed, so a column added later
    # cannot ride out on a rebuilt row as the stored value.
    unclassed = []
    for t, spec in fa.RESOURCED.items():
        for c in decl[t]["columns"]:
            k = spec["columns"].get(c)
            if k not in fa.CLASSES:
                unclassed.append(f"{t}.{c}" + (f" ({k})" if k else ""))
        unclassed += [f"{t}.{c} (classed and left out)" for c in spec["columns"]
                      if c not in decl[t]["columns"]]
    check("every column of a table the facts artefact rebuilds says what it is on a rebuilt row",
          not unclassed, ", ".join(unclassed))

    # And the class is what rebuild() does: a column classed as rebuilt is
    # given a value on every rebuilt row, and a column rebuild() replaces is
    # classed as one it may replace.
    # A column classed not established is NULL on every rebuilt row, and
    # one classed as a rule's holds a value on some of them. (F1DB's value
    # can be NULL throughout: a winner's retirement status is.)
    replaced = ("f1db", "rule", "null", "cited")
    misclassed = set()
    for t, spec in fa.RESOURCED.items():
        rows = [r for r in rebuilt[t].values() if "source_id" in r]
        for c, k in spec["columns"].items():
            if c not in decl[t]["columns"]:
                continue
            given = sum(1 for r in rows if c in r)
            valued = sum(1 for r in rows if r.get(c) is not None)
            if (k in replaced) != (given == len(rows) and bool(rows)):
                misclassed.add(f"{t}.{c} ({k}, rebuilt on {given} of {len(rows)})")
            elif k == "null" and valued:
                misclassed.add(f"{t}.{c} (null, but given a value on {valued} rows)")
            elif k == "rule" and not valued:
                misclassed.add(f"{t}.{c} ({k}, but NULL on every rebuilt row)")
    check("every class of a rebuilt column is what the rebuild does with it",
          not misclassed, ", ".join(sorted(misclassed)))
    unbacked = []
    for t, spec in fa.RESOURCED.items():
        for c, k in spec["columns"].items():
            if k != "claimed":
                continue
            for (rid,) in con.execute(
                    f'SELECT id FROM "{t}" WHERE source_id NOT IN ({ids}) AND "{c}" IS NOT NULL'):
                if not con.execute(
                        f"SELECT 1 FROM claims WHERE tbl = ? AND row_key = ? AND field = ? "
                        f"AND source_id IN ({ids})", (t, str(rid), c)).fetchone():
                    unbacked.append(f"{t}.{c} {rid}")
    check("every claimed value on a rebuilt row has a claim citing a source carried",
          not unbacked, f"{len(unbacked)}: " + ", ".join(unbacked[:6]) if unbacked else "")

    # Prose. The pass's columns go unless granted; an authored table not
    # granted goes whole; and a screen on everything else carried, because
    # a written column the pass has never been told about would otherwise
    # ride out unmeasured.
    prose, screened = [], []
    for t, d in decl.items():
        if d["rows"] in (None, "none"):
            continue
        prose += [f"{t}.{c}" for c in d["columns"]
                  if c in fa.measured(t) and f"{t}.{c}" not in grant]
        types = {c[1]: c[2] for c in con.execute(f'PRAGMA table_info("{t}")')}
        for c in d["columns"]:
            if types.get(c) != "TEXT" or f"{t}.{c}" in grant:
                continue
            where = f"WHERE {d['where']}" if d["where"] else ""
            for (v,) in con.execute(f'SELECT DISTINCT "{c}" FROM "{t}" {where}'):
                if v and len(re.findall(r"[A-Za-z]{2,}", str(v))) > fa.PROSE_WORDS:
                    screened.append(f"{t}.{c}")
                    break
    check("the facts artefact carries no prose the prose pass measures that is not granted",
          not prose, ", ".join(prose))
    check(f"no other text column the facts artefact carries runs past {fa.PROSE_WORDS} words",
          not screened, ", ".join(screened) + " - declare it in UNGRANTED, or grant it"
          if screened else "")

    # A Wikipedia value on a row that does not cite Wikipedia: the claims say
    # where, column by column.
    # A column rebuild() writes from F1DB holds F1DB's value there instead,
    # as a race's circuit does (CR-38); left as stored, it fails like any.
    held = {t: {str(k): r for k, r in rows.items()} for t, rows in rebuilt.items()}
    claimed = []
    for t, k, c in fa.claimed_cells(con):
        value = held.get(t, {}).get(k, {}).get(c, "stored")
        if c in decl.get(t, {}).get("columns", ()) and value is not None \
                and (value == "stored" or not fa.from_f1db(t, c)):
            claimed.append(f"{t}.{c} {k}")
    check("the facts artefact holds NULL, or F1DB's own value, wherever a claim "
          "cites a share-alike source",
          not claimed, ", ".join(sorted(claimed)[:6]))
    if decl.get("claims", {}).get("rows") == "by source":
        about = con.execute(
            f"SELECT COUNT(*) FROM claims WHERE {decl['claims']['where']}").fetchone()[0]
        stray = [f"{t}.{c}" for t, c in con.execute(
            f"SELECT DISTINCT tbl, field FROM claims WHERE {decl['claims']['where']}")
            if c not in decl.get(t, {}).get("columns", ())]
        print(f"  [info] {about} claims carried")
        check("every claim the facts artefact carries is about a column it carries",
              not stray, ", ".join(stray))
    for t, spec in fa.UNSOURCED.items():
        if not spec["about"] or decl[t]["rows"] != "all":
            continue
        a, b = spec["about"]
        stray = [f"{x}.{y}" for x, y in con.execute(
            f'SELECT DISTINCT "{a}", "{b}" FROM "{t}" WHERE {decl[t]["where"]}')
            if y not in decl.get(x, {}).get("columns", ())]
        check(f"every {t} row the facts artefact carries is about a column it carries",
              not stray, ", ".join(stray))

    # The discrepancies go out without the values they compare and only
    # about a column the artefact carries - named here as well as in the
    # declaration, so that loosening the declaration fails (PM-74, #933).
    if decl["discrepancies"]["rows"] not in (None, "none"):
        leaked = [c for c in ("stored_value", "derived_value", "status_note")
                  if c in decl["discrepancies"]["columns"]]
        check("the facts artefact carries no discrepancy's compared values", not leaked,
              ", ".join(leaked))
        w = decl["discrepancies"]["where"]
        loose = [f"{x}.{y}" for x, y in con.execute(
            "SELECT DISTINCT tbl, field FROM discrepancies" + (f" WHERE {w}" if w else ""))
            if y not in decl.get(x, {}).get("columns", ())]
        check("every discrepancy the facts artefact carries is about a column it carries",
              not loose, ", ".join(loose[:6]))

    # A race whose circuit the rebuild does not take from F1DB's layout is on
    # a formula1.com calendar, not the venue harvest's.
    from data import current as _N
    no_layout = [f"{y} r{r}" for rid, y, r in con.execute(
        "SELECT id, year, round FROM races ORDER BY year, round")
        if "circuit_id" not in rebuilt["races"].get(rid, {}) and y not in _N.CALENDARS]
    check("every race whose circuit is not F1DB's layout's is on a formula1.com calendar",
          not no_layout, ", ".join(no_layout[:6]))
    for t, (governs, first, last) in fa.SPANS.items():
        span = cols_of[t][cols_of[t].index(first):cols_of[t].index(last) + 1]
        loose = [c for c in span if con.execute(
            f'SELECT 1 FROM "{t}" WHERE "{governs}" IS NULL AND "{c}" IS NOT NULL').fetchone()]
        check(f"every column of {t}'s {first}..{last} span is held only where {governs} cites a source",
              not loose, ", ".join(loose))

    # Keys. A carried value naming a row the artefact does not carry is a
    # dangling key in the file PD-54 writes.
    def carried_rows(t):
        w = decl[t]["where"]
        return f'(SELECT * FROM "{t}" WHERE {w})' if w else f'"{t}"'
    dangling = []
    for t, d in decl.items():
        if d["rows"] in (None, "none"):
            continue
        for f in con.execute(f'PRAGMA foreign_key_list("{t}")'):
            ref, col, to = f[2], f[3], f[4] or "id"
            if col not in d["columns"]:
                continue
            if decl.get(ref, {}).get("rows") in (None, "none"):
                dangling.append(f"{t}.{col} -> {ref} (left out)")
                continue
            n = con.execute(
                f'SELECT COUNT(*) FROM {carried_rows(t)} x WHERE x."{col}" IS NOT NULL '
                f'AND x."{col}" NOT IN (SELECT "{to}" FROM {carried_rows(ref)})').fetchone()[0]
            if n:
                dangling.append(f"{t}.{col} -> {ref}: {n}")
    check("every key the facts artefact carries names a row it carries", not dangling,
          "; ".join(dangling[:6]))
    # A key the schema gives no foreign key is found by its name: car_id is
    # a key into cars. KEYED declares the ones this finds, and the ones its
    # name does not give away (races.layout_key).
    named = []
    for t, d in decl.items():
        if d["rows"] in (None, "none"):
            continue
        fk = {f[3] for f in con.execute(f'PRAGMA foreign_key_list("{t}")')}
        for c in d["columns"]:
            if not c.endswith("_id") or c in fk or f"{t}.{c}" in fa.KEYED:
                continue
            stem = c[:-3]
            for ref in (stem + "s", stem):
                if decl.get(ref, {}).get("rows") == "none":
                    named.append(f"{t}.{c} -> {ref}")
    check("no column the facts artefact carries is named for a table it leaves out",
          not named, ", ".join(named) + " - declare it in KEYED" if named else "")

    # Where the rebuild leaves the artefact unlike f1.db, each difference has
    # to be one a rule predicts. Anything else is the rebuild being wrong, or
    # F1DB and f1.db disagreeing where nobody has said so.
    diffs = fa.differences(con, rebuilt)
    by = {}
    for t, rid, c, ours, theirs in diffs:
        by.setdefault((t, c), []).append((rid, ours, theirs))
    shared = {rid for (rid,) in con.execute(
        "SELECT id FROM race_entries WHERE shared_drive = 1")}
    race_of = dict(con.execute("SELECT id, race_id FROM race_entries").fetchall())
    open_fl = {int(k) for (k,) in con.execute(
        "SELECT row_key FROM discrepancies WHERE tbl = 'race_entries' "
        "AND field = 'fastest_lap' AND kind = 'f1db-fastest-lap' AND status = 'open'")}
    src = fa.F1DB(con)

    # The fastest lap of every race F1DB gives one for is exactly F1DB's
    # set, a tie shared as it shares it - read here from F1DB's file, not
    # from rebuild(), so that an extra or a missing credit fails even in a
    # race whose difference from f1.db is otherwise allowed.
    wrong_fl = []
    entry_of = {}
    for eid, rid, did in con.execute("SELECT id, race_id, driver_id FROM race_entries"):
        entry_of.setdefault(rid, {})[did] = eid
    for rid, (y, r) in {rid: (y, r) for rid, y, r in con.execute(
            "SELECT id, year, round FROM races")}.items():
        theirs = {src.ours(x["driver_id"]) for x in src.fastest.get((y, r), [])}
        if not theirs or rid not in entry_of:
            continue
        got = {d for d, eid in entry_of[rid].items()
               if rebuilt["race_entries"].get(eid, {}).get("fastest_lap") == 1}
        shares = {rebuilt["race_entries"][entry_of[rid][d]].get("fastest_lap_shared")
                  for d in got}
        if got != theirs or shares != {len(theirs)}:
            wrong_fl.append(f"{y} r{r}")
    check("every rebuilt fastest lap is F1DB's, a tie shared as F1DB shares it",
          not wrong_fl, ", ".join(wrong_fl[:6]))
    # Every rebuilt circuit is F1DB's (CR-130): the layout of the last race
    # there f1.db gives one for, its length and turns from F1DB's
    # outline file, and the rest from F1DB's register entry for that
    # layout's circuit. Found here from f1.db's races and the files, not
    # from rebuild(), so a rebuild reaching the wrong layout or entry fails.
    outline = {o["layout_id"]: o for o in fa._f1db("circuit_outlines.txt")}
    entry = {e["circuit_id"]: e for e in fa._f1db("f1db_circuits.txt")}
    kinds = {"RACE": "permanent", "ROAD": "road", "STREET": "street"}
    circuit_f1db, wrong_circuit = set(), []
    for cid, name in con.execute(
            f"SELECT id, name FROM circuits WHERE source_id NOT IN ({ids})"):
        if cid in fa.RESOURCED["circuits"].get("left_out", {}):
            continue
        lay = con.execute("""SELECT f1db_layout_id FROM races WHERE circuit_id = ?
            AND f1db_layout_id IS NOT NULL ORDER BY year DESC, round DESC LIMIT 1""",
                          (cid,)).fetchone()
        o = outline.get(lay[0]) if lay else None
        e = entry.get(o["circuit_id"]) if o else None
        got = rebuilt["circuits"].get(cid, {})
        if e is None:
            wrong_circuit.append(f"{cid}: no F1DB layout or entry")
            continue
        want = {"official_name": e["full_name"], "locality": e["place_name"],
                "country": src.countries.get(e["country_id"]),
                "circuit_type": kinds.get(e["type"]),
                "direction": (e["direction"] or "").lower().replace("_", "-"),
                "length_km": float(o["length_km"]) if o["length_km"] else None,
                "turns": int(o["turns"]) if o["turns"] else None,
                "name": name if fa._fold(name) in (fa._fold(e["name"]), fa._fold(e["full_name"]))
                else e["name"]}
        for c, v in want.items():
            if got.get(c, "unbuilt") != v:
                wrong_circuit.append(f"{cid}.{c}: {got.get(c, 'unbuilt')!r}, F1DB's {v!r}")
            else:
                circuit_f1db.add((cid, c))
    check("every rebuilt circuit is F1DB's, through the layout its last race ran",
          not wrong_circuit, "; ".join(wrong_circuit[:5]))
    key_of = {rid: (y, r) for rid, y, r in con.execute("SELECT id, year, round FROM races")}
    unexplained, notes = [], Counter()
    cells = fa.claimed_cells(con)
    for (t, c), rows in sorted(by.items()):
        kind = fa.RESOURCED.get(t, {}).get("columns", {}).get(c)
        for rid, ours, theirs in rows:
            if kind == "null" and theirs is None:
                notes[f"{t}.{c} not established"] += 1
            elif t == "race_entries" and c in fa.SHARED_DRIVE_BLANKS and theirs is None \
                    and rid in shared:
                notes["shared drives' F1DB row blank"] += 1
            elif t == "race_entries" and c in ("fastest_lap", "fastest_lap_shared") \
                    and race_of[rid] in open_fl:
                notes["fastest laps in an open discrepancy with F1DB"] += 1
            elif t == "race_entries" and c == "pole" and theirs is None \
                    and key_of[race_of[rid]] not in src.results:
                notes["poles on races F1DB's release does not yet hold"] += 1
            elif t == "race_entries" and c in ("fastest_lap", "fastest_lap_shared") \
                    and theirs is None and key_of[race_of[rid]] not in src.fastest:
                notes["fastest laps F1DB does not state"] += 1
            elif theirs is None and c in decl[t]["nulled"] and (t, str(rid), c) in cells:
                notes["values a claim cites a share-alike source for"] += 1
            elif t == "circuits" and (rid, c) in circuit_f1db:
                notes["circuit values F1DB gives otherwise than the register (CR-130)"] += 1
            elif t == "source_registry" and c == "share_alike" and theirs == 0 \
                    and reg[rid]["authority"] == "authored":
                notes["authored sources with no share-alike in the file (PD-67)"] += 1
            else:
                unexplained.append(f"{t}.{c} {rid}: {ours!r} -> {theirs!r}")
    print("  [info] the facts artefact differs from f1.db: "
          + (", ".join(f"{n} {k}" for k, n in sorted(notes.items())) or "nowhere"))
    check("every difference the F1DB rebuild makes from f1.db is one a rule predicts",
          not unexplained, f"{len(unexplained)}: " + "; ".join(unexplained[:5])
          if unexplained else "")

    # The crosswalk covers every grand prix the rebuilt races ran under.
    walk, bad = fa.crosswalk(con, src)
    used = {src.gp[(y, r)]["grand_prix_id"] for y, r in con.execute(
        f"SELECT year, round FROM races WHERE source_id NOT IN ({ids})")
        if (y, r) in src.gp}
    check("every F1DB grand prix a rebuilt race ran under is one row of grands_prix",
          not (used & set(bad)), ", ".join(sorted(used & set(bad))))


# ---------------------------------------------------------------------------
# WHERE EACH COLUMN HAS ITS VALUES FROM
#
# DA-30 (#622). column_origin is the facts artefact's declaration read column
# by column (tools/facts_artefact.py origins()), and the ruling of 2026-10-06
# was that it state no origin that declaration has not established. So it is
# derived again here and compared whole, and then held from outside the
# derivation: the columns the declarations name are collected here from the
# declarations themselves, and every other column must read NULL, so no
# fallback to a row's source_id or a table's provenance row can creep in
# behind them, whatever order origins() tries its rules in.
# ---------------------------------------------------------------------------
@section("WHERE EACH COLUMN HAS ITS VALUES FROM")
def column_origin():
    from data import current as _N
    fa = _tool("facts_artefact")
    stored = [tuple(r) for r in con.execute(
        "SELECT tbl, col, origin, via, rule FROM column_origin")]
    derived = [tuple(r) for r in fa.origins(con)]
    extra = sorted(set(stored) - set(derived), key=repr)
    missing = sorted(set(derived) - set(stored), key=repr)
    check("column_origin is the facts artefact's declaration, derived again",
          not extra and not missing,
          "; ".join([f"stored {r}" for r in extra[:3]] + [f"derived {r}" for r in missing[:3]]))

    # From PRAGMA, not from origins(): one row for every column, and none
    # for a column that is not there.
    order = {t: [c[1] for c in con.execute(f'PRAGMA table_info("{t}")')]
             for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                                     "AND name NOT LIKE 'sqlite_%'")}
    columns = {(t, c) for t, cs in order.items() for c in cs}
    named = [(t, c) for t, c, *_ in stored]
    twice = sorted({k for k in named if named.count(k) > 1})
    odd = ([f"{t}.{c} has none" for t, c in sorted(columns - set(named))]
           + [f"{t}.{c} is no column" for t, c in sorted(set(named) - columns)]
           + [f"{t}.{c} twice" for t, c in twice])
    check("column_origin has one row for every column of every table, and no other",
          bool(columns) and not odd, ", ".join(odd[:6]))

    # What the declarations name, read from them and not from origins().
    reached = set()
    for t, cs in order.items():
        fks = {f[3]: f[2] for f in con.execute(f'PRAGMA foreign_key_list("{t}")')}
        own = fa.UNSOURCED.get(t, {}).get("own", [])
        for c in cs:
            name = f"{t}.{c}"
            if (t in fa.APPARATUS or fks.get(c) == "source_registry"
                    or fks.get(c) == "provenance" or c in fa.ROW_APPARATUS
                    or (c == "source" and "source_id" in cs)
                    or name in fa.UNGRANTED or (t, c) in _N.CLAIM_FIELDS
                    or c in fa.measured(t) or c in own or name in fa.granted()
                    or name in fa.RECOUNTED or t in fa.RECOUNTED):
                reached.add((t, c))
    for t, (governs, first, last) in fa.SPANS.items():
        reached.add((t, governs))
        reached.update((t, c) for c in order[t][order[t].index(first):order[t].index(last) + 1])
    origin = {(t, c): (o, via) for t, c, o, via, _ in stored}
    unfounded = sorted(f"{t}.{c} ({o})" for (t, c), (o, _) in origin.items()
                       if o is not None and (t, c) not in reached)
    check("no column the declarations do not name has an origin",
          bool(reached) and not unfounded, ", ".join(unfounded[:6]))

    # `derived` is what build.py counts in f1.db, which RECOUNTED names; a
    # class that describes the artefact's rebuilt rows (RESOURCED) is not
    # read for f1.db's.
    counted = sorted(f"{t}.{c}" for (t, c), (o, _) in origin.items()
                     if o == "derived" and f"{t}.{c}" not in fa.RECOUNTED
                     and t not in fa.RECOUNTED)
    check("every derived origin is a figure RECOUNTED names", not counted,
          ", ".join(counted[:6]))

    # A `span` origin names a column of its own row.
    bad = sorted(f"{t}.{c}" for (t, c), (o, via) in origin.items()
                 if o == "span" and via not in order.get(t, ()))
    check("every span origin names a column of its own table", not bad, ", ".join(bad[:6]))
    held = dict(con.execute("SELECT COALESCE(origin, 'not established'), COUNT(*) "
                            "FROM column_origin GROUP BY 1").fetchall())
    print("  [info] column origins: " + ", ".join(f"{n} {k}" for k, n in sorted(held.items())))


# ---------------------------------------------------------------------------
# WHAT A ROW IS, AND WHAT THE SCHEMA SAYS OF EACH COLUMN
#
# DA-21. data_dictionary is schema.sql's comments attached to the tables and
# columns SQLite holds (tools/data_dictionary.py). Deriving it again only
# shows it is not stale, so the rest is held from outside the derivation: the
# objects and columns are read from PRAGMA, schema.sql's comment lines are
# counted here by a scan of its own, and each table's grain is held to the
# table's rows.
# ---------------------------------------------------------------------------
@section("WHAT A ROW IS, AND WHAT THE SCHEMA SAYS OF EACH COLUMN")
def data_dictionary():
    from data import current as _N
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "schema.sql"), encoding="utf-8") as f:
        schema = f.read()
    stored = [tuple(r) for r in con.execute(
        """SELECT tbl, position, col, kind, grain, grain_key, type, nullable, description
             FROM data_dictionary""")]
    derived = [tuple(r) for r in _tool("data_dictionary").rows(con, schema)]
    extra = sorted(set(stored) - set(derived), key=repr)
    missing = sorted(set(derived) - set(stored), key=repr)
    check("data_dictionary is schema.sql's comments, derived again",
          bool(stored) and not extra and not missing,
          "; ".join([f"stored {r[0]}.{r[2]}" for r in extra[:3]]
                    + [f"derived {r[0]}.{r[2]}" for r in missing[:3]]))

    # One row for each table and view and each of their columns, at its place.
    held = {("f1.db", 0, None, "database")}
    objects = con.execute("SELECT name, type FROM sqlite_master WHERE type IN "
                          "('table', 'view') AND name NOT LIKE 'sqlite_%'").fetchall()
    for name, kind in objects:
        held.add((name, 0, None, kind))
        held.update((name, at, c[1], kind) for at, c in enumerate(
            con.execute(f'PRAGMA table_info("{name}")'), 1))
    named = {r[:4] for r in stored}
    check("data_dictionary has a row for every table, view and column, and no other",
          bool(objects) and named == held,
          ", ".join(f"{t}.{c or 'itself'}" for t, _, c, _ in
                    sorted(named ^ held, key=repr)[:6]))

    # Every line of comment in schema.sql is in some row, bar the headings and
    # what is written inside a view's SQL, which sqlite_master carries. A
    # comment starts at the first `--`: no string in the schema holds one.
    said = {line.strip() for r in stored for line in (r[8] or "").split("\n")}
    grains = " ".join(f"Grain: {r[4]}. Key: {r[5]}." for r in stored if r[4])
    lines, lost, view, grain = 0, [], False, False
    for n, line in enumerate(schema.split("\n"), 1):
        view = view or line.startswith("CREATE VIEW")
        code, dashes, comment = line.partition("--")
        comment = comment.strip()
        grain = line.startswith("--") and (grain or comment.startswith("Grain: "))
        if dashes and not view and comment and not re.match("[-=]{5}", comment):
            lines += 1
            # One value of a CHECK's list is stored with the value before it.
            value = re.match(r"\s*('[^']*')", code)
            if (comment not in said and not (grain and comment in grains)
                    and not (value and f"{value.group(1)}: {comment}" in said)):
                lost.append(f"line {n}: {comment[:50]}")
        if view and code.rstrip().endswith(";"):
            view = False
    check("every comment line in schema.sql outside a view's SQL is in data_dictionary",
          lines > 1000 and not lost, "; ".join(lost[:4]) or f"{lines} lines")

    # The grain, against the rows. GROUP BY counts NULLs as one value, so a
    # key that holds one is compared the way the dictionary says to join it.
    # An empty table's rows prove nothing, so its key is one the schema
    # declares.
    repeated, unruled, unpublished = [], [], []
    stated = [(r[0], r[5].split(", ")) for r in stored if r[4]]
    for t, key in stated:
        cols = ", ".join(f'"{c}"' for c in key)
        total, distinct = con.execute(
            f'SELECT (SELECT COUNT(*) FROM "{t}"), '
            f'(SELECT COUNT(*) FROM (SELECT 1 FROM "{t}" GROUP BY {cols}))').fetchone()
        if total != distinct:
            repeated.append(f"{t} ({cols}): {total - distinct} repeated")
        if not total:
            unique = [[c[2] for c in con.execute(f'PRAGMA index_info("{i[1]}")')]
                      for i in con.execute(f'PRAGMA index_list("{t}")') if i[2]]
            unique.append([c[1] for c in con.execute(f'PRAGMA table_info("{t}")') if c[5]])
            if sorted(key) not in [sorted(u) for u in unique if None not in u]:
                unruled.append(f"{t} ({cols})")
        published = _N.ID_STABILITY.get(t, (None, None))[1]
        if published and sorted(published) != sorted(key):
            unpublished.append(f"{t}: {', '.join(published)}")
    # A local copy's timing tables may hold a NULL in a key their UNIQUE lets
    # repeat, so there this warns.
    verdict = warn if LOCAL_TIMING else check
    verdict("no two rows of a table share its grain's key", bool(stated) and not repeated,
            "; ".join(repeated[:4]) or f"{len(stated)} tables")
    check("an empty table's grain is keyed as the schema declares it unique", not unruled,
          "; ".join(unruled))
    check("a grain is keyed on the natural key ID_STABILITY publishes, where it does",
          not unpublished, "; ".join(unpublished[:4]))

    # SQLite lets a primary key that is not an INTEGER hold NULL, so what
    # `nullable` = 0 says of one is held to the rows.
    nulls = [f"{t}.{c}" for t, _, c, _, _, _, _, nullable, _ in stored
             if nullable == 0 and con.execute(
                 f'SELECT 1 FROM "{t}" WHERE "{c}" IS NULL LIMIT 1').fetchone()]
    check("no column data_dictionary calls not nullable holds NULL", not nulls,
          ", ".join(nulls[:6]))


@section('ILLUSTRATION AND GEOMETRY')
def illustration_and_geometry():
    # Two tables that hold pointers to things this repository does not contain:
    # a photograph on Wikimedia Commons, and a shape in OpenStreetMap. Neither
    # stores the thing itself, so what has to hold is that the pointer is legal
    # to follow and that the shape agrees with a number held independently.

    nimg = con.execute("SELECT COUNT(*) FROM article_images").fetchone()[0]
    ngeo = con.execute(f"SELECT COUNT(*) FROM {GEO}").fetchone()[0]
    print(f"  [info] {nimg} article images, {ngeo} circuit centrelines")
    H = harvest_module()

    if nimg:
        # A file hosted locally on en.wikipedia.org is local BECAUSE it is
        # non-free; that is what local upload is for. Linking one would be a
        # licence violation that looks exactly like a working feature.
        #
        # The category route (AF-42) asks Commons itself, which answers
        # 'local' about its own files; its harvest checks the answering host
        # and the File namespace instead and records 'commons'. The pairing is
        # also a CHECK in schema.sql; this is where a loosened schema shows.
        local = con.execute("""SELECT COUNT(*) FROM article_images
            WHERE NOT ((route IN ('article', 'circuit', 'driver')
                        AND repository = 'shared')
                    OR (route IN ('category', 'circuit_gallery', 'race')
                        AND repository = 'commons'))"""
                            ).fetchone()[0]
        check("every linked image is on Wikimedia Commons, not a local upload",
              local == 0, f"{nimg} files")

        # Attribution is a condition of CC BY and CC BY-SA, which is what almost
        # all of these are. No author means no permission.
        anon = con.execute("""SELECT COUNT(*) FROM article_images
            WHERE COALESCE(NULLIF(TRIM(COALESCE(artist, '')), ''),
                           NULLIF(TRIM(COALESCE(credit, '')), '')) IS NULL"""
                           ).fetchone()[0]
        check("every image names someone to attribute it to", anon == 0)

        # And the name it shows is a name. A page credits the artist, or the
        # credit where there is no artist (web/src/lib/commons.js
        # attribution()), and Commons sometimes fills the field with its own
        # boilerplate - "Own work", or the opening of its licence sentence -
        # which shown alone credits nobody (PD-64 review).
        boiler = [f"{f}: {H.credit_shown(a, c)!r}" for f, a, c in con.execute(
            "SELECT file_name, artist, credit FROM article_images")
            if H.CREDIT_BOILERPLATE.match(H.credit_shown(a, c) or "")]
        check("no image is credited with Commons boilerplate instead of a name",
              not boiler, "; ".join(boiler[:3]))

        # Every route's harvest stores the two fields as the credit rule
        # leaves them (data/harvest.py clean_credit, CR-70): no licence
        # paragraph printed as the credit, and no "Unknown author" shown
        # where the credit names the source. A field no rule touches comes
        # back unchanged, so the stored pair must be its own image.
        unclean = [f"{f}: {(a or '')[:40]!r}" for f, a, c in con.execute(
            "SELECT file_name, artist, credit FROM article_images")
            if H.clean_credit(a or None, c or None) != (a or None, c or None)]
        check("every image's artist and credit are as the credit rule "
              "leaves them", not unclean,
              f"{len(unclean)}: " + "; ".join(unclean[:3]))
        # The two rules a reader would see broken, each on its own so a
        # failure says which: no shown credit carries a licence sentence,
        # and none is the unknown-author value while the credit holds a
        # source.
        para = [f for f, a, c in con.execute(
            "SELECT file_name, artist, credit FROM article_images")
            if H.CREDIT_LICENCE.search(H.credit_shown(a, c) or "")]
        check("no image is credited with a licence paragraph", not para,
              "; ".join(para[:3]))
        unknown = [f for f, a, c in con.execute(
            "SELECT file_name, artist, credit FROM article_images")
            if H.CREDIT_UNKNOWN.match(H.credit_shown(a, c) or "")
            and H.credit_names_somebody(c)]
        check("no image is credited 'Unknown author' where its credit names "
              "the source", not unknown, "; ".join(unknown[:3]))

        nolic = con.execute("SELECT COUNT(*) FROM article_images "
                            "WHERE licence IS NULL OR TRIM(licence) = ''"
                            ).fetchone()[0]
        # The stored thumbnail address (VD-23) is followed by every reader's
        # browser without anything checking it on the way, so it has to be
        # the file the row credits and not merely a Wikimedia URL. Commons
        # files its pixels under the MD5 of the file's own name - /a/ab/Name
        # - so the address is checked against the row's file_name here,
        # which the harvest cannot have got right by accident. An original
        # narrower than the width asked is served as itself (/a/ab/Name); a
        # thumbnail carries the width after it (/thumb/a/ab/Name/960px-Name),
        # and a vector or TIFF original a rendered extension after that. The
        # last segment is held to that shape too, so a thumb path whose tail
        # names another file, or nothing, does not pass on the folder alone.
        import hashlib as _hashlib
        import urllib.parse as _up
        misaddressed, nthumb = [], 0
        for key, file_name, url in con.execute(
                """SELECT COALESCE(article, chassis_id, circuit_id,
                                   driver_id, 'race ' || race_id), file_name,
                          thumb_url
                   FROM article_images WHERE thumb_url IS NOT NULL"""):
            nthumb += 1
            name = file_name.removeprefix("File:").replace(" ", "_")
            md5 = _hashlib.md5(name.encode("utf-8")).hexdigest()
            parts = _up.urlsplit(url)
            path = _up.unquote(parts.path)
            shard = f"/wikipedia/commons/{md5[0]}/{md5[:2]}/{name}"
            thumb = f"/wikipedia/commons/thumb/{md5[0]}/{md5[:2]}/{name}/"
            tail = re.compile(r"\d+px-" + re.escape(name)
                              + r"(\.(png|jpg))?")
            ok = (parts.scheme == "https" and not parts.query
                  and parts.netloc in ("upload.wikimedia.org",
                                       "thumb.wikimedia.org")
                  and (path == shard or (path.startswith(thumb)
                                         and tail.fullmatch(
                                             path[len(thumb):]))))
            if not ok:
                misaddressed.append(f"{key}: {url}")
        check("every stored thumbnail address is its own row's file on "
              "Wikimedia's media servers", not misaddressed,
              f"{nthumb} of {nimg} carry one" if not misaddressed
              else "; ".join(misaddressed[:3]))

        check("every image states its own licence", nolic == 0,
              f"{con.execute('SELECT COUNT(DISTINCT licence) FROM article_images').fetchone()[0]} distinct licences in use")

        # An image keyed on an article no chassis claims describes nothing here.
        orphan = con.execute("""SELECT COUNT(*) FROM article_images i
            WHERE i.route = 'article' AND NOT EXISTS
                  (SELECT 1 FROM chassis c WHERE c.article = i.article)"""
                             ).fetchone()[0]
        check("every image belongs to an article a chassis claims", orphan == 0)

        # A category-route image belongs to a chassis with NO article: where
        # there is one, the stronger route governs and the weaker is not a
        # fallback anyone chose.
        stray = con.execute("""SELECT COUNT(*) FROM article_images i
            WHERE i.route = 'category' AND NOT EXISTS
                  (SELECT 1 FROM chassis c WHERE c.id = i.chassis_id
                                             AND c.article IS NULL)"""
                            ).fetchone()[0]
        check("every category image belongs to a chassis no article describes",
              stray == 0)

        # The circuit route (VD-61), re-applied from the database and the
        # declarations rather than trusted from the harvest: the circuit's
        # article is about the circuit as a whole - not a section of a larger
        # one, not a race - and the file is an aerial photograph, with no
        # copyright mark in its name, that names the circuit by one of its
        # venue names (data/harvest.py circuit_name_forms: never a bare
        # place). The name is tested more loosely than the harvest's
        # word-boundary test, as a run of the file name's letters and digits,
        # so that it is a second route to the harvest's answer rather than
        # the harvest's code run twice.
        linked = {r["circuit_id"]: r["linked_as"]
                  for r in H.load_circuit_articles()}
        not_place = []
        for r in con.execute("""SELECT i.circuit_id, i.file_name,
                    i.confidence, i.name_matches, c.article,
                    c.article_section, c.name, c.official_name
                FROM article_images i
                LEFT JOIN circuits c ON c.id = i.circuit_id
                WHERE i.route = 'circuit'"""):
            cid, f = r["circuit_id"], r["file_name"]
            forms = H.circuit_name_forms(r["article"], linked.get(cid),
                                         r["name"], r["official_name"])
            if r["article"] is None:
                not_place.append(f"{cid}: no article is mapped to it")
            elif r["article_section"] is not None:
                not_place.append(f"{cid}: its article is a section of "
                                 f"{r['article']}")
            elif cid in H.CIRCUIT_ARTICLE_NOT_THE_CIRCUIT:
                not_place.append(f"{cid}: its article is not about the "
                                 f"circuit")
            elif not (f.lower().endswith(H.CIRCUIT_PHOTOGRAPH_SUFFIX)
                      and H.CIRCUIT_PHOTOGRAPH.search(f)):
                not_place.append(f"{cid}: {f} is not an aerial photograph")
            elif H.CIRCUIT_PHOTOGRAPH_MARKED.search(f):
                not_place.append(f"{cid}: {f} carries a copyright mark")
            elif not H.circuit_file_names(f, forms):
                not_place.append(f"{cid}: {f} does not name the circuit")
            elif r["confidence"] != "unverified" or r["name_matches"] != 1:
                not_place.append(f"{cid}: held at {r['confidence']}, "
                                 f"name_matches {r['name_matches']}")
        ncirc = con.execute("SELECT COUNT(*) FROM article_images "
                            "WHERE route = 'circuit'").fetchone()[0]
        check("every circuit image is an aerial photograph naming its "
              "circuit, from an article about the circuit as a whole, at "
              "'unverified'", not not_place,
              "; ".join(not_place[:3]) if not_place
              else f"{ncirc} circuits")

        # The circuit gallery (AF-97), from the database and by another road
        # than the harvest's where there is one: the file's name, read as
        # letters run together, holds a word that tells the circuit apart;
        # the category's words are one of the circuit's own names', in any
        # order, and more than a town's unless they are the article's whole
        # title, or the category is declared, so that it cannot vouch for
        # itself; one category is one circuit's; and no photograph is shown
        # twice, the one the page heads itself with included. The caps, the
        # declared categories, the words any circuit's name may hold, the
        # words that say a file is of something else and what counts as one
        # photograph are the harvest's own.
        declared_for = {**H.CIRCUIT_GALLERY_CATEGORY_NAMED,
                        **H.CIRCUIT_GALLERY_CATEGORY}

        def telling(text):
            return frozenset(w for w in H.name_words(text).split()
                             if w not in H.CIRCUIT_GENERIC_WORDS)
        off_place, gallery = [], {}
        for r in con.execute("""SELECT i.circuit_id, i.file_name, i.category,
                    i.artist, i.credit, i.confidence, i.name_matches,
                    i.description, c.article, c.article_section, c.name,
                    c.official_name, h.file_name AS heads
                FROM article_images i
                LEFT JOIN circuits c ON c.id = i.circuit_id
                LEFT JOIN article_images h ON h.route = 'circuit'
                                          AND h.circuit_id = i.circuit_id
                WHERE i.route = 'circuit_gallery'
                ORDER BY i.circuit_id, i.file_name"""):
            cid, f = r["circuit_id"], r["file_name"]
            gallery.setdefault(cid, []).append(r)
            named = [telling(n) for n in (r["article"], r["name"],
                                          r["official_name"])]
            whole = frozenset(
                H.name_words((r["category"] or "")[len("Category:"):]).split())
            title = telling((r["category"] or "")[len("Category:"):])
            told = {w for n in (*named, title) for w in n if len(w) >= 4}
            letters = re.sub(r"[^a-z0-9]", "", H.name_words(f))
            if r["article"] is None or r["article_section"] is not None \
                    or cid in H.CIRCUIT_ARTICLE_NOT_THE_CIRCUIT:
                off_place.append(f"{cid}: no article about the circuit as a "
                                 f"whole is mapped to it")
            elif (r["category"] != declared_for[cid] if cid in declared_for
                  else not title or title not in named
                  or (title == whole and whole != frozenset(
                      H.name_words(r["article"]).split()))):
                off_place.append(f"{cid}: {r['category']} is not named as the "
                                 f"circuit is, nor declared for it")
            elif not any(w in letters for w in told):
                off_place.append(f"{cid}: {f} does not name the circuit")
            elif f in H.CIRCUIT_GALLERY_NOT_TAKEN or (
                    H.CIRCUIT_GALLERY_ELSEWHERE.search(
                        H.name_words(os.path.splitext(f)[0][len("File:"):]))
                    or H.RACE_PHOTOGRAPH_ELSEWHERE.search(f)):
                off_place.append(f"{cid}: {f} is of something else")
            elif not f.lower().endswith((".jpg", ".jpeg")):
                off_place.append(f"{cid}: {f} is not a JPEG")
            elif "(c)" in f.lower() or "\u00a9" in f:
                off_place.append(f"{cid}: {f} carries a copyright mark")
            elif re.search(r"\bpermission\b",
                           f"{r['artist']} {r['credit']}", re.I):
                off_place.append(f"{cid}: {f} is credited on somebody "
                                 f"else's permission")
            elif r["confidence"] != "catalogued" or r["name_matches"] != 1:
                off_place.append(f"{cid}: held at {r['confidence']}, "
                                 f"name_matches {r['name_matches']}")
            elif r["heads"] and (H.circuit_gallery_twin_key(r["heads"])
                                 == H.circuit_gallery_twin_key(f)):
                off_place.append(f"{cid}: {f} is the photograph the page "
                                 f"heads itself with")
            elif r["description"] is not None and (
                    not r["description"].strip()
                    or re.search(r"[<>|\n]|https?:|\[\[", r["description"])
                    or len(r["description"]) > H.CIRCUIT_GALLERY_DESCRIPTION + 1):
                off_place.append(f"{cid}: {f} carries a description no alt "
                                 f"text can be")
        for cid, rs in gallery.items():
            if len(rs) > H.CIRCUIT_GALLERY_KEPT:
                off_place.append(f"{cid}: {len(rs)} photographs")
            shots = {H.circuit_gallery_twin_key(r["file_name"]) for r in rs}
            if len(shots) < len(rs):
                off_place.append(f"{cid}: two versions of one photograph")
            by = {}
            for r in rs:
                who = H.circuit_gallery_author(r["artist"], r["credit"])
                by[who] = by.get(who, 0) + 1
            off_place += [f"{cid}: {n} photographs by {who}" for who, n in
                          by.items() if n > H.CIRCUIT_GALLERY_PER_AUTHOR]
        off_place += [f"{cid} and {cats} do not pair" for cid, cats in
                      con.execute("""SELECT GROUP_CONCAT(DISTINCT circuit_id),
                          GROUP_CONCAT(DISTINCT category) FROM article_images
                          WHERE route = 'circuit_gallery'
                          GROUP BY category HAVING COUNT(DISTINCT circuit_id) > 1
                          UNION ALL SELECT circuit_id,
                          GROUP_CONCAT(DISTINCT category) FROM article_images
                          WHERE route = 'circuit_gallery'
                          GROUP BY circuit_id HAVING COUNT(DISTINCT category) > 1""")]
        off_place += [f"{f} is kept for {n} circuits" for f, n in con.execute(
            """SELECT file_name, COUNT(*) FROM article_images
               WHERE route IN ('circuit', 'circuit_gallery')
               GROUP BY file_name HAVING COUNT(DISTINCT circuit_id) > 1""")]
        check("every circuit gallery photograph is a JPEG naming its circuit, "
              "from the one Commons category that is that circuit's",
              not off_place,
              "; ".join(off_place[:3]) if off_place
              else f"{sum(map(len, gallery.values()))} photographs of "
                   f"{len(gallery)} circuits")
        # A circuit with none is declared, with its reason, and a declaration
        # goes when the circuit has some: known_gaps #27 counts them.
        without = {cid for (cid,) in con.execute("SELECT id FROM circuits")
                   } - set(gallery)
        declared = set(H.CIRCUIT_GALLERY_NONE)
        check("every circuit without a gallery is declared in "
              "CIRCUIT_GALLERY_NONE, and no other", without == declared,
              f"{len(declared)} declared" if without == declared
              else "undeclared: " + ", ".join(sorted(without - declared))
              + "; has some: " + ", ".join(sorted(declared - without)))

        # The race route (PD-64), re-applied from the database: the category
        # is the one data/harvest.py race_category() names for the race's
        # season and name - so a row cannot carry a category chosen by hand -
        # the race was run, the file is a JPEG with no copyright mark in its
        # name and nothing there saying it was taken elsewhere or another
        # year, no name test is claimed for it, no credit leans on somebody
        # else's permission, no race keeps two versions of one photograph or
        # a photograph another race keeps, and no race keeps more than
        # RACE_PHOTOGRAPHS_KEPT. The rung is a warning below, beside the
        # category route's, because a person may one day move it.
        off_race, twins = [], {}
        for r in con.execute("""SELECT i.race_id, i.category, i.file_name,
                    i.confidence, i.name_matches, i.artist, i.credit,
                    r.year, r.name_used, r.status
                FROM article_images i LEFT JOIN races r ON r.id = i.race_id
                WHERE i.route = 'race'"""):
            rid, f = r["race_id"], r["file_name"]
            twins.setdefault((rid, H.race_twin_key(f)), []).append(f)
            if r["year"] is None:
                off_race.append(f"race {rid}: no such race")
            elif r["category"] != H.race_category(r["year"], r["name_used"]):
                off_race.append(f"race {rid}: {r['category']} is not "
                                f"{H.race_category(r['year'], r['name_used'])}")
            elif r["status"] != "completed":
                off_race.append(f"race {rid}: not yet run")
            elif not f.lower().endswith(H.RACE_PHOTOGRAPH_SUFFIX):
                off_race.append(f"race {rid}: {f} is not a JPEG")
            elif H.RACE_PHOTOGRAPH_MARKED.search(f):
                off_race.append(f"race {rid}: {f} carries a copyright mark")
            elif (H.RACE_PHOTOGRAPH_ELSEWHERE.search(f)
                  or H.race_file_names_another_season(f, r["year"])):
                off_race.append(f"race {rid}: {f} says it was taken "
                                f"elsewhere or another year")
            elif r["name_matches"] != 0:
                off_race.append(f"race {rid}: {f} claims a name test the "
                                f"race route does not make")
            elif any(H.CREDIT_PERMISSION.search(r[c] or "")
                     for c in ("artist", "credit")):
                off_race.append(f"race {rid}: {f} is credited on somebody "
                                f"else's permission")
        off_race += [f"race {rid}: {' and '.join(fs)} are one photograph"
                     for (rid, _k), fs in twins.items() if len(fs) > 1]
        off_race += [f"{f} is kept for {n} races" for f, n in con.execute(
            """SELECT file_name, COUNT(DISTINCT race_id) FROM article_images
               WHERE route = 'race' GROUP BY file_name HAVING COUNT(DISTINCT race_id) > 1""")]
        crowded = con.execute("""SELECT race_id, COUNT(*) FROM article_images
            WHERE route = 'race' GROUP BY race_id HAVING COUNT(*) > ?""",
                              (H.RACE_PHOTOGRAPHS_KEPT,)).fetchall()
        off_race += [f"race {rid}: {n} photographs" for rid, n in crowded]
        nrace, nraces = con.execute("""SELECT COUNT(*), COUNT(DISTINCT race_id)
            FROM article_images WHERE route = 'race'""").fetchone()
        check("every race image is a JPEG filed under its own race's Commons "
              "category, of a race that was run",
              not off_race,
              "; ".join(off_race[:3]) if off_race
              else f"{nrace} photographs of {nraces} races")

        # The driver route (PD-18). The harvest and the build hold a portrait
        # to the register's name and the article's; this holds it to a third,
        # F1DB's own id for the driver, every word of which the Commons
        # category must carry - so `carlos-sainz-jr` is not answered by his
        # father's category. Up to its year or event the title may hold the
        # driver's names and nothing more, which leaves out their helmets,
        # and an event must open on its year. The pilot is one season's drivers, a face is
        # nobody else's, and the rung is the one that claims nothing about
        # what the photograph shows.
        misfiled, faces = [], {}
        for r in con.execute("""SELECT i.driver_id, i.file_name, i.category,
                    i.confidence, i.name_matches, i.artist, i.credit,
                    i.thumb_url, i.width, d.full_name, d.f1db_id,
                    EXISTS (SELECT 1 FROM race_entries e
                              JOIN races r ON r.id = e.race_id
                             WHERE e.driver_id = i.driver_id
                               AND r.year = ?) AS raced
                FROM article_images i LEFT JOIN drivers d ON d.id = i.driver_id
                WHERE i.route = 'driver'""", (H.DRIVER_PORTRAIT_SEASON,)):
            did, f = r["driver_id"], r["file_name"]
            faces.setdefault(f, []).append(did)
            title = H.name_words(
                (r["category"] or "").removeprefix("Category:")).split()
            words = set(title)
            wanted = set((r["f1db_id"] or "").split("-")) - {""}
            family = H.name_words(r["full_name"]).split()[-1:]
            cut = next((i for i, w in enumerate(title) if w in ("in", "at")),
                       len(title))
            extra = (set(title[:cut]) - wanted - {"racing", "driver"}
                     - set(H.name_words(r["full_name"]).split()))
            tail = [w for w in title[cut + 1:] if w != "the"]
            asked = re.search(r"/(\d+)px-[^/]*$", r["thumb_url"] or "")
            if not wanted:
                misfiled.append(f"{did}: no F1DB id to hold its category to")
            elif not wanted <= words:
                misfiled.append(f"{did}: {r['category']} is not named for "
                                f"{r['f1db_id']}")
            elif extra or (cut < len(title) and not (
                    tail and re.fullmatch(r"\d{4}", tail[0]))):
                misfiled.append(f"{did}: {r['category']} is of more than "
                                f"the driver")
            elif max(r["width"] or 0, int(asked.group(1)) if asked else 0
                     ) > H.DRIVER_PORTRAIT_WIDTH:
                misfiled.append(f"{did}: {f} is stored wider than "
                                f"{H.DRIVER_PORTRAIT_WIDTH} px")
            elif not r["raced"]:
                misfiled.append(f"{did}: no race entry in "
                                f"{H.DRIVER_PORTRAIT_SEASON}")
            elif not f.lower().endswith(H.DRIVER_PORTRAIT_SUFFIX):
                misfiled.append(f"{did}: {f} is not a JPEG")
            elif H.CIRCUIT_PHOTOGRAPH_MARKED.search(f):
                misfiled.append(f"{did}: {f} carries a copyright mark")
            elif any(H.CREDIT_PERMISSION.search(r[c] or "")
                     for c in ("artist", "credit")):
                misfiled.append(f"{did}: {f} is credited on somebody else's "
                                f"permission")
            elif r["name_matches"] != int(bool(set(family)
                    & set(H.name_words(f.removeprefix("File:")).split()))):
                misfiled.append(f"{did}: name_matches {r['name_matches']} "
                                f"for {f}")
            elif r["confidence"] != "unverified":
                misfiled.append(f"{did}: held at {r['confidence']}")
        misfiled += [f"{f} is the portrait of {' and '.join(ds)}"
                     for f, ds in faces.items() if len(ds) > 1]
        check("every driver portrait is filed on Commons under that driver's "
              "name, of a driver of the pilot season, at 'unverified'",
              not misfiled, "; ".join(misfiled[:3]) if misfiled
              else f"{sum(map(len, faces.values()))} drivers")

        # The two routes make different claims and sit on different rungs.
        # An article-route row at 'catalogued' would blur exactly the line
        # the rung was added to draw.
        blurred = con.execute("SELECT COUNT(*) FROM article_images "
                              "WHERE route = 'article' "
                              "AND confidence = 'catalogued'").fetchone()[0]
        check("no article-route image sits at 'catalogued'", blurred == 0)

        # These rows are 'unverified' because nothing in this database can
        # confirm a photograph shows the car. If one ever climbs the ladder it
        # will be because a person looked, and this is where that shows up.
        narticle = con.execute("SELECT COUNT(*) FROM article_images "
                               "WHERE route = 'article'").fetchone()[0]
        promoted = con.execute("SELECT COUNT(*) FROM article_images "
                               "WHERE route = 'article' "
                               "AND confidence <> 'unverified'").fetchone()[0]
        unnamed = con.execute("SELECT COUNT(*) FROM article_images "
                              "WHERE route = 'article' "
                              "AND name_matches = 0").fetchone()[0]
        # PM-07. A model looked at the ones whose file name does not name the
        # car, and its verdict has one consequence: no car, no photograph.
        # Read against the harvest, not against build.py's own arithmetic:
        # each verdict is on the file the harvest gives the article, and the
        # article route holds every harvested file but the ones with no car.
        harvested = {r["article"]: r["file_name"] for r in H.load_article_images()
                     if con.execute("SELECT 1 FROM chassis WHERE article = ?",
                                    (r["article"],)).fetchone()}
        held = dict(con.execute("SELECT article, file_name FROM article_images "
                                "WHERE route = 'article'").fetchall())
        looked = con.execute("SELECT article, file_name, verdict "
                             "FROM image_looks").fetchall()
        off = [f"{r['article']}: the look was at {r['file_name']}"
               for r in looked if harvested.get(r["article"]) != r["file_name"]]
        check("every model's look is at the photograph its article carries",
              not off, "; ".join(off[:3]) or f"{len(looked)} looked at")
        # And each stored verdict is the file's, word for word: one changed in
        # the database alone would otherwise say something no model said.
        columns = ("article", "file_name", "verdict", "seen", "looked_by",
                   "looked_on")
        given = {tuple(r[c] for c in columns) for r in H.load_image_looks()
                 if harvested.get(r["article"]) == r["file_name"]}
        stored = {tuple(r) for r in con.execute(
            f"SELECT {', '.join(columns)} FROM image_looks")}
        off = sorted({r[0] for r in given ^ stored})
        check("every model's verdict is the one harvest/image_looks.txt gives",
              not off, "; ".join(off[:3]) or f"{len(stored)} verdicts")
        empty = {r["article"] for r in looked if r["verdict"] == "no_car"}
        off = sorted(a for a in set(harvested) | set(held)
                     if held.get(a) != (None if a in empty else harvested.get(a)))
        check("the photographs dropped are exactly those a model saw no car in",
              not off, "; ".join(off[:3]) or f"{len(empty)} dropped")
        raised = [a for (a,) in con.execute(
            "SELECT i.article FROM article_images i JOIN image_looks l "
            "ON l.article = i.article WHERE i.confidence <> 'unverified'")]
        check("a model's look has promoted no photograph above 'unverified'",
              not raised, "; ".join(raised[:3]))
        unlooked = con.execute("SELECT COUNT(*) FROM v_images_to_check "
                               "WHERE model_verdict IS NULL").fetchone()[0]
        warn("a model has looked at every photograph whose file name does "
             "not name the car", unlooked == 0, f"{unlooked} not looked at")

        warn("no image has been promoted above 'unverified' without a person",
             promoted == 0,
             f"{unnamed} of {narticle} do not name the car in the file name; "
             f"see v_images_to_check")
        ncat = con.execute("SELECT COUNT(*) FROM article_images "
                           "WHERE route = 'category'").fetchone()[0]
        lifted = con.execute("SELECT COUNT(*) FROM article_images "
                             "WHERE route = 'category' "
                             "AND confidence <> 'catalogued'").fetchone()[0]
        warn("no category image has left 'catalogued' without a person",
             lifted == 0, f"{ncat} rows from a Commons category (AF-42)")
        raced = con.execute("SELECT COUNT(*) FROM article_images "
                            "WHERE route = 'race' "
                            "AND confidence <> 'catalogued'").fetchone()[0]
        warn("no race image has left 'catalogued' without a person",
             raced == 0, f"{nrace} rows from a race's Commons category (PD-64)")

    if ngeo:
        # The check that matters, re-run from the stored coordinates rather than
        # from a column. A naive sum of a circuit relation's members includes the
        # pit lane and puts Monaco 12% long; nothing about 3.745 km looks wrong
        # on its own, and published_km is the only thing that says otherwise.
        import json as _json
        import math as _math

        def _hav(a, b):
            R = 6371008.8
            p1, p2 = _math.radians(a[0]), _math.radians(b[0])
            dp = p2 - p1
            dl = _math.radians(b[1] - a[1])
            h = (_math.sin(dp / 2) ** 2
                 + _math.cos(p1) * _math.cos(p2) * _math.sin(dl / 2) ** 2)
            return 2 * R * _math.asin(_math.sqrt(h))

        bad_len, unclosed, bad_layout, worst = [], [], [], 0.0
        bad_topo = []
        for r in con.execute(f"SELECT * FROM {GEO}"):
            geo = _json.loads(r["centreline"])
            metres = 0.0
            for line in geo["coordinates"]:
                for a, b in zip(line, line[1:]):
                    metres += _hav((a[1], a[0]), (b[1], b[0]))
            km = metres / 1000.0
            delta = abs(km - r["published_km"]) / r["published_km"]
            worst = max(worst, delta)
            if delta > 0.02:
                bad_len.append(f"{r['circuit_id']} {km:.3f} vs "
                               f"{r['published_km']:.3f} ({delta * 100:+.1f}%)")
            # A circuit is a loop, but an OSM relation's members are NOT ordered,
            # so comparing the first coordinate to the last says nothing - it
            # compares two arbitrary way ends and flagged five perfectly good
            # street circuits. What a closed loop actually guarantees is that
            # every way END meets another way's end. A dangling end is a missing
            # member, and a trace can be short by one segment and still measure a
            # plausible length.
            #
            # THE TOLERANCE WAS 30 m AND THAT WAS TOO LOOSE. Ways in a relation
            # share their junction nodes exactly: 1,201 of the 1,208 way ends here
            # sit at 0.000 m from another end, and the seven that do not are 5.4 m
            # to 63.4 m away - every one a real hole. At 30 m the Monaco and
            # Montjuic holes read as joins and only Las Vegas was reported, so the
            # check passed two broken traces for versions. One metre is above
            # serialisation noise and below the smallest real gap.
            ends = [line[0] for line in geo["coordinates"]] + \
                   [line[-1] for line in geo["coordinates"]]
            dangling = 0
            for i, a in enumerate(ends):
                if not any(i != j and _hav((a[1], a[0]), (b[1], b[0])) <= 1.0
                           for j, b in enumerate(ends)):
                    dangling += 1
            if dangling:
                unclosed.append(f"{r['circuit_id']} ({dangling} loose ends)")
            # The stored verdict is a build-time finding; recompute it here from
            # the geometry rather than trusting the column.
            if (r["loose_ends"] is None) or (r["loose_ends"] != dangling):
                bad_topo.append(f"{r['circuit_id']} stores {r['loose_ends']} "
                                f"loose ends, geometry has {dangling}")
            if bool(r["closes"]) != (dangling == 0):
                bad_topo.append(f"{r['circuit_id']} stores closes="
                                f"{r['closes']} with {dangling} loose ends")
            if r["segment_count"] != len(geo["coordinates"]):
                bad_topo.append(f"{r['circuit_id']} stores "
                                f"{r['segment_count']} segments, geometry has "
                                f"{len(geo['coordinates'])}")
            if r["layout_key"]:
                ok = con.execute("""SELECT 1 FROM circuit_layouts
                    WHERE circuit_id = ? AND layout_key = ?""",
                    (r["circuit_id"], r["layout_key"])).fetchone()
                if not ok:
                    bad_layout.append(f"{r['circuit_id']}/{r['layout_key']}")

        check("every centreline re-measures to its published length",
              not bad_len,
              f"worst {worst * 100:.2f}% over {ngeo} circuits"
              if not bad_len else "; ".join(bad_len[:3]))
        warn("every centreline closes into a loop", not unclosed,
             "; ".join(unclosed[:5]) if unclosed else "")
        # The warning above is the finding; this is the guarantee behind the
        # verdict the pages print from `closes` and `loose_ends`: the circuit
        # page's "The walk" field and the list's "does not close".
        check("the stored lap topology matches the geometry", not bad_topo,
              "; ".join(bad_topo[:3]) if bad_topo else
              f"{con.execute('SELECT COUNT(*) FROM circuit_geometry WHERE closes = 1').fetchone()[0]}"
              f" of {ngeo} stitch into a closed lap")
        check("every geometry layout_key names a real layout", not bad_layout,
              "; ".join(bad_layout[:3]))

        # A trace of a circuit whose timeline is still open names that
        # layout, unless data/circuits.py declares the trace another shape;
        # and a declared one names none.
        from data import circuits as _C
        unkeyed = []
        for cid, key, current in con.execute(f"""SELECT g.circuit_id, g.layout_key,
                (SELECT l.layout_key FROM circuit_layouts l WHERE l.circuit_id = g.circuit_id
                   AND l.by_year = 1 AND l.to_year IS NULL)
                FROM {GEO} g ORDER BY g.circuit_id"""):
            want = None if cid in _C.TRACE_NOT_CURRENT_LAYOUT else current
            if key != want:
                unkeyed.append(f"{cid} names {key!r}, not {want!r}")
        unkeyed += [f"{cid}: declared, but has no trace" for cid in
                    sorted(set(_C.TRACE_NOT_CURRENT_LAYOUT) - {r[0] for r in con.execute(
                        f"SELECT circuit_id FROM {GEO}")})]
        check("every trace names its circuit's current layout, or is declared another shape",
              not unkeyed, "; ".join(unkeyed[:3]))

        # OSM maps what is on the ground. A trace cannot be of a configuration
        # that no longer exists, so it may never be attached to a layout whose
        # timeline has closed.
        historic = con.execute(f"""SELECT COUNT(*) FROM {GEO} g
            JOIN circuit_layouts l ON l.circuit_id = g.circuit_id
                                  AND l.layout_key = g.layout_key
            WHERE l.to_year IS NOT NULL""").fetchone()[0]
        check("no centreline claims to be a historic layout", historic == 0)

        # The track over the photograph (AF-96), no longer drawn since AF-177
        # and kept until AF-179 removes it. The build stores a placing
        # only when it passes; this re-measures each one from the stored
        # points and transform and the stored centreline, and holds it to the
        # file it was fitted on, the source it is (18, written for this
        # project) and the ceiling that source carries.
        photo_cols = ("photo_file", "photo_points", "photo_transform",
                      "photo_error_px", "photo_source_id", "photo_confidence")
        bad_photo, placed = [], {}
        for r in con.execute(f"SELECT * FROM {GEO}"):
            cid = r["circuit_id"]
            held = [r[c] is not None for c in photo_cols]
            if not any(held):
                continue
            if not all(held):
                bad_photo.append(f"{cid} holds some photo_ columns and not "
                                 f"others")
                continue
            placed[cid] = r
            photo = con.execute(
                "SELECT file_name, width, height FROM article_images "
                "WHERE route = 'circuit' AND circuit_id = ?",
                (cid,)).fetchone()
            if photo is None or photo["file_name"] != r["photo_file"]:
                bad_photo.append(f"{cid} is placed on {r['photo_file']}, "
                                 f"which is not its photograph")
                continue
            points = [tuple(p) for p in _json.loads(r["photo_points"])]
            transform = _json.loads(r["photo_transform"])
            lines = _json.loads(r["centreline"])["coordinates"]
            entry = H.PHOTO_TRACE.get(cid)
            if (entry is None or entry["file"] != r["photo_file"]
                    or points != [tuple(p) for p in entry["points"]]
                    or transform != _json.loads(_json.dumps(entry["transform"]))):
                bad_photo.append(f"{cid}'s placing is not PHOTO_TRACE's")
            elif (photo["width"], photo["height"]) != tuple(entry["frame"]):
                bad_photo.append(f"{cid} is placed in a {entry['frame']} "
                                 f"frame on a photograph stored at "
                                 f"{photo['width']} x {photo['height']}")
            if not all(0 <= x <= photo["width"] and 0 <= y <= photo["height"]
                       for x, y in points):
                bad_photo.append(f"{cid} marks a point outside its "
                                 f"photograph")
            errors = H.photo_trace_errors(transform, points, lines)
            if len(set(points)) != len(points):
                bad_photo.append(f"{cid} marks a point twice")
            if len(points) < H.PHOTO_TRACE_MIN_POINTS:
                bad_photo.append(f"{cid} marks {len(points)} points")
            if max(errors) > H.PHOTO_TRACE_TOLERANCE_PX:
                bad_photo.append(f"{cid} has a point {max(errors):.1f} px "
                                 f"from its line")
            if round(max(errors), 2) != r["photo_error_px"]:
                bad_photo.append(f"{cid} stores {r['photo_error_px']} px, "
                                 f"re-measures {max(errors):.2f}")
            if (H.photo_trace_gap(transform, points, lines)
                    > H.PHOTO_TRACE_MAX_GAP * photo["width"]):
                bad_photo.append(f"{cid} leaves a stretch of its lap "
                                 f"unchecked")
            if r["photo_source_id"] != 18:
                bad_photo.append(f"{cid} cites source {r['photo_source_id']}")
            rank = con.execute("SELECT rank FROM provenance "
                               "WHERE confidence = ?",
                               (r["photo_confidence"],)).fetchone()
            if rank is None or rank[0] < 4:
                bad_photo.append(f"{cid} is placed at "
                                 f"{r['photo_confidence']!r}, above medium")
        check("every trace drawn over a photograph is placed within "
              f"{H.PHOTO_TRACE_TOLERANCE_PX:g} px of its marked points, on "
              "the file it was fitted on",
              not bad_photo,
              "; ".join(bad_photo[:3]) if bad_photo else
              f"{len(placed)} of {len(H.PHOTO_TRACE)} placings drawn")
        # A placing the build declined - a new photograph, a re-traced
        # centreline that no longer passes - leaves the photograph plain.
        # That is the right page, and a placing to redo.
        undrawn = sorted(set(H.PHOTO_TRACE) - set(placed))
        warn("every placing in PHOTO_TRACE is drawn", not undrawn,
             ", ".join(undrawn))


@section('VIEWS')
def views():
    for v in ("v_champions", "v_title_count", "v_constructor_titles",
              "v_current_grid", "v_season_timeline", "v_unverified",
              "v_standings_final", "v_race_classification",
              "v_driver_season_points"):
        n = con.execute(f"SELECT COUNT(*) FROM {v}").fetchone()[0]
        check(f"view {v} returns rows", n > 0, f"{n} rows")

    # v_race_classification is race_entries with the weekend beside it, and
    # its whole claim is the grain: qualifying and sprint_results are joined
    # on (race_id, driver_id), so a second row for one driver in one race in
    # either would repeat an entry. The other way it can go wrong is a join
    # that matches too little, so the joined COLUMNS are counted against the
    # tables they come from - not the view's race_id and driver_id, which are
    # race_entries' own and would pass with the join matching nothing.
    entries, rows, distinct = con.execute("""
        SELECT (SELECT COUNT(*) FROM race_entries),
               (SELECT COUNT(*) FROM v_race_classification),
               (SELECT COUNT(DISTINCT entry_id) FROM v_race_classification)""").fetchone()
    check("v_race_classification is one row per race entry",
          rows == entries == distinct,
          f"{rows} rows, {distinct} entries of {entries}")
    got = con.execute("""SELECT COUNT(sprint_position), COUNT(sprint_position_text),
               TOTAL(sprint_points), COUNT(qualifying_position),
               COUNT(qualifying_position_text)
          FROM v_race_classification""").fetchone()
    # A qualifying row with no race entry is outside the view's grain; which
    # rows those are is pinned by identity in THE FULL CLASSIFICATION.
    want = con.execute("""SELECT
          (SELECT COUNT(finish_position) FROM sprint_results),
          (SELECT COUNT(position_text) FROM sprint_results),
          (SELECT TOTAL(points) FROM sprint_results),
          (SELECT COUNT(q.position) FROM qualifying q WHERE EXISTS (
             SELECT 1 FROM race_entries e
              WHERE e.race_id = q.race_id AND e.driver_id = q.driver_id)),
          (SELECT COUNT(q.position_text) FROM qualifying q WHERE EXISTS (
             SELECT 1 FROM race_entries e
              WHERE e.race_id = q.race_id AND e.driver_id = q.driver_id))""").fetchone()
    check("v_race_classification carries every sprint result and every qualifying "
          "result an entry has", tuple(got) == tuple(want),
          f"sprint positions, texts, points and qualifying positions, texts: "
          f"{tuple(got)} against {tuple(want)}")
    # weekend_points: the two sessions' points together, and NULL exactly
    # where either is not established - a COALESCE would turn a blank into a
    # nought and every total built on it would read as established.
    total, blank = con.execute("""SELECT TOTAL(weekend_points),
          SUM(weekend_points IS NULL) FROM v_race_classification""").fetchone()
    want_total, want_blank = con.execute("""SELECT
          TOTAL(e.points) + TOTAL(CASE WHEN e.points IS NOT NULL THEN s.points END),
          SUM(e.points IS NULL OR (s.id IS NOT NULL AND s.points IS NULL))
          FROM race_entries e
          LEFT JOIN sprint_results s ON s.race_id = e.race_id
                                    AND s.driver_id = e.driver_id""").fetchone()
    check("v_race_classification's weekend_points are both sessions', NULL where "
          "either is", abs(total - want_total) < 0.01 and blank == want_blank,
          f"{total:.2f} and {blank} blank against {want_total:.2f} and {want_blank}")

    # And v_driver_season_points is one row per driver per season, whose
    # points are the two tables' together. Where every result counted and the
    # season is over, the championship is exactly that sum - which is the
    # thing the view exists to say - so a view that dropped the sprints, or
    # joined a second standings row, disagrees with it here. The seasons are
    # read from points_systems rather than written down, so a change to what
    # counted is a change to what this checks.
    rows, keys = con.execute("""SELECT COUNT(*), COUNT(DISTINCT year || ' ' || driver_id)
        FROM v_driver_season_points""").fetchone()
    check("v_driver_season_points is one row per driver per season",
          rows == keys, f"{rows} rows, {keys} driver-seasons")
    view_total, table_total = con.execute("""
        SELECT (SELECT SUM(points) FROM v_driver_season_points),
               (SELECT SUM(points) FROM race_entries)
             + (SELECT SUM(points) FROM sprint_results)""").fetchone()
    check("v_driver_season_points sums every point the results hold",
          abs(view_total - table_total) < 0.01,
          f"{view_total:.2f} against {table_total:.2f}")
    # A season none of whose entries has established points is NULL, not 0,
    # and so is one whose sprint results, where it has any, have none: the
    # same rule as weekend_points, one level up, on both of its sides.
    blank, want_blank = con.execute("""
        WITH race AS (SELECT r.year, e.driver_id, COUNT(e.points) AS n
                        FROM race_entries e JOIN races r ON r.id = e.race_id
                       GROUP BY r.year, e.driver_id),
           sprint AS (SELECT r.year, s.driver_id, COUNT(s.points) AS n
                        FROM sprint_results s JOIN races r ON r.id = s.race_id
                       GROUP BY r.year, s.driver_id)
        SELECT (SELECT COUNT(*) FROM v_driver_season_points WHERE points IS NULL),
               (SELECT COUNT(*) FROM race g LEFT JOIN sprint p
                   ON p.year = g.year AND p.driver_id = g.driver_id
                 WHERE g.n = 0 OR p.n = 0)""").fetchone()
    check("v_driver_season_points is NULL for a season with no established points",
          blank == want_blank, f"{blank} blank against {want_blank}")
    apart = [f"{r['year']} {r['driver_id']}: {r['points']} against {r['championship_points']}"
             for r in con.execute("""
        SELECT v.year, v.driver_id, v.points, v.championship_points
          FROM v_driver_season_points v
          JOIN v_standings_final f ON f.year = v.year AND f.table_type = 'drivers'
                                  AND f.driver_id = v.driver_id AND f.basis = 'final'
         WHERE NOT EXISTS (SELECT 1 FROM points_systems ps
                            WHERE ps.session = 'race'
                              AND v.year BETWEEN ps.from_year AND COALESCE(ps.to_year, v.year)
                              AND ps.dropped_scores != 'Every result counts')
           AND ABS(COALESCE(v.points, -1) - COALESCE(v.championship_points, -1)) > 0.001
         ORDER BY v.year, v.driver_id""")]
    counted = con.execute("""SELECT COUNT(DISTINCT year) FROM v_standings_final f
         WHERE table_type = 'drivers' AND basis = 'final'
           AND NOT EXISTS (SELECT 1 FROM points_systems ps
                            WHERE ps.session = 'race'
                              AND f.year BETWEEN ps.from_year AND COALESCE(ps.to_year, f.year)
                              AND ps.dropped_scores != 'Every result counts')""").fetchone()[0]
    check("v_driver_season_points is the championship wherever every result counted",
          not apart and counted > 0,
          "; ".join(apart[:4]) if apart else f"{counted} finished seasons compared")

    # SQLite accepts CREATE VIEW over a column that does not exist and only
    # fails on SELECT, so a view nothing reads can be broken for a release
    # without a check noticing. Every view is selected from here; the four that
    # are empty until a harvest has run are exercised for being well formed
    # rather than populated, which is the most a check can ask of them.
    broken = []
    for (v,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type='view' ORDER BY name"):
        try:
            con.execute(f"SELECT * FROM {v} LIMIT 1").fetchall()
        except Exception as e:  # noqa: BLE001 - the message is the finding
            broken.append(f"{v}: {e}")
    check("every view can be selected from", not broken, "; ".join(broken[:3]))

    # ------------------------------------------------------------------ sprints
    #
    # A sprint is a separate race with its own grid, its own classification and
    # its own points. These checks are about the two ways that can go wrong: a
    # result attached to a round that does not claim to have held a sprint, and a
    # round flagged as holding one with nothing to show for it.

    spr_total = con.execute("SELECT COUNT(*) FROM sprint_results").fetchone()[0]
    spr_races = con.execute(
        "SELECT COUNT(DISTINCT race_id) FROM sprint_results").fetchone()[0]
    check("sprint results are held", spr_total > 0,
          f"{spr_total} entries over {spr_races} sprints")

    # The first sprint was at Silverstone in 2021. A row before that is not a
    # gap in the data, it is a row that cannot be true.
    early = con.execute("""SELECT COUNT(*) FROM sprint_results s
        JOIN races r ON r.id = s.race_id WHERE r.year < 2021""").fetchone()[0]
    check("no sprint result before 2021", early == 0, f"{early} rows")

    # Every sprint result belongs to a round that says it held a sprint. build.py
    # derives the flag from these rows, so this is checking that the derivation
    # actually happened rather than trusting that it did.
    unflagged = [f"{r[0]} r{r[1]}" for r in con.execute("""
        SELECT DISTINCT r.year, r.round FROM sprint_results s
        JOIN races r ON r.id = s.race_id
        WHERE COALESCE(r.sprint, 0) != 1 ORDER BY r.year, r.round""")]
    check("every sprint result sits on a round flagged as a sprint",
          not unflagged, "; ".join(unflagged[:5]))

    # The other direction is a warning, not a failure: a round on a future
    # calendar is legitimately flagged before it has been run.
    empty = [f"{r[0]} r{r[1]} ({r[2]})" for r in con.execute("""
        SELECT r.year, r.round, r.status FROM races r
        WHERE r.sprint = 1
          AND NOT EXISTS (SELECT 1 FROM sprint_results s WHERE s.race_id = r.id)
        ORDER BY r.year, r.round""")]
    warn("every round flagged as a sprint has a classification", not empty,
         "; ".join(empty[:5]))

    # One winner per sprint, and every sprint has one. A sprint with two firsts
    # would mean the loader has double-counted a round; one with none would mean
    # the classification arrived without its result.
    bad_winner = [f"{r[0]} r{r[1]}: {r[2]} winners" for r in con.execute("""
        SELECT r.year, r.round, SUM(s.finish_position = 1)
        FROM sprint_results s JOIN races r ON r.id = s.race_id
        GROUP BY s.race_id HAVING SUM(s.finish_position = 1) != 1
        ORDER BY r.year, r.round""")]
    check("every sprint has exactly one winner", not bad_winner,
          "; ".join(bad_winner[:5]))

    # Sprint points are part of the championship, so they have to look like
    # championship points: never negative, and awarded only to a finisher.
    bad_points = con.execute("""SELECT COUNT(*) FROM sprint_results
        WHERE points < 0 OR (points > 0 AND finish_position IS NULL)""").fetchone()[0]
    check("sprint points are non-negative and go to classified finishers",
          bad_points == 0, f"{bad_points} rows")


@section('RACE TIMES AND GAPS (AF-157)')
def race_times_and_gaps():
    """A race's finishing time and gap are F1DB's, held on race_entries as
    published (AF-157). Each gap is the difference of two things the
    classification also holds, so each is held to them, which pins a pair to
    its place: a gap in seconds is the entry's time less the time of the
    first car home, to the millisecond, and a gap in laps is the most laps
    any car of the race completed less the entry's own. That is F1DB checked
    against itself, not against a second source."""
    rows = con.execute("""SELECT r.year, r.round, e.race_id, e.driver_id,
            e.finish_position AS pos, e.position_text, e.laps_completed AS laps,
            e.time, e.gap
        FROM race_entries e JOIN races r ON r.id = e.race_id
        ORDER BY e.race_id, e.id""").fetchall()
    timed = [r for r in rows if r["time"] is not None]
    gapped = [r for r in rows if r["gap"] is not None]
    check("race times and gaps are held", timed and gapped,
          f"{len(timed)} times, {len(gapped)} gaps")

    # Every field after the first in two digits, as build.py writes it
    # (harvest.race_clock): 2:04:44.859, never F1DB's 2:4:44.859.
    time_re = re.compile(r"\d+(:\d{2}){1,2}\.\d{3}")
    gap_re = re.compile(r"\+(?:(?P<laps>\d+) (?P<word>laps?)|(?P<secs>(\d+:)?\d{1,2}\.\d{3}))")
    bad = [f"{r['year']} r{r['round']} {r['driver_id']} {r['time']!r}"
           for r in timed if not time_re.fullmatch(r["time"])]
    check("every race time reads as a clock, minutes and seconds in two digits "
          "to the millisecond", not bad, "; ".join(bad[:5]))
    bad = []
    for r in gapped:
        m = gap_re.fullmatch(r["gap"])
        if not m or (m["laps"] and (m["word"] == "lap") != (m["laps"] == "1")):
            bad.append(f"{r['year']} r{r['round']} {r['driver_id']} {r['gap']!r}")
    check("every race gap is a + and seconds to the millisecond, or a + and "
          "laps", not bad, "; ".join(bad[:5]))

    def seconds(t):
        out = 0.0
        for part in t.split(":"):
            out = out * 60 + float(part)
        return out

    by_race = {}
    for r in rows:
        by_race.setdefault(r["race_id"], []).append(r)
    off, untimed, origin, lapped = [], [], [], set()
    for race in by_race.values():
        times = [r for r in race if r["time"] is not None and time_re.fullmatch(r["time"])]
        first = min(times, key=lambda r: seconds(r["time"])) if times else None
        most = max((r["laps"] for r in race if r["laps"] is not None), default=None)
        for r in race:
            m = gap_re.fullmatch(r["gap"] or "")
            where = f"{r['year']} r{r['round']} {r['driver_id']}"
            # The first car home holds a time and no gap, and every other
            # time is behind it by its gap.
            if r["time"] is not None and r["gap"] is None and first is not None \
                    and seconds(r["time"]) != seconds(first["time"]):
                untimed.append(f"{where} {r['time']} and no gap")
            if not m:
                continue
            if m["secs"]:
                if r["time"] is None or first is None:
                    untimed.append(f"{where} {r['gap']} and no time")
                elif round((seconds(r["time"]) - seconds(first["time"])) * 1000) \
                        != round(seconds(m["secs"]) * 1000):
                    off.append(f"{where} {r['gap']}: {r['time']} less {first['time']}")
            elif most is None or r["laps"] is None or most - r["laps"] != int(m["laps"]):
                lapped.add((r["year"], r["round"], r["driver_id"],
                            r["gap"], r["laps"], most))
        # The first car home is the winner, or a car disqualified after the
        # flag - 2024 round 14's Russell - whose time the gaps still count
        # from, as F1DB publishes them.
        if first is not None and first["pos"] != 1 and first["position_text"] != "DSQ":
            origin.append(f"{first['year']} r{first['round']} {first['driver_id']} "
                          f"{first['position_text']}")
    check("every race gap in seconds is the entry's time less the first car "
          "home's, to the millisecond", not off, "; ".join(off[:5]))
    check("a race time with no gap is the race's first car home, and a gap in "
          "seconds has a time", not untimed, "; ".join(untimed[:5]))
    check("the first car home is the winner, or was disqualified", not origin,
          "; ".join(origin[:5]))
    declared = {k + v for k, v in harvest_module().RACE_GAP_LAPS_DISAGREE.items()}
    new, gone = sorted(lapped - declared), sorted(declared - lapped)
    check("every race gap in laps is the race's most laps less the entry's, "
          "but those declared in RACE_GAP_LAPS_DISAGREE", not new and not gone,
          (f"undeclared {new[:3]}" if new else "")
          + (f" declared and not held {gone[:3]}" if gone else ""))
    # A gap is to a place: the entry's own, never another car's of the
    # driver's (build.py takes the pair from the one row whose place it
    # keeps). A shared drive's winner given his other car's "+22 laps" would
    # pass the lap count, which is that car's too, and fail here: down the
    # classified order a gap never shrinks, laps before seconds.
    def behind(gap):
        m = gap_re.fullmatch(gap or "")
        if not m:
            return (0, 0.0)
        return (int(m["laps"]), 0.0) if m["laps"] else (0, seconds(m["secs"]))
    shrinks = []
    for race in by_race.values():
        last = None
        for r in sorted((r for r in race if r["pos"] is not None
                         and (r["gap"] is not None or r["pos"] == 1)),
                        key=lambda r: r["pos"]):
            if last is not None and behind(r["gap"]) < behind(last["gap"]):
                shrinks.append(f"{r['year']} r{r['round']} P{r['pos']} {r['gap']} "
                               f"after P{last['pos']} {last['gap']}")
            last = r
    check("down a race's classified order no gap is smaller than the one above it",
          not shrinks, "; ".join(shrinks[:5]))
    stray = con.execute("""SELECT COUNT(*) FROM race_entries
        WHERE (time IS NOT NULL OR gap IS NOT NULL) AND laps_completed IS NULL""").fetchone()[0]
    check("a race time or gap is held only beside the laps it was run over",
          stray == 0, f"{stray} rows")


@section('POINTS: ZERO WHERE NOTHING WAS PAID, NULL ONLY WHERE NOT ESTABLISHED')
def points_below_the_paid_places():
    """A classified finisher below the last place the season's points system
    paid scored 0, and says so (DA-08), and so did an entry that was not
    classified in a race that has a classification (DA-36): NULL is what
    this database uses for *not established*, and the scale establishes
    both. So did a finisher inside the paid places whom the race's own
    rules did not pay, and the row's note says why (DA-37). The build writes
    the 0; this is what stops a new F1DB refresh, a new season or a
    reworded system leaving a blank behind it."""
    # The paid places per season, read from the scale in Python rather than
    # with SQLite's JSON functions, which nothing else here depends on.
    systems = con.execute("""SELECT from_year, to_year, scale,
        session = 'sprint' AS sprint FROM points_systems""").fetchall()

    def paid(year, sprint):
        for s in sorted(systems, key=lambda s: -s["from_year"]):
            if (bool(s["sprint"]) == sprint and s["from_year"] <= year
                    and (s["to_year"] is None or s["to_year"] >= year)):
                return len(json.loads(s["scale"]))
        return None

    inside_unpaid, inside_zero = set(), {}
    for table, sprint, what in (("race_entries", False, "grand prix"),
                                ("sprint_results", True, "sprint")):
        blank, unclassified, above = [], [], 0
        for r in con.execute(f"""SELECT r.year, r.round, e.driver_id,
                e.finish_position AS pos, e.position_text, e.points, e.note,
                EXISTS (SELECT 1 FROM {table} c WHERE c.race_id = e.race_id
                        AND c.finish_position IS NOT NULL) AS run
            FROM {table} e JOIN races r ON r.id = e.race_id
            WHERE e.points IS NULL OR e.points = 0
            ORDER BY r.year, r.round, e.finish_position"""):
            n = paid(r["year"], sprint)
            below = r["pos"] is not None and n is not None and r["pos"] > n
            # Not classified, in a race somebody was classified in: the
            # scale pays only a classified place, so this entry scored 0.
            unpaid = r["pos"] is None and n is not None and bool(r["run"])
            if r["points"] is None and below:
                blank.append(f"{r['year']} r{r['round']} P{r['pos']}")
            elif r["points"] is None and unpaid:
                unclassified.append(f"{r['year']} r{r['round']} "
                                    f"{r['driver_id']} {r['position_text']}")
            elif r["points"] is None and r["pos"] is not None:
                inside_unpaid.add((r["year"], r["round"], r["driver_id"]))
            elif r["points"] == 0 and r["pos"] is not None and not below \
                    and not sprint:
                inside_zero[(r["year"], r["round"], r["driver_id"])] = r["note"]
            elif r["points"] == 0 and not (below or unpaid):
                above += 1
        check(f"no {what} finisher below the paid places holds NULL points", not blank,
              "; ".join(blank[:5]))
        check(f"no {what} entry that was not classified holds NULL points",
              not unclassified,
              f"{len(unclassified)} rows: " + "; ".join(unclassified[:5])
              if unclassified else "")
        # The write reaches no further than those two and the declared
        # causes below: nothing else inside the paid places, and nothing in
        # a race nobody was classified in, was given a 0. A sprint has no
        # declared cause, so a 0 inside its paid places lands here.
        check(f"a {what} 0 is only ever below the paid places, for an entry "
              "not classified in a race that has a classification, or for a "
              "declared cause", above == 0, f"{above} rows")

    # A finisher inside the paid places whom F1DB gives no points was paid
    # nothing by the race's own rules - a shared drive, a Formula Two car, a
    # second car not entered for the championship, a penalty - which the
    # scale cannot state and the race's article does. data/harvest.py
    # UNPAID_INSIDE_THE_PAID_PLACES declares each with its cause; the build
    # writes the cause as the note and the 0 it establishes. A new one is a
    # row to read, not a blank to leave or a zero to write unexplained.
    declared = {k: note for k, (note, _src)
                in harvest_module().UNPAID_INSIDE_THE_PAID_PLACES.items()}
    check("no finisher inside the paid places holds NULL points",
          not inside_unpaid,
          f"{len(inside_unpaid)}: {sorted(inside_unpaid)[:5]} - read the "
          "race's article and declare the cause in UNPAID_INSIDE_THE_PAID_PLACES")
    check(f"the {len(declared)} finishers inside the paid places who scored "
          "nothing are the ones declared, each with its cause as the note",
          inside_zero == declared,
          f"undeclared: {sorted(set(inside_zero) - set(declared))}; "
          f"not held: {sorted(set(declared) - set(inside_zero))}; "
          f"note differs: {sorted(k for k in set(declared) & set(inside_zero) if inside_zero[k] != declared[k])}")
    # And the note holds nothing else, so it cannot drift into a second use
    # this check does not read.
    noted = con.execute("SELECT COUNT(*) FROM race_entries WHERE note IS NOT NULL"
                        ).fetchone()[0]
    check("race_entries.note is held only for a declared cause",
          noted == len(declared), f"{noted} notes, {len(declared)} declared")


@section('THE README STATES WHAT THE DATABASE HOLDS')
def readme_figures():
    # The README claimed 39 tables, 34 views and ~8,400 rows against 46, 39 and
    # 119,265, and said qualifying was "not held at all" over 26,997 rows of
    # it, because nothing read the prose. meta.coverage_note is derived and
    # compared whole; this gives the README the same treatment. Every figure
    # it states is a span - <!-- fig:name -->value<!-- /fig --> - and
    # tools/readme_figures.py computes each name from this database with one
    # expression. `make all` rewrites them; here they are recomputed and the
    # text has to agree. A stale README is a failed build, not a footnote.
    import importlib.util
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "readme_figures", os.path.join(here, "tools", "readme_figures.py"))
    rf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rf)

    # Every document in rf.DOCUMENTS - the README and, since PM-31,
    # docs/COMMERCIAL-READINESS.md, whose class table said 539 facts-only
    # rows against 552 held while nothing read it.
    text = ""
    for path in rf.DOCUMENTS:
        with open(path, encoding="utf-8") as f:
            text += f.read() + "\n"
    try:
        said = rf.stated(text)
    except ValueError as e:
        check("no figure is stated twice with different values", False, str(e))
        return
    check("no figure is stated twice with different values", True,
          f"{len(said)} spans across {len(rf.DOCUMENTS)} documents")

    values = rf.compute(con, GEO)
    unknown = sorted(set(said) - set(values))
    check("every figure a document states is one the tool computes", not unknown,
          ", ".join(unknown))
    unused = sorted(set(values) - set(said))
    check("every figure the tool computes is stated somewhere", not unused,
          ", ".join(unused))
    for name in rf.NAMES:
        if name in said:
            s, a = said[name], values[name]
            detail = a if "\n" not in a else "table"
            check(f"fig:{name} = {detail}", s == a,
                  "" if s == a else f"the document says {s!r}")


@section('THE CREDITS NAME THE SOURCES THE ROWS CITE')
def credit_sources():
    # The figures in the credits are spans, but which source supplied which
    # table was typed prose, and it drifted: the attribution text named
    # Wikipedia for the driver and constructor records with 733 of 915
    # `drivers` rows citing F1DB and no `constructors` row citing Wikipedia
    # (#773). Each statement is now a span naming its tables, and
    # tools/credit_sources.py reads the sources its words name against the
    # source_id of every row (AF-102).
    cs = _tool("credit_sources")
    found, bad = cs.faults(con, cs.read())
    check("the credits mark their statements of source", found > 0,
          f"{found} spans" if found else "no credit span in any document")
    check("every credited source is cited by its tables, and every large one credited",
          not bad, "; ".join(bad))


@section('THE DATABASE STATES WHAT IT HOLDS IN ITS OWN PROSE')
def prose_figures():
    # The README's discipline, turned on the prose inside the artefact.
    # `source_registry` is what /data/sources renders, and its figures were
    # typed by hand: 1,161 races and 27,555 entries where 1,163 and 27,504
    # are held, with qualifying, standings, pit stops and the Commons
    # totals stale beside them, because nothing read them (CD-38, AF-63).
    # `known_gaps` on /data/quality had the same (CD-45). Each is now a
    # {{fig:name}} token in data/*.py; build.py expands it off
    # the counts in stage 43. Here the literals are re-expanded from
    # the same tables and the stored prose is compared WHOLE, the way
    # meta.coverage_note is, so a row whose other figures were wrong could
    # not pass on the strength of one.
    pf = _prose_figures()
    cur = con.cursor()

    for (table, keycol, key, column), want in pf.expected(cur).items():
        row = con.execute(f"SELECT {column} FROM {table} WHERE {keycol} = ?",
                          (key,)).fetchone()
        where = f"{table}.{column} ({keycol} {key})"
        if row is None:
            check(f"{where} is a row this database has", False, "no such row")
            continue
        check(f"{where} is what the counts say", row[0] == want,
              "" if row[0] == want else "the stored prose is not the expanded literal")

    # A token in a column PROSE does not name would ship to the page as
    # itself. Every text column of every table, from PRAGMA rather than a
    # list, because the ones worth catching are the ones nobody listed.
    left = pf.survivors(con)
    check("no figure token survived into the database", not left,
          "; ".join(f"{t}.{c} ({n} row(s))" for t, c, n in left))

    # A figure computed and stated nowhere is a dead expression, the same
    # rule readme_figures.py applies to a figure no document names.
    spare = pf.unused(cur)
    check("every figure computed is stated in some prose", not spare, ", ".join(spare))


@section('A NOTE CLAIMS ONLY THE RECORDS THE RACES BEAR OUT')
def note_claims():
    # Baghetti's note says nobody since has won his first race, and the next
    # debut winner would leave it saying so (PM-65). Each claim a later
    # result could end is declared in tools/note_claims.py: the sentence,
    # the query, and the answer the sentence gives.
    nc = _tool("note_claims")
    # A sentence that has left its note is an edit made here, so it fails.
    gone = nc.unquoted(con)
    check("every record claim declared is a sentence of its note", not gone,
          "; ".join(gone[:4]))
    # An answer that has moved is a result, so it warns: a race that ends a
    # record is published the day it is run, and refresh_hold.py would leave
    # its rows out to save the sentence ([D-56]). The answer to the warning
    # is to reword the note and its claim.
    outgrown = nc.outgrown(con)
    warn("every record a note claims is still the one the race records give",
         not outgrown, "; ".join(outgrown[:4]))
    print(f"  [info] {len(nc.CLAIMS)} record claims in notes held to the race records")


@section('THE CHECKS SAY WHICH ROWS THEY COVER')
def checks_say_what_they_cover():
    """`checks` (PM-15) against the checks. A row there says that a second
    source agreed with these rows of this column, which is what each row's
    `cross_checked` is read from (PM-16), so nothing in it is taken on trust: the
    declaration is data/checks.py's, the rows are the ones the check compared
    on this run, and the two sources are two publishers.

    Last of the sections, because it reads what the others did. Under --only
    it holds the checks that ran and says how many did not.
    """
    from data import checks as K
    rows = {r["id"]: r for r in con.execute("SELECT * FROM checks")}
    columns = ("id", "name", "tbl", "field", "kind", "value_source",
               "against_source", "constrains", "note")
    declared = {c[0]: c for c in K.CHECKS}
    off = sorted(set(rows) ^ set(declared)) + sorted(
        i for i in set(rows) & set(declared)
        if tuple(rows[i][c] for c in columns) != declared[i])
    check("the checks table is data/checks.py, row for row",
          not off and len(declared) == len(K.CHECKS), ", ".join(off[:5]))

    unrun = sorted(set(declared) - set(COVERED))
    stray = sorted(set(COVERED) - set(declared))
    check("every check that reports the rows it covered is declared", not stray,
          ", ".join(stray))
    if PARTIAL:
        print(f"  [info] {len(unrun)} of {len(declared)} declared checks did not run "
              f"in this selection, and are not held to their rows")
    else:
        check("every declared check ran", not unrun, ", ".join(unrun))
    ran = [i for i in declared if i in COVERED and i in rows]
    misnamed = [f"{i}: ran as {COVERED[i][0]!r}" for i in ran
                if COVERED[i][0] != rows[i]["name"]]
    check("every declared check ran under the name it is declared by", not misnamed,
          "; ".join(misnamed[:3]))

    # The rows. `constrains` is SQL over the finished database; COVERED is
    # what the check's own comparison found agreeing, collected in Python
    # beside it. Neither is read from the other. laps is filled by the local
    # loaders after build.py has counted, so that copy warns.
    differ, uncounted, unkeyed, empty, covered = [], [], [], [], {}
    for i, r in rows.items():
        pk = [c["name"] for c in con.execute(f'PRAGMA table_info("{r["tbl"]}")') if c["pk"]]
        cols = {c["name"] for c in con.execute(f'PRAGMA table_info("{r["tbl"]}")')}
        if len(pk) != 1 or r["field"] not in cols:
            unkeyed.append(f"{i}: {r['tbl']}.{r['field']}")
            continue
        keys = [k for (k,) in con.execute(r["constrains"])]
        held = {k for (k,) in con.execute(
            f'SELECT "{pk[0]}" FROM "{r["tbl"]}" WHERE "{r["field"]}" IS NOT NULL')}
        covered[i] = (pk[0], set(keys))
        if len(keys) != len(set(keys)) or not set(keys) <= held:
            unkeyed.append(f"{i}: {len(keys) - len(set(keys))} repeated, "
                           f"{len(set(keys) - held)} naming no value")
        if len(keys) != r["rows_covered"]:
            uncounted.append(f"{i}: holds {r['rows_covered']}, returns {len(keys)}")
        if i in ran and set(keys) != COVERED[i][2]:
            differ.append(f"{i}: declares {len(set(keys) - COVERED[i][2])} the check did "
                          f"not compare, leaves out {len(COVERED[i][2] - set(keys))} it did")
        if bool(keys) == (i in K.COVERS_NOTHING) and (keys or i not in K.OVERTAKEN):
            empty.append(f"{i}: {len(keys)} rows")
    verdict = warn if LOCAL_TIMING else check
    check("every declared check covers rows of its table that hold a value, once each",
          not unkeyed, "; ".join(unkeyed[:3]))
    check("every declared check compared exactly the rows it says it covers", not differ,
          "; ".join(differ[:3]))
    verdict("checks.rows_covered is the number of rows its SQL returns", not uncounted,
            "; ".join(uncounted[:3]))
    verdict("a declared check covers no row only where data/checks.py says why",
            not empty and set(K.COVERS_NOTHING) | K.OVERTAKEN <= set(rows),
            "; ".join(empty[:3]))

    # Two publishers. Registry entries are finer than that - five are
    # formula1.com's and three Wikipedia's - so the comparison is of hosts:
    # one Wikipedia article agreeing with another is one source twice.
    hosts = {i: {h.strip() for h in (d or "").split(",") if h.strip()} for i, d in
             con.execute("SELECT id, domains FROM source_registry")}
    same = [i for i, r in rows.items() if r["kind"] == "cross" and (
        not hosts.get(r["value_source"]) or not hosts.get(r["against_source"])
        or hosts[r["value_source"]] & hosts[r["against_source"]])]
    check("every cross check compares two publishers, neither of them this project",
          not same, ", ".join(same[:5]))
    # And the stored side is the source it is said to be, wherever the row's
    # own citation can say so.
    other, idle = [], set(K.NOT_THE_ROWS_SOURCE)
    for i, r in rows.items():
        if r["kind"] != "cross" or i not in covered:
            continue
        if (r["tbl"], r["field"]) in K.NOT_THE_ROWS_SOURCE:
            idle.discard((r["tbl"], r["field"]))
            continue
        pk, keys = covered[i]
        cited = dict(con.execute(f'SELECT "{pk}", source_id FROM "{r["tbl"]}"').fetchall())
        n = sum(1 for k in keys if cited.get(k) != r["value_source"])
        if n:
            other.append(f"{i}: {n} rows cite another source")
    check("every row a cross check covers cites the source its value is said to stand on",
          not other and not idle,
          "; ".join(other[:3] + [f"{t}.{f} needs no exception" for t, f in sorted(idle)]))
    # The same by row, beside the tier (PM-16). The rows and columns come from
    # `covered`, which the check above holds to what each check compared.
    agreed = {}
    for i, r in rows.items():
        if r["kind"] == "cross" and i in covered:
            for k in covered[i][1]:
                agreed.setdefault(r["tbl"], {}).setdefault(k, set()).add(r["field"])
    amiss, marked = [], 0
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                            "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
        order = [c["name"] for c in con.execute(f'PRAGMA table_info("{t}")')]
        crossed = any(r["tbl"] == t and r["kind"] == "cross" for r in rows.values())
        if crossed != ("cross_checked" in order):
            amiss.append(f"{t}: {'has no' if crossed else 'needs no'} cross_checked")
        elif crossed:
            pk = [c["name"] for c in con.execute(f'PRAGMA table_info("{t}")') if c["pk"]][0]
            said = dict(con.execute(f'SELECT "{pk}", cross_checked FROM "{t}" '
                                    f'WHERE cross_checked IS NOT NULL').fetchall())
            true = {k: ", ".join(c for c in order if c in fields)
                    for k, fields in agreed.get(t, {}).items()}
            marked += len(said)
            wrong = sorted((k for k in set(said) | set(true) if said.get(k) != true.get(k)),
                           key=str)
            if wrong:
                k = wrong[0]
                amiss.append(f"{t}: {len(wrong)} rows, e.g. {k} says {said.get(k)}, "
                             f"checks give {true.get(k)}")
    verdict("every row says which of its columns a second source agreed with",
            marked > 0 and not amiss, "; ".join(amiss[:4]))
    for t in sorted({r["tbl"] for r in rows.values() if r["kind"] == "cross"}):
        every = set().union(*(covered[i][1] for i, r in rows.items() if r["tbl"] == t
                              and r["kind"] == "cross" and i in covered))
        total = con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        print(f"        {t}: a second source agreed on {len(every):,} of {total:,} rows")


CHECKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checks.txt")
CHECKS_SOURCE = "https://github.com/Alex-Farley/formula-1-data/blob/main/verify.py"


def checks_report(results, version, built):
    """checks.txt: every check of a full run, by name, with its result.

    AF-02. CI's result is not the served build's result to somebody reading
    lapledger.org: it is in Actions, not on the site, and build logs are off
    for the deploy ([D-10]). This is the result itself, served beside the
    file it describes. A detail is kept only where the check did not hold,
    because there it is what the check found; beside a PASS it is a count
    that would move the file on every data change and tell a reader nothing
    the name does not. Nothing in it reads a clock or a path, so it is a pure
    function of the database and the sources, as the database is ([D-01]).

    A warning that held is counted here as passed, so the count of passes is
    larger than the one main() prints, which counts check() alone.
    """
    version = "of no recorded version" if version is None else f"v{version}"
    built = "on no recorded date" if built is None else f"built {built}"
    n = Counter(result for _, result, _, _ in results)
    lines = [
        f"Lap Ledger: what verify.py said of f1.db {version}, {built}",
        f"{len(results):,} checks: {n['PASS']:,} passed, {n['WARN']:,} warned, "
        f"{n['FAIL']:,} failed.",
        "",
        "Every check verify.py ran against this build of f1.db, in the order it",
        "ran them, under the heading of its section. PASS: the check held. WARN:",
        "it did not hold, and the build goes on; what it found is beside it.",
        "FAIL: it did not hold, and the build is refused; a list with one in it",
        "is not one CI passed.",
        "",
        "Written by `python3 verify.py --write-checks`, which `make all` runs.",
        "CI runs verify.py again and fails when this file is not the list its",
        "own run produced; that comparison is the one check not listed here,",
        "nor in the counts above. The checks themselves:",
        CHECKS_SOURCE,
    ]
    heading = None
    for title, result, name, detail in results:
        if title != heading:
            heading = title
            lines += ["", title]
        line = f"  {result}  {name}"
        if result != "PASS" and detail:
            line += " — " + " ".join(str(detail).split())
        lines.append(line)
    return "\n".join(lines) + "\n"


def served_checks(write):
    """Write checks.txt, or hold the committed one to this run (AF-02).

    The list is built before the comparison below is called, so this one
    check is the only one checks.txt does not name: it is the check of the
    list, and the list says so in its own words.
    """
    report = checks_report(RESULTS, value_or_none("version"), value_or_none("built"))
    if write:
        if LOCAL_TIMING:
            print("  [info] F1_LOCAL_TIMING=1 - checks.txt is not written: this database is "
                  "not the one to publish, so its checks are not the ones to serve")
            return
        with open(CHECKS, "w", encoding="utf-8", newline="\n") as f:
            f.write(report)
        print("  [info] checks.txt written")
        return
    try:
        with open(CHECKS, encoding="utf-8", newline="") as f:
            stored = f.read()
    except FileNotFoundError:
        stored = None
    # Under F1_LOCAL_TIMING a licence check that fails is a warning, so a
    # copy holding timing rows lists a WARN where the committed list has a
    # PASS; the rule there is warn, not fail.
    (warn if LOCAL_TIMING else check)(
        "checks.txt is the list this run produced, which the site serves",
        stored == report,
        "" if stored == report else
        ("there is no checks.txt" if stored is None else "checks.txt is stale")
        + " - run `make all` and commit it")


def main(argv):
    global con, GEO, DB, _section_now, PARTIAL
    # --db PATH checks a database other than the one beside this file. CI uses
    # it to check the COMMITTED f1.db before build.py overwrites it, which is
    # the only moment a database carrying non-redistributable rows can be
    # caught.
    if "--db" in argv:
        i = argv.index("--db") + 1
        if i >= len(argv):
            print("--db needs a path to a database", file=sys.stderr)
            return 2
        DB = argv[i]

    if "--list" in argv:
        for name, (title, _) in SECTIONS.items():
            print(f"  {name:52} {title}")
        return 0

    # --quiet prints a section only if something in it failed or warned, and
    # then only those lines and the section's [info] lines, plus a summary
    # with the count of what passed. The [info] lines of a shown section
    # come with it because one can be what its warnings mean: REDISTRIBUTION
    # under F1_LOCAL_TIMING=1 warns on each table and says once, as [info],
    # that the database must not be committed (CR-30). Most are context that
    # does not explain the warning beside it, and cost a few lines a run.
    # The full run prints one line per check — about 400 PASS lines — which
    # is the right record for CI's log and the wrong thing to hand an agent
    # that runs this after every edit and reads the output back: at roughly
    # twenty thousand tokens a run it cost more than the change it checked.
    # The exit code is identical either way; nothing is skipped.
    quiet = "--quiet" in argv or "-q" in argv
    # checks.txt describes the committed f1.db, so only a full run against
    # the database beside this file may write it or be held to it.
    write = "--write-checks" in argv
    full = "--db" not in argv and "--redistribution-only" not in argv and "--only" not in argv
    if write and not full:
        print("--write-checks needs a full run against the f1.db beside verify.py.",
              file=sys.stderr)
        return 2

    wanted = None
    # --redistribution-only runs the licence section and nothing else. It is a
    # second of work against any database, so it can run in places the full
    # suite would be too slow for.
    if "--redistribution-only" in argv:
        wanted = ["redistribution"]
    elif "--only" in argv:
        terms = [a.lower() for a in argv[argv.index("--only") + 1:] if not a.startswith("-")]
        if not terms:
            print("--only needs a name, or a fragment of one.", file=sys.stderr)
            return 2
        wanted = [n for n, (t, _) in SECTIONS.items()
                  if any(term in n or term in t.lower() for term in terms)]
        if not wanted:
            print(f"Nothing matches {' '.join(terms)}. Try --list.", file=sys.stderr)
            return 2

    PARTIAL = wanted is not None

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")

    # A merged local copy (tools/geometry_overlay.py) is checked exactly as it
    # always was; a split one reads the centrelines through the attachment.
    geo_db = os.path.join(os.path.dirname(os.path.abspath(DB)), "f1-geometry.db")
    if os.path.exists(geo_db) and not con.execute(
            "SELECT COUNT(*) FROM circuit_geometry").fetchone()[0]:
        con.execute("ATTACH DATABASE ? AS geo", (geo_db,))
        GEO = "geo.circuit_geometry"

    sections = [(title, fn) for name, (title, fn) in SECTIONS.items()
                if wanted is None or name in wanted]
    # Last, because it is the list of everything above it.
    if full:
        sections.append(("THE CHECKS THE SITE SERVES", lambda: served_checks(write)))
    for title, fn in sections:
        _section_now = title
        if not quiet:
            print(f"\n{title}")
            fn()
            continue
        # Run the section against a buffer; show it only if it said FAIL or
        # WARN, and then only those lines and its [info] lines, in the order
        # it printed them. The passes are in the buffer and are dropped with
        # it, and so is a section that neither failed nor warned.
        before = (len(fails), len(warns))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fn()
        if (len(fails), len(warns)) != before:
            print(f"\n{title}")
            for line in buf.getvalue().splitlines():
                if "[FAIL]" in line or "[WARN]" in line or "[info]" in line:
                    print(line)

    print("\n" + "=" * 60)
    if fails:
        print(f"{len(fails)} CHECK(S) FAILED:")
        for f in fails:
            print("   -", f)
        return 1
    # A subset that passes is not a database that passes; the summary says so
    # rather than reading like a clean bill of health.
    scope = "" if wanted is None else f" ({len(wanted)} of {len(SECTIONS)} sections)"
    ran = f" {passes} checks passed," if quiet else ""
    print(f"All checks passed{scope}.{ran} {len(warns)} warning(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
