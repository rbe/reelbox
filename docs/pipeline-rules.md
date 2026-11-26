# Pipeline rules

The shared part is the same in every repository. Change it everywhere or nowhere. This repository's facts go under "This repository" and "Divergences". The Node 24 line is the Node template only. A Gradle project uses the JDK in its template. A project diverges by toolchain and writes that down.

## Shared rules

The Make contract is the r-project-setup skill. Make is the only interface. A person or an agent does the work through Make. `help` is the default goal. A target does the same thing on a laptop and in CI. The required targets are `setup`, `build`, `test`, `editorconfig`, `format`, `lint`, `integration`, and `coverage`. `test-changed` comes with the include. It is not a CI target. Set `TEST_CHANGED_CMD` before the include. Add `docs` only when this repository renders docs, and `login` when it publishes an image. `format` and `lint` run the one existing formatter and the one existing linter the language skill names. `coverage` writes `build/coverage/diff.md` for the lines this change touched. It does not apply a repository-wide percentage. Gradle, npm, Podman, python, and tar run inside those targets. CI runs those same targets.

The GitHub contract is the r-github-pipeline skill. Podman is the only container engine. The toolchain runs in a pinned image, so the host needs make, Podman, and git. The GitHub CLI runs in Podman, in the image of `make gh-image`. The Node template pins Node 24. A Gradle project uses the JDK in its template. A project diverges by toolchain and writes that down. The project Makefile sets `IMAGE`, `PACKAGE`, and `KEEP_VERSIONS`, includes `.claude/skills/r-github-pipeline/sdlc.mk` before any target, and defines the project targets. That include already provides `help`, so this repository leaves `project.mk` out. There is no root copy of `sdlc.mk`.

There is one workflow, `.github/workflows/ci.yml`. A step is a checkout, an artifact upload or download, or `run: make <target>`. Jobs, in order: `setup`, then `build` and `test` beside each other (and `docs`, only when the repository renders docs), then `publish-container` (needs `build` and `test`), then `report`. A repository that releases a JAR adds `publish-github`, which also needs `build` and `test`. Each job runs the make target with its name.

`publish-*` runs when `workflow_dispatch` selects it, and a human starts it. It runs on a push to the default branch only when the repository variable `AUTO_PUBLISH` is `true`. A tag push does not start a run. Any other branch runs through `report` and does not publish. A manual publish runs `build` and `test` first. In-progress runs are cancelled only off the default branch.

The published version is the nearest `vMAJOR.MINOR.PATCH` tag, without the `v`, plus `-` and the GitHub run number. A default-branch publish also tags `latest`, then keeps that run and the next-lower run number on the same `MAJOR.MINOR.PATCH` line. A manual publish from any other ref tags the version only: it does not move `latest` and cleanup deletes nothing. There is no `edge`, `sha-*`, or bare version tag. No such tag, or a nearer pre-release tag, fails the publish. Cleanup does not delete a GHCR version that still carries `latest` or any tag other than `MAJOR.MINOR.PATCH-<run>`. A missing GHCR package (HTTP 404) is an empty list, so the first publish's cleanup does not fail the job. A skipped or failed publish deletes nothing.

Every upload sets `retention-days`: 1 for intermediates, 14 for `report` and rendered docs. `setup` starts with `cleanup-actions-artifacts`, which deletes this repository's other artifacts once they are an hour old. The current run's artifacts stay, and so do `report` and `docs`.

`report` is last. It still runs when an earlier job fails or is skipped. It writes `build/report/index.md`.

Packages and images contain the tested build only: a binary or a container image. `.containerignore` keeps out `.claude/`, `CLAUDE.md`, `docs/`, and `data/`. Example data ships only from `examples/` when the path and the name say it is an example.

## This repository

| | |
| --- | --- |
| Image | `ghcr.io/rbe/reelbox` |
| Package | `rbe/reelbox` |
| Default branch | `main` |
| Toolchain | The tests run in `docker.io/library/python:3.13-slim` (`PYTHON_IMAGE`). The shell tests run in `docker.io/library/python:3.13`, which has bash, make, and git. The image is `python:3.13-slim-bookworm`. |
| Jobs | `setup`, `build`, `test`, `publish-container`, `report` |

Reelbox does not render docs, so there is no `docs` job. `build` and `test` both need `setup` and run together. `publish-container` needs `build` and `test`. It runs when `workflow_dispatch` selects `publish-container`. It runs on a push to `main` only when the repository variable `AUTO_PUBLISH` is `true`. A tag push does not publish. `report` is the last job. It runs after `publish-container` and still runs when that job is skipped or fails, and when an earlier job fails. It does not run when the workflow is cancelled.

`make build` runs `image-ci`. It builds the image with `YT_DLP_CHANNEL=$(CHANNEL)`, tags `reelbox:local` and `ghcr.io/rbe/reelbox`, runs the image with its default `--help`, and saves `build/image/reelbox-image.tar`. `./reelbox` runs `reelbox:local`, so `CI_IMAGE` is `reelbox:local`. `publish-container` loads that archive when the image is not in the local store, writes `build/publish-version.txt`, and pushes every line of `publish-tags`. It does not build again. Run `make login` before it.

The test job runs `make editorconfig`, `make format`, `make lint`, `make test`, `make integration`, and `make coverage`. `make integration` is `true`, because Reelbox has no integration entry.

The image pipeline has no npm job and no GitHub release. The shippable download output is the container image.

Tag `v1.0.0` on `main` only after this workflow is the workflow on `main`. Then start `publish-container` from the Actions tab. A tag push does not start a run, so the tag is not created from the pull request that adds the workflow.

## Divergences

Each entry names the shared rule, what differs, and why.

- Rule: the job graph includes `docs` beside `build` and `test`. Here: `SDLC_CI` has no `docs`, and the workflow has no `docs` job. Why: nothing in this repo renders documentation.
- Rule: pass only the tested artifact between jobs. Here: `setup` uploads `pydeps/`, the yt-dlp pin of the `Containerfile` and coverage, and `test` downloads it. Why: the unit tests import yt-dlp. The image installs its own yt-dlp from the `Containerfile` pin. If `pydeps/` is missing or has another pin, `make test` runs the setup step first.
- Rule: there is one workflow, `.github/workflows/ci.yml`. Here: `.github/workflows/publish-client.yml` publishes `@rbe/reelbox-client` to GitHub Packages on `workflow_dispatch` and tags `client-v*`. A push to `main` does not run it, and it does not publish the container image. Why: a depending app calls the HTTP API. The image jobs stay `setup`, `build`, `test`, `publish-container`, and `report`.
