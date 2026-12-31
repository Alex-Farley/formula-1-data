import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { Onward, Page, Section } from '../components/Page.jsx'
import { Result } from '../components/States.jsx'
import DataTable, { cell } from '../components/DataTable.jsx'
import { DateText } from '../components/Dates.jsx'
import Flag from '../components/Flag.jsx'
import { Chips, Filters, NoMatch, SearchField, Select } from '../components/Filters.jsx'
import { rows as pick, useQueries } from '../data/useQuery.js'
import { readerDay } from '../lib/refresh.js'
import { anyThisSeason, gridLabel, seasonOf } from '../lib/season.js'
import { oneOf, useUrlState } from '../lib/urlstate.js'
import { DRIVERS, DRIVER_COLUMNS, REGISTER_FOOTER, DRIVERS_LEDE, bornAge } from '../queries/drivers.js'
import { PRACTICE_ONLY_MARK } from '../queries/race.js'
import { ERAS, eraByKey, eraKey, eraOptions, eraWhen, racedIn } from '../queries/eras.js'

import { ONWARD, TRAIL } from '../lib/wayfinding.js'
import { NAMES } from '../lib/site.js'
/**
 * What only the app adds to the shared column list: the link on a name, the
 * flag before a nationality, the date of birth and the age today, the sort key behind the Seasons span, the
 * title years behind a titles count.
 * The query and the columns themselves are in queries/drivers.js, read by
 * scripts/prerender.js too, so the static register is this one.
 */
const APP = {
  full_name: {
    render: (name, row) => (
      <>
        <Link to={`/drivers/${row.id}`}>{name}</Link>
        {row.practice_only === 1 && (
          <>
            {' '}
            <span aria-hidden="true">{PRACTICE_ONLY_MARK}</span>
            <span className="sr-only">(never started a Grand Prix)</span>
          </>
        )}
      </>
    ),
  },
  // The flag beside the name, never instead of it (AF-194).
  nationality: {
    render: (nationality, row) =>
      nationality ? (
        <>
          <Flag code={row.nationality_code} />
          {nationality}
        </>
      ) : (
        cell(nationality)
      ),
  },
  // The date in the reader's format and the age on the reader's own day
  // (AF-193); the static page wrote the age on its build day.
  born: {
    render: (born, row) => {
      const age = bornAge(row, readerDay())
      return (
        <>
          <DateText iso={born} />
          {age && (
            <>
              {' '}
              <span className="muted">{age}</span>
            </>
          )}
        </>
      )
    },
  },
  first_season: { sort: (row) => row.first_season },
  titles: {
    render: (value, row) =>
      value ? <span title={row.title_years ?? undefined}>{value}</span> : cell(value),
  },
}

export default function Drivers() {
  const state = useQueries({ register: [DRIVERS], eras: [ERAS] })
  return (
    <Page
      title={NAMES.drivers().headline}
      documentName={NAMES.drivers().title}
      trail={TRAIL.drivers()}
      lede={DRIVERS_LEDE}
    >
      <Section>
        <Result state={state} skeleton>
          {(data) => <Register rows={pick(data, 'register')} eras={pick(data, 'eras')} />}
        </Result>
      </Section>

      <Onward {...ONWARD.drivers()} />
    </Page>
  )
}

function Register({ rows, eras }) {
  // The season the grid filter names, from the shared query; every row
  // carries the same value.
  const gridSeason = seasonOf(rows)
  const hasGrid = anyThisSeason(rows, 'on_grid')

  const nationalities = useMemo(
    () => [...new Set(rows.map((r) => r.nationality).filter(Boolean))].sort(),
    [rows],
  )
  const kinds = [
    ['', 'All'],
    ['winners', 'Race winners'],
    ['champions', 'Champions'],
    ...(hasGrid ? [['grid', gridLabel(gridSeason)]] : []),
    ['practice', 'Practice only'],
  ]

  // The filters are in the address, so the register can be sent to somebody
  // and survives a driver's page and Back (IA-08). A value the data does not
  // know is dropped rather than filtered on: the grid chip is not offered in
  // a season with no entry list yet, and a nationality this register does
  // not hold would empty it while the select still read "Every nationality".
  const [params, set, clear] = useUrlState({ q: '', nationality: '', kind: '', era: '' })
  const term = params.q
  const nationality = oneOf(params.nationality, nationalities)
  const kind = oneOf(params.kind, kinds)
  // An era by its first season (IA-25), the key /eras/<year> is addressed by.
  const era = eraByKey(eras, params.era)

  const filtered = useMemo(() => {
    const needle = term.trim().toLowerCase()
    return rows.filter((row) => {
      if (nationality && row.nationality !== nationality) return false
      if (era && !racedIn(row, eraKey(era))) return false
      if (kind === 'champions' && !row.titles) return false
      if (kind === 'winners' && !row.wins) return false
      // The grid is the declared season's entry list, derived in the shared
      // query; the register's open span is a NULL last_season, so the year
      // was never the test (IX-17).
      if (kind === 'grid' && !row.on_grid) return false
      if (kind === 'practice' && row.practice_only !== 1) return false
      if (!needle) return true
      return row.full_name.toLowerCase().includes(needle)
    })
  }, [rows, term, nationality, kind, era])

  // What the three filters are asking for, as a plural noun phrase, for the
  // state that says which of them emptied the register (IX-28). The chips'
  // own labels are headings rather than nouns, and `nationality` is a country
  // and not an adjective, so neither goes in raw.
  const among =
    nationality || kind || era
      ? [
          kind === 'winners'
            ? 'race winners'
            : kind === 'champions'
              ? 'champions'
              : kind === 'grid'
                ? `drivers on the ${gridSeason} grid`
                : kind === 'practice'
                  ? 'practice-only drivers'
                  : 'drivers',
          nationality ? `from ${nationality}` : '',
          era ? eraWhen(era) : '',
        ]
          .filter(Boolean)
          .join(' ')
      : ''

  return (
    <>
      <Filters showing={filtered.length} of={rows.length} noun="drivers">
        <SearchField
          value={term}
          onChange={(value) => set({ q: value })}
          label="Filter drivers"
          placeholder="A name…"
        />
        <Select
          value={nationality}
          onChange={(value) => set({ nationality: value })}
          label="Nationality"
          all="Every nationality"
          options={nationalities}
        />
        <Select
          value={era ? eraKey(era) : ''}
          onChange={(value) => set({ era: value })}
          label="Era"
          all="Every era"
          options={eraOptions(eras)}
        />
        <Chips
          label="Filter drivers by kind"
          value={kind}
          onChange={(value) => set({ kind: value })}
          options={kinds}
        />
      </Filters>

      <DataTable
        addressed
        rows={filtered}
        rowKey={(row) => row.id}
        sort="wins"
        direction="desc"
        page={150}
        columns={DRIVER_COLUMNS.map((column) => ({ ...column, ...APP[column.key] }))}
        empty={<NoMatch noun="driver" term={term} among={among} onClear={clear} />}
        footer={REGISTER_FOOTER}
      />
    </>
  )
}
