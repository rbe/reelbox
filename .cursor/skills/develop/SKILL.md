---
name: develop
description: Change the Reelbox image, the ./reelbox wrapper, yt-dlp plugins, config, or scripts. Use when implementing an agreed slice. Keep cookie values out of logs and command lines.
---

# Develop

Edit the image, `./reelbox`, `plugins/instagram-saved/`, `config/yt-dlp.conf`, or `scripts/`.

- In the Makefile, `CI=true` with `docker` on `PATH` selects Docker. Otherwise Podman when `podman` is on `PATH`. Otherwise Docker. GitHub Actions takes the first branch. `./reelbox` is the download and transcribe command.
- Pin yt-dlp with `ARG YT_DLP_VERSION` in `Containerfile`. `make setup` installs that pin and coverage into `pydeps/`. A newer extractor is `make build CHANNEL=nightly` or `make build ARGS="--build-arg YT_DLP_VERSION=..."`. Rebuild instead of letting yt-dlp self-update. `config/yt-dlp.conf` is the mounted defaults.
- Plugins install to `/etc/yt-dlp/plugins/instagram-saved/`. `yt-dlp --list-extractors` runs before plugins load. `./reelbox doctor` checks that path.
- Cookies are a Netscape jar, mode `600`, one site (Instagram, or a separate YouTube jar). `doctor` checks names and does not print values. The entrypoint copies `/cookies/cookies.txt` to `/tmp` because yt-dlp rewrites the jar on exit. The host file stays read-only. Do not put a password on the command line or in the image.
- `DOWNLOADS` selects the download directory and defaults to `downloads/` in the checkout. A leading `~` is the home directory. On a Podman machine the repo, the cookies, and that directory stay on a shared path (home, `/tmp`, `/private`, `/var/folders`).
- New Instagram saved files land in `downloads/instagram/<you>/Posts by <username>/saved videos`, or `Posts by <username>/<collection>/saved videos` when a list is named. Images use `saved images`. The folder is the username, not the display name. The name is plural `Posts by`. `Post by` is that same folder. On `main`, `./reelbox` and the saved plugin still write `<you>/saved videos` and `<you>/<collection>/videos`. The sibling branch that edits `reelbox` and `plugins/instagram-saved/` owns that change.
- Whisper weights use the host Hugging Face hub cache. `WHISPER_CACHE` overrides that directory. Otherwise it is `HF_HUB_CACHE` or `HUGGINGFACE_HUB_CACHE`, else `$HF_HOME/hub`, else `$XDG_CACHE_HOME/huggingface/hub`, else `~/.cache/huggingface/hub`.
- `scripts/move-instagram-lists-once.sh` is a one-time layout move. New behavior goes in the plugin or the wrapper.
- The release skill lists what the image build leaves out. Do not add those paths to the build context.
