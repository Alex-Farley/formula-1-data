/**
 * What changed, and when: the record behind /changes and feed.xml (SD-20).
 *
 * WHY THIS FILE EXISTS
 *     `refresh.yml` rebuilds the harvest from F1DB every morning at 06:00 UTC
 *     and commits the result when, and only when, the rebuilt database has
 *     passed every check. Until SD-20 that was invisible from outside. There was
 *     no feed, no page saying what had moved, and nothing a reader could
 *     subscribe to — so the one genuinely recurring reason to come back, that
 *     the data changed, was the one thing the site never said. The facts an
 *     entry needs were computed every day and then dropped.
 *
 * WHAT AN ENTRY IS
 *     A race with its result (below), or a published state of the database,
 *     the latter identified by the PAIR
 *     (`meta.version`, `meta.built`). Both halves are needed because the two
 *     ways this database changes move different halves:
 *
 *       - a release bumps `VERSION` in build.py, and `release.yml` tags it;
 *       - a refresh leaves `VERSION` alone and moves `BUILT`, because
 *         refresh.yml dates the build on the one morning the data genuinely
 *         changed. It commits nothing when F1DB matches the harvest already.
 *
 *     So a refresh that changed something produces an entry with an id no
 *     previous entry had - a second one on the same day adds to the first's,
 *     the build date being a day - and a refresh that changed nothing produces no
 *     entry at all — which is the behaviour SD-20 asks for, obtained from the
 *     dating rule that was already there rather than from a second record that
 *     could disagree with it.
 *
 * WHERE THE CURRENT ENTRY COMES FROM
 *     Not from a list. It is composed at build time from the database's own
 *     `meta` table and counted from its own rows, by `currentBuild()` below,
 *     so it cannot describe a version other than the one it ships with and no
 *     morning's refresh needs a human to write it down.
 *
 * WHERE THE EARLIER ONES COME FROM (SD-23)
 *     Two lists, because the current database can no longer be asked about
 *     them. RELEASES, below, is every tagged release, appended by hand and
 *     kept for good. REFRESHES, in lib/refreshes.js, is the last thirty
 *     refreshes that moved data, each with what it moved, written by
 *     tools/refresh_log.py as refresh.yml lands it: a window and not the whole
 *     history, by the maintainer's ruling on #412. A refresh older than that
 *     is in the git history and in the release after it.
 *
 *     A refresh is recorded on the morning it lands, so the newest one is
 *     normally the current build too. The feed gives a pair one entry: the
 *     current build's, then a release's, then a refresh's - and the
 *     current build's and a release's each say what their refresh moved, so
 *     nothing is lost to the overlap.
 *
 * A RACE HAS AN ENTRY OF ITS OWN (SD-28)
 *     A build's entry says how many rows there are, which is what a
 *     maintainer wants to know. What a reader waits for is the result, so
 *     each race of the latest season with one is an entry too: its winner,
 *     pole and fastest lap, linking to its page. Its id is the race's, so no
 *     later build replaces it. They are in the feed alone: /changes lists
 *     what was published, and the season page is already the list of races.
 *
 * WHY NOT READ THE TAGS AT BUILD TIME
 *     Because the prerender runs on Cloudflare, whose checkout depth this
 *     project does not control, and a build step whose execution you cannot
 *     establish is worth less than no build step [D-09]. The tags are read
 *     once, by a person, and committed here as ordinary source.
 */

import { raceDay } from './refresh.js'
import { REFRESHES } from './refreshes.js'

/**
 * Every tagged release, newest first.
 *
 * `version` and `built` are what build.py carried at that tag; `published` is
 * the day the tag was made, which is the day the release reached a reader and
 * so the day the entry is dated by.
 *
 * `title` is the release's own words from the repository's history rather than
 * a summary written afterwards - but not from one place, because the releases
 * were not all made the same way. Whichever of these the release actually has,
 * in this order: the annotated tag's own subject; the release commit's subject
 * where the tag points at a merge whose body carries it; the version-bump
 * commit's subject otherwise, without the item id in front of it. Adding a row
 * means reading that release's history, not inventing a line that reads like
 * the others.
 *
 * v2.22 is absent because it was never tagged: this lists what was published,
 * not what the version counter passed through.
 *
 * The current build is here only when it is a release. Its feed entry is
 * `currentBuild()`'s either way, composed from the database. Appending a
 * release to the top of this list, once it is tagged, is how it becomes part
 * of the permanent record; test/conventions.mjs fails when the id ledger has
 * taken in a release this list has not.
 */
export const RELEASES = [
  {
    version: '2.29',
    built: '2026-12-07',
    published: '2026-12-30',
    title:
      'Every past season’s entry list, which drivers are related, a data dictionary, and the chassis for 4,470 race entries that had none; no race result, grid, points, standing or qualifying row has changed since v2.28.',
  },
  {
    version: '2.28',
    built: '2026-12-07',
    published: '2026-12-15',
    title:
      'The Qatar and Abu Dhabi Grands Prix, the 2026 season’s last two rounds, and 341 corrected rows: 232 drivers, 56 race entries, 49 circuits, 2 constructors, 2 races.',
  },
  {
    version: '2.27',
    built: '2026-11-22',
    published: '2026-11-24',
    title: 'v2.27 - VERSION 2.26 -> 2.27, for the release after the Las Vegas GP',
  },
  {
    version: '2.26',
    built: '2026-10-14',
    published: '2026-10-16',
    title: 'v2.26: the CC BY 4.0 facts artefact, and results through the latest refresh',
  },
  {
    version: '2.25',
    built: '2026-09-28',
    published: '2026-09-29',
    title: 'v2.25: practice, sprint qualifying and the Friday drivers, and the JSON API',
  },
  {
    version: '2.24',
    built: '2026-09-16',
    published: '2026-09-16',
    title: 'v2.24, and a release reminder measured against this project’s own releases',
  },
  {
    version: '2.23',
    built: '2026-09-09',
    published: '2026-09-13',
    title: 'v2.23 — the records are derived, not published',
  },
  {
    version: '2.21',
    built: '2026-09-09',
    published: '2026-09-11',
    title: 'v2.21: pole is its own column',
  },
  {
    version: '2.20',
    built: '2026-09-09',
    published: '2026-09-09',
    title: 'v2.20: release the Parquet export',
  },
  {
    version: '2.19',
    built: '2026-09-09',
    published: '2026-09-09',
    title: 'v2.19: split the race date into a display value and an ISO day',
  },
  {
    version: '2.18',
    built: '2026-09-09',
    published: '2026-09-09',
    title: 'v2.18: give every race a date, and close the last fastest-lap gap',
  },
  {
    version: '2.17',
    built: '2026-09-09',
    published: '2026-09-09',
    title: 'v2.17: fix three silent release defects, and write down the conventions',
  },
]

/** The feed's address, relative to the base, in one place. */
export const FEED_FILE = 'feed.xml'

/**
 * A build's permanent id.
 *
 * A tag: URI rather than the page's URL, because every build links to the same
 * page — /changes — and a feed reader that keyed on the link would treat the
 * whole history as one item it had already seen. The date part is the
 * authority date, fixed at this project's first release year, so the id of a
 * given build never changes; the specific part is the pair that defines the
 * entry.
 */
export const entryId = ({ version, built }) => `tag:lapledger.org,2026:db/${version}/${built}`

/**
 * A race's permanent id: its season and its Grand Prix, never its round
 * number, which F1DB moves when it drops a round before it. Under `race/`, so
 * it cannot meet a build's.
 */
export const raceEntryId = ({ year, gp_id }) => `tag:lapledger.org,2026:race/${year}/${gp_id}`

/**
 * A race as a feed entry, from a row of queries/changes.js's RACE_RESULTS.
 *
 * Dated by the race's own day, as F1DB dates it. The day the result reached
 * this database would be the better date and is not held: the build that
 * first carried it has been replaced by the ones since.
 */
export const raceEntry = (race) => ({
  id: raceEntryId(race),
  published: race.date_iso,
  title: `${race.year} ${race.name_used}: won by ${race.winner}`,
  path: `races/${race.year}/${race.round}`,
  summary:
    `Run on ${raceDay(race)}. Winner: ${race.winner}${race.winning_team ? ` (${race.winning_team})` : ''}. `
    + `Pole: ${race.pole ?? 'not established'}. Fastest lap: ${race.fastest ?? 'not established'}.`,
})

/**
 * The entry for the database as it stands, from its own meta and its own rows.
 *
 * `figures` are the counts a reader would want to know had moved. They are
 * counted here rather than stored, so they are the database's answer and not a
 * claim about it that could go stale — the same reason README's figures are
 * spans written from f1.db and checked by verify.py.
 */
export const currentBuild = ({ version, built, figures }) => ({
  version,
  built,
  published: built,
  title: `Database v${version}, built ${built}`,
  figures,
  isCurrent: true,
})

/** One of `forms`, singular or plural, with its count. */
const counted = (n, [one, many]) => `${n.toLocaleString('en-GB')} ${n === 1 ? one : many}`

/** `a`, `a and b`, `a, b and c`. */
const listed = (items) => [items.slice(0, -1).join(', '), items.at(-1)].filter(Boolean).join(' and ')

/** What a row of each table tools/refresh_log.py counts is, to a reader. */
export const MOVED_NOUNS = {
  race_entries: ['race entry', 'race entries'],
  qualifying: ['qualifying row', 'qualifying rows'],
  sprint_qualifying: ['sprint qualifying row', 'sprint qualifying rows'],
  sprint_results: ['sprint result', 'sprint results'],
  practice: ['practice row', 'practice rows'],
  pit_stops: ['pit stop', 'pit stops'],
  standings: ['standings row', 'standings rows'],
}

/** What a refresh moved, in words: a line of refreshes.js, said once for /changes and the feed. */
export const refreshMoved = ({ results, moved }) => {
  const rows = Object.entries(moved).map(([table, n]) => counted(n, MOVED_NOUNS[table]))
  if (!results.length && !rows.length) return 'No new race result, and no change to an earlier one.'
  const arrived = results.length
    ? `Result${results.length === 1 ? '' : 's'} of the ${listed(results)}.`
    : 'No new race result.'
  return rows.length ? `${arrived} Also moved: ${listed(rows)}.` : arrived
}

/** The rows of /changes' table of refreshes. */
export const refreshRows = (refreshes = REFRESHES) =>
  refreshes.map((r) => ({ built: r.built, moved: refreshMoved(r), f1db: r.f1db }))

/** What a feed reader lists a refresh as: the races it brought, where it brought one. */
const refreshTitle = ({ built, results }) =>
  `Data refreshed ${built}: ${results.length ? listed(results) : 'no new race result'}`

/**
 * A refresh as a feed entry. Its id is its build's, so it is the entry a
 * subscriber was shown when it was the current build, and not a second one.
 */
export const refreshEntry = (r) => ({
  version: r.version,
  built: r.built,
  published: r.built,
  title: refreshTitle(r),
  summary: `Refreshed from F1DB ${r.f1db}. ${refreshMoved(r)}`,
})

/**
 * The feed's build entries: the current build, the refreshes before it, and
 * every release.
 *
 * A pair is one published state and has one entry. The current build's wins,
 * because it is the one carrying the figures - it is a tagged release between
 * a tag and the next refresh, and a recorded refresh until something is
 * tagged - and it takes the release's day and the refresh's words. Then a
 * release's, which is kept for good where a refresh leaves with the window.
 */
export const feedEntries = (now, { refreshes = REFRESHES, releases = RELEASES } = {}) => {
  const id = entryId(now)
  const same = (entry) => entryId(entry) === id
  const release = releases.find(same)
  const refresh = refreshes.find(same)
  const movedBy = (refresh) => refresh && { moved: refreshMoved(refresh) }
  const kept = new Set([id, ...releases.map(entryId)])
  return [
    {
      ...now,
      published: release?.published ?? now.published,
      ...(refresh && { title: refreshTitle(refresh) }),
      ...movedBy(refresh),
    },
    ...refreshes.filter((r) => !kept.has(entryId(r))).map(refreshEntry),
    ...releases
      .filter((r) => !same(r))
      .map((r) => ({ ...r, ...movedBy(refreshes.find((e) => entryId(e) === entryId(r))) })),
  ]
}

/**
 * Builds and races as one feed, newest first. The sort is stable, so on a day
 * that has both the build keeps its place ahead of the race.
 */
export const feedTimeline = (builds, races) =>
  [...builds, ...races].sort((a, b) => (a.published < b.published ? 1 : a.published > b.published ? -1 : 0))

// ---------------------------------------------------------------- the words

export const CHANGES_TITLE = 'What changed'

export const CHANGES_DESCRIPTION =
  'What this database holds today, when it last moved, the refreshes that moved it and every released version — with an Atom feed and a calendar of the season’s sessions, so you do not have to keep checking.'

export const CHANGES_LEDE =
  'This database is rebuilt from its sources every morning, and published again when something has actually changed. This page is what it holds now and what moved before it.'

export const CURRENT_HEADING = 'The database as it stands'

export const CURRENT_NOTE =
  'Counted from the database this page was built from, not stored anywhere: every figure here is its own answer to the question.'

export const REFRESHES_HEADING = 'Refreshes that moved data'

export const REFRESHES_NOTE =
  'Up to the last thirty refreshes that brought something new from F1DB, each with the F1DB release it came '
  + 'from. “Also moved” counts the session and standings rows added, changed or removed for races that '
  + 'had a result already; a change anywhere else, such as to a driver’s career total, is not counted. A morning that found nothing new is not listed.'

export const HISTORY_HEADING = 'Released versions'

export const HISTORY_NOTE =
  'Each release carries the version stamped into the database’s own meta table. That places a '
  + 'released file in this list, but it does not identify one: the copy this site serves is '
  + 'rebuilt on every deploy and moves ahead of the tag it still names. The digest on the data '
  + 'page is what tells two files with the same version and build date apart.'

export const FEED_HEADING = 'Subscribe'

/**
 * The refresh's cadence, stated once. The schedule is refresh.yml's `cron` and
 * this sentence is the reader-facing half of it; a claim about how often the
 * data moves has to be the schedule's claim or it is just a hope.
 */
export const FEED_NOTE =
  'The harvest is refreshed daily at 06:00 UTC, and every three hours across a race weekend, and rebuilt only if F1DB has published something new, so an entry appears when the data has genuinely moved and not otherwise. Each race of the latest season has an entry of its own once its result is here, with the winner, pole and fastest lap.'

export const FEED_LINK_TEXT = 'Atom feed'

export const FEED_TITLE = 'Lap Ledger — what changed'

/*
 * The feed is a syndication surface, so it carries its own licence line: an
 * entry can be read in a reader that never fetched the page the footer is on,
 * which makes the pointer part of the attribution rather than a convenience.
 * Every clause is a claim the site already makes - the footer's source list
 * and the home page's JSON-LD `license` - and not a new one. The sources URL
 * is passed in rather than written here, so it is the origin this build is
 * for and cannot become a second, staler copy of the address.
 */
export const feedRights = (sourcesUrl) =>
  'Summaries CC BY-SA 4.0. Race data from F1DB (CC BY 4.0), prose and registers from ' +
  'Wikipedia (CC BY-SA 4.0), circuit geometry © OpenStreetMap contributors (ODbL 1.0); ' +
  `full attribution at ${sourcesUrl}. Unaffiliated with Formula One, the FIA or any team.`

export const FEED_SUBTITLE =
  'What the Lap Ledger Formula One database holds, when it last moved, what each of the last thirty refreshes moved, and every release. And the result of each race of the latest season, once it is here.'

/** The columns of the table of refreshes, shared by the app and the prerenderer. */
export const REFRESH_COLUMNS = [
  { key: 'built', rowHeader: true, label: 'Built', date: 'short' },
  { key: 'moved', label: 'What moved', align: 'prose' },
  { key: 'f1db', label: 'F1DB release' },
]

/** The columns of the release table, shared by the app and the prerenderer. */
export const RELEASE_COLUMNS = [
  { key: 'version', rowHeader: true, label: 'Version' },
  { key: 'published', label: 'Published', date: 'short' },
  { key: 'title', label: 'What changed', align: 'prose' },
]
