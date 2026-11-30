#!/usr/bin/env python3
"""Whether a title is decided while rounds are still to run (LV-15).

The arithmetic of titleAnswer() in web/src/queries/season.js, for verify.py:
what a driver can still win is a win and any fastest lap in every round left
and a sprint win in every sprint left; what a team can is a one-two in each.
A title is decided where no rival can reach the leader, or where each who can
at best draw level would lose the countback (AF-176): the season's own rule
from `tie_breaks`, counted on the Grand Prix places so far with a win in
every round left for the rival - and for a team a second place too - as
titleAnswer() counts it. A countback that cannot be counted - no period of
`tie_breaks` covering the season, a round run with no winner, a scale that
does not say how far down it pays, or the two level on every place that
scores - leaves the rival in, so the answer is strict where it cannot say.
A season the arithmetic cannot price answers None, as the page declines:
scores dropped, standings behind the calendar, a scale that does not hold
two places, or fewer than two on the table.

unrecorded() is what both of its readers ask of a decided title that
`seasons` does not hold yet: verify.py warns, and refresh.yml's `report`
job keeps one `title-decided` issue open, so a person hears of it during an
unattended refresh rather than from a job log (LV-16).

    python3 tools/title_decided.py        # the seasons being run, from f1.db
"""
import json
import math
import os
import sqlite3

EVERY_RESULT_COUNTS = "Every result counts"
CONSTRUCTORS_FROM = 1958
EVERY_CAR_COUNTS_FROM = 1979
# The `seasons` column that records each title's champion.
CHAMPION = {"drivers": "drivers_champion", "constructors": "constructors_champion"}
# What `tie_breaks.countback` says of a count of Grand Prix places (AF-137).
RACE_PLACES = "race places"


def leader_beyond_reach(table, available, loses_tie=None):
    """The id at the top of `table`, a list of (id, points), where nobody
    below it can reach it with `available` still to be won, and nobody who
    can at best draw level would win the countback; else None.

    `loses_tie(rival, leader)` is True where the rival would lose the
    countback, False where it would win it and None where that cannot be
    said; without it, or answering anything but True, a rival who can only
    draw level is still in."""
    if available is None or len(table) < 2:
        return None
    ordered = sorted(table, key=lambda row: -row[1])
    first = ordered[0]
    for rival, points in ordered[1:]:
        gap = first[1] - points
        if gap > available:
            continue
        if gap < available or loses_tie is None or loses_tie(rival, first[0]) is not True:
            return None
    return first[0]


def _scale_length(scale):
    """How many places a points scale pays, or None where its JSON does not
    hold at least two numbers - scaleLength() in web/src/queries/season.js."""
    try:
        places = json.loads(scale)
    except (TypeError, ValueError):
        return None
    if not isinstance(places, list) or len(places) < 2:
        return None
    if not all(isinstance(p, (int, float)) and not isinstance(p, bool)
               and math.isfinite(p) for p in places):
        return None
    return len(places)


def countback(con, year, kind, scale, races):
    """loses_tie for leader_beyond_reach(), for a season with `races` rounds
    still to run, or None where it cannot count one at all: no period of
    `tie_breaks` covering the season, a scale that does not say how far down
    it pays, or a round run with no winner.

    A rival who can at best draw level does it one way: by winning every
    round left - for a team, a one-two - while the leader scores nothing. So
    the rival's places so far gain a win a round, and a team's a second place
    too; the leader's places that score stay what they are. The first place
    at which the two counts differ decides; level on every place that scores
    is None, because below those the leader's finishes are not fixed."""
    rule = con.execute(
        "SELECT countback FROM tie_breaks WHERE from_year <= ? AND to_year >= ?",
        (year, year)).fetchone()
    depth = _scale_length(scale)
    if rule is None or rule[0] != RACE_PLACES or depth is None:
        return None
    run, won = con.execute(
        """SELECT SUM(status = 'completed'),
                  (SELECT COUNT(DISTINCT e.race_id) FROM race_entries e
                     JOIN races w ON w.id = e.race_id
                    WHERE w.year = ? AND w.status = 'completed'
                      AND e.finish_position = 1)
             FROM races WHERE year = ?""", (year, year)).fetchone()
    if run != won:
        return None
    column = "driver_id" if kind == "drivers" else "constructor_id"
    counts = {}
    for ident, place, n in con.execute(
            f"""SELECT e.{column}, e.finish_position, COUNT(*)
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                 WHERE r.year = ? AND r.status = 'completed'
                   AND e.{column} IS NOT NULL
                   AND e.finish_position BETWEEN 1 AND ?
                 GROUP BY e.{column}, e.finish_position""", (year, depth)):
        counts.setdefault(ident, {})[place] = n

    def gained(place):
        return races if place == 1 or (kind == "constructors" and place == 2) else 0

    def loses_tie(rival, leader):
        for place in range(1, depth + 1):
            mine = counts.get(rival, {}).get(place, 0) + gained(place)
            theirs = counts.get(leader, {}).get(place, 0)
            if mine != theirs:
                return mine < theirs
        return None

    return loses_tie


def _one_two(scale):
    """A points scale's first two places added, or None where it does not
    hold two numbers."""
    try:
        places = json.loads(scale)
    except (TypeError, ValueError):
        return None
    if not isinstance(places, list) or len(places) < 2:
        return None
    if not all(isinstance(p, (int, float)) for p in places[:2]):
        return None
    return places[0] + places[1]


def _system(con, year, session):
    return con.execute(
        """SELECT win_points, fastest_lap_points, dropped_scores, scale
             FROM points_systems
            WHERE session = ? AND from_year <= ?
              AND (to_year IS NULL OR to_year >= ?)
            ORDER BY from_year DESC LIMIT 1""", (session, year, year)).fetchone()


def _table(con, year, kind, column):
    return [(ident, points) for ident, points in con.execute(
        f"""SELECT {column}, points FROM v_standings_final
             WHERE year = ? AND table_type = ? AND points IS NOT NULL
               AND position IS NOT NULL""", (year, kind))]


def still_running(con):
    """The years with a round run and a round to run."""
    return [row[0] for row in con.execute(
        """SELECT year FROM races GROUP BY year
            HAVING SUM(status = 'completed') > 0
               AND SUM(status <> 'completed') > 0 ORDER BY year""")]


def decided(con, year):
    """{'drivers': id or None, 'constructors': id or None} for a season being
    run, or None where the arithmetic declines the whole season."""
    run, races, sprints = con.execute(
        """SELECT SUM(status = 'completed'), SUM(status <> 'completed'),
                  SUM(CASE WHEN status <> 'completed' THEN sprint ELSE 0 END)
             FROM races WHERE year = ?""", (year,)).fetchone()
    after = con.execute(
        """SELECT MAX(after_round) FROM standings
            WHERE year = ? AND basis = 'running'""", (year,)).fetchone()[0]
    race = _system(con, year, "race")
    if not races or after != run or race is None:
        return None
    win, lap, dropped, scale = race
    if dropped != EVERY_RESULT_COUNTS or win is None or lap is None:
        return None
    sprint = _system(con, year, "sprint")
    if sprints and sprint is None:
        return None

    driver_most = races * (win + lap) + (sprints * sprint[0] if sprints else 0)
    answer = {
        "drivers": leader_beyond_reach(
            _table(con, year, "drivers", "driver_id"), driver_most,
            countback(con, year, "drivers", scale, races)),
        "constructors": None,
    }
    race_pair = _one_two(scale)
    sprint_pair = _one_two(sprint[3]) if sprints else 0
    if (year >= max(CONSTRUCTORS_FROM, EVERY_CAR_COUNTS_FROM)
            and race_pair is not None and sprint_pair is not None):
        answer["constructors"] = leader_beyond_reach(
            _table(con, year, "constructors", "constructor_id"),
            races * (race_pair + lap) + sprints * sprint_pair,
            countback(con, year, "constructors", scale, races))
    return answer


def unrecorded(con):
    """[(year, kind, id)] for every title the arithmetic has decided in a
    season being run whose champion `seasons` does not record, in year
    order, drivers before constructors. A season the arithmetic declines,
    or one with no `seasons` row, adds nothing."""
    found = []
    for year in still_running(con):
        answer = decided(con, year)
        if answer is None:
            continue
        for kind, column in CHAMPION.items():
            held = con.execute(f"SELECT {column} FROM seasons WHERE year = ?",
                               (year,)).fetchone()
            if held is not None and held[0] is None and answer[kind] is not None:
                found.append((year, kind, answer[kind]))
    return found


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    con = sqlite3.connect(os.path.join(root, "f1.db"))
    for year in still_running(con):
        print(year, decided(con, year))


if __name__ == "__main__":
    main()
