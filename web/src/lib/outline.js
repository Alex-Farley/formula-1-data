/**
 * The circuit outlines: F1DB's drawing of every layout the championship has
 * raced on (AF-03), in the words both renderers print.
 *
 * An outline is a DRAWING — a 500-unit box, no scale, no position, no
 * direction of travel — and a different fact from the OpenStreetMap trace in
 * circuit_geometry, which is measured, geo-referenced and exists only for a
 * layout still on the ground. The trace covers 25 circuits and can never
 * cover a historic layout; the outline covers all 160 layouts of every
 * circuit. Every shape the site draws is the outline, credited to F1DB beside
 * it; the trace is stated as figures, with its own credit (lib/trace.js).
 *
 * CC BY 4.0 like the rest of F1DB, so the path lives in f1.db — unlike the
 * ODbL trace — and the credit is the licence's one obligation: F1DB, and
 * Jules Roy, who drew them. Shared by the app and scripts/prerender.js so
 * the static page and the app draw and credit the same thing.
 */
import { span } from './format.js'

export const OUTLINE_VIEWBOX = '0 0 500 500'

/** Whose drawing it is and under what licence, for every credit below to carry. */
export const OUTLINE_BY = 'F1DB (CC BY 4.0), drawn by Jules Roy'

/** The credit line, in the footer and on /data/sources. */
export const OUTLINE_CREDIT = `Circuit outlines from ${OUTLINE_BY}`

/** The credit under a set of drawings - a strip, a grid - once for the set. */
export const OUTLINES_BY = `Outlines: ${OUTLINE_BY}.`

/**
 * F1DB's outline over a circuit's aerial photograph (AF-177), which replaced
 * the OpenStreetMap trace there (AF-174): the circuit's outline row placed on
 * this very file, as the path and the SVG transform that carries its 500-unit
 * box onto the photograph's stored frame (`width` x `height`), or null where
 * nothing is placed on it.
 *
 * Neither the drawing nor the photograph has coordinates, so the placing is
 * this project's own: points marked by eye on the track, each paired with a
 * point of this very drawing (its path's digest is checked), and the affine
 * build.py fits to the pairs and stores only once every point lies within
 * PHOTO_OUTLINE_TOLERANCE_PX of its pair (data/harvest.py). It is keyed to
 * the file it was marked on, and an outline placed on another file draws
 * nothing here — the photograph is shown plain. CommonsImage and
 * scripts/prerender.js's photograph() both draw what this returns, so the two
 * halves of the page draw the same line.
 */
export const photoOutline = (outlines, photograph) => {
  if (!photograph?.file_name || !photograph.width || !photograph.height) return null
  const row = outlines.find((o) => o.photo_transform && o.photo_file === photograph.file_name)
  if (!row) return null
  return {
    d: row.path,
    transform: `matrix(${JSON.parse(row.photo_transform).join(' ')})`,
    width: photograph.width,
    height: photograph.height,
  }
}

/**
 * The placed outline's credit, after the photograph's own (AF-177, as
 * approved on its mockup): whose drawing it is, under what licence, and that
 * it was placed by eye — a drawing laid over the photograph, not a survey of
 * it. Drawing over a CC BY-SA photograph modifies it, and this, with the alt,
 * is where that is stated.
 */
export const PHOTO_OUTLINE_BY = 'Layout drawn over the photograph: F1DB, CC BY 4.0, drawn by Jules Roy, placed by eye'

/**
 * Which of the two is whose, on /data/sources, where both are credited. It
 * was printed wherever a shape appeared; since AF-177 the site draws no
 * trace, so beside a drawing it told a reader about a line the page did not
 * show (CD-62).
 */
export const OUTLINE_RULE = 'The outline is F1DB’s, for every layout; the trace is OpenStreetMap’s, where it exists.'

/**
 * Printed under a GRID of outlines, where one card sits beside another and
 * invites the comparison it cannot answer (VD-44). Every path is fitted to
 * its own 500-unit box, so Silverstone's 1950 airfield perimeter is drawn
 * exactly as large as the circuit that replaced it, 27 % longer with ten more
 * corners. Nothing in the outline data can fix that — a drawing carries no
 * scale — so the page says so instead.
 */
export const OUTLINE_SCALE_NOTE =
  'Each outline is fitted to its own box, so these are not to scale: a longer layout is not drawn larger, ' +
  'and none of them carries a direction, a position or a start line.'

/**
 * The line that caveat leaves in place (AF-98), and the name of the
 * disclosure that holds the rest of it: one name, as a page has one grid of
 * outlines that needs it.
 */
export const OUTLINE_SCALE_LINE = 'These drawings are not to scale.'
export const OUTLINE_SCALE_HOW = 'What the drawings show'

/**
 * A circuit page's outlines, split into the one it leads with and the rest
 * (VD-37). The lead is the layout of the latest race that names one, run or
 * to come - the one a reader arriving today is looking for - and is drawn
 * large, because 42 of the 79 venues have only the one layout and a grid of
 * one drew it a sixth of the width it had. The rest keep the query's
 * chronological order. A tie goes to the later row; a row no race names
 * (`latest` NULL) leads only when nothing else can.
 */
export const leadOutline = (rows) => {
  if (!rows?.length) return { lead: null, rest: [] }
  let at = 0
  rows.forEach((row, i) => {
    if ((row.latest ?? -1) >= (rows[at].latest ?? -1)) at = i
  })
  return { lead: rows[at], rest: rows.filter((_, i) => i !== at) }
}

/**
 * The note over a circuit page's outlines: the scale caveat, where one is
 * drawn larger than the others why that one, and over a timeline why the
 * figures can differ. The large lead opens the page in its
 * slot since VD-84, beside the header or straight under the tiles, so the
 * note points there rather than at a drawing in its own section.
 */
export const OUTLINE_LEAD_NOTE = 'The drawing that opens the page is the latest layout raced or on the calendar here, not the longest.'
export const circuitOutlinesNote = (count, timeline = false) => ({
  line: timeline ? `${OUTLINE_SCALE_LINE} ${OUTLINE_FIGURES_LINE}` : OUTLINE_SCALE_LINE,
  how: OUTLINE_SCALE_HOW,
  more: [OUTLINE_SCALE_NOTE, count > 1 ? OUTLINE_LEAD_NOTE : null, timeline ? OUTLINE_FIGURES_NOTE : null].filter(Boolean).join(' '),
})

/** The sources page's paragraph: the credit, what it obliges, and what was changed. */
export const OUTLINES_NOTE = `${OUTLINE_CREDIT}. Carry that credit with any outline you take. Shown here in the site’s own ink at a constant stroke, otherwise as drawn. ${OUTLINE_RULE}`

/**
 * Under the register's grid of shapes, where one outline stands for a whole
 * circuit: the scale caveat a grid always needs (VD-44), and the credit
 * once for the set. Every card is F1DB's drawing under one licence on
 * one page, which is what CC BY 4.0 s.3(a)(2)'s "reasonable manner" means
 * here - the strip under a season's calendar credits its outlines the same
 * way, and a circuit's own page, where each card carries figures of its own,
 * credits them card by card.
 */
export const OUTLINE_REGISTER_NOTE = { line: `${OUTLINE_SCALE_LINE} ${OUTLINES_BY}`, how: OUTLINE_SCALE_HOW, more: OUTLINE_SCALE_NOTE }

/**
 * Over a circuit's timeline, where the register's length sits beside F1DB's
 * for the same layout and some circuits disagree (Silverstone 1952-74, 4.711
 * v 4.649 km; the Osterreichring, 12 v 16 and 18 turns). Each difference of
 * 10 metres or a turn is a discrepancies row (AF-05), and CIRCUIT_DISAGREEMENTS
 * (queries/circuit.js) puts the open ones over this section.
 */
export const OUTLINE_FIGURES_LINE = 'Each layout’s listed length is this register’s; the figures under its drawing are F1DB’s.'
export const OUTLINE_FIGURES_NOTE = 'The length listed with each layout is this register’s, from its own sources; the figures under its drawing are F1DB’s, and at some circuits the two disagree.'

/**
 * AF-07: a race page's "Layout raced", in both renderers - the register's
 * name for the layout and its figures, "Original long circuit · 7.96 km ·
 * 26 turns". Like the timeline's length above they are the register's, and
 * at the same circuits they differ from F1DB's under the race's
 * drawing (Interlagos 1973-80: 7.96 v 7.873 km), so RACE_LAYOUT_NOTE says
 * whose each is wherever both are on the page. Null where the round names
 * no layout, which both renderers drop and NO_LAYOUT_RECORDED explains.
 */
export const LAYOUT_RACED = 'Layout raced'
export const layoutRaced = (race) =>
  race.layout_name
    ? [race.layout_name, outlineFigures({ length_km: race.layout_km, turns: race.layout_turns })].filter(Boolean).join(' · ')
    : null
export const RACE_LAYOUT_NOTE =
  'The layout raced and its figures are this register’s, from its own sources; the figures under the race’s drawing are F1DB’s, and at some circuits the two disagree.'
export const raceLayoutNote = (race) =>
  race.outline &&
  outlineFigures({ length_km: race.layout_km, turns: race.layout_turns }) &&
  outlineFigures({ length_km: race.outline_km, turns: race.outline_turns })
    ? RACE_LAYOUT_NOTE
    : null

/**
 * Where the round names no layout. verify.py holds every race at a circuit
 * with a timeline inside it, so a round with none is at a circuit the
 * register has no timeline for, and the words say so of this one.
 */
export const NO_LAYOUT_RECORDED =
  'No layout is recorded for this round: this register has no layout timeline for the circuit, and a blank here is better than a guess.'

/**
 * Where a timeline row's drawing would be, when the row names no F1DB
 * outline. The row does the naming, so the words say the row lacks one -
 * at Marina Bay the drawings of those years are on the page, unnamed.
 */
export const NO_DRAWING = 'This row names no F1DB outline'

/**
 * The heading of an outline no timeline row names. What is missing is the
 * row naming it, not the years: at Spa and Marina Bay a row covers them and
 * names no drawing.
 */
export const NO_TIMELINE_ROW = 'No timeline row names this drawing'

/**
 * A timeline card's heading, in both renderers: the register's name for the
 * layout, or, for a drawing no row names, the words saying so and the years
 * it was raced. AX-26 took the years and the other facts out of a named
 * row's heading into layoutFacts' list; an unnamed drawing keeps its years,
 * after a comma, because the words alone are the same on every such card -
 * three at Marina Bay and at Spa - and a heading list of identical lines
 * tells a reader nothing. The strip over the rows (PD-60) prints the years
 * beside every name, and names an unnamed drawing in its own words, below.
 */
export const timelineName = (entry) => (entry.layout ? entry.layout.layout_name : `${NO_TIMELINE_ROW}, ${timelineYears(entry)}`)

/**
 * The same name in the strip over the rows, which draws nothing, so a
 * drawing no row names cannot be "this drawing" there.
 */
export const NOT_IN_TIMELINE = 'An F1DB layout no timeline row names'
export const timelineStripName = ({ layout }) => (layout ? layout.layout_name : NOT_IN_TIMELINE)
export const timelineYears = ({ layout, outline }) =>
  layout ? span(layout.from_year, layout.to_year) : span(outline.first_year, outline.last_year)

/**
 * AX-26: what a timeline card says under its heading, as a description list
 * - the heading names the layout and nothing else, where it once ran the
 * years, the length and the confidence pill into one accessible name with
 * no separator between them, and held the pill's link inside it.
 * The years always; the register's length and confidence only for a row of
 * the register, since a drawing no row names has neither - F1DB's figures
 * are under its drawing. A length the register does not hold is null, which
 * both renderers print as the em dash for not established.
 */
export const LAYOUT_FACT_LABELS = { years: 'Years', length: 'Length', confidence: 'Confidence' }
export const layoutFacts = (entry) => {
  const facts = [{ label: LAYOUT_FACT_LABELS.years, value: timelineYears(entry) }]
  if (!entry.layout) return facts
  const { length_km: length, confidence } = entry.layout
  return [
    ...facts,
    { label: LAYOUT_FACT_LABELS.length, value: length === null || length === undefined ? null : `${length} km` },
    { label: LAYOUT_FACT_LABELS.confidence, value: confidence ?? null },
  ]
}

/**
 * PD-60: the circuit page's layout history comes after its winners, as a
 * strip of the timeline's rows with the cards - each drawing, its figures
 * and the reason the layout changed - behind this disclosure. Nine cards at
 * Monza put "Most wins here" 4,600 px down a page a reader opens before a
 * race weekend to find out who wins there.
 */
export const LAYOUT_CARDS = 'Each layout with its drawing, and what changed'

/**
 * VD-83 (SD-41): the same disclosure at a circuit with no timeline, where
 * there is no history to tell, only the other drawings - behind it, closed,
 * so that winners come first on all 80 circuits and the grid of cards does
 * not stand between them and the races.
 */
export const otherLayouts = (n) => `${n} more layout${n === 1 ? '' : 's'}`

/** The count beside a circuit's layouts: the timeline's rows and the drawings, which need not agree. */
export const layoutsCount = (layouts, outlines) =>
  layouts.length ? `${layouts.length} in the timeline, ${outlines.length} drawn` : `${outlines.length}`

/**
 * A circuit's layout timeline and F1DB's outlines as one list (IX-32). They
 * were two sections - the drawings, then the register's rows - joined only by
 * a "drawn as monza-5" string the reader carried back up the page, and at
 * Monza they disagreed with nothing on screen saying so. Here each
 * circuit_layouts row carries the outline it names (`outline` null where it
 * names none, or names one this circuit has no outline for), and each outline
 * no row names is a row of its own with `layout` null. Neither side is
 * dropped or matched by guesswork: the only join is `f1db_layout_id`, and a
 * drawing two rows name (Monza's banked oval, 1955-56 and 1960-61) is drawn
 * beside both.
 *
 * In order of the row's first year - the register's `from_year`, or for an
 * unnamed outline the first completed race run on it - a year nobody holds
 * last, and a tie in the order given: the register's rows before the
 * outlines, each in its query's order.
 */
export const layoutTimeline = (layouts, outlines) => {
  const drawn = new Map((outlines ?? []).map((outline) => [outline.f1db_layout_id, outline]))
  const named = new Set((layouts ?? []).map((layout) => layout.f1db_layout_id).filter(Boolean))
  const at = (year) => (year === null || year === undefined ? Number.POSITIVE_INFINITY : year)
  return [
    ...(layouts ?? []).map((layout) => ({
      key: `layout-${layout.id}`,
      layout,
      outline: (layout.f1db_layout_id && drawn.get(layout.f1db_layout_id)) || null,
      year: layout.from_year,
    })),
    ...(outlines ?? [])
      .filter((outline) => !named.has(outline.f1db_layout_id))
      .map((outline) => ({ key: `outline-${outline.f1db_layout_id}`, layout: null, outline, year: outline.first_year })),
  ].sort((a, b) => (at(a.year) === at(b.year) ? 0 : at(a.year) < at(b.year) ? -1 : 1))
}

/** The accessible name of one outline: what it is, and which F1DB layout. */
export const outlineLabel = (circuit, layoutId) => `Outline of ${circuit ?? 'the circuit'}, F1DB layout ${layoutId}`

/**
 * A layout's figures — "5.793 km · 11 turns", or with a comma inside a
 * card's caption — or nothing where none is held. Under a drawing they are
 * F1DB's, not this register's: circuit_layouts holds the lengths this project
 * sourced, and outlineCredit says whose the card's are. layoutRaced formats
 * the register's own with it, and RACE_LAYOUT_NOTE says whose those are.
 */
export const outlineFigures = (row, between = ' · ') =>
  [
    row.length_km === null || row.length_km === undefined ? null : `${row.length_km} km`,
    row.turns === null || row.turns === undefined ? null : `${row.turns} ${row.turns === 1 ? 'turn' : 'turns'}`,
  ]
    .filter(Boolean)
    .join(between)

/**
 * The credit under one outline, and the figures' with it where the card
 * prints any: at some circuits with no layout timeline the length or the
 * turns in the tiles above is the register's and differs from F1DB's under
 * the drawing (Le Mans Bugatti, 4.422 v 4.185 km), and nothing else on the
 * page says whose the second one is.
 */
export const outlineCredit = (row) => `${row && outlineFigures(row) ? 'Outline and figures' : 'Outline'}: ${OUTLINE_BY}`

/**
 * What a circuit's layout is to a reader, in words: the one raced here now
 * and since when, or the years it was first and last raced. "First" and
 * "last" rather than a range, because a layout can go unused in between
 * (Monza's banked oval: 1955-56, then 1960-61). `current` is the query's
 * (OUTLINES in queries/circuit.js), and a layout only a coming race names has
 * no year to give.
 */
export const layoutInWords = ({ current, first_year: first, last_year: last, scheduled }) => {
  if (first === null || first === undefined) return scheduled ? 'On the calendar, not yet raced' : 'No race here names this layout'
  if (current) return `Current layout, raced since ${first}`
  return first === last ? `Raced in ${first}` : `First raced in ${first}, last in ${last}`
}

/** What a race's own drawing is, before the race and after it. */
export const RACE_LAYOUT_RAN = 'The layout this race ran'
export const RACE_LAYOUT_TO_RUN = 'The layout this race is to run'

/**
 * The caption under one outline (CD-62): what the layout is, in words, then
 * its length and turns. "Current layout, raced since 2010 · 5.891 km, 18
 * turns". F1DB's id for it, which a reader has no use for, is in the
 * drawing's accessible name and no longer here. outlineCredit follows it.
 */
const captioned = (words, row) => [words, outlineFigures(row, ', ')].filter(Boolean).join(' · ')
export const outlineCaption = (row) => captioned(layoutInWords(row), row)

/**
 * The figures of a race's drawing, as a race's row carries them, and its
 * caption: a race's card is one race's, so it has no years to give.
 */
export const raceOutline = (race) => ({ length_km: race.outline_km, turns: race.outline_turns })
export const raceOutlineCaption = (race) =>
  captioned(race.status === 'completed' ? RACE_LAYOUT_RAN : RACE_LAYOUT_TO_RUN, raceOutline(race))

/**
 * The state of each round for the season strip: `run`, `next` for the first
 * round still to run, `to-come` for the rest. From the database's status,
 * not the clock — a round is run when it carries a classification, and the
 * static page has no clock. STATE_WORDS is what a reader is told.
 */
export const RUN = 'run'
export const NEXT = 'next'
export const TO_COME = 'to-come'
export const STATE_WORDS = { [RUN]: 'run', [NEXT]: 'next', [TO_COME]: 'to come' }

export const roundStates = (calendar) => {
  let named = false
  return calendar.map((round) => {
    if (round.status === 'completed') return RUN
    if (named) return TO_COME
    named = true
    return NEXT
  })
}

/**
 * The name under a strip's thumbnail: "Australian" for the Australian Grand
 * Prix, "Europe" for the Grand Prix of Europe; a name without the words —
 * "Indianapolis 500" — stays as it is.
 */
export const roundShortName = (name) => {
  const full = String(name ?? '')
  if (/^Grand Prix of /.test(full)) return full.replace(/^Grand Prix of /, '')
  return full.replace(/ Grand Prix\b/, '').trim() || full
}

/** The strip's accessible name. */
export const stripLabel = (year) => `The ${year} calendar as circuit outlines`

/**
 * VD-104 (a): a race linked as a card of its own - an onward card - carries
 * the race's outline as its thumbnail, beside the name, the way the season
 * strip draws every round. A race named in a table's row, a chip or the
 * stepper does not (design-system.md §3, *The race thumbnail*). The band
 * credits the drawing once, under its cards, as the strip does; a band with
 * no drawing in it prints no credit.
 */
export const ONWARD_OUTLINE_NOTE = `${outlineCredit()}.`

/**
 * VD-104 (b): the circuits a driver won at, as small multiples - one card
 * per circuit, its drawing, its name, the wins there and each of them a link
 * to its race. `rows` are queries/driver.js WINS_AT's, one per win in date
 * order. A circuit's drawing is the layout of the latest win there that F1DB
 * draws, since a circuit raced on several layouts has more than one, and a
 * circuit where none is drawn keeps its card with an empty box. Most wins
 * first; a tie goes to the circuit won at most recently, which no two
 * circuits share, so the order is total.
 */
export const WON_AT_HEADING = 'Circuits won at'
export const wonAtCount = (circuits) => `${circuits.length} ${circuits.length === 1 ? 'circuit' : 'circuits'}`
export const winsAt = (n) => `${n} ${n === 1 ? 'win' : 'wins'}`
export const WON_AT_DRAWN = 'Each drawing is the layout of the latest win there that F1DB draws.'
export const WON_AT_NOTE = {
  line: `${OUTLINE_SCALE_LINE} ${OUTLINES_BY}`,
  how: OUTLINE_SCALE_HOW,
  more: `${WON_AT_DRAWN} ${OUTLINE_SCALE_NOTE}`,
}
export const wonAtLabel = (name) => `The circuits ${name} won at, most wins first`

export const wonAt = (rows) => {
  const byCircuit = new Map()
  ;(rows ?? []).forEach((row, at) => {
    const key = row.circuit_id ?? `race-${row.year}-${row.round}`
    const circuit = byCircuit.get(key) ?? { key, circuit_id: row.circuit_id, circuit: row.circuit, wins: [], outline: null, layoutId: null, last: -1 }
    circuit.wins.push({ year: row.year, round: row.round, name_used: row.name_used })
    if (row.outline) {
      circuit.outline = row.outline
      circuit.layoutId = row.f1db_layout_id
    }
    circuit.last = at
    byCircuit.set(key, circuit)
  })
  return [...byCircuit.values()].sort((a, b) => b.wins.length - a.wins.length || b.last - a.last)
}
