---
name: r-review
description: Checks a change after implementation and before it ships. Runs the gates and each check row in docs/skill-index.toon, checks the change against the accepted ADRs, and writes findings through r-record, then pushes the branch and opens the pull request. Use after r-develop and before r-release.
---

The general rules in `CLAUDE.md` apply.

<purpose>
`r-review` is the stage between `r-develop` and `r-release`. It finds each rule that the change breaks and records each break as a finding. It then pushes the branch and opens the pull request with the closed task, and it says whether the change merges without the owner or waits.
</purpose>

<steps>
1. Commit the change on the branch of the slice, with the staging rule of `r-release`, so each reader sees the whole diff. Then decide the size of the change. Count it with `git diff --shortstat <base branch>...HEAD -- . ':!docs/'`. If the branch closed an earlier history file, count from that close. The mode `size` of `r-plan` names the limits. If the change is larger than the line `size:` of its Plan section, or if the section has no line `size:`, `boundary:`, or `plan review:` that its size needs, go to `r-plan` now, while the history file is open.
2. Read `docs/skill-index.toon`. For each row whose `stages` names `r-review`, write one check line. If the change is small, or if the row has no agent, read that skill and run its checks yourself. If not, give the branch, the base branch, and the ids of the touched ADRs and rows to the agent `<name>-check`, such as `r-security-check`. Start these agents in parallel. Check each finding that an agent returns before you write it. Write the lines in file order, as `security: no secret in the diff, input checked.` If a check does not apply to this change, the line says why.
3. Read `docs/adr/index.toon`. Open the ADRs that step 3 of `r-develop` selects. A change that breaks one of them is a finding. Give the agent `r-reviewer` the branch, the base branch, and the ids of these ADRs and rows. Give it also the path of the history file, whose Plan section holds the scope of the slice. Do this also for a small change. Check each finding that it returns before you write it. It also compares a new way to do an existing action with the old way, and it returns one line for each point of the plan. Check each line. For each changed rule, it says whether the rule still says the same. Build a missing point now, unless the owner has to decide it. A part of the diff that goes beyond the scope leaves the change and becomes a roadmap row, unless the owner wants it to stay.
4. If you fixed a finding or built a missing point, commit that work. Give a new session of `r-reviewer` the findings, the missing points, and these commits. It says whether each fix removes its finding, each point is there, and nothing else breaks. Do this once. If it finds a fault in a fix, correct it and check it yourself.
5. Run `make gates` once. It runs `make editorconfig`, `make format`, `make lint`, `make test`, `make integration`, and `make coverage`, and writes the stamp `build/gates.ok` only when all six pass. With `TOOLS=host`, it skips a gate of `CONTAINER_GATES` and lists it in `build/gates.skipped`. Write the result of each gate into the Review section, and a skipped gate as not run, with CI as its check. A skipped test did not run either. The line of `test`, `integration`, and `pod-test` says `Skipped tests:` with a number. Find each skipped test and its reason in the log and write both. If a skipped test proves an id of this change, that id is not tested: run the test where it can run, or write a finding. `unknown` means that no runner named a result, and `at least` that Gradle did not run each test task again. Write that too. If a gate fails, give its log in `build/logs/` to the agent `r-log-reader` with the question why it failed.
6. Check each test of the change against the test-id rule in `r-record`. If a test has an id in a path, stop.
7. Check the change against each rule under "Gates" in the general rules, and compare the code with the boundary and the pattern that `r-plan` named. A small change has none. A break of a rule is a finding. Code that ignores the pattern is a finding. Write the method rule, the name rule, and the pattern as one check. A change of what a user sees, types, or configures that `README.md` or the manual does not describe is a finding.
8. Run `make project-gaps` as step 1 of `r-project-report` says. Stop also if a person edited `build/project-gaps.md`.
9. Read the list of ids with no test in `build/project-gaps.md`. If an ADR or a requirement row in force states behaviour of the code and has no test, write a finding. If the ADR or the row is a rule about how to work, write it under what was left alone.
10. Run `make links-check`. An id in a document that is not a link is a finding. `make links` fixes it.
11. Read `build/coverage/diff.md`. A repository-wide percentage that the change gives as its result is a finding.
12. If the repository has a CI workflow, read each workflow step. A `run:` step that is not `make <target>` is a finding. A step that runs `make test-changed` is a finding, because `test-changed` is not a CI target.
13. A finding that is fixed stays in this change. Ask `r-record` for a roadmap row of the kind `defect` for each finding that waits. A low defect, as the defect report form of `r-record` says, gets `severity: low` and does not hold the merge.
14. Write each point of the plan as `- plan: <state>: <point>, <evidence>.` The state is `proven`, `missing`, or `not proven`.
    A point is `proven` when a test or a command showed it, and the line names that test or command. For a point that only changes text, name the file. A report of an agent is no evidence.
    `make merge-check` waits for the owner when a line has another state. It reads only the newest history file.
    If the branch closed an earlier history file, repeat each line of it that was not `proven`, with the state it has now.
15. Ask `r-record` to write the Review section. The section holds the line for each check row, each finding, each gate that did not run, and what this change deliberately left alone. It also holds the lines of step 14, a line `same rule:` for a rule whose words changed and whose meaning did not, as the history file rules of `r-record` say, and one line that starts with `regression:`. If the change fixes a fault, the line names the regression test and says that it failed on the old code, as `regression: test_empty_list failed on the old code.` If not, write `regression: none, this change fixes no fault.`
16. Commit what is not committed yet and the history file on the one branch of the slice, with the staging rule of `r-release`. If `origin` exists, push the branch.
17. If `make help TOPIC=all` lists `merge-check`, run `make merge-check` while the history file is still open. If a reason names a line `plan:`, `regression:`, or `rule change:`, correct its form when the correct text is true, commit it, and push. If a reason names the Plan section or the size in the plan, go to `r-plan`. Every other reason stays for step 20.
    If `make help TOPIC=all` lists `pull-request`, run `make pull-request`. It closes the task on the branch, as close mode of `r-record` says. Set `BODY` only for text that the history file does not have. If it stops, fix the history file and run it again. If no target `pull-request` exists, run `make history-close`, commit each path of `build/history-closed.txt`, and push.
18. If `.github/workflows` exists, run `make ci-status WAIT=1` for the pushed commit. If CI fails, run `make ci-log` and read the logs it writes. The failure is a finding of this change, and the slice goes back to `r-develop`. If the project sets `MERGE_WITHOUT_CI = 1` and GitHub started no job because of billing, go on: `make pull-request-merge` checks that cause.
19. If the task changes more than one repository, write the block `Merge order` into the body of each pull request of the task, as `references/merge-order.md` says. If the pull request pins a commit of a pull request that is not merged, make it a draft.
20. If `make help TOPIC=all` lists `merge-check`, run `make merge-check`. If it passes, go on with `r-release`, unless the owner said that this pull request waits. If it fails, or if the target does not exist, tell the owner that the pull request is ready for the test, that the task is closed on this branch, and each reason of `make merge-check`. The owner may merge after the test.
</steps>

<mode name="incident">
<steps>
Run these steps only after a suspected loss of data, or after a wrong number that users saw. They add to the steps above.

1. Stop every write. Find out whether the fault is a wrong display or a destructive write.
2. Copy the data folder before anything else touches it.
3. Reproduce the fault on the copy, never on the original.
4. After the fix, record the impact, the root cause, the fix, and the prevention. The prevention is a test, or a rule that `r-record` writes.
5. Tell the owner whether a re-import or a restore from backup is needed.
6. Claim no legal or accounting compliance. State what the software does.
</steps>
</mode>

<rules>
- A finding follows the defect report form of `r-record`.
- An accepted ADR replaces a skill rule only if the ADR is a divergence. An ADR that differs from a skill rule and does not name the three parts of a divergence is a finding.
- A divergence that the contract reference of `r-github-pipeline` lists as not allowed is a finding, also when an ADR records it.
- `r-plan` chose the pattern. Do not name a different pattern.
</rules>

<references>
- `references/merge-order.md`: the block `Merge order`, the draft rule, and an example. Read it when a task changes more than one repository.
</references>

<example>
"Only one package starts the command" is behaviour of the code. It needs a test.
"The engine is Podman" is a rule about how to work. It needs no test.
</example>
