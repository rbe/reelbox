# Developer setup, image build, and the pipeline targets.
# Everyday downloads stay on ./reelbox.
#
#   make setup
#   make build
#   make build CHANNEL=nightly
#   make build IMAGE=reelbox:local ARGS="--build-arg YT_DLP_VERSION=2026.10.21"
#   make test
#   make report
#   make publish-container

# Image name and version are overridden by the workflow so a rename is one place.
IMAGE_NAME ?= ghcr.io/rbe/reelbox
VERSION ?= local
CHANNEL ?= stable
YT_DLP_VERSION := $(shell sed -n 's/^ARG YT_DLP_VERSION=//p' Containerfile)

PYDEPS := pydeps
REPORTS := reports
IMAGE_TAR := dist/image.tar
IMAGE_REF := dist/image-ref

.PHONY: setup build test report publish-container

# GitHub runners have Docker. A Mac uses Podman.
ENGINE_SH = if [ "$(CI)" = "true" ] && command -v docker >/dev/null 2>&1; then printf '%s\n' docker; elif command -v podman >/dev/null 2>&1; then printf '%s\n' podman; elif command -v docker >/dev/null 2>&1; then printf '%s\n' docker; else printf '\n'; fi

setup:
	@if [ "$$(uname -s)" = Darwin ]; then \
		if ! command -v podman >/dev/null 2>&1; then \
			echo "Podman is not installed. On macOS: brew install podman"; \
			exit 1; \
		fi; \
		if ! podman info >/dev/null 2>&1; then \
			podman machine inspect >/dev/null 2>&1 || podman machine init; \
			podman machine start; \
		fi; \
	fi
	@if [ -z "$(YT_DLP_VERSION)" ]; then \
		echo "Containerfile is missing ARG YT_DLP_VERSION."; \
		exit 1; \
	fi
	python3 -m pip install --disable-pip-version-check --target "$(PYDEPS)" --upgrade \
		"yt-dlp==$(YT_DLP_VERSION)" coverage
	printf '%s\n' "$(YT_DLP_VERSION)" > "$(PYDEPS)/installed.stamp"

build:
	@engine="$$( $(ENGINE_SH) )"; \
	if [ -z "$$engine" ]; then \
		echo "Podman or Docker is not installed."; \
		echo "On macOS:"; \
		echo "  brew install podman"; \
		echo "  podman machine init"; \
		echo "  podman machine start"; \
		exit 1; \
	fi; \
	if [ "$$engine" = podman ] && [ "$$(uname -s)" = Darwin ] && ! podman info >/dev/null 2>&1; then \
		echo "Podman is installed, but the machine is not running. Start it with: podman machine start"; \
		exit 1; \
	fi; \
	image="$${IMAGE:-}"; \
	if [ -z "$$image" ] && [ "$(CI)" = "true" ]; then \
		image="$(IMAGE_NAME):$(VERSION)"; \
	fi; \
	if [ -z "$$image" ] && [ -f .env ]; then \
		image=$$(awk -F= '$$1=="IMAGE" { val=substr($$0, index($$0, "=")+1); gsub(/^[ \t]+|[ \t]+$$/, "", val); gsub(/^["'\'']|["'\'']$$/, "", val); print val; exit }' .env); \
	fi; \
	if [ -z "$$image" ]; then image=reelbox:local; fi; \
	if [ "$$engine" = docker ]; then \
		docker build -f Containerfile -t "$$image" --build-arg "YT_DLP_CHANNEL=$(CHANNEL)" $(ARGS) .; \
	else \
		podman build -f Containerfile -t "$$image" --build-arg "YT_DLP_CHANNEL=$(CHANNEL)" $(ARGS) .; \
	fi; \
	if [ "$(CI)" = "true" ]; then \
		mkdir -p dist; \
		printf '%s\n' "$$image" > "$(IMAGE_REF)"; \
		if [ "$$engine" = docker ]; then \
			docker save -o "$(IMAGE_TAR)" "$$image"; \
		else \
			podman save -o "$(IMAGE_TAR)" "$$image"; \
		fi; \
	fi

test:
	@if [ ! -f "$(PYDEPS)/installed.stamp" ] || ! grep -qxF "$(YT_DLP_VERSION)" "$(PYDEPS)/installed.stamp"; then \
		$(MAKE) setup; \
	fi
	@mkdir -p "$(REPORTS)"
	@bash -c 'set -o pipefail; PYTHONPATH="$(CURDIR)/$(PYDEPS)" python3 -m coverage run --data-file="$(CURDIR)/$(REPORTS)/coverage.data" --omit="*/$(PYDEPS)/*,*/tests/*" -m unittest discover -s tests 2>&1 | tee "$(CURDIR)/$(REPORTS)/unittest.txt"'
	@PYTHONPATH="$(CURDIR)/$(PYDEPS)" python3 -m coverage xml -o "$(REPORTS)/coverage.xml" --data-file="$(REPORTS)/coverage.data"
	@bash -c 'set -o pipefail; PYTHONPATH="$(CURDIR)/$(PYDEPS)" python3 -m coverage report --data-file="$(CURDIR)/$(REPORTS)/coverage.data" | tee "$(CURDIR)/$(REPORTS)/coverage.txt"'
	@rm -f "$(REPORTS)/coverage.data"
	@bash -c 'set -o pipefail; bash tests/test_reelbox.sh 2>&1 | tee "$(CURDIR)/$(REPORTS)/test-reelbox.txt"'
	@bash -c 'set -o pipefail; bash tests/test_move_instagram_lists.sh 2>&1 | tee "$(CURDIR)/$(REPORTS)/test-move-instagram-lists.txt"'
	@bash -c 'set -o pipefail; bash tests/test_pipeline.sh 2>&1 | tee "$(CURDIR)/$(REPORTS)/test-pipeline.txt"'

report:
	@mkdir -p "$(REPORTS)"
	@files="$$(find "$(REPORTS)" -type f \( -name '*.txt' -o -name '*.xml' \) ! -name summary.txt)"; \
	if [ -z "$$files" ]; then \
		echo "No coverage report or test output to collect."; \
		exit 0; \
	fi; \
	printf '%s\n' "$$files" | sort > "$(REPORTS)/summary.txt"; \
	echo "Collected $$(wc -l < "$(REPORTS)/summary.txt") report files."

publish-container:
	@if [ ! -f "$(IMAGE_TAR)" ] || [ ! -f "$(IMAGE_REF)" ]; then \
		echo "Missing $(IMAGE_TAR) or $(IMAGE_REF)."; \
		echo "publish-container loads the image from the build job and does not build again."; \
		exit 1; \
	fi
	@engine="$$( $(ENGINE_SH) )"; \
	if [ -z "$$engine" ]; then \
		echo "Podman or Docker is not installed."; \
		exit 1; \
	fi; \
	image="$$(head -n 1 "$(IMAGE_REF)")"; \
	if [ "$$engine" = docker ]; then \
		docker load -i "$(IMAGE_TAR)"; \
		docker push "$$image"; \
	else \
		podman load -i "$(IMAGE_TAR)"; \
		podman push "$$image"; \
	fi
