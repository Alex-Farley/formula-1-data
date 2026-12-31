#!/usr/bin/env python3
"""Which model implements the next item: the Sonnet trial's one rule (AF-144).

    python3 .claude/skills/backlog-loop/next.py --implementer [--skip A,B] [--max-size S] [--large-first]
    git diff --name-only origin/main...HEAD | python3 .claude/skills/backlog-loop/implementer.py

THE TRIAL
    On 2026-10-24 `/usage` put the week at Opus 98 %, Sonnet 2 %: every fork
    implemented on the session's model. The maintainer agreed a trial (AF-144,
    #1150): Sonnet implements XS and S items, review unchanged, and the trial
    is reverted if first-pass FAILs or missed findings come out worse over ten
    items than over the last ten XS and S items Opus implemented. D-60.

    The route is a second forked skill, `backlog-item-sonnet`, whose
    frontmatter says `model: sonnet`. That key is live in a fork - probed
    2026-10-27 by the per-model usage `claude -p --output-format json`
    reports - so the driver chooses the model per item by choosing the skill,
    in the session it already runs, and no second process is needed.

WHAT KEEPS AN ITEM ON OPUS
    `choose()` below, in the order it asks, which is cheapest first:
    a `claude/` branch or pull request already open, which the next fork
    finishes whatever it is; no eligible head; an alarm or a security alert;
    a data item by its source label (DATA_SOURCES); a size other than XS or S, `?` included; a protected path named anywhere
    in the title or body; and the trial already holding TRIAL_ITEMS pull
    requests, merged or open, labelled LABEL. The trial stopped itself at ten,
    and AF-146 measured it and kept the route. The stop stays until AF-207 has
    measured the ordinary fork's effort, whose figures lifting it would move;
    AF-208 lifts it.

    A protected path is one where the item says Opus stays whatever the size:
    the data paths and the publishing paths, with the paths D-19 already
    gives an Opus first pass. The body is a claim about where the work lands
    (D-34), so the fork checks again against the code before claiming, and
    `precheck.sh` checks the diff itself: a pull request labelled LABEL that
    touches a protected path is refused there, with this script read from
    origin/main rather than the branch. Run with paths on stdin, it prints
    the protected ones and exits 1 when there are any.
"""
import re
import sys

LABEL = "implementer: sonnet"
TRIAL_ITEMS = 10
SMALL = ("XS", "S")

# Files by name wherever they sit, and directories by their leading segment.
# A directory is matched only at the start of a path or after a space or a
# backtick, so `web/src/data/` is not `data/`. The item's own list - the data
# paths, the workflows, the release, export_json.py, prepare-assets.js - with
# the rest of what D-19 gives an Opus first pass (schema.sql, prerender.js),
# the rest of the deploy chain AGENTS.md names (package.json and its lock,
# parquet-bundle.mjs, wrangler.jsonc), and the licence texts, which are what
# make the published database redistributable. Then the committed artefacts,
# and the files of the loop's controls - this guard, the precheck and its
# floors, the verdict, the merge gate, the reviewers, the command that starts
# one out of process, and the procedure they enforce, with the rules file and
# Claude Code's adapter notes, which hold the rest of it (AF-119): a diff
# that could rewrite the rule could pass its own check. Since AF-147 the whole
# of the loop's script directory is protected, with the harness settings and
# the loop's tests, and every script in that directory and both settings files
# are named here as well, because a body may name one by its file name alone,
# which a directory prefix does not catch. A loop test is caught by its path.
PROTECTED_FILES = ("build.py", "verify.py", "schema.sql", "export_json.py",
                   "prepare-assets.js", "prerender.js", "parquet-bundle.mjs",
                   "package.json", "package-lock.json", "wrangler.jsonc", "ATTRIBUTION.md",
                   "CODEOWNERS", "f1.db", "f1-geometry.db", "f1_compat.json", "checks.txt",
                   "implementer.py", "precheck.sh", "verdict.sh", "merge-step.py", "ci-wait.sh", "ci_wait.py",
                   "floors.py", "merge-main.py", "review-prompt.md", "review.py", "next.py",
                   "supervise.py", "file.py", "loop_cache.py", "loop_usage.py", "gh_preflight.py",
                   "progress.sh", "start-check.sh", "settings.json", "settings.local.json",
                   "AGENTS.md", "CLAUDE.md")
# LICENSE, LICENSE-DATA, LICENSE-GEOMETRY and whatever joins them.
LICENCE = re.compile(r"(?<![\w-])LICEN[CS]E[\w.-]*")
# Prefixes, not only directories: `.claude/settings` is settings.json and
# settings.local.json, and the last three are the loop's own tests - the
# queue scripts', the supervisor's and usage readings', and the merge gate's.
PROTECTED_DIRS = ("data/", "harvest/", "tools/", ".github/", ".claude/agents/",
                  ".claude/skills/backlog-item/", ".claude/skills/backlog-item-sonnet/",
                  ".claude/skills/backlog-loop/", ".claude/settings", "tests/test_backlog_",
                  "tests/test_loop_", "tests/test_merge_step")
# The release is a workflow (release.yml), and so is the refresh; a body names
# one by its file name more often than by its directory.
WORKFLOW = re.compile(r"\b[\w-]+\.ya?ml\b")
# Items whose source is the data itself: live and current-season rows, what
# Wikipedia tabulates, and the project's own record (known_gaps,
# discrepancies, a verify.py warning). Their work lands in data/ or harvest/
# whether or not the body says so - LV-11 names no path at all.
DATA_SOURCES = ("source: live data", "source: Wikipedia survey", "source: project record")


def _dir_pattern(d):
    # After the start, a space, a quote, a bracket or emphasis, or a GitHub
    # file URL's branch segment - each lookbehind fixed width, as re needs.
    before = (r"^", r"(?<=[\s`'\"(\[*>:,])", r"(?<=/blob/main/)", r"(?<=/tree/main/)")
    return re.compile(r"(?:" + "|".join(before) + r")(?:\./)?" + re.escape(d), re.M)


DIRS = [_dir_pattern(d) for d in PROTECTED_DIRS]
FILES = [re.compile(r"(?<![\w-])" + re.escape(f) + r"\b") for f in PROTECTED_FILES]


def protected_in_text(text):
    """The protected paths a title or body names, sorted. Over-matching is
    the safe direction: it keeps an item on Opus."""
    found = set()
    for name, rx in zip(PROTECTED_FILES, FILES):
        if rx.search(text):
            found.add(name)
    for name, rx in zip(PROTECTED_DIRS, DIRS):
        if rx.search(text):
            found.add(name)
    found.update(m.group(0) for m in WORKFLOW.finditer(text))
    found.update(m.group(0) for m in LICENCE.finditer(text))
    return sorted(found)


def protected_files(paths):
    """The changed files, as `git diff --name-only` prints them, that are
    protected."""
    out = []
    for p in paths:
        p = p.strip()
        if not p:
            continue
        base = p.rsplit("/", 1)[-1]
        if (base in PROTECTED_FILES or LICENCE.fullmatch(base)
                or any(p.startswith(d) for d in PROTECTED_DIRS)):
            out.append(p)
    return out


def choose(head, open_work, trial_count):
    """("sonnet", why) or ("opus", why) for the item the fork would take.

    head        the queue's next eligible row, or None
    open_work   True when a `claude/` branch or pull request is open
    trial_count a callable returning how many pull requests carry LABEL,
                merged or open; called only when every other test passes,
                because it is the one that costs a GitHub read"""
    if open_work:
        return "opus", "a claude/ branch or pull request is open, and the fork finishes it whatever it is"
    if head is None:
        return "opus", "no eligible item; the fork says why"
    labels = set(head["labels"])
    if labels & {"refresh-failing", "results-late"} or "source: security" in labels:
        return "opus", f"{head['ident']} is an alarm or a security alert"
    data = sorted(labels & set(DATA_SOURCES))
    if data:
        return "opus", f"{head['ident']} is a data item ({data[0]})"
    size = next((lb[6:] for lb in head["labels"] if lb.startswith("size: ")), "?")
    if size not in SMALL:
        return "opus", f"{head['ident']} is size {size}"
    named = protected_in_text(head["title"] + "\n" + head.get("body", ""))
    if named:
        return "opus", f"{head['ident']} names a protected path: {', '.join(named)}"
    count = trial_count()
    if count >= TRIAL_ITEMS:
        return "opus", f"the trial holds {count} pull requests labelled '{LABEL}'; it is measured and kept, and the stop stays until AF-208 lifts it"
    return "sonnet", f"{head['ident']} is size {size} and names no protected path ({count} of {TRIAL_ITEMS})"


def main():
    hits = protected_files(sys.stdin.read().splitlines())
    for p in hits:
        print(p)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
