"""What ci-wait.sh counts as green, and for which commit.

WHY THIS FILE EXISTS
    CR-113: straight after a push, `gh pr checks` answered for the previous
    head and `ci-wait.sh` exited 0 on a green the new head never had. These
    tests hand `ci_wait.py` GitHub's answers - including one that still
    holds the old commit's passing checks - and watch what it decides.
"""
import importlib.util
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOP = os.path.join(ROOT, ".claude", "skills", "backlog-loop")
spec = importlib.util.spec_from_file_location("backlog_ci_wait", os.path.join(LOOP, "ci_wait.py"))
cw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cw)

OLD, NEW = "5a5b9cd" + "0" * 33, "33fda09" + "1" * 33


# Written out rather than read from cw.CORE, so that a check dropped there
# fails here.
CHECKS = ("check (3.9)", "check (3.12)", "web", "lint")


def runs(sha, *conclusions, status="completed"):
    return [{"name": name, "head_sha": sha, "status": status, "conclusion": c}
            for name, c in zip(CHECKS, conclusions)]


GREEN_OLD = runs(OLD, *["success"] * 4)
GREEN_NEW = runs(NEW, *["success"] * 4)


class Fake:
    """Stands in for gh, git and gh_preflight. `checks` maps a commit to the
    successive answers its check-runs read gives; `heads` is the pull
    request's headRefOid on successive reads."""

    def __init__(self, checks, heads=(OLD,), tip=NEW, cross=False, mergeable="MERGEABLE",
                 diagnose_fails=False, gh_down=False, api_down=False):
        self.checks = {k: list(v) for k, v in checks.items()}
        self.heads, self.tip, self.cross = list(heads), tip, cross
        self.mergeable, self.diagnose_fails, self.gh_down = mergeable, diagnose_fails, gh_down
        self.api_down = api_down
        self.asked = []

    def run(self, cmd, capture=True):
        self.asked.append(cmd)
        if cmd[0] == sys.executable:
            # The preflight's note must reach stderr, so it is never captured.
            assert capture is False, cmd
            return (2 if self.diagnose_fails else 0), "", ""
        if cmd[:3] == ["git", "ls-remote", "origin"]:
            return (0, f"{self.tip}\t{cmd[3]}\n", "") if self.tip else (2, "", "")
        if self.gh_down or (self.api_down and cmd[:2] == ["gh", "api"]):
            return 1, "", "gh: HTTP 401: Bad credentials\n"
        if cmd[:3] == ["gh", "pr", "view"]:
            head = self.heads.pop(0) if len(self.heads) > 1 else self.heads[0]
            return 0, json.dumps({"headRefOid": head, "headRefName": "claude/x",
                                  "isCrossRepository": self.cross,
                                  "mergeable": self.mergeable}), ""
        if cmd[:2] == ["gh", "api"]:
            sha = cmd[2].split("/commits/")[1].split("/")[0]
            answers = self.checks.get(sha, [[]])
            got = answers.pop(0) if len(answers) > 1 else answers[0]
            return 0, json.dumps({"total_count": len(got), "check_runs": got}), ""
        raise AssertionError(cmd)


def wait(fake, given=None, tries=3, stderr=False):
    saved = cw.run
    cw.run = fake.run
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cw.wait(1206, given, tries=tries, pause=0, sleep=lambda s: None)
    finally:
        cw.run = saved
    return (code, out.getvalue(), err.getvalue()) if stderr else (code, out.getvalue())


class CountsOnlyThePushedCommit(unittest.TestCase):
    def test_the_old_heads_green_is_not_a_pass(self):
        # #1206 exactly: the pull request still names the old head, whose
        # checks passed, and the new head has none registered yet.
        fake = Fake({OLD: [GREEN_OLD], NEW: [[]]}, heads=(OLD,))
        code, said = wait(fake)
        self.assertEqual(code, 1, said)
        self.assertIn("timeout at 33fda09", said)
        asked = [c[2] for c in fake.asked if c[:2] == ["gh", "api"]]
        self.assertTrue(asked and all(f"/commits/{NEW}/" in a for a in asked), asked)

    def test_a_run_for_another_commit_is_never_counted(self):
        # An answer that mixes in the old commit's runs, as a rollup read
        # mid-push could, counts only the runs carrying the new commit.
        fake = Fake({NEW: [GREEN_OLD + runs(NEW, "success", status="in_progress")]}, heads=(NEW,))
        self.assertEqual(cw.states(NEW, GREEN_OLD), ["?"] * 4)
        code, said = wait(fake)
        self.assertEqual(code, 1, said)
        self.assertIn("pending,?,?,?", said)

    def test_green_waits_for_the_pull_request_to_name_the_commit(self):
        fake = Fake({NEW: [GREEN_NEW]}, heads=(OLD, OLD, OLD, OLD))
        code, said = wait(fake)
        self.assertEqual(code, 1, said)
        self.assertIn("head is 5a5b9cd", said)
        fake = Fake({NEW: [GREEN_NEW]}, heads=(OLD, OLD, NEW))
        code, said = wait(fake)
        self.assertEqual(code, 0, said)
        self.assertIn("core checks at 33fda09: pass,pass,pass,pass", said)

    def test_pending_then_green(self):
        web_queued = GREEN_NEW[:2] + runs(NEW, *[None] * 4, status="queued")[2:3] + GREEN_NEW[3:]
        fake = Fake({NEW: [[], web_queued, GREEN_NEW]}, heads=(NEW,))
        self.assertEqual(wait(fake, tries=2)[0], 1)
        fake = Fake({NEW: [[], web_queued, GREEN_NEW]}, heads=(NEW,))
        self.assertEqual(wait(fake, tries=3)[0], 0)

    def test_a_check_not_yet_registered_is_pending_not_failed(self):
        fake = Fake({NEW: [GREEN_NEW[:2]]}, heads=(NEW,))
        code, said = wait(fake)
        self.assertEqual(code, 1, said)
        self.assertIn("pass,pass,?,?", said)

    def test_a_failed_check_is_2(self):
        fake = Fake({NEW: [runs(NEW, "success", "failure", "success", "success")]}, heads=(NEW,))
        code, said = wait(fake)
        self.assertEqual(code, 2)
        self.assertIn("pass,fail,pass,pass", said)


class WaitsOnTheFourTheMergeGateNames(unittest.TestCase):
    """CR-73: `lint` was in the merge gate and in branch protection, and not
    in what this script waited on, so exit 0 could stand over a red lint."""

    def test_lint_red_missing_or_running_is_not_a_pass(self):
        for lint, code, word in ((runs(NEW, *["failure"] * 4)[3:], 2, "fail"),
                                 ([], 1, "?"),
                                 (runs(NEW, *[None] * 4, status="in_progress")[3:], 1, "pending")):
            with self.subTest(lint=word):
                got, said = wait(Fake({NEW: [GREEN_NEW[:3] + lint]}, heads=(NEW,)))
                self.assertEqual(got, code, said)
                self.assertIn(f"pass,pass,pass,{word}", said)

    def test_the_skill_names_the_same_checks(self):
        with open(os.path.join(ROOT, ".claude", "skills", "backlog-item", "SKILL.md"), encoding="utf-8") as f:
            skill = f.read()
        named = re.search(r"\*\*Never slides, at any pace:\*\*.*?; (`check [^;]*?)\s+green;", skill, re.S)
        self.assertIsNotNone(named, "SKILL.md's *Never slides* no longer lists the checks")
        self.assertEqual(sorted(re.findall(r"`([^`]+)`", named.group(1))), sorted(cw.CORE))

    def test_every_check_is_a_job_of_ci_yml(self):
        # A name no job carries would be `?` until the timeout.
        with open(os.path.join(ROOT, ".github", "workflows", "ci.yml"), encoding="utf-8") as f:
            jobs = f.read().split("\njobs:\n", 1)[1]
        names = set(re.findall(r"^  ([\w-]+):$", jobs, re.M))
        versions = re.search(r"python-version: \[(.*?)\]", jobs).group(1)
        names |= {f"check ({v})" for v in re.findall(r'"([^"]+)"', versions)}
        self.assertLessEqual(set(cw.CORE), names)


class SettlesTheCommit(unittest.TestCase):
    def test_a_named_commit_wins(self):
        fake = Fake({OLD: [GREEN_OLD], NEW: [GREEN_NEW]}, heads=(OLD,))
        self.assertEqual(wait(fake, given=OLD)[0], 0)
        self.assertFalse(any(c[:2] == ["git", "ls-remote"] for c in fake.asked))

    def test_another_repositorys_branch_falls_back_to_the_pull_request(self):
        fake = Fake({OLD: [GREEN_OLD], NEW: [GREEN_NEW]}, heads=(OLD,), cross=True)
        code, said = wait(fake)
        self.assertEqual(code, 0, said)
        self.assertIn("at 5a5b9cd", said)
        self.assertFalse(any(c[:2] == ["git", "ls-remote"] for c in fake.asked))

    def test_an_unreadable_remote_falls_back_to_the_pull_request_and_says_so(self):
        fake = Fake({OLD: [GREEN_OLD]}, heads=(OLD,), tip=None)
        code, _, err = wait(fake, stderr=True)
        self.assertEqual(code, 0)
        self.assertIn("5a5b9cd, which can lag a push", err)


class OtherExits(unittest.TestCase):
    def test_conflicting_with_nothing_registered_is_3(self):
        fake = Fake({NEW: [[]]}, heads=(OLD,), mergeable="CONFLICTING")
        self.assertEqual(wait(fake)[0], 3)

    def test_a_gh_that_cannot_answer_is_4_and_says_why(self):
        code, _, err = wait(Fake({}, gh_down=True, diagnose_fails=True), stderr=True)
        self.assertEqual(code, 4)
        self.assertIn("Bad credentials", err)

    def test_a_failed_first_check_runs_read_is_diagnosed(self):
        fake = Fake({}, heads=(NEW,), api_down=True, diagnose_fails=True)
        self.assertEqual(wait(fake)[0], 4)
        self.assertTrue(any(c[:2] == ["gh", "api"] for c in fake.asked))

    def test_a_failure_the_diagnosis_clears_is_waited_on_not_4(self):
        # A transient failure, or a wrong PR number: pending, as before CR-113.
        fake = Fake({}, gh_down=True)
        self.assertEqual(wait(fake)[0], 1)
        self.assertEqual(sum(c[0] == sys.executable for c in fake.asked), 1)
        fake = Fake({}, heads=(NEW,), api_down=True)
        self.assertEqual(wait(fake)[0], 1)

    def test_duplicate_runs_of_one_name(self):
        both = GREEN_NEW + runs(NEW, "success", status="in_progress")
        self.assertEqual(cw.states(NEW, both), ["pending", "pass", "pass", "pass"])
        both = GREEN_NEW + runs(NEW, "cancelled")
        self.assertEqual(cw.states(NEW, both), ["cancel", "pass", "pass", "pass"])
        self.assertEqual(cw.states(NEW, runs(NEW, "skipped", "neutral", "timed_out", "success")),
                         ["skipping", "skipping", "fail", "pass"])


class Arguments(unittest.TestCase):
    def test_an_abbreviated_sha_is_refused(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(cw.main(["1206", NEW[:7]]), 1)
            self.assertEqual(cw.main(["x"]), 1)


class TheShellWrapper(unittest.TestCase):
    """ci-wait.sh end to end, with gh and git as scripts on PATH: what the
    loop actually runs passes its arguments through and keeps its exits."""

    def run_script(self, check_runs, head, *args, signed_in=True):
        with tempfile.TemporaryDirectory() as d:
            for name, body in (
                ("gh", f"""import json, sys
a = sys.argv[1:]
if a[:2] == ["auth", "status"]:
    sys.exit(0 if {signed_in!r} else 1)
if not {signed_in!r}:
    sys.stderr.write("gh: HTTP 401: Bad credentials\\n")
    sys.exit(1)
if a[:2] == ["pr", "view"]:
    print(json.dumps({{"headRefOid": {head!r}, "headRefName": "claude/x",
                      "isCrossRepository": False, "mergeable": "MERGEABLE"}}))
elif a[:1] == ["api"]:
    print(json.dumps({{"check_runs": {check_runs!r}}}))
else:
    sys.exit(1)
"""),
                ("git", f"print({NEW!r} + '\\trefs/heads/claude/x')\n"),
            ):
                path = os.path.join(d, name)
                with open(path, "w") as f:
                    f.write(f"#!{sys.executable}\n{body}")
                os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
            env = dict(os.environ, PATH=f"{d}{os.pathsep}{os.environ['PATH']}")
            return subprocess.run(["bash", os.path.join(LOOP, "ci-wait.sh"), "1206", *args],
                                  capture_output=True, text=True, env=env, timeout=60,
                                  check=False)

    def test_green_on_the_pushed_commit(self):
        r = self.run_script(GREEN_NEW, NEW)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("at 33fda09: pass,pass,pass,pass", r.stdout)

    def test_no_credential_is_4_with_the_preflight_note(self):
        r = self.run_script(GREEN_NEW, NEW, signed_in=False)
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("Bad credentials", r.stderr)
        self.assertIn("could not confirm a working credential", r.stderr)

    def test_failed_on_a_named_commit(self):
        r = self.run_script(runs(OLD, "success", "failure", "success", "success"), OLD, OLD)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("at 5a5b9cd: pass,fail,pass,pass", r.stdout)


if __name__ == "__main__":
    unittest.main()
