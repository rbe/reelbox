---
name: r-component-upgrade
description: "Updates one component to a newer version: a library, a runtime, a base image, a tool pin, a GitHub Action, or this skill collection. Use when the owner asks to update, upgrade, or bump a version, or when a pin is outdated."
---

The general rules in `CLAUDE.md` apply.

<purpose>
This skill updates one component to a newer version in one slice. A component is a library, a language runtime, a base image, a tool pin of a makefile, a GitHub Action, or this skill collection. A tool pin is a variable that ends in `_VERSION` or `_IMAGE`.
</purpose>

<steps>
1. Name the one component, its current version, and the target version. Find the pin with a search of the makefiles, the manifests, and the workflow files.
2. If the component is this skill collection, follow the Update section of the README and stop here.
3. Read the release notes between the two versions. List each breaking change that the project uses.
4. If the installed language skill of the component has the file `upgrade.md` in its `references` folder, read that file for the files, the commands, and the known traps of that environment.
5. Run the gates before the change. Keep the result as the baseline.
6. If `r-plan` did not write a history file, create the branch and ask `r-record` for the file. Its Plan section names the old and the new version, the breaking changes, the line `- size:` with normal or large, as the mode `size` of `r-plan` says, and `- boundary: <which parts use the component>.`
7. Change the one pin, at each place where it stands. If a lock file changes, use the Make target that `upgrade.md` names.
8. Run the gates again. Compare the result with the baseline.
9. Ask `r-record` to write the Develop section with the gate results before and after.
</steps>

<rules>
- One slice updates one component.
- If the update is a major version step, `r-plan` runs first, because the step can change a rule. The same holds for a large update.
- A pin names an exact version. A pin never names `latest`.
- The pin of a GitHub Action is the commit of its version tag, with the version in a comment. `git ls-remote https://github.com/<owner>/<action> 'refs/tags/<version>' 'refs/tags/<version>^{}'` prints the commit. If a line ends in `^{}`, take the commit of that line. Change every `uses:` line of that repository, also in the workflow templates. A copied workflow template gets its pins only from the skill collection.
- If a gate fails after the change and the cause is the new version, revert the pin. Then ask `r-record` for a roadmap row of the kind `defect`.
</rules>

<output>
- The component.
- The old and the new version.
- The breaking changes that the project uses.
- The gate results before and after the change.
</output>
