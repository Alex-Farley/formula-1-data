"""What `next.py --group` may and may not propose, on a fixed queue.

WHY THIS FILE EXISTS
    Grouping decides what rides into one pull request, and a wrong proposal
    is not a crash: it is two unrelated items in one diff, which is the cost
    grouping exists to avoid, discovered by a reviewer at 40,000 tokens. The
    scorer reads titles and bodies, so its mistakes are the kind that only
    show against a queue whose right answer is known — and the live queue
    cannot be that, because it changes under the test and its API rate-limits.

    Every case here is a rule the loop's skills state in prose: the head is
    the queue's next item, a companion is any open item in the head's status
    band or the one below - size is a cost the fork weighs and not a gate at
    either end, since 2026-09-14 - `blocked` and `decision` are never swept
    in, a shared prose file or a shared `source:` label is not a theme, and a
    signal says less about any two items the more of the queue names it.

    Two review rounds found the same defect in two places: a signal that
    was never scored, and a test that read as if it covered one. The route
    regex excluded a preceding backtick while the fixture backticked its
    routes, so routes matched nothing anywhere and these tests passed on the
    path signal alone; then the replacement route test reached its threshold
    on the adjacency bonus rather than on the route. So: write the fixture
    the way the queue writes, and make every signal carry an item over the
    threshold *on its own* somewhere in here, or it is not tested.
"""
import contextlib
import importlib.util
import io
import os
import re
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = importlib.util.spec_from_file_location(
    "backlog_next", os.path.join(ROOT, ".claude", "skills", "backlog-loop", "next.py"))
next_py = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(next_py)

CARS = "web/src/pages/cars.jsx"
PHOTO = "web/src/lib/photo.js"
# One row per item: (number, status, title, size, extra labels, body). The
# board order within a status is this order, which is what a person drags.
#
#   signal              named by                            df   verdict
#   `cars.jsx`          VD-33 AX-13 VD-40 VD-42              4   a signal
#   `/constructors`     VD-33 IX-71 VD-42                    3   a signal
#   `/records`          VD-33 IX-71                          2   a signal
#   `photo.js`          VD-33 AX-14 (AX-14's in its title)   2   a signal
#   `web/README.md`     VD-33 PM-24 PM-25                    3   a signal, prose
#   `docs/METHOD.md`    VD-33 PM-25                          2   a signal, prose
#   `docs/SOURCES.md`   VD-33 PM-25                          2   a signal, prose
#   `build.py`          CR-07 CR-08                          2   a signal
#   `f1.db`             VD-33 CR-07 PM-24 CD-50 CD-51 +40    45  hot
#   `/drivers`          VD-33 AX-13 PM-24 CD-50 CD-51 +40    45  hot
#
# The forty are CROWD, below: a hot signal is one a great part of the queue
# names, as build.py is on the live one, and it scores about a quarter of a
# point or less rather than nothing `[D-71]`. Each companion below still crosses the
# threshold on one signal alone, so no test here can pass on a different
# signal than the one it names.
QUEUE = [
    (1, "Now", "VD-33: 602 photographs are advertised and shown on two.", "S", [],
     f"`{CARS}` renders them and `{PHOTO}` picks them. `/constructors` and\n"
     "`/records` advertise them; `/drivers` shows none. `AX-13` is the same\n"
     "page. The count comes from `f1.db`; `web/README.md`, `docs/METHOD.md`\n"
     "and `docs/SOURCES.md` all describe the build that makes it."),
    (2, "Next", "AX-13: Photograph `alt` is the file name.", "S", [],
     f"`{CARS}` writes the file name into `alt`, and `/drivers` does the same."),
    (3, "Next", "PM-24: Two Cloudflare build settings are unconfirmed.", "S", [],
     "`web/README.md` states one of them. `f1.db` is what the deploy serves to\n"
     "`/drivers` and every other page."),
    (4, "Next", "IX-71: Two registers open on their emptiest rows.", "S", [],
     "`/constructors` and `/records` sort by a column empty for most of them."),
    (5, "Next", "VD-40: A photograph item nobody can start.", "S", ["blocked"],
     f"`{CARS}`, and the service it needs is down."),
    (6, "Next", "VD-41: A photograph question for a person.", "S", ["decision"],
     "`VD-33` asked it, and it is not an agent's to answer."),
    (7, "Next", "VD-42: Thumbnails are three redirects.", "S", [],
     f"`{CARS}` serves them, on `/constructors`."),
    (8, "Next", "CD-50: Prose about the database.", "S", [],
     "`f1.db` on `/drivers`, and nothing else shared."),
    (9, "Next", "CD-51: More prose about the database.", "S", [],
     "`f1.db` on `/drivers` once more."),
    (10, "Next", "CD-52: The caption under the photograph says nothing.", "S", [],
     "`VD-33` is the same page; this is the line beneath it."),
    (11, "Next", "VD-43: An unrelated colour decision.", "S", [],
     "The same critique raised it and it touches nothing this one touches."),
    (12, "Next", f"AX-14: `{PHOTO}` returns no dimensions, so the page reflows.", "S", [],
     "Nothing in this body names anything the head names."),
    (16, "Next", "PM-25: Three documents describe the build differently.", "S", [],
     "`web/README.md`, `docs/METHOD.md` and `docs/SOURCES.md` disagree, and\n"
     "nothing else here is shared."),
    (13, "Next", "IX-70: The photograph strip needs a plan.", "M", [],
     "`VD-33` names the page; this one is a few sittings."),
    (14, "Now", "CR-07: The season is a magic number in nine files.", "M", [],
     "`build.py` and eight others hardcode it, and `f1.db` carries it."),
    (15, "Someday", "IA-99: A photograph caption has no source.", "S", [],
     "`VD-33` again, one status too far down to ride with it."),
    # Last, and one band below CR-07: an item inserted into Now would shift
    # every Next item's rank by one and cost PM-24 the adjacency bonus its
    # own case is measured with.
    (17, "Next", "CR-08: The season constant is spelt three ways.", "S", [],
     "`build.py` holds it, and `CR-07` is moving it."),
]
# At the foot of Someday, so no rank above it moves.
CROWD = [(n, "Someday", f"IA-{n}: A page reads the database.", "S", [],
          "`f1.db` on `/drivers`.") for n in range(101, 141)]
QUEUE += CROWD


def fake_board_rows():
    """The board read: (number, status) in the board's own order."""
    return [(n, s) for n, s, _, _, _, _ in QUEUE]


def fake_gh(*args):
    """`gh` as next.py calls it for the issues. The board is its own read.

    The `--json` field list is honoured rather than ignored, so a body is
    returned only where `load()` asked for one. Without that the fixture
    hands back bodies whatever is requested, `bodies=True` is decoration,
    and the tests below would score the same if the scorer were reading a
    field the real call no longer fetches (found in review).
    """
    wanted = args[args.index("--json") + 1].split(",")
    rows = []
    for n, _, t, size, extra, b in QUEUE:
        row = {"number": n, "title": t,
               "labels": [{"name": f"size: {size}"}] + [{"name": x} for x in extra],
               "url": f"https://example.invalid/{n}"}
        if "body" in wanted:
            row["body"] = b
        rows.append(row)
    return rows


class GroupingProposals(unittest.TestCase):
    def setUp(self):
        self.real_gh, next_py.gh = next_py.gh, fake_gh
        self.addCleanup(setattr, next_py, "gh", self.real_gh)
        self.real_board, next_py.board_rows = next_py.board_rows, fake_board_rows
        self.addCleanup(setattr, next_py, "board_rows", self.real_board)
        # load() writes the queue cache. Without this the fixture's
        # invented items land in the checkout's own .claude/loop, where the
        # next real `next.py VD-33` would read them back as the queue.
        cache = next_py.loop_cache
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, cache, "DIR", cache.DIR)
        cache.DIR = self.tmp.name
        # `bodies=True` is what `--group` passes: the scorer reads bodies, so
        # a grouping fixture that did not ask for them would score nothing.
        self.ranked, _, _ = next_py.load(bodies=True)

    def item(self, ident):
        return next(r for r in self.ranked if r["ident"] == ident)

    def propose(self, ident, skip=frozenset()):
        head = self.item(ident)
        rows = next_py.companions(head, self.ranked, set(skip), {head["number"]})
        return [r["ident"] for _, r, _ in rows], {r["ident"]: why for _, r, why in rows}

    def test_the_head_is_the_queues_next_item_not_the_best_scoring_one(self):
        self.assertEqual(next_py.first_eligible(self.ranked, set())["ident"], "VD-33")

    def test_an_item_waiting_on_an_open_issue_is_neither_next_nor_a_companion(self):
        # A dependant of an item held for a person's decision: GitHub says it
        # is blocked by an open issue, so the next fork does not meet the
        # same question through it `AF-85`. Lifted, it is next again.
        vd33 = self.item("VD-33")
        vd33["waits"] = 1
        self.assertNotEqual(next_py.first_eligible(self.ranked, set())["ident"], "VD-33")
        self.assertNotIn("VD-33", self.propose("AX-13")[0])
        vd33["waits"] = 0
        self.assertEqual(next_py.first_eligible(self.ranked, set())["ident"], "VD-33")

    def test_a_queue_cached_before_the_count_existed_reads_as_nothing_waiting(self):
        row = dict(self.item("VD-33"))
        row.pop("waits")
        self.assertTrue(next_py.eligible(row, set()))

    def test_a_shared_file_and_a_cross_reference_are_what_propose_a_companion(self):
        idents, why = self.propose("VD-33")
        # Seven, which is also the cap test: candidates used to be cut at six,
        # and the cut is gone because the group is what is linked to the head
        # - a cap would hide exactly the item it exists to take.
        self.assertEqual(idents,
                         ["AX-13", "VD-42", "IX-71", "CD-52", "IX-70", "AX-14", "PM-25"])
        self.assertEqual(why["AX-13"],
                         ["named by VD-33", f"shares {CARS}",
                          "both on /drivers (45 items name it)", "ranked beside it"])

    def test_a_route_alone_carries_a_companion_over_the_threshold(self):
        # IX-71 shares two routes with the head and nothing else - no file, no
        # cross-reference, no source, and far enough down to earn no adjacency.
        # The regex must see a route written the way the queue writes it.
        idents, why = self.propose("VD-33")
        self.assertIn("IX-71", idents)
        self.assertEqual(why["IX-71"], ["both on /records, /constructors"])

    def test_an_item_that_names_the_head_is_proposed_on_that_alone(self):
        # The other direction: AX-13 is named *by* the head, CD-52 names it.
        idents, why = self.propose("VD-33")
        self.assertIn("CD-52", idents)
        self.assertEqual(why["CD-52"], ["names VD-33"])

    def test_a_signal_in_a_title_counts(self):
        # AX-14 names the shared file in its title and nothing in its body.
        # Nine open items on the live queue carry their only signal there.
        idents, why = self.propose("VD-33")
        self.assertIn("AX-14", idents)
        self.assertEqual(why["AX-14"], [f"shares {PHOTO}"])

    def test_a_shared_source_label_alone_is_not_a_theme(self):
        # VD-43 is the head's own source and shares nothing else. This is the
        # one rule `next.py`'s docstring and the skill both state outright.
        self.assertEqual(next_py.size_of(self.item("VD-43")), "S")
        self.assertNotIn("VD-43", self.propose("VD-33")[0])

    def test_three_shared_prose_files_are_a_theme_and_one_is_not(self):
        # The weighting's own claim: a prose file is worth a third of a source
        # file, so one cannot reach the threshold and three exactly can. PM-25
        # shares the head's three documents and nothing else.
        idents, why = self.propose("VD-33")
        self.assertIn("PM-25", idents)
        self.assertEqual(why["PM-25"],
                         ["shares docs/method.md, docs/sources.md, web/readme.md"])

    def test_the_ids_a_caller_already_named_are_never_proposed_back(self):
        # `next.py --group VD-33 AX-13` reads a group already chosen; AX-13 is
        # a head, not a candidate to ride with itself.
        head = self.item("VD-33")
        taken = {head["number"], self.item("AX-13")["number"]}
        rows = next_py.companions(head, self.ranked, set(), taken)
        self.assertNotIn("AX-13", [r["ident"] for _, r, _ in rows])

    def test_a_shared_prose_file_alone_is_not_a_theme(self):
        # PM-24 shares only web/README.md with the head - where each would add
        # a paragraph, not where either one's work lands. It also shares the
        # hot file and the hot route and is ranked beside the head, so this
        # fails too if either stops losing its score to the crowd.
        self.assertNotIn("PM-24", self.propose("VD-33")[0])

    def test_a_signal_the_whole_queue_carries_proposes_nothing(self):
        # Forty-five items name f1.db and /drivers. CD-50 and CD-51 share
        # both with the head and with each other, and are grouped on neither -
        # nor, though each pair of neighbours has both one-point hints as
        # well, are the forty that name nothing else.
        for ident in ("VD-33", "CD-50"):
            idents = self.propose(ident)[0]
            self.assertNotIn("CD-51" if ident == "CD-50" else "CD-50", idents)
        self.assertEqual(self.propose(f"IA-{CROWD[0][0]}")[0], [])

    def test_a_file_name_is_not_a_route(self):
        # `f1.db`, `/f1.db` and `./f1 gaps` all offered the pseudo-route /f1,
        # which would walk the queue's noisiest token past a noise counter
        # that cannot see it under that spelling. A route at the end of a
        # sentence is still a route.
        def routes(text):
            return next_py.signals({"title": "ZZ-01: t", "body": text, "ident": "ZZ-01"})[1]
        self.assertEqual(routes("`f1.db` and `/f1.db` and `./f1 gaps`"), set())
        # A served path is decided by what its extension is, not by having
        # one: AGENTS.md gives /build-status.txt as an address to open.
        self.assertEqual(routes("served at `/build-status.txt`"), {"/build-status.txt"})
        # Whatever else happens, the pseudo-route /f1 must not come back -
        # not through case, and not through an extension too long to match.
        self.assertEqual(routes("`/f1.DB`"), set())
        self.assertEqual(routes("`/f1.database`"), {"/f1.database"})
        # IS_FILE anchors at the end, so .dbx is not .db.
        self.assertEqual(routes("`/f1.dbx`"), {"/f1.dbx"})
        self.assertEqual(routes(f"`{CARS}` renders it"), set())
        self.assertEqual(routes("shown on /drivers."), {"/drivers"})
        self.assertEqual(routes("`/races/2026/13`"), {"/races/2026/13"})

    def test_a_companion_two_statuses_down_is_never_swept_up(self):
        self.assertNotIn("IA-99", self.propose("VD-33")[0])

    def test_blocked_and_decision_items_are_never_companions(self):
        idents = self.propose("VD-33")[0]
        self.assertNotIn("VD-40", idents)
        self.assertNotIn("VD-41", idents)

    def test_the_drivers_skip_list_reaches_the_companions(self):
        self.assertEqual(self.propose("VD-33", skip={"AX-13"})[0],
                         ["VD-42", "IX-71", "CD-52", "IX-70", "AX-14", "PM-25"])

    def test_a_companion_of_any_size_rides_when_it_is_linked(self):
        # IX-70 names the head, which is the strongest signal there is, and is
        # size M. Until 2026-09-14 that size alone dropped it: the head opened
        # cars.jsx, the reviewer read its surroundings, and IX-70 came back to
        # the same file as its own PR a week later. Size is a cost the fork
        # weighs against a readable diff now, not a filter here.
        self.assertEqual(next_py.size_of(self.item("IX-70")), "M")
        idents, why = self.propose("VD-33")
        self.assertIn("IX-70", idents)
        self.assertEqual(why["IX-70"], ["names VD-33"])

    def test_a_head_of_any_size_is_offered_companions(self):
        # CR-07 is size M and the head of its own run; CR-08 names it,
        # shares build.py and sits in the band below. show_companions used to
        # refuse any head that was not S before it scored anything, so this
        # drives the printer as well as the scorer.
        head = self.item("CR-07")
        self.assertEqual(next_py.size_of(head), "M")
        self.assertEqual([r["ident"] for _, r, _ in
                          next_py.companions(head, self.ranked, set(), {head["number"]})],
                         ["CR-08"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            next_py.show_companions(head, self.ranked, set(), {head["number"]})
        self.assertIn("CR-08", out.getvalue())
        self.assertNotIn("None:", out.getvalue())
        # The size of each candidate is printed, because it is now the thing
        # the fork has to weigh rather than something the filter settled.
        self.assertRegex(out.getvalue(), r"CR-08\s+S\s+Next")

    def test_the_bands_are_the_heads_status_and_the_one_below(self):
        # The one filter size no longer shares: how far down the queue a
        # companion may be promoted from is still two status bands.
        self.assertEqual(next_py.bands(self.item("VD-33")), ("Now", "Next"))
        self.assertEqual(next_py.bands(self.item("IA-99")), ("Someday",))

    def test_a_head_the_board_has_not_ranked_still_scores(self):
        # `next.py --group <ID>` for an In progress or unplaced item: it is
        # absent from the ranked list the scorer indexes into.
        loose = dict(self.item("VD-33"), status="In progress", number=99)
        rows = next_py.companions(loose, self.ranked, set(), {99})
        self.assertIn("AX-13", [r["ident"] for _, r, _ in rows])



def xs_row(n, status, size="XS", labels=(), waits=0):
    ident = f"TL-{n:02d}"
    return {"number": n, "ident": ident, "title": f"{ident}: Item {n}.", "status": status,
            "labels": [f"size: {size}", *labels], "waits": waits, "body": ""}


class TidyLane(unittest.TestCase):
    """The tidy batch `[D-54]`: up to five XS items in one PR, linked or not.

    Rows are built by hand rather than added to QUEUE above, because that
    fixture's scores depend on rank adjacency, and an item inserted into it
    moves every case measured against it."""

    def setUp(self):
        self.ranked = [xs_row(1, "Now"), xs_row(2, "Now", size="S"), xs_row(3, "Now"),
                       xs_row(4, "Now", labels=["blocked"]), xs_row(5, "Now", labels=["decision"]),
                       xs_row(6, "Next", waits=1), xs_row(7, "Next"), xs_row(8, "Next"),
                       xs_row(9, "Next"), xs_row(10, "Next"), xs_row(11, "Someday")]
        self.head = self.ranked[0]

    def batch(self, head=None, skip=(), taken=None):
        head = head or self.head
        taken = {head["number"]} if taken is None else taken
        return [r["ident"] for r in next_py.tidy_batch(head, self.ranked, set(skip), taken)]

    def test_five_at_most_in_queue_order_from_the_heads_band(self):
        # TL-02 is S, TL-04 blocked, TL-05 a decision, TL-06 waiting; TL-10
        # would be the sixth, and TL-11 is two statuses down.
        self.assertEqual(self.batch(), ["TL-03", "TL-07", "TL-08", "TL-09"])

    def test_only_an_xs_head_opens_a_batch(self):
        self.assertEqual(self.batch(head=self.ranked[1]), [])

    def test_the_skip_list_and_the_items_already_named_count(self):
        self.assertEqual(self.batch(skip={"TL-03"}), ["TL-07", "TL-08", "TL-09", "TL-10"])
        # `next.py --group TL-01 TL-07` names two: three more fit.
        self.assertEqual(self.batch(taken={1, 7}), ["TL-03", "TL-08", "TL-09"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            next_py.show_tidy(self.head, self.ranked, set(), {1, 7}, ["TL-07"])
        self.assertIn("next.py TL-01 TL-07 TL-03 TL-08 TL-09\n", out.getvalue())

    def test_a_someday_head_draws_from_someday_alone(self):
        self.assertEqual(self.batch(head=self.ranked[-1]), [])

    def test_the_printer_names_the_batch_and_not_one_item_one_pr(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            next_py.show_companions(self.head, self.ranked, set(), {1})
            next_py.show_tidy(self.head, self.ranked, set(), {1})
        text = out.getvalue()
        self.assertNotIn("One item, one PR", text)
        self.assertIn("Tidy batch for TL-01", text)
        self.assertIn("next.py TL-01 TL-03 TL-07 TL-08 TL-09", text)

    def test_a_head_that_is_not_xs_prints_no_batch(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            next_py.show_tidy(self.ranked[1], self.ranked, set(), {2})
        self.assertEqual(out.getvalue(), "")


class FallingWeight(unittest.TestCase):
    """A path or a route scores less the more items name it `[D-71]`.

    Rows are built by hand: what is under test is a count, and each case sets
    it exactly. The candidate sits past four that share nothing, so it earns
    no point for being ranked beside the head unless a case moves it up."""

    HOT = "web/src/pages/hot.jsx"

    def queue(self, texts, counts, prefix="ZY", gap=4):
        """A head and a candidate naming every one of `texts`, and enough
        other items naming each that its count is the one in `counts`."""
        def row(n, pre, body):
            return dict(xs_row(n, "Now", size="S"), ident=f"{pre}-{n}",
                        title=f"{pre}-{n}: Item.", body=body)
        both = " ".join(f"`{t}`" for t in texts)
        rows = [row(1, "ZX", both)]
        rows += [row(10 + i, "ZW", "") for i in range(gap)]
        rows += [row(2, prefix, both)]
        for i in range(max(counts) - 2):
            rows.append(row(100 + i, "ZV", " ".join(
                f"`{t}`" for t, c in zip(texts, counts) if i < c - 2)))
        return rows

    def proposed(self, *args, **kwargs):
        rows = self.queue(*args, **kwargs)
        found = {r["number"]: (score, why) for score, r, why in
                 next_py.companions(rows[0], rows, set(), {1})}
        return found.get(2)

    def test_the_weight_is_whole_to_noise_and_falls_past_it(self):
        self.assertEqual([next_py.weight(c) for c in (1, 2, next_py.NOISE)], [1, 1, 1])
        self.assertEqual(next_py.weight(2 * next_py.NOISE) * 2, 1)
        self.assertEqual(next_py.weight(8 * next_py.NOISE) * 8, 1)

    def test_one_file_alone_proposes_to_four_items_and_no_further(self):
        self.assertIsNotNone(self.proposed([self.HOT], [4]))
        self.assertIsNone(self.proposed([self.HOT], [5]))

    def test_a_warm_file_still_counts_beside_another_hint(self):
        # The cliff dropped a fifth item's file outright, so two items of one
        # critique on one page were never proposed together.
        self.assertIsNotNone(self.proposed([self.HOT], [6], prefix="ZX"))
        self.assertIsNone(self.proposed([self.HOT], [7], prefix="ZX"))
        self.assertIsNotNone(self.proposed([self.HOT], [12], prefix="ZX", gap=0))
        self.assertIsNone(self.proposed([self.HOT], [13], prefix="ZX", gap=0))

    def test_three_warm_files_are_a_theme_and_three_hot_ones_are_not(self):
        three = ["web/src/pages/one.jsx", "web/src/pages/two.jsx", "web/src/pages/six.jsx"]
        self.assertIsNotNone(self.proposed(three, [12, 12, 12]))
        self.assertIsNone(self.proposed(three, [13, 27, 46]))

    def test_a_route_falls_as_a_file_does(self):
        self.assertEqual(self.proposed(["/one", "/two"], [4, 4])[0], 4)
        self.assertEqual(self.proposed(["/one", "/two"], [4, 8])[0], 3)
        self.assertIsNone(self.proposed(["/one", "/two"], [4, 9]))

    def test_a_threshold_met_exactly_is_met(self):
        # Two files and a route: 12/9 + 12/12 + 8/12 is 3, and in floats it
        # comes to 2.9999999999999996, which is what the Fraction is for.
        found = self.proposed(["web/src/pages/one.jsx", "web/src/pages/two.jsx", "/one"],
                              [9, 12, 12])
        self.assertIsNotNone(found)
        self.assertEqual(found[0], 3)

    def test_the_reasons_name_the_rarest_file_first_and_say_what_is_hot(self):
        why = self.proposed(["web/src/pages/a.jsx", "web/src/pages/b.jsx"], [9, 3])[1]
        self.assertEqual(why, ["shares web/src/pages/b.jsx, web/src/pages/a.jsx (9 items name it)"])


class WhereTheWorkLands(unittest.TestCase):
    """`file.py new --where` through `signals()`, and the spelling it needs.

    `AF-36` filled in the 99 open bodies that named no path, and D-34 turns
    on two mechanical facts that were held only by a review until this class
    existed: that the line `--where` writes is read back as the paths it
    names and nothing else, and that a bare file name and its full path are
    one signal rather than two. The second was a live defect - ten items
    wrote `prerender.js`, seventeen wrote `web/scripts/prerender.js`, and
    they never grouped with each other.
    """

    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "backlog_file", os.path.join(ROOT, ".claude", "skills", "backlog-loop", "file.py"))
        self.file_py = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.file_py)

    @staticmethod
    def paths(body, title="AF-99: A title."):
        return next_py.signals(dict(title=title, body=body, ident="AF-99"))[0]

    def needs_the_tree(self):
        """`tree()` degrades to {} with no git; these assertions do not.

        Keyed on the checkout and never on `tree()` itself: a guard that asks
        the function under test whether to run cannot fail when that function
        breaks, and bare-name resolution is the mechanism D-34 rests on. A
        wrong root, a `git ls-files` that errors, a `norm()` regression - all
        empty the map, and all must fail here rather than skip.
        """
        if not os.path.isdir(os.path.join(ROOT, ".git")):
            self.skipTest("not a git checkout, so no bare name can resolve")

    def test_the_where_line_reads_back_as_exactly_the_paths_it_names(self):
        # Including the trailing full stop, which must not eat an extension.
        self.assertEqual(
            self.paths("**Where:** web/src/components/DataTable.jsx, build.py."),
            {"web/src/components/datatable.jsx", "build.py"})

    def test_not_known_yet_is_an_accepted_answer_and_names_no_path(self):
        # The form requires the field; this is what an honest blank costs.
        self.assertEqual(self.paths("**Where:** not known yet."), set())

    def test_a_bare_file_name_and_its_full_path_are_one_signal(self):
        # The defect D-34 fixes: two spellings of one file scored apart.
        self.needs_the_tree()
        self.assertEqual(self.paths("`prerender.js` is wrong"),
                         self.paths("`web/scripts/prerender.js` is wrong"))

    def test_a_dotfile_path_keeps_its_leading_dot(self):
        # `lstrip("./")` strips a character set, so `.claude/...` came back
        # as `claude/...` and never matched the basename map, which reads
        # `git ls-files` and keeps the dot. Every path under `.claude/` and
        # `.github/` was in that class.
        self.needs_the_tree()
        self.assertEqual(self.paths("`.github/workflows/ci.yml` is wrong"),
                         {".github/workflows/ci.yml"})
        self.assertEqual(self.paths("`next.py` is wrong"),
                         {".claude/skills/backlog-loop/next.py"})

    def test_an_ambiguous_bare_name_is_left_as_written(self):
        # Three files are named README.md; guessing which one an item meant
        # would propose a group on a file it never mentioned.
        self.assertEqual(self.paths("`README.md` is wrong"), {"readme.md"})

    def test_where_is_appended_in_the_house_spelling(self):
        got = self.append("one paragraph", "build.py, verify.py")
        self.assertTrue(got.endswith("\n\n**Where:** build.py, verify.py."), got)
        self.assertEqual(self.paths(got), {"build.py", "verify.py"})

    def test_a_second_where_does_not_append_a_second_line(self):
        once = self.append("one paragraph", "build.py")
        self.assertEqual(self.append(once, "verify.py"), once)

    def test_whitespace_is_not_a_where(self):
        # `--where "   "` is truthy and used to write the junk line
        # "**Where:** ." , which reads back as no path but is still a lie.
        self.assertNotIn("**Where:**", self.append("one paragraph", "   "))

    def test_an_untracked_path_warns_and_still_files(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            got = self.append("one paragraph", "build.py, nosuchfile.py")
        self.assertIn("nosuchfile.py", err.getvalue())
        self.assertNotIn("build.py", err.getvalue())
        self.assertIn("**Where:** build.py, nosuchfile.py.", got)

    def append(self, body, where):
        """What `file.py new` would put in the issue body, without calling gh."""
        return self.file_py.where_line(body, where)


class IssueFormIsWellFormed(unittest.TestCase):
    """The queue's one browser surface. A malformed form fails silently, in
    somebody's browser, and nothing else in CI looks at it: `actionlint` reads
    workflows only.

    The checks here are deliberately stdlib-only, because the build has no
    third-party dependencies and CI installs none - a test that needs PyYAML
    skips on both interpreters and reads as a pass, which is a check whose
    execution cannot be established `[D-09]`. The full parse still runs, as an
    extra, wherever PyYAML happens to be installed.
    """

    @property
    def form(self):
        with open(os.path.join(ROOT, ".github", "ISSUE_TEMPLATE", "item.yml"),
                  encoding="utf-8") as fh:
            return fh.read()

    def test_no_plain_scalar_hides_a_reserved_character(self):
        """A plain scalar that ends early, which is how this form last broke.

        `description: Guess nothing: a path` is a `ScannerError` and GitHub
        rejects the whole file. This walks the form tracking block scalars,
        because a `: ` inside a `>-` body is ordinary prose and the `where`
        field is such a block; a check without that context would fail on the
        next sentence someone writes there.

        It is a check for one failure class and not a parser: a form that is
        valid YAML but wrong for GitHub - `type: textbox`, a field with no
        `label` - passes here and is caught only where PyYAML is installed,
        by the test below, or by GitHub.
        """
        block_indent = None
        for n, line in enumerate(self.form.splitlines(), 1):
            indent = len(line) - len(line.lstrip())
            if block_indent is not None:
                if not line.strip() or indent > block_indent:
                    continue        # inside a block scalar: prose, not YAML
                block_indent = None
            m = re.match(r"""^\s*(?:-\s+)?([\w-]+):(?:\s+(.*))?$""", line)
            if not m:
                continue
            value = (m.group(2) or "").strip()
            if value.startswith((">", "|")):
                block_indent = indent
                continue
            if not value or value[0] in "&*!%@`'\"[{":
                if value and value[0] in "&!%@`":
                    self.fail(f"item.yml line {n}: `{m.group(1)}` opens with the "
                              f"reserved character {value[0]!r}")
                continue
            if ": " in value or value.endswith(":"):
                self.fail(f"item.yml line {n}: `{m.group(1)}` is a plain scalar "
                          f"holding a colon - quote it or make it a `>-` block")

    def test_no_tab_indents(self):
        self.assertNotIn("\t", self.form, "YAML forbids a tab as indentation")

    def test_the_field_ids_are_unique_and_where_is_among_them(self):
        ids = re.findall(r"^\s+id: (\S+)$", self.form, re.M)
        self.assertEqual(sorted(ids), sorted(set(ids)), f"duplicate id in {ids}")
        self.assertIn("where", ids, "the field D-34 rests on")

    def test_it_parses_where_a_yaml_parser_exists(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML is not installed; the checks above are the "
                          "ones CI runs")
        form = yaml.safe_load(self.form)
        self.assertEqual([b["id"] for b in form["body"] if "id" in b],
                         ["source", "size", "what", "where", "kind"])


class SizeCap(unittest.TestCase):
    """`--max-size`, which the driver passes when the usage check leaves room
    for a small item only `[D-55]`: everything larger is skipped wherever
    next.py chooses - head, companion and tidy batch - and an unsized item,
    which may be anything, is skipped with it."""

    def setUp(self):
        self.ranked = [xs_row(1, "Now", size="M"), xs_row(2, "Now", size="?"),
                       xs_row(3, "Now", size="S"), xs_row(4, "Now"), xs_row(5, "Next", size="L")]

    def test_the_cap_and_what_it_passes_over(self):
        self.assertEqual(next_py.too_large(self.ranked, "S"), {"TL-01", "TL-02", "TL-05"})
        self.assertEqual(next_py.too_large(self.ranked, "XS"), {"TL-01", "TL-02", "TL-03", "TL-05"})
        self.assertEqual(next_py.too_large(self.ranked, "L"), {"TL-02"})
        self.assertEqual(next_py.too_large(self.ranked, None), set())

    def test_the_head_under_a_cap_is_the_first_small_enough(self):
        skip = next_py.too_large(self.ranked, "S")
        self.assertEqual(next_py.first_eligible(self.ranked, skip)["ident"], "TL-03")


class FirstClaim(unittest.TestCase):
    """`--large-first`, which the driver passes on a GO with the week read
    (AF-162): the highest-ranked M or L in *Now*, then *Next*, ahead of any
    XS or S above it; alarms, security alerts and LV items keep their place;
    and with neither status holding an M or L, the queue's own order."""

    def head(self, ranked, cap=None, large_first=True, skip=()):
        skip = set(skip) | next_py.too_large(ranked, cap)
        row = next_py.choose(ranked, skip, large_first)
        return row and row["ident"]

    def test_an_m_takes_a_fresh_session_ahead_of_a_higher_ranked_s(self):
        ranked = [xs_row(1, "Now", size="S"), xs_row(2, "Now", size="XS"), xs_row(3, "Now", size="M")]
        self.assertEqual(self.head(ranked), "TL-03")
        # Without the flag, the queue's own order, as before.
        self.assertEqual(self.head(ranked, large_first=False), "TL-01")
        self.assertEqual(next_py.first_eligible(ranked, set())["ident"], "TL-01")

    def test_an_m_in_next_comes_before_an_s_in_now_and_the_board_order_stands_between_ms(self):
        ranked = [xs_row(1, "Now", size="S"), xs_row(2, "Next", size="L"), xs_row(3, "Next", size="M")]
        self.assertEqual(self.head(ranked), "TL-02")

    def test_someday_is_not_reached_for_an_m(self):
        ranked = [xs_row(1, "Now", size="S"), xs_row(2, "Next", size="?"), xs_row(3, "Someday", size="M")]
        self.assertEqual(self.head(ranked), "TL-01")

    def test_alarms_security_alerts_and_lv_items_still_go_first(self):
        m = xs_row(9, "Now", size="M")
        for first in (xs_row(1, "Now", size="S", labels=("refresh-failing",)),
                      xs_row(1, "Now", size="XS", labels=("source: security",)),
                      dict(xs_row(1, "Now", size="S"), ident="LV-18", title="LV-18: a result")):
            self.assertEqual(self.head([xs_row(5, "Now", size="S"), first, m]), first["ident"])
        # An M a person ranked above one is still taken first: the board's order.
        self.assertEqual(self.head([m, dict(xs_row(1, "Now", size="S"), ident="LV-18")]), "TL-09")

    def test_what_is_not_eligible_is_passed_over(self):
        ranked = [xs_row(1, "Now", size="S"), xs_row(2, "Now", size="M", labels=("decision",)),
                  xs_row(3, "Now", size="M", waits=1), xs_row(4, "Now", size="M"), xs_row(5, "Now", size="L")]
        self.assertEqual(self.head(ranked), "TL-04")
        self.assertEqual(self.head(ranked, skip={"TL-04"}), "TL-05")

    def test_a_cap_at_m_passes_over_an_l(self):
        ranked = [xs_row(1, "Now", size="S"), xs_row(2, "Now", size="L"), xs_row(3, "Next", size="M")]
        self.assertEqual(self.head(ranked, cap="M"), "TL-03")

    def test_a_small_fill_comes_from_now_before_someday_and_someday_is_named(self):
        ranked = [xs_row(1, "Now", size="M"), xs_row(2, "Next", size="L"), xs_row(3, "Next", size="S"),
                  xs_row(4, "Someday", size="XS")]
        skip = next_py.too_large(ranked, "S")
        head = next_py.choose(ranked, skip)
        self.assertEqual(head["ident"], "TL-03")
        self.assertFalse(next_py.from_someday(head, ranked, skip, "S"))
        # With nothing small in Now or Next free to take, Someday, said so.
        ranked[2]["labels"].append("blocked")
        head = next_py.choose(ranked, skip)
        self.assertEqual(head["ident"], "TL-04")
        self.assertTrue(next_py.from_someday(head, ranked, skip, "S"))
        # Uncapped, reaching Someday is the queue's order and not a gap filled.
        self.assertFalse(next_py.from_someday(head, ranked, set(), None))

    def test_the_week_is_saved_for_the_m_or_l_with_the_first_claim_and_nothing_else(self):
        # AF-164: what `--large-waiting` names, for loop_usage.py.
        def waiting(ranked, skip=()):
            row = next_py.large_waiting(ranked, set(skip))
            return row and row["ident"]

        ranked = [xs_row(1, "Now", size="S"), xs_row(2, "Now", size="M"), xs_row(3, "Next", size="L")]
        self.assertEqual(waiting(ranked), "TL-02")
        self.assertEqual(waiting(ranked, {"TL-02"}), "TL-03")
        # Only XS and S in Now and Next: nothing to save for.
        self.assertIsNone(waiting([xs_row(1, "Now", size="S"), xs_row(2, "Next", size="XS")]))
        # An alarm with the first claim is not an M to save for.
        alarm = xs_row(1, "Now", size="M", labels=("refresh-failing",))
        self.assertIsNone(waiting([alarm, xs_row(2, "Now", size="M")]))
        self.assertIsNone(waiting([]))



class DesignGate(unittest.TestCase):
    """AF-189: a `source: visual design` item whose body has no
    `**Approved design:**` line is not the loop's to take - not as the head,
    not as a companion, not in a tidy batch - and `--list` says why."""

    VD = "source: visual design"
    APPROVED = "**Approved design:** docs/critiques/2026-11-13-visual-design/P13.html, 2026-11-14"

    def design_row(self, n, status, body="", size="S"):
        row = xs_row(n, status, size=size, labels=[self.VD])
        row["body"] = body
        row["design"] = next_py.needs_design(row["labels"], body)
        return row

    def test_the_line_is_read_where_a_person_writes_it_and_nowhere_else(self):
        cases = [
            ("", True),
            (self.APPROVED, False),
            ("Some context.\n\n" + self.APPROVED + "\n\nMore.", False),
            ("Approved design: the review page, P13", False),
            ("**Approved design:**", True),                 # names nothing
            ("**Approved design:**   \nnext line", True),   # nor does this
            ("The fix has no Approved design: P13 yet.", True),   # not a line of its own
            ("**Decided (2026-11-30):** option B.", True),    # a ruling is not a design
        ]
        for body, held in cases:
            self.assertEqual(next_py.needs_design([self.VD, "size: S"], body), held, body)
        # Another source is never held for it, line or no line.
        self.assertFalse(next_py.needs_design(["source: maintainer", "size: S"], ""))

    def test_an_unapproved_design_item_is_passed_over_and_an_approved_one_is_taken(self):
        ranked = [self.design_row(1, "Now"), xs_row(2, "Now", size="S")]
        self.assertEqual(next_py.choose(ranked, set())["ident"], "TL-02")
        ranked[0] = self.design_row(1, "Now", self.APPROVED)
        self.assertEqual(next_py.choose(ranked, set())["ident"], "TL-01")

    def test_nor_is_it_a_companion_or_a_tidy_item(self):
        head = xs_row(1, "Now")
        head["body"] = "`web/src/pages/cars.jsx` and `TL-02`."
        held = self.design_row(2, "Now", "`web/src/pages/cars.jsx`, named by TL-01.", size="XS")
        ranked = [head, held]
        self.assertEqual(next_py.companions(head, ranked, set(), {1}), [])
        self.assertEqual(next_py.tidy_batch(head, ranked, set(), {1}), [])
        approved = self.design_row(2, "Now", held["body"] + "\n" + self.APPROVED, size="XS")
        ranked = [head, approved]
        self.assertEqual([r["ident"] for _, r, _ in next_py.companions(head, ranked, set(), {1})], ["TL-02"])
        self.assertEqual([r["ident"] for r in next_py.tidy_batch(head, ranked, set(), {1})], ["TL-02"])

    def test_a_large_first_head_passes_it_over_too(self):
        ranked = [self.design_row(1, "Now", size="M"), xs_row(2, "Now", size="M")]
        self.assertEqual(next_py.choose(ranked, set(), large_first=True)["ident"], "TL-02")
        self.assertEqual(next_py.large_waiting(ranked, set())["ident"], "TL-02")


class DesignGateRead(unittest.TestCase):
    """The flag is set from the body by `load()`, and a call that fetches no
    bodies reads the visual design items' bodies alone, in one read filtered
    by the label, and only when one is open."""

    ISSUES = [
        (1, "Now", "VD-01: A chart with no mockup.", ["source: visual design"], ""),
        (2, "Now", "VD-02: A chart approved on the review page.", ["source: visual design"],
         "Context.\n\n**Approved design:** docs/critiques/2026-11-13-visual-design/P02v2.html"),
        (3, "Now", "AF-03: A loop item.", ["source: maintainer"], "**Approved design:** irrelevant"),
    ]

    def setUp(self):
        self.calls = []
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(setattr, next_py.loop_cache, "DIR", next_py.loop_cache.DIR)
        next_py.loop_cache.DIR = self.dir.name
        self.addCleanup(setattr, next_py, "gh", next_py.gh)
        self.addCleanup(setattr, next_py, "board_rows", next_py.board_rows)
        next_py.board_rows = lambda: [(n, st, 0) for n, st, _, _, _ in self.issues]
        next_py.gh = self.fake
        self.issues = list(self.ISSUES)

    def fake(self, *args):
        """Ignores `--label`, as a careless filter would: every issue comes
        back from every read, with its body only where `--json` asks."""
        self.calls.append(args)
        wanted = args[args.index("--json") + 1].split(",")
        rows = []
        for n, _, title, labels, body in self.issues:
            row = {"number": n, "title": title, "url": f"https://example.invalid/{n}",
                   "labels": [{"name": "size: S"}] + [{"name": x} for x in labels]}
            if "body" in wanted:
                row["body"] = body
            rows.append(row)
        return rows

    def flags(self, ranked):
        return {r["ident"]: r["design"] for r in ranked}

    def test_with_bodies_the_flag_comes_from_the_one_read(self):
        ranked, _, _ = next_py.load(bodies=True)
        self.assertEqual(self.flags(ranked), {"VD-01": True, "VD-02": False, "AF-03": False})
        self.assertEqual(len(self.calls), 1)

    def test_without_bodies_only_the_design_items_are_read_and_only_they_get_one(self):
        ranked, _, _ = next_py.load(bodies=False)
        self.assertEqual(self.flags(ranked), {"VD-01": True, "VD-02": False, "AF-03": False})
        self.assertEqual(len(self.calls), 2)
        second = self.calls[1]
        self.assertEqual(second[second.index("--label") + 1], "source: visual design")
        self.assertEqual(second[second.index("--json") + 1], "number,body")
        # The main read still fetches no body, and the fake answered the label
        # read with every issue: AF-03's body must not have leaked into its row.
        self.assertNotIn("body", self.calls[0][self.calls[0].index("--json") + 1])
        self.assertEqual(next(r for r in ranked if r["ident"] == "AF-03")["body"], "")

    def test_no_design_item_open_costs_no_second_read(self):
        self.issues = [i for i in self.ISSUES if i[0] == 3]
        next_py.load(bodies=False)
        self.assertEqual(len(self.calls), 1)

    def test_list_marks_it(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            next_py.main(["--list", "Now"])
        lines = {line.split()[1]: line for line in out.getvalue().splitlines()}
        self.assertTrue(lines["VD-01"].endswith("[design]"))
        self.assertNotIn("[design]", lines["VD-02"])
        self.assertNotIn("[design]", lines["AF-03"])

    def test_the_head_passes_it_over_and_says_why_it_did(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            next_py.main(["--group"])
        text = out.getvalue()
        self.assertTrue(text.startswith("## Now  #2 "), text[:80])
        self.assertIn("Awaiting an approved design — 1 visual design item(s)", text)
        # Named by hand, it is printed whatever the gate says, and says why.
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            next_py.main(["VD-01"])
        self.assertIn("Needs design:", out.getvalue())


if __name__ == "__main__":
    unittest.main()
