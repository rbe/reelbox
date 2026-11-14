# Reelbox

Reelbox downloads video, audio, and images with yt-dlp. The shippable output is the container image `ghcr.io/rbe/reelbox`.

The Makefile is the interface. A laptop and CI run the same targets. Downloads and transcripts stay on `./reelbox`.

Podman runs `./reelbox`. The host does not need Node. Building `@rbe/reelbox-client` needs Node. The HTTP API is `python3 -m server`. The contract is `shared/openapi.json`. The API has no authentication. Cookie files stay on the machine.

Do not commit private data. Cookies, `downloads/`, and `.env` stay out of git.

Skills:

- `.cursor/skills/plan/SKILL.md` — grill a change, then architecture that is not already here
- `.cursor/skills/develop/SKILL.md` — image, wrapper, plugins, config, and scripts
- `.cursor/skills/review/SKILL.md` — `make test`, the run report, and review
- `.cursor/skills/release/SKILL.md` — the image workflow, publish, and what the image build leaves out
