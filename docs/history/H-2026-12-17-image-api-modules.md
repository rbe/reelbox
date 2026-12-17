---
id: H-2026-12-17-image-api-modules
title: The image copies every module of the API
status: closed
adrs: [ADR-2026-12-14-vyu]
skills: [r-develop, r-review, r-record, r-python]
roadmap: []
proposals: []
---

# The image copies every module of the API

## Plan

`r-plan` was not invoked: on 2026-12-17 the owner reported that the container stops at start with `No module named 'server.media_range'`.

## Develop

`Containerfile` listed each file of `server/` by name and missed `server/media_range.py`, which commit 4f756ba added. It now copies `server/*.py` and imports `server.api` during the build. Version 1.2.1. `tests/test_image_files.py` checks that each module that `python -m server` imports is copied into `/opt/reelbox`.

## Review

`make gates TOOLS=host` passed: 199 unittest cases. `make image` did not run: no Podman. python: no new dependency.

## Release

The merge of the branch `claude/project-thread-kxcj6p` into `main` ships this slice.
