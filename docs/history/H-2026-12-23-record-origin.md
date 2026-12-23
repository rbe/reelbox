---
id: H-2026-12-23-record-origin
title: The export of a download names its web address, author, and day of publication
status: closed
adrs: [ADR-2026-12-14-vyu]
skills: [r-plan, r-record, r-develop, r-python, r-review]
roadmap: []
proposals: []
---

# The export of a download names its web address, author, and day of publication

## Plan

On 2026-12-23 the owner chose a better hand-over to rbe/emailtodisk: the transcript is reused, the source is kept, and no second record is made. Rule 15 of rbe/orgme-contract got the optional fields `origin` and `transcriptOf`.

## Develop

python: the language skill. `server/origin.py` reads the `.info.json` beside a download. `GET /export` answers `origin` and names the media file of each transcript. Version 1.6.0.

## Review

`make gates TOOLS=host` passed. security: only an `http` or `https` address without a user name leaves. privacy: no other field of `.info.json` leaves. api-design: both fields are optional. observability, performance, ux-ui-design: one small file per export, no log, no screen. The image build did not run.

## Release

The owner merges the pull request and sets the tag `v1.6.0`.
