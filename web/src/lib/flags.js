/**
 * The country flags: which nationality has one, and whose drawings they are
 * (AF-194). Read by components/Flag.jsx, by scripts/prerender.js, which
 * writes the same markup, and by scripts/prepare-assets.js, which stages the
 * files; so no half can draw a flag the site does not serve.
 *
 * The files are web/flags/*.svg, taken unchanged from region-flags, under the
 * names it gives them, and served at /flags/. That set takes each from its
 * page on Wikimedia Commons and keeps only what is in the public domain or
 * exempt from copyright; web/flags/SOURCES.txt, served beside them, names the
 * page and the licence of each. The set is entry 21 of source_registry. A set
 * that named no origin for its drawings was tried first and refused in review
 * (PR #1713): some turned out to be another set's.
 *
 * A flag is decoration beside a country's name, never instead of it. The
 * name is what is read, sorted, filtered and copied.
 */

/**
 * Drawn at this size, in CSS pixels: inside a row's line at either density.
 * Flags are not all 3:2, so app.css crops each to the box, as the approved
 * mockup drew the United Kingdom's, rather than leaving bars beside it.
 */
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
export const FLAGS_NOTE =
  'Country flags from region-flags, which takes them from Wikimedia Commons: public domain or CC0, shown cropped to one shape. The page each came from is listed at /flags/SOURCES.txt.'
