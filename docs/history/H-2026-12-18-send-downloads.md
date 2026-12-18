---
id: H-2026-12-18-send-downloads
title: Export route and send button on the page Downloaded
status: closed
adrs: [ADR-2026-12-14-vyu]
skills: [r-develop, r-review, r-record, r-python, r-node, r-security, r-privacy, r-ux-ui-design, r-api-design, r-observability, r-performance]
roadmap: []
proposals: []
---

# Export route and send button on the page Downloaded

## Plan

`r-plan` was not invoked: on 2026-12-18 the owner chose a button on the page Downloaded that hands files to emailtodisk, for any two subsystems through rules 15 and 16 of rbe/orgme-contract.

## Develop

[ADR-2026-12-14-vyu](../adr/ADR-2026-12-14-vyu.md) changed: `GET /export`, transcripts on `GET /media/file`, health `export`, checkboxes and send buttons from the prop `sendTo`. Version 1.3.0.

Temporary (until rbe/orgme-contract#44): `ui/` pins commit 85d3c20 of rules 15 and 16. After tag `v0.7.0`, the pin moves to the tag.

## Review

`make gates TOOLS=host` passed: 200 unittest cases, shell tests, 28 Vitest tests, contract check. `make image` did not run: no Podman. security: token; the file route serves only a transcript beside a video or audio file. privacy: OrgMe sends only on the button. api-design: rule 15. ux-ui-design: German and English.

## Release
