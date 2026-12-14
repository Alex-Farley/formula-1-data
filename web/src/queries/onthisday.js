/**
 * On this day (PD-42, IA-34): the championship races run on today's date in
 * earlier years, read by OnThisDay.jsx and Home.jsx and by
 * scripts/prerender.js.
 *
 * WHOSE "TODAY". The app's is the reader's own calendar day, from their
 * clock in their zone, since "on this day" means the day the reader is
 * living. The static half's is the database's build day, the clock every
 * other static page reads (STATIC_NOW, AF-01), so two deploys of one
 * database write the same bytes; the app corrects it at the handover where
 * the two differ, as it corrects home's season block.
 *
 * A DAY IS `races.date_iso`'s month and day: the race day, which is the
 * day the classification belongs to. Only rounds that have been run, and
 * only years before the reader's, are "on this day": a round run today is
 * this year's news and has its own place on home, and one still to come has
 * no result to recall.
 *
 * A DAY WITH NO RACE ON IT says so, and names the next day of the year that
 * has one - in December, a few days on; after the last race of the year, in
 * the spring - so the block never stands empty.
 */
import { SHARED, SPRINT } from '../lib/site.js'
import { text } from '../lib/format.js'

/** Every round run, in the order of the calendar's days, then of the years. */
export const ON_THIS_DAY = `
  SELECT rr.year, rr.round, r.date_iso, substr(r.date_iso, 6) AS day, rr.gp_name,
         rr.winner, rr.winner_id, rr.co_winner_id, rr.constructor, rr.constructor_id,
         k.country AS constructor_country, r.status, r.sprint
    FROM race_results rr
    JOIN races r ON r.id = rr.id
    LEFT JOIN constructors k ON k.id = rr.constructor_id
   WHERE r.status = 'completed' AND r.date_iso IS NOT NULL
   ORDER BY day, rr.year, rr.round
`

const pad = (n) => String(n).padStart(2, '0')

/**
 * Today as { year, day }, `day` the "MM-DD" the rows carry: the reader's
 * calendar day at `clock` in the app, which is the zone their clock is in.
 */
export const readerToday = (clock) => {
  const at = new Date(clock)
  return { year: at.getFullYear(), day: `${pad(at.getMonth() + 1)}-${pad(at.getDate())}` }
}

/** The same from an ISO day, the static half's build day. */
export const isoToday = (iso) => ({ year: Number(iso.slice(0, 4)), day: iso.slice(5, 10) })

/**
 * What the block shows on `today`: `rows` the races run on that day in
 * earlier years, oldest first, and `next` - only where there are none -
 * the races of the first later day of the year that has any, wrapping past
 * 31 December. Both empty only where no race has been run at all.
 */
export const onThisDay = (all, today) => {
  const earlier = (all ?? []).filter((row) => row.year < today.year)
  const rows = earlier.filter((row) => row.day === today.day)
  if (rows.length || !earlier.length) return { rows, next: [] }
  const later = earlier.find((row) => row.day > today.day) ?? earlier[0]
  return { rows, next: earlier.filter((row) => row.day === later.day) }
}

export const ON_THIS_DAY_HEADING = 'On this day'

/** The one line a day with no race carries, before the next day's races. */
export const NONE_TODAY = 'No championship race was run on this day of the year in an earlier season. The next day that had one:'

/** Between a race and its winner, in a day's list. */
export const WON_BY = ', won by '

/** Home's way to the page, under its block. */
export const ON_THIS_DAY_LINK = 'Every race, by the day of the year'

export const ON_THIS_DAY_LEDE =
  'The championship races run on this date in earlier seasons, and under them every race since 1950 in the order of the calendar’s days, so any date can be looked up.'

export const YEAR_HEADING = 'Every race, by the day of the year'

/**
 * The year table's columns: the race day, the race, who won it, for whom.
 * Every row is a round that has been run, so none needs /races' marks for
 * one still to come.
 */
export const YEAR_COLUMNS = [
  { key: 'date_iso', rowHeader: true, label: 'Date', date: 'short' },
  {
    key: 'gp_name',
    label: 'Grand Prix',
    // On a phone too: a date and a winner with no race between them is not
    // a line anyone can read.
    phone: true,
    text: (name, row) => (row.sprint ? `${text(name)} ${SPRINT}` : text(name)),
  },
  {
    key: 'winner',
    label: 'Winner',
    phone: true,
    text: (name, row) => (row.co_winner_id ? `${text(name)} ${SHARED}` : text(name)),
  },
  { key: 'constructor', label: 'Constructor' },
]
