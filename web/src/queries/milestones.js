/**
 * Milestones (PD-42): what a race was the nth of, for the people and teams
 * in it - "10th win for Andrea Kimi Antonelli", "144th win for Mercedes",
 * "450th entry for Fernando Alonso" - as listed on a race's page and beside
 * home's last race, read by Race.jsx and Home.jsx and by
 * scripts/prerender.js, so both halves list the same lines.
 *
 * EACH COUNT IS THE ONE THE LINKED PAGE KEEPS, as it stood after this race:
 *
 *   - a driver's wins, poles and entries as queries/driver.js's DERIVED
 *     counts them: a row classified first, a row credited with pole, a row;
 *     a shared drive's win is credited to each of its drivers;
 *   - a constructor's wins as queries/constructor.js's DERIVED counts them:
 *     the distinct races its cars were classified first in, so a shared
 *     drive counts once;
 *   - a constructor's poles as the same DERIVED counts them: its rows
 *     credited with pole.
 *
 * "After this race" is every round up to and including this one in the
 * championship's order, season then round, so a later result never moves a
 * milestone. A win and a pole are listed whatever their number, since each
 * is the reason a reader opens the race; a driver's entry is listed at each
 * 50th, the round numbers a reader would call a milestone, and otherwise
 * not at all, or a race page would list twenty drivers' entry counts. An
 * entry with no constructor - the eleven Indianapolis 500s - credits its
 * driver alone.
 *
 * NO CONSTRUCTOR'S NTH RACE. The races a constructor's page counts are every
 * race a car under its name was entered in, and that is not the count a
 * team celebrates: by it Ferrari's 1,000th race is the
 * 2020 Belgian Grand Prix, two rounds before the Tuscan Grand Prix that
 * Ferrari marked as its 1,000th. A milestone two weekends from the one
 * everybody remembers is the wrong figure on the surface built to be
 * shared, so the line is not drawn until the database holds a works-entry
 * count to draw it from.
 *
 * The very first championship round lists nothing, as the race standfirst
 * claims no first there (raceAftermath() in queries/race.js): every count
 * is 1 and says only that the database starts on that day.
 *
 * WHY WINDOWS AND NOT A COUNT PER LINE. A correlated count per driver and
 * constructor took ten seconds over the 1,196 races the static half writes;
 * running totals over the whole table take a tenth of one, and give the
 * same rows for every race (checked race by race when this was written).
 * The app asks for one race, `race` below, and narrows the running totals
 * to the people and teams in it first, which is all a total for that race
 * reads.
 */
import { number, ordinal } from '../lib/format.js'

/** A driver's entries are a milestone at every this many. */
const ENTRY_STEP = 50

/**
 * The milestones' SQL. `race` is an SQL expression for one race's id, which
 * also narrows the running totals to that race's drivers and constructors;
 * null for every race at once, which is how the static half reads them.
 */
const milestonesSql = (race) => {
  const scope = race
    ? `WHERE e.driver_id IN (SELECT driver_id FROM race_entries WHERE race_id = (${race}))
          OR e.constructor_id IN (SELECT constructor_id FROM race_entries WHERE race_id = (${race}))`
    : ''
  return `
  WITH entries AS (
    SELECT e.race_id, e.driver_id, e.constructor_id, r.year, r.round,
           COALESCE(e.finish_position = 1, 0) AS won, e.pole = 1 AS poled
      FROM race_entries e JOIN races r ON r.id = e.race_id
     ${scope}),
  drivers_run AS (
    SELECT race_id, year, round, driver_id AS id, won, poled,
           SUM(won) OVER run AS wins, SUM(poled) OVER run AS poles, COUNT(*) OVER run AS entries
      FROM entries
    WINDOW run AS (PARTITION BY driver_id ORDER BY year, round ROWS UNBOUNDED PRECEDING)),
  cars AS (
    SELECT race_id, year, round, constructor_id AS id, MAX(won) AS won, SUM(poled) AS poled
      FROM entries WHERE constructor_id IS NOT NULL GROUP BY race_id, constructor_id),
  cars_run AS (
    SELECT race_id, year, round, id, won, poled,
           SUM(won) OVER run AS wins, SUM(poled) OVER run AS poles
      FROM cars
    WINDOW run AS (PARTITION BY id ORDER BY year, round ROWS UNBOUNDED PRECEDING)),
  found AS (
              SELECT race_id, year, round, 1 AS rank, 'win' AS kind, 'driver' AS subject, id, wins AS n FROM drivers_run WHERE won = 1
    UNION ALL SELECT race_id, year, round, 2, 'win', 'constructor', id, wins FROM cars_run WHERE won = 1
    UNION ALL SELECT race_id, year, round, 3, 'pole', 'driver', id, poles FROM drivers_run WHERE poled = 1
    UNION ALL SELECT race_id, year, round, 4, 'pole', 'constructor', id, poles FROM cars_run WHERE poled > 0
    UNION ALL SELECT race_id, year, round, 5, 'entry', 'driver', id, entries FROM drivers_run WHERE entries % ${ENTRY_STEP} = 0)
  SELECT m.year, m.round, m.kind, m.subject, m.id, COALESCE(d.full_name, k.name) AS name, m.n
    FROM found m
    LEFT JOIN drivers d      ON m.subject = 'driver' AND d.id = m.id
    LEFT JOIN constructors k ON m.subject = 'constructor' AND k.id = m.id
   WHERE ${race ? `m.race_id = (${race})` : '1'}
     AND EXISTS (SELECT 1 FROM races b WHERE b.year < m.year OR (b.year = m.year AND b.round < m.round))
   ORDER BY m.year, m.round, m.rank, m.n DESC, name, m.id
`
}

/** One race's milestones, by (year, round): Race.jsx's. */
export const RACE_MILESTONES = milestonesSql('SELECT id FROM races WHERE year = ?1 AND round = ?2')

/**
 * The last race run's: Home.jsx's, beside its podium. The race is the one
 * queries/races.js's LATEST names, by the same rule.
 */
export const LATEST_MILESTONES = milestonesSql(
  "SELECT id FROM races WHERE status = 'completed' ORDER BY year DESC, round DESC LIMIT 1",
)

/** Every race's, in one read, for the static half: group with milestonesByRace(). */
export const EVERY_MILESTONE = milestonesSql(null)

/** EVERY_MILESTONE's rows as a map from "year/round" to that race's rows, in order. */
export const milestonesByRace = (rows) => {
  const by = new Map()
  for (const row of rows) {
    const key = `${row.year}/${row.round}`
    if (!by.has(key)) by.set(key, [])
    by.get(key).push(row)
  }
  return by
}

export const MILESTONES_HEADING = 'Milestones'

/** Under the heading, in both renderers: what the counts are over. */
export const MILESTONES_NOTE =
  'Counted over the championship races this database holds, up to and including this one, as the page each one links to counts them.'

const NOUNS = { win: 'win', pole: 'pole', entry: 'entry' }

/** "10th", "1,050th": ordinal() with the thousands grouped as number() groups them. */
const countOrdinal = (n) => `${number(n)}${ordinal(n).slice(String(n).length)}`

/**
 * The lines both renderers draw, one per row, in the query's order: wins,
 * then poles, then the round-number entries. `before` is the words
 * ahead of the name - "10th win for " - and `to` the name's page. A name the
 * register does not hold is printed as its id, and still linked, since the
 * row is the page's.
 */
export const milestones = (rows) =>
  (rows ?? []).map((row) => ({
    key: `${row.kind}-${row.subject}-${row.id}`,
    before: `${countOrdinal(row.n)} ${NOUNS[row.kind]} for `,
    name: row.name ?? row.id,
    to: `/${row.subject === 'driver' ? 'drivers' : 'constructors'}/${row.id}`,
  }))
