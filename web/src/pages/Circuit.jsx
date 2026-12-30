import { Link, useParams } from 'react-router-dom'
import Explain from '../components/Explain.jsx'
import { Confidence, Fields, Onward, Page, Section, Slot, Stats } from '../components/Page.jsx'
import { Result } from '../components/States.jsx'
import WinnerStarts from '../components/WinnerStarts.jsx'
import DataTable, { cell } from '../components/DataTable.jsx'
import { OutlineCard } from '../components/Outline.jsx'
import LiveryMark from '../components/LiveryMark.jsx'
import { AGREED_LABEL, agreedOn } from '../lib/crossChecked.js'
import { useUrlState } from '../lib/urlstate.js'
import CommonsImage from '../components/CommonsImage.jsx'
import Photographs from '../components/Photographs.jsx'
import Disagreement from '../components/Disagreement.jsx'
import { currentProgress } from '../data/client.js'
import { rows, row as firstRow, useQueries } from '../data/useQuery.js'
import { EMPTY } from '../lib/format.js'
import { FOLD_NOUN } from '../lib/table.js'
import { colourForEntry } from '../lib/liveries.js'
import { canShow, categoryUrl } from '../lib/commons.js'
import {
  LAYOUT_CARDS,
  LAYOUT_FACT_LABELS,
  NO_DRAWING,
  circuitOutlinesNote,
  layoutFacts,
  layoutTimeline,
  layoutsCount,
  leadOutline,
  otherLayouts,
  outlineCaption,
  outlineCredit,
  photoOutline,
  timelineName,
  timelineStripName,
  timelineYears,
} from '../lib/outline.js'
import {
  TRACE_HEADING,
  TRACE_NOT_LOADED,
  TRACE_RULE,
  noTrace,
  odblCredit,
  traceFields,
} from '../lib/trace.js'

import {
  CIRCUIT_GALLERY_NOTE,
  CIRCUIT_GALLERY_SHOWN,
  CIRCUIT_GALLERY_TITLE,
  EYEBROWS,
  LABELS,
  NAMES,
  NOT_YET_RUN,
  PHOTOGRAPH_WIDTH,
  categoryLink,
} from '../lib/site.js'
import {
  CIRCUIT,
  CIRCUIT_DISAGREEMENTS,
  CIRCUIT_SOURCES,
  GALLERY,
  GEOMETRY,
  GRANDS_PRIX,
  LAYOUTS,
  LAYOUT_COVERAGE,
  noTimelineNote,
  OUTLINES,
  PHOTOGRAPH,
  RACES,
  RACES_HEADING,
  RACE_COLUMNS,
  SCOPE_DEFAULTS,
  STARTS,
  STARTS_HEADING,
  STARTS_SEASONS,
  TEAMS,
  TEAM_COLUMNS,
  TRACE_COVERAGE,
  WHAT_DISAGREES,
  WINNERS,
  WINNER_COLUMNS,
  circuitStrip,
  heldAs,
  historyBlock,
  photographAlt,
  racesCount,
  winnerStarts,
} from '../queries/circuit.js'

import { ONWARD, TRAIL } from '../lib/wayfinding.js'
import SearchKey from '../components/SearchKey.jsx'
/*
 * The React renders for the columns queries/circuit.js defines — the links,
 * the tag and the sort keys; the router is the reason they live here. The
 * words each cell carries are the column's own `text`, which
 * scripts/prerender.js prints too, so the static tables are these.
 */
const WINNER_APP = {
  driver: { render: (name, row) => <Link to={`/drivers/${row.driver_id}`}>{name}</Link> },
  first_win: { sort: (row) => row.first_win },
}
const TEAM_APP = {
  // The winning team's colour mark (AF-52): a constructor is the subject of
  // this row under clause 1 of AF-47. The row covers every season the team
  // won here, so the mark takes the last of them - `last_win`, which the
  // view already carries - under the site's rule for a subject spanning
  // seasons.
  constructor: {
    render: (name, row) => (
      <>
        <LiveryMark
          colour={colourForEntry({
            constructorId: row.constructor_id,
            country: row.constructor_country,
            year: row.last_win,
            team: name,
          })}
          year={row.last_win}
        />
        {row.constructor_id ? <Link to={`/constructors/${row.constructor_id}`}>{name}</Link> : cell(name)}
      </>
    ),
  },
  first_win: { sort: (row) => row.first_win },
}
const RACE_APP = {
  year: { render: (year) => <Link to={`/seasons/${year}`}>{year}</Link> },
  name_used: { render: (name, row) => <Link to={`/races/${row.year}/${row.round}`}>{name}</Link> },
  winner: {
    render: (name, row) =>
      row.status !== 'completed' ? (
        <span className="tag">{NOT_YET_RUN}</span>
      ) : row.winner_id && !String(name ?? '').includes(' / ') ? (
        <Link to={`/drivers/${row.winner_id}`}>{name}</Link>
      ) : (
        cell(name)
      ),
  },
}
const withRenders = (columns, renders) =>
  columns.map((column) => ({ ...column, ...(Object.hasOwn(renders, column.key) ? renders[column.key] : {}) }))

export default function Circuit() {
  const { id } = useParams()
  const state = useQueries({
    circuit: [CIRCUIT, [id]],
    geometry: [GEOMETRY, [id]],
    layouts: [LAYOUTS, [id]],
    outlines: [OUTLINES, [id]],
    disagreements: [CIRCUIT_DISAGREEMENTS, [id]],
    photograph: [PHOTOGRAPH, [id]],
    gallery: [GALLERY, [id]],
    coverage: [TRACE_COVERAGE],
    layoutCoverage: [LAYOUT_COVERAGE],
    races: [RACES, [id]],
    winners: [WINNERS, [id]],
    teams: [TEAMS, [id]],
    grandsPrix: [GRANDS_PRIX, [id]],
    starts: [STARTS, [id]],
    seasons: [STARTS_SEASONS],
    sources: [CIRCUIT_SOURCES, [id]],
  })

  return (
    <Result state={state} context="That circuit could not be read">
      {(data) => {
        const circuit = data.circuit.rows[0]
        if (!circuit) {
          return (
            <Page title="No such circuit" cite={false} trail={TRAIL.missing('/circuits', 'Circuits')}>
              <p className="muted">Nothing in the register has the id “{id}”.</p>
              <p>
                Press <SearchKey /> to search by name, or{' '}
                <Link to="/circuits">browse all eighty venues</Link>.
              </p>
            </Page>
          )
        }
        return <CircuitBody circuit={circuit} data={data} />
      }}
    </Result>
  )
}

function CircuitBody({ circuit, data }) {
  const geometry = rows(data, 'geometry')
  // Whether the ODbL overlay merged, which is a different question from
  // whether this circuit has a row in it (IX-31). mergeGeometry() in the
  // worker returns null when the file did not arrive.
  const overlay = currentProgress().manifest?.geometry ?? null
  const coverage = firstRow(data, 'coverage')
  const layouts = rows(data, 'layouts')
  const noTimeline = noTimelineNote({ layouts: layouts.length, races: circuit.races, coverage: firstRow(data, 'layoutCoverage') })
  const outlines = rows(data, 'outlines')
  const { lead, rest } = leadOutline(outlines)
  const timeline = layouts.length > 0 ? layoutTimeline(layouts, outlines) : []
  const races = rows(data, 'races')
  const winners = rows(data, 'winners')
  const teams = rows(data, 'teams')
  const held = heldAs(rows(data, 'grandsPrix'))
  // Where winners start here (AF-133), over every layout or the one the
  // latest race won here was run on, as the reader chooses (AF-139).
  const [{ history: asked }, setScope] = useUrlState(SCOPE_DEFAULTS)
  const starts = winnerStarts(rows(data, 'starts'))
  const block = historyBlock({ races: starts, layouts, seasons: rows(data, 'seasons'), reference: starts.at(-1) ?? null, asked })
  // VD-62: the photograph identifies the place, beside the heading - not a
  // hero, and not in place of the outline, which leads in the opening slot
  // beside the header (VD-74, VD-84). canShow() before anything
  // is drawn, so a row with nobody to credit leaves the page as it was.
  const photograph = rows(data, 'photograph').find(canShow) ?? null
  // AF-177: F1DB's outline over it, where one was placed on this very file.
  const drawnOver = photograph ? photoOutline(outlines, photograph) : null
  // VD-83: what sits beside the lead in *Every layout raced here* - the
  // timeline's rows with their cards behind a disclosure, or, with no
  // timeline, the other drawings behind the same one.
  const gallery = rows(data, 'gallery')
  const history =
    timeline.length > 0 ? (
      <div>
        <ol className="layout-strip">
          {timeline.map((entry) => (
            <li key={entry.key}>
              <span className="years">{timelineYears(entry)}</span> {timelineStripName(entry)}
            </li>
          ))}
        </ol>
        <details className="layout-cards">
          <summary>{LAYOUT_CARDS}</summary>
          <div className="timeline layout-timeline">
            {timeline.map((entry) => {
              const { key, layout, outline } = entry
              return (
                <article key={key}>
                  {outline ? (
                    <OutlineCard
                      path={outline.path}
                      circuit={circuit.name}
                      layoutId={outline.f1db_layout_id}
                      caption={outlineCaption(outline)}
                      credit={outlineCredit(outline)}
                    />
                  ) : (
                    <p className="outline-none">{NO_DRAWING}</p>
                  )}
                  <div>
                    {/* AX-26: the heading is the layout's name and nothing
                        else; its facts are a list under it, and the
                        confidence pill - a link - is one of them, out of the
                        heading. scripts/prerender.js draws the same. */}
                    <h3>{timelineName(entry)}</h3>
                    <dl className="layout-facts">
                      {layoutFacts(entry).map(({ label, value }) => (
                        <div key={label}>
                          <dt>{label}</dt>
                          <dd>
                            {value === null ? (
                              <span className="empty">{EMPTY}</span>
                            ) : label === LAYOUT_FACT_LABELS.confidence ? (
                              <Confidence value={value} />
                            ) : (
                              value
                            )}
                          </dd>
                        </div>
                      ))}
                    </dl>
                    {layout?.change_reason && <p>{layout.change_reason}</p>}
                  </div>
                </article>
              )
            })}
          </div>
        </details>
      </div>
    ) : (
      rest.length > 0 && (
        <details className="layout-cards">
          <summary>{otherLayouts(rest.length)}</summary>
          <div className="outline-grid">
            {rest.map((row) => (
              <OutlineCard
                key={row.f1db_layout_id}
                path={row.path}
                circuit={circuit.name}
                layoutId={row.f1db_layout_id}
                caption={outlineCaption(row)}
                credit={outlineCredit(row)}
              />
            ))}
          </div>
        </details>
      )
    )
  return (
    <Page
      eyebrow={EYEBROWS.circuit(circuit.locality, circuit.country)}
      title={NAMES.circuit(circuit.name).headline}
      trail={TRAIL.circuit(circuit.id, circuit.name)}
      lede={circuit.notes}
      sources={rows(data, 'sources')}
      aside={
        photograph && (
          <div className="page-photo">
            <CommonsImage
              image={photograph}
              width={PHOTOGRAPH_WIDTH}
              alt={photographAlt(circuit.name, Boolean(drawnOver))}
              trace={drawnOver}
            />
          </div>
        )
      }
    >
      <Section>
        {/* queries/circuit.js's strip, which the static page draws too (VD-49). */}
        <Stats items={circuitStrip(circuit)} />
      </Section>

      {/* The opening slot (VD-84): the current layout leads every circuit
          page (VD-74 #823), beside the header from 1180 px, where the
          photograph stays the header's own. */}
      <Slot>
        {lead && (
          <OutlineCard
            path={lead.path}
            circuit={circuit.name}
            layoutId={lead.f1db_layout_id}
            caption={outlineCaption(lead)}
            credit={outlineCredit(lead)}
          />
        )}
      </Slot>

      <div className="split">
        {winners.length > 0 && (
          <Section title="Most wins here" count={`${winners.length} drivers`}>
            <DataTable
              rows={winners}
              fold={FOLD_NOUN.winners}
              rowKey={(row) => row.driver_id}
              sortable
              sort="wins"
              direction="desc"
              page={25}
              columns={withRenders(WINNER_COLUMNS, WINNER_APP)}
            />
          </Section>
        )}

        {teams.length > 0 && (
          <Section title="Constructors here" count={`${teams.length}`}>
            <DataTable
              rows={teams}
              fold={FOLD_NOUN.constructors}
              rowKey={(row) => row.constructor_id ?? row.constructor}
              sortable
              sort="wins"
              direction="desc"
              page={25}
              columns={withRenders(TEAM_COLUMNS, TEAM_APP)}
            />
          </Section>
        )}
      </div>

      <WinnerStarts title={STARTS_HEADING} block={block} onScope={(scope) => setScope({ history: scope })} />

      {/* AF-05: directly over the section whose lengths it is about. */}
      <Disagreement rows={rows(data, 'disagreements')} what={WHAT_DISAGREES} />

      {/* AF-23: this page used to draw the circuit twice — the ODbL trace and
          then every layout F1DB draws (AF-03) — two pictures of one thing,
          from two sources, with no rule for which to believe. The outline is
          the picture: it covers 79 of the 80 venues and every historic layout
          no trace can ever hold. The scale caveat is the section's note,
          once, rather than under each card.

          VD-37: the latest layout leads, drawn large, and the rest beside it.

          IX-32: where the register has a timeline, it is one list with the
          drawings rather than a second one joined by a "drawn as monza-5" the
          reader matched by eye. Each row sits beside the drawing it names; a
          row that names none and a drawing no row names are both shown as
          what they are (lib/outline.js, layoutTimeline).

          PD-60 put the winners first and the history behind a disclosure,
          closed, but only at a circuit with a timeline; every other one
          opened on a grid of cards. VD-83 (SD-41): one order on all 80 -
          winners, then this section, the rows or the other drawings behind
          the same disclosure. The lead drawing is the opening slot's since
          VD-84, so a venue with one layout and no timeline has nothing left
          to put here, and no section. */}
      {history && (
        <Section
          title="Every layout raced here"
          count={layoutsCount(layouts, outlines)}
          note={circuitOutlinesNote(outlines.length, timeline.length > 0)}
        >
          {history}
        </Section>
      )}

      <Section title={RACES_HEADING} count={racesCount(races)}>
        {/* IA-01: the way from a venue to every other place its Grand Prix
            has been run. The words are queries/circuit.js's, which
            prerender.js prints too. */}
        {held.length > 0 && (
          <p className="measure">
            {held.map((segment) =>
              segment.id ? (
                <Link key={segment.key} to={`/grands-prix/${segment.id}`}>
                  {segment.name}
                </Link>
              ) : (
                <span key={segment.key}>{segment.text}</span>
              ),
            )}
          </p>
        )}
        <DataTable
          rows={races}
          fold={FOLD_NOUN.races}
          rowKey={(row) => `${row.year}-${row.round}`}
          sortable
          sort="year"
          direction="desc"
          page={100}
          columns={withRenders(RACE_COLUMNS, RACE_APP)}
        />
        {/* PD-60: after the races, whose lengths it qualifies. */}
        {noTimeline && (
          <Explain
            text={noTimeline}
            className="note follows"
            more={
              <>
                {noTimeline.more[0]}
                <Link to="/data/quality">{noTimeline.more[1]}</Link>
                {noTimeline.more[2]}
              </>
            }
          />
        )}
      </Section>

      {/* PD-60: the trace is method rather than content, so it comes last. */}
      {geometry.length > 0 ? (
        <Section title={TRACE_HEADING} note={TRACE_RULE}>
          {geometry.map((row) => (
            <CircuitTrace key={`${row.circuit_id}-${row.layout_key}`} geometry={row} circuit={circuit} />
          ))}
        </Section>
      ) : (
        // IX-31: a circuit with no trace and a trace that did not arrive were
        // the same silent page. Which of the two this is cannot be told from
        // this circuit's rows — without the overlay every circuit has none —
        // so it is told from whether the overlay merged at all.
        <Section note={overlay ? noTrace(coverage?.traced, coverage?.circuits) : TRACE_NOT_LOADED} />
      )}

      {/* AF-97: more of the place, in the one spot photographs have on
          every page type, straight before where the page comes from (VD-83).
          Behind a disclosure whole, whether or not the header has a
          photograph: nothing here is fetched until a reader opens it. */}
      <Photographs
        id="photographs"
        images={gallery}
        limit={CIRCUIT_GALLERY_SHOWN}
        title={CIRCUIT_GALLERY_TITLE}
        note={CIRCUIT_GALLERY_NOTE}
        checks={false}
        more={gallery[0]?.category ? { href: categoryUrl(gallery[0].category), label: categoryLink(gallery[0].category) } : null}
      />

      <Section title={LABELS.provenance}>
        <Fields
          items={[
            { label: 'Official name', value: circuit.official_name },
            { label: 'Characteristics', value: circuit.characteristics },
            { label: 'First Grand Prix (stored)', value: circuit.first_gp },
            {
              label: 'Last Grand Prix (stored)',
              value: circuit.last_gp ?? (circuit.races ? 'still in use — derived from the races' : null),
            },
            { label: 'Confidence', value: <Confidence value={circuit.confidence} /> },
            { label: AGREED_LABEL, value: agreedOn('circuits', circuit.cross_checked) },
            {
              label: 'Source',
              value: circuit.source ? (
                <a href={circuit.source} target="_blank" rel="noreferrer noopener">
                  {circuit.source}
                </a>
              ) : null,
            },
          ]}
        />
      </Section>

      <Onward {...ONWARD.circuit({ races, winners })} />
    </Page>
  )
}

/**
 * What the trace measures, on the circuit's own page: lib/trace.js's fields,
 * which scripts/prerender.js prints too (CR-33).
 *
 * The attribution stays attached to the figures because a measurement taken
 * from an ODbL database is as much that database's as a drawing of it was.
 */
function CircuitTrace({ geometry, circuit }) {
  return (
    <>
      <Fields
        items={traceFields(geometry, circuit.direction).map(({ label, value, href }) => ({
          label,
          value: href ? (
            <a href={href} target="_blank" rel="noreferrer noopener">
              {value}
            </a>
          ) : (
            value
          ),
        }))}
      />
      <p className="faint">{odblCredit(geometry.licence)}</p>
    </>
  )
}
