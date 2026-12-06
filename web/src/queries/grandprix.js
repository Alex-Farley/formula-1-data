/**
 * One Grand Prix's page: its queries and its three tables' columns, read by
 * GrandPrix.jsx and by scripts/prerender.js (IA-01).
 *
 * The event is the continuing thing - `grands_prix.name` - and each edition
 * keeps the name it was run under, `races.name_used`: the Mexico City and
 * São Paulo Grands Prix are editions of the Mexican and Brazilian, and the
 * editions table says so row by row rather than renaming them.
 *
 * As in queries/grandsprix.js, every figure is counted from the races, and a
 * run race is `status = 'completed'`.
 *
 * See queries/drivers.js for what a column's `text` is.
 */
import { inWords, number, roundResult, span } from '../lib/format.js'
import { LABELS, NOT_YET_RUN } from '../lib/site.js'
import { carName } from './race.js'
import { raceName, raceWinner } from './races.js'

/** The stored row, with the figures the page shows counted beside it. */
export const GRAND_PRIX = `
  SELECT g.id, g.name, g.country, g.aliases, g.notes, g.confidence,
         COUNT(CASE WHEN r.status = 'completed' THEN 1 END) AS held,
         COUNT(CASE WHEN r.status != 'completed' THEN 1 END) AS scheduled,
         MIN(CASE WHEN r.status = 'completed' THEN r.year END) AS first_held,
         MAX(CASE WHEN r.status = 'completed' THEN r.year END) AS last_held,
         COUNT(DISTINCT CASE WHEN r.status = 'completed' THEN r.circuit_id END) AS circuits
    FROM grands_prix g
    LEFT JOIN races r ON r.gp_id = g.id
   WHERE g.id = ?
   GROUP BY g.id
`

/**
 * Every venue the event has been held at, in the order it first went there.
 * A venue it is on the calendar for and has not yet raced at is listed last,
 * with no span and a "not yet run" mark: Sepang is booked for a Bahrain Grand
 * Prix, and is not a circuit that event has used.
 */
export const CIRCUITS = `
  SELECT r.circuit_id, c.name AS circuit, c.country,
         COUNT(CASE WHEN r.status = 'completed' THEN 1 END) AS races,
         COUNT(CASE WHEN r.status != 'completed' THEN 1 END) AS scheduled,
         MIN(CASE WHEN r.status = 'completed' THEN r.year END) AS first_year,
         MAX(CASE WHEN r.status = 'completed' THEN r.year END) AS last_year
    FROM races r
    LEFT JOIN circuits c ON c.id = r.circuit_id
   WHERE r.gp_id = ?
   GROUP BY r.circuit_id
   ORDER BY first_year IS NULL, first_year, c.name
`

/** Newest first, the order the app's table opens in, as on a circuit's page. */
export const EDITIONS = `
  SELECT r.year, r.round, r.name_used, r.status, r.sprint, r.circuit_id, c.name AS circuit,
         rr.winner, rr.winner_id, rr.co_winner_id, rr.constructor, rr.constructor_id, rr.entrant,
         k.country AS constructor_country, o.path AS outline
    FROM races r
    LEFT JOIN circuits c ON c.id = r.circuit_id
    LEFT JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
    LEFT JOIN race_results rr ON rr.id = r.id
    LEFT JOIN constructors k ON k.id = rr.constructor_id
   WHERE r.gp_id = ?
   ORDER BY r.year DESC, r.round DESC
`

/**
 * Most wins at this event, from the classification rather than from
 * race_results' one winner per race, as v_circuit_winners counts a circuit's:
 * a shared win before 1958 is a win for each driver classified first.
 */
export const WINNERS = `
  SELECT e.driver_id, d.full_name AS driver, COUNT(DISTINCT r.id) AS wins,
         MIN(r.year) AS first_win, MAX(r.year) AS last_win
    FROM races r
    JOIN race_entries e ON e.race_id = r.id AND e.finish_position = 1
    JOIN drivers d      ON d.id = e.driver_id
   WHERE r.gp_id = ?
   GROUP BY e.driver_id
   ORDER BY wins DESC, driver
`

/**
 * The registry entries behind the rows this page prints, for the citation's
 * second sentence (CD-46; site.js's behindThisPage says what it reads): every
 * edition, run or booked, and every entry classified first in one - the
 * winner and the car in the editions table and *Most wins* are read from
 * those. The event's own row - its name, country and note - is a table with
 * no `source_id`, so its whole-table entry in `table_provenance` stands for
 * it. A venue's name is a label, not a fact this page states.
 */
export const GRAND_PRIX_SOURCES = `
  SELECT s.source, s.redistributable, s.share_alike, s.attribution_required
    FROM source_registry s
   WHERE s.id IN (
           SELECT p.source_id FROM table_provenance p
            WHERE p.tbl = 'grands_prix' AND EXISTS (SELECT 1 FROM grands_prix WHERE id = ?1)
     UNION SELECT source_id FROM races WHERE gp_id = ?1
     UNION SELECT e.source_id FROM race_entries e JOIN races r ON r.id = e.race_id
            WHERE r.gp_id = ?1 AND e.finish_position = 1)
   ORDER BY s.priority, s.id
`

/** A venue's years here, or "not yet run" for one the event is booked at and has not raced. */
export const circuitYears = (_, row) =>
  row.first_year === null || row.first_year === undefined
    ? row.scheduled
      ? NOT_YET_RUN
      : span(null, null)
    : span(row.first_year, row.last_year)

/**
 * The count beside "Where it has been held": the venues raced at, and apart
 * from them the ones only booked, so the figure agrees with the Circuits tile
 * above it and still accounts for every row below it.
 */
export const venuesCount = (rows) => {
  const used = rows.filter((row) => row.races > 0).length
  const booked = rows.length - used
  return booked ? `${used} · ${booked} to come` : `${used}`
}

/**
 * The winning car: the entrant's name where no constructor row exists, the
 * rule carName applies wherever a car is named (AF-64) - the eleven
 * championship Indianapolis 500s are this page's whole table otherwise
 * blank. Nothing on an edition still to come, as a season's calendar leaves
 * it: the Winner cell says "not yet run" once, and an em dash here would say
 * a fact is missing about a race that has not happened (CD-37).
 */
export const editionCar = (_, row) => roundResult(carName(row), row)

export const CIRCUIT_COLUMNS = [
  { key: 'circuit', rowHeader: true, label: 'Circuit' },
  { key: 'country', label: 'Country' },
  { key: 'races', label: 'Races', align: 'num' },
  { key: 'first_year', label: LABELS.seasons, align: 'num', text: circuitYears },
]

export const EDITION_COLUMNS = [
  { key: 'year', rowHeader: true, label: 'Season', align: 'num', text: (year) => String(year) },
  { key: 'name_used', rowHeader: true, label: 'Run as', text: raceName },
  { key: 'circuit', label: 'Circuit' },
  { key: 'winner', label: 'Winner', text: raceWinner },
  { key: 'constructor', label: 'Constructor', text: editionCar },
]

export const WINNER_COLUMNS = [
  { key: 'driver', rowHeader: true, label: 'Driver' },
  { key: 'wins', label: 'Wins', align: 'num' },
  { key: 'first_win', label: 'Span', align: 'num', text: (_, row) => span(row.first_win, row.last_win) },
]

const andList = (names) => (names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`)

/**
 * Where it has been held: the venues raced at, most-used first, three by
 * name and the rest as "elsewhere" - a count of them would restate the
 * Circuits tile, and design system section 5 keeps a tile's count out of
 * the lede. A venue the event is only booked at is not one it has been held
 * at; an event with none raced is "not yet run", and names where it is
 * booked. A venue with no name in the register is left out rather than
 * guessed at. Ties on races go to the venue used first, then the name, so
 * the cut is the same on every render.
 */
const heldAt = (gp, circuits) => {
  const raced = circuits
    .filter((row) => row.races > 0 && row.circuit)
    .sort((a, b) => b.races - a.races || a.first_year - b.first_year || a.circuit.localeCompare(b.circuit))
  if (!gp.held) {
    const booked = circuits.filter((row) => row.scheduled > 0 && row.circuit).map((row) => row.circuit)
    return booked.length ? `not yet run; on the calendar at ${andList(booked)}` : 'not yet run'
  }
  if (!raced.length) return null
  const names = raced.map((row) => row.circuit)
  return names.length <= 3 ? `held at ${andList(names)}` : `held at ${names.slice(0, 3).join(', ')} and elsewhere`
}

/**
 * Who has won it most, from WINNERS - the classification, so each driver of
 * a shared win before 1958 is counted, as the *Most wins* table counts them.
 * Every driver level on the most wins is named, up to three; more than that
 * is a count of drivers, which no tile shows. An event run once is "won by",
 * since "most" of one is not a ranking; one run more often with no repeat
 * winner says so, and one whose every edition the same driver won says that
 * - a sweep, which no count of editions is needed to state. No classified
 * winner leaves the clause out: nothing is established to say.
 */
const wonMost = (gp, winners) => {
  if (!winners.length) return null
  const top = winners[0].wins
  const level = winners.filter((row) => row.wins === top).map((row) => row.driver)
  if (gp.held === 1) return `won by ${andList(level)}`
  if (top === 1) return 'no driver has won it more than once'
  if (top === gp.held) return `${andList(level)} ${level.length === 1 ? 'has' : 'have'} won every edition`
  const wins = `${number(top)} wins`
  if (level.length > 3) return `${inWords(level.length)} drivers share the most wins, ${wins} each`
  return level.length === 1
    ? `${level[0]} has won it most, with ${wins}`
    : `${andList(level)} have won it most, with ${wins} each`
}

/**
 * The opening sentence of a Grand Prix's page, in both renderers (CD-49):
 * where it has been held and who has won it most, from the race records, then
 * the note where a person wrote one. The note follows rather than replacing
 * it, as a race's and a season's do (SD-39, VD-90): an event with no note
 * opened on a table with nothing to say what the reader was looking at, and
 * a note is written for what makes the event unusual, which says nothing of
 * who has won it most.
 *
 * It states no count a tile beside it shows - times held, the seasons, the
 * circuits, what is still to come (design system section 5) - so the wins
 * of the drivers it names are its only figures. `circuits` and `winners` are
 * the rows of CIRCUITS and WINNERS for the event.
 *
 *     Held at Silverstone Circuit, Brands Hatch and Aintree; Sir Lewis
 *     Hamilton has won it most, with 9 wins. Held every season since 1950 -
 *     one of only two events with an unbroken run.
 *
 * A blank note is not a note: `notes` has no NOT NULL or length constraint.
 */
export const grandPrixLede = (gp, circuits, winners) => {
  const clauses = [heldAt(gp, circuits), gp.held ? wonMost(gp, winners) : null].filter(Boolean)
  const said = clauses.join('; ')
  const sentence = said ? `${said.charAt(0).toUpperCase()}${said.slice(1)}.` : ''
  const note = gp.notes == null ? '' : String(gp.notes).trim()
  return [sentence, note].filter(Boolean).join(' ') || null
}

/**
 * The Grand Prix's tile strip, as data (VD-71, after VD-49): read by
 * pages/GrandPrix.jsx and drawn by scripts/prerender.js's tiles(), where the
 * static page used to write the four tiles out again. lib/tiles.js says what
 * each field means.
 */
export const grandPrixStrip = (gp) => [
  { label: 'Times held', value: gp.held },
  { label: LABELS.seasons, value: span(gp.first_held, gp.last_held) },
  { label: 'Circuits', value: gp.circuits },
  gp.scheduled ? { label: 'Still to come', value: gp.scheduled } : null,
]
