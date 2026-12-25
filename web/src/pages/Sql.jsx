import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { NAMES, NOT_HELD_ANCHOR, SELF_DESCRIBING, TIMING_EMPTY_TABLES, timingEmpty, TWO_FILES } from '../lib/site.js'
import { complaint, emptyTimingTableRead } from '../lib/sql.js'
import { Note, Onward, Page, Section } from '../components/Page.jsx'
import { ErrorBox, Loading } from '../components/States.jsx'
import DataTable from '../components/DataTable.jsx'
import SubNav from '../components/SubNav.jsx'
import { query, queryReadOnly } from '../data/client.js'
import { number } from '../lib/format.js'
import { UNFOLDED } from '../lib/table.js'
import { useUrlState } from '../lib/urlstate.js'
import { EXAMPLES, QUESTIONS, TOPICS } from '../lib/questions.js'

import { ONWARD, TRAIL } from '../lib/wayfinding.js'

/** /data's paragraph on the four empty tables, not the top of the page (CD-42). */
const WHY = { pathname: '/data', hash: `#${NOT_HELD_ANCHOR}` }
// `m.sql` alongside the column names, because the column names are the half
// of the schema that cannot warn anybody. The comments in the DDL are where
// this database says what a column means — that `standings.basis` tells the
// end-of-season classification from the running total after the same round,
// that a NULL `position` is an exclusion rather than a gap. The page already tells
// the reader to run `SELECT sql FROM sqlite_master` for the commented schema
// (SELF_DESCRIBING, in the paragraph below the note); the panel beside it
// printed only `pragma_table_info`, so the warning was one query away from
// the reader who most needed it.
//
// `data_dictionary` has the half SQLite drops: what one row of the table is,
// and the comments schema.sql has above its CREATE, and above its indexes,
// which the stored DDL is without (DA-21).
const SCHEMA = `
  SELECT m.type, m.name, m.sql, d.grain, d.grain_key, d.description,
         (SELECT group_concat(p.name, ', ') FROM pragma_table_info(m.name) p) AS columns
    FROM sqlite_master m
    LEFT JOIN data_dictionary d ON d.tbl = m.name AND d.position = 0
   WHERE m.type IN ('table', 'view') AND m.name NOT LIKE 'sqlite_%'
   ORDER BY m.type DESC, m.name
`

const START = EXAMPLES[0][1]

/** The DDL under the description data_dictionary holds, written as SQL comments. */
const commented = ({ description, sql }) =>
  description ? `${description.replace(/^/gm, '-- ').replace(/ $/gm, '')}\n${sql}` : sql

/**
 * One table or view in the schema panel: what a row of it is, its columns,
 * then the DDL the database itself holds, under the comment data_dictionary
 * holds for it.
 *
 * The DDL is scrolled sideways rather than wrapped. These comments are written
 * against the column they annotate — `after_round`'s and `basis`'s are the ones
 * that explain why the obvious standings query answers with the season several
 * times over —
 * and wrapping a CREATE TABLE (65 lines, for `drivers`) into a 220-pixel column
 * folds every trailing comment back to the left margin, where it reads as if it
 * belonged to the next column instead.
 *
 * A scrolling region has to be reachable without a pointer, and only while
 * there is something to scroll to: a tab stop on a block that fits is noise.
 * That is DataTable's rule for `.table-scroll`, and the same measurement, with
 * the tab stop on the scrolling div rather than on the <pre>. A closed
 * <details> lays nothing out, so the width is not knowable until it opens —
 * which is a resize, and what the observer is watching for.
 */
function SchemaEntry({ entry }) {
  const box = useRef(null)
  const [clipped, setClipped] = useState(false)
  const empty = TIMING_EMPTY_TABLES.includes(entry.name)

  useEffect(() => {
    const el = box.current
    if (!el) return undefined
    const check = () => setClipped(el.scrollWidth > el.clientWidth)
    check()
    const watch = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(check)
    watch?.observe(el)
    return () => watch?.disconnect()
  }, [])

  return (
    <details>
      <summary>
        <code>{entry.name}</code>
        {empty && <span className="pill">empty by design</span>}
        <span className="rows">{entry.type}</span>
      </summary>
      {entry.grain && (
        <p className="grain">
          {entry.grain.charAt(0).toUpperCase() + entry.grain.slice(1)}. Key:{' '}
          <code>{entry.grain_key}</code>.
        </p>
      )}
      <p className="cols">{entry.columns}</p>
      {entry.sql && (
        <div className="ddl" ref={box} tabIndex={clipped ? 0 : undefined}>
          <pre>{commented(entry)}</pre>
        </div>
      )}
      {empty && (
        <p className="small faint ddl-empty">
          {timingEmpty(entry.name)} <Link to={WHY}>Why this is so</Link>.
        </p>
      )}
    </details>
  )
}

export default function Sql() {
  // The query lives in the URL as well as in state: `?q=` is the permalink,
  // written on every run, read on arrival. A site that asks to be cited
  // had no way to cite a query. It is written through useUrlState, which
  // keeps the address's #fragment and any parameter that is not the query's
  // (CR-80); the bare address is the default, so START is not written.
  const [{ q: arrived }, setUrl] = useUrlState({ q: '' })
  const [text, setText] = useState(arrived || START)
  const [state, setState] = useState({ status: 'idle' })
  // One step back. An example replaced whatever the reader had typed, with
  // no undo; the last thing replaced is kept and offered back.
  const [replaced, setReplaced] = useState(null)
  // The statement last run, so that the address changing to what was just
  // run does not run it again, and a new address does.
  const ran = useRef(null)
  const [schema, setSchema] = useState([])
  const running = useRef(null)

  useEffect(() => {
    query(SCHEMA).then(({ rows }) => setSchema(rows), () => setSchema([]))
  }, [])

  const run = async (statement = text) => {
    // One statement at a time. The Run button is disabled while one runs, but
    // Ctrl+Enter and the example buttons were not, and a second statement
    // behind a stuck one left Cancel aborting the wrong request.
    if (running.current) return
    const refusal = complaint(statement)
    if (refusal) {
      setState({ status: 'error', error: new Error(refusal) })
      return
    }
    setState({ status: 'running' })
    ran.current = statement
    setUrl({ q: statement === START ? '' : statement })
    const started = performance.now()
    const controller = new AbortController()
    running.current = controller
    try {
      const data = await queryReadOnly(statement, [], { signal: controller.signal })
      // The statement travels with its result: an empty result is read
      // differently depending on what was asked for, and the ref holding the
      // last statement is not what re-renders the table.
      setState({ status: 'done', data, statement, elapsed: performance.now() - started })
    } catch (error) {
      if (error?.name === 'AbortError') {
        setState({ status: 'cancelled', elapsed: performance.now() - started })
      } else {
        setState({ status: 'error', error })
      }
    } finally {
      if (running.current === controller) running.current = null
    }
  }

  // The one way out of a statement that will not finish. Before this, a
  // three-way self-join held the single worker every page shares for the
  // rest of the session; navigating away showed skeletons that never filled.
  const cancel = () => running.current?.abort()

  // Leaving the page stops the statement. Before this, a runaway typed here
  // and abandoned held the worker every register shares, and the next page
  // showed skeletons that never filled.
  useEffect(() => () => running.current?.abort(), [])

  // On arrival, and again whenever the address brings a different query
  // while the page stays mounted (a link to a query from within the site, or
  // a question picked in the search palette). The editor always takes the
  // statement that runs: it used to be set only when the address held one,
  // so a move to the bare address ran START beneath whatever the editor last
  // showed. And what the reader had typed and not run is kept to put back,
  // as an example button keeps it.
  // biome-ignore lint/correctness/useExhaustiveDependencies: only a new address runs - the text read here is what the reader has typed, and a keystroke must not run it
  useEffect(() => {
    const statement = arrived || START
    if (statement === ran.current) return
    if (text.trim() && text !== statement && text !== START && text !== ran.current) setReplaced(text)
    setText(statement)
    run(statement)
  }, [arrived])

  const loadExample = (statement) => {
    if (text.trim() && text !== statement && text !== START) setReplaced(text)
    setText(statement)
    run(statement)
  }

  // Which of the four tables that are empty by licence this result came from
  // asking for, if any: what the empty result says depends on it.
  const emptied = state.status === 'done' ? emptyTimingTableRead(state.statement) : null

  const onKeyDown = (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
      event.preventDefault()
      run()
    }
  }

  return (
    <Page
      title={NAMES.sql().headline}
      documentName={NAMES.sql().title}
      trail={TRAIL.sql()}
      lede="Every page on this site is a query against one SQLite file. Here you write your own. Start from an example on the right, or open a table below for its columns and its commented schema — then run it with Cmd/Ctrl + Enter."
    >
      <SubNav />

      <Note>
        <strong>Nothing you type can break anything.</strong> The database is a copy in your own
        browser, every statement runs inside a transaction that is rolled back, and a reload
        restores it either way. Reads only. Nothing you type is sent as you write it either —
        though running a statement keeps it in the address, so a link you share or reload carries
        it.
      </Note>

      <p className="measure">
        The database is a plain SQLite file. If you would rather query it with your own tools,
        download <a href={`${import.meta.env.BASE_URL}f1.db.gz`}><code>f1.db.gz</code></a>, gunzip it
        and open it with any SQLite client. The circuit centrelines are not in it — <code>circuit_geometry</code>{' '}
        there is deliberately empty — and ship beside it as{' '}
        <a href={`${import.meta.env.BASE_URL}f1-geometry.db`}><code>f1-geometry.db</code></a>.{' '}
        {TWO_FILES} {SELF_DESCRIBING}
      </p>

      <div className="split uneven">
        <div>
          <textarea
            className="sql"
            value={text}
            rows={Math.max(6, text.split('\n').length + 1)}
            spellCheck="false"
            onChange={(event) => setText(event.target.value)}
            onKeyDown={onKeyDown}
            aria-label="SQL to run"
          />
          <div className="filters run-bar">
            <button type="button" className="button" onClick={() => run()} disabled={state.status === 'running'}>
              Run
            </button>
            {state.status === 'running' ? (
              <button type="button" className="button cancel" onClick={cancel}>
                Cancel
              </button>
            ) : (
              <span className="faint small">or Cmd/Ctrl + Enter</span>
            )}
            <span className="spacer" />
            {state.status === 'done' && (
              <span className="result-count" role="status">
                {number(state.data.rows.length)} rows in {state.elapsed.toFixed(0)} ms
              </span>
            )}
          </div>
          {(replaced || arrived) && (
            <p className="small faint run-notes">
              {arrived && (
                <span className="permalink">
                  {text === arrived
                    ? 'The address of this page is a link to this query.'
                    : 'The address links to the query last run, not to what you have typed; run it to update.'}
                </span>
              )}
              {replaced && (
                <button
                  type="button"
                  className="linklike"
                  onClick={() => {
                    setText(replaced)
                    setReplaced(null)
                  }}
                >
                  Restore what you had typed
                </button>
              )}
            </p>
          )}

          <Section>
            {state.status === 'running' && <Loading label="Running" />}
            {state.status === 'error' && <ErrorBox error={state.error} context="SQLite refused that" />}
            {state.status === 'cancelled' && (
              <p className="note" role="status">
                Cancelled after {(state.elapsed / 1000).toFixed(1)} s. The statement was stopped and
                the connection reopened; the rest of the site was not affected.
              </p>
            )}
            {state.status === 'done' && (
              <DataTable
                data={state.data}
                page={200}
                raw
                // The statement is the address (`?q=`); the rows are its, not
                // a table of the page's to fold or to remember a sort for.
                unfolded={UNFOLDED.console}
                remember={false}
                // The one table on the site the page's own heading would name
                // wrongly: "SQL console" is where the reader is, not what they
                // are looking at.
                caption="The result of your query"
                empty={
                  emptied ? (
                    <p className="state is-empty">
                      {timingEmpty(emptied)} <Link to={WHY}>Why this is so</Link>.
                    </p>
                  ) : (
                    'The statement ran and matched nothing.'
                  )
                }
                footer={
                  state.data.rows.length > 200
                    ? 'Showing the first two hundred rows.'
                    : undefined
                }
              />
            )}
          </Section>
        </div>

        <div>
          {/* The question library, one topic to a fold: forty buttons in one
              column pushed the schema two screens down. The first fold is
              open, and holds the statement the console opens on. */}
          <Section title="Try one of these" count={`${EXAMPLES.length}`}>
            {TOPICS.map((topic, i) => {
              const asked = QUESTIONS.filter((entry) => entry.sql && entry.topic === topic)
              return (
                <details key={topic} className="examples" open={i === 0}>
                  <summary>
                    <b>{topic}</b> <span className="rows">{asked.length}</span>
                  </summary>
                  {asked.map((entry) => (
                    <button
                      key={entry.q}
                      type="button"
                      className="example"
                      onClick={() => loadExample(entry.sql)}
                    >
                      <b>{entry.q}</b>
                      <span className="faint">{entry.sql.split('\n')[0].slice(0, 46)}…</span>
                    </button>
                  ))}
                </details>
              )
            })}
          </Section>

          <Section title="Schema" count={`${schema.length}`}>
            <div className="panel schema-list">
              {schema.map((entry) => (
                <SchemaEntry key={entry.name} entry={entry} />
              ))}
            </div>
          </Section>
        </div>
      </div>

      <Onward {...ONWARD.sql()} />
    </Page>
  )
}
