# The whole workflow. `make` rebuilds, checks and exports.
PYTHON ?= python3
RUFF ?= $(shell command -v ruff >/dev/null 2>&1 && echo ruff || echo '$(PYTHON) -m ruff')

# QUIET=1 is for a reader who will not go through the output line by line —
# an agent running this after every edit, or a log nobody opens unless it is
# red. verify.py prints only failures and warnings and a count of what
# passed; the unit tests print their summary rather than every name; the
# build, the audit, the export and the query tool's smoke output go to a
# file that is shown only if that step fails. Every step still runs and the
# exit codes are unchanged: `make ci QUIET=1` is the same gate as `make ci`,
# in about forty lines instead of thirteen hundred. CI stays verbose; its log
# is the record.
QUIET ?= 0
QUIET_LOG ?= $(or $(TMPDIR),/tmp)/lapledger-make-quiet.log
ifeq ($(QUIET),1)
VERIFY_FLAGS = --quiet
TEST_FLAGS =
# $(call run,<command>): print the command, run it against the log, and show
# the log only if it failed.
run = @printf '%s\n' '$(1)'; $(1) > "$(QUIET_LOG)" 2>&1 || { cat "$(QUIET_LOG)"; exit 1; }
else
VERIFY_FLAGS =
TEST_FLAGS = -v
run = $(1)
endif

.PHONY: all build readme verify audit export release-due test lint clean check ci help loop

all: build readme verify export release-due   ## rebuild, regenerate the README figures, check, export and say whether a release is due (default)

build:                            ## rebuild f1.db from data/*.py
	$(call run,$(PYTHON) build.py)

# Last, so it is the lines still on screen when the build finishes. A
# REMINDER and never a gate: the tool exits 1 when a release is due and 2
# when it has no tag to compare against - which refresh.yml's alarm reads -
# and this target goes on through both, because whether a body of work is
# worth a release is a judgement and not a check (AF-39, AF-183). A status
# above 2 fails the target; a traceback exits 1 like a due release, so it
# prints and passes here, and tests/test_release_due.py in `make ci` is what
# holds the tool to working.
# Not in `make ci` - CI's checkout is shallow and has no tags, and a reminder
# addressed to nobody is noise in a log.
release-due:                      ## say whether a release is due: the last tag's f1.db against this one
	@$(PYTHON) tools/release_due.py; status=$$?; test $$status -le 2

# Every number README.md states about the current database is a span the
# tool rewrites from f1.db. It runs before verify because verify checks the
# result: a data change that moves a count would otherwise fail on a README
# nobody had touched. CI does not run this - it runs verify, so a stale README
# fails there, which is the point.
readme:                           ## regenerate the figures README.md states from f1.db
	$(PYTHON) tools/readme_figures.py --write

# --write-checks writes checks.txt, every check's result, which the site
# serves beside f1.db (AF-02). `make ci`, like CI, runs verify.py without it,
# and so fails when the committed checks.txt is not the list it produced.
verify:                           ## integrity and consistency checks on the data, written to checks.txt
	$(PYTHON) verify.py $(VERIFY_FLAGS) --write-checks

test:                             ## unit tests for the code (not the data)
	$(PYTHON) -m unittest discover -s tests $(TEST_FLAGS)

# What ci.yml's lint job runs. None of the three is a dependency of the
# build; install them yourself: `pipx install ruff==0.16.7` (or brew),
# `brew install actionlint`, and Biome comes down through npx. RUFF is the
# `ruff` on PATH, which is where pipx and brew put it, and `$(PYTHON) -m ruff`
# when there is none, for a pip install that never reached PATH; `make lint
# RUFF=...` names another. The rule sets, and every
# rule left out, are in ruff.toml and web/biome.jsonc with their reasons.
lint:                             ## Ruff, Biome and actionlint, as CI runs them
	$(RUFF) check
	cd web && npm run --silent lint
	actionlint

audit:                            ## structural health report
	$(call run,$(PYTHON) audit.py)

export:                           ## regenerate the JSON exports and the facts artefact
	$(call run,$(PYTHON) export_json.py --compat)
	$(call run,$(PYTHON) tools/facts_export.py)

check: build readme verify test   ## build, README figures, verify, unit tests (not what CI runs - see ci)

# What ci.yml's Python job actually does, in its order, including the two
# things `check` and `all` each leave out: the redistribution gate on the
# COMMITTED database before the rebuild, and the comparison of the committed
# artefacts against the fresh build. `check` does not export, so it leaves
# f1_compat.json stale and CI fails; this does not.
ci:                               ## exactly what ci.yml's Python job runs (QUIET=1 for the short form)
	$(PYTHON) verify.py --redistribution-only $(VERIFY_FLAGS)
	$(call run,$(PYTHON) build.py)
	$(PYTHON) -m unittest discover -s tests $(TEST_FLAGS)
	$(PYTHON) verify.py $(VERIFY_FLAGS)
	$(call run,$(PYTHON) audit.py)
	$(call run,$(PYTHON) export_json.py --compat)
	@test -s f1_database.json || { echo "the full export was not written"; exit 1; }
	$(call run,$(PYTHON) tools/facts_export.py)
	$(call run,$(PYTHON) tools/facts_export.py --out f1-facts.db.again)
	@cmp -s f1-facts.db f1-facts.db.again \
	  || { rm -f f1-facts.db.again; echo "the facts artefact is not byte-stable: two builds of it differ"; exit 1; }
	@rm -f f1-facts.db.again
	@git diff --quiet -- f1.db f1-geometry.db f1_compat.json README.md docs/COMMERCIAL-READINESS.md \
	  || { echo "the committed artefacts do not match a fresh build - stage or commit the rebuild (README.md's and docs/COMMERCIAL-READINESS.md's figures included):"; \
	       git diff --stat -- f1.db f1-geometry.db f1_compat.json README.md docs/COMMERCIAL-READINESS.md; exit 1; }
	$(call run,$(PYTHON) ./f1 champions 2020 2025)
	$(call run,$(PYTHON) ./f1 car mp4/4)
	$(call run,$(PYTHON) ./f1 circuit spa)
	$(call run,$(PYTHON) ./f1 gaps)
	@echo "ci: everything ci.yml's Python job runs passed on this interpreter, and the committed artefacts are current"

# The backlog loop, unattended, from any clone: one process per item of the
# agent command in LOOP_AGENT_CMD - by default the backlog-manager agent -
# under a supervisor that restarts it after a usage limit. Needs that
# command's program and a signed-in `gh` on PATH; a run with LOOP_AGENT_CMD
# set does not merge. supervise.py's docstring; docs/DECISIONS.md D-42, D-70.
loop:                             ## run the backlog loop unattended (ARGS="until-paused balanced")
	$(PYTHON) .claude/skills/backlog-loop/supervise.py $(ARGS)

clean:                            ## remove built artefacts (not the sources)
	rm -f f1.db f1_database.json f1_compat.json f1-facts.db f1-facts.db.again *.db.tmp
	find . -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true

help:
	@grep -E '^[a-z]+:.*?## .*$$' $(MAKEFILE_LIST) \
	  | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'
