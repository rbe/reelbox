---
name: r-plan
description: Plans each change before the first edit, as deep as its size needs, and asks the owner only what is open. Use first for every request that changes something, also when the owner names the file, the fix, or the solution.
---

The general rules in `CLAUDE.md` apply.

<purpose>
`r-plan` decides the size of a change and plans it before `r-develop` edits a file. It closes the slice in one sentence, names the boundary and the pattern, and records the answers. A request that names a solution is not a plan yet: the agent still looks for the open points.
</purpose>

<steps>
1. If the request is a fault, do steps 1 and 2 of the mode `fault` of `r-develop` first, because the plan needs the cause.
   Read the code that the request touches, and decide the size as the mode `size` says. For a small change, do the mode `small` instead of the steps below.
   Then read the board: `make roadmap` (the files in `docs/roadmap/`), `docs/adr/index.toon`, `docs/requirements-index.toon`, `docs/skill-index.toon`, and the open files in `docs/proposals/`.
   If a file does not exist, skip it.
   For each row of `docs/requirements-index.toon` that names a part that the change touches, run `make req ID=<ids>`.
   If the index names an ADR that this slice can change, read that ADR.
2. For each row of `docs/skill-index.toon` whose `stages` names `r-plan`, in file order: read that skill and ask its questions.
   If the request is too vague for these questions, do step 3 first. Ask them when the slice is one sentence.
   Write the line with the answers, as `security: no listener, no secret.`
3. Close the slice in one sentence with an out-of-scope line. Take each answer from the request, the code, and the board, and ask the owner for the rest.
   Architectural patterns are part of these questions.
   Before the slice closes, answer what the result looks like: the output or the interface, the empty case, and the error case. A question to the owner in `r-develop` stops the work.
   Then go through the edge cases, and leave out each one that the slice cannot meet:
   - Values: a value at a limit, two equal values, the order, and rounding.
   - Actions: the same action twice, a stop in the middle, and two actions at the same time.

   If the code and the board do not answer a case, ask the owner and recommend an answer. The agent does not ask when only one answer makes sense. That answer is a decision without the owner, as `r-record` says.
   Ask `r-record` for a roadmap row for each question that the owner has not answered.
   If a proposal has no answers, do steps 2 to 4 for it in full now. The proposal keeps its text.
4. Name the boundary and the pattern for this slice in one sentence: who owns state, and what may call what.
   If the boundary keeps the slice out of a package, name each existing function of that package that the slice needs. Say whether the slice moves it, exports it, or repeats it.
   If that sentence is missing, stop.
5. Evaluate architecture, scalability, and code quality against the constraints of this system. Prefer the smallest design that stays operable and maintainable.
   Before you plan a new function, look for one that the project, the standard library, or an installed dependency already has.
   When a choice is expensive to reverse, name the options, recommend one, and wait. Otherwise choose the smallest design yourself and go on.
6. If the owner answers a choice that must hold, ask `r-record` where it goes: a requirement row, a sentence in an ADR, or a new ADR.
   A storage format, a protocol, and the interface of a library are expensive to reverse, so each is an ADR. The project is a library when the entry file says it ships as a library package.
   For a library interface, the ADR is the public names and their signatures. What a function does is requirement rows.
   A choice that need not hold is not recorded.
   If the slice changes or removes an ADR or a requirement row in force, the owner decides that. The request can already ask for it. If not, show the old and the new rule, and ask.
   Write `- rule change: <ids>: "<the words of the owner>", <date>.` as the history file rules of `r-record` say.
7. If the Makefile is missing, or if the slice adds or overrides a target, invoke `r-project-setup`.
8. If the slice needs a language and no `language` row of `docs/skill-index.toon` matches the files, stop. The index lists only installed skills.
9. If the owner asked for the change, or chooses to implement now: create the branch of the slice with `git checkout -b <slug>` and ask `r-record` for a history file.
   A fix after the owner's test stays on the branch of its pull request. If the task already has an open history file, change its Plan section and create no second file.
   Ask `r-record` to write the Plan section. It starts with the sentence of the slice and its out-of-scope line, which `r-review` reads as the scope. It also holds the questions and answers, the boundary and the pattern, the lines of step 2, and each ADR id.
   It has the lines `- size: <normal or large>, because <reason>.` and `- boundary: <the sentence of step 4>.`
   Each answer that a test must prove becomes a requirement row, or an ADR as step 6 says. `r-develop` names those ids in the tests.
   Develop and Review read `Not invoked yet.`
10. If the change is large, give the agent `r-reviewer` the path of the history file, and say that it reads a plan. Do this once, before the first edit.
    If the change became large later, do it before the next edit, and name the commits that exist.
    Check each finding, and correct the plan. Ask the owner only when a finding leaves more than one answer that makes sense.
    Write `- plan review: <what it found and what changed>.` into the Plan section. If the session has no such agent, read the plan yourself, and let the line say so.
11. If the owner chooses to implement later: ask `r-record` for a proposal id and write `docs/proposals/<id>.md`. Ask `r-record` for the roadmap row that names the proposal. Create no history file.
</steps>

<mode name="size">
<steps>
1. Estimate the finished change without the files under `docs/`. If you are not sure, take the larger size.
2. Small: at most 3 files, and at most 50 added and removed lines together. A change is never small when it touches a listener, a secret, personal data, an input, or a command that the program runs. The same holds for a check of who may do something, a public interface, a storage format, a workflow, a hook, and a dependency. It also holds for a change of what a rule in force says.
3. Large: a choice that is expensive to reverse, as step 6 names it, a deletion or a conversion of stored data, a new part of the system, or more than 20 files.
4. Normal: every other change.
</steps>
</mode>

<mode name="small">
<steps>
1. Read the ADRs and the requirement rows that name the part, and look for an existing function that does the work.
2. If the request, the code, and the board leave more than one answer that makes sense, the size is normal. Go on with the board in step 1 of the steps above.
3. Do step 9 with a short Plan section: the sentence of the slice and `- size: small, because <reason>.` Ask the owner nothing.
</steps>
</mode>

<rules>
- `r-onboard`, `r-component-upgrade`, `r-upgrade-all`, `r-board-merge`, and setup mode of `r-project-setup` keep their own steps. They do not start here.
- If another stage sent you here, go back to it when the Plan section is right.
- Ask the owner one question at a time. Ask only what the code and the board do not answer.
- Do not ask a question that an accepted ADR, a requirement row in force, or an open proposal already answers.
- If the code or the board answers a question of step 2, write that answer in the line of that row.
- The code says what the system does, not what the owner wants. If the board does not state a business rule, ask the owner for it. Do not derive it from the code.
- The roadmap row holds the kind, the title, and the proposal link. The questions and answers stay in the Plan section.
</rules>
