#!/usr/bin/env python3
"""Run the backlog loop unattended, from any checkout, one agent process per item.

    python3 .claude/skills/backlog-loop/supervise.py [next | <ITEM-ID> | until-paused] [fast | balanced | thorough]
    make loop ARGS="until-paused balanced"

WHY THIS EXISTS
    Until this, the loop's manager was whichever interactive session typed
    /backlog-loop, and two of the things that kept it running lived outside
    the repository: the restart after a usage limit was a CronCreate task,
    which dies with the session and does not exist in another account, and
    several of the rules the loop depended on were in one person's
    auto-memory, which no other account reads. Both are now here: the rules
    moved into the skills (docs/DECISIONS.md D-42), and this script is the
    restart. It is deliberately a plain process and not a session, because a
    process is the one thing that outlives a session hitting its limit.

WHAT IT DOES
    Starts the agent command (below) once per item, as a fresh process, and
    reads the first line of what it returns - the driver's contract, MERGED /
    SKIPPED / DECIDE / STOP / LIMIT / PAUSE. The item's context is discarded
    at the process boundary, which is what D-16 measured a fork for (AF-116,
    piece 2 of AF-114). Under `until-paused` this script is what repeats: each
    process is given `next`, never `until-paused`, and the run's skip list,
    and the driver's own stops apply here - two consecutive skips of
    different items, or of one item twice (an agent that did not pass over
    its --skip), or three holds with no merge between them, end the run,
    because a blocker that meets every item is the environment
    (.claude/skills/backlog-loop/SKILL.md, step 3; D-52).

    On a usage limit it sleeps until the reset and starts a fresh process
    with the same target and the run's skip list. A PAUSE is the same without
    the dead session: the agent's usage check (loop_usage.py) found too
    little left for an item, so this sleeps until the time it names and
    starts again. Everything else ends a one-item run, and STOP or a result
    with no contract line ends any run: a STOP is a person's, and a result
    with no contract line is not a merge.

    Before each process it runs the same usage check itself, and sleeps
    through a WAIT rather than start a process only to pause it (D-55). An
    ALARM - the race-weekend reserve is held but may go on the refresh
    alarm it names - starts the process, whose own check gives the item
    that one alarm, when the target is `next`, `until-paused` or that alarm;
    a run given some other item sleeps through it as through a WAIT, since
    the reserve goes on nothing else (AF-130).

    It never merges, reviews or edits anything. The process does the item
    and this only decides whether to start another.

THE AGENT COMMAND
    LOOP_AGENT_CMD, a command line split like a shell's and run without one,
    from the checkout this runs in. The item's arguments - `<target> <pace>`,
    then `--skip A,B` when the run has skipped any - are appended to it as
    one last argument, and its standard output is read for the contract
    line: either JSON with the result text under "result" (and "is_error",
    "session_id" when it has them), or that text plain. Unset, it is the
    documented default, DEFAULT_AGENT_CMD:

        claude --agent backlog-manager --output-format json --permission-mode auto --strict-mcp-config -p

    the `backlog-manager` agent (.claude/agents/backlog-manager.md) headless,
    with no MCP servers (D-18), driving one forked `backlog-item` per process
    (or backlog-item-sonnet under the AF-144 trial, D-60 - the manager
    chooses, so no model is set here). Its session id is printed after the
    result; `claude --resume <id>` reads that session. Another agent's
    command names its own instructions in its own way: the item procedure is
    .claude/skills/backlog-item/SKILL.md, the rules are AGENTS.md, and the
    argument is that procedure's target, pace and skip list. Set but empty,
    or not splittable, it is refused (exit 4) rather than read as the
    default. There is no other setting: the program, its flags and its
    permission mode are all the command's.

PERMISSIONS, AND WHO MERGES
    The default runs in auto mode, and auto mode refuses `gh pr merge` on a
    pull request with no recorded verdict - one of the loop's controls, and
    the one the maintainer kept when server-side review enforcement was
    declined (AF-115, #1050). A command this script cannot see inside cannot
    be held to that, so a run with LOOP_AGENT_CMD set at all, to any value,
    is not to merge. Two things tell `merge-step.py before` so, and it exits
    6 on either, as it does on an advisory review: the variable, which the
    process inherits, and a marker this script writes beside the progress
    log for as long as the run lasts (.claude/loop/agent-cmd, AGENT_MARKER),
    which reaches an agent whose tool shells do not inherit the variable.
    The fork leaves the PR reviewed and green and returns STOP, and a person
    merges it (D-70). A STOP ends any run, so `until-paused` under
    LOOP_AGENT_CMD comes to one item: the next process would inherit that
    PR. Unset LOOP_AGENT_CMD is the only way back to an unattended merge,
    and it is the default command, in auto mode. A marker left by a run
    that was killed refuses every merge until a person deletes it.

ENVIRONMENT
    LOOP_AGENT_CMD        the agent command above; unset, DEFAULT_AGENT_CMD
    LOOP_MAX_RESTARTS     consecutive limits with no work between them before
                          giving up; default 6
    LOOP_USAGE_*          the usage check's thresholds; loop_usage.py says which
    LOOP_USAGE_CMD        the usage reader, in place of the default agent's own:
                          a command printing the two `Current ...: N% used ·
                          resets ...` lines; loop_usage.py documents the format

    NOT PROBED: the exact text the default returns, headless, when a usage
    limit kills the session. The forms read here are the interactive wording
    of 2026-09-13 and an epoch form; anything else that is an error naming a
    limit waits FALLBACK_WAIT and tries again, and anything that names no
    limit ends the run. Both fail towards stopping.

EXIT
    0  MERGED - the one item (`next` or an id) landed
    1  a result with no contract line, or the command failed - look at open PRs
    2  STOP - a person's decision, a condition no process can work around, or
       the way an `until-paused` run ends: two consecutive skips, three holds
       with no merge between them, or a process that returned STOP
    3  SKIPPED - the one item asked for was recorded as blocked
    4  the environment: the command's program is not there, LOOP_AGENT_CMD
       is empty or not splittable, or limits that did not lift
    5  DECIDE - the one item asked for is held on a person's decision,
       labelled, with the repository left clean
"""
import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)  # behind the stdlib
# The reset reading is shared with the usage check, which reads the same
# "resets Oct 19, 2:59pm (Europe/London)" out of /usage.
import loop_usage  # noqa: E402  (a sibling script, not an installed package)
from loop_usage import EPOCH, RESET, reset_at  # noqa: E402,F401  (reset_at: tests and callers read it here)

# The documented default (the docstring's THE AGENT COMMAND), and the only
# place an agent is named. A value, not code: the driver below runs whatever
# command it is given.
DEFAULT_AGENT_CMD = ("claude --agent backlog-manager --output-format json "
                     "--permission-mode auto --strict-mcp-config -p")
PACES = ("fast", "balanced", "thorough")
CONTRACT = re.compile(r"^(MERGED #\d+ \S+|SKIPPED \S+:.*|DECIDE \S+:.*|STOP:.*|LIMIT:.*|PAUSE:.*)$")
SKIPS = re.compile(r"^Skipped:\s*(\S.*)$", re.M)
ITEM_ID = re.compile(r"^[A-Z]{2,4}-\d+$")
# The agent's own pause: "PAUSE: until 2026-10-14T21:59+00:00 - <why>",
# the time loop_usage.py printed in its WAIT line.
UNTIL = re.compile(r"\buntil\s+(\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?(?:[+-]\d\d:\d\d)?)")
LIMIT_WORDS = re.compile(r"\b(usage|session|weekly|5-hour)\s+limit\b|\blimit reached\b", re.I)
FALLBACK_WAIT = dt.timedelta(minutes=30)
# A session that returns a limit sooner than this after starting did no work:
# the limit had not lifted. Those are what LOOP_MAX_RESTARTS counts, and each
# one doubles the wait from BACKOFF, so a reset that is late is not retried
# every minute.
NO_WORK = dt.timedelta(minutes=5)
BACKOFF = dt.timedelta(minutes=5)
# The driver's step 3: two consecutive skips, or three holds with no merge
# between them, end an `until-paused` run.
SKIPS_TO_STOP = 2
HOLDS_TO_STOP = 3
# Written in .claude/loop for as long as a run under LOOP_AGENT_CMD lasts;
# merge-step.py refuses a merge while it is there (D-70).
AGENT_MARKER = "agent-cmd"


def parse_args(argv):
    """Two words, either order, both optional - the driver's own arguments."""
    target, pace = "next", "balanced"
    for word in argv:
        if word in PACES:
            pace = word
        elif word in ("next", "until-paused") or ITEM_ID.match(word):
            target = word
        else:
            raise SystemExit(f"supervise: {word!r} is neither a target (next, until-paused, an item id) "
                             f"nor a pace ({', '.join(PACES)})")
    return target, pace


def agent_command(env=None):
    """(argv, None) for the agent command, or (None, why). LOOP_AGENT_CMD
    unset is the default; set, it is taken whole, and empty or unsplittable
    is refused rather than quietly read as the default."""
    env = os.environ if env is None else env
    text = env.get("LOOP_AGENT_CMD")
    if text is None:
        return shlex.split(DEFAULT_AGENT_CMD), None
    try:
        argv = shlex.split(text)
    except ValueError as e:
        return None, f"LOOP_AGENT_CMD is not a command line ({e})"
    if not argv:
        return None, "LOOP_AGENT_CMD is set but empty"
    return argv, None


def alarm_is_for(target, usage):
    """Whether an ALARM line may start a process of this run: one choosing
    its items, or one given that alarm by id."""
    if target in ("next", "until-paused"):
        return True
    words = usage.split()
    return len(words) > 1 and words[1] == target


def until_at(text, now):
    """The time a PAUSE line names, or None. One with no zone is UTC, and a
    time already past is now."""
    m = UNTIL.search(text or "")
    if not m:
        return None
    try:
        when = dt.datetime.fromisoformat(m.group(1))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    if when - now > dt.timedelta(days=8):
        return None
    return max(when, now)


def result_text(stdout, returncode):
    """(text, is_error, session) from what the command printed: JSON with the
    text under "result", or the text plain."""
    try:
        data = json.loads(stdout)
        if not isinstance(data, dict):
            raise ValueError("not an object")
        text = data.get("result")
        return (text if isinstance(text, str) else ""), bool(data.get("is_error")), data.get("session_id")
    except ValueError:
        return stdout or "", returncode != 0, None


def classify(stdout, returncode):
    """(kind, line, skips) from what the agent command printed.

    kind is MERGED, SKIPPED, DECIDE, STOP, LIMIT, PAUSE or NONE. A usage limit arrives in
    one of two forms, as it does for the driver: the agent's own LIMIT
    line, or text naming a limit and a reset - the command's error for a session
    the limit killed, or an agent that repeated the error instead of writing
    the line. An error naming a limit with no readable reset is still a
    limit; reset_at() gives it none and the caller waits FALLBACK_WAIT."""
    text, is_error, _ = result_text(stdout, returncode)
    skips = []
    s = SKIPS.search(text)
    if s:
        skips = [x for x in re.split(r"[,\s]+", s.group(1)) if ITEM_ID.match(x)]
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    if CONTRACT.match(first):
        kind = first.split()[0].rstrip(":")
        if kind == "SKIPPED":
            # The one item this process was given; a group's ids are joined by +.
            skips += [x for x in first.split()[1].rstrip(":").split("+") if ITEM_ID.match(x)]
        return kind, first, skips
    if LIMIT_WORDS.search(first) and (RESET.search(first) or EPOCH.search(first)):
        return "LIMIT", first, skips
    if (is_error or returncode != 0) and LIMIT_WORDS.search(text):
        return "LIMIT", first, skips
    return "NONE", first or f"(no result; exit {returncode})", skips


def prompt(target, skips):
    """What one process is given after the pace: `until-paused` is this
    script's to repeat, so a process is given `next`."""
    return ("next" if target == "until-paused" else target), (f" --skip {','.join(skips)}" if skips else "")


def command(argv, target, pace, skips):
    one, skip = prompt(target, skips)
    return list(argv) + [f"{one} {pace}{skip}"]


def log_path():
    """Where progress.sh writes: beside the main checkout, even from a
    worktree. The same derivation as progress.sh, which works on any git."""
    common = subprocess.run(["git", "rev-parse", "--git-common-dir"], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, check=False).stdout.strip() or ".git"
    return os.path.join(os.path.dirname(os.path.abspath(common)), ".claude", "loop", "progress.log")


def progress(stage):
    """One line in the log a person watches; the supervisor is an id of its own."""
    subprocess.run(["bash", os.path.join(HERE, "progress.sh"), "supervisor", stage], check=False)


def marker_path():
    """AGENT_MARKER beside the progress log, where merge-step.py looks."""
    return os.path.join(os.path.dirname(log_path()), AGENT_MARKER)


def start_check():
    """Whether start-check.sh lets an item start in the primary checkout."""
    return subprocess.run(["bash", os.path.join(HERE, "start-check.sh")], check=False).returncode == 0


def sleep_until(when):
    # In short steps against the wall clock, so a laptop that slept through
    # the reset wakes up and goes, rather than serving out a stale timer.
    while True:
        left = (when - dt.datetime.now(dt.timezone.utc)).total_seconds()
        if left <= 0:
            return
        time.sleep(min(left, 60))


class Run:
    """What an `until-paused` run counts between processes: the skip list it
    hands each one, and the driver's two stops."""

    def __init__(self):
        self.skips, self.skipped, self.holds = [], [], 0

    def after(self, kind, line, more):
        """None to start the next process, or the STOP line that ends the run."""
        self.skips = sorted(set(self.skips) | set(more))
        if kind == "MERGED":
            self.skipped, self.holds = [], 0
        elif kind == "SKIPPED":
            # The item this process skipped - not the run's whole list, which
            # an agent may repeat. The same item twice counts too: an agent
            # that did not pass over its --skip would otherwise be restarted
            # on it forever. A hold between two skips neither counts as one
            # nor resets the count.
            self.skipped.append(line.split()[1].rstrip(":"))
            if len(self.skipped) >= SKIPS_TO_STOP:
                return (f"STOP: two consecutive skips ({', '.join(self.skipped)}) - a blocker that "
                        "meets unrelated items is the environment, not the items")
        elif kind == "DECIDE":
            self.holds += 1
            if self.holds >= HOLDS_TO_STOP:
                return (f"STOP: {self.holds} holds with no merge between them - a rule or a classifier "
                        "refusing every item would otherwise label the whole queue")
        return None


def main(argv):
    target, pace = parse_args(argv)
    # Line by line, so its output interleaves with progress.sh's in order.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    agent, problem = agent_command()
    if problem:
        print(f"supervise: {problem}", file=sys.stderr)
        return 4
    if not shutil.which(agent[0]):
        print(f"supervise: the agent command's program {agent[0]!r} is not there - put it on PATH, "
              "or set LOOP_AGENT_CMD to a command that is (a run under which a person merges)",
              file=sys.stderr)
        return 4
    max_restarts = int(os.environ.get("LOOP_MAX_RESTARTS", "6"))

    # The process runs this too; running it here first costs nothing and saves
    # starting a whole session only for its first command to refuse.
    if not start_check():
        print("STOP: start-check.sh refused the primary checkout (above) - a person's to clear")
        return 2

    print(f"Loop: {target} at {pace}, supervised, one process per item. A process shows nothing until "
          f"it returns; its stages appear in {log_path()} - `tail -f` it from another terminal.")
    marker = None
    if "LOOP_AGENT_CMD" in os.environ:
        marker = marker_path()
        os.makedirs(os.path.dirname(marker), exist_ok=True)
        with open(marker, "w") as f:
            f.write(f"supervise.py pid {os.getpid()} is running under LOOP_AGENT_CMD; a person merges. "
                    "Delete this file only if that process is gone.\n")
        print("supervise: LOOP_AGENT_CMD is set, so this run does not merge - its item stops at a "
              "reviewed, green PR, a person merges it (merge-step.py before exits 6), and the STOP "
              "that returns ends the run, `until-paused` included")
    try:
        return drive(target, pace, agent, max_restarts)
    finally:
        if marker and os.path.exists(marker):
            os.remove(marker)


def drive(target, pace, agent, max_restarts):
    """Start processes until a result ends the run; the exit status."""
    run, idle = Run(), 0
    while True:
        # Look before starting: a process started with too little left would
        # only pause, or die mid-item on the limit (D-55).
        now = dt.datetime.now(dt.timezone.utc)
        usage, code = loop_usage.check(now)
        progress(f"usage: {usage[:200]}")
        if code == loop_usage.EXIT["WAIT"] or (code == loop_usage.EXIT["ALARM"]
                                                 and not alarm_is_for(target, usage)):
            when = until_at(usage, now) or now + FALLBACK_WAIT
            print(f"supervise: {usage}")
            sleep_until(when + dt.timedelta(minutes=1))
            continue
        cmd = command(agent, target, pace, run.skips)
        progress(f"agent started: {cmd[-1]}")
        started = dt.datetime.now(dt.timezone.utc)
        done = subprocess.run(cmd, stdout=subprocess.PIPE, text=True, errors="replace", check=False)
        kind, line, more = classify(done.stdout, done.returncode)
        session = result_text(done.stdout, done.returncode)[2]
        print(line)
        if session:
            print(f"  session {session}")
        progress(f"agent returned: {line[:120]}")

        if kind == "LIMIT":
            run.skips = sorted(set(run.skips) | set(more))
            now = dt.datetime.now(dt.timezone.utc)
            idle = idle + 1 if now - started < NO_WORK else 0
            if idle > max_restarts:
                print(f"supervise: {idle} limits in a row with no work between them; stopping", file=sys.stderr)
                return 4
            when = reset_at(line, now) or reset_at(done.stdout, now)
            if when is None:
                when, note = now + FALLBACK_WAIT, "reset time not readable"
            else:
                when, note = when + dt.timedelta(minutes=1), "reset"
            if idle:
                # The limit had not lifted when the last process started.
                when = max(when, now + BACKOFF * 2 ** (idle - 1))
                note += f", still in force ({idle} of {max_restarts})"
            note = f"{note} - resuming at {when.astimezone().isoformat(timespec='minutes')}"
            print(f"supervise: usage limit, {note}")
            progress(f"usage limit, {note}")
            sleep_until(when)
            continue
        if kind == "PAUSE":
            # The agent stopped before an item because the usage check said
            # wait: no limit was hit, so this is not one of the limits
            # LOOP_MAX_RESTARTS counts - and no work was done either, so it
            # leaves the count of those as it found it.
            run.skips = sorted(set(run.skips) | set(more))
            now = dt.datetime.now(dt.timezone.utc)
            when = until_at(line, now)
            note = "pause" if when else "pause, time not readable"
            when = (when or now + FALLBACK_WAIT) + dt.timedelta(minutes=1)
            note = f"{note} - resuming at {when.astimezone().isoformat(timespec='minutes')}"
            print(f"supervise: usage {note}")
            progress(f"usage {note}")
            sleep_until(when)
            continue
        if kind in ("MERGED", "SKIPPED", "DECIDE"):
            idle = 0
            if target == "until-paused":
                stop = run.after(kind, line, more)
                if stop is None:
                    continue
                print(stop)
                progress(stop[:120])
                if run.skips:
                    print(f"Skipped: {', '.join(run.skips)}")
                return 2
            return {"MERGED": 0, "SKIPPED": 3, "DECIDE": 5}[kind]
        if run.skips or more:
            print(f"Skipped: {', '.join(sorted(set(run.skips) | set(more)))}")
        if kind == "STOP":
            return 2
        print("supervise: no contract line - not a merge and not a PASS. Check `gh pr list --state open` "
              "and `git worktree list` before starting again.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
