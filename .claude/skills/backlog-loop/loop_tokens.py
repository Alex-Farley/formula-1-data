#!/usr/bin/env python3
"""Count what each of the loop's contexts read and wrote, from the transcripts.

    python3 .claude/skills/backlog-loop/loop_tokens.py
    python3 .claude/skills/backlog-loop/loop_tokens.py --since 2026-12-11 --until 2026-12-25
    python3 .claude/skills/backlog-loop/loop_tokens.py --session <ID> [--session <ID>...]

WHY THIS EXISTS
    The loop's shape rests on which context spends the tokens: the driver,
    the fork or the reviewers. That was measured by hand on 2026-09-13,
    before the fork existed, and again on 2026-09-16, and in between the
    first figure went on being quoted after the change it justified had
    turned it round (PM-40, docs/DECISIONS.md D-16 and D-18). A figure that
    must be measured again before it is quoted needs measuring to be one
    command.

WHAT IT READS
    Claude Code's own transcripts, on this machine, and nothing else: a
    session is `<ID>.jsonl` under `projects/` in the agent's configuration
    directory (CLAUDE_CONFIG_DIR, or `.claude` in the home directory), in a
    folder named for the checkout the session ran in, and each context it
    started is a file under `<ID>/subagents/`. The folder is worked out from
    the primary checkout, so it is right from a worktree too; --dir names
    another. Only a session that ran a backlog-item fork is counted. Claude
    Code deletes old transcripts, so an old run cannot be measured again:
    the entry that quotes a figure is then its only record.

WHAT IT COUNTS
    Each API response once. A transcript writes a response as one line per
    content block, each repeating the whole response's usage, so adding up
    lines would count one response several times. The call that compacts a
    long context is not in its transcript, so it is not counted.

    context   input + cache writes + cache reads: what the turn carried
    raw       context + output
    weighted  input + 1.25 x 5-minute cache writes + 2 x 1-hour cache writes
              + 0.1 x cache reads + 5 x output, in input-token equivalents

    Cache reads are most of raw and the cheapest part of it, which is why
    both are printed. The weights are the prices relative to one model's own
    input, so weighted does not compare an Opus context with a Sonnet one.

    --since and --until are dates, UTC, both inclusive, held against the day
    a session began. A session still running is counted as far as it has got.
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import statistics
import subprocess
import sys

FORK = re.compile(r"\ABase directory for this skill: \S*/backlog-item(-sonnet)?\s")


def config_dir(env=None):
    env = os.environ if env is None else env
    return env.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def primary_checkout(here=None):
    """The checkout the loop's sessions start in, whichever worktree this runs from."""
    out = subprocess.run(["git", "worktree", "list", "--porcelain"],
                         cwd=here or os.path.dirname(os.path.abspath(__file__)),
                         capture_output=True, text=True, check=True).stdout
    return out.splitlines()[0].partition(" ")[2]


def folder(checkout):
    """The name Claude Code gives a checkout's transcripts: every other character is a dash."""
    return re.sub(r"[^A-Za-z0-9]", "-", checkout)


def read(path):
    """The records of one transcript. A line cut short, as in a session still running, is passed over."""
    with open(path, encoding="utf-8") as f:
        for text in f:
            try:
                yield json.loads(text)
            except ValueError:
                continue


def opening(records):
    """The text of the first message, which for a forked skill is the skill itself."""
    for r in records:
        content = (r.get("message") or {}).get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "".join(b.get("text", "") for b in content if isinstance(b, dict))
    return ""


def turns(records):
    """One (context, raw, weighted) per API response, in the order they were first written."""
    seen = {}
    for r in records:
        message = r.get("message") or {}
        usage = message.get("usage")
        if r.get("type") != "assistant" or not usage or message.get("model") == "<synthetic>":
            continue
        seen[message["id"]] = usage
    out = []
    for u in seen.values():
        fresh, reads, output = (u.get(k) or 0 for k in
                                ("input_tokens", "cache_read_input_tokens", "output_tokens"))
        writes = u.get("cache_creation_input_tokens") or 0
        hour = (u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
        context = fresh + writes + reads
        out.append((context, context + output,
                    fresh + 1.25 * (writes - hour) + 2 * hour + 0.1 * reads + 5 * output))
    return out


def session(path):
    """(the day it began, [(kind, turns)]) for one session; None if it ran no backlog-item fork."""
    contexts = []
    for sub in sorted(glob.glob(os.path.join(glob.escape(path[:-len(".jsonl")]),
                                             "subagents", "*.jsonl"))):
        records = list(read(sub))
        if FORK.match(opening(records)):
            kind = "fork"
        else:
            try:
                with open(sub[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as f:
                    kind = json.load(f).get("agentType") or "unnamed"
            except (OSError, ValueError):
                kind = "unnamed"
        contexts.append((kind, turns(records)))
    if not any(kind == "fork" for kind, _ in contexts):
        return None
    records = list(read(path))
    began = min((r["timestamp"] for r in records if r.get("timestamp")), default="")[:10]
    return began, [("driver", turns(records))] + contexts


def table(sessions):
    """The lines to print, for a list of what session() returned."""
    kinds = {}
    for _, contexts in sessions:
        for kind, counted in contexts:
            kinds.setdefault(kind, []).append(counted)
    raw = sum(t[1] for runs in kinds.values() for run in runs for t in run)
    weighted = sum(t[2] for runs in kinds.values() for run in runs for t in run)
    days = sorted(began for began, _ in sessions)
    lines = [f"{len(sessions)} sessions, begun {days[0]} to {days[-1]}; "
             f"{len(kinds['fork'])} backlog-item forks", "",
             f"{'context':<26}{'number':>7}{'turns':>7}{'median ctx':>12}"
             f"{'raw':>10}{'':>6}{'weighted':>10}{'':>6}"]
    order = {"driver": 0, "fork": 1}
    for kind in sorted(kinds, key=lambda k: (order.get(k, 2), k)):
        flat = [t for run in kinds[kind] for t in run]
        r, w = sum(t[1] for t in flat), sum(t[2] for t in flat)
        median = f"{statistics.median(t[0] for t in flat):,.0f}" if flat else "-"
        lines.append(f"{kind:<26}{len(kinds[kind]):>7}{len(flat):>7}{median:>12}"
                     f"{r / 1e6:>9.2f}M{share(r, raw):>6}{w / 1e6:>9.2f}M{share(w, weighted):>6}")
    lines.append(f"{'total':<52}{raw / 1e6:>9.2f}M{'':>6}{weighted / 1e6:>9.2f}M")
    return lines


def share(part, whole):
    return f"{100 * part / whole:.0f}%" if whole else "-"


def main(argv):
    parser = argparse.ArgumentParser(description="The loop's tokens by context, from the transcripts.")
    parser.add_argument("--session", action="append", metavar="ID")
    parser.add_argument("--since", type=dt.date.fromisoformat, metavar="YYYY-MM-DD")
    parser.add_argument("--until", type=dt.date.fromisoformat, metavar="YYYY-MM-DD")
    parser.add_argument("--dir", help="the folder of transcripts, if not this checkout's own")
    args = parser.parse_args(argv)
    where = args.dir or os.path.join(config_dir(), "projects", folder(primary_checkout()))
    counted = []
    for path in sorted(glob.glob(os.path.join(glob.escape(where), "*.jsonl"))):
        if args.session and os.path.basename(path)[:-len(".jsonl")] not in args.session:
            continue
        found = session(path)
        if not found:
            continue
        if args.since and found[0] < args.since.isoformat():
            continue
        if args.until and found[0] > args.until.isoformat():
            continue
        counted.append(found)
    if not counted:
        print(f"loop_tokens: no session with a backlog-item fork in {where} matches", file=sys.stderr)
        return 1
    print("\n".join(table(counted)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
