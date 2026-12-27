import { ENTRY_NOTE_MARK, ENTRY_NOTE_SPOKEN, hasEntryNote } from '../queries/race.js'

/**
 * The mark on a row whose entry carries a note (DA-46), after the name in its
 * row header and spoken as where to look: a race's classification and a
 * driver's "Every entry" both draw it, over the footer that gives the reason.
 */
export default function EntryNoteMark({ row }) {
  if (!hasEntryNote(row)) return null
  return (
    <>
      {' '}
      <span aria-hidden="true">{ENTRY_NOTE_MARK}</span>
      <span className="sr-only">{ENTRY_NOTE_SPOKEN}</span>
    </>
  )
}
