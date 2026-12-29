#!/usr/bin/env python3
"""Read the plan's usage before an item, and say whether the loop should start one.

    python3 .claude/skills/backlog-loop/loop_usage.py [--loop]

    `--loop` is what the driver's step 2 passes: it says the run is the
    loop's own, and its line in progress.log goes under the id `usage`. A
    run without it is somebody checking by hand, and goes under `usage
    (manual)`, so the two cannot be read as the loop contradicting itself
    (2026-10-27, AF-148). The decision and the exit status are the same.

    python3 .claude/skills/backlog-loop/loop_usage.py --start <ID> --size <S> --implementer <M>
    python3 .claude/skills/backlog-loop/loop_usage.py --end <ID> <WORD> --size <S> --implementer <M>
    python3 .claude/skills/backlog-loop/loop_usage.py --costs

    What a fork costs (AF-150). The `usage` lines the driver writes between
    forks measure an item only when both fall in one 5-hour window and both
    are readable, and an item that crossed a reset or started on an
    unreadable window had no figure (#1205). So each fork reads the session window itself
    when it chooses its item (`--start`) and again when it returns (`--end`,
    with its contract word), and each reading is a line in progress.log
    under the fork's id. The end line carries the start reading beside its
    own, so the window either side of a reset is named in one line, and the
    points it cost: exact within one window; a range across one reset, since
    what the old window reached before it reset was not read; a lower bound
    across more than one. The start an end line pairs with is the earliest
    under the same head id and implementer that no end line has closed, so
    a fork the session limit killed before its end line - most of them,
    since a killed fork returns nothing - is counted in the range of the
    fork that finishes the item, not lost from it. A reading that is not
    whole is written `unreadable` with why, never a figure. Neither changes
    a decision, and whatever they read they exit as progress.sh does: 1
    only when the line could not be written. `--costs` reads the end lines
    back and prints each item's cost per implementer, its forks summed,
    then the items by size and implementer, and names any start no end line
    has closed.

    The start line also names the effort the fork runs at, since AF-37: the
    level Claude Code puts in a command's environment as CLAUDE_EFFORT, or
    `not stated` where the agent running the fork sets no such variable.
    D-35 is why it is worth a field.

    Since AF-162 each reading names the weekly window too, as `week N%
    resets <ISO time>` or `week unreadable`, and the end line its cost in
    points of the week, paired and bounded as the session's is. Those
    weekly costs are what the check below gates a size on, and `--costs`
    prints them beside the session's, the figure the check takes for each
    size, and how many items of each size landed in each week - the mix,
    which answers whether the big items are getting done.

WHY THIS EXISTS
    Until AF-108 the loop reacted to a usage limit only after hitting one:
    supervise.py read the limit message a dead session left, slept until the
    reset and started again. A fork the limit killed mid-item left a half-done
    worktree or pull request for the next fork to rediscover, and the
    orientation it had paid for was lost; nothing looked ahead, so the loop
    could start an M item with 5 % of the 5-hour window left, or spend a
    week's allowance in its first two days (docs/DECISIONS.md D-55). This
    looks ahead, before each fork: the driver runs it between items and
    supervise.py before each process it starts.

WHAT IT READS
    The agent's own usage reader, by default `claude -p /usage`, and any other
    agent's through LOOP_USAGE_CMD (AF-118, piece 4 of AF-114). The reader is
    chosen once, in read_text(), and everything after it - the parser, the
    decision, the `--start` and `--end` readings - is the same for both.

    LOOP_USAGE_CMD is a command line, split like a shell's and run without
    one, so no quoting reaches a shell. It prints the same text /usage does,
    on standard output, and exits 0. The adapter's whole contract is two
    lines, one per window, each read whole or not at all:

        Current session: 25% used · resets Oct 14, 10:59pm (Europe/London)
        Current week (all models): 15% used · resets Oct 19, 2:59pm (Europe/London)

    The percentage is points of 100 used, and the reset is a clock reading
    with a zone that resolves, which reset_at() accepts: `resets 1:30pm
    (Europe/London)`, with a date when it is not today. Other lines are
    ignored, and a line missing either part, or a window an agent has no
    figure for, is left out - the adapter prints only what it knows. A
    non-zero exit, no output, a timeout or a command that will not start
    is UNKNOWN. Set but empty, LOOP_USAGE_CMD says this agent has no reader:
    UNKNOWN without running anything, which is how an agent that is not
    Claude Code, on a machine that has `claude` on PATH, avoids being paced
    on Claude's budget. Each agent's budget is its own, and the check reads
    the one that will run the item. An agent with no adapter reads
    UNKNOWN and the loop reacts to a limit when it arrives, as before
    AF-108 `[D-55]`.

    The default adapter is `claude -p /usage --output-format json`, a local command that costs no
    model turn (total_cost_usd 0, probed 2026-10-14 on Claude Code 2.1.299
    under a subscription login). Its `result` is text meant for people:

        Current session: 25% used · resets Oct 14, 10:59pm (Europe/London)
        Current week (all models): 15% used · resets Oct 19, 2:59pm (Europe/London)

    The status line's `rate_limits` and the Agent SDK's usage report carry
    the same figures structured, but neither reaches a headless `claude -p`,
    so the text is what there is. Its wording may change, and the parser
    fails towards "could not read", never towards a number: a line is read
    only whole - the label, a percentage from 0 to 100, and a reset time
    reset_at() accepts - and a window that is not read decides nothing.

WHAT IT DECIDES
    The first word of the first line, and the exit status:

    GO       (exit 0) start an item: `GO <flags> - <why>`. The driver
             passes the flags the line names to the fork and to
             `next.py --implementer`, and the fork to every next.py call
             that chooses. `--large-first` gives the highest-ranked M or L
             in *Now*, then *Next*, the first claim (AF-162); `--max-size M`
             keeps an L out when the windows cover an M and not an L, and
             that line names `until <ISO time>`, when an L may start, which
             the driver pauses until if nothing in the queue is that small.
             A GO with no flags is the week unread, and any size starts in
             queue order, as before AF-162.
    SMALL    (exit 3) start only an XS or S item: `SMALL --max-size S until
             <ISO time> - <why>`, or `--max-size XS`. The driver passes the
             flag to the fork, which passes it to next.py. The time is when
             an M item may start again - the session's reset, or the week's
             pace covering an M, whichever is later - which the driver
             pauses until if nothing in the queue is that small.
    WAIT     (exit 5) start nothing: `WAIT until <ISO time> - <why>`. The
             interactive driver schedules its wake-up for then; the manager
             returns `PAUSE: until <ISO time> - <why>` and supervise.py
             sleeps until it.
    ALARM    (exit 4) start only the refresh alarm the line names:
             `ALARM <ID> until <ISO time> - <why>`, or `ALARM <ID> #<PR> ...`
             when the item is an alarm fork's open pull request to land. The
             time is when ordinary work may start again. The driver gives
             the fork that one id and looks again after it.
    UNKNOWN  (exit 0) usage could not be read - no CLI, an API-key login, a
             wording this does not know. Carry on as before AF-108, reacting
             to a limit when one arrives, and say so.

    The 5-hour window, by what is left of it (points of 100):
      at least M_LEFT      GO - any size the week covers, an L only with
                           its own share left as well (below); 70 (AF-148)
      at least SMALL_LEFT  SMALL - an S item costs about 73,000 fork tokens
                           and an M about 188,000 (AF-88, UR-14), each with
                           reviewer passes of 40,000-130,000 [D-24]
      less                 WAIT until the window resets

    M_LEFT replaced ANY_LEFT (20), which let an M item start with 20 points
    left. Three M forks hit the session limit mid-item: AF-90 (2026-10-14)
    from 45 points left, PM-75 (2026-10-26) from 37 and AF-132 (2026-10-27)
    from 58. M items that finished cost 10 (at least) to 31 points each between the
    `usage` lines either side, and a group of two M items 67, interactive
    use of the same window included. 70 is set above every recorded
    overrun and every recorded cost, and is an estimate from nine figures:
    LOOP_USAGE_M_LEFT moves it, and docs/DECISIONS.md D-55 has the table.
    Nothing here knows an item's size before the fork picks it, so the gate
    is on the whole band: below M_LEFT only an XS or S item starts. An L
    item needs its recorded cost of the session, once EXACT landed L items
    on Opus have one read within a window, and never less than M_LEFT; no L
    item has run since the `usage` lines began (the last two, AF-47 and
    AF-42, are earlier), so until then it needs M_LEFT, as an M does
    (AF-162). A fork finishing an open pull request it inherited is not
    capped by size, as before: the cap governs what is started.

    A session window that is not readable is GO, as before. Of the 24 such
    readings in progress.log, the nine since 2026-10-24 were all taken one
    minute after a 5-hour boundary (the latest 20:01 on 2026-10-27), and
    D-58 records a window's first reading as often not readable: a window
    that has just rolled over has no line yet, and all of it is left. The
    line says so.

    That session is read as a fresh window, 0 % used, when the report is
    known to leave the line out and not merely to have lost it (AF-158):
    Claude Code's own `/usage` report, the weekly line read, and no other
    line that begins `Current` or reports a percentage `used` but a weekly
    one. Claude Code drops a window it has no utilisation for, and an idle
    window that rolled over has none, so nothing is said of it at all. The
    line then reads "session: none yet (fresh window)", and a refresh alarm
    may start on it. A LOOP_USAGE_CMD adapter is never read this way: for
    one a window left out is a figure it has not got. A session line that is
    there and cannot be read whole, a reworded window, or any other line
    reporting a percentage used (a spend limit's too: that fails towards
    unread) is not this: the session stays unread, as below.

    The weekly window is spread evenly over the seven days to its reset: the
    loop may have used the elapsed fraction of the week's allowance, plus
    SLACK points, and no more. Ahead of that pace it waits until the pace
    catches up. While a race falls between two days ago and the weekly
    reset, RESERVE points come off the allowance first, for the refresh work
    a race weekend brings - the sessions table in f1.db says when the next
    race is, and a race whose results are already in f1.db no longer counts,
    so its two-day tail ends with its refresh (AF-155). The f1.db read is
    the one main holds, fetched from origin/main, not the checkout's own:
    nothing pulls the checkout this runs from, so its copy falls behind
    and held the reserve on a refresh that had landed (AF-188). When main's
    f1.db cannot be fetched or read the reserve is kept, the cautious
    side. The stricter window wins, and of two waits the later.

    The weekly headroom is what is left under that pace and under the
    allowance, whichever is less, and a size starts only when the headroom
    covers what an item of that size costs the week (AF-162). On 2026-11-09
    the week stood at 99 % with the pace allowing 100, the check said SMALL,
    and an XS item started at 11:19 and was killed by the weekly limit at
    11:27: a headroom above nothing was read as room for an item. The cost
    of a size is the median of the weekly costs the fork lines recorded
    for items of that size that landed on Opus, once there are EXACT (5)
    read within one week; until then it is a floor, XS_WEEK, S_WEEK, M_WEEK
    and L_WEEK: 2, 3, 5 and 10. The first three are the medians, rounded
    up, of what the week moved between the `usage` lines either side of
    each item that landed on Opus from 2026-10-29 to 2026-11-10 - 3 XS, 12
    S and 12 M items, interactive use of the same week included - and L,
    with no figures, is set at twice M's. The largest size the headroom covers is the cap:
    an L, GO; an M, `GO --max-size M`; an S or XS, SMALL with that cap,
    until the pace covers an M; none, WAIT until the pace covers an XS.

    The first claim: a GO with the week read carries `--large-first`, so
    the M and L items that only a window this full can carry are not left
    behind the S items above them in the queue, which can run in the end of
    any window. Alarms and LV items keep their place: next.py does not pass
    over them for an M. A GO with the session unread carries it too, as a
    window that has just rolled over is (D-55) all left.

    Saving the week for it (AF-164): when the headroom covers less than an
    L, `next.py --large-waiting` is asked which M or L that first claim
    would go to - the queue's own next item when *Now* and *Next* hold
    nothing eligible at all, as `--large-first` takes it then - and when
    the headroom does not cover that item's own size the line is WAIT
    until the pace does, not SMALL or a GO capped below it. Before, the
    gap was filled with XS and S items, each of which took the points the
    pace had just added, so on 2026-11-10 WK-15, WK-17 and WK-18 (all M)
    sat at the head of *Now* while an S was taken from *Someday*. Agreed
    with the maintainer that day, for L as for M. Only
    the week is saved: when the week covers the item and the 5-hour window
    alone keeps it out, that window's end is spent on small items as
    before, since it cannot be carried over; when both keep it out, the
    week is saved all the same. A lookup that fails finds none, and the
    gap is filled as before.

    The reserve is spent on a refresh alarm and on nothing else (AF-130).
    While it is held and the week says wait, but less than 100 % of the week
    is used and the 5-hour window allows an item, `next.py --alarm` is asked
    for the one item it may go on: an alarm fork's open pull request, or an
    alarm at the head of the queue with no refresh run under way. One found
    is ALARM; none is WAIT, and that wait is cut to ALARM_LOOK minutes (15
    at the least), so an alarm opened on race night is picked up at the next
    look and not at the weekly reset. A lookup that fails finds none, and
    with the 5-hour window unread none is looked for: no alarm starts
    without SMALL_LEFT points of it known to be left. A fresh window, as
    above, is known: all of it is left.

    The thresholds are starting values, not measurements: every decision is
    written to .claude/loop/progress.log with the figures it used, so a week
    of them is what calibrates them. Each can be set in the environment:
    LOOP_USAGE_M_LEFT, LOOP_USAGE_SMALL_LEFT, LOOP_USAGE_SLACK,
    LOOP_USAGE_RESERVE, LOOP_USAGE_ALARM_LOOK, and the floors
    LOOP_USAGE_XS_WEEK, LOOP_USAGE_S_WEEK, LOOP_USAGE_M_WEEK and
    LOOP_USAGE_L_WEEK; LOOP_USAGE_CMD is the reader. A pause is always allowed, and nothing here touches
    a control: no check, permission mode or review is changed by a figure.
"""
import datetime as dt
import json
import math
import os
import re
import shlex
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover - Python 3.8 and older
    ZoneInfo = None
    ZoneInfoNotFoundError = Exception

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))

# "You've hit your session limit · resets 1:30pm (Europe/London)" was the
# wording on 2026-09-13; a fork's own line is "LIMIT: resets <the same>".
# A date appears when the reset is not today: "resets Sep 27, 3am (...)".
# /usage writes its resets the same way: "resets Oct 19, 2:59pm (...)".
RESET = re.compile(
    r"resets\s+(?:(?P<mon>[A-Z][a-z]{2})\s+(?P<day>\d{1,2}),?\s+(?:at\s+)?)?"
    r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>[ap]m)\b(?:\s*\((?P<tz>[^)]+)\))?",
    re.I,
)
EPOCH = re.compile(r"limit reached\|(\d{10})\b", re.I)
MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
JUST_PASSED = dt.timedelta(minutes=15)

# One window per line, read whole or not at all. "all models" is the weekly
# figure that binds every model; a per-model line beside it is not read.
WINDOWS = {
    "session": re.compile(r"^\s*Current session:\s*(\d{1,3})% used\b(.*)$", re.M),
    "week": re.compile(r"^\s*Current week \(all models\):\s*(\d{1,3})% used\b(.*)$", re.M),
}
WEEK = dt.timedelta(days=7)
# How long after a race its refresh work is still expected: results late,
# a refresh alarm, the fix for one. The tail ends early once the race's
# results are in main's f1.db - its refresh has landed (AF-155, AF-188).
RACE_TAIL = dt.timedelta(days=2)
# ALARM_LOOK is in minutes, and never under ALARM_LOOK_FLOOR; the others
# are points of 100.
DEFAULTS = {"M_LEFT": 70, "SMALL_LEFT": 7, "SLACK": 10, "RESERVE": 10, "ALARM_LOOK": 60,
            # Points of the week an item of each size is taken to cost until
            # EXACT of its kind have been read (AF-162); see the docstring.
            "XS_WEEK": 2, "S_WEEK": 3, "M_WEEK": 5, "L_WEEK": 10}
# The sizes the check gates, smallest first, as next.py's --max-size names
# them; `?` is none of them.
GATE = ("XS", "S", "M", "L")
# How many landed items of a size, each read within one window, before their
# median replaces the floor.
EXACT = 5
ALARM_LOOK_FLOOR = 15
EXIT = {"GO": 0, "UNKNOWN": 0, "SMALL": 3, "ALARM": 4, "WAIT": 5}
# What `next.py --alarm` prints: an id, and an open pull request's number.
ALARM_TARGET = re.compile(r"(?:[A-Z]{2}-\d+|#\d+)(?: #\d+)?")
# What `next.py --large-waiting` prints: an id, or `#<n>` for an issue
# whose title has none, and its size.
LARGE_TARGET = re.compile(r"([A-Z]{2}-[0-9\u00d8]+|#\d+) ([ML])")


def known_zone(name):
    """Whether a zone name resolves. zone() falls back to local time, which
    suits a limit message; a /usage line in a zone not known is not read."""
    if not name or ZoneInfo is None:
        return False
    try:
        ZoneInfo(name.strip())
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


def zone(name):
    if name and ZoneInfo is not None:
        try:
            return ZoneInfo(name.strip())
        except (ZoneInfoNotFoundError, ValueError):
            pass
    return dt.datetime.now().astimezone().tzinfo


def reset_at(text, now=None):
    """The moment a limit message says the allowance comes back, or None.

    `now` is an aware datetime (tests pass one). A time with no date is the
    nearest occurrence of that clock reading in the named zone that is not
    more than fifteen minutes past - one within those fifteen minutes is now,
    read a little after it was written, and that holds across midnight too. A
    reading that would put the reset more than eight days out is not trusted."""
    text = text or ""
    now = now or dt.datetime.now(dt.timezone.utc)
    e = EPOCH.search(text)
    if e:
        when = dt.datetime.fromtimestamp(int(e.group(1)), dt.timezone.utc)
        return max(when, now) if when - now <= dt.timedelta(days=8) else None
    m = RESET.search(text)
    if not m:
        return None
    tz = zone(m.group("tz"))
    now = now.astimezone(tz)
    # A twelve-hour clock reading: 1 to 12, and a 13pm is not read as 1pm.
    hour, minute = int(m.group("h")), int(m.group("m") or 0)
    if not 1 <= hour <= 12 or minute > 59:
        return None
    hour = hour % 12 + (12 if m.group("ap").lower() == "pm" else 0)
    if m.group("mon"):
        month = MONTHS.get(m.group("mon").lower())
        if not month:
            return None
        try:
            when = now.replace(month=month, day=int(m.group("day")), hour=hour, minute=minute,
                               second=0, microsecond=0)
        except ValueError:
            return None
        if when < now - dt.timedelta(days=1):
            when = when.replace(year=when.year + 1)
    else:
        today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        when = next(c for c in (today - dt.timedelta(days=1), today, today + dt.timedelta(days=1))
                    if c >= now - JUST_PASSED)
    if when - now > dt.timedelta(days=8):
        return None
    return max(when, now)


def parse(text, now):
    """{"session": (used, reset), "week": (used, reset)} for each window read
    whole. `used` is points of 100; `reset` an aware datetime. A window whose
    percentage is out of range, or whose reset is unreadable or names no zone
    that resolves, is left out."""
    out = {}
    for name, pattern in WINDOWS.items():
        m = pattern.search(text or "")
        if not m:
            continue
        used = int(m.group(1))
        r = RESET.search(m.group(2))
        if used > 100 or not r or not known_zone(r.group("tz")):
            continue
        when = reset_at(m.group(2), now)
        if when is None:
            continue
        out[name] = (used, when)
    return out


def fresh_session(text, windows):
    """True when the report leaves the session out because no window is
    running (AF-158): the weekly line is read, no session was, and every line
    beginning `Current` or reporting a percentage used is a weekly one. Claude
    Code omits a window with no utilisation, so a window that rolled over and
    has not been used since shows nothing. A session line that is there and
    unreadable, or a window this does not know by name or case, is not this:
    it fails towards unread. Only for Claude Code's own report: an adapter
    that leaves a window out has no figure for it (check() asks)."""
    if "week" not in windows or "session" in windows:
        return False
    lines = [l.strip() for l in (text or "").splitlines()]
    return all(l.startswith("Current week") for l in lines
               if l.startswith("Current") or re.search(r"%\s+used", l, re.I))


def source(env=None):
    """What the report is read from, for the messages that name it."""
    return "LOOP_USAGE_CMD" if "LOOP_USAGE_CMD" in (os.environ if env is None else env) else "/usage"


def read_adapter(command, timeout=90):
    """The text a LOOP_USAGE_CMD adapter printed, or (None, why). Never
    raises, as read_text() does not."""
    try:
        argv = shlex.split(command)
    except ValueError:
        return None, "LOOP_USAGE_CMD is not a command line this can split"
    if not argv:
        return None, "LOOP_USAGE_CMD is empty: this agent has no usage reader"
    try:
        # Any command at all may print bytes that are not text; a replaced one
        # fails parse() as a garbled line does, and reads as UNKNOWN.
        run = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                             errors="replace", timeout=timeout, check=False)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return None, f"LOOP_USAGE_CMD did not answer ({type(e).__name__})"
    if run.returncode != 0:
        return None, f"LOOP_USAGE_CMD exited {run.returncode}"
    return run.stdout, None


def read_text(claude, timeout=90, env=None):
    """The usage report's text, or (None, why). Never raises: an unreadable
    report is an answer, UNKNOWN, and not a failure of the loop. LOOP_USAGE_CMD
    in the environment replaces the default reader, `claude -p /usage`."""
    command = (os.environ if env is None else env).get("LOOP_USAGE_CMD")
    if command is not None:
        return read_adapter(command, timeout)
    if not claude:
        return None, "no Claude Code CLI on PATH"
    try:
        run = subprocess.run([claude, "-p", "/usage", "--output-format", "json", "--strict-mcp-config"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                             timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"/usage did not answer ({type(e).__name__})"
    try:
        data = json.loads(run.stdout)
    except ValueError:
        return None, f"/usage printed no JSON (exit {run.returncode})"
    if not isinstance(data, dict) or data.get("is_error") or not isinstance(data.get("result"), str):
        return None, "/usage returned an error"
    return data["result"], None


def main_db(root=None, timeout=120):
    """(path, None): a temporary copy of the f1.db origin/main holds, fetched
    first; or (None, why) when it cannot be had. Never raises; the caller
    removes the copy.

    Not the checkout's own f1.db: forks merge through GitHub and so does
    refresh.yml, so nothing pulls the checkout this runs from. On 2026-11-30
    it was 14 commits behind, and the reserve stayed held for the Qatar
    Grand Prix, whose refresh had merged at #1472 (AF-188)."""
    root = root or ROOT
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    path = None
    try:
        fetched = subprocess.run(["git", "-C", root, "fetch", "--quiet", "origin", "main"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 env=env, timeout=timeout, check=False)
        if fetched.returncode:
            return None, f"origin/main could not be fetched (git exit {fetched.returncode})"
        fd, path = tempfile.mkstemp(prefix="loop-usage-", suffix=".db")
        with os.fdopen(fd, "wb") as out:
            shown = subprocess.run(["git", "-C", root, "cat-file", "blob", "origin/main:f1.db"],
                                   stdout=out, stderr=subprocess.DEVNULL,
                                   env=env, timeout=timeout, check=False)
        if shown.returncode:
            raise OSError(f"git exit {shown.returncode}")
        return path, None
    except (OSError, subprocess.TimeoutExpired) as e:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass
        return None, f"origin/main's f1.db could not be read ({e})"


def next_race(now, db=None):
    """(start, name) for the first race from RACE_TAIL ago onwards whose
    results are not yet in f1.db: start an aware datetime, name the race's
    name as its season used it, or None where the calendar names none. A
    race counts as resulted once any of its race_entries holds a finish
    position, and is then passed over for the next (AF-155). None when there
    is no such race; False when f1.db cannot be read. With no `db`, the
    f1.db read is main's, through main_db() (AF-188)."""
    if db is None:
        db, _ = main_db()
        if db is None:
            return False
        try:
            return next_race(now, db)
        finally:
            try:
                os.unlink(db)
            except OSError:
                pass
    since = (now - RACE_TAIL).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            row = con.execute(
                "SELECT s.start_utc, r.name_used FROM sessions s LEFT JOIN races r ON r.id = s.race_id"
                " WHERE s.kind = 'race' AND s.start_utc >= ? AND NOT EXISTS"
                " (SELECT 1 FROM race_entries e WHERE e.race_id = s.race_id AND e.finish_position IS NOT NULL)"
                " ORDER BY s.start_utc, s.id LIMIT 1", (since,)).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return False
    if not row or not row[0]:
        return None
    try:
        start = dt.datetime.strptime(row[0], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return False
    return start, row[1] or None


def reserve_alarm(timeout=120):
    """(target, note): what `next.py --alarm` names the reserve may be
    spent on, or None and why not. Never raises; a lookup that fails is
    none found, the cautious side."""
    try:
        run = subprocess.run([sys.executable, os.path.join(HERE, "next.py"), "--alarm"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                             timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"the alarm lookup did not answer ({type(e).__name__})"
    if run.returncode == 1:
        return None, "no refresh alarm to spend it on"
    if run.returncode != 0:
        return None, f"the alarm lookup failed (next.py exit {run.returncode})"
    target = (run.stdout or "").strip()
    if not ALARM_TARGET.fullmatch(target):
        return None, "the alarm lookup printed nothing readable"
    return target, None


def large_waiting(timeout=120):
    """(id, size): the M or L `next.py --large-waiting` names the week is
    saved for, or (None, None). Never raises; a lookup that fails is none
    found, and the gap is filled as before AF-164."""
    try:
        run = subprocess.run([sys.executable, os.path.join(HERE, "next.py"), "--large-waiting"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                             timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None, None
    found = LARGE_TARGET.fullmatch((run.stdout or "").strip()) if run.returncode == 0 else None
    return (found.group(1), found.group(2)) if found else (None, None)


def settings(env=None):
    env = os.environ if env is None else env
    out = {}
    for key, default in DEFAULTS.items():
        try:
            out[key] = float(env.get(f"LOOP_USAGE_{key}", default))
        except ValueError:
            out[key] = float(default)
        if not math.isfinite(out[key]):
            out[key] = float(default)
    # A look every minute would be /usage and two gh reads a minute.
    out["ALARM_LOOK"] = max(out["ALARM_LOOK"], ALARM_LOOK_FLOOR)
    return out


def iso(when):
    return when.astimezone(dt.timezone.utc).isoformat(timespec="minutes")


def needs(lines, conf=None):
    """What an item of each size is taken to cost: {"week": {size: (points,
    how)}, "l_left": (points, how)}. `lines` is progress.log; `how` names
    where the figure came from, for the line. A size's weekly cost is the
    median over its items that landed on Opus with a weekly cost read within
    one week, once there are EXACT of them, and its floor until then. An L's
    share of the session is its median the same way, never under M_LEFT,
    and M_LEFT until there are EXACT (AF-162). A group - ids joined by + -
    is not a reading: it is several items' cost under one size."""
    conf = conf or settings({})
    landed = [e for (item, _), e in item_costs(lines).items()
              if "+" not in item and e["implementer"] == "opus" and "MERGED" in e["words"]]

    def exact(e, key):
        low, high = e[key]
        return low if low is not None and low == high else None

    week = {}
    for size in GATE:
        read = [x for x in (exact(e, "week") for e in landed if e["size"] == size) if x is not None]
        floor = float(conf.get(f"{size}_WEEK", DEFAULTS[f"{size}_WEEK"]))
        week[size] = ((float(statistics.median(read)), f"median of {len(read)}") if len(read) >= EXACT
                      else (floor, f"floor, {len(read)} of {EXACT} read"))
    read = [x for x in (exact(e, "session") for e in landed if e["size"] == "L") if x is not None]
    m_left = float(conf["M_LEFT"])
    l_left = ((max(m_left, float(statistics.median(read))), f"L median of {len(read)}, M_LEFT at least")
              if len(read) >= EXACT else (m_left, f"M_LEFT, {len(read)} of {EXACT} L items read"))
    return {"week": week, "l_left": l_left}


def decide(windows, now, race=None, conf=None, alarm=None, name=None, need=None, large=None):
    """(word, until, reasons, args). `windows` is parse()'s answer; `race`
    is next_race()'s start, or its None or False, and `name` its name, for
    the line alone; `alarm` is reserve_alarm or a stand-in, called only
    when the reserve could be spent, and None to look for no alarm at all;
    `need` is needs()'s answer, and the floors when it is None; `large` is
    large_waiting or a stand-in, called only when the week covers less than
    an L, and None to save the week for nothing (AF-164).
    `until` is set for WAIT (when to look again), for SMALL and a GO capped
    at M (when the next size up may start, the pause if nothing within the
    cap is open) and for ALARM (when ordinary work may start again). `args`
    is what the line hands the fork: the alarm for ALARM, the next.py flags
    for GO and SMALL, else None."""
    conf = conf or settings({})
    need = need or needs([], conf)
    if not windows:
        return "UNKNOWN", None, ["usage not readable"], None
    cost = {size: need["week"][size][0] for size in GATE}
    word, until, why = "GO", None, []
    # The largest size each window allows; when the week allows `points`.
    s_cap, w_cap, catch, large_first = "L", "L", None, False

    if "session" in windows:
        used, reset = windows["session"]
        left = 100 - used
        # A reset of None is a fresh window (fresh_session): nothing used, and
        # no threshold can say otherwise, whatever it is set to.
        why.append(f"session {used}% used, resets {iso(reset)}" if reset
                   else "session: none yet (fresh window)")
        l_left, l_how = need["l_left"]
        if reset is None:
            pass
        elif left < conf["SMALL_LEFT"]:
            word, until, s_cap = "WAIT", reset, None
            why.append(f"under {conf['SMALL_LEFT']:g} points left: too little for any item")
        elif left < conf["M_LEFT"]:
            s_cap = "S"
            why.append(f"under {conf['M_LEFT']:g} points left: an XS or S item only")
        elif left < l_left:
            s_cap = "M"
            why.append(f"under {l_left:g} points left: no L item ({l_how})")
    else:
        why.append("session window not readable (a window just rolled over shows none)")

    if "week" in windows:
        used, reset = windows["week"]
        start = reset - WEEK
        elapsed = min(1.0, max(0.0, (now - start) / WEEK))
        held = race is False or (race is not None and race <= reset)
        reserve = conf["RESERVE"] if held else 0.0
        budget = 100.0 - reserve
        allowed = elapsed * budget + conf["SLACK"]
        limit = min(allowed, budget)
        note = (f"week {used}% used, {elapsed:.0%} elapsed, pace allows {limit:.0f}%"
                + (f" ({reserve:g} held for the race weekend"
                   + (" - main's f1.db not readable" if race is False
                      else f" of {iso(race)}" + (f", the {name}" if name else "")) + ")"
                   if held else ""))
        why.append(note)

        def catch(points):
            # When the pace leaves `points` of headroom; never past the reset,
            # and when the reserve is what binds, no later than its release.
            if used >= budget or used + points > budget:
                when = reset
            else:
                when = start + WEEK * max(0.0, (used + points - conf["SLACK"]) / budget)
            when = min(max(when, now), reset)
            if held and race not in (None, False):
                when = min(when, max(race + RACE_TAIL, now))
            return when

        # A size fits when the headroom under the pace and the allowance
        # covers what an item of it costs the week (AF-162).
        fitting = [size for size in GATE if used < limit and used + cost[size] <= limit]
        large_first = True
        if not fitting:
            w_cap = None
            back = catch(cost["XS"])
            why.append("ahead of the weekly pace" if used >= limit else
                       f"weekly headroom {limit - used:.1f}: under an XS item's "
                       f"{cost['XS']:g} ({need['week']['XS'][1]})")
            # The reserve may go on a refresh alarm and on nothing else,
            # and never past the whole week, with the 5-hour window too
            # low for an item, or with that window unread (AF-130).
            spendable = held and used < 100 and alarm is not None
            if spendable and word != "WAIT" and "session" in windows:
                target, found = alarm()
                if target:
                    why.append(f"the reserve goes on the refresh alarm {target} alone")
                    return "ALARM", back, why, target
                why.append(found)
            if spendable:
                look = now + dt.timedelta(minutes=conf["ALARM_LOOK"])
                if look < back:
                    back = look
                    why.append(f"looking again for a refresh alarm in {conf['ALARM_LOOK']:g} minutes")
            until = max(until, back) if word == "WAIT" else back
            word = "WAIT"
        else:
            w_cap = fitting[-1]
            if w_cap != "L":
                bigger = GATE[GATE.index(w_cap) + 1]
                why.append(f"weekly headroom {limit - used:.1f}: under an {bigger} item's "
                           f"{cost[bigger]:g} ({need['week'][bigger][1]})")
                # An M or L with the first claim keeps the headroom: a
                # smaller item would spend the points the pace adds for it
                # (AF-164). The session holding it back is not saved for.
                target, size = large() if large is not None else (None, None)
                if target and GATE.index(size) > GATE.index(w_cap):
                    back = catch(cost[size])
                    why.append(f"saving the week for {target} ({size}, {cost[size]:g} points): "
                               "nothing smaller starts until the pace covers it")
                    until = max(until, back) if word == "WAIT" else back
                    word = "WAIT"
    else:
        why.append("weekly window not readable")

    if word == "WAIT":
        return word, until, why, None
    cap = min(s_cap, w_cap, key=GATE.index)
    if cap != "L":
        # When the next size up may start: the later of the session's reset
        # and the week's pace covering it, from each window that holds it back.
        # A window below the cap was read: a session cap under L has a reset,
        # and a week cap under L defined catch().
        up = "M" if GATE.index(cap) < GATE.index("M") else "L"
        times = []
        if GATE.index(s_cap) < GATE.index(up):
            times.append(windows["session"][1])
        if GATE.index(w_cap) < GATE.index(up):
            times.append(catch(cost[up]))
        until = max(times)
    if GATE.index(cap) < GATE.index("M"):
        return "SMALL", until, why, f"--max-size {cap}"
    flags = (["--max-size M"] if cap == "M" else []) + (["--large-first"] if large_first else [])
    return "GO", until, why, " ".join(flags) or None


def line(word, until, why, args=None):
    if word == "ALARM":
        return f"ALARM {args} until {iso(until)} - " + "; ".join(why)
    if word == "WAIT":
        return f"WAIT until {iso(until)} - " + "; ".join(why)
    if word == "SMALL":
        return f"SMALL {args or '--max-size S'} until {iso(until)} - " + "; ".join(why)
    return (f"{word}{' ' + args if args else ''}" + (f" until {iso(until)}" if until else "")
            + " - " + "; ".join(why))


def check(now=None, claude=None):
    """The decision line and its exit status, for the driver and supervise.py."""
    now = now or dt.datetime.now(dt.timezone.utc)
    claude = claude or os.environ.get("CLAUDE_BIN") or shutil.which("claude")
    text, problem = read_text(claude)
    if text is None:
        return f"UNKNOWN - {problem}; carrying on, reacting to a limit when one arrives", EXIT["UNKNOWN"]
    windows = parse(text, now)
    if not windows:
        return (f"UNKNOWN - {source()} named no window this can read; carrying on, reacting to a "
                "limit when one arrives"), EXIT["UNKNOWN"]
    if source() == "/usage" and fresh_session(text, windows):
        windows["session"] = (0, None)
    race = next_race(now)
    start, name = race if isinstance(race, tuple) else (race, None)
    conf = settings()
    word, until, why, args = decide(windows, now, start, conf, reserve_alarm, name,
                                    needs(read_log(log_path()), conf), large_waiting)
    return line(word, until, why, args), EXIT[word]


def log_id(argv):
    """The id a run's line goes under in progress.log: `usage` for the
    loop's own (`--loop`), `usage (manual)` for anyone else's."""
    return "usage" if argv == ["--loop"] else "usage (manual)"


# What a fork reports, in its own lines (AF-150).
SIZES = ("XS", "S", "M", "L", "?")
IMPLEMENTERS = ("opus", "sonnet")
WORDS = ("MERGED", "SKIPPED", "PAUSE", "DECIDE", "STOP", "LIMIT", "REROUTE")
# Two readings name one window when their resets agree to within this; the
# same window has been read a minute apart (01:59 and 02:00, 2026-10-28).
SAME_WINDOW = dt.timedelta(hours=1)
# A window is five hours, and the next one opens on the first use after the
# last closes, so a second reset cannot fall less than ten hours after the
# first reading's. A week's second reset, by the same reasoning, cannot fall
# less than two weeks after.
TWO_RESETS = dt.timedelta(hours=10)
TWO_WEEKLY_RESETS = 2 * WEEK
READING = r"session (?:(\d{1,3})% resets ([^\s;]+)|unreadable)"
START_LINE = re.compile(r"^\d\d:\d\d:\d\d (\S+) usage start: size \S+, implementer ([^\s,]+), ")
END_LINE = re.compile(
    r"^\d\d:\d\d:\d\d (\S+) usage end: ([A-Z]+), size (\S+), implementer ([^\s;]+); "
    r"from (?:" + READING + r"|start not logged)[^;]*; to " + READING)
# The weekly window in the same lines, since AF-162: at the end of a start
# line, and after the session's cost in an end line. A line written before
# has neither, and its week is not logged.
START_WEEK = re.compile(r"; week (?:(\d{1,3})% resets ([^\s;,]+)|unreadable)$")
END_WEEK = re.compile(r"; week from (?:(\d{1,3})% resets ([^\s;,]+)|unreadable|start not logged) "
                      r"to (?:(\d{1,3})% resets ([^\s;,]+)|unreadable)")


def fork_readings(now=None, claude=None):
    """((used, reset) for the 5-hour window, or None, and why), and (used,
    reset) for the week or None. Read as check() reads them, with the same
    parser and no model turn; never raises."""
    now = now or dt.datetime.now(dt.timezone.utc)
    claude = claude or os.environ.get("CLAUDE_BIN") or shutil.which("claude")
    text, problem = read_text(claude)
    if text is None:
        return (None, problem), None
    windows = parse(text, now)
    if "session" not in windows:
        return (None, ("no session line, as a window just rolled over shows"
                       if "week" in windows else f"{source()} named no window this can read")), windows.get("week")
    return (windows["session"], None), windows.get("week")


def session_reading(now=None, claude=None):
    """(used, reset) for the 5-hour window, or (None, why)."""
    return fork_readings(now, claude)[0]


def describe(reading):
    if reading is None:
        return "session unreadable"
    used, reset = reading
    return f"session {used}% resets {iso(reset)}"


def describe_week(reading):
    if reading is None:
        return "unreadable"
    used, reset = reading
    return f"{used}% resets {iso(reset)}"


def cost(start, end, two=TWO_RESETS):
    """(low, high) points of a window used between two readings, each
    (used, reset) or None. Within one window the two agree; across one reset
    the old window's last figure was not read, so the cost is at least the
    new window's use and at most that plus what the old had left; across
    more than one - two resets fall at least `two` apart - high is None.
    (None, None) when either reading is missing, or the two cannot both be
    true."""
    if start is None or end is None:
        return None, None
    (u0, r0), (u1, r1) = start, end
    if abs(r1 - r0) < SAME_WINDOW:
        return (u1 - u0, u1 - u0) if u1 >= u0 else (None, None)
    if r1 < r0:
        return None, None
    if r1 - r0 < two:
        return u1, 100 - u0 + u1
    return u1, None


def show(low, high):
    if low is None:
        return "unreadable"
    if high is None:
        return f"at least {low}"
    return str(low) if low == high else f"{low}-{high}"


def log_path():
    """progress.log beside the main checkout, where progress.sh writes it,
    from this script's own directory so a worktree's copy finds the same.
    Read out of .git rather than by running git, so check() runs nothing
    but its reader: a worktree's .git is a file naming its git directory,
    whose `commondir` names the main checkout's."""
    root, git = ROOT, os.path.join(ROOT, ".git")
    if os.path.isfile(git):
        try:
            with open(git, encoding="utf-8") as f:
                gitdir = os.path.join(ROOT, f.read().split("gitdir:", 1)[1].strip())
            with open(os.path.join(gitdir, "commondir"), encoding="utf-8") as f:
                root = os.path.dirname(os.path.normpath(os.path.join(gitdir, f.read().strip())))
        except (OSError, IndexError):
            pass
    return os.path.join(root, ".claude", "loop", "progress.log")


def read_log(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError:
        return []


def open_starts(lines):
    """{(head, implementer): [start lines no end line has closed]}, in log
    order. A group's id is its head's and its companions', joined by +, and
    its start was written under the head alone."""
    out = {}
    for text in lines:
        m = START_LINE.match(text)
        if m:
            out.setdefault((m.group(1), m.group(2)), []).append(text)
            continue
        m = END_LINE.match(text)
        if m:
            out.pop((m.group(1).split("+")[0], m.group(4)), None)
    return out


def reading_of(used, reset):
    """(used, reset) from a line's two groups, or None."""
    if used is None:
        return None
    try:
        return int(used), dt.datetime.fromisoformat(reset)
    except ValueError:
        return None


def started(lines, item, implementer):
    """The start reading an end line pairs with: the earliest start under
    the item's head id and implementer that no end line has closed, so a
    fork killed before its end line is inside the range, not dropped.
    (reading, found, how many starts it spans, (week reading, whether the
    start logged the week at all))."""
    starts = open_starts(lines).get((item.split("+")[0], implementer), [])
    if not starts:
        return None, False, 0, (None, False)
    found = starts[0]
    w = START_WEEK.search(found)
    week = (reading_of(*w.group(1, 2)) if w else None, bool(w))
    m = re.search(READING, found)
    reading = reading_of(*m.group(1, 2)) if m else None
    return reading, True, len(starts), week


def effort():
    """The effort level this command's own context runs at, or `not stated`."""
    level = os.environ.get("CLAUDE_EFFORT", "")
    return level if re.fullmatch(r"[a-z]+", level) else "not stated"


def fork_line(kind, item, word, size, implementer, reading, why, lines, week=None):
    """The progress.log stage for a fork's start or end reading."""
    here = describe(reading) + (f" ({why})" if why else "")
    if kind == "start":
        return (f"usage start: size {size}, implementer {implementer}, effort {effort()}, "
                f"{here}; week {describe_week(week)}")
    before, found, spans, (week_before, week_logged) = started(lines, item, implementer)
    low, high = cost(before, reading)
    crossed = before is not None and reading is not None and abs(reading[1] - before[1]) >= SAME_WINDOW
    w_low, w_high = cost(week_before, week, TWO_WEEKLY_RESETS)
    return (f"usage end: {word}, size {size}, implementer {implementer}; "
            f"from {describe(before) if found else 'start not logged'}"
            + (f" (the earliest of {spans} starts)" if spans > 1 else "") + f"; to {here}; "
            f"cost {show(low, high)}" + (" points" if low is not None else "")
            + ("; the window reset mid-item" if crossed and low is not None else "")
            + f"; week from {describe_week(week_before) if week_logged else 'start not logged'} "
            f"to {describe_week(week)}, cost {show(w_low, w_high)}" + (" points" if w_low is not None else ""))


def fork_main(argv, now=None, claude=None, path=None):
    kind = argv[0][2:]
    rest = argv[1:]
    try:
        item = rest.pop(0)
        word = rest.pop(0) if kind == "end" else None
        opts = dict(zip(rest[::2], rest[1::2]))
        size, implementer = opts["--size"], opts["--implementer"]
    except (IndexError, KeyError):
        raise SystemExit(f"loop_usage.py --{kind} <ID>{' <WORD>' if kind == 'end' else ''} "
                         "--size <XS|S|M|L|?> --implementer <opus|sonnet>") from None
    if (len(rest) != 4 or set(opts) != {"--size", "--implementer"} or size not in SIZES
            or implementer not in IMPLEMENTERS or (word is not None and word not in WORDS)
            or not re.fullmatch(r"[^\s;,]+", item)):
        raise SystemExit(f"loop_usage.py --{kind}: an id without spaces, size one of {', '.join(SIZES)}, "
                         f"implementer one of {', '.join(IMPLEMENTERS)}"
                         + (f", word one of {', '.join(WORDS)}" if kind == "end" else ""))
    (reading, why), week = fork_readings(now, claude)
    text = fork_line(kind, item, word, size, implementer, reading, why, read_log(path or log_path()), week)
    print(f"{item} {text}")
    wrote = subprocess.run(["bash", os.path.join(HERE, "progress.sh"), item, text],
                           cwd=HERE, stdout=subprocess.DEVNULL, check=False)
    return 0 if wrote.returncode == 0 else 1


def summed(total, more):
    """Two (low, high) costs added: unreadable if either is, unbounded if either is."""
    if total[0] is None or more[0] is None:
        return None, None
    return total[0] + more[0], (None if total[1] is None or more[1] is None else total[1] + more[1])


def item_costs(lines):
    """{(item, implementer): entry} from progress.log's end lines, an item's
    forks summed. An entry holds its size and words, `session` and `week`
    as (low, high), `weekly` - whether any of its end lines logged the week -
    and `week_reset`, the reset of the last end reading's week, or None."""
    items = {}
    for text in lines:
        m = END_LINE.match(text)
        if not m:
            continue
        item, word, size, implementer = m.group(1, 2, 3, 4)
        session = cost(reading_of(*m.group(5, 6)), reading_of(*m.group(7, 8)))
        w = END_WEEK.search(text)
        end_week = reading_of(*w.group(3, 4)) if w else None
        week = cost(reading_of(*w.group(1, 2)), end_week, TWO_WEEKLY_RESETS) if w else (None, None)
        entry = items.setdefault((item, implementer), {"words": [], "session": (0, 0), "week": (0, 0),
                                                       "weekly": False, "week_reset": None})
        entry.update(size=size, implementer=implementer)
        entry["words"].append(word)
        entry["session"] = summed(entry["session"], session)
        entry["week"] = summed(entry["week"], week)
        if w:
            entry["weekly"] = True
            entry["week_reset"] = end_week[1] if end_week else entry["week_reset"]
    return items


def mix(items):
    """Lines counting the items that landed, by size, in each weekly window
    their last end line read, and in none where it read none (AF-162). An
    item is counted once, at the size its end line names; a group is one."""
    weeks = []
    for e in items.values():
        if "MERGED" not in e["words"]:
            continue
        key = e["week_reset"]
        if key is not None:
            key = next((k for k, _ in weeks if k is not None and abs(k - key) < SAME_WINDOW), key)
        row = next((c for k, c in weeks if k == key), None)
        if row is None:
            row = {}
            weeks.append((key, row))
        row[e["size"]] = row.get(e["size"], 0) + 1
    if not weeks:
        return []
    out = ["Landed, by the week each ended in - items, a group once, at the size its end line names:"]
    for key, row in sorted(weeks, key=lambda kr: (kr[0] is not None, kr[0] or dt.datetime.min)):
        label = f"week to {iso(key)}" if key is not None else "week not logged"
        out.append(f"  {label:<32} " + "  ".join(f"{size} {row.get(size, 0)}" for size in SIZES))
    return out


def costs(lines, conf=None):
    """The report --costs prints, from progress.log's end lines."""
    items = item_costs(lines)
    unclosed = sorted(f"{head} ({implementer})" for head, implementer in open_starts(lines))
    tail = (["Started, with no end line yet - running, or killed before it wrote one: "
             + ", ".join(unclosed)] if unclosed else [])
    if not items:
        return "\n".join(["No fork end lines in progress.log yet (AF-150 began writing them on 2026-10-29)."]
                         + tail)
    out = ["Per item - points of the 5-hour window, its forks summed; a range where a reset fell "
           "mid-item, since the old window's last figure was not read; and points of the week where "
           "its end lines logged it (AF-162):"]
    for (item, _), e in items.items():
        out.append(f"  {item:<22} {e['size']:<3} {e['implementer']:<7} {'+'.join(e['words']):<16} "
                   f"{show(*e['session'])}" + (f"  week {show(*e['week'])}" if e["weekly"] else ""))
    out.append("By size and implementer:")
    groups = {}
    for e in items.values():
        groups.setdefault((SIZES.index(e["size"]) if e["size"] in SIZES else len(SIZES), e["size"],
                           e["implementer"]), []).append(e)
    for (_, size, implementer), es in sorted(groups.items()):
        exact = sorted(e["session"][0] for e in es if e["session"][0] is not None
                       and e["session"][0] == e["session"][1])
        bounded = [e for e in es if e["session"][0] is not None and e["session"][0] != e["session"][1]]
        unread = len(es) - len(exact) - len(bounded)
        part = (f"{len(exact)} exact, median {statistics.median(exact):g}, mean {statistics.mean(exact):.1f}"
                if exact else "0 exact")
        weekly = sorted(e["week"][0] for e in es if e["weekly"] and e["week"][0] is not None
                        and e["week"][0] == e["week"][1])
        out.append(f"  {size:<3} {implementer:<7} {len(es)} item{'s' if len(es) != 1 else ''}: {part}; "
                   f"{len(bounded)} across a reset"
                   + (f" ({', '.join(show(*e['session']) for e in bounded)})" if bounded else "")
                   + f"; {unread} unreadable"
                   + (f"; week {len(weekly)} exact" + (f", median {statistics.median(weekly):g}" if weekly else "")
                      if any(e["weekly"] for e in es) else ""))
    need = needs(lines, conf)
    out.append("What the usage check takes an item to cost the week, landed on Opus: "
               + ", ".join(f"{size} {need['week'][size][0]:g} ({need['week'][size][1]})" for size in GATE)
               + f"; and an L, {need['l_left'][0]:g} points of the session ({need['l_left'][1]})")
    return "\n".join(out + mix(items) + tail)


def main(argv):
    if argv[:1] in (["--start"], ["--end"]):
        return fork_main(argv)
    if argv == ["--costs"]:
        print(costs(read_log(log_path()), settings()))
        return 0
    if argv not in ([], ["--loop"]):
        raise SystemExit("loop_usage.py takes --loop, --start, --end or --costs; "
                         "the thresholds are LOOP_USAGE_* in the environment")
    text, code = check()
    print(text)
    # The log a person watches, under an id that says whose run it was; a
    # line that cannot be written is said, not hidden, and does not change
    # the decision.
    subprocess.run(["bash", os.path.join(HERE, "progress.sh"), log_id(argv), text[:300]],
                   stdout=subprocess.DEVNULL, check=False)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
