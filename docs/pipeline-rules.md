# Pipeline rules

The rules of the pipeline stand once, in the skills `r-project-setup` (the Make contract) and `r-github-pipeline` (the GitHub contract, the publish rules with `AUTO_PUBLISH`, versions, cleanup, and retention). This file does not repeat them. It holds only the facts of this repository and its divergences.

## This repository

| | |
| --- | --- |
| Image | `ghcr.io/rbe/reelbox` |
| Package | `rbe/reelbox` |
| Default branch | `main` |
| Toolchain | The tests run in `docker.io/library/python:3.13-slim` (`PYTHON_IMAGE`). The shell tests run in `docker.io/library/python:3.13`, which has bash, make, and git. The image is `python:3.13-slim-bookworm`. |
| Jobs | `setup`, `build`, `test`, `publish-container`, `report` |

Reelbox does not render docs, so there is no `docs` job. `build` and `test` both need `setup` and run together. `publish-container` needs `build` and `test`. It runs when `workflow_dispatch` selects `publish-container`. It runs on a push to `main` only when the repository variable `AUTO_PUBLISH` is `true`. A tag push does not publish. `report` is the last job. It runs after `publish-container` and still runs when that job is skipped or fails, and when an earlier job fails. It does not run when the workflow is cancelled.

`make build` runs `image-ci`. It builds the image with `YT_DLP_CHANNEL=$(CHANNEL)`, tags `reelbox:local` and `ghcr.io/rbe/reelbox`, runs the image with its default `--help`, and saves `build/image/reelbox-image.tar`. `./reelbox` runs `reelbox:local`, so `CI_IMAGE` is `reelbox:local`. `publish-container` does not push that archive. `PLATFORMS` defaults to `linux/amd64,linux/arm64`, so it runs `multiarch-host`, builds a manifest list from the `Containerfile`, writes `build/publish-version.txt`, and pushes every line of `publish-tags` with `podman manifest push --all`. Run `make login` before it.

The test job runs `make editorconfig`, `make format`, `make lint`, `make test`, `make integration`, and `make coverage`. `make integration` is `true`, because Reelbox has no integration entry.

The image pipeline has no npm job and no GitHub release. The shippable download output is the container image.

Tag `v1.0.0` on `main` only after this workflow is the workflow on `main`. Then start `publish-container` from the Actions tab. A tag push does not start a run, so the tag is not created from the pull request that adds the workflow.

## Divergences

Each entry names the shared rule, what differs, and why.

- Rule: the job graph includes `docs` beside `build` and `test`. Here: `SDLC_CI` has no `docs`, and the workflow has no `docs` job. Why: nothing in this repo renders documentation.
- Rule: pass only the tested artifact between jobs. Here: `setup` uploads `pydeps/`, the yt-dlp pin of the `Containerfile` and coverage, and `test` downloads it. Why: the unit tests import yt-dlp. The image installs its own yt-dlp from the `Containerfile` pin. If `pydeps/` is missing or has another pin, `make test` runs the setup step first.
- Rule: there is one workflow, `.github/workflows/ci.yml`. Here: `.github/workflows/publish-client.yml` publishes `@rbe/reelbox-client` to GitHub Packages on `workflow_dispatch` and tags `client-v*`. A push to `main` does not run it, and it does not publish the container image. Why: a depending app calls the HTTP API. The image jobs stay `setup`, `build`, `test`, `publish-container`, and `report`.
