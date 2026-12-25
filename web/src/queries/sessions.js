/**
 * The weekend timetable (LV-02), shared by the race page, the season page and
 * the prerenderer, so the app and the static page print the same rows.
 *
 * `sessions.start_utc` is "YYYY-MM-DDTHH:MMZ" and `zone` the circuit's IANA
 * name; every rendering here derives from those two, through Intl, so the
 * circuit's clock and the reader's are both computed rather than stored. The
 * static page shows the circuit's time and UTC; the app adds the reader's
 * zone and how long until the next session, which only a browser can know.
 *
 * The words are lib/format.js's (CD-59; docs/design-system.md section 5,
 * *Dates*): the house form on the static page, the reader's own in the app,
 * each in a <time> holding the instant.
 */
import { houseTime } from '../lib/format.js'
import { CURRENT_SEASON_SQL } from '../lib/season.js'

export const RACE_SESSIONS = `
  SELECT s.kind, s.name, s.start_utc, s.zone
    FROM sessions s JOIN races r ON r.id = s.race_id
   WHERE r.year = ?1 AND r.round = ?2
   ORDER BY s.start_utc
`

export const SEASON_SESSIONS = `
  SELECT r.round, r.name_used, s.kind, s.name, s.start_utc, s.zone
    FROM sessions s JOIN races r ON r.id = s.race_id
   WHERE r.year = ?1
   ORDER BY s.start_utc
`

/**
 * What /f1.ics carries (SD-28; lib/calendar.js writes the file): the season
 * being run and any announced after it, each round once - by its sessions
 * where a timetable is held, by its weekend where none is.
 *
 * A round F1DB's calendar no longer lists, with no result, was cancelled or
 * moved (schema.sql, `races.on_f1db_calendar`; lib/refresh.js reads it the
 * same way), and is left out: a reader's week is the last place to keep a
 * race that is not being run. NULL there is a season F1DB has not reached,
 * which is an announced one, so it stays.
 */
const IN_CALENDAR = `
         r.year >= ${CURRENT_SEASON_SQL}
     AND (r.on_f1db_calendar IS NOT 0
          OR EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id))`

export const CALENDAR_SESSIONS = `
  SELECT r.year, r.round, r.gp_id, r.name_used, r.note, s.kind, s.name, s.start_utc,
         c.name AS circuit, c.locality, c.country
    FROM sessions s
    JOIN races r ON r.id = s.race_id
    LEFT JOIN circuits c ON c.id = r.circuit_id
   WHERE ${IN_CALENDAR}
   ORDER BY s.start_utc, r.round
`

/** The rounds with no timetable: the weekend's days, or the race day where no weekend is stated. */
export const CALENDAR_WEEKENDS = `
  SELECT r.year, r.round, r.gp_id, r.name_used, r.note,
         COALESCE(r.date_from, r.date_iso) AS first_day,
         COALESCE(r.date_to, r.date_iso)   AS last_day,
         c.name AS circuit, c.locality, c.country
    FROM races r
    LEFT JOIN circuits c ON c.id = r.circuit_id
   WHERE ${IN_CALENDAR}
     AND NOT EXISTS (SELECT 1 FROM sessions s WHERE s.race_id = r.id)
     AND r.date_iso IS NOT NULL
   ORDER BY first_day, r.round
`

/** "Fri 9 Oct 16:30" - the start on the clock of `zone`, in the house form. */
export const clock = (startUtc, zone) => houseTime(startUtc, zone)

/** "Fri 9 Oct 08:30" in UTC. */
export const utc = (startUtc) => clock(startUtc, 'UTC')

/** The reader's zone, or null where the runtime cannot say (the prerenderer). */
export const readerZone = () => {
  try {
    const z = Intl.DateTimeFormat().resolvedOptions().timeZone
    return z && z !== 'UTC' ? z : null
  } catch {
    return null
  }
}

/** The first session that has not started by `now`, or null. */
export const nextSession = (rows, now = Date.now()) =>
  rows.find((r) => new Date(r.start_utc).getTime() > now) ?? null

/**
 * "in 11 days", "in 3 hours", "in 40 minutes", "in under a minute"; null once
 * the start has passed. Each unit is chosen before it is rounded, so the
 * string never reads "in 0 minutes" or "in 1 hours".
 */
export const until = (startUtc, now = Date.now()) => {
  const ms = new Date(startUtc).getTime() - now
  if (ms <= 0) return null
  if (ms < 60000) return 'in under a minute'
  if (ms < 90 * 60000) {
    const minutes = Math.round(ms / 60000)
    return `in ${minutes} minute${minutes === 1 ? '' : 's'}`
  }
  if (ms < 48 * 3600000) {
    const hours = Math.max(2, Math.round(ms / 3600000))
    return `in ${hours} hours`
  }
  const days = Math.max(2, Math.round(ms / 86400000))
  return `in ${days} days`
}

/**
 * The three hours a grand prix may last: FIA Sporting Regulations art. 5.3
 * caps the elapsed time at three hours, suspensions included, so a race whose
 * start was three hours ago is over whatever else the day held.
 */
export const RACE_WINDOW_MS = 3 * 60 * 60 * 1000

/**
 * Where a round stands against the clock, rather than against the record
 * (AF-01).
 *
 * `races.status` says whether a classification is held, which is a different
 * question from whether the race has happened: the harvest lands a day or two
 * after the flag, and for twenty-three hours after the 2026 Spanish Grand Prix
 * at Madrid the page for it said the race had not been run. The timetable this page
 * already prints answers it, so nothing new is stored and nothing is guessed.
 *
 *   'awaited'  the race session has not started
 *   'running'  it has, and the three hours of RACE_WINDOW_MS have not passed
 *   'run'      it is over, whatever the database holds for it
 *
 * Sessions are held for the current season alone, so every other round falls
 * back to its date — and the date alone supports a much weaker claim than it
 * looks. `date_iso` is not held in one frame: Las Vegas 2026 carries the UTC
 * day of a race run on the Saturday evening before it, and Las Vegas 2027
 * carries the local Saturday. So the fallback waits a full day past the end
 * of that date's UTC day, which is past the end of the race whichever of the
 * two the row means and whatever zone it was run in. Slow, and it cannot say
 * a race is over while it is being run, which is the whole point of it. A
 * round with neither a session nor a readable date is 'awaited': an
 * unreadable date is not evidence that something happened.
 */
export const raceStage = (race, sessions = [], now = Date.now()) => {
  const started = Date.parse(sessions.find((s) => s.kind === 'race')?.start_utc ?? '')
  if (Number.isFinite(started)) {
    if (now < started) return 'awaited'
    return now < started + RACE_WINDOW_MS ? 'running' : 'run'
  }
  const dayEnd = Date.parse(`${race?.date_iso ?? ''}T23:59Z`)
  if (!Number.isFinite(dayEnd)) return 'awaited'
  return now > dayEnd + 24 * 60 * 60 * 1000 ? 'run' : 'awaited'
}

/**
 * The calendar day the event happens on, where the event is (AF-01).
 *
 * schema.org reads a bare date in the event's own frame, so the day a race
 * page states to a search engine has to be the circuit's day and not the UTC
 * one. They differ on Las Vegas, whose race is a Saturday evening that is
 * Sunday in UTC — the one page a ticket-holder would search, and the reason
 * `date_iso` 2026-11-22 sat outside the "19–21 Nov" a reader was shown.
 *
 * Derived from the timetable instant through the same Intl path the timetable
 * prints, so nothing is stored and nothing is guessed; `fallback` is
 * `races.date_iso` for every round the timetable does not cover.
 */
export const eventDay = (sessions = [], fallback = null) => {
  const race = sessions.find((s) => s.kind === 'race')
  if (!race) return fallback
  // Date.parse of a null start_utc is NaN where `new Date(null)` would be the
  // epoch, and an unknown zone throws rather than returning anything: both
  // fall back, because a fallback is what the line above promises.
  const at = Date.parse(race.start_utc ?? '')
  if (!Number.isFinite(at)) return fallback
  try {
    const parts = new Intl.DateTimeFormat('en-GB', {
      timeZone: race.zone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).formatToParts(at)
    const part = (type) => parts.find((p) => p.type === type)?.value
    const day = `${part('year')}-${part('month')}-${part('day')}`
    return /^\d{4}-\d{2}-\d{2}$/.test(day) ? day : fallback
  } catch {
    return fallback
  }
}

/**
 * A time column (`date: 'time'`): `at` names the instant and the zone it is
 * read on, and each renderer draws it - the house form in prerender.js, the
 * reader's in components/Dates.jsx - in a <time> holding the instant. `text`
 * is the house form, for whatever reads a column as a string.
 */
const timeColumn = (key, label, zoneOf) => ({
  key,
  label,
  date: 'time',
  at: (row) => ({ iso: row.start_utc, zone: zoneOf(row) }),
  text: (_, row) => clock(row.start_utc, zoneOf(row)),
})

/** The columns both renderers print, in order: the session, the circuit's clock, UTC. */
export const SESSION_COLUMNS = [
  { key: 'name', rowHeader: true, label: 'Session' },
  timeColumn('circuit_time', 'At the circuit', (row) => row.zone),
  timeColumn('utc_time', 'UTC', () => 'UTC'),
]

export const TIMETABLE_NOTE =
  "Start times on the circuit's clock and in UTC; a session's length and any change on the day are not held here."

/** The reader's own clock, as a fourth column beside the shared three; the zone reads as words. */
export const yourTimeColumn = (zone) => timeColumn('your_time', `Your time (${zone.replace(/_/g, ' ')})`, () => zone)
