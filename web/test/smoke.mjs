#!/usr/bin/env node
/**
 * Drive the built site in a real browser and check what it renders against the
 * database it renders from.
 *
 * WHY THE EXPECTATIONS COME OUT OF f1.db
 *     Hard-coding "the drivers page shows 862 rows" fails the day someone adds
 *     a driver, and a test that cries wolf gets deleted. Every number below is
 *     read from the same database the page is querying, so the test asserts
 *     that the page and the database agree — which stays true as the data grows
 *     and false when the page breaks.
 *
 * WHY IT EXISTS AT ALL
 *     `npm run build` proves the JavaScript compiles. It cannot tell you that
 *     the worker started, that 20 MB of gzip decompressed, that SQLite
 *     instantiated, that a query returned, or that a chart drew anything. All
 *     of those fail silently at build time and blankly in a browser.
 *
 * USE
 *     npm run build && npm test
 *     node test/smoke.mjs --only /drivers      one page's sections (a substring
 *                                              of the heading; repeatable)
 *     node test/smoke.mjs --quiet              failures and the summary only
 *     node test/smoke.mjs --list               the section headings
 *     npm run test:page -- /races              the two above, for one page
 *     CHROME_PATH=/path/to/chrome npm test    reuse a browser you already have
 *
 * WHY THE SECTIONS ARE SELECTABLE
 *     The whole run is about fifteen seconds and 470 lines. Neither is much,
 *     until an agent runs it after every edit to one page and reads all of it
 *     back: then it is the most expensive thing in the loop, and it says
 *     nothing about the page that changed that the rest does not drown. Boot
 *     always runs — it loads the app — and so does the width sweep, over the
 *     routes the selected sections visited, and Console, because it reports
 *     what the selected sections logged. A passing subset is not a passing
 *     site, and the summary says so.
 *
 * The whole app is loaded ONCE and then navigated through its own router: a
 * page.goto per route would re-download the database and re-instantiate the
 * wasm every time. The preview server is spawned detached and killed as a
 * process group, so a cancelled run does not leak a server. Each run starts
 * its own on a free port, so two checkouts can be tested at once.
 */
import { spawn } from 'node:child_process'
import { DatabaseSync } from 'node:sqlite'
import { dirname, join, relative, sep } from 'node:path'
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs'
import {
  CHASSIS_NOTE,
  ENTRY_NOTE_SPOKEN,
  entryNotes,
  GRID_FLAG_HEADING,
  OUT_NOTE,
  PITS_HEADING,
  PIT_ORDER_HEADING,
  PRACTICE_SESSIONS,
  RACE_PODIUM_HEADING,
  RACE_SOURCES,
  RACE_WEATHER,
  WEATHER_CREDIT,
  WEATHER_MARKS,
  raceWeather,
} from '../src/queries/race.js'
import { GRID_FLAG_WIDTH } from '../src/charts/gridFlag.js'
import { STINT_HEADS, STINTS_WIDTH } from '../src/charts/stints.js'
import { CURRENT_SEASON_SQL } from '../src/lib/season.js'
import { fileURLToPath } from 'node:url'
import { stripVTControlCharacters } from 'node:util'
// The heading rule and the cell marks both renderers share, so the checks
// below ask for the strings the pages compute rather than copies of them.
import {
  FIGHT_QUERIES,
  FINAL as SEASON_FINAL,
  NEXT_HEADING,
  NEXT_ROUND,
  PLACES,
  REMAINING,
  SEASON_SOURCES,
  CALENDAR as SEASON_CALENDAR,
  SEASON,
  STANDINGS as SEASON_STANDINGS,
  TIE_SOURCES,
  TITLE_SOURCES,
  WON_HERE,
  WON_HERE_HEADING,
  REACH_HEADING,
  STAKE_HEADING,
  currentTitle,
  fightCitation,
  fightLine,
  latestRound,
  mergeSources,
  reachTitle,
  seasonAnswer,
  seasonPlate,
  seasonSources,
  shortNames,
  standingsHeading,
  titleHeading,
} from '../src/queries/season.js'
import {
  BY_SEASON as DRIVER_BY_SEASON,
  DRIVER,
  DRIVER_SOURCES,
  FINISHES_HEADING,
  SEASON_TEAMS,
  STANDINGS,
  THIS_SEASON,
  TITLE_RUNNERS_UP,
  WINS_AT,
  finishesFigure,
  roundsRun,
  seasonTile,
  teamsBySeason,
  thisSeasonHeading,
  PORTRAIT as DRIVER_PORTRAIT,
  portraitAlt,
} from '../src/queries/driver.js'
import { lastTeamColour } from '../src/lib/liveries.js'
import { handoverWords } from '../src/lib/handover.js'
import { FLAGS } from '../src/lib/flags.js'
import {
  ABOUT,
  COUNTED_TOTALS,
  DOCUMENTS,
  IN_THIS_TAB,
  IN_THIS_TAB_ANCHOR,
  IN_THIS_TAB_HEADING,
  LABELS,
  MAINTAINER,
  NAMES,
  NOT_HELD,
  NOT_HELD_ANCHOR,
  NOT_YET_RUN,
  CIRCUIT_GALLERY_SHOWN,
  CIRCUIT_GALLERY_TITLE,
  PHOTOGRAPHS_SHOWN,
  RACE_CARS_TITLE,
  RACE_PHOTOGRAPHS_TITLE,
  REPLACED,
  SLOT_MARKS,
  SO_FAR,
  OPEN_WORDS,
  UNCHECKED_MARK,
  licenceTerms,
  photographsAll,
  photographsMore,
  racePhotographAlt,
} from '../src/lib/site.js'
// The rule that decides who is credited and whether a file may be shown at
// all — asked of the served HTML below rather than restated in it.
import { attribution, canShow, categoryUrl, fileTitle } from '../src/lib/commons.js'
import { CAR_SOURCES, ENTRIES as CAR_ENTRIES, IMAGES as CAR_IMAGES, carPhotographs } from '../src/queries/car.js'
import { CHECKED_LABEL, LAST_CHECKED, lateNotice, lateRaces, readerDay } from '../src/lib/refresh.js'
import {
  CHAMPION_CAR,
  CHART_HEADING,
  CYCLE,
  FORECAST_POINT,
  LEADER_SEASON,
  OPENER,
  NEXT as HOME_NEXT,
  NEXT_SESSIONS as HOME_SESSIONS,
  PER_SEASON,
  PODIUM,
  SHAPE as HOME_SHAPE,
  SEASON_LEAD,
  SEASON_NOW,
  THIS_WEEKEND,
  chartNotes,
  countdownWords,
  daysUntil,
  dbLine,
  homeAhead,
  homeCycle,
  homePlate,
  lastPodium,
  leaderHeading,
  leaderStrip,
} from '../src/queries/home.js'
import { FORECAST_ORIGIN, FORECAST_LICENCE, forecastRequest, outlookDays, readForecast, sessionForecasts } from '../src/lib/forecast.js'
import { LATEST as LATEST_RUN } from '../src/queries/races.js'
import { dateSegments, houseDate, raceDates } from '../src/lib/format.js'
import { TILE_STRIP_NAME } from '../src/lib/tiles.js'
import { RACE_RESULTS, UNRESULTED } from '../src/queries/changes.js'
import { HISTORY_HEADING, REFRESHES_HEADING, RELEASES, entryId } from '../src/lib/changes.js'
import { REFRESHES } from '../src/lib/refreshes.js'
import { POLICY, POLICY_HEADER } from '../scripts/headers.js'
import { EXAMPLES } from '../src/lib/questions.js'
import {
  CONSTRUCTOR_WINS,
  CONSTRUCTORS_HEADING,
  DECADE_TITLE,
  DRIVER_POLES,
  CONSTRUCTOR_WINS_FIGURE,
  DRIVER_POLES_FIGURE,
  DRIVER_WINS,
  DRIVER_WINS_FIGURE,
  HEADLINE,
  LEADERBOARDS,
  DERIVATION_NOTE,
  RECORDS as RECORDS_SQL,
  leadersDrawn,
  recordFamilies,
  recordSources,
} from '../src/queries/records.js'
import { LAYOUT_RACED, NO_DRAWING, NO_LAYOUT_RECORDED, NO_TIMELINE_ROW, OUTLINE_RULE, PHOTO_OUTLINE_BY, RACE_LAYOUT_NOTE, photoOutline } from '../src/lib/outline.js'
import { lapLayout } from '../src/lib/lap.js'
import { TRACE_HEADING } from '../src/lib/trace.js'
import { FOLDED_ID, POINTER_LINK, openHeading } from '../src/lib/disagreement.js'
import { CALENDAR_SESSIONS, CALENDAR_WEEKENDS, until } from '../src/queries/sessions.js'
import { FOLD_LESS, FOLD_NOUN, FOLD_OVER, FOLD_TO, foldMore } from '../src/lib/table.js'
// The three surfaces VD-33 gave the photographs to, read from the app's own
// queries so that the static pages are checked against what the app shows.
import { CONSTRUCTOR_IMAGES, RACE_IMAGES, RACE_PHOTOGRAPHS, SEASON_IMAGES } from '../src/queries/photographs.js'
import { SEASONS } from '../src/queries/seasons.js'
import {
  CIRCUIT_SOURCES,
  GALLERY as CIRCUIT_GALLERY,
  PHOTOGRAPH as CIRCUIT_PHOTOGRAPH,
  GRAND_PRIX_STARTS,
  GRAND_PRIX_STARTS_HEADING,
  HISTORY_SAYS_HEADING,
  LAYOUTS as CIRCUIT_LAYOUTS,
  SCOPE,
  SCOPE_OPTIONS,
  STARTS,
  STARTS_HEADING,
  STARTS_SEASONS,
  TEAMS as CIRCUIT_TEAMS,
  WHAT_DISAGREES,
  WINNERS as CIRCUIT_WINNERS,
  OUTLINES as CIRCUIT_OUTLINES,
  historyBlock,
  photographAlt as circuitPhotographAlt,
  winnerStarts,
  winsBy,
} from '../src/queries/circuit.js'
import {
  BY_SEASON as CONSTRUCTOR_BY_SEASON,
  CHAMPIONS as CONSTRUCTOR_CHAMPIONS,
  CONSTRUCTOR as CONSTRUCTOR_ROW,
  CONSTRUCTOR_SOURCES,
  STANDINGS as CONSTRUCTOR_STANDINGS,
  WINS_HEADING as CONSTRUCTOR_WINS_HEADING,
  winsFigure,
} from '../src/queries/constructor.js'
import { LIVERY_ERA, colourForEntry, liveryFor, liveryRibbon, nationalEntry } from '../src/lib/liveries.js'
import { GRAND_PRIX_SOURCES } from '../src/queries/grandprix.js'

const here = dirname(fileURLToPath(import.meta.url))
const web = join(here, '..')

const argv = process.argv.slice(2)
const QUIET = argv.includes('--quiet') || argv.includes('-q')
const ONLY = argv.flatMap((a, i) => (a === '--only' && argv[i + 1] ? [argv[i + 1].toLowerCase()] : []))
if (argv.includes('--only') && ONLY.length === 0) {
  console.error('--only needs a pattern: a substring of a section heading. `--list` prints them.')
  process.exit(2)
}
if (argv.includes('--list')) {
  // The headings are string literals, so the file can list its own without
  // starting a server or a browser.
  const source = readFileSync(fileURLToPath(import.meta.url), 'utf8')
  for (const m of source.matchAll(/^\s+await section\('((?:[^'\\]|\\.)*)'/gm)) console.log(m[1])
  process.exit(0)
}

if (!existsSync(join(web, 'dist', 'index.html'))) {
  console.error('\ndist/ is missing. Build it first:  npm run build\n')
  process.exit(1)
}

const db = new DatabaseSync(join(web, '..', 'f1.db'), { readOnly: true })

// The ODbL centrelines are not in f1.db — OpenStreetMap's share-alike and
// database right would reach the whole file, so build.py writes them to
// f1-geometry.db and the two ship side by side as a Collective Database. The
// app merges them in the browser; this attaches them so the test can ask the
// same questions of the same rows. See tools/geometry_overlay.py.
const geometryPath = join(web, '..', 'f1-geometry.db')
const hasGeometry = existsSync(geometryPath)
if (hasGeometry) db.exec(`ATTACH DATABASE '${geometryPath}' AS geo`)
const one = (sql, ...args) => Object.values(db.prepare(sql).get(...args))[0]
/* The season being RUN, which since the 2027 calendar landed is no longer
   MAX(year): a season announced and not started has no leader, no standings
   and no layouts, so every check below that means "the season in progress"
   has to ask for the latest season with a round already completed. */
const inProgress = () => one("SELECT MAX(year) FROM races WHERE status = 'completed'")
// Who can still win the season being run (AF-132), from the queries and the
// function every page that prints it reads.
const currentFight = () => currentTitle((key) => db.prepare(FIGHT_QUERIES[key][0]).all())
// What a season's own page says of its titles, as the two renderers work it
// out: null where the page has no answer, or the season's tables are final.
const pageAnswer = (year) => {
  const season = db.prepare(SEASON).get(year)
  const rounds = db.prepare(SEASON_CALENDAR).all(year)
  const final = db.prepare(SEASON_FINAL).all(year)
  const drivers = final.filter((r) => r.table_type === 'drivers')
  const live = rounds.some((r) => r.status !== 'completed')
  if ((season.drivers_champion && !live) || drivers.length < 2) return null
  const standings = db.prepare(SEASON_STANDINGS).all(year)
  return seasonAnswer({
    season,
    rounds,
    standings,
    drivers,
    constructors: final.filter((r) => r.table_type === 'constructors'),
    remaining: db.prepare(REMAINING).get(year) ?? null,
    afterRound: latestRound(standings),
    year,
    places: db.prepare(PLACES).all(year),
  })
}
// The season being run where a round is still to come, whoever has won what.
const runningSeason = () =>
  db
    .prepare("SELECT year FROM seasons s WHERE year = ? AND EXISTS (SELECT 1 FROM races r WHERE r.year = s.year AND r.status <> 'completed') LIMIT 1")
    .get(inProgress())
const count = (sql, ...args) => one(sql, ...args)

/* The static half's clock, scripts/prerender.js's STATIC_NOW: the start of
   the database's build day. Home's season block follows the calendar
   (AF-135), so where the two halves of `/` are compared, the app is read at
   this clock too - otherwise the comparison would depend on the day it ran,
   and a page opened days after its build would differ in the state the
   calendar has moved it to, which is the app being right. Which state each
   half draws at its own clock is checked in '/  (overview)'. */
const STATIC_NOW = Date.parse(`${one("SELECT value FROM meta WHERE key = 'built'")}T00:00Z`)
// Home's season plate (VD-109), as both renderers work it out from the rows.
const homePlateNow = () =>
  homePlate({ now: db.prepare(SEASON_NOW).get() ?? null, lead: db.prepare(SEASON_LEAD).all(), title: currentFight() })
// The homepage review's round two: whether home draws the champion's band,
// as Home.jsx decides it - no round of the season left to run, a plate with
// a last race beside it, and a photograph canShow() allows - in which case
// the photograph is the page's picture and there is no slot.
const homeBandNow = () => {
  if (db.prepare(HOME_NEXT).get() || !db.prepare(SEASON_NOW).get() || !homePlateNow() || !db.prepare(LATEST_RUN).get()) return false
  const car = db.prepare(CHAMPION_CAR).get() ?? null
  return Boolean(car && canShow(car))
}
const homeCycleAt = (clock) =>
  homeCycle(
    {
      now: db.prepare(SEASON_NOW).get() ?? null,
      latest: db.prepare(LATEST_RUN).get() ?? null,
      next: db.prepare(HOME_NEXT).get() ?? null,
      sessions: db.prepare(HOME_SESSIONS).all(),
    },
    clock,
  )

/* The five entities esc() in prerender.js writes, read back. Two sections now
   compare served HTML with what the database holds, and both have to undo the
   same escaping — &amp; last, so an escaped ampersand is not decoded twice. */
const unescaped = (text) =>
  text
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&amp;/g, '&')

// Served HTML as the reader reads it: its tags taken out until none is
// left, so that a tag the first pass leaves behind is not kept, then
// unescaped, with its white space as the browser collapses it (VD-112).
const servedText = (html) => {
  let out = html
  let before
  do {
    before = out
    out = out.replace(/<[^>]+>/g, '')
  } while (out !== before)
  return unescaped(out).replace(/\s+/g, ' ').trim()
}

// A record page's lead and fields as the static half writes them (VD-112):
// the figure, each line of words beside it, then each field's value.
const staticLead = (html) => {
  const article = html.split('</article>')[0]
  const text = servedText
  const lead = article.match(/<div class="record-lead">([\s\S]*?)<\/div><\/div>/)?.[1] ?? ''
  return [
    ...[...lead.matchAll(/<b class="record-lead-(?:figure|whole)">([\s\S]*?)<\/b>/g)].map((m) => text(m[1])),
    ...[...lead.matchAll(/<p>([\s\S]*?)<\/p>/g)].map((m) => text(m[1])),
    ...[...article.matchAll(/<dd>([\s\S]*?)<\/dd>/g)].map((m) => text(m[1])),
  ]
}

/* A sentence holding ISO days, as a reader in the house locale is shown it
   (CD-57): each day in the long house format, the way <Dated> and the static
   page's dated() draw it. And the check date as both footers write it. */
const asShown = (text) =>
  dateSegments(text)
    .map((part) => (typeof part === 'string' ? part : houseDate(part.iso, 'long')))
    .join('')
const checkedHtml = `<time datetime="${LAST_CHECKED}">${houseDate(LAST_CHECKED)}</time>`

const failures = []
let passed = 0
let skipped = 0
let matched = 0
let current = ''
// The section goes on every FAIL line, quiet or not: `file.py flake` knows a
// flaky check by this line, and CI prints the long form while a local run
// prints the quiet one, so the two have to read the same (AF-106).
const fail = (message) => {
  failures.push(`${current}: ${message}`)
  console.log(`  FAIL  [${current}] ${message}`)
}
const pass = (message) => {
  passed += 1
  if (!QUIET) console.log(`  ok    ${message}`)
}
// A sub-heading inside a section — a page the section reaches by a query
// rather than by name. Silent under --quiet, like the headings.
const note = (label) => {
  if (!QUIET) console.log(label)
}

/**
 * One named group of checks. Runs unless --only was given and no pattern
 * matches the heading; Boot, the width sweep and Console run regardless. An
 * exception inside a section is that section's failure, not the end of the
 * run: the sections after it still report, which is what a reader fixing
 * several things at once needs. A throw can leave the page mid-state — a viewport not
 * restored, a palette left open — and a later failure caused that way is
 * still worth seeing, because the throw is reported first.
 */
// The width sweep (AF-101) runs over whatever routes the selected sections
// visited, so it runs with them.
const ALWAYS = new Set(['Boot', 'Every route fits its width  (320, 375, 768 and 1180, both renderers: AF-101)', 'Console'])
const section = async (label, run) => {
  if (ONLY.length && !ALWAYS.has(label) && !ONLY.some((p) => label.toLowerCase().includes(p))) {
    skipped += 1
    return
  }
  if (!ALWAYS.has(label)) matched += 1
  current = label
  if (!QUIET) console.log(label === 'Boot' ? label : `\n${label}`)
  try {
    await run()
  } catch (error) {
    fail(`threw: ${String(error.message ?? error).split('\n')[0]}`)
  }
}

const is = (actual, expected, what) => {
  if (actual === expected) pass(`${what} — ${actual}`)
  else fail(`${what}: page says ${actual}, database says ${expected}`)
}

const atLeast = (actual, floor, what) => {
  if (actual >= floor) pass(`${what} — ${actual}`)
  else fail(`${what}: got ${actual}, expected at least ${floor}`)
}

const truthy = (value, what) => {
  if (value) pass(what)
  else fail(what)
}

// --------------------------------------------------------------- the server

/*
 * Each run has a server of its own, on a port the system picks (CR-156). The
 * port used to be fixed, and a server already on it was reused: with two
 * checkouts under test on one machine, the second run read the first's build
 * and reported on that. `--port 0` asks for any free port, and the address is
 * read from what this run's own server prints, so there is no gap between
 * finding a port free and taking it. Vite refuses a second preview of one
 * checkout unless told `--bypass-lock`; these only read `dist/`, so a preview
 * somebody left open is no reason to fail.
 */
let server
const stop = () => {
  if (server?.pid) {
    try {
      process.kill(-server.pid)
    } catch {
      /* already gone */
    }
  }
}
process.on('exit', stop)
for (const [signal, code] of [['SIGHUP', 129], ['SIGINT', 130], ['SIGTERM', 143]]) {
  process.on(signal, () => {
    stop()
    process.exit(code)
  })
}

async function serve() {
  server = spawn('npx', ['vite', 'preview', '--port', '0', '--strictPort', '--bypass-lock'], {
    cwd: web,
    detached: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  let said = ''
  const origin = await new Promise((resolve, reject) => {
    const gaveUp = (why) => reject(new Error(`the preview server ${why}\n${said}`))
    const timer = setTimeout(() => gaveUp('never came up'), 15000)
    const read = (chunk) => {
      said += chunk
      // Whole lines only: a chunk can end part-way through the port.
      const url = /Local:\s+(http:\S+)\s*\n/.exec(stripVTControlCharacters(said))
      if (!url) return
      clearTimeout(timer)
      resolve(new URL(url[1]).origin)
    }
    server.stdout.setEncoding('utf8').on('data', read)
    server.stderr.setEncoding('utf8').on('data', read)
    server.on('error', (error) => gaveUp(`did not start: ${error.message}`))
    server.on('exit', (code) => gaveUp(`exited (${code}) before it was up`))
  })

  // And it is this checkout's build that answers. The manifest names the
  // database; the home page names the hashed script and stylesheet, so a
  // build that differs only in one of those is told apart as well.
  for (const [path, file] of [['/db-manifest.json', 'db-manifest.json'], ['/', 'index.html']]) {
    const response = await fetch(`${origin}${path}`)
    const local = readFileSync(join(web, 'dist', file), 'utf8')
    if (!response.ok || (await response.text()) !== local) {
      throw new Error(`${origin}${path} (${response.status}) is not this checkout's dist/${file}`)
    }
  }
  if (!QUIET) console.log(`Preview server on ${origin}\n`)
  return origin
}

// --------------------------------------------------- attribution, structurally
//
// The structural check — that every surface showing a Commons photograph
// imports the shared credit — read source files, not pages, so it never
// needed the browser. It moved to test/conventions.mjs on 2026-09-13, where
// `npm run test:units` runs it in a millisecond and a reviewer can run it
// alone. `npm test` still runs it first.

// -------------------------------------------------------------- the browser

const { chromium } = await import('playwright')

/**
 * Which browser to drive.
 *
 * Playwright's own download is the normal answer and needs nothing here. The
 * fallbacks are for a machine that already has a browser Playwright did not
 * install — CI runners with a shared browser cache, and containers that
 * pre-install one at PLAYWRIGHT_BROWSERS_PATH. Returning undefined lets
 * Playwright resolve its own.
 */
function chromePath() {
  const candidates = [
    process.env.CHROME_PATH,
    process.env.PLAYWRIGHT_BROWSERS_PATH && join(process.env.PLAYWRIGHT_BROWSERS_PATH, 'chromium'),
  ].filter(Boolean)
  return candidates.find((path) => existsSync(path))
}

const BASE = await serve()
let browser

try {
    browser = await chromium.launch({ executablePath: chromePath() })

    // Every refusal the content security policy makes, on every page of the
    // run and not only the one the Console section watches (AF-76). The
    // preview server serves the policy enforced, as the host does (AF-126),
    // so a refusal here is something the site would lose.
    // Browser.newPage goes through newContext, so wrapping that one method
    // reaches every page the run opens. Two listeners, because a context
    // with JavaScript off runs no init script: Chromium's own console line
    // for a refusal, and the page's securitypolicyviolation event.
    const refusals = []
    // One refusal is the test's own and not the site's. axe-core re-reads
    // every cross-origin stylesheet with an XMLHttpRequest from inside the
    // page, so that its CSS rules can see one; the page loads the Google
    // Fonts sheet under style-src, which allows it, and no code of the
    // site's fetches it - so that sheet refused under connect-src can only
    // be axe's, and only that refusal is passed over. A window around the
    // axe run would add nothing, and could miss an event that lands late.
    const axeOwn = (text) => /connect-src/.test(text) && text.includes('https://fonts.googleapis.com/css2?')
    const newContext = browser.newContext.bind(browser)
    browser.newContext = async (...options) => {
      const opened = await newContext(...options)
      opened.on('console', (message) => {
        const text = message.text()
        if (/Content Security Policy/i.test(text) && !axeOwn(text)) refusals.push(`${message.page()?.url() ?? 'a worker'}: ${text}`)
      })
      // AF-143: no tab in this run reaches Open-Meteo. A fetch the app makes
      // to it is refused here, which is the refused fetch the home page must
      // fail closed on; the home section answers it from forecastAnswer()
      // where it reads a forecast, by a route registered after this one.
      await opened.route(`${FORECAST_ORIGIN}/**`, (route) => route.abort())
      await opened.addInitScript(() =>
        document.addEventListener('securitypolicyviolation', (event) =>
          console.error(`Content Security Policy refused ${event.blockedURI || 'inline'} under ${event.effectiveDirective}`),
        ),
      )
      return opened
    }
    // An explicit context, not browser.newPage(): the shortcut owns its context,
  // and @axe-core/playwright opens a page in the same context to run in, which
  // Playwright refuses on an owned one ("Please use browser.newContext()").
  // The clipboard is granted because IX-26 put a copy button under every
  // table, and the only check worth making of a copy button is what landed on
  // the clipboard. Chromium refuses navigator.clipboard to a page that has
  // never been granted it, headless or not.
  // en-GB, the house locale (lib/format.js): the app writes dates for its
  // reader, and in en-GB that is the house format the static page is written
  // in, so every comparison of the two halves below compares like with like.
  // The other locales are the business of *Dates in the reader's format*.
  const context = await browser.newContext({
    viewport: { width: 1280, height: 900 },
    permissions: ['clipboard-read', 'clipboard-write'],
    locale: 'en-GB',
  })
  const page = await context.newPage()

    const consoleErrors = []
    // What counts as the site's error, in one place. A photograph Commons
    // declined, or any transport failure, is not something this test can hold
    // the site to - the Console section has said so for as long as it has
    // existed, and the Shapes loop below has to agree with it or the two read
    // the same run differently. They did: behind an HTTPS-intercepting proxy
    // every Commons request fails certificate validation, Console stayed green
    // because it filters them, and Shapes went red on whichever route happened
    // to ask for a portrait first.
    const siteError = (message) => !/commons\.wikimedia\.org|ERR_|net::/i.test(message)
    page.on('console', (message) => {
      if (message.type() === 'error' && !axeOwn(message.text())) consoleErrors.push(message.text())
    })
    page.on('pageerror', (error) => consoleErrors.push(String(error)))

    /**
     * Wait until the page has finished answering its queries.
     *
     * A page renders its heading BEFORE its data arrives — that is deliberate, so
     * a reader gets the title immediately — which means `main h1` is not the
     * signal that a page is ready. The placeholders are. Then two frames, because
     * a component reused across a param change can satisfy both conditions on the
     * render still showing the previous route's data, and the assertions read the
     * DOM over a separate round trip.
     */
    const settle = async () => {
      await page.waitForFunction(
        // .is-empty is excluded deliberately: it means the query finished and
        // returned nothing, which is a settled page. Waiting for it to go is
        // waiting for something that never happens.
        () =>
          !document.querySelector('#root main .state:not(.is-empty), #root main .skeleton-table'),
        null,
        { timeout: 20000 },
      )
      await page.evaluate(
        () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
      )
    }

    /**
     * Navigate through the app's own router and wait for the new page.
     *
     * pushState plus a popstate event, because the router is a BrowserRouter now
     * and there is no hash to assign to. A page.goto would work too and would be
     * closer to a real visit, but it would re-download the database and
     * re-instantiate SQLite on every route, which is the whole reason this test
     * navigates in-app instead.
     */
    /**
     * The stat strip as it is laid out, for VD-28's rules as VD-79 left them:
     * the figures in a row share a baseline, and one or two lead. VD-28 also
     * forbade a label to wrap, because a two-line label dropped its own
     * figure below its row; the strip is a grid with a shared label track
     * now (app.css), so a label may wrap and the baseline is the claim.
     *
     * Read from the rendered box rather than from the stylesheet - the defect
     * was a layout, not a declaration, and a rule that is written but loses to
     * another would pass a test that only read the CSS.
     */
    const statStrip = async () =>
      page.$eval('#root main .stats', (dl) => {
        const tiles = [...dl.querySelectorAll(':scope > div')].map((el) => {
          const dt = el.querySelector('dt')
          const dd = el.querySelector('dd')
          const style = getComputedStyle(dd)
          return {
            label: dt.textContent,
            lead: el.hasAttribute('data-lead'),
            kind: el.dataset.kind ?? null,
            size: parseFloat(style.fontSize),
            family: style.fontFamily,
            row: Math.round(el.getBoundingClientRect().top),
            // The figure's baseline: the foot of an empty inline box set on
            // it, which is where the first line's glyphs stand whatever their
            // size - a lead figure's box starts higher than its neighbours',
            // and its baseline must not.
            baseline: (() => {
              const probe = document.createElement('span')
              probe.style.cssText = 'display:inline-block;width:0;height:0;vertical-align:baseline'
              dd.prepend(probe)
              const at = Math.round(probe.getBoundingClientRect().bottom)
              probe.remove()
              return at
            })(),
          }
        })
        // A strip wide enough for every tile has one row; a narrower one
        // wraps, which is not a defect. The claim is per row: no figure sits
        // below the figures beside it.
        const rows = new Map()
        for (const tile of tiles) rows.set(tile.row, [...(rows.get(tile.row) ?? []), tile])
        return {
          misalignedRows: [...rows.values()]
            .filter((row) => new Set(row.map((t) => t.baseline)).size > 1)
            .map((row) => row.map((t) => t.label).join(', ')),
          lead: tiles.filter((t) => t.lead),
          rest: tiles.filter((t) => !t.lead),
          names: tiles.filter((t) => t.kind === 'name'),
          figures: tiles.filter((t) => t.kind !== 'name'),
        }
      })

    // Every route the run has reached through go(), for the width sweep at its
    // end (AF-101): what the selected sections visited is what it sweeps.
    const visited = new Set()
    const go = async (route, heading) => {
      visited.add(route)
      // <main> is a stable node — only what Routes renders inside it changes — so
      // "an h2 exists" is still true of the page being NAVIGATED AWAY FROM, and
      // settle() then finds that old page perfectly settled. Callers that pass a
      // heading discriminate old from new by its text; the shape loop passes none
      // and had nothing to wait for, so an assertion could run against a DOM
      // mid-transition and count zero blocks. It held locally and broke on CI,
      // where a slower machine widens the window.
      //
      // Route elements are different component types, so React unmounts the old
      // subtree rather than reusing it: the old h2 leaves the document. Waiting
      // for that is a signal that needs no knowledge of the new page.
      // Two routes onto the SAME component (/seasons/1950 -> /seasons/2026) keep
      // the node and change its text; two onto different components replace it.
      // Either is proof the new route rendered. Best-effort: a page that
      // legitimately repeats the outgoing heading falls through to the waits
      // below, which is exactly the old behaviour rather than a hang.
      const outgoing = await page.$('#root main h1')
      const was = outgoing ? await outgoing.textContent() : null
      const samePage = await page.evaluate((to) => window.location.pathname === to, route)
      await page.evaluate((to) => {
        window.history.pushState({}, '', to)
        window.dispatchEvent(new PopStateEvent('popstate'))
      }, route)
      if (outgoing && !samePage) {
        await page
          .waitForFunction(
            ({ node, text }) => !node.isConnected || node.textContent !== text,
            { node: outgoing, text: was },
            { timeout: 10000 },
          )
          .catch(() => {})
      }
      await page.waitForFunction(
        (expected) => {
          const h1 = document.querySelector('#root main h1')
          return h1 && (!expected || h1.textContent.includes(expected))
        },
        heading,
        { timeout: 20000 },
      )
      await settle()
    }

    /**
     * Open the search palette with the key that opens it, and prove it opened.
     *
     * The key is Ctrl+K; App.jsx takes Cmd as well, and a bare `/` no longer
     * opens it at all (AX-15). One press is only reliable from a settled page:
     * the palette closes itself on a route change (AF-60), so a press made
     * while the previous navigation is still committing either lands in a
     * dying palette's own input or opens one the route change immediately
     * closes, and the wait spends its whole timeout on an element that will
     * never appear. That is what failed once in CI and
     * passed on a re-run of the same commit (AF-61): nothing the site did
     * wrong, and a red build either way.
     *
     * So press from a page with no palette on it and focus outside any field,
     * give the press a second to produce one, and press again if it did not.
     * Raising the timeout instead would have made the flake rarer and slower;
     * this makes it a press that either opens the palette or says it could not.
     */
    const openPalette = async (target, timeout = 10000) => {
      await target.waitForFunction(
        () =>
          !document.querySelector('.palette') &&
          !/^(input|textarea|select)$/i.test(document.activeElement?.tagName ?? ''),
        null,
        { timeout },
      )
      const deadline = Date.now() + timeout
      for (let attempt = 1; ; attempt += 1) {
        await target.keyboard.press('Control+k')
        const opened = await target
          .waitForSelector('.palette input', { timeout: 1000 })
          .then(() => true)
          .catch(() => false)
        if (opened) {
          // A retry that succeeds is a press the app swallowed from a page
          // that was settled and had focus outside every field — the one case
          // this loop would otherwise absorb, and the shape of a real
          // regression rather than of the race it was written for. Said out
          // loud rather than through note(), which is silent under --quiet
          // and so silent in CI, which is where it would matter. It costs a
          // line that should never be printed.
          if (attempt > 1) console.log(`  NOTE  Ctrl+K opened the palette on attempt ${attempt}, not the first`)
          return
        }
        if (Date.now() >= deadline) throw new Error('Ctrl+K did not open the search palette')
      }
    }

    /**
     * The total each table on the page holds, in document order.
     *
     * Every chart carries a table of its own numbers, which is the point of the
     * charts but is not what any of these assertions are about — so those are
     * skipped and the indexes below count the page's real tables.
     */
    const tableRows = () =>
      page.$$eval('#root main .table-wrap', (nodes) =>
        nodes.filter((node) => !node.closest('figure.figure')).map((node) => Number(node.dataset.rows)),
      )

    const text = (selector) => page.$eval(selector, (node) => node.textContent.trim()).catch(() => null)

    // The rows of the table under the h2 that starts with `heading`, where a
    // page's tables are not in a fixed order: the season being run gains the
    // next round's two above its standings (PD-49), and an index into
    // tableRows() would silently count the wrong one.
    const rowsUnder = (heading) =>
      page.$$eval(
        '#root main h2',
        (nodes, heading) => {
          const h2 = nodes.find((node) => node.textContent.trim().startsWith(heading))
          const wrap = [...(h2?.closest('section')?.querySelectorAll('.table-wrap') ?? [])].find((n) => !n.closest('figure.figure'))
          return wrap ? Number(wrap.dataset.rows) : null
        },
        heading,
      )

  // ---------------------------------------------------------------- booting

  await section('Boot', async () => {
    const started = Date.now()
    await page.goto(`${BASE}/`, { waitUntil: 'domcontentloaded' })
    await page.waitForSelector('#root main h1', { timeout: 60000 })
    // The handover moves focus to the new page's heading, so a screen reader
    // learns the document changed; it used to land on <body>.
    const focused = await page
      .waitForFunction(() => document.activeElement === document.querySelector('#root main h1'), null, { timeout: 5000 })
      .then(() => true)
      .catch(() => false)
    truthy(focused, 'the heading takes focus at handover')
    await settle()
    pass(`database opened and the first page rendered in ${Date.now() - started} ms`)

    const version = await text('#root .sitefoot dd')
    is(version, `v${one('SELECT value FROM meta WHERE key = ?', 'version')}`, 'footer reports the database version')

  })

  // -------------------------------------------------------------- landing

  /**
   * Where a reader lands, in the three moments that decide it: the offset the
   * handover puts back, the focus a client-side navigation moves, and the way
   * into the content that skips the header.
   *
   * A fresh page is a fresh IndexedDB, so the database is fetched again and
   * the handover window is wide enough to read inside. The init script holds
   * the reader at y = 1500 for exactly as long as the static page is there and
   * lets go the instant it is removed - a reader who scrolled once and then
   * stopped, without this test having to guess when 'ready' arrives.
   */
  await section('Landing  (the offset, the focus and the skip link)', async () => {
    /*
     * A page of its own for each arrival: an empty IndexedDB means the
     * database is fetched again, which is what makes the handover window wide
     * enough to read inside. Brought to the front and held with a timer rather
     * than requestAnimationFrame — a background tab's frames are paused, and a
     * hold that never runs reads as a reader who never scrolled, which is this
     * test passing itself.
     */
    const fresh = async (route) => {
      const target = await browser.newPage({ viewport: { width: 1280, height: 900 } })
      await target.bringToFront()
      await target.goto(`${BASE}${route}`, { waitUntil: 'domcontentloaded' })
      return target
    }
    const holdScroll = (target) =>
      target.addInitScript(() => {
        // `seen` because this starts before the document has been parsed: the
        // first tick can run while #prerendered does not exist YET, and a hold
        // that stops there is a reader who never scrolled - which reads as a
        // pass on the machine where the static page survives longest and a
        // failure on the one where it does not. It stops when the page it was
        // holding has gone, never before it has arrived.
        let seen = false
        window.__heldTo = 0
        // Every heading the static page carried, in order. A click on it
        // before the database opens fetches the asked-for page's prerendered
        // half and puts it there (IX-37), and the whole thing is gone the
        // moment the database is ready - so what it showed in between is
        // recorded as it happens rather than caught in flight.
        window.__staticHeadings = []
        const id = setInterval(() => {
          const pre = document.getElementById('prerendered')
          if (pre) {
            seen = true
            const heading = pre.querySelector('h1')?.textContent?.trim()
            if (heading && window.__staticHeadings.at(-1) !== heading) {
              window.__staticHeadings.push(heading)
            }
            window.scrollTo(0, 1500)
            window.__heldTo = Math.max(window.__heldTo, window.scrollY)
          } else if (seen) {
            clearInterval(id)
          }
        }, 16)
      })
    // What the hold actually achieved, so neither assertion below can pass by
    // never having scrolled in the first place.
    const wasHeld = async (target, where) =>
      atLeast(await target.evaluate(() => window.__heldTo), 1000, `the static ${where} was read down before the database opened`)
    // handOver() restores two frames after the removal. A settled read, not a
    // poll: polling accepts a value that something later undoes, which is the
    // whole failure being tested for.
    const settled = (target) => target.waitForTimeout(1500)

    const held = await browser.newPage({ viewport: { width: 1280, height: 900 } })
    await holdScroll(held)
    await held.bringToFront()
    await held.goto(`${BASE}/circuits/monza`, { waitUntil: 'domcontentloaded' })
    await held.waitForSelector('#root main h1', { timeout: 60000 })
    await held.waitForFunction(() => !document.getElementById('prerendered'), null, { timeout: 60000 })
    await settled(held)
    await wasHeld(held, 'circuit page')
    atLeast(
      await held.evaluate(() => window.scrollY),
      1000,
      'the handover leaves the reader where they were reading, not at the top of the page',
    )

    // /circuits renders a different component from /circuits/monza, so React
    // unmounts Page and mounts a new one. That is the navigation a per-instance
    // guard could not tell from the arrival, and it is every navigation out of
    // an index.
    await held.evaluate(() => {
      window.history.pushState({}, '', '/circuits')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await held.waitForFunction(
      () => document.querySelector('#root main h1')?.textContent.includes('Circuits'),
      null,
      { timeout: 20000 },
    )
    truthy(
      await held
        .waitForFunction(() => document.activeElement === document.querySelector('#root main h1'), null, {
          timeout: 5000,
        })
        .then(() => true)
        .catch(() => false),
      'an in-app navigation moves focus to the new page\'s heading, not to <body>',
    )

    // Document order rather than a Tab press: the handover and every
    // navigation leave focus on the h1, so Tab from there runs FORWARD out of
    // the heading and never reaches a link that sits above it. What has to be
    // true is that a reader at the top of the document meets this first.
    is(
      await held.evaluate(
        () =>
          document.querySelector(
            'a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])',
          )?.className ?? '',
      ),
      'skiplink',
      'the skip link is the first focusable thing in the document, before the wordmark',
    )
    await held.evaluate(() => document.querySelector('.skiplink').focus())
    truthy(
      await held.evaluate(() => {
        const box = document.querySelector('.skiplink').getBoundingClientRect()
        return box.width > 40 && box.height > 20 && box.top >= 0 && box.bottom < window.innerHeight
      }),
      'and is drawn on screen once it has focus, rather than staying hidden where it cannot be used',
    )
    await held.keyboard.press('Enter')
    truthy(
      await held.evaluate(() => document.activeElement === document.querySelector('#root main')),
      'and taking it puts focus inside <main>, past the eleven header stops',
    )

    // A route change that commits UNDER an open modal. Found by this suite:
    // the search palette is opened, the router catches up with a click made a
    // moment earlier, focus goes to the heading behind the palette -- and
    // Escape, pressed into the page, misses the dialog, which stays open over
    // a page nothing can click through to.
    //
    // The palette no longer survives that navigation to be stranded by it
    // (AF-60): a modal is about the page it was opened on. What still has to
    // hold is the half this found -- the reader is not left on <body> with the
    // page changed under them -- so both are asserted here.
    await openPalette(held)
    await held.evaluate(() => {
      window.history.pushState({}, '', '/drivers')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await held.waitForFunction(
      () => document.querySelector('#root main h1')?.textContent.includes('Drivers'),
      null,
      { timeout: 20000 },
    )
    truthy(
      await held
        .waitForFunction(() => !document.querySelector('.palette'), null, { timeout: 5000 })
        .then(() => true)
        .catch(() => false),
      'a route change closes the search palette, which described the page it was opened on',
    )
    truthy(
      await held
        .waitForFunction(
          () => document.activeElement === document.querySelector('#root main h1'),
          null,
          { timeout: 5000 },
        )
        .then(() => true)
        .catch(() => false),
      'and hands focus to the new heading rather than stranding it on <body>',
    )

    // The same route change with the next frame forced ahead of the render
    // that removes the palette. The router commits the new page, Page.jsx
    // finds focus still inside the palette and waits; the palette goes in a
    // LATER render, the one CloseSearchOnNavigate asks for. Page.jsx used to
    // look again after one frame, and nothing promises that render lands
    // inside one: a frame that came first found the palette still standing,
    // kept its hands off, and left the reader on <body> once it went. That is
    // the failure the check above showed once on #975 before passing on a
    // rerun; this order reproduces it, though what that runner did is not
    // known (AF-106).
    // Here the first frame asked for runs at once, inside the request, so
    // that order is the only one there is; the real one is back after it.
    await openPalette(held)
    await held.evaluate(() => {
      const frame = window.requestAnimationFrame
      window.__frame = frame
      window.requestAnimationFrame = (callback) => {
        window.requestAnimationFrame = frame
        callback(performance.now())
        return 0
      }
      window.history.pushState({}, '', '/constructors')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await held.waitForFunction(
      () => document.querySelector('#root main h1')?.textContent.includes('Constructors'),
      null,
      { timeout: 20000 },
    )
    truthy(
      await held
        .waitForFunction(
          () =>
            !document.querySelector('.palette') &&
            document.activeElement === document.querySelector('#root main h1'),
          null,
          { timeout: 5000 },
        )
        .then(() => true)
        .catch(() => false),
      'and still does when the next frame comes before the render that removes the palette',
    )
    await held.evaluate(() => {
      window.requestAnimationFrame = window.__frame
    })
    await held.close()

    /*
     * The same three things on the static page, which is the half a cold
     * arrival actually reads — and where main.jsx's holdLinks() turns a click
     * into a route change. A fragment link into the page the reader is
     * already on is not one: held, the skip link left focus on itself and put
     * "opening Skip to content" in the boot strip.
     */
    const cold = await fresh('/circuits/monza')
    truthy(
      await cold.evaluate(() => {
        const link = document.querySelector('#prerendered .skiplink')
        if (!document.getElementById('prerendered') || !link) return false
        link.focus()
        return document.activeElement === link
      }),
      'the static page carries the skip link, and it takes focus before the database is ready',
    )
    await cold.keyboard.press('Enter')
    is(
      await cold.evaluate(() => {
        const main = document.querySelector('#prerendered main#main')
        if (document.activeElement === main) return true
        return `focus went to .${document.activeElement?.className || document.activeElement?.tagName}`
      }),
      true,
      'and taking it reaches the static page\'s own content rather than being held as a route change',
    )
    await cold.close()

    /*
     * The other arrival. A click on the static page before the database is
     * open moves the router on — and now moves the static page with it: the
     * asked-for page's own prerendered half is fetched and put on screen, so
     * the reader has the page they clicked in a few hundred milliseconds
     * rather than at the end of a twenty-megabyte download (IX-37). The
     * download itself is never restarted, which is what holding the click has
     * always been for.
     *
     * So the offset then belongs to the page they asked for, because that is
     * the page they are reading: handOver() takes its arrival from the static
     * page actually in the document rather than from the route the app booted
     * on. Before this, the click left the register up and the offset was
     * dropped — 1,500 px into the circuit register being nowhere in
     * particular on one circuit's page.
     */
    const clicked = await browser.newPage({ viewport: { width: 1280, height: 900 } })
    await holdScroll(clicked)
    await clicked.bringToFront()
    await clicked.goto(`${BASE}/circuits`, { waitUntil: 'domcontentloaded' })
    truthy(
      await clicked.evaluate(() => {
        const link = document.querySelector('#prerendered a[href="/circuits/monza"]')
        if (!document.getElementById('prerendered') || !link) return false
        link.click()
        return true
      }),
      'the static register is still there to click through before the database is ready',
    )
    await clicked.waitForFunction(
      () => document.querySelector('#root main h1')?.textContent.includes('Monza'),
      null,
      { timeout: 60000 },
    )
    await clicked.waitForFunction(() => !document.getElementById('prerendered'), null, { timeout: 60000 })
    await settled(clicked)
    await wasHeld(clicked, 'register')
    const headings = await clicked.evaluate(() => window.__staticHeadings)
    truthy(
      headings.some((heading) => heading.includes('Monza')),
      `and the page they asked for is on screen from its own prerendered half while the database is still coming — the static page read ${headings.join(' then ') || '(nothing)'}`,
    )
    atLeast(
      await clicked.evaluate(() => window.scrollY),
      1000,
      'and the handover leaves them where they were reading on it, rather than at its top',
    )
    await clicked.close()

    /*
     * And the rows themselves (IX-19). The static /drivers is every one of the
     * 862; the app pages the register at 150, so the handover used to end a
     * table the reader had scrolled into at row 150 and say nothing. What has
     * to hold is that the app opens on at least what the static page drew —
     * counted from the static table itself rather than from a number written
     * here, because the register grows.
     */
    const register = await fresh('/drivers')
    const staticRows = await register.evaluate(() => {
      const table = document.querySelector('#prerendered table')
      return table ? table.querySelectorAll('tbody tr').length : 0
    })
    atLeast(staticRows, 200, 'the static register draws its rows before the database opens')
    await register.waitForFunction(() => !document.getElementById('prerendered'), null, { timeout: 60000 })
    await register.waitForSelector('#root main .table-wrap', { timeout: 20000 })
    const appShown = await register.evaluate(
      () => Number(document.querySelector('#root main .table-wrap')?.dataset.shown),
    )
    atLeast(
      appShown,
      staticRows,
      `the app takes over without deleting rows — ${appShown} drawn where the static page drew ${staticRows}`,
    )
    await register.close()

    /*
     * And the other half of it: the table still collapses, by the reader's
     * hand. /races is the one static table that is a declared leading slice -
     * its lede says the 200 most recently run - so a seeded /races opens on
     * 200 of its rows with "Show the remaining" under it for the rest. A
     * seeded table that had lost that button would have taken the reader's
     * way to the whole register with it.
     */
    const sliced = await fresh('/races')
    const slice = await sliced.evaluate(() => {
      const table = document.querySelector('#prerendered table')
      return table ? table.querySelectorAll('tbody tr').length : 0
    })
    await sliced.waitForFunction(() => !document.getElementById('prerendered'), null, { timeout: 60000 })
    await sliced.waitForSelector('#root main .table-wrap', { timeout: 20000 })
    const race = await sliced.evaluate(() => {
      const wrap = document.querySelector('#root main .table-wrap')
      return {
        total: Number(wrap?.dataset.rows),
        shown: Number(wrap?.dataset.shown),
        more: wrap?.querySelector('.table-foot button.more')?.textContent.trim() ?? '',
      }
    })
    is(race.shown, slice, `a static table that is a declared slice seeds that slice — ${slice} of ${race.total}`)
    truthy(
      race.more.startsWith('Show the remaining'),
      `and the rest is still the reader's to ask for — “${race.more}”`,
    )
    await sliced.close()

    /*
     * And the links that are not routes at all. /data links to /f1.db.gz,
     * /f1-geometry.db, /f1-parquet.zip, /schema.sql and /db-manifest.json,
     * none of them with a `download` attribute — a static host's
     * Content-Disposition is its own. Held as a route change, such a click
     * moved the address bar and fetched nothing; held and then served from
     * the prerendered page, a data file is megabytes pulled alongside the
     * download the hold exists to protect, and parsed as HTML.
     */
    const fileLink = await browser.newPage({ viewport: { width: 1280, height: 900 } })
    // Answered here rather than served, so the assertion costs a request and
    // not megabytes. What it reads is how the request was made: a navigation
    // the browser owns is a `document` request, and the hold fetching a page
    // to swap in is a `fetch` one. The Parquet bundle and not the database,
    // since D-47: the app fetches f1.db.gz itself while it boots, so those
    // requests would be counted with the click's.
    const askedFor = []
    await fileLink.route('**/f1-parquet.zip', (route) => {
      askedFor.push(route.request().resourceType())
      return route.fulfill({
        status: 200,
        contentType: 'application/octet-stream',
        body: 'stands in for the Parquet bundle',
      })
    })
    await fileLink.goto(`${BASE}/data`, { waitUntil: 'domcontentloaded' })
    truthy(
      await fileLink.evaluate(() => {
        const link = document.querySelector('#prerendered a[href="/f1-parquet.zip"]')
        if (!link || !document.getElementById('prerendered')) return false
        link.click()
        return true
      }),
      'the static data page offers the data files before the database is open',
    )
    await fileLink.waitForTimeout(500)
    is(
      askedFor.join(', ') || '(no request)',
      'document',
      'and a click on it is the browser downloading a file, not the boot window fetching a page',
    )
    is(
      await fileLink.evaluate(() => location.pathname),
      '/data',
      'and the reader is left on the page they were reading',
    )
    await fileLink.close()

    // And the file links with no extension to give them away, on a page of
    // their own so the first click's download cannot have taken the static
    // page with it. Answered as the host answers this one — text/plain, which
    // the browser renders rather than saves.
    const plainFile = await browser.newPage({ viewport: { width: 1280, height: 900 } })
    const askedPlain = []
    await plainFile.route('**/SHA256SUMS', (route) => {
      askedPlain.push(route.request().resourceType())
      return route.fulfill({ status: 200, contentType: 'text/plain; charset=utf-8', body: 'a digest' })
    })
    await plainFile.goto(`${BASE}/data`, { waitUntil: 'domcontentloaded' })
    truthy(
      await plainFile.evaluate(() => {
        const link = document.querySelector('#prerendered a[href="/SHA256SUMS"]')
        if (!link) return false
        link.click()
        return true
      }),
      'the static data page offers SHA256SUMS, which has no extension to give it away',
    )
    await plainFile.waitForTimeout(500)
    is(
      askedPlain.join(', ') || '(no request)',
      'document',
      'and a click on it is the browser\'s as well, not a page fetched into the boot window',
    )
    await plainFile.close()

    // Every section after this one drives the shared page, which has been in
    // the background throughout.
    await page.bringToFront()
  })

  /**
   * The handover, on every page type (VD-79; docs/design-system.md section 8,
   * test 10).
   *
   * Focus fell to <body> at the handover on the driver, constructor and
   * season pages in six cold loads of six, because main.jsx focused an h1
   * the page had not drawn yet; the status region's last words were
   * "Querying the database…"; and the app's empty first frame pushed the
   * footer off the screen, a layout shift of 0.57 on every race and driver
   * page. The app now renders out of sight and takes the static page's place
   * once its h1 is there (main.jsx), the h1 takes focus, and index.html's
   * status region says the page has finished loading.
   *
   * One context, so the first arrival is cold - the database fetched, and
   * held a moment so the static page is read first, as on the slow line the
   * critique measured - and the rest open from IndexedDB: the same handover,
   * faster. The shift is counted from the moment the static page leaves.
   *
   * Without the web fonts (PM-80). They are Google's, and a route handler
   * turns off the HTTP cache, so every page here fetched them over the
   * network: a font landing after the swap reflows the app's page, and the
   * shift is charged to the handover. Holding the fonts past the swap gives
   * 0.166 to 0.200 on /constructors/ferrari, where CI failed at 0.200 three
   * times: the likeliest cause, though no failing run was seen with its fonts
   * late, and why Ferrari alone failed is not established. The stylesheet is
   * answered empty, so every page is measured on the fallback stacks from
   * first paint to last, and a shift here is the swap's own.
   */
  // A race page with a timetable (CD-59): a round not yet run where there is
  // one, since it leads with the timetable, and the latest held otherwise.
  const timetableRound = db
    .prepare(
      `SELECT r.year, r.round FROM races r WHERE EXISTS (SELECT 1 FROM sessions s WHERE s.race_id = r.id)
        ORDER BY r.status = 'scheduled' DESC, r.year DESC, r.round DESC LIMIT 1`,
    )
    .get()
  const TIMETABLE_ROUTE = timetableRound ? `/races/${timetableRound.year}/${timetableRound.round}` : null

  await section('The handover  (focus, the status line and nothing moving, on every page type: VD-79)', async () => {
    const ROUTES = [
      '/',
      '/drivers/hamilton',
      '/constructors/ferrari',
      '/seasons/2026',
      '/races/2024/21',
      '/circuits/monza',
      '/cars/lotus-72',
      '/grands-prix/monaco',
      '/records/most-wins',
      '/drivers',
      '/data/quality',
      // CD-57: a calendar of race days, every one rewritten in the reader's
      // format at the handover.
      '/seasons/1997',
      // CD-59: a timetable, every start rewritten in the reader's form - in
      // en-US a 12-hour clock, wider than the house form's.
      ...(TIMETABLE_ROUTE ? [TIMETABLE_ROUTE] : []),
    ]
    // en-US, so the handover is measured where the dates change width: the
    // static page's "9 Mar 1997" becomes the app's "Mar 9, 1997" (CD-57).
    const held = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale: 'en-US' })
    // The app at the static half's clock: what the handover moves is
    // measured within one state of home's season block (AF-135), not across
    // the days since the build.
    await held.clock.setFixedTime(STATIC_NOW)
    await held.route(/f1\.db\.gz/, async (request) => {
      await new Promise((resolve) => setTimeout(resolve, 1500))
      await request.continue()
    })
    await held.route(/fonts\.googleapis\.com/, (request) =>
      request.fulfill({ status: 200, contentType: 'text/css', body: '' }),
    )
    await held.addInitScript(() => {
      window.__static = false
      window.__handedAt = null
      window.__shift = 0
      new MutationObserver(() => {
        const there = Boolean(document.getElementById('prerendered'))
        if (there) window.__static = true
        else if (window.__static && window.__handedAt === null) window.__handedAt = performance.now()
      }).observe(document, { childList: true, subtree: true })
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          if (!entry.hadRecentInput && window.__handedAt !== null && entry.startTime >= window.__handedAt) {
            window.__shift += entry.value
          }
        }
      }).observe({ type: 'layout-shift', buffered: true })
    })
    const lost = []
    const unsaid = []
    const moved = []
    const fonted = []
    let handed = 0
    for (const route of ROUTES) {
      const target = await held.newPage()
      await target.goto(`${BASE}${route}`, { waitUntil: 'domcontentloaded' })
      await target.waitForFunction(() => window.__handedAt !== null && document.querySelector('#root main h1'), null, {
        timeout: 60000,
      })
      // handOver() focuses two frames after the swap, and Page's own effect
      // later still where its h1 arrives late; a settled read, not a poll.
      await target.waitForTimeout(1500)
      const got = await target.evaluate(() => {
        const h1 = document.querySelector('#root main h1')
        const active = document.activeElement
        return {
          focused: active === h1,
          on: active === document.body ? '<body>' : `${active?.tagName.toLowerCase()} “${(active?.textContent ?? '').trim().slice(0, 40)}”`,
          h1: h1?.textContent ?? '',
          status: document.getElementById('page-status')?.textContent ?? null,
          shift: window.__shift,
          faces: document.fonts.size,
        }
      })
      handed += 1
      if (got.faces > 0) fonted.push(`${route}: ${got.faces}`)
      if (!got.focused) lost.push(`${route}: focus is on ${got.on}`)
      if (got.status !== handoverWords(got.h1)) unsaid.push(`${route}: the status region says “${got.status ?? '(no region)'}”`)
      if (got.shift >= 0.05) moved.push(`${route}: ${got.shift.toFixed(3)}`)
      await target.close()
    }
    await held.close()
    is(handed, ROUTES.length, 'every page type was handed over from its static page')
    // A font host the route above no longer matches puts the fonts back in
    // the measurement, and this says so before a shift does.
    if (fonted.length === 0) pass('with no web font on any of them, so what moves is the handover')
    for (const message of fonted) fail(`a web font reached the handover's page — ${message}`)
    if (lost.length === 0) pass(`focus is on the h1 after the handover on all ${ROUTES.length} page types`)
    for (const message of lost) fail(message)
    if (unsaid.length === 0) pass('and the status region, mounted from the first paint, says the page has finished loading')
    for (const message of unsaid) fail(message)
    if (moved.length === 0) pass('and nothing moves when the app takes over: a layout shift under 0.05 on every one (it was 0.57)')
    for (const message of moved) fail(`the handover moved the page — ${message}`)
  })

  /**
   * A wait too short to notice is not drawn (AF-199). A cached visit usually
   * opens the database before the strip could be read, and it used to flash
   * at the foot of the screen. It is in the
   * document from the first render, its live region with it, but drawn only
   * once the wait passes NOTICE_AFTER; a download held open here keeps the
   * wait long enough to see both halves.
   */
  await section('The boot strip  (not drawn for a wait too short to notice)', async () => {
    const slow = await browser.newContext()
    let release
    const held = new Promise((resolve) => {
      release = resolve
    })
    await slow.route('**/f1.db*', async (route) => {
      await held
      await route.abort()
    })
    try {
      const waiting = await slow.newPage()
      await waiting.goto(`${BASE}/circuits`, { waitUntil: 'domcontentloaded' })
      // One read in the page, the moment the strip is attached, so nothing
      // between two round trips can let the timer fire first.
      const first = await waiting
        .waitForFunction(
          () => {
            const node = document.querySelector('.boot-strip')
            if (!node) return null
            const live = node.querySelector('.boot-phase[role="status"]')
            return { opacity: getComputedStyle(node).opacity, live: Boolean(live), said: live?.textContent ?? '' }
          },
          null,
          { timeout: 20000, polling: 'raf' },
        )
        .then((handle) => handle.jsonValue())
      truthy(
        first.opacity === '0' && first.live && first.said === '',
        `the strip is in the document from the first render, neither drawn nor read out — opacity ${first.opacity}, live region ${first.live}, saying "${first.said}"`,
      )
      const drawn = await waiting
        .waitForFunction(
          () => {
            const node = document.querySelector('.boot-strip')
            return (
              getComputedStyle(node).opacity === '1' && node.querySelector('.boot-phase').textContent.trim() !== ''
            )
          },
          null,
          { timeout: 5000 },
        )
        .then(() => true)
        .catch(() => false)
      truthy(drawn, 'and is drawn, and its phase read out, once the wait is long enough to notice')
    } finally {
      release()
      await slow.close()
    }
  })

  /**
   * The arrival where the database never comes at all.
   *
   * A blocked host, a captive portal, a file the deploy lost: the app cannot
   * open, and the 2,385 prerendered pages are the whole of what the reader
   * has. Holding a click then strands them for good — no router is coming to
   * render the route the address bar now names, so the URL read /records
   * while the heading still said Drivers, with no way out but a reload
   * nobody was told to attempt (IX-37). The anchors have to come back.
   *
   * And the console is the one page with no figures to fall back to, so the
   * strip cannot offer it the reassurance it offers everywhere else (CD-40).
   */
  await section('A database that never arrives  (the links come back)', async () => {
    const blocked = await browser.newContext()
    // The manifest still answers, so this is the download failing rather than
    // a site that was never deployed — the failure a reader actually meets.
    await blocked.route('**/f1.db*', (route) => route.abort())
    const stranded = await blocked.newPage()
    const failed = () =>
      stranded.waitForFunction(
        () => document.querySelector('.boot-strip .boot-phase')?.textContent.includes('could not be opened'),
        null,
        { timeout: 60000 },
      )

    await stranded.goto(`${BASE}/circuits`, { waitUntil: 'domcontentloaded' })
    await failed()
    truthy(
      await stranded.$eval('#prerendered', (node) => node.textContent.includes('Monza')),
      'the static register is still the page, with the figures from the last published build',
    )
    await stranded.click('#prerendered a[href="/circuits/monza"]')
    await stranded.waitForURL(`${BASE}/circuits/monza`, { timeout: 20000 })
    await failed()
    truthy(
      await stranded.evaluate(
        () =>
          location.pathname === '/circuits/monza' &&
          Boolean(document.querySelector('#prerendered h1')?.textContent.includes('Monza')),
      ),
      'and a click on it still navigates, so the address bar and the heading name the same page',
    )

    await stranded.goto(`${BASE}/data/sql`, { waitUntil: 'domcontentloaded' })
    await failed()
    const strip = await stranded.$eval('.boot-strip .boot-phase', (node) => node.textContent)
    truthy(
      strip.includes('nothing here to query') && !strip.includes('figures on this page'),
      `the console is not told its missing figures are from the last build — “${strip.trim()}”`,
    )
    truthy(
      !(await stranded.innerText('#prerendered')).includes('needs JavaScript'),
      'and is not told it needs JavaScript in a tab that is running it',
    )

    /*
     * And the other order: the click first, the failure after it. The
     * connection drops mid-thought, so the held route's own page cannot be
     * fetched either — and the reader is left standing on the register with
     * the address bar naming a circuit, no router coming to render it, and a
     * strip offering figures that belong to a page they cannot see. The
     * address bar goes back to the page on screen.
     */
    const stalled = await blocked.newPage()
    // A page route is answered before the context's, so the failure arrives
    // four seconds in - long enough to click inside - rather than at once.
    await stalled.route('**/f1.db*', async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 4000))
      await route.abort()
    })
    await stalled.route('**/circuits/monza', (route) => route.abort())
    await stalled.goto(`${BASE}/circuits`, { waitUntil: 'domcontentloaded' })
    await stalled.click('#prerendered a[href="/circuits/monza"]')
    await stalled.waitForFunction(() => location.pathname === '/circuits/monza', null, { timeout: 15000 })
    // The promise has to be made before its withdrawal below means anything:
    // a strip that never named the page would pass that check too (CR-40).
    truthy(
      await stalled
        .waitForFunction(
          () => / — opening .*Monza.* when it is ready/.test(document.querySelector('.boot-strip .boot-phase')?.textContent ?? ''),
          null,
          { timeout: 3000 },
        )
        .then(() => true)
        .catch(() => false),
      'a click held during the download is answered in the strip, which names the page it will open',
    )
    await stalled.waitForFunction(
      () => document.querySelector('.boot-strip .boot-phase')?.textContent.includes('could not be opened'),
      null,
      { timeout: 60000 },
    )
    await stalled.waitForTimeout(250)
    is(
      await stalled.evaluate(
        () => `${location.pathname} ${document.querySelector('#prerendered h1')?.textContent}`,
      ),
      '/circuits Circuits',
      'a click held before the failure leaves the address bar naming the page the reader can see',
    )
    truthy(
      !(await stalled.$eval('.boot-strip .boot-phase', (node) => node.textContent)).includes('opening'),
      'and the strip stops promising a page nothing is going to open',
    )

    // The connection comes back and the reader presses the button: retryOpen()
    // has to forget the failed open, or the press waits on it for good (CR-40).
    await stranded.goto(`${BASE}/circuits`, { waitUntil: 'domcontentloaded' })
    await failed()
    await blocked.unroute('**/f1.db*')
    await stranded.click('.boot-strip button')
    truthy(
      await stranded
        .waitForFunction(
          () => !document.getElementById('prerendered') && document.querySelector('#root main h1')?.textContent.includes('Circuits'),
          null,
          { timeout: 60000 },
        )
        .then(() => true)
        .catch(() => false),
      'and Try again opens the database once it can be reached, and the app takes the page over',
    )
    await blocked.close()

    /*
     * D-47: a browser with no DecompressionStream cannot open the site, and
     * the strip over the prerendered page is where it hears so - the reason
     * and the repository copy, and no Try again that cannot work. The worker
     * has a DecompressionStream of its own, so the download is refused too,
     * which is what that browser's open comes to.
     */
    const old = await browser.newContext()
    await old.addInitScript(() => {
      delete window.DecompressionStream
    })
    await old.route('**/f1.db*', (route) => route.abort())
    const oldPage = await old.newPage()
    await oldPage.goto(`${BASE}/circuits`, { waitUntil: 'domcontentloaded' })
    await oldPage.waitForFunction(
      () => document.querySelector('.boot-strip .boot-phase')?.textContent.includes('updating it will open the site'),
      null,
      { timeout: 60000 },
    )
    truthy(
      await oldPage.$eval('.boot-strip .boot-phase a[href$="/raw/main/f1.db"]', (a) => Boolean(a)),
      'a browser that cannot unpack the data is told why, and where the file is',
    )
    is(
      await oldPage.$$eval('.boot-strip button', (nodes) => nodes.length),
      0,
      'and is not offered a retry that cannot work',
    )
    await old.close()
  })

  // ------------------------------------------------------------- the JSON API

  // D-48: the database as static JSON, one file per thing, written at build
  // time from the same f1.db. Every figure here is read out of the database,
  // so the files are held to it rather than to a number typed in the test.
  await section('The masthead span  (both renderers, off the season register: SD-12)', async () => {
    // The app's half was typed, and the static half derived, so the two agreed
    // only until the next season was registered. Both now read the register:
    // the app through the manifest's meta.coverage_seasons, the static page
    // through its own query.
    const { lo, hi } = db.prepare('SELECT MIN(year) AS lo, MAX(year) AS hi FROM seasons').get()
    const expected = `${lo}–${hi} · every championship race`
    const strap = (n) => n.textContent
    // Read where the shared page already is, without go(): the masthead is
    // the same on every route, and the section after this one reads the
    // overview's tiles off whatever page it finds.
    is(await page.$eval('#root .wordmark > span > span', strap), expected, "the app's masthead states the span the register holds")
    const noJs = await browser.newContext({ javaScriptEnabled: false })
    const plain = await noJs.newPage()
    await plain.goto(`${BASE}/circuits`, { waitUntil: 'load' })
    is(await plain.$eval('#prerendered .wordmark > span > span', strap), expected, "and so does the static page's")
    await noJs.close()
  })

  /**
   * The masthead keeps its boxes at the handover (AF-198). The static half
   * wrote the wordmark's words and the section links only, so the mark, the
   * search button and the theme toggle popped in with the app and the links
   * moved over for them; and the app sets the section a page is in in
   * semibold, which moved the links after it. The handover's layout shift
   * stayed under 0.05 throughout, so *The handover* did not catch it: this
   * reads the boxes.
   *
   * Each item's box on the static page with scripts off - so it is the
   * static page, however fast the database opens - against the same item in
   * the app, at a desktop and a phone width, where the masthead wraps to two
   * rows, on home (no section marked) and a driver's page (Drivers marked).
   * The web fonts are answered empty in both, as in *The handover*, so a
   * font landing in one and not the other is not what is measured.
   */
  await section('The masthead keeps its boxes at the handover  (/, /drivers/hamilton, at 1280 and 375: AF-198)', async () => {
    const PARTS = ['.masthead', '.wordmark', '.wordmark svg', '.masthead nav', '.search-trigger', '.theme-toggle']
    const boxes = ([root, parts]) =>
      parts.flatMap((selector) =>
        [...document.querySelectorAll(`${root} ${selector}`), ...(selector === '.masthead nav' ? document.querySelectorAll(`${root} .masthead nav a`) : [])].map(
          (node) => {
            const box = node.getBoundingClientRect()
            const name = node.tagName === 'A' && node.closest('nav') ? `nav “${node.textContent.trim()}”` : selector
            // The static template's line breaks are whitespace between
            // flex items, which draw nothing; a space inside a line is kept.
            return {
              name,
              text: node.textContent.replace(/\s*\n\s*/g, '').trim(),
              current: node.getAttribute('aria-current'),
              box: [box.x, box.y, box.width, box.height].map(Math.round),
            }
          },
        ),
      )
    const quiet = (context) =>
      context.route(/fonts\.googleapis\.com/, (request) => request.fulfill({ status: 200, contentType: 'text/css', body: '' }))
    for (const width of [1280, 375]) {
      const viewport = { width, height: 900 }
      const off = await browser.newContext({ javaScriptEnabled: false, viewport })
      const on = await browser.newContext({ viewport })
      await quiet(off)
      await quiet(on)
      for (const route of ['/', '/drivers/hamilton']) {
        const plain = await off.newPage()
        await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
        const before = await plain.evaluate(boxes, ['#prerendered', PARTS])
        await plain.close()
        const app = await on.newPage()
        await app.goto(`${BASE}${route}`, { waitUntil: 'load' })
        await app.waitForFunction(() => !document.getElementById('prerendered') && document.querySelector('#root main h1'), null, {
          timeout: 60000,
        })
        const after = await app.evaluate(boxes, ['#root', PARTS])
        await app.close()
        const where = `${route} at ${width}`
        // The wordmark, its mark, the nav and its eight links, the two
        // controls and the masthead itself: fewer is a selector gone stale,
        // and a comparison of nothing would pass.
        atLeast(before.length, 14, `${where}: the static masthead's parts are found`)
        is(before.map((part) => part.name).join(', '), after.map((part) => part.name).join(', '), `${where}: the static masthead has the app's parts, in its order`)
        const moved = before.filter((part, i) => {
          const other = after[i]
          return (
            !other ||
            part.text !== other.text ||
            part.current !== other.current ||
            part.box.some((value, k) => Math.abs(value - other.box[k]) > 1)
          )
        })
        if (moved.length === 0) pass(`${where}: every one keeps its box and its words when the app takes over (${before.length} parts)`)
        for (const part of moved) {
          const other = after[before.indexOf(part)]
          fail(
            `${where}: ${part.name} is [${part.box}] “${part.text}” (current ${part.current}) on the static page and [${other?.box}] “${other?.text}” (current ${other?.current}) in the app`,
          )
        }
        // The case the semibold link is: without a section marked in the
        // app, the comparison above would pass without reading one.
        if (route === '/drivers/hamilton') {
          is(after.find((part) => part.name === 'nav “Drivers”')?.current ?? null, 'page', `${where}: the app marks Drivers, so a marked link is compared`)
        }
      }
      await off.close()
      await on.close()
    }
    // An Apple keyboard, where the app names the key ⌘K and the static page
    // can only write Ctrl K: main.jsx renames the static key after the first
    // paint, so the key's box, not the script's timing, is what keeps the
    // links still. The database held a moment so the static page is read
    // with scripts on; its boxes against the plain static page's, then the
    // app's.
    const viewport = { width: 1280, height: 900 }
    const off = await browser.newContext({ javaScriptEnabled: false, viewport })
    const mac = await browser.newContext({ viewport })
    await quiet(off)
    await quiet(mac)
    await mac.addInitScript(() => {
      Object.defineProperty(Navigator.prototype, 'platform', { get: () => 'MacIntel' })
      Object.defineProperty(Navigator.prototype, 'userAgentData', { get: () => undefined })
    })
    await mac.route(/f1\.db\.gz/, async (request) => {
      await new Promise((resolve) => setTimeout(resolve, 1500))
      await request.continue()
    })
    const plain = await off.newPage()
    await plain.goto(`${BASE}/drivers/hamilton`, { waitUntil: 'load' })
    const before = await plain.evaluate(boxes, ['#prerendered', PARTS])
    await plain.close()
    const app = await mac.newPage()
    await app.goto(`${BASE}/drivers/hamilton`, { waitUntil: 'domcontentloaded' })
    const renamed = await app.evaluate(boxes, ['#prerendered', PARTS])
    const key = await app.$eval('#prerendered .search-trigger kbd', (kbd) => kbd.textContent)
    await app.waitForFunction(() => !document.getElementById('prerendered') && document.querySelector('#root main h1'), null, {
      timeout: 60000,
    })
    const after = await app.evaluate(boxes, ['#root', PARTS])
    const appKey = await app.$eval('#root .search-trigger kbd', (kbd) => kbd.textContent)
    await app.close()
    await off.close()
    await mac.close()
    is(key, '⌘Command K', 'on an Apple keyboard the static page names the key as the app does')
    is(appKey, '⌘Command K', 'and so does the app, so an Apple keyboard is what was measured')
    atLeast(before.length, 14, "on an Apple keyboard the static masthead's parts are found")
    for (const [label, other] of [
      ['once the static key is renamed', renamed],
      ['and in the app', after],
    ]) {
      const moved = before.filter((part, i) => !other[i] || part.name !== other[i].name || part.box.some((value, k) => Math.abs(value - other[i].box[k]) > 1))
      if (moved.length === 0) pass(`/drivers/hamilton at 1280 on an Apple keyboard, ${label}: every part keeps its box (${before.length} parts)`)
      for (const part of moved) {
        const twin = other[before.indexOf(part)]
        fail(`on an Apple keyboard, ${label}: ${part.name} is [${part.box}] with Ctrl K and [${twin?.box}] with ⌘K`)
      }
    }
  })

  await section('On this page and the dateline  (records and race pages, both renderers: IA-30)', async () => {
    // The strip's links are lib/wayfinding.js's lists, and each renderer
    // gives its sections their ids from the same conditions it draws them on.
    // Read off the page, not off the list: every top-level section heading is
    // linked, in order, by its own words, and every link lands on that
    // section, so a section added without its link, or a link left to a
    // section that has gone, fails here in whichever half it happened.
    const readStrip = (root) => {
      const main = document.querySelector(root)
      const clean = (node) => node.textContent.replace(/\s+/g, ' ').trim()
      const strip = main.querySelector('.page > nav.on-this-page')
      const headings = [...main.querySelectorAll('.page > section > h2, .page > section > details.session-sheets > summary')]
      const links = strip ? [...strip.querySelectorAll('a')] : []
      return {
        strip: Boolean(strip),
        label: strip?.querySelector('p')?.textContent ?? null,
        links: links.map((a) => `${a.getAttribute('href')} ${clean(a)}`),
        headings: headings.map(clean),
        landed: links.map((a, i) => {
          const target = main.querySelector(`[id="${a.getAttribute('href').slice(1)}"]`)
          const heading = headings[i]
          return Boolean(target && heading && (target === heading || target.contains(heading)) && clean(heading).startsWith(clean(a)))
        }),
      }
    }
    const next = db
      .prepare(
        `SELECT r.year, r.round, r.name_used FROM races r
          WHERE r.status = 'scheduled' AND r.year >= (SELECT CAST(value AS INTEGER) FROM meta WHERE key = 'current_season')
          ORDER BY r.year, r.round LIMIT 1`,
      )
      .get()
    const sprint = one("SELECT r.year || '/' || r.round FROM races r WHERE r.sprint = 1 AND r.status = 'completed' ORDER BY r.year DESC, r.round DESC LIMIT 1")
    const routes = ['/records', `/races/${sprint}`, ...(next ? [`/races/${next.year}/${next.round}`] : [])]
    const app = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'en-GB' })
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const live = await app.newPage()
    const plain = await noJs.newPage()
    for (const route of routes) {
      await live.goto(`${BASE}${route}`, { waitUntil: 'load' })
      await live.waitForSelector('#root main h1')
      await live.waitForFunction(() => !document.querySelector('#root main .state:not(.is-empty), #root main .skeleton-table'))
      await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      const halves = [
        ['the app', await live.evaluate(readStrip, '#root main')],
        ['the static page', await plain.evaluate(readStrip, '#prerendered')],
      ]
      for (const [half, got] of halves) {
        truthy(got.strip && got.label === 'On this page', `${route}, ${half}: the strip is a block of the page, labelled`)
        is(got.links.length, got.headings.length, `${route}, ${half}: one link for each of the ${got.headings.length} section headings`)
        truthy(
          got.links.length > 1 && got.landed.every(Boolean),
          `${route}, ${half}: each link lands on its section, in order — ${got.links.filter((_, i) => !got.landed[i]).join('; ') || 'all'}`,
        )
      }
      is(halves[0][1].links.join(' | '), halves[1][1].links.join(' | '), `${route}: the two halves list the same links`)
    }

    // It sticks under the masthead, and a section it opens comes to rest
    // under it rather than behind it.
    await live.goto(`${BASE}/races/${sprint}`, { waitUntil: 'load' })
    await live.waitForSelector('#root main .on-this-page')
    await live.click('#root main .on-this-page a[href="#qualifying"]')
    await live.waitForTimeout(400)
    const rest = await live.evaluate(() => {
      const strip = document.querySelector('#root main .on-this-page').getBoundingClientRect()
      const masthead = document.querySelector('#root .masthead').getBoundingClientRect()
      const heading = document.querySelector('#root main #qualifying > h2').getBoundingClientRect()
      return { strip: strip.top, bottom: strip.bottom, masthead: masthead.bottom, heading: heading.top, y: window.scrollY }
    })
    truthy(rest.y > 900 && Math.abs(rest.strip - rest.masthead) <= 1, `the strip is stuck under the masthead — at ${Math.round(rest.strip)}, the masthead ending at ${Math.round(rest.masthead)}`)
    truthy(rest.heading >= rest.bottom && rest.heading < rest.bottom + 40, `and the section it opened rests under it — its heading at ${Math.round(rest.heading)}, the strip ending at ${Math.round(rest.bottom)}`)

    // The dateline, in both halves: the database's version and the next race.
    const version = one("SELECT value FROM meta WHERE key = 'version'")
    const readDateline = () => {
      const line = document.querySelector('.dateline')
      const link = line?.querySelector('a')
      return { text: line?.textContent ?? '', href: link?.getAttribute('href') ?? null, name: link?.textContent ?? null }
    }
    for (const [half, got] of [
      ['the app', await live.evaluate(readDateline)],
      ['the static page', await plain.evaluate(readDateline)],
    ]) {
      truthy(got.text.startsWith(`Database v${version}, built `), `${half}: the dateline names the database's version and build — ${got.text}`)
      if (next) {
        is(got.href, `/races/${next.year}/${next.round}`, `${half}: and links the next race to run`)
        is(got.name, `${next.year} ${next.name_used}`, `${half}: by its page's own name`)
      } else is(got.href, null, `${half}: and, with no race scheduled, names none`)
    }
    await app.close()
    await noJs.close()
  })

  await section('The JSON API  (/api/v1)', async () => {
    const get = async (path) => {
      const response = await fetch(`${BASE}/api/v1/${path}`)
      return { status: response.status, body: response.ok ? await response.json() : null }
    }
    const index = await get('index.json')
    is(index.status, 200, 'the index is served')
    is(index.body?.meta?.version, one("SELECT value FROM meta WHERE key = 'version'"), 'and names the version it was written from')
    truthy(index.body?.meta?.licence === 'CC BY-SA 4.0' && index.body?.meta?.attribution?.endsWith('/data/sources'), 'and carries the licence and where the attribution is')

    const register = await get('drivers.json')
    is(register.body?.data?.length, count('SELECT COUNT(*) FROM drivers'), 'the drivers file holds every driver in the register')

    const [year, round] = [2026, one("SELECT MAX(round) FROM races WHERE year = 2026 AND status = 'completed'")]
    const race = await get(`races/${year}/${round}.json`)
    const winner = race.body?.data?.classification?.find((e) => e.finish_position === 1)?.driver_id
    is(
      winner,
      one('SELECT e.driver_id FROM race_entries e JOIN races r ON r.id = e.race_id WHERE r.year = ? AND r.round = ? AND e.finish_position = 1', year, round),
      `a race weekend's file carries its classification — ${year} round ${round}`,
    )
    is(
      race.body?.data?.practice?.length,
      count('SELECT COUNT(*) FROM practice p JOIN races r ON r.id = p.race_id WHERE r.year = ? AND r.round = ?', year, round),
      'and every practice row of it',
    )

    const driver = await get('drivers/hamilton.json')
    is(
      driver.body?.data?.entries?.length,
      count("SELECT COUNT(*) FROM race_entries WHERE driver_id = 'hamilton'"),
      "a driver's file carries every race entry",
    )
    is((await get('drivers/no-such-driver.json')).status, 404, 'and an id the register does not hold is a 404, not an empty file')

    // Review of #711: a shared win keeps both drivers, and a circuit still in
    // use has a last Grand Prix rather than a null that reads as unknown.
    const shared = db
      .prepare(`SELECT r.circuit_id, r.year, r.round FROM races r WHERE
                  (SELECT COUNT(*) FROM race_entries e WHERE e.race_id = r.id AND e.finish_position = 1) > 1
                ORDER BY r.year LIMIT 1`)
      .get()
    const circuitFile = await get(`circuits/${shared.circuit_id}.json`)
    is(
      circuitFile.body?.data?.races?.find((r) => r.year === shared.year && r.round === shared.round)?.winner_ids?.length,
      count(
        'SELECT COUNT(*) FROM race_entries e JOIN races r ON r.id = e.race_id WHERE r.year = ? AND r.round = ? AND e.finish_position = 1',
        shared.year,
        shared.round,
      ),
      `a shared win keeps every winner — ${shared.year} round ${shared.round}`,
    )
    const monza = await get('circuits/monza.json')
    is(
      monza.body?.data?.circuit?.derived_last_gp,
      one("SELECT last_gp FROM v_circuits WHERE id = 'monza'"),
      'and a circuit in use has its last Grand Prix, as its page does',
    )
    // The stored figure is kept beside it, not overwritten: Istanbul's stored
    // last Grand Prix is a scheduled year the race records cannot know yet.
    const istanbul = await get('circuits/istanbul.json')
    is(
      `${istanbul.body?.data?.circuit?.last_gp} ${istanbul.body?.data?.circuit?.derived_last_gp}`,
      `${one("SELECT last_gp FROM circuits WHERE id = 'istanbul'")} ${one("SELECT last_gp FROM v_circuits WHERE id = 'istanbul'")}`,
      'and a stored last Grand Prix the records cannot know yet is kept beside the derived one',
    )

    // The preview server does not read _headers; the host does. So the rule
    // is read from the file the host is given.
    const headers = readFileSync(join(web, 'dist', '_headers'), 'utf8')
    truthy(
      /\/api\/\*\n\s+Access-Control-Allow-Origin: \*/.test(headers),
      "the host is told to open /api/ to any origin, since a file another site's script cannot read is not an API",
    )
  })

  // ------------------------------------------------------------------ home

  await section('/  (overview)', async () => {
    const racesRun = count("SELECT COUNT(*) FROM races WHERE status = 'completed'")
    // VD-109: the row counts are one line, no longer the tiles the page
    // opens on - the index's last line since the homepage flow review - and
    // the plate is the season being run, the same in both halves, with the
    // season's own block under the champion beside the last race.
    const quietHome = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1280, height: 900 } })
    const stillHome = await quietHome.newPage()
    await stillHome.goto(`${BASE}/`, { waitUntil: 'load' })
    const plate = homePlateNow()
    const shape = db.prepare(HOME_SHAPE).get()
    const readPlate = (root) => {
      const flat = (node) => (node?.textContent ?? '').replace(/\s+/g, ' ').trim()
      const section = document.querySelector(`${root} .page > header + section.section`)
      const index = document.querySelector(`${root} .board.index`)?.closest('section')
      return {
        // A strip the page opens on: the season's tiles under the champion
        // are the season block's, not the page's opening.
        tiles: section?.querySelectorAll('dl.stats:not(.season-plate-more dl.stats)').length ?? null,
        more: flat(section?.querySelector('.season-plate-main > .season-plate-more > .season-more')),
        label: flat(section?.querySelector('.season-plate-label')),
        name: flat(section?.querySelector('.season-plate-name')),
        nameHref: section?.querySelector('.season-plate-name a')?.getAttribute('href') ?? null,
        nameTag: section?.querySelector('.season-plate-name')?.tagName ?? null,
        levels: [...document.querySelectorAll(`${root} h1, ${root} h2, ${root} h3, ${root} h4`)].map((h) => Number(h.tagName[1])),
        margin: flat(section?.querySelector('.season-plate-margin')),
        figure: flat(section?.querySelector('.season-plate-figure')),
        aside: flat(section?.querySelector('.season-plate-split > .round-panel > .eyebrow')),
        // The race page's slabs since the homepage review's round two: each
        // slab's meta line opens on the team and where the driver started.
        steps: [...(section?.querySelectorAll('.season-plate-split > .round-panel ol.race-slabs > li .race-slab-meta > span:first-child') ?? [])].map(flat),
        line: flat(index?.querySelector(':scope > p.db-line')),
        figures: [...(index?.querySelectorAll(':scope > p.db-line > b') ?? [])].map(flat),
        trust: index?.querySelector(':scope > p.db-line > a')?.getAttribute('href') ?? null,
      }
    }
    const steps = lastPodium(db.prepare(PODIUM).all())
    for (const [half, tab, root] of [['the app', page, '#root main'], ['the static page', stillHome, '#prerendered main']]) {
      const got = await tab.evaluate(readPlate, root)
      is(got.tiles, 0, `/, ${half}: the page no longer opens on a strip of tiles`)
      is(got.figures.join(' '), dbLine(shape).map((p) => p.value).join(' '), `/, ${half}: the index's last line carries the six counts`)
      truthy(got.figures[0] === racesRun.toLocaleString('en-GB'), `/, ${half}: and leads with ${racesRun.toLocaleString('en-GB')} races run`)
      truthy(got.line.startsWith('In the database: ') && got.trust?.endsWith('data/quality'), `/, ${half}: and hands on to how far to trust it`)
      if (!plate) {
        is(got.label, '', `/, ${half}: no plate with nobody leading the season`)
        continue
      }
      is(got.label, `${plate.label}${plate.team ? ` · ${plate.team}` : ''}`, `/, ${half}: the plate's label names the season and the team`)
      is(got.name, plate.name, `/, ${half}: and the leader`)
      is(got.nameTag, 'H2', `/, ${half}: whose name is the plate section's h2`)
      is(got.levels.findIndex((level, i) => i > 0 && level > got.levels[i - 1] + 1), -1, `/, ${half}: so no heading skips a level (${got.levels.join(' ')})`)
      truthy(!plate.href || got.nameHref?.endsWith(plate.href), `/, ${half}: linked to their page`)
      is(got.margin, plate.margin ?? '', `/, ${half}: the margin is the plate's figure`)
      is(got.figure, [plate.margin, plate.sentence].filter(Boolean).join(' '), `/, ${half}: beside its sentence`)
      is(got.aside, 'Last race run', `/, ${half}: the last race stands beside the champion`)
      truthy(got.more.startsWith('Open the '), `/, ${half}: the season being run is under the champion, closing on its link (${got.more})`)
      is(got.steps.join(' / '), steps ? steps.map((s) => [s.constructor ?? '\u2014', s.start].filter(Boolean).join(' · ')).join(' / ') : '', `/, ${half}: its podium says where each driver started`)
    }
    await quietHome.close()

    // The homepage review's round two: under the champion, the leader's
    // season in four figures; with no round of the season left, the next
    // season's first race, counted down; and the champion over a photograph
    // of their car - only one canShow() allows, credited under it, with no
    // slot beside the header - in both halves.
    {
      const numbers = db.prepare(LEADER_SEASON).get() ?? null
      const nowRow = db.prepare(SEASON_NOW).get() ?? null
      const run = nowRow ? nowRow.run >= nowRow.rounds : false
      const opener = run ? (db.prepare(OPENER).get() ?? null) : null
      const car = run ? (db.prepare(CHAMPION_CAR).get() ?? null) : null
      const shown = homeBandNow()
      const readTwo = (root) => {
        const flat = (node) => (node?.textContent ?? '').replace(/\s+/g, ' ').trim()
        const more = document.querySelector(`${root} .season-plate-more`)
        const band = document.querySelector(`${root} .season-plate > .champion-band`)
        return {
          heading: flat(more?.querySelector(':scope > .eyebrow')),
          labels: [...(more?.querySelectorAll(':scope dl.stats dt') ?? [])].map(flat),
          opener: flat(more?.querySelector('.round-panel > h3')),
          countdown: flat(more?.querySelector('.round-panel .countdown')),
          band: Boolean(band),
          name: flat(band?.querySelector('.champion-band-text .season-plate-name')),
          credit: flat(band?.querySelector('figure.photo figcaption')),
          slot: Boolean(document.querySelector(`${root} .page > .slot`)),
        }
      }
      const twoContext = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
      const twoStill = await twoContext.newPage()
      await twoStill.goto(`${BASE}/`, { waitUntil: 'load' })
      await page.setViewportSize({ width: 1440, height: 900 })
      for (const [half, tab, root] of [['the app', page, '#root main'], ['the static page', twoStill, '#prerendered main']]) {
        const got = await tab.evaluate(readTwo, root)
        if (plate && numbers?.races) {
          is(got.heading, leaderHeading(plate.name, nowRow), `/, ${half}: the strip under the champion says whose season it is`)
          truthy(
            leaderStrip(numbers).every((tile) => got.labels.includes(tile.label)),
            `/, ${half}: and holds the leader's wins, poles, podiums and fastest laps (${got.labels.join(', ')})`,
          )
        }
        if (opener) {
          is(got.opener, `${opener.year} ${opener.name_used}`, `/, ${half}: with every round run, the next panel names the next season's first race`)
          // The app counts at the reader's date; the static page, which only
          // knows its build's, states no number that would go stale.
          if (half === 'the app') {
            const days = daysUntil(opener.date_iso, await page.evaluate(() => {
              const d = new Date()
              return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
            }))
            is(got.countdown, days ? `${days} ${countdownWords(days, opener.year)}` : '', `/, ${half}: and counts the days to it from the reader's date`)
          } else is(got.countdown, '', `/, ${half}: and states no count of days, which would be the build's`)
        }
        is(got.band, shown, `/, ${half}: the champion's band stands only with no round left and a photograph that may be shown`)
        if (shown) {
          is(got.name, plate.name, `/, ${half}: with the champion's name over it`)
          truthy(got.credit.includes(attribution(car)) && got.credit.includes((car.licence ?? '').trim()), `/, ${half}: credited under it (${got.credit})`)
          is(got.slot, false, `/, ${half}: and no slot beside the header: the photograph is the page's picture`)
        }
      }
      await twoContext.close()
    }

    // VD-93: one index, and no second grid of doors - the onward band that
    // stood under it - in either half.
    is(await page.$$eval('#root main .board.index', (nodes) => nodes.length), 1, "the app's home has one index")
    is(await page.$$eval('#root main nav.onward', (nodes) => nodes.length), 0, "the app's home has no onward band beside it")
    const servedHome = (await (await fetch(`${BASE}/`)).text()).split('<div id="prerendered">')[1] ?? ''
    truthy(servedHome.length > 0, 'the static home page is served')
    is((servedHome.match(/<div class="board index">/g) ?? []).length, 1, 'the static home page has one index')
    truthy(!servedHome.includes('<nav class="onward"'), 'the static home page has no onward band beside it')

    // AF-135: each half draws the season cycle's state at its own clock -
    // the static page at the build's day, the app at the reader's - read
    // here from the database by the same function, and on the page by what
    // only that state draws: the podium, and the weekend's panel.
    {
      const steps = lastPodium(db.prepare(PODIUM).all())
      const readCycle = (root) => ({
        podium: document.querySelectorAll(`${root} .round-panel ol.race-slabs > li`).length,
        weekend: [...document.querySelectorAll(`${root} .round-panel > .eyebrow`)].some((n) => n.textContent === 'This weekend'),
        sessions: document.querySelectorAll(`${root} .round-panel ol.weekend-sessions > li`).length,
        stops: [...document.querySelectorAll(`${root} .round-panel figure.lap circle.lap-stop`)].map((c) => c.getAttribute('data-state')),
      })
      const quiet = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1280, height: 900 } })
      const still = await quiet.newPage()
      await still.goto(`${BASE}/`, { waitUntil: 'load' })
      const appClock = await page.evaluate(() => Date.now())
      for (const [half, tab, root, clock] of [
        ['the app', page, '#root main', appClock],
        ['the static page', still, '#prerendered main', STATIC_NOW],
      ]) {
        const { state } = homeCycleAt(clock)
        const got = await tab.evaluate(readCycle, root)
        is(got.podium, steps ? 3 : 0, `/, ${half}: the last race's podium stands in every state (VD-109), and the state is ${state}`)
        is(got.weekend, state === CYCLE.weekend, `/, ${half}: the panel reads "${THIS_WEEKEND}" only in the weekend state`)
        if (state === CYCLE.weekend) {
          is(got.sessions, db.prepare(HOME_SESSIONS).all().length, `/, ${half}: and lists every session of the weekend`)
        }
        // AF-156: the lap is drawn in the weekend state alone, a stop for
        // each session, in the state lib/lap.js gives it at this clock.
        const lap = state === CYCLE.weekend ? lapLayout(db.prepare(HOME_NEXT).get()?.outline ?? null, db.prepare(HOME_SESSIONS).all(), clock) : null
        is(got.stops.join(' '), lap ? lap.stops.map((s) => s.state).join(' ') : '', `/, ${half}: the weekend's lap has a stop per session, in its state at the half's clock, and none outside the weekend`)
      }
      await quiet.close()
    }

    // AF-156: the weekend as a lap, in the app on fixed clocks inside the
    // next round's weekend - an hour after its second session starts, and
    // once every one has - since the build's day is rarely in one. The
    // static page draws the same layout at the build's day, held above
    // when that day is a weekend, and by units.mjs on fixed clocks.
    {
      const next = db.prepare(HOME_NEXT).get()
      const sessions = db.prepare(HOME_SESSIONS).all()
      if (next && sessions.length >= 3) {
        const second = Date.parse(sessions[1].start_utc)
        for (const [when, clock, motion, width] of [
          ['an hour after the second session starts', second + 3600000, 'reduce', 320],
          ['once every session has started', Date.parse(sessions.at(-1).start_utc) + 60000, 'no-preference', 400],
        ]) {
          const lap = lapLayout(next.outline ?? null, sessions, clock)
          const fixed = await browser.newContext({ viewport: { width, height: 900 }, locale: 'en-US', reducedMotion: motion })
          await fixed.clock.setFixedTime(clock)
          const tab = await fixed.newPage()
          await tab.goto(`${BASE}/`, { waitUntil: 'domcontentloaded' })
          await tab.waitForSelector('#root main .board.index', { timeout: 60000 })
          const got = await tab.evaluate(() => {
            const figure = document.querySelector('#root main figure.lap')
            const panel = figure?.closest('.round-panel')
            const pulse = figure?.querySelector('.lap-pulse')
            return {
              stops: [...(figure?.querySelectorAll('circle.lap-stop') ?? [])].map((c) => `${c.getAttribute('data-state')}@${c.getAttribute('cx')},${c.getAttribute('cy')}`),
              run: figure?.querySelector('path.lap-run')?.getAttribute('d') ?? null,
              pulses: figure?.querySelectorAll('.lap-pulse').length ?? 0,
              animation: pulse ? getComputedStyle(pulse).animationName : null,
              next: figure?.querySelector('.lap-next b')?.textContent ?? null,
              until: figure?.querySelector('.lap-until')?.textContent ?? null,
              credit: figure?.querySelector('figcaption')?.textContent ?? '',
              marks: [...document.querySelectorAll('#root main ol.weekend-sessions > li')].map((li) => li.getAttribute('data-state')),
              // The words stand under the drawing, clear of every stop and
              // ring, and inside the figure, each line unclipped.
              clear: (() => {
                const words = figure?.querySelector('.lap-next')
                const svg = figure?.querySelector('svg')
                if (!words || !svg || !panel) return 'no words or no drawing'
                const w = words.getBoundingClientRect()
                const hits = [...figure.querySelectorAll('circle')].filter((c) => {
                  const r = c.getBoundingClientRect()
                  return r.right > w.left && r.left < w.right && r.bottom > w.top && r.top < w.bottom
                })
                const f = figure.getBoundingClientRect()
                const clipped = [...words.children].filter((line) => line.scrollWidth > line.clientWidth + 0.5 || line.getBoundingClientRect().right > f.right + 0.5)
                if (svg.getBoundingClientRect().bottom > w.top + 0.5) return 'the words overlap the drawing'
                if (hits.length) return `${hits.length} stop(s) under the words`
                if (clipped.length) return `${clipped.length} line(s) clipped`
                if (f.right > panel.getBoundingClientRect().right + 0.5) return 'the figure leaves its panel'
                return ''
              })(),
            }
          })
          await fixed.close()
          is(got.stops.join(' '), lap.stops.map((s) => `${s.state}@${s.x},${s.y}`).join(' '), `/, ${when}: the lap's stops stand where and as lib/lap.js lays them`)
          truthy(got.run === lap.run, `/, ${when}: the track is drawn in to the last session started, as lib/lap.js draws it`)
          is(got.marks.join(' '), lap.stops.map((s) => s.state).join(' '), `/, ${when}: the list beside it marks each session as the lap does`)
          is(got.pulses, lap.next ? 1 : 0, `/, ${when}: one ring for the next session, and none once every one has started`)
          if (lap.next) {
            is(got.animation, motion === 'reduce' ? 'none' : 'lap-pulse', `/, ${when}: the ring stands still under prefers-reduced-motion`)
            is(got.next, lap.next.name, `/, ${when}: the next session is named under the drawing`)
            is(got.until, until(lap.next.start_utc, clock), `/, ${when}: with how long until it`)
          }
          truthy(lap.strip || got.credit.includes('drawn by Jules Roy'), `/, ${when}: the outline is credited`)
          is(got.clear, '', `/, ${when}: the words stand under the drawing at ${width} px, clear of the stops, unclipped, inside the panel`)
        }
      } else {
        pass('/: the next round has fewer than three sessions, so the lap is held by units.mjs alone')
      }
    }

    // AF-143: the forecast, the app's alone. The static page carries none,
    // and the app shows one only where Open-Meteo answers: here, from
    // forecastAnswer(), on fixed clocks inside the next round's weekend and
    // two days before it, and nothing at all where the fetch is refused.
    {
      const FORECAST_MARKUP = /class="(?:weekend-forecast|forecast-days|forecast-credit)"/
      truthy(!FORECAST_MARKUP.test(servedHome), 'the static home page carries no forecast')
      const next = db.prepare(HOME_NEXT).get()
      const sessions = db.prepare(HOME_SESSIONS).all()
      const point = db.prepare(FORECAST_POINT).get() ?? null
      // Made-up figures for whatever days are asked for, varied hour by hour
      // and day by day, so a figure put against the wrong session or day
      // reads differently from the right one.
      const forecastAnswer = (url) => {
        const q = new URL(url).searchParams
        const days = []
        for (let t = Date.parse(`${q.get('start_date')}T00:00Z`); t <= Date.parse(`${q.get('end_date')}T00:00Z`); t += 86400000) {
          days.push(new Date(t).toISOString().slice(0, 10))
        }
        if (q.get('hourly')) {
          const time = days.flatMap((d) => Array.from({ length: 24 }, (_, h) => `${d}T${String(h).padStart(2, '0')}:00`))
          return {
            hourly: {
              time,
              weather_code: time.map((_, i) => [0, 3, 61, 45][i % 4]),
              temperature_2m: time.map((_, i) => 10 + (i % 17)),
              precipitation_probability: time.map((_, i) => (i * 7) % 100),
            },
          }
        }
        return {
          daily: {
            time: days,
            weather_code: days.map((_, i) => [1, 3, 80][i % 3]),
            temperature_2m_max: days.map((_, i) => 20 + i),
            precipitation_probability_max: days.map((_, i) => 10 * (i + 1)),
          },
        }
      }
      const readForecastOn = () => ({
        sessions: [...document.querySelectorAll('#root main ol.weekend-sessions > li')].map((li) => li.querySelector('.weekend-forecast')?.textContent ?? null),
        days: [...document.querySelectorAll('#root main ul.forecast-days > li')].map((li) => li.lastElementChild?.textContent ?? null),
        credit: [...document.querySelectorAll('#root main .forecast-credit')].map((p) => ({
          text: p.textContent,
          links: [...p.querySelectorAll('a')].map((a) => a.getAttribute('href')),
        })),
        // Each line inside its panel at this width.
        spills: [...document.querySelectorAll('#root main .weekend-forecast, #root main ul.forecast-days > li, #root main .forecast-credit')].filter(
          (node) => node.getBoundingClientRect().right > (node.closest('.round-panel')?.getBoundingClientRect().right ?? Infinity) + 0.5,
        ).length,
      })
      const plans = next && point && sessions.length >= 2
        ? [
            ['a minute after the first session starts', Date.parse(sessions[0].start_utc) + 60000, 320, 'answer'],
            ['two days before the weekend', Date.parse(`${next.date_from ?? next.date_iso}T00:00Z`) - 2 * 86400000, 400, 'answer'],
            ['a minute after the first session starts, with the fetch refused', Date.parse(sessions[0].start_utc) + 60000, 1280, 'refuse'],
          ]
        : []
      if (plans.length === 0) pass('/: the next round has no point to ask a forecast for, or under two sessions, so the forecast is held by units.mjs alone')
      for (const [when, clock, width, answer] of plans) {
        const request = forecastRequest({ cycle: homeCycleAt(clock).state, next, sessions, point }, clock)
        if (!request) {
          pass(`/, ${when}: nothing is asked for at this clock`)
          continue
        }
        const fixed = await browser.newContext({ viewport: { width, height: 900 }, locale: 'en-GB' })
        await fixed.clock.setFixedTime(clock)
        const asked = []
        let routed
        const reached = new Promise((resolve) => {
          routed = resolve
        })
        await fixed.route(`${FORECAST_ORIGIN}/**`, async (route) => {
          asked.push(route.request().url())
          if (answer === 'refuse') await route.abort()
          else await route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(forecastAnswer(route.request().url())) })
          routed()
        })
        const tab = await fixed.newPage()
        await tab.goto(`${BASE}/`, { waitUntil: 'domcontentloaded' })
        await tab.waitForSelector('#root main .board.index', { timeout: 60000 })
        await Promise.race([reached, new Promise((resolve) => setTimeout(resolve, 15000))])
        if (answer === 'answer') await tab.waitForSelector('#root main .forecast-credit', { timeout: 15000 }).catch(() => null)
        else await tab.waitForTimeout(500)
        const got = await tab.evaluate(readForecastOn)
        await fixed.close()
        is(asked.join(' '), request.url, `/, ${when}: the app asks Open-Meteo once, for what forecastRequest() names`)
        if (answer === 'refuse') {
          is(JSON.stringify(got), JSON.stringify({ sessions: sessions.map(() => null), days: [], credit: [], spills: 0 }), `/, ${when}: a refused fetch shows nothing, not even the credit`)
          continue
        }
        const rows = readForecast(forecastAnswer(request.url), request)
        const expected =
          request.kind === 'sessions'
            ? { sessions: sessionForecasts(rows, sessions, request.zone, clock).map((f) => f?.text ?? null), days: [] }
            : { sessions: [], days: outlookDays(rows, request.days).map((line) => line.text) }
        truthy([...expected.sessions, ...expected.days].some(Boolean), `/, ${when}: the made-up answer gives something to show`)
        is(JSON.stringify({ sessions: got.sessions, days: got.days }), JSON.stringify(expected), `/, ${when}: each figure stands against its own session or day`)
        is(got.credit.length, 1, `/, ${when}: the credit stands once, beside the figures`)
        truthy(
          got.credit[0]?.text.startsWith('Forecast · Open-Meteo (CC BY 4.0) · updated ') &&
            got.credit[0].links.join(' ') === `${WEATHER_CREDIT.href} ${FORECAST_LICENCE.href}`,
          `/, ${when}: and names Open-Meteo and the licence, each linked, and when it came — ${got.credit[0]?.text}`,
        )
        is(got.spills, 0, `/, ${when}: every line stays inside its panel at ${width} px`)
      }
    }
  })

  // --------------------------------------------------------------- seasons

  await section('/seasons', async () => {
    await go('/seasons', 'Seasons')
    is((await tableRows())[0], count('SELECT COUNT(*) FROM seasons'), 'every season is listed')
    // VD-54: a title-race line in every season that has a running table, and
    // none in the one nobody has raced.
    is(
      await page.$$eval('#root main td.spark svg.spark', (nodes) => nodes.length),
      count(`SELECT COUNT(DISTINCT year) FROM standings WHERE basis = 'running'`),
      'a title-race line for every season with a running table (VD-54)',
    )

  })

  // One row per driver. The rows 2026's table is read from hold two sources'
  // descriptions of it; the page reads v_standings_final, which folds them, and the
  // count here is the view's own, so the assertion and the page cannot drift.
  await section('/seasons/2026  (one row per driver in the final table)', async () => {
    await go('/seasons/2026', '2026')
    const finalRows = await page.$$eval('#root main table', (tables) => {
      const t = tables.find((el) => el.closest('section')?.querySelector('h2')?.textContent.toLowerCase().includes("drivers' standings"))
      return t ? t.querySelectorAll('tbody tr').length : -1
    })
    is(
      finalRows,
      count(`SELECT COUNT(*) FROM v_standings_final WHERE year = 2026 AND table_type = 'drivers'`),
      "the 2026 drivers' table is one row per driver",
    )
    // And the row that survived is the current one: the leader's points on the
    // page equal the LARGER of the two sources' totals after each one's latest
    // round, straight from the table rather than the view, so a view that kept
    // the stale row fails here even though the count above would still be
    // right.
    const leader = one(`SELECT driver_id FROM v_standings_final
                       WHERE year = 2026 AND table_type = 'drivers' ORDER BY position LIMIT 1`)
    const leaderPoints = await page.$$eval('#root main table', (tables) => {
      const t = tables.find((el) => el.closest('section')?.querySelector('h2')?.textContent.toLowerCase().includes("drivers' standings"))
      const cells = [...(t?.querySelector('tbody tr')?.querySelectorAll('td') ?? [])].map((c) => c.textContent.trim())
      return cells
    })
    const leaderExpected = String(one(`SELECT MAX(points) FROM standings
                                WHERE year = 2026 AND table_type = 'drivers' AND driver_id = ?
                                  AND after_round = (SELECT MAX(x.after_round) FROM standings x
                                                      WHERE x.year = standings.year AND x.source = standings.source)`, leader))
    truthy(
      leaderPoints.some((c) => c.replace(/,/g, '') === leaderExpected || c.replace(/,/g, '') === leaderExpected.replace(/\.0$/, '')),
      `the leader's points are the current source's — ${leaderExpected}`,
    )

    /*
     * The reigning champion has a championship position. The 2025-26 rows are
     * hand-maintained from formula1.com and carry `position` with no
     * `position_text`; the tables rendered position_text alone, so every 2025
     * driver and constructor read as an em dash - under a footer saying the dash
     * means "excluded". The app was wrong and the static page was right, which
     * is the one direction PD-02 had never been seen in. Read the expectation
     * from the database, as everything here does.
     */
    // A constructor with an open disagreement shows it, in the app as the
    // static page does. The subject join is by name, resolved from the id in
    // SQL; a reworded query that stopped matching would return null silently,
    // and this is what would say so.
    const disputed = one(`SELECT c.id FROM constructors c JOIN discrepancies d ON d.subject = c.name
                         WHERE d.status = 'open' LIMIT 1`)
    if (disputed) {
      note(`\n/constructors/${disputed}  (an open disagreement is shown)`)
      await go(`/constructors/${disputed}`)
      truthy(
        (await page.$$('#root main aside.disagreement')).length > 0,
        'the constructor page shows its open disagreement',
      )
      // SD-04: an OPEN disagreement is the one place a reader most likely
      // knows something, so the aside itself asks - in both renderers, and
      // only when the row is open.
      atLeast(
        await page.$$eval('#root main aside.disagreement a[href*="/issues/new"]', (n) => n.length),
        1,
        'and asks the reader to settle it',
      )
      const staticDispute = await (await fetch(`${BASE}/constructors/${disputed}`)).text()
      const aside = staticDispute.slice(staticDispute.indexOf('<aside class="disagreement"'))
      truthy(
        aside.slice(0, aside.indexOf('</aside>')).includes('/issues/new'),
        'and the prerendered aside asks too',
      )
    }

  })

  /*
   * Who is in the cars (PD-38). The database has held `season_entries` and
   * `v_current_grid` all along and no page read either, so a reader could not
   * find out who drives car 12; the expectation is read from the entry list
   * itself, as everything here is.
   */
  await section('/seasons/2026  (who is in the cars)', async () => {
    const year = inProgress()
    await go(`/seasons/${year}`, String(year))
    const grid = await page.evaluate(() => {
      const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.startsWith('On the grid'))
      const table = h2?.closest('section')?.querySelector('table')
      return [...(table?.querySelectorAll('tbody tr') ?? [])].map((tr) =>
        [...tr.children].map((c) => c.textContent.replace(/\s+/g, ' ').trim()),
      )
    })
    is(
      grid.length,
      count('SELECT COUNT(*) FROM season_entries WHERE year = ?', year),
      `the grid is one row per entry declared for ${year}`,
    )
    // The cell is the site's em dash where the database has nothing, so the
    // expectation is read through the same rule: a NULL that lands on this
    // seat is the page being right, not the suite catching it out.
    const shown = (value) => (value === null || value === undefined || value === '' ? '\u2014' : String(value))
    const seat = db
      .prepare(`SELECT e.car_number, d.full_name AS driver, d.abbreviation, k.name AS team, e.car, e.power_unit
                  FROM season_entries e
                  LEFT JOIN drivers d      ON d.id = e.driver_id
                  LEFT JOIN constructors k ON k.id = e.constructor_id
                 WHERE e.year = ? AND e.role = 'race' AND e.car_number IS NOT NULL
                 ORDER BY e.car_number LIMIT 1`)
      .get(year)
    truthy(
      grid.some(
        (r) =>
          r[0] === String(seat.car_number) &&
          r[1] === shown(seat.driver) &&
          r[2] === shown(seat.abbreviation) &&
          r[3] === shown(seat.team) &&
          r[4] === shown(seat.car) &&
          r[5] === shown(seat.power_unit),
      ),
      `car ${seat.car_number} is ${seat.driver} (${seat.abbreviation}), ${seat.team} ${seat.car}, ${seat.power_unit}`,
    )
    // A reserve is a row and says so, which is the difference between the
    // entry list and a count of who has started.
    const reserve = one("SELECT COUNT(*) FROM season_entries WHERE year = ? AND role <> 'race'", year)
    if (reserve) {
      const role = one("SELECT role FROM season_entries WHERE year = ? AND role <> 'race' LIMIT 1", year)
      truthy(
        grid.some((r) => r[1].endsWith(role)),
        `a seat that is not a race seat carries the word “${role}”`,
      )
    } else pass('no reserve is declared this season, so there is no role to mark')
    const html = await (await fetch(`${BASE}/seasons/${year}`)).text()
    truthy(
      html.includes('On the grid') && html.includes(seat.driver) && html.includes(String(seat.car)),
      'the static season page carries the grid too',
    )

    // A season before the declared one holds F1DB's entry lists (PM-10),
    // which are not this table: no number, car or role. Its page has no
    // section, in either renderer, rather than one with those columns empty.
    const past = one('SELECT MAX(year) FROM season_entries WHERE year < ?', year)
    truthy(past, 'a season before this one has an entry list to leave out')
    await go(`/seasons/${past}`, String(past))
    const pastHeads = await page.$$eval('#root main h2', (hs) => hs.map((h) => h.textContent))
    truthy(!pastHeads.some((h) => h.startsWith('On the grid')), `/seasons/${past} has no grid section`)
    const pastHtml = await (await fetch(`${BASE}/seasons/${past}`)).text()
    truthy(!pastHtml.includes('<h2>On the grid'), `the static /seasons/${past} has none either`)

  })

  // The app's SQL page carries the download paragraph the static one does,
  // with both files named: the two renderers used to disagree about whether
  // the file could be had at all.
  await section('/data/sql  (the download paragraph, in the app)', async () => {
    await go('/data/sql', 'SQL console')
    const sqlPage = await page.content()
    truthy(
      sqlPage.includes('f1-geometry.db') && sqlPage.includes('sqlite_master'),
      'the app names both files and says the file documents itself',
    )

    // DA-21. The panel says what a row of the table is, and shows above the
    // DDL the description data_dictionary has for it. qualifying has both and `laps`,
    // empty by design, has them beside its pill.
    await page.waitForSelector('#root main .schema-list details')
    for (const table of ['qualifying', 'laps']) {
      const [grain, key, words] = one(
        `SELECT grain || '|' || grain_key || '|' || substr(description, 1, instr(description, char(10)) - 1)
           FROM data_dictionary WHERE tbl = '${table}' AND position = 0`,
      ).split('|')
      const entry = page.locator('#root main .schema-list details').filter({
        has: page.locator('summary code', { hasText: new RegExp(`^${table}$`) }),
      })
      await entry.locator('summary').click()
      const said = (await entry.locator('.grain').textContent()).toLowerCase()
      truthy(said === `${grain}. key: ${key}.`.toLowerCase(), `/data/sql: ${table} says what one row of it is — "${said}"`)
      const ddl = await entry.locator('.ddl pre').textContent()
      truthy(
        ddl.startsWith(`-- ${words}\n`) && ddl.includes(`\nCREATE TABLE ${table} (`),
        `/data/sql: and ${table}'s DDL has the schema's comment above it`,
      )
    }
  })

  await section('/seasons/2025  (the champion is P1, not an em dash)', async () => {
    await go('/seasons/2025', '2025')
    const championPos = await page.evaluate(() => {
      const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.startsWith('Final drivers'))
      const block = h2?.closest('section') ?? h2?.parentElement
      return block?.querySelector('tbody tr td')?.textContent.trim() ?? null
    })
    is(
      championPos,
      String(one(`SELECT position FROM standings WHERE year = 2025 AND table_type = 'drivers'
                  AND basis = 'final' ORDER BY points DESC LIMIT 1`)),
      "the 2025 champion's position is rendered",
    )

    /*
     * A season with no classified finish has zero wins, not an unestablished
     * number of them. SUM over such a season is NULL in SQLite, which rendered
     * as the em dash on 591 driver-seasons whose strip said WINS 0 forty pixels
     * above. Gabbiani (1981, Osella, never classified) is the representative.
     */
  })

  await section('/drivers/beppe-gabbiani  (a winless season reads 0, not an em dash)', async () => {
    await go('/drivers/beppe-gabbiani', 'Beppe Gabbiani')
    truthy(
      await page.waitForSelector('a.pill[href$="/data/quality"]', { timeout: 20000 }).catch(() => null),
      'the confidence pill is a link to the quality ladder',
    )
    const dashedWins = await page.evaluate(() => {
      const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.startsWith('Season by season'))
      const table = (h2?.closest('section') ?? h2?.parentElement)?.querySelector('table')
      // The column heads: the head's last row, under the groups' (VD-106).
      const heads = [...table.querySelectorAll('thead tr:last-child th')].map((th) => th.textContent.trim())
      const col = heads.indexOf('Wins')
      return [...table.querySelectorAll('tbody tr')].filter((tr) => tr.children[col]?.textContent.trim() === '—').length
    })
    is(dashedWins, 0, 'no season dashes a wins figure the page knows is zero')

    // VD-28: and the same zero does not LEAD the strip. Gabbiani's page is
    // one of the 625 that show four of them; setting the win he never had at
    // twice the size of the seventeen entries he did would point the emphasis
    // at an absence. With nothing to lead, the strip keeps one rank.
    const winless = await statStrip()
    is(winless.lead.length, 0, 'a winless strip leads with nothing')
    // The size, not just its uniformity: a regression that ranked a strip
    // with no lead and shrank every figure to the secondary 16px would
    // satisfy "they all match" while losing the rank this page should keep.
    is(
      [...new Set(winless.rest.map((t) => t.size))].join('/'),
      '25',
      'and so keeps the single display rank it always had',
    )

    // PD-15: and it no longer shows the four zeros at all. Gabbiani entered
    // 17 races, started 3 of them and retired from all 3 - which is the page
    // the strip now leads with, in place of WINS 0 PODIUMS 0 POLES 0 FL 0.
    // The figures are asserted, not just the labels: a strip that dropped the
    // four and put an em dash in every substitute would pass a label test.
    const tiles = await page.$eval('#root main .stats', (dl) =>
      Object.fromEntries(
        [...dl.querySelectorAll(':scope > div')].map((el) => [
          el.querySelector('dt').textContent.trim(),
          // <small> is the note; the figure is what precedes it.
          [...el.querySelector('dd').childNodes]
            .filter((n) => n.nodeName !== 'SMALL')
            .map((n) => n.textContent)
            .join('')
            .trim(),
        ]),
      ),
    )
    is(
      ['Wins', 'Podiums', 'Poles', 'Fastest laps'].filter((label) => label in tiles).join(', '),
      '',
      'a strip with nothing to report drops the four results figures rather than zeroing them',
    )
    is(tiles.Entries, '17', 'the entries stay')
    is(tiles.Starts, '3', 'and the starts say how few of them were races')
    is(tiles['Best grid'], 'P20', 'the best grid slot on record')
    is(tiles.Laps, '79', 'the laps he did complete')
    is(tiles.Retirements, '3', 'every start retired')
    is(tiles.Constructors, '2', 'two constructors')

    // ENTRIES_NOTE under "On the record" used to say that telling a start
    // from an entry needs a reason "no source here supplies", which the tile
    // forty pixels above now contradicts. It states the rule instead.
    // The rule itself is behind the line's disclosure (AF-98).
    const note = (await text('#root main .source-note:has(+ .explain)')) ?? ''
    const rule = (await text('#root main .source-note + .explain')) ?? ''
    truthy(!`${note} ${rule}`.includes('no source here supplies'), 'the note no longer denies the Starts tile above it')
    truthy(note.includes('Starts leaves out') && rule.includes('did not qualify'), 'and says what the site counts as a start')

    // A PIT-LANE START IS NOT A MISSING GRID, checked through the real query
    // rather than a fixture, because the fixtures cannot reach the SQL. All
    // 97 of Marcus Ericsson's entries are starts and five of them began in
    // the pit lane, which carries no grid NUMBER but says exactly where the
    // car started in grid_text ('PL', 237 entries site-wide). Counting those
    // as gaps put "5 starts with no grid recorded" on his page and on 39
    // others, under a note two paragraphs below saying a pit-lane start
    // counts. schema.sql: "NULLing those would say we do not know where they
    // started, which is the opposite of the truth."
    await go('/drivers/marcus-ericsson', 'Marcus Ericsson')
    const pit = await page.$eval('#root main .stats', (dl) =>
      Object.fromEntries(
        [...dl.querySelectorAll(':scope > div')].map((el) => [
          el.querySelector('dt').textContent.trim(),
          el.querySelector('dd small')?.textContent.trim() ?? null,
        ]),
      ),
    )
    is(pit['Best grid'], null, 'a pit-lane start is not a grid slot nobody recorded')
    truthy(!('Starts' in pit), 'and all 97 entries were starts, so no Starts tile')

    await go('/drivers/beppe-gabbiani', 'Beppe Gabbiani')

    // The dropped zero is still ON THE PAGE, which is the condition on
    // dropping it from the strip: "Season by season" carries a Wins column
    // and every row of it reads 0 (the dashedWins check above), and "On the
    // record" states Wins derived and published.
    truthy(
      ((await text('#root main')) ?? '').includes('0 derived'),
      'and the zero it dropped is still stated under On the record',
    )

    /*
     * A declared oddity reaches the reader. The 2026 calendar says "Bahrain
     * (hosted at Sepang, Malaysia)" and the page showed a Bahrain Grand Prix at a
     * Malaysian circuit with no note, because that field was the one nothing
     * read. It is the race's note now, and the lede carries it after the
     * sentence saying who won (SD-39).
     */
  })

  await section('/races/2026/16  (the Sepang note reaches the page)', async () => {
    await go('/races/2026/16', 'Bahrain Grand Prix')
    // SD-39: the lede says who won and then carries the note, in both
    // halves; the note used to replace the sentence, so the newest round was
    // the one race page that never named its winner.
    const written = one('SELECT note FROM races WHERE year = 2026 AND round = 16')
    const winner = one(
      `SELECT (SELECT d.full_name FROM race_entries e JOIN races r ON r.id = e.race_id LEFT JOIN drivers d ON d.id = e.driver_id
        WHERE r.year = 2026 AND r.round = 16 AND e.finish_position = 1)`,
    )
    const appLede = (await text('#root main .lede')) ?? ''
    truthy(appLede.endsWith(written), `the calendar\'s explanation is in the lede — "${appLede}"`)
    truthy(Boolean(winner) && appLede.startsWith(`${winner} won`), `after the sentence saying who won (${winner})`)
    const staticRaceHtml = await (await fetch(`${BASE}/races/2026/16`)).text()
    const staticLede = unescaped(staticRaceHtml.match(/<h1>[^<]*<\/h1>\s*<p class="lede">([^<]*)<\/p>/)?.[1] ?? '')
    is(staticLede, appLede, 'the static page opens on the same lede')
    // And says it once. The note was a bare paragraph below the timetable in
    // the static half; a second copy would be the same words twice on one
    // page. The body only, so the meta description, which is the lede's own
    // words on purpose, is not counted.
    const staticBody = unescaped(staticRaceHtml.split('<div id="prerendered">')[1] ?? '')
    is(staticBody.split(written).length - 1, 1, 'and prints the note once, in the lede and not again below')
    // AF-03: the race page draws the F1DB layout the round runs, named in
    // the drawing's accessible name, and the static page carries the same.
    const layout = one('SELECT f1db_layout_id FROM races WHERE year = 2026 AND round = 16')
    if (layout) {
      await page.waitForSelector('#root main svg.outline[role="img"]', { timeout: 20000 })
      truthy(
        (await page.$eval('#root main svg.outline[role="img"]', (n) => n.getAttribute('aria-label'))).includes(layout),
        `the race page draws F1DB layout ${layout}`,
      )
      const staticRace = await (await fetch(`${BASE}/races/2026/16`)).text()
      truthy(staticRace.includes(`F1DB layout ${layout}`) && staticRace.includes('Jules Roy'), 'the static race page draws and credits it')
      // CD-62: the caption is in words, with F1DB's figures and whose they
      // are, and nothing about a trace the page does not draw.
      const [km, turns] = [one(`SELECT length_km FROM circuit_outlines WHERE f1db_layout_id = '${layout}'`), one(`SELECT turns FROM circuit_outlines WHERE f1db_layout_id = '${layout}'`)]
      const written = `The layout this race ran · ${km} km, ${turns} turnsOutline and figures: F1DB (CC BY 4.0), drawn by Jules Roy`
      is(await page.$eval('#root main .page > .slot figcaption', (n) => n.textContent), written, 'the caption says what the drawing is, in words')
      truthy(staticRace.includes(`<figcaption>${written.replace('turnsOutline', 'turns<br><span class="faint">Outline')}</span></figcaption>`), 'and the static page carries the same caption')
    }

  })

  // AF-03: the season's calendar as a strip of outlines, one per round, in
  // the state the database gives it - run, next, to come - with exactly one
  // round marked next while any is still to run, in the app and the static
  // page alike.
  await section('/seasons/2026  (the calendar as outlines)', async () => {
    const year = inProgress()
    const rounds = count('SELECT COUNT(*) FROM races WHERE year = ?', year)
    const toRun = count("SELECT COUNT(*) FROM races WHERE year = ? AND status != 'completed'", year)
    await go(`/seasons/${year}`, String(year))
    await page.waitForSelector('#root main .outline-strip li', { timeout: 20000 })
    is(await page.$$eval('#root main .outline-strip li', (n) => n.length), rounds, `one outline per round of ${year}`)
    is(
      await page.$$eval('#root main .outline-strip li[data-state="next"]', (n) => n.length),
      toRun > 0 ? 1 : 0,
      toRun > 0 ? 'exactly one round is marked next' : 'a finished season marks no round next',
    )
    is(
      await page.$$eval('#root main .outline-strip li[data-state="run"]', (n) => n.length),
      rounds - toRun,
      'every completed round is marked run',
    )
    const staticSeason = await (await fetch(`${BASE}/seasons/${year}`)).text()
    is((staticSeason.match(/<li data-state="/g) ?? []).length, rounds, 'the static page carries the same strip')
    is((staticSeason.match(/<li data-state="next"/g) ?? []).length, toRun > 0 ? 1 : 0, 'and marks the same round next')
  })

  /*
   * VD-104: the outline as a race's thumbnail on an onward card, a driver's
   * circuits won at as small multiples, and a concluded season's plate in
   * its champion's livery - each in the app and on the static page, each
   * counted off the database rather than off the page.
   */
  await section('/drivers/senna /seasons/<year> /races/<year>/1  (the outline as a thumbnail, the circuits won at, the season plate: VD-104)', async () => {
    // The circuits won at: one card per circuit, and one race link per win.
    const circuits = count("SELECT COUNT(DISTINCT r.circuit_id) FROM race_entries e JOIN races r ON r.id = e.race_id WHERE e.driver_id = 'senna' AND e.finish_position = 1")
    const wins = count("SELECT COUNT(*) FROM race_entries WHERE driver_id = 'senna' AND finish_position = 1")
    await go('/drivers/senna', 'Ayrton Senna')
    await page.waitForSelector('#root main .won-at li', { timeout: 20000 })
    is(await page.$$eval('#root main .won-at > li', (n) => n.length), circuits, `a card for each of the ${circuits} circuits Senna won at`)
    is(await page.$$eval('#root main .won-at a[href*="/races/"]', (n) => n.length), wins, `and a race link for each of his ${wins} wins`)
    truthy(
      await page.$$eval('#root main .won-at > li', (n) => n.every((li, i, all) => i === 0 || Number.parseInt(all[i - 1].querySelector('small').textContent, 10) >= Number.parseInt(li.querySelector('small').textContent, 10))),
      'most wins first',
    )
    const staticSenna = await (await fetch(`${BASE}/drivers/senna`)).text()
    const staticList = staticSenna.match(/<ol class="won-at"[\s\S]*?<\/ol>/)?.[0] ?? ''
    is((staticList.match(/<li>/g) ?? []).length, circuits, 'the static page draws the same cards')
    is((staticList.match(/href="[^"]*\/races\//g) ?? []).length, wins, 'and the same race links')
    truthy(staticSenna.includes('Jules Roy') && (await page.$eval('#root main .won-at + p', (p) => p.textContent.includes('Jules Roy'))), 'both credit the drawings')
    const winless = one(
      `SELECT d.id FROM drivers d WHERE EXISTS (SELECT 1 FROM race_entries e WHERE e.driver_id = d.id)
         AND NOT EXISTS (SELECT 1 FROM race_entries e WHERE e.driver_id = d.id AND e.finish_position = 1) ORDER BY d.id LIMIT 1`,
    )
    const staticWinless = await (await fetch(`${BASE}/drivers/${winless}`)).text()
    truthy(!staticWinless.includes('class="won-at"'), `a driver who never won (${winless}) has no cards on the static page`)

    // The season plate: a concluded season's champion and margin, in place
    // of the two tiles that said them; none on the season being run.
    const year = one(
      `SELECT MAX(s.year) FROM seasons s WHERE s.drivers_champion IS NOT NULL AND s.margin IS NOT NULL
         AND NOT EXISTS (SELECT 1 FROM races r WHERE r.year = s.year AND r.status != 'completed')`,
    )
    const champion = db.prepare('SELECT drivers_champion AS id, margin FROM seasons WHERE year = ?').get(year)
    await go(`/seasons/${year}`, String(year))
    await page.waitForSelector('#root main .season-plate', { timeout: 20000 })
    is(
      await page.$eval('#root main .season-plate-name a', (a) => new URL(a.href).pathname),
      `/drivers/${champion.id}`,
      `the ${year} plate names the champion`,
    )
    is(await page.$eval('#root main .season-plate-margin', (n) => n.textContent), String(champion.margin), 'and sets the stored margin')
    const dts = await page.$$eval('#root main .stats dt', (n) => n.map((dt) => dt.textContent))
    truthy(!dts.includes("Drivers' champion") && !dts.includes('Margin'), `the strip leaves out what the plate says — ${dts.join(', ')}`)
    const staticYear = await (await fetch(`${BASE}/seasons/${year}`)).text()
    truthy(staticYear.includes(`<p class="season-plate-name"><a href="/drivers/${champion.id}">`), 'the static page draws the same plate')
    const appPlate = await page.$eval('#root main .season-plate', (n) => ({
      label: n.querySelector('.season-plate-label').textContent,
      figure: n.querySelector('.season-plate-figure').textContent,
    }))
    // The plate both renderers are given, from the same function: the app's
    // text is held to it, and the static markup to it written as prerender
    // escapes it.
    const plate = seasonPlate({ season: db.prepare(SEASON).get(year), year, running: false })
    const enc = (t) => String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;')
    is(appPlate.label, `${plate.label} · ${plate.team}`, 'with its label and team')
    is(appPlate.figure, `${plate.margin} ${plate.sentence}`, 'and its margin and sentence')
    truthy(staticYear.includes(`${enc(plate.label)} · <a href="/${plate.teamHref}">${enc(plate.team)}</a></p>`), 'the static plate carries the same label')
    truthy(
      staticYear.includes(`<span class="season-plate-margin">${enc(plate.margin)}</span> <span>${enc(plate.sentence)}</span>`),
      'and the same margin and sentence',
    )
    truthy(staticYear.includes('<dt>Rounds</dt>') && !staticYear.includes('<dt>Margin</dt>'), 'and the same strip, Rounds kept and Margin left out')
    const running = inProgress()
    if (one("SELECT COUNT(*) FROM races WHERE year = ? AND status != 'completed'", running) > 0) {
      truthy(!(await (await fetch(`${BASE}/seasons/${running}`)).text()).includes('class="season-plate'), `the season being run (${running}) has no plate`)
    }

    // An onward card that links a race carries its outline, credited once.
    const drawn = one(
      `SELECT COUNT(*) FROM races r JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id WHERE r.year = ? AND r.round = 2`,
      year,
    )
    await go(`/races/${year}/1`, null)
    await page.waitForSelector('#root main .onward', { timeout: 20000 })
    is(await page.$$eval('#root main .onward a.onward-race svg.outline', (n) => n.length), drawn ? 1 : 0, `the next race's card ${drawn ? 'carries' : 'has no'} its outline`)
    const staticRace = await (await fetch(`${BASE}/races/${year}/1`)).text()
    is((staticRace.match(/class="onward-race"><svg class="outline"/g) ?? []).length, drawn ? 1 : 0, 'and the static card the same')
    if (drawn) truthy(staticRace.includes('class="faint onward-note"') && staticRace.includes('Jules Roy'), 'credited under the band')
  })

  /*
   * VD-90: on a season being run, who can still win takes the lede position
   * (design system section 4), ahead of the season's own note, in both
   * renderers, and what it was worked out from follows under the tiles. The
   * answer is worked out here from the same queries and the same function the
   * two pages use, so a season the arithmetic declines (a round run and not
   * yet in the standings, say) is held to having no answer in its lede,
   * rather than failing the build.
   */
  await section('/drivers/norris /drivers/prost  (the team-mates face-off, both renderers: VD-122, VD-130)', async () => {
    const squash = (value) => value.replace(/\s+/g, ' ').trim()
    for (const [id, name, owned] of [['norris', 'Lando Norris', true], ['prost', 'Alain Prost', false]]) {
      const pairs = `FROM race_entries e JOIN race_entries o ON o.race_id = e.race_id AND o.constructor_id = e.constructor_id AND o.driver_id <> e.driver_id WHERE e.driver_id = '${id}'`
      const mates = count(`SELECT COUNT(DISTINCT o.driver_id) ${pairs}`)
      // The latest team-mate, read from the entries rather than the query
      // the page runs, and the qualifying the headline leads with.
      const latest = one(`SELECT o.driver_id ${pairs.replace('WHERE', 'JOIN races r ON r.id = e.race_id WHERE')} ORDER BY r.year DESC, r.round DESC, o.driver_id LIMIT 1`)
      const [qa, qb] = Object.values(
        db
          .prepare(
            `SELECT SUM(qa.position < qb.position), SUM(qa.position > qb.position)
               FROM race_entries e JOIN race_entries o ON o.race_id = e.race_id AND o.constructor_id = e.constructor_id AND o.driver_id = ?2
               JOIN qualifying qa ON qa.race_id = e.race_id AND qa.driver_id = e.driver_id
               JOIN qualifying qb ON qb.race_id = e.race_id AND qb.driver_id = o.driver_id
              WHERE e.driver_id = ?1`,
          )
          .get(id, latest),
      )
      await go(`/drivers/${id}`, name)
      await page.waitForSelector('#root main .face-off', { timeout: 20000 })
      const app = await page.$$eval('#root main .face-off', (nodes) => nodes.map((node) => node.textContent))
      const appHead = await page.$eval('#root main .face-headline', (node) => node.textContent)
      const appClass = await page.$eval('#root main .face-off', (node) => `${node.className} ${node.getAttribute('style') ?? ''}`)
      // The blocks a reader sees, and the disclosure's closed face (VD-130).
      const visible = () => page.$$eval('#root main .face-off', (nodes) => nodes.filter((node) => node.checkVisibility()).length)
      const appFold = await page.$eval('#root main', (main) => {
        const fold = main.querySelector('details.face-fold')
        return fold ? { open: fold.open, face: fold.querySelector('summary .fold-more')?.textContent ?? null, outside: main.querySelectorAll('.face-off:not(.face-fold .face-off)').length } : null
      })
      const html = (await (await fetch(`${BASE}/drivers/${id}`)).text()).split('<div id="prerendered">')[1] ?? ''
      // The text between the tags, as textOf() reads it below (no tag-stripping replace: CodeQL).
      const flat = (fragment) => squash(unescaped([...fragment.matchAll(/(?:^|>)([^<]*)/g)].map((t) => t[1]).join('')))
      const staticFace = html.match(/<details class="face-fold"><summary><span class="fold-more">([^<]*)<\/span>/)?.[1] ?? null
      // The disclosure's summary is not a block's words: cut before splitting.
      const staticBlocks = html
        .replace(/<summary>[\s\S]*?<\/summary>/g, '')
        .split('<div class="face-off')
        .slice(1)
        .map((chunk) => chunk.slice(0, chunk.indexOf('<p class="faint face-key">') >= 0 ? chunk.indexOf('<p class="faint face-key">') : undefined))
      const staticHead = flat(html.match(/<p class="face-headline">[\s\S]*?<\/p>/)?.[0] ?? '')
      is(app.length, mates, `${id}: a block for every one of ${mates} team-mates`)
      is(await visible(), Math.min(3, mates), `${id}: three of them shown until the reader asks`)
      if (mates > 3) {
        truthy(appFold && !appFold.open && appFold.outside === 3, `${id}: the rest behind one closed disclosure under the first three — ${JSON.stringify(appFold)}`)
        is(appFold?.face, `Show all ${mates} team-mates`, `${id}: the disclosure names the whole count, as the heading counts it`)
        is(staticFace ? unescaped(staticFace) : null, appFold?.face, `${id}: the static page writes the same disclosure`)
        is(html.split('<details class="face-fold">')[0].split('<div class="face-off').length - 1, 3, `${id}: and the static page's rest are inside it, three before it`)
        await page.click('#root main details.face-fold > summary')
        is(await visible(), mates, `${id}: opening it shows every block`)
      } else is(appFold, null, `${id}: three team-mates or fewer, no disclosure`)
      is(staticBlocks.length, app.length, `${id}: the static page draws the same blocks`)
      is(staticBlocks.map((chunk) => flat(`<div class="face-off${chunk}`)).join(' | '), app.map(squash).join(' | '), `${id}: and says the same in them`)
      is(staticHead, squash(appHead), `${id}: both halves set the same headline`)
      truthy(squash(appHead).endsWith(`${Math.max(qa, qb)}–${Math.min(qa, qb)}`), `${id}: the headline's figure is the qualifying with ${latest}, ${qa}–${qb}, the leader's first — “${squash(appHead)}”`)
      if (owned) truthy(/face-off-owned/.test(appClass) && /--face-b-light/.test(appClass), `${id}: a team with a second colour draws the team-mate in it — ${appClass}`)
      else truthy(!/face-off-owned/.test(appClass) && /--face-a: var\(--series-1\)/.test(appClass), `${id}: a pairing with no colour on record takes the chart slots — ${appClass}`)
    }
  })

  await section('/seasons/2026  (who can still win, in the lede)', async () => {
    const year = inProgress()
    const champion = one('SELECT drivers_champion FROM seasons WHERE year = ?', year)
    const notes = (one('SELECT notes FROM seasons WHERE year = ?', year) ?? '').trim()
    const drivers = db.prepare(SEASON_FINAL).all(year).filter((r) => r.table_type === 'drivers')
    const remaining = db.prepare(REMAINING).get(year) ?? null
    const afterRound = latestRound(db.prepare(SEASON_STANDINGS).all(year))
    const answer = pageAnswer(year)
    await go(`/seasons/${year}`, String(year))
    const appLede = (await text('#root main .lede')) ?? ''
    const html = await (await fetch(`${BASE}/seasons/${year}`)).text()
    const staticLede = unescaped(html.match(/<h1>[^<]*<\/h1>\s*<p class="lede">([^<]*)<\/p>/)?.[1] ?? '')
    if (!answer) {
      // The one decline a season being run can pass through on good data:
      // the calendar has a round run that the standings do not stand after
      // yet, because the two are harvested apart. Any other null on a season
      // with no champion and a round to run is the answer lost.
      const lagging = afterRound !== (remaining?.run ?? null)
      truthy(
        Boolean(champion) || !remaining?.races || drivers.length < 2 || lagging,
        `a season being run, with standings after the last round run, has an answer to who can still win (after round ${afterRound}, ${remaining?.run} run)`,
      )
      note(`\n/seasons/${year}  (no answer to who can still win: the lede is the note alone)`)
      for (const [half, lede] of [['app', appLede], ['static page', staticLede]]) {
        truthy(!/can still win|leader's total/.test(lede), `the ${half}'s lede claims no answer the arithmetic withholds`)
      }
      return
    }
    is(appLede, notes ? `${answer.who} ${notes}` : answer.who, "the app's lede opens on who can still win, then the season's note")
    is(staticLede, appLede, 'and the static page opens on the same lede')
    // A title on the record with nothing left to fight has no basis to print.
    if (!answer.basis) return
    // Said once, in the lede and not again under the tiles; its basis is
    // what follows them. Up to and including "still to run", because the
    // build date after it is written as a reader's date - and not short of
    // it, because the count alone is a substring of the header's: "3 rounds"
    // is the tail of "23 rounds".
    const run = ' still to run'
    const cut = answer.basis.indexOf(run)
    const basis = cut < 0 ? answer.basis : answer.basis.slice(0, cut + run.length)
    const staticBody = unescaped((html.split('<div id="prerendered">')[1] ?? '').replace(/<[^>]+>/g, ''))
    const appMain = (await text('#root main')) ?? ''
    for (const [half, body] of [['static page', staticBody], ['app', appMain]]) {
      is(body.split(answer.who).length - 1, 1, `the ${half} says who can still win once`)
      is(body.split(basis).length - 1, 1, `and what it was worked out from once`)
    }
    // After the strip's named group (VD-88), which is what the markup puts the basis after.
    const after = await page
      .$eval('#root main .stats', (strip) => (strip.closest('[role="group"]') ?? strip).nextElementSibling?.textContent ?? '')
      .catch(() => '')
    truthy(after.startsWith(basis), `the basis follows the tiles in the app — "${after.slice(0, 80)}"`)
    const staticAfter = unescaped(
      ((html.split('<dl class="stats"')[1] ?? '').split('</dl>')[1]?.match(/^\s*(?:<\/div>)?\s*<p class="faint">([\s\S]*?)<\/p>/)?.[1] ?? '').replace(/[<>]/g, ''),
    )
    truthy(staticAfter.startsWith(basis), `and on the static page — "${staticAfter.slice(0, 80)}"`)
  })

  /*
   * AF-132: the one answer in five places, each in both halves - the reach
   * charts on the season page, the line under the home page's next race,
   * what's at stake on the upcoming race's page, and a contender's line on
   * their driver and team pages, the leader's and one already out where
   * there is one. With no answer, none of them is anywhere. AF-138's clinch
   * strips ride with the first and the third.
   */
  await section('/seasons/2026 / /races /drivers /constructors  (who can still win, in five places: AF-132)', async () => {
    const title = currentFight()
    const year = one(`SELECT ${CURRENT_SEASON_SQL}`)
    const both = async (route, heading) => {
      await go(route, heading)
      const app = (await text('#root main')) ?? ''
      const html = await (await fetch(`${BASE}${route}`)).text()
      // The text between the tags, read as /data's textOf reads it.
      const between = [...(html.split('<div id="prerendered">')[1] ?? '').matchAll(/(?:^|>)([^<]*)/g)].map((t) => t[1]).join('')
      const body = unescaped(between)
      return [
        ['app', app],
        ['static page', body],
      ]
    }
    const nextRound = one(`SELECT MIN(round) FROM races WHERE year = ? AND status <> 'completed'`, year)
    // AF-138: a clinch strip for each finish of the leader's at the next
    // round that settles the drivers' title, or the sentence saying why that
    // round is not drawn, on the season page and the upcoming race's; and
    // none where the round cannot settle it.
    const clinchDrawn = (half, route, body) => {
      for (const strip of title.clinch?.strips ?? []) truthy(body.includes(strip.title), `the ${half} of ${route} draws "${strip.title}"`)
      if (title.clinch?.declined) truthy(body.includes(title.clinch.declined), `the ${half} of ${route} says why the next round is not drawn`)
      if (!title.clinch) {
        truthy(!/\bIf [^.<]*? (?:wins|finishes [a-z]+ in|scores no points in) the /.test(body), `the ${half} of ${route} draws no clinch strip, the next round unable to settle it`)
      }
    }
    if (!title) {
      note(`\n/seasons/${year}  (no answer to who can still win: no placement prints one)`)
      for (const [half, body] of await both(`/seasons/${year}`, String(year))) {
        truthy(!body.includes(reachTitle('drivers')), `the ${half} draws no reach chart without an answer`)
      }
      if (nextRound) {
        for (const [half, body] of await both(`/races/${year}/${nextRound}`)) {
          truthy(!body.includes(STAKE_HEADING), `the ${half} of the next race says nothing is at stake without an answer`)
        }
      }
      return
    }
    for (const [half, body] of await both(`/seasons/${year}`, String(year))) {
      truthy(
        body.includes(REACH_HEADING) === Boolean(title.drivers || title.constructors),
        `the ${half} of /seasons/${year} has the reach charts' section while a title is fought`,
      )
      for (const kind of ['drivers', 'constructors']) {
        if (title[kind]) truthy(body.includes(reachTitle(kind)), `with ${reachTitle(kind).toLowerCase()} drawn`)
      }
      clinchDrawn(half, `/seasons/${year}`, body)
    }
    const ahead = homeAhead(title, { year: one(`SELECT year FROM races WHERE year = ? AND status = 'scheduled' ORDER BY round LIMIT 1`, year) }, homePlateNow()?.said)
    for (const [half, body] of await both('/')) {
      if (ahead) is(body.split(ahead).length - 1, 1, `the ${half} of the home page says who can still win once, under the next race`)
    }
    truthy(title.next === nextRound, `the upcoming race is round ${title.next}`)
    for (const [half, body] of await both(`/races/${year}/${title.next}`)) {
      truthy(body.includes(STAKE_HEADING), `the ${half} of the upcoming race says what is at stake`)
      is(body.split(title.who).length - 1, 1, `and who can still win, once`)
      clinchDrawn(half, `/races/${year}/${title.next}`, body)
    }
    // A round run is not the upcoming race.
    if (title.next > 1) {
      for (const [half, body] of await both(`/races/${year}/${title.next - 1}`)) {
        truthy(!body.includes(STAKE_HEADING), `the ${half} of a round already run says nothing is at stake`)
      }
    }
    for (const kind of ['drivers', 'constructors']) {
      const fight = title[kind]
      if (!fight) continue
      const out = fight.rows.find((d) => !d.alive)
      for (const contender of [fight.rows[0], out].filter(Boolean)) {
        const line = fightLine(title, kind, contender.id)
        if (!line) continue
        const route = `/${kind}/${contender.id}`
        for (const [half, body] of await both(route)) {
          is(body.split(line).length - 1, 1, `the ${half} of ${route} says "${line}" once`)
        }
      }
    }
    // A driver from no table of this season has no line.
    for (const [half, body] of await both('/drivers/senna', 'Ayrton Senna')) {
      truthy(!/title fight/.test(body), `the ${half} of /drivers/senna says nothing of a title fight`)
    }
  })

  /*
   * LV-15: a title on the record with rounds still to run. The season's lede
   * and strip, the line under the home page's next race and the champion's own
   * page all say so, in both halves, and the title is off the fight: no
   * "can still win" for it and no reach chart. The round is held against
   * titleSettled()'s, which the race page reads, by the sentence that page
   * prints. A season with no such title has nothing here to check.
   */
  await section('/ /seasons/2026 /drivers  (a title decided with rounds to run: LV-15)', async () => {
    const title = currentFight()
    const year = one(`SELECT ${CURRENT_SEASON_SQL}`)
    const crowned = title?.crowned
    if (!crowned) {
      note(`\n/seasons/${year}  (no title on the record with rounds to run)`)
      return
    }
    const flat = (html) =>
      unescaped([...(html.split('<div id="prerendered">')[1] ?? '').matchAll(/(?:^|>)([^<]*)/g)].map((t) => t[1]).join(''))
    const lines = [crowned.drivers, crowned.constructors].filter(Boolean)
    const halves = async (route, heading) => {
      await go(route, heading)
      return [
        ['app', (await text('#root main')) ?? ''],
        ['static page', flat(await (await fetch(`${BASE}${route}`)).text())],
      ]
    }
    for (const { line } of lines) {
      const round = Number(line.match(/\(round (\d+)\)/)?.[1])
      truthy(round, `"${line}" names the round`)
      for (const [half, body] of await halves(`/races/${year}/${round}`)) {
        if (crowned.drivers?.line === line) truthy(body.includes("settled the drivers' title"), `the ${half} of round ${round} says it settled the title`)
      }
    }
    for (const [half, body] of await halves(`/seasons/${year}`, String(year))) {
      for (const { line } of lines) is(body.split(line).length - 1, 1, `the ${half} of the season says "${line}" once`)
      if (crowned.drivers) {
        truthy(body.includes("Drivers' champion"), `and heads its tile as the champion`)
        truthy(!body.includes("can still win the drivers' title"), `and no longer asks who can still win it`)
        truthy(!body.includes(reachTitle('drivers')), `and draws no reach chart for it`)
      }
    }
    // Home's plate states each title on the record and where it was settled
    // (VD-109), so the next race does not say it again.
    const plate = homePlateNow()
    for (const [half, body] of await halves('/')) {
      for (const [kind, { line, round }] of Object.entries(crowned).filter(([, held]) => held)) {
        const said = plate?.said.includes(kind)
        is(body.split(line).length - 1, said ? 0 : 1, `the ${half} of the home page says the ${kind}' title ${said ? 'on its plate, not under the next race' : 'once, under the next race'}`)
        if (said && round) truthy(plate.sentence.includes(`round ${round}.`) && body.includes(plate.sentence), `and the plate names round ${round}`)
      }
    }
    for (const [kind, { id, line }] of Object.entries(crowned).filter(([, held]) => held)) {
      for (const [half, body] of await halves(`/${kind}/${id}`)) {
        is(body.split(line).length - 1, 1, `the ${half} of /${kind}/${id} says it once`)
      }
    }
    // The table of seasons names the champion for good and what is not yet
    // final as it stands, in the app's row.
    if (crowned.drivers) {
      const row = db.prepare(SEASONS).all().find((r) => r.year === year)
      is(row.champion_id, crowned.drivers.id, 'the seasons list names the champion')
      truthy(row.champion_points !== null && row.runner_up !== null, 'and carries the running figures, not a row of dashes')
      is(row.undecided, 0, 'without the mark that says the title is open')
    }
  })

  /*
   * PD-49: pages that open on the season being run where the reader is in
   * it. The season page carries the next round and who won there before; a
   * driver of the season opens on a dot per round. Each is checked in both
   * halves, and each against a page it must NOT appear on, because a section
   * gated on the wrong year shows up everywhere or nowhere and both read as
   * a working page. This year's chassis opened on its photograph too, until
   * VD-83 put the tiles first on every car; that is checked here, on the
   * page that used to differ.
   */
  await section('/seasons, /drivers and /cars open on the season being run (PD-49)', async () => {
    const season = one("SELECT CAST(value AS INTEGER) FROM meta WHERE key = 'current_season'")
    const flat = (html) => unescaped(html.replace(/<[^>]+>/g, '')).replace(/\s+/g, ' ').trim()
    const served = async (route) => (await (await fetch(`${BASE}${route}`)).text()).split('<div id="prerendered">')[1] ?? ''
    const staticHeadings = (html) => [...html.matchAll(/<h2>([\s\S]*?)<\/h2>/g)].map((m) => flat(m[1]))
    const appHeadings = () =>
      page.$$eval('#root main h2', (nodes) => nodes.map((node) => node.textContent.replace(/\s+/g, ' ').trim()))
    // The body rows of the first table after an h2, in the served HTML.
    const staticRowsUnder = (html, heading) => {
      const from = html.indexOf(`<h2>${heading}</h2>`)
      if (from < 0) return null
      const start = html.indexOf('<tbody>', from)
      // A row may carry a class - the leader's (VD-105) - so a <tr> with attributes counts.
      return (html.slice(start, html.indexOf('</tbody>', start)).match(/<tr[\s>]/g) ?? []).length
    }

    // The next round: the round the strip marks next, in both halves, and
    // only on the page of the season being run.
    const next = db.prepare(NEXT_ROUND).get(season)
    await go(`/seasons/${season}`, String(season))
    const seasonHtml = await served(`/seasons/${season}`)
    if (next) {
      truthy(
        (await appHeadings()).includes(NEXT_HEADING) && staticHeadings(seasonHtml).includes(NEXT_HEADING),
        `both halves of /seasons/${season} carry “${NEXT_HEADING}”`,
      )
      const named = await page.$$eval(
        '#root main h2',
        (nodes, heading) =>
          nodes.find((node) => node.textContent.trim() === heading)?.closest('section')?.querySelector('a[href*="/races/"]')?.getAttribute('href') ?? null,
        NEXT_HEADING,
      )
      const marked = await page.$eval('#root main .outline-strip li[data-state="next"] a', (a) => a.getAttribute('href')).catch(() => null)
      truthy(
        named?.endsWith(`/races/${season}/${next.round}`) && named === marked,
        `and it names round ${next.round}, the round the calendar strip marks next — ${named}`,
      )
      const won = db.prepare(WON_HERE).all(season).length
      if (won > 0) {
        is(await rowsUnder(WON_HERE_HEADING), won, `“${WON_HERE_HEADING}” holds the ${won} past winners at ${next.circuit}`)
        is(staticRowsUnder(seasonHtml, WON_HERE_HEADING), won, 'and the static page holds the same rows')
      }
    } else {
      truthy(
        !(await appHeadings()).includes(NEXT_HEADING) && !staticHeadings(seasonHtml).includes(NEXT_HEADING),
        `a season with nothing left to run carries no “${NEXT_HEADING}”`,
      )
    }
    const later = one('SELECT MIN(year) FROM seasons WHERE year > ?', season)
    if (later) {
      await go(`/seasons/${later}`, String(later))
      truthy(
        !(await appHeadings()).includes(NEXT_HEADING) && !staticHeadings(await served(`/seasons/${later}`)).includes(NEXT_HEADING),
        `next season's page, ${later}, has no “${NEXT_HEADING}” a year away`,
      )
    }

    // A driver of the season has it as a section after the career - the
    // strip under the lede, then the career chart (PD-59) - with a dot per
    // classified round and the table the rounds run. A driver of another era
    // does not.
    const racer = db
      .prepare('SELECT d.id, d.full_name FROM race_entries e JOIN races r ON r.id = e.race_id JOIN drivers d ON d.id = e.driver_id WHERE r.year = ? ORDER BY e.id LIMIT 1')
      .get(season)
    if (racer) {
      const calendar = db.prepare(THIS_SEASON).all(racer.id)
      const heading = thisSeasonHeading(calendar)
      const run = roundsRun(calendar).length
      const placed = calendar.filter((row) => typeof row.finish_position === 'number').length
      const standings = db.prepare(STANDINGS).all(racer.id)
      const tile = seasonTile(calendar, standings)
      // Driver.jsx's heading for the career chart, drawn where there are two
      // or more seasons to plot. Required there, so a renamed heading fails
      // here rather than letting the order check below pass on an index of -1.
      const CAREER_CHART = 'Where each championship finished'
      await go(`/drivers/${racer.id}`, racer.full_name)
      const headings = await appHeadings()
      const chart = headings.indexOf(CAREER_CHART)
      if (standings.length > 1) truthy(chart >= 0, `/drivers/${racer.id} draws “${CAREER_CHART}” for its ${standings.length} seasons`)
      truthy(
        headings.includes(heading) && headings.indexOf(heading) > chart,
        `/drivers/${racer.id} has “${heading}”${chart < 0 ? '' : ` after “${CAREER_CHART}”`}`,
      )
      const lead = await page.$eval('#root main', (main) => {
        const strip = main.querySelector('dl.stats')
        const first = main.querySelector('h2')
        return {
          before: !!strip && (!first || !!(strip.compareDocumentPosition(first) & Node.DOCUMENT_POSITION_FOLLOWING)),
          labels: strip ? [...strip.querySelectorAll('dt')].map((dt) => dt.textContent.trim()) : [],
        }
      })
      truthy(lead.before, 'and the career strip comes before every heading, straight under the lede')
      if (tile) truthy(lead.labels.at(-1) === tile.label, `and ends on the season's tile, “${tile.label}”`)
      const drawn = await page.$$eval(
        '#root main h2',
        (nodes, heading) => {
          const scope = nodes.find((node) => node.textContent.trim() === heading)?.closest('section')
          return {
            dots: scope?.querySelectorAll('figure.figure svg circle.mark-ring, figure.figure svg circle.mark-hollow').length ?? 0,
            rows: Number(scope?.querySelector('figure.figure .table-wrap')?.dataset.rows ?? -1),
          }
        },
        heading,
      )
      is(drawn.dots, placed, `a dot for each of the ${placed} rounds ${racer.full_name} was classified in`)
      is(drawn.rows, run, `and the table under it holds the ${run} rounds run`)
      const html = await served(`/drivers/${racer.id}`)
      // The career chart leads the static page too (VD-73), so the season
      // follows it there as it does here.
      const order = staticHeadings(html)
      is(order[0], headings[0], 'the static page has the same section first among its headings')
      truthy(
        order.includes(heading) && order.indexOf(heading) > order.indexOf(CAREER_CHART) && order.includes(CAREER_CHART) === chart >= 0,
        `and has “${heading}”${chart < 0 ? '' : ` after “${CAREER_CHART}”`}, as the app does`,
      )
      truthy(
        html.indexOf('<dl class="stats"') >= 0 && html.indexOf('<dl class="stats"') < html.indexOf(`<h2>${heading}</h2>`),
        'after the career strip, as the app has it',
      )
      if (tile) truthy(html.includes(`<dt>${tile.label}</dt>`), `and the static strip carries “${tile.label}” too`)
      is(staticRowsUnder(html, heading), run, 'and holds the same rounds')
    }

    // The career tiles a searcher came for are on the first screen for every
    // driver of the season (PD-59): above y = 700 at 1440, and the first row
    // inside an 800 px screen at 400. Under PD-49 they sat at 999 and 1,131.
    const field = db
      .prepare('SELECT DISTINCT d.id, d.full_name FROM race_entries e JOIN races r ON r.id = e.race_id JOIN drivers d ON d.id = e.driver_id WHERE r.year = ? ORDER BY d.id')
      .all(season)
    const stripAt = () =>
      page.$eval('#root main dl.stats', (strip) => {
        const first = strip.querySelector(':scope > div')?.getBoundingClientRect()
        return { top: strip.getBoundingClientRect().top + window.scrollY, firstBottom: first ? first.bottom + window.scrollY : Infinity }
      })
    for (const [width, height, limit, what] of [
      [1440, 900, (at) => at.top < 700, (at) => `the strip's top at ${Math.round(at.top)}`],
      [400, 800, (at) => at.firstBottom <= 800, (at) => `the first tile's foot at ${Math.round(at.firstBottom)}`],
    ]) {
      await page.setViewportSize({ width, height })
      const late = []
      for (const driver of field) {
        await go(`/drivers/${driver.id}`, driver.full_name)
        const at = await stripAt()
        if (!limit(at)) late.push(`${driver.id} (${what(at)})`)
      }
      truthy(late.length === 0, `at ${width}, all ${field.length} drivers of ${season} have their career tiles on the first screen${late.length ? `; not ${late.join(', ')}` : ''}`)
    }
    await page.setViewportSize({ width: 1280, height: 900 })
    await go('/drivers/senna', 'Senna')
    truthy(
      !(await appHeadings()).includes(thisSeasonHeading([{ season }])) &&
        !staticHeadings(await served('/drivers/senna')).includes(thisSeasonHeading([{ season }])),
      `a driver with no ${season} entry has no ${season} section`,
    )

    // VD-83: this year's chassis opens on its figures, as every car does -
    // the tiles under the h1 and no heading above them - and its
    // photographs are the last section before where it all comes from.
    const pictured = db
      .prepare('SELECT id FROM chassis WHERE COALESCE(last_year, first_year) = ? ORDER BY id')
      .all(season)
      .map((row) => row.id)
      // A strip left once the slot has taken the photograph that names the
      // car (VD-84), so the order has photographs to read.
      .find((id) => carPhotographs(db.prepare(CAR_IMAGES).all(id, id)).rest.length > 0)
    const firstSection = () =>
      page.$eval('#root main section.section', (node) => node.querySelector('h2')?.textContent.trim() ?? '')
    const tilesFirst = (html) => {
      const tilesAt = html.indexOf('<dl class="stats')
      const h2At = html.indexOf('<h2')
      return tilesAt >= 0 && (h2At < 0 || tilesAt < h2At)
    }
    const photosLast = (headings) => {
      const at = headings.findIndex((h) => h.startsWith('Photographs'))
      return at >= 0 && headings[at + 1] === LABELS.provenance
    }
    if (pictured) {
      await go(`/cars/${pictured}`)
      is(await firstSection(), '', `/cars/${pictured}, a ${season} chassis, opens on its tiles with no heading above them`)
      const carHtml = await served(`/cars/${pictured}`)
      truthy(tilesFirst(carHtml), 'and so does its static page')
      truthy(
        photosLast(await appHeadings()) && photosLast(staticHeadings(carHtml)),
        `and its photographs come straight before “${LABELS.provenance}” in both halves`,
      )
    } else fail(`no ${season} chassis has a photograph to read the order on`)
  })

  await section('/seasons/1976', async () => {
    await go('/seasons/1976', '1976')
    // By heading, not by index: a concluded season reads its standings
    // before its calendar (PD-58), a season being run the other way round.
    is(await rowsUnder('The calendar'), count('SELECT COUNT(*) FROM races WHERE year = 1976'), '1976 calendar rounds')
    is(
      await rowsUnder("Final drivers' standings"),
      // basis = 'final' is the season as it finished, which is what the page
      // shows — not the running table after the last round, which it stands
      // beside.
      count(
        "SELECT COUNT(*) FROM standings WHERE year = 1976 AND table_type = 'drivers' AND basis = 'final'",
      ),
      "1976 final drivers' standings",
    )
    atLeast(await page.$$eval('#root main .figure', (n) => n.length), 1, 'the title race is charted')
    atLeast(
      await page.$$eval('#root main .figure svg path', (n) => n.length),
      2,
      'the championship chart drew its lines',
    )
    // AX-16: each line has its own dash. VD-121: and each is named at its
    // end, with its value, in the gutter - Lauda's 68 a point under Hunt's 69
    // was the label the chart used to drop - no two labels closer than the
    // gap, and every marker on the plot is a note in the key under it.
    const race = await page.$eval('#root main figure.figure-lead', (figure) => ({
      lines: [...figure.querySelectorAll('.figure-body svg path')].map((p) => p.getAttribute('stroke-dasharray') ?? 'solid'),
      labels: [...figure.querySelectorAll('.figure-body svg .end-label text')].map((t) => {
        const box = t.getBoundingClientRect()
        return { text: t.textContent.replace(/\s+/g, ' ').trim(), y: box.top + box.height / 2 }
      }),
      markers: [...figure.querySelectorAll('.figure-body svg .anno-marker text')].map((t) => t.textContent.trim()),
      key: [...figure.querySelectorAll('.figure-key li .figure-key-n')].map((n) => n.textContent.trim()),
      legend: figure.querySelectorAll('.legend').length,
    }))
    is(new Set(race.lines).size, race.lines.length, 'no two lines of the title race share a dash')
    const top = db
      .prepare(SEASON_FINAL)
      .all(1976)
      .filter((r) => r.table_type === 'drivers')
      .slice(0, 3)
    const running = db.prepare(SEASON_STANDINGS).all(1976).filter((r) => r.table_type === 'drivers')
    const lastOf = (id) => running.filter((r) => r.driver_id === id).sort((a, b) => b.after_round - a.after_round)[0].points
    const names = shortNames(top.map((r) => r.entity))
    is(
      race.labels.map((l) => l.text).join(' | '),
      top.map((r, i) => `${names[i]} ${lastOf(r.driver_id)}`).join(' | '),
      'every line is named at its end with its last total, the converging two included',
    )
    is(race.labels.length, race.lines.length, 'one label to a line')
    const ys = race.labels.map((l) => l.y).sort((a, b) => a - b)
    truthy(
      ys.every((y, k) => k === 0 || y - ys[k - 1] >= 15),
      `no two end labels overlap (${ys.map((y) => Math.round(y)).join(', ')})`,
    )
    atLeast(race.key.length, 1, 'the title race carries a note')
    is(race.markers.join(' '), race.key.join(' '), 'each marker on the plot is a note in the key, by number')
    is(race.legend, 0, 'and no legend: the lines carry their names')

    // On a phone the gutter may not take the plot (VD-121 review): each
    // label goes name over value, the plot keeps most of the drawing, and
    // no two labels' boxes touch or leave it.
    await page.setViewportSize({ width: 320, height: 800 })
    const phone = await page.waitForFunction(() => {
      const svg = document.querySelector('#root main figure.figure-lead .figure-body svg')
      const grid = svg?.querySelector('.grid-line')
      if (!svg || !grid) return null
      const frame = svg.getBoundingClientRect()
      // Laid out again at the phone's width, not the desktop's drawing scaled down.
      if (frame.width > 320 || Math.abs(svg.viewBox.baseVal.width - frame.width) > 1) return null
      const plot = grid.getBoundingClientRect()
      const boxes = [...svg.querySelectorAll('.end-label text')].map((t) => t.getBoundingClientRect())
      return {
        svg: Math.round(frame.width),
        plot: Math.round(plot.width),
        stacked: [...svg.querySelectorAll('.end-label text')].every((t) => t.querySelectorAll('tspan').length === 2),
        inside: boxes.every((b) => b.left >= frame.left - 0.5 && b.right <= frame.right + 0.5 && b.top >= frame.top - 0.5 && b.bottom <= frame.bottom + 0.5),
        apart: boxes.every((a, i) => boxes.every((b, j) => i === j || a.bottom <= b.top + 0.5 || b.bottom <= a.top + 0.5)),
      }
    }, null, { timeout: 30000 }).then((h) => h.jsonValue())
    truthy(phone.stacked, 'at 320 each end label is set name over value')
    truthy(phone.plot >= phone.svg * 0.45, `at 320 the plot keeps most of the drawing (${phone.plot} of ${phone.svg} px)`)
    truthy(phone.inside, 'at 320 every end label is inside the drawing')
    truthy(phone.apart, 'at 320 no two end labels overlap')
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  // A calendar that has been announced and not raced. Its blanks are not
  // unestablished facts: nobody has won a round of it, and the page used to
  // say the constructors' championship "was not contested until 1958" and dash
  // the Car, Pole and Fastest lap of every round (CD-32, CD-37).
  await section('a season not yet run  (the blanks it has are not gaps)', async () => {
    const awaited = one(
      `SELECT MIN(year) FROM races
        GROUP BY year HAVING SUM(status = 'completed') = 0 ORDER BY year LIMIT 1`,
    )
    if (!awaited) {
      note('no season on the calendar is unraced — nothing to check')
    } else {
      await go(`/seasons/${awaited}`, String(awaited))
      const main = await page.$eval('#root main', (node) => node.textContent)
      truthy(
        !main.includes('not contested until 1958'),
        `${awaited} is not told about the 1958 championship`,
      )
      truthy(main.includes('Not yet run.'), 'its constructors\' standings say why they are empty')
      // The calendar's own table, found by a header no other table has.
      const dashed = await page.$$eval('#root main table', (tables) => {
        const calendar = tables.find((table) =>
          [...table.querySelectorAll('th')].some((th) => th.textContent.trim() === 'Fastest lap'),
        )
        if (!calendar) return -1
        return [...calendar.querySelectorAll('td')].filter((td) => td.textContent.trim() === '—').length
      })
      is(dashed, 0, 'and no round of it dashes a result it cannot have yet')

      // The file has the table's shape: Constructor, Pole and Fastest lap are
      // blank on every row here and keep their headers in it (IX-42).
      const calendar = page.locator('#root main .table-wrap', {
        has: page.locator('th', { hasText: /^Fastest lap/ }),
      })
      const headers = (await calendar.locator('thead th').allTextContents()).map((h) => h.replace(/[▲▼]/g, '').trim())
      await calendar.locator('.table-foot button.take.copy').click()
      await calendar.locator('.take-said', { hasText: 'Copied' }).waitFor({ timeout: 10000 })
      const copied = (await page.evaluate(() => navigator.clipboard.readText())).split('\n')
      is(copied[0], headers.join('\t'), 'and its file heads every column the table does, blank ones included')
    }

  })

  // The same rule on the two other tables that list rounds beside a "not yet
  // run" Winner: the register of every race, and a circuit's races (CD-43).
  // A row is found by its tag, and every other cell in it that would carry a
  // result - all but the season, round, name, circuit, country and layout
  // columns, which a scheduled round has - must not be an em dash.
  await section('/races and /circuits/<id>  (a race not yet run dashes nothing beside its tag: CD-43)', async () => {
    const dashedBesideTag = (results) =>
      page.$$eval(
        '#root main table',
        (tables, [tag, results]) =>
          tables.flatMap((table) => {
            const heads = [...table.querySelectorAll('thead th')].map((th) => th.textContent.trim())
            const wanted = heads.flatMap((head, i) => (results.includes(head) ? [i] : []))
            return [...table.querySelectorAll('tbody tr')]
              .filter((tr) => [...tr.children].some((td) => td.textContent.trim() === tag))
              .map((tr) => ({
                rows: 1,
                dashed: wanted.filter((i) => tr.children[i]?.textContent.trim() === '\u2014').length,
                found: wanted.length,
              }))
          }),
        [NOT_YET_RUN, results],
      )
    const scheduled = count("SELECT COUNT(*) FROM races WHERE status = 'scheduled'")
    if (!scheduled) {
      note('no race on the calendar is still to come - nothing to check')
    } else {
      // The register pages at 120 rows with the races to come last, so its
      // own Scheduled filter is what puts them all on the page.
      await go('/races?status=scheduled', 'Races')
      const rows = await dashedBesideTag(['Constructor', 'Pole', 'Fastest lap'])
      is(rows.length, scheduled, '/races tags every race still to come')
      truthy(rows.every((r) => r.found === 3), 'and finds the three result columns beside each tag')
      is(rows.reduce((n, r) => n + r.dashed, 0), 0, 'none of which dashes a result the race cannot have yet')
      const circuit = one(
        "SELECT circuit_id FROM races WHERE status <> 'completed' AND circuit_id IS NOT NULL ORDER BY year, round LIMIT 1",
      )
      const name = one('SELECT name FROM circuits WHERE id = ?', circuit)
      const ahead = count("SELECT COUNT(*) FROM races WHERE status <> 'completed' AND circuit_id = ?", circuit)
      await go(`/circuits/${circuit}`, name)
      const here = await dashedBesideTag(['Constructor'])
      is(here.length, ahead, `/circuits/${circuit} tags each race still to come there`)
      truthy(here.every((r) => r.found === 1), 'and finds the Constructor column beside each tag')
      is(here.reduce((n, r) => n + r.dashed, 0), 0, 'which is blank, not dashed')
    }
  })

  // ---------------------------------------------------------------- a race

  // 2026 carries two tables — formula1.com's snapshot records the team,
  // F1DB's table the position — so a page that does not collapse them lists
  // every driver twice. The heading is the season's state: "Drivers'
  // standings after round N" while a round is scheduled, "Final drivers'
  // standings" once none is (AF-195).
  await section('/seasons/2026  (the same fact from two sources)', async () => {
    await go('/seasons/2026', '2026')
    const running = count(`SELECT COUNT(*) FROM races WHERE year = 2026 AND status = 'scheduled'`) > 0
    is(
      await rowsUnder(running ? "Drivers'" : "Final drivers'"),
      count(
        `SELECT COUNT(DISTINCT s.driver_id) FROM standings s
        WHERE s.year = 2026 AND s.table_type = 'drivers'
          AND s.after_round = (SELECT MAX(x.after_round) FROM standings x
                                WHERE x.year = s.year AND x.source = s.source)`,
      ),
      'each driver appears once in the final table',
    )

  })

  // 2018 is the opposite case: Force India was excluded with nothing and its
  // successor scored 52 under the same id. Both rows belong in that table.
  await section('/seasons/2018  (an entity that finished twice)', async () => {
    await go('/seasons/2018', '2018')
    is(
      await rowsUnder("Final constructors' standings"),
      count(
        `SELECT COUNT(*) FROM standings
        WHERE year = 2018 AND table_type = 'constructors' AND basis = 'final'`,
      ),
      "the excluded constructor and its successor both stand",
    )

  })

  await section('/races/1976/9  (the classification)', async () => {
    const raceId = one('SELECT id FROM races WHERE year = 1976 AND round = 9')
    await go('/races/1976/9')
    const race = await tableRows()
    is(race[0], count('SELECT COUNT(*) FROM race_entries WHERE race_id = ?', raceId), 'classification entries')
    is(race[1], count('SELECT COUNT(*) FROM qualifying WHERE race_id = ?', raceId), 'qualifying entries')

    // VD-28: most of a race page's tiles hold a name, not a figure. The
    // display face is condensed and drawn for numerals, so a name set in it
    // at the figure size reads as a headline - three of five tiles were
    // underlined names in 22px display type. A name takes the sans face, and
    // every tile that is not a name keeps the display face it had. Read on
    // a race whose third place is shared, which draws no podium and so keeps
    // its strip (VD-108).
    await go('/races/1951/2')
    const strip = await statStrip()
    await go('/races/1976/9')
    truthy(strip.names.length >= 3, `${strip.names.length} tiles hold a name`)
    is(
      strip.names.filter((t) => /Condensed/.test(t.family)).map((t) => t.label).join(' · '),
      '',
      'a name is set in the sans face, not the display face',
    )
    is(
      strip.figures.filter((t) => !/Condensed/.test(t.family)).map((t) => t.label).join(' · '),
      '',
      'a figure keeps the display face',
    )
    is(strip.misalignedRows.join(' · '), '', 'no value sits below the values beside it')

    // CD-03: the largest page type opens on a sentence. 1,194 of the 1,196
    // rounds carry no written note, and get it from the race records through
    // raceLede() in queries/race.js - the same expression the description is
    // built from, so the page and the search result cannot describe different
    // races the way they were free to before.
    const winner = one(
      `SELECT d.full_name FROM race_entries e LEFT JOIN drivers d ON d.id = e.driver_id
        WHERE e.race_id = ? AND e.finish_position = 1`,
      raceId,
    )
    const plain = (s) =>
      s.replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')
    const html = await (await fetch(`${BASE}/races/1976/9`)).text()
    const staticLede = plain(html.match(/<h1>[^<]*<\/h1>\s*<p class="lede">([^<]*)<\/p>/)?.[1] ?? '')
    truthy(
      staticLede.startsWith(`${winner} won for `) && staticLede.endsWith('.'),
      `the static page opens on the derived sentence — "${staticLede}"`,
    )
    is(await text('#root main .lede'), staticLede, 'and the app opens on the same sentence')
    // CD-39: the lede runs on past who won, and the description is cut at a
    // sentence end, so it is the who-won sentence the two must share.
    const firstSentence = staticLede.slice(0, staticLede.indexOf('. ') + 1 || undefined)
    truthy(
      plain(html.match(/<meta name="description" content="([^"]*)" \/>/)?.[1] ?? '').includes(firstSentence),
      `and the description is built from that same sentence — "${firstSentence}"`,
    )

    /*
     * CD-36: the classification's footnote explains the blanks that are on
     * this page and no others. Both sentences were printed beneath all 1,163
     * classifications; the one about an empty "Out" matched no row in the
     * database at all, because CD-01 had made that cell read "Finished".
     * Eleven of these thirty entries have no chassis, so this page gets the
     * chassis sentence and not the other -- in both renderers.
     */
    const blankChassis = count(
      'SELECT COUNT(*) FROM race_entries WHERE race_id = ? AND chassis_id IS NULL',
      raceId,
    )
    truthy(blankChassis > 0, `${blankChassis} of this classification's entries have no chassis`)
    const app76 = await page.content()
    truthy(html.includes(CHASSIS_NOTE) && app76.includes(CHASSIS_NOTE), 'the blank chassis is explained')
    is(html.includes(OUT_NOTE), false, 'and the static page does not explain a blank that is not there')
    is(app76.includes(OUT_NOTE), false, 'nor does the app')

    // AX-12: the rail says in colour what Pos says in words, so a screen
    // reader is spared it - it was an empty cell named "Result" on every
    // row. Hidden, header and cells, in both renderers, and named nowhere.
    const appRail = await page.evaluate(() => {
      const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.trim().startsWith('Classification'))
      const table = h2.closest('section').querySelector('.table-wrap table')
      const cells = [table.querySelector('thead th'), ...[...table.querySelectorAll('tbody tr')].map((tr) => tr.querySelector('td'))]
      return {
        rail: cells.every((c) => c.classList.contains('rail')),
        hidden: cells.filter((c) => c.getAttribute('aria-hidden') !== 'true').length,
        named: cells[0].textContent.trim(),
      }
    })
    truthy(appRail.rail, "the app's classification leads on the rail")
    is(appRail.hidden, 0, "and every cell of it, header included, is aria-hidden")
    is(appRail.named, '', 'with no header text to announce')
    const staticRail = html.match(/<th scope="col" class="rail"[^>]*>([^<]*)<\/th>/)
    truthy(staticRail?.[0].includes('aria-hidden="true"') && staticRail[1] === '', 'the static rail header is hidden and empty')
    const railCells = html.match(/<td class="rail"[^>]*>/g) ?? []
    is(railCells.length, race[0], 'the static classification draws a rail cell per entry')
    is(railCells.filter((c) => !c.includes('aria-hidden="true"')).length, 0, 'and every one is aria-hidden')
  })

  /*
   * CD-39, CD-61: the standfirst says what the race meant, not only who won.
   * 2007 Brazil settled the drivers' title for a driver who had not led
   * going into it; the sentences come from the race records and the
   * standings in both renderers, and must be the same words in both.
   */
  await section('/races/2007/17  (the standfirst says what the race decided)', async () => {
    await go('/races/2007/17')
    const champion = one(
      'SELECT d.full_name FROM seasons s JOIN drivers d ON d.id = s.drivers_champion WHERE s.year = 2007',
    )
    const plain = (s) =>
      s.replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')
    const html = await (await fetch(`${BASE}/races/2007/17`)).text()
    const staticLede = plain(html.match(/<h1>[^<]*<\/h1>\s*<p class="lede">([^<]*)<\/p>/)?.[1] ?? '')
    truthy(
      staticLede.includes(`This round settled the drivers' title for ${champion}.`),
      `the static standfirst says the title was settled here — "${staticLede}"`,
    )
    truthy(/ had led the championship going into it\./.test(staticLede), 'and that someone else had led going in')
    truthy(/^[^.]+ won for [^.]+ from [^.]+ on the grid at /.test(staticLede), 'and where the winner started')
    is(await text('#root main .lede'), staticLede, 'and the app opens on the same words')
  })

  /*
   * PD-42: a race's milestones and the races run on a day, in both halves.
   * Each count is counted again here by hand from the race records, not
   * read back through queries/milestones.js, and each day's races are
   * chosen again by their dates, not through onThisDay().
   */
  await section('/races/2020/9 /on-this-day  (milestones and on this day, both renderers: PD-42)', async () => {
    // Unescaped first, then stripped to a fixed point, as the table
    // comparison's flat() does, so no tag survives the read.
    const flatText = (html) => {
      let read = unescaped(html)
      let previous
      do {
        previous = read
        read = read.replace(/<[^>]+>/g, '')
      } while (read !== previous)
      return read.replace(/\s+/g, ' ').trim()
    }
    const listed = (html, cls) =>
      [...((html.match(new RegExp(`<ul class="${cls}">([\\s\\S]*?)</ul>`))?.[1] ?? '').matchAll(/<li>([\s\S]*?)<\/li>/g))].map((m) => flatText(m[1]))
    const appListed = (tab, cls) =>
      tab.$$eval(`#root main ul.${cls} > li`, (ns) => ns.map((n) => n.textContent.replace(/\s+/g, ' ').trim()))
    const served = async (route) => (await (await fetch(`${BASE}${route}`)).text()).split('<div id="prerendered">')[1] ?? ''
    const th = (n) => `${n}${n % 10 === 1 && n % 100 !== 11 ? 'st' : n % 10 === 2 && n % 100 !== 12 ? 'nd' : n % 10 === 3 && n % 100 !== 13 ? 'rd' : 'th'}`

    // The 2020 Tuscan Grand Prix: its winner's and pole-sitter's counts.
    await go('/races/2020/9', 'Tuscan Grand Prix')
    await page.waitForSelector('#root main ul.milestones > li', { timeout: 20000 })
    const app = await appListed(page, 'milestones')
    const html = await served('/races/2020/9')
    is(listed(html, 'milestones').join(' | '), app.join(' | '), 'the static race page lists the milestones the app does')
    const upTo = '(r.year < 2020 OR (r.year = 2020 AND r.round <= 9))'
    const winner = db
      .prepare(`SELECT e.driver_id AS id, d.full_name AS name, e.constructor_id AS team, k.name AS team_name
                  FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN drivers d ON d.id = e.driver_id LEFT JOIN constructors k ON k.id = e.constructor_id
                 WHERE r.year = 2020 AND r.round = 9 AND e.finish_position = 1`)
      .get()
    const wins = one(`SELECT COUNT(*) FROM race_entries e JOIN races r ON r.id = e.race_id WHERE e.driver_id = ? AND e.finish_position = 1 AND ${upTo}`, winner.id)
    const teamWins = one(
      `SELECT COUNT(DISTINCT r.id) FROM race_entries e JOIN races r ON r.id = e.race_id WHERE e.constructor_id = ? AND e.finish_position = 1 AND ${upTo}`,
      winner.team,
    )
    is(app[0], `${th(wins)} win for ${winner.name}`, 'the first line is the winner’s win, counted to this round')
    is(app[1], `${th(teamWins)} win for ${winner.team_name}`, 'then the constructor’s, a race counted once')
    const pole = db
      .prepare(`SELECT e.driver_id AS id, d.full_name AS name FROM race_entries e JOIN races r ON r.id = e.race_id
                  JOIN drivers d ON d.id = e.driver_id WHERE r.year = 2020 AND r.round = 9 AND e.pole = 1`)
      .get()
    const poles = one(`SELECT COUNT(*) FROM race_entries e JOIN races r ON r.id = e.race_id WHERE e.driver_id = ? AND e.pole = 1 AND ${upTo}`, pole.id)
    truthy(app.includes(`${th(poles)} pole for ${pole.name}`), `and the pole-sitter’s pole — ${app.join(' | ')}`)
    // An entry is a milestone only at a round number, and every one listed is.
    const entries = app.filter((line) => / entry for /.test(line))
    // Vettel's 250th, at this round: a list that lost its entries fails here.
    truthy(
      entries.length > 0 && entries.every((line) => Number.parseInt(line.replace(/,/g, ''), 10) % 50 === 0),
      `each entry listed is a 50th — ${entries.join(' | ')}`,
    )
    truthy(!app.some((line) => / race for /.test(line)), 'and no constructor’s nth race is claimed')
    is(
      await page.$eval('#root main ul.milestones > li a', (a) => a.getAttribute('href')),
      `/drivers/${winner.id}`,
      'the name links to the page whose count it is',
    )
    // The very first round claims nothing, in either half, and has no section.
    await go('/races/1950/1')
    is(await page.$('#root main #milestones'), null, '/races/1950/1 has no milestones section in the app')
    truthy(!(await served('/races/1950/1')).includes('class="milestones"'), 'nor in the static page')

    // Home: the last race's milestones in its panel, in both halves.
    const homeHtml = await served('/')
    await go('/')
    await page.waitForSelector('#root main .board.index', { timeout: 60000 })
    const homeLines = await appListed(page, 'milestones')
    truthy(homeLines.length > 0, `/: the last race’s panel lists its milestones — ${homeLines.join(' | ')}`)
    is(listed(homeHtml, 'milestones').join(' | '), homeLines.join(' | '), '/: the last race’s milestones, the same in both halves')

    // On this day: the races run on a date in earlier seasons, at a clock
    // fixed in UTC so the reader's day is the one asked for.
    const built = one("SELECT value FROM meta WHERE key = 'built'")
    const runOn = (day, year) =>
      db
        .prepare(`SELECT name_used FROM races WHERE status = 'completed' AND substr(date_iso, 6) = ? AND year < ? ORDER BY year, round`)
        .all(day, year)
        .map((r) => r.name_used)
    const expected = (iso) => {
      const year = Number(iso.slice(0, 4))
      const day = iso.slice(5, 10)
      const here = runOn(day, year)
      if (here.length) return { none: false, names: here }
      const next =
        one(`SELECT MIN(substr(date_iso, 6)) FROM races WHERE status = 'completed' AND year < ? AND substr(date_iso, 6) > ?`, year, day) ??
        one(`SELECT MIN(substr(date_iso, 6)) FROM races WHERE status = 'completed' AND year < ?`, year)
      return { none: true, names: runOn(next, year) }
    }
    // A day of the build's year with no race on it, for the other branch.
    const builtYear = Number(built.slice(0, 4))
    let empty = null
    for (let t = Date.UTC(builtYear, 0, 1); t < Date.UTC(builtYear + 1, 0, 1) && !empty; t += 86400000) {
      const iso = new Date(t).toISOString().slice(0, 10)
      if (runOn(iso.slice(5), builtYear).length === 0) empty = iso
    }
    truthy(Boolean(empty), `${builtYear} has a day with no race run on it in an earlier season — ${empty}`)
    // And the day after the year's last race day, whose next day is in the
    // next year: the fallback wraps past 31 December.
    const lastDay = one(`SELECT MAX(substr(date_iso, 6)) FROM races WHERE status = 'completed' AND year < ?`, builtYear)
    const wrapped = new Date(Date.parse(`${builtYear}-${lastDay}T00:00:00Z`) + 86400000).toISOString().slice(0, 10)
    truthy(wrapped.startsWith(`${builtYear}-`), `the day after the last race day, ${wrapped}, is still in ${builtYear}`)
    const staticDay = await served('/on-this-day')
    for (const iso of [built, empty, wrapped]) {
      const want = expected(iso)
      const fixed = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale: 'en-GB', timezoneId: 'UTC' })
      await fixed.clock.setFixedTime(Date.parse(`${iso}T12:00:00Z`))
      const tab = await fixed.newPage()
      await tab.goto(`${BASE}/on-this-day`, { waitUntil: 'domcontentloaded' })
      await tab.waitForSelector('#root main ul.on-this-day > li', { timeout: 60000 })
      const got = await appListed(tab, 'on-this-day')
      is(got.length, want.names.length, `/on-this-day on ${iso}: one line per race ${want.none ? 'of the next day with one' : 'run that day'}`)
      truthy(
        got.every((line, k) => line.includes(` · ${want.names[k]}`)),
        `/on-this-day on ${iso}: the races, oldest first — ${got.join(' | ')}`,
      )
      is(
        await tab.$eval('#root main section', (n) => n.textContent.includes('No championship race was run on this day')),
        want.none,
        `/on-this-day on ${iso}: says there is no race on the day only where there is none`,
      )
      if (iso === built) {
        is(listed(staticDay, 'on-this-day').join(' | '), got.join(' | '), '/on-this-day: the static page lists the build day’s races, as the app does at that day')
      }
      await fixed.close()
    }
    // Every race run, once, in the calendar's order of days.
    const run = one("SELECT COUNT(*) FROM races WHERE status = 'completed' AND date_iso IS NOT NULL")
    const staticRows = [...(staticDay.split('<tbody>').pop() ?? '').matchAll(/<tr>\s*<th scope="row"[^>]*>([\s\S]*?)<\/th>/g)].map((m) =>
      flatText(m[1]),
    )
    is(staticRows.length, run, '/on-this-day: the static year table holds every race run')
    await go('/on-this-day', 'On this day')
    await page.waitForSelector('#root main .table-wrap', { timeout: 20000 })
    is(
      await page.$$eval('#root main .table-wrap', (ns) => Number(ns[ns.length - 1].dataset.rows)),
      run,
      '/on-this-day: and so does the app’s',
    )
    const days = staticRows.map((d) => {
      const [day, month] = d.split(' ')
      return ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'].indexOf(month) * 100 + Number(day)
    })
    truthy(days.every((d, k) => k === 0 || d >= days[k - 1]), '/on-this-day: in the order of the calendar’s days')
  })

  /*
   * PD-57: a race page leads with the result. The classification's heading
   * sits under the tiles inside the first 900 px at 1440, with at least eight
   * rows showing in the app, and both halves put the rest in one order:
   * qualifying, the strategy, the practice sheets closed (their tables still
   * in the page), the timetable, the photographs (VD-83). The photograph
   * strip and a run race's timetable used to stand between the tiles and the
   * table, which put it on the second screen of 1,151 race pages. Before a
   * round is run, its timetable leads instead.
   */
  await section('/races  (the result leads)', async () => {
    // Read once the web fonts are in: at `load` they may still be arriving,
    // and a page read in the fallback faces wraps its lede and its line under
    // the podium other than the page a reader sees, which is the one the rule
    // is about (CI read /races/1950/6's static page 62 px taller that way).
    const settled = async (target, root) => {
      await target.evaluate(() => document.fonts.ready)
      return target.evaluate(readLead, root)
    }
    const readLead = (root) => {
      const main = document.querySelector(root)
      const clean = (node) => node.textContent.replace(/\s+/g, ' ').trim()
      const sheets = main.querySelector('details.session-sheets')
      const classification = [...main.querySelectorAll('h2')].find((h) => clean(h).startsWith('Classification'))
      const table = classification?.closest('section')?.querySelector('table')
      // The podium where the race draws one, which stands where the tiles
      // stood (VD-108), or the strip.
      const tiles = main.querySelector('.race-podium, .stats, .fields')
      return {
        // Each block once, in document order: an h2 outside the disclosure,
        // and the disclosure by its summary.
        blocks: [...main.querySelectorAll('h2, details.session-sheets > summary')]
          .filter((n) => n.tagName === 'SUMMARY' || !n.closest('details.session-sheets'))
          .map(clean),
        heading: classification ? classification.getBoundingClientRect().top + window.scrollY : null,
        headingEnd: classification ? classification.getBoundingClientRect().bottom + window.scrollY : null,
        tilesEnd: tiles ? tiles.getBoundingClientRect().bottom + window.scrollY : null,
        rows: table ? table.querySelectorAll('tbody tr').length : 0,
        sheetsOpen: sheets ? sheets.open : null,
        sheetTables: sheets ? sheets.querySelectorAll('table').length : 0,
        // The two halves' blocks are the same shape: the outline's slot a
        // block of the page beside the sections (VD-84), and the disclosure
        // the child of a section of its own, neither folded into a
        // neighbour's by prerender.js's sectioned().
        shape: [
          main.querySelector('.slot')?.parentElement?.matches('.page') ?? null,
          sheets?.parentElement?.matches('section.section') ?? null,
        ],
      }
    }
    // Every block named here is on the page, in this order; either strip of
    // photographs may be absent, since not every race has a car pictured or
    // a Commons category of its own (PD-64).
    const optional = new Set([RACE_PHOTOGRAPHS_TITLE, RACE_CARS_TITLE])
    const inOrder = (blocks, names) => {
      const at = names.map((name) => blocks.findIndex((b) => b.startsWith(name)))
      const held = at.filter((i) => i >= 0)
      return at.every((i, k) => i >= 0 || optional.has(names[k])) && held.every((i, k) => k === 0 || i > held[k - 1])
    }
    const run = db
      .prepare(
        `SELECT r.year, r.round, r.name_used,
                (SELECT COUNT(DISTINCT p.session) FROM practice p WHERE p.race_id = r.id) AS sheets
           FROM races r
          WHERE r.status = 'completed'
            AND EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = r.id)
            AND EXISTS (SELECT 1 FROM pit_stops s WHERE s.race_id = r.id)
            AND EXISTS (SELECT 1 FROM practice p WHERE p.race_id = r.id)
            AND EXISTS (SELECT 1 FROM sessions x WHERE x.race_id = r.id)
          ORDER BY r.year DESC, r.round DESC LIMIT 1`,
      )
      .get()
    if (!run) {
      fail('no completed race with qualifying, pit stops, practice and a timetable to read the order on')
      return
    }
    const route = `/races/${run.year}/${run.round}`
    const order = ['Classification', 'Qualifying', 'Pit stops', 'Practice sessions', 'Timetable', RACE_PHOTOGRAPHS_TITLE, RACE_CARS_TITLE]
    await go(route, run.name_used)
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.evaluate(() => window.scrollTo(0, 0))
    const app = await settled(page, '#root main')
    await page.setViewportSize({ width: 1280, height: 900 })
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
    const served = await settled(plain, '#prerendered')
    await noJs.close()
    for (const [half, got] of [['the app', app], ['the static page', served]]) {
      truthy(
        inOrder(got.blocks, order),
        `${route}, ${half}: ${order.join(' → ')} — ${got.blocks.join(' · ')}`,
      )
      truthy(got.rows > 0, `${half}: the classification under that heading has rows`)
      is(got.sheetsOpen, false, `${half}: the practice sheets are behind a closed disclosure`)
      is(got.sheetTables, run.sheets, `${half}: with all ${run.sheets} of their tables inside it`)
      is(got.shape.join(' '), 'true true', `${half}: the outline's slot is a block of the page, and the disclosure sits in a section of its own`)
    }
    // Eight rows while the tiles sat in the column beside the outline
    // (PD-57), four once version A put the outline beside the header and
    // the tiles full width under both (DP-11, VD-84). The podium where the
    // tiles stood (VD-108) is the result, and the first screen keeps the
    // classification's heading, whole, under it, not its rows, on every
    // page that draws the podium [D-68]: so it is measured here on this
    // route and on the pages whose openings are the longest, not on this
    // one alone, which is how 199 pages came to be over the line unseen.
    // The longest are read off the static pages the build wrote: most
    // blocks above the classification first - a section, a nav, a note -
    // then most text, the two that set the opening's height, since the
    // header beside the outline and the podium are the same height on
    // every page. Measured on all 1,150 podium pages on #1330's branch, the
    // tallest 22 were the first 22 by this order, at 899.95 px.
    const opening = (year, round) => {
      const html = readFileSync(join(web, 'dist', 'races', String(year), String(round), 'index.html'), 'utf8')
      const above = html.slice(html.indexOf('<article'), html.indexOf('id="classification"'))
      return {
        podium: above.includes('class="race-podium"'),
        blocks: (above.match(/<(?:section|nav)\b|class="note-box"|class="note\b/g) ?? []).length,
        text: above.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').length,
      }
    }
    const longest = db
      .prepare(`SELECT year, round, name_used FROM races WHERE status = 'completed' ORDER BY year, round`)
      .all()
      .map((r) => ({ ...r, ...opening(r.year, r.round) }))
      .filter((r) => r.podium)
      .sort((a, b) => b.blocks - a.blocks || b.text - a.text)
      .slice(0, 4)
    truthy(longest.length === 4, `four podium pages to measure the longest openings on — ${longest.map((r) => `${r.year}/${r.round}`).join(', ')}`)
    const measured = [[route, app, served]]
    for (const r of longest) {
      const there = `/races/${r.year}/${r.round}`
      if (there === route) continue
      await go(there, r.name_used)
      await page.setViewportSize({ width: 1440, height: 900 })
      await page.evaluate(() => window.scrollTo(0, 0))
      const inApp = await settled(page, '#root main')
      await page.setViewportSize({ width: 1280, height: 900 })
      const quiet = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
      const still = await quiet.newPage()
      await still.goto(`${BASE}${there}`, { waitUntil: 'load' })
      measured.push([there, inApp, await settled(still, '#prerendered')])
      await quiet.close()
    }
    for (const [there, inApp, inStatic] of measured) {
      for (const [half, got] of [['the app', inApp], ['the static page', inStatic]]) {
        truthy(
          got.heading !== null && got.tilesEnd !== null && got.heading > got.tilesEnd && got.headingEnd <= 900,
          `${there}, ${half}: the classification heading is under the podium, or the tiles where there is none, and wholly inside the first 900 px at 1440 — from ${Math.round(got.heading)} to ${Math.round(got.headingEnd)}, the block above ending at ${Math.round(got.tilesEnd)}`,
        )
      }
    }

    // A round not yet run: the timetable is what there is to lead with.
    const unrun = db
      .prepare(
        `SELECT r.year, r.round FROM races r WHERE r.status = 'scheduled'
            AND EXISTS (SELECT 1 FROM sessions x WHERE x.race_id = r.id)
          ORDER BY r.year, r.round LIMIT 1`,
      )
      .get()
    if (unrun) {
      const html = await (await fetch(`${BASE}/races/${unrun.year}/${unrun.round}`)).text()
      // An h2 may carry the id the page's On this page strip links (IA-30).
      const first = html.match(/<h2\b[^>]*>([^<]*)/)?.[1]
      is(first, 'Timetable', `/races/${unrun.year}/${unrun.round}: the static page of a round not yet run leads with its timetable`)
      await go(`/races/${unrun.year}/${unrun.round}`, 'Grand Prix')
      is(
        (await page.$eval('#root main h2', (h) => h.textContent.trim()).catch(() => null))?.startsWith('Timetable'),
        true,
        'and so does the app',
      )
    } else pass('no round is scheduled with a timetable, so there is none to lead with')
  })

  /*
   * VD-131 (ruled 2026-11-18 on #1330): a race's recorded disagreements
   * follow its classification, closed to the box's one-line heading, and a
   * line above the table says how many and links to the box. Open above the
   * table, the box ran 366 to 1,702 px on 44 race pages and put the
   * classification's heading on the second screen. Read on the race with the
   * most open rows, in both halves at 1440 x 900, and on one with none.
   */
  await section('/races  (the disagreements follow the classification, closed: VD-131)', async () => {
    const disputed = db
      .prepare(
        `SELECT r.year, r.round, r.name_used, COUNT(*) AS n,
                (SELECT COUNT(*) FROM race_entries e WHERE e.race_id = r.id) AS entries
           FROM discrepancies d
           JOIN races r ON d.subject = CAST(r.year AS TEXT) || ' round ' || CAST(r.round AS TEXT)
          WHERE d.status = 'open'
            AND EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id)
          GROUP BY r.id
          ORDER BY n DESC, r.year, r.round LIMIT 1`,
      )
      .get()
    if (!disputed) {
      fail('no race with an open disagreement and a classification to read the fold on')
      return
    }
    const route = `/races/${disputed.year}/${disputed.round}`
    const readFold = ([root, id]) => {
      const main = document.querySelector(root)
      const clean = (node) => (node ? node.textContent.replace(/\s+/g, ' ').trim() : null)
      const pointer = main.querySelector('.page > p.disagreement-pointer')
      const box = main.querySelector(`.page > aside.disagreement#${id}`)
      const details = box?.querySelector(':scope > details')
      const heading = [...main.querySelectorAll('h2')].find((h) => clean(h).startsWith('Classification'))
      const classification = heading?.closest('section')
      const tiles = main.querySelector('.race-podium, .stats, .fields')
      const after = (a, b) => Boolean(a && b && a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)
      return {
        pointer: clean(pointer),
        // Its lines: one at 1440, under the measure, where a line is its
        // computed line-height.
        pointerLines: pointer ? Math.round(pointer.getBoundingClientRect().height / Number.parseFloat(getComputedStyle(pointer).lineHeight)) : null,
        href: pointer?.querySelector('a')?.getAttribute('href') ?? null,
        boxes: main.querySelectorAll('aside.disagreement').length,
        summary: clean(details?.querySelector(':scope > summary > h2')),
        open: details ? details.open : null,
        rows: details ? details.querySelectorAll('dl > div').length : 0,
        boxHeight: box ? box.getBoundingClientRect().height : null,
        order: [after(pointer, classification), after(classification, box)],
        heading: heading ? heading.getBoundingClientRect().top + window.scrollY : null,
        tilesEnd: tiles ? tiles.getBoundingClientRect().bottom + window.scrollY : null,
      }
    }
    const headingText = openHeading('this race', disputed.n)
    await go(route, disputed.name_used)
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.evaluate(() => window.scrollTo(0, 0))
    const app = await page.evaluate(readFold, ['#root main', FOLDED_ID])
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
    const served = await plain.evaluate(readFold, ['#prerendered', FOLDED_ID])
    await noJs.close()
    for (const [half, got] of [['the app', app], ['the static page', served]]) {
      is(got.pointer, `${headingText}: ${POINTER_LINK}.`, `${route}, ${half}: the line above the classification gives the box's count`)
      is(got.href, `#${FOLDED_ID}`, `${half}: and links to the box`)
      is(got.pointerLines, 1, `${half}: on one line at 1440`)
      is(got.boxes, 1, `${half}: one box`)
      is(got.summary, headingText, `${half}: whose heading is the line's count, in its summary`)
      is(got.open, false, `${half}: closed`)
      is(got.rows, disputed.n, `${half}: with all ${disputed.n} readings in it`)
      truthy(got.boxHeight !== null && got.boxHeight < 100, `${half}: the closed box is one line in its frame — ${got.boxHeight === null ? 'none' : `${Math.round(got.boxHeight)} px`}`)
      is(got.order.join(' '), 'true true', `${half}: the line is above the classification and the box under it`)
      truthy(
        got.heading !== null && got.tilesEnd !== null && got.heading > got.tilesEnd && got.heading < 900,
        `${half}: the classification heading is under the podium, or the tiles where there is none, and inside the first 900 px at 1440 — at ${Math.round(got.heading)}, the block above ending at ${Math.round(got.tilesEnd)}`,
      )
    }
    // Following the line opens the box, and brings it into view.
    await page.click('#root main p.disagreement-pointer a')
    const opened = await page.evaluate((id) => {
      const box = document.getElementById(id)
      const at = box?.getBoundingClientRect()
      return { open: box?.querySelector(':scope > details')?.open ?? null, inView: Boolean(at && at.top < window.innerHeight && at.bottom > 0) }
    }, FOLDED_ID)
    is(opened.open, true, 'the app: following the line opens the box')
    is(opened.inView, true, 'and the box is on the screen')
    await page.setViewportSize({ width: 1280, height: 900 })

    // A race with a shared drive as well: the note stands between the line
    // and the table, and stands clear of the line (1957/5 had them touching).
    const shared = db
      .prepare(
        `SELECT r.year, r.round, r.name_used FROM races r
          WHERE EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id AND e.shared_drive = 1)
            AND EXISTS (SELECT 1 FROM discrepancies d
                         WHERE d.status = 'open' AND d.subject = CAST(r.year AS TEXT) || ' round ' || CAST(r.round AS TEXT))
            AND (SELECT COUNT(*) FROM race_entries e WHERE e.race_id = r.id) <> ?
          ORDER BY r.year, r.round LIMIT 1`,
      )
      .get(disputed.entries)
    if (shared) {
      const sharedRoute = `/races/${shared.year}/${shared.round}`
      const readGap = (root) => {
        const pointer = document.querySelector(`${root} .page > p.disagreement-pointer`)
        const next = pointer?.nextElementSibling
        return next?.matches('.note-box') ? next.getBoundingClientRect().top - pointer.getBoundingClientRect().bottom : null
      }
      await go(sharedRoute, shared.name_used)
      const appGap = await page.evaluate(readGap, '#root main')
      const quietContext = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1280, height: 900 } })
      const quietPage = await quietContext.newPage()
      await quietPage.goto(`${BASE}${sharedRoute}`, { waitUntil: 'load' })
      const staticGap = await quietPage.evaluate(readGap, '#prerendered')
      await quietContext.close()
      for (const [half, gap] of [['the app', appGap], ['the static page', staticGap]]) {
        truthy(gap !== null && gap >= 8, `${sharedRoute}, ${half}: the shared-drive note follows the line and stands clear of it (${gap === null ? 'no note after the line' : `${Math.round(gap)} px`})`)
      }
    } else pass('no race of another field size has both a shared drive and an open disagreement')

    // A race with none recorded has neither the line nor the box, in either
    // half. One of another field size: the app, moving between two race
    // pages with as many entries, keeps a narrow table marked as fitting its
    // box (IX-51 #1413), which the width sweep after this section would read.
    const quiet = db
      .prepare(
        `SELECT r.year, r.round, r.name_used FROM races r
          WHERE EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id)
            AND NOT EXISTS (SELECT 1 FROM discrepancies d
                             WHERE d.status = 'open' AND d.subject = CAST(r.year AS TEXT) || ' round ' || CAST(r.round AS TEXT))
            AND (SELECT COUNT(*) FROM race_entries e WHERE e.race_id = r.id) <> ?
          ORDER BY r.year DESC, r.round DESC LIMIT 1`,
      )
      .get(disputed.entries)
    const plainRoute = `/races/${quiet.year}/${quiet.round}`
    const html = await (await fetch(`${BASE}${plainRoute}`)).text()
    truthy(!html.includes('disagreement-pointer') && !html.includes('<aside class="disagreement"'), `${plainRoute}: the static page of a race with none recorded has neither`)
    await go(plainRoute, quiet.name_used)
    is(await page.$$eval('#root main .disagreement-pointer, #root main aside.disagreement', (n) => n.length), 0, 'and nor does the app')
  })

  /*
   * PD-58: a season or constructor page leads with its chart. VD-33 put the
   * photograph strip straight after the tiles on every one of them, 680 px
   * of it at 1440, and that is what pushed *Wins by season* and the title
   * race off the first screen. The chart is now drawn inside 900 px at 1440,
   * under the tiles or - since VD-53 - beside them, and both halves put the rest
   * in one order: the main table, then the long lists, then the photographs
   * (VD-83).
   * A season with a round still to run reads its next round and calendar
   * before standings that are not final; a concluded one, who won first.
   * The static page draws the chart too (VD-73), so both halves are held to
   * the drawing and the order.
   */
  await section('/seasons and /constructors  (the chart leads, the photographs follow)', async () => {
    const readLead = ([root, chart]) => {
      const main = document.querySelector(root)
      const clean = (node) => node.textContent.replace(/\s+/g, ' ').trim()
      const top = (node) => (node ? node.getBoundingClientRect().top + window.scrollY : null)
      const heading = [...main.querySelectorAll('h2')].find((h) => clean(h).startsWith(chart))
      const tiles = main.querySelector('.stats, .fields')
      return {
        blocks: [...main.querySelectorAll('h2')].map(clean),
        heading: top(heading),
        // The plot, which is the labelled svg: a line chart's legend keys
        // come first and are svgs too, aria-hidden and 8 px tall.
        drawing: top(heading?.closest('section')?.querySelector('svg[role="img"][aria-label]')),
        tilesEnd: tiles ? tiles.getBoundingClientRect().bottom + window.scrollY : null,
        // In the opening slot beside the header (VD-84).
        beside: !!heading && heading.closest('section').matches('.page > .slot') && heading.closest('section').getBoundingClientRect().left > main.querySelector('.page > header').getBoundingClientRect().right,
      }
    }
    // Every block named is on the page, in this order, except the optional
    // ones, which may be absent but are in order where present.
    const inOrder = (blocks, names, optional = new Set()) => {
      const at = names.map((name) => blocks.findIndex((b) => b.startsWith(name)))
      const held = at.filter((i) => i >= 0)
      return at.every((i, k) => i >= 0 || optional.has(names[k])) && held.every((i, k) => k === 0 || i > held[k - 1])
    }
    const bothHalves = async (route, wait, chart) => {
      await go(route, wait)
      await page.setViewportSize({ width: 1440, height: 900 })
      await page.evaluate(() => window.scrollTo(0, 0))
      const app = await page.evaluate(readLead, ['#root main', chart])
      await page.setViewportSize({ width: 1280, height: 900 })
      const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
      const plain = await noJs.newPage()
      await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      const served = await plain.evaluate(readLead, ['#prerendered', chart])
      await noJs.close()
      return { app, served }
    }
    // The drawing itself, not only its heading, is inside the first screen -
    // on the season being run as well, whose two sentences under the tiles
    // put its plot at 906 until VD-53 moved the chart beside them, and the
    // opening slot (VD-84) beside the header.
    const leads = (route, chart, got) =>
      truthy(
        got.heading !== null && got.drawing !== null && (got.heading > got.tilesEnd || got.beside) && got.drawing < 900,
        `${route}: “${chart}” is under the tiles or beside the header, and drawn inside the first 900 px at 1440 — heading at ${Math.round(got.heading)}, drawing at ${Math.round(got.drawing)}, the tiles ending at ${Math.round(got.tilesEnd)}`,
      )
    const checkOrder = (route, got, order, optional) => {
      truthy(inOrder(got.app.blocks, order, optional), `${route}, the app: ${order.join(' → ')} — ${got.app.blocks.join(' · ')}`)
      truthy(inOrder(got.served.blocks, order, optional), `${route}, the static page: ${order.join(' → ')} — ${got.served.blocks.join(' · ')}`)
    }

    // The constructor with the most titles that has photographs to show.
    const team = db
      .prepare('SELECT id, name FROM constructors WHERE constructors_titles > 0 ORDER BY constructors_titles DESC, id')
      .all()
      .find((c) => db.prepare(CONSTRUCTOR_IMAGES).all(c.id).some(canShow))
    if (team) {
      const route = `/constructors/${team.id}`
      const got = await bothHalves(route, team.name, 'Wins by season')
      leads(route, 'Wins by season', got.app)
      leads(`${route} (static)`, 'Wins by season', got.served)
      checkOrder(route, got, ['Wins by season', 'Season by season', 'Every win', 'Cars built', 'Photographs'])
    } else fail('no constructor with a title has photographs to read the order on')

    // A concluded season with photographs: who won, then the calendar.
    const done = db
      .prepare(
        `SELECT s.year FROM seasons s
          WHERE s.drivers_champion IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM races r WHERE r.year = s.year AND r.status = 'scheduled')
          ORDER BY s.year DESC`,
      )
      .all()
      .find((s) => db.prepare(SEASON_IMAGES).all(s.year).some(canShow))
    if (done) {
      const route = `/seasons/${done.year}`
      const got = await bothHalves(route, String(done.year), titleHeading(false))
      leads(route, titleHeading(false), got.app)
      leads(`${route} (static)`, titleHeading(false), got.served)
      checkOrder(
        route,
        got,
        [
          titleHeading(false),
          standingsHeading("Drivers'", false),
          standingsHeading("Constructors'", false),
          'The calendar',
          'On the grid',
          'Who entered',
          'Photographs',
        ],
        new Set(['On the grid']),
      )
    } else fail('no concluded season has photographs to read the order on')

    // The season being run, if a round of it is still to come: the next
    // round and the calendar before the standings.
    const live = db
      .prepare(
        `SELECT s.year FROM seasons s
          WHERE s.year = ${CURRENT_SEASON_SQL}
            AND EXISTS (SELECT 1 FROM races r WHERE r.year = s.year AND r.status = 'scheduled')
            AND EXISTS (SELECT 1 FROM races r WHERE r.year = s.year AND r.status = 'completed')`,
      )
      .get()?.year
    if (live) {
      const route = `/seasons/${live}`
      const got = await bothHalves(route, String(live), titleHeading(true))
      leads(route, titleHeading(true), got.app)
      leads(`${route} (static)`, titleHeading(true), got.served)
      checkOrder(
        route,
        got,
        [
          titleHeading(true),
          NEXT_HEADING,
          WON_HERE_HEADING,
          'The calendar',
          "Drivers' standings",
          "Constructors' standings",
          'On the grid',
          'Who entered',
          'Photographs',
        ],
        new Set(['On the grid', 'Photographs']),
      )
    } else pass('no season is part-run, so there is no next round to lead the calendar')
  })

  await section('Lead figures  (the plot before its method: VD-67, VD-80)', async () => {
    // A figure that leads a page opens on its plot, under the heading that
    // names it, then its method note. Above the plot, Fangio's note was
    // 217 px over a 210 px plot at 400, which is a phone's first screen given
    // to prose; a bold title of its own above that was a second name (VD-80).
    // Held at 1440, 400, the 375 phone width and the 320 reflow width: the
    // plot starts within 40 px of the box top, there is no caption title, and
    // the note is still on the page, under the plot and named as the figure's
    // description.
    const readFigure = (heading) => {
      const clean = (node) => node.textContent.replace(/\s+/g, ' ').trim()
      const section = [...document.querySelectorAll('#root main h2')].find((h) => clean(h).startsWith(heading))?.closest('section')
      const figure = section?.querySelector('figure.figure-lead')
      if (!figure) return null
      const box = figure.getBoundingClientRect()
      const plot = figure.querySelector('.figure-body svg[role="img"]')?.getBoundingClientRect()
      const note = figure.querySelector(':scope > p.figure-note')
      return {
        gap: plot ? plot.top - box.top : null,
        caption: figure.querySelector('figcaption')?.textContent.trim() ?? '',
        name: figure.getAttribute('aria-label') ?? '',
        note: note ? clean(note) : '',
        below: plot && note ? note.getBoundingClientRect().top >= plot.bottom : false,
        described: !!note && figure.getAttribute('aria-describedby') === note.id,
      }
    }
    const team = db.prepare("SELECT name FROM constructors WHERE id = 'ferrari'").get().name
    const fangio = db.prepare("SELECT full_name FROM drivers WHERE id = 'fangio'").get().full_name
    const cases = [
      ['/drivers/fangio', fangio, 'Where each championship finished'],
      ['/seasons/1976', '1976', titleHeading(false)],
      ['/constructors/ferrari', team, 'Wins by season'],
    ]
    for (const [route, wait, heading] of cases) {
      await go(route, wait)
      for (const width of [1440, 400, 375, 320]) {
        await page.setViewportSize({ width, height: 900 })
        await settle()
        const got = await page.evaluate(readFigure, heading)
        if (!got) {
          fail(`${route} at ${width}: “${heading}” has no lead figure`)
          continue
        }
        truthy(
          got.gap !== null && got.gap <= 40,
          `${route} at ${width}: the plot starts ${Math.round(got.gap)} px into its box, within 40`,
        )
        truthy(got.caption === '' && got.name === heading, `${route} at ${width}: no caption title, and the figure is named “${got.name}” for its heading`)
        truthy(got.note.length > 0 && got.below && got.described, `${route} at ${width}: the method note is under the plot and describes the figure`)
      }
      await page.setViewportSize({ width: 1280, height: 900 })
    }
  })

  /*
   * docs/design-system.md section 8, test 6: one figure grammar (VD-80). On
   * every route here, in both halves, each figure is named for the heading
   * above it and carries no caption title of its own; its note follows the
   * plot, is 50 words at most, and is the figure's description in the app.
   * conventions.mjs holds the source and every note builder at its longest;
   * this holds what reaches the page, including the notes written inline.
   */
  await section('One figure grammar  (the heading names it; the note under the plot, 50 words at most: VD-80)', async () => {
    const readFigures = (root) => {
      const main = typeof root === 'string' ? document.querySelector(root) : root
      const name = (h) => {
        const copy = h.cloneNode(true)
        for (const extra of copy.querySelectorAll('.count, .faint')) extra.remove()
        return copy.textContent.replace(/\s+/g, ' ').trim()
      }
      const headings = [...(main?.querySelectorAll('h2, h3') ?? [])]
      return [...(main?.querySelectorAll('figure.figure') ?? [])].map((figure) => {
        // The heading nearest above the figure in the document.
        const above = headings.filter((h) => h.compareDocumentPosition(figure) & Node.DOCUMENT_POSITION_FOLLOWING).pop()
        const note = figure.querySelector(':scope > p.figure-note')
        const body = figure.querySelector(':scope > .figure-body')
        return {
          heading: above ? name(above) : '',
          label: figure.getAttribute('aria-label') ?? '',
          caption: figure.querySelectorAll(':scope > figcaption, :scope > b, :scope > strong').length,
          note: note ? note.textContent.replace(/\s+/g, ' ').trim() : '',
          after: !body || !note || Boolean(body.compareDocumentPosition(note) & Node.DOCUMENT_POSITION_FOLLOWING),
          described: !note || !figure.hasAttribute('aria-describedby') || figure.getAttribute('aria-describedby') === note.id,
        }
      })
    }
    const ROUTES = [
      '/',
      '/drivers/hamilton',
      '/drivers/g-hill',
      '/constructors/ferrari',
      '/seasons/1976',
      '/races/1955/1',
      '/races/1994/5',
      '/races/2024/21',
      '/records',
      '/data/quality',
    ]
    const wrong = []
    let figures = 0
    for (const route of ROUTES) {
      const html = await (await fetch(`${BASE}${route}`)).text()
      await go(route)
      await page.waitForSelector('#root main figure.figure', { timeout: 5000 }).catch(() => null)
      const app = await page.evaluate(readFigures, '#root main')
      const served = await page.evaluate(
        `(${readFigures.toString()})(new DOMParser().parseFromString(${JSON.stringify(html)}, 'text/html').querySelector('#prerendered main'))`,
      )
      for (const [half, list] of [['app', app], ['static', served]]) {
        for (const f of list) {
          figures += 1
          const words = f.note ? f.note.split(' ').length : 0
          const at = `${route} (${half}) under “${f.heading}”`
          if (f.caption) wrong.push(`${at}: a caption title`)
          if (f.label !== f.heading) wrong.push(`${at}: named “${f.label}”, not for its heading`)
          if (!f.note) wrong.push(`${at}: no note`)
          else if (words > 50) wrong.push(`${at}: a note of ${words} words`)
          if (!f.after) wrong.push(`${at}: the note is above the plot`)
          if (!f.described) wrong.push(`${at}: the note is not the figure's description`)
        }
      }
      if (app.length === 0) wrong.push(`${route}: the app draws no figure`)
    }
    if (wrong.length === 0) pass(`all ${figures} figures on ${ROUTES.length} routes, both halves, follow the one grammar`)
    for (const message of wrong.slice(0, 8)) fail(message)
    if (wrong.length > 8) fail(`…and ${wrong.length - 8} more`)
  })

  await section('The opening slot  (beside the header from 1180 px, after the tiles below: VD-84, DP-09, DP-11)', async () => {
    // Version A's opening (§3, Opening slot): from 1180 px (--bp-desktop)
    // the header takes seven columns and one picture of the page's subject
    // the other five - the lead chart on a driver's, a team's and a season's
    // page, a circuit's current layout (VD-74), a race's outline (DP-11), a
    // car's photograph, and on home a race's outline (VD-92). The band is as tall as the taller side, and the tile
    // strip runs the full width under both. Below 1180 the slot follows the
    // tiles in one column; a race writes it after its classification, so the
    // table never shares its width (IX-45) and a phone reads the result
    // first. The markup is one order at every width - heading, tiles, the
    // picture - and only the grid lifts the slot, so a screen reader and the
    // Tab key keep it. A page with nothing for the slot keeps its tiles the
    // width of the page.
    const readOpening = (root) => {
      const article = document.querySelector(`${root} .page`)
      const box = (node) => {
        if (!node) return null
        const b = node.getBoundingClientRect()
        return { top: b.top + window.scrollY, bottom: b.bottom + window.scrollY, left: b.left, right: b.right, width: b.width }
      }
      const slot = article.querySelector(':scope > .slot')
      const tiles = article.querySelector(':scope > header + section.section')
      const before = slot?.previousElementSibling
      // The strip's last row of tiles, and the blank after its last tile; on
      // a race page that draws its podium, the slabs, which stand where the
      // strip stood (VD-108); on home, the season plate, which stands where
      // its strip did (VD-109) - and only where the section has no strip, as
      // a concluded season's plate stands above its own.
      const strip = tiles?.querySelector('.stats:not(.season-plate-more .stats), .race-podium') ?? tiles?.querySelector('.season-plate')
      const cells = [...(strip?.querySelectorAll(':scope > div, :scope > .race-slabs > li') ?? [])].map((tile) => tile.getBoundingClientRect())
      const lastTop = cells.length ? Math.max(...cells.map((b) => Math.round(b.top))) : null
      const lastRow = cells.filter((b) => Math.round(b.top) === lastTop)
      return {
        slot: box(slot),
        // Kept to the band (home's, the homepage flow review): not drawn
        // below 1180, where it would name its race a second time.
        band: slot?.classList.contains('slot-band') ?? false,
        shown: slot ? slot.getClientRects().length > 0 : false,
        header: box(article.querySelector(':scope > header')),
        heading: box(article.querySelector(':scope > header h1')),
        tileSection: box(tiles),
        tiles: box(strip),
        // What else the markup put in the tiles' section: only a season's
        // notes belong there (Season.jsx), and the static page once wrote a
        // car's story and a circuit's characteristics there, so the picture
        // fell below them before the handover and above them after it.
        // Home's holds its plate and the line of counts under it (VD-109).
        extra: tiles ? [...tiles.children].filter((n) => n !== strip && !n.contains(strip) && !n.matches('p.db-line')).length : 0,
        lastRow: lastRow.map((b) => b.width),
        blank: strip && lastRow.length ? strip.getBoundingClientRect().right - Math.max(...lastRow.map((b) => b.right)) : 0,
        plot: box(slot?.querySelector('svg[role="img"][aria-label]')),
        // What the markup puts the slot after: the tiles, or a race's result.
        after: before === tiles ? 'tiles' : (before?.querySelector(':scope > h2')?.textContent.trim().split(/\s/)[0] ?? before?.tagName ?? null),
        before: box(before),
        // A split is a grid of sections, and its first one is what stands clear.
        next: box(slot?.nextElementSibling?.matches('.split') ? slot.nextElementSibling.firstElementChild : slot?.nextElementSibling),
        // Placed across both columns (a disagreement is narrower than the
        // page by its own max-width, so it is the placement that is read).
        spans: !slot?.nextElementSibling || getComputedStyle(slot.nextElementSibling).gridColumn === '1 / -1',
        page: box(article),
      }
    }
    const live = db
      .prepare(
        `SELECT s.year FROM seasons s
          WHERE s.year = ${CURRENT_SEASON_SQL}
            AND (SELECT COUNT(*) FROM races r WHERE r.year = s.year AND r.status = 'completed') > 1`,
      )
      .get()?.year
    const race = db
      .prepare("SELECT year, round, name_used FROM races WHERE status = 'completed' AND f1db_layout_id IS NOT NULL ORDER BY year DESC, round DESC LIMIT 1")
      .get()
    const name = (table, id, column = 'name') => db.prepare(`SELECT ${column} FROM ${table} WHERE id = ?`).get(id)[column]
    const single = db
      .prepare(
        `SELECT c.id, c.name FROM circuits c
          WHERE (SELECT COUNT(*) FROM circuit_outlines o WHERE o.circuit_id = c.id) = 1
            AND NOT EXISTS (SELECT 1 FROM circuit_layouts l WHERE l.circuit_id = c.id)
          ORDER BY c.id`,
      )
      .all()
      .find((c) => !db.prepare(CIRCUIT_PHOTOGRAPH).all(c.id).some(canShow))
    // [route, the heading to wait for, what fills the slot, what the slot
    // follows in the markup, whether the static page draws it too]
    const cases = [
      ['/drivers/fangio', name('drivers', 'fangio', 'full_name'), 'chart', 'tiles', true],
      // A recorded disagreement is the block straight after the chart; and
      // 61 seasons, near the most the slot can draw (SLOT_MARKS).
      ['/constructors/mclaren', name('constructors', 'mclaren'), 'chart', 'tiles', true],
      ['/seasons/1976', '1976', 'chart', 'tiles', true],
      ...(live ? [[`/seasons/${live}`, String(live), 'chart', 'tiles', true]] : []),
      [`/races/${race.year}/${race.round}`, race.name_used, 'outline', 'Classification', true],
      // Silverstone keeps its photograph in the header beside the outline.
      ['/circuits/silverstone', name('circuits', 'silverstone'), 'outline', 'tiles', true],
      // One drawing, no timeline and no photograph: the slot's card carries
      // the rule, and there is no layouts section below.
      [`/circuits/${single.id}`, single.name, 'outline', 'tiles', true],
      ['/cars/lotus-72', name('cars', 'lotus-72', 'full_name'), 'photograph', 'tiles', true],
      // Home (VD-92): a race's outline, written after the season plate
      // (VD-109), which stands where the tiles' strip did, and kept to the
      // band: below 1180 it is not drawn (the homepage flow review).
      // With the champion's band (round two) home has no slot.
      ...(homeBandNow() ? [] : [['/', NAMES.home().headline, 'outline', 'tiles', true]]),
    ]
    const FILLS = { chart: 'svg[role="img"]', outline: '.outline-card svg.outline', photograph: 'figure.photo img' }
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    for (const [route, wait, fill, after, both] of cases) {
      await go(route, wait)
      truthy(
        await page.$(`#root main .page > .slot ${FILLS[fill]}`),
        `${route}: the slot holds the ${fill}`,
      )
      if (both) await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      for (const width of [1440, 1180, 1179, 1024, 400]) {
        await page.setViewportSize({ width, height: 900 })
        await settle()
        const halves = [['the app', await page.evaluate(readOpening, '#root main')]]
        if (both && (width === 1440 || width === 1024)) {
          await plain.setViewportSize({ width, height: 900 })
          halves.push(['the static page', await plain.evaluate(readOpening, '#prerendered main')])
        }
        for (const [half, got] of halves) {
          const at = `${route} at ${width}, ${half}`
          if (!got.slot || !got.tiles) {
            fail(`${at}: no slot after a tile strip`)
            continue
          }
          is(got.after, after, `${at}: the slot follows the ${after === 'tiles' ? 'tiles' : `${after} section`} in the document`)
          if (fill !== 'chart') is(got.extra, 0, `${at}: the tiles' section holds the strip alone, so the slot follows the strip itself`)
          if (width >= 1180) {
            truthy(
              got.slot.left >= got.header.right + 23 && Math.abs(got.slot.right - got.page.right) <= 1 && got.slot.top <= got.heading.bottom,
              `${at}: the slot is beside the header, level with the heading, to the page's right edge — its box at ${Math.round(got.slot.left)}–${Math.round(got.slot.right)}, ${Math.round(got.slot.top)}; the header ending at ${Math.round(got.header.right)}`,
            )
            truthy(
              got.tileSection.top >= Math.max(got.header.bottom, got.slot.bottom) + 24 && Math.abs(got.tiles.width - got.page.width) <= 1,
              `${at}: the tiles run the full width under both — at ${Math.round(got.tileSection.top)}, ${Math.round(got.tiles.width)} of ${Math.round(got.page.width)} px; the band ending at ${Math.round(Math.max(got.header.bottom, got.slot.bottom))}`,
            )
            if (fill === 'chart') truthy(got.plot && got.plot.bottom <= 900, `${at}: the plot is drawn inside the first 900 px, ending at ${got.plot ? Math.round(got.plot.bottom) : 'nowhere'}`)
            truthy(
              !got.next || (got.spans && got.next.top >= got.before.bottom + 24),
              `${at}: the block after the slot spans the page and starts clear under the block before it — at ${got.next ? Math.round(got.next.top) : 'none'}, that one ending at ${Math.round(got.before.bottom)}`,
            )
            // Nine tiles fit a row at 1440. The blank closing its last row
            // takes no more than a tile's share of that row, so the tiles
            // there keep room for their notes, and no tile spreads across
            // the strip.
            truthy(
              got.lastRow.length > 0 && got.lastRow.every((w) => w >= got.blank && w <= 0.8 * got.tiles.width),
              `${at}: the strip's last row (${got.lastRow.map(Math.round).join(', ')} px) is wider tile by tile than the blank after it (${Math.round(got.blank)}) and spans no row alone (${Math.round(got.tiles.width)})`,
            )
          } else if (got.band) {
            truthy(!got.shown, `${at}: the slot is kept to the band, and not drawn below 1180`)
          } else {
            truthy(
              got.slot.top >= got.before.bottom && Math.abs(got.slot.left - got.tiles.left) <= 1,
              `${at}: the slot follows in one column — at ${Math.round(got.slot.top)}, the block before it ending at ${Math.round(got.before.bottom)}`,
            )
          }
        }
      }
    }
    // The circuit with one drawing and no timeline: the drawing leads in the
    // slot and is the whole of what there is to draw, so there is no layouts
    // section under it. CD-62: the sentence about the OpenStreetMap trace is
    // not on the card, since no page draws one, and the caption credits the
    // drawing in both halves.
    {
      const route = `/circuits/${single.id}`
      await go(route, single.name)
      await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      for (const [half, tab, root] of [['the app', page, '#root main'], ['the static page', plain, '#prerendered main']]) {
        const got = await tab.evaluate(
          (at) => ({
            caption: document.querySelector(`${at} .page > .slot figcaption`)?.textContent ?? '',
            layouts: [...document.querySelectorAll(`${at} h2`)].some((h) => h.textContent.startsWith('Every layout raced here')),
          }),
          root,
        )
        truthy(
          got.caption.includes('drawn by Jules Roy') && !got.caption.includes(OUTLINE_RULE) && !got.layouts,
          `${route}, ${half}: one drawing leads in the slot, credited and with no word of a trace, and no layouts section follows`,
        )
      }
    }
    // Home's slot (VD-92) is the race the database says it is, in both
    // halves: the last race run, but the season's next round while it has
    // run none; whichever has no drawing gives way to the other. Read here
    // from the tables, not from openingRace(), and by its caption's words.
    // With the champion's band there is no slot to read (round two).
    if (!homeBandNow()) {
      const drawn = (status, order) =>
        db
          .prepare(
            `SELECT r.year, r.name_used, o.path IS NOT NULL AS drawn FROM races r
               LEFT JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
              WHERE r.status = '${status}'${status === 'scheduled' ? ` AND r.year = ${CURRENT_SEASON_SQL}` : ''}
              ORDER BY ${order} LIMIT 1`,
          )
          .get()
      const last = drawn('completed', 'r.year DESC, r.round DESC')
      const coming = drawn('scheduled', 'r.round')
      const runNow = db.prepare(`SELECT COUNT(*) AS n FROM races WHERE status = 'completed' AND year = ${CURRENT_SEASON_SQL}`).get().n
      const pick =
        runNow === 0 && coming?.drawn ? ['Next on the calendar', coming] : last?.drawn ? ['Last race run', last] : coming?.drawn ? ['Next on the calendar', coming] : null
      truthy(pick, '/: the database holds a drawn race for the slot')
      if (pick) {
        const words = `${pick[0]}: the ${pick[1].year} ${pick[1].name_used}`
        await go('/', NAMES.home().headline)
        await plain.goto(`${BASE}/`, { waitUntil: 'load' })
        const captions = []
        for (const [half, tab, root] of [['the app', page, '#root main'], ['the static page', plain, '#prerendered main']]) {
          // The caption's own line, before the credit under it.
          const caption = await tab.evaluate((at) => document.querySelector(`${at} .page > .slot figcaption`)?.innerText.split('\n')[0] ?? '', root)
          captions.push(caption)
          truthy(caption.startsWith(words), `/, ${half}: the slot's caption opens "${words}" — it reads "${caption.slice(0, 80)}"`)
        }
        // Whole, winner and full stop included, where there are no dates to
        // be written in two locales.
        if (pick[0] === 'Last race run') is(captions[0], captions[1], "/: the slot's caption is the same sentence in both halves")
      }
    }
    await noJs.close()
    // §7's minimum mark width: a column chart in the slot keeps every hover
    // target 6 px wide at 1180, the slot's narrowest. McLaren's 61 seasons
    // are the case nearest SLOT_MARKS; Ferrari's 77 are over it, so its chart
    // leads under the tiles at the full width and the header keeps the band.
    await go('/constructors/mclaren', name('constructors', 'mclaren'))
    await page.setViewportSize({ width: 1180, height: 900 })
    await settle()
    const targets = await page.$$eval('#root main .page > .slot svg[role="img"] g > rect[fill="transparent"]', (n) =>
      n.map((r) => r.getBoundingClientRect().width),
    )
    truthy(
      targets.length > 0 && targets.length <= SLOT_MARKS && Math.min(...targets) >= 6,
      `/constructors/mclaren at 1180: ${targets.length} columns in the slot (at most ${SLOT_MARKS}), the narrowest hover target ${targets.length ? Math.min(...targets).toFixed(1) : 'none'} px, at least 6`,
    )
    await go('/constructors/ferrari', name('constructors', 'ferrari'))
    for (const width of [1440, 1180]) {
      await page.setViewportSize({ width, height: 900 })
      await settle()
      const over = await page.evaluate(readOpening, '#root main')
      const chart = await page.evaluate(() => {
        const h = [...document.querySelectorAll('#root main h2')].find((n) => n.textContent.startsWith('Wins by season'))
        const s = h?.closest('section')
        const tiles = document.querySelector('#root main .page > header + section.section')
        return s ? { follows: s.previousElementSibling === tiles, full: Math.abs(s.getBoundingClientRect().width - tiles.getBoundingClientRect().width) <= 1 } : null
      })
      truthy(
        !over.slot && over.header.width === over.page.width && chart?.follows && chart?.full,
        `/constructors/ferrari at ${width}: ${SLOT_MARKS}+ seasons, so no slot; the header keeps the width and the chart follows the tiles at the full width`,
      )
    }
    // A note the markup puts straight after the tiles - a race not yet run
    // says so - stands a section's gap clear of the strip, in both halves.
    const unrun = db.prepare("SELECT year, round, name_used FROM races WHERE status = 'scheduled' ORDER BY year, round LIMIT 1").get()
    if (unrun) {
      const route = `/races/${unrun.year}/${unrun.round}`
      await go(route, unrun.name_used)
      const quiet = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
      const still = await quiet.newPage()
      await still.goto(`${BASE}${route}`, { waitUntil: 'load' })
      const gapAfterTiles = (root) => {
        const tiles = document.querySelector(`${root} .page > header + section.section`)
        // The On this page strip (IA-30) stands between them, where the page
        // has one, and the note is held clear of it instead.
        const above = tiles?.nextElementSibling?.matches('.on-this-page') ? tiles.nextElementSibling : tiles
        const note = above?.nextElementSibling
        return note?.matches('.note-box') ? note.getBoundingClientRect().top - above.getBoundingClientRect().bottom : null
      }
      for (const width of [1440, 400]) {
        await page.setViewportSize({ width, height: 900 })
        await still.setViewportSize({ width, height: 900 })
        await settle()
        for (const [half, gap] of [['the app', await page.evaluate(gapAfterTiles, '#root main')], ['the static page', await still.evaluate(gapAfterTiles, '#prerendered main')]]) {
          truthy(gap !== null && gap >= 24, `${route} at ${width}, ${half}: the note after the tiles stands clear of them (${gap === null ? 'no note there' : `${Math.round(gap)} px`})`)
        }
      }
      await quiet.close()
    } else pass('no round is scheduled, so no race opens on a note')
    // Brawn raced one season, so it has no wins-by-season chart to lead with.
    await go('/constructors/brawn', name('constructors', 'brawn'))
    await page.setViewportSize({ width: 1440, height: 900 })
    await settle()
    const bare = await page.evaluate(readOpening, '#root main')
    truthy(
      !bare.slot && !!bare.tiles && bare.tiles.width === bare.page.width && bare.header.width === bare.page.width,
      `/constructors/brawn, with nothing for the slot, keeps its header and its tiles the width of the page (${bare.tiles ? Math.round(bare.tiles.width) : 'none'} of ${Math.round(bare.page.width)})`,
    )
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  /*
   * VD-73: the three lead charts are drawn on the static page as well, from
   * the layouts and the figures both halves read. What the static drawing
   * must share with the app's, read from each: the plot's box, as tall as
   * the app's at every width, so the band and everything under it stay put
   * at the handover; as many marks - dots, columns, lines - in the same
   * colours; the same legend; and the numbers behind the chart, row for
   * row. Ferrari is the chart too wide for the slot, laid out at the
   * column's width rather than the slot's. Home's rounds per season
   * (VD-123) is drawn on the static page too, and is read the same way,
   * though it leads nothing: the first figure under its heading.
   */
  await section('The lead charts on the static page  (the app’s box, marks and numbers: VD-73)', async () => {
    const readChart = ([root, heading]) => {
      const clean = (node) => node.textContent.replace(/\s+/g, ' ').trim()
      // Its section's h2, or a figure part's h3 where a section holds more
      // than the one figure - home's archive (the homepage flow review).
      const h2 = [...document.querySelectorAll(`${root} h2, ${root} .figure-part > h3`)].find((h) => clean(h) === heading)
      const holder = h2?.closest('.figure-part') ?? h2?.closest('section')
      const figure = holder?.querySelector('figure.figure')
      // The static page draws a lead chart twice and shows one (VD-102):
      // read the one shown.
      const drawn = [...(figure?.querySelectorAll('.figure-body svg[role="img"]') ?? [])].filter((n) => n.getClientRects().length)
      const svg = drawn[0]
      if (!svg) return null
      const paints = (nodes, attribute) =>
        nodes.map((n) => {
          const value = n.getAttribute(attribute) ?? ''
          // var(--livery) is a colour per mark: read the pair it resolves from.
          if (!value.includes('--livery')) return value
          const owner = n.closest('.livery-series')
          return owner ? `${owner.style.getPropertyValue('--livery-light')}/${owner.style.getPropertyValue('--livery-dark')}` : 'no pair'
        })
      return {
        height: Math.round(svg.getBoundingClientRect().height),
        width: Math.round(svg.getBoundingClientRect().width),
        shown: drawn.length,
        laidOut: Number(svg.getAttribute('width')),
        dots: paints([...svg.querySelectorAll('circle.mark-ring, circle.mark-hollow')], 'fill'),
        // A ring is its class and its stroke: a hollow title (Hamilton 2008)
        // is ringed in ink by class, with no stroke of its own.
        halos: paints([...svg.querySelectorAll('circle.mark-halo')], 'stroke').map(
          (paint, i) => `${svg.querySelectorAll('circle.mark-halo')[i].getAttribute('class')} ${paint || 'no stroke'}`,
        ),
        columns: paints([...svg.querySelectorAll('path[fill]:not([fill="none"])')], 'fill'),
        lines: paints([...svg.querySelectorAll('path[stroke]')], 'stroke').map(
          (paint, i) => `${paint} ${svg.querySelectorAll('path[stroke]')[i].getAttribute('stroke-dasharray') ?? 'solid'}`,
        ),
        legend: [...figure.querySelectorAll(':scope > .legend > span')].map(clean),
        // The annotation pattern (VD-121): the finding over the figure, the
        // end labels, the markers and the key under the plot.
        finding: [...(holder?.querySelectorAll(':scope > p.figure-finding, :scope > p.figure-kicker') ?? [])].map(clean),
        labels: [...svg.querySelectorAll('.end-label text')].map(clean),
        markers: [...svg.querySelectorAll('.anno-marker text')].map(clean),
        key: [...figure.querySelectorAll('.figure-key li')].map(clean),
        rows: [...figure.querySelectorAll('details table tbody tr')].map((tr) => [...tr.children].map(clean).join(' | ')),
        open: figure.querySelector('details')?.open ?? null,
      }
    }
    const team = (id) => db.prepare('SELECT name FROM constructors WHERE id = ?').get(id).name
    const cases = [
      ['/drivers/hamilton', 'Hamilton', 'Where each championship finished'],
      ['/constructors/mclaren', team('mclaren'), 'Wins by season'],
      ['/constructors/ferrari', team('ferrari'), 'Wins by season'],
      ['/seasons/1976', '1976', titleHeading(false)],
      ['/', NAMES.home().headline, CHART_HEADING],
    ]
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    for (const [route, wait, heading] of cases) {
      await go(route, wait)
      await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      for (const width of [1440, 400, 320]) {
        await page.setViewportSize({ width, height: 900 })
        await plain.setViewportSize({ width, height: 900 })
        await settle()
        const app = await page.evaluate(readChart, ['#root main', heading])
        const served = await plain.evaluate(readChart, ['#prerendered main', heading])
        const at = `${route} at ${width}`
        if (!app || !served) {
          fail(`${at}: “${heading}” is drawn by ${app ? 'the app only' : served ? 'the static page only' : 'neither half'}`)
          continue
        }
        truthy(
          Math.abs(served.height - app.height) <= 1 && Math.abs(served.width - app.width) <= 1,
          `${at}: the static plot's box is the app's — ${served.width}×${served.height} against ${app.width}×${app.height}`,
        )
        // VD-102: at a phone's width the drawing laid out for the slot or
        // the column shrank to half its size or less, text with it. The
        // static page now draws a phone's width too, and shows one drawing,
        // scaled to no less than 0.8 of the size it was laid out at.
        is(served.shown, 1, `${at}: the static page shows one drawing of the chart`)
        truthy(
          Math.min(served.width / served.laidOut, 1) >= 0.8,
          `${at}: the static drawing keeps 0.8 of its size or more — laid out at ${served.laidOut} px in a ${served.width} px box`,
        )
        if (width !== 1440) continue
        truthy(served.dots.length + served.columns.length > 0, `${at}: the static plot draws marks, not an empty frame`)
        is(served.dots.join(', '), app.dots.join(', '), `${at}: the same dots in the same colours (${app.dots.length})`)
        is(served.halos.join(', '), app.halos.join(', '), `${at}: the same titles ringed, in the same rings (${app.halos.length})`)
        is(served.columns.join(', '), app.columns.join(', '), `${at}: the same columns in the same colour (${app.columns.length})`)
        is(served.lines.join(', '), app.lines.join(', '), `${at}: the same lines in the same colours and dashes (${app.lines.length})`)
        is(served.legend.join(' · '), app.legend.join(' · '), `${at}: the same legend`)
        is(served.finding.join(' · '), app.finding.join(' · '), `${at}: the same finding over the figure`)
        is(served.labels.join(' · '), app.labels.join(' · '), `${at}: the same line ends named (${app.labels.length})`)
        is(served.markers.join(' · '), app.markers.join(' · '), `${at}: the same markers (${app.markers.length})`)
        is(served.key.join(' · '), app.key.join(' · '), `${at}: the same notes in the key (${app.key.length})`)
        truthy(app.rows.length > 1, `${at}: the app's figure holds its numbers (${app.rows.length} rows)`)
        is(served.rows.join(' / '), app.rows.join(' / '), `${at}: the static numbers behind the chart are the app's, row for row`)
        is(served.open, false, `${at}: and behind the app's disclosure, closed`)
      }
    }
    await noJs.close()
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  /*
   * VD-123: home's rounds per season states its finding and carries four
   * notes, each a numbered marker on the plot and an entry in the key, the
   * key beside the plot from 1180, in two columns under it from 768 and in
   * one on a phone, in both halves. The notes are worked out by chartNotes()
   * (units.mjs holds the working); this holds what reaches the page: every
   * note shown, every marker inside the drawing and in the key, the key
   * where the width puts it, and the red column the season so far.
   */
  await section('/  (the shape of the championship, annotated: VD-123)', async () => {
    const shown = chartNotes(db.prepare(PER_SEASON).all())
    const read = ([root, heading]) => {
      const clean = (node) => node.textContent.replace(/\s+/g, ' ').trim()
      // Under a figure part's h3 in home's archive (the homepage flow review).
      const h2 = [...document.querySelectorAll(`${root} h2, ${root} .figure-part > h3`)].find((h) => clean(h) === heading)
      const section = h2?.closest('.figure-part') ?? h2?.closest('section')
      const figure = section?.querySelector('figure.figure')
      // The one shown, of the static page's two (VD-102).
      const svg = [...(figure?.querySelectorAll('.figure-body svg[role="img"]') ?? [])].find((n) => n.getClientRects().length)
      const key = figure?.querySelector('.figure-key')
      if (!svg || !key) return null
      const box = (n) => {
        const b = n.getBoundingClientRect()
        return { left: b.left, right: b.right, top: b.top, bottom: b.bottom }
      }
      const items = [...key.querySelectorAll(':scope > li')]
      return {
        finding: clean(section.querySelector(':scope > p.figure-finding') ?? document.createElement('p')),
        kicker: clean(section.querySelector(':scope > p.figure-kicker') ?? document.createElement('p')),
        plot: box(svg),
        key: box(key),
        rows: [...new Set(items.map((li) => Math.round(li.getBoundingClientRect().top)))].length,
        notes: items.map((li) => clean(li.querySelector('p'))),
        markers: [...svg.querySelectorAll('.anno-marker')].map((g) => {
          const c = g.querySelector('circle').getBoundingClientRect()
          return { n: clean(g.querySelector('text')), top: c.top, bottom: c.bottom }
        }),
        bands: svg.querySelectorAll('rect.plot-band').length,
        ahead: svg.querySelectorAll('.column-ahead').length,
      }
    }
    atLeast(shown.notes.length, 1, '/: the chart has notes to show')
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    await go('/', NAMES.home().headline)
    await plain.goto(`${BASE}/`, { waitUntil: 'load' })
    for (const width of [1440, 1024, 400]) {
      await page.setViewportSize({ width, height: 900 })
      await plain.setViewportSize({ width, height: 900 })
      await settle()
      for (const [half, tab, root] of [['the app', page, '#root main'], ['the static page', plain, '#prerendered main']]) {
        const at = `/ at ${width}, ${half}`
        const got = await tab.evaluate(read, [root, CHART_HEADING])
        if (!got) {
          fail(`${at}: “${CHART_HEADING}” has no drawing or no key`)
          continue
        }
        is(got.finding, shown.finding, `${at}: the finding over the figure`)
        is(got.kicker, shown.kicker, `${at}: and its kicker`)
        is(
          got.notes.join(' / '),
          shown.notes.map((n) => `Note ${n.n}: ${n.lead}. ${n.text}`).join(' / '),
          `${at}: every note in the key, in its order`,
        )
        is(got.markers.map((m) => m.n).join(' '), shown.notes.map((n) => String(n.n)).join(' '), `${at}: a marker on the plot for every note`)
        truthy(
          got.markers.every((m) => m.top >= got.plot.top - 0.5 && m.bottom <= got.plot.bottom + 0.5),
          `${at}: every marker inside the drawing`,
        )
        is(got.bands, shown.bands.length, `${at}: the steady stretch shaded`)
        if (width === 1440)
          truthy(got.key.left >= got.plot.right && got.key.top < got.plot.bottom, `${at}: the key stands beside the plot`)
        else truthy(got.key.top >= got.plot.bottom - 0.5, `${at}: the key is under the plot`)
        if (width === 1024 && got.notes.length > 1)
          truthy(got.rows < got.notes.length, `${at}: the key in two columns (${got.rows} rows for ${got.notes.length} notes)`)
        if (width === 400) is(got.rows, got.notes.length, `${at}: the key in one column`)
      }
    }
    // The red column is the season so far: what it has still to run is
    // dashed over it, where it has any.
    const raced = db.prepare(`SELECT COUNT(*) AS rounds, SUM(status = 'completed') AS run FROM races WHERE year = (SELECT MAX(year) FROM races WHERE status = 'completed')`).get()
    await page.setViewportSize({ width: 1440, height: 900 })
    await settle()
    const app = await page.evaluate(read, ['#root main', CHART_HEADING])
    is(app?.ahead ?? null, raced.rounds > raced.run ? 1 : 0, `/: the last season raced dashes its ${raced.rounds - raced.run} rounds still to run`)
    await noJs.close()
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  /*
   * VD-124: a driver's career is a line through its dots, with a finding
   * over it and its notes in the key under it, in both halves. careerStory()
   * writes the words (units.mjs holds the working, on rows written out);
   * this holds what reaches the page on Norris, the approved mockup's
   * driver: the finding and every note shown, a marker for each, every
   * marker inside the drawing and under the dot it marks, the line drawn,
   * and the axis naming the career's first season and its last (IX-50).
   */
  await section('/drivers/norris  (the career, annotated: VD-124)', async () => {
    const id = 'norris'
    const shown = finishesFigure(
      db.prepare(DRIVER).get(id),
      db.prepare(STANDINGS).all(id),
      teamsBySeason(db.prepare(SEASON_TEAMS).all(id)),
      db.prepare(DRIVER_BY_SEASON).all(id),
      { wins: db.prepare(WINS_AT).all(id), runnersUp: db.prepare(TITLE_RUNNERS_UP).all(id) },
    )
    const read = ([root, heading]) => {
      const clean = (node) => node.textContent.replace(/\s+/g, ' ').trim()
      const h2 = [...document.querySelectorAll(`${root} h2`)].find((h) => clean(h) === heading)
      const section = h2?.closest('section')
      // The one shown, of the static page's two (VD-102).
      const svg = [...(section?.querySelectorAll('figure.figure .figure-body svg[role="img"]') ?? [])].find((n) => n.getClientRects().length)
      const key = section?.querySelector('figure.figure .figure-key')
      if (!svg || !key) return null
      const plot = svg.getBoundingClientRect()
      const centre = (n) => {
        const b = n.getBoundingClientRect()
        return { x: (b.left + b.right) / 2, y: (b.top + b.bottom) / 2, top: b.top, bottom: b.bottom }
      }
      return {
        finding: clean(section.querySelector(':scope > p.figure-finding') ?? document.createElement('p')),
        kicker: clean(section.querySelector(':scope > p.figure-kicker') ?? document.createElement('p')),
        notes: [...key.querySelectorAll(':scope > li p')].map(clean),
        line: svg.querySelectorAll('path.career-line').length,
        years: [...svg.querySelectorAll('text.axis-text')].map(clean).filter((t) => /^(?:\d{4}|’\d\d)$/.test(t)),
        plot: { top: plot.top, bottom: plot.bottom },
        dots: [...svg.querySelectorAll('circle.mark-ring, circle.mark-hollow')].map(centre),
        markers: [...svg.querySelectorAll('.anno-marker')].map((g) => ({ n: clean(g.querySelector('text')), ...centre(g.querySelector('circle')) })),
      }
    }
    atLeast(shown.annotations.length, 2, '/drivers/norris: the first win and the title to note')
    const [from, to] = shown.xDomain
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    await go('/drivers/norris', 'Norris')
    await plain.goto(`${BASE}/drivers/norris`, { waitUntil: 'load' })
    for (const width of [1440, 400]) {
      await page.setViewportSize({ width, height: 900 })
      await plain.setViewportSize({ width, height: 900 })
      await settle()
      for (const [half, tab, root] of [['the app', page, '#root main'], ['the static page', plain, '#prerendered main']]) {
        const at = `/drivers/norris at ${width}, ${half}`
        const got = await tab.evaluate(read, [root, FINISHES_HEADING])
        if (!got) {
          fail(`${at}: “${FINISHES_HEADING}” has no drawing or no key`)
          continue
        }
        is(got.finding, shown.finding, `${at}: the finding over the figure`)
        is(got.kicker, shown.kicker, `${at}: and its kicker`)
        is(got.notes.join(' / '), shown.annotations.map((n) => `Note ${n.n}: ${n.lead}. ${n.text}`).join(' / '), `${at}: every note in the key`)
        is(got.markers.map((m) => m.n).join(' '), shown.annotations.map((n) => String(n.n)).join(' '), `${at}: a marker on the plot for every note`)
        is(got.line, 1, `${at}: the career drawn as a line`)
        truthy(
          got.markers.every((m) => m.top >= got.plot.top - 0.5 && m.bottom <= got.plot.bottom + 0.5),
          `${at}: every marker inside the drawing`,
        )
        truthy(
          got.markers.every((m) => got.dots.some((d) => Math.abs(d.x - m.x) < 1 && d.y < m.y)),
          `${at}: every marker under the dot it marks`,
        )
        truthy(
          got.years.length >= 2 && got.years[0].endsWith(String(from).slice(-2)) && got.years[got.years.length - 1].endsWith(String(to).slice(-2)),
          `${at}: the axis names the first season and the last (${got.years[0]}, ${got.years[got.years.length - 1]})`,
        )
      }
    }
    await noJs.close()
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  /*
   * VD-125: a constructor's wins chart in the shared annotation pattern,
   * built to the approved mockup P07v2 on its team. units.mjs holds the
   * working on rows written out and the layout at every width; this holds
   * what reaches the page on Ferrari, in both halves: the finding and the
   * kicker, every note in the key and a marker for each, the tie's one
   * marker, the drought's disc inside its shaded band, a square under every
   * title and a stub for every winless season, and the key beside the plot
   * at 1440 and under it on a phone.
   */
  await section('/constructors/ferrari  (the wins chart, annotated: VD-125)', async () => {
    const id = 'ferrari'
    const team = db.prepare(CONSTRUCTOR_ROW).get(id)
    const bySeason = db.prepare(CONSTRUCTOR_BY_SEASON).all(id)
    const last = bySeason.at(-1)
    const livery = last.year >= LIVERY_ERA ? liveryFor(id, last.year) : null
    const colour = livery ? colourForEntry({ constructorId: id, country: team.country, year: last.year, team: team.name }) : nationalEntry(team.country)
    const shown = winsFigure(team, bySeason, {
      standings: db.prepare(CONSTRUCTOR_STANDINGS).all(id),
      champions: db.prepare(CONSTRUCTOR_CHAMPIONS).all(id),
      colour,
    })
    const titles = shown.data.filter((d) => d.square).length
    const winless = shown.data.filter((d) => d.value === 0).length
    const read = ([root, heading]) => {
      const clean = (node) => node.textContent.replace(/\s+/g, ' ').trim()
      const h2 = [...document.querySelectorAll(`${root} h2`)].find((h) => clean(h) === heading)
      const section = h2?.closest('section')
      // The one shown, of the static page's two (VD-102).
      const svg = [...(section?.querySelectorAll('figure.figure .figure-body svg[role="img"]') ?? [])].find((n) => n.getClientRects().length)
      const key = section?.querySelector('figure.figure .figure-key')
      if (!svg || !key) return null
      const box = (n) => {
        const b = n.getBoundingClientRect()
        return { x: (b.left + b.right) / 2, y: (b.top + b.bottom) / 2, left: b.left, right: b.right, top: b.top, bottom: b.bottom }
      }
      return {
        finding: clean(section.querySelector(':scope > p.figure-finding') ?? document.createElement('p')),
        kicker: clean(section.querySelector(':scope > p.figure-kicker') ?? document.createElement('p')),
        squareInKicker: section.querySelectorAll(':scope > p.figure-kicker .title-square').length,
        notes: [...key.querySelectorAll(':scope > li p')].map(clean),
        plot: box(svg),
        key: box(key),
        squares: svg.querySelectorAll('rect.column-title').length,
        stubs: svg.querySelectorAll('line.column-zero').length,
        bands: [...svg.querySelectorAll('rect.plot-band')].map(box),
        markers: [...svg.querySelectorAll('.anno-marker')].map((g) => ({
          n: clean(g.querySelector('text')),
          leader: Boolean(g.querySelector('line')),
          ...box(g.querySelector('circle')),
        })),
      }
    }
    // Not the mockup's "The Schumacher years": his 2001 and 2003 are no higher than 2006-07 and 2008.
    is(shown.finding, 'Fifteen wins in 2002 and 2004 stand above everything else', '/constructors/ferrari: the finding worked out from the rows')
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    await go('/constructors/ferrari', 'Ferrari')
    await plain.goto(`${BASE}/constructors/ferrari`, { waitUntil: 'load' })
    for (const width of [1440, 400]) {
      await page.setViewportSize({ width, height: 900 })
      await plain.setViewportSize({ width, height: 900 })
      await settle()
      for (const [half, tab, root] of [['the app', page, '#root main'], ['the static page', plain, '#prerendered main']]) {
        const at = `/constructors/ferrari at ${width}, ${half}`
        const got = await tab.evaluate(read, [root, CONSTRUCTOR_WINS_HEADING])
        if (!got) {
          fail(`${at}: “${CONSTRUCTOR_WINS_HEADING}” has no drawing or no key`)
          continue
        }
        is(got.finding, shown.finding, `${at}: the finding over the figure`)
        is(got.kicker, `${shown.kicker} · a square under a season is ${shown.titleKey}`, `${at}: and its kicker, naming the square`)
        is(got.squareInKicker, 1, `${at}: the kicker draws the square it names`)
        is(got.notes.join(' / '), shown.annotations.map((n) => `Note ${n.n}: ${n.lead}. ${n.text}`).join(' / '), `${at}: every note in the key`)
        is(got.markers.map((m) => m.n).join(' '), shown.marks.map((m) => String(m.n)).join(' '), `${at}: a marker on the plot for every note, the tie’s one`)
        is(got.squares, titles, `${at}: a square under each of the ${titles} titles`)
        is(got.stubs, winless, `${at}: a stub on the baseline for each of the ${winless} winless seasons`)
        truthy(
          got.markers.every((m) => m.top >= got.plot.top - 0.5 && m.bottom <= got.plot.bottom + 0.5),
          `${at}: every marker inside the drawing`,
        )
        const dry = got.markers.filter((m) => m.leader)
        truthy(
          dry.length === got.bands.length && dry.every((m) => got.bands.some((b) => m.x >= b.left && m.x <= b.right && m.y < (b.top + b.bottom) / 2 + 1)),
          `${at}: the drought’s disc stands in its shaded band, halfway up or higher, on a hairline`,
        )
        truthy(
          width >= 1180 ? got.key.left >= got.plot.right - 0.5 : got.key.top >= got.plot.bottom - 0.5,
          `${at}: the key ${width >= 1180 ? 'beside the plot' : 'under the plot'}`,
        )
      }
    }
    await noJs.close()
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  /*
   * VD-115: a constructor's livery band as a ribbon of season plates, built
   * to the approved mockup P08. units.mjs holds the working on rows written
   * out; this holds what reaches the header, in both halves: a plate a
   * season in liveryRibbon()'s scheme, the years at each change, the runs
   * as one line where the brackets cannot carry their names (McLaren) and
   * under brackets that stand over their own plates where they can - every
   * team whose ribbon says so, at 768 too, where the measure is narrowest -
   * the line alone on a phone, and the credit's links.
   */
  await section('/constructors/mclaren  (the livery ribbon: VD-115)', async () => {
    const read = (root) => {
      const ribbon = document.querySelector(`${root} header > .livery-ribbon`)
      if (!ribbon) return null
      const flat = (n) => (n ? n.textContent.replace(/\s+/g, ' ').trim() : null)
      const shown = (n) => Boolean(n) && getComputedStyle(n).display !== 'none' && n.getBoundingClientRect().height > 0
      const box = (n) => {
        const b = n.getBoundingClientRect()
        return { left: b.left, right: b.right }
      }
      const plates = [...ribbon.querySelectorAll('.livery-ribbon-plates > .livery-ribbon-plate')]
      const names = ribbon.querySelector('.livery-ribbon-names')
      const ink = (n) => {
        const range = document.createRange()
        range.selectNodeContents(n)
        return box(range)
      }
      return {
        figure: ribbon.querySelector('.livery-ribbon-figure')?.getAttribute('aria-label') ?? null,
        plates: plates.map((n) => [...n.children].map((i) => i.style.backgroundColor)),
        plateBoxes: plates.map(box),
        years: [...ribbon.querySelectorAll('.livery-ribbon-years > span')].map((n) => (getComputedStyle(n).display === 'none' ? '' : flat(n))),
        list: shown(ribbon.querySelector('.livery-ribbon-list')) ? flat(ribbon.querySelector('.livery-ribbon-list')) : null,
        brackets: shown(names) ? [...names.children].map((n) => ({ text: flat(n), ...box(n), ink: ink(n) })) : null,
        links: [...ribbon.querySelectorAll('.livery-ribbon-credit a')].map((a) => a.getAttribute('href')),
        band: Boolean(document.querySelector(`${root} header .livery-band`)),
      }
    }
    // The browser reads an inline hex back as rgb().
    const rgb = (hex) => `rgb(${[1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16)).join(', ')})`
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    const ribbonOf = (id) => {
      const team = db.prepare(CONSTRUCTOR_ROW).get(id)
      return { team, ribbon: liveryRibbon(team, db.prepare(CONSTRUCTOR_BY_SEASON).all(id).map((s) => s.year)) }
    }
    // Every team whose ribbon carries its names under brackets, worked out
    // from the rows, so next season's liveries are read as they land.
    const bracketed = db
      .prepare('SELECT DISTINCT e.constructor_id AS id FROM race_entries e JOIN races r ON r.id = e.race_id WHERE r.year >= ? ORDER BY 1')
      .all(LIVERY_ERA)
      .map((row) => row.id)
      .filter((id) => ribbonOf(id).ribbon?.fits)
    truthy(!ribbonOf('mclaren').ribbon?.fits, '/constructors/mclaren: the ribbon cannot carry its names under brackets')
    truthy(bracketed.includes('renault'), `/constructors/renault: the ribbon can carry its names under brackets (${bracketed.length} teams can)`)
    for (const id of ['mclaren', ...bracketed]) {
      const { team, ribbon } = ribbonOf(id)
      if (!ribbon) continue
      await go(`/constructors/${id}`, team.name)
      await plain.goto(`${BASE}/constructors/${id}`, { waitUntil: 'load' })
      for (const width of [1440, 768, 400]) {
        await page.setViewportSize({ width, height: 900 })
        await plain.setViewportSize({ width, height: 900 })
        await settle()
        for (const [half, tab, root] of [['the app', page, '#root main'], ['the static page', plain, '#prerendered main']]) {
          const at = `/constructors/${id} at ${width}, ${half}`
          const got = await tab.evaluate(read, root)
          if (!got) {
            fail(`${at}: no livery ribbon in the header`)
            continue
          }
          is(got.band, false, `${at}: the ribbon stands in the band's place`)
          is(got.figure, ribbon.aria, `${at}: the figure is named by its runs`)
          is(JSON.stringify(got.plates), JSON.stringify(ribbon.plates.map((p) => p.scheme.map(rgb))), `${at}: a plate a season, each in its scheme`)
          const ticks = ribbon.ticks.map((t) => (width >= 768 || t.edge ? t.tick : ''))
          is(got.years.join(' '), ticks.join(' '), `${at}: the year at each change${width < 768 ? ', and on a phone the first and the last' : ''}`)
          const bracketed = ribbon.fits && width >= 768
          is(got.list, bracketed ? null : ribbon.list, `${at}: the runs ${bracketed ? 'under brackets, not as one line' : 'as one line'}`)
          if (bracketed) {
            is(got.brackets?.map((b) => b.text).join(' | ') ?? null, ribbon.runs.map((r) => r.bracket).join(' | '), `${at}: a bracket a run, named`)
            const over = (got.brackets ?? []).filter((b, i) => {
              const run = ribbon.runs[i]
              const first = got.plateBoxes[run.start - 1]
              const last = got.plateBoxes[run.end - 2]
              return Math.abs(b.left - first.left) > 1 || Math.abs(b.right - last.right) > 1 || b.ink.right > b.right + 1
            })
            is(over.map((b) => b.text).join(', '), '', `${at}: every bracket spans its own plates, and its name stays inside it`)
          } else {
            is(got.brackets, null, `${at}: no bracket drawn`)
          }
          const links = ribbon.note.filter((part) => typeof part !== 'string').map((part) => part.href)
          is(got.links.join(' '), links.join(' '), `${at}: the credit links every article and the licence`)
        }
      }
    }
    await noJs.close()
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  await section('The grid  (every edge a column line, the measure or the full width, in both halves: VD-78)', async () => {
    /*
     * DP-08's edge test, the one that would have caught 5-6 October: thirteen
     * layout changes, each sound alone, left the driver, race and circuit
     * pages with seven text widths and five column systems, and nothing could
     * fail on it. Every block of a page - its children, its header's and its
     * sections', and the columns of the grids inside them - starts on a
     * column line of the grid tokens.css names, and ends on one, at the
     * measure or at the full width. Measured at 1440 (12 columns) and 1024
     * (8), in the app and in the static page, which share the stylesheet.
     *
     * The same walk holds DOM order to reading order (section 7's floor,
     * VD-86), at 400 as well: among the blocks of one container, a later one
     * never stands to the left of an earlier one on its row, nor above it in
     * its column. A later block wholly to the right is a column read after
     * the one before it, and may start higher; the opening slot, declared
     * below, is the one block excused for starting above an earlier block
     * it is not wholly right of. A grid placement or an `order` that lifted a block
     * above earlier markup would put it first for the eye and last for a
     * screen reader or the Tab key.
     */
    const readEdges = (scope) => {
      const main = document.querySelector(scope)
      const page = main.querySelector('.page')
      const style = getComputedStyle(main)
      const box = main.getBoundingClientRect()
      const L = box.left + parseFloat(style.paddingLeft)
      const R = box.right - parseFloat(style.paddingRight)
      const probe = (token) => {
        const div = document.createElement('div')
        div.style.cssText = `max-width: var(${token}); width: 100000px; height: 0`
        page.append(div)
        const width = div.getBoundingClientRect().width
        div.remove()
        return width
      }
      const OPEN = 'header, section, .split, .with-outline, .slot'
      const name = (n) => n.tagName.toLowerCase() + [...n.classList].map((c) => `.${c}`).join('')
      const blocks = []
      const misordered = []
      const walk = (node, trail) => {
        const earlier = []
        for (const child of node.children) {
          const s = getComputedStyle(child)
          const b = child.getBoundingClientRect()
          const shown = b.width > 0 && b.height > 0 && !/^(inline|contents|none)$/.test(s.display) && !/absolute|fixed/.test(s.position)
          if (!shown || child.matches('.sr-only')) continue
          const path = trail ? `${trail} > ${name(child)}` : name(child)
          blocks.push({ path, left: b.left - L, right: b.right - L })
          // Declared: version A's opening slot stands beside the header and
          // above the tiles that come before it in the markup, and is read
          // header, tiles, slot - the order section 6 keeps and section 7
          // rules correct (#843). Beside the header, and only there.
          const beside = child.matches('.slot') && earlier.some((e) => e.header && b.left >= e.right - 1 && b.top < e.bottom - 1)
          for (const a of earlier) {
            const leftOf = b.right <= a.left + 1 && b.top < a.bottom - 1
            const lifted = !beside && b.left < a.right - 1 && b.right > a.left + 1 && b.top < a.top - 1
            if (leftOf || lifted) {
              misordered.push(`${path} is ${leftOf ? 'left of' : 'above'} ${a.path}, which comes before it`)
              break
            }
          }
          earlier.push({ path, top: b.top, bottom: b.bottom, left: b.left, right: b.right, header: child.matches('header') })
          if (child.matches(OPEN)) walk(child, path)
        }
      }
      walk(page, '')
      return {
        width: R - L,
        columns: Number(style.getPropertyValue('--columns')),
        gutter: parseFloat(style.getPropertyValue('--gutter')),
        measure: probe('--measure'),
        small: probe('--measure-small'),
        blocks,
        misordered,
      }
    }
    const COLUMNS = { 1440: 12, 1024: 8 }
    const off = (got) => {
      const col = (got.width - (got.columns - 1) * got.gutter) / got.columns
      const starts = Array.from({ length: got.columns }, (_, k) => k * (col + got.gutter))
      const ends = starts.map((x) => x + col)
      const near = (x, list) => list.some((y) => Math.abs(x - y) <= 1)
      return got.blocks
        .filter((b) => !near(b.left, starts) || !near(b.right, [...ends, b.left + got.measure, b.left + got.small]))
        .map((b) => `${b.path} ${Math.round(b.left)}-${Math.round(b.right)}`)
    }
    const race = db
      .prepare("SELECT year, round, name_used FROM races WHERE status = 'completed' ORDER BY year DESC, round DESC LIMIT 1")
      .get()
    const cases = [
      ['/drivers/hamilton', db.prepare("SELECT full_name FROM drivers WHERE id = 'hamilton'").get().full_name],
      [`/races/${race.year}/${race.round}`, race.name_used],
      ['/circuits/silverstone', db.prepare("SELECT name FROM circuits WHERE id = 'silverstone'").get().name],
    ]
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    for (const [route, wait] of cases) {
      await go(route, wait)
      await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      for (const width of [1440, 1024]) {
        await page.setViewportSize({ width, height: 900 })
        await plain.setViewportSize({ width, height: 900 })
        await settle()
        for (const [half, got] of [
          ['the app', await page.evaluate(readEdges, '#root main')],
          ['the static page', await plain.evaluate(readEdges, '#prerendered main')],
        ]) {
          is(got.columns, COLUMNS[width], `${route} at ${width}, ${half}: the grid has ${COLUMNS[width]} columns`)
          atLeast(got.blocks.length, 8, `${route} at ${width}, ${half}: blocks measured`)
          is(off(got).join(' · '), '', `${route} at ${width}, ${half}: every block starts on a column line and ends on one, at the measure or at the full width`)
          is(got.misordered.join(' · '), '', `${route} at ${width}, ${half}: every block is read in the order it is drawn`)
        }
      }
      // A phone's one column is where an `order` or a grid row would show.
      await page.setViewportSize({ width: 400, height: 900 })
      await plain.setViewportSize({ width: 400, height: 900 })
      await settle()
      for (const [half, got] of [
        ['the app', await page.evaluate(readEdges, '#root main')],
        ['the static page', await plain.evaluate(readEdges, '#prerendered main')],
      ]) {
        atLeast(got.blocks.length, 8, `${route} at 400, ${half}: blocks measured`)
        is(got.misordered.join(' · '), '', `${route} at 400, ${half}: every block is read in the order it is drawn`)
      }
    }
    await noJs.close()

    // VD-76: one row of masthead at every width above the phone layout. The
    // links wrapped from 1,099 px down - a second row at 1024 that moved every
    // heading 24 px, a third at 768.
    const masthead = () =>
      page.evaluate(() => {
        const tops = [...document.querySelectorAll('#root .masthead nav a')].map((a) => Math.round(a.getBoundingClientRect().top))
        return { height: document.querySelector('#root .masthead').getBoundingClientRect().height, rows: new Set(tops).size }
      })
    await page.setViewportSize({ width: 1440, height: 900 })
    const full = await masthead()
    for (const width of [1440, 1180, 1179, 1024, 900, 768]) {
      await page.setViewportSize({ width, height: 900 })
      const got = await masthead()
      truthy(got.rows === 1 && got.height <= full.height, `at ${width} the masthead is one row, ${Math.round(got.height)} px against ${Math.round(full.height)} at 1440 (${got.rows} rows of links)`)
    }

    // VD-77: a disagreement placed between two sections takes the section gap.
    // On the RB19's page it sat a pixel from Specification's source line.
    await go('/cars/red-bull-rb19', db.prepare("SELECT full_name FROM cars WHERE id = 'red-bull-rb19'").get().full_name)
    await page.setViewportSize({ width: 1440, height: 900 })
    await settle()
    const gap = await page.evaluate(() => {
      const box = document.querySelector('#root main .page > .disagreement')
      const before = box?.previousElementSibling
      return box && before ? box.getBoundingClientRect().top - before.getBoundingClientRect().bottom : null
    })
    truthy(gap !== null && gap >= 24, `/cars/red-bull-rb19: the disagreement stands clear of the section above it (${gap === null ? 'none found' : `${Math.round(gap)} px`})`)

    // IX-47: opening one record card's derivation moves nothing beside it.
    await go('/records', 'Records')
    await settle()
    const cards = () =>
      page.evaluate(() =>
        [...document.querySelectorAll('#root main ul.record-cards')[0].children].map((li) => {
          const summary = li.querySelector('details.record-card-how > summary')
          return { top: Math.round(li.getBoundingClientRect().top), summary: summary ? Math.round(summary.getBoundingClientRect().top) : null }
        }),
      )
    const closed = await cards()
    await page.click('#root main ul.record-cards > li:first-child details.record-card-how > summary')
    const opened = await cards()
    await page.click('#root main ul.record-cards > li:first-child details.record-card-how > summary')
    const row = closed.flatMap((card, i) => (i > 0 && card.top === closed[0].top ? [i] : []))
    truthy(row.length > 0, `/records at 1440: the first row holds more than one card (${row.length + 1})`)
    is(
      row.map((i) => opened[i].summary - closed[i].summary).join(' '),
      row.map(() => 0).join(' '),
      '/records: opening the first card’s derivation leaves its neighbours’ disclosures where they were',
    )
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  await section('The photo strip  (four to a row from 1180, two from 768, one below, in both halves: VD-86)', async () => {
    /*
     * docs/design-system.md section 3, *Photo strip*. The strip was auto-fill
     * from 230 px, which put six photographs in a row of five and one at
     * 1440. It is on column multiples now, and both halves draw it from the
     * same rules, the static page's own ceiling on a card gone with it.
     */
    const team = db
      .prepare('SELECT id, name FROM constructors WHERE constructors_titles > 0 ORDER BY constructors_titles DESC, id')
      .all()
      .find((c) => db.prepare(CONSTRUCTOR_IMAGES).all(c.id).filter(canShow).length >= PHOTOGRAPHS_SHOWN)
    if (!team) {
      fail(`no constructor with a title has ${PHOTOGRAPHS_SHOWN} photographs to read the strip on`)
      return
    }
    const route = `/constructors/${team.id}`
    // The cards of the strip's first row, and how many it holds in all.
    const firstRow = (scope) => {
      const cards = [...document.querySelector(scope).querySelectorAll('.photo-grid')[0].children]
      const top = cards[0].getBoundingClientRect().top
      return { row: cards.filter((card) => Math.abs(card.getBoundingClientRect().top - top) < 1).length, all: cards.length }
    }
    await go(route, team.name)
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
    for (const [width, perRow] of [
      [1440, 4],
      [1180, 4],
      [1179, 2],
      [768, 2],
      [767, 1],
      [400, 1],
    ]) {
      await page.setViewportSize({ width, height: 900 })
      await plain.setViewportSize({ width, height: 900 })
      for (const [half, got] of [
        ['the app', await page.evaluate(firstRow, '#root main')],
        ['the static page', await plain.evaluate(firstRow, '#prerendered main')],
      ]) {
        is(got.all, PHOTOGRAPHS_SHOWN, `${route} at ${width}, ${half}: the strip draws its ${PHOTOGRAPHS_SHOWN}`)
        is(got.row, perRow, `${route} at ${width}, ${half}: ${perRow} to a row`)
      }
    }
    await noJs.close()
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  await section('/records  (the record cards: four to a row from 1180, two from 768, one below, in both halves, every bar inside its card: VD-111)', async () => {
    /*
     * docs/design-system.md section 3, *Record card*. The cards were
     * auto-fill from 240 px and two to a row on a phone; with the comparator
     * they are on column multiples, as the photo strip is, and one to a row
     * below 768 so the bars and their figures have the card's width.
     */
    const read = (scope) => {
      const cards = [...document.querySelector(scope).querySelectorAll('ul.record-cards')[0].children]
      const top = cards[0].getBoundingClientRect().top
      const out = cards.flatMap((card) => {
        const edge = card.getBoundingClientRect().right
        return [...card.querySelectorAll('.record-card-bar, .record-card-value, .record-card-margin')]
          .filter((part) => part.getBoundingClientRect().right > edge + 0.5 || part.scrollWidth > part.clientWidth + 1)
          .map((part) => `${card.querySelector('h3').textContent.trim()}: ${part.className}`)
      })
      return { row: cards.filter((card) => Math.abs(card.getBoundingClientRect().top - top) < 1).length, bars: document.querySelector(scope).querySelectorAll('.record-card-bar').length, out }
    }
    await go('/records', 'Records')
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    await plain.goto(`${BASE}/records`, { waitUntil: 'load' })
    for (const [width, perRow] of [
      [1440, 4],
      [1180, 4],
      [1179, 2],
      [768, 2],
      [767, 1],
      [320, 1],
    ]) {
      await page.setViewportSize({ width, height: 900 })
      await plain.setViewportSize({ width, height: 900 })
      for (const [half, got] of [
        ['the app', await page.evaluate(read, '#root main')],
        ['the static page', await plain.evaluate(read, '#prerendered main')],
      ]) {
        is(got.row, perRow, `/records at ${width}, ${half}: ${perRow} cards to a row`)
        truthy(got.bars > 0, `/records at ${width}, ${half}: the cards draw their bars (${got.bars})`)
        is(got.out.join('; '), '', `/records at ${width}, ${half}: every figure, bar and margin stays inside its card`)
      }
    }
    // The holder's bar in the accent and the rest in ink (D-61).
    await page.setViewportSize({ width: 1440, height: 900 })
    const fills = await page.evaluate(() => {
      const probe = (name) => {
        const el = document.createElement('i')
        el.style.background = `var(${name})`
        document.body.append(el)
        const colour = getComputedStyle(el).backgroundColor
        el.remove()
        return colour
      }
      const bars = [...document.querySelectorAll('#root main .record-card-bar')]
      return {
        mark: probe('--series-mark'),
        ink: probe('--series-ink'),
        holder: [...new Set(bars.filter((b) => b.classList.contains('is-holder')).map((b) => getComputedStyle(b.querySelector('i')).backgroundColor))],
        rest: [...new Set(bars.filter((b) => !b.classList.contains('is-holder')).map((b) => getComputedStyle(b.querySelector('i')).backgroundColor))],
      }
    })
    is(fills.holder.join(' '), fills.mark, '/records: every holder’s bar is in --series-mark')
    is(fills.rest.join(' '), fills.ink, '/records: every other bar is in --series-ink')
    truthy(fills.mark !== fills.ink, `/records: and the two differ (${fills.mark}, ${fills.ink})`)
    await noJs.close()
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  await section('/records  (the leaderboards on a phone: each name above its bar below 768, beside it from 768, the leader clear of the next: VD-114)', async () => {
    /*
     * docs/design-system.md section 3, *Figure* (BarChart). A 168 px name
     * column on a 400 px phone left Hamilton's bar about 100 px long; below
     * the tablet breakpoint each name now sits on its own line above its
     * bar, which takes the plot's width, and the one bar that alone leads
     * says how far clear it is after its value.
     */
    const read = () =>
      [...document.querySelectorAll('#root main figure.figure .plot-holder > svg')]
        .filter((svg) => svg.querySelector('.bar-label'))
        .map((svg) => {
          const box = svg.getBoundingClientRect()
          const rows = [...svg.querySelectorAll('g')].filter((g) => g.querySelector(':scope > .bar-label')).map((g) => {
            const r = (el) => el.getBoundingClientRect()
            const name = r(g.querySelector('.bar-label'))
            const bar = r(g.querySelector('path'))
            const value = g.querySelector('.value-text')
            return {
              name: { left: name.left - box.left, right: name.right - box.left, top: name.top, bottom: name.bottom, middle: (name.top + name.bottom) / 2 },
              bar: { left: bar.left - box.left, right: bar.right - box.left, top: bar.top, bottom: bar.bottom, middle: (bar.top + bar.bottom) / 2 },
              valueRight: r(value).right - box.left,
              margin: value.querySelector('.bar-margin')?.textContent ?? null,
            }
          })
          return { width: box.width, rows }
        })
    await go('/records', 'Records')
    const wins = db.prepare(DRIVER_WINS).all()
    const clear = wins[0].wins > wins[1].wins ? `${(wins[0].wins - wins[1].wins).toLocaleString('en-GB')} clear` : null
    for (const width of [1280, 768, 767, 400, 320]) {
      await page.setViewportSize({ width, height: 900 })
      await page.waitForFunction(
        (phone) => {
          const label = document.querySelector('#root main figure.figure svg .bar-label')
          return label && (label.getAttribute('text-anchor') === 'start') === phone
        },
        width < 768,
        { timeout: 10000 },
      )
      const charts = await page.evaluate(read)
      atLeast(charts.length, 4, `/records at ${width}: the leaderboards drew`)
      const wrong = []
      charts.forEach((chart, c) => {
        chart.rows.forEach((row, i) => {
          const where = `chart ${c + 1} row ${i + 1}`
          if (row.valueRight > chart.width + 0.5) wrong.push(`${where}: its figures run ${Math.round(row.valueRight - chart.width)} px out of the plot`)
          if (row.name.left < -0.5) wrong.push(`${where}: its name is cut at the left edge`)
          if (width < 768) {
            if (row.name.bottom > row.bar.top + 0.5) wrong.push(`${where}: the name is not above its bar`)
            if (Math.abs(row.bar.left - row.name.left) > 2) wrong.push(`${where}: the bar does not start under its name`)
          } else {
            if (row.name.right > row.bar.left + 0.5) wrong.push(`${where}: the name runs into its bar`)
            if (Math.abs(row.name.middle - row.bar.middle) > 2) wrong.push(`${where}: the name is not beside its bar`)
          }
        })
      })
      is(wrong.join('; '), '', `/records at ${width}: every leaderboard name sits ${width < 768 ? 'above' : 'beside'} its bar, and every figure inside the plot`)
      if (width < 768) {
        // The point of it: the longest bar has most of the plot to itself.
        const longest = Math.max(...charts[0].rows.map((row) => row.bar.right - row.bar.left))
        truthy(longest > charts[0].width / 2, `/records at ${width}: the longest wins bar takes over half the plot (${Math.round(longest)} of ${Math.round(charts[0].width)} px)`)
        is(charts[0].rows.map((row) => row.margin).filter(Boolean).join(' | '), clear ?? '', `/records at ${width}: the wins leader alone says how far clear it is`)
        is(charts[0].rows[0].margin, clear, `/records at ${width}: and it says so on the leader's own bar`)
      }
    }
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  await section('/races  (the race photographs lead, and say so)', async () => {
    /*
     * PD-64. The race page showed each entered car's article photograph under
     * "Photographs", and a reader takes a photograph on a race page to be of
     * that race. The race's own - filed under its Commons category - now lead
     * under a heading that says so, and the cars follow under one that says
     * what they are. Read on the race with the most photographs of its own,
     * so the disclosure is exercised, and on a race with none.
     */
    const own = db
      .prepare(
        `SELECT r.year, r.round, r.name_used, COUNT(*) AS n FROM article_images i
           JOIN races r ON r.id = i.race_id WHERE i.route = 'race'
          GROUP BY r.id ORDER BY n DESC, r.year, r.round LIMIT 1`,
      )
      .get()
    if (!own) {
      fail('no race has photographs of its own to read')
      return
    }
    const rows = db.prepare(RACE_PHOTOGRAPHS).all(own.year, own.round).filter(canShow)
    await go(`/races/${own.year}/${own.round}`, own.name_used)
    const read = () =>
      [...document.querySelectorAll('#root main section.section')]
        .map((section) => ({
          title: section.querySelector('h2')?.textContent?.replace(/\s+/g, ' ').trim() ?? '',
          strip: section.querySelectorAll('.photo-grid figure.photo').length,
          disclosed: section.querySelectorAll('details.photo-more figure.photo').length,
          alts: [...section.querySelectorAll('figure.photo img')].map((img) => img.getAttribute('alt')),
          marks: section.querySelectorAll('figure.photo .pill-unverified').length,
          link: section.querySelector('p.source-note a')?.getAttribute('href') ?? null,
        }))
        .filter((section) => section.strip > 0)
    const strips = await page.evaluate(read)
    is(strips[0]?.title.startsWith(RACE_PHOTOGRAPHS_TITLE), true, `the race's own photographs lead — ${strips.map((x) => x.title).join(' · ')}`)
    is(strips[0]?.strip, rows.length, `all ${rows.length} of them are in the page`)
    is(strips[0]?.disclosed, Math.max(0, rows.length - PHOTOGRAPHS_SHOWN), 'the ones past six behind the disclosure')
    is(
      strips[0]?.alts.every((alt) => alt === racePhotographAlt(own.year, own.name_used)),
      true,
      'each says it was taken at this race',
    )
    is(strips[0]?.marks, 0, `none carries the "${UNCHECKED_MARK}" mark, whose question is about a car`)
    is(strips[0]?.link, categoryUrl(rows[0].category), 'the strip links everything the category holds')
    const cars = db.prepare(RACE_IMAGES).all(own.year, own.round).filter(canShow).length
    if (cars) is(strips[1]?.title.startsWith(RACE_CARS_TITLE), true, 'the cars follow, under a heading that says what they are')

    const none = db
      .prepare(
        `SELECT r.year, r.round, r.name_used FROM races r
          WHERE r.status = 'completed'
            AND NOT EXISTS (SELECT 1 FROM article_images i WHERE i.route = 'race' AND i.race_id = r.id)
            AND EXISTS (SELECT 1 FROM race_entries e JOIN chassis ch ON ch.id = e.chassis_id
                         JOIN article_images i ON i.article = ch.article WHERE e.race_id = r.id)
          ORDER BY r.year DESC, r.round DESC LIMIT 1`,
      )
      .get()
    if (none) {
      await go(`/races/${none.year}/${none.round}`, none.name_used)
      const titles = (await page.evaluate(read)).map((x) => x.title)
      is(titles.some((t) => t.startsWith(RACE_PHOTOGRAPHS_TITLE)), false, `/races/${none.year}/${none.round} has none of its own, and claims none`)
      is(titles.some((t) => t.startsWith(RACE_CARS_TITLE)), true, 'and its cars are headed as the cars')
    } else pass('every race with a pictured car has photographs of its own')
  })

  /*
   * AF-07. A race page's "Layout raced" is the register's layout for the
   * season - the one-off the race names, or the timeline row covering its
   * year - and its figures are the register's, beside a drawing captioned
   * with F1DB's. It once matched the one-off alone, so a timeline round said
   * no layout was recorded. The round is the first whose register length
   * differs from F1DB's, found here by a join written out apart from the
   * page's, and both halves must name the layout, give the register's
   * length and say whose figures are whose; a round at a circuit with no
   * timeline says so in both.
   */
  await section('/races  (the layout raced, and whose figures are whose: AF-07)', async () => {
    const raced = db
      .prepare(
        `SELECT r.year, r.round, l.layout_name, l.length_km
           FROM races r
           JOIN circuit_layouts l ON l.circuit_id = r.circuit_id AND l.by_year = 1
                                 AND r.year BETWEEN l.from_year AND COALESCE(l.to_year, 9999)
           JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
          WHERE r.layout_key IS NULL AND l.length_km IS NOT NULL AND o.length_km IS NOT NULL
            AND l.length_km <> o.length_km
          ORDER BY r.year, r.round LIMIT 1`,
      )
      .get()
    const none = db
      .prepare(
        `SELECT r.year, r.round FROM races r
          WHERE r.status = 'completed' AND r.circuit_id NOT IN (SELECT circuit_id FROM circuit_layouts)
          ORDER BY r.year, r.round LIMIT 1`,
      )
      .get()
    truthy(raced && none, 'a round whose register length differs from F1DB\u2019s, and one at a circuit with no timeline')
    const decode = (s) =>
      s.replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')
    const read = () =>
      page.evaluate((label) => {
        const main = document.querySelector('#root main')
        const dt = [...main.querySelectorAll('dl.fields dt')].find((d) => d.textContent.trim() === label)
        return {
          value: dt?.nextElementSibling?.textContent.trim() ?? null,
          notes: [...main.querySelectorAll('p.source-note')].map((p) => p.textContent.trim()),
        }
      }, LAYOUT_RACED)
    const served = async (route) => {
      const html = decode(await (await fetch(`${BASE}${route}`)).text())
      const value = html.match(new RegExp(`<dt>${LAYOUT_RACED}</dt><dd>([^<]*)</dd>`))?.[1] ?? null
      return { value, notes: [...html.matchAll(/<p class="source-note">([^<]*)<\/p>/g)].map((m) => m[1]) }
    }
    if (raced) {
      const route = `/races/${raced.year}/${raced.round}`
      await go(route)
      for (const [half, got] of [['app', await read()], ['static', await served(route)]]) {
        is(got.value?.split(' · ').slice(0, 2).join(' · '), `${raced.layout_name} · ${raced.length_km} km`, `${route}, ${half}: the register's layout and length`)
        truthy(got.notes.includes(RACE_LAYOUT_NOTE), `${route}, ${half}: says the register's figures are not the drawing's`)
        truthy(!got.notes.includes(NO_LAYOUT_RECORDED), `${route}, ${half}: does not say no layout is recorded`)
      }
    }
    if (none) {
      const route = `/races/${none.year}/${none.round}`
      await go(route)
      for (const [half, got] of [['app', await read()], ['static', await served(route)]]) {
        truthy(got.notes.includes(NO_LAYOUT_RECORDED), `${route}, ${half}: says no layout is recorded`)
        truthy(!got.notes.includes(RACE_LAYOUT_NOTE), `${route}, ${half}: and no note on figures it does not show`)
      }
    }
  })

  await section('/races/1955/1  (a shared drive)', async () => {
    const shared = one('SELECT id FROM races WHERE year = 1955 AND round = 1')
    await go('/races/1955/1')
    is(
      (await tableRows())[0],
      count('SELECT COUNT(*) FROM race_entries WHERE race_id = ?', shared),
      'a shared-drive classification keeps every entry',
    )
    truthy(
      (await page.content()).includes('shared drive'),
      'the page explains why a position repeats',
    )

    /*
     * A race where the driver on pole is not the driver who was quickest. The
     * page holds race_results' pole -- the driver the season record credits --
     * and a reader who knows the sport reads that as an error unless the page
     * names the quickest driver too. There are thirteen such races and
     * verify.py pins the count.
     */
  })

  await section('/races/1951/3  (the weather line: AF-142)', async () => {
    const line = (weather) => `${weather.text}${weather.modelled ? ` (modelled, ${WEATHER_CREDIT.text})` : ''}`
    // What the static page says: the text between the tags of the block's
    // first paragraph, read as /data's textOf reads it.
    const staticBlock = (html) => /<div class="race-weather">[\s\S]*?<\/div>/.exec(html)?.[0] ?? null
    const staticLine = (html) => {
      const paragraph = staticBlock(html)?.match(/<p>([\s\S]*?)<\/p>/)[1]
      return paragraph === undefined ? null : [...paragraph.matchAll(/(?:^|>)([^<]*)/g)].map((t) => t[1]).join('')
    }
    const apostrophes = (s) => s?.replaceAll('&#39;', "'")
    const weather = raceWeather(db.prepare(RACE_WEATHER).get(1951, 3))
    truthy(weather?.modelled && weather.mark, 'the 1951 Belgian Grand Prix has a report and a model row')
    await go('/races/1951/3', 'Belgian Grand Prix')
    const app = await page.evaluate(() => {
      const block = document.querySelector('#root main header .race-weather')
      return {
        line: block?.querySelector('p')?.textContent,
        mark: block?.querySelector('p > svg.weather-mark path')?.getAttribute('d'),
        href: block?.querySelector('p > a')?.getAttribute('href'),
        how: block?.querySelector('details')?.open,
        credit: block?.querySelector('details p')?.textContent,
        afterLede: block?.previousElementSibling?.className,
        beforeStepper: block?.nextElementSibling?.classList[0],
      }
    })
    const html = await (await fetch(`${BASE}/races/1951/3`)).text()
    is(app.line, line(weather), 'the app says the line')
    is(staticLine(html), line(weather), 'and the static page says the same')
    is(app.mark, WEATHER_MARKS[weather.mark], 'the app draws the mark')
    truthy(staticBlock(html).includes(`d="${WEATHER_MARKS[weather.mark]}"`), 'and so does the static page')
    is(app.href, WEATHER_CREDIT.href, 'the link Open-Meteo asks for is beside its figures in the app')
    truthy(staticBlock(html).includes(`href="${WEATHER_CREDIT.href}"`), 'and on the static page')
    is(app.how, false, 'the method is folded')
    truthy(weather.method?.includes('Copernicus'), 'the database holds the Copernicus credit')
    is(app.credit, weather.method, 'with the credit inside it in the app')
    is(apostrophes(staticBlock(html)).includes(weather.method), true, 'and on the static page')
    is(
      [app.afterLede, app.beforeStepper].join(' '),
      'lede stepper',
      "the line is the header's, between the lede and the stepper",
    )
    truthy(/<header>[\s\S]*race-weather[\s\S]*<\/header>/.test(html.slice(html.indexOf('<article'), html.indexOf('class="section"'))), 'and in the static header too')
    for (const halfHtml of [await page.content(), html]) {
      truthy(apostrophes(halfHtml).includes('Two sources disagree about this race'), 'the model and the report disagree here, and the box says so in both halves')
    }
    const behind = db.prepare(RACE_SOURCES).all(1951, 3).map((s) => s.source)
    const cited = (sql) => db.prepare(`SELECT s.source FROM source_registry s JOIN ${sql} t ON t.source_id = s.id JOIN races r ON r.id = t.race_id WHERE r.year = 1951 AND r.round = 3`).get().source
    truthy(behind.includes(cited('race_weather_reported')), 'the citation names the report\'s source')
    truthy(behind.includes(cited('race_weather_modelled')), 'and the model\'s')

    // A race with nothing held says nothing, in either half.
    const none = db
      .prepare(
        `SELECT year, round, name_used FROM races r
          WHERE NOT EXISTS (SELECT 1 FROM race_weather_reported w WHERE w.race_id = r.id)
            AND NOT EXISTS (SELECT 1 FROM race_weather_modelled m WHERE m.race_id = r.id) LIMIT 1`,
      )
      .get()
    truthy(none, 'a race holds neither row')
    const blank = await (await fetch(`${BASE}/races/${none.year}/${none.round}`)).text()
    is(staticBlock(blank), null, 'the static page of a race with no weather has no line')
    await go(`/races/${none.year}/${none.round}`, none.name_used)
    is(await page.locator('#root main .race-weather').count(), 0, 'nor has the app')

    // A model row with no report: no mark and no word, in either half. Which
    // races hold a report and no model row changes with each harvest, so that
    // case is the units'.
    const modelOnly = db
      .prepare(
        `SELECT r.year, r.round, r.name_used FROM races r JOIN race_weather_modelled m ON m.race_id = r.id
          WHERE NOT EXISTS (SELECT 1 FROM race_weather_reported w WHERE w.race_id = r.id) ORDER BY r.id LIMIT 1`,
      )
      .get()
    truthy(modelOnly, 'a race holds a model row and no report')
    const modelled = raceWeather(db.prepare(RACE_WEATHER).get(modelOnly.year, modelOnly.round))
    const figuresOnly = await (await fetch(`${BASE}/races/${modelOnly.year}/${modelOnly.round}`)).text()
    is(staticLine(figuresOnly), line(modelled), 'the static page says the figures alone')
    is(staticBlock(figuresOnly).includes('weather-mark'), false, 'with no mark')
    await go(`/races/${modelOnly.year}/${modelOnly.round}`, modelOnly.name_used)
    is(await page.locator('#root main .race-weather p').first().textContent(), line(modelled), 'and so does the app')
    is(await page.locator('#root main .weather-mark').count(), 0, 'with no mark')
  })

  /*
   * DA-46. Pescarolo at P5 and Attwood at P6 drove Formula Two cars in the
   * same race and read 0, with nothing on the page saying why a paid place
   * paid nothing. race_entries.note holds the reason, cited in claims to the
   * race's article: each row carries the mark, spoken as where to look, the
   * footer under the table names the drivers and gives the reason, and the
   * citation names the source the note came from - in both halves. A race
   * with no note carries no mark.
   */
  await section('/races/1969/7  (why a paid place paid nothing: DA-46)', async () => {
    const noted = db
      .prepare(
        `SELECT e.driver_id, d.full_name AS driver, e.note FROM race_entries e
           JOIN races r ON r.id = e.race_id JOIN drivers d ON d.id = e.driver_id
          WHERE r.year = 1969 AND r.round = 7 AND e.note IS NOT NULL
          ORDER BY e.finish_position`,
      )
      .all()
    is(noted.length, 2, 'two entries in the 1969 German Grand Prix carry a note')
    const lines = entryNotes(noted)
    is(lines.length, 1, 'and the two share one reason, so one sentence')
    await go('/races/1969/7', 'German Grand Prix')
    const app = await page.content()
    const html = await (await fetch(`${BASE}/races/1969/7`)).text()
    truthy(lines.every((l) => app.includes(l) && html.includes(l)), `the footer gives the reason in both halves — "${lines[0]}"`)
    const appMarked = await page.evaluate((spoken) => {
      const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.trim().startsWith('Classification'))
      return [...h2.closest('section').querySelectorAll('tbody th .sr-only')].filter((n) => n.textContent === spoken).length
    }, ENTRY_NOTE_SPOKEN)
    is(appMarked, 2, 'the app marks both rows')
    is(html.split(ENTRY_NOTE_SPOKEN).length - 1, 2, 'and so does the static page')
    const cited = db
      .prepare(
        `SELECT DISTINCT s.source FROM claims c JOIN source_registry s ON s.id = c.source_id
          WHERE c.tbl = 'race_entries' AND c.field = 'note' AND c.row_key IN (${noted.map(() => '?').join(', ')})`,
      )
      .all(...noted.map((n) => `${one('SELECT id FROM races WHERE year = 1969 AND round = 7')}|${n.driver_id}`))
    truthy(cited.length > 0, 'the notes are cited in claims')
    const behind = new Set(db.prepare(RACE_SOURCES).all(1969, 7).map((s) => s.source))
    truthy(cited.every((c) => behind.has(c.source)), 'and the source behind them is one this page names')
    const appCite = await page.waitForSelector('#root .cite', { timeout: 20000 }).then((n) => n.textContent())
    truthy(cited.every((c) => appCite.includes(c.source)), 'which the citation prints')
    // Every note claim cites a source the race's rows already name, so the
    // join could go unnoticed: a second connection shadows claims with a
    // TEMP copy citing a source nothing else here does, and RACE_SOURCES
    // must find it there.
    const probe = new DatabaseSync(join(web, '..', 'f1.db'), { readOnly: true })
    const named = probe.prepare(RACE_SOURCES).all(1969, 7).map((s) => s.id)
    const elsewhere = probe.prepare(`SELECT id, source FROM source_registry WHERE id NOT IN (${named.join(', ')}) ORDER BY id DESC LIMIT 1`).get()
    probe.exec(
      `CREATE TEMP TABLE claims AS SELECT * FROM main.claims;
       UPDATE temp.claims SET source_id = ${elsewhere.id} WHERE tbl = 'race_entries' AND field = 'note'`,
    )
    const only = elsewhere.source
    truthy(!behind.has(only) && probe.prepare(RACE_SOURCES).all(1969, 7).some((s) => s.source === only), `RACE_SOURCES reads the note's own claim — "${only}"`)
    probe.close()
    const plainRace = await (await fetch(`${BASE}/races/1976/9`)).text()
    is(plainRace.includes(ENTRY_NOTE_SPOKEN), false, 'a race with no note carries no mark')
    // Grid to flag names the same rows and has no footer giving the note, so
    // it carries no mark.
    const flagCell = await page.evaluate((heading) => {
      const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.trim().startsWith(heading))
      return [...(h2?.closest('section')?.querySelectorAll('tbody th') ?? [])].map((n) => n.textContent).find((t) => t.includes('Pescarolo'))
    }, GRID_FLAG_HEADING)
    truthy(flagCell && !flagCell.includes('*'), `Grid to flag names the row without the mark — "${flagCell}"`)
    const flagAt = html.indexOf(`<h2 id="grid-to-flag">${GRID_FLAG_HEADING}`)
    const flagHtml = html.slice(flagAt, html.indexOf('</section>', flagAt))
    truthy(flagAt > 0 && flagHtml.includes('Pescarolo') && !flagHtml.includes('Pescarolo *'), 'and so does the static page')
  })

  /*
   * IX-45. The classification fits its own box from --bp-tablet. Ten columns
   * at max-content were about 960 px, so from 768 to 1,010 px Points and FL
   * scrolled out behind the fade (242 px at 768 on /races/2024/21). Between
   * the breakpoints its columns of words break at a space and its cells close
   * up (app.css, "A table that fits its box"). Read at the three widths the
   * band is tested at, on five races, three of them chosen to stretch it: a
   * reason that runs to three words in its tag, a field of shared drives, and
   * the longest reason held. The app is the binding half - its headers carry the sort buttons
   * the static table has not - and the static page is read too. A figure
   * never wraps; and a phone keeps its one-line rows.
   *
   * IX-48. The qualifying sheets take the same rule: their times, gap and
   * interval are the right-hand columns, and at 768 on /races/2024/21 both
   * qualifying and sprint qualifying ran 112 px past their box. Read on the
   * same races, where they are held: the three-session sheet and the sprint
   * one in 2024, and the one-time sheet of 1955 and 1997. The two races
   * added for IX-49 bring two more three-session sheets.
   *
   * IX-49. So do the sprint's classification, read for its points at the
   * right edge, and the practice sheets, behind their disclosure, which is
   * opened to be read. /races/2023/4's sprint and /races/2012/9's Practice 1
   * were the furthest over when the item was filed.
   *
   * VD-116. The season calendar is the rule's second page, and the one
   * table it reaches past --bp-desktop: 2026's ran 55 px past its box at
   * 1440 and clipped Fastest lap. Read at the race widths and 1440 on 2026
   * and on 1953 and 1960, two of the four seasons whose calendars still
   * break a name at 1440 once they fit.
   */
  await section('/races /seasons  (the classification, the session sheets, the sprint and the calendar fit their box from 768 px: IX-45, IX-48, IX-49, VD-116)', async () => {
    const readFit = async ([root, name]) => {
      const main = document.querySelector(root)
      // The name, then nothing or the app's count: Sprint is not Sprint qualifying.
      const h2 = [...main.querySelectorAll('section > h2')].find((h) => {
        const said = h.textContent.trim()
        return said.startsWith(name) && !/^\s*[a-z]/i.test(said.slice(name.length))
      })
      const box = h2?.parentElement.querySelector('.table-scroll')
      if (!box) return null
      // A sheet inside a closed disclosure has no width to read.
      const sheets = box.closest('details')
      if (sheets) sheets.open = true
      await document.fonts.ready
      if (box.clientWidth === 0) return null
      // A figure's cell is as tall as its row, which a wrapped name grows, so
      // it is the figure's own text that is read: a text node drawn on more
      // than one line has wrapped.
      const wraps = (cell) => {
        const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT)
        const range = document.createRange()
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
          if (!node.textContent.trim()) continue
          range.selectNodeContents(node)
          if (range.getClientRects().length > 1) return true
        }
        return false
      }
      return {
        over: box.scrollWidth - box.clientWidth,
        wrapped: [...box.querySelectorAll('tbody td.num')].filter(wraps).length,
      }
    }
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 768, height: 900 } })
    const plain = await noJs.newPage()
    const sheets = ['Classification', 'Qualifying']
    for (const [route, heading, more] of [
      ['/races/2024/21', 'Paulo', ['Sprint qualifying', 'Sprint', 'Practice 1']],
      ['/races/2023/4', 'Azerbaijan', ['Sprint', 'Practice 1']],
      ['/races/2012/9', 'British', ['Practice 1', 'Practice 2', 'Practice 3']],
      ['/races/1955/1', 'Argentine', []],
      ['/races/1997/16', 'Japanese', []],
    ]) {
      for (const width of [768, 900, 1024]) {
        await page.setViewportSize({ width, height: 900 })
        await go(route, heading)
        await plain.setViewportSize({ width, height: 900 })
        await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
        for (const name of [...sheets, ...more]) {
          for (const [half, got] of [
            ['app', await page.evaluate(readFit, ['#root main', name])],
            ['static', await plain.evaluate(readFit, ['#prerendered main', name])],
          ]) {
            if (!got) {
              fail(`${route} at ${width} (${half}): no ${name.toLowerCase()} table`)
              continue
            }
            truthy(got.over <= 0, `${route} at ${width} (${half}): ${name} fits its box${got.over > 0 ? `, ${got.over} px over` : ''}`)
            is(got.wrapped, 0, `${route} at ${width} (${half}): and no figure in ${name} wraps`)
          }
        }
      }
    }
    for (const year of ['2026', '1953', '1960']) {
      const route = `/seasons/${year}`
      for (const width of [768, 900, 1024, 1440]) {
        await page.setViewportSize({ width, height: 900 })
        await go(route, year)
        await page.waitForSelector('#root main .table-scroll', { state: 'attached', timeout: 20000 })
        await plain.setViewportSize({ width, height: 900 })
        await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
        for (const [half, got] of [
          ['app', await page.evaluate(readFit, ['#root main', 'The calendar'])],
          ['static', await plain.evaluate(readFit, ['#prerendered main', 'The calendar'])],
        ]) {
          if (!got) {
            fail(`${route} at ${width} (${half}): no calendar table`)
            continue
          }
          truthy(got.over <= 0, `${route} at ${width} (${half}): the calendar fits its box${got.over > 0 ? `, ${got.over} px over` : ''}`)
          is(got.wrapped, 0, `${route} at ${width} (${half}): and no round number wraps`)
        }
      }
    }
    await noJs.close()
    await page.setViewportSize({ width: 400, height: 900 })
    await go('/races/2024/21', 'Paulo')
    is(
      await page.$$eval('#root main td.wraps, #root main th.wraps', (cells) => cells.filter((c) => getComputedStyle(c).whiteSpace !== 'nowrap').length),
      0,
      'at 400 the words keep to one line, and the phone scrolls the table as before',
    )
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  /*
   * PD-44: the grid move, on the classification and the qualifying sheet of
   * both halves. The expected words come out of f1.db by a CASE written here
   * rather than from gridMove(), so a sign read the wrong way round
   * disagrees with it. Suzuka 2025 has drivers moved each way and Melbourne
   * 2025 a pit-lane start; the latest race where nobody moved has neither the
   * column nor its disclosure.
   */
  await section('/races  (the grid move, a slot against a qualifying position: PD-44)', async () => {
    const words = (year, round) =>
      new Map(
        db
          .prepare(
            `SELECT d.full_name AS name,
                    CASE WHEN e.grid_text = 'PL' THEN 'PL'
                         WHEN e.grid IS NULL OR q.position IS NULL THEN '—'
                         WHEN e.grid > q.position THEN (e.grid - q.position) || ' back'
                         WHEN e.grid < q.position THEN (q.position - e.grid) || ' up'
                         ELSE '0' END AS said
               FROM race_entries e JOIN races r ON r.id = e.race_id JOIN drivers d ON d.id = e.driver_id
               LEFT JOIN qualifying q ON q.race_id = e.race_id AND q.driver_id = e.driver_id
              WHERE r.year = ? AND r.round = ?`,
          )
          .all(year, round)
          .map((r) => [r.name, r.said]),
      )
    const read = ([root, name]) => {
      const main = document.querySelector(root)
      const h2 = [...main.querySelectorAll('section > h2')].find((h) => h.textContent.trim().startsWith(name))
      const part = h2?.parentElement
      const heads = [...(part?.querySelectorAll('thead tr:last-child th') ?? [])].map((th) => (th.getAttribute('aria-label') ?? th.textContent).replace(/[▲▼↕]/g, '').trim())
      const at = heads.indexOf('Grid move')
      return {
        table: heads.length > 0,
        how: [...(part?.querySelectorAll('.table-how summary') ?? [])].filter((s) => s.textContent.includes('grid move')).length,
        cells: at < 0 ? null : [...part.querySelectorAll('tbody tr')].map((tr) => [tr.querySelector('th').textContent.trim(), tr.children[at].textContent.replace(/\u00a0/g, ' ').trim()]),
      }
    }
    const still = db
      .prepare(
        `SELECT r.year, r.round, r.name_used FROM races r JOIN race_entries e ON e.race_id = r.id
           LEFT JOIN qualifying q ON q.race_id = e.race_id AND q.driver_id = e.driver_id
          GROUP BY r.id
         HAVING COUNT(q.position) > 10 AND TOTAL(e.grid_text = 'PL') = 0 AND TOTAL(e.grid <> q.position) = 0
          ORDER BY r.year DESC, r.round DESC LIMIT 1`,
      )
      .get()
    const noJs = await browser.newContext({ javaScriptEnabled: false })
    const plain = await noJs.newPage()
    for (const [year, round, heading, moves] of [
      [2025, 3, 'Japanese', true],
      [2025, 1, 'Australian', true],
      [still.year, still.round, still.name_used, false],
    ]) {
      const route = `/races/${year}/${round}`
      const said = words(year, round)
      await go(route, heading)
      await page.waitForSelector('#root main .table-scroll table', { state: 'attached', timeout: 20000 })
      await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      for (const name of ['Classification', 'Qualifying']) {
        for (const [half, got] of [
          ['app', await page.evaluate(read, ['#root main', name])],
          ['static', await plain.evaluate(read, ['#prerendered main', name])],
        ]) {
          const where = `${route} (${half}), ${name}`
          truthy(got.table, `${where}: the table is there`)
          is(got.how, moves ? 1 : 0, `${where}: ${moves ? 'one disclosure says how the grid move is derived' : 'no disclosure for a column not shown'}`)
          if (!moves) {
            is(got.cells, null, `${where}: nobody moved, so no Grid move column`)
            continue
          }
          truthy(got.cells?.length > 10, `${where}: a Grid move cell on every row`)
          const wrong = (got.cells ?? []).filter(([driver, cell]) => said.get(driver) !== cell)
          is(wrong.map((w) => w.join(': ')).join('; '), '', `${where}: each driver's grid move is the database's`)
        }
      }
      if (!moves) continue
      // Sorted, it orders by the places moved, furthest up to furthest back
      // and the other way round, with PL and the em dash last both ways.
      const places = (cell) => (cell === '0' ? 0 : /back$/.test(cell) ? parseInt(cell, 10) : /up$/.test(cell) ? -parseInt(cell, 10) : null)
      const numbers = [...said.values()].map(places).filter((n) => n !== null)
      for (const [direction, sign] of [['ascending', 1], ['descending', -1]]) {
        const sorted = await page.evaluate(async (direction) => {
          const h2 = [...document.querySelectorAll('#root main section > h2')].find((h) => h.textContent.trim().startsWith('Classification'))
          const head = () => [...h2.parentElement.querySelectorAll('thead th')].find((th) => th.textContent.includes('Grid move'))
          for (let tries = 0; tries < 3 && head()?.getAttribute('aria-sort') !== direction; tries++) {
            // Wait for the click to change the sort before reading it: on a
            // loaded machine React can commit after any fixed number of
            // frames, and a second click then steps past the direction (CR-143).
            const was = head()?.getAttribute('aria-sort')
            head()?.querySelector('button')?.click()
            const deadline = performance.now() + 5000
            while (head()?.getAttribute('aria-sort') === was && performance.now() < deadline) {
              await new Promise((done) => requestAnimationFrame(done))
            }
          }
          if (head()?.getAttribute('aria-sort') !== direction) return null
          const at = [...head().parentElement.children].indexOf(head())
          return [...h2.parentElement.querySelectorAll('tbody tr')].map((tr) => tr.children[at].textContent.replace(/\u00a0/g, ' ').trim())
        }, direction)
        const want = [...numbers].sort((a, b) => sign * (a - b))
        is(
          sorted?.map(places).join(' '),
          [...want, ...Array(said.size - want.length).fill(null)].join(' '),
          `${route}: the classification sorts ${direction} on the places moved, with no number last`,
        )
      }
    }
    await noJs.close()
  })

  /*
   * PD-30: grid to flag. One line per car that started, from its slot to its
   * place in the result at the last lap it completed, drawn by both halves
   * from charts/gridFlag.js. The counts come out of f1.db by a rule written
   * here in SQL rather than read from the layout, so a layout that drew a
   * DNQ, or dropped a pit-lane start, disagrees with it. The retirements
   * stop short of the flag in the order the classification lists them -
   * the staircase the figure exists to show - and the two halves draw the
   * same cars in the same order with the same labels.
   *
   * VD-113: the race's biggest moves are drawn in full ink, over the field,
   * with a finding and a kicker over the figure, the same in both halves,
   * and each move's label on its line names that line's driver, inside
   * the plot and clear of every other label, as the browser measures them.
   */
  await section('/races/1976/9  (grid to flag: PD-30)', async () => {
    const readFlag = ([root, heading]) => {
      const main = document.querySelector(root)
      const h2 = [...main.querySelectorAll('h2')].find((h) => h.textContent.trim().startsWith(heading))
      const figure = h2?.closest('section')?.querySelector('figure.figure')
      const svg = figure?.querySelector('svg.grid-flag[role="img"]')
      if (!svg) return null
      const cars = [...svg.querySelectorAll('g.flag-car')]
      return {
        label: svg.getAttribute('aria-label') ?? '',
        note: figure.querySelector(':scope > p.figure-note')?.textContent.trim() ?? '',
        // What the figure's table holds that the drawing does not is said
        // under that table (VD-80), so it is read from the whole figure.
        text: figure.textContent.replace(/\s+/g, ' '),
        results: cars.map((g) => g.querySelector('.flag-result')?.textContent.trim()),
        grids: cars.map((g) => g.querySelector('text')?.textContent.trim()),
        out: cars.map((g) => g.classList.contains('flag-out')),
        won: cars.map((g) => g.classList.contains('flag-won')),
        crosses: svg.querySelectorAll('g.flag-out path.flag-cross').length,
        ends: cars.map((g) => Number(g.querySelector('line.flag-line')?.getAttribute('x2'))),
        tops: cars.map((g) => Number(g.querySelector('line.flag-line')?.getAttribute('y2'))),
        rows: figure.querySelectorAll('table tbody tr').length,
        width: Number(svg.getAttribute('viewBox')?.split(' ')[2]),
        finding: h2.closest('section').querySelector('p.figure-finding')?.textContent.trim() ?? null,
        kicker: h2.closest('section').querySelector('p.figure-kicker')?.textContent.trim() ?? null,
        strong: cars.filter((g) => g.classList.contains('flag-strong')).map((g) => g.querySelector('.flag-name')?.textContent.trim()),
        strongWeight: cars
          .filter((g) => g.classList.contains('flag-strong'))
          .map((g) => getComputedStyle(g.querySelector('.flag-name')).fontWeight),
        // The field is drawn first and the marked lines over it.
        markedLast: cars.findIndex((g) => g.matches('.flag-won, .flag-strong')) >= cars.length - cars.filter((g) => g.matches('.flag-won, .flag-strong')).length,
        notes: [...svg.querySelectorAll('text.flag-note')].map((t) => {
          const box = t.getBBox()
          return { text: t.textContent, left: box.x, right: box.x + box.width, top: box.y, bottom: box.y + box.height }
        }),
        plot: (() => {
          const ticks = [...svg.querySelectorAll('line.grid-line')]
          const xs = ticks.map((l) => Number(l.getAttribute('x1')))
          return { top: Number(ticks[0]?.getAttribute('y1')), bottom: Number(ticks[0]?.getAttribute('y2')), left: Math.min(...xs) }
        })(),
      }
    }
    // Every label inside the plot's height and right of its first gridline,
    // no two overlapping, each naming a line drawn in full ink.
    const notesHold = (half, got) => {
      for (const n of got.notes) {
        // A label opens on its driver's surname, or code, which the line's
        // name at the end closes on.
        const named = n.text.includes(':') ? n.text.split(':')[0] : n.text.split(' ')[0]
        truthy(got.strong.some((name) => name === named || name.endsWith(` ${named}`)), `${half}: “${n.text}” names a line drawn in full ink`)
        truthy(n.top >= got.plot.top - 1 && n.bottom <= got.plot.bottom + 1 && n.left >= got.plot.left - 1, `${half}: “${n.text}” sits inside the plot`)
      }
      const clash = got.notes.flatMap((a, i) =>
        got.notes.slice(i + 1).filter((b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom).map((b) => `${a.text} / ${b.text}`),
      )
      is(clash.join(' · '), '', `${half}: no two labels on the lines overlap`)
    }
    const drawn = `race_id = ? AND (grid IS NOT NULL OR grid_text = 'PL') AND laps_completed IS NOT NULL
                   AND COALESCE(position_text, '') NOT IN ('DNS', 'DNQ', 'DNPQ', 'DNP', 'EX')`
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    const both = async (route) => {
      await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      const served = await plain.evaluate(readFlag, ['#prerendered', GRID_FLAG_HEADING])
      await go(route)
      await page.waitForSelector('#root main svg.grid-flag', { timeout: 5000 }).catch(() => null)
      const app = await page.evaluate(readFlag, ['#root main', GRID_FLAG_HEADING])
      return { served, app }
    }

    const raceId = one('SELECT id FROM races WHERE year = 1976 AND round = 9')
    const cars = count(`SELECT COUNT(*) FROM race_entries WHERE ${drawn}`, raceId)
    const out = count(`SELECT COUNT(*) FROM race_entries WHERE ${drawn} AND finish_position IS NULL`, raceId)
    const won = count(`SELECT COUNT(*) FROM race_entries WHERE ${drawn} AND finish_position = 1`, raceId)
    truthy(out > 0, `/races/1976/9 has ${out} cars the result does not classify, to read the staircase on`)
    const { served, app } = await both('/races/1976/9')
    for (const [half, got] of [['the app', app], ['the static page', served]]) {
      truthy(got, `${half} draws the figure under “${GRID_FLAG_HEADING}”`)
      if (!got) continue
      is(got.results.length, cars, `${half}: one line per car that started and has its laps recorded`)
      is(got.out.filter(Boolean).length, out, `${half}: a car the result does not classify is drawn dashed`)
      is(got.crosses, out, `${half}: and ends on a cross`)
      is(got.rows, cars, `${half}: the figure's table carries every car it draws`)
      // VD-94: the winner's line is the one in the accent, and no other.
      is(got.won.filter(Boolean).length, won, `${half}: every car classified first is drawn in the accent`)
      const top = got.tops.indexOf(Math.min(...got.tops))
      is(got.results[top], '1', `${half}: the winner ends at the top`)
      is(got.won[top], true, `${half}: and it is the line in the accent`)
      // VD-113: 1976/9's two biggest moves are Pryce's and Ertl's, sixteen
      // places each, counted here from the record rather than the layout.
      const climbs = db
        .prepare(
          `SELECT grid - finish_position AS moved FROM race_entries WHERE ${drawn} AND finish_position IS NOT NULL AND grid IS NOT NULL
              AND COALESCE(shared_drive, 0) = 0 AND grid <> finish_position ORDER BY ABS(grid - finish_position) DESC`,
        )
        .all(raceId)
        .map((r) => r.moved)
      truthy(climbs[0] === climbs[1] && Math.abs(climbs[2]) < Math.abs(climbs[1]), `/races/1976/9's two biggest moves tie at ${climbs[0]}, ahead of the rest`)
      is(got.strong.length, 2, `${half}: and both are drawn in full ink — ${got.strong.join(', ')}`)
      truthy(got.strongWeight.every((w) => Number(w) >= 600), `${half}: their names at the end set semibold`)
      truthy(got.markedLast, `${half}: the marked lines are drawn over the field`)
      truthy(/ each climbed sixteen places$/.test(got.finding ?? ''), `${half}: the finding states the tie — “${got.finding}”`)
      truthy(/the biggest gains drawn in full ink$/.test(got.kicker ?? ''), `${half}: the kicker says what the ink is — “${got.kicker}”`)
      truthy(got.label.includes('Drawn in full ink: '), `${half}: and the screen reader hears every move`)
      is(got.notes.length, 2, `${half}: each move labelled on its line at this width`)
      notesHold(half, got)
      const outEnds = got.ends.filter((_, i) => got.out[i])
      const flag = Math.max(...got.ends)
      truthy(Math.min(...outEnds) < flag, `${half}: a retirement stops short of the flag`)
      truthy(
        outEnds.every((x, i) => i === 0 || x <= outEnds[i - 1]),
        `${half}: the retirements stop in the order the classification lists them — ${outEnds.join(', ')}`,
      )
      truthy(/not an overtake/.test(got.note), `${half}: the note says the lines claim nothing between start and end`)
      is(/shared a car/.test(got.note), false, `${half}: and says nothing of a shared car where there is none`)
      truthy(got.label.includes(`${cars} drivers`), `${half}: the drawing is named for a screen reader — “${got.label}”`)
    }
    if (served && app) {
      is(served.results.join(' '), app.results.join(' '), 'both halves end the cars in the same order')
      is(served.grids.join(' '), app.grids.join(' '), 'from the same grid slots')
      is(served.width, GRID_FLAG_WIDTH, `the static page draws at ${GRID_FLAG_WIDTH}, the width the app starts at`)
      is(served.finding, app.finding, 'both halves state the same finding')
      is(served.kicker, app.kicker, 'under the same kicker')
      is(served.strong.join(', '), app.strong.join(', '), 'and draw the same moves in full ink')
      is(served.label, app.label, 'and name the drawing alike')
    }

    // A race no car failed to finish says nothing about dashed lines, and a
    // shared drive whose second driver has no slot is counted, not guessed.
    const clean = one('SELECT id FROM races WHERE year = 2024 AND round = 1')
    const allIn = count(`SELECT COUNT(*) FROM race_entries WHERE ${drawn} AND finish_position IS NULL`, clean) === 0
    const bahrain = await both('/races/2024/1')
    for (const [half, got] of [['the app', bahrain.app], ['the static page', bahrain.served]]) {
      if (allIn) is(/dashed/.test(got?.note ?? 'dashed'), false, `/races/2024/1, ${half}: no dashed line, so no sentence about one`)
    }
    const shared = one('SELECT id FROM races WHERE year = 1955 AND round = 1')
    const undrawn = count(
      `SELECT COUNT(*) FROM race_entries WHERE race_id = ? AND COALESCE(position_text, '') NOT IN ('DNS', 'DNQ', 'DNPQ', 'DNP', 'EX')
          AND NOT ((grid IS NOT NULL OR grid_text = 'PL') AND laps_completed IS NOT NULL)`,
      shared,
    )
    const argentina = await both('/races/1955/1')
    for (const [half, got] of [['the app', argentina.app], ['the static page', argentina.served]]) {
      truthy(/shared a car/.test(got?.note ?? ''), `/races/1955/1, ${half}: the shared car is explained`)
      truthy(
        (got?.text ?? '').includes(`${undrawn} ${undrawn === 1 ? 'entry' : 'entries'} with no recorded grid slot`),
        `/races/1955/1, ${half}: and the ${undrawn} undrawn entries counted, under the figure's table`,
      )
      is((got?.note ?? '').includes('with no recorded grid slot'), false, `/races/1955/1, ${half}: and not in the note, which is held to 50 words`)
    }
    await noJs.close()

    // Every label inside the drawing at a phone's width: the abbreviations,
    // and the full name a shared abbreviation falls back to (Pesenti-Rossi
    // shares PES with Pescarolo at /races/1976/11), cut with an ellipsis
    // where it cannot fit whole rather than cropped by the figure's edge.
    // And the labels on the lines (VD-113) on a phone, where /races/2026/20
    // has three moves to set and room for fewer, but for at least one.
    for (const [route, width] of [['/races/1976/11', 320], ['/races/1953/7', 375], ['/races/2026/20', 375]]) {
      await page.setViewportSize({ width, height: 900 })
      await go(route)
      await page.waitForSelector('#root main svg.grid-flag', { timeout: 5000 }).catch(() => null)
      const over = await page.evaluate(() => {
        const svg = document.querySelector('#root main svg.grid-flag')
        if (!svg) return ['no figure']
        const edge = Number(svg.getAttribute('viewBox').split(' ')[2])
        const notes = [...svg.querySelectorAll('text.flag-note')].map((t) => [t.textContent, t.getBBox()])
        const clash = notes.flatMap(([a, p], i) =>
          notes
            .slice(i + 1)
            .filter(([, q]) => p.x < q.x + q.width && q.x < p.x + p.width && p.y < q.y + q.height && q.y < p.y + p.height)
            .map(([b]) => `${a} overlaps ${b}`),
        )
        const none = location.pathname === '/races/2026/20' && !notes.length ? ['no label on a line'] : []
        return [...svg.querySelectorAll('text')]
          .map((t) => {
            const box = t.getBBox()
            return box.x < -0.5 || box.x + box.width > edge + 0.5 ? `${t.textContent} runs from ${Math.round(box.x)} to ${Math.round(box.x + box.width)} of ${edge}` : null
          })
          .filter(Boolean)
          .concat(clash, none)
      })
      is(over.join(' · '), '', `${route} at ${width} px: every label inside the drawing, and none on a line over another`)
    }
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  /*
   * PD-56: stint windows. One bar per driver who started with a lap count,
   * split at each recorded stop, in finishing order, drawn by both halves
   * from charts/stints.js; then who stopped first between neighbours. The
   * counts come out of f1.db by rules written here in SQL, so a layout that
   * drew a DNS, dropped a stop or lost the disqualified car's stops from the
   * table disagrees with them. 2024/21 has retirements and a car
   * disqualified with three stops and no lap count; 1994/5 a stop on the
   * lap a car went out on. Nothing on the section may talk of an undercut:
   * the record holds each stop's lap and pit-lane time, and no lap time.
   */
  await section('/races/2024/21  (stint windows: PD-56)', async () => {
    const readStints = ([root, heading, orderHeading]) => {
      const main = document.querySelector(root)
      const h2 = [...main.querySelectorAll('h2')].find((h) => h.textContent.trim().startsWith(heading))
      const scope = h2?.closest('section')
      if (!scope) return null
      const figure = scope.querySelector('figure.figure')
      const svg = figure?.querySelector('svg.stints[role="img"]')
      const h3 = [...scope.querySelectorAll('h3')].find((h) => h.textContent.trim() === orderHeading)
      const order = h3 ? [...scope.querySelectorAll('table')].find((t) => !t.closest('figure')) : null
      const cars = svg ? [...svg.querySelectorAll('g.stint-car')] : []
      return {
        text: scope.textContent.replace(/\s+/g, ' '),
        drawn: Boolean(svg),
        label: svg?.getAttribute('aria-label') ?? '',
        cars: cars.length,
        results: cars.map((g) => g.querySelector('.stint-result')?.textContent.trim()),
        out: cars.filter((g) => g.classList.contains('stint-out')).length,
        crosses: svg ? svg.querySelectorAll('g.stint-out path.stint-cross').length : 0,
        stops: svg ? svg.querySelectorAll('line.stint-stop').length : 0,
        titles: cars.map((g) => [...g.querySelectorAll('g.stint-tick > title')].map((t) => t.textContent)),
        targets: svg ? svg.querySelectorAll('g.stint-tick > rect.stint-stop-target').length : 0,
        beyond: cars.filter((g) => {
          const ends = [...g.querySelectorAll('rect.stint')].map((r) => Number(r.getAttribute('x')) + Number(r.getAttribute('width')))
          const last = ends.length ? Math.max(...ends) : -Infinity
          return [...g.querySelectorAll('line.stint-stop')].some((l) => Number(l.getAttribute('x1')) > last + 0.5 && ends.length)
        }).length,
        rows: figure ? figure.querySelectorAll('table tbody tr').length : 0,
        tableRows: figure ? [...figure.querySelectorAll('table tbody tr')].map((tr) => tr.textContent.replace(/\s+/g, ' ').trim()) : [],
        heads: [...scope.querySelectorAll('table thead')].map((t) => t.textContent.replace(/[▲▼]/g, '').replace(/\s+/g, ' ').trim()),
        orderRows: order ? [...order.querySelectorAll('tbody tr')].map((tr) => tr.textContent.replace(/\s+/g, ' ').trim()) : [],
        orderCaption: order?.querySelector('caption')?.textContent.trim() ?? '',
        width: svg ? Number(svg.getAttribute('viewBox')?.split(' ')[2]) : 0,
        cells: figure
          ? [...figure.querySelectorAll('table tbody tr')].map((tr) => [...tr.querySelectorAll('th, td')].map((c) => c.textContent.trim()))
          : [],
        // AF-134: the pit wave, above the bars.
        waveHead: svg?.querySelector('g.stint-wave .stint-wave-head')?.textContent.trim() ?? '',
        waveLaps: svg ? svg.querySelectorAll('g.stint-wave rect.stint-wave-lap').length : 0,
        waveAbove: (() => {
          const base = Number(svg?.querySelector('line.stint-wave-base')?.getAttribute('y1'))
          const bars = svg ? [...svg.querySelectorAll('rect.stint')].map((r) => Number(r.getAttribute('y'))) : []
          return Number.isFinite(base) && bars.length > 0 && base < Math.min(...bars)
        })(),
      }
    }
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    const both = async (route) => {
      await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      const served = await plain.evaluate(readStints, ['#prerendered', PITS_HEADING, PIT_ORDER_HEADING])
      await go(route)
      await page.waitForSelector('#root main h2', { timeout: 5000 }).catch(() => null)
      await page.waitForSelector('#root main svg.stints', { timeout: 3000 }).catch(() => null)
      const app = await page.evaluate(readStints, ['#root main', PITS_HEADING, PIT_ORDER_HEADING])
      return { served, app }
    }
    const started = `COALESCE(e.position_text, '') NOT IN ('DNS', 'DNQ', 'DNPQ', 'DNP', 'EX')`

    const raceId = one('SELECT id FROM races WHERE year = 2024 AND round = 21')
    const cars = count(`SELECT COUNT(*) FROM race_entries e WHERE e.race_id = ? AND e.laps_completed IS NOT NULL AND ${started}`, raceId)
    const out = count(
      `SELECT COUNT(*) FROM race_entries e WHERE e.race_id = ? AND e.laps_completed IS NOT NULL AND e.finish_position IS NULL AND ${started}`,
      raceId,
    )
    const stops = count(
      `SELECT COUNT(*) FROM pit_stops p JOIN race_entries e ON e.race_id = p.race_id AND e.driver_id = p.driver_id
        WHERE p.race_id = ? AND e.laps_completed IS NOT NULL AND ${started}`,
      raceId,
    )
    const unbarred = count(
      `SELECT COUNT(*) FROM race_entries e WHERE e.race_id = ? AND e.laps_completed IS NULL AND ${started}
          AND EXISTS (SELECT 1 FROM pit_stops p WHERE p.race_id = e.race_id AND p.driver_id = e.driver_id)`,
      raceId,
    )
    const pairs = count(
      `WITH f AS (
         SELECT e.id, e.grid, e.finish_position FROM race_entries e
          WHERE e.race_id = ?1 AND e.finish_position IS NOT NULL AND e.grid IS NOT NULL
            AND EXISTS (SELECT 1 FROM pit_stops p WHERE p.race_id = e.race_id AND p.driver_id = e.driver_id))
       SELECT COUNT(*) FROM f a JOIN f b ON a.grid < b.grid
        WHERE b.grid - a.grid = 1 OR ABS(a.finish_position - b.finish_position) = 1`,
      raceId,
    )
    // AF-134: every stop recorded, on its lap, past the longest bar on its
    // last lap - which a race's stops never are, so the clamp is not written here.
    const [waveLaps, waveMost] = [
      count('SELECT COUNT(DISTINCT lap_number) FROM pit_stops WHERE race_id = ? AND lap_number IS NOT NULL', raceId),
      count('SELECT MAX(n) FROM (SELECT COUNT(*) AS n FROM pit_stops WHERE race_id = ? AND lap_number IS NOT NULL GROUP BY lap_number)', raceId),
    ]
    truthy(out > 0 && unbarred > 0, `/races/2024/21 has ${out} cars not classified and ${unbarred} with stops and no lap count`)
    const { served, app } = await both('/races/2024/21')
    for (const [half, got] of [['the app', app], ['the static page', served]]) {
      truthy(got?.drawn, `${half} draws the stints under “${PITS_HEADING}”`)
      if (!got?.drawn) continue
      is(got.cars, cars, `${half}: one bar per driver who started and has their laps recorded`)
      is(got.stops, stops, `${half}: a tick for every stop those drivers made`)
      is(got.out, out, `${half}: a car the result does not classify is marked`)
      is(got.crosses, out, `${half}: and ends on a cross`)
      is(got.results[0], '1', `${half}: the winner's bar is at the top`)
      is(got.rows, cars + unbarred, `${half}: the figure's table carries every bar, and the ${unbarred} driver with stops and no bar`)
      truthy(/in the table and not drawn/.test(got.text), `${half}: and the note says so`)
      truthy(/Ticks and strip mark the lap, not cause, tyres or gain; the table gives times/.test(got.text), `${half}: the note holds the bars and the wave to the lap`)
      is(got.titles.flat().length, stops, `${half}: every tick has its tooltip`)
      is(got.targets, stops, `${half}: on a target of its own`)
      truthy(/A pit-lane time is all of a stop’s time in the pit lane, any wait or repair there included/.test(got.text), `${half}: the table says what its time measures`)
      is(got.waveLaps, waveLaps, `${half}: the pit wave has a column for each of the ${waveLaps} laps with a stop recorded`)
      is(got.waveHead, STINT_HEADS.wave(waveMost), `${half}: and is named for its tallest, ${waveMost} on one lap`)
      truthy(got.waveAbove, `${half}: above the bars`)
      is(/safety car|virtual safety|red flag/i.test(got.text), false, `${half}: and nothing gives a reason for a stop`)
      is(/undercut|overcut/i.test(got.text), false, `${half}: and nothing on the section talks of an undercut`)
      is(got.orderRows.length, pairs, `${half}: one pit-order row per pair of classified neighbours, on the grid or at the flag`)
      is(got.orderCaption, PIT_ORDER_HEADING, `${half}: the pit-order table is named for its own heading, not the figure's`)
      truthy(got.label.includes(`${cars} drivers`), `${half}: the drawing is named for a screen reader — “${got.label}”`)
    }
    if (served?.drawn && app?.drawn) {
      is(served.results.join(' '), app.results.join(' '), 'both halves draw the bars in the same order')
      is(served.orderRows.join(' / '), app.orderRows.join(' / '), 'and print the same pit order, row for row')
      is(served.tableRows.join(' / '), app.tableRows.join(' / '), 'and the same figure table, row for row')
      is(served.heads.join(' / '), app.heads.join(' / '), 'under the same headers')
      is(served.titles.flat().join(' / '), app.titles.flat().join(' / '), 'and the same tooltips, tick for tick')
      is(served.width, STINTS_WIDTH, `the static page draws at ${STINTS_WIDTH}, the width the app starts at`)
    }

    // AF-134's own example: Austin 2025, 56 laps. The top eight all stopped
    // once, between laps 22 and 33; Leclerc went first, on lap 22, and
    // finished third. Read from the database and then held to the item's
    // figures, so a correction to the record fails here and is looked at.
    const austin = one('SELECT id FROM races WHERE year = 2025 AND round = 19')
    const topEight = db.prepare(
      `SELECT e.driver_id, COUNT(p.id) AS stops, MIN(p.lap_number) AS lap, e.finish_position AS pos
         FROM race_entries e LEFT JOIN pit_stops p ON p.race_id = e.race_id AND p.driver_id = e.driver_id
        WHERE e.race_id = ? AND e.finish_position <= 8 GROUP BY e.id ORDER BY e.finish_position`,
    ).all(austin)
    is(topEight.length, 8, '/races/2025/19: eight finishers in the top eight')
    truthy(topEight.every((r) => r.stops === 1 && r.lap >= 22 && r.lap <= 33), '/races/2025/19: each stopped once, between laps 22 and 33')
    const earliest = [...topEight].sort((a, b) => a.lap - b.lap)[0]
    is(`${earliest?.driver_id} ${earliest?.lap} ${earliest?.pos}`, 'leclerc 22 3', '/races/2025/19: Leclerc first, on lap 22, third at the flag')
    const usgp = await both('/races/2025/19')
    for (const [half, got] of [['the app', usgp.app], ['the static page', usgp.served]]) {
      truthy(got?.drawn, `/races/2025/19, ${half}: the stints and the pit wave are drawn`)
      is(got?.waveHead, STINT_HEADS.wave(4), `/races/2025/19, ${half}: the wave peaks at four stops on one lap`)
      truthy((got?.label ?? '').endsWith('Of 21 recorded in all, the most on one lap: 4, on lap 30.'), `/races/2025/19, ${half}: on lap 30, said to a screen reader — “${got?.label}”`)
      truthy(
        (got?.cells ?? []).length >= 8 &&
          got.cells.slice(0, 8).every((row) => row.at(-3) === '1' && Number(row.at(-2)) >= 22 && Number(row.at(-2)) <= 33),
        `/races/2025/19, ${half}: the table gives the top eight one stop each, laps 22 to 33`,
      )
      // AF-141: Leclerc's one stop, from the record, in the table and on his tick.
      const time = one('SELECT pit_lane_seconds FROM pit_stops WHERE race_id = ? AND driver_id = ? AND stop_number = 1', austin, 'leclerc').toFixed(1)
      is(got?.cells?.[2]?.at(-1), time, `/races/2025/19, ${half}: third-placed Leclerc's pit-lane time is in the table`)
      is(got?.titles?.[2]?.[0], `Lap 22: pit lane ${time} s`, `/races/2025/19, ${half}: and on his tick`)
    }

    // AF-141: a stop F1DB gives no time (one so far, Alboreto's second in
    // round 10 of 1994), found in the record, and an em dash, never a zero.
    const untimed = db.prepare(
      `SELECT r.year, r.round, p.lap_number AS lap, p.driver_id FROM pit_stops p JOIN races r ON r.id = p.race_id
        WHERE p.pit_lane_seconds IS NULL ORDER BY r.year, r.round LIMIT 1`,
    ).get()
    const blank = await both(`/races/${untimed.year}/${untimed.round}`)
    for (const [half, got] of [['the app', blank.app], ['the static page', blank.served]]) {
      truthy(got?.drawn, `/races/${untimed.year}/${untimed.round}, ${half}: drawn`)
      truthy((got?.cells ?? []).some((row) => /, —$/.test(row.at(-1))), `/races/${untimed.year}/${untimed.round}, ${half}: a stop with no time reads as an em dash in the table`)
      truthy((got?.titles ?? []).flat().includes(`Lap ${untimed.lap}: pit lane —`), `/races/${untimed.year}/${untimed.round}, ${half}: and on its tick`)
    }

    // A driver with no stop recorded is not said not to have stopped: F1DB
    // holds stops for a third of the finishers at /races/1995/7, the winner
    // not among them.
    const france = await both('/races/1995/7')
    for (const [half, got] of [['the app', france.app], ['the static page', france.served]]) {
      truthy((got?.tableRows ?? []).some((row) => row.includes('None recorded')), `/races/1995/7, ${half}: a driver with no stop recorded reads “None recorded”`)
      is(/\bNo stop\b|did not stop\./.test(got?.text ?? ''), false, `/races/1995/7, ${half}: and nothing says they did not stop`)
      truthy(/An unticked bar may hide a stop: F1DB’s record has gaps/.test(got?.text ?? ''), `/races/1995/7, ${half}: the note says the record has gaps`)
    }

    // A stop on the lap a car went out on is drawn at the end of its bar.
    const spain = await both('/races/1994/5')
    for (const [half, got] of [['the app', spain.app], ['the static page', spain.served]]) {
      truthy(/stopped on their final lap/.test(got?.text ?? ''), `/races/1994/5, ${half}: the stop on the last lap is explained`)
      is(got?.beyond, 0, `/races/1994/5, ${half}: and no tick is drawn past the end of its bar`)
    }

    // A race run with no figure says why, in both halves: before the first
    // season with a stop recorded, after it with none recorded, and (SD-40)
    // after the last round holding a stop, where they have not arrived yet -
    // the newest round with a result and no stop, while there is one.
    const from = one('SELECT MIN(r.year) FROM pit_stops p JOIN races r ON r.id = p.race_id')
    const awaiting = one(
      `SELECT (SELECT r.year || '/' || r.round FROM races r
        WHERE EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id)
          AND NOT EXISTS (SELECT 1 FROM pit_stops p JOIN races l ON l.id = p.race_id
                           WHERE l.year > r.year OR (l.year = r.year AND l.round >= r.round))
        ORDER BY r.year DESC, r.round DESC LIMIT 1)`,
    )
    for (const [route, words] of [
      ['/races/1976/9', `recorded from ${from}`],
      ['/races/2021/12', 'records no pit stop for this race'],
      ...(awaiting ? [[`/races/${awaiting}`, 'No pit stop is recorded for this race yet']] : []),
    ]) {
      const got = await both(route)
      for (const [half, read] of [['the app', got.app], ['the static page', got.served]]) {
        is(read?.drawn, false, `${route}, ${half}: no stint figure`)
        truthy((read?.text ?? '').includes(words), `${route}, ${half}: and the section says why — “${words}”`)
      }
    }
    await noJs.close()

    // Every label inside the drawing at a phone's width: 1995/7 has full
    // names in the label column, which pushed the pit wave's name past the
    // edge (AF-134).
    await page.setViewportSize({ width: 320, height: 900 })
    for (const route of ['/races/2024/21', '/races/1995/7']) {
    await go(route)
    await page.waitForSelector('#root main svg.stints', { timeout: 5000 }).catch(() => null)
    const over = await page.evaluate(() => {
      const svg = document.querySelector('#root main svg.stints')
      if (!svg) return ['no figure']
      const edge = Number(svg.getAttribute('viewBox').split(' ')[2])
      return [...svg.querySelectorAll('text')]
        .map((t) => {
          const box = t.getBBox()
          return box.x < -0.5 || box.x + box.width > edge + 0.5 ? `${t.textContent} spans ${Math.round(box.x)}–${Math.round(box.x + box.width)} of ${edge}` : null
        })
        .filter(Boolean)
    })
    is(over.join(' · '), '', `${route} at 320 px: every label is inside the drawing`)
    }
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  await section('/races/1950/3  (a winner whose car is not a constructor)', async () => {
    /*
     * The eleven Indianapolis 500s that counted for the championship, 1950 to
     * 1960. Their winning entries name a car -- "Kurtis Kraft-Offenhauser",
     * "Watson-Offenhauser" -- that no constructor row holds, so constructor_id
     * is NULL. carName() in queries/race.js falls back to the entrant, and the
     * claim here is that all four surfaces on the page apply it: the
     * standfirst, the winner's podium slab (the Winner tile until VD-108),
     * the classification's Constructor cell and the static Constructor fact
     * row. Two of the four did and two did not, so the page named the car
     * above and below a blank (AF-64).
     */
    const car = one(
      `SELECT e.entrant FROM race_entries e JOIN races r ON r.id = e.race_id
        WHERE r.year = 1950 AND r.round = 3 AND e.finish_position = 1`,
    )
    truthy(car, `the winning entry names a car — "${car}"`)

    await go('/races/1950/3')
    is(
      ((await text('#root main .race-podium .race-slab-1 .race-slab-meta > span:first-child')) ?? '').split(' \u00b7 ')[0],
      car,
      "the winner's podium slab names the car under the driver",
    )
    truthy((await text('#root main .lede')).includes(car), 'and the standfirst names it')
    is(
      await page.$eval('#root main table', (t) => {
        const head = [...t.querySelectorAll('thead th')].map((th) => th.textContent)
        const row = t.querySelector('tbody tr')
        // Every cell of the row, the driver's row header among them (AX-21).
        return row.children[head.indexOf('Constructor')]?.textContent ?? ''
      }),
      car,
      "and the classification's Constructor cell names it for the winner",
    )

    const html = await (await fetch(`${BASE}/races/1950/3`)).text()
    is(
      html.match(/<dt>Constructor<\/dt><dd>([^<]*)<\/dd>/)?.[1] ?? '',
      car,
      'and the static Constructor fact row names it rather than an em dash',
    )
  })

  await section('/races/2026/20, /races/1955/4, /races/1976/9 and /races/1951/2  (the podium where the tiles stood, each slab with its start: VD-108)', async () => {
    /*
     * A race page opens on its podium where its tiles stood - three slabs,
     * listed first to third and stood second, first, third - and the strip's
     * other tiles follow on a line under it, the Winner's left out, since the
     * podium carries it. Where a place is shared the strip stands, Winner
     * tile and all. Each slab's start and its places made or lost are read
     * here off race_entries in SQL of its own, not through podiumStart() or
     * placesMoved(), and its given names and surname are held together to
     * the full name, so the test is not the rule it checks. The routes are a
     * race in liveries, one in national colours, one between the two eras
     * with no colour, and one with a shared third place.
     */
    const expected = (year, round) =>
      db
        .prepare(
          `SELECT e.finish_position AS place, d.full_name AS driver, d.id AS id,
                  CASE WHEN e.grid = 1 AND e.pole = 1 THEN 'from pole'
                       WHEN e.grid = 1 THEN 'from the front of the grid'
                       WHEN e.grid IS NOT NULL THEN 'from ' || e.grid ||
                            CASE WHEN e.grid % 100 BETWEEN 11 AND 13 THEN 'th'
                                 WHEN e.grid % 10 = 1 THEN 'st' WHEN e.grid % 10 = 2 THEN 'nd'
                                 WHEN e.grid % 10 = 3 THEN 'rd' ELSE 'th' END
                       WHEN e.grid_text = 'PL' THEN 'from the pit lane'
                       ELSE 'grid not recorded' END AS start,
                  CASE WHEN e.grid IS NULL OR (e.grid_text IS NOT NULL AND e.grid_text <> CAST(e.grid AS TEXT)) THEN ''
                       WHEN e.grid > e.finish_position THEN (e.grid - e.finish_position) || ' gained'
                       WHEN e.grid < e.finish_position THEN (e.finish_position - e.grid) || ' lost'
                       ELSE 'held' END AS moved
             FROM race_entries e JOIN races r ON r.id = e.race_id JOIN drivers d ON d.id = e.driver_id
            WHERE r.year = ? AND r.round = ? AND e.finish_position BETWEEN 1 AND 3
            ORDER BY e.finish_position`,
        )
        .all(year, round)
        .map((row) => `${row.place} ${row.driver} /drivers/${row.id} ${row.start} ${row.moved}`)
    const read = (root) => {
      const podium = document.querySelector(`${root} .race-podium`)
      const slabs = [...document.querySelectorAll(`${root} .race-podium ol.race-slabs > li`)]
      const said = (li) => {
        const chip = li.querySelector('.race-slab-move')
        if (!chip) return ''
        const words = chip.querySelector('.sr-only')?.textContent ?? ''
        return chip.classList.contains('held') ? 'held' : words.replace(/^(\d+) places? (gained|lost)$/, '$1 $2')
      }
      return {
        steps: slabs.map((li) => {
          const first = li.querySelector('.race-slab-first')?.textContent ?? ''
          const surname = li.querySelector('.race-slab-surname')?.textContent ?? ''
          const place = parseInt(first, 10)
          const given = first.split(' · ')[1]
          const meta = li.querySelector('.race-slab-meta > span:first-child')?.textContent ?? ''
          const href = li.querySelector('.race-slab-surname a')?.getAttribute('href') ?? ''
          return `${place} ${[given, surname].filter(Boolean).join(' ')} ${href} ${meta.split(' · ').at(-1)} ${said(li)}`
        }),
        numerals: slabs.map((li) => li.querySelector('.race-slab-num')?.textContent).join(' '),
        hidden: slabs.every((li) => li.querySelector('.race-slab-num')?.getAttribute('aria-hidden') === 'true'),
        inHeader: Boolean(document.querySelector(`${root} article.page > header .race-podium`)),
        label: podium?.querySelector(':scope > .eyebrow')?.textContent ?? null,
        tiles: [...document.querySelectorAll(`${root} dl.stats > div > dt`)].map((dt) => dt.textContent),
        also: [...document.querySelectorAll(`${root} .race-podium .race-also b`)].map((b) => b.textContent),
        alsoText: podium?.querySelector('.race-also')?.textContent ?? '',
        // Each slab as the two halves colour it: its classes and its custom
        // properties, which the text parity does not read.
        colours: slabs.map((li) => `${[...li.classList].sort().join('.')} ${(li.getAttribute('style') ?? '').replace(/\s+/g, '')}`),
        // Where each stands, and the colours its words are drawn in.
        boxes: slabs.map((li) => {
          const r = li.getBoundingClientRect()
          return { left: r.left, top: r.top, bottom: r.bottom }
        }),
        // Every line of words on a slab, each by the colour it is drawn in
        // and the opacity that would thin it.
        inks: slabs.flatMap((li, i) =>
          ['.race-slab-first', '.race-slab-surname a', '.race-slab-surname', '.race-slab-meta > span:first-child'].flatMap((part) => {
            const node = li.querySelector(part)
            if (!node) return []
            const words = getComputedStyle(node)
            return [{ part: `slab ${i + 1} ${part}`, ink: words.color, ground: getComputedStyle(li).backgroundColor, opacity: words.opacity }]
          }),
        ),
      }
    }
    // WCAG 2's ratio, from the rgb() the browser resolved.
    const rgb = (value) => (value.match(/[\d.]+/g) ?? []).slice(0, 3).map(Number)
    const lum = (value) => {
      const [r, g, b] = rgb(value).map((c) => c / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
      return 0.2126 * r + 0.7152 * g + 0.0722 * b
    }
    const ratio = (a, b) => {
      const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x)
      return (hi + 0.05) / (lo + 0.05)
    }
    const quiet = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1280, height: 900 } })
    const still = await quiet.newPage()
    for (const [route, year, round] of [['/races/2026/20', 2026, 20], ['/races/1955/4', 1955, 4], ['/races/1976/9', 1976, 9], ['/races/1951/2', 1951, 2]]) {
      const shared = one(
        `SELECT COUNT(*) FROM race_entries e JOIN races r ON r.id = e.race_id
          WHERE r.year = ? AND r.round = ? AND e.finish_position BETWEEN 1 AND 3`,
        year,
        round,
      ) !== 3
      await go(route)
      await still.goto(`${BASE}${route}`, { waitUntil: 'load' })
      const halves = [
        ['the app', await page.evaluate(read, '#root main')],
        ['the static page', await still.evaluate(read, '#prerendered')],
      ]
      is(halves[0][1].colours.length, shared ? 0 : 3, `${route}: the app draws a slab for each podium place`)
      is(halves[1][1].colours.join(' | '), halves[0][1].colours.join(' | '), `${route}: both halves colour each slab alike`)
      for (const [half, got] of halves) {
        if (shared) {
          is(got.steps.length, 0, `${route}, ${half}: a podium place held by two entries draws no podium`)
          truthy(got.tiles.includes('Winner'), `${route}, ${half}: and the strip stands, its Winner tile with it`)
          continue
        }
        is(got.steps.join(' | '), expected(year, round).join(' | '), `${route}, ${half}: the slabs stand first to third, each driver linked, with where they started and the places made or lost`)
        is(got.numerals, '1 2 3', `${route}, ${half}: each behind its place's numeral`)
        truthy(got.hidden, `${route}, ${half}: which is hidden from assistive technology, the words saying the place`)
        is(got.label, RACE_PODIUM_HEADING, `${route}, ${half}: under its label`)
        truthy(!got.inHeader, `${route}, ${half}: where the tiles stood, not in the header`)
        is(got.tiles.length, 0, `${route}, ${half}: in place of the strip — ${got.tiles.join(', ')}`)
        truthy(
          got.also[0] === 'Circuit' && got.also.includes('Pole') && got.also.includes('Fastest lap') && !got.also.includes('Winner'),
          `${route}, ${half}: whose other tiles follow on the line under it — ${got.alsoText}`,
        )
        // 2nd, 1st, 3rd from the left, on the floor of one row.
        const [one_, two, three] = got.boxes
        truthy(
          two.left < one_.left && one_.left < three.left && Math.abs(one_.bottom - two.bottom) < 1 && Math.abs(one_.bottom - three.bottom) < 1,
          `${route}, ${half}: stood second, first, third at 1280, aligned to the floor`,
        )
        truthy(one_.top < two.top && two.top < three.top, `${route}, ${half}: the winner's slab the tallest, third's the lowest`)
      }
      // The words on each slab hold 4.5:1 against it, in both themes and
      // however the theme was chosen - the reader's system, or the toggle's
      // stamp over a system that says the other - in the colours the browser
      // resolved (lib/podium.js's inkOn()), in both halves. And the focus
      // ring on the surname's link is drawn in that ink, so it holds 3:1 on
      // the slab where the accent ring would vanish into a red.
      const themes = [
        ['light', null, 'light'],
        ['dark', null, 'dark'],
        ['light', 'dark', 'dark, stamped over a light system'],
        ['dark', 'light', 'light, stamped over a dark system'],
      ]
      for (const [half, target, root] of shared ? [] : [['the app', page, '#root main'], ['the static page', still, '#prerendered']]) {
        for (const [scheme, stamp, said] of themes) {
          await target.emulateMedia({ colorScheme: scheme })
          await target.evaluate((value) => {
            if (value) document.documentElement.dataset.theme = value
            else delete document.documentElement.dataset.theme
          }, stamp)
          const { inks } = await target.evaluate(read, root)
          const under = inks
            .map((k) => ({ ...k, r: ratio(k.ink, k.ground) }))
            .filter((k) => k.r < 4.5 || k.opacity !== '1')
            .map((k) => `${k.part}: ${k.ink} on ${k.ground}, ${k.r.toFixed(2)}:1 at opacity ${k.opacity}`)
          truthy(inks.length >= 9 && under.length === 0, `${route}, ${half}, ${said}: every line on every slab clears 4.5:1 on it${under.length ? `; ${under.join('; ')}` : ''}`)
          await target.keyboard.press('Shift')
          await target.focus(`${root} .race-slab-1 .race-slab-surname a`)
          const ring = await target.evaluate((sel) => {
            const a = document.querySelector(sel)
            const s = getComputedStyle(a)
            return { visible: a.matches(':focus-visible'), style: s.outlineStyle, colour: s.outlineColor, ground: getComputedStyle(a.closest('li')).backgroundColor }
          }, `${root} .race-slab-1 .race-slab-surname a`)
          truthy(
            ring.visible && ring.style !== 'none' && ratio(ring.colour, ring.ground) >= 3,
            `${route}, ${half}, ${said}: the winner's link shows a focus ring that holds 3:1 on the slab — ${ring.style} ${ring.colour} on ${ring.ground}, ${ratio(ring.colour, ring.ground).toFixed(2)}:1`,
          )
        }
        await target.evaluate(() => delete document.documentElement.dataset.theme)
        await target.emulateMedia({ colorScheme: 'light' })
      }
    }
    // On a phone the slabs stack in reading order, first at the top.
    await page.setViewportSize({ width: 400, height: 900 })
    await go('/races/2026/20')
    const phone = (await page.evaluate(read, '#root main')).boxes
    truthy(
      phone.length === 3 && phone[0].bottom <= phone[1].top && phone[1].bottom <= phone[2].top && phone.every((b) => b.left === phone[0].left),
      'at 400 px the slabs stack first, second, third, each at full width',
    )
    await page.setViewportSize({ width: 1280, height: 900 })
    await quiet.close()
  })

  await section('/seasons/1950 and /drivers/parsons  (the Indianapolis 500 names its car off the race page too)', async () => {
    /*
     * AF-64 made the race page name the car of a winner with no constructor
     * row; the season calendar and the driver page read their own queries and
     * still dashed it, so a reader saw an em dash become "Kurtis
     * Kraft-Offenhauser" one click later (AF-68). Each table is read in both
     * halves, by the cell under its column in the row for the race.
     */
    const car = one(
      `SELECT e.entrant FROM race_entries e JOIN races r ON r.id = e.race_id
        WHERE r.year = 1950 AND r.round = 3 AND e.finish_position = 1 AND e.driver_id = 'parsons'`,
    )
    truthy(car, `the winning entry names a car — "${car}"`)

    // [heading, the column that finds the row, its value, the column read]
    const cellUnder = (root, [heading, keyColumn, key, column]) => {
      const h2 = [...root.querySelectorAll('h2')].find((h) => h.textContent.trim().startsWith(heading))
      if (!h2) return `no heading "${heading}"`
      const table = [...root.querySelectorAll('table')].find(
        (t) => h2.compareDocumentPosition(t) & Node.DOCUMENT_POSITION_FOLLOWING,
      )
      if (!table) return `no table under "${heading}"`
      // A sorted column's button carries its arrow in the header's text, and
      // the column heads are the head's last row, under any groups (VD-106).
      const heads = [...table.querySelectorAll('thead tr:last-child th')].map((th) => th.textContent.replace(/[\u25b2\u25bc\s]+$/, '').trim())
      const at = (label) => heads.indexOf(label)
      const row = [...table.querySelectorAll('tbody tr')].find((tr) => tr.children[at(keyColumn)]?.textContent.trim() === key)
      if (!row) return `no row with ${keyColumn} ${key} under "${heading}"`
      return row.children[at(column)]?.textContent.trim() ?? `no ${column} column under "${heading}"`
    }
    const served = async (route, reads) => {
      const html = await (await fetch(`${BASE}${route}`)).text()
      return page.evaluate(
        `(${JSON.stringify(reads)}).map((read) => (${cellUnder.toString()})(new DOMParser().parseFromString(${JSON.stringify(html)}, 'text/html').getElementById('prerendered'), read))`,
      )
    }

    const calendar = ['The calendar', 'R', '3', 'Constructor']
    await go('/seasons/1950', '1950')
    is(await page.$eval('#root main', cellUnder, calendar), car, "/seasons/1950: the calendar's Constructor cell names the car on round 3")
    is((await served('/seasons/1950', [calendar]))[0], car, 'and the static calendar names it rather than an em dash')

    const bySeason = ['Season by season', 'Season', '1950', 'Constructor']
    const everyEntry = ['Every entry', 'Season', '1950', 'Constructor']
    await go('/drivers/parsons', 'Parsons')
    await page.waitForFunction(
      () => [...document.querySelectorAll('#root main h2')].some((h) => h.textContent.startsWith('Every entry')),
      null,
      { timeout: 20000 },
    )
    is(await page.$eval('#root main', cellUnder, everyEntry), car, '/drivers/parsons: "Every entry" names the car of the 1950 win')
    is(await page.$eval('#root main', cellUnder, bySeason), car, 'and "Season by season" names it for 1950')
    is(
      await page.$eval('#root main', cellUnder, ['Where each championship finished', 'Season', '1950', 'Constructor']),
      car,
      "and so does the championship chart's table, where no constructor is resolved that season",
    )
    const [staticSeason, staticEntries] = await served('/drivers/parsons', [bySeason, everyEntry])
    is(staticSeason, car, 'and the static "Season by season" names it')
    is(staticEntries, car, 'and the static "Every entry" names it')
  })

  await section('/races/2021/10  (pole is not the fastest qualifier)', async () => {
    await go('/races/2021/10')
    const front = await page.content()
    truthy(front.includes('Fastest qualifier'), 'the page distinguishes pole from the fastest qualifier')
    truthy(
      front.includes(one(`SELECT d.full_name FROM qualifying q JOIN drivers d ON d.id = q.driver_id
                         JOIN races r ON r.id = q.race_id
                        WHERE r.year = 2021 AND r.round = 10 AND q.position = 1`)),
      'and names the driver who actually set the time',
    )

    truthy(front.includes('set by the sprint'), 'and says the sprint set the grid')

    /*
     * CD-36, the other side of it: every one of these twenty entries has a
     * chassis and a status, so the classification has no blank to explain and
     * carries no footnote at all. 402 of the 1,163 completed races are this
     * page, and each of them used to carry two sentences about blanks it does
     * not have.
     */
    is(
      count(`SELECT COUNT(*) FROM race_entries e JOIN races r ON r.id = e.race_id
              WHERE r.year = 2021 AND r.round = 10 AND e.chassis_id IS NULL`),
      0,
      'no entry on this page is missing its chassis',
    )
    const static21 = await (await fetch(`${BASE}/races/2021/10`)).text()
    is(front.includes(CHASSIS_NOTE) || front.includes(OUT_NOTE), false, 'the app prints no footnote')
    is(static21.includes(CHASSIS_NOTE) || static21.includes(OUT_NOTE), false, 'nor does the static page')

    /*
     * The one race where the credited pole-sitter did not start from the front:
     * a 2022 sprint weekend, pole to the fastest qualifier, grid 1 to the sprint
     * winner. Pole and grid 1 are two columns for this reason, and the page has
     * to show both or the classification's grid column contradicts the summary.
     */
  })

  await section('/races/2022/21  (pole is not the car at grid 1)', async () => {
    await go('/races/2022/21')
    truthy((await page.content()).includes('Started first'), 'the page names the car that started from the front')

  })

  await section('/races', async () => {
    await go('/races', 'Races')
    is((await tableRows())[0], count('SELECT COUNT(*) FROM races'), 'every race is listed')

  })

  // ---------------------------------------------------------------- people

  await section('/drivers', async () => {
    await go('/drivers', 'Drivers')
    truthy(
      await page.waitForSelector('[role="group"][aria-label="Filter drivers by kind"] button', { timeout: 20000 }).catch(() => null),
      'the kind filter is a named group of toggle buttons',
    )
    is((await tableRows())[0], count('SELECT COUNT(*) FROM drivers'), 'the driver register')
    {
      const top = db.prepare('SELECT full_name, wins FROM drivers ORDER BY wins DESC, podiums DESC LIMIT 1').get()
      const first = await page.$eval('#root main tbody tr', (tr) => tr.textContent)
      truthy(first.includes(top.full_name), `the register opens on the most successful driver, ${top.full_name}`)
      const heads = await page.$$eval('#root main thead th', (ths) => ths.map((th) => th.textContent.trim()))
      // One word for the derived count, here and in the strip on the driver's
      // page: a race_entries row is an entry, not a start, and the published
      // `entries`/`starts` columns stay off the register.
      truthy(heads.includes('Entries') && !heads.includes('Races') && !heads.includes('Starts'), 'Entries is counted from the race records; Races and Starts are gone')
      // The grid filter keeps the current grid - it matched nobody for a
      // version, testing last_season against a year the open span never holds.
      //
      // The season is meta.current_season, what data/current.py declares, and
      // the set is that season's entry list (IA-19, CR-07). NOT MAX(year) over
      // the completed races: that names last season for the whole of a winter,
      // while the chip beside it on /circuits would be naming this one.
      const latest = one("SELECT value FROM meta WHERE key = 'current_season'")
      const gridCount = count(
        'SELECT COUNT(DISTINCT driver_id) FROM season_entries WHERE year = ?',
        latest,
      )
      truthy(gridCount > 0, `there is a ${latest} grid to keep`)
      const rowsAre = (n) => page.waitForFunction((n) => document.querySelector('#root main .table-wrap')?.dataset.rows === String(n), n, { timeout: 10000 })
      await page.click(`[role="group"][aria-label="Filter drivers by kind"] button:has-text("On the ${latest} grid")`)
      await rowsAre(gridCount)
      is((await tableRows())[0], gridCount, `the grid filter keeps the ${gridCount} drivers entered in ${latest}`)
      await page.click('[role="group"][aria-label="Filter drivers by kind"] button:has-text("All")')
      await rowsAre(count('SELECT COUNT(*) FROM drivers'))
      const entries = one('SELECT COUNT(*) FROM race_entries WHERE driver_id = (SELECT id FROM drivers ORDER BY wins DESC, podiums DESC LIMIT 1)')
      is(
        await page.$eval('#root main tbody tr td:nth-child(5)', (td) => Number(td.textContent.replace(/[^0-9]/g, ''))),
        entries,
        `${top.full_name}'s Entries is the race-record count`,
      )
      const html = await (await fetch(`${BASE}/drivers`)).text()
      // fromColumns() gives a numeric header its alignment class, so the tag
      // carries attributes, and its glossary key comes before the word
      // (CD-47); the word is what is being checked.
      truthy(/<th scope="col"[^>]*>(?:<a class="key"[^>]*><\/a>)?Entries<\/th>/.test(html) && !/<th scope="col"[^>]*>Races<\/th>/.test(html), 'the static register uses the same word')
      const firstStatic = html.slice(html.indexOf('<tbody>'), html.indexOf('</tr>', html.indexOf('<tbody>')))
      truthy(firstStatic.includes(top.full_name), 'the static register opens on the same driver')
      // Row for row, not only the first: the tie-break must collate as SQLite
      // does, or 518 of 862 positions differ while the first row agrees.
      await page.click('#root main .table-foot button.more')
      await page.waitForFunction(() => document.querySelectorAll('#root main tbody tr').length > 150, null, { timeout: 20000 })
      const appOrder = await page.$$eval('#root main tbody tr > :first-child', (cells) => cells.map((c) => c.textContent.trim()))
      const staticOrder = ([...html.matchAll(/<tbody>[\s\S]*?<\/tbody>/g)][0][0].match(/<tr>[\s\S]*?<\/tr>/g) ?? []).map(
        (tr) =>
          tr
            .match(/<(?:td|th)[^>]*>([\s\S]*?)<\/(?:td|th)>/)[1]
            .replace(/<[^>]+>/g, '')
            .replace(/&#39;/g, "'")
            .replace(/&quot;/g, '"')
            .replace(/&amp;/g, '&')
            .trim(),
      )
      is(
        appOrder.findIndex((name, k) => name !== staticOrder[k]),
        -1,
        `the static register is in the app's order for all ${appOrder.length} rows (first difference at)`,
      )

      // AF-193: Born, after Nationality - the date in a <time>, then the age
      // on the app's own day for a driver with no date of death and the age
      // at death, marked, for one with. The ages are worked out here in SQL,
      // not by the bornAge() the page uses. The static half writes its ages
      // on the build's day, and is compared with the app at that clock in
      // *Static tables are the app's tables*.
      const appDay = await page.evaluate(() => {
        const d = new Date()
        const two = (v) => String(v).padStart(2, '0')
        return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`
      })
      const heads2 = await page.$$eval('#root main thead th', (ths) => ths.map((th) => th.textContent.replace(/[▲▼]/g, '').trim()))
      is(heads2.indexOf('Born'), heads2.indexOf('Nationality') + 1, 'Born is the column after Nationality')
      const bornCells = await page.$$eval(
        '#root main tbody tr',
        (trs, at) =>
          trs.map((tr) => ({
            id: tr.querySelector('a[href^="/drivers/"]')?.getAttribute('href').slice('/drivers/'.length),
            text: tr.children[at].textContent.replace(/\s+/g, ' ').trim(),
            time: tr.children[at].querySelector('time')?.getAttribute('datetime') ?? null,
          })),
        heads2.indexOf('Born'),
      )
      const aged = new Map(
        db
          .prepare(
            `SELECT id, born, died,
                    CAST(strftime('%Y', COALESCE(died, ?1)) AS INTEGER) - CAST(strftime('%Y', born) AS INTEGER)
                      - (strftime('%m-%d', COALESCE(died, ?1)) < strftime('%m-%d', born)) AS age
               FROM drivers`,
          )
          .all(appDay)
          .map((d) => [d.id, d]),
      )
      const wrongBorn = bornCells.filter(({ id, text: shown, time }) => {
        const d = aged.get(id)
        if (!d) return true
        if (d.born === null) return shown !== '—' || time !== null
        return time !== d.born || shown !== `${houseDate(d.born)} (${d.died === null ? '' : 'died '}${d.age})`
      })
      is(bornCells.length, count('SELECT COUNT(*) FROM drivers'), 'every row of the register carries a Born cell')
      is(
        wrongBorn.map((c) => `${c.id}: ${c.text}`).slice(0, 3).join('; '),
        '',
        `each Born cell is the date in a <time> and the age on ${appDay}, or at death (the wrong ones)`,
      )
      truthy(
        bornCells.some((c) => c.text.includes('(died ')) && bornCells.some((c) => /\(\d+\)$/.test(c.text)),
        'the register holds both kinds of age: a living driver’s and one at death',
      )
      truthy(/<th scope="col"[^>]*>Born<\/th>/.test(html), 'the static register has the Born column too')

      // AF-194: the flag before the nationality, in both halves. Every row
      // still says its country's name, and the flag beside it is decoration;
      // Rhodesia's is an empty slot, and its name keeps the column's line.
      // Read off the app's own rows and off the served HTML parsed in the
      // page, by one function, so the two are held to one reading.
      const codes = new Map(db.prepare('SELECT id, nationality, nationality_code FROM drivers').all().map((d) => [d.id, d]))
      const flagCells = ([source, at]) => {
        const table = source ? new DOMParser().parseFromString(source, 'text/html').querySelector('main table') : document.querySelector('#root main table')
        return [...table.querySelectorAll('tbody tr')].map((tr) => {
          const cell = tr.children[at]
          const img = cell.querySelector('img')
          return {
            id: tr.querySelector('a[href^="/drivers/"]').getAttribute('href').slice('/drivers/'.length),
            text: cell.textContent.trim(),
            src: img?.getAttribute('src') ?? null,
            alt: img?.getAttribute('alt') ?? null,
            size: img ? `${img.getAttribute('width')}x${img.getAttribute('height')}` : null,
            slot: cell.querySelectorAll('.flag').length,
          }
        })
      }
      for (const [half, source] of [['app', null], ['static page', html]]) {
        const cells = await page.evaluate(flagCells, [source, heads2.indexOf('Nationality')])
        is(cells.length, codes.size, `every row of the ${half}'s register has a nationality cell`)
        const wrong = cells.filter((c) => {
          const d = codes.get(c.id)
          if (!d) return true
          if (d.nationality === null) return c.text !== '—' || c.slot !== 0
          if (c.text !== d.nationality || c.slot !== 1) return true
          const file = FLAGS[d.nationality_code]
          return file ? c.src !== `/flags/${file}.svg` || c.alt !== '' || c.size !== '18x12' : c.src !== null
        })
        is(wrong.map((c) => `${c.id}: ${c.text} ${c.src}`).slice(0, 3).join('; '), '', `the ${half} draws each flag beside its country's name, with an empty alt (the wrong ones)`)
        is(
          cells.filter((c) => c.src === null && codes.get(c.id)?.nationality === 'Rhodesia').length,
          count("SELECT COUNT(*) FROM drivers WHERE nationality = 'Rhodesia'"),
          `the ${half} draws no flag for Rhodesia`,
        )
      }
      const served = await page.evaluate(async (files) => {
        const bad = []
        for (const file of files) {
          const img = new Image()
          img.src = `/flags/${file}.svg`
          if (!(await img.decode().then(() => img.naturalWidth > 0, () => false))) bad.push(file)
        }
        return bad
      }, Object.values(FLAGS))
      is(served.join(', '), '', 'every flag the register can draw is served and decodes (the ones that do not)')
      truthy((await (await fetch(`${BASE}/flags/SOURCES.txt`)).text()).includes('GB.svg  public domain'), 'the list of where each came from is served beside the flags')
      const nameLeft = (name) =>
        page.evaluate((name) => {
          const at = [...document.querySelectorAll('#root main thead th')].findIndex((th) => th.textContent.startsWith('Nationality'))
          const cell = [...document.querySelectorAll('#root main tbody tr')].map((tr) => tr.children[at]).find((td) => td.textContent.trim() === name)
          const range = document.createRange()
          range.selectNodeContents([...cell.childNodes].find((n) => n.nodeType === Node.TEXT_NODE))
          return Math.round(range.getBoundingClientRect().left)
        }, name)
      is(await nameLeft('Rhodesia'), await nameLeft('Germany'), 'Rhodesia’s name starts where the other names do')
    }
    // Filtering the register to nothing is an ordinary act and must not crash
    // the page: the first cut of the scroll fade declared its hooks after the
    // empty-state return, and React threw on the first empty search.
    await page.fill('input[type="search"]', 'zzzz-no-such-driver')
    const emptied = await page.waitForSelector('#root main .state.is-empty', { timeout: 10000 })
    truthy(await page.$('#root main h1'), 'a register filtered to no rows shows its empty state, and the page stands')
    // IX-28: that state names the filter that emptied the register and offers
    // the way back. "Nothing recorded." did neither, and read as a claim about
    // the database rather than about the search box (CD-17).
    const said = (await emptied.textContent()).trim()
    truthy(
      said.includes('zzzz-no-such-driver'),
      `the filtered empty state names the term that emptied it - "${said}"`,
    )
    const clear = await page.$('#root main .state.is-empty button')
    truthy(clear, 'the filtered empty state offers a way back out of the filters')
    await clear.click()
    await page.waitForSelector('#root main tbody tr', { timeout: 10000 })
    is(
      await page.$eval('input[type="search"]', (node) => node.value),
      '',
      'Clear filters empties the search box and the register comes back',
    )

  })

  // IA-25: the three registers take an era, by the season it begins in. The
  // expected sets are worked out here from the raw rows - race years per
  // driver and constructor, the chassis's printed span - not by running the
  // query's own era column.
  await section('/drivers?era=  (the era filter on three registers: IA-25)', async () => {
    const eras = db.prepare('SELECT from_year, to_year FROM eras ORDER BY from_year').all()
    const within = (era, year) => year >= era.from_year && (era.to_year === null || year <= era.to_year)
    const touches = (era, from, to) => from !== null && (era.to_year === null || from <= era.to_year) && (to === null || to >= era.from_year)
    const rowsAre = (n) =>
      page.waitForFunction((n) => document.querySelector('#root main .table-wrap')?.dataset.rows === String(n), n, { timeout: 10000 })
    const racedYears = (column) => {
      const years = new Map()
      for (const { id, year } of db.prepare(`SELECT DISTINCT e.${column} AS id, r.year FROM race_entries e JOIN races r ON r.id = e.race_id WHERE e.${column} IS NOT NULL`).all()) {
        years.set(id, [...(years.get(id) ?? []), year])
      }
      return years
    }
    const placed = (era, years, from, to) => (years ? years.some((y) => within(era, y)) : touches(era, from, to))

    const sixties = eras.find((e) => e.from_year === 1966)
    const driverYears = racedYears('driver_id')
    const drivers = db.prepare('SELECT id, first_season, last_season FROM drivers').all()
    const expectDrivers = drivers.filter((d) => placed(sixties, driverYears.get(d.id), d.first_season, d.last_season)).length
    await go('/drivers?era=1966', 'Drivers')
    await rowsAre(expectDrivers)
    pass(`/drivers?era=1966 keeps the ${expectDrivers} drivers placed in 1966-1976`)
    is(
      await page.$$eval('#root main .filters select[aria-label="Era"] option', (os) => os.length),
      eras.length + 1,
      'the era select offers every era and "Every era"',
    )

    // A span hides a gap: Alfa Romeo's runs 1950-1985 and it raced no
    // season of 1966-1976, so the era leaves it out.
    const teamYears = racedYears('constructor_id')
    const teams = db.prepare('SELECT id, name, first_entry, last_entry FROM constructors').all()
    const expectTeams = teams.filter((k) => placed(sixties, teamYears.get(k.id), k.first_entry, k.last_entry))
    await go('/constructors?era=1966', 'Constructors')
    await rowsAre(expectTeams.length)
    pass(`/constructors?era=1966 keeps the ${expectTeams.length} constructors placed in 1966-1976`)
    const alfa = teams.find((k) => k.id === 'alfa-romeo')
    if (alfa && touches(sixties, alfa.first_entry, alfa.last_entry) && !expectTeams.includes(alfa)) {
      const names = await page.$$eval('#root main tbody tr > :first-child', (cells) => cells.map((c) => c.textContent.trim()))
      truthy(!names.some((n) => n.startsWith(alfa.name)), `${alfa.name}, whose span covers the era and whose races do not, is not in it`)
    }

    const chassis = db.prepare('SELECT first_year, last_year FROM chassis').all()
    const expectChassis = chassis.filter((c) => touches(sixties, c.first_year, c.last_year)).length
    await go('/cars?era=1966', 'Cars')
    await rowsAre(expectChassis)
    pass(`/cars?era=1966 keeps the ${expectChassis} chassis whose seasons touch 1966-1976`)

    // A year inside an era but not its start is not a key, and is dropped
    // rather than emptying the register under a select reading "Every era".
    await go('/drivers?era=1970', 'Drivers')
    await rowsAre(drivers.length)
    is(await page.$eval('#root main .filters select[aria-label="Era"]', (s) => s.value), '', 'an unknown era is dropped and the select says so')

  })

  await section('/drivers/<id>  (a stored total and why the records differ: DA-43)', async () => {
    // DA-43: a stored total the race records do not equal is shown with its
    // reason, the explained ones in an aside of their own after the open
    // ones, in both renderers. Read off the database, not typed: the driver
    // is one with an open and an explained stored-total row both.
    const both = db
      .prepare(
        `SELECT x.id, x.full_name FROM drivers x
          WHERE EXISTS (SELECT 1 FROM discrepancies d WHERE d.subject = x.full_name AND d.kind = 'stored-total' AND d.status = 'open')
            AND EXISTS (SELECT 1 FROM discrepancies d WHERE d.subject = x.full_name AND d.kind = 'stored-total' AND d.status = 'explained')
          ORDER BY x.id LIMIT 1`,
      )
      .get()
    truthy(both !== undefined, 'some driver has an open stored total and an explained one')
    if (both) {
      const want = db
        .prepare(
          `SELECT d.status, d.stored_value || '/' || d.derived_value AS pair FROM discrepancies d JOIN drivers x ON x.full_name = d.subject
            WHERE x.id = ? AND d.kind = 'stored-total' AND d.status IN ('open', 'explained') ORDER BY d.status = 'explained', d.id`,
        )
        .all(both.id)
      const pairs = want.map((r) => r.pair).join(',')
      await go(`/drivers/${both.id}`, both.full_name)
      const asides = await page.$$eval('#root main aside.disagreement', (nodes) =>
        nodes.map((a) => ({
          heading: a.querySelector('h2')?.textContent ?? '',
          settle: a.querySelectorAll('a[href*="/issues/new"]').length,
          pairs: [...a.querySelectorAll('.disagreement-pair')].map((p) =>
            [...p.querySelectorAll('span')].filter((s) => !s.classList.contains('disagreement-vs')).map((s) => s.textContent).join('/'),
          ),
        })),
      )
      is(asides.length, 2, `/drivers/${both.id}: an aside for the open rows and one for the explained`)
      is(asides.flatMap((a) => a.pairs).join(','), pairs, `/drivers/${both.id}: every stored total the records differ from, open ones first`)
      truthy(
        asides.length === 2 && asides[0].settle > 0 && asides[1].settle === 0 && asides[1].heading.includes('and why they differ'),
        'the open aside asks a reader to settle it and the explained one does not',
      )
      const html = await (await fetch(`${BASE}/drivers/${both.id}`)).text()
      const statics = [...html.matchAll(/<aside class="disagreement"[\s\S]*?<\/aside>/g)].map((m) => m[0])
      const staticPairs = statics.flatMap((a) =>
        [...a.matchAll(/disagreement-pair num"><span>([^<]*)<\/span><span class="disagreement-vs">against<\/span><span>([^<]*)<\/span>/g)].map(
          (m) => `${m[1]}/${m[2]}`,
        ),
      )
      is(statics.length, 2, `the static /drivers/${both.id} has the same two asides`)
      is(staticPairs.join(','), pairs, 'carrying the same readings in the same order')
    }
  })

  await section('/drivers/hamilton /drivers/fangio  (the portrait beside the heading: PD-18)', async () => {
    const portrait = db.prepare(DRIVER_PORTRAIT).all('hamilton').filter(canShow)
    is(portrait.length, 1, 'Hamilton has a portrait to show')
    const name = one("SELECT full_name FROM drivers WHERE id = 'hamilton'")
    await go('/drivers/hamilton', 'Hamilton')
    // Measured on each side of the breakpoint: beside the heading from 768,
    // at the header's foot below it, and never larger than the 120 px it is there
    // to be. The credit is read for clipping at the narrowest, because the
    // figure hides what overflows it and the credit is owed.
    const before = page.viewportSize()
    for (const [width, beside] of [
      [1280, true],
      [768, true],
      [400, false],
      [320, false],
    ]) {
      await page.setViewportSize({ width, height: 900 })
      const drawn = await page.$$eval('#root main figure.photo', (figures) =>
        figures.map((figure) => {
          const header = figure.closest('header')
          const box = (n) => n.getBoundingClientRect()
          const img = figure.querySelector('img')
          const caption = figure.querySelector('figcaption')
          return {
            inHeader: Boolean(header),
            alt: img.alt,
            caption: caption.textContent,
            width: box(img).width,
            beside: header ? box(figure).left >= box(header.querySelector('h1')).right : null,
            under: header ? box(figure).top >= box(header.querySelector('.livery-band')).bottom : null,
            clipped: caption.scrollWidth > caption.clientWidth || box(caption).bottom > box(figure).bottom + 0.5,
          }
        }),
      )
      is(drawn.length, 1, `at ${width} the app draws one photograph`)
      const [shown] = drawn
      if (!shown || !portrait[0]) continue
      truthy(shown.inHeader && (beside ? shown.beside : shown.under), `at ${width} it stands ${beside ? 'beside the heading' : 'at the foot of the header'}`)
      truthy(shown.width >= 90 && shown.width <= 120, `at ${width} it is a thumbnail (${Math.round(shown.width)} px)`)
      truthy(!shown.clipped, `at ${width} its credit is whole`)
      is(shown.alt, portraitAlt(name), `at ${width} its alt names the driver, not the file`)
      truthy(
        shown.caption.includes(attribution(portrait[0])) &&
          shown.caption.includes(portrait[0].licence.trim()) &&
          shown.caption.includes(fileTitle(portrait[0].file_name)),
        `at ${width} its caption names the file, the photographer and the licence`,
      )
    }
    // The photograph that does not arrive: the sentence takes its place and
    // the credit is still whole, at the width where the two share a grid.
    const offline = await browser.newContext({ viewport: { width: 320, height: 900 } })
    const refused = await offline.newPage()
    await refused.route(/(thumb|upload|commons)\.wikimedia\.org/, (route) => route.abort())
    await refused.goto(`${BASE}/drivers/hamilton`, { waitUntil: 'domcontentloaded' })
    await refused.waitForSelector("#root main figure.photo[data-state='failed']", { timeout: 30000 })
    const failed = await refused.$eval('#root main figure.photo', (figure) => {
      const box = (n) => n.getBoundingClientRect()
      const sentence = figure.querySelector('.photo-failed')
      const caption = figure.querySelector('figcaption')
      return {
        full: Math.abs(box(sentence).width - box(figure).width) < 1,
        below: box(caption).top >= box(sentence).bottom,
        // Under a sentence, not beside a picture, so with no gutter to one.
        flush: getComputedStyle(caption).paddingLeft === '0px',
        whole: caption.scrollWidth <= caption.clientWidth && box(caption).bottom <= box(figure).bottom + 0.5,
      }
    })
    truthy(failed.full && failed.below && failed.flush && failed.whole, `a portrait that did not arrive says so across the block, its credit whole under it (${JSON.stringify(failed)})`)
    await offline.close()
    await page.setViewportSize(before)
    const header = /<header>([\s\S]*?)<\/header>/.exec(await (await fetch(`${BASE}/drivers/hamilton`)).text())?.[1] ?? ''
    truthy(header.includes('<div class="page-photo page-portrait"><figure class="photo">'), 'the static page draws it in the header too')
    // A driver outside the pilot, which is most of the register: no portrait,
    // and no frame where one would be.
    is(db.prepare(DRIVER_PORTRAIT).all('fangio').length, 0, 'Fangio has no portrait')
    await go('/drivers/fangio', 'Fangio')
    is(await page.$$eval('#root main figure.photo, #root main .page-photo', (n) => n.length), 0, 'and his page draws none, and no empty frame')
  })

  await section('/drivers/senna', async () => {
    await go('/drivers/senna', 'Ayrton Senna')
    const senna = await tableRows()
    is(
      senna[senna.length - 1],
      count('SELECT COUNT(*) FROM race_entries WHERE driver_id = ?', 'senna'),
      "every one of Senna's entries",
    )
    const sennaWins = count("SELECT COUNT(*) FROM race_entries WHERE driver_id = 'senna' AND finish_position = 1")
    truthy(
      (await page.$$eval('#root main .stats dd', (n) => n.map((x) => x.textContent))).includes(String(sennaWins)),
      `wins derived from the race records — ${sennaWins}`,
    )

    // A driver with no lede gets a description built from the race records —
    // the entry count the strip derives — and never "0 wins, 0 poles" read off
    // the published columns the page labels as such. The first NULL-notes
    // driver by id, so the check survives any one note being written.
    {
      const quiet = db
        .prepare(
          `SELECT d.id, d.full_name FROM drivers d
          WHERE d.notes IS NULL AND EXISTS (SELECT 1 FROM race_entries e WHERE e.driver_id = d.id)
          ORDER BY d.id LIMIT 1`,
        )
        .get()
      if (quiet) {
        note(`\n/drivers/${quiet.id}  (a lede-less driver's description is derived)`)
        const entries = count('SELECT COUNT(*) FROM race_entries WHERE driver_id = ?', quiet.id)
        const html = await (await fetch(`${BASE}/drivers/${quiet.id}`)).text()
        const description = (html.match(/<meta name="description" content="([^"]*)" \/>/)?.[1] ?? '')
          .replace(/&#39;/g, "'")
          .replace(/&quot;/g, '"')
          .replace(/&lt;/g, '<')
          .replace(/&gt;/g, '>')
          .replace(/&amp;/g, '&')
        truthy(
          description.startsWith(quiet.full_name) &&
            description.includes(`Entered ${entries} championship Grand`),
          `the description names the ${entries} entries the records hold — "${description}"`,
        )
        truthy(!/\b0 (wins|poles)\b/.test(description), 'and does not read "0 wins" or "0 poles" off a published column')
        truthy(/\.$/.test(description), 'and ends at a sentence')
        // A published entry count exists for 38 of the 862 drivers and a
        // published start count for 31. The row appears exactly where one
        // does: an em dash there claimed nobody had established a figure the
        // strip above counts, on 824 pages (CD-37). Both renderers read
        // record() in queries/driver.js, so this pins the pair.
        const held = db.prepare('SELECT entries, starts FROM drivers WHERE id = ?').get(quiet.id)
        is(
          html.includes('<dt>Entries (published)</dt>'),
          held.entries !== null,
          'the static facts carry a published entry count only where the register holds one',
        )
        is(
          html.includes('<dt>Starts (published)</dt>'),
          held.starts !== null,
          'and a published start count only where it holds one',
        )
        const published = db
          .prepare('SELECT id FROM drivers WHERE entries IS NOT NULL AND starts IS NOT NULL ORDER BY id LIMIT 1')
          .get()
        const publishedHtml = await (await fetch(`${BASE}/drivers/${published.id}`)).text()
        truthy(
          publishedHtml.includes('<dt>Entries (published)</dt>') &&
            publishedHtml.includes('<dt>Starts (published)</dt>'),
          `and both rows stand on a driver who has them — /drivers/${published.id}`,
        )

        // A DATE OF DEATH A LIVING DRIVER DOES NOT HAVE IS NOT A MISSING FACT.
        // 310 pages read "Died —" directly above "Status active" or
        // "Status retired", which is the em-dash convention contradicting the
        // row beneath it; a deceased driver with no date keeps the dash,
        // because there it is true (CD-37).
        const living = db
          .prepare("SELECT id FROM drivers WHERE status IN ('active', 'retired') ORDER BY id LIMIT 1")
          .get()
        const dead = db
          .prepare("SELECT id FROM drivers WHERE status = 'deceased' AND died IS NULL ORDER BY id LIMIT 1")
          .get()
        truthy(
          !(await (await fetch(`${BASE}/drivers/${living.id}`)).text()).includes('<dt>Died</dt>'),
          `a living driver's page has no Died row — /drivers/${living.id}`,
        )
        if (dead) {
          truthy(
            (await (await fetch(`${BASE}/drivers/${dead.id}`)).text()).includes('<dt>Died</dt>'),
            `and a death nobody has dated keeps its em dash — /drivers/${dead.id}`,
          )
        }

        // LV-03: a practice-only driver is F1DB's row with no death on it, so
        // is read as living too; the page says what they are, in the notice
        // and in the Status row, and draws no race record to look for.
        const friday = db
          .prepare("SELECT id FROM drivers WHERE practice_only = 1 AND status IS NULL AND died IS NULL ORDER BY id LIMIT 1")
          .get()
        if (friday) {
          const fridayHtml = await (await fetch(`${BASE}/drivers/${friday.id}`)).text()
          truthy(!fridayHtml.includes('<dt>Died</dt>'), `a practice-only driver's page has no Died row — /drivers/${friday.id}`)
          truthy(fridayHtml.includes('Practice only.'), `and opens on the practice-only notice — /drivers/${friday.id}`)
          truthy(fridayHtml.includes('<h2>Practice sessions</h2>'), `and lists the sessions they drove — /drivers/${friday.id}`)
        } else fail('no practice-only driver to check the page of')

        // PD-16: the same sentence is the page's OPENING one, in both
        // renderers, from lede() in queries/driver.js. Before this the 699
        // note-less pages opened straight onto the strip of tiles.
        const staticLede = (html.match(/<h1>[^<]*<\/h1>\s*<p class="lede">([^<]*)<\/p>/)?.[1] ?? '')
          .replace(/&#39;/g, "'")
          .replace(/&quot;/g, '"')
          .replace(/&amp;/g, '&')
        truthy(
          staticLede.startsWith(`Entered ${entries} championship Grand`),
          `the static page opens on the derived sentence — "${staticLede}"`,
        )
        await go(`/drivers/${quiet.id}`, quiet.full_name)
        is(await text('#root main .lede'), staticLede, 'and the app opens on the same sentence')
      }
    }

    // The override: a driver with a note keeps it as the lede, in both halves.
    {
      const written = db
        .prepare(
          `SELECT id, full_name, notes FROM drivers
            WHERE notes IS NOT NULL AND TRIM(notes) <> '' ORDER BY id LIMIT 1`,
        )
        .get()
      note(`\n/drivers/${written.id}  (a written note is still the lede)`)
      await go(`/drivers/${written.id}`, written.full_name)
      is(await text('#root main .lede'), written.notes, 'the app shows the written note, not the derived sentence')
      const html = await (await fetch(`${BASE}/drivers/${written.id}`)).text()
      truthy(
        !html.includes('<p class="lede">Entered '),
        'and the static page does not overwrite it with the derived sentence',
      )
    }

  })

  /*
   * DA-50. The rows a race's classification marks are the same rows a
   * driver's "Every entry" prints, with the same 0 in a paid place, so the
   * table marks them and its footer gives the reason, in both halves; a
   * career with no note has neither.
   *
   * CR-112. A figure the page prints from a source its row does not cite is
   * cited in claims, and the citation names that source: a published total's
   * article on /drivers/ascari, an entry's note, pole and fastest lap.
   */
  await section('/drivers/pescarolo /drivers/ascari  (why a paid place paid nothing, and the claims behind the page: DA-50, CR-112)', async () => {
    const entriesTable = () =>
      page.evaluate((spoken) => {
        const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.trim().startsWith('Every entry'))
        const box = h2.closest('section')
        const marked = [...box.querySelectorAll('tbody tr')].filter((tr) => [...tr.querySelectorAll('th .sr-only')].some((n) => n.textContent === spoken))
        return { marked: marked.map((tr) => tr.textContent), foot: box.querySelector('.table-foot')?.textContent ?? '' }
      }, ENTRY_NOTE_SPOKEN)
    const { note } = db
      .prepare(`SELECT e.note FROM race_entries e JOIN races r ON r.id = e.race_id
                 WHERE e.driver_id = 'pescarolo' AND r.year = 1969 AND r.round = 7`)
      .get()
    truthy(note, "Pescarolo's fifth at the 1969 German Grand Prix carries a note")
    const line = `* 1969 German Grand Prix: ${note}`
    await go('/drivers/pescarolo', 'Henri Pescarolo')
    const app = await entriesTable()
    truthy(app.foot.includes(line), `the app's footer names the race and gives the reason — "${line}"`)
    const html = await (await fetch(`${BASE}/drivers/pescarolo`)).text()
    truthy(html.includes(`<div class="table-foot"><span>${line}</span></div>`), 'and so does the static page')
    is(html.split(ENTRY_NOTE_SPOKEN).length - 1, 1, 'which marks one row')
    const at = html.indexOf(ENTRY_NOTE_SPOKEN)
    truthy(html.slice(html.lastIndexOf('<tr', at), at).includes('/races/1969/7"'), "and it is that race's")
    is(app.marked.length, 1, 'the app marks one row too')
    truthy(app.marked[0]?.startsWith('1969German Grand Prix'), `the same one — "${app.marked[0]?.slice(0, 40)}"`)
    const plain = await (await fetch(`${BASE}/drivers/ascari`)).text()
    is(plain.includes(ENTRY_NOTE_SPOKEN), false, 'a career with no note carries no mark')

    // Every claim a driver page prints a value of, read from claims and
    // compared with what the page's own query names, for every driver.
    const claimed = db
      .prepare(
        `SELECT c.row_key AS id, c.field, s.source FROM claims c JOIN source_registry s ON s.id = c.source_id
          WHERE c.tbl = 'drivers' AND c.field IN ('wins_external', 'poles_external', 'fastest_laps_external')
          UNION
         SELECT substr(c.row_key, instr(c.row_key, '|') + 1), c.field, s.source FROM claims c JOIN source_registry s ON s.id = c.source_id
          WHERE c.tbl = 'race_entries' AND c.field IN ('note', 'pole', 'fastest_lap')`,
      )
      .all()
    is([...new Set(claimed.map((c) => c.field))].length, 6, `each of the six fields has claims (${claimed.length} drivers' fields)`)
    const behind = new Map()
    const namedFor = (id) => {
      if (!behind.has(id)) behind.set(id, new Set(db.prepare(DRIVER_SOURCES).all(id).map((s) => s.source)))
      return behind.get(id)
    }
    const missed = claimed.filter((c) => !namedFor(c.id).has(c.source))
    is(missed.map((c) => `${c.id} ${c.field}: ${c.source}`).join(' | '), '', 'every source a printed claim cites is one the page names')
    const article = claimed.find((c) => c.id === 'ascari' && c.field === 'fastest_laps_external')?.source
    truthy(article, "Ascari's published fastest laps cite an article")
    truthy(plain.slice(plain.indexOf('<aside class="cite"')).includes(`${article} (`), `the static citation on /drivers/ascari names it — "${article}"`)
    await go('/drivers/ascari', 'Alberto Ascari')
    const cite = await page.waitForSelector('#root .cite', { timeout: 20000 }).then((n) => n.textContent())
    truthy(cite.includes(`${article} (`), 'and so does the app')
    // Most claims cite a source the driver's rows already name, so a field
    // the query stopped reading could go unnoticed: for each field in turn,
    // shadow claims with a copy citing a source nothing else on one of its
    // drivers' pages does, as the race page's check does for its note.
    const probe = new DatabaseSync(join(web, '..', 'f1.db'), { readOnly: true })
    const namedBy = (id) => probe.prepare(DRIVER_SOURCES).all(id).map((s) => s.source)
    const registry = probe.prepare('SELECT id, source FROM source_registry ORDER BY id DESC').all()
    const unread = [...new Set(claimed.map((c) => c.field))].filter((field) => {
      const { id } = claimed.find((c) => c.field === field)
      const before = namedBy(id)
      const elsewhere = registry.find((s) => !before.includes(s.source))
      probe.exec(
        `CREATE TEMP TABLE claims AS SELECT * FROM main.claims;
         UPDATE temp.claims SET source_id = ${elsewhere.id} WHERE field = '${field}'`,
      )
      const read = namedBy(id).includes(elsewhere.source)
      probe.exec('DROP TABLE temp.claims')
      return !read
    })
    is(unread.join(', '), '', "DRIVER_SOURCES reads each field's own claim")
    probe.close()
  })

  await section('/drivers/<id>  (the championship dots: colour, hover and focus: CR-74)', async () => {
    // Each dot is the colour of the team that season finished with, or hollow
    // where the record holds none (AF-55), in both themes. The drivers are
    // chosen for the classes a dot comes in: a title inside the 1968-2009
    // colour gap (Hamilton 2008, Schumacher 1994), a title in a sourced
    // livery (Hamilton 2014), a position shared with other drivers
    // (Schumacher 1991, P13 with two others) and a season with no position to
    // plot (Schumacher 1997), national colours and a title in them (Fangio),
    // and a career that crosses from national colours into the gap (G. Hill).
    // The expected colour is lastTeamColour()'s, which the page reads, so
    // what is checked is that the colour reaches the dot: a class or an
    // opacity that drops it, or a dot drawn for the wrong season, fails here.
    // A livery's value is a hex, a national colour's a token; the browser
    // resolves either in the theme being read, as the dot's own fill does.
    const resolve = (values) =>
      page.evaluate((list) => {
        const probe = document.createElement('i')
        document.body.append(probe)
        const out = list.map((value) => {
          probe.style.color = ''
          probe.style.color = value
          return getComputedStyle(probe).color
        })
        probe.remove()
        return out
      }, values)
    const CHART = 'Where each championship finished'
    const dotsOf = () =>
      page.$$eval(
        '#root main h2',
        (nodes, heading) => {
          const scope = nodes.find((node) => node.textContent.trim() === heading)?.closest('section')
          const circles = [...(scope?.querySelectorAll('figure.figure svg circle.mark-ring, figure.figure svg circle.mark-hollow') ?? [])]
          const halos = [...(scope?.querySelectorAll('figure.figure svg circle.mark-halo') ?? [])]
          return {
            dots: circles.map((c) => ({ hollow: c.classList.contains('mark-hollow'), fill: getComputedStyle(c).fill })),
            halos: halos.map((c) => ({ opacity: getComputedStyle(c).opacity, stroke: getComputedStyle(c).stroke })),
          }
        },
        CHART,
      )
    const hamilton = one("SELECT full_name FROM drivers WHERE id = 'hamilton'")
    const chart = () =>
      page.locator('#root main section', { has: page.locator('h2', { hasText: CHART }) }).locator('figure.figure svg[role="img"]').first()
    const covered = new Set()
    for (const id of ['hamilton', 'schumacher', 'fangio', 'g-hill']) {
      const name = one('SELECT full_name FROM drivers WHERE id = ?', id)
      const teams = teamsBySeason(db.prepare(SEASON_TEAMS).all(id))
      const plotted = db
        .prepare(STANDINGS)
        .all(id)
        .filter((s) => typeof s.position === 'number')
        .map((s) => ({ ...s, colour: lastTeamColour(teams.get(s.year), s.year).colour }))
      for (const s of plotted) covered.add(s.colour ? (s.position === 1 ? 'title in colour' : 'colour') : s.position === 1 ? 'title in the gap' : 'gap')
      await go(`/drivers/${id}`, name)
      for (const scheme of ['light', 'dark']) {
        await page.emulateMedia({ colorScheme: scheme })
        const { dots, halos } = await dotsOf()
        const wants = await resolve(plotted.map((s) => (s.colour ? s.colour[scheme] : 'transparent')))
        is(dots.length, plotted.length, `${id}, ${scheme}: a dot for each of the ${plotted.length} seasons with a position`)
        const wrong = plotted
          .map((s, i) => {
            const dot = dots[i]
            if (!dot) return `${s.year} has no dot`
            if (!s.colour) return dot.hollow && dot.fill === 'none' ? null : `${s.year} should be hollow, is ${dot.fill}`
            const want = wants[i]
            return !dot.hollow && dot.fill === want ? null : `${s.year} should be ${want}, is ${dot.hollow ? 'hollow' : dot.fill}`
          })
          .filter(Boolean)
        truthy(wrong.length === 0, `${id}, ${scheme}: every dot is its season's colour, or hollow where there is none${wrong.length ? `; ${wrong.join('; ')}` : ''}`)
        const titles = plotted.filter((s) => s.position === 1).length
        is(halos.length, titles, `${id}, ${scheme}: a ring round each of the ${titles} seasons finished first`)
        truthy(halos.every((h) => h.opacity === '1'), `${id}, ${scheme}: and every ring at full strength, where its colour clears 3:1 (AX-23)`)
      }
      await page.emulateMedia({ colorScheme: 'light' })
    }
    is([...covered].sort().join(', '), 'colour, gap, title in colour, title in the gap', 'the drivers between them cover every class of dot')
    truthy(
      db.prepare(STANDINGS).all('schumacher').some((s) => s.position === null) &&
        one("SELECT COUNT(*) FROM v_standings_final WHERE table_type = 'drivers' AND year = 1991 AND position = 13") > 1,
      'and among them a season with no position, and a position shared with other drivers',
    )

    // Pointed at and held, a dot keeps one box - Hamilton 2008 above all,
    // which is hollow and answered the pointer only on its outline. Read at
    // 1440 and at 400, where the dots are 15 px apart.
    for (const width of [1440, 400]) {
      await page.setViewportSize({ width, height: 900 })
      await go('/drivers/hamilton', hamilton)
      const svg = await chart().elementHandle()
      await svg.scrollIntoViewIfNeeded()
      const unstable = []
      for (const year of [2008, 2014]) {
        const index = db
          .prepare(STANDINGS)
          .all('hamilton')
          .filter((s) => typeof s.position === 'number')
          .findIndex((s) => s.year === year)
        const dot = (await svg.$$('circle.mark-ring, circle.mark-hollow'))[index]
        const box = await dot.boundingBox()
        const [cx, cy] = [box.x + box.width / 2, box.y + box.height / 2]
        await page.mouse.move(cx - 30, cy)
        const seen = []
        // In from the left across the ring and the outline to the centre,
        // then a pixel's wander there, then held.
        for (let step = 22; step >= 0; step -= 2) {
          await page.mouse.move(cx - step, cy)
          if (step <= 4) seen.push(await page.$$eval('#root main .tooltip', (n) => n.length))
        }
        for (const [dx, dy] of [[1, 0], [0, 1], [-1, 0], [0, -1], [1, 1]]) {
          await page.mouse.move(cx + dx, cy + dy)
          seen.push(await page.$$eval('#root main .tooltip', (n) => n.length))
        }
        await page.waitForTimeout(250)
        seen.push(await page.$$eval('#root main .tooltip', (n) => n.length))
        const said = await page.$eval('#root main .tooltip b', (b) => b.textContent).catch(() => null)
        if (seen.some((n) => n !== 1) || said !== String(year)) unstable.push(`${year}: boxes ${seen.join('')}, reading ${said}`)
        // And whole: figure.figure clips what overflows it, which cut the
        // box off a title year's dot at the top of the plot.
        const inside = await page
          .$eval('#root main .tooltip', (tip) => {
            const t = tip.getBoundingClientRect()
            const f = tip.closest('figure.figure').getBoundingClientRect()
            return t.top >= f.top && t.bottom <= f.bottom && t.left >= f.left && t.right <= f.right
          })
          .catch(() => false)
        if (!inside) unstable.push(`${year}: the box runs outside the figure, which clips it`)
        await page.mouse.move(0, 0)
      }
      truthy(unstable.length === 0, `at ${width}, a dot pointed at and held keeps one box, for its own season${unstable.length ? `; ${unstable.join('; ')}` : ''}`)
      const tip = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
      truthy(tip, `at ${width}, and the page does not scroll sideways`)
    }
    // Every dot of a career with long team names, at 400, keeps its box
    // inside the figure: the middle of the plot is where a centred box of
    // "British American Racing" ran out of it at either side.
    await page.setViewportSize({ width: 400, height: 900 })
    for (const id of ['button', 'verstappen']) {
      await go(`/drivers/${id}`, one('SELECT full_name FROM drivers WHERE id = ?', id))
      const svg = await chart().elementHandle()
      await svg.scrollIntoViewIfNeeded()
      const outside = []
      const dots = await svg.$$('circle.mark-ring, circle.mark-hollow')
      for (const dot of dots) {
        const box = await dot.boundingBox()
        await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
        const at = await page
          .$eval('#root main .tooltip', (tip) => {
            const t = tip.getBoundingClientRect()
            const f = tip.closest('figure.figure').getBoundingClientRect()
            return { year: tip.querySelector('b').textContent, inside: t.top >= f.top && t.bottom <= f.bottom && t.left >= f.left && t.right <= f.right }
          })
          .catch(() => ({ year: null, inside: false }))
        if (!at.inside) outside.push(at.year ?? 'a dot with no box')
      }
      await page.mouse.move(0, 0)
      truthy(outside.length === 0, `at 400, each of ${id}'s ${dots.length} dots opens its box inside the figure${outside.length ? `; not ${outside.join(', ')}` : ''}`)
    }
    await page.setViewportSize({ width: 1280, height: 900 })

    // A tap on a touch screen opens the box too, and it stays when the
    // finger lifts: a tap sends no pointermove, and a pointerleave follows it.
    {
      const touch = await browser.newContext({ viewport: { width: 400, height: 900 }, hasTouch: true, isMobile: true })
      const phone = await touch.newPage()
      await phone.goto(`${BASE}/drivers/hamilton`)
      const plot = phone
        .locator('#root main section', { has: phone.locator('h2', { hasText: CHART }) })
        .locator('figure.figure svg[role="img"]')
        .first()
      await plot.locator('circle.mark-hollow').nth(1).waitFor({ timeout: 30000 })
      await plot.scrollIntoViewIfNeeded()
      const box = await plot.locator('circle.mark-hollow').nth(1).boundingBox()
      await phone.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2)
      await phone.waitForTimeout(250)
      const tapped = await phone.$eval('#root main .tooltip b', (b) => b.textContent).catch(() => null)
      is(tapped, '2008', "a tap on Hamilton's hollow 2008 dot opens its box, and it is still open after the finger lifts")
      await touch.close()
    }

    // The keyboard reaches the same points: focus the plot, and its first
    // season is read; the arrows step along; Escape lets go.
    await go('/drivers/hamilton', hamilton)
    await chart().focus()
    await page.keyboard.press('End')
    const first = await page.$eval('#root main .tooltip b', (b) => b.textContent).catch(() => null)
    await page.keyboard.press('Home')
    await page.keyboard.press('ArrowRight')
    const second = await page.$eval('#root main .tooltip b', (b) => b.textContent).catch(() => null)
    const status = await chart().locator('xpath=..').locator('[role="status"]').textContent()
    const years = db
      .prepare(STANDINGS)
      .all('hamilton')
      .filter((s) => typeof s.position === 'number')
      .map((s) => String(s.year))
    is(first, years.at(-1), 'End on the focused plot reads its last season')
    is(second, years[1], 'Home then the right arrow reads its second')
    truthy(status.startsWith(`${years[1]}: `), `and the status region says it, “${status}”`)
    await page.keyboard.press('Escape')
    is(await page.$$eval('#root main .tooltip', (n) => n.length), 0, 'Escape lets go of it')
  })

  /*
   * IX-44. A chart's hover box is whole wherever it opens: centred over
   * Ferrari's 2026 column it ran out of the figure, which clips it, and risen
   * above the season chart's plot it was cut off at every width and left the
   * screen at 400. Every column chart and line chart on these pages is read
   * at its first and last mark - and a column chart at its tallest, whose
   * box has no room above it - at a phone's width and a desktop's, and the
   * box must lie inside the window and inside every ancestor that clips.
   * The dot plot's own boxes are held to the same rule in the section above.
   * A line chart is told from the other plots by its lines, now that it is a
   * tab stop like the dot plot (AX-32).
   */
  await section('chart hover boxes  (whole at every edge: IX-44)', async () => {
    const clipped = () =>
      page
        .$eval('#root main .tooltip', (tip) => {
          const t = tip.getBoundingClientRect()
          const out = []
          if (t.left < 0 || t.top < 0 || t.right > window.innerWidth || t.bottom > window.innerHeight) out.push('the window')
          for (let node = tip.parentElement; node; node = node.parentElement) {
            const style = getComputedStyle(node)
            if (style.overflowX === 'visible' && style.overflowY === 'visible') continue
            const r = node.getBoundingClientRect()
            if (t.left < r.left - 0.5 || t.right > r.right + 0.5 || t.top < r.top - 0.5 || t.bottom > r.bottom + 0.5) {
              out.push(`${node.tagName.toLowerCase()}.${[...node.classList].join('.')}`)
            }
          }
          return { said: tip.querySelector('b')?.textContent ?? '', out }
        })
        .catch(() => null)
    for (const width of [400, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      for (const [route, heading] of [['/constructors/ferrari', 'Ferrari'], ['/', null], ['/seasons/2024', '2024']]) {
        await go(route, heading)
        const wrong = []
        let read = 0
        for (const holder of await page.$$('#root main figure.figure .plot-holder')) {
          await holder.scrollIntoViewIfNeeded()
          const columns = await holder.$$('svg g > rect[fill="transparent"]')
          const points = []
          if (columns.length) {
            const tops = await Promise.all(columns.map(async (c) => (await c.evaluate((n) => n.nextElementSibling?.getBBox().y ?? 0))))
            const tallest = tops.indexOf(Math.min(...tops))
            for (const i of new Set([0, columns.length - 1, tallest])) {
              const b = await columns[i].boundingBox()
              points.push([b.x + b.width / 2, b.y + b.height - 4])
            }
          } else if (await holder.$('svg[role="img"]:not([class]) path[fill="none"][stroke-linejoin="round"]')) {
            // A line chart reads the round nearest the pointer, so its two
            // ends are a pointer near either side of the plot.
            const b = await (await holder.$('svg[role="img"]')).boundingBox()
            points.push([b.x + b.width * 0.03, b.y + b.height / 2], [b.x + b.width * 0.97, b.y + b.height / 2])
          }
          for (const [px, py] of points) {
            await page.mouse.move(px, py)
            const got = await clipped()
            if (!got) wrong.push(`no box at ${Math.round(px)},${Math.round(py)}`)
            else {
              read += 1
              if (got.out.length) wrong.push(`${got.said} cut off by ${got.out.join(', ')}`)
            }
          }
          await page.mouse.move(0, 0)
        }
        atLeast(read, 2, `at ${width}, ${route} opens a box at the edges of its charts`)
        truthy(wrong.length === 0, `at ${width}, every one of them is whole, inside the window and every frame that clips${wrong.length ? `; ${wrong.join('; ')}` : ''}`)
      }
      truthy(
        await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
        `at ${width}, and the page does not scroll sideways`,
      )
    }
    // Escape closes a box opened by the pointer, without moving it (1.4.13).
    await page.setViewportSize({ width: 1280, height: 900 })
    await go('/constructors/ferrari', 'Ferrari')
    const column = (await page.$$('#root main figure.figure .plot-holder svg g > rect[fill="transparent"]')).at(-1)
    await column.scrollIntoViewIfNeeded()
    const b = await column.boundingBox()
    await page.mouse.move(b.x + b.width / 2, b.y + b.height - 4)
    is(await page.$$eval('#root main .tooltip', (n) => n.length), 1, 'pointed at, a column opens its box')
    await page.keyboard.press('Escape')
    is(await page.$$eval('#root main .tooltip', (n) => n.length), 0, 'and Escape closes it with the pointer still there')
    await page.mouse.move(0, 0)
  })

  /*
   * AX-32. The column and line charts open their box from the keyboard, as
   * the dot plot does (CR-74, in the championship dots' section): each chart
   * is one tab stop, the arrows step along, Home and End jump, a status
   * region always in the document says what is read, Escape lets go, and a
   * Tab arrival reads the first mark. What each step should read comes from
   * f1.db - Ferrari's seasons entered, 2024's rounds of the running table -
   * not from the page. Then every other chart that opens a box, on the home
   * page, the quality page and /records, is a tab stop whose Home opens one
   * box and says it in its status region.
   */
  await section('/constructors/<id> and /seasons/<year>  (column and line charts from the keyboard: AX-32)', async () => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await page.mouse.move(0, 0)
    const heads = () => page.$$eval('#root main .tooltip > b', (n) => n.map((b) => b.textContent))
    const walk = async (plot) => {
      const status = plot.locator('xpath=..').locator('[role="status"]')
      await plot.scrollIntoViewIfNeeded()
      await plot.focus()
      await page.keyboard.press('End')
      const last = await heads()
      await page.keyboard.press('Home')
      const first = await heads()
      await page.keyboard.press('ArrowRight')
      const second = await heads()
      const said = await status.textContent()
      await page.keyboard.press('Escape')
      const gone = await heads()
      const quiet = await status.textContent()
      // Out and back by the keyboard: a Tab arrival is :focus-visible, and
      // reads the first mark without an arrow pressed.
      await page.keyboard.press('Shift+Tab')
      await page.keyboard.press('Tab')
      const arrived = await heads()
      const focused = await plot.evaluate((node) => node === document.activeElement)
      await page.keyboard.press('Escape')
      return { first, second, last, said, gone, quiet, arrived, focused }
    }

    await go('/constructors/ferrari', 'Ferrari')
    const columns = page
      .locator('#root main section', { has: page.locator('h2', { hasText: 'Wins by season' }) })
      .locator('figure.figure .plot-holder svg[role="img"]')
      .first()
    await columns.locator('path').first().waitFor({ timeout: 30000 })
    is(await columns.getAttribute('tabindex'), '0', "Ferrari's wins chart is a tab stop")
    const seasons = db.prepare(CONSTRUCTOR_BY_SEASON).all('ferrari')
    const team = await walk(columns)
    is(team.last.join(' | '), String(seasons.at(-1).year), 'End on the focused column chart reads its last season')
    is(team.first.join(' | '), String(seasons[0].year), 'Home reads its first')
    is(team.second.join(' | '), String(seasons[1].year), 'and the right arrow its second')
    is(team.said, `${seasons[1].year}: ${seasons[1].wins.toLocaleString('en-GB')}`, 'and the status region says that season and its wins')
    is(team.gone.length, 0, 'Escape lets go of the box')
    is(team.quiet, '', 'and empties the status region')
    truthy(team.focused, 'Shift+Tab then Tab comes back to the chart')
    is(team.arrived.join(' | '), String(seasons[0].year), 'and a Tab arrival reads the first season')

    await go('/seasons/2024', '2024')
    const lines = page.locator('#root main figure.figure-lead .plot-holder svg[role="img"]').first()
    await lines.locator('path').first().waitFor({ timeout: 30000 })
    is(await lines.getAttribute('tabindex'), '0', "2024's title race chart is a tab stop")
    const rounds = [
      ...new Set(
        db
          .prepare(SEASON_STANDINGS)
          .all(2024)
          .filter((r) => r.table_type === 'drivers')
          .map((r) => r.after_round),
      ),
    ].sort((a, b) => a - b)
    const race = await walk(lines)
    is(race.last.join(' | '), `R${rounds.at(-1)}`, 'End on the focused line chart reads its last round')
    is(race.first.join(' | '), `R${rounds[0]}`, 'Home reads its first')
    is(race.second.join(' | '), `R${rounds[1]}`, 'and the right arrow its second')
    truthy(race.said.startsWith(`R${rounds[1]}: `), `and the status region says that round, “${race.said}”`)
    is(race.said.split(', ').length, 3, 'with a figure for each of the three lines')
    is(race.gone.length, 0, 'Escape lets go of the box')
    is(race.quiet, '', 'and empties the status region')
    truthy(race.focused, 'Shift+Tab then Tab comes back to the chart')
    is(race.arrived.join(' | '), `R${rounds[0]}`, 'and a Tab arrival reads the first round')

    // A bar chart opens no box (it prints every value), so it is the one plot
    // here that is not a tab stop; every other one in a figure must be.
    const PLOTS = '#root main figure.figure .plot-holder > svg[role="img"]:not([class])'
    for (const [route, heading] of [['/', null], ['/data/quality', 'Data quality'], ['/records', 'Records']]) {
      await go(route, heading)
      await page.locator(`${PLOTS}[tabindex="0"]`).first().waitFor({ timeout: 30000 })
      const plots = page.locator(PLOTS).filter({ hasNot: page.locator('.bar-label') })
      const n = await plots.count()
      const wrong = []
      for (let i = 0; i < n; i += 1) {
        const plot = plots.nth(i)
        if ((await plot.getAttribute('tabindex')) !== '0') {
          wrong.push(`chart ${i + 1} is no tab stop`)
          continue
        }
        await plot.scrollIntoViewIfNeeded()
        await plot.focus()
        await page.keyboard.press('Home')
        const box = await heads()
        const said = await plot.locator('xpath=..').locator('[role="status"]').textContent()
        if (box.length !== 1 || !said.startsWith(`${box[0]}: `)) wrong.push(`chart ${i + 1} opened ${JSON.stringify(box)} and said “${said}”`)
        await page.keyboard.press('Escape')
      }
      atLeast(n, 1, `${route} draws a chart that opens a box`)
      truthy(wrong.length === 0, `on ${route}, each is a tab stop whose Home opens one box and names it in its status region${wrong.length ? `; ${wrong.join('; ')}` : ''}`)
    }
  })

  await section('/constructors', async () => {
    await go('/constructors', 'Constructors')
    const everyConstructor = count('SELECT COUNT(*) FROM constructors')
    is((await tableRows())[0], everyConstructor, 'the constructor register')
    // VD-54: one seasons-raced picture per row, on the one page of 150.
    is(
      await page.$$eval('#root main td.spark svg.spark', (nodes) => nodes.length),
      Math.min(everyConstructor, 150),
      'a seasons-raced picture on every row shown (VD-54)',
    )

    // VD-30: it opened on AFM, AGS, Alfa Special - roughly sixty of the
    // seventy-eight figures on the first screen were zero. Most race entries
    // first now, with alphabetical one click on the header away.
    {
      const busiest = db
        .prepare(
          `SELECT k.name, (SELECT COUNT(*) FROM race_entries e WHERE e.constructor_id = k.id) AS entries
             FROM constructors k ORDER BY entries DESC, k.name COLLATE NOCASE, k.id LIMIT 1`,
        )
        .get()
      const first = await page.$eval('#root main tbody tr', (tr) => tr.textContent)
      truthy(first.includes(busiest.name), `the register opens on the busiest constructor, ${busiest.name}`)
      const first_ = one('SELECT name FROM constructors ORDER BY name COLLATE NOCASE, id LIMIT 1')
      await page.click('#root main thead th:first-child button')
      await page.waitForFunction(
        (name) => document.querySelector('#root main tbody tr')?.textContent.includes(name),
        first_,
        { timeout: 10000 },
      )
      is(
        await page.$eval('#root main thead th:first-child', (th) => th.getAttribute('aria-sort')),
        'ascending',
        `alphabetical is one click on the Constructor header away, and it opens on ${first_}`,
      )
    }

    // IA-19: the same chip, in the same words, as /drivers and /cars - it
    // read "Active" here, which named a stored column rather than a season.
    {
      const season = one("SELECT value FROM meta WHERE key = 'current_season'")
      const onGrid = count('SELECT COUNT(DISTINCT constructor_id) FROM season_entries WHERE year = ?', season)
      truthy(onGrid > 0, `there is a ${season} grid of constructors to keep`)
      const group = '[role="group"][aria-label="Filter constructors by kind"]'
      is(
        await page.$$eval(`${group} button`, (bs) => bs.map((b) => b.textContent.trim()).join(' | ')),
        `All | Race winners | Champions | On the ${season} grid`,
        'the chip names the season, and "Active" is gone',
      )
      await page.click(`${group} button:has-text("On the ${season} grid")`)
      await page.waitForFunction(
        (n) => document.querySelector('#root main .table-wrap')?.dataset.rows === String(n),
        onGrid,
        { timeout: 10000 },
      )
      is((await tableRows())[0], onGrid, `the grid chip keeps the ${onGrid} constructors entered in ${season}`)
      await page.click(`${group} button:has-text("All")`)
      await page.waitForFunction(
        (n) => document.querySelector('#root main .table-wrap')?.dataset.rows === String(n),
        everyConstructor,
        { timeout: 10000 },
      )
    }
  })

  // DA-32: a lineage step is "this page" by the register id it is recorded
  // under, and the page draws every chain with a step under that id, bar a
  // chain of one that is the constructor's own - Williams's, since DA-34 gave
  // Frank Williams's first team to the Wolf chain.
  await section('/constructors/lineage', async () => {
    for (const id of ['alpine', 'renault', 'williams', 'wolf', 'sauber', 'mercedes']) {
      await go(`/constructors/${id}`, db.prepare('SELECT name FROM constructors WHERE id = ?').get(id).name)
      const steps = db.prepare('SELECT chain_id, entity_name FROM constructor_lineage WHERE constructor_id = ?').all(id)
      const chains = new Set(steps.map((r) => r.chain_id))
      const own = db.prepare('SELECT lineage_chain FROM constructors WHERE id = ?').get(id).lineage_chain
      const sizes = db.prepare('SELECT chain_id, COUNT(*) AS n FROM constructor_lineage GROUP BY chain_id').all()
      const drawn = [...chains].filter((c) => c !== own || sizes.find((z) => z.chain_id === c).n > 1)
      const shown = await page.$$eval('#root main .timeline', (lines) =>
        lines.map((l) => [...l.querySelectorAll('article')].map((a) => ({ pill: !!a.querySelector('.pill'), name: a.querySelector('h3').firstChild.textContent.trim() }))),
      )
      is(shown.length, drawn.length, `/constructors/${id} draws a timeline for each chain it has a step in`)
      is(
        shown.flat().filter((s) => s.pill).map((s) => s.name).sort().join(', '),
        steps.filter((s) => drawn.includes(s.chain_id)).map((s) => s.entity_name).sort().join(', '),
        `/constructors/${id} marks the steps it draws that are recorded under its id, and no others, whatever name they raced under`,
      )
      // PD-69: the static page draws the same chains, each with its heading,
      // its line and its steps word for word, and in the same place: every h2
      // on the page is compared with the app's, bar the count beside some.
      const served = await (await fetch(`${BASE}/constructors/${id}`)).text()
      const [app, fixed] = await page.evaluate((html) => {
        const text = (el) => el?.textContent.replace(/\s+/g, ' ').trim() ?? null
        const read = (root) => ({
          chains: [...root.querySelectorAll('.timeline')].map((line) => {
            const block = line.closest('section')
            return [text(block.querySelector('h2')), text(block.querySelector('p.note')), ...[...line.querySelectorAll('article')].map((a) => [...a.querySelectorAll('h3, .years, .pill, p')].map(text))]
          }),
          order: [...root.querySelectorAll('h2')].map((h2) => {
            const bare = h2.cloneNode(true)
            bare.querySelector('.count')?.remove()
            return text(bare)
          }),
        })
        const doc = new DOMParser().parseFromString(html, 'text/html')
        return [read(document.querySelector('#root main')), read(doc.querySelector('#prerendered'))]
      }, served)
      is(fixed.chains.length, drawn.length, `/constructors/${id}'s static page draws a timeline for each of those chains`)
      is(JSON.stringify(fixed.chains), JSON.stringify(app.chains), `/constructors/${id}'s static page draws the chains the app draws, in its words`)
      is(fixed.order.join(' | '), app.order.join(' | '), `/constructors/${id}'s static page has the app's sections in the app's order`)
    }
  })

  await section('/constructors/ferrari', async () => {
    await go('/constructors/ferrari', 'Ferrari')
    const ferrari = await tableRows()
    truthy(
      ferrari.includes(
        // A row a race, a shared drive once (VD-117).
        count("SELECT COUNT(DISTINCT race_id) FROM race_entries WHERE constructor_id = 'ferrari' AND finish_position = 1"),
      ),
      'every Ferrari win is listed',
    )
    // VD-117: the tile counts races, as /records does, so the two pages give
    // Ferrari one figure; the race two drivers shared is one row naming both.
    const tile = await page.$$eval('#root main .stats dt', (dts) =>
      dts.find((dt) => dt.textContent.trim() === 'Wins')?.nextElementSibling?.textContent.trim() ?? null,
    )
    is(tile, one("SELECT wins FROM v_wins_by_constructor WHERE id = 'ferrari'").toLocaleString('en-GB'), 'the Wins tile is /records\' figure for Ferrari')

    // VD-28, and this page is where it was measured: eight tiles, and
    // "Constructors' titles" took two lines for its label and dropped its own
    // figure below every figure beside it. A shared baseline is the whole of
    // the claim (VD-79): the label may wrap, and the row's figures move down
    // together.
    const strip = await statStrip()
    // Per row, not per strip. A strip wide enough to hold every tile on one
    // row proves the claim only while it stays that wide: add a title, or
    // read the page at 1024, and a check on one shared top would fail for
    // "the row wrapped" rather than for "a label wrapped", which is a
    // different thing and not a defect. What VD-28 asks is that no figure
    // drops below the figures BESIDE it.
    is(strip.misalignedRows.join(' · '), '', 'no figure sits below the figures beside it')
    truthy(strip.lead.length > 0 && strip.lead.length <= 2, `${strip.lead.length} figures lead, not eight`)
    truthy(
      Math.min(...strip.lead.map((t) => t.size)) > Math.max(...strip.rest.map((t) => t.size)),
      'a lead figure is set larger than every figure that does not lead',
    )

    /*
     * VD-33 and AX-13, on the surface VD-33 was filed about.
     *
     * The licence obligation travels with the photograph, so every figure is
     * asked for its credit rather than one of them — the failure this guards
     * against is a page crediting the first of six. The alt is asked at the
     * same time because the two are one figure: it must say what the picture
     * is OF, which is the car, and never the file name it used to read.
     */
    const everyTeam = await page.$$eval('figure.photo', (figures) =>
      figures.map((figure) => ({
        subject: figure.querySelector('.photo-subject')?.textContent?.trim() ?? '',
        to: figure.querySelector('.photo-subject a')?.getAttribute('href') ?? null,
        alt: figure.querySelector('img')?.getAttribute('alt') ?? '',
        // The credit's own link, a direct child: the subject line holds a
        // link of its own where it names one car (IA-24).
        file: figure.querySelector('figcaption > a')?.textContent?.trim() ?? '',
        caption: figure.querySelector('figcaption')?.textContent ?? '',
        disclosed: Boolean(figure.closest('details.photo-more')),
      })),
    )
    const team = everyTeam.filter((figure) => !figure.disclosed)
    is(team.length, PHOTOGRAPHS_SHOWN, `the constructor page shows ${PHOTOGRAPHS_SHOWN} photographs`)
    // PD-64: "6 of N" with no way to the other N - 6 counted what the page
    // withheld. The rest are in the page, behind a closed disclosure that
    // names how many it holds.
    {
      const held = db.prepare(CONSTRUCTOR_IMAGES).all('ferrari').filter(canShow).length - PHOTOGRAPHS_SHOWN
      const more = await page.$eval('details.photo-more', (d) => ({ open: d.open, summary: d.querySelector('summary').textContent.trim() })).catch(() => null)
      is(everyTeam.length - team.length, held, `the other ${held} are on the page`)
      is(more?.summary ?? null, photographsMore(held), 'behind a disclosure that says how many')
      is(more?.open ?? null, false, 'which starts closed, so the page is no longer for it')
    }
    is(new Set(team.map((figure) => figure.subject)).size, team.length, 'each one a different Ferrari')
    // IA-24: a caption links the car's page where its article is one chassis
    // and is text where it covers several, asked of the chassis register
    // rather than of the query's own column. Ferrari's disclosure holds both
    // kinds, so neither half passes on an empty set.
    {
      const chassisOf = db.prepare('SELECT id FROM chassis WHERE article = ?')
      const wrong = []
      let linked = 0
      let unlinked = 0
      for (const figure of everyTeam) {
        const ids = chassisOf.all(figure.subject).map((row) => row.id)
        const expected = ids.length === 1 ? `/cars/${ids[0]}` : null
        if (expected) linked += 1
        else unlinked += 1
        if (figure.to !== expected) wrong.push(`${figure.subject}: ${figure.to ?? 'no link'}, not ${expected ?? 'no link'}`)
      }
      is(wrong.join(' · '), '', 'each caption links its one car, and only where the article is one car')
      atLeast(linked, 1, 'captions linked to a car page')
      atLeast(unlinked, 1, 'captions of an article covering several chassis, left as text')
    }
    const unnamed = team.filter((figure) => figure.alt !== figure.subject || /\.(jpe?g|png)$/i.test(figure.alt))
    if (unnamed.length === 0) pass('every alt names the car, not the file')
    else for (const figure of unnamed) fail(`alt is "${figure.alt}" for ${figure.subject || figure.file}`)

    const teamCredits = db.prepare(
      `SELECT file_name, licence,
            COALESCE(NULLIF(TRIM(COALESCE(artist, '')), ''),
                     NULLIF(TRIM(COALESCE(credit, '')), '')) AS credit
       FROM article_images WHERE route = 'article'`,
    ).all()
    const teamByTitle = new Map(
      teamCredits.map((row) => [fileTitle(row.file_name), row]),
    )
    const teamUncredited = team.filter((figure) => {
      const row = teamByTitle.get(figure.file)
      if (!row) return true
      return !figure.caption.includes(row.licence) || !figure.caption.includes(row.credit)
    })
    if (teamUncredited.length === 0) {
      pass(`all ${team.length} photograph(s) carry their licence and their credit`)
    } else {
      for (const figure of teamUncredited) fail(`photograph shown without full credit: ${figure.file}`)
    }
  })

  /*
   * VD-69. The maintainer's "table heavy" was page depth: at 1440 *Every win*
   * was 9,844 px of Ferrari's 20,089. An exhaustive list over FOLD_OVER rows
   * now opens on its first FOLD_TO, every row still in the document in both
   * halves, behind a <details> the reader opens from the keyboard. What this
   * holds: the page's height, that the rows past the fold are hidden and not
   * gone, that the disclosure works by keyboard and says its state, that a
   * sort acts on the full set, and that the static page does the same with
   * no script at all.
   */
  await section('An exhaustive list opens on its first ten', async () => {
    // A row a race, a shared drive once (VD-117).
    const wins = count("SELECT COUNT(DISTINCT race_id) FROM race_entries WHERE constructor_id = 'ferrari' AND finish_position = 1")
    const firstWin = one(
      `SELECT r.year FROM race_entries e JOIN races r ON r.id = e.race_id
       WHERE e.constructor_id = 'ferrari' AND e.finish_position = 1 ORDER BY r.year, r.round LIMIT 1`,
    )
    // The table under a heading, in either half: what is drawn, what shows,
    // and what its disclosure says and is called.
    const fold = ({ root, heading }) => {
      const main = document.querySelector(root)
      const h2 = [...main.querySelectorAll('h2')].find((h) => h.textContent.trim().startsWith(heading))
      const scope = h2?.closest('section') ?? h2?.parentElement
      const wrap = scope?.querySelector('.table-wrap')
      if (!wrap) return null
      const rows = [...wrap.querySelectorAll('tbody tr')]
      const details = wrap.querySelector(':scope > details.table-fold')
      const summary = details?.querySelector('summary')
      const seen = (node) => node.getClientRects().length > 0
      return {
        folded: wrap.classList.contains('is-folded'),
        drawn: rows.length,
        shown: rows.filter(seen).length,
        firstShown: rows.find(seen)?.querySelector('th, td')?.textContent.trim() ?? null,
        open: details?.open ?? null,
        // What a sighted reader reads, and the name a screen reader hears:
        // the visible face plus the table's name, sr-only.
        face: summary ? [...summary.children].filter((n) => seen(n) && !n.classList.contains('sr-only')).map((n) => n.textContent).join('') : null,
        name: summary ? [...summary.children].filter((n) => seen(n) || n.classList.contains('sr-only')).map((n) => n.textContent).join('') : null,
        focused: document.activeElement === summary,
      }
    }
    const height = () => document.documentElement.scrollHeight
    // The Section under the heading, in either half: both draw a <section>
    // per h2-led block (VD-01).
    const under = (on, root) => on.locator(`${root} section`).filter({ has: on.locator('h2', { hasText: 'Every win' }) })
    // VD-117: the race two drivers shared, as the rows under a heading give
    // it - one row, naming both - in either half.
    const shared = ({ root, heading }) => {
      const h2 = [...document.querySelector(root).querySelectorAll('h2')].find((h) => h.textContent.trim().startsWith(heading))
      const scope = h2?.closest('section') ?? h2?.parentElement
      return [...(scope?.querySelectorAll('tbody tr') ?? [])]
        .map((tr) => [...tr.querySelectorAll('th, td')].map((cell) => cell.textContent.trim()))
        .filter((cells) => cells[0] === '1956' && cells[1] === 'Argentine Grand Prix')
        .map((cells) => cells[3])
        .join(' | ')
    }
    const SHARED = 'Luigi Musso / Juan Manuel Fangio'

    await go('/constructors/ferrari', 'Ferrari')
    await page.setViewportSize({ width: 1440, height: 900 })
    try {
      const tall = await page.evaluate(height)
      truthy(tall < 9000, `/constructors/ferrari is ${tall.toLocaleString('en-GB')} px at 1440, under 9,000`)
      const app = { root: '#root main', heading: 'Every win' }
      let got = await page.evaluate(fold, app)
      truthy(got?.folded, 'Every win is folded')
      is(got?.shown, FOLD_TO, `and shows its first ${FOLD_TO}`)
      truthy(got && got.drawn > FOLD_TO, `with the rest still in the document — ${got?.drawn} drawn`)
      is(got?.face, foldMore(wins, FOLD_NOUN.wins), 'the disclosure names the whole count')
      is(got?.name, `${foldMore(wins, FOLD_NOUN.wins)}, Every win`, 'and its accessible name says which table')
      is(got?.open, false, 'and starts closed')

      // A sort acts on every row, and the fold shows the new first ten: the
      // table opens newest first, and one press on Season puts the first win
      // of all at the top, which was row 250-odd and behind the fold.
      await under(page, '#root main').locator('thead th').first().locator('button').click()
      // The sort is written to the address (VD-82) and the table follows it,
      // a render later than the click.
      await page
        .waitForFunction(
          (first) =>
            /[?&]every-win\.sort=/.test(location.search) &&
            [...document.querySelectorAll('#root main h2')]
              .find((h) => h.textContent.trim().startsWith('Every win'))
              ?.closest('section')
              ?.querySelector('tbody tr th, tbody tr td')
              ?.textContent.trim() === first,
          String(firstWin),
          { timeout: 10000 },
        )
        .catch(() => null)
      got = await page.evaluate(fold, app)
      is(got?.firstShown, String(firstWin), `sorted by season, the fold opens on Ferrari’s first win, ${firstWin}`)
      is(got?.shown, FOLD_TO, `and still shows ${FOLD_TO}`)
      is(await page.evaluate(shared, app), SHARED, 'the 1956 Argentine Grand Prix is one row naming both drivers')

      // By keyboard: focus, Enter, every row, and focus on the first row it
      // revealed (DP-29, VD-82) rather than on a summary now thousands of
      // pixels below; back to the summary, Enter, ten, focus kept.
      const summary = under(page, '#root main').locator('details.table-fold > summary')
      await summary.focus()
      await page.keyboard.press('Enter')
      await page.waitForFunction(
        (n) => [...document.querySelectorAll('#root main .table-wrap.is-folded')].some((w) => w.querySelector('details[open]') && w.querySelectorAll('tbody tr').length === n),
        wins,
        { timeout: 10000 },
      )
      got = await page.evaluate(fold, app)
      is(got?.shown, wins, `Enter on the disclosure shows all ${wins}`)
      is(got?.face, FOLD_LESS, `and it then offers “${FOLD_LESS}”`)
      const landed = await page.evaluate(() => {
        const a = document.activeElement
        const rows = [...(a?.closest('tbody')?.children ?? [])]
        const box = a?.getBoundingClientRect()
        return {
          cell: a?.matches('tbody th[scope="row"]') ?? false,
          row: rows.indexOf(a?.closest('tr')) + 1,
          tabbable: a?.tabIndex,
          // In the viewport at all: it arrives where the summary was, which
          // the reader had just scrolled to, so it may sit on the bottom edge.
          seen: Boolean(box && box.bottom > 0 && box.top < innerHeight),
        }
      })
      truthy(landed.cell, 'and focus moves to a row header, not the summary')
      is(landed.row, FOLD_TO + 1, `on row ${FOLD_TO + 1}, the first the fold revealed`)
      is(landed.tabbable, -1, 'focusable for the purpose and kept out of the tab order')
      truthy(landed.seen, 'and on screen')
      is(got?.focused, false, 'so the summary no longer holds it')
      await summary.focus()
      await page.keyboard.press('Enter')
      await page.waitForFunction(() => !document.querySelector('#root main details.table-fold[open]'), null, { timeout: 10000 })
      got = await page.evaluate(fold, app)
      is(got?.shown, FOLD_TO, `Enter again folds it back to ${FOLD_TO}`)
      truthy(got?.focused, 'with focus still on the disclosure')

      // Every folded table on the page is one over the threshold.
      const wrongly = await page.$$eval('#root main .table-wrap.is-folded', (wraps, over) => wraps.filter((w) => Number(w.dataset.rows) <= over).length, FOLD_OVER)
      is(wrongly, 0, `no table of ${FOLD_OVER} rows or fewer is folded`)
    } finally {
      await page.setViewportSize({ width: 1280, height: 900 })
    }

    // The static page, with no script: the same fold, every row in the
    // markup, and a disclosure that opens without the app.
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    try {
      const plain = await noJs.newPage()
      await plain.goto(`${BASE}/constructors/ferrari`, { waitUntil: 'load' })
      const tall = await plain.evaluate(height)
      truthy(tall < 9000, `the static /constructors/ferrari is ${tall.toLocaleString('en-GB')} px at 1440, under 9,000`)
      const served = { root: '#prerendered', heading: 'Every win' }
      let got = await plain.evaluate(fold, served)
      is(got?.drawn, wins, `the static Every win holds all ${wins} rows`)
      is(await plain.evaluate(shared, served), SHARED, 'the static page gives the shared drive one row too')
      is(got?.shown, FOLD_TO, `and shows ${FOLD_TO} of them`)
      is(got?.name, `${foldMore(wins, FOLD_NOUN.wins)}, Every win`, 'behind the same disclosure, named the same way')
      await under(plain, '#prerendered').locator('details.table-fold > summary').click()
      got = await plain.evaluate(fold, served)
      is(got?.shown, got?.drawn, 'which opens with no script, showing every row')
    } finally {
      await noJs.close()
    }

    // A fold opened on the static page while the database is still arriving
    // stays open when the app takes over, or the page shortens under a reader
    // reading past the tenth row (IX-19). The database is held back until the
    // fold is open, so this cannot pass by the handover winning the race.
    const waiting = await browser.newContext({ viewport: { width: 1440, height: 900 } })
    try {
      let release
      const gate = new Promise((resolve) => {
        release = resolve
      })
      await waiting.route('**/f1.db.gz', async (route) => {
        await gate
        await route.continue()
      })
      const early = await waiting.newPage()
      await early.goto(`${BASE}/constructors/ferrari`, { waitUntil: 'domcontentloaded' })
      await under(early, '#prerendered').locator('details.table-fold > summary').click()
      // AF-98: an explanation, opened from the keyboard.
      // Each stands as close under its line in both halves, or the page moves
      // at the handover: the unchecked caveat's stood 24 px off here alone.
      const gaps = (root) =>
        early.$$eval(`${root} details.explain`, (all) =>
          all
            .filter((n) => n.checkVisibility())
            .map((n) => `${n.querySelector('summary').textContent}: ${Math.round(n.getBoundingClientRect().top - n.previousElementSibling.getBoundingClientRect().bottom)} px`)
            .join(' | '),
        )
      const staticGaps = await gaps('#prerendered')
      truthy(staticGaps.includes('What unchecked means'), 'the static page has the unchecked caveat, to measure')
      const explanation = early.locator('#prerendered details.explain > summary').first()
      const explained = await explanation.textContent()
      await explanation.focus()
      await early.keyboard.press('Enter')
      truthy(await early.locator('#prerendered details.explain').first().evaluate((n) => n.open), `the static page's “${explained}” opens from the keyboard`)
      const before = await early.evaluate(fold, { root: '#prerendered', heading: 'Every win' })
      is(before?.open, true, 'the static fold is opened before the database arrives')
      release()
      await early.waitForFunction(
        () =>
          !document.getElementById('prerendered') &&
          [...document.querySelectorAll('#root main h2')].some(
            (h) => h.textContent.trim().startsWith('Every win') && h.closest('section')?.querySelector('.table-wrap'),
          ),
        null,
        { timeout: 60000 },
      )
      const after = await early.evaluate(fold, { root: '#root main', heading: 'Every win' })
      is(after?.open, true, 'and the app opens the same table with its fold still open')
      is(after?.shown, wins, `showing all ${wins} rows`)
      const shut = await early.evaluate(fold, { root: '#root main', heading: 'Cars built' })
      is(shut?.open, false, 'while a fold the reader left closed stays closed')
      is(await gaps('#root main'), staticGaps, 'and each explanation stands as far under its line as on the static page')
      const explanations = await early.$$eval('#root main details.explain', (all) => all.map((n) => [n.querySelector('summary').textContent, n.open]))
      is(explanations.filter(([, open]) => open).map(([name]) => name).join(' | '), explained, 'and the explanation they opened is the one open in the app (AF-98)')
      truthy(explanations.some(([, open]) => !open), 'with another on the page left closed')
    } finally {
      await waiting.close()
    }
  })

  /*
   * IX-46, VD-82. An entity page's tables keep their sort and their fold in
   * the address, under the table's name, as the registers keep theirs
   * (IA-08). Before, Back from row 200 of an opened *Every entry* closed the
   * fold and restored the offset against a page a tenth as tall: the reader
   * landed in the footer.
   */
  await section('Back restores a table: its sort, its fold and the reader\u2019s place', async () => {
    await go('/drivers/hamilton', 'Lewis Hamilton')
    const table = page.locator('#root main section').filter({ has: page.locator('h2', { hasText: 'Every entry' }) })
    is(await table.locator('.table-wrap').getAttribute('data-key'), 'every-entry', 'the table is keyed by its name')
    const opening = await table.locator('thead th[aria-sort]').first().textContent()
    await table.locator('details.table-fold > summary').click()
    await page.waitForFunction(() => /[?&]every-entry\.all=1\b/.test(location.search), null, { timeout: 10000 })
    pass('opening the fold writes every-entry.all=1')
    await table.locator('thead th button').nth(1).click()
    await page.waitForFunction(() => /[?&]every-entry\.sort=/.test(location.search), null, { timeout: 10000 })
    await page.waitForFunction(
      (was) =>
        [...document.querySelectorAll('#root main h2')]
          .find((h) => h.textContent.trim().startsWith('Every entry'))
          ?.closest('section')
          ?.querySelector('thead th[aria-sort]')?.textContent !== was,
      opening,
      { timeout: 10000 },
    )
    const address = await page.evaluate(() => location.search)
    truthy(/every-entry\.dir=(asc|desc)/.test(address), `and a sort writes its column and direction — ${address}`)
    const sorted = await table.locator('thead th[aria-sort]').first().textContent()
    truthy(sorted !== opening, `the sort moved off the opening order — ${opening} to ${sorted}`)
    // Row 200, as the critique followed it: deep in the opened fold.
    const row = table.locator('tbody tr').nth(199)
    const link = row.locator('a').first()
    await link.scrollIntoViewIfNeeded()
    const named = (await row.locator('th, td').first().textContent()).trim()
    const left = await page.evaluate(() => window.scrollY)
    await link.click()
    await page.waitForFunction(() => !location.pathname.startsWith('/drivers/hamilton'), null, { timeout: 10000 })
    await settle()
    await page.goBack()
    await page.waitForFunction(() => location.pathname === '/drivers/hamilton', null, { timeout: 10000 })
    await settle()
    await page.waitForFunction(
      () => document.querySelector('#root main details.table-fold[open]') !== null,
      null,
      { timeout: 10000 },
    ).catch(() => null)
    is(await page.evaluate(() => location.search), address, 'Back returns to the same address')
    is(await table.locator('details.table-fold').evaluate((d) => d.open), true, 'with the fold still open')
    is(await table.locator('thead th[aria-sort]').first().textContent(), sorted, 'and the table in the same order')
    // The place: the row followed is on screen again, rather than the footer.
    await page.waitForTimeout(500)
    const returned = await page.evaluate(() => window.scrollY)
    const seen = await row.evaluate((tr) => {
      const box = tr.getBoundingClientRect()
      return box.bottom > 0 && box.top < innerHeight
    })
    truthy(seen, `and the row followed, ${named}, back on screen (scrollY ${left} then ${returned})`)

    // A key no header offers is the table's own order, as on a register.
    await go('/drivers/hamilton?every-entry.sort=nonsense&every-entry.dir=desc', 'Lewis Hamilton')
    is(await table.locator('thead th[aria-sort]').first().textContent(), opening, 'an unknown sort key falls back to the opening order')
    is(await table.locator('details.table-fold').evaluate((d) => d.open), false, 'and an unwritten fold is closed')

    // CR-79. A write is the query's alone: the fragment the reader arrived on
    // stays, where it used to be dropped by the first sort.
    await go('/drivers/hamilton#every-entry', 'Lewis Hamilton')
    await table.locator('thead th button').nth(1).click()
    await page.waitForFunction(() => /[?&]every-entry\.sort=/.test(location.search), null, { timeout: 10000 })
    is(await page.evaluate(() => location.hash), '#every-entry', 'a sort keeps the address\u2019s #fragment')

    // A key names one table: two tables under one heading on one page would
    // sort and open together from one parameter.
    const shared = []
    for (const [route, heading] of [
      ['/drivers/hamilton', 'Lewis Hamilton'],
      ['/constructors/ferrari', 'Ferrari'],
      ['/seasons/1976', '1976'],
      ['/races/2024/21', null],
      ['/circuits/monza', null],
      ['/grands-prix/monaco', 'Monaco Grand Prix'],
      ['/records', 'Records'],
      ['/data/quality', 'Data quality'],
    ]) {
      await go(route, heading ?? undefined)
      const keys = await page.$$eval('#root main .table-wrap[data-key]', (wraps) => wraps.map((w) => w.dataset.key))
      const twice = keys.filter((key, i) => keys.indexOf(key) !== i)
      if (twice.length) shared.push(`${route}: ${[...new Set(twice)].join(', ')}`)
    }
    is(shared.join('; '), '', 'no two tables on a page share an address key')
  })

  // VD-89. A table that fits its box gives up its scroller, so the page is
  // the nearest scroll container and its heads stick under the masthead.
  // IX-18's sticky heads never stuck: the scroller between them and the page
  // held them, and it never moves vertically. A table wider than its box
  // keeps the scroller, and with it its heads at its top.
  await section('Sticky column heads', async () => {
    await go('/drivers/hamilton?every-entry.all=1', 'Lewis Hamilton')
    const wrap = page
      .locator('#root main section')
      .filter({ has: page.locator('h2', { hasText: 'Every entry' }) })
      .locator('.table-wrap')
    await page
      .waitForFunction(() => document.querySelector('#root main .table-wrap[data-key="every-entry"][data-fits]') !== null, null, {
        timeout: 10000,
      })
      .catch(() => null)
    is(await wrap.getAttribute('data-fits'), '', 'a table that fits its box is marked so')
    const rows = await wrap.locator('tbody tr').count()
    const held = await wrap.evaluate(async (w) => {
      scrollTo(0, scrollY + w.getBoundingClientRect().top + w.offsetHeight / 2)
      await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
      const masthead = document.querySelector('.masthead').getBoundingClientRect().bottom
      const th = w.querySelector('thead th')
      const box = th.getBoundingClientRect()
      const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2)
      return { masthead, top: box.top, seen: th.contains(hit) }
    })
    truthy(
      Math.abs(held.top - held.masthead) < 1 && held.seen,
      `half way down its ${rows} rows, its heads sit under the masthead, uncovered (${held.top.toFixed(1)} against ${held.masthead.toFixed(1)})`,
    )

    // A figure's numbers scroll in a box of their own, and stick to its top.
    await go('/records', 'Records')
    const boxed = await page.$eval('#root main figure.figure details', async (details) => {
      details.open = true
      await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
      const box = details.querySelector('.table-scroll')
      box.scrollIntoView({ block: 'center' })
      box.scrollTop = box.scrollHeight / 2
      await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
      const edge = box.getBoundingClientRect().top + box.clientTop
      return { scrolls: box.scrollHeight > box.clientHeight, gap: details.querySelector('thead th').getBoundingClientRect().top - edge }
    })
    truthy(
      boxed.scrolls && Math.abs(boxed.gap) < 1,
      `a chart's numbers, scrolled half way, keep their heads at the top of their box (${boxed.gap.toFixed(1)} px off)`,
    )

    await page.setViewportSize({ width: 375, height: 812 })
    const every = 'full_name,nationality,first_season,entries,wins,podiums,poles,fastest_laps,titles'
    await go(`/drivers?cols=${every}`, 'Drivers')
    await page.waitForSelector('#root main .table-wrap[data-clipped]', { timeout: 10000 }).catch(() => null)
    const wide = await page.$eval('#root main .table-wrap[data-clipped]', (w) => ({
      fits: w.hasAttribute('data-fits'),
      position: getComputedStyle(w.querySelector('thead th')).position,
      page: document.documentElement.scrollWidth <= innerWidth,
    }))
    // A table that scrolls sideways has no sticky heads, by ruling (VD-98,
    // docs/DECISIONS.md D-57): no nested scroller, nothing over a focused cell.
    truthy(
      !wide.fits && wide.position !== 'sticky' && wide.page,
      `a table wider than its box keeps its scroller and has no sticky heads, and the page does not scroll sideways (${JSON.stringify(wide)})`,
    )
    // WCAG 2.4.11 on a phone, where the masthead wraps to two rows: a focused
    // link is brought to rest below it, not behind it.
    const clear = await page.evaluate(() => ({
      padding: parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop),
      masthead: document.querySelector('.masthead').getBoundingClientRect().height,
    }))
    truthy(
      clear.padding > clear.masthead,
      `at 375 px the scroll padding clears the masthead (${clear.padding.toFixed(1)} against ${clear.masthead.toFixed(1)})`,
    )
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  // VD-95 (DR-07). From 1180 px a reference table's rows close up from about
  // 38.6 px to about 24.5, on the two --row-* tokens; below it they keep the
  // reading row. Both renderers share the stylesheet, so both are read. The
  // floor is a row's pitch, top to next top: a link in a row is a target, and
  // links a row apart keep 24 px between centres (WCAG 2.5.8's spacing). A
  // prose cell keeps its leading and gives it back out of its padding, so a
  // one-line one neither holds its row taller nor sits below the figures;
  // and the result rail fills its row at either density.
  await section('Dense rows from 1180 px  (the reference density in both halves, the 24 px pitch kept: VD-95)', async () => {
    const readRows = ([root, name]) => {
      const main = document.querySelector(root)
      // A register is its page's one table, under no heading of its own.
      const h2 = name && [...main.querySelectorAll('section > h2')].find((h) => h.textContent.trim().startsWith(name))
      const table = name ? h2?.parentElement.querySelector('.table-wrap table') : main.querySelector('.table-wrap table')
      if (!table) return null
      const rows = [...table.querySelectorAll('tbody tr')].filter((r) => r.getClientRects().length)
      const tops = rows.map((r) => r.getBoundingClientRect().top)
      const pitches = tops.slice(1).map((top, i) => ({ pitch: top - tops[i], target: !!rows[i].querySelector('a, button') }))
      const sorted = pitches.map((p) => p.pitch).sort((a, b) => a - b)
      // The first line of a cell's text: its bottom edge, where the baseline
      // sits for one face at one size.
      const line = (cell) => {
        const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT)
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
          if (!node.textContent.trim()) continue
          const range = document.createRange()
          range.selectNodeContents(node)
          return range.getClientRects()[0]
        }
        return null
      }
      const prose = rows
        .map((r) => [r.querySelector('td.prose'), r.querySelector('td.num')])
        .filter(([words, figure]) => words && figure && line(words) && line(figure) && line(words).height * 1.5 > words.clientHeight - 2 * parseFloat(getComputedStyle(words).paddingTop))
      const rails = rows.map((r) => [r, r.querySelector('td.rail')]).filter(([, cell]) => cell)
      return {
        pitches: pitches.length,
        median: sorted[sorted.length >> 1] ?? null,
        // A target's pitch, the least of them, and how many were read.
        targets: pitches.filter((p) => p.target).length,
        target: Math.min(...pitches.filter((p) => p.target).map((p) => p.pitch)),
        prose: prose.length,
        offset: Math.max(0, ...prose.map(([words, figure]) => Math.abs(line(words).bottom - line(figure).bottom))),
        rails: rails.length,
        short: Math.max(0, ...rails.map(([r, cell]) => cell.getBoundingClientRect().height - cell.querySelector('i').getBoundingClientRect().height)),
      }
    }
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    // A register, a classification with its rail, a driver's seasons with
    // their one-line prose column of teams, and a season's standings.
    const tables = [
      ['/drivers', 'Drivers', null],
      ['/races/1976/9', 'British', 'Classification'],
      ['/drivers/hamilton', 'Lewis Hamilton', 'Season by season'],
      ['/seasons/2024', '2024', "Final drivers' standings"],
    ]
    for (const width of [1440, 1024]) {
      await page.setViewportSize({ width, height: 900 })
      await plain.setViewportSize({ width, height: 900 })
      for (const [route, heading, name] of tables) {
        await go(route, heading)
        await page
          .waitForFunction((n) => !n || [...document.querySelectorAll('#root main section > h2')].some((h) => h.textContent.trim().startsWith(n)), name, { timeout: 10000 })
          .catch(() => null)
        await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
        const halves = [
          ['app', await page.evaluate(readRows, ['#root main', name])],
          ['static', await plain.evaluate(readRows, ['#prerendered main', name])],
        ]
        for (const [half, got] of halves) {
          const where = `${route} at ${width} (${half}), ${name ?? 'the register'}`
          if (!got || got.pitches < 5) {
            fail(`${where}: no table of rows to read`)
            continue
          }
          if (width >= 1180) {
            truthy(got.median >= 24 && got.median <= 26, `${where}: rows at the reference density (${got.median.toFixed(1)} px a row)`)
          } else {
            atLeast(Math.round(got.median * 10) / 10, 36, `${where}: rows keep the reading row below 1180`)
          }
          truthy(
            got.targets > 0 && got.target >= 24,
            `${where}: a row holding a link is 24 px from the next, or more (${got.target.toFixed(2)}, ${got.targets} rows)`,
          )
          // Each table is chosen for what it holds, so what it holds is
          // required, at each width and in each half: a classification that
          // lost its rail, or seasons that lost their one-line prose, would
          // otherwise pass on nothing.
          if (name === 'Classification') atLeast(got.rails, 1, `${where}: rows with a result rail`)
          if (name === 'Season by season') atLeast(got.prose, 1, `${where}: one-line prose cells beside a figure`)
          if (got.rails) truthy(got.short <= 1.5, `${where}: the result rail fills its row (${got.short.toFixed(1)} px short)`)
          if (got.prose) truthy(got.offset <= 0.5, `${where}: a one-line prose cell sits on its row's line (${got.offset.toFixed(1)} px off, ${got.prose} rows)`)
        }
        const [[, app], [, flat]] = halves
        if (app && flat) {
          truthy(
            Math.abs(app.median - flat.median) <= 0.5,
            `${route} at ${width}: ${name ?? 'the register'} draws one density in both halves (${app.median.toFixed(1)}, ${flat.median.toFixed(1)})`,
          )
        }
      }
    }
    await noJs.close()
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  // VD-106. The season-by-season tables group their heads and draw each
  // season's rounds, in both halves alike: the same groups over the same
  // spans, a <colgroup> for each, and in every row the same bars and ticks
  // as the database holds rounds. The cells' words are compared row for row
  // by the parity section; this is the shape the words cannot show.
  await section('Season by season: column groups and the rounds, in both halves  (VD-106)', async () => {
    const read = ([root, name]) => {
      const main = document.querySelector(root)
      const h2 = [...main.querySelectorAll('section > h2, h2')].find((h) => h.textContent.trim().startsWith(name))
      const table = (h2?.closest('section') ?? h2?.parentElement)?.querySelector('.table-wrap table')
      if (!table) return null
      const rows = [...table.querySelectorAll('thead tr')]
      const span = (cell) => Number(cell.getAttribute('colspan') ?? 1)
      const year = (tr) => tr.querySelector('th[scope="row"]')?.textContent.trim()
      return {
        headRows: rows.length,
        groups: [...(rows[0]?.children ?? [])].map((c) => `${c.tagName === 'TH' ? `${c.getAttribute('scope')} ${c.textContent.trim()}` : '-'}:${span(c)}`),
        colgroups: [...table.querySelectorAll(':scope > colgroup')].map((c) => Number(c.getAttribute('span') ?? 1)),
        columns: rows[rows.length - 1]?.children.length ?? 0,
        sticky: rows[0] ? getComputedStyle(rows[0].querySelector('th') ?? rows[0].firstElementChild).position : null,
        // A group's label is drawn above the heads it names, not over the
        // first row: its bottom edge at or above their top.
        above: rows.length === 2 && [...rows[0].querySelectorAll('th')].every((th) => th.getBoundingClientRect().bottom <= rows[1].getBoundingClientRect().top + 0.5),
        bars: Object.fromEntries(
          [...table.querySelectorAll('tbody tr')].map((tr) => [year(tr), [tr.querySelectorAll('svg.spark .spark-run').length, tr.querySelectorAll('svg.spark .spark-miss').length]]),
        ),
      }
    }
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    const cases = [
      ['/drivers/hamilton', 'Lewis Hamilton', 'hamilton', 'driver_id'],
      ['/constructors/ferrari', 'Ferrari', 'ferrari', 'constructor_id'],
    ]
    for (const [route, heading, id, key] of cases) {
      await go(route, heading)
      await page
        .waitForFunction(() => document.querySelector('#root main thead tr.groups') !== null, null, { timeout: 10000 })
        .catch(() => null)
      await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      const app = await page.evaluate(read, ['#root main', 'Season by season'])
      const flat = await plain.evaluate(read, ['#prerendered main', 'Season by season'])
      if (!app || !flat) {
        fail(`${route}: a "Season by season" table in both halves (app ${!!app}, static ${!!flat})`)
        continue
      }
      is(app.headRows, 2, `${route}: the app's seasons carry a row of groups over the column heads`)
      truthy(
        app.groups.includes('colgroup Qualifying:1') && app.groups.some((g) => g.startsWith('colgroup Races:')),
        `${route}: Qualifying and Races are groups, scoped to their columns (${app.groups.join(', ')})`,
      )
      is(flat.groups.join(', '), app.groups.join(', '), `${route}: the static groups are the app's, over the same spans`)
      is(app.colgroups.reduce((a, b) => a + b, 0), app.columns, `${route}: the app's column groups hold every column once`)
      is(flat.colgroups.join(','), app.colgroups.join(','), `${route}: and the static page writes the same <colgroup>s`)
      truthy(app.sticky !== 'sticky', `${route}: the groups are not held under the masthead; the column heads are (${app.sticky})`)
      truthy(app.above && flat.above, `${route}: each group's label is drawn above the column heads, in both halves (app ${app.above}, static ${flat.above})`)
      // The database's own count of each season's rounds, classified and not.
      const expected = Object.fromEntries(
        db
          .prepare(
            `SELECT year, SUM(place IS NOT NULL) AS bars, SUM(place IS NULL) AS ticks
             FROM (SELECT r.year, r.id, MIN(e.finish_position) AS place
                     FROM race_entries e JOIN races r ON r.id = e.race_id
                    WHERE e.${key} = ? GROUP BY r.id)
            GROUP BY year`,
          )
          .all(id)
          .map((r) => [String(r.year), [r.bars, r.ticks]]),
      )
      const differs = (got) => Object.keys(expected).filter((year) => JSON.stringify(got[year]) !== JSON.stringify(expected[year]))
      is(differs(app.bars).join(', '), '', `${route}: each of ${Object.keys(expected).length} seasons draws a bar a round classified and a tick a round not, in the app`)
      is(differs(flat.bars).join(', '), '', `${route}: and on the static page`)
    }
    await noJs.close()
  })

  // VD-105, VD-110. A season's standings mark their leader in the row and
  // carry a bar beside each total, in both halves alike: the same rows marked,
  // the same pill, the same shares. The cells' words are compared row for
  // row by the parity section; these are what the words cannot show. 2026 is
  // a title settled with rounds to run, in the teams' liveries; 1997 holds a
  // disqualified driver with points and no position, in the years no colour
  // is on record (1968 to 2009); 1958 is in the national racing colours.
  await section('/seasons/2026 /seasons/1997 /seasons/1958  (the leader in the row and a bar in the points, in both halves: VD-105, VD-110)', async () => {
    const read = ([root, name]) => {
      const main = document.querySelector(root)
      // "Drivers' standings after round 20", or "Final drivers' standings".
      const h2 = [...main.querySelectorAll('h2')].find((h) => h.textContent.trim().toLowerCase().includes(name))
      if (!h2) return null
      // The table under this heading: its sibling on the static page, where
      // one parent holds every heading, and inside its section in the app.
      let table = null
      for (let el = h2.nextElementSibling; !table && el && el.tagName !== 'H2'; el = el.nextElementSibling) {
        table = el.matches('.table-wrap') ? el.querySelector('table') : el.querySelector('.table-wrap table')
      }
      if (!table) return null
      const rows = [...table.querySelectorAll('tbody tr')]
      const bar = (r) => r.querySelector('.value-bar > i')
      const lead = rows.find((r) => r.classList.contains('is-leader'))
      const wins = [...table.querySelectorAll('thead th')].find((th) => th.textContent.trim().startsWith('Wins'))
      const first = lead && bar(lead)
      return {
        rows: rows.length,
        leaders: rows.filter((r) => r.classList.contains('is-leader')).map((r) => r.querySelector('th[scope="row"]')?.textContent.trim()),
        pills: [...table.querySelectorAll('.pill-champion')].map((pill) => pill.textContent.trim()),
        shares: rows.map((r) => (bar(r) ? Number(bar(r).style.getPropertyValue('--share')) : null)),
        coloured: rows.filter((r) => r.querySelector('.value-bar > i.livery-series')).length,
        weight: lead ? getComputedStyle(lead.querySelector('th[scope="row"]')).fontWeight : null,
        // The ink rules above and below the leader's row, as two inset
        // shadows: a table that fits its box clears its first row's top
        // border in the app, so a border would vanish at the handover.
        rules: lead ? getComputedStyle(lead.querySelector('th[scope="row"]')).boxShadow : null,
        drawn: first ? first.getBoundingClientRect().width : 0,
        wins: wins ? getComputedStyle(wins).display : null,
        // On a phone the bar stacks under its figure.
        stacked: first ? first.getBoundingClientRect().top >= first.previousElementSibling.getBoundingClientRect().bottom - 0.5 : null,
      }
    }
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
    const plain = await noJs.newPage()
    for (const year of [2026, 1997, 1958]) {
      const route = `/seasons/${year}`
      for (const width of [1440, 375]) {
        await page.setViewportSize({ width, height: 900 })
        await plain.setViewportSize({ width, height: 900 })
        await go(route, String(year))
        await page
          .waitForFunction(() => document.querySelector('#root main tr.is-leader') !== null, null, { timeout: 10000 })
          .catch(() => null)
        await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
        for (const kind of ['drivers', 'constructors']) {
          const where = `${route} at ${width}, ${kind}`
          const name = `${kind}' standings`
          const app = await page.evaluate(read, ['#root main', name])
          const flat = await plain.evaluate(read, ['#prerendered main', name])
          if (!app || !flat) {
            fail(`${where}: a standings table in both halves (app ${!!app}, static ${!!flat})`)
            continue
          }
          const leaders = count(`SELECT COUNT(*) FROM v_standings_final WHERE year = ? AND table_type = ? AND position = 1`, year, kind)
          const totals = count(`SELECT COUNT(*) FROM v_standings_final WHERE year = ? AND table_type = ? AND points IS NOT NULL`, year, kind)
          is(app.leaders.length, leaders, `${where}: the app marks every row at P1 as the leader, and no other`)
          is(flat.leaders.join(' | '), app.leaders.join(' | '), `${where}: the static page marks the same rows`)
          is(app.weight, '600', `${where}: the leader's row is semibold`)
          is((app.rules ?? '').match(/inset/g)?.length ?? 0, 2, `${where}: the leader's row has a rule above and below it (${app.rules})`)
          is(flat.rules, app.rules, `${where}: the static page draws the leader's rules as the app does`)
          is(app.shares.filter((v) => v !== null).length, totals, `${where}: a bar beside every total held`)
          is(flat.shares.join(','), app.shares.join(','), `${where}: the static bars are the app's shares`)
          is(Math.max(...app.shares.filter((v) => v !== null)), 1, `${where}: the leader's total is the whole of the scale`)
          truthy(app.drawn > 0, `${where}: the leader's bar is drawn (${app.drawn.toFixed(1)} px)`)
          is(flat.pills.join(' | '), app.pills.join(' | '), `${where}: the champion's pill reads the same in both halves`)
          const champion = one(`SELECT ${kind === 'drivers' ? 'drivers_champion' : 'constructors_champion'} FROM seasons WHERE year = ?`, year)
          is(app.pills.length, champion ? 1 : 0, `${where}: one pill, on the champion's row (${app.pills.join(', ')})`)
          if (year === 1997) is(app.coloured + flat.coloured, 0, `${where}: no colour is on record, so every bar is ink`)
          else truthy(app.coloured > 0 && app.coloured === flat.coloured, `${where}: the bars wear the rows' colours (${app.coloured}, ${flat.coloured})`)
          if (kind === 'drivers') {
            const wins = width < 768 ? 'none' : 'table-cell'
            is(`${app.wins} ${flat.wins}`, `${wins} ${wins}`, `${where}: Wins ${width < 768 ? 'goes on a phone' : 'is drawn'}, in both halves`)
          }
          if (width < 768) truthy(app.stacked && flat.stacked, `${where}: the bar stacks under its figure on a phone (app ${app.stacked}, static ${flat.stacked})`)
        }
      }
    }
    // 2026's title was settled with rounds to run, and while a round is still
    // scheduled the pill names the round it was settled at; once none is,
    // the season is over and the pill says champion and nothing more, as
    // crownedTitles() says nothing of a finished season (AF-195).
    const running = count(`SELECT COUNT(*) FROM races WHERE year = 2026 AND status = 'scheduled'`) > 0
    await page.setViewportSize({ width: 1280, height: 900 })
    await go('/seasons/2026', '2026')
    await page.waitForFunction(() => document.querySelector('#root main .pill-champion') !== null, null, { timeout: 10000 }).catch(() => null)
    const pill = await page.$eval('#root main .pill-champion', (el) => el.textContent.trim()).catch(() => null)
    if (running) truthy(/^champion · settled R\d+$/.test(pill ?? ''), `/seasons/2026: the champion's pill names the round the title was settled at (${pill})`)
    else is(pill, 'champion', '/seasons/2026: a season run to its end names no settling round in the pill')
    await noJs.close()
  })

  // -------------------------------------------------------------- circuits

  await section('/circuits', async () => {
    await go('/circuits', 'Circuits')
    const everyVenue = count('SELECT COUNT(*) FROM v_circuits')
    is((await tableRows())[0], everyVenue, 'the circuit register')

    // IA-19: this year's calendar, the fourth register's share of the one
    // chip. A toggle and not a fifth type chip, because IX-35 is the record
    // of what happens when a second axis is filed into that group - and it
    // composes with the type, which is the whole point.
    //
    // The season is meta.current_season and NOT MAX(races.year): the 2027
    // calendar was announced on 2026-09-16 and is already in the register.
    {
      const season = one("SELECT value FROM meta WHERE key = 'current_season'")
      const onCalendar = count('SELECT COUNT(DISTINCT circuit_id) FROM races WHERE year = ?', season)
      truthy(onCalendar > 0 && onCalendar < everyVenue, `there is a ${season} calendar to keep`)
      truthy(
        count('SELECT COUNT(*) FROM races WHERE year > ?', season) > 0,
        'a later calendar is already in the register, which is what the anchor is for',
      )
      const label = `On the ${season} calendar`
      const toggle = `.filters button[aria-label="${label} only"]`
      truthy(
        (await page.$eval(toggle, (b) => b.textContent.trim())) === label,
        'the toggle carries the same words the other three registers put on their chip',
      )
      await page.click(toggle)
      await page.waitForFunction(
        (n) => document.querySelector('#root main .table-wrap')?.dataset.rows === String(n),
        onCalendar,
        { timeout: 10000 },
      )
      is((await tableRows())[0], onCalendar, `the calendar toggle keeps the ${onCalendar} venues run in ${season}`)

      // It composes with the type chips, which is what a toggle buys over a
      // fifth chip in that group (IX-35).
      const type = one('SELECT circuit_type FROM v_circuits WHERE circuit_type IS NOT NULL GROUP BY circuit_type ORDER BY COUNT(*) DESC LIMIT 1')
      const both = count(
        `SELECT COUNT(DISTINCT v.id) FROM v_circuits v
          WHERE v.circuit_type = ? AND EXISTS (SELECT 1 FROM races r WHERE r.circuit_id = v.id AND r.year = ?)`,
        type,
        season,
      )
      await page.click(`[role="group"][aria-label="Filter circuits by type"] button:has-text("${type}")`)
      await page.waitForFunction(
        (n) => document.querySelector('#root main .table-wrap')?.dataset.rows === String(n),
        both,
        { timeout: 10000 },
      )
      is((await tableRows())[0], both, `the calendar and the type compose: ${both} ${type} venues in ${season}`)
      await page.click(toggle)
      await page.click('[role="group"][aria-label="Filter circuits by type"] button:has-text("All types")')
      await page.waitForFunction(
        (n) => document.querySelector('#root main .table-wrap')?.dataset.rows === String(n),
        everyVenue,
        { timeout: 10000 },
      )
    }

    // VD-50: the register draws each venue once, from F1DB's outline - the
    // drawing that is already in f1.db and needs no centreline parsed. One
    // card per circuit that has one; 79 of the 80 do, and the count says so.
    {
      const drawn = count('SELECT COUNT(DISTINCT circuit_id) FROM circuit_outlines')
      const venues = count('SELECT COUNT(*) FROM v_circuits')
      truthy(drawn < venues, 'at least one venue has no outline, which is what the count is for')
      await page.waitForSelector('#root main .shapecard svg.outline path', { timeout: 20000 })
      is(await page.$$eval('#root main .shapecard', (n) => n.length), drawn, 'every venue F1DB draws has a card')
      is(
        await page.$eval('#root main .section:has(.shapecard) .count', (n) => n.textContent.trim()),
        `${drawn} of ${venues}`,
        'the count names the venues without an outline rather than leaving the grid quietly short',
      )
      const shapes = await page.$eval('#root main .section:has(.shapecard)', (n) => n.textContent)
      truthy(
        shapes.includes('Jules Roy') && shapes.includes('not to scale'),
        'the grid carries its credit once and says the drawings are not to scale',
      )
      // The static register draws the same ones: the pick is SQL, not a
      // renderer's choice, so both halves show the same layout of each venue.
      const staticRegister = await (await fetch(`${BASE}/circuits`)).text()
      is(
        (staticRegister.match(/class="lapcard shapecard"/g) ?? []).length,
        drawn,
        'the static register draws the same venues',
      )
      // AX-25: sized, so a page whose CSS has not arrived draws a 200 px
      // square rather than one the width of the viewport, 79 times over.
      truthy(
        (staticRegister.match(/<svg class="outline" width="\d+" height="\d+"/g) ?? []).length === drawn,
        'every prerendered outline carries an intrinsic size',
      )
      const raceRoute = one(`SELECT '/races/' || r.year || '/' || r.round FROM races r
                               JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
                              WHERE r.status = 'completed' ORDER BY r.year DESC LIMIT 1`)
      const staticRace = await (await fetch(`${BASE}${raceRoute}`)).text()
      truthy(
        !/<svg class="outline" viewBox/.test(staticRace) && /<svg class="outline" width=/.test(staticRace),
        'the race page\u2019s prerendered outline is sized too',
      )
    }

    // AF-23: the strip of 25 thumbnails was the third place the site drew the
    // same circuit. The cards carry what each trace measures instead, and the
    // ODbL credit travels with the figures now that no line is drawn from them.
    // The shapes above are F1DB's drawing, not the trace: the centreline is
    // still not drawn here, which is what this asks.
    if (hasGeometry) {
      await page.waitForSelector('.lapcard', { timeout: 20000 })
      const register = await page.$eval('#root main', (n) => n.textContent)
      is(
        await page.$$eval('.lapcard:not(.shapecard) svg', (n) => n.length),
        0,
        'the register does not draw the traced centrelines a third time',
      )
      is(
        await page.$$eval('.lapcard:not(.shapecard)', (n) => n.length),
        count('SELECT COUNT(DISTINCT circuit_id) FROM geo.circuit_geometry'),
        'every traced centreline has a card',
      )
      truthy(
        register.includes('OpenStreetMap contributors'),
        'the ODbL credit travels with the figures on the register',
      )
    }
  })

  // CD-67: both notes about the layout timelines count them. They were typed,
  // and still said thirteen after ten more were added.
  await section('/circuits /circuits/<circuit>  (how many have a layout timeline: CD-67)', async () => {
    const venues = count('SELECT COUNT(*) FROM circuits')
    const dated = count('SELECT COUNT(*) FROM circuits WHERE id IN (SELECT circuit_id FROM circuit_layouts)')
    const said = `Only ${dated} of the ${venues} have a layout timeline`
    await go('/circuits', 'Circuits')
    truthy((await page.textContent('#root main')).includes(said), `the register says "${said}"`)
    const noJs = await browser.newContext({ javaScriptEnabled: false })
    const plain = await noJs.newPage()
    await plain.goto(`${BASE}/circuits`, { waitUntil: 'load' })
    truthy((await plain.textContent('#prerendered main')).includes(said), 'and so does the static page')
    await noJs.close()
    const bare = db
      .prepare(
        `SELECT id, name FROM v_circuits WHERE races > 1 AND id NOT IN (SELECT circuit_id FROM circuit_layouts)
          ORDER BY races DESC, id LIMIT 1`,
      )
      .get()
    await go(`/circuits/${bare.id}`, bare.name)
    const note = (await page.textContent('#root main')).replace(/\s+/g, ' ')
    truthy(note.includes(`Only ${dated} of the ${venues} circuits have a timeline.`), `/circuits/${bare.id}: and a circuit without one counts them the same`)
  })

  /*
   * AF-133: where winners start, on Austin's page and Monza's, in both
   * halves - the figures in the words the functions give them, one chip per
   * race, Monza's first slot as its count, and the grid shown from 768 px
   * with the strip below it.
   */
  await section('/circuits/cota /circuits/monza  (where winners start: AF-133)', async () => {
    const read = (root) => {
      const main = document.querySelector(root)
      const clean = (node) => node.textContent.replace(/\s+/g, ' ').trim()
      const shown = (node) => !!node && getComputedStyle(node).display !== 'none'
      return {
        fields: [...main.querySelectorAll('dl.fields')].map((dl) =>
          [...dl.querySelectorAll('dt')].map((dt) => `${clean(dt)}: ${clean(dt.nextElementSibling)}`),
        ).flat(),
        chips: main.querySelectorAll('.win-chip').length,
        counts: [...main.querySelectorAll('svg.grid-starts-grid .value-text')].map(clean),
        grid: shown(main.querySelector('svg.grid-starts-grid')),
        strip: shown(main.querySelector('svg.grid-starts-strip')),
      }
    }
    for (const id of ['cota', 'monza']) {
      const route = `/circuits/${id}`
      const races = winnerStarts(db.prepare(STARTS).all(id))
      const items = historyBlock({ races, layouts: db.prepare(CIRCUIT_LAYOUTS).all(id), seasons: db.prepare(STARTS_SEASONS).all() }).figures
      truthy(items.length >= 4, `${route} has its figures to show`)
      await page.setViewportSize({ width: 1440, height: 900 })
      await go(route, db.prepare('SELECT name FROM circuits WHERE id = ?').get(id).name)
      await page.waitForSelector('#root main .win-chip', { timeout: 20000 })
      const app = await page.evaluate(read, '#root main')
      const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
      const plain = await noJs.newPage()
      await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      const served = await plain.evaluate(read, '#prerendered')
      await noJs.close()
      for (const [half, got] of [['app', app], ['static page', served]]) {
        for (const { label, value } of items) truthy(got.fields.includes(`${label}: ${value}`), `${route}, ${half}: "${label}: ${value}"`)
        is(got.chips, races.length, `${route}, ${half}: one chip per race won here`)
        truthy(got.grid && !got.strip, `${route}, ${half}: the grid at 1440, not the strip`)
      }
      if (id === 'monza') {
        const first = races.filter((race) => race.slot === 1).length
        truthy(first > 8, `Monza's first slot holds ${first}, more than a box draws`)
        for (const [half, got] of [['app', app], ['static page', served]]) {
          truthy(got.counts.includes(String(first)), `/circuits/monza, ${half}: the first slot drawn as its count, ${first}`)
        }
      }
      await page.setViewportSize({ width: 375, height: 800 })
      const phone = await page.evaluate(read, '#root main')
      truthy(phone.strip && !phone.grid, `${route} at 375: the strip, not the grid`)
      await page.setViewportSize({ width: 1280, height: 900 })
    }
  })

  /*
   * AF-139: the block read three more ways. Its "most wins" is its own count
   * of the races it draws, and over every race at a circuit that count is the
   * page's two tables, at all 80. Monza's switch holds in the address and Back
   * restores it; the upcoming race's page carries the block for its circuit;
   * and a Grand Prix's page counts every venue it has used.
   */
  await section('/circuits/monza /grands-prix/us /races  (what history says: AF-139)', async () => {
    const pairs = (rows, id, name) => rows.map((row) => `${row[id]}:${row[name]}:${row.wins}`)
    let circuits = 0
    for (const { id } of db.prepare('SELECT id FROM circuits').all()) {
      const races = winnerStarts(db.prepare(STARTS).all(id))
      is(
        pairs(winsBy(races, 'driver_id', 'driver'), 'id', 'name').join(' '),
        pairs(db.prepare(CIRCUIT_WINNERS).all(id), 'driver_id', 'driver').join(' '),
        `${id}: the block's driver wins are Most wins here`,
      )
      is(
        pairs(winsBy(races, 'constructor_id', 'constructor'), 'id', 'name').join(' '),
        pairs(db.prepare(CIRCUIT_TEAMS).all(id), 'constructor_id', 'constructor').join(' '),
        `${id}: the block's team wins are Constructors here`,
      )
      circuits += 1
    }
    truthy(circuits >= 80, `every circuit compared (${circuits})`)

    const chips = (root) => document.querySelectorAll(`${root} .win-chip`).length
    const pressed = () =>
      [...document.querySelectorAll('#root main .chips .chip[aria-pressed="true"]')].map((b) => b.textContent.trim())
    const seasons = db.prepare(STARTS_SEASONS).all()

    // Monza: nine layouts on the register; "this layout" is the latest race's.
    const monza = winnerStarts(db.prepare(STARTS).all('monza'))
    const layouts = db.prepare(CIRCUIT_LAYOUTS).all('monza')
    const one = historyBlock({ races: monza, layouts, seasons, reference: monza.at(-1), asked: SCOPE.layout })
    truthy(one.offered && one.races.length > 0 && one.races.length < monza.length, `Monza's latest layout holds ${one.races.length} of ${monza.length}`)
    await page.setViewportSize({ width: 1280, height: 900 })
    await go('/circuits/monza?history=layout', 'Monza')
    await page.waitForSelector('#root main .win-chip', { timeout: 20000 })
    is(await page.evaluate(chips, '#root main'), one.races.length, '?history=layout: one chip per race on the latest layout')
    is((await page.evaluate(pressed)).join(), SCOPE_OPTIONS[1][1], 'and the switch says so')
    truthy(await page.evaluate((line) => [...document.querySelectorAll('#root main p.note')].some((p) => p.textContent === line), one.line), `the line: ${one.line}`)
    await page.locator('#root main .chips .chip', { hasText: SCOPE_OPTIONS[0][1] }).click()
    await page.waitForFunction((n) => document.querySelectorAll('#root main .win-chip').length === n, monza.length, { timeout: 10000 })
    is(await page.evaluate(() => location.search), '', 'every layout is the default, so the address drops the key')
    await page.locator('#root main .chips .chip', { hasText: SCOPE_OPTIONS[1][1] }).click()
    await page.waitForFunction((n) => document.querySelectorAll('#root main .win-chip').length === n, one.races.length, { timeout: 10000 })
    is(await page.evaluate(() => location.search), '?history=layout', 'and this layout writes it')
    // Away by a chip and Back: the same address, the same count.
    await page.locator('#root main .win-chip a').first().click()
    await page.waitForFunction(() => location.pathname.startsWith('/races/'), null, { timeout: 10000 })
    await settle()
    await page.goBack()
    await page.waitForFunction(() => location.pathname === '/circuits/monza', null, { timeout: 10000 })
    await page.waitForSelector('#root main .win-chip', { timeout: 20000 })
    is(await page.evaluate(() => location.search), '?history=layout', 'Back returns to the address')
    is(await page.evaluate(chips, '#root main'), one.races.length, 'and to the one layout')
    // The static page counts every layout and has no switch.
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1280, height: 900 } })
    const plain = await noJs.newPage()
    await plain.goto(`${BASE}/circuits/monza?history=layout`, { waitUntil: 'load' })
    is(await plain.evaluate(chips, '#prerendered'), monza.length, 'the static page counts every layout')
    is(await plain.evaluate(() => document.querySelectorAll('#prerendered .chips').length), 0, 'and has no switch')

    // A Grand Prix at several venues: every race won, by the event, in both halves.
    const us = winnerStarts(db.prepare(GRAND_PRIX_STARTS).all('us'))
    const venues = new Set(us.map((race) => race.circuit)).size
    truthy(venues > 1, `the United States Grand Prix's wins are at ${venues} circuits`)
    const gp = historyBlock({ races: us, seasons, grandPrix: true })
    const block = ([root, title]) => {
      const h2 = [...document.querySelectorAll(`${root} h2`)].find((h) => h.textContent.trim() === title)
      const section = h2?.closest('section')
      return section ? { line: section.querySelector('p.note')?.textContent ?? null, chips: section.querySelectorAll('.win-chip').length } : null
    }
    await go('/grands-prix/us', 'United States')
    await page.waitForSelector('#root main .win-chip', { timeout: 20000 })
    await plain.goto(`${BASE}/grands-prix/us`, { waitUntil: 'load' })
    for (const [half, got] of [
      ['app', await page.evaluate(block, ['#root main', GRAND_PRIX_STARTS_HEADING])],
      ['static page', await plain.evaluate(block, ['#prerendered', GRAND_PRIX_STARTS_HEADING])],
    ]) {
      is(got?.chips, us.length, `/grands-prix/us, ${half}: one chip per race won at the event`)
      is(got?.line, gp.line, `/grands-prix/us, ${half}: the line says it counts by the Grand Prix`)
    }
    is(await page.evaluate(() => document.querySelectorAll('#root main .chips').length), 0, 'a Grand Prix has no layout switch')

    // The next round to run: its circuit's block, in both halves, and on no other round.
    const next = db.prepare("SELECT year, round, circuit_id FROM races WHERE status = 'scheduled' ORDER BY year, round LIMIT 1").get()
    if (next) {
      const here = winnerStarts(db.prepare(STARTS).all(next.circuit_id))
      const route = `/races/${next.year}/${next.round}`
      await go(route, String(next.year))
      await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
      if (here.length) await page.waitForSelector('#root main .win-chip', { timeout: 20000 })
      else await settle()
      for (const [half, got] of [
        ['app', await page.evaluate(block, ['#root main', HISTORY_SAYS_HEADING])],
        ['static page', await plain.evaluate(block, ['#prerendered', HISTORY_SAYS_HEADING])],
      ]) {
        is(got?.chips ?? 0, here.length, `${route}, ${half}: one chip per race won at ${next.circuit_id}`)
      }
      const after = db.prepare("SELECT year, round FROM races WHERE status = 'scheduled' AND (year > ? OR (year = ? AND round > ?)) ORDER BY year, round LIMIT 1").get(next.year, next.year, next.round)
      if (after) {
        await plain.goto(`${BASE}/races/${after.year}/${after.round}`, { waitUntil: 'load' })
        is(await plain.evaluate(block, ['#prerendered', HISTORY_SAYS_HEADING]), null, 'the round after it carries none')
      }
    }
    await noJs.close()
  })

  /**
   * AF-05. A layout figure F1DB gives differently is filed against its
   * circuit_layouts row, and the circuit's page shows the open ones directly
   * over the section that lists the layouts, each named by its layout. The
   * static page of every circuit is read; the app's is on the one with the
   * most and on one whose differences were all corrected.
   */
  await section('/circuits/<circuit>  (the layouts\u2019 disagreements: AF-05)', async () => {
    const filed = db
      .prepare(
        `SELECT l.circuit_id AS id, l.layout_name AS layout, l.from_year, l.to_year, d.field, d.stored_value || '/' || d.derived_value AS pair
           FROM discrepancies d JOIN circuit_layouts l ON l.circuit_id || '|' || l.layout_key = d.row_key
          WHERE d.tbl = 'circuit_layouts' AND d.status = 'open' ORDER BY l.from_year, d.id`,
      )
      .all()
    const wanted = new Map()
    for (const row of filed) {
      const years = row.to_year === null ? `since ${row.from_year}` : row.to_year === row.from_year ? row.from_year : `${row.from_year} to ${row.to_year}`
      const label = `${row.layout}${/\d{4}/.test(row.layout) ? '' : `, ${years}`}: ${row.field === 'length_km' ? 'length, km' : row.field}`
      wanted.set(row.id, [...(wanted.get(row.id) ?? []), `${label} = ${row.pair}`])
    }
    const most = [...wanted].sort((a, b) => b[1].length - a[1].length)[0]?.[0]
    const settled = one(`SELECT l.circuit_id FROM discrepancies d JOIN circuit_layouts l ON l.circuit_id || '|' || l.layout_key = d.row_key
      WHERE d.tbl = 'circuit_layouts' GROUP BY l.circuit_id HAVING SUM(d.status = 'open') = 0 LIMIT 1`)
    truthy(most && settled, 'a circuit has an open layout disagreement and another only corrected ones')
    const read = (root) => {
      const main = document.querySelector(root)
      const box = main.querySelector('aside.disagreement')
      const blocks = [...main.querySelectorAll('h2')].map((h) => h.textContent.trim())
      return {
        boxes: main.querySelectorAll('aside.disagreement').length,
        after: box ? blocks[blocks.indexOf(box.querySelector('h2').textContent.trim()) + 1] : null,
        heading: box?.querySelector('h2').textContent.trim() ?? null,
        rows: [...(box?.querySelectorAll('dl > div') ?? [])].map(
          (row) =>
            `${row.querySelector('dt').textContent.trim()} = ${[...row.querySelectorAll('.disagreement-pair > span:not(.disagreement-vs)')].map((s) => s.textContent.trim()).join('/')}`,
        ),
        wide: box ? box.scrollWidth > box.clientWidth + 1 : false,
      }
    }
    const check = (where, got, id) => {
      const want = wanted.get(id) ?? []
      is(JSON.stringify(got.rows), JSON.stringify(want), `${where}: the box holds each open row, by its layout`)
      if (want.length === 0) return is(got.boxes, 0, `${where}: no box where nothing is open`)
      truthy(got.after?.startsWith('Every layout raced here'), `${where}: the box is directly over the layouts \u2014 ${got.after}`)
      is(got.heading, openHeading(WHAT_DISAGREES, want.length), `${where}: and says how many`)
      truthy(!got.wide, `${where}: nothing in it is wider than the box`)
    }
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1280, height: 900 } })
    const plain = await noJs.newPage()
    for (const id of [...wanted.keys(), settled]) {
      await plain.goto(`${BASE}/circuits/${id}`, { waitUntil: 'load' })
      check(`/circuits/${id}, the static page`, await plain.evaluate(read, '#prerendered main'), id)
    }
    await noJs.close()
    for (const width of [1280, 320]) {
      await page.setViewportSize({ width, height: 900 })
      for (const id of [most, settled]) {
        await go(`/circuits/${id}`)
        check(`/circuits/${id}, the app at ${width}`, await page.evaluate(read, '#root main'), id)
      }
    }
    await page.setViewportSize({ width: 1280, height: 900 })
  })

  await section('/circuits/silverstone', async () => {
    // Every address the page asks for, for the gallery's check below that it
    // asks Commons for none of its photographs until it is opened.
    const asked = []
    const heard = (request) => asked.push(request.url())
    page.on('request', heard)
    await go('/circuits/silverstone', 'Silverstone')
    const silverstone = await tableRows()
    truthy(
      silverstone.includes(count("SELECT COUNT(*) FROM races WHERE circuit_id = 'silverstone'")),
      'every race held at Silverstone',
    )
    // AF-03: F1DB's outline of every layout raced here - eight at
    // Silverstone, which no trace could hold - each with its credit, in the
    // app and in the static page alike. IX-32 draws one beside each timeline
    // row, so a drawing can appear more than once: every one of the eight
    // is drawn, and nothing that is not one of them.
    const outlinesHere = count("SELECT COUNT(*) FROM circuit_outlines WHERE circuit_id = 'silverstone'")
    await page.waitForSelector('#root main .outline-card svg.outline path', { timeout: 20000 })
    const drawnLabels = await page.$$eval('#root main .outline-card svg.outline', (n) => n.map((svg) => svg.getAttribute('aria-label')))
    is(new Set(drawnLabels).size, outlinesHere, 'every F1DB layout of Silverstone is drawn')
    truthy(
      await page.$$eval('#root main .outline-card figcaption', (n) => n.length > 0 && n.every((c) => c.textContent.includes('Jules Roy'))),
      'every outline carries its credit',
    )
    // CD-62: in words - the lead as the current layout, from the first year
    // it was raced, every other by its years - and no id of F1DB's.
    const sinceHere = one(
      `SELECT MIN(year) FROM races WHERE status = 'completed' AND f1db_layout_id =
         (SELECT f1db_layout_id FROM races WHERE circuit_id = 'silverstone' AND f1db_layout_id IS NOT NULL ORDER BY year DESC, round DESC LIMIT 1)`,
    )
    const captionsHere = await page.$$eval('#root main .outline-card figcaption', (n) => n.map((c) => c.textContent))
    truthy(captionsHere[0].startsWith(`Current layout, raced since ${sinceHere} · `), `the lead's caption is in words — it reads "${captionsHere[0]}"`)
    truthy(
      captionsHere.every((c) => !/silverstone-\d/.test(c) && /^(Current layout, raced since|Raced in|First raced in) \d{4}/.test(c)),
      'no caption carries an F1DB id, and each says when the layout was raced',
    )
    // A circuit last raced at before last season has no current layout, off
    // the calendar or on its way back to it.
    for (const id of ['sochi', 'portimao']) {
      const last = one(`SELECT MAX(year) FROM races WHERE circuit_id = '${id}' AND f1db_layout_id IS NOT NULL`)
      if (last >= one("SELECT CAST(value AS INTEGER) FROM meta WHERE key = 'current_season'") - 1) continue
      const lead = /<div class="slot"><figure class="outline-card">.*?<figcaption>([^<]*)/s.exec(await (await fetch(`${BASE}/circuits/${id}`)).text())?.[1] ?? ''
      truthy(lead.includes(`last in ${last}`), `/circuits/${id}: the lead is captioned by its years, not as current — it reads "${lead}"`)
    }
    const staticCircuit = await (await fetch(`${BASE}/circuits/silverstone`)).text()
    is(
      (staticCircuit.match(/<figure class="outline-card">/g) ?? []).length,
      drawnLabels.length,
      'the static page draws the same outlines',
    )
    // IX-32/AF-08: the register's timeline is one list with the drawings,
    // one row per circuit_layouts row and per outline no row names, in the
    // app and - it had none at all - the static page, in the same words.
    const timelineRows = count(
      `SELECT (SELECT COUNT(*) FROM circuit_layouts WHERE circuit_id = 'silverstone')
            + (SELECT COUNT(*) FROM circuit_outlines o WHERE o.circuit_id = 'silverstone'
                  AND NOT EXISTS (SELECT 1 FROM circuit_layouts l WHERE l.circuit_id = o.circuit_id AND l.f1db_layout_id = o.f1db_layout_id))`,
    )
    const appRows = await page.$$eval('#root main .layout-timeline > article h3', (n) => n.map((h) => h.textContent))
    is(appRows.length, timelineRows, 'one row per layout in the timeline, and per drawing it does not name')
    truthy(
      !(await page.$$eval('#root main h2', (n) => n.some((h) => h.textContent.startsWith('How it changed')))),
      'the timeline is not drawn a second time as its own section',
    )
    const staticTimeline = staticCircuit.slice(staticCircuit.indexOf('<div class="timeline layout-timeline">'))
    const staticRows = [...staticTimeline.matchAll(/<h3>(.*?)<\/h3>/g)].slice(0, timelineRows).map((m) => unescaped(m[1].replace(/<[^>]+>/g, '')))
    is(JSON.stringify(staticRows), JSON.stringify(appRows), 'the static page carries the same timeline rows, in the same words and order')
    // AX-26: each row's heading is the layout's name and nothing else - no
    // years, length or confidence link run into it - and its facts are a
    // list under it, the same list in both halves.
    const layoutNames = db
      .prepare("SELECT layout_name FROM circuit_layouts WHERE circuit_id = 'silverstone'")
      .all()
      .map((r) => r.layout_name)
    truthy(
      layoutNames.length > 0 && layoutNames.every((name) => appRows.includes(name)),
      'every register row of Silverstone is headed by its name alone',
    )
    truthy(
      (await page.$$eval('#root main .layout-timeline > article h3', (n) => n.every((h) => h.children.length === 0))) &&
        [...staticTimeline.matchAll(/<h3>(.*?)<\/h3>/g)].slice(0, timelineRows).every((m) => !m[1].includes('<')),
      'no timeline heading holds a link or a span, in either half',
    )
    const appFacts = await page.$$eval('#root main .layout-timeline > article dl.layout-facts', (n) =>
      n.map((dl) => [...dl.querySelectorAll('dt, dd')].map((c) => c.textContent).join('|')),
    )
    // A dd's text is its text nodes, read between the tags rather than by
    // stripping them, which CodeQL reads as an incomplete sanitiser.
    const textOf = (html) => [...html.matchAll(/(?:^|>)([^<]*)/g)].map((t) => t[1]).join('')
    const staticFacts = [...staticTimeline.matchAll(/<dl class="layout-facts">(.*?)<\/dl>/g)]
      .slice(0, timelineRows)
      .map((m) => [...m[1].matchAll(/<(dt|dd)>(.*?)<\/\1>/g)].map((d) => unescaped(textOf(d[2]))).join('|'))
    is(appFacts.length, timelineRows, 'every timeline row lists its facts')
    truthy(appFacts.every((f) => f.startsWith('Years|')), 'and each list opens on its years')
    is(JSON.stringify(staticFacts), JSON.stringify(appFacts), 'the static page lists the same facts, in the same words and order')
    // AF-23/VD-44: the cards are all fitted to one box, so the page says they
    // are not to scale - in both renderers, from the one string.
    truthy(
      (await page.$eval('#root main', (n) => n.textContent)).includes('not to scale') &&
        staticCircuit.includes('not to scale'),
      'the app and the static page both say the outlines are not to scale',
    )

    // VD-62: the circuit's photograph, beside the heading - in the header in
    // both halves, with its credit, and an alt that says what it is of. The
    // credit on every circuit page's static half is checked with the other
    // Commons surfaces below; this is the app's half, and the one place in it.
    const pictured = db.prepare(CIRCUIT_PHOTOGRAPH).all('silverstone').filter(canShow)
    is(pictured.length, 1, 'Silverstone has a photograph to show')
    const shown = await page.$$eval('#root main .page > header figure.photo', (figures) =>
      figures.map((figure) => ({
        alt: figure.querySelector('img')?.getAttribute('alt') ?? '',
        caption: figure.querySelector('figcaption')?.textContent ?? '',
      })),
    )
    is(shown.length, 1, 'the app draws it in the header')
    // AF-97: the rest are the gallery, whole behind one closed disclosure,
    // each with what Commons says it shows, and none is asked of Commons
    // until a reader opens it.
    const gallery = db.prepare(CIRCUIT_GALLERY).all('silverstone').filter(canShow)
    atLeast(gallery.length, 2, 'Silverstone has a gallery to open')
    const readGallery = () =>
      page.$eval('#root main #photographs', (node) => ({
        heading: node.querySelector('h2').textContent.replace(/\s+/g, ' ').trim(),
        open: node.querySelector('details.photo-more').open,
        summary: node.querySelector('summary').textContent.trim(),
        outside: [...node.querySelectorAll('figure.photo')].filter((f) => !f.closest('details')).length,
        alts: [...node.querySelectorAll('details figure.photo img')].map((img) => img.getAttribute('alt')),
        captions: [...node.querySelectorAll('figcaption')].map((c) => c.textContent),
        sources: [...node.querySelectorAll('img')].map((img) => img.src),
        link: node.querySelector('p.source-note a')?.getAttribute('href') ?? null,
      }))
    const closed = await readGallery()
    is(closed.heading, `${CIRCUIT_GALLERY_TITLE} ${gallery.length}`, 'its heading counts them')
    is(closed.open, false, 'closed until a reader asks')
    is(closed.summary, photographsAll(gallery.length), 'in words that say what is behind it')
    is(closed.outside, 0, 'with none drawn ahead of it')
    is(closed.alts.join('|'), gallery.map((row) => row.description ?? fileTitle(row.file_name)).join('|'), 'each alt is Commons\u2019 description, or the file\u2019s title')
    is(closed.captions.every((c, i) => c.includes(attribution(gallery[i])) && c.includes(gallery[i].licence.trim())), true, 'and each is credited')
    is(closed.link, categoryUrl(gallery[0].category), 'and the section links everything the category holds')
    const galleryAsked = () => closed.sources.filter((source) => asked.includes(source)).length
    // Scrolled to, so that a lazy image would load if the disclosure let it.
    await page.$eval('#root main #photographs', (node) => node.scrollIntoView())
    await page.waitForTimeout(500)
    is(galleryAsked(), 0, 'nothing in it is asked of Commons while it is closed')
    await page.click('#root main #photographs summary')
    is((await readGallery()).open, true, 'and it opens')
    for (let i = 0; i < 40 && galleryAsked() === 0; i += 1) await page.waitForTimeout(100)
    atLeast(galleryAsked(), 1, 'and its photographs are asked for then')
    page.off('request', heard)
    is(await page.$$eval('#root main figure.photo', (n) => n.length), 1 + gallery.length, 'the page draws no other photograph')
    const bare = db
      .prepare(`SELECT c.id FROM circuits c WHERE NOT EXISTS
                  (SELECT 1 FROM article_images i WHERE i.route = 'circuit_gallery' AND i.circuit_id = c.id) ORDER BY c.id`)
      .get()
    const bareStatic = await (await fetch(`${BASE}/circuits/${bare.id}`)).text()
    truthy(bareStatic.includes('id="prerendered"') && !bareStatic.includes(CIRCUIT_GALLERY_TITLE), `/circuits/${bare.id}, which has none, does not head an empty section`)
    if (pictured[0] && shown[0]) {
      // AF-182 placed the outline on Silverstone's photograph, and the alt
      // says so wherever a placing is stored.
      const drawnOver = Boolean(photoOutline(db.prepare(CIRCUIT_OUTLINES).all('silverstone'), pictured[0]))
      truthy(drawnOver, 'Silverstone has an outline placed on its photograph')
      is(shown[0].alt, circuitPhotographAlt('Silverstone Circuit', drawnOver), 'its alt names the circuit, not the file')
      truthy(
        shown[0].caption.includes(attribution(pictured[0])) &&
          shown[0].caption.includes(pictured[0].licence.trim()) &&
          shown[0].caption.includes(fileTitle(pictured[0].file_name)),
        'its caption names the file, the photographer and the licence',
      )
    }
    const staticHeader = /<header>([\s\S]*?)<\/header>/.exec(staticCircuit)?.[1] ?? ''
    truthy(staticHeader.includes('<div class="page-photo"><figure class="photo">'), 'the static page draws it in the header too')
    // VD-37: the latest layout leads, drawn large, in both renderers - it
    // was the eighth card, alone under a row of seven, and 42 venues with a
    // single layout drew nothing larger than a card a sixth of the row.
    const latestHere = one(
      "SELECT f1db_layout_id FROM races WHERE circuit_id = 'silverstone' AND f1db_layout_id IS NOT NULL ORDER BY year DESC, round DESC LIMIT 1",
    )
    // VD-84 (VD-74): it leads the page, in the opening slot.
    const leadLabel = await page.$eval('#root main .page > .slot .outline-card svg.outline', (n) => n.getAttribute('aria-label'))
    truthy(leadLabel.endsWith(`F1DB layout ${latestHere}`), `the latest layout, ${latestHere}, leads`)
    // PD-60: the timeline's cards are behind a disclosure, closed, so it is
    // opened to measure one.
    const [leadWidth, cardWidth] = await page.$eval('#root main', (n) => {
      n.querySelector('details.layout-cards').open = true
      return [
        n.querySelector('.page > .slot .outline-card svg').getBoundingClientRect().width,
        n.querySelector('.layout-timeline .outline-card svg').getBoundingClientRect().width,
      ]
    })
    truthy(leadWidth > 2 * cardWidth, `the lead is drawn large (${Math.round(leadWidth)} px against ${Math.round(cardWidth)} px)`)
    truthy(
      new RegExp(`<div class="slot"><figure class="outline-card"><svg[^>]*aria-label="[^"]*F1DB layout ${latestHere}"`).test(staticCircuit),
      'the static page leads with the same layout',
    )
    // IX-31: Silverstone has no trace, and 55 of the 80 are in the same
    // position. Saying nothing made an untraced circuit and a failed download
    // the same page.
    truthy(
      (await page.$eval('#root main', (n) => n.textContent)).includes('No traced centreline for this circuit'),
      'a circuit with no trace says so',
    )

    // VD-62: a circuit with no photograph - the Sudschleife is one - draws
    // its page as it always did.
    await go('/circuits/nurburgring-sudschleife', 'Sudschleife')
    is(
      await page.$$eval('#root main figure.photo, #root main .page-photo', (n) => n.length),
      0,
      'a circuit with no photograph draws none, and no empty frame',
    )

    // IX-32: at Monza the two sides disagree, and the list shows both gaps
    // as what they are - a timeline row naming no drawing, and a drawing no
    // row names - where the two sections used to leave them to be found.
    {
      const monzaStatic = await (await fetch(`${BASE}/circuits/monza`)).text()
      await go('/circuits/monza', 'Monza')
      // AF-177: F1DB's outline of Monza over its photograph, in the app as
      // the static page draws it, and over the picture's own box, which is
      // what keeps the line on the track at every width. It is f1.db's, so
      // it is drawn whether or not the geometry file arrived.
      {
        const placed = photoOutline(db.prepare(CIRCUIT_OUTLINES).all('monza'), db.prepare(CIRCUIT_PHOTOGRAPH).get('monza'))
        truthy(placed, 'Monza is placed on its photograph')
        const over = await page.$eval('#root main .page > header figure.photo', (figure) => {
          const box = (n) => n && JSON.stringify(['x', 'y', 'width', 'height'].map((k) => Math.round(n.getBoundingClientRect()[k])))
          return {
            paths: [...figure.querySelectorAll('svg.photo-trace path')].map((p) => [p.getAttribute('d'), p.getAttribute('transform')]),
            svg: box(figure.querySelector('svg.photo-trace')),
            img: box(figure.querySelector('img')),
          }
        })
        const drawn = [placed?.d, placed?.transform]
        is(JSON.stringify(over.paths), JSON.stringify([drawn, drawn]), 'the app draws the outline, casing and line, under the stored placing')
        is(over.svg, over.img, 'over the picture, box for box')
        truthy(
          monzaStatic.includes(`<path class="photo-trace-line" d="${placed?.d}" transform="${placed?.transform}">`),
          'and the static page draws the same line',
        )
      }
      // Attached, not visible: PD-60 puts the rows behind a closed disclosure.
      await page.waitForSelector('#root main .layout-timeline > article', { state: 'attached', timeout: 20000 })
      const undrawn = count("SELECT COUNT(*) FROM circuit_layouts WHERE circuit_id = 'monza' AND f1db_layout_id IS NULL")
      const unnamed = count(
        `SELECT COUNT(*) FROM circuit_outlines o WHERE o.circuit_id = 'monza'
            AND NOT EXISTS (SELECT 1 FROM circuit_layouts l WHERE l.circuit_id = o.circuit_id AND l.f1db_layout_id = o.f1db_layout_id)`,
      )
      truthy(undrawn > 0 && unnamed > 0, 'Monza still has a row with no drawing and a drawing with no row')
      is(await page.$$eval('#root main .layout-timeline .outline-none', (n) => n.length), undrawn, `the ${undrawn} undrawn layouts say so`)
      is(
        await page.$$eval('#root main .layout-timeline h3', (n, words) => n.filter((h) => h.textContent.startsWith(words)).length, NO_TIMELINE_ROW),
        unnamed,
        `the ${unnamed} drawings the timeline does not name say so`,
      )
      truthy(
        monzaStatic.split(`<p class="outline-none">${NO_DRAWING}</p>`).length - 1 === undrawn &&
          monzaStatic.split(`<h3>${NO_TIMELINE_ROW.replace(/'/g, '&#39;')}`).length - 1 === unnamed,
        'the static page shows the same two gaps',
      )
      // AX-26: with the years out of a named row's heading, no two cards on
      // one circuit are headed alike unless the register itself names two
      // layouts alike (Monza's two banked-oval rows): the drawings no row
      // names - three at Marina Bay and at Spa - keep their years. Every
      // circuit with a timeline, in the static half, which draws the
      // headings from the same timelineName as the app.
      const repeated = []
      for (const { circuit_id: id } of db.prepare('SELECT DISTINCT circuit_id FROM circuit_layouts ORDER BY 1').all()) {
        const html = await (await fetch(`${BASE}/circuits/${id}`)).text()
        const cards = html.slice(html.indexOf('<div class="timeline layout-timeline">'))
        const heads = [...cards.matchAll(/<h3>(.*?)<\/h3>/g)].map((m) => unescaped(m[1]))
        const named = db.prepare('SELECT layout_name FROM circuit_layouts WHERE circuit_id = ?').all(id).map((r) => r.layout_name)
        const twice = (list, h) => list.filter((x) => x === h).length > 1
        repeated.push(...heads.filter((h, i) => heads.indexOf(h) !== i && !twice(named, h)).map((h) => `${id}: ${h}`))
        if (id === 'marina-bay') truthy(heads.filter((h) => h.startsWith(NO_TIMELINE_ROW)).length > 1, 'Marina Bay still has two drawings no row names')
      }
      is(JSON.stringify(repeated), '[]', 'no two timeline cards on a circuit share a heading the register does not')

      // PD-60: who wins here comes before the layout history, which is a
      // strip of its rows with the cards closed behind it, then every race,
      // and the trace - method - last. "Most wins here" was 4,600 px down at
      // 1440, behind nine cards; it is inside 1,600 now, in both halves.
      const readOrder = (root) => {
        const main = document.querySelector(root)
        const clean = (node) => node.textContent.replace(/\s+/g, ' ').trim()
        const headings = [...main.querySelectorAll('h2')]
        const wins = headings.find((h) => clean(h).startsWith('Most wins here'))
        const cards = main.querySelector('details.layout-cards')
        return {
          blocks: headings.map(clean),
          wins: wins ? wins.getBoundingClientRect().top + window.scrollY : null,
          closed: !!cards && !cards.open,
          strip: [...main.querySelectorAll('.layout-strip > li')].map(clean),
          rows: [...main.querySelectorAll('.layout-timeline > article h3')].length,
          hidden: main.querySelectorAll('details.layout-cards .outline-card').length,
        }
      }
      const order = ['Most wins here', 'Constructors here', STARTS_HEADING, 'Every layout raced here', 'Every race here']
      const inOrder = (blocks, names) => {
        const at = names.map((name) => blocks.findIndex((b) => b.startsWith(name)))
        return at.every((i, k) => i >= 0 && (k === 0 || i > at[k - 1]))
      }
      await page.setViewportSize({ width: 1440, height: 900 })
      await page.evaluate(() => window.scrollTo(0, 0))
      const app = await page.evaluate(readOrder, '#root main')
      await page.setViewportSize({ width: 1280, height: 900 })
      const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
      const plain = await noJs.newPage()
      await plain.goto(`${BASE}/circuits/monza`, { waitUntil: 'load' })
      const served = await plain.evaluate(readOrder, '#prerendered')
      await noJs.close()
      for (const [half, got] of [['the app', app], ['the static page', served]]) {
        truthy(inOrder(got.blocks, order), `/circuits/monza, ${half}: ${order.join(' → ')} — ${got.blocks.join(' · ')}`)
        truthy(got.wins !== null && got.wins < 1600, `/circuits/monza, ${half}: “Most wins here” at ${Math.round(got.wins)}, inside 1,600 px at 1440`)
        truthy(got.closed, `/circuits/monza, ${half}: the layout cards are closed until opened`)
        is(got.strip.length, got.rows, `/circuits/monza, ${half}: the strip names every row of the timeline`)
      }
      is(JSON.stringify(served.strip), JSON.stringify(app.strip), 'the static strip is the app’s, in the same words and order')
      // SD-38: the race list's count leads with the tile's figure - v_circuits
      // counts the races run - and puts the ones still to run apart, where it
      // used to count both as one figure a race above the tile.
      const run = one("SELECT races FROM v_circuits WHERE id = 'monza'")
      const ahead = one("SELECT scheduled FROM v_circuits WHERE id = 'monza'")
      const racesHeading = `Every race here ${ahead ? `${run} · ${ahead} to come` : run}`
      for (const [half, got] of [['the app', app], ['the static page', served]]) {
        truthy(got.blocks.includes(racesHeading), `/circuits/monza, ${half}: “${racesHeading}” — ${got.blocks.join(' · ')}`)
      }

      // VD-83 (SD-41): the same order where the register holds no timeline -
      // 67 of the 80 opened on a grid of every layout above the winners. The
      // one with the most drawings: the lead drawn large, the others behind
      // a closed disclosure, in both halves.
      const bare = db
        .prepare(
          `SELECT o.circuit_id AS id, COUNT(*) AS drawn FROM circuit_outlines o
            WHERE NOT EXISTS (SELECT 1 FROM circuit_layouts l WHERE l.circuit_id = o.circuit_id)
              AND EXISTS (SELECT 1 FROM v_circuit_winners w WHERE w.circuit_id = o.circuit_id)
            GROUP BY o.circuit_id ORDER BY COUNT(*) DESC, o.circuit_id LIMIT 1`,
        )
        .get()
      if (bare && bare.drawn > 1) {
        const route = `/circuits/${bare.id}`
        await go(route)
        await page.setViewportSize({ width: 1440, height: 900 })
        await page.evaluate(() => window.scrollTo(0, 0))
        const bareApp = await page.evaluate(readOrder, '#root main')
        await page.setViewportSize({ width: 1280, height: 900 })
        const bareContext = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 900 } })
        const barePlain = await bareContext.newPage()
        await barePlain.goto(`${BASE}${route}`, { waitUntil: 'load' })
        const bareServed = await barePlain.evaluate(readOrder, '#prerendered')
        await bareContext.close()
        for (const [half, got] of [['the app', bareApp], ['the static page', bareServed]]) {
          truthy(inOrder(got.blocks, order), `${route}, no timeline, ${half}: ${order.join(' → ')} — ${got.blocks.join(' · ')}`)
          truthy(got.wins !== null && got.wins < 1600, `${route}, ${half}: “Most wins here” at ${Math.round(got.wins)}, inside 1,600 px at 1440`)
          truthy(got.closed, `${route}, ${half}: the other layouts are closed until opened`)
          is(got.hidden, bare.drawn - 1, `${route}, ${half}: all ${bare.drawn - 1} drawings but the lead are behind the disclosure`)
        }
      } else fail('no circuit without a timeline has several drawings and a winner to read the order on')
    }

    // Skipped rather than failed when the overlay is absent: a build without
    // f1-geometry.db is a legitimate one, and the track maps are the only thing
    // it costs. Everything inside needs the centrelines.
    if (!hasGeometry) {
      note('\n(no f1-geometry.db — skipping the traced-circuit checks)')
    } else {
      const traced = one('SELECT circuit_id FROM geo.circuit_geometry WHERE closes = 1 ORDER BY node_count DESC LIMIT 1')

      note(`\n/circuits/${traced}  (traced geometry)`)
      await go(`/circuits/${traced}`)
      await page.waitForSelector('#root main a[href*="openstreetmap.org/relation"]', { timeout: 20000 })
      const relation = one('SELECT osm_relation FROM geo.circuit_geometry WHERE circuit_id = ?', traced)
      const measured = one('SELECT measured_km FROM geo.circuit_geometry WHERE circuit_id = ?', traced)
      const traceText = await page.$eval('#root main', (n) => n.textContent)
      truthy(
        await page.$(`#root main a[href="https://www.openstreetmap.org/relation/${relation}"]`),
        'the relation the trace came from is named and linked',
      )
      truthy(traceText.includes(`${measured.toFixed(3)} km`), 'the measured length is the one the build stored')
      truthy(traceText.includes('OpenStreetMap contributors'), 'the ODbL attribution travels with the figures')
      // AF-23: one circuit, one picture. The trace is not drawn a second time
      // beside the outlines, here or anywhere.
      truthy(!(await page.$('svg.lapfigure')), 'the trace is stated, not drawn again')
      const headings = await page.$$eval('#root main h2', (n) => n.map((h) => h.textContent))
      const outlineAt = headings.findIndex((h) => h.startsWith('Every layout raced here'))
      const racesAt = headings.findIndex((h) => h.startsWith('Every race here'))
      const traceAt = headings.findIndex((h) => h.startsWith('Traced and measured'))
      // PD-60: the trace is method, so it follows the races as well. The
      // current outline leads the page in its slot (VD-84); the other
      // drawings, where there are any, come before the races.
      const led = !!(await page.$('#root main .page > .slot .outline-card svg.outline'))
      truthy(led && racesAt > outlineAt && traceAt > racesAt, 'the outlines and the races lead and the trace follows them')
      pass(`the overlay merged in the browser — ${traced} read its figures from f1-geometry.db`)

      // CR-33: the static page states the trace the app states, in the same
      // place, and says what the app says where a circuit has none. What
      // follows the heading up to the next one - the app's <section>, the
      // static page's run of siblings - is read the same way in both halves.
      const readTrace = ({ root, heading }) => {
        const main = document.querySelector(root)
        const clean = (node) => node.textContent.replace(/\s+/g, ' ').trim()
        const h2s = [...main.querySelectorAll('h2')]
        const after = []
        const at = h2s.find((node) => clean(node) === heading)
        for (let node = at?.nextElementSibling; node && node.tagName !== 'H2'; node = node.nextElementSibling) after.push(node)
        const dls = after.filter((node) => node.matches('dl.fields'))
        return {
          headings: h2s.map(clean),
          note: after.filter((node) => node.matches('p.note')).map(clean),
          fields: dls.flatMap((dl) => [...dl.querySelectorAll('dt')].map((dt) => `${clean(dt)}: ${clean(dt.nextElementSibling)}`)),
          links: dls.flatMap((dl) => [...dl.querySelectorAll('a')].map((a) => a.getAttribute('href'))),
          credit: after.filter((node) => node.matches('p.faint')).map(clean),
          untraced: [...main.querySelectorAll('p.note')].map(clean).filter((t) => t.startsWith('No traced centreline')),
        }
      }
      const untraced = one(
        `SELECT c.id FROM circuits c
          WHERE NOT EXISTS (SELECT 1 FROM geo.circuit_geometry g WHERE g.circuit_id = c.id)
          ORDER BY c.gp_count DESC, c.id LIMIT 1`,
      )
      const staticContext = await browser.newContext({ javaScriptEnabled: false })
      const staticPage = await staticContext.newPage()
      for (const id of [traced, untraced]) {
        const route = `/circuits/${id}`
        await go(route)
        await page.waitForFunction(
          (heading) =>
            [...document.querySelectorAll('#root main h2')].some((h) => h.textContent.trim() === heading) ||
            [...document.querySelectorAll('#root main p.note')].some((p) => p.textContent.startsWith('No traced centreline')),
          TRACE_HEADING,
          { timeout: 20000 },
        )
        const app = await page.evaluate(readTrace, { root: '#root main', heading: TRACE_HEADING })
        await staticPage.goto(`${BASE}${route}`, { waitUntil: 'load' })
        const served = await staticPage.evaluate(readTrace, { root: '#prerendered', heading: TRACE_HEADING })
        if (id === traced) {
          const relation = one('SELECT osm_relation FROM geo.circuit_geometry WHERE circuit_id = ?', id)
          truthy(
            served.links.includes(`https://www.openstreetmap.org/relation/${relation}`),
            `${route}, the static page: the relation is named and linked — ${served.links.join(' ')}`,
          )
          truthy(
            served.fields.length > 0 && served.credit.some((c) => c.includes('OpenStreetMap contributors')),
            `${route}, the static page: the figures carry the ODbL credit — ${served.credit.join(' · ')}`,
          )
          const races = served.headings.findIndex((h) => h.startsWith('Every race here'))
          const trace = served.headings.indexOf(TRACE_HEADING)
          truthy(races >= 0 && trace > races, `${route}, the static page: the trace follows the races — ${served.headings.join(' · ')}`)
          is(JSON.stringify(served.fields), JSON.stringify(app.fields), `${route}: the static trace's fields are the app's, in its words`)
          is(JSON.stringify(served.links), JSON.stringify(app.links), `${route}: and link where the app's do`)
          is(JSON.stringify(served.note), JSON.stringify(app.note), `${route}: under the app's rule`)
          is(JSON.stringify(served.credit), JSON.stringify(app.credit), `${route}: with the app's credit`)
        } else {
          truthy(served.untraced.length === 1, `${route}, the static page: a circuit without a trace says so — ${served.untraced.join(' · ')}`)
          truthy(!served.headings.includes(TRACE_HEADING), `${route}, the static page: and has no trace section`)
          is(JSON.stringify(served.untraced), JSON.stringify(app.untraced), `${route}: in the app's words`)
        }
      }
      await staticContext.close()
    }

  })

  // ----------------------------------------------------------- grands prix

  // IA-01: the event a race is an edition of, which had a table, a view and
  // no page. Three ways in - the race page's Grand Prix field, the circuit
  // page's race list and /races - and the event's own page holding what no
  // circuit page can: the French Grand Prix's seven venues on one page.
  await section('/grands-prix  (the event, across its venues)', async () => {
    await go('/grands-prix', 'Grands Prix')
    is((await tableRows())[0], count('SELECT COUNT(*) FROM grands_prix'), 'every Grand Prix in the register')

    await go('/grands-prix/french', 'French Grand Prix')
    is(
      await rowsUnder('Where it has been held'),
      count("SELECT COUNT(DISTINCT circuit_id) FROM races WHERE gp_id = 'french'"),
      'every circuit the French Grand Prix has used',
    )
    is(
      await rowsUnder('Every edition'),
      count("SELECT COUNT(*) FROM races WHERE gp_id = 'french'"),
      'and every edition of it',
    )

    // CD-49: every Grand Prix run opens on where it was held and who has won
    // it most, from the race records, with any note after it - in both
    // renderers. An event's note no longer stands in for the sentence.
    const gpLede = async (id) => {
      const html = await (await fetch(`${BASE}/grands-prix/${id}`)).text()
      const found = html.match(/<h1>[^<]*<\/h1>\s*<p class="lede">([^<]*)<\/p>/)
      return found ? unescaped(found[1]) : null
    }
    const run = db
      .prepare(`SELECT id, notes FROM grands_prix g WHERE EXISTS (SELECT 1 FROM races r WHERE r.gp_id = g.id AND r.status = 'completed') ORDER BY id`)
      .all()
    const unled = []
    for (const { id } of run) if (!(await gpLede(id))?.startsWith('Held at ')) unled.push(id)
    truthy(run.length > 0 && unled.length === 0, `every Grand Prix run opens its static page on where it was held (${run.length}; not: ${unled.join(', ') || 'none'})`)
    // The one driver with the most wins, where one driver alone has more than
    // one: the case the sentence names a winner, by "has won it most" or, for
    // a sweep, "has won every edition".
    const soleLeader = (id) => {
      const [first, second] = db
        .prepare(
          `SELECT d.full_name AS name, COUNT(DISTINCT r.id) AS wins FROM races r
             JOIN race_entries e ON e.race_id = r.id AND e.finish_position = 1
             JOIN drivers d ON d.id = e.driver_id
            WHERE r.gp_id = ? GROUP BY e.driver_id ORDER BY wins DESC LIMIT 2`,
        )
        .all(id)
      return first && first.wins > 1 && first.wins !== second?.wins ? first.name : null
    }
    for (const written of [false, true]) {
      const event = run.find((row) => Boolean(row.notes?.trim()) === written && soleLeader(row.id))
      if (!event) {
        pass(`no Grand Prix with one leading winner ${written ? 'has' : 'lacks'} a note`)
        continue
      }
      const staticLede = await gpLede(event.id)
      await go(`/grands-prix/${event.id}`)
      is(await text('#root main .lede'), staticLede, `/grands-prix/${event.id}: the app opens on the static page's words`)
      truthy(
        [`${soleLeader(event.id)} has won it most`, `${soleLeader(event.id)} has won every edition`].some((said) => staticLede?.includes(said)),
        `/grands-prix/${event.id}: and names who has won it most — "${staticLede}"`,
      )
      if (written) {
        const note = event.notes.trim()
        truthy(staticLede.endsWith(` ${note}`), `/grands-prix/${event.id}: the note follows the sentence rather than replacing it`)
      }
    }

    // A venue booked and not yet raced is a row, marked, and is not counted
    // among the circuits the event has used.
    const booked = db
      .prepare(`SELECT gp_id FROM races GROUP BY gp_id, circuit_id HAVING SUM(status = 'completed') = 0 LIMIT 1`)
      .get()?.gp_id
    if (booked) {
      await go(`/grands-prix/${booked}`)
      const venues = await page.$$eval('#root main h2', (nodes) =>
        nodes.find((h) => h.textContent.startsWith('Where it has been held'))?.closest('section')?.textContent ?? '',
      )
      truthy(venues.includes(NOT_YET_RUN) && venues.includes('to come'), `/grands-prix/${booked}: a booked venue is marked, and counted apart`)
    } else pass('no Grand Prix is booked at a venue it has not raced at')

    // The race page's field, which was dead text, in both renderers.
    const british = db.prepare("SELECT year, round FROM races WHERE gp_id = 'british' AND status = 'completed' ORDER BY year LIMIT 1").get()
    await go(`/races/${british.year}/${british.round}`, 'British Grand Prix')
    truthy(
      (await page.$$eval('#root main dl.fields a', (nodes) => nodes.map((a) => a.getAttribute('href')))).includes('/grands-prix/british'),
      'a race page links its Grand Prix',
    )
    truthy(
      (await (await fetch(`${BASE}/races/${british.year}/${british.round}`)).text()).includes('href="/grands-prix/british"'),
      'and so does its static page',
    )

    // The circuit page's race list names the events held there.
    await go('/circuits/silverstone', 'Silverstone')
    truthy(
      (await page.$$eval('#root main p.measure a', (nodes) => nodes.map((a) => a.getAttribute('href')))).includes('/grands-prix/british'),
      'a circuit page links the Grands Prix held there',
    )
    truthy(
      (await (await fetch(`${BASE}/circuits/silverstone`)).text()).includes('href="/grands-prix/british"'),
      'and so does its static page',
    )

    // And /races offers the way in.
    await go('/races', 'Races')
    truthy(
      (await page.$$eval('#root main nav.onward a', (nodes) => nodes.map((a) => a.getAttribute('href')))).includes('/grands-prix'),
      '/races leads to the Grands Prix',
    )
  })

  // ------------------------------------------------------------------ cars

  await section('/cars', async () => {
    await go('/cars', 'Cars')
    is((await tableRows())[0], count('SELECT COUNT(*) FROM chassis'), 'the chassis register')

    // AX-22: each card's frame and heading are links to one page. The heading
    // is the one a keyboard or a screen reader meets; the frame is hidden from
    // both, so a card is one tab stop, not two with the same destination.
    {
      const cards = await page.$$eval('#root main .carcard', (els) =>
        els.map((card) => {
          const reachable = [...card.querySelectorAll('a[href]')].filter(
            (a) => a.tabIndex >= 0 && !a.closest('[aria-hidden="true"]'),
          )
          return reachable.filter((a) => a.getAttribute('href').startsWith('/cars/')).length
        }),
      )
      is(cards.length, count('SELECT COUNT(*) FROM cars'), 'a card per curated car')
      truthy(
        cards.every((n) => n === 1),
        `every card reaches its car page once from the keyboard (${cards.join(',')})`,
      )
    }

    // AF-58: a card's meta line carries the builder's mark where the car's
    // last season is in a colour era (before 1968, from 2010), and none in
    // the declared 1968-2009 gap. Read per card against the car's to_year.
    {
      const marks = await page.$$eval('#root main .carcard', (els) =>
        els.map((card) => ({
          id: card.querySelector('h3 a')?.getAttribute('href')?.split('/').pop(),
          mark: Boolean(card.querySelector('.carcard-meta i.livery')),
        })),
      )
      const eras = marks.map(({ id }) => {
        const year = count('SELECT to_year FROM cars WHERE id = ?', id)
        return year < 1968 || year >= 2010
      })
      truthy(eras.some(Boolean) && eras.some((e) => !e), 'the cards span a colour era and the gap')
      is(
        marks.filter((m, i) => m.mark !== eras[i]).map((m) => m.id).join(','),
        '',
        'a card carries a mark exactly when its last season is in a colour era',
      )
    }

    // IA-19: 1,153 rows opening on 1950, and no route at all to this year's
    // chassis until now. The register's own Seasons span is the test, because
    // season_entries carries the car as the team names it and will not join.
    {
      const season = one("SELECT value FROM meta WHERE key = 'current_season'")
      const thisYear = count(
        'SELECT COUNT(*) FROM chassis WHERE first_year <= ? AND last_year >= ?',
        season,
        season,
      )
      truthy(thisYear > 0, `there are ${season} chassis to keep`)
      const group = '[role="group"][aria-label="Filter cars by kind"]'
      truthy(
        await page.$(`${group} button:has-text("On the ${season} grid")`),
        'the chip is the one /drivers and /constructors carry, in the same words',
      )
      await page.click(`${group} button:has-text("On the ${season} grid")`)
      await page.waitForFunction(
        (n) => document.querySelector('#root main .table-wrap')?.dataset.rows === String(n),
        thisYear,
        { timeout: 10000 },
      )
      is((await tableRows())[0], thisYear, `the grid chip keeps the ${thisYear} chassis raced in ${season}`)
    }
  })

  // Six ids name a car that no single chassis shares an id with. No race entry
  // is ever attributed to `lotus-72` itself, so a page that queries only that
  // id shows nothing and then reports a discrepancy it invented.
  await section('/cars/lotus-72  (a car, not a chassis)', async () => {
    await go('/cars/lotus-72')
    const variants = count("SELECT COUNT(*) FROM chassis WHERE car_id = 'lotus-72'")
    atLeast(variants, 2, 'the car covers several chassis variants')
    const lotus = await tableRows()
    truthy(
      lotus.includes(
        count(
          `SELECT COUNT(*) FROM race_entries
          WHERE chassis_id IN (SELECT id FROM chassis WHERE car_id = 'lotus-72')`,
        ),
      ),
      'its entries are the variants added together',
    )

  })

  /*
   * IA-06. Four curated cars are one chassis under another id
   * (`mercedes-w11` is the chassis `mercedes-f1-w11`), so two addresses draw
   * one page. The chassis address names the car's as canonical - in the
   * static head, in the app's after the database opens, and in the citation -
   * and only the car's is in the sitemap. A variant of a design of several is
   * its own subject and keeps its own. The set is read out of f1.db, so it
   * holds as the curated register grows.
   */
  await section('/cars/<chassis> that is the whole of a curated car  (one car, one address)', async () => {
    const copies = db
      .prepare(
        `SELECT ch.id AS chassis, c.id AS car
           FROM cars c JOIN chassis ch ON ch.car_id = c.id
          WHERE NOT EXISTS (SELECT 1 FROM chassis y WHERE y.id = c.id)
            AND (SELECT COUNT(*) FROM chassis x WHERE x.car_id = c.id) = 1
          ORDER BY c.id`,
      )
      .all()
    atLeast(copies.length, 1, 'some curated car is a single chassis under another id')
    const canonicalOf = (html) => {
      const href = html.match(/<link rel="canonical" href="([^"]+)"/)?.[1]
      return href ? new URL(href).pathname : null
    }
    const sitemap = await fetch(`${BASE}/sitemap.xml`).then((r) => r.text())
    const wrong = []
    for (const { chassis, car } of copies) {
      const html = await (await fetch(`${BASE}/cars/${chassis}`)).text()
      if (canonicalOf(html) !== `/cars/${car}`) wrong.push(`/cars/${chassis}: static canonical ${canonicalOf(html)}`)
      if (!new RegExp(`<span class="url">[^<]*/cars/${car}</span>`).test(html)) {
        wrong.push(`/cars/${chassis}: the static citation does not name /cars/${car}`)
      }
      if (sitemap.includes(`/cars/${chassis}</loc>`)) wrong.push(`/cars/${chassis} is in the sitemap`)
      if (!sitemap.includes(`/cars/${car}</loc>`)) wrong.push(`/cars/${car} is not in the sitemap`)
      const own = await (await fetch(`${BASE}/cars/${car}`)).text()
      if (canonicalOf(own) !== `/cars/${car}`) wrong.push(`/cars/${car}: static canonical ${canonicalOf(own)}`)
    }
    is(wrong.join('; '), '', `all ${copies.length} name the car's page as canonical, and only it is in the sitemap`)

    const appCanonical = () => page.$eval('link[rel=canonical]', (node) => new URL(node.href).pathname)
    const appCited = () => page.$eval('#root .cite .url', (node) => new URL(node.textContent).pathname)
    const { chassis, car } = copies[0]
    await go(`/cars/${chassis}`)
    is(await appCanonical(), `/cars/${car}`, `the app keeps /cars/${chassis}'s canonical on /cars/${car}`)
    is(await appCited(), `/cars/${car}`, 'and cites that address')
    await go('/cars/lotus-72b', 'Lotus 72B')
    is(await appCanonical(), '/cars/lotus-72b', 'a variant of a design of several is its own canonical')
  })

  /*
   * IA-28, IA-29. Where a curated car is one chassis - under another id or
   * its own - both halves of every address it has print its figures by the
   * one precedence in queries/car.js - the chassis's
   * where it has one, the curated row's where it does not - so the static
   * page and the app agree field for field, and a figure the two rows give
   * differently is shown with both readings beside it.
   */
  await section('/cars/<car> that is one chassis  (one precedence, both halves)', async () => {
    const copies = db
      .prepare(
        `SELECT ch.id AS chassis, c.id AS car
           FROM cars c JOIN chassis ch ON ch.car_id = c.id
          WHERE (SELECT COUNT(*) FROM chassis x WHERE x.car_id = c.id) = 1
          ORDER BY c.id`,
      )
      .all()
    atLeast(copies.filter((c) => c.chassis !== c.car).length, 1, 'some curated car is a single chassis under another id')
    atLeast(copies.filter((c) => c.chassis === c.car).length, 1, 'and some is a single chassis under its own')
    const SPEC = ['Designers', 'Chassis', 'Suspension', 'Front suspension', 'Rear suspension', 'Brakes', 'Gearbox',
      'Gears', 'Tyres', 'Fuel', 'Engine', 'Configuration', 'Capacity', 'Aspiration', 'Power', 'Power note', 'Weight',
      'Wheelbase', 'Track, front', 'Track, rear']
    const flat = (value) => unescaped(value.replace(/<[^>]+>/g, '')).replace(/\s+/g, ' ').trim()
    const servedFields = (html) => {
      const body = html.split('<div id="prerendered">')[1] ?? ''
      const out = {}
      for (const [, dt, dd] of body.matchAll(/<dt>([\s\S]*?)<\/dt><dd>([\s\S]*?)<\/dd>/g)) {
        const label = flat(dt)
        if (SPEC.includes(label) && !(label in out)) out[label] = flat(dd)
      }
      return out
    }
    const readingsInApp = () =>
      page.$$eval('#root main .disagreement-pair', (nodes) =>
        nodes.map((p) => [...p.querySelectorAll('span')].filter((s) => !s.classList.contains('disagreement-vs')).map((s) => s.textContent).join('/')),
      )
    const pairs = (html) =>
      [...html.matchAll(/disagreement-pair num"><span>([^<]*)<\/span><span class="disagreement-vs">against<\/span><span>([^<]*)<\/span>/g)]
        .map((m) => `${unescaped(m[1])}/${unescaped(m[2])}`)
    const wrong = []
    for (const { chassis, car } of copies) {
      const want = db
        .prepare(
          `SELECT stored_value || '/' || derived_value AS pair FROM discrepancies
            WHERE status = 'open'
              AND ((tbl = 'cars' AND row_key = ?) OR (tbl = 'chassis' AND row_key = ?)) ORDER BY id`,
        )
        .all(car, chassis)
        .map((r) => r.pair)
      const own = await (await fetch(`${BASE}/cars/${car}`)).text()
      // A car that shares its id with its chassis has the one address.
      const copy = chassis === car ? null : await (await fetch(`${BASE}/cars/${chassis}`)).text()
      const served = servedFields(own)
      if (copy !== null && JSON.stringify(servedFields(copy)) !== JSON.stringify(served)) {
        wrong.push(`/cars/${chassis}: the static copy prints other figures than /cars/${car}`)
      }
      for (const [where, html] of copy === null ? [[car, own]] : [[car, own], [chassis, copy]]) {
        if (pairs(html).join(',') !== want.join(',')) wrong.push(`/cars/${where}: static readings ${pairs(html)}, recorded ${want}`)
      }
      await go(`/cars/${car}`)
      const app = await page.$$eval('#root main dl.fields', (lists) => {
        const out = {}
        for (const dl of lists) {
          for (const dt of dl.querySelectorAll(':scope > dt')) {
            const label = dt.textContent.trim()
            if (!(label in out)) out[label] = dt.nextElementSibling?.textContent.replace(/\s+/g, ' ').trim() ?? ''
          }
        }
        return out
      })
      for (const label of Object.keys(served)) {
        if (app[label] !== served[label]) wrong.push(`/cars/${car} ${label}: app \u201c${app[label]}\u201d, static \u201c${served[label]}\u201d`)
      }
      const appPairs = await readingsInApp()
      if (appPairs.join(',') !== want.join(',')) wrong.push(`/cars/${car}: app readings ${appPairs}, recorded ${want}`)
    }
    is(wrong.join('; '), '', `all ${copies.length} print the same figures in both halves, with every recorded reading beside them`)
    // DA-38: an open disagreement filed against any other chassis is on that
    // chassis's page in both halves, and on its design's where the design's
    // address covers the variants together. With no design behind it, the
    // chassis's own rows are all the page shows.
    const filed = db
      .prepare(
        `SELECT d.row_key AS id, ch.car_id AS design,
                EXISTS (SELECT 1 FROM chassis x WHERE x.id = ch.car_id) AS owned,
                d.stored_value || '/' || d.derived_value AS pair
           FROM discrepancies d JOIN chassis ch ON ch.id = d.row_key
          WHERE d.tbl = 'chassis' AND d.status = 'open' ORDER BY d.id`,
      )
      .all()
      .filter((r) => !copies.some((c) => c.chassis === r.id))
    atLeast(filed.length, 1, 'some chassis that is not a whole curated car has an open disagreement')
    const addresses = new Map()
    for (const { id, design, owned, pair } of filed) {
      for (const at of design && !owned ? [id, design] : [id]) {
        const entry = addresses.get(at) ?? { want: [], alone: !design }
        entry.want.push(pair)
        addresses.set(at, entry)
      }
    }
    const unshown = []
    for (const [at, { want, alone }] of addresses) {
      const served = pairs(await (await fetch(`${BASE}/cars/${at}`)).text())
      await go(`/cars/${at}`)
      for (const [half, shown] of [['static', served], ['app', await readingsInApp()]]) {
        const ok = alone ? shown.join(',') === want.join(',') : want.every((pair) => shown.includes(pair))
        if (!ok) unshown.push(`/cars/${at}: ${half} readings ${shown}, recorded ${want}`)
      }
    }
    is(unshown.join('; '), '', `and the ${addresses.size} pages of other chassis with one show it in both halves`)
  })

  await section('/cars/mclaren-mp4-4', async () => {
    await go('/cars/mclaren-mp4-4', 'McLaren MP4/4')
    const mp44 = await tableRows()
    truthy(
      mp44.includes(count("SELECT COUNT(*) FROM race_entries WHERE chassis_id = 'mclaren-mp4-4'")),
      'every entry the MP4/4 made',
    )
    // The stat, not just the table. Car.jsx enumerates the columns it selects,
    // and a figure derived from a column that query forgot renders as a
    // confident zero -- which is what happened when pole became its own flag.
    // The MP4/4 is the car for this: fifteen poles, every one linked.
    const mp44Poles = await page.$$eval('#root main dt', (dts) => {
      const dt = dts.find((d) => d.textContent.trim() === 'Poles')
      return dt?.nextElementSibling?.textContent?.trim() ?? null
    })
    is(
      Number(mp44Poles),
      count("SELECT COUNT(*) FROM race_entries WHERE chassis_id = 'mclaren-mp4-4' AND pole = 1"),
      'the poles stat is counted from the entries',
    )

    // A licence violation is the failure mode here, so this is asserted rather
    // than eyeballed. EVERY photograph on the page has to carry its credit, not
    // just one of them: an earlier version of this checked that SOME caption
    // mentioned the licence, which a page showing six images and crediting one
    // would have passed.
    const shown = await page.$$eval('figure.photo', (figures) =>
      figures.map((figure) => ({
        file: figure.querySelector('figcaption a')?.textContent?.trim() ?? '',
        caption: figure.querySelector('figcaption')?.textContent ?? '',
      })),
    )
    atLeast(shown.length, 1, 'the car page shows at least one photograph')

    const credited = db.prepare(
      `SELECT file_name, licence,
            COALESCE(NULLIF(TRIM(COALESCE(artist, '')), ''),
                     NULLIF(TRIM(COALESCE(credit, '')), '')) AS credit
       FROM article_images WHERE article = 'McLaren MP4/4'`,
    ).all()
    const byTitle = new Map(
      credited.map((row) => [fileTitle(row.file_name), row]),
    )
    const uncredited = shown.filter((figure) => {
      const row = byTitle.get(figure.file)
      if (!row) return false          // a photograph from elsewhere on the page
      return !figure.caption.includes(row.licence) || !figure.caption.includes(row.credit)
    })
    if (uncredited.length === 0) {
      pass(`all ${shown.length} photograph(s) carry their licence and their credit`)
    } else {
      for (const figure of uncredited) fail(`photograph shown without full credit: ${figure.file}`)
    }

  })

  // ------------------------------------------------------------- reference

  // 339 of the 1,153 chassis have nothing in any of the eighteen
  // specification fields, and the section drew eighteen em dashes: eighteen
  // claims that nobody had established a figure, where the truth is one claim
  // about the car (CD-37).
  await section('a car with no published specification', async () => {
    const bare = db
      .prepare(
        `SELECT ch.id FROM chassis ch LEFT JOIN cars c ON c.id = ch.car_id
          WHERE ch.chassis_type IS NULL AND ch.susp_front IS NULL AND ch.susp_rear IS NULL
            AND COALESCE(ch.brakes, c.brakes) IS NULL AND ch.gearbox IS NULL AND ch.gears IS NULL
            AND COALESCE(ch.tyres, c.tyres) IS NULL AND ch.fuel IS NULL
            AND COALESCE(ch.engine_name, c.engine_name) IS NULL
            AND COALESCE(ch.engine_config, c.engine_config) IS NULL
            AND COALESCE(ch.capacity_cc, c.capacity_cc) IS NULL
            AND COALESCE(ch.aspiration, c.aspiration) IS NULL
            AND ch.power_bhp IS NULL AND COALESCE(ch.power_note, c.power_note) IS NULL
            AND ch.weight_kg IS NULL AND ch.wheelbase_mm IS NULL
            AND ch.track_front_mm IS NULL AND ch.track_rear_mm IS NULL
          ORDER BY ch.id LIMIT 1`,
      )
      .get()
    if (!bare) {
      note('every chassis carries a specification — nothing to check')
    } else {
      await go(`/cars/${bare.id}`, null)
      const labels = await page.$$eval('#root main dt', (dts) => dts.map((dt) => dt.textContent.trim()))
      truthy(
        (await page.$eval('#root main', (node) => node.textContent)).includes(
          'No specification is published for this car',
        ),
        `the empty specification is one sentence — /cars/${bare.id}`,
      )
      truthy(!labels.includes('Wheelbase'), 'and not eighteen em dashes')
    }
    // And a car that has one still lists every field, blanks included.
    await go('/cars/mclaren-mp4-4', 'McLaren MP4/4')
    truthy(
      (await page.$$eval('#root main dt', (dts) => dts.map((dt) => dt.textContent.trim()))).includes('Wheelbase'),
      'a specified car keeps its fields',
    )

  })

  await section('/records', async () => {
    await go('/records', 'Records')
    const headlines = db.prepare('SELECT * FROM records WHERE headline = 1 ORDER BY id').all()
    atLeast(await page.$$eval('#root main .figure svg', (n) => n.length), 4, 'the leaderboards drew')

    // VD-68: the headline records are cards, not a table - the name, the
    // value, the holder and the derivation folded under its heading - the
    // same cards in both halves, and the leaderboards follow them before the
    // families do.
    {
      const read = (root) =>
        [...root.querySelectorAll('ul.record-cards > li.record-card')].map((li) => {
          const t = (sel) => li.querySelector(sel)?.textContent.replace(/\s+/g, ' ').trim() ?? ''
          const bars = li.querySelector('.record-card-bars')
          return [
            t('h3.record-card-name'),
            li.querySelector('h3.record-card-name a')?.getAttribute('href') ?? '',
            t('.record-card-value > b'),
            t('.record-card-value > span'),
            t('.record-card-holder'),
            li.querySelector('.record-card-holder a')?.getAttribute('href') ?? '',
            t('details.record-card-how > p'),
            li.querySelector('details.record-card-how')?.open ? 'open' : 'closed',
            [...li.querySelectorAll('.record-card-extra')].map((p) => p.textContent.replace(/\s+/g, ' ').trim()).join(' / '),
            // VD-111: the comparator, bar by bar - its name, which bars are
            // the holder's, each name, figure and share - and the margin.
            bars?.getAttribute('role') ?? '',
            bars?.getAttribute('aria-label') ?? '',
            [...li.querySelectorAll('.record-card-bar')]
              .map((bar) => `${bar.previousElementSibling?.textContent.trim()}=${bar.textContent.trim()}@${bar.querySelector('i')?.style.getPropertyValue('--share').trim()}${bar.classList.contains('is-holder') ? '*' : ''}`)
              .join(' / '),
            t('.record-card-margin'),
          ].join(' | ')
        })
      const app = await page.$eval('#root main', read)
      is(app.length, headlines.length, 'the page leads with the headline records, a card each')
      // VD-111: the value's leading number set apart, and the rest of the
      // value beside it, after the unit where the number is value_num.
      const opened = (r) => {
        const figure = r.value.match(/^(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?=$|[\s,])/)?.[0] ?? ''
        const rest = r.value.slice(figure.length).replace(/^,?\s*/, '')
        const counts = Number(figure.replace(/,/g, '')) === r.value_num
        return { figure, qualifier: counts ? `${r.unit}${rest ? (r.value.slice(figure.length).startsWith(',') ? ', ' : ' ') + rest : ''}` : rest }
      }
      truthy(
        headlines.every((r, i) => {
          const { figure, qualifier } = opened(r)
          return figure && app[i]?.startsWith(`${r.record} | /records/${r.key} | ${figure} | ${qualifier} | ${r.holder} |`) && app[i].includes(`| ${asShown(r.detail)} | closed |`)
        }),
        'each card names its record and links its page, then its number and the rest of the value, the holder and the derivation, folded',
      )
      // The comparator on the wins card against the race records themselves:
      // the holder and the next two drivers by wins, a tie at the third kept,
      // the holder's bar marked, and the margin the gap to the second.
      {
        const winners = db
          .prepare('SELECT d.full_name, COUNT(*) AS wins FROM race_entries e JOIN drivers d ON d.id = e.driver_id WHERE e.finish_position = 1 GROUP BY e.driver_id ORDER BY wins DESC, d.full_name')
          .all()
        const third = winners[2].wins
        const expected = winners.filter((w, i) => i < 3 || w.wins === third)
        const card = app[headlines.findIndex((r) => r.key === 'most-wins')] ?? ''
        const fields = card.split(' | ')
        const bars = fields.at(-2).split(' / ')
        is(
          bars.map((b) => b.replace(/@[\d.]+/, '')).join(' / '),
          expected.map((w, i) => `${w.full_name}=${w.wins}${i === 0 ? '*' : ''}`).join(' / '),
          'the wins card draws the holder and the next two by wins, the holder marked',
        )
        is(bars[0].match(/@([\d.]+)/)?.[1], '1', 'and the holder’s bar is the longest')
        const level = winners.filter((w) => w.wins === winners[1].wins).map((w) => w.full_name)
        const names = level.length < 2 ? level[0] : `${level.slice(0, -1).join(', ')} and ${level.at(-1)}`
        is(fields.at(-1), `${winners[0].wins - winners[1].wins} clear of ${names}`, 'and says how far clear of the next the holder is')
        is(fields.at(-4), 'img', 'and the bars are one image to a screen reader')
      }
      const html = await (await fetch(`${BASE}/records`)).text()
      // The same reader over the served markup, parsed in the page: an
      // expression evaluated by the driver, so the site's CSP has no say.
      const served = await page.evaluate(
        `(${read.toString()})(new DOMParser().parseFromString(${JSON.stringify(html)}, 'text/html').getElementById('prerendered'))`,
      )
      is(served.join(' || '), app.join(' || '), 'and the static page draws the same cards')

      // The leaderboards in the static half: each table named for its figure,
      // as the app's is, and holding the rows the app's chart draws - a tie at
      // the fifteenth row kept whole, never cut through.
      const figures = (root) =>
        [...root.querySelectorAll('figure.figure')].slice(0, 3).map((f) => ({
          caption: f.querySelector('table caption')?.textContent.trim() ?? '',
          names: [...f.querySelectorAll('table tbody tr')].map((tr) => tr.children[0].textContent.replace(/\s+/g, ' ').trim()),
        }))
      const appFigures = await page.$eval('#root main', figures)
      const staticFigures = await page.evaluate(
        `(${figures.toString()})(new DOMParser().parseFromString(${JSON.stringify(html)}, 'text/html').getElementById('prerendered'))`,
      )
      is(staticFigures.map((f) => f.caption).join(' | '), appFigures.map((f) => f.caption).join(' | '), 'the static leaderboards are named as the app names them')
      const drawn = [
        [DRIVER_WINS, 'wins'],
        [DRIVER_POLES, 'poles'],
        [CONSTRUCTOR_WINS, 'wins'],
      ].map(([sql, key]) => leadersDrawn(db.prepare(sql).all(), key).length)
      truthy(
        staticFigures.length === 3 &&
          staticFigures.every((f, i) => f.names.length === drawn[i] && f.names.join('|') === appFigures[i].names.slice(0, drawn[i]).join('|')),
        `and each holds the app's leading rows, a tie at the cut kept whole — ${staticFigures.map((f) => f.names.length).join(', ')} of ${drawn.join(', ')}`,
      )
      const order = await page.$$eval('#root main h2', (nodes) => nodes.map((h) => h.textContent.replace(/\s+/g, ' ').trim()))
      const at = (prefix) => order.findIndex((h) => h.startsWith(prefix))
      truthy(
        at(HEADLINE) === 0 && at(LEADERBOARDS) === 1 && at(CONSTRUCTORS_HEADING) === 2 && at(recordFamilies(db.prepare(RECORDS_SQL).all())[0].family) === 3,
        `the cards, then the leaderboards, then the families — ${order.slice(0, 4).join(' / ')}`,
      )
      const staticOrder = [
        [HEADLINE, 'headline'],
        [LEADERBOARDS, 'leaderboards'],
        [CONSTRUCTORS_HEADING, 'constructors'],
      ].map(([h, id]) => html.indexOf(`<h2 id="${id}">${h}`))
      const firstFamily = html.indexOf(`<h2 id="${recordFamilies(db.prepare(RECORDS_SQL).all())[0].anchor}">`)
      truthy(
        staticOrder.every((n, i) => n > 0 && (i === 0 || n > staticOrder[i - 1])) && firstFamily > staticOrder[2],
        'and the static page puts them in the same order',
      )
    }

    // WK-08: every other record once, under its family, in a section of its
    // own that the line under the headline table links, in both halves.
    {
      const families = recordFamilies(db.prepare(RECORDS_SQL).all())
      const html = await (await fetch(`${BASE}/records`)).text()
      // Every section has an id now, for the On this page strip (IA-30);
      // these are the families'.
      const anchors = new Set(families.map((f) => f.anchor))
      const app = (
        await page.$$eval('#root main section[id]', (nodes) =>
          nodes.map((n) => ({ id: n.id, rows: Number(n.querySelector('.table-wrap')?.dataset.rows) })),
        )
      ).filter((s) => anchors.has(s.id))
      const links = await page.$$eval('#root main nav[aria-label="Records by family"] a', (as) => as.map((a) => a.getAttribute('href')))
      is(app.map((s) => s.id).join(', '), families.map((f) => f.anchor).join(', '), 'a section per family, in order, at its own address')
      is(app.map((s) => s.rows).join(', '), families.map((f) => f.rows.length).join(', '), 'each holds its family’s records below the headline')
      is(links.join(', '), families.map((f) => `#${f.anchor}`).join(', '), 'and the line under the headline table links each one')
      is(
        count('SELECT COUNT(*) FROM records WHERE headline = 1') + families.reduce((n, f) => n + f.rows.length, 0),
        count('SELECT COUNT(*) FROM records'),
        'every record is shown exactly once',
      )
      truthy(
        families.every((f) => html.includes(`<h2 id="${f.anchor}">`) && html.includes(`href="#${f.anchor}"`)),
        'the static page carries the same sections and the same links',
      )
      truthy(html.includes(`<h2 id="headline">${HEADLINE} <span class="count">`), 'and leads with the same headline table')

      // The handover puts back the static page's offset, so the families have
      // to stand where they stand on the static page. They came after the
      // leaderboards in the app, and /records#<family> arriving cold was put
      // down 7,000 px away, in the decade chart (WK-08 review). A fresh page,
      // so the database is fetched again and the fragment is resolved on the
      // static page first; the init script records how far down it was.
      const family = families[1] ?? families[0]
      // At three widths, and with the app's body arriving after the swap
      // (CR-72). On a slow connection the handover can take the app while a
      // page is still a skeleton a tenth of its height: scrollTo clamps, and
      // the browser's scroll anchoring then carried the view to the page's
      // foot as the page grew - which the handover read as the reader
      // scrolling and gave up. It was reported at 400 and 900, never at 1280, and
      // a fast local run never leaves a skeleton to swap over, so this
      // holds the sections back for 700 ms after the static page goes, the
      // same shape without waiting on the network.
      // 1280 runs twice: as a fast load leaves it, then under the hold.
      for (const [width, height, held] of [[1280, 900, false], [1280, 900, true], [900, 900, true], [400, 800, true]]) {
        const cold = await browser.newPage({ viewport: { width, height } })
        await cold.addInitScript((held) => {
          window.__staticY = 0
          const id = setInterval(() => {
            if (document.getElementById('prerendered')) window.__staticY = Math.max(window.__staticY, window.scrollY)
            else if (document.readyState !== 'loading') clearInterval(id)
          }, 16)
          if (!held) return
          document.addEventListener('DOMContentLoaded', () => {
            const watch = new MutationObserver(() => {
              if (document.getElementById('prerendered') || !document.querySelector('#root main h1')) return
              watch.disconnect()
              const hold = document.createElement('style')
              hold.textContent = '#root main section, #root main figure, #root main table { display: none !important }'
              document.head.append(hold)
              setTimeout(() => hold.remove(), 700)
            })
            watch.observe(document, { childList: true, subtree: true })
          })
        }, held)
        await cold.bringToFront()
        await cold.goto(`${BASE}/records#${family.anchor}`, { waitUntil: 'domcontentloaded' })
        await cold.waitForSelector('#root main h1', { timeout: 60000 })
        await cold.waitForFunction(() => !document.getElementById('prerendered'), null, { timeout: 60000 })
        await cold.waitForTimeout(1500)
        atLeast(await cold.evaluate(() => window.__staticY), 500, `the static page opened at #${family.anchor}, down the page, at ${width} px${held ? ', body held back' : ''}`)
        const top = await cold.evaluate((id) => document.getElementById(id)?.getBoundingClientRect().top ?? null, family.anchor)
        truthy(
          top !== null && top > -450 && top < height,
          `and after the handover the app's #${family.anchor} is still on screen at ${width} px${held ? ', body held back' : ''} (its top at ${Math.round(top)} px)`,
        )
        await cold.close()
      }
    }

    // PD-27: every record's name is its own page, and every champion and
    // decade leader a driver's, by the id the two views now carry.
    const recordLinks = await page.$$eval(
      '#root main table tbody th a[href^="/records/"], #root main .record-card-name a[href^="/records/"]',
      (n) => n.length,
    )
    is(recordLinks, count('SELECT COUNT(*) FROM records'), 'every record links its own page')
    const championLinks = await page.$$eval('#root main h2', (nodes) =>
      [...(nodes.find((h) => /^Champions\b/.test(h.textContent.trim()))?.closest('section')?.querySelectorAll('tbody a[href^="/drivers/"]') ?? [])].length,
    )
    is(championLinks, count('SELECT COUNT(*) FROM v_title_count'), 'every champion links the driver')

    // CR-100: a decade's figure draws its first twelve and everyone level
    // with the twelfth, level drivers by name. Every decade, against the race
    // entries themselves ranked in SQL rather than the page's own cut.
    {
      const ranked = db
        .prepare(
          `SELECT decade, full_name, wins FROM (
             SELECT (r.year / 10) * 10 AS decade, d.full_name, COUNT(*) AS wins,
                    RANK() OVER (PARTITION BY (r.year / 10) * 10 ORDER BY COUNT(*) DESC) AS place
               FROM race_entries e JOIN races r ON r.id = e.race_id JOIN drivers d ON d.id = e.driver_id
              WHERE e.finish_position = 1
              GROUP BY (r.year / 10) * 10, d.id)
            WHERE place <= 12
            ORDER BY decade, wins DESC, full_name`,
        )
        .all()
      const wrong = []
      const all = [...new Set(ranked.map((r) => r.decade))]
      for (const decade of all) {
        await page.locator('#decades').getByRole('button', { name: `${decade}s`, exact: true }).click()
        await page.waitForFunction((d) => document.querySelector('#decades h3')?.textContent.includes(`${d}s`), decade)
        const rows = await page.$$eval('#decades figure.figure tbody tr', (trs) =>
          trs.map((tr) => [...tr.children].map((c) => c.textContent.replace(/\s+/g, ' ').trim()).join(' ')),
        )
        const expected = ranked.filter((r) => r.decade === decade).map((r) => `${r.full_name} ${r.wins}`)
        if (rows.join(' | ') !== expected.join(' | ')) wrong.push(`${decade}s: “${rows.join(' | ')}”, expected “${expected.join(' | ')}”`)
      }
      atLeast(all.length, 8, 'the decade figure is read for every decade')
      is(wrong.join('; '), '', 'and each holds its first twelve and everyone level with the twelfth, level drivers by name')
    }

    // AX-28: the three leaderboard tables in one section were all named for
    // it; a screen reader's table list has to be able to tell them apart.
    const captions = await page.$$eval('#root main table caption', (nodes) => nodes.map((n) => n.textContent.trim()))
    is(new Set(captions).size, captions.length, `all ${captions.length} tables on /records carry a caption of their own`)

  })

  // PD-27: a record at an address of its own, by its key. Three holders the
  // page has to draw differently: one driver, a record shared by two or more
  // (no holder_id, so no link), and a race, linked by year and round.
  await section('/records/:key  (one record)', async () => {
    const pick = (where) => db.prepare(`SELECT * FROM records WHERE ${where} ORDER BY key LIMIT 1`).get()
    const cases = [
      [pick("holder_table = 'drivers' AND holder_id IS NOT NULL"), 'a driver'],
      [pick('holder_id IS NULL'), 'a shared record'],
      [pick("holder_table = 'races' AND holder_id IS NOT NULL"), 'a race'],
      // Its derivation opens on drivers.born, near enough the front to have
      // reached the description when that quoted it (CR-53).
      [pick("key = 'oldest-winner'"), 'a driver, for an age'],
      // PD-61: a list that ranks nobody, and one whose places are pairs.
      [pick("key = 'won-on-debut-driver'"), 'the drivers it counts'],
      [pick("key = 'most-races-as-team-mates'"), 'a pair'],
    ]
    for (const [rec, what] of cases) {
      if (!rec) {
        pass(`no record is held by ${what}`)
        continue
      }
      await go(`/records/${rec.key}`, rec.record)
      // VD-112: the page opens on the value, its number large and the rest
      // of it beside it with the holder, then the provenance fields.
      const app = await page.$eval('#root main', (main) =>
        [...main.querySelectorAll('.record-lead > b, .record-lead-words p, dl.fields dd')].map((el) => el.textContent.replace(/\s+/g, ' ').trim()),
      )
      const figure = rec.value.match(/^(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?=$|[\s,])/)?.[0]
      const rest = figure ? rec.value.slice(figure.length).replace(/^,?\s*/, '') : ''
      const words = app.slice(1, app.indexOf(`Held by ${rec.holder}`) + 1)
      truthy(
        (figure ? app[0] === figure && (rest ? words[0].endsWith(rest) : words.length === 1 || words[0] === rec.unit) : app[0] === rec.value) &&
          words.at(-1) === `Held by ${rec.holder}` &&
          app.includes(rec.key),
        `/records/${rec.key} (${what}): the value's number leads, the rest of it and the holder beside it, and the key is in the fields (${app.slice(0, 3).join(' | ')})`,
      )
      const holderHref = await page.$$eval('#root main .record-lead a', (nodes) => nodes.map((a) => a.getAttribute('href')))
      if (rec.holder_id === null) is(holderHref.length, 0, 'and a shared holder is text, not a link')
      else if (rec.holder_table === 'races') {
        const race = db.prepare('SELECT year, round FROM races WHERE id = ?').get(Number(rec.holder_id))
        is(holderHref[0], `/races/${race.year}/${race.round}`, 'and the holder links the race')
      } else is(holderHref[0], `/${rec.holder_table}/${rec.holder_id}`, 'and the holder links its page')

      // The static page carries the same figures in the same order.
      const html = (await (await fetch(`${BASE}/records/${rec.key}`)).text()).split('<article class="page">')[1] ?? ''
      is(staticLead(html).join(' | '), app.join(' | '), 'and the static page states the same figures, in order')

      // PD-61: the ranked list behind it, as record_rankings holds it.
      const places = db.prepare('SELECT * FROM record_rankings WHERE record_key = ? ORDER BY place').all(rec.key)
      const drawn = await page.$$eval('#root main #ranking', ([el]) => {
        const table = el.closest('section').querySelector('table')
        return [...table.tBodies[0].rows].map((tr) => ({
          leader: tr.classList.contains('is-leader'),
          text: [...tr.cells].map((c) => c.textContent.replace(/\s+/g, ' ').trim()),
          href: tr.querySelector('th a')?.getAttribute('href') ?? null,
        }))
      })
      is(
        drawn.map((r) => r.text.join(' ')).join(' | '),
        places
          .map((p) => [p.position, p.holder, p.value, ...(places.some((q) => q.note !== null) ? [p.note ?? '—'] : [])].filter((v) => v !== null).join(' '))
          .join(' | '),
        `and its list gives its ${places.length} places in order`,
      )
      truthy(
        drawn.every((r, i) => r.leader === (places[i].position === 1)) && drawn.every((r, i) => Boolean(r.href) === (places[i].holder_id !== null)),
        'with those level with the record marked, and every holder with a page linked',
      )

      // CR-53: the derivation is schema prose, and the page says so over it,
      // in both halves; a search result's description carries none of it.
      const over = await page.$eval('#root main #how-it-is-derived', (el) =>
        el.closest('section').textContent.replace(/\s+/g, ' '),
      )
      truthy(over.startsWith(`How it is derived${DERIVATION_NOTE}`), `the derivation opens by saying whose terms it is in (${over.slice(0, 80)})`)
      const servedDerivation = servedText(html.slice(html.indexOf('id="how-it-is-derived"')).replace(/^[^>]*>/, ''))
      truthy(servedDerivation.replace(/^How it is derived\s*/, '').startsWith(DERIVATION_NOTE), 'and so does the static page')
      const described = (await (await fetch(`${BASE}/records/${rec.key}`)).text()).match(/<meta name="description" content="([^"]*)"/)?.[1] ?? ''
      truthy(
        described.length > 0 && !/\b[a-z]+_[a-z_]+\b|\b[a-z]+\.[a-z_]+\b/.test(described),
        `and its description names no table or column (${described})`,
      )
    }

    // PD-61: every record's page carries its list, not the few opened above:
    // each served page's table has a row for each place, its holder in it.
    const short = []
    const keys = db.prepare('SELECT key FROM records ORDER BY id').all()
    for (const { key } of keys) {
      const html = await (await fetch(`${BASE}/records/${key}`)).text()
      const list = html.split('id="ranking"')[1]?.split('id="how-it-is-derived"')[0] ?? ''
      const served = [...list.matchAll(/<th scope="row"[^>]*>([\s\S]*?)<\/th>/g)].map((m) => servedText(m[1]))
      const held = db.prepare('SELECT holder FROM record_rankings WHERE record_key = ? ORDER BY place').all(key)
      if (!held.length || served.join('|') !== held.map((p) => p.holder).join('|')) short.push(`${key} (${served.length} of ${held.length})`)
    }
    atLeast(keys.length, 100, 'the ranked list is read on every record page')
    is(short.join(', '), '', 'and each lists the holders record_rankings holds, in order')

    // VD-112: a record that is a run of races draws the run's races and the
    // longest runs, counted in the page. Held here against the record the
    // build derived - its value names the run's two ends - and against the
    // race records, which say the holder won each race in the strip.
    const streak = db.prepare("SELECT * FROM records WHERE key = 'most-consecutive-wins'").get()
    if (!streak || streak.holder_id === null) pass('no single holder of the most consecutive wins to draw a run for')
    else {
      await go(`/records/${streak.key}`, streak.record)
      const lead = await page.$$eval('#root main .record-lead > b, #root main .record-lead-words p', (els) =>
        els.map((el) => el.textContent.replace(/\s+/g, ' ').trim()),
      )
      truthy(
        lead.length === 2 && lead[0] === String(streak.value_num) && lead[1].startsWith(`${streak.holder} won `) && / in a row\b/.test(lead[1]),
        `/records/${streak.key}: the figure and the run's sentence lead (${lead.join(' | ')})`,
      )
      is(
        await page.$eval('#root main .record-lead-words a', (a) => a.getAttribute('href')),
        `/drivers/${streak.holder_id}`,
        'and the sentence links its holder',
      )
      const strip = await page.$$eval('#root main ol.record-races a', (nodes) => nodes.map((a) => a.getAttribute('href')))
      is(strip.length, streak.value_num, 'the strip draws one race for each in the run')
      const races = strip.map((href) => {
        const [, year, round] = href.match(/^\/races\/(\d+)\/(\d+)$/) ?? []
        return db.prepare('SELECT id, year, name_used FROM races WHERE year = ? AND round = ?').get(Number(year), Number(round))
      })
      truthy(races.every(Boolean), 'and each links a race the database holds')
      truthy(
        races.every((r) => db.prepare('SELECT 1 FROM race_entries WHERE race_id = ? AND driver_id = ? AND finish_position = 1').get(r.id, streak.holder_id)),
        `and the race records have ${streak.holder} winning every one of them`,
      )
      is(
        `${races[0].year} ${races[0].name_used} to ${races.at(-1).year} ${races.at(-1).name_used}`,
        streak.value.replace(/^[^,]*, /, ''),
        'and its first and last are the ends the record names',
      )
      const runs = await page.$$eval('#root main ol.record-runs li', (rows) =>
        rows.map((li) => ({
          holder: li.classList.contains('is-holder'),
          text: li.textContent.replace(/\s+/g, ' ').trim(),
          length: Number(li.querySelector('.record-run-bar').childNodes[1]?.textContent),
        })),
      )
      const lengths = runs.map((r) => r.length)
      truthy(runs.length >= 5 && runs[0].holder && runs[0].text.startsWith(streak.holder), `the longest runs: at least five, the record's first and marked (${runs.length})`)
      truthy(lengths.every((n, i) => n > 0 && (i === 0 || n <= lengths[i - 1])), `and longest first (${lengths.join(', ')})`)
      is(lengths[0], streak.value_num, "and the first is the record's figure")
      truthy(runs.every((r, i) => r.holder === (lengths[i] === streak.value_num)), 'and only a run as long as the record is marked')
      const html = (await (await fetch(`${BASE}/records/${streak.key}`)).text()).split('<article class="page">')[1] ?? ''
      const served = html.split('</article>')[0]
      is(
        [...served.matchAll(/<ol class="outline-strip record-races"[\s\S]*?<\/ol>/g)].flatMap((m) => [...m[0].matchAll(/href="([^"]+)"/g)].map((h) => h[1])).join(' '),
        strip.join(' '),
        'the static page draws the same races, in order',
      )
      const servedRuns = [...(served.match(/<ol class="record-runs">([\s\S]*?)<\/ol>/)?.[1] ?? '').matchAll(/<li( class="is-holder")?>([\s\S]*?)<\/li>/g)].map((m) => ({
        holder: Boolean(m[1]),
        text: servedText(m[2]),
      }))
      is(JSON.stringify(servedRuns), JSON.stringify(runs.map(({ holder, text }) => ({ holder, text }))), 'and the same longest runs')
      is(staticLead(html).slice(0, 2).join(' | '), lead.join(' | '), 'and the same lead')
      // The rule the runs are counted under is stated under them, in both
      // halves, and links the derivation (PR #1367 review).
      const note = await page.$eval('#root main .record-runs-note', (p) => p.textContent.replace(/\s+/g, ' ').trim())
      truthy(/ends at the first race the driver did not win/.test(note), `the runs' rule is stated under them (${note})`)
      const servedNote = served.match(/<p class="faint record-runs-note">([\s\S]*?)<\/p>/)?.[1] ?? ''
      is(servedText(servedNote), note, 'and the static page states it the same')
    }

    await go('/records/no-such-record', 'No such record')
    pass('an unknown key is a page that says so')
  })

  // The front door. The version and build date it states are read from the
  // same meta table the file carries, so the page and the database cannot
  // disagree about which edition this is.
  await section('/data  (the front door)', async () => {
    await go('/data', 'Data')
    const edition = one(`SELECT value FROM meta WHERE key = 'version'`)
    const dataText = await page.$eval('#root main', (n) => n.textContent)
    truthy(dataText.includes(`v${edition}`), `the data page states the database version — v${edition}`)
    // In the house format, as an en-GB reader is shown it (CD-57).
    truthy(dataText.includes(houseDate(one(`SELECT value FROM meta WHERE key = 'built'`))), 'and the build date')
    atLeast(await page.$$eval('#root main a[href$="/f1.db.gz"]', (n) => n.length), 1, 'it links the database')
    // D-47: the file as built is the repository's, since the host will not
    // serve it; the link says where it is rather than 404ing.
    atLeast(
      await page.$$eval('#root main a[href$="/raw/main/f1.db"]', (n) => n.length),
      1,
      'and the uncompressed file, from the repository',
    )
    atLeast(
      await page.$$eval('#root main a[href$="/f1-geometry.db"]', (n) => n.length),
      1,
      'and the geometry file beside it',
    )
    atLeast(await page.$$eval('#root main a[href$="/f1-parquet.zip"]', (n) => n.length), 1, 'and the Parquet bundle')

    // SD-01: the documents that explain the file, linked from the page that
    // offers the file and actually served. A link is not the claim - the
    // claim is that whoever took the data can read its terms from where they
    // took it - so each is fetched and its FIRST LINE compared with the file
    // at the repository root. A status alone would pass on the SPA fallback,
    // which answers any unknown path with index.html and a 200. The list is
    // site.js's, so the app, the static page and this test cannot disagree
    // about which ones.
    const headers = readFileSync(join(here, '..', 'dist', '_headers'), 'utf8')
    for (const [file] of DOCUMENTS) {
      atLeast(
        await page.$$eval(`#root main a[href$="/${file}"]`, (n) => n.length),
        1,
        `the data page links ${file}`,
      )
      const served = await fetch(`${BASE}/${file}`)
      is(served.status, 200, `and ${file} is served`)
      const first = (line) => line.split('\n')[0].trim()
      is(
        first(await served.text()),
        first(readFileSync(join(here, '..', '..', file), 'utf8')),
        `and what is served is the file at the repository root, not the app shell`,
      )
      // vite preview does not read _headers - Cloudflare does - so the rule
      // is checked where it is written. Without it LICENSE-DATA has no
      // extension to guess from and lands in a downloads folder unread.
      truthy(
        new RegExp(`^/${file}\\n  Content-Type: text/`, 'm').test(headers),
        `and _headers serves ${file} as text rather than as a download`,
      )
    }
    // SD-04: the inbound channel, on every page rather than on this one.
    const reportHref = await page.$$eval('#root footer.sitefoot a[href*="/issues/new"]', (n) => n.length)
    atLeast(reportHref, 1, 'the footer offers a way to report something wrong')
    const staticData = await (await fetch(`${BASE}/data`)).text()
    truthy(staticData.includes('/issues/new'), 'and the prerendered page carries the same one')

    // The masthead stays at eight, and the slot that read Reference reads Data.
    const masthead = await page.$$eval('#root header.masthead nav a', (nodes) => nodes.map((n) => n.textContent.trim()))
    is(masthead.length, 8, 'the masthead has eight items')
    truthy(
      masthead.includes('Data') && !masthead.includes('Reference'),
      'and "Data" is one of them, where "Reference" was',
    )

  })

  /*
   * IA-31 (#981): every page's footer was some 230 words, most of them an
   * essay on privacy and em dashes, the same under every table. It is four short lines now, the same in both renderers -
   * CD-31 found the two drifting once - and what it cut stands whole on /data,
   * one link away. Read off a register and a deep page, not only off /data.
   */
  await section('/data  (the footer: four short lines in both renderers, and the account it links to)', async () => {
    // Its paragraphs, not the version list beside them. Passed to the page as
    // a function of its own, so it takes nothing from this scope.
    const lines = (n) => [...n.querySelectorAll('.sitefoot-inner > div > p')].map((p) => p.textContent.replace(/\s+/g, ' ').trim())
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1280, height: 900 } })
    const plain = await noJs.newPage()
    try {
      for (const [route, heading] of [['/drivers/senna', 'Senna'], ['/data', 'Data']]) {
        await go(route, heading)
        const app = await page.$eval('#root footer.sitefoot', lines)
        await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
        const html = await plain.$eval('footer.sitefoot', lines)
        is(JSON.stringify(html), JSON.stringify(app), `${route}: the static footer says what the app's does, line for line`)
        is(app.length, 4, `${route}: the footer is four lines, beside the version list`)
        const words = app.join(' ').split(' ').length
        // Some 110 at IA-31, half of it the credits every page has to carry;
        // the four lines and the essay together were about 230. The budget
        // leaves room for a word, not for a paragraph.
        truthy(words <= 120, `${route}: and short ones — ${words} words, of a budget of 120`)
        truthy(!app.join(' ').includes(IN_THIS_TAB.slice(0, 60)), `${route}: and the account of what leaves is not in it`)
        for (const [half, where, root] of [['app', page, '#root footer.sitefoot'], ['static', plain, 'footer.sitefoot']]) {
          const hrefs = await where.$$eval(`${root} a`, (as) => as.map((a) => a.getAttribute('href')))
          truthy(hrefs.includes(`/data#${IN_THIS_TAB_ANCHOR}`), `${route}, ${half}: it links the account of what leaves`)
          truthy(hrefs.includes('/data/sources'), `${route}, ${half}: and the full credits`)
        }
      }

      // What the footer cut is on /data, whole, in both renderers, and the
      // address names the same heading in each: the app's id is on the
      // section, the static page's on its h2.
      for (const [half, where, main] of [['app', page, '#root main'], ['static', plain, 'main']]) {
        const named = await where
          .$eval(`${main} #${IN_THIS_TAB_ANCHOR}`, (n) => (n.matches('h2') ? n : n.querySelector('h2'))?.textContent.trim())
          .catch(() => null)
        is(named, IN_THIS_TAB_HEADING, `/data, ${half}: #${IN_THIS_TAB_ANCHOR} names the account's heading`)
        const account = await where
          .$eval(`${main} #${IN_THIS_TAB_ANCHOR}`, (n) => n.closest('section').textContent.replace(/\s+/g, ' '))
          .catch(() => '')
        truthy(account.includes(IN_THIS_TAB), `/data, ${half}: the account of what leaves this tab is there, word for word`)
        const body = await where.$eval(main, (n) => n.textContent.replace(/\s+/g, ' '))
        truthy(body.includes(COUNTED_TOTALS), `/data, ${half}: and the rule for an em dash and the counted totals`)
      }

      // The link lands on the account, not on the top of /data: the app has
      // to find a section its page has not drawn when the route changes.
      await go('/drivers/senna', 'Senna')
      await page.click(`#root footer.sitefoot a[href="/data#${IN_THIS_TAB_ANCHOR}"]`)
      const landed = await page
        .waitForFunction(
          (id) => {
            const box = document.getElementById(id)?.getBoundingClientRect()
            // On screen, and the page moved to put it there: /data is long
            // enough that its last section starts below the first screen.
            return box && box.top >= -2 && box.top < window.innerHeight && window.scrollY > 0
          },
          IN_THIS_TAB_ANCHOR,
          { timeout: 5000 },
        )
        .then(() => true)
        .catch(() => false)
      truthy(landed, "the footer's link scrolls the app to the account, not to the top of /data")

      // And on /data itself, where the route does not change: from the top,
      // the link still goes to the section. Clicked in the page, so the
      // browser does not scroll to the footer first and land near it anyway.
      await page.evaluate(() => window.scrollTo(0, 0))
      await page.$eval(`#root footer.sitefoot a[href="/data#${IN_THIS_TAB_ANCHOR}"]`, (a) => a.click())
      const there = await page
        .waitForFunction(
          (id) => {
            const box = document.getElementById(id)?.getBoundingClientRect()
            return box && box.top >= -2 && box.top < window.innerHeight && window.scrollY > 0
          },
          IN_THIS_TAB_ANCHOR,
          { timeout: 5000 },
        )
        .then(() => true)
        .catch(() => false)
      truthy(there, "and on /data itself, where the route does not change, the link still goes to the account")

      // A cold arrival at the address: the static page puts the heading at
      // the top, and the handover has to keep it there, though the app's
      // /data above it is taller than the static page's. Narrow, where the
      // difference is largest.
      const cold = await page.context().newPage()
      try {
        await cold.setViewportSize({ width: 375, height: 700 })
        await cold.goto(`${BASE}/data#${IN_THIS_TAB_ANCHOR}`, { waitUntil: 'load' })
        await cold.waitForFunction(() => !document.getElementById('prerendered') && document.querySelector('#root main h1'), null, {
          timeout: 30000,
        })
        const kept = await cold
          .waitForFunction(
            (id) => {
              const node = document.getElementById(id)
              const top = (node?.matches('h2') ? node : node?.querySelector('h2'))?.getBoundingClientRect().top
              return top !== undefined && top >= -2 && top < window.innerHeight / 3
            },
            IN_THIS_TAB_ANCHOR,
            { timeout: 5000 },
          )
          .then(() => true)
          .catch(() => false)
        truthy(kept, `a cold arrival at /data#${IN_THIS_TAB_ANCHOR} keeps the account's heading on screen through the handover`)
      } finally {
        await cold.close()
      }
    } finally {
      await noJs.close()
    }
  })

  /*
   * DA-25 (#537): the identifier policy DA-04 put in `meta` is on /data, read
   * from the file, in both renderers. CD-42 (#534): the console's "Why this
   * is so" names the paragraph on the four empty tables, and both renderers
   * carry the anchor on it, so the link lands there rather than at the top.
   */
  await section('/data  (which ids may be kept, and /data/sql\'s link to why four tables are empty)', async () => {
    const meta = (key) => one('SELECT value FROM meta WHERE key = ?', key)
    const stable = meta('id_stability_stable').split(',').map((t) => t.trim())
    const keys = meta('id_stability_keys').split(';').map((k) => k.trim())
    atLeast(stable.length, 1, 'the file declares at least one table whose ids are kept')
    atLeast(keys.length, 1, 'and publishes at least one natural key')
    const flat = (text) => text.replace(/\s+/g, ' ').trim()
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1280, height: 900 } })
    const plain = await noJs.newPage()
    try {
      await go('/data', 'Data')
      await plain.goto(`${BASE}/data`, { waitUntil: 'load' })
      for (const [half, where, main] of [['app', page, '#root main'], ['static', plain, 'main']]) {
        const policy = await where
          .$$eval(`${main} h2`, (hs) => {
            const h = hs.find((n) => n.textContent.trim() === 'Which ids you may keep')
            const box = h?.closest('section')
            if (!box) return null
            const field = (label) =>
              [...box.querySelectorAll('dl.fields dt')].find((dt) => dt.textContent.trim() === label)?.nextElementSibling
            const codes = (dd) => (dd ? [...dd.querySelectorAll('code')].map((c) => c.textContent) : [])
            return { text: box.textContent, stable: codes(field('Stable ids')), keys: codes(field('Natural keys')) }
          })
          .catch(() => null)
        truthy(policy, `/data, ${half}: it has a section on which ids may be kept`)
        // The backticks are drawn as code, so the sentence is compared
        // without them.
        truthy(
          flat(policy?.text ?? '').includes(flat(meta('id_stability').replaceAll('`', ''))),
          `/data, ${half}: it states meta.id_stability word for word`,
        )
        is(JSON.stringify(policy?.stable), JSON.stringify(stable), `/data, ${half}: and names every table meta.id_stability_stable does`)
        is(JSON.stringify(policy?.keys), JSON.stringify(keys), `/data, ${half}: and every natural key meta.id_stability_keys does`)

        const held = await where.$eval(`${main} #${NOT_HELD_ANCHOR}`, (n) => n.textContent).catch(() => '')
        truthy(flat(held).includes(NOT_HELD), `/data, ${half}: #${NOT_HELD_ANCHOR} is the paragraph on the four empty tables`)
      }

      // The console's answer to a read of an empty timing table links there,
      // and following it puts the paragraph on screen.
      await go('/data/sql', 'SQL console')
      await page.waitForSelector('#root main .table-wrap', { timeout: 20000 })
      await page.fill('textarea.sql', 'SELECT * FROM laps')
      await page.click('button.button')
      const why = await page.waitForSelector('#root main .state.is-empty a', { timeout: 10000 })
      is(await why.getAttribute('href'), `/data#${NOT_HELD_ANCHOR}`, `/data/sql: "Why this is so" names #${NOT_HELD_ANCHOR}`)
      await why.click()
      const landed = await page
        .waitForFunction(
          (id) => {
            const top = document.getElementById(id)?.getBoundingClientRect().top
            return top !== undefined && top >= -2 && top < window.innerHeight / 2
          },
          NOT_HELD_ANCHOR,
          { timeout: 5000 },
        )
        .then(() => true)
        .catch(() => false)
      truthy(landed, '/data/sql: and following it puts the paragraph on screen, not the top of /data')
    } finally {
      await noJs.close()
    }
  })

  await section('/data/quality', async () => {
    await go('/data/quality', 'Data quality')
    const quality = await tableRows()
    // Each group's heading carries its count, so the three states are pinned
    // by name rather than by a row count another table could match.
    const gapHeadings = await page.$$eval('#root main h2', (hs) => hs.map((h) => h.textContent.replace(/\s+/g, ' ').trim()))
    for (const [state, label] of [['open', 'Open gaps'], ['position', 'Positions, not gaps'], ['closed', 'Closed']]) {
      const n = count("SELECT COUNT(*) FROM known_gaps WHERE state = ?", state)
      truthy(
        gapHeadings.some((h) => h.startsWith(label) && h.endsWith(String(n))),
        `the ${label} heading carries the count from the register (${n})`,
      )
    }
    truthy(quality.includes(count('SELECT COUNT(*) FROM v_open_gaps')), 'the open gaps are published')
    truthy(
      quality.includes(count('SELECT COUNT(*) FROM discrepancies')),
      'the recorded disagreements are published',
    )

    // PM-16: what a second source agreed with stands beside the tier, in both
    // halves - the table under the ladder, and the row after Confidence.
    {
      const live = await browser.newContext()
      const noJs = await browser.newContext({ javaScriptEnabled: false })
      try {
        for (const [half, context, root] of [['the app', live, '#root main'], ['the static page', noJs, '#prerendered main']]) {
          const tab = await context.newPage()
          await tab.goto(`${BASE}/data/quality`, { waitUntil: 'load' })
          await tab.waitForSelector(`${root} .figure-part table`)
          const cells = await tab.$$eval(`${root} .figure-part`, (parts) => {
            const part = parts.find((at) => at.querySelector('h3')?.textContent.trim() === 'What a second source agreed with')
            return [...(part?.querySelectorAll('tbody tr:first-child > *') ?? [])].map((c) => c.textContent.trim())
          })
          const agreed = count('SELECT COUNT(*) FROM race_entries WHERE cross_checked IS NOT NULL')
          is(cells[0], 'race_entries', `/data/quality, ${half}: the table most agreed with comes first`)
          is(cells[2], agreed.toLocaleString('en-GB'), `/data/quality, ${half}: and counts its cross-checked rows`)
          for (const [route, said] of [
            ['/drivers/clark', ['wins, poles, fastest laps']],
            ['/constructors/brabham', ['no agreement recorded']],
            ['/circuits/spa', ['length']],
            ['/seasons/1988', ['champion, champion\u2019s points, champion\u2019s wins, runner-up']],
            // The design, then its chassis: four, and the 72E has none on record.
            ['/cars/lotus-72', ['no agreement recorded', 'aspiration (3 of 4)']],
            ['/cars/brawn-bgp001', ['wins', 'aspiration, published wins']],
          ]) {
            await tab.goto(`${BASE}${route}`, { waitUntil: 'load' })
            await tab.waitForSelector(`${root} dl.fields`)
            const terms = await tab.$$eval(`${root} dl.fields dt`, (at) =>
              at.map((t) => [t.textContent.trim(), t.nextElementSibling.textContent.trim()]),
            )
            const beside = terms.filter(([label], i) => label === 'Cross-checked' && terms[i - 1]?.[0] === 'Confidence')
            is(beside.map(([, value]) => value).join(' | '), said.join(' | '), `${route}, ${half}: what was checked follows the tier`)
          }
        }
      } finally {
        await live.close()
        await noJs.close()
      }
    }

    // PD-62: what the page opens on, in both halves - the figure first, under
    // a sentence whose counts are read here from the tables themselves, and
    // the figure's top on the first screen of a 1440 by 900 window.
    {
      const viewport = { width: 1440, height: 900 }
      const live = await browser.newContext({ viewport })
      const noJs = await browser.newContext({ javaScriptEnabled: false, viewport })
      try {
        for (const [half, context, root] of [['the app', live, '#root main'], ['the static page', noJs, '#prerendered main']]) {
          const tab = await context.newPage()
          await tab.goto(`${BASE}/data/quality`, { waitUntil: 'load' })
          await tab.waitForSelector(`${root} figure.figure`)
          const got = await tab.evaluate((at) => {
            const flat = (node) => (node?.textContent ?? '').replace(/\s+/g, ' ').trim()
            const figure = document.querySelector(`${at} figure.figure`)
            return {
              headings: [...document.querySelectorAll(`${at} h2`)].map(flat),
              note: flat(document.querySelector(`${at} h2 + p.note`)),
              top: figure.getBoundingClientRect().top + window.scrollY,
            }
          }, root)
          is(got.headings[0], 'How the database is distributed across the confidence ladder', `/data/quality, ${half}: the distribution comes first`)
          is(got.headings[1], 'The confidence ladder', `/data/quality, ${half}: then the ladder`)
          truthy(got.headings[2]?.startsWith('Open gaps'), `/data/quality, ${half}: then the gaps`)
          const groups = one('SELECT COUNT(DISTINCT state) FROM known_gaps')
          truthy(
            got.headings[2 + groups]?.startsWith('Disagreements kept rather than resolved'),
            `/data/quality, ${half}: then the disagreements, straight after the ${groups} groups of gaps`,
          )
          // The seven tables written out here, not CONFIDENCE_MIX read back.
          const graded = ['races', 'race_entries', 'drivers', 'constructors', 'chassis', 'circuits', 'seasons']
          const at = (rung) => graded.reduce((n, t) => n + count(`SELECT COUNT(*) FROM ${t} WHERE confidence = ?`, rung), 0)
          const total = graded.reduce((n, t) => n + count(`SELECT COUNT(*) FROM ${t} WHERE confidence IS NOT NULL`), 0)
          const share = `${((at('reference') / total) * 100).toFixed(1)}% at “reference”`
          truthy(
            got.note.startsWith(`Of the ${total.toLocaleString('en-GB')} rows for races, `) && got.note.includes(` ${share}`),
            `/data/quality, ${half}: the sentence counts ${total} rows, ${share}`,
          )
          truthy(got.top < 900, `/data/quality, ${half}: the figure starts above 900 px at 1440 (${Math.round(got.top)})`)
          const disputed = count("SELECT COUNT(*) FROM discrepancies WHERE status = 'open'")
          const missing = count('SELECT COUNT(*) FROM v_open_gaps')
          truthy(
            got.note.includes(` ${disputed.toLocaleString('en-GB')} recorded disagreement`) &&
              got.note.includes(` and ${missing.toLocaleString('en-GB')} gap`),
            `/data/quality, ${half}: the sentence counts ${disputed} open disagreements and ${missing} open gaps`,
          )
        }
      } finally {
        await live.close()
        await noJs.close()
      }
    }

    // The old section address, in-app: a link written before the move.
    await go('/reference', 'Data')
    is(await page.evaluate(() => location.pathname), '/data', 'the old /reference address lands on /data')

  })

  await section('/data/sources', async () => {
    await go('/data/sources', 'Sources')
    truthy(
      (await tableRows()).includes(count('SELECT COUNT(*) FROM source_registry')),
      'every source is listed with its licence',
    )

  })

  /*
   * SD-20: the return path. The feed is the one artefact here that no reader
   * ever looks at directly - a feed reader does - so nothing but a test will
   * notice it going wrong. What is checked is that it is well-formed, that its
   * entry ids are unique (a repeated id is how a feed silently stops
   * notifying), and that the entry for the current build carries the
   * database's own figures rather than a copy that could drift.
   */
  await section('/changes  (what moved, and the feed)', async () => {
    await go('/changes', 'What changed')

    const meta = (key) => one('SELECT value FROM meta WHERE key = ?', key)
    const shown = await page.$eval('#root main', (node) => node.textContent.replace(/\s+/g, ' '))
    truthy(shown.includes(`v${meta('version')}`), `the app names the database it is running on (v${meta('version')})`)
    truthy(shown.includes(houseDate(meta('built'))), `and the date it was built (${houseDate(meta('built'))})`)
    // SD-25. The build date alone cannot tell a quiet week from a dead
    // refresh, so the check date is shown beside it - and it comes from
    // committed source rather than from meta, which is exactly why it needs
    // checking on both renderers rather than assumed to travel with the file.
    // Matched against the label, never a bare date: on a morning the harvest
    // moved, BUILT and LAST_CHECKED are the same day, and a bare-date test
    // would be satisfied by the `Built` row alone - on precisely the morning
    // refresh.yml runs this suite.
    const checkedDd = await page.$$eval(
      '#root main dl dt',
      (dts, label) =>
        dts
          .filter((dt) => dt.textContent.trim() === label)
          .map((dt) => dt.nextElementSibling?.textContent.trim() ?? null),
      CHECKED_LABEL,
    )
    is(
      checkedDd.join(),
      houseDate(LAST_CHECKED),
      `and when the sources were last checked, under its own label (${CHECKED_LABEL})`,
    )
    truthy(
      (await (await fetch(`${BASE}/changes`)).text())
        .includes(`<dt>${CHECKED_LABEL}</dt><dd>${checkedHtml}</dd>`),
      'and the prerendered page says the same, in its own markup',
    )

    // SD-37: a late result is said here, at the reader's date in the app and
    // at the build's in the static page - one rule and one set of words, so
    // each half is held to what lib/refresh.js computes for its own date.
    // On most days neither says anything, and that is asserted too.
    const unresulted = db.prepare(UNRESULTED).all()
    const appLate = lateNotice(lateRaces(unresulted, readerDay()))
    is(
      shown.includes('Results are late.'),
      appLate !== null,
      appLate ? 'the app says a result is late at the reader\'s date' : 'the app says no result is late, and none is',
    )
    if (appLate) truthy(shown.includes(asShown(appLate.body)), 'and names the rounds in the words lib/refresh.js gives')
    const staticLate = lateNotice(lateRaces(unresulted, meta('built')))
    const changesHtml = unescaped(await (await fetch(`${BASE}/changes`)).text())
    is(
      changesHtml.includes('Results are late.'),
      staticLate !== null,
      staticLate ? 'and the static page says so at the build\'s date' : 'and neither does the static page, at the build\'s date',
    )

    const run = count(
      'SELECT COUNT(*) FROM races r WHERE EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id)',
    )
    truthy(shown.includes(run.toLocaleString()), `and how many races it holds the classification of (${run.toLocaleString()})`)

    // The two tables are committed records, not queries, so the one thing
    // worth checking is that the two renderers show the same rows: a refresh
    // or a release on the record reaches the app and the prerendered page alike.
    //
    // Compared cell by cell rather than by row count, and located by its own
    // heading rather than by being the first table in the document, so that a
    // table added above it moves neither the assertion nor its meaning.
    const cells = (html, heading) => {
      const at = html.indexOf(`<h2>${heading}`)
      const after = at < 0 ? '' : html.slice(at)
      const body = (after.match(/<tbody>[\s\S]*?<\/tbody>/) ?? [''])[0]
      return [...body.matchAll(/<tr[\s\S]*?<\/tr>/g)].map((tr) =>
        [...tr[0].matchAll(/<t[dh][^>]*>([\s\S]*?)<\/t[dh]>/g)]
          .map((td) => td[1].replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim())
          .join(' | '),
      )
    }
    for (const [heading, expected, what] of [
      [REFRESHES_HEADING, REFRESHES.length, 'refreshes'],
      [HISTORY_HEADING, RELEASES.length, 'releases'],
    ]) {
      const staticCells = cells(changesHtml, heading)
      const appCells = await page.$$eval(
        '#root main section.section',
        (sections, title) =>
          [...(sections.find((s) => s.querySelector('h2')?.textContent.trim() === title)?.querySelectorAll('tbody tr') ?? [])].map(
            (tr) =>
              [...tr.querySelectorAll('td, th')]
                .map((td) => td.textContent.replace(/\s+/g, ' ').trim())
                .join(' | '),
          ),
        heading,
      )
      is(staticCells.length, expected, `the prerendered page lists every one of the ${what} on record (${expected})`)
      is(appCells.join('\n'), staticCells.join('\n'), `and the app shows the same ${what}, cell for cell`)
      // The text matches whether or not a sentence wraps, so the wrapping is
      // asked for by itself: without it the static table ran off a desktop.
      const from = changesHtml.indexOf(`<h2>${heading}`)
      const staticTable = changesHtml.slice(from, changesHtml.indexOf('</table>', from))
      is((staticTable.match(/<td class="[^"]*\bprose\b/g) ?? []).length, expected, `and the prerendered ${what} wrap their sentences`)
    }

    // The feed.
    const feed = await fetch(`${BASE}/feed.xml`)
    is(feed.status, 200, 'the feed is served')
    const xml = await feed.text()
    truthy(xml.startsWith('<?xml'), 'and it is XML')
    truthy(xml.includes('xmlns="http://www.w3.org/2005/Atom"'), 'and it is Atom')

    const ids = [...xml.matchAll(/<id>([^<]+)<\/id>/g)].map((m) => m[1])
    // One feed id plus one per entry; every one distinct, or a reader that has
    // seen an entry once will never be told about its successor.
    is(ids.length, new Set(ids).size, `every id in the feed is distinct (${ids.length})`)

    const entries = xml.match(/<entry>/g) ?? []
    atLeast(entries.length, 1, 'the feed has entries in it')
    truthy(
      xml.includes(`tag:lapledger.org,2026:db/${meta('version')}/${meta('built')}`),
      'the current build has an entry of its own, keyed on the version and the build date',
    )
    truthy(
      xml.includes(`${run.toLocaleString()} races run`),
      'and its summary carries the figure the database gives, not a stored copy',
    )

    // SD-23: each refresh on the record is still in the feed once another has
    // superseded it, unless the entry with its id is a release's.
    for (const r of REFRESHES) {
      truthy(ids.includes(entryId(r)), `the feed keeps the refresh of ${r.built} (${r.f1db})`)
    }

    // SD-28: an entry for each race of the latest season with a result, and
    // the figures in it are the database's.
    const [won] = db.prepare(RACE_RESULTS).all()
    is(
      (xml.match(/<id>tag:lapledger\.org,2026:race\//g) ?? []).length,
      count(`SELECT COUNT(DISTINCT e.race_id) FROM race_entries e JOIN races r ON r.id = e.race_id
              WHERE e.finish_position = 1 AND r.year = (
                SELECT MAX(y.year) FROM races y JOIN race_entries w ON w.race_id = y.id WHERE w.finish_position = 1)`),
      'the feed has an entry for every race of the latest season with a winner',
    )
    const raceXml = (unescaped(xml).match(/<entry>[\s\S]*?<\/entry>/g) ?? []).find((e) =>
      e.includes(`<id>tag:lapledger.org,2026:race/${won.year}/${won.gp_id}</id>`),
    )
    truthy(
      raceXml?.includes(`won by ${won.winner}</title>`) && raceXml.includes(`/races/${won.year}/${won.round}"`),
      `the newest names its winner and links to its page (${won.year} ${won.name_used})`,
    )

    // The calendar: the file, and the way to it from here and from a season
    // with a round still to run, in both renderers.
    const ics = await fetch(`${BASE}/f1.ics`)
    is(ics.status, 200, 'the calendar is served')
    const events = (await ics.text()).replace(/\r\n /g, '').split('BEGIN:VEVENT').slice(1)
    const uids = events.map((e) => e.match(/UID:(\S+)/)?.[1])
    is(uids.length, new Set(uids).size, `every event in it has a uid of its own (${uids.length})`)
    is(
      events.filter((e) => /DTSTART:\d{8}T\d{6}Z/.test(e)).length,
      db.prepare(CALENDAR_SESSIONS).all().length,
      'it has an event for every session it should',
    )
    is(
      events.filter((e) => /DTSTART;VALUE=DATE:\d{8}/.test(e)).length,
      db.prepare(CALENDAR_WEEKENDS).all().length,
      'and one for every weekend with no timetable',
    )
    // The text between the tags, as textOf() reads it (no tag-stripping replace: CodeQL).
    const calendarWords = (html) =>
      [...(html.match(/<p class="measure(?: follows)?">(?:(?!<\/p>)[\s\S])*f1\.ics<\/a>\.<\/p>/)?.[0] ?? '').matchAll(/(?:^|>)([^<]*)/g)]
        .map((t) => t[1])
        .join('')
    const toCome = one("SELECT MIN(year) FROM races WHERE status = 'scheduled'")
    const offered = ['/changes', ...(toCome ? [`/seasons/${toCome}`] : [])]
    for (const route of offered) {
      const html = unescaped(await (await fetch(`${BASE}${route}`)).text())
      truthy(/href="webcal:\/\/[^"/]+\/f1\.ics"/.test(html), `${route} offers it to a calendar app before the database opens`)
      await go(route, route === '/changes' ? 'What changed' : String(toCome))
      const appHtml = await page.$eval('#root main', (node) => node.innerHTML)
      truthy(
        appHtml.includes(`href="${BASE.replace(/^https?:/, 'webcal:')}/f1.ics"`) && appHtml.includes('href="/f1.ics"'),
        `${route} offers it in the app too, and the file beside it`,
      )
      truthy(calendarWords(html) !== '', `${route} says what the calendar carries`)
      is(calendarWords(appHtml), calendarWords(html), 'in the same words on both halves')
      if (route !== '/changes') {
        const clear = await page.$eval('#root main p.measure.follows', (p) => {
          return p.getBoundingClientRect().top - p.previousElementSibling.getBoundingClientRect().bottom
        })
        truthy(clear >= 8, `${route} sets it clear of the table above it (${clear.toFixed(0)} px)`)
      }
    }
    // A season with every round run has nothing to put in a reader's week.
    const over = one("SELECT MAX(year) FROM seasons WHERE year NOT IN (SELECT year FROM races WHERE status = 'scheduled')")
    truthy(!(await (await fetch(`${BASE}/seasons/${over}`)).text()).includes('webcal:'), `/seasons/${over} does not offer it, on the static page`)
    await go(`/seasons/${over}`, String(over))
    is(await page.locator('#root main a[href^="webcal:"]').count(), 0, 'nor in the app')

    // Discoverable from anywhere, not only from /changes: the head link is
    // what a browser and a feed reader look for, and it is on every page.
    for (const route of ['/', '/drivers/senna', '/changes']) {
      const html = await (await fetch(`${BASE}${route}`)).text()
      truthy(
        /<link rel="alternate" type="application\/atom\+xml"[^>]*href="[^"]*feed\.xml"/.test(html),
        `${route} points a feed reader at the feed`,
      )
    }

    const sitemap = await (await fetch(`${BASE}/sitemap.xml`)).text()
    truthy(sitemap.includes('/feed.xml</loc>'), 'and the sitemap lists it')

    // vite preview does not read _headers - Cloudflare does - so the rule is
    // checked where it is written, as the download rules above are.
    truthy(
      /^\/feed\.xml\n  Content-Type: application\/atom\+xml/m.test(
        readFileSync(join(here, '..', 'public', '_headers'), 'utf8'),
      ),
      'and _headers serves it as atom+xml rather than as plain XML',
    )
    truthy(
      /^\/f1\.ics\n {2}Content-Type: text\/calendar; charset=utf-8$/m.test(
        readFileSync(join(here, '..', 'public', '_headers'), 'utf8'),
      ),
      'and the calendar as text/calendar, in UTF-8',
    )

  })

  /*
   * UR-05. The one page on the site that is about the site: a reader who
   * wants to cite these figures, or an editor deciding whether they may be
   * cited, needs a publisher, an editorial rule and a way in - and got a
   * footer crediting F1DB and nothing else.
   *
   * What is asserted is what the page exists to carry: that both renderers
   * name the same person, that every section of the shared prose reaches
   * both, and that the way in is on the page rather than only in the footer.
   * The prose itself is site.js's and is not restated here.
   */
  await section('/about  (who publishes this)', async () => {
    await go('/about', 'About')
    const shown = await page.$eval('#root main', (node) => node.textContent.replace(/\s+/g, ' '))
    truthy(shown.includes(MAINTAINER), `the app names who publishes this (${MAINTAINER})`)
    for (const { title } of ABOUT) truthy(shown.includes(title), `and asks "${title}"`)
    truthy(
      await page.$('#root main a[href*="template=report.yml"]'),
      'and the way to say something is wrong is on the page, not only in the footer',
    )

    // Cold, before any of the 20 MB has loaded: this page answers a reader
    // who has not decided to trust the site yet, so it has to answer without
    // the database. Every section, not a sample - the static half losing one
    // is exactly the drift the shared prose exists to prevent.
    const cold = await (await fetch(`${BASE}/about`)).text()
    truthy(cold.includes(MAINTAINER), 'the prerendered page names the same person')
    for (const { title, paragraphs } of ABOUT) {
      truthy(cold.includes(title), `the prerendered page carries "${title}"`)
      for (const paragraph of paragraphs) {
        truthy(
          cold.replace(/&#39;|&#x27;/g, "'").includes(paragraph.slice(0, 60)),
          `and its opening words: "${paragraph.slice(0, 40)}…"`,
        )
      }
    }
    truthy(
      /<script type="application\/ld\+json">[^<]*"@type":"AboutPage"/.test(cold),
      'and describes itself to a search engine as an AboutPage',
    )
    truthy(
      (await (await fetch(`${BASE}/sitemap.xml`)).text()).includes('/about</loc>'),
      'and the sitemap lists it, because it is a page to index',
    )

    // The footer is the route to it from all 3,545 other pages, and the
    // reader who wants it is on one of those rather than here.
    for (const route of ['/', '/drivers/senna']) {
      const html = await (await fetch(`${BASE}${route}`)).text()
      truthy(/<footer[\s\S]*href="\/about"/.test(html), `${route} links to it from the footer`)
    }
  })

  await section('/reference/glossary', async () => {
    await go('/reference/glossary', 'Glossary')
    // The glossary's own rows and the confidence ladder's, which the page
    // reads from `provenance` rather than holding a second wording (CD-09).
    const terms = count('SELECT (SELECT COUNT(*) FROM glossary) + (SELECT COUNT(*) FROM provenance)')
    is((await tableRows())[0], terms, 'glossary terms, and every confidence tier among them')
    // IX-28's sentence is composed by each page, so each page is where it can
    // be read; /drivers proves the component, not the six phrasings. This is
    // the register whose filter values are not noun phrases - `sporting`,
    // `power unit` - which is the case the template has to survive.
    {
      const category = one('SELECT category FROM glossary WHERE category IS NOT NULL ORDER BY category LIMIT 1')
      const group = '[role="group"][aria-label="Filter terms by category"]'
      await page.click(`${group} button:text-is("${category}")`)
      await page.fill('input[type="search"]', 'zzzz-no-such-term')
      await page.waitForSelector('#root main .state.is-empty', { timeout: 10000 })
      is(
        await page.$eval('#root main .state.is-empty p', (node) => node.textContent.trim()),
        `No term matches “zzzz-no-such-term” among terms in the ${category} category.`,
        'the glossary empty state names both filters, and names the category as a category',
      )
      await page.click('#root main .state.is-empty button')
      // Not "a row exists": the people below the glossary always have rows,
      // so that was satisfied by the page as it already stood, and the count
      // could be read while the glossary was still empty. The empty state
      // going is the restoration itself.
      await page.waitForFunction(() => !document.querySelector('#root main .state.is-empty'), null, { timeout: 10000 })
      is(
        (await tableRows())[0],
        terms,
        'Clear filters brings the whole glossary back, category chip and search box both',
      )
    }

    // Where a results header's link arrives (CD-09, IA-12): the codes, and
    // only the codes, with the chip that says so pressed.
    await go('/reference/glossary?category=results', 'Glossary')
    is(
      (await tableRows())[0],
      count("SELECT COUNT(*) FROM glossary WHERE category = 'results'"),
      'the results key arrives on the results terms alone',
    )

    // Where a header that names one of this database's own words arrives (CD-47).
    await go('/reference/glossary?category=database', 'Glossary')
    is(
      (await tableRows())[0],
      count("SELECT COUNT(*) FROM glossary WHERE category = 'database'"),
      'the entry and chassis keys arrive on this database’s own terms alone',
    )

  })

  await section('/eras', async () => {
    await go('/eras', 'Eras')
    truthy(
      (await tableRows()).includes(count('SELECT COUNT(*) FROM regulation_changes')),
      'every regulation change is listed',
    )
    // IA-25: each era heading is the way to its own page, addressed by the
    // season it begins in.
    const eras = db.prepare('SELECT from_year, era_name FROM eras ORDER BY from_year').all()
    const linked = await page.$$eval('#root main .timeline h3 a', (as) => as.map((a) => [a.getAttribute('href'), a.textContent.trim()]))
    is(
      JSON.stringify(linked.filter(([href]) => href.startsWith('/eras/'))),
      JSON.stringify(eras.map((e) => [`/eras/${e.from_year}`, e.era_name])),
      'every era links to its page, addressed by its first season',
    )

  })

  // IA-25: an era's page is its slice of /eras - the seasons, formulae,
  // changes, innovations and milestones in its years, counted here from the
  // tables rather than from the page's own filter.
  await section('/eras/2014', async () => {
    const era = db.prepare('SELECT * FROM eras WHERE from_year = 2014').get()
    await go('/eras/2014', era.era_name)
    const to = era.to_year ?? 9999
    const counts = await page.$$eval('#root main h2', (hs) =>
      Object.fromEntries(hs.map((h) => [h.firstChild?.textContent.trim(), h.querySelector('.count')?.textContent])),
    )
    is(counts['The seasons'], String(count('SELECT COUNT(*) FROM seasons WHERE year BETWEEN ? AND ?', era.from_year, to)), 'the seasons are the era’s')
    is(
      counts['Regulation changes'],
      String(count('SELECT COUNT(*) FROM regulation_changes WHERE year BETWEEN ? AND ?', era.from_year, to)),
      'the regulation changes are the ones dated in the era',
    )
    is(
      counts['Engine formulae'],
      String(count('SELECT COUNT(*) FROM engine_eras WHERE from_year <= ? AND COALESCE(to_year, 9999) >= ?', to, era.from_year)),
      'the engine formulae are the ones that ran in it',
    )
    const steps = await page.$$eval('#root main .stepper a', (as) => as.map((a) => a.getAttribute('href')))
    is(steps.join(' '), '/eras/2009 /eras/2022', 'the stepper goes to the eras either side')
    truthy(
      await page.$('#root main nav.onward a[href="/drivers?era=2014"]'),
      'the onward band opens the driver register on the era',
    )
    // A slice with nothing in it keeps its heading and says so: no safety
    // milestone is recorded for the first era.
    const empty = db.prepare(
      'SELECT e.from_year, e.era_name FROM eras e WHERE NOT EXISTS (SELECT 1 FROM safety_milestones m WHERE m.year BETWEEN e.from_year AND COALESCE(e.to_year, 9999)) LIMIT 1',
    ).get()
    if (empty) {
      await go(`/eras/${empty.from_year}`, empty.era_name)
      const said = await page.$$eval('#root main section', (ss) =>
        ss.filter((sec) => sec.querySelector('h2')?.firstChild?.textContent.trim() === 'Safety').map((sec) => sec.querySelector('.state.is-empty')?.textContent),
      )
      is(said[0], 'None recorded for these seasons.', `an era with no safety milestone (${empty.from_year}) says so under the heading`)
    } else pass('every era has a safety milestone, so there is no empty slice to check')
    await go('/eras/2016', 'No such era')
    truthy(
      await page.$(`#root main a[href="/eras/${era.from_year}"]`),
      'an address inside an era but not at its start is no era, and names the era 2016 falls in',
    )

  })

  // AF-23: the trace is the measurement, not a second drawing of a shape the
  // F1DB outlines already draw. What the page prints is what the build
  // stored, and a trace with a hole in it says so rather than claiming a lap.
  await section('/circuits/spa  (the trace, stated not drawn)', async () => {
    await go('/circuits/spa', 'Circuit de Spa-Francorchamps')
    await page.waitForSelector('#root main a[href*="openstreetmap.org/relation"]', { timeout: 20000 })
    const spa = await page.$eval('#root main', (n) => n.textContent)
    truthy(spa.includes('closes into one lap'), 'a trace that closes says it closes')
    truthy(
      spa.includes(`${one("SELECT published_km FROM geo.circuit_geometry WHERE circuit_id = 'spa'").toFixed(3)} km published here`),
      'the measurement is stated against the length this register publishes',
    )
    // A trace that does not close claims no lap, and says how it is broken.
    const open = one('SELECT circuit_id FROM geo.circuit_geometry WHERE closes = 0 ORDER BY node_count DESC LIMIT 1')
    const ends = one('SELECT loose_ends FROM geo.circuit_geometry WHERE circuit_id = ?', open)
    await go(`/circuits/${open}`)
    await page.waitForSelector('#root main a[href*="openstreetmap.org/relation"]', { timeout: 20000 })
    const broken = await page.$eval('#root main', (n) => n.textContent)
    truthy(
      broken.includes('does not close') && broken.includes(`${ends} loose way end`),
      `a trace that does not close (${open}) says so, and how many ends are loose`,
    )

  })

  // At a phone width the register opens on its phone set, and a table a
  // reader has made wider than the screen says so; the masthead shows every
  // destination rather than a strip with a hidden scrollbar.
  await section('/drivers/senna  (team-mates, head to head: PD-43)', async () => {
    await go('/drivers/senna', 'Ayrton Senna')
    // The pairing counted a second way: one row per Grand Prix, compared here
    // in JavaScript, rather than through TEAM_MATES's grouped TOTALs - so a
    // comparison written the wrong way round in the query, or a race counted
    // that one side was not classified in, shows up as a different figure.
    const pair = (a, b, year) => {
      const races = db
        .prepare(
          `SELECT e.finish_position AS mine, o.finish_position AS theirs,
                  qa.position AS qmine, qb.position AS qtheirs, e.points AS p, o.points AS op
             FROM race_entries e
             JOIN races r ON r.id = e.race_id
             JOIN race_entries o ON o.race_id = e.race_id AND o.driver_id = ? AND o.constructor_id = e.constructor_id
             LEFT JOIN qualifying qa ON qa.race_id = e.race_id AND qa.driver_id = e.driver_id
             LEFT JOIN qualifying qb ON qb.race_id = e.race_id AND qb.driver_id = o.driver_id
            WHERE e.driver_id = ? AND (? IS NULL OR r.year = ?)`,
        )
        .all(b, a, year, year)
      const both = (x, y) => typeof x === 'number' && typeof y === 'number'
      const tally = (key, other) => [
        races.filter((r) => both(r[key], r[other]) && r[key] < r[other]).length,
        races.filter((r) => both(r[key], r[other]) && r[key] > r[other]).length,
      ]
      return {
        races: races.length,
        qualifying: tally('qmine', 'qtheirs'),
        race: tally('mine', 'theirs'),
        classified: races.filter((r) => both(r.mine, r.theirs)).length,
        points: [races.reduce((s, r) => s + (r.p ?? 0), 0), races.reduce((s, r) => s + (r.op ?? 0), 0)],
      }
    }
    const want = pair('senna', 'prost', 1988)
    truthy(want.races > 0, `Senna and Prost share ${want.races} Grands Prix at McLaren in 1988`)
    const row = await page.$$eval(
      '#root main h2',
      (nodes) => {
        const h2 = nodes.find((node) => node.textContent.trim().startsWith('Team-mates'))
        const tr = [...(h2?.closest('section')?.querySelectorAll('tbody tr') ?? [])].find((r) =>
          r.textContent.includes('Alain Prost') && r.textContent.startsWith('1988'),
        )
        return tr ? [...tr.children].map((c) => c.textContent.trim()) : null
      },
    )
    is(
      row?.join(' | '),
      ['1988', 'Alain Prost', 'McLaren', String(want.races), want.qualifying.join('–'), want.race.join('–'), want.points.join('–')].join(' | '),
      'the 1988 McLaren pairing reads as the races, compared one by one, add up',
    )
    // The count is team-mates, and then rows: Berger is three seasons and one
    // driver. The fold counts the rows, so the heading names them too (CD-52).
    const mates = count(
      `SELECT COUNT(DISTINCT o.driver_id) FROM race_entries e
         JOIN race_entries o ON o.race_id = e.race_id AND o.constructor_id = e.constructor_id AND o.driver_id <> e.driver_id
        WHERE e.driver_id = 'senna'`,
    )
    truthy(
      (await text('#root main section:has(h2:text-matches("^Team-mates")) h2 .count')) ===
        `${mates} team-mates, ${await rowsUnder('Team-mates')} team-mate seasons`,
      `the heading counts ${mates} different team-mates, and the team-mate seasons its rows are`,
    )
    truthy(
      await page.$('#root main a[href="/compare?a=senna"]'),
      'and the section links to /compare with Senna already chosen',
    )
    // A career with no team-mate on the record has no section at all, as the
    // static page has none: a heading over an empty table says nothing.
    const alone = db
      .prepare(
        `SELECT d.id, d.full_name FROM drivers d
          WHERE EXISTS (SELECT 1 FROM race_entries e WHERE e.driver_id = d.id)
            AND NOT EXISTS (SELECT 1 FROM race_entries e JOIN race_entries o
                              ON o.race_id = e.race_id AND o.constructor_id = e.constructor_id AND o.driver_id <> e.driver_id
                             WHERE e.driver_id = d.id)
          ORDER BY d.id LIMIT 1`,
      )
      .get()
    if (alone) {
      await go(`/drivers/${alone.id}`, alone.full_name)
      is(await rowsUnder('Team-mates'), null, `a career with no team-mate has no Team-mates section — /drivers/${alone.id}`)
      truthy(
        !(await (await fetch(`${BASE}/drivers/${alone.id}`)).text()).includes('<h2>Team-mates</h2>'),
        'and neither does its static page',
      )
    }
  })

  await section('/compare  (two drivers side by side: PD-43)', async () => {
    await go('/compare?a=senna&b=prost', 'Ayrton Senna and Alain Prost')
    is(await page.title(), 'Ayrton Senna and Alain Prost — Lap Ledger', 'the pair names the document, in the order the address gives it')
    // The query string is this page, so the citation carries it: without it
    // the cited address is two empty pickers (review of #634).
    truthy(
      (await text('#root main .cite .url'))?.endsWith('/compare?a=senna&b=prost'),
      `the citation names the pair — ${await text('#root main .cite .url')}`,
    )
    // The careers table is DERIVED's figures, the driver pages' own.
    const careers = await page.$$eval('#root main section:has(h2:text-is("Two careers")) tbody tr', (trs) =>
      Object.fromEntries(trs.map((tr) => [tr.children[0].textContent.trim(), [...tr.children].slice(1).map((c) => c.textContent.trim())])),
    )
    const wins = (id) => String(count('SELECT COUNT(*) FROM race_entries WHERE driver_id = ? AND finish_position = 1', id))
    is(careers.Wins?.join(' | '), `${wins('senna')} | ${wins('prost')}`, 'Wins are counted from the race records for each driver')
    const entries = (id) => String(count('SELECT COUNT(*) FROM race_entries WHERE driver_id = ?', id))
    is(careers.Entries?.join(' | '), `${entries('senna')} | ${entries('prost')}`, 'and so are Entries')
    // The sentence is the table's total, by the count above made a second way.
    const want = (() => {
      const races = db
        .prepare(
          `SELECT e.finish_position AS mine, o.finish_position AS theirs, qa.position AS qmine, qb.position AS qtheirs
             FROM race_entries e
             JOIN race_entries o ON o.race_id = e.race_id AND o.driver_id = 'prost' AND o.constructor_id = e.constructor_id
             LEFT JOIN qualifying qa ON qa.race_id = e.race_id AND qa.driver_id = e.driver_id
             LEFT JOIN qualifying qb ON qb.race_id = e.race_id AND qb.driver_id = o.driver_id
            WHERE e.driver_id = 'senna'`,
        )
        .all()
      const both = (x, y) => typeof x === 'number' && typeof y === 'number'
      return {
        races: races.length,
        qualified: races.filter((r) => both(r.qmine, r.qtheirs) && r.qmine < r.qtheirs).length,
        classified: races.filter((r) => both(r.mine, r.theirs)).length,
      }
    })()
    const summary = await text('#root main section:has(h2:text-is("As team-mates")) p.note')
    truthy(
      summary?.startsWith(`Team-mates in ${want.races} Grands Prix at McLaren`) &&
        summary.includes(`In qualifying Ayrton Senna was ahead ${want.qualified} times`) &&
        summary.includes(`Of the ${want.classified} races both were classified in`),
      `the head to head is summed from the races — “${summary}”`,
    )
    is(await rowsUnder('As team-mates'), 2, 'one row per season they shared a constructor')

    // A pair who never shared a constructor: a fact, said, and no table.
    await go('/compare?a=senna&b=fangio', 'Ayrton Senna and Juan Manuel Fangio')
    truthy(
      (await text('#root main section:has(h2:text-is("As team-mates")) p.note'))?.includes('were never team-mates on this record'),
      'a pair who never shared a constructor is told so',
    )
    is(await rowsUnder('As team-mates'), null, 'and gets no empty table')

    // One driver chosen: the team-mates most often beside them, each a pair.
    await go('/compare?a=senna', 'Compare two drivers')
    const berger = await page.$('#root main a[href="/compare?a=senna&b=berger"]')
    truthy(berger, 'one driver chosen offers their team-mates, each a comparison')
    // The pickers find a driver by any word of the name, as the palette does
    // (IX-43): a select answered only the start of each label, so Sir Lewis
    // was under S and anyone else needed their exact first name.
    const second = '#root main input[role="combobox"][aria-label="Second driver"]'
    is(await page.$eval(second, (input) => input.value), '', 'with only the first chosen, the second picker is empty')
    const options = () =>
      page.$$eval('#root main [role="listbox"][aria-label="Second driver"] [role="option"]', (lis) =>
        lis.map((li) => li.firstElementChild.textContent),
      )
    await page.fill(second, 'hamilton')
    const hamiltons = await options()
    is(hamiltons[0], 'Sir Lewis Hamilton', `a surname typed finds the knighted driver first — ${hamiltons.join(', ')}`)
    truthy(hamiltons.includes('Duncan Hamilton'), 'and every other driver of that name after him')
    await page.fill(second, 'räikkönen')
    is((await options())[0], 'Kimi Raikkonen', 'a name typed with accents finds the register spelling without them')
    // Escape puts back what the address holds; nothing typed is a choice.
    await page.press(second, 'Escape')
    is(await page.$eval(second, (input) => input.value), '', 'Escape puts back the empty choice the address holds')
    is(await page.evaluate(() => window.location.search), '?a=senna', 'and writes nothing to the address')
    // The picker writes the address, so the pair is shareable by construction.
    await page.fill(second, 'prost')
    is(
      await page.$eval(second, (input) => input.getAttribute('aria-activedescendant') && document.getElementById(input.getAttribute('aria-activedescendant'))?.firstElementChild.textContent),
      'Alain Prost',
      'the field points at the highlighted option, the best match',
    )
    await page.press(second, 'Enter')
    await page.waitForFunction(() => document.querySelector('#root main h1')?.textContent === 'Ayrton Senna and Alain Prost', null, { timeout: 10000 })
    is(
      await page.evaluate(() => window.location.search),
      '?a=senna&b=prost',
      'choosing the second driver puts the pair in the address',
    )
    is(await page.$eval(second, (input) => input.value), 'Alain Prost', 'and the field says the name chosen')

    // Only the second picker chosen: that driver's team-mates, offered as
    // the first, so the choice the reader made stays where they made it.
    await go('/compare?b=prost', 'Compare two drivers')
    truthy(
      await page.waitForSelector('#root main a[href="/compare?a=senna&b=prost"]', { timeout: 10000 }).catch(() => null),
      'the second driver alone offers their team-mates in the first place',
    )
    truthy(
      !(await text('#root main .cite .url'))?.includes('?'),
      'and a page with no pair cites /compare itself',
    )

    // The same driver twice, and an id the register does not hold.
    await go('/compare?a=senna&b=senna', 'Compare two drivers')
    truthy((await text('#root main p.muted'))?.startsWith('That is the same driver twice'), 'the same driver twice is told so')
    await go('/compare?a=nobody&b=prost', 'Compare two drivers')
    is(
      await page.$eval('#root main input[role="combobox"][aria-label="First driver"]', (input) => input.value),
      '',
      'an id the register does not hold leaves the picker empty rather than disagreeing with it',
    )
    is(
      await page.$eval('#root main input[role="combobox"][aria-label="Second driver"]', (input) => input.value),
      'Alain Prost',
      'while the one it does hold is named in its picker',
    )
  })

  await section('/drivers  (at 375 px)', async () => {
    await page.setViewportSize({ width: 375, height: 812 })
    // The headers a reader can see: a column the phone set leaves out is in
    // the document, in both renderers, and drawn by neither.
    const drawn = () =>
      page.$$eval('#root main .table-wrap', (wraps) =>
        [...(wraps.find((w) => !w.closest('figure.figure'))?.querySelectorAll('thead th') ?? [])]
          .filter((th) => getComputedStyle(th).display !== 'none')
          .map((th) => th.textContent.replace(/[▲▼]/g, '').trim()),
      )
    await go('/drivers', 'Drivers')
    await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
    await settle()
    // IX-27: 632 px of every row was off the screen, Wins and Titles among it.
    is((await drawn()).join(' | '), 'Driver | Wins | Titles', 'at 375 px the register opens on its phone set of three')
    truthy(!(await page.$('#root main .table-wrap[data-clipped]')), 'with nothing past the right edge')
    {
      const html = await (await fetch(`${BASE}/drivers`)).text()
      truthy(
        /<th scope="col" class="wide-only">Nationality<\/th>/.test(html) && /<th scope="col" class="num">Wins<\/th>/.test(html),
        'and the static page marks the same columns, so a phone without script opens on the same three',
      )
    }
    // The address changed in place, as a control changes it, rather than by a
    // fresh load: a load would make /drivers the page the reader arrived on,
    // and every later section that opens the register would find it seeded
    // with all 862 rows instead of paged.
    const to = async (search) => {
      await page.evaluate((search) => {
        window.history.replaceState({}, '', `/drivers${search}`)
        window.dispatchEvent(new PopStateEvent('popstate'))
      }, search)
      await page.waitForFunction((search) => window.location.search === search, search, { timeout: 10000 })
      await settle()
    }
    // VD-31: the column the register is sorted by is on the screen, second.
    await to('?sort=poles&dir=desc')
    is((await drawn()).join(' | '), 'Driver | Poles | Wins | Titles', 'sorted by a column the phone set leaves out, that column follows the name')
    // The review of PR #613 found both of these: a phone reader's choices
    // are written as choices, whichever default they happen to land on.
    const tick = async (label, expected) => {
      if (!(await page.$('#root main details.columns[open]'))) await page.click('#root main details.columns > summary')
      await page.click(`#root main details.columns label:has-text("${label}") input`)
      await page.waitForFunction(
        (n) => {
          const wrap = [...document.querySelectorAll('#root main .table-wrap')].find((w) => !w.closest('figure.figure'))
          return [...(wrap?.querySelectorAll('thead th') ?? [])].filter((th) => getComputedStyle(th).display !== 'none').length === n
        },
        expected,
        { timeout: 10000 },
      )
      await settle()
    }
    await tick('Poles', 3)
    is((await drawn()).join(' | '), 'Driver | Wins | Titles', 'unticking the pinned sort column takes it out')
    is(new URL(page.url()).search.match(/cols=([^&]*)/)?.[1], 'full_name+wins+titles', 'as a choice, so it stays out, in an address a reader can read')
    await to('?cols=full_name,nationality,first_season,entries,wins,podiums,poles,titles')
    await tick('Fastest laps', 9)
    truthy(new URL(page.url()).searchParams.has('cols'), 'and ticking up to the desktop default at 375 px keeps all nine rather than returning to three')
    await page.keyboard.press('Escape')
    // A choice is the reader's at every width, and a wide one scrolls.
    const every = 'full_name,nationality,first_season,entries,wins,podiums,poles,fastest_laps,titles'
    await to(`?cols=${every}`)
    is((await drawn()).length, 9, 'columns a reader chose are drawn at any width')
    truthy(
      await page.waitForSelector('.table-wrap[data-clipped]', { timeout: 10000 }).catch(() => null),
      'a table wider than the screen shows a fade at its right edge',
    )
    await to('')
    const navBox = await page.$eval('.masthead nav', (nav) => {
      const box = nav.getBoundingClientRect()
      const links = [...nav.querySelectorAll('a')].map((a) => a.getBoundingClientRect())
      return {
        hidden: links.filter((r) => r.right > box.right + 1 || r.left < box.left - 1).length,
        rows: new Set(links.map((r) => Math.round(r.top))).size,
        scrollable: nav.scrollWidth > nav.clientWidth + 1,
      }
    })
    truthy(navBox.hidden === 0 && !navBox.scrollable, `every masthead item is on screen at 375 px (${navBox.rows} rows)`)
    await page.setViewportSize({ width: 1280, height: 900 })

    // A season with rounds to run opens with its leader, in the app and in
    // the static page, and the static standings table lists each driver once.
    {
      const open = runningSeason()
      if (open) {
        const lead = db
          .prepare("SELECT entity, points FROM v_standings_final WHERE year = ? AND table_type = 'drivers' ORDER BY position LIMIT 1")
          .get(open.year)
        note(`\n/seasons/${open.year}  (a season still running)`)
        await go(`/seasons/${open.year}`, String(open.year))
        await page.waitForSelector('#root main .stats', { timeout: 20000 }).catch(() => null)
        const stats = await page.$eval('#root main', (m) => m.textContent)
        const leads = one('SELECT drivers_champion FROM seasons WHERE year = ?', open.year) ? "Drivers' champion" : 'Leads'
        truthy(stats.includes(leads) && stats.includes(lead.entity), `the app leads with ${lead.entity}, under “${leads}”`)
        const html = await (await fetch(`${BASE}/seasons/${open.year}`)).text()
        truthy(
          html.includes(lead.entity) && !html.includes('Runner-up'),
          'the static page leads with the leader rather than an empty champion',
        )
        const after = one("SELECT MAX(after_round) FROM standings WHERE year = ? AND table_type = 'drivers'", open.year)
        const heading = standingsHeading("Drivers'", true, after)
        const from = html.indexOf(`<h2>${heading.replace(/'/g, '&#39;')}</h2>`)
        truthy(from > 0, `the static page heads the table “${heading}”`)
        const tableHtml = html.slice(from, html.indexOf('</table>', from))
        const listed = (tableHtml.match(/<tr[\s>]/g) ?? []).length - 1
        const rows = one("SELECT COUNT(*) FROM v_standings_final WHERE year = ? AND table_type = 'drivers'", open.year)
        is(listed, rows, 'the static standings table lists each driver once')
        // IA-17: a season with rounds still to run is not headed as concluded,
        // in either renderer - the strip above said "Leads" and got it right.
        truthy(
          stats.includes(titleHeading(true)) && !stats.includes('Final drivers') && !stats.includes(titleHeading(false)),
          'the app heads the season in progress as a title race still running',
        )
        truthy(!html.includes(titleHeading(false)) && !html.includes('Final drivers'), 'so does the static page')
      }
    }

  })

  // Every page can be cited, and the app and the static page say the same
  // sentence - checked on routes whose titles differ between the renderers,
  // which is why the citation names the address and not the title.
  await section('Citation', async () => {
    // Each page names the sources behind its rows, each with its terms, read
    // here from the registry rather than from the sentence: a race and a
    // driver since CD-08, a record since CD-63, the rest since CD-46 - Alpine draws a
    // lineage, Monza a layout timeline, and the Lotus 72 covers four
    // variants, so each reaches a table the others do not.
    const routes = [
      ['/seasons/2026', '2026', SEASON_SOURCES, [2026]],
      ['/seasons/1988', '1988', SEASON_SOURCES, [1988]],
      ['/races/1988/13', 'Portuguese Grand Prix', RACE_SOURCES, [1988, 13]],
      ['/drivers/senna', 'Ayrton Senna', DRIVER_SOURCES, ['senna']],
      ['/constructors/alpine', 'Alpine', CONSTRUCTOR_SOURCES, ['alpine']],
      ['/circuits/monza', 'Autodromo Nazionale Monza', CIRCUIT_SOURCES, ['monza']],
      ['/cars/lotus-72', 'Lotus 72', CAR_SOURCES, ['lotus-72']],
      ['/grands-prix/british', 'British Grand Prix', GRAND_PRIX_SOURCES, ['british']],
      // CD-63: a record that prints its own row alone, and one that prints
      // the races of its runs too.
      ['/records/most-wins', 'Most Grand Prix wins', recordSources('most-wins'), ['most-wins']],
      ['/records/most-consecutive-wins', 'Most consecutive wins', recordSources('most-consecutive-wins'), ['most-consecutive-wins']],
    ]
    const registry = db.prepare('SELECT source FROM source_registry').all().map((s) => s.source)
    for (const [route, heading, sources, args] of routes) {
      await go(route, heading)
      const appCite = await page.waitForSelector('#root .cite', { timeout: 20000 }).then((n) => n.textContent())
      const html = await (await fetch(`${BASE}${route}`)).text()
      const staticCite = html
        .slice(html.indexOf('<aside class="cite"'), html.indexOf('</aside>', html.indexOf('<aside class="cite"')))
        .replace(/<[^>]+>/g, '')
        .replace(/&amp;/g, '&')
      is(staticCite.replace('https://lapledger.org', BASE), appCite, `the citation on ${route} is one sentence in both renderers`)
      // A season adds the points system's entry where it prints what that
      // system says, worked out here as the two pages work it out.
      const behind = route.startsWith('/seasons/')
        ? (() => {
            const [year] = args
            const remaining = db.prepare(REMAINING).get(year) ?? null
            const answer = pageAnswer(year)
            return seasonSources(db.prepare(sources).all(...args), db.prepare(TITLE_SOURCES).all(), { answer, remaining, tie: db.prepare(TIE_SOURCES).all(year) })
          })()
        : // A team or driver in the title fight being run adds the fight's
          // sources, where its page prints the line (AF-132).
          route.startsWith('/constructors/') && fightLine(currentFight(), 'constructors', args[0])
          ? mergeSources(db.prepare(sources).all(...args), fightCitation((key) => db.prepare(FIGHT_QUERIES[key][0]).all(), currentFight(), 'constructors', args[0]))
          : route.startsWith('/drivers/') && fightLine(currentFight(), 'drivers', args[0])
            ? mergeSources(db.prepare(sources).all(...args), fightCitation((key) => db.prepare(FIGHT_QUERIES[key][0]).all(), currentFight(), 'drivers', args[0]))
            : db.prepare(sources).all(...args)
      truthy(behind.length > 0, `${route} has rows that resolve to a source`)
      truthy(
        behind.every((s) => appCite.includes(`${s.source} (${licenceTerms(s)})`)),
        `the citation on ${route} names its ${behind.length} sources and their terms`,
      )
      // And nothing else.
      const extra = registry.filter((name) => !behind.some((s) => s.source === name) && appCite.includes(`${name} (`))
      is(extra.join(' | '), '', `the citation on ${route} names no source its rows do not resolve to`)
    }
    // 1988 ran under a rule that dropped scores, which the title chart's
    // note says, so the points system's entry is behind that page whatever
    // seasonSources() makes of it.
    {
      const [{ source }] = db.prepare(TITLE_SOURCES).all()
      await go('/seasons/1988', '1988')
      const cite = await page.waitForSelector('#root .cite', { timeout: 20000 }).then((n) => n.textContent())
      truthy(cite.includes(`${source} (`), `the citation on /seasons/1988 names ${source}, the dropped-scores rule's source`)
    }
    // CD-63: the runs a record's page draws are race records, so the source
    // of every race in its strip, and of the winner's entry in it, is named -
    // read here from the races the page links and not from recordSources().
    {
      await go('/records/most-consecutive-wins', 'Most consecutive wins')
      const cite = await page.waitForSelector('#root .cite', { timeout: 20000 }).then((n) => n.textContent())
      const strip = await page.$$eval('#root main ol.record-races a', (nodes) => nodes.map((a) => a.getAttribute('href')))
      truthy(strip.length > 0, `the strip links the run's races (${strip.length})`)
      const behind = new Set(
        strip.flatMap((href) => {
          const [, year, round] = href.match(/^\/races\/(\d+)\/(\d+)$/)
          return db
            .prepare(`SELECT s.source FROM races r
                        JOIN race_entries e ON e.race_id = r.id AND e.finish_position = 1
                        JOIN source_registry s ON s.id IN (r.source_id, e.source_id)
                       WHERE r.year = ? AND r.round = ?`)
            .all(Number(year), Number(round))
            .map((s) => s.source)
        }),
      )
      const missed = [...behind].filter((name) => !cite.includes(`${name} (`))
      truthy(behind.size > 0 && missed.length === 0, `and the citation names every source behind them (${[...behind].join(', ')}${missed.length ? `; not ${missed.join(', ')}` : ''})`)
    }
    // A current driver's page prints the whole calendar, entered or not, so
    // every one of those races' sources is behind it (review of CD-08: on
    // /drivers/hadjar rounds 13-23 came from a source the sentence omitted).
    const current = db
      .prepare(`SELECT DISTINCT driver_id AS id FROM race_entries e JOIN races r ON r.id = e.race_id WHERE r.year = ${CURRENT_SEASON_SQL}`)
      .all()
    const unnamed = current.filter(({ id }) => {
      const named = new Set(db.prepare(DRIVER_SOURCES).all(id).map((s) => s.source))
      return db
        .prepare(THIS_SEASON)
        .all(id)
        .some((row) => !named.has(one('SELECT s.source FROM races r JOIN source_registry s ON s.id = r.source_id WHERE r.year = ? AND r.round = ?', row.season, row.round)))
    })
    is(unnamed.length, 0, `every source behind the season a current driver's page prints is named (${current.length} drivers)`)
    await go('/no-such-page-here')
    truthy(!(await page.$('#root .cite')), 'a page that does not exist offers no citation')
    await go('/drivers/no-such-driver', 'No such driver')
    truthy(!(await page.$('#root .cite')), 'an unknown driver offers no citation either')

    // Where a driver has a published count that differs from the derived one,
    // both renderers show both and say why, in the same words. PD-15 made the
    // same true of STARTS - piquet 203 counted against 204 published,
    // raikkonen 350 against 349 - so the query asks about either figure and
    // the sentence looked for is the one that covers both.
    {
      const two = db
        .prepare(`SELECT d.id FROM drivers d
                   WHERE (d.entries IS NOT NULL
                          AND d.entries != (SELECT COUNT(*) FROM race_entries e WHERE e.driver_id = d.id))
                      OR (d.starts IS NOT NULL
                          AND d.starts != (SELECT COUNT(*) FROM race_entries e WHERE e.driver_id = d.id
                                            AND COALESCE(e.position_text, '') NOT IN ('DNQ', 'DNPQ', 'DNS', 'DNP', 'EX')))
                   LIMIT 1`)
        .get()
      if (two) {
        await go(`/drivers/${two.id}`)
        // Behind the provenance note's line (AF-98), which says both are shown.
        const says = 'both are shown and neither is corrected'
        const appSays = await page
          .waitForFunction((text) => [...document.querySelectorAll('#root main .source-note + .explain')].some((n) => n.textContent.includes(text)), says, { timeout: 20000 })
          .then(() => true, () => false)
        truthy(appSays, `the app says why ${two.id} has two counts of the same thing`)
        const html = await (await fetch(`${BASE}/drivers/${two.id}`)).text()
        truthy(
          html.includes(says) && html.includes('Entries (published)') && html.includes('Starts (published)'),
          'the static page says the same beside both figures',
        )
      }
    }

    // The season's grid is counted, and the page says the count.
    {
      const g = db.prepare('SELECT * FROM v_season_grid WHERE year = 1994').get()
      await go('/seasons/1994', '1994')
      const gridNote = await page
        .waitForFunction(() => [...document.querySelectorAll('#root main .note')].some((n) => n.textContent.startsWith('The grid:')), null, { timeout: 20000 })
        .then(() => page.$$eval('#root main .note', (ns) => ns.map((n) => n.textContent).find((t) => t.startsWith('The grid:'))))
      truthy(
        gridNote.includes(`${g.drivers} drivers`) && gridNote.includes(`${g.constructors} constructors`) && gridNote.includes('entered'),
        `1994's grid reads ${g.drivers} drivers, ${g.constructors} constructors, and says entered`,
      )
      const html = await (await fetch(`${BASE}/seasons/1994`)).text()
      truthy(
        html.includes(`${g.drivers} drivers, ${g.constructors} constructors`) && html.includes('whether or not they started'),
        'the static season page states the same grid, with the same caveat',
      )
    }

    // Cevert's register seasons (1970-1973) are not his race records' (a 1969
    // German Grand Prix in a Formula 2 car), and both renderers say so.
    {
      await go('/drivers/cevert', 'Francois Cevert')
      const app = await page.$eval('#root main', (m) => m.textContent)
      truthy(app.includes('1969–1973 in the race records, 1970–1973 published'), "the app's Seasons note gives both spans, labelled, where they differ")
      truthy(app.includes('and why they differ') && app.includes('Formula 2'), "and the reason - a Formula 2 class at the 1969 German Grand Prix - is on the page, not in a comment")
      const html = await (await fetch(`${BASE}/drivers/cevert`)).text()
      truthy(html.includes('1969–1973 in the race records') && html.includes('across 1969–1973'), 'the static page says the same, beside a description that derives its years')
      truthy(html.includes('and why they differ') && html.includes('Formula 2'), 'and carries the same explained reading')
    }

    // Record holders link to their pages (PD-26), in both renderers; a shared
    // record stays text.
    {
      const held = db.prepare("SELECT holder, holder_id FROM records WHERE holder_table = 'drivers' AND holder_id IS NOT NULL LIMIT 1").get()
      const shared = db.prepare("SELECT holder FROM records WHERE holder_id IS NULL LIMIT 1").get()
      await go('/records', 'Records')
      const links = await page.$$eval('#root main a[href^="/drivers/"]', (as) => as.map((a) => a.getAttribute('href')))
      truthy(links.includes(`/drivers/${held.holder_id}`), `the app links ${held.holder} to /drivers/${held.holder_id}`)
      const html = await (await fetch(`${BASE}/records`)).text()
      truthy(html.includes(`href="/drivers/${held.holder_id}"`), 'the static page links the same holder')
      // A positive test: the shared holder's text is in a plain cell, not inside a link.
      const esc = (t) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;')
      truthy(
        shared &&
          (html.includes(`<td class="prose">${esc(shared.holder)}</td>`) ||
            html.includes(`<p class="record-card-holder">${esc(shared.holder)}</p>`)),
        `a shared record (${shared?.holder}) is text in its own cell or card, not a link`,
      )
      // A driver on the wins leaderboard who holds no record: his only link on
      // the page is the leaderboard's.
      const leader = db
        .prepare(
          'SELECT e.driver_id FROM race_entries e WHERE e.finish_position = 1 AND e.driver_id NOT IN (SELECT holder_id FROM records WHERE holder_id IS NOT NULL) GROUP BY e.driver_id ORDER BY COUNT(*) DESC LIMIT 1',
        )
        .get()
      truthy(links.includes(`/drivers/${leader.driver_id}`), `the wins leaderboard links ${leader.driver_id}, who holds no record`)
    }

    // The weekend timetable (LV-02): a race page carries every session with
    // the circuit's clock and UTC, in the app and the static page, from the
    // same rows.
    {
      const sprintRound = one("SELECT MIN(r.round) FROM races r WHERE r.year = 2026 AND r.sprint = 1 AND EXISTS (SELECT 1 FROM sessions s WHERE s.race_id = r.id)")
      const n = count('SELECT COUNT(*) FROM sessions s JOIN races r ON r.id = s.race_id WHERE r.year = 2026 AND r.round = ?', sprintRound)
      note(`\n/races/2026/${sprintRound}  (timetable)`)
      await go(`/races/2026/${sprintRound}`, 'Grand Prix')
      await page.waitForSelector('#root main h2:has-text("Timetable")', { timeout: 20000 })
      const app = await page.$eval('#root main', (m) => m.textContent)
      const shown = await page.$$eval('#root main .table-wrap', (nodes) => nodes.map((n) => Number(n.dataset.rows)))
      truthy(shown.includes(n) && app.includes('Sprint qualifying') && app.includes('At the circuit') && app.includes('UTC'), `the app lists the ${n} sessions with the circuit clock and UTC`)
      const html = await (await fetch(`${BASE}/races/2026/${sprintRound}`)).text()
      truthy(html.includes('<h2 id="timetable">Timetable</h2>') && html.includes('Sprint qualifying') && html.includes('At the circuit'), 'the static page carries the same timetable')

      // A round with no entries held says nothing about entries (PD-47,
      // UR-20): "Entries 0" on a race not yet run read as a claim that
      // nobody had entered. The static page never printed the figure.
      const unrun = db
        .prepare("SELECT r.year, r.round FROM races r WHERE r.status = 'scheduled' AND NOT EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id) ORDER BY r.year, r.round LIMIT 1")
        .get()
      if (unrun) {
        await go(`/races/${unrun.year}/${unrun.round}`, 'Grand Prix')
        await page.waitForSelector('#root main dl.stats', { timeout: 20000 })
        const tiles = await page.$$eval('#root main dl.stats dt', (dts) => dts.map((d) => d.textContent.trim()))
        truthy(tiles.includes('Status') && !tiles.includes('Entries'), `/races/${unrun.year}/${unrun.round} shows no Entries tile on a round with no entries held — ${tiles.join(', ')}`)
      } else pass('no scheduled round is without entries, so there is no empty weekend to check')
      // The next-session line depends on the clock: asserted only while the
      // season has a session still to come.
      const future = count("SELECT COUNT(*) FROM sessions WHERE start_utc > strftime('%Y-%m-%dT%H:%MZ', 'now')")
      if (future > 0) {
        await go('/seasons/2026', '2026')
        // A tile among the others (IA-17): the session, and how long until it.
        // The tile's own element, not a fixed slice of the page's text, which a
        // long session and race name cut off before the countdown (CR-105).
        const tile = await page.$$eval(
          '#root main dl.stats > div',
          (tiles) => tiles.find((t) => t.querySelector('dt')?.textContent.trim() === 'Next session')?.textContent ?? 'no tile',
        )
        truthy(
          tile !== 'no tile' && /\bin (under a minute|\d+ (minutes?|hours|days))/.test(tile),
          `the season page sets the next session as a tile, computed in the browser — ${tile}`,
        )
      }
    }

  })

  // ----------------------------------------------------------------- SQL

  await section('/data/sql', async () => {
    await go('/data/sql', 'SQL console')
    await page.waitForSelector('#root main .table-wrap', { timeout: 20000 })
    atLeast((await tableRows())[0], 1, 'the opening query returned rows')

    await page.fill('textarea.sql', 'SELECT COUNT(*) AS n FROM race_entries')
    await page.click('button.button')
    await page.waitForFunction(
      (expected) => document.querySelector('#root main tbody td')?.textContent.replace(/[^0-9]/g, '') === String(expected),
      count('SELECT COUNT(*) FROM race_entries'),
      { timeout: 20000 },
    )
    pass('an arbitrary query runs and agrees with the database')

    // A write must be refused, and the table it names must survive.
    await page.fill('textarea.sql', 'DELETE FROM drivers')
    await page.click('button.button')
    await page.waitForSelector('#root main .error', { timeout: 10000 })
    pass('a write is refused rather than run')

    await page.fill('textarea.sql', 'WITH t AS (SELECT 1) SELECT COUNT(*) AS n FROM drivers')
    await page.click('button.button')
    await page.waitForFunction(
      (expected) => document.querySelector('#root main tbody td')?.textContent.replace(/[^0-9]/g, '') === String(expected),
      count('SELECT COUNT(*) FROM drivers'),
      { timeout: 20000 },
    )
    pass('the register is intact after a rejected write')

    // The permalink: a query in the address runs on arrival, and running a
    // query writes it back to the address. An example keeps what it replaced.
    await go('/data/sql?q=SELECT%207%20AS%20n', 'SQL console')
    await page.waitForFunction(
      () => document.querySelector('#root main tbody td')?.textContent.trim() === '7',
      null,
      { timeout: 20000 },
    )
    pass('a query in the address runs on arrival')
    await page.fill('textarea.sql', 'SELECT 8 AS n')
    await page.click('button.button')
    await page.waitForFunction(() => new URLSearchParams(location.search).get('q') === 'SELECT 8 AS n', null, { timeout: 10000 })
    pass('running a query writes it to the address')
    // A run writes the query and nothing else: a link with an #anchor, or a
    // parameter this page does not own, keeps both (CR-80).
    await go('/data/sql?q=SELECT%207%20AS%20n&other=kept#anchor', 'SQL console')
    await page.fill('textarea.sql', 'SELECT 10 AS n')
    await page.click('button.button')
    await page.waitForFunction(() => new URLSearchParams(location.search).get('q') === 'SELECT 10 AS n', null, { timeout: 10000 })
    is(
      await page.evaluate(() => location.hash + ' ' + new URLSearchParams(location.search).get('other')),
      '#anchor kept',
      'running a query keeps the address #fragment and the parameters the page does not own',
    )
    // The note about the address tells the truth while the reader edits.
    truthy(
      await page
        .waitForFunction(
          () => document.querySelector('#root main .permalink')?.textContent.includes('is a link to this query'),
          null,
          { timeout: 10000 },
        )
        .catch(() => null),
      'after a run, the note says the address is a link to this query',
    )
    await page.fill('textarea.sql', 'SELECT 9 AS n')
    truthy(
      (await page.$eval('#root main .permalink', (n) => n.textContent)).includes('last run'),
      'after an edit without a run, the note says the address holds the query last run',
    )
    await page.click('button.example')
    await page.waitForSelector('button.linklike', { timeout: 10000 })
    await page.click('button.linklike')
    is(await page.$eval('textarea.sql', (t) => t.value), 'SELECT 9 AS n', 'an example can be undone')

    // A runaway statement can be cancelled, and the site survives it. The
    // three-way self-join would hold the worker for the rest of the session; the
    // Cancel button replaces the worker, and the next query - and the next page -
    // must work as if nothing happened.
    const RUNAWAY = 'SELECT COUNT(*) AS n FROM race_entries a, race_entries b, race_entries c'
    await page.fill('textarea.sql', RUNAWAY)
    await page.click('button.button')
    await page.waitForSelector('button.button.cancel', { timeout: 5000 })
    // A second statement while one is stuck is refused: otherwise Cancel aborted
    // the newer request and replayed the runaway onto the fresh worker.
    await page.focus('textarea.sql')
    await page.keyboard.press('Control+Enter')
    await page.waitForTimeout(500)
    truthy(
      (await page.$('button.button.cancel')) &&
        !(await page.evaluate(() => /Cancelled after/.test(document.querySelector('#root main')?.textContent ?? ''))),
      'a second run while one is stuck is refused',
    )
    await page.click('button.button.cancel')
    await page.waitForFunction(
      () => /^Cancelled after/.test(document.querySelector('#root main [role="status"]')?.textContent ?? ''),
      null,
      { timeout: 10000 },
    )
    pass('a runaway query is cancelled and says so')
    await page.fill('textarea.sql', 'SELECT COUNT(*) AS n FROM drivers')
    await page.click('button.button')
    await page.waitForFunction(
      (expected) => document.querySelector('#root main tbody td')?.textContent.replace(/[^0-9]/g, '') === String(expected),
      count('SELECT COUNT(*) FROM drivers'),
      { timeout: 20000 },
    )
    pass('the console works again after a cancel')
    // The critique's scenario verbatim: leave the console with a statement
    // stuck, and the next register must fill rather than show skeletons.
    await page.fill('textarea.sql', RUNAWAY)
    await page.click('button.button')
    await page.waitForSelector('button.button.cancel', { timeout: 5000 })
    await go('/drivers', 'Drivers')
    await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
    atLeast((await tableRows())[0], 100, 'leaving the console stops its statement, and the register fills')

  })

  // The permalink at its old address. /reference/sql?q= was the console's
  // address before the move to /data; a query cited then must still run,
  // with the query carried across rather than dropped at the redirect.
  await section('/reference/sql?q=…  (the old address still runs the query)', async () => {
    await go('/reference/sql?q=SELECT%207%20AS%20n', 'SQL console')
    await page.waitForFunction(
      () =>
        location.pathname === '/data/sql' &&
        new URLSearchParams(location.search).get('q') === 'SELECT 7 AS n' &&
        document.querySelector('#root main tbody td')?.textContent.trim() === '7',
      null,
      { timeout: 20000 },
    )
    pass('the old address lands on /data/sql with its query run')

  })

  // The season being run, at an address that does not change. The year is
  // meta.current_season - what data/current.py declares - and not the newest
  // year in the file, which is a season nobody has raced. The test reads the
  // same row rather than naming a year, so it is still true next January.
  await section('/now  (the season being run has a stable address)', async () => {
    const year = one("SELECT value FROM meta WHERE key = 'current_season'")
    await page.evaluate((to) => {
      window.history.pushState({}, '', to)
      window.dispatchEvent(new PopStateEvent('popstate'))
    }, '/now')
    await page.waitForFunction((to) => location.pathname === to, `/seasons/${year}`, {
      timeout: 20000,
    })
    pass(`/now redirects to /seasons/${year}, the season meta.current_season names`)

  })

  // ------------------------------------------------------------------ sorting

  // NULL means "not established" here, and 64 of 862 drivers have no first
  // season. Sorting descending must still sink them, or the register opens on
  // screens of em dashes. (This used the stored entry count until PD-06 took
  // that column off the register.)
  await section('Sorting', async () => {
    await go('/drivers', 'Drivers')
    // One click: a numeric column opens descending. Seasons, the fourth
    // column since Born took the third (AF-193).
    await page.click('#root main th:nth-child(4) button')
    const firstEntries = await page.$eval('#root main tbody tr td:nth-child(4)', (node) => node.textContent.trim())
    truthy(
      firstEntries !== '—' && firstEntries !== '',
      `descending sort leads with a value, not a blank — "${firstEntries}"`,
    )
    // The register pages at 150 rows; the unestablished ones are beyond that.
    await page.click('#root main .table-foot button.more')
    await page.waitForFunction(() => document.querySelectorAll('#root main tbody tr').length > 150, null, { timeout: 20000 })
    const lastEntries = await page.$$eval('#root main tbody tr td:nth-child(4)', (nodes) =>
      nodes[nodes.length - 1].textContent.trim(),
    )
    is(lastEntries, '—', 'and sinks the unestablished ones')

    /*
     * IX-20. A header that sorts says so at rest, and one that does not says
     * nothing: before this the two looked the same until one was clicked, and
     * the standings and the classification - the two a reader most wants to
     * sort - did not sort at all. A table that opens in its query's order
     * names that order on its header without re-sorting (CR-28), and the
     * first click there reverses it rather than restating it.
     */
    const headers = (heading) =>
      page.evaluate((heading) => {
        const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.trim().startsWith(heading))
        const table = h2?.closest('section')?.querySelector('.table-wrap table')
        if (!table) return null
        return [...table.querySelectorAll('thead th')].map((th) => {
          const arrow = th.querySelector('.arrow')
          return {
            label: th.textContent.replace(/[▲▼]/g, '').trim(),
            button: Boolean(th.querySelector('button')),
            sort: th.getAttribute('aria-sort'),
            idle: arrow ? getComputedStyle(arrow, '::before').content : null,
          }
        })
      }, heading)
    const firstCell = (heading) =>
      page.evaluate((heading) => {
        const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.trim().startsWith(heading))
        return h2?.closest('section')?.querySelector('tbody tr > :first-child')?.textContent.trim() ?? null
      }, heading)

    // Click the header at `index` in the section under `heading`, and wait for
    // it to announce the order it was clicked into.
    const clickHeader = async (heading, index, expected) => {
      await page.evaluate(
        ([heading, index]) =>
          [...document.querySelectorAll('#root main h2')]
            .find((h) => h.textContent.trim().startsWith(heading))
            .closest('section')
            .querySelectorAll('thead th')
            [index].querySelector('button')
            .click(),
        [heading, index],
      )
      await page.waitForFunction(
        ([heading, index, expected]) =>
          [...document.querySelectorAll('#root main h2')]
            .find((h) => h.textContent.trim().startsWith(heading))
            ?.closest('section')
            ?.querySelectorAll('thead th')
            [index]?.getAttribute('aria-sort') === expected,
        [heading, index, expected],
        { timeout: 10000 },
      )
    }

    await go('/seasons/1976', '1976')
    const standings = "Final drivers' standings"
    const atRest = await headers(standings)
    truthy(atRest?.every((h) => h.button), 'every column of the drivers\' standings sorts')
    is(atRest?.[0].sort, 'ascending', 'and the table names the order it opened in, on Pos')
    is(atRest?.filter((h) => h.sort).length, 1, 'on one header only')
    truthy(
      atRest?.slice(1).every((h) => h.idle.includes('↕')),
      'and every other header that sorts carries the resting mark',
    )
    const champion = one(
      "SELECT position_text FROM v_standings_final WHERE year = 1976 AND table_type = 'drivers' ORDER BY position IS NULL, position LIMIT 1",
    )
    is(await firstCell(standings), String(champion), 'and opens on the champion')
    const dead = await headers('The calendar')
    truthy(
      dead?.length > 0 && dead.every((h) => !h.button && !h.sort && h.idle === null),
      'while a table that does not sort has no button, no aria-sort and no mark',
    )

    is((await headers('Who entered'))?.[0].sort, 'ascending', "the entrants name their query's order on Constructor")

    await clickHeader(standings, 0, 'descending')
    const reversed = await headers(standings)
    is(reversed?.[0].sort, 'descending', 'one click on the opening column reverses it')
    const last = await firstCell(standings)
    truthy(last !== '—' && last !== '' && last !== String(champion), `and leads with a position, not a blank - "${last}"`)

    // The descending order is the ascending one reversed with the missing
    // values still last - and on Pos the missing value is `position`, not the
    // "DSQ" the cell prints. 1997 has a driver excluded from the
    // classification; he is last in both directions, never the leader of
    // the reversed table.
    const lastCell = (heading) =>
      page.evaluate((heading) => {
        const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.trim().startsWith(heading))
        const rows = h2?.closest('section')?.querySelectorAll('tbody tr') ?? []
        return rows.length ? rows[rows.length - 1].querySelector('td').textContent.trim() : null
      }, heading)
    const excluded = one(
      "SELECT position_text FROM v_standings_final WHERE year = 1997 AND table_type = 'drivers' AND position IS NULL",
    )
    await go('/seasons/1997', '1997')
    is(await lastCell(standings), excluded, `1997 opens with the excluded driver last, as "${excluded}"`)
    await clickHeader(standings, 0, 'descending')
    const lowest = one(
      "SELECT MAX(position) FROM v_standings_final WHERE year = 1997 AND table_type = 'drivers'",
    )
    is(await firstCell(standings), String(lowest), 'and reversed, the table leads on the lowest position held')
    is(await lastCell(standings), excluded, 'with the excluded driver still last')

    await go('/races/1976/9')
    const classification = await headers('Classification')
    is(
      classification?.filter((h) => h.button).length,
      classification?.length - 1,
      'the classification sorts on every column but its result rail',
    )
    is(classification?.find((h) => h.sort)?.label, 'Pos', 'and names the classification order on Pos')
    // CD-09, IA-12: the codes a classification prints - DNQ, NC, PL - are one
    // link from its Pos header, on both halves. The header's text is still
    // "Pos" (above): the mark is the stylesheet's.
    {
      const want = '/reference/glossary?category=results'
      const key = await page.evaluate(() => {
        const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.trim().startsWith('Classification'))
        const a = h2?.closest('section')?.querySelector('thead th .key')
        return a && { href: a.getAttribute('href'), name: a.getAttribute('aria-label'), header: a.closest('th').getAttribute('aria-label') }
      })
      is(key?.href, want, 'the classification’s Pos header links to the glossary’s results terms')
      truthy(key?.name?.includes('Pos'), `and the link is named for its column — “${key?.name}”`)
      // A header is named from all it holds; without its own name, every cell
      // under it would be announced with the link's sentence first.
      is(key?.header, 'Pos', 'and the header is still named Pos alone')
      const html = await (await fetch(`${BASE}/races/1976/9`)).text()
      truthy(
        html.includes(`aria-label="Pos"><a class="key" href="${want}"`),
        'and the static race page carries the same link, under the same header name',
      )
    }
    // CD-47: a header one of this database's own words explains, for its label
    // or for what its rows are, links to what the word means here, in both halves, and keeps its own name.
    for (const [route, h1, label, term] of [
      ['/drivers', 'Drivers', 'Entries', 'entry'],
      ['/cars', 'Cars', 'Chassis', 'chassis'],
      ['/data/quality', 'Data quality', 'Wins derived', 'derived'],
      ['/data/quality', 'Data quality', 'Subject', 'discrepancy'],
      ['/data/quality', 'Data quality', 'What is missing, and why', 'known gap'],
    ]) {
      await go(route, h1)
      const want = { href: '/reference/glossary?category=database', name: `What “${term}” means here, in the glossary` }
      const key = await page.evaluate((label) => {
        const th = [...document.querySelectorAll('#root main thead th')].find((h) => h.getAttribute('aria-label') === label)
        const a = th?.querySelector('.key')
        return a ? { href: a.getAttribute('href'), name: a.getAttribute('aria-label') } : null
      }, label)
      is(JSON.stringify(key), JSON.stringify(want), `${route}: ${label} links to what “${term}” means here`)
      const html = await (await fetch(`${BASE}${route}`)).text()
      truthy(
        new RegExp(`<th[^>]*aria-label="${label}"[^>]*>[^<]*<a class="key" href="${want.href.replace('?', '\\?')}" aria-label="${want.name}"`).test(html),
        `and the static ${route} carries the same link on ${label}`,
      )
    }
    await go('/races/1976/9')
    // Pos is the classification's second column: the rail comes first. A
    // retirement has no finish_position and stays below every finisher.
    const posCell = (which) =>
      page.evaluate((which) => {
        const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.trim().startsWith('Classification'))
        const rows = [...h2.closest('section').querySelectorAll('tbody tr')]
        return rows.at(which).querySelectorAll('td')[1].textContent.trim()
      }, which)
    const lastOut = await posCell(-1)
    await clickHeader('Classification', 1, 'descending')
    const lastHome = one(
      `SELECT MAX(e.finish_position) FROM race_entries e JOIN races r ON r.id = e.race_id
        WHERE r.year = 1976 AND r.round = 9`,
    )
    is(await posCell(0), String(lastHome), 'reversed, the classification leads on the last classified finisher')
    is(await posCell(-1), lastOut, 'and the retirements stay below every finisher')

    // The disagreements open in SQLite's order, where "10 chassis" comes
    // before "3 chassis", and the browser's numeric compare would put them
    // the other way round. So this is the table a re-sort would show: the
    // rows at rest are the query's, and down and back up returns to them
    // rather than to a second order under the same "Subject ▲".
    await go('/data/quality', 'Data quality')
    const kept = 'Disagreements kept rather than resolved'
    const opening = one('SELECT subject FROM discrepancies ORDER BY subject COLLATE NOCASE, id LIMIT 1')
    is((await headers(kept))?.[0].sort, 'ascending', 'the disagreements name their order on Subject')
    is(await firstCell(kept), opening, `and open in the query's order, on "${opening}", not a re-sort of it`)
    await clickHeader(kept, 0, 'descending')
    await clickHeader(kept, 0, 'ascending')
    is(await firstCell(kept), opening, 'and down and back up returns to the same rows')

    await go('/reference/glossary', 'Glossary')
    is((await headers('Glossary'))?.[0].sort, 'ascending', 'the glossary names its alphabetical order on Term')

    // AX-31, 2.4.7: a sort button reached by keyboard draws a ring. Its
    // `all: unset` outranked the global :focus-visible rule from 5 September
    // to the design pass, and axe cannot see it.
    const ring = (selector) =>
      page.evaluate((selector) => {
        const node = document.querySelector(selector)
        if (!node) return null
        // The console's examples sit behind a disclosure.
        const shut = node.closest('details:not([open])')
        if (shut) shut.open = true
        node.focus()
        const style = getComputedStyle(node)
        return { visible: node.matches(':focus-visible'), style: style.outlineStyle, width: style.outlineWidth }
      }, selector)
    await page.keyboard.press('Shift')
    const sortRing = await ring('#root main th.sortable button')
    truthy(sortRing?.visible, 'a sort button focused from the keyboard matches :focus-visible')
    truthy(sortRing && sortRing.style !== 'none' && sortRing.width !== '0px', `and draws a ring — ${sortRing?.style} ${sortRing?.width}`)
    await go('/data/sql', 'SQL console')
    await page.keyboard.press('Shift')
    const exampleRing = await ring('#root main .example')
    truthy(exampleRing && exampleRing.style !== 'none' && exampleRing.width !== '0px', `as does a console example — ${exampleRing?.style} ${exampleRing?.width}`)
  })

  // ------------------------------------------------------- taking it away

  /*
   * IX-26. Before this there was no `clipboard`, no `download` and no share
   * anywhere in web/src: every table on the site could be read and nothing
   * else. The button is one component in the footer of every table, so the
   * checks here are about what actually comes out of it — the whole table
   * rather than the page of it on screen, numbers a spreadsheet can add up,
   * and a file named for the database version that fixes its figures.
   */
  await section('Taking a table away', async () => {
    await go('/drivers', 'Drivers')
    const [rows, shown] = await page.$eval('#root main .table-wrap', (el) => [
      Number(el.dataset.rows),
      Number(el.dataset.shown),
    ])
    truthy(rows > shown, `the register is paged — ${shown} of ${rows} rows drawn`)

    // The label says the count BEFORE the click, because the difference
    // between what is drawn and what is taken is the one thing a reader
    // would otherwise find out afterwards, in a spreadsheet.
    const labels = await page.$$eval('#root main .table-foot button.take', (buttons) =>
      buttons.map((b) => b.textContent.trim().replace(/\s+/g, ' ')),
    )
    is(
      labels.join(' · '),
      `Copy all ${rows.toLocaleString('en-GB')} as TSV · Download all ${rows.toLocaleString('en-GB')} as CSV`,
      'the buttons name the whole table, not the page of it on screen',
    )

    await page.click('#root main .table-foot button.take.copy')
    await page.waitForFunction(
      (n) => document.querySelector('#root main .take-said')?.textContent.includes(`Copied ${n} rows`),
      rows.toLocaleString('en-GB'),
      { timeout: 10000 },
    )
    const tsv = await page.evaluate(() => navigator.clipboard.readText())
    const lines = tsv.split('\n')
    is(lines.length, rows + 1, 'the clipboard holds every row of the register and one header')
    const headers = await page.$$eval('#root main thead th', (th) =>
      th.map((h) => h.textContent.replace(/[▲▼]/g, '').trim()),
    )
    is(lines[0], headers.join('\t'), 'under the headers the table is showing')
    // Data as data: the table prints 1,000 and the file must not, or every
    // figure over 999 arrives in a spreadsheet as a string — or as two
    // columns, in the CSV.
    truthy(!/\d,\d{3}/.test(tsv), 'with no thousands separators in it')

    const download = await Promise.all([
      page.waitForEvent('download', { timeout: 20000 }),
      page.click('#root main .table-foot button.take.csv'),
    ]).then(([d]) => d)
    const name = download.suggestedFilename()
    truthy(
      /^lap-ledger-drivers-v\d[\w.]*\.csv$/.test(name),
      `the file is named for the table and the database version — "${name}"`,
    )
    const csv = readFileSync(await download.path(), 'utf8')
    is(csv.slice(0, 1), '﻿', 'and opens with the mark that makes Excel read it as UTF-8')
    is(csv.split('\r\n').length - 2, rows, 'and holds the same rows the clipboard did')

    /*
     * The em dash is a claim, and the file must not make one the page does
     * not. The first review of this found the column that broke the rule:
     * `position_text` on the driver championship table renders `v ??
     * row.position`, and the export saw only the null - so 21 drivers' 2025
     * season read 6 on screen and "not established" in the file, in the one
     * artefact that travels with no page around it to correct it.
     *
     * So this is the general form rather than that one cell: every table on
     * an entity page, every column the file and the page share, and an em
     * dash in the file only where the page has one too.
     */
    await go('/drivers/hamilton', 'Sir Lewis Hamilton')
    const tables = await page.$$('#root main .table-wrap')
    let compared = 0
    for (const [index, wrap] of tables.entries()) {
      const [all, drawn] = await wrap.evaluate((el) => [Number(el.dataset.rows), Number(el.dataset.shown)])
      // Only a table drawn whole can be compared row for row with its file.
      if (all !== drawn) continue
      // A chart's table is folded away behind its own <details> - and it is
      // exactly the table the first review found the defect in, so it is
      // opened rather than skipped.
      await wrap.evaluate((el) => el.closest('details')?.setAttribute('open', ''))
      const button = await wrap.$('.table-foot button.take.copy')
      if (!(await button.isVisible())) continue
      await button.click()
      await page.waitForFunction(
        (i) =>
          document.querySelectorAll('#root main .table-wrap')[i].querySelector('.take-said')?.textContent.length > 0,
        index,
        { timeout: 10000 },
      )
      const copied = (await page.evaluate(() => navigator.clipboard.readText()))
        .split('\n')
        .map((line) => line.split('\t'))
      const seen = await wrap.evaluate((el) => ({
        headers: [...el.querySelectorAll('thead th')].map((h) => h.textContent.replace(/[▲▼]/g, '').trim()),
        rows: [...el.querySelectorAll('tbody tr')].map((tr) =>
          [...tr.children].map((cell) => cell.textContent.trim()),
        ),
      }))
      for (const [column, header] of seen.headers.entries()) {
        const inFile = copied[0].indexOf(header)
        if (inFile === -1) continue
        for (const [row, cells] of seen.rows.entries()) {
          const drawnCell = cells[column] ?? ''
          const written = copied[row + 1]?.[inFile] ?? ''
          // Silent unless it is wrong: one check per cell would be a
          // thousand lines of green. The count below is the passing check.
          if (written === '—' && drawnCell !== '—') {
            truthy(
              false,
              `table ${index + 1}, ${header}, row ${row + 1}: the page shows "${drawnCell}" and the file says not established`,
            )
          }
          compared += 1
        }
      }
    }
    truthy(compared > 200, `every cell of every whole table on a driver page agrees about what is missing — ${compared} compared`)

    // The console's result is a table like any other, and the one the item
    // named first: someone who can write SQL had Run and nothing else.
    await go('/data/sql', 'SQL console')
    const result = await page.$eval('#root main .table-wrap', (el) => Number(el.dataset.rows))
    const consoleLabels = await page.$$eval('#root main .table-foot button.take', (buttons) =>
      buttons.map((b) => b.textContent.trim().replace(/\s+/g, ' ')),
    )
    is(
      consoleLabels.join(' · '),
      'Copy as TSV · Download as CSV',
      'a table with nothing hidden does not claim a count it does not need',
    )
    await page.click('#root main .table-foot button.take.copy')
    await page.waitForFunction(
      () => document.querySelector('#root main .take-said')?.textContent.includes('Copied'),
      null,
      { timeout: 10000 },
    )
    const query = (await page.evaluate(() => navigator.clipboard.readText())).split('\n')
    is(query.length, result + 1, 'the console result comes away whole')
    is(query[0], 'Full name\tPole to win', 'with the headers the console gave it')
  })

  // ------------------------------------------------------ addressable state

  /*
   * IA-08. Every register answered to component state alone: a reader who
   * found the champions, sorted them and expanded the table could send that
   * to nobody, cite none of it, and lose all of it by opening one driver.
   *
   * The two halves of the claim are both here. An address REPRODUCES a view:
   * the same route with the same parameters gives the same rows. And a view
   * SURVIVES: the register comes back from the page the reader opened out of
   * it, which is the Back press at the end and the acceptance test this was
   * written against.
   */
  await section('Registers in the address bar', async () => {
    const chips = '[role="group"][aria-label="Filter drivers by kind"]'
    const query = () => new URL(page.url()).searchParams

    await page.goto(`${BASE}/drivers`, { waitUntil: 'domcontentloaded' })
    await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
    await settle()
    const everyone = (await tableRows())[0]
    is(page.url(), `${BASE}/drivers`, 'an untouched register carries no parameters')

    await page.click(`${chips} button:text-is("Champions")`)
    await page.waitForFunction((was) => Number(document.querySelector('#root main .table-wrap')?.dataset.rows) !== was, everyone, { timeout: 10000 })
    is(query().get('kind'), 'champions', 'a chip writes itself into the address')
    const champions = (await tableRows())[0]
    truthy(champions > 0 && champions < everyone, `and the register filtered to ${champions} of ${everyone}`)

    // A column header is the other half of what a reader arranges, and the
    // direction with it: a first season ascending is not one descending. The
    // first click takes the column at the direction that column opens in,
    // which is the table's own and so is not written down; the second turns
    // it round, which is. Seasons is the fourth column, after Born (AF-193).
    const topCell = () => page.$eval('#root main tbody tr td:nth-child(4)', (node) => node.textContent.trim())
    await page.click('#root main th:nth-child(4) button')
    await page.waitForFunction(() => new URL(window.location.href).searchParams.has('sort'), null, { timeout: 10000 })
    await settle()
    const descending = await topCell()
    await page.click('#root main th:nth-child(4) button')
    await page.waitForFunction(() => new URL(window.location.href).searchParams.get('dir') === 'asc', null, { timeout: 10000 })
    await settle()
    const sorted = await topCell()
    const address = page.url()
    truthy(sorted !== descending, `turning the column round reorders the table — ${descending} then ${sorted}`)
    is(query().get('dir'), 'asc', `and the direction is in the address — ${address.slice(BASE.length)}`)

    // The whole of it, from a cold start: this is the link a reader sends.
    await page.goto(address, { waitUntil: 'domcontentloaded' })
    await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
    await settle()
    is((await tableRows())[0], champions, 'the address alone reproduces the filtered register')
    is(
      await page.$eval('#root main tbody tr td:nth-child(4)', (node) => node.textContent.trim()),
      sorted,
      'sorted the same way',
    )
    is(
      await page.$eval(`${chips} button[aria-pressed="true"]`, (node) => node.textContent.trim()),
      'Champions',
      'with the chip that did it reading as pressed',
    )

    // The acceptance test. Open a driver out of the register and come back.
    await page.click('#root main tbody tr :is(td, th) a')
    await page.waitForFunction(() => window.location.pathname.startsWith('/drivers/'), null, { timeout: 20000 })
    await page.goBack()
    await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
    await settle()
    is(page.url(), address, 'Back returns to the register as it was left')
    is((await tableRows())[0], champions, 'with the filter still applied')

    // IX-40. The search box wrote the address on every keystroke, and each
    // write is a history.replaceState, which Safari throttles and then
    // refuses with a SecurityError. It writes once typing pauses, and at once
    // when the reader leaves the box, so a term typed just before opening a
    // row is still in the entry Back returns to. Counted at the browser's own
    // history object, which is what the router writes through.
    await page.evaluate(() => {
      window.__replaced = 0
      const replace = history.replaceState.bind(history)
      history.replaceState = (...args) => {
        window.__replaced += 1
        return replace(...args)
      }
    })
    await page.type('input[type="search"]', 'hill', { delay: 40 })
    is(await page.$eval('input[type="search"]', (node) => node.value), 'hill', 'the search box shows each key as it is typed')
    await page.waitForFunction(() => new URL(window.location.href).searchParams.get('q') === 'hill', null, { timeout: 10000 })
    is(await page.evaluate(() => window.__replaced), 1, 'and writes the address once, when typing pauses, not once a key')
    await page.type('input[type="search"]', 'x')
    await page.keyboard.press('Tab')
    is(
      await page.evaluate(() => new URL(window.location.href).searchParams.get('q')),
      'hillx',
      'leaving the box writes what it holds without waiting for the pause',
    )

    // A parameter is typed by hand as often as it is clicked, and a register
    // filtered to nothing by a value no row carries — while the select beside
    // it read "Every nationality" — would be the control and the table
    // disagreeing about what had been asked.
    await page.goto(`${BASE}/drivers?nationality=Ruritania&kind=not-a-kind`, { waitUntil: 'domcontentloaded' })
    await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
    await settle()
    is((await tableRows())[0], everyone, 'a value the register does not hold is ignored, not filtered on')

    // The same rule for the sort, which is a column and not a string. The
    // race index renders its header unsortable — the query's order, run
    // first and newest first, is the order the page means — so a sort named
    // in the address there would be an order no control expresses and none
    // can undo, announced by an aria-sort on a header with no button in it.
    const firstRace = async (address) => {
      await page.goto(`${BASE}${address}`, { waitUntil: 'domcontentloaded' })
      await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
      await settle()
      return page.$eval('#root main tbody tr', (node) => node.textContent.trim())
    }
    const ordered = await firstRace('/races')
    is(await firstRace('/races?sort=year&dir=asc'), ordered, 'a table that does not sort ignores a sort in the address')
    is(await page.$$eval('#root main th[aria-sort]', (nodes) => nodes.length), 0, 'and announces none')

    // A key no header offers is not a reason to throw the register's own
    // opening sort away: the arrow and the aria-sort stay where they were.
    await page.goto(`${BASE}/circuits?sort=not-a-column`, { waitUntil: 'domcontentloaded' })
    await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
    await settle()
    is(
      await page.$eval('#root main th[aria-sort]', (node) => node.getAttribute('aria-sort')),
      'descending',
      'and a sort the header does not offer falls back to the one the register opens on',
    )

    /*
     * IA-23. The columns are the third thing a reader arranges, and the
     * address holds them for the same reason it holds the other two. A
     * column taken out comes out of the address again when it is put back;
     * an optional one is there to be asked for; and the default is absent.
     */
    const heads = () =>
      page.$$eval('#root main .table-wrap', (wraps) =>
        [...(wraps.find((w) => !w.closest('figure.figure'))?.querySelectorAll('thead th') ?? [])].map((th) =>
          th.textContent.replace(/[▲▼]/g, '').trim(),
        ),
      )
    const box = (label) => `#root main details.columns label:has-text("${label}") input`
    // The address is written first and the table redrawn after it, so each
    // step waits for the header it expects, not for the address.
    const headed = (label, present) =>
      page.waitForFunction(
        ([label, present]) => {
          const wrap = [...document.querySelectorAll('#root main .table-wrap')].find((w) => !w.closest('figure.figure'))
          const has = [...(wrap?.querySelectorAll('thead th') ?? [])].some((th) => th.textContent.trim() === label)
          return has === present
        },
        [label, present],
        { timeout: 10000 },
      )
    await page.goto(`${BASE}/constructors`, { waitUntil: 'domcontentloaded' })
    await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
    await settle()
    const opening = await heads()
    truthy(!opening.includes('Base'), `a register opens without its optional columns — ${opening.join(', ')}`)
    await page.click('#root main details.columns > summary')
    // A click, not check(): the box is the address's to set, and it turns
    // when the address has, a render later than check() looks.
    await page.click(box('Base'))
    await headed('Base', true)
    const withBase = await heads()
    is(withBase.length, opening.length + 1, `asking for one adds it — ${query().get('cols')}`)
    is(withBase[withBase.indexOf('Country') + 1], 'Base', 'in the place the register declares it')
    await page.click(box('Designs'))
    await headed('Designs', false)
    const chosen = page.url()
    truthy(!(await heads()).includes('Designs'), 'and a default one can be taken out')
    await page.goto(chosen, { waitUntil: 'domcontentloaded' })
    await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
    await settle()
    is((await heads()).join(' | '), withBase.filter((h) => h !== 'Designs').join(' | '), 'the address alone reproduces the columns')
    truthy(await page.isDisabled('#root main details.columns label.is-fixed input'), 'the column that names the row is not offered')
    await page.click('#root main details.columns > summary')
    await page.click('#root main details.columns button.columns-reset')
    await headed('Designs', true)
    is(query().get('cols'), null, 'the reset takes the parameter out of the address')
    is((await heads()).join(' | '), opening.join(' | '), 'and the default columns are one press away')
    // The same stranger rule as a filter's: a parameter naming nothing the
    // register has is the default, not an empty grid.
    await page.goto(`${BASE}/constructors?cols=not-a-column`, { waitUntil: 'domcontentloaded' })
    await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
    await settle()
    is((await heads()).join(' | '), opening.join(' | '), 'columns the register does not have are ignored')

    /*
     * IX-41. An expansion the reader made can be put away again, by the same
     * control, and the address forgets it: a link with `?all=1` on it was
     * 1,125 rows with only the address bar to get out of them.
     */
    await page.goto(`${BASE}/races`, { waitUntil: 'domcontentloaded' })
    await page.waitForSelector('#root main tbody tr', { timeout: 20000 })
    await settle()
    const seeded = await page.$eval('#root main .table-wrap', (node) => Number(node.dataset.shown))
    const says = (start) =>
      page.waitForFunction(
        (start) => document.querySelector('#root main .table-foot button.more')?.textContent.trim().startsWith(start),
        start,
        { timeout: 20000 },
      )
    await page.click('#root main .table-foot button.more')
    await says('Show the first')
    is(query().get('all'), '1', 'the expansion is in the address')
    is(
      await page.$eval('#root main .table-foot button.more', (node) => node.textContent.trim()),
      `Show the first ${seeded}`,
      'an expanded table offers the way back, in the same control',
    )
    await page.click('#root main .table-foot button.more')
    await says('Show the remaining')
    is(query().get('all'), null, 'and putting it away takes it out again')
    is(await page.$eval('#root main .table-wrap', (node) => Number(node.dataset.shown)), seeded, `and pressing it shows ${seeded} again`)
    truthy(
      await page.evaluate(() => document.activeElement?.matches('.table-foot button.more')),
      'with focus still on the control that did it',
    )

  })

  // ---------------------------------------------------------------- search

  await section('Search', async () => {
    await openPalette(page)
    await page.fill('.palette input', 'rindt')
    // The index is one query on first open, so the list can show "no match" for a
    // frame before it lands. Wait for a real hit rather than for any row.
    await page.waitForSelector('#palette-results li a[href^="/drivers/"]', { timeout: 10000 })
    const first = await page.$eval('#palette-results li a', (node) => node.getAttribute('href'))
    is(first, '/drivers/rindt', 'search finds a driver by name')
    // AX-02: the highlighted row is one a screen reader can follow. The field
    // is a combobox pointing into a listbox at the option drawn as active.
    const combo = await page.$eval('.palette input', (field) => {
      const row = document.getElementById(field.getAttribute('aria-activedescendant') ?? '')
      return {
        role: field.getAttribute('role'),
        expanded: field.getAttribute('aria-expanded'),
        list: document.getElementById(field.getAttribute('aria-controls') ?? '')?.getAttribute('role'),
        row: row && [row.getAttribute('role'), row.getAttribute('aria-selected'), row.dataset.active].join(' '),
        tabbable: [...document.querySelectorAll('.palette a')].filter((a) => a.tabIndex >= 0).length,
      }
    })
    is(
      `${combo.role} ${combo.expanded} ${combo.list}`,
      'combobox true listbox',
      'the search field is an expanded combobox controlling a listbox',
    )
    is(combo.row, 'option true true', 'and names the highlighted row as its active descendant')
    is(combo.tabbable, 0, 'and is the palette\'s only tab stop: the result links are out of the tab order')
    await page.click('#palette-results li a')
    // Wait for what that click started. A section that leaves its own
    // navigation in flight hands the next one a page mid-commit, which is
    // where the key above used to be swallowed (AF-61).
    await page.waitForFunction(() => document.querySelector('#root main h1')?.textContent.includes('Rindt'), null, {
      timeout: 20000,
    })

  })

  // The winningest driver of a shared surname comes first: "schumacher" used
  // to offer Ralf, on six wins, above Michael on ninety-one, because the only
  // tie-break was the length of the name.
  await section('Search  (prominence)', async () => {
    // The page this section ends on is Rindt's, which it asserts is still
    // behind the palette once Escape closes it. The section before leaves
    // that page open, but --only can run this one alone, so it goes there
    // itself rather than assert a page it never opened (CR-30).
    await go('/drivers/rindt', 'Rindt')
    // Whatever has focus at the press that opens the palette, read in the
    // capture phase so it is taken before App.jsx's listener acts on the key.
    await page.evaluate(() => {
      const note = (event) => {
        if (event.key.toLowerCase() !== 'k' || !(event.ctrlKey || event.metaKey)) return
        window.__paletteOpener = document.activeElement
        window.removeEventListener('keydown', note, true)
      }
      window.addEventListener('keydown', note, true)
    })
    await openPalette(page)
    await page.fill('.palette input', 'schumacher')
    await page.waitForSelector('#palette-results li a[href^="/drivers/"]', { timeout: 10000 })
    is(
      await page.$eval('#palette-results li a', (node) => node.getAttribute('href')),
      `/drivers/${one(`SELECT id FROM drivers WHERE lower(full_name) LIKE '%schumacher%' ORDER BY wins DESC LIMIT 1`)}`,
      'the winningest Schumacher is first',
    )
    // AX-02: a modal the keyboard cannot leave except by closing it.
    const inField = () => page.evaluate(() => document.activeElement === document.querySelector('.palette input'))
    await page.keyboard.press('Shift+Tab')
    truthy(await inField(), 'Shift+Tab does not leave the palette for the page behind it')
    await page.keyboard.press('Tab')
    truthy(await inField(), 'nor does Tab')
    // CR-58 (#687): the pointer is left standing where the first result
    // renders by the section before, and the browser's hover update for a
    // row appearing under a still cursor used to snap the key's highlight
    // back to it - intermittently, as the two raced. Made certain here: the
    // pointer rests on row 0, the key moves the highlight, and a hover event
    // with no movement in it, the kind the browser sends, must not move it
    // back.
    const firstRow = await page.$eval('#palette-results li a', (a) => {
      const r = a.getBoundingClientRect()
      return { x: r.x + r.width / 2, y: r.y + r.height / 2 }
    })
    await page.mouse.move(firstRow.x, firstRow.y)
    await page.keyboard.press('ArrowDown')
    await page.$eval('#palette-results li a', (a) => {
      a.dispatchEvent(new MouseEvent('mouseover', { bubbles: true, movementX: 0, movementY: 0 }))
      a.dispatchEvent(new MouseEvent('mousemove', { bubbles: true, movementX: 0, movementY: 0 }))
    })
    await page.waitForTimeout(150)
    is(
      await page.$eval('.palette input', (field) => field.getAttribute('aria-activedescendant')),
      'palette-option-1',
      'an arrow key moves the active descendant with the highlight, and a still pointer does not take it back',
    )
    // And the other half (review of #710): a pointer that really moves onto
    // another row does take the highlight, so a guard that dropped hover
    // altogether cannot pass the check above alone.
    // Row 2: not row 0, where the pointer already rests, nor row 1, which
    // the key has just highlighted - so the search has to find three.
    atLeast(await page.$$eval('#palette-results li a', (rows) => rows.length), 3, 'the search finds three rows to move between')
    const target = await page.$$eval('#palette-results li a', (rows) => {
      const r = rows[2].getBoundingClientRect()
      return { i: 2, x: r.x + r.width / 2, y: r.y + r.height / 2 }
    })
    await page.mouse.move(target.x, target.y, { steps: 5 })
    is(
      await page.$eval('.palette input', (field) => field.getAttribute('aria-activedescendant')),
      `palette-option-${target.i}`,
      'and a pointer that moves onto another row takes the highlight',
    )
    await page.keyboard.press('ArrowUp')
    // Escape is the one way out of the palette that needs no pointer, and the
    // only modal on the site. The route-change close (AF-60) is asserted in the
    // landing section; this is the keyboard one, and it is here rather than
    // there because the palette is already open at this point.
    await page.keyboard.press('Escape')
    truthy(
      await page
        .waitForFunction(() => !document.querySelector('.palette'), null, { timeout: 5000 })
        .then(() => true)
        .catch(() => false),
      'Escape dismisses the palette',
    )
    truthy(
      await page.evaluate(() => {
        const now = document.activeElement
        const was = window.__paletteOpener
        return now !== document.body && (now === was || (was === document.body && now === document.getElementById('main')))
      }),
      'and hands focus back to where it was when the palette opened, not to <body>',
    )
    await page.waitForFunction(() => document.querySelector('#root main h1')?.textContent.includes('Rindt'), null, {
      timeout: 10000,
    })
    pass('revealing the page behind it')
    // AX-15: a single printable key with no modifier and no way to turn it
    // off is a shortcut speech input sets off by accident. It opens nothing.
    await page.keyboard.press('/')
    truthy(
      await page
        .waitForSelector('.palette', { timeout: 750 })
        .then(() => false)
        .catch(() => true),
      'a bare `/` does not open search: Ctrl or Cmd+K is the only key that does',
    )

  })

  // CR-145: an index that fails to load must not leave the palette empty for
  // the session. The first index query is swapped for one SQLite refuses, on
  // a tab of its own because the shared one has the index already; the
  // palette then has nothing to find, and the next opening asks again.
  await section('Search  (an index that failed to load: CR-145)', async () => {
    const context = await browser.newContext({ locale: 'en-GB' })
    const tab = await context.newPage()
    await tab.goto(`${BASE}/drivers/rindt`, { waitUntil: 'load' })
    await tab.waitForSelector('#root main h1', { timeout: 60000 })
    await tab.evaluate(() => {
      window.__indexQueries = 0
      const post = Worker.prototype.postMessage
      Worker.prototype.postMessage = function (message, ...rest) {
        if (!message?.payload?.sql?.includes("SELECT 'Driver' AS kind")) return post.call(this, message, ...rest)
        window.__indexQueries += 1
        const sql = window.__indexQueries === 1 ? 'SELECT * FROM no_such_table' : message.payload.sql
        return post.call(this, { ...message, payload: { ...message.payload, sql } }, ...rest)
      }
    })
    const driver = '#palette-results li a[href="/drivers/rindt"]'
    await openPalette(tab)
    await tab.fill('.palette input', 'rindt')
    await tab.waitForFunction(() => document.querySelector('.palette-status')?.textContent.includes('No match'), null, { timeout: 10000 })
    is(
      `${await tab.evaluate(() => window.__indexQueries)} ${await tab.locator(driver).count()}`,
      '1 0',
      'the first index query failed, and the palette finds no driver',
    )
    await tab.keyboard.press('Escape')
    // PM-101: the reopened palette used to arrive holding the last search and
    // clear itself a moment later, taking with it a term filled in between:
    // three red builds on the check below. So what the field holds is read as
    // it is put on the page, before a later render can empty it.
    await tab.evaluate(() => {
      window.__reopenedWith = null
      const watch = new MutationObserver(() => {
        const field = document.querySelector('.palette input')
        if (!field) return
        window.__reopenedWith = JSON.stringify(field.value)
        watch.disconnect()
      })
      watch.observe(document.body, { subtree: true, childList: true })
    })
    await openPalette(tab)
    is(await tab.evaluate(() => window.__reopenedWith), '""', 'opened again, the field is empty from the moment it appears')
    await tab.fill('.palette input', 'rindt')
    truthy(
      await tab
        .waitForSelector(driver, { timeout: 10000 })
        .then(() => true)
        .catch(() => false),
      'opened again, the palette loads its index and finds him',
    )
    is(await tab.evaluate(() => window.__indexQueries), 2, 'by asking a second time')
    await context.close()
  })

  // IA-20: the searches that used to return nothing. A model number typed
  // with the wrong separator, a name one letter out, a question, and a term
  // nothing answers - which now hands the reader somewhere to go.
  await section('Search  (questions and near spellings)', async () => {
    const hrefs = () => page.$$eval('#palette-results li a', (nodes) => nodes.map((node) => node.getAttribute('href')))
    const status = () => page.$eval('.palette-status', (node) => node.textContent)
    const settle = (test, arg = null) =>
      page.waitForFunction(test, arg, { timeout: 10000 }).then(
        () => true,
        () => false,
      )
    await openPalette(page)
    await page.fill('.palette input', 'mp4-4')
    const mp44 = `/cars/${one("SELECT id FROM chassis WHERE full_name = 'McLaren MP4/4'")}`
    truthy(
      await settle((want) => document.querySelector('#palette-results li a')?.getAttribute('href') === want, mp44),
      `"mp4-4" finds the McLaren MP4/4 at ${mp44}`,
    )
    await page.fill('.palette input', 'schumaker')
    truthy(
      await settle(() => document.querySelector('.palette-status')?.textContent.includes('Did you mean')),
      'a name two letters out is answered with "Did you mean"',
    )
    is(
      (await hrefs())[0],
      `/drivers/${one(`SELECT id FROM drivers WHERE lower(full_name) LIKE '%schumacher%' ORDER BY wins DESC LIMIT 1`)}`,
      'and the winningest Schumacher first',
    )
    // IA-01: a Grand Prix opens its own page, ahead of its editions.
    await page.fill('.palette input', 'british grand prix')
    truthy(
      await settle(() => document.querySelector('#palette-results li a')?.getAttribute('href') === '/grands-prix/british'),
      '"british grand prix" opens the event, ahead of its editions',
    )
    await page.fill('.palette input', 'qzxvq')
    truthy(await settle(() => document.querySelector('.palette-status')?.textContent.includes('No match')), 'a term nothing answers says so')
    const exits = await hrefs()
    truthy(
      exits.length === 2 && exits[0].startsWith('/data/sql?q=') && exits[1] === '/records',
      'and offers the console and the records as options the arrow keys reach',
    )
    truthy((await status()).includes('Two places'), 'naming them as the places to look instead')
    // A question is answered by running it: Enter on the first row opens the
    // console with the statement, and the console runs it.
    await page.fill('.palette input', 'who has taken the most pole positions')
    await settle(() => document.querySelector('#palette-results li a')?.getAttribute('href')?.startsWith('/data/sql'))
    await page.keyboard.press('Enter')
    const polesLeader = one('SELECT full_name FROM v_poles_by_driver ORDER BY poles DESC LIMIT 1')
    truthy(
      await page
        .waitForFunction((want) => document.querySelector('#root main tbody td')?.textContent === want, polesLeader, { timeout: 20000 })
        .then(
          () => true,
          () => false,
        ),
      `a question opens the console, which runs it: ${polesLeader} leads`,
    )
    is(
      await page.$$eval('#root main button.example', (nodes) => nodes.length),
      EXAMPLES.length,
      'and the console offers every question in the library that is a query',
    )
    // From the console itself, to the question it opens on: only the query
    // string moves, to nothing. The editor must show what runs, and what the
    // reader had typed and not run is offered back (review of #617).
    await page.fill('textarea.sql', 'SELECT 5 AS typed')
    // Ctrl+K from inside a field is the field's; the reader leaves it first.
    await page.evaluate(() => document.activeElement?.blur())
    await openPalette(page)
    await page.fill('.palette input', 'who has led a race from pole most often')
    await settle(() => document.querySelector('#palette-results li a')?.getAttribute('href') === '/data/sql')
    await page.keyboard.press('Enter')
    truthy(
      await settle(() => document.querySelector('textarea.sql')?.value.includes('pole_to_win')),
      'a question picked on the console puts its statement in the editor',
    )
    truthy(
      await settle(() => document.querySelector('button.linklike')?.textContent.includes('Restore')),
      'and offers back what had been typed',
    )
  })

  // -------------------------------------------------------------- 404 route

  await section('Missing routes', async () => {
    await go('/drivers/not-a-driver', 'No such driver')
    pass('an unknown driver is refused rather than rendered blank')
    await go('/nowhere', 'No such page')
    pass('an unknown route is refused')

    // ----------------------------------------------------------------- shapes

    /*
     * One page of every SHAPE the data comes in.
     *
     * This section exists because of what happened without it. The sprint table
     * on a race page had been broken since it was added -- it passed a string
     * where DataTable calls a function, and it called result() on a bare status
     * string -- and every sprint weekend since 2021 rendered a blank page.
     * Thirty races. Nothing caught it, because the two races this test opened
     * were a 1976 grand prix and a 1955 shared drive, and neither had a sprint.
     *
     * A page is not one page. It is a template over rows that vary in ways the
     * developer did not have in front of them: a pit-lane start with no grid
     * number, a field where half the entries did not qualify, a race that has
     * not been run, a driver nobody has totals for. The routes below are chosen
     * BY QUERY rather than written down, so the coverage follows the data rather
     * than going stale beside it -- and each is asserted only to render and to
     * log nothing, because the point is the shapes, not the numbers.
     */
  })

  await section('Shapes', async () => {

    const shapes = [
      ['a sprint weekend',
       `SELECT '/races/' || year || '/' || round FROM races
       WHERE sprint = 1 AND status = 'completed' ORDER BY year DESC LIMIT 1`],
      ['a race somebody started from the pit lane',
       `SELECT '/races/' || r.year || '/' || r.round FROM races r
        JOIN race_entries e ON e.race_id = r.id
       WHERE e.grid_text = 'PL' LIMIT 1`],
      ['a race most of the field failed to qualify for',
       `SELECT '/races/' || r.year || '/' || r.round FROM races r
        JOIN race_entries e ON e.race_id = r.id
       WHERE e.position_text = 'DNQ'
       GROUP BY r.id ORDER BY COUNT(*) DESC LIMIT 1`],
      ['the Indianapolis 500, which shares nothing with the rest',
       `SELECT '/races/' || year || '/' || round FROM races
       WHERE name_used LIKE '%Indianapolis%' LIMIT 1`],
      ['a race that has not been run',
       `SELECT '/races/' || year || '/' || round FROM races
       WHERE status = 'scheduled' ORDER BY round LIMIT 1`],
      ['the race with the most pit stops held for it',
       `SELECT '/races/' || r.year || '/' || r.round FROM races r
        JOIN pit_stops p ON p.race_id = r.id
       GROUP BY r.id ORDER BY COUNT(*) DESC LIMIT 1`],
      ['a driver who never won',
       `SELECT '/drivers/' || id FROM drivers
       WHERE COALESCE(wins, 0) = 0 ORDER BY COALESCE(entries, 0) DESC LIMIT 1`],
      ['a driver nobody has career totals for',
       `SELECT '/drivers/' || id FROM drivers
       WHERE starts IS NULL AND career_points IS NULL LIMIT 1`],
      ['a constructor that never won',
       `SELECT '/constructors/' || id FROM constructors
       WHERE COALESCE(wins, 0) = 0 ORDER BY COALESCE(entries, 0) DESC LIMIT 1`],
      ['a circuit that held one grand prix',
       `SELECT '/circuits/' || id FROM circuits WHERE gp_count = 1 LIMIT 1`],
      // The centrelines moved to f1-geometry.db when the ODbL split landed, so
      // main.circuit_geometry is empty by design. Without the overlay there is
      // no traced circuit to visit and the shape is dropped rather than failed.
      ...(hasGeometry
        ? [['a circuit with a traced centreline',
            `SELECT '/circuits/' || circuit_id FROM geo.circuit_geometry LIMIT 1`]]
        : []),
      ['the car with the most wins',
       `SELECT '/cars/' || id FROM cars ORDER BY COALESCE(wins, 0) DESC LIMIT 1`],
      ['the first season',
       `SELECT '/seasons/' || MIN(year) FROM seasons`],
      ['the season in progress',
       `SELECT '/seasons/' || MAX(year) FROM races WHERE status = 'completed'`],
      ['a season announced and not yet run',
       `SELECT '/seasons/' || MIN(year) FROM seasons s
          WHERE NOT EXISTS (SELECT 1 FROM races r
                             WHERE r.year = s.year AND r.status = 'completed')`],
    ]

    /* A shape with no matching row is a gap in the coverage, not a pass — but it
       must not take the runner down, which is what `one` does on an empty result. */
    const maybe = (sql) => {
      const row = db.prepare(sql).get()
      return row ? Object.values(row)[0] : null
    }

    for (const [what, sql] of shapes) {
      const route = maybe(sql)
      if (!route) {
        fail(`${what}: no row in the database matches, so the shape went untested`)
        continue
      }
      const before = consoleErrors.filter(siteError).length
      try {
        await go(route)
        // A page that threw during render leaves the heading and nothing under
        // it, so "did it render" is asked of the body rather than the title.
        //
        // Waited for rather than sampled. The question is whether the page ever
        // renders, and reading the count at one instant asks whether it had
        // rendered YET — which is the same thing only while nothing is slow.
        // /drivers/moss came back with 0 blocks once on CI and never here, on
        // this commit or under a loaded machine. A page that genuinely renders
        // nothing still fails, three seconds later.
        await page
          .waitForFunction(
            () => document.querySelectorAll('#root main section, #root main .stats').length > 0,
            null,
            { timeout: 3000 },
          )
          .catch(() => {})
        const filled = await page.$$eval('#root main section, #root main .stats', (n) => n.length)
        // A page whose DATABASE failed to load is still caught, and by the
        // stronger assertion: it renders no blocks at all.
        const errors = consoleErrors.filter(siteError).slice(before)
        if (filled > 0 && errors.length === 0) pass(`${what} — ${route}`)
        else fail(`${what} — ${route}: ${filled} blocks, ${errors.length} new error(s) ${JSON.stringify(errors)}`)
      } catch (error) {
        fail(`${what} — ${route}: ${String(error.message).split('\n')[0]}`)
      }
    }

    // ------------------------------------------------------------ prerendering

    /*
     * The static pages are the whole reason this site has URLs a crawler can
     * fetch, and they are written by a script that never runs in a browser. So
     * they are checked the way a crawler would meet them: a fresh page load at a
     * deep path, and the same path again with JavaScript turned off entirely.
     *
     * The counts are read out of f1.db so these stay honest as the data grows.
     */
  })

  await section('Prerendering', async () => {

    const deep = await browser.newPage({ viewport: { width: 1280, height: 900 } })
    await deep.goto(`${BASE}/drivers/hamilton`, { waitUntil: 'domcontentloaded' })
    is(await deep.title(), 'Sir Lewis Hamilton — Lap Ledger', 'a deep link has its own title')
    is(
      await deep.$eval('link[rel=canonical]', (node) => new URL(node.href).pathname),
      '/drivers/hamilton',
      'and its own canonical URL',
    )
    truthy(
      JSON.parse(await deep.$eval('script[type="application/ld+json"]', (n) => n.textContent))['@type'] === 'Person',
      'and describes itself to a search engine as a Person',
    )

    // DA-21. The dataset's markup names each table that holds a row about the
    // sport: none that ships empty, and none that describes the database.
    const about = await browser.newPage()
    await about.goto(`${BASE}/data`, { waitUntil: 'domcontentloaded' })
    const measures = JSON.parse(
      await about.$eval('script[type="application/ld+json"]', (n) => n.textContent),
    ).variableMeasured
    await about.close()
    is(
      measures.length,
      count("SELECT COUNT(*) FROM data_dictionary WHERE kind = 'table' AND position = 0") -
        ['laps', 'stints', 'race_timing', 'race_control_messages', 'circuit_geometry'].length -
        ['meta', 'provenance', 'source_authorities', 'source_registry', 'source_patterns', 'table_provenance',
          'column_origin', 'checks', 'data_dictionary', 'circuit_types'].length,
      '/data: the dataset markup names every table that holds rows about the sport',
    )
    is(
      measures.find((m) => m.name === 'qualifying')?.description,
      one("SELECT grain FROM data_dictionary WHERE tbl = 'qualifying' AND position = 0"),
      '/data: and says what one row of each is',
    )

    /*
     * AF-01. The block every one of the 1,196 race pages emits had no test at
     * all, which is how it went a year without the two properties Search
     * Console asks for. Read off f1.db so the dates cannot be asserted against
     * themselves, and on a round with no timetable held for it, where the day
     * the markup states is `date_iso` itself - eventDay()'s derivation of a
     * circuit's own day is units.mjs's to check, against Las Vegas.
     */
    const marked = one(
      `SELECT r.year || '/' || r.round || '|' || r.date_iso FROM races r
        JOIN race_results rr ON rr.id = r.id
        LEFT JOIN sessions s ON s.race_id = r.id
       WHERE r.date_iso IS NOT NULL AND rr.winner_id IS NOT NULL AND s.id IS NULL
       ORDER BY r.year DESC, r.round DESC LIMIT 1`,
    )
    const [markedRoute, markedDate] = String(marked).split('|')
    const markup = await (await fetch(`${BASE}/races/${markedRoute}`)).text()
    const event = JSON.parse(
      markup.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)?.[1] ?? '{}',
    )
    is(event['@type'], 'SportsEvent', `a race page describes itself as a SportsEvent — /races/${markedRoute}`)
    is(event.startDate, markedDate, 'and starts on the date the database holds')
    is(event.endDate, markedDate, 'and ends on it — a grand prix is a one-day event')
    is(event.eventStatus, 'https://schema.org/EventScheduled', 'and carries the one status this calendar has')
    truthy(
      event.performer === undefined && event.offers === undefined,
      'and sells nobody a ticket: `performer` and `offers` are declined, not invented',
    )
    // The handover: the static block is what a reader sees first, and it must be
    // gone once the app can answer for itself — otherwise the page renders twice.
    await deep.waitForSelector('#root main h1', { timeout: 60000 })
    await deep.waitForFunction(() => !document.getElementById('prerendered'), null, { timeout: 20000 })
    pass('the static page is handed over to the app once the database is open')

    /*
     * IA-04. prerender.js writes the title and the canonical on every page and
     * nothing in the app used to write them again, so this assertion existed
     * for the cold load alone and passed while every in-app navigation was
     * wrong: the tab, the bookmark, the history entry and the screen reader all
     * still named the page the reader LANDED on.
     *
     * Asserted as an invariant — the document is named whatever the h1 says —
     * rather than against a driver's name, which is the hardcoded-figure habit
     * PD-07 and PD-03 exist to undo.
     */
    await deep.evaluate(() => {
      window.history.pushState({}, '', '/drivers/moss')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await deep.waitForFunction(
      () => {
        // An absent h1 is the gap mid-transition, not the new page: `?.` makes
        // the negation vacuously true and the wait returns before Moss renders.
        const h1 = document.querySelector('#root main h1')
        return Boolean(h1) && !h1.textContent.includes('Hamilton')
      },
      null,
      { timeout: 20000 },
    )
    const renamed = await deep.$eval('#root main h1', (n) => n.textContent.trim())
    is(await deep.title(), `${renamed} — Lap Ledger`, 'an in-app navigation renames the document')
    is(
      await deep.$eval('link[rel=canonical]', (node) => new URL(node.href).pathname),
      '/drivers/moss',
      'and repoints the canonical at the page actually being read',
    )

    await deep.close()

    // The old addresses, cold. prerender.js writes a redirecting page at each
    // rather than leaving a 404 where a bookmark or a citation used to resolve;
    // it names the new address canonical and carries the query across.
    const movedStatic = readFileSync(join(web, 'dist', 'reference', 'quality', 'index.html'), 'utf8')
    truthy(
      /http-equiv="refresh"[^>]*url=\/data\/quality/.test(movedStatic) &&
        /<link rel="canonical" href="[^"]*\/data\/quality"/.test(movedStatic),
      'dist/reference/quality/index.html sends the reader to /data/quality and names it canonical',
    )
    truthy(movedStatic.includes('name="robots" content="noindex"'), 'and asks not to be indexed itself')
    // IA-25: the eras' old address, which the car pages and onward bands
    // linked until the eras became a section.
    const erasMoved = readFileSync(join(web, 'dist', 'reference', 'eras', 'index.html'), 'utf8')
    truthy(
      /http-equiv="refresh"[^>]*url=\/eras"/.test(erasMoved) && /<link rel="canonical" href="[^"]*\/eras"/.test(erasMoved),
      'dist/reference/eras/index.html sends the reader to /eras and names it canonical',
    )
    const moved = await browser.newPage()
    await moved.goto(`${BASE}/reference/sql?q=SELECT%207%20AS%20n`, { waitUntil: 'domcontentloaded' })
    await moved.waitForFunction(
      () => location.pathname === '/data/sql' && new URLSearchParams(location.search).get('q') === 'SELECT 7 AS n',
      null,
      { timeout: 20000 },
    )
    pass('a cold arrival at /reference/sql?q=… is sent to /data/sql with its query')
    await moved.close()

    // /now, cold. Not a moved address but an alias, written by the same
    // machinery and on the same terms: noindex, the season page canonical,
    // and absent from the sitemap, which lists the addresses to index.
    const season = one("SELECT value FROM meta WHERE key = 'current_season'")
    const nowStatic = readFileSync(join(web, 'dist', 'now', 'index.html'), 'utf8')
    truthy(
      new RegExp(`http-equiv="refresh"[^>]*url=/seasons/${season}`).test(nowStatic) &&
        new RegExp(`<link rel="canonical" href="[^"]*/seasons/${season}"`).test(nowStatic),
      `dist/now/index.html sends a cold arrival to /seasons/${season} and names it canonical`,
    )
    truthy(
      nowStatic.includes('name="robots" content="noindex"') && !nowStatic.includes('has moved'),
      'asks not to be indexed, and does not tell the reader the season page moved',
    )
    truthy(
      !readFileSync(join(web, 'dist', 'sitemap.xml'), 'utf8').includes('/now</loc>'),
      'and is not in the sitemap; the season page is the address to index',
    )

    const noJs = await browser.newContext({ javaScriptEnabled: false })
    const plain = await noJs.newPage()
    await plain.goto(`${BASE}/races/2021/10`, { waitUntil: 'domcontentloaded' })
    const body = await plain.$eval('#prerendered', (node) => node.textContent)
    truthy(body.includes('British Grand Prix'), 'a race page names its Grand Prix without JavaScript')
    truthy(
      body.includes(one('SELECT winner FROM race_results WHERE year = 2021 AND round = 10')),
      'and names the winner the database holds',
    )
    atLeast(
      await plain.$$eval('#prerendered tbody tr', (n) => n.length),
      20,
      'and carries the full classification as real table rows',
    )
    atLeast(
      await plain.$$eval('#prerendered a[href^="/"]', (n) => n.length),
      20,
      'and links onward, so a crawler has somewhere to go',
    )
    truthy(
      await plain.$eval(
        '#prerendered .skiplink',
        (node) => node.getAttribute('href') === '#main' && Boolean(node.closest('.app')?.querySelector('main#main')),
      ),
      'and offers the same skip link, to the same target, without JavaScript',
    )
    await noJs.close()

    // A search arrival reads the static page; its footer has to date the figures.
    const staticFoot = readFileSync(join(web, 'dist', 'drivers', 'hamilton', 'index.html'), 'utf8')
    truthy(
      staticFoot.includes(`v${one(`SELECT value FROM meta WHERE key = 'version'`)}`) &&
        staticFoot.includes(one(`SELECT value FROM meta WHERE key = 'built'`)),
      'the static footer carries the version and build date',
    )
    truthy(
      staticFoot.includes(`<dt>${CHECKED_LABEL}</dt><dd>${checkedHtml}</dd>`),
      `and when the sources were last checked (${LAST_CHECKED}), on every page and not only /changes`,
    )

    const sitemap = await fetch(`${BASE}/sitemap.xml`).then((r) => r.text())
    const urls = (sitemap.match(/<loc>/g) ?? []).length
    const expected =
      1 + // home
      1 + one('SELECT COUNT(*) AS n FROM seasons') + // index + one per season
      1 + one('SELECT COUNT(*) FROM races') +
      1 + one('SELECT COUNT(*) FROM drivers') +
      1 + one('SELECT COUNT(*) FROM constructors') +
      1 + one('SELECT COUNT(*) FROM circuits') +
      1 + one('SELECT COUNT(*) FROM grands_prix') + // IA-01
      // /cars/<id> is the UNION of the chassis register and the curated cars,
      // because Car.jsx resolves that route against either: a chassis id, or a
      // car id where no chassis owns it (six do, `lotus-72` among them). Counting
      // `cars` alone is what let 1,130 routes work in the app and 404 to anybody
      // who followed a shared link.
      1 + one(`SELECT COUNT(*) FROM (
               SELECT id FROM chassis UNION SELECT id FROM cars
             )`) -
      // IA-06: less the chassis pages that are copies of a curated car's -
      // a car that is one chassis under another id - which name the car's
      // page as canonical and so are not addresses for an index to hold.
      one(`SELECT COUNT(*) FROM cars c
            WHERE NOT EXISTS (SELECT 1 FROM chassis y WHERE y.id = c.id)
              AND (SELECT COUNT(*) FROM chassis x WHERE x.car_id = c.id) = 1`) +
      11 + // records, data and its three children, eras, glossary, changes, about, compare (PD-43), on-this-day (PD-42)
      one('SELECT COUNT(*) FROM records') + // one per record, at its key (PD-27)
      one('SELECT COUNT(*) FROM eras') + // one per era, at its first season (IA-25)
      // SD-20: feed.xml is listed too. It is not a page, but it is an address
      // worth recrawling, and its lastmod is the one on the site that moves
      // whenever the data does.
      1
    is(urls, expected, 'the sitemap lists every page the database implies')
    truthy(
      sitemap.includes('/data/quality</loc>') && !sitemap.includes('/reference/quality') && !sitemap.includes('/reference</loc>'),
      'the sitemap lists the new addresses and none of the moved ones',
    )
    /*
     * SD-19. Every URL used to carry `meta.built`, so the sitemap told a
     * crawler that 3,539 pages of wildly different shelf lives had all
     * changed on the same day. A page is now dated by the last race it
     * describes, and only a page that describes no single entity keeps the
     * build date.
     */
    const stamps = [...sitemap.matchAll(/<loc>([^<]+)<\/loc><lastmod>([^<]+)<\/lastmod>/g)].map((m) => [m[1], m[2]])
    const builtOn = one(`SELECT value FROM meta WHERE key = 'built'`)
    is(stamps.length, expected, 'every sitemap URL carries a lastmod')
    atLeast(new Set(stamps.map(([, d]) => d)).size, 100, 'and they are not all the same date')
    truthy(
      stamps.every(([, d]) => /^\d{4}-\d{2}-\d{2}$/.test(d) && d <= builtOn),
      'no page claims to have changed after the database was built',
    )
    const firstOf54 = one('SELECT date_iso FROM races WHERE year = 1954 AND round = 1')
    truthy(
      stamps.some(([loc, d]) => loc.endsWith('/races/1954/1') && d === firstOf54),
      'a finished race page is dated by the race, not by the build',
    )
    truthy(
      stamps.some(([loc, d]) => loc.endsWith('/drivers') && d === builtOn),
      'an index page, which describes no one entity, keeps the build date',
    )

    /*
     * A page's date has to come from what the page shows, and for /cars/<id>
     * that is not `race_entries.car_id`: `ENTRIES` resolves the id through
     * `chassis`, so a curated car covers every chassis of the design and a
     * chassis covers only itself. Dating them off the entry's own columns put
     * six pages on a race they do not render, three of them on a later car of
     * the same lineage. This asks every car page the question its own table
     * answers.
     */
    const raceDates = new Map(
      db
        .prepare('SELECT year, round, date_iso FROM races')
        .all()
        .map((r) => [`${r.year}/${r.round}`, r.date_iso]),
    )
    const carEntries = db.prepare(CAR_ENTRIES)
    const misdated = []
    for (const [loc, d] of stamps) {
      const id = loc.match(/\/cars\/([^/]+)$/)?.[1]
      if (!id) continue
      const shown = carEntries
        .all(id)
        .map((e) => raceDates.get(`${e.year}/${e.round}`))
        .filter((date) => date && date <= builtOn)
        .sort()
      const expect = shown.at(-1) ?? builtOn
      if (d !== expect) misdated.push(`${id} ${d} not ${expect}`)
    }
    truthy(
      misdated.length === 0,
      `every car page is dated by the newest entry its own query shows${
        misdated.length ? ` — ${misdated.slice(0, 5).join('; ')}` : ''
      }`,
    )

    const robots = await fetch(`${BASE}/robots.txt`).then((r) => r.text())
    truthy(robots.includes('Sitemap:'), 'robots.txt points at it')
    // A query string is a state of a page, not a page: crawlers are kept off
    // them (Search Console counted 2,710 such "alternative pages" on
    // 2026-12-22), and so no address the sitemap offers may carry one, or the
    // rule would hide a page the sitemap asks to be indexed.
    truthy(/^Disallow: \/\*\?$/m.test(robots), 'robots.txt keeps crawlers off query strings')
    const queried = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]).filter((loc) => loc.includes('?'))
    is(queried.length, 0, `and no sitemap address carries one${queried.length ? ` — ${queried.slice(0, 3).join(', ')}` : ''}`)

    /*
     * PD-02, rung one. The static table and the app's table on the same route
     * came from different SQL and different header rows — eight columns to the
     * app's nine on /drivers, a Category column on /records the app never
     * shows, stored figures against derived ones on a driver page. Both now
     * read web/src/queries/*, and this asks each pair for the same strings:
     * the headers in order, the row count, then every row the app shows, cell
     * for cell (the app pages a long table; the static half prints it whole).
     * The static half is read as a crawler reads it, from the served HTML; the
     * app's from the DOM after navigating to the route in-app. A reviewer need
     * not rebuild this comparison; it is what this block is for.
     */
  })


  await section('The home-screen icons (AF-95)', async () => {
    const distDir = join(web, 'dist')
    const served = await fetch(`${BASE}/manifest.webmanifest`)
    is(served.status, 200, 'the web app manifest is served')
    const manifest = await served.json()
    is(`${manifest.name}, ${manifest.short_name}, ${manifest.start_url}, ${manifest.display}`, 'Lap Ledger, Lap Ledger, /, standalone', 'it names the site and opens it on its own')
    truthy(
      /^\/manifest\.webmanifest\n {2}Content-Type: application\/manifest\+json$/m.test(readFileSync(join(distDir, '_headers'), 'utf8')),
      'and _headers serves it as a manifest',
    )

    // The size is read out of each PNG's header, not off its name.
    const sizeOf = async (path) => {
      const answer = await fetch(new URL(path, `${BASE}/`))
      const png = Buffer.from(await answer.arrayBuffer())
      return answer.ok && png.toString('latin1', 1, 4) === 'PNG' ? `${png.readUInt32BE(16)}x${png.readUInt32BE(20)}` : `no PNG (${answer.status})`
    }
    is(manifest.icons.map((i) => `${i.sizes} ${i.purpose}`).join(', '), '192x192 any, 512x512 any, 512x512 maskable', 'it lists an icon at 192 and 512, and one Android may crop')
    for (const icon of manifest.icons) is(await sizeOf(icon.src), icon.sizes, `${icon.src} is the size the manifest states`)
    is(await sizeOf('apple-touch-icon.png'), '180x180', 'the Apple icon is 180 px')

    // The head as the app's page has it, then every page written from it. A
    // redirecting stub is the one page without: it is left at once.
    await page.goto(`${BASE}/`, { waitUntil: 'domcontentloaded' })
    const ground = async (colorScheme) => {
      await page.emulateMedia({ colorScheme })
      return page.evaluate(() => {
        const applies = [...document.querySelectorAll('meta[name="theme-color"]')].filter((m) => matchMedia(m.media).matches)
        const [r, g, b] = getComputedStyle(document.body).backgroundColor.match(/\d+/g).map(Number)
        return { bar: applies.map((m) => m.content).join(' '), page: `#${[r, g, b].map((n) => n.toString(16).padStart(2, '0')).join('')}` }
      })
    }
    const light = await ground('light')
    const dark = await ground('dark')
    is(light.bar, light.page, "the browser's bar takes the page's ground in light")
    is(dark.bar, dark.page, 'and in dark')
    truthy(light.page !== dark.page, 'which are two colours')
    is(manifest.theme_color, light.page, "the manifest's colour is the light one")
    is(manifest.background_color, light.page, 'and so is its ground')

    // A reader's own choice of theme moves the bar with the page.
    await page.waitForSelector('#root .theme-toggle')
    const chosen = []
    for (const scheme of ['light', 'dark']) {
      await page.click('#root .theme-toggle')
      chosen.push([scheme, await ground('light'), await ground('dark')])
    }
    for (const [scheme, onLight, onDark] of chosen) {
      const want = scheme === 'light' ? light.page : dark.page
      is(`${onLight.bar} ${onLight.page}, ${onDark.bar} ${onDark.page}`, `${want} ${want}, ${want} ${want}`, `the ${scheme} theme, chosen, colours the page and the bar whatever the system says`)
    }
    await page.click('#root .theme-toggle')
    is((await ground('dark')).bar, dark.page, 'and back on the system theme the bar follows the system')
    is((await ground('light')).bar, light.page, 'both ways')
    await page.emulateMedia({ colorScheme: null })

    const TAGS = [
      '<link rel="manifest" href="/manifest.webmanifest">',
      '<link rel="apple-touch-icon" href="/apple-touch-icon.png">',
      '<meta name="apple-mobile-web-app-title" content="Lap Ledger">',
      `<meta name="theme-color" media="(prefers-color-scheme: light)" content="${light.page}">`,
      `<meta name="theme-color" media="(prefers-color-scheme: dark)" content="${dark.page}">`,
    ]
    const walk = (dir) =>
      readdirSync(dir).flatMap((entry) => {
        const full = join(dir, entry)
        if (statSync(full).isDirectory()) return walk(full)
        return entry === 'index.html' || entry === '404.html' ? [full] : []
      })
    const files = walk(distDir)
    let read = 0
    const without = []
    for (const file of files) {
      const html = readFileSync(file, 'utf8')
      if (/<meta http-equiv="refresh"/.test(html)) continue
      read += 1
      const head = html.slice(0, html.indexOf('</head>'))
      if (TAGS.some((tag) => head.split(tag).length !== 2)) without.push(relative(distDir, file))
    }
    atLeast(read, 3000, 'prerendered pages read')
    is(without.length, 0, `every one, 404.html included, carries the five tags once${without.length ? ` - not ${without.slice(0, 5).join(', ')}` : ''}`)
  })

  await section('Share images and static photographs', async () => {
    /*
     * PD-20 and PD-19, which are one row of `article_images` seen twice: the
     * photograph on the page and the photograph a shared link shows.
     *
     * Read from dist/ rather than the browser. Both are facts about what was
     * SERVED — an unfurler never runs the app, and neither does a crawler — and
     * the interesting pages are the ones no walkthrough visits.
     */
    const distDir = join(web, 'dist')

    // The card the other 3,100 pages carry. An og:image pointing at a file the
    // build did not write is the grey box again, so the bytes are checked, not
    // the tag: signature, then the dimensions out of IHDR.
    const cardPath = join(distDir, 'share-card.png')
    if (!existsSync(cardPath)) {
      fail('dist/share-card.png was not written')
    } else {
      const card = readFileSync(cardPath)
      const signed = card.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]))
      truthy(signed, 'dist/share-card.png is a PNG, which is what an unfurler will rasterise')
      // 1200x630 is the size every platform documents as needing no crop, and
      // the size the tags declare; a card that disagrees with its own
      // og:image:width is cropped by whoever believes the tag.
      is(`${card.readUInt32BE(16)}x${card.readUInt32BE(20)}`, '1200x630', 'at the size the tags declare')
    }

    // Every page. The four that carry none are the redirecting stubs, and they
    // are the one place it would be wrong: they ask not to be indexed and exist
    // to be left immediately.
    const walk = (dir) =>
      readdirSync(dir).flatMap((entry) => {
        const full = join(dir, entry)
        if (statSync(full).isDirectory()) return walk(full)
        return entry === 'index.html' ? [full] : []
      })
    const served = walk(distDir)
    atLeast(served.length, 3000, 'prerendered pages read from dist')

    /*
     * The rule main.jsx tells a page from a file by, held against the built
     * site from both ends. Asked here because this is where every page is
     * already in hand, one read of dist rather than two.
     *
     * During the boot window a click on the static page is held — the URL
     * moves, the asked-for page's prerendered half is fetched and swapped in,
     * and the database download is never restarted. That is right for a page
     * and wrong for a file: /data links to /f1.db.gz, /f1-parquet.zip,
     * /schema.sql, /ATTRIBUTION.md, /LICENSE-DATA and /SHA256SUMS with no
     * `download` attribute, and holding one of those moved the address bar,
     * downloaded nothing, and left the router to render a 404 for it when the
     * database opened. The test it uses is that a route is a slug; so every
     * route has to pass it, and every link to something that is not a route
     * has to fail it. Neither half is worth anything without the other.
     */
    const slug = /^[a-z0-9-/]*$/
    const routes = new Set(served.map((file) => `/${relative(distDir, dirname(file))}`.replace(/\/$/, '') || '/'))
    const unheld = [...routes].filter((route) => !slug.test(route))
    truthy(
      unheld.length === 0,
      `every one of the ${routes.size} routes is a slug, so a click on a link to one is held${
        unheld.length ? ` — ${unheld.slice(0, 5).join(', ')}` : ''
      }`,
    )
    const filesHeld = [
      ...new Set(
        served.flatMap((file) =>
          [...readFileSync(file, 'utf8').matchAll(/href="(\/[^"#?]*)/g)].map((match) => match[1]),
        ),
      ),
    ].filter((href) => !routes.has(href.replace(/\/$/, '') || '/') && slug.test(href))
    truthy(
      filesHeld.length === 0,
      `and every root-relative link that is not a route — the database, the documents, the feed — fails it, so the browser gets the click${
        filesHeld.length ? ` — ${filesHeld.slice(0, 5).join(', ')}` : ''
      }`,
    )
    /*
     * VD-87: a recorded disagreement stands between sections as a child of
     * the page, as <Disagreement> does in the app (app.css draws
     * `.page > .disagreement`), and opens on its own heading. prerender.js's
     * sectioned() once started a section at the h2 inside the aside, so the
     * browser closed the aside empty and the readings fell into a plain
     * section beneath it, unboxed. Comparing headings and prose cannot see
     * that; where the aside sits in the markup can. A race's box opens on its
     * heading inside the summary of its fold (VD-131).
     */
    const asides = []
    const misplaced = []
    for (const file of served) {
      const html = readFileSync(file, 'utf8')
      const route = `/${relative(distDir, dirname(file))}`
      const article = html.indexOf('<article class="page">')
      for (const match of html.matchAll(/<aside class="disagreement"[^>]*>/g)) {
        asides.push(route)
        const before = article < 0 ? '' : html.slice(article, match.index)
        const depth = (before.match(/<section\b/g) ?? []).length - (before.match(/<\/section>/g) ?? []).length
        const inside = html.slice(match.index + match[0].length, html.indexOf('</aside>', match.index))
        if (article < 0 || article > match.index || depth !== 0 || !/^\s*(<details><summary>)?<h2>/.test(inside) || /<\/?section\b/.test(inside)) {
          misplaced.push(route)
        }
      }
    }
    atLeast(asides.length, 1, 'prerendered pages carrying a recorded disagreement')
    truthy(
      misplaced.length === 0,
      `every one of the ${asides.length} disagreements is a child of the page, whole, and opens on its own heading${
        misplaced.length ? ` — not on ${misplaced.length}: ${misplaced.slice(0, 5).join(', ')}` : ''
      }`,
    )
    const missingCard = served
      .map((file) => ({ file, html: readFileSync(file, 'utf8') }))
      .filter(({ html }) => !/<meta property="og:image" content="[^"]+"/.test(html))
    const naked = missingCard.filter(({ html }) => !/name="robots" content="noindex"/.test(html))
    if (naked.length === 0) {
      pass(
        `all ${served.length - missingCard.length} indexable prerendered pages carry an og:image ` +
          `(${missingCard.length} noindex redirect stub(s) carry none, which is right)`,
      )
    } else {
      for (const { file } of naked.slice(0, 5)) fail(`no og:image: ${relative(distDir, file)}`)
      if (naked.length > 5) fail(`…and ${naked.length - 5} more pages with no og:image`)
    }

    /*
     * What a search result prints of an entity page (CD-11). Its description
     * is cut at a sentence end to what a results page shows, so none runs
     * past 155 characters - a driver's is the one exception, its name and
     * career standing whole where together they run longer, and it is not
     * walked here; a constructor that never won says so in words rather than
     * "0 wins"; a chassis is "built by" its maker, never "entered by" it, and
     * only where its name does not already say who - an acronym included,
     * so BAR 01 and OSCA 20 are named once; no description is cut off with
     * an ellipsis; and a car's title carries the span its eyebrow gives.
     */
    const SEARCH_LIMIT = 155
    const ENTITY_KINDS = new Set(['cars', 'circuits', 'constructors', 'grands-prix', 'races', 'records'])
    const described = {
      pages: 0,
      long: [],
      zero: [],
      entered: [],
      cut: [],
      acronym: [],
      noWin: 0,
      builtBy: 0,
      cars: 0,
      spanless: [],
    }
    for (const file of served) {
      const parts = relative(distDir, dirname(file)).split(sep)
      if (parts.length < 2 || !ENTITY_KINDS.has(parts[0])) continue
      const html = readFileSync(file, 'utf8')
      if (/name="robots" content="noindex"/.test(html)) continue
      const route = `/${parts.join('/')}`
      const description = unescaped(/<meta name="description" content="([^"]*)"/.exec(html)?.[1] ?? '')
      described.pages += 1
      if (description.length > SEARCH_LIMIT) described.long.push(`${route} (${description.length})`)
      if (/\b0 wins\b/.test(description)) described.zero.push(route)
      if (/\bentered by\b/.test(description)) described.entered.push(route)
      if (description.endsWith('…')) described.cut.push(route)
      if ((route === '/cars/bar-01' || route === '/cars/osca-20') && description.includes(', built by '))
        described.acronym.push(`${route}: ${description}`)
      if (description.includes('. No win in ')) described.noWin += 1
      if (description.includes(', built by ')) described.builtBy += 1
      if (parts[0] === 'cars') {
        described.cars += 1
        const eyebrow = unescaped(/<p class="eyebrow">([^<]*)<\/p>/.exec(html)?.[1] ?? '').split(' · ').at(-1)
        const title = unescaped(/<title>([^<]*)<\/title>/.exec(html)?.[1] ?? '')
        if (/^\d{4}/.test(eyebrow) && !title.includes(`(${eyebrow}) — `)) described.spanless.push(`${route}: ${title}`)
      }
    }
    atLeast(described.pages, 2500, 'indexable entity pages whose description was read')
    atLeast(described.noWin, 1, 'constructors whose description says they never won')
    atLeast(described.builtBy, 1, 'chassis whose description names a maker their name does not')
    for (const [list, what] of [
      [described.long, `entity page descriptions run past ${SEARCH_LIMIT} characters`],
      [described.zero, 'entity page descriptions read "0 wins"'],
      [described.entered, 'entity page descriptions say a chassis was "entered by" its constructor'],
      [described.cut, 'entity page descriptions are cut off with an ellipsis'],
      [described.acronym, 'acronym-named chassis descriptions name their maker a second time'],
      [described.spanless, `car page titles, of ${described.cars}, lack the span their eyebrow gives`],
    ]) {
      truthy(list.length === 0, `no ${what}${list.length ? ` — ${list.length}: ${list.slice(0, 5).join(', ')}` : ''}`)
    }

    /*
     * The card a car page carries, against the rule that decides it.
     *
     * A `name_matches = 0` photograph is shown on the page with its mark, and
     * must NOT become the card: the file name does not name the car, and
     * nobody has confirmed that the picture shows it. On the page that is
     * labelled; in somebody else's feed it is the whole impression. So the
     * set of car pages whose og:image is a Commons file is compared with the
     * set the database says it should be — not a sample, because the
     * failure this guards against is one page, somewhere, quietly wrong.
     */
    const carDirs = readdirSync(join(distDir, 'cars')).filter((entry) =>
      statSync(join(distDir, 'cars', entry)).isDirectory(),
    )
    const images = db.prepare(CAR_IMAGES)
    const wrong = []
    let shownCards = 0
    for (const id of carDirs) {
      const rows = images.all(id, id).filter(canShow)
      const confirmed = rows.slice(0, PHOTOGRAPHS_SHOWN).find((row) => row.name_matches === 1) ?? null
      const html = readFileSync(join(distDir, 'cars', id, 'index.html'), 'utf8')
      const found = /<meta property="og:image" content="([^"]+)"/.exec(html)?.[1] ?? null
      const tagged = found === null ? null : unescaped(found)
      let commons = null
      if (tagged) {
        try {
          const parsed = new URL(tagged)
          if (parsed.hostname === 'commons.wikimedia.org') commons = tagged
        } catch {
          commons = null
        }
      }
      if (confirmed) {
        shownCards += 1
        const file = encodeURIComponent(confirmed.file_name.replace(/^File:/, '').replace(/ /g, '_'))
        if (commons !== `https://commons.wikimedia.org/wiki/Special:FilePath/${file}?width=1200`) {
          wrong.push(`/cars/${id}: expected its confirmed photograph, got ${commons ?? 'the site card'}`)
        }
        // The credit has to travel WITH the picture. An unfurler draws the file
        // in its own feed with none of the page's markup around it, so
        // og:image:alt is the only caption that leaves with it — and it must be
        // the caption, not the file name on its own.
        const alt = unescaped(/<meta property="og:image:alt" content="([^"]*)"/.exec(html)?.[1] ?? '')
        const credit = `${fileTitle(confirmed.file_name)} · ${attribution(confirmed)} · ${confirmed.licence.trim()}`
        if (alt !== credit) wrong.push(`/cars/${id}: og:image:alt is "${alt}", not the photograph's credit`)
      } else if (commons) {
        wrong.push(`/cars/${id}: an unconfirmed photograph became the share card`)
      }
    }
    if (wrong.length === 0) {
      pass(`${shownCards} of ${carDirs.length} car pages carry their confirmed photograph, and no other page carries one`)
    } else {
      for (const message of wrong.slice(0, 5)) fail(message)
      if (wrong.length > 5) fail(`…and ${wrong.length - 5} more`)
    }

    /*
     * The credit, on the static half. Same failure mode as the app check on
     * /cars/mclaren-mp4-4 and the same assertion: EVERY figure the page draws
     * names its photographer and its licence. A static renderer that forgets is
     * a licence breach on 762 pages that no walkthrough of the app would see.
     */
    const withPhotos = carDirs.filter((id) => images.all(id, id).filter(canShow).length > 0)
    atLeast(withPhotos.length, 1, 'car pages that join to a photograph')
    const uncredited = []
    let figures = 0
    let catalogued = 0
    for (const id of withPhotos) {
      const html = readFileSync(join(distDir, 'cars', id, 'index.html'), 'utf8')
      const captions = [...html.matchAll(/<figcaption>([\s\S]*?)<\/figcaption>/g)].map((m) => m[1])
      // Every one - the opening slot's, then the strip and its disclosure
      // (PD-64, VD-84): the static page writes the rest as the app does, and
      // each owes its credit.
      const split = carPhotographs(images.all(id, id))
      const expected = [...(split.lead ? [split.lead] : []), ...split.rest]
      if (captions.length !== expected.length) {
        uncredited.push(`/cars/${id}: ${expected.length} photograph(s), ${captions.length} caption(s)`)
        continue
      }
      expected.forEach((row, at) => {
        figures += 1
        const caption = unescaped(captions[at].replace(/<[^>]+>/g, ''))
        if (!caption.includes(attribution(row))) uncredited.push(`/cars/${id}: ${row.file_name} names no photographer`)
        else if (!caption.includes(row.licence.trim())) uncredited.push(`/cars/${id}: ${row.file_name} names no licence`)
        else if (!caption.includes(fileTitle(row.file_name))) uncredited.push(`/cars/${id}: ${row.file_name} names no file`)
        // AF-56: a photograph a Commons category supplied carries the
        // catalogued pill, and one an article chose does not.
        else if ((row.route === 'category') !== captions[at].includes('pill-catalogued'))
          uncredited.push(`/cars/${id}: ${row.file_name} (${row.route} route) ${row.route === 'category' ? 'lacks' : 'carries'} the catalogued pill`)
        if (row.route === 'category') catalogued += 1
      })
    }
    if (uncredited.length === 0) {
      pass(`all ${figures} static photograph(s) on ${withPhotos.length} pages carry their file, photographer and licence`)
      atLeast(catalogued, 1, 'catalogued photograph(s) on a car page, each marked')
    } else {
      for (const message of uncredited.slice(0, 5)) fail(message)
      if (uncredited.length > 5) fail(`…and ${uncredited.length - 5} more`)
    }

    /*
     * The same obligation on the pages VD-33 reached: constructor, season and
     * race. 762 static pages showed a photograph before it and 2,068 do now,
     * so this is where a licence breach would sit unseen — every one of them,
     * not a sample, because the failure is one page somewhere quietly wrong.
     *
     * Each is checked against the app's own query, so the static page holds
     * the six the app holds rather than a second selection. The subject line
     * and the alt are checked here too (AX-13): an alt that has gone back to
     * the file name is not visible in any count of figures.
     */
    const dirsIn = (...parts) => {
      const dir = join(distDir, ...parts)
      return existsSync(dir)
        ? readdirSync(dir).filter((entry) => statSync(join(dir, entry)).isDirectory())
        : []
    }
    // A surface is one or more strips, in page order. A race page draws two
    // (PD-64): its own photographs, captioned by the heading rather than per
    // figure, then its cars.
    const surfaces = []
    for (const id of dirsIn('constructors')) surfaces.push({ at: `constructors/${id}`, query: CONSTRUCTOR_IMAGES, args: [id] })
    for (const year of dirsIn('seasons')) surfaces.push({ at: `seasons/${year}`, query: SEASON_IMAGES, args: [Number(year)] })
    const raceName = db.prepare('SELECT name_used FROM races WHERE year = ? AND round = ?')
    for (const year of dirsIn('races')) {
      for (const round of dirsIn('races', year)) {
        const args = [Number(year), Number(round)]
        const name = raceName.get(...args)?.name_used
        surfaces.push({
          at: `races/${year}/${round}`,
          strips: [
            { query: RACE_PHOTOGRAPHS, args, subject: null, alt: () => racePhotographAlt(year, name), checks: false },
            { query: RACE_IMAGES, args },
          ],
        })
      }
    }
    atLeast(surfaces.length, 1000, 'constructor, season and race pages read from dist')
    // VD-62: the photograph in the circuit page's header. It carries no
    // subject line - it sits beside the heading that names the place - so
    // what is asked of it is the credit and an alt that names the circuit.
    const circuitName = db.prepare('SELECT name FROM circuits WHERE id = ?')
    const circuitPages = dirsIn('circuits')
    atLeast(circuitPages.length, 70, 'circuit pages read from dist')
    // AF-177: where an outline was placed on the photograph, it is drawn over
    // it, the caption credits F1DB and says it was placed by eye, and the alt
    // says so.
    const placedOn = db.prepare(CIRCUIT_OUTLINES)
    for (const id of circuitPages) {
      const name = circuitName.get(id)?.name
      if (name === undefined) continue
      const trace = (row) => photoOutline(placedOn.all(id), row)
      surfaces.push({
        at: `circuits/${id}`,
        strips: [
          {
            query: CIRCUIT_PHOTOGRAPH,
            args: [id],
            subject: null,
            alt: (row) => circuitPhotographAlt(name, Boolean(trace(row))),
            trace,
          },
          // AF-97: the gallery, all of it behind the disclosure, each alt
          // Commons' own words for the file or the file's own title.
          {
            query: CIRCUIT_GALLERY,
            args: [id],
            subject: null,
            alt: (row) => row.description ?? fileTitle(row.file_name),
            checks: false,
            limit: CIRCUIT_GALLERY_SHOWN,
          },
        ],
      })
    }
    // PD-18: a driver's portrait, in the header and with no subject line, as
    // the circuit's photograph is. Every driver page is read, not only the
    // pilot's: one with no portrait must draw none.
    const driverName = db.prepare('SELECT full_name FROM drivers WHERE id = ?')
    const driverPages = dirsIn('drivers')
    atLeast(driverPages.length, 800, 'driver pages read from dist')
    for (const id of driverPages) {
      const name = driverName.get(id)?.full_name
      if (name === undefined) continue
      surfaces.push({
        at: `drivers/${id}`,
        strips: [{ query: DRIVER_PORTRAIT, args: [id], subject: null, alt: () => portraitAlt(name), checks: false }],
      })
    }

    const prepared = new Map()
    const broken = []
    // IA-24: the subject line links the car page where the article is one
    // chassis and nothing where it covers several, read off the register
    // rather than the query's own subject_id.
    const chassisOf = db.prepare('SELECT id FROM chassis WHERE article = ?')
    const linksByArticle = new Map()
    const expectedLink = (row) => {
      if (!linksByArticle.has(row.article)) {
        const ids = chassisOf.all(row.article).map((c) => c.id)
        linksByArticle.set(row.article, ids.length === 1 ? `/cars/${ids[0]}` : null)
      }
      return linksByArticle.get(row.article)
    }
    const subjectLink = (figure) => /<div class="photo-subject"><a href="([^"]*)"/.exec(figure)?.[1] ?? null
    let linkedSubjects = 0
    let textSubjects = 0
    let reached = 0
    let strips = 0
    let disclosed = 0
    let circuitsReached = 0
    let driversReached = 0
    let traced = 0
    for (const surface of surfaces) {
      const { at } = surface
      const file = join(distDir, at, 'index.html')
      if (!existsSync(file)) continue
      // Every photograph each strip's query returns, in strip order: the six
      // drawn and the rest behind the disclosure (PD-64), which the static
      // page writes in full as the app does.
      const expected = []
      let held = 0
      for (const {
        query,
        args,
        subject = (row) => row.article,
        alt = (row) => row.article,
        checks = true,
        trace = () => null,
        limit = PHOTOGRAPHS_SHOWN,
      } of surface.strips ?? [surface]) {
        if (!prepared.has(query)) prepared.set(query, db.prepare(query))
        const rows = prepared.get(query).all(...args).filter(canShow)
        held += Math.max(0, rows.length - limit)
        for (const row of rows) expected.push({ row, subject, altFor: alt, checks, traceFor: trace })
      }
      const html = readFileSync(file, 'utf8')
      // The photographs only: a race page also draws the circuit's outline,
      // which is a <figure> with a caption of its own and no licence to name.
      const drawn = [...html.matchAll(/<figure class="photo">([\s\S]*?)<\/figure>/g)].map((m) => m[1])
      if (drawn.length !== expected.length) {
        broken.push(`/${at}: ${expected.length} photograph(s), ${drawn.length} drawn`)
        continue
      }
      const behind = [...html.matchAll(/<details class="photo-more">([\s\S]*?)<\/details>/g)]
        .map((m) => (m[1].match(/<figure class="photo">/g) ?? []).length)
        .reduce((a, b) => a + b, 0)
      if (behind !== held) broken.push(`/${at}: ${held} photograph(s) past the strip, ${behind} behind a disclosure`)
      disclosed += behind
      if (expected.length === 0) continue
      strips += 1
      expected.forEach(({ row, subject, altFor, checks, traceFor }, at_) => {
        reached += 1
        if (at.startsWith('circuits/')) circuitsReached += 1
        if (at.startsWith('drivers/')) driversReached += 1
        const figure = drawn[at_]
        const caption = unescaped(/<figcaption>([\s\S]*?)<\/figcaption>/.exec(figure)?.[1]?.replace(/<[^>]+>/g, '') ?? '')
        const alt = unescaped(/<img [^>]*alt="([^"]*)"/.exec(figure)?.[1] ?? '')
        if (subject) {
          if (expectedLink(row)) linkedSubjects += 1
          else textSubjects += 1
        }
        if (!caption.includes(attribution(row))) broken.push(`/${at}: ${row.file_name} names no photographer`)
        else if (!caption.includes(row.licence.trim())) broken.push(`/${at}: ${row.file_name} names no licence`)
        else if (!caption.includes(fileTitle(row.file_name))) broken.push(`/${at}: ${row.file_name} names no file`)
        else if (subject && !caption.includes(subject(row))) broken.push(`/${at}: ${row.file_name} does not say what it is of`)
        else if (alt !== altFor(row)) broken.push(`/${at}: alt is "${alt}", not "${altFor(row)}"`)
        // A race's own photograph (PD-64) has no subject line - the heading
        // is its caption - and no unchecked mark, whose question is a car's.
        else if (!subject && figure.includes('photo-subject')) broken.push(`/${at}: ${row.file_name} carries a subject line`)
        else if (!checks && figure.includes('pill-unverified')) broken.push(`/${at}: ${row.file_name} carries the ${UNCHECKED_MARK} mark`)
        else if (subject && subjectLink(figure) !== expectedLink(row)) {
          broken.push(`/${at}: ${row.article} links ${subjectLink(figure) ?? 'nothing'}, not ${expectedLink(row) ?? 'nothing'}`)
        }
        else {
          const placed = traceFor(row)
          if (placed) {
            traced += 1
            if (!figure.includes(`<path class="photo-trace-line" d="${placed.d}" transform="${placed.transform}">`))
              broken.push(`/${at}: the outline is not drawn over ${row.file_name}`)
            else if (!caption.includes(PHOTO_OUTLINE_BY)) broken.push(`/${at}: the outline over ${row.file_name} is not credited to F1DB`)
            else if (figure.includes('OpenStreetMap')) broken.push(`/${at}: the photograph ${row.file_name} still credits OpenStreetMap`)
          } else if (figure.includes('photo-trace')) broken.push(`/${at}: an outline is drawn over ${row.file_name}, which nothing places it on`)
        }
      })
    }
    if (broken.length === 0) {
      pass(`all ${reached} photograph(s) on ${strips} constructor, season, race, circuit and driver pages carry their credit, their subject and an alt that names it, ${disclosed} of them behind a disclosure`)
      atLeast(linkedSubjects, 1, 'static captions linked to their one car')
      atLeast(textSubjects, 1, 'static captions of an article covering several chassis, left as text')
    } else {
      for (const message of broken.slice(0, 5)) fail(message)
      if (broken.length > 5) fail(`…and ${broken.length - 5} more`)
    }
    // The circuit half on its own count, so it cannot pass by reaching
    // nothing inside a total of two thousand: every showable circuit
    // photograph whose page was written, each one checked above.
    const circuitRows = db
      .prepare("SELECT * FROM article_images WHERE route IN ('circuit', 'circuit_gallery')")
      .all()
      .filter((row) => canShow(row) && circuitPages.includes(row.circuit_id))
    atLeast(circuitRows.length, 1, 'circuit photographs to check')
    is(circuitsReached, circuitRows.length, 'every circuit photograph was reached on its static page')
    // The drivers' half on its own count, for the same reason (PD-18).
    const portraits = db
      .prepare("SELECT * FROM article_images WHERE route = 'driver'")
      .all()
      .filter((row) => canShow(row) && driverPages.includes(row.driver_id))
    atLeast(portraits.length, 1, 'driver portraits to check')
    is(driversReached, portraits.length, 'every driver portrait was reached on its static page')
    const placings = one('SELECT COUNT(*) FROM circuit_outlines WHERE photo_file IS NOT NULL')
    atLeast(placings, 1, 'a circuit photograph with an outline placed on it (AF-177)')
    is(traced, placings, 'every placed outline was checked on its static page')
  })

  /*
   * DATES ARE WORDS ON THE PAGE AND ISO IN THE DATA (CD-57; docs/design-system.md
   * section 5, *Dates*, and section 8, test 11).
   *
   * /seasons/1997's calendar printed "1997-03-09" in every row, and CD-39
   * counted some 5,900 raw ISO dates across dist/; counted again for CD-57,
   * with the footer's two dates on every page, it was over 15,000. Two
   * things are held here. The static page writes every date in the house
   * format inside a <time datetime>, so no ISO day is left as visible text
   * anywhere in dist/. And the app rewrites them for its reader: the same
   * <time>, in en-GB, en-US and de-DE, says what that reader expects, and
   * keeps the ISO day.
   */
  await section('Dates in the reader’s format  (CD-57)', async () => {
    const day = one('SELECT date_iso FROM races WHERE year = 1997 AND round = 1')
    is(day, '1997-03-09', 'the 1997 season opened on 9 March, the day the expectations below are written for')
    const served = await (await fetch(`${BASE}/seasons/1997`)).text()
    truthy(
      served.includes(`<time datetime="${day}">9 Mar 1997</time>`),
      'the static calendar writes the day in the house format, in a <time> that keeps the ISO day',
    )
    const expected = { 'en-GB': '9 Mar 1997', 'en-US': 'Mar 9, 1997', 'de-DE': '9. März 1997' }
    for (const [locale, words] of Object.entries(expected)) {
      const reader = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale })
      const tab = await reader.newPage()
      await tab.goto(`${BASE}/seasons/1997`, { waitUntil: 'domcontentloaded' })
      await tab.waitForFunction(() => !document.getElementById('prerendered') && document.querySelector('#root main table time'), null, {
        timeout: 60000,
      })
      const first = await tab.evaluate(() => {
        const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.trim().startsWith('The calendar'))
        const time = h2?.closest('section')?.querySelector('table tbody tr time')
        return time ? { text: time.textContent.trim(), datetime: time.getAttribute('datetime') } : null
      })
      is(first?.text ?? null, words, `${locale}: the app writes the calendar's first day as “${words}”`)
      is(first?.datetime ?? null, day, `${locale}: and keeps the ISO day in its <time>`)
      await reader.close()
    }

    // The timetable (CD-59): every start a <time> holding the instant, in the
    // house form on the static page and the reader's own in the app - a
    // 12-hour clock in en-US, German weekdays in de-DE, and for en-GB exactly
    // what the static page said. units.mjs pins the words themselves.
    if (TIMETABLE_ROUTE) {
      const starts = db
        .prepare('SELECT s.start_utc FROM sessions s JOIN races r ON r.id = s.race_id WHERE r.year = ? AND r.round = ? ORDER BY s.start_utc')
        .all(timetableRound.year, timetableRound.round)
        .map((row) => row.start_utc)
      const html = await (await fetch(`${BASE}${TIMETABLE_ROUTE}`)).text()
      const timetable = html.slice(html.indexOf('<h2 id="timetable">Timetable</h2>'))
      const staticTimes = [...timetable.slice(0, timetable.indexOf('</table>')).matchAll(/<time datetime="([^"]+)">([^<]+)<\/time>/g)].map((m) => ({
        datetime: m[1],
        text: m[2],
      }))
      is(staticTimes.length, starts.length * 2, `${TIMETABLE_ROUTE}: the static timetable writes every start twice, at the circuit and in UTC, each in a <time>`)
      truthy(
        staticTimes.every((t, i) => t.datetime === starts[Math.floor(i / 2)] && /^[A-Z][a-z]{2} \d{1,2} [A-Z][a-z]{2} \d{2}:\d{2}$/.test(t.text)),
        `and each holds the instant, in the house form — ${staticTimes[0]?.text} for ${staticTimes[0]?.datetime}`,
      )
      const shapes = {
        'en-GB': (text, i) => text === staticTimes[i]?.text,
        'en-US': (text) => /^[A-Z][a-z]{2}, [A-Z][a-z]{2} \d{1,2}, \d{1,2}:\d{2}\s[AP]M$/.test(text),
        'de-DE': (text) => /^(Mo|Di|Mi|Do|Fr|Sa|So)\., \d{1,2}\. \S+ \d{1,2}:\d{2}$/.test(text),
      }
      for (const [locale, shape] of Object.entries(shapes)) {
        // A zone of the reader's own, so the app's fourth column is there to check too.
        const reader = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale, timezoneId: 'America/New_York' })
        const tab = await reader.newPage()
        await tab.goto(`${BASE}${TIMETABLE_ROUTE}`, { waitUntil: 'domcontentloaded' })
        await tab.waitForFunction(() => !document.getElementById('prerendered') && document.querySelector('#root main table time'), null, {
          timeout: 60000,
        })
        const rows = await tab.evaluate(() => {
          const h2 = [...document.querySelectorAll('#root main h2')].find((h) => h.textContent.trim().startsWith('Timetable'))
          return [...(h2?.closest('section')?.querySelectorAll('table tbody tr') ?? [])].map((tr) =>
            [...tr.querySelectorAll('time')].map((time) => ({ text: time.textContent.trim(), datetime: time.getAttribute('datetime') })),
          )
        })
        is(rows.length, starts.length, `${locale}: the app's timetable has every session`)
        const times = rows.flat()
        truthy(
          rows.every((row, i) => row.length === 3 && row.every((t) => t.datetime === starts[i])),
          `${locale}: and every start, at the circuit, in UTC and on the reader's clock, is a <time> holding the instant`,
        )
        // The reader's column is the app's alone; the first two are the static page's.
        const shared = rows.flatMap((row) => row.slice(0, 2))
        const off = (locale === 'en-GB' ? shared : times).filter((t, i) => !shape(t.text.replace(/[\u202f\u00a0]/g, ' '), i))
        is(off.length, 0, `${locale}: and each is in the reader's form — ${times[0]?.text}${off.length ? `; not: ${off.slice(0, 3).map((t) => t.text).join(', ')}` : ''}`)
        await reader.close()
      }
    } else pass('no race holds a timetable, so there are no session times to read')

    // A scheduled race's weekend, the note of its Status tile (CD-64): a
    // <time> on the race's day in both halves, in the house form on the
    // static page and the reader's in the app. A round whose weekend crosses
    // a month's end where there is one, since that is the range with most to
    // get wrong.
    const coming = db
      .prepare(
        `SELECT year, round, date_iso, date_from, date_to FROM races WHERE status = 'scheduled' AND date_from IS NOT NULL AND date_to IS NOT NULL
          ORDER BY substr(date_from, 1, 7) <> substr(date_to, 1, 7) DESC, year, round LIMIT 1`,
      )
      .get()
    if (coming) {
      const route = `/races/${coming.year}/${coming.round}`
      const html = await (await fetch(`${BASE}${route}`)).text()
      const tile = html.match(/<dt>Status<\/dt><dd>([\s\S]*?)<\/dd>/)?.[1] ?? null
      is(
        tile,
        `Scheduled<small><time datetime="${coming.date_to}">${raceDates(coming)}</time></small>`,
        `${route}: the static Status tile writes the weekend in the house format, in a <time> on the race's day`,
      )
      const shapes = {
        'en-GB': (text) => text === raceDates(coming),
        'en-US': (text) => /^[A-Z][a-z]{2} \d{1,2}\s–\s([A-Z][a-z]{2} )?\d{1,2}, \d{4}$/.test(text),
        'de-DE': (text) => /^\d{1,2}\.(\s\S+)?\s?–\s?\d{1,2}\. \S+ \d{4}$/.test(text),
      }
      for (const [locale, shape] of Object.entries(shapes)) {
        const reader = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale })
        const tab = await reader.newPage()
        await tab.goto(`${BASE}${route}`, { waitUntil: 'domcontentloaded' })
        await tab.waitForFunction(() => !document.getElementById('prerendered') && document.querySelector('#root main dl.stats'), null, {
          timeout: 60000,
        })
        const drawn = await tab.evaluate(() => {
          const dt = [...document.querySelectorAll('#root main dl.stats dt')].find((node) => node.textContent.trim() === 'Status')
          const time = dt?.parentElement.querySelector('dd small time')
          return time ? { text: time.textContent.trim(), datetime: time.getAttribute('datetime') } : null
        })
        truthy(drawn !== null && shape(drawn.text), `${route}, ${locale}: the app writes the tile's weekend in the reader's form — ${drawn?.text ?? 'no <time>'}`)
        is(drawn?.datetime ?? null, coming.date_to, `${route}, ${locale}: and keeps the race's day in its <time>`)
        await reader.close()
      }
    } else pass('no scheduled race states its weekend, so there is no Status tile to date')

    // Every prerendered page, as a crawler or a reader without JavaScript has
    // it: no ISO day as visible text. Not counted: attributes (a <time>'s own
    // datetime, a link), what is not shown (<head>, <script>, <style>), code
    // and the SQL console's text (<code>, <pre>, <textarea>), and a Commons
    // file's title on its credit link, which the one attribution rule says is
    // printed as Commons heads the file's page, digits and all.
    const distDir = join(web, 'dist')
    const pages = (dir) =>
      readdirSync(dir).flatMap((entry) => {
        const full = join(dir, entry)
        if (statSync(full).isDirectory()) return entry === 'api' ? [] : pages(full)
        return entry.endsWith('.html') ? [full] : []
      })
    const isoDay = /(?<![\d-])\d{4}-\d{2}-\d{2}(?!\d)/g
    const raw = []
    let read = 0
    for (const file of pages(distDir)) {
      read += 1
      const visible = readFileSync(file, 'utf8')
        .replace(/<head[\s\S]*?<\/head>/g, '')
        .replace(/<(script|style|code|pre|textarea)\b[\s\S]*?<\/\1>/g, '')
        .replace(/<a\b[^>]*aria-label="[^"]*, on Wikimedia Commons"[^>]*>[\s\S]*?<\/a>/g, '')
        .replace(/<[^>]*>/g, ' ')
      for (const match of visible.matchAll(isoDay)) {
        raw.push(`${relative(distDir, file)}: “…${visible.slice(Math.max(0, match.index - 40), match.index + 10).replace(/\s+/g, ' ').trim()}”`)
      }
    }
    atLeast(read, 3000, 'prerendered pages read for raw dates')
    if (raw.length === 0) pass(`no ISO day is visible text on any of the ${read} prerendered pages`)
    else {
      fail(
        `${raw.length} ISO days are visible text in dist/ — write each through lib/format.js (a column's \`date\`, a tile's \`date\` or \`noteDates\`, <DateText> or <Dated>, and their twins in prerender.js)`,
      )
      for (const message of raw.slice(0, 8)) fail(message)
    }
  })

  /*
   * One h1 and one title per route, whichever renderer drew it (PD-40).
   *
   * Nine of eighteen sampled routes disagreed when this was written: the home
   * page was a different page in each half, 1,196 race pages dropped the year
   * at the handover and 78 season pages collapsed to the bare year. The
   * headings now come from NAMES in src/lib/site.js, which both halves read,
   * and this is what holds them there - one route per kind of page, since the
   * kind is what carries a heading and not the row behind it.
   *
   * The static half is read from the server rather than from the app's own
   * DOM, and the app's is read after the handover, so this compares the two
   * documents a reader actually gets.
   *
   * ONE PAGE, TWO RENDERERS (VD-79; docs/design-system.md section 8, tests 5
   * and the header). The same pass reads the rest of what the reader sees
   * change at the handover: the header - eyebrow, h1, lede and aside, child
   * for child - the tile strips, label and value, and the section headings in
   * their order. A difference that is known is declared below with its
   * reason and the item that will remove it; an undeclared one fails, and so
   * does a declared one that has gone, so the list cannot outlive its cause.
   */
  await section('Both renderers draw one page  (the name, the header, the tiles and the sections: VD-79)', async () => {
    const ROUTES = [
      '/',
      '/seasons',
      '/seasons/2026',
      // A concluded season, whose lead chart is headed differently (VD-79).
      '/seasons/1976',
      // The two page STATES the kinds above do not reach: a season whose
      // rounds have all still to be run, and a round with no result yet.
      '/seasons/2027',
      '/races',
      '/races/1976/9',
      '/races/2027/1',
      '/drivers',
      '/drivers/senna',
      '/compare',
      '/constructors',
      '/constructors/ferrari',
      '/circuits',
      '/circuits/monza',
      '/cars',
      '/cars/lotus-72',
      // IA-06: a curated car that is one chassis under another id, and one
      // whose id a chassis shares - both named after the chassis in the app,
      // and both after the curated row in the static page, until they agreed.
      '/cars/mercedes-w11',
      '/cars/brabham-bt46',
      '/records',
      '/records/most-wins',
      '/eras',
      // IA-25: an era's page, its stepper in the header; the first era, with
      // an empty Safety slice; and the open era, with no innovation yet.
      '/eras/2014',
      '/eras/1950',
      '/eras/2026',
      '/reference/glossary',
      '/data',
      '/data/quality',
      '/data/sources',
      '/data/sql',
      '/about',
      '/changes',
      // VD-79: a Grand Prix's eyebrow and its strip (VD-71), and a chassis of
      // a curated family, whose lede is the family's story.
      '/grands-prix/monaco',
      '/cars/lotus-72b',
      // VD-83 (SD-41): a circuit with no layout timeline, which opened on
      // every layout above its winners where Monza opened on the winners.
      '/circuits/monaco',
    ]
    // The console's static page is not the console: it has no examples and
    // no schema for the app's lede to point at, so it says what the console
    // is instead.
    const HEADER_DIFFERS = new Set(['/data/sql'])
    // Only a browser knows how long until the next session starts, so the
    // static season page carries no such tile (Season.jsx).
    const APP_TILES = new Set(['Next session'])
    // The section headings each half has that the other does not, or has
    // elsewhere (`moved`), by route. The register's traced centrelines are
    // drawn by the browser from f1-geometry.db, which the static register
    // reads only for its Traced column ([D-07]) - a circuit's own trace the
    // static page states too (CR-33); and the console's static page is not
    // the console. VD-87 (#886) brought the rest into line, and VD-73 the
    // lead charts.
    const TRACE = '[D-07]'
    const CONSOLE = 'the console'
    const SECTIONS = {
      '/circuits': { app: [['The traced centrelines', TRACE]] },
      '/data/sql': {
        app: [
          ['Try one of these', CONSOLE],
          ['Schema', CONSOLE],
        ],
      },
    }
    // What a reader sees of each half, read the same way from both, in the
    // browser: the header's children as text, each strip's tiles, and the
    // h2s without the count or the faint span beside them, which are figures
    // rather than the heading's name. The static page is parsed from what the
    // server sent; the app's is the document after the handover.
    const readBoth = (html) => {
      const read = (main) => {
        const flatten = (node) => (node?.textContent ?? '').replace(/\s+/g, ' ').trim()
        const named = (h2) => {
          const copy = h2.cloneNode(true)
          for (const extra of copy.querySelectorAll('.count, .faint')) extra.remove()
          return flatten(copy)
        }
        const header = main?.querySelector('article.page > header')
        return {
          header: [...(header?.children ?? [])].map((child) => `${child.tagName.toLowerCase()}.${child.classList[0] ?? ''} ${flatten(child)}`),
          tiles: [...(main?.querySelectorAll('dl.stats') ?? [])].map((dl) =>
            [...dl.children].map((tile) => [flatten(tile.querySelector('dt')), flatten(tile.querySelector('dd'))]),
          ),
          // Each strip's name, read off the group the <dl> stands in (VD-88):
          // null for a strip with no such group around it.
          stripNames: [...(main?.querySelectorAll('dl.stats') ?? [])].map((dl) =>
            dl.parentElement?.getAttribute('role') === 'group' ? dl.parentElement.getAttribute('aria-label') : null,
          ),
          // The tiles drawn as a value nobody has established (VD-88), by
          // label: a strip's, or the line under a race's podium (VD-108).
          dashed: [
            ...[...(main?.querySelectorAll('dl.stats > div') ?? [])]
              .filter((tile) => flatten(tile.querySelector('dd > .empty')) === '\u2014')
              .map((tile) => flatten(tile.querySelector('dt'))),
            ...[...(main?.querySelectorAll('.race-also > span') ?? [])]
              .filter((item) => flatten(item.querySelector(':scope > .empty')) === '\u2014')
              .map((item) => flatten(item.querySelector(':scope > b'))),
          ],
          // How many headings stand above the first tile strip (VD-83).
          beforeTiles: (() => {
            const strip = main?.querySelector('dl.stats')
            return strip
              ? [...main.querySelectorAll('h2')].filter((h2) => h2.compareDocumentPosition(strip) & Node.DOCUMENT_POSITION_FOLLOWING).length
              : null
          })(),
          sections: [...(main?.querySelectorAll('h2') ?? [])].map(named),
          // A table's source line under its box rather than in its band
          // (VD-86): the paragraph either half used to print there.
          // A figure's numbers are a table too, and theirs is in their band;
          // on a figure, a loose line could also follow the figure itself.
          loose: [...(main?.querySelectorAll('.table-wrap + p.source-note, .table-wrap + p.faint, figure.figure + p.source-note, figure.figure + p.faint') ?? [])].map(flatten),
          // What a screen reader's list of controls reads (DP-30, DP-31):
          // each disclosure's name - its face and the hidden name a fold
          // carries, the closed face only, as the open one is hidden while
          // closed - and each link's name with where it goes. A link in a
          // table is named by its row as well as by its words (2.4.4, in
          // context), and a register lists 1,196 races under 52 names, so the
          // links read are the ones that stand alone.
          disclosures: [...(main?.querySelectorAll('summary') ?? [])].map((summary) => {
            const copy = summary.cloneNode(true)
            for (const face of copy.querySelectorAll('.fold-less')) face.remove()
            return flatten(copy)
          }),
          // AF-98: the notes that stand in the open, outside every
          // disclosure, table and recorded disagreement.
          notes: [...(main?.querySelectorAll('p.note, p.source-note, p.faint, p.muted') ?? [])]
            .filter((note) => !note.closest('details, table, aside, .note-box'))
            .map(flatten),
          links: [...(main?.querySelectorAll('a[href]') ?? [])].filter((a) => !a.closest('table')).map((a) => [
            (a.getAttribute('aria-label') ?? flatten(a)).replace(/\s+/g, ' ').trim(),
            a.getAttribute('href'),
          ]),
          // AF-100: the words around the tables - every paragraph, note box,
          // figure note, quotation, list item, note nav and table footer
          // outside the header, the tables and the tile strips, which are
          // compared on their own - as [the h2 it falls under, or '' above
          // the first, its text], in document order. Both halves print a
          // table's footer in a span in its band (VD-86). A block inside
          // another is read as part of the outer one, so a note box is read
          // whole.
          prose: (() => {
            const BLOCKS = 'p, .note-box, nav.note, figcaption, blockquote, li, .table-foot > span'
            const headings = [...(main?.querySelectorAll('h2') ?? [])]
            const out = []
            for (const block of main?.querySelectorAll(BLOCKS) ?? []) {
              if (block.closest('article.page > header, table, dl.stats, summary')) continue
              if (block.parentElement?.closest(BLOCKS)) continue
              const words = flatten(block)
              if (!words) continue
              const above = headings.filter((h2) => h2.compareDocumentPosition(block) & Node.DOCUMENT_POSITION_FOLLOWING).at(-1)
              out.push([above ? named(above) : '', words])
            }
            return out
          })(),
        }
      }
      const parsed = new DOMParser().parseFromString(html, 'text/html')
      return [read(parsed.querySelector('#prerendered main')), read(document.querySelector('#root main'))]
    }
    const flat = (value) => {
      let text = unescaped(value)
      let previous
      do {
        previous = text
        text = text.replace(/<[^>]+>/g, '')
      } while (text !== previous)
      return text.replace(/\s+/g, ' ').trim()
    }
    const wrong = []
    const drawn = []
    // Home's season block follows the calendar (AF-135): its app is read at
    // the static half's clock, in a context of its own, so the two halves
    // are compared in one state whatever day this runs.
    const atBuild = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale: 'en-GB' })
    await atBuild.clock.setFixedTime(STATIC_NOW)
    const homeTab = await atBuild.newPage()
    for (const route of ROUTES) {
      const html = await (await fetch(`${BASE}${route}`)).text()
      const served = {
        title: flat((html.match(/<title>([\s\S]*?)<\/title>/) ?? ['', ''])[1]),
        h1: flat(
          (html.split('<div id="prerendered">')[1]?.match(/<h1[^>]*>([\s\S]*?)<\/h1>/) ?? ['', ''])[1],
        ),
      }
      const tab = route === '/' ? homeTab : page
      if (route === '/') {
        await homeTab.goto(`${BASE}/`, { waitUntil: 'domcontentloaded' })
        // The index is drawn once every query has answered.
        await homeTab.waitForSelector('#root main .board.index', { timeout: 60000 })
      } else await go(route)
      const app = await tab.evaluate(() => ({
        title: document.title,
        h1: document.querySelector('#root main h1')?.textContent.replace(/\s+/g, ' ').trim() ?? '',
      }))
      if (!served.h1) wrong.push(`${route}: the static page opens on no h1`)
      else if (!app.h1) wrong.push(`${route}: the app opens on no h1`)
      else if (app.h1 !== served.h1) wrong.push(`${route}: h1 \u2014 app \u201c${app.h1}\u201d, static \u201c${served.h1}\u201d`)
      else if (app.title !== served.title)
        wrong.push(`${route}: title \u2014 app \u201c${app.title}\u201d, static \u201c${served.title}\u201d`)

      const [fromStatic, fromApp] = await tab.evaluate(readBoth, html)
      drawn.push({ route, fromStatic, fromApp })
    }
    await atBuild.close()
    if (wrong.length === 0) {
      pass(`all ${ROUTES.length} routes carry one h1 and one document title across both renderers`)
    } else {
      for (const message of wrong.slice(0, 6)) fail(message)
      if (wrong.length > 6) fail(`\u2026and ${wrong.length - 6} more`)
    }

    // The header, child for child: the eyebrow, the h1, the lede and the
    // aside - a stepper, a photograph, a livery band - in the same order and
    // the same words (DP-03). The static page drew no eyebrow and no band,
    // and on most entity pages put the lede under the tiles.
    const headers = drawn.filter(({ route }) => !HEADER_DIFFERS.has(route))
    const headerWrong = headers.filter(({ fromStatic, fromApp }) => fromStatic.header.join(' | ') !== fromApp.header.join(' | '))
    if (headerWrong.length === 0) pass(`all ${headers.length} routes open on the same header in both renderers, eyebrow to aside`)
    for (const { route, fromStatic, fromApp } of headerWrong.slice(0, 6)) {
      const at = fromApp.header.findIndex((child, i) => child !== fromStatic.header[i])
      fail(`${route}: header child ${at + 1} \u2014 app \u201c${fromApp.header[at] ?? '(none)'}\u201d, static \u201c${fromStatic.header[at] ?? '(none)'}\u201d`)
    }

    // A table's source line is drawn in its footer band, in both halves
    // (docs/design-system.md section 3, the text-width rule, kind 2).
    const loose = drawn.flatMap(({ route, fromStatic, fromApp }) => [
      ...fromStatic.loose.map((words) => `${route}, the static page: \u201c${words}\u201d`),
      ...fromApp.loose.map((words) => `${route}, the app: \u201c${words}\u201d`),
    ])
    if (loose.length === 0) pass(`on all ${drawn.length} routes, no table's source line sits under its box in either renderer`)
    for (const message of loose.slice(0, 6)) fail(`a source line under its table rather than in its band \u2014 ${message}`)

    // The tile strips, label and value (DP-02).
    const tileText = (strips, dropped = new Set()) =>
      strips.map((strip) => strip.filter(([label]) => !dropped.has(label)).map((tile) => tile.join('=')).join(' | ')).join(' || ')
    const tilesWrong = drawn.filter(({ fromStatic, fromApp }) => tileText(fromStatic.tiles) !== tileText(fromApp.tiles, APP_TILES))
    if (tilesWrong.length === 0) {
      pass(`all ${drawn.length} routes draw the same tile strips in both renderers, but the tile only a browser can fill`)
    }
    for (const { route, fromStatic, fromApp } of tilesWrong.slice(0, 6)) {
      fail(`${route}: tiles \u2014 app \u201c${tileText(fromApp.tiles, APP_TILES)}\u201d, static \u201c${tileText(fromStatic.tiles)}\u201d`)
    }

    // Every strip carries its name, in both halves (VD-88; section 3, Tile
    // strip, and the aim in section 7).
    const strips = drawn.flatMap(({ route, fromStatic, fromApp }) => [
      ...fromStatic.stripNames.map((name) => [route, 'the static page', name]),
      ...fromApp.stripNames.map((name) => [route, 'the app', name]),
    ])
    const unnamed = strips.filter(([, , name]) => name !== TILE_STRIP_NAME)
    if (strips.length > 0 && unnamed.length === 0) {
      pass(`all ${strips.length} tile strips on ${drawn.length} routes are a group named \u201c${TILE_STRIP_NAME}\u201d in both renderers`)
    } else if (strips.length === 0) {
      fail('no tile strip was read on any route, so none could be checked for its name')
    }
    for (const [route, half, name] of unnamed.slice(0, 6)) {
      fail(`${route}, ${half}: a tile strip named ${name === null ? 'nothing' : `\u201c${name}\u201d`}, not \u201c${TILE_STRIP_NAME}\u201d`)
    }

    // A value nobody has established is the em dash, in both halves, and not
    // a tile dropped (VD-88): no entry is credited with the 2021 Belgian Grand
    // Prix's fastest lap.
    // Read on its own rather than added to ROUTES, whose prose comparison
    // differs on this round for a reason of its own (VD-101 #1027).
    await go('/races/2021/12')
    const [dashStatic, dashApp] = await page.evaluate(readBoth, await (await fetch(`${BASE}/races/2021/12`)).text())
    for (const [half, read] of [['the static page', dashStatic], ['the app', dashApp]]) {
      is((read?.dashed ?? []).join(', '), 'Fastest lap', `/races/2021/12, ${half}: the fastest lap nobody is credited with is an em dash tile`)
    }

    // The sections, in order (section 8, test 5), but what is declared.
    let declared = 0
    const sectionsWrong = Object.keys(SECTIONS)
      .filter((route) => !ROUTES.includes(route))
      .map((route) => `${route} is declared in SECTIONS and never visited, so its declaration can never fail \u2014 add it to ROUTES`)
    for (const { route, fromStatic, fromApp } of drawn) {
      const known = SECTIONS[route] ?? {}
      const names = (list) => new Set((list ?? []).map(([name]) => name))
      const appOnly = names([...(known.app ?? []), ...(known.moved ?? [])])
      const staticOnly = names([...(known.static ?? []), ...(known.moved ?? [])])
      for (const name of appOnly) if (!fromApp.sections.includes(name)) sectionsWrong.push(`${route}: the app no longer has the declared \u201c${name}\u201d \u2014 delete it from SECTIONS`)
      for (const name of staticOnly) if (!fromStatic.sections.includes(name)) sectionsWrong.push(`${route}: the static page no longer has the declared \u201c${name}\u201d \u2014 delete it from SECTIONS`)
      declared += appOnly.size + staticOnly.size
      const a = fromApp.sections.filter((name) => !appOnly.has(name))
      const s = fromStatic.sections.filter((name) => !staticOnly.has(name))
      if (a.join(' | ') !== s.join(' | ')) {
        const at = a.findIndex((name, i) => name !== s[i])
        sectionsWrong.push(`${route}: section ${at + 1} \u2014 app \u201c${a[at] ?? '(none)'}\u201d, static \u201c${s[at] ?? '(none)'}\u201d`)
      }
    }
    if (sectionsWrong.length === 0) {
      pass(`all ${drawn.length} routes have the same sections in the same order in both renderers, but the ${declared} declared`)
    }
    for (const message of sectionsWrong.slice(0, 8)) fail(message)
    if (sectionsWrong.length > 8) fail(`\u2026and ${sectionsWrong.length - 8} more`)

    // One section order per page type (section 4, VD-83), in each half on
    // its own, so that a page both halves draw the same wrong way still
    // fails: the photographs, in one place on every type, straight before
    // where the page comes from - they sat in five; on a circuit the winners
    // before the layouts, on all 80 rather than the 13 with a timeline; and
    // on a car the tiles under the h1 with no heading above them, where this
    // year's chassis opened on its photographs.
    const PHOTOS = new Set(['Photographs', RACE_PHOTOGRAPHS_TITLE, RACE_CARS_TITLE, CIRCUIT_GALLERY_TITLE])
    // The entity and event pages section 4 sets an order for; /data/quality
    // has a section of photograph counts, which is not a strip.
    const TYPED = new Set(['drivers', 'constructors', 'circuits', 'seasons', 'cars', 'races', 'grands-prix'])
    const orderWrong = []
    const pictured = new Set()
    let held = 0
    for (const { route, fromStatic, fromApp } of drawn) {
      const type = route.split('/')[1]
      if (!TYPED.has(type) || route.split('/').length < 3) continue
      for (const [half, read] of [['the app', fromApp], ['the static page', fromStatic]]) {
        const names = read.sections
        const photos = names.flatMap((name, i) => (PHOTOS.has(name) ? [i] : []))
        if (photos.length) {
          pictured.add(type)
          held++
          const next = names[photos.at(-1) + 1]
          if (photos.some((at, k) => k > 0 && at !== photos[k - 1] + 1) || next !== LABELS.provenance) {
            orderWrong.push(`${route}, ${half}: the photographs are followed by \u201c${next ?? '(nothing)'}\u201d, not \u201c${LABELS.provenance}\u201d \u2014 ${names.join(' \u00b7 ')}`)
          }
        }
        if (type === 'circuits') {
          held++
          const wins = names.indexOf('Most wins here')
          const layouts = names.indexOf('Every layout raced here')
          if (layouts >= 0 && wins >= 0 && layouts < wins) orderWrong.push(`${route}, ${half}: the layouts come before the winners \u2014 ${names.join(' \u00b7 ')}`)
        }
        if (type === 'cars') {
          held++
          if (read.beforeTiles !== 0) orderWrong.push(`${route}, ${half}: ${read.beforeTiles ?? 'no strip, so no'} heading(s) above the tiles`)
        }
      }
    }
    for (const type of ['cars', 'circuits', 'constructors', 'seasons', 'races']) {
      if (!pictured.has(type)) orderWrong.push(`no /${type}/ route here shows a photograph, so their place is never read \u2014 add one to ROUTES`)
    }
    if (orderWrong.length === 0) pass(`one section order per page type: ${held} reads of photographs, circuits and cars, in both halves (VD-83)`)
    for (const message of orderWrong.slice(0, 8)) fail(message)
    if (orderWrong.length > 8) fail(`\u2026and ${orderWrong.length - 8} more`)

    // ONE VOCABULARY (VD-81, DP-05; docs/design-system.md section 8, test 7),
    // on the pages as drawn, in both halves: no tile label and no heading is
    // a word LABELS replaced, every entity page ends on the one provenance
    // heading, and its eyebrow opens on its type (IA-09). conventions.mjs
    // holds the source to the same list; this holds what reaches a reader.
    const TYPES = [
      [/^\/seasons\/\d+$/, 'Season'],
      [/^\/races\/\d+\/\d+$/, 'Race'],
      [/^\/drivers\/[^/]+$/, 'Driver'],
      [/^\/constructors\/[^/]+$/, 'Constructor'],
      [/^\/circuits\/[^/]+$/, 'Circuit'],
      [/^\/cars\/[^/]+$/, 'Car'],
      [/^\/grands-prix\/[^/]+$/, 'Grand Prix'],
    ]
    const vocabularyWrong = []
    let entityPages = 0
    for (const { route, fromStatic, fromApp } of drawn) {
      const type = TYPES.find(([pattern]) => pattern.test(route))?.[1]
      if (type) entityPages += 1
      for (const [half, read] of [['app', fromApp], ['static', fromStatic]]) {
        for (const [label] of read.tiles.flat()) {
          if (label in REPLACED) vocabularyWrong.push(`${route} (${half}): the tile \u201c${label}\u201d is \u201c${REPLACED[label]}\u201d`)
        }
        for (const heading of read.sections) {
          if (heading in REPLACED || /\bon the record\b/i.test(heading)) {
            vocabularyWrong.push(`${route} (${half}): the heading \u201c${heading}\u201d is \u201c${LABELS.provenance}\u201d`)
          }
        }
        if (!type || (half === 'static' && HEADER_DIFFERS.has(route))) continue
        if (!read.sections.includes(LABELS.provenance)) vocabularyWrong.push(`${route} (${half}): no \u201c${LABELS.provenance}\u201d section`)
        const eyebrow = read.header.find((child) => child.startsWith('p.eyebrow '))?.slice('p.eyebrow '.length)
        if (!eyebrow || !(eyebrow === type || eyebrow.startsWith(`${type} \u00b7 `))) {
          vocabularyWrong.push(`${route} (${half}): the eyebrow \u201c${eyebrow ?? '(none)'}\u201d does not open on \u201c${type}\u201d`)
        }
      }
    }
    if (vocabularyWrong.length === 0) {
      pass(`all ${drawn.length} routes use one vocabulary in both renderers, and all ${entityPages} entity pages open on their type and end on \u201c${LABELS.provenance}\u201d`)
    }
    for (const message of vocabularyWrong.slice(0, 8)) fail(message)
    if (vocabularyWrong.length > 8) fail(`\u2026and ${vocabularyWrong.length - 8} more`)

    // THE WORDS AROUND THE TABLES (AF-100), section by section: the static
    // tables are compared with the app's row for row in the next section,
    // and the header, the tiles and the headings above, but the prose
    // between them was not - and
    // that is where the two halves drifted: "0 wins" where the app says
    // nothing is established (#779), a note left in one renderer after its
    // drawing moved (#829), a curated block only one renderer wrote (#906).
    // A section is matched by its heading, so a declared move (`moved` in
    // SECTIONS) is compared where each half put it, and a section only one
    // half heads is the section check's business above, prose and all.
    const SAYS_WHY = 'the static page says what needs a browser'
    const SLICE = 'the static /races is a declared leading slice, and says so'
    const AS_TABLE = 'the static half draws the chart as a table of its rows, which says how many and wears no colours'
    const PROSE_DRIFT = '#1000'
    const characteristics = (id) => one('SELECT characteristics FROM circuits WHERE id = ?', id)
    const LEADERS_LINE = / The (?:fifteen|\d+) with the most(?:: those level with the fifteenth are all here)?\.$/
    // What is declared, by route. `half` is the one that has the words, or
    // 'both' for a section whose prose is set aside in each. `drop`: a
    // paragraph only that half has, by its opening words or a pattern it
    // matches. `trim`: a phrase that half adds to the paragraph opening
    // with `at`, which both have, cut before the rest is compared. Neither:
    // the whole section, which must still differ. Every declaration must
    // still match - its paragraph there, its phrase in it - or it fails and
    // asks to be deleted, but for `optional`, which the data decides.
    const PROSE = {
      // Between seasons only: the days to the opener are counted at the
      // reader's date, which the static page does not know (#1694).
      '/': [
        {
          half: 'app',
          section: homePlateNow()?.name ?? '',
          drop: /^\d+ days? to the first race of \d{4}$/,
          why: 'a count of days is the reader’s, not the build’s',
          optional: true,
        },
      ],
      '/seasons/2026': [
        { half: 'app', section: '', drop: 'The grid: ', why: PROSE_DRIFT },
        // While a round is next, and where its circuit has a trace: the
        // static circuit pages state it (CR-33), this section not yet.
        { half: 'app', section: NEXT_HEADING, drop: 'Traced from OpenStreetMap', why: '#1384', optional: true },
      ],
      '/seasons/1976': [{ half: 'app', section: '', drop: 'The grid: ', why: PROSE_DRIFT }],
      '/races': [{ half: 'static', section: '', drop: /^[\d,]+ championship Grands Prix\. The \d+ most recently run/, why: SLICE }],
      '/compare': [{ half: 'static', section: '', drop: 'Choosing the two drivers needs JavaScript', why: SAYS_WHY }],
      '/circuits/monza': [{ half: 'static', section: '', drop: characteristics('monza'), why: PROSE_DRIFT }],
      '/circuits/monaco': [
        { half: 'static', section: '', drop: characteristics('monaco'), why: PROSE_DRIFT },
      ],
      '/cars': [
        { half: 'both', section: 'The cars with a page of their own', why: PROSE_DRIFT },
      ],
      '/cars/lotus-72b': [{ half: 'static', section: '', drop: 'One of the design family', why: PROSE_DRIFT }],
      '/records': [
        { half: 'static', section: LEADERBOARDS, at: DRIVER_WINS_FIGURE.note, trim: LEADERS_LINE, why: AS_TABLE },
        { half: 'static', section: LEADERBOARDS, at: DRIVER_POLES_FIGURE.note, trim: LEADERS_LINE, why: AS_TABLE },
        { half: 'static', section: CONSTRUCTORS_HEADING, at: CONSTRUCTOR_WINS_FIGURE.note, trim: LEADERS_LINE, why: AS_TABLE },
        {
          half: 'app',
          section: CONSTRUCTORS_HEADING,
          at: CONSTRUCTOR_WINS_FIGURE.note,
          trim: / Coloured as of each team’s last win: [^.]*\.(?: A hollow bar has no colour on record\.)?$/,
          why: AS_TABLE,
        },
      ],
      '/data': ['', 'The files', 'As JSON', 'What explains it', 'How far to trust it', 'What you may do with it', 'Ask it something'].map(
        (section) => ({ half: 'both', section, why: PROSE_DRIFT }),
      ),
      '/data/quality': [
        { half: 'app', section: 'Career totals against published ones', drop: /^\d+ of \d+ drivers do not reconcile exactly/, why: PROSE_DRIFT },
      ],
      '/data/sources': [
        { half: 'app', section: 'What a licence cost, or bought', drop: 'The ODbL obligation is confined to a separate file.', why: PROSE_DRIFT },
      ],
      '/data/sql': [
        { half: 'static', section: '', drop: 'Running the console needs JavaScript', why: CONSOLE },
        { half: 'app', section: '', drop: 'Nothing you type can break anything.', why: CONSOLE },
      ],
    }
    const where = (route, section) => `${route} “${section || '(above the first heading)'}”`
    const proseWrong = Object.keys(PROSE)
      .filter((route) => !ROUTES.includes(route))
      .map((route) => `${route} is declared in PROSE and never visited, so its declaration can never fail — add it to ROUTES`)
    let paragraphs = 0
    let proseDeclared = 0
    for (const { route, fromStatic, fromApp } of drawn) {
      const known = SECTIONS[route] ?? {}
      const oneSided = new Set([...(known.app ?? []), ...(known.static ?? [])].map(([name]) => name))
      // The citation names the address it was read at, and the static page
      // was written for the site's, as the Citation section allows for.
      const byHeading = (list, half) => {
        const out = new Map()
        for (const [section, words] of list) {
          if (oneSided.has(section)) continue
          out.set(section, [...(out.get(section) ?? []), half === 'static' ? words.replaceAll('https://lapledger.org', BASE) : words])
        }
        return out
      }
      const halves = { app: byHeading(fromApp.prose, 'app'), static: byHeading(fromStatic.prose, 'static') }
      for (const d of PROSE[route] ?? []) {
        proseDeclared += 1
        const at = `${where(route, d.section)} (${d.half}, ${d.why})`
        if (d.drop === undefined && d.trim === undefined) {
          const [a, s] = [halves.app.get(d.section) ?? [], halves.static.get(d.section) ?? []]
          if (a.join(' | ') === s.join(' | ')) proseWrong.push(`${at}: the two halves read the same now — delete it from PROSE`)
          halves.app.delete(d.section)
          halves.static.delete(d.section)
          continue
        }
        const list = halves[d.half].get(d.section) ?? []
        const matches = (words) => (d.drop instanceof RegExp ? d.drop.test(words) : words.startsWith(d.drop))
        if (d.drop !== undefined) {
          const i = list.findIndex(matches)
          if (i >= 0) list.splice(i, 1)
          else if (!d.optional) proseWrong.push(`${at}: no longer has the declared “${d.drop}” — delete it from PROSE`)
        } else {
          const i = list.findIndex((words) => words.startsWith(d.at))
          const trimmed = i >= 0 ? list[i].replace(d.trim, '') : null
          if (i >= 0 && trimmed !== list[i]) list[i] = trimmed
          else if (!d.optional) proseWrong.push(`${at}: no paragraph opening “${d.at}” carries the declared ${d.trim} — delete it from PROSE`)
        }
      }
      for (const section of new Set([...halves.app.keys(), ...halves.static.keys()])) {
        const [a, s] = [halves.app.get(section) ?? [], halves.static.get(section) ?? []]
        paragraphs += Math.max(a.length, s.length)
        const at = a.findIndex((words, i) => words !== s[i])
        const differ = at >= 0 ? at : a.length < s.length ? a.length : -1
        if (differ >= 0) {
          proseWrong.push(
            `${where(route, section)}, paragraph ${differ + 1} — app “${a[differ] ?? '(none)'}”, static “${s[differ] ?? '(none)'}”`,
          )
        }
      }
    }
    if (proseWrong.length === 0) {
      pass(`all ${drawn.length} routes say the same ${paragraphs} paragraphs, notes and list items, section by section, in both renderers, but the ${proseDeclared} declared`)
    }
    for (const message of proseWrong.slice(0, 8)) fail(message)
    if (proseWrong.length > 8) fail(`…and ${proseWrong.length - 8} more`)

    // THE NOTES IN THE OPEN (AF-98; docs/design-system.md section 5): on a
    // reader's page, in each half, a note is OPEN_WORDS words at most, and
    // what it leaves out is behind its disclosure. The method pages are
    // where the full accounts stand. Then every prerendered page of those
    // types, since a generated note is as long as the row behind it.
    const METHOD_PAGE = /^\/(?:data|about|changes)(?:\/|$)/
    const wordsIn = (text) => text.split(/\s+/).length
    const notesLong = []
    let notesRead = 0
    for (const { route, fromStatic, fromApp } of drawn) {
      if (METHOD_PAGE.test(route)) continue
      for (const [half, read] of [['app', fromApp], ['static', fromStatic]]) {
        notesRead += read.notes.length
        for (const words of read.notes) {
          if (wordsIn(words) > OPEN_WORDS) notesLong.push(`${route} (${half}): ${wordsIn(words)} words in the open — “${words}”`)
        }
      }
    }
    atLeast(notesRead, 100, 'notes standing in the open, read on the smoke routes')
    let sheets = 0
    const shutAway = /<(details|table|aside)\b(?:(?!<\1\b)[\s\S])*?<\/\1>|<div class="note-box"[\s\S]*?<\/div>/g
    const sweep = (dir) => {
      for (const entry of readdirSync(dir)) {
        const full = join(dir, entry)
        if (statSync(full).isDirectory()) {
          if (!(dir === join(web, 'dist') && ['api', 'data', 'about', 'changes', 'assets'].includes(entry))) sweep(full)
          continue
        }
        if (!entry.endsWith('.html')) continue
        sheets += 1
        let body = (readFileSync(full, 'utf8').split('<div id="prerendered">')[1] ?? '').split('</main>')[0]
        for (let before = null; before !== body; ) {
          before = body
          body = body.replace(shutAway, '')
        }
        for (const [, inner] of body.matchAll(/<p class="(?:note|source-note|faint|muted)\b[^"]*">([\s\S]*?)<\/p>/g)) {
          const words = flat(inner)
          if (wordsIn(words) > OPEN_WORDS) notesLong.push(`${relative(join(web, 'dist'), full)}: ${wordsIn(words)} words in the open — “${words}”`)
        }
      }
    }
    sweep(join(web, 'dist'))
    atLeast(sheets, 3000, 'prerendered pages read for long notes')
    if (notesLong.length === 0) pass(`no note in the open is over ${OPEN_WORDS} words on a reader's page: ${notesRead} on the smoke routes, and all ${sheets} prerendered pages`)
    for (const message of notesLong.slice(0, 8)) fail(message)
    if (notesLong.length > 8) fail(`…and ${notesLong.length - 8} more`)

    // A DISCLOSURE OR A LINK SAYS WHAT IT OPENS (DP-30, DP-31): no two
    // disclosures on a page share a name, and no name is given to two links
    // that go to different places - twelve "How it is derived" on /records,
    // five "The numbers behind this chart" and twenty "Maintainer's note" on
    // /data/quality read alike out of context. In both halves.
    const namesWrong = []
    for (const { route, fromStatic, fromApp } of drawn) {
      for (const [half, read] of [['app', fromApp], ['static', fromStatic]]) {
        const seen = new Set()
        for (const name of read.disclosures) {
          if (seen.has(name)) namesWrong.push(`${route} (${half}): two disclosures named \u201c${name}\u201d`)
          seen.add(name)
        }
        const targets = new Map()
        for (const [name, to] of read.links) {
          if (!name) continue
          // One address however it is spelled: the register holds a licence's
          // deed as http and https, with and without its closing slash.
          const where = (to ?? '').replace(/^https?:/, '').replace(/\/$/, '')
          targets.set(name, new Set([...(targets.get(name) ?? []), where]))
        }
        for (const [name, where] of targets) {
          if (where.size > 1) namesWrong.push(`${route} (${half}): \u201c${name}\u201d names ${where.size} links to different places`)
        }
      }
    }
    if (namesWrong.length === 0) pass(`no two disclosures, and no two links to different places, share a name on any of ${drawn.length} routes in either renderer`)
    for (const message of namesWrong.slice(0, 8)) fail(message)
    if (namesWrong.length > 8) fail(`\u2026and ${namesWrong.length - 8} more`)
  })

  await section('Static tables are the app’s tables', async () => {
    {
      // esc() in prerender.js writes exactly these five entities, and the
      // app's textContent has the characters themselves. &amp; last, so an
      // escaped ampersand does not turn into a second round of decoding.
      const decode = (html) =>
        unescaped(html.replace(/<[^>]+>/g, ''))
          .replace(/\s+/g, ' ')
          .trim()

      // The first table after the h2 given, or the page's first table: its
      // headers, and every row.
      const staticTable = (html, heading) => {
        // prerender.js escapes the apostrophe in "Drivers' standings". A
        // heading may carry its section's address and a count, as the records
        // families do (WK-08); neither is part of its name.
        const escaped = heading?.replace(/&/g, '&amp;').replace(/'/g, '&#39;').replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
        const from = heading
          ? html.search(new RegExp(`<h2(?: id="[^"]*")?>${escaped}(?: <span class="count">[^<]*</span>)?</h2>`))
          : 0
        if (from < 0) return null
        const start = html.indexOf('<table>', from)
        const end = html.indexOf('</table>', start)
        if (start < 0 || end < 0) return null
        const markup = html.slice(start, end)
        const cells = (row, tag) =>
          [...row.matchAll(new RegExp(`<${tag}[^>]*>([\\s\\S]*?)</${tag}>`, 'g'))].map((m) => decode(m[1]))
        const body = markup.slice(markup.indexOf('<tbody>'))
        // A body cell is a <td> or, for the column that names the row, a
        // <th scope="row"> (AX-21); both are cells of the row, in order.
        const bodyCells = (row) => [...row.matchAll(/<(td|th)[^>]*>([\s\S]*?)<\/\1>/g)]
        // A row may carry a class - the leader's (VD-105) - as DataTable's may.
        const first = body.match(/<tr(?:\s[^>]*)?>([\s\S]*?)<\/tr>/)?.[1] ?? ''
        return {
          // AX-17: the name the table gives assistive technology, which is the
          // heading above it in both halves. Read from the whole slice, not
          // from the head: a <caption> is a child of <table>, before <thead>.
          caption: decode((markup.match(/<caption[^>]*>([\s\S]*?)<\/caption>/) ?? ['', ''])[1]),
          heads: cells(markup.slice(0, markup.indexOf('</thead>')), 'th'),
          rows: [...body.matchAll(/<tr(?:\s[^>]*)?>([\s\S]*?)<\/tr>/g)].map((m) => bodyCells(m[1]).map((c) => decode(c[2]))),
          rowHeads: bodyCells(first)
            .map((c, i) => (c[1] === 'th' && /scope="row"/.test(c[0]) ? i : -1))
            .filter((i) => i >= 0),
        }
      }

      // The app's table under the same heading, or its first table that is not
      // a chart's own; `figure` asks for the chart's own instead. The sort
      // arrow is markup, not part of a header.
      const appTable = (heading, { tab = page, figure = false } = {}) =>
        tab.evaluate(({ heading, figure }) => {
          const main = document.querySelector('#root main')
          const clean = (node) => node.textContent.replace(/[▲▼]/g, '').replace(/\s+/g, ' ').trim()
          let scope = main
          if (heading) {
            // The heading itself, or it and a count, before any heading it
            // merely opens: "Champions" is not the "Championships" family.
            const h2s = [...main.querySelectorAll('h2')]
            const h2 =
              h2s.find((h) => clean(h) === heading || clean(h).startsWith(`${heading} `)) ??
              h2s.find((h) => clean(h).startsWith(heading))
            scope = h2?.closest('section') ?? h2?.parentElement ?? null
          }
          const wrap = [...(scope?.querySelectorAll('.table-wrap') ?? [])].find((n) => Boolean(n.closest('figure.figure')) === figure)
          const table = wrap?.querySelector('table')
          if (!table) return null
          return {
            caption: table.querySelector('caption') ? clean(table.querySelector('caption')) : '',
            heads: [...table.querySelectorAll('thead th')].map(clean),
            rows: [...table.querySelectorAll('tbody tr')].map((tr) => [...tr.children].map(clean)),
            rowHeads: [...(table.querySelector('tbody tr')?.children ?? [])]
              .map((c, i) => (c.tagName === 'TH' && c.getAttribute('scope') === 'row' ? i : -1))
              .filter((i) => i >= 0),
            // The whole table's count, shown or paged away.
            total: Number(wrap.dataset.rows),
          }
        }, { heading: heading ?? null, figure })

      // `prefix`: the static table is a declared leading slice of the app's,
      // as /races says in its lede ("the 200 most recently run"); every other
      // static table holds every row.
      //
      // `clock`: read the app at that instant, in a tab of its own, for a
      // table whose cells follow the calendar - the register's ages (AF-193)
      // - so the comparison is of the static half's day (STATIC_NOW) and does
      // not depend on the day it runs. UTC, so the reader's day is that day.
      //
      // `figure`: the heading's table is a chart's own, under *The numbers
      // behind this chart* in the app.
      const same = async (route, h1, heading, { prefix = false, clock = null, figure = false } = {}) => {
        const html = await (await fetch(`${BASE}${route}`)).text()
        const served = staticTable(html, heading)
        let app = null
        if (clock === null) {
          await go(route, h1)
          app = await appTable(heading, { figure })
        } else {
          const at = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale: 'en-GB', timezoneId: 'UTC' })
          await at.clock.setFixedTime(clock)
          const tab = await at.newPage()
          await tab.goto(`${BASE}${route}`, { waitUntil: 'domcontentloaded' })
          await tab.waitForFunction(() => !document.getElementById('prerendered'), null, { timeout: 60000 })
          await tab.waitForSelector('#root main .table-wrap', { timeout: 20000 })
          app = await appTable(heading, { tab, figure })
          await at.close()
        }
        const where = heading ? `${route} “${heading}”` : route
        truthy(served && app, `${where}: both renderers carry the table`)
        if (!served || !app) return
        is(served.heads.join(' | '), app.heads.join(' | '), `${where}: the static headers are the app’s, in order`)
        // AX-17. Unnamed, a table announces itself as "table, 10 columns, 862
        // rows"; the two halves take the name from the same heading, so the
        // check is that it is there and that it is the same one.
        truthy(app.caption, `${where}: the app’s table names itself — “${app.caption}”`)
        is(served.caption, app.caption, `${where}: the static table gives the same name`)
        // AX-21. The cell that says which row this is: there is one, and the
        // two halves put it in the same column.
        truthy(app.rowHeads.length > 0, `${where}: the app’s rows are named by a row header`)
        is(served.rowHeads.join(','), app.rowHeads.join(','), `${where}: the static row headers are the app’s columns`)
        if (prefix) {
          truthy(
            served.rows.length > 0 && served.rows.length <= app.total,
            `${where}: the static table is a leading slice of the app’s ${app.total} rows — ${served.rows.length}`,
          )
        } else is(served.rows.length, app.total, `${where}: the static table holds every row the app’s does`)
        const shown = Math.min(app.rows.length, served.rows.length)
        const differ = app.rows.slice(0, shown).findIndex((r, k) => r.join(' | ') !== served.rows[k].join(' | '))
        if (differ < 0) pass(`${where}: all ${shown} shown rows read the same, cell for cell`)
        else
          fail(
            `${where}: row ${differ + 1} differs — app “${app.rows[differ].join(' | ')}”, static “${served.rows[differ].join(' | ')}”`,
          )
      }

      await same('/drivers', 'Drivers', undefined, { clock: STATIC_NOW })
      // Hamilton, not a driver who split a season between two teams: the
      // Amon's four two-team seasons put a group_concat in the constructor
      // cell; sql.js and node:sqlite agree on its order today, and this is
      // what notices if a SQLite bump makes them disagree.
      await same('/drivers/hamilton', 'Hamilton', 'Season by season')
      await same('/drivers/amon', 'Chris Amon', 'Season by season')
      // PD-43. Senna's thirteen pairings, and Brabham's 176, which page in the
      // app at 100 and are all on the static page: the comparison is of every
      // row the app holds, not of the page it happens to show.
      await same('/drivers/senna', 'Ayrton Senna', 'Team-mates')
      await same('/drivers/brabham', 'Sir Jack Brabham', 'Team-mates')
      // LV-03: a practice-only driver across several seasons, whose sessions
      // the static page must list in the order the app sorts them.
      await same('/drivers/felipe-drugovich', 'Felipe Drugovich', 'Practice sessions')
      // VD-87: every entry of a career, where the static page listed only the
      // wins - Hamilton's run to several pages of the app's 100.
      await same('/drivers/senna', 'Ayrton Senna', 'Every entry')
      await same('/drivers/hamilton', 'Hamilton', 'Every entry')
      await same('/records', 'Records', 'Championships')
      await same('/records', 'Records', 'Wins')
      // VD-87: the two tables after the families, which the static page left out.
      await same('/records', 'Records', 'Champions')
      await same('/records', 'Records', 'Grand slams')
      // CR-100: the latest decade's leaders, whose cut and order both halves
      // take from queries/records.js and read through two SQLites.
      await same('/records', 'Records', DECADE_TITLE, { figure: true })

      // Rung two: the seasons list, a season's calendar and its two standings
      // tables - headed by the shared rule, so the check asks for the heading
      // the season in progress actually gets - and the races list.
      const open = runningSeason()
      await same('/seasons', 'Seasons')
      if (open) {
        // Newest first, so the top row is the latest season the register
        // holds - which is a calendar, not a leaderboard, whenever one has
        // been announced ahead of the season being run. Both rows are
        // checked, and the two must not read alike (IA-17).
        const listed = (await appTable(null))?.rows ?? []
        const rowFor = (year) => listed.find((r) => String(r[0]) === String(year))?.join(' | ') ?? ''
        const newest = one('SELECT MAX(year) FROM seasons')
        truthy(
          rowFor(open.year).includes(SO_FAR),
          `the season in progress carries its leader on /seasons, marked “${SO_FAR}”`,
        )
        if (newest !== open.year) {
          const ahead = rowFor(newest)
          truthy(
            String(listed[0]?.[0]) === String(newest) && ahead.includes(NOT_YET_RUN) && !ahead.includes(SO_FAR),
            `/seasons opens on ${newest}, a calendar announced and “${NOT_YET_RUN}”`,
          )
        }
        const after = one("SELECT MAX(after_round) FROM standings WHERE year = ? AND table_type = 'drivers'", open.year)
        // The entry list is a table of the season being run, so it is here
        // and on no other season page.
        await same(`/seasons/${open.year}`, String(open.year), 'On the grid')
        await same(`/seasons/${open.year}`, String(open.year), 'The calendar')
        await same(`/seasons/${open.year}`, String(open.year), standingsHeading("Drivers'", true, after))
        await same(`/seasons/${open.year}`, String(open.year), standingsHeading("Constructors'", true, after))
      }
      const done = one(
        "SELECT MAX(year) FROM seasons s WHERE drivers_champion IS NOT NULL AND NOT EXISTS (SELECT 1 FROM races r WHERE r.year = s.year AND r.status <> 'completed')",
      )
      await same(`/seasons/${done}`, String(done), 'The calendar')
      await same(`/seasons/${done}`, String(done), standingsHeading("Drivers'", false))
      await same(`/seasons/${done}`, String(done), 'Who entered')
      await same('/races', 'Races', null, { prefix: true })
      {
        // Run first: the list opens on the last race run, not the next one scheduled.
        const first = (await appTable(null))?.rows[0]?.join(' | ') ?? ''
        truthy(first && !first.includes(NOT_YET_RUN), 'the races list opens on the last race run')
        // Then the races still to come, soonest first across seasons as well as
        // within one (AF-44): the season term once ran newest first for both.
        const next = db
          .prepare("SELECT r.year, r.round FROM races r JOIN race_results rr ON rr.id = r.id WHERE r.status = 'scheduled' ORDER BY r.year, r.round")
          .all()
          .map((r) => `${r.year} | ${r.round}`)
        if (next.length) {
          const rowsAre = (n) => page.waitForFunction((n) => document.querySelector('#root main .table-wrap')?.dataset.rows === String(n), n, { timeout: 10000 })
          await page.click('[role="group"][aria-label="Filter races by status"] button:has-text("Scheduled")')
          await rowsAre(next.length)
          const shown = ((await appTable(null))?.rows ?? []).map((r) => r.slice(0, 2).join(' | '))
          is(shown[0], next[0], `the scheduled races open on the next one to be run, ${next[0]}`)
          is(shown.join(' / '), next.slice(0, shown.length).join(' / '), 'the scheduled races run in calendar order')
          await page.click('[role="group"][aria-label="Filter races by status"] button:has-text("All")')
        } else pass('no race is scheduled, so there is no calendar order to check')
      }
      // Rung three: the three remaining registers.
      await same('/constructors', 'Constructors')
      await same('/circuits', 'Circuits', 'Every venue')
      await same('/grands-prix', 'Grands Prix')
      await same('/grands-prix/french', 'French Grand Prix', 'Where it has been held')
      await same('/grands-prix/french', 'French Grand Prix', 'Most wins')
      await same('/grands-prix/french', 'French Grand Prix', 'Every edition')
      // The car an entrant ran where no constructor row exists (AF-64).
      await same('/grands-prix/indianapolis-500', 'Indianapolis 500', 'Every edition')
      // An event with a round still to come, whose Winner and Car cells say
      // so in both halves.
      {
        const upcoming = one("SELECT gp_id FROM races WHERE status = 'scheduled' ORDER BY year, round LIMIT 1")
        if (upcoming) {
          const name = one('SELECT name FROM grands_prix WHERE id = ?', upcoming)
          await same(`/grands-prix/${upcoming}`, name, 'Where it has been held')
          await same(`/grands-prix/${upcoming}`, name, 'Every edition')
        }
      }
      await same('/cars', 'Cars', 'The chassis register')
      // Rung four: a race page's tables - a sprint weekend with knock-out
      // qualifying, a pre-2006 race with one time per driver, and the shared
      // drive whose "shared" mark both renderers must carry. The pit-stop
      // section's two tables, the stint figure's and the pit order under an
      // h3, are compared row for row by its own section (PD-56), since this
      // helper reads the first table under an h2 and the app's first that is
      // not a figure's, which there are two different tables.
      const gp = (year, round) => one('SELECT name_used FROM races WHERE year = ? AND round = ?', year, round)
      const sprintRound = one("SELECT MIN(r.round) FROM races r WHERE r.year = 2026 AND r.sprint = 1 AND r.status = 'completed'")
      if (sprintRound) {
        for (const heading of ['Classification', 'Qualifying', 'Sprint', 'Sprint qualifying', 'Practice 1']) {
          await same(`/races/2026/${sprintRound}`, gp(2026, sprintRound), heading)
        }
      } else fail('no completed 2026 sprint weekend to compare the race tables on')
      // LV-03: a practice sheet with a driver who never started a race on it,
      // whose dagger and spoken meaning both halves must carry the same.
      const marked = db
        .prepare(`SELECT r.year, r.round, p.session FROM practice p JOIN races r ON r.id = p.race_id
                    JOIN drivers d ON d.id = p.driver_id WHERE d.practice_only = 1
                   ORDER BY r.year DESC, r.round DESC LIMIT 1`)
        .get()
      // The two sessions a weekend no longer runs, each one sheet, static
      // against app: a warm-up (1984-2003) and a pre-qualifying (1977-1992).
      for (const session of ['warm_up', 'pre_qualifying']) {
        const at = db
          .prepare(`SELECT r.year, r.round FROM practice p JOIN races r ON r.id = p.race_id
                     WHERE p.session = ? ORDER BY r.year DESC, r.round DESC LIMIT 1`)
          .get(session)
        await same(`/races/${at.year}/${at.round}`, gp(at.year, at.round), Object.fromEntries(PRACTICE_SESSIONS)[session])
      }
      if (marked) {
        const title = Object.fromEntries(PRACTICE_SESSIONS)[marked.session]
        await same(`/races/${marked.year}/${marked.round}`, gp(marked.year, marked.round), title)
      } else fail('no practice sheet carries a practice-only driver')
      await same('/races/1976/9', gp(1976, 9), 'Qualifying')
      await same('/races/1955/1', gp(1955, 1), 'Classification')
      // Rung five: a constructor's and a circuit's three tables each.
      for (const heading of ['Season by season', 'Every win', 'Cars built']) await same('/constructors/ferrari', 'Ferrari', heading)
      for (const heading of ['Most wins here', 'Constructors here', 'Every race here']) {
        await same('/circuits/silverstone', 'Silverstone', heading)
      }
      // A venue with a race still to run: its row has a "not yet run" mark and
      // no winning car, which is where a column keyed "constructor" once found
      // Object.prototype.constructor and printed "[object Object]".
      const pending = db.prepare("SELECT c.id, c.name FROM circuits c JOIN races r ON r.circuit_id = c.id WHERE r.status = 'scheduled' ORDER BY r.round LIMIT 1").get()
      if (pending) await same(`/circuits/${pending.id}`, pending.name, 'Every race here')
      // Rung six: the car page - a car whose variants are separate chassis, and
      // a chassis with a page of its own - and the reference and data pages.
      await same('/cars/lotus-72', 'Lotus', 'Variants')
      await same('/cars/lotus-72', 'Lotus', 'Every entry')
      await same('/cars/mclaren-mp4-4', 'McLaren MP4/4', 'Every entry')
      for (const heading of [
        'Engine formulae',
        'Scoring systems',
        'Regulation changes',
        'Regulation limits',
        'Technical innovations',
        'Governance',
        'Tyre suppliers',
      ]) {
        await same('/eras', 'Eras', heading)
      }
      for (const heading of ['The seasons', 'Engine formulae', 'Regulation changes', 'Technical innovations']) {
        await same('/eras/2014', 'The hybrid era', heading)
      }
      for (const heading of ['Glossary', 'People']) await same('/reference/glossary', 'Glossary', heading)
      for (const heading of ['What a licence cost, or bought', 'The source registry', 'Photograph licences']) {
        await same('/data/sources', 'Sources', heading)
      }
      for (const heading of [
        'The confidence ladder',
        'Disagreements kept rather than resolved',
        'Career totals against published ones',
        'Circuit geometry',
        'Where a result cannot be attributed to a car',
        'Rows nobody has checked',
      ]) {
        await same('/data/quality', 'Data quality', heading)
      }
    }

  })

  // ------------------------------------------------------- accessibility (axe)

  await section('Accessibility (axe-core, WCAG 2.2 AA)', async () => {
    // Deterministic, and free. The accessibility critic in .claude/agents/
    // reads pages with a language model and costs tens of thousands of tokens
    // a run; this asks axe-core the questions that have a mechanical answer —
    // a control with no name, a contrast ratio, a heading order, an ARIA
    // attribute its role does not take — on one page of each kind, so the
    // critic is left the judgement calls. Every rule axe tags for WCAG 2.0,
    // 2.1 and 2.2 at levels A and AA; best-practice rules are not gates.
    //
    // A violation names the rule, the count and the first node, which is
    // what a fix needs.
    //
    // Each page is read three ways (CR-30): in the app at 1280 px; in the app
    // at 375 px, the phone width, where a control drawn smaller is where
    // target-size (2.5.8) is likeliest to fail; and as the static page the
    // server sends, with none of the app run, which is the whole of the site
    // to a reader whose script never runs and what everyone else reads until
    // the app takes over. And the search palette is read once, open, since it is the one
    // modal on the site and none of the pages has it open.
    const { default: AxeBuilder } = await import('@axe-core/playwright')
    // What fails today, each with the item that will fix it: [the rule, the
    // label of the one read it is declared on, how many nodes it fails on
    // there, the item]. A declared violation is passed over rather than
    // failed, and only at that count, so a second node failing the same rule
    // on the same read is not hidden behind the first; a declaration that
    // matches nothing on a run fails, so the list cannot outlive its cause.
    // Every read here runs whenever this section does, so a run that misses
    // a declaration has fixed it.
    const DECLARED = [['scrollable-region-focusable', '/circuits/silverstone, the static page', 1, 'AX-33 (#1529)']]
    const declaredSeen = new Set()
    const audit = async (tab, label) => {
      const { violations } = await new AxeBuilder({ page: tab })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
        .analyze()
      const open = violations.filter((v) => {
        const declared = DECLARED.find(([rule, at, nodes]) => rule === v.id && at === label && nodes === v.nodes.length)
        if (declared) declaredSeen.add(declared)
        return !declared
      })
      if (open.length === 0) {
        pass(`${label}: no ${open.length < violations.length ? 'undeclared ' : ''}WCAG 2.2 AA violations`)
        return
      }
      for (const v of open) {
        const where = v.nodes[0]?.target?.join(' ') ?? ''
        fail(`${label}: ${v.id} (${v.impact}) — ${v.help}; ${v.nodes.length} node${v.nodes.length === 1 ? '' : 's'}, e.g. ${where}`)
      }
    }
    const race = one('SELECT name_used FROM races WHERE year = 1976 AND round = 9')
    const pages = [
      ['/', null],
      ['/drivers', 'Drivers'],
      ['/drivers/senna', 'Ayrton Senna'],
      ['/seasons/1976', '1976'],
      ['/races/1976/9', race],
      ['/constructors/ferrari', 'Ferrari'],
      ['/circuits/silverstone', 'Silverstone'],
      ['/cars/mclaren-mp4-4', 'McLaren MP4/4'],
      ['/records', 'Records'],
      ['/data/sql', 'SQL console'],
      // PD-43: two pickers, two tables and a sentence, none of which the
      // pages above have in that arrangement.
      ['/compare?a=senna&b=prost', 'Ayrton Senna and Alain Prost'],
      // The one page here that is prose and nothing else - no table, no
      // query, six sections and a way onward - which is a shape none of
      // the nine above covers.
      ['/about', 'About'],
    ]
    for (const [route, heading] of pages) {
      await go(route, heading)
      await audit(page, route)
    }

    // The palette open with results in it, over the last page above: the
    // field, the listbox and the options are what is read, and none of them
    // exists until a search has run.
    await openPalette(page)
    await page.fill('.palette input', 'senna')
    await page.waitForSelector('#palette-results li a[href^="/drivers/"]', { timeout: 10000 })
    await audit(page, 'the search palette, open with results')
    await page.keyboard.press('Escape')
    await page.waitForFunction(() => !document.querySelector('.palette'), null, { timeout: 5000 })

    await page.setViewportSize({ width: 375, height: 812 })
    try {
      for (const [route, heading] of pages) {
        await go(route, heading)
        await audit(page, `${route} at 375 px`)
      }
    } finally {
      await page.setViewportSize({ width: 1280, height: 900 })
    }

    // The static page as served. Not a context with JavaScript off, the way
    // the sections above read it: axe-core runs inside the page, and on one
    // with script off it ran for six minutes and did not finish. So script
    // stays on and the app's bundle is refused, which leaves nothing of the
    // app's to run and the prerendered HTML as the whole of the page.
    const noApp = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale: 'en-GB' })
    await noApp.route(`${BASE}/assets/*.js`, (route) => route.abort())
    try {
      const plain = await noApp.newPage()
      for (const [route] of pages) {
        await plain.goto(`${BASE}${route}`, { waitUntil: 'load' })
        // Both, because the app's handover removes #prerendered only once
        // the database is ready, seconds after load: a prerendered main
        // alone would also be there with the app running beside it, were the
        // abort above ever to stop matching the bundle.
        truthy(await plain.$('#prerendered main'), `${route}, the static page: served with its prerendered main`)
        is(await plain.$eval('#root', (root) => root.childElementCount), 0, `${route}, the static page: and nothing of the app's in #root`)
        await audit(plain, `${route}, the static page`)
      }
    } finally {
      await noApp.close()
    }
    for (const declared of DECLARED) {
      truthy(declaredSeen.has(declared), `the declared ${declared[0]} on ${declared[1]}, ${declared[2]} node, is still there to declare (${declared[3]})`)
    }
  })

  /*
   * AF-101. A page that runs wider than its box at a phone's or a tablet's
   * width was found by a reviewer on routes and widths nobody had chosen to
   * test: the race classification at 768 and 1000 (#906, #944), a figure
   * title clipped at 360 (#817), the footer grid at 1440 (#883), a hover box
   * outside its figure at 400 (#875). So every route the sections above
   * reached through go() is read here at four widths, in both renderers -
   * the app after the handover and the static page as the server sent it,
   * with no script - and held to two things: the document does not scroll
   * sideways, and no element outside a horizontal scroller has content
   * running past its own box. A scroller (overflow-x auto or scroll:
   * `.table-scroll`, the schema's DDL) is where width is meant to go, so what
   * is inside one is not read, nor what is inside a table, whose cells grow
   * to their content and whose own width its container answers for. A box
   * that ends its text in an ellipsis has said that it cuts. Everything else
   * that overflows is named, innermost first, with the child that ran out of
   * it where one did.
   *
   * It runs whatever --only selects, over the routes the selected sections
   * visited, so a page's own run sweeps that page. One app navigation and one
   * static load per route, the two halves side by side (and a navigation
   * between, where a route differs from the one before only in its query or
   * hash); each width after the first is a resize.
   */
  await section('Every route fits its width  (320, 375, 768 and 1180, both renderers: AF-101)', async () => {
    const WIDTHS = [320, 375, 768, 1180]
    // What runs past its box today, each with the item that will remove it:
    // [what the finding names, the one route it is declared on or null for
    // any, the item]. A page that scrolls sideways is declared only where
    // the same read found a declared box running over and nothing
    // undeclared. A declaration that matches nothing on a whole run fails,
    // so the list cannot outlive its cause - whether the CSS was fixed or
    // the data stopped reaching it; a subset may not visit the route, so it
    // is not held to that.
    // None today: AF-110 (#1005) removed the six it was written with.
    const DECLARED = []
    const overflowing = () => {
      const named = (el) => {
        const own = (node) => `${node.tagName.toLowerCase()}${node.id ? `#${node.id}` : ''}${[...node.classList].map((c) => `.${c}`).join('')}`
        const chain = [own(el)]
        for (let node = el.parentElement; node && chain.length < 3 && node !== document.body; node = node.parentElement) chain.unshift(own(node))
        return chain.join(' > ')
      }
      // What is visually hidden - .sr-only, a skip link at rest - is cut to
      // a pixel by clip-path and still counts in an ancestor's scroll width:
      // left in, it read the box around a race's table scroller as some
      // 500 px over at 320, where nothing showed. It is set aside while the
      // page is read, and put back. Only a clip on a box a pixel or less
      // wide is that kind; a clip on a visible box is read like any other.
      const hidden = [...document.body.querySelectorAll('*')].filter(
        (el) => el instanceof HTMLElement && getComputedStyle(el).clipPath !== 'none' && el.getBoundingClientRect().width <= 1,
      )
      const display = hidden.map((el) => el.style.display)
      for (const el of hidden) el.style.display = 'none'
      const out = []
      // True when el, or something inside it, was reported, so that its
      // ancestors - whose boxes the same content runs past - are not.
      const walk = (el) => {
        const style = getComputedStyle(el)
        if (style.display === 'none') return false
        if (style.overflowX === 'auto' || style.overflowX === 'scroll' || el.tagName === 'TABLE') return false
        let inner = false
        for (const child of el.children) if (child instanceof HTMLElement && walk(child)) inner = true
        if (inner) return true
        const over = el.scrollWidth - el.clientWidth
        if (el.clientWidth === 0 || over <= 1 || style.textOverflow === 'ellipsis') return false
        const edge = el.getBoundingClientRect().left + el.clientLeft + el.clientWidth
        const child = [...el.children].find((c) => c.getBoundingClientRect().right > edge + 1)
        out.push(`${named(el)} by ${over} px${child ? `, ${named(child).split(' > ').at(-1)} running out of it` : ''}`)
        return true
      }
      // Every box's width read once and thrown away before the walk:
      // Chromium can answer an element's first scrollWidth after a resize
      // with its width at the previous one. /constructors/sauber's static
      // page at 1180 read a photograph at 352 px, its 768 width, on the
      // first ask and 272 on the next, inside a 274 px figure (#1543). An
      // overflow that is real reads the same twice, so this drops nothing
      // the sweep should catch.
      const settle = (el) => {
        void el.scrollWidth
        for (const child of el.children) settle(child)
      }
      settle(document.body)
      walk(document.body)
      const page = document.documentElement.scrollWidth - window.innerWidth
      hidden.forEach((el, i) => {
        el.style.display = display[i]
      })
      return { page, out }
    }
    const read = async (target, width) => {
      await target.setViewportSize({ width, height: 900 })
      // The app redraws a chart from its width, a frame or two after the
      // resize; the static page has no script to wait for. Both wait for
      // the web fonts: at `load` they are still arriving, and text read in
      // the fallback faces runs over by other amounts and in other boxes.
      if (target === page) await target.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))))
      await target.evaluate(() => document.fonts.ready)
      return target.evaluate(overflowing)
    }
    // A section that drives its own pages and never calls go() - Landing,
    // for one - leaves nothing to sweep. Under --only that is the selection,
    // not a defect, and is said out loud rather than failed (CR-88); a full
    // run that visited nothing still fails the floor below.
    if (ONLY.length && visited.size === 0) {
      console.log(`  NOTE  [${current}] the selected sections visited no route through go(), so there was nothing to read`)
      return
    }
    const noJs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: WIDTHS[0], height: 900 } })
    const plain = await noJs.newPage()
    const routes = [...visited]
    const wrong = []
    const used = new Set()
    let declared = 0
    try {
      for (const route of routes) {
        await page.setViewportSize({ width: WIDTHS[0], height: 900 })
        // go() knows a new page by its h1 changing; a route that differs
        // from the one on screen only in its query or its hash may keep the
        // same h1, and go() would wait out its ten seconds before reading
        // it. A page of another kind in between makes the change visible.
        const path = (to) => new URL(to, BASE).pathname
        if (path(page.url()) === path(route)) await go(path(route) === '/about' ? '/' : '/about')
        await Promise.all([go(route), plain.goto(`${BASE}${route}`, { waitUntil: 'load' })])
        for (const width of WIDTHS) {
          const halves = await Promise.all([read(page, width), read(plain, width)])
          for (const [half, found] of [['app', halves[0]], ['static', halves[1]]]) {
            const undeclared = []
            for (const what of found.out) {
              // The box itself, not the child named after it, and whole names
              // from the end of its chain: `a > b` is not `a > blockquote`.
              const box = what.split(' by ')[0].split(' > ')
              const known = DECLARED.findIndex(
                ([names, on]) => names.split(' > ').every((name, i, all) => box.at(i - all.length) === name) && (on === null || on === route),
              )
              if (known >= 0) {
                used.add(known)
                declared += 1
              } else undeclared.push(what)
            }
            if (found.page > 0) {
              if (undeclared.length === 0 && found.out.length > 0) declared += 1
              else undeclared.unshift(`the page scrolls sideways by ${found.page} px`)
            }
            for (const what of undeclared) wrong.push(`${route} at ${width} (${half}): ${what}`)
          }
        }
      }
    } finally {
      await noJs.close()
      await page.setViewportSize({ width: 1280, height: 900 })
    }
    atLeast(routes.length, 1, `routes read at ${WIDTHS.join(', ')} px in both renderers`)
    if (wrong.length === 0) pass(`none of them scrolls sideways or runs past a box outside a scroller${declared ? `, but the ${declared} declared` : ''}`)
    else {
      for (const message of wrong.slice(0, 12)) fail(message)
      if (wrong.length > 12) fail(`…and ${wrong.length - 12} more`)
    }
    if (ONLY.length === 0) {
      const gone = DECLARED.filter((_, i) => !used.has(i))
      if (gone.length === 0 && DECLARED.length > 0) pass(`all ${DECLARED.length} declarations still match something, so none has outlived its cause`)
      for (const [names, on, item] of gone) fail(`${names}${on ? ` on ${on}` : ''} is declared (${item}) and no longer runs past its box — remove the declaration`)
    }
  })

  // ------------------------------------------------------- console cleanliness

  await section('Console', async () => {
    // A missing photograph is a Commons request this test cannot control; a
    // failure inside the app is not.
    const real = consoleErrors.filter(siteError)
    if (real.length === 0) pass('no errors logged during the run')
    else for (const message of real) fail(`console error: ${message}`)

    // The policy, as the host is given it and as this run was served it
    // (AF-76). The second is what makes the refusal count below mean
    // anything: a preview that served no policy would refuse nothing.
    const hostFile = readFileSync(join(web, 'dist', '_headers'), 'utf8')
    truthy(
      hostFile.includes(`/*\n  ${POLICY_HEADER}: ${POLICY}\n`),
      `the host is given scripts/headers.js's policy for every path, as ${POLICY_HEADER}`,
    )
    const served = (await fetch(`${BASE}/`)).headers.get('content-security-policy')
    is(served, POLICY, 'and the preview served it enforced, so that a refusal below is one the site would lose')
    const unique = [...new Set(refusals)]
    if (unique.length === 0) pass('the content security policy refused nothing on any page the run opened')
    for (const message of unique.slice(0, 12)) fail(`refused: ${message}`)
    if (unique.length > 12) fail(`…and ${unique.length - 12} more refusals`)
  })
} finally {
  await browser?.close()
  db.close()
  stop()
}

// A subset that passes is not a site that passes; the summary says so
// rather than reading like a clean bill of health. A pattern that matched
// nothing ran Boot, the width sweep and Console only, which is not a subset
// of anything the caller asked for: a mistyped route must read red, not
// green.
if (ONLY.length && matched === 0) {
  fail(`--only ${ONLY.join(' ')} matched no section heading; \`--list\` prints them`)
}
const scope = skipped ? ` — ${skipped} section${skipped === 1 ? '' : 's'} skipped by --only` : ''
console.log(
  failures.length === 0
    ? `\nAll checks passed: ${passed} checks${scope}.\n`
    : `\n${failures.length} check${failures.length === 1 ? '' : 's'} failed, ${passed} passed${scope}.\n`,
)
process.exit(failures.length === 0 ? 0 : 1)
