#!/usr/bin/env python3
"""
The records a note claims, held to the race records (PM-65).

A note states a record as prose: "nobody has since", "still the lowest
starting position for a winner", "the only Italian double champion". Most were
true when written, and the next race can end any of them. `records` was
derived from the race tables from v2.23 on, but nothing read the notes beside
it, so by PM-65 sixteen of them said something the tables did not: Arrows were
still "the most of any constructor" without a win, on 382 starts against
Sauber's 547, and McLaren's 833 points of 2025 "set a constructors' record"
under Red Bull's 860.

So each claim here is a sentence of a note, word for word, with the query
that says who or what holds it and the answer the sentence gives. verify.py
asks two things of every one:

  the sentence is in the note    a FAIL where it is not: a note reworded
                                 without its claim is no longer checked
  the query gives that answer    a WARN where it does not: a new result does
                                 that, and a race must not wait for its
                                 prose ([D-56] would hold back the race's own
                                 rows for it). The answer is to reword the
                                 note and its claim together.

A claim that is one holder's record reads the row of `records` that derives
it. The rest have a query here, a tie included: `records` names the holders
of one for display and keys none of them.

    python3 tools/note_claims.py        print every claim and its answer

What is not here, and why. This is a set of the claims a later result could
end, not every superlative in the database:

  settled          "the first", "until 2023", "a record at the time": no
                   later race changes it
  not held         the Triple Crown, titles on two wheels, the only woman to
                   score, the last front-engined winner: nothing here says
                   who else has done it, or says it of every winner
  the clinching    youngest champion, which needs the round a title was
                   won at (known_gaps #12)
  opinion          "the most inventive designer in the sport's history"

A note that comes to state a record a later result could end gets its claim
here in the same change.
"""
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _record(*keys):
    """The holders of these `records`: the id, or the names where it is shared."""
    names = ", ".join(f"'{k}'" for k in keys)
    return ("SELECT DISTINCT COALESCE(holder_id, holder) FROM records "
            f"WHERE key IN ({names})")


def _record_value(key):
    """The holder of one record and its figure as displayed, for a sentence
    that states the figure or the season too."""
    return f"SELECT holder_id, value FROM records WHERE key = '{key}'"


# A win, or a title, in a car the driver built: the constructor carries the
# driver's surname, or is Eagle, which Dan Gurney did not name for himself.
_OWN_CAR = "(d.full_name LIKE '% ' || k.name OR (d.id = 'gurney' AND k.id = 'eagle'))"
_OWN_CAR_WINS = f"""SELECT DISTINCT d.id FROM race_entries e
    JOIN drivers d ON d.id = e.driver_id
    JOIN constructors k ON k.id = e.constructor_id
    WHERE e.finish_position = 1 AND {_OWN_CAR}"""
_OWN_CAR_TITLES = f"""SELECT s.year, d.id FROM seasons s
    JOIN drivers d ON d.id = s.drivers_champion
    JOIN constructors k ON k.id = s.champion_team WHERE {_OWN_CAR}"""
_OWN_CAR_WINNERS = {("brabham",), ("gurney",), ("mclaren-d",)}

# "Every season" is every season whose last round has been run. A season under
# way is left out: Bahrain opens 2027 four months before its British round, and
# counting the year then would say nothing is held every season.
_SEASONS_RUN = """SELECT year FROM races GROUP BY year
    HAVING SUM(status <> 'completed') = 0"""
_EVERY_SEASON = f"""SELECT gp_id FROM races WHERE year IN ({_SEASONS_RUN})
    GROUP BY gp_id HAVING COUNT(DISTINCT year) = (SELECT COUNT(*) FROM ({_SEASONS_RUN}))"""
_MONACO_MISSED = """SELECT DISTINCT year FROM races WHERE year NOT IN
    (SELECT year FROM races WHERE gp_id = 'monaco')"""
_MONACO_YEARS = {(1951,), (1952,), (1953,), (1954,), (2020,)}

_EVERY_SEASON_TEAM = f"""SELECT e.constructor_id FROM race_entries e
    JOIN races r ON r.id = e.race_id
    WHERE r.year IN ({_SEASONS_RUN}) AND e.constructor_id IS NOT NULL
    GROUP BY e.constructor_id
    HAVING COUNT(DISTINCT r.year) = (SELECT COUNT(*) FROM ({_SEASONS_RUN}))"""

_RB19 = ("highest-season-win-share-constructor",
         {("red-bull", "95.45% (21 of 22, 2023)")})

_LAST_SWISS_RACE = """SELECT MAX(r.year) FROM races r
    JOIN circuits c ON c.id = r.circuit_id WHERE c.country = 'Switzerland'"""

# (table, row, column, the sentence, the query, the answer the sentence gives)
CLAIMS = [
    # ------------------------------------------------------------- drivers
    ("drivers", "baghetti", "notes",
     "Only Nino Farina and Johnnie Parsons, both in the championship's first season, "
     "had done the same, and nobody has since.",
     """SELECT e.driver_id FROM race_entries e JOIN races r ON r.id = e.race_id
        WHERE e.finish_position = 1 AND NOT EXISTS (
            SELECT 1 FROM race_entries e2 JOIN races r2 ON r2.id = e2.race_id
            WHERE e2.driver_id = e.driver_id
              AND (r2.year, r2.round) < (r.year, r.round))""",
     {("farina",), ("parsons",), ("baghetti",)}),
    ("drivers", "gurney", "notes",
     "one of three men to do so, with Jack Brabham and Bruce McLaren.",
     _OWN_CAR_WINS, _OWN_CAR_WINNERS),
    ("drivers", "brabham", "notes",
     "The only driver to win the World Championship in a car of his own construction (1966).",
     _OWN_CAR_TITLES, {(1966, "brabham")}),
    ("drivers", "fangio", "notes",
     "Titles with four different constructors — Alfa Romeo, Mercedes, Ferrari and Maserati "
     "— a feat never repeated.",
     """SELECT drivers_champion FROM seasons WHERE drivers_champion IS NOT NULL
        GROUP BY drivers_champion HAVING COUNT(DISTINCT champion_team) >= 4""",
     {("fangio",)}),
    ("drivers", "fangio", "notes", "still the highest win rate in the sport.",
     _record("highest-win-rate"), {("fangio",)}),
    ("drivers", "rindt", "notes", "The sport's only posthumous World Champion.",
     _record("posthumous-champion"), {("rindt",)}),
    ("drivers", "hamilton", "notes", "The record holder for wins and poles",
     _record("most-wins", "most-poles"), {("hamilton",)}),
    ("drivers", "hamilton", "notes", "has shared Schumacher's record for titles since 2020.",
     """WITH t AS (SELECT drivers_champion AS id, COUNT(*) AS n FROM seasons
                    WHERE drivers_champion IS NOT NULL GROUP BY drivers_champion)
        SELECT id FROM t WHERE n = (SELECT MAX(n) FROM t)""",
     {("hamilton",), ("schumacher",)}),
    # Starts, not the entries `records` counts: a start is anything but a
    # result that says the car never took one, as build.py's STARTED has it.
    ("drivers", "alonso", "notes", "holds the record for most race starts.",
     """WITH s AS (SELECT driver_id, COUNT(*) AS n FROM race_entries
                    WHERE COALESCE(position_text, '')
                          NOT IN ('DNQ', 'DNPQ', 'DNS', 'DNP', 'EX')
                    GROUP BY driver_id)
        SELECT driver_id FROM s WHERE n = (SELECT MAX(n) FROM s)""",
     {("alonso",)}),
    ("drivers", "verstappen", "notes",
     "Youngest ever F1 starter at 17 and youngest winner at 18.",
     _record("youngest-starter", "youngest-winner"), {("verstappen",)}),
    ("drivers", "fagioli", "notes", "the oldest man to win a championship Grand Prix.",
     _record("oldest-winner"), {("fagioli",)}),
    ("drivers", "watson", "notes", "still the lowest starting position for a winner.",
     _record("lowest-grid-position-for-a-winner"), {("watson",)}),
    ("drivers", "heidfeld", "notes", "Holds the record for most podium finishes without a win.",
     _record("most-podiums-without-a-win"), {("heidfeld",)}),
    ("drivers", "gethin", "notes", "the closest finish in the sport's history",
     """WITH g AS (SELECT r.year, r.gp_id, CAST(SUBSTR(e.gap, 2) AS REAL) AS s
                     FROM race_entries e JOIN races r ON r.id = e.race_id
                    WHERE e.finish_position = 2 AND e.gap GLOB '+[0-9]*.[0-9]*'
                      AND e.gap NOT LIKE '%:%')
        SELECT year, gp_id, s FROM g WHERE s = (SELECT MIN(s) FROM g)""",
     {(1971, "italian", 0.01)}),
    ("drivers", "kubica", "notes", "Poland's only GP winner (Canada 2008).",
     """SELECT e.driver_id, r.year, r.gp_id FROM race_entries e
        JOIN races r ON r.id = e.race_id JOIN drivers d ON d.id = e.driver_id
        WHERE e.finish_position = 1 AND d.nationality = 'Poland'""",
     {("kubica", 2008, "canadian")}),
    ("drivers", "scarfiotti", "notes",
     "Last Italian to win the Italian GP for Ferrari, in 1966.",
     """SELECT e.driver_id, MAX(r.year) FROM race_entries e
        JOIN races r ON r.id = e.race_id JOIN drivers d ON d.id = e.driver_id
        WHERE e.finish_position = 1 AND r.gp_id = 'italian'
          AND e.constructor_id = 'ferrari' AND d.nationality = 'Italy'""",
     {("scarfiotti", 1966)}),
    # The team is the Faenza one, whatever name it raced under.
    ("drivers", "gasly", "notes", "the team's second and last victory.",
     """SELECT COUNT(DISTINCT e.race_id), MAX(r.year) FROM race_entries e
        JOIN races r ON r.id = e.race_id JOIN constructors k ON k.id = e.constructor_id
        WHERE e.finish_position = 1 AND k.lineage_chain = 'faenza'""",
     {(2, 2020)}),

    # -------------------------------------------------------- constructors
    ("constructors", "ferrari", "notes",
     "The only constructor to have contested every season since 1950.",
     _EVERY_SEASON_TEAM, {("ferrari",)}),
    ("constructors", "ferrari", "notes",
     "Fifteen drivers' titles and sixteen constructors' titles, the last in 2008.",
     """SELECT SUM(champion_team = 'ferrari'), SUM(constructors_champion = 'ferrari'),
               MAX(CASE WHEN 'ferrari' IN (champion_team, constructors_champion)
                        THEN year END) FROM seasons""",
     {(15, 16, 2008)}),
    ("constructors", "mclaren", "notes", "Second only to Ferrari in wins and titles.",
     """SELECT (SELECT COUNT(*) FROM constructors x WHERE x.wins >= k.wins),
               (SELECT COUNT(*) FROM constructors x
                 WHERE x.drivers_titles + x.constructors_titles
                       >= k.drivers_titles + k.constructors_titles),
               f.wins > k.wins,
               f.drivers_titles + f.constructors_titles
                   > k.drivers_titles + k.constructors_titles
        FROM constructors k, constructors f WHERE k.id = 'mclaren' AND f.id = 'ferrari'""",
     {(2, 2, 1, 1)}),
    ("constructors", "red-bull", "notes",
     "Its 2023 season — 21 wins from 22 — is the most dominant in the sport's history.",
     _record_value(_RB19[0]), _RB19[1]),
    ("constructors", "wolf", "notes", "a feat matched since only by Brawn GP.",
     """SELECT DISTINCT e.constructor_id FROM race_entries e JOIN races r ON r.id = e.race_id
        WHERE e.finish_position = 1 AND e.constructor_id IS NOT NULL
          AND r.year >= 1977 AND NOT EXISTS (
            SELECT 1 FROM race_entries e2 JOIN races r2 ON r2.id = e2.race_id
            WHERE e2.constructor_id = e.constructor_id
              AND (r2.year, r2.round) < (r.year, r.round))""",
     {("wolf",), ("brawn",)}),
    ("constructors", "eagle", "notes",
     "one of three men to do so, with Jack Brabham and Bruce McLaren.",
     _OWN_CAR_WINS, _OWN_CAR_WINNERS),

    # ------------------------------------------------------------- seasons
    ("seasons", 1953, "notes", "Ascari remains the only Italian double champion.",
     """SELECT s.drivers_champion, COUNT(*) FROM seasons s
        JOIN drivers d ON d.id = s.drivers_champion
        WHERE d.nationality = 'Italy' GROUP BY s.drivers_champion HAVING COUNT(*) >= 2""",
     {("ascari", 2)}),
    ("seasons", 1955, "notes", "Switzerland has never held a championship race since.",
     _LAST_SWISS_RACE, {(1954,)}),
    ("seasons", 1966, "notes",
     "Brabham is still the only man to win the title in a car bearing his own name.",
     _OWN_CAR_TITLES, {(1966, "brabham")}),
    ("seasons", 1970, "notes", "the sport's only posthumous World Champion.",
     _record("posthumous-champion"), {("rindt",)}),
    ("seasons", 1984, "notes", "The closest margin in history: half a point.",
     _record_value("closest-championship-margin"), {("lauda", "0.5 points, 1984")}),
    ("seasons", 2002, "notes",
     "Schumacher finished on the podium in every race — still unmatched.",
     """SELECT r.year, e.driver_id FROM race_entries e JOIN races r ON r.id = e.race_id
        WHERE e.finish_position <= 3 GROUP BY r.year, e.driver_id
        HAVING COUNT(*) = (SELECT COUNT(*) FROM races x WHERE x.year = r.year)""",
     {(2002, "schumacher")}),
    # The longest run of wins that ended a season, not the longest run.
    ("seasons", 2013, "notes", "Nine consecutive wins to end the season — a record.",
     """WITH won AS (SELECT r.year, r.round, e.driver_id FROM race_entries e
                       JOIN races r ON r.id = e.race_id WHERE e.finish_position = 1),
             done AS (SELECT year, MAX(round) AS last FROM races GROUP BY year
                      HAVING SUM(status <> 'completed') = 0),
             run AS (SELECT w.year, w.driver_id, d.last - COALESCE((
                         SELECT MAX(x.round) FROM races x
                          WHERE x.year = w.year AND NOT EXISTS (
                              SELECT 1 FROM won y WHERE y.year = x.year
                                 AND y.round = x.round AND y.driver_id = w.driver_id)), 0) AS n
                       FROM won w JOIN done d ON d.year = w.year AND d.last = w.round)
        SELECT year, driver_id, n FROM run WHERE n = (SELECT MAX(n) FROM run)""",
     {(2013, "vettel", 9)}),
    ("seasons", 2023, "notes",
     "The most dominant season on record: 19 wins from 22, Red Bull winning 21 of 22",
     _record_value(_RB19[0]), _RB19[1]),
    ("seasons", 2027, "notes", "ten of them Sprint events — the most in a season.",
     """WITH s AS (SELECT year, SUM(sprint) AS n FROM races GROUP BY year)
        SELECT year, n FROM s WHERE n = (SELECT MAX(n) FROM s)""",
     {(2027, 10)}),

    # ------------------------------------------- circuits and Grands Prix
    ("circuits", "miami", "notes", "as many as any country has held in one season.",
     """SELECT MAX(n) FROM (SELECT COUNT(*) AS n FROM races r
            JOIN circuits c ON c.id = r.circuit_id GROUP BY r.year, c.country)""",
     {(3,)}),
    ("circuits", "monaco", "notes", "missing only 1951-54 and 2020.",
     _MONACO_MISSED, _MONACO_YEARS),
    ("circuits", "monza", "notes", "Has held every Italian GP but one (Imola, 1980).",
     "SELECT year, circuit_id FROM races WHERE gp_id = 'italian' AND circuit_id <> 'monza'",
     {(1980, "imola")}),
    ("circuits", "hungaroring", "notes", "Has been on every calendar since 1986.",
     """SELECT MIN(year), (SELECT COUNT(DISTINCT year) FROM races WHERE year >= 1986)
                         - COUNT(DISTINCT year)
        FROM races WHERE circuit_id = 'hungaroring'""",
     {(1986, 0)}),
    ("circuits", "yas-marina", "notes",
     "Has hosted the season finale every year since 2014, and did in its first two.",
     """SELECT r.year FROM races r WHERE r.year >= 2009 AND r.circuit_id <> 'yas-marina'
           AND r.round = (SELECT MAX(x.round) FROM races x WHERE x.year = r.year)""",
     {(2011,), (2012,), (2013,)}),
    ("circuits", "bremgarten", "notes",
     "no championship race has been held there since 1954.",
     _LAST_SWISS_RACE, {(1954,)}),
    ("circuits", "pescara", "characteristics",
     "The longest circuit ever to hold a World Championship Grand Prix",
     _record("longest-circuit"), {("pescara",)}),
    ("grands_prix", "british", "notes", "one of only two events with an unbroken run.",
     _EVERY_SEASON, {("british",), ("italian",)}),
    ("grands_prix", "italian", "notes", "The other event held every season since 1950.",
     _EVERY_SEASON, {("british",), ("italian",)}),
    ("grands_prix", "monaco", "notes", "Missing only 1951-54 and 2020.",
     _MONACO_MISSED, _MONACO_YEARS),
    ("grands_prix", "french", "notes", "Absent since 2022.",
     "SELECT MAX(year) FROM races WHERE gp_id = 'french'", {(2022,)}),
    ("grands_prix", "pescara", "notes", "on the longest circuit ever used.",
     _record("longest-circuit"), {("pescara",)}),

    # ------------------------------------------- people, eras and the cars
    ("personnel", "enzo-ferrari", "significance", "the only team to contest every season.",
     _EVERY_SEASON_TEAM, {("ferrari",)}),
    ("engine_manufacturers", "ferrari-eng", "notes",
     "The only manufacturer present for every season.",
     f"""SELECT engine_manufacturer_id FROM season_entrants
        WHERE year IN ({_SEASONS_RUN}) AND engine_manufacturer_id IS NOT NULL
        GROUP BY engine_manufacturer_id
        HAVING COUNT(DISTINCT year) = (SELECT COUNT(*) FROM ({_SEASONS_RUN}))""",
     {("ferrari",)}),
    ("eras", 9, "summary", "Red Bull's 2023 was the most dominant season on record",
     _record_value(_RB19[0]), _RB19[1]),
    ("cars", "lotus-72", "story", "Rindt remains the only posthumous World Champion.",
     _record("posthumous-champion"), {("rindt",)}),
    ("cars", "red-bull-rb19", "story", "Verstappen won ten in a row, a record.",
     "SELECT holder_id, value_num FROM records WHERE key = 'most-consecutive-wins'",
     {("verstappen", 10.0)}),
]


def name(claim):
    """`table row: the sentence`, which is how a check names it."""
    table, key, _, sentence = claim[:4]
    return f"{table} {key}: {sentence}"


def note(con, claim):
    """The note a claim quotes, or None where the row has none or is gone."""
    table, key, column = claim[:3]
    # The primary key, which is `year` on seasons and `id` elsewhere.
    pk = [c[1] for c in con.execute(f'PRAGMA table_info("{table}")') if c[5]][0]
    row = con.execute(f'SELECT "{column}" FROM "{table}" WHERE "{pk}" = ?', (key,)).fetchone()
    return row and row[0]


def unquoted(con):
    """The claims whose sentence is no longer in the note."""
    return [name(c) for c in CLAIMS if c[3] not in (note(con, c) or "")]


def outgrown(con):
    """The claims the race records no longer give the sentence's answer to,
    each with the answer they give now."""
    out = []
    for claim in CLAIMS:
        got = {tuple(row) for row in con.execute(claim[4])}
        if got != claim[5]:
            now = "; ".join(" ".join(map(str, r)) for r in sorted(got, key=str))
            out.append(f"{name(claim)} — now {now or 'nothing'}")
    return out


def main():
    con = sqlite3.connect(os.path.join(ROOT, "f1.db"))
    bad = [f"not in the note: {n}" for n in unquoted(con)] + outgrown(con)
    for claim in CLAIMS:
        print(name(claim))
        print("    " + "; ".join(" ".join(map(str, r)) for r in con.execute(claim[4])))
    print(f"\n{len(CLAIMS)} claims, {len(bad)} the database does not bear out")
    for line in bad:
        print("  -", line)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
