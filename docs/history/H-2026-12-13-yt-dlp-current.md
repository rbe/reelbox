---
id: H-2026-12-13-yt-dlp-current
title: Keep the yt-dlp pin current
status: started
adrs: [ADR-0006]
skills: [r-component-upgrade, r-develop, r-python, r-github-pipeline, r-record]
roadmap: [W-2]
proposals: []
---

# Keep the yt-dlp pin current

## Plan

`r-plan` was not invoked. On 13 December 2026 the owner asked for two things. First, move the pin from 2026.10.21 to the newest stable yt-dlp release. Second, add a scheduled CI check that opens a pull request when PyPI has a newer stable release.

## Develop

`r-component-upgrade` was the guide. The component is yt-dlp. The old version is 2026.10.21. The new version is 2026.12.12, the newest stable release that PyPI lists on 13 December 2026 (read from the JSON of PyPI). I did not read the yt-dlp release notes between the two versions, because the proxy of the session offered PyPI only. No breaking change is known, and nothing in the repository calls a removed option. This is not checked against the notes.

The pin stands in `Containerfile` (the `ARG` line and the example in the header comment) and in `README.md` (two places). `make setup` and `make test` read the pin from the `Containerfile`, so `build/deps/` has no other place to change. `ADR-0006` names no version.

The new target `yt-dlp-update-ci` of the `Makefile` runs `scripts/yt_dlp_release.py` in Podman. The script names the newest stable release (no `.dev`, `a`, `b`, or `rc` part, no yanked release). If that release is newer than the pin, the target force-pushes the branch `yt-dlp-update` with the new pin and opens or updates the pull request. The variables `YT_DLP_PYPI_URL` and `YT_DLP_UPDATE_BRANCH` set the address and the branch.

The job `yt-dlp-update` in `.github/workflows/ci.yml` runs `make yt-dlp-update-ci` on the schedule `17 5 * * *` and on `workflow_dispatch` with the job `yt-dlp-update`. `setup` and `report` skip it. `docs/pipeline-rules.md` lists it as a divergence. `ADR-0006` has one new sentence.

I ran the target in a throwaway clone with a local bare remote, a stub `gh`, and a file address for PyPI. It pushed the branch and posted the pull request. A second run with an open pull request of an older version patched it. The job itself did not run on GitHub.

The unit tests are in `tests/test_yt_dlp_release.py`. The language skill was `r-python`. `r-shell` covered the Makefile recipe.

## Review

Gates before the change: `make gates` passed. This session needs `PODMAN_NET_ARGS` to reach PyPI through its proxy, so the gates ran in container mode with that variable set to a host network and the proxy certificate. The repository files do not change for it.

`make gates` passed after the last edit, with yt-dlp 2026.12.12 in `build/deps/`. `make test-changed` passed. `make coverage` reports one uncovered line, the `sys.exit` of the script entry point.

I left the other pins (`ffmpeg`, `faster-whisper`, the base image) alone.

## Release

Not invoked yet.
