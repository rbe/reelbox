---
id: H-2027-01-01-name-in-contract-case
title: The contract case names bookmarks
adrs: [ADR-0001]
skills: [r-plan, r-develop, r-review, r-release, r-record]
roadmap: []
proposals: []
---

# The contract case names bookmarks

## Plan

The owner asked on 2027-01-01 to clean up the old repository names. One case in `shared/contract/cases.json` used the old name `dashboard` as the name of a different subsystem. It uses `bookmarks` now. Out of scope: everything else.

- size: small, because one word of test data changes.

## Develop

One word in `shared/contract/cases.json` changed. No language skill was needed.

## Review

All six gates passed on this machine with `TOOLS=host` after the last edit, and no test was skipped.

- security: no input, secret, or listener changes.
- privacy: no personal data is added.
- ux-ui-design: no screen changes.
- api-design: no route and no body changes.
- observability: no message changes.
- performance: no data path changes.
- r-reviewer: not run for one word of test data.
- regression: none, no code was wrong.
- plan: proven: the case is still refused, `make test`.
