/**
 * The data-quality page: its queries and its tables' columns, read by
 * Quality.jsx and by scripts/prerender.js (PD-02, rung six).
 *
 * WHY THIS FILE EXISTS
 *     The static page carried the known gaps as sections and none of the
 *     tables the app draws around them — the confidence ladder, the
 *     disagreements kept rather than resolved, the career totals against
 *     published ones, the geometry coverage, the seasons whose results
 *     cannot be attributed to a car, the rows nobody has checked. The
 *     definitions live here once; each ORDER BY is the order the app's table
 *     opens in. The gaps stay as sections in the static half: their cell
 *     folds a disclosure the crawler should read whole.
 *
 * See queries/drivers.js for what a column's `text` is.
 */
import { number, percent, text } from '../lib/format.js'
import { agreedOn } from '../lib/crossChecked.js'
import { ON_A_CAR_PAGE } from './car.js'

export const PROVENANCE = 'SELECT * FROM provenance ORDER BY rank'
export const GAPS = 'SELECT * FROM known_gaps ORDER BY id'
// Case-insensitive by subject, then filed order: the order the app opens in.
export const DISCREPANCIES = 'SELECT * FROM discrepancies ORDER BY subject COLLATE NOCASE, id'
export const RECONCILIATION = 'SELECT * FROM v_stat_reconciliation ORDER BY derived_wins DESC, full_name'
export const UNVERIFIED = 'SELECT tbl, COUNT(*) AS n FROM v_unverified GROUP BY tbl ORDER BY n DESC, tbl'
export const AMBIGUOUS = 'SELECT * FROM v_ambiguous_seasons ORDER BY unlinked_entries DESC, year, constructor'
export const CHASSIS_COVERAGE = 'SELECT * FROM v_chassis_coverage ORDER BY decade'

/**
 * The gap register, the chassis-coverage figure and the photograph strip:
 * their headings, their notes and their columns, read by Quality.jsx and by
 * scripts/prerender.js (PD-02).
 *
 * VD-01. The two renderers drew the gap register in different shapes — a
 * table in the app, a run of <section><h3> blocks on the static page — and
 * stated the three group headings and their notes twice, word for word. The
 * figure and the photograph strip the app draws had no static half at all.
 */
export const GAP_COLUMNS = [
  { key: 'field', rowHeader: true, label: 'Field' },
  { key: 'area', label: 'Area', align: 'prose' },
  { key: 'reader', label: 'What is missing, and why', align: 'prose', defines: 'Known gap' },
]

export const MAINTAINER_NOTE = 'Maintainer\u2019s note'

export const GAP_GROUPS = [
  {
    state: 'open',
    title: 'Open gaps',
    note: 'What is missing, and what it would take to close each one. Several need a person to read something rather than a script to fetch it.',
  },
  {
    state: 'position',
    title: 'Positions, not gaps',
    note: 'Deliberate absences. Each is the right state for this database, stated so it is not mistaken for something unfinished.',
  },
  {
    state: 'closed',
    title: 'Closed',
    note: 'Gaps that have since been filled, kept so the closure is on record.',
  },
]

export const CHASSIS_TITLE = 'Race entries that name a chassis, by decade'
export const CHASSIS_NOTE =
  'A modern team runs one car all season; a 1960s constructor was a name several privateers entered several different designs under. That, not a harvest failure, is why the older decades are thinner.'

export const CHASSIS_COVERAGE_COLUMNS = [
  // A decade is a year, not a quantity: the default cell groups thousands and
  // printed the 1950s as "1,950".
  { key: 'decade', rowHeader: true, label: 'Decade', align: 'num', text: (value) => String(value) },
  { key: 'race_entries', label: 'Entries', align: 'num' },
  { key: 'with_chassis', label: 'With a chassis', align: 'num' },
  { key: 'pct', label: '%', align: 'num' },
]

export const PHOTOGRAPH_STATS = [
  { key: 'total', label: 'Referenced' },
  { key: 'named', label: 'File names the subject' },
  { key: 'unnamed', label: 'Needs a person' },
  { key: 'licences', label: 'Distinct licences' },
]

export const PHOTOGRAPHS_UNNAMED_NOTE =
  'A photograph whose file name does not name the car is not necessarily the wrong photograph \u2014 most are filed under the driver. But nothing in the database can tell which are not. In December 2026 an AI model looked through the ones car articles lead with, and two with no car in them were removed. It could not say which chassis a car is, so the rest are held at unverified until a person looks.'

export const photographsCatalogued = (shown, held) =>
  `Of the photographs counted here, ${shown} are for chassis with no article of their own: Commons editors filed them under a category named for the car, and the file's own name names it too. A category also holds replicas and show cars, so those sit a rung lower, at catalogued, and the car's page marks them so. The category route's other ${held} files do not name the car, and none of them is shown.`
export const GEOMETRY_COVERAGE = 'SELECT * FROM v_geometry_coverage'
export const IMAGES = `
  SELECT COUNT(*) AS total,
         SUM(name_matches = 1) AS named,
         SUM(name_matches = 0) AS unnamed,
         COUNT(DISTINCT licence) AS licences,
         SUM(route = 'category') AS catalogued,
         (SELECT COUNT(*) FROM article_images WHERE route = 'category' AND name_matches = 0) AS held
    FROM article_images
   WHERE ${ON_A_CAR_PAGE}
`
export const CONFIDENCE_MIX = `
  SELECT confidence, COUNT(*) AS n FROM (
      SELECT confidence FROM races
      UNION ALL SELECT confidence FROM race_entries
      UNION ALL SELECT confidence FROM drivers
      UNION ALL SELECT confidence FROM constructors
      UNION ALL SELECT confidence FROM chassis
      UNION ALL SELECT confidence FROM circuits
      UNION ALL SELECT confidence FROM seasons
   ) WHERE confidence IS NOT NULL
   GROUP BY confidence
`

export const LADDER = ['verified', 'high', 'reference', 'medium', 'unverified', 'catalogued']

/**
 * The figure the page opens on (PD-62): CONFIDENCE_MIX's counts on
 * the ladder's rungs, top first, as the figure's rows, which Quality.jsx
 * plots and both renderers print as its table (VD-87). `catalogued` is a
 * photograph-only rung (AF-42) that none of these tables can carry, so it
 * would only ever be an empty row. A rung no row sits on is counted, and
 * its count is 0.
 */
export const DISTRIBUTION_TITLE = 'How the database is distributed across the confidence ladder'
export const DISTRIBUTION_NOTE =
  'Most of these rows sit at “reference” because most of them are the F1DB race record, which is published but not official. The ladder below defines each level, and the table under it counts the rows a second source agreed with.'
export const DISTRIBUTION_COLUMNS = [
  { key: 'confidence', label: 'Confidence', rowHeader: true },
  { key: 'rows', label: 'Rows', align: 'num' },
  { key: 'share', label: 'Share', align: 'num' },
]
export const distribution = (mix) => {
  const total = mix.reduce((sum, row) => sum + row.n, 0)
  return LADDER.filter((name) => name !== 'catalogued').map((name) => {
    const rows = mix.find((row) => row.confidence === name)?.n ?? 0
    return { confidence: name, rows, share: percent(rows, total) }
  })
}

/**
 * The page's headline figures in one sentence, over that figure in both
 * renderers (PD-62): the share of the counted rows at each rung, then the
 * disagreements and the gaps still open. Every figure is counted from the
 * rows the page prints, so the sentence cannot part from the tables under
 * it. It names the tables CONFIDENCE_MIX counts, because another holds rows
 * at a rung these do not: article_images, at "unverified". A rung no row
 * sits on is named as holding none, and a share too near nothing or the
 * whole for the decimal place is not printed as either.
 */
export const qualityHeadline = (mix, discrepancies, gaps) => {
  const counted = (n, one) => `${number(n)} ${n === 1 ? one : `${one}s`}`
  const total = mix.reduce((sum, row) => sum + row.n, 0)
  const shares = distribution(mix).map(({ confidence, rows, share }) => {
    if (!rows) return `none at “${confidence}”`
    if (share === percent(0, total)) return `under 0.1% at “${confidence}”`
    if (rows < total && share === percent(total, total)) return `over 99.9% at “${confidence}”`
    return `${share} at “${confidence}”`
  })
  const levels = `${shares.slice(0, -1).join(', ')} and ${shares.at(-1)}`.replace(' at ', ' sit at ')
  const disputed = discrepancies.filter((row) => row.status === 'open').length
  const missing = gaps.filter((row) => row.state === 'open').length
  return `Of the ${counted(total, 'row')} for races, race entries, drivers, constructors, chassis, circuits and seasons, ${levels}; ${counted(disputed, 'recorded disagreement')} and ${counted(missing, 'gap')} are still open.`
}

/** Whether a row at this level may be quoted without a second look. */
export const safeToQuote = (value) => (value ? 'yes' : 'not without checking')

export const PROVENANCE_COLUMNS = [
  { key: 'rank', label: 'Rank', align: 'num' },
  { key: 'confidence', rowHeader: true, label: 'Level' },
  { key: 'definition', label: 'What it means', align: 'prose' },
  { key: 'may_publish', label: 'Safe to quote', align: 'num', text: safeToQuote },
]

export const LADDER_NOTE =
  'Only an official source — the FIA or formula1.com — carries a row to “verified”. Wikipedia and F1DB reach “reference”, which is not a criticism of either: neither is the sport\u2019s own record. A second source agreeing with a row does not move it, and is counted under this table instead.'

/**
 * What a second source agreed with, under the ladder (PM-16): for each table
 * `checks` compares with a second publisher, the rows whose `cross_checked`
 * names a column, and which columns those are. The tables are written out
 * because SQL cannot take a table's name from a row; test/units.mjs holds
 * them to be every table that carries the column.
 */
export const AGREED_TABLES = [
  'race_entries', 'qualifying', 'standings', 'seasons', 'season_entries',
  'drivers', 'constructors', 'chassis', 'cars', 'circuits',
]
export const AGREEMENT = `
  SELECT t.tbl, t.held, t.agreed,
         (SELECT group_concat(field, ', ') FROM
            (SELECT DISTINCT c.field FROM checks c
              WHERE c.tbl = t.tbl AND c.kind = 'cross' AND c.rows_covered > 0
              ORDER BY c.field)) AS fields
    FROM (${AGREED_TABLES.map(
      (name) => `SELECT '${name}' AS tbl, COUNT(*) AS held, COUNT(cross_checked) AS agreed FROM ${name}`,
    ).join(' UNION ALL ')}) t
   ORDER BY t.agreed DESC, t.tbl
`
export const AGREEMENT_TITLE = 'What a second source agreed with'
export const AGREEMENT_NOTE =
  'A level says what kind of source a row came from, not whether a second one agreed. These are the rows where a second publisher gives at least one of the same facts and agrees. The count is a floor: a comparison nobody recorded is not in it, and a table not listed here has none recorded.'
export const AGREEMENT_COLUMNS = [
  { key: 'tbl', rowHeader: true, label: 'Table' },
  { key: 'held', label: 'Rows', align: 'num' },
  { key: 'agreed', label: 'Agreed', align: 'num' },
  { key: 'share', label: 'Share', align: 'num', text: (_, row) => percent(row.agreed, row.held) },
  { key: 'fields', label: 'On what', align: 'prose', text: (value, row) => agreedOn(row.tbl, value) },
]

export const DISCREPANCY_COLUMNS = [
  { key: 'subject', rowHeader: true, label: 'Subject', defines: 'Discrepancy' },
  { key: 'field', rowHeader: true, label: 'Field' },
  { key: 'stored_value', label: 'Recorded', align: 'num' },
  // Not "Derived": it is often another source's figure, not this
  // database's own count, which is what that word means here (CD-47).
  { key: 'derived_value', label: 'Checked against', align: 'num' },
  // A source's note, which names the day it was read (CD-57).
  { key: 'assessment', label: 'Assessment', align: 'prose', date: 'text' },
  // One of three words, and the phrase saying how where there is one: the
  // two were one free-text column until DA-09.
  { key: 'status', label: 'Status', text: (value, row) => (row.status_note ? `${value}: ${row.status_note}` : value) },
]

export const DISCREPANCIES_NOTE =
  "Where two sources differ and neither can be checked officially, the difference is recorded instead of one being picked quietly. Several of these are a regulation minimum masquerading as a car's measured weight — the check that caught them is why those figures are now blank rather than wrong."

export const RECONCILIATION_COLUMNS = [
  { key: 'full_name', rowHeader: true, label: 'Driver' },
  // One key for the pair: the link opens on Published as well as Derived, and a
  // second key widens the table past its box at 1024 (CD-47).
  { key: 'derived_wins', label: 'Wins derived', align: 'num', defines: 'Derived' },
  { key: 'wins_external', label: 'Wins published', align: 'num' },
  { key: 'derived_poles', label: 'Poles derived', align: 'num' },
  { key: 'poles_external', label: 'Poles published', align: 'num' },
  { key: 'derived_fl', label: 'FL derived', align: 'num' },
  { key: 'fastest_laps_external', label: 'FL published', align: 'num' },
  { key: 'confidence', label: 'Confidence', text: (value) => text(value) },
]

export const RECONCILIATION_NOTE =
  'Wins, poles and fastest laps are derived from the race records and then compared with the figures published elsewhere. This comparison is what caught a wrong pole count in an official source; it runs on every build.'

/** A driver whose derived figures differ from the published ones where a published one exists. */
export const disagrees = (row) =>
  (row.wins_external !== null && row.derived_wins !== row.wins_external) ||
  (row.poles_external !== null && row.derived_poles !== row.poles_external) ||
  (row.fastest_laps_external !== null && row.derived_fl !== row.fastest_laps_external)

export const GEOMETRY_COLUMNS = [
  { key: 'status', rowHeader: true, label: 'Status' },
  { key: 'circuits', label: 'Circuits', align: 'num' },
  { key: 'traced', label: 'Traced', align: 'num' },
  { key: 'pct', label: '%', align: 'num' },
]

export const GEOMETRY_FOOTER =
  "Historic geometry has no source at all: OpenStreetMap maps what is on the ground, and Spa's 14.1 km road course is not on the ground any more."

export const AMBIGUOUS_COLUMNS = [
  { key: 'year', rowHeader: true, label: 'Season', align: 'num', text: (year) => String(year) },
  { key: 'constructor', rowHeader: true, label: 'Constructor' },
  { key: 'chassis', label: 'Designs entered', align: 'prose' },
  { key: 'unlinked_entries', label: 'Entries left unattributed', align: 'num' },
]

export const AMBIGUOUS_NOTE =
  'A constructor that ran more than one design in a season, where no source in use here says which car raced which round. Attributing a win to one of them would be a guess, so the chassis is left blank.'

export const UNVERIFIED_COLUMNS = [
  { key: 'tbl', rowHeader: true, label: 'Table' },
  { key: 'n', label: 'Rows at medium or unverified', align: 'num' },
]

export const UNVERIFIED_FOOTER =
  'These are not errors — they are rows nobody has yet been able to raise above medium confidence.'

/**
 * The page's lede, under its h1 in both renderers (VD-79): the app's words,
 * read by pages/Quality.jsx and by scripts/prerender.js, where the static page
 * used to open on a sentence of its own and swap it at the handover.
 */
export const QUALITY_LEDE =
  'How far to trust anything on this site. Every row carries a confidence level, every disagreement between sources is kept rather than quietly resolved, and everything known to be missing is listed here.'
