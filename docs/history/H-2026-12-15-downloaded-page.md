---
id: H-2026-12-15-downloaded-page
title: Downloaded page, title search, and timeline route
status: closed
adrs: [ADR-2026-12-14-vyu]
skills: [r-develop, r-review, r-record, r-python, r-node, r-security, r-privacy, r-ux-ui-design, r-api-design, r-observability, r-performance]
roadmap: []
proposals: []
---

# Downloaded page, title search, and timeline route

## Plan

`r-plan` was not invoked: on 2026-12-15 the owner asked to see downloads and transcripts in OrgMe, to find a title, and to see a download in the OrgMe timeline.

## Develop

[ADR-2026-12-14-vyu](../adr/ADR-2026-12-14-vyu.md) changed: images in `GET /media`, `GET /media/file` with one range, title search, `GET /timeline`, page Downloaded. Version 1.2.0.

Temporary (until rbe/orgme-contract#43): `ui/` pins commit 42d1088 of rule 14. After tag `v0.6.0`, the pin moves to the tag.

## Review

`make gates TOOLS=host` passed: 197 unittest cases, shell tests, 24 Vitest tests, contract check. `make image` did not run: no Podman. security: token, listed kinds inside the downloads folder. privacy, observability: nothing new. api-design: 206, 416. ux-ui-design: German and English. performance: at most 2000 files per walk.

## Release

The merge of the branch `claude/project-thread-xvrr6z` into `main` ships this slice.
