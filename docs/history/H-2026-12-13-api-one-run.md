---
id: H-2026-12-13-api-one-run
title: Run one HTTP API command at a time with a time limit
status: started
adrs: [ADR-0004]
skills: [r-develop, r-python, r-api-design, r-record]
roadmap: [W-5]
proposals: []
---

# Run one HTTP API command at a time with a time limit

## Plan

`r-plan` was not invoked. On 13 December 2026 the owner reported that a `POST` runs `reelbox` with no time limit, and that `ThreadingHTTPServer` starts any number of runs in parallel. The owner asked for the small version with no contract change.

Decisions:

- A module-level lock (`RUN_LOCK` in `server/api.py`) lets one command run at a time. A second request waits for the lock. The wait has no limit of its own, and the time limit counts only the run.
- `REELBOX_HTTP_TIMEOUT` is the time limit in seconds. Default 3600. `0` means no limit. It is read on each run, so a change needs no restart.
- A value that is not a number of 0 or more stops `python3 -m server` at start. If the value goes wrong later, a request gets the `internal` error with status 500 and its message.
- The command starts with `start_new_session=True`. On timeout the server sends `SIGKILL` to the process group, collects the process, and answers status 200 with `exit_code` 124 and one line of `stderr` that names the limit.
- The contract is unchanged. `CommandResult.exit_code` is an integer with minimum 0, so 124 is valid. A test validates the real answer against `shared/openapi.json`.
- Declined: `SIGTERM` first with a grace time, because it adds a second setting. The README says what to do when a Podman container survives the kill. I did not test this with Podman.

## Develop

`run_command` in `server/api.py` now uses `subprocess.Popen` and `proc.wait(timeout=...)` under `RUN_LOCK`. New helpers are `timeout_seconds`, `timeout_notice`, and `stop_process_group`. `main` checks the setting at start.

The tests are in `tests/test_api.py`, class `OneRunAtATimeTests`. They use a stub `reelbox` shell script and a 1-second limit. They cover the default and the value 0, a bad value, the start check, the kill of a child process in the group (also run against `proc.kill()` alone, where it failed), no overlap of three parallel runs, the real HTTP answer validated against the contract, and the 500 body for a bad value.

`README.md` (section HTTP API) and `ADR-0004` name the lock, the limit, and exit code 124.

## Review

`make gates` passed after the last edit, in container mode. `make test-changed` fails for a change of `server/api.py`: it tries to load the contract test under the module name `shared_contract_test`, which cannot be imported. The same failure happens on `origin/main` with a one-line change of `server/api.py`, so this slice did not cause it. I ran it there to check. I did not fix it and I opened no row for it. `make test` runs every test, and it passed.

`r-api-design`: the paths, the bodies, and the status codes do not change. The answer for a timeout uses the existing 200 body.

## Release

Not invoked yet.
