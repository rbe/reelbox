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

The lock files take the versions that fix the open security alerts of GitHub. Out of scope: each other library, and each range in `package.json`.

- size: normal, because the change updates dependencies.
- boundary: only the lock files change. The lint of the page and the generator of the client types use them. The image holds none of them.

What the new versions change, read in their release notes and in the advisories:

- js-yaml 4.3.3 limits the length of a text that it builds from an array key (GHSA-2xrw-5p2q-h55j, high).
- @redocly/openapi-core 1.34.24 to 1.34.25 takes the new js-yaml and changes nothing else that the project uses.
- minimatch 11.0.31 fixes patterns that take very long to compare (GHSA-p9q2-3w37-w9wr, medium).

No release note names a change that breaks a caller. This change replaces #125 and #127 of Dependabot.

## Develop

The lock files hold the new versions with the checksums of the npm registry. `npm ci` accepted them.
The version of the project stays, because nothing that it ships changes.

- Decided: nothing without the owner.

## Review

Not invoked yet.
