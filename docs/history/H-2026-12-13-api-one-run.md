---
id: H-2026-12-13-api-one-run
title: Run one HTTP API command at a time with a time limit
status: closed
adrs: [ADR-0004]
skills: [r-develop, r-python, r-api-design, r-record]
roadmap: [W-5]
proposals: []
---

# Run one HTTP API command at a time with a time limit

## Plan

`r-plan` was not invoked. On 13 December 2026 the owner asked for the small version with no contract change.

## Develop

`RUN_LOCK` in `server/api.py` lets one command run at a time. `REELBOX_HTTP_TIMEOUT` is the limit in seconds, default 3600, `0` for none. On timeout the server kills the process group and answers 200 with `exit_code` 124. The tests are in `tests/test_api.py`, class `OneRunAtATimeTests`.

## Review

`make gates` passed after the last edit, in container mode. `make test-changed` fails for a change of `server/api.py` on `origin/main` too, so this slice did not cause it.

## Release

The merge of the branch `claude/project-thread-7otgov-api-one-run` into `main` ships this slice.
