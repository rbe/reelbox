# The Python coverage recipe and the target python-tooling. A project
# includes this file after project.mk or sdlc.mk, from the installed
# skill, and does not keep a copy of the target in its Makefile.
#
#     include .claude/skills/r-project-setup/project.mk
#     include .claude/skills/r-python/python.mk
#
# Python runs through $(PYTHON), which is Podman on this machine, from
# podman-python.mk of r-project-setup. UNIT_TESTS of the project names the
# test files of PYTHON_COVERAGE.
#
# A new project, or a project with no .coveragerc yet, runs
#   make python-tooling
# once. A file already in the project stays as it is.
#
# GNU Make 3.81. See project.mk for the rules of a recipe.

ifndef PYTHON_MK
PYTHON_MK := 1

# The recipes for the unittest files of UNIT_TESTS: PYTHON_TEST for
# TEST_CMD, and PYTHON_COVERAGE for COVERAGE_CMD. PYTHON_TEST_RUN writes the
# Cobertura file and the coverage map. make coverage uses the run of
# make test again, when no file changed (COVERED_ONCE of contract.mk in
# r-project-setup). A project that runs pytest sets PYTHON_TEST_RUN as
# references/makefile.md of this skill says.
PYTHON_TEST_RUN ?= $(COVERAGE_PYTHON) .claude/skills/r-project-report/scripts/cover_tests.py $(UNIT_TESTS)
PYTHON_TEST ?= $(call COVERED_RUN,build/coverage/coverage.xml,$(PYTHON_TEST_RUN))
PYTHON_COVERAGE ?= set -eu; \
	$(call COVERED_ONCE,build/coverage/coverage.xml,$(PYTHON_TEST_RUN)); \
	REPORT=build/coverage/coverage.xml $(DIFF_COVER)

.PHONY: python-tooling

# One target for the Python tooling, every step through Podman:
# 1. .coveragerc from the r-python skill and .editorconfig from
#    r-project-setup, each one when missing
# 2. build/, __pycache__/, *.pyc, .ruff_cache/, and .venv/ in .gitignore,
#    each line when missing
# 3. make format-fix, so make format passes from the first commit
# Ruff and diff-cover are container images, so nothing is installed.
# A file already in the project stays as it is.
# help-group: Tools
python-tooling: ## Set up .coveragerc, EditorConfig, and .gitignore, then format
	@set -eu; \
	if [ ! -f .coveragerc ]; then cp .claude/skills/r-python/templates/coveragerc .coveragerc; fi; \
	if [ ! -f .editorconfig ]; then cp .claude/skills/r-project-setup/templates/editorconfig .editorconfig; fi; \
	touch .gitignore; \
	for line in build/ __pycache__/ '*.pyc' .ruff_cache/ .venv/; do \
	  if ! grep -qx "$$line" .gitignore; then printf '%s\n' "$$line" >> .gitignore; fi; \
	done; \
	$(MAKE) --no-print-directory format-fix

# help is the default goal. This fragment does not take it.
.DEFAULT_GOAL := help

endif
