import { createContext, Fragment, useEffect, useRef } from 'react'
import { currentProgress } from '../data/client.js'
import { Link, useLocation } from 'react-router-dom'
import { EMPTY, missing, text } from '../lib/format.js'
import { DateText, Dated, RaceDates } from './Dates.jsx'
import Explain from './Explain.jsx'
import { TILE_JOIN, TILE_STRIP_NAME, tileSegments, unestablished } from '../lib/tiles.js'
import { arrived } from '../lib/handover.js'
import { SITE, SOURCES_LINK, behindThisPage, titled, citation } from '../lib/site.js'
import { ON_THIS_PAGE } from '../lib/wayfinding.js'
import { ONWARD_OUTLINE_NOTE } from '../lib/outline.js'
import Outline from './Outline.jsx'

/**
 * A page: an optional way back, a title, an optional standfirst.
 *
 * The title is an h1 and a Section heading is an h2, so the outline runs
 * h1 -> h2 -> h3 with nothing skipped. It used to start at h2, which left
 * every page in the app with NO h1 at all - the only one in the build was
 * the loading screen - so somebody navigating by heading found no title for
 * the document they were on. The prerendered HTML had it right all along
 * (#prerendered h1 in app.css), so the static page and the app disagreed
 * about the shape of the same document.
 */

/**
 * document.title and the canonical, kept current across in-app navigation.
 *
 * prerender.js writes both correctly on every one of the 3,514 pages, and
 * nothing in the app has ever updated either. So after any client-side
 * navigation the tab, the bookmark, the history entry and the screen
 * reader's announcement all still name the page the reader LANDED on. On a
 * site whose dominant entry is a deep search arrival, that is the
 * share-and-cite path broken.
 *
 * It lives here because every page in the app renders a Page and hands it
 * the same string it uses for the h1 — so the document name and the visible
 * name cannot drift, and a page added later gets this for free.
 */
function useDocumentName(documentName, headline, canonical) {
  const { pathname } = useLocation()

  // biome-ignore lint/correctness/useExhaustiveDependencies: the pathname is a trigger - every navigation writes the title again, even when the name is unchanged
  useEffect(() => {
    // Result renders its children only once the query has resolved, and every
    // data page wraps this one in it — so a page that reaches here without a
    // name is not a page still loading, it is a page that has no name to
    // give. It gets the site and nothing more. Writing `undefined — Lap
    // Ledger` would put a non-answer in the tab, the bookmark, the history
    // entry and the announcement, which is the em dash lying one surface over.
    // `documentName` is the whole title, from lib/site.js's NAMES, for the
    // pages whose tab and search result are worth more words than their h1 -
    // "Every Formula One driver" over "Drivers". Everything else is the h1
    // titled, which is what the static half writes for the same route.
    document.title = documentName ?? (missing(headline) ? SITE : titled(headline))
  }, [documentName, headline, pathname])

  // The canonical is mechanical: one per document, created if the static
  // HTML did not carry one, and the path we are actually on - unless the
  // page says it is a copy of another (`canonical`, IA-06), when it is that
  // one, as the static page already said. Overwriting it with the path here
  // would take back, the moment the database opened, what the static page
  // told a crawler. Under the deploy's base, which the router's pathname
  // leaves out and the static page and Cite both carry.
  useEffect(() => {
    let tag = document.head.querySelector('link[rel="canonical"]')
    if (!tag) {
      tag = document.createElement('link')
      tag.rel = 'canonical'
      document.head.appendChild(tag)
    }
    tag.href = `${window.location.origin}${(import.meta.env.BASE_URL ?? '/').replace(/\/$/, '')}${canonical ?? pathname}`
  }, [pathname, canonical])
}

/**
 * `citedSearch` is for the one page whose query string IS the page: /compare,
 * where `?a=senna&b=prost` decides the h1, the title and every figure, and
 * the address without it is an empty pair of pickers. Everywhere else the
 * query string is a way of reading the page and stays out of the citation
 * (see Cite).
 *
 * `canonical` is for a page that is a copy of another at a second address -
 * a router path, which the head's canonical and the citation both name
 * instead of the address the reader is on (IA-06).
 */
export function Page({
  eyebrow,
  title,
  documentName,
  lede,
  trail,
  aside,
  children,
  cite = true,
  citedSearch = '',
  canonical,
  sources,
}) {
  useDocumentName(documentName, title, canonical)
  const heading = useFocusOnNavigation()
  return (
    <article className="page">
      {trail && <Crumbs trail={trail} />}
      <header>
        {eyebrow && (
          <p className="eyebrow">
            <Dated>{eyebrow}</Dated>
          </p>
        )}
        <h1 ref={heading} tabIndex={-1}>
          {title}
        </h1>
        {lede && <p className="lede">{lede}</p>}
        {aside}
      </header>
      <PageTitle.Provider value={typeof title === 'string' ? title : null}>{children}</PageTitle.Provider>
      {cite && <Cite sources={sources} search={citedSearch} canonical={canonical} />}
    </article>
  )
}

/**
 * The trail, in the app's half of the site.
 *
 * IA-22: prerender.js has written one on every page since it was added, and
 * the app answered with a single back link to the section above — so the two
 * renderers described two different hierarchies of the same document, and a
 * reader who arrived on the static page watched the trail collapse to one
 * step the moment the database opened. The trail itself comes from
 * lib/wayfinding.js, so neither renderer holds its own reading of it.
 *
 * The markup is prerender.js's, class for class, so `.crumbs` in app.css
 * draws both. It sits inside the article rather than beside it, where the
 * static page puts it: <main> belongs to App.jsx, and a prop threaded up
 * there to place one nav would be a second way of saying where a page sits.
 * The rules are on the class, so the two look the same either way.
 */
function Crumbs({ trail }) {
  return (
    <nav className="crumbs" aria-label="Breadcrumb">
      {trail.map(([to, label], i) => (
        <Fragment key={to}>
          {i > 0 && <span className="sep">/</span>}
          {i === trail.length - 1 ? <span aria-current="page">{label}</span> : <Link to={to}>{label}</Link>}
        </Fragment>
      ))}
    </nav>
  )
}

/**
 * After an in-app navigation the document's focus sat on <body>, so a
 * screen reader said nothing and the next Tab started at the wordmark -
 * eleven stops before the content, on every hop of a driver -> team -> car
 * journey. Focusing the new page's h1 is what a page load would have done.
 * Not on the arrival: that is the handover from the prerendered page, where
 * main.jsx focuses this same heading itself once the static page is gone -
 * unless the heading arrives after that, when it was given nothing to focus
 * and this does it instead (lib/handover.js arrived(), VD-79).
 *
 * The flag is module-scoped because the guard has to outlive the component,
 * and a useRef does not. Two routes are two different component types, so
 * React unmounts the old Page and mounts a new one - `useRef(true)` was
 * therefore true AGAIN on every navigation that changed page type, which is
 * every navigation out of an index: /circuits -> /circuits/albert-park sent
 * focus to <body> with the code to prevent it sitting in this file. Only the
 * app's first Page is the arrival; every Page after it is a navigation.
 *
 * In dev, StrictMode runs that first effect twice and the second pass focuses
 * the arrival's heading - which is what handOver() does in a build anyway, so
 * the two agree rather than diverging where nobody is testing.
 */
let landed = false

function useFocusOnNavigation() {
  const { pathname } = useLocation()
  const ref = useRef(null)
  // biome-ignore lint/correctness/useExhaustiveDependencies: the pathname is the trigger - each navigation is what moves focus
  useEffect(() => {
    if (!landed) {
      landed = true
      if (!document.getElementById('prerendered')) arrived(ref.current)
      return
    }
    // Not out of a modal that is staying. The search palette is open on top of
    // the page, and a navigation committing underneath it - click a result,
    // press Ctrl+K again before the router has caught up - would pull focus back to
    // the heading behind it: Escape then misses the dialog, which stays open
    // over a page the reader can no longer reach. What is in front of the
    // reader wins.
    //
    // A route change now also CLOSES the palette (AF-60, App.jsx's
    // CloseSearchOnNavigate), and React removes it in a commit after this
    // effect - so at this instant focus is still inside a dialog that is about
    // to stop existing, and bailing out for good would drop the reader on
    // <body> with the page changed under them. So wait for that dialog to
    // leave the document, however long that takes: one standing keeps focus,
    // and one that has gone hands it over like any other navigation - unless
    // its leaving put focus somewhere on purpose, as the palette's own
    // dismiss() does, rather than on <body> where a removed element leaves it.
    //
    // It waited one animation frame, and nothing promises that React's
    // re-render lands inside one: a frame that came first would find the
    // palette still standing, keep its hands off for good, and leave the
    // reader on <body> once the palette went. That is the failure the smoke
    // check of this showed once on #975 before passing on a rerun; forcing
    // the frame first reproduces it, though what that runner did is not
    // known (AF-106).
    // A mutation watch fires on the removal itself, whenever it lands, and
    // stops at the next navigation or when the page goes.
    const dialog = document.activeElement?.closest('[role="dialog"]')
    if (dialog) {
      const watch = new MutationObserver(() => {
        if (dialog.isConnected) return
        watch.disconnect()
        const at = document.activeElement
        if (!at || at === document.body) ref.current?.focus({ preventScroll: true })
      })
      watch.observe(document.body, { childList: true, subtree: true })
      return () => watch.disconnect()
    }
    ref.current?.focus({ preventScroll: true })
    return undefined
  }, [pathname])
  return ref
}

/**
 * The heading of the Section a component is rendered inside, or null.
 *
 * It exists so a table can be NAMED by the section that introduces it. A
 * <caption> is how a table tells assistive technology what it holds, and
 * fifty call sites passed none - so entering any table on the site announced
 * only "table". Taking the name from here rather than writing fifty captions
 * means there is one string, the one already on screen, and it cannot drift
 * out of step with the heading a reader can see.
 */
export const SectionTitle = createContext(null)

/**
 * The h1 of the page a component is rendered inside, or null.
 *
 * SectionTitle's fallback. Four registers and the SQL console render their
 * table outside any titled Section - there is nothing above it but the page's
 * own h1 - so the mechanism above fired on fifty tables and missed the five
 * busiest on the site: entering /drivers with a screen reader announced
 * "table, 10 columns, 862 rows" and no name at all (AX-17). The name is taken
 * from the heading rather than written at the call site for the same reason
 * as SectionTitle: one string, the one already on screen, and no way for the
 * two to drift.
 */
export const PageTitle = createContext(null)

/**
 * `lead` marks the section whose figure leads its page: the opening slot
 * (version A, VD-84), five columns beside the header from 1180 px and
 * straight after the tile strip below that. It is written after the tiles,
 * and app.css lifts it beside the header with the grid, so the order a
 * screen reader and the Tab key take - sentence, tiles, figure - is the
 * same at every width; only the grid moves, never the markup. A slot that
 * holds a picture rather than a figure is <Slot>, below.
 */
export function Section({ title, count, note, children, id, lead = false }) {
  return (
    <SectionTitle.Provider value={typeof title === 'string' ? title : null}>
      <section className={lead ? 'section slot' : 'section'} id={id}>
        {title && (
          <h2>
            {title}
            {/* A text-node space: the visible gap is CSS, but the accessible
                name is the text, and "Classification20 entries" is what a
                heading-by-heading reader was given. */}
            {count !== undefined && count !== null && (
              <>
                {' '}
                <span className="count">{count}</span>
              </>
            )}
          </h2>
        )}
        {/* A string, or an explanation (AF-98): its line here, the rest behind it. */}
        {note && (note.how ? <Explain text={note} /> : <p className="note">{note}</p>)}
        {children}
      </section>
    </SectionTitle.Provider>
  )
}

/**
 * The opening slot when what fills it is a picture, not a figure (VD-84):
 * a race's outline, a circuit's current layout, a car's photograph. The
 * markup prerender.js's slot() writes, so one rule in app.css places both
 * halves. Nothing to put in it, and there is no slot: the header keeps the
 * width, as an empty slot's rule says. `band` keeps it to the band beside
 * the header, from 1180 px, and drops it below: home's, whose outline only
 * repeats the race the plate's last-race panel names (homepage flow review).
 */
export function Slot({ children, band = false }) {
  if (!children) return null
  return <div className={band ? 'slot slot-band' : 'slot'}>{children}</div>
}

/**
 * A figure its section's h2 cannot name (VD-80): the h3 that names it, and
 * the figure. A figure is named by its heading and passes no title of its
 * own (charts/Figure.jsx), so where one Section holds two figures side by
 * side - the Records leaderboards, the chassis chart beside the coverage
 * tables on /data/quality - or its h2 names the section rather than what
 * the figure measures - the constructors' wins, the decade the chips chose -
 * it takes a heading a step below the section's, and that heading is what
 * the figure and its table are named for, read from SectionTitle exactly as
 * a Section's h2 is.
 */
export function FigurePart({ title, children }) {
  return (
    <SectionTitle.Provider value={title}>
      <div className="figure-part">
        <h3>{title}</h3>
        {children}
      </div>
    </SectionTitle.Provider>
  )
}

/**
 * A tile's value. A strip built as data in a queries/*.js module (VD-49)
 * names its links rather than holding <Link> elements, so that
 * scripts/prerender.js can draw the same strip; lib/tiles.js says what each
 * field means. A value that is already an element draws as it is, and one
 * nobody has established is the em dash a table cell would draw.
 */
export const tileValue = (item) => {
  if (unestablished(item)) return <span className="empty">{EMPTY}</span>
  if (item.date) return <DateText iso={item.value} />
  const drawn = tileSegments(item).map(({ label, href }, i) => (
    // biome-ignore lint/suspicious/noArrayIndexKey: a tile's segments in the order written, never reordered, and a name may appear twice
    <Fragment key={i}>
      {i > 0 && TILE_JOIN}
      {href ? <Link to={`/${href}`}>{label}</Link> : typeof label === 'number' ? text(label) : label}
    </Fragment>
  ))
  return item.quiet ? <span className="muted tile-quiet">{drawn}</span> : drawn
}

/**
 * Headline figures. A tile whose value is null is a figure nobody has
 * established and shows the em dash, as a table cell does (VD-88); a tile
 * that does not apply to the page is not in `items`, or is a null there,
 * and is skipped. lib/tiles.js says which is which. The strip is named
 * TILE_STRIP_NAME on a group around it, as prerender.js's stats() names it.
 */
export function Stats({ items }) {
  const shown = items.filter(Boolean)
  if (shown.length === 0) return null
  // VD-28: two ranks, and only where a page has asked for them. A strip with
  // no `lead` keeps the one rank it has always had, so this changes the pages
  // that named a lead figure and no others - the alternative was shrinking
  // every figure on nine pages to make two of them larger by comparison.
  const ranked = shown.some((item) => item.lead)
  // The count, for app.css to choose the columns from (VD-79): one row where
  // the strip fits, rows of equal count where it does not.
  return (
    // biome-ignore lint/a11y/useSemanticElements: a fieldset groups form controls, and these are figures
    <div role="group" aria-label={TILE_STRIP_NAME}>
      <dl className="stats" data-ranked={ranked ? '' : undefined} style={{ '--tiles': shown.length }}>
        {shown.map((item) => {
          const { label, note, noteDates, lead, kind } = item
          // `kind="name"` is a value that is a person, a team or a place rather
          // than a figure. The display face is condensed and drawn for numerals;
          // set a name in it at 25px and the tile reads as a headline, which is
          // how three of five tiles on a race page came to be underlined names
          // in display type. Names take the sans face at a reading size.
          return (
            <div key={label} data-lead={lead ? '' : undefined} data-kind={kind || undefined}>
              <dt>{label}</dt>
              <dd>
                {tileValue(item)}
                {noteDates ? (
                  <small>
                    <RaceDates race={noteDates} />
                  </small>
                ) : (
                  note && <small>{note}</small>
                )}
              </dd>
            </div>
          )
        })}
      </dl>
    </div>
  )
}

/** A definition list of label/value rows, dashes and all. */
export function Fields({ items }) {
  const shown = items.filter(Boolean)
  if (shown.length === 0) return null
  return (
    <dl className="fields">
      {/* A Fragment, not a wrapper with display: contents. The box tree would
          look the same either way, but CSS selectors match the DOM — and
          `.fields > dd` then matches nothing, so the rules, the hairlines and
          the wrapping all silently stop applying. */}
      {shown.map(({ label, value }) => (
        <Fragment key={label}>
          <dt>{label}</dt>
          <dd>{value === null || value === undefined || value === '' ? <span className="empty">—</span> : value}</dd>
        </Fragment>
      ))}
    </dl>
  )
}

/**
 * How good a fact is, shown rather than hidden.
 *
 * The ladder is verified > high > reference > medium > unverified >
 * catalogued. Only verified and the two bottom rungs take a colour, and each
 * always carries the word: the colour supports the label, it never replaces
 * it.
 */
/**
 * The confidence tier, as a pill that goes to the ladder that defines it.
 *
 * A bare word - "medium" - on thirteen pages taught a reader that the site
 * was unsure of itself, when the ladder two clicks away says it means an
 * exact figure may have drifted. The tier is a link to that definition, and
 * carries it as a title for the reader who hovers.
 */
export function Confidence({ value, plain = false }) {
  // A tier nobody recorded is not established, which the static half prints as
  // an em dash (`text`, in scripts/prerender.js and the quality page's columns)
  // - so the app prints one too, rather than an empty cell (CR-25).
  if (missing(value)) return <span className="empty">{EMPTY}</span>
  // `plain` is for the quality page itself, where a link to the page the
  // reader is on would be a no-op dressed as a way forward.
  if (plain) return <span className={`pill pill-${String(value).toLowerCase()}`}>{value}</span>
  return (
    <Link
      to="/data/quality"
      className={`pill pill-${String(value).toLowerCase()}`}
      title={`Confidence tier "${value}" - what it means, on the quality page`}
    >
      {value}
    </Link>
  )
}

export function Note({ children, id }) {
  return (
    <div className="note-box" id={id}>
      {children}
    </div>
  )
}

/**
 * Where to go next.
 *
 * Almost every page here is a junction — a driver leads to a team, a team to a
 * car, a car to the race it won. A reader who has to go back to the nav to
 * find that out mostly does not bother, so each page ends by naming the two to
 * four routes out of it that are worth taking.
 *
 * A card that links a race carries the race's outline as its thumbnail
 * (VD-104 (a)), where lib/wayfinding.js gives the item one: decorative, the
 * label naming the race, and the credit once under the band.
 */
export function Onward({ title = 'Keep going', items }) {
  const shown = items.filter(Boolean)
  if (shown.length === 0) return null
  return (
    <nav className="onward" aria-label={title}>
      <h2>{title}</h2>
      <div>
        {shown.map(({ to, label, hint, outline }) => (
          <Link key={`${to}-${label}`} to={to} className={outline ? 'onward-race' : undefined}>
            {outline && <Outline path={outline} decorative />}
            <b>{label}</b>
            {hint && <span>{hint}</span>}
          </Link>
        ))}
      </div>
      {shown.some((item) => item.outline) && <p className="faint onward-note">{ONWARD_OUTLINE_NOTE}</p>}
    </nav>
  )
}

/**
 * The *On this page* strip (IA-30, design-system.md §3): a long page's
 * sections, as links to their addresses, under its tiles. `sections` is
 * lib/wayfinding.js's list for the page, which prerender.js's onThisPage()
 * draws as the same markup. Plain anchors rather than router links, as
 * /records' family line already was: each is an address on this page, which
 * the browser scrolls to, html's scroll-padding-top keeping the section's
 * heading clear of the masthead and of the strip (app.css). Fewer than two
 * sections is nothing to choose between, and draws nothing.
 */
export function OnThisPage({ sections }) {
  if (sections.length < 2) return null
  return (
    <nav className="on-this-page" aria-labelledby="on-this-page">
      <p id="on-this-page">{ON_THIS_PAGE}</p>
      <ol>
        {sections.map(({ id, label }) => (
          <li key={id}>
            <a href={`#${id}`}>{label}</a>
          </li>
        ))}
      </ol>
    </nav>
  )
}

/** Step to the neighbour on either side — the previous season, the next race. */
export function Stepper({ previous, next }) {
  if (!previous && !next) return null
  return (
    <nav className="stepper" aria-label="Neighbouring pages">
      {previous ? <Link to={previous.to}>← {previous.label}</Link> : <span />}
      {next ? <Link to={next.to}>{next.label} →</Link> : <span />}
    </nav>
  )
}

/**
 * How to cite the page. Every ingredient existed - the version and build
 * date in the footer, the canonical address in the head, the source beside
 * each figure - and nothing assembled them, on a site whose stated ambition
 * is to be cited. One sentence, the same in the app and the static page,
 * with the date the reader is looking at it left to the reader: the build
 * date is the date that matters, because the figures are a function of it.
 */
export function Cite({ sources, search = '', canonical }) {
  const manifest = currentProgress().manifest
  // No digest, no citation. The aside exists to say which file the figures
  // came from, and a version and a build date alone do not answer that
  // (SD-24); an aside that names them anyway is the claim worth withholding.
  if (!manifest?.digest) return null
  // The address as the browser has it - origin and base included - so a
  // preview cites itself and lapledger.org cites lapledger.org; the static
  // page uses the canonical origin, which on the site is the same string.
  //
  // The pathname and NOT the query string, deliberately, now that a register
  // carries its filters and its sort there (IA-08). A citation names the page
  // a reader can be sent to and an index can hold, which is the canonical in
  // the head and the address the static half was prerendered at; the filtered
  // view is a way of reading that page, and there are thousands of them.
  // The exception is a page that hands its own `search` in (Page's
  // citedSearch), whose query string is what the page is.
  // A copy cites the page it is a copy of, under the deploy's base the way
  // the pathname carries it, as the static page does.
  const path = canonical ? `${(import.meta.env.BASE_URL ?? '/').replace(/\/$/, '')}${canonical}` : window.location.pathname
  const url = `${window.location.origin}${path}${search}`
  const text = citation(manifest.version, manifest.built, manifest.digest, url)
  const [before, after] = text.split(url)
  // The sources behind the rows, where the page passes them (CD-08): a
  // citation of this site alone is a citation of a middleman.
  const behind = behindThisPage(sources)
  return (
    <aside className="cite" aria-label="How to cite this page">
      <p>
        <Dated>{before}</Dated>
        <span className="url">{url}</span>
        <Dated>{after}</Dated>
      </p>
      {behind && (
        <p>
          {behind.before}
          <Link to="/data/sources">{SOURCES_LINK}</Link>
          {behind.after}
        </p>
      )}
    </aside>
  )
}
