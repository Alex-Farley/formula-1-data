#!/usr/bin/env python3
"""
Record a refresh that moved data in web/src/lib/refreshes.js (SD-23).

    python3 tools/refresh_log.py                refresh.yml, once the rebuilt
                                                database has passed
    python3 tools/refresh_log.py --since REV    by hand, on a branch whose
                                                HEAD already has the refresh

WHY
    /changes and feed.xml composed an entry for the current build and nothing
    for the one it replaced, so each refresh erased the last one's from the
    feed. This keeps them: one line per refresh, newest first, for the last
    WINDOW of them, which is the maintainer's ruling on #412. Tagged releases
    are kept for good, in lib/changes.js.

WHAT A LINE SAYS
    built, version    the pair that identifies a published state
    f1db              the F1DB release the harvest was fetched from
    results           each race that has a result now and had none at REV
    moved             for the races that had a result already, how many rows
                      of each session table, and of the standings up to them,
                      were added, changed or removed - so a correction to
                      1956 is said, and the new race's own rows, which come
                      with its result, are not. Nor are the rows of a race
                      still without one: they are its result arriving in
                      parts, as when a hold keeps back some of it (AF-90)

    `moved` is the larger of the rows only the new database holds and the
    rows only the old one held: the fewest edits that turn one into the
    other, since a row changed in place is one of each. The tables' own
    integer ids are not compared, because a build may renumber them.

    The two databases are the f1.db committed at REV (HEAD unless told
    otherwise) and the one in the working tree, and the lines kept are REV's,
    so running it twice writes the same file.

A second refresh on one day carries the first one's pair - the build date is
a day - so its line replaces the first's and holds what both moved, a race
the first brought in still counting as new. A refresh landed by hand has to
move BUILT in build.py for the same reason: left alone, its line carries a
pair already published. Where that is the top line's, this adds to it and says
so; where it is a release's, nothing here can tell.

A release of F1DB's that changed none of these rows is recorded too. The
harvest moved, so the build was dated and published again, which is what
refresh.yml means by a refresh that moved data.

The lines are JSON, which is also JavaScript. refresh_tree.py lets the file
cross to the job that lands it only where problem() below finds nothing: the
module's own text unchanged, and the lines REV's with one more on top, or
with the top one added to by a second refresh on its day.
"""
import argparse
import datetime
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import data_changelog  # noqa: E402
import release_due  # noqa: E402

FILE = "web/src/lib/refreshes.js"
STAMPED = "harvest/race_results.txt"
WINDOW = 30
OPEN, CLOSE = "export const REFRESHES = [", "]"

# The tables a session's rows are in, keyed by race_id; `standings` is keyed
# by year and after_round, and is counted beside them.
SESSIONS = ("race_entries", "qualifying", "sprint_qualifying", "sprint_results",
            "practice", "pit_stops")
TABLES = (*SESSIONS, "standings")

KEYS = ("built", "version", "f1db", "results", "moved")
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
VERSION = re.compile(r"[0-9]+(?:\.[0-9]+)+")
F1DB = re.compile(r"v[0-9]+(?:\.[0-9]+)+")
RACE = re.compile(r"[0-9]{4} [^\W_][\w .'’-]{0,79}")
# More than a line can truthfully hold: a season's races, and a table's rows.
MOST_RACES, MOST_ROWS = 40, 9_999_999


# ------------------------------------------------------------------ the file

def split(text):
    """(the module's text up to the list, its lines, the text after it)."""
    lines = text.split("\n")
    if lines.count(OPEN) != 1 or CLOSE not in lines[lines.index(OPEN):]:
        raise ValueError(f"{FILE} has no one `{OPEN}` closed by a line of its own")
    start = lines.index(OPEN) + 1
    end = lines.index(CLOSE, start)
    return lines[:start], lines[start:end], lines[end:]


def line(entry):
    return "  " + json.dumps(entry, ensure_ascii=False) + ","


def parse(text):
    return [json.loads(row.strip().removesuffix(",")) for row in split(text)[1]]


def _count(value):
    return type(value) is int and 0 < value <= MOST_ROWS


def _day(text):
    try:
        return datetime.date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def _valid(row):
    """The entry `row` holds, or None where it is not a line this file
    writes, to the character."""
    try:
        entry = json.loads(row.strip().removesuffix(","))
    except ValueError:
        return None
    if not isinstance(entry, dict) or tuple(entry) != KEYS or line(entry) != row:
        return None
    texts = ((DAY, entry["built"]), (VERSION, entry["version"]), (F1DB, entry["f1db"]))
    if not all(isinstance(text, str) and shape.fullmatch(text) for shape, text in texts):
        return None
    if not _day(entry["built"]):
        return None
    results, moved = entry["results"], entry["moved"]
    if not (isinstance(results, list) and len(results) <= MOST_RACES and isinstance(moved, dict)):
        return None
    if not all(isinstance(race, str) and RACE.fullmatch(race) for race in results):
        return None
    if not all(table in TABLES and _count(n) for table, n in moved.items()):
        return None
    return entry


def _pair(entry):
    return entry["version"], entry["built"]


def _adds_to(entry, same):
    """Whether `entry` holds all that `same`, the line it replaces, held."""
    return (entry["results"][:len(same["results"])] == same["results"]
            and all(entry["moved"].get(table, 0) >= n for table, n in same["moved"].items()))


def problem(new, old):
    """Why the text `new` is not `old` with one refresh recorded, or None."""
    try:
        (head, rows, tail), (old_head, old_rows, old_tail) = split(new), split(old)
    except ValueError as e:
        return str(e)
    if (head, tail) != (old_head, old_tail):
        return "changes text outside its list of refreshes"
    if rows == old_rows:
        return None
    first = _valid(rows[0]) if rows else None
    if first is None:
        return "records a refresh in a line tools/refresh_log.py does not write"
    kept = old_rows
    top = _valid(old_rows[0]) if old_rows else None
    if top is not None and _pair(top) == _pair(first):
        if not _adds_to(first, top):
            return "takes back what the day's first refresh recorded"
        kept = old_rows[1:]
    if rows[1:] != kept[:WINDOW - 1]:
        return "changes a refresh already recorded"
    return None


# --------------------------------------------------------------- what moved

def _settled(table, arriving):
    """The WHERE that keeps the rows of races that had a result already, and
    its parameters. `arriving` is a list of (race id, year, round) whose
    result this day brought. Of the standings it keeps a season's tables up
    to the last round with a result already, and none from an arriving one."""
    known = "SELECT race_id FROM old.race_entries"
    if arriving:
        known += f" WHERE race_id NOT IN ({', '.join('?' * len(arriving))})"
    values = [race for race, _, _ in arriving]
    if table != "standings":
        return f" WHERE race_id IN ({known})", values
    first = {}
    for _, year, round_ in arriving:
        first[year] = min(round_, first.get(year, round_))
    where = (" WHERE EXISTS (SELECT 1 FROM main.races r WHERE r.year = t.year"
             f" AND r.round >= t.after_round AND r.id IN ({known}))")
    for year, round_ in sorted(first.items()):
        where += " AND NOT (t.year = ? AND t.after_round >= ?)"
        values += [year, round_]
    return where, values


def moved(old_path, new_path, named=()):
    """{table: rows added, changed or removed} for the races that already
    had a result; a table with none is left out. `named` is the races an
    earlier refresh of the same day brought, which count as arriving."""
    con = sqlite3.connect(f"file:{new_path}?mode=ro", uri=True)
    try:
        con.execute("ATTACH DATABASE ? AS old", (f"file:{old_path}?mode=ro",))
        had = {r[0] for r in con.execute("SELECT DISTINCT race_id FROM old.race_entries")}
        has = {r[0] for r in con.execute("SELECT DISTINCT race_id FROM main.race_entries")}
        arriving = [(race, year, round_) for race, year, round_, name in con.execute(
            "SELECT id, year, round, name_used FROM main.races ORDER BY id")
            if race in has - had or f"{year} {name}" in named]
        stable = release_due._stable(con)
        both = set(release_due._tables(con, "old")) & set(release_due._tables(con, "main"))
        out = {}
        for table in TABLES:
            if table not in both:
                continue
            before, after = ([c[0] for c in release_due._columns(con, schema, table)]
                             for schema in ("old", "main"))
            own = release_due._surrogate(con, "main", table)
            cols = ", ".join(release_due._q(c) for c in release_due._compared(
                con, table, [c for c in before if c in after], stable) if c != own)
            where, values = _settled(table, arriving)
            only = [con.execute(
                f"SELECT COUNT(*) FROM (SELECT {cols} FROM {a}.{table} t{where} "
                f"EXCEPT SELECT {cols} FROM {b}.{table} t{where})", values * 2).fetchone()[0]
                for a, b in (("old", "main"), ("main", "old"))]
            if max(only):
                out[table] = max(only)
        return out
    finally:
        con.close()


def entry(old_path, new_path, f1db, text=None):
    """The refresh between the two databases. `text` is the module at REV,
    whose top line says what the same day has already brought."""
    results = data_changelog.new_races(old_path, new_path)
    if results is None:
        raise SystemExit("::error::the two databases' races could not be compared")
    con = sqlite3.connect(f"file:{new_path}?mode=ro", uri=True)
    try:
        meta = dict(con.execute("SELECT key, value FROM meta WHERE key IN ('built', 'version')"))
    finally:
        con.close()
    top = parse(text)[:1] if text else []
    named = top[0]["results"] if top and _pair(top[0]) == _pair(meta) else ()
    return {"built": meta["built"], "version": meta["version"], "f1db": f1db,
            "results": results, "moved": moved(old_path, new_path, named)}


def recorded(text, new):
    """`text`, the module at REV, with the refresh `new` on top."""
    head, rows, tail = split(text)
    entries = parse(text)
    if entries and _pair(entries[0]) == _pair(new):
        same = entries[0]
        rows = rows[1:]
        new = {**new,
               "results": same["results"] + [r for r in new["results"] if r not in same["results"]],
               "moved": {t: same["moved"].get(t, 0) + new["moved"].get(t, 0) for t in TABLES
                         if t in same["moved"] or t in new["moved"]}}
    written = line(new)
    if _valid(written) is None:
        raise SystemExit(f"::error::not a line {FILE} can hold: {written.strip()}")
    return "\n".join([*head, written, *rows[:WINDOW - 1], *tail])


def stamp(text):
    """The F1DB release the harvest's header names."""
    found = re.search(r"^# Source: F1DB (v[0-9.]+) ", text, re.M)
    if not found:
        raise SystemExit(f"::error::{STAMPED} names no F1DB release; has its header changed?")
    return found.group(1)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip())
    ap.add_argument("--since", default="HEAD", metavar="REV",
                    help="the commit before the refresh (default: HEAD)")
    since = ap.parse_args(argv).since
    done = subprocess.run(["git", "-C", ROOT, "show", f"{since}:{FILE}"],
                          capture_output=True, check=False)
    if done.returncode != 0:
        raise SystemExit(f"::error::git cannot give {FILE} at {since}")
    with open(os.path.join(ROOT, STAMPED), encoding="utf-8") as f:
        f1db = stamp(f.read())
    with tempfile.TemporaryDirectory() as temp:
        old = os.path.join(temp, "old.db")
        if not release_due.tag_database(since, old):
            raise SystemExit(f"::error::git cannot give f1.db at {since}")
        before = done.stdout.decode("utf-8")
        new = entry(old, os.path.join(ROOT, "f1.db"), f1db, before)
    if any(_pair(e) == _pair(new) for e in parse(before)[:1]):
        print(f"added to the refresh already recorded for the build of {new['built']}; if this one "
              "is another day's, date BUILT in build.py, rebuild and run this again")
    text = recorded(before, new)
    with open(os.path.join(ROOT, FILE), "w", encoding="utf-8") as f:
        f.write(text)
    print(f"recorded in {FILE}: {split(text)[1][0].strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
