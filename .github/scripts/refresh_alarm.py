#!/usr/bin/env python3
"""Keep one issue open while the refresh is failing, and one while the data
is behind the calendar (SD-35); one while a release is due (AF-183); and
one while a title the arithmetic has decided is not on the record (LV-16).

    refresh_alarm.py failure     refresh.yml's `report` job, every run
    refresh_alarm.py freshness   the same job, every run
    refresh_alarm.py title       the same job, every run
    refresh_alarm.py release     refresh.yml's `release` job, every run the
                                 gate lets through

From 2026-10-02 09:00 every run of refresh.yml failed - sixteen of them by
2026-10-05 - and nobody knew for three days, because a failed scheduled run
tells only whoever last touched the workflow, and the check date on the site
tells only someone who goes and looks at it. Both halves here say so where a
person is told without looking: an issue, assigned to the repository's
owner, which GitHub notifies.

AN ITEM OF THE QUEUE (AF-89)
    Assigned is a person told; it is not work taken. #965 was assigned and
    sat three days through nine failing runs, because the loop's queue is
    the Lap Ledger board and an issue there is returned only with an item
    id in its title and a queue status. So an alarm is opened as an item:
    `AF-n: ` before its title, the next number after the highest AF id in
    use, and the `source:` and `size:` labels `file.py new` gives one. The
    status is not written here. The project's own automation adds a new
    issue to the board with no status, and this job's token cannot write a
    user-owned board at all; `next.py` reads an open alarm with no status,
    or not on the board, as *Now*, at the top of it, so the next loop fork
    takes it first (AF-111, ruled on #970). One at *Now* heads it too,
    whoever set it (AF-112): a person who wants it lower gives it *Next* or
    *Someday*, which is obeyed.

    The id costs an issue-list read. If that read fails the alarm opens
    without one rather than not at all - a person told is the half that
    must not fail - and `next.py` and `precheck.sh` take it by `#n`.

    Never closed by a pull request. The body says so to whoever picks it up:
    the first run that lands, holding nothing back, closes it, which is the
    only proof the fix worked, and a PR names it `Refs #n`. `precheck.sh`
    refuses a `Closes`.

ONE ISSUE EACH, NEVER ONE PER RUN
    The refresh runs every three hours, and a failing run does not stamp the
    check date, so the gate lets every one of them through: a failure that
    lasts a day is eight failed runs. Each half finds its issue by label.
    While it stays open a repeat of the same failure only rewrites the body
    (the latest run, and how many have failed); a comment, which notifies,
    is added only when what is failing changes. The state that tells the two
    apart rides in a marker at the foot of the body, not in a file, because
    nothing else survives from one run to the next.

    failure    opened by a run in which any job failed or timed out, or
               which held back a race's rows that failed a check (AF-90),
               or which finds the refresh's own pull request refused by CI;
               closed by the first run after it whose `land` job passes
               with nothing held back, while that pull request has no
               refused CI run. A run the
               gate stopped, or one a person cancelled, says nothing about
               the pipeline either way and leaves the issue as it is.
    freshness  refresh_health.py's verdict on what is committed, on every
               run, including the runs the gate stops: open while it finds
               a race late, closed when it finds none. It reads no output of
               the refresh, so a refresh that never runs at all - disabled,
               or broken before its first step - is still caught here as
               soon as a race goes unreported.

A RELEASE DUE (AF-183)
    release    tools/release_due.py's verdict on the newest v* tag's f1.db
               against the one committed: open while any of its four
               criteria fires, closed by the first run that finds none,
               which a release tagged from main brings.
               A comment, which notifies, only when what fires changes.
    It is not an alarm of the loop's. Releasing is the maintainer's push of
    a tag, which nothing in a workflow or a loop fork makes, so the issue
    takes the id and queue labels the other two do and `decision` beside
    them: `next.py` prints it among the decisions and never returns it as
    next, wherever it is placed. Nor is it one of next.py's ALARMS, which
    would put it at the head of *Now* for a fork that cannot act on it.
    Where there is nothing to compare against - no tag, or the tag's f1.db
    unreadable - the step fails and the issue is left as it is: a check
    that cannot see is not a check that found nothing. A failed `release`
    job is one of the results `failure` reads, so it raises the
    refresh-failing alarm like any other job's (review on #1434).

A TITLE DECIDED, NOT RECORDED (LV-16)
    title      tools/title_decided.py's unrecorded() on the committed f1.db:
               open while a title the arithmetic has decided with rounds
               still to run has no champion in `seasons`, closed by the
               first run that finds none. A comment only when what is
               missing changes.
    verify.py asks the same question and only warns, because a failure
    would hold back the very race that decided the title until somebody
    had sourced the sentence saying so; but a warning prints in a job log
    nobody reads during an unattended refresh. This says it where a person
    is told. It is a live-data item, not an alarm of the loop's: `LV-n`
    and the labels `file.py new LV` gives a one-row fix, and not one of
    next.py's ALARMS, so it waits unplaced until a person gives it a
    status. Its fix is gated by verify.py, which refuses a champion the
    arithmetic does not bear out, so unlike an alarm a pull request that
    records the champion may close it.

THE PULL REQUEST CI REFUSES (SD-36)
    `land` passing means only that the refresh reached its pull request,
    which merges itself once ci.yml's required checks pass ([D-45]). When
    CI refuses it the pull request stays open and every refresh run is
    green, so nothing above fired: the only signal left was a race going
    three days unreported. So `failure` also reads the open pull request
    from refresh/f1db and the latest ci.yml run on it that has finished,
    and a refused one counts as a failing refresh.

    ci.yml's runs, not the pull request's checks, because `land` rewrites
    the branch on every run that goes ahead - eight a day on a race weekend
    - and the checks on a head pushed a minute ago are still pending. Read
    off the head, a refusal would be replaced by a pending check before any
    run saw it. ci.yml's jobs are main's required checks, all four of them.
    A cancelled CI run is one a newer push superseded (ci.yml cancels in
    progress on pull requests) and says nothing, unless nothing is newer,
    in which case it is a job that hit its timeout.

    Only this repository's own: a branch name is not an identity. Anyone
    can open a pull request from a fork's `refresh/f1db`, and ci.yml runs
    on it from the fork's copy of the workflow, so matched by name a
    stranger's run could raise the alarm, hide a real refusal, or write
    its own job names into the issue (security review on #812).

Needs GH_TOKEN (the workflow's own token, with issues: write, actions: read
and pull-requests: read - never the refresh App's; `release` and `title`
need only issues: write), GH_REPO, RUN_ID, RUN_URL and OWNER; for `failure`, the
four jobs' results as GATE, REFRESH, LAND and RELEASE, and HELD, the line
tools/refresh_hold.py wrote if the run held rows back.
"""
import json
import os
import re
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import refresh_health  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Greedy to the ` -->` that closes the marker, so a brace inside a step's
# name cannot end the JSON early. json.dumps writes it on one line.
MARK = re.compile(r"<!-- refresh-alarm (\{.*\}) -->")

FAILING = dict(label="refresh-failing", colour="B60205",
               description="refresh.yml is failing; opened and closed by the workflow",
               title="The refresh from F1DB is failing")
# What land-refresh.sh pushes and opens its pull request from, and the
# workflow whose jobs are main's required checks.
BRANCH = "refresh/f1db"
CI = "ci.yml"
REFUSED = ("failure", "timed_out", "startup_failure")

LATE = dict(label="results-late", colour="D93F0B",
            description="A race has gone unreported past its date; opened and closed by refresh.yml",
            title="Results are behind the calendar")

DUE = dict(label="release-due", colour="0E8A16",
           description="A release is due; opened and closed by refresh.yml",
           title="A release is due")

DECIDED = dict(label="title-decided", colour="5319E7",
               description="A title the arithmetic has decided is not on the record; "
                           "opened and closed by refresh.yml",
               title="A title the arithmetic has decided is not on the record")

# What makes an alarm an item of the queue. AF is the maintainer's prefix,
# and an alarm is the maintainer's defect; `file.py new AF` labels it so.
# Its size is unknown until somebody reads the run.
PREFIX = "AF"
QUEUE_LABELS = ("source: maintainer", "size: ?")
# The release-due issue's: a person's to act on, so next.py never returns it.
DUE_LABELS = QUEUE_LABELS + ("decision",)
# The title-decided issue's: a live-data finding, as `file.py new LV` files
# one, and a one-row fix in data/seasons.py with its source.
DECIDED_PREFIX = "LV"
DECIDED_LABELS = ("source: live data", "size: XS")


# ------------------------------------------------------------- the decisions

def failure_action(results, is_open, refused=False, held=False):
    """'open', 'update', 'close' or None, from the jobs' results,
    whether CI is refusing the refresh's pull request, and whether the run
    held back a race's rows (AF-90).

    `cancelled` counts as failing. The report job does not run in a run a
    person cancelled (`!cancelled()`), so a job cancelled in a run it does
    run in is one that hit its timeout-minutes - a hung fetch is a failure.
    A `land` that passed does not close the issue while CI refuses what it
    landed: it reached a pull request that will never merge. Nor does one
    that held rows back: the rest landed, and the rows that failed have not,
    which is a failure still to fix (AF-90)."""
    if refused or held or {"failure", "cancelled"} & set(results.values()):
        return "update" if is_open else "open"
    if results.get("land") == "success" and is_open:
        return "close"
    return None


def own_runs(repo, api_runs):
    """The REST API's workflow runs reduced to the fields refused_run()
    reads, keeping only those whose head is in `repo`."""
    return [dict(databaseId=r["id"], status=r.get("status"), conclusion=r.get("conclusion"),
                 createdAt=r.get("created_at", ""), url=r.get("html_url"))
            for r in api_runs
            if (r.get("head_repository") or {}).get("full_name") == repo]


def refused_run(pr, runs):
    """The ci.yml run that settles whether CI refuses the pull request,
    if it does, else None.

    `runs` newest first, as the REST API gives them. Only runs since the
    pull request was opened count: the branch is deleted on merge and
    reused by the next refresh, so older runs belong to a pull request that
    has already merged. The first finished run decides, skipping a
    cancelled one that a newer run superseded."""
    newer = False
    for run in runs:
        if run.get("createdAt", "") < pr["createdAt"]:
            break
        if run.get("status") != "completed":
            newer = True
            continue
        conclusion = run.get("conclusion")
        if conclusion == "cancelled" and newer:
            continue
        if conclusion in REFUSED or conclusion == "cancelled":
            return run
        return None
    return None


def freshness_action(problems, is_open):
    if problems:
        return "update" if is_open else "open"
    return "close" if is_open else None


def held_text(raw):
    """HELD as the body may carry it, or None. With no `<` or `>` at all:
    the state marker is found by the first `<!-- refresh-alarm` in the
    body, HELD comes from the refresh, and stripping only `<!--` and `-->`
    rebuilds one from `<!<!---->--` (confirmation review of #997)."""
    return raw.replace("<", "").replace(">", "").strip() or None


def read_mark(body):
    """The state a previous run left at the foot of the body, or {}."""
    m = MARK.search(body or "")
    try:
        return json.loads(m.group(1)) if m else {}
    except ValueError:
        return {}


def with_mark(text, state):
    return f"{text}\n\n<!-- refresh-alarm {json.dumps(state, sort_keys=True)} -->\n"


def bullets(items):
    return "\n".join(f"- {i}" for i in items)


def next_ident(titles, prefix=PREFIX):
    """The next unused id for `prefix` among these issue titles, the rule
    `next.py --next-id` keeps. That also reads docs/LANDED.md, which this
    job does not check out; the archive's AF entries stop at AF-04 and its
    LV entries at LV-04, below the highest AF and LV issue, so for these two
    prefixes the titles alone give the same.

    None when no title carries the prefix. This repository has used AF and
    LV ids for years, so a list without one is a list that did not read
    whole, and numbering from it would hand out `AF-01` again."""
    used = [int(m.group(1)) for t in titles
            for m in [re.match(rf"^{prefix}-(\d+): ", t)] if m]
    return f"{prefix}-{max(used) + 1:02d}" if used else None


def number_of(url):
    """The issue number at the end of the URL `gh issue create` prints."""
    m = re.search(r"/issues/(\d+)\s*$", url or "")
    return m.group(1) if m else None


# Said in both bodies, to whoever takes the alarm off the queue. It is the
# maintainer's own note on #965, made the body's so it is there every time.
PICKING_UP = (
    "**For whoever picks this up.** It is an item of the queue, under *Now*. Do not "
    "close it by hand, and do not put `Closes #n` in a pull request: this job "
    "closes it on the first run that {proof}, which is the only proof the fix "
    "worked. Name it in the pull request as `Refs #n`. Work from the latest run's "
    "log. If the cause is upstream - F1DB has not published yet - there is nothing "
    "to fix here: mark it blocked and leave it to close itself.")
# What "nothing to fix yet" means for the failure alarm, whose fix is proved
# only by a later run. One run at a time is all refresh.yml allows, and a
# second queued behind the first proves nothing the first does not.
NOT_YET = (
    " If no run has failed since the fix merged, there is nothing to fix yet: "
    "if a run of refresh.yml is queued or in progress, leave this to it; if none "
    "is, start one with `gh workflow run refresh.yml`. Either way, skip the item.")
# The results-late alarm is proved later than that (AF-113). `report` reads
# f1.db as it was at the run's own commit, and the results a run fetches reach
# `main` only through the refresh pull request it opens, which land-refresh.sh
# sets to merge itself once CI passes - so the run after a working fix still
# finds the race late, and only a run that starts after that merge can close it.
NOT_YET_LATE = (
    " Once a fix has merged, there is nothing to fix yet until a run that started "
    "after the results reached `main` still finds the race late: each run reads "
    "the database as it was when it started, so the run that fetches the results "
    "finds the race late too, and the refresh pull request carrying them merges "
    "itself only once CI passes. Until then, if a run of refresh.yml is queued or "
    "in progress, or the refresh pull request carrying the results is open, leave "
    "this to them: a run started before that pull request merges proves nothing, "
    "and restarts its CI. If neither is, start one with `gh workflow run "
    "refresh.yml`. Either way, skip the item.")


def failure_body(failing, run_url, when, count, first, refusal=None, held=None):
    """`failing` is this run's failed steps, or None when this run passed
    and only the pull request is failing; `refusal` is (where, steps): the
    pull request and the CI run refusing it, and that run's failed steps;
    `held` the line refresh_hold.py wrote when the run held rows back."""
    if failing is None and not refusal and held:
        parts = [
            "The scheduled refresh of the harvest from F1DB is holding rows back. "
            "The rows F1DB published for one race in one file failed a check, so "
            "they were left out and everything else was published (AF-90). They "
            "reach the database only when a run finds they pass."]
    else:
        parts = [
            "The scheduled refresh of the harvest from F1DB is failing. Until it lands, "
            "nothing new reaches the database and lapledger.org keeps the last snapshot "
            "that did."]
    if failing is not None:
        parts.append("**What failed in the latest run:**\n"
                     + (bullets(failing) or "- (the run's jobs could not be read)"))
    if held:
        parts.append("**Held back by the latest run:** " + held.replace("`", "'") + "\n"
                     "`harvest/held.txt` and an open `known_gaps` row record the hold. "
                     "Every run that rebuilds tries the rows again: if they are wrong, "
                     "a run after F1DB corrects them publishes them; if the check is "
                     "wrong, correct it, and the first run after that merges publishes "
                     "them. Never empty `harvest/held.txt` by hand.")
    if refusal:
        where, steps = refusal
        parts.append("**CI is refusing the refresh's pull request, which will not merge "
                     f"until it passes:** {where}\n"
                     + (bullets(steps) or "- (the CI run's jobs could not be read)"))
    parts += [
        f"**Latest run to find it failing:** {run_url} ({when})",
        f"**Failing runs since this was opened:** {count}, the first on {first}.",
        "This issue is kept by refresh.yml's `report` job: it is updated on every "
        "failing run, commented on when what is failing changes, and closed by the "
        "first run after it that hands its change to the pull request that merges "
        "itself once CI passes, holding nothing back, while CI is not refusing that "
        "pull request. The run's "
        "log says why; `docs/UPSTREAM.md` says how to check the sync by hand.",
        PICKING_UP.format(proof="lands with nothing held back") + NOT_YET]
    return "\n\n".join(parts)


def release_body(advice, tag, found, run_url):
    """`found` is release_due.criteria()'s list for `tag` against main, and
    `advice` release_due.advice()'s sentence for it."""
    # Table and column names from the databases, with no `<` or `>`, so
    # none can be read as the state marker below it (security review on
    # #1434, as held_text() for HELD).
    lines = "\n".join(f"- **{name}** {'fires' if fired else 'quiet'}: "
                      + what.replace("<", "").replace(">", "")
                      for name, fired, what in found)
    return (
        f"A release is due. `tools/release_due.py` compares the newest release's "
        f"`f1.db`, {tag}, with the one committed to `main`, and at least one of its "
        f"four criteria fires:\n\n{lines}\n\n"
        f"**To release:** {advice}. `release.yml` builds "
        "and publishes the tag.\n\n"
        f"**Checked by:** {run_url}\n\n"
        "This issue is the maintainer's. A release is a person's push of a tag, and "
        "nothing in a workflow or the backlog loop tags or publishes, so it carries "
        "`decision` and `next.py` never hands it to a loop fork. Do not close it by "
        "hand or by a pull request: refresh.yml's `release` job closes it on the first "
        "run after the tag that finds nothing due against it, and until then rewrites "
        "this body on every run, commenting only when what fires changes.")


def title_body(found, run_url):
    """`found` is [(year, kind, name)], one per title decided and not
    recorded."""
    # Names arrive through plain_name(), so none can be read as the state
    # marker or notify anybody.
    lines = "\n".join(f"- **{year} {kind}' title:** {name}"
                      for year, kind, name in found)
    return (
        "The arithmetic has decided a title that the database does not record yet. "
        "`tools/title_decided.py` finds, in the `f1.db` committed to `main`, a season "
        "being run in which nobody can reach or equal the leader with what is still "
        f"to be won, and no champion named in `seasons`:\n\n{lines}\n\n"
        "**To record it:** name the champion on the season's row in `data/seasons.py` "
        "(`drivers_champion`, or `constructors_champion`), with a source that says the "
        "title is decided, and leave every final figure NULL until the last round. "
        "`verify.py` refuses a champion the arithmetic does not bear out and a final "
        "figure before the last round; it only warns while the champion is missing, "
        "so the refresh is never held back for it.\n\n"
        f"**Checked by:** {run_url}\n\n"
        "This issue is kept by refresh.yml's `report` job, which asks on every run, "
        "rewrites this body, comments only when what is missing changes, and closes "
        "it on the first run that finds every decided title on the record. A pull "
        "request that records the champion may close it with `Closes #n`.")


def freshness_body(report, run_url):
    return (
        f"{report}\n\n"
        f"**Checked by:** {run_url}\n\n"
        "This is measured against the race dates, not against when the refresh last "
        "ran, so it says the same thing whether or not the refresh is running. It is "
        "kept by refresh.yml's `report` job, which runs "
        "`.github/scripts/refresh_health.py` on every run and closes this issue on the "
        "first run that finds no race late.\n\n"
        + PICKING_UP.format(proof="finds no race late") + NOT_YET_LATE)


# ---------------------------------------------------------------- the effects

def gh(*args, check=True):
    out = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    if check and out.returncode:
        sys.exit(f"gh {' '.join(args[:2])} failed: {out.stderr.strip()}")
    return out


def find(kind):
    gh("label", "create", kind["label"], "--color", kind["colour"],
       "--description", kind["description"], "--force")
    found = json.loads(gh("issue", "list", "--label", kind["label"], "--state", "open",
                          "--json", "number,body", "--limit", "1").stdout)
    return found[0] if found else None


def open_issue(kind, body, labels=QUEUE_LABELS, prefix=PREFIX):
    """Open the alarm, or the title-decided issue, as an item of the queue:
    an id, its labels, assigned.

    Only the issue itself is required. The id, the queue labels and the
    assignee are each added on their own after it, so a failure of any one -
    the id read refused, a label renamed, an owner that cannot be assigned
    (an organisation) - costs that one and never the issue."""
    # The limit is next.py's, and far above the count for its reason: the list
    # is newest first, so one that fell short would drop the oldest ids.
    out = gh("issue", "list", "--state", "all", "--limit", "100000", "--json", "title",
             check=False)
    try:
        ident = None if out.returncode else next_ident(
            (t["title"] for t in json.loads(out.stdout)), prefix)
    except (ValueError, KeyError, TypeError):
        ident = None
    if ident is None:
        print("::warning::no item id for the alarm: the issue list was unreadable or held "
              f"no {prefix} id ({out.stderr.strip() or 'no error'})")
    title = f"{ident}: {kind['title']}" if ident else kind["title"]
    url = gh("issue", "create", "--title", title, "--label", kind["label"],
             "--body", body).stdout.strip()
    number = number_of(url)
    if number is None:
        print(f"::warning::could not read the new alarm's number from {url!r}; "
              "it is neither labelled for the queue nor assigned")
        return
    # Assigned, so the owner is told whether or not they watch the repository.
    for extra in (("--add-assignee", os.environ["OWNER"]),
                  *(("--add-label", lb) for lb in labels)):
        r = gh("issue", "edit", number, *extra, check=False)
        if r.returncode:
            print(f"::warning::#{number}: {' '.join(extra)} failed: {r.stderr.strip()}")


def failed_steps(jobs, only_failed=False):
    """['`job`: step'] for every failed step of these jobs.

    With `only_failed`, a cancelled job is named only when none failed: a
    matrix cancels its sibling when one leg fails, and naming the sibling
    would send whoever reads it to a job that did nothing wrong."""
    def name(text):
        return str(text).replace("`", "'")   # cannot close the code span
    bad = ("failure", "cancelled")
    if only_failed and any(j.get("conclusion") == "failure" for j in jobs):
        bad = ("failure",)
    found = []
    for job in jobs:
        if job.get("conclusion") not in bad:
            continue
        steps = [name(s["name"]) for s in job.get("steps", []) if s.get("conclusion") in bad]
        found += [f"`{name(job['name'])}`: {s}" for s in steps] or [f"`{name(job['name'])}`"]
    return found


def failing_steps(run_id, only_failed=False):
    """failed_steps() for a run by id, or [] if unreadable."""
    out = gh("run", "view", str(run_id), "--json", "jobs", check=False)
    if out.returncode:
        return []
    return failed_steps(json.loads(out.stdout)["jobs"], only_failed)


class Unreadable(Exception):
    pass


def read_json(*args, lines=False):
    """gh's output as JSON, or with `lines` one JSON value per line."""
    out = gh(*args, check=False)
    if out.returncode:
        raise Unreadable(f"gh {' '.join(args[:2])}: {out.stderr.strip()}")
    if lines:
        return [json.loads(line) for line in out.stdout.splitlines() if line.strip()]
    return json.loads(out.stdout)


def refusal():
    """(where, steps, signature) when CI is refusing the refresh's open
    pull request, else None. Raises Unreadable when the pull request or
    its CI runs cannot be read: a check that cannot see is not a check
    that found nothing."""
    prs = [p for p in read_json("pr", "list", "--head", BRANCH, "--base", "main",
                                "--state", "open", "--limit", "100",
                                "--json", "number,url,createdAt,isCrossRepository")
           if not p.get("isCrossRepository")]
    if not prs:
        return None
    pr = prs[0]
    # The REST API, because `gh run list` does not say whose head a run is.
    # Every run since the pull request was opened, every page of them, so
    # no number of a stranger's runs can push the refresh's own out of a
    # window before own_runs() has seen it.
    api = read_json("api", "--paginate", "--jq", ".workflow_runs[]",
                    f"repos/{{owner}}/{{repo}}/actions/workflows/{CI}/runs"
                    f"?branch={BRANCH}&event=pull_request&per_page=100"
                    f"&created=%3E%3D{pr['createdAt']}", lines=True)
    run = refused_run(pr, own_runs(os.environ["GH_REPO"], api))
    if not run:
        return None
    steps = failing_steps(run["databaseId"], only_failed=True)
    where = f"#{pr['number']} ({pr['url']}), in {run['url']}"
    return where, steps, f"#{pr['number']} " + (" / ".join(steps) or "unknown")


def now_utc():
    return refresh_health.dt.datetime.now(refresh_health.dt.timezone.utc)


def failure():
    results = {k.lower(): os.environ.get(k, "")
               for k in ("GATE", "REFRESH", "LAND", "RELEASE")}
    held = held_text(os.environ.get("HELD", ""))
    print(f"job results: {results}; held back: {held or 'nothing'}")
    issue = find(FAILING)
    # Unreadable, the rest still runs - this run's own failure is recorded -
    # but nothing is closed on a question that went unanswered, and the step
    # fails at the end so the run says so.
    unreadable = None
    try:
        refused = refusal()
    except Unreadable as e:
        refused, unreadable = None, str(e)
    print(f"refresh pull request: {unreadable or ('refused by CI' if refused else 'not refused')}")
    action = failure_action(results, issue is not None, refused is not None, held is not None)
    if unreadable and action == "close":
        action = None
    run_url = os.environ["RUN_URL"]
    if action == "close":
        gh("issue", "close", str(issue["number"]), "--comment",
           f"{run_url} passed, as far as handing its change to the pull request that "
           "merges itself once CI passes, held nothing back, and CI is not refusing that "
           "pull request. Closing.")
    elif action:
        run_failed = bool({"failure", "cancelled"} & set(results.values()))
        failing = failing_steps(os.environ["RUN_ID"]) if run_failed else None
        state = read_mark(issue["body"]) if issue else {}
        when = now_utc().strftime("%Y-%m-%d %H:%M UTC")
        first = state.get("first", when[:10])
        count = state.get("count", 0) + 1
        # No run URL in the signature: a pull request refused the same way
        # run after run is one failure, and comments only when it changes.
        signature = " | ".join(
            ([" / ".join(failing) or "unknown"] if failing is not None else [])
            + ([f"held: {held}"] if held else [])
            + ([refused[2]] if refused else []))
        body = with_mark(failure_body(failing, run_url, when, count, first,
                                      refused[:2] if refused else None, held),
                         dict(signature=signature, count=count, first=first))
        if action == "open":
            open_issue(FAILING, body)
        else:
            gh("issue", "edit", str(issue["number"]), "--body", body)
            if signature != state.get("signature"):
                changed = (failing or []) + ([f"Held back: {held}"] if held else []) + (
                    [f"CI on the refresh's pull request: {s}" for s in refused[1]] if refused else [])
                gh("issue", "comment", str(issue["number"]), "--body",
                   f"What is failing has changed, as of {run_url}:\n\n"
                   + (bullets(changed) or "- (the jobs could not be read)"))
    print(f"failure issue: {action or 'nothing to do'}")
    if unreadable:
        sys.exit(f"::error::could not read the refresh's pull request or its CI: {unreadable}")


def freshness():
    today = refresh_health.today_utc()
    problems, notes = refresh_health.check(os.path.join(ROOT, "f1.db"),
                                           os.path.join(ROOT, "harvest", "race_dates.txt"),
                                           today)
    report = refresh_health.report(problems, notes, today)
    print(report)
    issue = find(LATE)
    action = freshness_action(problems, issue is not None)
    run_url = os.environ["RUN_URL"]
    if action == "close":
        gh("issue", "close", str(issue["number"]), "--comment", f"{report}\n\n({run_url})")
    elif action:
        keys = sorted(k for k, _ in problems)
        body = with_mark(freshness_body(report, run_url), dict(keys=keys))
        if action == "open":
            open_issue(LATE, body)
        else:
            before = read_mark(issue["body"]).get("keys")
            gh("issue", "edit", str(issue["number"]), "--body", body)
            if keys != before:
                gh("issue", "comment", str(issue["number"]), "--body",
                   "What is late has changed:\n\n" + "\n".join(line for _, line in problems))
    print(f"freshness issue: {action or 'nothing to do'}")


def plain_name(name):
    """A name from the database as the issue may carry it: with no `<` or
    `>`, so none can be read as the state marker (as release_body()), and
    no `@`, so none can mention a GitHub user in the body or the comment
    (security review on #1479)."""
    return str(name).replace("<", "").replace(">", "").replace("@", "")


def champion_name(con, kind, ident):
    """A champion's name for the issue, or the id where it has none."""
    table, column = (("drivers", "full_name") if kind == "drivers"
                     else ("constructors", "name"))
    row = con.execute(f"SELECT {column} FROM {table} WHERE id = ?", (ident,)).fetchone()
    return row[0] if row and row[0] else ident


def title():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import title_decided
    con = sqlite3.connect(os.path.join(ROOT, "f1.db"))
    found = [(year, kind, plain_name(champion_name(con, kind, ident)))
             for year, kind, ident in title_decided.unrecorded(con)]
    con.close()
    for year, kind, name in found:
        print(f"{year} {kind}: {name} decided, not recorded")
    issue = find(DECIDED)
    action = freshness_action(found, issue is not None)
    run_url = os.environ["RUN_URL"]
    if action == "close":
        gh("issue", "close", str(issue["number"]), "--comment",
           f"Every title the arithmetic has decided is on the record. ({run_url})")
    elif action:
        keys = [f"{year} {kind}: {name}" for year, kind, name in found]
        body = with_mark(title_body(found, run_url), dict(keys=keys))
        if action == "open":
            open_issue(DECIDED, body, DECIDED_LABELS, DECIDED_PREFIX)
        else:
            before = read_mark(issue["body"]).get("keys")
            gh("issue", "edit", str(issue["number"]), "--body", body)
            if keys != before:
                gh("issue", "comment", str(issue["number"]), "--body",
                   "What is decided and not recorded has changed:\n\n" + bullets(keys))
    print(f"title issue: {action or 'nothing to do'}")


def release():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import release_due
    version, tag, found = release_due.check()
    if isinstance(found, str):
        sys.exit(f"::error::no release to compare against, so nothing is opened or "
                 f"closed: {found}")
    print("\n".join(release_due.report(version, tag, found)))
    fired = [name for name, hit, _ in found if hit]
    issue = find(DUE)
    action = freshness_action(fired, issue is not None)
    run_url = os.environ["RUN_URL"]
    if action == "close":
        gh("issue", "close", str(issue["number"]), "--comment",
           f"Nothing is due against {tag}: none of the four criteria fires. ({run_url})")
    elif action:
        signature = f"{tag}: " + ", ".join(fired)
        body = with_mark(release_body(release_due.advice(version, tag), tag, found, run_url), dict(signature=signature))
        if action == "open":
            open_issue(DUE, body, DUE_LABELS)
        else:
            before = read_mark(issue["body"]).get("signature")
            gh("issue", "edit", str(issue["number"]), "--body", body)
            if signature != before:
                gh("issue", "comment", str(issue["number"]), "--body",
                   f"What makes a release due has changed: against {tag}, "
                   + ", ".join(fired) + f" now fire{'s' if len(fired) == 1 else ''}.")
    print(f"release issue: {action or 'nothing to do'}")


if __name__ == "__main__":
    {"failure": failure, "freshness": freshness, "title": title,
     "release": release}[sys.argv[1]]()
