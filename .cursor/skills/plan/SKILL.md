---
name: plan
description: Grill a Reelbox change before editing. Use when the request is a new behavior, a bug, a feature, or an architecture choice, and the slice is not already pinned to a file or a failing test. Ask one question at a time.
---

# Plan

Ask one question, then wait. Ask only what the message left open. Stop when the slice is decided. A request that already names a file or a failing test is decided.

Questions this repo needs:

- Which surface: Instagram saved, one account's posts, a saved collection, YouTube saved, a single URL, or transcribe?
- Whose cookies, and which site is in the jar? Saved posts belong to the account that owns the cookies. Another account's saved feed is out of scope.
- What lands on disk, and does an existing folder name change (`saved videos`, `saved images`, `Post by` / `Posts by`, a collection folder)?
- Does the container contract change (entrypoint, plugin path, yt-dlp pin, ignore list)?
- Would this need a new workflow job? Reelbox keeps a job only when this repo has that output. The release skill owns the current job list.

Standing limits for a slice:

- A saved file is a personal copy of something that account can already open. Instagram's terms restrict automated collection. The saved command waits between requests. Do not plan a tight loop, another account's saved posts, or republishing.
- A wave is one pull-request-sized slice that still ships only the image. Open work is written in `docs/BUGS.md`, `docs/FEATURES.md`, and `docs/WAVES.md`. An empty ledger says so in one sentence.
- `AGENTS.md` is the standing contract. Do not copy it into this skill.
