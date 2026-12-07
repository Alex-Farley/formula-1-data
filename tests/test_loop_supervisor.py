"""What supervise.py decides from what an agent process returns.

WHY THIS FILE EXISTS
    The supervisor is the only part of the unattended loop that acts without
    a model reading anything: it chooses between starting the manager again,
    sleeping until a usage limit resets, and stopping. A misread there either
    restarts a run a person was meant to stop, or sits out a reset it could
    have used - and nobody is watching, which is the point of it (D-42).
"""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import re
import shlex
import sys
import tempfile
import tokenize
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, ".claude", "skills", "backlog-loop", "supervise.py")
spec = importlib.util.spec_from_file_location("backlog_supervise", PATH)
sup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sup)

UTC = dt.timezone.utc


def result(text, is_error=False):
    return json.dumps({"type": "result", "result": text, "is_error": is_error, "session_id": "s"})


class ReadsTheContractLine(unittest.TestCase):
    def test_each_contract_line(self):
        for line, kind in (("MERGED #664 DA-36", "MERGED"), ("MERGED #12 VD-33+AX-13", "MERGED"),
                           ("SKIPPED AF-9: gh unreachable", "SKIPPED"), ("STOP: two consecutive skips", "STOP"),
                           ("DECIDE PD-52: whether the licence record may say bare facts", "DECIDE"),
                           ("LIMIT: resets 1:30pm (Europe/London)", "LIMIT"),
                           ("PAUSE: until 2026-10-14T21:59+00:00 - session 95% used", "PAUSE")):
            self.assertEqual(sup.classify(result(line + "\nstock-take"), 0)[0], kind, line)

    def test_the_first_line_decides_not_a_later_one(self):
        # A stock-take that mentions a merge is not a merge.
        self.assertEqual(sup.classify(result("Waiting on CI.\nMERGED #1 AF-1 earlier"), 0)[0], "NONE")

    def test_a_limit_error_with_no_contract_line_is_a_limit(self):
        text = "You've hit your session limit · resets 1:30pm (Europe/London)"
        self.assertEqual(sup.classify(result(text, is_error=True), 1)[0], "LIMIT")

    def test_an_error_naming_no_limit_is_not_a_limit(self):
        self.assertEqual(sup.classify(result("Not logged in · Please run /login", is_error=True), 1)[0], "NONE")

    def test_output_that_is_not_json(self):
        self.assertEqual(sup.classify("", 1)[0], "NONE")

    def test_the_skip_list_comes_back(self):
        kind, _, skips = sup.classify(result("LIMIT: resets 3am\nSkipped: AF-9, PD-2\nmore"), 0)
        self.assertEqual((kind, skips), ("LIMIT", ["AF-9", "PD-2"]))

    def test_only_item_ids_are_skipped(self):
        _, _, skips = sup.classify(result("STOP: x\nSkipped: AF-9 (gh down), none"), 0)
        self.assertEqual(skips, ["AF-9"])

    def test_a_manager_that_repeats_the_error_is_still_a_limit(self):
        # Found in review: the manager's final message, not a CLI error, so
        # is_error is false - and it must still resume, not end the run.
        text = "You've hit your session limit · resets 1:30pm (Europe/London)\nstock-take"
        self.assertEqual(sup.classify(result(text), 0)[0], "LIMIT")

    def test_an_error_naming_a_limit_with_no_time_is_a_limit(self):
        self.assertEqual(sup.classify(result("Claude AI usage limit reached", is_error=True), 1)[0], "LIMIT")

    def test_a_github_rate_limit_in_a_stock_take_is_not_a_usage_limit(self):
        self.assertEqual(sup.classify(result("Waiting.\nGitHub rate limit resets 3pm"), 0)[0], "NONE")


class ReadsTheResetTime(unittest.TestCase):
    NOW = dt.datetime(2026, 9, 25, 12, 0, tzinfo=UTC)  # 13:00 in London

    def test_later_today_in_the_named_zone(self):
        when = sup.reset_at("resets 1:30pm (Europe/London)", self.NOW)
        self.assertEqual(when.astimezone(UTC), dt.datetime(2026, 9, 25, 12, 30, tzinfo=UTC))

    def test_a_time_already_past_is_tomorrow(self):
        when = sup.reset_at("resets 10am (Europe/London)", self.NOW)
        self.assertEqual(when.astimezone(UTC), dt.datetime(2026, 9, 26, 9, 0, tzinfo=UTC))

    def test_a_time_just_past_is_now_not_tomorrow(self):
        when = sup.reset_at("resets 12:50pm (Europe/London)", self.NOW)
        self.assertEqual(when, self.NOW)

    def test_just_past_across_midnight(self):
        # Found in review: 11:50pm read at 00:02 slept 23h 48m.
        now = dt.datetime(2026, 9, 25, 23, 2, tzinfo=UTC)  # 00:02 on the 26th in London
        self.assertEqual(sup.reset_at("resets 11:50pm (Europe/London)", now), now)

    def test_an_epoch_reset(self):
        when = sup.reset_at("Claude AI usage limit reached|1790344800", self.NOW)
        self.assertEqual(when, dt.datetime.fromtimestamp(1790344800, UTC))

    def test_midnight_and_noon(self):
        self.assertEqual(sup.reset_at("resets 12am (UTC)", self.NOW).hour, 0)
        self.assertEqual(sup.reset_at("resets 12pm (UTC)", self.NOW).hour, 12)
        self.assertEqual(sup.reset_at("resets 11am (UTC)", self.NOW).day, 26)

    def test_a_dated_reset(self):
        when = sup.reset_at("resets Sep 27, 3am (Europe/London)", self.NOW)
        self.assertEqual(when.astimezone(UTC), dt.datetime(2026, 9, 27, 2, 0, tzinfo=UTC))

    def test_unreadable_or_implausible_is_none(self):
        self.assertIsNone(sup.reset_at("resets soon", self.NOW))
        self.assertIsNone(sup.reset_at("no time here", self.NOW))
        self.assertIsNone(sup.reset_at("resets Dec 25, 3am (UTC)", self.NOW))  # three months out


class ReadsThePauseTime(unittest.TestCase):
    NOW = dt.datetime(2026, 10, 14, 12, 0, tzinfo=UTC)

    def test_the_time_the_usage_check_printed(self):
        when = sup.until_at("PAUSE: until 2026-10-14T21:59+00:00 - session 95% used", self.NOW)
        self.assertEqual(when, dt.datetime(2026, 10, 14, 21, 59, tzinfo=UTC))

    def test_a_time_with_no_zone_is_utc_and_one_past_is_now(self):
        self.assertEqual(sup.until_at("WAIT until 2026-10-14T13:00 - x", self.NOW).hour, 13)
        self.assertEqual(sup.until_at("PAUSE: until 2026-10-14T11:00+00:00", self.NOW), self.NOW)

    def test_unreadable_or_implausible_is_none(self):
        self.assertIsNone(sup.until_at("PAUSE: until the reset", self.NOW))
        self.assertIsNone(sup.until_at("PAUSE: until 2026-12-25T00:00+00:00", self.NOW))
        self.assertIsNone(sup.until_at("PAUSE: until 2026-13-45T00:00+00:00", self.NOW))


class TheCommandItRuns(unittest.TestCase):
    DEFAULT = sup.agent_command({})[0]

    def test_the_default_is_the_manager_headless_without_mcp(self):
        self.assertEqual(sup.agent_command({}), (shlex.split(sup.DEFAULT_AGENT_CMD), None))
        cmd = sup.command(self.DEFAULT, "AF-9", "fast", ["AF-1"])
        self.assertEqual(cmd[:3], ["claude", "--agent", "backlog-manager"])
        self.assertIn("--strict-mcp-config", cmd)
        # The item's arguments are one last argument, after -p.
        self.assertEqual(cmd[-2:], ["-p", "AF-9 fast --skip AF-1"])

    def test_the_default_is_auto_mode(self):
        # Auto mode's refusal to merge an unreviewed PR is a control (D-42);
        # any other command is a run a person merges (D-70, test_merge_step).
        cmd = self.DEFAULT
        self.assertEqual(cmd[cmd.index("--permission-mode") + 1], "auto")
        with open(PATH) as f:
            self.assertNotIn("LOOP_PERMISSION_MODE", f.read())

    def test_a_process_is_given_one_item_never_until_paused(self):
        self.assertEqual(sup.command(["a"], "until-paused", "balanced", []), ["a", "next balanced"])
        self.assertEqual(sup.command(["a"], "next", "thorough", ["AF-2", "AF-9"]),
                         ["a", "next thorough --skip AF-2,AF-9"])

    def test_loop_agent_cmd_is_taken_whole_and_never_quietly_defaulted(self):
        self.assertEqual(sup.agent_command({"LOOP_AGENT_CMD": "my-agent --rules 'AGENTS.md here'"}),
                         (["my-agent", "--rules", "AGENTS.md here"], None))
        for bad in ("", "   ", "my-agent 'unclosed"):
            argv, why = sup.agent_command({"LOOP_AGENT_CMD": bad})
            self.assertIsNone(argv, bad)
            self.assertIn("LOOP_AGENT_CMD", why)

    def test_the_agent_the_default_names_exists(self):
        name = self.DEFAULT[self.DEFAULT.index("--agent") + 1]
        self.assertTrue(os.path.exists(os.path.join(ROOT, ".claude", "agents", f"{name}.md")))

    def test_no_vendor_is_named_in_the_driver_outside_the_documented_default(self):
        # AF-116's "done when": an agent is a value, never a branch. The
        # docstring and comments document; the code may name one only in
        # DEFAULT_AGENT_CMD. `.claude/` is this repository's folder, not a vendor.
        vendor = re.compile(r"(?i)(?<![.\w])(claude|anthropic|openai|codex|gemini)\b")
        with open(PATH, "rb") as f:
            tokens = list(tokenize.tokenize(f.readline))
        strings = [t for t in tokens if t.type == tokenize.STRING]
        docstring = strings[0]
        default = [i for i, t in enumerate(tokens) if t.string == "DEFAULT_AGENT_CMD"][0]
        default_lines = set()
        for t in tokens[default:]:
            default_lines.add(t.start[0])
            if t.type == tokenize.NEWLINE:
                break
        # From 3.12 an f-string's text is FSTRING_MIDDLE, not one STRING.
        kinds = {tokenize.NAME, tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", tokenize.STRING)}
        named = [(t.start[0], t.string) for t in tokens
                 if t.type in kinds and t is not docstring
                 and t.start[0] not in default_lines and vendor.search(t.string)]
        self.assertEqual(named, [])
        # Not vacuous: the scan does see the default, and the docstring.
        self.assertTrue(any(vendor.search(t.string) for t in tokens if t.start[0] in default_lines))
        self.assertTrue(vendor.search(docstring.string))

    def test_arguments_either_order(self):
        self.assertEqual(sup.parse_args(["fast", "AF-12"]), ("AF-12", "fast"))
        self.assertEqual(sup.parse_args([]), ("next", "balanced"))
        with self.assertRaises(SystemExit):
            sup.parse_args(["quickly"])



class AnAlarmLine(unittest.TestCase):
    """AF-130: the usage check's ALARM starts a session only for a run that
    would take that alarm; any other sleeps through it as through a WAIT."""
    LINE = "ALARM AF-150 until 2026-10-27T09:00+00:00 - week 95% used; the reserve goes on AF-150 alone"

    def test_a_run_that_chooses_its_items_starts(self):
        self.assertTrue(sup.alarm_is_for("next", self.LINE))
        self.assertTrue(sup.alarm_is_for("until-paused", self.LINE))

    def test_a_run_given_that_alarm_starts_and_one_given_another_item_does_not(self):
        self.assertTrue(sup.alarm_is_for("AF-150", self.LINE))
        self.assertTrue(sup.alarm_is_for("AF-150", self.LINE.replace("AF-150 until", "AF-150 #1160 until")))
        self.assertFalse(sup.alarm_is_for("AF-15", self.LINE))
        self.assertFalse(sup.alarm_is_for("VD-33", self.LINE))

    def test_the_time_it_sleeps_to_is_the_line_s(self):
        now = dt.datetime(2026, 10, 26, 12, 0, tzinfo=UTC)
        self.assertEqual(sup.until_at(self.LINE, now), dt.datetime(2026, 10, 27, 9, 0, tzinfo=UTC))


# A stand-in agent: each run prints the next of the outputs it was given and
# writes down the argument it was handed.
STUB = """
import json, os, sys
queue, calls = sys.argv[1], sys.argv[2]
with open(queue) as f:
    outputs = json.load(f)
with open(queue, "w") as f:
    json.dump(outputs[1:], f)
with open(calls, "a") as f:
    f.write(json.dumps(sys.argv[3:] + [os.path.exists(os.environ["STUB_MARKER"])]) + "\\n")
out = outputs[0] if outputs else ""
print(json.dumps(out) if isinstance(out, dict) else out)
"""


class DrivesAStubAgent(unittest.TestCase):
    """AF-116: the driver run end to end against an agent command that is
    not any vendor's - a script printing each contract line in turn."""

    def drive(self, target, outputs, cmd=None):
        with tempfile.TemporaryDirectory() as tmp:
            stub, queue, calls = (os.path.join(tmp, n) for n in ("stub.py", "queue.json", "calls"))
            with open(stub, "w") as f:
                f.write(STUB)
            with open(queue, "w") as f:
                json.dump(outputs, f)
            if cmd is None:
                cmd = " ".join(shlex.quote(x) for x in (sys.executable, stub, queue, calls, "--as-an-adapter"))
            slept, out, marker = [], io.StringIO(), os.path.join(tmp, "loop", "agent-cmd")
            with mock.patch.dict(os.environ, {"LOOP_AGENT_CMD": cmd, "STUB_MARKER": marker}), \
                    mock.patch.object(sup, "marker_path", lambda: marker), \
                    mock.patch.object(sup, "start_check", lambda: True), \
                    mock.patch.object(sup, "progress", lambda stage: None), \
                    mock.patch.object(sup, "sleep_until", slept.append), \
                    mock.patch.object(sup.loop_usage, "check", lambda now: ("GO - a stub's window", 0)), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = sup.main([target, "balanced"])
            given = []
            if os.path.exists(calls):
                with open(calls) as f:
                    given = [json.loads(ln) for ln in f]
            with open(queue) as f:
                left = json.load(f)
            # The marker merge-step.py refuses on is there while each process
            # runs, and gone when the run ends (D-70).
            self.assertFalse(os.path.exists(marker))
        self.assertTrue(all(g[0] == "--as-an-adapter" and len(g) == 3 and g[2] for g in given), given)
        return code, [g[1] for g in given], slept, left, out.getvalue()

    def test_each_contract_line_ends_a_one_item_run_with_its_own_exit(self):
        for line, code in (("MERGED #1 AF-1", 0), ("SKIPPED AF-1: gh down", 3), ("DECIDE AF-1: which", 5),
                           ("STOP: a person's", 2), ("Waiting on CI.", 1)):
            got, given, _, left, _ = self.drive("next", [line + "\nstock-take", "MERGED #9 AF-9"])
            self.assertEqual((got, given, len(left)), (code, ["next balanced"], 1), line)

    def test_json_and_plain_text_both_read(self):
        got, _, _, _, out = self.drive("AF-4", [{"result": "MERGED #2 AF-4", "session_id": "s-1"}])
        self.assertEqual(got, 0)
        self.assertIn("session s-1", out)

    def test_a_limit_and_a_pause_start_a_fresh_process_after_the_wait(self):
        got, given, slept, left, _ = self.drive("AF-4", [
            "LIMIT: resets 1:30pm (Europe/London)", "PAUSE: until 2026-10-14T21:59+00:00 - session 95% used",
            "MERGED #3 AF-4"])
        self.assertEqual((got, given, len(slept), left), (0, ["AF-4 balanced"] * 3, 2, []))

    def test_until_paused_repeats_with_the_skip_list_and_stops_on_two_skips(self):
        # A hold between two skips neither counts as one nor resets the count.
        got, given, _, left, out = self.drive("until-paused", [
            "MERGED #1 AF-1", "SKIPPED AF-2: gh down", "DECIDE AF-3: which", "SKIPPED AF-4: gh down",
            "MERGED #5 AF-5"])
        self.assertEqual(got, 2)
        self.assertEqual(given, ["next balanced", "next balanced", "next balanced --skip AF-2",
                                 "next balanced --skip AF-2"])
        self.assertEqual(len(left), 1)
        self.assertIn("STOP: two consecutive skips (AF-2, AF-4)", out)
        self.assertIn("Skipped: AF-2, AF-4", out)

    def test_until_paused_stops_on_one_item_skipped_twice(self):
        # An agent that did not pass over its --skip is not restarted on it forever.
        got, given, _, left, out = self.drive("until-paused", [
            "SKIPPED AF-2: gh down", "SKIPPED AF-2: gh down", "MERGED #5 AF-5"])
        self.assertEqual((got, given, len(left)), (2, ["next balanced", "next balanced --skip AF-2"], 1))
        self.assertIn("STOP: two consecutive skips (AF-2, AF-2)", out)

    def test_until_paused_stops_on_three_holds_with_no_merge_between(self):
        got, given, _, left, out = self.drive("until-paused", [
            "DECIDE AF-1: a", "DECIDE AF-2: b", "MERGED #3 AF-3", "DECIDE AF-4: c", "DECIDE AF-5: d",
            "DECIDE AF-6: e", "MERGED #7 AF-7"])
        self.assertEqual((got, len(given), len(left)), (2, 6, 1))
        self.assertIn("STOP: 3 holds with no merge between them", out)

    def test_until_paused_ends_on_a_stop_or_no_contract_line(self):
        for line, code in (("STOP: start-check refused", 2), ("", 1)):
            got, given, _, left, _ = self.drive("until-paused", ["MERGED #1 AF-1", line, "MERGED #2 AF-2"])
            self.assertEqual((got, len(given), len(left)), (code, 2, 1), line)

    def test_a_command_that_is_not_there_is_the_environment(self):
        for cmd in ("", "no-such-agent-af116 --flag"):
            got, given, _, left, _ = self.drive("next", ["MERGED #1 AF-1"], cmd=cmd)
            self.assertEqual((got, given, len(left)), (4, [], 1), cmd)


if __name__ == "__main__":
    unittest.main()
