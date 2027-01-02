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
2. Read `docs/skill-index.toon`. For each row whose `stages` names `r-review`, write one check line. If the plan says that the check does not apply, and the diff has no part that the plan does not name, copy the line of the plan and run nothing. If the change is small, or if the row has no agent, read that skill and run its checks yourself. For each other row, give the branch, the base branch, and the ids of the touched ADRs and rows to the agent `<name>-check`, such as `r-security-check`. Start these agents in parallel. Check each finding that an agent returns before you write it. Write the lines in file order, as `security: no secret in the diff, input checked.` If a check does not apply to this change, the line says why.
3. Compare the change with the ADRs and the rows of the line `rules:` of the Plan section. Read only what this session did not read yet. If the line is missing, choose the ids from `docs/adr/index.toon`, as step 1 of `r-plan` says. A change that breaks one of them is a finding. Give the agent `r-reviewer` the branch, the base branch, and these ids. Give it also the path of the history file, whose Plan section holds the scope of the slice. Do this also for a small change. Check each finding that it returns before you write it. It also compares a new way to do an existing action with the old way, and it returns one line for each point of the plan. Check each line. For each changed rule, it says whether the rule still says the same. Build a missing point now, unless the owner has to decide it. A part of the diff that goes beyond the scope leaves the change and becomes a roadmap row, unless the owner wants it to stay.
4. Check each test of the change against the test-id rule in `r-record`. If a test has an id in a path, stop.
5. Check the change against each rule under "Gates" in the general rules, and compare the code with the boundary and the pattern that `r-plan` named. A small change has none. A break of a rule is a finding. Code that ignores the pattern is a finding. Write the method rule, the name rule, and the pattern as one check. A change of what a user sees, types, or configures that `README.md` or the manual does not describe is a finding.
6. Run `make links-check`. An id in a document that is not a link is a finding. `make links` fixes it.
7. If the diff touches `.github/workflows/`, read each workflow step of these files. If `make help TOPIC=all` lists `workflow-check`, run `make workflow-check` first, and do not read a file that is equal to its template. A `run:` step that is not `make <target>` is a finding. A step that runs `make test-changed` is a finding, because `test-changed` is not a CI target.
8. If you fixed a finding of the steps above or built a missing point, commit that work. Give a new session of `r-reviewer` the findings, the missing points, and these commits. It says whether each fix removes its finding, each point is there, and nothing else breaks. Do this once. If it finds a fault in a fix, correct it and check it yourself.
9. Run `make gates` once. It writes the stamp `build/gates.ok` only when all six gates pass. With `TOOLS=host`, it skips a gate of `CONTAINER_GATES` and lists it in `build/gates.skipped`. Write the result of each gate into the Review section, and a skipped gate as not run, with CI as its check. A skipped test did not run either. Find each test that the line `Skipped tests:` counts in the log, and write it with its reason. If the line says `unknown` or `at least`, write that too. The row `LOG_QUIET` in the makefile reference of `r-project-setup` explains both. If a skipped test proves an id of this change, that id is not tested: run the test where it can run, or write a finding. If a gate fails, give its log in `build/logs/` to the agent `r-log-reader` with the question why it failed.
10. Run `make project-gaps` as step 1 of `r-project-report` says. Stop also if a person edited `build/project-gaps.md`.
11. Read the list of ids with no test in `build/project-gaps.md`. If an ADR or a requirement row in force states behaviour of the code and has no test, write a finding. If the ADR or the row is a rule about how to work, write it under what was left alone.
12. Read `build/coverage/diff.md`. A repository-wide percentage that the change gives as its result is a finding.
13. A finding that is fixed stays in this change. Ask `r-record` for a roadmap row of the kind `defect` for each finding that waits. A low defect, as the defect report form of `r-record` says, gets `severity: low` and does not hold the merge.
14. Write each point of the plan as `- plan: <state>: <point>, <evidence>.` The state is `proven`, `missing`, or `not proven`.
    A point is `proven` when a test or a command showed it, and the line names that test or command. For a point that only changes text, name the file. A report of an agent is no evidence.
    `make merge-check` waits for the owner when a line has another state. It reads only the newest history file, so repeat each line that was not `proven` of an earlier one that the branch closed, with the state it has now.
15. Ask `r-record` to write the Review section. The section holds the line for each check row, each finding, each gate that did not run, and what this change deliberately left alone. It also holds the lines of step 14, a line `same rule:` where the history file rules of `r-record` ask for it, and one line that starts with `regression:`. If the change fixes a fault, the line names the regression test and says that it failed on the old code, as `regression: test_empty_list failed on the old code.` If not, write `regression: none, this change fixes no fault.`
16. Commit what is not committed yet and the history file on the one branch of the slice, with the staging rule of `r-release`. Do not push here, because each push starts a CI run and step 17 pushes.
17. If `r-github-pipeline` is installed, run `make merge-check` once while the history file is still open. If a reason names a line `plan:`, `regression:`, `rule change:`, or `api change:`, correct its form when the correct text is true, commit it, and run the target again. If a reason names the Plan section or the size in the plan, go to `r-plan`. Every other reason stays for step 20.
    Then run `make pull-request`. It closes the task on the branch, pushes it, and opens the pull request, as close mode of `r-record` says. Set `BODY` only for text that the history file does not have. If it stops, fix the history file and run it again. If `r-github-pipeline` is not installed, do the close mode of `r-record`, and push if `origin` exists.
18. If `.github/workflows` exists, run `make ci-status WAIT=1` for the pushed commit. If CI fails, run `make ci-log` and read the logs it writes. The failure is a finding of this change, and the slice goes back to `r-develop`. If the project sets `MERGE_WITHOUT_CI = 1` and GitHub started no job because of billing, go on: `make pull-request-merge` checks that cause.
19. If the task changes more than one repository, write the block `Merge order` into the body of each pull request of the task, as `references/merge-order.md` says. If the pull request pins a commit of a pull request that is not merged, make it a draft.
20. If step 17 left no reason, go on with `r-release`, unless the owner said that this pull request waits. If it left a reason, or if `r-github-pipeline` is not installed, tell the owner that the pull request is ready for the test, that the task is closed on this branch, and each reason. The owner may merge after the test.
</steps>

<rules>
- A finding follows the defect report form of `r-record`.
- An accepted ADR replaces a skill rule only if the ADR is a divergence. An ADR that differs from a skill rule and does not name the three parts of a divergence is a finding.
- A divergence that the contract reference of `r-github-pipeline` lists as not allowed is a finding, also when an ADR records it.
- `r-plan` chose the pattern. Do not name a different pattern.
</rules>

<references>
- `references/incident.md`: the steps of an incident. Read it only after a suspected loss of data, or after a wrong number that users saw, before any other step.
- `references/merge-order.md`: the block `Merge order`, the draft rule, and an example. Read it when a task changes more than one repository.
</references>

<example>
"Only one package starts the command" is behaviour of the code. It needs a test.
"The engine is Podman" is a rule about how to work. It needs no test.
</example>
