# Pipeline rules

The rules of the pipeline stand once, in the skills `r-project-setup` (the Make contract) and `r-github-pipeline` (the GitHub contract, the publish rules with `AUTO_PUBLISH`, versions, cleanup, and retention). This file does not repeat them. It holds only the facts of this repository and its divergences.

## This repository

| | |
| --- | --- |
| Image | `ghcr.io/rbe/reelbox` |
| Package | `rbe/reelbox` |
| Default branch | `main` |
| Toolchain | The unit tests and the shell tests run in `docker.io/library/python:3.13` (`PYTHON_IMAGE`), because the shell tests need bash, make, and git. The tests of client/ run in the full image `docker.io/library/node:24-bookworm`, because they start the Python server. The image starts from `docker.io/library/python:3.13-slim`, the Python image of RalfSkills. |
| Jobs | `setup`, `build`, `test`, `publish-container`, `report`, and `skills-update` (nightly) |
| Deps hand-over | `make setup` installs the yt-dlp pin of `server/image/requirements.txt` and coverage into `build/deps/`. `setup` uploads it as the artifact `deps`, and `build` and `test` download it. If `build/deps/` is missing or has another pin, `make test` runs the setup step first. |

`make run` serves the HTTP API from `localhost/reelbox:local` on `https://127.0.0.1:8450`. `HOST_PORT` is 8450 and `PORT`, the port in the container, is 8080. `make stop` removes the pod. `./reelbox api-run-args` prints the mounts, and `RUN_PREPARE` reads them ([ADR-2026-12-23-8ka](adr/ADR-2026-12-23-8ka.md)).

Reelbox does not render docs, so there is no `docs` job. `build` and `test` both need `setup` and run together. `publish-container` needs `build` and `test`. It runs when `workflow_dispatch` selects `publish-container`. It runs on a push to `main` only when the repository variable `AUTO_PUBLISH` is `true`. A tag push does not publish. `report` is the last job. It runs after `publish-container` and still runs when that job is skipped or fails, and when an earlier job fails. It does not run when the workflow is cancelled.

`make build` runs `image-ci`. It builds the image with `YT_DLP_CHANNEL=$(CHANNEL)`, tags only `localhost/reelbox:local` (never `ghcr.io/rbe/reelbox`), and runs the image with its default `--help`. `./reelbox` runs `localhost/reelbox:local`, the `LOCAL_IMAGE` default. `make publish-container` reads `PLATFORMS`, by default `linux/amd64,linux/arm64`. It runs `multiarch-host`, builds a manifest list from the `Containerfile`, writes `build/publish-version.txt`, and pushes every line of `publish-tags` with `podman manifest push --all`. Run `make login` before it.

The test job runs `make editorconfig`, `make format`, `make lint`, `make test`, `make integration`, and `make coverage`. `make integration` runs `make pod-test`. It builds the image, starts it in a test pod as `make run` does, and calls each command route from `tests/container/api_routes.py`. The pod has its own home in `build/pod-test/`, and a stub in the test stands for Instagram and YouTube.

The image pipeline has no npm job and no GitHub release. The shippable download output is the container image.

`TAG_VERSION_FILE` names `package.json`. After a merge to the default branch that raises the version there, the CI job `release-tag` creates the tag `vX.Y.Z`. The tag starts no workflow. A person starts `publish-container` from the Actions tab.

## Divergences

There is no divergence.
