---
id: H-2027-01-01-name-regelwerk
title: The project names the skill collection rbe/Regelwerk
adrs: []
skills: [r-plan, r-component-upgrade, r-review]
roadmap: []
proposals: []
---

# Name the skill collection rbe/Regelwerk

## Plan

The project installs its skills from `rbe/Regelwerk`, the new name of `rbe/ralfskills`. Out of scope: another version of the skills, the text of an ADR, and each other change of the project.

- size: normal, because the change moves the hook files of a dependency.
- boundary: only `apm.yml`, `apm.lock.yaml`, the files in `.claude/` that APM writes, and the files that name the old repository. No code of the project changes.

## Develop

`apm.yml` names `rbe/Regelwerk`, still at v0.53.0. `make apm ARGS='install --force'` moved the hooks from `.claude/hooks/ralfskills/` to `.claude/hooks/Regelwerk/` and changed their paths in `.claude/settings.json`. The `README.md` and `docs/pipeline-rules.md` use the new name.

- Decided: nothing without the owner.

## Review

Gates: the six gates run in CI of this pull request. They did not run on the machine of the agent.

security: the six hook scripts have the same checksums as before. Only their folder and the four paths in `.claude/settings.json` change.
No other check applies, because no code, no screen, no data, and no route changes.

- plan: proven: the skills come from the new name, `apm.lock.yaml` names `rbe/Regelwerk` and no installed hook is left in the old folder.
- regression: none, this change fixes no fault.
