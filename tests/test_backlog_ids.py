"""One id names one issue, whoever files at the same moment (AF-87).

WHY THIS FILE EXISTS
    `file.py new` reads the next free id and then creates the issue, and
    nothing reserves the number in between. On 2026-10-06 two writers did both
    five seconds apart and #845 and #846 were each filed as CR-74. The check
    is after the creation, so what these tests hold is what it does with what
    it reads back: which of two issues moves, where to, and that a check
    which could not be made never reads as a filing that failed - a caller
    that believed that would file the item twice.
"""
import contextlib
import importlib.util
import io
import json
import os
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_script(name):
    spec = importlib.util.spec_from_file_location(
        f"backlog_{name}", os.path.join(ROOT, ".claude", "skills", "backlog-loop", f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


file_py = load_script("file")
next_py = load_script("next")


class GitHub:
    """The issues, and `gh` as file.py calls it. `lag` is how many listings
    answer as they stood before the newest issue; `refuse` the verb that is
    refused."""

    def __init__(self, titles, lag=0, refuse=None, meet=None):
        self.titles = dict(titles)
        self.lag, self.refuse, self.meet = lag, refuse, meet
        self.lock = threading.Lock()
        self.listed = 0

    def next_id(self, *_a, **_k):
        """`next.py --next-id CR`, which `new` runs as a process."""
        used = [int(t[3:].split(":")[0]) for t in self.titles.values() if t.startswith("CR-")]
        said = SimpleNamespace(stdout=f"CR-{max(used) + 1:02d}\n")
        if self.meet:
            self.meet.wait(10)      # both writers have read before either creates
        return said

    def gh(self, *args, as_json=False):
        assert args[:2] == ("issue", "create"), args
        with self.lock:
            number = max(self.titles) + 1
            self.titles[number] = args[args.index("--title") + 1]
        return f"https://github.com/Alex-Farley/formula-1-data/issues/{number}"

    def gh_try(self, *args, out=False):
        if args[1] == self.refuse:
            return (False, "gh: refused", "") if out else (False, "gh: refused")
        with self.lock:
            if args[:2] == ("issue", "edit"):
                self.titles[int(args[2])] = args[args.index("--title") + 1]
                return True, ""
            assert args[:2] == ("issue", "list"), args
            assert args[args.index("--state") + 1] == "all", args
            self.listed += 1
            newest = max(self.titles) if self.listed <= self.lag else None
            return True, "", json.dumps([{"number": n, "title": t} for n, t in self.titles.items()
                                         if n != newest])


class Quiet(unittest.TestCase):
    def patched(self, hub):
        self.out, self.err, self.statuses = io.StringIO(), io.StringIO(), []
        stack = contextlib.ExitStack()
        for p in (mock.patch.object(file_py, "gh", hub.gh),
                  mock.patch.object(file_py, "gh_try", hub.gh_try),
                  mock.patch.object(file_py.subprocess, "run", hub.next_id),
                  mock.patch.object(file_py, "set_status", lambda n, s: self.statuses.append((n, s))),
                  mock.patch.object(file_py.time, "sleep", lambda *_: None),
                  contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.err)):
            stack.enter_context(p)
        return stack


def item(title):
    return SimpleNamespace(prefix="CR", title=title, size="S", status=None, body="b",
                           body_file=None, where=None, decision=False)


class TwoWritersAtOnce(Quiet):
    def test_both_given_one_number_end_with_two(self):
        hub = GitHub({844: "CR-73: old"}, meet=threading.Barrier(2))
        with self.patched(hub):
            writers = [threading.Thread(target=file_py.new, args=(item(t),)) for t in ("a", "b")]
            for w in writers:
                w.start()
            for w in writers:
                w.join(20)
        self.assertEqual(sorted(hub.titles), [844, 845, 846])
        self.assertTrue(hub.titles[845].startswith("CR-74: "))      # the first keeps it
        self.assertTrue(hub.titles[846].startswith("CR-75: "))
        self.assertEqual({hub.titles[n][7:] for n in (845, 846)}, {"a", "b"})
        self.assertIn("#845 CR-74\n", self.out.getvalue())
        self.assertIn("#846 renamed CR-74 to CR-75: #845 already holds CR-74\n", self.out.getvalue())
        self.assertIn("#846 CR-75\n", self.out.getvalue())
        self.assertEqual(sorted(self.statuses), [(845, "Someday"), (846, "Someday")])


class SettlingAnId(Quiet):
    def settle(self, titles, number, **how):
        hub = GitHub(titles, **how)
        with self.patched(hub):
            ident = file_py.settle_id(number, "CR-74", "t")
        return ident, hub

    def test_an_id_nobody_else_holds_is_kept_and_nothing_is_written(self):
        # CR-740 and AF-74 are other ids, not this one.
        ident, hub = self.settle({1: "CR-740: x", 2: "AF-74: x", 3: "CR-74: t"}, 3, refuse="edit")
        self.assertEqual((ident, self.out.getvalue(), self.err.getvalue()), ("CR-74", "", ""))

    def test_the_lower_number_does_not_move(self):
        ident, hub = self.settle({845: "CR-74: t", 846: "CR-74: b"}, 845)
        self.assertEqual((ident, hub.titles[845]), ("CR-74", "CR-74: t"))

    def test_the_next_free_id_passes_over_one_filed_since(self):
        ident, hub = self.settle({845: "CR-74: a", 846: "CR-74: t", 847: "CR-75: c"}, 846)
        self.assertEqual((ident, hub.titles[846]), ("CR-76", "CR-76: t"))

    def test_the_id_a_rename_moved_to_is_checked_as_well(self):
        # Between this writer's read and its rename, #846 took CR-75 too.
        hub = GitHub({845: "CR-74: a", 846: "CR-74: b", 847: "CR-74: t"})
        plain = hub.gh_try

        def raced(*args, out=False):
            if args[:2] == ("issue", "edit"):
                hub.titles[846] = "CR-75: b"
            return plain(*args, out=out)

        hub.gh_try = raced
        with self.patched(hub):
            ident = file_py.settle_id(847, "CR-74", "t")
        self.assertEqual((ident, hub.titles[847]), ("CR-76", "CR-76: t"))

    def test_a_listing_from_before_the_issue_is_read_again_not_believed(self):
        ident, hub = self.settle({845: "CR-74: a", 846: "CR-74: t"}, 846, lag=file_py.ID_READS - 1)
        self.assertEqual((ident, hub.listed), ("CR-75", file_py.ID_READS + 1))

    def test_a_check_that_cannot_be_made_is_a_warning_and_the_filing_stands(self):
        both = {845: "CR-74: a", 846: "CR-74: t"}
        for how in ({"refuse": "list"}, {"lag": 99}):
            with self.subTest(how):
                ident, hub = self.settle(both, 846, **how)
                self.assertEqual((ident, hub.titles), ("CR-74", both))
                self.assertIn("is not established; do not file it again", self.err.getvalue())

    def test_a_refused_rename_names_the_holder_and_the_command_that_finishes_it(self):
        both = {845: "CR-74: a", 846: "CR-74: t"}
        ident, hub = self.settle(both, 846, refuse="edit")
        self.assertEqual((ident, hub.titles), ("CR-74", both))
        said = self.err.getvalue()
        self.assertIn("#845 already holds CR-74", said)
        self.assertIn("renaming #846 to CR-75 was not confirmed; do not file it again", said)
        self.assertIn("gh issue edit 846 --repo Alex-Farley/formula-1-data --title 'CR-75: t'", said)
        self.assertNotIn("not established", said)


class NumberingAndWarning(unittest.TestCase):
    def test_the_next_id_is_read_from_more_issues_than_there_are(self):
        # `gh issue list` is newest first, so a limit the count outgrew would
        # drop the oldest ids and hand them out again.
        asked = []
        with mock.patch.object(next_py, "gh", lambda *a: asked.append(a) or [{"title": "CR-9000: x"}]):
            self.assertEqual(next_py.next_id("CR"), "CR-9001")
        (call,) = asked
        self.assertGreaterEqual(int(call[call.index("--limit") + 1]), 100000)

    def run_main(self, rows):
        rows = [dict(status=s, number=n, ident=i, title=f"{i}: t", labels=["size: S"], body="b",
                     url="u", waits=0, design=False) for n, i, s in rows]
        out = io.StringIO()
        with mock.patch.object(next_py, "load", lambda **_k: (
                [r for r in rows if r["status"] in next_py.QUEUE],
                [r for r in rows if r["status"] == "In progress"], [])), \
                mock.patch.object(next_py, "one_body", lambda _n: "b"), \
                contextlib.redirect_stdout(out):
            next_py.main([])
        return out.getvalue()

    def test_an_id_on_two_open_issues_is_warned_of_whatever_their_status(self):
        said = self.run_main([(846, "CR-74", "Now"), (845, "CR-74", "In progress"), (9, "CR-75", "Now")])
        self.assertIn("  CR-74  #845, #846\n", said)
        self.assertNotIn("CR-75  #", said)

    def test_no_shared_id_is_no_warning(self):
        self.assertNotIn("One id on two", self.run_main([(845, "CR-74", "Now"), (846, "CR-75", "Now")]))


if __name__ == "__main__":
    unittest.main()
