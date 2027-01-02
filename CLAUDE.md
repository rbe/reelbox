# Reelbox

Reelbox downloads video, audio, and images with yt-dlp inside Podman. The shippable output is the container image `ghcr.io/rbe/reelbox`.

This project ships as a container image, with a manual publish.

@.claude/skills/r-project-setup/rules.md

## Constraints

- The HTTP API runs from the image with `make run`, on `https://127.0.0.1:8450`. The program is `python3 -m server`. The contract is `shared/openapi.json`. Without `ORGME_TOKEN_FILE` and without the login service `rbe/orgme-login` (its image on the machine, and the port 8450), the API has no authentication.
- Building `@rbe/reelbox-client` needs Node. `.github/workflows/publish-client.yml` publishes that package. It is not an image job.
- Cookie files stay on the machine, in `$XDG_DATA_HOME/reelbox` or `~/.local/share/reelbox`. Config is `$XDG_CONFIG_HOME/reelbox` or `~/.config/reelbox`. The yt-dlp cache is `$XDG_CACHE_HOME/reelbox` or `~/.cache/reelbox`.
- `make install` copies `server/reelbox` to `~/.local/bin/reelbox`, or to `$PREFIX/bin/reelbox` when `PREFIX` is set. That copy does not need the checkout. `./reelbox` stays the checkout command.
- Downloads stay where `DOWNLOADS` says. If `DOWNLOADS` is unset, `./reelbox` uses the checkout `downloads/` directory and the installed command uses `~/downloads`.
- Do not commit private data. Cookies, `downloads/`, and `.env` stay out of git.
- `.containerignore` keeps `.claude/`, `CLAUDE.md`, and `docs/` out of the image build.
- `docs/pipeline-rules.md` holds the facts of this repository and the divergences of `.github/workflows/ci.yml`.
