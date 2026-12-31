---
id: H-2026-12-31-entry-file-import
title: Keep only the project facts in the entry file
adrs: []
skills: [r-plan, r-develop]
roadmap: []
proposals: []
---

# Keep only the project facts in the entry file

## Plan

`CLAUDE.md` loses the text that the imported `rules.md` of RalfSkills v0.50.0 states: the entry file line, the order of the stages with the skill lists, and the text before the import. Out of scope: the facts of the project, which stay word for word.

- size: small, because it only deletes text in one file.
- The owner chose this on 31 December 2026, so that an update of the skills carries every later change of the shared text.
- The old text also said that a request that names a source file starts at `r-develop`. That was wrong since v0.50.0: each change starts at `r-plan`.

## Develop

Only `CLAUDE.md` changed. No code and no test changed, so no language skill was used. `r-review` runs the gates. Decided: nothing without the owner.

## Review

`make gates` passed after the last edit. The session read the whole diff: each deleted sentence stands in `rules.md`, in `docs/skill-index.toon`, or in an installed skill.

- security, privacy, ux-ui-design, api-design, observability, performance: do not apply, because the change only deletes text for the agent.
- plan: proven: only the shared text is gone and the import line stays, in the text of `CLAUDE.md`.
- plan: proven: the import line stands once, by `make check-docs`.

regression: none, this change fixes no fault.
