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
SDLC_CI = setup build editorconfig format lint test integration coverage report

# ./reelbox runs reelbox:local, so make build tags that name.
CI_IMAGE = reelbox:local
# make build CHANNEL=nightly builds the newest yt-dlp.
# make build ARGS="--build-arg YT_DLP_VERSION=..." builds another pin.
CHANNEL ?= stable
IMAGE_BUILD_ARGS = --build-arg YT_DLP_CHANNEL=$(CHANNEL) $(ARGS)
YT_DLP_VERSION := $(shell sed -n 's/^ARG YT_DLP_VERSION=//p' Containerfile)

# make install copies server/reelbox. Unset, the binary is ~/.local/bin/reelbox.
PREFIX ?= $(HOME)/.local

# The tests import yt-dlp. make setup installs the yt-dlp pin of the
# Containerfile and coverage into pydeps/. The tests run in Podman with
# pydeps/ on the path. The shell tests need bash, make, and git, so they
# run in SHELL_TEST_IMAGE.
PYDEPS = pydeps
UNIT_TESTS = $(wildcard tests/test_*.py tests/*/test_*.py)
SHELL_TESTS = tests/test_reelbox.sh tests/test_move_instagram_lists.sh tests/test_pipeline.sh
SHELL_TEST_IMAGE ?= docker.io/library/python:3.13
PYTHON_TEST = podman run --rm $(PYTHON_USERNS) --user $(PYTHON_UID):$(PYTHON_GID) \
	-e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/work/$(PYDEPS):/work \
	-v "$(CURDIR)":/work:Z -w /work \
	$(PYTHON_IMAGE) python3
SHELL_TEST = podman run --rm $(PYTHON_USERNS) --user $(PYTHON_UID):$(PYTHON_GID) \
	-e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/work/$(PYDEPS) \
	-v "$(CURDIR)":/work:Z -w /work \
	$(SHELL_TEST_IMAGE) sh -c 'git config --global --add safe.directory /work && exec bash "$$0"'

SETUP_CMD = @$(call SDLC_LOG,setup,_setup)
BUILD_CMD = true && $(MAKE) --no-print-directory image-ci
TEST_CMD = @$(call SDLC_LOG,test,_test)
INTEGRATION_CMD = true
RUFF_EXCLUDES = --exclude .claude --exclude apm_modules --exclude build --exclude docs --exclude .git --exclude .venv --exclude $(PYDEPS) --exclude client
FORMAT_CMD = podman run --rm -v "$(CURDIR)":/io:Z -w /io $(RUFF_IMAGE) format --check $(RUFF_EXCLUDES)
FORMAT_FIX_CMD = podman run --rm -v "$(CURDIR)":/io:Z -w /io $(RUFF_IMAGE) format $(RUFF_EXCLUDES)
LINT_CMD = podman run --rm -v "$(CURDIR)":/io:Z -w /io $(RUFF_IMAGE) check $(RUFF_EXCLUDES)
TEST_CHANGED_CMD = $(PYTHON_TEST) .claude/skills/r-project-report/scripts/changed_tests.py
COVERAGE_CMD = set -eu; \
	base=$$(git merge-base HEAD origin/$(DEFAULT_BRANCH) 2>/dev/null || git merge-base HEAD $(DEFAULT_BRANCH) 2>/dev/null || git rev-parse -q --verify HEAD 2>/dev/null || git hash-object -t tree /dev/null); \
	git add -N .; \
	git diff "$$base" > build/coverage/change.diff; \
	podman run --rm -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 $(PODMAN_NET_ARGS) -v "$(CURDIR)":/work:Z -w /work $(PYTHON_IMAGE) sh -c 'set -eu; pip install --disable-pip-version-check --root-user-action=ignore -q --target /tmp/py "coverage==$(COVERAGE_VERSION)"; PYTHONPATH=/tmp/py:/work/$(PYDEPS):/work python3 .claude/skills/r-project-report/scripts/cover_tests.py $(UNIT_TESTS)'; \
	REPORT=build/coverage/coverage.xml $(DIFF_COVER)

include .claude/skills/r-github-pipeline/sdlc.mk

# Project targets.

.PHONY: _setup _test install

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
	if [ -L "$$prefix/bin/reelbox" ]; then \
		echo "install left a symlink at $$prefix/bin/reelbox" >&2; \
		exit 1; \
	fi; \
	printf '%s\n' "$$prefix/bin/reelbox"

# The yt-dlp pin of the Containerfile and coverage, into pydeps/.
_setup:
	@set -eu; \
	if [ -z "$(YT_DLP_VERSION)" ]; then \
		echo "Containerfile is missing ARG YT_DLP_VERSION." >&2; \
		exit 1; \
	fi; \
	mkdir -p "$(PYDEPS)" build/summaries; \
	podman run --rm $(PYTHON_USERNS) --user $(PYTHON_UID):$(PYTHON_GID) -e HOME=/tmp $(PODMAN_NET_ARGS) \
		-v "$(CURDIR)":/work:Z -w /work $(PYTHON_IMAGE) \
		pip install --disable-pip-version-check --root-user-action=ignore --target "$(PYDEPS)" --upgrade \
		"yt-dlp==$(YT_DLP_VERSION)" "coverage==$(COVERAGE_VERSION)"; \
	printf '%s\n' "$(YT_DLP_VERSION)" > "$(PYDEPS)/installed.stamp"; \
	printf '# setup\n\n%s. yt-dlp %s.\n' "$(PYTHON_IMAGE)" "$(YT_DLP_VERSION)" > build/summaries/setup.md

# Unittest under coverage, then the shell tests. A failed command does
# not stop the others, so every log exists. The target then fails.
_test:
	@if [ ! -f "$(PYDEPS)/installed.stamp" ] || ! grep -qxF "$(YT_DLP_VERSION)" "$(PYDEPS)/installed.stamp"; then \
		$(THIS_MAKE) --no-print-directory _setup; \
	fi
	@mkdir -p build/test-results build/coverage build/summaries
	@status=0; \
	$(PYTHON_TEST) -m coverage run --data-file=build/coverage/coverage.data --omit="*/$(PYDEPS)/*,*/tests/*" -m unittest -v $(UNIT_TESTS) > build/test-results/unittest.txt 2>&1 || status=$$?; \
	cat build/test-results/unittest.txt; \
	$(PYTHON_TEST) -m coverage report --data-file=build/coverage/coverage.data > build/coverage/coverage.txt 2>&1 || status=$$?; \
	cat build/coverage/coverage.txt; \
	rm -f build/coverage/coverage.data; \
	for script in $(SHELL_TESTS); do \
		name=$$(basename "$$script" .sh); \
		$(SHELL_TEST) "$$script" > "build/test-results/$$name.txt" 2>&1 || status=$$?; \
		cat "build/test-results/$$name.txt"; \
	done; \
	if [ "$$status" -eq 0 ]; then word=passed; else word=failed; fi; \
	printf '# test\n\nStatus: %s\n\nUnittest, coverage, and the shell tests.\n' "$$word" > build/summaries/test.md; \
	exit $$status

# One target for the Python tooling, every step through Podman:
# 1. .coveragerc from the r-python skill and .editorconfig from
#    project-setup, each one when missing
# 2. build/, __pycache__/, *.pyc, .ruff_cache/, and .venv/ in .gitignore,
#    each line when missing
# 3. make format-fix, so make format passes from the first commit
# Ruff and diff-cover are container images, so nothing is installed.
# A file already in the project stays as it is.
.PHONY: python-tooling
python-tooling: ## Set up .coveragerc, EditorConfig, and .gitignore, then format
	@set -eu; \
	if [ ! -f .coveragerc ]; then cp .claude/skills/r-python/templates/coveragerc .coveragerc; fi; \
	if [ ! -f .editorconfig ]; then cp .claude/skills/r-project-setup/templates/editorconfig .editorconfig; fi; \
	touch .gitignore; \
	for line in build/ __pycache__/ '*.pyc' .ruff_cache/ .venv/; do \
	  if ! grep -qx "$$line" .gitignore; then printf '%s\n' "$$line" >> .gitignore; fi; \
	done; \
	$(MAKE) --no-print-directory format-fix
