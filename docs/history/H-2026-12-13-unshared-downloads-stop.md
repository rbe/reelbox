---
id: H-2026-12-13-unshared-downloads-stop
title: Stop when DOWNLOADS is outside the folders that Podman shares
status: started
adrs: [ADR-0002]
skills: [r-develop, r-shell, r-record]
roadmap: [W-4]
proposals: []
---

# Stop when DOWNLOADS is outside the folders that Podman shares

## Plan

`r-plan` was not invoked. On 13 December 2026 the owner reported that `warn_shared_path` only prints a warning when `DOWNLOADS` is outside the folders that a Podman machine shares by default, and that the download then looks successful and no file arrives.

Decisions:

- On macOS only (`uname -s` is `Darwin`), a `DOWNLOADS` folder outside `$HOME`, `/tmp`, `/private`, and `/var/folders` stops the command with exit status 2. The message is the old explanation, now with the way out.
- `REELBOX_ALLOW_UNSHARED=1` in the environment or in the config env file lifts the stop, for an owner who added the folder to the machine mounts. Only the value `1` counts.
- `doctor` fails for the same case. It prints the message once, because the container check inside `doctor` meets the same stop and stays silent the second time.
- The check runs before the dry-run output, so `--dry-run` shows the stop.
- The cookie jar and the whisper cache stay warnings. Reason: `DOWNLOADS` holds the result of the work, so a silent loss costs the download and the time of the run. The jar is input that the container only reads. The whisper cache holds model weights, and a cache outside the shared folders costs a new model download but loses no downloaded file. This reasoning is read from the code and the README. I did not run Podman on a Mac, so I assume that the container sees no jar in that case.

## Develop

`server/reelbox` has the new function `path_is_shared`, which `warn_shared_path` and the new function `require_shared_downloads` both use. `run_podman` calls `require_shared_downloads` before it builds the dry-run output or starts the container. `cmd_doctor` calls it too. The setting `REELBOX_ALLOW_UNSHARED` joined the list of keys that the config env file may set.

The tests in `tests/test_reelbox.sh` put a stub `uname` (answers `Darwin`) and a stub `stat` (maps the macOS flag to GNU `stat`) first in `PATH`. They cover the stop, the message, the exit status, the lift by the environment and by the config env file, the value `yes` that does not lift it, a shared folder, Linux, `doctor` printing the message once, and the jar outside the shared folders that only warns.

`README.md`, `.env.example`, the `help` text, and `ADR-0002` name the stop and the setting.

## Review

`make gates` passed after the last edit, in container mode. `make test-changed` passed. The `uname` stub means no test ran on a real Mac. The stop is therefore proven for the script logic only, not for a real Podman machine.

## Release

Not invoked yet.
