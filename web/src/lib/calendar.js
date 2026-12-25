/**
 * The season as a calendar a reader subscribes to: /f1.ics (SD-28).
 *
 * WHY THIS FILE EXISTS
 *     The database holds a start time for every session of the season being
 *     run, and until now a reader had to come here to read one. A calendar
 *     subscription puts them in the reader's own week instead, on the
 *     reader's own clock, and follows the file when a time moves.
 *
 * WHAT IS IN IT
 *     The season being run and any season announced after it. A round with a
 *     timetable is one event per session; a round without one is a single
 *     all-day event over its weekend, which gives way to the sessions on the
 *     build that first holds them. queries/sessions.js has the two queries
 *     and says which rounds are left out.
 *
 * WHAT IT DOES NOT SAY
 *     How long a session lasts, because nothing here holds it. An event with
 *     a start and neither DTEND nor DURATION is valid and ends when it starts
 *     (RFC 5545, 3.6.1); an hour invented to make a taller box would be a
 *     fact with no source.
 *
 * WHY A UID IS NOT THE ROUND NUMBER
 *     A calendar app tells a moved event from a new one by its UID. F1DB
 *     renumbers the rounds after one it drops (schema.sql,
 *     `races.on_f1db_calendar`), so a UID with the round in it would hand
 *     one race's event to the next. The season and the Grand Prix stay put.
 *
 * Written by scripts/prerender.js into dist, beside the feed. Pure text in,
 * text out, so test/units.mjs can hold the format to rows written out.
 */

/** The file's address, relative to the base, in one place. */
export const CALENDAR_FILE = 'f1.ics'

/**
 * The address that subscribes rather than downloads. A browser saves an https
 * link to an .ics, and an app then imports it once and never again; `webcal:`
 * is what a calendar app registers for, and it fetches the same file.
 */
export const subscribeUrl = (fileUrl) => fileUrl.replace(/^https?:/, 'webcal:')

// ---------------------------------------------------------------- the words

export const CALENDAR_NAME = 'Formula One sessions — Lap Ledger'

/** Both renderers print this and the two links after it: /changes, and a season with a round to come. */
export const CALENDAR_NOTE =
  'The season can go in your own calendar: each session at its start time on your clock, and '
  + 'a round with no timetable here yet as its weekend.'

export const CALENDAR_SUBSCRIBE_TEXT = 'Subscribe in a calendar app'

export const CALENDAR_FILE_TEXT = 'f1.ics'

const describe = (sourcesUrl) =>
  'Session start times and race weekends as formula1.com announces them. '
  + `Sources and licences at ${sourcesUrl}. Unaffiliated with Formula One, the FIA or any team.`

const SESSION_NOTE = "A start time only: a session's length and any change on the day are not held."
const WEEKEND_NOTE = 'The weekend by its days: its session times are not held yet.'

// --------------------------------------------------------------- the format

/** A TEXT value: RFC 5545 3.3.11 escapes the backslash, the two separators and a line break. */
const text = (value) => String(value).replace(/[\\;,]/g, '\\$&').replace(/\r\n|\r|\n/g, '\\n')

/**
 * One content line, folded: no line over 75 octets, each continuation opening
 * with a space that counts as one of them. Octets and not characters, and
 * never inside a character, because the limit is on the encoded line.
 */
const fold = (line) => {
  const octets = (s) => new TextEncoder().encode(s).length
  const out = []
  let current = ''
  for (const character of line) {
    if (octets(current + character) > 75) {
      out.push(current)
      current = ' '
    }
    current += character
  }
  return [...out, current].join('\r\n')
}

/** "2026-03-06T01:30Z" as an iCalendar UTC instant, "20260306T013000Z". */
const instant = (startUtc) => {
  const at = Date.parse(startUtc)
  if (!Number.isFinite(at)) throw new Error(`calendar: ${startUtc} is not a start time`)
  return new Date(at).toISOString().replace(/[-:]|\.\d+/g, '')
}

/** "2027-03-14" as an iCalendar date, `plus` days on. */
const day = (iso, plus = 0) =>
  new Date(Date.parse(`${iso}T00:00Z`) + plus * 86400000).toISOString().slice(0, 10).replace(/-/g, '')

const place = (row) => [row.circuit, row.locality, row.country].filter(Boolean).join(', ')

/**
 * What an event says of itself: `races.note` first where the round has one,
 * since a condition on the race (a circuit still to be homologated) is lost
 * once the event is in somebody's calendar and the page it came from is not.
 */
const about = (row, note) => [row.note, note].filter(Boolean).join('\n')

const event = (row, { uid, when, title, note, stamp, raceUrl }) => [
  'BEGIN:VEVENT',
  `UID:${uid}@lapledger.org`,
  `DTSTAMP:${stamp}`,
  ...when,
  `SUMMARY:${text(title)}`,
  ...(place(row) ? [`LOCATION:${text(place(row))}`] : []),
  `DESCRIPTION:${text(`${about(row, note)}\n${raceUrl(row)}`)}`,
  `URL:${raceUrl(row)}`,
  // A calendar of things to watch, not of hours the reader is busy.
  'TRANSP:TRANSPARENT',
  'END:VEVENT',
]

/**
 * The whole file. `sessions` and `weekends` are the rows of the two queries in
 * queries/sessions.js, `built` the build's day, `raceUrl` a row's race page.
 *
 * DTSTAMP is the build's day and not a clock, so the file is a function of the
 * database like everything else here [D-01].
 */
export const seasonCalendar = ({ sessions, weekends, built, raceUrl, fileUrl, sourcesUrl }) => {
  const stamp = `${day(built)}T000000Z`
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Lap Ledger//lapledger.org//EN',
    'CALSCALE:GREGORIAN',
    // NAME, DESCRIPTION, SOURCE and REFRESH-INTERVAL are RFC 7986's; the X-
    // forms are what the apps that predate it read for the same three things.
    `NAME:${text(CALENDAR_NAME)}`,
    `X-WR-CALNAME:${text(CALENDAR_NAME)}`,
    `DESCRIPTION:${text(describe(sourcesUrl))}`,
    `X-WR-CALDESC:${text(describe(sourcesUrl))}`,
    `SOURCE;VALUE=URI:${fileUrl}`,
    'REFRESH-INTERVAL;VALUE=DURATION:P1D',
    'X-PUBLISHED-TTL:P1D',
    ...sessions.flatMap((row) =>
      event(row, {
        uid: `${row.year}-${row.gp_id}-${row.kind}`,
        when: [`DTSTART:${instant(row.start_utc)}`],
        title: `${row.name_used}: ${row.name}`,
        note: SESSION_NOTE,
        stamp,
        raceUrl,
      }),
    ),
    ...weekends.flatMap((row) =>
      event(row, {
        uid: `${row.year}-${row.gp_id}-weekend`,
        // DTEND is exclusive, so a weekend ending on the 14th ends "on" the 15th.
        when: [`DTSTART;VALUE=DATE:${day(row.first_day)}`, `DTEND;VALUE=DATE:${day(row.last_day, 1)}`],
        title: row.name_used,
        note: WEEKEND_NOTE,
        stamp,
        raceUrl,
      }),
    ),
    'END:VCALENDAR',
  ]
  return `${lines.map(fold).join('\r\n')}\r\n`
}
