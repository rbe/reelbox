---
id: H-2026-12-22-sync-saved-posts
title: Sync of saved posts as a job
status: closed
adrs: [ADR-0001, ADR-0003, ADR-2026-12-14-vyu]
skills: [r-plan, r-develop, r-review, r-record, r-python, r-node, r-security, r-privacy, r-api-design, r-observability, r-performance, r-ux-ui-design]
roadmap: []
proposals: []
---

# Sync of saved posts as a job

## Plan

The owner chose on 2026-12-22: one route with a source, a limit of new files, an assistant tool, no `/mcp` tool, no planned sync. Boundary: `server/saved_posts.py` builds the command, `server/sync_job.py` counts, the job queue runs it.

## Develop

[ADR-2026-12-14-vyu](../adr/ADR-2026-12-14-vyu.md) changed: `POST /jobs/sync`, 2 sync tools with `hosts`, the YouTube archive for `POST /jobs/download`, the form on the page Download. Version 1.5.0.

## Review

`make gates` passed. An independent review found 5 defects, all fixed: a broken list was `done`, bad input got no answer, the Mac could download a YouTube file twice, a job error without a reason, a missing client method. Checks: security, privacy, UX, API, observability, performance passed. Not run: `make image`, real accounts. The sites were simulated.

## Release

Version 1.5.0. `rbe/orgme-contract` ships the field `hosts` first.
