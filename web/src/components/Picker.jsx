import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { find, prepare } from '../lib/search.js'

/** How many matches the list holds at once: a surname typed narrows it to a few. */
const SHOWN = 20

/**
 * A field that chooses one entry of a register by typing (IX-43).
 *
 * /compare's two pickers were native selects over the whole register,
 * ordered by full name. A select answers typing only by the start of
 * each label, so the four knighted drivers were found under S ("Sir Lewis
 * Hamilton"), and anyone else by scrolling or by knowing the exact first
 * name. This matches as the search palette does (lib/search.js `find`):
 * "hamilton" offers Sir Lewis before Duncan, "raikkonen" finds Räikkönen,
 * and a near spelling is offered when nothing is spelt as typed.
 *
 * The WAI-ARIA combobox with a list: focus stays on the field, which points
 * at the highlighted option with `aria-activedescendant`. ↑↓ move, ↵ or a
 * click chooses, Escape closes the list and puts the chosen name back.
 * Leaving the field without choosing puts the chosen name back too, so what
 * the field says is always what the address holds; leaving it emptied clears
 * the choice, which is the way back to none.
 *
 * `entries` are `{ key, label, meta, from_year, to_year, weight }`, the
 * palette's index rows: `meta` is shown beside the name, the span lets a
 * year typed find the careers that hold it, and `weight` puts the more
 * prominent of two equal matches first.
 */
export default function Picker({ value, onChange, entries, label, placeholder, noun }) {
  const index = useMemo(() => entries.map(prepare), [entries])
  const chosen = entries.find((entry) => entry.key === value)?.label ?? ''
  const [text, setText] = useState(chosen)
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const byKey = useRef(false)
  const id = useId()
  const listId = `${id}-list`
  const optionId = (i) => `${id}-option-${i}`

  // The address is the authority over the field: a choice that came from
  // somewhere else - a team-mate's link, Back - puts its name here.
  useEffect(() => {
    setText(chosen)
    setOpen(false)
  }, [chosen])

  const needle = text.trim()
  const { results, found } = useMemo(
    () => (open && needle ? find(index, needle, SHOWN) : { results: [], found: 'none' }),
    [index, needle, open],
  )
  const shown = results.length > 0

  // Keep the highlighted option in view when the arrow keys move it past the
  // edge of the list; not on hover, where the option is already in view.
  useEffect(() => {
    if (!byKey.current) return
    byKey.current = false
    document.getElementById(optionId(active))?.scrollIntoView({ block: 'nearest' })
  })

  const choose = (entry) => {
    setText(entry.label)
    setOpen(false)
    if (entry.key !== value) onChange(entry.key)
  }

  // Leaving or Escape: whatever was typed and not chosen gives way to the
  // choice the address holds, or, typed away to nothing, clears it.
  const settle = () => {
    setOpen(false)
    if (needle === '') {
      setText('')
      if (value) onChange('')
    } else {
      setText(chosen)
    }
  }

  const onKeyDown = (event) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      byKey.current = true
      if (!open) {
        setOpen(true)
        setActive(0)
      } else setActive((i) => Math.max(0, Math.min(i + 1, results.length - 1)))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      byKey.current = true
      setActive((i) => Math.max(i - 1, 0))
    } else if (event.key === 'Enter') {
      if (shown && results[active]) {
        event.preventDefault()
        choose(results[active])
      } else if (needle === '') settle()
    } else if (event.key === 'Escape' && open) {
      event.preventDefault()
      setOpen(false)
      setText(chosen)
    }
  }

  const status = !open || !needle
    ? ''
    : found === 'none'
      ? `No ${noun} answers to “${needle}”.`
      : found === 'near'
        ? `Nothing is spelt quite that way. ${results.length === 1 ? 'The nearest spelling' : `The ${results.length} nearest spellings`}.`
        : results.length === SHOWN
          ? `The ${SHOWN} closest matches.`
          : `${results.length} ${results.length === 1 ? 'match' : 'matches'}.`

  return (
    <div className="picker">
      <input
        type="text"
        className="field-input"
        role="combobox"
        aria-label={label}
        aria-autocomplete="list"
        aria-expanded={shown}
        aria-controls={listId}
        aria-activedescendant={shown ? optionId(active) : undefined}
        value={text}
        placeholder={placeholder}
        autoComplete="off"
        spellCheck="false"
        onChange={(event) => {
          setText(event.target.value)
          setOpen(true)
          setActive(0)
        }}
        onKeyDown={onKeyDown}
        onBlur={settle}
      />
      <span className="sr-only" role="status">
        {status}
      </span>
      {/* Pressing in the list would take focus off the field, and its blur
          would put the chosen name back before the click could choose. */}
      {/* biome-ignore lint/a11y/noStaticElementInteractions: not a control - it only keeps focus on the field, which the keyboard never leaves (IX-43, as AX-02) */}
      <div className="picker-list" hidden={!open || !needle} onMouseDown={(event) => event.preventDefault()}>
        {found !== 'exact' && needle && (
          <span className="picker-note" aria-hidden="true">
            {status}
          </span>
        )}
        {/* The WAI-ARIA combobox pattern with aria-activedescendant: focus
            stays on the field, so neither the list nor its options take it. */}
        {/* biome-ignore lint/a11y/noNoninteractiveElementToInteractiveRole: a listbox the field points into, per the combobox pattern (IX-43, as AX-02) */}
        <ul id={listId} role="listbox" aria-label={label}>
          {results.map((entry, i) => (
            // biome-ignore lint/a11y/useFocusableInteractive: reached by aria-activedescendant from the field, never by focus (IX-43, as AX-02)
            // biome-ignore lint/a11y/useKeyWithClickEvents: the field's own keys choose, as above
            <li
              key={entry.key}
              id={optionId(i)}
              // biome-ignore lint/a11y/noNoninteractiveElementToInteractiveRole: an option of that listbox (IX-43, as AX-02)
              role="option"
              aria-selected={i === active}
              data-active={i === active}
              onClick={() => choose(entry)}
              // The pointer takes the highlight only when it moves, so one
              // standing where an option has just rendered does not snap an
              // arrow key's highlight back to it (CR-58).
              onMouseMove={(event) => {
                if (event.movementX === 0 && event.movementY === 0) return
                if (active !== i) setActive(i)
              }}
            >
              <span>{entry.label}</span>
              {entry.meta && <span className="meta">{entry.meta}</span>}
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
