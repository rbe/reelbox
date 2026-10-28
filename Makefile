# Developer setup and image build. Everyday commands stay on ./reelbox:
#   ./reelbox instagram-saved USERNAME [collection]
#   ./reelbox instagram-account USERNAME
#   ./reelbox instagram-collections USERNAME
#   ./reelbox youtube-saved [playlist]
#   ./reelbox youtube-account CHANNEL
#   ./reelbox download URL
#   ./reelbox run
#   ./reelbox transcribe --force
#   ./reelbox instagram-check-cookies
#
#   make build
#   make build CHANNEL=nightly
#   make build IMAGE=reelbox:local ARGS="--build-arg YT_DLP_VERSION=2026.10.21"
#   make setup
#   make test

CHANNEL ?= stable

.PHONY: build setup test

build:
	@if ! command -v podman >/dev/null 2>&1; then \
		echo "Podman is not installed."; \
		echo "On macOS:"; \
		echo "  brew install podman"; \
		echo "  podman machine init"; \
		echo "  podman machine start"; \
		exit 1; \
	fi
	@if [ "$$(uname -s)" = Darwin ] && ! podman info >/dev/null 2>&1; then \
		echo "Podman is installed, but the machine is not running. Start it with: podman machine start"; \
		exit 1; \
	fi
	@image="$${IMAGE:-}"; \
	if [ -z "$$image" ] && [ -f .env ]; then \
		image=$$(awk -F= '$$1=="IMAGE" { val=substr($$0, index($$0, "=")+1); gsub(/^[ \t]+|[ \t]+$$/, "", val); gsub(/^["'\'']|["'\'']$$/, "", val); print val; exit }' .env); \
	fi; \
	if [ -z "$$image" ]; then image=reelbox:local; fi; \
	podman build -f Containerfile -t "$$image" --build-arg "YT_DLP_CHANNEL=$(CHANNEL)" $(ARGS) .

setup:
	@if ! command -v podman >/dev/null 2>&1; then \
		echo "Podman is not installed. On macOS: brew install podman"; \
		exit 1; \
	fi
	@if [ "$$(uname -s)" = Darwin ]; then \
		if ! podman info >/dev/null 2>&1; then \
			podman machine inspect >/dev/null 2>&1 || podman machine init; \
			podman machine start; \
		fi; \
	fi
	@$(MAKE) build

test:
	python3 -m unittest discover -s tests
	bash tests/test_reelbox.sh
	bash tests/test_move_instagram_lists.sh
