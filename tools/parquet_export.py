#!/usr/bin/env python3
"""
Export f1.db to Parquet, one file per table.

    python3 tools/parquet_export.py                 -> parquet/
    python3 tools/parquet_export.py --out DIR       -> somewhere else
    python3 tools/parquet_export.py --check         -> report, write nothing

WHY THIS EXISTS, BESIDE THE JSON EXPORT
    They are for different readers, and the difference is size.

    f1_database.json is a CONVENIENCE export: one file, human-readable, and
    deliberately incomplete. It leaves out `qualifying` and `pit_stops`
    because those two take it from 12 MB to 44 MB, at which point it stops
    being convenient and starts being a download.

    Parquet is a BULK export, and size is the point rather than the problem.
    It is columnar and compressed, pandas / polars / DuckDB read it directly,
    and a reader who wants 27,000 qualifying rows is exactly the reader that
    format is for. So this exports EVERYTHING the licence allows - the two
    tables JSON omits included.

WHY IT IS A TOOL AND NOT PART OF THE BUILD
    build.py, verify.py, audit.py, export_json.py and ./f1 use only the
    standard library, and that is a property worth keeping: `git clone && make
    all` needs nothing but Python. Parquet needs a writer, so this sits in
    tools/ beside the other optional loaders and imports pyarrow lazily.
    Nothing in the build imports this file.

        pip install pyarrow

WHAT IT REFUSES TO DO
    A local database is not always a publishable one. tools/fastf1_load.py can
    fill `laps`, `stints`, `race_timing` and `race_control_messages` with
    FOM-owned timing for local work, and tools/geometry_overlay.py --apply
    merges the ODbL centrelines back in. Neither may be redistributed, and
    Parquet is a redistribution format - it exists to be handed to somebody.

    Both loaders also write into rows the build made, and a race_entries or
    drivers row a loader inserted or changed cites the loader with no
    source_id (tools/loader_citation.py, CR-61).

    So this refuses to run at all on a database carrying any of them - and on
    any row citing a source classed `no` - the same rule web/scripts/api.mjs
    applies. verify.py enforces it on the committed artefact; this enforces
    it at the moment the data would leave.

WHY IT WRITES A README.txt
    Unzipped, the bundle was forty-odd binary files and nothing else: no
    licence, no version, no word that the centrelines ship separately. The
    terms were there for a machine - meta.parquet and source_registry.parquet
    - but this project's rule is that attribution fails closed rather than
    asking the reader to go looking. So the bundle carries a plain-text
    notice, and it is WRITTEN FROM THE DATA rather than kept by hand: the
    version and date from meta, the CC BY columns from
    meta.project_prose_columns and the grant in meta.project_prose's own
    words, a line per source from source_registry, the tables left out from
    NOT_EXPORTED, the centrelines' terms from f1-geometry.db's meta, and the
    licence's title and attribution from LICENSE-DATA. A README kept by hand
    is the one that drifted (PD-07). Without LICENSE-DATA or f1-geometry.db
    there are terms it cannot state, so it refuses to write a bundle at all.

WHY IT WRITES A views.sql
    The tables are the data and the views are where the logic is written down:
    which layout was raced where, one row per entity in a final table, a race
    classification with the weekend beside it. Parquet has no views, so a
    bundle of tables alone made every reader reinvent the joins (DA-14). The
    file is every CREATE VIEW as f1.db stores it, read from sqlite_master
    rather than kept here, so a view added to schema.sql ships without an
    edit to this file. Those statements are already published under MIT in
    schema.sql, so README.txt says views.sql is also available under LICENSE
    (MIT), and ATTRIBUTION.md and LICENSE-DATA say the same (PM-64): one set
    of terms for the same SQL, whichever file a reader took it from.
"""
import argparse
import os
import sqlite3
import sys
import textwrap
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DB = os.path.join(ROOT, "f1.db")
LICENCE = os.path.join(ROOT, "LICENSE-DATA")
GEOMETRY = os.path.join(ROOT, "f1-geometry.db")

# Where a reader of an unzipped copy can find the rest. The site serves the
# licence documents beside the data (web/scripts/prepare-assets.js).
SITE = "https://lapledger.org/"
REPOSITORY = "https://github.com/Alex-Farley/formula-1-data"

# Held empty in any publishable build; see docs/TIMING-ARCHITECTURE.md.
FOM_OWNED = ("laps", "stints", "race_timing", "race_control_messages")

# Not exported, with the reason. Anything neither exported nor named here
# fails the completeness check, so a new table cannot go missing quietly -
# the same guard export_json.py carries, for the same reason.
NOT_EXPORTED = {
    "circuit_geometry":
        "ODbL geometry - ships as f1-geometry.db, and is empty here",
    "laps": "FOM-owned timing; never shipped",
    "stints": "as laps",
    "race_timing": "as laps",
    "race_control_messages": "as laps",
}

# SQLite is dynamically typed and a column's declared type is a hint rather
# than a guarantee, so the declared type is a STARTING POINT: where the rows
# do not fit it, the column falls back to string rather than the export
# failing. Losing a type is recoverable; losing the row is not.
ARROW_FOR = {"INTEGER": "int64", "REAL": "float64", "TEXT": "string",
             "BLOB": "binary", "NUMERIC": "float64"}


def _pa():
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
        return pa, pq
    except ModuleNotFoundError:
        sys.exit("tools/parquet_export.py needs pyarrow, which the build "
                 "deliberately does not:\n\n    pip install pyarrow\n")


def refuse_unpublishable(con):
    """Stop before writing anything a licence does not allow us to hand on."""
    for table in FOM_OWNED:
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        if n:
            sys.exit(
                f"REFUSED: {table} holds {n} rows of FOM-owned timing. This "
                f"database is a local copy, not a publishable one, and "
                f"Parquet is a redistribution format. Rebuild without the "
                f"timing loaders (python3 build.py) and try again.")
    n = con.execute("SELECT COUNT(*) FROM circuit_geometry").fetchone()[0]
    if n:
        sys.exit(
            f"REFUSED: circuit_geometry holds {n} rows. Those are "
            f"OpenStreetMap centrelines under ODbL, merged in locally by "
            f"tools/geometry_overlay.py --apply. Exporting them here would "
            f"put every other table under ODbL's share-alike. Remove the "
            f"overlay (tools/geometry_overlay.py --remove) and try again.")
    # A source with no stored id is one the build never resolved: a local
    # loader's row, inserted or changed after it (CR-61). The columns are
    # read, never listed, so a table that gains them is covered.
    for table in tables(con):
        cols = {c[1] for c in con.execute(f'PRAGMA table_info("{table}")')}
        if not {"source", "source_id"} <= cols:
            continue
        n = con.execute(f"""SELECT COUNT(*) FROM "{table}"
            WHERE (source_id IS NULL AND source IS NOT NULL)
               OR source_id IN (SELECT id FROM source_registry
                                WHERE redistributable = 'no')""").fetchone()[0]
        if n:
            sys.exit(
                f"REFUSED: {table} holds {n} rows citing a source that may "
                f"not be passed on, or one the build never resolved - what "
                f"a local loader leaves on a row it writes. Rebuild "
                f"(python3 build.py) and run verify.py.")


def tables(con):
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def views(con):
    """Every view's name and CREATE statement, in the order f1.db made them.

    Creation order, because a view may read another and an engine that
    resolves names at CREATE time - DuckDB does, SQLite does not - needs the
    one it reads to exist first.
    """
    return con.execute("SELECT name, sql FROM sqlite_master WHERE type='view' "
                       "ORDER BY rowid").fetchall()


def views_sql(con):
    """views.sql: the header, then each view's statement as f1.db holds it."""
    meta = dict(con.execute("SELECT key, value FROM meta"))
    held = views(con)
    head = _wrap(
        f"{meta['database_name']}, version {meta['version']}: the {len(held)} "
        f"views of f1.db, each as the database stores it. The Parquet files "
        f"beside this one are the tables, one file per table and named for "
        f"it; load each as a table of that name and these run over them. "
        f"The SQL is SQLite's. A view that reads a table listed under NOT IN "
        f"THIS BUNDLE in README.txt cannot run here, because that table is "
        f"not in the bundle: SQLite refuses such a view when it is read, and "
        f"an engine that resolves names when a view is created - DuckDB - "
        f"refuses it then. Leave those out.", "-- ")
    return "\n\n".join([head, *(f"{sql};" for _, sql in held)]) + "\n"


def check_complete(con, written):
    held = set(tables(con))
    missing = held - set(written) - set(NOT_EXPORTED)
    if missing:
        sys.exit(f"parquet_export.py: {len(missing)} table(s) are neither "
                 f"exported nor declared in NOT_EXPORTED: "
                 f"{', '.join(sorted(missing))}")
    stale = set(NOT_EXPORTED) - held
    if stale:
        sys.exit(f"parquet_export.py: NOT_EXPORTED names table(s) that no "
                 f"longer exist: {', '.join(sorted(stale))}")


def table_to_arrow(pa, con, table):
    """One table as an Arrow table, columns derived from the schema itself.

    PRAGMA table_info rather than a written-out column list: three places
    once hardcoded twelve columns of circuit_geometry, main grew three more,
    and every copy would have silently dropped them.
    """
    info = list(con.execute(f"PRAGMA table_info({table})"))
    names = [r[1] for r in info]
    declared = [(r[2] or "").upper().split("(")[0] for r in info]
    rows = con.execute(f"SELECT * FROM {table}").fetchall()

    columns = []
    for i, (name, decl) in enumerate(zip(names, declared)):
        values = [r[i] for r in rows]
        want = ARROW_FOR.get(decl)
        try:
            columns.append(pa.array(values, type=want) if want
                           else pa.array(values))
        except (pa.ArrowInvalid, pa.ArrowTypeError, OverflowError):
            # The declared type was a hint and these rows do not honour it.
            columns.append(pa.array([None if v is None else str(v)
                                     for v in values], type="string"))
    return pa.table(columns, names=names)


def _wrap(text, indent=""):
    return textwrap.fill(" ".join(text.split()), width=76,
                         initial_indent=indent, subsequent_indent=indent,
                         break_on_hyphens=False, break_long_words=False)


def licence_words():
    """LICENSE-DATA's title line and its *Attribution* section, verbatim.

    Quoted rather than restated, so the notice cannot say something the
    licence does not.
    """
    if not os.path.exists(LICENCE):
        sys.exit(f"{LICENCE} not found. The bundle's README.txt states its "
                 f"terms from it, and a bundle with no terms is not one to "
                 f"hand on.")
    with open(LICENCE, encoding="utf-8") as f:
        lines = f.read().splitlines()
    title = lines[0].strip()
    try:
        start = lines.index("## Attribution") + 1
    except ValueError:
        sys.exit("LICENSE-DATA has no '## Attribution' section for the "
                 "bundle's README.txt to quote.")
    end = next((i for i in range(start, len(lines))
                if lines[i].startswith("## ")), len(lines))
    attribution = " ".join(" ".join(lines[start:end]).split())
    if not title or not attribution:
        sys.exit("LICENSE-DATA's title line or its '## Attribution' section "
                 "is empty, so the bundle's README.txt has nothing to quote.")
    return title, attribution


def geometry_terms():
    """The centrelines' licence, as f1-geometry.db's own meta states it."""
    if not os.path.exists(GEOMETRY):
        sys.exit(f"{GEOMETRY} not found. The bundle's README.txt says where "
                 f"the centrelines ship and on what terms, from that file's "
                 f"own meta. Build it first:  python3 build.py")
    with sqlite3.connect(GEOMETRY) as geo:
        meta = dict(geo.execute("SELECT key, value FROM meta"))
    return meta["licence"], meta["licence_url"], meta["attribution"]


def notice(con, written):
    """The bundle's README.txt, from the database it describes."""
    meta = dict(con.execute("SELECT key, value FROM meta"))
    prose = [c.strip() for c in meta["project_prose_columns"].split(",")]
    title, attribution = licence_words()
    odbl, odbl_url, odbl_credit = geometry_terms()

    out = [
        f"{meta['database_name']} - Parquet bundle",
        f"Lap Ledger, version {meta['version']}, built {meta['built']}.",
        "",
        _wrap(f"{len(written)} Parquet files beside this one, one for each "
              f"table of f1.db but the {len(NOT_EXPORTED)} under NOT IN THIS "
              f"BUNDLE. They are f1.db in another format, and they are "
              f"published under the same terms."),
        "",
        _wrap("data_dictionary.parquet says what one row of each table is and "
              "which columns tell its rows apart, and gives the schema's own "
              "note on each column that has one."),
        "",
        _wrap(f"views.sql holds f1.db's {len(views(con))} views - "
              f"v_race_classification, v_standings_final and the rest - as "
              f"CREATE VIEW statements in SQLite's SQL, to run over these "
              f"files once each is loaded as a table of its own name."),
        "",
        _wrap("Those statements are the project's code as well as part of "
              "f1.db. schema.sql publishes the same statements under LICENSE "
              "(MIT), so views.sql is also available under LICENSE (MIT), as "
              "schema.sql is: the same SQL on the same terms whichever file "
              "it came from."),
        "",
        f"    {REPOSITORY}/blob/main/LICENSE",
        "",
        "TERMS",
        "",
        _wrap("LICENSE-DATA states them in full. Its title:"),
        "",
        f"    {title}",
        "",
        _wrap("The project's own writing is these columns "
              "(meta.project_prose_columns):"),
        "",
        *(f"    {c}" for c in prose),
        "",
        _wrap("and meta.project_prose, which meta.parquet carries, states "
              "the grant:"),
        "",
        _wrap(meta["project_prose"], "    "),
        "",
        _wrap("LICENSE-DATA's attribution, in its own words:"),
        "",
        _wrap(attribution, "    "),
        "",
        f"    {SITE}LICENSE-DATA",
        f"    {SITE}ATTRIBUTION.md",
        f"    {REPOSITORY}",
        "",
        "SOURCES",
        "",
        _wrap("Every source this database classifies, with its licence and "
              "whether its data may be passed on (yes, facts-only or no). "
              "The build refuses a row that cites a source classed no. "
              "source_registry.parquet holds each in full."),
        "",
    ]
    for source, licence, redistributable in con.execute(
            "SELECT source, licence, redistributable FROM source_registry "
            "ORDER BY priority, id"):
        out.append(f"  {source} [{redistributable}]")
        if licence:
            out.append(_wrap(licence, "      "))
    out += [
        "",
        "NOT IN THIS BUNDLE",
        "",
    ]
    for table, why in sorted(NOT_EXPORTED.items()):
        out.append(f"  {table} - {why}")
    out += [
        "",
        _wrap(f"The circuit centrelines are OpenStreetMap data, "
              f"{odbl_credit}, under {odbl} ({odbl_url}). They are not "
              "in these files or in f1.db, and not under the terms above: "
              "they ship on their own as f1-geometry.db "
              f"({SITE}f1-geometry.db). Two databases distributed side by "
              "side are a Collective Database under ODbL, so its share-alike "
              "follows that file and no further."),
        "",
    ]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(ROOT, "parquet"),
                    help="directory to write into (default: parquet/)")
    ap.add_argument("--check", action="store_true",
                    help="report what would be written, and write nothing")
    ap.add_argument("--zip", metavar="PATH",
                    help="also write the whole set as one zip at PATH. Uses "
                         "the standard library rather than a zip binary, so "
                         "it works on a build image that has no zip.")
    args = ap.parse_args()

    if not os.path.exists(DB):
        sys.exit(f"{DB} not found. Build it first:  python3 build.py")

    pa, pq = _pa()
    con = sqlite3.connect(DB)
    refuse_unpublishable(con)

    if not args.check:
        os.makedirs(args.out, exist_ok=True)

    written, total_rows, total_bytes = [], 0, 0
    for table in tables(con):
        if table in NOT_EXPORTED:
            continue
        at = table_to_arrow(pa, con, table)
        path = os.path.join(args.out, f"{table}.parquet")
        if args.check:
            print(f"  {table:28s} {at.num_rows:7,d} rows")
        else:
            pq.write_table(at, path, compression="zstd")
            size = os.path.getsize(path)
            total_bytes += size
            print(f"  {table:28s} {at.num_rows:7,d} rows  {size/1024:8.1f} KB")
        written.append(table)
        total_rows += at.num_rows

    check_complete(con, written)

    readme = os.path.join(args.out, "README.txt")
    viewfile = os.path.join(args.out, "views.sql")
    if args.check:
        notice(con, written)
        print("  README.txt (would be written)")
        print(f"  views.sql, {len(views(con))} views (would be written)")
    else:
        with open(readme, "w", encoding="utf-8", newline="\n") as f:
            f.write(notice(con, written))
        print("  README.txt")
        with open(viewfile, "w", encoding="utf-8", newline="\n") as f:
            f.write(views_sql(con))
        print(f"  views.sql, {len(views(con))} views")

    # Bundled with zipfile, not a `zip` binary. Whether zip is installed is a
    # property of whatever machine happens to be building, and one fewer
    # thing that has to be true is one fewer way for this to fail somewhere
    # nobody can read the log.
    if args.zip and not args.check:
        os.makedirs(os.path.dirname(os.path.abspath(args.zip)), exist_ok=True)
        with zipfile.ZipFile(args.zip, "w", zipfile.ZIP_DEFLATED,
                             compresslevel=9) as z:
            z.write(readme, "README.txt")
            z.write(viewfile, "views.sql")
            for table in written:
                z.write(os.path.join(args.out, f"{table}.parquet"),
                        f"{table}.parquet")
        print(f"  bundled {len(written)} files, README.txt and views.sql into {args.zip} "
              f"({os.path.getsize(args.zip)/1048576:.1f} MB)")

    print(f"\n  {len(written)} tables, {total_rows:,} rows"
          + (f", {total_bytes/1048576:.1f} MB in {args.out}"
             if not args.check else " (nothing written)"))
    for table, why in sorted(NOT_EXPORTED.items()):
        print(f"  not exported: {table} - {why}")


if __name__ == "__main__":
    main()
