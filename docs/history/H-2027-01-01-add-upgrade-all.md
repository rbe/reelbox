---
id: H-2027-01-01-add-upgrade-all
title: The project gets the skill r-upgrade-all
status: open
adrs: []
skills: [r-plan, r-component-upgrade, r-review]
proposals: []
roadmap: []
---

# Add the skill r-upgrade-all

## Plan

The project installs the skill `r-upgrade-all` of RalfSkills v0.52.0. Out of scope: a run of the skill, and each other change of a version.

- size: normal, because the change installs a file of a dependency.
- boundary: only `apm.yml`, `apm.lock.yaml`, and the installed skill folder. No code of the project uses them.

## Develop

`apm.yml` names `r-upgrade-all` after `r-component-upgrade`. APM installed the skill and wrote the lock file.

- Decided: nothing without the owner.

## Review

Gates: `make gates` passed on this branch.

security: the change adds one skill text. No program of the project reads it.
No other check applies, because no code, no screen, no data, and no route changes.

- plan: proven: the skill is installed, `.claude/skills/r-upgrade-all/SKILL.md` exists and `apm.lock.yaml` names it.
- regression: none, this change fixes no fault.
