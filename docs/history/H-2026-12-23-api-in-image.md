---
id: H-2026-12-23-api-in-image
title: Run the HTTP API from the container image
status: started
adrs: [ADR-0001, ADR-0004, ADR-2026-12-13-43x, ADR-2026-12-14-vyu, ADR-2026-12-23-8ka]
skills: [r-plan, r-develop, r-review, r-record, r-python, r-shell, r-security, r-privacy, r-api-design, r-observability, r-performance]
roadmap: []
proposals: []
---

# Run the HTTP API from the container image

## Plan

The owner gave the specification on 23 December 2026: ten routes, jobs in the API container, port 8450. Every route can run there. Boundary: `server/reelbox` alone decides how a command starts; the API calls only that script.

## Develop

[ADR-2026-12-23-8ka](../adr/ADR-2026-12-23-8ka.md) is new. `make run` and `make stop` exist. `make integration` calls ten routes in a test pod. The divergence for the host port is gone.

## Review

`make gates` passed. An independent review and the checks for security, privacy, and observability found 10 points. All are fixed or stated in the ADR: the config was writable, `make run` hid a start error, the pod test could mount the owner's `.env`, a linked jar was missing. API: no contract change. Performance: no claim. UX: no screen. Not run: macOS, real accounts, a real transcript.

## Release

Not invoked yet.
