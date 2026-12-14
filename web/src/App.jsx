import { useEffect, useRef, useState } from 'react'
import { BrowserRouter, Link, Navigate, NavLink, Route, Routes, useLocation, useNavigationType } from 'react-router-dom'
import Boot from './components/Boot.jsx'
import { DateText, RaceDates } from './components/Dates.jsx'
import Search from './components/Search.jsx'
import SearchKey from './components/SearchKey.jsx'
import { Result } from './components/States.jsx'
import ThemeToggle from './components/Theme.jsx'
import { currentProgress } from './data/client.js'
import { useQuery } from './data/useQuery.js'
import { coverageYears, raceDates, span } from './lib/format.js'
import { OUTLINE_CREDIT } from './lib/outline.js'
import { CHECKED_LABEL, LAST_CHECKED } from './lib/refresh.js'
import {
  DATELINE_BUILT,
  DATELINE_NEXT,
  DATELINE_VERSION,
  FOOTER_EM_DASH,
  FOOTER_PRIVACY,
  FOOTER_PRIVACY_LINK,
  IN_THIS_TAB_ANCHOR,
  NAMES,
  REPORT_ASK,
  REPORT_LINK,
  REPORT_URL,
} from './lib/site.js'

import { DATELINE_RACE } from './queries/home.js'
import Home from './pages/Home.jsx'
import Seasons from './pages/Seasons.jsx'
import Season from './pages/Season.jsx'
import Races from './pages/Races.jsx'
import Race from './pages/Race.jsx'
import Drivers from './pages/Drivers.jsx'
import Driver from './pages/Driver.jsx'
import Compare from './pages/Compare.jsx'
import Constructors from './pages/Constructors.jsx'
import Constructor from './pages/Constructor.jsx'
import Circuits from './pages/Circuits.jsx'
import Circuit from './pages/Circuit.jsx'
import GrandsPrix from './pages/GrandsPrix.jsx'
import GrandPrix from './pages/GrandPrix.jsx'
import Cars from './pages/Cars.jsx'
import Car from './pages/Car.jsx'
import Records from './pages/Records.jsx'
import Record from './pages/Record.jsx'
import Changes from './pages/Changes.jsx'
import Data from './pages/Data.jsx'
import Eras from './pages/Eras.jsx'
import Era from './pages/Era.jsx'
import Quality from './pages/Quality.jsx'
import Sources from './pages/Sources.jsx'
import Glossary from './pages/Glossary.jsx'
import Sql from './pages/Sql.jsx'
import About from './pages/About.jsx'
import OnThisDay from './pages/OnThisDay.jsx'
import NotFound from './pages/NotFound.jsx'

const NAV = [
  { to: '/seasons', label: 'Seasons' },
  { to: '/races', label: 'Races' },
  { to: '/drivers', label: 'Drivers' },
  { to: '/constructors', label: 'Constructors' },
  { to: '/circuits', label: 'Circuits' },
  { to: '/cars', label: 'Cars' },
  { to: '/records', label: 'Records' },
  { to: '/data', label: 'Data' },
]

function Wordmark() {
  // The span is the database's, from the manifest: Boot draws Chrome only
  // once the database is open, so the manifest is always in hand here, and
  // scripts/prerender.js reads the same register for the static masthead.
  // It was typed, and went stale a season at a time (SD-12).
  const years = coverageYears(currentProgress().manifest?.coverage)
  return (
    <Link to="/" className="wordmark">
      {/* A chequered field, four by four, cropped to the panel with no
          padding: the cells run to the edge so the mark reads as cloth
          rather than as an icon in a box. One cell carries the accent —
          the checked fact — and it never moves. Below 24px the field is
          redrawn three by three with the centre cell marked, because 8px
          cells fall under a device pixel and turn to mush. */}
      <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="3" fill="currentColor" />
        <rect width="8" height="8" fill="var(--panel)" />
        <rect x="16" width="8" height="8" fill="var(--panel)" />
        <rect x="8" y="8" width="8" height="8" fill="var(--panel)" />
        <rect x="24" y="8" width="8" height="8" fill="var(--panel)" />
        <rect y="16" width="8" height="8" fill="var(--panel)" />
        <rect x="16" y="16" width="8" height="8" fill="var(--accent)" />
        <rect x="8" y="24" width="8" height="8" fill="var(--panel)" />
        <rect x="24" y="24" width="8" height="8" fill="var(--panel)" />
      </svg>
      <span>
        <b>Lap Ledger</b>
        <span>{span(years?.from, years?.to)} · every championship race</span>
      </span>
    </Link>
  )
}

/**
 * The dateline under the masthead (IA-30): the database's version and build
 * from the manifest, which Boot has in hand before Chrome draws, and the next
 * race from the database, which answers a moment later on the same line - one
 * line high whatever it holds (app.css), so nothing under it moves when it
 * does. prerender.js's chrome() writes the same line. Off below --bp-tablet,
 * where the masthead already takes two rows before the h1.
 */
function Dateline() {
  const manifest = currentProgress().manifest
  const state = useQuery(DATELINE_RACE)
  const race = state.data?.rows?.[0] ?? null
  return (
    <div className="dateline">
      <p>
        <span>
          {DATELINE_VERSION}
          {manifest?.version ?? '—'}
          {DATELINE_BUILT}
          <DateText iso={manifest?.built} />
        </span>
        {race && (
          <span>
            {DATELINE_NEXT}{' '}
            <Link to={`/races/${race.year}/${race.round}`}>{NAMES.race(race.year, race.name_used).headline}</Link>
            {raceDates(race) !== null && (
              <>
                , <RaceDates race={race} />
              </>
            )}
          </span>
        )}
      </p>
    </div>
  )
}

/**
 * The path the document was loaded at, router-relative.
 *
 * Read at import time, which is before main.jsx runs anything: Boot does not
 * render Chrome until the database is open, and a click on the static page in
 * the meantime is held as a route change, so the pathname at ScrollToTop's
 * first render is NOT reliably the one the reader arrived at.
 */
const LANDING = (() => {
  if (typeof window === 'undefined') return null
  const base = (import.meta.env.BASE_URL ?? '/').replace(/\/$/, '')
  const path = window.location.pathname
  return (base && path.startsWith(base) ? path.slice(base.length) : path) || '/'
})()

/**
 * Send the reader to the top when the route changes, as a page load would —
 * or to the section the address names, on this page or another — and never
 * on the arrival, which main.jsx's handOver() places.
 *
 * Boot renders this only once the database is open, which is the same instant
 * main.jsx's handOver() removes the prerendered page and puts back the offset
 * it read just before. The first effect ran against the app's first pathname
 * and raced that restore; on the circuit pages the reset won, so a reader
 * thirteen seconds into a 7,000 px page was returned to y = 0 by an event
 * they did not cause, four runs out of four.
 *
 * The arrival is the path the document loaded at, not merely the first render:
 * a reader who clicked through the static page before the database opened is
 * on their second page by the time this mounts, and that one IS a route change
 * — the offset they had belongs to the page they left, and handOver() drops it
 * for the same reason. The flag is left standing rather than cleared on the
 * arrival, so navigating back to the landing path later still goes to the top,
 * and so dev's doubled StrictMode pass reaches the same answer as a build.
 */
function ScrollToTop() {
  const { pathname, search, hash, key } = useLocation()
  const navigation = useNavigationType()
  const first = useRef(true)
  // null, not the first address, so the first run is a route change like any
  // other and the arrival rule below decides it.
  const previous = useRef(null)
  // `key` is new on every navigation, so the same link clicked twice runs
  // this twice; it is depended on for the change it marks, not read.
  // biome-ignore lint/correctness/useExhaustiveDependencies: key marks a navigation
  useEffect(() => {
    const was = previous.current
    previous.current = { pathname, search }
    if (was?.pathname === pathname) {
      // A link to a section of the page already open - the footer's, read on
      // /data itself - is a navigation the router makes and scrolls nothing
      // for: a PUSH, or a REPLACE when the address is already the link's. A
      // register or the console rewriting its own query is a REPLACE too, and
      // is told apart by the query having changed: it must not pull the
      // reader to a fragment on every keystroke. A fragment the browser
      // navigated to itself, an in-page <a href="#x"> or Back and Forward, is
      // a POP it has scrolled already, and Back to no fragment at all must not
      // jump the reader to the top.
      const linked = navigation === 'PUSH' || (navigation === 'REPLACE' && was.search === search)
      return hash && linked ? seekFragment(hash) : undefined
    }
    if (first.current && pathname === LANDING) return
    first.current = false
    window.scrollTo(0, 0)
    return hash ? seekFragment(hash) : undefined
  }, [pathname, search, hash, key, navigation])
  return null
}

/**
 * Scroll to the element a fragment names, once it is drawn.
 *
 * A link into another page's section - every footer's to /data's account of
 * what leaves this tab (IA-31) - names a section the new page has not drawn
 * yet: its rows arrive a frame or more after the route changes. So look for it
 * each frame, for about two seconds, and go there once it is drawn; a fragment
 * that never appears, or does not decode, leaves the reader where they are.
 * html's scroll-padding-top keeps the target clear of the masthead. Returns
 * the effect's cleanup.
 */
function seekFragment(hash) {
  let id
  try {
    id = decodeURIComponent(hash.slice(1))
  } catch {
    return undefined
  }
  let frame = 0
  let tries = 0
  const seek = () => {
    const target = document.getElementById(id)
    if (target) target.scrollIntoView()
    else if (++tries < 120) frame = requestAnimationFrame(seek)
  }
  seek()
  return () => cancelAnimationFrame(frame)
}

/**
 * An address that moved, still answering.
 *
 * The search and the hash travel with it: /reference/sql?q=… is the SQL
 * console's permalink, and a site that asks to be cited cannot let a
 * citation stop resolving because a section was renamed.
 */
function Moved({ to }) {
  const { search, hash } = useLocation()
  return <Navigate to={{ pathname: to, search, hash }} replace />
}

/**
 * The season being run, at an address that does not change.
 *
 * `/now` is the one URL a returning reader can type and a link can point at
 * without going stale each January. It redirects rather than rendering: a
 * season already has an address, and a second address for the same page is
 * the thing a canonical tag exists to undo.
 *
 * The year is `meta.current_season` - the season data/current.py declares is
 * being run - and NOT the newest year in the file. The registers already hold
 * 2027, which has run no race, so MAX(year) would send the reader to an empty
 * season; schema.sql's views anchor on the same row for the same reason.
 *
 * Unlike the four Moved addresses this one has to ask the database, so it
 * cannot be a plain <Navigate>. Nearly every reader meets it before the app
 * exists anyway: scripts/prerender.js writes a static redirecting page at
 * /now, and that one answers on a cold arrival without opening f1.db at all.
 * With no row to read - which verify.py does not allow into a built database
 * - the seasons index is the honest answer rather than /seasons/undefined.
 */
function Now() {
  const { search, hash } = useLocation()
  const state = useQuery("SELECT value FROM meta WHERE key = 'current_season'")
  return (
    <Result state={state} context="The season being run could not be read">
      {(data) => {
        const year = data?.rows?.[0]?.value
        if (!year) return <Navigate to="/seasons" replace />
        return <Navigate to={{ pathname: `/seasons/${year}`, search, hash }} replace />
      }}
    </Result>
  )
}

function Footer() {
  const manifest = currentProgress().manifest
  return (
    <footer className="sitefoot">
      <div className="sitefoot-inner">
        {/* A line each, and the full account one link away (IA-31, #981):
            this was a 170-word essay on every page. prerender.js's chrome()
            writes the same four lines, and smoke.mjs holds the two to it. */}
        <div>
          <p>
            {FOOTER_PRIVACY}{' '}
            <Link to={{ pathname: '/data', hash: `#${IN_THIS_TAB_ANCHOR}` }}>{FOOTER_PRIVACY_LINK}</Link>.
          </p>
          <p>
            {FOOTER_EM_DASH} <Link to="/data/quality">How far to trust it</Link> ·{' '}
            <Link to="/data/sql">write your own query</Link> ·{' '}
            <Link to="/changes">what changed</Link> ·{' '}
            <Link to="/about">who publishes this</Link>.
          </p>
          {/* The inbound channel. A reader who spots a wrong value is the
              adversarial cross-check this project cannot generate for itself,
              and until SD-04 the site gave them nowhere to say so. What
              becomes of a report - recorded, not resolved by picking a side -
              is REPORT_PROMISE, on /about, one link along this footer. */}
          <p>
            {REPORT_ASK} <a href={REPORT_URL}>{REPORT_LINK}</a>.
          </p>
          <p className="faint">
            Race data from <a href="https://github.com/f1db/f1db">F1DB</a> (CC BY 4.0), prose and
            registers from Wikipedia (CC BY-SA 4.0), circuit geometry ©{' '}
            <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL
            1.0), photographs from Wikimedia Commons under the licence shown with each.{' '}
            {OUTLINE_CREDIT}. <Link to="/data/sources">Full credits</Link>. Unaffiliated with
            Formula One, the FIA or any team.
          </p>
        </div>
        <dl>
          <dt>Database</dt>
          <dd>v{manifest?.version ?? '—'}</dd>
          <dt>Built</dt>
          <dd>
            <DateText iso={manifest?.built} />
          </dd>
          {/* When the pipeline last looked, beside when the data last moved.
              A build date alone cannot tell a quiet week from a dead refresh
              (SD-25); this is a committed source constant rather than a row
              in meta, because BUILT is deliberately not a clock [D-01]. */}
          <dt>{CHECKED_LABEL}</dt>
          <dd>
            <DateText iso={LAST_CHECKED} />
          </dd>
          <dt>Digest</dt>
          <dd>
            <code>{manifest?.digest ?? '—'}</code>
          </dd>
          <dt>Size</dt>
          <dd>
            {manifest ? `${(manifest.bytes / 1024 / 1024).toFixed(1)} MB` : '—'}
            {manifest?.gzipBytes
              ? ` (${(manifest.gzipBytes / 1024 / 1024).toFixed(1)} MB over the wire)`
              : ''}
          </dd>
          <dt>This load</dt>
          <dd>{manifest?.cached ? 'from your browser store' : 'downloaded'}</dd>
        </dl>
      </div>
    </footer>
  )
}

/**
 * Close the search palette when the route changes.
 *
 * `Search` closes itself on Escape, on a backdrop mousedown and on picking a
 * result - `go()` calls `onClose()` before `navigate()` - but a navigation
 * that happens by any other route left it standing over a page it was never
 * opened against, and browser Back with the palette open did the same. A
 * modal is about the page it was opened on, and the page has gone.
 *
 * It sits beside ScrollToTop, with the rest of what a route change means,
 * rather than inside Chrome: subscribing Chrome itself to the location would
 * re-render the masthead and the footer on every navigation to do it.
 * `setSearching` is a useState setter, so it is stable and the effect runs on
 * the pathname alone. On the arrival it sets false over false, which React
 * discards.
 */
function CloseSearchOnNavigate({ setSearching }) {
  const { pathname } = useLocation()
  // biome-ignore lint/correctness/useExhaustiveDependencies: the pathname is the trigger, not an input - the effect runs on each navigation, as above
  useEffect(() => {
    setSearching(false)
  }, [pathname, setSearching])
  return null
}

function Chrome() {
  const [searching, setSearching] = useState(false)

  useEffect(() => {
    // Cmd/Ctrl+K, and nothing without a modifier. A bare `/` opened search
    // here too, as a single-character shortcut nobody could turn off (WCAG
    // 2.1.4, AX-15); it is gone rather than made optional, because this
    // chord already did the same thing. Either modifier on any platform:
    // SearchKey only chooses which one to name.
    const onKey = (event) => {
      if ((event.key === 'k' || event.key === 'K') && (event.metaKey || event.ctrlKey)) {
        event.preventDefault()
        setSearching(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  // VD-89. A table's column heads stick under the masthead, and the
  // masthead's height is the width's and the font's - one row from 768 px,
  // two on a phone, its wordmark a line shorter below 1180 - so it is
  // measured rather than typed, and written where app.css reads it.
  const masthead = useRef(null)
  useEffect(() => {
    const el = masthead.current
    if (!el) return undefined
    const root = document.documentElement
    const write = () => root.style.setProperty('--masthead-height', `${el.getBoundingClientRect().height}px`)
    write()
    const watch = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(write)
    watch?.observe(el)
    return () => {
      watch?.disconnect()
      root.style.removeProperty('--masthead-height')
    }
  }, [])

  return (
    <div className="app">
      <ScrollToTop />
      <CloseSearchOnNavigate setSearching={setSearching} />
      {/* The wordmark, eight section links, the search trigger and the theme
          toggle are eleven tab stops, and they stood in front of the content
          of every page. WCAG 2.4.1 was already satisfied by the landmarks,
          which is a bypass only for a reader who has a screen reader to move
          between them; this is the one for everybody else. It is the first
          element in the document, it is invisible until it takes focus, and
          it moves focus INTO <main> rather than only scrolling there — a
          fragment link that lands on a non-focusable target leaves the next
          Tab back at the wordmark, which is the bug rather than the fix.
          scripts/prerender.js writes the same link and the same target into
          the static page, so a cold arrival is not the exception. */}
      <a className="skiplink" href="#main">
        Skip to content
      </a>
      <header className="masthead" ref={masthead}>
        <div className="masthead-inner">
          <Wordmark />
          <nav>
            {NAV.map(({ to, label }) => (
              <NavLink key={to} to={to} className={({ isActive }) => (isActive ? 'active' : undefined)}>
                {label}
              </NavLink>
            ))}
          </nav>
          <button
            type="button"
            className="search-trigger"
            onClick={() => setSearching(true)}
          >
            <span aria-hidden="true">⌕</span>
            Search
            <SearchKey />
          </button>
          <ThemeToggle />
        </div>
      </header>
      <Dateline />

      <main id="main" tabIndex={-1}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/seasons" element={<Seasons />} />
          <Route path="/seasons/:year" element={<Season />} />
          <Route path="/races" element={<Races />} />
          <Route path="/races/:year/:round" element={<Race />} />
          <Route path="/grands-prix" element={<GrandsPrix />} />
          <Route path="/grands-prix/:id" element={<GrandPrix />} />
          <Route path="/drivers" element={<Drivers />} />
          <Route path="/drivers/:id" element={<Driver />} />
          {/* Two drivers side by side (PD-43). The pair is the query string,
              so one static page at /compare answers every comparison. */}
          <Route path="/compare" element={<Compare />} />
          <Route path="/constructors" element={<Constructors />} />
          <Route path="/constructors/:id" element={<Constructor />} />
          <Route path="/circuits" element={<Circuits />} />
          <Route path="/circuits/:id" element={<Circuit />} />
          <Route path="/cars" element={<Cars />} />
          <Route path="/cars/:id" element={<Car />} />
          <Route path="/records" element={<Records />} />
          <Route path="/records/:key" element={<Record />} />
          {/* Guessable, shareable, and not a masthead item: the season in
              progress, for a reader who wants it without picking a year. */}
          <Route path="/now" element={<Now />} />
          {/* PD-42: the races run on today's date in earlier seasons, and
              every race by the day of the year; home links here. */}
          <Route path="/on-this-day" element={<OnThisDay />} />
          {/* The database's own front door, and the three pages about it. */}
          <Route path="/changes" element={<Changes />} />
          <Route path="/data" element={<Data />} />
          <Route path="/data/quality" element={<Quality />} />
          <Route path="/data/sources" element={<Sources />} />
          <Route path="/data/sql" element={<Sql />} />
          {/* Neither about the sport nor about the file: about the person
              who publishes both, and what they will and will not promise.
              Off the masthead and linked from the footer of every page,
              which is where a reader goes looking for it. */}
          <Route path="/about" element={<About />} />
          {/* About the sport rather than the database, and off the
              masthead; Seasons, Cars, Circuits, Races and the home page lead
              here. The glossary kept its address. The eras became a section,
              /eras and an address per era, and /reference/eras forwards to
              it (IA-25). */}
          <Route path="/eras" element={<Eras />} />
          <Route path="/eras/:key" element={<Era />} />
          <Route path="/reference/glossary" element={<Glossary />} />
          {/* The old addresses. prerender.js writes a redirecting page at
              each for a cold arrival; these answer the same way in-app. */}
          <Route path="/reference" element={<Moved to="/data" />} />
          <Route path="/reference/quality" element={<Moved to="/data/quality" />} />
          <Route path="/reference/sources" element={<Moved to="/data/sources" />} />
          <Route path="/reference/sql" element={<Moved to="/data/sql" />} />
          <Route path="/reference/eras" element={<Moved to="/eras" />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>

      <Footer />
      <Search open={searching} onClose={() => setSearching(false)} />
    </div>
  )
}

export default function App() {
  // BrowserRouter, not HashRouter. A hash is never sent to a server, so under
  // HashRouter every one of the 2,300 pages here shared one URL, one title and
  // one entry in any index: the site could not be linked to a page, cited, or
  // crawled. scripts/prerender.js now writes a real file at every one of these
  // paths, which is what makes a deep link resolve without a rewrite rule --
  // and it means no SPA fallback is needed, so a missing f1.db still 404s
  // honestly rather than coming back as index.html with a 200.
  //
  // basename tracks vite's `base` through the same variable, so a build served
  // from a subdirectory routes from there without a second thing to configure.
  //
  // Boot wraps the router rather than the other way round so that the database
  // is opened once, before any route can ask it a question, and so that the
  // wait has somewhere to be drawn.
  return (
    <BrowserRouter basename={import.meta.env.BASE_URL}>
      <Boot>
        <Chrome />
      </Boot>
    </BrowserRouter>
  )
}
