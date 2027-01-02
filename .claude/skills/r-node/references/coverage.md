# Coverage and changed tests in a Node project

## What `make coverage` does

1. It runs the lcov or Cobertura output of the test runner through diff-cover. A project with more than one report lists them in `COVERAGE_REPORTS` and runs `$(DIFF_COVER_ALL)`. An lcov file of a package in a folder is `FILE@DIR` there.
2. It uses the run of `make test` with `NODE_V8_COVERAGE` set to `build/coverage/v8`. It runs the tests itself only when a file changed after that run.
3. It runs `node_cover_map.py` from `r-project-report`. That script writes the coverage map: each test file, and the project files that ran in its process.

`make coverage` and `make test-changed` fail until the first unit test exists.

## What `make test-changed` does

`make test-changed` gives the test files that `changed_tests.py --print` names to `TEST_CHANGED_RUNNER`, which `templates/Makefile.node` sets to `$(NODE) node --test`.

## Test runners

- `node --test` and Jest: the coverage map is exact.
- A runner that shares one process between test files: `make test-changed` selects more tests, never fewer.
- Vitest: the workers of Vitest write no V8 coverage. Do these 3 things:
  1. Set `TEST_CMD = $(VITEST_TEST)` and `COVERAGE_CMD = $(VITEST_COVERAGE)`. They write no coverage map. Both use `VITEST_RUN`, so the gates run the tests once. `make test` therefore needs the coverage package of Vitest, such as `@vitest/coverage-v8`, and a coverage threshold of the project also fails `make test`.
  2. Leave `TEST_CHANGED_CMD` and `TEST_CHANGED_RUNNER` unset. `node.mk` then gives the default `vitest related --run` with the files of `build/coverage/changed.txt` that still exist, and prints a note when there is none. Vitest selects the tests from its module graph. The default works when the project includes `node.mk` after `sdlc.mk`.
  3. Ask `r-record` where that choice goes, as a requirement row or an ADR.

## Output of Vitest

`VITEST_TEST`, `VITEST_COVERAGE`, and the default of `test-changed` print failed tests, their console output, and the totals. The details are in two files:

- `build/test-results/vitest.xml`: every test of the last run with its time and its console output, also of a passed test. `make test-changed` writes the same file. `VITEST_REPORT` changes the path, which starts at the `root` of the Vitest settings.
- `build/coverage/coverage-summary.json`: one line with the coverage for each source file.

Search these files with `grep`. Do not print them in a target. CI uploads each `build/test-results`, but only the `build/coverage` of the repository root. A project with `NODE_WORKDIR` below the root therefore sets `coverage.reportsDirectory` to that folder, such as `../build/coverage/ui`. It does not use `VITEST_COVERAGE`. Its `COVERAGE_CMD` runs Vitest with both argument variables and then `$(DIFF_COVER_ALL)`, with `COVERAGE_REPORTS = build/coverage/ui/lcov.info@ui`.

A project with its own Vitest command adds `$(VITEST_ARGS)` to it. A run with coverage also gets `$(VITEST_COVERAGE_ARGS)`. These arguments replace the lists `reporters` and `coverage.reporter` of the Vitest settings.

- The reporter `minimal` needs Vitest 4.1.5 or newer.
- `npm test -- <arguments>` gives the arguments only to the last command of a chain with `&&`. A project with more than one Vitest run uses neither `VITEST_TEST` nor `VITEST_COVERAGE`. It uses `COVERED_RUN` and `COVERED_ONCE` of `r-project-setup` with its own commands. It gives each run `--reporter=minimal --reporter=junit` and its own `--outputFile.junit`.

## Vitest facts

- An agent that runs Vitest gets a reporter that hides the console output of passing tests, as `VITEST_ARGS` does. Read `vitest.xml` or pass `--reporter=default` to see it.
- A client test that has no Node types sets an environment variable with `vi.stubEnv`. It restores the value with `vi.unstubAllEnvs`.
- The jsdom runner replaces each stylesheet with an empty string. A test that reads CSS runs under Node.
