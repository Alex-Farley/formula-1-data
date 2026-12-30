#!/usr/bin/env python3
"""
The derived-confidence rule, run read-only against the current database.

A SKETCH. It writes nothing. It exists to answer one question — if confidence
were derived rather than declared, what would change? — with numbers rather
than with an argument. See docs/DERIVED-CONFIDENCE.md.

The rule:

                  | no independent source | another source agreed
    --------------+-----------------------+----------------------
    official      | high                  | verified
    reference     | medium                | reference
    (unresolved)  | unverified            | unverified

Authority picks the pair; only a CROSS-SOURCE check picks which of the pair.
Internal consistency checks - referential, temporal, arithmetic, coverage -
keep the database honest but cannot raise a tier, because a self-consistent
database can be uniformly wrong. An open disagreement caps a row at 'medium'.

Since v2.16 AUTHORITY is real: it is read from source_registry, the
source_patterns table that resolves a row's free-text `source` to an entry,
and table_provenance for the tables that have no `source` column. Steps 1 and
2 of the doc are done, so this tool no longer stands in for them.

CONSTRAINT is measured too, since step 4 (PM-15): `checks` holds, for every
check that compared a value with a second source, SQL returning the rows it
compared and found in agreement. Until then this tool carried a hand-written
map that counted a table as constrained or not as a whole.

What is left to judgement is the GRAIN. A tier belongs to a row and a check
constrains one column of it, and here one column a second source agreed on is
enough for the row: a race entry whose fastest lap is F1DB's as well counts as
corroborated, finishing place and all. That is the most generous reading the
table allows, so the figures below are its ceiling. Step 5 has to choose.
"""
import os
import re
import sqlite3
import sys

DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "f1.db")


def constrained(con):
    """{table: {primary key of each row a cross check covers}}, and the names
    of the checks that did it, from `checks`."""
    covered, names = {}, {}
    for tbl, name, sql in con.execute(
            "SELECT tbl, name, constrains FROM checks WHERE kind = 'cross' ORDER BY id"):
        keys = {k for (k,) in con.execute(sql)}
        covered.setdefault(tbl, set()).update(keys)
        if keys:
            names.setdefault(tbl, set()).add(name)
    return covered, names


LADDER = ["verified", "high", "reference", "medium", "unverified",
          "catalogued"]


def authority(con, source, tbl):
    """A: official | reference | authored | model | forbidden | None.

    A row's own `source` first, by longest matching registry url then by
    source_patterns; failing that, the provenance declared for its table.
    """
    if source:
        best = None
        for sid, url, auth in con.execute(
                "SELECT id, url, authority FROM source_registry WHERE url IS NOT NULL"):
            u = url.rstrip("/")
            if source.startswith(u) and (best is None or len(u) > best[0]):
                best = (len(u), sid, auth)
        if best:
            return best[2], best[1]
        for pattern, sid, auth in con.execute(
                """SELECT p.pattern, p.source_id, s.authority FROM source_patterns p
                   JOIN source_registry s ON s.id = p.source_id ORDER BY p.id"""):
            if re.match(pattern, source):
                return auth, sid
    row = con.execute("""SELECT s.authority, s.id FROM table_provenance tp
        JOIN source_registry s ON s.id = tp.source_id WHERE tp.tbl = ?""",
        (tbl,)).fetchone()
    if row:
        return row[0], row[1]
    return None, None


def derive(auth, kind, contested, unconstrained=False):
    """The rule itself. `kind` is 'cross' or None: no other raises a tier."""
    if auth == "forbidden":
        return "REJECT"
    if auth is None:
        return "unverified"
    if unconstrained:
        # Nothing here can contradict the claim, whatever the source's
        # standing. A well-run API does not make a row checkable.
        return "unverified"
    if contested:
        return "medium"
    cross = kind == "cross"
    if auth == "authored":
        # No external source at all, so nothing can ever corroborate it and
        # the pair collapses to one tier. See source_registry id 18.
        return "medium"
    if auth == "official":
        return "verified" if cross else "high"
    return "reference" if cross else "medium"


def main():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row

    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    fact_tables = []
    for t in tables:
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{t}")')]
        if "confidence" in cols and t != "provenance":
            fact_tables.append((t, "source" in cols))

    print(f"\nDERIVED-CONFIDENCE SKETCH — {os.path.basename(DB)}")
    print("Read-only. Nothing is written.\n")
    covered, names = constrained(con)
    print(f"  {'table':24} {'rows':>6}  {'agree':>6} {'differ':>6}   derived tiers")
    print("  " + "-" * 76)

    agree_all = differ_all = total_all = 0
    moves = {}
    unsourced_high = 0

    for t, has_source in fact_tables:
        rows = con.execute(f'SELECT * FROM "{t}"').fetchall()
        if not rows:
            continue
        pk = [c[1] for c in con.execute(f'PRAGMA table_info("{t}")') if c[5]]
        keys = covered.get(t, set())
        row = con.execute("SELECT unconstrained FROM table_provenance WHERE tbl=?",
                          (t,)).fetchone()
        unconstrained = bool(row and row[0])
        tiers, agree, differ = {}, 0, 0
        for r in rows:
            src = r["source"] if has_source else None
            auth, _ = authority(con, src, t)
            cross = len(pk) == 1 and r[pk[0]] in keys
            new = derive(auth, "cross" if cross else None, False, unconstrained)
            old = r["confidence"]
            tiers[new] = tiers.get(new, 0) + 1
            if new == old:
                agree += 1
            else:
                differ += 1
                moves[(t, old, new)] = moves.get((t, old, new), 0) + 1
                if not has_source and old == "high":
                    unsourced_high += 1
        agree_all += agree
        differ_all += differ
        total_all += len(rows)
        shown = ", ".join(f"{k}:{v}" for k, v in
                          sorted(tiers.items(), key=lambda kv: LADDER.index(kv[0])
                                 if kv[0] in LADDER else 9))
        flag = "" if has_source else "  [via table_provenance]"
        print(f"  {t:24} {len(rows):6}  {agree:6} {differ:6}   {shown}{flag}")

    print("  " + "-" * 76)
    pct = 100 * agree_all / total_all if total_all else 0
    print(f"  {'TOTAL':24} {total_all:6}  {agree_all:6} {differ_all:6}   "
          f"{pct:.1f}% of stored tiers reproduced\n")

    print("WHAT WOULD MOVE, largest first\n")
    for (t, old, new), n in sorted(moves.items(), key=lambda kv: -kv[1])[:14]:
        direction = "DEMOTE" if (new in LADDER and old in LADDER
                                 and LADDER.index(new) > LADDER.index(old)) else "promote"
        print(f"  {n:6}  {t:22} {old:>10} -> {new:<10} {direction}")

    if unsourced_high:
        print(f"\n  {unsourced_high} rows sit at 'high' (may_publish=1) with no source")
        print("  column and no check that constrains them.\n")
    else:
        print("\n  No row sits at 'high' without a source behind it. The 333 that did")
        print("  were re-rated in v2.16 when the `authored` authority was added.\n")

    print("WHAT A SECOND SOURCE AGREED ON\n")
    for t in sorted(covered):
        total = con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        print(f"  {t:24} {len(covered[t]):6} of {total:6} rows, "
              f"by {len(names.get(t, ()))} check(s)")
    print("\nCAVEAT: a row counts as corroborated here when any one of its columns")
    print("was. Which columns a row's tier should rest on is a choice step 5 of")
    print("docs/DERIVED-CONFIDENCE.md has to make.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
