"""Conventions that used to be checked by reading, checked by grep.

Every test here is a rule from AGENTS.md or from a reviewer checklist in
.claude/agents/ that a pattern can decide: a constant that must stay a
constant, an environment variable that must never reach a workflow, a
column list that must be derived, a release that must ship two files. They
used to cost a reviewer pass to confirm — 40,000 to 130,000 tokens, by the
backlog loop's own measure — and were confirmed by reading, which is how a
stale rule survives. Here each costs nothing, runs in `make test` and in
CI's `check` job, and the reviewer agents' checklists say which of their
items this file has taken so a review spends its attention on judgement.

A rule with a declared exception lists it here with the reason, the way
verify.py declares its deviations: a new site fails until it is declared.
The front end's equivalents are in web/test/conventions.mjs, where the
front-end tools run them.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


HASH_COMMENTED = (".py", ".yml", ".yaml", ".sh", "Makefile", "f1")


def code(text, path=""):
    """The text with # comments removed, line by line, for the languages where
    # is a comment. Crude — a # inside a string goes too. Used only where a
    rule wants to ignore what a comment says (a comment may name the thing
    it forbids); a JavaScript or JSON file is returned whole, because there
    # is not a comment and stripping would hide an occurrence."""
    if path and not path.endswith(HASH_COMMENTED):
        return text
    return "\n".join(re.sub(r"(^|\s)#.*$", "", line) for line in text.splitlines())


def files_under(rel, suffixes):
    out = []
    for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, rel)):
        dirnames[:] = [d for d in dirnames if d not in ("node_modules", "dist", "__pycache__", ".git", ".f1dbcache", "venv", ".venv")]
        for name in filenames:
            if name.endswith(suffixes):
                out.append(os.path.relpath(os.path.join(dirpath, name), ROOT))
    return sorted(out)


class TheBuildIsReproducible(unittest.TestCase):
    """data-integrity-reviewer, item 2."""

    def test_built_is_a_literal_date(self):
        m = re.search(r'^BUILT = "(\d{4}-\d{2}-\d{2})"$', read("build.py"), re.M)
        self.assertIsNotNone(m, "BUILT in build.py must be a quoted YYYY-MM-DD literal; "
                                "the database is a pure function of its sources, and CI "
                                "compares the committed artefact against a fresh build")

    def test_build_reads_no_clock(self):
        src = code(read("build.py"), "build.py")
        for call in ("date.today(", "datetime.now(", "datetime.utcnow(", "time.time("):
            self.assertNotIn(call, src, f"build.py calls {call}) — a rebuild would differ from the "
                                        "committed database for no change in the sources")


class TheLocalTimingSwitchNeverReachesCI(unittest.TestCase):
    """licence-reviewer, item 4. F1_LOCAL_TIMING=1 downgrades the FOM-owned
    checks to warnings for local work with the timing loaders. A workflow,
    a make target or a build script that set it would publish a database
    this project has no right to publish. verify.py reads it, and the
    documentation explains it; nothing else may name it."""

    def test_no_workflow_script_or_target_names_it(self):
        scanned = (files_under(".github", (".yml", ".yaml", ".sh"))
                   + files_under("tools", (".py", ".sh"))
                   + files_under("web/scripts", (".js", ".mjs", ".sh"))
                   + files_under(".claude/skills", (".sh", ".py"))
                   + ["Makefile", "build.py", "export_json.py", "audit.py", "f1",
                      # The npm chain is the deploy's only executed steps, and
                      # wrangler.jsonc is what Cloudflare reads.
                      "web/package.json", "wrangler.jsonc"])
        # A committed environment file anywhere, which item 4 names.
        scanned += [f for f in files_under(".", ("",)) if os.path.basename(f).startswith(".env")]
        offenders = [f for f in sorted(set(scanned)) if "F1_LOCAL_TIMING" in code(read(f), f)]
        self.assertEqual(offenders, [], "F1_LOCAL_TIMING appears in code that runs in CI or a "
                                        "build: it belongs in verify.py and the docs only")


class GeometryColumnsAreDerived(unittest.TestCase):
    """data-integrity-reviewer, item 4. Three places once wrote out twelve
    columns of circuit_geometry; main added three more and every copy would
    have dropped them. Anything that copies, exports or moves those rows takes
    its column list from PRAGMA table_info, so an INSERT names its columns
    through an interpolated variable, never as a literal list.

    Declared exceptions: schema.sql (CREATE TABLE is the definition) and ONE
    site in build.py, the loader stage that writes the table from the harvest
    rows and is the place the column list originates. build.py is scanned
    like everything else; a second literal list there fails."""

    # file -> the number of literal column lists it is allowed to carry
    DECLARED = {"build.py": 1}

    def test_no_literal_column_list_outside_the_loader(self):
        scanned = (files_under("tools", (".py",)) + files_under("web", (".js", ".mjs", ".jsx"))
                   + ["build.py", "export_json.py", "verify.py", "audit.py", "f1"])
        # `\s*` spans a newline, so a list that opens on the next line is
        # matched too; the match is run over the whole file, not per line.
        literal = re.compile(r"circuit_geometry\s*\(\s*[A-Za-z_]")
        offenders = []
        for f in scanned:
            text = read(f)
            hits = [m for m in literal.finditer(text)
                    if "load_circuit_geometry" not in text[m.start():m.end() + 24]]
            allowed = self.DECLARED.get(f, 0)
            if len(hits) > allowed:
                where = ", ".join(str(text.count("\n", 0, m.start()) + 1) for m in hits)
                offenders.append(f"{f}: {len(hits)} literal column list(s) at line(s) {where}, {allowed} declared")
        self.assertEqual(offenders, [], "a literal column list against circuit_geometry; derive it "
                                        "from PRAGMA table_info the way tools/geometry_overlay.py does")


class PublishingPathsCarryBothDatabases(unittest.TestCase):
    """licence-reviewer, item 6. f1.db carries no OpenStreetMap data; the
    centrelines ship as f1-geometry.db beside it. A publishing path that
    dropped the second file would ship zero centrelines with no way to get
    them — which a release workflow written before the ODbL split once nearly
    did (v2.17 exists because of it)."""

    def test_release_uploads_and_digests_both(self):
        yml = read(".github/workflows/release.yml")
        files = re.search(r"files: \|\n((?:\s+\S.*\n)+)", yml)
        self.assertIsNotNone(files, "release.yml has no `files: |` upload list")
        uploaded = files.group(1).split()
        for name in ("f1.db", "f1-geometry.db", "SHA256SUMS"):
            self.assertIn(name, uploaded, f"release.yml does not upload {name}")
        digest = re.search(r"sha256sum ([^>]+)> SHA256SUMS", yml, re.S)
        self.assertIsNotNone(digest, "release.yml does not write SHA256SUMS")
        for name in ("f1.db", "f1-geometry.db"):
            self.assertIn(name, digest.group(1).split(), f"SHA256SUMS does not digest {name}")

    def test_release_builds_the_tag(self):
        # AF-82: with no ref, a manual run builds the branch it was started
        # from and publishes it under the tag it was given.
        yml = read(".github/workflows/release.yml")
        checkout = re.search(r"uses: actions/checkout@\S+.*\n\s+with:\n((?:\s{10,}\S.*\n)+)", yml)
        self.assertIsNotNone(checkout, "release.yml's checkout has no `with:` naming a ref")
        self.assertRegex(checkout.group(1),
                         r"(?m)^\s+ref: refs/tags/\$\{\{ github\.event\.inputs\.tag \|\| github\.ref_name \}\}$",
                         "release.yml does not check out the tag it publishes")
        self.assertRegex(checkout.group(1), r"(?m)^\s+persist-credentials: false$",
                         "release.yml's checkout leaves its contents: write token in .git/config")

    def test_release_pins_the_tag_to_the_commit_built(self):
        # AF-145: with no target_commitish, a tag deleted mid-run is recreated
        # by the release action at the default branch's head, under assets
        # built from another commit.
        yml = read(".github/workflows/release.yml")
        step = re.search(r"(?m)^\s+id: (\w+)\n\s+run: echo \"sha=\$\(git rev-parse HEAD\)\" >> \"\$GITHUB_OUTPUT\"$", yml)
        self.assertIsNotNone(step, "release.yml records no `git rev-parse HEAD` as a step output")
        checkout = yml.index("uses: actions/checkout@")
        self.assertGreater(step.start(), checkout, "release.yml reads HEAD before the checkout")
        release = re.search(r"uses: softprops/action-gh-release@\S+.*\n\s+with:\n((?:\s{10,}\S.*\n)+)", yml)
        self.assertIsNotNone(release, "release.yml has no release step with a `with:` block")
        self.assertRegex(release.group(1),
                         r"(?m)^\s+target_commitish: \$\{\{ steps\." + step.group(1) + r"\.outputs\.sha \}\}$",
                         "release.yml's release step does not pin the tag to the commit it built")

    def test_site_stages_both(self):
        staging = read("web/scripts/prepare-assets.js")
        for name in ("f1.db", "f1-geometry.db"):
            self.assertIn(name, staging, f"prepare-assets.js does not stage {name}; the browser "
                                         "merges the overlay at runtime and needs the file")


class WorkflowsDeclareTheirPermissions(unittest.TestCase):
    """ci.yml records why: a workflow that does not declare `permissions`
    takes the repository default, which on a read-and-write default hands a
    write-capable token to a build that has no use for one."""

    def test_every_workflow_has_a_top_level_permissions_block(self):
        missing = [f for f in files_under(".github/workflows", (".yml", ".yaml"))
                   if not re.search(r"^permissions:", read(f), re.M)]
        self.assertEqual(missing, [], "workflows without a top-level permissions: block")


def run_scripts(text):
    """(line number, script) for every `run:` in a workflow, the block scalar's
    lines included. A block runs while its lines are blank or indented past
    the `run` key; a YAML comment inside one is part of the script, which is
    the point — Actions expands an expression in a shell comment too. A key
    named `run` in a mapping of names — a job's `outputs:`, a step's `env:` —
    is a value, not a script, and is passed over."""
    lines = text.splitlines()
    out, i = [], 0
    while i < len(lines):
        m = re.match(r"^(\s*(?:-\s+)?)run:\s*(.*)$", lines[i])
        if not m:
            i += 1
            continue
        col, rest, start = len(m.group(1)), m.group(2), i + 1
        parent = next((line for line in reversed(lines[:i])
                       if line.strip() and not line.lstrip().startswith("#")
                       and len(line) - len(line.lstrip()) < col), "")
        if re.match(r"^\s*(?:-\s+)?(outputs|env|with|inputs|secrets):\s*$", parent):
            i += 1
            continue
        body = [rest]
        i += 1
        if re.match(r"^[|>][-+0-9]*\s*(#.*)?$", rest):
            while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > col):
                body.append(lines[i])
                i += 1
        out.append((start, "\n".join(body)))
    return out


class NoExpressionInsideAScript(unittest.TestCase):
    """security-reviewer, item 4. A `${{ }}` inside `run:` is pasted into the
    script text before the shell parses it, so a value with a quote in it
    runs as shell. actionlint flags the contexts it knows to be untrusted and
    not `github.event.inputs`, which is how release.yml's tag check carried
    one until AF-79. Every value goes through `env:` and is read quoted —
    trusted or not, so nobody has to decide which."""

    def test_no_run_script_contains_an_expression(self):
        found = [f"{f}:{n}" for f in files_under(".github/workflows", (".yml", ".yaml"))
                 for n, script in run_scripts(read(f)) if "${{" in script]
        self.assertEqual(found, [], "a ${{ }} expression inside run: — pass it through env:")

    def test_the_parser_sees_a_block_and_an_inline_script(self):
        # Line 8's block is clean and followed by an expression in env: (a
        # parser that reads past a block's end reports 8); line 13's carries
        # one after a blank line (a parser that stops at the blank misses 13).
        text = ("jobs:\n  a:\n    outputs:\n      run: ${{ steps.x.outputs.run }}\n    steps:\n"
                "      - run: echo ${{ a }}\n      - name: x\n        run: |\n          ok\n"
                "        env:\n          C: ${{ c }}\n"
                "      - name: y\n        run: |\n          ok\n\n          echo ${{ b }}\n")
        self.assertEqual([n for n, s in run_scripts(text) if "${{" in s], [6, 13])



class WorkflowsRunWhatWasChosen(unittest.TestCase):
    """security-reviewer, item 4 (AF-77). A tag is the action owner's to move,
    and an unpinned `pip install` is whatever was released this morning;
    either runs inside a job holding a token that writes to this repository
    (refresh.yml's App, release.yml's contents: write). So every action is a
    commit SHA with its release in a comment, which Dependabot moves
    together; every script fetched at run time is fetched at a SHA; and
    every package pip installs is an == pin in a file Dependabot watches.

    Read line by line, so a `uses` or a `pip` the patterns cannot see - a
    YAML anchor, a command assembled in a variable, a requirement pulled in
    by `-r` from inside a pinned file - is still the reviewer's."""

    USES = re.compile(r"""["']?\buses["']?\s*:\s*["']?([^\s,}"']+)["']?(.*)$""")
    PIP = re.compile(r"(?:\bpython[\d.]*\s+-m\s+)?\bpip[\d.]*(?:\s+-\S+)*\s+install\b[^\n;&|]*")
    PINNED_PIP = re.compile(r"(?:python[\d.]*\s+-m\s+)?pip[\d.]*(?:\s+(?:-q|--quiet))*\s+install"
                            r"(?:\s+(?:-q|--quiet))*\s+-r\s+(\S+)\s*")

    def workflows(self):
        return files_under(".github/workflows", (".yml", ".yaml"))

    def unpinned_uses(self, text):
        bad = []
        for n, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for m in self.USES.finditer(line):
                ref, rest = m.group(1), m.group(2)
                if ref.startswith("./"):
                    continue
                if not (re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref)
                        and re.match(r"\s*(?:[,}]\s*)*(?:#\s*v\d+(?:\.\d+)*\b|$)", rest)
                        and re.search(r"#\s*v\d+(?:\.\d+)*", line)):
                    bad.append(n)
        return bad

    def pip_installs(self, text):
        """(line, file or None) for every pip install in a run script: the
        requirements file it reads, or None when it names packages."""
        out = []
        for n, script in run_scripts(text):
            for cmd in self.PIP.findall(script):
                m = self.PINNED_PIP.fullmatch(cmd.strip())
                out.append((n, m.group(1) if m else None))
        return out

    def test_every_action_is_pinned_to_a_commit(self):
        bad = [f"{f}:{n}" for f in self.workflows() for n in self.unpinned_uses(read(f))]
        self.assertEqual(bad, [], "a `uses:` not pinned as `owner/repo@<40-hex sha> # vX.Y.Z`")

    def test_every_fetched_script_is_pinned_to_a_commit(self):
        bad = [f"{f}:{n}" for f in self.workflows()
               for n, line in enumerate(read(f).splitlines(), 1)
               for url in re.findall(r"https://raw\.githubusercontent\.com/\S+", line)
               if not re.match(r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/[0-9a-f]{40}/", url)]
        self.assertEqual(bad, [], "a script fetched from a branch or tag rather than a commit")

    def test_every_pip_install_reads_a_file_of_pins(self):
        found = [(f, n, req) for f in self.workflows() for n, req in self.pip_installs(read(f))]
        bad = [f"{f}:{n}" for f, n, req in found if req is None]
        self.assertEqual(bad, [], "a workflow `pip install` that names packages instead of a pinned file")
        files = [req for _, _, req in found]
        self.assertTrue(files, "no workflow installs from a requirements file; is this test still reading them?")
        for req in files:
            for line in read(req).splitlines():
                line = line.split("#", 1)[0].strip()
                if line:
                    self.assertRegex(line, r"^[A-Za-z0-9._-]+==[0-9][\w.]*$", f"{req}: {line} is not an == pin")

    def test_the_patterns_see_the_other_spellings(self):
        sha = "a" * 40
        text = ("steps:\n"
                f"  - uses: a/b@{sha} # v1.2.3\n"                      # pinned: passes
                "  - {uses: a/b@v1, with: {x: 1}}\n"                    # flow mapping
                "  - \"uses\": a/b@v1\n"                                # quoted key
                f"  - uses: a/b@{sha}\n"                                # no release comment
                f"  - {{uses: a/b@{sha}}} # v1\n"                       # flow mapping, pinned
                "  - uses: ./local-action\n")                           # local: passes
        self.assertEqual(self.unpinned_uses(text), [3, 4, 5])
        script = ("jobs:\n  a:\n    steps:\n      - run: |\n"
                  "          pip3.12 install pyyaml\n"
                  "          python3 -m pip  install pyyaml\n"
                  "          pip -q install pyyaml\n"
                  "          pip -q install -r req.txt\n"
                  "          pip install --quiet -r req.txt\n")
        self.assertEqual(self.pip_installs(script),
                         [(4, None), (4, None), (4, None), (4, "req.txt"), (4, "req.txt")])



if __name__ == "__main__":
    unittest.main()


AGENT_KEYS = {
    # .claude/agents/*.md, as Claude Code documents them (code.claude.com/docs/en/sub-agents)
    "name", "description", "tools", "disallowedTools", "model", "permissionMode", "maxTurns",
    "skills", "mcpServers", "hooks", "memory", "background", "effort", "isolation", "color",
    "initialPrompt", "experimental",
}
SKILL_KEYS = {
    # .claude/skills/*/SKILL.md (code.claude.com/docs/en/skills)
    "name", "description", "when_to_use", "argument-hint", "arguments", "disable-model-invocation",
    "user-invocable", "allowed-tools", "disallowed-tools", "model", "effort", "context", "agent",
    "background", "hooks", "paths", "shell", "metadata", "license", "compatibility",
}
MODELS = {"opus", "sonnet", "haiku", "fable", "inherit"}
EFFORTS = {"low", "medium", "high", "xhigh", "max"}
# The reviewers the backlog loop launches. Each carries a turn cap so a
# reviewer that loses its way returns rather than runs until the session
# limit ends it; .claude/skills/backlog-item/SKILL.md says a pass that
# recorded no verdict through verdict.sh is not a PASS.
LOOP_REVIEWERS = ("frontend-reviewer", "frontend-reviewer-quick", "data-integrity-reviewer", "licence-reviewer",
                  "security-reviewer")


def frontmatter(rel):
    """The leading --- block as {key: value}, values as the strings written.
    Deliberately not YAML: the build has no dependencies, and the keys these
    files use are all `key: scalar`."""
    text = read(rel)
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    out = {}
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if not sep or key != key.strip() or " " in key.strip():
            return {"__malformed__": line}
        out[key] = value.strip().strip("\"'")
    return out


class AgentAndSkillFrontmatterIsWellFormed(unittest.TestCase):
    """A misspelt key in an agent's frontmatter is ignored silently: `effort:`
    written as `efort:` leaves the reviewer at the default and nothing says
    so. These are the settings the backlog loop's cost decisions rest on
    (PM-33, PM-35, PM-36), so a typo here is a cost regression nobody sees."""

    def agents(self):
        return files_under(".claude/agents", (".md",))

    def skills(self):
        return [f for f in files_under(".claude/skills", (".md",)) if f.endswith("/SKILL.md")]

    def check(self, rel, allowed):
        fm = frontmatter(rel)
        self.assertIsNotNone(fm, f"{rel} has no --- frontmatter block")
        self.assertNotIn("__malformed__", fm, f"{rel}: frontmatter line is not `key: value`: {fm.get('__malformed__')}")
        unknown = sorted(set(fm) - allowed)
        self.assertEqual(unknown, [], f"{rel} uses frontmatter keys Claude Code does not document: {unknown}")
        for key in ("name", "description"):
            self.assertTrue(fm.get(key), f"{rel} has no {key}")
        if "model" in fm:
            self.assertTrue(fm["model"] in MODELS or fm["model"].startswith("claude-"),
                            f"{rel}: model {fm['model']!r} is not an alias or a full model id")
        if "effort" in fm:
            self.assertIn(fm["effort"], EFFORTS, f"{rel}: effort {fm['effort']!r}")
        if "maxTurns" in fm:
            self.assertTrue(fm["maxTurns"].isdigit() and int(fm["maxTurns"]) > 0, f"{rel}: maxTurns {fm['maxTurns']!r}")
        if "context" in fm:
            self.assertEqual(fm["context"], "fork", f"{rel}: context {fm['context']!r}")
        return fm

    def test_every_agent_parses_and_is_named_for_its_file(self):
        for rel in self.agents():
            if rel.endswith("README.md"):
                continue
            fm = self.check(rel, AGENT_KEYS)
            stem = os.path.basename(rel)[:-3]
            self.assertEqual(fm["name"], stem, f"{rel}: name {fm['name']!r} is not the file name")

    def test_every_skill_parses_and_is_named_for_its_folder(self):
        for rel in self.skills():
            fm = self.check(rel, SKILL_KEYS)
            folder = os.path.basename(os.path.dirname(rel))
            self.assertEqual(fm["name"], folder, f"{rel}: name {fm['name']!r} is not the folder name")

    # A file name, then a line number in any of the forms the test lists.
    LINE_CITATION = re.compile(
        r"(?:[\w./-]+\.(?:py|jsx?|mjs|sql|sh|ya?ml|css|html|txt|jsonc?|md)|Makefile)"
        r"`?(?::|#L|,?\s+lines?\s+)\d+")

    def test_no_agent_cites_code_by_line_number(self):
        # CR-47: a line number moves with the next edit, and a reviewer that
        # opens the cited line then reads some other rule.
        for form in ("`data/current.py:530`", "`build.py`:186", "build.py#L186", "`build.py`, line 186",
                     "`build.py` lines 186-190", "Makefile:12"):
            self.assertTrue(self.LINE_CITATION.search(form), f"the pattern misses {form}")
        self.assertTrue(self.agents(), "no agents found")
        for rel in self.agents():
            cited = self.LINE_CITATION.findall(read(rel))
            self.assertEqual(cited, [], f"{rel} cites code by line number; name the constant or function instead")

    def families(self):
        """The families in .claude/agents/README.md, as {name: family}.
        Derived from the files on disk rather than trusting the prose to be
        complete: an agent the README forgets to mention is the whole point
        of the check, so it must be an error and not an absence. This is the
        circuit_geometry lesson (D-02) applied to a list of agents."""
        readme = read(".claude/agents/README.md")
        conformance = readme[readme.index("## Conformance reviewers"):readme.index("## Critics")]
        critics = readme[readme.index("## Critics"):readme.index("## The loop manager")]
        manager = readme[readme.index("## The loop manager"):readme.index("## Adding to either family")]
        out = {}
        for f in files_under(".claude/agents", (".md",)):
            name = os.path.basename(f)[:-3]
            if name == "README":
                continue
            where = [fam for fam, text in (("reviewer", conformance), ("critic", critics),
                                           ("manager", manager))
                     if name in text]
            self.assertEqual(len(where), 1,
                             f"{name} is in {len(where)} of README.md's three families, not exactly 1")
            out[name] = where[0]
        return out

    def test_every_agent_is_filed_in_exactly_one_family(self):
        # An agent nobody classified is one the next check cannot reason about.
        fams = self.families()
        self.assertTrue(fams, "no agents found")

    def test_every_loop_reviewer_is_a_conformance_reviewer(self):
        # Fail CLOSED. The earlier form of this asked only that no reviewer
        # appeared in the critics prose, which passed silently for an agent the
        # README had never been told about. Asking instead that every merge-path
        # reviewer IS filed as a conformance reviewer means an unclassified or
        # miscategorised one fails, which is the direction that matters: a
        # critic in the merge gate turns a sound change into fix-and-confirm
        # rounds (docs/DECISIONS.md D-31).
        fams = self.families()
        wrong = sorted(n for n in LOOP_REVIEWERS if fams.get(n) != "reviewer")
        self.assertEqual(wrong, [], f"the loop's reviewers are not all filed as conformance reviewers: {wrong}")

    def test_the_loop_reviewers_carry_a_turn_cap_and_an_effort(self):
        for name in LOOP_REVIEWERS:
            fm = frontmatter(f".claude/agents/{name}.md")
            self.assertIsNotNone(fm, f"{name} is named by the loop and does not exist")
            self.assertIn("maxTurns", fm, f"{name}: the loop's reviewers carry maxTurns")
            self.assertIn("effort", fm, f"{name}: the loop's reviewers carry effort")

    def test_the_queue_is_issues_and_nothing_in_the_tree(self):
        # The queue moved from docs/BACKLOG.md to GitHub Issues on 2026-09-13
        # (PM-37, and the maintainer's decision the same day). A backlog file
        # reappearing, or the rules and the loop's skills naming one, is a
        # second queue, which the rules forbid. docs/LANDED.md is the archive
        # and the scripts' docstrings may say where the queue used to be.
        self.assertFalse(os.path.exists(os.path.join(ROOT, "docs/BACKLOG.md")), "docs/BACKLOG.md is back: the queue is GitHub Issues")
        for rel in ["AGENTS.md", "CLAUDE.md", ".claude/skills/backlog-loop/precheck.sh"] + files_under(".claude/skills", (".md",)):
            self.assertNotIn("BACKLOG.md", read(rel), f"{rel} names a backlog file; the queue is GitHub Issues")

    def test_no_command_shadows_a_skill(self):
        # Skills win over a command of the same name, so the command is dead
        # text that still reads as if it ran; /backlog-loop had one until PM-36.
        skills = {os.path.basename(os.path.dirname(f)) for f in self.skills()}
        commands = {os.path.basename(f)[:-3] for f in files_under(".claude/commands", (".md",))}
        self.assertEqual(sorted(skills & commands), [], "a .claude/commands file shadows a skill of the same name")


class OneRuleForWhatCountsAsAStart(unittest.TestCase):
    """data-integrity-reviewer, the one-vocabulary rule, across two languages.

    build.py's STARTED decides what counts as a start for the records tables;
    the STARTED constant in web/src/queries/race.js decides it for the
    driver strip (PD-15) and the race's standfirst (CD-39), in the SQLite the
    browser runs, because the front end cannot import a Python constant. That is one rule written out twice,
    which is how the country vocabulary split, and the failure would be silent
    in the direction that matters: a code added to one list and not the other
    makes the driver page and the records page disagree about the same career,
    and neither says so.

    Both halves are checked, because both can drift. The CODES decide which
    results are not starts; the COALESCE decides what an absent result is,
    and dropping it would make a NULL position_text a non-start under SQL's
    three-valued logic instead of a start. position_text is NOT NULL on all
    27,504 rows today, so that one would break quietly."""

    RULE = re.compile(r"COALESCE\(e\.position_text,\s*''\)\s*NOT IN \(([^)]*)\)")

    def rule(self, text, what):
        m = self.RULE.search(text)
        self.assertIsNotNone(
            m, f"{what}: no `COALESCE(e.position_text, '') NOT IN (...)` - the COALESCE is "
               "part of the rule, not decoration: without it a NULL result is neither in "
               "nor not in the list, and the entry stops counting as a start")
        return frozenset(c.strip().strip("'\"") for c in m.group(1).split(",") if c.strip())

    def test_build_and_the_driver_strip_agree(self):
        build = re.search(r"^STARTED = \((.*?)\)$", read("build.py"), re.M | re.S)
        self.assertIsNotNone(build, "build.py has no STARTED constant")
        js = re.search(r"^export const STARTED = (\".*\")$", read("web/src/queries/race.js"), re.M)
        self.assertIsNotNone(js, "web/src/queries/race.js has no STARTED constant; the rule "
                                 "belongs in one named place there, not written into a query")
        self.assertEqual(
            self.rule(build.group(1), "build.py STARTED"),
            self.rule(js.group(1), "queries/race.js STARTED"),
            "build.py STARTED and the driver strip's STARTED count different result codes; "
            "a start is one thing on this site, and the records page and the driver page "
            "must not disagree about which entries were starts",
        )

    def test_the_driver_strip_uses_its_constant_and_writes_the_rule_nowhere_else(self):
        # Three questions in DERIVED need the rule; a fourth site written out
        # by hand is the drift this class exists to stop, and it would pass
        # the test above because that reads only the constant.
        js = read("web/src/queries/driver.js")
        self.assertEqual(
            js.count("NOT IN ("), 0,
            "queries/driver.js spells the start rule out instead of reading STARTED from "
            "queries/race.js; interpolate ${STARTED} instead",
        )
        self.assertGreaterEqual(
            js.count("${STARTED}"), 3,
            "queries/driver.js asks three questions that need the start rule - how many "
            "starts, how many have no grid recorded, how many have no lap count - so a "
            "constant used fewer times means one of them stopped using it",
        )

    def test_the_race_standfirst_uses_the_constant_and_writes_the_rule_nowhere_else(self):
        # CD-39: the race's standfirst counts starters by the same rule, in
        # the module the constant lives in.
        js = read("web/src/queries/race.js")
        # After the constant's own line: the declaration itself is the one
        # place the codes may appear.
        body = js[js.index("\n", js.index("export const STARTED = ")):]
        self.assertEqual(
            body.count("'DNQ'"), 0,
            "queries/race.js spells the start rule again after the STARTED constant; "
            "interpolate ${STARTED} instead",
        )
        self.assertGreaterEqual(
            body.count("${STARTED}"), 1,
            "RACE_HISTORY counts a race's starters, so the constant is read at least once "
            "in queries/race.js",
        )


class TheDatabasesOwnWordsAreDefined(unittest.TestCase):
    """CD-47 (#632). A column whose label is one of this database's own words
    declares `defines: '<term>'`, and its header links to the glossary's
    `database` category. verify.py holds the results codes to the glossary
    because the codes are data; these terms are named only in the front end,
    so what holds them to data/technical.py is here, read from the sources."""

    def setUp(self):
        sys.path.insert(0, os.path.join(ROOT, "data"))
        try:
            import technical
        finally:
            sys.path.pop(0)
        self.terms = {t: d for t, category, d in technical.GLOSSARY if category == "database"}

    def test_every_term_a_column_declares_is_in_the_category_its_link_opens(self):
        declared = {}
        folder = os.path.join(ROOT, "web", "src", "queries")
        for name in sorted(os.listdir(folder)):
            for term in re.findall(r"\bdefines:\s*([^,}\n]+)", read(f"web/src/queries/{name}")):
                declared.setdefault(term.strip().strip("'\""), set()).add(name)
        self.assertTrue(declared, "no column in web/src/queries declares `defines`")
        self.assertEqual(
            {t: sorted(where) for t, where in declared.items() if t not in self.terms}, {},
            "a column's `defines` must be a term data/technical.py files under `database`, "
            "spelled as it is there, or its header links to a page that does not define it")
        self.assertIn("const DATABASE_TERMS = 'database'", read("web/src/lib/table.js"))

    def test_start_names_the_results_the_build_does_not_count(self):
        build = re.search(r"^STARTED = \((.*?)\)$", read("build.py"), re.M | re.S)
        codes = set(re.findall(r"'([A-Z]+)'", build.group(1)))
        self.assertEqual(set(re.findall(r"\b[A-Z]{2,}\b", self.terms["Start"])), codes,
                         "the glossary's Start lists the results build.py's STARTED leaves out")


class TheVerdictIsACommand(unittest.TestCase):
    """PM-41 (#428), PM-48 (#542), then D-40. The loop used to take a
    reviewer's verdict from the first line of its reply, and reviewers kept
    putting a summary above it however the brief was worded. The verdict is
    now recorded by `verdict.sh record` and read by `verdict.sh read`; the
    reply is never read for one. This keeps the command where each agent and
    each half of the brief will read it (D-26), and runs the script in a
    scratch repository so each refusal is shown closing rather than assumed:
    a script that accepted `PASS — no. Findings below` would be D-37 again."""

    SCRIPT = os.path.join(ROOT, ".claude/skills/backlog-loop/verdict.sh")
    RECORD = "verdict.sh record <id> PASS"

    def flat(self, rel):
        """The file with runs of whitespace collapsed: these documents wrap."""
        return re.sub(r"\s+", " ", read(rel))

    def test_every_loop_reviewer_records_its_verdict_by_command(self):
        for name in LOOP_REVIEWERS:
            text = self.flat(f".claude/agents/{name}.md")
            self.assertTrue(self.RECORD in text,
                            f"{name}.md does not tell the reviewer to run {self.RECORD!r}")
            self.assertTrue("not a line of your reply" in text,
                            f"{name}.md no longer says the reply does not carry the verdict")
            # The old contract, left behind, would hand the model two report
            # contracts: the prompt shape D-38 blamed for the preambles.
            self.assertFalse("nothing goes above it" in text,
                             f"{name}.md still asks for a verdict on the reply's first line")

    def test_every_brief_carries_the_command(self):
        brief = self.flat(".claude/skills/backlog-loop/review-prompt.md")
        self.assertTrue("verdict.sh new <N> <sha>" in brief,
                        "review-prompt.md no longer opens a pass before launching it")
        marker, reading = "after a fix", "## Reading the verdict"
        for m in (marker, reading):
            self.assertTrue(m in brief, f"review-prompt.md has lost {m!r}")
        cut, cut2 = brief.index(marker), brief.index(reading)
        for what, half in (("first-pass brief", brief[:cut]), ("confirmation brief", brief[cut:cut2])):
            self.assertTrue("verdict.sh record <id> PASS" in half,
                            f"the {what} does not tell the reviewer to record its verdict")
            self.assertTrue("nothing in your reply is read for one" in half,
                            f"the {what} no longer says the reply carries no verdict")
        self.assertTrue("verdict.sh read <id>" in brief[cut2:],
                        "review-prompt.md no longer says how the fork reads the verdict")

    def test_the_item_procedure_reads_the_command_not_the_reply(self):
        # The whole procedure: SKILL.md and the passages beside it (AF-125).
        skill = " ".join(self.flat(rel) for rel in files_under(".claude/skills/backlog-item", (".md",)))
        for phrase in ("verdict.sh read <id>", "nothing in the reply is read for one",
                       "One respawn when a pass records no verdict"):
            self.assertTrue(phrase in skill, f"the item procedure has lost {phrase!r} (D-40)")

    def run_script(self, cwd, *args):
        return subprocess.run(["bash", self.SCRIPT, *args], cwd=cwd,
                              capture_output=True, text=True, check=False)

    def test_the_script_accepts_a_verdict_and_refuses_everything_else(self):
        if not shutil.which("git"):
            self.skipTest("git is not on PATH")
        with tempfile.TemporaryDirectory() as repo:
            git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            for n in (1, 2):
                subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", str(n)], cwd=repo, check=True)
            old = self.run_script(repo, "new", "7", "HEAD~1").stdout.strip()
            full = self.run_script(repo, "new", "7", "HEAD").stdout.strip()
            quick = self.run_script(repo, "new", "7", "HEAD", "quick").stdout.strip()
            self.assertTrue(old and full and quick and len({old, full, quick}) == 3,
                            "verdict.sh new did not print three distinct pass ids")
            self.assertEqual(self.run_script(repo, "read", full).returncode, 1,
                             "a pass with no verdict read as one")
            for bad in ("PASS \u2014 safe to merge", "pass", "PASS \u2014 no. Findings below", ""):
                self.assertNotEqual(self.run_script(repo, "record", full, bad).returncode, 0,
                                    f"verdict.sh recorded {bad!r} as a verdict")
            self.assertNotEqual(self.run_script(repo, "record", old, "PASS").returncode, 0,
                                "verdict.sh recorded a verdict for another head")
            for applied in ((), ("all",), (",",), ("1,,2",), ("1,",)):
                self.assertNotEqual(self.run_script(repo, "record", quick, "PASS", *applied).returncode, 0,
                                    f"a quick pass recorded a verdict with applied items {applied!r}")
            self.assertNotEqual(self.run_script(repo, "record", "7-nosuch-1", "PASS").returncode, 0,
                                "verdict.sh recorded a verdict for a pass nobody opened")
            self.assertEqual(self.run_script(repo, "record", full, "FAIL").returncode, 0)
            self.assertNotEqual(self.run_script(repo, "record", full, "PASS").returncode, 0,
                                "a pass recorded a second verdict over its first")
            got = self.run_script(repo, "read", full)
            self.assertEqual((got.returncode, got.stdout.strip()), (0, "FAIL"))
            self.assertEqual(self.run_script(repo, "record", quick, "PASS", "2,5").returncode, 0)
            self.assertEqual(self.run_script(repo, "read", quick).stdout.strip(), "PASS applied 2,5")
            # A verdict whose .pass has gone must not be inherited by the
            # next pass opened on that head.
            os.remove(os.path.join(repo, ".claude/loop/verdicts", quick + ".pass"))
            fresh = self.run_script(repo, "new", "7", "HEAD").stdout.strip()
            self.assertNotEqual(fresh, quick, "a new pass took the id of a leftover verdict")
            self.assertEqual(self.run_script(repo, "read", fresh).returncode, 1,
                             "a new pass read a verdict nobody recorded for it")
            # The design depends on this: the fork opens and reads the pass in
            # one checkout, the reviewer records it in a worktree.
            tree = os.path.join(repo, "wt")
            subprocess.run(["git", "worktree", "add", "-q", tree, "HEAD"], cwd=repo, check=True)
            self.assertEqual(self.run_script(tree, "record", fresh, "PASS").returncode, 0,
                             "a reviewer in a worktree could not record its verdict")
            got = self.run_script(repo, "read", fresh)
            self.assertEqual((got.returncode, got.stdout.strip()), (0, "PASS"),
                             "the main checkout did not read a verdict recorded in a worktree")

    REVIEW = os.path.join(ROOT, ".claude/skills/backlog-loop/review.py")

    def test_the_out_of_process_reviewers_are_the_merge_path_ones(self):
        # AF-117. review.py starts only the agents the loop may put on a pull
        # request; a critic it could start would be D-31 by another door.
        out = subprocess.run([sys.executable, "-c",
                              "import importlib.util as u, sys; s = u.spec_from_file_location('r', sys.argv[1]); "
                              "m = u.module_from_spec(s); s.loader.exec_module(m); print(' '.join(m.REVIEWERS))",
                              self.REVIEW], capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(sorted(out), sorted(LOOP_REVIEWERS))

    def test_a_pass_run_out_of_process_is_marked_advisory(self):
        if not shutil.which("git"):
            self.skipTest("git is not on PATH")
        with tempfile.TemporaryDirectory() as repo, tempfile.TemporaryDirectory() as out:
            git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "1"], cwd=repo, check=True)
            brief = os.path.join(out, "brief.md")
            with open(brief, "w", encoding="utf-8") as f:
                f.write("Independent review of PR #7, the brief.\n")
            # gh stands in for GitHub: it logs each call, and fails while
            # $OUT/gh-fails exists.
            bin_dir = os.path.join(out, "bin")
            os.mkdir(bin_dir)
            with open(os.path.join(bin_dir, "gh"), "w", encoding="utf-8") as f:
                f.write('#!/bin/sh\necho "$*" >> "$OUT/gh.log"\n[ ! -e "$OUT/gh-fails" ]\n')
            os.chmod(os.path.join(bin_dir, "gh"), 0o755)
            ran, gh_log = os.path.join(out, "ran"), os.path.join(out, "gh.log")
            pid = self.run_script(repo, "new", "7", "HEAD").stdout.strip()
            marker = os.path.join(repo, ".claude/loop/verdicts", pid + ".external")
            env = {k: v for k, v in os.environ.items() if k not in ("LOOP_REVIEW_CMD", "LOOP_REVIEW_MODEL")}
            env.update(OUT=out, SCRIPT=self.SCRIPT, PATH=bin_dir + os.pathsep + env.get("PATH", ""))
            touch = 'touch "$OUT/ran"'

            def review(*args, **extra):
                return subprocess.run([sys.executable, self.REVIEW, *args], cwd=repo,
                                      env=dict(env, **extra), capture_output=True, text=True, check=False)
            self.assertEqual(review("data-integrity-reviewer", pid, brief, repo).returncode, 4,
                             "review.py ran with no LOOP_REVIEW_CMD")
            self.assertEqual(review("visual-design-critic", pid, brief, repo, LOOP_REVIEW_CMD=touch).returncode, 2,
                             "review.py started a critic on a pull request")
            self.assertEqual(review("data-integrity-reviewer", "7-0000000-1", brief, repo,
                                    LOOP_REVIEW_CMD=touch).returncode, 2,
                             "review.py ran a pass nobody opened")
            open(os.path.join(out, "gh-fails"), "w").close()
            self.assertEqual(review("data-integrity-reviewer", pid, brief, repo, LOOP_REVIEW_CMD=touch).returncode, 4,
                             "review.py ran a pass whose PR it could not label")
            os.remove(os.path.join(out, "gh-fails"))
            self.assertFalse(os.path.exists(ran), "a refused run still ran the command")
            self.assertFalse(os.path.exists(marker), "a refused run still marked the pass")
            # The command stands in for a reviewer: it keeps what it was given
            # and records PASS, as the brief tells a reviewer to.
            cmd = ('cat > "$OUT/prompt"; printf %s "$LOOP_REVIEW_MODEL" > "$OUT/model"; '
                   'bash "$SCRIPT" record "$LOOP_REVIEW_PASS" PASS')
            got = review("data-integrity-reviewer", pid, brief, repo, LOOP_REVIEW_CMD=cmd)
            self.assertEqual(got.returncode, 0, got.stderr)
            prompt = read(os.path.join(out, "prompt"))
            self.assertIn("You review changes to a SQLite build pipeline", prompt,
                          "the reviewer's own file did not reach the command")
            self.assertIn("Independent review of PR #7, the brief.", prompt, "the brief did not reach the command")
            self.assertNotIn("maxTurns:", prompt, "the frontmatter went into the prompt")
            self.assertEqual(read(os.path.join(out, "model")), "opus")
            self.assertIn("pr edit 7 --add-label review: advisory", read(gh_log), "the PR was not labelled")
            got = self.run_script(repo, "read", pid)
            self.assertEqual((got.returncode, got.stdout.strip()), (0, "PASS advisory"),
                             "a verdict recorded out of process did not read as advisory")
            self.assertEqual(review("data-integrity-reviewer", pid, brief, repo, LOOP_REVIEW_CMD=touch).returncode, 2,
                             "review.py ran a pass that already had a verdict")
            self.assertFalse(os.path.exists(ran), "a refused run still ran the command")
            # A command that removes its own mark is caught once it exits, and
            # the mark is back; a caller's model wins over the frontmatter.
            again = self.run_script(repo, "new", "7", "HEAD").stdout.strip()
            cmd = ('rm "$(git rev-parse --git-common-dir)/../.claude/loop/verdicts/$LOOP_REVIEW_PASS.external"; '
                   'printf %s "$LOOP_REVIEW_MODEL" > "$OUT/model"; bash "$SCRIPT" record "$LOOP_REVIEW_PASS" PASS')
            got = review("data-integrity-reviewer", again, brief, repo, LOOP_REVIEW_CMD=cmd, LOOP_REVIEW_MODEL="sonnet")
            self.assertEqual(got.returncode, 3, "a command that removed its mark went unreported")
            self.assertEqual(self.run_script(repo, "read", again).stdout.strip(), "PASS advisory",
                             "a removed mark was not put back")
            self.assertEqual(read(os.path.join(out, "model")), "sonnet")
            # The label goes back on after the command too: each of the two
            # runs labels twice, after the one refused call, and a label that
            # cannot be put back is exit 3.
            self.assertEqual(read(gh_log).count("--add-label"), 5, "the label was not put back after the command")
            third = self.run_script(repo, "new", "7", "HEAD").stdout.strip()
            got = review("data-integrity-reviewer", third, brief, repo,
                         LOOP_REVIEW_CMD='touch "$OUT/gh-fails"; bash "$SCRIPT" record "$LOOP_REVIEW_PASS" PASS')
            os.remove(os.path.join(out, "gh-fails"))
            self.assertEqual(got.returncode, 3, "a label that could not be put back went unreported")
            # A later pass is not advisory for an earlier one's mark, even
            # with that pass's own files gone.
            for ext in (".pass", ".verdict"):
                os.remove(os.path.join(repo, ".claude/loop/verdicts", pid + ext))
            fresh = self.run_script(repo, "new", "7", "HEAD").stdout.strip()
            self.assertNotEqual(fresh, pid, "a new pass took the id of an advisory one")
            self.assertEqual(self.run_script(repo, "record", fresh, "PASS").returncode, 0)
            self.assertEqual(self.run_script(repo, "read", fresh).stdout.strip(), "PASS")


class TheItemProcedureReadsItsPassagesOnDemand(unittest.TestCase):
    """AF-125. The branches of the per-item procedure that most forks never
    take sit beside .claude/skills/backlog-item/SKILL.md rather than in it,
    so that a fork does not carry them on every turn. A passage no read line
    names is one no fork will ever open, and a read line naming a file that
    is not there sends a fork looking for instructions that do not exist;
    either is a rule lost without anything saying so."""

    DIR = ".claude/skills/backlog-item"

    def test_every_passage_is_read_from_the_skill_and_every_read_finds_one(self):
        skill = re.sub(r"\s+", " ", read(f"{self.DIR}/SKILL.md"))
        passages = sorted(os.path.basename(rel) for rel in files_under(self.DIR, (".md",))
                          if os.path.basename(rel) != "SKILL.md")
        self.assertTrue(passages, "no passages beside the item skill")
        for name in passages:
            self.assertTrue(re.search(r"\bread `" + re.escape(f"{self.DIR}/{name}") + "`", skill),
                            f"no read line in SKILL.md names {name}, so no fork will open it")
            text = read(f"{self.DIR}/{name}")
            self.assertFalse(text.startswith("---"), f"{name} has frontmatter; it is a passage, not a skill")
            self.assertIn("Part of the backlog-item procedure.", text,
                          f"{name} does not say what it is part of")
            self.assertTrue(re.search(r"\n## ", text), f"{name} does not name the section it came from")
        # The index paragraph near the top names every passage, so a fork
        # reading it knows the whole set before any read line sends it to one.
        index = next((p for p in read(f"{self.DIR}/SKILL.md").split("\n\n") if "sit beside this file" in p), "")
        self.assertTrue(index, "SKILL.md has lost the paragraph that lists its passages")
        unindexed = [name for name in passages if f"`{name}`" not in index]
        self.assertEqual(unindexed, [], f"the passage index in SKILL.md does not name {unindexed}")

    def test_every_file_the_procedure_names_is_there(self):
        # Every backticked .md the procedure names, in SKILL.md and in each
        # passage, as a full path or a bare name. A bare name is a passage
        # beside the skill or a file at the repository root (AGENTS.md), so a
        # renamed passage leaves no mention of its old name dangling.
        missing = []
        for rel in files_under(self.DIR, (".md",)):
            for name in sorted(set(re.findall(r"`([\w./-]+\.md)`", read(rel)))):
                candidates = [name] if "/" in name else [f"{self.DIR}/{name}", name]
                if not any(os.path.isfile(os.path.join(ROOT, c)) for c in candidates):
                    missing.append(f"{os.path.basename(rel)}: {name}")
        self.assertEqual(missing, [], f"the item procedure names files that are not there: {missing}")


class TheCitationStaysInStepWithTheBuild(unittest.TestCase):
    """CITATION.cff states a version, and GitHub renders a "Cite this
    repository" button from it. Nothing in the build reads that file back, so
    a VERSION bump that left it behind would publish a citation naming a
    version this repository does not build, and no check would notice — the
    failure mode the README's figure spans exist to stop. This is that check,
    plus the two ways the file can be present and still render no citation at
    all (SD-27).

    Two of these forbid a key rather than check one. CFF's `license` list is
    OR, not AND, so a list naming this repository's three licences would offer
    every part of it under any one of them, MIT included; a single id would be
    a licence position, and SD-32 (#557) declined to take one: under D-51
    (PD-41, #481) f1.db stays CC BY-SA 4.0 and f1-facts.db, published beside
    it, is CC BY 4.0, so one id would misstate the data too. A
    `date-released` has nothing in the tree to be checked against. Both say
    in the failure message why the key is refused.
    """

    def raw(self):
        return read("CITATION.cff")

    def keys(self):
        """The unindented keys of CITATION.cff.

        A hand parser rather than PyYAML, because the build is
        standard-library only and `make test` has to run on a clean clone.
        This returns the keys and not the values: the one value anything here
        asserts on is `version`, and it is read by its own anchored pattern
        below, so nothing rests on this guessing where a value ends. List
        entries and block-scalar continuations are indented, so the
        first-character rule skips them.
        """
        return {m.group(1) for line in self.raw().splitlines()
                if line and line[0] not in " #-"
                for m in [re.match(r"^([A-Za-z0-9-]+):", line)] if m}

    def block(self, key):
        """The lines indented under a top-level key, up to the next one."""
        out, inside = [], False
        for line in self.raw().splitlines():
            if re.match(rf"^{key}:\s*$", line):
                inside = True
            elif inside:
                if line and not line[0].isspace():
                    break
                out.append(line)
        return "\n".join(out)

    def build_constant(self, name):
        m = re.search(rf'^{name} = "([^"]+)"$', read("build.py"), re.M)
        self.assertIsNotNone(m, f"{name} is no longer a quoted literal in build.py, so "
                                "CITATION.cff cannot be checked against it")
        return m.group(1)

    def test_the_required_citation_keys_are_present(self):
        # cff-version, message, title and authors are CFF 1.2.0's required
        # keys: without one, GitHub renders no citation. `type` it defaults to
        # `software`, and this is a database, so it is required here for being
        # the difference between citing the build and citing the data.
        for key in ("cff-version", "message", "title", "authors", "type"):
            self.assertIn(key, self.keys(), f"CITATION.cff has no {key}")

    def test_at_least_one_author_is_named(self):
        # `authors: []`, and `authors:` with its entries deleted, both leave
        # the key present and render no citation at all — the one outcome this
        # file exists to prevent. So the entry is asserted, and inside the
        # authors block: searched loosely, an entry of any other block list
        # would stand in for an author that is not there.
        self.assertTrue(re.search(r"^authors:\s*$", self.raw(), re.M),
                        "CITATION.cff's authors is not a block list, so the entries below "
                        "it cannot be checked")
        self.assertTrue(re.search(r"^\s+-\s*(family-names|name):\s*\S", self.block("authors"), re.M),
                        "CITATION.cff names no author; GitHub renders no citation from an "
                        "empty author list, and the file is then present and useless")

    def version(self):
        """CITATION.cff's version, as YAML reads it, or None.

        Anchored on the quotes because an unquoted 2.40 is the float 2.4 to
        YAML — and so to GitHub and cffconvert — while a line-based read of it
        is the string "2.40". A trailing comment is YAML and is allowed.
        """
        m = re.search(r'^version:\s*"([^"]*)"\s*(?:#.*)?$', self.raw(), re.M)
        return m.group(1) if m else None

    def test_the_version_is_a_quoted_string(self):
        self.assertIsNotNone(self.version(),
                             "CITATION.cff's version is missing or is not a quoted string; "
                             'YAML reads an unquoted 2.40 as 2.4, so the citation would '
                             "name a version that does not exist")

    def test_the_version_is_the_version_the_build_publishes(self):
        self.assertEqual(self.version(), self.build_constant("VERSION"),
                         "CITATION.cff's version and VERSION in build.py disagree, so the "
                         "citation GitHub offers names a version this repository does not "
                         "build")

    def test_the_citation_states_no_licence(self):
        # At any indent, so a licence stated inside preferred-citation or a
        # references entry is caught too, and `license-url` with it: naming a
        # licence by its URL is the same position stated the same way.
        m = re.search(r"^\s*(license(-url)?):", self.raw(), re.M)
        self.assertIsNone(m, "CITATION.cff states a licence. CFF's licence list is OR, not "
                             "AND, so naming this repository's three offers every part of "
                             "it under any one of them, MIT included — rights this project "
                             "does not hold. Naming one instead is a licence position, and "
                             "SD-32 (#557) declined to take one: under D-51 f1.db stays CC "
                             "BY-SA 4.0 and f1-facts.db, published beside it, is CC BY 4.0. "
                             "The terms live in LICENSE, LICENSE-DATA and "
                             "ATTRIBUTION.md")

    def test_no_release_date_is_claimed(self):
        # BUILT moves on a harvest refresh and VERSION only on a release, so a
        # date-released bound to BUILT would eventually date v2.24 to a day on
        # which no v2.24 was released; nothing in the tree records when a tag
        # was published, so no date here can be checked.
        self.assertNotIn("date-released", self.keys(),
                         "CITATION.cff claims a release date. BUILT is a build date and "
                         "moves without VERSION, and no in-tree record says when a tag was "
                         "published, so this date cannot be checked and will misdate a "
                         "version sooner or later")


class TheZenodoDepositSaysWhatTheCitationSays(unittest.TestCase):
    """`.zenodo.json` pins what Zenodo publishes about each release once its
    GitHub integration is switched on (SD-31, #555). Without it Zenodo reads
    CITATION.cff, which states no licence, and supplies one itself: GitHub's
    reading of the repository where there is one, and CC0, its default for a
    dataset, where there is not. Neither is the terms this deposit is offered
    under.

    The two files describe one work, so the title, creator, description and
    keywords are checked against CITATION.cff, the citation GitHub renders.
    Zenodo's licence field holds a single licence, so it is `other-at`, Other
    (Attribution), and the notes are checked for naming the terms of each
    part.
    """

    def deposit(self):
        doc = json.loads(read(".zenodo.json"))
        self.assertIsInstance(doc, dict, ".zenodo.json is not a JSON object")
        return doc

    def cff(self):
        return read("CITATION.cff")

    def cff_block(self, key):
        """The stripped lines indented under a top-level CITATION.cff key."""
        out, inside = [], False
        for line in self.cff().splitlines():
            if re.match(rf"^{key}:", line):
                inside = True
            elif inside:
                if line and not line[0].isspace():
                    break
                if line.strip():
                    out.append(line.strip())
        self.assertTrue(out, f"CITATION.cff has nothing under {key}, so .zenodo.json "
                             "cannot be checked against it")
        return out

    def test_it_names_no_field_that_goes_stale(self):
        # Zenodo takes the version and the publication date from the release
        # it archives, so either written here would be wrong from the next
        # release on; and a DOI is written nowhere before one is minted
        # (SD-42, #1093).
        for key in ("version", "publication_date", "doi"):
            self.assertNotIn(key, self.deposit(),
                             f".zenodo.json pins {key}, which Zenodo reads from the release "
                             "or mints itself; a pinned copy names the wrong release, or a "
                             "DOI that resolves to nothing")

    def test_it_describes_the_work_citation_cff_does(self):
        doc = self.deposit()
        title = re.search(r'^title:\s*"([^"]+)"\s*$', self.cff(), re.M)
        self.assertIsNotNone(title, "CITATION.cff's title is not a quoted string")
        self.assertEqual(doc.get("title"), title.group(1),
                         ".zenodo.json and CITATION.cff give the work different titles")
        self.assertEqual(doc.get("description"),
                         " ".join(line for line in self.cff_block("abstract") if line != ">-"),
                         ".zenodo.json's description is not CITATION.cff's abstract")
        keywords = [line[2:] for line in self.cff_block("keywords") if line.startswith("- ")]
        self.assertEqual(doc.get("keywords"), keywords,
                         ".zenodo.json and CITATION.cff list different keywords")
        self.assertEqual(doc.get("upload_type"), "dataset",
                         "CITATION.cff cites a dataset, and .zenodo.json deposits "
                         "something else")

    def test_its_creators_are_citation_cff_s_authors(self):
        authors, family = [], None
        for line in self.cff_block("authors"):
            m = re.match(r"^-?\s*(family|given)-names:\s*(.+)$", line)
            if m and m.group(1) == "family":
                family = m.group(2)
            elif m:
                authors.append(f"{family}, {m.group(2)}")
        self.assertTrue(authors, "CITATION.cff names no author by family and given name")
        self.assertEqual(sum(line.startswith("- ") for line in self.cff_block("authors")),
                         len(authors),
                         "CITATION.cff has an author not named by family and given name, "
                         "which this check would pass over")
        self.assertEqual([c.get("name") for c in self.deposit().get("creators", [])], authors,
                         ".zenodo.json's creators are not CITATION.cff's authors")

    def test_the_licence_is_no_single_licence_and_the_notes_carry_each(self):
        doc = self.deposit()
        self.assertEqual(doc.get("license"), "other-at",
                         ".zenodo.json's licence is not Other (Attribution). Zenodo's field "
                         "holds one licence, and this deposit holds MIT code, CC BY-SA 4.0 "
                         "data and ODbL centrelines; one SPDX id offers the whole deposit "
                         "under it, and leaving the field out lets Zenodo fill it in")
        notes = doc.get("notes", "")
        for named in ("MIT", "CC BY-SA 4.0", "CC BY 4.0", "ODbL 1.0", "LICENSE,",
                      "LICENSE-DATA", "ATTRIBUTION.md", "f1-geometry.db", "f1-facts.db",
                      "harvest/circuit_geometry.txt"):
            self.assertIn(named, notes,
                          f".zenodo.json's notes do not name {named}, so the deposit marked "
                          "Other (Attribution) no longer says what the terms are")
        # The OpenStreetMap centrelines are in the deposit twice: the harvest
        # f1-geometry.db is built from, and the database itself. Both sit in
        # the ODbL bullet, and the harvest in the CC BY-SA one only as its
        # exception.
        bullets = re.findall(r"<li>(.*?)</li>", notes)
        odbl = [b for b in bullets if "ODbL 1.0" in b]
        by_sa = [b for b in bullets if "CC BY-SA 4.0" in b]
        self.assertEqual(len(odbl), 1, ".zenodo.json's notes have no single ODbL bullet")
        self.assertEqual(len(by_sa), 1, ".zenodo.json's notes have no single CC BY-SA bullet")
        for named in OSM_HARVEST + ("f1-geometry.db",):
            self.assertIn(named, odbl[0],
                          f".zenodo.json's notes do not put {named} under ODbL 1.0")
        self.assertIn("harvest/ except harvest/circuit_geometry.txt", by_sa[0],
                      ".zenodo.json's notes do not carve the OpenStreetMap centrelines "
                      "out of harvest/'s CC BY-SA 4.0")
        exception = by_sa[0].split("harvest/ except ", 1)[1].split(", f1.db", 1)[0]
        for named in OSM_HARVEST:
            self.assertIn(named, exception,
                          f".zenodo.json's notes do not carve {named} out of harvest/'s "
                          "CC BY-SA 4.0")


# The harvest files holding OpenStreetMap data, which LICENSE-DATA, ATTRIBUTION.md
# and .zenodo.json carve out of harvest/'s CC BY-SA 4.0 as ODbL 1.0 (CR-102).
OSM_HARVEST = ("harvest/circuit_geometry.txt", "harvest/circuit_geometry.log",
               "harvest/circuit_wikidata.txt")


class TheOpenStreetMapHarvestIsNamedAsOdbl(unittest.TestCase):
    """harvest/ is CC BY-SA 4.0 but for the three files holding OpenStreetMap
    data, which are ODbL 1.0 (CR-102, ruled on #1095). LICENSE-DATA's
    *Circuit geometry* section and ATTRIBUTION.md's *OpenStreetMap* section
    name each, so a fourth such file, or one renamed, is not covered by
    harvest/'s share-alike by silence."""

    def section(self, rel, heading):
        """From the heading to the next heading of any level."""
        m = re.search(rf"^{re.escape(heading)}.*?(?=^#|\Z)", read(rel), re.M | re.S)
        self.assertIsNotNone(m, f"{rel} has no {heading!r} section")
        return m.group(0)

    def test_each_file_exists(self):
        for rel in OSM_HARVEST:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, rel)),
                            f"{rel} is named as ODbL and is not in harvest/")

    def test_licence_data_and_attribution_name_each_under_odbl(self):
        for rel, heading in (("LICENSE-DATA", "## Circuit geometry"),
                             ("ATTRIBUTION.md", "### OpenStreetMap")):
            body = self.section(rel, heading)
            self.assertIn("ODbL 1.0", body, f"{rel}'s {heading!r} names no ODbL 1.0")
            for named in OSM_HARVEST:
                self.assertIn(named, body,
                              f"{rel}'s {heading!r} section does not name {named} as "
                              "ODbL, so harvest/'s CC BY-SA 4.0 reads as covering it")

    def test_no_line_says_nothing_else_derives_from_openstreetmap(self):
        text = " ".join(read("ATTRIBUTION.md").split())
        self.assertNotIn("else in the project derives from OpenStreetMap", text,
                         "ATTRIBUTION.md says nothing else in the project derives from "
                         "OpenStreetMap, and three harvest/ files do")


class NoLineOpensOnAFigureSpan(unittest.TestCase):
    """A figure span never starts a line of prose (CR-87).

    CommonMark reads a line opening with `<!--` as an HTML block of type 2,
    one that may interrupt a paragraph and ends on the line holding `-->`, so
    a line starting `<!-- fig:name -->87 KB<!-- /fig --> of which` is cut out
    of its sentence: the paragraph before it ends, the line renders as raw
    HTML with no Markdown read inside it, and the rest of the sentence starts
    a new paragraph. GitHub's renderer follows the same rule. A list item's
    continuation line is the same case, and so is a paragraph's first line,
    which has no line above to take a word from and is reworded instead.

    A span standing alone on its line, its value beginning on the next, is
    the other form and is allowed: `id_keys` and `open_centrelines` are whole
    tables, and the comment ending its own line is what lets the table under
    it render as one.
    """

    # The closing `<!-- /fig -->` opens an HTML block just as the opening
    # comment does, so a line starting on it with text after is the same fault.
    LEAD = re.compile(r"^[ \t>]*(?:(?:[-*+]|\d+[.)])[ \t]+)?<!-- (?:fig:[a-z0-9_]+|/fig) -->(?![ \t]*$)")
    # A fence closes only on a run of its own character at least as long.
    FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")

    def documents(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "readme_figures", os.path.join(ROOT, "tools", "readme_figures.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.DOCUMENTS, module.SPAN

    def test_no_document_line_opens_on_a_span(self):
        documents, span = self.documents()
        self.assertTrue(documents, "readme_figures.DOCUMENTS is empty, so this checks nothing")
        found = []
        for path in documents:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            # A document with no spans would pass for the wrong reason.
            self.assertTrue(span.search(text), f"{os.path.relpath(path, ROOT)} holds no figure span")
            fence = None
            for number, line in enumerate(text.splitlines(), 1):
                m = self.FENCE.match(line)
                if fence is None and m:
                    fence = m.group(1)
                elif fence is not None:
                    if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
                            and not line.strip()[len(m.group(1)):].strip():
                        fence = None
                elif self.LEAD.match(line):
                    found.append(f"{os.path.relpath(path, ROOT)}:{number}")
        self.assertEqual(found, [], "a line opens on a figure span, which CommonMark reads as "
                                    "an HTML block that cuts the line out of its paragraph. "
                                    "Move the last word of the line above onto it, or reword "
                                    "a paragraph's first line so it does not open on a figure")
