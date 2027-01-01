---
id: H-2027-01-01-media-index
title: The Downloaded page opens at once from a SQLite index
status: open
adrs: [ADR-2026-12-14-vyu]
skills: [r-plan, r-record, r-develop, r-python, r-node, r-review]
roadmap: []
proposals: []
---

# The Downloaded page opens at once from a SQLite index

## Plan

The owner: "Opening the downloads page still takes lots of time", then "Build it with SQLite". Out of scope: `GET /search` and `GET /timeline`, which still read the folder.

- size: large, a new stored file.
- boundary: `GET /media` gets `updating`.

## Develop

- Decided: a page look is at most one in 30 seconds, because each checks every folder. If wrong: a new file shows later.
- Decided: an open page asks again by itself. If wrong: rows move while the owner reads.

## Review

- security: mode 0600, bound SQL values.
- privacy: the index holds titles and creators. Logs hold counts only.
- ux-ui-design: read in Chromium at 1280 and 390 px.
- api-design: one addition, `updating`.
- observability: one line for each look.
- performance: 21,000 files: an opening took 450 ms, now 5 to 60 ms. A walk of 45,000 file calls became 4,003.
- plan: proven: owner request, evidence `tests/test_media_catalog.py`, `DownloadedPage.test.tsx`
- regression: covered by `test_an_answer_does_not_wait_for_a_slow_folder`
