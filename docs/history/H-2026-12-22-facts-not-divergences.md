---
id: H-2026-12-22-facts-not-divergences
title: Allowed cases are facts, not divergences
status: closed
adrs: []
skills: [r-develop, r-github-pipeline, r-review, r-record]
roadmap: []
proposals: []
---

# Allowed cases are facts, not divergences

## Plan

`r-plan` was not invoked: the owner chose this on a decision card on 2026-12-22. A case that the shared rules allow is a fact of the project.

## Develop

`ci.yml` no longer names the job `publish-github`, which does not exist. The divergence of the host port stays. No test: no behaviour changed.

## Review

`make gates` passed.

## Release

One pull request on `claude/project-thread-4ocdh8`.
