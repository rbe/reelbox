---
id: H-2026-12-31-media-parts
title: The Downloaded page reaches every file
adrs: [ADR-2026-12-14-vyu]
skills: [r-plan, r-record, r-develop, r-python, r-node, r-review, r-security, r-privacy, r-ux-ui-design, r-api-design, r-observability, r-performance]
roadmap: []
proposals: []
---

# The Downloaded page reaches every file

## Plan

Downloaded and Transcripts reach every file, because `GET /media` answers in parts.

- size: normal, a public interface changes.
- boundary: `server/library.py` owns the parts.

## Develop

The pages load 500 files at a time.

- Decided: a search reads the newest 2000 files. If wrong: an older transcript is not found.
- Decided: `GET /timeline` reads every file. If wrong: a day answers more items.

## Review

`make gates` passed.

- security: query values have bounds.
- privacy: no new log.
- ux-ui-design: focus ring fixed.
- api-design: empty values answer 400.
- observability: a failed part shows its error.
- performance: 21000 files, 0.3 s for each part.
- plan: proven: every file is reached, `test_every_file_of_a_large_folder_is_in_one_of_the_parts`.
- Left alone: a file that goes while an older one comes can hide one file until a reload.
- regression: `test_every_file_of_a_large_folder_is_in_one_of_the_parts` failed on the old code.
