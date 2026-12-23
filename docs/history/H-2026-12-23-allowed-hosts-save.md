---
id: H-2026-12-23-allowed-hosts-save
title: Save the list of allowed hosts without a damaged file
status: closed
adrs: [ADR-2026-12-14-vyu, ADR-2026-12-23-8ka]
skills: [r-develop, r-review, r-record, r-python]
roadmap: []
proposals: []
---

# Save the list of allowed hosts without a damaged file

## Plan

`r-plan` was not invoked, because the owner named the defect: a stopped save could leave `allowed-hosts.json` empty, and the API then closed the connection.

## Develop

`write_hosts` swaps in a complete new file. In the container of `make run` it still writes in place. A damaged file gets `500` with the way to repair it. Python: the language skill.

## Review

`make gates` passed. `make test-changed` failed: it cannot import the module `shared_contract_test`, which this change does not touch.
security: the list still starts empty. privacy: no personal data. api-design: status 500 is in the contract. observability: the error names the file and the repair. ux: no change of a screen. performance: no claim.
Not run: macOS.

## Release

The merge of the branch `feature/project-thread-4vq45o` into `main` ships this slice.
