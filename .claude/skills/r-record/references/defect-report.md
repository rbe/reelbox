# Defect report

A defect report lets a person who was not in the conversation act on it. A finding of `r-review` and a defect of the owner use this form. Run each check you name before you write it.

1. Location: the path relative to the repository, and the line or the symbol.
2. Mechanism: what the code does, in its own characters. Name the function that computes the value and the function that does not use it.
3. Evidence: what you ran and what came back, with the input, the flags, or the fixture that make it appear again. A symptom with no reproduction is a suspicion.
4. Not a regression: say whether the defect predates the recent change, and how you know. Use a Git comparison of an older commit. If you could not tell, write "not established".
5. The rule it contradicts: the requirement row, ADR, or roadmap row that says otherwise, as `make req ID=<ids>` prints it. If none says otherwise, look for a decision before you file.
6. Fix options: what you would do, what else could work, a precedent in the tree, and what must not change.
7. Acceptance check: one command or one action that anyone can run without interpretation, and the test that fails without the fix. Name what the test asserts.
8. Documents to update: the board rows that mention the defect as a known gap, and when each update applies.
9. Missed check: the check that should have caught the defect, and why it did not. It is a test, a gate, a question of `r-plan`, or a check of `r-review`. Write this part only for a defect that reached the owner or the default branch.

## Where it stands

- A defect that waits is a roadmap row of the kind `defect`. Its proposal file holds the report.
- A defect is low when all of these are true: the change in hand did not cause it, it loses or changes no data, it shows or exports no wrong result, it opens no gap in security or privacy, and the user can still finish the work. Write `severity: low` into its roadmap row. `make merge-check` waits for the owner when a branch adds a defect without that line.
- A finding that is fixed in the change has parts 1 to 5 as sentences in the Review section of the history file, and so in the pull request.
- The fix adds the missed check when the project owns it. If an installed skill owns it, tell the owner. If the check costs more than the defect, say that instead.
- The fix writes part 9 into the Develop section, as `Missed check: <check>, because <reason>.` The proposal is deleted at the close, and the pull request keeps the line.
- A report that hands the defect to an agent also gives the files that the agent owns, as the Agents section of `CLAUDE.md` says.
