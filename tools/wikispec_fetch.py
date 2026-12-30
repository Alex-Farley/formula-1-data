# -*- coding: utf-8 -*-
"""
Harvest Formula One car specifications from the per-car Wikipedia articles.

    python3 tools/wikispec_fetch.py                 # full run, ~700 requests
    python3 tools/wikispec_fetch.py --only ferrari  # chassis ids matching
    python3 tools/wikispec_fetch.py --limit 40      # a sample, for a trial

Reads:   harvest/chassis.txt, harvest/f1db_constructors.txt, harvest/entrants.txt
Writes:  harvest/car_specs.txt      the accepted rows
         harvest/car_specs.log      every page and chassis refused, and why;
                                    and, of the chassis accepted, the values
                                    dropped, the ones folded into another's
                                    article and the ones accepted by their
                                    entrants

There is no unified Formula One car specification dataset anywhere. F1DB's
chassis register is complete and carries no technical data at all. The
specifications exist only in the `{{Racing car}}` infobox on each car's own
article, whose fields map almost one-for-one onto this database's `cars`
schema. The 29 curated rows in data/cars.py were read off those pages by
hand; this does the same job at scale, without a person in the middle.

Why the article's own numbers cannot be trusted on their own
------------------------------------------------------------
Guessing that "Ferrari 312T2" is the article for the chassis F1DB calls
`ferrari-312t2` is inference, and inference is what put an invented
"Ferrari 125 F2" into the abandoned 1952 chassis harvest. The title is only a
candidate. A page is accepted only when the page itself agrees with two facts
this database already holds and did not get from Wikipedia:

  1. **Constructor.** The infobox `Constructor` must resolve to the same
     constructor F1DB assigns that chassis. This is the check the 1952
     harvest was missing: it constrains the identity of the car being
     described, which a race winner does not.

     Some articles leave that field out and name only who entered the car
     (`entrants`): the McLaren MCL40's did by 2026-12-30. An entrant is not
     a constructor - a customer team enters a car somebody else built - so
     it stands in only when `Constructor` is absent or empty, and only when
     every article `entrants` links to is, by its title, exactly a name F1DB
     holds for this chassis's constructor (compared by norm_team(), which
     sets aside words such as "Team" and "Engineering"). The sponsor's name
     in the text shown is never read, an `entrants` that links to nothing
     proves nothing, one holding a template that might link somewhere unread
     is refused, and each chassis accepted this way is logged (PM-81, ruled
     2026-12-30).
  2. **Years.** The years the infobox reports - `Debut`, and the seasons named
     in its championship fields - must fall inside the seasons F1DB records
     that chassis as entered, allowing one year either side for a car
     launched or last raced across a season boundary.
  3. **Name.** The article title must be a form of this chassis's
     constructor followed by this chassis's designation. The title is split
     into words. Some leading run of them must be a form of a name F1DB holds
     for the constructor, compared as a prefix in either direction: "Ferrari
     Tipo" is a form of Ferrari, "Mercedes-Benz" and "Mercedes-AMG" of
     Mercedes, "Hispania" of Hispania Racing Team. The comparison is of whole
     words, so "Barcelona" is not a form of BAR. The words after that run
     must then be the designation - exactly ("Red Bull Racing RB19"),
     followed by more words ("Mercedes-AMG F1 W11 EQ Performance"), with a
     single variant letter after a closing digit ("AGS JH25B" for the JH25),
     or cut back to the family ("Lotus 72" for the 72C, "Ferrari 312" for
     the 312/66). A title that is the chassis's full name passes as it
     stands.

     Wikipedia routinely documents a family on one page, so the title will
     not always be the chassis's own name, but it may not be a *different*
     car. This is what stops a candidate landing on a namesake: searching
     for "Ferrari 312/66" offers "Ferrari 312T" first, and 312t is neither
     31266 nor a family of it. A family is never cut inside a run of digits
     unless the designation itself breaks into words there (312/66), so
     "F1" is not a family of the F10, "24" of the 246, or "3" of the 33 -
     "Ferrari 156 F1", "Ferrari SF-24" and "Lotus 1-2-3" are all refused.
     Past the designation, the title must break at a word, so a
     one-letter designation cannot be read into a longer word: "English
     Racing Automobiles" is not the ERA A, and "Boron-11 ..." is not the
     Boro 001.

     Between the constructor's name and the designation a title may put
     only filler ("Tipo", "Type", "Racing", "Team", "Scuderia", "F1",
     "Formula", "One") or a word of the constructor as the page's own
     infobox spells or links it ("Benz" in "Mercedes-Benz in Formula One"),
     and after such a longer head the designation must follow exactly, never cut back to a family. So "Lotus 18/21" is not the
     21, "Lotus Elan 25" not the 25, "Ferrari 125 S" not the SF-23. The
     title's spelling of the constructor is still not the constructor
     evidence - check 1 is - so the infobox is parsed before this check
     runs, which costs nothing: the page has already been fetched.

     One title names two cars on purpose: "Alfa Romeo 158/159 Alfetta"
     covers the 158 and the 159. A slash-joined word counts as a list of
     models only when every item in it is itself the designation of one of
     the constructor's F1DB chassis and the joined word is not. The title
     then counts for each listed car exactly as if it named that car alone,
     with no family cut. So "Lotus 18/21" is still not the 21 (F1DB holds an
     18/21), and "Alfa Romeo 105/115 Series Coupes" is not a list at all.

Before any of the three, the infobox's `Category` must say Formula One. The
one exception is the two seasons the championship itself ran to Formula Two
rules: when Alfa Romeo withdrew after 1951 there were too few Formula One
cars to fill a grid, so the 1952 and 1953 World Championships were run for
Formula Two cars, and the articles on those cars rightly say "Formula Two" -
the Ferrari Tipo 500's was recategorised so on 2026-10-08. A category of
Formula Two is therefore accepted for a chassis F1DB records as entered in
1952 or 1953 (F2_SEASONS), and for no other: a Formula Two car run in the
Formula Two class of a later German Grand Prix is still refused. Such a page
still has to pass all three checks; the Ferrari 166 F2, entered in 1952 but
debuting in 1948, fails check 2.

A page failing any check is refused whole and logged. It is never
partially accepted, and a near miss is never nudged into a match.

Regulation limits are not measurements
--------------------------------------
Modern cars are documented far more thinly than historic ones: current-era
figures are competitive secrets, and most "weight" quoted for a modern car is
simply that season's regulation minimum. 2026's widely-circulated 768 kg,
3,400 mm and 1,900 mm are limits in the rules, not measurements of any
particular car.

Storing one in a per-car field would be inference presented as fact. So a
harvested weight or wheelbase that merely restates the season's regulation
limit is dropped, and the reason is logged. So is a track equal to the
season's maximum width: a track is measured between tyre centres, so it is
narrower than the car (DA-60). The limits themselves live in
`regulation_limits`, which is where a rule belongs.

The test is each chassis's own, against the seasons that chassis was entered.
A family article is one row for several chassis, so its row keeps the figure
if it survives for any of them, and build.py withdraws it from the others:
the BRM P160's 550 kg is the 1972 minimum, which says nothing of the P160
itself, a 1971 car, and is not kept for the P160B and P160C (DA-47).

That only catches the years a limit has actually been sourced for, and
`regulation_limits` is full of holes on purpose. The rest are caught in
build.py, offline, by a test this file cannot do: a figure several
*different constructors* quote identically in the same era is the rule they
were all built to. It runs there rather than here so that this file records
what the page said, and the database records what survived the checks. The consequence is that
going backwards yields much richer rows than starting at 2026, and the recent
rows are thin. That is the honest shape of the data, not a gap to pad.

A power note with no figure in it is not a power note
-----------------------------------------------------
Some articles leave the template's unfilled `NNN hp` in the `power` field, or
answer it with "See Table". Neither states a power, and seeing that needs
nothing but the value, so `power_note` is dropped here and the value logged.
build.py refuses the same thing again, because a harvest file is an input
like any other and the build is the guarantee.
"""
import argparse
import html
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HARVEST = os.path.join(ROOT, "harvest")

UA = ("formula-1-data/2.8 (https://github.com/Alex-Farley/formula-1-data; "
      "chassis specification harvest)")
RAW = "https://en.wikipedia.org/w/index.php?title={}&action=raw"
URL = "https://en.wikipedia.org/wiki/{}"

# Fields taken off the infobox, in the order they are written out.
# infobox key(s) -> output column. Keys are written with spaces: between
# 2026-10-26 and 2026-12-26 the articles' parameters were renamed, many only
# from a space to an underscore ("engine name" to "engine_name"), and
# parse_infobox() folds the two together (DA-59). "Type" became
# "transmission_type"; neither is read, because it says "manual" or
# "Longitudinal" of the gearbox and does not name it.
TEXT_FIELDS = [
    ("designers",    ["designer", "designers"]),
    ("chassis_type", ["chassis"]),
    ("susp_front",   ["front suspension", "suspension (front)"]),
    ("susp_rear",    ["rear suspension", "suspension (rear)"]),
    ("engine_name",  ["engine name", "engine"]),
    ("engine_config", ["configuration"]),
    ("aspiration",   ["turbo/na", "turbo / na", "aspiration"]),
    ("engine_position", ["engine position"]),
    ("gearbox",      ["gearbox name", "gearbox", "transmission"]),
    ("gears",        ["gears"]),
    ("brakes",       ["brakes"]),
    ("fuel",         ["fuel"]),
    ("lubricants",   ["lubricants"]),
    ("tyres",        ["tyres", "tires"]),
    ("predecessor",  ["predecessor"]),
    ("successor",    ["successor"]),
    ("debut",        ["debut"]),
    ("power_note",   ["power"]),
]
NUM_FIELDS = [
    ("capacity_cc",  ["capacity"],       "cc"),
    ("power_bhp",    ["power"],          "hp"),
    ("weight_kg",    ["weight"],         "kg"),
    ("wheelbase_mm", ["wheelbase"],      "mm"),
    # A single `track` field, which is what every article uses, is read by
    # track_ends() instead: it usually gives both ends, labelled.
    ("track_front_mm", ["front track"], "mm"),
    ("track_rear_mm",  ["rear track"],  "mm"),
    ("fuel_l",       ["fuel capacity"],  "l"),
]
# Published career figures. Not specifications - these are the numbers the
# database already derives from its own race records, and comparing the two
# is what proves a linkage rather than assuming it.
CAREER_FIELDS = [("races", ["races"]), ("wins", ["wins"]),
                 ("poles", ["poles"]),
                 ("fastest_laps", ["fastest laps"]),
                 ("podiums", ["podiums"]),
                 ("drivers_titles", ["drivers champ", "drivers championships"]),
                 ("constructors_titles", ["cons champ",
                                          "constructors championships"])]

COLUMNS = (["article", "chassis_ids", "constructor_id", "first_year", "last_year"]
           + [c for c, _ in TEXT_FIELDS]
           + [c for c, _, _ in NUM_FIELDS]
           + [c for c, _ in CAREER_FIELDS])

# Regulation limits that a modern article quotes as if they were the car's
# own figure: limits() reads each year's from REGULATION_LIMITS in
# data/technical.py, and LIMITED names the ones tested. Read here so the tool
# can drop the value at harvest time rather than storing it and hoping the
# build notices.
from_technical = os.path.join(ROOT, "data")
sys.path.insert(0, ROOT)


# The World Championship seasons run to Formula Two rules, in which a car
# whose infobox says Formula Two was a championship car (the category gate in
# main(), and the docstring above check 1).
F2_SEASONS = frozenset({1952, 1953})
# Whole words, so "Formula 2000" is not Formula Two.
F2_CATEGORY = re.compile(r"\bformula (two|2)\b")


def category_admits(category, entered):
    """Whether an infobox `Category` admits a chassis entered in `entered`."""
    c = category.lower()
    if "formula one" in c or "formula 1" in c:
        return True
    return bool(F2_CATEGORY.search(c)) and bool(F2_SEASONS & set(entered))


def limits():
    """year -> {field: value}, expanded over each row's stated span only."""
    from data import technical as X
    out = {}
    for lo, hi, field, value, _u, _n, _c, _s in X.REGULATION_LIMITS:
        for y in range(lo, (hi or lo) + 1):
            out.setdefault(y, {})[field] = value
    return out


# --------------------------------------------------------------- wikitext

# What may stand beside a separator and is no part of an item: a non-breaking
# space written as an entity is still a space.
_BESIDE = r"(?:[\s,;]|&nbsp;|&#160;)*"
# An entity, whose semicolon is not a separator. Two letters at least: the
# "&D;" of "R&D;" is not one.
_ENTITY = r"&(?:#\d+|#[xX][0-9A-Fa-f]+|[A-Za-z]{2,}\d*);"


def one_separator(s):
    """The items of a value parted by "; " and nothing else (CD-60).

    A `<br>` keeps whatever the page wrote around it - a space, the comma or
    semicolon that ended the item, a second `<br>` - so one list read
    "A ; B", the next "A; ; B" or "A,; B", and a list template's "A; B". The
    semicolon that closes an entity (`&ndash;`) is part of a character and is
    left alone.
    """
    return re.sub(f"{_BESIDE};{_BESIDE}|({_ENTITY})",
                  lambda m: m.group(1) or "; ", s)


def strip(value):
    """Turn an infobox value into plain text.

    Wikitext markup only. Anything this does not understand is left in place
    rather than guessed at, and shows up in the output where it can be seen.
    """
    if value is None:
        return None
    s = value
    s = re.sub(r"<ref[^>]*/>", "", s)
    s = re.sub(r"<ref.*?</ref>", "", s, flags=re.S | re.I)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"\{\{\s*(convert|cvt)\s*\|([^|}]+)\|([^|}]+)[^}]*\}\}",
               lambda m: m.group(2).strip() + " " + m.group(3).strip(), s, flags=re.I)
    # Templates that render nothing here. {{nowrap}} and {{small}} are not
    # among them: each renders the text it is given (DA-48).
    s = re.sub(r"\{\{\s*(flagicon|flag|nowrap[ _]+(?:begin|end)|nbsp|"
               r"citation needed|cn|efn|sfn|refn)[^{}]*\}\}", " ", s, flags=re.I)
    # remaining simple templates, innermost first: a list template renders
    # every item, anything else is taken as rendering its last parameter
    for _ in range(3):
        s = re.sub(r"\{\{[^{}]*\}\}", _template, s)
    s = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"<br\s*/?\s*>", "; ", s, flags=re.I)
    s = re.sub(r"</?(sup|sub|span|div|small|b|i)[^>]*>", "", s, flags=re.I)
    s = s.replace("'''", "").replace("''", "")
    s = re.sub(r"[|]", "/", s)          # the output file is pipe-delimited
    s = one_separator(re.sub(r"\s+", " ", s)).strip(" ;,\t")
    return s or None


# Templates that hold a footnote rather than the value: dropped, as strip()
# drops a <ref>.
FOOTNOTE_TEMPLATES = {"efn", "sfn", "refn", "citation needed", "cn"}

# Templates that render every item as a line of a list. Reading one as its
# last parameter, as every other template is read, kept only the last of the
# twelve designers of the RB18 to RB21 - Honda's engineer (PM-68).
LIST_TEMPLATES = {"ubl", "ublist", "unbulleted list", "plainlist", "plain list",
                  "flatlist", "flat list", "hlist", "bulleted list",
                  "collapsible list"}


def _params(body):
    """Split a template's body at its own pipes, not a link's."""
    parts, buf, depth = [], "", 0
    k = 0
    while k < len(body):
        if body.startswith("[[", k) or body.startswith("]]", k):
            depth += 1 if body[k] == "[" else -1
            buf += body[k:k + 2]
            k += 2
            continue
        if body[k] == "|" and depth == 0:
            parts.append(buf)
            buf = ""
        else:
            buf += body[k]
        k += 1
    parts.append(buf)
    return parts


def _template(m):
    """One innermost template, as the text it renders."""
    whole = m.group(0)
    parts = _params(whole[2:-2])
    name = parts[0].strip().lower()
    if name in ("ill", "interlanguage link") and len(parts) > 1:
        return parts[1]                 # the English name, not the link's
    if name in FOOTNOTE_TEMPLATES:
        # A footnote is not the value, and the regex in strip() that drops
        # one cannot see past a template inside it: the AMR22's fuel was
        # "Petronas E10" and a {{refn}} holding {{F1|2023}}, read as its
        # last parameter (CR-76). Innermost first, it is reached here.
        return " "
    if name in ("nowrap", "small"):
        # its one parameter, which a page must number when it holds a "="
        return re.sub(r"^\s*1\s*=", "", parts[1]) if len(parts) > 1 else " "
    if name not in LIST_TEMPLATES:
        # The last parameter split at the template's own pipes, not a
        # link's: "[[Saudi Aramco|Aramco]]" split at every pipe left
        # "Aramco]]" (CR-76).
        return parts[-1]
    items = []
    for p in parts[1:]:
        named = re.match(r"\s*([A-Za-z_][\w ]*|\d+)\s*=", p)
        if named:
            if not named.group(1).isdigit():
                continue                # title=, class=, style= ...
            p = p[named.end():]
        # {{plainlist}} carries its items as one bulleted parameter
        items += [i.strip() for i in re.split(r"(?:^|\n)\s*\*+", p)
                  if i.strip()]
    return "; ".join(items)


def role_with_name(s):
    """A designer's role kept in the item of the name it follows (DA-48).

    The Lotus 49's page breaks the line between the two, so "Colin Chapman"
    and "(Technical director)" came out as two designers.
    """
    return re.sub(r"\s*;\s*\(", " (", s) if s else s


def distinct_items(s):
    """A "; " list with a repeated item kept once, at its first place.

    The Mercedes F1 W03 and W04 infoboxes name David Jeffrey twice, once
    for each of two roles; with the roles dropped he was written out twice
    (PM-75). Items are compared whole, case and spacing aside, so a name
    kept with two different roles is two items still. The separators
    after each item kept are left as they came, which from strip() is "; ".
    """
    if not s:
        return s
    parts = re.split(r"(\s*;\s*)", s)
    out, seen = [parts[0]], {re.sub(r"\s+", " ", parts[0]).strip().lower()}
    held = None             # the separator after the last item kept
    for sep, item in zip(parts[1::2], parts[2::2]):
        key = re.sub(r"\s+", " ", item).strip().lower()
        if key and key in seen:
            held = held if held is not None else sep
            continue
        seen.add(key)
        out += [held if held is not None else sep, item]
        held = None
    return "".join(out)


# The least and most a track figure is taken to be, in mm (DA-49). When this
# was set the harvest's own ran from 1,153 to 2,000.
TRACK_MM = (1000, 2200)


def track_ends(raw):
    """(front, rear) in mm from an infobox's single `track` field.

    The articles put both ends in that one field, labelled before the figure
    ("Front: 1,702 mm; Rear: 1,600 mm", "F: ... R: ...") or after it
    ("1,540 mm (Front); 1,520 mm (Rear)", "1,450 mm/1,420 mm front/rear").
    Each end is read from its own label. A figure the page gives for both
    ends ("1,320 mm front and rear") is both. A figure with no label is the
    front and the rear is left None: the page has not said the two ends are
    equal, and copying the front into the rear is what PM-68 removed. Where
    the page gives a figure per variant, each end is the first one given.

    Three kinds of field are refused whole, (None, None): one that opens with
    two figures parted by a slash, under a "front/rear" or "front and rear"
    label, and is neither pair below; a pair whose first figure may be a season; and one
    that gives an end outside TRACK_MM (DA-49).
    """
    s = strip(raw)
    if not s:
        return None, None

    def mm(t):
        try:
            return float(t.replace(",", ""))
        except ValueError:
            return None
    # one track figure, never part of a longer number
    fig = r"(?<![\d.])(\d,?\d{3}(?:\.\d+)?)(?!\d)"

    def plausible(front, rear):
        if any(v is not None and not TRACK_MM[0] <= v <= TRACK_MM[1]
               for v in (front, rear)):
            return None, None
        return front, rear

    def read_pair(m):
        # "1950/1,420 mm": a first figure with no comma and no unit of its
        # own may be the season
        if re.match(r"(?:19[5-9]|20[0-4])\d\s*/", s[m.start(1):]):
            return None, None
        return plausible(mm(m.group(1)), mm(m.group(2)))
    pair = re.search(fig + r"\s*(?:mm)?\s*/\s*" + fig
                     + r"\s*mm\W*front\s*/\s*rear", s, re.I)
    if pair:
        return read_pair(pair)
    # and the same pair with its label first: "Front/rear: 1,450/1,420 mm",
    # the label standing before every figure, not after one (a year or an
    # engine size in the text before it is not a figure)
    pair = re.search(r"\bfront\s*/\s*(?:rear|back)\b(?:\s+tracks?\b)?"
                     r"(?:\s*\([^)]*\))?\W*"
                     + fig + r"\s*(?:mm)?\s*[/,]\s*" + fig + r"\s*mm", s, re.I)
    if pair and not re.search(r"\d\s*mm\b", s[:pair.start()], re.I):
        return read_pair(pair)
    # any other two figures parted by a slash (after a bracket, it may be:
    # "1,450 mm (57.1 in) / 1,420 mm") under a "front/rear" or "front and
    # rear" label are a pair in a form not known here, and neither of them is
    # both ends
    two = re.search(r"\d[\d,.]*\s*(?:mm)?\s*(?:\([^)]*\)\s*)?/"
                    r"\s*\d[\d,.]*\s*mm\b", s, re.I)
    if (two and re.search(r"\bfront\s*(?:/|and|&)\s*(?:rear|back)\b", s, re.I)
            and not re.search(r"\d\s*mm\b", s[:two.start()], re.I)):
        return None, None
    figs = list(re.finditer(r"(\d[\d,.]*)\s*mm\b", s, re.I))
    if not figs:
        return None, None
    # "front and rear" is one label naming both ends, wherever it stands:
    # read as two, the later word took the figure alone when the label came
    # first ("Front and rear: 1,320 mm" was a rear and no front). A
    # "front/rear" over two figures is the pair read above; over one, both.
    labels = []
    for m in re.finditer(r"\b(front\s*(?:and|&|/)\s*(?:rear|back))\b"
                         r"|\b(front|rear|back)\b|\b([FR])\s*:", s, re.I):
        word = (m.group(2) or m.group(3) or "").lower()
        labels.append((m.start(), "both" if m.group(1) else
                       "front" if word in ("front", "f") else "rear"))
    ends = {}

    def put(end, value):
        for k in (("front", "rear") if end == "both" else (end,)):
            ends.setdefault(k, value)
    if labels and labels[0][0] < figs[0].start():
        # labels before their figures; one holds until the next label
        for f in figs:
            put([k for at, k in labels if at < f.start()][-1], mm(f.group(1)))
    else:
        # labels after their figures, up to the next figure or `;`
        for i, f in enumerate(figs):
            stop = figs[i + 1].start() if i + 1 < len(figs) else len(s)
            seg = s[f.end():stop].split(";")[0]
            for at, k in labels:
                if f.end() <= at < f.end() + len(seg):
                    put(k, mm(f.group(1)))
        if not labels:
            ends["front"] = mm(figs[0].group(1))
    return plausible(ends.get("front"), ends.get("rear"))


def parse_infobox(text):
    """Return the {{Racing car}} / {{Infobox racing car}} parameters, lowercased
    keys to raw values, or None if the article has no such infobox.

    An underscore in a key is read as a space, so `engine_name` and
    `engine name` are one field (DA-59). Where a page gives both, an empty
    one does not hide a filled one.
    """
    m = re.search(r"\{\{\s*(Infobox[ _]racing[ _]car|Racing[ _]car)\s*(\||\n)",
                  text, re.I)
    if not m:
        return None
    i = m.start()
    depth, j = 0, i
    while j < len(text):
        if text.startswith("{{", j):
            depth += 1
            j += 2
        elif text.startswith("}}", j):
            depth -= 1
            j += 2
            if depth == 0:
                break
        else:
            j += 1
    body = text[i + 2:j - 2]
    # split on top-level pipes only
    parts, depth2, buf = [], 0, ""
    k = 0
    while k < len(body):
        c = body[k]
        if body.startswith("{{", k) or body.startswith("[[", k):
            depth2 += 1
            buf += body[k:k + 2]
            k += 2
            continue
        if body.startswith("}}", k) or body.startswith("]]", k):
            depth2 -= 1
            buf += body[k:k + 2]
            k += 2
            continue
        if c == "|" and depth2 == 0:
            parts.append(buf)
            buf = ""
        else:
            buf += c
        k += 1
    parts.append(buf)
    out = {}
    for p in parts[1:]:
        if "=" not in p:
            continue
        key, _, val = p.partition("=")
        key = " ".join(key.replace("_", " ").lower().split())
        val = val.strip()
        if val or key not in out:
            out[key] = val
    return out


def first(box, keys):
    for k in keys:
        if box.get(k):
            return box[k]
    return None


# Templates that work a figure out when the page is rendered. The wikitext
# holds the sum and not its answer: `{{sum|{{F1cstat|ALP|poles}}|0}}` read as
# its last parameter gave the Alpine A526 no poles where its page showed one
# (DA-38).
COMPUTED = re.compile(r"\{\{\s*(?:(?:sum|f1[a-z]*stat)\s*[|}]|#\w+:)", re.I)


def career(raw):
    """A published career figure, or None where the page does not state one.

    A template in a comment or a <ref> is not the figure, so both go first."""
    raw = re.sub(r"<!--.*?-->|<ref[^>]*/>|<ref.*?</ref>", "", raw or "", flags=re.S | re.I)
    if COMPUTED.search(raw):
        return None
    m = re.match(r"^\s*(\d+)", strip(raw) or "")
    return int(m.group(1)) if m else None


def number(box, keys, unit):
    """Pull a figure in `unit` out of an infobox value.

    Only a value the article states in that unit is taken. A weight given in
    pounds is not converted: a converted figure is a derived one, and this
    file is meant to record what the page says.
    """
    raw = first(box, keys)
    if raw is None:
        return None
    s = strip(raw)
    if not s:
        return None
    pat = {"cc": r"([\d,.]+)\s*cc\b",
           "hp": r"([\d,.]+)\s*(?:-|–|to)?\s*([\d,.]*)\s*(?:hp|bhp|PS)\b",
           "kg": r"([\d,.]+)\s*kg\b",
           "mm": r"([\d,.]+)\s*mm\b",
           "l": r"([\d,.]+)\s*(?:l|litres|liters)\b"}[unit]
    m = re.search(pat, s, re.I)
    if not m:
        return None
    def num(t):
        t = t.replace(",", "").strip()
        try:
            return float(t)
        except ValueError:
            return None
    v = num(m.group(1))
    if unit == "hp" and m.lastindex and m.group(2):
        # "500-515 hp": take the top of the range, which is what a published
        # peak-power figure means, and keep the full string in power_note.
        v = max(v or 0, num(m.group(2)) or 0) or None
    if v is None:
        return None
    return v


# The columns a regulation limit is quoted in, the regulation_limits field that
# holds the limit, and which kind it is.
LIMITED = (("weight_kg", "minimum_weight_kg", "minimum"),
           ("wheelbase_mm", "maximum_wheelbase_mm", "maximum"),
           ("track_front_mm", "maximum_width_mm", "maximum width"),
           ("track_rear_mm", "maximum_width_mm", "maximum width"))


def drop_limits(row, cid, title, reg, log):
    """Clear a figure that is a regulation limit of a season the row spans.

    Called with one chassis's own row, before it is folded into its
    article's, so `first_year` and `last_year` are that chassis's.
    """
    for y in range(row["first_year"], row["last_year"] + 1):
        for col, field, what in LIMITED:
            if row[col] and reg.get(y, {}).get(field) == row[col]:
                log.append(f"{cid}|{col} dropped|{title}: {row[col]} is the "
                           f"{y} regulation {what}, not a measurement")
                row[col] = None


def drop_numberless_power(row, cid, title, log):
    """Clear a `power_note` that names no number, and log what it said.

    An ASCII digit, as in build.py's _power_note() and verify.py's GLOB: a
    note this kept on the strength of a superscript two would be one the
    build then discards with nothing in the log to say so. Entities are read
    as the characters they name, as the build reads them, so the digits of
    `NNN&#160;hp` are not taken for a figure.
    """
    v = row["power_note"]
    if v and not re.search(r"[0-9]", html.unescape(v)):
        log.append(f"{cid}|power_note dropped|{title}: '{v}' names no number")
        row["power_note"] = None


def years_in(text):
    return {int(y) for y in re.findall(r"\b(19[3-9]\d|20[0-4]\d)\b", text or "")}


# --------------------------------------------------------------- checking

_DROP = re.compile(r"\b(scuderia|team|racing|grand prix|formula one|formula 1|"
                   r"f1|ltd|limited|gmbh|s\.?p\.?a|srl|sa|ag|inc|automobili|"
                   r"engineering|motorsport|cars?|the|and|of|works)\b")


def norm_team(s):
    if not s:
        return ""
    s = s.lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = _DROP.sub(" ", s)
    return " ".join(s.split())


# An article a value links to, by its title: [[Title]], [[Title|text]] and
# [[Title#Section]].
_LINKED = re.compile(r"\[\[\s*:?([^\]|#]*)")
# Templates that link to no article of their own beyond what is written
# inside them. Any other might ({{ill}} does, under some twenty names), and
# a link that cannot be read cannot be shown to be the constructor's.
# {{flagicon}} is left out because its flag links to the country.
_LINKS_NOTHING = LIST_TEMPLATES | FOOTNOTE_TEMPLATES | {
    "nowrap", "small", "smaller", "nbsp"}


def entrants_name_constructor(raw, names):
    """Check 1 where the infobox has no constructor: the titles `entrants`
    links to, or None where they do not all name this one.

    `raw` is the field as the page wrote it and `names` every name F1DB holds
    for the constructor. Every article linked must be exactly one of them
    after norm_team(); a field that links to none is no evidence, and one
    with a template not known to link nothing is refused (PM-81).
    """
    raw = re.sub(r"<!--.*?-->", "", raw or "", flags=re.S)
    raw = re.sub(r"<ref[^>]*/>", "", raw, flags=re.I)
    raw = re.sub(r"<ref.*?</ref>", "", raw, flags=re.S | re.I)
    for name in re.findall(r"\{\{([^{|}]*)", raw):
        if " ".join(name.replace("_", " ").lower().split()) \
                not in _LINKS_NOTHING:
            return None
    linked = [t.strip() for t in _LINKED.findall(raw)]
    want = {norm_team(n) for n in names} - {""}
    if linked and all(norm_team(t) in want for t in linked):
        return linked
    return None


def read_pipe_named(name):
    """Return (columns, rows-as-dicts), taking the column names from the last
    commented header line of the file. Generated files gain columns; reading
    them by position does not survive that."""
    cols, out = None, []
    with open(os.path.join(HARVEST, name), encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("#"):
                if "|" in line:
                    cols = [c.strip() for c in
                            line.lstrip("# ").split("   ")[0].split("|")]
                continue
            if not line.strip():
                continue
            parts = line.split("|")
            if cols is None:
                sys.exit(f"{name}: no column header")
            if len(parts) != len(cols):
                sys.exit(f"{name}: {len(parts)} fields, expected {len(cols)}")
            out.append(dict(zip(cols, parts)))
    return cols, out


def read_pipe(name):
    rows = []
    with open(os.path.join(HARVEST, name), encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            rows.append(line.split("|"))
    return rows


# ------------------------------------------------------------------ fetch

def fetch(title, session_delay=0.15):
    url = RAW.format(urllib.parse.quote(title.replace(" ", "_"), safe="/:()',.!"))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                time.sleep(session_delay)
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (429, 503) and attempt < 3:
                time.sleep(2 ** (attempt + 1))
                continue
            return None
        except Exception:
            if attempt < 3:
                time.sleep(2 ** (attempt + 1))
                continue
            return None
    return None


def slug(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def words(s):
    """A title's words, each reduced as slug() reduces a whole name.

    Split on spaces, hyphens, slashes and underscores, which is where
    Wikipedia puts a constructor/designation boundary: "Mercedes-AMG F1 W11",
    "Toro_Rosso_STR2", "Alfa Romeo 158/159 Alfetta".
    """
    return [w for w in (slug(x) for x in re.split(r"[\s/_\-]+", s or ""))
            if w]


def either_word_prefix(a, b):
    """Is one list of words the leading words of the other?"""
    n = min(len(a), len(b))
    return n > 0 and a[:n] == b[:n]


def designation(full, cons_short, name):
    """The chassis's designation, as a list of words.

    Taken from the full name with the constructor's name removed, because
    that is the spelling F1DB shows: the Boro chassis is `name` "1" and
    full name "Boro 001", and "1" would be read into any word that starts
    with a one. The short `name` is the fallback when the full name does not
    start with the constructor's.
    """
    fw, cw = words(full), words(cons_short)
    if cw and fw[:len(cw)] == cw and len(fw) > len(cw):
        return fw[len(cw):]
    return words(name)


def designation_follows(rest, parts, family=True):
    """Do the words `rest` open with the designation whose words are `parts`?

    Exactly, as a run of whole words; with one variant letter after a
    closing digit (JH25B for JH25); or cut back to a family (72 for 72C,
    312 for 312/66, 126C for 126CK). A family is never cut inside a run of
    digits, except where the designation itself breaks into words: F1 is not
    the F10's family, nor 24 the 246's. `family` False allows no cut at all.
    """
    want = "".join(parts)
    breaks, n = set(), 0
    for p in parts:
        n += len(p)
        breaks.add(n)
    cut = "".join(rest)
    if (family and cut and len(cut) < len(want) and want.startswith(cut)
            and (len(cut) in breaks
                 or not (cut[-1].isdigit() and want[len(cut)].isdigit()))):
        return True                        # a family page: "72" for 72C
    run = ""
    for w in rest:
        run += w
        if run == want:
            return True
        if (len(run) == len(want) + 1 and run.startswith(want)
                and want[-1].isdigit() and run[-1].isalpha()):
            return True
        if len(run) > len(want):
            return False
    return False


# Words a title may put between the constructor's name and the designation
# without naming anything else: "Ferrari Tipo 500", "Connaught Type A",
# "Scuderia Toro Rosso STR13".
FILLER = {"tipo", "type", "scuderia", "team", "racing", "f1", "formula", "one"}
# Never taken from the infobox as a spelling of the constructor.
_GLUE = {"in", "of", "the", "and", "a", "an"}


def listed_models(title, want, siblings):
    """`title` with a list of models cut down to the one that is `want`.

    A word such as "158/159" is a list only when every item is in
    `siblings` - the constructor's F1DB designations, each reduced to one
    slug - and the whole word is not. The listed item must be the
    designation exactly. Returns the rewritten title, or None.
    """
    if not siblings:
        return None
    chunks = re.split(r"([\s_]+)", title)
    for k, chunk in enumerate(chunks):
        items = [slug(x) for x in chunk.split("/")]
        if (len(items) < 2 or slug(chunk) in siblings
                or not all(x in siblings for x in items)):
            continue
        for x, raw in zip(items, chunk.split("/")):
            if x == want:
                return "".join(chunks[:k] + [raw] + chunks[k + 1:])
    return None


def name_is_form(title, full, name, cons_names, page_constructor=None,
                 siblings=()):
    """Check 3: is `title` a form of this constructor, then this designation?

    `cons_names` is every name F1DB holds for the chassis's constructor, its
    short name first. `page_constructor` is the infobox's Constructor value,
    whose words - "Benz" in "Mercedes-Benz" - may also stand between the
    constructor's name and the designation. Nothing else may: "Lotus 18/21"
    is not the 21, "Lotus Elan 25" is not the 25. `siblings` is the set of
    the constructor's designations, as slugs, which is what lets a list of
    models ("158/159") count for each car it lists; see listed_models().
    """
    if slug(title) == slug(full):
        return True
    want = designation(full, cons_names[0] if cons_names else "", name)
    alone = listed_models(title, "".join(want), siblings)
    if alone is not None and _form(alone, full, name, cons_names,
                                   page_constructor, family=False):
        return True
    return _form(title, full, name, cons_names, page_constructor)


def _form(title, full, name, cons_names, page_constructor, family=True):
    """name_is_form() for one title; `family` False forbids any family cut."""
    if slug(title) == slug(full):
        return True
    forms = [w for w in (words(c) for c in cons_names) if w]
    want = designation(full, cons_names[0] if cons_names else "", name)
    extra = FILLER | {w for w in words(page_constructor)
                      if w not in _GLUE and not any(c.isdigit() for c in w)}
    t = words(title)
    for i in range(1, len(t)):
        for f in forms:
            if not either_word_prefix(t[:i], f):
                continue
            if any(w not in extra for w in t[len(f):i]):
                continue
            # A head with words beyond the constructor's name ("Ferrari
            # Tipo") must be followed by the designation itself, not a cut
            # of it.
            if designation_follows(t[i:], want,
                                   family=family and i <= len(f)):
                return True
    return False


def candidates(full_name):
    """Titles worth trying for a chassis, most specific first.

    Mechanical only: the exact name, then the name cut back at each
    separator, then whatever Wikipedia's own search offers. No candidate is
    trusted - every one of them still has to pass all three checks - so the
    list can afford to be generous where the checks are strict.
    """
    out = [full_name]
    for sep in ("/", "-", " "):
        head = full_name.rsplit(sep, 1)[0].strip()
        if sep in full_name and len(head.split()) >= 2 and head not in out:
            out.append(head)
    return out


def search(term, limit=3):
    url = ("https://en.wikipedia.org/w/api.php?action=opensearch&format=json"
           "&limit=%d&search=%s" % (limit, urllib.parse.quote(term)))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        import json
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))[1]
    except Exception:
        return []


def resolve(title, seen=None):
    """Fetch an article, following redirects. Returns (final_title, text).

    The title is returned in page_title()'s one spelling, because main() keys
    an article's row on it: the STR2B's redirect names "Toro_Rosso_STR2", and
    the page was once written out twice for it (PM-58).
    """
    from data.harvest import page_title
    title = page_title(title)
    seen = seen or set()
    if title in seen or len(seen) > 4:
        return None, None
    seen.add(title)
    text = fetch(title)
    if text is None:
        return None, None
    m = re.match(r"\s*#REDIRECT\s*\[\[([^\]#|]+)", text, re.I)
    if m:
        return resolve(m.group(1).strip(), seen)
    return title, text


# ------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="substring filter on the chassis id")
    ap.add_argument("--limit", type=int, help="stop after N chassis")
    ap.add_argument("--delay", type=float, default=0.15,
                    help="seconds between requests (default 0.15)")
    args = ap.parse_args()

    chassis = [(c, k, n, f) for c, k, n, f in read_pipe("chassis.txt")]
    cons_name = {r[0]: (r[1], r[2]) for r in read_pipe("f1db_constructors.txt")}
    # Each constructor's designations, for check 3's list of models.
    siblings = {}
    for _c, k, n_, f in chassis:
        short = cons_name.get(k, ("",))[0]
        siblings.setdefault(k, set()).add("".join(designation(f, short, n_)))
    years = {}
    # Read the columns by name from the file's own header rather than by
    # position. A column was once added to entrants.txt and this loop went on
    # reading position 3, which had become the engine manufacturer - so every
    # chassis looked as though it had never entered a season and the whole
    # harvest returned nothing. Positional reads of a file someone else
    # generates are a standing trap.
    ent_cols, ent_rows = read_pipe_named("entrants.txt")
    need = {"year", "chassis_ids"}
    if not need <= set(ent_cols):
        sys.exit(f"entrants.txt header lacks {sorted(need - set(ent_cols))}; "
                 f"rerun tools/f1db_fetch.py")
    for row in ent_rows:
        for ch in (row["chassis_ids"] or "").split("+"):
            if ch:
                years.setdefault(ch, set()).add(int(row["year"]))
    reg = limits()

    if args.only:
        chassis = [c for c in chassis if args.only in c[0]]
    if args.limit:
        chassis = chassis[:args.limit]

    accepted, log = {}, []
    claimed = {}                     # article -> chassis ids resolved onto it
    for n, (cid, con_id, name, full) in enumerate(chassis, 1):
        if n % 25 == 0:
            print(f"  {n}/{len(chassis)}  {len(accepted)} accepted",
                  file=sys.stderr)
        entered = years.get(cid)
        if not entered:
            log.append(f"{cid}|never entered a championship season|{full}")
            continue
        lo, hi = min(entered), max(entered)

        tried, title, box = [], None, None
        for cand in candidates(full) + search(full):
            if cand in tried:
                continue
            tried.append(cand)
            t, body = resolve(cand)
            if body is None:
                continue
            # check 3: the article may be a family page, but not a
            # different car. The infobox is read first only for the words it
            # spells the constructor with; nothing else is taken from it
            # until the page has passed.
            b2 = parse_infobox(body)
            spelt = None
            if b2 and first(b2, ["constructor"]):
                # The text shown and the article it links to: the W196 page
                # shows "Mercedes" and links "Mercedes-Benz in Formula One".
                raw = re.sub(r"<ref.*?</ref>|<ref[^>]*/>", "",
                             first(b2, ["constructor"]), flags=re.S | re.I)
                spelt = " ".join([strip(raw) or ""]
                                 + re.findall(r"\[\[([^\]|#]+)", raw))
            if not name_is_form(t, full, name, cons_name.get(con_id, ()),
                                spelt, siblings.get(con_id, ())):
                log.append(f"{cid}|name disagrees|{t} is not a form of {full}")
                continue
            if b2 is None:
                log.append(f"{cid}|no racing-car infobox|{t}")
                continue
            title, box = t, b2
            break
        if box is None:
            if not any(l.startswith(cid + "|") for l in log):
                log.append(f"{cid}|no article|tried {', '.join(tried) or full}")
            continue
        category = strip(box.get("category") or "") or ""
        if not category_admits(category, entered):
            log.append(f"{cid}|infobox is not a Formula One car|{title} "
                       f"(category: {category or 'absent'})")
            continue

        # ---- check 1: the constructor the page names must be the one F1DB
        # gives this chassis. This is the constraint the abandoned chassis
        # harvest lacked.
        page_says = strip(first(box, ["constructor"]))
        page_team = norm_team(page_says)
        want = {norm_team(v) for v in cons_name.get(con_id, ())} - {""}
        by_entrants = None
        if not page_says:
            by_entrants = entrants_name_constructor(
                first(box, ["entrants"]), cons_name.get(con_id, ()))
        if not page_team and not by_entrants:
            log.append(f"{cid}|infobox names no constructor|{title}")
            continue
        if not by_entrants and not any(
                w and (w in page_team or page_team in w) for w in want):
            log.append(f"{cid}|constructor disagrees|{title}: page says "
                       f"'{page_team}', F1DB says {sorted(want)}")
            continue

        # ---- check 2: the years the page reports must sit inside the seasons
        # F1DB records this chassis as entered.
        page_years = years_in(strip(first(box, ["debut"])) or "")
        if page_years and not any(lo - 1 <= y <= hi + 1 for y in page_years):
            log.append(f"{cid}|years disagree|{title}: page debut "
                       f"{sorted(page_years)}, F1DB entered {lo}-{hi}")
            continue

        if by_entrants:
            log.append(f"{cid}|constructor read from entrants|{title}: links "
                       f"to {', '.join(by_entrants)}")

        row = {"article": title, "constructor_id": con_id,
               "first_year": lo, "last_year": hi}
        for col, keys in TEXT_FIELDS:
            row[col] = strip(first(box, keys))
        row["designers"] = distinct_items(role_with_name(row["designers"]))
        for col, keys, unit in NUM_FIELDS:
            row[col] = number(box, keys, unit)
        for col, keys in CAREER_FIELDS:
            row[col] = career(first(box, keys))

        # The single `track` field, where the page has no separate ends.
        if (not first(box, ["front track"]) and not first(box, ["rear track"])
                and first(box, ["track"])):
            row["track_front_mm"], row["track_rear_mm"] = track_ends(
                first(box, ["track"]))

        # ---- a regulation limit is not a measurement of this car
        drop_limits(row, cid, title, reg, log)

        # ---- nor is an unfilled placeholder a power figure
        drop_numberless_power(row, cid, title, log)

        if title in accepted:
            # A family article - Ferrari 312T covers 312T through 312T5.
            # Widen the span rather than writing the page out twice.
            prev = accepted[title]
            prev["first_year"] = min(prev["first_year"], lo)
            prev["last_year"] = max(prev["last_year"], hi)
            # One page, one figure: an empty one here that this chassis
            # holds was dropped as a limit of the other's seasons, not of
            # this one's (DA-47).
            for col, _field, _what in LIMITED:
                if prev[col] is None:
                    prev[col] = row[col]
            claimed[title].append(cid)
            log.append(f"{cid}|folded into {title}|shares the article")
            continue
        accepted[title] = row
        claimed[title] = [cid]

    stamp = time.strftime("%Y-%m-%d")
    with open(os.path.join(HARVEST, "car_specs.txt"), "w", encoding="utf-8") as f:
        f.write("# Generated by tools/wikispec_fetch.py on %s. "
                "Do not edit by hand.\n" % stamp)
        f.write("# Source: the per-car articles on en.wikipedia.org, "
                "{{Racing car}} infobox. CC BY-SA 4.0.\n")
        f.write("# Every row was checked against F1DB for constructor and "
                "seasons before it was written; see car_specs.log.\n")
        f.write("# " + "|".join(COLUMNS) + "\n")
        for title in sorted(accepted):
            row = accepted[title]
            row["chassis_ids"] = "+".join(sorted(claimed[title]))
            out = []
            for c in COLUMNS:
                v = row.get(c)
                if isinstance(v, float) and v == int(v):
                    v = int(v)
                out.append("" if v is None else str(v))
            f.write("|".join(out) + "\n")
    with open(os.path.join(HARVEST, "car_specs.log"), "w", encoding="utf-8") as f:
        f.write("# Generated by tools/wikispec_fetch.py on %s.\n" % stamp)
        f.write("# chassis_id|reason|detail — every page refused for a "
                "chassis, and every chassis not written to car_specs.txt, "
                "and why; and of those that were,\n"
                "# every value dropped, every one folded into another's "
                "article, and every one whose constructor was read from "
                "`entrants`.\n")
        for line in log:
            f.write(line + "\n")
    print(f"{len(accepted)} articles accepted from {len(chassis)} chassis; "
          f"{len(log)} entries in the log")


if __name__ == "__main__":
    main()
