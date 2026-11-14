# Pipeline rules

The shared part is the same in every repository. Change it everywhere or nowhere. This repository's facts go under "This repository" and "Divergences".

## Shared rules

The Makefile is the interface. A laptop and CI run the same targets, and a target does the same thing in both places. The workflow calls `make` and moves artifacts. It holds no other logic. Podman is the only container engine. The toolchain runs in a pinned image, so the host needs make, Podman, git, and gh.

`sdlc.mk` at the repository root is the shared makefile. It is byte-identical to the canonical copy. The project Makefile sets `IMAGE`, `PACKAGE`, and `KEEP_VERSIONS`, includes `sdlc.mk`, and defines the project targets.

There is one workflow, `.github/workflows/ci.yml`. Jobs, in order: `setup`, then `build`, `test`, and `docs` beside each other, then `publish-container` (needs `build` and `test`), then `report`. A repository that ships a release asset adds `publish-github`, which also needs `build` and `test`. Each job runs the make target with its name.

`publish-*` runs on a push to the default branch and when `workflow_dispatch` selects it. A tag push does not start a run. Any other branch runs through `report` and does not publish. A manual publish runs `build` and `test` first. In-progress runs are cancelled only off the default branch.

The published version is the nearest `vMAJOR.MINOR.PATCH` tag, without the `v`, plus `-` and the GitHub run number. A default-branch publish also tags `latest`, then keeps that run and the next-lower run number on the same `MAJOR.MINOR.PATCH` line. A manual publish from any other ref tags the version only: it does not move `latest` and cleanup deletes nothing. There is no `edge`, `sha-*`, or bare version tag. No such tag, or a nearer pre-release tag, fails the publish. Cleanup does not delete a GHCR version that still carries `latest` or any tag other than `MAJOR.MINOR.PATCH-<run>`. A missing GHCR package (HTTP 404) is an empty list, so the first publish's cleanup does not fail the job. A skipped or failed publish deletes nothing.

Every upload sets `retention-days`: 1 for intermediates, 14 for `report` and rendered docs. `setup` starts with `cleanup-actions-artifacts`, which deletes this repository's other artifacts once they are an hour old. The current run's artifacts stay, and so do `report` and `docs`.

`report` is last. It still runs when an earlier job fails or is skipped. It writes `build/report/index.md`.

Packages and images contain the tested build only. `.containerignore` keeps out `.claude/`, `.cursor/`, `AGENTS.md`, `CLAUDE.md`, and `docs/`.

## This repository

| | |
| --- | --- |
| Image | `ghcr.io/rbe/reelbox` |
| Package | `rbe/reelbox` |
| Default branch | `main` |
| Toolchain | Host Python 3.13 for the tests. The image is `python:3.13-slim-bookworm`. |
| Jobs | `setup`, `build`, `test`, `publish-container`, `report` |

Reelbox does not render docs, so there is no `docs` job. `build` and `test` both need `setup` and run together. `publish-container` needs `build` and `test`. It runs on a push to `main` and when `workflow_dispatch` selects `publish-container`. A tag push does not publish. `report` is the last job. It runs after `publish-container` and still runs when that job is skipped or fails, and when an earlier job fails. It does not run when the workflow is cancelled.

`make build` tags `reelbox:local` and always saves `build/image/reelbox-image.tar`. `make login` logs Podman in to ghcr.io with `REGISTRY_USER` and `REGISTRY_TOKEN`. The workflow calls that target. It does not run Podman itself. `publish-container` loads that archive, writes `build/publish-version.txt`, and pushes every line of `publish-tags`. On the default branch those lines are `MAJOR.MINOR.PATCH-<run>` and `latest`. A manual publish from any other ref pushes the version only. It does not build again. Run `make login` before it. `make version` prints that version. A nearer pre-release tag fails the publish and will not invent a version. When no `v[0-9]*` tag exists and the clone is not shallow, the tag is the full commit SHA, and on the default branch `latest` is that same image. The job does not publish an edge tag. `latest` is a tag on that version, not another package version.

After that push succeeds, the same job runs `make cleanup-container-versions`. On the default branch that target keeps the published run and exactly one former: the next-lower run number on that `MAJOR.MINOR.PATCH` line. It leaves a version that still has `latest` or any tag other than `MAJOR.MINOR.PATCH-<run>`. A missing GHCR package is an empty list. Off the default branch it deletes nothing. If only one version exists, delete nothing. A skipped or failed publish deletes nothing. `setup` is the only job that runs `make cleanup-actions-artifacts`, and that is its first `make` step, before any upload. The current run's artifacts stay. `report` and `docs` stay until retention. Intermediates `image`, `pydeps`, and `report-*` are kept for 1 day. `report` is kept for 14.

The image pipeline has no npm job and no GitHub release. The shippable download output is the container image.

Tag `v1.0.0` on `main` only after this workflow is the workflow on `main`. Then start `publish-container` from the Actions tab. A tag push does not start a run, so the tag is not created from the pull request that adds the workflow.

## Divergences

Each entry names the shared rule, what differs, and why.

- Rule: the job graph includes `docs` beside `build` and `test`. Here: `SDLC_CI` is `setup build test report`, and the workflow has no `docs` job. Why: nothing in this repo renders documentation. `docs/BUGS.md`, `docs/WAVES.md`, `docs/FEATURES.md`, and this file are the backlog and the rules, not a site.
- Rule: the toolchain runs in a pinned image, and the host needs make, Podman, git, and gh. Here: the tests install the pinned yt-dlp and coverage with host Python 3.13 (`PYTHON_VERSION` in the workflow). `make setup` uses `python3.13` when it is on `PATH`, otherwise the GitHub toolcache copy under `/opt/hostedtoolcache/Python/3.13.*`, otherwise `python3`. Why: the checks import the plugins on the host. A second image for that costs more than it gains. ubuntu-26.04's default `python3` is 3.14, so setup does not use that default when 3.13 is installed. The published image stays `python:3.13-slim-bookworm`.
- Rule: pass a `deps` archive between jobs. Here: the archive is `pydeps/`, the pinned yt-dlp and coverage. `build` does not download it. `test` does. Why: only the tests import those packages. The image installs its own yt-dlp from the `Containerfile` pin.
- Rule: no `vMAJOR.MINOR.PATCH` tag fails the publish, and there is no sha tag. Here: `make version` still fails and does not invent a number. `publish-container` uses that version when a strict tag is nearest. A nearer pre-release still fails. When no `v[0-9]*` tag exists and the clone is not shallow, the pushed tag is the full commit SHA. On the default branch it also pushes `latest`. A non-default ref pushes the SHA only, and cleanup deletes nothing. `cleanup-container-versions` accepts that SHA as the current package version. A SHA is not a `MAJOR.MINOR.PATCH` line, so there is no next-lower run to keep. `sdlc.mk` is unchanged. Why: a push to main with no version tag never reached package cleanup.
- Rule: there is one workflow, `.github/workflows/ci.yml`. Here: `.github/workflows/publish-client.yml` publishes `@rbe/reelbox-client` to GitHub Packages on `workflow_dispatch` and tags `client-v*`. A push to `main` does not run it, and it does not publish the container image. Why: a depending app calls the HTTP API. The image jobs stay `setup`, `build`, `test`, `publish-container`, and `report`.
