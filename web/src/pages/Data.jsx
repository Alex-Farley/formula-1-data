import { Fragment } from 'react'
import { Link } from 'react-router-dom'
import { Confidence, Fields, Note, Onward, Page, Section, Stats } from '../components/Page.jsx'
import { Result } from '../components/States.jsx'
import SubNav from '../components/SubNav.jsx'
import { currentProgress } from '../data/client.js'
import { row, rows, useQueries } from '../data/useQuery.js'
import { number } from '../lib/format.js'
import { LIVERY_ARTICLE, LIVERY_LICENCE } from '../lib/liveries.js'
import {
  COUNTED_TOTALS,
  CROSS_CHECKED,
  DIGEST_NOTE,
  DOCUMENTS,
  DOCUMENTS_NOTE,
  FACTS_DECLARATION,
  FACTS_DECLARATION_NOTE,
  FACTS_DECLARATION_URL,
  FACTS_FILE,
  GUNZIP_NOTE,
  IN_THIS_TAB,
  IN_THIS_TAB_ANCHOR,
  IN_THIS_TAB_HEADING,
  API_ENDPOINTS,
  API_HEADING,
  API_NOTE,
  NAMES,
  NOT_HELD,
  NOT_HELD_ANCHOR,
  RAW_DATABASE_URL,
  REPOSITORY,
  REPRODUCIBLE,
  SELF_DESCRIBING,
  TWO_FILES,
} from '../lib/site.js'

import { ONWARD, TRAIL } from '../lib/wayfinding.js'
import {
  ID_HEADING,
  ID_INTRO,
  ID_QUERY,
  ID_README,
  SHAPE,
  codeSpans,
  fileStrip,
  idPolicy,
  trustStrip,
} from '../queries/data.js'
/**
 * The database's front door.
 *
 * Every other page here is about the sport. This one is about the file: what
 * it is, which files there are and why there are two, what else it is exported
 * as, how far to trust it, and under what terms it may be taken. It is also
 * the one crawlable surface that can carry the claim, because robots.txt
 * keeps crawlers off the files themselves — a 20 MB download helps nobody's
 * index.
 *
 * The version and build date are read from the database's own `meta` table,
 * as the footer's are, so this page can never describe a version other than
 * the one it is running on. The sizes and digests come from db-manifest.json,
 * which the loader fetched before it opened the file, for the same reason.
 */
const SPEC = {
  meta: ['SELECT key, value FROM meta'],
  shape: [SHAPE],
  classes: ['SELECT redistributable, COUNT(*) AS n FROM source_registry GROUP BY redistributable'],
  ladder: ['SELECT confidence FROM provenance ORDER BY rank'],
}

/** A sentence from `meta`, its backticked pieces set as code. */
const Coded = ({ text }) =>
  // biome-ignore lint/suspicious/noArrayIndexKey: the pieces of one sentence in reading order, never reordered, and a piece may repeat
  codeSpans(text).map(({ text: part, code }, i) => (code ? <code key={i}>{part}</code> : part))

/**
 * Names as code, joined as the file joins them. Null is not established and
 * Fields draws the em dash; an empty list is a list of none.
 */
const codeList = (names, joiner) =>
  names === null
    ? null
    : names.length === 0
      ? 'None'
      : names.map((name, i) => (
          <Fragment key={name}>
            {i > 0 ? joiner : ''}
            <code>{name}</code>
          </Fragment>
        ))

const mb = (bytes) => (bytes ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : null)
const kb = (bytes) => (bytes ? `${(bytes / 1024).toFixed(0)} KB` : null)

/**
 * What each licence class means for a reader, in the order the build ranks
 * them. `SOURCE_LICENCE` in data/current.py classifies every source into one
 * of these three and the build refuses one it has not classified; verify.py
 * fails on any row citing a `no` source. There is no fourth class and no
 * default, which is why the three are written out rather than read.
 */
const CLASSES = [
  ['yes', 'Redistributable', 'Its rows may be passed on under the licence shown beside them.'],
  ['facts-only', 'Facts only', 'The facts are used; nothing is copied. FIA regulations are read for the limits they set, not reproduced.'],
  ['no', 'Not redistributable', 'On the register so the position is on record. No row may cite one, and the build refuses a database in which one does.'],
]

export default function Data() {
  const state = useQueries(SPEC)

  return (
    <Page
      title={NAMES.data().headline}
      documentName={NAMES.data().title}
      trail={TRAIL.data()}
      lede="The whole site is one SQLite file, and you can have it. What it is, the files it comes as, how far to trust it, and what you may do with it."
    >
      <SubNav />
      <Result state={state}>{(data) => <Body data={data} />}</Result>
    </Page>
  )
}

function Body({ data }) {
  const meta = Object.fromEntries(rows(data, 'meta').map((r) => [r.key, r.value]))
  const shape = row(data, 'shape') ?? {}
  const classes = Object.fromEntries(rows(data, 'classes').map((r) => [r.redistributable, r.n]))
  const ladder = rows(data, 'ladder').map((r) => r.confidence)
  const policy = idPolicy(meta)
  const manifest = currentProgress().manifest
  const base = import.meta.env.BASE_URL

  return (
    <>
      <Section>
        {/* queries/data.js's strips, which the static page draws too (VD-49). */}
        <Stats items={fileStrip(meta, shape)} />
        <p className="measure">{CROSS_CHECKED}</p>
        <p className="measure">
          The races, classifications, qualifying, standings and pit stops are F1DB&rsquo;s race
          record, normalised and cross-checked; the eras, regulations, glossary and registers are
          harvested from Wikipedia; the confidence tiers, the recorded disagreements and the gap
          register originate here. What is held, and what is not, is written into the file itself
          as <code>meta.coverage_note</code>.
        </p>
      </Section>

      <Section
        title="The files"
        note="Two databases distributed together, and a columnar copy of the first for anyone who would rather not open SQLite."
      >
        <div className="board">
          <a href={`${base}f1.db.gz`}>
            <b>
              f1.db.gz
              <span className="n">{mb(manifest?.gzipBytes) ?? 'SQLite'}</span>
            </b>
            <p>
              The database, gzipped. {GUNZIP_NOTE} <code>gunzip f1.db.gz</code>, then open it with any
              SQLite client. <code>circuit_geometry</code> in it is deliberately empty.
            </p>
          </a>
          <a href={RAW_DATABASE_URL}>
            <b>
              f1.db
              <span className="n">{mb(manifest?.bytes) ?? 'SQLite'}</span>
            </b>
            <p>
              The same file uncompressed, too large for this host to serve: the repository’s current
              copy, which the next deploy is built from.
            </p>
          </a>
          <a href={`${base}f1-geometry.db`}>
            <b>
              f1-geometry.db
              <span className="n">{kb(manifest?.geometry?.bytes) ?? 'ODbL'}</span>
            </b>
            <p>
              The circuit centrelines, © OpenStreetMap contributors under ODbL 1.0, in a file of
              their own. Take it beside <code>f1.db</code>.
            </p>
          </a>
          <a href={`${base}f1-parquet.zip`}>
            <b>
              f1-parquet.zip
              <span className="n">Parquet</span>
            </b>
            <p>
              Every table as Parquet, one file each. Columnar and compressed: pandas, polars and
              DuckDB read it directly. Rebuilt from this database on every deploy.
            </p>
          </a>
        </div>
        <p className="measure">
          {TWO_FILES}
        </p>
        <p className="measure">{SELF_DESCRIBING}</p>
        <p className="measure faint">
          Two JSON exports — <code>f1_database.json.gz</code>, every table, and{' '}
          <code>f1_compat.json</code>, the original v1 key layout — are written by the same build
          and travel with each release rather than being served from here. The Parquet bundle
          carries the two tables the JSON export leaves out for size.
        </p>
        {manifest?.digest && (
          <Fields
            items={[
              { label: 'f1.db digest', value: <code>{manifest.digest}</code> },
              manifest.geometry?.digest && {
                label: 'f1-geometry.db digest',
                value: <code>{manifest.geometry.digest}</code>,
              },
            ]}
          />
        )}
        {manifest?.digest && (
          <p className="source-note">
            {DIGEST_NOTE.split('SHA256SUMS')[0]}
            <a href={`${base}SHA256SUMS`}>
              <code>SHA256SUMS</code>
            </a>
            {DIGEST_NOTE.split('SHA256SUMS')[1]}
          </p>
        )}
      </Section>

      <Section title={API_HEADING} note={API_NOTE}>
        <div className="board">
          {API_ENDPOINTS.map(([path, what]) => (
            <a key={path} href={`${base}${path}`}>
              <b>
                <code>/{path}</code>
              </b>
              <p>{what}</p>
            </a>
          ))}
        </div>
      </Section>

      <Section
        title="What explains it"
        note="The schema, the attribution, the terms and the checks, served from here beside the files they describe."
      >
        <div className="board">
          {DOCUMENTS.map(([file, what]) => (
            <a key={file} href={`${base}${file}`}>
              <b>
                {file}
                <span className="n">{file.endsWith('.sql') ? 'SQL' : 'Text'}</span>
              </b>
              <p>{what}</p>
            </a>
          ))}
        </div>
        <p className="measure">{DOCUMENTS_NOTE}</p>
        {/* AF-02: the build reproduces, and the page now says so. */}
        <p className="measure">
          {REPRODUCIBLE[0]}
          <a href={REPOSITORY}>{REPRODUCIBLE[1]}</a>
          <Coded text={REPRODUCIBLE[2]} />
        </p>
      </Section>

      {/* DA-25: the identifier policy DA-04 put in meta, where somebody who
          downloaded the file rather than cloning the repository looks. */}
      <Section title={ID_HEADING} note={ID_INTRO}>
        {policy.note && (
          <p className="measure">
            <Coded text={policy.note} />
          </p>
        )}
        <Fields
          items={[
            { label: 'Stable ids', value: codeList(policy.stable, ', ') },
            { label: 'Natural keys', value: codeList(policy.keys, '; ') },
          ]}
        />
        <p className="measure">
          All three are rows of <code>meta</code>: <code>{ID_QUERY}</code> reads them. The README
          sets the policy out table by table, under <a href={ID_README}>Identifiers</a>.
        </p>
      </Section>

      <Section
        title="How far to trust it"
        note="Every row carries one of five confidence tiers; every disagreement between sources is kept rather than quietly resolved; everything known to be missing is listed."
      >
        <Stats items={trustStrip(shape)} />
        <p className="measure">
          The ladder, from the top:{' '}
          {ladder.map((tier, i) => (
            <span key={tier}>
              {i > 0 ? ' ' : ''}
              <Confidence value={tier} />
            </span>
          ))}
          . Only an official source — the FIA or formula1.com — carries a row to the top. Where a
          career total derived from the race records differs from a published one, both are
          shown. <Link to="/data/quality">The full account</Link>: the ladder defined, every gap,
          every disagreement, and the reconciliation that runs on each build.
        </p>
        {/* Every page's footer said this until IA-31 (#981); it keeps a
            shorter em dash line, and the whole rule is here. */}
        <p className="measure">{COUNTED_TOTALS}</p>
      </Section>

      <Section
        title="What you may do with it"
        note="A licence decided what is in this database, and what is not."
      >
        <Fields
          // A class no source falls into is a count of zero, not an unestablished
          // figure: GROUP BY simply has no row for it.
          items={CLASSES.map(([key, label, meaning]) => ({
            label,
            value: (
              <>
                <b>{number(classes[key] ?? 0)}</b> {classes[key] === 1 ? 'source' : 'sources'} — {meaning}
              </>
            ),
          }))}
        />
        <Note id={NOT_HELD_ANCHOR}>
          <strong>What is not here.</strong> {NOT_HELD}{' '}
          {shape.timing_rows === 0
            ? 'This copy has all four empty, as the build requires.'
            : `This copy holds ${number(shape.timing_rows)} rows in those tables, loaded locally, and is not the file to publish.`}
        </Note>
        <p className="measure">
          Race data from F1DB is CC BY 4.0; prose and registers from Wikipedia are CC BY-SA 4.0
          and carry share-alike; the centrelines are ODbL and the obligation follows{' '}
          <code>f1-geometry.db</code> alone. Most of what this project wrote itself — its reading of
          every disagreement, its account of every gap and the prose of eleven of its twelve reference
          tables — is CC BY 4.0 and carries no share-alike;{' '}
          <code>meta.project_prose_columns</code> names those columns inside the database.{' '}
          <Link to="/data/sources">Every source</Link>, what it is trusted for, and what each
          licence cost or bought.
        </p>
        <p className="measure">
          {FACTS_FILE}{' '}
          <a href={FACTS_DECLARATION_URL}>
            <code>{FACTS_DECLARATION}</code>
          </a>{' '}
          {FACTS_DECLARATION_NOTE}
        </p>
        {/* AF-19, decided on #301: the palette adapts the article's colour
            tables, so share-alike reaches it although it is not in f1.db. */}
        <p className="measure">
          The team livery palette this site draws from 2010 is{' '}
          <a href={LIVERY_LICENCE.href}>{LIVERY_LICENCE.text}</a> as well, and carries share-alike:
          most of its entries adapt the colour tables of Wikipedia&rsquo;s{' '}
          <a href={LIVERY_ARTICLE.href}>{LIVERY_ARTICLE.text}</a> article. It is in the site&rsquo;s
          code, <code>web/src/lib/liveries.js</code>, not in <code>f1.db</code>, and the code around
          it is MIT.
        </p>
      </Section>

      <Section title="Ask it something">
        <div className="board">
          <Link to="/data/sql">
            <b>
              SQL console
              <span className="n">
                {number(shape.tables)} tables · {number(shape.views)} views
              </span>
            </b>
            <p>
              Any read against the whole database, in this tab &mdash; and a query&rsquo;s
              address is a link to it.
            </p>
          </Link>
        </div>
        <p className="measure">
          Where a view exists, start from it. <code>standings</code> keeps a row after every
          round and more than one source&rsquo;s reading of each, so the obvious query over it
          answers with the season several times over. <code>v_standings_final</code> folds both
          away: each season&rsquo;s table as it finished, or as it stands, one source&rsquo;s reading of
          each entrant. What it does
          not fold is the constructors&rsquo; championship&rsquo;s own grain — Cooper-Climax and
          Cooper-Maserati are two 1960 entries and not one — so count that side on{' '}
          <code>constructor_id</code> and <code>engine_id</code> together. The console&rsquo;s schema
          panel prints the commented schema of every table and view, which is where each column
          says what it means.
        </p>
      </Section>

      {/* The account every page's footer carried until IA-31 (#981), and links
          to now: the footer keeps one line of it. The anchor is what that
          link names, so it is site.js's, not written here. */}
      <Section id={IN_THIS_TAB_ANCHOR} title={IN_THIS_TAB_HEADING}>
        <p className="measure">{IN_THIS_TAB}</p>
      </Section>

      <Onward {...ONWARD.data()} />
    </>
  )
}
