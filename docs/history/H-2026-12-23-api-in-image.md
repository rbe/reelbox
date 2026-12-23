---
id: H-2026-12-23-api-in-image
title: Run the HTTP API from the container image
status: closed
adrs: [ADR-0001, ADR-0004, ADR-2026-12-13-43x, ADR-2026-12-14-vyu, ADR-2026-12-23-8ka]
skills: [r-plan, r-develop, r-review, r-record, r-python, r-shell, r-security, r-privacy, r-api-design, r-observability, r-performance]
roadmap: []
proposals: []
---

# Run the HTTP API from the container image

## Plan

The owner gave the specification on 23 December 2026. Every route can run in the container. Boundary: only `server/reelbox` decides how a command starts.

## Develop

[ADR-2026-12-23-8ka](../adr/ADR-2026-12-23-8ka.md) is new. `make run` and `make stop` exist. `make integration` calls the ten routes in a test pod. The port divergence is gone.

## Review

`make gates` passed. The review and the checks for security, privacy, and observability found 10 points, all fixed or stated in the ADR. Examples: the config was writable, `make run` hid a start error. API: no contract change. Performance: no claim. UX: no screen. Not run: macOS, real accounts, a real transcript.

## Release

The merge of the branch `feature/project-thread-ivnd6q` into `main` ships this slice.
