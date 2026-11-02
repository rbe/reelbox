# Pipeline rules

Locked 30 Oct 2026. Reelbox keeps a job only when this repo has that output.

## One workflow

One GitHub workflow file, `.github/workflows/ci.yml`. Jobs, in order:

- `setup`
- `build`
- `test`
- `report`
- `publish-container`

A job calls the Makefile target with the same name.

## Artifacts

Pass artifacts between jobs. Do not repeat a job's work in a later job. A job that can run once its own inputs exist runs beside the others.

`setup` and `build` have no `needs`, so a push starts them together. `setup` installs the pinned yt-dlp and coverage into `pydeps/` and uploads that archive. `build` tags `ghcr.io/rbe/reelbox` and uploads `dist/image.tar`. `test` needs `setup` and downloads the `pydeps` archive when `setup` succeeded. `report` needs `test`. `publish-container` needs `build`, `test`, and `report`. It downloads that image archive and pushes the name in `dist/image-ref`.

The published archive is the image `build` saved. `.dockerignore` and `.containerignore` keep out `.claude/`, `AGENTS.md`, `docs/`, and other instruction or private files.

## Runs

A push to `master` or `main` runs `publish-container` for `ghcr.io/rbe/reelbox` after `build` and `test` succeed and `report` succeeds or is skipped. Any other branch stops before publish. `workflow_dispatch` can start one job on the chosen branch, including `publish-container`, and that manual publish is allowed to push. Choosing `publish-container` also runs `setup`, `build`, and `test`, then `report` when report files exist. Latest major versions of GitHub Actions.

## Report and test

`test` writes a coverage report and test output. `report` collects those artifacts and skips when none exist. Choosing `report` starts that job only after `test` has succeeded and recorded that report files exist.

## Names

Workflow-level variables hold the container image name and the version, so a rename happens in one place. The image is `ghcr.io/rbe/reelbox`. An empty version uses the commit SHA.
