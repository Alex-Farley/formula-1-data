/**
 * One race's page: its queries, its four tables' columns and the order a
 * classification is printed in, read by Race.jsx and by scripts/prerender.js
 * (PD-02, rung four).
 *
 * WHY THIS FILE EXISTS
 *     The static race page carried a seven-column classification to the
 *     app's ten — no chassis, no fastest-lap column, "Status" against "Out",
 *     the fastest lap folded into the status cell — ordered by a different
 *     rule, and no qualifying, sprint or pit-stop table at all, so a crawler
 *     read a different race from the one a reader saw. The definitions live
 *     here once.
 *
 * See queries/drivers.js for what a column's `text` is.
 */
import { EMPTY, classificationOrder, finished, inWords, missing, number, ordinal, points, raceDates, result, shortNames, text } from '../lib/format.js'
import { DERIVATION } from './records.js'
import { linked } from '../lib/tiles.js'
import { podium } from '../lib/podium.js'
import { LABELS, SHARED } from '../lib/site.js'
import { LATE_NOTE, raceDay } from '../lib/refresh.js'

/**
 * AF-07: the layout a race ran, as v_race_venues in schema.sql resolves it -
 * the one-off the race names (races.layout_key), or else the timeline row
 * whose years cover the season. The race page once matched the one-off
 * alone, so every other round at a circuit with a timeline said no layout
 * was recorded. verify.py holds both halves of the rule: a timeline that
 * covers every race at its circuit, without overlaps, and so one row per
 * race. Read by RACE here and by the static race pages' own query.
 */
export const LAYOUT_RACED_JOIN = `LEFT JOIN circuit_layouts cl ON cl.circuit_id = r.circuit_id AND (
             (r.layout_key IS NOT NULL AND cl.layout_key = r.layout_key)
          OR (r.layout_key IS NULL AND cl.by_year = 1 AND r.year >= cl.from_year
              AND (cl.to_year IS NULL OR r.year <= cl.to_year)))`

/*
 * AF-131: how many laps the grid time is the sum of - 2 in the aggregate
 * qualifying of 2005's first six rounds, 1 in every period qualifying_formats
 * dates otherwise, and NULL before 1996, where it dates none and each time is
 * one lap. It reads `sessions`, how many timed sessions' times went into the
 * grid, because each of those times is one lap: the only period with two is
 * 2005's "single lap, aggregate". Read by RACE and by the static race pages'
 * own query.
 */
export const QUALIFYING_LAPS = `(SELECT qf.sessions FROM qualifying_formats qf
     WHERE qf.session = 'race'
       AND (qf.from_year < r.year OR (qf.from_year = r.year AND qf.from_round <= r.round))
       AND (qf.to_year IS NULL OR qf.to_year >= r.year)
     ORDER BY qf.from_year DESC, qf.from_round DESC LIMIT 1)`

export const RACE = `
  SELECT r.*, c.name AS circuit, c.locality, c.country,
         ${QUALIFYING_LAPS} AS qualifying_laps,
         cl.layout_name, cl.length_km AS layout_km, cl.turns AS layout_turns,
         g.name AS gp_full,
         o.path AS outline, o.length_km AS outline_km, o.turns AS outline_turns
    FROM races r
    LEFT JOIN circuits c        ON c.id = r.circuit_id
    ${LAYOUT_RACED_JOIN}
    LEFT JOIN grands_prix g     ON g.id = r.gp_id
    LEFT JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
   WHERE r.year = ? AND r.round = ?
`

/** PD-44: `grid_move` is the slot minus the qualifying position; gridMoveColumns() below prints it. */
export const ENTRIES = `
  SELECT e.*, d.full_name AS driver, d.abbreviation, d.nationality, k.name AS constructor,
         k.country AS constructor_country, ch.name AS chassis,
         e.grid - q.position AS grid_move
    FROM race_entries e
    JOIN races r         ON r.id = e.race_id
    LEFT JOIN qualifying q ON q.race_id = e.race_id AND q.driver_id = e.driver_id
    LEFT JOIN drivers d  ON d.id = e.driver_id
    LEFT JOIN constructors k ON k.id = e.constructor_id
    LEFT JOIN chassis ch ON ch.id = e.chassis_id
   WHERE r.year = ? AND r.round = ?
`

/**
 * What counts as a start, for the SQLite the browser runs.
 *
 * THIS IS build.py's STARTED, and it is here as a constant rather than
 * written into a query because the driver strip (queries/driver.js's
 * DERIVED) asks the question three times - how many starts, how many starts
 * have no grid recorded, how many have no lap count - and the race's
 * standfirst a fourth (RACE_HISTORY below), and one rule spelled four times
 * is how the country vocabulary split. It lives in this module because
 * driver.js already imports this one and not the other way round.
 * tests/test_conventions.py compares this string's codes with build.py's
 * and fails if either moves without the other.
 *
 * An entry is a start unless the source's result says it never was. A
 * pit-lane start counts; so does a retirement on the first lap. The rule
 * reads the alias `e`, so a query interpolating it names race_entries `e`.
 */
export const STARTED = "COALESCE(e.position_text, '') NOT IN ('DNQ', 'DNPQ', 'DNS', 'DNP', 'EX')"

/**
 * What the race's standfirst says beyond who won (CD-39, CD-61): one row per
 * entry classified in the first three, with what each had done before this
 * round, and the field's two counts on every row.
 *
 * "Before" is every round earlier in the championship's order - an earlier
 * season, or an earlier round of this one - so the counts are of the race
 * records as they stood on the morning of the race, and a later result
 * cannot change them. Each is counted by the rule its page uses, so the
 * standfirst cannot disagree with the career it is about:
 *
 *   - wins_before and podiums_before as the driver strip counts a win and a
 *     podium (queries/driver.js's DERIVED): a row classified first, or in
 *     the first three, each shared drive credited to both drivers;
 *   - team_wins_before as v_wins_by_constructor counts a constructor's win:
 *     the distinct races its cars were classified first in. NULL where the
 *     entry has no constructor - the eleven Indianapolis 500s - since a win
 *     nobody is credited with has no first;
 *   - record_before as /records' Most Grand Prix wins counts it: the most
 *     wins any one driver held before this round, NULL before the first win;
 *   - rounds_before, so the very first round, before which there is nothing
 *     to be first against, makes no claim at all;
 *   - starters by STARTED above, and classified as the strip's Entries tile
 *     counts it: a finishing position held;
 *   - one_car_each, 1 where each starter is a car of its own: no shared
 *     drive flagged, no starter with neither a grid slot nor a pit-lane
 *     start, and no two starters on one slot. The two counts are of drivers,
 *     and on a race where two drivers took one car - a flagged shared
 *     drive, or a relief driver the source lists with no grid, as Tony
 *     Rolt at the 1950 British Grand Prix - they overstate the cars that
 *     started, so the standfirst says nothing of the field there.
 *
 * Read by Race.jsx and by scripts/prerender.js with (year, round).
 */
export const RACE_HISTORY = `
  WITH here AS (SELECT id, year, round FROM races WHERE year = ?1 AND round = ?2),
  earlier AS (
    SELECT r.id FROM races r, here h
     WHERE r.year < h.year OR (r.year = h.year AND r.round < h.round)),
  wins AS (
    SELECT w.driver_id, COUNT(*) AS n
      FROM race_entries w
     WHERE w.finish_position = 1 AND w.race_id IN (SELECT id FROM earlier)
     GROUP BY w.driver_id),
  field AS (
    SELECT SUM(${STARTED}) AS starters, SUM(e.finish_position IS NOT NULL) AS classified,
           COALESCE(MAX(${STARTED} AND (COALESCE(e.shared_drive, 0) = 1 OR (e.grid IS NULL AND e.grid_text IS NULL))), 0) = 0
             AND SUM(${STARTED} AND e.grid IS NOT NULL) = COUNT(DISTINCT CASE WHEN ${STARTED} THEN e.grid END)
             AS one_car_each
      FROM race_entries e JOIN here h ON e.race_id = h.id)
  SELECT x.driver_id, d.full_name AS driver, x.finish_position, x.constructor_id, k.name AS constructor,
         -- No row in wins is no win before: a count, so zero is established.
         COALESCE((SELECT n FROM wins WHERE wins.driver_id = x.driver_id), 0) AS wins_before,
         (SELECT COUNT(*) FROM race_entries p
           WHERE p.driver_id = x.driver_id AND p.finish_position <= 3
             AND p.race_id IN (SELECT id FROM earlier)) AS podiums_before,
         CASE WHEN x.constructor_id IS NULL THEN NULL ELSE
           (SELECT COUNT(DISTINCT p.race_id) FROM race_entries p
             WHERE p.constructor_id = x.constructor_id AND p.finish_position = 1
               AND p.race_id IN (SELECT id FROM earlier)) END AS team_wins_before,
         (SELECT MAX(n) FROM wins) AS record_before,
         (SELECT COUNT(*) FROM earlier) AS rounds_before,
         f.starters, f.classified, f.one_car_each
    FROM race_entries x
    JOIN here h ON x.race_id = h.id
    CROSS JOIN field f
    LEFT JOIN drivers d      ON d.id = x.driver_id
    LEFT JOIN constructors k ON k.id = x.constructor_id
   WHERE x.finish_position BETWEEN 1 AND 3
   ORDER BY x.finish_position, x.id
`

export const QUALIFYING = `
  SELECT q.*, d.full_name AS driver, k.name AS constructor, k.country AS constructor_country,
         e.grid_text, e.grid - q.position AS grid_move
    FROM qualifying q
    JOIN races r         ON r.id = q.race_id
    LEFT JOIN race_entries e ON e.race_id = q.race_id AND e.driver_id = q.driver_id
    LEFT JOIN drivers d  ON d.id = q.driver_id
    LEFT JOIN constructors k ON k.id = q.constructor_id
   WHERE r.year = ? AND r.round = ?
   ORDER BY q.position IS NULL, q.position
`

/* Practice, every session of the weekend in one read, and sprint qualifying
   (LV-03). practice_only rides along so a Friday driver who never started a
   race is marked on the sheet as well as on their own page. */
export const PRACTICE = `
  SELECT p.*, d.full_name AS driver, d.practice_only, k.name AS constructor,
         k.country AS constructor_country
    FROM practice p
    JOIN races r         ON r.id = p.race_id
    LEFT JOIN drivers d  ON d.id = p.driver_id
    LEFT JOIN constructors k ON k.id = p.constructor_id
   WHERE r.year = ? AND r.round = ?
   ORDER BY p.session, p.position IS NULL, p.position
`

export const SPRINT_QUALIFYING = `
  SELECT q.*, d.full_name AS driver, d.practice_only, k.name AS constructor,
         k.country AS constructor_country
    FROM sprint_qualifying q
    JOIN races r         ON r.id = q.race_id
    LEFT JOIN drivers d  ON d.id = q.driver_id
    LEFT JOIN constructors k ON k.id = q.constructor_id
   WHERE r.year = ? AND r.round = ?
   ORDER BY q.position IS NULL, q.position
`

export const SPRINT = `
  SELECT s.*, d.full_name AS driver, k.name AS constructor, k.country AS constructor_country
    FROM sprint_results s
    JOIN races r         ON r.id = s.race_id
    LEFT JOIN drivers d  ON d.id = s.driver_id
    LEFT JOIN constructors k ON k.id = s.constructor_id
   WHERE r.year = ? AND r.round = ?
`

/** Lap order, then stop order: the order the app's table opens in. */
export const PITS = `
  SELECT p.*, d.full_name AS driver
    FROM pit_stops p
    JOIN races r        ON r.id = p.race_id
    LEFT JOIN drivers d ON d.id = p.driver_id
   WHERE r.year = ? AND r.round = ?
   ORDER BY p.lap_number, p.stop_number, p.id
`

/**
 * The span of races any stop is recorded for, which the stint figure's empty
 * state reads (stintsEmpty() below): `year` is the first season (1994 today),
 * named on the races before it, and `latest_year`/`latest_round` the last
 * round holding a stop, after which an empty section is stops not yet
 * published rather than none (SD-40). Read rather than written, so that a
 * source reaching further back, or a refresh adding a round, moves the
 * sentence with it. No row where no stop is held at all.
 */
export const PITS_FROM = `
  WITH held AS (SELECT DISTINCT r.year, r.round FROM pit_stops p JOIN races r ON r.id = p.race_id)
  SELECT (SELECT MIN(year) FROM held) AS year, l.year AS latest_year, l.round AS latest_round
    FROM (SELECT year, round FROM held ORDER BY year DESC, round DESC LIMIT 1) l
`

export const NEIGHBOURS = `
  WITH before AS (
         SELECT year, round, name_used FROM races
          WHERE (year < ?1) OR (year = ?1 AND round < ?2)
          ORDER BY year DESC, round DESC LIMIT 1),
       after AS (
         SELECT year, round, name_used, f1db_layout_id FROM races
          WHERE (year > ?1) OR (year = ?1 AND round > ?2)
          ORDER BY year, round LIMIT 1)
  SELECT
    (SELECT year || '/' || round FROM before)     AS previous,
    (SELECT year || ' ' || name_used FROM before) AS previous_name,
    (SELECT year || '/' || round FROM after)      AS next,
    (SELECT year || ' ' || name_used FROM after)  AS next_name,
    (SELECT o.path FROM after JOIN circuit_outlines o ON o.f1db_layout_id = after.f1db_layout_id) AS next_outline,
    (SELECT COUNT(*) FROM races WHERE year = ?1)  AS rounds
`

/**
 * The registry entries behind the rows this page prints, for the citation's
 * second sentence (CD-08; site.js's behindThisPage says what it reads). The
 * race row, and every classification, qualifying, sprint, pit-stop and
 * timetable row of it: each carries `source_id`, which build.py resolves
 * from `source` and verify.py re-resolves, so this is a join and not a
 * reading of URLs. A classification row's note (DA-46) is cited in `claims`
 * rather than by the row's own source_id - the row is F1DB's, the reason
 * under it a race article's - so the claim behind each note printed is read
 * too. The weather line's two rows are here as well (AF-142). Photographs
 * and the circuit outline are not here: each carries its own credit beside
 * it - per file for a photograph, F1DB's CC BY 4.0 line under the outline -
 * which is the rule for them.
 */
export const RACE_SOURCES = `
  SELECT s.id, s.priority, s.source, s.redistributable, s.share_alike, s.attribution_required
    FROM source_registry s
   WHERE s.id IN (
           SELECT r.source_id FROM races r WHERE r.year = ?1 AND r.round = ?2
     UNION SELECT e.source_id FROM race_entries e JOIN races r ON r.id = e.race_id WHERE r.year = ?1 AND r.round = ?2
     UNION SELECT q.source_id FROM qualifying q JOIN races r ON r.id = q.race_id WHERE r.year = ?1 AND r.round = ?2
     UNION SELECT f.source_id FROM practice f JOIN races r ON r.id = f.race_id WHERE r.year = ?1 AND r.round = ?2
     UNION SELECT y.source_id FROM sprint_qualifying y JOIN races r ON r.id = y.race_id WHERE r.year = ?1 AND r.round = ?2
     UNION SELECT x.source_id FROM sprint_results x JOIN races r ON r.id = x.race_id WHERE r.year = ?1 AND r.round = ?2
     UNION SELECT p.source_id FROM pit_stops p JOIN races r ON r.id = p.race_id WHERE r.year = ?1 AND r.round = ?2
     UNION SELECT t.source_id FROM sessions t JOIN races r ON r.id = t.race_id WHERE r.year = ?1 AND r.round = ?2
     UNION SELECT w.source_id FROM race_weather_reported w JOIN races r ON r.id = w.race_id WHERE r.year = ?1 AND r.round = ?2
     UNION SELECT m.source_id FROM race_weather_modelled m JOIN races r ON r.id = m.race_id WHERE r.year = ?1 AND r.round = ?2
     UNION SELECT c.source_id FROM claims c
             JOIN race_entries e ON c.tbl = 'race_entries' AND c.field = 'note' AND c.row_key = e.race_id || '|' || e.driver_id
             JOIN races r ON r.id = e.race_id
            WHERE r.year = ?1 AND r.round = ?2 AND e.note IS NOT NULL AND e.note <> '')
   ORDER BY s.priority, s.id
`

/**
 * AF-142: what the header says of the race's weather. One row for a race
 * whatever is held, each table's columns NULL where it holds nothing, which
 * raceWeather() reads as not established, and the Copernicus credit the
 * figures carry, which is the database's (AF-149). Read by Race.jsx and by
 * scripts/prerender.js with (year, round).
 */
export const RACE_WEATHER = `
  SELECT w.conditions, w.reported, m.air_max_c, m.rain_mm,
         (SELECT value FROM meta WHERE key = 'copernicus_credit') AS credit
    FROM races r
    LEFT JOIN race_weather_reported w ON w.race_id = r.id
    LEFT JOIN race_weather_modelled m ON m.race_id = r.id
   WHERE r.year = ? AND r.round = ?
`

/* The marks, one 16-unit path each, drawn in the ink of the line they sit in
   by both renderers (.weather-mark). */
export const WEATHER_MARKS = {
  sun: 'M8 5a3 3 0 1 0 0 6a3 3 0 0 0 0-6Z M8 1v2 M8 13v2 M1 8h2 M13 8h2 M3 3l1.5 1.5 M11.5 11.5L13 13 M13 3l-1.5 1.5 M4.5 11.5L3 13',
  cloud: 'M4.5 12.5a3 3 0 0 1-.4-6a4 4 0 0 1 7.7-.9a3.5 3.5 0 0 1 .2 6.9Z',
  rain: 'M4.5 9.5a3 3 0 0 1-.4-6a4 4 0 0 1 7.7-.9a3.5 3.5 0 0 1 .2 6.9Z M5.5 11.5l-1 2.5 M8.5 11.5l-1 2.5 M11.5 11.5l-1 2.5',
}

/* The link Open-Meteo asks for beside wherever its data is shown. */
export const WEATHER_CREDIT = { text: 'Open-Meteo', href: 'https://open-meteo.com/' }

export const WEATHER_HOW = 'How it is modelled'

/* How the figures are modelled, for the disclosure under the line. The
   Copernicus credit raceWeather() puts after it is meta.copernicus_credit,
   whose year build.py reads off the harvest file's date (AF-149, ruled on
   #1200) and which verify.py holds to ATTRIBUTION.md word for word, so
   nothing here types it. */
export const WEATHER_METHOD =
  "ERA5's reanalysis, through Open-Meteo, of the circuit's whole local day and not the race's hours, for the grid cell the circuit sits in and not the track, so a shower can be missing from it."

const CLOUDED = /cloud|overcast|thunder|\bgr[ae]y\b|\bdull\b/i

/**
 * The header's weather line, or null where neither source holds anything.
 *
 * Wet or dry, and so the mark, is the race article's report; a phrase the
 * build read as neither has no mark and no word. Dry is the sun unless the
 * phrase speaks of cloud and not of sun, and the word says so too, since the
 * mark is hidden from a screen reader: "with cloud", which is what a partly
 * cloudy day and an overcast one both were. The sun says dry, not clear: many
 * a phrase that gives it, "Hot, dry", says nothing of the sky. The
 * temperature and rain are ERA5's for the circuit's whole local day: nothing
 * here holds a start time before 2023, so the figure is the day's high and
 * never the temperature at the start, and `modelled` is what makes a renderer
 * label it and credit it: `method` is the disclosure, credit and all. The
 * figures go out with the credit or not at all.
 */
export const raceWeather = (row) => {
  const said = row?.conditions ?? null
  const mark = said === null ? null : said === 'wet' ? 'rain' : CLOUDED.test(row.reported) && !/sun/i.test(row.reported) ? 'cloud' : 'sun'
  const word = mark === null ? null : { rain: 'Wet', cloud: 'Dry, with cloud', sun: 'Dry' }[mark]
  const modelled = row?.air_max_c != null && row?.rain_mm != null && Boolean(row?.credit)
  const figures = modelled
    ? `High of ${Math.round(row.air_max_c)}\u00a0°C, ${row.rain_mm === 0 ? 'no rain' : `${row.rain_mm}\u00a0mm of rain`} on the day`
    : null
  if (word === null && figures === null) return null
  const text = [word, figures].filter(Boolean).join(' · ')
  return modelled ? { mark, text, modelled, method: `${WEATHER_METHOD} ${row.credit}` } : { mark, text, modelled }
}

/* ------------------------------------------------------------------ order */

/**
 * The classification in the order a classification is printed: finishers by
 * position, then everyone else by how far they got. finish_position is NULL
 * for a retirement, so ordering on it in SQL would put every DNF first —
 * SQLite sorts NULL first — which is why both renderers sort here. A sprint
 * is a separate race on the same weekend and is ordered the same way.
 */
export const inClassificationOrder = (rows) =>
  [...rows].sort((a, b) => classificationOrder(a) - classificationOrder(b))

/** What a row achieved, for the rail beside it: podium, points, classified, or nothing. */
export const railOf = (entry) => {
  if (entry.finish_position >= 1 && entry.finish_position <= 3) return 'podium'
  if (entry.points > 0) return 'points'
  if (!missing(entry.finish_position)) return 'classified'
  return ''
}

/* ---------------------------------------------------------------- columns */

export const FASTEST_LAP = 'fastest lap'

// The rail is data, not decoration — what the row achieved, read before any
// of the numbers — and it is always paired with the position beside it, so
// the colour never carries the meaning alone. Because the Pos cell says in
// words what the rail says in colour, the whole column is hidden from
// assistive technology in both renderers: named "Result" for a screen reader,
// it was an empty cell announced as Result on every row, and nothing more
// (AX-12). Its cell carries no text in either renderer.
const rail = { key: 'rail', label: 'Result', align: 'rail', sortable: false, ariaHidden: true, text: () => '' }

/** The classified position, the source's own spelling first ("EX", "NC"), or the em dash. */
export const position = (_, row) => result(row)

/** "Finished" for a classified finisher with no status, the status otherwise, the em dash for neither. */
export const outcome = (value, row) => (finished(value, row.finish_position) ? 'Finished' : text(value))

/*
 * DA-46: why a row reads as it does, where the classification alone cannot
 * say - a Formula Two car in a paid place, a shared drive under the 1958
 * rule, a push-start penalty - held in race_entries.note and cited in claims.
 * The classification's row carries the mark in its driver cell, beside "shared" and the
 * practice sheets' dagger, and the note itself is the first sentence of the
 * footer under the table, naming the driver, so a 0 inside the paid places is
 * never left unexplained. The mark is spoken as where to look, because a
 * screen reader would otherwise read "asterisk". A driver page's "Every
 * entry" marks the same rows by the same helpers (DA-50), its Grand Prix
 * cell carrying the mark and its footer naming the race.
 */
export const ENTRY_NOTE_MARK = '*'
export const ENTRY_NOTE_SPOKEN = '(see the note under the table)'

/** Whether an entry's row carries a note, and so the mark. */
export const hasEntryNote = (row) => !missing(row.note)

const andList = (names) => (names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`)

/**
 * A table's entry notes, one sentence each in the table's order: the rows a
 * note is about, then the note. Two rows given the same reason (a pair of
 * Formula Two cars) share one sentence rather than repeating it. A row is
 * named by its driver, as the classification needs; `nameOf` is for a table
 * whose rows are something else.
 */
export const entryNotes = (entries, nameOf = (row) => text(row.driver ?? row.driver_id)) => {
  const groups = new Map()
  for (const row of entries) {
    if (!hasEntryNote(row)) continue
    const names = groups.get(row.note) ?? []
    names.push(nameOf(row))
    groups.set(row.note, names)
  }
  return [...groups].map(([note, names]) => `${ENTRY_NOTE_MARK} ${andList(names)}: ${note}`)
}

/** The driver, and "shared" where two drivers took turns in the car. */
export const driverName = (name, row) => `${text(name ?? row.driver_id)}${row.shared_drive === 1 ? ` ${SHARED}` : ''}`

/*
 * The classification's driver: driverName() and the mark where the row
 * carries a note. Its own formatter rather than driverName()'s, because Grid
 * to flag and the stint table name the same rows and have no footer giving
 * the note, so a mark there would point at nothing.
 */
const classifiedName = (name, row) => `${driverName(name, row)}${hasEntryNote(row) ? ` ${ENTRY_NOTE_MARK}` : ''}`

/** "●" with the words "fastest lap" for a screen reader; nothing otherwise. */
export const fastestLapMark = (value) => (value === 1 ? `●${FASTEST_LAP}` : '')

/**
 * The car an entry raced, for every surface that names one.
 *
 * The constructor where one is resolved, the entrant's name where none is -
 * which is how eleven winning entries come to be named at all. The
 * Indianapolis 500 counted for the championship from 1950 to 1960 and its
 * winners were entered as "Kurtis Kraft-Offenhauser", "Watson-Offenhauser"
 * and the like, designations no constructor row holds, so `constructor_id`
 * is NULL and `constructor` with it. Reading the stored name alone leaves
 * those pages blank about a car the entry plainly had.
 *
 * It is a function rather than four copies of the expression because it was
 * four copies: the classification's Constructor column and raceSentence()
 * applied it, while the Winner tile in pages/Race.jsx and the Constructor
 * fact row in scripts/prerender.js read `constructor` raw, so one race page
 * named the car in its standfirst and in its table and showed nothing
 * between them (AF-64).
 *
 * Returns undefined for no row, which is what the tile wants for "no note".
 */
export const carName = (row) =>
  row?.constructor_id ? row.constructor : (row?.entrant ?? row?.constructor)

/*
 * AF-157: the race's finishing time, F1DB's as published (race_entries.time
 * and .gap): the winner's elapsed time, and for every other car its gap -
 * "+1.173", "+2 laps" - to the first car home, or its own time where it has
 * no gap, which only the first car home has. The em dash where F1DB gives
 * neither, as for most retirements. It sorts by how far behind: the first
 * car home, then the gaps in seconds, then those in laps, the em dashes
 * last, as any missing value sorts.
 */
export const raceTime = (row) => (row.finish_position === 1 ? (row.time ?? row.gap) : (row.gap ?? row.time)) ?? null

export const raceBehind = (row) => {
  if (missing(row.gap)) return missing(row.time) ? null : 0
  const laps = /^\+(\d+) laps?$/.exec(row.gap)
  if (laps) return Number(laps[1]) * 1e6
  const [whole, ...rest] = row.gap.slice(1).split(':').reverse()
  const seconds = rest.reduce((sum, part, i) => sum + Number(part) * 60 ** (i + 1), Number(whole))
  return Number.isFinite(seconds) ? seconds : null
}

/**
 * Where F1DB's gaps are measured from a car not classified first - 2024
 * round 14, where Russell crossed the line first and was disqualified, and
 * every gap is to his time - the sentence that says so, naming the car; the
 * first car home is the one row holding a time and no gap (verify.py holds
 * both). Nothing in any other race.
 */
export const firstHomeNote = (entries) => {
  const first = entries.find((row) => !missing(row.time) && missing(row.gap) && row.finish_position !== 1)
  return first
    ? `Each gap is to the first car home, ${text(first.driver ?? first.driver_id)}, who is not classified first.`
    : ''
}

/*
 * `derived` marks a column worked out at query time, header included, so a
 * table that fits its box (IX-45, IX-48) closes up a step further to take it:
 * app.css, "A table that fits its box".
 */
export const DERIVED = 'derived'

/*
 * PD-44: how far each driver's grid slot was from the position they
 * qualified in, on the classification and on the qualifying sheet. The two
 * queries above subtract one from the other, and nothing stores it.
 *
 * It says that the two differ and never why, because the database does not
 * hold why (CD-13): GRID_MOVE_METHOD names what can part them and claims none
 * of them for a race.
 *
 * "3 back" and "2 up" rather than a sign, which would leave a reader to work
 * out which way is forward; 0 is a slot that is the qualifying position. The
 * pit lane is the Grid column's PL, no slot and so no number, and any
 * other driver with no slot or no qualifying position on record is an em
 * dash. A slot is the one given, not a start made: a driver classed DNS can
 * hold one, so the words never say the driver started. A race where nobody
 * moved leaves the column and its disclosure out.
 */
export const GRID_MOVE_LABEL = 'Grid move'
export const GRID_MOVE_HOW = `${DERIVATION}: grid move`
export const GRID_MOVE_METHOD =
  'The grid slot a driver was given against the position they qualified in: 3 back is three places further back, 2 up is two places nearer the front, and PL is a place in the pit lane instead of a slot. A driver who did not start can still have one. ' +
  'The record holds both positions and not why they differ; a penalty, a sprint that set the grid, or a change to another driver’s slot can each be the reason.'

const PIT_LANE = 'PL'

export const gridMove = (move, row) => {
  if (missing(move)) return row.grid_text === PIT_LANE ? PIT_LANE : EMPTY
  return move === 0 ? '0' : `${number(Math.abs(move))}\u00a0${move > 0 ? 'back' : 'up'}`
}

const gridMoveColumns = (rows) =>
  rows.some((row) => (missing(row.grid_move) ? row.grid_text === PIT_LANE : row.grid_move !== 0))
    ? [{ key: 'grid_move', label: GRID_MOVE_LABEL, align: 'num', text: gridMove, cellClass: DERIVED }]
    : []

/** What the table's disclosure says, or null where the table shows no grid move. */
export const gridMoveMethod = (rows) => (gridMoveColumns(rows).length === 0 ? null : GRID_MOVE_METHOD)

/*
 * The classification fits its own box from --bp-tablet (IX-45): its ten
 * columns (eleven since AF-157's Time, and twelve where PD-44's Grid move is
 * shown) at max-content were about 960 px, so
 * from 768 to 1,010 px Points and FL scrolled out of view. `WRAPS` on its four columns of words lets a name or
 * a reason break at a space between those widths, and the stylesheet closes
 * the table's cells up there (app.css, "A table that fits its box"); the
 * figures never wrap. A class rather than a rule on the page, so the static
 * table, which prerender.js writes from these same columns, fits too.
 */
const WRAPS = 'wraps'

export const classificationColumns = (entries) => [
  rail,
  { key: 'position_text', label: 'Pos', align: 'num', text: position, glossary: 'results' },
  { key: 'driver', rowHeader: true, label: 'Driver', text: classifiedName, cellClass: WRAPS },
  // The entrant's name where no constructor is resolved: a privateer entry.
  { key: 'constructor', label: 'Constructor', text: (_, row) => text(carName(row)), cellClass: WRAPS },
  { key: 'chassis', label: 'Chassis', text: (name, row) => text(name ?? row.chassis_id), cellClass: WRAPS },
  { key: 'grid_text', label: 'Grid', align: 'num' },
  ...gridMoveColumns(entries),
  { key: 'laps_completed', label: 'Laps', align: 'num' },
  { key: 'time', label: 'Time', align: 'num', text: (_, row) => text(raceTime(row)), sort: raceBehind },
  { key: 'status', label: 'Out', text: outcome, cellClass: WRAPS },
  { key: 'points', label: 'Points', align: 'num', text: points },
  { key: 'fastest_lap', label: 'FL', align: 'num', text: fastestLapMark },
]

/**
 * Why a position appears twice in a classification.
 *
 * Both renderers mark the drivers with the "shared" tag, but only the app
 * explained what the duplicated position meant; the static race page showed
 * the tag and left the reader to guess that a row had been repeated in error
 * (CD-04). A pair rather than one string because the app sets the first
 * sentence as <strong> and the static page writes it out, the same split
 * driver.js's pointsNote uses.
 */
export const SHARED_DRIVE_NOTE = {
  head: 'This race includes a shared drive.',
  body:
    'Two drivers took turns in one car and both are classified in the same position, so a ' +
    'position below appears twice. That is correct, not a duplicated row.',
}

/**
 * What the classification's blanks mean — each sentence only where the blank
 * it explains is on the page.
 *
 * Both sentences were printed unconditionally beneath all 1,163 classifications.
 * The first matched nothing: CD-01 made a classified finisher with no status
 * read "Finished" rather than an em dash, which left no row in the database at
 * all where "Out" is empty (0 of 27,504 entries), so every race page taught a
 * rule about a value the reader will never see, under a column showing
 * "Finished" twenty times. The second is true of 761 of the 1,163 and was
 * asserted on the other 402 (CD-36). The sentences are kept rather than the
 * first deleted, because each one is right whenever its blank appears and the
 * database is rebuilt from sources that may yet produce one.
 *
 * The tests are the cells' own: "Out" is blank exactly where `outcome` falls
 * through to the em dash, and a chassis cell is blank exactly where neither the
 * name nor the id is there for either renderer to print.
 */
export const OUT_NOTE = 'An empty “Out” is a retirement nobody recorded a reason for, not a driver who finished.'

export const CHASSIS_NOTE =
  'A blank chassis is a season the team ran more than one design and no source says which car raced here.'

export const classificationFooter = (entries) =>
  [
    ...entryNotes(entries),
    firstHomeNote(entries),
    entries.some((row) => missing(row.status) && missing(row.finish_position)) ? OUT_NOTE : '',
    entries.some((row) => missing(row.chassis) && missing(row.chassis_id)) ? CHASSIS_NOTE : '',
  ]
    .filter(Boolean)
    .join(' ')

/*
 * AF-131: each session gap as an approximate distance on the track, beside
 * the time. Derived here, for both renderers, and never stored: the gap
 * column is typed only for the top ten since 2006, so the distance comes
 * from the session times themselves.
 *
 * Each driver is measured in their own session, so the track is like for
 * like: in knock-out qualifying the last part a driver set a time in (a Q1
 * knockout against the fastest Q1 lap, the top ten against the fastest Q3
 * lap), and otherwise the one time against the fastest. The distance is the
 * time behind at the session-best lap's average speed - the layout's length
 * over that lap - in whole metres. Where the grid time is the sum of two
 * laps (2005's aggregate), the speed is over both and so is the distance. The length is the layout raced that
 * year: the register's, as the page's "Layout raced" gives it, and F1DB's,
 * under the race's drawing, where the register has no timeline for the
 * circuit (all but two rounds' `layout_key` is NULL, so the timeline or the
 * drawing is what finds the layout; LAYOUT_RACED_JOIN says how).
 *
 * No time, no session best or no length is NULL, an em dash; the session's
 * fastest driver is 0 m, which is a figure. A sheet with no distance at all
 * leaves the column and its disclosure out.
 */
export const DISTANCE_LABEL = '≈ Distance'
export const DISTANCE_METHOD = 'Distance at the session-best lap’s average speed, on the layout raced that year.'
export const KNOCKOUT_METHOD =
  'Each driver is measured against the fastest lap of the last part they set a time in.'
export const AGGREGATE_METHOD =
  'Here the grid time is the sum of two laps, so the distance is over both, at their average speed.'
export const DISTANCE_HOW = `${DERIVATION}: distance`

/** A lap time as the session tables write it, "1:31.373" or "53.904", in seconds; null for anything else. */
export const lapSeconds = (value) => {
  const match = /^(?:(\d+):)?(\d{1,2}(?:\.\d+)?)$/.exec(typeof value === 'string' ? value.trim() : '')
  if (!match) return null
  return (match[1] ? Number(match[1]) * 60 : 0) + Number(match[2])
}

/** The length of the layout raced, in km: the register's, else F1DB's; null where neither holds one. */
export const layoutLength = (race) =>
  race && race.layout_km > 0 ? race.layout_km : race && race.outline_km > 0 ? race.outline_km : null

/** A sheet's timed parts, the last first: Q3, Q2, Q1 in knock-out qualifying, else the one time. */
export const sessionParts = (rows) => (rows.some((q) => q.q1) ? ['q3', 'q2', 'q1'] : ['time'])

/**
 * The sheet's rows, each with `distance_m`: behind its own part's fastest
 * lap, in whole metres, or null. `laps` is how many laps each time sums.
 */
export const withDistance = (rows, km, laps = 1) => {
  const length = km > 0 ? km * (laps > 1 ? laps : 1) : null
  const parts = sessionParts(rows)
  const best = {}
  for (const part of parts) {
    const times = rows.map((row) => lapSeconds(row[part])).filter((t) => t !== null && t > 0)
    best[part] = times.length ? Math.min(...times) : null
  }
  return rows.map((row) => {
    const part = parts.find((p) => lapSeconds(row[p]) !== null)
    const own = part ? lapSeconds(row[part]) : null
    const time = own !== null && own > 0 ? own : null
    const fastest = part ? best[part] : null
    const distance_m =
      length !== null && time !== null && fastest !== null ? Math.round(((time - fastest) * length * 1000) / fastest) : null
    return { ...row, distance_m }
  })
}

const metres = (value) => (missing(value) ? EMPTY : `${number(value)}\u00a0m`)

const distanceColumns = (rows) =>
  rows.some((row) => row.distance_m !== null && row.distance_m !== undefined)
    ? [{ key: 'distance_m', label: DISTANCE_LABEL, align: 'num', text: metres, cellClass: DERIVED }]
    : []

/** What the sheet's disclosure says, or null where the sheet shows no distance. */
export const distanceMethod = (rows, laps = 1) =>
  distanceColumns(rows).length === 0
    ? null
    : [DISTANCE_METHOD, sessionParts(rows)[0] === 'q3' && KNOCKOUT_METHOD, laps > 1 && AGGREGATE_METHOD]
        .filter(Boolean)
        .join(' ')

/*
 * One time per driver before knock-out qualifying arrived in 2006; the best
 * lap of each session from then.
 *
 * A qualifying sheet is read whole, as the classification is: its figures -
 * the three sessions' times, the gap and the interval - are the right-hand
 * columns, and from 768 to 900 px they scrolled 112 px out of view on
 * /races/2024/21, in both qualifying and sprint qualifying (IX-48). So its
 * two columns of words take `WRAPS`, the classification's rule for a table
 * that fits its box. The practice sheets and the sprint's classification take
 * it on the same columns (IX-49): a practice sheet has the same figures at its
 * right edge and its laps after them, and a sprint has its points there.
 */
export const qualifyingColumns = (rows) => [
  { key: 'position_text', label: 'Pos', align: 'num', glossary: 'results' },
  { key: 'driver', rowHeader: true, label: 'Driver', text: (name, row) => text(name ?? row.driver_id), cellClass: WRAPS },
  { key: 'constructor', label: 'Constructor', cellClass: WRAPS },
  { key: 'driver_number', label: 'No.', align: 'num' },
  ...(rows.some((q) => q.q1)
    ? [
        { key: 'q1', label: 'Q1', align: 'num' },
        { key: 'q2', label: 'Q2', align: 'num' },
        { key: 'q3', label: 'Q3', align: 'num' },
      ]
    : [{ key: 'time', label: 'Time', align: 'num' }]),
  { key: 'gap', label: 'Gap', align: 'num' },
  ...distanceColumns(rows),
  { key: 'interval', label: 'Interval', align: 'num' },
  // The grand prix's own sheet alone: sprint qualifying's rows carry no
  // grid_move, since the slot they set is the sprint's.
  ...gridMoveColumns(rows),
]

export const QUALIFYING_FOOTER =
  'Before knock-out qualifying arrived in 2006 there is one time per driver; from 2006, the best lap of each of the three sessions.'

/** The sessions practice rows can belong to, in weekend order, with the name the timetable gives each. */
export const PRACTICE_SESSIONS = [
  ['pre_qualifying', 'Pre-qualifying'],
  ['fp1', 'Practice 1'],
  ['fp2', 'Practice 2'],
  ['fp3', 'Practice 3'],
  ['fp4', 'Practice 4'],
  ['warm_up', 'Warm-up'],
]

/**
 * One weekend's practice rows, split by session and in weekend order; a
 * session with no rows is left out. Given the layout's length, each sheet's
 * rows carry their distance behind that session's fastest lap (AF-131).
 */
export const practiceBySession = (rows, km = null) =>
  PRACTICE_SESSIONS.map(([session, title]) => ({
    session,
    title,
    rows: withDistance(
      rows.filter((r) => r.session === session),
      km,
    ),
  })).filter((s) => s.rows.length > 0)

/*
 * PD-57: a weekend's session sheets sit behind one disclosure below the
 * result, because a reader who came for the classification had three of them
 * (about 3,000 px in 2025) between qualifying and the pit stops. Closed, not
 * gone: the tables are in the page, and in the static HTML, either way. The
 * summary names the sheets inside, since a pre-qualifying or a warm-up is not
 * what "practice" alone promises. Race.jsx and scripts/prerender.js print
 * these words, so the two halves label the same disclosure the same way.
 */
export const PRACTICE_SUMMARY = 'Practice sessions'

/**
 * The headings of a race page's sections that are not named elsewhere here,
 * for Race.jsx, prerender.js and the page's *On this page* strip
 * (lib/wayfinding.js's raceSections), which names each section as its
 * heading does.
 */
export const CLASSIFICATION_HEADING = 'Classification'
export const QUALIFYING_HEADING = 'Qualifying'
export const SPRINT_HEADING = 'Sprint'
export const SPRINT_QUALIFYING_HEADING = 'Sprint qualifying'
export const TIMETABLE_HEADING = 'Timetable'
export const practiceSummaryCount = (practice) => practice.map((s) => s.title).join(' · ')

/** The mark a practice-only driver carries on a session sheet, and what it means. */
export const PRACTICE_ONLY_MARK = '†'
export const PRACTICE_ONLY_NOTE = `${PRACTICE_ONLY_MARK} Drove in practice and never started a Grand Prix.`

/* The driver cell of a session sheet: the name, and the mark where the driver
   never started a race. The static page prints this text and the app renders
   the same mark, so the two halves say the same thing. */
const sessionDriver = {
  key: 'driver',
  rowHeader: true,
  label: 'Driver',
  text: (name, row) => text(name ?? row.driver_id) + (row.practice_only === 1 ? ` ${PRACTICE_ONLY_MARK}` : ''),
  cellClass: WRAPS,
}

export const practiceColumns = (rows) => [
  { key: 'position_text', label: 'Pos', align: 'num', glossary: 'results' },
  sessionDriver,
  { key: 'constructor', label: 'Constructor', cellClass: WRAPS },
  { key: 'driver_number', label: 'No.', align: 'num' },
  { key: 'time', label: 'Best lap', align: 'num' },
  { key: 'gap', label: 'Gap', align: 'num' },
  ...distanceColumns(rows),
  { key: 'interval', label: 'Interval', align: 'num' },
  { key: 'laps', label: 'Laps', align: 'num' },
]

export const practiceFooter = (rows) =>
  [
    'Each driver’s best lap of the session and the laps they ran, as the session’s classification gives them.',
    rows.some((r) => r.practice_only === 1) ? PRACTICE_ONLY_NOTE : '',
  ]
    .filter(Boolean)
    .join(' ')

const SQ_LABELS = { q1: 'SQ1', q2: 'SQ2', q3: 'SQ3' }

export const sprintQualifyingColumns = (rows) =>
  qualifyingColumns(rows).map((column) =>
    // Object.hasOwn, not a lookup: every object answers `constructor`, which
    // is also this table's column key.
    // The session sheet's driver cell, for its † mark.
    column.key === 'driver'
      ? sessionDriver
      : Object.hasOwn(SQ_LABELS, column.key)
        ? { ...column, label: SQ_LABELS[column.key] }
        : column,
  )

export const sprintQualifyingFooter = (rows) =>
  [SPRINT_QUALIFYING_FOOTER, rows.some((r) => r.practice_only === 1) ? PRACTICE_ONLY_NOTE : ''].filter(Boolean).join(' ')

export const SPRINT_QUALIFYING_FOOTER =
  'The session that sets the sprint grid: the sprint shootout in 2023, sprint qualifying since, with the best lap of each of its three parts.'

export const SPRINT_COLUMNS = [
  rail,
  { key: 'position_text', label: 'Pos', align: 'num', glossary: 'results' },
  { key: 'driver', rowHeader: true, label: 'Driver', text: (name, row) => text(name ?? row.driver_id), cellClass: WRAPS },
  { key: 'constructor', label: 'Constructor', cellClass: WRAPS },
  { key: 'grid', label: 'Grid', align: 'num' },
  { key: 'laps_completed', label: 'Laps', align: 'num' },
  { key: 'status', label: 'Out', text: outcome, cellClass: WRAPS },
  { key: 'gap', label: 'Gap', align: 'num' },
  { key: 'points', label: 'Points', align: 'num', text: points },
]

export const SPRINT_FOOTER =
  'A sprint is a separate, shorter race held on the grand prix weekend, with its own grid and its own points — and those points count towards the championship. The grid column is the sprint grid, not the grand prix one.'

/*
 * Grid to flag (PD-30): the figure charts/gridFlag.js lays out, under the
 * classification, with its words and its table here so both renderers print
 * the same ones. The table is the figure's numbers - the cars it draws, in
 * the order it ends them - and not a second classification: an entry with
 * no line is not in it, and the note says how many.
 */
export const GRID_FLAG_HEADING = 'Grid to flag'

export const GRID_FLAG_COLUMNS = [
  { key: 'driver', rowHeader: true, label: 'Driver', text: driverName },
  { key: 'grid_text', label: 'Grid', align: 'num', text: (value, row) => text(value ?? row.grid) },
  { key: 'position_text', label: 'Result', align: 'num', text: position, glossary: 'results' },
  { key: 'laps_completed', label: 'Laps', align: 'num' },
]

/**
 * What the lines mean and what they cannot, and - only where the page has
 * one - a car out and a shared car: 48 words at the longest, under the 50
 * the figure grammar allows (VD-80). The sentence on what the record holds
 * is the one that must never be lost: the database holds no position
 * between the start and the end, so a crossing is not an overtake at that
 * lap.
 */
export const gridFlagNote = (rows) =>
  [
    'Lines run from grid slot to result, ending at the last lap completed.',
    rows.some((r) => r.out) ? 'A dashed line ending in a cross is a driver not classified.' : '',
    'Nothing between is recorded, so a crossing is not an overtake at that lap.',
    rows.some((r) => r.entry.shared_drive === 1) ? 'Drivers who shared a car have a line each.' : '',
  ]
    .filter(Boolean)
    .join(' ')

/**
 * The entries the classification holds and the figure cannot draw, said
 * under the figure's table, which is short of them by the same count: it is
 * a fact about the table, and a note that carried it as well ran to 59
 * words.
 */
export const gridFlagUndrawn = (undrawn) =>
  undrawn.length
    ? `${number(undrawn.length)} ${undrawn.length === 1 ? 'entry' : 'entries'} with no recorded grid slot or lap count ${
        undrawn.length === 1 ? 'is' : 'are'
      } in the classification and not drawn.`
    : undefined

/**
 * The figure's name for a screen reader, which hears the table and the note
 * with it, and every move the drawing picks out, since a phone may have no
 * room to label one on its line (VD-113).
 */
export const gridFlagLabel = (rows, moves = []) => {
  const out = rows.filter((r) => r.out).length
  const picked = moves.length ? ` Drawn in full ink: ${moves.map((m) => m.said).join('; ')}.` : ''
  return `Grid to flag: ${rows.length} drivers from their grid slots to the result, ${rows.length - out} classified and ${out} not.${picked}`
}

/** How many moves Grid to flag picks out at most: the annotation pattern's one to three (VD-113). */
export const GRID_FLAG_MOVES = 3

/**
 * The race's biggest moves, grid slot to result (VD-113, to the approved
 * mockup P04): each classified car's grid number minus its finishing
 * place, largest first whichever way, a gain before a loss of the same
 * size, at most GRID_FLAG_MOVES of them. A car that did not move is none.
 * A tie at the cut is left out whole rather than settled by the order of
 * the rows, so where four cars climbed eleven places none of them is
 * picked: the figure picks out no more than three, and no one of four.
 *
 * A move needs both numbers. A car not classified has no place to end on,
 * a pit-lane start no grid number (`grid` is NULL, `grid_text` PL), and a
 * shared drive's result is its car's, not the slot its driver started
 * from, so none of them is a move.
 */
export function gridFlagMoves(rows) {
  const moves = rows
    .filter((r) => !r.out && !missing(r.entry.grid) && !missing(r.entry.finish_position) && r.entry.shared_drive !== 1)
    .map((r) => ({ entry: r.entry, moved: r.entry.grid - r.entry.finish_position }))
    .filter((m) => m.moved !== 0)
    .sort((a, b) => Math.abs(b.moved) - Math.abs(a.moved) || b.moved - a.moved)
  let k = Math.min(GRID_FLAG_MOVES, moves.length)
  while (k > 0 && k < moves.length && Math.abs(moves[k].moved) === Math.abs(moves[k - 1].moved)) k -= 1
  return moves.slice(0, k)
}

/**
 * What Grid to flag says over itself and on its lines (VD-113; the
 * annotation pattern, docs/design-system.md section 3, *Figure*). `moves`
 * are gridFlagMoves()', each given the words drawn on its line: `long`,
 * the surname and both places (*Hamilton: 20th to 9th*), and `short`, the
 * three-letter code the chart's phone labels already use (*HAM 20th →
 * 9th*), with `said`, the screen reader's. The finding is the biggest
 * climb among them - the drivers tied at it, where more than one is - or,
 * where nobody picked climbed, the biggest fall, and its line's label
 * carries the count as well. Places are ordinals in digits throughout, as
 * a race's standfirst writes them (lib/format.js's `ordinal`). With no
 * move there is no finding and no kicker, and the figure is as it was.
 */
export function gridFlagStory(rows, undrawn = []) {
  const picked = gridFlagMoves(rows)
  if (!picked.length) return { finding: null, kicker: null, moves: [] }
  // Surnames are worked out over every driver drawn, not the picked alone,
  // so a surname two of them share (Michael and Ralf Schumacher) keeps both
  // full names, as shortNames() keeps them, rather than naming neither line.
  const full = (entry) => text(entry.driver ?? entry.driver_id)
  const field = [...new Set(rows.map((r) => full(r.entry)))]
  const short = new Map(shortNames(field).map((name, i) => [field[i], name]))
  // A two-word name whose family name comes first - Zhou Guanyu, ZHO - is
  // named by the word its code spells, where the last word's is not
  // (shortNames() takes the last).
  const surnames = picked.map((m) => {
    const name = short.get(full(m.entry))
    const code = m.entry.abbreviation
    const words = full(m.entry).split(/\s+/)
    return code && words.length === 2 && words[0].slice(0, 3).toUpperCase() === code && name.slice(0, 3).toUpperCase() !== code ? words[0] : name
  })
  const gains = picked.filter((m) => m.moved > 0)
  const losses = picked.filter((m) => m.moved < 0)
  const pool = gains.length ? gains : losses
  const top = pool.filter((m) => m.moved === pool[0].moved)
  const places = (m) => `${ordinal(m.entry.grid)} to ${ordinal(m.entry.finish_position)}`
  const by = (m) => `${m.moved > 0 ? 'up' : 'down'} ${inWords(Math.abs(m.moved))}`
  const moves = picked.map((m, i) => {
    const counted = top.includes(m) ? `, ${by(m)}` : ''
    const code = m.entry.abbreviation
    return {
      entry: m.entry,
      moved: m.moved,
      // The finding's own, whose label is placed before the others'.
      lead: top.includes(m),
      long: `${surnames[i]}: ${places(m)}${counted}`,
      short: code ? `${code} ${ordinal(m.entry.grid)} → ${ordinal(m.entry.finish_position)}` : null,
      said: `${surnames[i]}, ${places(m)}, ${by(m)}`,
    }
  })
  const lead = top[0]
  const named = listed(top.map((m) => surnames[picked.indexOf(m)]))
  let finding
  if (top.length > 1) finding = `${named} each ${lead.moved > 0 ? 'climbed' : 'fell'} ${inWords(Math.abs(lead.moved))} places`
  else if (lead.moved < 0) finding = `${named} fell from ${places(lead)}`
  else if (lead.entry.finish_position === 1) finding = `${named} came from ${ordinal(lead.entry.grid)} to win`
  else finding = `${named} came from ${ordinal(lead.entry.grid)} to finish ${ordinal(lead.entry.finish_position)}`
  const kinds = [gains.length ? (gains.length > 1 || losses.length ? 'gains' : 'gain') : null, losses.length ? (losses.length > 1 || gains.length ? 'losses' : 'loss') : null]
  const kicker = [
    undrawn.length ? 'Grid slot to result' : 'Each starter, grid slot to result',
    rows.some((r) => r.entry.finish_position === 1) ? 'the winner in red' : null,
    `the biggest ${kinds.filter(Boolean).join(' and ')} drawn in full ink`,
  ]
    .filter(Boolean)
    .join(' · ')
  return { finding, kicker, moves }
}

/*
 * Pit stops (PD-56): the stint figure charts/stints.js lays out, the pit
 * order between neighbours under it, and the words, tables and empty states
 * of both, here so the two renderers print the same ones.
 *
 * It replaced a table of stops - lap, driver, stop number and two duration
 * columns that were then empty on every row. The figure's table carries
 * every lap that table did, driver by driver, and each stop's pit-lane
 * time (AF-140) beside it, which a tick's tooltip prints too (AF-141), so
 * the note says the ticks mark the lap and sends a reader to the table for
 * the time. The pit wave above the bars (AF-134) counts the same stops lap
 * by lap, and the note holds it to the same: the lap, and no reason for a
 * stop.
 */
export const PITS_HEADING = 'Pit stops'

export const STINT_COLUMNS = [
  { key: 'driver', rowHeader: true, label: 'Driver', text: driverName },
  { key: 'position_text', label: 'Result', align: 'num', text: position, glossary: 'results' },
  { key: 'laps_completed', label: 'Laps', align: 'num' },
  { key: 'stops', label: 'Stops recorded', align: 'num' },
  // A driver with no stop recorded is not always a driver who did not stop:
  // F1DB's record has gaps (/races/1995/7 holds stops for 5 of its 16
  // finishers), so the cell says what the record holds and no more.
  { key: 'stop_laps', label: 'Stopped on lap', text: (value, row) => (row.stops === 0 ? 'None recorded' : text(value)) },
  // One time per lap beside it, in that order, an em dash for a stop with
  // none recorded, and the cell's own em dash for a driver with no stop.
  { key: 'stop_times', label: 'Pit-lane time (s)' },
]

/**
 * What the bars mean and what they cannot, and - only where the page has
 * one - a gap in the record, a car out and a stop on the lap a driver went
 * out on: 49 words at the longest, under the 50 the figure grammar allows
 * (VD-80). The sentence on what the ticks and the pit wave show is the one
 * that must never be lost: the lap of each stop, and not its cause, a tyre
 * or a lap time, with a stop's length left to the table, so nothing here is
 * read as measuring what a stop gained or as saying why the field came in
 * together (AF-134, AF-141).
 */
export const stintsNote = (rows, late) =>
  [
    'Bars run in finishing order, ticked at each stop.',
    rows.some((r) => r.stops.length === 0) ? 'An unticked bar may hide a stop: F1DB’s record has gaps.' : '',
    rows.some((r) => r.out) ? 'A cross is a driver not classified.' : '',
    late.length ? `${number(late.length)} ${late.length === 1 ? 'driver' : 'drivers'} stopped on their final lap.` : '',
    'Ticks and strip mark the lap, not cause, tyres or gain; the table gives times.',
  ]
    .filter(Boolean)
    .join(' ')

/**
 * Under the figure's table: what its pit-lane time measures, which one
 * definition covers in every season (F1DB's "total time of the pit stop",
 * AF-140), and the drivers in the table and not in the drawing, as
 * gridFlagUndrawn() says them.
 */
export const stintsFooter = (unbarred) =>
  [
    'A pit-lane time is all of a stop’s time in the pit lane, any wait or repair there included.',
    unbarred.length
      ? `${number(unbarred.length)} ${unbarred.length === 1 ? 'driver' : 'drivers'} with stops recorded and no lap count ${
          unbarred.length === 1 ? 'is' : 'are'
        } in the table and not drawn.`
      : '',
  ]
    .filter(Boolean)
    .join(' ')

/**
 * The figure's name for a screen reader, which hears the table and the note
 * with it: the bars, then the pit wave's tallest column (charts/stints.js's
 * pitWave), every lap of a tie named, which the drawing gives only as a
 * height. The wave counts every stop recorded, a car with no lap count
 * included, where the bars' ticks do not, so it gives its own total.
 */
export const stintsLabel = (rows, wave) => {
  const stops = rows.reduce((sum, r) => sum + r.stops.length, 0)
  const bars = `Pit stops: ${rows.length} drivers’ races in finishing order, split at ${number(stops)} recorded ${stops === 1 ? 'stop' : 'stops'}.`
  if (!wave?.most) return bars
  const laps = wave.busiest
  const where = laps.length === 1 ? `lap ${laps[0]}` : `laps ${laps.slice(0, -1).join(', ')} and ${laps[laps.length - 1]}`
  return `${bars} Of ${number(wave.stops)} recorded in all, the most on one lap: ${number(wave.most)}, on ${where}.`
}

/**
 * Where a race run has no figure, the section says why rather than
 * vanishing. `span` is PITS_FROM's row. Before the first season any stop is
 * recorded, that no source here holds them. After the last round holding a
 * stop, that they have not arrived yet (SD-40): F1DB adds a race's stops
 * after its classification, so the newest round is the one that reads as
 * empty, and "records no pit stop" said of it what is true only of a race
 * like Spa 2021, which later rounds' stops show was genuinely without one.
 * That needs no clock, so both renderers say the same at any date. Between
 * the two, that this race has none recorded.
 */
export const stintsEmpty = (race, span) => {
  if (span?.year && race.year < span.year) {
    return `Pit stops are recorded from ${span.year}. F1DB, the source of every stop here, holds none before then, so this race has no stints to draw.`
  }
  const after =
    span?.latest_year != null &&
    (race.year > span.latest_year || (race.year === span.latest_year && race.round > span.latest_round))
  return after
    ? 'No pit stop is recorded for this race yet. F1DB adds a race’s stops after its classification, and this site checks F1DB every morning.'
    : 'F1DB records no pit stop for this race, so there are no stints to draw.'
}

/* Who stopped first between neighbours: charts/stints.js's pitPairs. */
export const PIT_ORDER_HEADING = 'Who stopped first, between neighbours'

const pairName = (entry) => text(entry.driver ?? entry.driver_id)
const both = (pair, read) => `${read(pair.ahead)} · ${read(pair.behind)}`

export const PIT_ORDER_COLUMNS = [
  { key: 'pair', rowHeader: true, label: 'Drivers, in grid order', text: (_, row) => both(row, pairName) },
  { key: 'grid', label: 'Grid', align: 'num', text: (_, row) => both(row, (e) => text(e.grid)) },
  { key: 'result', label: 'Result', align: 'num', text: (_, row) => both(row, (e) => result(e)) },
  {
    key: 'laps',
    label: 'First recorded stop, lap',
    align: 'num',
    text: (_, row) => `${text(row.firstAhead)} · ${text(row.firstBehind)}`,
  },
  { key: 'first', label: 'Stopped first', text: (_, row) => (row.first ? pairName(row.first) : 'Same lap') },
  { key: 'swapped', label: 'Grid to flag', text: (_, row) => (row.swapped ? 'Swapped places' : 'Kept their order') },
]

export const PIT_ORDER_NOTE =
  'Pairs of classified drivers who started or finished next to each other, each with a stop recorded; the two names in a row are in grid order. Both are read from the stops F1DB records, which has gaps. It is the order things happened in and no more: with no lap times, the record cannot say whether stopping first won or lost a place.'

/**
 * What happened, in one sentence, counted from the race records rather than
 * read off a stored column - so it is current by construction and cannot go
 * stale the way a written sentence can.
 *
 *     Juan Manuel Fangio and Luigi Fagioli shared the win for Alfa Romeo at
 *     Reims-Gueux.
 *     Max Verstappen won for Red Bull from pole at Bahrain International
 *     Circuit.
 *
 * Where one driver won, the sentence says where they started (CD-39): "from
 * pole" for the driver the season record credits with pole who also started
 * first, "from the front of the grid" for a winner who started first without
 * the credit (2022 Brazil, where the sprint set the grid), and "from 4th on
 * the grid" otherwise - the slot, which a pit-lane start or a blank does not
 * have, so either leaves the clause out. A shared win has two drivers and
 * one slot, and says nothing of it.
 *
 * `winners` is every entry classified first, which is two of them on the
 * three races a pair shared a car; both are credited, as the classification
 * below credits both. The car is the constructor, falling back to the
 * entrant where no constructor is resolved - the rule the classification's
 * own Constructor column applies, and the reason the eleven Indianapolis
 * 500s in the championship read "Kurtis Kraft-Offenhauser" rather than
 * nothing.
 *
 * A scheduled round has no classification to describe, so it says where
 * instead, and that it has not been run; its date is the eyebrow's. The
 * no-winner sentence holds for no race today - every one of the 1,163 run
 * rounds classifies someone first - and is here because a round whose
 * classification has not been loaded yet is a state this site passes through
 * every time a season runs.
 */
export const raceSentence = (race, winners, stage = 'awaited') => {
  const where = race.circuit ? ` at ${race.circuit}` : ''
  if (race.status === 'scheduled') {
    // "not yet run" is true of a round still to come and false of one that
    // ran on Sunday and has not been harvested yet, which is the state AF-01
    // measured at twenty-three hours. `stage` is raceStage() in
    // queries/sessions.js, read from the clock by whichever renderer has one;
    // where nobody passes it the sentence is what the record says, unchanged.
    //
    // No date (CD-39): the eyebrow directly above carries the race day in a
    // <time>, in the reader's own format, and the Status tile the weekend.
    // A third copy here was the one date on the page neither renderer could
    // localise, since a lede is plain text in both.
    const held = stage === 'awaited' ? 'not yet run' : 'no result is recorded yet'
    return `Scheduled${where}; ${held}.`
  }
  if (!winners.length) return 'No winner is recorded for this round.'
  const first = winners[0]
  const car = carName(first)
  const forWhom = car ? ` for ${car}` : ''
  const who = winners.map((w) => w.driver ?? w.driver_id).join(' and ')
  return winners.length > 1
    ? `${who} shared the win${forWhom}${where}.`
    : `${who} won${forWhom}${startedFrom(first)}${where}.`
}

/** " from pole", " from 4th on the grid", or nothing: raceSentence() above says which. */
const startedFrom = (entry) => {
  const grid = entry?.grid
  if (missing(grid) || typeof grid !== 'number') return ''
  // grid_text is the slot as the source states it, and differs from `grid`
  // only where the start was not a numbered slot.
  if (!missing(entry.grid_text) && String(entry.grid_text) !== String(grid)) return ''
  if (grid === 1) return entry.pole === 1 ? ' from pole' : ' from the front of the grid'
  return ` from ${ordinal(grid)} on the grid`
}

/**
 * Where a podium step's driver started (VD-108), by startedFrom()'s rule for
 * a numbered slot - "from pole" for the driver the season record credits
 * with pole who also started first, "from the front of the grid" for one who
 * started first without it, "from 21st" otherwise - and, since a step says
 * it of every driver it stands rather than of a winner alone, the two starts
 * that are not a slot in words: "from the pit lane" (grid_text 'PL'), and
 * "grid not recorded" where nobody recorded one. A slot the source states
 * otherwise than `grid` says nothing, as startedFrom() does.
 */
export const podiumStart = (entry) => {
  const grid = entry?.grid
  if (missing(grid) || typeof grid !== 'number') return entry?.grid_text === 'PL' ? 'from the pit lane' : 'grid not recorded'
  if (!missing(entry.grid_text) && String(entry.grid_text) !== String(grid)) return null
  if (grid === 1) return entry.pole === 1 ? 'from pole' : 'from the front of the grid'
  return `from ${ordinal(grid)}`
}

/**
 * The numbered slot a podium step counts its places made or lost from
 * (VD-108): `grid` where podiumStart() reads it as a slot, null where the
 * start is not a number - the pit lane, nobody's record - or the source
 * states the slot otherwise.
 */
export const podiumSlot = (entry) =>
  typeof entry?.grid === 'number' && (missing(entry.grid_text) || String(entry.grid_text) === String(entry.grid))
    ? entry.grid
    : null

/** The eyebrow over a race page's podium, where its tiles stood (VD-108). */
export const RACE_PODIUM_HEADING = 'The podium · and where each started'

/**
 * A race page's podium (VD-108): lib/podium.js's steps for this race's
 * ENTRIES rows, each with where its driver started, or null where podium()
 * declines - a place two entries share, or none holds, as a round not yet
 * run holds none. The team is carName()'s, the rule the standfirst and the
 * classification's Constructor column apply, so an Indianapolis 500's
 * winner stands with the car the sentence above it names; its colour is the
 * constructor's for the race's season, as the classification's mark is.
 */
export const racePodium = (race, entries) =>
  race.status === 'scheduled'
    ? null
    : podium(
        (entries ?? []).map((e) => ({
          position: e.finish_position,
          driver: e.driver,
          driver_id: e.driver_id,
          constructor: carName(e),
          constructor_id: e.constructor_id,
          constructor_country: e.constructor_country,
          year: race.year,
          start: podiumStart(e),
          grid: podiumSlot(e),
          time: e.time,
          gap: e.gap,
        })),
      )

/** "A", "A and B", "A, B and C". */
const listed = (names) =>
  names.length < 2 ? (names[0] ?? '') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`

/**
 * What the race meant beyond who won, as sentences both renderers print
 * after raceSentence() (CD-39, CD-61): how much of the field was
 * classified, the firsts, the wins record, and the drivers' title. Each one
 * is counted from the race records by `history` - RACE_HISTORY's rows - and
 * `title`, titleSettled() in queries/season.js; none is typed, and a fact
 * the records cannot establish leaves its sentence out rather than hedging.
 * With neither, the result is empty and the lede is raceSentence() alone,
 * which is what a round not yet run, or one whose result has not been
 * loaded, gets.
 *
 *   - **The field.** "Every starter was classified." or "8 of the starters
 *     were not classified." Neither the field's size nor the classified
 *     count: on most races every entry started, so the first is the Entries
 *     tile's own figure, the tile beside the lede shows the second, and a
 *     lede carries no count a tile beside it also shows (design system
 *     section 5). Only where RACE_HISTORY finds each starter a car of its
 *     own, since its counts are of drivers.
 *   - **Firsts.** The first win for the winner or for the winning car's
 *     constructor, and the first podium for anyone else in the first three,
 *     counted over every earlier round. A first is a first in this
 *     database's championship races, which is the only record it holds, and
 *     says so - "the first championship race win" - since Fangio had won
 *     Grands Prix before Monaco 1950, and "race" rather than "Grand Prix"
 *     since the eleven Indianapolis 500s were championship races and not
 *     Grands Prix; the very first round, which has nothing before it,
 *     claims none.
 *   - **The wins record.** Where one driver won and the win took their count
 *     past, or level with, the most any driver held before the round: "set
 *     a new record" or "equalled the record", of championship Grand Prix
 *     wins for the same reason. From a second win, since a first is said as
 *     a first.
 *   - **The title.** Where titleSettled() finds this the round after which
 *     no other driver could reach the leader's total, and before which one
 *     could.
 */
export const raceAftermath = (history, title) => {
  const rows = history ?? []
  const sentences = []
  const field = rows[0]
  if (field && field.one_car_each === 1 && !missing(field.starters) && field.starters > 0 && !missing(field.classified)) {
    const out = field.starters - field.classified
    sentences.push(
      out === 0
        ? 'Every starter was classified.'
        : `${number(out)} of the starters ${out === 1 ? 'was' : 'were'} not classified.`,
    )
  }
  const name = (row) => row.driver ?? row.driver_id
  const winners = rows.filter((row) => row.finish_position === 1)
  if (rows.length && rows[0].rounds_before > 0) {
    const firstWin = winners.filter((row) => row.wins_before === 0).map(name)
    const team = winners[0]
    if (team && !missing(team.constructor_id) && team.team_wins_before === 0 && !missing(team.constructor)) {
      firstWin.push(team.constructor)
    }
    const firstPodium = rows.filter((row) => row.finish_position > 1 && row.podiums_before === 0).map(name)
    const clauses = [
      firstWin.length ? `the first championship race win for ${firstWin.join(' and for ')}` : null,
      firstPodium.length ? `the first championship podium for ${listed(firstPodium)}` : null,
    ].filter(Boolean)
    if (clauses.length) sentences.push(`It was ${clauses.join(', and ')}.`)
  }
  // A second win or later always has a record before it; a NULL there is
  // a count that did not come back, and claims nothing.
  if (winners.length === 1 && !missing(winners[0].record_before)) {
    const won = winners[0].wins_before + 1
    const record = winners[0].record_before
    if (won >= 2 && won > record) {
      sentences.push(`With this win, ${name(winners[0])} set a new record of ${number(won)} championship Grand Prix wins.`)
    } else if (won >= 2 && won === record) {
      sentences.push(`With this win, ${name(winners[0])} equalled the record of ${number(won)} championship Grand Prix wins.`)
    }
  }
  if (title) {
    sentences.push(`This round settled the drivers' title for ${title.champion}.`)
    if (title.ledBefore) sentences.push(`${title.ledBefore} had led the championship going into it.`)
  }
  return sentences.join(' ')
}

/**
 * The opening of a race's page, in both renderers (CD-03): raceSentence()
 * above, then raceAftermath() where `facts` is passed - `{ history, title }`,
 * the rows of RACE_HISTORY and titleSettled()'s answer (CD-39, CD-61) - then
 * the note where a person wrote one.
 *
 * The pages used to open straight onto the strip of tiles with nothing to say
 * what the reader was looking at, while scripts/prerender.js had already
 * composed a serviceable sentence for the meta description and kept it off
 * the page. raceSentence() is that sentence, written once and read by both,
 * so the description and the standfirst cannot come to disagree.
 *
 * The note follows the sentence rather than replacing it (SD-39). A race's
 * note explains its venue or its status - "hosted at Sepang", "subject to
 * homologation" - and says nothing of the result, so as the override it made
 * /races/2026/16, a round two days old, the one race page that never said
 * who won. lede() in queries/driver.js keeps its note as the override, and
 * can: a driver's note is a career written by hand, not an aside about one
 * of its facts.
 *
 * The note is held to the same figure rule as a driver's (AF-63):
 * tools/lede_figures.py's pattern, checked in verify.py's CALENDAR section,
 * fails the build on a race note that states a figure the page derives.
 */
export const raceLede = (race, winners, stage = 'awaited', facts = null) => {
  const sentence = raceSentence(race, winners, stage)
  // A round with no classification held says nothing beyond its sentence,
  // whatever rows were passed: the sentence is all that is established.
  const aftermath = race.status === 'scheduled' || !winners.length ? '' : raceAftermath(facts?.history, facts?.title)
  return [sentence, aftermath, raceNote(race)].filter(Boolean).join(' ')
}

/**
 * The block a scheduled round carries where its classification would be, in
 * both renderers (AF-01).
 *
 * The two halves each wrote their own sentence for this and had already come
 * to word it differently; one function is what stops them drifting further,
 * the rule SHARED_DRIVE_NOTE above is here for.
 *
 * `stage` is raceStage() in queries/sessions.js. Only the headline changes
 * with it: what the reader does next — wait for the classification — is the
 * same in all three states, and the body says so once.
 *
 * `late` is lib/refresh.js's lateDays() for the round, or null (SD-37). A
 * late result is the one state where waiting is not the whole answer - the
 * reader is owed whether anything is wrong - so it replaces the body too,
 * with the words /changes uses.
 */
export const scheduledNote = (race, stage = 'awaited', late = null) => {
  if (late !== null) {
    return {
      head: 'This race’s result is late.',
      body: `It was run on ${raceDay(race)}. ${LATE_NOTE}`,
    }
  }
  if (stage === 'awaited') {
    return {
      head: 'This race has not been run.',
      body: `It is on the ${race.year} calendar and carries no result yet.`,
    }
  }
  return {
    head: stage === 'running' ? 'This race is under way.' : 'This race has been run; the result is not here yet.',
    body:
      stage === 'running'
        ? 'Its scheduled start has passed; the classification appears here once the result has been recorded.'
        : 'The classification appears here once the result has been recorded.',
  }
}

/**
 * The note a person wrote on this round, or '' where nobody did.
 *
 * A blank note is not a note: `note` has no NOT NULL or length constraint, so
 * an empty string would otherwise leave a trailing space on the lede.
 */
const raceNote = (race) => (race.note == null ? '' : String(race.note).trim())

/**
 * The race's tiles, as both renderers draw them (VD-49).
 *
 * `entries` are the ENTRIES rows in the order the query returns them, and
 * `qualifying` QUALIFYING's: the pole-sitters and fastest-lap setters are
 * listed in that order, so a static page handed the classification order
 * instead would name a shared fastest lap in another order than the app.
 *
 * "Pole" is the driver the season record credits with pole position. Two
 * neighbouring facts are held separately and shown only where they name
 * someone else: the fastest qualifier (thirteen races, where a penalty or a
 * sprint-set grid moved the quickest driver back) and the car that actually
 * started from grid 1 (one race, 2022 Brazil, where the sprint winner
 * started first and pole stayed with the fastest qualifier). The database
 * records that they differ, not why, so neither tile states a cause.
 *
 * A round not yet run has a Status tile where the result would be, and no
 * Entries tile while no entry is held (PD-47, UR-20): "0" on this site is a
 * positive claim that nobody entered.
 *
 * The Winner tile is the podium's where a race page draws one (VD-108): the
 * winner's slab names the driver and their car, so the strip leaves the tile
 * out, and raceAlso() puts the rest on the line under the slabs. A race whose podium is declined - a shared drive, a dead
 * heat, a place nobody holds - keeps it, so the strip still names who won.
 *
 * A round run with nobody on record against a name tile - no entry credited
 * with the 2021 Belgian Grand Prix's fastest lap - draws that tile's em dash
 * (VD-88), which is what an empty `linked()` value is to both renderers.
 */
/**
 * The line under a race page's podium (VD-108): the strip's tiles but the
 * Winner, which raceStrip() leaves out where the podium is drawn, each as
 * its label, its value and its note - all but the circuit's place, which its
 * own page carries - so the podium takes the tiles' row and nothing the
 * strip said is lost.
 */
export const raceAlso = (race, entries, qualifying) =>
  raceStrip(race, entries, qualifying).map((item) => (item.label === 'Circuit' ? { ...item, note: undefined } : item))

export const raceStrip = (race, entries, qualifying) => {
  const scheduled = race.status === 'scheduled'
  const winners = inClassificationOrder(entries).filter((e) => e.finish_position === 1)
  const poles = entries.filter((e) => e.pole === 1)
  const quickest = qualifying.find((q) => q.position === 1)
  const outqualified = quickest && poles.length === 1 && quickest.driver_id !== poles[0].driver_id ? quickest : null
  const front = entries.filter((e) => e.grid === 1)
  const startedFirst =
    front.length === 1 && poles.length === 1 && front[0].driver_id !== poles[0].driver_id ? front[0] : null
  const fastest = entries.filter((e) => e.fastest_lap === 1)
  const finishers = entries.filter((e) => !missing(e.finish_position)).length
  const names = (list) => linked(list.map((e) => ({ label: e.driver ?? e.driver_id, href: `drivers/${e.driver_id}` })))
  return [
    {
      // VD-28: a name is set in the sans face at a reading size by the rule
      // in app.css, not by an inline size on one link.
      label: 'Circuit',
      kind: 'name',
      value: race.circuit_id ? race.circuit : null,
      href: `circuits/${race.circuit_id}`,
      note: [race.locality, race.country].filter(Boolean).join(', ') || undefined,
    },
    scheduled
      ? { label: 'Status', value: 'Scheduled', noteDates: raceDates(race) ? race : undefined }
      : racePodium(race, entries)
      ? null
      : {
          label: 'Winner',
          kind: 'name',
          ...names(winners),
          // The car by the classification's own rule, so the tile, the
          // standfirst above it and the table below it name the same one on
          // the eleven Indianapolis 500s (AF-64).
          note: carName(winners[0]) ?? undefined,
        },
    scheduled ? null : { label: 'Pole', kind: 'name', ...names(poles) },
    scheduled || !startedFirst
      ? null
      : {
          label: 'Started first',
          kind: 'name',
          value: startedFirst.driver ?? startedFirst.driver_id,
          href: `drivers/${startedFirst.driver_id}`,
          note: `the pole-sitter started ${poles[0].grid_text ?? '—'}`,
        },
    scheduled || !outqualified
      ? null
      : {
          label: 'Fastest qualifier',
          kind: 'name',
          value: outqualified.driver ?? outqualified.driver_id,
          href: `drivers/${outqualified.driver_id}`,
          note: `started ${entries.find((e) => e.driver_id === outqualified.driver_id)?.grid_text ?? '—'}${
            race.sprint ? ', the grid set by the sprint' : ''
          }`,
        },
    scheduled ? null : { label: 'Fastest lap', kind: 'name', ...names(fastest) },
    entries.length === 0
      ? null
      : {
          label: LABELS.entries,
          value: number(entries.length),
          note: scheduled ? undefined : `${finishers} classified`,
        },
  ].filter(Boolean)
}
