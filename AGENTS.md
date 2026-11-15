# Reelbox

Reelbox downloads video, audio, and images with yt-dlp. The shippable output is the container image `ghcr.io/rbe/reelbox`.

The Makefile is the interface. A laptop and CI run the same targets. Workflow YAML calls `make`. Downloads and transcripts stay on `./reelbox`.

Podman is the only container engine. The host does not need Node. Building `@rbe/reelbox-client` needs Node. The HTTP API is `python3 -m server`. The contract is `shared/openapi.json`. The API has no authentication. Cookie files stay on the machine, in `$XDG_DATA_HOME/reelbox` or `~/.local/share/reelbox`. Config is `$XDG_CONFIG_HOME/reelbox` or `~/.config/reelbox`. The yt-dlp cache is `$XDG_CACHE_HOME/reelbox` or `~/.cache/reelbox`. `make install` copies `server/reelbox` to `~/.local/bin/reelbox` (`$PREFIX/bin/reelbox` when `PREFIX` is set). That copy does not need the checkout. `./reelbox` stays the checkout command. Downloads stay where `DOWNLOADS` says; unset, `./reelbox` uses the checkout `downloads/` directory and the installed command uses `~/downloads`.

Do not commit private data. Cookies, `downloads/`, and `.env` stay out of git. The image leaves out `.claude/`, `.cursor/`, `AGENTS.md`, and `docs/`. `.containerignore` keeps them out of the build.

`.github/workflows/ci.yml` is the image workflow. Its jobs are `setup`, `build`, `test`, `publish-container`, and `report`. There is no docs job, because this repo does not render docs. `.github/workflows/publish-client.yml` publishes `@rbe/reelbox-client` and is not an image job. `build` and `test` both need `setup` and run together. `publish-container` needs `build` and `test`. It runs on a push to `main` and when `workflow_dispatch` selects it. A tag push does not publish. `report` is the last job. It still runs when an earlier job fails or is skipped, and it does not run when the workflow is cancelled.

`publish-container` pushes `ghcr.io/rbe/reelbox` as `MAJOR.MINOR.PATCH-<run>`, and as `latest` on the default branch, when a `vMAJOR.MINOR.PATCH` tag is nearest. The version comes from `make version`: that tag, without the `v`, plus the GitHub run number. A nearer pre-release tag fails the publish. It will not invent a version. A manual publish from any other ref tags the version only and cleanup deletes nothing. After a default-branch push succeeds, the same job runs `cleanup-container-versions`, which keeps that run and the next-lower run number on that line, and leaves a version that still has `latest` or any tag other than `MAJOR.MINOR.PATCH-<run>`. A missing GHCR package is an empty list. A skipped or failed publish deletes nothing. `setup` starts with `cleanup-actions-artifacts`.

## Notes

- [BUGS.md](docs/BUGS.md)
- [WAVES.md](docs/WAVES.md)
- [FEATURES.md](docs/FEATURES.md)
- [docs/pipeline-rules.md](docs/pipeline-rules.md)

Skills:

- `.cursor/skills/plan/SKILL.md` — grill a change, then architecture that is not already here
- `.cursor/skills/develop/SKILL.md` — image, wrapper, plugins, config, and scripts
- `.cursor/skills/review/SKILL.md` — `make test`, the run report, and review
- `.cursor/skills/release/SKILL.md` — the image workflow, publish, and what the image build leaves out
