---
id: H-2026-12-31-media-parts
title: The Downloaded page reaches every file
adrs: [ADR-2026-12-14-vyu]
skills: [r-plan, r-record, r-develop, r-python, r-node, r-review]
roadmap: []
proposals: []
---

# The Downloaded page reaches every file

## Plan

The pages Downloaded and Transcripts reach every file of the downloads folder, because `GET /media` answers the list in parts. Out of scope: a search over more than the newest 2000 files.

- size: normal, because the public interface of `GET /media` changes.
- boundary: `server/library.py` owns the list and its parts, and the pages only ask for the next part.

## Develop

`GET /media` takes `path`, `kind`, `offset`, and `limit`, and answers `total`. The pages load 500 files at a time. Downloaded loads the next part on scroll, and Transcripts loads it with a button. r-python and r-node were used.

- Decided: a search still reads the newest 2000 files, because it opens each transcript. If wrong: an older transcript is not found.
- Decided: `GET /timeline` now reads every file, because a day can be older than the newest 2000. If wrong: a day answers more items.

## Review

Not invoked yet.
