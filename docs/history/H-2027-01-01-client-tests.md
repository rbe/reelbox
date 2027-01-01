---
id: H-2027-01-01-client-tests
title: The client package covers each route, and make test runs its tests
adrs: [ADR-0004]
skills: [r-plan, r-develop, r-node, r-review, r-release]
roadmap: []
proposals: []
---

# The client package covers each route, and make test runs its tests

## Plan

The tests of `@rbe/reelbox-client` pass, and `make test` runs them, so CI runs them too. Out of scope: a change of `shared/openapi.json`, of the server, and a release of the client.

- size: normal, because the change adds methods to a public interface.
- boundary: the client calls only the routes of `shared/openapi.json` and holds no state. `make test` starts the tests through the script `test` of `client/package.json`.

Three of the five tests fail on `main`. The causes, found by a run of each test:

- `client covers every path`: the client has no method for `/export`, `/timeline`, `/tools`, and `/media/file`. This is a gap of the client. It has a method for `/jobs/sync`, which the test did not know.
- `response cases`: `validateResponse` of the client stops with a TypeError on an answer that is no JSON, such as the bytes of `/media/file`. This is a fault of the client. `shared/validate_openapi.py` handles that answer.
- `live cases`: the test is old. It does not trust the certificate that the server makes since [ADR-2026-12-13-43x](../adr/ADR-2026-12-13-43x.md), and it does not know `stderr_contains` of `cases.json`.

Answers to the open points:

- The names of the new methods follow the contract: `exportRecord`, `timeline`, `tools`, and `mediaFile`.
- `mediaFile` returns the `Response` of fetch, unread, because a video can be larger than the memory. An error answer still becomes a `ReelboxClientError`.
- security: no new listener and no secret. The test trusts only the certificate of its own server.
- r-api-design: not HTTP. The client exports four new methods and no new name of the module. A caller may rely on the method names and on the types of the contract. `fetchCall`, `readJson`, and `isFileContent` stay internal.
- No other check has a question here, because no screen, no stored data, and no message changes.

## Develop

The client has the methods `exportRecord`, `timeline`, `tools`, and `mediaFile`. `validateResponse` accepts the bytes of a file where the contract names no JSON, as `shared/validate_openapi.py` does.
The test trusts the certificate of its server, checks `stderr_contains`, and has five new cases for the new methods.
`make test` runs the target `_client-test`. In Podman it uses the full Node image, because the live case starts the Python server. The tests pass with Python 3.11, the version of that image, on this machine.
`make clean` also removes `client/node_modules/`.
No version changes: the image and the UI package hold no file of client/, and no `client-v` tag exists, so nobody has the client from the registry. `r-review` runs the gates.

- Decided: `mediaFile` returns the unread `Response`, because a video can be larger than the memory. If wrong: a caller must read the bytes with one more call.

## Review

Gates: `make gates` passed in host mode. `integration` did not run here, because it needs Podman. CI runs it. No test was skipped.

An independent review had three findings, and all three are fixed: no test called `exportRecord` and `tools`, the client tests ran after the unit tests and made `make coverage` repeat them, and the README and the pipeline rules did not name the client tests.

r-api-design: the exported methods match the plan, and no internal name is exported.
security: no secret in the diff. The test trusts only the certificate of its own server, and it takes the trust back at the end.
No other check applies, because no screen, no stored data, no log line, and no slow path changes.

Left alone: `text/*` of `/media/file` in `shared/openapi.json` has its type beside the key `schema` and not below it. No program of this repository reads it.

- plan: proven: the client has a method for each route, `client covers every path` and the five new cases in `shared/contract.test.mjs` pass.
- plan: proven: `validateResponse` accepts the bytes of a file, `response cases` passes.
- plan: proven: `mediaFile` returns the unread answer and reports an error of the API, two new cases pass.
- plan: proven: `make test` runs the client tests, `build/test-results/client.txt` shows 10 passed tests.
- regression: `response cases` and the cases of the new methods failed on the old client.
