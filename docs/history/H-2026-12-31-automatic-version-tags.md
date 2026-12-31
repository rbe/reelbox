---
id: H-2026-12-31-automatic-version-tags
title: CI tags a new version after the merge
adrs: []
skills: [r-plan, r-develop, r-review]
roadmap: []
proposals: []
---

# CI tags a new version after the merge

## Plan

After a merge that raises the version in `package.json`, CI creates the tag `vX.Y.Z`. Out of scope: a new version, a publish, and the pins of other repositories.

The owner chose on 2026-12-31 that every subsystem of OrgMe is pinned by a tag and that the tags are automatic.

- size: small, because one Makefile setting and its description change.

## Develop

`TAG_VERSION_FILE = package.json` stands in the `Makefile` before the include of `sdlc.mk`. `docs/pipeline-rules.md` says how a tag is made. The newest tag equals the version now, so the merge of this change creates no tag. The tag starts no workflow and publishes nothing.

Decided: nothing without the owner.

## Review

- Gates: `make gates` passed in Podman in a cloud session. CI runs the same six targets.
- Checks (r-security r-privacy r-ux-ui-design r-api-design r-observability r-performance): the change has no listener, no input, no personal data, no screen, and no log line. The secret and the rights of the job `release-tag` come from the shared workflow and do not change here.
- plan: proven: the setting names the file with the version, `make -s release-tag` reads `package.json` at v1.7.0.
- plan: proven: this merge creates no tag, the version in `package.json` equals the newest tag v1.7.0.
- regression: none, this change fixes no fault.
