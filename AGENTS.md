# Reelbox

Reelbox downloads video, audio, and images with yt-dlp. The shippable output is the container image `ghcr.io/rbe/reelbox`.

The Makefile is the interface. A laptop and CI run the same targets. Workflow YAML calls `make`.

Podman is the only container engine. The image is `ghcr.io/rbe/reelbox`. The host does not need Node.

Do not commit private data. Cookies, `downloads/`, and `.env` stay out of git.

Packages and images leave out `.claude/`, `AGENTS.md`, and `docs/`.

- [docs/pipeline-rules.md](docs/pipeline-rules.md)
- [BUGS.md](BUGS.md)
- [WAVES.md](WAVES.md)
- [FEATURES.md](FEATURES.md)
