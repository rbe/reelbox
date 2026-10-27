# Developer setup and image build. Everyday commands stay on ./reelbox:
#   ./reelbox saved USERNAME
#   ./reelbox collections USERNAME
#   ./reelbox download URL
#   ./reelbox run
#   ./reelbox transcribe --force
#   ./reelbox check-cookies
#
#   make build
#   make build ARGS=--nightly
#   make setup
#   make test

.PHONY: build setup test

build:
	./reelbox build $(ARGS)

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
