---
name: release
description: Publish ghcr.io/rbe/reelbox or change the one workflow, the Makefile pipeline targets, or the image ignore files. Use when editing .github/workflows/ci.yml, publish tags, or artifact cleanup.
---

# Release

`.github/workflows/ci.yml` is the image workflow. Jobs, in order: `setup`, `build`, `test`, `publish-container`, `report`. Each job calls the Makefile target with the same name. `report` is the last job. It runs after `publish-container` and still runs when that job is skipped or fails. It still runs when publish is skipped, and when an earlier job fails. It does not run when the workflow is cancelled.

The image pipeline has no npm job, no GitHub release, and no docs render job. `.github/workflows/publish-client.yml` publishes `@rbe/reelbox-client` on `workflow_dispatch` and tags `client-v*`. It is not an image job, and it does not invent a version.

## Artifacts

Pass artifacts between jobs. Do not repeat a job's work in a later job. A job that can run once its own inputs exist runs beside the others.

`setup` has no `needs`. It installs the pinned yt-dlp and coverage into `pydeps/` and uploads that archive. `build` and `test` both need `setup`, so they run together after `setup`. `test` does not need `build`. `build` tags the archive and uploads `dist/image.tar`. It does not download `pydeps/`. `test` downloads the `pydeps` archive when `setup` succeeded. `publish-container` needs `build` and `test`. It downloads that image archive and pushes `MAJOR.MINOR.PATCH-<run>` and `latest`. `report` needs `setup`, `build`, `test`, and `publish-container`.

The published archive is the image `build` saved. `.dockerignore` and `.containerignore` stay byte-identical. They keep out `.claude/`, `.cursor/`, `AGENTS.md`, `docs/`, other markdown, `secrets/`, `tests/`, and private files. The report artifact leaves that archive in the `image` artifact. `image` and `pydeps` are kept for one day. The image archive is hundreds of megabytes, and a longer keep fills Actions storage. Each job runs `make cleanup-actions-artifacts` before it uploads. That target deletes `image` and `pydeps` artifacts that are at least one hour old. The current run's artifacts stay.

## Runs

A push to `master` or `main` runs `publish-container` for `ghcr.io/rbe/reelbox` after `build` and `test` succeed. Any other branch stops before publish and still runs `report`. `workflow_dispatch` can start one job on the chosen branch, including `publish-container`, and that manual publish is allowed to push. Choosing `publish-container` also runs `setup`, `build`, and `test`, pushes the tested image, then runs `report`. Choosing `report` runs `report` after the other jobs are finished or skipped. Use the latest major versions of GitHub Actions, the majors `tests/test_pipeline.sh` names.

## Published tags

`publish-container` pushes `ghcr.io/rbe/reelbox` as `MAJOR.MINOR.PATCH-<run>` and `latest`. `MAJOR.MINOR.PATCH` is the nearest `vMAJOR.MINOR.PATCH` tag on the commit, with the leading `v` removed. `<run>` is the GitHub run number. If that commit has no `v*` tag, publish fails and will not invent a version. The job does not publish a sha tag or an edge tag. `latest` is a tag on that version, not another package version.

After that push succeeds, the same job runs `make cleanup-package-versions`. That target keeps the current published package version and exactly one former, and deletes every older package version of `ghcr.io/rbe/reelbox`. If only one version exists, delete nothing. A skipped or failed publish deletes nothing. Cleanup uses the `GITHUB_TOKEN` already used to publish. It is not a separate job.

## Names

The workflow variable `IMAGE_NAME` is the container image name, so a rename happens in one place. The image is `ghcr.io/rbe/reelbox`. The published version is not a workflow input. It is the nearest `vMAJOR.MINOR.PATCH` tag plus the GitHub run number.

`publish-container` loads `dist/image.tar` and does not build again. The review skill lists what `reports/report.txt` contains. Change this skill and `tests/test_pipeline.sh` in the same commit when these sentences move.
