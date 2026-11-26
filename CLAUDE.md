# Reelbox

Reelbox downloads video, audio, and images with yt-dlp inside Podman. The shippable output is the container image `ghcr.io/rbe/reelbox`.

`CLAUDE.md` is the only entry file. The skills are under `.claude/skills/`.

Stages, in order: `r-plan`, `r-develop`, `r-review`, `r-release`. A new or vague request starts at `r-plan`. A request that names a source file, a failing test, or a roadmap defect starts at `r-develop`. Other skills: `r-record`, `r-project-report`, `r-project-setup`, `r-github-pipeline`, `r-skills-review`, `r-component-upgrade`, `r-upgrade-python-components`, `r-upgrade-node-components`, `r-onboard`, `r-migrate-docs`, `r-system-state-report` (say `state report`), `r-board-merge-report`, `r-board-merge`. Language skills: `r-python`, `r-node`, `r-shell`. Subskills `r-plan` asks and `r-review` checks: `r-security`, `r-privacy`, `r-api-design`, `r-observability`, `r-performance`, `r-ux-ui-design`. A project skill is an extra name listed here. If `CLAUDE.md` lists a project skill `<project>-<stage>`, the stage reads it after its own steps. The addendum holds only what is true for that project. There is no project skill.

This project ships as a container image, with a manual publish.

The general rules, the Agents section, and the communication contract stand once, in `rules.md` of `r-project-setup`. The next line imports that file. Do not copy it here.

@.claude/skills/r-project-setup/rules.md

## Constraints

- The HTTP API is `python3 -m server`. The contract is `shared/openapi.json`. The API has no authentication.
- Building `@rbe/reelbox-client` needs Node. `.github/workflows/publish-client.yml` publishes that package. It is not an image job.
- Cookie files stay on the machine, in `$XDG_DATA_HOME/reelbox` or `~/.local/share/reelbox`. Config is `$XDG_CONFIG_HOME/reelbox` or `~/.config/reelbox`. The yt-dlp cache is `$XDG_CACHE_HOME/reelbox` or `~/.cache/reelbox`.
- `make install` copies `server/reelbox` to `~/.local/bin/reelbox`, or to `$PREFIX/bin/reelbox` when `PREFIX` is set. That copy does not need the checkout. `./reelbox` stays the checkout command.
- Downloads stay where `DOWNLOADS` says. If `DOWNLOADS` is unset, `./reelbox` uses the checkout `downloads/` directory and the installed command uses `~/downloads`.
- Do not commit private data. Cookies, `downloads/`, and `.env` stay out of git.
- `.containerignore` keeps `.claude/`, `CLAUDE.md`, and `docs/` out of the image build.
- `docs/pipeline-rules.md` holds the facts of this repository and the divergences of `.github/workflows/ci.yml`.
