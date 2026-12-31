import { FLAG_HEIGHT, FLAG_WIDTH, flagFile } from '../lib/flags.js'

/**
 * A nationality's flag, drawn before the country's name in a table cell
 * (AF-194). lib/flags.js says which code has one and whose drawing it is.
 *
 * Decoration: the name is always written beside it, so the alt is empty and a
 * screen reader reads the name once. A code with no flag - Rhodesia's, by
 * ruling - keeps an empty slot of the same width, so the names in the column
 * stay in line, as .livery-none does for a team with no colour.
 *
 * Lazy because the register can hold every driver's row at once, and a phone
 * hides the column.
 * scripts/prerender.js writes the same markup.
 */
export default function Flag({ code }) {
  const file = flagFile(code)
  if (!file) return <span className="flag flag-none" aria-hidden="true" />
  return (
    <img
      className="flag"
      src={`${import.meta.env.BASE_URL}${file}`}
      alt=""
      width={FLAG_WIDTH}
      height={FLAG_HEIGHT}
      loading="lazy"
      decoding="async"
    />
  )
}
