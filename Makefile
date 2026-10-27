# Reelbox. Targets run ./reelbox. Extra words go in ARGS:
#   make build
#   make build ARGS=--nightly
#   make transcribe
#   make transcribe ARGS="--force"
#   make transcribe ARGS="--model medium --force"

.PHONY: help build doctor saved collections download run transcribe check-cookies test

help:
	./reelbox help

build:
	./reelbox build $(ARGS)

doctor:
	./reelbox doctor $(ARGS)

saved:
	./reelbox saved $(ARGS)

collections:
	./reelbox collections $(ARGS)

download:
	./reelbox download $(ARGS)

run:
	./reelbox run $(ARGS)

transcribe:
	./reelbox transcribe $(ARGS)

check-cookies:
	./reelbox check-cookies $(ARGS)

test:
	python3 -m unittest discover -s tests
	bash tests/test_reelbox.sh
