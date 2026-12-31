# Commercial readiness

Whether every row in the committed database is one this project may publish,
and what the answer rests on.

`ATTRIBUTION.md` records where the data came from and what each source's
licence requires. This file records the *reading* — which rows were examined,
what they were found to contain, and which of those findings are now enforced
by the build rather than by anyone's memory.

**This is a description of the licences involved, not legal advice.**

---

## The short answer

    ./f1 licences

Of the <!-- fig:sourced_rows -->180,846<!-- /fig --> sourced rows, <!-- fig:yes_share -->99.6%<!-- /fig --> carry a licence that permits
redistribution outright. The remaining <!-- fig:facts_only_share -->0.4%<!-- /fig --> cite an official source as the
**authority for a fact** and hold none of that source's prose. Nothing in the
committed database may not be published.

| Class | Rows | Share |
|---|---:|---:|
| `yes` — redistributable on the terms given | <!-- fig:yes_rows -->180,057<!-- /fig --> | <!-- fig:yes_share -->99.6%<!-- /fig --> |
| `facts-only` — the facts, not the expression | <!-- fig:facts_only_rows -->789<!-- /fig --> | <!-- fig:facts_only_share -->0.4%<!-- /fig --> |
| `no` — not redistributable | <!-- fig:no_rows -->0<!-- /fig --> | <!-- fig:no_share -->0.0%<!-- /fig --> |

---

## What was read

In this database, <!-- fig:facts_only_rows -->789<!-- /fig --> rows cite `formula1.com` (<!-- fig:facts_only_formula1 -->652<!-- /fig -->) or `fia.com` (<!-- fig:facts_only_fia -->137<!-- /fig -->), the two sources whose
licences are "FOM copyright; no reuse licence" and "FIA copyright; published
for reference, not redistribution". Every one was examined and classified as
either

- **(a) a bare fact citing an authority** — keep. Facts are not
  copyrightable, and restating one is not redistribution; or
- **(b) text following the source's expression** — rewrite.

**All <!-- fig:facts_only_rows -->789<!-- /fig --> are (a). None is (b).** The breakdown, across <!-- fig:facts_only_tables -->14<!-- /fig --> tables — every
figure here is a span `tools/readme_figures.py` writes from the database and
`verify.py` checks. Two guards hold the list to the database: the writer
refuses to run while a facts-only row sits in a table not listed here, and
every listed table's figure must appear in this document or the build
fails — so a row nobody has read cannot be counted as read:

| Table | Rows | Source | What the row holds | Prose |
|---|---:|---|---|---|
| `drivers` | <!-- fig:fo_drivers -->118<!-- /fig --> | formula1.com | names, dates, career totals | `notes` |
| `circuits` | <!-- fig:fo_circuits -->33<!-- /fig --> | formula1.com | length, turns, GP count of the circuits raced from 2019; the race page each cites gives the length, and the turns are the register's (`CR-130`) | `notes`, `characteristics` |
| `seasons` | <!-- fig:fo_seasons -->78<!-- /fig --> | formula1.com, fia.com | champion, points, rounds | `notes` |
| `standings` | <!-- fig:fo_standings -->65<!-- /fig --> | formula1.com | 2025 final, 2026 current | — |
| `constructors` | <!-- fig:fo_constructors -->55<!-- /fig --> | formula1.com | register facts | `notes` |
| `races` | <!-- fig:fo_races -->71<!-- /fig --> | formula1.com | 2025–27 calendar | — |
| `race_entries` | <!-- fig:fo_race_entries -->36<!-- /fig --> | formula1.com | 2025–26 race winners | — |
| `regulation_changes` | <!-- fig:fo_regulation_changes -->75<!-- /fig --> | fia.com | year, category | `detail`, `impact` |
| `regulation_limits` | <!-- fig:fo_regulation_limits -->39<!-- /fig --> | fia.com | numeric limits | `note` |
| `qualifying_formats` | <!-- fig:fo_qualifying_formats -->22<!-- /fig --> | fia.com, formula1.com | how each grid was set from 1996: the period, format, sessions counted and whether a 107% limit applied | `note` |
| `tie_breaks` | <!-- fig:fo_tie_breaks -->3<!-- /fig --> | fia.com | how a tie on points was settled from 2009: the period, the article and what was counted | `rule` |
| `sessions` | <!-- fig:fo_sessions -->115<!-- /fig --> | formula1.com | 2026 session start times (UTC) and circuit zone | — |
| `season_entries` | <!-- fig:fo_season_entries -->23<!-- /fig --> | formula1.com | the <!-- fig:current_entries_year -->2026<!-- /fig --> entry list as declared: each driver's team, car and power unit by name, number, and race or reserve seat | — |
| `claims` | <!-- fig:fo_claims -->56<!-- /fig --> | formula1.com | career wins, poles and podiums of seven 2026 drivers, one figure a row, as their driver pages gave them on the fetch `drivers.stats_as_of` dates — the figures `drivers` carries as `*_external`, with the source of each; and the circuit and weekend of each 2026 round whose row cites the results page, from the calendar page (CR-38) | — |

The prose columns in the right-hand column are **written for this project**,
not taken from FOM or the FIA — `ATTRIBUTION.md` records regulations, safety,
technical and glossary text as "written for this project from general
knowledge", and the `qualifying_formats` notes are written for it from the
regulations and from formula1.com's history of the formats. They carry a separate obligation, from Wikipedia and not from
these sources, and are the subject of the prose pass rather than this one.
The `tie_breaks` rules are written for it from the regulations too, but the
prose pass has not read them, so `tools/facts_artefact.py` leaves them out
of the facts artefact (UNGRANTED).

### The timetable: a whole season from one source, read as facts-only

`sessions` holds the start time of every 2026 session, read from
formula1.com's 23 race pages (`LV-02`, #91). It is the first facts-only use
that takes the whole of one upstream set rather than single facts each
cross-checked elsewhere, and the class's own limit — no substantial
extraction of the source's database — was read for it, by the maintainer on
2026-09-12 (`LV-04`): a race weekend's session times are a public schedule
that the sport's promoter and the FIA both publish for every event, not a
compilation whose value lies in the collecting; each start is a single fact
the FIA's own event timetable states in the same terms; and the per-season
refresh reads the schedule as published, five rows an event, nothing else
from the pages. On that reading the rows are facts restated, and the FIA
timetable is the independent check still owed (`known_gaps` #15). The same
reading covers `/f1.ics` (`SD-28`, #489), which offers those rows and the next
season's announced weekends as a calendar to subscribe to: ruled by the
maintainer on 2026-12-30 (`PM-102`, #1605). If the reading is ever doubted,
the fallback is the FIA's per-event documents, which carry the same figures.

### The <!-- fig:fo_current_season_rows -->172<!-- /fig --> rows that look redundant and are not

`races` (<!-- fig:fo_races -->71<!-- /fig -->), `race_entries` (<!-- fig:fo_race_entries -->36<!-- /fig -->) and `standings` (<!-- fig:fo_standings -->65<!-- /fig -->) cover 2025 and 2026,
with the announced 2027 calendar adding a `races` row an event and nothing
else, and F1DB covers both run seasons under CC BY 4.0. It is tempting to read these as
a redundant hand-maintained copy and delete them.

That would remove a check rather than a liability. Wikipedia's harvest —
`harvest/races.txt` — **stops at 2024**. For 2025 and 2026 there is no second
opinion on who won a race except these rows. They are what makes F1DB's two
most recent seasons checkable at all, and the winner cross-check that refuses
a race whole on disagreement depends on them.

They stay, and the reason they stay is worth stating: a `facts-only` source
used as an independent check is doing the job this project's verification
model is built around.

---

## What is enforced, and where

The reading above is a snapshot. These are the parts that survive it.

| Rule | Where | Fails on |
|---|---|---|
| Every registry entry has a licence class | `build.py` | an unclassified source |
| Entries sharing a host agree on terms | `verify.py` | two classes for one domain |
| Every cited source is classified | `verify.py` | a source nobody has judged |
| No row cites a `no` source | `verify.py` | a CC BY-NC or FOM citation |
| Four FOM tables are empty | `verify.py` | committed timing data |
| Pit stops and radio are by source | `verify.py` | a `fastf1` or `jolpica` row |
| No `discrepancies` row holds a Jolpica position | `verify.py` | a `jolpica-result` row |
| `f1.db` carries no ODbL geometry | `verify.py` | a merged local copy published |
| The committed database, before rebuild | CI | any of the above, committed |
| Every surface showing a Commons photograph takes the one credit | `web` convention test | an `<img>` bypassing the credit |
| Renderer and build agree on attribution | `web` smoke test | credit shown as anonymous |

`verify.py --redistribution-only` runs the licence section against any
database in about a second. CI runs it against the **committed** `f1.db`
before `build.py` overwrites it, which is the only moment a bad commit can be
caught.

`F1_LOCAL_TIMING=1` downgrades to warnings the checks on what a loader or the
geometry overlay writes, for anyone who has deliberately loaded either onto a
local copy. The load is legitimate;
the resulting file is not theirs to publish. Never set it in CI.

---

## Decided: ODbL is a separate file

**The centrelines are no longer in `f1.db`.**

ODbL 1.0 is share-alike *and* carries a database right, and — unlike every
other licence here — it reaches the **whole database** its data lands in. A
database derived from an ODbL one is a *Derivative Database* and must itself
be published under ODbL. Confining the rows to a single table was never
enough, because the table is inside the database: twenty-five centrelines
would have set the licence of 117,000 rows that have nothing to do with them.

`build.py` now writes them to **`f1-geometry.db`**, published beside `f1.db`.
ODbL draws exactly this line: two independent databases distributed alongside
each other are a *Collective Database*, which it explicitly does not treat as
derivative, so the obligation follows the file it belongs to and stops there.

| | |
|---|---|
| `f1.db` | no OpenStreetMap data of any kind. CC BY-SA, as before |
| `f1-geometry.db` | the 25 centrelines, ODbL 1.0, © OpenStreetMap contributors |
| Want the maps locally? | `python3 tools/geometry_overlay.py --apply` |
| The website | merges the two **in the reader's browser** |

Nothing was weakened to achieve it. The re-measurement that catches Monaco's
relation reading 12% long still runs on every build — `verify.py` attaches the
overlay and checks it exactly as it did when the rows shipped inside `f1.db`.
A copy with the overlay merged *is* a Derivative Database, which is a perfectly
ordinary thing to hold and simply not the file to publish; `verify.py` says so
if you try.

---

## Decided: the six radio quotations stay

`team_radio` holds six exchanges quoted verbatim. They were kept, deliberately
and on the record.

| | |
|---|---|
| How much | Six rows. The longest is 88 characters |
| What they are | Utterances broadcast live on the world feed, quoted in Wikipedia race articles |
| What they document | The team-orders ban and Massa at Hockenheim 2010, Multi-21 at Sepang 2013, "GP2 engine" at Suzuka 2015, and three exchanges from Abu Dhabi 2021 |
| Attribution | Speaker, role, race and channel on every row |

Two things make this the ordinary case rather than a close one. Spontaneous
short utterances generally lack the originality to attract copyright in their
own right; and quoting brief excerpts to document an event is what the
quotation exceptions exist for. They are attributed, they are short, and each
one is the subject of the historical claim around it rather than decoration.

Against that: they are the most quotable-back item in a commercial product,
and six rows would not be much to lose. That was weighed and the rows stay.
Revisit it if the project is ever commercialised in a form that reproduces
them prominently — a marketing surface is not a database row.

The `context` prose beside each quotation is this project's own writing and
belongs to the prose pass, not here.

---

## Measured: the prose pass

The written fields — car histories, circuit and driver notes, glossary
definitions, regulation details and the rest — are this project's own prose
wherever nothing says otherwise, but the release had never said which of them
follow Wikipedia, so the licence statement covered them all to be safe.
**They may ship, and they do.** The database is released under CC BY-SA and
every row carries its source. The pass is a closer description, not
permission. It is `PM-17`, #249, and it relicenses nothing.

`tools/prose_pass.py` measured each written field in its scope against the Wikipedia
articles a writer would have had open: the row's own article where it names
one, the top three search results for its subject, and the general articles
for its table. It measured two things: the longest run of words the field
shares with an article, and the share of its four-word sequences the article
also holds. Those two numbers are a screen. Every field the screen flagged
was then read, and the reading is declared in the tool with its reason: a
name, a result in the ordinary words for it, a points scale or a stock phrase
of the sport is not the article's expression. `docs/prose_pass.tsv` holds one
line per field with its evidence and the article revision measured. On
2026-09-28, against v2.24:

| | Fields |
|---|---:|
| Written fields measured (33 columns, 23 tables) | 1,208 |
| Flagged by the screen and read | 151 |
| **Original** — none of an article's expression found | 1,197 |
| **Paraphrased** — an article's way of putting something, rearranged | 10 |
| **Close to source** — a clause of an article reproduced | 1 |

The one close field is `circuits.characteristics` for `jacarepagua`, whose long
pit straight and longer back straight are the article's phrase. The ten
paraphrased fields are three driver notes (Amon, Baghetti, Susie Wolff), the
Brabham constructor note, four car fields (Lotus 78 and 88 concepts, Ferrari
312T and Lotus 25 innovations), the 2003 team-orders rule in
`regulation_changes`, and the fan-car entry in `technical_innovations`.
On 2026-10-01 `CR-60` (#693) rewrote Baghetti's note, which overstated his
record, and the pass read the new wording as original. On 2026-12-25 #692
rewrote the other ten, the close one included, and the pass reads each of them
as original, so no field it measures is now labelled paraphrased or close to
source. That took out the Wikipedia wording the pass had found. It did not
change the licence.

Of the twelve tables `source_registry` entry 18 records as written for this
project (381 fields), one field was paraphrased and none was close. That is
the evidence `PM-49` (#573) waited for, and the maintainer ruled on it table
by table on 2026-09-30: a table takes the CC BY 4.0 grant only if every prose
field in it reads original. Ten of the twelve took it then.
`technical_innovations` did not, its fan-car description being the one
paraphrased field. #692 has since rewritten it, and the table stays CC BY-SA
until the maintainer rules on granting it (`PM-103`, #1606). Nor, at first, did the glossary, whose definitions all read original
but which the ruling expected to stay CC BY-SA. `PM-67` (#835) read it by
hand against whichever of formula1.com's glossary, the FIA's regulations and
Wikipedia holds each term, found nine definitions that followed one of them without copying a clause,
and on the maintainer's ruling of 2026-11-16 rewrote those nine and granted
the glossary, the eleventh table. `verify.py` now holds every granted field
to the text the pass labelled, so a rewritten one waits for the pass.

The earlier figure here, 552 fields, was counted on 2026-09-08 against a
smaller database, and its scope was never written down. The 1,208 above is
this pass's own count, and the tool's docstring names what it leaves out and
why: the columns already granted CC BY 4.0, the text the build writes, the
radio quotations and the short specification values. It is typed, not written by the build: it is a dated
measurement, and `python3 tools/prose_pass.py --check` reports how far the
database has moved from it without fetching anything. Since `PM-93` (#1415)
`verify.py` makes the same comparison on every build and fails on a field
whose label is missing or stale, granted or not, so a field rewritten is
relabelled in the change that rewrites it.

| | |
|---|---|
| May the data ship? | Yes, and it does |
| What the pass changed | The statement can name the fields the share-alike reaches, not the permission |
| What it found | One field close to source, ten paraphrased; all eleven since rewritten (`CR-60`, #692) |

---

## Decided: the Wikipedia-cited race rows are bare facts

**Decided by the maintainer on 2026-09-30** (`PD-41`, #481), on the reading
below, which was written for that decision and is kept as what it rests on
([D-51] in `docs/DECISIONS.md`):

- The <!-- fig:wp_race_rows -->2,253<!-- /fig --> race rows that cite a Wikipedia season article — <!-- fig:wp_races -->1,125<!-- /fig --> of
  `races` and <!-- fig:wp_race_entries -->1,128<!-- /fig --> of `race_entries` — are **bare facts**, on the same reading
  *What was read* gives the <!-- fig:facts_only_formula1 -->652<!-- /fig --> formula1.com rows: results, dates and
  positions are not the expression CC BY-SA protects. The ruling's count was
  wider than these two tables: it took in every other row citing Wikipedia
  outside `claims` and `driver_note_sources` — <!-- fig:wp_drivers -->64<!-- /fig --> of `drivers`, <!-- fig:wp_cars -->29<!-- /fig --> of
  `cars`, <!-- fig:wp_regulation_limits -->16<!-- /fig --> of `regulation_limits` and <!-- fig:wp_radio -->6<!-- /fig --> of `team_radio`. The
  first three are bare facts on the same reading, their prose fields aside.
  The radio rows are quotations, and expression stays share-alike (*What
  stays share-alike in any case*, below).
- The Wikipedia-derived prose fields are **not** facts, and keep CC BY-SA 4.0.
  The ruling counted them as roughly 552, a figure that matches the earlier
  count *Measured: the prose pass* records and says never had its scope
  written down; that pass is the measurement of which fields follow an
  article.
- A **CC BY 4.0 facts artefact** is to be published beside `f1.db`, on the
  pattern of [D-07], leaving out everything that stays share-alike. `f1.db`
  itself stays CC BY-SA 4.0. Relicensing `f1.db` whole was rejected, because
  it waits on the prose pass (`PM-17`, #249); stating CC BY-SA as permanent
  was rejected, because it leaves this project strictly less usable than F1DB,
  its principal upstream.

**What the ruling does not decide.** The database-right reading below is
unchanged by it: whether a right reaching these rows subsists stays
unsettled, and the choice of route under *A CC BY 4.0 facts edition,
counted* — the race rows stored as they are, or rebuilt from F1DB — turns on
it. Which of the other Wikipedia-touched sets counted there the artefact may
carry (`claims` and `driver_note_sources` among them) was left open too. Both
were measured, and ruled on 2026-10-08: *Decided: the route, the claims and
the note sources*, below. **No facts artefact was offered under CC BY 4.0
until `PD-53` (#741), `PD-54` (#742) and `PD-55` (#743) shipped.** The last
of them put the artefact's terms in `LICENSE-DATA` and `ATTRIBUTION.md`,
under *The facts artefact*, and on `/data`; the offer is made by the first
release that carries `f1-facts.db`. Every row in `f1.db` still ships under
CC BY-SA 4.0, but for the columns of this project's own writing that
`LICENSE-DATA` grants.

### The reading it was decided on

Written as `PD-51` (#662), step 1 of `PD-41`, for the maintainer to decide
on, and for a solicitor to check if they choose to ask one. **It is an
analysis, not legal advice.** It relicenses nothing, releases nothing and
changes nothing in `LICENSE-DATA`; the ruling above is what it informed.

In this database, <!-- fig:wp_race_rows -->2,253<!-- /fig --> rows — <!-- fig:wp_races -->1,125<!-- /fig --> of `races` and <!-- fig:wp_race_entries -->1,128<!-- /fig --> of `race_entries`, every
championship race from <!-- fig:wp_first_season -->1950<!-- /fig --> to <!-- fig:wp_last_season -->2024<!-- /fig --> and its winner — cite a Wikipedia season article.
Wikipedia is a `yes` source, so they ship today under CC BY-SA and the class
table counts them as redistributable. The question here is narrower: whether
the share-alike actually reaches them, so that a file carrying them could be
offered under CC BY 4.0 as F1DB's rows are. It is the test *What was read*
applied to the formula1.com rows, plus the one that reading did not need —
the database right.

#### Column by column

A row's `source` names who established its **finishing position**, not every
value on it. The season harvest created each winner row and F1DB's
classification then filled its gaps, keeping the season article as the
source — the upsert in `build.py` says so where it does it. A row citing
Wikipedia is part Wikipedia and part F1DB:

| Column | Came from | What it is |
|---|---|---|
| `races.year`, `round`, `name_used` | season article, `harvest/races.txt` | bare fact: which round, under the name it ran as |
| `races.gp_id`, `circuit_id` | the article's race name and venue (`harvest/venues.txt`), resolved to this project's registers | bare fact, keyed by this project |
| `races.date_iso`, `f1db_layout_id`, `sprint` | F1DB | bare fact, CC BY 4.0 |
| `races.layout_key`, `status`, `confidence` | this project | this project's classification |
| `race_entries.driver_id`, `constructor_id`, `finish_position`, `shared_drive` | season article | bare fact: who won, and for whom |
| `race_entries.entrant` | season article | bare fact: the chassis-engine name as published |
| `race_entries.pole`, `fastest_lap`, `fastest_lap_shared` | season article, `harvest/poles.txt`, and the race article for a shared fastest lap (`SHARED_FASTEST_LAPS`, `data/harvest.py`) | bare fact: a credit of the record — <!-- fig:wp_poles -->483<!-- /fig --> poles and <!-- fig:wp_fastest_laps -->404<!-- /fig --> fastest laps on these rows |
| `race_entries.grid`, `grid_text`, `position_text`, `classified`, `status`, `laps_completed`, `points` | F1DB, on all <!-- fig:wp_winners_f1db -->1,128<!-- /fig --> rows | bare fact, CC BY 4.0 |
| `race_entries.chassis_id`, `car_id` | F1DB's entry lists; this project's car linkage | bare fact; this project's classification |
| `races.note`, `race_entries.note` | — | NULL on every one of these rows |

No column carries prose, and none carries expression: a name is not a work,
and a result is the sport's, not an editor's. The one judgement near
selection — which races count as championship rounds, the Indianapolis 500 of
1950–60 among them — is the championship's own, which Wikipedia records and
does not make. None of Wikipedia's arrangement survives either: its season
tables are grids of rounds against drivers, and these are rows re-keyed to
this schema.

**Copyright is therefore not what binds them.** In UK law a database has
copyright only where its selection or arrangement is its author's own
intellectual creation (CDPA 1988 s.3A, implementing art. 3 of Directive
96/9/EC), and effort spent creating or collecting the data does not count
towards that (*Football Dataco v Yahoo!*, C-604/10, 2012). These rows take no
selection and no arrangement, and a single result is a fact. On copyright
they are bare facts, on exactly the reading the formula1.com rows were given.

#### The database right

The sui generis right is the harder question, and the one that decides this.
It protects a database whose maker made a substantial investment in
obtaining, verifying or presenting its contents, against extraction or
re-utilisation of all or a substantial part of them — and against repeated,
systematic extraction of insubstantial parts that adds up to the same
(Directive art. 7; in UK law the Copyright and Rights in Databases
Regulations 1997, regs. 13–16). Three steps:

1. **Is the investment the kind that counts?** Investment in *creating* data
   does not (*British Horseracing Board v William Hill*, C-203/02, and the
   *Fixtures Marketing* cases decided with it, 2004): the FIA running and
   classifying a race is not an investment in anybody's database.
   Transcribing those classifications into tables and checking them is
   investment in obtaining and verifying existing material, which is the kind
   that does count. Whether volunteers' edits amount to a *substantial*
   investment is unsettled, and no case settles it for a wiki.
2. **Is there a maker the right protects?** The right needs a maker who is a
   national or resident of, or a body established in, the territory whose law
   applies — since the UK left the EU, the UK right for UK makers and the EU
   right for EEA ones (reg. 18, as amended in 2019). The Wikimedia Foundation
   is a US non-profit, and the United States has no database right; if the
   editors are the makers, they are an unnamed group across many
   jurisdictions. Whether any of them is a qualifying maker of these tables
   is a question of fact that nobody holds the facts for.
3. **If a right subsists, is the take substantial?** Almost certainly. The
   harvest took the winner, constructor, venue, pole and fastest-lap entries
   of every season article's race summary from <!-- fig:wp_first_season -->1950<!-- /fig --> to <!-- fig:wp_last_season -->2024<!-- /fig -->: the
   whole of that content, not a sample. Substantiality is measured against
   the investment in the part taken (*BHB*), and the part taken is the part
   the investment went into.

The answer turns on steps 1 and 2, not on how much was taken. **The reading
is: whether a right reaching these rows subsists is unsettled, and depends on
facts about Wikipedia's makers that are not established; if one does, this
project's take was substantial.** That is weaker ground than the formula1.com
reading, which rested on nothing more contestable than that facts are not
copyright.

**The same facts are held independently.** The right is against extraction
from the protected database, not against the facts. F1DB
classifies <!-- fig:wp_races_f1db -->1,125<!-- /fig --> of these <!-- fig:wp_races -->1,125<!-- /fig --> races, and the winner cross-check in `build.py`
refuses a race whole where the two disagree, so every winner on these rows is
one F1DB states too, under CC BY 4.0. The rows as stored were still taken
from Wikipedia: it is the facts, not these rows, that have a second source.

#### What CC BY-SA 4.0 §4 changes

Wikipedia's text is CC BY-SA 4.0, and its §4 says what happens where the
licensed rights include a database right. It permits extracting all or a
substantial portion of the contents (§4(a)) and requires attribution when a
substantial portion is shared (§4(c)). The clause that matters is §4(b):
where a substantial portion goes into a database in which *you* hold a
database right, that database — "but not its individual contents" — is
Adapted Material and takes the share-alike.

Two consequences follow. §4 never makes an individual fact share-alike:
F1DB's rows inside `f1.db` stay CC BY 4.0 row by row whatever is decided. And
what it reaches is this project's own database right in the file holding the
rows. `f1.db` may well carry one — the investment in verifying it is the
cross-checks, and its maker's qualification is the same question as the database right's second step,
asked of this project — so *if* Wikipedia's right subsists, `f1.db`'s database
right is share-alike by §4(b), and so would be any facts edition carrying a
substantial portion of these rows. Where no right subsists, §4 adds nothing:
the licence's conditions attach only to *Licensed Rights* that apply to the
use (§1(i)).

#### A CC BY 4.0 facts edition, counted

On the pattern of [D-07] — a second file published beside `f1.db`, each
carrying its own licence — the edition holds every sourced row that does not
cite Wikipedia: <!-- fig:edition_rows -->173,368<!-- /fig --> of the <!-- fig:sourced_rows -->180,846<!-- /fig -->. That is F1DB's <!-- fig:f1db_rows -->171,411<!-- /fig -->,
the <!-- fig:facts_only_rows -->789<!-- /fig --> facts-only rows, which are bare facts on the reading above and put
nothing of FOM's or the FIA's under anyone's licence, and the <!-- fig:meteo_rows -->1,168<!-- /fig --> rows of
race-day weather modelled through Open-Meteo, CC BY 4.0 as F1DB's are (AF-136). *Collective Database*
is ODbL's term, not CC BY-SA's; the separation works for CC BY-SA only
because §4(b) reaches the database holding the substantial portion and no
other.

It leaves out the <!-- fig:wp_rows -->7,478<!-- /fig --> rows that cite Wikipedia:

| Rows | Table | What they are |
|---:|---|---|
| <!-- fig:wp_races -->1,125<!-- /fig --> | `races` | the race register to <!-- fig:wp_last_season -->2024<!-- /fig --> |
| <!-- fig:wp_race_entries -->1,128<!-- /fig --> | `race_entries` | the winners |
| <!-- fig:wp_claims -->3,941<!-- /fig --> | `claims` | race, win, pole and fastest-lap totals as per-car and per-driver articles publish them, the article the *List of Formula One circuits* links for each circuit, the race articles that state why a finisher inside the paid places scored nothing (`race_entries.note`, DA-37), the season article that gives a 2025 race its circuit (`races.circuit_id`, CR-38), and the article that credits a pole or fastest lap on an entry citing another page or source (`race_entries.pole`, `fastest_lap`, PM-55) |
| <!-- fig:wp_drivers -->64<!-- /fig --> | `drivers` | <!-- fig:wp_drivers_seasons -->15<!-- /fig --> winners a season article introduced, and <!-- fig:wp_drivers_polesitters -->49<!-- /fig --> drivers who took pole and never won, from *List of Formula One polesitters* |
| <!-- fig:wp_cars -->29<!-- /fig --> | `cars` | design families citing their per-car article |
| <!-- fig:wp_regulation_limits -->16<!-- /fig --> | `regulation_limits` | limits cited to the history of the regulations |
| <!-- fig:wp_radio -->6<!-- /fig --> | `team_radio` | the radio quotations |
| <!-- fig:wp_note_sources -->55<!-- /fig --> | `driver_note_sources` | the driver articles the Friday drivers' notes were checked against (LV-08); each is a citation, and the note it backs is this project's writing, measured against the article in `docs/prose_pass.tsv` |
| <!-- fig:wp_weather -->1,067<!-- /fig --> | `race_weather_reported` | each race article's infobox `Weather` line, in its own words, and the wet or dry read from them (AF-136) |
| <!-- fig:wp_circuits -->47<!-- /fig --> | `circuits` | the circuits not raced since 2018, each read against a revision of its own article for its length and turns (`CR-111`, `CR-130`); the artefact rebuilds them from F1DB, as it does the race rows |

— and six sets a count by the row's own `source` cannot see, because the value is
Wikipedia's while the row cites something else: `circuits.article` and
`circuits.article_section`, the article the *List of Formula One circuits*
links for each circuit, on rows citing formula1.com (each value a claim, so
counted in `claims` above, but not by the circuit row's `source`);
`race_entries.note`, why a finisher inside the paid places scored nothing,
written from the race's article on rows citing F1DB (each a claim, counted
the same way); the per-car specifications
on <!-- fig:wp_chassis_specs -->804<!-- /fig --> `chassis` rows citing F1DB (`spec_source`); the <!-- fig:wp_layouts -->79<!-- /fig --> rows of
`circuit_layouts`, whose source `table_provenance` declares for the whole
table; the pole and fastest-lap credits, which came from the season harvest
wherever it names one, including on rows citing F1DB for their
classification (each a claim where the row cites something else, counted
the same way, since PM-55); and the seasons
after <!-- fig:wp_last_season -->2024<!-- /fig -->, whose races cite formula1.com while the venue and pole
harvests read those seasons' articles too — the pole and fastest-lap credits
there are the harvest's, and so is `races.circuit_id` for a season no
calendar is held for, which is 2025 (each value a claim, counted the same
way, since CR-38).

The <!-- fig:wp_drivers_polesitters -->49<!-- /fig --> pole-only drivers raise the database-right question of
one more article, a single list rather than a season's table. What they take
from it is a name and a nationality each, bare facts; the `notes` line some
of them carry is this project's writing and belongs to the prose pass. The
three steps above apply to the list unchanged.

The race rows cannot simply be dropped: <!-- fig:wp_dependent_rows -->126,299<!-- /fig --> further rows —
the rest of every classification in `race_entries`, and qualifying, sprints
and pit stops — are keyed to them, and an edition without them has no
spine. So a facts edition has two
routes. The ruling above chose the edition and left the route open, for
`PD-53` (#741) to measure:

- **Re-source the race rows to F1DB** for the edition: build them from
  F1DB's own races and classifications, which state every one of these
  facts, and keep the season harvest as the cross-check it already is rather
  than as the source. Nothing Wikipedia made is then in the file and §4 has
  nothing to attach to; the other sets above are left out or NULL. The route
  rests on F1DB's CC BY 4.0, whose statement `PM-61` (#680) has open, and the
  repository's `harvest/` files stay CC BY-SA — the edition is the artefact,
  not the repository.
- **Keep the rows**, on the reading that no database right reaches them.
  That rests on the maker question above, the least certain step in this
  note.

#### What stays share-alike in any case

Expression, which neither reading of the database right frees: the prose
fields the pass above counts, and the <!-- fig:wp_radio -->6<!-- /fig --> radio quotations (`PM-19`, #251,
and *Decided: the six radio quotations stay*). They are CC BY-SA under the
ruling above, and the facts artefact leaves them out.

**What this note does not establish.** Whether any Wikipedia editor is a
qualifying maker; whether F1DB's own compilation drew on Wikipedia, which is
F1DB's to represent and is represented by its licence; and anything outside
UK and EU law — in the United States there is no database right, and the
copyright reading above is the whole question.

---

## Decided: the route, the claims and the note sources

**Decided by the maintainer on 2026-10-08** (`PD-53`, #741), on the
measurement below, which was written for that decision and is kept as what
it rests on:

1. **The route: rebuild.** The facts artefact's race rows are rebuilt from
   F1DB, CC BY 4.0, so that nothing Wikipedia made is in the file: F1DB's
   grand-prix ids and names mapped to `races` and `grands_prix`, with the
   São Paulo split, the accent-only differences and Mexico City's
   official-title naming handled. The Indianapolis winners with no
   constructor and the shared drives F1DB leaves blank stay NULL — not
   established — and are never filled from the stored rows.
2. **The claims** that cite Wikipedia stay out of the artefact, and
3. **the note sources** that cite Wikipedia stay out too. Both follow the
   route, and both remain in `f1.db` under its licence.

How the ruling is carried out is *The declared set*, at the end of this
section. The rest of the section is the measurement as the maintainer read
it.

### The measurement

Written under `PD-53` (#741), on two rulings of the maintainer. The first,
of 2026-10-03: the facts artefact is not built until the `claims` and
`driver_note_sources` rows that cite Wikipedia are classified into bare facts
and expression, and the two routes to the race rows — keep them as stored, or
rebuild them from F1DB — are measured. The second, of 2026-10-06, on the
first measurement: the route is not ruled until F1DB's race names and
grand-prix ids are fetched and mapped, and what a rebuild would still not
establish is stated in figures, with the two routes' costs side by side.
It decided nothing itself: the three questions at its end were put to the
maintainer, and the ruling above answers them. Like the reading above, it is
an analysis, not legal advice.

### The claims: bare facts, held as a check

Of the claims here, <!-- fig:wp_claims -->3,941<!-- /fig --> cite Wikipedia. Each is a value as an article publishes it, and
each `claims` row is the field-grain record of a column of another table,
which `verify.py` holds to its claims:

| Claims | Column | The value | Reading |
|---:|---|---|---|
| <!-- fig:wp_claim_car_totals -->2,364<!-- /fig --> | `chassis.published_races`, `published_wins`, `published_poles` | a car's race, win and pole totals from the infobox of <!-- fig:wp_claim_car_articles -->656<!-- /fig --> per-car articles, on <!-- fig:wp_claim_cars -->793<!-- /fig --> chassis rows | bare fact: a count |
| <!-- fig:wp_claim_circuit_articles -->79<!-- /fig --> | `circuits.article` | the title of the article the *List of Formula One circuits* links for a circuit | bare fact: a title names a work, it is not one |
| <!-- fig:wp_claim_circuit_sections -->3<!-- /fig --> | `circuits.article_section` | the heading of the section that link points to | the same: a heading of a few words |
| <!-- fig:wp_claim_driver_totals -->6<!-- /fig --> | `drivers.fastest_laps_external`, `poles_external` | a career total as the driver's article publishes it | bare fact: a count |
| <!-- fig:wp_claim_race_notes -->13<!-- /fig --> | `race_entries.note` | why a finisher inside the paid places scored nothing, in this project's words, citing the race article that states it (DA-37, after the measurement) | this project's sentence on the article's fact; it follows the claims out of the artefact |
| <!-- fig:wp_claim_race_circuits -->24<!-- /fig --> | `races.circuit_id` | the circuit a 2025 race was held at, from that season's article, on a row citing formula1.com (CR-38, after the measurement) | bare fact, on the reading the race rows were given; the artefact writes F1DB's circuit there, as it did before the claim recorded the source |
| <!-- fig:wp_claim_poles -->678<!-- /fig --> | `race_entries.pole` | the driver a season article credits with pole, on an entry citing F1DB or formula1.com (PM-55, after the measurement) | bare fact, on the reading the race rows were given; the artefact works the credit out from F1DB on every entry, as it did before the claim recorded the source |
| <!-- fig:wp_claim_fastest_laps -->774<!-- /fig --> | `race_entries.fastest_lap` | the driver a season article credits with the fastest lap, on an entry citing F1DB or formula1.com, or the race's own article for a shared one the season's table gives as one name, whatever the entry cites (PM-55, after the measurement) | the same |

The first four carry no prose, selection or arrangement, so on copyright
they are bare facts on the reading the race rows were given; the race notes
are this project's sentences, and neither they nor the race circuits nor the
pole and fastest-lap credits were claims when it was made. The database-right reading is
the race rows' too, unchanged: whether a right subsists turns on the maker
question, and whether the infoboxes count as one database or as many does not
settle it.

**Nothing depends on them.** No row is keyed to a claim. The car totals are,
in `schema.sql`'s words, "the numbers the database derives from its own race
records", kept so that comparing the two proves a linkage; the database's own
figures are `chassis.races` and `chassis.wins`, derived from `race_entries`,
and they stay whatever is decided. The circuit articles are links out, and the
driver totals sit beside the counts `race_entries` gives. Leaving the claims
out of the artefact — with the columns they mirror left NULL, or, in
`races.circuit_id` and the pole and fastest-lap credits, holding F1DB's
value — orphans nothing and costs the
comparison and the links. Carrying them is consistent
with the ruling on the race rows.

### The note sources: citations backing this project's notes

In `driver_note_sources`, <!-- fig:wp_note_sources -->55<!-- /fig --> rows cite Wikipedia. Each is the URL of the
driver article a Friday driver's note was checked against (LV-08): a
citation, which takes nothing from the article. The notes they back are this
project's writing, and the prose pass labels all <!-- fig:wp_notes_original -->55<!-- /fig --> of them original
(`docs/prose_pass.tsv`). They are bare facts, and with nothing extracted
there is no database-right question to ask of them. The only question they
raise is not their own: a note source belongs in the artefact where the note
it backs does, and whether `drivers.notes` goes in is the prose question,
settled field by field.

### The route: keep the race rows, or rebuild them from F1DB

The race rows, column by column, against the F1DB release `harvest/` holds.
F1DB's grand prix of each race and its official title are
`harvest/race_grands_prix.txt`, and its register of grands prix
`harvest/f1db_grands_prix.txt`: `tools/f1db_fetch.py` writes both, and
`build.py` reads neither — the rebuild in `tools/facts_artefact.py` does.

| Column | Against F1DB | What a rebuild needs |
|---|---|---|
| `races.year`, `round`, `date_iso`, `f1db_layout_id`, `sprint` | F1DB's own on all <!-- fig:wp_races -->1,125<!-- /fig --> | nothing |
| `races.circuit_id` | the circuit of F1DB's layout for the race on all <!-- fig:wp_races_circuit_f1db -->1,125<!-- /fig --> | nothing |
| `races.gp_id` | F1DB's grand prix of every race falls under one row of `grands_prix`: the <!-- fig:gp_f1db_ids -->53<!-- /fig --> grands prix F1DB gives these races fall under <!-- fig:gp_ids_ours -->52<!-- /fig --> of this database's, <!-- fig:gp_pairs_named -->51<!-- /fig --> of the pairs by the same name. The other <!-- fig:gp_pairs_apart -->2<!-- /fig -->: Emilia Romagna, which `grands_prix` spells with a hyphen, and São Paulo, which F1DB holds as a grand prix of its own and this database as the Brazilian Grand Prix's, on <!-- fig:gp_split_races -->4<!-- /fig --> races | the crosswalk from F1DB's ids to `grands_prix`, written down, with São Paulo ruled one way: kept under the Brazilian Grand Prix as here, or given a `grands_prix` row as F1DB does |
| `races.name_used` | <!-- fig:name_f1db_same -->1,117<!-- /fig --> are the full name of F1DB's grand prix. <!-- fig:name_f1db_accents -->4<!-- /fig --> differ by an accent alone, F1DB's São Paulo against this database's Sao Paulo. <!-- fig:name_f1db_other -->4<!-- /fig --> are the Mexico City Grand Prix, which F1DB files under its Mexican Grand Prix and names only in the race's official title. That title is no source of the name: it is in the host's language, with the sponsor and the year, and holds `name_used` verbatim on <!-- fig:name_in_official -->444<!-- /fig --> | F1DB's full name, and with it the Mexico City races named the Mexican Grand Prix and São Paulo accented — or a rule, written as code, taking the Mexico City name from the official title |
| `race_entries.driver_id`, `finish_position` | F1DB's on all <!-- fig:wp_race_entries -->1,128<!-- /fig -->: the winner cross-check refuses a race where the two differ | nothing |
| `race_entries.constructor_id` | F1DB's on all but <!-- fig:wp_winners_no_constructor -->11<!-- /fig -->, Indianapolis 500 winners whose car F1DB credits to a maker the constructor register does not hold. They are NULL here, and a rebuild leaves them NULL: Wikipedia supplies nothing in them | nothing |
| `race_entries.grid`, `laps_completed` | F1DB's on all but <!-- fig:wp_winners_beyond_f1db -->3<!-- /fig --> shared drives, where this database holds a grid slot or a lap count for the winner that F1DB's row for him leaves blank | those left NULL, or another source for them |
| `race_entries.entrant` | Wikipedia's house style, constructor and engine; F1DB holds both as ids on every row, and the snapshot names its constructors but not its engine makers. F1DB names the car of the 1957 and 1958 Indianapolis winners Epperly where the article says Salih | the engine makers' names and a rule for the string — or the column left out |
| `race_entries.pole` | <!-- fig:pole_credits -->1,172<!-- /fig --> credits, <!-- fig:pole_credits_elsewhere -->689<!-- /fig --> of them on rows that do not cite Wikipedia; <!-- fig:pole_grid_one -->1,169<!-- /fig --> are F1DB's grid slot 1, and the other <!-- fig:pole_not_grid_one -->3<!-- /fig --> are F1DB's fastest qualifier — the cases *What 'pole' means here* in `schema.sql` names | that rule, written as code |
| `race_entries.fastest_lap`, `fastest_lap_shared` | credits in <!-- fig:fl_credit_races -->1,171<!-- /fig --> races, <!-- fig:fl_credits_elsewhere -->782<!-- /fig --> of them on rows that do not cite Wikipedia; F1DB credits the same drivers in <!-- fig:fl_f1db_same -->1,169<!-- /fig -->, names one of a shared credit in <!-- fig:fl_f1db_names_one -->0<!-- /fig -->, names another driver in <!-- fig:fl_f1db_other -->0<!-- /fig -->, and records as shared, timed alike, <!-- fig:fl_f1db_shares -->2<!-- /fig --> this database credits to one driver, each open in `discrepancies` | a choice for the races where F1DB differs |

**A correction, made in review.** The measurement as it was first put to the
maintainer counted shared fastest laps of which F1DB named one driver, and a
race where it named another. Both came from the fetch, which kept the first
row of each race's fastest-lap classification and dropped the rest of a tie.
Read whole, F1DB shares every credit this database shares, and the races
where the two differ are the ones the line above counts: a fastest lap F1DB
records as shared, timed alike, where the season harvest credits one driver.
The cost of a rebuild was overstated, not understated.

**What it shows.** F1DB states every race-row fact a rebuild needs except
the ones below. The grand-prix keys are F1DB's under a crosswalk, which has to be
written down and has one choice in it, São Paulo. The race names are F1DB's
grand-prix names, which are not names by year, so a rebuild names the Mexico
City races for Mexico and accents São Paulo unless a rule says otherwise. The
`entrant` string's form is Wikipedia's. <!-- fig:wp_winners_beyond_f1db -->3<!-- /fig --> shared drives hold a grid slot
or a lap count F1DB does not. And the fastest-lap credits differ where F1DB
does. The pole and fastest-lap credits also reach past the race rows the
ruling counted: they come from the season harvest on every row, so keeping
the rows as stored keeps the credits on rows that cite F1DB, and a rebuild
replaces those too.

The two routes side by side:

| | Rebuild from F1DB | Keep as stored |
|---|---|---|
| The database-right question on the race rows | gone: nothing Wikipedia made is in the file | stands, resting on the maker question, the least certain step in the reading above |
| Built for the artefact | the crosswalk, the name rule if one is wanted, the pole rule, a choice on `entrant`; the fetch is done | nothing |
| Where the artefact differs from `f1.db` beside it | the fastest lap in the <!-- fig:fl_f1db_shares -->2<!-- /fig --> races F1DB records as shared, each an open discrepancy; <!-- fig:wp_winners_beyond_f1db -->3<!-- /fig --> shared drives' grid or laps, and the grid text and status F1DB's row leaves blank on those and one more shared drive; the name of <!-- fig:name_f1db_other -->4<!-- /fig --> Mexico City races and the accent on <!-- fig:name_f1db_accents -->4<!-- /fig --> São Paulo ones, unless a rule keeps them; the key of <!-- fig:gp_split_races -->4<!-- /fig --> São Paulo races, if F1DB's split is taken; `entrant` on every row, if it is left out | nowhere |
| What stays the same whichever is chosen | `f1.db` itself, under CC BY-SA 4.0; the NULL constructor on <!-- fig:wp_winners_no_constructor -->11<!-- /fig --> Indianapolis winners | |

The two answers on the claims follow the route. A rebuild that keeps
Wikipedia's values out of the race rows and then carries <!-- fig:wp_claim_car_totals -->2,364<!-- /fig --> of its
infobox figures has put the question back; keeping the rows as stored has
already accepted it.

### The questions as they were put

1. **The route.** Rebuild the race rows from F1DB for the artefact, at the
   costs above — and if so, São Paulo's key, the Mexico City name, `entrant`
   and the fastest laps where F1DB differs, one way each — or keep them as
   stored on the reading that no database right reaches them.
2. **The claims.** Carry the <!-- fig:wp_claims -->3,941<!-- /fig --> as bare facts, or leave them out with the
   seven columns they mirror. Nothing in the artefact depends on them either way.
   (Put before the race notes, the race circuits and the pole and fastest-lap
   credits were claims; the count is today's and takes them all in.)
3. **The note sources.** Carry the <!-- fig:wp_note_sources -->55<!-- /fig --> wherever the notes they back are
   carried, or leave them out.

### The declared set

`tools/facts_artefact.py` is the artefact's table and column set, and
`verify.py`'s *THE FACTS ARTEFACT* section holds it; `tools/facts_export.py`
(`PD-54`, #742) builds the file from it, `f1-facts.db`, which the release
workflow publishes and git does not keep. Nothing in it lists the tables, or the columns of a table
carried whole. Each is derived:

- **Rows.** A table with `source_id` carries the rows whose source the
  registry classes as redistributable and not share-alike — F1DB's, and the
  facts-only official sources'. A table without one takes its
  `table_provenance` source for the whole table. An authored table goes in
  only if it is granted (`PM-49`; the glossary by `PM-67`), so
  `technical_innovations` stays out. A table every one of whose rows is keyed to a table left out —
  `car_seasons`, to `cars` — goes with it. A claim goes in only where its
  source does and the column it is about does, and a `table_provenance` row
  only where the table it is about does.
- **Columns.** Out go the prose the prose pass measures unless granted; the
  per-car article's specifications on `chassis`, the span `spec_source`
  governs, and `spec_source` itself, which cites the article for them;
  every column keyed to a table left out; and this project's own
  writing that neither grant reaches — the source registry's account of each
  source, `drivers.provenance`, `records.detail` and the like, which stay
  CC BY-SA in `f1.db`. A column a claim cites Wikipedia for goes where every
  value in it is such a claim (`circuits.article`), and keeps its other
  values with the claimed cells NULL where it is not (`drivers.poles_external`),
  or with F1DB's value in them where the rebuild writes the column from F1DB
  (`races.circuit_id`, `race_entries.pole`).
- **The rebuild.** The race rows, their winners and the drivers they
  introduced are rebuilt rather than dropped, because every other table of
  results is keyed to them; so are the circuits that cite their own article
  (`CR-130`, ruled 2026-11-30), which the race rows and outlines name. A
  circuit is reached through the F1DB layout its last race ran: the length
  and turns are that layout's, and the rest F1DB's register entry for its
  circuit, the name kept where F1DB's is the same name. The Nurburgring
  Sudschleife, which held no championship race and which F1DB does not hold,
  is left out. Every column of the four tables is classed — the
  key, F1DB's value, a rule, this project's classification, a count PD-54
  takes again, or not established — so a column added later cannot ride out
  on a rebuilt row as the stored value. The grand-prix key is F1DB's grand
  prix under the register's name or alias for it, accents and hyphens aside,
  which puts São Paulo under the Brazilian Grand Prix as `f1.db` has it; the
  name is the register's spelling of F1DB's, and where F1DB's official title
  names Mexico City, the register's alias for the race held there. Pole is the
  car F1DB starts from grid 1, except where the record credits the fastest
  qualifier: a race with no car on grid 1, and a 2022 sprint weekend, when
  the sprint set the grid. The fastest lap is F1DB's. `entrant` is not
  carried on the rebuilt rows: it is the season article's house style, and
  F1DB gives the ids it is made of but not the string.

Where the rebuild leaves the artefact unlike `f1.db`, `verify.py` requires
each difference to be one a rule predicts: the fastest lap in a race where
`f1.db` holds an open discrepancy with F1DB over it — the races F1DB records
as shared and the season harvest credits to one driver; the shared drives'
cells F1DB leaves blank; a credit F1DB does not state yet, which is NULL, not
a 0; a rebuilt circuit's value where F1DB gives it otherwise
than the register — the length and turns F1DB gives where they differ from
the article's, and the names, locality, type and direction from F1DB's
register entry; and the registry's `share_alike` for this project's own
source, which the file states as none, because the only writing of this
project's it holds is what `PM-47` and `PM-49` granted (`PD-67`, #1018).
The race keys, names, circuits, dates and pole credits agree with `f1.db` on every rebuilt row, and the circuit of every race F1DB gives a
layout for is that layout's, whatever the row cites. A discrepancy is carried
with its assessment and without the two values it compares, which can be an
article's, and only where the column it is about is carried; the four FOM
timing tables are out by name.
`python3 tools/facts_artefact.py --diff` lists every difference, and the
command without `--diff` the set, table by table.

`f1.db` holds the same declaration read column by column, as `column_origin`
(`DA-30`, #622): for each column, where its values come from — another
column of the row, the claims, the prose the prose pass labels, this
project's own record, a figure or record `build.py` computes, or not established —
and which part of the
declaration settled it. A column the declaration does not reach is not
established, whatever its row cites: the table never reads a row's
`source_id` as the origin of its columns, and `verify.py` holds that from
the declarations rather than from the derivation. It records origins,
not terms, and the artefact does not carry it, because some of the columns it
describes are rebuilt or left out there. Nor does it carry `checks` (`PM-15`),
which says which of `f1.db`'s rows a second source agreed with, nor the
`cross_checked` column that says it on each row (`PM-16`).

---

## Decided: the history before the split stands

Thirty-five commits carry the 25 centrelines inside `f1.db`, in ten distinct
versions of the file, dated 2026-09-05 to 2026-09-09. The boundary is the
merge `6610b6da`, not the split commit `5a70558`: the split was parallel work,
eight of the thirty-five are later than it by the clock, and it reached the
trunk only when it was merged. Every one of the thirty-five is an ancestor of
that merge, and no commit from the merge onward has a row in
`circuit_geometry` in `f1.db`.

Read all of it before deciding, across every ref rather than the first-parent
view: **76 distinct versions of `f1.db`, of which ten hold geometry, and the
four FOM-owned tables hold zero rows in all 76 without exception.** Counting
by `git rev-list <ref> -- f1.db` gives 69 and ten, which is the count of
versions and not of commits — history simplification hides every commit that
carries a file forward without changing it. That undercount was made here
first and is why the rule below is written by content rather than by number.

By the reasoning two sections above, each of those ten files is a Derivative
Database, and `LICENSE-DATA` offers them as ODbL 1.0, © OpenStreetMap
contributors, **in addition to** CC BY-SA rather than instead of it — the
share-alike on the Wikipedia-derived rows in the same file is not this
project's to drop. They stay: rewriting every commit since 2026-09-05 to lift
25 rows would spend the history to buy very little, and the record of a
project getting a licence question right is worth more than the appearance of
never having had to ask.

What is published is the current file, and the current file's table is empty.

---

## Trademark: the position, and where it ends

Not a data question, not addressed here, and no build check reaches it.
"Formula 1", "F1" and "Grand Prix" are Formula One Licensing BV's. This
project is unaffiliated, says so on every page, and uses the names to say
which races these are.

What has been decided is the scope, not the law: this stays free and
non-commercial, and no argument about trademark is advanced here because that
is not this document's business. If money ever appears the question changes,
and it is a solicitor's question rather than a build check. Asking it then is
the plan rather than an omission now.
