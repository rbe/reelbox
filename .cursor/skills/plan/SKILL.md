---
name: plan
description: Grill a Reelbox change before editing. Use when the request is a new behavior, a bug, a feature, or an architecture choice, and the slice is not already pinned to a file or a failing test. Ask one question at a time.
---

# Plan

Ask one question, then wait. Ask only what the message left open. Stop when the slice is decided. A request that already names a file or a failing test is decided.

Questions this repo needs:

- Which surface: Instagram saved, one account's posts, a saved collection, YouTube saved, a single URL, or transcribe?
- Whose cookies, and which site is in the jar? Instagram is `<data>/instagram/cookies.txt` and YouTube is `<data>/youtube/cookies.txt`, under `$XDG_DATA_HOME/reelbox` or `~/.local/share/reelbox`. A single `cookies.txt` in that directory or in `secrets/` is the fallback for both until it is split. Saved posts belong to the account that owns the Instagram jar. Another account's saved feed is out of scope.
- Would this move files already on disk? New Instagram saved files have one layout: `downloads/instagram/<you>/Posts by <username>/saved videos`, or `Posts by <username>/<collection>/saved videos` when a list is named. Images use `saved images`. The folder is the username, not the display name. The name is plural `Posts by`.
- Does the container contract change (entrypoint, plugin path, yt-dlp pin, ignore list)?
- Would this need a new workflow job? Reelbox keeps a job only when this repo has that output. The release skill owns the current job list.

Standing limits for a slice:

- Config, cookies, and the yt-dlp cache are the XDG `reelbox` directories (`~/.config`, `~/.local/share`, `~/.cache`, or the `XDG_*_HOME` variables when set). `make install` copies a checkout-independent `reelbox` to `~/.local/bin` (`$PREFIX/bin/reelbox` when `PREFIX` is set). `./reelbox` stays the checkout command. Downloads stay on `DOWNLOADS`.

- A saved file is a personal copy of something that account can already open. Instagram's terms restrict automated collection. The saved command waits between requests. Do not plan a tight loop, another account's saved posts, or republishing.
- `Post by <username>` is the same folder as `Posts by <username>`. It is not a second layout, not a list, and not another account.
- A wave is one pull-request-sized slice that still ships only the image. Open work is written in `docs/BUGS.md`, `docs/FEATURES.md`, and `docs/WAVES.md`. An empty ledger says so in one sentence.
- `AGENTS.md` is the standing contract. Do not copy it into this skill.
