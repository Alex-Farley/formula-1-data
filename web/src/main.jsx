import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import { nameStaticKey } from './components/SearchKey.jsx'
import { currentProgress, onProgress } from './data/client.js'
import { setPending } from './data/pending.js'
import { arrived, captureOpenFolds, captureStaticTables, staticArrival } from './lib/handover.js'
import './styles/app.css'

/**
 * Hand over from the prerendered page to the app.
 *
 * scripts/prerender.js writes each route's facts into #prerendered as static
 * HTML, so the reader has the page before twenty megabytes of database has
 * arrived. This removes it the moment the app can answer for itself.
 *
 * On 'ready' and only on 'ready'. If the database cannot be fetched — offline,
 * a blocked request, a host that lost the file — the static page stays, and a
 * reader who would otherwise have got an error panel and nothing else still
 * has the facts they came for.
 *
 * Removing the static page collapses the document, so the browser clamped
 * the scroll to the top: a reader eleven seconds into a 7,000 px page was
 * thrown back to its start by an event they did not cause, and a keyboard
 * reader's focus went to <body>. The offset is read before the removal and
 * put back as soon as there is a document tall enough to hold it, and the new
 * page's heading takes focus so a screen reader learns the document changed.
 *
 * App.jsx's ScrollToTop used to undo that restore on its own first render and
 * win the race on a long page, which is what IX-30 measured; it now leaves the
 * arrival alone, so this is the only thing that decides where the reader is
 * standing when the app takes over.
 *
 * NOT AT 'ready', BUT AT THE APP'S FIRST PAGE (VD-79, DP-32). 'ready' means
 * the database is open, not that the page has an answer: every data page
 * then asks its own queries, and the app painted a header, a "Querying the
 * database…" line and the footer in between. The footer, drawn 390 px down a
 * page that was about to be 7,000 px long, was then pushed off the screen -
 * a cumulative layout shift of 0.57 on the race and driver pages, every one
 * of it the app's own empty frame. And the h1 handOver() focused was not
 * there yet, so focus fell to <body> on the driver, constructor and season
 * pages in six cold loads of six (DP-28).
 *
 * So at 'ready' the app renders out of sight, laid over the static page
 * (`data-handover` in app.css: in the box the static page has, so a chart
 * measures the width it will have), and the two change places once the app's
 * page is drawn - one swap, in one task, with nothing painted between.
 * A page that never finishes still takes over after HANDOVER_WAIT, because
 * a static page left standing over a working app is worse than a jump.
 */
const HANDOVER_WAIT = 4000

function handOver() {
  const stop = onProgress((state) => {
    if (state.phase !== 'ready') return
    stop()
    // The folds the reader opened while they waited (VD-69), read now
    // because the app's tables read them on their first render, which comes
    // next, out of sight; opened at boot, none was.
    captureOpenFolds()
    const pre = document.getElementById('prerendered')
    const root = document.documentElement
    // No static page - a route prerender.js does not write - is nothing to
    // hand over from: the app is the page already.
    if (pre) root.dataset.handover = ''
    let swapped = false
    let watch = null
    let timer = null
    const swap = () => {
      if (swapped) return
      swapped = true
      watch?.disconnect()
      clearTimeout(timer)
      // Read at the swap rather than at 'ready': the reader goes on
      // scrolling while the app renders out of sight.
      //
      // Unless the reader has moved on. A click on the static page is held as
      // a route change (below), so by the time this runs the app may be about
      // to render a different page from the one that was scrolled: the offset
      // belongs to what they were reading, not to a stranger, and 1,500 px
      // into the circuit register is nowhere in particular on one circuit's
      // page. staticArrival() is the route of the static page ACTUALLY on
      // screen, which a held click now replaces rather than leaves behind
      // (IX-37).
      const here = location.pathname === staticArrival()
      let y = here ? window.scrollY : 0
      // Except where the address names a section the reader is looking at: a
      // cold arrival at /data#what-leaves, or the footer's link to it clicked
      // before the database opened (IA-31). The app's page above that section
      // need not be the static page's height - /data's is 600 px taller at
      // 1280 and 1,400 at 375 - so the same offset is somewhere else. Keep
      // the section's heading where the reader sees it instead.
      const id = here ? fragmentId() : ''
      const heading = (node) => (node && !/^H[1-6]$/.test(node.tagName) ? node.querySelector('h1, h2, h3') : null) ?? node
      const was = id
        ? heading(document.getElementById('prerendered')?.querySelector(`#${CSS.escape(id)}`))?.getBoundingClientRect().top
        : undefined
      document.getElementById('prerendered')?.remove()
      delete root.dataset.handover
      if (was !== undefined && was > -window.innerHeight && was < window.innerHeight) {
        const now = heading(document.getElementById(id))
        if (now) y = Math.max(0, Math.round(now.getBoundingClientRect().top + window.scrollY - was))
      }
      settle(y)
    }
    if (!pre) {
      swap()
      return
    }
    // Drawn means an h1 and nothing still loading under it. Several pages
    // draw their h1 at once and their body when the queries answer - the
    // home page, the registers, /records, /data/quality - and swapping on the
    // h1 alone painted that empty body: a shift of 0.44 on the home page.
    // The placeholders are components/States.jsx's; `.is-empty` is a query
    // that answered with nothing, which is a page that has finished.
    const drawn = () =>
      document.querySelector('#root main h1') &&
      !document.querySelector('#root main .state:not(.is-empty), #root main .skeleton-table')
    // A MutationObserver's callback runs before the next paint, so the app's
    // first frame that is drawn is also the first frame in which it is seen.
    watch = new MutationObserver(() => {
      if (drawn()) swap()
    })
    watch.observe(document.getElementById('root'), { childList: true, subtree: true })
    timer = setTimeout(swap, HANDOVER_WAIT)
  })
}

/** Put the reader back where they were, and give the page's h1 focus. */
function settle(y) {
  /*
   * Two frames was a guess at "once the app has painted", and it was wrong
   * on any machine slower than the one it was written on. Every data page
   * renders a skeleton while its query resolves, so two frames after the
   * removal the document can be a few hundred pixels tall -- scrollTo then
   * clamps the offset to 0 and the reader is returned to the top after all,
   * which is the defect this whole function exists to prevent, arriving by
   * a different route. CI read 0 where the laptop read 1,500.
   *
   * So: put the offset back as soon as there is a document that can hold it,
   * rather than counting frames. It gives up after a second, because a page
   * that has legitimately got shorter is not going to grow. A register no
   * longer shrinks fivefold under the offset - DataTable opens on the rows
   * captureStaticTables() counted below (IX-19) - and it gives
   * up the moment the reader scrolls for themselves -- being dragged back to
   * where you were a second ago is worse than the thing being fixed.
   */
  const root = document.documentElement
  const done = () => root.style.removeProperty('overflow-anchor')
  const land = (tries, left) => {
    if (left !== null && window.scrollY !== left) return done()
    window.scrollTo(0, y)
    const room = root.scrollHeight - window.innerHeight
    if (tries > 0 && window.scrollY < y && room < y) {
      const at = window.scrollY
      requestAnimationFrame(() => land(tries - 1, at))
    } else done()
  }
  /*
   * Scroll anchoring is off while land() is retrying (CR-72). Against a
   * skeleton about 1,560 px tall, scrollTo clamps to the foot; as the page
   * then grows the browser's anchoring follows the content and carries the
   * view to the foot of a 24,000 px page with no script call, and the check
   * above read that movement as the reader scrolling and gave up: reported
   * at 400 and 900 px wide on a cold /records#wins, where it ended at the
   * foot, and reproduced at 400. With anchoring off the only thing that moves the view is land() or
   * the reader.
   */
  root.style.overflowAnchor = 'none'

  requestAnimationFrame(() =>
    requestAnimationFrame(() => {
      land(60, null)
      // Page's own arrival effect does the same for a page whose h1 arrives
      // after this frame (components/Page.jsx); whichever runs second finds
      // the work done.
      arrived(document.querySelector('#root main h1'))
    }),
  )
}

/**
 * The static page follows the address bar, for as long as it is the page.
 *
 * A click on the static page used to be a full navigation, which abandoned
 * the download in flight and started it again: measured at 14.9 s to ready
 * instead of 11.9 s, 4.7 MB pulled twice, and it compounds with every further
 * click. So the click was held as a route change instead — and the reader was
 * left looking at the page they had clicked away from until the database
 * opened. At 1.6 Mbps, /drivers clicked a second BEFORE this script runs is
 * 862 rows on screen at t = 5.6 s, straight from the prerendered page; the
 * same click a second after it changed the URL, left the homepage up, and
 * showed 150 rows at t ≈ 30 s. The site prerenders 2,385 pages and used to
 * switch them off at the moment they are worth most (IX-37).
 *
 * Neither cost is necessary. The click is still held, so the download is
 * never restarted — and the asked-for page's static half, 224 KB of HTML, is
 * fetched and put in place of the one on screen. The router renders the same
 * route for real when the database opens, out of the same download.
 *
 * Driven by popstate rather than by the click, so Back and Forward move the
 * static page too: the strip used to name a destination the reader had
 * already backed out of, over a title belonging to a third page (IX-21).
 *
 * Modified clicks, new-tab links and downloads are left to the browser.
 */
const staticPage = { route: location.pathname, work: Promise.resolve(true) }

/**
 * Whether a path is one of this site's own prerendered routes rather than a
 * file served beside them. See the click handler for what rests on it.
 */
const SLUG = /^[a-z0-9-/]*$/
function routeish(pathname) {
  const base = import.meta.env.BASE_URL
  return SLUG.test(pathname.startsWith(base) ? pathname.slice(base.length) : pathname)
}

/** The id the address bar's fragment names, or '' — a bad escape is not one. */
function fragmentId() {
  const raw = location.hash.slice(1)
  if (!raw) return ''
  try {
    return decodeURIComponent(raw)
  } catch {
    return raw
  }
}

/**
 * Put the prerendered half of `route` on screen in place of the one there.
 * Resolves false when it could not be had — an offline fetch, a route with no
 * prerendered page of its own, or an answer that arrived too late to be the
 * right one — and the caller then falls back to saying what is pending.
 *
 * The element is kept and its children replaced: holdLinks()'s listener is on
 * #prerendered itself, and replacing the node would take the links with it.
 */
async function fetchStatic(route) {
  const pre = document.getElementById('prerendered')
  if (!pre) return false
  const response = await fetch(route, { headers: { accept: 'text/html' } })
  if (!response.ok) return false
  // Read the type before the body. Whatever slips past the caller's test for
  // a file is dropped here rather than drained into a string and parsed.
  if (!/\btext\/html\b/i.test(response.headers.get('content-type') ?? '')) {
    await response.body?.cancel().catch(() => {})
    return false
  }
  const doc = new DOMParser().parseFromString(await response.text(), 'text/html')
  const next = doc.getElementById('prerendered')
  if (!next?.firstElementChild) return false
  // While this was in flight the database may have opened and taken the
  // static page away, or the reader may have asked for somewhere else. Either
  // way this answer is no longer the page to show.
  if (currentProgress().phase === 'ready' || !pre.isConnected) return false
  if (location.pathname !== route) return false
  pre.replaceChildren(...document.importNode(next, true).childNodes)
  nameStaticKey(pre)
  // What the new page drew, so the app opens on at least those rows (IX-19),
  // and so handOver() knows which route the reader's offset belongs to.
  captureStaticTables()
  if (doc.title) document.title = doc.title
  // A page the reader has just asked for starts at its top — or at the
  // fragment they asked for, which the browser cannot resolve for a
  // navigation that never happened. Its content takes focus either way, so a
  // screen reader learns the document changed: the same arrival handOver()
  // gives the app's own page.
  const anchored = fragmentId() ? pre.querySelector(`#${CSS.escape(fragmentId())}`) : null
  if (anchored) anchored.scrollIntoView()
  else window.scrollTo(0, 0)
  pre.querySelector('main')?.focus({ preventScroll: true })
  return true
}

/** One fetch per route, shared by the click that asked for it and by popstate. */
function showStatic(route) {
  if (staticPage.route !== route) {
    staticPage.route = route
    staticPage.work = fetchStatic(route).catch(() => false)
  }
  return staticPage.work
}

/**
 * The address bar goes back to the page the reader is actually looking at,
 * once nothing is coming to render the one it names.
 *
 * Refusing to hold a click after a failure (below) is only half of it: the
 * connection can drop between the click and the failure, and then the held
 * route could not be fetched either. That reader is standing on /circuits
 * with the address bar reading /circuits/monza, no router coming, and a strip
 * offering them figures from the last published build that belong to a
 * different page. So the address bar is corrected to the page on screen —
 * replaceState, because the entry it replaces was never a page anybody saw —
 * and the anchors do the rest.
 */
function releaseOnFailure() {
  onProgress((state) => {
    if (state.phase !== 'failed') return
    const at = staticArrival()
    if (!at || location.pathname === at) return
    if (!document.getElementById('prerendered')) return
    history.replaceState({}, '', at)
    setPending(null)
  })
}

function holdLinks() {
  const pre = document.getElementById('prerendered')
  if (!pre) return

  addEventListener('popstate', () => {
    if (!document.getElementById('prerendered')) return
    const { phase } = currentProgress()
    if (phase === 'ready' || phase === 'failed') return
    // Whatever was pending was asked for at the address we have just left.
    setPending(null)
    showStatic(location.pathname)
  })

  pre.addEventListener(
    'click',
    (event) => {
      const { phase } = currentProgress()
      // Ready and handed over: the app is the page, and owns its own links.
      // Ready and not yet handed over - the app rendering out of sight
      // (handOver(), VD-79) - the router is already listening, so a click is
      // a route change for it rather than a page load, and the new route's
      // page is what the swap then shows.
      const rendering = phase === 'ready' && 'handover' in document.documentElement.dataset
      if (phase === 'ready' && !rendering) return
      // Failed: no router is coming to render the held route, so holding one
      // more click would leave the reader on a page the address bar does not
      // name — URL /records, heading Drivers, for good. The anchors are the
      // only navigation left, and the page at the other end is a whole answer.
      if (phase === 'failed') return
      if (event.defaultPrevented || event.button !== 0) return
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
      const anchor = event.target.closest('a[href]')
      if (!anchor || anchor.target === '_blank' || anchor.hasAttribute('download')) return
      const url = new URL(anchor.href, location.href)
      if (url.origin !== location.origin) return
      // A fragment link into the page the reader is already on is not a
      // navigation to hold. The skip link is the first one this site has ever
      // had inside the static page, and held, it became a route change to
      // /circuits/monza#main: focus stayed on the link, the reader never
      // reached the content, and the boot strip promised to open "Skip to
      // content" when the database was ready. Let the browser do what it does
      // with a fragment.
      if (url.hash && url.pathname === location.pathname && url.search === location.search) return
      // Only a route of this site is worth holding. /data links to the
      // database and to the documents that explain it — /f1.db.gz,
      // /f1-geometry.db, /f1-parquet.zip, /schema.sql, /ATTRIBUTION.md,
      // /LICENSE-DATA, /SHA256SUMS — and not one of those anchors carries a
      // `download` attribute, because a static host's Content-Disposition is
      // its own. Held, such a click moved the address bar and downloaded
      // nothing, and left the router to render a 404 for it twenty seconds
      // later; held and then served from the prerendered page, a data file is
      // megabytes pulled alongside the download this function exists to
      // protect, and run through DOMParser.
      //
      // A prerendered path is a slug — lower-case, digits and hyphens between
      // slashes — and every file served beside the app has either an
      // extension or a capital letter in its name. smoke.mjs holds both ends
      // of that against the built site: all 3,546 routes pass this test, and
      // every root-relative link in them that is not a route fails it.
      if (!routeish(url.pathname)) return
      event.preventDefault()
      const route = url.pathname
      history.pushState({}, '', route + url.search + url.hash)
      dispatchEvent(new PopStateEvent('popstate'))
      if (rendering) return
      // Said at once, because fetching the page it names takes a moment on the
      // connection this exists for — and withdrawn once the reader is looking
      // at that page rather than waiting for it.
      const label = anchor.textContent.trim() || route
      setPending(label)
      showStatic(route).then((shown) => {
        if (shown && location.pathname === route) setPending(null)
      })
    },
    true,
  )
}

// The static masthead names the search key for the keyboard the reader has,
// as the app's does. The words only: app.css holds the key's box (AF-198).
nameStaticKey(document.getElementById('prerendered'))
holdLinks()
releaseOnFailure()
// Before anything can remove the static page: how many rows each of its
// tables drew is what DataTable opens on, so the handover does not delete
// rows under a reader who has scrolled past them (IX-19).
captureStaticTables()

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)

handOver()
