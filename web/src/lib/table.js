/**
 * A column that says the same thing on every row is not a column.
 *
 * Monza's 76 races carried "Italian Grand Prix" 76 times and an em dash under
 * *Layout* 76 times, two of five columns holding nothing a reader could use
 * (VD-29). The rule is the one queries/records.js already applied by hand to
 * the confidence tier: where every row shares a value, say it once above the
 * table and drop the column.
 *
 * Both renderers read this module - components/DataTable.jsx and
 * scripts/prerender.js - so the static table and the app's table lose the same
 * columns and print the same sentence, which is what smoke.mjs compares.
 *
 * A COLUMN DECLARES ITSELF, IN web/src/queries/*.
 *     The first version of this collapsed any column whose cells read alike
 *     and asked each renderer to protect its own: a React `render` in the app,
 *     an entry in prerender's `links` map. Those are two lists, and they are
 *     not the same list. The driver page's *Constructor* column has a render -
 *     the livery mark - and no link, so the static half collapsed it and the
 *     app could not: 32 driver pages shipped a nine-column table under a
 *     ten-column one, and the reader watched the table change shape as the
 *     database opened. `collapse: true` on the column itself is the one thing
 *     both halves read, so they cannot disagree.
 *
 *     It is a claim about the cell, and it is only true where the cell is its
 *     text: no link that differs row by row, no mark, no tag. It is also a
 *     claim about the value, because the sentence has to be readable on its
 *     own - "Pole - not established" under a season not yet run says the
 *     database is missing something, and an em dash on that column means the
 *     race has not happened. Declaring a column is a judgement, once, where
 *     the column is defined.
 */
import { EMPTY, label as humanise, text } from './format.js'

/**
 * A floor, because the rule is about noise and a short table has none: four
 * rows are read as one block, the repetition is visible for what it is, and a
 * reader moving between two driver pages should not find the second missing
 * the columns the first had over a coincidence. A one-row table would collapse
 * entirely.
 */
export const MIN_ROWS = 5

/** The string a column prints for a row: its own formatter, or the shared one. */
export const cellText = (column, row) =>
  column.text ? column.text(row[column.key], row) : text(row[column.key])

/**
 * Split a column list into the columns worth showing and the ones every row
 * agrees on, with the value each of those holds.
 *
 * Only a column whose spec says `collapse: true` is ever a candidate, and even
 * then only where every row prints the same cell.
 */
export function shared(columns, rows) {
  const none = { columns, shared: [] }
  if (rows.length < MIN_ROWS) return none
  const constant = columns.filter((column) => {
    if (column.collapse !== true) return false
    const first = cellText(column, rows[0])
    return rows.every((row) => cellText(column, row) === first)
  })
  // A table needs columns. Where collapsing would leave one, the table is
  // saying so little that a list of facts above an empty grid is worse than
  // the repetition, so nothing collapses.
  if (constant.length === 0 || columns.length - constant.length < 2) return none
  const dropped = new Set(constant)
  return {
    columns: columns.filter((column) => !dropped.has(column)),
    shared: constant.map((column) => ({ column, value: cellText(column, rows[0]) })),
  }
}

/**
 * The sentence above the table, as one string in both halves.
 *
 * An em dash in a cell means "not established"; in a sentence it has nothing
 * to be read against, so it is written out. `shared` only ever returns columns
 * whose cell is a plain string, which is why this can be a string and not a
 * node - the tier sentence in queries/records.js has to be two halves because
 * the app sets its value as a pill.
 */
export const sharedLine = (entries, count) =>
  `The same on all ${count.toLocaleString('en-GB')} rows: ${entries
    .map(({ column, value }) => `${column.label ?? humanise(column.key)} — ${value === EMPTY ? 'not established' : value}`)
    .join('; ')}.`

/**
 * Which columns a register shows (IA-23).
 *
 * A register's column list, in web/src/queries/*, is its FULL set. Two
 * smaller sets are declared on the columns themselves, so both renderers read
 * them from one place, as they read `collapse`:
 *
 *   `optional: true`  is in the full set and not the default. Neither renderer
 *                     draws it until a reader asks for it, so the static page
 *                     prints the default and the app opens on the same one.
 *   `phone: true`     is in the phone default, the three columns a register
 *                     opens on at `PHONE` width (IX-27, folded into IA-23). A
 *                     row header is always in it - it is the cell that says
 *                     which row this is, at any width - and a list that
 *                     declares no `phone` column has no phone set at all.
 *
 * The phone default is not a second column list: both renderers draw the
 * default and mark every column the phone set leaves out with `WIDE_ONLY`,
 * which app.css hides at the same width. So the static page and the app draw
 * one table, which is what smoke.mjs compares, and a phone that has not run a
 * line of script still opens on three columns rather than one and a fade.
 *
 * What a reader chooses is `?cols=`, the keys in the order the list declares
 * them (DataTable's AddressedTable), and a choice replaces both defaults at
 * every width: it is the table they asked for, and the one they can send.
 */

/**
 * Where a column's header points for the words its cells print (CD-09, IA-12).
 *
 * DNQ, NC, DSQ, PL: a classification prints the source's own code, and none
 * of them was defined anywhere on the site - the glossary was linked from
 * three places and from no page where one of its terms appeared. A column
 * that prints codes declares `glossary: '<category>'` in its queries module,
 * and its header carries a link to that category of the glossary, which
 * opens filtered to it. Both renderers read this, so the static header and
 * the app's link to the same place and name it the same way.
 *
 * The link has no text of its own: the stylesheet draws the mark, so the
 * header's text is still its label - which is what a reader copying the
 * table, and smoke.mjs comparing the two renderers, both read - and the
 * link's accessible name is `name` below.
 *
 * `header` is the header cell's own name, set as its aria-label. A column
 * header is named from everything inside it, link included, and a screen
 * reader announces that name on every cell it moves into: without this, each
 * row of a classification was read as "Pos The abbreviations in Pos, in the
 * glossary, 1".
 *
 * `first`: on a right-aligned column the mark goes before the label, so the
 * label's right edge stays over the figures it heads, in both renderers.
 *
 * A column declares `defines: '<the glossary's term>'` instead where its
 * LABEL is the word that needs one - Entries is not Starts, a chassis is not
 * a car - or where the term is what its table's rows ARE: a discrepancy, a
 * known gap (CD-47). Its mark opens the glossary on this database's
 * own terms, all of them, because each is defined against another.
 * tests/test_conventions.py refuses a term data/technical.py does not define.
 */
const DATABASE_TERMS = 'database'

export const glossaryKey = (column) => {
  const category = column.defines ? DATABASE_TERMS : column.glossary
  if (!category) return null
  return {
    to: `/reference/glossary?category=${encodeURIComponent(category)}`,
    name: column.defines
      ? `What “${column.defines.toLowerCase()}” means here, in the glossary`
      : `The abbreviations in ${column.label}, in the glossary`,
    header: column.label,
    first: column.align === 'num',
  }
}

/**
 * The width the phone default applies below: the tablet breakpoint, under
 * which the grid is four columns (tokens.css --bp-tablet). app.css says the
 * same query, and test/conventions.mjs holds both to the breakpoint tokens.
 */
export const PHONE = '(width < 768px)'

/** The class on a column the phone default leaves out. */
export const WIDE_ONLY = 'wide-only'

/**
 * The class on a row its table marks as its leader (VD-105): DataTable's
 * `leader` and prerender's option of the same name take a predicate from the
 * page's queries module and write this on every row it holds for, so a tie
 * at the top marks each of the rows tied. app.css draws it (docs/design-system.md
 * section 3, *Table*).
 */
export const LEADER = 'is-leader'

/** The columns a table opens on where nobody has chosen. */
export const defaultColumns = (columns) => columns.filter((column) => column.optional !== true)

/** Is this column in the phone default of the list it belongs to? */
export const onPhone = (column, columns) =>
  column.rowHeader === true || column.phone === true || !columns.some((c) => c.phone === true)

/**
 * The keys `?cols=` names, as the list's own columns in the list's own order,
 * or null where it names none this list has - a parameter the data does not
 * vouch for falls back, as a filter's does (`oneOf` in lib/urlstate.js). The
 * row headers are always in: a table whose rows nobody can tell apart is not
 * a choice this control offers.
 */
export function chosenColumns(columns, param) {
  if (!param) return null
  // Written with spaces (`+` in the address); a comma is read too, since
  // that is what a reader typing a list by hand reaches for.
  const asked = new Set(String(param).split(/[\s,]+/))
  const known = columns.filter((column) => column.ariaHidden !== true && asked.has(column.key))
  if (known.length === 0) return null
  return columns.filter((column) => column.rowHeader === true || known.includes(column))
}

/**
 * AN EXHAUSTIVE LIST OPENS ON ITS FIRST TEN (VD-69).
 *
 * At 1440 none of an entity page's first screen was table and 53-85% of its
 * height was: *Every win* was 9,844 px of Ferrari's 20,089, *Every entry*
 * 4,022 px of Verstappen's page. So a table that declares `fold` and holds
 * more than FOLD_OVER rows draws its first FOLD_TO and a disclosure for the
 * rest.
 *
 * Every row stays in the document, in both halves - the static page for the
 * reader and the crawler who never run the app, the app because the smoke
 * suite compares the two row for row - and the stylesheet hides the ones past
 * the fold while the disclosure is closed. The disclosure is a <details>,
 * which both halves write identically, so a reader without JavaScript opens it
 * as one with it does, from the keyboard, and a screen reader hears its
 * state. Sorting reorders the full set and the fold shows its first ten.
 *
 * The price: the browser's find-in-page does not reach a row the fold is
 * hiding, as it reached every row of the static page before. That is the
 * trade the item chose - a row is one press away and the page is a third of
 * its height - and the copy and download buttons still take every row.
 *
 * FOLD_TO IS IN app.css AS WELL, as `nth-child(n + 11)`: a selector cannot read
 * a constant, and web/test/conventions.mjs holds the two to one number.
 *
 * The threshold is a preference, not a measurement: a table of 25 is about two
 * screens at 1440, and a fold that hid five rows would cost a click to save
 * nothing.
 */
export const FOLD_OVER = 25
export const FOLD_TO = 10

/** Does a folding table of this many rows fold? */
export const folds = (count) => count > FOLD_OVER

/**
 * WHAT A FOLD'S ROWS ARE, NAMED ON ITS BUTTON (CD-52).
 *
 * A bare "Show all 74" under *Team-mates — 46 team-mates* could not be
 * squared by a reader: the rows are team-mates by season, and the button
 * counted those while the heading counted drivers. So every fold names its
 * unit, the same one its heading counts, and `fold` takes it in place of
 * `true` - in DataTable and in scripts/prerender.js alike, from this one map,
 * so the two halves print the same words. web/test/conventions.mjs refuses a
 * fold declared without one.
 */
export const FOLD_NOUN = {
  champions: 'champions',
  constructors: 'constructors',
  designs: 'designs',
  editions: 'editions',
  entrants: 'entrants',
  entries: 'entries',
  grandSlams: 'grand slams',
  practice: 'sessions',
  races: 'races',
  records: 'records',
  seasons: 'seasons',
  teamMates: 'team-mate seasons',
  winners: 'drivers',
  wins: 'wins',
}

/**
 * Is this a noun a fold may declare? The conventions scan reads the forms the
 * source uses; this holds whatever form a fold is written in, at the point
 * it is drawn - prerender.js refuses to build, DataTable logs an error the
 * smoke suite fails on.
 */
export const isFoldNoun = (fold) => Object.values(FOLD_NOUN).includes(fold)

/**
 * THE FOLD IS THE ONE REVEAL CONTROL, ON ANY TABLE OVER FOLD_OVER (VD-82).
 *
 * VD-69 folded the tables a page asked to have folded, and so a car's *Every
 * entry* (36 rows) showed in full while a driver's (51) folded, and a Grand
 * Prix's 78 editions paged behind a bordered "Show the remaining" (DP-06,
 * interaction critique I7). The rule is now the other way round: a table over
 * FOLD_OVER rows folds, naming its noun, unless it declares why not - one of
 * the reasons below, in DataTable's `unfolded` or prerender's option of the
 * same name, so the two halves read one list. A table that does neither is
 * refused: scripts/prerender.js stops the build, over every prerendered route,
 * and DataTable logs the error the smoke suite fails on.
 *
 * "Show the remaining N" survives only on a table that has opted out, where
 * the table is the page and opens on a page of rows rather than ten.
 */
export const UNFOLDED = {
  // The four registers, /seasons and the race index: the page IS the table,
  // and it opens on a page of rows (IA-08). DataTable reads `addressed` as
  // this reason, since an addressed table is a register by definition.
  register: 'register',
  // The table the page is for: a race's classification, its qualifying, its
  // sprint, its practice sheets and its pit order, and a season's calendar,
  // standings and grid. The row a reader came for is as often 18th as 1st
  // (PD-57), and ten of them would be a page that hides its own subject.
  subject: 'subject',
  // The reference lists - the glossary, the eras, /data's quality and sources,
  // /changes - which a reader filters or reads through: the list is the page.
  reference: 'reference',
  // A table that stands for a drawing the app makes whole: the numbers behind
  // a chart, behind a disclosure of their own in the app, and the static
  // page's table of the /cars gallery, which the app draws as cards.
  figure: 'figure',
  // The SQL console's result, which is the reader's own statement's.
  console: 'console',
}

/** Is this a reason a table may give for not folding? */
export const isUnfolded = (reason) => Object.values(UNFOLDED).includes(reason)

/**
 * A table of this many rows that declares neither a fold nor a reason: the
 * one both halves refuse. `null` when the table is in order, otherwise what
 * is wrong with it, for the error.
 */
export function foldFault(count, fold, unfolded) {
  if (fold && !isFoldNoun(fold)) return `fold ${String(fold)} is not a FOLD_NOUN value (CD-52)`
  if (unfolded && !isUnfolded(unfolded)) return `unfolded ${String(unfolded)} is not an UNFOLDED reason (VD-82)`
  if (fold && unfolded) return 'declares both a fold and a reason not to fold (VD-82)'
  if (!fold && !unfolded && folds(count)) {
    return `${count} rows, over ${FOLD_OVER}, with no fold and no UNFOLDED reason (VD-82)`
  }
  return null
}

/**
 * A TABLE'S STATE IN THE ADDRESS, KEYED BY ITS NAME (VD-82, IX-46).
 *
 * The registers keep their sort and their expansion in the address (IA-08);
 * an entity page's tables kept neither, so Back after opening *Every entry*
 * on /drivers/hamilton and following row 200 closed the fold and restored the
 * scroll against a page a tenth as tall, in the footer. One set of bare
 * parameters names one table, and a driver's page has seven, so each table
 * takes its name as a prefix: `?every-entry.all=1&every-entry.sort=year`.
 *
 * The name is the one both halves already give the table - the heading above
 * it, DataTable's `name` - so the key a reader sends is the heading they can
 * see, spelled the way an address can carry it.
 */
export const tableKey = (name) =>
  String(name ?? '')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')

/** The disclosure's two faces, closed and open, as both halves print them. */
export const foldMore = (count, noun) =>
  `Show all ${count.toLocaleString('en-GB')}${typeof noun === 'string' ? ` ${noun}` : ''}`
export const FOLD_LESS = `Show the first ${FOLD_TO}`

/**
 * COLUMN GROUPS (VD-106, DR-07).
 *
 * A wide reference table - a driver's seasons, a constructor's - ran its
 * figures as one flat row of heads, and nothing said which were the
 * qualifying's, which the races' and which the championship's. A column
 * declares `group: '<label>'` in its queries module, and both renderers write
 * a row of heads above the column heads: one `<th scope="colgroup">` over each
 * run of neighbouring columns that share a label, an empty cell over each run
 * that has none, and a `<colgroup>` for every run, so the scope has a group
 * of columns to refer to.
 *
 * The runs are read off the columns the table draws, after VD-29's collapse,
 * so a group whose columns all said one thing and were dropped is dropped
 * with them, and both halves lose the same heads. Null where no column
 * declares a group: the table has one row of heads, as it always had.
 *
 * Not with a phone set. The phone default hides columns by a class at a
 * width (WIDE_ONLY), and a span cannot follow it, so a list that declares
 * both is refused by both renderers rather than drawn with its groups
 * askew. `test/conventions.mjs` holds every declared list to it.
 */
export function groupRuns(columns) {
  if (!columns.some((column) => column.group)) return null
  const runs = []
  for (const column of columns) {
    const group = column.group ?? null
    const last = runs[runs.length - 1]
    if (last && last.group === group) last.span += 1
    else runs.push({ group, span: 1 })
  }
  return runs
}

/** Why a column list may not be drawn with groups, or null where it may. */
export const groupFault = (columns) =>
  columns.some((column) => column.group) && columns.some((column) => column.phone === true)
    ? `a column list declares both groups and a phone set: ${columns.map((c) => c.key).join(', ')}`
    : null
