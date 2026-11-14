# Reelbox image. The Makefile is the interface.
# sdlc.mk is the shared pipeline. help is the default goal.
# A laptop and CI run the same targets. Downloads stay on ./reelbox.

IMAGE_NAME ?= ghcr.io/rbe/reelbox
IMAGE ?= $(IMAGE_NAME)
PACKAGE ?= rbe/reelbox
KEEP_VERSIONS ?= 2
SDLC_JOBS ?= setup build test publish-container
SDLC_CI ?= setup build test report
HELP_LEAD ?= Reelbox downloads video, audio, and images. The shippable output is the container image.

# Host Python for the tests. Prefer 3.13, including the GitHub toolcache on
# ubuntu-26.04, where the default python3 is 3.14. A laptop without 3.13
# uses python3.
PYTHON ?= $(shell if command -v python3.13 >/dev/null 2>&1; then command -v python3.13; else tool=$$(find /opt/hostedtoolcache/Python -type f -path '*/3.13.*/bin/python3' 2>/dev/null | sort -V | tail -n 1); if [ -n "$$tool" ]; then printf '%s\n' "$$tool"; else command -v python3; fi; fi)

PYDEPS := pydeps
LOCAL_IMAGE ?= reelbox:local
IMAGE_TAR := build/image/reelbox-image.tar
CHANNEL ?= stable
YT_DLP_VERSION := $(shell sed -n 's/^ARG YT_DLP_VERSION=//p' Containerfile)

include sdlc.mk

# make version still refuses a missing tag and a nearer pre-release. Cleanup
# also accepts the commit SHA that publish-container records in that case.
# sdlc.mk still decides what to keep.
define SDLC_TAG
tag="$(PUBLISHED_TAG)"; \
if [ -z "$$tag" ] && [ -f build/publish-version.txt ]; then tag=$$(cat build/publish-version.txt); fi; \
if [ -z "$$tag" ]; then tag=$$($(THIS_MAKE) -s --no-print-directory version); fi; \
printf '%s\n' "$$tag" | grep -Eq '^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)-[1-9][0-9]*$$|^[0-9a-f]{40}$$' \
  || { echo "Publish tag '$$tag' is not MAJOR.MINOR.PATCH-run or a commit SHA. Refusing to delete." >&2; exit 1; }
endef

setup: ## Match CI: install the pinned yt-dlp and coverage for the tests
	@$(call SDLC_LOG,setup,_setup)

build: ## Match CI: build the image with Podman and save the image tar
	@$(call SDLC_LOG,build,_build)

test: ## Match CI: unit tests, coverage, and the shell checks
	@$(call SDLC_LOG,test,_test)

login: ## Match CI: log in to ghcr.io with REGISTRY_USER and REGISTRY_TOKEN
	@set -eu; \
	test -n "$${REGISTRY_USER:-}" || { echo "login needs REGISTRY_USER" >&2; exit 1; }; \
	test -n "$${REGISTRY_TOKEN:-}" || { echo "login needs REGISTRY_TOKEN" >&2; exit 1; }; \
	printf '%s\n' "$$REGISTRY_TOKEN" | podman login ghcr.io --username "$$REGISTRY_USER" --password-stdin

publish-container: ## Match CI: push the version or the commit SHA, and latest on the default branch. Run make login first
	@$(call SDLC_LOG,publish-container,_publish-container)

.PHONY: login publish-tag _setup _build _test _publish-container

_setup:
	@set -eu; \
	if [ -z "$(YT_DLP_VERSION)" ]; then \
		echo "Containerfile is missing ARG YT_DLP_VERSION." >&2; \
		exit 1; \
	fi; \
	if [ "$$(uname -s)" = Darwin ]; then \
		if ! command -v podman >/dev/null 2>&1; then \
			echo "Podman is not installed. ./reelbox runs the image with Podman." >&2; \
			exit 1; \
		fi; \
		if ! podman info >/dev/null 2>&1; then \
			podman machine inspect >/dev/null 2>&1 || podman machine init; \
			podman machine start; \
		fi; \
	fi; \
	"$(PYTHON)" -m pip install --disable-pip-version-check --target "$(PYDEPS)" --upgrade \
		"yt-dlp==$(YT_DLP_VERSION)" coverage; \
	printf '%s\n' "$(YT_DLP_VERSION)" > "$(PYDEPS)/installed.stamp"; \
	pyver=$$("$(PYTHON)" --version 2>&1); \
	printf '# setup\n\nPython %s. yt-dlp %s.\n' "$$pyver" "$(YT_DLP_VERSION)" > build/summaries/setup.md

_build:
	@set -eu; \
	if ! command -v podman >/dev/null 2>&1; then \
		echo "Podman is not installed." >&2; \
		echo "The published image is $(IMAGE). make build needs Podman." >&2; \
		exit 1; \
	fi; \
	if [ "$$(uname -s)" = Darwin ] && ! podman info >/dev/null 2>&1; then \
		echo "Podman is installed, but the machine is not running. Start it with: podman machine start" >&2; \
		exit 1; \
	fi; \
	podman build -f Containerfile -t "$(LOCAL_IMAGE)" --build-arg "YT_DLP_CHANNEL=$(CHANNEL)" $(ARGS) .; \
	mkdir -p build/image; \
	printf '%s\n' "$(LOCAL_IMAGE)" > build/image/image-ref; \
	podman save -o "$(IMAGE_TAR)" "$(LOCAL_IMAGE)"; \
	bytes=$$(wc -c < "$(IMAGE_TAR)" | tr -d '[:space:]'); \
	image_id=$$(podman image inspect --format '{{.Id}}' "$(LOCAL_IMAGE)" 2>/dev/null || true); \
	printf '# build\n\nImage: %s\nArchive: %s (%s bytes)\nId: %s\nChannel: %s\nyt-dlp: %s\n' \
		"$(LOCAL_IMAGE)" "$(IMAGE_TAR)" "$$bytes" "$$image_id" "$(CHANNEL)" "$(YT_DLP_VERSION)" \
		> build/summaries/build.md

_test:
	@if [ ! -f "$(PYDEPS)/installed.stamp" ] || ! grep -qxF "$(YT_DLP_VERSION)" "$(PYDEPS)/installed.stamp"; then \
		$(THIS_MAKE) --no-print-directory setup; \
	fi
	@mkdir -p build/test-results build/coverage
	@status=0; \
	bash -c 'set -o pipefail; PYTHONPATH="$(CURDIR)/$(PYDEPS)" "$(PYTHON)" -m coverage run --data-file="$(CURDIR)/build/coverage/coverage.data" --omit="*/$(PYDEPS)/*,*/tests/*" -m unittest discover -s tests -v 2>&1 | tee "$(CURDIR)/build/test-results/unittest.txt"' || status=$$?; \
	bash -c 'set -o pipefail; PYTHONPATH="$(CURDIR)/$(PYDEPS)" "$(PYTHON)" -m coverage xml -o "$(CURDIR)/build/coverage/coverage.xml" --data-file="$(CURDIR)/build/coverage/coverage.data"' || status=$$?; \
	bash -c 'set -o pipefail; PYTHONPATH="$(CURDIR)/$(PYDEPS)" "$(PYTHON)" -m coverage report --data-file="$(CURDIR)/build/coverage/coverage.data" | tee "$(CURDIR)/build/coverage/coverage.txt"' || status=$$?; \
	rm -f build/coverage/coverage.data; \
	bash -c 'set -o pipefail; bash tests/test_reelbox.sh 2>&1 | tee "$(CURDIR)/build/test-results/test-reelbox.txt"' || status=$$?; \
	bash -c 'set -o pipefail; bash tests/test_move_instagram_lists.sh 2>&1 | tee "$(CURDIR)/build/test-results/test-move-instagram-lists.txt"' || status=$$?; \
	bash -c 'set -o pipefail; bash tests/test_pipeline.sh 2>&1 | tee "$(CURDIR)/build/test-results/test-pipeline.txt"' || status=$$?; \
	bash -c 'set -o pipefail; bash tests/test_report.sh 2>&1 | tee "$(CURDIR)/build/test-results/test-report.txt"' || status=$$?; \
	if [ "$$status" -eq 0 ]; then word=passed; else word=failed; fi; \
	mkdir -p build/summaries; \
	printf '# test\n\nStatus: %s\n\nUnittest, coverage, and the shell checks.\n' "$$word" > build/summaries/test.md; \
	exit $$status

publish-tag: ## Print the tag publish-container pushes
	@set -eu; \
	err=$$(mktemp); \
	if version=$$($(THIS_MAKE) -s --no-print-directory version 2>"$$err"); then \
		rm -f "$$err"; \
		printf '%s\n' "$$version"; \
		exit 0; \
	fi; \
	shallow=$$(git rev-parse --is-shallow-repository 2>/dev/null || printf '%s' false); \
	described=$$(git describe --tags --abbrev=0 --match 'v[0-9]*' 2>/dev/null || true); \
	if [ "$$shallow" = true ] || [ -n "$$described" ]; then \
		cat "$$err" >&2; \
		rm -f "$$err"; \
		echo "No strict vMAJOR.MINOR.PATCH tag. Refusing to invent a version." >&2; \
		exit 1; \
	fi; \
	rm -f "$$err"; \
	version=$$(git rev-parse --verify HEAD); \
	printf '%s\n' "$$version" | grep -Eq '^[0-9a-f]{40}$$' || { \
		echo "HEAD is not a commit SHA. Refusing to invent a version." >&2; \
		exit 1; \
	}; \
	printf '%s\n' "$$version"

_publish-container:
	@set -eu; \
	mkdir -p build build/summaries; \
	archive="$(IMAGE_TAR)"; \
	ref_file=build/image/image-ref; \
	wrote=0; \
	finish() { \
		if [ "$$wrote" -eq 0 ]; then \
			printf '# publish-container\n\nStatus: failed\n\nThe push did not finish. Nothing was published.\n' > build/summaries/publish-container.md; \
		fi; \
	}; \
	trap finish EXIT; \
	if [ ! -f "$$archive" ] || [ ! -f "$$ref_file" ]; then \
		echo "Missing $$archive or $$ref_file." >&2; \
		echo "publish-container loads the image from the build job and does not build again." >&2; \
		exit 1; \
	fi; \
	err=$$(mktemp); \
	if tags=$$($(THIS_MAKE) -s --no-print-directory publish-tags 2>"$$err"); then \
		rm -f "$$err"; \
		version=$$(printf '%s\n' "$$tags" | head -n 1); \
	else \
		if ! version=$$($(THIS_MAKE) -s --no-print-directory publish-tag 2>"$$err"); then \
			cat "$$err" >&2; \
			rm -f "$$err"; \
			echo "No strict vMAJOR.MINOR.PATCH tag. Refusing to invent a version." >&2; \
			exit 1; \
		fi; \
		rm -f "$$err"; \
		printf '%s\n' "$$version" | grep -Eq '^[0-9a-f]{40}$$' || { \
			echo "Refusing to publish '$$version'." >&2; \
			exit 1; \
		}; \
		$(SDLC_ON_DEFAULT); \
		if [ "$$on_default" -eq 1 ]; then tags=$$(printf '%s\n%s\n' "$$version" latest); else tags=$$(printf '%s\n' "$$version"); fi; \
	fi; \
	printf '%s\n' "$$version" | grep -Eq '^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)-[1-9][0-9]*$$|^[0-9a-f]{40}$$' || { \
		echo "Refusing to publish '$$version'." >&2; \
		exit 1; \
	}; \
	if ! command -v podman >/dev/null 2>&1; then \
		echo "Podman is not installed." >&2; \
		exit 1; \
	fi; \
	loaded=$$(head -n 1 "$$ref_file"); \
	printf '%s\n' "$$version" > build/publish-version.txt; \
	podman load -i "$$archive"; \
	for tag in $$tags; do \
		podman tag "$$loaded" "$(IMAGE):$$tag"; \
		podman push "$(IMAGE):$$tag"; \
	done; \
	shown=$$(printf '%s\n' "$$tags" | sed 's/^/- /'); \
	printf '# publish-container\n\nStatus: pushed\nImage: %s\nTags:\n%s\n' "$(IMAGE)" "$$shown" > build/summaries/publish-container.md; \
	wrote=1
