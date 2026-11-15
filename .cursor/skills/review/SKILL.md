---
name: review
description: Run and review Reelbox checks. Use for make test, reading build/report/index.md, or reviewing a pull request. The pipeline rules own when the report job runs.
---

# Review

`make test` runs unittest under coverage, then `tests/test_reelbox.sh`, `tests/test_move_instagram_lists.sh`, `tests/test_pipeline.sh`, and `tests/test_report.sh`. It keeps going after a failed command so the other logs still exist, then fails if any command failed. It does not download a Whisper model.

`make report` writes `build/report/index.md`. A CI report artifact holds the job results, the summaries, and the logs from `setup`, `build`, `test`, and `publish-container`, including unittest output and coverage when `test` ran.

Read that artifact before calling a run done. When the report job runs is in `docs/pipeline-rules.md`.

`tests/test_pipeline.sh` locks the workflow shape, `sdlc.mk`, and the pipeline rules. When that wording moves, change the test in the same commit.

On review, confirm the diff has no cookie jar, no `downloads/` tree, and no `.env`. `make install` is how a checkout-independent `reelbox` gets onto `PATH`. The copy is a regular file at `~/.local/bin/reelbox`, or `$PREFIX/bin/reelbox` when `PREFIX` is set. It is not a symlink. It runs `ghcr.io/rbe/reelbox` and does not read the checkout. Instagram cookies belong in `$XDG_DATA_HOME/reelbox/instagram/cookies.txt` or `~/.local/share/reelbox/instagram/cookies.txt`. YouTube cookies belong in `$XDG_DATA_HOME/reelbox/youtube/cookies.txt` or `~/.local/share/reelbox/youtube/cookies.txt`. A single `cookies.txt` in that data directory or in `secrets/` is only the short-lived fallback for both. Jobs, tags, and ignore files are the release skill's check.

Saved files have one layout: `Posts by <username>/saved videos` and `saved images`, with a named list under `Posts by <username>/<collection>/`. The folder is the username, not the display name. `Post by` is that folder, not a second layout.
