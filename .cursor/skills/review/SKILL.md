---
name: review
description: Run and review Reelbox checks. Use for make test, reading reports/report.txt, or reviewing a pull request. The release skill owns when the report job runs.
---

# Review

`make test` runs unittest under coverage, then `tests/test_reelbox.sh`, `tests/test_move_instagram_lists.sh`, `tests/test_pipeline.sh`, and `tests/test_report.sh`. It keeps going after a failed command so the other logs still exist, then fails if any command failed. It does not download a Whisper model.

`make report` writes `reports/report.txt`. A CI report artifact holds:

- make output from `setup`, `build`, `test`, and `publish-container`
- script output from the shell tests
- unittest results
- coverage text and `coverage.xml`
- publish results: image name, tags, digest when the push printed one, whether the image was pushed, skipped, or failed, why, and how many package versions cleanup kept and deleted
- the run's ref, commit, event, workflow version, and each job result

Read that artifact before calling a run done.

`tests/test_pipeline.sh` locks the workflow shape, wording in `.cursor/skills/release/SKILL.md`, and the README diagram. When that wording moves, change the test in the same commit.

On review, confirm the diff has no cookie jar, no `downloads/` tree, and no `.env`. Jobs, tags, and ignore files are the release skill's check.

Saved files have one layout: `Posts by <username>/saved videos` and `saved images`, with a named list under `Posts by <username>/<collection>/`. The folder is the username, not the display name. `Post by` is that folder, not a second layout. On `main`, `./reelbox` and `plugins/instagram-saved/` still write `<you>/saved videos` and `<you>/<collection>/videos` until the sibling branch that edits those files lands.
