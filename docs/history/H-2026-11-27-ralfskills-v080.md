---
id: H-2026-11-27-ralfskills-v080
title: Move to RalfSkills 4c028a8 (v0.8.0)
status: closed
adrs: []
skills: [r-plan, r-develop, r-review, r-component-upgrade, r-python, r-record]
roadmap: []
proposals: []
---

# Move to RalfSkills 4c028a8 (v0.8.0)

## Plan

The owner chose the move to RalfSkills commit 4c028a894eb3 and a multi-arch image. Reelbox has no docs renderer and no `workflows.test.mjs`, so those steps do not apply.

## Develop

`apm.yml` pins the commit and drops `r-upgrade-python-components` and `r-upgrade-node-components`. APM reinstalled `.claude/skills/`. `CLAUDE.md` loses the two names. `README.md`, `docs/pipeline-rules.md`, and the `Containerfile` comment now say that `publish-container` builds `linux/amd64` and `linux/arm64`. The language skill is `r-python`.

## Review

The gates ran with the results in the pull request report. The roadmap row [W-1](../ROADMAP.md#w-1) stays.

## Release

Not invoked: the owner merges the pull request.
