"""What loop_tokens.py counts out of a transcript, and which context it puts it under.

WHY THIS FILE EXISTS
    The loop's shape is argued from which context spends the tokens
    (docs/DECISIONS.md D-16), and nothing downstream would notice a miscount.
    A transcript repeats a response's usage on every content block, so the
    easy mistake inflates whichever context makes the most tool calls. The
    transcripts here are made up, never this machine's own.
"""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, ".claude", "skills", "backlog-loop", "loop_tokens.py")
spec = importlib.util.spec_from_file_location("backlog_loop_tokens", PATH)
lt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lt)

SKILL = "Base directory for this skill: /home/x/repo/.claude/skills/%s\n\n# One backlog item"


def said(ident, fresh=0, writes=0, reads=0, output=0, hour=0, model="claude-opus-5-6"):
    return {"type": "assistant",
            "message": {"id": ident, "model": model, "usage": {
                "input_tokens": fresh, "cache_creation_input_tokens": writes,
                "cache_read_input_tokens": reads, "output_tokens": output,
                "cache_creation": {"ephemeral_1h_input_tokens": hour,
                                   "ephemeral_5m_input_tokens": writes - hour}}}}


def asked(text, day="2026-12-01"):
    return {"type": "user", "timestamp": f"{day}T09:00:00Z", "message": {"role": "user", "content": text}}


class Turns(unittest.TestCase):
    def test_a_response_written_as_several_lines_is_counted_once(self):
        line = said("a", fresh=10, reads=100, output=5)
        self.assertEqual(len(lt.turns([line, line, line, said("b", fresh=1)])), 2)

    def test_the_weights(self):
        (context, raw, weighted), = lt.turns([said("a", fresh=100, writes=300, hour=200, reads=1000, output=10)])
        self.assertEqual((context, raw), (1400, 1410))
        self.assertAlmostEqual(weighted, 100 + 1.25 * 100 + 2 * 200 + 0.1 * 1000 + 5 * 10)

    def test_a_message_no_model_wrote_is_not_a_turn(self):
        self.assertEqual(lt.turns([said("a", model="<synthetic>"), asked("hello")]), [])


class Sessions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def write(self, name, records, agent=None, tail=""):
        path = os.path.join(self.dir, name + ".jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in records) + tail)
        if agent:
            with open(path[:-len(".jsonl")] + ".meta.json", "w", encoding="utf-8") as f:
                json.dump({"agentType": agent}, f)

    def loop_session(self, name, day, skill="backlog-item"):
        self.write(name, [asked("/backlog-loop next", day), said(name + "d", reads=1000)])
        self.write(f"{name}/subagents/agent-1",
                   [{"type": "attachment"}, asked(SKILL % skill, day), said(name + "f", reads=8000)],
                   "general-purpose")
        self.write(f"{name}/subagents/agent-2", [asked("Review", day), said(name + "r", reads=1000)],
                   "data-integrity-reviewer")

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lt.main(["--dir", self.dir, *args])
        return code, out.getvalue(), err.getvalue()

    def row(self, out, kind):
        return next(line.split() for line in out.splitlines() if line.startswith(kind + " "))

    def test_each_context_is_counted_under_what_it_is(self):
        self.loop_session("one", "2026-12-01")
        self.loop_session("two", "2026-12-02", "backlog-item-sonnet")
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("2 sessions, begun 2026-12-01 to 2026-12-02; 2 backlog-item forks", out)
        self.assertEqual(self.row(out, "driver")[1:6], ["2", "2", "1,000", "0.00M", "10%"])
        self.assertEqual(self.row(out, "fork")[1:6], ["2", "2", "8,000", "0.02M", "80%"])
        self.assertEqual(self.row(out, "data-integrity-reviewer")[5], "10%")

    def test_a_session_that_ran_no_item_is_left_out(self):
        self.loop_session("one", "2026-12-01")
        self.write("chat", [asked("hello"), said("c", reads=5000)])
        self.write("chat/subagents/agent-1", [asked(SKILL % "backlog-loop"), said("s", reads=5000)],
                   "general-purpose")
        self.assertIn("1 sessions,", self.run_main()[1])

    def test_since_and_until_include_their_own_day(self):
        for name, day in (("a", "2026-12-01"), ("b", "2026-12-02"), ("c", "2026-12-03")):
            self.loop_session(name, day)
        self.assertIn("1 sessions, begun 2026-12-02 to 2026-12-02",
                      self.run_main("--since", "2026-12-02", "--until", "2026-12-02")[1])
        self.assertIn("1 sessions, begun 2026-12-03", self.run_main("--session", "c")[1])

    def test_nothing_to_count_is_an_error_and_prints_no_figure(self):
        code, out, err = self.run_main()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no session with a backlog-item fork", err)

    def test_a_line_cut_short_is_passed_over(self):
        self.loop_session("one", "2026-12-01")
        self.write("one", [asked("/backlog-loop next"), said("d", reads=1000)], tail='{"type": "assis')
        self.assertEqual(self.row(self.run_main()[1], "driver")[2], "1")


class Where(unittest.TestCase):
    def test_a_worktree_answers_with_the_primary_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            main, tree = os.path.join(os.path.realpath(tmp), "main"), os.path.join(tmp, "tree")
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            for args in (["init", "-q", main],
                         ["-C", main, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                          "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "one"],
                         ["-C", main, "worktree", "add", "-q", "-b", "side", tree]):
                subprocess.run(["git", *args], check=True, capture_output=True, env=env)
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(lt.primary_checkout(tree), main)
                self.assertEqual(lt.primary_checkout(main), main)

    def test_the_folder_is_named_for_the_checkout(self):
        self.assertEqual(lt.folder("/srv/some_one/formula-1.data"), "-srv-some-one-formula-1-data")

    def test_the_configuration_directory_can_be_moved(self):
        self.assertEqual(lt.config_dir({"CLAUDE_CONFIG_DIR": "/elsewhere"}), "/elsewhere")
        self.assertTrue(lt.config_dir({}).endswith(".claude"))


if __name__ == "__main__":
    unittest.main()
