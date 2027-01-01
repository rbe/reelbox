<purpose>
This file gives the Python facts that `r-component-upgrade` needs. It adds no step.
</purpose>

<rules>
- The Python runtime of every recipe is `PYTHON_IMAGE`. Set it in the Makefile before the include. `r-project-setup` gives the default.
- The base image of the app is the `ARG PYTHON_IMAGE` default in the Containerfile. The Makefile passes `PYTHON_IMAGE` to it when `IMAGE_BUILD_ARGS` is set.
- The formatter and linter pin is `RUFF_IMAGE`. The coverage pins are `COVERAGE_VERSION`, `DIFF_COVER_VERSION`, and `DIFF_COVER_IMAGE`. `tools.mk` of `r-project-setup` gives their defaults.
- The Makefile template has no target that resolves dependencies or writes a lock file. `SETUP_CMD` is `true`.
- If the project keeps a requirements file, the Containerfile installs it. Change that file and the pin in one slice.
- A change of the Python version changes `PYTHON_IMAGE` and the Containerfile default in the same slice. `DIFF_COVER_IMAGE` is a separate pin.
- `make coverage` installs `coverage` with `pip` at the pinned `COVERAGE_VERSION`. A new `coverage` version changes that variable.
- To find the newest version of a package, read `https://pypi.org/pypi/<package>/json`. The page `devguide.python.org/versions` names the supported Python versions. Python has no LTS line.
</rules>
