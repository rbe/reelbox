---
id: H-2026-12-22-dependabot-yt-dlp
title: Dependabot watches the yt-dlp pin
status: started
adrs: [ADR-0006]
skills: [r-develop, r-python, r-shell, r-github-pipeline, r-record]
roadmap: [W-2026-12-22-dt3]
proposals: []
---

# Dependabot watches the yt-dlp pin

## Plan

`r-plan` was not invoked. On 22 December 2026 the owner approved that Dependabot of GitHub watches the yt-dlp pin. The own nightly job goes. The owner wants no other Dependabot pull requests.

## Develop

The pin moved to `server/image/requirements.txt`. `.github/dependabot.yml` names only pip for that folder. The target `yt-dlp-update-ci`, `scripts/yt_dlp_release.py`, its tests, and the job `yt-dlp-update` were deleted. [ADR-0006](../adr/ADR-0006.md) states the new rule.

`make setup` stops on an empty `DEPS_TOKEN`. A Dependabot run reads only Dependabot secrets.

## Review

Not invoked yet.

## Release

Not invoked yet.
