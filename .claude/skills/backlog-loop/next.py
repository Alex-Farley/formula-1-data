#!/usr/bin/env python3
"""
Print the next item of the queue, or one named item, and nothing else.

    python3 .claude/skills/backlog-loop/next.py               # first open item, queue order
    python3 .claude/skills/backlog-loop/next.py PD-02         # that item, wherever it sits
    python3 .claude/skills/backlog-loop/next.py PD-02 VD-26   # several items in full, for a group
    python3 .claude/skills/backlog-loop/next.py --group       # the next item, and what could ride with it
    python3 .claude/skills/backlog-loop/next.py --group AF-09 # a named item, and what could ride with it
    python3 .claude/skills/backlog-loop/next.py --list Now    # one line per open item in a status
    python3 .claude/skills/backlog-loop/next.py --next-id PD  # the next unused number for a prefix
    python3 .claude/skills/backlog-loop/next.py --skip AF-03,VD-26   # the next item after those
    python3 .claude/skills/backlog-loop/next.py --group --max-size S # the next item no larger than S
    python3 .claude/skills/backlog-loop/next.py --group --large-first # an M or L in Now or Next first
    python3 .claude/skills/backlog-loop/next.py --alarm       # the refresh alarm the reserve may go on, if any
    python3 .claude/skills/backlog-loop/next.py --large-waiting  # the M or L the week is saved for, if any
    python3 .claude/skills/backlog-loop/next.py --implementer # sonnet <ID>, or opus: who implements the next item

The queue is GitHub Issues on Alex-Farley/formula-1-data, ranked on the Lap
Ledger project (users/Alex-Farley/projects/1). Since 2026-09-13; before that
it was docs/BACKLOG.md, and this script read that file. What it reads now:

- the project's *Status* field: *Now* before *Next* before *Someday*, and
  within a status the board's own order, top to bottom, which is what a
  person drags. *In progress* is a fork's or a person's open worktree and is
  never returned as next; *Done* is closed.
- the issue's labels: `decision` is a person's, printed as a reminder and
  never returned as next; `blocked` is an ordinary blocker a fork recorded
  (the comment says what) and is passed over, as `--skip` passes over ids
  the driver names.
- the issue's *blocked by* relationships, GitHub's own issue dependencies:
  an item blocked by an issue that is still open waits, is never returned as
  next and never proposed as a companion, and is flagged `[waits]` in
  `--list`. `file.py blocked-by` records one. It is how the items that build
  on an item held for a person's decision stay out of the next fork's hands
  without a label anyone must remember to take off: the dependency lifts on
  its own when the item it waits on closes `AF-85` `[D-52]`.
- a `source: visual design` item's body: one with no line opening
  `**Approved design:**` is passed over as `decision` is, is never proposed
  as a companion or a tidy item, and is flagged `[design]` in `--list`. The
  maintainer's rule is that a design is seen and approved as a mockup before
  it is built, and four of the seven forks that ended `DECIDE` up to
  2026-11-30 were visual design items (AF-189). The line names the approved review
  page or mockup, and a person writes it - for a fix that changes nothing a
  reader sees, it says so; a fork never does. Reading it needs the bodies of
  the visual design items alone, which a call that prints no body asks for in
  one small read of its own, and only while one is open.
- open issues only. A closed issue stays on the board as *Done*. An open
  issue with no Status (filed in the web UI and auto-added) or with *Done*
  while still open is not lost: it is listed under every item as
  *unplaced*, `--list unplaced` prints them, and `next.py <ID>` finds it.
- one exception to that: refresh.yml's alarm issues, labelled
  `refresh-failing` or `results-late`. The workflow opens one as an item -
  an id, its labels, assigned - but cannot write a user-owned board, and the
  project's automation adds it with no status. So an open alarm with no
  Status, or not on the board at all, is read as *Now* and put first in it,
  above everything a person placed there, so the next fork takes it: fresh
  data comes first, and a failing refresh is fixed by the loop or the
  maintainer (ruled on #970 `AF-111`, which reverses `[D-36]` for alarms
  alone). An open alarm whose status is *Now* heads *Now* too, whoever set
  it: the loop writes *Now* on one after a fix merges and when it puts a
  status back, and cannot be told from a person by the board, so dragging
  an alarm down inside *Now* does not hold (decided 2026-10-15 `AF-112`).
  To push one down, give it *Next* or *Someday*; those, and *In progress*,
  are obeyed and keep their board place `AF-89`.
- and security.yml's issues, which reach the board the same way, labelled
  by severity. One with no Status, or not on the board, is read by its
  label: `security: high` as *Now*, under the alarms and above everything
  a person placed there; `security: medium` as *Next* and `security: low`
  as *Someday*, at their foot. The highest label it carries decides. Once
  it has a status, the status is obeyed (ruled on #1064 `AF-121`). Only an
  issue security.yml opened, carrying `source: security`, is read so: the
  repository is public, and a stranger's issue is placed by nobody's label.

`--group` prints a second block under the item: the open items, **of any
size**, in the item's own status or the next one down, that share a file
path, a route or a cross-reference with it, best score first. It **proposes;
it never groups.** A companion earns its place only by being cheaper because
it rides with the head - the same file, the same query, the same component,
the same test - and the pull request says why each one is there. Two items
that share nothing but a `source:` label are not a theme, and the score
cannot reach the threshold on that alone. Size is printed beside each
candidate and gates nothing: what is linked to the head rides with it
whatever it is sized, so the file gets opened once and the queue reduces
instead of returning to it item by item (decided 2026-09-14 by the
maintainer, replacing an S-only rule and a per-pace count). A path or route
that more than four open items name counts for less the more of them there
are, so one file that more than twelve name never proposes a pair by itself,
and the count is printed beside it `AF-38` `[D-71]`.

When the head is labelled `size: XS`, `--group` prints a third block: the
tidy batch, the next `XS` items in queue order from the head's status or the
one below, up to five with the head. Those ride whether or not they are
linked - one review for several changes of about thirty lines each, every
gate unchanged - and the fork reads each body and drops any that has
outgrown the size (decided 2026-10-14 by the maintainer, beside the rule
above and not in place of it) `AF-107` `[D-54]`.

Why a script and not `gh issue list`: the ranking lives on the board, not in
the issue list, and reading it is two `gh` calls and a join. The output is
one item - title, labels, body, the open decisions - for a few hundred
tokens, which is what the fork should read before it opens anything.

`--max-size S` passes over every item larger than the size named - and an
unsized `?`, which may be anything - as the head, as a companion and in a
tidy batch alike. The driver passes it when the usage check (loop_usage.py)
finds too little of the 5-hour window left for a large item but enough for a
small one, or too little of the week's headroom - `S` or `XS`, or `M` to
keep an L out (AF-162); it is pacing, not grouping, so for that one fork it overrides
D-20's "whatever is linked rides". An item named on the command line is
printed whatever its size, since it has already been chosen; only what
next.py chooses is capped `AF-108` `[D-55]`. When the head a cap leaves is
in *Someday*, no item at or under the cap in *Now* or *Next* being free
to take, a line under the item says so, for the fork's progress line: a gap filled
from the foot of the queue is a fact about the queue a person should see
(AF-162).

`--large-first` gives an M or L item the first claim on the window, for the
usage check (loop_usage.py) to pass on a GO with the week read: the head is
the highest-ranked M or L in *Now*, then *Next*, ahead of any XS or S
ranked above it, and with neither holding one, the queue's own next item.
It is a reading of the queue's order and not a rank: an alarm, a security
alert or an LV item is never passed over for an M - the walk stops at the
first of them, as at the first M or L - and within the sizes taken, the
board's order stands. Beside `--max-size M`, an L is passed over as any cap
passes over what it does not allow. Agreed with the maintainer on
2026-11-09, so that the M and L items are picked up alongside the XS and S
items that fill the gaps (AF-162) `[D-55]`.

`--alarm` is for the usage check alone (loop_usage.py), which asks it only
while the race-weekend reserve is what holds the loop back. It prints the id
of the one item that reserve may be spent on, or exits 1 when there is none:
an open alarm at *In progress* with a `claude/` pull request open on it
(`Refs #n`), printed as `<ID> #<PR>` for the fork that lands it; else one at
*In progress* with a `claude/<id>-` branch and no pull request yet - a fork
stopped before it opened one, whose worktree the next fork finishes; else the
queue's head, when the head is an alarm and no refresh.yml run is queued or
running - a fix for it merged and the run that proves it under way is waited
for, not worked again. The head is the queue's own: an alarm a person moved
to *Next* or *Someday* is printed only when nothing eligible is above it,
which is when next.py would choose it anyway `AF-130` `[D-55]`.

`--large-waiting` is for the usage check alone (loop_usage.py), which asks
it when the week's headroom covers less than an L. It prints `<ID> <size>`
for the item `--large-first` would take when that item is an M or L, and
exits 1 when it is not - an XS, S or unsized item, an alarm, a security
alert or an LV item, or nothing at all. The check then saves the week's headroom for it
rather than spending it on smaller items, which until AF-164 could keep an
M or L waiting for good: every S that filled the gap took the points the
pace had just added (agreed with the maintainer on 2026-11-10). It takes
`--skip` as the other modes do; the check passes none.

`--implementer` is for the driver alone, which runs it before a fork at
`balanced` or `thorough` and is given the same `--skip`, `--max-size` and
`--large-first` the fork would be, so that it reads the item the fork will
take. It prints `sonnet <ID> - <why>` when the item the fork would
take may be implemented on Sonnet under the AF-144 trial, and `opus - <why>`
otherwise; implementer.py holds the rule (D-60). Anything else - an error,
an exit other than 0 - is the ordinary Opus fork.

`--next-id PD` reads every issue, open and closed, and prints the first
number after the highest `PD-n` in use, so a new finding continues the
critique's own sequence and no id is reused (`file.py` calls this). It
reserves nothing, so two writers can still be given one number: `file.py new`
checks for that once its issue exists, and any run that prints an item warns,
in its footer, of an id two open issues on the board carry `AF-87`.

Exit 0 with the item on stdout; 1 when there is no open item (or the named
one is not open), with the reason on stderr; 2 when `gh` fails; 3 when
GitHub refused the call in a way a second attempt cannot improve on - the
secondary rate limiter above all, which extends while calls keep arriving,
so a 3 is a stop and never something to poll through `[D-27]`.
"""
import json
import os
import re
import subprocess
import sys
from collections import Counter
from fractions import Fraction

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # behind the stdlib
import gh_preflight  # noqa: E402  (a sibling script, not an installed package)
import implementer  # noqa: E402
import loop_cache  # noqa: E402

REPO = "Alex-Farley/formula-1-data"
OWNER = "Alex-Farley"
PROJECT = "1"
QUEUE = ("Now", "Next", "Someday")
# How stale the queue may be for a call that already names its items. Picking
# the next item never reads the cache - see loop_cache's docstring.
CACHE_TTL = 120
ID = re.compile(r"^([A-Z]{2}-[0-9Ø]+): ")
# refresh_alarm.py's two labels. An open issue carrying one is in the queue
# at the top of *Now* until a person moves it out of *Now* - see the
# docstring.
ALARMS = frozenset({"refresh-failing", "results-late"})
# security_alarm.py's severity labels, highest first, and the status an
# issue carrying one is read as while it has none - see the docstring.
SEVERITY = (("security: high", "Now"), ("security: medium", "Next"),
            ("security: low", "Someday"))
# Only an issue security.yml opened is placed by one: it carries this label,
# and its author is the workflow's token, which `gh issue list --json author`
# names `app/github-actions` (the REST API, `github-actions[bot]`).
SECURITY_SOURCE = "source: security"
# A visual design item is the loop's to take only once a person has approved
# its design, which its body says on a line of its own (AF-189). The bold is
# optional, as `To decide:` is to file.py, and the line must name something.
DESIGN_SOURCE = "source: visual design"
APPROVED_DESIGN = re.compile(r"^(?:\*\*Approved design:\*\*|Approved design:)[ \t]*\S", re.M)
SECURITY_AUTHORS = frozenset({"app/github-actions", "github-actions[bot]"})
# The three signals a group is proposed on, read out of a title and body.
# A path or a route is a claim about where the work lands; a cross-reference
# is one item's author saying the two belong together. Nothing else scores
# enough to list a candidate on its own.
# The extensions this project keeps as files. A "/name.ext" is a filename
# when ext is one of these and a served path when it is not: /f1.db is the
# database, /build-status.txt is an address AGENTS.md tells a reader to open.
SOURCE_EXT = "py|js|mjs|jsx|ts|tsx|css|json|sql|md|sh|yml|yaml|html|db"
PATH = re.compile(rf"(?:[\w.-]+/)*[\w.-]+\.(?:{SOURCE_EXT})\b")
# The lookbehind keeps the tail of a path out - the "/drivers" inside
# web/src/pages/drivers.jsx is preceded by a word character - and must not
# exclude a backtick: every route in this queue is written `/drivers`, and
# excluding it made the whole route signal dead text (found in review). The
# lookbehind's "." stops "./f1 gaps". Any extension is matched rather than
# excluded, so the route is captured whole and `signals` decides by what the
# extension is: "/f1.db" is a filename and goes, "/build-status.txt" is an
# address and stays. Dropping every extension lost the second (found in
# review); trimming instead of dropping would have turned "/f1.db" into the
# pseudo-route "/f1", walking the queue's noisiest token past a noise counter
# that cannot see it under that spelling. A route at the end of a sentence -
# "shown on /drivers." - keeps no full stop, because an extension needs a
# character after the dot.
# The extension is matched case-insensitively and up to eight characters so
# that "/f1.DB" and "/f1.database" are captured whole. Matching only four
# lowercase characters left both of them yielding the pseudo-route "/f1".
# This narrows that class rather than closing it: the group is optional, so
# "/f1.databases" and a bare "/f1." still fall back to "/f1". Those are
# affinity noise in a proposal rather than a wrong answer, and the spellings
# that actually occur are covered.
ROUTE = re.compile(r"(?<![\w/.])/[a-z][a-z0-9-]*(?:/[a-z0-9:<>-]+)*(?:\.(?i:[a-z0-9]{1,8})\b)?")
IS_FILE = re.compile(rf"\.(?:{SOURCE_EXT})$", re.I)
IDREF = re.compile(r"\b[A-Z]{2}-[0-9]+\b")
# There is no cap on how many candidates are listed. The group is what is
# linked to the head, so a cap would hide exactly the item it exists to
# take; the falling weight below is what stops a hot file proposing a crowd.
THRESHOLD = 3        # below this a candidate is not worth a fork's attention
TIDY = 5             # items in a tidy batch, the head among them `[D-54]`
SIZES = ("XS", "S", "M", "L")  # smallest first; `?` is none of them
NOISE = 4            # see below
# The most open items a path or a route may be named by and still score whole.
# Past it the score falls as NOISE over the count - half at 8 items, an eighth
# at 32 - so a hot file counts for a little rather than for nothing `[D-71]`.
# It was a cliff until AF-38, on the reasoning that a file is named by the few
# items about it however long the queue grows. Once `AF-36` had the bodies say
# where the work lands that was false: build.py was named by 46 items and
# prerender.js by 27 on 2026-09-16 `[D-34]`, and verify.py by 34 of 112 on
# 2026-12-29. What the falling weight keeps is the bound the cliff existed
# for. One hot source file, worth 12 over its count, reaches THRESHOLD alone
# at 4 items, as it always did; with one of the two one-point hints (same
# source, ranked beside) at 6; with both at 12; past 12 it never does without
# another file, route or cross-reference beside it. Raising NOISE itself is
# measured and rejected `[D-34]`, and so are a cliff at a share of the queue
# and a slower fall `[D-71]`.


def die(said):
    """Exit 2 - "gh could not answer" - with a reason.

    Not the bare `sys.exit("...")` this was written with, which exits **1**,
    and 1 is the code the docstring reserves for "there is no open item": a
    board that could not be read would have been indistinguishable from a
    queue that is finished. Found in review, and it is the same distinction
    `run()` draws two functions above."""
    sys.stderr.write(f"{said}\n")
    sys.exit(2)


def run(*args):
    """`gh`, returning stdout as text. The one failure path every read shares.

    A refusal the secondary limiter is making exits 3 and says so. Nothing
    here ever retried one, but "gh failed" reads as something to try again,
    and trying again is precisely what extends the block `[D-27]`; the
    caller of a script cannot act on a distinction the script does not
    draw."""
    try:
        r = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    except FileNotFoundError:
        # A web session has no gh at all. The bare traceback this used to
        # raise named the binary and nothing else.
        sys.stderr.write(gh_preflight.note(gh_preflight.MISSING))
        sys.exit(2)
    if r.returncode:
        # gh's own message first, always: `unauthenticated()` cannot tell a
        # rejected token from an API it could not reach, so a secondary rate
        # limit would otherwise be answered with "go and fetch a new PAT".
        sys.stderr.write(r.stderr)
        if gh_preflight.LIMITER.search(r.stderr):
            # Asked before `unauthenticated()`, which spends another call on
            # a limiter that counts it and would answer "no credential"
            # whatever the truth is - it cannot tell a rejected token from an
            # API it could not reach, and says so.
            #
            # The limiter alone, not the whole of `DO_NOT_RETRY`: an
            # authorisation refusal is also not worth retrying, but it does
            # not clear on its own, so it belongs on the path below that
            # names the credential rather than on the one that says wait.
            sys.stderr.write(gh_preflight.limit_note())
            sys.exit(3)
        if gh_preflight.unauthenticated():
            sys.stderr.write(gh_preflight.note(gh_preflight.UNAUTH))
        sys.exit(2)
    return r.stdout


def gh(*args):
    return json.loads(run(*args))


# Number, status and how many open issues block it, and nothing else.
# `fieldValueByName` is the whole reason this is written out rather than left
# to `gh project item-list`. The blocker count is the scalar summary, not the
# `blockedBy` connection: a nested connection under every one of the board's
# items is the expensive kind of read `[D-27]`, and whether an item waits is
# all `next.py` asks of it `AF-85`.
# `$ids` adds the project's id and each item's, which only `file.py rank`
# needs: it places items from this one read instead of three `AF-81`, and
# every other reader goes on asking for exactly what it did before.
BOARD_QUERY = """
query($owner: String!, $number: Int!, $endCursor: String, $ids: Boolean = false) {
  user(login: $owner) {
    projectV2(number: $number) {
      id @include(if: $ids)
      items(first: 100, after: $endCursor) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id @include(if: $ids)
          content { __typename ... on Issue { number issueDependenciesSummary { blockedBy } } }
          fieldValueByName(name: "Status") {
            ... on ProjectV2ItemFieldSingleSelectValue { name }
          }
        }
      }
    }
  }
}
"""


def board_rows():
    """[(issue number, status, open blockers)], in the board's own order, top
    to bottom. `board_items()` is the read; this is the shape every reader but
    `file.py rank` wants."""
    return [(number, status, waits) for number, status, _, waits in board_items()[1]]


def board_items(ids=False):
    """(project id, [(issue number, status, item id, open blockers)]), the
    items in the board's own order. Both ids are None unless `ids` asks for them, and with
    `ids` a missing one stops the read rather than reaching a mutation.

    `gh project item-list --format json` has no field selection: it returns
    every field of every item, each issue's body included, and this read used
    two of them. Measured 2026-09-21 against the live 273-item board: 468 KB
    in 6.5 s, against 23 KB in 3.4 s for the query above - the same three
    pages, and numbers, order and statuses identical item for item.

    Time is the point rather than bytes. GitHub's secondary limiter counts
    processing time as well as calls, a ProjectsV2 item-list is the expensive
    kind, and every fork runs this once before it can choose anything: the
    fourteen-item session that tripped the limiter spent about a minute and a
    half of board time here on the old query alone `[D-27]`.

    Not cached, ever, and not a candidate to be: this is the read that tells
    a fork which items are already taken `[D-27]`, and a stale answer is how
    two forks take the same one. Cheaper, not remembered.

    `--paginate` concatenates one JSON document per page, so the reply is
    decoded as a stream and not parsed whole."""
    raw = run("api", "graphql", "--paginate", "-F", f"owner={OWNER}",
              "-F", f"number={PROJECT}", "-F", f"ids={'true' if ids else 'false'}",
              "-f", f"query={BOARD_QUERY}")
    rows, decoder, at, pages, project_id = [], json.JSONDecoder(), 0, 0, None
    while at < len(raw):
        while at < len(raw) and raw[at].isspace():
            at += 1
        if at >= len(raw):
            break
        page, at = decoder.raw_decode(raw, at)
        pages += 1
        if page.get("errors"):
            # GraphQL answers 200 with errors beside a partial `data`, and
            # `gh` does not always exit non-zero on it. A board missing its
            # tail is indistinguishable from a complete one in the output,
            # which is the failure gh_preflight refuses by name: a traceback
            # is honest, a plausible wrong answer is not.
            die(f"the board read returned errors: {json.dumps(page['errors'])}")
        project = ((page.get("data") or {}).get("user") or {}).get("projectV2")
        if project is None:
            die(f"no ProjectsV2 number {PROJECT} for user {OWNER}")
        project_id = project_id or project.get("id")
        for node in project["items"]["nodes"]:
            content = node.get("content") or {}
            # A draft item or a pull request is on the board and is not an
            # item of the queue, the way `content.type != "Issue"` filtered.
            if content.get("__typename") != "Issue":
                continue
            rows.append((content["number"],
                         (node.get("fieldValueByName") or {}).get("name") or "",
                         node.get("id"),
                         ((content.get("issueDependenciesSummary") or {}).get("blockedBy") or 0)))
    if not pages:
        # gh exited 0 and said nothing. Every other way this read can come up
        # short raises or exits; this one would return an empty board, and an
        # empty board is not an error anywhere downstream - `main()` reports
        # it as "no open item", which is how the queue says it is finished.
        # The shortest short board is the one that has to be loudest (found
        # in review).
        die("the board read returned nothing; gh exited 0 with empty output")
    if ids and (not project_id or any(not item for _, _, item, _ in rows)):
        # A write against a missing id is a write against nothing, or worse,
        # a `null` afterId - which GitHub reads as "the top of the board".
        die("the board read asked for ids and came back without some of them")
    return project_id, rows


def one_body(number):
    """One issue's body, read on its own.

    A bare `next.py` prints one item out of the ~175 open, and asking the
    list read for every body in order to print one is three quarters of that
    read's payload. A call that names items asks in bulk instead: it prints
    several, and it may be reading the snapshot `--group` has just left."""
    return gh("issue", "view", str(number), "--repo", REPO, "--json", "body")["body"] or ""


def load(allow_cache=False, bodies=False):
    """Open issues in board order: [(status, number, ident, title, labels, body, url)].

    Two GraphQL reads, both paginated at a hundred: the board, for number and
    status only (`board_rows`), and the open issues. A read without bodies
    adds a third, `design_bodies`, while a visual design item is open: the
    bodies of those items alone, which say whether one may be taken (AF-189).

    `bodies` asks the issue read for the bodies too. They are three quarters
    of its payload and are wanted only by a call that will print one or score
    a group on one, so `--list`, which prints none, and a bare choosing call,
    which prints exactly one and reads that one on its own, no longer pay for
    every body in the queue to answer with none or with one.

    `allow_cache` is passed only by a call that names the items it wants,
    never by one choosing the next item. A payload cached without bodies is a
    miss for a call that needs them, so no call can print a body as blank
    because an earlier, cheaper one did not fetch it."""
    if allow_cache:
        hit = loop_cache.read("queue", CACHE_TTL)
        if (isinstance(hit, dict) and {"ranked", "in_progress", "unplaced"} <= hit.keys()
                and (hit.get("bodies") or not bodies)):
            return hit["ranked"], hit["in_progress"], hit["unplaced"]
    fields = "number,title,labels,url,author" + (",body" if bodies else "")
    board = board_rows()
    open_issues = {i["number"]: i for i in gh("issue", "list", "--repo", REPO, "--state", "open",
                                              "--limit", "1000", "--json", fields)}
    if not bodies:
        design_bodies(open_issues)
    rows = queue_rows(board, open_issues)
    ranked = [r for s in QUEUE for r in rows if r["status"] == s]
    in_progress = [r for r in rows if r["status"] == "In progress"]
    # Open, on the board, and in no queue status: no Status at all, or Done
    # while still open. Never silently dropped - the loop's rule is that an
    # item goes missing only by a person's hand.
    unplaced = [r for r in rows if r["status"] not in QUEUE + ("In progress",)]
    loop_cache.write("queue", {"ranked": ranked, "in_progress": in_progress,
                               "unplaced": unplaced, "bodies": bodies})
    return ranked, in_progress, unplaced


def design_bodies(open_issues):
    """Fill in the bodies of the open visual design items, in place, for a
    read that fetched no bodies: whether one may be taken is a line in its
    body (AF-189). One read filtered by the label, and none at all while no
    open item carries it. Only an issue already read as open and carrying the
    label is given a body, so the answer cannot reach any other row."""
    wanted = {n for n, i in open_issues.items()
              if DESIGN_SOURCE in {lb["name"] for lb in i["labels"]} and "body" not in i}
    if not wanted:
        return
    for i in gh("issue", "list", "--repo", REPO, "--state", "open", "--label", DESIGN_SOURCE,
                "--limit", "1000", "--json", "number,body"):
        if i.get("number") in wanted:
            open_issues[i["number"]]["body"] = i.get("body") or ""


def needs_design(labels, body):
    """Whether an item is a visual design item no person has yet approved a
    design for: `source: visual design`, and no `**Approved design:**` line."""
    return DESIGN_SOURCE in labels and not APPROVED_DESIGN.search(body or "")


def queue_rows(board, open_issues):
    """The open issues as rows, in board order: `board` is board_rows(),
    `open_issues` {number: the issue list's issue}.

    The one exception to board order: an alarm with no status or with *Now*,
    and one the board does not hold, is given *Now* and put ahead of every
    other row, so it heads *Now* whoever set it - those on the board in
    board order, then those off it by number. An alarm at any other status
    is an ordinary row `AF-89` `AF-111` `AF-112`.

    A security issue with no status, or off the board, is read by its
    highest severity label: `security: high` heads *Now* under the alarms,
    medium and low go to the foot of *Next* and *Someday* - if security.yml
    opened it: `source: security`, and the workflow's token its author.
    With a status, or by anyone else, it is an ordinary row `AF-121`."""
    def alarm(issue):
        return bool(ALARMS & {lb["name"] for lb in issue["labels"]})

    def severity(issue):
        names = {lb["name"] for lb in issue["labels"]}
        author = (issue.get("author") or {}).get("login")
        if SECURITY_SOURCE not in names or author not in SECURITY_AUTHORS:
            return None
        return next((status for label, status in SEVERITY if label in names), None)

    def row(n, status, waits, issue):
        m = ID.match(issue["title"])
        labels = sorted(lb["name"] for lb in issue["labels"])
        return dict(status=status, number=n, ident=m.group(1) if m else f"#{n}",
                    title=issue["title"], labels=labels,
                    body=issue.get("body") or "", url=issue["url"], waits=waits or 0,
                    design=needs_design(labels, issue.get("body")))
    first, urgent, rows, last, placed = [], [], [], [], set()
    for n, status, *waits in board:
        issue = open_issues.get(n)
        if issue is None:
            continue
        placed.add(n)
        waiting = waits[0] if waits else 0
        if status in ("", None, "Now") and alarm(issue):
            first.append(row(n, "Now", waiting, issue))
        elif status in ("", None) and severity(issue):
            read = severity(issue)
            (urgent if read == "Now" else last).append(row(n, read, waiting, issue))
        else:
            rows.append(row(n, status, waiting, issue))
    for n, issue in sorted(open_issues.items()):
        if n in placed:
            continue
        if alarm(issue):
            first.append(row(n, "Now", 0, issue))
        elif severity(issue):
            read = severity(issue)
            (urgent if read == "Now" else last).append(row(n, read, 0, issue))
    return first + urgent + rows + last


def show(row):
    print(f"## {row['status'] or 'no status'}  #{row['number']}  {row['url']}\n")
    print(row["title"])
    print("Labels: " + (", ".join(row["labels"]) or "none")
          + ("" if not row.get("waits") else
             f"\nWaits: blocked by {row['waits']} open issue(s) - not the queue's to take until they close")
          + ("" if not row.get("design") else
             "\nNeeds design: a visual design item with no `**Approved design:**` line - not the queue's to"
             "\ntake until a person approves a mockup and writes the line (AF-189)")
          + "\n")
    print(row["body"].rstrip() + "\n")


def shared_ids(rows):
    """[(id, [issue numbers, lowest first])] for each id more than one of
    these rows carries. An issue with no id is named `#n`, which is its
    own."""
    by = {}
    for r in rows:
        by.setdefault(r["ident"], set()).add(r["number"])
    return sorted((ident, sorted(ns)) for ident, ns in by.items() if len(ns) > 1)


def footers(decisions, in_progress, unplaced, designs=(), shared=()):
    if shared:
        print("One id on two open issues — an id names one item; the lowest number keeps it, and each other is "
              "renamed\nwith `gh issue edit <n> --title`, to what `next.py --next-id <prefix>` prints (AF-87):")
        for ident, numbers in shared:
            print(f"  {ident}  " + ", ".join(f"#{n}" for n in numbers))
    if designs:
        print(f"Awaiting an approved design — {len(designs)} visual design item(s) with no `**Approved design:**` "
              "line, passed over until a person writes one; `--list <status>` marks them [design] (AF-189).")
    if decisions:
        print("Decisions needed, still open — work around them, never take them:")
        for d in decisions:
            print(f"  #{d['number']}  {d['title']}")
    if in_progress:
        print("In progress elsewhere — an open worktree or PR; finish or reset it, do not start it again:")
        for d in in_progress:
            print(f"  #{d['number']}  {d['title']}")
    if unplaced:
        print("Unplaced — open, on the board, no queue status; give each one with `file.py status <n> <Now|Next|Someday>`:")
        for d in unplaced:
            print(f"  #{d['number']}  {d['title']}  (status: {d['status'] or 'none'})")


def size_of(row):
    return next((lb[6:] for lb in row["labels"] if lb.startswith("size: ")), "?")


def over(row, cap):
    """Whether a row is larger than `--max-size` allows. An unsized row may
    be anything, so a cap passes over it."""
    if cap is None:
        return False
    size = size_of(row)
    return size not in SIZES or SIZES.index(size) > SIZES.index(cap)


def too_large(ranked, cap):
    """The ids `--max-size` adds to the skip list."""
    return {r["ident"] for r in ranked if over(r, cap)}


def eligible(row, skip):
    # `waits` and `design` are read with .get: a queue cached before AF-85 or
    # AF-189 has no such key, and a row without one is a row nothing was
    # recorded as holding back. Only a call that names its items reads the
    # cache, and it prints them whatever this says.
    return (row["ident"] not in skip and not row.get("waits") and not row.get("design")
            and "decision" not in row["labels"] and "blocked" not in row["labels"])


def first_eligible(ranked, skip):
    """The queue's own next item. `ranked` already excludes In progress."""
    return next((r for r in ranked if eligible(r, skip)), None)


LARGE = ("M", "L")


def goes_first(row):
    """An item `--large-first` never passes over: an alarm, a security alert
    or a live-data finding (prefix LV), each first in *Now* by its own rule."""
    return is_alarm(row) or SECURITY_SOURCE in row["labels"] or row["ident"].startswith("LV-")


def choose(ranked, skip, large_first=False):
    """The head next.py takes. Without `large_first`, first_eligible's. With
    it, the first eligible row in *Now*, then *Next*, that is an M or L or
    goes first, and the queue's own next item when neither status holds one
    (AF-162). `skip` already holds what a cap passes over."""
    rows = [r for r in ranked if eligible(r, skip)]
    if large_first:
        for row in rows:
            if row["status"] not in ("Now", "Next"):
                break
            if goes_first(row) or size_of(row) in LARGE:
                return row
    return rows[0] if rows else None


def large_waiting(ranked, skip):
    """The M or L row `--large-first` would take, or None (AF-164)."""
    head = choose(ranked, skip, large_first=True)
    return head if head is not None and size_of(head) in LARGE and not goes_first(head) else None


def from_someday(head, ranked, skip, cap):
    """Whether a capped head is a gap filled from *Someday*: no item at or
    under the cap in *Now* or *Next* is free to take (AF-162)."""
    return (cap is not None and head is not None and head["status"] == "Someday"
            and not any(eligible(r, skip) and r["status"] in ("Now", "Next") for r in ranked))


def norm(path):
    """A path as the queue's two spellings of it agree.

    `lstrip("./")` strips a character *set*, so it took the leading dot off
    `.claude/...` and `.github/...` and left `claude/...`. Harmless while
    both sides of a comparison were mangled alike, and not harmless once
    `tree()` began matching a bare name against `git ls-files`, which keeps
    the dot: every dotfile path would have missed its own basename.
    """
    p = path.lower()
    return p[2:] if p.startswith("./") else p


def tree():
    """basename -> the one tracked file with that name, lowercased.

    A body writes a file either way - `prerender.js` in ten items, and
    `web/scripts/prerender.js` in seventeen more since `AF-36` filled the
    bodies in. Those were two signals that never matched each other, so the
    ten and the seventeen did not group and the noise counter saw neither
    count whole (measured 2026-09-16: 32 such splits across the open queue,
    `datatable.jsx` against `web/src/components/datatable.jsx` among them).
    A bare name resolves to its full path here so the two spellings are one
    signal `[D-34]`.

    Only a basename unique in the tree resolves. `README.md` is three
    different files and stays three - guessing which one an item meant is
    how a group is proposed on a file the item never mentioned.
    """
    if not hasattr(tree, "_map"):
        root = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))))
        try:
            out = subprocess.run(["git", "ls-files"], capture_output=True, text=True,
                                 check=False, cwd=root).stdout.split()
        except OSError:
            # No git, or not a checkout. Every name then stays as written,
            # which is what this did before the map existed.
            out = []
        seen = Counter(norm(f).rsplit("/", 1)[-1] for f in out)
        tree._map = {norm(f).rsplit("/", 1)[-1]: norm(f) for f in out
                     if seen[norm(f).rsplit("/", 1)[-1]] == 1}
    return tree._map


def signals(row):
    """(paths, routes, ids) named anywhere in the item's title or body."""
    text = row["title"] + "\n" + row["body"]
    full = tree()
    paths = {full.get(m, m) for m in (norm(x) for x in PATH.findall(text))}
    routes = {m for m in ROUTE.findall(text) if not IS_FILE.search(m)}
    return paths, routes, set(IDREF.findall(text)) - {row["ident"]}


def bands(head):
    """The statuses a companion may be drawn from: the head's and the one
    below it. A head named by hand can be In progress or unplaced, and the
    search starts at the top of the queue for it."""
    i = QUEUE.index(head["status"]) if head["status"] in QUEUE else 0
    return QUEUE[i:i + 2]


def weight(count):
    """What a signal `count` open items name is worth, of its whole score.

    A Fraction and not a float, so that a sum which comes to THRESHOLD
    exactly meets it, whatever the counts."""
    return min(Fraction(1), Fraction(NOISE, count))


def named(signal, count):
    """A signal as the reasons print it: a hot one says how hot."""
    return signal if count <= NOISE else f"{signal} ({count} items name it)"


def companions(head, ranked, skip, taken):
    """Score every open item that could ride with the head; best first.

    Size is not a filter, at either end: a head of any size may carry
    companions, and a companion of any size may ride, because what makes one
    cheap is the reading it shares with the head and not how big it is. What
    still filters is the head's own status band or the one below it - a
    companion from lower down is being promoted past everything between,
    which only a shared file pays for, and the fork has to say so in the pull
    request. A signal that more than a few open items name says less about
    these two the more of them there are, so its score falls with that count
    (`weight`) `[D-71]`."""
    allowed = bands(head)
    tok = {r["number"]: signals(r) for r in ranked}
    tok.setdefault(head["number"], signals(head))
    df_path, df_route = Counter(), Counter()
    for paths, routes, _ in tok.values():
        df_path.update(paths)
        df_route.update(routes)
    hp, hr, hi = tok[head["number"]]
    rank = {r["number"]: i for i, r in enumerate(ranked)}
    head_rank = rank.get(head["number"])
    out = []
    for row in ranked:
        if row["number"] == head["number"] or row["number"] in taken or not eligible(row, skip):
            continue
        if row["status"] not in allowed:
            continue
        cp, cr, ci = tok[row["number"]]
        score, why = 0, []
        if head["ident"] in ci:
            score += 4
            why.append(f"names {head['ident']}")
        elif row["ident"] in hi:
            score += 4
            why.append(f"named by {head['ident']}")
        # Rarest first: the reasons print three, and the rare ones are why.
        shared_paths = sorted(hp & cp, key=lambda p: (df_path[p], p))
        shared_routes = sorted(hr & cr, key=lambda t: (df_route[t], t))
        if shared_paths:
            # A shared prose file is where two items would each add a
            # paragraph, not where the work is: on the first live run it
            # proposed a Cloudflare settings item as a companion to a livery
            # one because both name web/README.md. One is worth a third of a
            # source file, so a single shared prose file cannot reach the
            # threshold alone; three of them can, and two items that edit the
            # same three documents are a theme.
            score += min(6, sum((1 if p.endswith(".md") else 3) * weight(df_path[p])
                                for p in shared_paths))
            why.append("shares " + ", ".join(named(p, df_path[p]) for p in shared_paths[:3]))
        if shared_routes:
            score += min(4, sum(2 * weight(df_route[t]) for t in shared_routes))
            why.append("both on " + ", ".join(named(t, df_route[t]) for t in shared_routes[:3]))
        if row["ident"].split("-")[0] == head["ident"].split("-")[0]:
            score += 1
            why.append("same source")
        if head_rank is not None and abs(rank[row["number"]] - head_rank) <= 3:
            score += 1
            why.append("ranked beside it")
        if score >= THRESHOLD:
            out.append((score, row, why))
    out.sort(key=lambda t: (-t[0], rank[t[1]["number"]]))
    return out


def tidy_batch(head, ranked, skip, taken):
    """The XS items that could ride with an XS head, in queue order.

    Linked or not: the tidy lane is the one place unrelated items share a
    pull request, and what bounds it is the size of each and the count, not
    a signal. The same filters as a companion otherwise - eligible, not
    already named, from the head's status or the one below - and `taken`,
    which holds the head and anything the caller named with it, counts
    against the five `[D-54]`."""
    if size_of(head) != "XS":
        return []
    allowed = bands(head)
    room = max(0, TIDY - len(taken | {head["number"]}))
    return [r for r in ranked
            if r["number"] != head["number"] and r["number"] not in taken
            and eligible(r, skip) and r["status"] in allowed and size_of(r) == "XS"][:room]


def show_tidy(head, ranked, skip, taken, named=()):
    """`named` is the ids the caller gave after the head, which count
    against the five and belong in the command printed for the batch."""
    rows = tidy_batch(head, ranked, skip, taken)
    if size_of(head) != "XS":
        return
    print(f"## Tidy batch for {head['ident']} (size XS) — up to {TIDY} XS items in one PR [D-54]\n")
    if not rows:
        print(f"None: no other open XS item under {' or '.join(bands(head))}.\n")
        return
    for row in rows:
        title = row["title"][len(row["ident"]) + 2:] if row["title"].startswith(row["ident"] + ": ") else row["title"]
        print(f"  #{row['number']:<4} {row['ident']:<6} {row['status']:<7} {title[:60]}")
    print("\nUnrelated items may ride here, one PR-body section and one Closes line each,"
          "\nwith one review and every gate unchanged. A linked XS companion above is one of"
          "\nthem; one larger than XS makes the PR a group instead, and a batch holds XS"
          "\nitems only. Drop any that has outgrown XS, status back."
          "\n  python3 .claude/skills/backlog-loop/next.py "
          + " ".join([head["ident"], *named, *(r["ident"] for r in rows)]) + "\n")


def show_companions(head, ranked, skip, taken):
    print(f"## Companions for {head['ident']} (size {size_of(head)}) — proposals, not a group\n")
    rows = companions(head, ranked, skip, taken)
    if not rows:
        alone = "" if tidy_batch(head, ranked, skip, taken) else " One item, one PR."
        print(f"None: no open item under {' or '.join(bands(head))} is linked closely enough to {head['ident']}"
              f"\nby a shared file, a route or a cross-reference.{alone}\n")
        return
    for score, row, why in rows:
        title = row["title"][len(row["ident"]) + 2:] if row["title"].startswith(row["ident"] + ": ") else row["title"]
        print(f"  #{row['number']:<4} {row['ident']:<6} {size_of(row):<2} {row['status']:<7} {float(score):>4.1f}  "
              f"{'; '.join(why)}\n        {title[:76]}")
    print("\nA score is a hint. A companion joins only if it is cheaper because it rides"
          "\nwith the head - the same file, the same query, the same component - and the PR"
          "\nsays why each one is there; a shared source label is not a theme. Size is shown"
          "\nbecause it is a cost to weigh, not a gate: take what is linked, and drop the last"
          "\none added if the diff stops reading as one change. Full bodies before you decide:"
          f"\n  python3 .claude/skills/backlog-loop/next.py {head['ident']} "
          + " ".join(r["ident"] for _, r, _ in rows) + "\n")


def next_id(prefix):
    """The number after the highest in use for a prefix - on any issue, open
    or closed, and in docs/LANDED.md, whose entries predate the issues and
    run higher than the open ones for some prefixes (CD, LV, UR)."""
    # The limit is far above the count, 876 on 2026-12-26, because the list is
    # newest first: one that fell short would drop the oldest issues, and a
    # prefix last used among them would have its ids handed out again.
    titles = [i["title"] for i in gh("issue", "list", "--repo", REPO, "--state", "all",
                                     "--limit", "100000", "--json", "title")]
    used = [int(m.group(1)) for t in titles for m in [re.match(rf"^{prefix}-(\d+): ", t)] if m]
    # Resolved from this file, not the cwd: a miss here would hand out a
    # landed id again, so a missing archive stops rather than falls back.
    archive_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "docs", "LANDED.md")
    try:
        with open(archive_path, encoding="utf-8") as f:
            archive = f.read()
    except FileNotFoundError:
        sys.exit(f"{os.path.normpath(archive_path)} not found; the archive is needed to avoid reusing an id")
    used += [int(n) for n in re.findall(rf"^- \[[ x]\] `{prefix}-(\d+)`", archive, re.M)]
    return f"{prefix}-{(max(used) + 1 if used else 1):02d}"


# An alarm fork's pull request refers to its alarm this way `AF-89`; the same
# reading as merge-step.py's.
REFS = re.compile(r"\brefs?:?\s+#(\d+)\b", re.I)
REFRESH_WORKFLOW = "refresh.yml"


def is_alarm(row):
    return bool(ALARMS & set(row["labels"]))


def claude_branches():
    """This checkout's local `claude/` branches, as `claude/<slug>`: where a
    stopped fork's worktree is, since a branch is pushed only to open its PR.
    origin's are not read - merged ones linger there unpruned. An empty list
    on any failure, which finds no branch."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))))
    try:
        out = subprocess.run(["git", "for-each-ref", "--format=%(refname:short)", "refs/heads/claude/"],
                             capture_output=True, text=True, check=False, cwd=root)
    except OSError:
        return []
    if out.returncode != 0:
        return []
    return out.stdout.split()


def has_branch(row, branches):
    """Whether a fork's branch for this item exists: `claude/<id>` or
    `claude/<id>-...`, the id lower-cased as the branch names it."""
    slug = "claude/" + row["ident"].lower().lstrip("#")
    return any(b == slug or b.startswith(slug + "-") for b in branches)


def reserve_alarm(ranked, in_progress, skip):
    """(row, pull request number or None) for `--alarm`, or None: the one
    item the race-weekend reserve may be spent on. Landing an alarm's open
    pull request comes first, as an inherited PR does for any fork; then an
    alarm a fork claimed and was stopped on before its PR existed, which no
    other path returns, since the queue passes over *In progress*."""
    waiting = [r for r in in_progress if is_alarm(r) and r["ident"] not in skip]
    if waiting:
        for pr in gh("pr", "list", "--repo", REPO, "--state", "open", "--limit", "100",
                     "--json", "number,headRefName,body"):
            if not pr["headRefName"].startswith("claude/"):
                continue
            refs = {int(n) for n in REFS.findall(pr.get("body") or "")}
            row = next((r for r in waiting if r["number"] in refs), None)
            if row is not None:
                return row, pr["number"]
        branches = claude_branches()
        row = next((r for r in waiting if has_branch(r, branches)), None)
        if row is not None:
            return row, None
    head = first_eligible(ranked, skip)
    if head is None or not is_alarm(head):
        return None
    runs = gh("run", "list", "--repo", REPO, "--workflow", REFRESH_WORKFLOW, "--limit", "5",
              "--json", "status")
    if any(r.get("status") != "completed" for r in runs):
        return None
    return head, None


def open_claude_work():
    """Whether a fork's work is open: a local `claude/` branch, or an open
    pull request from one. The next fork finishes either, whatever it is."""
    if claude_branches():
        return True
    prs = gh("pr", "list", "--repo", REPO, "--state", "open", "--limit", "100", "--json", "headRefName")
    return any(pr["headRefName"].startswith("claude/") for pr in prs)


def trial_count():
    """Pull requests labelled for the Sonnet trial, merged or still open; a
    closed one that never merged was not an item implemented."""
    prs = gh("pr", "list", "--repo", REPO, "--state", "all", "--label", implementer.LABEL,
             "--limit", "100", "--json", "state")
    return sum(1 for pr in prs if pr["state"] in ("MERGED", "OPEN"))


def main(argv):
    skip = set()
    if "--skip" in argv:
        at = argv.index("--skip")
        if at + 1 >= len(argv):
            sys.exit("--skip needs a comma-separated list of ids")
        skip = {s.strip() for s in argv[at + 1].split(",") if s.strip()}
        argv = argv[:at] + argv[at + 2:]
    cap = None
    if "--max-size" in argv:
        at = argv.index("--max-size")
        if at + 1 >= len(argv) or argv[at + 1] not in SIZES:
            sys.exit(f"--max-size needs one of {', '.join(SIZES)}")
        cap = argv[at + 1]
        argv = argv[:at] + argv[at + 2:]
    group = "--group" in argv
    if group:
        argv = [a for a in argv if a != "--group"]
    large_first = "--large-first" in argv
    if large_first:
        argv = [a for a in argv if a != "--large-first"]
    if argv[:1] == ["--next-id"]:
        if len(argv) != 2 or not re.fullmatch(r"[A-Z]{2}", argv[1]):
            sys.exit("--next-id needs a two-letter prefix, e.g. PD")
        print(next_id(argv[1]))
        return

    # A call that names its items is reading bodies it has already chosen, so
    # it may use the cache the previous call wrote. Anything that chooses
    # reads GitHub: `next.py`, and `--group` in both its forms - `--group` is
    # stripped from argv above, so without the `not group` clause
    # `next.py --group AF-09` would score every candidate against a snapshot.
    # A body is most of the issue read and is wanted only where one is
    # printed or scored: `--list` prints none, `--group` scores every one of
    # them, a call that names items prints each, and a bare call prints the
    # single item it chooses - which `one_body` fetches below, after the
    # choosing, for the price of the one it needs.
    if argv[:1] == ["--alarm"]:
        if len(argv) != 1 or group or cap or large_first:
            sys.exit("--alarm takes only --skip")
        ranked, in_progress, _ = load()
        found = reserve_alarm(ranked, in_progress, skip)
        if found is None:
            print("no open refresh alarm at the head of the queue, none with a pull request open, "
                  "or a refresh run under way", file=sys.stderr)
            sys.exit(1)
        row, pr = found
        print(row["ident"] + (f" #{pr}" if pr else ""))
        return

    if argv[:1] == ["--large-waiting"]:
        if len(argv) != 1 or group or cap or large_first:
            sys.exit("--large-waiting takes only --skip")
        ranked, _, _ = load()
        row = large_waiting(ranked, skip)
        if row is None:
            print("no M or L item has the first claim in Now or Next", file=sys.stderr)
            sys.exit(1)
        print(f"{row['ident']} {size_of(row)}")
        return

    if argv[:1] == ["--implementer"]:
        if len(argv) != 1 or group:
            sys.exit("--implementer takes only --skip, --max-size and --large-first")
        if open_claude_work():
            head = None
            word, why = implementer.choose(None, True, trial_count)
        else:
            ranked, _, _ = load()
            if cap:
                skip |= too_large(ranked, cap)
            head = choose(ranked, skip, large_first)
            if head is not None:
                head["body"] = one_body(head["number"])
            word, why = implementer.choose(head, False, trial_count)
        print(f"sonnet {head['ident']} - {why}" if word == "sonnet" else f"opus - {why}")
        return

    listing = argv[:1] == ["--list"]
    want_bodies = not listing and (group or bool(argv))
    ranked, in_progress, unplaced = load(
        allow_cache=bool(argv) and not group and not listing,
        bodies=want_bodies)
    decisions = [r for r in ranked if "decision" in r["labels"]]
    designs = [r for r in ranked if r.get("design") and "decision" not in r["labels"]]
    # The cap is a skip of everything too large, so the head, its companions
    # and a tidy batch all pass over the same rows. A head named in argv is
    # looked up whatever the skip list says, so it is printed regardless.
    if cap:
        skip |= too_large(ranked, cap)
    everything = ranked + in_progress + unplaced

    if argv[:1] == ["--list"]:
        if large_first:
            sys.exit("--list takes no --large-first: it lists, it does not choose")
        name = " ".join(argv[1:]) or "Now"
        if name not in QUEUE + ("In progress", "unplaced"):
            sys.exit(f"no status '{name}'; one of {', '.join(QUEUE)}, In progress, unplaced")
        rows = unplaced if name == "unplaced" else [r for r in everything if r["status"] == name]
        for r in rows:
            flags = "".join(f" [{f}]" for f in ("decision", "blocked") if f in r["labels"])
            if r.get("waits"):
                flags += " [waits]"
            if r.get("design"):
                flags += " [design]"
            if name == "unplaced":
                flags += f" (status: {r['status'] or 'none'})"
            size = next((lb[6:] for lb in r["labels"] if lb.startswith("size: ")), "-")
            title = r["title"][len(r["ident"]) + 2:] if r["title"].startswith(r["ident"] + ": ") else r["title"]
            print(f"#{r['number']:<4} {r['ident']:<6} {size:<2} {title}{flags}")
        return

    if argv:
        heads = []
        for wanted in argv:
            row = next((r for r in everything if r["ident"] == wanted or f"#{r['number']}" == wanted), None)
            if row is None:
                sys.exit(f"{wanted} is not an open issue on the board "
                         "(landed, declined, never filed, or not yet auto-added)")
            heads.append(row)
    else:
        head = choose(ranked, skip, large_first)
        if head is None:
            sys.exit(f"no open item under {', '.join(QUEUE)} that is not a decision, blocked, waiting, "
                     "awaiting an approved design or in progress"
                     + (f", at size {cap} or smaller" if cap else "")
                     + (f"; {len(unplaced)} unplaced (--list unplaced)" if unplaced else ""))
        heads = [head]

    for row in heads:
        if not want_bodies:
            row["body"] = one_body(row["number"])
        show(row)
    if not argv and from_someday(heads[0], ranked, skip, cap):
        print(f"From Someday: no item at or under size {cap} in Now or Next is free to take, so this gap is filled "
              "from the foot of the queue - say so in the *item chosen* progress line (AF-162).\n")
    if group:
        taken = {r["number"] for r in heads}
        show_companions(heads[0], ranked, skip, taken)
        show_tidy(heads[0], ranked, skip, taken, [r["ident"] for r in heads[1:]])
    footers(decisions, in_progress, unplaced, designs, shared_ids(everything))


if __name__ == "__main__":
    main(sys.argv[1:])
