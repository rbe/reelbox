---
id: H-2026-12-13-yt-dlp-current
title: Keep the yt-dlp pin current
status: closed
adrs: [ADR-0006]
skills: [r-component-upgrade, r-develop, r-python, r-github-pipeline, r-record]
roadmap: [W-2]
proposals: []
---

# Keep the yt-dlp pin current

## Plan

`r-plan` was not invoked. On 13 December 2026 the owner asked to update yt-dlp and to let CI propose updates.

## Develop

The `Containerfile` pin moves from 2026.10.21 to 2026.12.12, the newest stable release on PyPI that day. The release notes between the two were not read. The target `yt-dlp-update-ci` runs `scripts/yt_dlp_release.py` and opens or updates a pull request when PyPI has a newer stable release. The CI job `yt-dlp-update` runs it on the schedule of `skills-update`. `docs/pipeline-rules.md` lists the job as a divergence.

## Review

`make gates` passed after the last edit, in container mode. The job did not run on GitHub.

## Release

The merge of the branch `claude/project-thread-7otgov-yt-dlp-current` into `main` ships this slice.
