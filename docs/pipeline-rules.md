# Pipeline rules

Locked 30 Oct 2026. Reelbox keeps a job only when this repo has that output.

## One workflow

One GitHub workflow file, `.github/workflows/ci.yml`. Jobs, in order:

- `setup`
- `build`
- `test`
- `publish-container`
- `report`

A job calls the Makefile target with the same name. `report` is the last job. The shippable output is the container image. There is no npm job, no GitHub release, and no docs render job.

## Artifacts

Pass artifacts between jobs. Do not repeat a job's work in a later job. A job that can run once its own inputs exist runs beside the others.

`setup` has no `needs`. It installs the pinned yt-dlp and coverage into `pydeps/` and uploads that archive. `build` and `test` both need `setup`, so they run together after `setup`. `test` does not need `build`. `build` tags `ghcr.io/rbe/reelbox` and uploads `dist/image.tar`. It does not download `pydeps/`. `test` downloads the `pydeps` archive when `setup` succeeded. `publish-container` needs `build` and `test`. It downloads that image archive and pushes `MAJOR.MINOR.PATCH-<run>` and `latest`. `report` needs `setup`, `build`, `test`, and `publish-container`. It runs after `publish-container` and still runs when that job is skipped or fails.

The published archive is the image `build` saved. `.dockerignore` and `.containerignore` keep out `.claude/`, `AGENTS.md`, `docs/`, and other instruction or private files. The report artifact leaves that archive in the `image` artifact. `image` and `pydeps` are kept for one day. The image archive is hundreds of megabytes, and a longer keep fills Actions storage. Each job runs `make cleanup-actions-artifacts` before it uploads. That target deletes `image` and `pydeps` artifacts that are at least one hour old. The current run's artifacts stay.

## Runs

A push to `master` or `main` runs `publish-container` for `ghcr.io/rbe/reelbox` after `build` and `test` succeed. Any other branch stops before publish and still runs `report`. `workflow_dispatch` can start one job on the chosen branch, including `publish-container`, and that manual publish is allowed to push. Choosing `publish-container` also runs `setup`, `build`, and `test`, pushes the tested image, then runs `report`. Choosing `report` runs `report` after the other jobs are finished or skipped. Latest major versions of GitHub Actions.

## Report and test

`test` writes unittest output, a coverage report, `coverage.xml`, and the shell-script logs. It keeps going after a failed command so the other results still exist, and the job fails if any command failed. `report` writes `reports/report.txt` and uploads that directory as the `report` artifact. Open `report.txt` for the quality and the process of the run:

- make output from `setup`, `build`, `test`, and `publish-container`
- script output from the shell tests
- unittest results
- coverage text and `coverage.xml`
- publish results: image name, tags, digest when the push printed one, whether the image was pushed, skipped, or failed, why, and how many package versions cleanup kept and deleted
- the run's ref, commit, event, workflow version, and each job result

`report` still runs when `publish-container` is skipped or fails, and when an earlier job fails, so the artifact explains that run. It does not run when the workflow is cancelled.

## Published tags

`publish-container` pushes `ghcr.io/rbe/reelbox` as `MAJOR.MINOR.PATCH-<run>` and `latest`. `MAJOR.MINOR.PATCH` is the nearest `vMAJOR.MINOR.PATCH` tag on the commit, with the leading `v` removed. `<run>` is the GitHub run number. If that commit has no `v*` tag, publish fails and will not invent a version. The job does not publish a sha tag or an edge tag. `latest` is a tag on that version, not another package version.

After that push succeeds, the same job runs `make cleanup-package-versions`. That target keeps the current published package version and exactly one former, and deletes every older package version of `ghcr.io/rbe/reelbox`. If only one version exists, delete nothing. A skipped or failed publish deletes nothing. Cleanup uses the `GITHUB_TOKEN` already used to publish. It is not a separate job.

## Names

The workflow variable `IMAGE_NAME` is the container image name, so a rename happens in one place. The image is `ghcr.io/rbe/reelbox`. The published version is not a workflow input. It is the nearest `vMAJOR.MINOR.PATCH` tag plus the GitHub run number.
