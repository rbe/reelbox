---
name: r-component-upgrade
description: "Updates one component to a newer version: a library, a runtime, a base image, a tool pin, a GitHub Action, or this skill collection. Use when the owner asks to update, upgrade, or bump a version, or when a pin is outdated. For every component of a project, use r-upgrade-all."
---

The general rules in `CLAUDE.md` apply.

<purpose>
This skill updates a component to a newer version. A component is a library, a language runtime, a base image, a tool pin of a makefile, a GitHub Action, or this skill collection. A tool pin is a variable that ends in `_VERSION` or `_IMAGE`.
</purpose>

<steps>
1. Name the component, its current version, and the target version. Find the pin with a search of the makefiles, the manifests, and the workflow files.
2. If the component is this skill collection, follow the Update section of the README and stop here.
3. Read the release notes between the two versions. List each breaking change that the project uses.
4. If the installed language skill of the component has the file `upgrade.md` in its `references` folder, read that file for the files, the commands, and the known traps of that environment.
5. Run the gates before the change. Keep the result as the baseline. Run also the other checks that the rules name.
6. If `r-plan` did not write a history file, create the branch and ask `r-record` for the file. Its Plan section names the old and the new version, the breaking changes, the line `- size:` with normal or large, as the mode `size` of `r-plan` says, and `- boundary: <which parts use the component>.`
7. Change the one pin, at each place where it stands. If a lock file changes, use the Make target that `upgrade.md` names.
8. Run the gates and the other checks again. Compare the result with the baseline.
   If the component draws a screen or writes an output, run also the old and the new program with the same input. Compare what they show. Tests often leave out colours, keys, and pasted text.
9. Ask `r-record` to write the Develop section with the gate results before and after.
</steps>

<mode name="caller">
`r-upgrade-all` uses this mode for its small updates. It owns the branch, the history file, and the first baseline.
<steps>
1. Do steps 1, 3, and 4. If the release notes show that the update is a major update, change nothing and tell the caller.
2. Do steps 7 and 8. The result after the last update is the baseline.
3. If every check passes, commit this update alone. The first line of the commit names the component, the old version, and the new version.
4. If a check fails, take the update back as the rules say. Tell the caller the check and the cause. The caller asks for the roadmap row.
</steps>
</mode>

<rules>
- A major update has its own slice. Small updates of one request share one slice and one pull request, with one commit for each component. Do steps 1 to 4, 7, and 8 for each of them, and ask `r-record` for one history file. The result after one update is the baseline of the next one.
- An update is major when one of these is true: the first number of the version changes, or the second number when the first is 0. It is also major when a runtime or a base image moves to a new release line, such as Python 3.13 to 3.14, or when the project uses something that the new version breaks. Every other update is small.
- The checks are `make gates`, `make build`, and the image with its smoke check. No gate builds the image, so a broken base image passes the gates. If the project ships an image and `make build` did not run `image-ci`, run `make image-ci` after `make build`. `make help` lists `image-ci` also in a project with no image, so look for the Containerfile.
- If the update is a major version step, `r-plan` runs first, because the step can change a rule. The same holds for a large update.
- A pin names an exact version. A pin never names `latest`.
- The pin of a GitHub Action is the commit of its version tag, with the version in a comment. `git ls-remote https://github.com/<owner>/<action> 'refs/tags/<version>' 'refs/tags/<version>^{}'` prints the commit. If a line ends in `^{}`, take the commit of that line. Change every `uses:` line of that repository, also in the workflow templates. A copied workflow template gets its pins only from the skill collection.
- If a check fails after the change, run it once more. If it fails again, take the update back: restore each changed file with `git restore`, and delete each new file by name. `git status` must then show no change of this update.
- After that, run the failed check on the old version. If it fails there too, the new version is not the cause: stop, and tell the owner that the environment or the baseline is broken.
- If the cause is the new version, ask `r-record` for a roadmap row of the kind `defect`. It has `severity: low` when the defect report form allows it. If a row for this component exists, change that row.
</rules>

<output>
- The component.
- The old and the new version.
- The breaking changes that the project uses.
- The gate results before and after the change.
</output>
