---
id: H-2026-12-22-dependabot-yt-dlp
title: Dependabot watches the yt-dlp pin
status: closed
adrs: [ADR-0006]
skills: [r-develop, r-review, r-python, r-shell, r-github-pipeline, r-record]
roadmap: [W-2026-12-22-dt3]
proposals: []
---

# Dependabot watches the yt-dlp pin

## Plan

`r-plan` was not invoked. The owner approved on 2026-12-22 that Dependabot watches the yt-dlp pin. The owner wants no other Dependabot pull requests.

## Develop

The pin moved to `server/image/requirements.txt`. `.github/dependabot.yml` names only pip for that folder. The job `yt-dlp-update`, its target, its script, and its tests were deleted. [ADR-0006](../adr/ADR-0006.md) states the rule.

## Review

`make gates` passed, also in a copy with only another pin. An independent review found that a Dependabot run reads only Dependabot secrets, so `setup` stops without `DEPS_TOKEN` there. The README says it. `make build` passed only with an extra certificate line for the proxy of the cloud session. Dependabot itself was not run.

## Release

The merge of the branch `claude/project-thread-4ocdh8` into `main` ships this slice.
