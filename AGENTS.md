# Reelbox

Reelbox downloads video, audio, and images with yt-dlp. The shippable output is the container image `ghcr.io/rbe/reelbox`.

The Makefile is the interface. A laptop and CI run the same targets. Workflow YAML calls `make`.

Podman is the only container engine. The image is `ghcr.io/rbe/reelbox`. The host does not need Node.

Do not commit private data. Cookies, `downloads/`, and `.env` stay out of git. `DOWNLOADS` selects that directory and defaults to `downloads/` in the checkout. A leading `~` is the home directory. Whisper weights use the host Hugging Face hub cache (`~/.cache/huggingface/hub`, or `$XDG_CACHE_HOME/huggingface/hub`), not a second copy in the repo. `WHISPER_CACHE` points somewhere else.

The image leaves out `.claude/`, `AGENTS.md`, and `docs/`.

`.github/workflows/ci.yml` is the only workflow. Its jobs are `setup`, `build`, `test`, `publish-container`, and `report`. `build` and `test` both need `setup` and run together. `publish-container` needs `build` and `test`. `report` is the last job. It runs after `publish-container` and still runs when publish is skipped or fails. A push to `master` or `main` runs `publish-container` for `ghcr.io/rbe/reelbox`. Any other branch stops before publish and still runs `report`. `workflow_dispatch` can start one job, including `publish-container`. There is no npm job, no GitHub release, and no docs render job.

`publish-container` pushes `ghcr.io/rbe/reelbox` as `MAJOR.MINOR.PATCH-<run>` and `latest`. `MAJOR.MINOR.PATCH` is the nearest `vMAJOR.MINOR.PATCH` tag on the commit, with the leading `v` removed. `<run>` is the GitHub run number. If that commit has no `v*` tag, publish fails and will not invent a version. The job does not publish a sha tag or an edge tag. After the push succeeds, the same job runs `cleanup-package-versions`. That target keeps the current published package version and exactly one former, and deletes every older package version. If only one version exists, delete nothing. A skipped or failed publish deletes nothing. `latest` is a tag on that version, not another package version. Each job runs `cleanup-actions-artifacts` before it uploads. That target deletes image and pydeps artifacts that are at least one hour old. The current run's artifacts stay. New image and pydeps artifacts are kept for one day.

## Notes

- [BUGS.md](docs/BUGS.md)
- [WAVES.md](docs/WAVES.md)
- [FEATURES.md](docs/FEATURES.md)
- [docs/pipeline-rules.md](docs/pipeline-rules.md)
