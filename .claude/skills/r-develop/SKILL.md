---
name: r-develop
description: Implements a planned slice with its tests, using the installed language skill for the files in hand. Use after r-plan wrote the Plan section, for a feature or a fix. A request with no plan yet starts at r-plan.
---

The general rules in `CLAUDE.md` apply.

<purpose>
`r-develop` changes the code and the tests of one slice, and it proves the change with `make test-changed`. `r-review` runs the gates.
</purpose>

<steps>
1. Read the history file of the task.
   If there is none, or if its Plan section has no line `size:`, edit nothing and go to `r-plan`.
   If the slice starts from a proposal, the Plan section cites the proposal id.
2. Read `docs/skill-index.toon`. Invoke each row whose `stages` names `r-develop` and whose `files` or `names` match the files in hand.
   Stop when a file set has no matching row.
   A document, such as `README.md` or a file under `docs/`, needs no language row.
3. Read `docs/adr/index.toon`. Open each ADR whose status is `Accepted` and whose `skills` names a skill that this slice uses.
   Stop when the change would break one of them.
4. If the files in hand have two languages, split them into two disjoint file sets. Finish one set before you edit the other.
5. If the change fixes a fault, do step 3 of the mode `fault` below. `r-plan` did the first two.
   Write the change, and write a unit test for each behaviour change.
   Give a part of normal work to the agent `r-implementer`, and a part of mechanical work to `r-mechanical`. Each brief names the goal, the files the agent owns, and the check that accepts the work. Run that check yourself before you accept the part.
   Stop when one target runs both unit tests and integration tests.
6. Give each test its `id:` line. The test rules of `r-record` state which id the line names and the form of the line in each language.
   If a test has no ADR and no requirement row to name, ask `r-record` where the choice goes, and name the new id.
7. Compare the change with the general rules on tests, fixtures, methods, and names. Stop when the change breaks one.
8. Run `make coverage`, then `make test-changed`.
   `make coverage` writes the coverage map, and `test-changed` selects the tests from that map. A green `test-changed` does not replace `make test`.
   Stop when the coverage map is missing or `make test-changed` fails.
9. If a source or test file changed after the last run of `make coverage`, run `make coverage` again.
   Stop when `build/coverage/diff.md` is missing.
   If the change has only test files or documents, the report has no line. Write that in the Develop section.
10. If the change alters what a user sees, types, or configures, update `README.md` or the manual that describes it in the same change. Describe the system as it is now, not what changed.
11. If the Makefile sets `TAG_VERSION_FILE` and the change alters what a user or another repository gets, raise the version in that file. Do it in the same change, and in each file that repeats the version.
    MAJOR is for a change that breaks a user or a caller, MINOR for a new ability, and PATCH for a fix. This collection itself raises its version only in the release pull request.
12. Ask `r-record` to write the Develop section. It says that `r-review` runs the gates.
</steps>

<mode name="fault">
<steps>
1. Make the fault appear on the code as it is. If it appears only elsewhere, such as in CI, the log from there is the evidence.
   If it does not appear, change nothing. Tell the owner what you ran and what came back, and stop.
2. Find the cause. Test one assumption at a time, with the check that would disprove it. Remove what you added for the search.
3. If the defect reached the owner or the default branch, do what the defect report form of `r-record` says about the missed check.
</steps>
</mode>

<rules>
- Fix the cause of a fault, not the place where it shows. If a fix does not remove the fault, take it back and write it as `Failed:`.
  After three failed fixes, stop and go to `r-plan` with them, because the design can be the cause. Count the fixes of all agents together.
- If the change outgrows the size in its plan, stop and go to `r-plan`, which changes the Plan section before the next edit.
- A choice that the plan does not answer follows step 5 of `r-plan`. The line `Decided:` follows the history file rules of `r-record`.
- The Develop section does not copy the proposal.
- A method that first rejects bad input and then does one computation does one thing.
- The expected value of a test comes from the requirement, not from the output of the code. A copied output also keeps a fault.
- Before a refactoring, the behaviour that must stay has tests, and they pass. If tests are missing, write them first and run them on the old code.
- Before you delete code that looks unused, search the whole repository for its name, also in strings, configuration, and templates. Look for imports and calls whose name the program builds at run time.
  A search does not find a user outside the repository. If the code belongs to a published interface, such as a package, a route, or a command, ask the owner before you delete it.
- A test that writes, changes, or deletes data uses an instance that the test created, such as a temporary folder or a test database. It never uses the data of a user or of a running system.
- A regression test fails on the code before the fix. Run it once against the old code to prove this.
- A test of a product repository proves the facts of that project. It does not test what this skill collection installs or owns.
  That covers `.claude/skills/`, the included makefiles, the parts of `ci.yml` from the template, the targets of `make help`, and `apm.lock.yaml`.
  The collection tests these files itself. A project copy of such a test fails on each upgrade.
- A test does not mock the step whose failure it tests. A mock of that step hides the fault, and the suite stays green. Stub the edge of the system, such as the network or the disk, and run the step itself.
- If code and a document must differ for a short time because of the merge order, the document gets a block `Temporary (until #NNN)`. The block names the gap, the reason, and the condition that removes it. The change that closes the gap removes the block.
- A dependency on another repository names a tag, or a commit on the default branch of that repository.
  If the change must pin a commit of a pull request that is not merged, the pin gets a block `Temporary (until <owner/repo>#NNN)`, and `r-review` opens the pull request as a draft.
  After the merge and the tag, a closing pull request moves the pin to the tag.
</rules>
