# Reelbox image. The Makefile is the interface.
# .claude/skills/r-github-pipeline/sdlc.mk is the shared pipeline. It
# includes the Make contract of project-setup. help is the default goal.
# A laptop and CI run the same targets. Downloads stay on ./reelbox.
# Every tool runs in Podman. The host needs make, git, and Podman.

HELP_LEAD = Reelbox downloads video, audio, and images. The shippable output is the container image.

IMAGE ?= ghcr.io/rbe/reelbox
PACKAGE ?= rbe/reelbox
KEEP_VERSIONS ?= 2
PUBLISH_IMAGE = 1
SDLC_JOBS = setup build test publish-container

# ./reelbox runs localhost/reelbox:local, the LOCAL_IMAGE default of container.mk.
# make build CHANNEL=nightly builds the newest yt-dlp.
# make build ARGS="--build-arg YT_DLP_VERSION=..." builds another pin.
CHANNEL ?= stable
IMAGE_BUILD_ARGS = --build-arg YT_DLP_CHANNEL=$(CHANNEL) $(ARGS)
YT_DLP_VERSION := $(shell sed -n 's/^ARG YT_DLP_VERSION=//p' Containerfile)
# make yt-dlp-update-ci reads the newest stable release from YT_DLP_PYPI_URL
# and keeps one pull request on the branch YT_DLP_UPDATE_BRANCH.
YT_DLP_PYPI_URL ?= https://pypi.org/pypi/yt-dlp/json
YT_DLP_UPDATE_BRANCH ?= yt-dlp-update

# make install copies server/reelbox. Unset, the binary is ~/.local/bin/reelbox.
PREFIX ?= $(HOME)/.local

# The tests import yt-dlp. make setup installs the yt-dlp pin of the
# Containerfile and coverage into build/deps/, the Deps hand-over of the CI
# workflow. The tests run in Podman with build/deps/ on the path. The shell
# tests need bash, make, and git, so
# PYTHON_IMAGE is the full Python image, which has all three.
PYDEPS = build/deps
UNIT_TESTS = $(wildcard tests/test_*.py tests/*/test_*.py)
SHELL_TESTS = tests/test_reelbox.sh
PYTHON_IMAGE = docker.io/library/python:3.13
# PYTHON and PYTHON_RUN of r-project-setup run the tests and pip.
# PYTHONPATH holds build/deps/ first.
PYTHON_RUN_ARGS = -e HOME=/tmp -e PYTHONPATH=/work/$(PYDEPS):/work
PYTHON_TEST = $(PYTHON)
SHELL_TEST = $(PYTHON_RUN) sh -c 'git config --global --add safe.directory /work && exec bash "$$0"'
# Host mode (TOOLS=host of r-project-setup): the unit tests and the shell tests
# run from PATH, with build/deps/ on PYTHONPATH.
ifeq ($(value TOOLS),host)
PYTHON_TEST = env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$(CURDIR)/$(PYDEPS):$(CURDIR)" python3
SHELL_TEST = env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$(CURDIR)/$(PYDEPS)" bash
endif

# The UI package of OrgMe is in ui/ (docs/adr/ADR-2026-12-14-vyu.md). Node and
# npm run through $(NODE) of r-node, which is Podman with ui/ as the working
# directory. Prettier, ESLint, the TypeScript compiler, and Vitest come from
# ui/package.json. Its private git dependencies @rbe/orgme-contract and
# @rbe/orgme-ui are read with DEPS_TOKEN (deps-token.mk of r-project-setup),
# so the Node container runs as root and gets git and ca-certificates.
DEPS_REPOS = rbe/orgme-contract rbe/orgme-ui
NODE_WORKDIR = /work/ui
NODE_USER =
NODE_RUN_ARGS = $(DEPS_TOKEN_ENV)
NODE_GIT = apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends git ca-certificates >/dev/null && git config --global --add safe.directory /work
NPM_CI = $(NODE) sh -c '$(NODE_GIT) && $(DEPS_GIT_AUTH); npm ci'
# Host mode (TOOLS=host of r-project-setup): npm runs from PATH. The host has git.
ifeq ($(value TOOLS),host)
NPM_CI = $(NODE) npm ci
endif
# CI hands ui/node_modules from setup to the other jobs in build/deps/.
NODE_MODULES_TAR = $(PYDEPS)/node_modules.tar
NODE_DEPS = if [ ! -d ui/node_modules ]; then if [ -f $(NODE_MODULES_TAR) ]; then tar -xf $(NODE_MODULES_TAR) -C ui; else $(NPM_CI); fi; fi
# The check of @rbe/orgme-contract reads shared/openapi.json (contract rule 10).
CONTRACT_CHECK_CMD = $(NODE) npm exec -- orgme-contract-check ../shared/openapi.json
TYPECHECK_PROJECTS = tsconfig.json
UI_TEST = $(NODE_DEPS) && $(NODE) npm exec -- vitest run && $(CONTRACT_CHECK_CMD)

SETUP_CMD = @$(call SDLC_LOG,setup,_setup)
BUILD_CMD = true && $(MAKE) --no-print-directory image-ci
TEST_CMD = @$(call SDLC_LOG,test,_test)
INTEGRATION_CMD = true
RUFF_EXCLUDES = --exclude .claude --exclude apm_modules --exclude build --exclude docs --exclude .git --exclude .venv --exclude $(PYDEPS) --exclude client
FORMAT_CMD = $(RUFF) format --check $(RUFF_EXCLUDES) && $(NODE_DEPS) && $(NODE) npm exec -- prettier --check .
FORMAT_FIX_CMD = $(RUFF) format $(RUFF_EXCLUDES) && $(NODE_DEPS) && $(NODE) npm exec -- prettier --write .
LINT_CMD = $(RUFF) check $(RUFF_EXCLUDES) && $(NODE_DEPS) && $(NODE) npm exec -- eslint . && $(NODE_TYPECHECK)
TEST_CHANGED_CMD = $(PYTHON_TEST) .claude/skills/r-project-report/scripts/changed_tests.py
# make test already ran the unit tests through cover_tests.py. The coverage
# map is reused until a file under server/, tests/, or shared/ is newer.
COVER_TESTS = -c 'import runpy, sys; sys.path[:0] = ["$(PYDEPS)"]; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name="__main__")' .claude/skills/r-project-report/scripts/cover_tests.py $(UNIT_TESTS)
COVERAGE_CMD = set -eu; \
	if [ ! -s build/coverage/coverage.xml ] || [ ! -s build/coverage/covered.json ] || \
		[ -n "$$(find server tests shared Makefile .coveragerc -type f -newer build/coverage/coverage.xml 2>/dev/null)" ]; then \
		$(COVERAGE_PYTHON) $(COVER_TESTS); \
	fi; \
	REPORT=build/coverage/coverage.xml $(DIFF_COVER); \
	mv build/coverage/diff.md build/coverage/diff-python.md; \
	$(NODE_DEPS); \
	$(NODE) npm exec -- vitest run --coverage; \
	sed 's|^SF:|SF:ui/|' ui/coverage/lcov.info > build/coverage/lcov.info; \
	REPORT=build/coverage/lcov.info $(DIFF_COVER); \
	mv build/coverage/diff.md build/coverage/diff-ui.md; \
	cat build/coverage/diff-python.md build/coverage/diff-ui.md > build/coverage/diff.md

include .claude/skills/r-github-pipeline/sdlc.mk
include .claude/skills/r-python/python.mk
include .claude/skills/r-node/node.mk

# Project targets.

.PHONY: _setup _test install clean yt-dlp-update-ci contract-check

# make test runs the same check (docs/adr/ADR-2026-12-14-vyu.md).
contract-check: ## Check shared/openapi.json against the OrgMe subsystem contract
	@set -eu; $(NODE_DEPS); $(CONTRACT_CHECK_CMD)

# make all of container.mk runs these steps. reelbox has its own install,
# so the list names it: the default adds install only with INSTALL_LAUNCHER.
ALL_STEPS = clean setup build image install

clean: ## Remove build/, dist/, node_modules/, client/dist/, and ui/node_modules/. Downloads stay
	rm -rf build dist node_modules client/dist ui/node_modules ui/coverage

install: ## Copy reelbox to PREFIX/bin (default ~/.local/bin). The copy does not need this checkout
	@set -eu; \
	prefix="$(PREFIX)"; \
	first=$$(printf '%s' "$$prefix" | cut -c1); \
	rest=$$(printf '%s' "$$prefix" | cut -c2-); \
	if [ "$$first" = '~' ]; then \
		case "$$rest" in \
			"") prefix="$$HOME" ;; \
			/*) prefix="$$HOME$$rest" ;; \
		esac; \
	fi; \
	if [ -z "$$prefix" ] || [ "$$prefix" = / ]; then \
		echo "PREFIX must be a directory prefix, not empty or /." >&2; \
		exit 1; \
	fi; \
	mkdir -p "$$prefix/bin"; \
	rm -f "$$prefix/bin/reelbox"; \
	cp server/reelbox "$$prefix/bin/reelbox"; \
	chmod 755 "$$prefix/bin/reelbox"; \
	printf '%s\n' "$$prefix/bin/reelbox"

# The yt-dlp pin of the Containerfile and coverage, into build/deps/.
_setup:
	@set -eu; \
	if [ -z "$(YT_DLP_VERSION)" ]; then \
		echo "Containerfile is missing ARG YT_DLP_VERSION." >&2; \
		exit 1; \
	fi; \
	mkdir -p "$(PYDEPS)" build/summaries; \
	$(PYTHON) -m \
		pip install --disable-pip-version-check --root-user-action=ignore --target "$(PYDEPS)" --upgrade \
		"yt-dlp==$(YT_DLP_VERSION)" "coverage==$(COVERAGE_VERSION)"; \
	printf '%s\n' "$(YT_DLP_VERSION)" > "$(PYDEPS)/installed.stamp"; \
	$(NPM_CI); \
	if [ -n "$${CI:-}" ]; then tar -cf $(NODE_MODULES_TAR) -C ui node_modules; fi; \
	printf '# setup\n\n%s. yt-dlp %s.\n' "$(PYTHON_IMAGE)" "$(YT_DLP_VERSION)" > build/summaries/setup.md

# Unittest under coverage, then the shell tests. A failed command does
# not stop the others, so every log exists. The target then fails.
_test:
	@if [ ! -f "$(PYDEPS)/installed.stamp" ] || ! grep -qxF "$(YT_DLP_VERSION)" "$(PYDEPS)/installed.stamp"; then \
		$(THIS_MAKE) --no-print-directory _setup; \
	fi
	@mkdir -p build/test-results build/coverage build/summaries
	@status=0; \
	$(PYTHON_TEST) $(COVER_TESTS) > build/test-results/unittest.txt 2>&1 || status=$$?; \
	cat build/test-results/unittest.txt; \
	$(PYTHON_TEST) -m coverage report --omit="tests/*" > build/coverage/coverage.txt 2>&1 || status=$$?; \
	cat build/coverage/coverage.txt; \
	{ $(UI_TEST); } > build/test-results/ui.txt 2>&1 || status=$$?; \
	cat build/test-results/ui.txt; \
	for script in $(SHELL_TESTS); do \
		name=$$(basename "$$script" .sh); \
		$(SHELL_TEST) "$$script" > "build/test-results/$$name.txt" 2>&1 || status=$$?; \
		cat "build/test-results/$$name.txt"; \
	done; \
	if [ "$$status" -eq 0 ]; then word=passed; else word=failed; fi; \
	printf '# test\n\nStatus: %s\n\nUnittest, coverage, the UI tests, the contract check, and the shell tests.\n' "$$word" > build/summaries/test.md; \
	exit $$status

# The scheduled check of the yt-dlp pin. scripts/yt_dlp_release.py names the
# newest stable release. If it is newer than the pin of the Containerfile,
# the target pushes the branch YT_DLP_UPDATE_BRANCH with the new pin and
# opens a pull request, or updates the open one. It merges nothing.
# help-group: Delivery
yt-dlp-update-ci: ## Match CI: open or update the pull request that moves the yt-dlp pin to the newest stable release
	@set -eu; \
	def="$${SDLC_DEFAULT_BRANCH:-$(DEFAULT_BRANCH)}"; \
	current=$$(git rev-parse --abbrev-ref HEAD); \
	if [ "$$current" != "$$def" ]; then echo "yt-dlp-update-ci: the branch is '$$current'. The target runs on the default branch $$def only. Nothing changed."; exit 0; fi; \
	$(SDLC_GH_REPO); \
	$(THIS_MAKE) --no-print-directory gh-image; \
	latest=$$($(PYTHON) scripts/yt_dlp_release.py newest "$(YT_DLP_PYPI_URL)"); \
	if [ -z "$$latest" ]; then echo "yt-dlp-update-ci: the pin $(YT_DLP_VERSION) is the newest stable yt-dlp. Nothing changed."; exit 0; fi; \
	branch="$(YT_DLP_UPDATE_BRANCH)"; \
	title="Update yt-dlp to $$latest"; \
	row=$$($(GH) api "repos/$$repo/pulls?state=open&per_page=100" --jq "[.[] | select(.head.ref == \"$$branch\")] | .[0] | select(. != null) | [(.number | tostring), .title] | @tsv"); \
	number=$$(printf '%s' "$$row" | cut -f1); \
	if [ -n "$$row" ] && [ "$$(printf '%s' "$$row" | cut -f2)" = "$$title" ]; then echo "yt-dlp-update-ci: pull request $$number already moves the pin to $$latest. Nothing changed."; exit 0; fi; \
	git checkout -B "$$branch"; \
	before=$$($(PYTHON) scripts/yt_dlp_release.py bump "$$latest"); \
	git add -- Containerfile README.md; \
	git -c user.name='$(BOT_NAME)' -c user.email='$(BOT_EMAIL)' commit -q -m "$$title" -m "The pin YT_DLP_VERSION in the Containerfile moved from $$before to $$latest."; \
	git push --force origin "$$branch"; \
	body="The pin YT_DLP_VERSION in the Containerfile moved from $$before to $$latest, the newest stable release on PyPI (https://pypi.org/project/yt-dlp/$$latest/). make yt-dlp-update-ci opened this pull request. A human reads the yt-dlp release notes and merges it when the checks pass."; \
	if [ -n "$$number" ]; then \
	  $(GH) api -X PATCH "repos/$$repo/pulls/$$number" -f title="$$title" -f body="$$body" --jq .html_url; \
	else \
	  $(GH) api -X POST "repos/$$repo/pulls" -f title="$$title" -f head="$$branch" -f base="$$def" -f body="$$body" --jq .html_url; \
	fi; \
	if [ "$${SKILLS_TOKEN_SET:-}" = true ]; then \
	  echo "yt-dlp-update-ci: moved the pin from $$before to $$latest. The push with SKILLS_TOKEN starts CI on $$branch."; \
	else \
	  $(GH) api -X POST "repos/$$repo/actions/workflows/ci.yml/dispatches" -f ref="$$branch" -f 'inputs[job]=report'; \
	  echo "yt-dlp-update-ci: moved the pin from $$before to $$latest and started CI on $$branch."; \
	fi
