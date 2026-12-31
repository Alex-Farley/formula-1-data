/**
 * The country flags: which nationality has one, and whose drawings they are
 * (AF-194). Read by components/Flag.jsx, by scripts/prerender.js, which
 * writes the same markup, and by scripts/prepare-assets.js, which stages the
 * files; so no half can draw a flag the site does not serve.
 *
 * The files are web/flags/*.svg, taken unchanged from country-flag-icons
 * 1.6.22 (its 3x2 folder, under the names it gives them) and served at
 * /flags/ with the set's licence beside them. MIT asks that its notice travel
 * with the copies, and /flags/LICENSE.txt is that notice. The set is entry 21
 * of source_registry.
 *
 * A flag is decoration beside a country's name, never instead of it. The
 * name is what is read, sorted, filtered and copied.
 */

/** Drawn 3:2 at this size, in CSS pixels: inside a row's line at either density. */
export const FLAG_WIDTH = 18
export const FLAG_HEIGHT = 12

/** drivers.nationality_code -> the set's own file name, ISO 3166-1 alpha-2. */
export const FLAGS = {
  ARG: 'AR',
  AUS: 'AU',
  AUT: 'AT',
  BEL: 'BE',
  BGR: 'BG',
  BRA: 'BR',
  CAN: 'CA',
  CHE: 'CH',
  CHL: 'CL',
  CHN: 'CN',
  COL: 'CO',
  CZE: 'CZ',
  DEU: 'DE',
  DNK: 'DK',
  ESP: 'ES',
  EST: 'EE',
  FIN: 'FI',
  FRA: 'FR',
  GBR: 'GB',
  HKG: 'HK',
  HUN: 'HU',
  IDN: 'ID',
  IND: 'IN',
  IRL: 'IE',
  ISR: 'IL',
  ITA: 'IT',
  JPN: 'JP',
  LIE: 'LI',
  MAR: 'MA',
  MCO: 'MC',
  MEX: 'MX',
  MYS: 'MY',
  NLD: 'NL',
  NZL: 'NZ',
  POL: 'PL',
  PRT: 'PT',
  RUS: 'RU',
  SWE: 'SE',
  THA: 'TH',
  URY: 'UY',
  USA: 'US',
  VEN: 'VE',
  ZAF: 'ZA',
  ZWE: 'ZW',
}

/**
 * The nationalities that are given no flag on purpose, and why. Rhodesia is a
 * declared deviation (AGENTS.md): the driver raced as Rhodesian, so
 * Zimbabwe's flag would be wrong, and the Rhodesian one is in use today as a
 * white-supremacist symbol. Ruled by the maintainer on #1505.
 */
export const NO_FLAG = {
  RHO: 'the name alone, by the maintainer’s ruling on #1505',
}

/** The served path of a nationality's flag, under the site's base, or null where none is drawn. */
export const flagFile = (code) => (Object.hasOwn(FLAGS, code ?? '') ? `flags/${FLAGS[code]}.svg` : null)

/**
 * The codes in `codes` that have neither a flag nor a reason for having none:
 * a nationality new to the register since the files were chosen. It shows the
 * name alone, and stops nothing, because a refresh that brings a driver from
 * a new country has to go live; prerender.js names it in /build-status.txt.
 */
export const flagsMissing = (codes) =>
  [...new Set(codes)].filter((code) => code && !Object.hasOwn(FLAGS, code) && !Object.hasOwn(NO_FLAG, code)).sort()

/** The sources page's paragraph: whose drawings, and under what licence. */
export const FLAGS_CREDIT = 'Country flags from country-flag-icons (MIT), copyright 2020 @catamphetamine'
export const FLAGS_NOTE = `${FLAGS_CREDIT}, shown as drawn. Its licence is served beside the files, at /flags/LICENSE.txt, and has to stay with any you take. A nationality with no flag shows its name alone.`
