import { Link } from 'react-router-dom'
import { Note, Onward, Page, Section } from '../components/Page.jsx'
import { Result } from '../components/States.jsx'
import DataTable from '../components/DataTable.jsx'
import CalendarNote from '../components/CalendarNote.jsx'
import { UNFOLDED } from '../lib/table.js'
import { DateText, Dated } from '../components/Dates.jsx'
import { rows, useQueries } from '../data/useQuery.js'
import { CHECKED_LABEL, CHECKED_NOTE, LAST_CHECKED, lateNotice, lateRaces, readerDay } from '../lib/refresh.js'
import {
  CHANGES_LEDE,
  CHANGES_TITLE,
  CURRENT_HEADING,
  CURRENT_NOTE,
  FEED_FILE,
  FEED_HEADING,
  FEED_LINK_TEXT,
  FEED_NOTE,
  HISTORY_HEADING,
  HISTORY_NOTE,
  REFRESHES_HEADING,
  REFRESHES_NOTE,
  REFRESH_COLUMNS,
  RELEASES,
  RELEASE_COLUMNS,
  refreshRows,
} from '../lib/changes.js'
import { LATEST, SHAPE, UNRESULTED } from '../queries/changes.js'

import { ONWARD, TRAIL } from '../lib/wayfinding.js'
/*
 * What changed (SD-20).
 *
 * The app's half of the page scripts/prerender.js writes. Both read the same
 * figures out of queries/changes.js and the same words and the same record of
 * refreshes and releases out of lib/changes.js, so the page a crawler is served and the page a
 * reader ends up looking at cannot say different things.
 *
 * The feed itself is a build artefact — prerender writes dist/feed.xml — so
 * this page links to it rather than rendering it. The link is a plain <a> and
 * not a <Link>: it is a file beside the app, not a route the router knows.
 */
const SPEC = {
  shape: [SHAPE],
  latest: [LATEST],
  unresulted: [UNRESULTED],
  meta: ['SELECT key, value FROM meta'],
}

/** A figure, or the em dash that means nobody established it — never a zero. */
const n = (value) => (value === null || value === undefined ? '—' : value.toLocaleString())

function Current({ data }) {
  const shape = rows(data, 'shape')[0] ?? null
  const latest = rows(data, 'latest')[0] ?? null
  // The version and the build date come from the database's own meta table, as
  // the footer's and the data page's do, so this page can never describe a
  // build other than the one it is running on.
  const meta = Object.fromEntries(rows(data, 'meta').map((r) => [r.key, r.value]))
  // SD-37: read at the reader's own date, which the static page cannot know;
  // lib/refresh.js says why that is the point.
  const late = lateNotice(lateRaces(rows(data, 'unresulted'), readerDay()))

  return (
    <>
      {late && (
        <Note>
          <strong>{late.head}</strong> <Dated>{late.body}</Dated>
        </Note>
      )}
      {/* `fields`, the class prerender.js's fields() writes and app.css draws
          (CR-42): this was `facts`, styled nowhere, so the list changed shape
          when the database opened. */}
      <dl className="fields">
        <dt>Version</dt>
        <dd>{meta.version ? `v${meta.version}` : '—'}</dd>
        <dt>Built</dt>
        <dd>
          <DateText iso={meta.built} />
        </dd>
        {/* Not from meta: the check date is a fact about the pipeline, not
            about the data, and it is the one that moves on a morning when
            nothing else did. lib/refresh.js says why it lives there. */}
        <dt>{CHECKED_LABEL}</dt>
        <dd>
          <DateText iso={LAST_CHECKED} />
        </dd>
        <dt>Races</dt>
        <dd>{shape ? `${n(shape.races_run)} run, of ${n(shape.races)} on the calendar` : '—'}</dd>
        <dt>Most recent</dt>
        <dd>
          {latest ? (
            <>
              <Link to={`/races/${latest.year}/${latest.round}`}>{latest.name_used}</Link>,{' '}
              <DateText iso={latest.date_iso} />
            </>
          ) : (
            '—'
          )}
        </dd>
        <dt>Race entries</dt>
        <dd>{n(shape?.entries)}</dd>
        <dt>Qualifying rows</dt>
        <dd>{n(shape?.qualifying)}</dd>
        <dt>Drivers</dt>
        <dd>{n(shape?.drivers)}</dd>
        <dt>Constructors</dt>
        <dd>{n(shape?.constructors)}</dd>
        <dt>Open disagreements</dt>
        <dd>
          <Link to="/data/quality">{`${n(shape?.open_discrepancies)} recorded, not resolved`}</Link>
        </dd>
        <dt>Known gaps</dt>
        <dd>
          <Link to="/data/quality">{`${n(shape?.open_gaps)} stated`}</Link>
        </dd>
      </dl>
      <p className="faint">{CHECKED_NOTE}</p>
      <p className="faint">{CURRENT_NOTE}</p>
    </>
  )
}

export default function Changes() {
  const state = useQueries(SPEC)
  // The most recent race is the one route out of here that depends on the
  // data, so it is read at this level rather than only inside Current. It is
  // dropped from the list until the query has answered, which is what Onward's
  // own filter is for.
  const latest = rows(state.data, 'latest')[0] ?? null

  return (
    <Page title={CHANGES_TITLE} trail={TRAIL.changes(CHANGES_TITLE)} lede={CHANGES_LEDE}>
      <Section title={CURRENT_HEADING}>
        <Result state={state}>{(data) => <Current data={data} />}</Result>
      </Section>

      <Section title={FEED_HEADING}>
        <p className="measure">
          {FEED_NOTE} <a href={`${import.meta.env.BASE_URL}${FEED_FILE}`}>{FEED_LINK_TEXT}</a>.
        </p>
        <CalendarNote />
      </Section>

      <Section title={REFRESHES_HEADING}>
        <DataTable unfolded={UNFOLDED.reference} columns={REFRESH_COLUMNS} rows={refreshRows()} footer={REFRESHES_NOTE} />
      </Section>

      <Section title={HISTORY_HEADING}>
        <DataTable unfolded={UNFOLDED.reference} columns={RELEASE_COLUMNS} rows={RELEASES} footer={HISTORY_NOTE} />
      </Section>

      <Onward {...ONWARD.changes({ latest })} />
    </Page>
  )
}
