# Reelbox

Reelbox downloads video, audio, and images with yt-dlp. The shippable output is the container image `ghcr.io/rbe/reelbox`.

The Makefile is the interface. A laptop and CI run the same targets. Workflow YAML calls `make`.

Podman is the only container engine. The image is `ghcr.io/rbe/reelbox`. The host does not need Node.

Do not commit private data. Cookies, `downloads/`, and `.env` stay out of git. `DOWNLOADS` selects that directory and defaults to `downloads/` in the checkout. A leading `~` is the home directory. Whisper weights use the host Hugging Face hub cache (`~/.cache/huggingface/hub`, or `$XDG_CACHE_HOME/huggingface/hub`), not a second copy in the repo. `WHISPER_CACHE` points somewhere else.

The image leaves out `.claude/`, `AGENTS.md`, and `docs/`.

`.github/workflows/ci.yml` is the only workflow. Its jobs are `setup`, `build`, `test`, `publish-container`, and `report`. `build` and `test` both need `setup` and run together. `publish-container` needs `build` and `test`. `report` is the last job. It runs after `publish-container` and still runs when publish is skipped or fails. A push to `master` or `main` runs `publish-container` for `ghcr.io/rbe/reelbox`. Any other branch stops before publish and still runs `report`. `workflow_dispatch` can start one job, including `publish-container`. There is no npm job, no GitHub release, and no docs render job.

## Notes

- [BUGS.md](docs/BUGS.md)
- [WAVES.md](docs/WAVES.md)
- [FEATURES.md](docs/FEATURES.md)
- [docs/pipeline-rules.md](docs/pipeline-rules.md)
