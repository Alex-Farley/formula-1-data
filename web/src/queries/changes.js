/**
 * The /changes page: what the database holds as it stands (SD-20).
 *
 * Read by pages/Changes.jsx and by scripts/prerender.js, so the page a reader
 * sees and the entry the feed carries are counted by the same SQL.
 *
 * WHY "RUN" IS DEFINED BY HAVING A CLASSIFICATION
 *     The calendar holds rounds out to 2027, so a count of `races` is not a
 *     count of races that have happened. The alternative test is
 *     `date_iso <= meta.built`, which needs the build date threaded through as
 *     a parameter; this one asks the database what it actually holds — a race
 *     with a classification is a race that has been run and harvested — and so
 *     it answers the question a reader of this page is asking, which is how
 *     much of the season is in the file rather than how much of it is in the
 *     past. The two agree on today's database, and where they could ever
 *     disagree this is the honest one: a race run last Sunday whose results
 *     have not been harvested yet is exactly what the feed exists to report
 *     the arrival of.
 */

export const SHAPE = `
  SELECT
    (SELECT COUNT(*) FROM races)                                    AS races,
    (SELECT COUNT(*) FROM races r
      WHERE EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id)) AS races_run,
    (SELECT COUNT(*) FROM race_entries)                             AS entries,
    (SELECT COUNT(*) FROM qualifying)                               AS qualifying,
    (SELECT COUNT(DISTINCT driver_id) FROM race_entries)            AS drivers,
    (SELECT COUNT(*) FROM constructors)                             AS constructors,
    (SELECT COUNT(*) FROM discrepancies WHERE status = 'open')      AS open_discrepancies,
    (SELECT COUNT(*) FROM v_open_gaps)                              AS open_gaps
`

/**
 * Every round this database holds no result for, oldest first (SD-37).
 *
 * Which of them are late is the reader's date's to decide, so it is
 * lib/refresh.js's lateRaces and not a WHERE clause here. "No result" is no
 * race_entries row, as refresh_health.py asks it, and not `status`:
 * data/current.py can author a round `completed` by hand, and that is not a
 * result.
 */
export const UNRESULTED = `
  SELECT r.year, r.round, r.name_used, r.date_iso, r.date_to, r.on_f1db_calendar
    FROM races r
   WHERE NOT EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id)
   ORDER BY r.date_iso, r.year, r.round
`

/**
 * The result of every race of the latest season with one, newest first: an
 * entry each in the feed (SD-28).
 *
 * A race is here once it has a winner, not once it has any entry. A feed
 * reader shows an id once, so an entry that went out before its result would
 * be the only one its subscriber ever saw.
 *
 * Two names in one cell is a shared drive, as on the season's calendar.
 */
export const RACE_RESULTS = `
  WITH won AS (SELECT DISTINCT race_id FROM race_entries WHERE finish_position = 1)
  SELECT r.year, r.round, r.gp_id, r.name_used, r.date_iso, r.date_to,
         (SELECT group_concat(d.full_name, ' / ') FROM race_entries e
            JOIN drivers d ON d.id = e.driver_id
           WHERE e.race_id = r.id AND e.finish_position = 1) AS winner,
         (SELECT k.name FROM race_entries e JOIN constructors k ON k.id = e.constructor_id
           WHERE e.race_id = r.id AND e.finish_position = 1 LIMIT 1) AS winning_team,
         (SELECT group_concat(d.full_name, ' / ') FROM race_entries e
            JOIN drivers d ON d.id = e.driver_id
           WHERE e.race_id = r.id AND e.pole = 1) AS pole,
         (SELECT group_concat(d.full_name, ' / ') FROM race_entries e
            JOIN drivers d ON d.id = e.driver_id
           WHERE e.race_id = r.id AND e.fastest_lap = 1) AS fastest
    FROM races r
   WHERE r.id IN (SELECT race_id FROM won)
     AND r.year = (SELECT MAX(y.year) FROM races y WHERE y.id IN (SELECT race_id FROM won))
   ORDER BY r.date_iso DESC, r.round DESC
`

/** The most recent race this database holds the classification of. */
export const LATEST = `
  SELECT r.year, r.round, r.name_used, r.date_iso, o.path AS outline
    FROM races r
    LEFT JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
   WHERE EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id)
   ORDER BY r.date_iso DESC, r.round DESC
   LIMIT 1
`
