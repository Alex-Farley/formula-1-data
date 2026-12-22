# -*- coding: utf-8 -*-
"""
Harvest which car each driver raced in each round, off the results table in
each Formula One car's own Wikipedia article (PM-09).

    python3 tools/wikichassis_fetch.py                 # every article, ~670 requests
    python3 tools/wikichassis_fetch.py --only lotus    # articles whose title matches
    python3 tools/wikichassis_fetch.py --cache DIR     # keep the wikitext, for reruns

Reads:   harvest/car_specs.txt   the article for each chassis, already proved
                                 against F1DB by tools/wikispec_fetch.py
         harvest/races.txt       the round each race article names
Writes:  harvest/chassis_rounds.txt   one row per driver per round per article
         harvest/chassis_rounds.log   every article, and what was refused

Why this source
---------------
F1DB records which chassis a constructor ran in a SEASON and which rounds
each driver ran for an entrant. It does not say which chassis ran in which
round, so where an entrant ran two designs - Gold Leaf Team Lotus with the
49C and the 72 in 1970 - the build leaves the chassis NULL (known_gaps #3
and #4). The season articles do not settle it either: their results table
names the winning constructor, not the car, and their entry table lists an
entrant's chassis for the year - 1970's gives Gold Leaf Team Lotus "49C, 72B,
72C" in one cell - without saying which raced where.

A car's own article does. Its "Complete Formula One World Championship
results" table has a row for every driver who raced THAT car, with one cell
per round: Rindt's row in the Lotus 72 article is blank at Monaco, because
he won Monaco in the 49C, and reads 1 at Zandvoort. That is per-round
chassis data, on pages the spec harvest has already matched to F1DB's
chassis one by one, under the licence class that harvest already cites
(SOURCE_LICENCE 11).

What this tool does and does not decide
---------------------------------------
It records what each table says and nothing more: the article, the year,
the round, the driver as the table names him, the row's chassis cell as
written, and the result in the cell. The build decides whether a row may
fill a chassis, and refuses it unless the result agrees with the classified
one and the chassis is one F1DB's entry list gives that driver's entrant in
that season (build.py, rule three of the chassis linkage).

The round is read from the race the column's header cell LINKS to, never
from the column's position: some tables leave out a race the car did not
run, which moves every column after it. A header that links to no race in
harvest/races.txt is refused, and so is every cell under it.
"""

import argparse
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HARVEST = os.path.join(ROOT, "harvest")

UA = ("formula-1-data (https://github.com/Alex-Farley/formula-1-data; "
      "per-round chassis harvest)")
RAW = "https://en.wikipedia.org/w/index.php?title={}&action=raw"
OUT = "chassis_rounds.txt"
LOG = "chassis_rounds.log"
COLUMNS = ["article", "year", "round", "driver", "chassis", "result"]

# The section the table sits under. Titles vary - "Complete Formula One World
# Championship results", "Complete Formula One results" with a "Championship
# results" subsection, "T51 World Championship Formula One results" - and the
# non-championship table usually follows under a heading of its own, which
# must never be read: its columns are races that are not rounds.
HEADING = re.compile(r"^(=+)\s*(.*?)\s*\1\s*$", re.M)
NON_CHAMPIONSHIP = re.compile(r"non[- ]?(world )?championship|non-?wc", re.I)


def fetch(title, delay, cache):
    if cache:
        path = os.path.join(cache, re.sub(r"[^\w.-]", "_", title) + ".wiki")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return f.read()
    url = RAW.format(urllib.parse.quote(title.replace(" ", "_"), safe="/:()',.!"))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    text = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                text = r.read().decode("utf-8", "replace")
                break
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 3:
                time.sleep(2 ** (attempt + 1))
                continue
            break
        except Exception:
            if attempt < 3:
                time.sleep(2 ** (attempt + 1))
                continue
            break
    time.sleep(delay)
    m = re.match(r"\s*#REDIRECT\s*\[\[([^\]#|]+)", text or "", re.I)
    if m:
        return fetch(m.group(1).strip(), delay, cache)
    if cache and text is not None:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    return text


# ------------------------------------------------------------------ tables

def _split_top(s, sep):
    """Split on `sep` outside [[...]] and {{...}}."""
    out, depth_l, depth_t, i, start = [], 0, 0, 0, 0
    while i < len(s):
        two = s[i:i + 2]
        if two == "[[":
            depth_l += 1
            i += 2
            continue
        if two == "]]" and depth_l:
            depth_l -= 1
            i += 2
            continue
        if two == "{{":
            depth_t += 1
            i += 2
            continue
        if two == "}}" and depth_t:
            depth_t -= 1
            i += 2
            continue
        if not depth_l and not depth_t and s.startswith(sep, i):
            out.append(s[start:i])
            i += len(sep)
            start = i
            continue
        i += 1
    out.append(s[start:])
    return out


def _cell(raw):
    """(attributes, content) of one cell's wikitext."""
    parts = _split_top(raw, "|")
    if len(parts) > 1 and "[[" not in parts[0] and "{{" not in parts[0] \
            and re.search(r"\w+\s*=", parts[0]):
        return parts[0], "|".join(parts[1:])
    return "", raw


def _span(attrs, name):
    m = re.search(name + r"\s*=\s*\"?(\d+)", attrs, re.I)
    return int(m.group(1)) if m else 1


def parse_table(text):
    """The rows of one wikitable as a grid, rowspans and colspans expanded.
    Each cell is (is_header, content)."""
    rows, cur = [], None
    for line in text.split("\n"):
        s = line.strip()
        if s.startswith("{|"):
            continue
        if s.startswith("|}"):
            break
        if s.startswith("|+"):
            continue
        if s.startswith("|-"):
            if cur is not None:
                rows.append(cur)
            cur = []
            continue
        if s.startswith("!") or s.startswith("|"):
            if cur is None:
                cur = []
            hdr = s.startswith("!")
            body = s[1:]
            pieces = _split_top(body, "!!" if hdr else "||")
            if hdr and len(pieces) == 1:
                pieces = _split_top(body, "||")
            for p in pieces:
                cur.append((hdr, p))
        elif cur:
            hdr, p = cur[-1]
            cur[-1] = (hdr, p + "\n" + line)
    if cur:
        rows.append(cur)

    grid, carry = [], {}
    for raw_row in rows:
        out, col = [], 0
        cells = list(raw_row)
        while cells or col in carry:
            if col in carry:
                left, val = carry[col]
                out.append(val)
                if left > 1:
                    carry[col] = (left - 1, val)
                else:
                    del carry[col]
                col += 1
                continue
            hdr, raw = cells.pop(0)
            attrs, content = _cell(raw)
            rs, cs = _span(attrs, "rowspan"), _span(attrs, "colspan")
            for _ in range(cs):
                out.append((hdr, content))
                if rs > 1:
                    carry[col] = (rs - 1, (hdr, content))
                col += 1
        grid.append(out)
    return grid


def plain(s):
    s = re.sub(r"<ref[^>]*/>", "", s)
    s = re.sub(r"<ref.*?</ref>", "", s, flags=re.S | re.I)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"\{\{\s*(ref|refn|efn|sfn|sup|cn|citation needed|note|tooltip)\b[^{}]*\}\}",
               "", s, flags=re.I)
    s = re.sub(r"\{\{\s*(flagicon|flag|nowrap|tire|tyre)[^{}]*\}\}", "", s, flags=re.I)
    s = re.sub(r"\{\{\s*abbr\s*\|([^|}]*)[^}]*\}\}", r"\1", s, flags=re.I)
    s = re.sub(r"\{\{\s*F1\s*\|\s*(\d{4})[^}]*\}\}", r"\1", s, flags=re.I)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</?\w+[^>]*>", "", s)
    s = s.replace("'''", "").replace("''", "")
    s = s.replace("&nbsp;", " ").replace("|", "/")
    return s


def link_target(s):
    m = re.search(r"\[\[([^\]|#]+)", s)
    return m.group(1).strip() if m else None


def result_text(s):
    t = plain(s)
    t = re.sub(r"[\u2020\u2021*§¶#]+", "", t)
    # An attribute the cell reader did not take for one leaves a bare pipe,
    # written as "/": nothing of a result.
    return " ".join(t.split()).strip(" /")


def fold(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().replace("-", " ").split())


# ------------------------------------------------------------------- main

def read_pipe(name):
    """(header columns or None, rows). A generated file is read by its
    header's column names, never by position: generated files gain columns.
    harvest/races.txt is written by hand and has no header."""
    cols, rows = None, []
    with open(os.path.join(HARVEST, name), encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("#"):
                if "|" in line:
                    cols = [re.split(r"\s{2,}", c.strip())[0]
                            for c in line.lstrip("# ").split("|")]
                continue
            if line.strip():
                rows.append(line.split("|"))
    return cols, rows


def championship_tables(text):
    """The wikitables under every results heading that is not the
    non-championship one, in page order."""
    heads = list(HEADING.finditer(text))
    out = []
    for i, h in enumerate(heads):
        title = h.group(2)
        if "result" not in title.lower() or NON_CHAMPIONSHIP.search(title):
            continue
        level = len(h.group(1))
        end = len(text)
        for h2 in heads[i + 1:]:
            if len(h2.group(1)) <= level or NON_CHAMPIONSHIP.search(h2.group(2)):
                end = h2.start()
                break
        body = text[h.end():end]
        for m in re.finditer(r"^\s*\{\|", body, re.M):
            out.append(body[m.start():])
    return out


def read_article(title, text, race_round, log):
    """Rows (year, round, driver, chassis, result) off one article."""
    rows = []
    for table in championship_tables(text):
        grid = parse_table(table)
        if not grid:
            continue
        head = [plain(c).strip().lower() for _h, c in grid[0]]

        def col(*names):
            for n in names:
                for i, h in enumerate(head):
                    if h == n or h.startswith(n):
                        return i
            return None
        c_year, c_drv = col("year", "season"), col("driver", "drivers")
        c_chassis = col("chassis", "car", "model")
        rounds = [i for i, h in enumerate(head) if re.fullmatch(r"\d{1,2}", h)]
        if c_year is None or c_drv is None or not rounds:
            log.append(f"{title}: a results table without Year, Driver and "
                       f"numbered round columns; skipped")
            continue
        year, races = None, {}
        for r in grid[1:]:
            if len(r) <= max(rounds):
                continue
            ym = re.search(r"(19[5-9]\d|20\d\d)", plain(r[c_year][1]))
            if not ym:
                continue
            y = int(ym.group(1))
            linked = {i: link_target(r[i][1]) for i in rounds}
            titled = {i: t for i, t in linked.items()
                      if t and re.match(r"\d{4} ", t)}
            if titled:
                year, races = y, {}
                for i, t in titled.items():
                    ty = int(t[:4])
                    rnd = race_round.get((ty, fold(t[5:])))
                    if ty != y or rnd is None:
                        log.append(f"{title}: {y} column {head[i]} links to "
                                   f"'{t}', which names no {y} round; its "
                                   f"cells are refused")
                        continue
                    races[i] = rnd
                continue
            if y != year:
                continue
            # A shared drive names both drivers in one cell; the build
            # matches a name to one entry, so a joined cell matches neither.
            driver = "; ".join(x.strip(" /") for x in
                               plain(r[c_drv][1]).split("\n") if x.strip(" /"))
            if not driver:
                continue
            chassis = ""
            if c_chassis is not None:
                chassis = "; ".join(x.strip() for x in plain(r[c_chassis][1])
                                    .split("\n") if x.strip())
            for i, rnd in races.items():
                res = result_text(r[i][1])
                if res:
                    rows.append((y, rnd, driver, chassis, res))
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="substring filter on the article title")
    ap.add_argument("--delay", type=float, default=0.15,
                    help="seconds between requests (default 0.15)")
    ap.add_argument("--cache", help="directory to keep fetched wikitext in")
    args = ap.parse_args()
    if args.cache:
        os.makedirs(args.cache, exist_ok=True)

    race_round, seen = {}, {}
    for year, rnd, name, *_ in read_pipe("races.txt")[1]:
        key = (int(year), fold(name))
        seen[key] = seen.get(key, 0) + 1
        race_round[key] = int(rnd)
    for key, n in seen.items():
        if n > 1:
            del race_round[key]          # two rounds of one name: refuse both

    cols, specs = read_pipe("car_specs.txt")
    if not cols or "article" not in cols:
        sys.exit("harvest/car_specs.txt has no article column; rerun "
                 "tools/wikispec_fetch.py")
    articles = sorted({r[cols.index("article")] for r in specs})
    if args.only:
        articles = [a for a in articles if args.only.lower() in a.lower()]

    out, log = [], []
    for n, title in enumerate(articles, 1):
        text = fetch(title, args.delay, args.cache)
        if text is None:
            log.append(f"{title}: could not be fetched")
            continue
        rows = read_article(title, text, race_round, log)
        if not rows:
            log.append(f"{title}: no championship results table read")
        for y, rnd, driver, chassis, res in rows:
            out.append((title, y, rnd, driver, chassis, res))
        if n % 50 == 0:
            print(f"  {n}/{len(articles)} articles, {len(out)} rows", flush=True)

    out = sorted(set(out), key=lambda r: (r[1], r[2], r[0], r[3], r[4], r[5]))
    for r in out:
        for v in r:
            if "|" in str(v) or "\n" in str(v):
                sys.exit(f"a field holds a delimiter: {r}")
    suffix = "" if not args.only else ".partial"
    with open(os.path.join(HARVEST, OUT + suffix), "w", encoding="utf-8") as f:
        f.write("# Generated by tools/wikichassis_fetch.py. Do not edit by hand.\n")
        f.write("# Source: the results table in each per-car article on "
                "en.wikipedia.org named in harvest/car_specs.txt. CC BY-SA 4.0.\n")
        f.write("# The round is the race the column header links to. The build "
                "takes a row only where it agrees with the classified result and "
                "F1DB's entry list; see build.py.\n")
        f.write("# " + "|".join(COLUMNS) + "\n")
        for r in out:
            f.write("|".join(str(v) for v in r) + "\n")
    with open(os.path.join(HARVEST, LOG + suffix), "w", encoding="utf-8") as f:
        f.write("# Written by tools/wikichassis_fetch.py: what was not read, and why.\n")
        for line in sorted(set(log)):
            f.write(line + "\n")
    print(f"{len(articles)} articles, {len(out)} rows, {len(set(log))} log lines")


if __name__ == "__main__":
    main()
