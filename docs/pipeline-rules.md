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

`setup` has no `needs`. It installs the pinned yt-dlp and coverage into `pydeps/` and uploads that archive. `build` and `test` both need `setup`, so they run together after `setup`. `test` does not need `build`. `build` tags `ghcr.io/rbe/reelbox` and uploads `dist/image.tar`. It does not download `pydeps/`. `test` downloads the `pydeps` archive when `setup` succeeded. `publish-container` needs `build` and `test`. It downloads that image archive and pushes the name in `dist/image-ref`. `report` needs `setup`, `build`, `test`, and `publish-container`. It runs after `publish-container` and still runs when that job is skipped or fails.

The published archive is the image `build` saved. `.dockerignore` and `.containerignore` keep out `.claude/`, `AGENTS.md`, `docs/`, and other instruction or private files. The report artifact leaves that archive in the `image` artifact.

## Runs

A push to `master` or `main` runs `publish-container` for `ghcr.io/rbe/reelbox` after `build` and `test` succeed. Any other branch stops before publish and still runs `report`. `workflow_dispatch` can start one job on the chosen branch, including `publish-container`, and that manual publish is allowed to push. Choosing `publish-container` also runs `setup`, `build`, and `test`, pushes the tested image, then runs `report`. Choosing `report` runs `report` after the other jobs are finished or skipped. Latest major versions of GitHub Actions.

## Report and test

`test` writes unittest output, a coverage report, `coverage.xml`, and the shell-script logs. It keeps going after a failed command so the other results still exist, and the job fails if any command failed. `report` writes `reports/report.txt` and uploads that directory as the `report` artifact. Open `report.txt` for the quality and the process of the run:

- make output from `setup`, `build`, `test`, and `publish-container`
- script output from the shell tests
- unittest results
- coverage text and `coverage.xml`
- publish results: image name, tags, digest when the push printed one, whether the image was pushed, skipped, or failed, and why
- the run's ref, commit, event, workflow version, and each job result

`report` still runs when `publish-container` is skipped or fails, and when an earlier job fails, so the artifact explains that run. It does not run when the workflow is cancelled.

## Names

Workflow-level variables hold the container image name and the version, so a rename happens in one place. The image is `ghcr.io/rbe/reelbox`. An empty version uses the commit SHA.
