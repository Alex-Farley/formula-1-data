/**
 * What the prerendered page was already showing, so the app does not take it
 * away again (IX-19).
 *
 * scripts/prerender.js writes every row of a register into the static page:
 * /drivers is 862 rows and /cars 1,153. The app then pages the same table at
 * 150, and main.jsx's handOver() removed the static page and put the app's in
 * its place — so at about thirteen seconds on a slow connection a reader
 * scrolled to row 700 was returned to a table that stopped at 150, with the
 * driver they were reading gone and nothing said. The handover is supposed to
 * be the page getting ABLE, not the page getting shorter.
 *
 * So the static tables are counted before they are removed, and DataTable
 * opens at least as many rows as the reader could already see. "Show the
 * remaining N" (IX-26) is what pages the table from there on, by the reader's
 * own hand rather than by an event they did not cause.
 *
 * A TABLE IS MATCHED BY ITS NAME, WHICH BOTH HALVES TAKE FROM ONE HEADING.
 *     The static half's <caption> is the heading above the table, written by
 *     nameTables() in scripts/prerender.js; the app's is DataTable's `name`,
 *     the enclosing Section's title or the page's own (AX-17). smoke.mjs
 *     already asserts the two are the same string, which is what makes it a
 *     key rather than a guess. Where they are not — a table the static half
 *     does not draw, two tables under one heading, a route with no static
 *     page at all — nothing matches and the table pages as it always did.
 */

/** One heading as one string, so " Drivers\n" and "Drivers" are one key. */
const key = (name) => String(name ?? '').replace(/\s+/g, ' ').trim()

/**
 * Everything this module remembers, in one Map that is never reassigned: the
 * route under ARRIVAL, and the rows each table drew under its name. A null
 * value is a name that named two tables.
 *
 * A MODULE-LEVEL `let` WOULD DO AS WELL (CR-40).
 *     This comment used to say the minifier had deleted the first version of
 *     this state, `let arrival` and `let drawn`, out of the built site. Built
 *     again from that commit (45440cc2) with its own lockfile, the bundle
 *     keeps both assignments, and that commit's CI passed the smoke
 *     assertions on the rows. Take out DataTable's call to staticRows(), the
 *     one reader, and the reported bundle is what comes out: the writes went
 *     because nothing read them. If one is missing from a bundle, look first
 *     for its reader.
 */
const ARRIVAL = Symbol('the route the static page was written for')
const drawn = new Map()
// The tables whose fold (VD-69) the reader had opened on the static page, by
// name.
const opened = new Set()
// The team-mates face-off's disclosure (VD-130), one to a page, in the same Set.
const FACE_FOLD = Symbol('the face-off disclosure')
const DISAGREEMENTS = Symbol("a race's folded disagreements")
// The explanations (AF-98) the reader had opened there, by the disclosure's name.
const explained = new Set()

/**
 * Count the static page's tables. Call this while it is still in the document
 * — main.jsx does, at boot — because by the time a DataTable has rows to draw
 * the database is ready and handOver() has already removed it.
 */
export function captureStaticTables() {
  if (typeof document === 'undefined') return
  const pre = document.getElementById('prerendered')
  if (!pre) return
  drawn.clear()
  opened.clear()
  explained.clear()
  drawn.set(ARRIVAL, location.pathname)
  for (const table of pre.querySelectorAll('table')) {
    const name = key(table.querySelector('caption')?.textContent)
    if (!name) continue
    // Two tables under one heading cannot be told apart by it, and seeding
    // the wrong one is worse than seeding neither.
    drawn.set(name, drawn.has(name) ? null : table.querySelectorAll('tbody tr').length)
  }
}

/**
 * The route the static page now in the document was written for.
 *
 * main.jsx's handover reads it rather than the route the app booted on,
 * because the static page can be swapped for another one's while the database
 * is still arriving (IX-37): the offset a reader has then belongs to the page
 * they were actually reading.
 */
export const staticArrival = () => drawn.get(ARRIVAL) ?? null

/**
 * How many rows the static page drew for the table of this name — 0 where it
 * drew none, and 0 once the reader has moved to another route, because the
 * page they are standing on is then the app's own and nothing was taken from
 * it. A query string is not another route: filtering a register is the
 * reader's own doing, and the rows they had stay available to them.
 */
export function staticRows(name) {
  const at = drawn.get(ARRIVAL)
  // Before `location` is touched at all, so this is inert under Node.
  if (at === undefined || location.pathname !== at) return 0
  return drawn.get(key(name)) ?? 0
}

/**
 * Which of the static page's folds (VD-69) the reader has opened, by table
 * name. Call this at the last moment the static page is in the document -
 * handOver() in main.jsx does, just before it removes it - and not at boot
 * with captureStaticTables(): every fold is written closed, and a reader opens
 * one while the database is still arriving, so a count taken at boot would
 * always find them shut. DataTable reads it on its first render, which comes
 * after the handover, because a table has no rows until the database is open.
 */
export function captureOpenFolds() {
  if (typeof document === 'undefined') return
  opened.clear()
  explained.clear()
  const pre = document.getElementById('prerendered')
  if (!pre) return
  for (const table of pre.querySelectorAll('table')) {
    const name = key(table.querySelector('caption')?.textContent)
    if (name && table.closest('.table-wrap')?.querySelector(':scope > details.table-fold')?.open) opened.add(name)
  }
  if (pre.querySelector('details.face-fold')?.open) opened.add(FACE_FOLD)
  if (pre.querySelector('aside.disagreement > details')?.open) opened.add(DISAGREEMENTS)
  for (const details of pre.querySelectorAll('details.explain[open]')) {
    explained.add(key(details.querySelector('summary')?.textContent))
  }
}

/**
 * Whether the reader opened this table's fold (VD-69) on the static page,
 * under the same rule as staticRows(): only on the route it was written for,
 * and never for a name that named two tables. A static page whose fold the
 * reader opened was showing every row, and the app does not close it on them
 * at the handover.
 */
export function staticOpen(name) {
  const at = drawn.get(ARRIVAL)
  if (at === undefined || location.pathname !== at) return false
  const named = key(name)
  return opened.has(named) && drawn.get(named) !== null
}

/**
 * Whether the reader opened the team-mates face-off's disclosure (VD-130) on
 * the static page, on the route it was written for, as staticOpen() reads a
 * fold: the blocks they were reading stay open at the handover.
 */
export function staticFaceFoldOpen() {
  const at = drawn.get(ARRIVAL)
  if (at === undefined || location.pathname !== at) return false
  return opened.has(FACE_FOLD)
}

/**
 * Whether the reader opened a race's folded disagreements (VD-131) on the
 * static page, on the route it was written for: the readings stay open at
 * the handover.
 */
export function staticDisagreementsOpen() {
  const at = drawn.get(ARRIVAL)
  if (at === undefined || location.pathname !== at) return false
  return opened.has(DISAGREEMENTS)
}

/**
 * Whether the reader opened this explanation (AF-98) on the static page, by
 * its disclosure's name, on the route it was written for: what they were
 * reading stays open at the handover.
 */
export function staticExplanationOpen(name) {
  const at = drawn.get(ARRIVAL)
  if (at === undefined || location.pathname !== at) return false
  return explained.has(key(name))
}

/**
 * The app's page has taken over (VD-79, DP-28): its h1 takes focus, and the
 * status region index.html keeps mounted says so, once.
 *
 * Focus fell to <body> at the handover on the driver, constructor and season
 * pages in six cold loads of six, because the h1 main.jsx reached for was not
 * there yet; and the last words a screen reader had were "Querying the
 * database…", from a region that then left the page. Called by main.jsx when
 * the two halves change places and by Page when its h1 arrives after that, so
 * whichever comes second finds the work done. Focus already somewhere in the
 * app - the reader's own, or this heading - is left where it is.
 */
const announced = new Set()

export function arrived(heading) {
  if (!heading?.isConnected || typeof document === 'undefined') return
  const active = document.activeElement
  if (active && active !== document.body && active.isConnected) return
  heading.focus({ preventScroll: true })
  if (announced.size) return
  announced.add(heading)
  const status = document.getElementById('page-status')
  if (status) status.textContent = handoverWords(heading.textContent)
}

/** The sentence the status region says at the handover. */
export const handoverWords = (headline) =>
  `${String(headline ?? '').replace(/\s+/g, ' ').trim()}: the page has finished loading.`
