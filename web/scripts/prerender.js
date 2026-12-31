#!/usr/bin/env node
/**
 * Write a real HTML file for every route, straight from the database.
 *
 * WHY THIS EXISTS
 *     Until this script, the site was one HTML file behind a hash router. A
 *     fragment is never sent to a server, so `/#/drivers/hamilton` is not a
 *     URL any crawler can fetch and not a page any index can hold: every one
 *     of the 2,300-odd pages here shared a single title, a single description
 *     and a single entry in anybody's index. For a project whose whole claim
 *     is that each figure can be traced to a source, being uncitable was the
 *     largest thing wrong with it.
 *
 *     So each route now gets a file at its own path, carrying its own title,
 *     description, canonical URL, Open Graph tags, JSON-LD, and — this is the
 *     part that matters — the facts themselves as HTML. A reader with no
 *     JavaScript, a crawler that does not run it, and a model reading the page
 *     all get the same answer the app would give.
 *
 * WHY IT DOES NOT RENDER REACT
 *     Server-rendering the app would mean running 22 page components against a
 *     synchronous data layer they were not written for, then keeping the
 *     markup byte-identical so hydration does not warn. The static block here
 *     is written by this file instead and lives OUTSIDE #root, so React never
 *     tries to reconcile with it: the app mounts alongside, and main.jsx drops
 *     the static block once the database is open. Nothing can mismatch,
 *     because nothing is shared.
 *
 *     The pleasant side effect is a first paint that does not wait for twenty
 *     megabytes. The old boot screen was the first thing every new reader saw
 *     for several seconds; now they see the page, and the app quietly replaces
 *     it underneath.
 *
 * WHY THE STATIC BLOCK SURVIVES A FAILURE
 *     main.jsx removes it on 'ready' and only on 'ready'. If the database
 *     cannot be fetched at all, the reader keeps the facts this file wrote
 *     rather than being left with an error panel and nothing else.
 *
 * Run after `vite build`, from web/. Reads ../f1.db and dist/index.html;
 * writes dist/<route>/index.html, dist/404.html, dist/sitemap.xml,
 * dist/feed.xml, dist/f1.ics and dist/robots.txt, and appends what it did about
 * measurement to dist/build-status.txt.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { measurement } from './measurement.js'
import { MARK_CELLS, MARK_FIELD, MARK_GRID, pngOfRectangles } from './icons.js'
import { DatabaseSync } from 'node:sqlite'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
// The one rule for the "Out"/"Status" column, shared with the app rather
// than restated here: a copy of it would drift, which is how the twelve
// hardcoded `circuit_geometry` columns went wrong. `formatted` is the
// app's own cell text — text() in lib/format.js — for the tables below
// that are drawn from a page's column list.
import {
  EMPTY,
  dateSegments,
  finished,
  houseDate,
  houseTime,
  missing,
  number,
  points,
  raceDates,
  result,
  span,
  text as formatted,
  yearList,
} from '../src/lib/format.js'
import { TILE_JOIN, TILE_STRIP_NAME, tileSegments, unestablished } from '../src/lib/tiles.js'
import { slab } from '../src/lib/podium.js'
import { AGREED_LABEL, agreedOn, agreedOnAcross } from '../src/lib/crossChecked.js'
import {
  FOLD_LESS,
  FOLD_NOUN,
  LEADER,
  UNFOLDED,
  WIDE_ONLY,
  defaultColumns,
  foldFault,
  foldMore,
  folds,
  glossaryKey,
  groupFault,
  groupRuns,
  onPhone,
  shared,
  sharedLine,
} from '../src/lib/table.js'
// The ONE attribution rule (web/src/lib/commons.js), not a second copy of it.
// This script cannot import CommonsImage - that is a React component and this
// file emits HTML - but the question it answers, "who is credited and may this
// be shown at all", has exactly one answer on this site, and it is imported
// here for the same reason the cars gallery had to stop writing its own.
import { PORTRAIT_WIDTH, attribution, canShow, categoryUrl, fileLinkName, fileTitle, photoAlt, thumbUrl } from '../src/lib/commons.js'
import {
  ABOUT,
  ABOUT_LEDE,
  ABOUT_REPOSITORY,
  COUNTED_TOTALS,
  CROSS_CHECKED,
  DIGEST_NOTE,
  DOCUMENTS,
  DOCUMENTS_NOTE,
  ENTRIES_NOTE,
  FACTS_DECLARATION,
  FACTS_DECLARATION_NOTE,
  FACTS_DECLARATION_URL,
  FACTS_FILE,
  FOOTER_EM_DASH,
  DATELINE_BUILT,
  DATELINE_NEXT,
  DATELINE_VERSION,
  FOOTER_PRIVACY,
  FOOTER_PRIVACY_LINK,
  IN_THIS_TAB,
  IN_THIS_TAB_ANCHOR,
  IN_THIS_TAB_HEADING,
  SOURCES_LINK,
  behindThisPage,
  citation,
  LANDMARK,
  MAINTAINER,
  NOT_HELD,
  NOT_HELD_ANCHOR,
  NOT_YET_RUN,
  CIRCUIT_GALLERY_NOTE,
  CIRCUIT_GALLERY_SHOWN,
  CIRCUIT_GALLERY_TITLE,
  PHOTOGRAPHS_NOTE,
  PHOTOGRAPHS_SHOWN,
  PHOTOGRAPH_WIDTH,
  RACE_CARS_NOTE,
  RACE_CARS_TITLE,
  RACE_PHOTOGRAPHS_NOTE,
  RACE_PHOTOGRAPHS_TITLE,
  photographsAll,
  photographsMore,
  categoryLink,
  racePhotographAlt,
  REPORT_ASK,
  REPORT_LINK,
  REPORT_PROMISE,
  REPORT_URL,
  RAW_DATABASE_URL,
  REPOSITORY,
  REPRODUCIBLE,
  SELF_DESCRIBING,
  SETTLE_ASK,
  SETTLE_LINK,
  SHARED,
  SITE,
  NAMES,
  EYEBROWS,
  LABELS,
  SO_FAR,
  SPRINT,
  GUNZIP_NOTE,
  API_ENDPOINTS,
  API_HEADING,
  API_NOTE,
  TWO_FILES,
  UNCHECKED_MARK,
  UNCHECKED_NOTE,
  UNCHECKED_WHY,
  NOT_FOUND_LEDE,
  titled,
} from '../src/lib/site.js'
import {
  DRIVER_READINGS,
  EXPLAINED_FOOTER,
  FOLDED_ID,
  OPEN_FOOTER,
  POINTER_LINK,
  allExplained,
  byReading,
  explainedHeading,
  fieldLabel,
  openHeading,
} from '../src/lib/disagreement.js'
import {
  CHANGES_DESCRIPTION,
  CHANGES_LEDE,
  CHANGES_TITLE,
  CURRENT_HEADING,
  CURRENT_NOTE,
  FEED_FILE,
  FEED_HEADING,
  FEED_LINK_TEXT,
  FEED_NOTE,
  FEED_SUBTITLE,
  FEED_TITLE,
  HISTORY_HEADING,
  HISTORY_NOTE,
  REFRESHES_HEADING,
  REFRESHES_NOTE,
  REFRESH_COLUMNS,
  RELEASES,
  RELEASE_COLUMNS,
  currentBuild,
  entryId,
  feedEntries,
  feedRights,
  feedTimeline,
  raceEntry,
  refreshRows,
} from '../src/lib/changes.js'
import {
  CALENDAR_FILE,
  CALENDAR_FILE_TEXT,
  CALENDAR_NOTE,
  CALENDAR_SUBSCRIBE_TEXT,
  seasonCalendar,
  subscribeUrl,
} from '../src/lib/calendar.js'
import { CHECKED_LABEL, CHECKED_NOTE, LAST_CHECKED, lateDays, lateNotice, lateRaces, raceDay, resultsPending } from '../src/lib/refresh.js'
import { LATEST as CHANGES_LATEST, RACE_RESULTS, SHAPE as CHANGES_SHAPE, UNRESULTED } from '../src/queries/changes.js'
import {
  ID_HEADING,
  ID_INTRO,
  ID_QUERY,
  DICTIONARY_TABLES,
  ID_README,
  SHAPE as DATA_SHAPE,
  codeSpans,
  fileStrip,
  idPolicy,
  trustStrip,
} from '../src/queries/data.js'
import {
  LIVERY_ARTICLE,
  LIVERY_ERA,
  LIVERY_LICENCE,
  bandWords,
  colourForEntry,
  inColourEra,
  constructorBandNote,
  driverBandNote,
  liveryFor,
  liveryRibbon,
  markStyleAttr,
  nationalEntry,
  winnerColour,
} from '../src/lib/liveries.js'
import { CALENDAR_SESSIONS, CALENDAR_WEEKENDS, RACE_SESSIONS, SEASON_SESSIONS, SESSION_COLUMNS, TIMETABLE_NOTE, eventDay, raceStage } from '../src/queries/sessions.js'
// The pages' own queries and column lists (PD-02). A page and this script
// read the same module, so the static table is the app's table by
// construction; the rest of the pages follow these.
import { FLAGS, FLAGS_NOTE, FLAG_HEIGHT, FLAG_WIDTH, NO_FLAG, flagFile, flagsMissing } from '../src/lib/flags.js'
import { DRIVERS, DRIVER_COLUMNS, REGISTER_FOOTER, registerCount, DRIVERS_LEDE, bornAge } from '../src/queries/drivers.js'
import { SEASONS, SEASONS_COLUMNS, SEASON_LIST_FOOTER, SEASONS_LEDE } from '../src/queries/seasons.js'
import {
  CALENDAR,
  CALENDAR_COLUMNS,
  winningCar,
  CALENDAR_FOOTER,
  CONSTRUCTORS_FINAL_COLUMNS,
  DRIVERS_FINAL_COLUMNS,
  DRIVERS_FINAL_FOOTER,
  DRIVER_TEAMS,
  CURRENT_GRID,
  ENTRANTS,
  ENTRANT_CHASSIS,
  ENTRANT_COLUMNS,
  ENTRANT_ENGINES,
  ENTRANTS_FOOTER,
  FINAL,
  GRID,
  GRID_COLUMNS,
  GRID_FOOTER,
  GRID_HEADING,
  GRID_NOTE,
  NEIGHBOURS as SEASON_NEIGHBOURS,
  NEXT_HEADING,
  NEXT_ROUND,
  NOT_RUN_STANDINGS,
  FIGHT_QUERIES,
  REACH_HEADING,
  REMAINING,
  SEASON,
  TITLE_STANDINGS,
  SEASON_SOURCES,
  STANDINGS as SEASON_STANDINGS,
  TITLE_RACE_COLUMNS,
  TIE_SOURCES,
  TITLE_SOURCES,
  PLACES,
  WON_HERE,
  WON_HERE_COLUMNS,
  WON_HERE_HEADING,
  constructorsFooter,
  championPill,
  pointsShare,
  standingsColour,
  standingsLeader,
  entrantNames,
  latestRound,
  nextLine,
  noConstructorsNote,
  seasonLede,
  seasonSources,
  standingsHeading,
  stillRunning,
  teamsByDriver,
  STAKE_HEADING,
  currentTitle,
  fightCitation,
  fightLine,
  isUpcoming,
  mergeSources,
  reachFigures,
  seasonAnswer,
  CONTENDER_ENTRIES,
  titleRaceFigure,
  titleSettled,
  titleStrip,
  seasonPlate,
  wonHereNote,
} from '../src/queries/season.js'
import { LATEST as LATEST_RUN, RACES, RACE_COLUMNS, RACES_FOOTER, RACES_LEDE } from '../src/queries/races.js'
import {
  EVERY_MILESTONE,
  LATEST_MILESTONES,
  MILESTONES_HEADING,
  MILESTONES_NOTE,
  milestones,
  milestonesByRace,
} from '../src/queries/milestones.js'
import {
  NONE_TODAY,
  ON_THIS_DAY,
  ON_THIS_DAY_HEADING,
  ON_THIS_DAY_LEDE,
  ON_THIS_DAY_LINK,
  WON_BY as DAY_WON_BY,
  YEAR_COLUMNS,
  YEAR_HEADING,
  isoToday,
  onThisDay,
} from '../src/queries/onthisday.js'
import {
  BOARD,
  BOARD_HEADING,
  BOARD_NOTE,
  CHART_COLUMNS,
  CHART_HEADING,
  CHART_HEIGHT,
  CLASSIFICATION_LINK,
  CYCLE,
  DB_LINE_LEAD,
  DB_LINE_LINK,
  FIGHT_TEAMS,
  NEXT_SESSIONS as HOME_NEXT_SESSIONS,
  NEXT_STARTS as HOME_NEXT_STARTS,
  PODIUM,
  PODIUM_LABEL,
  THIS_WEEKEND,
  dbLine,
  homeAhead,
  homeCycle,
  homePlate,
  BAND_WIDTH,
  CHAMPION_CAR,
  LEADER_SEASON,
  OPENER,
  championCarCaption,
  daysUntil,
  leaderHeading,
  openerPlace,
  plateStrip,
  ARCHIVE_HEADING,
  lastPodium,
  reachHeading,
  sessionsClock,
  startsHeadingAt,
  LAST_RACE,
  LEDE as HOME_LEDE,
  NEXT as HOME_NEXT,
  NEXT_RACE,
  NEXT_SEASON,
  DATELINE_RACE,
  NOTHING_SCHEDULED,
  PER_SEASON,
  READING_HEADING,
  READING_NOTE,
  SEASON_LEAD,
  SEASON_NOW,
  SHAPE as HOME_SHAPE,
  UNRECORDED_WINNER,
  WON_BY,
  WON_FOR,
  calendarLink,
  chartData,
  chartLabel,
  chartNote,
  chartNotes,
  openingCaption,
  openingRace,
  reading,
  seasonComplete,
  seasonHeading,
  seasonLink,
  stillToRunNote,
} from '../src/queries/home.js'
import { CONSTRUCTOR_IMAGES, RACE_IMAGES, RACE_PHOTOGRAPHS, SEASON_IMAGES } from '../src/queries/photographs.js'
import { CONSTRUCTORS, CONSTRUCTOR_COLUMNS, CONSTRUCTORS_FOOTER, CONSTRUCTORS_LEDE } from '../src/queries/constructors.js'
import {
  CIRCUITS,
  CIRCUIT_COLUMNS,
  NO_SHAPES,
  REGISTER_OUTLINES,
  SHAPES,
  TRACED,
  CIRCUITS_LEDE,
  circuitsFooter,
} from '../src/queries/circuits.js'
import { CHASSIS, CHASSIS_COLUMNS, CHASSIS_FOOTER, CHASSIS_SEASONS_NOTE, GALLERY, GALLERY_COLUMNS, GALLERY_NOTE, CARS_LEDE } from '../src/queries/cars.js'
import {
  ENTRY_NOTE_MARK,
  ENTRY_NOTE_SPOKEN,
  ENTRIES,
  RACE_HISTORY,
  NEIGHBOURS as RACE_NEIGHBOURS,
  FASTEST_LAP,
  GRID_FLAG_COLUMNS,
  GRID_FLAG_HEADING,
  PITS,
  PITS_FROM,
  PITS_HEADING,
  PIT_ORDER_COLUMNS,
  PIT_ORDER_HEADING,
  PIT_ORDER_NOTE,
  PRACTICE,
  PRACTICE_ONLY_MARK,
  PRACTICE_SUMMARY,
  CLASSIFICATION_HEADING,
  QUALIFYING_HEADING,
  SPRINT_HEADING,
  SPRINT_QUALIFYING_HEADING,
  TIMETABLE_HEADING,
  QUALIFYING,
  QUALIFYING_FOOTER,
  SPRINT_QUALIFYING,
  classificationColumns,
  DISTANCE_HOW,
  GRID_MOVE_HOW,
  gridMoveMethod,
  distanceMethod,
  layoutLength,
  withDistance,
  practiceBySession,
  practiceColumns,
  practiceFooter,
  practiceSummaryCount,
  sprintQualifyingColumns,
  sprintQualifyingFooter,
  RACE_SOURCES,
  RACE_WEATHER,
  SHARED_DRIVE_NOTE,
  SPRINT as SPRINT_RESULTS,
  SPRINT_COLUMNS,
  SPRINT_FOOTER,
  STINT_COLUMNS,
  WEATHER_CREDIT,
  WEATHER_HOW,
  WEATHER_MARKS,
  carName,
  classificationFooter,
  hasEntryNote,
  stintsEmpty,
  stintsFooter,
  stintsLabel,
  stintsNote,
  gridFlagLabel,
  gridFlagNote,
  gridFlagStory,
  gridFlagUndrawn,
  inClassificationOrder,
  LAYOUT_RACED_JOIN,
  QUALIFYING_LAPS,
  qualifyingColumns,
  raceLede,
  raceAlso,
  racePodium,
  RACE_PODIUM_HEADING,
  raceStrip,
  raceWeather,
  railOf,
  scheduledNote,
} from '../src/queries/race.js'
import {
  BY_SEASON as TEAM_BY_SEASON,
  CHAMPIONS as TEAM_CHAMPIONS,
  CONSTRUCTOR_SOURCES,
  DERIVED as TEAM_DERIVED,
  DESIGNS,
  DESIGN_COLUMNS,
  LINEAGE,
  LINEAGE_HERE,
  PUBLISHED_NOTE,
  SEASON_COLUMNS as TEAM_SEASON_COLUMNS,
  STANDINGS as TEAM_STANDINGS,
  WINS as TEAM_WINS,
  WIN_COLUMNS,
  WINS_FIGURE_COLUMNS,
  WINS_HEADING,
  constructorSeasons,
  lineageChains,
  lineageNote,
  recordFigures,
  seasonsFooter,
  teamStrip,
  winsByRace,
  winsFigure,
  winsFooter,
} from '../src/queries/constructor.js'
import {
  CIRCUIT as CIRCUIT_ROW,
  CIRCUIT_DISAGREEMENTS,
  CIRCUIT_SOURCES,
  GEOMETRY,
  GRANDS_PRIX as CIRCUIT_GRANDS_PRIX,
  LAYOUTS as CIRCUIT_LAYOUTS,
  LAYOUT_COVERAGE,
  noTimelineNote,
  RACES as CIRCUIT_RACES,
  RACES_HEADING as CIRCUIT_RACES_HEADING,
  RACE_COLUMNS as CIRCUIT_RACE_COLUMNS,
  TEAMS as TEAMS_HERE,
  TEAM_COLUMNS,
  OUTLINES as CIRCUIT_OUTLINES,
  GALLERY as CIRCUIT_GALLERY,
  PHOTOGRAPH as CIRCUIT_PHOTOGRAPH,
  GRAND_PRIX_STARTS,
  GRAND_PRIX_STARTS_HEADING,
  HISTORY_SAYS_HEADING,
  NEXT_RACE_STARTS,
  RACE_LAYOUTS,
  STARTS,
  STARTS_COLUMNS,
  STARTS_HEADING,
  STARTS_SEASONS,
  TIMELINE_HEADING,
  WHAT_DISAGREES,
  WINNERS as WINNERS_HERE,
  WINNER_COLUMNS,
  byDecade,
  chipRace,
  chipStart,
  circuitStrip,
  heldAs,
  photographAlt as circuitPhotographAlt,
  racesCount as circuitRacesCount,
  historyBlock,
  startTitle,
  startsLabel,
  startsNote,
  startsTable,
  winnerStarts,
} from '../src/queries/circuit.js'
import { GRANDS_PRIX, GRANDS_PRIX_COLUMNS, GRANDS_PRIX_FOOTER, GRANDS_PRIX_LEDE } from '../src/queries/grandsprix.js'
import {
  CIRCUITS as GP_CIRCUITS,
  CIRCUIT_COLUMNS as GP_CIRCUIT_COLUMNS,
  EDITIONS as GP_EDITIONS,
  EDITION_COLUMNS as GP_EDITION_COLUMNS,
  GRAND_PRIX,
  GRAND_PRIX_SOURCES,
  WINNERS as GP_WINNERS,
  WINNER_COLUMNS as GP_WINNER_COLUMNS,
  editionCar,
  grandPrixLede,
  grandPrixStrip,
} from '../src/queries/grandprix.js'
import {
  AMBIGUOUS_COLUMNS as CAR_AMBIGUOUS_COLUMNS,
  AMBIGUOUS_FOOTER as CAR_AMBIGUOUS_FOOTER,
  CAR as CAR_ROW,
  CAR_SOURCES,
  CAR_DISAGREEMENTS,
  ENTRIES as CAR_ENTRIES,
  IMAGES as CAR_IMAGES,
  NO_ENTRIES,
  NO_SPECIFICATION,
  SEASONS as CAR_SEASONS,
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
  winsNote,
  entryColumns,
  entryResult,
  publishedWins,
  specificationFields,
  specificationTitle,
  specified,
  wholeOfOneChassis,
} from '../src/queries/car.js'
import {
  ENGINES,
  ENGINE_COLUMNS,
  ERAS,
  ERAS_TITLE,
  ERA_LINES,
  GOVERNANCE,
  GOVERNANCE_COLUMNS,
  INNOVATIONS,
  INNOVATION_COLUMNS,
  LIMITS,
  LIMITS_NOTE,
  LIMIT_COLUMNS,
  POINTS,
  POINTS_COLUMNS,
  POINTS_NOTE,
  REGULATIONS,
  REGULATION_COLUMNS,
  SAFETY,
  TYRES,
  TYRE_COLUMNS,
  ERAS_LEDE,
  ERA_EMPTY,
  ERA_FIELDS,
  ERA_SEASONS_TITLE,
  eraDescription,
  eraPath,
  erasNote,
  erasTiers,
  rowsInEra,
  rowsTouchingEra,
} from '../src/queries/eras.js'
import { GLOSSARY, GLOSSARY_COLUMNS, PERSONNEL, PERSONNEL_COLUMNS, GLOSSARY_LEDE } from '../src/queries/glossary.js'
import {
  LAYOUT_RACED,
  NO_LAYOUT_RECORDED,
  OUTLINES_BY,
  OUTLINE_CREDIT,
  OUTLINE_REGISTER_NOTE,
  OUTLINE_VIEWBOX,
  OUTLINES_NOTE,
  LAYOUT_CARDS,
  LAYOUT_FACT_LABELS,
  NO_DRAWING,
  STATE_WORDS,
  circuitOutlinesNote,
  layoutFacts,
  layoutRaced,
  layoutTimeline,
  layoutsCount,
  leadOutline,
  otherLayouts,
  outlineCaption,
  outlineCredit,
  raceOutline,
  raceOutlineCaption,
  outlineLabel,
  PHOTO_OUTLINE_BY,
  photoOutline,
  raceLayoutNote,
  roundShortName,
  roundStates,
  stripLabel,
  timelineName,
  timelineStripName,
  timelineYears,
  ONWARD_OUTLINE_NOTE,
  WON_AT_HEADING,
  WON_AT_NOTE,
  winsAt,
  wonAt,
  wonAtCount,
  wonAtLabel,
} from '../src/lib/outline.js'
import { ALL_STARTED, LAP_NOTE, LAP_WORDS, NEXT_WORD, STRIP_NOTE, STRIP_PATH, lapLabel, lapLayout } from '../src/lib/lap.js'
import {
  CONSEQUENCES,
  CONSEQUENCES_NOTE,
  CONSEQUENCE_COLUMNS,
  LICENCES,
  LICENCES_NOTE,
  LICENCE_COLUMNS,
  SOURCES,
  SOURCES_FOOTER,
  SOURCE_COLUMNS,
  SOURCES_LEDE,
  UNAFFILIATED,
  USING_THIS_DATA,
  USING_TITLE,
} from '../src/queries/sources.js'
import {
  AGREEMENT,
  AGREEMENT_COLUMNS,
  AGREEMENT_NOTE,
  AGREEMENT_TITLE,
  AMBIGUOUS as UNATTRIBUTED,
  AMBIGUOUS_COLUMNS as UNATTRIBUTED_COLUMNS,
  AMBIGUOUS_NOTE as UNATTRIBUTED_NOTE,
  DISCREPANCIES,
  DISCREPANCIES_NOTE,
  CHASSIS_COVERAGE,
  CHASSIS_COVERAGE_COLUMNS,
  CHASSIS_NOTE,
  CHASSIS_TITLE,
  CONFIDENCE_MIX,
  DISCREPANCY_COLUMNS,
  DISTRIBUTION_COLUMNS,
  DISTRIBUTION_NOTE,
  DISTRIBUTION_TITLE,
  distribution,
  GAPS,
  GAP_COLUMNS,
  GAP_GROUPS,
  GEOMETRY_COLUMNS,
  GEOMETRY_FOOTER,
  IMAGES,
  LADDER_NOTE,
  MAINTAINER_NOTE,
  PHOTOGRAPHS_UNNAMED_NOTE,
  PHOTOGRAPH_STATS,
  PROVENANCE,
  PROVENANCE_COLUMNS,
  RECONCILIATION,
  RECONCILIATION_COLUMNS,
  RECONCILIATION_NOTE,
  UNVERIFIED,
  UNVERIFIED_COLUMNS,
  UNVERIFIED_FOOTER,
  photographsCatalogued,
  QUALITY_LEDE,
  qualityHeadline,
} from '../src/queries/quality.js'
import {
  BY_SEASON,
  DERIVED,
  DRIVER,
  DRIVER_CONSTRUCTORS,
  DRIVER_SOURCES,
  PORTRAIT,
  portraitAlt,
  ENTRY_COLUMNS as DRIVER_ENTRY_COLUMNS,
  entriesFooter,
  FINISHES_COLUMNS,
  FINISHES_HEADING,
  RESULTS as DRIVER_RESULTS,
  SEASON_COLUMNS,
  SEASONS_FOOTER,
  SEASON_TEAMS,
  STANDINGS,
  TEAM_MATES,
  WINS_AT,
  TITLE_RUNNERS_UP,
  TEAM_MATE_COLUMNS,
  THIS_SEASON,
  THIS_SEASON_COLUMNS,
  careerSentence,
  finishesFigure,
  DRIVER_PRACTICE,
  PRACTICE_ONLY_NOTICE,
  PRACTICE_SESSION_COLUMNS,
  practiceSentence,
  careerStrip,
  lede,
  pointsDiffer,
  pointsNote,
  record,
  roundsRun,
  seasonRows,
  thisSeasonFooter,
  thisSeasonHeading,
  thisSeasonLine,
  teamMatesFooter,
  faceOffs,
  teamsBySeason,
} from '../src/queries/driver.js'
import { faceColours } from '../src/charts/own.js'
import { TRACE_HEADING, TRACE_RULE, noTrace, odblCredit, traceFields } from '../src/lib/trace.js'
import {
  COMPARE_DESCRIPTION,
  COMPARE_LEDE,
  COMPARE_NOSCRIPT,
  comparePath,
  compareWith,
} from '../src/queries/compare.js'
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
  KEY_SHAPE,
  LEADERBOARDS,
  POLE_TO_WIN,
  POLE_TO_WIN_COLUMNS,
  POLE_TO_WIN_NOTE,
  POLE_TO_WIN_TITLE,
  RECORD,
  RECORD_RANKING,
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
  decadeCount,
  decadeFigureTitle,
  decadeLeaders,
  decadeNote,
  decadeOptions,
  familiesLead,
  headlineRecords,
  holderPath,
  latestDecade,
  leadersDrawn,
  leadersDrawnLine,
  poleToWinRows,
  recordColumns,
  recordFamilies,
  recordPath,
  tierBefore,
  tiersOf,
  RECORDS_STANDFIRST,
  DERIVATION_ID,
  DERIVATION_NOTE,
  recordDescription,
  recordSources,
  recordRanking,
  holdsRecord,
  LONGEST_RUNS,
  recordLead,
  recordRacesNote,
  streakRaces,
  streakRuns,
  stripRound,
} from '../src/queries/records.js'
// Where a page sits and where it leads, from the module the app reads (IA-03,
// IA-22). The trails were written out here and the onward bands existed only
// in the app, so the half a crawler and a cold arrival are given had no
// relational layer at all; both now come from one place.
import {
  ON_THIS_PAGE,
  ONWARD,
  TRAIL,
  eraSteps,
  lastSeasonOf,
  lastTeamOf,
  raceSections,
  raceSteps,
  recordsSections,
  seasonSteps,
} from '../src/lib/wayfinding.js'
import { GRID_FLAG_HEADS, crossPath, flagCarClass, gridFlagLayout, gridFlagRows, gridFlagShown, undrawnOf } from '../src/charts/gridFlag.js'
import {
  byRoundLayout,
  byRoundText,
  seasonsRacedLayout,
  seasonsRacedText,
  titleRaceLayout,
  titleRaceText,
} from '../src/charts/spark.js'
import { dotPlotLayout } from '../src/charts/dotPlot.js'
import { columnLayout } from '../src/charts/columnChart.js'
import { lineLayout } from '../src/charts/lineChart.js'
import { MARKER } from '../src/charts/annotate.js'
import { reachLayout } from '../src/charts/reachChart.js'
import { clinchLayout } from '../src/charts/clinchStrip.js'
import { dotStrip, drawnColours, gridDiagram } from '../src/charts/gridStarts.js'
import { INK, MARK, seriesDash, slotColour } from '../src/charts/palette.js'
import {
  STINT_HEADS,
  lateStops,
  pitPairs,
  pitWave,
  stintLaps,
  stintLayout,
  stintRows,
  stintTableRows,
  stintsShown,
  unbarredOf,
} from '../src/charts/stints.js'

const here = dirname(fileURLToPath(import.meta.url))
const web = join(here, '..')
const repo = join(web, '..')
const dist = join(web, 'dist')

const die = (message) => {
  console.error(`\n${message}\n`)
  process.exit(1)
}

/**
 * Where the site will be served from, and under what path.
 *
 * SITE_ORIGIN is only used for canonical and og:url — a wrong one costs a
 * canonical tag, not a working site — so it defaults rather than failing.
 * SITE_BASE must match vite's `base`, because that is what decides whether
 * /assets/... resolves; the two read the same variable so they cannot drift.
 */
const ORIGIN = (process.env.SITE_ORIGIN ?? 'https://lapledger.org').replace(/\/$/, '')
const BASE = (process.env.SITE_BASE ?? '/').replace(/\/*$/, '/')

const template = join(dist, 'index.html')
if (!existsSync(template)) die('dist/index.html not found.\nBuild it first:  npm run build')

const dbPath = join(repo, 'f1.db')
if (!existsSync(dbPath)) die('f1.db not found at the repository root.\nBuild it first:  cd .. && python3 build.py')

const db = new DatabaseSync(dbPath, { readOnly: true })

/* One prepared statement per distinct SQL text, reused across every page:
   the per-entity loops below call the same few dozen queries thousands of
   times, and preparing each call re-parsed and re-planned it. A statement
   resets itself on each .all()/.get(), so reuse cannot leak a cursor. */
const statements = new Map()
const prepared = (sql) => {
  let statement = statements.get(sql)
  if (!statement) {
    statement = db.prepare(sql)
    statements.set(sql, statement)
  }
  return statement
}
const all = (sql, ...params) => prepared(sql).all(...params)
const one = (sql, ...params) => prepared(sql).get(...params) ?? null

/* Where winners start's comparison at every circuit (AF-133, AF-139),
   season by season: one reading, for every page that draws the block. */
const STARTS_BY_SEASON = all(STARTS_SEASONS)

/* A driver's standings, from a copy of v_standings_final. The view is
   evaluated whole for every query that reads it - its windows and CTEs run
   over all of `standings` before a driver filter applies - so each of ~915
   driver pages paid ~40 ms for a few rows, 35 s of the run. The file is
   read-only and does not change while this runs, so a second connection
   copies the view's rows once into an indexed TEMP table of the same name,
   which unqualified names resolve to first, and the shared STANDINGS query
   runs unchanged against it.

   Only that query reads the copy, and only while its ORDER BY s.year settles
   every row's place - one drivers' row per driver per season - because a tie
   is ordered by the plan, and a different plan would put the page out of step
   with the app's. The season and constructor tables do tie (Cooper's two
   1960 engines share fifth), and a copy reordered 40 season pages. If a
   driver ever holds two rows in a season, this falls back to the view. */
const standingsDb = new DatabaseSync(dbPath, { readOnly: true })
standingsDb.exec(`CREATE TEMP TABLE v_standings_final AS SELECT * FROM main.v_standings_final;
  CREATE INDEX temp.v_standings_final_driver ON v_standings_final (table_type, driver_id);`)
const driverYearTies = standingsDb
  .prepare(`SELECT COUNT(*) AS n FROM (SELECT 1 FROM v_standings_final WHERE table_type = 'drivers'
             GROUP BY driver_id, year HAVING COUNT(*) > 1)`)
  .get().n
const driverStandingsStatement = (driverYearTies === 0 ? standingsDb : db).prepare(STANDINGS)
const driverStandings = (id) => driverStandingsStatement.all(id)

/* The span the site describes itself by, read from the register rather than
   written down: the moment a calendar is announced for a season nobody has
   raced, the database covers a year further than any sentence here would. It
   is the same figure README.md's fig:season_span carries, and web/src/App.jsx
   prints it in the wordmark - the two renderers are compared on it. */
const { from: SPAN_FROM, to: SPAN_TO } = one('SELECT MIN(year) AS "from", MAX(year) AS "to" FROM seasons')
const SPAN = `${SPAN_FROM}–${SPAN_TO}`
// A run of seasons in prose and in a meta description: the year once when it
// was one season, never "2009–2009" (CD-55); "?" for an end nobody states and
// `open` for one still running. span() in lib/format.js is the app's cell
// form, which leaves a running end bare ("1950–") where a sentence says so.
const yearRun = (from, to, open = '?') =>
  (from ?? '?') === (to ?? open) ? String(from ?? '?') : `${from ?? '?'}–${to ?? open}`
// The version and build date, for the static footer: a search arrival's
// figures used to be undated until the app took over, so the page Google
// served carried numbers with no currency statement at all.
const META = Object.fromEntries(all('SELECT key, value FROM meta').map((r) => [r.key, r.value]))

/*
 * The digest of the file this page was built from, from the manifest the app
 * would have loaded it by.
 *
 * Neither `meta.version` nor `meta.built` identifies a file. VERSION moves on
 * a release, BUILT only on a harvest refresh, and the copy this site serves is
 * rebuilt on every deploy; on 2026-09-21 the served f1.db and the v2.24
 * release asset both read v2.24 / 2026-09-16 and were not the same database
 * (SD-24). The digest is, and prepare-assets.js has already computed it into
 * db-manifest.json - the same string the app's footer and citation read, so
 * the two renderers cannot disagree about which file they described.
 *
 * Fatal rather than degraded, and for the same reason the licence documents
 * are: `npm run build` is `assets && parquet && vite build && prerender`, so
 * the only way this file is missing here is a chain that did not run the step
 * that writes it, and 3,541 pages citing a version-and-date pair that names
 * two different databases is the state this change exists to end.
 */
const manifestPath = join(dist, 'db-manifest.json')
if (!existsSync(manifestPath)) {
  die('dist/db-manifest.json not found.\nRun the whole chain:  npm run build')
}
const MANIFEST = JSON.parse(readFileSync(manifestPath, 'utf8'))
if (!MANIFEST.digest || !MANIFEST.sha256) {
  die('dist/db-manifest.json carries no digest.\nEvery page cites it; prepare-assets.js writes it.')
}

// ------------------------------------------------------------------- html

const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/

const esc = (value) =>
  value === null || value === undefined ? '' : String(value).replace(/[&<>"']/g, (c) => ESCAPES[c])

/**
 * A figure, or an em dash.
 *
 * The database's central convention is that a blank is an unestablished fact
 * and never a zero, and the static pages have to keep that promise as
 * carefully as the app does. `0` is a real answer and prints as 0; null does
 * not become one on the way through here.
 */
const num = (value) =>
  value === null || value === undefined || value === '' ? '—' : esc(String(value))

const text = (value) => (value === null || value === undefined || value === '' ? '—' : esc(value))

const href = (path) => `${BASE}${String(path).replace(/^\//, '')}`
const link = (path, label) => `<a href="${esc(href(path))}">${esc(label)}</a>`
// The marks the app sets as tags beside a name - "sprint", "not yet run",
// "so far" - in the same words (lib/site.js), so the two renderers' cells
// read the same. A table's footer is the app's footer, printed in the same
// band inside its box (`footer` on table() below).
const tag = (word) => `<span class="tag">${esc(word)}</span>`

/** components/EntryNoteMark.jsx: the mark on a row whose entry carries a note (DA-46), spoken as where to look. */
const entryNoteMark = (row) =>
  hasEntryNote(row)
    ? ` <span aria-hidden="true">${esc(ENTRY_NOTE_MARK)}</span><span class="sr-only">${esc(ENTRY_NOTE_SPOKEN)}</span>`
    : ''

/** components/Milestones.jsx (PD-42): a race's milestones, a line each, the name a link. */
const milestonesHtml = (rows) => {
  const lines = milestones(rows)
  return lines.length
    ? `<ul class="milestones">${lines.map((line) => `<li>${esc(line.before)}${link(line.to.replace(/^\//, ''), line.name)}</li>`).join('')}</ul>`
    : ''
}
// An id shown as the database stores it - an engine's - is machine text, set
// in monospace as Season.jsx sets it (VD-91).
const idTag = (id) => `<span class="tag tag-id">${esc(id)}</span>`

/*
 * Dates, as components/Dates.jsx draws them but in the house format (CD-57;
 * docs/design-system.md section 5, *Dates*): "9 Mar 1997" in a <time> that
 * keeps the ISO day. A static file cannot know its reader, so it is written
 * once, with the month as a word, and the app rewrites it in the reader's
 * format when it takes over. A missing date is the em dash; a value that is
 * not a whole day is printed as held.
 */
const dateHtml = (iso, length = 'short') => {
  const shown = houseDate(iso, length)
  return shown === null ? text(iso) : `<time datetime="${esc(iso)}">${esc(shown)}</time>`
}

/** pages/OnThisDay.jsx's DayList (PD-42): one day's races, each with its day and who won it. */
const dayListHtml = (races) =>
  `<ul class="on-this-day">${races
    .map(
      (race) =>
        `<li>${dateHtml(race.date_iso)} \u00b7 ${link(`races/${race.year}/${race.round}`, race.gp_name)}${
          race.winner
            ? `${esc(DAY_WON_BY)}${race.winner_id ? link(`drivers/${race.winner_id}`, race.winner) : esc(race.winner)}${
                race.co_winner_id ? ` ${tag(SHARED)}` : ''
              }`
            : ''
        }</li>`,
    )
    .join('')}</ul>`

/** pages/OnThisDay.jsx's TodayRaces: the day's races, or the line saying there are none and the next day's. */
const todayRacesHtml = (races, today) => {
  const { rows: here, next } = onThisDay(races, today)
  if (here.length) return dayListHtml(here)
  return next.length ? `<p class="muted">${esc(NONE_TODAY)}</p>${dayListHtml(next)}` : ''
}

/** A race's weekend, or its day: the <time> carries the race's local day (lib/refresh.js's raceDay). */
const raceDatesHtml = (race) => {
  const shown = raceDates(race)
  return shown === null ? '—' : `<time datetime="${esc(raceDay(race))}">${esc(shown)}</time>`
}

/** A sentence with each ISO day in it drawn as a date, and the rest escaped (Dates.jsx's <Dated>). */
const dated = (sentence, length = 'long') =>
  dateSegments(sentence)
    .map((part) => (typeof part === 'string' ? esc(part) : dateHtml(part.iso, length)))
    .join('')

/** An instant on one zone's clock, in the house form, in a <time> holding the instant (Dates.jsx's <TimeText>). */
const timeHtml = (iso, zone) => {
  if (missing(iso)) return '—'
  const shown = houseTime(iso, zone)
  return shown === null ? text(iso) : `<time datetime="${esc(iso)}">${esc(shown)}</time>`
}

/** A declared date column's cell (`date` on the column; Dates.jsx's dateCell). */
const dateCellHtml = (column, row) => {
  const value = row[column.key]
  if (column.date === 'time') {
    const { iso, zone } = column.at(row)
    return timeHtml(iso, zone)
  }
  if (column.date === 'race') return raceDatesHtml(row)
  if (column.date === 'text') return missing(value) ? '—' : dated(value)
  return dateHtml(value, column.date)
}

/** prose(), with the ISO days in it drawn as dates. */
const datedProse = (value) => (value ? `<p class="measure">${dated(value)}</p>` : '')
const note = (value) => (value ? `<p class="faint">${esc(value)}</p>` : '')

/**
 * An explanation (AF-98), as components/Explain.jsx draws it: `text.line` in
 * place and the rest behind a disclosure named `text.how`. `line` and `more`
 * are the markup of a sentence with a link or a pill in it.
 */
const explain = (text, { className = 'note', line = esc(text.line), more = esc(text.more) } = {}) =>
  `<p class="${className}">${line}</p><details class="table-how explain"><summary>${esc(text.how)}</summary><p>${more}</p></details>`
/** A `more` in three parts around its link, as the app's pages draw theirs. */
const around = ([before, label, after], path) => `${esc(before)}${link(path, label)}${esc(after)}`

// `aligns` is the class per column — 'num', 'prose', a column's own
// `cellClass`, or nothing — the same classes DataTable puts on its cells, so a
// column of figures lines up and a column the stylesheet treats specially is
// not styled on one half of the site only.
//
// The two wrappers are DataTable's own (VD-01): `.table-wrap` draws the box
// and `.table-scroll` is what actually scrolls, and the static page used to
// spell a single `.tablewrap` doing both. One class means one set of rules —
// including the fade at the right edge, which is drawn on `.table-wrap` and
// so never reached the static page at all.
//
// `hidden` marks the columns DataTable takes out of the accessibility tree
// (a column's `ariaHidden`), header and cells alike.
//
// `rowHeaders` marks the columns whose cells are `<th scope="row">`, the ones
// that say which row this is (a column's `rowHeader`, AX-21), as DataTable's
// are; the smoke suite holds the two halves to the same positions.
//
// `fold` is DataTable's (VD-69), the rows' noun from FOLD_NOUN (CD-52): over
// FOLD_OVER rows the wrapper takes `is-folded` and the same <details> follows
// the table, every row still in the markup. Its summary carries an empty sr-only span that nameTables()
// fills with the heading above, as it fills the caption, which is the name
// the app puts there.
//
// `unfolded` is the reason a table over FOLD_OVER rows does not fold, one of
// UNFOLDED's (VD-82), as DataTable's prop of the same name is. A table over
// the threshold with neither is refused: every one is collected, with the
// page it was on, and the build stops before a page is written, naming them
// all - so the rule holds on every prerendered route, not only the routes the
// smoke suite visits.
//
// `footer` is the table's source line, the app's DataTable `footer`, drawn in
// the same band inside the box (docs/design-system.md section 3, the
// text-width rule, kind 2) rather than as a paragraph under it. The band
// holds no Copy or CSV here: those need a script, and the static page has
// none to give them.
//
// `groups` is lib/table.js's groupRuns() over the columns drawn (VD-106): a
// `<colgroup>` for each run and a row of heads above the column heads, a
// `<th scope="colgroup">` over a run with a label and an empty cell over one
// without, as DataTable writes them.
//
// `leaders` is one flag a row, true where the row is its table's leader: the
// row takes lib/table.js's LEADER class, as DataTable's `leader` writes it
// from the same predicate (VD-105).
const FOLD_NAME = '<span class="sr-only fold-name"></span>'
const foldFaults = []
let unplacedFaults = []
const table = (headers, rows, options = {}) => {
  if (!rows.length) return ''
  const { aligns = [], hidden = [], rowHeaders = [], fold = false, unfolded = null, footer = null, groups = null, leaders = [] } = options
  const fault = foldFault(rows.length, fold, unfolded)
  if (fault) {
    const heads = headers.map((h) => (typeof h === 'string' ? h : (h.label ?? h.html))).join(' | ')
    unplacedFaults.push(`${fault}: ${heads}`)
  }
  const folded = fold && folds(rows.length)
  const cls = (i, extra) => {
    const names = [aligns[i], extra].filter(Boolean).join(' ')
    return (names ? ` class="${esc(names)}"` : '') + (hidden[i] ? ' aria-hidden="true"' : '')
  }
  const cell = (c, i) => (rowHeaders[i] ? `<th scope="row"${cls(i)}>${c}</th>` : `<td${cls(i)}>${c}</td>`)
  const span = (n) => (n > 1 ? ` colspan="${n}"` : '')
  return [
    `<div class="table-wrap${folded ? ' is-folded' : ''}"><div class="table-scroll"><table>`,
    groups ? groups.map((run) => `<colgroup${run.span > 1 ? ` span="${run.span}"` : ''}></colgroup>`).join('') : '',
    '<thead>',
    groups
      ? `<tr class="groups">${groups
          .map((run) =>
            run.group ? `<th scope="colgroup"${span(run.span)} class="group">${esc(run.group)}</th>` : `<td${span(run.span)}></td>`,
          )
          .join('')}</tr>`
      : '',
    `<tr>${headers
      .map((h, i) => {
        // A keyed header adds its class to the column's own, and names
        // itself by its label alone (lib/table.js).
        const own = typeof h === 'string' || !h.className ? cls(i) : cls(i, h.className)
        const named = typeof h !== 'string' && h.label ? ` aria-label="${esc(h.label)}"` : ''
        return `<th scope="col"${own}${named}>${typeof h === 'string' ? esc(h) : h.html}</th>`
      })
      .join('')}</tr></thead>`,
    '<tbody>',
    rows.map((cells, r) => `<tr${leaders[r] ? ` class="${LEADER}"` : ''}>${cells.map(cell).join('')}</tr>`).join(''),
    '</tbody></table></div>',
    folded
      ? `<details class="table-fold"><summary><span class="fold-more">${esc(foldMore(rows.length, fold))}</span><span class="fold-less">${esc(FOLD_LESS)}</span>${FOLD_NAME}</summary></details>`
      : '',
    footer ? `<div class="table-foot"><span>${esc(footer)}</span></div>` : '',
    '</div>',
  ].join('')
}

/**
 * A table from a page's own column list — web/src/queries/*, the list the
 * app's DataTable renders — so the headers, their order and what each cell
 * says are the app's by construction rather than by a second transcription
 * (PD-02, CR-23, CR-24). `links` gives the HTML for a cell the app renders
 * as a link, by column key; every other cell is the column's own `text`
 * formatter or lib/format.js's text(), which is what DataTable prints too.
 */
// A column with a React-only `render` and no `text` falls back to the
// formatted raw value here; a render that changes the text must come with a
// matching `text`, or the two renderers part.
const fromColumns = (declared, rows, links = {}, { fold = false, unfolded = null, footer = null, leader = null } = {}) => {
  // The default set, never the full one: a column declared `optional` waits
  // for a reader to ask for it, in the app, through `?cols=` (IA-23). The
  // phone default is the same table with the columns it leaves out marked
  // WIDE_ONLY, which app.css hides at the width lib/table.js names.
  const columns = defaultColumns(declared)
  // The columns every row agreed on are said once above the table and dropped
  // from it (VD-29). The candidates are declared on the column, in the same
  // queries module this half and the app both read, so the two cannot lose
  // different columns - `links` and the app's renders are two lists, and
  // deriving it from each of them separately is what once put a nine-column
  // static table under a ten-column app one.
  // A declared column this half draws as a link is a contradiction - the flag
  // says the cell is its text - and it is the failure the flag exists to make
  // impossible, so it stops the build on the page where it happens rather than
  // shipping a table the app does not have.
  for (const c of columns) {
    if (c.collapse === true && Object.hasOwn(links, c.key)) {
      die(`prerender: column "${c.key}" declares collapse: true and is rendered as a link here`)
    }
  }
  const grouping = groupFault(declared)
  if (grouping) die(`prerender: ${grouping}`)
  const { columns: kept, shared: constants } = shared(columns, rows)
  const line = constants.length ? `<p class="table-shared">${esc(sharedLine(constants, rows.length))}</p>` : ''
  return (
    line +
    table(
      // A column marked ariaHidden has an empty header, hidden with its cells,
      // as the app's does: the classification's rail (AX-12).
      // A column that prints codes links its header to the glossary, as the
      // app's does (lib/table.js): the static race pages are where most
      // readers arrive, and they are the pages the codes are on.
      kept.map((c) => {
        if (c.ariaHidden) return { html: '' }
        const key = glossaryKey(c)
        if (!key) return c.label
        const mark = `<a class="key" href="${esc(href(key.to))}" aria-label="${esc(key.name)}" title="${esc(key.name)}"></a>`
        return {
          html: key.first ? `${mark}${esc(c.label)}` : `${esc(c.label)}${mark}`,
          className: 'keyed',
          label: key.header,
        }
      }),
      rows.map((row) =>
        kept.map((c) => {
          const value = row[c.key]
          // Own properties only: a column keyed `constructor` would otherwise
          // find Object.prototype.constructor and print "[object Object]".
          if (Object.hasOwn(links, c.key)) return links[c.key](value, row)
          if (c.date) return dateCellHtml(c, row)
          return esc(c.text ? c.text(value, row) : formatted(value))
        }),
      ),
      {
        aligns: kept.map((c) =>
          [c.align, c.cellClass, onPhone(c, declared) ? null : WIDE_ONLY].filter(Boolean).join(' '),
        ),
        hidden: kept.map((c) => c.ariaHidden === true),
        rowHeaders: kept.map((c) => c.rowHeader === true),
        fold,
        unfolded,
        footer,
        groups: groupRuns(kept),
        leaders: leader ? rows.map((row) => leader(row)) : [],
      },
    )
  )
}

/**
 * Label/value rows, as components/Page.jsx's <Fields> draws them.
 *
 * This was `.facts`, a two-column grid with thirty lines of `#prerendered`
 * CSS describing a shape nothing else on the site had — so the same rows
 * were a bordered panel here and a run of hairline-ruled rows in the app,
 * and a reader watched the page change shape when the database opened
 * (VD-01). The markup is the app's now and app.css's `.fields` draws both.
 *
 * A pair whose value is not held is still DROPPED rather than dashed, which
 * is what this has always done and is a decision about what each page says
 * rather than about its shape; the call sites that want a dash already ask
 * for one through text().
 */
// `paired` sets two facts to a row at desktop width (app.css says where).
/**
 * /data's identifier policy (DA-25), as Data.jsx draws it: the sentence with
 * its backticked pieces as code, the stable tables and the natural keys as
 * fields - the em dash for a row the file does not carry - and where to read
 * all three.
 */
const idPolicyHtml = ({ note, stable, keys }) => {
  const coded = (names, joiner) =>
    names === null
      ? `<span class="empty">${EMPTY}</span>`
      : names.length === 0
        ? 'None'
        : names.map((name) => `<code>${esc(name)}</code>`).join(esc(joiner))
  const sentence = note
    ? `<p class="measure">${codeSpans(note)
        .map(({ text, code }) => (code ? `<code>${esc(text)}</code>` : esc(text)))
        .join('')}</p>`
    : ''
  return `${sentence}
      ${fields([
        ['Stable ids', coded(stable, ', ')],
        ['Natural keys', coded(keys, '; ')],
      ])}
      <p class="measure">All three are rows of <code>meta</code>: <code>${esc(ID_QUERY)}</code> reads them. The README
        sets the policy out table by table, under <a href="${esc(ID_README)}">Identifiers</a>.</p>`
}

const fields = (pairs, { paired = false } = {}) => {
  const kept = pairs.filter(([, value]) => value !== null && value !== undefined && value !== '')
  if (!kept.length) return ''
  return `<dl class="fields${paired ? ' fields-paired' : ''}">${kept
    .map(([label, value]) => `<dt>${esc(label)}</dt><dd>${value}</dd>`)
    .join('')}</dl>`
}

/**
 * Headline figures as tiles, as components/Page.jsx's <Stats> draws them.
 *
 * The complaint VD-01 was filed on: the app opens a page on a strip of
 * tiles and the static half opened the same page on a key/value table, so
 * the first thing a reader saw was replaced by a different thing the moment
 * the database opened. Same element, same `data-lead` and `data-kind`, so
 * the two ranks VD-28 gave the app reach the static page too.
 *
 * A null value is a figure nobody has established and is the em dash, as
 * it is there (VD-88); a null in place of a tile is a tile that does not
 * apply, and is skipped. The strip is named TILE_STRIP_NAME on a group
 * around it, as <Stats> names it. `value` is HTML, as everywhere else in
 * this file; `label` and `note` are text, and `noteDates` is a race row.
 */
const stats = (items) => {
  const shown = items.filter(Boolean)
  if (!shown.length) return ''
  const ranked = shown.some((item) => item.lead)
  // The count app.css chooses the columns from, as <Stats> writes it (VD-79).
  return `<div role="group" aria-label="${esc(TILE_STRIP_NAME)}"><dl class="stats"${ranked ? ' data-ranked=""' : ''} style="--tiles: ${shown.length}">${shown
    .map(
      ({ label, value, note, noteDates, lead, kind }) =>
        `<div${lead ? ' data-lead=""' : ''}${kind ? ` data-kind="${esc(kind)}"` : ''}>` +
        `<dt>${esc(label)}</dt><dd>${unestablished({ value }) ? `<span class="empty">${EMPTY}</span>` : value}${noteDates ? `<small>${raceDatesHtml(noteDates)}</small>` : note ? `<small>${esc(note)}</small>` : ''}</dd></div>`,
    )
    .join('')}</dl></div>`
}

/**
 * A strip built as data in a queries/*.js module, drawn as the app's <Stats>
 * draws it (VD-49): its links by their `href` or `links`, a number as the
 * app formats it, a `quiet` value in the class the app gives it. Each
 * page's strip is the app's own list, from the module its page reads, so
 * this file draws a strip and never writes one. lib/tiles.js says what each
 * field means.
 */
const tileValueHtml = (item) => {
  if (item.date) return dateHtml(item.value)
  const drawn = tileSegments(item)
    .map(({ label, href }) => {
      const shown = typeof label === 'number' ? formatted(label) : label
      return href ? link(href, shown) : esc(shown)
    })
    .join(esc(TILE_JOIN))
  return item.quiet ? `<span class="muted tile-quiet">${drawn}</span>` : drawn
}

const tiles = (items) =>
  stats(
    items.map((item) => {
      if (!item) return null
      // Not established: stats() draws the em dash, with no link to follow.
      if (unestablished(item)) return { ...item, value: null }
      return { ...item, value: tileValueHtml(item) }
    }),
  )

// `.measure` is the app's class for a paragraph held to a readable line, and
// the static page's prose takes it rather than `#prerendered p` holding every
// paragraph on the page to the measure and recolouring it besides (VD-01).
const prose = (value) => (value ? `<p class="measure">${esc(value)}</p>` : '')

// A standing-out note, as components/Page.jsx's <Note> draws it: a ruled
// panel, not a paragraph. Four of these read as ordinary prose on the static
// page while the app set them apart, which is the same second vocabulary
// VD-01 is about.
const noteBox = (head, body) => `<div class="note-box"><strong>${esc(head)}</strong> ${esc(body)}</div>`
// The same box with the ISO days in its body drawn as dates (CD-57), for a
// body the app draws through <Dated>.
const datedNoteBox = (head, body) => `<div class="note-box"><strong>${esc(head)}</strong> ${dated(body)}</div>`
// The season's calendar to subscribe to (SD-28), as components/CalendarNote.jsx draws it.
const calendarNote = ({ follows = false } = {}) =>
  `<p class="measure${follows ? ' follows' : ''}">${esc(CALENDAR_NOTE)} <a href="${esc(subscribeUrl(`${ORIGIN}${href(CALENDAR_FILE)}`))}">${esc(CALENDAR_SUBSCRIBE_TEXT)}</a>, or give one the address of <a href="${esc(href(CALENDAR_FILE))}">${esc(CALENDAR_FILE_TEXT)}</a>.</p>`

// What DataTable puts in place of a table it has no rows for. Without it a
// heading stands alone announcing a table that is not there — which is what
// a season not yet run looked like.
// The same words as DataTable's default, decided once: the static page and
// the app render the same section, and smoke.mjs compares them (CD-17).
const EMPTY_STATE = '<p class="state is-empty">No rows here.</p>'

// A Section's heading with the count beside it, as components/Page.jsx writes
// it — including the text-node space, because the visible gap is CSS and the
// accessible name is the text: "Open gaps12" is what a heading-by-heading
// reader was given the last time somebody left it out.
const heading = (title, count, id = null) =>
  `<h2${anchored(id)}>${esc(title)}${count === null || count === undefined ? '' : ` <span class="count">${esc(count)}</span>`}</h2>`

/** An h2's address, where a page's *On this page* strip links to it (IA-30). */
const anchored = (id) => (id ? ` id="${esc(id)}"` : '')

/**
 * The *On this page* strip (IA-30), as Page.jsx's <OnThisPage> draws it:
 * lib/wayfinding.js's list for the page, as links to the sections' ids.
 * sectioned() leaves it standing as a block of the page, as the app has it.
 */
const onThisPage = (sections) =>
  sections.length < 2
    ? ''
    : `<nav class="on-this-page" aria-labelledby="on-this-page"><p id="on-this-page">${esc(ON_THIS_PAGE)}</p><ol>${sections
        .map(({ id, label }) => `<li><a href="#${esc(id)}">${esc(label)}</a></li>`)
        .join('')}</ol></nav>`

/**
 * The safety milestones, as Eras.jsx draws them: a dated timeline, not a
 * table.
 *
 * The static eras page carried the eras and seven tables and simply left this
 * section out, so the one part of that page that is a narrative was the one
 * part a reader without JavaScript never saw (VD-01). `.timeline` is the
 * app's own rule and the markup is its own markup, so nothing here needs a
 * style of its own.
 */
const timeline = (milestones) =>
  milestones.length
    ? `${heading('Safety', milestones.length)}<div class="timeline">${milestones
        .map(
          (m) =>
            `<article><h3>${esc(m.milestone)}<span class="years">${esc(m.year)}</span></h3>${
              m.trigger_event
                ? `<p class="faint small"><strong>After:</strong> ${esc(m.trigger_event)}</p>`
                : ''
            }${m.description ? `<p class="measure">${esc(m.description)}</p>` : ''}</article>`,
        )
        .join('')}</div>`
    : ''

/**
 * A figure, as charts/Figure.jsx frames one, in its one grammar (VD-80):
 * named for the heading above it, which `name` repeats and the page has
 * already written, with no title of its own; the drawing where this file
 * can draw one; the method note under it; and, always, a table of the same
 * numbers, with what it holds that the drawing does not said beneath it.
 *
 * Most drawings are not here — a React component reading a layout this
 * file has no way to run — and that is the whole of what the static half is
 * missing; grid to flag and the stints are drawn, from layouts both halves
 * share, and so are the three lead charts and home's rounds per season
 * (VD-123), which leadFigure() below frames as the app does, their numbers
 * behind its disclosure. THE TABLE IS NOT A FALLBACK, in Figure.jsx's own words: it is the
 * copy of the figure that a keyboard, a screen reader and anything pasting
 * it elsewhere can actually use, and it is what both halves carry. It is
 * open here rather than behind the app's disclosure, because there is no
 * chart above it to be the thing on display.
 */
// What the numbers hold that the plot does not draw is their table's own
// source line, in that table's band (`footer` on fromColumns), as Figure.jsx
// passes `table.footer` to DataTable (VD-86); the figure prints none of its own.
// A `finding` and its `kicker` (the annotation pattern, VD-121) are set over
// the figure, as Figure.jsx sets them: Grid to flag's (VD-113).
const figure = (name, figureNote, body, { plot = '', finding = null, kicker = null } = {}) =>
  `${finding ? `<p class="figure-finding">${esc(finding)}</p>${kicker ? `<p class="figure-kicker">${esc(kicker)}</p>` : ''}` : ''}<figure class="figure" aria-label="${esc(name)}">${plot ? `<div class="figure-body">${plot}</div>` : ''}<p class="figure-note"><span>${esc(
    figureNote,
  )}</span></p>${body}</figure>`

/*
 * Grid to flag (PD-30), drawn: charts/GridFlag.jsx's elements and classes,
 * from the layout charts/gridFlag.js gives both renderers, at the width the
 * app draws at before it has measured. The first chart this half draws
 * rather than tabulates, which it can only because the layout is a function
 * of the rows and not of a DOM. Every string in it is escaped; the numbers
 * are numbers the layout rounded.
 *
 * The static drawing does not re-measure. It keeps the size it was laid out
 * at rather than stretching, which would set its text half as large again
 * in a 1,000 px column (`.grid-flag-static` in app.css); below 640 px it
 * scales down, text with it, until the app replaces it at the width it
 * occupies. The table under it is the same at every width.
 */
const gridFlagSvg = (layout, label) => {
  if (!layout) return ''
  const t = (cls, x, y, value, extra = '') =>
    `<text class="${cls}" x="${x}" y="${y}"${extra}>${esc(value)}</text>`
  const mid = ' dominant-baseline="middle"'
  return `<div class="plot-holder"><svg class="grid-flag grid-flag-static" width="${layout.width}" height="${layout.height}" viewBox="0 0 ${layout.width} ${layout.height}" role="img" aria-label="${esc(label)}">${layout.ticks
    .map(
      (tick) =>
        `<g><line class="grid-line" x1="${tick.x}" x2="${tick.x}" y1="${layout.top}" y2="${layout.bottom}"/>${t(
          'axis-text',
          tick.x,
          layout.tickY,
          tick.value,
          ' text-anchor="middle"',
        )}</g>`,
    )
    .join('')}${t('axis-text', (layout.start + layout.finish) / 2, layout.axisY, GRID_FLAG_HEADS.axis, ' text-anchor="middle"')}${t(
    'axis-text',
    layout.gridX,
    layout.headY,
    GRID_FLAG_HEADS.grid,
    ' text-anchor="end"',
  )}${t('axis-text', layout.labelX, layout.headY, GRID_FLAG_HEADS.result)}${layout.cars
    .map(
      (car) =>
        `<g class="${flagCarClass(car)}">${t('axis-text', layout.gridX, car.y1, car.grid, ` text-anchor="end"${mid}`)}` +
        `<line class="flag-line" x1="${car.x1}" y1="${car.y1}" x2="${car.x2}" y2="${car.y2}"/>` +
        `<circle class="flag-start" cx="${car.x1}" cy="${car.y1}" r="2.5"/>` +
        (car.leader ? `<line class="flag-leader" x1="${car.leader.from}" y1="${car.y2}" x2="${car.leader.to}" y2="${car.y2}"/>` : '') +
        (car.out
          ? `<path class="flag-cross" d="${crossPath(car.x2, car.y2)}"/>`
          : `<circle class="flag-end" cx="${car.x2}" cy="${car.y2}" r="2.5"/>`) +
        `${t('axis-text flag-result', layout.labelX, car.y2, car.result, mid)}${t('flag-name', layout.nameX, car.y2, car.name, mid)}</g>`,
    )
    .join('')}${layout.notes.map((note) => t('flag-note', note.x, note.y, note.text, ` text-anchor="${note.anchor}"${mid}`)).join('')}</svg></div>`
}

/*
 * The registers' small multiples (VD-54), drawn: charts/Spark.jsx's elements
 * and classes, from the layouts charts/spark.js gives both renderers. `label`
 * is the column's text for the row - the picture's <title>, which names it - and
 * the cell is that text alone where there is nothing to draw, as the app's is.
 */
const sparkSvg = (layout, label, marks) =>
  layout
    ? `<svg class="spark" width="${layout.width}" height="${layout.height}" viewBox="0 0 ${layout.width} ${layout.height}" role="img"><title>${esc(label)}</title>${marks(layout)}</svg>`
    : esc(label)

const titleRaceSvg = (value, label) =>
  sparkSvg(
    titleRaceLayout(value),
    label,
    (l) =>
      `<line class="spark-zero" x1="0" x2="${l.width}" y1="${l.zero}" y2="${l.zero}"/><path class="spark-line" d="${l.line}"/><circle class="spark-end" cx="${l.end.x}" cy="${l.end.y}" r="2"/>`,
  )

// A season's races by round (VD-106), on a driver's and a constructor's
// seasons: charts/Spark.jsx's ByRoundSpark.
const byRoundSvg = (value, rounds, label) =>
  sparkSvg(
    byRoundLayout(value, rounds),
    label,
    (l) =>
      `<line class="spark-track" x1="0" x2="${l.width}" y1="${l.track}" y2="${l.track}"/>${l.bars
        .map((b) => `<rect class="spark-run" x="${b.x}" y="${b.y}" width="${b.width}" height="${b.height}"/>`)
        .join('')}${l.ticks
        .map((t) => `<rect class="spark-miss" x="${t.x}" y="${t.y}" width="${t.width}" height="${t.height}"/>`)
        .join('')}`,
  )

const seasonsRacedSvg = (value, first, last, label) =>
  sparkSvg(
    seasonsRacedLayout(value, first, last),
    label,
    (l) =>
      `<line class="spark-track" x1="0" x2="${l.width}" y1="${l.track}" y2="${l.track}"/>${l.runs
        .map((run) => `<rect class="spark-run" x="${run.x}" y="${l.bar.y}" width="${run.width}" height="${l.bar.height}"/>`)
        .join('')}`,
  )

/*
 * Stint windows (PD-56), drawn: charts/Stints.jsx's elements and classes,
 * from the layout charts/stints.js gives both renderers, at the width the
 * app draws at before it has measured - grid to flag's arrangement above,
 * and `.grid-flag-static`'s sizing (app.css) for the same reason. The pit
 * wave (AF-134) is drawn above the bars, after the axis, as the app does.
 */
const stintsSvg = (layout, label) => {
  if (!layout) return ''
  const t = (cls, x, y, value, extra = '') =>
    `<text class="${cls}" x="${x}" y="${y}"${extra}>${esc(value)}</text>`
  const mid = ' dominant-baseline="middle"'
  return `<div class="plot-holder"><svg class="stints grid-flag-static" width="${layout.width}" height="${layout.height}" viewBox="0 0 ${layout.width} ${layout.height}" role="img" aria-label="${esc(label)}">${layout.ticks
    .map(
      (tick) =>
        `<g><line class="grid-line" x1="${tick.x}" x2="${tick.x}" y1="${layout.top}" y2="${layout.bottom}"/>${t(
          'axis-text',
          tick.x,
          layout.tickY,
          tick.value,
          ' text-anchor="middle"',
        )}</g>`,
    )
    .join('')}${t('axis-text', (layout.start + layout.finish) / 2, layout.axisY, STINT_HEADS.axis, ' text-anchor="middle"')}<g class="stint-wave">${t(
    'axis-text stint-wave-head',
    layout.wave.headX,
    layout.wave.headY,
    layout.wave.head,
  )}<line class="stint-wave-base" x1="${layout.start}" x2="${layout.finish}" y1="${layout.wave.base}" y2="${layout.wave.base}"/>${layout.wave.columns
    .map((c) => `<rect class="stint-wave-lap" x="${c.x}" y="${c.y}" width="${c.width}" height="${c.height}"/>`)
    .join('')}</g>${layout.cars
    .map(
      (car) =>
        `<g class="${car.out ? 'stint-car stint-out' : 'stint-car'}">` +
        t('axis-text stint-result', layout.resultX, car.y, car.result, ` text-anchor="end"${mid}`) +
        t('stint-name', layout.nameX, car.y, car.name, mid) +
        car.stints
          .map((s) => `<rect class="stint" x="${s.x}" y="${car.barY}" width="${s.width}" height="${layout.bar}"><title>${esc(s.title)}</title></rect>`)
          .join('') +
        car.stints.map((s) => (s.laps ? t('axis-text stint-laps', s.lapsX, car.lapsY, s.laps, ' text-anchor="middle"') : '')).join('') +
        car.stops
          .map(
            (x, i) =>
              `<g class="stint-tick"><title>${esc(car.titles[i])}</title><rect class="stint-stop-target" x="${car.targets[i]}" y="${car.barY - 3}" width="${layout.stopTarget.width}" height="${layout.stopTarget.height}"/><line class="stint-stop" x1="${x}" x2="${x}" y1="${car.barY - 3}" y2="${car.barY + layout.bar + 3}"/></g>`,
          )
          .join('') +
        (car.cross ? `<path class="stint-cross" d="${car.cross}"/>` : '') +
        '</g>',
    )
    .join('')}</svg></div>`
}

/*
 * THE LEAD CHARTS (VD-73): a driver's championship finishes, a team's wins
 * by season and a season's title race, drawn - DotPlot.jsx's, ColumnChart's
 * and LineChart's elements and classes, from the layouts charts/dotPlot.js,
 * columnChart.js and lineChart.js give both renderers, and from the figures
 * queries/driver.js, constructor.js and season.js work out for both. Until
 * these, the static page left the charts out, so the first screen changed
 * shape at the handover and a reader with no database never saw the figure
 * the page is laid out around.
 *
 * WHAT DOES NOT MATCH, AND WHY. The app draws at the width it measures; this
 * half cannot measure, so it lays the drawing out at LEAD_WIDTH - a little
 * over the 477 px the slot gives a plot at 1440 - or, for a chart that leads
 * at the full width, COLUMN_WIDTH, the app's own width before it has
 * measured; and it sets the plot's height to the app's (`.plot-static` in
 * app.css). The box is the app's at every width, so nothing under it moves
 * at the handover; the drawing inside is
 * scaled down to fit a narrower one, text with it, and centred in a wider
 * one, until the app replaces it at the width it occupies. The x-axis ticks
 * are the ones that width allows. Nothing here answers a pointer or a key:
 * the hover box and the arrow keys are the app's, and the numbers are in
 * the table under the drawing in both halves.
 *
 * A PHONE'S WIDTH (VD-102). Scaled into a phone's box - some 250 px at a
 * 320 px screen - the drawing laid out at 480 shrank to about 0.5 and the
 * one at 640 to about 0.4, axis text with it, and a reader with no
 * JavaScript kept it so. So each lead chart is drawn twice, at its width
 * and at PHONE_WIDTH, in a holder app.css makes a container, and the box's
 * own width chooses which one shows. The wide drawing fills the box's
 * width scaled by box/width, the phone one fills phone/box of it unscaled,
 * and the two fractions meet at the square root of the widths' product -
 * 379 px beside 480, 438 beside 640 - so the phone drawing shows below
 * that and the wide one from it (`.plot-pair` in app.css).
 * Both are the app's height, so the box does not change with the choice.
 */
const LEAD_WIDTH = 480
const COLUMN_WIDTH = 640
const PHONE_WIDTH = 300
// The class app.css chooses a pair's drawing by, for each width laid out.
const PAIR_CLASS = { [LEAD_WIDTH]: 'plot-pair-slot', [COLUMN_WIDTH]: 'plot-pair-column' }

// Two places are enough for a pixel; the layouts' own numbers run to
// fifteen, which on a 77-column chart is most of the markup.
const px = (value) => Number(value.toFixed(2))
const tidy = (path) => path.replace(/\s+/g, ' ').replace(/-?\d+\.\d{3,}/g, (n) => String(px(Number(n))))

// A colour pair as own.js hands it to an element: the two custom
// properties `.livery-series` resolves per theme, and the class with them.
const pairStyle = (colour) => esc(`--livery-light: ${colour.light}; --livery-dark: ${colour.dark}`)
// components/RacePodium.jsx's PodiumSlabs (VD-108): one slab from
// lib/podium.js's slab(), and the three of them, first to third in the
// markup and stood by app.css - a race page's podium, and home's last race
// since the homepage review's round two.
const slabHtml = (s) => {
  const owned = s.vars
    ? ` livery-series" style="${esc(
        Object.entries(s.vars)
          .map(([name, value]) => `${name}: ${value};`)
          .join(' '),
      )}`
    : ' race-slab-plain'
  const time = s.time ? ` <span class="race-slab-time num"><span class="sr-only">${esc(s.timeSaid)} </span>${esc(s.time)}</span>` : ''
  const move = s.move
    ? ` <span class="race-slab-move ${s.move.kind}"><span aria-hidden="true">${esc(s.move.text)}</span><span class="sr-only">${esc(s.move.said)}</span></span>`
    : ''
  return `<li class="race-slab race-slab-${s.place}${owned}"><span class="race-slab-num" aria-hidden="true">${esc(s.numeral)}</span> <span class="race-slab-first">${esc(
    s.first,
  )}</span> <span class="race-slab-surname">${s.href ? link(s.href, s.surname) : esc(s.surname)}</span> <span class="race-slab-meta"><span>${esc(
    s.meta,
  )}</span>${time}${move}</span></li>`
}
const slabsHtml = (steps) =>
  `<ol class="race-slabs" aria-label="${esc(PODIUM_LABEL)}">${steps.map(slab).map(slabHtml).join('')}</ol>`

const ownAttrs = (colour) => (colour ? ` class="livery-series" style="${pairStyle(colour)}"` : '')

// The <svg> every lead plot opens with: the app's viewBox at the width laid
// out, its height, and its name; `size` is which of a pair it is (VD-102).
const plotSvg = (layout, label, body, size = null) =>
  `<svg class="plot-static${size ? ` plot-static-${size}` : ''}" style="--plot-height: ${layout.height}px" width="${layout.width}" height="${layout.height}" viewBox="0 0 ${layout.width} ${layout.height}" role="img" aria-label="${esc(label)}">${body}</svg>`

const yAxis = (layout) =>
  layout.yTicks
    .map(
      (tick) =>
        `<g><line class="grid-line" x1="${px(layout.left)}" x2="${px(layout.right)}" y1="${px(tick.y)}" y2="${px(tick.y)}"/><text class="axis-text" x="${px(
          layout.labelX,
        )}" y="${px(tick.y)}" text-anchor="end" dominant-baseline="middle">${esc(tick.text)}</text></g>`,
    )
    .join('')

/* A lead chart's holder and its two drawings (VD-102): `draw(width, size)`
   gives one at a width, or '' where the chart has nothing to draw. A width
   with no phone drawing beside it, or a phone drawing with nothing to draw,
   leaves the one drawing alone in a plain holder, shown at every width. */
const plotPair = (width, draw, colour = null) => {
  const wide = draw(width, 'wide')
  if (!wide) return ''
  const phone = PAIR_CLASS[width] ? draw(PHONE_WIDTH, 'phone') : ''
  const pair = phone ? ` plot-pair ${PAIR_CLASS[width]}` : ''
  const own = colour ? ` livery-series" style="${pairStyle(colour)}` : ''
  return `<div class="plot-holder${pair}${own}">${wide}${phone}</div>`
}

const xAxis = (layout) =>
  layout.xTicks
    .map((tick) => `<text class="axis-text" x="${px(tick.x)}" y="${px(layout.tickY)}" text-anchor="middle">${esc(tick.text)}</text>`)
    .join('')

/* DotPlot.jsx at rest: a career's line under everything (VD-124), the halo
   on a flagged dot, then the dots, each in its own colour's group where it
   has one, hollow in ink where it has none, and the numbered markers. */
const dotPlotSvg = (chart, width) => plotPair(width, (w, size) => dotPlotDrawing(chart, w, size))
const dotPlotDrawing = (chart, width, size) => {
  const layout = dotPlotLayout({ ...chart, width })
  if (!layout) return ''
  const paint = (d) => (d.colour ? 'var(--livery)' : INK)
  const line = layout.linePath
    ? `<g${ownAttrs(layout.lineColour)}><path class="career-line" d="${tidy(layout.linePath)}" fill="none" stroke="${
        layout.lineColour ? 'var(--livery)' : INK
      }" stroke-linejoin="round" stroke-linecap="round"/></g>`
    : ''
  const halos = layout.points
    .filter(({ d }) => d.mark)
    .map(
      ({ d, cx, cy }) =>
        `<g${d.colour ? ownAttrs(d.colour) : ''}><circle class="${d.hollow ? 'mark-halo mark-halo-hollow' : 'mark-halo'}" cx="${px(cx)}" cy="${px(cy)}" r="8.5" fill="none"${
          d.hollow ? '' : ` stroke="${paint(d)}"`
        }/></g>`,
    )
    .join('')
  const dots = layout.points
    .map(
      ({ d, cx, cy }) =>
        `<g${d.colour ? ownAttrs(d.colour) : ''}><circle class="${d.hollow ? 'mark-hollow' : 'mark-ring'}" cx="${px(cx)}" cy="${px(cy)}" r="4.5" fill="${
          d.hollow ? 'none' : paint(d)
        }"/></g>`,
    )
    .join('')
  const markers = layout.markers.map(markerSvg).join('')
  return plotSvg(layout, chart.label, `${yAxis(layout)}${xAxis(layout)}${line}${halos}${dots}${markers}`, size)
}

/* ColumnChart.jsx at rest: the shaded bands under everything, the columns
   in the entity's colour or in ink, a marked one in the accent and a hollow
   one outlined, a season of nothing as a dashed stub on the baseline, what
   is still ahead of a column dashed over it, a title's square under it, the
   printed values over theirs, the labelled seasons under the axis, and the
   numbered markers over the columns (VD-123, VD-125). */
const columnSvg = (chart, colour, width) => plotPair(width, (w, size) => columnDrawing(chart, colour, w, size), colour)
const columnDrawing = (chart, colour, width, size) => {
  const layout = columnLayout({ ...chart, width })
  if (!layout) return ''
  const paint = (d) => (d.hollow ? 'none' : colour ? 'var(--livery)' : d.mark ? MARK : INK)
  const bands = layout.bands
    .map((b) => `<rect class="plot-band" x="${px(b.x)}" y="${px(b.y)}" width="${px(b.width)}" height="${px(b.height)}"/>`)
    .join('')
  const columns = layout.columns
    .map(
      (c) =>
        `<g>${
          c.zero
            ? `<line class="column-zero" x1="${px(c.zero.x1)}" x2="${px(c.zero.x2)}" y1="${px(c.zero.y)}" y2="${px(c.zero.y)}" stroke="${
                paint(c.d) === 'none' ? INK : paint(c.d)
              }"/>`
            : `<path${c.d.hollow ? ' class="column-hollow"' : ''} d="${tidy(c.path)}" fill="${paint(c.d)}"/>`
        }${
          c.square
            ? `<rect class="column-title" x="${px(c.square.x)}" y="${px(c.square.y)}" width="${px(c.square.size)}" height="${px(c.square.size)}"/>`
            : ''
        }${
          c.ahead !== null
            ? `<line class="column-ahead" x1="${px(c.ahead.x)}" x2="${px(c.ahead.x)}" y1="${px(c.ahead.y1)}" y2="${px(c.ahead.y2)}" stroke="${paint(c.d)}" stroke-width="${px(c.ahead.width)}"/>`
            : ''
        }${
          c.value !== null ? `<text class="value-text" x="${px(c.centre)}" y="${px(c.top - 6)}" text-anchor="middle">${esc(c.value)}</text>` : ''
        }${c.label !== null ? `<text class="axis-text" x="${px(c.centre)}" y="${px(layout.tickY)}" text-anchor="middle">${esc(c.label)}</text>` : ''}</g>`,
    )
    .join('')
  const markers = layout.markers.map(markerSvg).join('')
  return plotSvg(layout, chart.label, `${bands}${yAxis(layout)}${columns}${markers}`, size)
}

/* A numbered marker as LineChart.jsx and ColumnChart.jsx draw one (VD-121,
   VD-123): the hairline from its point, where it has one, and the disc. */
const markerSvg = (m) =>
  `<g class="anno-marker">${
    m.leader ? `<line x1="${px(m.leader.x1)}" y1="${px(m.leader.y1)}" x2="${px(m.leader.x2)}" y2="${px(m.leader.y2)}"/>` : ''
  }<circle cx="${px(m.cx)}" cy="${px(m.cy)}" r="${MARKER.r}"/><text x="${px(m.cx)}" y="${px(m.cy)}" text-anchor="middle" dominant-baseline="central">${m.n}</text></g>`

/* LineChart.jsx at rest: the shaded bands under everything, each line in
   its slot's dash with its end marked, each end's name and value in the
   gutter on its hairline, and the numbered markers over the lines (VD-121). */
const lineSvg = (chart, width) => plotPair(width, (w, size) => lineDrawing(chart, w, size))
const lineDrawing = (chart, width, size) => {
  const layout = lineLayout({ ...chart, width })
  if (!layout) return ''
  const bands = layout.bands
    .map((b) => `<rect class="plot-band" x="${px(b.x)}" y="${px(b.y)}" width="${px(b.width)}" height="${px(b.height)}"/>`)
    .join('')
  const labels = layout.lines
    .filter(({ end }) => end)
    .map(({ end: { label } }) => {
      const at = (y) => `x="${px(label.x)}" y="${px(y)}"`
      const words = label.stacked
        ? `<tspan class="end-name" ${at(label.nameY)}>${esc(label.name)} </tspan><tspan ${at(label.valueY)}>${esc(label.value)}</tspan>`
        : label.name
          ? `<tspan class="end-name">${esc(label.name)}</tspan> ${esc(label.value)}`
          : esc(label.value)
      return `<g class="end-label"><polyline points="${label.leader.map(([x, y]) => `${px(x)},${px(y)}`).join(' ')}" fill="none"/><text${
        label.name ? '' : ' class="alone"'
      } x="${px(label.x)}" y="${px(label.y)}" dominant-baseline="middle">${words}</text></g>`
    })
    .join('')
  const markers = layout.markers.map(markerSvg).join('')
  const lines = layout.lines
    .map(({ s, i, path, end }) => {
      const stroke = s.colour ? 'var(--livery)' : slotColour(i, layout.lines.length)
      const dash = seriesDash(i)
      return `<g${s.colour ? ownAttrs(s.colour) : ''}><path d="${path}" fill="none" stroke="${stroke}" stroke-width="2"${
        dash ? ` stroke-dasharray="${dash}"` : ''
      } stroke-linejoin="round" stroke-linecap="round"/>${
        end ? `<circle class="mark-ring" cx="${px(end.x)}" cy="${px(end.y)}" r="4" fill="${stroke}"/>` : ''
      }</g>`
    })
    .join('')
  return plotSvg(layout, chart.label, `${bands}${yAxis(layout)}${xAxis(layout)}${lines}${labels}${markers}`, size)
}

/* Figure.jsx's AnnotationKey (VD-121): the notes the markers point to,
   under the plot, every word of each. */
const annotationKey = (notes) =>
  notes.length
    ? `<ol class="figure-key">${notes
        .map(
          (note) =>
            `<li><span class="figure-key-n" aria-hidden="true">${note.n}</span><p><span class="sr-only">Note ${note.n}: </span><b>${esc(
              note.lead,
            )}<span class="sr-only">.</span></b> ${esc(note.text)}</p></li>`,
        )
        .join('')}</ol>`
    : ''

/* ReachChart.jsx at rest (AF-132): each contender's name, the solid bar and
   its outlined extension in the bar's colour or in ink, the two figures
   beside it, and the leader's line across them all, named at its head. */
const reachSvg = (chart, width) => {
  const layout = reachLayout({ ...chart, width })
  if (!layout) return ''
  const bars = layout.bars
    .map((bar) => {
      const paint = bar.d.colour ? 'var(--livery)' : INK
      return `<g${bar.d.colour ? ownAttrs(bar.d.colour) : ''}><text class="axis-text bar-label" x="${px(bar.labelX)}" y="${px(
        bar.labelY,
      )}" text-anchor="${bar.labelAnchor}" dominant-baseline="middle" fill="var(--ink)">${esc(bar.d.label)}</text>${
        bar.solid ? `<path d="${tidy(bar.solid)}" fill="${paint}"/>` : ''
      }${bar.extension ? `<path class="reach-extension" d="${tidy(bar.extension)}" fill="${paint}" stroke="${paint}"/>` : ''}<text class="value-text" x="${px(
        bar.valueX,
      )}" y="${px(bar.middle)}" dominant-baseline="middle">${esc(bar.value)}</text></g>`
    })
    .join('')
  const lead = `${layout.lead.segments
    .map(([y1, y2]) => `<line class="reach-leader" x1="${px(layout.lead.x)}" x2="${px(layout.lead.x)}" y1="${px(y1)}" y2="${px(y2)}"/>`)
    .join('')}<text class="axis-text" x="${px(layout.lead.textX)}" y="${px(layout.lead.textY)}" text-anchor="middle">${esc(layout.lead.text)}</text>`
  return `<div class="plot-holder">${plotSvg(layout, chart.label, `${bars}${lead}`)}</div>`
}

/* ClinchStrip.jsx at rest (AF-138): the axis title, each place numbered over
   its column, and a row per rival - the name, then a cell per place with its
   mark's class, which app.css colours, and its symbol. */
const clinchSvg = (strip, width) => {
  const layout = clinchLayout({ data: strip.data, width })
  if (!layout) return ''
  const heads = `<text class="axis-text" x="${px(layout.axis.x)}" y="${px(layout.axis.y)}">${esc(layout.axis.text)}</text>${layout.columns
    .map((column) => `<text class="axis-text" x="${px(column.x)}" y="${px(layout.columnY)}" text-anchor="middle">${esc(column.text)}</text>`)
    .join('')}`
  const rows = layout.rows
    .map(
      (row) =>
        `<g><text class="axis-text bar-label" x="${px(row.labelX)}" y="${px(row.labelY)}" text-anchor="end" dominant-baseline="middle" fill="var(--ink)">${esc(
          row.label,
        )}</text>${row.cells
          .map(
            (cell) =>
              `<g class="${cell.className}">${
                cell.rect
                  ? `<rect x="${px(cell.rect.x)}" y="${px(cell.rect.y)}" width="${px(cell.rect.width)}" height="${px(cell.rect.height)}" rx="3"/>`
                  : ''
              }<path class="clinch-symbol" d="${tidy(cell.symbol)}"/></g>`,
          )
          .join('')}</g>`,
    )
    .join('')
  return `<div class="plot-holder">${plotSvg(layout, strip.label, `${heads}${rows}`)}</div>`
}

/* clinchStrips()'s answer as ClinchStrips draws it (AF-138): a figure part
   per strip, its table open beneath it, or the sentence saying why a round
   that could settle the title is not drawn. */
const clinchParts = (clinch) => {
  if (!clinch) return ''
  if (clinch.declined) return `<p class="note follows">${esc(clinch.declined)}</p>`
  return clinch.strips
    .map(
      (strip) =>
        `<div class="figure-part"><h3>${esc(strip.title)}</h3>${figure(
          strip.title,
          strip.note,
          fromColumns(strip.columns, strip.rows, {}, { unfolded: UNFOLDED.figure }),
          { plot: clinchSvg(strip, COLUMN_WIDTH) },
        )}</div>`,
    )
    .join('')
}

/* GridStarts.jsx (AF-133): the starting grid and the dot strip, both, as the
   app draws them - app.css shows the grid from 768 px and the strip below,
   so this markup is the app's at every width and nothing moves at the
   handover. A dot wears its team's pair or is hollow in ink, and names its
   race in its tooltip. */
const startDot = (dot) => {
  const colour = dot.race.colour
  return `<circle${colour ? ownAttrs(colour) : ' class="start-dot-none"'} cx="${px(dot.cx)}" cy="${px(dot.cy)}" r="${dot.r}" fill="${
    colour ? 'var(--livery)' : 'none'
  }"><title>${esc(startTitle(dot.race))}</title></circle>`
}
const gridStartsSvg = (races, label) => {
  const grid = gridDiagram(races)
  const strip = dotStrip(races)
  if (!grid || !strip) return ''
  const svg = (cls, layout, body) =>
    `<svg class="grid-starts ${cls}" width="${px(layout.width)}" height="${px(layout.height)}" viewBox="0 0 ${px(layout.width)} ${px(
      layout.height,
    )}" role="img" aria-label="${esc(label)}">${body}</svg>`
  const boxes = grid.boxes
    .map(
      (box) =>
        `<g><rect class="start-box" x="${px(box.x)}" y="${px(box.y)}" width="${box.width}" height="${box.height}" rx="3"/><text class="axis-text" x="${px(
          box.labelX,
        )}" y="${px(box.labelY)}" text-anchor="middle">${box.slot}</text>${
          box.count !== null
            ? `<text class="value-text" x="${px(box.labelX)}" y="${px(box.y + box.height / 2)}" text-anchor="middle" dominant-baseline="middle">${box.count}</text>`
            : ''
        }${box.dots.map(startDot).join('')}</g>`,
    )
    .join('')
  const columns = strip.columns
    .map(
      (column) =>
        `<g><text class="axis-text" x="${px(column.x)}" y="${px(column.labelY)}" text-anchor="middle">${column.slot}</text>${
          column.bar
            ? `<rect class="start-bar" x="${px(column.bar.x)}" y="${px(column.bar.y)}" width="${px(column.bar.width)}" height="${px(
                column.bar.height,
              )}" rx="3"/><text class="value-text" x="${px(column.x)}" y="${px(column.countY)}" text-anchor="middle">${column.count}</text>`
            : ''
        }${column.dots.map(startDot).join('')}</g>`,
    )
    .join('')
  return `<div class="plot-holder">${svg('grid-starts-grid', grid, boxes)}${svg(
    'grid-starts-strip',
    strip,
    `<line class="start-baseline" x1="0" x2="${px(strip.width)}" y1="${px(strip.baseline)}" y2="${px(strip.baseline)}"/>${columns}`,
  )}</div>`
}

/* components/WinnerStarts.jsx (AF-133): the heading and its line, the
   figures, the figure with its numbers open beneath it, and the chips by
   decade - nothing where no race has been won. `block` is historyBlock()'s
   over every layout: the reader's switch (AF-139) needs the app, which draws
   it under the line, as /records' decade chips are the app's alone. `title`
   is the page's heading for it, and `id` its address where *On this page*
   links to it. */
const startsBlock = (block, title, id = null) => {
  if (!block) return ''
  const { races, table } = block
  const items = block.figures.map(({ label, value }) => [label, esc(value)])
  const drawn = table.some((row) => row.key.startsWith('slot-'))
    ? figure(
        title,
        startsNote(drawnColours(races)),
        fromColumns(STARTS_COLUMNS, table, {}, { unfolded: UNFOLDED.figure }),
        { plot: gridStartsSvg(races, block.label) },
      )
    : ''
  const decades = byDecade(races)
    .map(
      ({ decade, races: here }) =>
        `<li><span class="win-decade">${esc(decade)}</span><ol class="win-chips">${here
          .map(
            (race) =>
              `<li class="win-chip">${liveryMark(race.colour)}<a href="${esc(href(`races/${race.year}/${race.round}`))}">${esc(race.year)}<span class="sr-only">${esc(
                chipRace(race),
              )}</span></a> ${text(race.team)} <b>${esc(
                chipStart(race),
              )}</b></li>`,
          )
          .join('')}</ol></li>`,
    )
    .join('')
  // The line under the heading is the section's note, as Section writes it in the app.
  return `${heading(title, null, id)}<p class="note">${esc(block.line)}</p>${fields(items)}${drawn}<h3>${esc(TIMELINE_HEADING)}</h3><ol class="win-decades">${decades}</ol>`
}

/* Figure.jsx's legend: a swatch per entry, in its livery or its slot's
   colour, and only where there is more than one entry. A line chart takes
   none: its lines are named at their ends (VD-121). */
const legendHtml = (legend) =>
  legend && legend.length > 1
    ? `<div class="legend">${legend
        .map((entry, i) => {
          const key = entry.colour
            ? `<i class="livery-series" style="${pairStyle(entry.colour)}; background: var(--livery)" aria-hidden="true"></i>`
            : `<i style="background: ${slotColour(i, legend.length)}" aria-hidden="true"></i>`
          return `<span>${key}${esc(entry.name)}</span>`
        })
        .join('')}</div>`
    : ''

/*
 * A lead figure, as Section lead and Figure lead write it: the section in
 * the opening slot (or, for a chart too wide for it, a section at the full
 * width), its h2 naming the figure, the plot, the legend, the note under it
 * as the figure's description, and the numbers behind a disclosure named as
 * the app names it. The disclosure is the app's here, where figure() above
 * leaves its table open: there is a drawing above it now to be the thing on
 * display, and a table open in the slot would make the band the height of
 * the table and move everything under it at the handover.
 */
// The tiles' own section, then the lead figure's beside it - written out,
// since structure() leaves a body that opens on its own sections as it
// stands rather than wrapping the tiles for it.
const opened = (head, lead) => (lead ? `<section class="section">${head}</section>${lead}` : head)

// `lead: false` frames a drawn figure that does not lead its page - home's
// rounds per season (VD-123) - as Figure.jsx without `lead` does, and
// `keyBeside` sets its key as Figure's prop of that name.
const leadFigure = ({
  heading: name,
  slot = true,
  lead = true,
  keyBeside = false,
  note: figureNote,
  legend = null,
  finding = null,
  kicker = null,
  // A kicker already written as markup (VD-125: a constructor's, with its
  // title square), each text in it escaped by the caller.
  kickerHtml = kicker ? esc(kicker) : null,
  annotations = [],
  plot,
  table,
  part = false,
}) =>
  `${part ? `<div class="figure-part"><h3>${esc(name)}</h3>` : `<section class="${slot ? 'section slot' : 'section'}"><h2>${esc(name)}</h2>`}${
    finding ? `<p class="figure-finding">${esc(finding)}</p>${kickerHtml ? `<p class="figure-kicker">${kickerHtml}</p>` : ''}` : ''
  }<figure class="${lead ? 'figure figure-lead' : 'figure'}${keyBeside && annotations.length ? ' key-beside' : ''}" aria-label="${esc(
    name,
  )}" aria-describedby="lead-figure-note"><div class="figure-body">${plot}${annotationKey(annotations)}</div>${legendHtml(legend)}<p class="figure-note" id="lead-figure-note"><span>${esc(
    figureNote,
  )}</span></p><details><summary>The numbers behind this chart<span class="sr-only">, ${esc(name)}</span></summary>${table}</details></figure>${part ? '</div>' : '</section>'}`

/*
 * The pit-stop section (PD-56), as Race.jsx renders it: the stint figure with
 * its note and its table open beneath it, then who stopped first between
 * neighbours under a heading of its own, which names its table; or, for a
 * race run with no figure, the sentence saying why.
 */
const pitSection = (race, entryRows, pits, span) => {
  const rows = stintRows(entryRows, pits)
  if (!stintsShown(rows)) return `<h2 id="pit-stops">${esc(PITS_HEADING)}</h2><p class="muted">${esc(stintsEmpty(race, span))}</p>`
  const pairs = pitPairs(entryRows, pits)
  return `<h2 id="pit-stops">${esc(PITS_HEADING)}</h2>${figure(PITS_HEADING, stintsNote(rows, lateStops(rows)), fromColumns(STINT_COLUMNS, stintTableRows(entryRows, pits), {}, { unfolded: UNFOLDED.figure, footer: stintsFooter(unbarredOf(entryRows, pits)) }), {
    plot: stintsSvg(stintLayout(entryRows, pits), stintsLabel(rows, pitWave(pits, stintLaps(rows)))),
  })}${
    pairs.length ? `<h3>${esc(PIT_ORDER_HEADING)}</h3>${fromColumns(PIT_ORDER_COLUMNS, pairs, {}, { unfolded: UNFOLDED.subject, footer: PIT_ORDER_NOTE })}` : ''
  }`
}

// The circuit outlines (AF-03), as components/Outline.jsx draws them: F1DB's
// path in its 500-unit box, the current ink, a constant stroke. The path is
// SVG path data and nothing else - build.py and verify.py both refuse any
// other character - and is escaped here all the same.
//
// AX-25: an SVG with a viewBox and no width or height is sized by its
// containing block, so before app.css arrives the race page's outline drew
// itself 1,236 px square and pushed the classification off the screen - and
// the register's grid would have done it 79 times over. The attributes give
// it an intrinsic size in that window; app.css (`.outline { width: 100% }`)
// beats a presentation attribute, so nothing about the styled page changes.
// The app's own Outline needs none: React mounts after the stylesheet.
const OUTLINE_PX = 200
// `inner` is markup drawn over the outline, as Outline's children are in
// the app: home's weekend lap (AF-156).
const outlineSvg = (path, label, inner = '') =>
  path
    ? `<svg class="outline" width="${OUTLINE_PX}" height="${OUTLINE_PX}" viewBox="${OUTLINE_VIEWBOX}"${
        label ? ` role="img" aria-label="${esc(label)}"` : ' aria-hidden="true"'
      }><path d="${esc(path)}" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>${inner}</svg>`
    : ''

// components/Outline.jsx's NoOutline: the empty box of a drawing F1DB has not
// made. Sized like the drawn ones, so that before app.css arrives it holds
// the same square in the row they do (AX-29).
const NO_OUTLINE = `<svg class="outline" width="${OUTLINE_PX}" height="${OUTLINE_PX}" viewBox="${OUTLINE_VIEWBOX}" aria-hidden="true"></svg>`

// components/Outline.jsx's WeekendLap (AF-156): lib/lap.js's layout at the
// build's day, the next session's start in UTC, and its countdown's line
// written empty for the app to fill in place. The strip's width and height
// are its viewBox's 500:48 halved, so its box is the app's before and after
// app.css arrives.
const weekendLapHtml = (race, lap) => {
  if (!lap) return ''
  const marks = `${
    lap.run
      ? `<path class="lap-run" d="${esc(lap.run)}" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`
      : ''
  }${lap.stops
    .map(
      (stop) =>
        `<g>${
          stop.state === 'next'
            ? `<circle class="lap-pulse" cx="${stop.x}" cy="${stop.y}" r="${stop.r}" vector-effect="non-scaling-stroke"/>`
            : ''
        }<circle class="lap-stop" data-state="${esc(stop.state)}" cx="${stop.x}" cy="${stop.y}" r="${stop.r}" vector-effect="non-scaling-stroke"/></g>`,
    )
    .join('')}`
  const label = lapLabel(race.circuit, race.f1db_layout_id, lap)
  const drawing = lap.strip
    ? `<svg class="outline" width="250" height="24" viewBox="${esc(lap.viewBox)}" role="img" aria-label="${esc(label)}"><path d="${STRIP_PATH}" fill="none" stroke="currentColor" stroke-linecap="round" vector-effect="non-scaling-stroke"/>${marks}</svg>`
    : outlineSvg(race.outline, label, marks)
  const next = lap.next
    ? `<span>${esc(NEXT_WORD)}<b>${esc(lap.next.name)}</b></span><span>${timeHtml(lap.next.start_utc, 'UTC')}</span><span class="lap-until">\u00a0</span>`
    : `<span>${esc(ALL_STARTED)}</span><span>\u00a0</span><span class="lap-until">\u00a0</span>`
  return `<figure class="${lap.strip ? 'lap lap-strip' : 'lap'}"><div class="lap-stage">${drawing}<p class="lap-next">${next}</p></div><figcaption>${esc(
    lap.strip ? STRIP_NOTE : LAP_NOTE,
  )}${lap.strip ? '' : `<br><span class="faint">${esc(outlineCredit())}</span>`}</figcaption></figure>`
}
// The caption as HTML, for one that carries markup of its own (the home
// page's dates, as a <time>); outlineCard below escapes a plain one.
const outlineCardHtml = (path, circuit, layoutId, captionHtml, credit = outlineCredit()) =>
  path
    ? `<figure class="outline-card">${outlineSvg(path, outlineLabel(circuit, layoutId))}<figcaption>${captionHtml}<br><span class="faint">${esc(credit)}</span></figcaption></figure>`
    : ''
const outlineCard = (path, circuit, layoutId, caption, credit) => outlineCardHtml(path, circuit, layoutId, esc(caption), credit)
// The opening slot (VD-84), as components/Page.jsx's Slot writes it: a
// picture beside the header from 1180 px, placed by app.css's grid. Nothing
// to hold, and there is no slot, so the header keeps the width.
const slot = (html, band = false) => (html ? `<div class="${band ? 'slot slot-band' : 'slot'}">${html}</div>` : '')
// A confidence tier as components/Page.jsx's Confidence draws it: the pill,
// linked to the page that says what the tier means, and the em dash for a
// tier nobody recorded, as the app has drawn one since CR-25 - so fields()
// keeps the Confidence row rather than dropping it (CR-116).
const confidencePill = (value) =>
  value
    ? `<a class="pill pill-${esc(String(value).toLowerCase())}" href="${esc(href('data/quality'))}" title="${esc(
        `Confidence tier "${value}" - what it means, on the quality page`,
      )}">${esc(value)}</a>`
    : `<span class="empty">${EMPTY}</span>`
// A circuit's layouts as one list, as Circuit.jsx draws it (IX-32): each
// timeline row beside the drawing it names, from the same layoutTimeline, so
// the static page carries the register's history (AF-08) in the app's shape
// rather than the two lists the app used to draw. PD-60: a strip of the rows
// first, and the cards behind a disclosure, closed, as the app has them -
// beside the lead drawing since VD-83, in a block of their own. AX-26: the
// heading is the layout's name alone, and its facts a list under it, from
// lib/outline.js's layoutFacts as the app draws them.
const layoutFactList = (entry) =>
  `<dl class="layout-facts">${layoutFacts(entry)
    .map(
      ({ label, value }) =>
        `<div><dt>${esc(label)}</dt><dd>${
          value === null
            ? `<span class="empty">${EMPTY}</span>`
            : label === LAYOUT_FACT_LABELS.confidence
              ? confidencePill(value)
              : esc(value)
        }</dd></div>`,
    )
    .join('')}</dl>`
const layoutRows = (circuit, entries) =>
  `<div><ol class="layout-strip">${entries
    .map((entry) => `<li><span class="years">${esc(timelineYears(entry))}</span> ${esc(timelineStripName(entry))}</li>`)
    .join('')}</ol><details class="layout-cards"><summary>${esc(LAYOUT_CARDS)}</summary><div class="timeline layout-timeline">${entries
    .map(
      (entry) =>
        `<article>${
          entry.outline
            ? outlineCard(entry.outline.path, circuit, entry.outline.f1db_layout_id, outlineCaption(entry.outline), outlineCredit(entry.outline))
            : `<p class="outline-none">${esc(NO_DRAWING)}</p>`
        }<div><h3>${esc(timelineName(entry))}</h3>${layoutFactList(entry)}${
          entry.layout?.change_reason ? `<p>${esc(entry.layout.change_reason)}</p>` : ''
        }</div></article>`,
    )
    .join('')}</div></details></div>`
// The winner's colour bar under a run round, as components/Outline.jsx draws
// it: the same properties on the same element, so the static strip and the
// app's agree (AF-04). One value, both themes, since AF-16 stopped moving a
// livery hex with the theme; app.css derives the mark's edge from it.
//
// The properties come from markStyleAttr, not from a `--livery:` written out
// here: AF-17 added a second one, and a spelled-out attribute would have
// given the app the scheme and the static page the primary.
//
// `prose` is LiveryMark's: a mark that follows a word in a sentence takes
// `.livery-prose` (VD-45). Each class is written out whole, because
// test/conventions.mjs finds the marks by it (AF-59).
const liveryMark = (colour, prose = false) =>
  !colour
    ? ''
    : prose
      ? `<i class="livery livery-prose" style="${esc(markStyleAttr(colour))}" title="${esc(colour.title)}" aria-hidden="true"></i>`
      : `<i class="livery" style="${esc(markStyleAttr(colour))}" title="${esc(colour.title)}" aria-hidden="true"></i>`
const winnerMark = (round, year) => liveryMark(winnerColour(round, year))

// components/LiveryMark.jsx in a table column: the mark with a tooltip of
// the caller's, and, where the season is one a colour could be on record for
// and this row has none, the transparent spacer that keeps the names aligned.
const columnMark = (colour, title, year) =>
  colour
    ? `<i class="livery" style="${esc(markStyleAttr(colour))}" title="${esc(title ?? colour.title)}" aria-hidden="true"></i>`
    : inColourEra(year)
      ? '<i class="livery livery-none" aria-hidden="true"></i>'
      : ''

// charts/FaceOff.jsx: the team-mates face-off (VD-122), the same markup
// from the same faceOffs() result, so nothing moves at the handover.
const faceFigure = (tally, side, base) => `${base}${tally.ahead === side ? ' face-win' : ''}`
const duel = (tally) =>
  tally.share === null
    ? '<span class="duel duel-none" aria-hidden="true"></span>'
    : `<span class="duel" aria-hidden="true"><i style="--share: ${tally.share}"></i><i></i></span>`
const faceBlock = (block) => {
  const { className, vars } = faceColours(block.colour)
  const style = Object.entries(vars)
    .map(([key, value]) => `${key}: ${value}`)
    .join('; ')
  const [a, b] = block.names
  const tallies = block.tallies
    .map(
      (t) =>
        `<div class="face-tally"><p class="face-label">${esc(t.label)}</p><div class="face-row"><span class="${faceFigure(t, 'mine', 'face-figure')}"><span class="sr-only">${esc(a)} </span>${esc(t.mine)}</span>${duel(t)}<span class="${faceFigure(t, 'theirs', 'face-figure face-figure-mate')}"><span class="sr-only">, ${esc(b)} </span>${esc(t.theirs)}</span></div></div>`,
    )
    .join('')
  const seasons = block.seasons
    .map(
      (season) =>
        `<div class="face-season"><b>${season.year}</b>${season.tallies
          .map(
            (t) =>
              `<span class="face-mini"><span class="${faceFigure(t, 'mine', 'face-mini-figure')}">${esc(t.mine)}</span>${duel(t)}<span class="${faceFigure(t, 'theirs', 'face-mini-figure face-figure-mate')}">${esc(t.theirs)}</span></span>`,
          )
          .join('')}</div>`,
    )
    .join('')
  return (
    `<div class="${className}"${style ? ` style="${esc(style)}"` : ''}>` +
    `<div class="face-names"><span class="face-name">${esc(a)}</span><span class="face-verdict"><b>${esc(block.verdict)}</b>${esc(block.when)}</span><span class="face-name face-name-mate">${esc(b)}</span></div>` +
    `<div class="face-tallies">${tallies}</div>` +
    `<div class="face-seasons" aria-hidden="true"><div class="face-season face-season-head"><span>Season</span><span>Qualifying</span><span>Race</span><span>Points</span></div>${seasons}</div>` +
    '</div>'
  )
}
const faceOffHtml = (faceOff) =>
  faceOff
    ? `<p class="face-headline">${esc(faceOff.headline.text)} <em>${esc(faceOff.headline.figure)}</em></p><p class="note">${esc(faceOff.standfirst)}</p>${faceOff.blocks.map(faceBlock).join('')}${
        faceOff.fold
          ? `<details class="face-fold"><summary><span class="fold-more">${esc(faceOff.fold.more)}</span><span class="fold-less">${esc(faceOff.fold.less)}</span></summary>${faceOff.more.map(faceBlock).join('')}</details>`
          : ''
      }${explain(faceOff.note, { className: 'faint face-key' })}`
    : ''

// components/ValueBar.jsx: a figure and its bar, `share` of the leader's, in
// the row's pair as a series wears it or in ink, the figure the cell's text.
const valueBar = (figure, share, colour) => {
  const shown = figure === EMPTY ? `<span class="empty">${EMPTY}</span>` : esc(figure)
  if (share === null) return shown
  const style = `${colour ? `${pairStyle(colour)}; ` : ''}--share: ${share}`
  return `<span class="value-bar"><span>${shown}</span><i${colour ? ' class="livery-series"' : ''} style="${style}" aria-hidden="true"></i></span>`
}

// Season.jsx's standingsRenders(), as the cells the static standings print.
const standingsLinks = (kind, rows, { year, teams, season, crowned }) => {
  const share = pointsShare(rows)
  return {
    entity: (name, row) => {
      const { colour, title } = standingsColour(kind, row, year, teams)
      const id = kind === 'drivers' ? row.driver_id : row.constructor_id
      const engine = kind === 'constructors' ? row.engine_id : null
      const pill = championPill(kind, row, season, crowned)
      return `${columnMark(colour, title, year)}${id ? link(`${kind}/${id}`, name) : text(name)}${engine ? ` ${idTag(engine)}` : ''}${
        pill ? ` <span class="pill pill-champion">${esc(pill)}</span>` : ''
      }`
    },
    points: (value, row) => valueBar(points(value), share(value), standingsColour(kind, row, year, teams).colour),
  }
}

// components/SeasonPlate.jsx (VD-104 (c)): a concluded season's champion in
// the pair of the team they won with, or in ink where none is on record; and
// home's season being run (VD-109), with its last race beside it (`aside`,
// HTML) under the same rule, and its name an h2 (`heading`), as the
// component's prop sets it; and `more`, HTML, after the champion in the main
// column: home's season being run (the homepage flow review); and `photo`,
// HTML, the champion's band across the plate with the champion over it (the
// homepage review's round two), as the component's prop draws it.
const seasonPlateHtml = (plate, aside = '', heading = false, more = '', photo = '') => {
  if (!plate) return ''
  const name = heading ? 'h2' : 'p'
  const champion = `<p class="season-plate-label">${liveryMark(plate.colour, true)}${esc(plate.label)}${
    plate.team ? ` · ${plate.teamHref ? link(plate.teamHref, plate.team) : esc(plate.team)}` : ''
  }</p><${name} class="season-plate-name">${plate.href ? link(plate.href, plate.name) : esc(plate.name)}</${name}>${
    plate.margin || plate.sentence
      ? `<p class="season-plate-figure">${plate.margin ? `<span class="season-plate-margin">${esc(plate.margin)}</span> ` : ''}<span>${esc(plate.sentence)}</span></p>`
      : ''
  }`
  const split = aside ? ' season-plate-split' : ''
  return `<div class="${plate.colour ? `season-plate livery-series${split}" style="${pairStyle(plate.colour)}` : `season-plate season-plate-none${split}`}">${
    aside && photo
      ? `<div class="champion-band">${photo}<div class="champion-band-text">${champion}</div></div><div class="season-plate-main">${
          more ? `<div class="season-plate-more">${more}</div>` : ''
        }</div>${aside}`
      : aside
        ? `<div class="season-plate-main">${champion}${more ? `<div class="season-plate-more">${more}</div>` : ''}</div>${aside}`
        : champion
  }</div>`
}

// A sentence of parts, a string or a `{ text, href }` link, as the band and
// the ribbon credit their pages (lib/liveries.js liveryCredit, AF-19).
const creditParts = (note) =>
  note
    .map((part) =>
      typeof part === 'string'
        ? esc(part)
        : `<a href="${esc(part.href)}" target="_blank" rel="noreferrer noopener"${part.label ? ` aria-label="${esc(part.label)}"` : ''}>${esc(part.text)}</a>`,
    )
    .join('')

// A constructor's livery ribbon, as components/LiveryRibbon.jsx draws it and
// from the same object (lib/liveries.js liveryRibbon, VD-115). It closes on
// its credit, which structure() reads as the end of the header's aside.
const liveryRibbonHtml = (ribbon) => {
  if (!ribbon) return ''
  const plates = ribbon.plates
    .map(
      (plate) =>
        `<span class="${plate.scheme.length ? 'livery-ribbon-plate' : 'livery-ribbon-plate livery-ribbon-none'}" title="${esc(plate.title)}">${plate.scheme
          .map((base) => `<i style="background:${esc(base)}"></i>`)
          .join('')}</span>`,
    )
    .join('')
  const years = ribbon.ticks.map((tick) => `<span${tick.edge ? ' class="livery-ribbon-edge"' : ''}>${esc(tick.tick)}</span>`).join('')
  const names = ribbon.fits
    ? `<div class="livery-ribbon-names">${ribbon.runs
        .map((run) => `<span style="grid-column:${run.start} / ${run.end}">${esc(run.bracket)}</span>`)
        .join('')}</div>`
    : ''
  return `<div class="${ribbon.fits ? 'livery-ribbon livery-ribbon-bracketed' : 'livery-ribbon'}"><p class="livery-ribbon-label">${esc(
    ribbon.label,
  )}</p><div class="livery-ribbon-figure" role="img" aria-label="${esc(ribbon.aria)}" style="--plates:${ribbon.plates.length}"><div class="livery-ribbon-plates">${plates}</div><div class="livery-ribbon-years">${years}</div>${names}</div><p class="livery-ribbon-list" aria-hidden="true">${esc(
    ribbon.list,
  )}</p>${explain(ribbon.why, { className: 'livery-ribbon-credit', line: creditParts(ribbon.note) })}</div>`
}

// A driver's or a constructor's livery band, as components/LiveryScheme.jsx
// draws it and from the same words (lib/liveries.js bandWords, VD-79): the
// header's aside, which the static page left out, so the app's header was
// one band taller than the page it replaced.
const liveryBand = (colour, note) => {
  const words = bandWords(colour)
  if (!words) return ''
  // The band draws the scheme, `style`, where a mark draws its pair, `mark`
  // (lib/liveries.js colourForEntry says which reader takes which).
  const style = Object.entries(colour.style ?? {})
    .map(([property, value]) => `${property}:${value}`)
    .join(';')
  // A note is a string, or parts with links where it credits its pages
  // (lib/liveries.js liveryCredit, AF-19), drawn as LiveryScheme draws them.
  const sentence = Array.isArray(note) ? creditParts(note) : esc(note ?? '')
  return `<p class="livery-band"><i class="livery" style="${esc(style)}" aria-hidden="true"></i>${esc(
    words.name,
  )}${words.sourced ? `<em>${esc(words.sourced)}</em>` : ''}<span>${sentence}${esc(words.chosen)}</span></p>`
}
const outlineStrip = (year, calendar) => {
  if (!calendar.some((round) => round.outline)) return ''
  const states = roundStates(calendar)
  return `<div class="outline-strip-wrap"><ol class="outline-strip" aria-label="${esc(stripLabel(year))}">${calendar
    .map(
      (round, i) =>
        `<li data-state="${states[i]}"><a href="${esc(href(`races/${year}/${round.round}`))}">${
          round.outline ? outlineSvg(round.outline, null) : NO_OUTLINE
        }${winnerMark(round, year)}<b>R${round.round}</b><span>${esc(roundShortName(round.name_used))}</span><small>${esc(STATE_WORDS[states[i]])}</small></a></li>`,
    )
    .join('')}</ol><p class="faint outline-strip-note">${esc(OUTLINES_BY)}</p></div>`
}

// components/Outline.jsx's WonAt (VD-104 (b)): the circuits a driver won
// at, one card each, the credit and the scale caveat once under them.
const wonAtList = (name, circuits) =>
  circuits.length
    ? `<ol class="won-at" aria-label="${esc(wonAtLabel(name))}">${circuits
        .map(
          (here) =>
            `<li>${here.outline ? outlineSvg(here.outline, null) : NO_OUTLINE}<b>${
              here.circuit_id ? link(`circuits/${here.circuit_id}`, here.circuit) : esc(here.circuit)
            }</b><small>${esc(winsAt(here.wins.length))}</small><p class="won-at-races">${here.wins
              .map(
                (win) =>
                  `<a href="${esc(href(`races/${win.year}/${win.round}`))}">${esc(win.year)}<span class="sr-only"> ${esc(win.name_used)}</span></a>`,
              )
              .join(' · ')}</p></li>`,
        )
        .join('')}</ol>${explain(WON_AT_NOTE, { className: 'faint outline-strip-note' })}`
    : ''

/**
 * A sentence trimmed to something a search result will not cut mid-word.
 *
 * DESCRIPTION_LIMIT is about what a results page prints of a description
 * before it cuts the rest off itself (CD-11). The entity pages' descriptions
 * used to be summarised to 300, which left 509 of them longer than this, and
 * where one was cut was the engine's choice rather than a sentence end.
 */
const DESCRIPTION_LIMIT = 155
const summarise = (value, limit = DESCRIPTION_LIMIT) => {
  const flat = String(value ?? '').replace(/\s+/g, ' ').trim()
  if (flat.length <= limit) return flat
  // Cut at the last sentence end that fits, so a description never breaks
  // off mid-thought - Chris Amon's used to end on "Widely held to be the fi…".
  // A short whole sentence is kept over a longer cut one: the cut used to
  // wait for half the room, which at this limit ended a record's description
  // on "so a…". A word boundary with an ellipsis is the fallback, for a first
  // sentence longer than the room.
  const sentence = flat.lastIndexOf('. ', limit - 1)
  if (sentence > 0) return flat.slice(0, sentence + 1)
  return `${flat.slice(0, flat.lastIndexOf(' ', limit - 1))}…`
}

const list = (values) => values.filter(Boolean).join(', ')

/**
 * Whether a chassis name already names the team that built it (CD-11):
 * "Haas VF-26" of Haas F1 Team, "Kick Sauber C45" of Sauber. Most of the
 * register's descriptions read "Ferrari SF-26, entered by Ferrari", which
 * says the name twice and calls the maker the entrant; one whose name does not
 * say who built it - "Alfa Romeo C43" of Sauber - still does.
 */
// Dots are dropped so "O.S.C.A." and "OSCA" are one word, and a name whose
// first word is the maker's initials - "BAR 01" of British American Racing -
// names it as surely as one that spells it out.
const nameWords = (value) =>
  String(value ?? '')
    .toLowerCase()
    .replace(/\./g, '')
    .split(/[\s/]+/)
    .filter(Boolean)
const namesItsMaker = (name, maker) => {
  const [first] = nameWords(name)
  const makerWords = nameWords(maker)
  const initials = makerWords.length > 1 ? makerWords.map((word) => word[0]).join('') : null
  return makerWords.includes(first) || nameWords(name).includes(makerWords[0]) || first === initials
}

/**
 * A recorded source disagreement, rendered beside the fact it is about.
 *
 * `discrepancies` is one of the few tables this project originates rather than
 * re-exports, and it is the reason to prefer this database over its upstream:
 * where two sources differ and neither can be checked officially, both readings
 * are kept. Aggregated on one methodology page it is a footnote; beside the
 * fact it is a property of the product.
 *
 * Both values are shown because neither has been established as the right one.
 * Naming one correct here would be exactly the silent pick the table exists to
 * avoid. Markup and class names match components/Disagreement.jsx, so the static
 * page and the app render the same thing. `folded` is a race page's (VD-131):
 * the box after the classification, closed to its heading, as Race.jsx
 * passes it.
 */
const disagree = (rows, what, folded = false) =>
  byReading(rows)
    .map((group, i) => readings(group, what, folded, folded && i === 0 ? FOLDED_ID : null))
    .join('\n')

// The line above a race's classification pointing to the folded box, in the
// box's own heading: components/Disagreement.jsx's DisagreementPointer.
const disagreementPointer = (rows, what) =>
  rows.length
    ? `<p class="disagreement-pointer">${esc(openHeading(what, rows.length))}: <a href="#${FOLDED_ID}">${esc(POINTER_LINK)}</a>.</p>`
    : ''

// The same two readings as the app's Disagreement component, each group in an
// aside of its own: explained rows - a span the register and the records
// define differently (CD-25), a stored total with its gap explained (DA-43) -
// are introduced as readings, open ones as a disagreement to settle.
const readings = (rows, what, folded = false, id = null) => {
  const explained = allExplained(rows)
  const heading = `<h2>${esc(explained ? explainedHeading(what) : openHeading(what, rows.length))}</h2>`
  return `<aside class="disagreement"${id ? ` id="${id}"` : ''} aria-label="${explained ? 'Two readings, both recorded' : 'Recorded source disagreement'}">
    ${folded ? `<details><summary>${heading}</summary>` : heading}
    <dl>${rows
      .map(
        (d) => `<div><dt>${esc(fieldLabel(d.field))}</dt><dd>
          <p class="disagreement-pair num"><span>${esc(d.stored_value)}</span><span class="disagreement-vs">against</span><span>${esc(d.derived_value)}</span></p>
          <p class="disagreement-why">${dated(d.assessment)}</p>
        </dd></div>`,
      )
      .join('')}</dl>
    <p class="source-note">${
      explained ? EXPLAINED_FOOTER : OPEN_FOOTER
    }${link('data/quality', 'the quality page')}.${
      explained ? '' : ` ${esc(SETTLE_ASK)}<a href="${esc(REPORT_URL)}">${esc(SETTLE_LINK)}</a>.`
    }</p>${folded ? '</details>' : ''}
  </aside>`
}

// ------------------------------------------------------------------ chrome

/**
 * The masthead and footer, as static markup.
 *
 * They are here so a prerendered page looks like a page rather than like a
 * fragment, and — more usefully — so every entity page carries links to the
 * eight section indexes. That is what gives a crawler somewhere to go from a
 * page it reached out of a sitemap.
 */
const NAV = [
  ['seasons', 'Seasons'],
  ['races', 'Races'],
  ['drivers', 'Drivers'],
  ['constructors', 'Constructors'],
  ['circuits', 'Circuits'],
  ['cars', 'Cars'],
  ['records', 'Records'],
  ['data', 'Data'],
]

/**
 * The dateline under the masthead (IA-30), as App.jsx's <Dateline> draws it:
 * the version and the build, and the next race from the same query, written
 * once since every page of one build reads one database.
 */
const DATELINE = (() => {
  const race = one(DATELINE_RACE)
  const next = race
    ? `<span>${esc(DATELINE_NEXT)} ${link(`races/${race.year}/${race.round}`, NAMES.race(race.year, race.name_used).headline)}${
        raceDates(race) === null ? '' : `, ${raceDatesHtml(race)}`
      }</span>`
    : ''
  return `<div class="dateline"><p><span>${esc(DATELINE_VERSION)}${esc(META.version)}${esc(DATELINE_BUILT)}${dateHtml(META.built)}</span>${next}</p></div>`
})()

/**
 * The masthead's parts the static page used to leave out, as App.jsx's
 * Chrome draws them (AF-198). It wrote the words of the wordmark and the
 * section links only, so the mark, the search button and the theme toggle
 * arrived with the app, and the links moved over to make room for them.
 *
 * The mark is Wordmark's, cell for cell. The two buttons are Chrome's and
 * ThemeToggle's markup, disabled: search needs the database open, and the
 * toggle the app's script, so until the app takes over each holds its box
 * and does nothing a reader can mistake for working. The key is named Ctrl K
 * because the build cannot know the reader's keyboard; main.jsx renames it
 * on an Apple one at boot, as components/SearchKey.jsx does in the app, and
 * app.css gives the key one box for both names so the rename moves nothing. The
 * toggle says the system theme, which is the one the static page shows: the
 * reader's own choice is applied when the app starts.
 */
const LOGO = `<svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="3" fill="currentColor"/><rect width="8" height="8" fill="var(--panel)"/><rect x="16" width="8" height="8" fill="var(--panel)"/><rect x="8" y="8" width="8" height="8" fill="var(--panel)"/><rect x="24" y="8" width="8" height="8" fill="var(--panel)"/><rect y="16" width="8" height="8" fill="var(--panel)"/><rect x="16" y="16" width="8" height="8" fill="var(--accent)"/><rect x="8" y="24" width="8" height="8" fill="var(--panel)"/><rect x="24" y="24" width="8" height="8" fill="var(--panel)"/></svg>`
const SEARCH_TRIGGER = '<button type="button" class="search-trigger" disabled><span aria-hidden="true">⌕</span>Search<kbd>Ctrl K</kbd></button>'
const THEME_TOGGLE = '<button type="button" class="chip theme-toggle" disabled title="System theme" aria-label="System theme"><span aria-hidden="true">◐</span></button>'

/**
 * A section link, marked as NavLink marks the one the page is in: the app
 * sets it in semibold, which is wider, so a static link left plain moved the
 * links after it at the handover (AF-198). NavLink's rule - the address, or
 * one under it.
 */
const navLink = (to, label, path) =>
  path !== null && (path === to || path.startsWith(`${to}/`))
    ? `<a href="${esc(href(to))}" class="active" aria-current="page">${esc(label)}</a>`
    : link(to, label)

const chrome = (body, crumbs, citeUrl, sources = null, path = null) => `
<div class="app pre">
  <a class="skiplink" href="#main">Skip to content</a>
  <header class="masthead">
    <div class="masthead-inner">
      <a class="wordmark" href="${esc(href(''))}">${LOGO}<span><b>Lap Ledger</b><span>${SPAN} · every championship race</span></span></a>
      <nav>${NAV.map(([to, label]) => navLink(to, label, path)).join('')}</nav>
      ${SEARCH_TRIGGER}
      ${THEME_TOGGLE}
    </div>
  </header>
  ${DATELINE}
  <main id="main" tabindex="-1">
    ${crumbs ? `<nav class="crumbs" aria-label="Breadcrumb">${crumbs}</nav>` : ''}
    ${body}
    ${
      citeUrl
        ? `<aside class="cite" aria-label="How to cite this page"><p>${citation(META.version, META.built, MANIFEST.digest, citeUrl)
            .split(citeUrl)
            .map((part) => dated(part))
            .join(`<span class="url">${esc(citeUrl)}</span>`)}</p>${
            // The sources behind the rows, the app's Cite paragraph (CD-08).
            (() => {
              const behind = behindThisPage(sources)
              return behind
                ? `<p>${esc(behind.before)}${link('data/sources', SOURCES_LINK)}${esc(behind.after)}</p>`
                : ''
            })()
          }</aside>`
        : ''
    }
  </main>
  <footer class="sitefoot"><div class="sitefoot-inner"><div>
    <p>${esc(FOOTER_PRIVACY)} ${link(`data#${IN_THIS_TAB_ANCHOR}`, FOOTER_PRIVACY_LINK)}.</p>
    <p>${esc(FOOTER_EM_DASH)} ${link('data/quality', 'How far to trust it')} · ${link('data/sql', 'write your own query')} · ${link('changes', 'what changed')} · ${link('about', 'who publishes this')}.</p>
    <p>${esc(REPORT_ASK)} <a href="${esc(REPORT_URL)}">${esc(REPORT_LINK)}</a>.</p>
    <p class="faint">Race data from <a href="https://github.com/f1db/f1db">F1DB</a> (CC BY 4.0), prose and registers from Wikipedia (CC BY-SA 4.0), circuit geometry © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL 1.0), photographs from Wikimedia Commons under the licence shown with each. ${esc(OUTLINE_CREDIT)}. ${link('data/sources', 'Full credits')}. Unaffiliated with Formula One, the FIA or any team.</p>
  </div><dl><dt>Database</dt><dd>v${esc(META.version)}</dd><dt>Built</dt><dd>${dateHtml(META.built)}</dd><dt>${esc(CHECKED_LABEL)}</dt><dd>${dateHtml(LAST_CHECKED)}</dd><dt>Digest</dt><dd><code>${esc(MANIFEST.digest)}</code></dd></dl></div></footer>
</div>`

/**
 * The onward band and the step sideways, as HTML.
 *
 * Page.jsx's <Onward> and <Stepper>, element for element and class for class,
 * so app.css draws one design rather than two and the static page does not
 * change shape when the database opens. The items are lib/wayfinding.js's —
 * this writes them, it does not choose them.
 */
const onwardBand = ({ title = 'Keep going', items }) => {
  const shown = items.filter(Boolean)
  if (!shown.length) return ''
  return `<nav class="onward" aria-label="${esc(title)}"><h2>${esc(title)}</h2><div>${shown
    .map(
      ({ to, label, hint, outline }) =>
        `<a href="${esc(href(to))}"${outline ? ' class="onward-race"' : ''}>${outline ? outlineSvg(outline, null) : ''}<b>${esc(label)}</b>${
          hint ? `<span>${esc(hint)}</span>` : ''
        }</a>`,
    )
    .join('')}</div>${shown.some((item) => item.outline) ? `<p class="faint onward-note">${esc(ONWARD_OUTLINE_NOTE)}</p>` : ''}</nav>`
}

const side = (step, arrow) =>
  step ? `<a href="${esc(href(step.to))}">${arrow === 'left' ? `← ${esc(step.label)}` : `${esc(step.label)} →`}</a>` : '<span></span>'

const stepperNav = ({ previous, next }) =>
  previous || next
    ? `<nav class="stepper" aria-label="Neighbouring pages">${side(previous, 'left')}${side(next, 'right')}</nav>`
    : ''

const crumbs = (trail) =>
  trail
    .map(([path, label], i) =>
      i === trail.length - 1 ? `<span aria-current="page">${esc(label)}</span>` : link(path, label),
    )
    .join('<span class="sep">/</span>')

/**
 * Who a machine is told publishes this, in one object read by both pages
 * that say so.
 *
 * /data's Dataset named an Organization after the site, on a database one
 * person builds, and /about now says in prose that it is one person - so a
 * structured-data reader was being given two answers to the question this
 * item exists to answer once. The url is /about, because that is where the
 * answer is written out for a reader.
 */
const PUBLISHED_BY = { '@type': 'Person', name: MAINTAINER, url: `${ORIGIN}${href('about')}` }

// ------------------------------------------------------------------- pages

const pages = []

/*
 * SD-19: what a page's `lastmod` is.
 *
 * Every URL in the sitemap used to carry `meta.built`, so 3,539 pages claimed
 * to have last changed on the same day and a crawler was given no reason to
 * come back to any one of them sooner than the rest. In fact they move at
 * wildly different rates: a 1954 race page is finished, and the page for the
 * season being run moves every other weekend.
 *
 * So an entity page is dated by the last race it actually describes, and the
 * indexes and the static routes — whose content is a view over the whole
 * database rather than over one entity — keep the build date.
 *
 * Not by making `BUILT` a real timestamp: that is [D-01], measured and
 * rejected, and the database stays a pure function of its sources.
 */
const BUILT = ISO_DAY.test(META.built ?? '') ? META.built : new Date().toISOString().slice(0, 10)

/**
 * A page's own date, never later than the build.
 *
 * The calendar holds rounds out to 2027, and a `lastmod` in the future is a
 * date the file cannot have been written on — crawlers discard a sitemap that
 * carries them. The page for a round still to be run genuinely does change
 * with every build, so the build date is the honest answer for it.
 */
const stamp = (date) => (ISO_DAY.test(date ?? '') && date < BUILT ? date : BUILT)

/**
 * The clock the static half reads (AF-01).
 *
 * A page a crawler fetches has to be a pure function of the database, the
 * same rule [D-01] keeps `BUILT` a constant for — so "now" here is the start
 * of the database's own build day and not the machine's clock, and two
 * deploys of one database write the same bytes. It is the conservative
 * reading on purpose: a race run since the build still reads as awaited in
 * the static page, and the app, which has a real clock, corrects the sentence
 * the moment the database opens in the browser.
 */
const STATIC_NOW = Date.parse(`${BUILT}T00:00Z`)

/**
 * id -> the date of the most recent race that entity has already had.
 *
 * One aggregate per family rather than a date threaded through every page's
 * own query: what dates a page is the date of a race, and `races.date_iso` is
 * the only place that lives. `date_iso <= BUILT` is what makes it a race that
 * has been run, which is why a season part-way through is dated by its last
 * completed round and not by a December fixture.
 */
const runDates = (sql) => new Map(all(sql, BUILT).map((r) => [String(r.key), r.d]))

const LAST_RUN = {
  season: runDates(
    `SELECT year AS key, MAX(date_iso) AS d FROM races WHERE date_iso <= ? GROUP BY year`,
  ),
  circuit: runDates(
    `SELECT circuit_id AS key, MAX(date_iso) AS d
       FROM races WHERE date_iso <= ? AND circuit_id IS NOT NULL GROUP BY circuit_id`,
  ),
  grandPrix: runDates(`SELECT gp_id AS key, MAX(date_iso) AS d FROM races WHERE date_iso <= ? GROUP BY gp_id`),
  driver: runDates(
    `SELECT e.driver_id AS key, MAX(r.date_iso) AS d
       FROM race_entries e JOIN races r ON r.id = e.race_id
      WHERE r.date_iso <= ? GROUP BY e.driver_id`,
  ),
  constructor: runDates(
    `SELECT e.constructor_id AS key, MAX(r.date_iso) AS d
       FROM race_entries e JOIN races r ON r.id = e.race_id
      WHERE r.date_iso <= ? AND e.constructor_id IS NOT NULL GROUP BY e.constructor_id`,
  ),
  // /cars/<id> is one route over two registers, and which entries a page
  // shows is not `race_entries.car_id`: `ENTRIES` in queries/car.js resolves
  // the id through `chassis` — one chassis where the id is a chassis, every
  // chassis of the design where it is a curated car no chassis shares an id
  // with — and the join below is that same resolution. Keying on the entry's
  // own columns instead dated six pages by a race they do not show, three of
  // them by a later car of the same lineage.
  car: runDates(
    `SELECT p.id AS key, MAX(r.date_iso) AS d
       FROM (SELECT id FROM chassis UNION SELECT id FROM cars) p
       JOIN chassis ch
         ON ch.id = p.id
         OR (ch.car_id = p.id AND NOT EXISTS (SELECT 1 FROM chassis x WHERE x.id = p.id))
       JOIN race_entries e ON e.chassis_id = ch.id
       JOIN races r ON r.id = e.race_id
      WHERE r.date_iso <= ?
      GROUP BY p.id`,
  ),
}


// ------------------------------------------------------- photographs, cards

/*
 * A page has two pictures to settle, and they are the same picture.
 *
 * PD-19: 757 chassis pages join to a Wikimedia Commons photograph and the
 * static half of the site showed none of them, so `curl /cars/mclaren-mp4-4 |
 * grep -c "<img"` answered 0 — a crawler, a reader with no JavaScript and a
 * model reading the page all got a specification with no machine in it.
 *
 * PD-20: none of the 3,515 pages carried an `og:image`, so every link to this
 * project ever posted anywhere rendered as a grey box.
 *
 * Both are answered by the same row of `article_images`, which is why they are
 * one change: the photograph the page shows is the photograph a shared link
 * shows.
 */

/** An external link, as CommonsImage writes it, with the name it gives a file's credit link. */
const outbound = (url, label, name = null) =>
  `<a href="${esc(url)}" target="_blank" rel="noreferrer noopener"${name ? ` aria-label="${esc(name)}"` : ''}>${esc(label)}</a>`

/**
 * One photograph and its credit, as CommonsImage draws it.
 *
 * The markup is CommonsImage's markup — `figure.photo`, the optional subject
 * line, the caption's three parts in the same order — because app.css styles
 * it and because the reader who sees this before the database opens should
 * not watch the page change shape when it does. What it does NOT restate is
 * the licence rule: the credit comes from `attribution()` and the figure is
 * only reached through `canShow()`, so this renderer and the app's cannot
 * disagree about who is owed a credit. Nor does it restate what the picture
 * is OF: `photoAlt()` decides the alt in both (AX-13), which is the only
 * reason the two cannot drift back to captioning a car ".jpg". The `data-state` attribute is CommonsImage's own and is
 * absent here on purpose — there is no React to move it through loading,
 * ready and failed, and a static page claiming "loading" for ever would be a
 * worse answer than none.
 *
 * `trace` is F1DB's outline over a circuit's photograph (AF-177),
 * photoOutline()'s, as CommonsImage draws it: the same frame, the same two
 * paths under the same transform, and the same credit after the photograph's
 * own.
 *
 * `captionPath` links the subject line, as CommonsImage's `captionTo` does: a
 * strip's car, where its article is one chassis (IA-24).
 */
const photograph = (image, width, caption = null, alt = caption, checks = true, trace = null, captionPath = null) => {
  const title = fileTitle(image.file_name)
  const licence = (image.licence ?? '').trim()
  const size = image.width && image.height ? ` width="${esc(image.width)}" height="${esc(image.height)}"` : ''
  const picture = `<img src="${esc(thumbUrl(image, width))}" alt="${esc(photoAlt(image, alt))}"${size} loading="lazy" decoding="async" />`
  return `<figure class="photo">
        ${
          trace
            ? `<div class="photo-frame">${picture}<svg class="photo-trace" viewBox="0 0 ${esc(trace.width)} ${esc(trace.height)}" preserveAspectRatio="xMidYMid meet" aria-hidden="true" focusable="false"><path class="photo-trace-casing" d="${esc(trace.d)}" transform="${esc(trace.transform)}"></path><path class="photo-trace-line" d="${esc(trace.d)}" transform="${esc(trace.transform)}"></path></svg></div>`
            : picture
        }
        <figcaption>${caption ? `<div class="photo-subject">${captionPath ? link(captionPath, caption) : esc(caption)}</div>` : ''}${outbound(image.description_url, title, fileLinkName(image))} · ${esc(attribution(image))} · ${
          image.licence_url ? outbound(image.licence_url, licence) : esc(licence)
        }${trace ? ` · ${esc(PHOTO_OUTLINE_BY)}` : ''}${checks && image.name_matches === 0 ? ` · <span class="pill pill-unverified">${esc(UNCHECKED_MARK)}</span>` : ''}${
          image.route === 'category' ? ` · ${confidencePill(image.confidence)}` : ''
        }</figcaption>
      </figure>`
}

/**
 * The caption as plain words — the same three parts, in the same order.
 *
 * This is what travels with the picture when the picture leaves the page. An
 * unfurler fetches the file named in `og:image` and draws it in its own feed
 * with none of the markup around it, so the caption it can carry is
 * `og:image:alt` and nothing else. Built from the same `attribution()` as the
 * figcaption, because a credit that differs between the page and the card is
 * two answers to the licence question again.
 */
const creditLine = (image) =>
  `${fileTitle(image.file_name)} · ${attribution(image)} · ${(image.licence ?? '').trim()}`

/**
 * The width asked of Commons for the share card.
 *
 * Special:FilePath never upscales, so a narrower original simply comes back at
 * its own size; 1200 is the width every platform documents as the one that
 * needs no cropping, and asking for it costs nothing where the file is smaller.
 * It is wider than the stored `thumb_url` (THUMB_WIDTH in lib/commons.js), so
 * the card keeps the Special:FilePath address: its redirects are paid by an
 * unfurler fetching it once, not by a reader waiting on the page.
 */
const CARD_WIDTH = 1200

/**
 * The photographs section, and the card the page's link will carry.
 *
 * The images are the app's images: `IMAGES` from queries/car.js, run with the
 * same two arguments Car.jsx passes it, so the static section holds the rows
 * the app holds rather than a second selection that could differ. They are
 * filtered through `canShow()` BEFORE the count, because a section headed
 * "Photographs 1" over an empty grid is what an unfiltered count gives the day
 * a file arrives with nobody to credit.
 *
 * Only a `name_matches = 1` photograph becomes the card. `name_matches = 0`
 * means the file name does not name the car, and while most of those are still
 * the right car filed under the driver, nobody has confirmed which. On the
 * page that is a labelled risk the reader can see; on a share card it is the
 * whole impression, unlabelled, in somebody else's feed.
 */
/**
 * The photographs section itself, as components/Photographs.jsx draws it.
 *
 * VD-33 gave the section to the constructor, season and race pages, which
 * already join chassis, so what was one call site is four. The app draws them
 * from one component and this draws them from one function, off the same
 * queries and the same strings: the six a page shows, the subject each one is
 * of where the page is showing several cars, and the caveat.
 *
 * `subjects` is what the app's `subjects` prop is — the car a photograph is
 * of, above its credit, linking the car's page where its article is one
 * chassis (IA-24). A car page needs none: the page is that car. The
 * rest are the app's props too (PD-64): `title` and `note` say what the
 * photographs are, `alt` describes one with no subject line, `checks` is
 * false where the `unchecked` mark's question is not one the rows answer,
 * and `more` links everything their category holds. Every photograph past
 * the six sits in the same closed disclosure Photographs.jsx draws; `limit`
 * is the app's too, and 0 puts them all there (AF-97).
 */
const photographSection = (
  rows,
  {
    subjects = false,
    width = PHOTOGRAPH_WIDTH,
    title = 'Photographs',
    note: lede = PHOTOGRAPHS_NOTE,
    alt = null,
    checks = true,
    more = null,
    id = null,
    limit = PHOTOGRAPHS_SHOWN,
  } = {},
) => {
  const images = rows.filter(canShow)
  if (!images.length) return ''
  const drawn = images.slice(0, limit)
  const rest = images.slice(limit)
  const figures = (list) =>
    list
      .map((image) =>
        photograph(
          image,
          width,
          subjects ? image.article : null,
          alt ?? (subjects ? image.article : null),
          checks,
          null,
          subjects && image.subject_id ? `cars/${image.subject_id}` : null,
        ),
      )
      .join('')
  // Where the mark is, as Photographs.jsx decides it: under the strip when
  // the six DRAWN carry one - a caveat explaining a mark nowhere in sight
  // explains nothing - and inside the disclosure when only its photographs
  // do. A caveat in one renderer and not the other is worse than either.
  const marked = (list) => checks && list.some((image) => image.name_matches === 0)
  const unchecked = `\n      ${explain(UNCHECKED_WHY, {
    className: 'source-note',
    line: `${esc(UNCHECKED_NOTE[0])} <span class="pill pill-unverified">${esc(UNCHECKED_MARK)}</span> ${esc(UNCHECKED_NOTE[1])}`,
  })}`
  return `<h2${anchored(id)}>${esc(title)}</h2>
      <p class="note">${esc(lede)}</p>
      ${drawn.length ? `<div class="photo-grid">${figures(drawn)}</div>` : ''}${marked(drawn) ? unchecked : ''}${
        rest.length
          ? `\n      <details class="photo-more"><summary>${esc((drawn.length ? photographsMore : photographsAll)(rest.length))}</summary><div class="photo-grid">${figures(
              rest,
            )}</div>${!marked(drawn) && marked(rest) ? unchecked : ''}</details>`
          : ''
      }${more ? `\n      <p class="source-note">${outbound(more.href, more.label)}</p>` : ''}`
}

/**
 * A race page's two strips, as Race.jsx draws them (PD-64): the race's own
 * photographs under a heading that says they are of this race, then the
 * cars entered under one that says they are the cars.
 */
const raceStrips = (r, own, cars) => {
  const category = own[0]?.category
  return `${photographSection(own, {
    id: 'photographs',
    title: RACE_PHOTOGRAPHS_TITLE,
    note: RACE_PHOTOGRAPHS_NOTE,
    alt: racePhotographAlt(r.year, r.name_used),
    checks: false,
    more: category ? { href: categoryUrl(category), label: categoryLink(category) } : null,
  })}
        ${photographSection(cars, {
          id: 'cars',
          subjects: true,
          title: RACE_CARS_TITLE,
          note: RACE_CARS_NOTE,
        })}`
}

/** A circuit's gallery, as Circuit.jsx draws it (AF-97): every photograph behind the disclosure. */
const circuitGallery = (images) => {
  const category = images[0]?.category
  return photographSection(images, {
    id: 'photographs',
    title: CIRCUIT_GALLERY_TITLE,
    note: CIRCUIT_GALLERY_NOTE,
    checks: false,
    limit: CIRCUIT_GALLERY_SHOWN,
    more: category ? { href: categoryUrl(category), label: categoryLink(category) } : null,
  })
}

const photographs = (id) => {
  const images = all(CAR_IMAGES, id, id).filter(canShow)
  if (!images.length) return { html: '', slot: '', image: null }
  const confirmed = images.slice(0, PHOTOGRAPHS_SHOWN).find((image) => image.name_matches === 1) ?? null
  // The one that identifies the car leads in the opening slot, and the strip
  // holds the rest, as Car.jsx splits them (queries/car.js, VD-84).
  const { lead, rest } = carPhotographs(images)
  return {
    html: photographSection(rest),
    slot: slot(lead ? photograph(lead, PHOTOGRAPH_WIDTH) : ''),
    image: confirmed
      ? { url: thumbUrl(confirmed, CARD_WIDTH), alt: creditLine(confirmed) }
      : null,
  }
}

/* ------------------------------------------------------------------------ *
 * The card every other page carries.
 *
 * WHY IT IS A PNG AND NOT AN SVG
 *     The item proposed a per-route SVG card, written at build time for
 *     essentially nothing. It would have shipped a grey box. No major
 *     unfurler rasterises SVG: LinkedIn, X, Facebook, WhatsApp, Slack and
 *     Discord all take PNG, JPEG, GIF or WebP and silently drop anything else,
 *     several of them explicitly because an SVG can carry script. An og:image
 *     nobody renders is the defect PD-20 already describes.
 *
 * WHY IT CARRIES NO TEXT
 *     Rasterising a per-route card means rasterising type, and type means a
 *     font engine — a dependency this build does not have and should not take
 *     for a share card. Every unfurler prints the title and the description
 *     beside the image from the tags three lines above this one, so the card's
 *     job is to be this site rather than to repeat them. What is left is the
 *     mark: the chequered field from the tab icon, one cell in accent, drawn
 *     from rectangles. A per-route card with the page's own figures is a
 *     separate item and a separate decision about that dependency.
 * ------------------------------------------------------------------------ */

const CARD = { file: 'share-card.png', width: 1200, height: 630 }
const CARD_ACCENT = '#c81028'
/**
 * The mark, at card size.
 *
 * The eight cells and their colours are read from web/icons/mark.svg, as the
 * home-screen icons' are, so the card and the icons are one mark and not two.
 * The accent bar along the bottom is the rule the masthead carries above a
 * tile.
 */
const shareCard = () => {
  const scale = 12
  const field = MARK_GRID * scale
  const left = (CARD.width - field) / 2
  const top = (CARD.height - field) / 2
  return pngOfRectangles(CARD.width, CARD.height, MARK_FIELD, [
    ...MARK_CELLS.map((c) => ({
      x: left + c.x * scale,
      y: top + c.y * scale,
      w: c.w * scale,
      h: c.h * scale,
      fill: c.fill,
    })),
    { x: 0, y: CARD.height - 12, w: CARD.width, h: 12, fill: CARD_ACCENT },
  ])
}

/** What a page carries when it has no photograph of its own — which is most of them. */
const SITE_CARD = {
  url: `${ORIGIN}${href(CARD.file)}`,
  alt: `${SITE}: a chequered field with one cell marked in red`,
  width: CARD.width,
  height: CARD.height,
}

/**
 * Queue one route.
 *
 * `path` is relative to the base and carries no leading slash; '' is the home
 * page. `jsonld` is an object or null — one script tag per page, because a
 * search engine reading two of them for the same thing is a warning nobody
 * needs. `image` is the page's own photograph where it has one, and the site
 * card where it does not: every page carries one, which is the whole of PD-20.
 * `lastmod` is the page's own date for the sitemap — the last race it
 * describes — and defaults to the build date, which is the right answer for
 * an index or a static route and the only answer for anything undated.
 */
/**
 * Give every static table the name the app's DataTable gives it (AX-17).
 *
 * A <caption> is how a table tells assistive technology what it holds, and no
 * table in this half had one: entering the 862 rows of /drivers with a screen
 * reader announced "table, 10 columns, 862 rows" and nothing else. The app
 * takes that name from the heading that introduces the table - the enclosing
 * Section's, or failing that the page's h1 - so this takes it from the same
 * heading in the same position, and the two halves cannot drift apart or from
 * the heading a reader can see. The alternative, a caption written out at each
 * of the forty-six call sites, is forty-six strings that can each drift from
 * the h2 on the line above it.
 *
 * sr-only, as the app's is, because that heading is right there to be read.
 *
 * A regex over markup this file generated a few lines earlier, not over
 * markup from anywhere else: table() emits a bare `<table>` and headings are
 * written as literal tags, so the two are unambiguous here in a way they
 * would not be in general.
 */
const nameTables = (body) => {
  let heading = ''
  // A table that already names itself - a figure's, named for the figure as
  // the app's is - keeps its caption.
  // A fold's summary (VD-69) follows its table, so the heading it is named
  // for is the same one; the app's reads `, ${name}`.
  const named = body.replace(/<h[1-3]\b[^>]*>([\s\S]*?)<\/h[1-3]>|<table>(?!<caption)|<span class="sr-only fold-name"><\/span>/g, (match, text) => {
    if (text === undefined) {
      if (match !== '<table>') return heading ? `<span class="sr-only">, ${heading}</span>` : ''
      return heading ? `<table><caption class="sr-only">${heading}</caption>` : match
    }
    // The heading's own markup - a faint span of years, a link - is not part
    // of its name; the entities esc() wrote stay as they are. The count goes
    // with its contents: the app names a table from the Section's TITLE
    // (SectionTitle in components/Page.jsx), which the count is not, so
    // keeping it here would have a screen reader hear "Open gaps 10" on one
    // half of the site and "Open gaps" on the other.
    heading = text
      .replace(/<span class="count">[\s\S]*?<\/span>/g, ' ')
      .replace(/<[^>]+>/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
    return match
  })
  // The claim is the build's, not a sample's. The smoke suite compares the two
  // halves on the forty routes it visits; this covers all 3,540 pages, and the
  // way to leave a table unnamed is to write one above the page's first
  // heading - which is a body worth stopping for rather than shipping.
  if (/<table>(?!<caption)/.test(named)) die('prerender: a table with no heading above it, so no caption')
  return named
}

/**
 * The static page in the app's own shapes.
 *
 * Every route's body below is written the way a page in the app is built:
 * a heading, a standfirst, then a run of <h2>-led blocks. In the app that
 * is a <Page> and a run of <Section>s (components/Page.jsx). The static
 * half said the same thing in a second vocabulary — a bare h1, bare h2s,
 * bare sections — and app.css carried its own treatment for each of them,
 * a hundred-odd lines describing a design that existed on no other surface
 * (VD-01). So the reader who arrived before the database opened was shown
 * one design and then, silently, another.
 *
 * This puts the app's class names on the markup this file already writes,
 * and nothing else: `.page`, its `<header>`, and a `.section` per block.
 * One set of rules then draws both halves, and neither can drift.
 *
 * The h1 and the lede move into the header exactly as written and still
 * adjacent — smoke.mjs reads that pair straight out of the HTML, and the
 * pair is also what PD-16 put there.
 *
 * A body that already opens on its own top-level <section> — a race page's
 * tiles and classification, a car page's tiles — carries the class itself
 * and is left alone; wrapping it would nest a section in a section for no
 * gain.
 */
// A race page's session-sheets disclosure (PD-57) also starts a block: it
// has no h2 of its own at this depth, and Race.jsx renders it as a section
// beside the others rather than inside the one before it.
// A recorded disagreement is an <aside> with an h2 inside it, and the pages
// render <Disagreement> between sections, as a child of the page itself
// (app.css draws `.page > .disagreement`). So an aside at the top level is a
// block of its own, written as it stands, and its h2 is its heading rather
// than the start of a section. Before asides were counted, that h2 started a
// section inside the open aside, and the browser closed the aside empty with
// its contents in a plain section beneath it (VD-87).
const SECTIONING = /<(\/?)(section|h2|aside)\b|<details class="session-sheets"|<nav class="on-this-page"/g

const sectioned = (html) => {
  // A block starts at every h2 that is not already inside a section of its
  // own. Depth is counted because a race's Classification <h2> sits inside
  // its own <section> and is that section's heading, not the start of a new one.
  // Each start is where a block begins and whether it is wrapped: an aside,
  // and whatever follows one before the next h2 - a <Note> beside the
  // disagreement in the app, which is not inside a section either - are
  // written as they stand.
  const starts = []
  let depth = 0
  // matchAll rather than exec in a loop: the regex is module-scoped and
  // global, so a loop would carry its lastIndex from one page into the next.
  for (const match of html.matchAll(SECTIONING)) {
    const [, close, tag] = match
    // The *On this page* strip is a block of the page in the app, beside the
    // sections rather than in one, and holds no heading: it stands as written,
    // and so does what follows it up to the next block.
    if (match[0].startsWith('<nav')) {
      if (depth === 0) starts.push({ at: match.index, bare: true }, { at: html.indexOf('</nav>', match.index) + 6, bare: true })
      continue
    }
    if (tag === 'section' || tag === 'aside') {
      if (tag === 'aside' && !close && depth === 0) starts.push({ at: match.index, bare: true })
      depth += close ? -1 : 1
      if (tag === 'aside' && close && depth === 0) starts.push({ at: html.indexOf('>', match.index) + 1, bare: true })
    } else if (!close && depth === 0) starts.push({ at: match.index, bare: false })
  }
  // What comes before the first h2 is a block of its own — a strip of tiles
  // under the title is a titleless <Section> in the app too. A body whose
  // opening run is already its own sections (a race page, a car page) carries the class
  // itself and is left as written, since nesting one in another gains nothing.
  const head = starts.length ? html.slice(0, starts[0].at) : html
  const wrap = (part) => (part.trim() ? `<section class="section">${part}</section>` : '')
  return [
    head.includes('<section') ? head : wrap(head),
    ...starts.map(({ at, bare }, i) => {
      const part = html.slice(at, i + 1 < starts.length ? starts[i + 1].at : html.length)
      return bare ? part : wrap(part)
    }),
  ].join('')
}

/**
 * The page header's opening, as components/Page.jsx's <Page> draws it: the
 * eyebrow, the h1 and the lede, in that order and in its classes (VD-79,
 * DP-03). The aside - a stepper, a circuit's photograph, a livery band -
 * follows in the body, and structure() lifts the whole run into <header>.
 * The static page used to write no eyebrow at all, so on 1,196 race pages,
 * 862 driver pages and every constructor, circuit, car and Grand Prix page
 * a line appeared above the heading at the handover and moved it down
 * (VD-56).
 */
const opening = ({ eyebrow = null, title, lede = null }) =>
  `${eyebrow ? `<p class="eyebrow">${dated(eyebrow)}</p>` : ''}<h1>${esc(title)}</h1>${lede ? `<p class="lede">${esc(lede)}</p>` : ''}`

const structure = (body, tail = '') => {
  // The stepper belongs to the header, because <Page aside> renders it there:
  // a nav left in the body would be swept into the first section instead, and
  // the two halves would put the same two links in different places.
  // The circuit's photograph is the header's too (VD-62), for the same
  // reason: Circuit.jsx passes it as <Page aside>. Its wrapper closes on the
  // figure's own </figure>, which a photograph holds exactly one of. A
  // driver's portrait is the same block, drawn smaller, and comes after the
  // livery band: it stands to the band's right, and what is on the right is
  // read second (PD-18).
  // The eyebrow and the livery band are the header's as well (VD-79): Page
  // draws the one above the h1 and takes the other as its aside, as it takes
  // a constructor's livery ribbon in the band's place (VD-115). So is a
  // race's weather line (AF-142), which Race.jsx passes in its aside too.
  const head = body.match(
    /^\s*(<p class="eyebrow">[\s\S]*?<\/p>\s*)?(<h1\b[\s\S]*?<\/h1>)(\s*<p class="lede">[\s\S]*?<\/p>)?(\s*<div class="race-weather">[\s\S]*?<\/div>)?(\s*<nav class="stepper"[\s\S]*?<\/nav>)?(\s*<div class="page-photo">[\s\S]*?<\/figure>\s*<\/div>)?(\s*<p class="livery-band">[\s\S]*?<\/p>|\s*<div class="livery-ribbon[ "][\s\S]*?<p class="livery-ribbon-credit">[\s\S]*?<\/details><\/div>)?(\s*<div class="page-photo page-portrait">[\s\S]*?<\/figure>\s*<\/div>)?/,
  )
  if (!head) die('prerender: a page body that does not open on an h1')
  return `<article class="page"><header>${head.slice(1).map((part) => part?.trim() ?? '').join('')}</header>${sectioned(
    body.slice(head[0].length),
  )}${tail}</article>`
}

const page = ({
  path,
  title,
  description,
  body,
  jsonld = null,
  trail = null,
  onward = null,
  image = null,
  lastmod = null,
  sources = null,
  // The page this one is a copy of, where it is one (IA-06): the canonical,
  // og:url and the citation name it, and the sitemap leaves this one out.
  canonical = null,
}) => {
  // The tables this page's body drew that broke the fold rule (VD-82).
  for (const fault of unplacedFaults) foldFaults.push(`/${path}  ${fault}`)
  unplacedFaults = []
  // The citation names the page by the address the canonical carries.
  pages.push({
    path,
    canonical: canonical ?? path,
    title,
    description,
    jsonld,
    image,
    lastmod: stamp(lastmod),
    html: chrome(
      nameTables(structure(body, onward ? onwardBand(onward) : '')),
      trail ? crumbs(trail) : '',
      `${ORIGIN}${href(canonical ?? path)}`,
      sources,
      // The address the reader is at, which is what NavLink reads, rather
      // than the canonical.
      path,
    ),
  })
}



// Who can still win the season being run (AF-132), worked out once from the
// queries the app's home, race, driver and constructor pages read, and
// printed on each of them as the app prints it.
const fightRows = (key) => all(FIGHT_QUERIES[key][0])
const TITLE = currentTitle(fightRows, META.built)

// ------------------------------------------------------------------- home
//
// The home page, from src/queries/home.js - the same queries, figures,
// headings and sentences the app draws (PD-40, PD-48). What used to be here
// was a second home page about the same database: a different headline, a
// key/value list, the last ten champions, and nothing at all about the season
// being run. A reader who arrived cold read that one and then watched it be
// replaced, and a crawler indexed whichever half it was served.

{
  const shape = one(HOME_SHAPE)
  const seasons = all(PER_SEASON)
  const latest = one(LATEST_RUN)
  const upcoming = one(HOME_NEXT)
  // The season after this one, named only when this one is over.
  const after = one(NEXT_SEASON)?.year ?? null
  const now = one(SEASON_NOW)
  const lead = all(SEASON_LEAD)
  const { headline, title } = NAMES.home()
  // The shape of the championship, drawn (VD-123): Home.jsx's figure, its
  // finding, markers and key from chartNotes(), at the column chart's width,
  // its numbers behind the app's disclosure. A figure, not a lead one.
  const shown = chartNotes(seasons)
  const chartFigure = leadFigure({
    heading: CHART_HEADING,
    slot: false,
    lead: false,
    part: true,
    keyBeside: true,
    note: chartNote(seasons),
    finding: shown.finding,
    kicker: shown.kicker,
    annotations: shown.notes,
    plot: columnSvg(
      {
        data: chartData(seasons),
        height: CHART_HEIGHT,
        labelPeak: false,
        label: chartLabel(shape),
        marks: shown.marks,
        bands: shown.bands,
      },
      null,
      COLUMN_WIDTH,
    ),
    table: table(
      CHART_COLUMNS.map((c) => c.label),
      seasons.map((row) => [link(`seasons/${row.year}`, row.year), num(row.rounds), num(row.run)]),
      { aligns: CHART_COLUMNS.map((c) => c.align), rowHeaders: [true], unfolded: UNFOLDED.figure },
    ),
  })

  // The season plate (VD-109), as Home.jsx works it out from the same rows,
  // and what the next race still says of the titles beside it.
  const plate = homePlate({ now, lead, title: TITLE })
  const ahead = homeAhead(TITLE, upcoming, plate?.said)

  // The winning car's colour, as Home.jsx takes it from the same row.
  const winner = latest
    ? colourForEntry({
        constructorId: latest.constructor_id,
        country: latest.constructor_country,
        year: latest.year,
        team: latest.constructor,
      })
    : null

  // The season cycle (AF-135), at the static half's clock: the build's own
  // day, as every other page here reads it. The app works the state out
  // again at the reader's, and says what is true then.
  const cycleSessions = all(HOME_NEXT_SESSIONS)
  const cycle = homeCycle({ now, latest, next: upcoming, sessions: cycleSessions }, STATIC_NOW)
  const lap = cycle.state === CYCLE.weekend ? lapLayout(upcoming.outline, cycleSessions, STATIC_NOW) : null
  // The last race's podium, in every state of the cycle (VD-109).
  const steps = latest ? lastPodium(all(PODIUM)) : null
  const reach =
    cycle.state === CYCLE.results && TITLE
      ? (reachFigures(TITLE, TITLE.year, teamsByDriver(all(FIGHT_TEAMS)))[0] ?? null)
      : null
  const nextStarts = cycle.state === CYCLE.off ? [] : winnerStarts(all(HOME_NEXT_STARTS))
  const nextStartsRows = startsTable(nextStarts)
  const history = Boolean(upcoming?.circuit) && nextStartsRows.some((row) => row.key.startsWith('slot-'))

  const racePlace = (race) =>
    `<p class="muted small">${[race.circuit ? esc(race.circuit) : null, raceDates(race) ? raceDatesHtml(race) : null].filter(Boolean).join(' \u00b7 ')}</p>`

  // Home.jsx's LastRace: beside the champion on the plate, or in the season
  // block where there is no plate.
  const lastPanel = !latest
    ? ''
    : `<div class="round-panel"><p class="eyebrow">${esc(LAST_RACE)}</p><h3>${link(`races/${latest.year}/${latest.round}`, `${latest.year} ${latest.name_used}`)}</h3>
        ${racePlace(latest)}
        ${
          steps
            ? slabsHtml(steps)
            : `<p>${esc(WON_BY)}${
          latest.winner_id ? link(`drivers/${latest.winner_id}`, latest.winner) : esc(UNRECORDED_WINNER)
        }${
          latest.constructor
            ? `${esc(WON_FOR)}<span class="livery-prose-pair">${liveryMark(winner, true)}${
                latest.constructor_id
                  ? link(`constructors/${latest.constructor_id}`, latest.constructor)
                  : `<span>${esc(latest.constructor)}</span>`
              }</span>`
            : ''
        }.</p>`
        }
        ${milestonesHtml(all(LATEST_MILESTONES))}
        <p>${link(`races/${latest.year}/${latest.round}`, CLASSIFICATION_LINK)}</p></div>`

  // The homepage review's round two, as Home.jsx reads them: the leader's
  // season in figures, and with no round of this season left, the next
  // season's first race. The days to it are the app's alone, at the reader's
  // date: a count from the build's day is wrong by the next morning (it read
  // 97 with 75 to go, 2026-12-29), so the static half holds the line's
  // height, empty, and states no number.
  const numbers = one(LEADER_SEASON) ?? null
  const opener = upcoming ? null : (one(OPENER) ?? null)

  // Both panels read `now`, and the block they sit in is drawn only where
  // there is a season being run, so neither is built without one.
  const nextPanel = !now
    ? ''
    : `<div class="round-panel"><p class="eyebrow">${esc(cycle.state === CYCLE.weekend ? THIS_WEEKEND : NEXT_RACE)}</p>${
    upcoming && cycle.state === CYCLE.weekend
      ? `<h3>${link(`races/${upcoming.year}/${upcoming.round}`, `${upcoming.year} ${upcoming.name_used}`)}</h3>
        <p class="muted small">${raceDatesHtml(upcoming)} \u00b7 round ${esc(upcoming.round)}</p>${
          cycle.run ? `\n        <p>${dated(resultsPending(upcoming))}</p>` : ''
        }${
          lap ? `\n        ${weekendLapHtml(upcoming, lap)}` : ''
        }${
          cycleSessions.length
            ? `\n        <p class="muted small">${esc(sessionsClock(null))}</p><ol class="weekend-sessions">${cycleSessions
                .map((s, k) => {
                  const state = lap?.stops[k]?.state
                  return `<li${state ? ` data-state="${esc(state)}"` : ''}><span>${state ? '<i class="lap-mark" aria-hidden="true"></i>' : ''}${esc(s.name)}${
                    state ? `<span class="sr-only">, ${esc(LAP_WORDS[state])}</span>` : ''
                  }</span>${timeHtml(s.start_utc, 'UTC')}</li>`
                })
                .join('')}</ol>`
            : ''
        }${ahead ? `\n        <p>${esc(ahead)}</p>` : ''}
        <p>${link(`seasons/${upcoming.year}`, calendarLink(upcoming.year))}</p>`
      : upcoming
      ? `<h3>${link(`races/${upcoming.year}/${upcoming.round}`, `${upcoming.year} ${upcoming.name_used}`)}</h3>
        <p class="muted small">${raceDatesHtml(upcoming)} \u00b7 round ${esc(upcoming.round)}</p>
        <p class="muted">${esc(stillToRunNote(now))}</p>${ahead ? `\n        <p>${esc(ahead)}</p>` : ''}
        <p>${link(`seasons/${upcoming.year}`, calendarLink(upcoming.year))}</p>`
      : `${
          opener
            ? `<h3>${link(`races/${opener.year}/${opener.round}`, `${opener.year} ${opener.name_used}`)}</h3>
        <p class="muted small">${raceDatesHtml(opener)} \u00b7 ${esc(openerPlace(opener))}</p>${
          daysUntil(opener.date_iso, BUILT) ? '<p class="countdown" aria-hidden="true"><span class="countdown-n num">&nbsp;</span></p>' : ''
        }`
            : `<p class="muted">${esc(seasonComplete(now.year))}</p>`
        }${after ? `<p>${link(`seasons/${after}`, calendarLink(after))}</p>` : `<p class="muted">${esc(NOTHING_SCHEDULED)}</p>`}`
  }</div>`

  // The season being run, as Home.jsx's seasonBody: inside the plate's
  // main column where there is a plate with a last race beside it (the
  // homepage flow review), its own section with the last race in it where
  // there is not.
  const merged = Boolean(now && plate && lastPanel)
  // The champion's band, as Home.jsx draws it: with no round left to run,
  // and only with a photograph canShow() allows.
  const car = !upcoming && merged ? (one(CHAMPION_CAR) ?? null) : null
  const band = car && canShow(car) ? car : null
  const seasonBody = now
    ? `${plate && numbers?.races ? `<p class="eyebrow">${esc(leaderHeading(plate.name, now))}</p>` : ''}${tiles(plateStrip(now, plate, numbers))}
      ${merged ? nextPanel : `<div class="split">${plate ? '' : lastPanel}${nextPanel}</div>`}${
        reach
          ? `<div class="figure-part"><h3>${esc(reachHeading(reach.title))}</h3>${figure(
              reachHeading(reach.title),
              reach.note,
              fromColumns(reach.columns, reach.rows, {}, { unfolded: UNFOLDED.figure }),
              { plot: reachSvg(reach, COLUMN_WIDTH) },
            )}</div>`
          : ''
      }${
        history
          ? `<div class="figure-part"><h3>${esc(startsHeadingAt(upcoming.circuit))}</h3>${figure(
              startsHeadingAt(upcoming.circuit),
              startsNote(drawnColours(nextStarts)),
              fromColumns(STARTS_COLUMNS, nextStartsRows, {}, { unfolded: UNFOLDED.figure }),
              { plot: gridStartsSvg(nextStarts, startsLabel(nextStartsRows)) },
            )}</div>`
          : ''
      }
      <p class="season-more">${link(`seasons/${now.year}`, seasonLink(now.year))}</p>`
    : ''

  // The plate's section (VD-109): the season plate, the season under the
  // champion, and the last race beside them.
  const plateBlock = plate
    ? `<section class="section">${seasonPlateHtml(
        plate,
        lastPanel,
        true,
        merged ? seasonBody : '',
        band ? photograph(band, BAND_WIDTH, championCarCaption(band)) : '',
      )}</section>`
    : ''

  // Its own <section>, as the plate's is, so that nothing after it is taken
  // into the section its h2 would otherwise start (sectioned()).
  const seasonBlock = now && !merged ? `<section class="section">${heading(seasonHeading(now.year))}${seasonBody}</section>` : ''

  // What the database holds, in a line - Home.jsx's HoldingsLine - the
  // index's last line.
  const holdings = `<p class="db-line">${esc(DB_LINE_LEAD)}${dbLine(shape)
    .map((part) => `<b>${esc(part.value)}</b> ${esc(part.words)}`)
    .join(' \u00b7 ')}. ${link(DB_LINE_LINK.to.replace(/^\//, ''), DB_LINE_LINK.text)}</p>`

  // The opening slot (VD-92), as Home.jsx writes it: after the plate, and
  // kept to the band beside the header; none with the champion's band.
  const opening = band ? null : openingRace(latest, upcoming, now)
  const caption = opening ? openingCaption(opening) : null
  const openingSlot = slot(
    opening
      ? outlineCardHtml(
          opening.race.outline,
          opening.race.circuit,
          opening.race.f1db_layout_id,
          `${esc(caption.text)}${caption.dates ? `, ${raceDatesHtml(caption.dates)}` : ''}.`,
        )
      : '',
    true,
  )

  page({
    path: '',
    title,
    description:
      `Every championship race, classification, qualifying sheet and pit stop from ${SPAN_FROM} to ${SPAN_TO}, queried in your browser. Every figure traceable to a source; every blank an unestablished fact rather than a zero.`,
    jsonld: {
      '@context': 'https://schema.org',
      '@type': 'WebSite',
      name: SITE,
      url: `${ORIGIN}${BASE}`,
      description:
        `A normalised, verifiable SQLite database of Formula One championship racing, ${SPAN}.`,
      license: 'https://creativecommons.org/licenses/by-sa/4.0/',
    },
    body: `
      <h1>${esc(headline)}</h1>
      <p class="lede">${esc(HOME_LEDE)}</p>
      ${plateBlock}
      ${openingSlot}
      ${seasonBlock}
      <section class="section">${heading(BOARD_HEADING)}
      <p class="note">${esc(BOARD_NOTE)}</p>
      <div class="board index">${BOARD.map(
        ({ to, label, count, blurb }) =>
          `<a href="${esc(href(to.replace(/^\//, '')))}"><b>${esc(label)}${
            count ? `<span class="n">${esc(number(shape[count]))}</span>` : ''
          }</b><p>${esc(blurb)}</p></a>`,
      ).join('')}</div>
      ${holdings}</section>
      <section class="section">${heading(ARCHIVE_HEADING)}
      <div class="archive-part"><h3>${esc(ON_THIS_DAY_HEADING)}</h3>
      ${todayRacesHtml(all(ON_THIS_DAY), isoToday(BUILT))}
      <p>${link('on-this-day', ON_THIS_DAY_LINK)}</p></div>
      ${chartFigure}</section>
      ${heading(READING_HEADING)}
      <p class="note">${esc(READING_NOTE)}</p>
      <div class="grid">${reading(shape)
        .map(
          ({ head, body, link: to }) =>
            `<div class="convention"><b>${esc(head)}</b><p class="muted small">${esc(body[0])}${
              to ? link(to.to.replace(/^\//, ''), to.text) : ''
            }${esc(body[1] ?? '')}</p></div>`,
        )
        .join('')}</div>`,
  })
}

// ---------------------------------------------------------------- seasons

// A name as the app renders it: a link where it has an id, and after it
// the undecided title's "so far" tag - the row is a leader, not a champion.
const seasonMarked = (path, idKey, open) => (name, row) =>
  row.not_started
    ? tag(NOT_YET_RUN)
    : `${row[idKey] ? link(`${path}/${row[idKey]}`, name) : text(name)}${row[open] && name ? ` ${tag(SO_FAR)}` : ''}`

/**
 * The seasons list over whichever seasons it is given, as Seasons.jsx's
 * SeasonsTable draws it: every one on /seasons, an era's on /eras/<year>
 * (IA-25). The seasons register either way, for the fold.
 */
const seasonsTable = (rows) =>
  fromColumns(SEASONS_COLUMNS, rows, {
    year: (year) => link(`seasons/${year}`, year),
    champion: seasonMarked('drivers', 'champion_id', 'undecided'),
    champion_team: (name, row) => (row.champion_team_id ? link(`constructors/${row.champion_team_id}`, name) : text(name)),
    runner_up: (name, row) =>
      `${row.runner_up_id ? link(`drivers/${row.runner_up_id}`, name) : text(name)}${row.running && !row.undecided && name ? ` ${tag(SO_FAR)}` : ''}`,
    constructors_champion: seasonMarked('constructors', 'constructors_champion_id', 'team_undecided'),
    title_race: (value, row) => titleRaceSvg(value, titleRaceText(value, row)),
  }, { unfolded: UNFOLDED.register, footer: SEASON_LIST_FOOTER })

{
  // The list and each season's page read web/src/queries/seasons.js and
  // season.js - the app's own queries, column lists and heading rule (PD-02,
  // rung two; IA-17) - so the two renderers cannot disagree about a row, a
  // column or whether the season is over.
  const seasons = all(SEASONS)
  const names = Object.fromEntries(all('SELECT id, full_name FROM drivers').map((d) => [d.id, d.full_name]))
  const teams = Object.fromEntries(all('SELECT id, name FROM constructors').map((c) => [c.id, c.name]))
  const driver = (id) => (id ? link(`drivers/${id}`, names[id] ?? id) : '—')
  const team = (id) => (id ? link(`constructors/${id}`, teams[id] ?? id) : '—')

  page({
    path: 'seasons',
    title: NAMES.seasons().title,
    description: `All ${seasons.length} FIA Formula One World Championship seasons, with the drivers' and constructors' champions, points and margin for each.`,
    trail: TRAIL.seasons(),
    onward: ONWARD.seasons(),
    body: `
      ${opening({ title: NAMES.seasons().headline, lede: SEASONS_LEDE })}
      ${seasonsTable(seasons)}`,
  })

  for (const { year } of all('SELECT year FROM seasons ORDER BY year DESC')) {
    const s = one(SEASON, year)
    const neighbours = one(SEASON_NEIGHBOURS, year) ?? {}
    const calendar = all(CALENDAR, year)
    const final = all(FINAL, year)
    const driversFinal = final.filter((r) => r.table_type === 'drivers')
    const constructorsFinal = final.filter((r) => r.table_type === 'constructors')
    const entrants = entrantNames(all(ENTRANTS, year), all(ENTRANT_CHASSIS, year), all(ENTRANT_ENGINES, year))
    const grid = one(GRID, year)
    const currentGrid = all(CURRENT_GRID, year)
    // The next round, on the page of the season being run only (PD-49): the
    // same row, sessions and past winners Season.jsx draws. No trace yet: the
    // circuit pages state it from f1-geometry.db (CR-33), and this section is
    // CR-126 (#1384).
    const next = one(NEXT_ROUND, year)
    const nextSessions = next ? all(SEASON_SESSIONS, year).filter((row) => row.round === next.round) : []
    const wonHere = next ? all(WON_HERE, year) : []
    const nextSection = (() => {
      if (!next) return ''
      const line = nextLine(next)
      return `<h2>${esc(NEXT_HEADING)}</h2>
        <p class="measure">${esc(line.before)}${line.dated ? raceDatesHtml(next) : ''}${esc(line.colon)}${link(`races/${year}/${next.round}`, next.name_used)}${
          next.sprint ? ` ${tag(SPRINT)}` : ''
        }${esc(line.at)}${next.circuit_id && next.circuit ? link(`circuits/${next.circuit_id}`, next.circuit) : esc(line.circuit)}${esc(line.after)}</p>
        <div${next.outline ? ' class="with-outline"' : ''}><div>${
          nextSessions.length ? `${fromColumns(SESSION_COLUMNS, nextSessions, {}, { footer: TIMETABLE_NOTE })}` : ''
        }</div>${outlineCard(
          next.outline,
          next.circuit,
          next.f1db_layout_id,
          raceOutlineCaption(next),
          outlineCredit(raceOutline(next)),
        )}</div>
        <h2>${esc(WON_HERE_HEADING)}</h2>
        ${note(wonHereNote(next, wonHere))}
        ${fromColumns(WON_HERE_COLUMNS, wonHere, {
          year: (value) => link(`seasons/${value}`, value),
          name_used: (name, row) => link(`races/${row.year}/${row.round}`, name),
          winner: (name, row) =>
            row.winner_id && !String(name ?? '').includes(' / ') ? link(`drivers/${row.winner_id}`, name) : text(name),
          constructor: (name, row) => (row.constructor_id ? link(`constructors/${row.constructor_id}`, name) : text(name)),
        })}`
    })()
    // Two different questions, as on the app's page. `live`: is there a round
    // still to run? `running`: are these tables still a leader's, with no
    // champion yet or rounds to run? The first decides whether the headings
    // say final; the second what the page opens with and what it answers.
    const live = stillRunning(calendar)
    const running = (!s.drivers_champion || live) && driversFinal.length >= 2
    const standings = all(SEASON_STANDINGS, year)
    const after = latestRound(standings)
    const run = calendar.filter((r) => r.status === 'completed').length
    const [lead, second] = driversFinal
    const teamLead = constructorsFinal[0] ?? null
    const gap = running ? lead.points - second.points : null
    // A season nobody has raced yet: its champion slots are not unknown,
    // they are NOT YET RUN, and the app's page says so too (IA-17). Null
    // drivers on v_season_grid is the same distinction - a grid nobody has
    // published is not a grid of nobody - so the sentence is dropped rather
    // than made to count to zero.
    const notRun = run === 0
    // Why there is no constructors' table, where there is none — the app's
    // sentence, from the same module (CD-32).
    const noConstructors = noConstructorsNote(year, notRun)
    // The same sentences the app prints, from the same function and the same
    // rows (PD-28): who can still win the drivers' title, which opens the
    // lede (VD-90), then under the tiles what is left to win and the round
    // and build date the answer stands at.
    const answer = running
      ? seasonAnswer({
          season: s,
          rounds: calendar,
          standings,
          drivers: driversFinal,
          constructors: constructorsFinal,
          remaining: one(REMAINING, year),
          afterRound: after,
          built: META.built,
          year,
          places: all(PLACES, year),
        })
      : null
    // The reach charts (AF-132), Season.jsx's, each in a figure part of its
    // own under one heading, with its numbers open beneath it.
    const reach = reachFigures(answer, year, teamsByDriver(all(DRIVER_TEAMS, year)))
    const reachSection = reach.length
      ? `<h2>${esc(REACH_HEADING)}</h2><div class="split">${reach
          .map(
            (f) =>
              `<div class="figure-part"><h3>${esc(f.title)}</h3>${figure(f.title, f.note, fromColumns(f.columns, f.rows, {}, { unfolded: UNFOLDED.figure }), {
                plot: reachSvg(f, COLUMN_WIDTH),
              })}</div>`,
          )
          .join('')}</div>${clinchParts(answer?.clinch)}`
      : ''
    // The title race that leads the page (VD-73): Season.jsx's figure, from
    // queries/season.js, in the slot after the tiles.
    const race = titleRaceFigure({
      year,
      live,
      drivers: driversFinal,
      standings,
      teams: teamsByDriver(all(DRIVER_TEAMS, year)),
      remaining: one(REMAINING, year) ?? null,
      rounds: calendar,
      entries: all(CONTENDER_ENTRIES, year),
      champion: s.drivers_champion,
      places: all(PLACES, year),
    })
    const raceChart = race
      ? leadFigure({
          heading: race.heading,
          note: race.note,
          finding: race.finding,
          kicker: race.kicker,
          annotations: race.annotations,
          plot: lineSvg(race, LEAD_WIDTH),
          table: fromColumns(TITLE_RACE_COLUMNS, race.rows, {}, { unfolded: UNFOLDED.figure }),
        })
      : ''
    const entered =
      grid && grid.drivers !== null
        ? `${num(grid.drivers)} drivers, ${num(grid.constructors)} constructors, ${num(grid.engine_manufacturers)} engine makers — counted from the entries, whether or not they started`
        : notRun
          ? null
          : '—'

    // What leads (PD-58), in Season.jsx's order: a season with a round still
    // to run reads its calendar before standings that are not final yet, a
    // concluded one reads who won first. The grid, the photographs and the
    // entrants follow both.
    const seasonCalendar = `
  <h2>The calendar</h2>
  ${outlineStrip(year, calendar)}
  ${fromColumns(CALENDAR_COLUMNS, calendar, {
    name_used: (name, row) => `${link(`races/${year}/${row.round}`, name)}${row.sprint ? ` ${tag(SPRINT)}` : ''}`,
    circuit: (name, row) => (row.circuit_id ? link(`circuits/${row.circuit_id}`, name ?? row.circuit_id) : text(name)),
    winner: (name, row) =>
      row.status !== 'completed'
        ? tag(NOT_YET_RUN)
        : row.winner_id && !String(name ?? '').includes(' / ')
          ? link(`drivers/${row.winner_id}`, name)
          : text(name),
    // Nothing on a round still to come, as the app draws it: the
    // Winner cell beside it carries the "not yet run" tag, and three
    // more em dashes said a fact was missing about a race that has not
    // happened (CD-37). roundResult in lib/format.js is the rule.
    winning_team: (name, row) =>
      row.status !== 'completed' ? '' : row.winning_team_id ? link(`constructors/${row.winning_team_id}`, name) : text(winningCar(row)),
  }, { unfolded: UNFOLDED.subject, footer: CALENDAR_FOOTER })}
  ${calendar.some((row) => row.status === 'scheduled') ? calendarNote({ follows: true }) : ''}`
    // Season.jsx's standingsRenders(): the mark beside each name, the
    // champion's pill, and each total with its bar against the leader's
    // (VD-110), all from queries/season.js, on the rows it marks as the
    // leader's (VD-105).
    const marking = { year, teams: teamsByDriver(all(DRIVER_TEAMS, year)), season: s, crowned: answer?.crowned }
    const seasonStandings = `
  <h2>${esc(standingsHeading("Drivers'", live, after))}</h2>
  ${
    driversFinal.length
      ? fromColumns(DRIVERS_FINAL_COLUMNS, driversFinal, standingsLinks('drivers', driversFinal, marking), {
          unfolded: UNFOLDED.subject,
          footer: DRIVERS_FINAL_FOOTER,
          leader: standingsLeader,
        })
      : notRun
        ? `<p class="state is-empty">${esc(NOT_RUN_STANDINGS)}</p>`
        : EMPTY_STATE
  }
  <h2>${esc(standingsHeading("Constructors'", live, after))}</h2>
  ${
    constructorsFinal.length
      ? fromColumns(CONSTRUCTORS_FINAL_COLUMNS, constructorsFinal, standingsLinks('constructors', constructorsFinal, marking), {
          unfolded: UNFOLDED.subject,
          footer: constructorsFooter(constructorsFinal.some((r) => r.engine_id)),
          leader: standingsLeader,
        })
      : noteBox(noConstructors.head, noConstructors.body)
  }`
    page({
      path: `seasons/${year}`,
      lastmod: LAST_RUN.season.get(String(year)),
      sources: seasonSources(all(SEASON_SOURCES, year), all(TITLE_SOURCES), { answer, remaining: one(REMAINING, year) ?? null, tie: all(TIE_SOURCES, year) }),
      title: NAMES.season(year).title,
      description: s.champion && running
        ? `${s.champion} is the ${year} Formula One World Champion, with ${run} of ${s.rounds ?? '?'} rounds run. Every race, winner, pole and fastest lap.`
        : s.champion
        ? `${s.champion} won the ${year} Formula One World Championship for ${s.champion_team_name ?? '—'} with ${s.champion_points ?? '—'} points over ${s.rounds ?? '?'} rounds. Every race, winner, pole and fastest lap.`
        : running
          ? `${lead.entity} leads the ${year} Formula One World Championship by ${num(gap)} points after ${after ?? run} of ${s.rounds ?? '?'} rounds. Every race, winner, pole and fastest lap.`
          : notRun
            ? `The ${year} Formula One World Championship: a calendar of ${s.rounds ?? '?'} announced rounds, ${NOT_YET_RUN}. Every venue, weekend and Sprint round.`
            : `The ${year} Formula One World Championship: ${s.rounds ?? '?'} rounds, with every race, winner, pole and fastest lap.`,
      trail: TRAIL.season(year),
      onward: ONWARD.season({ season: s, year, neighbours }),
      jsonld: {
        '@context': 'https://schema.org',
        '@type': 'SportsSeason',
        name: `${year} FIA Formula One World Championship`,
        startDate: String(year),
        url: `${ORIGIN}${href(`seasons/${year}`)}`,
      },
      body: `
        ${opening({ eyebrow: EYEBROWS.season(s.rounds, run), title: NAMES.season(year).headline, lede: seasonLede(s.notes, answer?.who) })}
        ${stepperNav(seasonSteps(neighbours))}
        ${opened(
          `${seasonPlateHtml(seasonPlate({ season: s, year, running }))}${tiles(titleStrip({ season: s, year, running, run, notRun, lead, second, teamLead }))}${
            answer?.basis ? `<p class="faint">${dated(answer.basis)}</p>` : ''
          }`,
          raceChart,
        )}
        ${reachSection}
        ${nextSection}
        ${live ? seasonCalendar + seasonStandings : seasonStandings + seasonCalendar}
        ${
          currentGrid.length
            ? `<h2>${esc(GRID_HEADING)}</h2>${explain(GRID_NOTE)}${fromColumns(GRID_COLUMNS, currentGrid, {
                driver: (name, row) =>
                  `${row.driver_id ? link(`drivers/${row.driver_id}`, name) : text(name)}${
                    row.role && row.role !== 'race' ? ` ${tag(row.role)}` : ''
                  }`,
                team: (name, row) => (row.constructor_id ? link(`constructors/${row.constructor_id}`, name) : text(name)),
              }, { unfolded: UNFOLDED.subject, footer: GRID_FOOTER })}`
            : ''
        }
        <h2>Who entered</h2>
        ${
          // On every season, as Season.jsx draws it: a season nobody has
          // entered yet says so under the heading rather than losing it, so
          // the two halves have the same sections in the same order (VD-79).
          entrants.length
            ? `${fromColumns(ENTRANT_COLUMNS, entrants, {
                constructor: (name, row) =>
                  row.constructor_id ? link(`constructors/${row.constructor_id}`, name ?? row.constructor_id) : text(name ?? row.entrant_name),
                chassis_names: (names, row) =>
                  row.chassis.length ? row.chassis.map((c) => link(`cars/${c.id}`, c.name)).join(', ') : text(names),
              }, { fold: FOLD_NOUN.entrants, footer: ENTRANTS_FOOTER })}`
            : EMPTY_STATE
        }
        ${photographSection(all(SEASON_IMAGES, year), { subjects: true })}
        <h2>${esc(LABELS.provenance)}</h2>
        ${fields([
          // What the old opening list said that the strip above does not
          // (VD-49): the strip is queries/season.js's, as the app's is, and
          // these follow it under the heading Season.jsx gives its own
          // record, at the foot where it puts it.
          ...(running || notRun
            ? []
            : [
                ['Team', team(s.champion_team)],
                ['Runner-up', `${driver(s.runner_up)} — ${num(s.runner_up_points)}`],
              ]),
          ['Engine formula', text(s.engine_formula)],
          ['Tyres', text(s.tyre_suppliers)],
          ['Entered', entered],
          ['Confidence', confidencePill(s.confidence)],
          [AGREED_LABEL, esc(agreedOn('seasons', s.cross_checked))],
        ])}`,
    })
  }
}

// ------------------------------------------------------------------ races

{
  const names = Object.fromEntries(all('SELECT id, full_name FROM drivers').map((d) => [d.id, d.full_name]))
  const teams = Object.fromEntries(all('SELECT id, name FROM constructors').map((c) => [c.id, c.name]))
  const driver = (id, fallback) => (id ? link(`drivers/${id}`, names[id] ?? id) : text(fallback))
  const team = (id, fallback) => (id ? link(`constructors/${id}`, teams[id] ?? id) : text(fallback))

  const races = all(
    `SELECT r.id, r.year, r.round, r.name_used, r.date_iso, r.date_from, r.date_to, r.status, r.sprint, r.note,
            r.on_f1db_calendar, r.gp_id, g.name AS gp_full,
            r.circuit_id, c.name AS circuit, c.locality, c.country, c.length_km, c.turns,
            rr.winner_id, rr.winner, rr.constructor_id, rr.constructor, rr.entrant,
            rr.pole, rr.pole_id, rr.fastest_lap, rr.fastest_lap_id, rr.confidence, rr.source,
            r.f1db_layout_id, r.layout_key, o.path AS outline, o.length_km AS outline_km, o.turns AS outline_turns,
            cl.layout_name, cl.length_km AS layout_km, cl.turns AS layout_turns,
            ${QUALIFYING_LAPS} AS qualifying_laps
       FROM races r
       LEFT JOIN grands_prix g ON g.id = r.gp_id
       LEFT JOIN circuits c ON c.id = r.circuit_id
       ${LAYOUT_RACED_JOIN}
       LEFT JOIN race_results rr ON rr.year = r.year AND rr.round = r.round
       LEFT JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
      ORDER BY r.year DESC, r.round DESC`,
  )

  page({
    path: 'races',
    title: NAMES.races().title,
    description: `All ${races.length.toLocaleString()} FIA Formula One championship Grands Prix with winner, pole, fastest lap and full classification.`,
    trail: TRAIL.races(),
    onward: ONWARD.races(),
    body: `
      <h1>${esc(NAMES.races().headline)}</h1>
      <p class="lede">${esc(RACES_LEDE)}</p>
      <p class="note">${races.length.toLocaleString()} championship Grands Prix. The 200 most recently run
        are listed here; every one of them is reachable from ${link('seasons', 'its season')}.</p>
      ${fromColumns(RACE_COLUMNS, all(RACES).slice(0, 200), {
        year: (year) => link(`seasons/${year}`, year),
        gp_name: (name, row) => `${link(`races/${row.year}/${row.round}`, name)}${row.sprint ? ` ${tag(SPRINT)}` : ''}`,
        circuit: (name, row) => (row.circuit_id ? link(`circuits/${row.circuit_id}`, name ?? row.circuit_id) : text(name)),
        winner: (name, row) =>
          row.status !== 'completed'
            ? tag(NOT_YET_RUN)
            : row.winner_id
              ? `${link(`drivers/${row.winner_id}`, name)}${row.co_winner_id ? ` ${tag(SHARED)}` : ''}`
              : text(name),
        // Blank on a race still to come, as the app draws it (roundResult,
        // CD-43). The slice above holds only races that have run today, but
        // the rule is the column's, not the slice's.
        constructor: (name, row) =>
          row.status !== 'completed' ? '' : row.constructor_id ? link(`constructors/${row.constructor_id}`, name) : text(name),
        pole: (name, row) => (row.status !== 'completed' ? '' : row.pole_id ? link(`drivers/${row.pole_id}`, name) : text(name)),
        fastest_lap: (name, row) =>
          row.status !== 'completed' ? '' : row.fastest_lap_id ? link(`drivers/${row.fastest_lap_id}`, name) : text(name),
      }, { unfolded: UNFOLDED.register, footer: RACES_FOOTER })}`,
  })

  // The same recorded disagreements the app shows beside the fact, in the half
  // a crawler and the first second of a cold visit both see. Leaving this to
  // the app only would put the static page and the app back to describing
  // different documents, which is the fault the chassis pages were fixed for.
  const disagreements = db.prepare(
    `SELECT d.field, d.assessment,
            COALESCE(s.full_name, d.stored_value)  AS stored_value,
            COALESCE(v.full_name, d.derived_value) AS derived_value
       FROM discrepancies d
       LEFT JOIN drivers s ON s.id = d.stored_value
       LEFT JOIN drivers v ON v.id = d.derived_value
      WHERE d.subject = ? AND d.status = 'open'
      ORDER BY d.id`,
  )

  // The four tables read web/src/queries/race.js, the app's own queries and
  // column lists (PD-02, rung four), and the classification is put in the
  // order the app prints it by the same function.
  const rail = (_, row) => `<i class="${esc(railOf(row))}"></i>`
  const driverCell = (name, row) => (row.driver_id ? link(`drivers/${row.driver_id}`, name ?? row.driver_id) : text(name))
  const constructorCell = (name, row) => (row.constructor_id ? link(`constructors/${row.constructor_id}`, name) : text(name))
  // A session sheet's driver, marked where they never started a race - the
  // app's sessionDriverLink, and the column's own text, say the same.
  const sessionDriverCell = (name, row) =>
    driverCell(name, row) + (row.practice_only === 1 ? ` <span aria-hidden="true">${PRACTICE_ONLY_MARK}</span><span class="sr-only">(never started a Grand Prix)</span>` : '')
  const outCell = (value, row) => (finished(value, row.finish_position) ? 'Finished' : missing(value) ? '—' : tag(value))
  // PD-57: a block that leads with an h2 inside the grid at the top of the
  // page carries its own section, as Race.jsx's do. sectioned() starts a
  // block at every h2 not already inside one, so a bare h2 there would cut
  // the grid in half.
  const ownSection = (html) => (html ? `<section class="section">${html}</section>` : '')
  // AF-142: the header's weather line, as Race.jsx's RaceWeather writes it.
  // components/RacePodium.jsx (VD-108): the three slabs where the tiles
  // stood, from lib/podium.js's slab(), and the strip's other tiles on the
  // line under them, each value drawn as tiles() draws it.
  const alsoHtml = (also) =>
    also.length
      ? `<p class="race-also">${also
          .map(
            (item) =>
              `<span><b>${esc(item.label)}</b> ${unestablished(item) ? `<span class="empty">${EMPTY}</span>` : tileValueHtml(item)}${
                item.note ? esc(` · ${item.note}`) : ''
              }</span>`,
          )
          .join(' · ')}</p>`
      : ''
  const racePodiumBlock = (steps, also) =>
    `<div class="race-podium"><p class="eyebrow">${esc(RACE_PODIUM_HEADING)}</p>${slabsHtml(steps)}${alsoHtml(also)}</div>`
  const weatherBlock = (weather) =>
    weather
      ? `<div class="race-weather"><p>${
          weather.mark
            ? `<svg class="weather-mark" viewBox="0 0 16 16" aria-hidden="true"><path d="${esc(WEATHER_MARKS[weather.mark])}"></path></svg>`
            : ''
        }${esc(weather.text)}${
          weather.modelled ? ` (modelled, ${outbound(WEATHER_CREDIT.href, WEATHER_CREDIT.text)})` : ''
        }</p>${
          weather.modelled ? `<details class="table-how"><summary>${esc(WEATHER_HOW)}</summary><p>${esc(weather.method)}</p></details>` : ''
        }</div>`
      : ''
  // How a derived column is worked out, as Race.jsx's ColumnHow writes it;
  // nothing where the table does not show the column. AF-131's distance and
  // PD-44's grid move.
  const columnHow = (how, method, table) =>
    method
      ? `<details class="table-how"><summary>${esc(how)}<span class="sr-only">, ${esc(table)}</span></summary><p>${esc(method)}</p></details>`
      : ''
  const distanceHow = (sheet, table, laps = 1) => columnHow(DISTANCE_HOW, distanceMethod(sheet, laps), table)
  const gridMoveHow = (sheet, table) => columnHow(GRID_MOVE_HOW, gridMoveMethod(sheet), table)

  // The span of rounds with a stop recorded, which a race's empty pit-stop
  // section reads (PD-56, SD-40).
  const pitsFrom = one(PITS_FROM)
  // PD-42: every race's milestones in one read, as RACE_MILESTONES gives
  // Race.jsx one race's (queries/milestones.js says why one read).
  const milestonesHere = milestonesByRace(all(EVERY_MILESTONE))
  for (const r of races) {
    const raceMilestones = milestonesHere.get(`${r.year}/${r.round}`) ?? []
    const neighbours = one(RACE_NEIGHBOURS, r.year, r.round) ?? {}
    // What history says (AF-139), Race.jsx's block from the same queries:
    // the circuit's every layout, on the next round to run and no other.
    // NEXT_RACE_SEASONS is STARTS_SEASONS on that round, which this half
    // has read once already.
    const nextStarts = winnerStarts(all(NEXT_RACE_STARTS, r.year, r.round))
    const historyHere = nextStarts.length
      ? historyBlock({
          races: nextStarts,
          layouts: all(RACE_LAYOUTS, r.year, r.round),
          seasons: STARTS_BY_SEASON,
          reference: { year: r.year, layout: r.layout_key ?? null },
          place: r.circuit ? `at ${r.circuit}` : 'at this circuit',
        })
      : null
    // The rows as the query returns them, which is the order the strip lists
    // a shared pole or fastest lap in, as the app's does; the tables below
    // take the classification's order.
    const entryRows = all(ENTRIES, r.year, r.round)
    const entries = inClassificationOrder(entryRows)
    const raceDisagreements = disagreements.all(`${r.year} round ${r.round}`)
    const flag = gridFlagRows(entryRows)
    // VD-113: its biggest moves, and the finding and kicker they give it.
    const flagStory = gridFlagStory(flag, undrawnOf(entryRows))
    const km = layoutLength(r)
    const qualifying = withDistance(all(QUALIFYING, r.year, r.round), km, r.qualifying_laps)
    const practice = practiceBySession(all(PRACTICE, r.year, r.round), km)
    const sprintQualifying = withDistance(all(SPRINT_QUALIFYING, r.year, r.round), km)
    const sprintResults = inClassificationOrder(all(SPRINT_RESULTS, r.year, r.round))
    const pits = all(PITS, r.year, r.round)
    const scheduled = r.status === 'scheduled'
    const ownPhotographs = all(RACE_PHOTOGRAPHS, r.year, r.round)
    const carImages = all(RACE_IMAGES, r.year, r.round)
    const sessions = all(RACE_SESSIONS, r.year, r.round)
    const stage = raceStage(r, sessions, STATIC_NOW)
    const day = eventDay(sessions, r.date_iso)
    // SD-37: late at the build's own date, as /changes reads it here.
    const late = entryRows.length === 0 ? lateDays(r, BUILT) : null
    // Whatever `status` says, as Race.jsx shows it.
    const pending = scheduled || late !== null ? scheduledNote(r, stage, late) : null
    const headline = NAMES.race(r.year, r.name_used).headline
    // CD-03: the standfirst the page opens on and the description a search
    // result shows are one expression, queries/race.js's, so they cannot come
    // to describe different races - which is what the old description, read
    // off race_results and written only into a meta tag, was free to do. The
    // winners come from the classification this page prints rather than from
    // the view over it, so the sentence and the table below agree by
    // construction on a shared drive.
    const raceWinners = entries.filter((e) => e.finish_position === 1)
    // The derived sentence and then the note, where one is written (SD-39),
    // and the description is the same words: the note explains a round and
    // never replaces what the page says it is. The note is printed once, in
    // the lede, and nowhere else on the page.
    //
    // CD-39, CD-61: the standfirst goes on to what the race meant - the
    // field, the firsts, the wins record, the title - from the same two
    // queries Race.jsx reads, so the two renderers say the same of it.
    const standfirst = raceLede(r, raceWinners, stage, {
      history: all(RACE_HISTORY, r.year, r.round),
      title: titleSettled(all(TITLE_STANDINGS, r.year, r.round), r.round, all(PLACES, r.year)),
    })
    // PD-57: the timetable leads a round not yet run and follows the
    // strategy once a result is held, before the photographs (VD-83), as
    // Race.jsx places it.
    const timetable = sessions.length
      ? `<h2 id="timetable">${esc(TIMETABLE_HEADING)}</h2>${fromColumns(SESSION_COLUMNS, sessions, {}, { footer: TIMETABLE_NOTE })}`
      : ''
    // The day in the house format (CD-39): a search result is the one place
    // the eyebrow's date is not, and summarise() cuts the rest at a sentence
    // end, so the who-won sentence, which comes first, is what survives.
    const when = scheduled ? raceDates(r) : houseDate(r.date_iso, 'long')
    const description = `${headline}${when ? `, ${when}` : ''}. ${standfirst}${
      scheduled ? '' : ' Full classification, grid, pole and fastest lap.'
    }`

    page({
      path: `races/${r.year}/${r.round}`,
      lastmod: r.date_iso,
      title: NAMES.race(r.year, r.name_used).title,
      description: summarise(description),
      trail: TRAIL.race(r.year, r.round, r.name_used),
      onward: ONWARD.race({ race: r, year: r.year, winners: raceWinners, neighbours }),
      sources: isUpcoming(TITLE, r) ? mergeSources(all(RACE_SOURCES, r.year, r.round), fightCitation(fightRows, TITLE)) : all(RACE_SOURCES, r.year, r.round),
      jsonld: {
        '@context': 'https://schema.org',
        '@type': 'SportsEvent',
        name: headline,
        sport: 'Formula One',
        url: `${ORIGIN}${href(`races/${r.year}/${r.round}`)}`,
        ...(r.circuit
          ? { location: { '@type': 'Place', name: r.circuit, address: list([r.locality, r.country]) } }
          : {}),
        ...(r.winner && !scheduled
          ? { winner: { '@type': 'Person', name: r.winner } }
          : {}),
        // The day, not the weekend: a grand prix is a one-day event, and the
        // races that state a weekend are the SCHEDULED ones - exactly where
        // a search engine most wants a date. Still guarded on the shape,
        // because invalid structured data is worse than none.
        //
        // `endDate` beside it, under the same guard, because Search Console
        // asks for both and a grand prix is a one-day event: the same day,
        // not a range. An end date that is not a date is an error where a
        // missing one is a warning (AF-01).
        //
        // eventDay() is the circuit's day rather than `date_iso`, because
        // that is the frame schema.org reads a bare date in; the two differ
        // on Las Vegas, and date_iso is what is left where no timetable is
        // held to derive it from.
        ...(ISO_DAY.test(day ?? '') ? { startDate: day, endDate: day } : {}),
        // A constant, and true of all 1,196 rounds: `races.status` tells a
        // round that has been run from one still to come, and neither is
        // cancelled, postponed or moved online — the states schema.org keeps
        // the other values for.
        //
        // The three Search Console also names are declined. Nothing here
        // sells a ticket, so an `offers` block would be invented, and false
        // structured data is a policy matter rather than a warning; the
        // drivers are not the billed `performer` of a 1950 results page; and
        // each grand prix is organised by its own promoter under an FIA
        // permit, so one constant `organizer` would state a fact about 1,196
        // events that the database holds for none of them.
        eventStatus: 'https://schema.org/EventScheduled',
      },
      body: `
        ${opening({ eyebrow: EYEBROWS.race(r.round, neighbours.rounds, r.date_iso), title: headline, lede: standfirst })}
        ${weatherBlock(raceWeather(one(RACE_WEATHER, r.year, r.round)))}
        ${stepperNav(raceSteps(neighbours))}
        <section class="section">${
          racePodium(r, entryRows)
            ? racePodiumBlock(racePodium(r, entryRows), raceAlso(r, entryRows, qualifying))
            : tiles(raceStrip(r, entryRows, qualifying))
        }</section>
        ${onThisPage(
          raceSections({
            scheduled,
            timetable: sessions.length > 0,
            stake: isUpcoming(TITLE, r),
            history: Boolean(historyHere),
            classification: entries.length > 0,
            milestones: raceMilestones.length > 0,
            gridFlag: gridFlagShown(flag),
            qualifying: qualifying.length > 0,
            sprint: sprintResults.length > 0,
            sprintQualifying: sprintQualifying.length > 0,
            pits: !scheduled && entries.length > 0,
            practice: practice.length > 0,
            photographs: ownPhotographs.some(canShow),
            cars: carImages.some(canShow),
          }),
        )}
        ${pending ? datedNoteBox(pending.head, pending.body) : ''}
        ${scheduled ? ownSection(timetable) : ''}
        ${isUpcoming(TITLE, r) ? ownSection(`<h2 id="stake">${esc(STAKE_HEADING)}</h2><p>${esc(TITLE.who)}</p>${TITLE.basis ? `<p class="faint">${dated(TITLE.basis)}</p>` : ''}${clinchParts(TITLE.clinch)}`) : ''}
        ${ownSection(startsBlock(historyHere, HISTORY_SAYS_HEADING, 'history'))}
        ${
          // VD-131: the line pointing to the disagreements, above the table;
          // the box follows the classification, closed, as Race.jsx has it.
          entries.length ? disagreementPointer(raceDisagreements, 'this race') : ''
        }
        ${
          entries.some((e) => e.shared_drive === 1)
            ? noteBox(SHARED_DRIVE_NOTE.head, SHARED_DRIVE_NOTE.body)
            : ''
        }
        ${
          entries.length
            ? `<section class="section"><h2 id="classification">${esc(CLASSIFICATION_HEADING)}</h2>${fromColumns(classificationColumns(entries), entries, {
                rail,
                position_text: (_, row) =>
                  missing(row.finish_position) ? `<span class="tag tag-dnf">${esc(result(row))}</span>` : `<b>${esc(result(row))}</b>`,
                // Race.jsx's driver cell, and classifiedName().
                driver: (name, row) =>
                  `${driverCell(name, row)}${row.shared_drive === 1 ? ` ${tag(SHARED)}` : ''}${entryNoteMark(row)}`,
                constructor: (name, row) => (row.constructor_id ? link(`constructors/${row.constructor_id}`, name) : text(carName(row))),
                chassis: (name, row) => (row.chassis_id ? link(`cars/${row.chassis_id}`, name ?? row.chassis_id) : text(name)),
                status: outCell,
                fastest_lap: (value) =>
                  value === 1 ? `<span class="fl" aria-hidden="true">●</span><span class="sr-only">${esc(FASTEST_LAP)}</span>` : '',
              }, { unfolded: UNFOLDED.subject, footer: classificationFooter(entries) })}${gridMoveHow(entries, CLASSIFICATION_HEADING)}</section>`
            : ''
        }
        ${disagree(raceDisagreements, 'this race', true)}
        ${
          // The opening slot (DP-11, VD-84), after the classification as
          // Race.jsx writes it, so the table never shares its width (IX-45).
          slot(
            outlineCard(
              r.outline,
              r.circuit,
              r.f1db_layout_id,
              raceOutlineCaption(r),
              outlineCredit(raceOutline(r)),
            ),
          )
        }
        ${
          // PD-42: what the race was the nth of, after the box and the slot, as Race.jsx places it.
          raceMilestones.length
            ? `<section class="section"><h2 id="milestones">${esc(MILESTONES_HEADING)}</h2><p class="note">${esc(MILESTONES_NOTE)}</p>${milestonesHtml(raceMilestones)}</section>`
            : ''
        }
        ${
          // PD-30: the figure under the classification, as Race.jsx places
          // it - the drawing, its note and its table open beneath it.
          gridFlagShown(flag)
            ? `<section class="section"><h2 id="grid-to-flag">${esc(GRID_FLAG_HEADING)}</h2>${figure(
                GRID_FLAG_HEADING,
                gridFlagNote(flag),
                fromColumns(
                  GRID_FLAG_COLUMNS,
                  flag.map((r) => r.entry), {}, { unfolded: UNFOLDED.figure, footer: gridFlagUndrawn(undrawnOf(entryRows)) },
                ),
                {
                  plot: gridFlagSvg(gridFlagLayout(entryRows, undefined, flagStory.moves), gridFlagLabel(flag, flagStory.moves)),
                  finding: flagStory.finding,
                  kicker: flagStory.kicker,
                },
              )}</section>`
            : ''
        }
        ${
          qualifying.length
            ? `<h2 id="qualifying">${esc(QUALIFYING_HEADING)}</h2>${fromColumns(qualifyingColumns(qualifying), qualifying, {
                driver: driverCell,
                constructor: constructorCell,
              }, { unfolded: UNFOLDED.subject, footer: QUALIFYING_FOOTER })}${distanceHow(qualifying, 'Qualifying', r.qualifying_laps)}${gridMoveHow(qualifying, 'Qualifying')}`
            : ''
        }
        ${
          sprintResults.length
            ? `<h2 id="sprint">${esc(SPRINT_HEADING)}</h2>${fromColumns(SPRINT_COLUMNS, sprintResults, {
                rail,
                driver: driverCell,
                constructor: constructorCell,
                status: outCell,
              }, { unfolded: UNFOLDED.subject, footer: SPRINT_FOOTER })}`
            : ''
        }
        ${
          sprintQualifying.length
            ? `<h2 id="sprint-qualifying">${esc(SPRINT_QUALIFYING_HEADING)}</h2>${fromColumns(sprintQualifyingColumns(sprintQualifying), sprintQualifying, {
                driver: sessionDriverCell,
                constructor: constructorCell,
              }, { unfolded: UNFOLDED.subject, footer: sprintQualifyingFooter(sprintQualifying) })}${distanceHow(
                sprintQualifying,
                'Sprint qualifying',
              )}`
            : ''
        }
        ${
          // PD-56: the stints, the pit order and their tables, or why there
          // are none, on every race run with a classification.
          !scheduled && entries.length ? pitSection(r, entryRows, pits, pitsFrom) : ''
        }
        ${
          // PD-57: the session sheets closed, after the result and the
          // strategy - every table still in this HTML, open or not. Each
          // sheet is written as its own section, as Race.jsx renders it:
          // sectioned() starts a block at every h2 not already inside one,
          // and would otherwise end the disclosure at its first sheet.
          practice.length
            ? `<details class="session-sheets" id="practice"><summary>${esc(PRACTICE_SUMMARY)} <span class="count">${esc(
                practiceSummaryCount(practice),
              )}</span></summary>${practice
                .map(
                  ({ title, rows: sheet }) =>
                    `<section class="section"><h2>${text(title)}</h2>${fromColumns(practiceColumns(sheet), sheet, {
                      driver: sessionDriverCell,
                      constructor: constructorCell,
                    }, { unfolded: UNFOLDED.subject, footer: practiceFooter(sheet) })}${distanceHow(sheet, title)}</section>`,
                )
                .join('')}</details>`
            : ''
        }
        ${scheduled ? '' : timetable}
        ${raceStrips(r, ownPhotographs, carImages)}
        <h2 id="provenance">${esc(LABELS.provenance)}</h2>
        ${fields([
          // What the old opening list said that the strip above does not
          // (VD-49): the circuit, the result, the pole and the fastest lap
          // are queries/race.js's tiles now, as they are the app's, and the
          // rest follow under the heading Race.jsx gives its own record, at
          // the foot where it puts it.
          ['Round', `${r.round} of ${r.year}`],
          // The event this race is an edition of, linked as Race.jsx links it (IA-01).
          ['Grand Prix', r.gp_id ? link(`grands-prix/${r.gp_id}`, r.gp_full ?? r.name_used) : text(r.name_used)],
          ['Dates', raceDatesHtml(r)],
          // The register's layout, as Race.jsx prints it, and the note on
          // whose figures are whose under it (AF-07).
          [LAYOUT_RACED, text(layoutRaced(r))],
          ['Format', r.sprint ? 'Sprint weekend' : 'Standard weekend'],
          // The entrant's name where no constructor row exists, the rule
          // queries/race.js applies everywhere a car is named; the eleven
          // championship Indianapolis 500s are the entries that have one and
          // it is the only name they have (AF-64).
          ...(scheduled
            ? []
            : [
                ['Constructor', team(r.constructor_id, carName(r))],
                ['Entrant', text(r.entrant)],
              ]),
          ['Confidence', r.confidence ? link('data/quality', r.confidence) : text(r.confidence)],
        ])}
        ${raceLayoutNote(r) ? `<p class="source-note">${esc(raceLayoutNote(r))}</p>` : ''}
        ${r.layout_name ? '' : `<p class="source-note">${esc(NO_LAYOUT_RECORDED)}</p>`}`,
    })
  }
}

// ---------------------------------------------------------------- drivers

// Which nationalities the register drew a flag for, for build-status.txt.
const FLAG_STATUS = []

{
  // The register is the app's query, from the module Drivers.jsx reads; each
  // driver page then runs the app's per-driver queries from Driver.jsx's.
  const register = all(DRIVERS)
  // The flag before a nationality, as components/Flag.jsx draws it (AF-194).
  const flag = (code) => {
    const file = flagFile(code)
    return file
      ? `<img class="flag" src="${esc(href(file))}" alt="" width="${FLAG_WIDTH}" height="${FLAG_HEIGHT}" loading="lazy" decoding="async" />`
      : '<span class="flag flag-none" aria-hidden="true"></span>'
  }
  const held = [...new Set(register.map((d) => d.nationality_code).filter(Boolean))]
  const missing = flagsMissing(held)
  FLAG_STATUS.push(
    `nationalities on the register: ${held.length}`,
    `drawn with a flag: ${held.filter((code) => Object.hasOwn(FLAGS, code)).length}`,
    `name alone, declared: ${held.filter((code) => Object.hasOwn(NO_FLAG, code)).join(', ') || 'none'}`,
    `name alone, no flag file yet: ${missing.join(', ') || 'none'}`,
    `drivers with a nationality and no code: ${register.filter((d) => d.nationality && !d.nationality_code).length}`,
  )
  // Joined on full_name, which is what discrepancies.subject holds for a career
  // figure. verify.py refuses a subject shape that resolves to nothing, so a
  // silent empty join cannot survive a build.
  const careerDisagreements = db.prepare(
    `SELECT d.id, d.kind, d.field, d.status, d.status_note, d.assessment,
            COALESCE(s.full_name, d.stored_value)  AS stored_value,
            COALESCE(v.full_name, d.derived_value) AS derived_value
       FROM discrepancies d
       LEFT JOIN drivers s ON s.id = d.stored_value
       LEFT JOIN drivers v ON v.id = d.derived_value
      WHERE d.subject = ? AND ${DRIVER_READINGS}
      ORDER BY d.id`,
  )

  page({
    path: 'drivers',
    title: NAMES.drivers().title,
    description: `All ${registerCount(register).raced} drivers who entered a championship race, and ${registerCount(register).practice} who drove only in practice, with entries, wins, podiums, poles and fastest laps counted from the race records, and titles from the championship tables.`,
    trail: TRAIL.drivers(),
    onward: ONWARD.drivers(),
    body: `
      ${opening({ title: NAMES.drivers().headline, lede: DRIVERS_LEDE })}
      ${fromColumns(DRIVER_COLUMNS, register, {
        full_name: (name, d) =>
          link(`drivers/${d.id}`, name) +
          (d.practice_only === 1 ? ` <span aria-hidden="true">${PRACTICE_ONLY_MARK}</span><span class="sr-only">(never started a Grand Prix)</span>` : ''),
        nationality: (name, d) => (name ? flag(d.nationality_code) + esc(name) : text(name)),
        // The age on the build's day (AF-193), as STATIC_NOW reads the
        // calendar; the app writes the reader's when it takes over.
        born: (born, d) => {
          const age = bornAge(d, BUILT)
          return dateHtml(born) + (age ? ` <span class="muted">${esc(age)}</span>` : '')
        },
      }, { unfolded: UNFOLDED.register, footer: REGISTER_FOOTER })}`,
  })

  const constructorsOf = db.prepare(DRIVER_CONSTRUCTORS)
  const resultsOf = db.prepare(DRIVER_RESULTS)
  const thisSeasonOf = db.prepare(THIS_SEASON)
  const teamMatesOf = db.prepare(TEAM_MATES)
  const winsAtOf = db.prepare(WINS_AT)
  const runnersUpOf = db.prepare(TITLE_RUNNERS_UP)
  const seasonTeamsOf = db.prepare(SEASON_TEAMS)

  for (const { id } of register) {
    const d = one(DRIVER, id)
    // The career as the race records count it, and the seasons as the app's
    // table lays them out - the same SQL and the same shaping as Driver.jsx,
    // so the strip and the table below are the app's, not a reading of the
    // stored columns that disagreed with it on 14 of 38 drivers (PD-02).
    // The description is built from the same row (CD-20) and never from
    // `entries`/`starts`/`wins` on the drivers row: the page itself labels
    // those "(published)", and a description that quoted them read "0 wins,
    // 0 poles" for 81 drivers whose lede had just moved to `provenance`.
    const derived = one(DERIVED, id) ?? {}
    const bySeason = all(BY_SEASON, id)
    const standings = driverStandings(id)
    const seasons = seasonRows(bySeason, standings)
    // A driver of the season being run has it as a section (PD-49), as
    // Driver.jsx does: the same rows, heading, sentence and table, after the
    // career strip rather than before it (PD-59). The app draws the dots
    // above the table; a page with no script has the table itself.
    const thisSeason = thisSeasonOf.all(id)
    const thisSeasonSection = (() => {
      if (!thisSeason.length) return ''
      const standing = standings.find((row) => row.year === thisSeason[0].season) ?? null
      const footer = thisSeasonFooter(thisSeason, standing)
      const line = thisSeasonLine(thisSeason, standings)
      return `<h2>${esc(thisSeasonHeading(thisSeason))}</h2>
        ${line ? `<p class="note">${esc(line)}</p>` : ''}
        ${fromColumns(THIS_SEASON_COLUMNS, roundsRun(thisSeason), {
          name_used: (name, row) => link(`races/${row.season}/${row.round}`, name),
          constructor: (name, row) =>
            row.entry_id && row.constructor_id ? link(`constructors/${row.constructor_id}`, name) : esc(THIS_SEASON_COLUMNS.find((c) => c.key === 'constructor').text(name, row)),
        }, { footer })}`
    })()
    // Driver.jsx's Team-mates table (PD-43): the same query with no second
    // driver, the same columns, the same footer, and no section where the
    // career had no team-mate.
    const teamMates = teamMatesOf.all(id, null)
    // Driver.jsx's circuits won at (VD-104 (b)), after the career and before
    // the tables, and no section for a driver who never won.
    const wins = winsAtOf.all(id)
    const wonAtHere = wonAt(wins)
    const constructors = constructorsOf.all(id).map((c) => c.name)
    // A Friday driver's whole record is the practice sheets (LV-03), as in
    // Driver.jsx: the sentence, the notice and the table are the app's.
    const practiceOnly = d.practice_only === 1
    const practice = practiceOnly ? all(DRIVER_PRACTICE, id) : []
    // The stripe in the header, from the team raced for last, as Driver.jsx
    // picks it (AF-04).
    const results = resultsOf.all(d.id)
    const lastTeam = lastTeamOf(results)
    const teamColour = lastTeam
      ? colourForEntry({
          constructorId: lastTeam.constructor_id,
          country: lastTeam.constructor_country,
          year: lastTeam.year,
          team: lastTeam.constructor,
        })
      : null
    // The portrait beside the heading (PD-18), as Driver.jsx picks it.
    const portrait = all(PORTRAIT, d.id).find(canShow) ?? null
    // The championship chart that leads the page (VD-73): Driver.jsx's
    // figure, from queries/driver.js, in the slot after the tiles. A Friday
    // driver has no championship season to draw, and no tiles to follow.
    // Its finding and notes too (VD-124); the runner-up is asked for only
    // where there is a title for it to have been second in.
    const runnersUp = standings.some((s) => s.position === 1 && s.basis === 'final') ? runnersUpOf.all(id) : []
    const finishes = practiceOnly ? null : finishesFigure(d, standings, teamsBySeason(seasonTeamsOf.all(id)), bySeason, { wins, runnersUp })
    const finishesChart = finishes
      ? leadFigure({
          heading: FINISHES_HEADING,
          note: finishes.note,
          finding: finishes.finding,
          kicker: finishes.kicker,
          annotations: finishes.annotations,
          plot: dotPlotSvg(finishes, LEAD_WIDTH),
          table: fromColumns(FINISHES_COLUMNS, finishes.rows, {}, { unfolded: UNFOLDED.figure }),
        })
      : ''
    const career = practiceOnly ? practiceSentence(practice) : careerSentence(derived, constructors, d.titles)
    // The lede follows the derived sentence where there is room for a whole
    // sentence of it; a note that is one long sentence would otherwise be
    // cut mid-thought with an ellipsis, and the career alone is complete.
    // The career is never the part cut: where name and career together run
    // past the limit, the cut would leave "Will Stevens, United Kingdom." and
    // nothing else, so they stand whole, longer than the limit (CD-11).
    const lead = `${d.full_name}${d.nationality ? `, ${d.nationality}` : ''}. ${career}`
    const withNotes = summarise(`${lead} ${d.notes ?? ''}`)

    // Where this driver stands in the title fight being run (AF-132), as
    // Driver.jsx prints it under the strip.
    const driverFight = practiceOnly ? null : fightLine(TITLE, 'drivers', d.id)

    page({
      path: `drivers/${d.id}`,
      lastmod: LAST_RUN.driver.get(d.id),
      title: NAMES.driver(d.full_name).title,
      description: withNotes.length < lead.length ? lead : withNotes,
      trail: TRAIL.driver(d.id, d.full_name),
      onward: ONWARD.driver({ results, bySeason }),
      sources: driverFight ? mergeSources(all(DRIVER_SOURCES, d.id), fightCitation(fightRows, TITLE, 'drivers', d.id)) : all(DRIVER_SOURCES, d.id),
      jsonld: {
        '@context': 'https://schema.org',
        '@type': 'Person',
        name: d.full_name,
        url: `${ORIGIN}${href(`drivers/${d.id}`)}`,
        ...(d.nationality ? { nationality: d.nationality } : {}),
        ...(d.born ? { birthDate: d.born } : {}),
        ...(d.died ? { deathDate: d.died } : {}),
        jobTitle: 'Formula One driver',
      },
      body: `
        ${opening({ eyebrow: EYEBROWS.driver(d.nationality, d.born), title: NAMES.driver(d.full_name).headline, lede: lede(d, derived, constructors, practice) })}
        ${liveryBand(teamColour, driverBandNote(lastTeam, teamColour))}
        ${portrait ? `<div class="page-photo page-portrait">${photograph(portrait, PORTRAIT_WIDTH, null, portraitAlt(d.full_name), false)}</div>` : ''}
        ${practiceOnly ? noteBox(PRACTICE_ONLY_NOTICE.head, PRACTICE_ONLY_NOTICE.body) : ''}
        ${
          practiceOnly
            ? ''
            : opened(`${tiles(careerStrip(d, derived, thisSeason, standings))}${driverFight ? `<p class="note follows">${esc(driverFight)}</p>` : ''}`, finishesChart)
        }
        ${thisSeasonSection}
        ${wonAtHere.length ? `${heading(WON_AT_HEADING, wonAtCount(wonAtHere))}${wonAtList(d.full_name, wonAtHere)}` : ''}
        ${
          practice.length
            ? `<h2>Practice sessions</h2>${fromColumns(PRACTICE_SESSION_COLUMNS, practice, {
                year: (year) => link(`seasons/${year}`, year),
                name_used: (name, row) => link(`races/${row.year}/${row.round}`, name),
                constructor: (name, row) => (row.constructor_id ? link(`constructors/${row.constructor_id}`, name) : text(name)),
              }, { fold: FOLD_NOUN.practice })}`
            : ''
        }
        ${
          seasons.length
            ? `<h2>Season by season</h2>${fromColumns(SEASON_COLUMNS, seasons, {
                year: (year) => link(`seasons/${year}`, year),
                by_round: (value, row) => byRoundSvg(value, row.rounds, byRoundText(value)),
              }, { fold: FOLD_NOUN.seasons, footer: SEASONS_FOOTER })}`
            : ''
        }
        ${
          teamMates.length
            ? `<h2>Team-mates</h2>${faceOffHtml(faceOffs(d.full_name, teamMates))}${fromColumns(TEAM_MATE_COLUMNS, teamMates, {
                year: (year) => link(`seasons/${year}`, year),
                mate: (name, row) => link(`drivers/${row.mate_id}`, name),
                constructor: (name, row) => link(`constructors/${row.constructor_id}`, name),
              }, { fold: FOLD_NOUN.teamMates, footer: teamMatesFooter(d.full_name) })}
              <p>${link(comparePath(d.id), compareWith(d.full_name))}</p>`
            : ''
        }
        ${
          // Driver.jsx's Every entry (VD-87), where this page had a Wins table
          // of its own: the same rows, newest first, and the same columns,
          // under the team-mates and before any recorded disagreement.
          practiceOnly
            ? ''
            : `${heading('Every entry', `${results.length.toLocaleString('en-GB')} ${results.length === 1 ? 'entry' : 'entries'}`)}${
                fromColumns(DRIVER_ENTRY_COLUMNS, results, {
                  year: (year) => link(`seasons/${year}`, year),
                  name_used: (name, row) => `${link(`races/${row.year}/${row.round}`, name)}${entryNoteMark(row)}`,
                  constructor: (name, row) => (row.constructor_id ? link(`constructors/${row.constructor_id}`, name) : text(carName(row))),
                  chassis: (name, row) => (row.chassis_id ? link(`cars/${row.chassis_id}`, name ?? row.chassis_id) : text(name)),
                }, { fold: FOLD_NOUN.entries, footer: entriesFooter(results) }) || EMPTY_STATE
              }`
        }
        ${disagree(careerDisagreements.all(d.full_name), 'this career')}
        <h2>${esc(LABELS.provenance)}</h2>
        ${
          pointsDiffer(d, derived)
            ? noteBox(pointsNote(d, derived).head, pointsNote(d, derived).body)
            : ''
        }
        ${fields([
          ...record(d).map(([label, value, kind]) => [
            label,
            kind === 'date' ? dateHtml(value) : kind === 'text' ? dated(value) : esc(value),
          ]),
          ['Confidence', d.confidence ? link('data/quality', d.confidence) : text(d.confidence)],
          [AGREED_LABEL, esc(agreedOn('drivers', d.cross_checked))],
          ['Source', d.source ? `<a href="${esc(d.source)}">${esc(d.source)}</a>` : text(d.source)],
        ])}
        ${explain(ENTRIES_NOTE, { className: 'source-note' })}`,
    })
  }
}

// ---------------------------------------------------------------- compare
//
// Two drivers side by side (PD-43). The pair is the query string, which no
// static file can read, so this is the one page every comparison lands on:
// the name, the lede and the way onward, as Compare.jsx draws them before a
// pair is chosen. The comparison itself is drawn once the database is open.

page({
  path: 'compare',
  title: NAMES.compare().title,
  description: COMPARE_DESCRIPTION,
  trail: TRAIL.compare(),
  onward: ONWARD.compare(),
  body: `
    <h1>${esc(NAMES.compare().headline)}</h1>
    <p class="lede">${esc(COMPARE_LEDE)}</p>
    <noscript><p class="measure">${esc(COMPARE_NOSCRIPT)}</p></noscript>`,
})

// ----------------------------------------------------------- constructors

{
  const constructors = all(
    `SELECT * FROM constructors ORDER BY constructors_titles DESC, wins DESC, name`,
  )

  page({
    path: 'constructors',
    title: NAMES.constructors().title,
    description: `All ${constructors.length} constructors that have entered a championship Grand Prix, with entries, wins, poles and titles.`,
    trail: TRAIL.constructors(),
    onward: ONWARD.constructors(),
    body: `
      ${opening({ title: NAMES.constructors().headline, lede: CONSTRUCTORS_LEDE })}
      ${fromColumns(CONSTRUCTOR_COLUMNS, all(CONSTRUCTORS), {
        name: (name, row) => link(`constructors/${row.id}`, name),
        seasons_raced: (value, row) =>
          seasonsRacedSvg(value, row.first_season, row.grid_season, seasonsRacedText(value)),
      }, { unfolded: UNFOLDED.register, footer: CONSTRUCTORS_FOOTER })}`,
  })

  // A constructor's open disagreements, by its name - the driver page's
  // careerDisagreements is scoped to that section, so this is the same
  // statement for this one.
  const teamDisagreements = db.prepare(
    `SELECT d.field, d.status, d.status_note, d.assessment,
            COALESCE(s.full_name, d.stored_value)  AS stored_value,
            COALESCE(v.full_name, d.derived_value) AS derived_value
       FROM discrepancies d
       LEFT JOIN drivers s ON s.id = d.stored_value
       LEFT JOIN drivers v ON v.id = d.derived_value
      WHERE d.subject = ? AND d.status = 'open'
      ORDER BY d.id`,
  )
  for (const c of constructors) {
    // The three tables read web/src/queries/constructor.js, the app's own
    // queries and column lists (PD-02, rung five).
    // The record is counted from the race records, never read from the
    // stored column: constructors.entries is NULL for all 150 rows, so this
    // list printed "Entries -" beside an app whose Stats strip derived
    // 2,496 for the same team. Same query as Constructor.jsx (CD-30).
    const teamDerived = one(TEAM_DERIVED, c.id) ?? {}
    const teamStandings = all(TEAM_STANDINGS, c.id)
    const teamBySeason = all(TEAM_BY_SEASON, c.id)
    const seasons = constructorSeasons(teamBySeason, teamStandings)
    const engineSplit = teamStandings.some((s) => s.engine_id)
    // The band in the header, as Constructor.jsx reads it: the livery of the
    // last season raced from 2010, the national convention otherwise.
    const lastSeason = lastSeasonOf(teamBySeason)
    const livery = lastSeason && lastSeason.year >= LIVERY_ERA ? liveryFor(c.id, lastSeason.year) : null
    const identity = livery
      ? colourForEntry({ constructorId: c.id, country: c.country, year: lastSeason.year, team: c.name })
      : nationalEntry(c.country)
    // Every season from 2010 in its own scheme, in the band's place, as
    // Constructor.jsx draws it (VD-115).
    const ribbon = liveryRibbon(
      c,
      teamBySeason.map((s) => s.year),
    )
    // A row a race, a shared drive once, as Constructor.jsx draws it (VD-117).
    const wins = winsByRace(all(TEAM_WINS, c.id))
    const designs = all(DESIGNS, c.id)
    // The wins chart that leads the page (VD-73): Constructor.jsx's figure,
    // from queries/constructor.js, in the team's colour, after the tiles -
    // in the slot, or at the full width for a team of more seasons than the
    // slot can draw (SLOT_MARKS), and then laid out at the column's width.
    // Its finding, title squares and notes too (VD-125), from the same rows.
    const winsChart = winsFigure(c, teamBySeason, {
      standings: teamStandings,
      champions: all(TEAM_CHAMPIONS, c.id),
      colour: identity,
    })
    const winsSection = winsChart
      ? leadFigure({
          heading: WINS_HEADING,
          slot: winsChart.lead,
          keyBeside: winsChart.keyBeside,
          note: winsChart.note,
          finding: winsChart.finding,
          kickerHtml: `${esc(winsChart.kicker)}${
            winsChart.titleKey
              ? ` · <i class="title-square" aria-hidden="true"></i><span class="sr-only">a square under a season is </span>${esc(winsChart.titleKey)}`
              : ''
          }`,
          annotations: winsChart.annotations,
          plot: columnSvg(winsChart, identity, winsChart.lead ? LEAD_WIDTH : COLUMN_WIDTH),
          table: fromColumns(WINS_FIGURE_COLUMNS, winsChart.rows, {}, { unfolded: UNFOLDED.figure }),
        })
      : ''
    // Each chain of names the team has a step in (PD-69), a timeline under
    // the chain's own heading, as Constructor.jsx draws it from the same rows.
    const lineage = lineageChains(all(LINEAGE, c.id), c)
      .map((steps) => {
        const line = lineageNote(steps)
        return `${heading(steps[0].chain_name)}${line ? `<p class="note">${esc(line)}</p>` : ''}<div class="timeline">${steps
          .map(
            (step) =>
              `<article><h3>${esc(step.entity_name)}<span class="years">${esc(span(step.from_year, step.to_year))}</span>${
                step.constructor_id === c.id ? `<span class="pill">${esc(LINEAGE_HERE)}</span>` : ''
              }</h3>${step.note ? `<p>${esc(step.note)}</p>` : ''}</article>`,
          )
          .join('')}</div>`
      })
      .join('')
    // The description's figures. Wins are the derived count, as the Stats
    // strip gives them (CD-34), and only for a team with a race entry under
    // its own id: rob-walker has none, its wins being credited to Cooper and
    // Lotus, so a count of zero would be a figure nobody established. Joined,
    // so a team with neither figure gets no stray ". ." in its description.
    // A team that never won says so in words rather than as "0 wins" (CD-11),
    // over the championship races it entered. Wins are races won, a shared
    // drive once (VD-117), a count and so never NULL.
    const teamFigures = [
      teamDerived.entries > 0
        ? teamDerived.wins > 0
          ? `${formatted(teamDerived.wins)} ${teamDerived.wins === 1 ? 'win' : 'wins'}`
          : `No win in ${formatted(teamDerived.races)} championship ${teamDerived.races === 1 ? 'race' : 'races'} entered`
        : '',
      c.constructors_titles
        ? `${c.constructors_titles} constructors' ${c.constructors_titles === 1 ? 'title' : 'titles'}`
        : '',
    ]
      .filter(Boolean)
      .join(', ')
    // Where this team stands in the constructors' title fight (AF-132), as
    // Constructor.jsx prints it under the strip.
    const teamFight = fightLine(TITLE, 'constructors', c.id)
    page({
      path: `constructors/${c.id}`,
      lastmod: LAST_RUN.constructor.get(c.id),
      sources: teamFight ? mergeSources(all(CONSTRUCTOR_SOURCES, c.id), fightCitation(fightRows, TITLE, 'constructors', c.id)) : all(CONSTRUCTOR_SOURCES, c.id),
      title: NAMES.constructor(c.name).title,
      description: summarise(
        `${c.full_name ?? c.name}${c.country ? `, ${c.country}` : ''}, Formula One ${yearRun(c.first_entry, c.last_entry, 'present')}. ${
          teamFigures ? `${teamFigures}. ` : ''
        }${c.notes ?? ''}`,
      ),
      trail: TRAIL.constructor(c.id, c.name),
      onward: ONWARD.constructor({ constructor: c, designs, bySeason: teamBySeason }),
      jsonld: {
        '@context': 'https://schema.org',
        '@type': 'SportsOrganization',
        name: c.full_name ?? c.name,
        sport: 'Formula One',
        url: `${ORIGIN}${href(`constructors/${c.id}`)}`,
        ...(c.country ? { location: { '@type': 'Place', name: c.country } } : {}),
      },
      body: `
        ${opening({ eyebrow: EYEBROWS.constructor(c.country, c.base), title: NAMES.constructor(c.name).headline, lede: c.notes })}
        ${ribbon ? liveryRibbonHtml(ribbon) : liveryBand(identity, constructorBandNote(c, identity))}
        ${opened(`${tiles(teamStrip(c, teamDerived))}${teamFight ? `<p class="note follows">${esc(teamFight)}</p>` : ''}`, winsSection)}
        ${lineage}
        ${disagree(teamDisagreements.all(c.name), 'this team')}
        <h2>Season by season</h2>
        ${
          seasons.length
            ? `${fromColumns(TEAM_SEASON_COLUMNS, seasons, {
                year: (year) => link(`seasons/${year}`, year),
                by_round: (value, row) => byRoundSvg(value, row.rounds, byRoundText(value)),
              }, { fold: FOLD_NOUN.seasons, footer: seasonsFooter(engineSplit) })}`
            : EMPTY_STATE
        }
        ${
          wins.length
            ? `<h2>Every win</h2>${fromColumns(WIN_COLUMNS, wins, {
                year: (year) => link(`seasons/${year}`, year),
                name_used: (name, row) => link(`races/${row.year}/${row.round}`, name),
                circuit: (name, row) => (row.circuit_id ? link(`circuits/${row.circuit_id}`, name) : text(name)),
                driver: (name, row) =>
                  row.drivers.length > 1
                    ? row.drivers.map((d) => (d.id ? link(`drivers/${d.id}`, d.name) : text(d.name))).join(esc(TILE_JOIN))
                    : row.driver_id
                      ? link(`drivers/${row.driver_id}`, name)
                      : text(name),
                chassis: (name, row) =>
                  row.designs.length > 1
                    ? row.designs.map((d) => (d.id ? link(`cars/${d.id}`, d.name ?? d.id) : text(d.name))).join(esc(TILE_JOIN))
                    : row.chassis_id
                      ? link(`cars/${row.chassis_id}`, name ?? row.chassis_id)
                      : text(name),
              }, { fold: FOLD_NOUN.wins, footer: winsFooter(wins) })}`
            : ''
        }
        ${
          designs.length
            ? `<h2>Cars built</h2>${fromColumns(DESIGN_COLUMNS, designs, {
                name: (name, row) => link(`cars/${row.id}`, name),
              }, { fold: FOLD_NOUN.designs })}`
            : ''
        }
        ${photographSection(all(CONSTRUCTOR_IMAGES, c.id), { subjects: true })}
        <h2>${esc(LABELS.provenance)}</h2>
        ${c.confidence === 'medium' ? explain(PUBLISHED_NOTE) : ''}
        ${fields([
          // What the old opening list said that the strip above does not
          // (VD-49): the span, the entries and the titles are
          // queries/constructor.js's tiles now, as they are the app's, and
          // the rest follow under the heading Constructor.jsx gives its own
          // record, at the foot where it puts it.
          ['Full name', text(c.full_name)],
          ['Country', text(c.country)],
          ['Base', text(c.base)],
          // Both figures, as the app's "On the record" gives them (CD-34),
          // so the list never prints one the strip contradicts; counted by
          // race (VD-117), the two now agree wherever both are held.
          ...recordFigures(c, teamDerived).map(([label, value]) => [label, esc(value)]),
          ['Confidence', c.confidence ? link('data/quality', c.confidence) : text(c.confidence)],
          [AGREED_LABEL, esc(agreedOn('constructors', c.cross_checked))],
        ])}`,
    })
  }
}

// --------------------------------------------------------------- circuits

{
  const circuits = all(`SELECT * FROM circuits ORDER BY gp_count DESC, name`)
  // The register is the app's (queries/circuits.js). Its Traced column counts
  // the OpenStreetMap centrelines, which are not in f1.db - the browser
  // overlays f1-geometry.db at runtime - so this database answers 0 for every
  // circuit. Whether a trace exists is a fact about this project's own file,
  // not a centreline copied out of it, so the column is answered from the
  // sibling database. Anything that publishes f1.db must publish
  // f1-geometry.db beside it (AGENTS.md), so its absence is a broken build,
  // not eighty dashes nobody would notice.
  const register = all(CIRCUITS)
  const geoPath = join(repo, 'f1-geometry.db')
  if (!existsSync(geoPath)) {
    die(`${geoPath} is missing. The circuits register's Traced column and each circuit's trace are answered from it, and\nanything that publishes f1.db must publish f1-geometry.db beside it.`)
  }
  const geo = new DatabaseSync(geoPath, { readOnly: true })
  const traced = new Set(geo.prepare('SELECT DISTINCT circuit_id FROM circuit_geometry').all().map((r) => r.circuit_id))
  // CR-33: each circuit page states its trace as Circuit.jsx does - the
  // figures, never the centreline - read with the app's own queries from the
  // same file, so the static page and the app say the same about it. The
  // query runs against f1-geometry.db because the overlay is not in f1.db,
  // and the coverage is TRACE_COVERAGE's two counts: the circuits traced
  // there and the circuits in the register.
  const geometryOf = geo.prepare(GEOMETRY)
  const coverage = { traced: traced.size, circuits: circuits.length }
  const layoutCoverage = one(LAYOUT_COVERAGE)
  for (const row of register) row.traced = traced.has(row.id) ? 1 : 0

  // VD-50: one outline per venue, the app's own query, so the static register
  // and the app draw the same layout of the same circuit in the same order.
  const shapes = all(REGISTER_OUTLINES)

  page({
    path: 'circuits',
    title: NAMES.circuits().title,
    description: `All ${circuits.length} circuits that have held a championship Grand Prix, with length, turns, location and the races held there.`,
    trail: TRAIL.circuits(),
    onward: ONWARD.circuits(),
    body: `
      ${opening({ title: NAMES.circuits().headline, lede: CIRCUITS_LEDE })}
      ${heading(SHAPES, `${shapes.length} of ${register.length}`)}
      ${explain(OUTLINE_REGISTER_NOTE)}
      ${
        shapes.length
          ? `<ul class="lapgrid">${shapes
              .map(
                (shape) =>
                  `<li><a class="lapcard shapecard" href="${esc(href(`circuits/${shape.circuit_id}`))}">${outlineSvg(
                    shape.path,
                    null,
                  )}<b>${esc(shape.name)}</b><span>${esc(shape.country ?? '')}</span></a></li>`,
              )
              .join('')}</ul>`
          : `<p class="state is-empty">${esc(NO_SHAPES)}</p>`
      }
      <h2>Every venue</h2>
      ${fromColumns(CIRCUIT_COLUMNS, register, {
        name: (name, row) => link(`circuits/${row.id}`, name),
        traced: (value) => (value ? `<span aria-hidden="true">●</span><span class="sr-only">${esc(TRACED)}</span>` : '—'),
      }, { unfolded: UNFOLDED.register, footer: circuitsFooter(register) })}`,
  })

  for (const c of circuits) {
    // The three tables read web/src/queries/circuit.js, the app's own
    // queries and column lists (PD-02, rung five).
    const racesHere = all(CIRCUIT_RACES, c.id)
    // The derived figures the app's strip shows: the stored last_gp is NULL
    // for every venue still in use, and the stored count is not the races.
    const cv = one(CIRCUIT_ROW, c.id) ?? {}
    const winnersHere = all(WINNERS_HERE, c.id)
    const teamsHere = all(TEAMS_HERE, c.id)
    // Where winners start here (AF-133), components/WinnerStarts.jsx's
    // block from the same functions: the figures, the grid and the strip
    // with their numbers, and the chips by decade, over every layout.
    const startsHere = winnerStarts(all(STARTS, c.id))
    const outlinesHere = all(CIRCUIT_OUTLINES, c.id)
    const layoutsHere = all(CIRCUIT_LAYOUTS, c.id)
    const outlineSplit = leadOutline(outlinesHere)
    // The photograph beside the heading, as Circuit.jsx draws it (VD-62):
    // the same query, through canShow() first, and nothing where there is none.
    const pictured = all(CIRCUIT_PHOTOGRAPH, c.id).find(canShow) ?? null
    // AF-177: F1DB's outline over it, where one was placed on this file.
    const tracesHere = geometryOf.all(c.id)
    const pictureTrace = pictured ? photoOutline(outlinesHere, pictured) : null
    const card = (row) => outlineCard(row.path, c.name, row.f1db_layout_id, outlineCaption(row), outlineCredit(row))
    // VD-83 (SD-41), as Circuit.jsx: what *Every layout raced here* holds -
    // the timeline's rows, or the other drawings, behind one disclosure. The
    // lead is the opening slot's (VD-84), so with neither there is no section.
    const layoutHistory = layoutsHere.length
      ? layoutRows(c.name, layoutTimeline(layoutsHere, outlinesHere))
      : outlineSplit.rest.length
        ? `<details class="layout-cards"><summary>${esc(otherLayouts(outlineSplit.rest.length))}</summary><div class="outline-grid">${outlineSplit.rest
            .map(card)
            .join('')}</div></details>`
        : ''
    // The events held here, in Circuit.jsx's words (IA-01).
    const held = heldAs(all(CIRCUIT_GRANDS_PRIX, c.id))
    const heldLine = held.length
      ? `<p class="measure">${held.map((segment) => (segment.id ? link(`grands-prix/${segment.id}`, segment.name) : esc(segment.text))).join('')}</p>`
      : ''
    // The trace, last, as Circuit.jsx puts it (PD-60): lib/trace.js's fields
    // with the ODbL credit under them, or the line a circuit without one
    // shows. The app's third state - the file did not load - cannot happen
    // here, since a build without f1-geometry.db has stopped above.
    const noTimeline = noTimelineNote({ layouts: layoutsHere.length, races: cv.races, coverage: layoutCoverage })
    const traceSection = tracesHere.length
      ? `${heading(TRACE_HEADING)}${explain(TRACE_RULE)}${tracesHere
          .map(
            (g) =>
              `${fields(
                traceFields(g, c.direction).map(({ label, value, href: url }) => [
                  label,
                  value === null
                    ? `<span class="empty">${EMPTY}</span>`
                    : url
                      ? `<a href="${esc(url)}" target="_blank" rel="noreferrer noopener">${esc(value)}</a>`
                      : esc(value),
                ]),
              )}<p class="faint">${esc(odblCredit(g.licence))}</p>`,
          )
          .join('')}`
      : `<p class="note">${esc(noTrace(coverage.traced, coverage.circuits))}</p>`
    page({
      path: `circuits/${c.id}`,
      lastmod: LAST_RUN.circuit.get(c.id),
      sources: all(CIRCUIT_SOURCES, c.id),
      title: NAMES.circuit(c.name).title,
      description: summarise(
        `${c.official_name ?? c.name}${c.locality ? `, ${c.locality}` : ''}${c.country ? `, ${c.country}` : ''}. ${
          c.length_km ? `${c.length_km} km` : ''
        }${c.turns ? `, ${c.turns} turns` : ''}${c.gp_count ? `, ${c.gp_count} championship Grands Prix` : ''}${
          c.first_gp ? ` from ${c.first_gp}` : ''
        }. ${c.characteristics ?? ''}`,
      ),
      trail: TRAIL.circuit(c.id, c.name),
      onward: ONWARD.circuit({ races: racesHere, winners: winnersHere }),
      jsonld: {
        '@context': 'https://schema.org',
        '@type': 'Place',
        name: c.official_name ?? c.name,
        url: `${ORIGIN}${href(`circuits/${c.id}`)}`,
        ...(c.locality || c.country
          ? {
              address: {
                '@type': 'PostalAddress',
                addressLocality: c.locality ?? undefined,
                addressCountry: c.country ?? undefined,
              },
            }
          : {}),
      },
      body: `
        ${opening({ eyebrow: EYEBROWS.circuit(c.locality, c.country), title: NAMES.circuit(c.name).headline, lede: c.notes })}
        ${pictured ? `<div class="page-photo">${photograph(pictured, PHOTOGRAPH_WIDTH, null, circuitPhotographAlt(c.name, Boolean(pictureTrace)), true, pictureTrace)}</div>` : ''}
        <section class="section">${tiles(circuitStrip(cv))}</section>
        ${
          // The opening slot (VD-84), as Circuit.jsx: the current layout
          // leads every circuit page (VD-74). Straight after the tiles, as the app writes
          // it, so below 1180 it is where the app puts it.
          slot(
            outlineSplit.lead
              ? outlineCard(outlineSplit.lead.path, c.name, outlineSplit.lead.f1db_layout_id, outlineCaption(outlineSplit.lead), outlineCredit(outlineSplit.lead))
              : '',
          )
        }
        ${c.characteristics ? `<section class="section">${prose(c.characteristics)}</section>` : ''}
        ${
          winnersHere.length
            ? `<h2>Most wins here</h2>${fromColumns(WINNER_COLUMNS, winnersHere, {
                driver: (name, row) => link(`drivers/${row.driver_id}`, name),
              }, { fold: FOLD_NOUN.winners })}`
            : ''
        }
        ${
          teamsHere.length
            ? `<h2>Constructors here</h2>${fromColumns(TEAM_COLUMNS, teamsHere, {
                constructor: (name, row) => (row.constructor_id ? link(`constructors/${row.constructor_id}`, name) : text(name)),
              }, { fold: FOLD_NOUN.constructors })}`
            : ''
        }
        ${startsBlock(historyBlock({ races: startsHere, layouts: layoutsHere, seasons: STARTS_BY_SEASON }), STARTS_HEADING)}
        ${
          // AF-05, as Circuit.jsx: directly over the layouts it is about.
          disagree(all(CIRCUIT_DISAGREEMENTS, c.id), WHAT_DISAGREES)
        }
        ${
          // VD-83 (SD-41), as Circuit.jsx: after the winners on all 80.
          layoutHistory
            ? `${heading('Every layout raced here', layoutsCount(layoutsHere, outlinesHere))}${explain(
                circuitOutlinesNote(outlinesHere.length, layoutsHere.length > 0),
              )}${layoutHistory}`
            : ''
        }
        ${heading(CIRCUIT_RACES_HEADING, circuitRacesCount(racesHere))}
        ${heldLine}
        ${
          racesHere.length
            ? `${fromColumns(CIRCUIT_RACE_COLUMNS, racesHere, {
                year: (year) => link(`seasons/${year}`, year),
                name_used: (name, row) => link(`races/${row.year}/${row.round}`, name),
                winner: (name, row) =>
                  row.status !== 'completed'
                    ? tag(NOT_YET_RUN)
                    : row.winner_id && !String(name ?? '').includes(' / ')
                      ? link(`drivers/${row.winner_id}`, name)
                      : text(name),
              }, { fold: FOLD_NOUN.races })}`
            : EMPTY_STATE
        }
        ${noTimeline ? explain(noTimeline, { className: 'note follows', more: around(noTimeline.more, 'data/quality') }) : ''}
        ${traceSection}
        ${circuitGallery(all(CIRCUIT_GALLERY, c.id))}
        <h2>${esc(LABELS.provenance)}</h2>
        ${fields([
          // What the old opening list said that the strip above does not
          // (VD-49): the races, the span and the layout's figures are
          // queries/circuit.js's tiles now, as they are the app's, and the
          // rest follow under the heading Circuit.jsx gives its own record,
          // at the foot where it puts it.
          ['Official name', text(c.official_name)],
          ['Location', text(list([c.locality, c.country]))],
          ['Confidence', c.confidence ? link('data/quality', c.confidence) : text(c.confidence)],
          [AGREED_LABEL, esc(agreedOn('circuits', c.cross_checked))],
        ])}`,
    })
  }
  geo.close()
}

// ------------------------------------------------------------ grands prix
//
// IA-01: the event a race is an edition of, which had a table, a view and no
// page. The register and each event's page read web/src/queries/grandsprix.js
// and grandprix.js, the app's own queries and column lists.

{
  const register = all(GRANDS_PRIX)
  const lastWinner = (name, row) =>
    row.last_winner_id
      ? `${link(`drivers/${row.last_winner_id}`, name)}${row.last_co_winner_id ? ` ${tag(SHARED)}` : ''}`
      : text(name)

  page({
    path: 'grands-prix',
    title: NAMES.grandsPrix().title,
    description: `All ${register.length} Formula One Grands Prix, with how often each has been held, when, at how many circuits, and who won it last.`,
    trail: TRAIL.grandsPrix(),
    onward: ONWARD.grandsPrix(),
    body: `
      <h1>${esc(NAMES.grandsPrix().headline)}</h1>
      <p class="lede">${esc(GRANDS_PRIX_LEDE)}</p>
      ${fromColumns(GRANDS_PRIX_COLUMNS, register, {
        name: (name, row) => link(`grands-prix/${row.id}`, name),
        last_winner: lastWinner,
      }, { unfolded: UNFOLDED.register, footer: GRANDS_PRIX_FOOTER })}`,
  })

  for (const { id } of register) {
    const gp = one(GRAND_PRIX, id)
    const circuitsHere = all(GP_CIRCUITS, id)
    const editions = all(GP_EDITIONS, id)
    const winners = all(GP_WINNERS, id)
    // Where its winners start (AF-139), GrandPrix.jsx's block by the event.
    const startsHere = historyBlock({ races: winnerStarts(all(GRAND_PRIX_STARTS, id)), seasons: STARTS_BY_SEASON, grandPrix: true })
    const venue = (name, row) => (row.circuit_id ? link(`circuits/${row.circuit_id}`, name ?? row.circuit_id) : text(name))
    page({
      path: `grands-prix/${id}`,
      lastmod: LAST_RUN.grandPrix.get(id),
      sources: all(GRAND_PRIX_SOURCES, id),
      title: NAMES.grandPrix(gp.name).title,
      description: summarise(
        `The ${gp.name}: ${gp.held} ${gp.held === 1 ? 'edition' : 'editions'} run${
          gp.first_held ? `, ${span(gp.first_held, gp.last_held)}` : ''
        }, at ${gp.circuits} ${gp.circuits === 1 ? 'circuit' : 'circuits'}. ${gp.notes ?? ''}`,
      ),
      trail: TRAIL.grandPrix(id, gp.name),
      onward: ONWARD.grandPrix({ editions, winners }),
      body: `
        ${opening({ eyebrow: EYEBROWS.grandPrix(gp.country), title: NAMES.grandPrix(gp.name).headline, lede: grandPrixLede(gp, circuitsHere, winners) })}
        ${tiles(grandPrixStrip(gp))}
        <h2>Where it has been held</h2>
        ${fromColumns(GP_CIRCUIT_COLUMNS, circuitsHere, {
          circuit: venue,
          first_year: (_, row) =>
            row.first_year === null && row.scheduled ? tag(NOT_YET_RUN) : esc(span(row.first_year, row.last_year)),
        })}
        ${
          winners.length
            ? `<h2>Most wins</h2>${fromColumns(
                GP_WINNER_COLUMNS,
                winners,
                { driver: (name, row) => link(`drivers/${row.driver_id}`, name) }, { fold: FOLD_NOUN.winners },
              )}`
            : ''
        }
        ${startsBlock(startsHere, GRAND_PRIX_STARTS_HEADING)}
        <h2>Every edition</h2>
        ${fromColumns(GP_EDITION_COLUMNS, editions, {
          year: (year) => link(`seasons/${year}`, year),
          name_used: (name, row) => `${link(`races/${row.year}/${row.round}`, name)}${row.sprint ? ` ${tag(SPRINT)}` : ''}`,
          circuit: venue,
          winner: (name, row) =>
            row.status !== 'completed'
              ? tag(NOT_YET_RUN)
              : row.winner_id
                ? `${link(`drivers/${row.winner_id}`, name)}${row.co_winner_id ? ` ${tag(SHARED)}` : ''}`
                : text(name),
          constructor: (name, row) =>
            row.status === 'completed' && row.constructor_id
              ? link(`constructors/${row.constructor_id}`, name)
              : esc(editionCar(name, row)),
        }, { fold: FOLD_NOUN.editions })}
        <h2>${esc(LABELS.provenance)}</h2>
        ${fields([
          ['Also run as', gp.aliases ? esc(gp.aliases) : null],
          ['Confidence', gp.confidence ? link('data/quality', gp.confidence) : text(gp.confidence)],
        ])}`,
    })
  }
}

// ------------------------------------------------------------------- cars

{
  const cars = all(`
    SELECT c.*, k.name AS constructor_name
      FROM cars c
      LEFT JOIN constructors k ON k.id = c.constructor_id
     ORDER BY c.from_year, c.designation
  `)

  // EVERY chassis, because the app links every one of them. Cars.jsx builds its
  // register from `chassis` and links each row to /cars/<id>, so writing pages
  // from `cars` alone left 1,130 routes that worked in the app and answered 404
  // to anyone who followed a shared link — the static half of the site
  // contradicting the half that replaces it.
  //
  // The set is the UNION rather than a swap. Car.jsx resolves /cars/:id against
  // a chassis id OR, where no chassis owns the id, a car id: six ids name a car
  // whose variants are separate chassis rows (`lotus-72` is the 72B, 72C, 72D
  // and 72E, and no race entry is ever attributed to `lotus-72` itself).
  // Iterating `chassis` alone would have generated 1,130 new pages and deleted
  // those six.
  const chassis = all(`
    SELECT ch.*, k.name AS constructor
      FROM chassis ch
      LEFT JOIN constructors k ON k.id = ch.constructor_id
     ORDER BY ch.first_year, ch.name
  `)

  // One pass, grouped in memory: 20,737 rows against 1,130 queries.
  const raced = new Map()
  for (const e of all(`
    SELECT e.chassis_id, e.driver_id, r.year, r.round, r.name_used,
           d.full_name AS driver, e.grid_text, e.position_text, e.status
      FROM race_entries e
      JOIN races r ON r.id = e.race_id
      LEFT JOIN drivers d ON d.id = e.driver_id
     WHERE e.chassis_id IS NOT NULL
     ORDER BY r.year, r.round
  `)) {
    if (!raced.has(e.chassis_id)) raced.set(e.chassis_id, [])
    raced.get(e.chassis_id).push(e)
  }

  // The car page as Car.jsx's CarBody draws it (VD-87), from the tiles to
  // where it comes from, for a curated car and a chassis alike: the app has
  // one component for both, and the static half had two lists of its own,
  // with no *Why it mattered* heading, no *Specification* - the figures sat
  // in the provenance list - and the disagreement before the paragraphs.
  // The tables read web/src/queries/car.js (PD-02, rung six): the variants
  // of a multi-chassis design, the seasons whose results cannot be
  // attributed, and every entry. A page for one chassis covers that chassis;
  // a page for a car no chassis shares an id with covers them all, which is
  // what VARIANTS resolves either way. `car` is CAR's row - the curated car,
  // or the one behind the chassis - and `at` the address.
  //
  // A field list here dashes a field nobody published, as <Fields> does,
  // rather than dropping it as fields() alone would: these lists are the
  // app's, field for field. A chassis with no specification at all has the
  // one sentence in place of the fields (CD-37), as in the app.
  const dashed = (pairs) =>
    fields(pairs.map(([label, value]) => [label, value === null || value === undefined || value === '' ? `<span class="empty">${EMPTY}</span>` : value]))
  const carBody = ({ id, at, variants, car, entries, photos, family = '' }) => {
    const chassis = variants[0] ?? null
    const several = variants.length > 1
    const ambiguous = all(CAR_SEASONS, id, id).filter((s) => !s.corroborated)
    // Where the strip's derived wins and the article's figure differ, both
    // and why, in Car.jsx's words and where it puts them: after the
    // specification and before the seasons that cannot be attributed, which
    // are the reason (VD-49).
    const wins = winsNote(variants, entries)
    const facts = carFacts(chassis, car)
    const { chassis: specChassis, engine: specEngine } = specificationFields(facts)
    const specFields = (items) => dashed(items.map(({ label, value }) => [label, esc(value)]))
    const why = car
      ? `<h2>${esc(WHY_TITLE)}</h2><div class="split"><div>${WHY_PARAGRAPHS.map(([key, label]) =>
          car[key] ? `<p><strong>${esc(label)}</strong> ${esc(car[key])}</p>` : '',
        ).join('')}</div>${dashed([
          ['Designers', esc(facts.designers)],
          ['Supersedes', car.supersedes_id ? link(`cars/${car.supersedes_id}`, car.supersedes_id) : null],
          ['Design life', esc(span(car.from_year, car.to_year))],
          ['Confidence', confidencePill(car.confidence)],
          [AGREED_LABEL, esc(agreedOn('cars', car.cross_checked))],
        ])}</div>`
      : ''
    const specification = `<h2>${esc(specificationTitle(several, chassis))}</h2>${
      specified([...specChassis, ...specEngine])
        ? `<div class="split">${specFields(specChassis)}${specFields(specEngine)}</div>${explain(SPECIFICATION_NOTE, {
            className: 'source-note',
            more: around(SPECIFICATION_NOTE.more, 'eras'),
          })}`
        : `<p class="source-note">${esc(NO_SPECIFICATION)}</p>`
    }`
    const external = (url) => (url ? `<a href="${esc(url)}">${esc(url)}</a>` : null)
    return `
      <section class="section">${tiles(carStrip(variants, car, entries))}</section>
      ${photos.slot}
      ${family}
      ${why}
      ${
        several
          ? `${heading('Variants', variants.length)}<p class="note">${esc(VARIANTS_NOTE)}</p>${fromColumns(VARIANT_COLUMNS, variants, {
              name: (name, row) => link(`cars/${row.id}`, name),
            }, { footer: VARIANTS_FOOTER })}`
          : ''
      }
      ${specification}
      ${disagree(all(CAR_DISAGREEMENTS, at), 'this car')}
      ${wins ? noteBox(wins.head, wins.body) : ''}
      ${
        ambiguous.length
          ? `${heading('Seasons that cannot be attributed', ambiguous.length)}${fromColumns(CAR_AMBIGUOUS_COLUMNS, ambiguous, {
              year: (year) => link(`seasons/${year}`, year),
            }, { footer: CAR_AMBIGUOUS_FOOTER })}`
          : ''
      }
      ${heading('Every entry', `${entries.length.toLocaleString('en-GB')} ${entries.length === 1 ? 'entry' : 'entries'}`)}${
        entries.length
          ? fromColumns(entryColumns(several), entries, {
              year: (year) => link(`seasons/${year}`, year),
              name_used: (name, row) => link(`races/${row.year}/${row.round}`, name),
              driver: (name, row) => (row.driver_id ? link(`drivers/${row.driver_id}`, name) : text(name)),
              chassis: (name, row) => (row.chassis_id ? link(`cars/${row.chassis_id}`, name) : text(name)),
              position_text: (value, row) =>
                missing(row.finish_position)
                  ? `<span class="tag tag-dnf">${esc(entryResult(value, row))}</span>`
                  : `<b>${esc(entryResult(value, row))}</b>`,
            }, { fold: FOLD_NOUN.entries })
          : `<p class="measure">${esc(NO_ENTRIES)}</p>`
      }
      ${photos.html}
      <h2>${esc(LABELS.provenance)}</h2>
      ${dashed([
        // The builder's name, without the app's colour mark, which a field
        // list here does not draw.
        ['Constructor', chassis?.constructor_id ? link(`constructors/${chassis.constructor_id}`, chassis.constructor ?? chassis.constructor_id) : null],
        ['Predecessor', esc(chassis?.predecessor)],
        ['Successor', esc(chassis?.successor)],
        ['Races (published)', esc(number(chassis?.published_races))],
        ['Wins (published)', esc(number(publishedWins(variants)))],
        ['Poles (published)', esc(number(chassis?.published_poles))],
        ['Confidence', confidencePill(chassis?.confidence)],
        [AGREED_LABEL, esc(agreedOnAcross('chassis', variants))],
        ['Specification source', external(chassis?.spec_source)],
        ['Register source', external(chassis?.source)],
      ])}`
  }

  page({
    path: 'cars',
    title: NAMES.cars().title,
    description: `${cars.length} landmark Formula One chassis specified in full, and the register of all ${chassis.length} chassis that have started a Grand Prix.`,
    trail: TRAIL.cars(),
    onward: ONWARD.cars(),
    body: `
      ${opening({ title: NAMES.cars().headline, lede: CARS_LEDE })}
      <h2>The cars with a page of their own</h2>
      <p class="note">${esc(GALLERY_NOTE)}</p>
      ${fromColumns(GALLERY_COLUMNS, all(GALLERY), { car: (name, row) => link(`cars/${row.id}`, name) }, { unfolded: UNFOLDED.figure })}
      <h2>The chassis register</h2>
      ${explain(CHASSIS_SEASONS_NOTE)}
      ${fromColumns(
        CHASSIS_COLUMNS,
        all(CHASSIS),
        {
          name: (name, row) => `${link(`cars/${row.id}`, name)}${row.landmark ? ` ${tag(LANDMARK)}` : ''}`,
          constructor: (name, row) => (row.constructor_id ? link(`constructors/${row.constructor_id}`, name ?? row.constructor_id) : text(name)),
        }, { unfolded: UNFOLDED.register, footer: CHASSIS_FOOTER },
      )}`,
  })

  // A curated car's page. `at` is the address: the car's own, or - where the
  // car is the whole of one chassis - the chassis's, which is a declared copy
  // of it (IA-06). The app draws the one page at both, so the static half
  // does too, and names the car's as canonical from the copy.
  const curatedPage = (c, at) => {
    const variants = all(VARIANTS, c.id)
    // The app's name for the page, from the same function (IA-06).
    const name = carPageName(variants, c)
    const carEntries = all(CAR_ENTRIES, c.id)
    // After the page's own sections and before where they come from, where
    // Car.jsx and every other page type put it (VD-83).
    const photos = photographs(at)
    // The description's engine and designers, where the car is one chassis,
    // are the ones Car.jsx prints, resolved by the same precedence (IA-28,
    // IA-29): the chassis's where it has one, the curated row's where it does
    // not. Every other curated page - a design of several variants - still
    // describes its curated row.
    const row = one(CAR_ROW, c.id, c.id)
    const facts = wholeOfOneChassis(row) ? carFacts(variants[0], row) : c
    const run = carRecord(variants, carEntries).raced
    // The first sentence is the one the description cannot lose, so where it
    // would not fit whole the designers go, then the engine, rather than
    // summarise() cutting it mid-list (CD-11): Lotus 25's engine and the
    // McLaren MP4/4's designers each ran it past the limit.
    const clauses = [
      `${name}, ${yearRun(c.from_year, c.to_year)}`,
      facts.engine_name ? `, ${facts.engine_name}` : '',
      facts.designers ? `, designed by ${facts.designers}` : '',
    ]
    while (clauses.length > 1 && `${clauses.join('')}.`.length > DESCRIPTION_LIMIT) clauses.pop()
    page({
      path: `cars/${at}`,
      canonical: at === c.id ? null : `cars/${c.id}`,
      lastmod: LAST_RUN.car.get(at),
      sources: all(CAR_SOURCES, at),
      title: NAMES.car(name, ...run).title,
      image: photos.image,
      description: summarise(`${clauses.join('')}. ${c.concept ?? c.story ?? ''}`),
      trail: TRAIL.car(at, name),
      onward: ONWARD.car({ chassis: variants[0] ?? c, car: c, entries: carEntries }),
      body: `
        ${opening({ eyebrow: EYEBROWS.car(variants[0]?.constructor, ...run), title: NAMES.car(name).headline, lede: c.story })}
        ${carBody({ id: c.id, at, variants, car: row, entries: carEntries, photos })}`,
    })
  }

  for (const c of cars) curatedPage(c, c.id)

  // The rest of the register. `cars` ids are skipped because the loop above has
  // already written those pages from the richer curated row.
  const curated = new Set(cars.map((c) => c.id))

  const byId = new Map(cars.map((c) => [c.id, c]))
  for (const ch of chassis) {
    if (curated.has(ch.id)) continue
    // The chassis address of a car that is this chassis and nothing else is
    // the car's page again, as it is in the app (IA-06, IA-28).
    const carRow = one(CAR_ROW, ch.id, ch.id)
    if (ch.car_id && wholeOfOneChassis(carRow)) {
      curatedPage(byId.get(ch.car_id), ch.id)
      continue
    }

    const name = ch.full_name ?? ch.name
    const years = yearRun(ch.first_year, ch.last_year)
    const entries = raced.get(ch.id) ?? []
    const variants = all(VARIANTS, ch.id)
    const carEntries = all(CAR_ENTRIES, ch.id)
    const maker = ch.constructor ?? ch.constructor_id
    const photos = photographs(ch.id)
    // A chassis that is the whole of a curated car is a copy of the car's
    // page, and says so (IA-06); queries/car.js holds the rule for both halves.
    const address = carAddress(ch.id, carRow)
    const run = carRecord(variants, carEntries).raced

    page({
      path: `cars/${ch.id}`,
      canonical: address.slice(1),
      lastmod: LAST_RUN.car.get(ch.id),
      sources: all(CAR_SOURCES, ch.id),
      title: NAMES.car(name, ...run).title,
      image: photos.image,
      description: summarise(
        `${name}, ${maker && !namesItsMaker(name, maker) ? `built by ${maker}, ` : ''}${years}. ` +
          `${entries.length ? `${entries.length} championship ${entries.length === 1 ? 'entry' : 'entries'}` : 'No championship entry recorded'}` +
          `${ch.wins ? `, ${ch.wins} ${ch.wins === 1 ? 'win' : 'wins'}` : ''}` +
          `${ch.engine_name ? `. ${ch.engine_name} engine` : ''}.`,
      ),
      trail: TRAIL.car(ch.id, name),
      onward: ONWARD.car({ chassis: variants[0] ?? ch, car: null, entries: carEntries }),
      body: `
        ${opening({
          eyebrow: EYEBROWS.car(variants[0]?.constructor, ...run),
          title: NAMES.car(name).headline,
          // The design's story, where the chassis is one of a curated family:
          // Car.jsx reads the car behind a chassis as well as the car of its
          // own id (CAR in queries/car.js).
          lede: (ch.car_id && byId.get(ch.car_id)?.story) || null,
        })}
        ${carBody({
          id: ch.id,
          at: ch.id,
          variants,
          car: carRow,
          entries: carEntries,
          photos,
          // After the slot, which follows the tiles as Car.jsx writes it.
          family:
            ch.car_id && curated.has(ch.car_id)
              ? `<section class="section"><p class="measure">One of the ${link(`cars/${ch.car_id}`, 'design family')} that has a specified page of its own.</p></section>`
              : '',
        })}`,
    })
  }
}

// ------------------------------------------------- records, sport, data

{
  // The app's query and the app's column list, from the module Records.jsx
  // reads: the static table had a Category column the app never shows and
  // sorted by a different key (CR-23), and said nothing about the tier the
  // app states once above its table (CR-22). Where every record shares a
  // tier that sentence is the app's, around a link to the ladder.
  //
  // WK-08: the headline records, then every other record once under its
  // family, from the same helpers the app groups them with, and in the app's
  // order: the headline cards, the two leaderboard sections, then the
  // families (VD-68), so the offset handOver() puts back lands on the same
  // section. The app draws each leaderboard as a chart of its first
  // LEADERS_DRAWN rows; this half has no chart and carries those rows as the
  // figure's table, open, which stands about as tall as the chart does - all
  // forty rows would put the families a screen or two lower here than in the
  // app. Each family's heading carries its section's address, which the line
  // under the headline cards links, as the app's does.
  //
  // VD-87: and after the families, the app's last four sections - the
  // champions, the decade's leaders, how often pole becomes a win and the
  // grand slams - where the static page used to stop. The decade is the one
  // the app's chips open on, the latest, since choosing another needs the
  // script; each figure carries its table, open, as the leaderboards' do.
  const records = all(RECORDS)
  const tiers = tiersOf(records)
  const asOf = asOfOf(records)
  const headline = headlineRecords(records)
  const families = recordFamilies(records)
  const extras = cardExtras(records)
  // The cards, as Records.jsx's RecordCards draws them: the figure large with
  // its qualifier, and the holder's bar and the next two with the margin
  // under them (VD-111), from the same two functions.
  const recordCards = (rows) =>
    `<ul class="record-cards">${rows
      .map((row) => {
        const path = holderPath(row)
        const figure = cardFigure(row)
        const compared = cardComparator(row)
        const value = figure ? `<b>${esc(figure.figure)}</b> <span>${esc(figure.qualifier)}</span>` : `<b class="record-card-whole">${esc(row.value)}</b>`
        const bars = compared
          ? `<div class="record-card-bars" role="img" aria-label="${esc(compared.label)}">${compared.bars
              .map(
                (bar) =>
                  `<span${bar.holder ? ' class="is-holder"' : ''}>${esc(bar.label)}</span><span class="record-card-bar${
                    bar.holder ? ' is-holder' : ''
                  }"><i style="--share: ${bar.share}"></i>${esc(bar.figure)}</span>`,
              )
              .join('')}</div>`
          : ''
        const margin = compared?.margin ? `<p class="record-card-margin">${esc(compared.margin)}</p>` : ''
        return `<li class="record-card"><h3 class="record-card-name">${link(recordPath(row), row.record)}</h3><p class="record-card-value">${value}</p><p class="record-card-holder">${
          path ? link(path, row.holder) : esc(row.holder)
        }</p>${bars}${margin}${extras
          .map(
            (c) =>
              `<p class="record-card-extra">${esc(c.label)}: ${c.key === 'confidence' ? confidencePill(row.confidence) : esc(row[c.key])}</p>`,
          )
          .join('')}<details class="record-card-how"><summary>${esc(DERIVATION)}<span class="sr-only">, ${esc(row.record)}</span></summary><p>${dated(row.detail)}</p></details></li>`
      })
      .join('')}</ul>`
  const driverLink = { full_name: (name, row) => link(`drivers/${row.driver_id}`, name) }
  // Each figure named for its heading, as the app's Figure is: an h3 each,
  // FigurePart's, which nameTables() then names each table for rather than
  // for the h2 above it - the two drivers' figures share one, and the
  // constructors' would be named "Constructors", which says nothing of wins
  // (AX-28).
  const leaders = (spec, columns, rows, links, name) => {
    const drawn = leadersDrawn(rows, spec.key)
    const body = fromColumns(columns, drawn, links, { unfolded: UNFOLDED.figure })
    if (body.split('<table>').length !== 2) die(`prerender: the ${spec.title} figure is not one table`)
    return figure(name, `${spec.note} ${leadersDrawnLine(drawn.length)}`, body)
  }
  const part = (title, body) => `<div class="figure-part"><h3>${esc(title)}</h3>${body}</div>`
  const titles = all(TITLES)
  const decades = all(DECADES)
  const decade = latestDecade(decades)
  const grandSlams = all(GRAND_SLAMS)
  // A family over FOLD_OVER folds, as the app's does (WK-11).
  const recordTable = (rows) =>
    fromColumns(
      recordColumns(records),
      rows,
      {
        record: (value, row) => link(recordPath(row), value),
        confidence: (value) => (value ? link('data/quality', value) : text(value)),
        holder: (value, row) => {
          const path = holderPath(row)
          return path ? link(path, value) : text(value)
        },
      },
      { fold: FOLD_NOUN.records },
    )
  page({
    path: 'records',
    title: NAMES.records().title,
    description: `${records.length} Formula One records, each derived from the database's own race records and stating how.`,
    trail: TRAIL.records(),
    onward: ONWARD.records({ driverWins: all(DRIVER_WINS) }),
    body: `
      ${opening({ title: NAMES.records().headline, lede: RECORDS_STANDFIRST })}
      ${onThisPage(recordsSections(families))}
      ${heading(HEADLINE, headline.length, 'headline')}
      ${explain(RECORDS_NOTE, {
        line: `${esc(RECORDS_NOTE.line)}${asOf ? ` ${dated(asOfLine(asOf))}` : ''}`,
        more: `${esc(RECORDS_NOTE.more)}${
          tiers.length === 1
            ? ` ${esc(tierBefore(records.length))}${link('data/quality', tiers[0])}${esc(TIER_AFTER)}`
            : ''
        }`,
      })}
      ${recordCards(headline)}
      ${
        families.length
          ? `<nav class="note" aria-label="Records by family">${esc(familiesLead(records.length - headline.length))} ${families
              .map((f) => `<a href="#${esc(f.anchor)}">${esc(f.family)}</a> <span class="faint">${f.rows.length}</span>`)
              .join(' · ')}</nav>`
          : ''
      }
      ${heading(LEADERBOARDS, null, 'leaderboards')}
      <div class="split">${part(
        DRIVER_WINS_FIGURE.title,
        leaders(DRIVER_WINS_FIGURE, DRIVER_WINS_COLUMNS, all(DRIVER_WINS), driverLink, DRIVER_WINS_FIGURE.title),
      )}${part(
        DRIVER_POLES_FIGURE.title,
        leaders(DRIVER_POLES_FIGURE, DRIVER_POLES_COLUMNS, all(DRIVER_POLES), driverLink, DRIVER_POLES_FIGURE.title),
      )}</div>
      ${heading(CONSTRUCTORS_HEADING, null, 'constructors')}
      ${part(
        CONSTRUCTOR_WINS_FIGURE.title,
        leaders(
          CONSTRUCTOR_WINS_FIGURE,
          CONSTRUCTOR_WINS_COLUMNS,
          all(CONSTRUCTOR_WINS),
          { name: (name, row) => link(`constructors/${row.id}`, name) },
          CONSTRUCTOR_WINS_FIGURE.title,
        ),
      )}
      ${families
        .map(
          (f) =>
            `<h2 id="${esc(f.anchor)}">${esc(f.family)} <span class="count">${f.rows.length}</span></h2>${recordTable(f.rows)}`,
        )
        .join('')}
      ${heading(CHAMPIONS, titles.length, 'champions')}
      ${fromColumns(TITLE_COLUMNS, titles, { full_name: (name, row) => link(`drivers/${row.id}`, name) }, { fold: FOLD_NOUN.champions })}
      ${heading(DECADE_TITLE, decadeCount(decadeOptions(decades)), 'decades')}
      ${part(
        decadeFigureTitle(decade),
        figure(
          decadeFigureTitle(decade),
          decadeNote(decades, decade),
          fromColumns(DECADE_COLUMNS, decadeLeaders(decades, decade), driverLink, { unfolded: UNFOLDED.figure }),
        ),
      )}
      ${heading(POLE_TO_WIN_TITLE, null, 'pole-to-win')}
      ${figure(
        POLE_TO_WIN_TITLE,
        POLE_TO_WIN_NOTE,
        fromColumns(POLE_TO_WIN_COLUMNS, poleToWinRows(all(POLE_TO_WIN)), {}, { unfolded: UNFOLDED.figure }),
      )}
      ${heading(GRAND_SLAMS_TITLE, grandSlams.length, 'grand-slams')}
      ${explain(GRAND_SLAM_NOTE)}
      ${fromColumns(GRAND_SLAM_COLUMNS, grandSlams, {
        year: (year) => link(`seasons/${year}`, year),
        gp_name: (name, row) => link(`races/${row.year}/${row.round}`, name),
      }, { fold: FOLD_NOUN.grandSlams })}`,
  })

  // One page per record, at its key (PD-27): the row, and the citation
  // block every page carries. The key is the address because the id moves
  // (DA-26); a key that is not a slug would write a path that is not one
  // record, so it stops the build here rather than shipping.
  for (const { key } of records) {
    if (!KEY_SHAPE.test(key)) die(`prerender: records.key "${key}" is not a slug, so it cannot be an address`)
    const record = one(RECORD, key)
    const holder = holderPath(record)
    // Record.jsx's lead, strip and runs, from the same queries/records.js
    // functions (VD-112).
    const runsSql = streakRuns(key)
    const lead = recordLead(record, runsSql ? all(runsSql) : undefined, runsSql ? all(streakRaces(key)) : undefined)
    const parts = (line) => line.map((part) => (part.href ? link(part.href, part.text) : esc(part.text))).join('')
    const strips = (lead.runs?.top ?? [])
      .map(
        (run, i) =>
          `<ol class="outline-strip record-races" aria-label="${esc(run.label)}">${run.races
            .map(
              (race) =>
                `<li><a href="${esc(href(`races/${race.year}/${race.round}`))}">${
                  race.outline ? outlineSvg(race.outline, null) : NO_OUTLINE
                }<b>${esc(stripRound(race, lead.runs.spansSeasons[i]))}</b><span>${esc(roundShortName(race.name_used))}</span></a></li>`,
            )
            .join('')}</ol>`,
      )
      .join('')
    const stripNote = lead.runs?.top.some((run) => run.races.some((race) => race.outline))
      ? `<p class="faint outline-strip-note">${esc(recordRacesNote)}</p>`
      : ''
    const longest = lead.runs
      ? `${heading(LONGEST_RUNS)}<ol class="record-runs">${lead.runs.longest
          .map(
            (run) =>
              `<li${run.mark ? ' class="is-holder"' : ''}><span class="record-run-who">${link(run.href, run.holder)} <small>${esc(
                run.years,
              )}</small></span><span class="record-run-bar"><i style="--share: ${run.share}" aria-hidden="true"></i>${esc(run.figure)} <small>${esc(
                run.ends,
              )}</small></span></li>`,
          )
          .join('')}</ol><p class="faint record-runs-note">${esc(lead.runs.rule)} <a href="#${DERIVATION_ID}">${esc(DERIVATION)}</a>.</p>`
      : ''
    // The ranked list behind it (PD-61), as Record.jsx draws it.
    const ranked = all(RECORD_RANKING, key)
    const ranking = recordRanking(record, ranked)
    page({
      path: recordPath(record),
      title: NAMES.record(record.record).title,
      description: summarise(recordDescription(record)),
      trail: TRAIL.record(record.key, record.record),
      onward: ONWARD.record({ record, holder }),
      sources: all(recordSources(record.key), record.key),
      body: `
        <h1>${esc(NAMES.record(record.record).headline)}</h1>
        <div class="record-lead">${
          lead.figure ? `<b class="record-lead-figure">${esc(lead.figure)}</b>` : `<b class="record-lead-whole">${esc(lead.whole)}</b>`
        }<div class="record-lead-words">${lead.lines.map((line) => `<p>${parts(line)}</p>`).join('')}</div></div>
        ${strips}${stripNote}
        ${longest}
        ${heading(ranking.title, null, 'ranking')}
        ${fromColumns(
          ranking.columns,
          ranked,
          {
            holder: (name, row) => {
              const path = holderPath(row)
              return path ? link(path, name) : esc(name)
            },
          },
          { leader: holdsRecord, footer: ranking.note },
        )}
        ${heading(DERIVATION, null, DERIVATION_ID)}
        <p class="note">${esc(DERIVATION_NOTE)}</p>
        ${datedProse(record.detail)}
        <h2>${esc(LABELS.provenance)}</h2>
        ${fields([
          ['As of', dateHtml(record.as_of)],
          ['Confidence', confidencePill(record.confidence)],
          ['Category', esc(record.category)],
          ['Family', esc(record.family)],
          ['Comparable figure', esc(number(record.value_num))],
          ['Unit', esc(record.unit)],
          ['Key', `<code>${esc(record.key)}</code>`],
        ])}`,
    })
  }

  // The eras as Eras.jsx draws them, one timeline under one heading (VD-87),
  // in the markup timeline() gives the safety milestones.
  const eras = all(ERAS)
  const eraTiers = erasTiers(eras)
  // An era's address is its first season (IA-25, queries/eras.js), so two
  // eras starting in one season would be one page written twice.
  const starts = eras.map((e) => e.from_year)
  if (new Set(starts).size !== starts.length) {
    die(`prerender: two eras begin in the same season (${starts.join(', ')}), and an era's address is its first season`)
  }
  const engineCells = {
    era_name: (name, row) =>
      `<b>${esc(name)}</b> <br><span class="faint small">${esc(span(row.from_year, row.to_year))}</span>`,
  }
  page({
    path: 'eras',
    title: NAMES.eras().title,
    description: 'Formula One divided into eras, with the dominant teams and defining features of each.',
    trail: TRAIL.eras(),
    onward: ONWARD.eras(),
    body: `
      ${opening({ title: NAMES.eras().headline, lede: ERAS_LEDE })}
      ${heading(ERAS_TITLE, eras.length)}
      ${erasNote(eraTiers) ? `<p class="note">${esc(erasNote(eraTiers))}</p>` : ''}
      <div class="timeline">${eras
        .map(
          (e) =>
            `<article><h3>${link(eraPath(e), e.era_name)}<span class="years">${esc(span(e.from_year, e.to_year))}</span>${
              eraTiers.length > 1 ? confidencePill(e.confidence) : ''
            }</h3><p class="measure">${esc(e.summary)}</p>${ERA_LINES.map(([key, label]) =>
              e[key] ? `<p class="faint small"><strong>${esc(label)}</strong> ${esc(e[key])}</p>` : '',
            ).join('')}</article>`,
        )
        .join('')}</div>
      <h2>Engine formulae</h2>
      ${fromColumns(ENGINE_COLUMNS, all(ENGINES), engineCells, { unfolded: UNFOLDED.reference })}
      <h2>Scoring systems</h2>
      <p class="note">${esc(POINTS_NOTE)}</p>
      ${fromColumns(POINTS_COLUMNS, all(POINTS), {}, { unfolded: UNFOLDED.reference })}
      <h2>Regulation changes</h2>
      ${fromColumns(REGULATION_COLUMNS, all(REGULATIONS), {}, { unfolded: UNFOLDED.reference })}
      <h2>Regulation limits</h2>
      ${explain(LIMITS_NOTE)}
      ${fromColumns(LIMIT_COLUMNS, all(LIMITS), {}, { unfolded: UNFOLDED.reference })}
      <h2>Technical innovations</h2>
      ${fromColumns(INNOVATION_COLUMNS, all(INNOVATIONS), {}, { unfolded: UNFOLDED.reference })}
      ${timeline(all(SAFETY))}
      <h2>Governance</h2>
      ${fromColumns(GOVERNANCE_COLUMNS, all(GOVERNANCE), {}, { unfolded: UNFOLDED.reference })}
      <h2>Tyre suppliers</h2>
      ${fromColumns(TYRE_COLUMNS, all(TYRES), {}, { unfolded: UNFOLDED.reference })}`,
  })

  // Each era at its own address, as Era.jsx draws it (IA-25): the same
  // queries, sliced to the era the same way, in the same order, and a slice
  // with nothing in it keeping its heading and saying so.
  const allSeasons = all(SEASONS)
  const allEngines = all(ENGINES)
  const allRegulations = all(REGULATIONS)
  const allInnovations = all(INNOVATIONS)
  const allSafety = all(SAFETY)
  const emptyState = `<p class="state is-empty">${esc(ERA_EMPTY)}</p>`
  const orEmpty = (rows, html) => (rows.length ? html : emptyState)
  for (const era of eras) {
    const seasons = rowsInEra(era, allSeasons)
    const engines = rowsTouchingEra(era, allEngines)
    const regulations = rowsInEra(era, allRegulations)
    const innovations = rowsInEra(era, allInnovations)
    const safety = rowsInEra(era, allSafety)
    page({
      path: eraPath(era).slice(1),
      title: NAMES.era(era).title,
      description: eraDescription(era),
      trail: TRAIL.era(era),
      onward: ONWARD.era({ era }),
      body: `
        ${opening({ eyebrow: EYEBROWS.era(era.from_year, era.to_year), title: NAMES.era(era).headline, lede: era.summary })}
        ${stepperNav(eraSteps(eras, era))}
        ${fields([...ERA_FIELDS.map(([key, label]) => [label, era[key] ? esc(era[key]) : null]), ['Confidence', confidencePill(era.confidence)]])}
        ${heading(ERA_SEASONS_TITLE, seasons.length)}
        ${seasonsTable(seasons)}
        ${heading('Engine formulae', engines.length)}
        ${orEmpty(engines, fromColumns(ENGINE_COLUMNS, engines, engineCells, { unfolded: UNFOLDED.reference }))}
        ${heading('Regulation changes', regulations.length)}
        ${orEmpty(regulations, fromColumns(REGULATION_COLUMNS, regulations, {}, { unfolded: UNFOLDED.reference }))}
        ${heading('Technical innovations', innovations.length)}
        ${orEmpty(innovations, fromColumns(INNOVATION_COLUMNS, innovations, {}, { unfolded: UNFOLDED.reference }))}
        ${safety.length ? timeline(safety) : `${heading('Safety', 0)}${emptyState}`}`,
    })
  }

  const glossary = all(GLOSSARY)
  page({
    path: 'reference/glossary',
    title: NAMES.glossary().title,
    description: `${glossary.length} Formula One terms defined — the vocabulary the rest of this database uses.`,
    trail: TRAIL.glossary(),
    onward: ONWARD.glossary(),
    body: `
      ${opening({ title: NAMES.glossary().headline, lede: GLOSSARY_LEDE })}
      <h2>Glossary</h2>
      ${fromColumns(GLOSSARY_COLUMNS, glossary, {}, { unfolded: UNFOLDED.reference })}
      <h2>People</h2>
      ${fromColumns(PERSONNEL_COLUMNS, all(PERSONNEL), {}, { unfolded: UNFOLDED.reference })}`,
  })

  // PD-42: the races run on this date in earlier seasons, at the build's
  // day (STATIC_NOW's), then every race by the day of the year - the half
  // of the page that is the same on every day.
  const days = all(ON_THIS_DAY)
  page({
    path: 'on-this-day',
    title: NAMES.onThisDay().title,
    description: `Every Formula One championship race since ${SPAN_FROM}, by the day of the year it was run, and the races run on this date in earlier seasons.`,
    trail: TRAIL.onThisDay(),
    onward: ONWARD.onThisDay(),
    body: `
      ${opening({ title: NAMES.onThisDay().headline, lede: ON_THIS_DAY_LEDE })}
      <section class="section"><h2>${esc(ON_THIS_DAY_HEADING)}</h2>${todayRacesHtml(days, isoToday(BUILT))}</section>
      <section class="section">${heading(YEAR_HEADING, `${number(days.length)} races`)}
      ${fromColumns(YEAR_COLUMNS, days, {
        gp_name: (name, row) => `${link(`races/${row.year}/${row.round}`, name)}${row.sprint ? ` ${tag(SPRINT)}` : ''}`,
        winner: (name, row) =>
          row.winner_id ? `${link(`drivers/${row.winner_id}`, name)}${row.co_winner_id ? ` ${tag(SHARED)}` : ''}` : text(name),
        constructor: (name, row) => (row.constructor_id ? link(`constructors/${row.constructor_id}`, name) : text(name)),
      }, { unfolded: UNFOLDED.reference })}</section>`,
  })

  const sources = all(SOURCES)
  page({
    path: 'data/sources',
    title: NAMES.sources().title,
    description:
      'Every source this database draws on, what it is trusted for, its licence, and how its claims are cross-checked.',
    trail: TRAIL.sources(),
    onward: ONWARD.sources(),
    body: `
      ${opening({ title: NAMES.sources().headline, lede: SOURCES_LEDE })}
      <h2>What a licence cost, or bought</h2>
      <p class="note">${esc(CONSEQUENCES_NOTE)}</p>
      ${fromColumns(CONSEQUENCE_COLUMNS, CONSEQUENCES, {}, { unfolded: UNFOLDED.reference })}
      <h2>The source registry</h2>
      ${fromColumns(SOURCE_COLUMNS, sources, {
        source: (name, row) => (row.url && row.url !== 'None' ? `<a href="${esc(row.url)}">${esc(name)}</a>` : text(name)),
      }, { unfolded: UNFOLDED.reference, footer: SOURCES_FOOTER })}
      <h2>Photograph licences</h2>
      <p class="note">${esc(LICENCES_NOTE)}</p>
      ${fromColumns(LICENCE_COLUMNS, all(LICENCES), {
        licence: (name, row) => (row.licence_url ? `<a href="${esc(row.licence_url)}">${esc(name)}</a>` : text(name)),
      }, { unfolded: UNFOLDED.reference })}
      <h2>${esc(USING_TITLE)}</h2>
      <p class="measure">${esc(USING_THIS_DATA)}</p>
      <p class="measure">${esc(OUTLINES_NOTE)}</p>
      <p class="measure">${esc(FLAGS_NOTE)}</p>
      <p class="measure faint">${esc(UNAFFILIATED)}</p>`,
  })

  // The database's front door — the one crawlable surface that can carry the
  // claim, since robots.txt keeps crawlers off the files it links. The
  // wording is site.js's, shared with Data.jsx, so the static page and the
  // app cannot claim different things. The JSON-LD is a Dataset: the one
  // search surface built for the reader this page is for.
  {
    // The app's query, from the module Data.jsx reads (VD-49).
    const shape = one(DATA_SHAPE)
    const classes = Object.fromEntries(
      all('SELECT redistributable, COUNT(*) AS n FROM source_registry GROUP BY redistributable').map((r) => [r.redistributable, r.n]),
    )
    const ladder = all('SELECT confidence FROM provenance ORDER BY rank').map((r) => r.confidence)
    const download = (file, label) => ({
      '@type': 'DataDownload',
      name: label,
      contentUrl: `${ORIGIN}${href(file)}`,
    })
    page({
      path: 'data',
      title: NAMES.data().title,
      description: `The whole site is one SQLite file, and you can have it. Formula One ${SPAN}, v${META.version}, built ${META.built}. ${CROSS_CHECKED}`,
      trail: TRAIL.data(),
      onward: ONWARD.data(),
      jsonld: {
        '@context': 'https://schema.org',
        '@type': 'Dataset',
        name: `${SITE} — Formula One, ${SPAN}`,
        description: CROSS_CHECKED,
        url: `${ORIGIN}${href('data')}`,
        version: META.version,
        // The one field in here that names a file rather than a release. A
        // consumer that pinned `version` alone pinned nothing (SD-24).
        identifier: `sha256:${MANIFEST.sha256}`,
        dateModified: META.built,
        temporalCoverage: String(META.coverage_seasons ?? '').replace('-', '/'),
        license: 'https://creativecommons.org/licenses/by-sa/4.0/',
        isAccessibleForFree: true,
        creator: PUBLISHED_BY,
        publisher: PUBLISHED_BY,
        // What it holds about the sport, table by table, in the database's own
        // words for a row of each (DA-21). The tables that ship empty hold nothing, so
        // they are not named here.
        variableMeasured: all(DICTIONARY_TABLES)
          .filter((t) => one(`SELECT 1 AS held FROM "${t.tbl}" LIMIT 1`))
          .map((t) => ({ '@type': 'PropertyValue', name: t.tbl, description: t.grain })),
        distribution: [
          { ...download('f1.db.gz', 'f1.db.gz — the SQLite database, gzipped'), encodingFormat: 'application/gzip' },
          {
            '@type': 'DataDownload',
            name: 'f1.db — the SQLite database, uncompressed, from the repository',
            contentUrl: RAW_DATABASE_URL,
            encodingFormat: 'application/vnd.sqlite3',
          },
          {
            ...download('f1-geometry.db', 'f1-geometry.db — circuit centrelines, © OpenStreetMap contributors, ODbL 1.0'),
            encodingFormat: 'application/vnd.sqlite3',
            license: 'https://opendatacommons.org/licenses/odbl/1-0/',
          },
          { ...download('f1-parquet.zip', 'f1-parquet.zip — every table as Parquet'), encodingFormat: 'application/zip' },
        ],
      },
      body: `
      <h1>${esc(NAMES.data().headline)}</h1>
      <p class="lede">The whole site is one SQLite file, and you can have it. What it is, the files
        it comes as, how far to trust it, and what you may do with it.</p>
      ${tiles(fileStrip(META, shape))}
      <p class="measure">${esc(CROSS_CHECKED)}</p>
      <h2>The files</h2>
      <ul class="cards">
        <li><a href="${esc(href('f1.db.gz'))}"><code>f1.db.gz</code></a> — the database, gzipped. ${esc(GUNZIP_NOTE)} <code>gunzip f1.db.gz</code>, then open it with any SQLite client; <code>circuit_geometry</code> in it is deliberately empty.</li>
        <li><a href="${esc(RAW_DATABASE_URL)}"><code>f1.db</code></a> — the same file uncompressed, too large for this host to serve: the repository’s current copy, which the next deploy is built from.</li>
        <li><a href="${esc(href('f1-geometry.db'))}"><code>f1-geometry.db</code></a> — the circuit centrelines, © OpenStreetMap contributors under ODbL 1.0, in a file of their own.</li>
        <li><a href="${esc(href('f1-parquet.zip'))}"><code>f1-parquet.zip</code></a> — every table as Parquet, one file each; pandas, polars and DuckDB read it directly.</li>
      </ul>
      <p class="measure">${esc(TWO_FILES)} ${esc(SELF_DESCRIBING)}</p>
      <p class="faint">Two JSON exports — <code>f1_database.json.gz</code>, every table, and
        <code>f1_compat.json</code>, the original v1 key layout — are written by the same build
        and travel with each release rather than being served from here.</p>
      ${fields([
        ['f1.db digest', `<code>${esc(MANIFEST.digest)}</code>`],
        ['f1-geometry.db digest', MANIFEST.geometry?.digest ? `<code>${esc(MANIFEST.geometry.digest)}</code>` : null],
      ])}
      <p class="source-note">${DIGEST_NOTE.split('SHA256SUMS')
        .map(esc)
        .join(`<a href="${esc(href('SHA256SUMS'))}"><code>SHA256SUMS</code></a>`)}</p>
      <h2>${esc(API_HEADING)}</h2>
      <p class="measure">${esc(API_NOTE)}</p>
      <ul class="cards">
        ${API_ENDPOINTS.map(([path, what]) => `<li><a href="${esc(href(path))}"><code>/${esc(path)}</code></a> — ${esc(what)}</li>`).join('')}
      </ul>
      <h2>What explains it</h2>
      <ul class="cards">
        ${DOCUMENTS.map(([file, what]) => `<li><a href="${esc(href(file))}"><code>${esc(file)}</code></a> — ${esc(what)}</li>`).join('')}
      </ul>
      <p class="measure">${esc(DOCUMENTS_NOTE)}</p>
      <p class="measure">${esc(REPRODUCIBLE[0])}<a href="${esc(REPOSITORY)}">${esc(REPRODUCIBLE[1])}</a>${codeSpans(
        REPRODUCIBLE[2],
      )
        .map(({ text, code }) => (code ? `<code>${esc(text)}</code>` : esc(text)))
        .join('')}</p>
      <h2>${esc(ID_HEADING)}</h2>
      <p class="note">${esc(ID_INTRO)}</p>
      ${idPolicyHtml(idPolicy(META))}
      <h2>How far to trust it</h2>
      ${tiles(trustStrip(shape))}
      <p class="measure">The ladder, from the top: ${ladder.map(confidencePill).join(' ')}. Only an official source — the FIA or formula1.com — carries a row to the top. Where a
        career total derived from the race records differs from a published one, both are shown.
        ${link('data/quality', 'The full account')}: the ladder defined, every gap, every
        disagreement, and the reconciliation that runs on each build.</p>
      <p class="measure">${esc(COUNTED_TOTALS)}</p>
      <h2>What you may do with it</h2>
      ${fields([
        ['Redistributable', `${(classes.yes ?? 0).toLocaleString()} sources — their rows may be passed on under the licence shown beside them.`],
        ['Facts only', `${(classes['facts-only'] ?? 0).toLocaleString()} sources — the facts are used; nothing is copied.`],
        ['Not redistributable', `${(classes.no ?? 0).toLocaleString()} sources — on the register so the position is on record; no row may cite one.`],
      ])}
      <p class="measure" id="${esc(NOT_HELD_ANCHOR)}">${esc(NOT_HELD)}</p>
      <p class="measure">Race data from F1DB is CC BY 4.0; prose and registers from Wikipedia are CC BY-SA 4.0 and
        carry share-alike; the centrelines are ODbL and the obligation follows
        <code>f1-geometry.db</code> alone. Most of what this project wrote itself — its reading of
        every disagreement, its account of every gap and the prose of eleven of its twelve reference
        tables — is CC BY 4.0 and carries no share-alike;
        <code>meta.project_prose_columns</code> names those columns inside the database.
        ${link('data/sources', 'Every source')}, what it is
        trusted for, and what each licence cost or bought.</p>
      <p class="measure">${esc(FACTS_FILE)} <a href="${esc(FACTS_DECLARATION_URL)}"><code>${esc(FACTS_DECLARATION)}</code></a>
        ${esc(FACTS_DECLARATION_NOTE)}</p>
      <p class="measure">The team livery palette this site draws from 2010 is
        <a href="${esc(LIVERY_LICENCE.href)}">${esc(LIVERY_LICENCE.text)}</a> as well, and carries share-alike:
        most of its entries adapt the colour tables of Wikipedia&rsquo;s
        <a href="${esc(LIVERY_ARTICLE.href)}">${esc(LIVERY_ARTICLE.text)}</a> article. It is in the site&rsquo;s
        code, <code>web/src/lib/liveries.js</code>, not in <code>f1.db</code>, and the code around
        it is MIT.</p>
      <h2>Ask it something</h2>
      <p class="measure">${link('data/sql', 'The SQL console')} runs any read against the whole database in your
        browser &mdash; and a query&rsquo;s address is a link to it.</p>
      <p class="measure">Where a view exists, start from it. <code>standings</code> keeps a row after every round
        and more than one source&rsquo;s reading of each, so the obvious query over it answers with the season
        several times over. <code>v_standings_final</code> folds both away: each season&rsquo;s table as it
        finished, or as it stands, one source&rsquo;s reading of each entrant. What it does not fold is the constructors&rsquo;
        championship&rsquo;s own grain &mdash; Cooper-Climax and Cooper-Maserati are two 1960 entries and not
        one &mdash; so count that side on <code>constructor_id</code> and <code>engine_id</code> together. The
        console&rsquo;s schema panel prints the commented schema of every table and view, which is where each
        column says what it means.</p>
      <h2 id="${esc(IN_THIS_TAB_ANCHOR)}">${esc(IN_THIS_TAB_HEADING)}</h2>
      <p class="measure">${esc(IN_THIS_TAB)}</p>`,
    })
  }

  // Three groups, the same three Quality.jsx renders: the reader's sentence
  // first, the maintainer's note behind a disclosure. A closed gap is kept
  // and shown as closed, never dropped from the page.
  const gaps = all(GAPS)
  const mix = all(CONFIDENCE_MIX)
  const discrepancies = all(DISCREPANCIES)
  // The geometry coverage counts centrelines, which are not in f1.db (see
  // the circuits register above): the view's own SQL is run against the
  // sibling file, attached for the one query, so the figure is the view's and
  // not a second statement of it.
  const geoFile = join(repo, 'f1-geometry.db')
  db.exec(`ATTACH DATABASE '${geoFile.replace(/'/g, "''")}' AS geo`)
  // A view whose text changed shape would leave the join on the empty local
  // table, and the page saying 0 traced, so neither is passed over quietly.
  const coverageView = one("SELECT sql FROM sqlite_master WHERE name = 'v_geometry_coverage'")
  if (!coverageView) die('f1.db has no v_geometry_coverage view for the quality page to read.')
  const GEOMETRY_JOIN = 'LEFT JOIN circuit_geometry g'
  if (!coverageView.sql.includes(GEOMETRY_JOIN)) {
    die(`v_geometry_coverage no longer contains "${GEOMETRY_JOIN}", so the quality page cannot point it at f1-geometry.db.`)
  }
  const coverage = all(coverageView.sql.replace(/^CREATE VIEW \w+ AS\s*/i, '').replace(GEOMETRY_JOIN, 'LEFT JOIN geo.circuit_geometry g'))
  db.exec('DETACH DATABASE geo')
  const images = one(IMAGES) ?? {}
  // The register as Quality.jsx's <Gaps> draws it: the same three groups from
  // the same list, each a Section with its count, and one table per group with
  // the maintainer's note behind the same disclosure (VD-01). It was a run of
  // <section><h3> blocks here and a table there, from two copies of the three
  // headings and their notes.
  const gapGroup = ({ state, title, note: intro }) => {
    const rows = gaps.filter((g) => g.state === state)
    if (!rows.length) return ''
    return `${heading(title, rows.length)}<p class="note">${esc(intro)}</p>${fromColumns(GAP_COLUMNS, rows, {
      reader: (value, row) =>
        `<p class="gap-reader">${dated(value)}</p><details class="gap-note"><summary>${esc(
          MAINTAINER_NOTE,
        )}<span class="sr-only">, ${esc(row.area)}</span></summary>${datedProse(row.description)}${datedProse(row.resolution)}</details>`,
    }, { unfolded: UNFOLDED.reference })}`
  }
  page({
    path: 'data/quality',
    title: NAMES.quality().title,
    description:
      'The confidence model, the open discrepancies and every known gap — what this database does not know, stated rather than hidden.',
    trail: TRAIL.quality(),
    onward: ONWARD.quality(),
    body: `
      ${opening({ title: NAMES.quality().headline, lede: QUALITY_LEDE })}
      ${heading(DISTRIBUTION_TITLE)}
      <p class="note">${esc(qualityHeadline(mix, discrepancies, gaps))}</p>
      ${figure(
        DISTRIBUTION_TITLE,
        DISTRIBUTION_NOTE,
        fromColumns(DISTRIBUTION_COLUMNS, distribution(mix), {}, { unfolded: UNFOLDED.figure }),
      )}
      <h2>The confidence ladder</h2>
      ${fromColumns(PROVENANCE_COLUMNS, all(PROVENANCE), {}, { unfolded: UNFOLDED.reference, footer: LADDER_NOTE })}
      <div class="figure-part"><h3>${esc(AGREEMENT_TITLE)}</h3>
      <p class="note">${esc(AGREEMENT_NOTE)}</p>
      ${fromColumns(AGREEMENT_COLUMNS, all(AGREEMENT), {}, { unfolded: UNFOLDED.reference })}</div>
      ${GAP_GROUPS.map(gapGroup).join('')}
      <h2>Disagreements kept rather than resolved</h2>
      <p class="note">${esc(DISCREPANCIES_NOTE)}</p>
      ${fromColumns(DISCREPANCY_COLUMNS, discrepancies, {}, { unfolded: UNFOLDED.reference })}
      <h2>Career totals against published ones</h2>
      <p class="note">${esc(RECONCILIATION_NOTE)}</p>
      ${fromColumns(RECONCILIATION_COLUMNS, all(RECONCILIATION), {}, { unfolded: UNFOLDED.reference })}
      <h2>Coverage</h2>
      <div class="figure-part"><h3>${esc(CHASSIS_TITLE)}</h3>${figure(
        CHASSIS_TITLE,
        CHASSIS_NOTE,
        fromColumns(CHASSIS_COVERAGE_COLUMNS, all(CHASSIS_COVERAGE), {}, { unfolded: UNFOLDED.figure }),
      )}</div>
      <h2>Circuit geometry</h2>
      ${fromColumns(GEOMETRY_COLUMNS, coverage, {}, { unfolded: UNFOLDED.reference, footer: GEOMETRY_FOOTER })}
      <h2>Photographs</h2>
      ${stats(PHOTOGRAPH_STATS.map(({ key, label }) => ({ label, value: esc(formatted(images[key])) })))}
      <p class="source-note">${esc(PHOTOGRAPHS_UNNAMED_NOTE)}</p>
      <p class="source-note">${esc(photographsCatalogued(formatted(images.catalogued), formatted(images.held)))}</p>
      <h2>Where a result cannot be attributed to a car</h2>
      <p class="note">${esc(UNATTRIBUTED_NOTE)}</p>
      ${fromColumns(UNATTRIBUTED_COLUMNS, all(UNATTRIBUTED), { year: (year) => link(`seasons/${year}`, year) }, { unfolded: UNFOLDED.reference })}
      <h2>Rows nobody has checked</h2>
      ${fromColumns(UNVERIFIED_COLUMNS, all(UNVERIFIED), {}, { unfolded: UNFOLDED.reference, footer: UNVERIFIED_FOOTER })}`,
  })

  page({
    path: 'data/sql',
    title: NAMES.sql().title,
    description:
      // esc() runs over every description, so a named entity here ships as
      // `&amp;rsquo;`; the character itself does not (review finding, #580).
      'Run your own SQL against the whole database in your browser: it runs in this tab, and a query\u2019s address is a link you can share.',
    trail: TRAIL.sql(),
    onward: ONWARD.sql(),
    body: `
      <h1>${esc(NAMES.sql().headline)}</h1>
      <p class="lede">Every page on this site is a query against one SQLite file. Here you write
        your own: SQLite compiled to WebAssembly, running against the database file in your own
        browser. Nothing you type is sent as you write it &mdash; though running a statement keeps
        it in the address, so a link you share or reload carries it.</p>
      <!-- The JavaScript requirement belongs to the reader who has none. As a
           lede it was the whole visible prose of this page whenever the
           database failed to open, which diagnosed the one failure that had
           not happened (CD-40). -->
      <noscript><p class="measure">Running the console needs JavaScript. Downloading the file
        below does not.</p></noscript>
      <p class="measure">The database is a plain SQLite file. If you would rather query it with your own tools,
        download <a href="${esc(href('f1.db.gz'))}"><code>f1.db.gz</code></a>, gunzip it and open it with any
        SQLite client. The circuit centrelines are not in it — <code>circuit_geometry</code>
        there is deliberately empty — and ship beside it as
        <a href="${esc(href('f1-geometry.db'))}"><code>f1-geometry.db</code></a>.
        ${esc(TWO_FILES)} ${esc(SELF_DESCRIBING)}</p>`,
  })
}

// ------------------------------------------------------------------- about

/*
 * Who publishes this, and how to tell it it is wrong.
 *
 * UR-05: four of seven simulated readers stopped at the same place, because
 * no page on the site named a publisher, an editorial rule or a way in. The
 * prose is site.js's, shared with pages/About.jsx, so the page a crawler
 * reads and the page a reader reads make the same promises.
 */
{
  const linked = (after) => {
    if (after === 'repository') {
      return `<p class="measure">${esc(ABOUT_REPOSITORY[0])}<a href="${esc(REPOSITORY)}">${esc(
        ABOUT_REPOSITORY[1],
      )}</a>${esc(ABOUT_REPOSITORY[2])}</p>`
    }
    if (after === 'report') {
      return `<p class="measure">${esc(REPORT_ASK)} <a href="${esc(REPORT_URL)}">${esc(
        REPORT_LINK,
      )}</a>. ${esc(REPORT_PROMISE)}</p>`
    }
    return ''
  }
  page({
    path: 'about',
    title: NAMES.about().title,
    description: `${SITE} is built and kept by ${MAINTAINER}, one person, in the open. ${ABOUT_LEDE}`,
    trail: TRAIL.about(),
    onward: ONWARD.about(),
    jsonld: {
      '@context': 'https://schema.org',
      '@type': 'AboutPage',
      name: titled('About'),
      url: `${ORIGIN}${href('about')}`,
      description: ABOUT_LEDE,
      publisher: PUBLISHED_BY,
      about: { '@type': 'Dataset', name: `${SITE} — Formula One, ${SPAN}`, url: `${ORIGIN}${href('data')}` },
    },
    body: `
      <h1>${esc(NAMES.about().headline)}</h1>
      <p class="lede">${esc(ABOUT_LEDE)}</p>
      ${ABOUT.map(
        ({ title, paragraphs, after }) =>
          `${heading(title)}${paragraphs.map(prose).join('')}${linked(after)}`,
      ).join('')}`,
  })
}

// ----------------------------------------------------------------- changes
//
// SD-20: the harvest refreshed every morning and there was no way to learn
// that it had. The facts an entry needs - the version, the build date, what
// the file now holds - were computed daily and dropped. This is the page that
// says so and the feed that carries it; lib/changes.js holds the record and
// the reasoning behind what counts as an entry.
{
  const figures = one(CHANGES_SHAPE)
  const latest = one(CHANGES_LATEST)
  // SD-37: late at the build's own date, the static half's clock (STATIC_NOW
  // is this day's midnight); the app reads the reader's date instead.
  const late = lateNotice(lateRaces(all(UNRESULTED), BUILT))
  const now = currentBuild({ version: META.version, built: META.built, figures })
  // The feed's entries and the tables' rows are deliberately not the same
  // list. The tables are the refreshes and the release history - each whole,
  // including the one the current build happens to be - and Changes.jsx
  // renders exactly the same arrays, so the static page and the app agree row
  // for row. The feed gives a build one entry, so a refresh or a release that
  // IS the current build is said in the current entry (feedEntries, SD-23).
  // The races of the latest season join the builds here and only here
  // (SD-28): lib/changes.js says why the page does not list them.
  const timeline = feedTimeline(feedEntries(now), all(RACE_RESULTS).map(raceEntry))
  const feedUrl = `${ORIGIN}${href(FEED_FILE)}`
  const changesUrl = `${ORIGIN}${href('changes')}`

  page({
    path: 'changes',
    title: titled(CHANGES_TITLE),
    description: CHANGES_DESCRIPTION,
    trail: TRAIL.changes(CHANGES_TITLE),
    onward: ONWARD.changes({ latest }),
    body: `
      <h1>${esc(CHANGES_TITLE)}</h1>
      <p class="lede">${esc(CHANGES_LEDE)}</p>
      <h2>${esc(CURRENT_HEADING)}</h2>
      ${late ? datedNoteBox(late.head, late.body) : ''}
      ${fields([
        ['Version', `v${esc(META.version)}`],
        ['Built', dateHtml(META.built)],
        [CHECKED_LABEL, dateHtml(LAST_CHECKED)],
        [
          'Races',
          `${figures.races_run.toLocaleString()} run, of ${figures.races.toLocaleString()} on the calendar`,
        ],
        [
          'Most recent',
          latest
            ? `${link(`races/${latest.year}/${latest.round}`, latest.name_used)}, ${dateHtml(latest.date_iso)}`
            : null,
        ],
        ['Race entries', figures.entries.toLocaleString()],
        ['Qualifying rows', figures.qualifying.toLocaleString()],
        ['Drivers', figures.drivers.toLocaleString()],
        ['Constructors', figures.constructors.toLocaleString()],
        [
          'Open disagreements',
          link('data/quality', `${figures.open_discrepancies.toLocaleString()} recorded, not resolved`),
        ],
        ['Known gaps', link('data/quality', `${figures.open_gaps.toLocaleString()} stated`)],
      ])}
      ${note(CHECKED_NOTE)}
      ${note(CURRENT_NOTE)}
      <h2>${esc(FEED_HEADING)}</h2>
      <p class="measure">${esc(FEED_NOTE)} <a href="${esc(href(FEED_FILE))}">${esc(FEED_LINK_TEXT)}</a>.</p>
      ${calendarNote()}
      <h2>${esc(REFRESHES_HEADING)}</h2>
      ${fromColumns(REFRESH_COLUMNS, refreshRows(), {}, { unfolded: UNFOLDED.reference, footer: REFRESHES_NOTE })}
      <h2>${esc(HISTORY_HEADING)}</h2>
      ${fromColumns(RELEASE_COLUMNS, RELEASES, {}, { unfolded: UNFOLDED.reference, footer: HISTORY_NOTE })}`,
  })

  /*
   * The feed.
   *
   * Atom rather than RSS: an entry's `id` is required and is a plain string,
   * which is what lets every build point at the same page without a reader
   * treating the history as one item it has already seen. `updated` must be a
   * full RFC 3339 timestamp, and the dates here are days - the build date is a
   * day by construction, since BUILT is a constant and not a clock [D-01] - so
   * they are widened to midnight UTC rather than given a time nobody measured.
   *
   * Written here, beside the page it summarises, so a change to one is a
   * change to the other in the same place.
   */
  const rfc3339 = (day) => `${day}T00:00:00Z`
  const entry = (e) => `  <entry>
    <title>${esc(e.title)}</title>
    <id>${esc(e.id ?? entryId(e))}</id>
    <updated>${esc(rfc3339(e.published))}</updated>
    <link rel="alternate" type="text/html" href="${esc(e.path ? `${ORIGIN}${href(e.path)}` : changesUrl)}" />
    <summary>${esc(
      e.summary ? e.summary : e.isCurrent
        ? `Database v${e.version}, built ${e.built}: ${e.figures.races_run.toLocaleString()} races run of ${e.figures.races.toLocaleString()} on the calendar, ${e.figures.entries.toLocaleString()} race entries, ${e.figures.qualifying.toLocaleString()} qualifying rows, ${e.figures.open_discrepancies.toLocaleString()} open disagreements and ${e.figures.open_gaps.toLocaleString()} known gaps.${e.moved ? ` ${e.moved}` : ''}`
        : `Released ${e.published}, built ${e.built}.${e.moved ? ` ${e.moved}` : ''}`,
    )}</summary>
  </entry>`

  writeFileSync(
    join(dist, FEED_FILE),
    `<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>${esc(FEED_TITLE)}</title>
  <subtitle>${esc(FEED_SUBTITLE)}</subtitle>
  <id>${esc(`${ORIGIN}${href('')}`)}</id>
  <link rel="self" type="application/atom+xml" href="${esc(feedUrl)}" />
  <link rel="alternate" type="text/html" href="${esc(changesUrl)}" />
  <updated>${esc(rfc3339(timeline[0].published))}</updated>
  <author><name>${esc(MAINTAINER)}</name></author>
  <rights>${esc(feedRights(`${ORIGIN}${href('data/sources')}`))}</rights>
${timeline.map(entry).join('\n')}
</feed>
`,
  )

  // The calendar (SD-28): lib/calendar.js is the format and the reasons.
  writeFileSync(
    join(dist, CALENDAR_FILE),
    seasonCalendar({
      sessions: all(CALENDAR_SESSIONS),
      weekends: all(CALENDAR_WEEKENDS),
      built: BUILT,
      raceUrl: (row) => `${ORIGIN}${href(`races/${row.year}/${row.round}`)}`,
      fileUrl: `${ORIGIN}${href(CALENDAR_FILE)}`,
      sourcesUrl: `${ORIGIN}${href('data/sources')}`,
    }),
  )
}

// ------------------------------------------------------------ measurement

// The tags, their shapes and the whole of the reasoning are in
// scripts/measurement.js. They live there rather than here because a test can
// call a function and can only grep a script: the assertion that used to pin
// the beacon's `"spa": false` was satisfied by this file's own status line,
// and deleting the tag left it passing (review finding, 2026-09-22).
const { tags: MEASUREMENT, status: MEASUREMENT_STATUS } = measurement(process.env, esc)
for (const line of MEASUREMENT_STATUS) {
  // Never fatal, never silent: a malformed token is reported here and in
  // build-status.txt, and the site deploys without the tag [D-10].
  if (line.includes('OFF —')) console.warn(`  ${line}`)
}

// ------------------------------------------------------------------ write

// index.html preloads ./db-manifest.json, which is right for the file Vite
// emits at the root and wrong for every prerendered path below it: on
// /drivers/hamilton/ a relative preload asks for
// /drivers/hamilton/db-manifest.json and warms nothing. Point it at the base
// once, here, rather than hard-coding a root path in index.html and giving up
// on subdirectory deploys.
const source = readFileSync(template, 'utf8').replace(
  'href="./db-manifest.json"',
  `href="${href('db-manifest.json')}"`,
)
if (!source.includes('<div id="prerendered"></div>')) {
  die('dist/index.html has no <div id="prerendered"></div> for this script to fill.\nIs index.html up to date?')
}

/**
 * Put one page's head and body into the built template.
 *
 * The template is whatever Vite emitted, so the script and stylesheet tags —
 * and their content hashes — come along untouched. Only the parts that differ
 * per route are replaced.
 */
const render = ({ path, canonical = path, title, description, jsonld, image = null, html }) => {
  const url = `${ORIGIN}${href(canonical)}`
  // The site card is the default HERE rather than in page(), because 404.html
  // is rendered without going through it — and a page with no og:image is the
  // defect, whichever door it came in by.
  const card = image ?? SITE_CARD
  const head = [
    `<link rel="canonical" href="${esc(url)}" />`,
    // On every page, not only /changes: `rel="alternate"` is how a reader's
    // browser and a feed reader find the subscription from wherever the reader
    // happens to have arrived, which is the whole of the return path SD-20 is
    // about. The title is what a reader shows in its subscribe prompt.
    `<link rel="alternate" type="application/atom+xml" title="${esc(FEED_TITLE)}" href="${esc(`${ORIGIN}${href(FEED_FILE)}`)}" />`,
    `<meta property="og:type" content="website" />`,
    `<meta property="og:site_name" content="${esc(SITE)}" />`,
    `<meta property="og:title" content="${esc(title)}" />`,
    `<meta property="og:description" content="${esc(description)}" />`,
    `<meta property="og:url" content="${esc(url)}" />`,
    // Every page carries one (PD-20). The width and the height are written only
    // for the card, whose size this file decides; a Commons thumbnail's is
    // negotiated server-side and the stored figures are the harvest's, so
    // declaring them here would be asserting a size nobody measured.
    `<meta property="og:image" content="${esc(card.url)}" />`,
    `<meta property="og:image:alt" content="${esc(card.alt)}" />`,
    card.width ? `<meta property="og:image:width" content="${esc(card.width)}" />` : '',
    card.height ? `<meta property="og:image:height" content="${esc(card.height)}" />` : '',
    // Justified now, and only now: `summary` is the card for a page with no
    // image, and that is what every page was until this one.
    `<meta name="twitter:card" content="summary_large_image" />`,
    `<meta name="twitter:title" content="${esc(title)}" />`,
    `<meta name="twitter:description" content="${esc(description)}" />`,
    `<meta name="twitter:image" content="${esc(card.url)}" />`,
    `<meta name="twitter:image:alt" content="${esc(card.alt)}" />`,
    jsonld
      ? `<script type="application/ld+json">${JSON.stringify(jsonld).replace(/</g, '\\u003c')}</script>`
      : '',
    // Last, and on 404.html too: a reader who arrived at an address that does
    // not exist is an arrival, and the page it should have been is the thing
    // PD-0 most wants to know.
    ...MEASUREMENT,
  ]
    .filter(Boolean)
    .join('\n    ')

  return source
    .replace(/<title>[\s\S]*?<\/title>/, `<title>${esc(title)}</title>`)
    .replace(
      /<meta\s+name="description"[\s\S]*?\/>/,
      `<meta name="description" content="${esc(description)}" />`,
    )
    .replace('</head>', `  ${head}\n  </head>`)
    .replace('<div id="prerendered"></div>', `<div id="prerendered">${html}</div>`)
}

// The card first: a page written with an og:image pointing at a file the
// build did not produce is the grey box again, one redirect further on.
writeFileSync(join(dist, CARD.file), shareCard())

// VD-82: refused before anything is written, every one at once.
if (foldFaults.length > 0) {
  const shapes = [...new Set(foldFaults.map((f) => f.replace(/^\S+\s+\d+ rows/, 'N rows')))]
  die(
    `prerender: ${foldFaults.length.toLocaleString('en-GB')} table(s) over the fold threshold with no fold and no UNFOLDED reason (lib/table.js).\n` +
      `${shapes.length} kind(s); the first page of each:\n` +
      shapes.map((shape) => `  ${foldFaults.find((f) => f.replace(/^\S+\s+\d+ rows/, 'N rows') === shape)}`).join('\n'),
  )
}

let written = 0
let bytes = 0
for (const p of pages) {
  const dir = p.path === '' ? dist : join(dist, p.path)
  mkdirSync(dir, { recursive: true })
  const html = render(p)
  writeFileSync(join(dir, 'index.html'), html)
  written += 1
  bytes += Buffer.byteLength(html)
}

/**
 * The addresses that moved, still answering.
 *
 * /reference held two drawers with no reader in common; the database drawer
 * became /data and took the masthead slot. A cold arrival at an old address
 * — a bookmark, a citation, a search result not yet recrawled — gets a page
 * that says where the content went, sends the browser there at once, and
 * tells a crawler the new address is the canonical one. The query string is
 * carried across by script, because a meta refresh cannot: /reference/sql?q=
 * is the console's permalink and the whole point of keeping it is that a
 * cited query still runs.
 *
 * These are not in `pages`, so they are not in the sitemap: a sitemap lists
 * the addresses to index, and these ask not to be. The glossary did not
 * move; the eras did later, to /eras, when they became a section (IA-25).
 */
const MOVED = [
  ['reference', 'data'],
  ['reference/quality', 'data/quality'],
  ['reference/sources', 'data/sources'],
  ['reference/sql', 'data/sql'],
  // IA-25: the eras became a section of their own.
  ['reference/eras', 'eras'],
]

/**
 * And the one address that has not moved and never will.
 *
 * /now is an alias rather than a forwarding note: the one URL a returning
 * reader can type, and a link can point at, without going stale each January.
 * The target is `meta.current_season` - the season data/current.py declares
 * is being run - and NOT MAX(seasons.year), which is 2027 here and has run no
 * race; schema.sql's views anchor on the same row. web/src/App.jsx answers
 * /now the same way in-app, by reading that row itself.
 *
 * It is written with the machinery above and inherits its terms: noindex, the
 * season page named canonical, and no sitemap entry, because /seasons/2026 is
 * the address to index and this one exists to be left immediately.
 */
const CURRENT_SEASON = META.current_season
if (!CURRENT_SEASON) {
  die(
    'meta.current_season is missing from f1.db, so /now has no target.\n' +
      'It comes from CURRENT_SEASON in data/current.py:  cd .. && python3 build.py',
  )
}
const ALIASES = [['now', `seasons/${CURRENT_SEASON}`]]

// The two differ only in what the page says while it is on screen. A stub
// that tells a reader /now has "moved" would be the one false sentence on the
// site, and it is the sentence a reader sees if the redirect ever fails.
const REDIRECTS = [
  ...MOVED.map(([from, to]) => ({ from, to, title: 'Moved', lead: 'This page has moved to' })),
  ...ALIASES.map(([from, to]) => ({
    from,
    to,
    title: 'The season being run',
    lead: 'The season being run is',
  })),
]
// The script every stub runs, carrying the query and the fragment across,
// which a meta refresh drops. A file rather than an inline script because the
// content security policy (scripts/headers.js) allows no inline script: each
// stub's would differ by its target and need a hash of its own. The target
// rides on the tag; a classic script, so currentScript names it, and above the
// meta refresh, so it runs before the refresh is parsed.
writeFileSync(
  join(dist, 'redirect.js'),
  '// Written by scripts/prerender.js for its redirecting stubs.\n' +
    'location.replace(document.currentScript.dataset.to + location.search + location.hash)\n',
)
for (const { from, to, title, lead } of REDIRECTS) {
  const target = href(to)
  const url = `${ORIGIN}${target}`
  const dir = join(dist, from)
  mkdirSync(dir, { recursive: true })
  writeFileSync(
    join(dir, 'index.html'),
    `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>${esc(titled(title))}</title>
    <meta name="robots" content="noindex" />
    <link rel="canonical" href="${esc(url)}" />
    <script src="${esc(href('redirect.js'))}" data-to="${esc(target)}"></script>
    <meta http-equiv="refresh" content="0; url=${esc(target)}" />
  </head>
  <body>
    <p>${esc(lead)} <a href="${esc(target)}">${esc(url)}</a>.</p>
  </body>
</html>
`,
  )
}

// A 404 that is a real 404. wrangler.jsonc serves this file with a 404 status
// for any path that is not one of the above, so a mistyped URL gets an honest
// status and a page that can navigate, rather than a silent rewrite to the
// home page — which is what would hide a missing f1.db as a 200.
writeFileSync(
  join(dist, '404.html'),
  render({
    path: '404',
    title: NAMES.notFound().title,
    description: 'No page at this address.',
    jsonld: null,
    // Through structure() like every other page: it is the one route that does
    // not go through page(), and a 404 outside `.page` would be the only
    // heading on the site set in a third treatment again.
    html: chrome(
      structure(
        `<h1>${esc(NAMES.notFound().headline)}</h1>
       <p class="lede">${esc(NOT_FOUND_LEDE)}</p>`,
        // The way out is NotFound.jsx's <Onward>, from the same list, so the
        // two renderers offer the same routes (IA-26).
        onwardBand(ONWARD.notFound()),
      ),
      '',
    ),
  }),
)

// The sitemap is what makes 2,000-odd pages discoverable without relying on a
// crawler walking every index table. Each URL carries its own `lastmod`: the
// date of the last race the page describes, or the build date where the page
// describes no single entity. See `stamp()` and `LAST_RUN` above.
// The feed is listed too. It is not a page, but it is an address a crawler
// should know about and come back to, and its `lastmod` is the one date on the
// site that moves whenever the data does - which is exactly the signal the rest
// of this sitemap exists to give.
// A page that names another as its canonical is left out: a sitemap lists
// the addresses an index should hold, and that one has said it is not one.
const sitemapUrls = [
  ...pages.filter((p) => p.canonical === p.path).map((p) => ({ loc: `${ORIGIN}${href(p.path)}`, lastmod: p.lastmod })),
  { loc: `${ORIGIN}${href(FEED_FILE)}`, lastmod: BUILT },
]

writeFileSync(
  join(dist, 'sitemap.xml'),
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${sitemapUrls
    .map((u) => `  <url><loc>${esc(u.loc)}</loc><lastmod>${esc(u.lastmod)}</lastmod></url>`)
    .join('\n')}\n</urlset>\n`,
)

// No query strings: a ?parameter here is a register's filter or sort
// (lib/urlstate.js), a pair on /compare, a glossary category or a console
// statement - a state of a page whose clean address is in the sitemap and is
// its canonical. Google crawled 2,710 of them and set each aside as an
// "alternative page with proper canonical tag" (Search Console, 2026-12-22),
// crawling spent while 1,671 sitemap pages waited as "discovered - currently
// not indexed". Every sitemap address is free of one, which smoke.mjs holds.
writeFileSync(
  join(dist, 'robots.txt'),
  `User-agent: *\nAllow: /\n\n# The data files are not pages. Crawling them helps nobody.\nDisallow: ${href('f1.db')}\nDisallow: ${href('f1.db.gz')}\nDisallow: ${href('f1-geometry.db')}\nDisallow: ${href('f1-parquet.zip')}\n\n# A query string is a filter, a sort or a comparison of a page whose own\n# address is in the sitemap below.\nDisallow: /*?\n\nSitemap: ${ORIGIN}${href('sitemap.xml')}\n`,
)

db.close()

// Where the measurement tags can be read without a deploy log.
//
// parquet-bundle.mjs writes public/build-status.txt earlier in the same chain
// and vite copies it here, so this adds to a file it did not create: one file,
// at /build-status.txt, saying what this deploy did. Build logs are off for
// this project, so a beacon that silently did not ship would look exactly like
// a site nobody visits [D-10] - which is the one mistake PD-0 cannot afford to
// make, since it would answer its own question wrongly.
//
// A REPLACED SPAN RATHER THAN AN APPEND. The npm chain empties dist on every
// run, so appending was correct for every path Cloudflare takes - but `npm run
// prerender` on its own, which is how this script is worked on, stacked a
// second `measurement` block on the first and the older one read as current
// (review finding, 2026-09-22). The block is always last and always starts
// with its own name, so rewriting from that name is the whole of it.
//
// The `flags` block goes before it and is rewritten with it (AF-194): a
// nationality new to the register shows its name with no flag, which stops
// nothing, so this is where it can be read.
const statusPath = join(dist, 'build-status.txt')
const before = existsSync(statusPath) ? readFileSync(statusPath, 'utf8') : 'lapledger build\n'
writeFileSync(
  statusPath,
  `${before.replace(/\n*(?:flags|measurement)\n[\s\S]*$/, '\n')}\nflags\n${FLAG_STATUS.join('\n')}\n\nmeasurement\n${MEASUREMENT_STATUS.join('\n')}\n`,
)

console.log(`  prerendered ${written.toLocaleString()} pages (${(bytes / 1024 / 1024).toFixed(1)} MB)`)
console.log(
  `  dist/sitemap.xml, dist/feed.xml, dist/f1.ics, dist/robots.txt, dist/404.html, ${REDIRECTS.length} redirecting pages`,
)
console.log(`  origin ${ORIGIN}${BASE}`)
for (const line of [...FLAG_STATUS, ...MEASUREMENT_STATUS]) console.log(`  ${line}`)
