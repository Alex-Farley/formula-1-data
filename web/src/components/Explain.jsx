import { useState } from 'react'
import { staticExplanationOpen } from '../lib/handover.js'

/**
 * An explanation (AF-98; docs/design-system.md section 3, *Explanation*):
 * one line in place, and the rest of it one action away.
 *
 * Every word is an object the page's queries or lib module holds, so
 * scripts/prerender.js writes the same block from the same strings:
 *
 *   line  what a reader needs to read the thing beside it, OPEN_WORDS at most
 *   how   the disclosure's name, which says what it opens
 *   more  the full account
 *
 * `line` and `more` are props too, for a sentence with a link or a pill in
 * it. A disclosure rather than a tooltip: it opens on a tap, from the
 * keyboard and for a screen reader alike. A reader who opened it on the
 * static page finds it open in the app (lib/handover.js).
 */
export default function Explain({ text, line = text.line, more = text.more, className = 'note' }) {
  const [open, setOpen] = useState(() => staticExplanationOpen(text.how))
  return (
    <>
      <p className={className}>{line}</p>
      <details className="table-how explain" open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
        <summary>{text.how}</summary>
        <p>{more}</p>
      </details>
    </>
  )
}
