# The upstream dependency

**Status:** recorded. Nothing changes today; this page exists so that the
day F1DB stops, changes shape or changes licence is met with a plan that was
written while nothing was wrong.

## What comes from it

[F1DB](https://github.com/f1db/f1db) is a versioned, openly licensed
(CC BY 4.0) database of Formula One results and registers, re-released after
every race with a public commit history. Since v2.15 it is this project's
primary source for results as well as registers. At v2.23 it is the cited
source of 115,161 of the database's 119,280 table rows — about 96 per cent —
and the source, wholly or mostly, of these tables:

| Table | Rows | What F1DB supplies |
|---|---|---|
| `standings` | 34,498 of 34,563 | championship standings after every round |
| `qualifying` | 26,997 | every qualifying sheet |
| `practice` | 49,664 | every practice, warm-up and pre-qualifying session's classification, 1977 on (LV-03) |
| `race_entries` | 26,318 of 27,482 | the full classification of every race |
| `pit_stops` | 22,481 | lap, order and pit-lane time of every stop (the time loaded since AF-140) |
| `season_entrants` | 1,925 | who entered what, season by season |
| `chassis` | 1,153 | every chassis that has raced |
| `sprint_results` | 590 | every sprint classification |
| `sprint_qualifying` | 466 | the session that sets each sprint's grid, 2023 on |
| `engines` | 424 | the engine register |
| `circuit_outlines` | 160 | the outline of every circuit layout, drawn by Jules Roy, and through `races.f1db_layout_id` the layout each race ran |
| `driver_relations` | 86, added after v2.28 | which drivers are related, as each one's own entry states it (PD-46) |
| `drivers` | 680 of 862 | rows admitted to the register from F1DB's |
| `constructors` | 95 of 150 | likewise |

The figures are a query, not a fact to maintain:

```sql
SELECT COUNT(*) FROM race_entries WHERE source LIKE '%f1db%';
```

What does **not** come from it, and stands on its own: the winner of every
completed race (`harvest/races.txt`, hand-written from Wikipedia to the end
of 2024; hand-entered rows citing formula1.com for 2025–26), the pole and
fastest lap of every race the hand-written `harvest/poles.txt` has reached
(F1DB fills in where that harvest is silent: `verify.py` names each pole so
credited until the harvest catches up, and `build.py` prints the count of
fastest laps it filled); the seasons table with every
champion and runner-up; the circuits; the car specifications
(`tools/wikispec_fetch.py`, from each chassis's own article); the regulation
limits (FIA documents); the centrelines (OpenStreetMap, shipped separately);
and every derived table, `records` among them.

## How it arrives

`tools/f1db_fetch.py` clones F1DB at its latest published release — never
the tip of its branch, which carries fixes not yet released — reads its YAML
and rewrites the generated files in `harvest/`: pipe-delimited text, one row
per line, with the release's tag and commit in the header of every file. The build reads those files
and never the network. **The repository holds a snapshot**, and the snapshot
is what `build.py` turns into `f1.db`; the F1DB version in play is stated in
`README.md` and in the header of every generated harvest file.

Two files arrive by a second route. F1DB's career totals per driver and per
constructor are computed by its own build and published only in its release
artefacts, not in the source tree the clone reads, so
`tools/f1db_totals_fetch.py` reads `f1db-drivers.csv` and
`f1db-constructors.csv` out of a release's `f1db-csv.zip` into
`harvest/f1db_driver_totals.txt` and `harvest/f1db_constructor_totals.txt` -
checked against the release's own checksum, and against the deed at the
tagged commit. They are pinned to the release the harvest was read from, and
every refresh fetches them again straight after the harvest, so they always
name the same release - `verify.py` fails when they do not. The driver totals
are the named source the career figures typed into `data/drivers.py` are
checked against (PM-57, #624), and the figure a driver still racing is held
to (CR-69, #785): a total from an older release goes stale with that driver's
next result. The same file carries F1DB's best grid position and race laps per
driver, which `verify.py` holds the race records to (PD-45, #520): the laps to
the lap, and the grid to F1DB's figure or a difference declared in
`BEST_GRID_DIFFERENCES`, `data/harvest.py`. The constructor totals are the
figure a constructor still racing is held to (CR-117, #1279): its win total is
derived from the race records, because McLaren's typed one stopped the refresh
at its next win.

`.github/workflows/refresh.yml` runs the fetch daily at 06:00 UTC, and every
three hours from a race weekend's first session until 72 hours after it. If the
harvest has not changed it stops there. If it has, it rebuilds, runs
`verify.py`, the loader unit tests, the JSON export, the site build and the
site's tests, and only when every one of them passes opens a pull request
with the refreshed harvest and artefacts, which merges itself once CI's
required checks pass `[D-45]`. A refresh that fails commits nothing and the
site keeps the last good snapshot.

**Each refresh that lands is recorded (SD-23).** Before the pull request,
`tools/refresh_log.py` compares the rebuilt `f1.db` with the one it replaces
and writes one line on top of `web/src/lib/refreshes.js`: the F1DB release,
the races whose result arrived, and how many rows moved for the races that
had one already.
`/changes` and `feed.xml` list the last thirty; tagged releases are kept for
good in `web/src/lib/changes.js`. A refresh landed by hand dates
`BUILT` and runs the same tool once the database is rebuilt; `tests/test_refresh_log.py` fails while
the harvest is from a release the newest line does not name.

**One race's failing rows are held back, not the whole refresh (AF-90,
`[D-56]`).** `tools/refresh_hold.py` runs the build and `verify.py` for the
workflow. When they fail, it tries leaving out, one at a time, the rows the
fetch has just added for one race to one of the per-race files
(`HOLDABLE` in `data/harvest.py`: results, sprint results, qualifying,
sprint qualifying, practice, standings, pit stops, fastest laps). If
exactly one such set, left out, lets everything else pass every check,
those rows stay out of the harvest, `harvest/held.txt` names them and the
checks they failed (or that the build refused them), the build makes that
line an open `known_gaps` row, and the rest of the refresh lands. If none does, or more than one, the run
fails whole as before. The checks are not loosened: what lands passed
`verify.py`, and the one allowance it makes - a held race need not have
rows of the file it is held from - is tied to a line of `held.txt` and its
`known_gaps` row. Every refresh that rebuilds starts by emptying
`held.txt`, so the held rows are tried again on each run and land on the
first in which they pass - after F1DB corrects them, or after the pull
request that corrects the check merges. `held.txt` is never edited by hand:
emptying it without the rows would drop the record and leave them missing.

**A failing refresh says so (SD-35).** Every run ends with a `report` job
that keeps two alarm issues, and a third described below, each found by
its label so a run that fails eight times a day is one issue rather than
eight. `refresh-failing` opens on the first run in which a job fails or
times out, or which holds a race's rows back, names the step or the rows, is rewritten on each repeat and commented
on only when what is failing changes, and closes on the first run after it
that gets through `land` with nothing held back. `results-late` opens
while a race is more than three days past its date in `races` with no
result, and closes when none is. That second one is measured against the
race dates rather than against the refresh, so it holds when the refresh
is not running at all, and raises nothing through a break or the winter,
when no race date passes. A round F1DB's calendar for that season no
longer lists is taken as cancelled and raises nothing; a season F1DB does
not hold yet counts on the dates typed in `data/current.py`. From 1
February it also flags a season with no calendar. A refresh pull request
that CI refuses after `land` has opened it counts as failing too (SD-36).

Both alarm issues are opened as items of the queue (AF-89): assigned to the
repository's owner, so GitHub tells them, and given an `AF-n` id and the
labels `file.py new` would, so the backlog loop takes them. The job cannot
write the Lap Ledger board, which is user-owned; `next.py` reads an open
alarm with no status as *Now*, and puts it and any alarm at *Now* above what
a person placed there, so the next loop fork takes it first. Neither is
closed by a pull request: a fix says `Refs #n`, and the next run that proves
it closes the issue.

**A title decided early says so too (LV-16).** `verify.py` warns, and does
not fail, when the arithmetic of `tools/title_decided.py` has decided a
title with rounds still to run and `seasons` names no champion: a failure
would hold back the race that decided it. A warning reaches nobody during
an unattended refresh, so the `report` job asks the same question of the
committed `f1.db` on every run and keeps one `title-decided` issue open
while the answer is yes, assigned to the owner. It opens as a live-data
item, `LV-n`, and is not an alarm: the loop does not take it until a person
gives it a status. A pull request that records the champion, with its
source, closes it with `Closes #n`, and so does the first run that finds
nothing missing.

**A result that ends a record a note claims warns as well (PM-65).** Notes
state records in prose, "nobody has since", and `tools/note_claims.py`
declares the ones a later result could end, each with the query that answers
it. `verify.py` warns, naming the note and who holds the record now, and does
not fail, for the reason above. The answer is to reword the note and its
claim in one pull request; rewording the note alone does fail.

**Checking the sync by hand.** Look at the check date in the site's footer
or on `/changes`: it is the last morning a refresh got as far as fetching
F1DB, and a date more than a day old means runs are failing - the Actions
tab's *refresh the harvest* runs say where. Then run
`python3 .github/scripts/refresh_health.py` in a checkout of `main`: it
reads the committed `f1.db` and F1DB's calendar in the harvest, prints
every race more than three days past with no result, and exits 1 if there
is one. `--now YYYY-MM-DD` asks the same question of another day. An open
`refresh/f1db` pull request with a red check is a refresh CI refused.

## What refuses a bad load

Four cross-checks hold facts this project held before F1DB was read, and a
load that disagrees with them fails the build rather than overwriting them:

1. the winner of every completed race, from the hand-written harvest and the
   2025–26 rows — a race whose classification disagrees is refused whole;
2. the champion, the runner-up and both point totals for 76 of the 77
   seasons in `seasons` — the one in progress is not compared — which the
   final standings must reproduce;
3. qualifying position 1 against the pole-sitter already stored — the 13
   races that differ are grid penalties and sprint weekends, and the count is
   pinned in `verify.py` rather than filed in `discrepancies`, because two
   sources describing different things is not a disagreement;
4. the (constructor, season) → chassis mapping against the `CAR_SEASONS`
   assertions proved against published win totals.

A change in F1DB's shape does **not** stop the fetch tool, and this is worth
knowing: it reads fields with `.get()`, so a renamed field yields an empty
column, and a moved or renamed YAML file yields zero rows, silently. What
stops a shape change is downstream. The fetch tool exits on a position code
it does not know — "the vocabulary has changed; decide what it means before
storing it" — and `verify.py` holds a **row floor** for eleven F1DB
tables (`race_entries`, `qualifying`, `standings`, `pit_stops`,
`sprint_results`, `season_entrants`, `chassis`, `engines`, since LV-03
`practice` and `sprint_qualifying`, and since PD-46 `driver_relations`) at
their counts as of v2.22, or of their arrival, added
after a database built with `standings.txt` deleted, 34,498 rows gone,
passed every gate; `drivers` and `constructors` have no floor, and are held
instead by `build.py`'s admission check, which refuses a driver the register
names and the harvest no longer carries. A shrunken or emptied table fails
the build; an emptied column is caught only where a cross-check or a NOT
NULL constraint reads it. A change in F1DB's content that the four
cross-checks cannot see would land, which is why `discrepancies` exists and
why the end-of-season standings are compared with hand-entered formula1.com
rows wherever one is held — two seasons today, 65 rows, nine of them
disagreeing on 2026 points and recorded as such — a spot check refreshed by
hand, not a process.

## If F1DB stops

Nothing breaks. The snapshot builds forever, offline, and the committed
database stays exactly as redistributable as it was. What happens is
**staleness**: the daily refresh fails at the clone, commits nothing, and
the site goes on showing the last race in the snapshot as the most recent,
and the next one as still to come. That is visible — every page dates the
build — but nobody is told; a failing scheduled workflow is an email to the
repository owner and nothing more.

The replacements, in order of how much they cost:

- **Jolpica-F1** (the Ergast successor) holds the same facts under
  CC BY-NC-SA. The non-commercial clause means its rows may be loaded onto a
  local copy and never into the committed database — the position
  `known_gaps` #2 (`finish_position`) stood in for seven versions. A
  fallback for a private build, not for the published one.
- **formula1.com** is classified facts-only, and that classification
  (`SOURCE_LICENCE`, `data/current.py`) forbids a substantial extraction of
  its database as well as any copying of its expression. The 478 rows citing
  it today (`./f1 licences`) are a check, not a load, and that is the scale
  the classification covers. A loader that pulled the full classification from it would be a
  different use, and whether the terms allow it is a question a person
  answers by reading them — not one this page or a fetch tool decides.
- **The hand-written harvest** carries the winner of every completed race,
  the pole and fastest lap of every race it has reached, and the champion of
  every season, so the register of what happened does not depend on F1DB;
  the full classification, qualifying, practice, standings and pit stops do.

## If F1DB changes licence

The licence a snapshot was received under does not change under it. The
CC BY 4.0 grant is irrevocable (section 2(a)(1) of the legal code) and runs
for the term of the copyright, ending only on the licensee's own breach
(section 6(a)), so the committed harvest stays redistributable with
attribution whatever a later release is licensed as. That is this project's
reading of the legal code, not legal advice; before it is relied on
commercially, someone qualified reads the sections. What must not happen is a *later* release
being fetched under the old assumption: the fetch tool stamps every header
"CC BY 4.0" from a constant, not from F1DB's licence file, so a relicensed
release would be fetched, stamped with the old licence, rebuilt, and — if the
four cross-checks passed — committed and deployed by the refresh workflow
before anyone read it. That is the one path by which this project could
publish something it may not, and it is closed (`PM-27`, #83): the fetch
tool reads F1DB's licence file and stops when it is not the deed classified
in `SOURCE_LICENCE`, so the refresh fails at the fetch and commits nothing.

Which F1DB text governs has been read too (`PM-61`, #680). F1DB's
README, at v2026.14.0 (1e000821) and still at v2026.17.0 (3c980fd5),
defines a link labelled `CC BY Plaintext` that points to the CC BY-SA 4.0
legal code. The README never uses it: its licence statement says CC BY 4.0
and links the CC BY 4.0 deed, and the LICENSE file at the root is the
Attribution 4.0 International legal code. This project takes the LICENSE
file as binding and the link as an upstream typo, not as a sign the licence
is ambiguous, so nothing here changes: `licence_check()` in
`tools/f1db_fetch.py`, which `tools/f1db_totals_fetch.py` shares, reads the
root deed and not the README. Reporting the typo upstream is the
maintainer's to do.

## Who to tell

F1DB is maintained in the open at github.com/f1db/f1db; a data error found
here that traces to it is theirs to fix upstream, and is reported there
rather than corrected by hand in a generated file — a hand edit lasts until
the next fetch. `known_gaps` #14 records the one case so far where F1DB is
inconsistent with itself — its 2011 Australian Grand Prix classification
omits the two cars its own qualifying sheet holds as excluded under the 107
per cent rule, where its 2012 classification records the same case as DNQ —
and records it as a gap rather than typing the rows in.
