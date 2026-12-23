"""The build's stages are what STAGES and `_Build` say they are.

WHY THIS FILE EXISTS
    build.py was split into stages by machine, and the split was not finished
    by hand: names were cut off mid-phrase, the last stage of the run was
    defined in the middle of the file, and five stages opened by reading
    names off `b` which they then assigned from scratch, so what they said
    they took in was not what they used (CR-12). None of that changes a byte
    of f1.db, so a comparison of builds cannot see it come back. Whether a
    name says what its stage does is still for a reader to judge.

    Each rule is a function over parsed source, and each is shown refusing a
    small module that breaks it.

    python3 -m unittest tests.test_build_stages
"""
import ast
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = re.compile(r"_stage_(\d\d)([a-z]?)_[a-z0-9_]+$")


def stages(tree):
    return [n for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name.startswith("_stage_")]


def schedule(tree):
    for n in tree.body:
        if isinstance(n, ast.Assign) and n.targets[0].id == "STAGES":
            return [e.id for e in n.value.elts]
    return []


def misnumbered(tree):
    """Stages whose name does not parse, or is out of order after the last."""
    bad, last = [], (-1, "")
    for f in stages(tree):
        m = NAME.match(f.name)
        key = (int(m[1]), m[2]) if m else None
        if key is None or key <= last:
            bad.append(f.name)
        else:
            last = key
    return bad


def on_b(node):
    """[(attribute, 'Load' or 'Store')] for every `b.x` under a node, in the
    order of their lines; on one line a read comes before the assignment it
    feeds. A `b.x += 1`, or a statement whose read of b.x is on a line below
    its assignment to it, is not told apart."""
    found = sorted((n.lineno, type(n.ctx).__name__, n.attr) for n in ast.walk(node)
                   if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                   and n.value.id == "b")
    return [(attr, kind) for _, kind, attr in found]


def declared(tree):
    """The names `_Build` lists as passing between stages."""
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == "_Build")
    return {t.id for n in cls.body if isinstance(n, ast.Assign) for t in n.targets}


def undeclared(tree):
    return sorted({f"{f.name}: b.{a}" for f in stages(tree)
                   for a, _ in on_b(f)} -
                  {f"{f.name}: b.{a}" for f in stages(tree) for a in declared(tree)})


def false_inputs(tree):
    """`x = b.x` where the next thing the stage does with x is assign it, by
    `x = ...` or by a `def x` of its own."""
    bad = []
    for f in stages(tree):
        for s in f.body:
            if not (isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name)
                    and [k for _, k in on_b(s.value)] == ["Load"]):
                continue
            name = s.targets[0].id
            uses = sorted([(n.lineno, n.col_offset, type(n.ctx).__name__)
                           for n in ast.walk(f) if isinstance(n, ast.Name)
                           and n.id == name and n.lineno > s.end_lineno] +
                          [(n.lineno, n.col_offset, "Store")
                           for n in ast.walk(f) if isinstance(n, ast.FunctionDef)
                           and n.name == name])
            if not uses or uses[0][2] == "Store":
                bad.append(f"{f.name}: {name}")
    return bad


def read_before_set(tree):
    """Names a stage reads off `b` before any line above has set them."""
    bad, have = [], set()
    for f in stages(tree):
        for a, kind in on_b(f):
            if kind == "Store":
                have.add(a)
            elif a not in have:
                bad.append(f"{f.name}: b.{a}")
    return bad


class TheBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "build.py"), encoding="utf-8") as f:
            cls.tree = ast.parse(f.read())

    def test_the_file_defines_the_stages_in_the_order_they_run(self):
        self.assertTrue(schedule(self.tree))
        self.assertEqual([f.name for f in stages(self.tree)], schedule(self.tree))

    def test_the_numbers_rise(self):
        self.assertEqual(misnumbered(self.tree), [])

    def test_finish_is_last_and_is_the_only_stage_that_commits(self):
        self.assertEqual(schedule(self.tree)[-1], "_stage_99_finish")
        commits = {f.name for f in stages(self.tree) for n in ast.walk(f)
                   if isinstance(n, ast.Attribute) and n.attr == "commit"}
        self.assertEqual(commits, {"_stage_99_finish"})

    def test_what_passes_between_stages_is_declared_and_really_passes(self):
        self.assertEqual(undeclared(self.tree), [])
        self.assertEqual(false_inputs(self.tree), [])
        self.assertEqual(read_before_set(self.tree), [])


class TheRulesRefuse(unittest.TestCase):
    """Each rule against the defect it is for."""

    BROKEN = ast.parse('''
class _Build:
    cur = None
    known = None
    late = None

def _stage_00_open(b):
    b.cur = 1

def _stage_02_late(b):
    known = b.known
    known = set()
    b.known = known
    cur = b.cur
    def cur(): pass
    b.late.add(1)
    b.late = set()

def _stage_01_early(b):
    b.cur.execute(b.lookup)

STAGES = [_stage_00_open, _stage_01_early, _stage_02_late]
''')

    def test_each_rule_names_the_defect(self):
        self.assertNotEqual([f.name for f in stages(self.BROKEN)],
                            schedule(self.BROKEN))
        self.assertEqual(misnumbered(self.BROKEN), ["_stage_01_early"])
        self.assertEqual(undeclared(self.BROKEN), ["_stage_01_early: b.lookup"])
        self.assertEqual(false_inputs(self.BROKEN), ["_stage_02_late: known", "_stage_02_late: cur"])
        self.assertEqual(read_before_set(self.BROKEN),
                         ["_stage_02_late: b.known", "_stage_02_late: b.late",
                          "_stage_01_early: b.lookup"])


if __name__ == "__main__":
    unittest.main()
