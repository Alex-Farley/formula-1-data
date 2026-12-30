# Deriving confidence, rather than declaring it

A sketch, first written against v2.15. **Steps 1 and 2 of the order of work
are now implemented in v2.16, step 3 after v2.24 and step 4 after v2.28** —
see *What shipped* at the end. Step 5 shipped after v2.29 (`PM-16`) and not as
sketched: the maintainer ruled that a second source's agreement is published
beside the tier and does not set it, so the two halves of *The rule* below
that turn on it were not built. *What shipped after v2.29* says what was. The
figures in between are the sketch's, from `tools/confidence_rule.py`, which
ran the rule read-only and was removed with step 5.

## The problem

`confidence` is currently a **literal**. Every fact table declares a default
in `schema.sql` — `race_entries` defaults to `reference`, `article_images` to
`unverified`, `records` to `high` — and `build.py` carries a per-row value up
from `data/*.py` or the loader. The values are *good*, because they were
chosen carefully by someone who knew what had been checked. But the database
cannot say **why** any row has the tier it has.

That has three consequences, and they get worse the more data arrives:

1. **It does not scale.** 96,645 rows carry a confidence value today. They
   were assigned by table, not by row, so a tier describes a *harvest* rather
   than a *fact*. The 36 `race_entries` rows at `verified` and the 27,446 at
   `reference` differ by which loader wrote them, not by what is known about
   them.
2. **It cannot be checked.** `verify.py` runs its checks and not one of them
   tests a confidence value, because there is nothing to test it against. A
   tier cannot be wrong if nothing derives it.
3. **It hides its own soft spots.** See *What the rule says today* below: 335
   rows sit at `high` — `may_publish = 1`, "safe to rely on" — in tables with
   no `source` column at all.

The project already has the ingredients. What it does not have is one shape
for them.

## The governing idea

**A tier is a claim about what could have gone wrong and did not.**

That is already how this database earns trust, everywhere it earns it. The OSM
centrelines are believable *not* because OpenStreetMap is careful but because
`published_km` was held here first and rejects a trace that measures twelve
per cent long. The full classification is believable because the winner of all
1,161 races was already stored from an independent harvest and F1DB agreed
with every one. `article_images` sits at `unverified` despite coming from a
well-run API, because — as `known_gaps` #10 says plainly — nothing here
constrains what a photograph shows.

So the tier is not a property of the source. It is the product of two things:

- **A — authority.** What kind of source stands behind the value.
- **C — constraint.** Whether something that could have falsified the value
  ran, and passed.

Corroboration is *not* a third axis. Two independent sources agreeing **is** a
check — the cheapest one available, and the only one that scales with new
sources. That is the whole argument for adding sources: not more rows, more
constraint on the rows already here.

## The rule

```
tier(row) =
    REJECT AT LOAD   if A = forbidden
    unverified       if A is null                  -- no registry source
    unverified       if a check failed and the row was kept anyway
    medium           if a disagreement is open against this row
    verified         if A = official   and C = cross
    high             if A = official   and C in (internal, none)
    reference        if A = reference  and C = cross
    medium           if A = reference  and C in (internal, none)
```

Five outputs, the same five in `provenance`, so every existing query, view and
export keeps working unchanged.

Read as a table it is small enough to hold in your head:

|                        | no independent source | another source agreed |
|------------------------|-----------------------|-----------------------|
| **official**           | `high`                | `verified`            |
| **reference**          | `medium`              | `reference`           |
| **no registry source** | `unverified`          | `unverified`          |

**Authority picks the pair. Only a cross-source check picks which of the
pair.** That second sentence is the whole rule, and it is worth being precise
about why.

### Internal consistency cannot raise a tier

Of the checks in `verify.py`, the great majority are *internal*: they test
the database against itself. Rounds are contiguous. A driver appears at most
once per race. Nobody died before they were born. Careers run forwards. Every
foreign key resolves.

These are essential and they catch real defects — the constructor
reconciliation caught Wilson Fittipaldi's Brabham results being written onto
Emerson. But they cannot raise confidence in a *value*, because *a
self-consistent database can be uniformly wrong*. If a harvest mis-read the
same column the same way 1,161 times, every internal check still passes.

What raises a tier is a **cross-source** check: something held here
independently had the chance to disagree, and did not. Those are the ones this
project actually leans on —

- the winner of every race, from the Wikipedia harvest, against F1DB's, on
  load, with the race *refused* rather than mis-attributed when they differ;
- `published_km` against a centreline measured from OSM, which rejects
  Monaco's relation at twelve per cent long;
- `published_wins` / `published_poles` on a chassis against the figures
  derived from the race records, which caught the M23 holding sixteen poles
  against a published fourteen;
- career totals from formula1.com against totals recomputed from 27,555
  entries.

So `checks.kind` below is not decoration. It is the column the rule reads.

Two riders keep it honest:

- **Disagreement caps the tier.** Where two sources hold the same fact and
  differ, the row is capped at `medium` and a `discrepancies` row is written,
  until a person resolves it. The case in mind was `known_gaps` #2, where
  F1DB and Jolpica differed on 118 of 26,082 entries at v2.15. Read in full
  since (PM-06), they were mostly shared drives; where the order of
  classified cars really differed, formula1.com sided with F1DB every time;
  and three were F1DB's own, now `discrepancies` rows. A rule that had picked
  a winner before anyone read them would have been guessing.
- **`verified` still needs an official source.** The v1 rule survives intact,
  and now as a consequence of the table rather than as a note in a comment.

## What the schema needs

Three changes. The first is the one that matters; the other two follow from it.

### 1. A fact can have more than one source

This is the blocker. `source` is a single free-text column, so the schema
**cannot represent "two sources agree"** — which is why corroboration has been
encoded five different ways, once per place it was needed:

| Where | How agreement is encoded today |
|---|---|
| `drivers` | `wins_external`, `poles_external`, `podiums_external`, `external_source` |
| `chassis` | `published_races`, `published_wins`, `published_poles` vs derived `races`, `wins` |
| `car_seasons` | `corroborated` 0/1, plus `other_chassis` |
| `circuit_geometry` | `measured_km` vs `published_km`, plus `delta_pct` |
| `article_images` | `name_matches`, "recorded and enforced nowhere" |

Every one of those is the same statement — *a second source holds this value,
and here is whether it agrees* — in a different shape. One table replaces
them:

```sql
CREATE TABLE claims (
    id            INTEGER PRIMARY KEY,
    tbl           TEXT NOT NULL,        -- 'drivers'
    row_key       TEXT NOT NULL,        -- 'juan-manuel-fangio'
    field         TEXT,                 -- 'wins'; NULL = the row as a whole
    source_id     INTEGER NOT NULL REFERENCES source_registry(id),
    value_given   TEXT,                 -- as that source gave it, before any coercion
    fetched       TEXT,                 -- ISO date
    UNIQUE (tbl, row_key, field, source_id)
);
```

K — how many independent sources hold a value, and whether they agree — is
then a `GROUP BY` rather than a column somebody remembered to add. The five
existing encodings stay as views over `claims` so nothing downstream breaks.

*(Built otherwise: three of the five stay as columns, derived from `claims`,
and no view replaces them. See* What shipped after v2.24 *below.)*

`source_registry` also needs to be **joinable**, which it currently is not: its
`url` is one example page, not a namespace. `https://en.wikipedia.org/wiki/List_of_Formula_One_polesitters`
does not prefix-match `https://en.wikipedia.org/wiki/2024_Formula_One_World_Championship`,
so 4,691 rows — 4.9% — have a source that resolves to no registry entry at
all. Add `url_pattern` and match on it.

### 2. Checks become data

*(Built, with two columns fewer and four more than this sketch: see* What
shipped after v2.28 *below. The table as it is stands in `schema.sql`.)*

Each `verify.py` check is an English string printed to stdout:

```python
check("every driver's wins, poles and fastest laps equal the race records", ...)
```

Nothing records **which rows that check covered**. A rule needs exactly that,
so the check has to declare it:

```sql
CREATE TABLE checks (
    id            TEXT PRIMARY KEY,     -- 'drivers.wins.vs_race_records'
    name          TEXT NOT NULL,        -- the string already printed
    tbl           TEXT NOT NULL,
    field         TEXT,
    kind          TEXT NOT NULL,        -- 'cross' (an independent source agreed)
                                        -- or 'internal' (self-consistency:
                                        -- referential | coverage | arithmetic
                                        -- | temporal). The rule reads this.
    constrains    TEXT NOT NULL,        -- SQL returning the row_keys it covered
    last_run      TEXT,
    passed        INTEGER
);
```

`constrains` is the real work and it is mechanical: most checks already build
the row set they test, they just throw it away after counting. Two
consequences worth naming:

- A check that passes *vacuously* — it covered no rows — stops counting as
  constraint. Today that is invisible.
- Partial coverage stops being rounded up. The fastest-lap re-derivation
  matches the stored setter on **446 races**, which is a strong check and is
  not 1,161 races. Under a row-level rule the other 715 do not get the credit.

### 3. `confidence` is written by the rule, never by hand

Keep the column — everything reads it. Add one beside it:

```sql
ALTER TABLE <each fact table> ADD COLUMN confidence_basis TEXT;
-- 'official × constrained: checks drivers.wins.vs_race_records, drivers.titles.vs_seasons'
```

`build.py` computes both from `claims` and `checks` in a late stage, after
every loader has run. `data/*.py` stops carrying confidence values. And
`verify.py` gains check 134, which is the one that keeps the whole thing
honest:

> no stored confidence differs from the confidence the rule derives

## What the rule says today

`tools/confidence_rule.py` runs it read-only against v2.15. Authority is
resolved from `source` plus the URL patterns the sketch proposes; constraint
is seeded by hand from the checks that demonstrably exist, and marked `cross`
or `internal` by reading what each one actually compares.

```
TOTAL   96,645 rows   92,869 agree   3,776 differ   96.1% of stored tiers reproduced
```

**96.1% is the important number.** It says the tiers in the database today are
very nearly what a rule would have produced anyway — which is the case for
deriving them rather than an argument against. The judgement encoded by hand
over fifteen versions is reproducible. The remaining 3.9% is where it is worth
looking, and it falls into three groups.

### Group 1 — single-source rows that read as corroborated (2,939 rows)

| rows | table | stored | derived |
|---|---|---|---|
| 1,925 | `season_entrants` | `reference` | `medium` |
| 590 | `sprint_results` | `reference` | `medium` |
| 424 | `engines` | `reference` | `medium` |

All three come from F1DB alone, and nothing here can contradict them. They sit
at `reference`, whose definition promises "cross-checked on load against
independently held season data" — which is true of `race_entries` and
`qualifying`, and is not true of these.

`season_entrants` is the sharpest case. It is the table that *constrains*
another one — "no entry is credited to a constructor that was not racing that
season" is checked against it — while nothing constrains `season_entrants`
itself. It is doing the work of a witness without having been examined.

*(Carried back into the definition by `DA-05`: `provenance.definition` for
`reference` now names F1DB first and says that not every table at the tier
has a second source. The tiers themselves have not moved; that is step 5.)*

### Group 2 — rows that have earned more than they are given (273 rows)

| rows | table | stored | derived |
|---|---|---|---|
| 75 | `seasons` | `high` | `verified` |
| 67 | `drivers` | `high` | `verified` |
| 44 | `drivers` | `medium` | `verified` |
| 49 | `drivers` | `medium` | `reference` |
| 38 | `constructors` | `high` | `verified` |

These are official-sourced rows carrying a cross-source check that passes. The
seasons are the clearest: the champion, the runner-up and both point totals
reproduce from F1DB's standings for **76 of 77 seasons**, which the README
treats as the strongest result in the project — and the rows are still marked
`high`, meaning "well-established, safe to rely on", rather than `verified`.
Hand-assignment is conservative in a way that costs the database credit it
has actually earned.

### Group 3 — `high` with nothing behind it (325 rows)

431 rows across 15 tables have no `source` column at all, and 325 of them sit
at `high` — `may_publish = 1`, "safe to rely on":

| table | rows | table | rows |
|---|---|---|---|
| `constructor_lineage` | 66 | `governance` | 18 |
| `grands_prix` | 53 | `engine_eras` | 11 |
| `glossary` | 44 | `eras` | 10 |
| `records` | 30 | `points_systems` | 10 |
| `technical_innovations` | 26 | `tyre_suppliers` | 9 |
| `safety_milestones` | 26 | `personnel` | 20 of 32 |

There is no source to cite and no check to fail. `ATTRIBUTION.md` is already
straight about what this content is: *"Regulations, safety, technical,
glossary, eras — Written for this project from general knowledge."*

`records` is the sharpest case, and it is worse than "no source": **nothing in
`verify.py` reads that table at all**. The 30 headline records in it are
unconstrained in every sense. The career records they duplicate *are* checked
— on `drivers`, against the race records — which is exactly the trap: the
database looks like it verifies its records, and the table called `records` is
not the one it verifies.

*(Overtaken in v2.23: `records` is now derived in `build.py` from the race
records, every row states its rule, and `verify.py` recomputes a sample by a
different route. The paragraph above describes the table as it was, and why
the derivation was the fix.)*

So the rule surfaces something real: **`high` is currently doing two jobs.**
It means "a well-established official record" for `seasons` and `circuits`,
and it means "authored here and believed" for `glossary` and `eras`. Those are
different claims and a reader cannot tell them apart — which matters most
precisely because `may_publish = 1` invites them not to.

The mechanical answer — demote all 325 to `unverified`, since they have no
registry source — is correct in kind and too harsh in degree. The better fix
is to make the second job explicit: a `source_registry` entry for authored
content at a new authority `authored`. It has no external source, so nothing
can ever corroborate it and its pair collapses to a single tier: `medium`,
which is precisely what that tier already says — *"correct in substance, an
exact figure may have drifted, confirm before publication."* Then the ladder
tells the truth in both directions.

**This is what shipped in v2.16.** 333 rows moved: the 325 at `high`, plus 8
that were sitting at `verified` in authored tables against the project's own
standing rule that nothing reaches `verified` without an official source.

### What the prototype cannot yet say

Constraint is seeded per *table*, not measured per *row*, so a table is
treated as constrained or not as a whole. That is coarser than the rule
intends and it flatters the result: `qualifying` counts as cross-checked on
the strength of a fastest-lap re-derivation that covers 446 races, not 1,161.
The `checks` table with a real `constrains` clause is what closes that gap,
and it is why step 4 below is the expensive one.

*(Closed after v2.28, and the example was worse than it says: the
re-derivation constrains `race_entries.fastest_lap` and no column of
`qualifying`, and in the published database, whose `laps` is empty, it covers
no race at all.)*

Two of the 3,776 differences are also mine rather than the database's: the
`cross`/`internal` split is my reading of what each check compares, and a
check I misread moves thousands of rows. `race_entries` alone swings 27,446
rows on that judgement. That is an argument for the `kind` column being
declared by the check's author rather than inferred later.

## Order of work

1. ~~**`url_pattern` on `source_registry`**~~ — **done in v2.16**, as a
   `source_patterns` child table rather than a column: one source needs
   several patterns (Wikipedia needs three).
2. ~~**The `authored` authority**, and the honest re-rating~~ — **done in
   v2.16**, together with `table_provenance` for the fifteen tables that
   carry `confidence` and no `source`.
3. ~~**`claims`**, back-filled from the five existing encodings~~ — **done
   after v2.24** (`PM-14`), with `source_id` on every sourced row (`DA-03`).
   Three of the five encodings are back-filled; the other two are declared
   out, with the reason — see *What shipped after v2.24* below.
4. ~~**`checks`**, with `kind` and `constrains`~~ — **done after v2.28**
   (`PM-15`): each check that compared a value with a second source declares
   the two sources and the rows they agreed on, and is held to them.
5. ~~**Derivation in `build.py`**, `confidence_basis`, and the check that says
   no stored confidence differs from the derived one~~ — **done after v2.29**
   (`PM-16`), as the ruling at the end has it: the tier from the source's
   authority, and `cross_checked` beside it.

Step 3 was worth doing whether or not 4 and 5 ever happened: it gives the ad-hoc encodings of one idea one shape and makes
corroboration expressible at all, which is the precondition for a new source
adding *constraint* rather than only rows — and that, rather than breadth, is
the case for adding one.

## What shipped in v2.16

**`source_patterns`** — a row's free-text `source` now resolves to a registry
entry by longest-prefix match on `source_registry.url`, then by pattern. The
4,691 rows that resolved to nothing now all resolve, and `verify.py` fails the
build if one ever does not. That check is worth more than the tidying: it
means a new loader cannot quietly introduce a source nobody assessed.

**`table_provenance`** — the fifteen tables carrying `confidence` with no
`source` column now say where their content came from. Thirteen are authored;
`circuit_layouts` came from Wikipedia per-circuit articles (a source the
registry had never named, now entry 17), `season_entries` from formula1.com,
and `article_images` and `circuit_geometry` from registry entries that already
existed. The provenance was previously only in `ATTRIBUTION.md`, where nothing
could read it.

**The `authored` authority** — registry entry 18, and the ceiling that follows
from it. `build.py` now caps every authored table at `medium` in a late
stage, which is the first confidence value in this database that is *derived*
rather than carried up from `data/*.py`. 333 rows moved.

**`table_provenance.unconstrained`** — one flag, set for `article_images`,
that floors a table at `unverified` regardless of its source's standing.
Without it the rule *promoted* those 602 rows to `medium` on the strength of
the MediaWiki API being well run, which is exactly the reasoning
`known_gaps` #10 exists to refuse. A good source does not make a row
checkable.

**Four new checks** in `verify.py`: every source resolves to a registry entry;
no row cites a `forbidden` source; every table carrying `confidence` declares
a provenance; no authored row sits above `medium`.

The rule now reproduces **96.5%** of stored tiers, up from 96.1%. The
remaining 3,343 differences are the backlog steps 3–5 exist to work through,
and `tools/confidence_rule.py` prints them ranked. The largest is still
`season_entrants`: 1,925 rows at `reference`, single-source, and the table
that *constrains* `race_entries` while nothing constrains it.

## What shipped after v2.24

**`source_id`** on every table carrying `source` (`DA-03`). A late build
stage adds the column wherever `source` is — read from `sqlite_master`, not
listed — and fills it by the resolution `source_patterns` describes, so which
registry entry a row belongs to, and under what licence it may be
redistributed, is a join rather than ten regular expressions SQLite cannot
run. `verify.py` re-resolves every value by its own copy of the rule and
compares, and holds the stored id to the licence the citation's host carries,
so the two routes to a row's terms cannot give two answers. It found one gap
on the way in: `pit_stops`' bare `f1db` token resolved to no entry, and the
v2.16 check never saw it because it read only the tables carrying
`confidence`. The token now has a pattern.

**`claims`** (`PM-14`): which source gave the value in one column of one
row, with the value as text. That is the sketch above, sharpened in one
respect: `field` is always a column of its table, and never NULL. The row as
a whole is what `source_id` now answers, and a column is what a licence has
to be argued over. `as_of` is kept for the one source that dates its figures.

|  | back-filled | how |
|---|---|---|
| `drivers.*_external` | yes | one claim per figure, citing where *that* figure came from; a figure typed from reference records nobody named cites F1DB's published career total, or a second named source where F1DB differs |
| `chassis.published_*` | yes | the article's figures, citing the article: an F1DB row carrying Wikipedia's numbers |
| `car_seasons` | yes, as `other_chassis` | what F1DB's entry lists name beyond the car's chassis; NULL is the corroboration |
| `race_entries.note` | new, not back-filled (DA-37) | why a classified finisher inside the paid places scored nothing, citing the race's article: the note is this project's wording, on a row whose `source` is F1DB's; keyed by the natural key `ID_STABILITY` publishes, as `discrepancies` is, since the row's id is the build's to renumber |
| `races.circuit_id`, `date_from`, `date_to`, `sprint` | new, and only by exception (CR-38) | a race row cites one page and not every column is on it: a claim where the value is from somewhere else - the calendar page, the season article, F1DB's sprint classification - and none where the row's own source gives it |
| `race_entries.pole`, `fastest_lap` | new, and only by exception (PM-55) | an entry cites who established its finishing position: a claim on each credit somebody else gave - the season article, the race's own article for a restored share, F1DB where the harvest names nobody - and none on a 0, or where the entry's own source gives the credit |
| `circuit_geometry` | **no** | `measured_km` is OpenStreetMap's, and `f1.db` carries no OpenStreetMap data |
| `article_images.name_matches` | **no** | a string test of a row's own file name, not a second source |

The encodings stay where they were, so nothing reading them changes, and
that is settled: see *The columns stay* below.
`verify.py` holds each back-filled column to be exactly its claims in both
directions, and holds the driver claims to exactly the figures the data
modules name a source for, each citing that source. The four `races` columns
and the two credits are held the other way about: which values the row's own source does not give
is worked out from the data modules, and the claims must be exactly those.
`CLAIM_FIELDS` and `CLAIM_EXCEPTIONS` in `data/current.py` declare every column
a claim may back, in full and by exception, and the build refuses any other.

Two things the field grain showed straight away:

- Four current drivers' fastest-lap totals were dated by `external_source`
  to a formula1.com fetch that never gave them; they were typed in by hand,
  and they carried no claim until `PM-57` checked each against F1DB's
  published total.
- Russell's pole total is Wikipedia's 11, the figure that corrected
  formula1.com's 12, and the row-grain column credited formula1.com with it.
  The claim cites Wikipedia.

Two things the claims deliberately do not say:

- Where the hand-typed figures came from. Several hundred of them were
  typed from reference records nobody named, and a claim is not borrowed
  from their row - a list of polesitters does not publish career wins. The
  claim says which named source was *checked* and gives that figure: F1DB's
  published career total for all but a handful, the Wikipedia infobox where
  F1DB differs, and none for the two that no named source gives, which are
  removed (`PM-57`, #624).
- That a family article's total is one chassis's career. The register
  cannot tell a family article from a single-chassis one, so the claim is
  what the column always was: the article's figure for its subject.

**The columns stay, derived from `claims`** (`PM-56`, #621). The sketch
would have retired them onto views. The maintainer ruled on 2026-12-30 that
every published column is kept, because a table's shape is what the site, the
JSON export and every outside reader see, and that the schema says instead
what they are. These are derived from `claims`:

| column | what it is |
|---|---|
| `drivers.wins_external`, `poles_external`, `fastest_laps_external`, `podiums_external` | the value its claim gives |
| `drivers.external_source` | the sources of that row's claims in one line of words, written by `build.py`; the claim is what names the source of one figure |
| `chassis.published_races`, `published_wins`, `published_poles` | the value its claim gives |
| `car_seasons.other_chassis` | the value its claim gives |
| `car_seasons.corroborated` | 1 exactly where `other_chassis` is NULL |

"Derived" is what `verify.py` holds and not the order the build works in: a
loader may write a figure to its column and claim it in the next statement.
It holds the figures and `other_chassis` equal to their claims in both
directions, and `corroborated` to `other_chassis`; `external_source` is words,
and nothing in `verify.py` compares it with them. The other two encodings are not derived
from `claims`, for the reasons in the table above.

**A definition names the sources its rows cite** (`DA-05`). The
`reference` definition named Wikipedia's season tables for a tier F1DB
supplies almost entirely. `PROVENANCE_SOURCES` in `data/current.py` now
declares, for each tier whose definition names registry entries, the words
it names each by; `verify.py` holds every name to the shipped definition and
the declared set to exactly the sources the tier's rows resolve to, so a
loader that brings a new source to a tier fails the build until the
definition names it. That is all it holds. A phrase is matched as text, not
read, and the definition's account of what is cross-checked is prose nothing
checks: a new F1DB table with no second source would fail nothing. Holding
that part is what `checks` (step 4) is for.

## What shipped after v2.28

**`checks`** (`PM-15`): one row per column a check constrains, declared in
`data/checks.py` and written by the build. It differs from the sketch above in
these ways:

- **`value_source` and `against_source`** name the two registry entries a
  `cross` check compared. A `kind` alone would have been the author's word.
  With both named, `verify.py` refuses a pair sharing a host — two Wikipedia
  articles, or two formula1.com pages, are one publisher twice — and, on every
  column whose value comes from the source its row cites, holds each covered
  row to `value_source`.
- **`constrains` returns the rows where the two sources agree**, not every row
  the check read. A row where they differ is in `discrepancies`, where the
  check files what it finds.
- **`rows_covered`** is the count. A check that compared nothing prints the
  same PASS as one that compared everything; here it is a 0, and `verify.py`
  fails on a 0 that `data/checks.py` does not explain.
- **`last_run` and `passed` are not columns.** A database one of them failed
  on is not published, `checks.txt` is the result of the run, and a time would
  make two builds of the same sources differ (`[D-01]`).
- **Not every check has a row**, so what the table says was agreed is a floor.
  Most without one hold the database to itself or are about something other
  than a stored value; `data/checks.py` names the comparisons with a second
  source known to be left out, and why. A few internal checks are declared,
  the ones most easily read as more than they are.

What keeps a declaration honest is that it is compared with the check. Each
declared check hands `verify.py` the keys it found agreeing, collected in its
own comparison, and the last section fails unless `constrains` returns exactly
those. It found two errors in the first draft: a car with no published total
counted as matching one, and two races whose fastest lap is an open
disagreement counted as agreed. What it cannot find is a pair that is not
independent. Review found that one: a chassis's wins were held to its Wikipedia
article through links another part of the build had taken from that article,
and those chassis are now left out.

Two comparisons only `build.py` made are now made by `verify.py` too, from the
harvest files: every race winner, and every fastest lap the season record
credits, against F1DB's.

### What it measures

On 2026-12-23, the rows at least one column of which a second source agreed
on:

| table | rows agreed on | of | what was agreed |
|---|---|---|---|
| `race_entries` | 2,418 | 27,702 | the winner, pole, first on the grid, the fastest lap |
| `qualifying` | 1,136 | 27,214 | first place |
| `standings` | 202 | 34,915 | the first two of each drivers' final table, and one mid-season snapshot |
| `chassis` | 729 | 1,153 | the article's wins, and aspiration |
| `drivers` | 229 | 919 | career wins, poles, fastest laps, podiums |
| `seasons` | 76 | 78 | champion, points, wins, runner-up |
| `circuits` | 33 | 80 | length |
| `season_entries` | 22 | 3,716 | the car number |
| `cars` | 10 | 29 | wins |
| `constructors` | 8 | 150 | wins |

`tools/confidence_rule.py` reads the table now, and the rule it runs is the
one above. Counting whole tables as constrained, it reproduced 60.1% of stored
tiers on the same day; counting rows, it reproduces 4.4%. Almost all of the
difference is F1DB's rows moving from `reference` to `medium`: practice
(50,125), standings (34,673), qualifying (26,078) and race entries (25,284)
lead the list.

That is not step 5 waiting to be run. `medium` is `may_publish = 0`, "confirm
first", and the rule would put it on nearly every fourth place this database
holds, because nothing here compares a fourth place with a second source. Whether that is what
the ladder should say, or `reference` already says it — its definition has said
since `DA-05` that not every table at the tier has a second source — is a
choice about what the tiers mean, and `PM-16` (#248) put it to a person before
anything was derived. So was the grain: a tier is a row's and a check is a
column's, and the figures above let one column speak for its whole row.

## What shipped after v2.29

**The ruling** (`PM-16`, 2026-12-30): F1DB's unchecked rows keep `reference`,
the per-row coverage is published beside the tier, and nothing is moved to
`medium`. So the tier answers one question, what kind of source the row came
from, and a second column answers the other, what was checked.

**The tier follows the source.** `AUTHORITY_TIERS` in `data/current.py` gives
the tiers each authority supports: an official source `verified` or `high`,
which differ in whether the row was read there directly; a published secondary
one `reference`; this project's own writing `medium`; a model's reading
`unverified`, and so is any table marked `unconstrained`. A late build stage
lowers a row typed above that and raises none. It moved 58 rows from `high` to
`reference`, every one resting on a Wikipedia article: the 29 `cars`, 23
`circuits` that cite their own, and the six `team_radio` quotations. `high`
is defined by official publication, and the quality page already said
Wikipedia reaches `reference` and no further. Both tiers are `may_publish = 1`.

**What stands lower is declared.** A tier below its source's is somebody's
doubt about the row, and a source cannot settle it, so it is kept. `TIERS_BELOW`
names each kind of row that does, by table, authority and tier, with why;
`verify.py` fails on one it does not name and on an entry no row stands at. A
row above its source's tier cannot be declared at all.

**`cross_checked`** on the ten tables a cross check covers: the columns of the
row a second source gave too and agreed on, NULL where no agreement is
recorded. It
answers the grain question by not rounding: a winner's row says
`finish_position` and claims nothing of its points. It is read from `checks`,
so it is a floor as that table is, and `verify.py` holds every row of it to the
rows those checks compared. It is not called `confidence_basis`, as the sketch
had it, because the tier does not rest on it. The quality page counts it by
table, and a driver, constructor, circuit, car and season page prints its own
beside the tier. The facts artefact leaves it out, as it does `checks`.
