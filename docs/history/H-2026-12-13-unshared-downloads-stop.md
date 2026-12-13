---
id: H-2026-12-13-unshared-downloads-stop
title: Stop when DOWNLOADS is outside the folders that Podman shares
status: closed
adrs: [ADR-0002]
skills: [r-develop, r-shell, r-record]
roadmap: [W-4]
proposals: []
---

# Stop when DOWNLOADS is outside the folders that Podman shares

## Plan

`r-plan` was not invoked. On 13 December 2026 the owner asked to stop instead of warn.

## Develop

On macOS a `DOWNLOADS` folder outside `$HOME`, `/tmp`, `/private` and `/var/folders` stops every command that runs the container, with status 2. `REELBOX_ALLOW_UNSHARED=1` lifts the stop. A cookie jar or a whisper cache outside these folders still only warns, because no download result is lost there. The tests in `tests/test_reelbox.sh` stub `uname` and `stat`.

## Review

`make gates` passed after the last edit, in container mode. No test ran on a Mac.

## Release

The merge of the branch `claude/project-thread-7otgov-unshared-downloads-stop` into `main` ships this slice.
