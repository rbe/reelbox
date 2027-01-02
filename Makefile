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

# ./reelbox runs localhost/reelbox:local, the LOCAL_IMAGE default of container.mk.
# make build CHANNEL=nightly builds the newest yt-dlp.
# make build ARGS="--build-arg YT_DLP_VERSION=..." builds another pin.
# The pin of the stable channel stands in YT_DLP_REQUIREMENTS, which
# Dependabot changes.
CHANNEL ?= stable
IMAGE_BUILD_ARGS = --build-arg YT_DLP_CHANNEL=$(CHANNEL) $(ARGS)
YT_DLP_REQUIREMENTS = server/image/requirements.txt
YT_DLP_VERSION := $(shell sed -n 's/^yt-dlp\[[^]]*\]==//p' $(YT_DLP_REQUIREMENTS))

# make run serves the HTTP API from the image on https://127.0.0.1:8450
# (docs/adr/ADR-2026-12-23-8ka.md). PORT is the port in the container.
# ./reelbox api-run-args prints the mounts and the settings of the API container,
# quoted for the shell. RUN_PREPARE makes them the arguments "$@" of the recipe.
# API_CHECK stops the target when a setting, the token file, or the certificate
# is wrong, before the recipe replaces a running API.
RUN_IMAGE = 1
HOST_PORT = 8450
PORT = 8080
API_CHECK = podman run --rm --quiet "$$@" -w /opt/reelbox --entrypoint python3 "$(LOCAL_IMAGE)" -m server --check
RUN_PREPARE = api_args=$$($(API_ENV) ./reelbox api-run-args); eval "set -- $$api_args"; $(API_CHECK); $(LOGIN_PREPARE)
RUN_ARGS = $(LOGIN_ARGS) "$$@"

# With the image of the login service rbe/orgme-login, make run also starts that
# service, prints its sign-in link, and mounts the client folder of reelbox
# (docs/adr/ADR-2026-12-23-8ka.md). LOGIN_PREPARE sets the shell variable
# login_client, which LOGIN_ARGS reads in the same recipe.
LOGIN_IMAGE ?= localhost/orgme-login:local
LOGIN_STATE_DIR ?= $${XDG_STATE_HOME:-$$HOME/.local/state}/orgme-login
LOGIN_SERVICE = LOGIN_IMAGE="$(LOGIN_IMAGE)" LOGIN_STATE_DIR="$(LOGIN_STATE_DIR)" sh scripts/login-service.sh reelbox
LOGIN_PREPARE = login_client=$$($(LOGIN_SERVICE) "$(HOST_PORT)" 8450) || exit 1
LOGIN_ARGS = $${login_client:+-e ORGME_LOGIN_CLIENT_DIR=/login-client -v "$$login_client:/login-client:ro,z"}

# make integration calls each command route against the running container.
# API_ENV gives that container a home of its own, so a test never reads the jars
# or the downloads of the owner. The proxy is a stub in the test, so no request
# leaves the pod.
POD_TEST_HOME = $(CURDIR)/build/pod-test/home
POD_TEST_IMAGE = $(PYTHON_IMAGE)
POD_TEST_ARGS = -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/work -e HOST_DOWNLOADS="$(POD_TEST_HOME)/downloads"
POD_TEST_CMD = python3 -m unittest -v tests/container/api_routes.py
_container-pod-test: API_ENV = sh tests/container/with_test_home.sh "$(POD_TEST_HOME)"
_container-pod-test: RUN_ARGS += -e https_proxy=http://127.0.0.1:9001
# The test calls the routes as a program, without a sign-in.
_container-pod-test: LOGIN_PREPARE = login_client=

# make install copies server/reelbox. Unset, the binary is ~/.local/bin/reelbox.
PREFIX ?= $(HOME)/.local

# The tests import yt-dlp. make setup installs the yt-dlp pin of
# YT_DLP_REQUIREMENTS and coverage into build/deps/, the Deps hand-over of the
# CI workflow. The tests run in Podman with build/deps/ on the path. The shell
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
# ui/package.json. NODE_SETUP and NODE_DEPS of r-node install its packages.
NODE_WORKDIR = /work/ui
# Vitest writes every test to this file, a path from ui/. The terminal shows only
# failed tests and the totals.
VITEST_REPORT = ../build/test-results/vitest.xml
# The check of @rbe/orgme-contract reads shared/openapi.json (contract rule 10).
CONTRACT_CHECK_CMD = $(NODE) npm exec -- orgme-contract-check ../shared/openapi.json
TYPECHECK_PROJECTS = tsconfig.json
UI_TEST = $(NODE_DEPS) && $(NODE) npm exec -- vitest run --coverage $(VITEST_ARGS) $(VITEST_COVERAGE_ARGS) && $(CONTRACT_CHECK_CMD)

SETUP_CMD = $(THIS_MAKE) --no-print-directory _setup
BUILD_CMD = true && $(MAKE) --no-print-directory image-ci
TEST_CMD = $(THIS_MAKE) --no-print-directory _test
INTEGRATION_CMD = true
RUFF_EXCLUDES = --exclude .claude --exclude apm_modules --exclude build --exclude docs --exclude .git --exclude .venv --exclude $(PYDEPS) --exclude client
FORMAT_CMD = $(RUFF) format --check $(RUFF_EXCLUDES) && $(NODE_DEPS) && $(NODE) npm exec -- prettier --check .
FORMAT_FIX_CMD = $(RUFF) format $(RUFF_EXCLUDES) && $(NODE_DEPS) && $(NODE) npm exec -- prettier --write .
LINT_CMD = $(RUFF) check $(RUFF_EXCLUDES) && $(NODE_DEPS) && $(NODE) npm exec -- eslint . && $(NODE_TYPECHECK)
TEST_CHANGED_CMD = $(PYTHON_TEST) .claude/skills/r-project-report/scripts/changed_tests.py
# make test already ran the unit tests through cover_tests.py, and the UI tests
# with coverage. The coverage map is reused until a file under server/, tests/,
# or shared/ is newer, and the UI report until a file of ui/ is newer.
COVER_TESTS = -c 'import runpy, sys; sys.path[:0] = ["$(PYDEPS)"]; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name="__main__")' .claude/skills/r-project-report/scripts/cover_tests.py $(UNIT_TESTS)
COVERAGE_CMD = set -eu; \
	if [ ! -s build/coverage/coverage.xml ] || [ ! -s build/coverage/covered.json ] || \
		[ -n "$$(find server tests shared Makefile .coveragerc -type f -newer build/coverage/coverage.xml 2>/dev/null)" ]; then \
		$(COVERAGE_PYTHON) $(COVER_TESTS); \
	fi; \
	if [ ! -s build/coverage/ui/lcov.info ] || \
		[ -n "$$(find ui/src ui/package.json ui/package-lock.json ui/vite.config.ts Makefile -type f -newer build/coverage/ui/lcov.info 2>/dev/null)" ]; then \
		$(NODE_DEPS); \
		$(NODE) npm exec -- vitest run --coverage $(VITEST_ARGS) $(VITEST_COVERAGE_ARGS); \
	fi; \
	$(DIFF_COVER_ALL)
# diff-cover reads both reports. The paths in the lcov file are relative to ui/.
COVERAGE_REPORTS = build/coverage/coverage.xml build/coverage/ui/lcov.info@ui

# After a push to the default branch passed, the CI job release-tag tags the
# version of this file, if it is higher than the newest v* tag.
TAG_VERSION_FILE = package.json

include .claude/skills/r-github-pipeline/sdlc.mk
include .claude/skills/r-python/python.mk
include .claude/skills/r-node/node.mk

# Project targets.

.PHONY: _setup _test _client-test install clean contract-check demo-data _demo-data sign-in

sign-in: ## Print a new sign-in link of the login service
	@client=$$($(LOGIN_SERVICE) 8450 8450) || exit 1; \
	if [ -z "$$client" ]; then echo "sign-in: the image $(LOGIN_IMAGE) is missing. Without it, reelbox needs no sign-in." >&2; exit 1; fi

# make test runs the same check (docs/adr/ADR-2026-12-14-vyu.md).
contract-check: ## Check shared/openapi.json against the OrgMe subsystem contract
	@set -eu; $(NODE_DEPS); $(CONTRACT_CHECK_CMD)

# make demo-data writes invented downloads into the demo folder DEMO_DIR
# (docs/adr/ADR-2026-12-14-vyu.md). make demo-data of rbe/orgme calls this
# target with its own DEMO_DIR. The folder is /demo in Podman and has its own path
# in host mode.
DEMO_DIR ?= build/demo
DEMO_PATH = $(abspath $(DEMO_DIR))
DEMO_TARGET = $(if $(filter host,$(value TOOLS)),$(DEMO_PATH),/demo)
_demo-data: PYTHON_RUN_ARGS += -v "$(DEMO_PATH)":/demo:Z
_demo-data:
	@mkdir -p "$(DEMO_PATH)"
	@$(PYTHON_TEST) -m tests.demo.demo_data "$(DEMO_TARGET)"

demo-data: ## Write invented downloads to DEMO_DIR (default build/demo), for a test without your own data
	@$(THIS_MAKE) --no-print-directory _demo-data

# make all of container.mk runs these steps. reelbox has its own install,
# so the list names it: the default adds install only with INSTALL_LAUNCHER.
ALL_STEPS = clean setup build image install

clean: ## Remove build/, dist/, node_modules/, client/dist/, client/node_modules/, and ui/node_modules/. Downloads stay
	rm -rf build dist node_modules client/dist client/node_modules ui/node_modules ui/coverage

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

# The yt-dlp pin of YT_DLP_REQUIREMENTS and coverage, into build/deps/.
_setup:
	@set -eu; \
	if [ -z "$(YT_DLP_VERSION)" ]; then \
		echo "$(YT_DLP_REQUIREMENTS) is missing the yt-dlp pin." >&2; \
		exit 1; \
	fi; \
	mkdir -p "$(PYDEPS)"; \
	$(PYTHON) -m \
		pip install --disable-pip-version-check --root-user-action=ignore --target "$(PYDEPS)" --upgrade \
		"yt-dlp==$(YT_DLP_VERSION)" "coverage==$(COVERAGE_VERSION)"; \
	printf '%s\n' "$(YT_DLP_VERSION)" > "$(PYDEPS)/installed.stamp"; \
	$(NODE_SETUP)

# The client tests come first, because they write shared/types.ts again, and
# make coverage repeats the unit tests when a file of shared/ is newer.
# Unittest under coverage, then the shell tests. A failed command does
# not stop the others, so every log exists. The target then fails.
_test:
	@if [ ! -f "$(PYDEPS)/installed.stamp" ] || ! grep -qxF "$(YT_DLP_VERSION)" "$(PYDEPS)/installed.stamp"; then \
		$(THIS_MAKE) --no-print-directory _setup; \
	fi
	@mkdir -p build/test-results build/coverage
	@status=0; \
	$(THIS_MAKE) --no-print-directory _client-test > build/test-results/client.txt 2>&1 || status=$$?; \
	cat build/test-results/client.txt; \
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
	exit $$status

# The tests of @rbe/reelbox-client in client/ (docs/adr/ADR-0004.md). They start
# python3 -m server, so they run in the full Node image, which has Python. The
# archive of setup holds the packages of ui/, so this target names another one.
_client-test: NODE_WORKDIR = /work/client
_client-test: NODE_IMAGE = $(NODE_DEPS_IMAGE)
_client-test: NODE_MODULES_TAR = build/deps/client_node_modules.tar
_client-test:
	@set -eu; $(NODE_DEPS); $(NODE) npm test
