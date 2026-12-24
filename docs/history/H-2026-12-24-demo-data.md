---
id: H-2026-12-24-demo-data
title: make demo-data writes invented downloads
status: closed
adrs: [ADR-2026-12-14-vyu]
skills: [r-plan, r-record, r-develop, r-python, r-review]
roadmap: []
proposals: []
---

# make demo-data writes invented downloads

## Plan

On 2026-12-24 the owner asked for a better test data setup for emailtodisk and OrgMe. OrgMe, reelbox, and emailtodisk share one invented test world. The other four subsystems start empty.

## Develop

python: the language skill. `tests/demo/demo_data.py` writes four downloads.. The media files are generated.

## Review

`make gates TOOLS=host` passed. In Podman, `make demo-data` ran. OrgMe listed the downloads and sent one to emailtodisk. security, privacy: no recording of a person, no real address. performance, ux-ui-design, api-design, observability: small files, no screen, no route, one line. Not run: image, pod, Mac.
