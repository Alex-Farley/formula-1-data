#!/usr/bin/env python3
"""
Every number the documents in DOCUMENTS state about the CURRENT database,
computed from it: README.md, and docs/COMMERCIAL-READINESS.md, the licence
statement (PM-31).

The README said 39 tables, 34 views and about 8,400 rows against an actual
46, 39 and 119,265, and that qualifying was "not held at all" while 26,997
rows of it were. Nothing checked the prose, so it stayed wrong through seven
releases while `meta.coverage_note` two files over was derived on every build
and compared whole by verify.py. This gives the README the same discipline;
the licence statement got it after its class table said 539 facts-only rows
against 552 held.

A figure is a name and one expression. A document marks where each one lands:

    <!-- fig:tables -->46<!-- /fig -->

    python3 tools/readme_figures.py            print every figure and its value
    python3 tools/readme_figures.py --check    exit 1 where a document disagrees
    python3 tools/readme_figures.py --write    rewrite the spans in place

`make all` runs --write after the build; verify.py runs the check on every
run, so a data change that moves a count fails CI until the README is
regenerated. A figure that is not in FIGURES is in no document: prose that
cannot be derived from f1.db, f1-geometry.db or the code is deleted rather
than left to drift.

Numbers are formatted the way the README already writes them - thousands
separated with a comma, percentages as a whole number. Nothing here writes to
a database.
"""
import csv
import os
import re
import sqlite3
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "f1.db")
GEOMETRY_DB = os.path.join(ROOT, "f1-geometry.db")
README = os.path.join(ROOT, "README.md")
# Every document whose figures are spans this tool writes and verify.py
# checks. docs/COMMERCIAL-READINESS.md typed its class table and per-table
# breakdown by hand and drifted, 539 stated against 552 held (PM-31).
# ATTRIBUTION.md joined them with PM-47: it sizes the columns offered
# under CC BY 4.0, and a licence document is the last place a figure should be
# left to drift.
DOCUMENTS = (README, os.path.join(ROOT, "docs", "COMMERCIAL-READINESS.md"),
             os.path.join(ROOT, "ATTRIBUTION.md"))
# Documents holding a PHRASES figure and no span, which --write and --check
# read beside DOCUMENTS (AF-149): LICENSE-DATA states the Copernicus credit's
# year. It is not in DOCUMENTS because that list is also what a refresh may
# rewrite the spans of (.github/scripts/refresh_tree.py), and no refresh
# moves this figure; verify.py checks the credit in it word for word.
PLAIN = (os.path.join(ROOT, "LICENSE-DATA"),)

# <!-- fig:name -->value<!-- /fig -->. The value may run over a line break -
# the centreline table is one figure - so DOTALL, and non-greedy so two spans
# on a line stay two spans. A span never opens a line of prose: CommonMark
# would read that line as an HTML block and cut it out of its paragraph
# (tests/test_conventions.py, NoLineOpensOnAFigureSpan).
SPAN = re.compile(r"<!-- fig:([a-z0-9_]+) -->(.*?)<!-- /fig -->", re.DOTALL)

# A figure inside wording a licence fixes, found by the words around it
# rather than by a span: LICENSE-DATA is plain text, served as it is and
# quoted into the Parquet bundle's notice, where a marker would be read as
# words, and the credit is quoted whole, which a marker inside it would
# break. Name -> a pattern matching the figure alone. stated() reads these
# and render() rewrites them as it does the spans.
PHRASES = {
    # The year the Copernicus licence's credit for modified information
    # names: the harvest's, which build.py reads off the file's date into
    # meta.copernicus_credit (AF-149, ruled on #1200).
    "copernicus_year": re.compile(
        r"(?<=Contains modified Copernicus Climate Change Service information )\d{4}(?=\.)"),
}


def _folded(text):
    """A name with its diacritics taken off, so São and Sao compare equal."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def n(value):
    return f"{value:,}"


def pct(part, whole):
    return f"{round(100 * part / whole)}%"


class Figures:
    """One method per figure, in README order. `con` has the geometry table
    reachable as `self.geo`, whether merged into f1.db or attached."""

    def __init__(self, con, geo="circuit_geometry"):
        self.con = con
        self.geo = geo

    def one(self, sql, *args):
        return self.con.execute(sql, args).fetchone()[0]

    def count(self, table, where=""):
        return self.one(f"SELECT COUNT(*) FROM {table}" + (f" WHERE {where}" if where else ""))

    def meta(self, key):
        return self.one("SELECT value FROM meta WHERE key = ?", key)

    # -- the header and the footer of the quick start --------------------------

    def version(self):
        return self.meta("version")

    def built(self):
        return self.meta("built")

    def verified_on(self):
        return self.meta("verification_date")

    def f1db_version(self):
        # The register's own header line, written by tools/f1db_fetch.py; the
        # build reads the same file, so this is what the database was built from.
        with open(os.path.join(ROOT, "harvest", "chassis.txt"), encoding="utf-8") as f:
            for line in f:
                m = re.search(r"F1DB (v[\d.]+)", line)
                if m:
                    return m.group(1)
                if not line.startswith("#"):
                    break
        raise SystemExit("harvest/chassis.txt does not name the F1DB version it came from")

    # -- Files ----------------------------------------------------------------

    def tables(self):
        return n(self.one("""SELECT COUNT(*) FROM sqlite_master
                             WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"""))

    def views(self):
        return n(self.one("SELECT COUNT(*) FROM sqlite_master WHERE type = 'view'"))

    def rows(self):
        names = [r[0] for r in self.con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
        return n(sum(self.count(t) for t in names))

    def stages(self):
        sys.path.insert(0, ROOT)
        import build  # noqa: E402 - the schedule is the source of this number
        return n(len(build.STAGES))

    # -- Identifiers ------------------------------------------------------------

    def _id_policy(self):
        """(every surrogate-id table, the stable ones, table -> natural key),
        all of it read out of the database: the tables off the schema, the
        policy off `meta`. Nothing here restates the declaration in
        data/current.py — verify.py is what holds those two together."""
        sys.path.insert(0, ROOT)
        import build  # noqa: E402 - the schema is what says which ids are surrogates
        # An empty meta value splits to [""], not to []: without these guards
        # a policy with nothing stable would render as one table rather than
        # none, and the keys branch would raise instead. Two halves of the same
        # figure failing in opposite directions is how a wrong number ships.
        published = self.meta("id_stability_stable")
        stable = set(published.split(", ")) if published else set()
        keys = {}
        for part in (self.meta("id_stability_keys") or "").split("; "):
            if not part:
                continue
            table, columns = part.split("(", 1)
            keys[table] = columns.rstrip(")")
        return sorted(build.surrogate_id_tables(self.con)), stable, keys

    def stable_id_tables(self):
        return n(len(self._id_policy()[1]))

    def id_keys(self):
        # A whole table, header included, so the span can sit on lines of its
        # own: an HTML comment on the same line as a table row is where GitHub
        # stops rendering the table.
        #
        # A key column that holds NULL is marked `?`: SQLite's `=` is not
        # null-safe, so a reader joining `standings` on `=` silently loses
        # every drivers' row. The build puts the mark in meta (DA-53) and
        # verify.py holds it to the rows, so it is not worked out again here.
        tables, stable, keys = self._id_policy()

        rows = [f"| `{t}` | {'stable' if t in stable else 'unstable'} | "
                f"{f'`({keys[t]})`' if t in keys else '—'} |"
                for t in tables]
        return "\n".join(["", "| Table | `id` | Natural key |", "|---|---|---|"]
                          + rows) + "\n"

    # -- What's in it -----------------------------------------------------------

    def seasons(self):
        return n(self.count("seasons"))

    def season_span(self):
        lo, hi = self.con.execute("SELECT MIN(year), MAX(year) FROM seasons").fetchone()
        return f"{lo}–{hi}"

    def completed_season_span(self):
        # The seasons verify.py holds to a champion: every one before the
        # season being run, which is the latest with a round completed. Not
        # season_span, which runs on to the season the register holds ahead
        # of any race of it (WK-30).
        lo, hi = self.con.execute("""SELECT MIN(year), MAX(year) FROM seasons
            WHERE year < (SELECT MAX(year) FROM races WHERE status = 'completed')""").fetchone()
        return f"{lo}–{hi}"

    def races(self):
        return n(self.count("races"))

    def races_run(self):
        return n(self.count("races", "status = 'completed'"))

    def first_race(self):
        y, name = self.con.execute(
            "SELECT year, name_used FROM races ORDER BY year, round LIMIT 1").fetchone()
        return f"{y} {name}"

    def last_race(self):
        y, name = self.con.execute("""SELECT year, name_used FROM races
            WHERE status = 'completed' ORDER BY year DESC, round DESC LIMIT 1""").fetchone()
        return f"{y} {name}"

    def races_without_fastest_lap(self):
        return n(self.one("""SELECT COUNT(*) FROM races r WHERE status = 'completed'
            AND NOT EXISTS (SELECT 1 FROM race_entries e
                            WHERE e.race_id = r.id AND e.fastest_lap = 1)"""))

    def indy(self):
        return n(self.count("races", "gp_id LIKE '%indianapolis%'"))

    def drivers(self):
        return n(self.count("drivers"))

    def practice(self):
        return n(self.count("practice"))

    def practice_weekends(self):
        return n(self.one("SELECT COUNT(DISTINCT race_id) FROM practice"))

    def sprint_qualifying(self):
        return n(self.count("sprint_qualifying"))

    def drivers_practice_only(self):
        return n(self.count("drivers", "practice_only = 1"))

    def constructors(self):
        return n(self.count("constructors"))

    def lineage_chains(self):
        return n(self.one("SELECT COUNT(DISTINCT chain_id) FROM constructor_lineage"))

    def circuits(self):
        return n(self.count("circuits"))

    def circuits_raced(self):
        return n(self.one("SELECT COUNT(DISTINCT circuit_id) FROM races"))

    def layout_circuits(self):
        return n(self.one("SELECT COUNT(DISTINCT circuit_id) FROM circuit_layouts WHERE by_year = 1"))

    def circuit_outlines(self):
        return n(self.count("circuit_outlines"))

    def outline_circuits(self):
        return n(self.one("SELECT COUNT(DISTINCT circuit_id) FROM circuit_outlines"))

    def outline_races(self):
        # Races run that F1DB gives a layout: ATTRIBUTION.md says "the layout
        # each race ran", which a round still to come has not.
        return n(self.count("races", "f1db_layout_id IS NOT NULL "
                                     "AND status = 'completed'"))

    def cars(self):
        return n(self.count("cars"))

    def chassis(self):
        return n(self.count("chassis"))

    def engines(self):
        return n(self.count("engines"))

    def season_entrants(self):
        return n(self.count("season_entrants"))

    def driver_relations(self):
        return n(self.count("driver_relations"))

    def regulation_changes(self):
        return n(self.count("regulation_changes"))

    def innovations(self):
        return n(self.count("technical_innovations"))

    def engine_eras(self):
        return n(self.count("engine_eras"))

    def safety_milestones(self):
        return n(self.count("safety_milestones"))

    def eras(self):
        return n(self.count("eras"))

    def points_systems(self):
        return n(self.count("points_systems"))

    def qualifying_formats(self):
        return n(self.count("qualifying_formats"))

    def personnel(self):
        return n(self.count("personnel"))

    def records(self):
        return n(self.count("records"))

    def glossary(self):
        return n(self.count("glossary"))

    def governance(self):
        return n(self.count("governance"))

    def race_entries(self):
        return n(self.count("race_entries"))

    def qualifying(self):
        return n(self.count("qualifying"))

    def standings(self):
        return n(self.count("standings"))

    def sprint_results(self):
        return n(self.count("sprint_results"))

    def sprint_races(self):
        return n(self.one("SELECT COUNT(DISTINCT race_id) FROM sprint_results"))

    def pit_stops(self):
        return n(self.count("pit_stops"))

    def classification_rows(self):
        # The four tables ATTRIBUTION.md says the CC BY classification ships
        # as, each counted whole and summed.
        return n(sum(self.count(t) for t in
                     ("race_entries", "qualifying", "standings", "pit_stops")))

    # season_entries holds two kinds of list (PM-10): the season in
    # progress's, as declared, and F1DB's for every season before it. The
    # documents describe them apart, so each is counted apart.
    _CURRENT = "(SELECT CAST(value AS INTEGER) FROM meta WHERE key = 'current_season')"

    def current_entries(self):
        return n(self.count("season_entries", f"year = {self._CURRENT}"))

    def current_entries_year(self):
        return str(self.one(f"SELECT {self._CURRENT}"))

    def past_entries(self):
        return n(self.count("season_entries", f"year < {self._CURRENT}"))

    def past_entries_span(self):
        lo, hi = self.con.execute(
            f"SELECT MIN(year), MAX(year) FROM season_entries WHERE year < {self._CURRENT}"
        ).fetchone()
        return str(lo) if lo == hi else f"{lo}–{hi}"

    # -- Structure -------------------------------------------------------------

    def grands_prix(self):
        return n(self.count("grands_prix"))

    def race_name_strings(self):
        return n(self.one("SELECT COUNT(DISTINCT name_used) FROM races"))

    # -- Venues ----------------------------------------------------------------

    def as_raced(self):
        return n(self.count("v_race_venues", "figures = 'as raced'"))

    def as_raced_pct(self):
        return pct(self.count("v_race_venues", "figures = 'as raced'"), self.count("races"))

    # -- Cars and chassis -------------------------------------------------------

    def chassis_with_spec(self):
        return n(self.count("chassis", "spec_source IS NOT NULL"))

    def chassis_published_wins(self):
        return n(self.count("chassis", "published_wins IS NOT NULL"))

    def chassis_wins_match(self):
        return n(self.count("chassis", "published_wins IS NOT NULL AND wins = published_wins"))

    def chassis_wins_exceed(self):
        return n(self.count("chassis", "published_wins IS NOT NULL AND wins > published_wins"))

    def cars_checked(self):
        return n(self._car_linkage()[0])

    def cars_fully_linked(self):
        return n(self._car_linkage()[1])

    def _car_linkage(self):
        # The same terms verify.py applies: a car is fully linked when every
        # season it raced is corroborated by the entry lists, and only then
        # must its derived wins EQUAL the published figure.
        sys.path.insert(0, ROOT)
        from data import cars as CR
        corroborated = {(r[0], r[1]) for r in self.con.execute(
            "SELECT car_id, year FROM car_seasons WHERE corroborated = 1")}
        checked = complete = 0
        for cid, (ew, _ep) in CR.EXPECTED.items():
            row = self.con.execute("SELECT from_year, to_year FROM cars WHERE id = ?",
                                   (cid,)).fetchone()
            if row is None or ew is None:
                continue
            checked += 1
            if CR.seasons_complete(cid, row[0], row[1], corroborated):
                complete += 1
        return checked, complete

    def races_with_winning_chassis(self):
        return n(self.one("""SELECT COUNT(DISTINCT race_id) FROM race_entries
                             WHERE finish_position = 1 AND chassis_id IS NOT NULL"""))

    def _linked_in_decade(self, decade):
        linked, total = self.con.execute("""
            SELECT SUM(e.chassis_id IS NOT NULL), COUNT(*)
            FROM race_entries e JOIN races r ON r.id = e.race_id
            WHERE r.year / 10 * 10 = ?""", (decade,)).fetchone()
        return pct(linked, total)

    def linked_1950s(self):
        return self._linked_in_decade(1950)

    def linked_1960s(self):
        return self._linked_in_decade(1960)

    def linked_1970s(self):
        return self._linked_in_decade(1970)

    def linked_1980s(self):
        return self._linked_in_decade(1980)

    def linked_1990s(self):
        return self._linked_in_decade(1990)

    def linked_2000s(self):
        return self._linked_in_decade(2000)

    def linked_2010s(self):
        return self._linked_in_decade(2010)

    def linked_2020s(self):
        return self._linked_in_decade(2020)

    def ambiguous_seasons(self):
        return n(self.count("v_ambiguous_seasons"))

    def poles(self):
        return n(self.one("SELECT COUNT(DISTINCT race_id) FROM race_entries WHERE pole = 1"))

    def poles_without_constructor(self):
        return n(self.count("race_entries", "pole = 1 AND constructor_id IS NULL"))

    def entries_with_car(self):
        return n(self.count("race_entries", "car_id IS NOT NULL"))

    # -- Illustration -------------------------------------------------------------

    # The article route. The category route (AF-42) is counted on its own:
    # its rows make a weaker claim and the README says so separately.
    def images(self):
        return n(self.count("article_images", "route = 'article'"))

    def image_licences(self):
        return n(self.one("SELECT COUNT(DISTINCT licence) FROM article_images "
                          "WHERE route = 'article'"))

    def images_named(self):
        return n(self.count("article_images",
                            "route = 'article' AND name_matches = 1"))

    def images_unnamed(self):
        return n(self.count("article_images",
                            "route = 'article' AND name_matches = 0"))

    # What a model made of the unnamed ones (PM-07).
    def images_looked(self):
        return n(self.count("image_looks"))

    def images_no_car(self):
        return n(self.count("image_looks", "verdict = 'no_car'"))

    def images_cannot_tell(self):
        return n(self.count("image_looks", "verdict = 'cannot_tell'"))

    def images_catalogued(self):
        return n(self.count("article_images", "route = 'category'"))

    # The circuit route (VD-61), and the mapping it reads.
    def images_circuit(self):
        return n(self.count("article_images", "route = 'circuit'"))

    # The circuit gallery (AF-97): several photographs a circuit, so two counts.
    def images_gallery(self):
        return n(self.count("article_images", "route = 'circuit_gallery'"))

    def circuits_with_gallery(self):
        return n(self.one("SELECT COUNT(DISTINCT circuit_id) FROM article_images "
                          "WHERE route = 'circuit_gallery'"))

    # The race route (PD-64): several photographs a race, so two counts.
    def images_race(self):
        return n(self.count("article_images", "route = 'race'"))

    def races_with_images(self):
        return n(self.one("SELECT COUNT(DISTINCT race_id) FROM article_images "
                          "WHERE route = 'race'"))

    # The driver route (PD-18): one portrait a driver.
    def images_driver(self):
        return n(self.count("article_images", "route = 'driver'"))

    def circuits_with_article(self):
        return n(self.count("circuits", "article IS NOT NULL"))

    def chassis_without_article(self):
        return n(self.count("chassis", "article IS NULL"))

    def centrelines(self):
        return n(self.count(self.geo))

    def centrelines_closed(self):
        return n(self.count(self.geo, "closes = 1"))

    def open_centrelines(self):
        # A whole table, header included, so the span can sit on lines of its
        # own: an HTML comment on the same line as a table row is where GitHub
        # stops rendering the table.
        rows = self.con.execute(f"""SELECT circuit_id, loose_ends, segment_count
            FROM {self.geo} WHERE closes = 0 ORDER BY circuit_id""").fetchall()
        return "\n".join(["", "| Circuit | Loose ends | Ways in the relation |", "|---|---|---|"]
                         + [f"| `{cid}` | {le} | {seg} |" for cid, le, seg in rows]) + "\n"

    # -- Timing -------------------------------------------------------------------

    def notable_radio(self):
        return n(self.count("team_radio", "notable = 1"))

    # -- The finishing order --------------------------------------------------------

    def races_classified(self):
        return n(self.one("""SELECT COUNT(DISTINCT race_id) FROM race_entries
                             WHERE finish_position IS NOT NULL"""))

    def races_classified_span(self):
        # The years of the races races_classified counts, so the sentence that
        # states both is of one set of races. Not season_span: the seasons
        # table holds a season before any race of it is run (WK-29).
        lo, hi = self.con.execute("""SELECT MIN(r.year), MAX(r.year) FROM races r
            WHERE EXISTS (SELECT 1 FROM race_entries e
                          WHERE e.race_id = r.id AND e.finish_position IS NOT NULL)""").fetchone()
        return f"{lo}–{hi}"

    def qualifying_span(self):
        # The years of the races the qualifying rows are of, for the span
        # ATTRIBUTION.md states beside the qualifying figure (WK-31).
        lo, hi = self.con.execute("""SELECT MIN(r.year), MAX(r.year) FROM races r
            WHERE EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = r.id)""").fetchone()
        return f"{lo}–{hi}"

    def drivers_verified(self):
        return n(self.count("drivers", "confidence = 'verified'"))

    def podiums_compared(self):
        return n(self.count("drivers", "podiums_external IS NOT NULL"))

    def podiums_match(self):
        return n(self.count("drivers", "podiums_external IS NOT NULL AND podiums = podiums_external"))

    def _status(self, text):
        return n(self.one("SELECT COUNT(*) FROM race_entries WHERE position_text = ?", text))

    def dnf(self):
        return self._status("DNF")

    def dnq(self):
        return self._status("DNQ")

    def dnpq(self):
        return self._status("DNPQ")

    def dns(self):
        return self._status("DNS")

    def dsq(self):
        return self._status("DSQ")

    # -- The confidence model -------------------------------------------------------

    def drivers_with_external(self):
        return n(self.count("drivers", """wins_external IS NOT NULL OR poles_external IS NOT NULL
                                          OR fastest_laps_external IS NOT NULL"""))

    def external_comparisons(self):
        return n(self.one("""SELECT SUM((wins_external IS NOT NULL) + (poles_external IS NOT NULL)
                                        + (fastest_laps_external IS NOT NULL)) FROM drivers"""))

    def external_differences(self):
        return n(self.count("drivers", """
            (wins_external IS NOT NULL AND wins != wins_external)
            OR (poles_external IS NOT NULL AND poles != poles_external)
            OR (fastest_laps_external IS NOT NULL AND fastest_laps != fastest_laps_external)"""))

    def discrepancies(self):
        return n(self.count("discrepancies"))

    def discrepancies_open(self):
        return n(self.count("discrepancies", "status = 'open'"))

    def discrepancies_explained(self):
        return n(self.count("discrepancies", "status = 'explained'"))

    # -- What it deliberately doesn't have ----------------------------------------------

    def known_gaps(self):
        return n(self.count("known_gaps"))

    def known_gaps_open(self):
        # The same view the homepage and /data count, so the three agree.
        return n(self.count("v_open_gaps"))

    # -- docs/COMMERCIAL-READINESS.md: the licence position, counted -------
    def _licence_tally(self):
        """(class -> rows, domain -> rows, (table, domain) -> facts-only rows,
        (table, domain) -> rows of every class) over every sourced row,
        resolving each source URL to a registry domain the way `./f1
        licences` does; source_registry's own rows are not citations."""
        if hasattr(self, "_tally"):
            return self._tally
        classes = {}
        for domains, cls in self.con.execute("""SELECT domains, redistributable
                FROM source_registry WHERE domains IS NOT NULL ORDER BY priority"""):
            for d in (x.strip() for x in domains.split(",")):
                if d:
                    classes.setdefault(d, cls)

        def klass(value):
            # An archived page is its publisher's, as verify.py reads it.
            text = re.sub(r"^https?://web\.archive\.org/web/\d{14}/(?=https?://)",
                          "", str(value).strip())
            m = re.match(r"https?://([^/]+)", text)
            key = (m.group(1) if m else text).lower()
            if key in classes:
                return key
            return next((d for d in classes if key.endswith("." + d)), None)

        by_class, by_domain, by_table, by_table_domain = {}, {}, {}, {}
        for (t,) in self.con.execute("""SELECT name FROM sqlite_master WHERE type='table'
                AND name <> 'source_registry' ORDER BY name"""):
            cols = [x[1] for x in self.con.execute(f'PRAGMA table_info("{t}")')]
            if "source" not in cols:
                continue
            for value, k in self.con.execute(f'SELECT source, COUNT(*) FROM "{t}" WHERE '
                                             "source IS NOT NULL AND TRIM(source) <> '' "
                                             "GROUP BY source"):
                d = klass(value)
                cls = classes.get(d, "UNCLASSIFIED")
                by_class[cls] = by_class.get(cls, 0) + k
                by_domain[d] = by_domain.get(d, 0) + k
                by_table_domain[(t, d)] = by_table_domain.get((t, d), 0) + k
                if cls == "facts-only":
                    by_table[(t, d)] = by_table.get((t, d), 0) + k
        self._tally = (by_class, by_domain, by_table, by_table_domain)
        return self._tally

    def sourced_rows(self):
        return n(sum(self._licence_tally()[0].values()))

    def yes_rows(self):
        return n(self._licence_tally()[0].get("yes", 0))

    def yes_share(self):
        by_class = self._licence_tally()[0]
        return f"{100.0 * by_class.get('yes', 0) / sum(by_class.values()):.1f}%"

    def facts_only_rows(self):
        return n(self._licence_tally()[0].get("facts-only", 0))

    def facts_only_share(self):
        by_class = self._licence_tally()[0]
        return f"{100.0 * by_class.get('facts-only', 0) / sum(by_class.values()):.1f}%"

    def no_rows(self):
        return n(self._licence_tally()[0].get("no", 0))

    def facts_only_formula1(self):
        return n(self._licence_tally()[1].get("formula1.com", 0))

    def facts_only_fia(self):
        return n(self._licence_tally()[1].get("fia.com", 0))

    # The tables the licence statement itemises, one fo_ figure each. The
    # writer refuses a facts-only row in any other table: the statement
    # claims every such row was read, and a figure that rewrote itself to
    # cover an unread table would assert that on nobody's behalf.
    ITEMISED = ("drivers", "circuits", "seasons", "standings", "constructors",
                "races", "race_entries", "regulation_changes", "regulation_limits",
                "qualifying_formats", "tie_breaks", "sessions", "claims",
                "season_entries")

    def facts_only_tables(self):
        held = {t for t, _ in self._licence_tally()[2]}
        extra = sorted(held - set(self.ITEMISED))
        if extra:
            raise SystemExit(
                f"facts-only rows in {', '.join(extra)}, which "
                f"docs/COMMERCIAL-READINESS.md does not itemise: read the rows, "
                f"add a line to the breakdown and an fo_ figure to Figures.ITEMISED "
                f"before writing the figures")
        return n(len(held))

    def fo_current_season_rows(self):
        # races + race_entries + standings for the seasons formula1.com is
        # read for - 2025-26, plus the races of any calendar announced and
        # not yet run - the rows that look redundant beside F1DB and are not.
        return n(sum(int(self._fo(t).replace(",", "")) for t in ("races", "race_entries", "standings")))

    def no_share(self):
        by_class = self._licence_tally()[0]
        return f"{100.0 * by_class.get('no', 0) / sum(by_class.values()):.1f}%"

    def _fo(self, table):
        return n(sum(k for (t, _), k in self._licence_tally()[2].items() if t == table))

    # -- the project's own writing (PM-47) -------------------------------------
    #
    # The columns LICENSE-DATA offers under CC BY 4.0, sized from the database
    # rather than typed: a gap added or an assessment rewritten moves these,
    # and a licence document stating a size nobody recomputes is the drift
    # PM-31 caught in the class table. The list of columns comes from the
    # grant the database itself publishes, so a figure here cannot size a
    # column the licence does not cover.
    def _prose_chars(self, name):
        granted = self.meta("project_prose_columns").split(", ")
        if name not in granted:
            raise SystemExit(
                f"{name} is sized in ATTRIBUTION.md and is not in "
                f"meta.project_prose_columns ({', '.join(granted)}): the "
                f"licence statement and PROJECT_PROSE_COLUMNS have diverged")
        table, _, column = name.partition(".")
        return self.one(f'SELECT COALESCE(SUM(LENGTH("{column}")), 0) '
                        f'FROM "{table}"')

    def prose_assessment(self):      return n(self._prose_chars("discrepancies.assessment"))
    def prose_gap_reader(self):      return n(self._prose_chars("known_gaps.reader"))
    def prose_gap_description(self): return n(self._prose_chars("known_gaps.description"))
    def prose_gap_resolution(self):  return n(self._prose_chars("known_gaps.resolution"))
    def prose_gap_area(self):        return n(self._prose_chars("known_gaps.area"))

    def prose_kb(self):
        granted = self.meta("project_prose_columns").split(", ")
        return f"{round(sum(self._prose_chars(c) for c in granted) / 1024)} KB"

    def _authored(self):
        # The tables table_provenance gives the authored source, which is
        # what the credit span on ATTRIBUTION.md's authored row names.
        return [t for (t,) in self.con.execute(
            "SELECT p.tbl FROM table_provenance p JOIN source_registry s "
            "ON s.id = p.source_id WHERE s.authority = 'authored'")]

    def authored_tables(self):
        return n(len(self._authored()))

    def authored_rows(self):
        return n(sum(self.count(t) for t in self._authored()))

    # The share of the grant that is entry 18's prose (PM-49): the granted
    # columns of the tables whose provenance is the project's own writing,
    # found by the registry's authority as verify.py finds them.
    def prose_authored_kb(self):
        granted = self.meta("project_prose_columns").split(", ")
        authored = {t for (t,) in self.con.execute(
            "SELECT p.tbl FROM table_provenance p JOIN source_registry s "
            "ON s.id = p.source_id WHERE s.authority = 'authored'")}
        return f"{round(sum(self._prose_chars(c) for c in granted if c.partition('.')[0] in authored) / 1024)} KB"

    # -- the Wikipedia-cited rows, read for PD-41's step 2 (PD-51) ----------
    #
    # docs/COMMERCIAL-READINESS.md reads the rows citing en.wikipedia.org the
    # way it reads the facts-only ones, and sizes a CC BY 4.0 facts edition
    # from them. Counted by registry domain, as the class table is, and held
    # to the database the same way ITEMISED is: a Wikipedia-cited row in a
    # table the note does not itemise stops the writer, because the note
    # claims to have accounted for every one.
    WIKI = "en.wikipedia.org"
    WIKI_ITEMISED = ("races", "race_entries", "claims", "drivers", "cars",
                     "regulation_limits", "team_radio", "driver_note_sources",
                     "race_weather_reported", "circuits")

    def _wp(self, table):
        return self._licence_tally()[3].get((table, self.WIKI), 0)

    def wp_rows(self):
        tally = self._licence_tally()[3]
        held = {t for (t, d) in tally if d == self.WIKI}
        extra = sorted(held - set(self.WIKI_ITEMISED))
        if extra:
            raise SystemExit(
                f"Wikipedia-cited rows in {', '.join(extra)}, which "
                f"docs/COMMERCIAL-READINESS.md does not itemise: read the rows, "
                f"add them to the note and to Figures.WIKI_ITEMISED before "
                f"writing the figures")
        return n(self._licence_tally()[1].get(self.WIKI, 0))

    # ATTRIBUTION.md credits Wikipedia's season articles with the race
    # winners of these races (CR-121), so a season-article race that has no
    # winner, or whose winner cites a registry entry that is not Wikipedia's or
    # a page that is not a season article, stops the writer, as
    # _later_winners() does for the races after them. The entry is read by its
    # domains, not by its number.
    def wp_races(self):
        wiki = {i for i, d in self.con.execute("SELECT id, domains FROM source_registry")
                if self.WIKI in (x.strip() for x in (d or "").split(","))}
        rows = self.con.execute(f"""SELECT e.id, e.source_id, {self._wp_race('e.source')}
              FROM races r
              LEFT JOIN race_entries e ON e.race_id = r.id AND e.finish_position = 1
             WHERE {self._wp_race('r.source')}""").fetchall()
        other = sorted({"no winner" if e is None else
                        f"a winner citing source_registry {s}" if s not in wiki else
                        "a winner citing no season article"
                        for e, s, article in rows if e is None or s not in wiki or not article})
        if other:
            raise SystemExit(
                f"races citing a Wikipedia season article have {', '.join(other)}: "
                f"ATTRIBUTION.md credits their winners to the season articles alone")
        return n(self._wp("races"))

    def wp_race_entries(self):      return n(self._wp("race_entries"))
    def wp_race_rows(self):         return n(self._wp("races") + self._wp("race_entries"))
    def wp_claims(self):            return n(self._wp("claims"))
    def wp_drivers(self):           return n(self._wp("drivers"))
    def wp_circuits(self):          return n(self._wp("circuits"))

    # The 'drivers' rows cite two kinds of article, and the note reads them
    # apart: the season articles that introduced a winner, and the list of
    # polesitters that introduced a driver who took pole and never won. A
    # third kind would be an article the note has not read.
    _WP_POLESITTERS = "source = 'https://en.wikipedia.org/wiki/List_of_Formula_One_polesitters'"

    def _wp_drivers_split(self):
        season = self.count("drivers", self._wp_race())
        poles = self.count("drivers", self._WP_POLESITTERS)
        if season + poles != self._wp("drivers"):
            raise SystemExit(
                f"{self._wp('drivers')} drivers cite Wikipedia, {season} a season "
                f"article and {poles} the list of polesitters: "
                f"docs/COMMERCIAL-READINESS.md reads those two and no other")
        return season, poles

    def wp_drivers_seasons(self):    return n(self._wp_drivers_split()[0])
    def wp_drivers_polesitters(self): return n(self._wp_drivers_split()[1])
    def wp_cars(self):              return n(self._wp("cars"))
    def wp_regulation_limits(self): return n(self._wp("regulation_limits"))
    def wp_radio(self):             return n(self._wp("team_radio"))
    def wp_note_sources(self):      return n(self._wp("driver_note_sources"))
    def wp_weather(self):           return n(self._wp("race_weather_reported"))
    def wp_entry_notes(self):       return n(self.count("claims", "tbl = 'race_entries' AND field = 'note'"))

    # The season articles' URLs, under either title, which is what
    # data/harvest.py cites; a Wikipedia race row citing anything else would
    # be a second harvest the note has not read.
    @staticmethod
    def _wp_race(col="source"):
        return (f"({col} LIKE 'https://en.wikipedia.org/wiki/%_Formula_One_World_Championship' "
                f"OR {col} LIKE 'https://en.wikipedia.org/wiki/%_Formula_One_season')")

    def _wp_race_one(self, sql):
        cited = self.one(f"SELECT COUNT(*) FROM races WHERE {self._wp_race()}")
        if cited != self._wp("races"):
            raise SystemExit(
                f"{self._wp('races')} races cite Wikipedia and {cited} cite a "
                f"season article: docs/COMMERCIAL-READINESS.md reads the season "
                f"harvest only")
        return self.one(sql)

    def wp_first_season(self):
        return str(self._wp_race_one(f"SELECT MIN(year) FROM races WHERE {self._wp_race()}"))

    def wp_last_season(self):
        return str(self._wp_race_one(f"SELECT MAX(year) FROM races WHERE {self._wp_race()}"))

    # The race winners after the Wikipedia harvest ends (CR-99): each cites
    # formula1.com's results archive (registry entry 7), or F1DB (10) for a
    # round run since those pages were last read. ATTRIBUTION.md credits
    # those two, so a winner citing anything else stops the writer. A race
    # with no source is counted here, not dropped, so its winner is checked.
    _RESULTS_SOURCES = {7: "formula1.com's results archive", 10: "F1DB"}

    def _later_winners(self):
        if not hasattr(self, "_lw"):
            rows = self.con.execute(f"""SELECT DISTINCT r.id, r.year, e.source_id
                FROM races r JOIN race_entries e ON e.race_id = r.id
                WHERE e.finish_position = 1 AND NOT COALESCE({self._wp_race('r.source')}, 0)""").fetchall()
            other = sorted({s for _, _, s in rows if s not in self._RESULTS_SOURCES}, key=str)
            if other:
                raise SystemExit(
                    f"race winners after the Wikipedia harvest cite source_registry "
                    f"{', '.join(map(str, other))}: ATTRIBUTION.md credits "
                    f"{' and '.join(self._RESULTS_SOURCES.values())} alone")
            if len({r for r, _, _ in rows}) != len(rows):
                raise SystemExit("a race after the Wikipedia harvest has winners citing two "
                                 "sources: ATTRIBUTION.md counts each race once")
            self._lw = rows
        return self._lw

    def results_first_season(self): return str(min(y for _, y, _ in self._later_winners()))
    def results_last_season(self):  return str(max(y for _, y, _ in self._later_winners()))
    def results_winners_f1(self):   return n(sum(1 for *_, s in self._later_winners() if s == 7))
    def results_winners_f1db(self): return n(sum(1 for *_, s in self._later_winners() if s == 10))

    def wp_races_f1db(self):
        # Wikipedia-cited races F1DB also classifies: the ones the winner
        # cross-check in build.py ran on, and would have refused whole on a
        # disagreement.
        return n(self._wp_race_one(f"""SELECT COUNT(*) FROM races r WHERE {self._wp_race('r.source')}
            AND EXISTS (SELECT 1 FROM race_entries e WHERE e.race_id = r.id
                        AND e.source = 'https://github.com/f1db/f1db')"""))

    def wp_winners_f1db(self):
        # Winner rows citing a season article that F1DB's classification then
        # filled - laps, points, grid - under the COALESCE in build.py. The
        # note says "all" of them, so a shortfall stops the writer rather
        # than printing a smaller number under the same word.
        filled = self.count("race_entries", f"{self._wp_race()} AND laps_completed IS NOT NULL")
        if filled != self._wp("race_entries"):
            raise SystemExit(
                f"{filled} of {self._wp('race_entries')} Wikipedia-cited winner rows "
                f"carry F1DB's classification: docs/COMMERCIAL-READINESS.md says all")
        return n(filled)

    def wp_poles(self):
        return n(self.count("race_entries", f"{self._wp_race()} AND pole = 1"))

    def wp_fastest_laps(self):
        return n(self.count("race_entries", f"{self._wp_race()} AND fastest_lap = 1"))

    # What the season-article harvests credit (CR-91). harvest/poles.txt and
    # harvest/venues.txt are read by hand and stop at the last round read;
    # the races after take their pole from F1DB's grid 1, their fastest lap
    # from F1DB and their circuit from formula1.com's calendar, so a count
    # of every race would credit those to Wikipedia. These are the races in
    # this database a harvest row credits - the pole, the fastest lap, the
    # venue - and the seasons the harvest spans.
    def _harvest(self, which):
        cache = self.__dict__.setdefault("_hv", {})
        if which not in cache:
            sys.path.insert(0, ROOT)
            from data import harvest as HV
            rows = HV.load_poles() if which == "poles" else HV.load_venues()
            cache[which] = rows
        return cache[which]

    def _harvest_races(self, which, field, sql):
        keys = {(h["year"], h["round"]) for h in self._harvest(which) if h[field]}
        return n(sum(1 for k in self.con.execute(sql) if tuple(k) in keys))

    def wp_pole_races(self):
        return self._harvest_races("poles", "pole", """SELECT DISTINCT r.year, r.round
            FROM races r JOIN race_entries e ON e.race_id = r.id WHERE e.pole = 1""")

    def wp_fl_races(self):
        return self._harvest_races("poles", "fastest_lap", """SELECT DISTINCT r.year, r.round
            FROM races r JOIN race_entries e ON e.race_id = r.id WHERE e.fastest_lap = 1""")

    def wp_venue_races(self):
        return self._harvest_races("venues", "circuit_id",
                                   "SELECT year, round FROM races WHERE circuit_id IS NOT NULL")

    def wp_poles_first(self):  return str(min(h["year"] for h in self._harvest("poles")))
    def wp_poles_last(self):   return str(max(h["year"] for h in self._harvest("poles")))
    def wp_venues_first(self): return str(min(h["year"] for h in self._harvest("venues")))
    def wp_venues_last(self):  return str(max(h["year"] for h in self._harvest("venues")))

    def wp_dependent_rows(self):
        # Rows keyed to a Wikipedia-cited race that do not themselves cite
        # Wikipedia: what a facts edition would orphan if it simply left the
        # race rows out. Every table with a race_id, from sqlite_master
        # rather than a list.
        total = 0
        for (t,) in self.con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
            cols = [x[1] for x in self.con.execute(f'PRAGMA table_info("{t}")')]
            if "race_id" not in cols:
                continue
            own = (f" AND (e.source IS NULL OR e.source NOT LIKE 'https://{self.WIKI}/%')"
                   if "source" in cols else "")
            total += self._wp_race_one(f"""SELECT COUNT(*) FROM "{t}" e
                JOIN races r ON r.id = e.race_id WHERE {self._wp_race('r.source')}{own}""")
        return n(total)

    # Wikipedia values on rows that cite something else, which a count by
    # `source` cannot see: the per-car infobox specifications on chassis rows
    # citing F1DB (spec_source), and the tables whose provenance is declared
    # for the table in table_provenance rather than per row.
    def wp_chassis_specs(self):
        return n(self.count("chassis", f"spec_source LIKE 'https://{self.WIKI}/%'"))

    def wp_layouts(self):
        tables = []
        for t, domains in self.con.execute("""SELECT p.tbl, s.domains
                FROM table_provenance p JOIN source_registry s ON s.id = p.source_id
                ORDER BY p.tbl"""):
            if self.WIKI in [d.strip() for d in (domains or "").split(",")]:
                tables.append(t)
        if tables != ["circuit_layouts"]:
            raise SystemExit(
                f"table_provenance gives Wikipedia as the source of "
                f"{', '.join(tables) or 'no table'}; docs/COMMERCIAL-READINESS.md "
                f"reads circuit_layouts alone")
        return n(self.count("circuit_layouts"))

    # -- the rest of what cites Wikipedia, and the route, measured (PD-53) --
    #
    # The 2026-10-03 ruling on PD-53 (#741) asks for the claims and the note
    # sources that cite Wikipedia to be classified, and for the two routes to
    # the race rows to be measured, before the facts artefact is built. The
    # note states each kind of claim by name, so a Wikipedia claim of a kind
    # it does not name stops the writer, as WIKI_ITEMISED does for tables.
    WIKI_CLAIMS = {("chassis", "published_races"): "car", ("chassis", "published_wins"): "car",
                   ("chassis", "published_poles"): "car", ("circuits", "article"): "circuit",
                   ("circuits", "article_section"): "section",
                   ("drivers", "fastest_laps_external"): "driver",
                   ("drivers", "poles_external"): "driver",
                   ("race_entries", "note"): "race note",
                   ("races", "circuit_id"): "race circuit",
                   ("race_entries", "pole"): "pole",
                   ("race_entries", "fastest_lap"): "fastest lap"}

    def _wp_claims(self):
        if hasattr(self, "_wpc"):
            return self._wpc
        kinds = {}
        for t, f, k in self.con.execute(f"""SELECT tbl, field, COUNT(*) FROM claims
                WHERE source LIKE 'https://{self.WIKI}/%' GROUP BY tbl, field"""):
            kind = self.WIKI_CLAIMS.get((t, f))
            if kind is None:
                raise SystemExit(
                    f"{k} claims of {t}.{f} cite Wikipedia, a kind "
                    f"docs/COMMERCIAL-READINESS.md does not classify: read them "
                    f"and add them to the note and to Figures.WIKI_CLAIMS")
            kinds[kind] = kinds.get(kind, 0) + k
        if sum(kinds.values()) != self._wp("claims"):
            raise SystemExit("the Wikipedia claims counted by URL and by registry "
                             "domain differ: docs/COMMERCIAL-READINESS.md counts both")
        self._wpc = kinds
        return kinds

    def wp_claim_car_totals(self):      return n(self._wp_claims().get("car", 0))
    def wp_claim_circuit_articles(self): return n(self._wp_claims().get("circuit", 0))
    def wp_claim_circuit_sections(self): return n(self._wp_claims().get("section", 0))
    def wp_claim_driver_totals(self):   return n(self._wp_claims().get("driver", 0))
    def wp_claim_race_notes(self):      return n(self._wp_claims().get("race note", 0))
    def wp_claim_race_circuits(self):   return n(self._wp_claims().get("race circuit", 0))
    def wp_claim_poles(self):           return n(self._wp_claims().get("pole", 0))
    def wp_claim_fastest_laps(self):    return n(self._wp_claims().get("fastest lap", 0))

    def wp_claim_cars(self):
        return n(self.one(f"""SELECT COUNT(DISTINCT row_key) FROM claims WHERE tbl = 'chassis'
            AND source LIKE 'https://{self.WIKI}/%'"""))

    def wp_claim_car_articles(self):
        return n(self.one(f"""SELECT COUNT(DISTINCT source) FROM claims WHERE tbl = 'chassis'
            AND source LIKE 'https://{self.WIKI}/%'"""))

    def wp_notes_original(self):
        # The prose pass's reading of the notes the Wikipedia note sources
        # back (docs/prose_pass.tsv, PM-17). The note says all of them are
        # labelled original, so one that is not stops the writer.
        cited = {r[0] for r in self.con.execute(f"""SELECT driver_id FROM driver_note_sources
            WHERE source LIKE 'https://{self.WIKI}/%'""")}
        path = os.path.join(ROOT, "docs", "prose_pass.tsv")
        with open(path, encoding="utf-8") as f:
            rows = csv.DictReader((x for x in f if not x.startswith("#")), delimiter="\t")
            labels = {r["key"]: r["label"] for r in rows
                      if r["table"] == "drivers" and r["column"] == "notes"}
        unread = sorted(cited - set(labels))
        other = sorted(d for d in cited & set(labels) if labels[d] != "original")
        if unread or other:
            raise SystemExit(
                f"of the notes Wikipedia note sources back, {len(unread)} are not in "
                f"docs/prose_pass.tsv and {len(other)} are not labelled original: "
                f"docs/COMMERCIAL-READINESS.md says every one is")
        return n(len(cited))

    def wp_races_circuit_f1db(self):
        # Wikipedia-cited races whose circuit is the one F1DB's layout for the
        # race belongs to. The note says every one, so a shortfall stops it.
        agree = self._wp_race_one(f"""SELECT COUNT(*) FROM races r
            JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
            WHERE {self._wp_race('r.source')} AND o.circuit_id = r.circuit_id""")
        if agree != self._wp("races"):
            raise SystemExit(
                f"{agree} of {self._wp('races')} Wikipedia-cited races have the circuit "
                f"of F1DB's layout: docs/COMMERCIAL-READINESS.md says every one")
        return n(agree)

    # The pole and fastest-lap credits, every one, against what F1DB states:
    # the credits come from the season harvest on every row, whatever the
    # row's own source, so the route question reaches all of them.
    def pole_credits(self):
        return n(self.count("race_entries", "pole = 1"))

    def pole_credits_elsewhere(self):
        return n(self.count("race_entries", f"pole = 1 AND NOT {self._wp_race()}"))

    def pole_grid_one(self):
        return n(self.count("race_entries", "pole = 1 AND grid = 1"))

    def pole_not_grid_one(self):
        # A credited pole that is not F1DB's grid slot 1. The note says each
        # is F1DB's fastest qualifier, so one that is not stops the writer.
        rows = self.con.execute("""SELECT e.race_id, e.driver_id,
                EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = e.race_id
                        AND q.driver_id = e.driver_id AND q.position = 1
                        AND q.source = 'https://github.com/f1db/f1db')
            FROM race_entries e WHERE e.pole = 1 AND e.grid IS NOT 1""").fetchall()
        if not all(r[2] for r in rows):
            raise SystemExit(
                "a credited pole is neither F1DB's grid slot 1 nor its fastest "
                "qualifier: docs/COMMERCIAL-READINESS.md says each is one or the other")
        return n(len(rows))

    def _fl(self):
        """(races with a credit, the same set as F1DB's, F1DB naming one of a
        shared credit, F1DB naming someone else, F1DB sharing a credit this
        database gives one driver), against F1DB's fastest lap of the race as
        tools/f1db_fetch.py wrote it - every row at position 1, a tie being
        several."""
        if hasattr(self, "_flc"):
            return self._flc
        f1db_id = dict(self.con.execute(
            "SELECT f1db_id, id FROM drivers WHERE f1db_id IS NOT NULL").fetchall())
        theirs = {}
        with open(os.path.join(ROOT, "harvest", "fastest_laps.txt"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("#") or not line.strip():
                    continue
                y, r, d = line.split("|")[:3]
                theirs.setdefault((int(y), int(r)), set()).add(f1db_id.get(d, d))
        ours = {}
        for y, r, d in self.con.execute("""SELECT r.year, r.round, e.driver_id
                FROM race_entries e JOIN races r ON r.id = e.race_id
                WHERE e.fastest_lap = 1"""):
            ours.setdefault((y, r), set()).add(d)
        same = sum(1 for k, v in ours.items() if theirs.get(k) == v)
        one = sum(1 for k, v in ours.items() if theirs.get(k, v) != v and theirs[k] < v)
        wider = sum(1 for k, v in ours.items() if theirs.get(k, v) != v and theirs[k] > v)
        self._flc = (len(ours), same, one, len(ours) - same - one - wider, wider)
        return self._flc

    def fl_credit_races(self):    return n(self._fl()[0])
    def fl_f1db_same(self):       return n(self._fl()[1])
    def fl_f1db_names_one(self):  return n(self._fl()[2])
    def fl_f1db_other(self):      return n(self._fl()[3])
    def fl_f1db_shares(self):     return n(self._fl()[4])

    def fl_credits_elsewhere(self):
        return n(self.count("race_entries", f"fastest_lap = 1 AND NOT {self._wp_race()}"))

    # The race names and grand-prix keys against F1DB's (PD-53, the ruling of
    # 2026-10-06): harvest/race_grands_prix.txt and f1db_grands_prix.txt,
    # which tools/f1db_fetch.py writes and the build does not read; the
    # rebuild in tools/facts_artefact.py does, and verify.py holds it.
    def _f1db_file(self, name):
        with open(os.path.join(ROOT, "harvest", name), encoding="utf-8") as f:
            return [line.rstrip("\n").split("|") for line in f
                    if line.strip() and not line.startswith("#")]

    # The crosswalk pairs whose names differ, as the note names them: São
    # Paulo, which F1DB holds as a grand prix of its own, and Emilia Romagna,
    # which this database spells with a hyphen.
    GP_PAIRS_NAMED_APART = {("brazilian", "sao-paulo"), ("emilia-romagna", "emilia-romagna")}

    def _gp(self):
        """The Wikipedia-cited races against F1DB's grand prix of each: the
        crosswalk from F1DB's ids to grands_prix, and the name each side gives."""
        if hasattr(self, "_gpm"):
            return self._gpm
        theirs = {(int(y), int(r)): g for y, r, g, _ in self._f1db_file("race_grands_prix.txt")}
        official = {(int(y), int(r)): o for y, r, _, o in self._f1db_file("race_grands_prix.txt")}
        full = {g: f for g, _, f, _, _ in self._f1db_file("f1db_grands_prix.txt")}
        ours = dict(self.con.execute("SELECT id, name FROM grands_prix").fetchall())
        rows = self.con.execute(f"""SELECT year, round, gp_id, name_used FROM races
            WHERE {self._wp_race()}""").fetchall()
        if len(rows) != self._wp("races") or any((y, r) not in theirs for y, r, _, _ in rows):
            raise SystemExit("a Wikipedia-cited race has no grand prix in "
                             "harvest/race_grands_prix.txt: docs/COMMERCIAL-READINESS.md "
                             "says F1DB holds every one")
        cross = {}
        for y, r, g, _ in rows:
            cross.setdefault(theirs[(y, r)], set()).add(g)
        if any(len(v) != 1 for v in cross.values()):
            raise SystemExit("an F1DB grand prix falls under two of grands_prix on the "
                             "Wikipedia-cited races: docs/COMMERCIAL-READINESS.md says "
                             "each falls under one")
        cross = {h: v.pop() for h, v in cross.items()}
        apart = {(g, h) for h, g in cross.items() if ours[g] != full[h]}
        if apart != self.GP_PAIRS_NAMED_APART:
            raise SystemExit(
                f"the grand-prix pairs named apart are {sorted(apart)}: "
                f"docs/COMMERCIAL-READINESS.md names São Paulo and Emilia Romagna")
        split = sum(1 for y, r, g, _ in rows
                    if (g, theirs[(y, r)]) in apart
                    and sum(1 for x in cross.values() if x == g) > 1)
        same = accents = in_official = 0
        other = set()
        for y, r, g, name in rows:
            theirs_name = full[theirs[(y, r)]]
            in_official += name in official[(y, r)]
            if name == theirs_name:
                same += 1
            elif _folded(name) == _folded(theirs_name):
                accents += 1
            else:
                other.add(name)
        if other != {"Mexico City Grand Prix"}:
            raise SystemExit(
                f"race names F1DB's grand prix does not give: {sorted(other)}: "
                f"docs/COMMERCIAL-READINESS.md names the Mexico City Grand Prix alone")
        self._gpm = {"f1db": len(cross), "ours": len(set(cross.values())),
                     "named": len(cross) - len(apart), "apart": len(apart),
                     "split": split, "same": same, "accents": accents,
                     "other": len(rows) - same - accents, "official": in_official}
        return self._gpm

    def _wp_winners(self):
        """(winner rows with no constructor id, winner rows holding a grid slot
        or a lap count F1DB's row for the driver leaves blank), on the
        Wikipedia-cited race rows, against harvest/race_results.txt."""
        if hasattr(self, "_wpw"):
            return self._wpw
        f1db_id = dict(self.con.execute(
            "SELECT f1db_id, id FROM drivers WHERE f1db_id IS NOT NULL").fetchall())
        theirs = {}
        for f in self._f1db_file("race_results.txt"):
            if f[2] == "1":
                theirs[(int(f[0]), int(f[1]), f1db_id.get(f[4], f[4]))] = f
        no_cons = beyond = 0
        for y, r, d, cons, grid, laps in self.con.execute(f"""SELECT r.year, r.round,
                e.driver_id, e.constructor_id, e.grid, e.laps_completed
                FROM race_entries e JOIN races r ON r.id = e.race_id
                WHERE {self._wp_race('e.source')}"""):
            f = theirs.get((y, r, d))
            if f is None:
                raise SystemExit(f"{y} round {r}: a Wikipedia-cited winner F1DB does not "
                                 f"classify first: docs/COMMERCIAL-READINESS.md says it "
                                 f"classifies every one")
            if cons is None:
                if not f[5]:
                    raise SystemExit(f"{y} round {r}: a winner neither side gives a "
                                     f"constructor: docs/COMMERCIAL-READINESS.md says "
                                     f"F1DB names one on each")
                no_cons += 1
            if (grid is not None and not f[16]) or (laps is not None and not f[9]):
                beyond += 1
        self._wpw = (no_cons, beyond)
        return self._wpw

    def wp_winners_no_constructor(self): return n(self._wp_winners()[0])
    def wp_winners_beyond_f1db(self):    return n(self._wp_winners()[1])

    def gp_f1db_ids(self):        return n(self._gp()["f1db"])
    def gp_ids_ours(self):        return n(self._gp()["ours"])
    def gp_pairs_named(self):     return n(self._gp()["named"])
    def gp_pairs_apart(self):     return n(self._gp()["apart"])
    def gp_split_races(self):     return n(self._gp()["split"])
    def name_f1db_same(self):     return n(self._gp()["same"])
    def name_f1db_accents(self):  return n(self._gp()["accents"])
    def name_f1db_other(self):    return n(self._gp()["other"])
    def name_in_official(self):   return n(self._gp()["official"])

    # The registry entry for F1DB owns both of these domains, so a row
    # resolving to either is F1DB's by the same rule `./f1 licences` applies.
    F1DB_DOMAINS = ("github.com", "f1db")
    # Open-Meteo's modelled race-day weather (AF-136): CC BY 4.0 like F1DB,
    # and the third part of the edition the note names.
    METEO_DOMAINS = ("open-meteo.com",)

    def edition_rows(self):
        # Every sourced row that does not cite Wikipedia: what a CC BY 4.0
        # facts edition holds before anything is re-sourced. The note says
        # that is F1DB's rows, the facts-only rows and Open-Meteo's, and
        # nothing else, so a row from any other source stops the writer.
        by_class, by_domain = self._licence_tally()[:2]
        other = sorted(d or "an unresolved source" for d in by_domain
                       if d != self.WIKI and d not in self.F1DB_DOMAINS
                       and d not in self.METEO_DOMAINS
                       and d not in self._facts_only_domains())
        if other:
            raise SystemExit(
                f"sourced rows cite {', '.join(other)}: docs/COMMERCIAL-READINESS.md "
                f"counts the facts edition as F1DB's rows, the facts-only rows "
                f"and Open-Meteo's alone")
        return n(sum(by_class.values()) - by_domain.get(self.WIKI, 0))

    def _facts_only_domains(self):
        return {d for (_t, d) in self._licence_tally()[2]}

    def f1db_rows(self):
        by_domain = self._licence_tally()[1]
        return n(sum(by_domain.get(d, 0) for d in self.F1DB_DOMAINS))

    def meteo_rows(self):
        by_domain = self._licence_tally()[1]
        return n(sum(by_domain.get(d, 0) for d in self.METEO_DOMAINS))

    def fo_drivers(self):            return self._fo("drivers")
    def fo_circuits(self):           return self._fo("circuits")
    def fo_seasons(self):            return self._fo("seasons")
    def fo_standings(self):          return self._fo("standings")
    def fo_constructors(self):       return self._fo("constructors")
    def fo_races(self):              return self._fo("races")
    def fo_race_entries(self):       return self._fo("race_entries")
    def fo_regulation_changes(self): return self._fo("regulation_changes")
    def fo_regulation_limits(self):  return self._fo("regulation_limits")
    def fo_qualifying_formats(self): return self._fo("qualifying_formats")
    def fo_tie_breaks(self):         return self._fo("tie_breaks")
    def fo_sessions(self):           return self._fo("sessions")
    def fo_claims(self):             return self._fo("claims")
    def fo_season_entries(self):     return self._fo("season_entries")

    # -- the Copernicus credit (AF-149) ----------------------------------------
    def copernicus_year(self):
        credit = self.con.execute(
            "SELECT value FROM meta WHERE key = 'copernicus_credit'").fetchone()
        if credit is None:
            raise SystemExit("f1.db has no meta.copernicus_credit for the documents' "
                             "Copernicus credit to take its year from: rebuild it")
        return PHRASES["copernicus_year"].search(credit[0]).group(0)


# Public names, in definition order - which is README order, so the printout
# reads like the document.
NAMES = [name for name in Figures.__dict__
         if not name.startswith("_") and name not in ("one", "count", "meta")
         and callable(getattr(Figures, name))]


def compute(con, geo="circuit_geometry"):
    figs = Figures(con, geo)
    return {name: str(getattr(figs, name)()) for name in NAMES}


def stated(text):
    """name -> value as the README currently prints it. Raises on a name
    stated twice with two different values, which is the drift this exists
    to stop."""
    out = {}
    found = SPAN.findall(text) + [(name, value) for name, pattern in PHRASES.items()
                                  for value in pattern.findall(text)]
    for name, value in found:
        if name in out and out[name] != value:
            raise ValueError(f"fig:{name} is stated twice with different values: "
                             f"{out[name]!r} and {value!r}")
        out[name] = value
    return out


def render(text, values):
    def sub(m):
        name = m.group(1)
        if name not in values:
            raise KeyError(name)
        return f"<!-- fig:{name} -->{values[name]}<!-- /fig -->"
    text = SPAN.sub(sub, text)
    for name, pattern in PHRASES.items():
        if pattern.search(text):
            text = pattern.sub(values[name], text)
    return text


def compare(text, values):
    """(unknown names in the README, figures never used, name -> (stated, actual)
    for every span whose value differs)."""
    said = stated(text)
    unknown = sorted(set(said) - set(values))
    unused = sorted(set(values) - set(said))
    wrong = {k: (said[k], values[k]) for k in said if k in values and said[k] != values[k]}
    return unknown, unused, wrong


def figures(text):
    """How many figures a document holds, spans and PHRASES, for --write."""
    phrases = sum(len(p.findall(text)) for p in PHRASES.values())
    return f"{len(SPAN.findall(text))} figure spans" + (f" and {phrases} phrase figures" if phrases else "")


def connect(db=DB):
    con = sqlite3.connect(db)
    geo = "circuit_geometry"
    geo_db = os.path.join(os.path.dirname(os.path.abspath(db)), "f1-geometry.db")
    if os.path.exists(geo_db) and not con.execute(
            "SELECT COUNT(*) FROM circuit_geometry").fetchone()[0]:
        con.execute("ATTACH DATABASE ? AS geo", (geo_db,))
        geo = "geo.circuit_geometry"
    return con, geo


def main(argv):
    con, geo = connect()
    values = compute(con, geo)
    texts = {}
    for path in DOCUMENTS + PLAIN:
        with open(path, encoding="utf-8") as f:
            texts[path] = f.read()
    label = lambda path: os.path.relpath(path, ROOT)

    if "--write" in argv:
        for path, text in texts.items():
            unknown, _unused, _wrong = compare(text, values)
            if unknown:
                print(f"{label(path)} names figures this tool does not compute: {', '.join(unknown)}",
                      file=sys.stderr)
                return 1
            new = render(text, values)
            if new != text:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new)
                print(f"{label(path)}: rewrote {figures(new)}")
            else:
                print(f"{label(path)}: {figures(new)} already current")
        return 0

    if "--check" in argv:
        bad = False
        said_all = {}
        for path, text in texts.items():
            unknown, _unused, wrong = compare(text, values)
            for k in unknown:
                print(f"  fig:{k} is in {label(path)} and not computed here")
            for k, (st, a) in wrong.items():
                print(f"  fig:{k}: {label(path)} says {st!r}, database says {a!r}")
            bad = bad or bool(unknown or wrong)
            said_all.update(stated(text))
        unused = sorted(set(values) - set(said_all))
        for k in unused:
            print(f"  fig:{k} is computed here and stated in no document")
        if bad or unused:
            print("a document disagrees with the database - run tools/readme_figures.py --write")
            return 1
        print(f"all {len(values)} figures agree with the database across {len(texts)} documents")
        return 0

    width = max(len(k) for k in values)
    for k in NAMES:
        v = values[k]
        print(f"  {k:<{width}}  {v if chr(10) not in v else v.strip().splitlines()[0] + ' ...'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
