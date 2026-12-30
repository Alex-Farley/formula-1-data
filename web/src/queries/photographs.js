/**
 * The photographs a surface other than the car page may show.
 *
 * WHY THIS FILE EXISTS
 *     `article_images` holds some 600 photographs keyed to a chassis article, and
 *     until VD-33 two pages showed them: /cars and /cars/:id. The home page
 *     counted all of them. Constructor, season and race pages already join
 *     chassis, so the reach costs nothing but the query — no harvest, no
 *     schema change, no new source. The three queries live in one file
 *     because they answer one question three ways, and because the app and
 *     scripts/prerender.js both run them: a static page showing a different
 *     photograph from the app's is the shape PD-19 was filed to end.
 *
 * ONE PHOTOGRAPH PER CAR, AND THE SCHEMA ALREADY SAYS SO
 *     These surfaces are about a team, a year or an afternoon, not about one
 *     machine, so the strip is a row of DIFFERENT cars rather than six views
 *     of whichever car is best photographed. Nothing here has to choose one:
 *     `article_images.article` is UNIQUE (schema.sql), so the article route
 *     holds exactly one photograph per article and a car cannot appear twice
 *     through the images.
 *
 * AN ARTICLE, NOT A CHASSIS
 *     What CAN appear seven times is the same photograph. `chassis_id` is
 *     NULL on all of these rows, so the key is the article title, and 118
 *     articles cover more than one chassis — the Lotus 72 covers seven. A
 *     query that joined `chassis` and then selected the images would hand
 *     back that photograph once per chassis. So each query below folds the
 *     chassis into their articles FIRST, in a CTE, and joins one row to one
 *     row: that is the whole of the deduplication, and it is why there is no
 *     DISTINCT here to wonder about.
 *
 * WHICH CAR PAGE A CAPTION LINKS (IA-24)
 *     The strip captions each photograph with its article, and `/cars/:id`
 *     is keyed by chassis, so a caption can link a car page only where its
 *     article is one chassis. `subject_id` is that chassis, counted over the
 *     whole register rather than over the chassis this page raced: an
 *     article that covers several is not this page's one car because only
 *     one of them entered that year, and its caption stays text. NULL means
 *     no link, never a guess at which of the chassis the photograph is of.
 *
 * WHAT COMES FIRST
 *     Six of forty is a choice about which six, so each query orders by what
 *     its own page is about: the constructor's cars in the order it built
 *     them, which is the order its "Cars built" table prints; the season's
 *     cars by what they won that year; the race's cars by where they
 *     finished that afternoon. `article` last in every one of them, because a
 *     tie has to break the same way in both renderers.
 *
 * A RACE'S OWN PHOTOGRAPHS (PD-64)
 *     The race's cars are the cars, photographed wherever their articles'
 *     editors found them - a launch, a museum, another race. RACE_PHOTOGRAPHS
 *     is the race itself: the `race` route, filed under the race's own
 *     Commons category. A race page draws both, each under a heading that
 *     says which it is (lib/site.js), and the race's own come first.
 */

/**
 * The one chassis an article covers, or NULL where it covers several: the car
 * page a strip's caption links (IA-24). A scalar subquery per row, so it adds
 * a column without adding a row.
 */
const SUBJECT = `(SELECT CASE WHEN COUNT(*) = 1 THEN MIN(c.id) END FROM chassis c WHERE c.article = i.article) AS subject_id`

/** The cars this constructor built, oldest first, one photograph each. */
export const CONSTRUCTOR_IMAGES = `
  WITH built AS (
    SELECT ch.article AS article, MIN(ch.first_year) AS from_year
      FROM chassis ch
     WHERE ch.constructor_id = ? AND ch.article IS NOT NULL
     GROUP BY ch.article)
  SELECT i.*, built.from_year, ${SUBJECT} FROM article_images i
    JOIN built ON built.article = i.article
   WHERE i.route = 'article'
   ORDER BY built.from_year IS NULL, built.from_year, i.article
`

/**
 * The cars of one season, what they won first.
 *
 * A season fields more cars than a strip can hold, so the order decides what
 * a reader sees, and the car that won the year is the one the year is about.
 * Wins are counted from the entries rather than read off a standings table
 * because the constructors' championship did not exist before 1958 and this
 * has to order 1950 too. Entries, not starts: a car withdrawn on Saturday
 * was still that season's car.
 */
export const SEASON_IMAGES = `
  WITH raced AS (
    SELECT ch.article AS article,
           SUM(CASE WHEN e.finish_position = 1 THEN 1 ELSE 0 END) AS wins,
           COUNT(*) AS entries
      FROM race_entries e
      JOIN races r ON r.id = e.race_id
      JOIN chassis ch ON ch.id = e.chassis_id
     WHERE r.year = ? AND ch.article IS NOT NULL
     GROUP BY ch.article)
  SELECT i.*, raced.wins, raced.entries, ${SUBJECT} FROM article_images i
    JOIN raced ON raced.article = i.article
   WHERE i.route = 'article'
   ORDER BY raced.wins DESC, raced.entries DESC, i.article
`

/**
 * The photographs filed under one Grand Prix's own Commons category, in the
 * order the harvest took them: by file name, which is the order Commons
 * lists a category and the order that broke the tie of which twelve to keep.
 * The UNIQUE pair (race_id, file_name) makes that order total.
 */
export const RACE_PHOTOGRAPHS = `
  SELECT i.* FROM article_images i
    JOIN races r ON r.id = i.race_id
   WHERE i.route = 'race' AND r.year = ? AND r.round = ?
   ORDER BY i.file_name
`

/**
 * The cars entered for one Grand Prix, the best finisher first.
 *
 * A car that did not finish has no position, and 999 sends it behind the
 * ones that did rather than in front of them — which is what COALESCE is
 * doing here and is not a stored figure of any kind.
 */
export const RACE_IMAGES = `
  WITH entered AS (
    SELECT ch.article AS article,
           MIN(COALESCE(e.finish_position, 999)) AS best
      FROM race_entries e
      JOIN races r ON r.id = e.race_id
      JOIN chassis ch ON ch.id = e.chassis_id
     WHERE r.year = ? AND r.round = ? AND ch.article IS NOT NULL
     GROUP BY ch.article)
  SELECT i.*, entered.best, ${SUBJECT} FROM article_images i
    JOIN entered ON entered.article = i.article
   WHERE i.route = 'article'
   ORDER BY entered.best, i.article
`
