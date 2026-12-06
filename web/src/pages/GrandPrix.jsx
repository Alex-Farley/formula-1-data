import { Link, useParams } from 'react-router-dom'
import { Confidence, Fields, Onward, Page, Section, Stats } from '../components/Page.jsx'
import { Result } from '../components/States.jsx'
import DataTable, { cell } from '../components/DataTable.jsx'
import { FOLD_NOUN } from '../lib/table.js'
import SearchKey from '../components/SearchKey.jsx'
import WinnerStarts from '../components/WinnerStarts.jsx'
import { rows, useQueries } from '../data/useQuery.js'
import { span } from '../lib/format.js'
import { EYEBROWS, LABELS, NAMES, NOT_YET_RUN, SHARED, SPRINT } from '../lib/site.js'
import { ONWARD, TRAIL } from '../lib/wayfinding.js'
import {
  CIRCUITS,
  CIRCUIT_COLUMNS,
  venuesCount,
  EDITIONS,
  EDITION_COLUMNS,
  GRAND_PRIX,
  GRAND_PRIX_SOURCES,
  editionCar,
  WINNERS,
  WINNER_COLUMNS,
  grandPrixLede,
  grandPrixStrip,
} from '../queries/grandprix.js'
import { GRAND_PRIX_STARTS, GRAND_PRIX_STARTS_HEADING, STARTS_SEASONS, historyBlock, winnerStarts } from '../queries/circuit.js'

/*
 * The React renders for the columns queries/grandprix.js defines — the links,
 * the tags and the sort keys; the router is the reason they live here. The
 * words each cell carries are the column's own `text`, which
 * scripts/prerender.js prints too, so the static tables are these.
 */
const CIRCUIT_APP = {
  circuit: {
    render: (name, row) => (row.circuit_id ? <Link to={`/circuits/${row.circuit_id}`}>{name}</Link> : cell(name)),
  },
  first_year: {
    render: (_, row) =>
      row.first_year === null && row.scheduled ? (
        <span className="tag">{NOT_YET_RUN}</span>
      ) : (
        span(row.first_year, row.last_year)
      ),
    sort: (row) => row.first_year,
  },
}
const EDITION_APP = {
  year: { render: (year) => <Link to={`/seasons/${year}`}>{year}</Link> },
  name_used: {
    render: (name, row) => (
      <>
        <Link to={`/races/${row.year}/${row.round}`}>{name}</Link>
        {row.sprint ? ' ' : ''}
        {row.sprint ? <span className="tag">{SPRINT}</span> : null}
      </>
    ),
  },
  circuit: {
    render: (name, row) => (row.circuit_id ? <Link to={`/circuits/${row.circuit_id}`}>{name}</Link> : cell(name)),
  },
  winner: {
    render: (name, row) =>
      row.status !== 'completed' ? (
        <span className="tag">{NOT_YET_RUN}</span>
      ) : row.winner_id ? (
        <>
          <Link to={`/drivers/${row.winner_id}`}>{name}</Link>
          {row.co_winner_id ? ' ' : ''}
          {row.co_winner_id ? <span className="tag">{SHARED}</span> : null}
        </>
      ) : (
        cell(name)
      ),
  },
  constructor: {
    render: (name, row) =>
      row.status === 'completed' && row.constructor_id ? (
        <Link to={`/constructors/${row.constructor_id}`}>{name}</Link>
      ) : (
        editionCar(name, row)
      ),
  },
}
const WINNER_APP = {
  driver: { render: (name, row) => <Link to={`/drivers/${row.driver_id}`}>{name}</Link> },
  first_win: { sort: (row) => row.first_win },
}
const withRenders = (columns, renders) =>
  columns.map((column) => ({ ...column, ...(Object.hasOwn(renders, column.key) ? renders[column.key] : {}) }))

export default function GrandPrix() {
  const { id } = useParams()
  const state = useQueries({
    gp: [GRAND_PRIX, [id]],
    circuits: [CIRCUITS, [id]],
    editions: [EDITIONS, [id]],
    winners: [WINNERS, [id]],
    sources: [GRAND_PRIX_SOURCES, [id]],
    // Where its winners start (AF-139): the circuit page's block, by the event.
    starts: [GRAND_PRIX_STARTS, [id]],
    seasons: [STARTS_SEASONS],
  })

  return (
    <Result state={state} context="That Grand Prix could not be read">
      {(data) => {
        const gp = data.gp.rows[0]
        if (!gp) {
          return (
            <Page title="No such Grand Prix" cite={false} trail={TRAIL.missing('/grands-prix', 'Grands Prix')}>
              <p className="muted">Nothing in the register has the id “{id}”.</p>
              <p>
                Press <SearchKey /> to search by name, or <Link to="/grands-prix">browse every Grand Prix</Link>.
              </p>
            </Page>
          )
        }
        return <GrandPrixBody gp={gp} data={data} />
      }}
    </Result>
  )
}

function GrandPrixBody({ gp, data }) {
  const circuits = rows(data, 'circuits')
  const editions = rows(data, 'editions')
  const winners = rows(data, 'winners')
  const block = historyBlock({ races: winnerStarts(rows(data, 'starts')), seasons: rows(data, 'seasons'), grandPrix: true })
  return (
    <Page eyebrow={EYEBROWS.grandPrix(gp.country)} title={NAMES.grandPrix(gp.name).headline} trail={TRAIL.grandPrix(gp.id, gp.name)} lede={grandPrixLede(gp, circuits, winners)} sources={rows(data, 'sources')}>
      <Section>
        {/* queries/grandprix.js's strip, which the static page draws too (VD-71). */}
        <Stats items={grandPrixStrip(gp)} />
      </Section>

      <Section title="Where it has been held" count={venuesCount(circuits)}>
        <DataTable
          rows={circuits}
          rowKey={(row) => row.circuit_id ?? row.circuit}
          sortable={false}
          columns={withRenders(CIRCUIT_COLUMNS, CIRCUIT_APP)}
        />
      </Section>

      {winners.length > 0 && (
        <Section title="Most wins" count={winners.length === 1 ? '1 driver' : `${winners.length} drivers`}>
          <DataTable
            fold={FOLD_NOUN.winners}
            rows={winners}
            rowKey={(row) => row.driver_id}
            sortable
            sort="wins"
            direction="desc"
            page={25}
            columns={withRenders(WINNER_COLUMNS, WINNER_APP)}
          />
        </Section>
      )}

      {/* AF-139: the circuit page's block, counted by the Grand Prix across
          every venue it has used, as its line says; no layout switch, since
          no one layout is this event's. */}
      <WinnerStarts title={GRAND_PRIX_STARTS_HEADING} block={block} />

      <Section title="Every edition" count={`${editions.length}`}>
        <DataTable
          fold={FOLD_NOUN.editions}
          rows={editions}
          rowKey={(row) => `${row.year}-${row.round}`}
          sortable
          sort="year"
          direction="desc"
          page={100}
          columns={withRenders(EDITION_COLUMNS, EDITION_APP)}
        />
      </Section>

      <Section title={LABELS.provenance}>
        <Fields
          items={[
            // Dropped rather than dashed where there is none, as the static
            // page drops it: an event with no other name is not missing one.
            gp.aliases ? { label: 'Also run as', value: gp.aliases } : null,
            { label: 'Confidence', value: <Confidence value={gp.confidence} /> },
          ]}
        />
      </Section>

      <Onward {...ONWARD.grandPrix({ editions, winners })} />
    </Page>
  )
}
