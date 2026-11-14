---
name: develop
description: Change the Reelbox image, the ./reelbox wrapper, yt-dlp plugins, config, or scripts. Use when implementing an agreed slice. Keep cookie values out of logs and command lines.
---

# Develop

Edit `server/image/`, `server/reelbox` (`./reelbox` runs it), `server/plugins/instagram-saved/`, `server/config/yt-dlp.conf`, or `scripts/`.

- In the Makefile, `CI=true` with `docker` on `PATH` selects Docker. Otherwise Podman when `podman` is on `PATH`. Otherwise Docker. GitHub Actions takes the first branch. `./reelbox` is the download and transcribe command.
- Pin yt-dlp with `ARG YT_DLP_VERSION` in `Containerfile`. `make setup` installs that pin and coverage into `pydeps/`. A newer extractor is `make build CHANNEL=nightly` or `make build ARGS="--build-arg YT_DLP_VERSION=..."`. Rebuild instead of letting yt-dlp self-update. `server/config/yt-dlp.conf` is the mounted defaults.
- Plugins install to `/etc/yt-dlp/plugins/instagram-saved/`. `yt-dlp --list-extractors` runs before plugins load. `./reelbox doctor` checks that path.
- Cookies are a Netscape jar, mode `600`, one site (Instagram, or a separate YouTube jar). `doctor` checks names and does not print values. The entrypoint copies `/cookies/cookies.txt` to `/tmp` because yt-dlp rewrites the jar on exit. The host file stays read-only. Do not put a password on the command line or in the image.
- `DOWNLOADS` selects the download directory and defaults to `downloads/` in the checkout. A leading `~` is the home directory. On a Podman machine the repo, the cookies, and that directory stay on a shared path (home, `/tmp`, `/private`, `/var/folders`).
- Whisper weights use the host Hugging Face hub cache (`~/.cache/huggingface/hub`, or `$XDG_CACHE_HOME/huggingface/hub`). `WHISPER_CACHE` points somewhere else.
- `scripts/move-instagram-lists-once.sh` is a one-time layout move. New behavior goes in the plugin or the wrapper.
- The release skill lists what the image build leaves out. Do not add those paths to the build context.
