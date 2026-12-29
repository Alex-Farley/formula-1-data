import { useEffect, useState } from 'react'
import { onProgress, openDatabase, retryOpen } from '../data/client.js'
import { onPending } from '../data/pending.js'
import { bytes as formatBytes } from '../lib/format.js'
import { RAW_DATABASE_URL } from '../lib/site.js'

/**
 * The wait, made legible.
 *
 * Twenty megabytes of database has to arrive before the first question can be
 * asked, and pretending otherwise with a spinner is how a reader decides the
 * site is broken. This says which of four things is happening, how far through
 * it is, in a reader's words rather than the engine's: SQLite is named on
 * /data, not here (AF-199).
 *
 * And only once the wait is long enough to notice. On a second visit the
 * bytes come out of IndexedDB and the database is usually open before the
 * strip could be read, so it used to flash at the foot of the screen, and a
 * reader who caught it asked whether it belonged in the production build at
 * all. So nothing is drawn for the first NOTICE_AFTER milliseconds; a
 * failure, or a page the reader has asked for while waiting, is drawn at
 * once, because then there is something they need to be told.
 *
 * Two shapes. On a prerendered route the static page is already on screen
 * and this stands in front of it as a strip pinned to the foot of the
 * viewport; the full panel used to render BELOW the static page, at
 * y = 1,391 on the homepage and y = 33,857 on /drivers, where four critics
 * measured it and no reader ever saw it. Where there is no static page, the
 * panel is the page.
 */
const WORDS = {
  idle: 'Starting up',
  checking: 'Finding the latest database',
  downloading: 'Downloading the database',
  decompressing: 'Unpacking the database',
  starting: 'Opening the database',
  ready: 'Ready',
  failed: 'The database could not be opened',
}

/**
 * How long a wait goes undrawn (AF-199): the maintainer's "about 400 ms",
 * meant to be long enough for a cached visit to open inside it, and short
 * enough that a first visit is told what is happening well before it could
 * wonder whether anything is.
 */
const NOTICE_AFTER = 400

/** Whether the prerendered page is in the document — decided once, at mount. */
const standingIn = () => typeof document !== 'undefined' && Boolean(document.getElementById('prerendered'))

/**
 * The console is the one route whose static page is not facts.
 *
 * Every other prerendered page is the answer the reader came for, written
 * from the last published build, so a failed open leaves them holding it.
 * /data/sql has nothing to hold: the page IS the app. Told that the figures
 * on this page are from the last published build, a reader on the console is
 * being reassured about figures that are not there — and the only prose
 * beside the strip is the page's own line about needing JavaScript, in a tab
 * where JavaScript is plainly running (CD-40). So the strip says what
 * actually follows from the database not opening.
 *
 * Read at render rather than at mount, because the route can change while the
 * database is still arriving.
 */
const CONSOLE = `${import.meta.env.BASE_URL.replace(/\/$/, '')}/data/sql`
const onConsole = () =>
  typeof location !== 'undefined' && location.pathname.replace(/\/$/, '') === CONSOLE

export default function Boot({ children }) {
  const [state, setState] = useState({ phase: 'idle' })
  const [pending, setPending] = useState(null)
  const [standing] = useState(standingIn)
  const [noticed, setNoticed] = useState(false)

  useEffect(() => {
    const stop = onProgress(setState)
    openDatabase().catch(() => {})
    return stop
  }, [])
  useEffect(() => onPending(setPending), [])
  useEffect(() => {
    const timer = setTimeout(() => setNoticed(true), NOTICE_AFTER)
    return () => clearTimeout(timer)
  }, [])

  if (state.phase === 'ready') return children

  const failed = state.phase === 'failed'
  // Rendered but not drawn: transparent rather than absent, so the live
  // region below is in the tree from the first render. It is empty while
  // quiet, so a screen reader is not told of a wait nobody can see, and the
  // phase it is given when the strip is drawn is a change, which is read out.
  const quiet = !noticed && !failed && !pending ? ' quiet' : ''
  const determinate = state.phase === 'downloading' && state.total > 0
  const share = determinate ? Math.min(1, state.loaded / state.total) : 0
  const progress = determinate
    ? `${formatBytes(state.loaded)} of ${formatBytes(state.total)}`
    : state.phase === 'downloading' && state.loaded
      ? formatBytes(state.loaded)
      : ''
  const phrase = failed ? WORDS.failed : WORDS[state.phase] ?? WORDS.idle
  const stranded = failed
    ? onConsole()
      ? '. The console runs on that file, so there is nothing here to query until it opens.'
      : '. The figures on this page are from the last published build.'
    : ''
  const retry = () => retryOpen().catch(() => {})

  // Named by the phase sentence, bounded, and read out as bytes rather than a
  // bare percentage: a progressbar whose value is "30" and whose name is
  // nothing is a number with no referent.
  const bar = (
    <div
      className={`bar${determinate ? '' : ' indeterminate'}`}
      role="progressbar"
      aria-labelledby="boot-phase"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={determinate ? Math.round(share * 100) : undefined}
      aria-valuetext={progress || phrase}
    >
      <i style={determinate ? { width: `${share * 100}%` } : undefined} />
    </div>
  )

  // A browser with no DecompressionStream cannot open the site since D-47,
  // and every deployed page is prerendered, so this strip is where that
  // reader finds out: the reason and the file, and no retry that cannot work.
  const cannotUnpack = failed && typeof DecompressionStream !== 'function'

  if (standing) {
    return (
      <div className={`boot-strip${quiet}`}>
        <div className="boot-strip-inner">
          {/* One live region, present from the first render, so the first
              phase is not missed; the byte count is deliberately outside it. */}
          <p id="boot-phase" className="boot-phase" role="status">
            {quiet ? '' : phrase}
            {pending && !failed ? ` — opening ${pending} when it is ready` : ''}
            {stranded}
            {cannotUnpack && (
              <>
                {' '}
                This browser is older than the feature the site needs to unpack its data; updating it
                will open the site. The database is{' '}
                <a href={RAW_DATABASE_URL}>
                  <code>f1.db</code> in the repository
                </a>
                .
              </>
            )}
          </p>
          {cannotUnpack ? null : failed ? (
            <button type="button" className="button" onClick={retry}>
              Try again
            </button>
          ) : (
            <span className="boot-bytes">{progress}</span>
          )}
          {failed ? null : bar}
        </div>
      </div>
    )
  }

  if (failed) {
    return (
      <div className="boot">
        <div className="boot-inner">
          <h1 id="boot-phase">{WORDS.failed}</h1>
          {/* The reader first, the checkout second (CD-17). This panel used to
              answer "the database could not be opened" with a raw exception
              and a paragraph about `npm run build` and `file://` - an answer
              written for somebody holding the repository, shown to everybody
              who is not. Both are still here; which of them is the page and
              which is behind a disclosure has swapped, the way Quality.jsx
              already puts a reader's sentence over a maintainer's note. */}
          {/* A browser with no DecompressionStream cannot open the site since
              D-47: the host will not serve the raw file it used to fall back
              on. That reader is told so, and where the file is, rather than
              offered a retry that cannot work and a sentence saying the
              problem is not at their end when it is. */}
          {cannotUnpack ? (
            <p className="error" role="alert">
              This browser cannot unpack the site’s data file: it is older than the feature the
              site needs, which every browser has had since early 2023. Updating it will open the
              site. The database itself is{' '}
              <a href={RAW_DATABASE_URL}>
                <code>f1.db</code> in the repository
              </a>
              , and opens in any SQLite client.
            </p>
          ) : (
            <>
              <p className="error" role="alert">
                The site’s data file did not load. Try again below — and if it keeps happening, it
                may be unavailable for the moment rather than anything being wrong at your end.
              </p>
              <p>
                <button type="button" className="button" onClick={retry}>
                  Try again
                </button>
              </p>
            </>
          )}
          <details className="gap-note">
            <summary>Running this from a checkout?</summary>
            <pre>{state.error}</pre>
            <p>
              The site serves <code>f1.db.gz</code>, <code>sql-wasm.wasm</code> and{' '}
              <code>db-manifest.json</code> from the same directory as the page.{' '}
              <code>npm run build</code> stages all three; opening <code>dist/index.html</code>{' '}
              straight off the filesystem will not work, because a <code>file://</code> page may
              not start a worker.
            </p>
          </details>
        </div>
      </div>
    )
  }

  return (
    <div className={`boot${quiet}`}>
      <div className="boot-inner">
        <h1 id="boot-phase">{phrase}</h1>
        <p className="sr-only" role="status">
          {quiet ? '' : phrase}
        </p>
        <p>
          Every season since 1950 is arriving as one database file. It downloads once, then it stays
          in your browser, and later visits open straight away.
        </p>
        {bar}
        <div className="boot-detail">
          <span>{progress || ' '}</span>
          <span>{determinate ? `${Math.round(share * 100)}%` : ' '}</span>
        </div>
      </div>
    </div>
  )
}
