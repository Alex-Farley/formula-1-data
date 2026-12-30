import { Fragment, useMemo } from 'react'
import { Link } from 'react-router-dom'
import Explain from '../components/Explain.jsx'
import { Confidence, FigurePart, OnThisPage, Onward, Page, Section } from '../components/Page.jsx'
import { Result } from '../components/States.jsx'
import DataTable, { cell } from '../components/DataTable.jsx'
import { FOLD_NOUN } from '../lib/table.js'
import { Dated } from '../components/Dates.jsx'
import { Chips } from '../components/Filters.jsx'
import LiveryMark from '../components/LiveryMark.jsx'
import Figure from '../charts/Figure.jsx'
import BarChart from '../charts/BarChart.jsx'
import LineChart from '../charts/LineChart.jsx'
import { rows, useQueries } from '../data/useQuery.js'
import { oneOf, useUrlState } from '../lib/urlstate.js'
import { colourForEntry, colourSource } from '../lib/liveries.js'
import {
  CHAMPIONS,
  CONSTRUCTOR_WINS,
  CONSTRUCTOR_WINS_COLUMNS,
  CONSTRUCTOR_WINS_FIGURE,
  CONSTRUCTORS_HEADING,
  DECADES,
  DECADE_COLUMNS,
  DECADE_TITLE,
  DERIVATION,
  DRIVER_POLES,
  DRIVER_POLES_COLUMNS,
  DRIVER_POLES_FIGURE,
  DRIVER_WINS,
  DRIVER_WINS_COLUMNS,
  DRIVER_WINS_FIGURE,
  GRAND_SLAM_COLUMNS,
  GRAND_SLAM_NOTE,
  GRAND_SLAMS,
  GRAND_SLAMS_TITLE,
  HEADLINE,
  LEADERBOARDS,
  POLE_TO_WIN,
  POLE_TO_WIN_COLUMNS,
  POLE_TO_WIN_NOTE,
  POLE_TO_WIN_TITLE,
  RECORDS,
  RECORDS_NOTE,
  TIER_AFTER,
  TITLE_COLUMNS,
  TITLES,
  asOfLine,
  asOfOf,
  cardComparator,
  cardExtras,
  cardFigure,
  constructorWinsNote,
  decadeCount,
  decadeFigureTitle,
  decadeLeaders,
  decadeNote,
  decadeOptions as decadesOf,
  familiesLead,
  headlineRecords,
  holderPath,
  latestDecade as latestOf,
  leadersDrawn,
  markLeaders,
  poleToWinRows,
  recordColumns,
  recordFamilies,
  recordPath,
  tierBefore,
  tiersOf,
  RECORDS_STANDFIRST,
} from '../queries/records.js'

import { ONWARD, TRAIL, recordsSections } from '../lib/wayfinding.js'
import { NAMES } from '../lib/site.js'
/**
 * What only the app adds to the shared column lists: the links. The queries
 * and the columns are in queries/records.js, read by scripts/prerender.js
 * too, so the static records table is this one.
 */
// Each record's name is its own page's link (PD-27), and its holder the
// holder's, where the record has one holder to send a reader to.
const RECORD_APP = {
  record: { render: (value, row) => <Link to={`/${recordPath(row)}`}>{value}</Link> },
  holder: {
    render: (value, row) => {
      const path = holderPath(row)
      return path ? <Link to={`/${path}`}>{value}</Link> : cell(value)
    },
  },
  confidence: { render: (value) => <Confidence value={value} /> },
}

// The champions, linked by the id v_title_count now carries (PD-27).
const TITLE_APP = {
  full_name: { render: (name, row) => <Link to={`/drivers/${row.id}`}>{name}</Link> },
}

// The leaderboards' column lists are queries/records.js's, which the static
// half draws too; the app adds the links and the constructor's colour mark.
const driverLink = { render: (name, row) => <Link to={`/drivers/${row.driver_id}`}>{name}</Link> }
const withApp = (columns, app) => columns.map((column) => ({ ...column, ...app[column.key] }))

/**
 * The headline records as cards (VD-68): the name, the value at display size,
 * the holder, and the derivation folded away under its heading. The table
 * these replace gave the derivation a quarter of the width and wrapped it to
 * six lines, so a row stood 94-132 px tall at 1440 and the page showed two of
 * its twelve records on the first screen. Each record's own page carries the
 * derivation in full. scripts/prerender.js writes the same markup.
 *
 * VD-111: the value is its number, large, with the rest of it beside it
 * (cardFigure), and under the holder the holder's bar and the next two with
 * the margin to the next (cardComparator), read from the record's own
 * derivation. The bars are one image with every figure in its name; each
 * figure is printed beside its bar too, so the bar is never the only cue.
 */
function RecordCards({ rows, extras }) {
  return (
    <ul className="record-cards">
      {rows.map((row) => {
        const path = holderPath(row)
        const figure = cardFigure(row)
        const compared = cardComparator(row)
        return (
          <li key={row.id} className="record-card">
            <h3 className="record-card-name">
              <Link to={`/${recordPath(row)}`}>{row.record}</Link>
            </h3>
            <p className="record-card-value">
              {figure ? (
                <>
                  <b>{figure.figure}</b> <span>{figure.qualifier}</span>
                </>
              ) : (
                <b className="record-card-whole">{row.value}</b>
              )}
            </p>
            <p className="record-card-holder">{path ? <Link to={`/${path}`}>{row.holder}</Link> : row.holder}</p>
            {compared && (
              <div className="record-card-bars" role="img" aria-label={compared.label}>
                {compared.bars.map((bar, i) => (
                  // biome-ignore lint/suspicious/noArrayIndexKey: the bars of one drawn comparison in a fixed order, never reordered
                  <Fragment key={i}>
                    <span className={bar.holder ? 'is-holder' : undefined}>{bar.label}</span>
                    <span className={bar.holder ? 'record-card-bar is-holder' : 'record-card-bar'}>
                      <i style={{ '--share': bar.share }} />
                      {bar.figure}
                    </span>
                  </Fragment>
                ))}
              </div>
            )}
            {compared?.margin && <p className="record-card-margin">{compared.margin}</p>}
            {extras.map((column) => (
              <p key={column.key} className="record-card-extra">
                {column.label}: {column.key === 'confidence' ? <Confidence value={row.confidence} /> : row[column.key]}
              </p>
            ))}
            {/* Named for its record as well as for what it holds: twelve cards
                saying "How it is derived" read alike in a screen reader's
                list of controls (DP-30), as the folds' would without the
                table's name. scripts/prerender.js writes the same words. */}
            <details className="record-card-how">
              <summary>
                {DERIVATION}
                <span className="sr-only">, {row.record}</span>
              </summary>
              <p>
                <Dated>{row.detail}</Dated>
              </p>
            </details>
          </li>
        )
      })}
    </ul>
  )
}

const GRAND_SLAM_APP = {
  year: { render: (year) => <Link to={`/seasons/${year}`}>{year}</Link> },
  gp_name: { render: (name, row) => <Link to={`/races/${row.year}/${row.round}`}>{name}</Link> },
}

/**
 * The colour a career-long constructor row wears (AF-53).
 *
 * WHICH SEASON. The last one, as the constructor page's band takes the last
 * season a team raced — here the row's own `last_win`, which is the only year
 * this row is about and the one already printed in it. A second date in the
 * view, for a colour and nothing else, would be a column no reader of
 * `SELECT * FROM v_wins_by_constructor` could account for.
 *
 * WHICH COLOUR. colourForEntry(), which is what a MARK takes: the livery from
 * 2010, the national convention before 1968, and nothing between. The
 * constructor page's band falls back to the convention for the 1968–2009 gap
 * as well, but it does that with a sentence beside it saying which convention
 * it is showing; a mark in a table and a bar on a chart have no room for that
 * clause, so they keep the gap the rest of the site keeps.
 */
const constructorColour = (row) =>
  colourForEntry({ constructorId: row.id, country: row.country, year: row.last_win, team: row.name })

export default function Records() {
  const state = useQueries({
    records: [RECORDS],
    driverWins: [DRIVER_WINS],
    driverPoles: [DRIVER_POLES],
    constructorWins: [CONSTRUCTOR_WINS],
    titles: [TITLES],
    decades: [DECADES],
    poleToWin: [POLE_TO_WIN],
    grandSlams: [GRAND_SLAMS],
  })

  return (
    <Page
      title={NAMES.records().headline}
      documentName={NAMES.records().title}
      trail={TRAIL.records()}
      lede={RECORDS_STANDFIRST}
    >
      <Result state={state}>{(data) => <Body data={data} />}</Result>
    </Page>
  )
}

function Body({ data }) {
  const records = rows(data, 'records')
  const driverWins = rows(data, 'driverWins')
  const driverPoles = rows(data, 'driverPoles')
  const constructorWins = rows(data, 'constructorWins')
  const titles = rows(data, 'titles')
  const decades = rows(data, 'decades')
  const poleToWin = rows(data, 'poleToWin')
  // The seasons the chart draws: a season that has run no race has no
  // percentage, so its label is the plotted span, not the register's.
  const wonFromPole = poleToWin
    .filter((r) => r.races > 0)
    .map((r) => ({ x: r.year, y: Math.round((r.pole_converted / r.races) * 1000) / 10 }))
  const plotted = wonFromPole.length > 0 ? `, ${wonFromPole[0].x} to ${wonFromPole.at(-1).x}` : ''
  const grandSlams = rows(data, 'grandSlams')

  const decadeOptions = decadesOf(decades)
  const latestDecade = latestOf(decades)

  // The choice on this page, in the address (IA-08). The decade opens on
  // the most recent one, so that is its default and the address stays clean
  // until a reader picks another; `?decade=1730` is not one of the ten this
  // page holds, and falls back to the same.
  //
  // The records had a category filter too - drivers, constructors, races. The
  // families replace it (WK-08): a filter over one table of sixty was worth
  // having, and over a headline table and a section per family it would be a
  // second grouping across the first. An old `?category=` is simply ignored.
  const [params, set] = useUrlState({ decade: latestDecade })
  const decade = oneOf(
    params.decade,
    decadeOptions.map((d) => String(d)),
    latestDecade,
  )
  const tiers = useMemo(() => tiersOf(records), [records])
  const asOf = useMemo(() => asOfOf(records), [records])
  const headline = useMemo(() => headlineRecords(records), [records])
  const families = useMemo(() => recordFamilies(records), [records])
  // One column list for every family's table, from all the records, so the
  // families read alike; the cards say what those columns say (cardExtras).
  const columns = recordColumns(records).map((column) => ({ ...column, ...RECORD_APP[column.key] }))
  const extras = useMemo(() => cardExtras(records), [records])
  const below = records.length - headline.length

  // The fifteen bars of the constructor chart, in their teams' colours where
  // they have one (AF-55). This chart used to be all-or-nothing, and enough
  // of the fifteen last won inside the declared 1968-2009 gap that it drew
  // neutral throughout - Ferrari, McLaren, Mercedes and Red Bull losing their
  // colours because Team Lotus, Brabham and Tyrrell cannot have one. A
  // bar without a colour is now drawn hollow: outlined, unfilled, visibly a
  // non-colour rather than a neutral that could be read as a livery, which is
  // the same mark DotPlot gives a colourless season and the same rule.
  //
  // As on the driver page, a chart no bar of which has a colour is drawn
  // plainly in ink (VD-94): nothing is there for a neutral to be misread
  // against. No figure is written down for how many of the fifteen fall
  // either side, because the split turns as the top fifteen does and nothing
  // would check a number stated here.
  const constructorBars = useMemo(() => {
    // Keyed on the id, not the name: the view groups on constructors.id, so
    // every row has one and no row needs a fallback.
    const bars = leadersDrawn(constructorWins, CONSTRUCTOR_WINS_FIGURE.key).map((c) => ({
      key: c.id,
      label: c.name,
      value: c.wins,
      colour: constructorColour(c),
    }))
    if (bars.some((bar) => bar.colour)) return bars.map((bar) => ({ ...bar, hollow: !bar.colour }))
    return bars.map((bar) => ({ key: bar.key, label: bar.label, value: bar.value }))
  }, [constructorWins])

  const winBars = leadersDrawn(driverWins, DRIVER_WINS_FIGURE.key)
  const poleBars = leadersDrawn(driverPoles, DRIVER_POLES_FIGURE.key)

  const decadeRows = decadeLeaders(decades, decade)

  return (
    <>
      {/* IA-30: the page's sections, the families by their own addresses. */}
      <OnThisPage sections={recordsSections(families)} />

      <Section id="headline" title={HEADLINE} count={`${headline.length}`}>
        {/* This line stays ABOVE the figures. Its predecessor caveated
            authored rows that could disagree with the leaderboards below, and
            sat 1,900 px under them; the rows are now derived from the same
            tables, which the explanation behind the line says (AF-98). */}
        <Explain
          text={RECORDS_NOTE}
          line={
            <>
              {RECORDS_NOTE.line}
              {asOf && (
                <>
                  {' '}
                  <Dated>{asOfLine(asOf)}</Dated>
                </>
              )}
            </>
          }
          more={
            <>
              {RECORDS_NOTE.more}
              {tiers.length === 1 && (
                <>
                  {' '}{tierBefore(records.length)}<Confidence value={tiers[0]} />{TIER_AFTER}
                </>
              )}
            </>
          }
        />
        <RecordCards rows={headline} extras={extras} />
        {families.length > 0 && (
          <nav className="note" aria-label="Records by family">
            {familiesLead(below)}{' '}
            {families.map((f, i) => (
              <span key={f.anchor}>
                {i > 0 && ' · '}
                <a href={`#${f.anchor}`}>{f.family}</a> <span className="faint">{f.rows.length}</span>
              </span>
            ))}
          </nav>
        )}
      </Section>

      {/* The leaderboards straight after the headline records (VD-68), and
          the families after them. The two halves have to agree on that order:
          handOver() puts back the reader's scroll offset, and when the
          families stood elsewhere here than on the static page, a reader who
          arrived at /records#wins, or scrolled into the families before the
          database opened, was put down 7,000 px away in the decade chart
          (WK-08 review). The static half now carries these two sections too,
          each figure's table open where the chart is drawn here. */}
      <Section id="leaderboards" title={LEADERBOARDS}>
        {/* Two figures in one section: each is named by an h3 of its own,
            which names its table too (AX-28), rather than by a second title. */}
        <div className="split">
          <FigurePart title={DRIVER_WINS_FIGURE.title}>
            <Figure
              note={DRIVER_WINS_FIGURE.note}
              table={{ rows: driverWins, columns: withApp(DRIVER_WINS_COLUMNS, { full_name: driverLink }) }}
            >
              <BarChart
                data={markLeaders(winBars.map((d) => ({ key: d.driver_id, label: d.full_name, value: d.wins })))}
                label={DRIVER_WINS_FIGURE.label(winBars.length)}
              />
            </Figure>
          </FigurePart>

          <FigurePart title={DRIVER_POLES_FIGURE.title}>
            <Figure
              note={DRIVER_POLES_FIGURE.note}
              table={{ rows: driverPoles, columns: withApp(DRIVER_POLES_COLUMNS, { full_name: driverLink }) }}
            >
              <BarChart
                data={markLeaders(poleBars.map((d) => ({ key: d.driver_id, label: d.full_name, value: d.poles })))}
                label={DRIVER_POLES_FIGURE.label(poleBars.length)}
              />
            </Figure>
          </FigurePart>
        </div>
      </Section>

      <Section id="constructors" title={CONSTRUCTORS_HEADING}>
        {/* Named for what it measures, as the drivers' two are, rather than
            for the section: a table list that read only "Constructors"
            beside the record families said nothing of wins. */}
        <FigurePart title={CONSTRUCTOR_WINS_FIGURE.title}>
          <Figure
            note={constructorWinsNote(
              constructorBars.some((bar) => bar.colour) ? colourSource(constructorBars.map((bar) => bar.colour)) : null,
              constructorBars.some((bar) => bar.hollow),
            )}
            table={{
              rows: constructorWins,
              columns: withApp(CONSTRUCTOR_WINS_COLUMNS, {
                // The team's colour mark and a link to its page, as /races
                // draws the same constructor (AF-47). The view carries c.id so
                // both can be keyed to the constructor rather than its name.
                name: {
                  render: (name, row) => (
                    <>
                      <LiveryMark colour={constructorColour(row)} year={row.last_win} />
                      <Link to={`/constructors/${row.id}`}>{name}</Link>
                    </>
                  ),
                },
              }),
            }}
          >
            <BarChart data={constructorBars} label={CONSTRUCTOR_WINS_FIGURE.label(constructorBars.length)} />
          </Figure>
        </FigurePart>
      </Section>

      {/* Every record not in the headline cards, once, under its family. A
          family over FOLD_OVER folds like any table (VD-82): Wins passed it
          at WK-11, and the ruling on WK-08 asked for a page that grows more
          focused, not longer. The ten it opens on are the first ten in
          records.id order, the order every family is listed in. */}
      {families.map((f) => (
        <Section key={f.anchor} id={f.anchor} title={f.family} count={`${f.rows.length}`}>
          <DataTable
            rows={f.rows}
            rowKey={(row) => row.id}
            sortable={false}
            columns={columns}
            fold={FOLD_NOUN.records}
          />
        </Section>
      ))}

      {/* The four sections the static page draws too, from queries/records.js
          (VD-87): with no script it shows the latest decade, which is the one
          the chips open on. */}
      <Section id="champions" title={CHAMPIONS} count={`${titles.length}`}>
        <DataTable
          fold={FOLD_NOUN.champions}
          rows={titles}
          rowKey={(row) => row.id}
          sort="titles"
          direction="desc"
          columns={TITLE_COLUMNS.map((column) => ({ ...column, ...TITLE_APP[column.key] }))}
        />
      </Section>

      <Section id="decades" title={DECADE_TITLE} count={decadeCount(decadeOptions)}>
        <div className="filters">
          <Chips
            label="Choose a decade"
            value={decade}
            onChange={(value) => set({ decade: value })}
            options={decadeOptions.map((d) => [String(d), `${d}s`])}
          />
        </div>
        {/* The decade the chips chose, named over its figure. */}
        <FigurePart title={decadeFigureTitle(decade)}>
          <Figure note={decadeNote(decades, decade)} table={{ rows: decadeRows, columns: withApp(DECADE_COLUMNS, { full_name: driverLink }) }}>
            <BarChart
              data={markLeaders(decadeRows.map((d) => ({ key: d.driver_id, label: d.full_name, value: d.wins })))}
              label={`Drivers with the most wins in the ${decade}s`}
            />
          </Figure>
        </FigurePart>
      </Section>

      <Section id="pole-to-win" title={POLE_TO_WIN_TITLE}>
        <Figure note={POLE_TO_WIN_NOTE} table={{ rows: poleToWinRows(poleToWin), columns: POLE_TO_WIN_COLUMNS }}>
          <LineChart
            series={[
              {
                name: 'Won from pole',
                points: wonFromPole,
              },
            ]}
            format={(v) => `${v}%`}
            formatX={(v) => String(Math.round(v))}
            height={230}
            label={`Percentage of races each season won from pole position${plotted}`}
          />
        </Figure>
      </Section>

      <Section id="grand-slams" title={GRAND_SLAMS_TITLE} count={`${grandSlams.length}`}>
        <Explain text={GRAND_SLAM_NOTE} />
        <DataTable
          fold={FOLD_NOUN.grandSlams}
          rows={grandSlams}
          rowKey={(row) => `${row.year}-${row.round}`}
          sort="year"
          direction="desc"
          page={60}
          columns={GRAND_SLAM_COLUMNS.map((column) => ({ ...column, ...GRAND_SLAM_APP[column.key] }))}
        />
      </Section>

      <Onward {...ONWARD.records({ driverWins })} />
    </>
  )
}
