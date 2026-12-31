/**
 * The drivers register: its query and its columns, read by Drivers.jsx and
 * by scripts/prerender.js.
 *
 * WHY THIS FILE EXISTS
 *     The static register had eight columns to the app's nine, Poles before
 *     Podiums against Podiums before Poles, and no Fastest laps (CR-24),
 *     because prerender.js wrote its own SQL and its own header row. Two
 *     renderers with two definitions drift, and every review found another
 *     face of the same defect (PD-02). The definition lives here once; both
 *     halves read it, so they cannot disagree about what a row is or what
 *     the columns are called.
 *
 * A column is { key, label, align, text }. `text` is a plain-string formatter
 * for a cell that is not simply its value — the static table prints it, and
 * DataTable prints it wherever the page does not wrap the cell in a link.
 * The React `render` and `sort` stay on the page: they need the router and
 * the sort state, and a Node script has neither.
 *
 * `phone: true` marks the columns a register opens on at phone width, and
 * `optional: true` one it holds for a reader to ask for and does not open
 * on; lib/table.js says what both renderers do with them (IA-23).
 */
import { missing, span, wholeYears } from '../lib/format.js'
import { CURRENT_SEASON_SQL } from '../lib/season.js'
import { PRACTICE_ONLY_MARK } from './race.js'
import { erasRaced } from './eras.js'

/**
 * The whole register in one query.
 *
 * Wins, poles, podiums and fastest laps are the stored columns the build
 * derives from the race records; Entries is counted here from the same
 * records, one row per race a driver was entered for — an entry, not a
 * start, so it carries the word the driver's own page uses for the same
 * count (CD-18). The stored `entries` and `starts` columns are published
 * figures held for 38 and 31 of 862 drivers, so two columns opened on 96%
 * em dashes; they are on the driver's own page, labelled as published, and
 * not here.
 *
 * Most wins first. DataTable opens the app's table sorted by wins, and its
 * sort is stable with missing values last, so this ORDER BY is also the
 * order the table opens in: the static page can print the rows as they come.
 */
export const DRIVERS = `
  SELECT d.id, d.full_name, d.nationality, d.nationality_code, d.born, d.died, d.first_season, d.last_season,
         d.wins, d.podiums, d.poles, d.fastest_laps, d.career_points,
         d.titles, d.title_years, d.status, d.confidence, d.practice_only,
         (SELECT COUNT(*) FROM race_entries e WHERE e.driver_id = d.id) AS entries,
         -- The grid is derived, never read from drivers.status (IX-17), and
         -- the season it is derived for is the declared one (CR-07): see
         -- lib/season.js for why it is not a MAX() over the records. That
         -- season rides along as grid_season - global, unlike the driver's own
         -- last_season beside it - so the filter can name it.
         --
         -- The entry list, not an appearance in a race that has been run: the
         -- entry list IS the grid, build.py carries it for the declared season
         -- and verify.py refuses a season without one, so the filter still
         -- names a set over a winter. The two describe the same 24 drivers
         -- today - the reserve and the substitute have both raced - so this
         -- changes the anchor, not the register.
         ${CURRENT_SEASON_SQL} AS grid_season,
         EXISTS (SELECT 1 FROM season_entries se
                  WHERE se.driver_id = d.id AND se.year = ${CURRENT_SEASON_SQL}) AS on_grid,
         -- The eras the driver raced in, for the era filter (IA-25).
         ${erasRaced('e.driver_id = d.id', 'd.first_season', 'd.last_season')} AS eras_raced
    FROM drivers d
   ORDER BY d.wins DESC, d.podiums DESC, d.full_name
`

/* A driver who ran in practice and never started a race (LV-03) is in the
   register and marked in it, with the dagger the session sheets use -
   queries/race.js holds the one mark both use. */

/** How many drivers entered a race, from the race records, and how many only drove in practice. Maria de Villota is neither, so the two do not add to the register. */
export const registerCount = (rows) => ({
  raced: rows.filter((r) => r.entries > 0).length,
  practice: rows.filter((r) => r.practice_only === 1).length,
})

/**
 * The age the register prints after a date of birth (AF-193, ruled by the
 * maintainer 2026-12-04): "(41)", the age on `today`, for a driver with no
 * date of death, and "(died 34)", the age at death, for one with. Whole
 * years from the two ISO days. `today` is the caller's: the app's is the
 * reader's day, the static page's the database's build day, which the app
 * replaces on load.
 *
 * Null - no age - where `born` is not a whole day, and where a date of death
 * is held but is not one: a driver who has died is never given today's age.
 * A NULL `died` is read as living; a death nobody recorded is not this
 * column's to guess.
 */
export const bornAge = (row, today) => {
  const dead = !missing(row.died)
  const years = wholeYears(row.born, dead ? row.died : today)
  if (years === null) return null
  return dead ? `(died ${years})` : `(${years})`
}

export const REGISTER_FOOTER =
  'Most wins first; sort by any column. Entries is every race a driver was entered for, counted from the race records — an entry is not a start. A blank is a figure nobody has established, not a zero, and those rows sink to the bottom whichever way you sort. An era holds every driver with a race entry in it; one with no race entry at all is placed by Seasons. † Drove in practice and never started a Grand Prix.'

export const DRIVER_COLUMNS = [
  {
    key: 'full_name',
    rowHeader: true,
    label: 'Driver',
    text: (name, row) => (row.practice_only === 1 ? `${name} ${PRACTICE_ONLY_MARK}` : name),
  },
  // Each renderer draws the country's flag before the name (AF-194), from
  // nationality_code and lib/flags.js. The value, and so the sort, the filter
  // and a file taken from the table, is the name.
  { key: 'nationality', label: 'Nationality' },
  // The date of birth, with the age beside it (bornAge, above). Each renderer
  // draws the cell - the date in a <time>, the age in --ink-soft - because
  // the age is today's and each half has its own today; the value, and so
  // the sort and a file taken from the table, is the ISO day.
  { key: 'born', label: 'Born', align: 'num' },
  {
    key: 'first_season',
    label: 'Seasons',
    align: 'num',
    text: (_, row) => span(row.first_season, row.last_season),
  },
  { key: 'entries', label: 'Entries', align: 'num', defines: 'Entry' },
  { key: 'wins', label: 'Wins', align: 'num', phone: true },
  { key: 'podiums', label: 'Podiums', align: 'num' },
  { key: 'poles', label: 'Poles', align: 'num' },
  { key: 'fastest_laps', label: 'Fastest laps', align: 'num' },
  { key: 'titles', label: 'Titles', align: 'num', phone: true },
]

/**
 * The page's lede, under its h1 in both renderers (VD-79): the app's words,
 * read by pages/Drivers.jsx and by scripts/prerender.js, where the static page
 * used to open on a sentence of its own and swap it at the handover.
 */
export const DRIVERS_LEDE =
  'Every driver entered for a championship race since 1950, and the Friday drivers who ran in practice and never started one. Open anyone for their record.'
