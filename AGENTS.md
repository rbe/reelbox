# Reelbox

Reelbox downloads video, audio, and images with yt-dlp. The shippable output is the container image `ghcr.io/rbe/reelbox`.

The Makefile is the interface. A laptop and CI run the same targets. Workflow YAML calls `make`.

Podman is the only container engine. The image is `ghcr.io/rbe/reelbox`. The host does not need Node.

Do not commit private data. Cookies, `downloads/`, and `.env` stay out of git.

The image leaves out `.claude/`, `AGENTS.md`, and `docs/`.

`.github/workflows/ci.yml` is the only workflow. Its jobs are `setup`, `build`, `test`, `publish-container`, and `report`. `report` is the last job. It runs after `publish-container` and still runs when publish is skipped. A push to `master` or `main` runs `publish-container` for `ghcr.io/rbe/reelbox`. Any other branch stops before publish and still runs `report`. `workflow_dispatch` can start one job, including `publish-container`.

- [docs/pipeline-rules.md](docs/pipeline-rules.md)
- [BUGS.md](BUGS.md)
- [WAVES.md](WAVES.md)
- [FEATURES.md](FEATURES.md)
