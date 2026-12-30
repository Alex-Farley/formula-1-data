import { Link, useParams } from 'react-router-dom'
import { Confidence, Fields, Note, Onward, Page, Section, Slot, Stats } from '../components/Page.jsx'
import CommonsImage from '../components/CommonsImage.jsx'
import Explain from '../components/Explain.jsx'
import { Result } from '../components/States.jsx'
import DataTable, { cell } from '../components/DataTable.jsx'
import { AGREED_LABEL, agreedOn, agreedOnAcross } from '../lib/crossChecked.js'
import { FOLD_NOUN } from '../lib/table.js'
import Photographs from '../components/Photographs.jsx'
import LiveryMark from '../components/LiveryMark.jsx'
import { rows, useQueries } from '../data/useQuery.js'
import { missing, number, span } from '../lib/format.js'
import { colourForEntry } from '../lib/liveries.js'
import Disagreement from '../components/Disagreement.jsx'
import {
  AMBIGUOUS_COLUMNS,
  AMBIGUOUS_FOOTER,
  CAR,
  CAR_DISAGREEMENTS,
  CAR_SOURCES,
  ENTRIES,
  IMAGES,
  NO_ENTRIES,
  NO_SPECIFICATION,
  SEASONS,
  SPECIFICATION_NOTE,
  VARIANTS,
  VARIANTS_FOOTER,
  VARIANTS_NOTE,
  VARIANT_COLUMNS,
  WHY_PARAGRAPHS,
  WHY_TITLE,
  carAddress,
  carFacts,
  carPageName,
  carPhotographs,
  carRecord,
  carStrip,
  entryColumns,
  entryResult,
  publishedWins,
  specificationFields,
  specificationTitle,
  specified,
  winsNote,
} from '../queries/car.js'

import { ONWARD, TRAIL } from '../lib/wayfinding.js'
import { EYEBROWS, LABELS, NAMES, PHOTOGRAPH_WIDTH } from '../lib/site.js'
import SearchKey from '../components/SearchKey.jsx'
/*
 * The React renders for the columns queries/car.js defines — the links and
 * the result's styling; the router is the reason they live here. The words
 * each cell carries are the column's own `text`, which scripts/prerender.js
 * prints too, so the static tables are these.
 */
const VARIANT_APP = {
  name: { render: (name, row) => <Link to={`/cars/${row.id}`}>{name}</Link> },
  first_year: { sort: (row) => row.first_year },
}
const AMBIGUOUS_APP = { year: { render: (year) => <Link to={`/seasons/${year}`}>{year}</Link> } }
const ENTRY_APP = {
  year: { render: (year) => <Link to={`/seasons/${year}`}>{year}</Link> },
  name_used: { render: (name, row) => <Link to={`/races/${row.year}/${row.round}`}>{name}</Link> },
  driver: {
    render: (name, row) => (row.driver_id ? <Link to={`/drivers/${row.driver_id}`}>{name}</Link> : cell(name)),
  },
  chassis: {
    render: (name, row) => (row.chassis_id ? <Link to={`/cars/${row.chassis_id}`}>{name}</Link> : cell(name)),
  },
  grid_text: { sort: (row) => row.grid },
  position_text: {
    sort: (row) => row.finish_position,
    render: (value, row) =>
      missing(row.finish_position) ? (
        <span className="tag tag-dnf">{entryResult(value, row)}</span>
      ) : (
        <b>{entryResult(value, row)}</b>
      ),
  },
}
const withRenders = (columns, renders) =>
  columns.map((column) => ({ ...column, ...(Object.hasOwn(renders, column.key) ? renders[column.key] : {}) }))

export default function Car() {
  const { id } = useParams()
  const state = useQueries({
    variants: [VARIANTS, [id]],
    car: [CAR, [id, id]],
    images: [IMAGES, [id, id]],
    entries: [ENTRIES, [id]],
    seasons: [SEASONS, [id, id]],
    disagreements: [CAR_DISAGREEMENTS, [id]],
    sources: [CAR_SOURCES, [id]],
  })

  return (
    <Result state={state} context="That car could not be read">
      {(data) => {
        const variants = data.variants.rows
        const chassis = variants[0]
        if (!chassis) {
          return (
            <Page title="No such car" cite={false} trail={TRAIL.missing('/cars', 'Cars')}>
              <p className="muted">Nothing in the chassis register has the id “{id}”.</p>
              <p>
                Press <SearchKey /> to search by chassis name, or{' '}
                <Link to="/cars">browse the register</Link>.
              </p>
            </Page>
          )
        }
        return <CarBody id={id} chassis={chassis} variants={variants} data={data} />
      }}
    </Result>
  )
}

function CarBody({ id, chassis, variants, data }) {
  const car = data.car.rows[0]
  // The name both renderers print, from queries/car.js.
  const name = carPageName(variants, car)
  // Fail closed before the count, not just before each figure: the section
  // is headed "Photographs 1" over an empty grid otherwise, the day a file
  // arrives with nobody to credit. components/Photographs.jsx does it, for
  // every surface that shows one.
  // The one that identifies the car leads in the opening slot, and the
  // strip holds the rest (queries/car.js, VD-84).
  const photographs = carPhotographs(rows(data, 'images'))
  const entries = rows(data, 'entries')
  const seasons = rows(data, 'seasons')

  // The span, as the strip counts it (queries/car.js).
  const { raced } = carRecord(variants, entries)
  const ambiguous = seasons.filter((s) => !s.corroborated)

  const several = variants.length > 1
  // The car's published wins, read once (queries/car.js says why), and the
  // note that sets them beside the derived count where the two differ -
  // which the static page prints too (VD-49).
  const published = publishedWins(variants)
  const winsDiffer = winsNote(variants, entries)

  // THE SPECIFICATION, WHERE THERE IS ONE (CD-37). The two lists are built
  // here rather than inline so the section can ask whether any of the
  // eighteen fields holds anything before drawing eighteen em dashes at a
  // reader - which is what 339 of the 1,153 chassis pages did, each dash a
  // claim that nobody had established that figure, where one sentence says
  // the whole of it. Which of the two rows each field comes from is
  // carFacts() in queries/car.js, which the static half reads too (IA-28).
  const facts = carFacts(chassis, car)
  const { chassis: specChassis, engine: specEngine } = specificationFields(facts)
  const hasSpecification = specified([...specChassis, ...specEngine])

  return (
    <Page
      eyebrow={EYEBROWS.car(chassis.constructor, raced[0], raced[1])}
      title={NAMES.car(name).headline}
      documentName={NAMES.car(name, raced[0], raced[1]).title}
      trail={TRAIL.car(chassis.id, name)}
      canonical={carAddress(id, car)}
      lede={car?.story}
      sources={rows(data, 'sources')}
    >
      {/* The tiles directly under the h1, on every car (VD-83): this year's
          chassis used to open on its photographs (PD-49), with the figures
          below a strip of pictures. The photograph that identifies the car
          is the opening slot's to carry (VD-84), not a section's. */}
      <Section>
        {/* queries/car.js's strip, which the static page draws too (VD-49). */}
        <Stats items={carStrip(variants, car, entries)} />
      </Section>

      <Slot>{photographs.lead && <CommonsImage image={photographs.lead} width={PHOTOGRAPH_WIDTH} />}</Slot>

      {/* This section and the specification are drawn by the static page too,
          from the same labels in queries/car.js (VD-87). */}
      {car && (
        <Section title={WHY_TITLE}>
          <div className="split">
            <div>
              {WHY_PARAGRAPHS.map(
                ([key, label]) =>
                  car[key] && (
                    <p key={key}>
                      <strong>{label}</strong> {car[key]}
                    </p>
                  ),
              )}
            </div>
            <Fields
              items={[
                { label: 'Designers', value: facts.designers },
                { label: 'Supersedes', value: car.supersedes_id ? <Link to={`/cars/${car.supersedes_id}`}>{car.supersedes_id}</Link> : null },
                { label: 'Design life', value: span(car.from_year, car.to_year) },
                { label: 'Confidence', value: <Confidence value={car.confidence} /> },
                { label: AGREED_LABEL, value: agreedOn('cars', car.cross_checked) },
              ]}
            />
          </div>
        </Section>
      )}

      {several && (
        <Section
          title="Variants"
          count={`${variants.length}`}
          note={VARIANTS_NOTE}
        >
          <DataTable
            rows={variants}
            rowKey={(row) => row.id}
            sortable
            sort="first_year"
            direction="asc"
            columns={withRenders(VARIANT_COLUMNS, VARIANT_APP)}
            footer={VARIANTS_FOOTER}
          />
        </Section>
      )}

      <Section title={specificationTitle(several, chassis)}>
        {hasSpecification ? (
          <>
            <div className="split">
              <Fields items={specChassis} />
              <Fields items={specEngine} />
            </div>
            <Explain
              text={SPECIFICATION_NOTE}
              className="source-note"
              more={
                <>
                  {SPECIFICATION_NOTE.more[0]}
                  <Link to="/eras">{SPECIFICATION_NOTE.more[1]}</Link>
                  {SPECIFICATION_NOTE.more[2]}
                </>
              }
            />
          </>
        ) : (
          <p className="source-note">{NO_SPECIFICATION}</p>
        )}
      </Section>

      {/* Where the car's two rows give a figure differently, both readings,
          beside the figure shown from one of them (IA-28); and where its
          article publishes fewer races, wins or poles than the race records
          count, both of those while the difference is open (DA-38). */}
      <Disagreement rows={rows(data, 'disagreements')} what="this car" />

      {winsDiffer && (
        <Note>
          <strong>{winsDiffer.head}</strong> {winsDiffer.body}
        </Note>
      )}

      {ambiguous.length > 0 && (
        <Section title="Seasons that cannot be attributed" count={`${ambiguous.length}`}>
          <DataTable
            rows={ambiguous}
            rowKey={(row) => row.year}
            sortable={false}
            columns={withRenders(AMBIGUOUS_COLUMNS, AMBIGUOUS_APP)}
            footer={AMBIGUOUS_FOOTER}
          />
        </Section>
      )}

      <Section title="Every entry" count={`${entries.length.toLocaleString('en-GB')} ${entries.length === 1 ? 'entry' : 'entries'}`}>
        <DataTable
          fold={FOLD_NOUN.entries}
          rows={entries}
          rowKey={(row) => `${row.year}-${row.round}-${row.driver_id}`}
          sortable
          sort="year"
          direction="desc"
          page={100}
          empty={NO_ENTRIES}
          columns={withRenders(entryColumns(several), ENTRY_APP)}
        />
      </Section>

      {/* The section itself is components/Photographs.jsx, which the
          constructor, season and race pages draw too (VD-33), and in the one
          place every page type puts it: after the page's own sections and
          before where they come from (VD-83). No `subjects`: this page is
          the car, and captioning six photographs with its own title says
          nothing the heading has not. */}
      <Photographs images={photographs.rest} />

      <Section title={LABELS.provenance}>
        <Fields
          items={[
            // The builder's colour mark (AF-51), for the last season this
            // PAGE covers - `raced[1]`, the same figure the "Seasons" tile
            // prints. `chassis` is variants[0], so reading its `last_year`
            // would take the first variant's last season and contradict the
            // span shown above it. No `year` is passed:
            // LiveryMark's spacer exists to keep a table column's names
            // aligned, and a field list has no column to align, so a season
            // with no colour draws nothing rather than an indent.
            {
              label: 'Constructor',
              value: chassis.constructor_id ? (
                <>
                  <LiveryMark
                    colour={colourForEntry({
                      constructorId: chassis.constructor_id,
                      country: chassis.constructor_country,
                      year: raced[1],
                      team: chassis.constructor,
                    })}
                  />
                  <Link to={`/constructors/${chassis.constructor_id}`}>{chassis.constructor}</Link>
                </>
              ) : null,
            },
            { label: 'Predecessor', value: chassis.predecessor },
            { label: 'Successor', value: chassis.successor },
            { label: 'Races (published)', value: number(chassis.published_races) },
            { label: 'Wins (published)', value: number(published) },
            { label: 'Poles (published)', value: number(chassis.published_poles) },
            { label: 'Confidence', value: <Confidence value={chassis.confidence} /> },
            { label: AGREED_LABEL, value: agreedOnAcross('chassis', variants) },
            {
              label: 'Specification source',
              value: chassis.spec_source ? (
                <a href={chassis.spec_source} target="_blank" rel="noreferrer noopener">
                  {chassis.spec_source}
                </a>
              ) : null,
            },
            {
              label: 'Register source',
              value: chassis.source ? (
                <a href={chassis.source} target="_blank" rel="noreferrer noopener">
                  {chassis.source}
                </a>
              ) : null,
            },
          ]}
        />
      </Section>

      <Onward {...ONWARD.car({ chassis, car, entries })} />
    </Page>
  )
}
