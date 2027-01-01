---
id: H-2027-01-01-library-fixes
title: Update js-yaml and minimatch to the fixed versions
adrs: []
skills: [r-component-upgrade, r-develop, r-review, r-release]
roadmap: []
proposals: []
---

# Update js-yaml and minimatch to the fixed versions

## Plan

The lock files take the versions that fix the open security alerts of GitHub. Out of scope: each library that these updates do not need, and each range in `package.json`.

- size: normal, because the change updates dependencies.
- boundary: only the lock files change. The lint of the page and the generator of the client types use them. The image holds none of them.

What the new versions change, read in their release notes and in the advisories:

- js-yaml 4.3.3 limits the length of a text that it builds from an array key (GHSA-2xrw-5p2q-h55j, high).
- @redocly/openapi-core 1.34.24 to 1.34.25 takes the new js-yaml and changes nothing else that the project uses.
- minimatch 11.0.31 fixes patterns that take very long to compare (GHSA-p9q2-3w37-w9wr, medium). It needs brace-expansion 5.1.6 and @isaacs/nonrecursive-glob-match 1.1.14, so these two change too.

No release note names a change that breaks a caller. This change replaces #125 and #127 of Dependabot.

## Develop

The lock files hold the new versions with the checksums of the npm registry. `npm ci` accepted them.
The version of the project stays, because nothing that it ships changes.

- Decided: nothing without the owner.

## Review

Gates: `make gates` passed in host mode. `integration` did not run here, because it needs Podman. CI runs it.

A clean install of client/ works, and the built client is the same with the old and the new versions. 3 of the 5 tests of client/ fail on `main` too: no gate runs them, and they do not know newer routes such as `/export`. This change leaves them alone.

An independent review compared each changed entry with the npm registry (version, address, checksum) and each dependent range. It found no fault in the lock files. It found inexact sentences in this text in some repositories of the task, and they are corrected.

security: the change removes known faults and adds no package, no listener, and no secret.
No other check applies, because no screen, no data, no route, and no message changes.

- plan: proven: js-yaml 4.3.3 and @redocly/openapi-core 1.34.25 in client/package-lock.json, a clean `npm ci` and the same built client.
- plan: proven: minimatch 11.0.31 in ui/package-lock.json, `make lint` and `make test` passed after `npm ci`.
- regression: none, this change fixes no fault of the project.
