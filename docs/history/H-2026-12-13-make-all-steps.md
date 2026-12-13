---
id: H-2026-12-13-make-all-steps
title: make all runs every step in reelbox
status: closed
adrs: []
skills: [r-develop, r-review, r-record]
roadmap: []
proposals: []
---

# make all runs every step in reelbox

## Plan

`r-plan` was not invoked. On 13 December 2026 the owner chose to fix this project for `make all` of RalfSkills, which runs `clean`, `setup`, `build`, `image`, and `install`.

## Develop

The Makefile has the new target `clean`, which removes `build/`, `dist/`, `node_modules/`, and `client/dist/`, and keeps `downloads/`. It sets `ALL_STEPS = clean setup build image install`, because reelbox has its own `install`. The target `all` comes with the next RalfSkills version.

## Review

`make gates` passed in a cloud session on 13 December 2026, with Podman.

## Release

The merge of the branch `claude/project-thread-udal7v` into `main` ships this slice.
