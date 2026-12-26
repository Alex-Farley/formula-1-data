"""
Refuse to export a database that may not be handed on.

A local f1.db is not always a publishable one: the timing loaders and
tools/geometry_overlay.py write into it, and what they write is FOM's,
Jolpica's or OpenStreetMap's. verify.py refuses that on the committed
artefact. This refuses it at the moment an export would write it out, and is
one module because export_json.py had no refusal while tools/parquet_export.py
did (CR-66); tools/facts_export.py runs it too (CR-148).
web/scripts/api.mjs applies the same rules in JavaScript, its citation rule
over the tables it serves.

Standard library only: export_json.py is part of `make all`.
"""
import sys

# Held empty in any publishable build; see docs/TIMING-ARCHITECTURE.md.
FOM_OWNED = ("laps", "stints", "race_timing", "race_control_messages")

# The one kind of `discrepancies` row a local loader writes, and no build does.
LOADER_KIND = "jolpica-result"


def tables(con):
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def refuse_unpublishable(con, what):
    """Stop before writing anything a licence does not allow us to hand on.

    `what` names the format being written, for the message.
    """
    for table in FOM_OWNED:
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        if n:
            sys.exit(
                f"REFUSED: {table} holds {n} rows of FOM-owned timing. This "
                f"database is a local copy, not a publishable one, and "
                f"{what} is a redistribution format. Rebuild without the "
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
    # discrepancies has no citation column, so the loop above cannot see a
    # row of it. The one kind a loader writes carries Jolpica's position in
    # derived_value, and the kind is what says so (CR-65).
    n = con.execute("SELECT COUNT(*) FROM discrepancies WHERE kind = ?",
                    (LOADER_KIND,)).fetchone()[0]
    if n:
        sys.exit(
            f"REFUSED: discrepancies holds {n} {LOADER_KIND} rows, each a "
            f"finishing position read from Jolpica-F1 by a local load "
            f"(tools/ergast_load.py). Rebuild (python3 build.py) and try "
            f"again.")
