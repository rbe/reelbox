# Reelbox

Reelbox downloads video, audio, and images with yt-dlp inside Podman. The shippable output is the container image `ghcr.io/rbe/reelbox`.

## Constraints

- The HTTP API is `python3 -m server`. The contract is `shared/openapi.json`. The API has no authentication.
- Building `@rbe/reelbox-client` needs Node. `.github/workflows/publish-client.yml` publishes that package. It is not an image job.
- Cookie files stay on the machine, in `$XDG_DATA_HOME/reelbox` or `~/.local/share/reelbox`. Config is `$XDG_CONFIG_HOME/reelbox` or `~/.config/reelbox`. The yt-dlp cache is `$XDG_CACHE_HOME/reelbox` or `~/.cache/reelbox`.
- `make install` copies `server/reelbox` to `~/.local/bin/reelbox`, or to `$PREFIX/bin/reelbox` when `PREFIX` is set. That copy does not need the checkout. `./reelbox` stays the checkout command.
- Downloads stay where `DOWNLOADS` says. If `DOWNLOADS` is unset, `./reelbox` uses the checkout `downloads/` directory and the installed command uses `~/downloads`.
- Do not commit private data. Cookies, `downloads/`, and `.env` stay out of git.
- `.containerignore` keeps `.claude/`, `CLAUDE.md`, and `docs/` out of the image build.
- `docs/pipeline-rules.md` holds the jobs, the publish rules, and the divergences of `.github/workflows/ci.yml`.
