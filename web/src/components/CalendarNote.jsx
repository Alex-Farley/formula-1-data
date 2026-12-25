import {
  CALENDAR_FILE,
  CALENDAR_FILE_TEXT,
  CALENDAR_NOTE,
  CALENDAR_SUBSCRIBE_TEXT,
  subscribeUrl,
} from '../lib/calendar.js'

/**
 * The season's calendar, offered where a reader is looking at one (SD-28):
 * /changes, and a season page with a round still to run. The words are
 * lib/calendar.js's and scripts/prerender.js's calendarNote() prints the same.
 *
 * Two links because they do two things: the first subscribes, which needs an
 * absolute address, and the second is the file itself, for an app that asks
 * for an address to be pasted. Neither is a <Link>: no route serves them.
 */
export default function CalendarNote() {
  const file = `${import.meta.env.BASE_URL}${CALENDAR_FILE}`
  return (
    <p className="measure">
      {CALENDAR_NOTE} <a href={subscribeUrl(new URL(file, window.location.origin).href)}>{CALENDAR_SUBSCRIBE_TEXT}</a>, or
      give one the address of <a href={file}>{CALENDAR_FILE_TEXT}</a>.
    </p>
  )
}
