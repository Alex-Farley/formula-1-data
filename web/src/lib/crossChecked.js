/**
 * What a second source agreed with, in words (PM-16).
 *
 * `cross_checked` on a row names the columns of it a second publisher gave
 * too, and agreed on; the build reads it from the `checks` table. NULL is no
 * agreement on record: nobody compared the row, or the two sources differ. The
 * confidence tier beside it says what kind of source the row came from and
 * nothing about this, so the two are printed as two rows.
 *
 * Keyed by table, because what was compared is narrower than the column in
 * places: of a finishing position only the winner's was, and of a qualifying
 * sheet only first place. test/units.mjs holds this to be exactly the columns
 * `checks` compares, so a new comparison has to be worded before it ships.
 */
import { missing } from './format.js'

export const AGREED_LABEL = 'Cross-checked'
export const NOTHING_AGREED = 'no agreement recorded'

export const AGREED = {
  'cars.wins': 'wins',
  'chassis.aspiration': 'aspiration',
  'chassis.published_wins': 'published wins',
  'circuits.length_km': 'length',
  'constructors.wins': 'wins',
  'drivers.wins': 'wins',
  'drivers.podiums': 'podiums',
  'drivers.poles': 'poles',
  'drivers.fastest_laps': 'fastest laps',
  'qualifying.position': 'first place',
  'race_entries.finish_position': 'the winner',
  'race_entries.pole': 'pole',
  'race_entries.grid': 'first on the grid',
  'race_entries.fastest_lap': 'who set the fastest lap',
  'season_entries.car_number': 'car number',
  'seasons.drivers_champion': 'champion',
  'seasons.champion_points': 'champion\u2019s points',
  'seasons.champion_wins': 'champion\u2019s wins',
  'seasons.runner_up': 'runner-up',
  'standings.position': 'the top two of the final drivers\u2019 table',
  'standings.points': 'points of the champion and in two mid-season tables',
}

/** A row's `cross_checked`, or a list of a table's columns written the same way, in words. */
export const agreedOn = (table, columns) =>
  missing(columns)
    ? NOTHING_AGREED
    : columns
        .split(', ')
        .map((column) => AGREED[`${table}.${column}`] ?? column)
        .join(', ')

/**
 * The same for several rows under one field list, as a car page of several
 * variants has: each column agreed on for any of them, and for how many where
 * that is not all: "aspiration (3 of 4)".
 */
export const agreedOnAcross = (table, rows) => {
  const named = rows.flatMap((row) => (missing(row.cross_checked) ? [] : row.cross_checked.split(', ')))
  if (!named.length) return NOTHING_AGREED
  return [...new Set(named)]
    .map((column) => {
      const n = named.filter((name) => name === column).length
      return n === rows.length ? agreedOn(table, column) : `${agreedOn(table, column)} (${n} of ${rows.length})`
    })
    .join(', ')
}
