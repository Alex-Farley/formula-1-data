import { useMemo } from 'react'
import { Link, useParams } from 'react-router-dom'
import EntryNoteMark from '../components/EntryNoteMark.jsx'
import LiveryMark from '../components/LiveryMark.jsx'
import LiveryScheme from '../components/LiveryScheme.jsx'
import CommonsImage from '../components/CommonsImage.jsx'
import { Confidence, Fields, Note, Onward, Page, Section, Stats } from '../components/Page.jsx'
import { Result } from '../components/States.jsx'
import DataTable, { cell } from '../components/DataTable.jsx'
import { DateText, Dated } from '../components/Dates.jsx'
import Explain from '../components/Explain.jsx'
import Disagreement, { DRIVER_DISAGREEMENTS } from '../components/Disagreement.jsx'
import Figure from '../charts/Figure.jsx'
import DotPlot from '../charts/DotPlot.jsx'
import FaceOffs from '../charts/FaceOff.jsx'
import { ByRoundSpark } from '../charts/Spark.jsx'
import { byRoundText } from '../charts/spark.js'
import { rows, useQueries } from '../data/useQuery.js'
import { FIGHT_QUERIES, currentTitle, fightCitation, fightLine, mergeSources } from '../queries/season.js'
import { AGREED_LABEL, agreedOn } from '../lib/crossChecked.js'
import { PORTRAIT_WIDTH, canShow } from '../lib/commons.js'
import { EMPTY, missing, points as fmtPoints, result } from '../lib/format.js'
import { EYEBROWS, ENTRIES_NOTE, LABELS, NAMES } from '../lib/site.js'
import { FOLD_NOUN } from '../lib/table.js'
import { carName } from '../queries/race.js'
import { colourForEntry, colourSource, driverBandNote, lastTeamColour } from '../lib/liveries.js'
import {
  BY_SEASON,
  DERIVED,
  DRIVER,
  DRIVER_CONSTRUCTORS,
  DRIVER_SOURCES,
  ENTRY_COLUMNS,
  RESULTS,
  entriesFooter,
  SEASON_COLUMNS,
  SEASONS_FOOTER,
  SEASON_TEAMS,
  STANDINGS,
  TEAM_MATES,
  TITLE_RUNNERS_UP,
  WINS_AT,
  TEAM_MATE_COLUMNS,
  THIS_SEASON,
  THIS_SEASON_COLUMNS,
  lede,
  DRIVER_PRACTICE,
  PRACTICE_ONLY_NOTICE,
  PRACTICE_SESSION_COLUMNS,
  practiceCount,
  pointsDiffer,
  pointsNote,
  record,
  seasonRows,
  careerStrip,
  teamsBySeason,
  roundsRun,
  FINISHES_COLUMNS,
  FINISHES_HEADING,
  PORTRAIT,
  portraitAlt,
  finishesFigure,
  thisSeasonFigureNote,
  thisSeasonFooter,
  thisSeasonHeading,
  thisSeasonLine,
  teamMateCount,
  teamMatesFooter,
  faceOffs,
} from '../queries/driver.js'
import { comparePath, compareWith } from '../queries/compare.js'

import { ONWARD, TRAIL, lastTeamOf } from '../lib/wayfinding.js'
import SearchKey from '../components/SearchKey.jsx'
import { WonAt } from '../components/Outline.jsx'
import { WON_AT_HEADING, wonAt, wonAtCount } from '../lib/outline.js'
/**
 * What only the app adds to the shared column lists: links, the sort key
 * behind a text column, and the markup a result wears. Everything a cell
 * SAYS is in queries/driver.js, read by scripts/prerender.js too.
 *
 * The colour marks (AF-47): a constructor is a first-class attribute of both
 * tables' rows, so each row wears one mark beside the constructor it names.
 * "Season by season" can name two; its mark is the team the season finished
 * with and the tooltip names the others, exactly as the season standings do
 * (lib/liveries.js lastTeamColour). The text is BY_SEASON's, unchanged.
 */
/**
 * The championship chart's table, as queries/driver.js lists it, with the
 * cell's markup. `render` and the column's `text` must agree: the fallback
 * to `position` is the whole point of the cell, and a column whose render
 * holds a fallback its `text` does not is a column that reads one way on the
 * page and another in the file a reader takes away (IX-26).
 */
const finishesColumns = FINISHES_COLUMNS.map((column) =>
  column.key === 'position_text' ? { ...column, render: (v, row) => cell(v ?? row.position) } : column,
)

const seasonApp = (teams) => ({
  year: { render: (year) => <Link to={`/seasons/${year}`}>{year}</Link> },
  teams: {
    render: (names, row) => {
      const { colour, title } = lastTeamColour(teams.get(row.year), row.year)
      return (
        <>
          <LiveryMark colour={colour} title={title} year={row.year} />
          {cell(names)}
        </>
      )
    },
  },
  championship_text: { sort: (row) => row.championship },
  by_round: { render: (value, row) => <ByRoundSpark value={value} rounds={row.rounds} label={byRoundText(value)} /> },
})

/* A practice session's row: the season and the weekend link as an entry's
   do, and the team by name - no livery, since a Friday run is not a race
   the livery record covers. */
const PRACTICE_APP = {
  year: { render: (year) => <Link to={`/seasons/${year}`}>{year}</Link> },
  name_used: { render: (name, row) => <Link to={`/races/${row.year}/${row.round}`}>{name}</Link> },
  constructor: {
    render: (name, row) => (row.constructor_id ? <Link to={`/constructors/${row.constructor_id}`}>{name}</Link> : name),
  },
}

const ENTRY_APP = {
  year: { render: (year) => <Link to={`/seasons/${year}`}>{year}</Link> },
  name_used: {
    render: (name, row) => (
      <>
        <Link to={`/races/${row.year}/${row.round}`}>{name}</Link>
        <EntryNoteMark row={row} />
      </>
    ),
  },
  constructor: {
    // Sorts on what the cell says, so an Indianapolis 500's car is not a NULL (AF-68).
    sort: (row) => carName(row),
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
        {row.constructor_id ? <Link to={`/constructors/${row.constructor_id}`}>{name}</Link> : cell(carName(row))}
      </>
    ),
  },
  chassis: {
    render: (name, row) =>
      row.chassis_id ? <Link to={`/cars/${row.chassis_id}`}>{name ?? row.chassis_id}</Link> : cell(name),
  },
  grid_text: { sort: (row) => row.grid },
  position_text: {
    sort: (row) => row.finish_position,
    render: (_, row) => {
      const value = result(row)
      return missing(row.finish_position) ? <span className="tag tag-dnf">{value}</span> : <b>{value}</b>
    },
  },
}

/**
 * What the app adds to the Team-mates table (PD-43): the links, the entry
 * table's livery mark beside the constructor - the rows carry the same three
 * keys it reads - and, for each head-to-head column, a sort on the margin
 * rather than on the first figure, so "14–2" sorts above "15–9". A row whose
 * qualifying is not established sorts last, as its em dash says.
 */
const margin = (ahead, behind) => (row) => row[ahead] - row[behind]
const TEAM_MATE_APP = {
  year: ENTRY_APP.year,
  mate: { render: (name, row) => <Link to={`/drivers/${row.mate_id}`}>{name}</Link> },
  constructor: ENTRY_APP.constructor,
  qualified_ahead: {
    sort: (row) => (row.both_qualified ? margin('qualified_ahead', 'qualified_behind')(row) : null),
  },
  finished_ahead: { sort: margin('finished_ahead', 'finished_behind') },
  points: { sort: margin('points', 'mate_points') },
}
const teamMateColumns = TEAM_MATE_COLUMNS.map((column) => ({ ...column, ...TEAM_MATE_APP[column.key] }))

/**
 * The season being run, a dot per round (PD-49): where the driver finished,
 * P1 at the top, across the whole calendar, so the rounds still to come are
 * the space to the right. The words above it and the table under it are
 * queries/driver.js's, which scripts/prerender.js prints too. It follows the
 * career chart; the strip under the lede carries the season as one tile
 * (PD-59).
 */
function ThisSeason({ name, rows: calendar, standings }) {
  const season = calendar[0].season
  const standing = standings.find((s) => s.year === season) ?? null
  const run = roundsRun(calendar)
  const footer = thisSeasonFooter(calendar, standing)
  // Each dot in the team that weekend (AF-47), hollow where the record holds
  // no colour for it, and plainly neutral only where no dot has one - the
  // championship chart's rule (AF-55), for the same reasons.
  const dots = calendar.map((row) => ({
    row,
    colour: row.entry_id
      ? colourForEntry({ constructorId: row.constructor_id, country: row.constructor_country, year: season, team: row.constructor })
      : null,
  }))
  const placed = dots.filter((d) => typeof d.row.finish_position === 'number')
  const toCome = calendar.some((row) => row.status !== 'completed')
  const inColour = placed.some((d) => d.colour)
  const mixed = inColour && !placed.every((d) => d.colour)

  return (
    <Section title={thisSeasonHeading(calendar)} note={thisSeasonLine(calendar, standings)}>
      <Figure
        note={thisSeasonFigureNote(toCome, inColour ? colourSource(placed.map((d) => d.colour)) : null, mixed)}
        // The footer is the table's source line, so it goes in the band of
        // the numbers, as the static page prints it under its table (VD-86).
        table={{
          rows: run,
          columns: THIS_SEASON_COLUMNS.map((column) => ({ ...column, ...THIS_SEASON_APP[column.key] })),
          footer,
        }}
      >
        <DotPlot
          data={dots.map(({ row, colour }) => ({
            x: row.round,
            y: row.finish_position,
            label: `R${row.round} ${row.name_used}`,
            colour: inColour ? colour : null,
            hollow: inColour && !colour,
            mark: row.finish_position === 1,
            // No points clause where the entry carries none. A finish outside
            // the points holds 0 and says so (DA-08); NULL is a figure nobody
            // established, and "— points" would claim a gap.
            note: `P${row.finish_position}${
              row.points === null || row.points === undefined
                ? ''
                : ` · ${fmtPoints(row.points)} ${row.points === 1 ? 'point' : 'points'}`
            }${row.constructor ? ` · ${row.constructor}` : ''}`,
          }))}
          yMax={Math.max(10, ...placed.map((d) => d.row.finish_position))}
          format={(v) => `P${Math.round(v)}`}
          formatX={(v) => `R${Math.round(v)}`}
          height={180}
          label={`Finishing position in each round of ${season} for ${name}`}
        />
      </Figure>
    </Section>
  )
}

/** The links the season table's cells carry in the app; the words are THIS_SEASON_COLUMNS'. */
const THIS_SEASON_APP = {
  name_used: { render: (name, row) => <Link to={`/races/${row.season}/${row.round}`}>{name}</Link> },
  constructor: {
    render: (name, row) =>
      row.entry_id && row.constructor_id ? (
        <Link to={`/constructors/${row.constructor_id}`}>{name}</Link>
      ) : (
        THIS_SEASON_COLUMNS.find((c) => c.key === 'constructor').text(name, row)
      ),
  },
}

export default function Driver() {
  const { id } = useParams()
  const state = useQueries({
    driver: [DRIVER, [id]],
    derived: [DERIVED, [id]],
    bySeason: [BY_SEASON, [id]],
    standings: [STANDINGS, [id]],
    results: [RESULTS, [id]],
    constructors: [DRIVER_CONSTRUCTORS, [id]],
    seasonTeams: [SEASON_TEAMS, [id]],
    disagreements: [DRIVER_DISAGREEMENTS, [id]],
    thisSeason: [THIS_SEASON, [id]],
    teamMates: [TEAM_MATES, [id, null]],
    winsAt: [WINS_AT, [id]],
    runnersUp: [TITLE_RUNNERS_UP, [id]],
    sources: [DRIVER_SOURCES, [id]],
    practice: [DRIVER_PRACTICE, [id]],
    portrait: [PORTRAIT, [id]],
    // AF-132: where a contender stands in the title fight being run.
    ...FIGHT_QUERIES,
  })

  return (
    <Result state={state} context="That driver could not be read">
      {(data) => {
        const driver = data.driver.rows[0]
        if (!driver) {
          return (
            <Page title="No such driver" cite={false} trail={TRAIL.missing('/drivers', 'Drivers')}>
              <p className="muted">Nothing in the register has the id “{id}”.</p>
              <p>
                Press <SearchKey /> to search every driver by name, or{' '}
                <Link to="/drivers">browse the register</Link>.
              </p>
            </Page>
          )
        }
        return <DriverBody driver={driver} data={data} />
      }}
    </Result>
  )
}

function DriverBody({ driver, data }) {
  const derived = data.derived.rows[0] ?? {}
  const bySeason = rows(data, 'bySeason')
  const standings = useMemo(
    () => rows(data, 'standings'),
    [data],
  )
  const results = rows(data, 'results')
  // The opening sentence (PD-16). `notes` is the override and 699 of the 862
  // rows have none; lede() writes those from the race records, in
  // queries/driver.js so scripts/prerender.js writes the same sentence rather
  // than a second reading of it.
  const constructors = useMemo(() => rows(data, 'constructors').map((c) => c.name), [data])

  // The team a reader is most likely to want next is the one they drove for
  // last — the same pick the onward band makes, from lib/wayfinding.js.
  const lastTeam = lastTeamOf(results)
  // The stripe in the header: the colour of the team the driver raced for
  // last, in the season they last raced for it - the livery from 2010, the
  // national convention before 1968, nothing between (AF-04). RESULTS is
  // newest first, so the first row with a constructor is that team.
  const teamColour = lastTeam
    ? colourForEntry({
        constructorId: lastTeam.constructor_id,
        country: lastTeam.constructor_country,
        year: lastTeam.year,
        team: lastTeam.constructor,
      })
    : null
  const seasons = useMemo(() => seasonRows(bySeason, standings), [bySeason, standings])
  const teams = useMemo(() => teamsBySeason(rows(data, 'seasonTeams')), [data])
  // The championship chart, worked out in queries/driver.js so the static
  // page draws the same dots (VD-73), and the same line, finding and notes
  // (VD-124).
  const career = useMemo(
    () => finishesFigure(driver, standings, teams, bySeason, { wins: rows(data, 'winsAt'), runnersUp: rows(data, 'runnersUp') }),
    [driver, standings, teams, bySeason, data],
  )
  const seasonColumns = useMemo(() => {
    const app = seasonApp(teams)
    return SEASON_COLUMNS.map((column) => ({ ...column, ...app[column.key] }))
  }, [teams])
  const differ = pointsDiffer(driver, derived)
  const thisSeason = rows(data, 'thisSeason')
  const teamMates = rows(data, 'teamMates')
  // The face-off over the table (VD-122), from the table's own rows.
  const faceOff = useMemo(() => faceOffs(driver.full_name, teamMates), [driver.full_name, teamMates])
  const wonAtHere = useMemo(() => wonAt(rows(data, 'winsAt')), [data])
  // A Friday driver's whole record is the practice sheets (LV-03).
  const practiceOnly = driver.practice_only === 1
  const practice = rows(data, 'practice')
  // Where this driver stands in the title fight of the season being run
  // (AF-132): queries/season.js's line, which the static page prints too.
  const title = currentTitle((key) => rows(data, key))
  // The portrait beside the heading (PD-18), or nothing at all: most of the
  // register has none, and the page is drawn as it was without one.
  const portrait = rows(data, 'portrait').find(canShow) ?? null
  const fight = practiceOnly ? null : fightLine(title, 'drivers', driver.id)

  return (
    <Page
      eyebrow={EYEBROWS.driver(driver.nationality, driver.born)}
      title={NAMES.driver(driver.full_name).headline}
      trail={TRAIL.driver(driver.id, driver.full_name)}
      lede={lede(driver, derived, constructors, practice)}
      sources={
        fight
          ? mergeSources(rows(data, 'sources'), fightCitation((key) => rows(data, key), title, 'drivers', driver.id))
          : rows(data, 'sources')
      }
      aside={
        <>
          <LiveryScheme colour={teamColour} note={driverBandNote(lastTeam, teamColour)} />
          {portrait && (
            <div className="page-photo page-portrait">
              {/* No `unchecked` mark: it says the file's name does not name
                  the subject, and here Commons' own filing does. */}
              <CommonsImage
                image={portrait}
                width={PORTRAIT_WIDTH}
                alt={portraitAlt(driver.full_name)}
                showCheck={false}
              />
            </div>
          )}
        </>
      }
    >
      {practiceOnly && (
        <Note>
          <strong>{PRACTICE_ONLY_NOTICE.head}</strong> {PRACTICE_ONLY_NOTICE.body}
        </Note>
      )}

      {/* The career strip straight under the lede, on every driver's page:
          the season being run is its last tile, and its own section follows
          the career chart (PD-59). */}
      {!practiceOnly && (
        <Section>
          <Stats items={careerStrip(driver, derived, thisSeason, standings)} />
          {fight && <p className="note follows">{fight}</p>}
        </Section>
      )}

      {practiceOnly && practice.length > 0 && (
        <Section title="Practice sessions" count={practiceCount(practice)}>
          <DataTable
            rows={practice}
            fold={FOLD_NOUN.practice}
            rowKey={(row) => row.id}
            sortable
            sort="year"
            direction="desc"
            page={100}
            columns={PRACTICE_SESSION_COLUMNS.map((column) => ({ ...column, ...PRACTICE_APP[column.key] }))}
          />
        </Section>
      )}

      {career && (
        <Section lead title={FINISHES_HEADING}>
          <Figure
            lead
            note={career.note}
            finding={career.finding}
            kicker={career.kicker}
            annotations={career.annotations}
            table={{ rows: career.rows, columns: finishesColumns }}
          >
            <DotPlot
              data={career.data}
              yMax={career.yMax}
              format={career.format}
              formatX={career.formatX}
              formatXShort={career.formatXShort}
              everyX={career.everyX}
              line={career.line}
              yTickValues={career.yTickValues}
              marks={career.marks}
              xDomain={career.xDomain}
              height={career.height}
              label={career.label}
            />
          </Figure>
        </Section>
      )}

      {/* A driver of the season being run has it round by round under the
          career chart (PD-49, placed by PD-59). Absent for every other
          driver: no rows, no section. */}
      {thisSeason.length > 0 && (
        <ThisSeason name={driver.full_name} rows={thisSeason} standings={standings} />
      )}

      {/* The circuits won at, as small multiples (VD-104 (b)), after the
          career and before the tables: a driver who never won has no
          section, as it has no cards. */}
      {wonAtHere.length > 0 && (
        <Section title={WON_AT_HEADING} count={wonAtCount(wonAtHere)}>
          <WonAt name={driver.full_name} circuits={wonAtHere} />
        </Section>
      )}

      {!practiceOnly && (
        <Section title="Season by season" count={`${seasons.length} seasons`}>
          <DataTable
            rows={seasons}
            fold={FOLD_NOUN.seasons}
            rowKey={(row) => row.year}
            sortable
            sort="year"
            direction="desc"
            columns={seasonColumns}
            footer={SEASONS_FOOTER}
          />
        </Section>
      )}

      {/* A career with no team-mate on the record - 132 of the 862 - has
          no section, as it has no rows (PD-43). */}
      {teamMates.length > 0 && (
        <Section title="Team-mates" count={teamMateCount(teamMates)}>
          {/* Keyed by the driver: an opened disclosure (VD-130) is that page's, not the next one's. */}
          <FaceOffs key={driver.id} faceOff={faceOff} />
          <DataTable
            rows={teamMates}
            fold={FOLD_NOUN.teamMates}
            rowKey={(row) => `${row.year}-${row.constructor_id}-${row.mate_id}`}
            sortable
            sort="year"
            direction="desc"
            page={100}
            columns={teamMateColumns}
            footer={teamMatesFooter(driver.full_name)}
          />
          {/* A plain paragraph: .source-note is the page's sentence about
              its sources, and the first of them is ENTRIES_NOTE's. */}
          <p>
            <Link to={comparePath(driver.id)}>{compareWith(driver.full_name)}</Link>
          </p>
        </Section>
      )}

      {!practiceOnly && (
        <Section title="Every entry" count={`${results.length.toLocaleString('en-GB')} ${results.length === 1 ? 'entry' : 'entries'}`}>
          <DataTable
            rows={results}
            fold={FOLD_NOUN.entries}
            rowKey={(row) => `${row.year}-${row.round}`}
            sortable
            sort="year"
            direction="desc"
            page={100}
            columns={ENTRY_COLUMNS.map((column) => ({ ...column, ...ENTRY_APP[column.key] }))}
            footer={entriesFooter(results)}
          />
        </Section>
      )}

      <Disagreement rows={rows(data, 'disagreements')} what="this career" />

      <Section title={LABELS.provenance}>
        {differ && (
          <Note>
            <strong>{pointsNote(driver, derived).head}</strong> {pointsNote(driver, derived).body}
          </Note>
        )}
        <Fields
          items={[
            // The strings both renderers print, from queries/driver.js. A
            // dashed one goes back to null so Fields sets it faint like every
            // other missing value.
            ...record(driver).map(([label, value, kind]) => ({
              label,
              value:
                value === EMPTY ? null : kind === 'date' ? <DateText iso={value} /> : kind === 'text' ? <Dated>{value}</Dated> : value,
            })),
            { label: 'Confidence', value: <Confidence value={driver.confidence} /> },
            { label: AGREED_LABEL, value: agreedOn('drivers', driver.cross_checked) },
            {
              label: 'Source',
              value: driver.source ? (
                <a href={driver.source} target="_blank" rel="noreferrer noopener">
                  {driver.source}
                </a>
              ) : null,
            },
          ]}
        />
        <Explain text={ENTRIES_NOTE} className="source-note" />
      </Section>

      <Onward {...ONWARD.driver({ results, bySeason })} />
    </Page>
  )
}
