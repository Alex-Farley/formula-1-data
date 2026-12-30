/**
 * One car's page: its queries and its three tables' columns, read by Car.jsx
 * and by scripts/prerender.js (PD-02, rung six).
 *
 * WHY THIS FILE EXISTS
 *     The static chassis page had a six-column "Every championship entry"
 *     from a grouped pass over race_entries, and the static curated-car
 *     page had no entries table at all; the app has "Every entry" with the
 *     driver, the grid, the result and the reason out, plus the variants of
 *     a multi-chassis design and the seasons whose results cannot be
 *     attributed. The definitions live here once.
 *
 * See queries/drivers.js for what a column's `text` is.
 */
import { finished, missing, number, result, span, text } from '../lib/format.js'
import { LABELS } from '../lib/site.js'
import { canShow } from '../lib/commons.js'

/**
 * Every chassis a page covers.
 *
 * An id usually names one chassis. Six of them name a CAR that no single
 * chassis shares an id with — `lotus-72` is the 72B, 72C, 72D and 72E — and
 * those pages have to cover the variants together, because no race entry is
 * ever attributed to `lotus-72` itself. Matching `car_id` only when no chassis
 * owns the id keeps every other page exactly as it was: `mclaren-mp4-4` names
 * both a car and a chassis, and resolves to the chassis.
 */
export const VARIANTS = `
  SELECT ch.*, k.name AS constructor, k.country AS constructor_country
    FROM chassis ch
    LEFT JOIN constructors k ON k.id = ch.constructor_id
   WHERE ch.id = ?1
      OR (ch.car_id = ?1 AND NOT EXISTS (SELECT 1 FROM chassis x WHERE x.id = ?1))
   ORDER BY ch.first_year, ch.id
`

/**
 * The curated car behind a page, with the two facts carAddress() and
 * carFacts() need: `family`, how many chassis name it as their design, and
 * `owned`, whether a chassis shares its id.
 */
export const CAR = `
  SELECT c.*,
         (SELECT COUNT(*) FROM chassis x WHERE x.car_id = c.id) AS family,
         EXISTS (SELECT 1 FROM chassis y WHERE y.id = c.id) AS owned
    FROM cars c
   WHERE c.id = (SELECT car_id FROM chassis WHERE id = ?) OR c.id = ?
   LIMIT 1
`

/**
 * ONE CAR, ONE ADDRESS (IA-06).
 *
 * Four curated cars are a single chassis under another id: `mercedes-w11` is
 * the chassis `mercedes-f1-w11` and nothing else. VARIANTS resolves both
 * addresses to that one chassis, so both draw the same page, and both named
 * themselves canonical and sat in the sitemap - two indexed records of one
 * object. The curated id is the subject: it is the address the gallery at
 * /cars links, and the one every car that shares its id with its chassis
 * (`mclaren-mp4-4`) already has. The chassis address still answers; it says
 * which page it is a copy of, and the sitemap lists only that one.
 *
 * A design of several variants is not a copy. `/cars/lotus-72b` is one of
 * the four chassis `/cars/lotus-72` covers, with its own entries and its own
 * specification, and stays its own subject; so does a variant beside a car
 * whose id a chassis owns (`ferrari-312t2` beside `ferrari-312t`).
 *
 * `id` is the address's own id and `car` the CAR row for it. Returns the
 * router path, which both renderers print as the canonical and cite.
 */
export const carAddress = (id, car) => `/cars/${wholeOfOneChassis(car) && car.id !== id ? car.id : id}`

/**
 * Whether the curated car is the whole of one chassis: one object, two rows.
 * Four are registered under another id (`mercedes-w11` is `mercedes-f1-w11`),
 * and only those have a second address, which carAddress() sends to the
 * car's; the rest share the car's id (`mclaren-mp4-4`), so their one address
 * is already the car's (IA-06, IA-29).
 */
export const wholeOfOneChassis = (car) => Boolean(car && car.family === 1)

/**
 * ONE PRECEDENCE, BOTH HALVES (IA-28, IA-29).
 *
 * Every field the page shows about what the car is, resolved from the two
 * rows it may have: `chassis`, the register's row the page is about, and
 * `car`, the curated row behind it. Car.jsx and the static half in
 * scripts/prerender.js both read the page's figures from here, so the two
 * halves of one address cannot print different engines again.
 *
 * Where the car is the whole of one chassis - under another id
 * (`mercedes-w11`, which is `mercedes-f1-w11`) or its own (`mclaren-mp4-4`)
 * - the two rows are one object, and every field is the chassis's where it
 * holds a value and the car's only where it does not: the maintainer's
 * ruling on IA-28, extended to every car of one chassis on IA-29. A figure
 * the two give differently is shown from the chassis and is on the record
 * beside it: build.py files it in `discrepancies` and the page shows both
 * readings. The power note goes with the power figure, so a figure is never
 * captioned by the other row's description of a different number. The
 * curated row's one `suspension` stands in only where the chassis has
 * neither end's.
 *
 * The designers are not a figure, and a car that shares its id with its
 * chassis keeps its curated list first, as it always has: the register's
 * list for `red-bull-rb19` is Honda's power-unit engineer alone, where the
 * car's article names a dozen people from Newey down, so chassis first
 * would put the wrong person on the page.
 *
 * Every other page - a design of several variants, or one of those variants
 * - keeps the precedence it had: the curated designers first, the engine,
 * brakes and tyres the chassis's before the design's, and the rest the
 * chassis's alone, because a variant of a design of several is its own
 * machine and the family's weight is not its weight.
 */
export function carFacts(chassis, car) {
  const whole = wholeOfOneChassis(car)
  const either = (field) => chassis?.[field] ?? car?.[field] ?? null
  const own = (field) => (whole ? either(field) : (chassis?.[field] ?? null))
  const powered = whole && missing(chassis?.power_bhp) ? car : chassis
  return {
    designers: whole && !car.owned ? either('designers') : (car?.designers ?? chassis?.designers ?? null),
    chassis_type: own('chassis_type'),
    susp_front: chassis?.susp_front ?? null,
    susp_rear: chassis?.susp_rear ?? null,
    suspension: whole && missing(chassis?.susp_front) && missing(chassis?.susp_rear) ? (car?.suspension ?? null) : null,
    brakes: either('brakes'),
    gearbox: own('gearbox'),
    gears: chassis?.gears ?? null,
    tyres: either('tyres'),
    fuel: chassis?.fuel ?? null,
    engine_name: either('engine_name'),
    engine_config: either('engine_config'),
    capacity_cc: either('capacity_cc'),
    aspiration: either('aspiration'),
    power_bhp: own('power_bhp'),
    power_note: whole ? (powered?.power_note ?? null) : either('power_note'),
    weight_kg: own('weight_kg'),
    wheelbase_mm: own('wheelbase_mm'),
    track_front_mm: own('track_front_mm'),
    track_rear_mm: own('track_rear_mm'),
  }
}

const unit = (value, suffix) => (value ? `${number(value)} ${suffix}` : null)

/**
 * The Specification section's two lists, from carFacts(): the chassis's
 * build and its engine, as label/value pairs of plain text, which Car.jsx
 * draws and the static half prints. A null is a figure nobody published.
 */
export const specificationFields = (facts) => ({
  chassis: [
    { label: 'Chassis', value: facts.chassis_type },
    // The curated row's one field in place of the two ends it has no figure for.
    ...(missing(facts.suspension)
      ? [
          { label: 'Front suspension', value: facts.susp_front },
          { label: 'Rear suspension', value: facts.susp_rear },
        ]
      : [{ label: 'Suspension', value: facts.suspension }]),
    { label: 'Brakes', value: facts.brakes },
    { label: 'Gearbox', value: facts.gearbox },
    { label: 'Gears', value: facts.gears },
    { label: 'Tyres', value: facts.tyres },
    { label: 'Fuel', value: facts.fuel },
  ],
  engine: [
    { label: 'Engine', value: facts.engine_name },
    { label: 'Configuration', value: facts.engine_config },
    { label: 'Capacity', value: unit(facts.capacity_cc, 'cc') },
    { label: 'Aspiration', value: facts.aspiration },
    { label: 'Power', value: unit(facts.power_bhp, 'bhp') },
    { label: 'Power note', value: facts.power_note },
    { label: 'Weight', value: facts.weight_kg ? `${facts.weight_kg} kg` : null },
    { label: 'Wheelbase', value: unit(facts.wheelbase_mm, 'mm') },
    { label: 'Track, front', value: unit(facts.track_front_mm, 'mm') },
    { label: 'Track, rear', value: unit(facts.track_rear_mm, 'mm') },
  ],
})

/**
 * Open disagreements filed against the curated car behind a page, found as
 * CAR finds the car - so the chassis address of a car that is one chassis
 * shows the same rows as the car's own - and those filed against a chassis
 * the page covers, found as VARIANTS finds them: a total the chassis's
 * article publishes below the race records' (DA-38). By the row's key, the
 * car's or the chassis's id, rather than its free-text subject; verify.py
 * holds every open `cars` or `chassis` row's key to its row and its subject
 * to that row's name. Args: [the address's id].
 */
export const CAR_DISAGREEMENTS = `
  SELECT d.id, d.field, d.status, d.status_note, d.assessment, d.stored_value, d.derived_value
    FROM discrepancies d
   WHERE d.status = 'open'
     AND ((d.tbl = 'cars'
           AND d.row_key = (SELECT id FROM cars
                             WHERE id = (SELECT car_id FROM chassis WHERE id = ?1) OR id = ?1
                             LIMIT 1))
       OR (d.tbl = 'chassis'
           AND d.row_key IN (SELECT ch.id FROM chassis ch
                              WHERE ch.id = ?1
                                 OR (ch.car_id = ?1
                                     AND NOT EXISTS (SELECT 1 FROM chassis x WHERE x.id = ?1)))))
   ORDER BY d.id
`

/**
 * The page's name, the h1 and the title in both renderers: the car's where
 * the page covers several variants, the chassis's otherwise. The static
 * curated page printed the car's always, so `/cars/mercedes-w11` opened on
 * "Mercedes F1 W11 EQ Performance" and the app then renamed it "Mercedes F1
 * W11" - and three more did the same (IA-06). Which of the two records names
 * the car better is a separate question; this is only the two halves of one
 * page agreeing on the answer the app already gives.
 */
export const carPageName = (variants, car) =>
  (variants.length > 1 ? car?.full_name : null) ||
  variants[0]?.full_name ||
  variants[0]?.name ||
  car?.full_name ||
  car?.designation

/**
 * Which `article_images` rows a car page shows, as one SQL condition: the
 * article route's, and a photograph from a Commons category (AF-42, route
 * 'category', confidence 'catalogued') only where the file's own name names
 * the chassis too (`name_matches = 1`) - the maintainer's ruling on AF-56.
 * A category says what a file is filed under, not what is in the frame; the
 * first harvest took an engine, a fuel tank, a logo and a crash photograph
 * from correctly named ones. The rest stay harvested, counted and unshown.
 * The home, sources and quality pages count the photographs through this,
 * so their figures are the set the car pages draw.
 */
export const ON_A_CAR_PAGE = "(route = 'article' OR (route = 'category' AND name_matches = 1))"

/**
 * The page's photographs: the article's, and a catalogued one for each
 * chassis the page covers - the set VARIANTS resolves - under the rule
 * above. The build keeps the two routes apart per chassis (a chassis with
 * an article has no category row), so the stronger route comes first, then
 * the file that names the car, then the file name, so that a tie breaks the
 * same way in both renderers.
 */
export const IMAGES = `
  SELECT * FROM article_images
   WHERE (route = 'article'
          AND (article = (SELECT article FROM chassis WHERE id = ?1)
            OR article = (SELECT article FROM chassis WHERE car_id = ?2 LIMIT 1)))
      OR (route = 'category' AND name_matches = 1
          AND chassis_id IN (
                SELECT id FROM chassis
                 WHERE id = ?1
                    OR (car_id = ?1 AND NOT EXISTS (SELECT 1 FROM chassis x WHERE x.id = ?1))))
   ORDER BY route = 'article' DESC, name_matches DESC, file_name
`

/** Entries for every chassis the page covers — the same set VARIANTS resolves; newest first. */
export const ENTRIES = `
  SELECT r.year, r.round, r.name_used, r.circuit_id, c.name AS circuit,
         e.driver_id, d.full_name AS driver, e.grid_text, e.grid,
         e.chassis_id, ch.name AS chassis,
         e.position_text, e.finish_position, e.status, e.fastest_lap, e.pole,
         o.path AS outline
    FROM race_entries e
    JOIN races r ON r.id = e.race_id
    LEFT JOIN circuits c ON c.id = r.circuit_id
    LEFT JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
    LEFT JOIN drivers d  ON d.id = e.driver_id
    LEFT JOIN chassis ch ON ch.id = e.chassis_id
   WHERE e.chassis_id IN (
           SELECT id FROM chassis
            WHERE id = ?1
               OR (car_id = ?1 AND NOT EXISTS (SELECT 1 FROM chassis x WHERE x.id = ?1))
         )
   ORDER BY r.year DESC, r.round DESC, e.id
`

export const SEASONS = `
  SELECT cs.year, cs.corroborated, cs.other_chassis
    FROM car_seasons cs
   WHERE cs.car_id = (SELECT car_id FROM chassis WHERE id = ?) OR cs.car_id = ?
   ORDER BY cs.year
`

/**
 * The registry entries behind the rows this page prints, for the citation's
 * second sentence (CD-46; site.js's behindThisPage says what it reads): every
 * chassis the page covers - VARIANTS' set - the curated car CAR finds, every
 * entry those chassis made and the race each was in, and for each season in
 * *Seasons that cannot be attributed* the claim its other chassis are read
 * from: build.py files the entry lists' reading in `claims`, as a race's note
 * is filed (RACE_SOURCES). A constructor's or a driver's name is a label, not
 * a fact this page states, and the photograph carries its own credit beside
 * it. Args: [the address's id].
 */
export const CAR_SOURCES = `
  SELECT s.source, s.redistributable, s.share_alike, s.attribution_required
    FROM source_registry s
   WHERE s.id IN (
           SELECT source_id FROM chassis
            WHERE id = ?1
               OR (car_id = ?1 AND NOT EXISTS (SELECT 1 FROM chassis x WHERE x.id = ?1))
     UNION SELECT source_id FROM cars
            WHERE id = (SELECT id FROM cars
                         WHERE id = (SELECT car_id FROM chassis WHERE id = ?1) OR id = ?1
                         LIMIT 1)
     UNION SELECT e.source_id FROM race_entries e
            WHERE e.chassis_id IN (
                    SELECT id FROM chassis
                     WHERE id = ?1
                        OR (car_id = ?1 AND NOT EXISTS (SELECT 1 FROM chassis x WHERE x.id = ?1)))
     UNION SELECT r.source_id FROM races r JOIN race_entries e ON e.race_id = r.id
            WHERE e.chassis_id IN (
                    SELECT id FROM chassis
                     WHERE id = ?1
                        OR (car_id = ?1 AND NOT EXISTS (SELECT 1 FROM chassis x WHERE x.id = ?1)))
     UNION SELECT c.source_id FROM claims c
             JOIN car_seasons cs ON c.tbl = 'car_seasons' AND c.field = 'other_chassis'
                                AND c.row_key = cs.car_id || '|' || cs.year
            WHERE cs.corroborated = 0
              AND (cs.car_id = (SELECT car_id FROM chassis WHERE id = ?1) OR cs.car_id = ?1))
   ORDER BY s.priority, s.id
`

/* ---------------------------------------------------------------- columns */

export const VARIANT_COLUMNS = [
  { key: 'name', rowHeader: true, label: 'Chassis', defines: 'Chassis' },
  { key: 'first_year', label: LABELS.seasons, align: 'num', text: (_, row) => span(row.first_year, row.last_year) },
  { key: 'engine_name', label: 'Engine', align: 'prose' },
  { key: 'power_bhp', label: 'Power (bhp)', align: 'num' },
  { key: 'wheelbase_mm', label: 'Wheelbase (mm)', align: 'num' },
  { key: 'races', label: 'Races', align: 'num' },
  { key: 'wins', label: 'Wins', align: 'num' },
]

/** Over the variants, in both renderers (AF-98). */
export const VARIANTS_NOTE =
  'A race entry names a variant, so the figures above are these rows added together. Each variant has a page of its own.'

export const VARIANTS_FOOTER =
  'Races and wins here belong to that particular variant. The published figure covers the whole car and is shown once, below.'

export const AMBIGUOUS_COLUMNS = [
  { key: 'year', rowHeader: true, label: 'Season', align: 'num', text: (year) => String(year) },
  { key: 'other_chassis', label: 'Also entered by this constructor', align: 'prose' },
]

export const AMBIGUOUS_FOOTER =
  'In these seasons the team ran more than one design and no source says which car raced which round, so the results are left unattributed rather than guessed.'

/**
 * The classified position — the source's own spelling first — or, for a
 * retirement, whatever it says. `result()` in lib/format.js is the one rule
 * for that; this only gives it a column's `(value, row)` signature, and the
 * value is the row's own `position_text`.
 */
export const entryResult = (_, row) => result(row)

/** "Finished" for a classified finisher with no status; the status; the em dash for neither. */
export const entryOut = (value, row) => (finished(value, row.finish_position) ? 'Finished' : text(value))

/** The columns of the entries table; the Chassis column only where the page covers several. */
export const entryColumns = (several) => [
  { key: 'year', rowHeader: true, label: 'Season', align: 'num', text: (year) => String(year) },
  { key: 'name_used', rowHeader: true, label: 'Grand Prix' },
  { key: 'driver', rowHeader: true, label: 'Driver' },
  ...(several ? [{ key: 'chassis', label: 'Chassis' }] : []),
  { key: 'grid_text', label: 'Grid', align: 'num' },
  { key: 'position_text', label: 'Result', align: 'num', text: entryResult, glossary: 'results' },
  { key: 'status', label: 'Out', text: entryOut },
]

/*
 * The two sections the static page had no heading for (VD-87): *Why it
 * mattered*, the curated car's three paragraphs, each opening on its label,
 * and *Specification*, named for the chassis where the page covers several,
 * with the sentence under its fields. Car.jsx and scripts/prerender.js both
 * read these.
 */
export const WHY_TITLE = 'Why it mattered'
export const WHY_PARAGRAPHS = [
  ['concept', 'The idea.'],
  ['innovations', 'New on this car.'],
  ['outcome', 'What it did.'],
]
export const specificationTitle = (several, chassis) => (several ? `Specification — ${chassis.name}` : 'Specification')
/** Under the fields (AF-98): `more` is in three parts around its link to the regulation limits. */
export const SPECIFICATION_NOTE = {
  line: 'A blank is a figure nobody published for this car.',
  how: 'Why a quoted figure can be missing here',
  more: [
    'Where several teams quote the same number in a season it is usually the rule they were all built to rather than a measurement, so it is kept with the ',
    'regulation limits',
    ' instead of here.',
  ],
}

/**
 * What the Specification section says where there is no specification (CD-37).
 *
 * 339 of the 1,153 chassis in the register have nothing in any of the
 * eighteen fields, and the section drew eighteen em dashes for them: eighteen
 * separate claims that nobody has established a figure, where the truth is
 * one claim about the car. The sentence replaces the fields rather than the
 * heading, so a reader who came looking for a specification is still told
 * where they are and what the answer is. Both renderers print it, and
 * where there is a specification both dash the fields nobody published
 * (VD-87).
 */
export const NO_SPECIFICATION =
  'No specification is published for this car: no chassis, engine, weight or dimension figure is ' +
  'on record for it.'

/** Whether any specification field holds a figure, and so whether to draw the fields at all. */
export const specified = (fields) => fields.some(({ value }) => !missing(value))

export const NO_ENTRIES =
  'No race entry here names this car. It may still have raced: usually its constructor ran several designs in a season and no source says which raced when.'

/**
 * What a car page counts from its rows: the seasons its variants raced, and
 * the wins, poles and fastest laps in its entries. One reading for the strip
 * and for the rest of Car.jsx, which prints the same span as the strip's
 * Seasons and sets its derived wins against the published figure.
 *
 * `raced` runs from the first variant's first season to the last season any
 * variant ran, a variant with no last season counting its first; a page
 * whose variants carry no season at all has [null, null], and the strip
 * then has no Seasons tile.
 */
export const carRecord = (variants, entries) => {
  const firsts = variants.map((v) => v.first_year).filter((y) => !missing(y))
  const lasts = variants.map((v) => v.last_year ?? v.first_year).filter((y) => !missing(y))
  return {
    raced: [firsts.length ? Math.min(...firsts) : null, lasts.length ? Math.max(...lasts) : null],
    wins: entries.filter((e) => e.finish_position === 1).length,
    poles: entries.filter((e) => e.pole === 1).length,
    fastest: entries.filter((e) => e.fastest_lap === 1).length,
  }
}

/**
 * The car's tiles, as both renderers draw them (VD-49): VARIANTS' rows, the
 * curated CAR row where there is one, and ENTRIES' rows.
 *
 * VD-28: the same two ranks the driver and constructor pages take, and the
 * same rule that a zero does not lead - most chassis in the register never
 * won, and a car page two clicks from a constructor page that ranks should
 * not be the one that does not.
 */
/**
 * The photograph that identifies a car, for its opening slot (VD-84), and
 * the rest for its photo strip. The first that can be shown whose file name
 * names the car: a file the build could not match to it (`name_matches` 0,
 * the `unchecked` mark) may be another car of the family, and the picture
 * of this thing is not the place to guess. None confirmed, and the slot is
 * empty, so the header keeps the width. The strip leaves out the one the
 * slot shows rather than drawing it twice. Both renderers call this.
 */
export const carPhotographs = (images) => {
  const shown = images.filter(canShow)
  const lead = shown.find((image) => image.name_matches === 1) ?? null
  return { lead, rest: shown.filter((image) => image !== lead) }
}

export const carStrip = (variants, car, entries) => {
  const { raced, wins, poles, fastest } = carRecord(variants, entries)
  return [
    { label: LABELS.seasons, value: raced[0] === null ? null : span(raced[0], raced[1]) },
    variants.length > 1 ? { label: 'Variants', value: number(variants.length) } : null,
    { label: LABELS.entries, value: number(entries.length) },
    { label: 'Wins', value: number(wins), lead: wins > 0 },
    { label: 'Poles', value: number(poles) },
    { label: 'Fastest laps', value: number(fastest) },
    car?.constructors_titles ? { label: "Constructors' titles", value: car.constructors_titles, lead: true } : null,
    car?.drivers_titles ? { label: "Drivers' titles", value: car.drivers_titles } : null,
  ].filter(Boolean)
}

/**
 * The car's published wins (CD-37): chassis.published_wins is the CAR's
 * figure, taken from the article the whole family shares, and it is
 * repeated verbatim on every variant row - all eleven multi-variant cars in
 * the register carry one distinct value across their variants. So it is
 * read once, never added up: summing the four Lotus 72 rows would claim the
 * 72 won sixty Grands Prix.
 */
export const publishedWins = (variants) =>
  variants.map((row) => row.published_wins).find((value) => !missing(value)) ?? null

/**
 * Where the wins counted from the race records and the article's figure
 * differ, both, and why neither is wrong - or null where they agree or no
 * figure is published. Both renderers print it, so a page whose strip says
 * "Wins 0" never stands alone beside an article that publishes sixteen.
 */
export const winsNote = (variants, entries) => {
  const published = publishedWins(variants)
  const { wins } = carRecord(variants, entries)
  if (missing(published) || published === wins) return null
  return {
    head: `${number(wins)} wins can be traced to ${variants.length > 1 ? 'this car' : 'this chassis'}; its article publishes ${number(published)}.`,
    body: 'Neither is wrong. A win counts here only where the entry list says which car the driver was in, and a team running two designs in a season does not always say. The unresolved seasons are listed below.',
  }
}
