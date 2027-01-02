# Glossary

Each row is one term that the user and the agents use for one thing. `r-record` writes each row. The communication contract says when an agent reads this file.

| Term | Meaning | Path |
| --- | --- | --- |
| account plugin | The yt-dlp plugin behind `./reelbox instagram-account`, which reads the posts or reels of one Instagram account. | `server/plugins/instagram-saved/yt_dlp_plugins/extractor` |
| ADR | An architecture decision record: one file that states a rule for every change, with the reason. | `docs/adr/` |
| allowed hosts | The list of hosts that a download job may reach. It starts empty, and the owner adds each host. | `server/allowed_hosts.py` |
| board | The files that record open work and rules: the roadmap, the ADRs, the history files, and the glossary. | `docs/` |
| CI | Continuous integration: the GitHub Actions workflow that calls the Make targets of the installed `sdlc.mk`. | `.github/workflows/ci.yml` |
| client | The package `@rbe/reelbox-client`, which `publish-client.yml` builds from the contract and publishes. | `client/src/index.ts` |
| config directory | The directory `$XDG_CONFIG_HOME/reelbox` or `~/.config/reelbox`, which holds the settings file `env` and `yt-dlp.conf`. | `server/reelbox` |
| contract | The file `shared/openapi.json`, which describes each route, each body, and each status of the HTTP API. | `shared/openapi.json` |
| cookie jar | A Netscape cookie file of mode `600` that holds the login of one site, one jar for each provider. | `secrets/cookies.txt.example` |
| doctor | The command `./reelbox doctor`, which checks Podman, the cookie jars, ffmpeg, deno, and the plugins on this machine. | `server/reelbox` |
| download archive | The file `.archive.txt` under `downloads/instagram/` or `downloads/youtube/` that lists downloaded ids so that a later run skips them. | `server/reelbox` |
| DOWNLOADS | The environment variable that selects the download directory; unset, it is `downloads/` in the checkout or `~/downloads` for the installed command. | `server/reelbox` |
| entrypoint | The script that runs inside the container and starts yt-dlp with a copy of the cookie jar, or the HTTP API when `PORT` or `ORGME_SUBSYSTEM_DIR` is set. | `server/image/entrypoint.py` |
| gate | One of the six checks `make editorconfig`, `make format`, `make lint`, `make test`, `make integration`, and `make coverage`. | `Makefile` |
| history file | The record of one closed task: what each stage did and what each gate returned. | `docs/history/` |
| HTTP API | The server that `make run` starts from the image; the contract file describes it, and it has no authentication without `ORGME_TOKEN_FILE` and without the login service. | `server/api.py` |
| image | The container image `ghcr.io/rbe/reelbox`, which holds yt-dlp, ffmpeg, ffprobe, deno, the plugins, and the default config. | `Containerfile` |
| INCLUDE | The environment variable that selects Instagram media: `reels` (the default), `videos`, or `all`. | `server/reelbox` |
| instagram-saved | The command that downloads the saved feed of the account that owns the Instagram cookie jar. | `server/plugins/instagram-saved/yt_dlp_plugins/extractor` |
| installed command | The copy of `server/reelbox` that `make install` writes to `~/.local/bin/reelbox`, which runs the published image and needs no checkout. | `server/reelbox` |
| job | One download, sync, transcript, or model download that the API runs in the background, one at a time. | `server/jobs.py` |
| login service | The program of `rbe/orgme-login` that signs the browser of the owner in, for OrgMe and each app that runs on its own. | `server/login_service.py` |
| pod mode | The image serves the API itself, because `ORGME_SUBSYSTEM_DIR` names its data folder in the OrgMe pod. | `server/subsystem.py` |
| Podman | The only container engine of this project; every Make target and every download runs in a Podman container. | `Containerfile` |
| provider | A site with its own cookie jar, either `instagram` or `youtube`. | `server/reelbox` |
| reelbox | The name of this project and of its command, which runs yt-dlp inside Podman. | `server/reelbox` |
| roadmap row | One file of `docs/roadmap/`: a feature, a defect, or a question that is not done. | `docs/roadmap/` |
| saved plugin | The yt-dlp plugin that adds the extractor `instagram:saved`, which stock yt-dlp does not have. | `server/plugins/instagram-saved/yt_dlp_plugins/extractor` |
| sync | A job that downloads the new posts of one saved list of Instagram or YouTube and skips the files of the download archive. | `server/saved_posts.py` |
| transcribe | The command that writes a `.txt` file and a `.vtt` file beside each video or audio file, using faster-whisper on the CPU. | `server/image/transcribe.py` |
| UI package | The pages of reelbox for OrgMe, exported as `reelbox/ui` by the root `package.json`. | `ui/src/package.tsx` |
| XDG directories | The three directories for config, data with the cookie jars, and the yt-dlp cache, each named `reelbox`. | `server/reelbox` |
| yt-dlp | The download program that the image pins in `server/image/requirements.txt` and that never updates itself in the image. | `server/image/requirements.txt` |
