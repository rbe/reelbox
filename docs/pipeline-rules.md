# Pipeline rules

The rules of the pipeline stand once, in the skills `r-project-setup` (the Make contract) and `r-github-pipeline` (the GitHub contract, the publish rules with `AUTO_PUBLISH`, versions, cleanup, and retention). This file does not repeat them. It holds only the facts of this repository and its divergences.

## This repository

| | |
| --- | --- |
| Image | `ghcr.io/rbe/reelbox` |
| Package | `rbe/reelbox` |
| Default branch | `main` |
| Toolchain | The unit tests and the shell tests run in `docker.io/library/python:3.13` (`PYTHON_IMAGE`), because the shell tests need bash, make, and git. The image starts from `docker.io/library/python:3.13-slim`, the Python image of RalfSkills. |
| Jobs | `setup`, `build`, `test`, `publish-container`, `report`, `skills-update` (nightly), and `yt-dlp-update` (nightly) |
| Deps hand-over | `make setup` installs the yt-dlp pin and coverage into `build/deps/`. `setup` uploads it as the artifact `deps`, and `build` and `test` download it. If `build/deps/` is missing or has another pin, `make test` runs the setup step first. |

Reelbox does not render docs, so there is no `docs` job. `build` and `test` both need `setup` and run together. `publish-container` needs `build` and `test`. It runs when `workflow_dispatch` selects `publish-container`. It runs on a push to `main` only when the repository variable `AUTO_PUBLISH` is `true`. A tag push does not publish. `report` is the last job. It runs after `publish-container` and still runs when that job is skipped or fails, and when an earlier job fails. It does not run when the workflow is cancelled.

`make build` runs `image-ci`. It builds the image with `YT_DLP_CHANNEL=$(CHANNEL)`, tags `localhost/reelbox:local` and `localhost/reelbox:VERSION` (never `ghcr.io/rbe/reelbox`), runs the image with its default `--help`, and saves `build/image/reelbox-image.tar`. `./reelbox` runs `localhost/reelbox:local`, the `LOCAL_IMAGE` default. `publish-container` does not push that archive. `PLATFORMS` defaults to `linux/amd64,linux/arm64`, so it runs `multiarch-host`, builds a manifest list from the `Containerfile`, writes `build/publish-version.txt`, and pushes every line of `publish-tags` with `podman manifest push --all`. Run `make login` before it.

The test job runs `make editorconfig`, `make format`, `make lint`, `make test`, `make integration`, and `make coverage`. `make integration` is `true`, because Reelbox has no integration entry.

The image pipeline has no npm job and no GitHub release. The shippable download output is the container image.

Tag `v1.0.0` on `main` only after this workflow is the workflow on `main`. Then start `publish-container` from the Actions tab. A tag push does not start a run, so the tag is not created from the pull request that adds the workflow.

## Divergences

Each entry names the shared rule, what differs, and why.

### The host port of the HTTP API

- Shared rule: `make run` and the launcher bind `HOST_PORT`, which the project sets in its `Makefile` (R-115 of RalfSkills).
- Difference: the `Makefile` sets no `HOST_PORT`. The HTTP API `python3 -m server` runs on the host and binds `127.0.0.1:8450`. `HOST_PORT` in `server/subsystem.py` holds 8450, and `REELBOX_HTTP_PORT` changes it.
- Why: the API runs `./reelbox` commands on the host, and each command starts its own container with Podman. No other project uses host port 8450.

### The job `yt-dlp-update`

- Shared rule: the jobs of `r-github-pipeline` are `setup`, `build`, `test`, `publish-container`, `skills-update`, and `report`.
- Difference: this repository has the extra job `yt-dlp-update`. It runs on the same schedule `17 5 * * *` as `skills-update` and on `workflow_dispatch` with the job `yt-dlp-update`. It needs no other job, `report` does not wait for it, and `setup` and `report` skip it like they skip `skills-update`.
- Why: the Containerfile pins yt-dlp, and the pin goes stale ([ADR-0006](adr/ADR-0006.md)). A nightly check finds a new stable release without a human watching PyPI.
- Step: `make yt-dlp-update-ci`. It reads `YT_DLP_PYPI_URL` (default `https://pypi.org/pypi/yt-dlp/json`) through `scripts/yt_dlp_release.py`. A stable release has no `.dev`, `a`, `b`, or `rc` part, and a yanked release does not count.
- Result: if the newest stable release is newer than `ARG YT_DLP_VERSION`, the target force-pushes the branch `yt-dlp-update` (`YT_DLP_UPDATE_BRANCH`) with the new pin in the `Containerfile` and the `README.md`. It then opens the pull request `Update yt-dlp to <version>`, or updates the open one. With `SKILLS_TOKEN` the push starts CI. Without it, the target dispatches `ci.yml` on the branch with the job `report`, like `skills-update-ci`.
- No auto-merge: a human reads the yt-dlp release notes and merges the pull request.
- Permissions and tokens: the same as `skills-update` (`contents`, `pull-requests`, and `actions` write; the optional secret `SKILLS_TOKEN`). The job needs no `checks: read`.
