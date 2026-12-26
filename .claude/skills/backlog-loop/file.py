#!/usr/bin/env python3
"""
Write to the queue: file an item, move one between statuses, mark one,
record a ruling on one, make one wait on another, rank one within its
status, or record the rerun of a flaky check.

    python3 .claude/skills/backlog-loop/file.py new PD "Title." --size S --status Next --body-file note.md
    python3 .claude/skills/backlog-loop/file.py new AF "Title." --size M --body "one paragraph" --decision
    python3 .claude/skills/backlog-loop/file.py new CR "Title." --size S --body "..." --where "web/src/pages/Glossary.jsx, web/src/queries/glossary.js"
    python3 .claude/skills/backlog-loop/file.py status 123 "In progress"     # or Now, Next, Someday, Done
    python3 .claude/skills/backlog-loop/file.py status 123 124 125 "In progress"   # a group, one request
    python3 .claude/skills/backlog-loop/file.py blocked 123 "why, in one clause"
    python3 .claude/skills/backlog-loop/file.py decision 123 "what a person must decide"
    python3 .claude/skills/backlog-loop/file.py blocked-by 124 125 --on 123   # 124 and 125 wait for 123 to close
    python3 .claude/skills/backlog-loop/file.py decline 123 "why, in one line"
    python3 .claude/skills/backlog-loop/file.py decided 123 "option B; A and C stay rejected because ..."
    python3 .claude/skills/backlog-loop/file.py rank 123 --top          # or --bottom, --after 45, --before 45
    python3 .claude/skills/backlog-loop/file.py rank 724 723 720 --after 45   # a run, in that order
    python3 .claude/skills/backlog-loop/file.py flake "the check, as the job printed it" https://github.com/Alex-Farley/formula-1-data/actions/runs/123

The queue is GitHub Issues ranked on the Lap Ledger project; the conventions
are in CONTRIBUTING.md under *The queue*. Filing an item by hand is four
`gh` calls with three opaque ids; this does them in the right order and
prints `#n ID`. Nothing here merges or closes a landed item (the pull request
does that with `Closes #n`), and only `rank` reorders the board - on a
person's word, never on a fork's own judgement `[D-43]`. The
board auto-adds every new issue of the repository, so `status` finds the
item before it adds one.

`--where` names the file paths the work would touch and appends them as a
`**Where:**` line, the spelling this project writes them in; `next.py --group`
reads a path wherever it appears in the body, so the line is a convention and
not a requirement of the grouping. A token the checkout does not track is a
warning and not a refusal - it may be a file the item creates. A token with a
space in it is prose, not a path, and is not checked, so the `not known yet`
the form advertises passes in silence. An item filed without `--where` is
filed, and simply cannot be grouped on a path `[D-34]`.

`new` takes the prefix and the title, gives it the next unused number in
that prefix (`next.py --next-id`), the `source:` label the prefix implies,
the `size:` label, and puts it on the board under the status given
(`Someday` by default) at the foot of that status: filing is not ranking, and
a discovered item joins the queue where nobody has judged it yet rather than
above everything a person has already ranked below it `[D-36]`. `--decision`
adds the label that keeps the loop off it.

Nothing reserves that number between reading it and creating the issue, so
two writers filing at once can take the same one: #845 and #846 were created
five seconds apart, both as CR-74. So `new` reads the newest titles back once
the issue exists, and where a lower-numbered issue holds the same id it
renames its own to the next free one and says so; the id on the `#n ID` line
is the one it kept. A read-back or a rename GitHub refuses is a warning
and never a failed run, because the issue is filed and running `new` again
would file it twice. What this cannot settle - a third writer taking the id
a rename is moving to, or a workflow that files without the check - `next.py`
warns of whenever it prints an item, while both issues are open and on the
board `AF-87`.

A live-data item, prefix `LV`, is the one exception: a decided title or a
new result is what fans expect the same day, so its default is *Now*, and an
`LV` item filed at *Now* goes to the top of it, directly under the open
alarms that head the board there `AF-161`. Any other `--status` is obeyed at
the foot, like every other item's. A placement GitHub refuses leaves the
item filed, at the foot of *Now*, and says the `rank` call that finishes it.

`status` given several issues sets them all in one request rather than one
each, so a group pays one board write on the way in and one on the way out
where it paid one per issue each way `PM-45`. The request is an aliased field
update per issue, and GraphQL can answer it half-done - `errors` beside
whatever `data` it managed - so the answer is read issue by issue, never by
its exit status: each issue it confirms is printed as set, and each it does
not is written again alone, the way a single issue always is. A status write
is idempotent, so writing one again whose first outcome was unknown costs a
call and nothing else. A refusal no retry can improve on - the limiter, or
an authorisation refusal - ends the run instead, since against the limiter
a retry extends it `[D-27]`. Either way, a run that ends on a `gh` failure
names every issue not confirmed, so the caller knows which to write again.

`decline` closes an open issue as *not planned* with the reason as a comment
and refuses a closed one, so a landed record cannot be turned into a
declined one by a wrong number; `blocked` and `decision` add the label and a comment, so the record of why
is on the item, not in a fork's context that is about to be discarded.

`blocked-by` records GitHub's own issue dependency: each issue named waits
until the `--on` issue closes, and `next.py` passes over an issue blocked by
an open one. It is for the items that build on one held for a person's
decision: a label on each of them would have to be taken off again by hand
once the decision was made and the item landed, and a dependency lifts on
its own. An issue blocking itself, or a closed one, is refused before any
write `AF-85` `[D-52]`.

`decided` writes a ruling where a fork will read it: into the body, which
`next.py` prints, rather than only into a comment, which it does not. The
body's `**To decide:**` becomes `**Was to decide:**`, with a
`**Decided (<date>):**` paragraph above it; a body with no `**To decide:**`
gets the paragraph at the top. It also takes the `decision` label off, so
the item is back in the queue, and comments the ruling for the record. A
ruling kept only in a comment was re-filed as undecided three times `[D-43]`.

`rank` moves an issue within the status it is already in: to the top, the
bottom, or directly after or before another issue of the same status. A
different status is `status` first. It is for a person, or a session a
person has told what order to put things in; a fork never calls it.

Given several issues, `rank` places the first where the flag says and each
of the rest directly after the one before it, so a whole order is one call.
It reads the board once, ids included, works the moves out locally, leaves
out any whose issue already sits where it would go, and writes the rest
`RANK_SPACING` seconds apart. Re-ranking about 35 items one call at a time
read the whole board three times per move and tripped the secondary limiter
three times; one read and one write per move ten seconds apart did 30 writes
with no refusal `AF-81` `[D-27]`. A run cut short by a refusal says what is not
yet in place, and the same command run again once the refusal's cause has
cleared finishes it, because what already sits in place is not written twice.

`flake` records a rerun of a failed check, before the rerun is asked for:
one issue per check, labelled `flaky`, found again by the check's own text
on a `**Check:**` line, so every later rerun of the same check lands on the
same issue as a `**Flaked:**` comment carrying its run and its count. A run
already recorded is not recorded twice - the same command run again only
finishes the status, and puts an issue that never reached the board on it. The
first is filed under *Someday* like any discovered item; the
`FLAKE_LIMIT`th moves it to *Now*, where the check is fixed or rewritten to
wait on its condition rather than a timeout; one that flakes again after
its issue was closed reopens it, at *Now*, since the fix did not hold. A
rerun that passed and was never written down is how a flake fails a fourth
time with nobody knowing it failed the first three `AF-106`.
"""
import datetime
import argparse
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import time

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # behind the stdlib
import gh_preflight  # noqa: E402  (a sibling script, not an installed package)
import loop_cache  # noqa: E402


def _sibling(name):
    """Load a sibling script by path.

    `sys.path.append` puts this directory *last*, so `import next` would lose
    to any installed package of that name - and `next` is a plausible one.
    The two imports above predate this and keep their distinctive names;
    anything loaded here is loaded by its file.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(f"_loop_{name}",
                                                  os.path.join(here, f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


next_py = _sibling("next")  # the one normaliser - see tracked()

REPO = "Alex-Farley/formula-1-data"
OWNER = "Alex-Farley"
PROJECT = "1"
SOURCE = {
    "PD": "product design", "AX": "accessibility", "IX": "interaction design",
    "VD": "visual design", "CD": "content design", "IA": "information architecture",
    "DA": "data architecture", "SD": "service design", "UR": "user research",
    "PM": "project record", "AF": "maintainer", "CR": "code review",
    "LV": "live data", "WK": "Wikipedia survey", "SC": "security",
}
STATUSES = ("Now", "Next", "Someday", "In progress", "Done")
# Filed at the top of *Now*, under the alarms, unless told otherwise: live
# data is what fans expect the same day `AF-161`.
FIRST_IN_NOW = frozenset({"LV"})
HERE = os.path.dirname(os.path.abspath(__file__))
# The board's ids change only when a person edits the project; an item's id is
# stable while it is on the board. Both are re-read the moment they disagree
# with GitHub, so the only cost of a stale one is a wasted call.
BOARD_TTL = 3600
ITEMS_TTL = 900
# A failure that is not a stale id: retrying it wastes calls, and against the
# secondary limiter it extends the block. The pattern moved to gh_preflight
# with `PM-44`, so `next.py` can name the same failure without a second copy
# of it going quietly out of step with this one.
REFUSED = gh_preflight.DO_NOT_RETRY
# How GitHub refuses an item-add for an issue already on the board.
ALREADY_ON_BOARD = re.compile(r"already exists in this project", re.I)
# Seconds between two writes of one `rank` run: the spacing that placed 30
# items without a refusal `AF-81`.
RANK_SPACING = 10
# How often `new` reads the newest titles back before giving up on one that
# does not show its own issue yet, the seconds between two of those reads,
# and how many times it will take another id `AF-87`.
ID_READS = 3
ID_PAUSE = 5
ID_TRIES = 3
# The label every flaky check's issue carries, and the record that moves one
# to *Now*: the issue asked for a check that flakes three times to be fixed
# `AF-106`.
FLAKY = "flaky"
FLAKE_LIMIT = 3
FLAKED = "**Flaked:**"
# A run's address as GitHub links it: the run, an attempt of it, a job of
# it, and the `?pr=` the pull request's Details link adds. The run id is
# what a record is known by.
RUN_URL = re.compile(rf"^https://github\.com/{re.escape(REPO)}/actions/runs/(\d+)"
                     r"(?:/attempts/\d+)?(?:/job/\d+)?/?(?:\?[^#\s]*)?(?:#\S*)?$")


def gh(*args, as_json=False):
    try:
        r = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    except FileNotFoundError:
        sys.exit(gh_preflight.note(gh_preflight.MISSING))
    if r.returncode:
        gh_failed(r.stderr.strip() or f"gh {' '.join(args)} failed")
    return json.loads(r.stdout) if as_json else r.stdout.strip()


def gh_failed(said):
    """End the run on a `gh` failure, gh's own message first, always - see
    next.py's gh() for why. A limiter refusal ends it without asking
    `unauthenticated()`, as next.py's run() does: that is a `gh auth status`
    the limiter counts, and against the limiter it answers "no credential"
    whatever the truth (CR-95)."""
    if gh_preflight.LIMITER.search(said):
        sys.exit(f"{said}\n{gh_preflight.limit_note()}")
    if gh_preflight.unauthenticated():
        sys.exit(f"{said}\n{gh_preflight.note(gh_preflight.UNAUTH)}")
    sys.exit(said)


def gh_try(*args, out=False):
    """(succeeded, stderr), for the calls whose caller handles a failure
    itself: an `item-edit` against a cached id GitHub may no longer
    recognise, an `item-add` the board's auto-add has already made, and a
    `rank` write, which reports what it had not placed. The caller decides,
    because most failures are not staleness and must not be retried. With
    `out`, (succeeded, stderr, stdout)."""
    try:
        r = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    except FileNotFoundError:
        sys.exit(gh_preflight.note(gh_preflight.MISSING))
    if out:
        return r.returncode == 0, r.stderr.strip(), r.stdout
    return r.returncode == 0, r.stderr.strip()


def board(fresh=False):
    """(project id, Status field id, {status name: option id})."""
    if not fresh:
        hit = loop_cache.read("board", BOARD_TTL)
        if isinstance(hit, dict) and {"project", "field", "options"} <= hit.keys():
            return hit["project"], hit["field"], hit["options"]
    proj = gh("project", "view", PROJECT, "--owner", OWNER, "--format", "json", as_json=True)
    fields = gh("project", "field-list", PROJECT, "--owner", OWNER, "--format", "json", as_json=True)["fields"]
    status = next(f for f in fields if f["name"] == "Status")
    options = {o["name"]: o["id"] for o in status["options"]}
    loop_cache.write("board", {"project": proj["id"], "field": status["id"], "options": options})
    return proj["id"], status["id"], options


def item_ids(fresh=False):
    """{issue number: project item id} for everything on the board. This is
    the expensive read - a ProjectsV2 item-list of up to 1000 items - and it
    used to run once per status change, so a group of four paid it eight
    times."""
    if not fresh:
        hit = loop_cache.read("items", ITEMS_TTL)
        if isinstance(hit, dict) and all(
                str(n).isdigit() and isinstance(i, str) for n, i in hit.items()):
            return {int(n): i for n, i in hit.items()}
    items = gh("project", "item-list", PROJECT, "--owner", OWNER, "--format", "json", "--limit", "1000",
               as_json=True)["items"]
    ids = {c["number"]: i["id"] for i in items for c in [i.get("content") or {}] if c.get("number")}
    loop_cache.write("items", {str(n): i for n, i in ids.items()})
    return ids


def set_status(number, status):
    if status not in STATUSES:
        sys.exit(f"status must be one of {', '.join(STATUSES)}")
    # Two attempts. The first may answer from the cache; the second reads
    # GitHub for everything, so a stale id costs one wasted call and can
    # never write the wrong field or the wrong item.
    for fresh in (False, True):
        proj_id, field_id, options = board(fresh)
        if status not in options:
            if fresh:
                sys.exit(f"the board has no status {status!r}; it has {', '.join(sorted(options))}")
            continue
        item = item_ids(fresh).get(number)
        if item is None:
            url = f"https://github.com/{REPO}/issues/{number}"
            added, err, out = gh_try("project", "item-add", PROJECT, "--owner", OWNER, "--url", url,
                                     "--format", "json", out=True)
            loop_cache.drop("items")
            if not added:
                # The project's own auto-add can put a new issue on the board
                # between the cached item map and this call, and GitHub then
                # refuses the add as a duplicate. That is staleness: the
                # fresh pass re-reads the board, where the item should now be
                # (CR-92). If the board's item list has not caught up even
                # then, the issue is on the board with no status, and the run
                # says so rather than leaving only GitHub's refusal.
                if ALREADY_ON_BOARD.search(err) and not REFUSED.search(err):
                    if not fresh:
                        continue
                    sys.exit(f"{err}\n#{number} is on the board, but the board's item list does not show it "
                             f"yet, so it has no status. Run `file.py status {number} \"{status}\"` again "
                             "in a minute.")
                gh_failed(err or "gh project item-add failed")
            item = json.loads(out)["id"]
        ok, err = gh_try("project", "item-edit", "--project-id", proj_id, "--id", item,
                         "--field-id", field_id, "--single-select-option-id", options[status])
        if ok:
            # The queue cache holds the status this call just changed, and the
            # *In progress elsewhere* footer an inheriting fork reads is built
            # from it.
            loop_cache.drop("queue")
            return
        # Only staleness is worth a second attempt. A rate limit is the
        # failure this cache exists to avoid, and retrying extends it, so it
        # ends the run at the first refusal the way the uncached code did.
        if fresh or REFUSED.search(err):
            sys.exit(err or "gh project item-edit failed")
        loop_cache.drop("board")
        loop_cache.drop("items")


def status_mutation(count):
    """One request that sets a status on `count` items: an aliased field
    update per item, `s0`, `s1`, ..., so the answer names each one. Every id
    travels as a variable, never spliced into the query text."""
    head = ", ".join(["$project: ID!", "$field: ID!", "$option: String!"]
                     + [f"$i{k}: ID!" for k in range(count)])
    body = "\n".join(
        f"  s{k}: updateProjectV2ItemFieldValue(input: {{projectId: $project, itemId: $i{k}, "
        f"fieldId: $field, value: {{singleSelectOptionId: $option}}}}) {{ projectV2Item {{ id }} }}"
        for k in range(count))
    return f"mutation({head}) {{\n{body}\n}}"


def confirmed(out, batch, ids):
    """The issues of `batch` that GitHub's answer says it set: those whose
    alias came back naming their own item. GraphQL answers a half-done
    request with `errors` beside the `data` it managed, and `gh api` prints
    that body while it exits 1, so this reads the body and never the exit
    status. An answer that cannot be read confirms nothing."""
    try:
        data = json.loads(out).get("data")
    except (ValueError, AttributeError):
        return []

    def field(node, key):
        return node.get(key) if isinstance(node, dict) else None

    return [n for k, n in enumerate(batch)
            if field(field(field(data, f"s{k}"), "projectV2Item"), "id") == ids[n]]


def batch_status(numbers, status):
    """(set, not set, refusal): `status` written in one request to every
    issue of `numbers` the item map has an id for, when there are two or
    more. `set` is what the answer confirms; `not set` is the rest, in the
    order given, each still to be written alone; `refusal` is GitHub's
    message when it is one no retry can improve on (`REFUSED`: the limiter,
    or an authorisation refusal), and None otherwise."""
    proj_id, field_id, options = board()
    if status not in options:
        proj_id, field_id, options = board(fresh=True)
        if status not in options:
            sys.exit(f"the board has no status {status!r}; it has {', '.join(sorted(options))}")
    ids = item_ids()
    batch = [n for n in numbers if n in ids]
    if len(batch) < 2:
        return [], list(numbers), None
    args = ["api", "graphql", "-f", f"query={status_mutation(len(batch))}", "-f", f"project={proj_id}",
            "-f", f"field={field_id}", "-f", f"option={options[status]}"]
    for k, n in enumerate(batch):
        args += ["-f", f"i{k}={ids[n]}"]
    ok, err, out = gh_try(*args, out=True)
    done = confirmed(out, batch, ids)
    if done:
        loop_cache.drop("queue")
    left = [n for n in numbers if n not in done]
    if not ok and REFUSED.search(err):
        return done, left, err or "gh api graphql failed"
    if len(done) < len(batch):
        # A stale id is the likeliest reason one was not set; the one-issue
        # path then reads the board afresh rather than repeat it.
        loop_cache.drop("board")
        loop_cache.drop("items")
    return done, left, None


def not_confirmed(left, status, said):
    when = ("once the limiter has cleared" if gh_preflight.LIMITER.search(said or "")
            else "once the cause is fixed")
    return (f"not confirmed, so each may still hold its old status: {', '.join(f'#{n}' for n in left)}; "
            f"run `file.py status {' '.join(map(str, left))} \"{status}\"` again {when}")


def set_statuses(numbers, status):
    """`status` on every issue named, printing `#n <status>` for each the
    moment it is set: one request for the group, then one each for whatever
    it did not confirm. A failure that ends the run the way gh failures do,
    by exiting, names every issue not yet confirmed and the command to write
    them again; an unexpected exception is still a traceback, exit 1, and
    `#n <status>` lines are then the only record of what was set."""
    if status not in STATUSES:
        sys.exit(f"status must be one of {', '.join(STATUSES)}")
    numbers = list(dict.fromkeys(numbers))
    left, refused = numbers, None
    if len(numbers) > 1:
        try:
            done, left, refused = batch_status(numbers, status)
        except SystemExit as stop:
            said = stop.code if isinstance(stop.code, str) else "gh failed"
            sys.exit(f"{said}\n{not_confirmed(numbers, status, said)}")
        for n in done:
            print(f"#{n} {status}", flush=True)
    if refused:
        sys.exit(f"{refused}\n{not_confirmed(left, status, refused)}")
    for k, n in enumerate(left):
        try:
            set_status(n, status)
        except SystemExit as stop:
            said = stop.code if isinstance(stop.code, str) else "gh project item-edit failed"
            sys.exit(f"{said}\n{not_confirmed(left[k:], status, said)}")
        print(f"#{n} {status}", flush=True)


def where_line(body, where):
    """`body` with the paths `where` names appended as the `**Where:**` line.

    `next.py --group` scores a companion on the file paths a body names
    `[D-34]`, and `signals()` reads a path wherever it appears and looks for
    no marker - so the line is this project's house spelling and not
    something the grouping requires. What the marker is load-bearing for is
    the guard here, which keeps a second `--where` from appending a second
    line. Whitespace is not a `--where`: `--where "   "` is truthy and used
    to write the junk line `**Where:** .`

    A token the checkout does not track is a warning and not a refusal, since
    it may be a file the item will create; a wrong one costs a fork a
    worktree to discover, so it is said out loud rather than swallowed. A
    token holding a space is prose rather than a path and is not checked -
    that is what lets `not known yet` through without a warning.
    """
    where = (where or "").strip().rstrip(". ").strip()
    if not where or "**Where:**" in body:
        return body
    # A token with a space in it is prose - `not known yet`, the answer the
    # form advertises - and is not checked. Everything else is meant as a
    # path, including a directory or an extension-less one, which `signals()`
    # cannot read either and which the filer should hear about.
    unknown = [q for q in (t.strip() for t in where.split(","))
               if q and not re.search(r"\s", q) and not tracked(q)]
    if unknown:
        print("warning: not tracked in this checkout: " + ", ".join(unknown),
              file=sys.stderr)
    return body.rstrip() + "\n\n**Where:** " + where + "."


def tracked(path):
    """Is `path` a file of this checkout? False also when git cannot answer.

    The normalising and the bare-name resolution are `next.py`'s, imported
    rather than re-derived: the `lstrip("./")` defect was one rule kept by
    hand in two places, and a `--where` written `prerender.js` has to be
    judged by the same rule that will score it.
    """
    if not hasattr(tracked, "_files"):
        root = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
        try:
            out = subprocess.run(["git", "ls-files"], capture_output=True, text=True,
                                 check=False, cwd=root).stdout.split()
        except OSError:
            out = []
        tracked._files = {next_py.norm(f) for f in out}
    q = next_py.norm(path)
    return next_py.tree().get(q, q) in tracked._files


def newest_titles(number):
    """({issue number: title} for the newest hundred issues, None), or (None,
    why not). A listing without `number` predates it, so it may predate the
    issue that took its id too: that one is read again, not believed."""
    for k in range(ID_READS):
        if k:
            time.sleep(ID_PAUSE)
        ok, err, out = gh_try("issue", "list", "--repo", REPO, "--state", "all", "--limit", "100",
                              "--json", "number,title", out=True)
        if not ok:
            return None, err or "gh issue list failed"
        try:
            titles = {i["number"]: i["title"] for i in json.loads(out)}
        except ValueError:
            return None, "gh issue list gave no readable answer"
        if number in titles:
            return titles, None
    return None, "the issue list does not show it yet"


def settle_id(number, ident, title):
    """The id the just-created issue `number` ends with: `ident`, unless a
    lower-numbered issue holds it, and then the next free one, which the issue
    is renamed to `AF-87`. The lower number keeps the id, so of two writers
    that check, one moves and not both. The newest hundred issues are enough
    to number from: `ident` was above every id in use when it was read, so
    anything higher has been filed since."""
    prefix = ident.split("-")[0]

    def unsettled(why):
        print(f"{why}\n#{number} is filed as {ident}, but whether another issue holds that id too is not "
              "established; do not file it again. `next.py` warns while two open issues on the board share one.",
              file=sys.stderr)
        return ident

    for _ in range(ID_TRIES):
        titles, why = newest_titles(number)
        if titles is None:
            return unsettled(why)
        held = {n: m.group(1) for n, t in titles.items() if n != number for m in [next_py.ID.match(t)] if m}
        first = min((n for n, i in held.items() if i == ident and n < number), default=None)
        if first is None:
            return ident
        used = [int(m.group(1)) for i in [ident, *held.values()]
                for m in [re.fullmatch(rf"{prefix}-(\d+)", i)] if m]
        free = f"{prefix}-{max(used) + 1:02d}"
        ok, err = gh_try("issue", "edit", str(number), "--repo", REPO, "--title", f"{free}: {title}")
        if not ok:
            # The clash is known here, and a failed call may still have
            # landed: say both, and the command that settles either.
            print(f"{err or 'gh issue edit failed'}\n#{number} is filed, but #{first} already holds {ident}, and "
                  f"renaming #{number} to {free} was not confirmed; do not file it again. Finish it with: "
                  f"gh issue edit {number} --repo {REPO} --title {shlex.quote(f'{free}: {title}')}",
                  file=sys.stderr)
            return ident
        print(f"#{number} renamed {ident} to {free}: #{first} already holds {ident}")
        ident = free
    return unsettled(f"renamed {ID_TRIES} times, and not checked since the last")


def new(a):
    if a.prefix not in SOURCE:
        sys.exit(f"unknown prefix {a.prefix}; one of {', '.join(sorted(SOURCE))}")
    if a.size not in ("XS", "S", "M", "L", "?"):
        sys.exit("--size is XS, S, M, L or ?")
    ident = subprocess.run([sys.executable, os.path.join(HERE, "next.py"), "--next-id", a.prefix],
                           capture_output=True, text=True, check=True).stdout.strip()
    body = open(a.body_file, encoding="utf-8").read() if a.body_file else (a.body or "")
    if not body.strip():
        sys.exit("an item needs a body: what is wrong, where, and what would fix it")
    body = where_line(body, a.where)

    labels = [f"source: {SOURCE[a.prefix]}", f"size: {a.size}"] + (["decision"] if a.decision else [])
    labels += list(getattr(a, "labels", None) or [])
    args = ["issue", "create", "--repo", REPO, "--title", f"{ident}: {a.title}", "--body", body]
    for lb in labels:
        args += ["--label", lb]
    url = gh(*args).splitlines()[-1]
    number = int(url.rsplit("/", 1)[1])
    # Before the status write, which can end the run.
    ident = settle_id(number, ident, a.title)
    status = a.status or ("Now" if a.prefix in FIRST_IN_NOW else "Someday")
    set_status(number, status)
    print(f"#{number} {ident}")
    if a.prefix in FIRST_IN_NOW and status == "Now":
        first_in_now(number)
    return number


def under_alarms(rows, number, alarms):
    """The issue `number` goes directly after to head *Now* under its open
    alarms, or None for the very top. `rows` is board order, [(number,
    status)]; `alarms` the open alarms' numbers. Only the run of alarms at the
    top of *Now* counts: next.py heads *Now* with every alarm there wherever
    it sits, so going under one dragged lower would put the item under
    everything above that alarm too."""
    anchor = None
    for n, status in rows:
        if status != "Now" or n == number:
            continue
        if n not in alarms:
            break
        anchor = n
    return anchor


def first_in_now(number):
    """Move a just-filed issue to the top of *Now*, under the open alarms
    `AF-161`. The issue is filed whatever happens here, so a refusal is a
    warning naming the call that finishes the move, and never retried
    `[D-27]`."""
    # Where the alarms are not known, the hint cannot name the one to follow.
    def foot(why, where="--after <the last open alarm at the top of Now>, or --top with none open"):
        print(f"{why}\n#{number} is filed at the foot of Now; "
              f"place it with: file.py rank {number} {where}", file=sys.stderr)

    try:
        proj_id, items = next_py.board_items(ids=True)
    except SystemExit as stop:  # next.py ends a failed read; the filing stands
        return foot(stop.code if isinstance(stop.code, str) else "the board read failed")
    ok, err, out = gh_try("issue", "list", "--repo", REPO, "--state", "open", "--limit", "1000",
                          "--json", "number,labels", out=True)
    if not ok:
        return foot(err or "gh issue list failed")
    alarms = {i["number"] for i in json.loads(out)
              if next_py.ALARMS & {lb["name"] for lb in i["labels"]}}
    ids = {n: i for n, _, i, *_ in items}
    if number not in ids:
        return foot("the board does not hold it yet")
    after = under_alarms([(n, s) for n, s, *_ in items], number, alarms)
    # The status write was moments ago; space this one from it as `rank`
    # spaces its own `AF-81`.
    time.sleep(RANK_SPACING)
    args = ["api", "graphql", "-f", f"query={RANK}", "-f", f"project={proj_id}", "-f", f"item={ids[number]}"]
    if after is not None:
        args += ["-f", f"after={ids[after]}"]
    ok, err = gh_try(*args)
    if not ok:
        return foot(err or "gh api graphql failed",
                    f"--after {after}" if after is not None else "--top")
    loop_cache.drop("queue")
    print(f"#{number} first in Now" + (f", under alarm #{after}" if after is not None else ""))


def mark(a, label, comment_prefix):
    gh("issue", "edit", str(a.number), "--repo", REPO, "--add-label", label)
    gh("issue", "comment", str(a.number), "--repo", REPO, "--body", f"**{comment_prefix}:** {a.reason}")
    print(f"#{a.number} {label}")


def decline(a):
    # Only an open issue is declined. A closed one is a record already - a
    # landed item or an earlier decline - and one wrong digit here would
    # rewrite it; that is a person's to undo, not this script's to make.
    issue = gh("issue", "view", str(a.number), "--repo", REPO, "--json", "state,stateReason,title", as_json=True)
    if issue["state"] != "OPEN":
        sys.exit(f"#{a.number} is already closed ({issue.get('stateReason') or issue['state']}): "
                 f"{issue['title']} - not declining a closed item")
    gh("issue", "close", str(a.number), "--repo", REPO, "--reason", "not planned",
       "--comment", f"**Declined:** {a.reason}")
    print(f"#{a.number} declined")


# The question as this project writes it: a paragraph that opens with
# `**To decide:**`, or the plain `To decide:` a few older bodies use. Only at
# the start of a line - a mention in prose, a code span or a quote is not the
# question (found in review: unanchored, it spliced the ruling into the
# middle of a sentence and left the real question open).
DECIDED = re.compile(r"^(\*\*)?To decide:(\*\*)?", re.M)


def one_line(ruling):
    return " ".join((ruling or "").split())


def decided_body(body, ruling, day):
    """`body` with the ruling written in: above the first question, and
    every question turned into `**Was to decide:**` so it stays readable as
    history and no longer reads as open; at the top when there is none. A
    later ruling goes above the earlier one, so the newest is the first thing
    a reader meets. Writing the same ruling twice changes nothing."""
    ruling = one_line(ruling)
    if not ruling:
        sys.exit("a ruling needs words: what was chosen, and why the rest stay rejected")
    para = f"**Decided ({day}):** {ruling}"
    if para in body:
        return body
    m = DECIDED.search(body)
    if m:
        head, tail = body[:m.start()], body[m.start():]
        return head + para + "\n\n" + DECIDED.sub("**Was to decide:**", tail)
    return para + "\n\n" + body.lstrip("\n")


def decided(a):
    issue = gh("issue", "view", str(a.number), "--repo", REPO, "--json", "body,labels,state", as_json=True)
    if issue["state"] != "OPEN":
        sys.exit(f"#{a.number} is closed; a ruling on a closed item is a comment, not a body edit")
    ruling = one_line(a.reason)
    old = issue.get("body") or ""
    body = decided_body(old, ruling, datetime.date.today().isoformat())
    # Before the writes, not after: a gh failure exits, and a queue cache
    # holding the old labels would outlive a write that half landed.
    loop_cache.drop("queue")
    args = ["issue", "edit", str(a.number), "--repo", REPO]
    if body != old:
        args += ["--body", body]
    if any(lb["name"] == "decision" for lb in issue.get("labels") or []):
        args += ["--remove-label", "decision"]
    if len(args) > 4:
        gh(*args)
    if body != old:
        gh("issue", "comment", str(a.number), "--repo", REPO, "--body", f"**Decided:** {ruling}")
    print(f"#{a.number} decided")


def flake_check(check):
    """The check as it is recorded: one line, and without what a log puts in
    front of it - the `FAIL` the smoke test prints, and the job, step and
    timestamp `gh run view --log-failed` adds before that - so a line copied
    with or without them is the same check. The `[Section]` the smoke test
    prints after `FAIL` is kept: it is part of what tells one check from
    another. Only a smoke test's `FAIL` line is unwrapped this way; a unit
    test's `FAIL:` line is not, and is recorded by the test's name."""
    return re.sub(r"^(?:\S.*?\d{4}-\d\d-\d\dT[\d:.]+Z\s+)?FAIL(?:\s+|$)", "", one_line(check))


def flake_marker(check):
    """The line that names the check on its issue. A double-backtick span, so
    a check whose own text holds a backtick still reads as one span."""
    return f"**Check:** `` {flake_check(check)} ``"


def flake_issue(issues, check):
    """The issue already recording `check` - an open one before a closed one,
    the oldest first - or None. A whole `**Check:**` line, not a substring:
    one check's text is often the start of another's."""
    marker = flake_marker(check)
    hits = [i for i in issues
            if any(line.strip() == marker for line in (i.get("body") or "").splitlines())]
    hits.sort(key=lambda i: (i.get("state") != "OPEN", i["number"]))
    return hits[0] if hits else None


def flake_records(body, comments):
    """Every rerun an issue records: the `**Flaked:**` line it was filed
    with, and each `**Flaked:**` comment since, oldest first."""
    first = [line.strip() for line in (body or "").splitlines() if line.strip().startswith(FLAKED)][:1]
    return first + [c["body"] for c in comments if (c.get("body") or "").startswith(FLAKED)]


def run_id(url):
    return RUN_URL.match(url).group(1)


def recorded(records, run):
    """The records already made of this run - none, or the one. A run is its
    id, whatever job, attempt or query its address carried."""
    return [r for r in records if re.search(rf"/actions/runs/{run}(?!\d)", r)]


def on_board(number):
    """Put an issue on the board under *Someday* when it is not there at all,
    and leave it where it is when it is: a first record whose status write
    was refused would otherwise sit off the queue until its third."""
    if number in item_ids() or number in item_ids(fresh=True):
        return
    set_status(number, "Someday")


def flake(a):
    if a.prefix not in SOURCE:
        sys.exit(f"unknown prefix {a.prefix}; one of {', '.join(sorted(SOURCE))}")
    check = flake_check(a.check)
    if not check:
        sys.exit("name the check: its failing line as the job printed it")
    if not RUN_URL.match(a.run):
        sys.exit(f"the run is the failed run's address, https://github.com/{REPO}/actions/runs/<id>")
    run = run_id(a.run)
    # The REST listing, not `gh issue list --label`, which goes through the
    # search index: an issue filed minutes ago can be missing from that, and
    # the next record of the same check would file a second issue.
    listed = gh("api", "--paginate", f"repos/{REPO}/issues?labels={FLAKY}&state=all&per_page=100",
                "--jq", ".[] | select(.pull_request == null) | {number, state, body}")
    issues = [json.loads(line) for line in listed.splitlines() if line.strip()]
    for i in issues:
        i["state"] = (i.get("state") or "").upper()
    hit = flake_issue(issues, check)
    if hit is None:
        body = (f"{flake_marker(check)}\n\n{FLAKED} {a.run} - the first time.\n\n"
                "This check failed on something its change could not reach, and the failed run was "
                "repeated. Every later rerun of the same check is recorded here, with its run, by "
                "`file.py flake`; the third moves this to *Now*, to be fixed or rewritten to wait on "
                "the condition it means rather than on a timeout (AF-106).")
        title = check if len(check) <= 80 else check[:79].rstrip() + "…"
        number = new(argparse.Namespace(
            prefix=a.prefix, title=f"Flaky check: {title}", size="?", status="Someday", body=body,
            body_file=None, where=a.where, decision=False, labels=[FLAKY]))
        print(f"#{number} flaked 1 time")
        return
    number = hit["number"]
    seen = gh("issue", "view", str(number), "--repo", REPO, "--json", "comments", as_json=True)
    records = flake_records(hit.get("body"), seen.get("comments") or [])
    # Run again for a run already recorded - a fork restarted between the
    # record and the rerun, or a status write refused after the comment
    # landed - writes no second record: it only finishes the status.
    own = recorded(records, run)
    again = bool(own)
    reopen = hit.get("state") != "OPEN"
    if reopen and again and not any("Reopened:" in r for r in own):
        # Recorded while the issue was open, and the issue closed by a fix
        # since: evidence from before the fix, which reopens nothing.
        print(f"#{number} is closed, and this run was recorded before it closed: nothing written")
        return
    if not again:
        note = f"{FLAKED} {a.run} - {len(records) + 1} times now."
        if reopen:
            gh("issue", "reopen", str(number), "--repo", REPO, "--comment",
               note + " Reopened: it was closed, and the check has failed the same way since.")
        else:
            gh("issue", "comment", str(number), "--repo", REPO, "--body", note)
        records.append(note)
    elif reopen:
        # This run's own record is the one that reopened the issue, and the
        # reopen itself did not land (`gh issue reopen --comment` comments
        # first): finish it.
        gh("issue", "reopen", str(number), "--repo", REPO)
    count = len(records)
    urgent = count >= FLAKE_LIMIT or reopen or any("Reopened:" in r for r in records)
    if urgent:
        set_status(number, "Now")
    else:
        on_board(number)
    print(f"#{number} flaked {count} times" + (", this run already recorded" if again else "")
          + (", reopened" if reopen else "")
          + (", at Now: fix it, or make it wait on its condition" if urgent else ""))


BLOCKED_BY = """mutation($issue: ID!, $blocker: ID!) {
  addBlockedBy(input: {issueId: $issue, blockingIssueId: $blocker}) { clientMutationId }
}"""


def blocked_by(a):
    # Once each, in the order given: a repeated number would be written
    # twice, and the second write fails after the first has landed.
    a.numbers = list(dict.fromkeys(a.numbers))
    if a.on in a.numbers:
        sys.exit(f"#{a.on} cannot wait on itself")
    issues = {}
    for n in [a.on, *a.numbers]:
        issues[n] = gh("issue", "view", str(n), "--repo", REPO, "--json", "id,state,title", as_json=True)
    # Every read before any write: a dependency on a closed issue is already
    # lifted, and a wrong number caught on the third of three would leave two
    # written that the person never meant.
    shut = [n for n, i in issues.items() if i["state"] != "OPEN"]
    if shut:
        sys.exit("closed, so nothing to wait on or for: " + ", ".join(f"#{n}" for n in shut))
    loop_cache.drop("queue")
    for n in a.numbers:
        gh("api", "graphql", "-f", f"query={BLOCKED_BY}",
           "-f", f"issue={issues[n]['id']}", "-f", f"blocker={issues[a.on]['id']}")
        print(f"#{n} blocked by #{a.on}")


def rank_after(rows, number, how, other=None, moving=()):
    """The issue number `number` should sit directly after once moved, or
    None for the top of its status. `rows` is next.py's board_rows(), in the
    board's order; `moving` names the rest of a run, which is lifted out with
    `number`, so a run sent to the bottom ends at the bottom. Refuses a move
    across statuses: that is `status`."""
    status = dict(rows).get(number)
    if status is None:
        sys.exit(f"#{number} is not on the board")
    lifted = {number, *moving}
    column = [n for n, s in rows if s == status and n not in lifted]
    if how == "top":
        return None
    if how == "bottom":
        return column[-1] if column else None
    if other == number:
        sys.exit(f"#{number} cannot be ranked against itself")
    if dict(rows).get(other) != status:
        sys.exit(f"#{other} is not in {status!r} with #{number}; move #{number} with `status` first")
    at = column.index(other)
    if how == "after":
        return other
    return column[at - 1] if at else None


RANK = """mutation($project: ID!, $item: ID!, $after: ID) {
  updateProjectV2ItemPosition(input: {projectId: $project, itemId: $item, afterId: $after}) {
    clientMutationId
  }
}"""


def rank_plan(rows, numbers, how, other=None):
    """[(issue number, the number it goes directly after, or None for the
    top)], the writes that put `numbers` in that order: the first where `how`
    and `other` say, each of the rest after the one before. A write whose
    issue already sits there is left out, so a run that is already in order
    is no writes at all."""
    if len(set(numbers)) != len(numbers):
        sys.exit("an issue is named twice in one run")
    first, rest = numbers[0], numbers[1:]
    if other in rest:
        sys.exit(f"#{other} is one of the issues being ranked, so it cannot be where they go")
    anchor = rank_after(rows, first, how, other, moving=rest)
    status = dict(rows)[first]
    for n in rest:
        if n not in dict(rows):
            sys.exit(f"#{n} is not on the board")
        if dict(rows).get(n) != status:
            sys.exit(f"#{n} is not in {status!r} with #{first}; one run is one status")
    order = [n for n, s in rows if s == status]
    plan = []
    for n in numbers:
        moved = [m for m in order if m != n]
        moved.insert(moved.index(anchor) + 1 if anchor is not None else 0, n)
        if moved != order:
            plan.append((n, anchor))
            order = moved
        anchor = n
    return plan


def rank(a):
    how = "top" if a.top else "bottom" if a.bottom else "after" if a.after else "before"
    proj_id, items = next_py.board_items(ids=True)
    plan = rank_plan([(n, s) for n, s, *_ in items], a.numbers, how, a.after or a.before)
    ids = {n: i for n, _, i, *_ in items}
    if not plan:
        print("already in that order; nothing moved")
        return
    for k, (number, after) in enumerate(plan):
        if k:
            time.sleep(RANK_SPACING)
        args = ["api", "graphql", "-f", f"query={RANK}", "-f", f"project={proj_id}", "-f", f"item={ids[number]}"]
        if after is not None:
            args += ["-f", f"after={ids[after]}"]
        ok, err = gh_try(*args)
        if not ok:
            # Never retried here: against the limiter a second attempt
            # extends the block `[D-27]`. Every issue of the run above this
            # one is in place; from this one on, none can be counted on to
            # be, since each goes after the one before. A rerun skips what
            # is placed.
            left = ", ".join(f"#{n}" for n in a.numbers[a.numbers.index(number):])
            when = ("once the limiter has cleared" if gh_preflight.LIMITER.search(err or "")
                    else "once the cause is fixed; waiting will not clear this one")
            sys.exit(f"{err or 'gh api graphql failed'}\nnot yet in place: {left}; "
                     f"run the same command again {when}")
        loop_cache.drop("queue")
        print(f"#{number} ranked " + (f"after #{after}" if after is not None else "first"), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("prefix")
    n.add_argument("title")
    n.add_argument("--size", required=True)
    n.add_argument("--status", help="Someday by default; Now, at the top under any alarm, for LV")
    n.add_argument("--body")
    n.add_argument("--body-file")
    n.add_argument("--where", help="comma-separated file paths the work would touch")
    n.add_argument("--decision", action="store_true")
    s = sub.add_parser("status")
    s.add_argument("numbers", type=int, nargs="+", metavar="number")
    s.add_argument("status")
    for name in ("blocked", "decision", "decline", "decided"):
        q = sub.add_parser(name)
        q.add_argument("number", type=int)
        q.add_argument("reason")
    b = sub.add_parser("blocked-by")
    b.add_argument("numbers", type=int, nargs="+", metavar="number")
    b.add_argument("--on", type=int, required=True, metavar="N", help="the issue they wait for")
    r = sub.add_parser("rank")
    r.add_argument("numbers", type=int, nargs="+", metavar="number")
    where = r.add_mutually_exclusive_group(required=True)
    where.add_argument("--top", action="store_true")
    where.add_argument("--bottom", action="store_true")
    where.add_argument("--after", type=int, metavar="N")
    where.add_argument("--before", type=int, metavar="N")
    f = sub.add_parser("flake")
    f.add_argument("check", help="the failing check, as the job printed it")
    f.add_argument("run", help="the failed run's address")
    f.add_argument("--prefix", default="PM", help="the id prefix a new issue is filed under")
    f.add_argument("--where", help="the test file that holds the check")
    a = p.parse_args()
    if a.cmd == "new":
        new(a)
    elif a.cmd == "status":
        set_statuses(a.numbers, a.status)
    elif a.cmd == "blocked":
        mark(a, "blocked", "Blocked")
    elif a.cmd == "decision":
        mark(a, "decision", "Decision needed")
    elif a.cmd == "decline":
        decline(a)
    elif a.cmd == "decided":
        decided(a)
    elif a.cmd == "blocked-by":
        blocked_by(a)
    elif a.cmd == "rank":
        rank(a)
    elif a.cmd == "flake":
        flake(a)


if __name__ == "__main__":
    main()
