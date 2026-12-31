# Lap Ledger — v<!-- fig:version -->2.29<!-- /fig -->

**The Formula One record that says how much it can be trusted.** The world
championship, <!-- fig:season_span -->1950–2027<!-- /fig --> — every race,
entry, qualifying session and standings table so far, and the calendar still
to run — as one normalised, queryable SQLite database. It is rebuilt from
its sources on every build and compared with independent ones where they are
held; each race, entry, qualifying and standings row carries a `confidence`
level saying what kind of source it came from, an entry, qualifying or
standings row says which of its columns a second source agreed with, and where
two sources disagree the disagreement is kept on the record rather than settled quietly. The JSON is
a generated export of the same tables.

**What changed in every version**, what each one exposed, and what was
deliberately not done, is in [`docs/BUILD-NOTES.md`](docs/BUILD-NOTES.md).
The queue of work is [GitHub Issues](https://github.com/Alex-Farley/formula-1-data/issues),
ranked on the [Lap Ledger project](https://github.com/users/Alex-Farley/projects/1);
what has landed and what was declined, with the reason, is in
[`docs/LANDED.md`](docs/LANDED.md).

```bash
git clone https://github.com/Alex-Farley/formula-1-data.git && cd formula-1-data
make all          # rebuild, verify, export — no dependencies
./f1              # list the query commands
./f1 car mp4/4
./f1 chassis lotus
```

Built <!-- fig:built -->2026-12-07<!-- /fig -->; `meta.verification_date`
is <!-- fig:verified_on -->2026-12-07<!-- /fig -->. The last race with a
classification is the <!-- fig:last_race -->2026 Abu Dhabi Grand Prix<!-- /fig -->.
The chassis, engine, entrant and results registers are
F1DB <!-- fig:f1db_version -->v2026.23.0<!-- /fig -->.

Every figure in this file that describes the current database is generated
from it — `tools/readme_figures.py` computes each one from `f1.db` (and
`f1-geometry.db` for the centrelines), `make all` writes them in, and
`verify.py` fails when the text and the database disagree. A number you read
here is a number the build checked.

---

## Files

| File | What it is |
|---|---|
| `f1.db` | The SQLite database. <!-- fig:tables -->64<!-- /fig --> tables, <!-- fig:views -->44<!-- /fig --> views, <!-- fig:rows -->190,821<!-- /fig --> rows. This is the artefact. |
| `f1-geometry.db` | The OpenStreetMap circuit centrelines (ODbL), shipped beside `f1.db` and never merged into it. See *Illustration*. |
| `f1` | Command-line query tool. `./f1` with no arguments prints the commands. |
| `f1_database.json` | Full JSON export of every table. **Not committed** — `make export` writes it in about a second, and each release carries a copy. |
| `f1-facts.db` | The facts artefact: `f1.db` less everything that stays share-alike, for release under CC BY 4.0. **Not committed** — `make export` writes it with `tools/facts_export.py` from the set `tools/facts_artefact.py` declares, and the release workflow publishes it beside `f1.db`. |
| `f1_compat.json` | JSON in the *original* v1 key layout, so anything already consuming that file keeps working. |
| `schema.sql` | The schema, commented. Served at `lapledger.org/schema.sql`, so a downloader can read what the tables mean. The same notes are inside `f1.db`, a row for each table and column, as `data_dictionary` — with what one row of each table is — and so in the JSON and Parquet exports too. |
| `checks.txt` | What `verify.py` said of this `f1.db`: every check by name, with whether it held, and what it found where it did not. `make all` writes it, and CI fails when the committed copy is stale. Served at `lapledger.org/checks.txt`. |
| `build.py` | Rebuilds `f1.db` and `f1-geometry.db` from the data modules. Idempotent, and byte-for-byte reproducible. <!-- fig:stages -->60<!-- /fig --> named stages; `STAGES` is the schedule. |
| `verify.py` | Integrity, cross-tabulation and sanity checks on the DATA. Exit code 1 on failure. |
| `tests/` | Unit tests for the CODE — name matching, lap-closure arithmetic — plus `test_conventions.py`, the reviewer checklists' mechanical items as tests, and `test_verify_refuses.py`, the licence gate shown refusing each thing it exists to refuse. `make test`, stdlib only. |
| `ruff.toml`, `web/biome.jsonc` | The linters CI runs on the Python and the front end, and every rule left out with its reason. `make lint`. Neither is a dependency of the build. |
| `audit.py` | Structural health check: fill rates, coverage, keys, redundancy, readiness. |
| `export_json.py` | Regenerates the JSON exports from the database. Refuses the local copies `tools/publishable.py` does. |
| `data/*.py` | The source data, as readable Python literals. **Edit here, then rebuild.** |
| `harvest/races.txt` | The raw race-winner harvest, one race per line. Human-readable and diffable. |
| `harvest/poles.txt` | The raw pole / fastest-lap harvest, same format. |
| `harvest/venues.txt` | The raw race-venue harvest, same format. |
| `harvest/append.py` | Appends rows to a harvest file, checking shape and flagging duplicates. |
| `harvest/chassis.txt` | Every chassis that has raced. **Generated** by `tools/f1db_fetch.py` — do not edit. |
| `harvest/engines.txt` | Every engine, with capacity, configuration and aspiration. **Generated.** |
| `harvest/entrants.txt` | Season → entrant → constructor → chassis/engine/tyre. **Generated.** |
| `harvest/f1db_constructors.txt` | Constructor names, for the specification cross-check. **Generated.** |
| `harvest/f1db_entrants.txt`, `f1db_tyre_manufacturers.txt` | Entrant and tyre manufacturer names, for `season_entrants.entrant_name` and `tyre_names`. **Generated.** |
| `harvest/f1db_driver_relations.txt` | Which drivers are related, as each one's F1DB entry states it, for `driver_relations`. **Generated.** |
| `harvest/race_results.txt`, `qualifying.txt`, `practice.txt`, `sprint_qualifying.txt`, `standings.txt`, `sprint_results.txt`, `f1db_pit_stops.txt` | The full classification, qualifying, practice, sprint qualifying, standings after every round, sprint classifications and pit stops. **Generated** by `tools/f1db_fetch.py`. |
| `harvest/circuit_outlines.txt`, `race_layouts.txt` | The SVG outline of every F1DB circuit layout (drawn by Jules Roy, CC BY 4.0) and the layout each race ran. **Generated** by `tools/f1db_fetch.py`. |
| `harvest/car_specs.txt` | Chassis specifications off the per-car articles. **Generated** by `tools/wikispec_fetch.py`. |
| `harvest/car_specs.log` | Every chassis that was refused, and the reason. **Generated.** |
| `harvest/chassis_rounds.txt`, `.log` | The results table on each of those car articles: which driver raced the car in which round, with the result. The build takes a row as a race entry's chassis only where its result is the classified one and it narrows F1DB's entry list to one chassis. Every article not read, and every column refused, and why. **Generated** by `tools/wikichassis_fetch.py`. |
| `harvest/article_images.txt`, `.log` | The photograph of each car article and its licence; every article refused, and why. **Generated** by `tools/wikimedia_images.py`. |
| `harvest/image_looks.txt` | What an AI model saw in each car article's photograph whose file name does not name the car: a car, no car, or it could not tell, with the model's id and the day. **Kept by hand.** `build.py` drops a photograph with no car in it. |
| `harvest/category_images.txt`, `.log` | For a chassis with no article, a photograph from the Commons category named for it; every such chassis refused, and why. **Generated** by `tools/wikimedia_images.py --route category`. |
| `harvest/circuit_geometry.txt`, `.log` | The OSM centrelines and every relation refused. **Generated** by `tools/osm_geometry.py`. |
| `harvest/circuit_articles.txt`, `.log` | The Wikipedia article that describes each circuit, off the List of Formula One circuits and matched on country, seasons and races held, never on the name; every row and circuit not matched, and why. **Generated** by `tools/circuit_articles.py`. Loaded into `circuits.article` and `circuits.article_section`; `verify.py` checks it against the register. |
| `harvest/circuit_images.txt`, `.log` | The aerial photograph of each circuit whose article carries one, and its licence; every mapped circuit refused, and why. **Generated** by `tools/wikimedia_images.py --route circuit`. |
| `harvest/circuit_gallery.txt`, `.log` | Up to eight more photographs of each circuit from its Commons category, their licences and what Commons says each shows; every circuit and file refused, and why. **Generated** by `tools/wikimedia_images.py --route circuit_gallery`. |
| `harvest/race_images.txt`, `.log` | Up to twelve photographs of each completed race from the Commons category named for it, and their licences; every race and file refused, and why. **Generated** by `tools/wikimedia_images.py --route race`. |
| `harvest/driver_images.txt`, `.log` | The portrait of each driver with a race entry in 2026, the article and Wikidata item it was reached by, and its licence; every file refused, and why. **Generated** by `tools/wikimedia_images.py --route driver`. |
| `harvest/race_weather_reported.txt`, `race_weather_modelled.txt`, and their `.log`s | Each race's weather twice over: the `Weather` line of its Wikipedia article's infobox, and ERA5's reanalysis of its day at the circuit through Open-Meteo, labelled modelled; every race with neither, and why. **Generated** by `tools/race_weather.py`. |
| `tools/f1db_fetch.py` | Pulls the registers, the classification, qualifying, practice, standings and pit stops from F1DB (CC BY 4.0) into the generated harvest files. Needs network; not part of the build. |
| `tools/wikispec_fetch.py` | Harvests chassis specifications from the `{{Racing car}}` infobox on each car's article, refusing any page that disagrees with the register. Needs network; not part of the build. |
| `tools/wikichassis_fetch.py` | Harvests the results table on each car article `tools/wikispec_fetch.py` matched, reading each column's round from the race its header links to. Needs network; not part of the build. |
| `tools/circuit_articles.py` | Maps each circuit to its Wikipedia article from one revision of the List of Formula One circuits, refusing any row whose country, seasons or race count is not one circuit's own. Needs network; not part of the build. |
| `tools/ergast_load.py` | Loads the Jolpica-F1 classification onto a local copy and records where it disagrees with what is stored. A row it changes cites Jolpica-F1, not F1DB (`tools/loader_citation.py`). Needs network; not part of the build. |
| `tools/fastf1_load.py` | Loads per-lap timing, stints, pit stops, race control and radio onto a **local** copy from the F1 live timing API. Needs network; never committed — see *Timing*. |
| `tools/parquet_export.py` | Writes every table as Parquet for the release bundle, with a `README.txt` stating its terms. Refuses the local copies `tools/publishable.py` does. |
| `tools/publishable.py` | The refusal the JSON, Parquet and facts exports share: a database carrying FOM timing, ODbL geometry, a row a local loader wrote or a Jolpica position in `discrepancies`. |
| `tools/geometry_overlay.py` | Merges `f1-geometry.db` into a local `f1.db` (`--apply`) or takes it out again (`--remove`). |
| `tools/readme_figures.py` | Computes every figure this file states and rewrites it (`--write`) or checks it (`--check`). |
| `docs/README.md` | What each file in `docs/` is for, and whether it is current. |
| `docs/BUILD-NOTES.md` | What changed in each version, what it exposed, what was deliberately not done. |
| `docs/LANDED.md` | What has landed and what was declined, with the reason. The open queue is GitHub Issues. |
| `docs/LOCAL-SETUP.md` | Getting `/backlog-loop` running on your own machine, from nothing. |
| `docs/MEASUREMENT.md` | How arrivals and search impressions are counted, what that cost the site's promise, and the two numbers to read. |
| `CONTRIBUTING.md` | How to add data without breaking the checks. Read before editing. |
| `ATTRIBUTION.md` | Where the data came from, and the licensing that follows from it. Served at `lapledger.org/ATTRIBUTION.md`, beside the data it covers. |
| `LICENSE-DATA`, `LICENSE` | The terms the data is offered under (CC BY-SA 4.0; CC BY 4.0 for the columns this project wrote itself and has granted, and for `f1-facts.db` whole) and the terms the code is. `LICENSE-DATA` is served at `lapledger.org/LICENSE-DATA`. |
| `CITATION.cff` | The citation for the database, in Citation File Format. GitHub renders a *Cite this repository* button from it; its `version` is checked against `build.py` by `tests/test_conventions.py`, which also refuses the licence and the release date the file deliberately does not state. Both refusals are argued in it. |
| `.zenodo.json` | What a Zenodo deposit of a release says about it — title, creator, description, keywords, and the licences of each part — once the maintainer switches Zenodo's GitHub integration on. Its title, creator, description and keywords are checked against `CITATION.cff` by `tests/test_conventions.py`. |
| `Makefile` | `make all` = build, regenerate the README figures, verify, export. |
| `requirements.txt` | Empty for the database itself; `fastf1` only for the loader. |

Workflow for any change: edit `data/*.py` → `python3 build.py` → `python3 verify.py`
→ `python3 export_json.py --compat`. Or `make all`.

**No dependencies.** Everything except `tools/fastf1_load.py` is Python 3.9+
standard library.

**What the site publishes.** lapledger.org serves `f1.db.gz` (the raw
`f1.db` is over the host's 25 MiB per-file limit, and is linked from this
repository instead, `docs/DECISIONS.md` D-47), `f1-geometry.db`,
`f1-parquet.zip` and the same data as static JSON under `/api/v1/`, one file
per driver, constructor, circuit, season and race weekend (D-48), and beside
them `schema.sql`, `ATTRIBUTION.md` and
`LICENSE-DATA` — what the tables mean, where the data came from, and the
terms it is offered under. The obligation follows the file rather than the
repository, so a licence notice has to be reachable from where the data was
taken; `web/scripts/prepare-assets.js` stages all three and refuses to build
without them. The centrelines are ODbL instead, stated in `f1-geometry.db`'s
own `meta` and in `LICENSE-DATA`'s *Circuit geometry* section. `LICENSE-DATA`
enumerates the files it covers — `f1.db.gz` and `f1-parquet.zip` among them,
on the same terms as `f1.db` — and the Parquet bundle carries a `README.txt`
that `tools/parquet_export.py` writes from `meta`, `source_registry` and
`LICENSE-DATA`, so an unzipped copy still states its terms. It carries a
`views.sql` too: every view `f1.db` holds, read from the database as it
stores them, so the joins written down here — a race classification, a final
table — are not left for a Parquet reader to reinvent.

**Citing it.** `CITATION.cff` at the repository root is the citation for
the database, and GitHub renders a *Cite this repository* button from it in
BibTeX and APA. Its `version` is not copied by hand: `tests/test_conventions.py`
fails `make ci` when it drifts from `VERSION`. It states no licence, because
the Citation File Format reads a list of them as *or* — naming all three this
repository holds would offer every part of it under any one, MIT included —
and the terms are in `LICENSE`, `LICENSE-DATA` and `ATTRIBUTION.md` already.
To cite a figure read on the site, use the line at the foot of that page
instead: it names the first sixteen hex digits of the SHA-256 of the exact
database file the page was built from, and a version and a build date
together can name more than one. There is no DOI — nobody has minted one,
and `CITATION.cff` will carry it when somebody does. `.zenodo.json` is
ready for that: it pins the title, description, keywords and licence Zenodo
would publish for each release. Zenodo's licence field holds a single
licence, so it marks the deposit *Other (Attribution)* and lists the terms
of each part in its notes, rather than letting Zenodo fill the field in.

**What no licence allows.** Nobody publishes Formula One race timing under a
licence that permits passing it on, so this database holds none: `laps`,
`stints`, `race_timing`
and `race_control_messages` are empty on purpose, and everything that *is*
here may be passed on under the licence shown beside it. That is a statement
about the licences on offer rather than about what anyone may lawfully do,
and about race timing rather than lap times — the qualifying table holds lap
times, because F1DB publishes those under CC BY 4.0. *Timing, telemetry and
radio* below states the position at length, and
`docs/TIMING-ARCHITECTURE.md` is the decision in full.

**Found something wrong in the data?** Open an issue with the *Something on
the site is wrong* form. Two sources that disagree are recorded in
`discrepancies` and published rather than quietly reconciled, and a fact
nobody has established goes in `known_gaps`.

---

## What's in it

**Championship history** — all <!-- fig:seasons -->78<!-- /fig -->
seasons <!-- fig:season_span -->1950–2027<!-- /fig -->, each with its engine
formula, tyre suppliers and a paragraph of context, and every completed
season, <!-- fig:completed_season_span -->1950–2025<!-- /fig -->, with its
champion, points, wins, runner-up and margin, and from 1958 its constructors'
champion; plus **<!-- fig:standings -->34,915<!-- /fig --> championship
standings rows** — the table after every round run and the end-of-season
classification of every season completed.

**Every race** — <!-- fig:races -->1,196<!-- /fig --> championship Grands
Prix on the calendar, <!-- fig:races_run -->1,172<!-- /fig --> of them run,
from the <!-- fig:first_race -->1950 British Grand Prix<!-- /fig --> to
the <!-- fig:last_race -->2026 Abu Dhabi Grand Prix<!-- /fig -->, each with its
circuit, date, pole position, fastest lap, winner, constructor and entrant, and
the **full classification of every run race** — <!-- fig:race_entries -->27,702<!-- /fig -->
race entries with position, grid, laps, retirement cause and points,
and <!-- fig:qualifying -->27,214<!-- /fig --> qualifying rows beside them.
The <!-- fig:races_without_fastest_lap -->1<!-- /fig --> run race without a fastest
lap is the 2021 Belgian Grand Prix, where none was set: two laps behind the
safety car, half points, no racing lap completed. Shared drives carry both
drivers. The <!-- fig:indy -->11<!-- /fig --> Indianapolis 500s that counted
towards the championship (1950–60) are included and flagged, with no
constructor attributed, because their chassis were never Formula One
constructors. Sprint classifications are held for
all <!-- fig:sprint_races -->30<!-- /fig --> sprints since 2021
(<!-- fig:sprint_results -->612<!-- /fig --> rows), with
the <!-- fig:sprint_qualifying -->488<!-- /fig --> rows of the sessions that set their
grids; the classification of every practice, warm-up and pre-qualifying
session F1DB holds, 1977 on
— <!-- fig:practice -->50,125<!-- /fig --> rows
over <!-- fig:practice_weekends -->795<!-- /fig --> weekends, each driver's best lap
and laps run, which is a classification and not lap timing;
and <!-- fig:pit_stops -->22,867<!-- /fig --> pit stops — the lap, the order and the
time in the pit lane of each.

**Drivers** — <!-- fig:drivers -->919<!-- /fig --> rows: every driver in the
full classification, and
the <!-- fig:drivers_practice_only -->56<!-- /fig --> who drove in practice and never
started a race, with the World Champions and the current grid carrying
full career figures, and the
complete <!-- fig:current_entries_year -->2026<!-- /fig --> entry list
(<!-- fig:current_entries -->25<!-- /fig --> rows, reserves and substitutes
among them). Every season before it has F1DB's entry lists in the same
table, <!-- fig:past_entries_span -->1950–2025<!-- /fig -->: <!-- fig:past_entries -->3,691<!-- /fig -->
rows, one per driver per entrant block (an entrant, its constructor and its
engine maker), each with the rounds that driver entered.

Their wins, poles, fastest laps and podiums are **computed from the race
records**, so they are internally consistent by construction and cannot drift.
A separately sourced figure for each is kept in the `*_external` columns so
the two can always be compared, and every one of those figures cites the
source that gave it.

**Constructors** — <!-- fig:constructors -->150<!-- /fig --> rows, plus a
`constructor_lineage` table that
tracks <!-- fig:lineage_chains -->40<!-- /fig --> continuous racing operations
through their name changes. Enstone is Toleman → Benetton → Renault → Lotus →
Renault → Alpine; Brackley is Tyrrell → BAR → Honda → Brawn → Mercedes. This
is the thing most F1 databases get wrong.

A name is not an operation, so the link from a result to its chain is a
*period*: each lineage row names the `constructor_id` its entries are recorded
under and the years it covers, and a race entry belongs to the chain whose
period holds its constructor and its season. Renault's 1977–85 works team,
Mercedes in 1954–55, Honda in 1964–68 and Aston Martin in 1959–60 are chains
of their own, so Renault's wins of 1979–83 are not counted as Enstone's.
`verify.py` holds every entry under a chained constructor to exactly one
period, and a period's years to the seasons its team raced in.
`constructors.lineage_chain` is only the chain a name last belonged
to — Renault's is Enstone — and is not the join. Where it is NULL, no chain has
been worked out for that constructor; it does not say the team never changed
its name (`known_gaps`, `constructor-lineage-not-researched`).

**Circuits** — <!-- fig:circuits -->80<!-- /fig --> circuits, from Bremgarten
and Pescara to the Madring. Every race is linked to one
(<!-- fig:circuits_raced -->79<!-- /fig --> have held a championship race; the
Nürburgring Südschleife is in the register and says why it has not),
and <!-- fig:layout_circuits -->23<!-- /fig --> of them carry a complete, checked
timeline of the configurations actually raced.

**Cars** — <!-- fig:cars -->29<!-- /fig --> landmark chassis from the Alfetta
to the RB19, each with engine, chassis, gearbox, suspension, weight and
dimensions where published, plus what the car introduced and what it actually
achieved. Linked to the races they won, so the win counts are derived rather
than asserted. Beneath them, **<!-- fig:chassis -->1,153<!-- /fig -->
chassis** — every one that has raced — with engines and per-season entry
lists. See *Cars and chassis*.

**Technical and regulatory** — <!-- fig:regulation_changes -->75<!-- /fig -->
regulation changes by year and
category, <!-- fig:innovations -->26<!-- /fig --> landmark innovations (with the year
each was banned, where it was), <!-- fig:engine_eras -->11<!-- /fig --> engine
eras, <!-- fig:safety_milestones -->26<!-- /fig --> safety milestones, tyre
suppliers, <!-- fig:points_systems -->10<!-- /fig --> points systems,
how every grid from 1996 was set,
in <!-- fig:qualifying_formats -->22<!-- /fig --> periods of qualifying rules,
and <!-- fig:eras -->10<!-- /fig --> defined eras of the sport.

**Also** — <!-- fig:personnel -->32<!-- /fig --> non-driving figures
(designers, principals, officials), <!-- fig:records -->144<!-- /fig -->
records with the ranked list behind each, <!-- fig:glossary -->64<!-- /fig --> glossary terms
and <!-- fig:governance -->18<!-- /fig --> governance milestones.

---

## Querying

```bash
./f1 season 1976            # everything about one season
./f1 driver hamilton        # career record and current entry
./f1 team ferrari           # record, lineage, titles won
./f1 lineage enstone        # a team's name changes over time
./f1 circuit spa            # a circuit: layouts, events held, its winners
./f1 circuits               # every circuit by races held, then by country
./f1 circuits italy         # every circuit in one country
./f1 venues 1976            # where each round of a season was held
./f1 lost                   # circuits dropped from the calendar
./f1 car mp4/4              # a car: spec, design story, every race it won
./f1 cars                   # the register, ordered by wins
./f1 cars lotus             # one constructor's cars
./f1 chassis lotus          # every Lotus chassis in the register
./f1 evolution              # how the technology moved, car by car
./f1 telemetry              # what per-lap and radio data is loaded
./f1 rules 1994             # regulation changes in a year
./f1 rules safety           # or by category
./f1 tech                   # innovation timeline
./f1 search senna           # free text across every table
./f1 standings 2025         # a season's standings
./f1 races 1988             # every race and winner in a season
./f1 gp monaco              # every winner of one Grand Prix, with a tally
./f1 wins                   # career win leaders, derived from race results
./f1 poles                  # career pole leaders
./f1 fastest                # career fastest-lap leaders
./f1 slams                  # grand slams: pole + win + fastest lap in one race
./f1 gaps                   # what the data is missing, and open discrepancies
./f1 events                 # every Grand Prix, how often held, and where
./f1 unverified             # everything not yet officially verified
./f1 licences               # what may be published, and under what terms
./f1 sql "SELECT ..."       # arbitrary SQL
./f1 schema                 # tables, columns, row counts
```

Or hit it directly — it's a plain SQLite file:

```sql
-- Which constructors won a title with an engine they didn't build?
SELECT year, c.name, engine_formula FROM seasons s
JOIN constructors c ON c.id = s.constructors_champion;

-- Every rule change that followed a fatality
SELECT r.year, r.title, sm.trigger_event
FROM regulation_changes r
JOIN safety_milestones sm ON sm.year = r.year
WHERE r.category = 'safety';

-- Title margins, closest first
SELECT year, margin FROM seasons WHERE margin IS NOT NULL ORDER BY margin LIMIT 10;

-- Champions who did NOT win the most races that season
SELECT s.year, d.full_name AS champion, s.champion_wins,
       (SELECT COUNT(*) FROM race_results r
        WHERE r.year = s.year GROUP BY r.winner_id
        ORDER BY COUNT(*) DESC LIMIT 1) AS most_wins
FROM seasons s JOIN drivers d ON d.id = s.drivers_champion
WHERE s.champion_wins < most_wins;

-- Every constructor's first and last victory
SELECT * FROM v_wins_by_constructor;

-- Which circuits has a driver won at most often?
SELECT gp_name, COUNT(*) n FROM v_race_winners
WHERE winner = 'Ayrton Senna' GROUP BY gp_name ORDER BY n DESC;

-- How often does pole convert to a win, by decade?
SELECT (year/10)*10 AS decade, SUM(pole_converted) * 100 / SUM(races) AS pct
FROM v_pole_to_win GROUP BY decade ORDER BY decade;

-- Drivers who took a pole but never won a race
SELECT full_name, poles FROM drivers
WHERE poles > 0 AND wins = 0 ORDER BY poles DESC;

-- Stored career figures against the figures derived from the race records
SELECT * FROM v_stat_reconciliation WHERE stored_poles != derived_poles;

-- Which circuits has one driver won at most often?
SELECT circuit, wins, first_win, last_win FROM v_circuit_winners
WHERE driver = 'Ayrton Senna' ORDER BY wins DESC;

-- Countries ranked by championship races held
SELECT country, circuits, races FROM v_circuits_by_country ORDER BY races DESC;

-- Venues that have dropped off the calendar, most recent first
SELECT * FROM v_lost_circuits;

-- The configuration actually raced, race by race
SELECT year, round, circuit, layout_name, length_km, figures
FROM v_race_venues WHERE circuit_id = 'silverstone';

-- Power and weight across the landmark cars
SELECT from_year, car, aspiration, capacity_cc, power_bhp, weight_kg
FROM v_car_evolution;

-- Every race a given car won
SELECT year, round, gp_name, circuit, driver
FROM v_car_races WHERE car_id = 'lotus-79' AND won = 1;

-- Design lineages: what descended from what
SELECT * FROM v_car_lineage WHERE root = 'lotus-25';

-- The final championship tables: Cooper has a row for each engine
SELECT * FROM v_standings_final WHERE year = 1960;

-- A race's classification, with qualifying, the sprint and the points beside it
SELECT driver, qualifying_position, grid, sprint_position, position_text,
       points, weekend_points
FROM v_race_classification WHERE year = 2023 AND round = 12;

-- A season's points from the results and from the championship, side by side:
-- sprint points live in their own table, and before 1991 not every result counted
SELECT driver, race_points, sprint_points, points, championship_points
FROM v_driver_season_points WHERE year = 2023;

-- Which F1DB constructors a constructor here is, and in which seasons
SELECT f1db_constructor_id, from_year, to_year
FROM v_constructor_f1db_ids WHERE constructor_id = 'sauber';
```

---

## Structure

The core is two tables:

```
races          one row per championship event
race_entries   one row per driver per race
```

Every per-driver fact about a race is an attribute of an **entry**: pole is
`pole = 1`, a start from the front of the grid is `grid = 1` (not always the
same driver), a win is `finish_position = 1`, a fastest lap is a flag. Wins,
poles, fastest laps and podiums per driver are derived from this at build
time, so they cannot drift from the races they come from.

Until v2.4 those three facts were columns on the *race* row plus a separate
credits table. That meant a shared win and a shared fastest lap were modelled
two different ways, and neither could extend to a full finishing order without
changing shape again. The restructure was done before adding the finishing
order rather than after, so the harvest landed in a shape that did not have to
move — and when the full classification arrived in v2.15 it did not.

`race_results`, `race_credits` and `calendar` still exist as **views** over the
new tables, so anything written against the old schema keeps working.

### Identifiers

Which `id` you may keep, and which you may not.

A text id — `hamilton`, `monza`, `lotus-79` — is derived from the thing itself
and does not move. An integer `id` is a **surrogate**: the build hands it out
in insert order, so a source read in a different order shifts every id after
the row it added. That is what happened between v2.20 and v2.21, when 17% of
`race_entries.id` changed — and nothing in the database or in this file said
whether a reader had been entitled to rely on them.

Now it does, inside the database itself:

```sql
SELECT key, value FROM meta WHERE key LIKE 'id_stability%';
```

The JSON exports carry the same keys: `f1_compat.json` at its top level, and
`f1_database.json` under `meta`, which holds the whole table.

An integer id is **unstable between releases** unless its table is named in
`meta.id_stability_stable` — the <!-- fig:stable_id_tables -->7<!-- /fig -->
tables this release undertakes not to renumber. The undertaking is measured.
Each of those tables has a ledger in `data/ids/` of the ids the releases have
published, by natural key, which `tools/id_ledger.py --write` extends after
each release is tagged — the release workflow refuses a tag whose ledger has
not taken in the release before it — and `verify.py` fails a build in which a row holds any
id but its key's in the ledger, or an id the ledger gives another key. In
`qualifying` and `pit_stops` the build hands the published ids back after
loading, so a row removed or added mid-table renumbers nothing a release
published, and an id whose row has gone is never reused; in the others, whose
ids other rows cite, the check is what holds them. That was not always so:
after v2.26, before the ledger, 19,545 `qualifying` ids and 151 `pit_stops` ids
moved in the build; the ledger gives each row back the id v2.26 published, and
the one `qualifying` id whose row has gone since, 7538, stays unused. Making the unstable tables' insert order
deterministic, so they could be promised too, is separate open work.

Everywhere else the id is the build's business: join on the **natural key**,
the columns that identify the fact rather than the row. `verify.py` checks on
every build that each published key identifies exactly one row, because a key
that does not is worse than no key at all — a reader joining on it silently
doubles their rows instead of failing.

<!-- fig:id_keys -->
| Table | `id` | Natural key |
|---|---|---|
| `circuit_layouts` | stable | `(circuit_id, layout_key)` |
| `constructor_lineage` | unstable | — |
| `discrepancies` | unstable | `(key)` |
| `engine_eras` | unstable | — |
| `eras` | unstable | — |
| `governance` | unstable | — |
| `known_gaps` | unstable | `(key)` |
| `laps` | unstable | — |
| `pit_stops` | stable | `(race_id, source, driver_key, stop_number)` |
| `points_systems` | unstable | — |
| `practice` | unstable | `(race_id, session, driver_id)` |
| `qualifying` | stable | `(race_id, driver_id)` |
| `qualifying_formats` | unstable | — |
| `race_control_messages` | unstable | — |
| `race_entries` | stable | `(race_id, driver_id)` |
| `race_weather_modelled` | unstable | `(race_id)` |
| `race_weather_reported` | unstable | `(race_id)` |
| `races` | stable | `(year, round)` |
| `records` | unstable | `(key)` |
| `regulation_changes` | unstable | — |
| `regulation_limits` | unstable | — |
| `safety_milestones` | unstable | — |
| `season_entrants` | stable | `(year, entrant_id, f1db_constructor_id, engine_manufacturer_id)` |
| `season_entries` | unstable | — |
| `sessions` | unstable | — |
| `source_patterns` | unstable | — |
| `source_registry` | unstable | — |
| `sprint_qualifying` | unstable | `(race_id, driver_id)` |
| `sprint_results` | stable | `(race_id, driver_id)` |
| `standings` | unstable | `(year, table_type, after_round, basis, driver_id?, constructor_id?, engine_id?, source, position_text?)` |
| `stints` | unstable | — |
| `team_radio` | unstable | — |
| `technical_innovations` | unstable | — |
| `tie_breaks` | unstable | — |
| `tyre_suppliers` | unstable | — |
<!-- /fig -->

A `?` marks a key column that holds NULL on some rows, here and in
`meta.id_stability_keys` alike. SQLite's `=` is not null-safe, so join those
with `IS`: `standings.engine_id` is NULL on every drivers' row — a driver has
no engine, while the constructors' championship is contested by a
chassis-engine combination — and joining that key with `=` silently drops
every drivers' row and reports no error at all. The same goes for `driver_id`
and `constructor_id`, each NULL on the other table's rows.

`standings` is the one to watch in general: it is the table a reader is most
likely to have joined to by id, and a running season's table is reloaded whole,
so every id in it moves. Its key carries `position_text` because 2018 holds
Force India twice in the constructors' final classification — the excluded
entity on nought points and the re-entered one on 52 — which is a fact and not
a duplicate.

Every `standings` row says which round it stands after and which table it
belongs to: `after_round`, filled on every row, and `basis`, which is
`running` for the total after that round and `final` for the end-of-season
classification. Those are two tables even after the last round — before 1991
only a driver's best results counted, and an exclusion takes a position
away. Up to v2.24 a NULL `after_round` marked the final table, and in the
season being run it marked a snapshot too, so a query written with
`after_round IS NULL` now finds nothing and wants `basis = 'final'` instead;
`v_standings_final` is still the one to start from.

**After v2.24, `standings` loses two columns**, in the table and in
`v_standings_final` alike, and a query that names either now fails rather
than answering. `as_of` said in prose what `after_round` and `basis` say; the
one thing they do not, the day formula1.com published its snapshot of the
season being run, is `snapshot_date`, NULL on every other row. The natural key
takes `basis` and `source` in its place. `entity_id` held a driver's id on a
drivers' row and a constructor's on a constructors' one, and four ids —
`brabham`, `fittipaldi`, `amon`, `modena` — are both, so a join on it that
forgot `table_type` found the wrong one. Join on `driver_id` or
`constructor_id`, whichever the row's table names. A `discrepancies` row about
`standings` names its row by the head of that key, so those keys change too:
they gain `basis`, and a constructor's leaves its `driver_id` part empty, as
in `standings.points[2026|constructors|12|running||mclaren]:running-table`.

`records` is the cautionary one. Its ids look permanent — a small table,
rebuilt whole every time — and they are a position in a derived list, so most
of them moved between v2.21 and v2.23 when a record was added in the middle.
It is published unstable, with `records.key` as the thing to hold.

A table listed with no natural key has none published yet; treat its ids as
unstable and read the table whole. `build.py` refuses a table with a surrogate
id that the policy does not classify, so a new table cannot quietly arrive
outside it.

### What the restructure fixed

Running the audit against v2.3 found real defects, not cosmetic ones:

- **The same event existed twice.** `gp_name` was free text, so "Emilia Romagna
  Grand Prix" and "Emilia-Romagna Grand Prix" were different races. There is now
  a canonical register of <!-- fig:grands_prix -->53<!-- /fig --> Grands Prix;
  every race carries a `gp_id`, and the name it raced under is kept separately
  for display. All <!-- fig:race_name_strings -->56<!-- /fig --> name strings
  in the data resolve, and `verify.py` fails if one does not.
- **Tyrrell's lineage pointed at `faenza-no`** — a placeholder that leaked in as
  a value. Tyrrell is in fact sequence 1 of the Brackley chain. Half the
  constructors pointed at chains that did not exist; every one now resolves.
- **`VERIFIED_STATS` had been silently dropped** by an earlier edit, so the
  officially checked entries, podiums and points were no longer being applied.
- **A shared drive gave the constructor zero wins.** Introduced during the
  restructure and caught by the win-total check within minutes — Ferrari, Alfa
  Romeo and Vanwall were each one short.
- **The compatibility view was 0.73s per scan** and two checks ran it once per
  driver, which took `verify.py` from seconds to over three minutes. Composite
  indexes and base-table queries brought it back to 0.07s.
- Four columns that could never be filled were dropped, and eight that are
  derivable are now derived.

### Readiness

`audit.py` ends by checking whether the schema can absorb a full finishing
order. When that check was written the four columns a full order needs —
`classified`, `status`, `laps_completed`, `points` — were declared and empty;
since v2.15 they are filled for every run race, and the check stays as the
record that adding them was pure INSERT: no table, column, key or view had to
change.

---

## Venues

Before v2.5 a race was linked to a circuit only when the event had used exactly
one venue in its whole history — 365 of the 1,161 races then held, 31%. Events that moved
around, which are the interesting ones, had no circuit at all: you could not
ask where the 1976 French Grand Prix was held, or how many races Watkins Glen
hosted.

The venue of every race is now harvested and stored. The harvest used the same
method as the results and pole harvests: read the season table, take the
circuit **and** the winner, and reject any row whose winner does not match the
one already stored. On top of that, two structural checks ran on every row:

- where the Grand Prix has only ever used one circuit, the harvested venue must
  be that circuit;
- where a circuit was already stored from the verified 2026 calendar, the
  harvest must agree with it.

Every row of that harvest passed all three, and its eighty-six distinct venue
strings resolved to the circuit register with none left over.

### Configurations

A circuit's length and corner count describe its *current* shape. Quoting those
against a 1976 race is wrong — Silverstone in 1976 was 4.719 km, not today's
5.891 km. `circuit_layouts` holds the configurations, and where a circuit
appears there at all, the rows now form a **complete, non-overlapping timeline**
of what was actually raced. `verify.py` enforces both properties, so a layout
cannot be added that leaves a season uncovered or claims one
twice. <!-- fig:layout_circuits -->23<!-- /fig --> circuits have that
timeline; <!-- fig:as_raced -->700<!-- /fig --> races
(<!-- fig:as_raced_pct -->59%<!-- /fig -->) therefore report the layout as
raced, and `v_race_venues.figures` says of every row whether it is `as raced`
or a fallback to `current layout`. An `as raced` figure the layout does not
hold is NULL, never today's. The rest is a declared gap, not silence.

Every layout also has a **drawing**. F1DB ships an outline of each of
its <!-- fig:circuit_outlines -->160<!-- /fig --> circuit layouts
across <!-- fig:outline_circuits -->79<!-- /fig --> of the circuits here — SVG assets
drawn by Jules Roy, CC BY 4.0 like the rest of F1DB — and names the layout
every race ran. `circuit_outlines` holds the path data, keyed by F1DB's layout
id, with the circuit derived from the races that ran it; `races.f1db_layout_id`
names the layout each race ran, so every race can be drawn whether or not its
circuit has a timeline here; and `circuit_layouts.f1db_layout_id` names the
outline that draws a timeline row wherever its span ran exactly one. An
outline is a drawing, not a measurement — no scale, no position, no direction
of travel. The traced centrelines under *Illustration* have all three and
exist only for layouts on the ground today. Every shape the site draws is the
outline, and its sources page says which of the two is whose: *the outline is
F1DB's, for every layout; the trace is OpenStreetMap's, where it exists.*

Filling this in exposed two errors and one modelling failure:

- **The Österreichring and Magdalena Mixhuca existed twice** — once as circuits
  in their own right and once as layouts of the Red Bull Ring and the Autódromo
  Hermanos Rodríguez. The register now holds one row per *site*, with
  reconfigurations as layouts, which is how Spa, Monza and Silverstone were
  already modelled.
- **The Nürburgring Südschleife was credited with a championship race.** The
  1960 German Grand Prix ran there to Formula Two regulations and did not count
  towards the championship. It is the one circuit in the register with no races,
  and it says why.
- **A year cannot always identify a layout.** In December 2020 Bahrain ran the
  Grand Prix circuit and, a week later, the Outer circuit. A year-range table
  reported both races at 3.543 km. Layouts now carry a `by_year` flag: the
  timeline rows are resolved by year, one-offs are reachable only through an
  explicit `races.layout_key`. The 2010 Bahrain Grand Prix, run on the
  60th-anniversary Endurance loop, is the other one.

---

## Cars and chassis

There are two layers here and they are deliberately not merged.

**`cars` is a curated set of <!-- fig:cars -->29<!-- /fig -->.** A car in
that table is a *design family*: the Lotus 79 raced in 1978 and 1979 and is
one row; the Ferrari 312T through 312T5 is one row, because that is how the
results were published and how the reference pages treat it. Each carries
engine, chassis construction, gearbox, suspension, brakes, weight and
dimensions as published, plus three things a spec sheet does not — the
**concept** in one line, what the car **introduced**, and what it actually
**achieved**.

**`chassis` is the register: <!-- fig:chassis -->1,153<!-- /fig --> rows,
every chassis that has raced.** It is loaded from
[F1DB](https://github.com/f1db/f1db) (CC BY 4.0) by `tools/f1db_fetch.py` — a
scale at which nobody types anything —
and <!-- fig:chassis_with_spec -->804<!-- /fig --> of them carry a specification
`tools/wikispec_fetch.py` established off that chassis's own Wikipedia
article. `chassis.car_id` joins the two.

Of the chassis here, <!-- fig:chassis_published_wins -->785<!-- /fig --> carry a published
career win total. The wins this database derives independently, from its own
race records through the linkage below, **agree exactly
for <!-- fig:chassis_wins_match -->679<!-- /fig --> of them and exceed
for <!-- fig:chassis_wins_exceed -->0<!-- /fig -->**; the rest are lower bounds
where a season could not be linked.

Where both layers hold the same figure the build **compares them instead of
picking one**: a value derived twice by different routes is the strongest
evidence this database has, and a disagreement goes to `discrepancies`.

```
./f1 cars                # the curated designs
./f1 chassis lotus       # every Lotus chassis in the register
./f1 ambiguous           # the constructor-seasons that cannot be resolved
./f1 limits              # what each season's rules capped
```

### Where the specifications come from, and what refuses them

There is no unified specification dataset for Formula One cars anywhere.
F1DB's chassis register is complete and carries **no technical data at all**;
the numbers live in the `{{Racing car}}` infobox on each car's own article,
whose fields map almost one-for-one onto this schema.

Guessing that "Ferrari 312T2" is the article for the chassis F1DB calls
`ferrari-312t2` is inference, and inference is what put an invented "Ferrari
125 F2" into the abandoned 1952 harvest. So a title is only a candidate, and a
page is read only if it agrees with three things established elsewhere:

1. the **constructor** its infobox names must be the one F1DB gives that
   chassis. Where the infobox names none, its `entrants` stand in only if
   every article they link to has for its title a name F1DB holds for that
   constructor, give or take a word such as "Team" or "Racing", because an
   entrant need not have built the car;
2. the **years** it reports must fall inside the seasons F1DB records that
   chassis as entered;
3. the **title** must be a form of the constructor followed by the
   chassis's designation — "Ferrari Tipo 500", "Red Bull Racing RB19" and
   "Mercedes-Benz W196" all qualify, and Wikipedia documents families on one
   page, so "Lotus 72C" legitimately redirects to "Lotus 72". A different car
   is refused: searching for "Ferrari 312/66" offers "Ferrari 312T" first,
   and 312T is not the 312/66. Only filler such as "Tipo" or "Racing", or a
   word of the constructor as the page's own infobox spells it, may stand
   between the name and the designation, so "Lotus 18/21" is not the 21 and
   "Lotus Elan 25" is not the 25. Words are compared whole, so "Barcelona"
   is not BAR. A title that lists models, "Alfa Romeo 158/159 Alfetta",
   counts for each car it lists, and only when every item is one of the
   constructor's own designations and the joined word is not; F1DB holds a
   Lotus 18/21, so that page is still not the 21.

A page failing any of the three is refused whole and logged in
`harvest/car_specs.log` with the reason. Nothing is partially accepted and a
near miss is never nudged into a match.

### Regulation limits are not measurements

**Modern cars are documented far more thinly than historic ones**, and going
backwards yields much richer rows than starting at 2026. This is not a
harvesting failure: current-era specifications are competitive secrets, so a
team publishes a power-unit badge, a suspension layout and very little else.

Most "weight" quoted for a recent car is simply that season's regulation
minimum. The 2026 figures in circulation — 768 kg, a 3,400 mm wheelbase,
1,900 mm of width — are **limits in the rules that every car on the grid is
built to**, not measurements of any one of them. Putting one in a per-car
field would be inference presented as fact.

So they live in `regulation_limits`, where a rule belongs, and the harvest
drops a car figure that only restates one. `verify.py` then checks that no
regulation limit has leaked into a car's own field. The 2026 rows in `chassis`
are thin, and the database says so rather than padding them.

### Linking a race to a chassis, and where that stops

`data/cars.py` has a `CAR_SEASONS` list. A `(car, year)` pair asserts that
every race this constructor won, took pole for or set fastest lap in that
season was in this car — a strong claim, so it is not made where a team ran
two cars in one year, and since v2.12 it is only honoured where F1DB's entry
list for that season corroborates it.

The claim is **checked rather than trusted**. `EXPECTED` holds each car's
published career wins and poles; the build derives the same two figures from
the race records, and `verify.py` fails if any car has *more* wins than its
published total, or if a car whose seasons are all linked does not match
*exactly*. <!-- fig:cars_checked -->19<!-- /fig --> cars carry a published
total and <!-- fig:cars_fully_linked -->10<!-- /fig --> of them are fully
linked, so for those ten the derived and the published figure must be equal,
and are. That check found a real error when it was first written: Vanwall's
figure had been entered as 6, the 1958 season total, not the career 9.

Since v2.8 the same thing is done at chassis resolution, from a second source.
F1DB's per-season entry lists record which chassis a constructor ran in a
season — the constraint the abandoned chassis harvest was missing, because the
race winner tells you which race a row describes and nothing whatever about
what he drove. The winning chassis is now known for
**<!-- fig:races_with_winning_chassis -->1,093<!-- /fig -->
of <!-- fig:races_run -->1,172<!-- /fig --> races**.

The limit is hard and it decides the shape of the whole result:

> **F1DB records which chassis a constructor ran in a SEASON. It does not
> record which chassis ran in which ROUND.**

Where a team used more than one design in a year, the entry list names them
all with no round attribution, so the season constrains nothing. Ferrari in 1952 entered five different chassis — the 500
Ascari won everything in, plus a 125, a 166, a 212 and a 375S in other
people's hands — and gets no link at all. That is the correct answer for 1952,
and it is the answer the abandoned harvest should have given.

The consequence is that coverage is not spread evenly over time. It tracks how
teams actually operated:

| Decade | Entries linked to a chassis |
|---|---|
| 1950s | <!-- fig:linked_1950s -->84%<!-- /fig --> |
| 1960s | <!-- fig:linked_1960s -->86%<!-- /fig --> |
| 1970s | <!-- fig:linked_1970s -->82%<!-- /fig --> |
| 1980s | <!-- fig:linked_1980s -->87%<!-- /fig --> |
| 1990s | <!-- fig:linked_1990s -->91%<!-- /fig --> |
| 2000s | <!-- fig:linked_2000s -->99%<!-- /fig --> |
| 2010s | <!-- fig:linked_2010s -->100%<!-- /fig --> |
| 2020s | <!-- fig:linked_2020s -->100%<!-- /fig --> |

A modern team runs one car all season and the entry list settles it. A 1960s
"constructor" was a name several privateers entered several different chassis
under, and the season settles nothing.

The car's own article settles some of what the season cannot. Its results
table has a row for each driver who raced that car and a cell for each round,
so Rindt's 1970 Monaco win, in the Lotus 49 article's table, resolves to the
49C his entrant entered beside the 72B and the 72C. A row is taken only where its result
is the classified one and it narrows the entry list's chassis to exactly one;
where it names a car the entry list does not give that entrant, the entry list
stands, and `CHASSIS_ROUND_DISAGREEMENTS` in `data/harvest.py` says what each
gives. An article that covers a family in one row cannot say which variant
raced, so Rindt's wins in the 72 stay NULL. `./f1 ambiguous` lists
the <!-- fig:ambiguous_seasons -->154<!-- /fig --> constructor-seasons that
still hold an entry no rule resolves; the remaining work is in `known_gaps`.

Poles were once a lower bound by construction, because the pole harvest
recorded who took pole but not what they drove. The entry lists now supply the
constructor for almost all of them: <!-- fig:poles_without_constructor -->11<!-- /fig -->
of <!-- fig:poles -->1,172<!-- /fig --> pole entries still carry none.

---

## Illustration

Two tables hold pointers to things this repository does not contain.

### Photographs — `article_images`

**No image is stored.** A row records which file a car's article carries,
who took it, and under what licence; the pixels are fetched from Wikimedia's
media servers (`thumb.wikimedia.org` and `upload.wikimedia.org`) by whatever
renders the page. `f1.db` does not grow.

The claim is deliberately narrow and it *is* checkable: the article already
passed the constructor, seasons and name checks in `tools/wikispec_fetch.py`,
so what is recorded is "the article proved to describe this chassis carries
this file". That is the article's lead image, or — where it has none — a
photograph in its body whose own file name names the car; a body image that
does not is refused, because the first picture on a page can be a driver,
an engine or a road car. Rerunning the harvest re-establishes
it. <!-- fig:images -->621<!-- /fig --> of
the <!-- fig:chassis_with_spec -->804<!-- /fig --> articles yield one.

Three things are enforced at harvest and again on every build. The file must
be on **Commons** — a file uploaded locally to en.wikipedia.org is local
*because* it is non-free, so linking one would be a licence violation that
looks like a working feature. It must state a **free licence**, matched
against a list rather than a pattern, because `CC BY-NC` and `CC BY-ND` both
begin "CC BY". And it must name **someone to attribute**: attribution is a
condition of CC BY and CC BY-SA, not a courtesy. A file failing any of the
three is refused and logged in `harvest/article_images.log` with the reason.

There is no single licence covering
these. <!-- fig:image_licences -->16<!-- /fig --> distinct licence strings appear
across the <!-- fig:images -->621<!-- /fig --> rows, so every row carries its
own and any display must show it. The web app's smoke test asserts this: if
the image renders and the credit does not, the test fails, because that is not
an ugly page, it is an infringing one.

What **cannot** be checked is whether the photograph shows the car. Testing
whether the file name mentions the chassis
finds <!-- fig:images_named -->280<!-- /fig -->
of <!-- fig:images -->621<!-- /fig --> — most correct images are filed under the
driver, and `File:Jos_Verstappen_2000_Monza_(cropped).jpg` really is an
Arrows A21 — so the test would discard half the good rows if it were a rule.
It is stored as `name_matches` and enforced nowhere. An AI model looks at the
ones it does not pass, and `image_looks` holds each verdict as a model's. It
has looked at <!-- fig:images_looked -->343<!-- /fig --> photographs, of
which <!-- fig:images_no_car -->2<!-- /fig --> had no car in them and are not in
`article_images`, and <!-- fig:images_cannot_tell -->6<!-- /fig --> it could not
tell. A look promotes nothing: every row sits at `unverified`.

**A second, weaker
route.** <!-- fig:chassis_without_article -->349<!-- /fig --> chassis have no article
of their own — Wikipedia covers them on the team's page — so the route above
never reaches them. For those, `tools/wikimedia_images.py --route category`
looks for a Wikimedia Commons category named for the chassis, such as
`Category:Vanwall VW5`, and takes a photograph filed under
it. <!-- fig:images_catalogued -->122<!-- /fig --> rows come from it. The claim is
only that a Commons editor filed the file there, and a category also holds
replicas and show cars, so these rows sit a rung *below* `unverified`, at
`catalogued`, and the `route` column keeps them apart. A category is taken
only when its title is the chassis's name exactly, Commons files it as a
Formula One car, and no other chassis claims it. The same licence and
attribution checks apply; the Commons check is restated rather than dropped,
because Commons says `local` about its own files — the harvest checks
instead that Commons answered, for a page in the File namespace. A car page
shows one only where the file's own name names the chassis too, and marks it
`catalogued`; the rest are not shown.

**A third route, for circuits.**
The <!-- fig:circuits_with_article -->79<!-- /fig --> circuits the List of Formula
One circuits maps to an article (`circuits.article`, each value a claim citing
the list's revision) are illustrated from that article, and only by an aerial
photograph: a JPEG in its body whose file name names the circuit — by a
name that is a venue's, never a bare town or hill, since a city's aerial is
the city — says SkySat, aerial or Luftaufnahme, and carries no copyright
mark. The lead image is a track map — a second
outline beside the one the circuit page already draws — and the first other
photograph naming the circuit is as often a car, a music festival or a
statue. <!-- fig:images_circuit -->19<!-- /fig --> circuits carry one, keyed
on the circuit because the Nordschleife and the GP-Strecke share an article;
the rest have none, which fails closed. The three circuits whose list row
links a section of a larger article, and Caesars Palace, whose link is the
race, take none whatever their article holds. The same licence and
attribution checks apply, and the rows sit at `unverified`.

**A fourth route, for races.** The routes above illustrate a race only
through its cars, photographed wherever their articles' editors found them —
a launch, a museum, another race. Wikimedia Commons keeps a category per
Grand Prix, and `tools/wikimedia_images.py --route race` takes up to twelve
photographs from it: the category whose title is the season and the name
the race was run under, exactly (`Category:1967 Dutch Grand Prix`), filed by
Commons as that season's Formula One, for a race that has been run. Only
the files filed directly under it, only JPEGs, none whose name carries a
copyright mark, none another race's category also holds and one version
of a photograph filed twice, in title order; a credit that claims somebody
else's permission is refused.
A category holds what is *of* a race as well as what is *from* it — the first
run took the 1995 winner's trophy photographed in a private collection in
2019 — so a file whose name says trophy, ticket, museum, collection or map,
or names a season other than the race's, is passed over too. That narrows;
it does not prove the rest were taken at the
race. <!-- fig:images_race -->3,916<!-- /fig --> photographs
of <!-- fig:races_with_images -->514<!-- /fig --> races come from it, keyed on the
race. The claim is the category route's — a Commons editor filed the file
there — and so is the rung, `catalogued`. The race page shows them first,
under a heading that says they are of that race, and the cars after them
under one that says what they are.

**A fifth route, for drivers.** A driver's page identifies its driver with one
portrait, and the drivers with a race entry in 2026 are the
pilot: <!-- fig:images_driver -->25<!-- /fig --> of them carry one. A photograph of
the wrong person is worse than none, so `tools/wikimedia_images.py --route
driver` searches for no name. It reads the articles the 2026 season's own
article links, takes the one whose Wikidata item gives the register's date of
birth and whose title carries the family name, and takes that article's lead
image, or, where that is refused, an image the Wikidata item gives. The file
stands only if Commons also files it under a category named for the driver
(`Category:Oscar Piastri in 2026`), which the row stores and `verify.py` holds
to F1DB's id for the driver. The same licence and attribution checks apply.
Neither statement says what the photograph shows, so the rows sit at
`unverified`. Every other driver's page is drawn without one.

**A sixth route, for more of each circuit.** The third shows a circuit from
above, where its article carries such a view, and nothing of the grandstands,
the pit lane or a corner. `tools/wikimedia_images.py --route circuit_gallery`
takes up to eight more photographs from the circuit's own Commons category:
the one named by the Wikidata item its mapped article carries, never one
searched for. What is filed there is mostly cars, people and race meetings, so
a file is taken only where its name names the circuit and Commons files it
under nothing else but places, parts of a circuit and dates. That is a list of
what is let through, because the names of cars have no end. Files the
circuit's article uses come first, then those Commons has assessed as featured,
quality or valued images, then those whose name says which part of the circuit
they show; no photographer has more than
two. <!-- fig:images_gallery -->222<!-- /fig --> photographs
of <!-- fig:circuits_with_gallery -->53<!-- /fig --> circuits come from it, at
`catalogued`. The circuits with none are `known_gaps` #27, each named with its
reason in `CIRCUIT_GALLERY_NONE` (`data/harvest.py`). `description` is the first
sentence of the file's English description on Commons, where that names the
circuit or a part of one: it is the photograph's alt text, so what a reader is
told it shows is what its uploader said. The circuit page keeps them behind a
disclosure, and fetches none until it is opened.

**What a credit says.** A page credits a photograph's artist, or its credit
field where there is no artist, and every route's harvest reads the two
fields the same way before storing them. Commons' own boilerplate — "Own
work", or the opening of its licence sentence — is read as empty, so the
other field speaks or the file is refused for naming nobody. An author field
that carries the whole licence paragraph is cut to the name before it; the
file page the credit links keeps the full terms. Where the artist is
Commons' unknown-author value and the credit field names the source — a
newspaper, a magazine, an archive — the source is what is stored and shown;
where the credit names nobody either (a footnote marker, "here", a note that
the file was transferred from another wiki), "Unknown author" stays. A bare
link is left as it is, because a link is an acceptable credit under CC BY.

### Centrelines — `circuit_geometry`

A circuit's shape as OpenStreetMap maps it, stored as GeoJSON and drawn as
inline SVG with no map library and no tiles. Relation ids come from Wikidata
(CC0); the geometry is **ODbL 1.0**, which is share-alike and carries a
database right that reaches the whole database its data lands in. So it is
not in `f1.db`: it ships as **`f1-geometry.db`** beside it, which ODbL treats
as a Collective Database rather than a derivative one.
`tools/geometry_overlay.py --apply` merges it into a local copy, and the
website merges it in your browser. See `ATTRIBUTION.md`.

The reason it belongs here rather than anywhere else is that this database can
reject it. A circuit relation is not an ordered ring — its members include the
pit lane — so summing them naively gives, for the first circuit the harvest
tried:

    Monaco, OSM relation 148194
      all 42 member ways                   3.745 km   +12.2%
      excluding role=pit_lane (0.357 km)   3.388 km    +1.5%
      published, already held here         3.337 km

Nothing about 3.745 looks wrong on its own. `length_km` is what says
otherwise. Anything outside 2% is refused rather than stored with a caveat,
and the measurement is re-run in `build.py` from the stored coordinates using
its own copy of the arithmetic — sharing the tool's would check nothing.

Measuring the right length does not make it a lap. The members are unordered,
so whether they form one is a separate question, and the length cannot answer
it: Las Vegas is missing a way and still measures inside 2%. `build.py` walks
the ways end to end when the row is admitted and stores what it found —
`segment_count`, `loose_ends`, `closes` — and `verify.py` re-derives all three
from the geometry on every build.

Of the <!-- fig:centrelines -->25<!-- /fig -->
centrelines, <!-- fig:centrelines_closed -->22<!-- /fig --> stitch into a closed lap. The ones
that do not:

<!-- fig:open_centrelines -->
| Circuit | Loose ends | Ways in the relation |
|---|---|---|
| `las-vegas` | 1 | 81 |
| `monaco` | 4 | 41 |
| `montjuic` | 2 | 31 |
<!-- /fig -->

A join is not "close", it is **identical**: ways in a relation share their
junction nodes, so nearly every way end here sits at 0.000 m from another end,
and the few that do not are metres apart and every one is a real hole. The
check used to allow 30 m, which is wide enough that the Monaco and Montjuïc
holes read as joins — it reported only Las Vegas, and passed two broken traces
for several versions. One metre is above serialisation noise and below the
smallest real gap.

The front end does not draw from it. `/circuits/:id` prints what the build
measured — the relation, the points, the measured length against the published
one, and whether the walk closes — under F1DB's outlines, which are the picture
of a circuit. `web/src/lib/lap.js` still holds a second implementation of
the stitch, and `web/test/units.mjs` holds its metre to the figure `_haversine`
returns here; since AF-23 no page imports it, so it ships in no bundle and that
test is the whole of what exercises it (CR-32).

Geometry attaches to a **layout**, never to a circuit alone, wherever a layout
timeline exists. Monza 1955 is not Monza 2026 and `circuit_layouts` already
keeps them apart. A trace can only ever be the current configuration, so it is
never attached to a layout whose timeline has closed; `verify.py` fails the
build if one is.

## Timing, telemetry and radio

Being blunt about what exists, because most of what people imagine is
available is not — and about what this database may carry, because that is
the tighter limit.

**Formula 1 publishes per-lap data from 2018 and nothing before it.** Lap
times, sector times, speed traps, tyre compound and age, stint boundaries, pit
in/out, track status and race control messages all come off the live timing
API and all start in 2018. There is no lap-by-lap record of the 1988 season in
any retrievable form, and there is no prospect of one.

**Team radio is published as audio, not text.** There are no official
transcripts. F1 puts the clips on the same API, also from 2018.

**Car telemetry — speed, throttle, brake, gear, RPM, DRS — exists from 2018**,
at about 4 Hz plus position at 10 Hz. It is hundreds of megabytes per race
weekend. It does not belong in a SQLite file and it is not in one.

**None of it is offered on terms that let this project pass it on.** The live
timing API is Formula One Management's data; the one other source of race lap
times, Jolpica-F1, is CC BY-NC-SA, and this project publishes under terms that
permit reuse. FOM and its licensees redistribute timing every weekend — the
constraint is the licences available here, not the law. So the split is:

| Table | Covers | In the committed database |
|---|---|---|
| `race_timing` | pole / fastest lap / race time per race | empty — a licence decision, see `known_gaps` |
| `laps` | per-lap timing, sectors, tyres, track status | **empty, and `verify.py` fails if it is not** |
| `stints` | tyre stints | empty, same |
| `race_control_messages` | flags, safety cars, penalties, deleted laps | empty, same |
| `pit_stops` | lap, order and pit-lane time of every stop | <!-- fig:pit_stops -->22,867<!-- /fig --> rows from F1DB (CC BY 4.0); only that source is permitted |
| `team_radio` | clip index and optional transcripts | <!-- fig:notable_radio -->6<!-- /fig --> curated exchanges, quoted from a written source |

`docs/TIMING-ARCHITECTURE.md` is the decision in full. The empty tables are
not an unfinished feature: they are the correct answer until a source
publishes lap times under a licence that permits passing them on, and
`ci.yml` checks the *committed* database for them before every rebuild
because that is the only moment a bad commit is catchable.

For **your own copy**, `tools/fastf1_load.py` reads the live timing API
through FastF1 and fills all of it, 2018 onwards. It is a **separate script,
not part of the build**, because the build is offline and this data is not;
`--results` also fills the finishing order it reads and refuses any race whose
winner is not the one already stored. Car telemetry can be dumped alongside
with `--telemetry-parquet DIR`, which writes Parquet files next to the
database rather than into it. `F1_LOCAL_TIMING=1` tells `verify.py` that the
rows are there on purpose — the load is legitimate, the file is simply not
yours to publish.

```bash
pip install fastf1
python3 tools/fastf1_load.py --years 2018-2026 --results --radio
```

**`build.py` drops and rebuilds `f1.db` from scratch**, so anything the loader
put there is destroyed by the next build. Keep the FastF1 cache — that is the
expensive part — and re-run the loader after a rebuild.

### Notable radio

`team_radio` holds <!-- fig:notable_radio -->6<!-- /fig --> exchanges as text with
`notable = 1`, transcribed from broadcast and each checked against a written
source: Smedley's "Fernando is faster than you", Horner's "This is silly,
Seb", Alonso's "GP2 engine", and the three-way Wolff / Horner / Masi exchange
that decided the 2021 championship. The set is small deliberately — an
exchange only belongs there if the exact words can be cited rather than
remembered, and several famous ones are missing for exactly that reason.

---

## The finishing order

`race_entries` holds **<!-- fig:race_entries -->27,702<!-- /fig --> rows —
every entry of every one of the <!-- fig:races_classified -->1,172<!-- /fig -->
run races**, <!-- fig:races_classified_span -->1950–2026<!-- /fig -->, in the committed
database. Position, grid, laps, retirement cause and points. Alongside it sit
**<!-- fig:qualifying -->27,214<!-- /fig --> qualifying rows** and
**<!-- fig:standings -->34,915<!-- /fig --> championship standings rows**: the
table after every round of every season, and the end-of-season classification
for each, which `v_standings_final` returns once, whichever sources hold it.

### It was a licence, not a harvest

This gap stood for seven versions and `known_gaps` #2 described it as a
licensing decision. That was accurate but incomplete. The rows came from
[Jolpica-F1](https://api.jolpi.ca), whose Ergast lineage is CC BY-**NC**-SA —
a non-commercial clause more restrictive than anything else here — so they
could be loaded onto your copy and never committed.

[F1DB](https://github.com/f1db/f1db) has the same facts under **CC BY 4.0**:
attribution only, no share-alike, no non-commercial clause. It was already a
source in this project, supplying the chassis, engine and entrant registers.
Nothing had to be fetched from anywhere new. The gap was a reading of one
licence, and it closed the moment someone looked at the other.

### What checks it

Four things, all held independently before F1DB was consulted:

1. **The winner of every race.** All were already stored from the Wikipedia
   harvest. A race whose winner disagrees is refused *whole* — never partly
   accepted. None was. The comparison is on **sets**, because a shared drive
   puts two drivers on position 1 and both are winners; taking "the" winner
   made 1956 Argentina and 1957 Britain look like disagreements when both
   sources said the same thing.
2. **The champion and runner-up of every completed season**, with both point
   totals, already in `seasons`. The final standings must reproduce all four,
   every year. They do.
3. **The pole-sitter of every race.** Qualifying position 1 is checked against
   it. The races where the credited pole-sitter was not the fastest qualifier
   — grid penalties and sprint weekends — are, since v2.21, pinned by
   `verify.py` as a convention rather than recorded as disagreements, because
   neither source is wrong about the thing it describes: `pole` says who the
   season record credits, `grid` says where every car started, `qualifying`
   says who was quickest.
4. **Jolpica, still.** `tools/ergast_load.py` no longer writes over anything.
   It loads alongside and records every disagreement. Its first run against
   the committed classification, at v2.15, reported:

```bash
python3 tools/ergast_load.py --from-dump
#   26,082 entries across 1,160 races
#   118 finishing positions where Jolpica disagrees with the stored value
#   - recorded in discrepancies, nothing overwritten
```

Every one was later read against formula1.com (PM-06), on a dump that by
then gave 131 of 26,346. **Most are shared drives:** before 1965 Jolpica can
list a driver in more than one car, this database keeps one row per driver,
and the comparison met the other car. **Where the two order classified cars
differently, formula1.com agrees with F1DB in every race** — the 1983
Brazilian Grand Prix among them, where F1DB and formula1.com both leave second
place vacant after Rosberg was disqualified for a push start, and Jolpica
promotes everyone below. Three were F1DB's own: a car classified at its place
on the grid with no lap completed, which formula1.com does not list. Those
three are `discrepancies` rows on their races, and nothing is overwritten.

### What the results model had to learn

Three things the old two-column model could not say, each found by a check
failing:

- **A result is not always a number.** <!-- fig:dnf -->8,743<!-- /fig -->
  retirements, <!-- fig:dnq -->1,041<!-- /fig --> failures to
  qualify, <!-- fig:dnpq -->338<!-- /fig --> failures to
  *pre*-qualify, <!-- fig:dns -->383<!-- /fig -->
  non-starts, <!-- fig:dsq -->160<!-- /fig --> disqualifications. `position_text` keeps
  the source's own vocabulary; `finish_position` stays a clean integer, NULL
  where there is none. Collapsing them loses the late 1980s entirely.
- **The constructors' championship is contested by a chassis-ENGINE pair.**
  In 1960 that is seven entries for five constructors: Cooper-Climax won it
  with 48 points while Cooper-Maserati and Cooper-Castellotti tied for fifth
  on 3. Keying standings on the constructor alone silently handed Cooper the
  wrong total — 22 seasons looked like source disagreements until
  `standings.engine_id` existed.
- **A championship entry can have points and no position.** Michael
  Schumacher scored 78 in 1997 and was excluded from the classification after
  Jerez. Storing that as position 0 made him sort first, and the check that
  compares `seasons` to the standings reported him as the 1997 champion.

Two genuine errors in the curated data were caught the same way. The 1963
runner-up was recorded as Ginther; he and Graham Hill both finished on 29 and
**Hill takes it on countback**. And Matra's first entry was 1967; the 1966
German Grand Prix classified Formula Two cars alongside the Formula One field
and **Matra entered four of them**, Beltoise finishing eighth.

### Career figures, now derived

With the classification committed, podiums are derived rather than
trusted. <!-- fig:podiums_compared -->7<!-- /fig --> drivers hold an official podium
count and <!-- fig:podiums_match -->1<!-- /fig --> match it exactly; the
others have stood on the podium since their external figure's `stats_as_of`,
and the pairs are in `v_stat_reconciliation`.

`drivers.entries`, `starts` and `career_points` remain stored rather than
derived — see *What it deliberately doesn't have*.


## The confidence model

Your v1 policy was "official sources only, never invent". That's the right
instinct but it caps the database at whatever can be fetched in a session. So
every fact table but one now carries a `confidence` column instead. The one
is `pit_stops`, which holds only F1DB's stops and is checked by
source instead: `verify.py` fails on a row from anywhere else.

| Level | Meaning | Safe to publish? |
|---|---|---|
| `verified` | Checked against fia.com or formula1.com during construction | Yes, with citation |
| `high` | Long-established record, consistently published officially for decades | Yes |
| `reference` | A published secondary record - F1DB for almost all of it, Wikipedia for most of the rest - compared on load with a second source where one is held | Yes, but cite the FIA/F1 archive |
| `medium` | Correct in substance; an exact figure or date may have drifted or moves with the season | Confirm first |
| `unverified` | Placeholder or disputed | No |
| `catalogued` | Not checked by anyone: a photograph filed by Commons editors under a category named for the chassis | No |

Since v2.16 the tier is **traceable**: every row's `source` resolves through
`source_patterns` to a `source_registry` entry, the tables without a `source`
column are covered by `table_provenance`, and anything **authored** for this
project from general knowledge is capped at `medium` because nothing outside
the project constrains it. The build stores that resolution as `source_id` on
every sourced row, so a row's licence is a join to `source_registry`, and
`claims` records, wherever one is named, which source gave the value in a
column that can come from somewhere other than the rest of its row. `checks`
records which rows a second source agreed with, and on which column: the two
publishers a check compared, and the SQL that returns the rows they agreed on.

The tier says what kind of source a row came from, and the build holds it to
that: no row stands above what its source's authority supports
(`AUTHORITY_TIERS` in `data/current.py`), and one that stands below is declared
with the reason (`TIERS_BELOW`). That is of `confidence` alone:
`cars.spec_confidence` uses the same words for how well a car's figures were
read, and is typed. The tier does not say the row was checked. That is
published beside it: on the tables a check compares with a second source,
`cross_checked` names the columns of each row one agreed with, and is NULL
where no agreement is recorded. A row of F1DB's that nothing here checks stays at
`reference` (`PM-16`).
See `docs/DERIVED-CONFIDENCE.md`, and `./f1
licences` for what each source permits.

### On admitting Wikipedia

Wikipedia is admitted for **structured race results only**. Its season tables are
transcribed from FIA classifications and are heavily cross-checked; they are the
right tool for this job. It is *not* admitted for narrative, attribution or
contested claims, where those pages drift and carry unsourced assertions — none
of the history notes in this database come from it.

Nothing was taken on trust. Every harvested row was validated on load against
data already in the database, and that caught three real errors:

- **1982 Brazilian Grand Prix.** The harvest credited Piquet. Piquet finished
  first but he and Rosberg were disqualified for underweight cars, and Prost was
  the classified winner. Confirmed against the race article and corrected — this
  also reconciled Prost to 51 wins and Piquet to 23.
- **1951 French Grand Prix.** The harvest recorded Fangio alone. It was a shared
  drive with Fagioli, who at 53 remains the oldest winner of a championship race.
  Both are now credited.
- **Bill Vukovich.** Recorded with one Indianapolis win; he won in 1953 *and*
  1954. The derived count was right and the hand-entered figure wrong.

It also exposed three category errors in the existing data: Rob Walker Racing's
victories belong to the Cooper and Lotus chassis it entered, not to Walker as a
constructor; and the wins credited to Racing Bulls and Sauber belong to Toro
Rosso, AlphaTauri and BMW Sauber, the names in use at the time. All three are
now recorded correctly with the lineage table carrying the connection.

The v2.2 pole harvest was validated the same way, and harder: **every harvested
row also carried the race winner, which had to equal the winner already stored.**
All matched, which is strong evidence that the pole and fastest-lap values in
those same rows are sound. Reconciling the derived pole counts against the
hand-entered career totals then found two more errors, both in 2012:

- **2012 Spanish Grand Prix.** Recorded Hamilton on pole. Hamilton set the fastest
  qualifying time but was excluded for a fuel infringement, and Pastor Maldonado
  inherited pole. Confirmed and corrected.
- **2012 European Grand Prix.** Recorded Alonso on pole; it was Vettel.

Neither was guesswork. Four independent career totals — Hamilton's 104, Vettel's
57, Alonso's 22 and Maldonado's 1 — reconcile exactly under those two corrections
and under no other combination. Both were then confirmed against the race
articles before being applied.

The v1 rule survives intact: **nothing is promoted to `verified` without an
official source.** `./f1 unverified` lists the rows currently sitting at
`medium` — that's your work queue, and every one of them can be promoted by
fetching the relevant official page and editing the source module.

### Derived figures, and what happens when sources disagree

Because the race records cover every championship race, career wins, poles
and fastest laps are **computed from them**. That makes those three fields
self-consistent by construction, always current, and impossible to drift. A
figure from a named source other than the race records - F1DB's published
career total, a formula1.com driver page, a Wikipedia infobox - is kept in
`wins_external`, `poles_external` and `fastest_laps_external`, each citing
the source that gave it.

The two are compared on every build. Across the
**<!-- fig:drivers_with_external -->233<!-- /fig --> drivers that hold such a
figure — <!-- fig:external_comparisons -->392<!-- /fig -->
comparisons — live differences: <!-- fig:external_differences -->4<!-- /fig -->**,
and `verify.py` fails the build on any that is not declared in
`discrepancies`. Two earlier differences were errors in the external figure,
found the same way and since corrected, which is why they no longer appear:
John Surtees's fastest laps were entered as 11 where his Wikipedia infobox
says 10, matching the race data; George Russell's poles came back as 12 from
a formula1.com fetch that also returned internally inconsistent 2026 figures,
and Wikipedia's infobox independently gave 11, matching the derived count.

Most of those figures were first typed in by hand from reference records
nobody named. Each has since been checked against F1DB's own published
career total, from the release the harvest was read from: where the two
agree the figure cites F1DB, where a current driver has added to the total
since it was typed F1DB's figure replaces it and the typed one is kept in
`discrepancies`, and where F1DB differs
otherwise a second named source is read and the disagreement is kept open
in `discrepancies`. The two figures no named source gives were removed,
and `known_gaps` says so.

**Where two sources disagree and neither can be checked against an official
source, the disagreement is itself the fact worth storing.** `discrepancies`
holds <!-- fig:discrepancies -->233<!-- /fig -->
rows: <!-- fig:discrepancies_open -->116<!-- /fig -->
open, <!-- fig:discrepancies_explained -->31<!-- /fig --> explained — an external
figure older than the race it lacks, a championship total net of the scores
the best-results rule dropped, an entry or a car a source counts that the race
records hold no row for, an exclusion that explains a driver missing from a
session sheet, a record a list counts by another rule, a driver who raced on
two countries' licences, or two readings of a career span that are each right
about something — and the rest resolved — corrected,
withdrawn or not corroborated — with the outcome on the row. Each open one is
shown on the page of the driver, team or race it is about. `./f1 gaps` prints
them.

As a further guard, `verify.py` asserts a fixed set of headline career records
against their known official figures — Hamilton 106/104/69, Schumacher
91/68/77, Senna 41/65/19, Fangio 24/29/23 among them — and fails if one moves.

---

## What it deliberately doesn't have

Being straight about the gaps, because a database that hides them is worse than
one that doesn't:

These are also in the database, as the `known_gaps` table — so they can be
queried, not just read here. `./f1 gaps` prints them with the fix for each.

- **Entries, starts and career points per driver.** Wins, poles, fastest laps
  and podiums are derived from the race records and reconciled against the
  official figures. These three are still stored: an "entry" is not the same
  as a `race_entries` row once practice-only and withdrawn entries are
  counted, and points need every season's scoring system applied, including
  the best-N rules that ran until 1990.
- **What a photograph shows.** <!-- fig:images -->621<!-- /fig --> cars carry
  a photograph from Wikimedia Commons with its licence and photographer. The
  *article* is well constrained; what the picture depicts is not, and there is
  no second source to disagree with it. This is the only part of the database
  with no cross-check available at all. A
  further <!-- fig:images_catalogued -->122<!-- /fig --> chassis with no article have
  one only from a Commons category, held a rung lower at `catalogued`, and
  shown, marked so, only where the file's own name names the chassis.
  `./f1 images` lists
  the <!-- fig:images_unnamed -->341<!-- /fig --> whose file name does not even
  name the car. The <!-- fig:races_with_images -->514<!-- /fig --> races with
  photographs of their own have them because a Commons editor filed them
  under the race's category, also at `catalogued`; that one was taken at
  the race is the editor's word, narrowed by the file's name and checked by
  nothing.
- **Historic circuit geometry.** Centrelines are traced from OpenStreetMap,
  which maps what is on the ground. Spa's 14.1 km road course and Monza's
  banking are unmapped and unmappable; Wikidata's own historic-layout
  entities carry a length and a date range but no coordinates.
- **Lap times, sector times, tyre stints, race control messages.** Held empty
  by licence, not by omission — see *Timing, telemetry and radio* and
  `docs/TIMING-ARCHITECTURE.md`. Grid positions, retirements and qualifying,
  which an earlier version of this list said were absent, have been held for
  every run race since v2.15.
- **Circuit configuration for most
  venues.** <!-- fig:layout_circuits -->23<!-- /fig --> circuits have a complete
  configuration timeline. Everywhere else a race carries the circuit's current
  length and corner count, which for Montreal or Monaco is not what was
  raced. `v_race_venues.figures` labels every row `as raced` or `current
  layout`, so the fallback is visible rather than silently wrong.
- **A past season's entry list, seat by seat.** Before the
  season in progress, <!-- fig:current_entries_year -->2026<!-- /fig -->, `season_entries` is
  F1DB's entry lists, which name each entrant's drivers and the rounds each
  entered and nothing more per driver: no number, no race-or-substitute role,
  and no car of the driver's own. The car is the entrant's, in
  `season_entrants`, and where a team ran two designs F1DB does not say who
  drove which; `race_entries` resolves that round by round where it can.
- **Most cars, as designs.** `cars` holds <!-- fig:cars -->29<!-- /fig -->
  landmark chassis, not the several hundred that have started a Grand Prix,
  and <!-- fig:entries_with_car -->2,138<!-- /fig -->
  of <!-- fig:race_entries -->27,702<!-- /fig --> race entries reach one. The
  `chassis` register covers the rest at the level of the entry list, and the
  schema says which entries are unlinked rather than guessing.
- **Lap-by-lap anything before 2018.** Not a gap that can be filled — it was
  never recorded in a form anyone can retrieve. See *Timing, telemetry and
  radio* above.

The `known_gaps` table holds <!-- fig:known_gaps -->27<!-- /fig --> entries,
of which <!-- fig:known_gaps_open -->20<!-- /fig --> are open gaps — the figure
the site's homepage and `/data` state, counted from the same `v_open_gaps`
view. The rest are either closed, and kept so the closure is on record, or
positions: a deliberate absence rather than a gap, such as the race timing
nobody publishes under a licence that permits passing it on, or the 2021
Belgian Grand Prix's fastest lap, which
does not exist because none was set. `./f1 gaps` prints them all with the fix
for each.

---

## Staying current

The results, qualifying, standings, pit stops and sprint classifications come
from [F1DB](https://github.com/f1db/f1db), and `harvest/*.txt` is a **snapshot**
of it rather than a live feed. Until the snapshot is refreshed the database
still describes the world as it was when somebody last ran the fetch tool — a
race that has been run keeps showing as scheduled.

Refreshing it by hand:

```bash
pip install pyyaml                 # the fetch tool needs it; the build does not
python3 tools/f1db_fetch.py        # rewrites harvest/ from the current F1DB
$EDITOR build.py                   # date BUILT today, if the harvest moved
python3 build.py && python3 verify.py
python3 tools/refresh_log.py       # records what moved, for /changes and the feed
```

`.github/workflows/refresh.yml` does exactly that every day at 06:00 UTC,
and every three hours from a race weekend's first practice session until
three days after the race. It lands the result **only if every check still
passes**, by a pull request that merges itself once CI's required checks
pass - never by a push to `main`. A refresh that
breaks a cross-check is thrown away rather than committed, so an unattended
job can never replace a good database with a broken one. It can also be run
by hand from the Actions tab for a race that lands out of step with the
schedule.

`docs/UPSTREAM.md` records what depends on F1DB, table by table, and what
happens if it stops, changes shape or changes licence.

Two things do not arrive with a refresh. Pole position and fastest lap are
separate harvests, so a race that has just been run appears with its full
finishing order and neither of those until those harvests catch up; F1DB
fills the vacancy and only the vacancy, and `verify.py` warns about any
affected rounds by name rather than failing. And the calendar status is no
longer hand-authored: `build.py` promotes a round to `completed` when a
classification exists for it, in that direction only, because a missing
result is far more often an un-harvested race than a race that did not happen.

## Verification

`python3 verify.py` runs every check and prints the live count; nothing else
states one. What it checks, in outline: referential integrity across every
foreign-key relationship; every completed season, <!-- fig:completed_season_span -->1950–2025<!-- /fig -->,
with a champion; constructors' champions only from 1958; driver and
constructor title counts cross-tabulated against the seasons table (and
`title_years` strings checked year by year against it); margins recomputed;
standings positions contiguous and points monotonic; driver and constructor
points totals reconciled against each other; race-winner tallies summed
against round counts; the current grid checked for unique car numbers; and
timeline sanity — nobody dying before they were born, no career running
backwards, nobody starting a Grand Prix aged 15.

The race harvest adds its own layer: race count per season reconciled against
the independently recorded round count for
all <!-- fig:seasons -->78<!-- /fig --> seasons; rounds contiguous with no
duplicates; every winner and constructor resolving to a known id; the only
constructor-less races being the <!-- fig:indy -->11<!-- /fig --> Indianapolis
500s; and — the strongest check in the file — **every driver and constructor
win total in the database equal to the number of races they are actually
recorded as winning.** That check is what caught all three data errors listed
above.

Poles and fastest laps get the same discipline: a pole recorded for every run
race; the only race without a fastest lap being the one where none was set;
every credit resolving to both a driver and a race; no driver credited twice
for the same race; shared fastest laps recorded as shared; every driver's
wins, poles and fastest laps equalling the race records exactly; no
external-vs-derived difference that is not declared; and the headline career
records asserted against their known official figures.

The full classification, the registers, the chassis linkage, the images, the
geometry and the licence position each have a section of their own;
`python3 verify.py --list` names them, and `--only` runs one while you work on
it. The last section checks this file: every figure above is recomputed from
the database and the build fails if the text disagrees.
