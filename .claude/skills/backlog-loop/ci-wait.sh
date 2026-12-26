#!/usr/bin/env bash
# Wait for a PR's four required checks - `check (3.9)`, `check (3.12)`, `web`
# and `lint`, in that order - on the commit last pushed to its branch,
# never the commit before it (CR-113): `ci_wait.py` beside this says how that
# commit is settled. Prints "PR N core checks at <sha>: a,b,c,d" when none is
# pending - exit 0 when all four pass and the PR's head is that commit, 2
# when any failed - or "PR N timeout at <sha>: ..." with exit 1 after ~20
# minutes. A check not yet registered for that commit counts as pending.
# Exit 3 is a PR with no check registered that is CONFLICTING. Exit 4 is a gh
# that cannot do this job at all - absent or unauthenticated - and is
# deliberately not 2: a caller gating on the exit status would read 2 as a
# failed check and go looking for a defect in the diff that is not there.
#   bash ci-wait.sh 123            (the branch's tip, as the remote has it)
#   bash ci-wait.sh 123 <sha>      (that commit, all forty characters)
# In the foreground, with the Bash tool's maximum timeout, run again if the
# tool times out first (PM-39): a fork that backgrounds this and ends its
# turn has returned, and the result lands where nothing acts on it.
set -u
here=$(dirname "$0")
# An unusable gh used to be twenty minutes of silence here, not an error: its
# empty answer read as "no check has registered yet". Stop on the first call
# instead; `ci_wait.py` asks `--diagnose` again on the first empty answer.
python3 "$here/gh_preflight.py" || exit 4
exec python3 "$here/ci_wait.py" "$@"
