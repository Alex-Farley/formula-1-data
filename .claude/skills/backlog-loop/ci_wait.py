#!/usr/bin/env python3
"""Wait for a pull request's four required checks, on the commit last pushed.

    python3 ci_wait.py <PR> [<sha>]     (ci-wait.sh is how it is called)

WHY THIS FILE EXISTS
    `ci-wait.sh` used to read `gh pr checks`, which answers for the commit
    the pull request names as its head, and straight after a push that can
    still be the previous one. On #1206 (AF-129) a fork pushed 33fda09 over
    5a5b9cd, ran `ci-wait.sh` at once, and was told `pass,pass,pass`, while
    twenty seconds later the new head's checks were pending: the previous
    head's green. A fork that trusted that exit would have merged on a green
    it never got (CR-113).

    So the commit is settled first and the checks are read for it alone.
    The commit is the one named on the command line, else the branch's tip
    as the remote itself reports it (`git ls-remote`, which a push has
    updated by the time it returns), else - for a branch from another
    repository, or a remote that cannot be read - the pull request's own
    `headRefOid`, where the race above can still occur, and stderr says so.
    Its check runs are
    read by commit (`commits/<sha>/check-runs`), each one's `head_sha`
    compared again, so a run for any other commit is never counted; none
    yet registered is pending, as it always was. A green is reported only
    once the pull request names that commit as its head, because a green
    for a commit the pull request does not carry is not a green for the
    pull request.

EXITS, the codes unchanged from before CR-113; 0 takes in `lint` since CR-73
    0 all four passed; 2 one finished other than passing; 1 the wait timed
    out (forty reads, thirty seconds apart), a pull request that cannot be
    read included; 3 no check registered and the pull request is
    CONFLICTING; 4 `gh` is absent or holds no working credential, with gh's
    own words and gh_preflight's note on stderr - see `ci-wait.sh`, which
    says why that is not 2.
"""
import json
import os
import re
import subprocess
import sys
import time

# The four the merge gate names (SKILL.md, *Never slides*) and `main`'s branch
# protection requires; a test holds this to SKILL.md's list and to ci.yml's
# jobs (CR-73). The words printed are in this order.
CORE = ("check (3.9)", "check (3.12)", "web", "lint")
TRIES, PAUSE = 40, 30
HERE = os.path.dirname(os.path.abspath(__file__))


def run(cmd, capture=True):
    """(exit status, stdout, stderr); a missing binary is a failure, not a
    raise. Uncaptured, the command writes to this script's own streams."""
    try:
        r = subprocess.run(cmd, capture_output=capture, text=True, check=False)
    except FileNotFoundError:
        return 127, "", f"{cmd[0]}: not found\n"
    return r.returncode, r.stdout or "", r.stderr or ""


# gh's stderr from its last failed call, which `unusable` prints before the
# preflight's note, as every caller of gh_preflight does.
said_by_gh = ""


def gh_json(*args):
    """gh's JSON answer, or None when gh failed or answered nothing."""
    global said_by_gh
    code, out, err = run(["gh", *args])
    if code != 0 or not out.strip():
        said_by_gh = err
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def unusable():
    """True when gh is absent or holds no working credential, after saying
    so: gh's own stderr, then gh_preflight's note, which reaches stderr
    uncaptured. A subprocess, not an import: gh_preflight exits 2 for that,
    and 2 means a failed check here. Asked once a run, on the first failed
    read; a failure it clears is waited on like a check not yet
    registered."""
    sys.stderr.write(said_by_gh)
    cmd = [sys.executable, os.path.join(HERE, "gh_preflight.py"), "--diagnose"]
    return run(cmd, capture=False)[0] != 0


def pull_request(n):
    return gh_json("pr", "view", str(n), "--json",
                   "headRefOid,headRefName,isCrossRepository,mergeable")


def pushed_sha(pr):
    """The branch's tip as the remote reports it, or None."""
    if pr.get("isCrossRepository") or not pr.get("headRefName"):
        return None
    code, out, _ = run(["git", "ls-remote", "origin", f"refs/heads/{pr['headRefName']}"])
    words = out.split()
    return words[0] if code == 0 and words else None


def check_runs(sha):
    """The commit's latest check runs, or None when gh could not answer."""
    d = gh_json("api", f"repos/{{owner}}/{{repo}}/commits/{sha}/check-runs?per_page=100")
    return None if d is None else d.get("check_runs", [])


def bucket(run_):
    """gh's own word for a check run's state, which this script printed
    before CR-113 and still prints."""
    if run_.get("status") != "completed":
        return "pending"
    c = (run_.get("conclusion") or "").lower()
    if c == "success":
        return "pass"
    if c in ("skipped", "neutral"):
        return "skipping"
    if c == "cancelled":
        return "cancel"
    return "fail"


def states(sha, runs):
    """One word per core check, for `sha` alone: `?` where no run for that
    commit has registered, `pending` where any has not finished, `pass` only
    where every run of that name passed (a dispatch can add a second), and
    otherwise the first word that is not a pass."""
    out = []
    for name in CORE:
        words = [bucket(r) for r in runs if r.get("name") == name and r.get("head_sha") == sha]
        if not words:
            out.append("?")
        elif "pending" in words:
            out.append("pending")
        else:
            out.append(next((w for w in words if w != "pass"), "pass"))
    return out


def wait(n, given=None, tries=TRIES, pause=PAUSE, sleep=time.sleep):
    sha, said, asked = given, "no check registered", False
    for i in range(tries):
        if i:
            sleep(pause)
        runs = None
        if sha is None:
            pr = pull_request(n)
            if pr is not None:
                sha = pushed_sha(pr)
                if sha is None and pr.get("headRefOid"):
                    sha = pr["headRefOid"]
                    print(f"PR {n}: the branch's tip was not read from origin (a branch in "
                          "another repository or no longer on origin, or a remote that could "
                          "not be read), so this "
                          f"reads the pull request's own head, {sha[:7]}, which can lag a "
                          "push (CR-113)", file=sys.stderr)
        if sha is not None:
            runs = check_runs(sha)
        if runs is None:
            if not asked:
                asked = True
                if unusable():
                    return 4
            continue
        words = states(sha, runs)
        said = ",".join(words)
        if words == ["?"] * len(CORE):
            # Usually CONFLICTING, so CI never started: say so now rather
            # than after twenty minutes.
            if (pull_request(n) or {}).get("mergeable") == "CONFLICTING":
                print(f"PR {n} is CONFLICTING - merge main into the branch first")
                return 3
            continue
        if "?" in words or "pending" in words:
            continue
        if words != ["pass"] * len(CORE):
            print(f"PR {n} core checks at {sha[:7]}: {said}")
            return 2
        head = (pull_request(n) or {}).get("headRefOid")
        if head != sha:
            said = f"{said}, but the pull request's head is {(head or '?')[:7]}"
            continue
        print(f"PR {n} core checks at {sha[:7]}: {said}")
        return 0
    print(f"PR {n} timeout at {(sha or '?')[:7]}: {said}")
    return 1


def main(argv):
    # A whole sha only: a run's `head_sha` and the pull request's head are
    # compared with it as they stand, and an abbreviation would match
    # neither and wait out the twenty minutes.
    if (not argv or not argv[0].isdigit() or len(argv) > 2
            or (len(argv) == 2 and not re.fullmatch(r"[0-9a-f]{40}", argv[1]))):
        print("usage: ci-wait.sh <PR number> [<full 40-character commit sha>]", file=sys.stderr)
        return 1
    return wait(int(argv[0]), argv[1] if len(argv) == 2 else None)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
