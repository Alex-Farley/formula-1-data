/**
 * The front end's conventions that a pattern can decide, decided by one.
 *
 * WHY THIS FILE EXISTS
 *     The frontend-reviewer checklist in .claude/agents/ has ten items. Four
 *     of them are answerable by reading the source with a regular expression,
 *     and until now a reviewer answered them by reading the source with a
 *     language model — at 40,000 to 130,000 tokens a pass, on every pull
 *     request, whether or not the diff went near them. Here they run in
 *     `npm run test:units`, in about a millisecond, and the checklist says
 *     they are taken so the review spends its attention on judgement.
 *
 *     The attribution check began life in smoke.mjs and moved here on
 *     2026-09-13 unchanged: it reads files, not pages, so it never needed
 *     the browser, and here a reviewer or an agent can run it alone.
 *
 * A rule with declared exceptions lists them here with the reason, the way
 * verify.py declares its deviations. A new site fails until it is declared.
 * The repository-level equivalents are in tests/test_conventions.py.
 *
 *     npm run test:units
 */
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

import { COLOURS } from '../src/lib/racingColours.js'
import { REFRESHES_NOTE, RELEASES } from '../src/lib/changes.js'
import { LAST_CHECKED } from '../src/lib/refresh.js'
import { REFRESHES } from '../src/lib/refreshes.js'
import { DOCUMENTS, FOOTER_PRIVACY, FOOTER_PRIVACY_LINK, IN_THIS_TAB, LABELS, REPLACED } from '../src/lib/site.js'
import { FOLD_NOUN, FOLD_TO, UNFOLDED, groupFault, groupRuns } from '../src/lib/table.js'
import { measurement } from '../scripts/measurement.js'
import { BEACON_ORIGIN, INLINE_HANDLERS, POLICY } from '../scripts/headers.js'
import {
  ACCENT_APART,
  accentsBySource,
  colourForEntry,
  liveryRibbon,
  deltaE,
  LIVERIES,
  LIVERY_ARTICLE,
  LIVERY_ERA,
  LIVERY_GAPS,
  LIVERY_LICENCE,
  liveryFor,
  liveryPair,
  liveryPrimary,
  liveryStyle,
  markStyleAttr,
  pairStyle,
  RECOGNITION,
  schemeGradient,
} from '../src/lib/liveries.js'
import { DatabaseSync } from 'node:sqlite'

const here = dirname(fileURLToPath(import.meta.url))
const web = join(here, '..')

function sourceFiles(dir, pattern = /\.(jsx?|mjs|css)$/) {
  return readdirSync(dir).flatMap((entry) => {
    const full = join(dir, entry)
    if (statSync(full).isDirectory()) return sourceFiles(full, pattern)
    return pattern.test(entry) ? [full] : []
  })
}
const rel = (file) => relative(web, file)
const read = (file) => readFileSync(file, 'utf8')

describe('one attribution rule (frontend-reviewer, item 1)', () => {
  // Anything that renders a Commons photograph must render its credit, and
  // must get that credit from the one shared rule.
  //
  // The first version of this said only CommonsImage may render an <img>.
  // That was too narrow, and merging main proved it: the cars gallery renders
  // its own <img> because its card puts the picture inside a link and the
  // credit below the body text, which a <figure> cannot express. The gallery
  // was not wrong to exist — it was wrong to write out its own credit line,
  // which it did WITHOUT the `credit` fallback, so an attributed photograph
  // would have read "photographer not recorded". Two answers to one licence
  // obligation is the actual defect, not two <img> tags.
  //
  // So the rule is: render a Commons file, import the shared credit. Checked
  // in the SOURCE because a rendered-page assertion only sees the pages it
  // visits, and the bypass would be on the one it does not.
  const SANCTIONED = [
    join(web, 'src', 'components', 'CommonsImage.jsx'),
    join(web, 'src', 'components', 'CommonsCredit.jsx'),
    join(web, 'src', 'lib', 'commons.js'),
  ]

  it('every surface showing a Commons photograph carries the shared credit', () => {
    const offenders = []
    for (const file of sourceFiles(join(web, 'src'), /\.jsx?$/)) {
      if (SANCTIONED.includes(file)) continue
      const text = read(file)
      const showsCommons = /\bthumbUrl\s*\(/.test(text) || /\bCommonsImage\b/.test(text)
      if (!showsCommons) {
        // A file with no Commons file in it may still not invent a credit.
        if (/photographer not recorded|licence not recorded/.test(text)) {
          offenders.push(`${rel(file)} writes its own credit line`)
        }
        continue
      }
      const credited = /\bCommonsImage\b/.test(text) || /\bCommonsCredit\b/.test(text)
      if (!credited) offenders.push(`${rel(file)} shows a Commons file with no shared credit`)
      if (/\bcanShow\b/.test(text) === false && /\bthumbUrl\s*\(/.test(text)) {
        offenders.push(`${rel(file)} shows a Commons file without checking canShow()`)
      }
    }
    assert.deepEqual(offenders, [], 'attribution can be bypassed')
  })

  // The scan above reads src/ only, and prerender.js is not in src/. It writes
  // its own <img> and its own caption because it emits HTML and CommonsImage is
  // a React component (PD-19) — which is exactly the shape the cars gallery had
  // when it grew a second answer to the licence question. So the static
  // renderer is held to the same rule by its own check: it may draw the figure
  // itself, it may not decide for itself who is credited or whether a file may
  // be shown.
  it('the static renderer takes the same rule from lib/commons.js', () => {
    const offenders = []
    for (const file of sourceFiles(join(web, 'scripts'), /\.m?js$/)) {
      const text = read(file)
      if (!/\bthumbUrl\s*\(/.test(text)) {
        if (/photographer not recorded|licence not recorded/.test(text)) {
          offenders.push(`${rel(file)} writes its own credit line`)
        }
        continue
      }
      if (!/\battribution\s*\(/.test(text)) {
        offenders.push(`${rel(file)} shows a Commons file without attribution()`)
      }
      if (!/\bcanShow\s*\(/.test(text)) {
        offenders.push(`${rel(file)} shows a Commons file without checking canShow()`)
      }
      if (!/from '\.\.\/src\/lib\/commons\.js'/.test(text)) {
        offenders.push(`${rel(file)} does not take the rule from src/lib/commons.js`)
      }
    }
    assert.deepEqual(offenders, [], 'attribution can be bypassed in the static renderer')
  })

  // VD-33 took the section from one page to four. The component is the whole
  // of the licence obligation on those four - the fail-closed filter, the
  // credit under every figure, the caveat - so a page that draws its own grid
  // is a page that has opted out of it without saying so. The static renderer
  // writes the same markup from its own function, for the reason the check
  // below this one exists: it emits HTML, and a React component cannot.
  it('one photographs section: no page writes its own grid', () => {
    const offenders = []
    const section = join(web, 'src', 'components', 'Photographs.jsx')
    for (const file of sourceFiles(join(web, 'src'), /\.jsx?$/)) {
      if (file === section) continue
      if (/photo-grid/.test(read(file))) offenders.push(`${rel(file)} draws its own photographs section`)
    }
    assert.deepEqual(offenders, [], 'the photographs section has more than one definition')
  })

  it('the shared rule falls back to `credit` where a file names no artist, as the build does', () => {
    // verify.py accepts `artist` OR `credit`; a surface reading only `artist`
    // captions an admitted row as anonymous, which is what the 1958 Hawthorn
    // photograph on Ferrari 246 F1 would have shown.
    const rule = read(join(web, 'src', 'lib', 'commons.js'))
    assert.ok(/image\?\.artist/.test(rule) && /image\?\.credit/.test(rule))
  })
})

describe('a NULL is "not established", never zero (frontend-reviewer, item 2)', () => {
  // A stored figure the database does not hold renders as an em dash, and
  // `?? 0` or `|| 0` is how it would silently become a number. Every site
  // below was read on 2026-09-13 and is a COUNT or a WEIGHT — a driver with
  // no wins has zero wins, a download has zero bytes so far — where zero is
  // the true value when nothing matches, and none of them touches a stored
  // fact. Each site is declared by the text of its line, trimmed, once per
  // line however many fallbacks it holds (CR-30): a per-file count let a
  // removed site pay for a new one, and a line changed in any way - another
  // fallback put on it included - is a new site. A new site anywhere fails
  // until it is added here with its reason, or written as `missing()`; a
  // declared line no file holds any more fails too, so the list cannot
  // outlive what it declares. A zero written as `0.0` or `0.` is read as a
  // zero; `?? 0.5` and the like fall back to a number that is not zero, and
  // are not.
  const DECLARED = new Map([
    // IA-03 moved the two sorts that pick an onward band's car and season out
    // of Constructor.jsx and Driver.jsx and into one module both renderers
    // read. Same eight comparisons, on two lines, same reason: every key is
    // a COUNT over the race records, where nothing matched IS zero - a design
    // with no win has no wins, not an unknown number of them - and none reads
    // a stored column.
    ['src/lib/wayfinding.js', [
      'sort keys over derived win, podium and race counts',
      [
        '[...bySeason].sort((a, b) => (b.wins ?? 0) - (a.wins ?? 0) || (b.podiums ?? 0) - (a.podiums ?? 0) || b.year - a.year)[0] ??',
        '[...designs].sort((a, b) => (b.wins ?? 0) - (a.wins ?? 0) || (b.races ?? 0) - (a.races ?? 0))[0] ?? null',
      ],
    ]],
    // PD-15 added six: entries, starts, the four results figures tested
    // together, recorded grids and retirements. Every one is a COUNT over
    // race_entries, where SUM and COUNT are NULL only when no row matched
    // and none-matched IS the zero - a driver with no entry has no start,
    // not an unknown number of them. None reads a stored column.
    // VD-73 moved the championship chart's ceiling here from Driver.jsx, with
    // the figure the static page draws too: a season with no position
    // raises no ceiling, and the axis runs to P10 at the least.
    ['src/queries/driver.js', [
      'derived career counts; seasons with an entry; PD-15 substitutes; a chart ceiling',
      [
        'const yMax = Math.max(10, ...standings.map((s) => s.position ?? 0))',
        'const entries = derived.entries ?? 0',
        'const starts = derived.starts ?? 0',
        '(figure) => (figure ?? 0) > 0,',
        "{ label: 'Wins', value: number(derived.wins ?? 0) },",
        "{ label: 'Podiums', value: number(derived.podiums ?? 0) },",
        "{ label: 'Poles', value: number(derived.poles ?? 0) },",
        "{ label: 'Fastest laps', value: number(derived.fastest_laps ?? 0) },",
        'const noGrid = derived.starts_without_grid ?? 0',
        'const noLaps = derived.starts_without_laps ?? 0',
        'const unnamed = derived.entries_without_constructor ?? 0',
        'value: number(derived.retirements ?? 0),',
        "note: (derived.retirements ?? 0) > 0 ? 'DNF' : undefined,",
        // biome-ignore lint/suspicious/noTemplateCurlyInString: a line of source quoted as text, its template included
        'const n = `${derived.seasons ?? 0} with an entry`',
      ],
    ]],
    // PD-43: /compare's careers table reads DERIVED, whose SUM of a
    // comparison is NULL only where no entry matched - a driver never
    // classified has no win - which is strip()'s reading above. One helper,
    // six figures; none reads a stored column.
    ['src/queries/compare.js', [
      'derived career counts, as queries/driver.js',
      [
        'const count = (value) => number(value ?? 0)',
      ],
    ]],
    ['src/data/worker.js', [
      'download progress in bytes',
      [
        "const declared = Number(response.headers.get('content-length')) || 0",
        'let total = declared || expected || 0',
        'if (loaded > total) total = ceiling || 0',
      ],
    ]],
    ['src/lib/search.js', [
      'a ranking weight',
      [
        'const prominence = Math.min(Number(entry.weight) || 0, 100) / 100',
      ],
    ]],
    // PD-30: how many of the cars one grid-to-flag figure draws carry each
    // three-letter abbreviation, counted as they are read; one not yet seen
    // has been seen by none.
    ['src/charts/gridFlag.js', [
      'drivers in one figure sharing an abbreviation',
      [
        'for (const entry of entries) if (entry.abbreviation) codes.set(entry.abbreviation, (codes.get(entry.abbreviation) ?? 0) + 1)',
      ],
    ]],
    // VD-123: a column's rounds still to run, which a datum carries only
    // where its season is part run; every other column has none ahead of
    // it. A count of a calendar's rows, never a stored figure.
    ['src/charts/columnChart.js', [
      "rounds still to run over a season's column",
      [
        'const y = linear(niceDomain(data.map((d) => d.value + (d.ahead ?? 0))), [height - M.bottom, M.top])',
      ],
    ]],
    // AF-134: the pit wave's stops on one lap, counted as the race's stops
    // are read; a lap no stop has been seen on has none so far. It counts
    // pit_stops rows, never reads a stored column as a figure.
    ['src/charts/stints.js', [
      'stops on one lap, in the pit wave',
      [
        'counts.set(lap, (counts.get(lap) ?? 0) + 1)',
      ],
    ]],
    // IX-19: how many rows the static page drew for a table of this name.
    // A name the static half does not hold - a table it never drew, or one
    // heading over two tables, which is dropped rather than guessed at -
    // drew none of them, and none IS the zero. It counts <tr> in a document,
    // never a stored column, and the table pages as it always did.
    ['src/lib/handover.js', [
      'rows a static table drew; a name it does not hold drew none',
      [
        'return drawn.get(key(name)) ?? 0',
      ],
    ]],
    // VD-87 moved it from Quality.jsx with the figure's rows, which the
    // static page prints too: a rung no row sits on is counted, and holds none.
    ['src/queries/quality.js', [
      'rows in a confidence class',
      [
        'const rows = mix.find((row) => row.confidence === name)?.n ?? 0',
      ],
    ]],
    ['src/pages/Data.jsx', [
      'sources in a licence class',
      [
        "<b>{number(classes[key] ?? 0)}</b> {classes[key] === 1 ? 'source' : 'sources'} — {meaning}",
      ],
    ]],
    // VD-49 moved the circuit's strip, and its one count with it, from
    // Circuit.jsx: v_circuits' seasons_used is a COUNT over the races held
    // there, and a venue with none was used in no season.
    ['src/queries/circuit.js', [
      'seasons a circuit was used, in its strip',
      [
        'note: seasonCount(circuit.seasons_used ?? 0),',
      ],
    ]],
    // CD-34: a constructor's Wins and Poles beside the published figure.
    // DERIVED's SUM over race_entries is NULL where the team has no entry
    // (rob-walker), and where every entry's finish position (for wins) or
    // pole flag (for poles) is NULL - some 30 teams that never classified.
    // Either way no entry compared true, and a team none of whose cars won
    // has no win.
    // The static page's description reads the same derived wins, and states
    // them only for a team with an entry, with no fallback (CD-11).
    // VD-49 moved the constructor's strip here from Constructor.jsx with its
    // four: seasons, wins, podiums and poles, each a COUNT over DERIVED's
    // race entries, where a team none of whose cars won has no win.
    ['src/queries/constructor.js', [
      "derived wins and poles in a constructor's record; the strip's derived career counts",
      [
        "['Wins', derivedAndPublished(derived.wins ?? 0, team.wins)],",
        "['Poles', derivedAndPublished(derived.poles ?? 0, team.poles)],",
        // biome-ignore lint/suspicious/noTemplateCurlyInString: a line of source quoted as text, its template included
        "note: `${derived.seasons ?? 0} ${derived.seasons === 1 ? 'season' : 'seasons'}`,",
        "{ label: 'Wins', value: number(derived.wins ?? 0), lead: Number(derived.wins) > 0 },",
        "{ label: 'Podiums', value: number(derived.podiums ?? 0) },",
        "{ label: 'Poles', value: number(derived.poles ?? 0) },",
      ],
    ]],
    ['scripts/prerender.js', [
      'sources in a licence class, the static copy of Data.jsx',
      [
        // biome-ignore lint/suspicious/noTemplateCurlyInString: a line of source quoted as text, its template included
        "['Redistributable', `${(classes.yes ?? 0).toLocaleString()} sources — their rows may be passed on under the licence shown beside them.`],",
        // biome-ignore lint/suspicious/noTemplateCurlyInString: a line of source quoted as text, its template included
        "['Facts only', `${(classes['facts-only'] ?? 0).toLocaleString()} sources — the facts are used; nothing is copied.`],",
        // biome-ignore lint/suspicious/noTemplateCurlyInString: a line of source quoted as text, its template included
        "['Not redistributable', `${(classes.no ?? 0).toLocaleString()} sources — on the register so the position is on record; no row may cite one.`],",
      ],
    ]],
    // AF-137: the countback's places, each a COUNT over race_entries in
    // PLACES, read only once every round run has its result. A place no row
    // holds is one nobody finished in, and none IS the zero; a running count
    // starts there too. Neither reads a stored column as a figure. AF-138's
    // clinch strip counts the same places, a round on.
    ['src/queries/season.js', [
      "Grand Prix places counted for the countback, the clinch strip's included (AF-138)",
      [
        'counts.get(p.id).set(p.place, (counts.get(p.id).get(p.place) ?? 0) + p.n)',
        'const at = (id, place) => tie.counts.get(id)?.get(place) ?? 0',
        'const at = (id, place) => tie.counts.get(id)?.get(place) ?? 0',
      ],
    ]],
  ])

  // A zero, `0`, `0.` or `0.0`, and not the first digit of another number:
  // `?? 0.5`, `|| 0x10`.
  const ZERO = /(?:\?\?|\|\|) 0(?:\.0*)?(?![\w.])/

  it('the zero-fallback pattern reads a zero and nothing else', () => {
    for (const site of ['a ?? 0', 'f(a ?? 0)', 'a || 0,', '(a ?? 0) - 1', 'a ?? 0.0', 'a || 0.', 'f(a ?? 0.00)', 'a ?? 0;']) {
      assert.ok(ZERO.test(site), site)
    }
    for (const site of ['a ?? 0.5', 'a ?? 0.05', 'a || 0x10', 'a ?? 01', 'a ?? 10', 'a ?? null']) assert.ok(!ZERO.test(site), site)
  })

  it('every zero fallback is a declared count or weight', () => {
    const undeclared = []
    const stale = []
    const read_ = new Set()
    for (const file of [...sourceFiles(join(web, 'src'), /\.jsx?$/), ...sourceFiles(join(web, 'scripts'), /\.m?js$/)]) {
      read_.add(rel(file))
      const left = [...(DECLARED.get(rel(file))?.[1] ?? [])]
      for (const line of read(file).split('\n').map((l) => l.trim())) {
        if (!ZERO.test(line)) continue
        const at = left.indexOf(line)
        if (at === -1) undeclared.push(`${rel(file)}: ${line}`)
        else left.splice(at, 1)
      }
      for (const line of left) stale.push(`${rel(file)}: ${line}`)
    }
    for (const name of DECLARED.keys()) if (!read_.has(name)) stale.push(`${name}: no such file is read`)
    assert.deepEqual(undeclared, [], 'a `?? 0` or `|| 0` on a line not declared above')
    assert.deepEqual(stale, [], 'a declared line that no file holds any more: take it out')
  })
})

describe('every declared table names its rows (AX-21)', () => {
  // A table with no row header is a column of values a screen reader cannot
  // place: reading down the Result column of a career, nothing says which
  // race each belongs to. A column list in web/src/queries is a table the app
  // and scripts/prerender.js both draw, so each one marks the column (or the
  // pair, a race being its season and its Grand Prix) that says which row
  // this is. The SQL console's result is not a declared list and has none.
  //
  // The column lists that are functions of their rows are called here with
  // the arguments that give their widest shape, and a new one fails until it
  // is added to BUILT with them.
  const BUILT = {
    entryColumns: [true],
    classificationColumns: [[{ grid_move: 3 }]],
    qualifyingColumns: [[{ q1: '1:20.000', distance_m: 3, grid_move: 3 }]],
    sprintQualifyingColumns: [[{ q1: '1:20.000', distance_m: 3 }]],
    practiceColumns: [[{ distance_m: 3 }]],
    recordColumns: [[]],
    careerColumns: ['Ayrton Senna', 'Alain Prost'],
    reachColumns: ['drivers'],
    clinchColumns: [10],
  }
  const modules = [
    ...readdirSync(join(web, 'src/queries')).map((entry) => join(web, 'src/queries', entry)),
    join(web, 'src/lib/changes.js'),
  ]

  it('each column list marks a row header, and never on a column taken out of the accessibility tree; its groups are runs', async () => {
    const unnamed = []
    const unbuilt = []
    const grouped = []
    for (const file of modules) {
      const module = await import(file)
      for (const [name, value] of Object.entries(module)) {
        let columns = null
        if (/_COLUMNS$/.test(name) && Array.isArray(value)) columns = value
        else if (/[a-z]Columns$/.test(name) && typeof value === 'function') {
          if (!Object.hasOwn(BUILT, name)) {
            unbuilt.push(`${rel(file)}: ${name}`)
            continue
          }
          columns = value(...BUILT[name])
        }
        if (!columns) continue
        const specs = columns.filter((column) => typeof column === 'object')
        const headers = specs.filter((column) => column.rowHeader === true)
        if (headers.length === 0) unnamed.push(`${rel(file)}: ${name} has no rowHeader column`)
        for (const column of headers) {
          if (column.ariaHidden) unnamed.push(`${rel(file)}: ${name}.${column.key} is a row header and aria-hidden`)
        }
        // Column groups (VD-106): never beside a phone set, which both
        // renderers refuse, and a label is one run of neighbours - the same
        // label twice is two heads that say one thing (lib/table.js groupRuns).
        const fault = groupFault(specs)
        if (fault) grouped.push(`${rel(file)}: ${name}: ${fault}`)
        const labels = (groupRuns(specs) ?? []).map((run) => run.group).filter(Boolean)
        for (const label of new Set(labels)) {
          if (labels.filter((l) => l === label).length > 1) grouped.push(`${rel(file)}: ${name}: the group "${label}" is split`)
        }
      }
    }
    assert.deepEqual(unbuilt, [], 'a column list built by a function: add it to BUILT with the arguments for its widest shape')
    assert.deepEqual(unnamed, [])
    assert.deepEqual(grouped, [], 'a column group is one run of neighbouring columns, on a list with no phone set')
  })
})

describe('display: contents is never a styled wrapper (frontend-reviewer, item 8)', () => {
  // The box tree looks right and selectors match the DOM, so `.fields > dd`
  // silently matches nothing. A keyed Fragment is the answer; a comment
  // saying so is allowed, a rule is not.
  it('no stylesheet or component uses it', () => {
    const uses = []
    for (const file of sourceFiles(join(web, 'src'))) {
      read(file).split('\n').forEach((line, i) => {
        const trimmed = line.trim()
        if (/^(\*|\/\/|\{\/\*|\/\*)/.test(trimmed)) return
        if (/display:\s*contents/.test(trimmed)) uses.push(`${rel(file)}:${i + 1}`)
      })
    }
    assert.deepEqual(uses, [])
  })
})

describe('the prerendered half and the app agree on the name (frontend-reviewer, item 6)', () => {
  // The site was F1 Verified Facts; the rename reached the app and not the
  // prerenderer, and every static title said the old name for a release.
  it('the old wordmark appears nowhere a reader or a crawler reads', () => {
    const stale = [...sourceFiles(join(web, 'src')), ...sourceFiles(join(web, 'scripts'), /\.m?js$/), join(web, 'index.html')]
      .filter((file) => read(file).includes('F1 Verified Facts'))
      .map(rel)
    assert.deepEqual(stale, [])
  })

  // SD-01 put three files from the repository root into what the site
  // publishes, and this check was scoped to web/ - so schema.sql arrived on
  // lapledger.org still headed with the old name, past the one test that
  // exists to catch that. What a reader reads is the rule, not where the
  // file happens to live, so the list the site publishes is read from the
  // same DOCUMENTS the two renderers link.
  //
  // DECLARED: meta.database_name still holds the old name inside f1.db. It
  // reaches f1_compat.json, which other things consume, so the rename stops
  // short of it deliberately - PM-22 (#165) carries that one, with its own
  // version bump. This check reads the served documents, not the database.
  it('nor in a document the site serves beside the data', () => {
    const stale = DOCUMENTS.map(([file]) => join(web, '..', file))
      .filter((file) => read(file).includes('F1 Verified Facts'))
      .map((file) => relative(join(web, '..'), file))
    assert.deepEqual(stale, [])
  })
})

describe('routing is path-based and prerendered (frontend-reviewer, item 10)', () => {
  // BrowserRouter, not HashRouter: a hash is never sent to a server, so under
  // HashRouter all 2,300 pages shared one URL, one title and one index entry.
  // prerender.js writes a real file at every path, which is what makes a deep
  // link resolve on a static host with no rewrite rule. A HashRouter coming
  // back would undo the crawlability the prerenderer exists for.
  it('App.jsx mounts a BrowserRouter and no HashRouter', () => {
    const app = read(join(web, 'src', 'App.jsx'))
    assert.ok(/<BrowserRouter\b/.test(app), 'App.jsx does not mount a BrowserRouter')
    assert.ok(!/<HashRouter\b|createHashRouter/.test(app), 'App.jsx mounts a HashRouter')
  })
})

describe('a racing colour is a pair, one per theme (VD-27)', () => {
  // The eight national racing colours were one hex each, and six of the eight
  // fell under 3:1 against the panel in one theme or the other - US blue at
  // 1.78:1 in dark, Belgian yellow at 2.38:1 in light - on the 3 px band that
  // is a register row's only identity mark. Each is now a --racing-* token in
  // tokens.css with a light and a dark value, one per theme block. This
  // measures every one against the surfaces the swatch sits on, in both
  // themes, so a retuned palette cannot quietly fail one of them again.
  const css = read(join(web, 'src', 'styles', 'tokens.css'))
  const blocks = {
    light: css.slice(0, css.indexOf('@media (prefers-color-scheme: dark)')),
    osDark: css.slice(css.indexOf('@media (prefers-color-scheme: dark)'), css.indexOf(":root[data-theme='dark']")),
    stampedDark: css.slice(css.indexOf(":root[data-theme='dark']")),
  }
  const tokens = (block) => Object.fromEntries([...block.matchAll(/--([a-z0-9-]+):\s*(#[0-9a-f]{6})\b/g)].map((m) => [m[1], m[2]]))
  const luminance = (hex) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    const lin = (c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
  }
  const contrast = (a, b) => {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
    return (hi + 0.05) / (lo + 0.05)
  }
  const racing = (block) => Object.entries(tokens(block)).filter(([name]) => name.startsWith('racing-'))

  it('every token racingColours.js names is defined in all three blocks, and the two dark blocks agree', () => {
    const named = Object.values(COLOURS).map((c) => c.token).sort()
    // Eight countries have an unambiguous colour; an emptied map and deleted
    // tokens would otherwise agree with each other and pass the rest of this.
    assert.ok(named.length >= 8, `racingColours.js names ${named.length} tokens, expected the eight`)
    assert.equal(new Set(named).size, named.length, 'two countries share a token')
    for (const [label, block] of Object.entries(blocks)) {
      assert.deepEqual(racing(block).map(([name]) => name).sort(), named, `${label} block`)
    }
    assert.deepEqual(racing(blocks.osDark), racing(blocks.stampedDark))
  })

  it('each light value clears 3:1 on --panel and --panel-sunk, each dark value on --panel and --panel-raised', () => {
    const failing = []
    const light = tokens(blocks.light)
    for (const [name, hex] of racing(blocks.light)) {
      for (const surface of ['panel', 'panel-sunk']) {
        const ratio = contrast(hex, light[surface])
        if (ratio < 3) failing.push(`light ${name} ${hex} on --${surface}: ${ratio.toFixed(2)}:1`)
      }
    }
    const dark = tokens(blocks.stampedDark)
    for (const [name, hex] of racing(blocks.stampedDark)) {
      for (const surface of ['panel', 'panel-raised']) {
        const ratio = contrast(hex, dark[surface])
        if (ratio < 3) failing.push(`dark ${name} ${hex} on --${surface}: ${ratio.toFixed(2)}:1`)
      }
    }
    assert.deepEqual(failing, [])
  })

  it('no swatch carries a hex of its own', () => {
    const offenders = sourceFiles(join(web, 'src'), /\.jsx?$/)
      .filter((file) => /colour\.hex\b/.test(read(file)))
      .map(rel)
    assert.deepEqual(offenders, [])
  })
})

describe('a livery is a sourced scheme drawn as itself, and every 2010+ constructor-season is placed (AF-04, AF-15, AF-16)', () => {
  // lib/liveries.js is the second colour map: a team's own colour for each
  // season from 2010, beside the national convention. Its header says what
  // is a fact (the named colour, read from a source) and what is not (the
  // hex, this palette's rendering). This holds the file to both halves:
  // every entry names its source and what it said, every mark's edge stays
  // perceivable where its fill is not, the pair a chart series wears still
  // clears the surfaces the national colours do, no two spans overlap,
  // every colour of a scheme declares whose choice it is (AF-15), and no two
  // teams on the same grid wear the same scheme,
  // and - against f1.db itself - every constructor-season with race entries
  // from 2010 is either coloured or declared a gap, never both, never
  // neither. A span that quietly covers a season nobody sourced, or a gap
  // that stays declared after someone fills it, fails here.
  const css = read(join(web, 'src', 'styles', 'tokens.css'))
  const blocks = {
    light: css.slice(0, css.indexOf('@media (prefers-color-scheme: dark)')),
    stampedDark: css.slice(css.indexOf(":root[data-theme='dark']")),
  }
  const tokens = (block) => Object.fromEntries([...block.matchAll(/--([a-z0-9-]+):\s*(#[0-9a-f]{6})\b/g)].map((m) => [m[1], m[2]]))
  const luminance = (hex) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    const lin = (c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
  }
  const contrast = (a, b) => {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
    return (hi + 0.05) / (lo + 0.05)
  }
  const HEX = /^#[0-9a-f]{6}$/

  it('every entry carries a constructor, a span from 2010, a name, a scheme and a pair, at least one https source, a paraphrase of what it states and whether each colour is the team\'s own word and its sources\' (AF-15)', () => {
    assert.ok(LIVERIES.length >= 50, `${LIVERIES.length} liveries; the map covered 168 constructor-seasons when it landed`)
    for (const l of LIVERIES) {
      const where = `${l.constructor} ${l.from}-${l.to}`
      assert.match(l.constructor, /^[a-z0-9-]+$/, where)
      assert.ok(Number.isInteger(l.from) && Number.isInteger(l.to) && l.from >= LIVERY_ERA && l.to >= l.from, `${where}: span`)
      assert.ok(typeof l.name === 'string' && l.name.trim().length > 1, `${where}: name`)
      for (const key of ['light', 'dark']) assert.match(l[key], HEX, `${where}: ${key}`)
      // A scheme is a primary and one or two accents, in that order. Each
      // colour says whose word its name is (`named`) and whether a cited
      // page states it at all (`sourced`); a colour the team itself names
      // cannot be one this project chose, so named implies sourced.
      assert.ok(Array.isArray(l.scheme) && l.scheme.length >= 1 && l.scheme.length <= 3, `${where}: scheme is a primary and up to two accents`)
      for (const c of l.scheme) {
        assert.ok(typeof c.name === 'string' && c.name.trim().length > 1, `${where}: scheme colour name`)
        assert.match(c.base, HEX, `${where}: ${c.name} base`)
        assert.equal(typeof c.named, 'boolean', `${where}: ${c.name} named`)
        assert.equal(typeof c.sourced, 'boolean', `${where}: ${c.name} sourced`)
        assert.ok(!(c.named && !c.sourced), `${where}: ${c.name} is the team's own word and unsourced`)
      }
      // The pair renders the MARK'S LEAD (AF-57), not the primary and not
      // some third colour: the lead survives untouched in whichever theme
      // already clears 3:1, and only the other is moved. A pair that matches
      // neither is a pair for some other colour.
      //
      // This is the check that was missing when AF-45 landed. AF-45 gave the
      // mark a recognition-led lead and left the pair on the primary, so
      // Mercedes' mark went Petronas green while its title-race line stayed
      // black - the same team, two colours, one page - and nothing failed.
      // Holding the pair to the lead means a recognition colour that moves
      // cannot leave the charts behind: the pair stops rendering the lead
      // and this fails until it is recomputed. The 3:1 floor those values
      // owe is measured below, and is the reason the pair exists at all.
      const lead = liveryPair(l).lead
      assert.ok(
        lead.base === l.light || lead.base === l.dark,
        `${where}: neither half of the pair ${l.light}/${l.dark} is the mark's lead ${lead.base} (${lead.name}), so one of them is a rendering of some other colour`,
      )
      assert.ok(Array.isArray(l.source) && l.source.length >= 1, `${where}: source`)
      for (const s of l.source) assert.match(s, /^https:\/\//, `${where}: source ${s}`)
      assert.ok(typeof l.says === 'string' && l.says.length > 20, `${where}: says`)
      // A paraphrase, never a quotation: the first draft put quotation marks
      // round wording the cited pages did not contain, and review found 41.
      assert.ok(!/["\u201c\u201d]/.test(l.says), `${where}: says carries a quotation mark - it is a paraphrase, not a quote`)
    }
  })

  it('a colour name renders one hex within a constructor: the palette renders a name, so one team cannot have two greys called Grey (AF-15)', () => {
    const seen = new Map()
    const clashes = []
    for (const l of LIVERIES)
      for (const c of l.scheme) {
        const key = `${l.constructor} ${c.name}`
        if (seen.has(key) && seen.get(key) !== c.base) clashes.push(`${key}: ${seen.get(key)} and ${c.base}`)
        seen.set(key, c.base)
      }
    assert.deepEqual(clashes, [])
  })

  it('no two constructors on the same grid wear the same scheme (AF-15)', () => {
    // The defect AF-15 names, stated so it cannot come back: Haas and
    // Racing Bulls were one colour each and the same one. This compares
    // schemes, which is what this file decides; the check below it now
    // compares the MARKS, because AF-17 made the mark draw the whole scheme
    // and two teams whose schemes differ no longer draw the same bar.
    const byYear = new Map()
    const clashes = []
    for (const l of LIVERIES) {
      const sig = l.scheme.map((c) => `${c.name} ${c.base}`).join(' / ')
      for (let y = l.from; y <= l.to; y++) {
        const grid = byYear.get(y) ?? new Map()
        if (grid.has(sig)) clashes.push(`${y}: ${grid.get(sig)} and ${l.constructor} are both ${sig}`)
        grid.set(sig, l.constructor)
        byYear.set(y, grid)
      }
    }
    assert.deepEqual(clashes, [])
  })

  it('no two constructors on the same grid draw the same mark (AF-17, AF-46)', () => {
    // What the check above became reachable as. The mark used to be the
    // primary alone, so two teams could differ in the file and be identical
    // on screen; it draws a pair now (AF-46), and this measures the style the
    // app and the prerenderer both write, so a mark that stops carrying its
    // accent fails here rather than going quietly grey-on-grey.
    //
    // Not every surface, and the difference matters: `.outline-strip .livery`
    // drops the gradient because a three-pixel bar has no room for bands, so
    // two winning constructors sharing a lead would still draw alike
    // there - and near-alike already happens: the navy leads of Red Bull and
    // AlphaTauri in 2020, and of Red Bull and Williams in 2012, are different
    // hexes a few delta E apart (#375). This checks what is HANDED to a mark, which is
    // the thing this file can decide; what each surface then does with it is
    // the stylesheet's, and the strip's exception is declared in it.
    const byYear = new Map()
    const clashes = []
    for (const l of LIVERIES) {
      const mark = markStyleAttr({ mark: pairStyle(liveryPair(l)) })
      for (let y = l.from; y <= l.to; y++) {
        const grid = byYear.get(y) ?? new Map()
        if (grid.has(mark)) clashes.push(`${y}: ${grid.get(mark)} and ${l.constructor} draw ${mark}`)
        grid.set(mark, l.constructor)
        byYear.set(y, grid)
      }
    }
    assert.deepEqual(clashes, [])
  })

  it('two marks on one grid differ by delta E 15 in their lead or their accent, but for the pairs declared here (AF-46)', () => {
    // Not being byte-identical is a weak promise: two navies 6 apart are
    // different strings and the same bar. AF-46 chose a two-colour mark on
    // the measurement that no 2026 pair is nearer than 26.3 in whichever of
    // lead and accent differs more; this holds every season to 15.
    //
    // Declared, with the reason: Red Bull and Toro Rosso 2010-2016 are navy
    // over red and navy over red. The third colour told them apart when a
    // mark drew the whole scheme, and a pair drops it (#375).
    const DECLARED = new Set(['red-bull/toro-rosso'])
    const years = new Map()
    for (const l of LIVERIES)
      for (let y = l.from; y <= l.to; y++) years.set(y, [...(years.get(y) ?? []), l])
    const failing = []
    const used = new Set()
    for (const [y, grid] of years)
      for (let i = 0; i < grid.length; i++)
        for (let j = i + 1; j < grid.length; j++) {
          const [a, b] = [liveryPair(grid[i]), liveryPair(grid[j])]
          const lead = deltaE(a.lead.base, b.lead.base)
          const accent = a.accent && b.accent ? deltaE(a.accent.base, b.accent.base) : a.accent || b.accent ? Infinity : 0
          if (Math.max(lead, accent) >= 15) continue
          const pair = [grid[i].constructor, grid[j].constructor].sort().join('/')
          if (DECLARED.has(pair)) used.add(pair)
          else failing.push(`${y}: ${pair} ${Math.max(lead, accent).toFixed(1)}`)
        }
    assert.deepEqual(failing, [])
    assert.deepEqual([...DECLARED].filter((p) => !used.has(p)), [], 'a declared pair no longer collides: take it off the list')
  })

  it('the recognition colours are the eleven decided, each one a colour its team has raced (AF-45)', () => {
    // One fact per constructor. Three moved on the maintainer's word, two
    // were confirmed where they stood, and the other six are the 2026
    // sourced primary - which this holds them to, so a relaunch that moves a
    // primary cannot quietly leave the recognition colour behind.
    const grid = LIVERIES.filter((l) => l.to === 2026).map((l) => l.constructor).sort()
    assert.deepEqual(Object.keys(RECOGNITION).sort(), grid, 'every 2026 constructor has one recognition colour, and nobody else')
    const moved = { mercedes: '#0f9c94', 'red-bull': '#1b2a5e', 'racing-bulls': '#2b4bd8' }
    for (const [team, rec] of Object.entries(RECOGNITION)) {
      if (moved[team]) assert.equal(rec.base, moved[team], team)
      else assert.equal(rec.base, liveryPrimary(liveryFor(team, 2026)).base, `${team}: not its 2026 primary`)
      assert.ok(
        LIVERIES.some((l) => l.constructor === team && l.scheme.some((c) => c.name === rec.name && c.base === rec.base)),
        `${team}: ${rec.name} ${rec.base} is not a colour any of its seasons carries`,
      )
    }
    // Racing Bulls' blue is the one this project picked rather than one a
    // maintainer named, and nothing else is.
    assert.deepEqual(
      Object.entries(RECOGNITION).filter(([, rec]) => rec.chosen).map(([team]) => team),
      ['racing-bulls'],
    )
  })

  it('a mark leads with the recognition colour where its season carries one, and draws exactly two (AF-45, AF-46)', () => {
    // The check AF-17 wrote said the SOURCED primary leads the mark. That
    // was true of the car and not of the team, and AF-45 moved it: the mark
    // leads with the colour the team is recognised by, drawn in the
    // season's own shade, and where the season never raced it the primary
    // leads unchanged. Two colours, not the scheme: the band draws all three.
    const failing = []
    const count = { leads: 0, lifted: 0, absent: 0 }
    for (const l of LIVERIES) {
      const where = `${l.constructor} ${l.from}`
      const { lead, accent, recognised } = liveryPair(l)
      const mark = pairStyle({ lead, accent })
      if (!l.scheme.includes(lead) || (accent && !l.scheme.includes(accent)))
        failing.push(`${where}: the pair draws a colour the scheme does not hold`)
      const rec = RECOGNITION[l.constructor]
      if (rec) {
        const nearest = Math.min(...l.scheme.map((c) => deltaE(c.base, rec.base)))
        if (recognised && deltaE(lead.base, rec.base) !== nearest) failing.push(`${where}: a nearer colour than ${lead.name} was passed over`)
        if (recognised) count[lead === l.scheme[0] ? 'leads' : 'lifted']++
        else count.absent++
      }
      if (!recognised && lead !== l.scheme[0]) failing.push(`${where}: an unrecognised mark does not lead with the primary`)
      if (mark['--livery'] !== lead.base) failing.push(`${where}: the ring is not mixed from the lead`)
      if (!accent) {
        if (l.scheme.length > 1 && l.scheme.some((c) => c !== lead && deltaE(c.base, lead.base) >= ACCENT_APART))
          failing.push(`${where}: an accent was available and not drawn`)
        if (mark['--livery-scheme']) failing.push(`${where}: a single colour drew a gradient`)
        continue
      }
      if (deltaE(accent.base, lead.base) < ACCENT_APART) failing.push(`${where}: the accent is the lead again`)
      const first = l.scheme.find((c) => c !== lead && deltaE(c.base, lead.base) >= ACCENT_APART)
      if (accent !== first) failing.push(`${where}: the accent is not the first colour standing`)
      const expected = `linear-gradient(to bottom, ${lead.base} 0 62.00%, ${accent.base} 62.00% 100.00%)`
      if (mark['--livery-scheme'] !== expected) failing.push(`${where}: the mark draws ${mark['--livery-scheme']}`)
    }
    assert.deepEqual(failing, [])
    // The figures #372 was decided on, over the 32 entries of the eleven
    // teams: fifteen already led with it, eight lift it, nine never raced it.
    assert.deepEqual(count, { leads: 15, lifted: 8, absent: 9 })
  })

  it('a mark says the team is recognised by its lead, and the band still says what the car raced in (AF-45)', () => {
    const failing = []
    for (const l of LIVERIES) {
      const where = `${l.constructor} ${l.from}`
      const colour = colourForEntry({ constructorId: l.constructor, country: null, year: l.from, team: 'T' })
      const { lead, recognised } = colour.pair
      if (!recognised) {
        if (!colour.title.includes(`T raced in ${l.from}`)) failing.push(`${where}: a primary-led mark does not say what the car raced in`)
        continue
      }
      if (/raced in/.test(colour.title)) failing.push(`${where}: a recognition-led mark says the car raced in it`)
      if (!colour.title.startsWith(`${lead.name} — the colour T is recognised by, which is this site's reading`))
        failing.push(`${where}: the tooltip does not say whose reading the recognition is`)
      // The second claim is the sources', and only where they make it.
      const own = RECOGNITION[l.constructor].chosen || !lead.sourced
      const sourced = /as its sources describe it|the name is the team's own/.test(colour.title)
      if (own && sourced) failing.push(`${where}: a colour this project picked borrows a source`)
      if (!own && !sourced) failing.push(`${where}: the tooltip drops the sourced fact that the livery carries it`)
      if (/the name is the team's own/.test(colour.title) !== (!own && lead.named))
        failing.push(`${where}: the tooltip says whose name it is wrongly`)
    }
    assert.deepEqual(failing, [])
    // The band sentences are driverBandNote() and constructorBandNote() in
    // liveries.js since VD-79, which the two pages and the static page read.
    const liveries = read(join(web, 'src', 'lib', 'liveries.js'))
    for (const [note, page] of [
      ['liveryRibbon', 'Constructor.jsx'],
      ['driverBandNote', 'Driver.jsx'],
    ]) {
      const from = liveries.slice(liveries.indexOf(`export function ${note}`))
      assert.match(from.slice(0, from.indexOf('\n}\n')), /raced in[ ,]/, `${note}: the band no longer says what the car raced in`)
      assert.match(read(join(web, 'src', 'pages', page)), new RegExp(`\\b${note}\\(`), `${page}: the band no longer reads ${note}()`)
    }
    // A constructor with no livery from 2010 keeps the band, in the convention.
    assert.match(read(join(web, 'src', 'pages', 'Constructor.jsx')), /\bconstructorBandNote\(/, 'Constructor.jsx: the band no longer reads constructorBandNote()')
  })

  it("a constructor's ribbon credits each Wikipedia article by title and link, with the licence, never as a bare host (AF-19)", () => {
    // The ruling on #301: the palette adapts the sponsorship liveries
    // article's tables, so CC BY-SA 4.0 is engaged and the credit names and
    // links the article with its licence. Every entry is drawn through the
    // real sentence builder, a ribbon of its first season since VD-115, so a
    // credit that drops one is caught.
    const wikipedia = (url) => /(^|\.)wikipedia\.org$/.test(new URL(url).hostname)
    const failing = []
    for (const l of LIVERIES) {
      const where = `${l.constructor} ${l.from}`
      const note = liveryRibbon({ id: l.constructor, name: 'Team', last_entry: l.to }, [l.from])?.note
      if (!Array.isArray(note)) {
        failing.push(`${where}: the sentence is not parts, so it cannot link`)
        continue
      }
      const links = note.filter((part) => typeof part !== 'string')
      const text = note.map((part) => (typeof part === 'string' ? part : part.text)).join('')
      for (const url of l.source.filter(wikipedia)) {
        const link = links.find((part) => part.href === url)
        if (!link?.text || /wikipedia\.org|_/.test(link.text)) failing.push(`${where}: ${url} is not linked by its title`)
      }
      for (const link of links)
        if (link.href === LIVERY_ARTICLE.href && link.text !== LIVERY_ARTICLE.text)
          failing.push(`${where}: the article is named ${link.text}, and /data calls it ${LIVERY_ARTICLE.text}`)
      const licensed = links.some((part) => part.href === LIVERY_LICENCE.href && part.text === LIVERY_LICENCE.text)
      if (licensed !== l.source.some(wikipedia))
        failing.push(`${where}: ${licensed ? 'the licence is credited with no article' : 'an article is credited without its licence'}`)
      if (/wikipedia\.org/.test(text)) failing.push(`${where}: a bare Wikipedia host - ${text}`)
      for (const url of l.source.filter((u) => !wikipedia(u)))
        if (!text.includes(new URL(url).hostname.replace(/^www\./, ''))) failing.push(`${where}: ${url} is not named`)
    }
    assert.deepEqual(failing, [])
    assert.ok(
      LIVERIES.some((l) => l.source.includes(LIVERY_ARTICLE.href)),
      'no entry cites the sponsorship liveries article, so this checks nothing the ruling was about',
    )
  })

  it('a band draws every colour of its scheme, primary first, and a scheme of one draws no gradient (AF-17)', () => {
    // The stops are hard and name the bases unchanged: a blended stop would
    // put a colour on screen that no source states, which is the objection
    // this file's header raises about hexes in the first place.
    const failing = []
    for (const l of LIVERIES) {
      const gradient = schemeGradient(l.scheme)
      if (l.scheme.length === 1) {
        if (gradient !== null) failing.push(`${l.constructor} ${l.from}: a scheme of one drew ${gradient}`)
        continue
      }
      if (!gradient) {
        failing.push(`${l.constructor} ${l.from}: ${l.scheme.length} colours and no gradient`)
        continue
      }
      for (const c of l.scheme)
        if (!gradient.includes(c.base)) failing.push(`${l.constructor} ${l.from}: ${c.name} ${c.base} is not drawn`)
      // The primary leads the BAND: the band says what the car raced in, in
      // the car's order. A mark's lead is the recognition colour, above.
      if (!gradient.startsWith(`linear-gradient(to bottom, ${liveryPrimary(l).base} 0 `))
        failing.push(`${l.constructor} ${l.from}: the primary does not lead the band`)
      if (!gradient.endsWith('100.00%)')) failing.push(`${l.constructor} ${l.from}: the last stop stops short of the edge`)
    }
    assert.deepEqual(failing, [])
  })

  it('a national colour is a scheme of one, and its mark carries no gradient (AF-17)', () => {
    // The convention painted a car one colour. An accent invented for it
    // would be a fact this project made up, which is the one thing the
    // database's own rules forbid everywhere else.
    const entry = colourForEntry({ constructorId: 'ferrari', country: 'Italy', year: 1955, team: 'Ferrari' })
    assert.equal(entry.kind, 'national')
    assert.equal(entry.scheme.length, 1)
    assert.deepEqual(Object.keys(entry.style), ['--livery'])
    assert.deepEqual(entry.mark, entry.style)
  })

  it('.livery paints the scheme over the primary, and the primary is still what the edge is mixed from (AF-17)', () => {
    const app = read(join(web, 'src', 'styles', 'app.css'))
    const rule = app.slice(app.indexOf('\n.livery {'), app.indexOf('\n.livery-none {'))
    assert.match(
      rule,
      /background-image:\s*var\(--livery-scheme,\s*none\)/,
      '.livery does not draw --livery-scheme: the mark is back to the primary alone',
    )
    // Order matters and a stylesheet will not say so: `background:` is a
    // shorthand and resets background-image, so the image must come after it.
    // The presence check first, because indexOf returns -1 for a shorthand
    // that is GONE and every index is greater than that - which would pass
    // this while a scheme-of-one mark painted nothing at all.
    assert.notEqual(rule.indexOf('background:'), -1, '.livery no longer sets the background shorthand')
    assert.ok(
      rule.indexOf('background-image:') > rule.indexOf('background:'),
      '.livery sets background-image before the background shorthand, which resets it',
    )
  })

  it('the prerenderer writes the mark from the same function the app does (AF-17)', () => {
    // The static strip spelled out `--livery:` itself, so a second property
    // reached the app alone. Both go through markStyleAttr now.
    const pre = read(join(web, 'scripts', 'prerender.js'))
    assert.ok(/markStyleAttr/.test(pre), 'prerender.js no longer uses markStyleAttr')
    assert.ok(
      !/style="--livery:/.test(pre),
      'prerender.js writes a livery property out by hand again; it will drift from the app',
    )
  })

  it('accentsBySource splits every accent by whether a page states it, and loses none (AF-15, AF-17)', () => {
    // The header's promise made mechanical: `sourced: false` marks a colour
    // this project added for recognition, and no surface may present one as
    // the team's own. A surface that names accents has to tell them apart,
    // and this is the split it has to use.
    const failing = []
    for (const l of LIVERIES) {
      const { sourced, chosen } = accentsBySource(l.scheme)
      const where = `${l.constructor} ${l.from}`
      if (sourced.length + chosen.length !== l.scheme.length - 1) failing.push(`${where}: an accent was dropped`)
      for (const c of sourced) if (!c.sourced) failing.push(`${where}: ${c.name} is unsourced and was called sourced`)
      for (const c of chosen) if (c.sourced) failing.push(`${where}: ${c.name} is sourced and was called this site's`)
      // The primary is never an accent: it is the colour the scheme is named
      // after and the one `claim` speaks for.
      for (const c of [...sourced, ...chosen])
        if (c === l.scheme[0]) failing.push(`${where}: the primary was listed as an accent`)
    }
    assert.deepEqual(failing, [])
    // It is not vacuously true: at least one entry has a colour this project
    // chose, or the check below has nothing to be about.
    assert.ok(
      LIVERIES.some((l) => accentsBySource(l.scheme).chosen.length > 0),
      'no livery has an unsourced accent, so nothing exercises the split',
    )
  })

  it('the one surface that names accents reads the split, and nothing else slices a scheme (AF-17)', () => {
    // AF-17 was the first surface ever to print an accent name, and its first
    // draft printed a colour this project chose under a sentence saying the
    // sources describe it. The bypass is slicing the scheme directly, so this
    // refuses that outside liveries.js itself.
    //
    // The band's words are bandWords() in liveries.js since VD-79, so that
    // the static page draws the same band: that function reads the split and
    // carries the clause, and the two renderers draw the band from it.
    const liveries = read(join(web, 'src', 'lib', 'liveries.js'))
    const words = liveries.slice(liveries.indexOf('export function bandWords'))
    const body = words.slice(0, words.indexOf('\n}\n'))
    assert.ok(/accentsBySource/.test(body), 'bandWords() no longer reads accentsBySource')
    assert.ok(/no page cited here states/.test(body), 'bandWords() names a colour this site chose without the clause saying so')
    for (const surface of [join(web, 'src', 'components', 'LiveryScheme.jsx'), join(web, 'scripts', 'prerender.js')]) {
      assert.ok(/\bbandWords\(/.test(read(surface)), `${rel(surface)} draws the livery band without bandWords()`)
    }
    // Both ways round: slicing the scheme, and liveryAccents(), which returns
    // the same list unsplit. It is the right export for a test reading the
    // raw data - test/units.mjs does - and the wrong one for a surface that
    // prints names, because it hands back the sourced and the chosen alike.
    const slicers = sourceFiles(join(web, 'src'), /\.jsx?$/)
      .filter((file) => rel(file) !== 'src/lib/liveries.js')
      .filter((file) => /\.scheme\.slice\(|\bliveryAccents\(/.test(read(file)))
      .map(rel)
    assert.deepEqual(slicers, [], 'a surface takes a scheme apart itself instead of going through accentsBySource')
  })

  it('no constructor has two entries for one season, and no gap overlaps an entry', () => {
    const seen = new Map()
    for (const l of LIVERIES)
      for (let y = l.from; y <= l.to; y++) {
        const key = `${l.constructor} ${y}`
        assert.ok(!seen.has(key), `${key} is in two entries: ${seen.get(key)} and ${l.name}`)
        seen.set(key, l.name)
      }
    for (const g of LIVERY_GAPS)
      for (let y = g.from; y <= g.to; y++) assert.ok(!seen.has(`${g.constructor} ${y}`), `${g.constructor} ${y} is both a gap and ${seen.get(`${g.constructor} ${y}`)}`)
  })

  it('the pair a chart series wears still clears 3:1: light on --panel and --panel-sunk, dark on --panel and --panel-raised', () => {
    // AF-16 took the moved pair off the mark and left it here, on the one
    // surface where a colour is told from its neighbour by colour alone.
    const light = tokens(blocks.light)
    const dark = tokens(blocks.stampedDark)
    const failing = []
    for (const l of LIVERIES) {
      for (const surface of ['panel', 'panel-sunk']) {
        const ratio = contrast(l.light, light[surface])
        if (ratio < 3) failing.push(`${l.constructor} ${l.from} light ${l.light} on --${surface}: ${ratio.toFixed(2)}:1`)
      }
      for (const surface of ['panel', 'panel-raised']) {
        const ratio = contrast(l.dark, dark[surface])
        if (ratio < 3) failing.push(`${l.constructor} ${l.from} dark ${l.dark} on --${surface}: ${ratio.toFixed(2)}:1`)
      }
    }
    assert.deepEqual(failing, [])
  })

  it('the second colour a team-mate wears is the mark\'s accent, cleared to 3:1 on the same surfaces and kept apart from the lead (VD-122, D-65)', () => {
    // The pair above renders the lead; `second` renders the accent the mark
    // draws beside it, for the team-mate on a driver's face-off. A second
    // that is some other colour, under 3:1, or so near the lead's pair that
    // the two bars read as one fails here. Where the accent cannot be kept
    // apart the entry says null, and every such entry is named below with
    // why, so a second cannot be dropped to get past this.
    const NO_SECOND = {
      'mclaren 2015': 'graphite grey and black, 1.3 apart in dark once the black is lifted to 3:1',
      'sauber 2013': 'dark grey and white, 9.6 apart in light once the white is darkened to 3:1',
    }
    const light = tokens(blocks.light)
    const dark = tokens(blocks.stampedDark)
    const failing = []
    const nulls = []
    for (const l of LIVERIES) {
      const where = `${l.constructor} ${l.from}`
      assert.ok('second' in l, `${where}: no second - a pair, or null and named in NO_SECOND`)
      if (l.second === null) {
        nulls.push(where)
        continue
      }
      for (const key of ['light', 'dark']) assert.match(l.second[key], HEX, `${where}: second.${key}`)
      const { accent } = liveryPair(l)
      assert.ok(accent, `${where}: a second with no accent to render`)
      if (l.second.light !== accent.base && l.second.dark !== accent.base)
        failing.push(`${where}: neither half of ${l.second.light}/${l.second.dark} is the accent ${accent.base} (${accent.name})`)
      for (const surface of ['panel', 'panel-sunk']) {
        const ratio = contrast(l.second.light, light[surface])
        if (ratio < 3) failing.push(`${where} second light ${l.second.light} on --${surface}: ${ratio.toFixed(2)}:1`)
      }
      for (const surface of ['panel', 'panel-raised']) {
        const ratio = contrast(l.second.dark, dark[surface])
        if (ratio < 3) failing.push(`${where} second dark ${l.second.dark} on --${surface}: ${ratio.toFixed(2)}:1`)
      }
      for (const theme of ['light', 'dark']) {
        const apart = deltaE(l.second[theme], l[theme])
        if (apart < ACCENT_APART) failing.push(`${where}: second ${theme} ${l.second[theme]} is ${apart.toFixed(1)} from the lead's ${l[theme]}`)
      }
    }
    assert.deepEqual(failing, [])
    assert.deepEqual(nulls, Object.keys(NO_SECOND), 'the entries with no second are exactly the ones named')
  })

  it('a mark after a word in a sentence takes .livery-prose, in the app and the static page alike (VD-45)', () => {
    // In a table cell nothing precedes the mark and .livery's right margin is
    // the gap to its name. In the home page's "Won by ... for <mark>Team"
    // a word space precedes it, and that margin left the bar nearer "for".
    const app = read(join(web, 'src', 'styles', 'app.css'))
    const step = (name) => Number(read(join(web, 'src', 'styles', 'tokens.css')).match(new RegExp(`--${name}:\\s*(\\d+)px`))?.[1])
    const margin = (selector, side) => {
      const start = app.indexOf(`\n${selector} {`)
      assert.notEqual(start, -1, `${selector} rule not found in app.css`)
      const rule = app.slice(start, app.indexOf('}', start))
      const token = rule.match(new RegExp(`margin-${side}:\\s*var\\(--(space-\\d)\\)`))?.[1]
      assert.ok(token, `${selector} sets no margin-${side} from the spacing scale`)
      return step(token)
    }
    const table = margin('.livery', 'right')
    const after = margin('.livery-prose', 'right')
    const before = margin('.livery-prose', 'left')
    assert.ok(after < table, `.livery-prose's right margin (${after}px) is not smaller than .livery's (${table}px)`)
    assert.ok(before >= after, `.livery-prose's left margin (${before}px) is smaller than its right (${after}px): the mark leans to the word before it`)
    const home = read(join(web, 'src', 'pages', 'Home.jsx'))
    // The mark and its name ride in one .livery-prose-pair, so a line cannot
    // break between them and leave the bar at the end of "...for".
    assert.match(
      home,
      /\{WON_FOR\}\s*<span className="livery-prose-pair">\s*<LiveryMark colour=\{winnerColour\} prose \/>/,
      'Home.jsx draws the mark after WON_FOR without `prose`, or outside a .livery-prose-pair',
    )
    const pre = read(join(web, 'scripts', 'prerender.js'))
    assert.match(
      pre,
      /\$\{esc\(WON_FOR\)\}<span class="livery-prose-pair">\$\{liveryMark\(winner, true\)\}/,
      'prerender.js draws the mark after WON_FOR without `prose`, or outside a .livery-prose-pair',
    )
    const pair = app.slice(app.indexOf('\n.livery-prose-pair {'), app.indexOf('}', app.indexOf('\n.livery-prose-pair {')))
    assert.match(pair, /white-space:\s*nowrap/, '.livery-prose-pair no longer holds the mark to its name')
    // And the name inside it still wraps, or a long one would run off a phone.
    const inner = app.slice(app.indexOf('\n.livery-prose-pair > * {'), app.indexOf('}', app.indexOf('\n.livery-prose-pair > * {')))
    assert.match(inner, /white-space:\s*normal/, "a .livery-prose-pair's name no longer wraps: a long one would overflow a phone")
    assert.match(pre, /prose\s*\?\s*`<i class="livery livery-prose"/, 'prerender.js liveryMark no longer writes .livery-prose for `prose`')
    assert.match(read(join(web, 'src', 'components', 'LiveryMark.jsx')), /prose \? \(\s*<i className="livery livery-prose"/, 'LiveryMark no longer draws .livery-prose for `prose`')
  })

  it('the mark draws the primary unmoved, and its derived edge clears 2:1 on every surface it sits on (AF-16)', () => {
    // What replaced the lightness shift. The fill is now the primary's base,
    // whatever it measures against the panel, because the mark sits beside
    // the name it never replaces. The shape is carried by a ring app.css
    // mixes from the fill and the theme's ink - so it vanishes into a mid
    // colour and outlines one the panel has swallowed. This is the check the
    // fill's 3:1 became: the same mix, measured against the same four
    // surfaces, at the floor a hairline needs to be seen at all.
    const app = read(join(web, 'src', 'styles', 'app.css'))
    const rule = app.slice(app.indexOf('\n.livery {'), app.indexOf('\n.livery-none {'))
    assert.ok(rule.length > 0, '.livery rule not found in app.css')
    assert.ok(
      /background:\s*var\(--livery,/.test(rule),
      '.livery no longer paints --livery: the mark must draw the colour it is given',
    )
    assert.ok(
      !/--livery:\s*var\(--livery-light\)/.test(rule),
      '.livery maps --livery to the moved pair again: AF-16 is that the mark draws the colour itself',
    )
    // The mix takes var(--livery) with NO fallback on purpose: with no colour
    // there is nothing to mix, --livery-edge is invalid and box-shadow falls
    // back to none, so the register's placeholder grey is not ringed.
    const mix = rule.match(/--livery-edge:\s*color-mix\(in srgb, var\(--livery\)\s*(\d+)%, var\(--ink\)\);/)
    assert.ok(mix, '.livery carries no --livery-edge mixed from a fallback-free var(--livery) and --ink; a white fill on a white panel would have no shape, or a placeholder would gain one')
    assert.match(rule, /box-shadow:[^;]*var\(--livery-edge\)/, '.livery does not draw --livery-edge')
    const share = Number(mix[1]) / 100
    const blend = (a, b) =>
      `#${[1, 3, 5]
        .map((i) => Math.round(parseInt(a.slice(i, i + 2), 16) * share + parseInt(b.slice(i, i + 2), 16) * (1 - share)).toString(16).padStart(2, '0'))
        .join('')}`
    const light = tokens(blocks.light)
    const dark = tokens(blocks.stampedDark)
    // Every surface a mark actually sits on, which is more than the fill's
    // 3:1 used to measure: the constructor page's band is on --bg, and a
    // mark under a calendar round is on --stage.
    const themes = [
      ['light', light.ink, ['bg', 'stage', 'panel', 'panel-sunk'], light],
      ['dark', dark.ink, ['bg', 'stage', 'panel', 'panel-raised'], dark],
    ]
    const failing = []
    for (const l of LIVERIES) {
      // The band rings the primary; a mark rings its lead (AF-45), which is
      // not always the primary.
      for (const base of new Set([l.scheme[0].base, liveryPair(l).lead.base]))
        for (const [theme, ink, surfaces, t] of themes)
          for (const surface of surfaces) {
            const ratio = contrast(blend(base, ink), t[surface])
            if (ratio < 2) failing.push(`${l.constructor} ${l.from} ${theme} edge of ${base} on --${surface}: ${ratio.toFixed(2)}:1`)
          }
    }
    assert.deepEqual(failing, [])
  })

  it('a mark is given the primary unmoved, and only a chart surface is given the pair (AF-16, AF-17)', () => {
    // The other half of AF-16, and the half the stylesheet cannot guard: a
    // liveryStyle() that handed back l.light would put the contrast-shifted
    // value on every mark again - papaya as #d66c00 - with the CSS above
    // still passing, because the CSS only says what it does with what it is
    // given.
    //
    // AF-17 added a second property, so this can no longer be an equality
    // against one key. What it asserts instead is the thing AF-16 decided:
    // --livery is the primary's base exactly, and the MOVED value - whichever
    // of the pair is not the lead's base - appears nowhere in what a mark is
    // handed, the gradient's stops included.
    //
    // Against the LEAD's base since AF-57, because that is what the pair
    // renders. The unmoved half now equals the lead, which a mark is
    // supposed to draw and a band may hold in its gradient; the moved half
    // is a value no scheme contains, so finding it on a mark is still
    // exactly the regression AF-16 decided against.
    for (const l of LIVERIES) {
      const where = `${l.constructor} ${l.from}-${l.to}`
      const base = liveryPrimary(l).base
      const leadBase = liveryPair(l).lead.base
      const colour = colourForEntry({ constructorId: l.constructor, country: null, year: l.from, team: l.constructor })
      assert.equal(colour.base, base, `${where}: colourForEntry base`)
      assert.equal(colour.mark['--livery'], colour.pair.lead.base, `${where}: colourForEntry mark does not lead with the pair`)
      for (const [what, style, lead] of [
        ['liveryStyle', liveryStyle(l), base],
        ['colourForEntry style', colour.style, base],
        ['colourForEntry mark', colour.mark, colour.pair.lead.base],
      ]) {
        assert.equal(style['--livery'], lead, `${where}: ${what} does not hand the element its lead's base unmoved`)
        assert.deepEqual(
          Object.keys(style).filter((k) => k !== '--livery' && k !== '--livery-scheme'),
          [],
          `${where}: ${what} carries a property a mark has no rule for`,
        )
        const written = Object.values(style).join(' ')
        for (const moved of [l.light, l.dark])
          if (moved !== leadBase)
            assert.ok(!written.includes(moved), `${where}: ${what} writes the moved ${moved} onto a mark`)
      }
    }
    // Nobody outside the chart surfaces writes the pair onto an element at
    // all. own.js is the third: it is where VD-34 put the single-series
    // colour, and the pair is exactly what a chart owes 3:1 on. prerender.js
    // is the fourth since VD-73: the static page draws the three lead charts
    // and their legend, the same surfaces, in the same pair.
    const writers = [...sourceFiles(join(web, 'src'), /\.jsx?$/), join(web, 'scripts', 'prerender.js')]
      .filter((file) => /--livery-(?:light|dark)\s*['"]?\s*:/.test(read(file)))
      .map(rel)
      .sort()
    assert.deepEqual(
      writers,
      ['scripts/prerender.js', 'src/charts/Figure.jsx', 'src/charts/LineChart.jsx', 'src/charts/own.js'],
      'the moved pair is written outside the chart surfaces that owe 3:1',
    )
  })

  it('against f1.db, every constructor-season with race entries from 2010 is exactly one of: coloured, a declared gap', () => {
    const db = new DatabaseSync(join(web, '..', 'f1.db'), { readOnly: true })
    const rows = db
      .prepare(
        `SELECT DISTINCT r.year, e.constructor_id FROM race_entries e JOIN races r ON r.id = e.race_id
          WHERE r.year >= ? AND e.constructor_id IS NOT NULL ORDER BY e.constructor_id, r.year`,
      )
      .all(LIVERY_ERA)
    const ids = new Set(db.prepare('SELECT id FROM constructors').all().map((r) => r.id))
    db.close()
    assert.ok(rows.length >= 170, `${rows.length} constructor-seasons from ${LIVERY_ERA}; expected the 180 of 2010-2026`)
    const covered = (list, id, y) => list.some((l) => l.constructor === id && y >= l.from && y <= l.to)
    const unplaced = rows.filter((r) => !covered(LIVERIES, r.constructor_id, r.year) && !covered(LIVERY_GAPS, r.constructor_id, r.year))
    assert.deepEqual(unplaced.map((r) => `${r.constructor_id} ${r.year}`), [], 'constructor-seasons in neither list')
    // A span may not reach a season the constructor did not race: that is a
    // colour claimed for a car that never ran.
    const raced = new Set(rows.map((r) => `${r.constructor_id} ${r.year}`))
    const phantom = []
    for (const l of [...LIVERIES, ...LIVERY_GAPS])
      for (let y = l.from; y <= l.to; y++) if (!raced.has(`${l.constructor} ${y}`)) phantom.push(`${l.constructor} ${y}`)
    assert.deepEqual(phantom, [], 'spans covering a season with no race entries')
    for (const l of [...LIVERIES, ...LIVERY_GAPS]) assert.ok(ids.has(l.constructor), `${l.constructor} is not a constructor id`)
  })

  it('no page carries a livery hex of its own: every colour reaches an element through lib/liveries.js', () => {
    const offenders = sourceFiles(join(web, 'src'), /\.jsx?$/)
      .filter((file) => !/lib\/liveries\.js$/.test(file))
      .filter((file) => /--livery(?:-(?:light|dark))?['"]?\s*:\s*['"]#[0-9a-f]{6}/i.test(read(file)))
      .map(rel)
    assert.deepEqual(offenders, [])
  })
})

describe('a livery mark is hidden from assistive technology in both renderers (AF-59)', () => {
  // The name a mark belongs to is always written beside it, so the mark is
  // aria-hidden and its title is a pointer's tooltip. prerender.js hid it and
  // LiveryMark.jsx did not, so whether a screen reader heard the tooltip
  // depended on which half served the page. Every element whose class list
  // holds `livery` itself - not livery-band or livery-series - is read.
  const marks = [...sourceFiles(join(web, 'src'), /\.jsx$/), ...sourceFiles(join(web, 'scripts'), /\.m?js$/)].flatMap(
    (file) =>
      [...read(file).matchAll(/<i\b(?:=>|[^>])*>/g)]
        .filter((m) => /\bclass(?:Name)?="livery(?:\s[^"]*)?"/.test(m[0]))
        .map((m) => ({ file: rel(file), element: m[0] })),
  )

  it('the marks are found in the app and in the prerenderer', () => {
    const files = new Set(marks.map(({ file }) => file))
    assert.ok(files.has(join('src', 'components', 'LiveryMark.jsx')), [...files].join(', '))
    assert.ok(files.has(join('scripts', 'prerender.js')), [...files].join(', '))
  })

  it('every one of them carries aria-hidden="true"', () => {
    const shown = marks.filter(({ element }) => !/\baria-hidden="true"/.test(element)).map(({ file, element }) => `${file}: ${element}`)
    assert.deepEqual(shown, [])
  })
})

describe('a placeholder clears 4.5:1 on the fields it is drawn in (AX-27)', () => {
  // Unstyled, a placeholder was the browser's #757575: 3.93:1 on the dark
  // --panel the register filters sit on. The palette's field sits on
  // --panel-raised, which is where --ink-faint falls short, so both are read.
  const css = read(join(web, 'src', 'styles', 'tokens.css'))
  const app = read(join(web, 'src', 'styles', 'app.css'))
  const dark = css.indexOf("@media (prefers-color-scheme: dark)")
  const stamped = css.indexOf(":root[data-theme='dark']")
  const tokens = (block) => Object.fromEntries([...block.matchAll(/--([a-z0-9-]+):\s*(#[0-9a-f]{6})\b/g)].map((m) => [m[1], m[2]]))
  const luminance = (hex) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    const lin = (c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
  }
  const contrast = (a, b) => {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
    return (hi + 0.05) / (lo + 0.05)
  }
  const rule = app.match(/\n::placeholder \{([^}]*)\}/)
  const colour = rule?.[1].match(/(?:^|;|\n)\s*color:\s*var\(--([a-z0-9-]+)\)/)?.[1]

  it('app.css styles ::placeholder with a token', () => assert.ok(colour, rule ? rule[0] : 'no ::placeholder rule'))

  for (const [label, block] of [
    ['light', css.slice(0, dark)],
    ['dark (system)', css.slice(dark, stamped)],
    ['dark (chosen)', css.slice(stamped)],
  ]) {
    it(`${label}: on --panel and --panel-raised`, () => {
      const t = tokens(block)
      const failing = ['panel', 'panel-raised']
        .map((surface) => {
          assert.ok(t[colour] && t[surface], `${label} block lacks --${colour} or --${surface}`)
          return [surface, contrast(t[colour], t[surface])]
        })
        .filter(([, ratio]) => ratio < 4.5)
        .map(([surface, ratio]) => `--${colour} on --${surface}: ${ratio.toFixed(2)}:1`)
      assert.deepEqual(failing, [])
    })
  }
})

describe("the browser's own surfaces: selection and scrollbar (VD-118)", () => {
  // Unstyled, a selection was the browser's blue and a scrollbar its grey.
  // The item first named --accent-wash for the selection, which is 1.01:1
  // against the light paper: a selection nobody could see. So the selection
  // is measured twice - its ink on it, and it against every surface it can
  // fall on - and the scrollbar's thumb against its track.
  const css = read(join(web, 'src', 'styles', 'tokens.css'))
  const app = read(join(web, 'src', 'styles', 'app.css'))
  const dark = css.indexOf('@media (prefers-color-scheme: dark)')
  const stamped = css.indexOf(":root[data-theme='dark']")
  const tokens = (block) => Object.fromEntries([...block.matchAll(/--([a-z0-9-]+):\s*(#[0-9a-f]{6})\b/g)].map((m) => [m[1], m[2]]))
  const luminance = (hex) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    const lin = (c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
  }
  const contrast = (a, b) => {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
    return (hi + 0.05) / (lo + 0.05)
  }
  const selection = app.match(/\n::selection \{([^}]*)\}/)?.[1] ?? ''
  const ground = selection.match(/(?:^|;|\n)\s*background-color:\s*var\(--([a-z0-9-]+)\)/)?.[1]
  const ink = selection.match(/(?:^|;|\n)\s*color:\s*var\(--([a-z0-9-]+)\)/)?.[1]
  const root = [...app.matchAll(/\n:root \{([^}]*)\}/g)].map((m) => m[1]).find((body) => body.includes('scrollbar-color')) ?? ''
  const bar = root.match(/scrollbar-color:\s*var\(--([a-z0-9-]+)\)\s+var\(--([a-z0-9-]+)\)/)

  it('app.css styles ::selection with a token for its ground and its ink', () => assert.ok(ground && ink, 'no ::selection rule setting background-color and color from tokens'))
  it('app.css sets the scrollbar from two tokens on :root', () => assert.ok(bar, 'no :root scrollbar-color of two tokens'))

  // Every ground text is set on: the page, the panels, the stage, and the
  // washes a pill or tag is filled with (.pill-unverified, .tag-dnf).
  const SURFACES = ['bg', 'panel', 'panel-sunk', 'panel-raised', 'stage', 'accent-wash', 'good-wash', 'warn-wash']
  for (const [label, block] of [
    ['light', css.slice(0, dark)],
    ['dark (system)', css.slice(dark, stamped)],
    ['dark (chosen)', css.slice(stamped)],
  ]) {
    it(`${label}: selected text clears 4.5:1, and the selection stands off every surface`, () => {
      const t = tokens(block)
      assert.ok(t[ground] && t[ink], `${label} block lacks --${ground} or --${ink}`)
      const failing = []
      const text = contrast(t[ink], t[ground])
      if (text < 4.5) failing.push(`--${ink} on --${ground}: ${text.toFixed(2)}:1`)
      for (const surface of SURFACES) {
        assert.ok(t[surface], `${label} block lacks --${surface}`)
        const apart = contrast(t[ground], t[surface])
        if (apart < 1.2) failing.push(`--${ground} against --${surface}: ${apart.toFixed(2)}:1, under 1.2`)
      }
      assert.deepEqual(failing, [])
    })

    it(`${label}: the scrollbar's thumb clears 3:1 on its track`, () => {
      const t = tokens(block)
      const [, thumb, track] = bar
      assert.ok(t[thumb] && t[track], `${label} block lacks --${thumb} or --${track}`)
      const ratio = contrast(t[thumb], t[track])
      assert.ok(ratio >= 3, `--${thumb} on --${track}: ${ratio.toFixed(2)}:1`)
    })
  }
})

describe('a chart series clears 3:1 on the surface figures draw on (AX-07)', () => {
  // The light green was reference-palette slot 3 as published, #1baf7a, at
  // 2.82:1 on --panel, and charts/palette.js called every figure's data
  // table its relief. The table gets a reader the value; it does not make
  // the line perceivable, which is what 1.4.11 asks. figure.figure paints
  // --panel, so that is the surface measured here, for all three slots in
  // both themes. The first figure.figure rule in app.css is read rather than
  // assumed; a later override, a .figure-body background or a backdrop
  // <rect> in a chart would move the marks without failing this, so the
  // check pins the declared surface and no more.
  const css = read(join(web, 'src', 'styles', 'tokens.css'))
  const app = read(join(web, 'src', 'styles', 'app.css'))
  const blocks = {
    light: css.slice(0, css.indexOf('@media (prefers-color-scheme: dark)')),
    osDark: css.slice(css.indexOf('@media (prefers-color-scheme: dark)'), css.indexOf(":root[data-theme='dark']")),
    stampedDark: css.slice(css.indexOf(":root[data-theme='dark']")),
  }
  const tokens = (block) => Object.fromEntries([...block.matchAll(/--([a-z0-9-]+):\s*(#[0-9a-f]{6})\b/g)].map((m) => [m[1], m[2]]))
  const luminance = (hex) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    const lin = (c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
  }
  const contrast = (a, b) => {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
    return (hi + 0.05) / (lo + 0.05)
  }
  const series = (block) => [1, 2, 3].map((i) => tokens(block)[`series-${i}`])

  it('the figure draws on --panel', () => {
    const rule = app.match(/figure\.figure \{[^}]*\}/)
    assert.ok(rule, 'app.css has no figure.figure rule')
    assert.match(rule[0], /background:\s*var\(--panel\)/, rule[0])
  })

  it('all three slots are defined in every block, and the two dark blocks agree', () => {
    for (const [label, block] of Object.entries(blocks)) {
      assert.ok(series(block).every((hex) => hex), `${label} block: ${JSON.stringify(series(block))}`)
    }
    assert.deepEqual(series(blocks.osDark), series(blocks.stampedDark))
  })

  for (const [label, block] of [['light', blocks.light], ['dark', blocks.stampedDark]]) {
    it(`${label}: every series clears 3:1 on --panel`, () => {
      const t = tokens(block)
      // an unmatched --panel (three-digit hex, uppercase, color-mix()) would
      // make luminance() throw on undefined - a failure, but a cryptic one
      assert.ok(t.panel, `${label} block has no six-digit --panel`)
      const failing = series(block)
        .map((hex, i) => [`--series-${i + 1}`, hex, contrast(hex, t.panel)])
        .filter(([, , ratio]) => ratio < 3)
        .map(([name, hex, ratio]) => `${name} ${hex} on --panel: ${ratio.toFixed(2)}:1`)
      assert.deepEqual(failing, [])
    })
  }

  // VD-94: a chart with no owner draws in --series-ink and its one stated
  // value in --series-mark. Each is declared once, as a reference to an ink
  // and the accent, so the hex each theme draws is the referenced token's:
  // resolved here per block and measured as the slots are.
  it('the ink pair is a reference to an ink and the accent, and each clears 3:1 on --panel in both themes (VD-94)', () => {
    const refs = Object.fromEntries([...css.matchAll(/--(series-ink|series-mark):\s*var\(--([a-z-]+)\)/g)].map((m) => [m[1], m[2]]))
    assert.deepEqual(Object.keys(refs).sort(), ['series-ink', 'series-mark'], 'tokens.css declares --series-ink and --series-mark as var() references')
    assert.match(refs['series-ink'], /^ink(-soft|-faint)?$/, `--series-ink is var(--${refs['series-ink']}), not an ink`)
    assert.equal(refs['series-mark'], 'accent', '--series-mark is the accent')
    for (const [label, block] of [['light', blocks.light], ['dark', blocks.stampedDark]]) {
      const t = tokens(block)
      for (const [name, ref] of Object.entries(refs)) {
        assert.ok(t[ref], `${label} block has no six-digit --${ref} for --${name} to resolve to`)
        const ratio = contrast(t[ref], t.panel)
        assert.ok(ratio >= 3, `${label}: --${name} (${t[ref]}) on --panel is ${ratio.toFixed(2)}:1`)
      }
    }
  })

  // VD-94's Done-when: no one-series chart falls back to a palette slot. The
  // slots are reached only through slotColour(), which gives one series ink,
  // and the stylesheet paints no mark in a slot directly.
  it('no chart draws a reference slot where it has one series: only palette.js names a slot, and nothing else reaches one but through slotColour() (VD-94)', () => {
    const files = [...sourceFiles(join(web, 'src'), /\.(jsx?|css)$/), ...sourceFiles(join(web, 'scripts'), /\.m?js$/)]
    const reaches = (pattern) => files.filter((file) => pattern.test(read(file))).map(rel)
    assert.deepEqual(reaches(/\bseriesColour\(|[{,]\s*SERIES\s*[,}]|\bSERIES\[/), ['src/charts/palette.js'], 'a slot is reached other than through slotColour()')
    assert.deepEqual(reaches(/var\(--series-[123]\)/), ['src/charts/palette.js'], 'a slot is named outside palette.js')
  })

  it('the ring round a title is drawn at full strength, in colours that clear 3:1 (AX-23)', () => {
    // The halo takes the dot's own colour - a series slot, or a livery pair
    // the livery checks above hold to 3:1 on the panel - so the pair's ratio
    // is the ring's only while nothing thins it. At opacity 0.5 it was
    // 2.33:1 in light and 2.69:1 in dark. The hollow ring is --ink-soft,
    // measured here because nothing else measures it as a mark.
    const rule = (selector) => {
      const at = app.indexOf(`\n${selector} {`)
      assert.ok(at >= 0, `app.css has no ${selector} rule`)
      return app.slice(at, app.indexOf('}', at))
    }
    for (const selector of ['.figure .mark-halo', '.figure .mark-halo-hollow']) {
      const body = rule(selector)
      assert.ok(!/opacity\s*:/.test(body), `${selector} sets an opacity, which takes its colour under the 3:1 it is held to: ${body.trim()}`)
      assert.ok(!/stroke-opacity\s*:/.test(body), `${selector} sets a stroke-opacity: ${body.trim()}`)
      const width = /stroke-width\s*:\s*([\d.]+)/.exec(body)
      if (width) assert.ok(Number(width[1]) >= 2, `${selector} draws a ${width[1]} px ring: under 2 px it is antialiased into the panel, below its colour's ratio (DP-33)`)
    }
    // DP-33: a 1 px hairline on a radius that falls between pixels is drawn
    // as two half-covered pixels, each a blend of the colour and the panel,
    // so the pair's 3:1 above is not what reaches the screen. The hollow
    // ring inherits this width, and DotPlot.jsx sets none of its own.
    const halo = /stroke-width\s*:\s*([\d.]+)/.exec(rule('.figure .mark-halo'))
    assert.ok(halo && Number(halo[1]) >= 2, `.figure .mark-halo is ${halo?.[1] ?? 'unset'} px wide; a title ring is at least 2 px (DP-33)`)
    // Each <circle ... /> in DotPlot.jsx, whole, so a strokeWidth written
    // before the className is caught as well as one after it.
    const circles = read(join(web, 'src', 'charts', 'DotPlot.jsx')).match(/<circle\b[\s\S]*?\/>/g) ?? []
    assert.ok(circles.some((c) => c.includes('mark-halo')), 'DotPlot.jsx draws no mark-halo circle')
    assert.ok(
      circles.filter((c) => c.includes('mark-halo')).every((c) => !/strokeWidth/.test(c)),
      'DotPlot.jsx sets the ring\'s width inline, where this test cannot see it',
    )
    assert.match(rule('.figure .mark-halo-hollow'), /stroke:\s*var\(--ink-soft\)/)
    for (const [label, block] of [['light', blocks.light], ['dark', blocks.stampedDark]]) {
      const t = tokens(block)
      assert.ok(t['ink-soft'], `${label} block has no six-digit --ink-soft`)
      const ratio = contrast(t['ink-soft'], t.panel)
      assert.ok(ratio >= 3, `${label}: the hollow ring's --ink-soft ${t['ink-soft']} on --panel is ${ratio.toFixed(2)}:1`)
    }
  })
})

describe('the button carries a foreground that clears 4.5:1 on its own fill (AX-06)', () => {
  // The rule said `color: #fff` against `background: var(--accent)`. In
  // light that is 5.9:1; in dark the accent is #ff4757 and it was 3.34:1,
  // under the 4.5:1 that 1.4.3 asks of 13.5px semibold text - on the one
  // button the SQL console has, and on Boot's retry. The fix is a token, so
  // the check is that the declarations stay tokens and that every
  // fill/foreground pair still measures: a later theme that lightens
  // --accent, or a hand-written hex creeping back into any of these rules,
  // fails here rather than on the page. The secondary variant is measured
  // too - it is the same kind of pair, and a theme change could break it
  // just as quietly.
  const css = read(join(web, 'src', 'styles', 'tokens.css'))
  const app = read(join(web, 'src', 'styles', 'app.css'))
  const blocks = {
    light: css.slice(0, css.indexOf('@media (prefers-color-scheme: dark)')),
    osDark: css.slice(css.indexOf('@media (prefers-color-scheme: dark)'), css.indexOf(":root[data-theme='dark']")),
    stampedDark: css.slice(css.indexOf(":root[data-theme='dark']")),
  }
  const tokens = (block) => Object.fromEntries([...block.matchAll(/--([a-z0-9-]+):\s*(#[0-9a-f]{6})\b/g)].map((m) => [m[1], m[2]]))
  const luminance = (hex) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    const lin = (c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
  }
  const contrast = (a, b) => {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
    return (hi + 0.05) / (lo + 0.05)
  }
  // The caller passes the pattern, already escaped: an escape helper here
  // would be one more thing to get right, and a wrong one reads like a
  // guard while matching nothing. Each pattern anchors the selector to the
  // start of a line, so `.button` is the base rule and not the
  // `.boot-strip .button` override that only resizes it. Comments come out
  // of the body, because this rule's comment names the #fff it replaced.
  const rule = (pattern, label) => {
    const found = app.match(pattern)
    assert.ok(found, `app.css has no ${label} rule`)
    return found[1].replace(/\/\*[\s\S]*?\*\//g, '')
  }
  const varOf = (body, property, label) => {
    const found = body.match(new RegExp(`(?:^|;|\\n)\\s*${property}:\\s*var\\((--[a-z0-9-]+)\\)`))
    assert.ok(found, `${label}: ${property} is not a var() reference in "${body.trim()}"`)
    return found[1].slice(2)
  }

  const rules = {
    '.button': rule(/\n\.button \{([^}]*)\}/, '.button'),
    '.button:hover': rule(/\n\.button:hover \{([^}]*)\}/, '.button:hover'),
    '.button.secondary': rule(/\n\.button\.secondary \{([^}]*)\}/, '.button.secondary'),
    '.button.secondary:hover': rule(/\n\.button\.secondary:hover \{([^}]*)\}/, '.button.secondary:hover'),
    '.button:disabled': rule(/\n\.button:disabled,\n\.button\.secondary:disabled \{([^}]*)\}/, '.button:disabled'),
    'a.button:hover': rule(/\na\.button:hover \{([^}]*)\}/, 'a.button:hover'),
    'a.button.secondary:hover': rule(/\na\.button\.secondary:hover \{([^}]*)\}/, 'a.button.secondary:hover'),
  }
  // [label, the rule the fill comes from, the rule the foreground comes
  // from] - :hover on the primary restates only the background, so its
  // foreground is still the base rule's.
  const pairs = [
    ['.button', '.button', '.button'],
    ['.button:hover', '.button:hover', '.button'],
    ['.button.secondary', '.button.secondary', '.button.secondary'],
    ['.button.secondary:hover', '.button.secondary:hover', '.button.secondary:hover'],
    // WCAG 1.4.3 exempts an inactive control and §7 of the design system
    // does not: Run is disabled for as long as a query runs (AX-24).
    ['.button:disabled', '.button:disabled', '.button:disabled'],
  ]

  it('no button rule declares a colour of its own: the defect was a literal #fff', () => {
    const offenders = Object.entries(rules)
      .filter(([, body]) => /#[0-9a-f]{3,8}\b/i.test(body))
      .map(([label, body]) => `${label}: ${body.trim()}`)
    assert.deepEqual(offenders, [])
  })

  it('no rule for a disabled control sets an opacity, which fades the label with the fill (AX-24)', () => {
    // The pairs above measure the tokens as declared, and an opacity beside
    // them would thin both without changing either.
    const disabled = [...app.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/([^{}]+)\{([^{}]*)\}/g)]
      .map(([, selector, body]) => [selector.trim(), body])
      .filter(([selector]) => /:disabled|\[(?:aria-)?disabled/.test(selector.replace(/:not\([^()]*\)/g, '')))
    assert.ok(disabled.some(([selector]) => selector.startsWith('.button:disabled')), 'the walk no longer finds .button:disabled')
    const faded = disabled.filter(([, body]) => /(?:^|[;\s])opacity\s*:|filter\s*:[^;]*opacity\(/.test(body)).map(([selector]) => selector)
    assert.deepEqual(faded, [])
  })

  it('the anchor variants restate the foreground of the rule they shadow, never a second one', () => {
    assert.equal(varOf(rules['a.button:hover'], 'color', 'a.button:hover'), varOf(rules['.button'], 'color', '.button'))
    assert.equal(
      varOf(rules['a.button.secondary:hover'], 'color', 'a.button.secondary:hover'),
      varOf(rules['.button.secondary:hover'], 'color', '.button.secondary:hover'),
    )
  })

  it('the two dark blocks declare the same fills and foregrounds', () => {
    const [a, b] = [tokens(blocks.osDark), tokens(blocks.stampedDark)]
    const names = new Set(pairs.flatMap(([label, fill, fg]) => [varOf(rules[fill], 'background', label), varOf(rules[fg], 'color', label)]))
    assert.ok(names.size > 0)
    for (const name of names) assert.equal(a[name], b[name], name)
  })

  for (const [label, block] of [['light', blocks.light], ['dark', blocks.stampedDark]]) {
    it(`${label}: every button state's foreground clears 4.5:1 on its own fill`, () => {
      const t = tokens(block)
      const failing = pairs
        .map(([state, fillRule, fgRule]) => {
          const fill = varOf(rules[fillRule], 'background', state)
          const fg = varOf(rules[fgRule], 'color', state)
          // an unmatched token would make luminance() throw on undefined -
          // a failure, but a cryptic one
          assert.ok(t[fill], `${label} block has no six-digit --${fill}`)
          assert.ok(t[fg], `${label} block has no six-digit --${fg}`)
          return [state, fg, fill, contrast(t[fg], t[fill])]
        })
        .filter(([, , , ratio]) => ratio < 4.5)
        .map(([state, fg, fill, ratio]) => `${state}: --${fg} on --${fill}: ${ratio.toFixed(2)}:1`)
      assert.deepEqual(failing, [])
    })
  }
})


describe('a column declaring collapse: true is drawn by nobody (VD-29)', () => {
  /*
   * `collapse: true` in web/src/queries/* says the cell is its text, so the
   * column may be dropped and stated once above the table. A page that gives
   * that column a `render` - a link that differs row by row, a livery mark, a
   * tag - makes the claim false, and the first version of this rule shipped
   * exactly that: a nine-column static table under the app's ten on 32 driver
   * pages, because the app protected its renders and the static half did not.
   *
   * The static half's own answer is a build failure: fromColumns() in
   * scripts/prerender.js refuses a declared column that appears in its `links`
   * map, on the page where it happens. This is the app's half, read from the
   * source because a page is JSX and cannot be imported here.
   */
  const declared = sourceFiles(join(web, 'src', 'queries'), /\.js$/).flatMap((file) =>
    [...read(file).matchAll(/key:\s*'([^']+)'[^}]*collapse:\s*true/g)].map((m) => [m[1], rel(file)]),
  )

  it('the repository declares the columns this rule expects', () => {
    assert.deepEqual(
      [...new Set(declared.map(([key]) => key))].sort(),
      ['fastest_laps', 'layout_key', 'podiums', 'poles', 'wins'],
    )
    // Eight declarations of those five keys: a driver's season table and a
    // constructor's each declare wins, podiums and poles. The records' as_of
    // was the tenth; it is said once for the page now, above a table per
    // family, rather than once above each (WK-08). The race page's pit-stop
    // `source` was the ninth, and went with that table when the stint figure
    // replaced it (PD-56); the page's sources are cited under it.
    assert.equal(declared.length, 8, declared.map(([key, file]) => `${file}: ${key}`).join(', '))
  })

  // The override maps are written as `<key>: { ... }`; this reads the block
  // that follows each one, so a `render` anywhere inside it is found wherever
  // the map happens to live.
  const blockAfter = (source, at) => {
    const open = source.indexOf('{', at)
    if (open < 0) return ''
    let depth = 0
    for (let i = open; i < source.length; i += 1) {
      if (source[i] === '{') depth += 1
      else if (source[i] === '}') {
        depth -= 1
        if (depth === 0) return source.slice(open, i + 1)
      }
    }
    return source.slice(open)
  }

  it('no page gives one of them a render', () => {
    const drawn = []
    for (const file of sourceFiles(join(web, 'src', 'pages'), /\.jsx$/)) {
      const source = read(file)
      for (const [key] of declared) {
        for (const match of source.matchAll(new RegExp(`\\b${key}:\\s*\\{`, 'g'))) {
          if (/\brender\b/.test(blockAfter(source, match.index))) drawn.push(`${rel(file)}: ${key}`)
        }
      }
    }
    assert.deepEqual(drawn, [])
  })
})

/*
 * SD-25. `refresh.yml` rewrites one line of src/lib/refresh.js with sed every
 * morning and asserts the rewrite with grep, so a red run is the failure mode
 * if the line ever changes shape. That is a failure a day later, in a job
 * nobody is watching, on the one signal that exists to be watched.
 *
 * So the coupling is checked here instead, and from the workflow rather than
 * from a copy of it: the sed expression and the grep pattern are read out of
 * refresh.yml and run against the real file. Rename the constant, requote it,
 * wrap the line, or edit either pattern alone, and this fails on the pull
 * request that did it.
 */
describe('the workflow can still stamp the check date it publishes (SD-25)', () => {
  const workflow = read(join(web, '..', '.github', 'workflows', 'refresh.yml'))
  const stampedFile = workflow.match(/^\s*file=(\S+)$/m)

  it('names the file it stamps', () => {
    assert.ok(stampedFile, 'refresh.yml no longer sets `file=` in the stamping step')
    assert.equal(stampedFile[1], 'web/src/lib/refresh.js')
  })

  const sed = workflow.match(/sed -i "s\/(.+?)\/(.+?)\/" "\$file"/)
  const grep = workflow.match(/grep -q "(.+?)" "\$file"/)
  const today = '2099-12-31'

  it('still has a sed expression and a grep assertion for it', () => {
    assert.ok(sed, 'refresh.yml no longer seds $file')
    assert.ok(grep, 'refresh.yml no longer greps $file for the result')
  })

  it('and the sed expression matches exactly one line of the file', () => {
    const source = read(join(web, 'src', 'lib', 'refresh.js'))
    const matched = source.split('\n').filter((line) => new RegExp(sed[1]).test(line))
    assert.equal(matched.length, 1, `matched ${matched.length} lines, not 1`)
  })

  it('and the grep assertion passes on what the sed expression produces', () => {
    const source = read(join(web, 'src', 'lib', 'refresh.js'))
    const stamped = source.replace(new RegExp(sed[1], 'm'), sed[2].replace('${today}', today))
    const pattern = new RegExp(grep[1].replace('${today}', today), 'm')
    assert.ok(pattern.test(stamped), 'the grep pattern would not match the stamped file')
  })

  /*
   * The patterns above prove the stamp can still be WRITTEN. These prove it
   * would still be RUN and COMMITTED: an `if:` added to the stamping step, or
   * the guard dropped from the committing one, silently removes the whole
   * heartbeat - the first by skipping the no-change morning that is the only
   * one it exists for, the second by committing on a path that already
   * commits.
   */
  const step = (name) => {
    const all = workflow.split(/\n(?=      - )/)
    return all.find((s) => s.includes(`- name: ${name}`))
  }

  it('stamps on every morning, changed or not', () => {
    const stamp = step('Stamp the check')
    assert.ok(stamp, 'refresh.yml no longer has a "Stamp the check" step')
    assert.doesNotMatch(
      stamp,
      /^\s+if:/m,
      'the stamping step is now conditional, so a no-change morning stamps nothing',
    )
  })

  it('and commits it only on the path that would otherwise commit nothing', () => {
    const commit = step('Commit the check')
    assert.ok(commit, 'refresh.yml no longer has a "Commit the check" step')
    assert.match(commit, /^\s+if: steps\.diff\.outputs\.changed == 'false'$/m)
  })

  it('and what is committed today is an ISO day, not a placeholder', () => {
    assert.match(LAST_CHECKED, /^\d{4}-\d{2}-\d{2}$/)
    assert.ok(!Number.isNaN(Date.parse(`${LAST_CHECKED}T00:00:00Z`)), `${LAST_CHECKED} is not a date`)
  })
})

/*
 * SD-23. The record behind /changes and the feed: refreshes in a window the
 * tool keeps, releases for good. The page says "thirty" and the tool counts
 * it; and a release is appended by hand, which four were not between v2.26
 * and v2.29, so the id ledger - which every tagged release is written into
 * before the next can go out - says which is the newest.
 */
describe('the record of refreshes and releases (SD-23)', () => {
  it('holds no more refreshes than the tool keeps, which is the number the page says', () => {
    const window = read(join(web, '..', 'tools', 'refresh_log.py')).match(/^WINDOW = (\d+)$/m)
    assert.equal(window?.[1], '30')
    assert.match(REFRESHES_NOTE, /^Up to the last thirty refreshes/)
    assert.ok(REFRESHES.length >= 1 && REFRESHES.length <= 30, `${REFRESHES.length} refreshes`)
  })

  it('has each build once, newest first', () => {
    const pairs = REFRESHES.map((r) => `${r.version}/${r.built}`)
    assert.equal(new Set(pairs).size, pairs.length)
    const days = REFRESHES.map((r) => r.built)
    assert.deepEqual(days, [...days].sort().reverse())
  })

  it('has every release the id ledger has taken in', () => {
    const ledger = read(join(web, '..', 'data', 'ids', 'races.txt')).match(/^# release: (\S+)$/m)
    assert.ok(ledger, 'data/ids/races.txt no longer names its release')
    assert.ok(
      RELEASES.some((r) => r.version === ledger[1]),
      `v${ledger[1]} is tagged and is not in RELEASES: append it to web/src/lib/changes.js`,
    )
  })
})

/*
 * The measurement tags, and the promise they cost (PD-0, #261).
 *
 * The site counts arrivals with a Cloudflare Web Analytics beacon that
 * prerender.js writes into every page, and it does that against an account
 * whose whole purpose is to say where the reading happens: IN_THIS_TAB, which
 * was every page's footer and since IA-31 (#981) is /data's, linked from
 * every footer by a line of its own.
 *
 * THE FIRST VERSION OF THIS BLOCK DID NOT CHECK WHAT IT SAID IT DID.
 *     Its beacon test was `assert.match(prerender, /spa:\s*false/)` - a grep
 *     over the whole of prerender.js, which that file's own status line
 *     `beacon on - token …, spa:false` satisfied by itself. Deleting the
 *     entire `data-cf-beacon` expression left it passing. The one assertion
 *     whose job is to stop the beacon becoming a running account of a reader's
 *     browsing was answered by a log string (review finding, 2026-09-22).
 *
 *     A grep over a script is all a test can do to a script. The tags moved to
 *     scripts/measurement.js so that this file can call the function and read
 *     the markup it really returns, with the inputs it will really be given.
 *
 * The other rule here is the host list, and it is drawn the way the rest of
 * this file draws one: every address in the front end is classified, with a
 * reason, and a new one fails until somebody writes it down. Its first version
 * looked only at hosts beginning `fonts.` or `static.`, which let it call
 * itself a third-party rule while skipping commons.wikimedia.org - the
 * browser's largest third-party fetch on this site, on hundreds of pages (the
 * same review). A rule that names a property it does not have is worse than no
 * rule, because it is cited.
 */
describe('what the pages send, and to whom (PD-0)', () => {
  const prerender = read(join(web, 'scripts', 'prerender.js'))
  const TOKEN = 'a1b2c3d4e5f60718293a4b5c6d7e8f90'
  const VERIFICATION = 'abcdefghijklmnopqrstuvwxyz0123456789_-ABCD'

  /*
   * Every host the front end names, and what it is.
   *
   * `load` - the browser is told to fetch it, so it learns the reader's IP,
   * the referrer and what was wanted. These are the ones IN_THIS_TAB has to
   * account for, and the list is deliberately short enough to read.
   *
   * `cite` - an address the site prints, links or stores as a source. A reader
   * who clicks one has chosen to; nothing is fetched by rendering the page.
   *
   * A host that appears in neither list fails, whichever kind it is. Adding a
   * livery source or a new document link therefore costs one line here, which
   * is the price of the load list being trustworthy.
   */
  const HOSTS = {
    // load
    'fonts.googleapis.com': ['load', 'the stylesheet for Saira, Source Serif 4 and JetBrains Mono, non-blocking in index.html'],
    'fonts.gstatic.com': ['load', 'the font files that stylesheet names'],
    'static.cloudflareinsights.com': ['load', 'the Web Analytics beacon, one count per arrival (PD-0)'],
    // Named only by the content security policy (scripts/headers.js), which
    // has to allow what the beacon already does.
    'cloudflareinsights.com': ['load', 'where the beacon sends that one count'],
    // Special:FilePath redirects to Wikimedia's media servers, and a row's
    // stored thumb_url (VD-23) names them directly - upload.wikimedia.org or
    // thumb.wikimedia.org, which verify.py pins - so they are fetched too and
    // never appear in this source. One entry, one decision.
    'commons.wikimedia.org': ['load', 'the photographs, via thumbUrl() in src/lib/commons.js'],
    // AF-143: the race weekend's forecast on the home page, asked for by the
    // app and never stored. open-meteo.com itself, below, is only linked.
    'api.open-meteo.com': ['load', 'the forecast, via loadForecast() in src/lib/forecast.js'],
    // cite
    'en.wikipedia.org': ['cite', 'the source behind a prose field or a register row'],
    'www.formula1.com': ['cite', 'the official record a figure is checked against'],
    'www.openstreetmap.org': ['cite', 'the ODbL attribution the centrelines carry'],
    'open-meteo.com': ['cite', 'the link Open-Meteo asks for beside its figures (AF-142)'],
    'schema.org': ['cite', 'the JSON-LD vocabulary, a namespace and not a fetch'],
    'www.w3.org': ['cite', 'an XML namespace, likewise'],
    'www.sitemaps.org': ['cite', 'the sitemap namespace, likewise'],
    'creativecommons.org': ['cite', 'the licence a row or a photograph is offered under'],
    'opendatacommons.org': ['cite', 'the ODbL text'],
    'github.com': ['cite', 'the repository, the issue tracker and the releases'],
    'lapledger.org': ['cite', 'this site, in canonical URLs and the default origin'],
    'www.williamsf1.com': ['cite', 'a livery source (AF-15)'],
    'www.redbullracing.com': ['cite', 'a livery source (AF-15)'],
    'www.redbull.com': ['cite', 'a livery source (AF-15)'],
    'www.mclaren.com': ['cite', 'a livery source (AF-15)'],
    'www.astonmartinf1.com': ['cite', 'a livery source (AF-15)'],
    'www.mercedesamgf1.com': ['cite', 'a livery source (AF-15)'],
    'www.ferrari.com': ['cite', 'a livery source (AF-15)'],
    'www.haasf1team.com': ['cite', 'a livery source (AF-15)'],
    'www.visacashapprb.com': ['cite', 'a livery source (AF-15)'],
    'www.cadillacf1team.com': ['cite', 'a livery source (AF-15)'],
    'www.audi-mediacenter.com': ['cite', 'a livery source (AF-15)'],
    'media.alpinecars.com': ['cite', 'a livery source (AF-15)'],
  }

  const hostsInFrontEnd = () => {
    const files = [join(web, 'index.html'), ...sourceFiles(join(web, 'src')), ...sourceFiles(join(web, 'scripts'))]
    const found = new Map()
    for (const file of files) {
      for (const [, host] of read(file).matchAll(/https?:\/\/([a-z0-9.-]+\.[a-z]{2,})/gi)) {
        if (!found.has(host)) found.set(host, rel(file))
      }
    }
    return found
  }

  it('every address the front end names is classified, load or cite', () => {
    const undeclared = []
    for (const [host, where] of hostsInFrontEnd()) {
      if (!(host in HOSTS)) undeclared.push(`${host} (first seen in ${where})`)
    }
    assert.deepEqual(
      undeclared,
      [],
      `undeclared host(s):\n  ${undeclared.join('\n  ')}\nAdd each to HOSTS in this file as 'load' (the browser fetches it) or 'cite' (the site only prints it), with the reason.`,
    )
  })

  it('and the hosts the browser actually fetches from are these six and no others', () => {
    // Spelled out rather than derived, so that reclassifying a host from cite
    // to load is a visible edit in two places and not a quiet one in a table.
    assert.deepEqual(
      Object.entries(HOSTS)
        .filter(([, [use]]) => use === 'load')
        .map(([host]) => host)
        .sort(),
      ['api.open-meteo.com', 'cloudflareinsights.com', 'commons.wikimedia.org', 'fonts.googleapis.com', 'fonts.gstatic.com', 'static.cloudflareinsights.com'],
    )
  })

  /*
   * And the content security policy allows each of them, under the directive
   * that governs how it is fetched (AF-76). The smoke test runs the site
   * under the policy enforced, but only with the inputs a test build has: no
   * beacon token, and whatever photographs its routes reach. This holds the
   * policy to the list above instead, so a load host it would refuse fails
   * here, whatever the build environment.
   */
  const directive = (name) => POLICY.split('; ').find((d) => d.startsWith(`${name} `))?.split(' ').slice(1) ?? []
  const allows = (name, host) =>
    directive(name).some((source) => source === `https://${host}` || (source.startsWith('https://*.') && host.endsWith(source.slice('https://*'.length))))

  it('the content security policy allows every host the browser is told to fetch from', () => {
    const governs = {
      'fonts.googleapis.com': 'style-src',
      'fonts.gstatic.com': 'font-src',
      'static.cloudflareinsights.com': 'script-src',
      'cloudflareinsights.com': 'connect-src',
      'commons.wikimedia.org': 'img-src',
      'api.open-meteo.com': 'connect-src',
    }
    const loads = Object.entries(HOSTS).filter(([, [use]]) => use === 'load').map(([host]) => host)
    assert.deepEqual(Object.keys(governs).sort(), loads.sort(), 'a load host has no directive named for it here')
    for (const [host, name] of Object.entries(governs)) assert.ok(allows(name, host), `${name} does not allow ${host}`)
    // And no other source under script-src but quoted keywords and hashes:
    // a host, a scheme or a wildcard is what a missed escape would use.
    assert.deepEqual(
      directive('script-src').filter((source) => !/^'.*'$/.test(source)),
      [BEACON_ORIGIN],
      'script-src allows a source other than the beacon and quoted keywords',
    )
  })

  it('and every stored photograph address, which this source never names', () => {
    const db = new DatabaseSync(join(web, '..', 'f1.db'), { readOnly: true })
    try {
      const hosts = db
        .prepare(
          "SELECT DISTINCT substr(thumb_url, 9, instr(substr(thumb_url, 9), '/') - 1) AS host FROM article_images WHERE thumb_url LIKE 'https://%/%'",
        )
        .all()
        .map(({ host }) => host)
      assert.ok(hosts.length > 0, 'no stored thumb_url to check')
      const refused = hosts.filter((host) => !allows('img-src', host))
      assert.deepEqual(refused, [], 'img-src refuses a host a stored thumb_url names')
    } finally {
      db.close()
    }
  })

  it('the forecast is the app’s alone: the prerenderer neither fetches nor writes one (AF-143)', () => {
    assert.doesNotMatch(prerender, /lib\/forecast\.js|FORECAST_POINT|api\.open-meteo\.com/, 'scripts/prerender.js reaches for the forecast, which the static page must not carry')
    // And the policy names that host under connect-src alone: it answers
    // JSON, so nothing else needs it. Each directive is read as its
    // sources, whole, and a source is the host's when it is that origin or
    // a wildcard or scheme that would also admit it.
    const admits = (source) => ['https://api.open-meteo.com', 'https://*.open-meteo.com', 'https:', '*'].includes(source)
    const naming = POLICY.split('; ')
      .map((d) => d.split(' '))
      .filter(([, ...sources]) => sources.some(admits))
      .map(([name]) => name)
    assert.deepEqual(naming, ['connect-src'])
  })

  it("and the beacon's tag loads from the origin script-src names", () => {
    const [tag] = measurement({ CF_BEACON_TOKEN: TOKEN }).tags
    assert.equal(new URL(tag.match(/ src="([^"]+)"/)[1]).origin, BEACON_ORIGIN)
  })

  it('the policy allows no inline script: the one inline handler is hashed, and nothing else runs inline', () => {
    const index = read(join(web, 'index.html'))
    assert.deepEqual(
      [...index.matchAll(/\son[a-z]+="([^"]*)"/g)].map((m) => m[1]),
      INLINE_HANDLERS,
      "index.html's inline handlers are not exactly those scripts/headers.js hashes",
    )
    // A <script> with neither a src nor a data type is inline code the
    // policy refuses, wherever the markup comes from.
    for (const file of [join(web, 'index.html'), join(web, 'scripts', 'prerender.js'), join(web, 'scripts', 'measurement.js')]) {
      const inline = [...read(file).matchAll(/<script\b(?![^>]*\bsrc=)(?![^>]*type="application\/ld\+json")[^>]*>/g)].map((m) => m[0])
      assert.deepEqual(inline, [], `${rel(file)} writes an inline script the content security policy refuses`)
    }
  })

  it('the tag the build will write carries "spa":false, so one arrival is one count', () => {
    const [tag] = measurement({ CF_BEACON_TOKEN: TOKEN }).tags
    // Against the markup, not against the source that produces it: the whole
    // point of the module.
    assert.match(tag, /^<script type="module" src="https:\/\/static\.cloudflareinsights\.com\/beacon\.min\.js" /)
    assert.match(tag, /data-cf-beacon='\{"token":"[A-Za-z0-9]+","spa":false\}'><\/script>$/)
  })

  it('and the account names what that buys: the address arrived on, counted once', () => {
    assert.match(IN_THIS_TAB, /the address you arrive on, counted once/)
    // "each page you open" was wider than `"spa": false` buys, and this
    // assertion had been relaxed to fit it — the guard following the prose
    // instead of holding it (review finding, #580).
    assert.match(
      IN_THIS_TAB,
      /Moving between pages counts nothing further/,
      'the account no longer says that a route change sends nothing, which is what "spa": false is for',
    )
    assert.match(
      IN_THIS_TAB,
      /the fonts, from Google/,
      'the account names what leaves and omits the fonts, which every page fetches from Google',
    )
    // And, since #580, the half that sentence alone does not carry: the
    // address is the reader's own text on a searched register or the console.
    assert.match(
      IN_THIS_TAB,
      /kept in the address, so arriving at one of those, by reload or by a link, hands it over/,
      'the account no longer says that a search, a filter or a statement is in the address, which the page request carries',
    )
  })

  it('the account claims only what the page leaves true', () => {
    assert.doesNotMatch(
      IN_THIS_TAB,
      /[Nn]othing you look at/,
      'the account promises that nothing you look at is sent, and the beacon sends the page you opened',
    )
    // The clause this replaced. commons.wikimedia.org is fetched on a route
    // change to any page with photographs, so the absolute is not available.
    assert.doesNotMatch(
      IN_THIS_TAB,
      /asks the network for nothing/,
      'the account says a route change fetches nothing, and a photograph is fetched from Wikimedia',
    )
    assert.match(IN_THIS_TAB, /Wikimedia Commons/, 'the account does not name the photographs as something that leaves')
    assert.match(IN_THIS_TAB, /Four things leave/, 'the account counts what leaves wrongly: the beacon, the photographs, the fonts and the forecast')
    assert.match(IN_THIS_TAB, /a request to Open-Meteo for the forecast/, 'the account does not name the forecast, which the home page asks Open-Meteo for (AF-143)')
  })

  it("and the footer's one line keeps to the moment, and its link says that something leaves (IA-31)", () => {
    // The footer carries one line of the account and links the rest. A short
    // form that dropped "as you type it", or a link named "privacy", would
    // read as the absolute the account was rewritten to stop making.
    assert.match(FOOTER_PRIVACY, /is sent as you type it\.$/, 'the footer line claims more than the moment')
    assert.doesNotMatch(FOOTER_PRIVACY, /[Nn]othing (?:you look at|is sent|leaves)/, 'the footer line says nothing leaves')
    assert.match(FOOTER_PRIVACY_LINK, /\bleave\b/, "the footer's link no longer says that something does leave")
  })

  it('neither token is written into the source; both come from the environment', () => {
    assert.match(prerender, /measurement\(process\.env, esc\)/, 'prerender.js no longer reads the environment')
    assert.doesNotMatch(
      read(join(web, 'scripts', 'measurement.js')),
      /"token"\s*:\s*"[A-Za-z0-9]{8,}"/,
      'a literal Web Analytics token is written into measurement.js',
    )
    assert.doesNotMatch(
      prerender,
      /google-site-verification"\s+content="[A-Za-z0-9_-]{20,}"/,
      'a literal Search Console verification string is written into prerender.js',
    )
  })

  it('an unset environment writes no tag at all, and a malformed one writes no tag and says why', () => {
    assert.deepEqual(measurement({}).tags, [])
    for (const bad of ['abc', `abc'><script>`, 'x'.repeat(65)]) {
      const { tags, status } = measurement({ CF_BEACON_TOKEN: bad })
      assert.deepEqual(tags, [], `a token of ${JSON.stringify(bad)} produced a tag`)
      assert.match(status[0], /^beacon\s+OFF — /)
    }
    const { tags } = measurement({ GOOGLE_SITE_VERIFICATION: 'short' })
    assert.deepEqual(tags, [])
  })

  it('and both cases are readable without a deploy log [D-10]', () => {
    assert.match(prerender, /build-status\.txt/, 'prerender.js no longer reports what it wrote for measurement')
    assert.equal(measurement({}).status.length, 2)
    assert.equal(measurement({ CF_BEACON_TOKEN: TOKEN, GOOGLE_SITE_VERIFICATION: VERIFICATION }).status.length, 2)
  })

  /*
   * The claims the front end publishes about what is not sent, in the shapes
   * these claims have actually taken, and why each is true.
   *
   * It is a backstop and not a proof, and says so because a rule that names a
   * property it does not have is worse than no rule (the host table above
   * makes the same point). A sentence has to put "nothing", "never" or "no"
   * in front of one of five verbs to be seen at all: probed, "This site sends
   * nothing about you to anyone", "Your typing is not sent anywhere" and
   * "What you search for is private" all pass it unseen (review finding,
   * #580).
   *
   * That boundary is where it is on evidence, not laziness. Taking "not" as
   * well, and verbs like "reaches" and "shared", was tried in the same sitting
   * and flagged nine innocent sentences across the two READMEs and
   * `changes.js` — "no driver credited twice for the same race; shared
   * fastest laps recorded as shared", "not the one already stored". A sweep
   * that cries wolf nine times gets its allowlist padded until it means
   * nothing. What this one catches is every wording this project has so far
   * written, and any reuse of one of them somewhere it is not true.
   *
   * The two tests above pin IN_THIS_TAB, which is the sentence PD-0 rewrote
   * when the beacon went in. It was not the only claim, and the first version
   * of this test — which looked for the word "nothing" in two directories —
   * was not the whole sweep either. What the review of #580 established is
   * why: this site puts reader input in the address, and the request for a
   * page carries its query. `Sql.jsx` writes the typed statement to `?q=`,
   * and `urlstate.js` writes a register's search, filters and sort there too
   * (IA-08). So an arrival at one of those addresses — a reload, a bookmark,
   * a restored session, a shared link — sends what the reader typed to the
   * server the page comes from, which is Cloudflare's. The beacon does not:
   * it drops the query string before it sends (PM-52, measured in
   * docs/MEASUREMENT.md). "Nothing you type is sent anywhere" was false on
   * the one page it was written for.
   *
   * The claims below are therefore about the moment, not the lifetime: what
   * you type is not sent *as you type it*, which is true and stays true, and
   * the footer names the address separately. Every match has to be declared
   * with the reason it is true, so the next rewrite of the prose argues its
   * case here rather than passing a pattern.
   */
  const SCOPED = [
    [
      'src/lib/site.js',
      /nothing you search for, sort or type is sent as you do it/,
      'the account on /data, the footer until IA-31: true of the moment, and the sentence after it names the address',
    ],
    [
      'src/lib/site.js',
      /nothing you search for is sent as you type it/,
      "the footer's one line since IA-31: home's claim, and its link names what does leave",
    ],
    [
      '../docs/MEASUREMENT.md',
      /nothing you search for is sent\s*as you type it/,
      "the account of the footer's one line, quoting it",
    ],
    ['src/queries/home.js', /nothing you search for is sent as you type it/, "home's standfirst: the same claim, narrower"],
    [
      'src/lib/site.js',
      // The match begins at the claim word, so the pattern does too.
      /nothing further — but a search, a filter or a SQL statement is kept in the address/,
      'true while the tag carries "spa": false, which the assertion above pins',
    ],
    [
      'src/pages/Sql.jsx',
      /Nothing you type is sent as you write it either/,
      "the console's own note, in the app: the same sentence the prerendered lede carries",
    ],
    [
      '../docs/MEASUREMENT.md',
      /nothing further; and a search, a filter or a SQL statement is \*\*kept in the address\*\*/,
      'the account of IN_THIS_TAB, quoting it',
    ],
    [
      'scripts/prerender.js',
      /Nothing you type is sent as you write it &mdash; though running a statement keeps/,
      'the console: the denial and its limit in one sentence',
    ],
    [
      'README.md',
      /Nothing you query leaves the tab as you type it; the statement is kept in/,
      'web/README.md, the same claim for a reader of the source',
    ],
    [
      'src/queries/sources.js',
      /No pixels are stored/,
      'about the photographs, not the reader: commons.js stores a reference (AF-07)',
    ],
    ['README.md', /never sent to a server/, 'web/README.md on fragments, the history of the hash router, and true of them'],
    ['../README.md', /No image is stored/, 'the project README on article_images, the same as sources.js'],
    [
      '../docs/MEASUREMENT.md',
      /nothing you search for, sort or type is sent \*\*as you do it\*\*/,
      'the account of IN_THIS_TAB, quoting it',
    ],
    [
      '../docs/MEASUREMENT.md',
      /[Nn]othing you look at or type is sent\s*anywhere/,
      'the wording this replaced, quoted as history and marked as such',
    ],
  ]

  it('every published claim about what is not sent says why it is true', () => {
    const files = [
      ...sourceFiles(join(web, 'src'), /\.jsx?$/),
      ...sourceFiles(join(web, 'scripts'), /\.m?js$/),
      join(web, 'index.html'),
      join(web, 'README.md'),
      // The documents make the same claims in the same present tense, and are
      // read by anyone the site sends there. MEASUREMENT.md carried the
      // retracted absolute for a day because nothing looked here (#580).
      join(web, '..', 'README.md'),
      join(web, '..', 'docs', 'MEASUREMENT.md'),
    ]
    const undeclared = []
    for (const file of files) {
      // Comments quote the claims these replaced, deliberately and at length;
      // they are the record of why, not something a reader is told. Markdown
      // and HTML are read whole.
      const prose = /\.(jsx?|mjs)$/.test(file)
        ? read(file)
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/^\s*\/\/.*$/gm, '')
        : read(file)
      // No terminal full stop required, and "never"/"no" as well as "nothing":
      // the review got `Nothing is stored or tracked`, `Your query is never
      // sent anywhere.` and the no-period form of the removed sentence past
      // the first version of this.
      for (const [claim] of prose.matchAll(
        /\b(?:nothing|never|no)\b[^.<>{}]{0,90}?\b(?:sent|leaves?|stored|tracked|kept)\b[^.]{0,90}/gi,
      )) {
        // A published sentence is often written across a `' + '` join; the
        // reader sees one sentence, so the test reads one too.
        const flat = claim
          .replace(/['"]\s*\+\s*['"]/g, '')
          .replace(/\s+/g, ' ')
          .trim()
        // Declared per file, not per pattern: a reason that is true of
        // `sources.js` is not a licence to write the same words anywhere
        // else, which a pattern-only allowlist would have granted (review
        // finding, #580).
        // Exact, not endsWith: `README.md` is a suffix of `../README.md`, so
        // the first version of this binding let a web/README.md declaration
        // license those words in the project README (review finding, #580).
        const declared = SCOPED.some(([where, pattern]) => rel(file) === where && pattern.test(flat))
        if (!declared) undeclared.push(`${rel(file)}: ${flat}`)
      }
    }
    assert.deepEqual(
      undeclared,
      [],
      `undeclared claim(s) about what is not sent:\n  ${undeclared.join('\n  ')}\n` +
        'Say when it is true — as you type, as you read — and add it to SCOPED with that reason.',
    )
  })
})

describe('type, weight and spacing are steps on the scales in tokens.css (VD-03)', () => {
  // app.css had twenty-two font sizes, six weights and twenty-eight spacing
  // values, none of them named, and each new component picked a number of
  // its own - 12, 12.5, 13 and 13.5px all in use at once. The scales are in
  // tokens.css; this is what keeps a literal from creeping back, which is
  // the drift the scales exist to stop. A value that is not a step is either
  // made one in tokens.css or declared below with its reason.
  const tokens = read(join(web, 'src', 'styles', 'tokens.css'))
  const app = read(join(web, 'src', 'styles', 'app.css')).replace(/\/\*[\s\S]*?\*\//g, '')
  const declarations = (props) =>
    [...app.matchAll(/(?<=[{;\s])([a-z-]+)\s*:\s*([^;{}]+?)\s*(?=;|})/g)]
      .filter((m) => props.test(m[1]))
      .map((m) => ({ prop: m[1], value: m[2] }))
  const defined = new Map([...tokens.matchAll(/--((?:size|weight|space)-[a-z0-9]+):\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]))
  const px = (name) => Number.parseFloat(defined.get(name))

  // Relative on purpose: monospace set 0.92em of whatever it sits in, because
  // its x-height is larger than Saira's (tokens.css says why), and the em
  // padding and margin that belong to inline code and running prose. Spacing
  // may also be a fraction of the viewport - the search palette sits 10vh down -
  // which no fixed step could stand in for.
  const RELATIVE = /^-?[0-9.]+em$/
  const VIEWPORT = /^[0-9.]+(vh|vw)$/
  const SPACE_LITERAL = new Set(['0', 'auto', '1px', '-1px'])
  // The grid's gutter is a step under the name of its role (tokens.css), and
  // so is a table row's padding, which changes step at --bp-desktop (VD-95).
  const GUTTER = 'var(--gutter)'
  const ROLES = new Set([GUTTER, 'var(--row-pad)'])
  // Derived from steps, each with its reason; the test below checks its sum.
  const DERIVED = {
    'calc(var(--row-pad) - (var(--row-leading-wrap) - var(--row-leading)) * 0.5em)':
      "a wrapping cell's padding: the row's, less the leading it keeps beyond the row's (VD-95)",
  }

  it('every font-size, font and font-weight in app.css is a step, or relative', () => {
    const off = declarations(/^font(-size|-weight)?$/)
      .filter(({ prop, value }) => {
        if (prop === 'font-size') return !/^var\(--size-[a-z0-9]+\)$/.test(value) && !RELATIVE.test(value)
        if (prop === 'font-weight') return !/^var\(--weight-[a-z]+\)$/.test(value) && value !== 'inherit'
        return value !== 'inherit' && !/^var\(--size-[a-z0-9]+\)\//.test(value)
      })
      .map(({ prop, value }) => `${prop}: ${value}`)
    assert.deepEqual(off, [], `off the scale:\n  ${off.join('\n  ')}\nUse a --size-* or --weight-* step from tokens.css.`)
  })

  it('every padding, margin and gap in app.css is a step, 0, a 1px hairline or relative', () => {
    const off = []
    for (const { prop, value } of declarations(/^(padding|margin)(-[a-z-]+)?$|^(row-|column-)?gap$/)) {
      if (Object.hasOwn(DERIVED, value)) continue
      const parts = value.match(/calc\(-1 \* var\(--space-\d+\)\)|var\(--space-\d+\)|\S+/g)
      for (const part of parts) {
        if (/^(calc\(-1 \* )?var\(--space-\d+\)\)?$/.test(part) || ROLES.has(part) || SPACE_LITERAL.has(part) || RELATIVE.test(part) || VIEWPORT.test(part)) continue
        off.push(`${prop}: ${value}`)
        break
      }
    }
    assert.deepEqual(off, [], `off the scale:\n  ${off.join('\n  ')}\nUse a --space-* step from tokens.css.`)
  })

  it('a spacing role is a step wherever tokens.css sets it, and a row is no tighter than 24 px (VD-95)', () => {
    // A role name passes the test above on trust, so its value is read here:
    // every definition, in :root and in each breakpoint's block.
    for (const role of ROLES) {
      const name = role.slice('var(--'.length, -1)
      const values = [...tokens.matchAll(new RegExp(`--${name}:\\s*([^;]+);`, 'g'))].map((m) => m[1].trim())
      assert.ok(values.length > 0, `--${name} is defined nowhere in tokens.css`)
      const off = values.filter((v) => !/^var\(--space-\d+\)$/.test(v))
      assert.deepEqual(off, [], `--${name} is set off the scale: ${off.join(', ')}`)
    }
    // The compact row is a target's pitch: its rule, two paddings and a line
    // of a table's type are at least 24 px, so links a row apart keep WCAG
    // 2.5.8's spacing. Read off the tokens, not restated.
    const pads = [...tokens.matchAll(/--row-pad:\s*var\(--(space-\d+)\);/g)].map((m) => px(m[1]))
    const leads = [...tokens.matchAll(/--row-leading:\s*([0-9.]+);/g)].map((m) => Number(m[1]))
    assert.ok(pads.length >= 2 && pads.length === leads.length, `--row-pad and --row-leading are set together, at each density (${pads.length}, ${leads.length})`)
    const type = read(join(web, 'src', 'styles', 'app.css')).match(/(?<=^|\n)table \{[^}]*font-size:\s*var\(--(size-\d+)\)/)
    assert.ok(type, "app.css sets the table's type on a --size step")
    const pitches = pads.map((pad, i) => 1 + 2 * pad + leads[i] * px(type[1]))
    const tight = pitches.filter((pitch) => pitch < 24)
    assert.deepEqual(tight, [], `a row pitch under 24 px: ${pitches.map((p) => p.toFixed(2)).join(', ')}`)
    // A wrapping cell gives its extra leading back out of the row's padding,
    // which must leave some: a negative padding is dropped, and the cell
    // would then hold its row taller than its neighbours.
    const wrap = [...tokens.matchAll(/--row-leading-wrap:\s*([0-9.]+);/g)].map((m) => Number(m[1]))
    assert.equal(wrap.length, 1, '--row-leading-wrap is one value, at both densities')
    const left = pads.map((pad, i) => pad - ((wrap[0] - leads[i]) * px(type[1])) / 2)
    assert.ok(left.every((pad) => pad >= 0), `a wrapping cell's padding is negative: ${left.map((p) => p.toFixed(2)).join(', ')}`)
  })

  it('every step app.css names is defined in tokens.css', () => {
    const used = new Set([...app.matchAll(/var\(--((?:size|weight|space)-[a-z0-9]+)\)/g)].map((m) => m[1]))
    const missing = [...used].filter((name) => !defined.has(name))
    assert.deepEqual(missing, [], `named in app.css, defined nowhere: ${missing.join(', ')}`)
  })

  // A step taken out of a scale keeps its hole rather than renumbering the
  // rest, so that every rule and document naming --size-2 to --size-11 still
  // names the same size. Each is declared with the item that retired it.
  const RETIRED = {
    'size-1': 'VD-91 (DR-02): 10px, for eyebrows, pills and the sort arrow, flagged undersized on 8 of 9 pages',
  }

  it('a retired step is defined nowhere and used nowhere, and no type is set under 11px (VD-91)', () => {
    const used = new Set([...app.matchAll(/var\(--((?:size|weight|space)-[a-z0-9]+)\)/g)].map((m) => m[1]))
    for (const name of Object.keys(RETIRED)) {
      assert.ok(!defined.has(name), `--${name} is declared retired and still defined in tokens.css`)
      assert.ok(!used.has(name), `--${name} is declared retired and still used in app.css`)
    }
    const small = [...defined.keys()].filter((name) => /^size-\d+$/.test(name) && px(name) < 11)
    assert.deepEqual(small, [], `type steps under 11px: ${small.join(', ')}`)
  })

  // VD-91 (DR-02). Monospace is machine text: SQL, code, a key, a URL - what
  // a reader copies into something else. Caps and tracking are the display
  // face's, on a heading set in Saira Condensed. A label, a column head, a
  // count and the dateline above an h1 are Saira 500, sentence case and
  // untracked: the tracked monospace caps that carried them were the site's
  // strongest sign of being generated, and a register creeps back one rule
  // at a time. A new selector in either list says why it belongs there.
  const MACHINE = {
    code: 'code', kbd: 'a key', pre: 'code', 'textarea.sql': 'the SQL console', '.mono': 'declared machine text',
    '.search-trigger kbd': 'the search shortcut, a key', '.cite .url': 'a URL',
    '.schema-list .cols': "a table's column names, as SQL writes them", '.schema-list .ddl pre': 'DDL',
    '.tag-id': 'an engine id beside its team, as the database stores it',
  }
  // A section head, the session sheets' summary set as one, and a car's and a
  // circuit's name on its card left this list in VD-96 (DR-03): condensed
  // capitals are the page title's, and every heading under it is in the words
  // as written. The wordmark is the site's name, not a heading.
  const DISPLAY_CAPS = {
    '.wordmark b': 'the wordmark',
    '.page h1': 'the page title',
    // The homepage review's round two: the champion's name over their car,
    // set as a broadcast's title card sets it - a display heading.
    '.champion-band .season-plate-name': "the champion's name on home's band",
  }
  it('monospace is set only on machine text, and caps and tracking only on display headings (VD-91)', () => {
    const rules = [...app.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => ({ selectors: m[1].split(',').map((s) => s.trim().replace(/\s+/g, ' ')), body: m[2] }))
    const mono = []
    const caps = []
    const monoSeen = new Set()
    const capsSeen = new Set()
    // Any value of font or font-family that names the machine face, by token
    // or by keyword.
    const MONO = /(?:^|[;\s])font(?:-family)?\s*:[^;]*(?:var\(--mono\)|\bmonospace\b)/
    // Tracking counts when it is positive, in any unit: a display face closed
    // up by a fraction is optical, not a register.
    const tracked = (body) => [...body.matchAll(/letter-spacing\s*:\s*([^;]+)/g)].some((m) => Number.parseFloat(m[1]) > 0)
    const CAPS = /text-transform\s*:\s*uppercase|small-caps|font-variant-caps\s*:\s*(?!normal)/
    for (const { selectors, body } of rules) {
      if (MONO.test(body)) {
        for (const selector of selectors) {
          monoSeen.add(selector)
          if (!(selector in MACHINE)) mono.push(selector)
        }
      }
      if (CAPS.test(body) || tracked(body)) {
        for (const selector of selectors) {
          capsSeen.add(selector)
          if (!(selector in DISPLAY_CAPS)) caps.push(selector)
        }
      }
    }
    assert.deepEqual(mono, [], `monospace on what is not machine text:\n  ${mono.join('\n  ')}\nSet it in Saira (a figure takes .num's tabular-nums), or declare it in MACHINE with why.`)
    assert.deepEqual(caps, [], `tracked or uppercase outside a display heading:\n  ${caps.join('\n  ')}\nA label is Saira 500, sentence case, untracked; a heading is declared in DISPLAY_CAPS.`)
    const stale = Object.keys(MACHINE).filter((s) => !monoSeen.has(s))
    assert.deepEqual(stale, [], 'declared machine text, and no longer set in monospace: take it out of MACHINE')
    const staleCaps = Object.keys(DISPLAY_CAPS).filter((s) => !capsSeen.has(s))
    assert.deepEqual(staleCaps, [], 'declared a display heading in capitals, and no longer set in them: take it out of DISPLAY_CAPS')
  })

  // VD-96 (DR-03). The text serif is prose's voice: the sentences a reader
  // reads rather than scans. A label, a tile, a table, a pill, a control and
  // a heading stay in Saira, and a register creeps across one rule at a
  // time, so every rule that sets the serif names a role declared here.
  const PROSE = {
    '.lede': "a page's lede", '.section > .note': "a section's intro", 'p.note': 'a note under a block',
    '.note-box': 'a note box', '.table-foot > span': "a table's source line, not the controls beside it",
    '.table-how p': 'how a column is derived', '.figure-note': "a figure's note", '.source-note': 'a source line',
    '.disagreement-why': "a recorded disagreement's reading", '.disagreement-pointer': "the line pointing to a race's folded disagreements", 'p.measure': 'running text at the measure, as on /data',
    'p.faint': 'a faint line of running text: the footer credit, a caveat', '.livery-band span': 'the sentence under a livery band',
    '.livery-ribbon-credit': 'the sentence under a livery ribbon',
  }
  it('the text serif is set only on prose, and never on a heading (VD-96)', () => {
    const rules = [...app.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => ({ selectors: m[1].split(',').map((s) => s.trim().replace(/\s+/g, ' ')), body: m[2] }))
    // The token or the generic keyword; sans-serif is not it.
    const SERIF = /(?:^|[;\s])font(?:-family)?\s*:[^;]*(?:var\(--serif\)|(?<![-\w])serif\b)/
    const off = []
    const seen = new Set()
    for (const { selectors, body } of rules) {
      if (!SERIF.test(body)) continue
      for (const selector of selectors) {
        seen.add(selector)
        if (!(selector in PROSE)) off.push(selector)
      }
    }
    assert.deepEqual(off, [], `the serif on what is not prose:\n  ${off.join('\n  ')}\nA label, a control or a heading is Saira; a prose role is declared in PROSE with what it is.`)
    const stale = Object.keys(PROSE).filter((s) => !seen.has(s))
    assert.deepEqual(stale, [], 'declared prose, and no longer set in the serif: take it out of PROSE')
    const heads = Object.keys(PROSE).filter((s) => /\bh[1-6]\b|summary/.test(s) || s in DISPLAY_CAPS)
    assert.deepEqual(heads, [], 'a heading declared as prose')
    // A pill inside a source line is a label still: it names its face rather
    // than inheriting the line's.
    const pill = rules.find((r) => r.selectors.includes('.pill'))
    assert.ok(pill && /font-family\s*:\s*var\(--sans\)/.test(pill.body), '.pill sets the label face, var(--sans), so a pill in prose is not set in the serif')
    // The token names the face chosen, and only that one serif.
    assert.match(tokens, /--serif:\s*'Source Serif 4',/, '--serif leads with Source Serif 4, the face the maintainer chose on #928')
  })

  it('each scale ascends, and neighbouring type sizes are at least 9% apart', () => {
    // A scale whose neighbours cannot be told apart is the defect again under
    // another name: 12.5px and 13px were two steps in all but effect.
    for (const [family, floor] of [
      ['size', 1.09],
      ['space', 1.1],
    ]) {
      const steps = [...defined.keys()]
        .filter((name) => new RegExp(`^${family}-\\d+$`).test(name))
        .sort((a, b) => Number(a.split('-')[1]) - Number(b.split('-')[1]))
      assert.ok(steps.length >= 8, `${steps.length} --${family}-* steps`)
      const numbers = steps.map((name) => Number(name.split('-')[1]))
      const expected = Array.from({ length: Math.max(...numbers) }, (_, i) => i + 1).filter((n) => !(`${family}-${n}` in RETIRED))
      assert.deepEqual(numbers, expected, `--${family}-* is numbered 1..n without a hole, but for a step declared in RETIRED`)
      for (let i = 1; i < steps.length; i++) {
        const ratio = px(steps[i]) / px(steps[i - 1])
        assert.ok(ratio >= floor, `--${steps[i]} is ${ratio.toFixed(3)}x --${steps[i - 1]}, under ${floor}`)
      }
    }
  })
})

describe('the design system holds its grid: widths, breakpoints and tokens (VD-78, DP-08)', () => {
  // Thirteen layout changes on 5 and 6 October each fixed one page well and
  // together left five two-column systems, seven text widths and seven
  // breakpoints, because nothing written down said a width was wrong. The
  // grid in tokens.css is that statement (docs/design-system.md section 2);
  // these are the parts of it a pattern can hold. smoke.mjs measures the
  // rest, the edges on a rendered page. A deviation is declared here, by
  // name, with its reason and the issue that removes it.
  const tokens = read(join(web, 'src', 'styles', 'tokens.css'))
  const appRaw = read(join(web, 'src', 'styles', 'app.css'))
  // Comments blanked rather than removed, so an index still finds its line.
  const blank = (text) => text.replace(/\/\*[\s\S]*?\*\//g, (c) => c.replace(/[^\n]/g, ' '))
  const app = blank(appRaw)
  const lineOf = (text, index) => text.slice(0, index).split('\n').length
  const breakpoints = new Map([...tokens.matchAll(/--(bp-[a-z]+):\s*(\d+)px;/g)].map((m) => [Number(m[2]), m[1]]))

  it('tokens.css names the grid: columns, gutter, spans, measures and breakpoints', () => {
    for (const name of ['--columns', '--gutter', '--col', '--measure', '--measure-small', '--bp-tablet', '--bp-desktop']) {
      assert.match(tokens, new RegExp(`${name}:`), `${name} is defined`)
    }
    assert.deepEqual([...breakpoints.keys()].sort((a, b) => a - b), [768, 1180], 'the two breakpoints the bands turn on')
    assert.match(appRaw, /^main \{[^}]*container-type: inline-size;/m, 'main is the container a span counts its columns off')
  })

  // The width equivalent of VD-03's scale test. A layout width is a span of
  // the grid, a measure, the page or the full width; anything else - a
  // control, a swatch, a cell's measure inside its table, an overlay - says
  // what it is in a comment on its own line, where a reviewer reads it.
  it('every width, min-width, max-width and grid-template-columns in app.css is on the grid, or says why', () => {
    // A value on the grid is made of nothing but these parts: a span, a
    // measure, the page, or a track that takes what the spans leave.
    const PARTS = /var\(--(span-\d+|measure(-small)?|page)\)|minmax\(0, 1fr\)/g
    const FULL = new Set(['100%', 'auto', 'none', 'max-content', 'min-content', 'fit-content', '0', '1px'])
    // Two halves a gutter apart are two spans at any even column count.
    const HALVES = 'repeat(2, minmax(0, 1fr))'
    const off = []
    for (const m of app.matchAll(/(?<=[{;\s])(width|min-width|max-width|grid-template-columns)\s*:\s*([^;{}]+?)\s*;/g)) {
      const value = m[2]
      if (FULL.has(value) || value === HALVES || value.replace(PARTS, '').trim() === '') continue
      const at = lineOf(app, m.index)
      const source = appRaw.split('\n')[at - 1]
      const end = source.indexOf(';', source.indexOf(m[1]))
      // A reason is a sentence, not a ditto: three words at least.
      const reason = end >= 0 ? /\/\*([\s\S]*)\*\//.exec(source.slice(end))?.[1].trim() : null
      if (reason && reason.split(/\s+/).length >= 3) continue
      off.push(`app.css:${at} ${m[1]}: ${value}`)
    }
    assert.deepEqual(off, [], `a width off the grid, with no reason beside it:\n  ${off.join('\n  ')}\nUse a --span-* or --measure* token, or say on the line what the width is for.`)
  })

  // A custom property cannot stand in a media query, so the breakpoints are
  // literals in app.css and this is what keeps them two. The range form only:
  // `width < 768px` and `width >= 768px` meet without the 767.98 a
  // max-width/min-width pair needs, and cannot overlap by a pixel.
  it('every breakpoint in app.css and lib/table.js is one of the tokens', async () => {
    const off = []
    const used = new Set()
    for (const m of app.matchAll(/@media\s+([^{]+)\{/g)) {
      const query = m[1].trim()
      if (!/width/.test(query)) continue
      if (/(min|max)-width/.test(query)) off.push(`app.css:${lineOf(app, m.index)} ${query} (write it as a range: width < N or width >= N)`)
      for (const px of query.matchAll(/(\d+(?:\.\d+)?)px/g)) {
        if (breakpoints.has(Number(px[1]))) used.add(Number(px[1]))
        else off.push(`app.css:${lineOf(app, m.index)} ${query}`)
      }
    }
    const { PHONE } = await import('../src/lib/table.js')
    for (const px of PHONE.matchAll(/(\d+)px/g)) if (!breakpoints.has(Number(px[1]))) off.push(`lib/table.js PHONE ${PHONE}`)
    assert.deepEqual(off, [], `a breakpoint that is not --bp-tablet or --bp-desktop:\n  ${off.join('\n  ')}`)
    assert.deepEqual([...used].sort((a, b) => a - b), [...breakpoints.keys()].sort((a, b) => a - b), 'every breakpoint token is a query app.css turns on')
  })

  // docs/design-system.md section 2, *Spacing*: card siblings are one gap
  // apart (VD-86). The design pass counted five - photographs 12, onward
  // cards 10, the outline strip 8, the outline grid 16, record cards 12 and 8
  // on a phone. Every rule for a card grid, at every width, gaps them by
  // --space-6, and each grid has a gap to read, so a renamed class fails
  // here rather than passing on nothing.
  it('every card grid gaps its cards by --space-6, at every width (VD-86)', () => {
    const CARD_GRIDS = ['.photo-grid', '.record-cards', '.onward > div', '.outline-grid', '.outline-strip', '.won-at', '#prerendered .cards']
    const gaps = new Map(CARD_GRIDS.map((selector) => [selector, []]))
    for (const m of app.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
      const selectors = m[1].split(',').map((part) => part.trim())
      for (const selector of selectors) {
        if (!gaps.has(selector)) continue
        for (const gap of m[2].matchAll(/(?<=[{;\s])((?:row-|column-)?gap)\s*:\s*([^;]+?)\s*;/g)) {
          gaps.get(selector).push(`app.css:${lineOf(app, m.index + m[1].length)} ${gap[1]}: ${gap[2]}`)
        }
      }
    }
    const none = CARD_GRIDS.filter((selector) => gaps.get(selector).length === 0)
    assert.deepEqual(none, [], `a card grid with no gap in app.css to read: ${none.join(', ')}`)
    const off = [...gaps.values()].flat().filter((line) => !line.endsWith(': var(--space-6)'))
    assert.deepEqual(off, [], `a card grid off the one gap:\n  ${off.join('\n  ')}`)
  })

  // VD-60 (#615): fifteen inline style literals sat outside the scales,
  // where the stylesheet tests could not see them, and an inline style also
  // outranks every rule, so a page's gap could not be changed from app.css.
  // A computed value - a width from the data, a colour from a livery - is
  // not a literal and stays inline.
  it('no style={{ }} in the pages, components or charts writes a size as a literal (VD-60)', () => {
    const SIZED = /^(margin|padding|gap|rowGap|columnGap|width|height|minWidth|maxWidth|minHeight|maxHeight|fontSize|fontWeight|lineHeight|letterSpacing|borderRadius|top|right|bottom|left|inset)/
    const literal = /^(-?\d+(\.\d+)?|'[^']*\d[^']*'|"[^"]*\d[^"]*"|`[^`$]*\d[^`$]*`)$/
    const top = readdirSync(join(web, 'src')).filter((f) => f.endsWith('.jsx')).map((f) => join(web, 'src', f))
    const files = [...top, ...['pages', 'components', 'charts'].flatMap((dir) => sourceFiles(join(web, 'src', dir), /\.jsx$/))]
    const off = []
    for (const file of files) {
      const source = read(file)
      for (const m of source.matchAll(/style=\{\{([\s\S]*?)\}\}/g)) {
        for (const entry of m[1].split(',')) {
          const pair = /^\s*([A-Za-z]+)\s*:\s*([\s\S]+?)\s*$/.exec(entry)
          if (pair && SIZED.test(pair[1]) && literal.test(pair[2])) off.push(`${rel(file)}:${lineOf(source, m.index)} ${pair[1]}: ${pair[2]}`)
        }
      }
    }
    assert.deepEqual(off, [], `an inline size the scales cannot see:\n  ${off.join('\n  ')}\nGive it a class in app.css, on a --space-* or --size-* step.`)
  })

  // Holding a token the stylesheet never uses is the one choice the design
  // system rules out (section 2): it is a claim the page does not make. The
  // breakpoints are held by the test above, and a racing colour is named by
  // lib/racingColours.js rather than written out.
  // Empty since VD-84 (#871) set the one hero figure in the middle register,
  // --size-9/10/11, the last tokens declared here.
  const UNUSED = {}
  it('every token tokens.css defines is used somewhere, or is declared here', () => {
    const files = [...sourceFiles(join(web, 'src')), ...sourceFiles(join(web, 'scripts'))]
    const corpus = files.map(read).join('\n')
    const named = new Set(Object.values(COLOURS).map((c) => c.token))
    const defined = [...new Set([...tokens.matchAll(/^\s*--([a-z0-9-]+):/gm)].map((m) => m[1]))]
    const unused = defined.filter(
      (name) => !name.startsWith('bp-') && !named.has(name) && !corpus.includes(`var(--${name})`) && !corpus.includes(`var(--${name},`),
    )
    assert.deepEqual(unused.filter((name) => !(name in UNUSED)), [], 'defined in tokens.css and used nowhere')
    const stale = Object.keys(UNUSED).filter((name) => !unused.includes(name))
    assert.deepEqual(stale, [], 'declared unused, and now used: take it out of UNUSED')
  })

  // 2.4.7. A rule that unsets a control's outline - `all: unset` takes it
  // with everything else, and outranks the global :focus-visible ring by
  // specificity - must draw a ring of its own, or a keyboard reader loses
  // their place on every element it matches. axe cannot see this; the sort
  // buttons went without a ring from 5 September to the design pass.
  const NO_RING = {
    '.page h1:focus': 'not a control: the h1 takes focus on navigation so a screen reader announces the page',
    '.app > main:focus': 'not a control: main takes focus from the skip link, for the same reason',
    '.palette input:focus': "the search palette's one field, which holds focus from the moment the dialog opens; its caret is the cue",
  }
  it('every rule that unsets an outline has a :focus-visible ring beside it, or is declared here', () => {
    const rules = [...app.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => ({ selectors: m[1].split(',').map((s) => s.trim().replace(/\s+/g, ' ')), body: m[2] }))
    const ringed = new Set(rules.flatMap((r) => r.selectors).filter((s) => s.endsWith(':focus-visible')).map((s) => s.slice(0, -':focus-visible'.length)))
    const off = []
    for (const rule of rules) {
      if (!/\ball:\s*unset\b|\boutline:\s*(none|0)\b/.test(rule.body)) continue
      for (const selector of rule.selectors) {
        if (selector.endsWith(':focus-visible') || ringed.has(selector) || selector in NO_RING) continue
        off.push(selector)
      }
    }
    assert.deepEqual(off, [], `unsets the focus ring and draws none of its own:\n  ${off.join('\n  ')}\nAdd \`<selector>:focus-visible { outline: ... }\`.`)
    const stale = Object.keys(NO_RING).filter((s) => ringed.has(s))
    assert.deepEqual(stale, [], 'declared ringless, and now ringed: take it out of NO_RING')
  })
})

describe('one figure grammar: the heading names the figure, and the note goes under it in 50 words (VD-80, DP-04)', () => {
  // docs/design-system.md section 8, test 6. Every figure had an h2 and a
  // bold title of its own, and two caption orders: the note under the plot on
  // the three lead figures VD-67 reached, above it everywhere else, at up to
  // 126 words. smoke.mjs holds the rendered figures on its routes; this holds
  // the source, so a page cannot bring a second title back between visits,
  // and holds every note builder to the 50 words at its longest.
  const figureSource = read(join(web, 'src', 'charts', 'Figure.jsx'))
  const prerender = read(join(web, 'scripts', 'prerender.js'))
  const lineOf = (text, index) => text.slice(0, index).split('\n').length

  // The props of each <Figure ...> element: from the tag to the > that closes
  // it at brace depth zero, so an arrow function's => inside a prop is not
  // taken for the end of the tag.
  const figureTags = (source) => {
    const tags = []
    for (const m of source.matchAll(/<Figure\b/g)) {
      let depth = 0
      let at = m.index + m[0].length
      for (; at < source.length; at += 1) {
        const c = source[at]
        if (c === '{') depth += 1
        else if (c === '}') depth -= 1
        else if (c === '>' && depth === 0 && source[at - 1] !== '=') break
      }
      tags.push({ index: m.index, props: source.slice(m.index, at) })
    }
    return tags
  }

  it('no page passes a figure a title, and Figure takes none', () => {
    const files = ['pages', 'components', 'charts'].flatMap((dir) => sourceFiles(join(web, 'src', dir), /\.jsx$/))
    const off = []
    let figures = 0
    for (const file of files) {
      const source = read(file)
      for (const { index, props } of figureTags(source)) {
        figures += 1
        if (/\stitle=/.test(props)) off.push(`${rel(file)}:${lineOf(source, index)}`)
      }
    }
    assert.ok(figures >= 14, `found ${figures} <Figure> elements; the scan has stopped finding them`)
    assert.deepEqual(off, [], `a figure with a second title; the heading above it is its name:\n  ${off.join('\n  ')}`)
    assert.doesNotMatch(/export default function Figure\(\{([^}]*)\}/.exec(figureSource)?.[1] ?? '', /\btitle\b/, 'Figure takes a title prop')
    assert.doesNotMatch(figureSource, /<figcaption/, 'Figure renders a figcaption, which is a second name')
  })

  it('Figure takes its note as a prop and renders it under the plot, named as the description', () => {
    assert.match(/export default function Figure\(\{([^}]*)\}/.exec(figureSource)?.[1] ?? '', /\bnote\b/)
    const body = figureSource.indexOf('className="figure-body"')
    const noteAt = figureSource.indexOf('className="figure-note"')
    assert.ok(body > 0 && noteAt > body, 'the note is rendered after the plot')
    assert.match(figureSource, /aria-describedby=\{note \? noteId : undefined\}/)
    assert.match(figureSource, /aria-label=\{name \?\? undefined\}/, 'the figure is named from its heading')
  })

  it('the static half frames every figure the same way', () => {
    assert.doesNotMatch(prerender, /<figure class="figure"[^>]*>\s*<figcaption/, 'a static figure with a caption title')
    const helper = /const figure = \(([^)]*)\) =>\n([\s\S]*?)\n\n/.exec(prerender)
    assert.ok(helper, 'prerender.js has no figure() helper')
    assert.ok(helper[2].indexOf('figure-body') < helper[2].indexOf('figure-note'), "the static note follows the drawing, as the app's does")
    // Every static chart figure goes through the helper.
    assert.equal((prerender.match(/<figure class="figure"/g) ?? []).length, 1, 'a static figure written out by hand rather than through figure()')
  })

  it("the race page's Copernicus credit is the database's, not typed (AF-142, AF-149)", async () => {
    // verify.py holds meta.copernicus_credit to ATTRIBUTION.md word for word,
    // its year the harvest's; the page reads it rather than keeping a copy.
    const { RACE_WEATHER } = await import('../src/queries/race.js')
    assert.match(RACE_WEATHER, /SELECT value FROM meta WHERE key = 'copernicus_credit'\) AS credit/, 'the weather query does not read the credit')
    for (const file of [join(web, 'src', 'queries', 'race.js'), join(web, 'src', 'pages', 'Race.jsx'), join(web, 'scripts', 'prerender.js')]) {
      assert.doesNotMatch(read(file), /Copernicus Climate Change Service information/, `${file} types the credit`)
    }
  })

  it('every note builder is 50 words at its longest', async () => {
    const { gridFlagNote, stintsNote } = await import('../src/queries/race.js')
    const { finishesFigureNote, thisSeasonFigureNote } = await import('../src/queries/driver.js')
    const records = await import('../src/queries/records.js')
    const { clinchNote, progressionNote, reachNote } = await import('../src/queries/season.js')
    const { chartNote } = await import('../src/queries/home.js')
    const { CHASSIS_NOTE } = await import('../src/queries/quality.js')
    const { startsNote } = await import('../src/queries/circuit.js')
    const { colourSource } = await import('../src/lib/liveries.js')
    const livery = colourSource([{ kind: 'livery' }])
    const national = colourSource([{ kind: 'national' }])
    const both = colourSource([{ kind: 'livery' }, { kind: 'national' }])
    const many = records.LEADERS_DRAWN + 10
    const notes = {
      // Every conditional sentence at once: a car out and a shared drive.
      'grid to flag': gridFlagNote([{ out: true, entry: { shared_drive: 1 } }]),
      // A gap in the record, a car out, and stops on the lap a car went out.
      stints: stintsNote([{ stops: [], out: true }], [{}, {}]),
      // A career can cross from national colours into the gap; no career
      // spans 1967 and 2010, but the note is held to it anyway.
      'championship, both kinds and a hollow dot': finishesFigureNote(both, true),
      'championship, national and a hollow dot': finishesFigureNote(national, true),
      'championship, no colour': finishesFigureNote(null, false),
      // A season is one year: liveries or national colours, never both.
      'season so far, liveries': thisSeasonFigureNote(true, livery, true),
      'season so far, national colours': thisSeasonFigureNote(true, national, true),
      'season so far, no colour': thisSeasonFigureNote(true, null, false),
      'constructors, every kind and a hollow bar': records.constructorWinsNote(both, true),
      'title race, dropped scores': progressionNote(false, 'Best 5 results'),
      // AF-132: a team's wording, and the sentence a cut list adds.
      'reach, a team, cut': reachNote('constructors', true),
      'reach, a driver, cut': reachNote('drivers', true),
      // AF-137: the clause a bar out on the countback adds, which a cut list does not carry.
      'reach, a team, countback': reachNote('constructors', false, true),
      'reach, a team, cut and countback': reachNote('constructors', true, true),
      // AF-138: the longest leader's name the strip's rows can carry, twice.
      'clinch strip': clinchNote('Andrea Kimi Antonelli'),
      'races per season, two calendars': chartNote([
        { year: 1950, rounds: 7, run: 7, indianapolis: 1 },
        { year: 1960, rounds: 10, run: 10, indianapolis: 1 },
        { year: 2026, rounds: 24, run: 24, indianapolis: 0 },
        { year: 2027, rounds: 24, run: 0, indianapolis: 0 },
        { year: 2028, rounds: 24, run: 0, indianapolis: 0 },
      ]),
      'chassis named': CHASSIS_NOTE,
      // CR-100: thirteen level at the cut and one behind them, the longest of the three.
      "a decade's leaders, a tie at the cut": records.decadeNote(
        [...Array(13).fill(2), 1].map((wins) => ({ decade: 1980, wins })),
        '1980',
      ),
      // AF-133: both kinds of colour and a hollow dot, as Monza's grid has.
      'where winners start, both kinds and a hollow dot': startsNote([{ kind: 'livery' }, { kind: 'national' }, null]),
      'where winners start, no colour': startsNote([null]),
    }
    for (const spec of [records.DRIVER_WINS_FIGURE, records.DRIVER_POLES_FIGURE, records.CONSTRUCTOR_WINS_FIGURE]) {
      notes[`${spec.title}, static`] = `${spec.note} ${records.leadersDrawnLine(many)}`
    }
    const words = (text) => text.trim().split(/\s+/).length
    const long = Object.entries(notes)
      .filter(([, text]) => words(text) > 50)
      .map(([name, text]) => `${name}: ${words(text)} words: ${text}`)
    assert.deepEqual(long, [], `a figure note over 50 words; cut it to what stops a misreading:\n  ${long.join('\n  ')}`)
  })
})

describe('a season is printed as written, never as a quantity (PD-63)', () => {
  // DataTable's default cell sends a number through format.js's number(),
  // which separates thousands: right for 12,345 entries, wrong for a year,
  // which every figure's "numbers behind this chart" printed as 1,950 until
  // PD-63. So a column keyed on a year says how it prints - a `text`, or a
  // `render`, in the literal that declares it - and a new one cannot fall
  // back to the quantity format by leaving it out. An app overlay that adds
  // a link elsewhere is not enough: a figure's table takes none, and a column
  // reused somewhere without its overlay would print the separator again.
  const YEAR_KEYS = /^(year|decade|(first|last)_(win|year|season|held|gp|entry)|(from|to|banned)_year|active_(from|to))$/

  it('every column keyed on a year declares how it prints', () => {
    const bare = []
    for (const file of sourceFiles(join(web, 'src'), /\.jsx?$/)) {
      const source = read(file)
      for (const match of source.matchAll(/\bkey: '([a-z_]+)'/g)) {
        if (!YEAR_KEYS.test(match[1])) continue
        // The column literal: from the brace that opens it to the one that
        // closes it, so a declaration over several lines is read whole.
        const open = source.lastIndexOf('{', match.index)
        let depth = 0
        let close = open
        for (; close < source.length; close++) {
          if (source[close] === '{') depth++
          else if (source[close] === '}' && --depth === 0) break
        }
        if (!/\b(text|render):/.test(source.slice(open, close + 1))) {
          bare.push(`${rel(file)}:${source.slice(0, match.index).split('\n').length} ${match[1]}`)
        }
      }
    }
    assert.deepEqual(bare, [], 'a year column with no text or render prints 1,950')
  })
})

/*
 * How many seasons there are is right only until the next one is registered,
 * and it was typed in words in five places (SD-44). The text says "every
 * season since 1950", or counts the register; it never types the number. A
 * comment is not read by anybody the figure would mislead, so it may.
 */
describe('the number of seasons is never typed (SD-44)', () => {
  const TYPED = /\b(?:(?:seventy|eighty|ninety)(?:[-\s]\w+)?|(?<![–-])[7-9]\d)\s+(?:\w+\s+){0,2}(?:seasons|championships)\b/gi
  // A comment opens after a space, a brace or nothing: the `/*` in `/\/*$/` or
  // in "https://*.wikimedia.org" opens none, and must not hide what follows it.
  const uncommented = (source) => source.replace(/(?<![^\s{])\/\*[\s\S]*?\*\//g, ' ').replace(/^\s*\/\/.*$/gm, ' ')
  const typed = (source) => uncommented(source).match(TYPED) ?? []

  it('the pattern reads a typed count, across a line break too, and not a comment or a span', () => {
    for (const text of ['Seventy-seven championships, newest', 'Seventy-eight\n  seasons are', '78 seasons of results', 'Eighty championship seasons', 'Seventy-seven Formula One seasons', "x.replace(/\\/*$/, '') + '77 seasons' /* so */"]) {
      assert.equal(typed(text).length, 1, text)
    }
    for (const text of ['/* 77 seasons */', '  // 77 seasons', 'Every season since 1950', '${n} seasons', 'the 1978 seasons', '1950–76 championships', '{/* 77 seasons */}', 'seventy years earlier']) {
      assert.deepEqual(typed(text), [], text)
    }
  })

  it('no page, component, query or script types it', () => {
    const files = [...sourceFiles(join(web, 'src')), ...sourceFiles(join(web, 'scripts')), join(web, 'index.html')]
    assert.ok(files.length > 100, `only ${files.length} files read`)
    const found = files.flatMap((file) => typed(read(file)).map((words) => `${rel(file)}: "${words}"`))
    assert.deepEqual(found, [], 'say "every season since 1950", or count the seasons table')
  })
})

describe('an exhaustive list folds at the number lib/table.js names (VD-69)', () => {
  // The rows past the fold are hidden by a selector, which cannot read a
  // constant, so the number is written twice: here is where the two meet.
  it('app.css hides the rows after FOLD_TO, and only those', () => {
    const app = read(join(web, 'src', 'styles', 'app.css'))
    const rules = [...app.matchAll(/\.table-wrap\.is-folded[^{]*nth-child\(n \+ (\d+)\)/g)].map((m) => Number(m[1]))
    assert.deepEqual(rules, [FOLD_TO + 1])
  })

  // "Show all 74" under a heading counting 46 could not be squared (CD-52).
  // Every fold, in the app's pages and in the static half, names its rows
  // from the one map, so the two halves print the same words.
  it('every fold names its rows from FOLD_NOUN, in both halves (CD-52)', () => {
    const files = [...sourceFiles(join(web, 'src', 'pages'), /\.jsx$/), join(web, 'scripts', 'prerender.js')]
    const unnamed = []
    let named = 0
    for (const file of files) {
      const source = read(file)
      const line = (index) => source.slice(0, index).split('\n').length
      // A JSX `fold` prop, bare or given anything else, and an options `fold:`.
      for (const match of source.matchAll(/^\s+fold(=\{[^}\n]*\})?\s*$|[{,]\s*fold:\s*([^,}\s]+)/gm)) {
        const value = match[1]?.slice(2, -1) ?? match[2] ?? 'true'
        const key = /^FOLD_NOUN\.(\w+)$/.exec(value)?.[1]
        if (key && key in FOLD_NOUN) named += 1
        else unnamed.push(`${rel(file)}:${line(match.index)} fold ${value}`)
      }
    }
    assert.deepEqual(unnamed, [], 'a fold whose button counts rows without saying what they are')
    assert.ok(named >= 20, `the scan found the folds it is guarding, ${named} of them`)
  })

  // VD-82, DP-06: the fold is the one reveal control, on any table over
  // FOLD_OVER rows, and a table that does not fold says why from one list.
  // Which tables are over the threshold is the data's to say, so that half
  // is held where the rows are: prerender.js refuses an unclassified one on
  // every route it writes, and DataTable logs the error smoke.mjs fails on.
  // This holds the words: every reason given is one UNFOLDED names, in both
  // halves, and every reason UNFOLDED names is given somewhere.
  it('every table that does not fold gives an UNFOLDED reason, in both halves (VD-82)', () => {
    const files = [
      ...sourceFiles(join(web, 'src', 'pages'), /\.jsx$/),
      join(web, 'src', 'charts', 'Figure.jsx'),
      join(web, 'scripts', 'prerender.js'),
    ]
    const wrong = []
    const given = new Set()
    for (const file of files) {
      const source = read(file)
      const line = (index) => source.slice(0, index).split('\n').length
      for (const match of source.matchAll(/\bunfolded(?:=\{([^}\n]*)\}|:\s*([^,}\s]+))/g)) {
        const value = match[1] ?? match[2]
        const key = /^UNFOLDED\.(\w+)$/.exec(value)?.[1]
        if (key && key in UNFOLDED) given.add(key)
        else wrong.push(`${rel(file)}:${line(match.index)} unfolded ${value}`)
      }
    }
    assert.deepEqual(wrong, [], 'a reason not to fold that is not one of UNFOLDED in lib/table.js')
    // `register` is also DataTable's own default for an addressed table.
    const unused = Object.keys(UNFOLDED).filter((key) => !given.has(key))
    assert.deepEqual(unused, [], 'an UNFOLDED reason no table gives: take it out')
  })
})

describe('one vocabulary: tile labels and provenance headings come from one list (VD-81, DP-05)', () => {
  // docs/design-system.md section 8, test 7. REPLACED in lib/site.js holds
  // the words LABELS replaced, each with the word that replaced it: a year
  // span was five labels, an entry three, the provenance section three names
  // (CD-12). A synonym fails wherever a strip or a provenance heading writes
  // it, so a sixth word cannot creep back in one page at a time; smoke.mjs
  // holds the drawn pages to the same list.
  const SYNONYMS = REPLACED
  const WORDS = new Set(Object.values(LABELS))
  const queries = sourceFiles(join(web, 'src', 'queries'), /\.js$/)

  // Every tile strip is data in a queries/*.js module (VD-49), an exported
  // function whose name ends in Strip, or `strip` itself, written as a const
  // or as a function: its body runs to the next top-level declaration.
  const strips = queries.flatMap((file) => {
    const source = read(file)
    return [...source.matchAll(/^export (?:const (\w*[sS]trip) = |function (\w*[sS]trip)\b)/gm)].map((match) => {
      const rest = source.slice(match.index + match[0].length)
      const end = rest.search(/^(export |const |function |\/\*\*)/m)
      return { file, name: match[1] ?? match[2], body: end === -1 ? rest : rest.slice(0, end) }
    })
  })

  it('every tile strip takes its vocabulary from LABELS and writes no synonym', () => {
    const offenders = []
    for (const { file, name, body } of strips) {
      for (const [, , literal] of body.matchAll(/\blabel:\s*(['"`])((?:(?!\1).)*)\1/g)) {
        if (literal in SYNONYMS) offenders.push(`${rel(file)} ${name}: '${literal}' is '${SYNONYMS[literal]}'`)
        else if (WORDS.has(literal)) offenders.push(`${rel(file)} ${name}: '${literal}' written out, where LABELS holds it`)
      }
    }
    assert.deepEqual(offenders, [], 'a tile label off the one vocabulary')
    // 12 since VD-112, which opened a record's page on its figure and took
    // its recordStrip away; 11 since VD-109, which opened home on its season
    // plate and took home's strip of row counts away.
    assert.ok(strips.length >= 11, `the scan found the strips it is guarding, ${strips.length} of them`)
    assert.ok(
      strips.some(({ file, name }) => rel(file).endsWith('queries/driver.js') && name === 'strip'),
      "and the driver's, which is a function",
    )
    // 6 since VD-109: home's strip read LABELS.entries, and its line of
    // counts under the plate (queries/home.js dbLine) still does.
    assert.ok(
      strips.filter(({ body }) => /\bLABELS\.\w+/.test(body)).length >= 6,
      'and the entity strips read the list',
    )
  })

  // A table's column is held to the list too, so a page and the register or
  // table one click away do not name one figure two ways: the record tiles
  // said *Holder* while /records' tables said it too, and both now say *Held
  // by*; a Grand Prix's tile said *Span* and so did /grands-prix, and the
  // /constructors and /cars registers said *Entered*, *Raced* and *Race
  // entries* until CD-58 (#893). Declared, with the reason: the winners
  // tables' *Span*, which is the years from a first win to a last, not a span
  // of seasons raced. A declaration no longer needed fails, so the list cannot
  // outlive its cause.
  const WIN_SPAN = 'the years from a first win to a last, not the seasons raced'
  const DECLARED = {
    'src/queries/circuit.js': { Span: WIN_SPAN },
    'src/queries/grandprix.js': { Span: WIN_SPAN },
  }
  it('no column or tile in queries/*.js writes a word LABELS replaced, but those declared', () => {
    const offenders = []
    const used = new Set()
    for (const file of queries) {
      const declared = DECLARED[rel(file)] ?? {}
      for (const [, , literal] of read(file).matchAll(/\blabel:\s*(['"`])((?:(?!\1).)*)\1/g)) {
        if (!(literal in SYNONYMS)) continue
        if (literal in declared) used.add(`${rel(file)} ${literal}`)
        else offenders.push(`${rel(file)}: '${literal}' is '${SYNONYMS[literal]}'`)
      }
    }
    for (const [file, words] of Object.entries(DECLARED)) {
      for (const word of Object.keys(words)) {
        if (!used.has(`${file} ${word}`)) offenders.push(`${file}: '${word}' is declared and no longer written - delete it from DECLARED`)
      }
    }
    assert.deepEqual(offenders, [], 'a column or tile off the one vocabulary')
  })

  it('every provenance heading is LABELS.provenance, in both renderers', () => {
    const offenders = []
    const provenance = (heading) =>
      heading === LABELS.provenance || SYNONYMS[heading] === LABELS.provenance || /\bon the record\b/i.test(heading)
    for (const file of sourceFiles(join(web, 'src', 'pages'), /\.jsx$/)) {
      for (const [, heading] of read(file).matchAll(/<Section\b[^>]*\btitle="([^"]+)"/g)) {
        if (provenance(heading)) offenders.push(`${rel(file)}: <Section title="${heading}">`)
      }
    }
    const prerender = join(web, 'scripts', 'prerender.js')
    for (const [, heading] of read(prerender).matchAll(/<h2>([^<$]+)<\/h2>/g)) {
      if (provenance(heading.trim())) offenders.push(`${rel(prerender)}: <h2>${heading}</h2>`)
    }
    assert.deepEqual(offenders, [], 'a provenance heading written out rather than read from LABELS')
    const pages = sourceFiles(join(web, 'src', 'pages'), /\.jsx$/).filter((file) =>
      /<Section\b[^>]*\btitle=\{LABELS\.provenance\}>/.test(read(file)),
    )
    assert.ok(pages.length >= 8, `the entity pages read it, ${pages.length} of them`)
    // One per static page template that ends on it; a curated car and a
    // chassis share one since VD-87, as Car.jsx draws both.
    assert.ok((read(prerender).match(/<h2\b[^>]*>\$\{esc\(LABELS\.provenance\)\}<\/h2>/g) ?? []).length >= 8, 'and so does the static half')
  })

  it('the list holds one word for each concept', () => {
    const words = Object.values(LABELS)
    assert.equal(new Set(words).size, words.length, 'two concepts given one word')
    for (const word of words) assert.ok(!(word in SYNONYMS), `${word} is both a word and a synonym`)
  })
})

describe('a paper and an ink, and rules rather than boxes (VD-93, DR-04)', () => {
  // The ground was #f3f4f6 and the panel #ffffff - Tailwind's gray-100 and
  // white - every ink leaned blue, away from the red, and a hairline frame
  // went round every tile, card and door. docs/design-system.md section 2.
  const css = read(join(web, 'src', 'styles', 'tokens.css'))
  const app = read(join(web, 'src', 'styles', 'app.css'))
  const dark = css.indexOf('@media (prefers-color-scheme: dark)')
  const stamped = css.indexOf(":root[data-theme='dark']")
  const tokens = (block) => Object.fromEntries([...block.matchAll(/^\s*--([a-z0-9-]+):\s*(#[0-9a-f]{6})\s*;/gm)].map((m) => [m[1], m[2]]))
  const TINTED = ['bg', 'panel', 'panel-sunk', 'panel-raised', 'stage', 'ink', 'ink-soft', 'ink-faint', 'rule', 'rule-strong']

  for (const [label, block] of [
    ['light', css.slice(0, dark)],
    ['dark (system)', css.slice(dark, stamped)],
    ['dark (chosen)', css.slice(stamped)],
  ]) {
    it(`${label}: every surface, ink and rule is tinted warm, toward the accent`, () => {
      const t = tokens(block)
      const off = TINTED.filter((name) => {
        assert.ok(t[name], `${label} block has no six-digit --${name}`)
        const [r, , b] = [1, 3, 5].map((i) => parseInt(t[name].slice(i, i + 2), 16))
        return !(r > b)
      }).map((name) => `--${name} ${t[name]}`)
      assert.deepEqual(off, [], `neutral or cool, where the paper and ink are warm: ${off.join(', ')}`)
      const pair = [t.bg, t.panel].filter((hex) => hex === '#f3f4f6' || hex === '#ffffff')
      assert.deepEqual(pair, [], 'the gray-100 and white pair is back')
    })
  }

  // Each of these stands under a rule on the paper. A background, a frame on
  // any other side, a radius or a shadow on any rule that names one is the
  // box coming back; every one but the onward band's routes, which sit under
  // the band's own rule, draws the rule itself.
  const RULED = ['.stats > div', '.record-card', '.board a', '.board a:hover', '.round-panel', '.convention', '.onward a', '.onward a:hover b']
  const DRAWS_RULE = ['.stats > div', '.record-card', '.board a', '.round-panel', '.convention']
  const BOX = /(?<=[{;\s])(background(?:-color)?|border(?:-left|-right|-bottom)?|border-radius|box-shadow)\s*:/g
  const found = new Map(RULED.map((selector) => [selector, { box: [], top: false, seen: false }]))
  for (const m of app.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    for (const selector of m[1].replace(/\/\*[\s\S]*?\*\//g, '').split(',').map((part) => part.trim())) {
      const entry = found.get(selector)
      if (!entry) continue
      entry.seen = true
      for (const box of m[2].matchAll(BOX)) entry.box.push(`${selector} ${box[1]}`)
      if (/(?<=[{;\s])border-top\s*:\s*1px solid var\(--rule(?:-strong)?\)/.test(m[2])) entry.top = true
    }
  }

  it('a tile, a record card, a door, the onward routes and home\'s two rounds and four conventions draw no box', () => {
    const unseen = RULED.filter((selector) => !found.get(selector).seen)
    assert.deepEqual(unseen, [], `a ruled selector app.css no longer has, so nothing here would read it: ${unseen.join(', ')}`)
    assert.deepEqual([...found.values()].flatMap((entry) => entry.box), [])
  })

  it('and each but the onward routes draws its own rule', () => {
    const bare = DRAWS_RULE.filter((selector) => !found.get(selector).top)
    assert.deepEqual(bare, [], `no border-top rule: ${bare.join(', ')}`)
  })

  it("home's rounds and conventions are not panels, in either renderer", () => {
    const boxed = [join(web, 'src', 'pages', 'Home.jsx'), join(web, 'scripts', 'prerender.js')].flatMap((file) =>
      [...read(file).matchAll(/class(?:Name)?="([^"]*)"/g)]
        .filter((m) => {
          const names = m[1].split(/\s+/)
          return names.includes('panel') && (names.includes('round-panel') || names.includes('convention'))
        })
        .map((m) => `${rel(file)}: ${m[0]}`),
    )
    assert.deepEqual(boxed, [])
  })
})

describe('the chart ink stays apart from the accent for a colour-blind reader (VD-93)', () => {
  // --series-ink is --ink-soft and --series-mark the accent (VD-94). VD-93's
  // first warm light ink, #5c524a, put the pair 5.1 apart under a protan
  // simulation, under the floor of 6 charts/palette.js names for the
  // validator. The validator's metric, re-implemented: Viénot's protan and
  // deutan matrices on linear sRGB, then OKLab distance x100. It gives the
  // 8.5 recorded for the pair before VD-93.
  const css = read(join(web, 'src', 'styles', 'tokens.css'))
  const dark = css.indexOf('@media (prefers-color-scheme: dark)')
  const stamped = css.indexOf(":root[data-theme='dark']")
  const tokens = (block) => Object.fromEntries([...block.matchAll(/^\s*--([a-z0-9-]+):\s*(#[0-9a-f]{6})\s*;/gm)].map((m) => [m[1], m[2]]))
  const lin = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
  const linear = (hex) => [1, 3, 5].map((i) => lin(parseInt(hex.slice(i, i + 2), 16) / 255))
  const oklab = ([r, g, b]) => {
    const [l, m, s] = [
      0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
      0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
      0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b,
    ].map(Math.cbrt)
    return [
      0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
      1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
      0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
    ]
  }
  const SIM = {
    protan: [[0.11238, 0.88762, 0], [0.11238, 0.88762, 0], [0.00401, -0.00401, 1]],
    deutan: [[0.29275, 0.70725, 0], [0.29275, 0.70725, 0], [-0.02234, 0.02234, 1]],
  }
  const seen = (hex, matrix) => matrix.map((row) => Math.min(1, Math.max(0, row.reduce((sum, k, i) => sum + k * linear(hex)[i], 0))))
  const apart = (a, b, matrix) => 100 * Math.hypot(...oklab(seen(a, matrix)).map((v, i) => v - oklab(seen(b, matrix))[i]))

  it('the metric gives the recorded 8.5 for the pair before VD-93', () => {
    assert.equal(apart('#4f5561', '#c81028', SIM.protan).toFixed(1), '8.5')
  })

  for (const [label, block] of [
    ['light', css.slice(0, dark)],
    ['dark (system)', css.slice(dark, stamped)],
    ['dark (chosen)', css.slice(stamped)],
  ]) {
    it(`${label}: --ink-soft and --accent are 6 or more apart under protan and deutan`, () => {
      const t = tokens(block)
      assert.ok(t['ink-soft'] && t.accent, `${label} block lacks --ink-soft or --accent`)
      const low = Object.entries(SIM)
        .map(([name, matrix]) => [name, apart(t['ink-soft'], t.accent, matrix)])
        .filter(([, d]) => d < 6)
        .map(([name, d]) => `${name} ${t['ink-soft']} / ${t.accent}: ${d.toFixed(1)}`)
      assert.deepEqual(low, [])
    })
  }
})

describe('a confidence tier nobody recorded prints an em dash, as the static half does (CR-25)', () => {
  // Page.jsx is JSX, which node cannot import, so the component is read as
  // text: the function from its signature to the first closing brace in
  // column 0.
  const source = readFileSync(join(web, 'src', 'components', 'Page.jsx'), 'utf8')
  const start = source.indexOf('export function Confidence(')
  const body = source.slice(start, source.indexOf('\n}\n', start))

  it('finds the component', () => {
    assert.ok(start >= 0 && body.length > 100, 'Confidence is not where this test reads it')
  })

  it('draws EMPTY for a missing value rather than nothing', () => {
    assert.match(body, /if \(missing\(value\)\) return <span className="empty">\{EMPTY\}<\/span>/)
    assert.doesNotMatch(body, /return null/)
  })
})

describe('an outline holds its size before the stylesheet arrives (AX-25, AX-29)', () => {
  // Read as text rather than off a page: the empty box is drawn only while
  // F1DB has drawn some of a season's layouts and not the rest, so whether
  // any page carries one depends on the week the database was built.
  const prerender = read(join(web, 'scripts', 'prerender.js'))
  // The class wherever it stands in the tag or its list, in any quotes; not
  // `outline-none` or `outline-strip`, which are other classes.
  const drawing = /<(\w+)\b[^<>]*?\bclass(?:Name)?=\{?(["'`])(?:(?!\2)[^<>])*?(?<![\w-])outline(?![\w-])[^>]*>/g

  it('every one the static page writes is an SVG with a width and a height', () => {
    const tags = [...prerender.matchAll(drawing)]
    assert.ok(tags.length >= 2, 'the drawn outline and the empty one are not where this test reads them')
    const off = tags.filter(([tag, name]) => name !== 'svg' || !/ width="[^"]+" height="[^"]+"/.test(tag)).map((m) => `prerender.js:${prerender.slice(0, m.index).split('\n').length} ${m[0]}`)
    assert.deepEqual(off, [], `an outline with no size of its own:\n  ${off.join('\n  ')}`)
    assert.match(prerender, /^const NO_OUTLINE = `<svg class="outline" width="\$\{OUTLINE_PX\}" height="\$\{OUTLINE_PX\}"/m, 'the empty box is not the size of the drawn one')
  })

  it('and the app draws the same element', () => {
    const tags = sourceFiles(join(web, 'src'), /\.jsx$/).flatMap((file) => {
      const source = read(file)
      return [...source.matchAll(drawing)].map((m) => ({ name: m[1], at: `${rel(file)}:${source.slice(0, m.index).split('\n').length} ${m[0]}` }))
    })
    assert.ok(tags.length >= 2, 'the drawn outline and the empty one are not where this test reads them')
    const off = tags.filter(({ name }) => name !== 'svg').map(({ at }) => at)
    assert.deepEqual(off, [], `an outline that is not an SVG:\n  ${off.join('\n  ')}`)
  })
})

describe('the static lead chart switches to its phone drawing where the two widths meet (VD-102)', () => {
  // prerender.js runs when imported, so its widths are read as text, as
  // app.css's container queries are. The switch point is the square root of
  // the two widths' product, worked out by hand in app.css: this is what
  // keeps it there when a width moves.
  const prerender = read(join(web, 'scripts', 'prerender.js'))
  const css = read(join(web, 'src', 'styles', 'app.css'))
  const width = (name) => Number(prerender.match(new RegExp(`^const ${name} = (\\d+)$`, 'm'))?.[1])
  const switches = [...css.matchAll(/@container \(width < (\d+)px\) \{\s*\.figure \.(plot-pair-\w+) > svg\.plot-static-wide/g)].map((m) => [m[2], Number(m[1])])

  it('finds the widths and the switches', () => {
    for (const name of ['PHONE_WIDTH', 'LEAD_WIDTH', 'COLUMN_WIDTH']) assert.ok(width(name) > 0, `${name} is not where this test reads it`)
    assert.equal(switches.length, 2, 'app.css has not the two switches this test reads')
  })

  it('switches each pair at the square root of its width times the phone width', () => {
    const pairs = { 'plot-pair-slot': 'LEAD_WIDTH', 'plot-pair-column': 'COLUMN_WIDTH' }
    for (const [cls, at] of switches) {
      assert.ok(pairs[cls], `${cls} is a pair this test does not know`)
      assert.match(prerender, new RegExp(`\\[${pairs[cls]}\\]: '${cls}'`), `prerender.js does not give ${pairs[cls]} the class ${cls}`)
      assert.equal(at, Math.floor(Math.sqrt(width('PHONE_WIDTH') * width(pairs[cls]))), `${cls} switches at ${at} px`)
    }
  })
})
