---
name: r-upgrade-all
description: Updates every component of a project to the newest LTS or stable version, skips each update that breaks a check, and writes a report into build/. Use when the owner asks to update everything or to bring a whole project to the latest versions. For one component, use r-component-upgrade.
---

The general rules in `CLAUDE.md` apply.

<purpose>
This skill brings a whole project to current versions, and the project still works after it. It owns the list of the components, the target versions, the split into pull requests, and the report. `r-component-upgrade` owns the update of one component.
</purpose>

<steps>
1. Start from the newest commit of the default branch, with a clean working tree. Run the checks of `r-component-upgrade`. If a check fails, stop and tell the owner. An update on top of a failure proves nothing.
   If a check cannot run on this machine, take its result from CI for the same commit, and write `not run here` into the report. For an update, run the other checks here, commit it, push the branch, and wait for CI before `r-review`. The small updates share one CI run after the last one. If CI fails, take the cause back in a new commit, as step 9 says. The history file is still open, so it needs no new one.
2. List every pin of the project, with its current version and each place where it stands. Read the manifests, the `Makefile`, each Containerfile, `tools/Containerfile`, `.nvmrc`, and the workflow files. The file `upgrade.md` in the `references` folder of each installed language skill names more places. A sentence in `CLAUDE.md` or `README.md` that only names the present version is also such a place.
   A package that a Containerfile installs with no version has no pin. It is one row with the result `current`, because each fresh build takes the newest version.
   The indirect dependencies of one lock file are together one component, when a Make target can refresh that file.
   List also the open pull requests of an update bot, such as Dependabot, for the last part of the report.
   Start the report now, as the output says.
3. Look up the target version of each component, as the mode `target` says.
4. Mark each update that this run does not do:
   - `held`: a rule of the project forbids it. The rule stands in `CLAUDE.md`, an ADR, a requirement row, or a comment beside the pin. Only the step that the rule forbids is held. A rule against the next major version still allows the newest version of the present line.
   - `collection`: the value stands only in an installed `r-` skill or in a workflow file that `make workflow-sync` copies. An update of the skill collection brings the new value. The collection itself is one row, with its pinned tag and its newest tag. In the repository of the collection, these pins are its own, and this mark does not apply.
   - `open`: the version needs a newer runtime than the project keeps. The report names that runtime.
5. Split the other updates into small and major, as `r-component-upgrade` defines a major update. If a major update exists or is held, the newest version of the present line is a small update of the same component. The report then has two rows for it.
   Do a major update of a runtime before all other updates, as step 10 says, because a newer runtime allows newer libraries. Then look up the targets of the libraries again, and mark and split them as steps 4 and 5 say.
   If the runtime needs a newer library first, do its update after the small updates. A version that it then allows stays `open` for the next run. If its update is skipped or waits for the owner, do the small updates with the present runtime.
6. If there is a small update, create one branch, and ask `r-record` for one history file. Its Plan section has the sentence of the slice with its out-of-scope line, the line `- size:` with normal or large, and the line `- boundary:`, as `r-plan` says. A point of the plan is `<component>: updated, or skipped with a reason`, so a skip does not hold the merge.
7. Do the small updates one after the other, each with the mode `caller` of `r-component-upgrade`. First come the tools of the gates, then the libraries, then the runtimes and the images, and last the indirect dependencies. If `upgrade.md` gives an order, follow it. Components that work only together are one update.
   After each one, write its result into the report. Then a run that stops loses no result.
   If an update failed only because it needs another update of the list, try it once more after that one.
   After the last try, ask `r-record` for the roadmap row of each skipped update, as `r-component-upgrade` says. If an update succeeds and a row of an earlier run names it, name that row in `roadmap:` of the history file, so the close deletes it.
8. If the Makefile sets `TAG_VERSION_FILE` and an update changes what the project ships, raise the version once, as `r-develop` says.
   Ask `r-record` to write the Develop section with the table of the results, because the pull request keeps it and `build/` does not.
9. Run `r-review`, then `r-release`. If CI fails because of one update, take that update back in a new commit: set the old version, and write the lock file again with the Make target that `upgrade.md` names. Write the update as skipped, with its roadmap row. The first `r-review` closed the history file, so ask `r-record` for a new one with a Plan section as in step 6. Do steps 8 and 9 again, but do not raise the version a second time.
10. Do each major update alone, one after the other, with `r-component-upgrade`. Each one gets its own plan from `r-plan`, its own branch from the default branch, and its own pull request. Its plan has the same point as in step 6. Then do steps 8 and 9 for it.
    If it breaks a check and the plan has no answer for that, its result is `skipped`. Its pull request then holds only the roadmap row, and the run goes on with the next one.
    Start only when no pull request of this run is open. If one waits for the owner, or if a question of `r-plan` has no answer, the remaining major updates stay `open` in the report. The run then ends with step 11, after the small updates are done.
11. Finish the report. In the chat, give the number of rows for each result, each skipped and each open update with its reason, and the path of the report. Do not repeat the full report.
</steps>

<mode name="target">
<steps>
1. Look up each version on the day of the run. Never take a version or a support date from memory. Read web pages with the web tool of the agent, which is no typed command. Use the command that `upgrade.md` names, `git ls-remote --tags` for a repository, or the page of the vendor or the registry. Write the source into the report.
2. If the vendor has LTS lines, the target is the newest version of the newest LTS line that is released and supported today. An extended support for an old release, such as Debian LTS, is no LTS line.
3. If not, the target is the newest stable version. A preview, a beta, and a release candidate are not stable. If that version needs a newer runtime than the project keeps, the target is the newest version that this runtime allows. The newest version is then a second row with the mark `open`.
4. Some pins name only a line, such as `node:24` or `NODE_VERSION = 24`. The row for the present line is then `current`, with the note that each fresh pull takes the newest version of the line. Do not change the form of the pin.
5. For the base image of the shipped image, check also that the tag exists for each platform in `PLATFORMS`.
6. If the present version is newer than the target, it stays. A step back can lose data.
7. If the vendor calls the component deprecated or moved, its successor is a major update, and the report names it.
8. If no source answers, the component stays as it is, with the result `not checked`.
</steps>
</mode>

<rules>
- Skip an update instead of changing a test, a gate, or the behaviour of the project for it. The one exception is a test in a major update: it may follow the new interface of a library, when each assertion stays the same. If a small update needs a change of the code, treat it as a major update. What `make format-fix` rewrites is no such change.
- Add no component and remove none.
- The report says `works` only for a part that a check ran. Each updated component names the check that uses it. If no test and no check uses it, it stands under `Not proven`.
- If the line of a component gets no more security fixes, and its update is skipped, held, or open, the summary names it first.
- The report is not committed. A copy outside the repository, such as a page on claude.ai, is made only when the owner asks for it.
</rules>

<output>
Save the report as `build/reports/upgrade-YYYY-MM-DD.md`. Git does not hold it. If that file exists from an earlier run, add `-2`, `-3`, and so on. The report has these parts:

- Title `Upgrade report`, the date, the project, and the commit at the start.
- `Summary`: at most 5 sentences. One sentence gives the number of components with the result `not checked`.
- `Results`: one table row for each update: component, version before, target, version now, result, source. The result is one of `updated`, `skipped`, `open`, `held`, `collection`, `current`, and `not checked`.
- `Skipped`: for each one, the check that failed, the line of its log that shows the cause, and the id of its roadmap row.
- `Major updates`: for each one, the pull request, or the reason why it is open.
- `Held`: for each one, the rule that holds it.
- `Not proven`: each updated component that no test and no check uses, and what the owner can try by hand.
- `Checks`: each check of the last commit with its result, and each check that did not run with the reason.
- `Pull requests of a bot`: for each one, whether this run replaces it, why it fails, or why it stays open.
</output>
