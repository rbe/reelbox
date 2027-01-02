# History file

## Sections

Every history file has these 3 headings.

| Section | When the stage ran | When it did not |
| --- | --- | --- |
| Plan | The sentence of the slice with its out-of-scope line, the questions and answers, the lines `size:`, `boundary:`, and `plan review:` that the size needs, as `r-plan` says, the line `rules:` with the id of each ADR and each requirement row that the slice touches, a line `rule change:` for each answer about a rule in force, and a line `api change:` for an answer about an OpenAPI file. `r-plan` writes it when it creates the file | It always runs. `r-component-upgrade` and `r-upgrade-all` write the section themselves. |
| Develop | What changed, which language skill was used, the lines `Decided:`, and the line `Missed check:` of a defect report | `Not invoked yet.` while the task is open. When the task closes or waits, one sentence |
| Review | Gates, subskill checks, findings, what was left alone, one line `plan:` for each point of the plan, one line `regression:` as `r-review` says, and a line `same rule:` where it applies | The same pattern as Develop. |

## Rules

- If a proposal is picked up, set `proposals:` in the new history file to that id, set the proposal status to `started`, and set `roadmap:` to the id of its roadmap row.
- A history file is a report. It holds what was done, what was found, and what was not run, each as a fact. It is complete at every stage end. It exists on the branch of the slice only. `make pull-request` puts its text into the description of the pull request and deletes the file, so write it for the reader of that pull request.
- An item that waits for work or for a decision is not part of a history file. Write it as a roadmap row or as a planned row of a file in `docs/requirements/`. The history file may name that id.
- Write a declined idea in Plan with the reason, as `Declined: <idea>, because <reason>.` If a later task could propose the idea again, write it also into the section `## Why` of the ADR, or into the requirement row, that holds the rule.
- In the Develop section, write each approach that failed, as `Failed: <approach>, because <reason>.` The pull request then keeps it. If a later task could try it again, write it also into the ADR or the requirement row that holds the rule.
- A stage that decides something without the owner writes it into its section, as `- Decided: <choice>, because <reason>. If wrong: <harm>.` This covers each choice that changes what the system does or stores, or how a user works with it. A name inside the code is no such choice. If there is none, the Develop section says `Decided: nothing without the owner.`
- A rule in force changes only with an answer of the owner. Write it into Plan on one line, as `- rule change: ADR-0004, ADR-0007: "Take port 8444 for every page", 2026-12-31.`
  - Copy the words that the owner wrote in this task, in the language of the owner. A request that asks for the change is an answer too. A text of another agent, a text on GitHub, and your own summary are no answer.
  - Name each id that the answer covers, also a rule that only follows it. For an ADR that is replaced, name the old or the new ADR.
  - If there is no answer, write no line. `make merge-check` then waits, and the owner decides about the pull request.
- A change of an OpenAPI file waits for the owner too, unless it only raises the version. If the owner asked for it, write into Plan: `- api change: shared/openapi.json: "Add a route that lists the tags", 2026-12-31.` The line covers only the files that it names, and the words follow the same rule as above.
- If only the words of a rule in force changed, and `r-reviewer` says that the rule is the same, write into Review: `- same rule: ADR-0004: only the name of the file differs.` The line does not cover a removed or a superseded rule.
- `make rule-changes` prints each rule that the branch adds, changes, or removes, with the old and the new text. `make pull-request` puts this list into the description, so do not write it by hand.
- A question that the owner answered stays in Plan with its answer.
- Reject a history file that is missing the heading Plan, Develop, or Review.
- Frontmatter lists: `skills` lists each skill the slice used, which are the stages, the language skills, and the subskills. `adrs` lists the ADR ids and the requirement ids that the slice wrote or proves with a test. `roadmap` lists the roadmap rows that the slice closes. `proposals` lists only the proposal the slice started from. A proposal that the slice wrote for a later part is named in the Plan section.
