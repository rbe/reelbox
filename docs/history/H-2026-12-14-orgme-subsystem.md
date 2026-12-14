---
id: H-2026-12-14-orgme-subsystem
title: reelbox as the OrgMe subsystem reelbox
status: closed
adrs: [ADR-2026-12-14-vyu]
skills: [r-plan, r-develop, r-review, r-record, r-python, r-node, r-shell, r-security, r-privacy, r-ux-ui-design, r-api-design, r-observability, r-performance]
roadmap: [W-2026-12-14-raj]
proposals: []
---

# reelbox as the OrgMe subsystem reelbox

## Plan

The owner chose on 2026-12-14 the 6 recommended answers for W-35 of `rbe/finanzdesk`: the image serves the API in pod mode, port 8787 in the pod, jobs in memory, every file in the data folder, a list of allowed hosts that starts empty, and transcript search with 3 pages. [ADR-2026-12-14-vyu](../adr/ADR-2026-12-14-vyu.md) holds the rule. Out of scope: Instagram saved posts, account sync, cookie upload.

## Develop

New modules under `server/` for the contract, the hosts, the jobs, and the search. The image entrypoint starts the API in pod mode. `ui/` holds the UI package.

## Review

`make gates TOOLS=host` passed: 185 unittest cases, the shell tests, 17 Vitest tests, and the contract check. `make image` did not run: no Podman here.

## Release

The merge of the branch `claude/project-thread-owtw1i` into `main` ships this slice.
