---
name: develop
description: Change the Reelbox image, the ./reelbox wrapper, yt-dlp plugins, config, or scripts. Use when implementing an agreed slice. Keep cookie values out of logs and command lines.
---

# Develop

Edit `server/image/`, `server/reelbox` (`./reelbox` runs it), `server/plugins/instagram-saved/`, `server/config/yt-dlp.conf`, or `scripts/`.

- Podman is the only container engine. `make build` and `./reelbox` both use it. `./reelbox` is the download and transcribe command.
- Pin yt-dlp with `ARG YT_DLP_VERSION` in `Containerfile`. `make setup` installs that pin and coverage into `pydeps/`. A newer extractor is `make build CHANNEL=nightly` or `make build ARGS="--build-arg YT_DLP_VERSION=..."`. Rebuild instead of letting yt-dlp self-update. `server/config/yt-dlp.conf` is the shipped template. The first run copies it to `$XDG_CONFIG_HOME/reelbox/yt-dlp.conf` or `~/.config/reelbox/yt-dlp.conf`, and that file is what gets mounted.
- Settings that used to live in a checkout `.env` are `$XDG_CONFIG_HOME/reelbox/env` or `~/.config/reelbox/env`. The checkout file still applies when the config file is absent.
- Plugins install to `/etc/yt-dlp/plugins/instagram-saved/`. `yt-dlp --list-extractors` runs before plugins load. `./reelbox doctor` checks that path.
- Cookies are Netscape jars, mode `600`, one site each. Instagram is `$XDG_DATA_HOME/reelbox/instagram/cookies.txt` or `~/.local/share/reelbox/instagram/cookies.txt`. YouTube is `$XDG_DATA_HOME/reelbox/youtube/cookies.txt` or `~/.local/share/reelbox/youtube/cookies.txt`. Instagram commands use the Instagram jar. YouTube commands use the YouTube jar. `download` and `run` pick the jar from the URL, or from the name `instagram` or `youtube`, and fail when the provider is unknown. A single `cookies.txt` in that data directory or in `secrets/` is used for both until it is split. `doctor` checks names and does not print values. The entrypoint copies `/cookies/cookies.txt` to `/tmp` because yt-dlp rewrites the jar on exit. The host file stays read-only. Do not put a password on the command line or in the image.
- Reelbox's own cache is `$XDG_CACHE_HOME/reelbox` or `~/.cache/reelbox`, mounted as the container cache. The entrypoint creates that directory from `XDG_CACHE_HOME`.
- The command Reelbox installs for itself is `~/.local/bin/reelbox`. This repo has no XDG user-bin variable. The launcher runs `server/reelbox` in the checkout.
- `DOWNLOADS` selects the download directory and defaults to `downloads/` in the checkout. A leading `~` is the home directory. Do not move that library into the config directory. On a Podman machine the repo, the cookies, and that directory stay on a shared path (home, `/tmp`, `/private`, `/var/folders`).
- New Instagram saved files land in `downloads/instagram/<you>/Posts by <username>/saved videos`, or `Posts by <username>/<collection>/saved videos` when a list is named. Images use `saved images`. The folder is the username, not the display name. The name is plural `Posts by`. `Post by` is that same folder.
- Whisper weights use the host Hugging Face hub cache, not `~/.cache/reelbox`. `WHISPER_CACHE` overrides that directory. Otherwise it is `HF_HUB_CACHE` or `HUGGINGFACE_HUB_CACHE`, else `$HF_HOME/hub`, else `$XDG_CACHE_HOME/huggingface/hub`, else `~/.cache/huggingface/hub`.
- `scripts/move-instagram-lists-once.sh` is a one-time layout move. New behavior goes in the plugin or the wrapper.
- The release skill lists what the image build leaves out. Do not add those paths to the build context.
