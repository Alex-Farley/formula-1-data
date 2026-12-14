import { useState } from 'react'
import { Link } from 'react-router-dom'
import { DateText } from '../components/Dates.jsx'
import DataTable, { cell } from '../components/DataTable.jsx'
import LiveryMark from '../components/LiveryMark.jsx'
import { Onward, Page, Section } from '../components/Page.jsx'
import { Result } from '../components/States.jsx'
import { rows, useQueries } from '../data/useQuery.js'
import { number } from '../lib/format.js'
import { colourForEntry } from '../lib/liveries.js'
import { NAMES, SHARED, SPRINT } from '../lib/site.js'
import { UNFOLDED } from '../lib/table.js'
import { ONWARD, TRAIL } from '../lib/wayfinding.js'
import {
  NONE_TODAY,
  ON_THIS_DAY,
  ON_THIS_DAY_HEADING,
  ON_THIS_DAY_LEDE,
  WON_BY,
  YEAR_COLUMNS,
  YEAR_HEADING,
  onThisDay,
  readerToday,
} from '../queries/onthisday.js'

/**
 * The races of one day, as a list: each one's day, its name to its page,
 * and who won it. scripts/prerender.js writes the same list (dayListHtml).
 */
function DayList({ races }) {
  return (
    <ul className="on-this-day">
      {races.map((race) => (
        <li key={`${race.year}/${race.round}`}>
          <DateText iso={race.date_iso} />
          {' · '}
          <Link to={`/races/${race.year}/${race.round}`}>{race.gp_name}</Link>
          {race.winner ? (
            <>
              {WON_BY}
              {race.winner_id ? <Link to={`/drivers/${race.winner_id}`}>{race.winner}</Link> : race.winner}
              {race.co_winner_id ? (
                <>
                  {' '}
                  <span className="tag">{SHARED}</span>
                </>
              ) : null}
            </>
          ) : null}
        </li>
      ))}
    </ul>
  )
}

/**
 * Today's races, or the line saying there are none and the next day's
 * (queries/onthisday.js's onThisDay()). Home.jsx draws it too.
 */
export function TodayRaces({ races, today }) {
  const { rows: here, next } = onThisDay(races, today)
  if (here.length) return <DayList races={here} />
  if (!next.length) return null
  return (
    <>
      <p className="muted">{NONE_TODAY}</p>
      <DayList races={next} />
    </>
  )
}

/** The year table's cells as links, as /races draws the same three columns. */
const APP = {
  gp_name: {
    render: (name, row) => (
      <>
        <Link to={`/races/${row.year}/${row.round}`}>{name}</Link>
        {row.sprint ? ' ' : ''}
        {row.sprint ? <span className="tag">{SPRINT}</span> : null}
      </>
    ),
  },
  winner: {
    render: (name, row) =>
      row.winner_id ? (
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
    render: (name, row) => (
      <>
        <LiveryMark
          colour={colourForEntry({
            constructorId: row.constructor_id,
            country: row.constructor_country,
            year: row.year,
            team: name,
          })}
          year={row.year}
        />
        {row.constructor_id ? <Link to={`/constructors/${row.constructor_id}`}>{name}</Link> : cell(name)}
      </>
    ),
  },
}

const withRenders = (columns, renders) =>
  columns.map((column) => ({ ...column, ...(Object.hasOwn(renders, column.key) ? renders[column.key] : {}) }))

export default function OnThisDay() {
  const state = useQueries({ races: [ON_THIS_DAY] })
  const { headline, title } = NAMES.onThisDay()
  // The reader's day, read once and held: a page left open past midnight
  // keeps the day it was opened on, which is the day its reader asked about.
  const [today] = useState(() => readerToday(Date.now()))
  return (
    <Page title={headline} documentName={title} trail={TRAIL.onThisDay()} lede={ON_THIS_DAY_LEDE}>
      <Result state={state}>
        {(data) => {
          const races = rows(data, 'races')
          return (
            <>
              <Section title={ON_THIS_DAY_HEADING}>
                <TodayRaces races={races} today={today} />
              </Section>
              <Section title={YEAR_HEADING} count={`${number(races.length)} races`}>
                {/* The query's order, the calendar's days and then the
                    years, is the page's point, so the header does not sort. */}
                <DataTable
                  unfolded={UNFOLDED.reference}
                  rows={races}
                  rowKey={(row) => `${row.year}/${row.round}`}
                  sortable={false}
                  page={80}
                  columns={withRenders(YEAR_COLUMNS, APP)}
                />
              </Section>
              <Onward {...ONWARD.onThisDay()} />
            </>
          )
        }}
      </Result>
    </Page>
  )
}
