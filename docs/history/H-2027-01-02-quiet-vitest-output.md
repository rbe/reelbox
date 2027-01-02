---
id: H-2027-01-02-quiet-vitest-output
title: Quiet output of Vitest
adrs: []
skills: [r-plan, r-develop, r-node, r-shell, r-review]
roadmap: []
proposals: []
---

# Quiet output of Vitest

## Plan

The Vitest runs print only failed tests and the totals, and `build/test-results/vitest.xml` holds every test with its console output. Out of scope: the output of other test tools, and the tests themselves.

- size: small, because the change touches 2 files and fewer than 50 lines.

## Develop

The two Vitest runs of the UI package take `VITEST_ARGS` and `VITEST_COVERAGE_ARGS` of `node.mk`. `VITEST_REPORT` names a file in the `build/` folder of the repository, because Vitest starts in `ui/`. The coverage report moves from `ui/coverage` to `build/coverage/ui`, which CI uploads.

- Decided: nothing without the owner.

## Review

- security: no secret, no listener, and no new input in the diff.
- privacy: the console output of passed tests goes from the job log to a file that CI keeps for one day.
- ux-ui-design: does not apply, no screen changes.
- api-design: does not apply, no route and no library interface changes.
- observability: a failed test still prints its name, its error, and its console output.
- performance: does not apply, no hot path changes.
- gates: editorconfig, format, lint, test, integration, and coverage passed. `test` and `integration` skipped 0 tests.
- Findings of the reviewer, corrected: CI did not upload the coverage of each file from `ui/coverage`.
- plan: proven: only failed tests and the totals are printed, and the report holds every test, the commands above and the files they wrote.
- regression: none, this change fixes no fault.
