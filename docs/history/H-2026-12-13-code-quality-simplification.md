---
id: H-2026-12-13-code-quality-simplification
title: Code quality simplification of the wrapper, the API, the plugins, and transcribe
status: started
adrs: [ADR-0001, ADR-0002, ADR-0003, ADR-0004, ADR-0005, ADR-0006]
skills: [r-develop, r-python, r-shell]
roadmap: []
proposals: []
---

# Code quality simplification of the wrapper, the API, the plugins, and transcribe

## Plan

`r-plan` was not invoked. The owner asked for the simplifications of the last code-quality report, with no change to the CLI commands, the output messages, or the HTTP contract. Declined: `--break-on-existing` for the Instagram saved feed, because the archive is shared with the account and single-post commands, so one earlier download of a post would end the walk before older saved posts. Declined: relative output templates, because they change behaviour and are unverified. Declined: removing `expand_user_path` and the old command aliases, because they change behaviour.

## Develop

Language skills used: `r-shell` for `server/reelbox`, `tests/test_reelbox.sh`, and the Makefile. `r-python` for `server/api.py`, `server/image/transcribe.py`, the plugins, and the unit tests.

- `server/reelbox`: one `xdg_dir`, one `check_provider_cookies` driven by a provider table that also holds the URL hosts, `run_yt` owns the `--cookies` argument when `MOUNT_COOKIES` is 1, `set_batch_args` holds the shared yt-dlp options, `set_bind` always builds `--mount` and refuses a comma, `need_podman` and `need_image` run once per process, the output shortening forks no subshell per line, and `authority_host` and `youtube_alias_key` replace repeated host and key code. The guards on `"$@"` stay because bash 3.2 was not available to prove them unneeded.
- `server/api.py`: a per-path table of argument builders, and the last 256 KB of each output stream.
- Plugins: `InstagramFeedMixin` in `instagram_saved.py` holds the code that the saved and account extractors shared. The class name has no `IE` suffix, and yt-dlp does not register it.
- `server/image/transcribe.py`: `weights_present` removed, a `WorkerProcess` class, a checkpoint copy kept in `$XDG_CACHE_HOME/whisper-checkpoints` instead of a temp directory per run, one pass in `collect_media`, and `write_transcripts` returns the text.
- Makefile and Containerfile: `.dockerignore` deleted, the coverage data of `make test` is reused by `make coverage`, the dead symlink check of `make install` is gone, and yt-dlp has the last install layer.
- Tests: the shell tests check the `--mount` values, one `--cookies` argument, and a comma refusal. The unit tests cover the capped output, the kept checkpoint copy, and the removed temp protocol.

## Review

Not invoked yet. `r-review` runs the gates.

## Release

Not invoked: this slice does not ship.
