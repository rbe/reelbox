# The Makefile of a Python project

Command variables:

- A command variable that calls Python uses `=` and `$(PYTHON)`. The variable then expands after `podman-python.mk` is included.
- The shape is `SETUP_CMD = $(PYTHON) scripts/setup.py`.
- `:=` expands before the include, and `$(PYTHON)` is then empty.

pytest:

- If the tests are pytest functions, `unittest` does not collect them. `pytest_cover.py` of `r-project-report` then replaces `cover_tests.py` and `changed_tests.py`.
- Set `PYTHON_TEST_RUN = $(PYTHON) .claude/skills/r-project-report/scripts/pytest_cover.py cover`. `TEST_CMD = $(PYTHON_TEST)` and `COVERAGE_CMD = $(PYTHON_COVERAGE)` then use this one run. `TEST_CHANGED_CMD` runs `pytest_cover.py changed`.
- Arguments after `cover` or `changed` go to pytest. The image needs pytest and coverage.py.

Image:

- To add `-e`, `-v`, or another `PYTHONPATH` to `$(PYTHON)`, set `PYTHON_RUN_ARGS`. Do not copy the `podman run` line, because host mode would not reach the copy. To run `bash` or `sh` of the same image, use `$(PYTHON_RUN)`, the runner without `python3`.
- Set `PYTHON_IMAGE` before the include. `r-project-setup` gives the default.

Targets:

- A target that the project already has, such as `run`, keeps its name and uses `$(PYTHON)`.

A `src/` layout:

- A project with a `src/` layout needs no change to the Makefile.
- `$(PYTHON)` sets `PYTHONPATH=/work/src`.
- `make coverage` puts `src/` on the path of the test run.
- Python imports the package from `src/` with no install step.
