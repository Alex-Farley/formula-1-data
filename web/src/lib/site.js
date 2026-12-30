/**
 * What the site calls itself, and how a page name becomes a document title.
 *
 * Shared by the app and by prerender.js rather than written twice. A page
 * that names itself one way in the static HTML and another once the app
 * takes over is the same disagreement Page.jsx's own docstring describes —
 * and the reader who bookmarks it gets whichever one happened to be there.
 */
import { isDay, missing, span } from './format.js'

export const SITE = 'Lap Ledger'

/**
 * The marks a table cell carries beside a name, in the words both renderers
 * use. The app sets each as a tag; the static page prints the same word, so
 * a crawler and a reader are told the same thing (PD-02, IA-17).
 */
export const NOT_YET_RUN = 'not yet run'
export const SPRINT = 'sprint'
export const SHARED = 'shared'
export const SO_FAR = 'so far'
export const LANDMARK = 'landmark'

export const titled = (headline) => `${headline} — ${SITE}`

/**
 * What every page calls itself: the h1 both renderers draw, and the name the
 * document carries into the tab, the bookmark and the search result.
 *
 * WHY THIS EXISTS
 *     The app and scripts/prerender.js each wrote their own heading for the
 *     same route, so 9 of 18 sampled routes disagreed about the title, the
 *     h1 or both (PD-40). The two that mattered were the ones with pages
 *     behind them: 1,196 race pages were headed "1976 British Grand Prix"
 *     until the database opened and then "British Grand Prix", and 78 season
 *     pages went from "1976 FIA Formula One World Championship" to "1976".
 *     A reader watched the page rename itself, and a crawler indexed
 *     whichever half it was served.
 *
 * HOW TO READ IT
 *     One entry per page, returning `{ headline, title }`. `headline` is the
 *     h1 exactly as both halves must draw it. `title` is the whole document
 *     title, `titled(headline)` unless the page has a fuller name worth
 *     giving a tab and a search result than the one worth giving a page - the
 *     registers, whose h1 is one word, and the home page.
 *
 *     Nothing here takes the coverage span. The static half used to title the
 *     registers "Every driver, 1950-2027"; the app cannot know the span
 *     before the database is open, which is exactly when the title is needed,
 *     so a shared title that wanted one would have to fall back - and a
 *     fallback is the drift this file exists to end. The span is still on
 *     every page in the masthead, which is written where it is known.
 *
 *     /changes is absent on purpose: its heading is CHANGES_TITLE in
 *     queries/changes.js, which both renderers already read, and moving it
 *     here would only give one string two homes.
 */
const named = (headline, title) => ({ headline, title: title ?? titled(headline) })

export const NAMES = {
  home: () => named('Every Formula One race since 1950', `${SITE} — a Formula One database you can check`),
  seasons: () => named('Seasons', titled('Every Formula One season')),
  season: (year) => named(`${year} FIA Formula One World Championship`),
  races: () => named('Races', titled('Every championship race')),
  race: (year, name) => named(`${year} ${name}`),
  grandsPrix: () => named('Grands Prix', titled('Every Formula One Grand Prix')),
  grandPrix: (name) => named(name),
  drivers: () => named('Drivers', titled('Every Formula One driver')),
  driver: (name) => named(name),
  constructors: () => named('Constructors', titled('Every Formula One constructor')),
  constructor: (name) => named(name),
  circuits: () => named('Circuits', titled('Every Formula One circuit')),
  circuit: (name) => named(name),
  cars: () => named('Cars', titled('Every Formula One car')),
  // The years it raced, as the eyebrow counts them (CD-11): a car page was
  // titled with its bare name, and a search result for "Lotus 49" did not
  // say which decade it was about. The h1 stays the name.
  car: (name, from, to) => named(name, missing(from) && missing(to) ? undefined : titled(`${name} (${span(from, to)})`)),
  records: () => named('Records'),
  record: (name) => named(name),
  eras: () => named('Eras and regulations'),
  // The years in the title, as a car's are (CD-11): "The hybrid era" alone
  // does not say to a search result which seasons it is about. IA-25.
  era: (era) => named(era.era_name, titled(`${era.era_name} (${span(era.from_year, era.to_year)})`)),
  glossary: () => named('Glossary and people'),
  sources: () => named('Sources and licences'),
  data: () => named('Data'),
  quality: () => named('Data quality'),
  sql: () => named('SQL console'),
  // One page at /compare in the static half; the pair, once chosen, is the
  // app's alone - a query string never reaches a static file - and names
  // itself after both drivers, in the order the address gives them.
  compare: () => named('Compare two drivers'),
  comparison: (a, b) => named(`${a} and ${b}`),
  about: () => named('About'),
  // PD-42: the races run on today's date in earlier seasons.
  onThisDay: () => named('On this day'),
  notFound: () => named('No such page'),
}

/** The 404's lede, read by NotFound.jsx and scripts/prerender.js, so the
 * static page says what the app does above the same onward band (IA-26). */
export const NOT_FOUND_LEDE =
  'That address is not one this site has. Press Ctrl K, or Cmd K on a Mac, to search every driver, team, circuit, car, season and race at once — or pick up one of these.'

/**
 * The line above a page's h1, for the seven kinds of entity page and an
 * era's (VD-79, DP-03, IA-25): read by the page and by scripts/prerender.js, so both renderers
 * draw the same header.
 *
 * ONE RULE: THE PAGE TYPE, THEN THE FACTS THAT IDENTIFY THE ENTITY (VD-81,
 * DP-05; docs/design-system.md section 3, *Page header*). The slot used to
 * carry five kinds of thing - a page type on drivers and constructors, a
 * place on circuits, a position in a sequence on races, the parent
 * constructor on cars, a country on Grands Prix, and nothing on seasons - so
 * a reader landing cold on /cars/ags-jh24 read "AGS" over "JH24" and nothing
 * on the page said what kind of thing it was (IA-09). Now the type always
 * leads, and a fact the database does not hold is left out rather than
 * printed as a dash: "Driver · United States of America" for a driver with
 * no date of birth.
 */
const EYEBROW_JOIN = ' · '
const eyebrow = (type, ...facts) => [type, ...facts.filter((fact) => !missing(fact))].join(EYEBROW_JOIN)

/** "Maranello, Italy" under a constructor of Italy is "Maranello": the country is already said. */
const baseIn = (base, country) =>
  missing(base) ? null : !missing(country) && base.endsWith(`, ${country}`) ? base.slice(0, -(country.length + 2)) : base

const roundsRun = (rounds, run) =>
  `${rounds} ${rounds === 1 ? 'round' : 'rounds'}, ${run >= rounds ? 'all run' : run === 0 ? 'none run yet' : `${run} run`}`

// A date in an eyebrow stays the ISO day here, and each renderer draws it as
// a date in its reader's format (components/Dates.jsx's <Dated>, CD-57); a
// value that is not a whole day leaves its clause out rather than printing
// half a date.
export const EYEBROWS = {
  driver: (nationality, born) => eyebrow('Driver', nationality, isDay(born) ? `born ${born}` : null),
  constructor: (country, base) => eyebrow('Constructor', country, baseIn(base, country)),
  circuit: (locality, country) => eyebrow('Circuit', [locality, country].filter((part) => !missing(part)).join(', ')),
  race: (round, rounds, day) => eyebrow('Race', missing(rounds) ? `Round ${round}` : `Round ${round} of ${rounds}`, isDay(day) ? day : null),
  season: (rounds, run) => eyebrow('Season', missing(rounds) ? null : roundsRun(Number(rounds), run)),
  car: (team, from, to) => eyebrow('Car', team, missing(from) && missing(to) ? null : span(from, to)),
  grandPrix: (country) => eyebrow('Grand Prix', country),
  // An era is identified by its seasons; one still running is "2026–" (IA-25).
  era: (from, to) => eyebrow('Era', missing(from) ? null : span(from, to)),
}

/**
 * ONE LABEL PER CONCEPT (VD-81, DP-05; docs/design-system.md section 5).
 *
 * The tile strips and the provenance heading named one thing several ways: a
 * year span was *Seasons* on a driver, *Entered* on a constructor, *Grands
 * Prix* on a circuit, *Raced* on a car and *Span* on a Grand Prix; a row of
 * race_entries was *Entries*, *Race entries* and *Recorded entries*; the
 * section that says where a page's facts come from was *On the record*, *The
 * season on the record* and *Where this comes from* - and "On the record"
 * collided with /records and with "the race records" in a dozen notes. Two
 * words for one thing teach a reader they are two things (CD-12).
 *
 * So the words are here, once, and every strip in queries/*.js and every
 * provenance heading in both renderers reads them, as do the /records tables
 * a record's tiles sit one click from: a record is its *Value* and who it is
 * *Held by* in both, where the tiles once said *Value / Holder* and *Record*
 * already named the record itself. web/test/conventions.mjs (*one
 * vocabulary*) refuses a strip that writes one of these words as a literal,
 * and a synonym they replaced in any column or tile of queries/*.js.
 */
export const LABELS = {
  seasons: 'Seasons',
  entries: 'Entries',
  value: 'Value',
  heldBy: 'Held by',
  provenance: 'Where this comes from',
}

/**
 * The words LABELS replaced, each with the word that replaced it. Nothing on
 * the site reads this: web/test/conventions.mjs refuses each one in a strip
 * or a provenance heading in the source, and web/test/smoke.mjs on every page
 * it draws in both renderers, so the two tests cannot disagree about what a
 * synonym is.
 */
export const REPLACED = {
  Entered: LABELS.seasons,
  Raced: LABELS.seasons,
  Span: LABELS.seasons,
  'Race entries': LABELS.entries,
  'Recorded entries': LABELS.entries,
  Holder: LABELS.heldBy,
  'On the record': LABELS.provenance,
  'The season on the record': LABELS.provenance,
}

/**
 * How much prose may stand in the open on a reader's page (AF-98;
 * docs/design-system.md section 5): a register's lede, and a note beside
 * what it explains. The rest goes behind the note's disclosure
 * (components/Explain.jsx). Method pages - /data and the pages under it,
 * /about and /changes - are where the full accounts stand, and are not held
 * to it. test/units.mjs reads the strings, test/smoke.mjs the pages.
 */
export const LEDE_WORDS = 35
export const OPEN_WORDS = 30

/**
 * Why a driver's page can show two entry counts, and two start counts. Said
 * once, in both renderers: the review of #75 found fourteen pages printing
 * 393 beside 392 with nothing between them.
 *
 * It used to say that telling a start from an entry "needs a reason for each
 * non-start that no source here supplies", which was true until PD-15: the
 * result each source printed IS that reason, `position_text` holds it
 * losslessly, and the strip above now counts Starts from it on 447 pages. A
 * caveat that denies the figure beside it is worse than no caveat, so the
 * sentence states the rule instead - the same rule build.py's STARTED applies
 * to the records tables, in the same words as STARTED_RULE.
 *
 * The disagreement clause covers starts as well as entries for the same
 * reason: two drivers, Piquet and Raikkonen, have a published start count
 * that the race records do not reach, and a page showing both with nothing
 * between them is the defect #75 found.
 */
export const ENTRIES_NOTE = {
  line: 'Entries counts every race a driver was entered for; Starts leaves out the ones they never started. Where a published figure differs, both are shown.',
  how: 'How entries and starts are counted',
  more:
    'Entries is counted here from the race records, one for every race a driver was entered for, and ' +
    'wins, podiums and poles are counted the same way and checked against the published totals on every ' +
    'build. Starts is counted from those records too: an entry is a start unless the result the source ' +
    'printed says it never was - did not qualify, pre-qualify, start or practise, or excluded before the ' +
    'start - so a pit-lane start counts and so does a retirement on the first lap. The published entry ' +
    'and start figures are a separate count kept for the few drivers who have one, reached by rules this ' +
    'database does not hold. Where a published figure and the counted one disagree, both are shown and ' +
    'neither is corrected.',
}

/**
 * The site's whole account of where the reading happens, and what leaves.
 *
 * MOVED 2026-10-15 (IA-31, #981). Until then this sentence was the footer of
 * every page, with COUNTED_TOTALS after it: some 170 words, the same essay
 * under every table. It is now the account /data gives under
 * IN_THIS_TAB_HEADING, in both renderers and unchanged; every page's footer
 * carries FOOTER_PRIVACY and a link to it. Everything below is the history
 * of the sentence as the footer carried it, and still why each clause reads
 * as it does.
 *
 * The app's footer has made both claims since the database first opened in
 * the browser; the static footer made only the first half of the first one,
 * so the two things a reader most needs on arrival - that nothing they look
 * at or type is sent anywhere, and that the page keeps working once the
 * network goes - were told only to a reader who had already stayed long
 * enough for the database to load (CD-31). The search arrival and the no-JS
 * reader got neither, which is the same defect CD-04 fixed for the em dash,
 * in the same paragraph.
 *
 * It says "this tab" rather than "your browser", which is what the static
 * footer used to say, because that is the claim this site can keep: there is
 * no service worker here, so a second tab opened without a network has
 * nothing to render. It is also the phrasing the home page and /data already
 * use. The SQL console deliberately keeps "your own browser" in its Note,
 * because that sentence is about where the copy of the database lives - the
 * browser store data/cache.js writes - and not about which tab survives a
 * network loss.
 *
 * AMENDED 2026-09-22, because the site now counts arrivals (PD-0, #261).
 *     It used to say "Nothing you look at or type is sent anywhere", and that
 *     sentence stopped being true the moment prerender.js started writing a
 *     Cloudflare Web Analytics beacon into every page: the address you arrive
 *     on is sent, once, cookielessly, to Cloudflare. Shipping the beacon and
 *     leaving the sentence alone was never one of the options - a promise this
 *     site cannot keep is worse than the measurement is worth, and this is the
 *     paragraph a reader is most entitled to read literally.
 *
 *     THE FIRST ATTEMPT AT THE REPLACEMENT WAS WORSE THAN WHAT IT REPLACED.
 *     It said "moving between pages asks the network for nothing", which is
 *     false and more specifically false than the sentence it corrected: the
 *     thumb-URL builder in commons.js makes a Wikimedia address that the
 *     shared photograph component renders as an <img src>, so reaching any
 *     Season, Race, Constructor or Car page hands Wikimedia the reader's IP,
 *     the referrer and which photograph - and during the boot window main.jsx
 *     fetches the prerendered half of the page asked for. (Named indirectly
 *     because this file does not show a photograph, and the attribution rule
 *     in conventions.mjs reads source rather than prose to decide that.)
 *     Writing a narrower claim than the truth is the same failure as writing a
 *     wider one; it just takes a reviewer rather than a reader to catch it
 *     (review finding, 2026-09-22).
 *
 *     So the "nothing" clause is gone and what leaves is named. THE SECOND
 *     ATTEMPT NAMED TWO OF THE THREE. Every page preconnects to and fetches
 *     fonts.googleapis.com and fonts.gstatic.com (web/index.html), which hands
 *     Google the reader's IP, user agent and referrer on every load, including
 *     the pages with no photograph on them - and conventions.mjs's host table
 *     says in terms that the four `load` hosts "are the ones IN_THIS_TAB has
 *     to account for". A sentence of the form "what leaves is X and Y" is
 *     exhaustive, so two of four was a false sentence (review finding, #580).
 *
 *     AND IT WAS NOT ABSOLUTE WHERE IT COULD HAVE BEEN. A search, a sort or a
 *     SQL statement is kept in the address - urlstate.js writes a register's
 *     state there (IA-08) and Sql.jsx writes `?q=` - and the request for the
 *     page carries the address, query and all, so an arrival there sends the
 *     reader's own text to the server the page comes from, which is
 *     Cloudflare's. That is what "hands it over with the page" says. It is
 *     not the beacon that does it: measured, it drops the query string and
 *     the fragment before it sends anything (PM-52, #593;
 *     docs/MEASUREMENT.md has the measurement and how to run it again).
 *
 *     What the beacon does decide is the count: `"spa": false` means one
 *     beacon per document load and none on a route change, so "the address
 *     you arrive on, counted once" is exact and "each page you open" was
 *     wider than the truth. The claim and the tag are one decision, and if
 *     `"spa": false` is ever dropped this sentence is wrong before the next
 *     deploy finishes.
 *
 * AMENDED 2026-11-04, because home now shows a race weekend's forecast
 *     (AF-143), which the reader's browser asks Open-Meteo for: a fourth
 *     host that learns the reader's address, sent only from the home page,
 *     and only from a week before a weekend's first day until its last
 *     session starts (lib/forecast.js says when). It is sent the circuit's
 *     point, never the reader's, and no referrer.
 */
export const IN_THIS_TAB =
  'Every page here is a query against one SQLite file, running in this tab: nothing you search ' +
  'for, sort or type is sent as you do it. Four things leave: the address you arrive on, counted ' +
  'once and without cookies by Cloudflare; the photographs, from Wikimedia Commons as you reach ' +
  'them; the fonts, from Google; and, when the home page is open in the week before a race ' +
  'weekend or during it, a request to Open-Meteo for the forecast at the circuit. Moving between ' +
  'pages counts nothing further — but a search, ' +
  'a filter or a SQL statement is kept in the address, so arriving at one of those, by reload or ' +
  'by a link, hands it over with the page. Once it has loaded, this tab keeps working without a ' +
  'network.'

/**
 * What an em dash in a cell means, and where the career totals come from.
 *
 * The app's footer has said this since the totals were first counted; the
 * static footer never carried it, so the search arrival, the no-JS reader and
 * the first seconds of every cold visit got the convention's consequences
 * with the rule for reading them deleted (CD-04). A blank that is not
 * explained is read as a zero, which is the one thing it never is.
 */
export const COUNTED_TOTALS =
  'Career totals are counted from the race records wherever the records can support it, and an em ' +
  'dash means nobody has established that figure \u2014 never zero.'

/**
 * The footer, as every page carries it since IA-31 (#981): a line each, and
 * the full account one link away.
 *
 * The footer used to carry IN_THIS_TAB and COUNTED_TOTALS whole - some 130
 * words, the same on every page, and most readers came for the results and
 * never needed them there. Both now stand on /data, word for word: the first
 * under IN_THIS_TAB_HEADING, at IN_THIS_TAB_ANCHOR, the second under *How far
 * to trust it*.
 *
 * FOOTER_PRIVACY keeps only the half of IN_THIS_TAB that is true of the
 * moment, the claim home's standfirst already makes, and its link says in
 * its own words that something does leave. A short form that read as "nothing
 * is sent" would be the absolute IN_THIS_TAB was rewritten to stop making
 * (PD-0), so the link's name is part of the claim, not decoration.
 *
 * FOOTER_EM_DASH stays on every page because an em dash can appear on nearly
 * every page, and a blank that is not explained is read as a zero (CD-04).
 * It is COUNTED_TOTALS' second half in fewer words. When the rule stands
 * beside every table that can show one, which is AF-98's (#980) pass, the
 * footer can let it go.
 */
export const FOOTER_PRIVACY = 'It all runs in this tab, and nothing you search for is sent as you type it.'
export const FOOTER_PRIVACY_LINK = 'What does leave, and when'
export const IN_THIS_TAB_HEADING = 'What leaves this tab'
export const IN_THIS_TAB_ANCHOR = 'what-leaves'
export const FOOTER_EM_DASH = 'An em dash is a figure nobody has established, never a zero.'

/**
 * The dateline under the masthead (IA-30, design-system.md §3 *Masthead and
 * dateline*): which database the page is reading, when it was built, and the
 * next race on the calendar, as a newspaper's dateline says which edition is
 * in the reader's hand. App.jsx's <Dateline> and prerender.js's chrome() print
 * these words around the version, the date and the race.
 */
export const DATELINE_VERSION = 'Database v'
export const DATELINE_BUILT = ', built '
export const DATELINE_NEXT = 'Next race:'

/**
 * How to cite a page. The page is named by its address, not its title: the
 * app and the static page have titled the same route differently since the
 * prerenderer was written, and a citation is the one place that difference
 * must not show.
 *
 * The digest is here because the version and the build date are not an
 * identity. `VERSION` moves on a release and `BUILT` only on a harvest
 * refresh, while the file this site serves is rebuilt on every deploy: on
 * 2026-09-21 the site's f1.db and the v2.24 release asset both said
 * `v2.24, built 2026-09-16` and differed by five columns and 452 row hashes
 * (SD-24). The sentence this replaced ended "the version and build date fix
 * which figures you saw", which was the false half of exactly that.
 *
 * db-manifest.json's `digest` is the first sixteen hex digits of the SHA-256
 * of the bytes the reader actually opened, and both renderers read it from
 * that one file, so a citation cannot name a file the page was not built
 * from. It is not optional: a citation with no digest is the claim this
 * change exists to stop making, so the callers withhold the whole aside
 * rather than print a weaker one.
 */
export const citation = (version, built, digest, url) =>
  `Cite this page as Lap Ledger, database v${version} built ${built}, digest ${digest}, ${url}. The digest names the exact file the figures came from; a version and a build date alone can name more than one.`

/**
 * The sources behind a page, named with what each lets a reader do (CD-08).
 *
 * A citation that names only this site cites a middleman; the rows on the
 * page came from somewhere, and `source_id` on every row that carries a
 * `source` says where as a join. The page's own query lists the registry
 * entries its rows resolve to, in the registry's order.
 *
 * The terms are read from the columns the build enforces -
 * `redistributable`, `share_alike`, `attribution_required`, which
 * `SOURCE_LICENCE` in data/current.py sets for every source and the build
 * refuses to guess - and not from `licence`, which is prose written for a
 * person and would change the citation whenever its wording did. The labels
 * are the ones `/data` gives the three classes. A `no` source cannot reach a
 * page (verify.py fails on a row citing one), but it is named for what it is
 * rather than dropped if one ever did.
 *
 * No confidence tier here, deliberately: a tier moves between builds, and a
 * citation carrying one would make an old citation say something it did not.
 * The tier is on the page, where it is dated by the build it came from.
 *
 * Returns the parts either side of the words that link to the sources page,
 * so the app can make them a Link and the static page an anchor and the text
 * stays one string. `null` for a page whose rows name no source at all.
 */
export const SOURCES_LINK = 'The sources page'

export const licenceTerms = ({ redistributable, share_alike: shareAlike, attribution_required: credit }) =>
  redistributable === 'facts-only'
    ? 'facts only'
    : redistributable !== 'yes'
      ? 'not redistributable'
      : shareAlike
        ? 'redistributable, share-alike'
        : credit
          ? 'redistributable with attribution'
          : 'redistributable'

export const behindThisPage = (sources) => {
  if (!sources?.length) return null
  const named = sources.map((s) => `${s.source} (${licenceTerms(s)})`)
  const listed = named.length === 1 ? named[0] : `${named.slice(0, -1).join(', ')} and ${named.at(-1)}`
  return { before: `Behind this page: ${listed}. `, after: ' gives each licence in full.' }
}

/**
 * What the digests on `/data` are, said once for the app and the static page.
 *
 * It names the site's own SHA256SUMS rather than a release's. The sentence
 * this replaced sent a reader to the release's list, and following it was a
 * FAILED: that list digests the release's copies correctly, and the copy
 * served from here has moved on since the tag (SD-24).
 *
 * It does not say "the manifest this page loaded the database by", because the
 * prerendered half of /data prints this sentence too and has loaded nothing.
 * Nor does it promise digests of everything served from here: the list names
 * what it covers, which is the only form of that claim that cannot go stale.
 *
 * "SHA256SUMS" appears exactly once, and each renderer links that one
 * occurrence by splitting on it - held by a unit case in test/units.mjs,
 * because the failure is silent in both renderers and different in each.
 */
export const DIGEST_NOTE =
  'The first sixteen hex digits of each file\u2019s SHA-256, as db-manifest.json carries them. ' +
  'SHA256SUMS, beside the files themselves, gives the whole of each and names what it covers; it ' +
  'is rewritten on every deploy, and the copies attached to a release are digested by that ' +
  'release\u2019s own list instead.'

/**
 * The download paragraph's two sentences that must not drift between the
 * static SQL page and the app's. IA-15 landed the links on the prerendered
 * page and the app never carried them, so the two renderers disagreed about
 * whether the file could be had at all; SD-09 adds the sentence that the
 * artefact answers its own documentation questions offline, which nothing
 * public said.
 */
export const TWO_FILES =
  'Two files rather than one because distributing them together keeps them a collective ' +
  'database: merging them would pull 117,000 unrelated rows under the centrelines\u2019 ' +
  'share-alike licence. Take both, or you have no geometry and no way to get it.'

export const SELF_DESCRIBING =
  'Everything you need to read it is inside it: SELECT * FROM data_dictionary for what a row ' +
  'of each table is and what the schema says of each column, SELECT sql FROM sqlite_master for the ' +
  'commented schema, SELECT * FROM meta for the version, the build date and what is held, ' +
  'and SELECT * FROM source_registry for the licence of every row.'

/**
 * The claim `/data` makes, in the words the project settled on while the
 * repository was private (docs/LANDED.md, Declined: "Making the repository
 * public"): what was checkable from the artefact alone. The repository went
 * public on 2026-09-14, and REPRODUCIBLE, further down /data, now says what
 * that adds - the checks, the sources and a rebuild to compare (AF-02). The
 * app and the static page must claim the same thing.
 */
export const CROSS_CHECKED =
  'Figures are compared with an independent source where one is held, and the data says what ' +
  'that covers: a confidence tier on every row, which columns a second source agreed with, both ' +
  'readings where a disagreement is recorded, and a register of what nobody has established.'

/**
 * Why four tables are empty, stated as the position it is rather than as an
 * apology (PD-12). A licence decision, not a missing feature —
 * docs/TIMING-ARCHITECTURE.md — and the one thing a reader comparing this
 * with its upstream most needs told before they go looking: the absence is
 * what makes every figure here one they may republish. It is a claim about
 * the licences on offer, not about what anyone may lawfully do - FOM and its
 * licensees redistribute timing every weekend - and it names race timing,
 * because the qualifying table holds 27,000 lap times F1DB publishes under
 * CC BY (the review of #94), and race_entries each car's finishing time and
 * gap from the race's classification, a result rather than timing (AF-157).
 */
export const NOT_HELD =
  'Nobody publishes Formula One race timing under a licence that permits passing it on, so this ' +
  'database holds none of it: lap times, stints, race timing and race control messages ship as ' +
  'four empty tables, on purpose. Everything that is here may be passed on under the licence ' +
  'shown beside it; the pit stops, the qualifying times and each race’s finishing times come ' +
  'from F1DB, whose CC BY 4.0 allows exactly that.'

/**
 * Where NOT_HELD sits on /data, for the links that promise it: the console's
 * "Why this is so", beside an empty timing table and under a read of one,
 * landed at the top of the page with the paragraph well below (CD-42). Both
 * renderers put it on the paragraph, so the link works on a cold arrival at
 * the static page as well as in the app.
 */
export const NOT_HELD_ANCHOR = 'not-held'

/**
 * The same position in one line, for the two places a paragraph will not go:
 * beside each of the four tables in the console's schema browser, and as the
 * empty result when a statement reads one of them.
 *
 * That second placement is the one that matters (CD-05). `SELECT * FROM laps`
 * answering "The statement ran and matched nothing." reads, to the developer
 * evaluating this database, as a bug in their own query - and the explanation
 * was only ever on a page they had no reason to open. The words say what
 * NOT_HELD says at length, and for the same reasons: the licences on offer
 * rather than the law, and race timing rather than lap times.
 *
 * TIMING_EMPTY_TABLES is the list both placements test against, so a fifth
 * table would not have to be remembered in two places.
 */
export const TIMING_EMPTY_TABLES = ['laps', 'stints', 'race_timing', 'race_control_messages']

export const timingEmpty = (table) =>
  'Empty by design: no source licenses Formula One race timing on terms that allow passing it ' +
  `on, so ${table ?? 'this table'} ships with no rows.`

/**
 * The photographs section, in the words both renderers use.
 *
 * Car.jsx wrote these two sentences and scripts/prerender.js now writes the
 * same section into the static page (PD-19), so they live here for the same
 * reason ENTRIES_NOTE does: a caveat that says one thing before the app loads
 * and another after it is a caveat nobody can rely on.
 *
 * UNCHECKED_NOTE is a pair because the mark sits inside the sentence and each
 * renderer draws it differently - the app as a <span className="pill">, the
 * static page as the same span written out. Splitting the prose is what lets
 * the prose itself be written once.
 */
export const PHOTOGRAPHS_NOTE =
  'From Wikimedia Commons, each shown with the photographer and licence its terms require.'

/**
 * How many photographs a strip draws, and how wide each one is asked for.
 *
 * Both renderers claim they cannot draw a different six - components/
 * Photographs.jsx and scripts/prerender.js - and until these were one
 * constant that claim rested on two literals happening to agree. A strip
 * truncated to six says "6 of 51", so the number is in the heading as well as
 * in the slice; there is no second place for it to be wrong.
 */
export const PHOTOGRAPHS_SHOWN = 6
export const PHOTOGRAPH_WIDTH = 600

/**
 * The most columns a lead chart may draw in the opening slot (VD-84).
 *
 * The slot is five columns of twelve, 458 px at 1180, its narrowest, and a
 * column chart's plot inside it 382 px. §7 of the design system holds a
 * chart's hover target to 6 px at every width, and 382 / 6 is 63: a team
 * that has entered more seasons than that - Ferrari, 77 - cannot keep its
 * marks usable beside the header, so its chart leads under the tiles at
 * the full width instead, and the slot is left empty for the header. The
 * smoke suite measures every column chart in a slot at 1180, so a change to
 * the grid or the chart's margins that makes this wrong fails there.
 */
export const SLOT_MARKS = 63

/**
 * The rest of a strip, behind a disclosure (PD-64).
 *
 * "6 of 51" in a heading with no way to the other 45 is a count of what the
 * page withholds. The remainder sits in a closed <details> in both
 * renderers: there to open, and not drawn inline, because the VD-66
 * critique found these pages too long already. A lazy image inside a closed
 * disclosure is not fetched until it is opened.
 */
export const photographsMore = (n) => `${n} more photograph${n === 1 ? '' : 's'}`

/** The same disclosure's words where the strip draws none ahead of it (AF-97). */
export const photographsAll = (n) => `Show ${n === 1 ? 'the photograph' : `the ${n} photographs`}`

/**
 * A circuit's gallery (AF-97): the photographs Commons files under the
 * circuit's own category, after the page's own sections. The strip draws
 * none and the disclosure holds them all, whether or not the header has a
 * photograph: a lazy image inside it is not fetched, and a reader who does
 * not open it downloads nothing for it.
 */
export const CIRCUIT_GALLERY_TITLE = 'Photographs of this circuit'

export const CIRCUIT_GALLERY_NOTE =
  "Filed on Wikimedia Commons under this circuit's own category. " +
  "The filing is the Commons editors' and has not been checked here."

/** How many of them the page draws before the disclosure: none. */
export const CIRCUIT_GALLERY_SHOWN = 0

/**
 * A race page's two strips, each headed with what it is (PD-64).
 *
 * The race page used to head the lead photograph of each car that entered
 * "Photographs", and a reader takes a photograph on a race page to be of
 * that race. Now the race's own photographs - filed under its Commons
 * category - lead, under a heading that says so, and the cars follow under
 * one that says what they are: on every race page that has them, whether or
 * not the race has photographs of its own, so the heading never changes
 * meaning from one race to the next.
 */
export const RACE_PHOTOGRAPHS_TITLE = 'Photographs from this race'

export const RACE_PHOTOGRAPHS_NOTE =
  "Filed on Wikimedia Commons under this race's own category. " +
  "The filing is the Commons editors' and has not been checked here."

export const RACE_CARS_TITLE = 'The cars in this race'

export const RACE_CARS_NOTE =
  "The photograph each car's Wikipedia article leads with, from Wikimedia Commons: taken wherever " +
  'and whenever that was, not necessarily at this race.'

/** What a race photograph shows, for its alt: the race, since the heading is the caption. */
export const racePhotographAlt = (year, name) => `At the ${year} ${name}`

/** The link under a race's own strip, or a circuit's, to everything its category holds. */
export const categoryLink = (category) => `Everything filed under ${category.replace(/^Category:/, '')} on Wikimedia Commons`

export const UNCHECKED_MARK = 'unchecked'

export const UNCHECKED_NOTE = [
  'A photograph marked',
  'has a file name that does not name the car it is shown for.',
]

/** What the mark means, behind the caveat's line (AF-98). */
export const UNCHECKED_WHY = {
  how: 'What unchecked means',
  more:
    'Most are still the right car, filed under the driver rather than the machine. An AI model ' +
    'looked through them in December 2026 for any with no car in the picture, but nobody has ' +
    'confirmed them one by one.',
}

/**
 * Where the project itself is, and the one way back into it.
 *
 * Until 2026-09-14 the repository was private, so the site published the data
 * and withheld every document that explains it, and a reader who spotted a
 * wrong value had nowhere to say so. Both addresses live here for the reason
 * every other shared string does: the app and the prerenderer must offer the
 * reader the same door, and a second copy of a URL is a copy that can rot.
 */
export const REPOSITORY = 'https://github.com/Alex-Farley/formula-1-data'

/*
 * The uncompressed database is not served by this site: Cloudflare will not
 * host a single file over 25 MiB, and f1.db passed that when practice arrived
 * (LV-03, D-47). The site serves f1.db.gz, which the app reads and a reader
 * gunzips; the file as built is the repository's committed copy on main,
 * which the next deploy is built from - usually the database this site is
 * running, and ahead of it between a merge and its deploy.
 */
export const RAW_DATABASE_URL = `${REPOSITORY}/raw/main/f1.db`

/**
 * The facts artefact (PD-41, PD-55), in one set of words for /data's two
 * renderers. f1-facts.db is a release asset that tools/facts_export.py builds
 * (PD-54) and this host does not serve, so neither renderer links a download
 * of it; what a reader can follow is the declaration it is built from, which
 * names everything it leaves out. LICENSE-DATA and ATTRIBUTION.md say the
 * same, at length, under *The facts artefact*.
 */
export const FACTS_FILE =
  'f1.db as a whole is CC BY-SA 4.0. Its facts are also published alone, as f1-facts.db, ' +
  'under CC BY 4.0 with no share-alike: f1.db less everything that stays share-alike \u2014 ' +
  'chiefly the car specifications, circuit layouts and quotations taken from ' +
  'Wikipedia, the prose not granted CC BY 4.0, and the register of Commons photographs ' +
  '\u2014 with the race rows that cite a Wikipedia season article rebuilt from F1DB, so that ' +
  'nothing Wikipedia made is in it. It is a release asset published beside f1.db, from the ' +
  'first release after v2.25, rather than a file served from here, and LICENSE-DATA states ' +
  'its terms.'

export const FACTS_DECLARATION = 'tools/facts_artefact.py'
export const FACTS_DECLARATION_URL = `${REPOSITORY}/blob/main/${FACTS_DECLARATION}`
export const FACTS_DECLARATION_NOTE = 'names every table and column it leaves out, and why.'

export const GUNZIP_NOTE = 'One gunzip gives the SQLite file:'

/*
 * The static JSON API (scripts/api.mjs, D-48): the database as one file per
 * thing a reader looks up, written at build time from the same f1.db, so it
 * never disagrees with the pages. Said once here, for both halves of /data.
 */
export const API_HEADING = 'As JSON'
export const API_NOTE =
  'The same data as static JSON, one file per driver, constructor, circuit, season and race weekend, open to any site’s scripts. It is rebuilt with every deploy and carries its licence and version in every file; the index lists the rest.'
export const API_ENDPOINTS = [
  ['api/v1/index.json', 'the index: every endpoint, and what the files were written from'],
  ['api/v1/drivers.json', 'the drivers, one row each; then api/v1/drivers/{id}.json'],
  ['api/v1/constructors.json', 'the constructors; then api/v1/constructors/{id}.json'],
  ['api/v1/circuits.json', 'the circuits; then api/v1/circuits/{id}.json'],
  ['api/v1/seasons.json', 'every season; then api/v1/seasons/{year}.json'],
  ['api/v1/races/2026/15.json', 'a race weekend, every session: api/v1/races/{year}/{round}.json'],
]
// The reader's form, named explicitly. Bare `issues/new` lands on the
// chooser and then on item.yml, which prefills an `XX-nn:` title and asks
// for a critique prefix, a `next.py --next-id` lookup and a board drag - it
// would tell a reader who has found a wrong pole position that their report
// is malformed, which is the failure SD-04 is about, one step further on.
export const REPORT_URL = `${REPOSITORY}/issues/new?template=report.yml`

/**
 * The inbound channel, in the words both renderers use.
 *
 * A report with no destination is worse than none, so the promise is the one
 * this project can keep and already documents in CONTRIBUTING.md: two sources
 * that disagree are recorded in `discrepancies` and published with the data
 * rather than one being picked silently, and a fact nobody has established is
 * listed in `known_gaps`. Neither is closed by choosing a side, which is why
 * a reader who knows something is the cross-check this project cannot
 * generate for itself.
 */
export const REPORT_ASK = 'Found something wrong?'
export const REPORT_LINK = 'Report it'
export const REPORT_PROMISE =
  'What two sources disagree about is recorded and published rather than quietly picked, and ' +
  'what nobody has established is listed as a gap.'

/**
 * The same invitation beside a disagreement the database has not settled.
 *
 * Only beside an OPEN one: a reading explained as each side being right about
 * something is not waiting for anybody, and asking a reader to settle it
 * would misdescribe the row they are looking at.
 */
export const SETTLE_ASK = 'If you can settle it against a source that can be checked, '
export const SETTLE_LINK = 'report what you have'

/**
 * The four documents that explain the database, served from the site beside
 * the files they describe.
 *
 * The obligation follows the file, not the repository: lapledger.org serves
 * the data to anyone, so the schema that documents it and the two notices
 * that set its terms are served from the same place rather than from a
 * repository a reader has no reason to look in. `f1-geometry.db`'s own `meta`
 * row and each release body already name these files; until now those names
 * resolved to nothing a downloader could reach.
 *
 * checks.txt joined them under AF-02: what verify.py said of the committed
 * f1.db, check by check. CI's result is in Actions, not where the file is
 * taken, and the deploy reports nothing ([D-10]); verify.py writes the list
 * and holds the committed copy to its own run, so the gate stays in CI
 * ([D-11]) and the site serves its result.
 *
 * One list, read by both renderers, so the static page and the app cannot
 * offer different documents. `web/scripts/prepare-assets.js` stages exactly
 * these four and refuses to build without them.
 */
export const DOCUMENTS = [
  [
    'schema.sql',
    'The schema, commented: every table, every column, and the reasoning behind the ones that need it.',
  ],
  [
    'ATTRIBUTION.md',
    'Where each part of the data came from, what its licence requires, and what that requirement cost or bought.',
  ],
  [
    'LICENSE-DATA',
    'The terms the data is offered under \u2014 CC BY-SA 4.0; CC BY 4.0 for the columns holding this project\u2019s own writing: its reading of each disagreement, its account of each gap and the prose of eleven of its twelve reference tables; and CC BY 4.0 for f1-facts.db, the facts alone \u2014 and why share-alike rather than something looser.',
  ],
  [
    'checks.txt',
    'What verify.py said of this build of f1.db: every check by name, in the order it ran, with whether it held, and what it found where it did not. It is published under CC BY-SA 4.0, as f1.db is.',
  ],
]

export const DOCUMENTS_NOTE =
  'The database is served from here, so the documents that explain it are served from here too.'

/**
 * AF-02, part (3): the build is public and reproduces, which is the
 * strongest thing this project can say about the file, and /data said
 * nothing of it. Split around the repository link, as ABOUT_REPOSITORY is,
 * so each renderer draws the anchor in its own markup; backticks are code,
 * read by codeSpans in both.
 *
 * Each clause is one something holds: `make all` needs only the standard
 * library (README, "No dependencies"); ci.yml rebuilds on every pull
 * request and every push to main, and fails when the committed f1.db is not
 * the rebuild's bytes; db-manifest.json's `sha256` is the digest of the uncompressed file
 * (prepare-assets.js); and checks.txt is held to verify.py's own run.
 */
export const REPRODUCIBLE = [
  'The build is public, and it reproduces. ',
  'The repository',
  ' holds the build, the checks that gate it and the source data they read. On a clone of it, ' +
    '`make all` rebuilds `f1.db` from those sources on Python 3.9 or later and its standard ' +
    'library alone, and CI does the same on every pull request and every push to main, failing ' +
    'any commit whose `f1.db` differs from the rebuild by a byte. So the file served here can be checked rather than taken on trust: gunzipped, its ' +
    'SHA-256 is the `sha256` in `db-manifest.json`, and `checks.txt` is what `verify.py` said of it.',
]

/**
 * Who publishes this, and what the site is willing to promise about it.
 *
 * Nothing on any of the 3,545 pages here said who keeps this database, what
 * goes into it, or what becomes of it if the person keeping it stops. A
 * reader deciding whether to cite it, or an editor deciding whether it can be
 * a source, had a footer crediting F1DB and Wikipedia and no answer at all
 * about the thing in front of them. The name is the one already on LICENSE
 * and LICENSE-DATA; this page is where a reader can reach it.
 *
 * The prose lives here rather than in About.jsx for the reason every other
 * shared string does: /about is prerendered as well as rendered, and a page
 * whose whole subject is what this site promises is the last page on which
 * the static half and the app may say different things.
 *
 * Two things a reader will look for are deliberately NOT claimed. There is no
 * correction route off GitHub and no stated turnaround, because neither is
 * this page's to invent; and no permanent archive is promised, because none
 * has been deposited. What is written instead is what is true today, which is
 * the only version of this page worth having.
 */
export const MAINTAINER = 'Alex Farley'

export const ABOUT_LEDE =
  'Who keeps this database, what goes into it and what is refused, how to say it is wrong, how ' +
  'often it changes, and what becomes of it if the person keeping it stops.'

/**
 * The link out to the project itself, split around its own anchor text for
 * the same reason UNCHECKED_NOTE is: the words are decided once and each
 * renderer draws the anchor in its own markup.
 */
export const ABOUT_REPOSITORY = [
  'The build, the checks that gate it and the source data they read are all public, so what this ' +
    'page says about itself can be read rather than taken on trust: ',
  'the repository',
  '.',
]

/**
 * The page itself: six questions, in the order a reader asks them.
 *
 * `after` names the one linked block a section ends on, so both renderers put
 * it in the same place and neither decides for itself which section gets it.
 */
export const ABOUT = [
  {
    title: 'Who publishes this',
    after: 'repository',
    paragraphs: [
      `Lap Ledger is built and kept by ${MAINTAINER}, one person, in the open. It is not a Formula ` +
        'One publication: it is unaffiliated with Formula One, with the FIA and with every team, ' +
        'nothing here is licensed from any of them, and nobody at any of them has checked it.',
    ],
  },
  {
    title: 'What goes in, and what is refused',
    paragraphs: [
      'A fact goes in only with a source somebody else can check, and it carries the standing of ' +
        'that source with it — an official FIA or formula1.com source is the only thing that ' +
        'reaches the top of the confidence ladder, and nothing is promoted to it without one. A ' +
        'figure nobody has established is left empty rather than guessed at, and an empty figure ' +
        'is never a zero.',
      'Two things are refused outright. A source whose licence does not allow its rows to be passed ' +
        'on is classified as such on the register, and the build refuses a database in which any ' +
        'row cites one. And Formula One race timing, which nobody publishes under terms that permit ' +
        'passing it on, so lap times, stints, race timing and race control messages ship as four ' +
        'empty tables on purpose.',
    ],
  },
  {
    title: 'When two sources disagree',
    paragraphs: [
      'Neither reading is picked quietly. The disagreement is written into the database as a row of ' +
        'its own — both figures, and what each source says — and published beside the data; a ' +
        'fact nobody has established is listed in the gap register with what would close it. Both ' +
        'registers ship inside the file you can download, so a question this database has not ' +
        'settled is one you can see rather than one you have to catch it out on.',
    ],
  },
  {
    title: 'If something here is wrong',
    after: 'report',
    paragraphs: [
      'A reader who has spotted a wrong figure is the cross-check this project cannot run on ' +
        'itself. The report form asks for the page, the figure and what says otherwise, and for ' +
        'nothing about how this project files its own work.',
      'What a report gets is an answer on the issue it opens and one of four outcomes: a ' +
        'correction, a recorded disagreement, a recorded gap, or a reason it was not taken. It is ' +
        'read by the one person named above, who does not do this full time. There is no desk ' +
        'behind it and no promised turnaround, and saying so is better than promising one nobody ' +
        'is staffed to keep.',
    ],
  },
  {
    title: 'How often it changes',
    paragraphs: [
      'F1DB publishes a race within a day or two of it being run; the harvest here is re-fetched ' +
        'from it every morning at 06:00 UTC, and every three hours from a weekend\u2019s first ' +
        'practice session until three days after its race. It is published only once the rebuilt ' +
        'database has passed every check, so the race record follows a race within hours of F1DB ' +
        'publishing it. Everything else — the eras, the regulations, the registers, the prose — ' +
        'moves when somebody works on it.',
      'Every page names the database version it is running on, the date that database was built, ' +
        'and a digest of the file itself. The digest is what fixes which figures you were shown: ' +
        'the version moves on a release and the build date only when the harvest does, while the ' +
        'copy this site serves is rebuilt whenever anything changes \u2014 so a version and a date ' +
        'together can name more than one file, and a digest names one.',
    ],
  },
  {
    title: 'If this stops',
    paragraphs: [
      'The database is a pure function of its sources and a published build script: the same inputs ' +
        'produce the same bytes, which is why the build date inside it is a constant rather than a ' +
        'timestamp. Every release carries a SHA256SUMS file and this site serves one for the copies ' +
        'it hands out, so a copy can be checked against the digests the build produced rather than ' +
        'against this site still being up.',
      'The data is offered under CC BY-SA 4.0 \u2014 with the columns named in ' +
        'meta.project_prose_columns, this project\u2019s reading of each disagreement, its ' +
        'account of each gap and the prose of eleven of its twelve reference tables, under CC BY 4.0 ' +
        '\u2014 and the code under the MIT licence, except the livery palette in ' +
        'web/src/lib/liveries.js, which is CC BY-SA 4.0; the circuit ' +
        'centrelines are © OpenStreetMap contributors under ODbL 1.0, and that obligation follows ' +
        'f1-geometry.db alone. So if the person ' +
        'named above stops, what has already been published stays readable, checkable and ' +
        'rebuildable by anybody holding a copy — which is the most this page can honestly ' +
        'promise, and worth more than a promise to carry on.',
    ],
  },
]
