#!/usr/bin/env python3
"""
The rows of f1.db's data_dictionary: what a row of each table is, and what
schema.sql says of each column (DA-21).

    python3 tools/data_dictionary.py            -> a summary of f1.db's own
    python3 tools/data_dictionary.py races      -> what it says of one table

WHY THIS EXISTS
    SQLite keeps a CREATE statement from the word CREATE, so a comment above
    one is in schema.sql and in no published file: two thirds of the schema's
    prose, the statement of each table's grain included. build.py calls
    rows() and writes them; verify.py derives them again and compares, and
    counts schema.sql's comment lines itself to see that none was dropped.

HOW A COMMENT FINDS ITS ROW
    Above a CREATE TABLE or CREATE VIEW    that table or view
    Above a CREATE INDEX                   the table indexed, after a line
                                           naming the index
    Above the first statement of the file  the database
    Beside a column                        that column, with the lines under
                                           it that start at the same place
    On lines of its own among the columns  the next column
    Before a table constraint              the table, after a line quoting it,
                                           or naming its kind where it is long
    Last, with no column after it          the table
    Inside a view's SQL                    not here: sqlite_master and the
                                           Parquet bundle's views.sql have it

    A line such as `-- ------- people` is a heading and is nobody's. A comment
    with a heading or a blank line between it and the next statement does not
    say which statement it is about, so the build refuses it rather than
    giving it to whatever comes next; and a line among the columns that lines
    up neither with them nor with the comment above it is refused the same
    way. Two comments stacked above one statement cannot be told from one, so
    that is for whoever writes them to see.

THE GRAIN
    The last paragraph above every CREATE TABLE is

        -- Grain: one row per driver per race. Key: race_id, driver_id.

    and a table without one stops the build. The sentence is a person's; the
    key is checked against the rows, and against data/current.py ID_STABILITY
    where that publishes one.
"""
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# The row that describes the file, not a table in it.
DATABASE = "f1.db"

RULER = re.compile(r"^[-=]{5,}(\s+\S.*)?$")
GRAIN = re.compile(r"^Grain: (one row .+?)\. Key: (\w+(?:, \w+)*)\.$")
CREATE = re.compile(r"^CREATE\s+(?:UNIQUE\s+)?(TABLE|VIEW|INDEX)\s+(\w+)"
                    r"(?:\s+ON\s+(\w+))?", re.S)
CONSTRAINT = re.compile(r"^(CHECK|UNIQUE|PRIMARY KEY|FOREIGN KEY|CONSTRAINT)\b")

# The columns the head of schema.sql describes once for every table that has
# them, in the list that follows this line.
SHARED_HEAD = "Every fact table carries:"
SHARED = ("confidence", "source", "source_id", "cross_checked")


def split_comment(line):
    """(code, comment or None): the line cut at a `--` outside a string."""
    quoted = False
    for i, ch in enumerate(line):
        if ch == "'":
            quoted = not quoted
        elif ch == "-" and not quoted and line[i:i + 2] == "--":
            return line[:i], line[i + 2:]
    return line, None


def _text(comment):
    """A comment's words: the space after `--` gone, deeper indents kept."""
    return (comment[1:] if comment.startswith(" ") else comment).rstrip()


def _join(lines):
    """Comment lines as one text: paragraphs one blank line apart, and no
    blank line at either end."""
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n")


def _depth(code):
    bare = re.sub(r"'[^']*'", "", code)
    return bare.count("(") - bare.count(")")


def read(schema):
    """schema.sql's text as {(object, column or None): [comment, ...]}, each
    object's comments in the order the file has them."""
    said, above, broken = {}, [], None
    lines = schema.split("\n")
    i = 0

    def say(key, text):
        if text:
            said.setdefault(key, []).append(text)

    first = True
    while i < len(lines):
        line = lines[i]
        if line.startswith("--"):
            text = _text(line[2:])
            heading = RULER.match(text)
            if heading and heading.group(1):
                broken = broken or (i + 1 if _join(above) else None)
            else:
                above.append("" if heading else text)   # a bare rule is a break
            i += 1
            continue
        if not line.strip():
            if _join(above) and broken is None:
                broken = i + 1
            i += 1
            continue

        # A statement, to the line its semicolon ends.
        start = i
        while not split_comment(lines[i])[0].rstrip().endswith(";"):
            i += 1
            if i == len(lines):
                raise SystemExit(f"schema.sql:{start + 1}: a statement with no end")
        i += 1
        body = lines[start:i]
        made = CREATE.match("\n".join(body))
        if made is None:
            if not first:
                raise SystemExit(f"schema.sql:{start + 1}: not a CREATE statement: {line}")
            # The one statement above the tables, which the head of the file
            # is written over with a blank line between.
            owner, broken = DATABASE, None
        else:
            owner = made.group(3) if made.group(1) == "INDEX" else made.group(2)
        if broken:
            raise SystemExit(
                f"schema.sql:{broken}: a comment is cut off from {owner} by a blank line "
                f"or a heading, so data_dictionary cannot say what it is about. Move it "
                f"to the statement it describes.")
        text = _join(above)
        if text and made and made.group(1) == "INDEX":
            text = f"The index {made.group(2)}:\n{text}"
        say((owner, None), text)
        above, first = [], False
        if made and made.group(1) == "TABLE":
            for column, text in _columns(body, start + 1):
                say((owner, column), text)
    if _join(above):
        raise SystemExit("schema.sql: it ends in a comment above no statement")
    return said


def _columns(body, at):
    """[(column or None, comment)] from one CREATE TABLE's lines, the first
    of them line `at` of the file."""
    out, waiting, column, beside = [], [], None, None
    depth = _depth(split_comment(body[0])[0])
    ended = True                # the last definition had its comma
    for n, line in enumerate(body[1:], at + 1):
        code, comment = split_comment(line)
        if not code.strip():
            if comment is None:
                continue
            if beside is not None and len(code) == beside:
                out[-1][1].append(_text(comment))       # runs on from the line above
            elif ended and len(code) != 4:
                raise SystemExit(f"schema.sql:{n}: a comment that lines up with neither "
                                 f"the columns nor the comment above it, so it is not "
                                 f"clear which column it is about")
            elif ended:
                waiting.append(_text(comment))
                beside = None
            else:
                out.append((column, [_text(comment)]))  # inside a definition
                beside = len(code)
            continue
        word = code.strip()
        if ended and not word.startswith(")"):
            column = None if CONSTRAINT.match(word) else re.match(r"\w+", word).group()
        if word.startswith(")") and depth == 1:
            column = None
        if waiting:
            rule = CONSTRAINT.match(word)
            if rule:
                whole = word.rstrip(",") if _depth(code) == 0 else f"A {rule.group(1)}"
                waiting = [f"{whole}:", *waiting]
            out.append((column, waiting))
            waiting = []
        beside = None
        if comment is not None:
            text = _text(comment)
            value = re.match(r"'[^']*'", word)
            if value and depth > 1:                     # one value of a list
                text = f"{value.group()}: {text}"
            out.append((column, [text]))
            beside = len(code)
        depth += _depth(code)
        ended = depth == 1 and code.rstrip().endswith(",")
    if waiting:
        out.append((None, waiting))
    return [(c, _join(text)) for c, text in out]


def shared(said):
    """What the head of the file says of the columns most tables carry."""
    head = _join(said.get((DATABASE, None), [])).split("\n")
    if SHARED_HEAD not in head:
        raise SystemExit(f"schema.sql: its head no longer says '{SHARED_HEAD}'")
    out, name = {}, None
    for line in head[head.index(SHARED_HEAD) + 1:]:
        entry = re.match(r"^  (\w+)\s+(\S.*)$", line)
        if entry:
            name = entry.group(1)
            out[name] = [entry.group(2)]
        elif line.strip() and name:
            out[name].append(line.strip())
        else:
            break
    if sorted(out) != sorted(SHARED):
        raise SystemExit(f"schema.sql: '{SHARED_HEAD}' lists {', '.join(sorted(out))}; "
                         f"tools/data_dictionary.py expects {', '.join(sorted(SHARED))}")
    return {c: "\n".join(text) for c, text in out.items()}


def _grain(table, texts):
    """(grain, key, the texts without it), from the end of the comment above
    a table."""
    for n, text in enumerate(texts):
        paragraphs = text.split("\n\n")
        found = GRAIN.match(" ".join(paragraphs[-1].split()))
        if found:
            rest = "\n\n".join(paragraphs[:-1])
            return (*found.groups(), texts[:n] + ([rest] if rest else []) + texts[n + 1:])
    raise SystemExit(f"schema.sql: {table} does not say what one row of it is. End the "
                     f"comment above it with a paragraph of its own: '-- Grain: one row "
                     f"per ... . Key: column, column.'")


def rows(con, schema):
    """[(tbl, position, col, kind, grain, grain_key, type, nullable,
    description)], in the order the database made its tables and then its
    views. The objects and columns are SQLite's; the words are `schema`'s,
    which is schema.sql's text."""
    said = read(schema)
    common = shared(said)
    out = [(DATABASE, 0, None, "database", None, None, None, None,
            "\n\n".join(said.pop((DATABASE, None))))]
    for name, kind in con.execute(
            "SELECT name, type FROM sqlite_master WHERE type IN ('table', 'view') "
            "AND name NOT LIKE 'sqlite_%' ORDER BY type, rowid").fetchall():
        info = con.execute(f'PRAGMA table_info("{name}")').fetchall()
        names = [c[1] for c in info]
        texts, grain, key = said.pop((name, None), []), None, None
        if kind == "table":
            grain, key, texts = _grain(name, texts)
            strange = [c for c in key.split(", ") if c not in names]
            if strange:
                raise SystemExit(f"schema.sql: {name}'s grain is keyed on "
                                 f"{', '.join(strange)}, which it has no column of")
        out.append((name, 0, None, kind, grain, key, None, None,
                    "\n\n".join(texts) or None))
        for at, (_, col, declared, notnull, _, pk) in enumerate(info, 1):
            text = "\n\n".join(said.pop((name, col), [])) or None
            # A citation: `source` here is one, where source_registry's is a
            # source's name; and `source_id` is the entry that one resolves to.
            cites = "source" in names and name != "source_registry"
            if kind == "table" and text is None and (
                    col in ("confidence", "cross_checked") or (cites and col in ("source", "source_id"))):
                text = common[col]
            nullable = int(not (notnull or pk)) if kind == "table" else None
            out.append((name, at, col, kind, None, None, declared or None, nullable, text))
    if said:
        raise SystemExit("schema.sql: a comment is about "
                         + ", ".join(t if c is None else f"{t}.{c}" for t, c in said)
                         + ", which the database does not have")
    return out


def main(argv):
    con = sqlite3.connect(f"file:{os.path.join(ROOT, 'f1.db')}?mode=ro", uri=True)
    if argv:
        found = con.execute("SELECT position, col, grain, grain_key, type, description "
                            "FROM data_dictionary WHERE tbl = ? ORDER BY position",
                            (argv[0],)).fetchall()
        if not found:
            raise SystemExit(f"data_dictionary has no {argv[0]}")
        for position, col, grain, key, type_, text in found:
            print(f"{col} {type_ or ''}".rstrip() if position else argv[0]
                  + (f": {grain} ({key})" if grain else ""))
            if text:
                print("    " + text.replace("\n", "\n    "))
        return
    for kind, objects, columns, described in con.execute(
            """SELECT kind, SUM(position = 0), SUM(position > 0),
                      SUM(position > 0 AND description IS NOT NULL)
                 FROM data_dictionary GROUP BY kind ORDER BY kind"""):
        print(f"{kind}: {objects}, {columns} columns, {described} of them described")


if __name__ == "__main__":
    main(sys.argv[1:])
