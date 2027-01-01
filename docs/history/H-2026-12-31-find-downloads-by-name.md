---
id: H-2026-12-31-find-downloads-by-name
title: The Downloaded page shows creator and title, filters by type, and finds a file by name
status: open
adrs: [ADR-2026-12-14-vyu]
skills: [r-plan, r-record, r-develop, r-python, r-node, r-review]
roadmap: []
proposals: []
---

# The Downloaded page shows creator and title, filters by type, and finds a file by name

## Plan

The owner: "load only 25 videos, more on scroll event, filter by type, search by name, show creator name and video title". Out of scope: the transcript search.

- size: normal
- boundary: `GET /media` gets `q`, `creator`, and `unread`.

## Develop

- Decided: type is video, audio, or image. If wrong: another filter.
- Decided: titles stay in memory, because a file would copy captions. If wrong: a restart reads them again.
- Decided: Transcripts loads 100, because one answer reads 100 info files. If wrong: more presses.
- Decided: search, timeline, and export keep the file name title. If wrong: two titles.

## Review

- security: broken text answers no 500.
- privacy: titles stay in memory.
- ux-ui-design: read in Chromium at 1280 and 390 px.
- api-design: additions only.
- observability: no new log line.
- performance: 21,000 files: first part 0.5 s, later parts 0.05 s.
- plan: proven: owner request, evidence `tests/test_media_catalog.py`, `DownloadedPage.test.tsx`
- regression: none, a new function
