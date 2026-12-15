#!/usr/bin/env python3
"""
What moved in the data between two releases, for the top of a release's notes.

"Should I take the new version?" is the question a dependant asks on every
release, and until SD-26 the release answered it with GitHub's generated
list of pull-request titles - at v2.24, over half of them about this
project's own tooling (SD-27, the service design critique of 2026-09-21). The answer is derivable: the
previous release's f1.db is committed at its tag, so release.yml compares it
with the one it has just built and verified, and this file writes what the
comparison found as a short Markdown section that leads the release body,
ahead of the generated list.

WHAT IT SAYS
    a headline    the annotated tag's one-line message, where the tag has
                  one: the one line a person writes, naming what the release
                  is for. A lightweight tag has none, and the section starts
                  at the next line
    results       how many more races have results, and which
    tables        how many of the shared tables moved, and any table or
                  column added or removed
    corrections   rows the previous release held in a core table that are
                  changed or gone: what a query might now answer differently
    every table   folded under the three, each table that moved with its two
                  counts

The comparison is tools/release_due.py's compare(), the same one that
decides a release is due, so the two cannot disagree about what moved: an id
the build may renumber is not compared, nor are the meta rows that date a
build or name its version.

NEVER A GATE
    A release is not refused because its notes could not be written. Where
    there is no earlier release, or its f1.db cannot be read, the section
    says so in one line instead, and release.yml writes a line of its own if
    this file fails outright, so the notes never go out silent.

    python3 tools/data_changelog.py previous v2.28 < tag-names
        prints the newest v* tag older than v2.28 among the names on stdin,
        one per line, or nothing where there is none
    python3 tools/data_changelog.py notes --since v2.27 --old old.db --new f1.db \\
            [--headline TEXT]
        prints the section; --since empty for a first release
"""
import argparse
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import release_due  # noqa: E402

TAG = re.compile(r"^v(\d+(?:\.\d+)*)$")

# Races named in the results line before the rest are counted.
NAMED = 4


def _version(tag):
    m = TAG.match(tag.strip())
    return tuple(int(p) for p in m.group(1).split(".")) if m else None


def previous_tag(tag, tags):
    """The newest v* tag in `tags` older than `tag` by version, or None. A
    name that is not v-and-numbers is passed over; so is `tag` itself."""
    this = _version(tag)
    if this is None:
        return None
    older = [(v, t.strip()) for t in tags if (v := _version(t)) is not None and v < this]
    return max(older)[1] if older else None


def new_races(old_path, new_path):
    """'year name' for each race with results in `new_path` and none in
    `old_path`; None where either database lacks the columns asked for.

    A race is matched on its id where both copies name `races` in
    meta.id_stability_stable, and on its ISO day otherwise - never on its
    round, which F1DB renumbers when a round is dropped (schema.sql, at
    races.on_f1db_calendar), so a race that had results already could be
    named for one that has them now. A race with no day is counted in the
    results line and not named."""
    con = sqlite3.connect(f"file:{new_path}?mode=ro", uri=True)
    try:
        con.execute("ATTACH DATABASE ? AS old", (f"file:{old_path}?mode=ro",))
        key = "r.id" if "races" in release_due._stable(con) else "r.date_iso"
        with_results = (f"SELECT {key} FROM {{s}}.races r WHERE r.id IN "
                        "(SELECT race_id FROM {s}.race_entries)")
        return [f"{year} {name}" for year, name in con.execute(
            f"SELECT r.year, r.name_used FROM main.races r WHERE {key} IN ("
            + with_results.format(s="main") + " EXCEPT " + with_results.format(s="old")
            + ") ORDER BY r.year, r.round")]
    except sqlite3.Error:
        return None
    finally:
        con.close()


def _n(count, noun):
    return f"{count:,} {noun}{'' if count == 1 else 's'}"


def _cell(text):
    return str(text).replace("|", "\\|").replace("<", "").replace(">", "")


def _career(fixed, new_results):
    """The caveat on the corrections line: career figures are columns of
    `drivers` and `constructors` alone, so it names those counts and no
    others, and only where a new result can have moved them."""
    tables = [t for t in ("drivers", "constructors") if t in fixed]
    if not (new_results and tables):
        return ""
    return (" The " + " and ".join(f"`{t}`" for t in tables)
            + " rows carry career figures, which move with "
            "each new result, so part of " + ("those counts" if len(tables) > 1 else "that count")
            + " may be that.")


def notes(since, diff, races, headline=None):
    """The section's lines, from release_due.compare()'s `diff` of the
    release `since` against this build and new_races()'s list."""
    lines = _head(f"since {since}", headline)

    before, after = diff["results"]
    if after > before:
        line = (f"- **Results.** {_n(after - before, 'more race')} with results, "
                f"{after:,} in all against {before:,}")
        if races:
            shown = ", ".join(races[:NAMED])
            more = len(races) - NAMED
            line += f": {shown}" + (f" and {more:,} more" if more > 0 else "")
        lines.append(line + ".")
    elif after == before:
        lines.append(f"- **Results.** No more races with results: {after:,}, as in {since}.")
    else:
        lines.append(f"- **Results.** {after:,} races with results, against {before:,} "
                     f"in {since}.")

    moved = [f"{sign}{_n(len(names), noun)} ({', '.join(names)})"
             for sign, names, noun in (
                 ("+", diff["tables_added"], "table"), ("-", diff["tables_removed"], "table"),
                 ("+", diff["columns_added"], "column"), ("-", diff["columns_removed"], "column"))
             if names]
    lines.append(f"- **Tables.** Rows moved in {len(diff['changed']):,} of the "
                 f"{diff['shared']:,} tables both releases hold; "
                 + ("the schema moved: " + "; ".join(moved) if moved
                    else "no table or column was added or removed") + ".")

    fixed = diff["corrections"]
    if fixed:
        lines.append(
            f"- **Corrections.** {_n(sum(fixed.values()), 'row')} that {since} held in a "
            "core table changed or gone, so a query reading them may now answer "
            "differently: " + ", ".join(f"`{t}` {n:,}" for t, n in sorted(fixed.items()))
            + "." + _career(fixed, after > before))
    else:
        lines.append(f"- **Corrections.** No row that {since} held in a core table has "
                     "changed or gone.")

    if diff["rows"]:
        lines += ["", "<details><summary>Every table that moved</summary>", "",
                  f"| Table | Rows new or changed | Rows of {since} changed or gone |",
                  "|---|--:|--:|"]
        lines += [f"| `{t}` | {added:,} | {gone:,} |"
                  for t, (added, gone) in sorted(diff["rows"].items())]
        lines += ["", "A row changed in place counts once in each column. Ids the build "
                  "may renumber are not compared, nor the `meta` rows that date a build "
                  "or name its version: `tools/release_due.py` says which.",
                  "", "</details>"]
    return lines


def _head(title, headline):
    lines = [f"## What moved in the data {title}", ""]
    if headline and headline.strip():
        lines += [f"**{_cell(headline.strip())}**", ""]
    return lines


def unavailable(since, why, headline=None):
    """The section's lines where nothing could be compared."""
    return (_head(f"since {since}" if since else "in this release", headline)
            + [f"Not compared: {why}."])


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip())
    sub = ap.add_subparsers(dest="command", required=True)
    prev = sub.add_parser("previous")
    prev.add_argument("tag")
    out = sub.add_parser("notes")
    out.add_argument("--since", default="")
    out.add_argument("--old", default="")
    out.add_argument("--new", required=True)
    out.add_argument("--headline", default="")
    args = ap.parse_args(argv)

    if args.command == "previous":
        found = previous_tag(args.tag, sys.stdin.read().split())
        if found:
            print(found)
        return 0

    if not args.since:
        lines = unavailable("", "there is no earlier release to compare it with",
                            args.headline)
    elif not (args.old and os.path.isfile(args.old)):
        lines = unavailable(args.since, f"the f1.db committed at {args.since} could not be read",
                            args.headline)
    else:
        try:
            diff = release_due.compare(args.old, args.new)
        except sqlite3.Error as e:
            lines = unavailable(args.since, f"the two databases could not be compared ({e})",
                                args.headline)
        else:
            lines = notes(args.since, diff, new_races(args.old, args.new), args.headline)
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
