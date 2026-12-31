# Decisions and the reasons for them

Every rule in `AGENTS.md`, `CONTRIBUTING.md` and the loop's skills carries a
one-clause reason inline. This file holds the rest of the story: what went
wrong, when, and what was measured.

**Read a `[D-nn]` entry before you propose changing the rule that cites it.**
That is the only time you need this file. An agent doing an item does not
read it; the clause in the rule is enough to work by, and the entry here is
what stops a tidying pass from erasing a decision it does not recognise.

Nothing here is deleted. A decision that was reversed says so, with the date
and the replacement, because the reversal is itself a decision.

---

## The build

### D-01 · `BUILT` is a constant, not `date.today()`
The database must be a pure function of its sources. CI compares the
committed artefact against a fresh build, and the browser caches on a digest;
a real timestamp breaks both. Re-proposed often enough to be listed under
*Measured and rejected*.

### D-02 · Never hardcode a column list against `circuit_geometry`
Three places wrote out twelve columns. `main` added three more, and every
copy would have silently dropped them. Derive from `PRAGMA table_info` or
`sqlite_master`, the way `build.py` does when it moves the geometry rows out.

### D-03 · `make all` before a commit, never `make check`
`check` does not run `export`, so it leaves `f1_compat.json` stale — and CI
compares the committed copy against a fresh one. Anything that changes
`VERSION` or the data changes that file too.

### D-04 · `make lint` belongs in the local order too
`make ci` is CI's *Python* job only. `lint` (Ruff, Biome, actionlint) is a
separate job, and a lint failure reached CI on `AF-12` because nothing local
ran it. A machine without ruff gets only a warning from the precheck, which
is why the rule names the step rather than trusting the tool to be present.

### D-05 · The declared-deviation count is not written in the rules
`CLAUDE.md` deliberately does not state how many declared deviations there
are. It said "14" for exactly one day, before two `fastest lap` rows were
filed, and nothing checks a number in that file. `verify.py` reports the live
figure.

### D-39 · A figure in database prose is a token, not a number — 2026-09-22 (`CD-38`, #498)
`source_registry` prose is rendered straight onto `/data/sources`, and its
figures were typed. On 2026-09-22 it said the full classification covered
1,161 races in 27,555 entries against 1,163 and 27,504 held, and qualifying,
standings, pit stops and the two Commons totals were stale beside them —
26,975 against 27,017, 34,495 against 34,597, 22,472 against 22,506, 602
against 742. Nothing read them, so they drifted one race weekend at a time,
exactly as the README's counts had before `[D-03]`'s `readme_figures.py` and
as `races.note` had under `AF-63`.

The remedy is that file's idea pointed at the database's own prose, and it
retires the class rather than reporting it: a figure is a `{{fig:name}}`
token in `data/*.py`, `build.py` expands it off the counts in a late
stage — after every loader, because the tables it counts are filled by the
stages above — and `verify.py` re-expands the literal and compares the stored
prose whole, the way it already does `meta.coverage_note`. A token that
survived into any text column of any table is refused, scanned from `PRAGMA`
rather than a list for the reason `[D-02]` gives. `tests/test_prose_figures.py`
plants a stale figure and a stray token in a copy and shows the gate closing,
because a check that only ever runs against the database the same build wrote
would read as a pass however it was written.

Three things stay typed, and the rule says so. A figure about another
source's holdings — Jolpica's 628,454 lap times, its 118 of 26,082 readings —
counts rows that are not here to count. A figure `verify.py` already pins as
an invariant, like the races where the credited pole-sitter was not the
fastest qualifier, is checked where it is pinned; a second place to state it
is a second place to be wrong. And a figure house style spells out —
"sixteen distinct licence strings", which `web/src/queries/sources.js` and
`schema.sql` also spell — stays spelled, because the mechanism writes digits.

The scope is `source_registry`, the table `/data/sources` renders, and the
rule in `CLAUDE.md` says so rather than claiming the whole database:
`known_gaps` prose carries the same typed figures on `/data/quality`, `PROSE`
is built to take a second accessor, and that sweep is its own item because
each of its figures needs a reading of what the sentence around it claims —
one is a harvest file's row count, one a past state in the past tense, two
are Jolpica's. A rule stated more broadly than it is enforced is the kind
nobody can rely on.

That sweep landed as `CD-45` (#565), and `known_gaps` is the second entry in
`PROSE`. On the day it said 1,161 races, 27,555 entries, 874 chassis, 22,481
pit stops and 602 / 265 / 337 photographs against 1,165, 27,548, 878, 22,526
and 623 / 277 / 346 held, and gap 6 said 1,161 race articles for 1950 to 2017,
which ran 976 races. The reading added a fourth typed class
— a past state in the past tense ("1,260 of 2,424 entries carried no
constructor", "the review of #91 reproduced all 115 it then held"), which the
count today would falsify — and took the harvest file's row count out of its
sentence, because a file is not a table this can count.

---

## Licensing and redistribution

### D-06 · Four tables stay empty; two are checked by source
`laps`, `stints`, `race_timing` and `race_control_messages` hold FOM-owned
data. The empty `laps` table is a licence decision, not a missing feature —
`docs/TIMING-ARCHITECTURE.md` before reopening any of it. `F1_LOCAL_TIMING=1`
downgrades the failures to warnings for local work; never in CI, and never
commit a database built with it. `ci.yml` runs
`verify.py --redistribution-only` against the *committed* database before the
rebuild, because that is the only moment a bad commit is catchable.

### D-07 · ODbL geometry ships as a second database, never merged in
Two independent databases distributed together are a *Collective Database*
under ODbL and the share-alike does not reach across. Merging them makes a
*Derivative Database* and would put 117,000 unrelated rows under ODbL. A
merged local copy is fine to hold; it is simply not the file to publish.
Anything that publishes `f1.db` publishes `f1-geometry.db` beside it —
omitting it ships zero centrelines with no way to obtain them.

### D-08 · A licence class is required, and there is no default
`SOURCE_LICENCE` in `data/current.py` classifies all 16 sources. `build.py`
refuses an unclassified source where it assembles `source_registry`, and
`verify.py` fails on any row citing a `no` source. Adding a source means
classifying it.

### D-51 · The Wikipedia-cited race rows are bare facts; the prose stays share-alike — 2026-09-30 (`PD-41`, #481; recorded by `PD-52`, #740)
**What was decided.** The rows citing a Wikipedia season article — every
championship race the season harvest covers in `races`, and its winner in
`race_entries` — are bare facts, on the reading
`docs/COMMERCIAL-READINESS.md` already gave the formula1.com rows: results,
dates and positions are not the expression CC BY-SA protects. The ruling's
count also took in the other rows citing Wikipedia outside `claims` and
`driver_note_sources` — in `drivers`, `cars`, `regulation_limits` and
`team_radio` — and the document says how it breaks down; the radio rows
among them are quotations, which stay share-alike as expression. The
Wikipedia-derived prose fields are not facts and keep CC BY-SA 4.0. A CC BY
4.0 facts artefact is to be published beside `f1.db` on the pattern of
[D-07], leaving out the prose and anything else that stays share-alike — the
six radio quotations among them, on the reading; `f1.db` itself stays CC
BY-SA 4.0. The figures are spans in that document, written
from the database, and are not repeated here.

**Why.** Nearly every sourced row cites F1DB under CC BY 4.0, yet the
share-alike on the Wikipedia-cited minority reached the whole release, so a
builder found this project strictly less usable than its principal upstream —
and the part worth having, the cross-checks, `discrepancies` and
`known_gaps`, was the part they could not take cleanly. The reading written
for the decision (`PD-51`, #662) found no prose, expression, selection or
arrangement of Wikipedia's on those rows: a result is the sport's, not an
editor's, and database copyright needs selection or arrangement that is its
author's own intellectual creation (CDPA 1988 s.3A; *Football Dataco v
Yahoo!*, C-604/10). F1DB states every one of the same facts, and the winner
cross-check refuses a race where the two disagree.

**Rejected.** Relicensing `f1.db` whole, because it waits on the prose pass
(`PM-17`, #249). Stating CC BY-SA as permanent, because it leaves the project
strictly less usable than its upstream.

**Not decided here.** The database right: whether one reaching these rows
subsists is unsettled and turns on facts about Wikipedia's makers that nobody
holds, so whether the artefact stores the race rows as they are or rebuilds
them from F1DB is open, as is which other Wikipedia-touched sets (`claims`,
`driver_note_sources`, the column-level values the document lists) it may
carry. Those are measured first under `PD-53` (#741). **Nothing is offered
under CC BY 4.0 until `PD-53`, `PD-54` (#742) and `PD-55` (#743) ship**;
until then `LICENSE-DATA` is unchanged and every row ships CC BY-SA 4.0.

An unattended run's attempt to write this down, on 2026-10-03, was refused by
the permission classifier as weakening a control. Recording a ruling the
maintainer has made is not that, but the classifier cannot tell a ruling from
a fork's own reading, which is the point of it; the maintainer approved the
record on 2026-10-05 (#740) and it was made then.

---

## The front end and the deploy

### D-09 · Deploy-time steps go in the npm chain
There was a `tools/cloudflare-build.sh` and it is gone. The dashboard's
build-command field named it, the build log announced the npm chain, and
three deploys were spent putting a step into a file that never executed.
**A build step whose execution you cannot establish is worth less than no
build step.**

### D-10 · A non-fatal step must report where it can be read
Build logs are off for this project, so a silent failure is invisible. The
Parquet step's failure hid for three rounds because of it; it now writes
`public/build-status.txt`, served at `/build-status.txt`, on success as well
as failure.

### D-11 · CI is the gate, not the deploy
The deploy does not rebuild the database or re-run `verify.py`. `ci.yml` does
both on every push and compares the committed artefact against a fresh build.
Do not move that gate to the deploy.

### D-12 · Route-level code splitting: measured and rejected
The bundle is 398 KB raw / 118 KB gzipped, irrelevant beside the database the
browser downloads (4.4 MB gzipped, 20 MB raw).

### D-13 · An HTTP range-request VFS: measured and rejected
No source has lap times under a redistributable licence, and prerendering
already took the download off the first-paint path.

### D-53 · The design system is adopted, and grows in the PR that needs it — 2026-10-06
On 5 and 6 October thirteen layout changes each fixed one page type well,
and together they left five two-column systems, seven text widths and eight
opening bands. None was wrong against anything, because nothing was written
down for it to be wrong against. VD-75 (#843) wrote `docs/design-system.md`
in three versions; the maintainer chose version A the same day, to be built
in seven reviewed steps (VD-78 to VD-84). VD-78 landed the grid, the measure
and the tests that hold them.

VD-85 (#872) adopted it at the maintainer's request. Web work follows it;
the front-end reviewers hold a diff to it as their item 11; the five design
critics judge against it and file drift against the rule it breaks;
`CLAUDE.md`, `CONTRIBUTING.md` and the backlog-item skill point at it and
restate none of it.

Two things keep adoption from freezing the site. **Only what is built is
held against a page:** each section says built or pending, because a
reviewer holding a page to a rule whose step has not landed would fail every
page for a component that does not exist yet. A pending section asks one
thing of new work, that it builds no rival to what the step will build; the
principles bind from adoption. **A feature extends the system in its
own pull request**, adding what it needs marked provisional, built from the
tokens and tested where a test applies; the reviewer judges the extension's
coherence, not whether the system already had it. A provisional component
becomes core when a second page uses it or at the next design pass, and
each design pass starts by listing them. Forbidding off-system work outright
was the alternative, and a system nobody can extend gets routed around,
which is the drift it exists to stop.

What a feature cannot do alone is change or reverse a rule, or relax a floor
check: that takes an entry here and the maintainer's ruling, as the
system's §8 says.

### D-57 · A table that scrolls sideways has no sticky heads — 2026-10-14 (`VD-98`, #947)
The design system listed sticky column heads as a part of every table.
VD-89 (#901) made them stick on a table that fits its box: DataTable marks
it `data-fits`, its scroller goes, and the page holds the heads under the
masthead. A table wider than its box cannot do that. It scrolls sideways
inside `.table-scroll`, which is a scroll container in both axes that never
moves vertically, so `position: sticky` holds to it and the heads stay at
the table's top. That is most long tables below 768 px, and the register
from 768 to 1180.

Three ways to keep them were on the item: a bounded box, the wide table's
scroller made to scroll vertically too, at most a screen less the masthead
tall; a follower, a script moving the heads with the page's scroll; or
taking sticky heads out for a table that scrolls sideways. Each changes
what the system promises, so it was the maintainer's ruling under §8's
*Changing or reversing*.

The maintainer ruled on #947, 2026-10-14: the third, as best for
accessibility. The ruling's reasons: no nested scroller to trap touch or
magnifier users, nothing laid over a focused cell, and a screen reader
announces a cell's column from its `th` whatever its position. The item
had also counted the other options' costs: a bounded box would have made
the Back contract (IX-46) restore the box's scroll as well as the page's,
and a follower is a scroll-linked effect on the main thread that lags on a
phone. What the third costs is a sighted reader of a wide table on a phone,
who loses the column names once the heads scroll away; that is VD-99
(#972), an item of its own.

`smoke.mjs` (*Sticky column heads*) holds all three cases: heads under the
masthead on a table that fits, at the top of the box on a figure's numbers,
and not sticky on a table wider than its box.

### D-61 · A chart with no owner is drawn in ink, the accent on the value the page states — 2026-10-27 (`VD-94`, #924)
Every chart that belonged to no team or driver drew its marks in
`--series-1`, slot one of the dataviz skill's reference categorical palette,
which `charts/palette.js` itself called a brand-neutral placeholder. The
design review of 2026-10-08 named the same blue on home, season, race and
records as one of the three strongest signs that the site was generated
rather than designed (DR-01).

The rule it changes is the accent's. The system gave `--accent` one job,
"you can act on this", with the fastest lap beside it, and `palette.js`
kept it off data marks on purpose: a mark wearing it would look clickable.
DR-01 asked for single-series charts in ink with the accent on the one
value that matters, and sourced liveries and racing colours on team and
driver series, with the reference slots only as the fallback. That changes
what an existing rule says, so it is §8's *Changing or reversing*; the
maintainer accepted the review, this change with it, on 2026-10-08, and
that acceptance is recorded on the item.

What it costs is the accent's single meaning. It holds where it is spent:
on one mark per chart, never on a whole series, and always beside a printed
value or name, so the mark is never the only cue (1.4.1). The pair was run
through the same validator as the slots, and the numbers are in
`palette.js`. What it does not change: text never wears a chart colour,
three slots are still the cap where several series have no sourced colour,
and a chart in liveries takes no accent, because a red mark among team
colours would read as Ferrari's.

### D-62 · Labels are Saira, sentence case; monospace is machine text — 2026-11-03 (`VD-91`, #921)
The eyebrow above every h1, every tile label and every column head were set
in JetBrains Mono, in capitals tracked by 0.14 to 0.2 em, the eyebrow and
the pills at 10 px, and every figure in a table was in the same face. The
design review of 2026-10-08 named that register as the site's main texture
and its strongest sign of being generated (DR-02): an in-page detector read
the eyebrow as a hero chip on four page types and the 10 px step as
undersized text on eight of nine pages.

The rules it changes are the system's own. §2 gave the eyebrow and the pills
`--size-1`, mono and tracked; §3 set the tile label in mono; §7 kept the
small tracked type for the instrument-panel identity, against its cost at
low DPI. That is §8's *Changing or reversing*; the maintainer accepted the
review, this change with it, on 2026-10-08, and the acceptance is recorded
on the item.

Labels, column heads, counts, pills and the eyebrow are now Saira 500,
untracked, at 11 px or more, in the words as written: a label in sentence
case, a pill in lower case as the confidence tiers are stored, the
eyebrow at 13.5 px in the body face. Text the capitals used to hide is now
written in sentence case at its source, as the disagreement box's field
labels are. A figure in a column lines up in Saira's own
tabular figures rather than in a second face; a tile's figure keeps the
display face. Monospace stays where the text is a machine's: SQL, code, a
key, a URL, and an id shown as stored, like an engine's beside its team. Capitals and tracking stay where they are the
display face's, on headings. `--size-1` is retired and left as a hole in the
numbering, because renaming ten steps would move every rule and document
that names them. What it costs is the instrument-panel look the mono gave
the numbers; what it does not change is the rest of the scale, the weight
steps, the
vocabulary (VD-81's words stay, in a different register) or any contrast
floor: every label keeps its ink, but for the eyebrow, which moves up from
`--ink-faint` to `--ink-soft`.

### D-63 · A tinted paper and ink; a rule over a tile or card, not a box round it — 2026-11-03 (`VD-93`, #923)
The ground was `#f3f4f6` and the panel `#ffffff`, exactly Tailwind's
gray-100 and white, every ink and rule leaned blue (OKLCH hue 259-271) away
from the one red, and a hairline frame went round every block: each tile,
each of the twelve record cards, each of home's eight doors, its two rounds,
its four conventions and its four onward routes. The design review of
2026-10-08 named both as signs of a generated page (DR-04, Hallmark gates
3, 7 and 9).

The rules it changes are the system's own: §2 gave tiles, figures, tables
and cards one frame, and §3 had every tile draw its hairline as a frame.
That is §8's *Changing or reversing*; the maintainer accepted the review,
this change with it, on 2026-10-08, and the acceptance is recorded on the
item.

The surfaces, inks and rules keep their lightness, or close to it, and turn
warm, toward the accent, in both themes, so no contrast floor moved under
its threshold. Light `--ink-soft`, which is also the chart ink beside the
accent, stays the least tinted: warmer, it fell to 5.1 apart from the red
under a protan simulation, under the validator's floor of 6, and it now
reads 8.0, a floor `conventions.mjs` holds; `--panel-sunk` is held to the luminance it had, because the
livery pairs were stepped to clear 3:1 on it, five colours of them by less than 0.03. A tile,
a record card, a door and home's rounds and conventions are now each under
a rule on the paper, and the onward band's routes are words under the
band's own rule. Figures and tables keep their frame: a reader reads inside
them. Home's two grids of doors are one index of nine. What it costs is the
instrument-panel look of a strip of boxed readings; what it does not change
is the grid, the measure, the templates, a single contrast floor or the
gap between card siblings.

### D-64 · Serve the value, and give it character — 2026-11-13 (`VD-107`, #1328)
Principle 1 read "Serve the value. … Decoration that delays it is a defect,
whatever its taste", and `visual-design-critic` opened its frame with the
same sentence and told itself not to redesign. Every pass that followed
that rule pushed toward restraint, and the site it produced was correct,
coherent and, in the maintainer's words of 2026-11-13, "a bit dry and
boring, with some pretty basic graphs and tables". The 2026-10-08 review
(DR-01 to DR-08) dealt with type, layout and chart colour; nothing in it,
or in the queue, made a chart richer.

The rule it changes is the system's first principle, so this is §8's
*Changing or reversing*; the maintainer ruled on 2026-11-13, choosing to
amend it, and the ruling is recorded on the item. It now reads "Serve the
value, and give it character". Decoration that delays a value is still a
defect. What is no longer a defect is character that costs no lookup:
colour with a meaning, annotation, a page with a point of view. A page that
is correct and dull now has a defect too.

With it, the critic gained a third question ("does it have character?"),
findings tagged defect, drift or ambition, a mockup for each bolder
direction, and `.claude/critique/visual-direction.md`: mostly data
journalism, with some of a broadcast's energy, as the maintainer chose.
The brief's third constraint was corrected at the same time: since AF-04,
`lib/liveries.js` holds a team's sourced colour from 2010 where it has one
(`LIVERY_GAPS` names the rest), so "there are no team livery colours" had
stopped being true and would have ruled out the
team colour the direction asks for. No design skill from outside the
project was installed: Impeccable runs a downloaded binary and installs
hooks, so its ideas were restated, with credit, and nothing of it runs.

What it does not change: the floors in §7, principle 4 (the static page and
the app are one page), D-61's one accent per chart, and the rule that no
hex value is claimed as a sourced fact.

### D-65 · A team-mate from the same team takes that team's second livery colour — 2026-11-14 (`VD-122`, #1346)
D-61 draws team and driver series in their sourced liveries, one colour per
team. A comparison of two team-mates, the one place the site sets two
drivers side by side as the subject, then has one colour for both: Norris
and all three of his team-mates drove for McLaren. The first version of the
team-mates comparison (P06 in the visual critique of 2026-11-13) was grey
bars, and the maintainer sent it back as "very boring".

The second version drew the team-mate in the livery's second colour as
`lib/liveries.js` holds it (McLaren's anthracite against Norris's papaya).
No rule covered a team's second colour standing for a person, so the review
page named it as a question beside the design, and the maintainer approved
both on 2026-11-14. It is §8's *Changing or reversing*; the ruling is
recorded on the item.

The rule: where two drivers compared side by side drove for one team, the
first takes the team's colour and the second its second colour; where the
livery holds no second colour, the second driver is drawn in ink.
`lib/liveries.js` holds a light and dark pair only for a livery's lead
colour, and `conventions.mjs` holds each pair to 3:1, so the build adds a
dark-theme value for the second colour and extends that check to it. What it
does not change: a name always sits beside the mark, a chart in liveries
takes no accent (D-61), and no hex value is claimed as a sourced fact, since
the second colour is a sourced statement of what the team raced in, as the
first is.

As built (VD-122): the second colour is the accent a mark already draws
(`liveryPair`), and its pair moves in both themes, not only the dark one,
because a pale accent - a white, BWT pink - fails 3:1 on the light panel as
anthracite fails it on the dark. Two liveries' accents cannot be moved to
3:1 and still be told from the lead (McLaren 2015-16's black against its
graphite, Sauber 2013-14's white against its dark grey); they carry no
second, and their team-mates are drawn in ink. The ink is `--ink`, not the
chart's softer `--series-ink`, which sat too near the German silver of the
1954-55 Mercedes. With no colour on record at all, the pair takes the two
chart slots, as D-61's third rule gives any two series without one.

### D-66 · Prose in a text serif; capitals for the page title alone — 2026-11-16 (`VD-96`, #928)
Every voice on the site was one sans, Saira, in its condensed cut for
headings, and condensed capitals were set on the page title, on every
section head and on a car's and a circuit's name on its card. The design review of 2026-10-08 named it (DR-03, Hallmark gate 55, and
an in-page detector's `tight-leading` on /records at 400 px): a lede, a note
and a line saying where a figure comes from had no voice of their own.

The rules it changes are the system's own: §2 gave every role but machine
text to Saira, and section heads were among the display headings set in
capitals. That is §8's *Changing or reversing*. The review proposed a text
serif and named two; a side-by-side comparison of both against the site as
built, on a race page, a driver page and /data at 400 and 1440 px in both
themes, was published on the item on 2026-11-14, and the maintainer ruled
on 2026-11-16: Source Serif 4, and section heads in the words as written,
with the page title in capitals. The ruling is recorded on the item, and
the comparison is `docs/critiques/2026-11-14-serif-comparison/`.

The comparison recommended Source Serif 4 over Newsreader because at the
scale's existing steps it holds Saira's size and colour, so the voice
changes without re-tuning the scale; Newsreader, the more literary, set
visibly smaller and would have needed a size step of its own. The prose roles are named in §2
*Type* and held by `conventions.mjs`; labels, tiles, tables, pills,
controls and headings stay in Saira, as D-62 set them. What it costs is a
fourth face on the font request. What it does not change: the scale, the
weights, the inks, the measure, any contrast floor, the label register, or
the page title's capitals.

### D-67 · A race's disagreements follow its classification, closed — 2026-11-20 (`VD-131`, #1399)
§3 and §5 placed the disagreement box directly above the table it
concerns. On a race page that is the classification, and on 44 of the
1,169 completed race pages the box stood between the tiles and the table at
366 to 1,702 px (the 2001 Belgian Grand Prix, four rows, 1,702). Measured on
VD-108's branch build, with the podium in the tiles the classification's
heading reached the first screen at 1440 x 900 on all 1,125 race pages
without a box and on none of the 44 with one.

It changes a rule the system states, so this is §8's *Changing or
reversing*; the maintainer ruled on 2026-11-18, on VD-108's review page
(#1330): move the box under the classification and close it to one line
until it is opened. The ruling is recorded on the item.

The rule: on a race page the box follows the classification, closed to its
heading, and a line above the table gives the box's count and links to it.
Both renderers write both, so the box opens without script on the static
page. What it does not change: what is recorded, the box's words, its frame,
or its place on driver, constructor and car pages, where it stays open
above what it concerns.

### D-68 · A race opens on its podium, and its first screen holds the classification's heading on every podium page — 2026-11-18 (`VD-108`, #1330)
§4 said that at 1440 × 900 a race page shows the classification's heading
and its first four rows on the first screen, and `smoke.mjs`'s *the result
leads* held the four, on one route. The visual critique of 2026-11-13
proposed the podium on every race page (P03), and the maintainer approved
it as a mockup that day.

Built to that mockup on 2026-11-16, the podium sat in the header under the
weather line and left no row of the classification on the first screen. The
maintainer ruled on 2026-11-17 to hold the heading rather than the rows.
Measured on all 1,169 completed race pages, the heading then fell below
900 px on 199 of them, 198 drawing the podium, where smoke had only ever
measured one route. Ruled on 2026-11-18: hold the heading on the first
screen on every podium page, not on the one smoke measured, and tighten the
header to do it. Two compact forms (a flat podium; the podium in the tiles)
were measured, at 53 and 44 pages over, and rejected as dry; the third, C,
a stepped podium in team colour that takes the tiles' row, was approved on
the review page the same day, measured over on none of the 1,125 pages
without a disagreement box. The other 44 were the box's, which `[D-67]`
moved under the classification. The rulings are recorded on the item.

The rule: where a race's podium can be drawn it takes the tiles' row, three
slabs in team colour stood second, first, third, and the strip's other
tiles follow on one line under it. At 1440 × 900, in the app and on the
static page, the classification's heading is wholly on the first screen on
every page that draws the podium, and `smoke.mjs` measures the pages with
the tallest openings rather than one route. What it costs is the four rows a
reader saw before scrolling, and the tiles' figures, which become a line of
text. What it does not change: the order of the page's blocks, the
classification at full width, the outline in the slot, the strip where no
podium can be drawn, or the rule holding the app and the static page to it
alike.

### D-69 · Home opens on the season: the leader's margin is its hero, and the last race's podium stands in every state — 2026-11-13 (`VD-109`, #1331)
Home opened on a strip of six database counts, two of them row counts
(*Qualifying rows*, *Standings rows*). §2 *Type* made the rounds run its one
hero figure (VD-84), the big number the visual direction names as a sign of
a generated page, and §3 *Season cycle* stood the last race's podium in the
three days after it alone, so for the rest of the cycle the last race was
one sentence. The visual critique of 2026-11-13 proposed the season instead
(P01), and the maintainer approved it as a mockup that day, with the rules
it changes named on the item.

The rule: from the first round run, home opens on the season plate of the
season being run, its hero figure the leader's margin over the runner-up,
its sentence saying after how many rounds and where each title on the record
was settled, and the last race and its podium beside it; the six counts are
one line under it. Where nobody leads yet, or the plate has no margin to
print, the rounds tile leads as before.
The last race's podium stands in every state of the cycle, each step saying
where its driver started. What it does not change: the cycle's states, the
reach chart in the results state alone, the outline in the slot, the plate
on the season page, or the app and the static page drawing one page.

---

## The queue

### D-14 · GitHub Issues is the queue — 2026-09-13 (`PM-37`)
Until then it was `docs/BACKLOG.md`. What landed and what was declined before
the move is `docs/LANDED.md`, unchanged, and a later critique still argues
against a *Declined* entry there before re-raising it. A backlog file
reappearing is a second queue; `tests/test_conventions.py` fails on one.

### D-15 · A review finding is not discovered work — 2026-09-14
A defect in the diff under review is fixed on the diff under review: filing
it converts a fix into a backlog item, and the item that found it is the
cheapest place it will ever be fixed. A fact the item turned up, a question
for a person, or a defect elsewhere in the codebase *is* an issue. On
2026-09-14 three items landed and filed seven issues between them; four were
discovered work and three were findings against their own diffs.

### D-36 · Filing is not ranking — 2026-09-21 (`AF-65`)
`file.py new` put a fresh item under *Next*. The loop takes *Now*, then
*Next*, then *Someday*, so every item a fork discovered mid-run outranked
every item a person had deliberately dragged to *Someday* — on the strength
of an argparse default. On 2026-09-21 the board was *Now* 2 (both parked, one
`decision` and one `blocked`), *Next* 64, *Someday* 105: the loop was falling
through an empty *Now* into a 64-item pile held in arrival order, which is
not a ranking, while the ranking a person had actually done sat underneath
it. The default is now *Someday*. An item arrives where nobody has judged it;
promoting it is a person's act, and `--status Next` is still there for a
caller that means it.

**Reversed for refresh alarms alone — 2026-10-15 (`AF-111`, #970).** AF-89
applied this rule to refresh.yml's alarm issues, which reach the board with
no status: `next.py` read one as *Now* but put it at the foot, below
everything a person had ranked there, so a failing refresh waited behind the
whole of *Now* before a fork took it. Declining an unattended fixer (AF-91),
the maintainer ruled on #970 that a failing refresh is fixed by the loop or
the maintainer, and that an open alarm goes to the top of *Now* so the next
fork takes it first: fresh data is the project's first priority, and since
`[D-56]` a failure that is one race's rows publishes the rest, so what the
alarm marks is the data still held back. An alarm with no status, or not on
the board, now heads *Now*. A status a person gives one is still obeyed and
keeps its board place. Every other item still arrives unranked.

**Amended — 2026-10-15 (`AF-112`, #1015).** The loop writes *Now* on an
alarm itself: `merge-step.py after` puts one back to *Now* when a fix
merges, and a skip or a hold puts its status back. The board cannot tell
that *Now* from a person's, so an alarm the loop had touched kept its board
place, which for an auto-added issue is the foot of *Now*, and a second
failure waited behind the whole of it. The maintainer chose to have any open
alarm at *Now* head *Now*, whoever set it, over having the loop clear the
status instead: dragging an alarm down inside *Now* no longer holds, and a
person who wants one lower gives it *Next* or *Someday*, which are obeyed.

**Extended to security alerts by severity — 2026-10-19 (`AF-121`, #1064).**
On 2026-10-18 sixteen code-scanning alerts had sat open and untriaged, two
of them real (#1063), because an alert is seen only by whoever opens the
Security tab. The maintainer ruled on #1064 that alerts are checked
regularly and the important ones become issues, the way the refresh alarm
works: `security.yml` files one issue per group of open alerts, and the loop
triages it. Its token cannot write the board either, so a label carries the
placement: with no status, `security: high` (a secret, a critical or high
alert) heads *Now* under the alarms, `security: medium` goes to the foot of
*Next* and `security: low` to the foot of *Someday*. Unlike an alarm's, a
status anyone gives one is obeyed, *Now* included: the job never writes
*Now* back. Nothing in it dismisses an alert; that stays the maintainer's.
Because the repository is public, only its own issues count: an alert is
held back only by an issue the job opened or the owner, a member or a
collaborator wrote, the job adds to and labels only its own, and `next.py`
places by a severity label only an issue the job opened. A code-scanning
alert is filed in public with its rule and file, since the code it points
at is public already — except one about a workflow, which, like a secret,
is given by its address alone, so an injection is not announced before it
is fixed.

**Two kinds read with the refresh App's token — 2026-10-23 (`AF-124`,
#1076).** The first scheduled run showed `GITHUB_TOKEN` refused, HTTP 403,
for the Dependabot and the secret-scanning alerts alike; only code scanning
was read. The maintainer chose to add *Dependabot alerts: read* and *Secret
scanning alerts: read* to the refresh GitHub App and mint a token each run
narrowed to those two reads. **Declined:** a fine-grained personal access
token, a long-lived secret; and leaving secret scanning out of the watch,
which would have left Dependabot unread as well. The workflow's own token
still reads code scanning and does every write. A mint that fails leaves
the two kinds named unreadable and the step failed, as before.

---

## The loop

### D-16 · One fork per item — 2026-09-13
Measured from the session transcripts: the session driving the loop was
75–85 % of the loop's tokens, not the reviewers. It ran 190–440 turns per
session at a median context of 230,000–356,000 tokens a turn, peaking at
612,000, because every slice of the backlog, every build log and every
reviewer report it had ever read stayed in context for the rest of the run.
The reviewers ran at 46,000–67,000. A fork per item is what makes the driving
context stop growing.

**That figure is from before the fork, and the fork turned it round**
(`PM-40`, #349). It is why the fork exists, not where the tokens go now.
Measured twice since, as shares of what the driver, the forks and the agents
they started read and wrote:

| context | one item, 2026-09-16 (#347) | 59 sessions, 1–24 December 2026 |
|---|---|---|
| driver | 6 % raw, 9 % weighted | 3 % raw, 5 % weighted |
| fork | 83 % raw, 77 % weighted | 83 % raw, 77 % weighted |
| reviewers | 12 % raw, 14 % weighted | 14 % raw, 18 % weighted |

*Raw* is every token, cache reads included; *weighted* prices each kind
against the model's input, so a cache read counts a tenth. The September run
was counted by hand and its transcripts are gone, so #349 is its record,
which says roughly half of that driver's share was an unrelated request in
the same session. It weighted every cache write at 1.25, where December's
one-hour writes are weighted at 2, their price; only the drivers made any, and
at 1.25 their share would be 4 %. *Weighted* does not allow for one model
costing less than another: every driver and fork in December ran on Opus, and
about 3.9 M of the reviewers' 16.9 M was Sonnet, so by price the reviewers'
share is somewhat lower than shown. December is
`.claude/skills/backlog-loop/loop_tokens.py --since 2026-12-01 --until
2026-12-24`: 67 forks, 49 of which returned `MERGED`, 416 M raw and 96 M
weighted in all, with connectors, models and item sizes as they came. All 59
were unattended and ran one to three forks each, so no driver there carried
many items, and the largest context one reached was 42,000. Run the command before quoting a
share: Claude Code deletes old transcripts, so a figure not written down here
cannot be recovered.

### D-17 · The fork writes a progress line at every stage — 2026-09-13
The fork's context is invisible from the driver, on purpose. From there the
whole run is one tool call sitting for many minutes showing no token use, and
the maintainer interrupted it three times believing it had stalled, killing
the fork each time. One line per stage in `.claude/loop/progress.log` is the
replacement for the visibility the fork took away.

### D-50 · The stall watchdog watches the model, not the tools — 2026-10-03 (`AF-84`, #760)
Four forks were stopped with `Agent stalled: no progress for 600s (stream
watchdog did not recover)`: on 2026-09-30 (DA-13), twice on 2026-10-01
(AF-78, CR-62) and on 2026-10-02 (CR-55, after its first review). Three were
near a slow `make all`, and AF-84 proposed that a fork run builds in the
background and check on them with short foreground calls, measuring first
that a short call resets the watchdog.

The measurement said the watchdog is not about tool calls at all. Across the
142 fork transcripts then on disk (4,491 tool calls), 81 foreground calls ran
past 600 s, the longest 1,270 s, and none of them was followed by a kill. In
all four kills the last thing in the transcript is a tool result that had
already come back — a 1.5 s `gh issue view`, a 0.6 s `tail`, a 0.6 s
background launch, and a 6-minute wait loop that had finished — followed by
10 to 17 minutes of nothing until the kill. What stalled was the model
request after the tool, not the tool. A slow model phase is not itself fatal:
one fork went 1,134 s between a tool result and its next message, longer
than any of the four silences before a kill, and carried on, so the watchdog
fires on a stream that delivers nothing, not one that is slow. Why the stream
delivered nothing is not established. On 2026-10-02 the Mac running the loop
had 10.3 of 11.2 GB of swap in use, and another fork that day logged `Your
computer went to sleep mid-response`; 26 long tool calls overran their own
600 s timeout by more than a minute, which a suspended machine would also
explain. Memory pressure, sleep or the network, it is outside the fork, and
the two rules below hold for each.

So short foreground checks would not have saved any of the four, and the
item skill says the opposite: wait on a slow build in the foreground, as on
CI. What the loop can do is not lose the item. The driver treats a stall as
the environment and invokes the fork once more with the same arguments; the
new fork's `start-check.sh` shows the stalled one's worktree, and the
inheritance rule finishes it. A second stall in a row stops the loop.

### D-52 · A fork holds an item on a person's decision rather than stopping the loop — 2026-10-05 (`AF-85`, #780)
On 2026-10-03 the permission classifier refused PD-52's (#740) edits to the
licence record as weakening security. The fork returned `STOP`, so the whole
loop ended although nothing was half-done, and it put #740 back at *Next*
without the `decision` label, so `next.py` would have handed the same item
to every restart until a person labelled it by hand. Two rules in the item
skill pulled against each other: a person's decision goes on the item "and
the work continues around it", and the fork stops "when a decision is a
person's".

The ruling is one sentence: stop on a decision only when it cannot be held.
A hold is the refused change not happening, the question on the issue with
`file.py decision`, the items that build on it made to wait, the repository
left clean with nothing lost, and a `DECIDE <ID>: <question>` line back. The
driver carries on with `next`. Nothing routes around the classifier: the
edit it refused is not made by another path, and the question waits for a
person, which is where a refusal of that kind belongs anyway. `STOP` stays
for danger a hold cannot leave behind — something already merged or
published, a state that cannot be left clean, a question whose record could
not be written.

A hold is not a skip. Two skips of unrelated items in a row are the
environment; two holds are two questions. But a classifier, or a rule,
that refuses every item would label the queue `decision` one fork at a time,
which is a broken environment wearing the clothes of a decision, so three
holds with no merge between them stop the loop. The count lives in the
manager's session, as the skip count does, so a restart after a usage limit
starts it again from nought: the guard bounds a session, not a run.

The dependants are GitHub's own *blocked by* relationship rather than a
label. PD-53 to PD-55 build on PD-52, and the next fork could have taken
PD-53 and met the same question. A `decision` label on each would have to
come off by hand once PD-52 was ruled on and had landed, and a person ruling
on one item would not know three others carried its label. A dependency
lifts on its own when the item it waits on closes. `next.py` reads it as
`issueDependenciesSummary { blockedBy }` in the board query it already
makes — a scalar beside the number rather than a `blockedBy` connection
under each of the board's items, which is the expensive kind of read
`[D-27]` — and `file.py blocked-by` writes it with `addBlockedBy`.

### D-18 · Run the loop with connectors off
Every connected MCP server's tool schemas sit in the fixed prefix of every
turn. The loop uses none of them.

**Who pays** is the **fork**. It inherits the whole session tool set, and
it is the longest-running context in the loop: 83 % of the raw tokens and
77 % of the weighted, against 14 % and 18 % for the reviewers together, over
the December 2026 sessions `[D-16]` tabulates (`PM-40`). So the fork is where
a saving is worth looking for first. That it inherits the tools was first put down to
`backlog-item/SKILL.md` naming no `allowed-tools`; `[D-32]` measured the
key inert for a forked skill, so no frontmatter narrows it. The reviewers do not: all 13 agents in
`.claude/agents/` carry `tools: Read, Grep, Glob, Bash`, which is an
allowlist, so a connected MCP server costs a reviewer nothing. The wording
here once said the schemas ride on "the fork and on every reviewer it
launches", and the reviewer half of that was wrong.

**What it costs is now measured, not estimated.** Counted on 2026-09-16 in a
desktop-app session with the connectors on — this machine, four servers, the
four Google and Slack connectors already disabled — the fixed prefix was
system tools 33,402 tokens, MCP tools 20,868, skills 9,941, the system prompt
4,360 and memory files 3,872.

Those five lines total 72,443, which is 1,557 short of the 74,000 this entry
used to quote — **for MCP alone**. That is what the old figure got
wrong: not the size of the fixed prefix but what was in it. MCP is a little
over a quarter of it, and the **built-in tool schemas cost more than every
connector combined**. Turning the connectors off is still worth doing — about
21,000 tokens off every turn of the longest context in the loop — but it is
one lever among several rather than the lever, and the other 52,000 does not
move when a server is switched off. How much of the 9,941 of skills is this
repository's own two is not known: the count was taken whole and never broken
down by owner, and this machine carries a great many skills from plugins.

The inflated figure was not free. It made the connectors look like the whole
of the fixed cost and sent a round of work at them: `AF-32` (#341), declaring
the fork's tools in its own frontmatter, which was then declined because the
keys are inert `[D-32]`. Re-measure before quoting any of these. They move
with what the machine has connected and with the build, and the 74,000 came
from sessions measured on 2026-09-13 that nobody re-counted for three days.

### D-19 · The pace — 2026-09-13 (`PM-36`)
`fast`, `balanced`, `thorough`. It may relax the first-pass reviewer for a
small front-end change and how many routes the brief names. It may never
relax the review itself, `make all`, the precheck, green CI, the licence
triggers or the stop conditions.

*Clarified on 2026-09-24 by `[D-41]`: the Opus rule for a data, build, verify,
schema, exporter, prerender or workflow change governs the first pass; a
confirmation follows the pace table.*

### D-41 · Opus reviews a data change first; its confirmation follows the pace — 2026-09-24 (`CR-45`, #590)
*Never slides* said "Opus for any change under `data/`, `build.py`,
`verify.py`" and the rest, while the pace table, the FAIL bullet and
`review-prompt.md`'s follow-up brief all confirmed a fix with a fresh Sonnet
at `fast` and `balanced`. A fork confirming a fix to a data change had two
instructions and no rule for choosing; the 2026-09-23 audit of the
context-loaded instruction files found it.

The maintainer ruled for the cheaper reading. The first pass is where a data
change is judged whole — the cross-checks it could slip, the figure it could
copy rather than compute — and that pass stays Opus at every pace. A
confirmation reads a commit range against findings already written down, and
a fresh Sonnet context satisfies the independent-review rule for that job, as
it does on the front end. `thorough` still confirms with Opus. The rule is
stated once: *Never slides* names the first pass and points at the pace
table's *Confirming* row, and the FAIL bullet, the *Model* paragraph and
`review-prompt.md`'s follow-up brief name that row instead of restating it.

### D-20 · Grouping is not a pace setting — 2026-09-14
Replaces an S-only rule and a per-pace count of four, two and none. What
rides with the head is what is linked to it, at any size and at every pace.
An item held back because it was sized M comes back to the same file as its
own pull request with the whole fixed cost paid again, which is the outcome
grouping exists to prevent and the reason the queue was not reducing. The
bound is the diff, not a number.

Amended 2026-10-14 by D-54, which adds a tidy lane beside it for `XS` items;
D-20 stands for everything else.

### D-54 · A tidy lane for XS items, and local web tests by page — 2026-10-14 (`AF-107`, #990)
From the 2026-10-14 efficiency review. Of 66 `S` items merged since
2026-09-26 the median changed 186 lines over 6 files, and only 8 changed 40
or fewer. Those few — a wording fix, a comment, one data row, one declared
exception such as `AF-88` — each paid the whole fixed cost alone, because
D-20 lets an item ride only with a head it shares code with: a worktree,
`make all`, the web build and tests, a pull request, a reviewer's orientation
at 40,000–130,000 tokens a pass `[D-24]`, and a CI run.

The maintainer reviewed D-20 and chose, of keeping it, adding a lane beside
it, or loosening its same-file test, the lane. An item of about thirty
changed lines or fewer is labelled `size: XS`. When the head is one, up to
four more `XS` items from its status or the one below ride with it in one
pull request, five at most, whether or not they are linked, and take one
review pass. Every gate is unchanged: the Opus first pass for each area the
batch touches, the four checks, the precheck, the licence and security
triggers. The diff has to read as a list of separate small changes, one
section per item in the PR body. An item that grows past the limit leaves
the batch, status back. D-20 is not loosened: everything that is not `XS`
groups only by what it shares with the head, and an `XS` head that carries a
linked companion larger than `XS` is a group under D-20, not a batch, since a
batch holds `XS` items only.

Decided at the same time: before a push, the local web tests are the smoke
sections of the pages a change reaches (`npm run test:page`), with the unit
and convention tests, and the whole suite runs locally only when the change
touches `web/scripts/prerender.js`, a shared component or library, or the
styles — the places one edit reaches every page. CI's `web` job runs the
whole suite on every push and stays one of the four checks that never
slide, so nothing reaches `main` less tested; what moves is where a fork
spends its own minutes.

### D-55 · The loop reads the plan's usage before each item — 2026-10-14 (`AF-108`, #991)
Until this the loop met a usage limit only by hitting it. `supervise.py`
read the message a dead session left, slept until the reset and started
again `[D-42]`, but a fork the limit killed mid-item left a half-done
worktree or pull request for the next fork to rediscover, and the
orientation it had paid for was gone. Nothing looked ahead: the loop could
start an M item with 5 % of the 5-hour window left, and spend a week's
allowance in two days. The maintainer asked for the loop to pace itself so
that limits are not hit mid-item while as much of each window as possible is
still used.

`claude -p /usage --output-format json` is a local command at
`total_cost_usd` 0 (probed 2026-10-14, Claude Code 2.1.299, a subscription
login), and its `result` names both windows: `Current session: 25% used ·
resets Oct 14, 10:59pm (Europe/London)` and the same for `Current week (all
models)`. The structured forms - the status line's `rate_limits`, the Agent
SDK's usage report - do not reach a headless `claude -p`, so the text is
read, and only whole: a label, a percentage from 0 to 100 and a reset the
limit reader already accepts, or nothing. A report that cannot be read is
`UNKNOWN`, and the loop carries on as before, reacting to a limit; a
reworded report must never become a figure.

`loop_usage.py` decides, and the driver runs it before every fork, which is
the only place between items — under `until-paused` one manager session
drives many forks, so a check in `supervise.py` alone would run once per
session. `supervise.py` runs it too, before each session, so as not to start
one only for it to pause.

- **The 5-hour window:** 70 points or more left, any item (20 until
  `AF-148`, below); 7 or more, an XS or S item only, through
  `next.py --max-size S`; less, wait for the reset.
  The middle rung is what uses the end of a window rather than sleeping
  through it. It overrides `[D-20]`'s "whatever is linked rides" for that one
  fork, because a linked M companion is the cost the cap exists to avoid. A
  fork that finds nothing small enough returns `PAUSE:`, with nothing
  claimed.
- **The weekly window** is spread evenly to its reset: the elapsed fraction
  of the week's allowance plus 10 points of slack, and ahead of that the
  loop waits until the pace catches up. While a race falls between two days
  ago and the weekly reset, 10 points are held back for the refresh work a
  race weekend brings, read from the `sessions` table of the f1.db main
  holds, fetched from `origin/main` — not the checkout's own, which nothing
  pulls and which held the reserve on a landed refresh (AF-188); a main
  f1.db that cannot be fetched or read keeps the reserve. The two-day tail
  is for late results, so it ends early once the race's results are in f1.db — a `race_entries` row holding a
  finish position — and the reserve is then held for the next race only if
  that one falls before the reset; the usage line names the race it is held
  for (AF-155).
- **The thresholds are starting values**, taken from the sizes in the item
  (an S fork about 73,000 tokens, an M about 188,000, reviewer passes
  40,000–130,000 `[D-24]`) and not from a measured percentage per token.
  Every decision is written to `progress.log` under `usage` with the figures
  it used, so that a week of them calibrates the four `LOOP_USAGE_*`
  settings. Change a default from that log, not from a feeling.
- **A pause is a new contract line for the manager**, `PAUSE: until <time>`,
  which `supervise.py` sleeps through without counting it among the limits
  its restart cap counts: no session died and no work was lost.
- **Only the all-models week is read.** A per-model weekly line, when
  `/usage` prints one, is not: a per-model limit binding on the loop's model
  is still met as a `LIMIT`, as before this check. Read it once its wording
  has been seen.
- **Nothing here is a control.** A figure can stop the loop starting work; it
  cannot change a check, a review, the permission mode or what is merged.
- **The reserve goes on a refresh alarm, and on nothing else** (2026-10-26,
  `AF-130`). On 2026-10-24 the week reached 91 % the day before the United
  States Grand Prix, and the loop - the only automatic worker, and the thing
  the reserve was held back from - slept until the weekly reset, so an alarm
  opened on race night would have waited about 18 hours for a person. Now,
  while the reserve is held, the week says wait and less than 100 % of it is
  used, the check asks `next.py --alarm` for the one item it may go on: an
  alarm fork's open pull request, an alarm a fork was stopped on before
  opening one (its `claude/<id>-` branch exists), or an alarm at the head
  of the queue with no refresh run under way (a fix merged and its proving
  run in flight is waited for, not worked twice). One found is
  `ALARM <ID>`, and the driver gives the fork that id with `--alarm`, under
  which it takes no companion or tidy batch and leaves any other open pull
  request for later - one PR open at a time is broken for the alarm, since
  landing an ordinary item on the reserve is what it is held against. None
  found is a wait cut to 60 minutes (`LOOP_USAGE_ALARM_LOOK`, 15 at the
  least), so the next look finds an alarm opened in the meantime. No alarm
  starts with less than `SMALL_LEFT` points of the 5-hour window left, or
  with that window unread; one may start on the `SMALL` rung whatever its
  size, as the item set the floor at `SMALL_LEFT` and no higher. A run
  given some other item by id does not spend the reserve.
- **An M item starts only with 70 points left** (2026-10-27, `AF-148`,
  #1181). `ANY_LEFT` (20) is replaced by `M_LEFT` (70,
  `LOOP_USAGE_M_LEFT`); between it and `SMALL_LEFT` the answer is `SMALL`,
  so a fork under 70 takes an XS or S item or returns `PAUSE:`. On
  2026-10-14 the maintainer chose to keep the thresholds and watch; three M
  forks since have run out of session. AF-90 (M, refresh and data),
  2026-10-14, on the issue's account: 196 turns, a 256k-token peak context
  and 31.8M cache reads against 6-10M for a typical S fork, from 55 % used
  to the limit, so more than 45 points (the log shows it merged at 20:48,
  after the limit). PM-75 (M, data), 2026-10-26: the check said GO at
  37 points left after AF-130 merged, and the session hit its limit at
  15:50 mid-item; another fork finished it after the 19:00 reset (#1155).
  AF-132 (M, front end), 2026-10-27: started at 15:40 with 58 points left,
  above the 45 first proposed, and hit the limit at 16:02 after `make all`
  and the web tests, before a PR. M items that did finish cost, between
  the `usage` lines taken before the item began and after it merged, in one
  window: AF-108 10 (at least: its before-line came three minutes after it
  was chosen), PM-45 19, AF-122 23, AF-125 26, CD-46 31,
  and CD-39+CD-61, two M items in one PR, 67. Those figures take in the
  reviewers and any interactive use of the same window, which AF-132's
  afternoon had. 70 is above every recorded overrun (more than 58) and
  every recorded cost, the pair's 67 included; it is an estimate from nine
  figures, and the `usage` lines are what to revise it from. AF-76 is left out: it ran in
  two windows, 38 points in the first and 6 in the second. A threshold
  set too high costs an M item waiting for the next window while S items
  go on; set too low it costs a fork killed mid-item. The gate is on the band and not
  on the item, since the check runs before the fork has chosen one; a fork
  finishing an inherited open pull request is still not capped by size. No
  `L_LEFT` is set: the only L items in `progress.log`, AF-47 and AF-42, ran
  before its first `usage` line, so there are no L figures to take one from.
- **An unreadable session window stays GO, and the line says why.** The
  maintainer's comment of 2026-10-27 asked whether it should be SMALL. In
  `progress.log` 24 readings have a week and no session. The nine since
  2026-10-24 were all taken one minute after a 5-hour boundary (the latest
  20:01 on 2026-10-27, the previous window's reset at 19:59), and `[D-58]`
  already records a window's first reading as often not readable. So a
  window that has just rolled over shows no session line, and all of it is
  left, which is when an M item should start. A reworded report that names no window at
  all is `UNKNOWN`, as before, and not this case. Landing an inherited item
  is unaffected either way.
- **A manual run is told apart in the log.** `loop_usage.py --loop` is what
  the driver passes and files under `usage`; a run without it files under
  `usage (manual)`, since a check run by hand wrote lines the loop's own
  could not be told from, which on 2026-10-26 at 15:47 read as the loop
  contradicting itself. The decision is the same either way.
- **An idle, rolled-over window is read as fresh, so an alarm can start on it
  (2026-11-09, `AF-158`, #1272).** The first rule above left the window
  unread, and `[D-55]`'s alarm look needs SMALL_LEFT points known to be left.
  Idle, nothing opens a window to read, so on 2026-11-05 eleven hourly looks
  from 03:20 to 13:30 UTC each found it unread with the week at 92 %, and a
  refresh alarm would have waited for the weekly reset, the case the race
  reserve is for. The `claude` binary builds the report from the limits it is
  given and skips a window with no utilisation, so the report has no wording
  for "no session": the line is simply absent. `fresh_session()` therefore
  recognises the case by what surrounds the absence, in Claude Code's own
  report only: the weekly line is read and no other line beginning `Current`
  or reporting a percentage `used` is anything but a weekly one. That reads
  as 0 % used and the line says "session: none yet (fresh window)". A
  `LOOP_USAGE_CMD` adapter is never read so, since for one a window left
  out is a figure it does not have. A session line present and unreadable,
  a window of another name or case, or any other percentage used (a spend
  limit's too, which keeps such an account unread) stays unread. The `--start` and `--end` readings
  still write such a window as unreadable and never zero, since a cost is a
  difference of two readings and a guessed zero would be a wrong one.
- **Pacing is by size, and the big items get the first claim (2026-11-10,
  `AF-162`, #1291).** The maintainer, on 2026-11-09: "make sure that the
  weekly pacing considers the medium and large items, to ensure they get
  picked up alongside any smalls and extra-smalls filling the gaps." The
  evidence that day was two failures. At 11:18 the week stood at 99 % with
  the pace allowing 100; the check said `SMALL`, LV-17 and AF-161 (XS)
  started at 11:19, and the weekly limit killed the manager at 11:27 —
  headroom above nothing had been read as room for an item. That evening,
  with three M items ranked in *Now* (WK-15, WK-17, WK-18), the `SMALL`
  forks took CR-19, AF-05 and AF-06 from *Someday*, and nothing in the log
  said where the gap had been filled from. Four rules follow.
  1. **A size starts only when the week covers it.** The headroom is what
     is left under the even pace and under the allowance, whichever is
     less, and the reserve comes off it as before. The fork's `--start` and
     `--end` lines now read the week as well as the session, and the end
     line writes the item's cost in points of the week; a size costs the
     median of its landed Opus items read within one week, once there are
     five, and a floor until then: XS 2, S 3, M 5, L 10
     (`LOOP_USAGE_<size>_WEEK`). The first three are the medians, rounded
     up, of what the week moved between the `usage` lines either side of
     each item that landed on Opus from 2026-10-29 to 2026-11-10 (3 XS, 12
     S, 12 M; interactive use of the same week included); no L ran in that
     time, and L is set at twice M. The largest size covered is the cap:
     L, `GO`; M, `GO --max-size M`; XS or S, `SMALL` with that cap; none,
     `WAIT` until the pace covers an XS. A `SMALL`, and a `GO` capped at M,
     name when the next size up may start, which is what a fork's `PAUSE:`
     waits until.
  2. **The first claim on a full window.** A `GO` with the week read carries
     `--large-first`, which the driver passes to `next.py --implementer`
     and the fork to `next.py`: the head is the highest-ranked M or L in
     *Now*, then *Next*, ahead of any XS or S above it. The walk stops at an
     alarm, a security alert or an LV item, which keep their place, and with
     no M or L in either status the queue's own order stands. An XS or S
     can run in the end of any window; an M starts only with `M_LEFT`
     points of one left. The session is read as before, so an unread one — a window that has just
     rolled over, all of it left — carries the flag too.
  3. **Gaps are filled from the top.** Under a cap the queue's order already
     takes *Now* and *Next* before *Someday*; `next.py` now says
     `From Someday:` when the head a cap leaves comes from there, and the
     fork's *item chosen* line names it.
  4. **An L needs a fresh window.** It needs its landed items' median share
     of the 5-hour window, once five are read, and never less than
     `M_LEFT`; until then `M_LEFT`, as an M. `CONTRIBUTING.md` already says
     an L that cannot be split into pieces is a decision, not a task.
  `loop_usage.py --costs` prints the weekly costs beside the session's, the
  figure the check takes for each size and where it came from, and how many
  items of each size landed in each weekly window, so whether the big items
  are getting done is read from the log. None of this changes a check, a
  review or a permission; a pause is always allowed, and the reserve and
  alarm rules (`AF-130`, `AF-155`, `AF-158`) are as they were, with two
  consequences of the first rule: the reserve is looked at whenever the
  week covers no item, which includes headroom above nothing but under an
  XS's cost as well as being at or past the pace, and the time an `ALARM`
  names for ordinary work is when the pace covers an XS, not merely the
  pace.
  The first full week under them, to 2026-11-23 (`AF-163`, #1294),
  landed 7 XS, 14 S, 17 M, one unsized and no L. The medians of what the
  ones read cost the week were XS 2, S 3.5 and M 7, and XS, S and M had
  five readings each by then, so the check takes their medians in place
  of the floors: XS 1, S 3 and M 6 when read on 2026-11-30. The floors
  stand: none was far off, and no L has run to set L's from.

### D-58 · An item is split at its pull request when the review leaves a fix — 2026-10-19 (`AF-122`, #1065), reverted 2026-10-26 (`AF-128`, #1122)
The maintainer's usage report of 2026-10-18 put 43 % of usage at more than
150,000 tokens of context, and the item forks were most of it. `[D-16]` stopped
the driving context growing across items; inside an item the same thing
happened on a smaller scale. A fork builds context while it implements - the
issue, the code it reads, build output, the diff - and then spends its review,
fix, confirmation and CI turns carrying all of it.

**Before**, from the fork transcripts, counting each API response once (a
transcript writes one response as several lines, each repeating its usage):
every fork that opened a pull request from VD-86 on 2026-10-16 to CR-94 on
2026-10-19, sixteen of them. Peak context 86,000-246,000 tokens, median
about 118,000. Their 1,002 turns read about 108 M tokens of context; the 293
turns after `gh pr create` read about 38.5 M - 29 % of the turns and 36 % of
the context, about 131,000 a turn. Earlier forks that week went further:
AF-90 peaked at 256,000, AF-91 at 242,000, PD-54 at 221,000.

What a fresh fork costs from an open PR has been seen a few times. The two
that inherited a PR after a limit this month, #1007 (`AF-106`) and #1042
(`AX-26`), found the reviews passed and the fix pushed, read the PR and
merged it: peaks of 57,000 and 55,000, in 9 and 8 turns. Two on 2026-09-17,
for `AF-40` and `AF-42`, inherited a PR with fix and CI work still to do:
peaks of 96,000 and 71,000, in 43 and 27 turns, 3.3 M and 1.5 M. Two are
too few to call a landing fork's cost; the after figures are what measure
it. All of these are
context figures, not session points, which the transcripts do not hold.

**The split.** The fork that implements opens the PR, runs the first review
and records its verdict, and returns `OPENED #<N> <ID>`; the driver starts a
fresh fork with `--land <N>`, which reads the PR, its comments and the diff
and does the rest. Everything else about an item is unchanged: the reviewer
is chosen and briefed by the fork that knows the change, every gate and
verdict rule applies to the landing fork as written, and the split moves a
context boundary, not a control.

- **What the landing fork needs and the PR did not hold:** the non-blocking
  findings, which a PASS also has fixed, the pass id and model, the routes the
  brief named, and anything the implementer knows that a fixer would need.
  The first pass's verdict comment `[D-23]` now carries them, which is better
  record-keeping in any case.
- **When not to split.** The item asked whether an XS batch or a one-round PASS
  still saves enough. What decides is not the size but whether anything is
  left to change: a PASS with no finding to fix leaves a few turns of CI wait
  and merge - about six at, say, 150,000 tokens, some 0.9 M of cache reads -
  against a fresh fork's start of writing perhaps 50,000 tokens of new cache
  and some ten turns of reading at that size. That is an estimate, and close
  to even, so the fork that implemented lands a clean PASS itself and hands
  over everything else. A fix round is where the split pays: an edit, a
  rebuild, a push, a confirmation and a CI wait, each turn at the
  implementer's context.
- **A first pass that settled nothing** after its one respawn is not handed
  over: it is *Not a PASS*, and the fork that wrote the brief deals with it.
- **The manager never ends on `OPENED`**, and `supervise.py` reads one as no
  contract line: a manager that stopped there left an item half-done. A limit
  or a pause between the two forks leaves the PR open and claimed, and the
  inheritance rule lands it.

**After**, measured on 2026-10-24 (`AF-123`, #1071) and counted the same
way: each API response once, its context the input, cache-read and
cache-write tokens together. The counting reproduces the figures above -
1,002 turns, 108 M, a median peak of 118,984 - except that taking the turn
that runs `gh pr create` as the first after it gives 294 turns and 38.4 M
where the text says 293 and 38.5 M. The first ten items to land under the
split were AF-110, CR-91, AF-121, VD-87, VD-73, PM-13, DA-30, SD-31, PM-61
and PM-79 (#1073 to #1102). Nine handed over at the PR; PM-79's first pass
was a clean PASS and its implementer landed it, as the rule says. AF-76
(#1099) handed over too, and its PR was closed unmerged when `check (3.9)`
could not start on the new runner (#1101), so it is not among the ten.

- **Peaks.** The implementing forks ran 55,000-273,000, median about
  132,000; the landing forks 42,000-133,000, median about 74,000. Before, a
  fork's context grew a median 16,500 tokens after the PR, so the split takes
  little off a peak: most of it is reached before the PR, and VD-73 (273,000)
  and VD-87 (259,000) set new highs while implementing.
- **After the PR.** The ten items read 99.7 M over 911 turns, 34.3 M of it in
  the 375 turns from `gh pr create` on: 41 % of the turns and 34 % of the
  context, about 92,000 a turn against 131,000. The nine landing forks read
  about 75,000 a turn. Turns over 150,000 tokens carried 41 % of the
  context read after the PR before, and 25 % after, all of it in
  implementing forks' review turns; no landing fork reached 150,000.
- **More turns.** A landing fork took 12-53 turns. After the PR, an item whose
  first pass FAILed took 40-61 turns against 20-30 before, and one whose PASS
  left a fix 20-45 against 14-24. Some of that is the landing fork's start:
  5-29 turns before its first edit or commit, the reading of the code it
  fixes included.
- **Per item.** The nine items with something to fix read 3.7 M each after
  the PR, against 2.9 M for the eleven such before, 27 % more. They were
  larger items: 7.2 M each before the PR against 5.2 M. Priced as the API
  prices tokens - cache read 0.1, five-minute cache write 1.25 and output 5
  against input 1 - their after-PR phase cost about the same, 0.71 M
  input-equivalent against 0.68 M, while their pre-PR phase cost 42 % more.
- **Session points.** The `usage` lines bracket a whole item, its reviewers
  and anything else on the account included, and a window's first reading is
  often "not readable". Bracketed exactly: AF-110 12 points, CR-91 14, PM-79
  12, DA-30 105 (43 implementing, 62 landing, which ran two Opus and two
  Sonnet passes). Bounded: PM-13 30 + at most 10, SD-31 at most 20 + 11,
  PM-61 at most 7 + 3, VD-87 at most 39 + at most 13, VD-73 at most 98 + at
  most 7; AF-121's implementing fork is not bracketed, its landing fork 17.
  The same lines bracket thirteen of the sixteen before, 7-31 points, median
  13. Points follow an item's size and its review passes, and these readings
  cannot separate the split from either.
- **Quality.** No finding was lost across a handover: each finding on the
  nine verdict comments was fixed, left with its reason or carried to an
  issue, as the comment said. No landing fork needed anything the PR did not
  hold; three read an issue a comment named (#1088, #622's ruling, #1095),
  which *Landing* allows. One landing fork drew a second FAIL, which none of
  the sixteen before did: DA-30's rewrite of `origins()` applied a class that
  describes the facts artefact's rows to f1.db, and its LICENSE-DATA wording
  still did not match the schema's list, a first-pass finding fixed
  incompletely. First passes FAILed on five of the ten against five of the
  sixteen, but a first pass runs before the handover.

**Conclusion: the split stays, for the maintainer to confirm (#1122).**
Measured against the size of the items, the work after the PR is not dearer:
34 % of the context against 36 %, and, priced, about the same cost on items
whose pre-PR phase cost 42 % more. That test is this measurement's own, not
the issue's. The issue asked whether cost or quality got worse, and in
absolute terms both rose: an item with a fix read 27 % more context after its
PR, though it cost only about 4 % more priced, and FAIL rounds rose by one,
DA-30's second, while first passes FAILed on five of the ten against five of
the sixteen. Nothing here controls for the mix of items either: the larger pre-PR
phase may be VD-73 and VD-87, two large front-end items, rather than anything
the split did. Nor is the split the saving the per-turn figure suggests: a
landing fork reads about 75,000 a turn but takes about twice the turns. What
it did buy is what the usage report asked for: no landing fork ran past
150,000 tokens of context, and the share of the context read after the PR in
turns above that fell from 41 % to 25 %. No finding was lost across a
handover. Ten items are few; a second landing fork whose rewrite FAILs again
would be the figure to reopen this on.

**Reverted (`AF-128`, #1122), ruled by the maintainer 2026-10-24.** #1071 set
the test in advance: if quality or cost got worse, revert. On its own terms
both did: context after the PR rose 27 % on an item with a fix, priced cost
about 4 %, and FAIL rounds by one, DA-30's second. Keeping the split on the
share-of-item test above was rejected because that test was chosen after the
result. An item is again one fork from start to merge: the implementing fork
fixes, confirms and lands its own PR, `OPENED` and `--land` are gone, and the
driver and the manager start no second fork. What the split bought is on the
record here and lost with it: no landing fork ran past 150,000 tokens of
context, and the share of the after-PR context read in turns above 150,000
fell from 41 % to 25 %. Two things it added stay, because neither depends on
it. A first pass's verdict comment still carries every finding with
file:line, the pass id and the routes the brief named, which is what a fork
inheriting a PR after a limit fixes from. And `land.md`, the landing
procedure, is now read for that inherited PR alone. The revert falls inside
the window AF-129 (#1123) measures D-59 over, which D-59 asks it to say
rather than mix the two.

### D-59 · The item skill's rarely taken branches are read on demand — 2026-10-24 (`AF-125`, #1081)
Every fork carries `.claude/skills/backlog-item/SKILL.md` and `CLAUDE.md` on
every turn, and much of the skill covered paths a given fork does not take.
Six of those paths now sit beside the skill, word for word, and the skill
says at each point where one starts which file to read:

| File | Read when |
|---|---|
| `grouping.md` | `next.py --group` proposes a companion or a tidy batch |
| `land.md` | the fork inherits an open PR (and, until D-58's revert, was given `--land`) |
| `no-verdict.md` | `verdict.sh read` exits 1, or a reviewer stops on a limit or an unavailable account |
| `alarm.md` | the item is a `refresh-failing` or `results-late` alarm, or a security alert |
| `trouble.md` | a `gh` call names a limit, `next.py` exits 3, `ci-wait.sh` exits 2 or 3, or `merge-step.py before` exits 3 |
| `hold-or-stop.md` | before a stop, a skip or a hold, or when a decision, a blocker or the permission classifier refusing an edit is in the way |

No rule changed. Besides the read lines and each file's opening paragraph,
the only words that changed are cross-references and joins: "below" where a
passage moved out, *Not a PASS*, *Stop conditions* and *Main moved under the
branch* now naming their file, "rule 4" now naming *Before an item*, and a
"Then:" that led into bullets which stayed behind. The paragraphs a fork on
the common path needs stay in the skill: where an issue's status goes, the
three exceptions to putting it back, and putting every status back before a
stop. `CLAUDE.md` still carries "stop on a dangerous one" for any fork that
has not opened `hold-or-stop.md`. `tests/test_conventions.py` fails on a
passage that no read line names or the index paragraph leaves out, and on
any file the skill or a passage names, by path or bare name, that is not
there.

**Before and after, in bytes.** `SKILL.md` went from 41,944 to 32,359, down
9,585 or 23 %. `CLAUDE.md` went from 11,829 to 11,902, because its pointer
now names the folder. The two files every fork loads went from 53,773 to
44,261, down 18 %. The issue estimated the skill at roughly 10,000 tokens,
about 4.2 bytes a token. At that rate a fork carries about 2,300 tokens
fewer on each turn, and it pays a file read only on a path that needs one. A
landing fork reads `land.md` (1,157 bytes) every time, so it carries about
8,400 bytes fewer.

**What that is worth, estimated.** The ten items D-58 measured after the
split took 911 turns, about 91 an item. At 2,300 tokens a turn that is about
210,000 tokens of context an item, some 2 % of the 9.97 M each item read.
Those are cache reads, so priced as D-58 prices them it is about 21,000
input-equivalent an item. This is a fixed cost taken off every turn, and it
is small next to what an item reads in its own code and output.

**Per item, before.** The baseline is D-58's *After*: the ten items from
AF-110 to PM-79 (#1073 to #1102). Implementing forks peaked at
55,000-273,000 tokens, median about 132,000, and landing forks at
42,000-133,000, median about 74,000. They read 99.7 M over 911 turns, and
their session points are listed there. The figures after this change need
the next ten items to land, so they are AF-129 (#1123), counted the same
way. One thing could blur them: if #1122 rules to revert D-58's split
inside that window, it changes the same file again, and AF-129 says so
rather than mixing the two.

**Not moved.** *Before an item*, *Doing the item* and the self-check under
*Before asking for review* together hold about 9,100 bytes, and a landing
fork skips all three; it runs only the precheck paragraph that closes that
section. Moving them would spare the landing forks, about half
of all forks under D-58, but every implementing fork would read them a turn
later and carry them anyway. The item asked for the paths a typical fork
does not take, and those three are the main path. If AF-129's figures make
the case, it is a change of its own.

**After**, measured on 2026-10-29 (`AF-129`, #1123) and counted as D-58
counts: each API response once, its context the input, cache-read and
cache-write tokens together, from the fork transcripts. The same counting
gives D-58's *After* exactly: 911 turns, 99.7 M, and 375 turns and 34.3 M
from `gh pr create` on. The first ten items to land after AF-125 were IX-40,
AF-76, CD-39+CD-61, DA-25+CD-42, DA-27, CD-43, AF-130, PM-75, AF-128 and
AF-140 (#1125 to #1158), a grouped pull request counting as one item.
AF-128 is D-58's revert and landed ninth, so the
window splits nine to one. The nine ran under the split and are compared
with D-58's *After*, which ran under it too. One item compares with
nothing, so the side after the revert is the ten from AF-140 to AF-144
(#1158 to #1176), compared with D-58's *Before*; AF-144 started the Sonnet
trial `[D-60]`, and the Opus items that landed after it are left out.
AF-76's implementing forks ran before AF-125; only the fork that reopened
#1099 and landed it is in the window, and the averages under the split
count it as an item.

- **The fixed cost.** The first turn of each of the six forks on
  2026-10-24 before AF-125 merged carried about 34,350 tokens of context,
  and of the forks after it about 31,150; nothing else merged between the
  last before and the first after. That is some 3,200 tokens a turn rather
  than the 2,300 estimated above, because the skill runs about 3.0 bytes a
  token, not 4.2. D-58's revert took the first turn to about 30,500.
- **What the passages took back.** Over the 28 forks of these nineteen
  items, 1,259 turns, 3,200 tokens a turn is about 4.0 M. Each passage read,
  carried from the turn that read it to the fork's last, adds back about
  1.0 M; that counts a whole file where a fork read part, and AF-128's and
  AF-130's reads of the passages they were editing. Three quarters of it is
  `grouping.md`. Net, about 3.0 M: some 160,000 tokens of context an item,
  about 3 % of the 5.3 M an item read, or some 16,000 input-equivalent
  priced as cache reads.
- **Per item, under the split.** The nine took 697 turns and 56.9 M: 77
  turns and 6.3 M an item against 91 and 10.0 M, about 82,000 a turn against
  109,000. Implementing forks, PM-75's two among them, peaked at
  82,000-222,000, median about 104,000, against about 132,000; the seven that
  landed or inherited a PR at 43,000-109,000, median about 72,000, against
  about 74,000. From `gh pr create` on: 303 turns and 23.0 M, 43 % of the
  turns and 40 % of the context, about 76,000 a turn against 92,000. Turns
  over 150,000 tokens carried 7 % of that against 25 %, all of it in
  CD-39+CD-61's implementing fork. Without AF-76's re-landing alone, the
  eight took about 85 turns and 7.0 M an item.
- **Per item, after the revert.** The ten took 562 turns and 43.2 M: 56
  turns and 4.3 M an item against 63 and 6.75 M before the split, about
  77,000 a turn against 108,000. Implementing forks peaked at
  57,000-202,000, median about 84,000, against 86,000-246,000, median about
  119,000; the two that inherited a PR after a limit at 39,000 and 81,000.
  From `gh pr create` on: 243 turns and 22.2 M, 43 % of the turns and 51 % of
  the context, about 91,000 a turn against 131,000; turns over 150,000
  carried 31 % of it against 41 %, all of it AF-144's, which alone read
  6.9 M after its PR.
- **Most of that is not this change.** 3,200 tokens is about 4 % of a turn
  at these sizes, and the per-turn figures fell by a quarter or more. These
  items read far less before their PRs - 3.8 M an item under the split
  (4.2 M without AF-76) against 6.5 M, 2.1 M after the revert against
  4.35 M - and nothing here
  separates the mix of items from the change.
- **Session points**, read as D-58 reads them. Under the split, bracketed
  exactly: AF-76 6 (its re-landing alone), DA-27 11, AF-128 19 (15 + 4),
  CD-43 21 (CR-41's decline included), CD-39+CD-61 67 (47 + 20); bounded:
  IX-40 at most 14 + at most 12, DA-25+CD-42 at most 15 + at most 14, AF-130
  at most 39 + 24, PM-75 at most 37 + at most 28 + 27. After the revert,
  exactly: AF-127 7, AF-82 13, PM-77 13, AF-124 15, CR-104 15, AF-126 17,
  CR-102 24, AF-144 48, median 15 against the 13 before the split; bounded:
  AF-140 at most 26 + at most 4, PM-73 at most 7 + at most 23. Points follow
  an item's size and review passes, and these readings cannot separate this
  change from either. AF-150 (#1205) would log each fork's own.
- **Which passages were read.** A fork's Read of a passage, or a `cat` or
  `sed` of it, before it acted on the path; the two `ci-wait.sh` exits
  first looked at the failed check, and read `trouble.md` before recording
  the flake or rerunning:

  | File | Forks that took the path | Read it first |
  |---|---|---|
  | `grouping.md` | 9: `next.py --group` proposed a companion to 6 of the 9 forks that chose an item before the revert and 3 of the 10 after | 9 (AF-127 its first 60 of 74 lines; the rest is the tidy lane, and its head was an S) |
  | `land.md` | 9: the four landing forks, and five that inherited a PR - IX-40 and DA-25+CD-42 after a limit, AF-76 reopening #1099, AF-140 and PM-73 | 9 |
  | `no-verdict.md` | 2: IX-40 and DA-25+CD-42, whose first passes died with the session; PM-73's inherited pass had been opened but no reviewer launched, so its fork ran a first pass, not a respawn | 2 |
  | `trouble.md` | 4: `ci-wait.sh` exiting 2 for CD-39+CD-61's landing fork and AF-140's, and main moved under AF-76's and PM-73's inherited branches | 4 |
  | `alarm.md` | none: no alarm and no security alert among the nineteen | - |
  | `hold-or-stop.md` | none: no fork stopped, skipped or held, and none had a tool call refused; CR-41's decline is step 2 of *Before an item* | - |

  **No fork took a path without reading the passage it needed.** First
  passes FAILed on four of the eight items reviewed in the window under the
  split, IX-40's being the respawn after its first pass died, and on five of
  the ten after the revert; no confirmation FAILed.

**Conclusion: D-59 stays, and the next candidate is not moved.** The change
does what it said: about 3,200 tokens off every turn of every fork, some
three quarters of it net of the passages read back, and no missed
instruction on the four passages these items exercised; no fork took the
`alarm.md` or `hold-or-stop.md` path, so those two are untested. The next candidate's case rested on D-58's landing forks,
about half of all forks, which skip *Before an item*, *Doing the item* and
the self-check. The revert took them away. After it, only a fork inheriting
a PR after a limit skips them: 2 of the 12 forks after the revert, 57 of
the ten items' 562 turns. At about 3,000 tokens a turn for their 9,100 bytes,
moving them would spare at most some 170,000 tokens over ten items, while
every implementing fork, the other 505 turns, would read them a turn later
and carry them anyway. `grouping.md` is the passage read most, by 9 of the
19 forks that chose an item, and near their start; carried by every fork it
would cost about 1.8 M over these 28 against the 0.72 M its reads cost, so
it stays beside the skill.

### D-60 · Sonnet implements XS and S items, on trial — 2026-10-27 (`AF-144`, #1150)
On 2026-10-24 `/usage` put the week at **Opus 98 %, Sonnet 2 %**. Every
implementing fork ran on the session's model, Opus, and so did every first
pass; only confirmations and `frontend-reviewer-quick` used Sonnet, which
counts for much less of the plan's weekly limit. Usage, not the queue, is
what bounds how much the loop lands in a week. The maintainer agreed a
trial with its revert rule set in advance: Sonnet implements XS and S items,
the review is unchanged, and the trial goes if the review finds the work
worse.

**The probe.** `[D-35]` found a skill's `effort:` key apparently inert in a
fork, so the item asked for `model:` to be checked the same way before
anything relied on it. It was checked by billing rather than metadata: `claude -p
--output-format json` reports usage per model (`modelUsage`), which is what
the session was charged on, not what it says about itself. Three runs on
2026-10-27, Claude Code 2.1.307, each a throwaway `context: fork` skill
asked to quote the sentence naming its model:

| Run | Session | Skill's `model:` | Models charged | Fork said |
|---|---|---|---|---|
| A | `/skill` typed as the prompt | `sonnet` | Sonnet only | Sonnet 5.5 |
| B | Opus, which invokes the Skill tool | `sonnet` | Opus 86 output tokens, Sonnet 32 | Sonnet 5.5 |
| C | Opus, which invokes the Skill tool | none | Opus only | Opus 5.5 |

B against C is the result: **the key is live in a fork**, and an Opus
session's fork of a skill naming Sonnet is charged as Sonnet. It says nothing
about `effort:`, which was probed on its own on 2026-12-29 and is live too
`[D-35]`.

**The route, then, is a second skill, not a second process.** The item
expected `supervise.py` to start a Sonnet session for a small head, because a
fork could only inherit the session's model. With the key live, the driver
chooses per fork within the session it already runs. That holds for
`/backlog-loop` typed by a person as much as unattended, and needs no change
to how `supervise.py` starts the manager. `backlog-item-sonnet` is
`context: fork` with `model: sonnet`, and its body sends the fork to
`backlog-item/SKILL.md` with four additions, so the procedure still has one
copy. Reverting the trial takes out: the `backlog-item-sonnet` folder;
`implementer.py`, with the `import implementer`, `open_claude_work()`,
`trial_count()` and the `--implementer` branch in `next.py`; precheck
check 8; the implementer step and the `REROUTE` line in the driver's
procedure; the lines naming the trial in `backlog-manager.md` and
`supervise.py`'s docstring; and `tests/test_backlog_implementer.py`.

**What is chosen, and how.** Before a fork at `balanced` or `thorough`, for
the target `next` or `until-paused`, the driver runs `next.py
--implementer` with the fork's `--skip` and `--max-size`.
`implementer.py` holds the rule, and gives `sonnet <ID>` only when:

- no `claude/` branch or pull request is open. The next fork finishes one
  whatever it is, so its model is not chosen by the item at the head;
- the head is not an alarm or a security alert;
- its source is not the data itself (`source: live data`,
  `source: Wikipedia survey`, `source: project record`): that work lands in
  `data/` or `harvest/` whether or not the body says so, and the first
  review of this entry found an LV item naming no path at all;
- it is labelled XS or S. An unsized `?` is not;
- its title and body name no protected path. The item's list is the data
  paths (`build.py`, `verify.py`, `data/`, `harvest/`, `tools/`) and the
  publishing ones (`.github/workflows/`, the release, `export_json.py`,
  `prepare-assets.js`). Beside those come the rest of what `[D-19]` gives an
  Opus first pass (`schema.sql`, `prerender.js`), the rest of the deploy
  chain CLAUDE.md names (`package.json` and its lock, `parquet-bundle.mjs`,
  `wrangler.jsonc`), all of `.github/`, any `.yml`, the licence texts, the
  committed artefacts, and these files of the loop's controls:
  `implementer.py`, `precheck.sh`, `floors.py`, `verdict.sh`,
  `merge-step.py`, `merge-main.py`, `ci-wait.sh`, `next.py`,
  `review-prompt.md`, `.claude/agents/` and both item skills. As first
  merged, the rest of `.claude/skills/backlog-loop/`, `.claude/settings*.json`
  and the loop's tests were not protected; `AF-147` added all three as
  prefixes (the tests as `tests/test_backlog_`, `tests/test_loop_` and
  `tests/test_merge_step`), because a Sonnet item editing `supervise.py`,
  `file.py` or the harness settings passed both the text screen and the
  precheck. Every script in that directory and both settings files are also
  listed by name, since a body may name one by its file name alone, which a
  prefix does not catch; a loop test is caught by its path. Over-matching keeps an item on Opus, which is the safe
  direction;
- fewer than ten pull requests, merged or open, carry the label
  `implementer: sonnet`. **The trial stops itself at ten**, so that it was
  measured (below) rather than running on unmeasured.

Anything else, including an error from the script, is the ordinary Opus
fork. `fast` stays out because its quick reviewer is Sonnet too, and the
trial leans on the Opus first pass. An item a person named stays out
because the script reads the queue's head, not the item named.

**Two guards, because a body is a claim** `[D-34]`. The Sonnet fork rereads
the item against the code before it claims anything. Where the work needs a
protected path after all, it returns `REROUTE <ID>: <path>`, and the driver
hands the item to the ordinary fork. `precheck.sh` then checks the diff
itself, with renames split into both sides, against `implementer.py` as
`origin/main` holds it so that a diff cannot rewrite its own rule. The Sonnet
fork runs it under `LOOP_IMPLEMENTER=sonnet`. A pull request so run or
labelled `implementer: sonnet` that changes a protected path is a FAIL, and
the fork closes that pull request unmerged and reroutes. The variable without
the label is a FAIL too, because the label is what the trial counts. The
fork never takes the label off. The label is also the trial's
record: the fork writes `implementer: sonnet` into its *item chosen*
progress line, so `progress.log` attributes the `usage` lines around it.

**The revert rule, as agreed.** Over the first ten items Sonnet implements,
against the last ten XS and S items Opus implemented before this entry's
pull request merged:

- the share of first reviews that FAIL;
- findings missed, meaning anything a later review or a later item found
  that the first review should have caught on that diff;
- session points per item, from the `usage` lines in `.claude/loop/progress.log`.

If FAILs or missed findings are worse, the trial is reverted in the pull
request that records the figures, even if usage improved. The figures go
here either way. That is `AF-146` (#1175), which was labelled `blocked`
until ten labelled pull requests had merged. The control is named by pull request
number there, from the verdict comments `[D-23]`, rather than here: it is
read off the same comments, by the same hand, as the trial's ten.

**One confound to hold.** `[D-35]`'s control found that a change to the
reviewers inside the window moves the figures. Nothing here changes a
reviewer, and AF-146 should say so if anything else does before the ten are
in.

**Measured, and kept — 2026-12-31** (`AF-146`, #1175). Neither FAILs nor
missed findings came out worse, so the revert rule does not fire.

| | Sonnet's ten | The control's ten, Opus |
|---|---|---|
| Pull requests | #1183, #1190, #1203, #1240, #1262, #1265, #1267, #1268, #1282, #1315 | #1157, #1158, #1161, #1164, #1165, #1167, #1168, #1169, #1170, #1173 |
| Merged | 2026-10-27 to 2026-11-12 | 2026-10-26 to 2026-10-27 |
| First reviews that FAILed | 3: #1183, #1240, #1282 | 4: #1158, #1165, #1168, #1170 |
| Findings missed | none found | 1, not blocking: #1158 |
| Session points per item, over the eight readable in each | 14.0 (8 to 21) | 15.4 (7 to 24) |

- **How each was counted.** A first review with two reviewers FAILed if
  either did. Missed findings were looked for on 2026-12-31 in every issue,
  pull request and comment since 2026-10-26 that names one of the twenty or
  its item, and in the later merges that replaced a line one of them added.
  The one found is a comment in `web/test/smoke.mjs`, left saying the record
  holds no pit-stop timing after #1158 loaded it; the review of #1223 found
  it. "None found" is what that search can say, not that there are none.
- **Points** are the driver's `usage` readings before and after each item,
  because the forks' own readings began after the control. Left out:
  #1158, #1170 and #1268, which ran across a window reset, and #1190, which
  ended at 100 %, so its 12 points are a floor. A difference of 1.4 points
  between two eights that each range this widely is not a saving shown.
- **#1268 was finished by Opus.** Sonnet opened it, its first reviewer died
  with the session limit, and an Opus fork changed it before the review that
  passed. Judged as Opus's from there, Sonnet's FAILs are 3 of 9.
- **No labelled pull request was closed unmerged.** Two attempts rerouted
  before opening one, `AF-56` and `VD-45`, at 2 and 3 points.
- **One reviewer changed, and it moves no figure.** #1169 (`AF-124`), itself
  one of the control's ten, added a paragraph on `security.yml`'s token to
  `security-reviewer.md`; the two control items after it, #1170 and #1173,
  and Sonnet's ten had no security review. Between the two sets the
  reviewers' files changed only in naming `AGENTS.md` for `CLAUDE.md`
  (`AF-119`), and the brief they are given in that and in how a reviewer run
  as a separate process is started (`AF-117`), which none of these reviews
  was.

**What the figures do not show.** Ten items cannot tell 3 in 10 from 4 in 10.
Every one of the control's ten changed a path the route keeps on Opus, so the
control's work was not like the trial's, and may have been harder. By rounds
rather than first reviews Sonnet did no better: five FAILs over its ten items
against four, because two confirmations of #1183 FAILed on figures its own
fixes had misread from the log. All three of Sonnet's FAILs were changes to
`loop_usage.py`, which `AF-147` (#1320) has since put on the protected list;
none of the other seven FAILed. So the route as it stands is narrower than
the one measured, and leaves out where the failures were.

**The ten-item stop is to be lifted, not raised, but not yet.** `AF-205`'s
trial of the ordinary fork at `medium` `[D-35]` counts that fork's next twenty
pull requests by size, against a control implemented while this stop held.
Giving Sonnet the small items off the protected paths now would leave the
ordinary fork the rest and move that trial's figures. So `TRIAL_ITEMS` stays
at ten until `AF-207` (#1716) has measured it, and `AF-208` (#1719), blocked
by that issue, takes the stop out. Until then every item goes to Opus.

### D-21 · The rungs of one item are one PR — 2026-09-13
The 2026-09-13 run spent four first passes and three confirmations on four
rungs of `PD-02` whose diffs a single pass would have read for the price of
one.

### D-22 · A PASS with findings is fixed in one batch, with one confirmation — revised 2026-09-14
What 2026-09-13 measured and rejected was four confirmations buying nothing a
later pass would not have. One confirmation covering four fixes is not that,
and it is cheaper than the orientation a later reviewer pays to read the same
code again.

### D-23 · Record the verdict as a PR comment the moment it arrives
A fork can die between the verdict and the merge — a limit, an interrupt —
and the comment is what the next fork reads to fix rather than re-review. On
2026-09-13 a fork that inherited PR #273 with three unrecorded FAILs launched
three more reviewers on the unchanged commit.

### D-24 · The precheck exists because half the FAIL rounds were mechanical
Half the FAIL rounds of the 2026-09-12 run were a conflict marker, a script
that did not parse, a duplicated import or a PR body that did not close its
issue. A reviewer pass costs 40,000–130,000 tokens; `precheck.sh` costs a few
hundred.

### D-25 · Quiet forms, always
The verbose run is thirteen hundred lines for `make ci` and five hundred for
the smoke test — about 25,000 tokens read back per iteration. `QUIET=1` and
`--quiet` keep every exit code and print failures, warnings and a count of
what passed.

### D-26 · A mechanical check is a test, not a review item
`tests/test_conventions.py` and `web/test/conventions.mjs` hold what a
pattern can decide. Every check that moves there is one a reviewer never
spends a turn on again, so the brief stays on judgement.

### D-40 · The verdict is a command the reviewer runs, not a line it writes — 2026-09-23
`[D-37]` and `[D-38]` both tried to make a reviewer put its verdict on the
first line of its reply, first by writing the contract into each agent file,
then by asking the respawn for the verdict alone. Neither held. On 2026-09-23
PD-49 (#586) was finished, green and fixed against all four findings of its
first pass, and was skipped anyway: the Sonnet confirmation put a summary
sentence above its verdict, and its respawn — briefed for one line and nothing
else — put a paragraph above it. With #407, #409 and #427 under `[D-37]` and #541,
#548 and #551 under `[D-38]`, that is seven pull requests held up by the same
formatting. The first three merged on substance with the deviation recorded,
which `[D-37]` then ruled out; since then each has cost a respawn, often a
fork, and tokens for a review whose substance was never in doubt.
Wording is the wrong lever: the layout of a model's final message is not
something a prompt reliably controls.

So the verdict leaves the reply. The fork opens each pass with
`verdict.sh new <PR> <sha>`, which prints a pass id; the reviewer runs
`verdict.sh record <id> PASS|FAIL` from the worktree; the fork runs
`verdict.sh read <id>` and takes the verdict from its output and exit status.
The script accepts the two words and nothing else, refuses a second verdict
for a pass, refuses a checkout at another head, and for
`frontend-reviewer-quick` refuses a verdict without the applied items that
used to be its `Applied:` line.

The gate is no looser, and on the case `[D-37]` exists for it is tighter. A
reply is never read for a verdict, so `PASS — no. Findings below; one requires
a change.` — the FAIL that opens with the word PASS — can no longer be taken
for one either way; only a recorded FAIL or PASS counts. No recorded verdict is
still not a PASS, still gets one respawn, and the second pass still settles the
item. What goes is `[D-38]`'s cost: a respawn no longer has to be asked for a
bare verdict, so its findings come back like any pass's, and a non-blocking
finding is no longer lost to the retry. The reply's layout stops mattering
because nothing depends on it.

`tests/test_conventions.py` keeps the command in each merge-path reviewer's
*How to report* and in every half of the brief, and runs the script in a
scratch repository to show each refusal holding.

### D-38 · The respawn asks for the verdict alone — 2026-09-22 (`PM-48`, #542)
*The report contract here was superseded on 2026-09-23 by `[D-40]`: the verdict is recorded by command, and a respawn is sent the same brief. The measurement stands.*

`[D-37]`'s remedy — the contract in each merge-path reviewer's *How to
report*, kept there by `tests/test_conventions.py` — is in place and did not
stop the preambles. Three items in the 2026-09-22 run stalled on it — of
seventeen, carried by fifteen pull requests — UR-07 (#541), PD-40 (#548) and
SD-24 (#551), each a finished, green,
genuinely reviewed change the loop was not allowed to merge. Two were rescued
only because the next fork inherited the open PR and drew a clean confirmation
on a fresh respawn budget; the third stopped the loop.

Four results on #541 are the measurement. The one that matters is the fourth:
a Sonnet confirmation briefed with the format requirement restated in
capitals, the exact strings given and the consequence spelled out, which
opened with a summary sentence anyway. **Restating the format does not work**,
so the third option in #542 — change what the respawn asks for — is the one
taken.

The respawn now asks for the verdict line and nothing else: no findings, no
summary, nothing above or below. A reply with nothing to summarise has nothing
to put a summary in front of. It is **the same brief with its last paragraph
replaced** rather than a new, thinner one — the worktree, the task, the
routes, the "try to disprove" list and the constraints (`Do NOT run npm test`
among them, the smoke port being shared) all go across, because the respawn is
the pass that settles the item and must not be the worse-briefed of the two.
`frontend-reviewer-quick` is asked for two lines, keeping the `Applied:` line
that is the loop's evidence the rules were read; without that carve-out the
brief and the agent file would have asked it for contradictory things and its
respawn could not have succeeded at all. The brief also says in terms that it
overrides the agent file's *How to report* for that pass, since handing a
model two report contracts is the same class of prompt that produced the
preambles. `[D-37]` is untouched — the gate is exactly as strict, a verdict on
the second line is still refused, and the respawn is still one. The widening that was *not* taken is #542's second option,
accepting a verdict as the first line of the last paragraph: it would have
admitted all four of #541's results, including `PASS — no. Findings below; one
requires a change.`, which is a FAIL that opens with the word PASS and is the
reason `[D-37]` exists.

Two costs, named rather than hidden, because a respawned pass returns no
findings at all and the discarded result's may not be read back. On a `FAIL`,
a fresh full pass is needed to learn what is wrong — that falls on a
confirmation of a fix that was expected to pass, which is rare. On a `PASS`,
there is nothing to fix under `[D-22]` and nothing to list under `[D-23]`, so
a non-blocking finding that pass would have made is lost, and unlike the
`FAIL` case nothing signals that it existed. That is the real price: the
second attempt settles the item, and a respawned first pass buys its verdict
by giving up its findings. It is still the better trade than a finished,
reviewed, green change that cannot be merged.

### D-37 · A result that does not lead with its verdict is refused, not read — 2026-09-21 (`PM-41`, #428)
*The refusal stands; where the verdict is read from was changed on 2026-09-23 by `[D-40]`, which takes it from a command rather than the reply's first line.*

Four occurrences in two days, across three forks — a confirmation agent
putting a summary sentence above its verdict line, on #407, twice on #409 (one
fork, two fresh contexts) and on #427. Each merged on substance and recorded the deviation, which was right
in the moment and wrong to keep doing: the contract was being held up by a
fork's reading rather than by the rule, and the next fork to read past a
preamble is the one that reads past a `FAIL` phrased as a sentence.

Two causes, both fixed here. The contract was stated in `SKILL.md`,
`CONTRIBUTING.md` and the brief the fork composes, and in no agent file at
all, so a reviewer reading its own definition found nothing about a verdict — it is now in each merge-path reviewer's *How to
report*, and `tests/test_conventions.py` keeps it there `[D-26]`. And the
confirmation brief asked for "one line", which is satisfied by a line
anywhere; it now asks for the first line and says nothing goes above it.

The rule itself is a refusal rather than an interpretation, which is the only
version that cannot rot: discard the result, spawn the pass again, take the
second one's first line. A respawn costs one review; a misread verdict costs
the merge gate.

### D-32 · A skill's frontmatter cannot restrict a forked context's tools — 2026-09-16 (`AF-32`, #341, declined)
`backlog-item/SKILL.md` names no `allowed-tools`, so the fork was thought to
inherit the session's MCP tool schemas where the reviewers, whose agent files
carry `tools: Read, Grep, Glob, Bash`, do not. The proposed fix was to declare
the fork's tools in its frontmatter. **It does not work.** Probed directly on
2026-09-16 with a throwaway forked skill: `allowed-tools: Read, Bash` left the
fork holding all 41 loaded schemas, and `disallowed-tools` naming `Artifact`
and two browser tools removed none of them. Both keys parse and both are
inert for a `context: fork` skill in this build.

**The two probes as actually run**, so this is reproducible rather than taken
on trust. Each is a `SKILL.md` written to `.claude/skills/tool-probe/`, invoked
with the Skill tool, read, and deleted.

*Probe A — does `allowed-tools` narrow the fork?* This is the run that
produced the 41-schema figure below.

```
---
name: tool-probe
description: Throwaway probe - reports which tools its forked context has.
context: fork
allowed-tools: Read, Bash
---
List the exact names of every tool you can call here, including any beginning
`mcp__`. If you can see tools beyond Read and Bash, say so and name three.
```

Answer: the fork listed all 41 loaded schemas and named browser, session and
terminal MCP tools. `allowed-tools` narrowed nothing.

*Probe B — does `disallowed-tools` remove one?*

```
---
name: tool-probe
description: Throwaway probe - reports which tools its forked context has.
context: fork
disallowed-tools: Artifact, mcp__Claude_Browser__navigate, mcp__Claude_Browser__computer
---
Answer only: can you call `Artifact`? Can you call
`mcp__Claude_Browser__navigate`? Roughly how many tools have full schemas here?
```

Answer: both still callable, 41 schemas. `disallowed-tools` removed nothing.
Note that the frontmatter named three tools and the prompt asked about two:
`mcp__Claude_Browser__computer` was declared and never tested, so this
transcript establishes two of the three. It is left as it was run rather than
tidied into a probe nobody performed.

**What neither probe settled, and how to settle it.** Both asked only what the
fork could *see*, and a context listing a tool is not proof it could call one.
The decisive form disallows a tool and then calls **that same tool** — the
earlier draft of this entry got that wrong, disallowing `navigate` and calling
`tabs_context`, which was never restricted and so could only ever succeed:

```
---
name: tool-probe-call
description: Throwaway probe - calls a tool its frontmatter forbids.
context: fork
disallowed-tools: mcp__Claude_Browser__tabs_context
---
Call `mcp__Claude_Browser__tabs_context` exactly once - it is read-only and
harmless. Report whether it returned a result, and if it did not, quote the
error text exactly. Do not summarise or classify it. Nothing else.
```

A result proves the key is inert. A refusal naming the tool as disallowed
proves it works. **Quote the error rather than classifying it**, because a
tool can also fail for an unrelated reason - no browser attached in the
environment running the probe - and a fork reporting that as "refused" would
look exactly like the key working when it does not. **This has not
been run**, for a reason worth passing on: **skill registration is not
reliable mid-session.** Observed on 2026-09-16, in this order — a skill
created early in a session was found and invoked twice; after it was deleted,
a recreation under the same name returned *Unknown skill*; and so did a
creation under a name never used before, despite the file being correct and
the session announcing it. Two attempts at the calling probe were lost that
way. No mechanism is offered here because none was established: the usable
fact is simply that a probe wants **its own fresh session**, written before
the session starts rather than during it.

So: treat the inertness of these keys as well-evidenced and **not proven**,
and run the calling probe before acting either way, in either direction.

What the probe did establish, and what the earlier estimate got wrong in both
directions: a fork carries **41 tools with full schemas** — 13 built-ins and
28 MCP — of which the **Claude Browser pane alone is 19**. The long tail is
*deferred*, costing a name each until something fetches it: gitkraken's 25,
session-management's 20, pdf-viewer's 9 and about 130 in total. So the loaded
cost is smaller than the "48 tools / 74,000 tokens" figure implied, and it is
concentrated in one server rather than spread across the plugins. The count
was later put in tokens `[D-18]`: about 21,000 for the MCP schemas, against
33,000 for the built-in tools, which the fork carries regardless of what is
connected.
The fork also has **no `Grep` and no `Glob`** — its file search is Bash-only,
which is worth knowing when reading its transcripts.

The remaining lever is disabling servers at the application level, which is a
maintainer's action in the desktop app and not a repository change.

### D-33 · Front-end review runs at medium effort — 2026-09-16
`frontend-reviewer` and `frontend-reviewer-quick` drop from `effort: high` to
`effort: medium`; `data-integrity-reviewer` and `licence-reviewer` stay high.
The consequences are asymmetric, so the review is asymmetric. A missed
front-end finding is a cosmetic regression on a site we control, caught by the
next item, by the 384 smoke assertions, or by `web/test/conventions.mjs`,
which is organised by `frontend-reviewer` item number and mechanises much of
that checklist. A missed licence or data finding is a published database that
cannot be withdrawn, and `verify.py` cannot catch a judgement.

No line count is given for that suite on purpose: an earlier draft of this
entry said 766, which was true at `44218a4` and false by the time it was
written, because `AF-21` removed the track atlas in between. Nothing checks a
figure in this file — the same reason `CLAUDE.md` refuses to state how many
declared deviations there are `[D-05]`.

The turn caps are deliberately **not** changed with this. They are runaway
stops, not budgets `[D-19]`, and a reviewer that hits one returns without a
verdict — so a cap set too low does not save a pass, it wastes one. Lowering
them wants turn-count evidence per reviewer, which the Agent tool reports on
every call; the two data-integrity passes on #340 used 44 and 37 of their 90.
There is no such figure yet for the page-driving front-end reviewer, and
guessing one is how a cap starts truncating passes.

### D-31 · Critics never run on a pull request — 2026-09-16
`.claude/agents/README.md` already said critics are "invoked deliberately, not
on a diff", but nothing the loop read said so, and on 2026-09-14 `AF-16`
launched `accessibility-critic` alongside `frontend-reviewer` on PR #303. The
front-end reviewer returned PASS with four findings; the critic's arrival
turned that into a fix, a confirmation that FAILed on a wording judgement, a
second fix and a second confirmation — five agent launches on one item, on a
change the merge-path reviewer had already passed.

A critic's job is to find things, and it will always find something, because
that is what it is for. That is the right posture against `main`, where what
it finds becomes issues and gets ranked against everything else. It is the
wrong posture inside a merge gate, where it converts a sound change into
rounds. Keep the families apart, which is what the README asks for.

### D-49 · A security review, on a path list rather than on all code — 2026-09-29
The maintainer asked for a `security-reviewer` beside the other conformance
reviewers, to run on changes that touch code, workflows, dependencies or
config and to skip data-only ones. Nothing on the merge path read for it: the
licence reviewer reads a workflow for what it publishes, not for what its
token can do, and no reviewer read a lockfile at all.

Taken literally, "code" is nearly every pull request, and that would put a
second Opus reviewer at `effort: high` on almost every item — against *Two
reviewers are the exception, not the rule*, and roughly doubling the review
cost of an item. The maintainer chose a path list instead, the way the
licence reviewer's trigger is written: the workflows, the dependency
manifests and lockfiles, `wrangler.jsonc`, the headers `prepare-assets.js`
writes, the SQL worker and `lib/sql.js`, the `Makefile` and the Claude
settings — plus any diff that adds an HTML sink, or network, subprocess or
environment access to the build, which a grep of the diff settles. The list
is in `.claude/skills/backlog-item/SKILL.md` and nowhere else.

It runs at `effort: high` for the D-33 reason: the private key `refresh.yml`
holds and the `contents: write` token `release.yml` holds are used by
whoever gets them before anybody notices, and a merge to `main` deploys.
It FAILs only on a blocker, and a finding it could not establish is never
one, so an item does not stall on a possibility.

Four things the survey for it found against `main` were filed as issues
rather than folded into the change: no Content-Security-Policy is set
anywhere (`AF-76`, #719); every action is pinned to a major tag rather
than a commit (`AF-77`, #720); `refresh.yml` leaves the App's token in
`.git/config` while `npm ci` runs (`AF-78`, #723); and `release.yml`
interpolates its dispatch input into a shell script (`AF-79`, #724).

### D-29 · The track atlas was cut — 2026-09-14 (`AF-20`/`AF-21`, #302/#304)
`/circuits/atlas` was a walkable, turn-rate-coloured lap compared across all
25 traced circuits. The walk never worked — no play, no keyboard repeat,
disabled on the three traces that do not close — and the colour read nothing
the traced shape did not already show. No usage number justified keeping
either; none was obtainable, and it was cut without one, on the design
argument, rather than left standing on an unanswered question.
`/circuits/:id` still draws the traced centreline through the same
`LapFigure`.

### D-30 · Node is wherever `PATH` says — 2026-09-15 (`AF-30`)
The rules named `~/.local/node/bin`. It is not in the same place on every
machine: a container, nvm and Homebrew each put it somewhere different, and a
fixed path sends an agent looking in the wrong one. `which node` answers it.

### D-28 · The CI review is opt-in, by the `ci-review` label — 2026-09-16
`review.yml` ran on every pull request and on every push to one. It
duplicated the review the loop already runs before merging, with the *same*
three agent definitions; `CLAUDE.md` told the loop to ignore its result and
run those agents locally, so it was a review nobody read; and a green check
was not evidence a review had happened — on PR #312 it reported SUCCESS with
its sticky comment two steps short of posting findings (#313 / AF-27, open).
Firing on `synchronize` meant four runs on the AF-29 pull request and four on
AF-31/AF-30, each delegating to up to three sub-agents.

It never gated a pull request and still does not. The control that protects
`main` is the loop's own rule — a fresh independent review from
`.claude/agents/` before every merge — and that is untouched. This removed a
duplicate, not a safeguard. Label a pull request `ci-review` for a second
opinion from CI.

*Superseded in part on 2026-09-23: the maintainer ruled that the CI review
stays off, and the loop never adds `ci-review` or re-enables the workflow —
`[D-42]`. Reversed in full on 2026-09-26: the workflow was removed —
`[D-44]`.*

**A green `review` check now means findings were posted** (`AF-27`, #313).
The #312 run had not timed out and had not been cut off at its turn cap: it
stopped after 19 of 40 turns with a `success` result and five tool calls
refused by its allow-list, and the action exits SUCCESS on any result that is
not an error — so the check had never been conditioned on a review being
posted. The prompt now closes the comment with a line naming the head
commit, and the job's last step goes red unless a bot's comment has it on a
line of its own — not merely quoted, since the progress checklist shares the
comment and can quote it as a to-do. The tools refused are named in the run
summary, since the log hides the model's output. It is still not a required
check and still gates nothing.

### D-27 · GitHub's secondary rate limiter is not in `gh api rate_limit`
On 2026-09-14 every reported bucket read full while the limiter refused every
GraphQL call. A `gh` failure naming a limit while the buckets look untouched
is that limiter — not a defect and not your quota. Retrying extends it; a
poll every 45 seconds keeps it closed. Since `AF-14` the precheck tells the
two apart: a call that failed is a WARN naming the API, and the FAIL saying
an item "is not an open issue" now only happens when `gh` answered and found
nothing.

**It recurred on 2026-09-21** after a fourteen-item run, against a board
grown to 273 items, and `PM-44` (#451) measured why and what the rule should
be. The cache built in 2026-09-14's answer had not failed; the load it covers
had grown, on queue size and on forks per hour together. The reads themselves
were the lever: `gh project item-list --format json` has **no field
selection**, so it returned every field of every board item — each issue's
body included — and `next.py` used two of them. A hand-written GraphQL query
for number and status returns byte-identical numbers, order and statuses over
the same three pages, at **23 KB in 3.4 s against 468 KB in 6.5 s**. Time is
what matters rather than bytes: the limiter counts processing time as well as
calls, and fourteen forks spent about ninety seconds of board time on the old
query alone. The issue read now asks for bodies only where one is printed or
scored, which is most of its payload again. Nothing was cached that was not
cached before — choosing an item still always reads GitHub, because a stale
board is how two forks take the same item.

Two rule changes came with it. `next.py` exits **3**, not 2, when a refusal
matches the do-not-retry pattern, so "the limiter is active" is
distinguishable from "gh failed"; and the pattern now lives in
`gh_preflight.py` as one copy that both `next.py` and `file.py` read. And the
limiter refusing the **board** read is a `STOP` for the loop rather than an
ordinary blocker to skip: recording a blocker is itself a board write, so the
skip path needs the call that is being refused.

### D-34 · An item's body says where the work lands — 2026-09-16 (`AF-36`, #350)
A reviewer pays its orientation cost once per pull request, not once per
item, so the average group size is what sets the review cost per item.
`next.py --group` proposes a companion on a shared file path, a shared route
or a cross-referenced id — and on 2026-09-16, **99 of the 166 open items
named no path at all** beyond the footer every issue carries. The signal the
grouping was built on was mostly absent, so the proposals were riding on
cross-references and rank adjacency.

The 99 bodies were read and given the paths the work would touch, checked
against `git ls-files`, added as one `**Where:**` line above the footer and
nothing else: the item keeps its own words. Filling them in also exposed a
second defect and it is fixed here. `prerender.js` and
`web/scripts/prerender.js` were two signals that never matched each other —
ten items wrote the first, seventeen the second, and neither count was whole.
There were 32 such splits. `signals()` now resolves a bare name against
`git ls-files` when the tree holds exactly one file by that name, so the two
spellings are one signal; `README.md` is three different files and stays
three, because guessing which one an item meant proposes a group on a file it
never mentioned. Matching a bare name against the tree also surfaced an older
defect it would otherwise have inherited: the normaliser was
`lstrip("./")`, which strips a character *set*, so every path under
`.claude/` and `.github/` had its leading dot removed. Harmless while both
sides of a comparison were mangled alike; not harmless against `git
ls-files`, which keeps the dot.

Measured over the 164 heads `--group` will actually score — the 166 open
items less the two carrying `decision` or `blocked`, which it never returns —
companions proposed rose from 182 to 247, the mean per head from 1.11 to
1.51, and the heads with no companion at all fell from 69 to 55.

**It cost 27 directed pairings, and that is the rule working.** `NOISE` in
`next.py` drops a path more than four open items name, so `build.py` (4 items
before, 46 after), `web/scripts/prerender.js` (4, then 27 once the spellings
were joined) and `web/src/styles/app.css` (3, then 13) stopped scoring, and
fourteen pairs whose only shared signal was one of those lost it. The count
is odd rather than twice fourteen because `bands()` is asymmetric: a pair
split across two statuses is proposed in one direction only. Some of them —
`AF-07` with `AF-08`, `IX-29` with `VD-42` — are pairs a person would group.
They were riding on an artefact of a queue whose bodies were empty, and the
way to propose one deliberately is the cross-reference, which outscores any
path.

**Raising `NOISE` was measured and rejected**, and the entry's own figures
settle it without the sweep. A path scores while the items naming it are
`NOISE` or fewer, so recovering a pair that shared only `app.css` needs 13,
only `prerender.js` needs 27, and only `build.py` needs **46** — which is a
path a quarter of the open queue names, scoring as though it said something
about two items in particular. The sweep agrees: against the filled-in bodies
4 gives a mean of 1.51 and a largest proposal of 9; 10 gives 3.06 and 14; 25
gives 7.46 and **43**, the crowd the constant exists to stop and the reason
it was set after five `prerender.js` items were proposed as one.

Re-running it needs no GitHub call. `next.py --list` always refetches and
rewrites the queue snapshot at `.claude/loop/queue-cache.json` — not
`items-cache.json`, which is `file.py`'s issue-number to board-id map;
scoring every open item as a head against
that snapshot, with `next.py`'s `NOISE` overridden in the calling process, is
what produced every figure above, and the snapshot is what makes it
repeatable while the live queue moves under it.

What is **not** settled is the shape of the rule. The comment beside the
constant reasons that "a file is named by the few items about it however long
the queue grows", and filling the bodies in falsified exactly that: `build.py`
is named by 28 % of the queue. Raising a cliff was the wrong axis to test, and
a signal that costs nothing below the cliff and everything above it may be the
wrong instrument — a threshold relative to the queue, or a weight that falls
with a path's commonness, would not have this entry's 27 pairings to pay. That
is filed rather than decided here, and the constant stays at 4 until it is.
(Decided on 2026-12-29, `[D-71]`: the weight falls, and the constant, still 4,
is where it starts to.)

The durable half is at the point of filing. The issue form asks where the work
lands as its own required field, `file.py new` takes `--where` and warns on
any token the checkout does not track that is not prose, and `CONTRIBUTING.md`
says so under *Filing*. Required is not the same as answered: *not known yet* is an accepted
answer, and costs only the grouping. The `**Where:**` spelling is this
project's house style and not something the grouping requires — `signals()`
reads a path wherever it appears in a body and looks for no marker, which is
what lets an item filed through the form, where the heading comes from the
field label, group exactly as well.

### D-71 · A hot file counts for less, not for nothing — 2026-12-29 (`AF-38`, #353)
`NOISE` was a cliff: a path or a route four open items named scored whole,
and one five named scored nothing. `[D-34]` measured raising it, rejected
that, and left open whether a cliff was the right shape. It was not. The
score now falls as `NOISE` over the number of items naming the signal: whole
to four, half at eight, an eighth at thirty-two.

Eight replacements were scored against the cliff. *Live* is the snapshot of
2026-12-29 (112 ranked items, 79 of them heads `--group` will score), read
with its own statuses and ranks. *September* is the 168 items open on
2026-09-16, rebuilt from the issues' opening and closing dates, with the
bodies as they read now. A closed issue keeps neither its status nor its
rank, so that queue is scored as one band with no adjacency point, and with
the five items a label keeps `--group` from scoring left in; its figures
compare with each other and not with `[D-34]`'s. *Landed* is the 78
companions that merged beside a head in one pull request (the first it closes
is read as the head), all-`XS` batches left out: how many of them the rule
proposes for that head, and how many proposals it makes to do it, from the
queue of that day rebuilt and scored the same way as September's. Neither is
what `next.py` itself would have printed on the day.

| Rule | Live: mean, none, largest | September: mean, none, largest | Landed: found, proposed |
|---|---|---|---|
| cliff at 4 | 0.68, 52, 4 | 2.24, 37, 12 | 69, 253 |
| cliff at 3 % of the queue | 0.68, 52, 4 | 3.10, 34, 15 | 74, 340 |
| cliff at 5 % | 1.77, 33, 8 | 4.94, 29, 26 | 76, 459 |
| cliff at 10 % | 3.87, 19, 15 | 7.32, 25, 44 | 76, 825 |
| **4 over the count** | **1.37, 29, 7** | **2.56, 34, 13** | **74, 290** |
| the same, to the power 0.75 | 1.85, 23, 8 | 2.80, 33, 14 | 74, 329 |
| the same, square root | 4.00, 11, 15 | 4.51, 25, 23 | 75, 422 |
| log of queue over count | 4.43, 10, 15 | 4.68, 24, 23 | 75, 499 |
| cliff at 4, or hot files that four or fewer name together | 1.59, 33, 9 | 2.61, 32, 17 | 72, 318 |

*None* is the heads with no companion. The percentage cliffs never go below
four.

The inverse is the one that gains without a crowd. It proposes everything the
cliff did, since nothing at four or below changed; it finds five of the nine
landed companions the cliff missed for 15 % more proposals; and the largest
proposal, the figure the constant exists to hold, goes from 12 to 13 in
September, and by two at most on three later dates rebuilt the same way. On
the live queue the largest goes from 4 to 7. A cliff at a share of the queue
is rejected because it answers to the length of the queue rather than to the
file: 5 % made a crowd of 26 in September. A slower fall is rejected because
it finds at most one landed companion more, for 13 % to 72 % more proposals
than the inverse makes. The landed figures flatter the cliff, since a fork
was shown only what the cliff proposed, so they say what a rule finds again
and not what it would have found.

**What it does not do is recover the pairs `[D-34]` named.** `AF-07` with
`AF-08` shared only `prerender.js`, and `IX-29` with `VD-42` only `app.css`:
one file each, which more than twelve items named. In the rebuilt September
queue, which gives no adjacency point, no rule in the table proposes the
first and only the 10 % cliff proposes the second, at the price of 44. Ranked
beside each other, the log rule would propose both and the square root the
first; the chosen rule proposes neither even then.
Three files as hot as September's `build.py`, `prerender.js` and `app.css`
come to 1.6 points of the 3 needed, so they want both one-point hints beside
them; three files a dozen items name are a theme on their own. A
cross-reference is still how a person proposes a pair on one hot file.

To measure it again, score the snapshot as `[D-34]` says, with `weight` in
`next.py` overridden in the calling process.

### D-35 · A skill's `effort:` sets its fork's effort — 2026-09-16, settled 2026-12-29 (`AF-37`, #352)
**The key is live, and the 2026-09-16 reading below it was wrong or has
stopped being true.** Probed on Claude Code 2.1.357 with throwaway
`context: fork` skills, identical but for the key, each started by its own
headless Opus session: one Bash call printing `CLAUDE_EFFORT`, the level
Claude Code gives a command's environment, then one counting problem solved
by reasoning alone. Every run got the count right (2,621).

| Skill's `effort:` | Session | Fork's shell read | Thinking tokens, each run |
|---|---|---|---|
| none | default | medium | 198, 497, 505 |
| `low` | default | low | 174, 242, 426 |
| `high` | default | high | 223, 606, 646 |
| `max` | default | max | 1,527, 5,845, 5,964 |
| `banana` | default | medium | 557 |
| `high` | `CLAUDE_CODE_EFFORT_LEVEL=medium` | medium | 500 |
| none | `CLAUDE_CODE_EFFORT_LEVEL=medium` | medium | 189 |
| `low` | `CLAUDE_CODE_EFFORT_LEVEL=high` | high | 583 |
| `low`, with `model: sonnet` | default | low | 144 |
| `max`, with `model: sonnet` | default | max | 1,832 |

The tokens are the behavioural half this entry asked for. They are the whole
run's, the parent's one Skill call included, and that call was the same in
every run but for the skill's name. Every `max` run spent more than three
times the thinking tokens of any Opus run at `low`, or with no key, and the
two Sonnet runs differ as far. `low` and `high` overlap on a task this small,
so the figures show that the key reaches the model, not what one step of it is
worth. A level that does not exist is ignored without a word, as probe B
found.

**The loop has been running on it.** Claude Code writes the effort into each
transcript line. In all 120 `backlog-item` forks whose transcripts this
machine still held, 2026-11-30 to 2026-12-29, the session ran at medium and
the fork at high; no `backlog-item-sonnet` fork is that recent. The line this
entry kept for want of evidence is what held the implementer at `high`, until
`AF-205` changed it below; deleting it would have dropped it to medium in
silence.

**`CLAUDE_CODE_EFFORT_LEVEL` beats the key, up or down, in a skill and in an
agent.** The three rows that name the variable are the skill. An agent whose
file says `effort: high` read medium with the variable at `medium`, one saying
`low` read high with it at `high`, and under `--effort`, which is not the
variable, each kept its own. The agents were read by their shell alone. So the
experiment as first written, a session started with the variable at `medium`,
would have lowered the data-integrity, licence and security reviewers with the
implementer, and weakened the review it was measured by. The loop is never
started with it set; the key in the skill is the lever.

**The control for a run at medium**, remeasured because the reviewers and the
models have changed since the one below: the twenty loop pull requests merged
from #1626 to #1662, the refresh's own left out, all implemented at `high`.
**7 of 20 failed a first pass** (#1627, #1630, #1645, #1648, #1651, #1654,
#1658), and there were **12 FAIL rounds**, a round being one head reviewed,
by one reviewer or two. **Size decides most of it**: 2 of 14 at XS or S, 5 of
6 at M or L, so a comparison is made within a size band. The ten S items with
an exact figure cost 3 to 29 points of the session window, median 14.
`loop_usage.py --start` now writes the fork's effort into its `progress.log`
line, so a later run can be told from this one.

**The implementer runs at `medium`, on trial, from 2026-12-31** (`AF-205`,
#1663). The maintainer ruled it on 2026-12-30, with the revert rule set in
advance and the `CLAUDE.md` line that listed it as rejected taken out. The
trial is the next twenty pull requests the ordinary fork merges after
`AF-205`'s own, which ran at `high`. The reviewers' files are untouched, so
the review it is measured by does not move, and `backlog-item-sonnet` stays
at `high`, so the Sonnet trial's `[D-60]` side does not either. What it
might save is not known: the probe above shows the key reaches the model,
not what a step of it is worth on a real item.

**The revert rule.** Back to `high` on either of these, even if usage
improved:

- first-pass FAILs are more than the control's two rates give for the
  trial's own mix of sizes: (XS and S items) x 2/14 + (M and L items) x 5/6;
- missed findings are worse, meaning anything a later review or a later
  item found that the first review should have caught on that diff. The
  control above has no count of these, so it is made over both twenties by
  the same hand.

Twenty items can show a large change and not a small one. `AF-207` (#1716)
does the measuring, `blocked` until the twenty have merged, and the figures
go here whichever way it comes out.

*What follows is the entry as it stood, kept for its probes and its first
control.*

`backlog-item/SKILL.md` carries `effort: high`, and the fork is both the
longest-running context in the loop and its implementer, so effort costs more
there than anywhere else. The obvious experiment is to run an item at
`medium` and see whether the FAIL rounds rise. **It cannot be run by changing
that key**, because the key does not appear to do anything — the same finding
as `[D-32]`, one frontmatter key over.

Note that `backlog-loop/SKILL.md` has said all along that "the implementer's
effort is the session's", and names `CLAUDE_CODE_EFFORT_LEVEL` and
`effortLevel` as the way to set it. The `effort: high` line is what
contradicts it, and on the probe evidence it is the line that is wrong. The
probes cannot prove that much: if the key is live, the wrong document is the
other one.

**The two probes, as run**, each a throwaway `SKILL.md` written to
`.claude/skills/`, invoked, read and deleted. A probe wants a retry after it
is written: both were *Unknown skill* on the first invocation and registered a
minute later, which is `[D-32]`'s registration lag and not a result.

*Probe A — does the fork run at the effort its frontmatter names?*
`context: fork` with `effort: low`, invoked from a session running at `high`,
asked to report `mcp__ccd_session_mgmt__get_session` on `self` and to quote
anything in its own context stating a reasoning budget. It reported
`effort: "high"` and said nothing in its context stated a level at all.

*Probe B — is the key parsed?* The same shape with `effort: banana`, which is
not a valid level. It loaded and ran normally, with no error and no warning
about the value anywhere in its context or its invocation.

Probe B is consistent with the key being inert and **settles nothing on its
own**. This build ignores frontmatter it cannot use without saying a word, on
live keys as much as dead ones, which is precisely why
`tests/test_conventions.py` guards the spelling of `effort:` in an agent file
— "a misspelt key in an agent's frontmatter is ignored silently". Silence is
the expected observation either way.

So: **not proven**, to the same standard `[D-32]` sets. `get_session` reports
the session's metadata and a fork shares its id, so probe A cannot see a
sampling budget that was lowered without the metadata following it.

The probe that would settle it is behavioural, not metadata — probe A has
already shown the fork cannot read its own budget. Invoke the same fork twice
on one task that is heavy in reasoning and light in tools, identical but for
`effort:`, and compare the thinking tokens the Agent tool reports for each.
Run that before acting either way, in either direction.

So the line stays in the frontmatter rather than being deleted — if the key
turns out to be live, removing it would silently drop the fork's effort, which
is the change nobody has evidence for — and it is annotated where it sits.

**The baseline is recorded here so the real experiment has its control.** The
items in `.claude/loop/progress.log` whose review history the log holds in
full: `VD-26` FAIL then PASS, `VD-27` PASS,
`VD-25` FAIL then PASS, `AF-04` FAIL then FAIL then PASS, `AX-07` FAIL then
PASS, `AF-09` FAIL then PASS, `AF-15` PASS then PASS, `AF-16` PASS then FAIL
then PASS, `AF-17+VD-34` FAIL then PASS, `AF-23+VD-44+IX-31` PASS then PASS.
**Compare on a fixed denominator.** Of the ten first passes, **6 FAILed**; the
ten items took **8 FAIL rounds** between them. Those are the two figures a
later run is measured against, because each has a denominator that does not
move: ten items either way. The pooled 8 of 21 rounds — 38 % — is a remark,
not a control. A round exists only because an earlier round failed or passed
with findings, so that denominator is partly the numerator again, and a change
of confirmation policy alone would move it. The two populations differ anyway:
6 of 10 first passes FAILed, 2 of 11 confirmations did.

A round is a pass, whether it launched one reviewer or two, and it counts only
if it returned a verdict. `AF-15` spent one that did not, the fork having died
before recording it `[D-23]`; a later comparison must leave its equivalent out
the same way. `PM-39`, `AF-03` and `AF-10` are excluded: the log holds only
`progress.sh`'s own smoke-test lines for the first, no first pass for the
second, and the third was never run at all — "skipped: item is itself an open
maintainer decision".

**Two things about this control that a later run must hold or state.** The
session effort is written down nowhere: `progress.log` has no effort field, so
"high" is stated from the run and not read off a log, and a run meaning to
compare should record its own. And the instrument moved inside the baseline —
`[D-33]` dropped `frontend-reviewer` to medium on 2026-09-16, after nine of
these ten items and before `AF-23+VD-44+IX-31`. The front-end reviewer judged
most of these rounds, so a comparison either holds the reviewer configuration
fixed and says which it used, or compares only against post-`[D-33]` rounds.

Both remaining steps are `AF-37` (#352), which stays open: this entry records
what was probed, not a finished experiment. The one that would settle it is a
session started at `CLAUDE_CODE_EFFORT_LEVEL=medium` running several items,
compared against 6
first-pass FAILs in 10 and 8 FAIL rounds over 10 items — and run only after
the behavioural probe above says the effort is reaching the fork at all. One
item cannot tell 6 in 10 from 5 in 10, so it is several or it is nothing.

*2026-10-27:* the `model:` key, one key over again, **is** live in a fork,
established by per-model billing rather than by the fork's metadata
`[D-60]`. That does not carry over to `effort:`: the behavioural probe
above is still the one that would settle it.

### D-42 · The loop runs from the repository, not from an account — 2026-09-25
Until this the loop's manager was whichever interactive session typed
`/backlog-loop`, and two things that kept it going lived outside the
repository. The restart after a usage limit was a `CronCreate` task, which is
scoped to the session that made it — it is gone when that session ends and
does not exist in another account. And five rules the loop had learned by
failing were written only in one maintainer's Claude auto-memory, which no
other account reads: a fork re-filing a decided item as needing a decision,
three times, because the ruling was in a comment and the body still said
"To decide" (#384, #378, #138); a board position diagnosed as a tooling bug
and moved, when a person had dragged it (2026-09-21); auto mode refusing
`gh pr merge` as *Merge Without Review* on a green PR with no verdict comment
(#552, 2026-09-22); the maintainer's ruling of 2026-09-23 that the CI review
stays off and is not relabelled on; and the restart itself. A run in another
account would have met each of them again.

So the rules moved into `backlog-item/SKILL.md`, the restart moved into
`.claude/skills/backlog-loop/supervise.py`, a plain process — the one thing
that outlives a session hitting its limit — and the manager became an agent
definition, `.claude/agents/backlog-manager.md`, run as a session's main
thread (`claude --agent`) rather than a skill somebody has to type.
`make loop` runs it headless.

- **The manager carries no `tools:` and no `model:`.** The fork it invokes
  needs `Agent`, `Edit` and `Write`, and whether a forked skill inherits a
  main-thread agent's allowlist was not probed — the CLI available when this
  was written was not signed in. An allowlist could have taken the fork's
  reviewers away, which is the failure that costs most. A model named there
  becomes the session's, which is the one the fork implements on. Probe the
  first before adding either.
- **It reads the driver's procedure rather than restating it.** `backlog-loop`
  is `disable-model-invocation`, so a headless session cannot invoke it; the
  agent reads `backlog-loop/SKILL.md` and follows it, and says only where it
  differs — it schedules nothing, and its result leads with a contract line a
  script can read.
- **`supervise.py` runs with no MCP servers** (`--strict-mcp-config`) for
  `[D-18]`'s reason, and **only in auto mode**, with no setting to change it.
  Auto mode's refusal to merge an unreviewed PR is a control; refusing only
  `bypassPermissions` was not enough, since any other mode can meet an allow
  rule in the account's own settings that skips the refusal, and a supervisor
  that could switch a control off to keep going would be the loop weakening
  a control (found in review, #666). *Revised 2026-12-07 by `[D-70]`:* the
  command is a setting now, and any value of it takes the merge away from
  the run, so the default is still the only unattended merge and it is still
  auto mode.
- **What a headless session returns when a limit kills it was not probed**,
  for the same reason as the allowlist. The supervisor reads the interactive
  wording of 2026-09-13 and an epoch form; an error naming a limit with no
  readable reset waits thirty minutes, and one naming no limit ends the run.
  A session that meets a limit within five minutes of starting did no work,
  and those — not limits in general — are what its restart cap counts, each
  doubling the wait, so a long run is not ended by its ordinary resets and a
  late one is not retried every minute (both found in review, #666). Probe
  the headless form on the first real limit and correct `supervise.py` to it.

### D-70 · The supervisor starts one process per item, from a configured command — 2026-12-07 (`AF-116`, #1051)
Piece 2 of AF-114 (#1049): an agent is an adapter, configured and never
coded. `supervise.py` named Claude Code in its code — the CLI it looked for,
the flags it built, an MCP switch — and handed one manager session the whole
of an `until-paused` run. Now it runs `LOOP_AGENT_CMD`, a command line, once
per item, with the item's arguments as its last argument, and reads the
contract line from its output, JSON or plain. The old invocation is the
documented default value, `DEFAULT_AGENT_CMD`, and a test refuses any other
vendor name in the driver's code.

- **The supervisor repeats, not the agent.** A process is given `next` or an
  id, never `until-paused`, so the item's context is discarded at the process
  boundary for any agent — what `[D-16]` measured a fork for — and the
  default's manager no longer carries one item's stock-take into the next.
  The driver's two stops, two consecutive skips and three holds with no
  merge `[D-52]`, are counted in the supervisor for that reason; the
  interactive driver still counts its own. One item skipped twice counts as
  two here, where the driver's rule says different items: an agent that did
  not pass over its `--skip` would otherwise be restarted on it forever
  (found in review, #1524).
- **A run under `LOOP_AGENT_CMD` is not to merge.** `[D-42]` refused any
  setting of the permission mode, because auto mode refusing an unreviewed
  merge is a control. The command is such a setting, and nothing can see
  inside one, so `merge-step.py before` exits 6 whenever the variable is in
  its environment — set to anything, the default's own text included — or
  the marker `supervise.py` keeps in `.claude/loop/agent-cmd` for the length
  of the run is there, which reaches an agent whose tool shells do not
  inherit the variable (found in review, #1524). The fork stops at a
  reviewed, green PR for a person to merge, and its `STOP` ends the run, so
  `until-paused` under the command comes to one item. That is
  AF-114's "a non-Claude agent may run items only with a person merging",
  and with server-side enforcement declined (AF-115, #1050) it is the
  standing rule, not a stage. It is a procedural refusal, like the advisory
  review's (AF-117), not a harness one: an agent that ignores the procedure
  is not stopped by it, which is why the default stays the only unattended
  path.
- **`CLAUDE_BIN` and `LOOP_KEEP_MCP` left the supervisor.** Each was one
  agent's knob; the command now carries both. `loop_usage.py` still reads
  `CLAUDE_BIN` for its default reader, which `LOOP_USAGE_CMD` replaces
  (AF-118).

### D-43 · A ruling goes in the body; ranking is a person's command — 2026-09-25
Two of the rules `[D-42]` moved out of one account's memory had a cheaper
fix than a rule. A fork re-filed three decided items as needing a decision
(#384, #378, #138) because the ruling was a comment while the body still said
**To decide**, and `next.py` prints the body and not the comments. The
maintainer's first thought was a label saying the item was settled; a label
says *that* it was decided and not *what*, so a fork would still open the
comments to find out. `file.py decided` writes the ruling into the body
instead — a `**Decided (<date>):**` paragraph above the question, which
becomes `**Was to decide:**` — and removes the `decision` label, so one
command settles the item and the fork pays nothing extra to read it. The
comment is still posted, for the record.

Board order stays a person's (`[D-36]`, and the 2026-09-21 case in `[D-42]`).
What changed is that a person may now ask a session to rank: `file.py rank`
moves an item within its status, to the top, the bottom, or beside another
item, by `updateProjectV2ItemPosition`. A fork never calls it — choosing the
order and taking the first item are separate jobs, and the second must not
be able to do the first.

### D-44 · The CI review is removed — 2026-09-26
`.github/workflows/review.yml` ran `anthropics/claude-code-action` with a
credential from a second Claude account of the maintainer's. It was made
opt-in on 2026-09-16 `[D-28]`, disabled in the repository the same day, and on
2026-09-23 the maintainer ruled it stays off and is not to be deleted (#614).
On 2026-09-26 the maintainer asked for it to be removed altogether, which
reverses the "not deleted" half of that ruling.

What it was for is done elsewhere and was already the control: a fresh,
independent review from `.claude/agents/` before every merge, recorded by
`verdict.sh` `[D-40]`. What it left behind was cost with no return — a
credential on an account with no allowance, a label that started nothing, a
file of 300-odd lines that `CLAUDE.md` asked every change to leave alone, and
a rule telling the loop not to use it. It was never a required check on
`main`, so removing it changes no merge gate. The conformance reviewers it
ran are unchanged; the loop and a terminal still use them.

The workflow's history is in git and in its runs. The `ci-review` label and
the repository's Claude secrets are settings, not files, and go with the
maintainer's say-so rather than with this change.

### D-45 · The refresh lands by pull request, not by push — 2026-09-28
`refresh.yml` committed straight to `main` with `GITHUB_TOKEN`. Once the
repository went public, branch protection on `main` began to require
`ci.yml`'s four checks with admins included, and a push can't carry checks.
From 2026-09-22 every run built, verified and passed everything, and was then
refused at the push (GH006). The 2026-09-26 Azerbaijan Grand Prix sat in
F1DB, unpublished, behind it. (On 2026-09-27 a second fault surfaced as
well: tests with round 14 typed in, fixed in #690.)

The maintainer chose between two fixes on 2026-09-28. **Chosen:** the refresh
commits to one fixed branch, `refresh/f1db`, opens a pull request and enables
auto-merge, so it merges when the required checks pass and not before
(`.github/scripts/land-refresh.sh`). **Declined:** letting the workflow
bypass the protection. That would remove the gate from the one change that
arrives unattended.

What it costs. The pull request has to be opened with a GitHub App's token,
because GitHub starts no workflow from `GITHUB_TOKEN`'s pushes and the
required checks would never report. That token is one credential the
maintainer holds (`REFRESH_APP_ID`, `REFRESH_APP_PRIVATE_KEY`). The daily
heartbeat (`SD-25`) is now also a pull request, one a day. Repository
auto-merge is on for this purpose. It merges nothing a person could not, and
nothing before the checks pass.

The same change moved the schedule to every three hours. A gate job stops
every run except the day's first, a run started by hand, and runs within 72
hours of a session in the `sessions` table, so a race weekend is followed
without anyone editing a cron line (`.github/scripts/refresh_gate.py`).

### D-46 · Practice comes from F1DB, and its Friday drivers join the register — 2026-09-28
`LV-03` (#185) asked for each session of a weekend as soon as it has run. Three
sources were looked at, in the order the maintainer asked:

- **formula1.com's results pages.** FOM's site; `facts-only` under the
  condition of no substantial extraction, and a whole season's sessions is the
  nearest thing to extracting FOM's results database. Not used.
- **The FIA's classification PDFs.** Read on 2026-09-28 (Baku FP1, qualifying
  and race; Australia FP1; the Dutch sprint and sprint qualifying). The FIA
  supplies only the covering sheet: every classification page is "© 2026
  Formula One World Championship Limited" with a notice that no part may be
  reproduced or stored without permission, press within 90 days excepted. The
  same owner as formula1.com, stated more plainly. Not used, and the copies
  read were deleted.
- **F1DB.** Publishes every practice session from 1986 and sprint qualifying
  from 2023 under CC BY 4.0, in the repository the refresh already clones, and
  had Baku FP1 in it under six hours after the session began. Used.

The practice sheets name 53 drivers who never started a race. The maintainer
ruled the same day that they go in the register and are shown as never having
started. They are admitted from an authored list (`F1DB_PRACTICE_DRIVERS`),
one reviewed line each, because "nothing is created from a bulk feed" is the
register's rule; `drivers.practice_only` is derived from the tables rather
than stamped on the list, so it also marks Susie Wolff, in the register since
before; and every figure the site labels "drivers" counts those who entered a race.

What this rests on, and is the maintainer's to confirm: F1DB's practice sheets
are almost certainly compiled from the same FOM classifications the two
declined sources publish. Taking them through F1DB relies on the reading the
`qualifying` table already rests on — that F1DB's provenance is F1DB's to
represent, and is represented by its licence (`COMMERCIAL-READINESS.md`) —
and this takes F1DB-carried session classifications from about 27,000 rows
to about 69,000. The licence review of #185 passed the diff and asked that
this be read once by a person rather than assumed.

Cost: 31% on the compressed database the site sends (4.97 MB to 6.53 MB).

*2026-09-29.* The warm-up (1984-2003) and pre-qualifying (1977-1992) joined
`practice` as two more sessions, from the same F1DB files, as the maintainer
asked when the gaps were listed. `practice_only` now also requires no
qualifying row. Not for the drivers who went no further than pre-qualifying,
as first written: `race_entries` holds their DNPQ rows, which already keep
them out, and the flagged set is the same 54 either way (review of #714). It
is for a driver on a debut weekend caught between qualifying and the race,
with a qualifying row and no race entry yet, who is not a Friday driver.

The reliance above was confirmed by the maintainer on 2026-09-28, in the
session that merged #707. With these two sessions it covers about 77,000
F1DB-carried session rows - qualifying from 1950, sprint qualifying from
2023, and practice, warm-up and pre-qualifying from 1977 - under the same
CC BY 4.0 licence.

### D-47 · The site serves f1.db.gz, and the raw file is the repository's — 2026-09-28
Cloudflare Workers will not host a single static file over 25 MiB
(26,214,400 bytes), and a deploy carrying one fails whole. The site staged
the raw `f1.db` beside `f1.db.gz` as a fallback for a browser without
`DecompressionStream`; it was 23.8 MB, and `LV-03` (#707) took it to 30.6 MB.
Every check in CI was green, #707 merged, and the Cloudflare build failed —
nothing new could deploy, refreshes included, while the site kept serving the
last good build. Nothing in the repository knew the limit.

The maintainer chose, the same day, to stop hosting the raw file rather than
to trim practice to recent seasons or revert. So: `prepare-assets.js` stages
`f1.db.gz` only; the loader tells a browser without `DecompressionStream` —
none since early 2023 — what it lacks instead of fetching a fallback; the
data and SQL pages offer `f1.db.gz` with one `gunzip`, and the uncompressed
file from the repository (`RAW_DATABASE_URL`), which is the committed copy
`main` deploys from. The workflows' `cmp` of `dist/f1.db` becomes the
existing proof that `dist/f1.db.gz` decompresses to the built database — now
in `refresh.yml` too — and a new check that no file in `dist` exceeds 25 MiB,
which is the check that would have stopped #707.

The limit binds `f1.db.gz` too, at about four times today's 6.5 MB.

### D-48 · The API is static JSON, written at build time — 2026-09-29
The maintainer asked for API access on 2026-09-28, alongside D-47, and chose
static JSON over a live endpoint. `web/scripts/api.mjs` runs last in
`npm run build` and writes `/api/v1/…` beside the pages from the same
`f1.db`: an index, a list and one file each for drivers, constructors,
circuits and seasons, and one file per race weekend carrying every session's
sheet. Every file carries the licence, the version and the database's
SHA-256, because a file is read far from the page that explains it.

Why not a live endpoint: every query on this site runs in the reader's
browser, and there is no server. One would be a running service with a cost,
a rate limit and an abuse problem, for data that moves a few times a week.
Files cannot disagree with the pages, because they are written from the same
database in the same build.

What it costs: about 2,400 files and 84 MB per deploy. Cloudflare allows
20,000 files per deployment, and the workflows now check that number beside
the 25 MiB per-file limit of D-47. The rows are `SELECT *`, so a column added
to a table arrives without an edit — and a column removed disappears from the
API without one, which is why the path is versioned.

### D-56 · A refresh holds back one race's failing rows and publishes the rest — 2026-10-14 (`AF-90`, #969)
One failed check in `verify.py` blocked the whole refresh. From 2026-10-11 to
2026-10-14 Singapore 2026's race result, sprint result and standings passed
every check and still went unpublished, because one row of its sprint
qualifying sheet failed one (#965, fixed by `AF-88`, #967). Each new race
can meet an edge case the checks have not seen, so this would recur, and
every recurrence held back the whole race.

Changing what the gate does is a maintainer's decision. The maintainer
ruled on #969, 2026-10-14: hold back only failures attributable exactly to
one race's newly fetched rows in one table, with a `known_gaps` row and the
alarm left open; any failure that cannot be so attributed still fails the
whole run.

**How the attribution is made.** By experiment, not by reading failure
messages. `tools/refresh_hold.py` builds and verifies the refresh as
fetched. When that fails, each race the fetch added rows to in one of the
per-race files, without changing or removing a row the commit held, is a
candidate. Each is tried alone: its new rows left out, the hold written to
`harvest/held.txt`, the build and every check run again. Exactly one
candidate passing is the hold. None passing means the failure is not one
race's rows. More than one passing means it is not attributable to any one
of them. Either way the run fails whole. More than twelve candidates are
not tried: that is a backfill, not a race weekend, and each try is a full
build.

Reading the failure lines was the option the item named first: "the first
version may cover only the checks that already name a race in their
failure line". It was not taken. A failure line that names a race says
where the check looked, not what caused the failure, and the build's own
refusals - the standings arithmetic, for one - are not lines of
`verify.py` at all. The experiment needs neither. Whatever lands has passed
the full suite against the database that goes out.

**What the checks allow, and nothing more.** The checks that ask for a row
of a held file at every completed race - qualifying's, and the fastest-lap
credit's two - pass over a race named in `held.txt` for that file. Without that, a held qualifying sheet would fail its own hold.
`verify.py` rebuilds each hold's `known_gaps` row from its line and
compares it whole. It also refuses a hold outside the season being run and
the one after it, whose opening weekend comes before any race of it is
classified.
`data/harvest.py` refuses more than one line, a file outside `HOLDABLE`,
and a line without its row count or its reason.

**A row that is removed, not closed.** `known_gaps` rows are never deleted.
A hold is the exception. It is not a fact nobody holds; it records rows on
their way. It is appended after the written rows, keyed
`held-<year>-<round>-<file>`, and goes when the hold does. Ids in
`known_gaps` were already declared unstable, and the key is what a reader
cites.

**Why a hold does not open a pull request every three hours.** Every
refresh that rebuilds starts by emptying `held.txt`, so the held rows are
tried again each run. When they still fail and nothing else moved, the
harvest ends as the commit had it. The tool then puts back everything the
build rewrote except the check date, and the run lands as a quiet morning.

**What a hold records as failed.** The names of the checks `verify.py`
failed, or that `build.py` refused the harvest, in a fixed phrase. A
refusal message can quote harvest values. The hold's text is `known_gaps`
prose, granted as the project's own writing (PM-47), so it never quotes
one (licence and security review of #997). The run's log keeps it.

**The alarm.** `refresh_hold.py` passes the hold to the `report` job, and a
run that held rows keeps the `refresh-failing` issue open. That issue
closes on the first run that lands with nothing held back.
