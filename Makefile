# Developer setup, image build, and the pipeline targets.
# Everyday downloads stay on ./reelbox.
#
#   make setup
#   make build
#   make build CHANNEL=nightly
#   make build IMAGE=reelbox:local ARGS="--build-arg YT_DLP_VERSION=2026.10.21"
#   make test
#   make report              write reports/report.txt from the collected logs
#   make publish-container   push MAJOR.MINOR.PATCH-<run> or the commit SHA, and latest
#   make cleanup-package-versions
#                            after that push, keep the published version and one former
#   make cleanup-actions-artifacts
#                            delete image and pydeps artifacts at least one hour old

# The image name is overridden by the workflow so a rename is one place.
# The published tag is the nearest vMAJOR.MINOR.PATCH tag plus GITHUB_RUN_NUMBER.
# With no such tag, the tag is the commit SHA. Publish does not invent a version.
IMAGE_NAME ?= ghcr.io/rbe/reelbox
VERSION ?= local
CHANNEL ?= stable
YT_DLP_VERSION := $(shell sed -n 's/^ARG YT_DLP_VERSION=//p' Containerfile)

PYDEPS := pydeps
REPORTS := reports
IMAGE_TAR := dist/image.tar
IMAGE_REF := dist/image-ref

.PHONY: setup build test report publish-container cleanup-package-versions cleanup-actions-artifacts

# GitHub runners have Docker. A Mac uses Podman.
ENGINE_SH = if [ "$(CI)" = "true" ] && command -v docker >/dev/null 2>&1; then printf '%s\n' docker; elif command -v podman >/dev/null 2>&1; then printf '%s\n' podman; elif command -v docker >/dev/null 2>&1; then printf '%s\n' docker; else printf '\n'; fi

setup:
	@if [ "$$(uname -s)" = Darwin ]; then \
		if ! command -v podman >/dev/null 2>&1; then \
			echo "Podman is not installed. ./reelbox runs the image with Podman."; \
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
	@printf '%s\n' "setup.python=$$(python3 --version 2>&1)"
	@printf '%s\n' "setup.yt_dlp_version=$(YT_DLP_VERSION)"
	@printf '%s\n' "setup.stamp=$$(cat "$(PYDEPS)/installed.stamp")"

build:
	@set -e; \
	engine="$$( $(ENGINE_SH) )"; \
	if [ -z "$$engine" ]; then \
		echo "Podman or Docker is not installed."; \
		echo "The published image is ghcr.io/rbe/reelbox. make build needs Podman or Docker."; \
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
		printf '%s\n' "build.archive_bytes=$$(wc -c < "$(IMAGE_TAR)" | tr -d '[:space:]')"; \
		if [ "$$engine" = docker ]; then \
			printf '%s\n' "build.image_id=$$(docker image inspect --format '{{.Id}}' "$$image" 2>/dev/null || true)"; \
		else \
			printf '%s\n' "build.image_id=$$(podman image inspect --format '{{.Id}}' "$$image" 2>/dev/null || true)"; \
		fi; \
	fi; \
	printf '%s\n' "build.image_name=$(IMAGE_NAME)"; \
	printf '%s\n' "build.version=$(VERSION)"; \
	printf '%s\n' "build.image_ref=$$image"; \
	printf '%s\n' "build.engine=$$engine"; \
	printf '%s\n' "build.channel=$(CHANNEL)"; \
	printf '%s\n' "build.yt_dlp_version=$(YT_DLP_VERSION)"

test:
	@if [ ! -f "$(PYDEPS)/installed.stamp" ] || ! grep -qxF "$(YT_DLP_VERSION)" "$(PYDEPS)/installed.stamp"; then \
		$(MAKE) setup; \
	fi
	@mkdir -p "$(REPORTS)"
	@status=0; \
	bash -c 'set -o pipefail; PYTHONPATH="$(CURDIR)/$(PYDEPS)" python3 -m coverage run --data-file="$(CURDIR)/$(REPORTS)/coverage.data" --omit="*/$(PYDEPS)/*,*/tests/*" -m unittest discover -s tests -v 2>&1 | tee "$(CURDIR)/$(REPORTS)/unittest.txt"' || status=$$?; \
	PYTHONPATH="$(CURDIR)/$(PYDEPS)" python3 -m coverage xml -o "$(REPORTS)/coverage.xml" --data-file="$(REPORTS)/coverage.data" || status=$$?; \
	bash -c 'set -o pipefail; PYTHONPATH="$(CURDIR)/$(PYDEPS)" python3 -m coverage report --data-file="$(CURDIR)/$(REPORTS)/coverage.data" | tee "$(CURDIR)/$(REPORTS)/coverage.txt"' || status=$$?; \
	rm -f "$(REPORTS)/coverage.data"; \
	bash -c 'set -o pipefail; bash tests/test_reelbox.sh 2>&1 | tee "$(CURDIR)/$(REPORTS)/test-reelbox.txt"' || status=$$?; \
	bash -c 'set -o pipefail; bash tests/test_move_instagram_lists.sh 2>&1 | tee "$(CURDIR)/$(REPORTS)/test-move-instagram-lists.txt"' || status=$$?; \
	bash -c 'set -o pipefail; bash tests/test_pipeline.sh 2>&1 | tee "$(CURDIR)/$(REPORTS)/test-pipeline.txt"' || status=$$?; \
	bash -c 'set -o pipefail; bash tests/test_report.sh 2>&1 | tee "$(CURDIR)/$(REPORTS)/test-report.txt"' || status=$$?; \
	exit $$status

report:
	@mkdir -p "$(REPORTS)"
	@bash scripts/collect-report.sh "$(REPORTS)"

publish-container:
	@if [ ! -f "$(IMAGE_TAR)" ] || [ ! -f "$(IMAGE_REF)" ]; then \
		echo "Missing $(IMAGE_TAR) or $(IMAGE_REF)."; \
		echo "publish-container loads the image from the build job and does not build again."; \
		exit 1; \
	fi
	@version_tag="$$(python3 scripts/publish_version.py)" || { \
		mkdir -p "$(REPORTS)"; \
		printf '%s\n' "image_name=$(IMAGE_NAME)" "result=failed" "reason=version" > "$(REPORTS)/publish.txt"; \
		exit 1; \
	}; \
	if printf '%s\n' "$$version_tag" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+-[1-9][0-9]*$$'; then \
		semver="$${version_tag%-*}"; \
		build_number="$${version_tag##*-}"; \
		git_tag="v$$semver"; \
	elif printf '%s\n' "$$version_tag" | grep -Eq '^[0-9a-f]{40}$$'; then \
		semver=""; \
		build_number=""; \
		git_tag=""; \
	else \
		echo "Refusing to publish '$$version_tag'."; \
		exit 1; \
	fi; \
	case "$$version_tag" in \
		latest|edge) \
			echo "Refusing to publish '$$version_tag'."; \
			exit 1 ;; \
	esac; \
	engine="$$( $(ENGINE_SH) )"; \
	if [ -z "$$engine" ]; then \
		echo "Podman or Docker is not installed."; \
		exit 1; \
	fi; \
	loaded="$$(head -n 1 "$(IMAGE_REF)")"; \
	dest_version="$(IMAGE_NAME):$$version_tag"; \
	dest_latest="$(IMAGE_NAME):latest"; \
	mkdir -p "$(REPORTS)"; \
	push_log="$$(mktemp)" || exit 1; \
	trap 'rm -f "$$push_log"' EXIT; \
	if [ "$$engine" = docker ]; then \
		docker load -i "$(IMAGE_TAR)" || exit $$?; \
		docker tag "$$loaded" "$$dest_version" || exit $$?; \
		docker tag "$$loaded" "$$dest_latest" || exit $$?; \
		docker push "$$dest_version" > "$$push_log" 2>&1 || { cat "$$push_log"; exit 1; }; \
		cat "$$push_log"; \
		docker push "$$dest_latest" || exit $$?; \
	else \
		podman load -i "$(IMAGE_TAR)" || exit $$?; \
		podman tag "$$loaded" "$$dest_version" || exit $$?; \
		podman tag "$$loaded" "$$dest_latest" || exit $$?; \
		podman push "$$dest_version" > "$$push_log" 2>&1 || { cat "$$push_log"; exit 1; }; \
		cat "$$push_log"; \
		podman push "$$dest_latest" || exit $$?; \
	fi; \
	digest="$$(grep -Eo 'sha256:[0-9a-f]{64}' "$$push_log" | tail -n 1)"; \
	{ \
		printf '%s\n' "image_name=$(IMAGE_NAME)"; \
		printf '%s\n' "image_ref=$$dest_version"; \
		printf '%s\n' "tag=$$version_tag"; \
		printf '%s\n' "also_tag=latest"; \
		if [ -n "$$git_tag" ]; then printf '%s\n' "git_tag=$$git_tag"; fi; \
		if [ -n "$$semver" ]; then printf '%s\n' "semver=$$semver"; fi; \
		if [ -n "$$build_number" ]; then printf '%s\n' "build=$$build_number"; fi; \
		printf '%s\n' "engine=$$engine"; \
		printf '%s\n' "result=pushed"; \
		if [ -n "$$digest" ]; then printf '%s\n' "digest=$$digest"; fi; \
	} > "$(REPORTS)/publish.txt"; \
	printf '%s\n' "publish.image_ref=$$dest_version"; \
	printf '%s\n' "publish.tag=$$version_tag"; \
	printf '%s\n' "publish.also_tag=latest"; \
	if [ -n "$$git_tag" ]; then printf '%s\n' "publish.git_tag=$$git_tag"; fi; \
	if [ -n "$$build_number" ]; then printf '%s\n' "publish.build=$$build_number"; fi; \
	printf '%s\n' "publish.result=pushed"; \
	if [ -n "$$digest" ]; then printf '%s\n' "publish.digest=$$digest"; fi

cleanup-package-versions:
	@python3 scripts/cleanup_package_versions.py

cleanup-actions-artifacts:
	@python3 scripts/cleanup_actions_artifacts.py
