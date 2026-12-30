import { Fragment, useMemo } from 'react'
import { SEASON_SESSIONS, SESSION_COLUMNS, TIMETABLE_NOTE, nextSession, until } from '../queries/sessions.js'
import { Link, useParams } from 'react-router-dom'
import { Confidence, FigurePart, Fields, Note, Onward, Page, Section, Stats, Stepper } from '../components/Page.jsx'
import { Result } from '../components/States.jsx'
import DataTable, { cell } from '../components/DataTable.jsx'
import { AGREED_LABEL, agreedOn } from '../lib/crossChecked.js'
import { FOLD_NOUN, UNFOLDED } from '../lib/table.js'
import { Dated, RaceDates, TimeText } from '../components/Dates.jsx'
import { OutlineCard, OutlineStrip } from '../components/Outline.jsx'
import { outlineCredit, raceOutline, raceOutlineCaption } from '../lib/outline.js'
import { measured, odblCredit } from '../lib/trace.js'
import Figure from '../charts/Figure.jsx'
import LineChart from '../charts/LineChart.jsx'
import ReachChart from '../charts/ReachChart.jsx'
import { ClinchStrips } from '../charts/ClinchStrip.jsx'
import { rows, useQueries } from '../data/useQuery.js'
import { currentProgress } from '../data/client.js'
import { coverageYears, number, points } from '../lib/format.js'
import { colourForEntry } from '../lib/liveries.js'
import CalendarNote from '../components/CalendarNote.jsx'
import LiveryMark from '../components/LiveryMark.jsx'
import ValueBar from '../components/ValueBar.jsx'
import Photographs from '../components/Photographs.jsx'
import SeasonPlate from '../components/SeasonPlate.jsx'
import { EYEBROWS, LABELS, NAMES, NOT_YET_RUN, SPRINT } from '../lib/site.js'
import { SEASON_IMAGES } from '../queries/photographs.js'
import {
  CALENDAR,
  CALENDAR_COLUMNS,
  winningCar,
  CALENDAR_FOOTER,
  CONSTRUCTORS_FINAL_COLUMNS,
  CONTENDER_ENTRIES,
  DRIVERS_FINAL_COLUMNS,
  DRIVERS_FINAL_FOOTER,
  DRIVER_TEAMS,
  ENTRANTS,
  ENTRANT_CHASSIS,
  ENTRANT_COLUMNS,
  ENTRANT_ENGINES,
  ENTRANTS_FOOTER,
  CURRENT_GRID,
  FINAL,
  GRID,
  GRID_COLUMNS,
  GRID_FOOTER,
  GRID_HEADING,
  GRID_NOTE,
  NEIGHBOURS,
  NEXT_HEADING,
  NEXT_ROUND,
  NEXT_TRACE,
  NOT_RUN_STANDINGS,
  PLACES,
  REMAINING,
  SEASON,
  SEASON_SOURCES,
  STANDINGS,
  TITLE_RACE_COLUMNS,
  TIE_SOURCES,
  TITLE_SOURCES,
  WON_HERE,
  WON_HERE_COLUMNS,
  WON_HERE_HEADING,
  championPill,
  constructorsFooter,
  entrantNames,
  latestRound,
  nextLine,
  noConstructorsNote,
  pointsShare,
  seasonLede,
  seasonSources,
  standingsColour,
  standingsHeading,
  standingsLeader,
  stillRunning,
  teamsByDriver,
  REACH_HEADING,
  reachFigures,
  seasonAnswer,
  titleRaceFigure,
  titleStrip,
  seasonPlate,
  wonHereNote,
} from '../queries/season.js'

import { ONWARD, TRAIL, seasonSteps } from '../lib/wayfinding.js'
/*
 * The React renders for the columns queries/season.js defines — the links
 * and the tags; the router is the reason they live here. The words each cell
 * carries are the column's own `text`, which scripts/prerender.js prints too,
 * so the static tables are these.
 */
const calendarRenders = (year) => ({
  name_used: {
    render: (name, row) => (
      <>
        <Link to={`/races/${year}/${row.round}`}>{name}</Link>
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
      ) : row.winner_id && !String(name ?? '').includes(' / ') ? (
        <Link to={`/drivers/${row.winner_id}`}>{name}</Link>
      ) : (
        cell(name)
      ),
  },
  // A round still to come has no winning car to link to, and the Winner cell
  // beside it already says so: roundResult in lib/format.js (CD-37).
  winning_team: {
    render: (name, row) =>
      row.status !== 'completed' ? (
        ''
      ) : row.winning_team_id ? (
        <Link to={`/constructors/${row.winning_team_id}`}>{name}</Link>
      ) : (
        cell(winningCar(row))
      ),
  },
})

/*
 * The colour mark beside a name in the two standings tables: the team's
 * livery from 2010, the national racing colour before 1968, nothing between
 * (lib/liveries.js). A driver's mark is their last team of the season, from
 * DRIVER_TEAMS through standingsColour(), which scripts/prerender.js reads
 * too; the tooltip names every team where there was more than one.
 *
 * The same colour draws the bar beside each total, scaled to the leader's
 * (VD-110), and the champion's row carries championPill()'s words beside the
 * name. Both are queries/season.js's, so the static table draws them alike.
 */
/*
 * A standings position sorts on the number: `position_text` is the source's
 * own spelling, and "EX" for a driver excluded from the classification is not
 * a place between 9 and 10. A position nobody established is NULL and sinks
 * in both directions, as the query's ORDER BY sinks it.
 */
const POSITION_SORT = { position_text: { sort: (row) => row.position } }
const STANDINGS_OPENING = { key: 'position_text', direction: 'asc' }

const standingsRenders = (kind, rows, { year, teams, season, crowned }) => {
  const share = pointsShare(rows)
  return {
    ...POSITION_SORT,
    entity: {
      render: (name, row) => {
        const { colour, title } = standingsColour(kind, row, year, teams)
        const id = kind === 'drivers' ? row.driver_id : row.constructor_id
        const pill = championPill(kind, row, season, crowned)
        // A constructors' row can be a chassis-engine pair, and says which.
        const engine = kind === 'constructors' ? row.engine_id : null
        return (
          <>
            <LiveryMark colour={colour} title={title} year={year} />
            {id ? <Link to={`/${kind}/${id}`}>{name}</Link> : cell(name)}
            {engine ? ' ' : ''}
            {engine ? <span className="tag tag-id">{engine}</span> : null}
            {pill ? ' ' : ''}
            {pill ? <span className="pill pill-champion">{pill}</span> : null}
          </>
        )
      },
    },
    points: {
      render: (value, row) => (
        <ValueBar figure={points(value)} share={share(value)} colour={standingsColour(kind, row, year, teams).colour} />
      ),
    },
  }
}

/*
 * The grid: the driver links to their page, a seat that is not a race seat
 * says so, and the colour mark sits beside the team whose livery it is
 * (AF-04) - one mark to a row, where the drivers' standings has nowhere else
 * to put it.
 */
const gridRenders = (year) => ({
  driver: {
    render: (name, row) => (
      <>
        {row.driver_id ? <Link to={`/drivers/${row.driver_id}`}>{name}</Link> : cell(name)}
        {row.role && row.role !== 'race' ? ' ' : ''}
        {row.role && row.role !== 'race' ? <span className="tag">{row.role}</span> : null}
      </>
    ),
  },
  team: {
    render: (name, row) => {
      const colour = colourForEntry({
        constructorId: row.constructor_id,
        country: row.team_country,
        year,
        team: name,
      })
      return (
        <>
          <LiveryMark colour={colour} year={year} />
          {row.constructor_id ? <Link to={`/constructors/${row.constructor_id}`}>{name}</Link> : cell(name)}
        </>
      )
    },
  },
})

const ENTRANTS_APP = {
  constructor: {
    render: (name, row) =>
      row.constructor_id ? (
        <Link to={`/constructors/${row.constructor_id}`}>{name ?? row.constructor_id}</Link>
      ) : (
        cell(name ?? row.entrant_name)
      ),
  },
  // Every chassis has a page at /cars/<id>; the engines and tyres have none.
  chassis_names: {
    render: (names, row) =>
      row.chassis.length
        ? row.chassis.map((c, i) => (
            <Fragment key={c.id}>
              {i ? ', ' : ''}
              <Link to={`/cars/${c.id}`}>{c.name}</Link>
            </Fragment>
          ))
        : cell(names),
  },
}

const WON_HERE_APP = {
  year: { render: (year) => <Link to={`/seasons/${year}`}>{year}</Link> },
  name_used: { render: (name, row) => <Link to={`/races/${row.year}/${row.round}`}>{name}</Link> },
  winner: {
    render: (name, row) =>
      row.winner_id && !String(name ?? '').includes(' / ') ? <Link to={`/drivers/${row.winner_id}`}>{name}</Link> : cell(name),
  },
  constructor: {
    render: (name, row) => (row.constructor_id ? <Link to={`/constructors/${row.constructor_id}`}>{name}</Link> : cell(name)),
  },
}

const withRenders = (columns, renders) =>
  columns.map((column) => ({ ...column, ...(Object.hasOwn(renders, column.key) ? renders[column.key] : {}) }))

/**
 * Where the championship goes next (PD-49): the round, its outline, its
 * weekend, its trace where the overlay has one, and who won there before.
 * Every word is queries/season.js's and the static page prints the same;
 * the trace alone is the app's, because f1.db carries none and only the
 * browser merges f1-geometry.db in.
 */
function NextRound({ year, next, sessions, traces, wonHere }) {
  const line = nextLine(next)
  return (
    <>
      <Section title={NEXT_HEADING}>
        <p className="measure">
          {line.before}
          {line.dated && <RaceDates race={next} />}
          {line.colon}
          <Link to={`/races/${year}/${next.round}`}>{next.name_used}</Link>
          {next.sprint ? ' ' : ''}
          {next.sprint ? <span className="tag">{SPRINT}</span> : null}
          {line.at}
          {next.circuit_id && next.circuit ? <Link to={`/circuits/${next.circuit_id}`}>{next.circuit}</Link> : line.circuit}
          {line.after}
        </p>
        {/* The race page's own arrangement: the weekend, and the outline
            beside it at a fixed width, below it on a phone. */}
        <div className={next.outline ? 'with-outline' : undefined}>
          <div>
            {sessions.length > 0 ? (
              <DataTable
                rows={sessions}
                rowKey={(row) => row.kind}
                sortable={false}
                columns={SESSION_COLUMNS}
                footer={TIMETABLE_NOTE}
              />
            ) : null}
          </div>
          {next.outline ? (
            <OutlineCard
              path={next.outline}
              circuit={next.circuit}
              layoutId={next.f1db_layout_id}
              caption={raceOutlineCaption(next)}
              credit={outlineCredit(raceOutline(next))}
            />
          ) : null}
        </div>
        {traces
          .filter((geometry) => measured(geometry))
          .map((geometry) => (
            <p className="faint" key={`${geometry.circuit_id}-${geometry.layout_key ?? ''}`}>
              Traced from OpenStreetMap: {measured(geometry)}. {odblCredit(geometry.licence)}
            </p>
          ))}
      </Section>

      <Section title={WON_HERE_HEADING} note={wonHereNote(next, wonHere)}>
        {wonHere.length > 0 && (
          <DataTable
            rows={wonHere}
            rowKey={(row) => `${row.year}-${row.round}`}
            sortable={false}
            columns={withRenders(WON_HERE_COLUMNS, WON_HERE_APP)}
          />
        )}
      </Section>
    </>
  )
}

export default function Season() {
  const { year } = useParams()
  const state = useQueries({
    season: [SEASON, [Number(year)]],
    calendar: [CALENDAR, [Number(year)]],
    standings: [STANDINGS, [Number(year)]],
    contenderEntries: [CONTENDER_ENTRIES, [Number(year)]],
    final: [FINAL, [Number(year)]],
    entrants: [ENTRANTS, [Number(year)]],
    entrantChassis: [ENTRANT_CHASSIS, [Number(year)]],
    entrantEngines: [ENTRANT_ENGINES, [Number(year)]],
    neighbours: [NEIGHBOURS, [Number(year)]],
    grid: [GRID, [Number(year)]],
    currentGrid: [CURRENT_GRID, [Number(year)]],
    sessions: [SEASON_SESSIONS, [Number(year)]],
    teams: [DRIVER_TEAMS, [Number(year)]],
    images: [SEASON_IMAGES, [Number(year)]],
    remaining: [REMAINING, [Number(year)]],
    places: [PLACES, [Number(year)]],
    next: [NEXT_ROUND, [Number(year)]],
    wonHere: [WON_HERE, [Number(year)]],
    nextTrace: [NEXT_TRACE, [Number(year)]],
    sources: [SEASON_SOURCES, [Number(year)]],
    titleSources: [TITLE_SOURCES],
    tieSources: [TIE_SOURCES, [Number(year)]],
  })

  return (
    <Result state={state} context={`Season ${year} could not be read`}>
      {(data) => {
        const season = data.season.rows[0]
        if (!season) {
          const held = coverageYears(currentProgress().manifest?.coverage)
          return (
            <Page title={`No season ${year}`} cite={false} trail={TRAIL.missing('/seasons', 'Seasons')}>
              <p className="muted">
                {held
                  ? `The championship register runs from ${held.from} to ${held.to}.`
                  : `The championship register holds no season ${year}.`}
              </p>
            </Page>
          )
        }
        return <SeasonBody year={Number(year)} season={season} data={data} />
      }}
    </Result>
  )
}

function SeasonBody({ year, season, data }) {
  const calendar = rows(data, 'calendar')
  const standings = rows(data, 'standings')
  const final = rows(data, 'final')
  const entrants = useMemo(
    () => entrantNames(rows(data, 'entrants'), rows(data, 'entrantChassis'), rows(data, 'entrantEngines')),
    [data],
  )
  const currentGrid = rows(data, 'currentGrid')
  const neighbours = data.neighbours.rows[0] ?? {}
  const grid = data.grid.rows[0] ?? null
  const teams = useMemo(() => teamsByDriver(rows(data, 'teams')), [data])
  const now = Date.now()
  const upcoming = nextSession(data.sessions.rows, now)
  const next = data.next.rows[0] ?? null

  const driversFinal = useMemo(() => final.filter((r) => r.table_type === 'drivers'), [final])
  const constructorsFinal = useMemo(() => final.filter((r) => r.table_type === 'constructors'), [final])
  // Two different questions (IA-17). `live`: is there a round still to run?
  // It decides whether the headings below call the tables final - a title can
  // be settled with three rounds to go, and those tables are not final until
  // the last of them has run. `running`: are these tables still a leader's,
  // because there is no champion yet or there are rounds to run? It decides
  // whether the strip counts a gap or gives the final figures, and whether
  // there is a title left to answer for (LV-15).
  const live = stillRunning(calendar)
  const running = (!season.drivers_champion || live) && driversFinal.length >= 2
  const after = latestRound(standings)
  const [lead, second] = driversFinal
  const teamLead = constructorsFinal[0] ?? null

  // The title race, worked out in queries/season.js so the static page
  // draws the same lines (VD-73), and the same finding and notes (VD-121).
  const race = useMemo(
    () =>
      titleRaceFigure({
        year,
        live,
        drivers: driversFinal,
        standings,
        teams,
        remaining: data.remaining.rows[0] ?? null,
        rounds: calendar,
        entries: rows(data, 'contenderEntries'),
        champion: season.drivers_champion,
        places: rows(data, 'places'),
      }),
    [year, live, driversFinal, standings, teams, data, calendar, season],
  )

  const run = calendar.filter((r) => r.status === 'completed').length
  // A third state beside `running` and a concluded season: the calendar is
  // out and nobody has raced it. Its champion slots are not unknown, they are
  // not yet run, and IA-17 is the rule that they must not read the same.
  const notRun = run === 0
  const ambiguous = constructorsFinal.some((r) => r.engine_id)
  // Why there is no constructors' table, where there is none: the 1950-1957
  // sentence, or the one a season nobody has raced needs (CD-32).
  const noConstructors = noConstructorsNote(year, notRun)

  // The September question, answered from the standings, the calendar and the
  // season's own scoring rule (PD-28), for each title not yet on the record;
  // one that is says so instead (LV-15). queries/season.js decides where the
  // arithmetic will not carry.
  const answer = running
    ? seasonAnswer({
        season,
        rounds: calendar,
        standings,
        drivers: driversFinal,
        constructors: constructorsFinal,
        remaining: data.remaining.rows[0] ?? null,
        afterRound: after,
        built: currentProgress().manifest?.built,
        year,
        places: rows(data, 'places'),
      })
    : null
  // The same answer drawn (AF-132): each title's contenders against the
  // leader's total, from queries/season.js, which the static page draws too.
  const reach = useMemo(() => reachFigures(answer, year, teams), [answer, year, teams])

  // The page leads with the answer (VD-90): who can still win opens the
  // lede, ahead of the season's own note, and what it was worked out from
  // follows directly under the tiles.
  const opening = seasonLede(season.notes, answer?.who)

  // The one hourly-changing fact on the page, as a tile among the others
  // rather than a paragraph beneath them (IA-17). Only a browser knows how
  // long until it starts, so the static page carries no such tile; the race
  // page has the whole timetable on the circuit's clock and in UTC.
  const nextTile = upcoming
    ? {
        label: 'Next session',
        kind: 'name',
        value: upcoming.name,
        href: `races/${year}/${upcoming.round}`,
        // The start in the reader's form, in a <time> holding the instant (CD-59).
        note: (
          <>
            {upcoming.name_used}, <TimeText iso={upcoming.start_utc} zone={upcoming.zone} /> at the circuit,{' '}
            {until(upcoming.start_utc, now)}
          </>
        ),
      }
    : null

  /*
   * What leads (PD-58): who can still win, in the lede (VD-90), the tiles,
   * the title race, then what it came to.
   * A season with a round still to run reads the next round and its
   * calendar before standings that are not final yet; a concluded one
   * reads who won first and the calendar after. Then the grid, the
   * entrants and the photographs (VD-83). scripts/prerender.js keeps this
   * order.
   */
  const calendarSection = (
    <Section title="The calendar" count={`${calendar.length} rounds`}>
      {/* The season as a strip of outlines — run, next, to come — above
          the table that carries the facts (AF-03, PD-28). */}
      <OutlineStrip year={year} calendar={calendar} />
      <DataTable
        unfolded={UNFOLDED.subject}
        rows={calendar}
        rowKey={(row) => row.round}
        sortable={false}
        columns={withRenders(CALENDAR_COLUMNS, calendarRenders(year))}
        footer={CALENDAR_FOOTER}
      />
      {/* A round still to run is one a reader can put in their week (SD-28). */}
      {calendar.some((row) => row.status === 'scheduled') && <CalendarNote follows />}
    </Section>
  )
  // What the standings rows are drawn from beside their figures: the colours,
  // and the champion's pill, which names the round a title was clinched at
  // only where the answer above worked it out (LV-15).
  const marking = { year, teams, season, crowned: answer?.crowned }
  // One table above the other, each the full width, as the static page has
  // always drawn them: a total's bar needs the room (VD-110), and a table
  // never sits beside a column that clips it (docs/design-system.md, *Table*).
  const standingsSection = (
    <>
      <Section title={standingsHeading("Drivers'", live, after)} count={`${driversFinal.length} drivers`}>
        <DataTable
          unfolded={UNFOLDED.subject}
          rows={driversFinal}
          rowKey={(row) => row.driver_id ?? row.entity}
          sortable
          opening={STANDINGS_OPENING}
          page={40}
          leader={standingsLeader}
          columns={withRenders(DRIVERS_FINAL_COLUMNS, standingsRenders('drivers', driversFinal, marking))}
          footer={DRIVERS_FINAL_FOOTER}
          // "No rows here." is true of a season nobody has raced and says
          // nothing about it; the reason is the whole of what the page has
          // (CD-32). Both renderers print this string.
          empty={notRun ? NOT_RUN_STANDINGS : undefined}
        />
      </Section>

      <Section title={standingsHeading("Constructors'", live, after)} count={`${constructorsFinal.length} constructors`}>
        {constructorsFinal.length === 0 ? (
          <Note>
            <strong>{noConstructors.head}</strong> {noConstructors.body}
          </Note>
        ) : (
          <DataTable
            unfolded={UNFOLDED.subject}
            rows={constructorsFinal}
            rowKey={(row) => row.id}
            sortable
            opening={STANDINGS_OPENING}
            page={40}
            leader={standingsLeader}
            columns={withRenders(CONSTRUCTORS_FINAL_COLUMNS, standingsRenders('constructors', constructorsFinal, marking))}
            footer={constructorsFooter(ambiguous)}
          />
        )}
      </Section>
    </>
  )

  return (
    // The eyebrow used to be left off: the h1 is "2026 FIA Formula One World
    // Championship" rather than the bare year (PD-40), so a bare "Season"
    // above it restated the heading it was there to explain. It now carries
    // the type and the fact that identifies the season, as every entity
    // page's does (VD-81): "Season · 24 rounds, 16 run".
    <Page
      eyebrow={EYEBROWS.season(season.rounds, run)}
      title={NAMES.season(year).headline}
      documentName={NAMES.season(year).title}
      trail={TRAIL.season(year)}
      lede={opening}
      sources={seasonSources(rows(data, 'sources'), rows(data, 'titleSources'), {
        answer,
        remaining: data.remaining.rows[0] ?? null,
        tie: rows(data, 'tieSources'),
      })}
      aside={
        <Stepper {...seasonSteps(neighbours)} />
      }
    >
      <Section>
        {/* The strip is queries/season.js's, which the static page draws
            too (VD-49); the next session's tile is the browser's alone. */}
        {/* A concluded season opens on its champion (VD-104 (c)); the strip
            under it then leaves out the two tiles the plate states. */}
        <SeasonPlate plate={seasonPlate({ season, year, running })} />
        <Stats items={[...titleStrip({ season, year, running, run, notRun, lead, second, teamLead }), nextTile]} />
        {answer?.basis && (
          <p className="note follows">
            <Dated>{answer.basis}</Dated>
          </p>
        )}
        {/* v_season_grid returns NULL, not 0, for a season nobody has entered
            yet - so the sentence is absent rather than counting nobody. */}
        {grid && grid.drivers !== null && (
          <p className="note follows">
            The grid: {number(grid.drivers)} drivers, {number(grid.constructors)} constructors and{' '}
            {number(grid.engine_manufacturers)} engine makers, counted from the entries — a driver
            entered for one race counts once, whether or not they started.
          </p>
        )}
      </Section>

      {race && (
        <Section lead title={race.heading}>
          <Figure
            lead
            note={race.note}
            finding={race.finding}
            kicker={race.kicker}
            annotations={race.annotations}
            table={{ rows: race.rows, columns: TITLE_RACE_COLUMNS }}
          >
            <LineChart
              series={race.series}
              format={race.format}
              formatX={race.formatX}
              height={race.height}
              label={race.label}
              xMax={race.xMax}
              marks={race.marks}
              bands={race.bands}
            />
          </Figure>
        </Section>
      )}

      {reach.length > 0 && (
        <Section title={REACH_HEADING}>
          {/* Two figures in one section, each named by an h3 of its own,
              which names its table too (AX-28). */}
          <div className="split">
            {reach.map((figure) => (
              <FigurePart key={figure.kind} title={figure.title}>
                <Figure note={figure.note} table={{ rows: figure.rows, columns: figure.columns }}>
                  <ReachChart data={figure.data} lead={figure.lead} label={figure.label} />
                </Figure>
              </FigurePart>
            ))}
          </div>
          {/* Which finishes at the next round would settle the drivers'
              title (AF-138), from queries/season.js, which the static page
              draws too. */}
          <ClinchStrips clinch={answer?.clinch} />
        </Section>
      )}

      {next && (
        <NextRound
          year={year}
          next={next}
          sessions={data.sessions.rows.filter((row) => row.round === next.round)}
          traces={rows(data, 'nextTrace')}
          wonHere={rows(data, 'wonHere')}
        />
      )}

      {live ? (
        <>
          {calendarSection}
          {standingsSection}
        </>
      ) : (
        <>
          {standingsSection}
          {calendarSection}
        </>
      )}

      {/* Who is in the cars this season (PD-38). Only a season with a
          declared entry list has one, so the section is absent rather than
          empty on the 76 whose rows are F1DB's record of who entered
          (CURRENT_GRID says why). */}
      {currentGrid.length > 0 && (
        <Section title={GRID_HEADING} count={`${currentGrid.length} drivers`} note={GRID_NOTE}>
          {/* No opening sort, as with the entrants below: the query's ORDER BY
              is the order the table opens in, and the static page prints the
              rows as they come. */}
          <DataTable
            unfolded={UNFOLDED.subject}
            rows={currentGrid}
            rowKey={(row) => row.id}
            sortable
            columns={withRenders(GRID_COLUMNS, gridRenders(year))}
            footer={GRID_FOOTER}
          />
        </Section>
      )}

      <Section title="Who entered" count={`${entrants.length} entrants`}>
        {/* No opening sort: the query's ORDER BY is the order the table opens
            in, and the static page prints the rows as they come. The header
            says so without re-sorting them. */}
        <DataTable
          fold={FOLD_NOUN.entrants}
          rows={entrants}
          rowKey={(row) => row.id}
          sortable
          opening={{ key: 'constructor', direction: 'asc' }}
          columns={withRenders(ENTRANT_COLUMNS, ENTRANTS_APP)}
          footer={ENTRANTS_FOOTER}
        />
      </Section>

      {/* The cars of the year, what they won first (VD-33), after the page's
          own sections and before where they come from, as on every page
          type (VD-83): the strip used to stand between the tiles and the
          chart (PD-58), and then between the calendar and the entrants. A
          season that has not run yet has no entries and so no strip, which
          is right: the photographs are of cars that raced. */}
      <Photographs images={rows(data, 'images')} subjects />

      <Section title={LABELS.provenance}>
        <Fields
          items={[
            { label: 'Engine formula', value: season.engine_formula },
            { label: 'Tyre suppliers', value: season.tyre_suppliers },
            {
              label: 'Confidence',
              value: <Confidence value={season.confidence} />,
            },
            { label: AGREED_LABEL, value: agreedOn('seasons', season.cross_checked) },
            {
              label: 'Source',
              value: season.source ? (
                <a href={season.source} target="_blank" rel="noreferrer noopener">
                  {season.source}
                </a>
              ) : null,
            },
          ]}
        />
      </Section>

      <Onward {...ONWARD.season({ season, year, neighbours })} />
    </Page>
  )
}
