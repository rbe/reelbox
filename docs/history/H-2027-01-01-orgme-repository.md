---
id: H-2027-01-01-orgme-repository
title: The texts name rbe/orgme as the repository of OrgMe
adrs: []
skills: [r-plan, r-record, r-develop, r-review, r-release, r-security, r-privacy, r-ux-ui-design, r-api-design, r-observability, r-performance]
roadmap: []
proposals: []
---

# The texts name rbe/orgme as the repository of OrgMe

## Plan

OrgMe moved to the public repository `rbe/orgme` on 2027-01-01. Each text, comment, and link here names that repository in place of the earlier one. Out of scope: a change of behaviour and a new version.

- size: normal, because the same words change in 6 files.
- boundary: only texts and comments change. No code calls the other repository by its name.

## Develop

The name and the links changed. An id of a closed roadmap row, such as W-39, now stands beside `rbe/orgme`, and its text is only in the earlier private repository.

Decided: nothing without the owner.

## Review

`make gates` passed for the commit that holds the change.

- security: no finding, only texts and comments changed.
- privacy: no finding, only texts and comments changed.
- ux-ui-design: no finding, only texts and comments changed.
- api-design: no finding, only texts and comments changed.
- observability: no finding, only texts and comments changed.
- performance: no finding, only texts and comments changed.
- plan: proven: each text names `rbe/orgme`, and a search with `git grep` finds the earlier name in no file.
- regression: none, no behaviour changed.
