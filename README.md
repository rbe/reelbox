# Reelbox

Download video, audio, and images with [yt-dlp](https://github.com/yt-dlp/yt-dlp) inside Podman. The worked example is **your own Instagram saved videos and photos**.

yt-dlp already downloads a single reel (`instagram.com/reel/SHORTCODE/`) and a single post. It does **not** download `instagram.com/<you>/saved/`. That extractor is still an open proposal ([yt-dlp/yt-dlp#16720](https://github.com/yt-dlp/yt-dlp/pull/16720), updated 21 Oct 2026). This repo builds a container around the current stable release and adds a plugin for that one gap. The plugin only reads the account that owns the cookies you mount in.

## What you run

The shippable output is the container image `ghcr.io/rbe/reelbox`. The image contains yt-dlp from PyPI plus the dependencies the yt-dlp README calls strongly recommended: `ffmpeg`, `ffprobe`, `yt-dlp-ejs`, and [Deno](https://github.com/yt-dlp/yt-dlp/wiki/EJS). `curl-cffi` is included so Instagram requests can impersonate a browser TLS fingerprint.

`./reelbox` runs that image with Podman and `--pull=never`. The default name is `localhost/reelbox:local`. Point `IMAGE` at a published tag after that tag is already in the local Podman store, for example `IMAGE=ghcr.io/rbe/reelbox:1.0.0-<run>` or `IMAGE=ghcr.io/rbe/reelbox:latest`. The version tag is `MAJOR.MINOR.PATCH-<run>` from the nearest git tag `vMAJOR.MINOR.PATCH` and the GitHub run number. On the default branch, `latest` is that same image. A publish from another ref does not move `latest`. No strict tag fails the publish.

`make install` copies `server/reelbox` to `~/.local/bin/reelbox`. That file is the command on `PATH`. It is not a symlink into this checkout. Deleting or moving the checkout leaves it working. It runs the published image `ghcr.io/rbe/reelbox` with Podman. `PREFIX` selects another prefix; the binary is then `$PREFIX/bin/reelbox`.

There is no official yt-dlp download image. The Dockerfiles in [`bundle/docker`](https://github.com/yt-dlp/yt-dlp/tree/master/bundle/docker) build the upstream executable. They are not something you run to fetch a video.

You also need a Netscape `cookies.txt` exported from a browser where you are logged in to instagram.com. Saved posts are private. The container has no browser, so `--cookies-from-browser` cannot work inside it. The browser encrypts its cookie store with the login keychain, and the container cannot decrypt that store.

## Setup

From this project directory:

```bash
make setup
make build
make install
podman pull ghcr.io/rbe/reelbox
```

`make setup` runs `make doctor`, then installs the yt-dlp version of `server/image/requirements.txt`, and coverage, into `build/deps/` for the tests. pip runs in a Podman Python image. On macOS, when the Podman machine is stopped, `make doctor` fails and names `make podman-start`. `make build` builds the image with Podman, tags it `localhost/reelbox:local`, and runs it once with `--help`. Podman is the only engine.

`make install` copies `server/reelbox` to `~/.local/bin/reelbox` (`$PREFIX/bin/reelbox` when `PREFIX` is set). The copy does not read this checkout for plugins, config, or the script. Config, cookies, and the yt-dlp cache stay in the XDG `reelbox` directories. Downloads follow `DOWNLOADS`. When that is unset, the installed command uses `~/downloads`. Pull `ghcr.io/rbe/reelbox` once; the command uses `--pull=never`, so the image has to already be in the local Podman store.

`./reelbox` in this checkout stays the development command. It runs `localhost/reelbox:local`. It passes `--userns=keep-id` so files written under the downloads directory belong to you. Do not run it with `sudo`. That directory is `DOWNLOADS`. Unset, it is `downloads/` in this checkout. `DOWNLOADS=~/Downloads/reelbox` works: a leading `~` is your home directory. The same `DOWNLOADS` rule applies to the installed command.

A Podman machine only shares the home directory, `/tmp`, `/private`, and `/var/folders` by default. Keep the repo, the cookies file, and the download folder on one of those paths. A folder outside that set never receives the files, and a download there would still look successful. So on macOS `DOWNLOADS` outside that set stops each command that runs the container. The command prints the reason and exits with status 2, and `doctor` fails. If you added that folder to the mounts of your Podman machine, set `REELBOX_ALLOW_UNSHARED=1` in the environment or in `~/.config/reelbox/env`, and the stop ends. Only the value `1` counts. A cookie jar or a whisper cache outside the shared folders still gives a warning only: the jar is input that the container only reads, and a missing cache costs a new model download. Neither one holds a downloaded file. On Linux nothing changes.

### Cookies

1. In Chrome, install **Get cookies.txt LOCALLY**. In Firefox, install **cookies.txt**. yt-dlp's [FAQ](https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp) names these two. Uninstall the older Chrome extension named only "Get cookies.txt"; that FAQ reports it as malware.
2. Log in at [instagram.com](https://www.instagram.com) and complete any security check Instagram shows.
3. With that tab open, export cookies for **this site only**. Save the file as `~/.local/share/reelbox/instagram/cookies.txt`. When `XDG_DATA_HOME` is set, that directory is `$XDG_DATA_HOME/reelbox/instagram/` instead. YouTube is a second jar, `~/.local/share/reelbox/youtube/cookies.txt` (`$XDG_DATA_HOME/reelbox/youtube/cookies.txt` when that variable is set).
4. Lock them down:

```bash
mkdir -p ~/.local/share/reelbox/instagram
chmod 600 ~/.local/share/reelbox/instagram/cookies.txt
./reelbox doctor
```

A single `cookies.txt` already in `~/.local/share/reelbox/` or in `secrets/` is still used for both providers, so a current checkout keeps working. Split it once, then the fallback can go away. If that file is the Instagram session, move it and export YouTube into the other jar:

```bash
mkdir -p ~/.local/share/reelbox/instagram ~/.local/share/reelbox/youtube ~/.config/reelbox
mv ~/.local/share/reelbox/cookies.txt ~/.local/share/reelbox/instagram/cookies.txt
mv secrets/cookies.txt ~/.local/share/reelbox/instagram/cookies.txt
mv secrets/youtube-cookies.txt ~/.local/share/reelbox/youtube/cookies.txt
chmod 600 ~/.local/share/reelbox/instagram/cookies.txt ~/.local/share/reelbox/youtube/cookies.txt
```

Skip a `mv` when that file is not there. When the old file mixes both sites, split those lines into the two jars instead of moving it whole. When `XDG_DATA_HOME` is set, the destinations are `$XDG_DATA_HOME/reelbox/instagram/cookies.txt` and `$XDG_DATA_HOME/reelbox/youtube/cookies.txt`. A checkout `.env` moves to `~/.config/reelbox/env` (`$XDG_CONFIG_HOME/reelbox/env` when `XDG_CONFIG_HOME` is set).

The file is a live login. `./reelbox` refuses to mount it unless mode `600` (owner read/write, nobody else). It also refuses a jar that contains more than Instagram, because a full browser export is a password for every site in it. `doctor` checks for `sessionid`, `csrftoken`, and `ds_user_id` and does not print their values.

`doctor` and every command that mounts the Instagram jar also read the expiry column (the 5th field, epoch seconds) of `sessionid`. A value of `0` is a session cookie and has no date, so nothing is checked. If the date has passed, `doctor` fails and each Instagram download command stops with a message to export new cookies. The container does not start. If the date is less than `COOKIE_WARN_DAYS` days away, `doctor` and each Instagram command print one warning with the date (UTC) and go on. `COOKIE_WARN_DAYS` defaults to `14`. `0` turns the warning off, but an expired cookie still stops. Set it in the environment or in `~/.config/reelbox/env`. The messages never print a cookie value.

The first line must be `# Netscape HTTP Cookie File` or `# HTTP Cookie File`, fields separated by tabs, line endings LF. A Windows CRLF file often fails later with `HTTP Error 400`.

Do not put your Instagram password on the command line or in the image. yt-dlp can take `--username` and `--password`; Instagram usually answers that with a challenge and may lock the account. Cookies are the path this project supports.

## Download your saved videos

```bash
./reelbox instagram-saved YOUR_USERNAME --playlist-end 2
```

That is the first run on purpose: two videos, then stop. When those two files look right:

```bash
./reelbox instagram-saved YOUR_USERNAME
```

New files land in one layout. `<you>` is the account that owns the cookies. `<username>` is the publisher's Instagram username, not their display name. The folder is plural `Posts by`. `Post by <username>` is that same folder, not a list and not another account.

```text
downloads/instagram/<you>/Posts by <username>/saved videos/
downloads/instagram/<you>/Posts by <username>/saved images/
```

A named list nests the same folders under that account:

```text
downloads/instagram/<you>/Posts by <username>/<collection>/saved videos/
downloads/instagram/<you>/Posts by <username>/<collection>/saved images/
```

The saved-feed plugin is part of the image. After you pull a new version, run `make build` before the next download.

The username must be the account that owns the cookies. The saved-feed API does not take a username; it returns whichever account is logged in. If the URL names someone else, the plugin stops instead of saving your media under their name.

### Collections

```bash
./reelbox instagram-collections YOUR_USERNAME
```

Each line is `name | id | url`. Download one collection by name:

```bash
./reelbox instagram-saved YOUR_USERNAME 'Collection Name'
```

A collection URL works in that same place, or as the only argument. That list uses `Posts by <username>/<collection>/saved videos` and `saved images`.

### Videos and images

`INCLUDE` filters the saved feed. Videos and photos use different folders under `Posts by <username>`:

| `INCLUDE` | What it keeps | Folder |
| --- | --- | --- |
| `reels` (default) | Clips (`product_type=clips`) | `saved videos` |
| `videos` | Clips and other videos, including carousel videos | `saved videos` |
| `all` | Videos and photos, in one run | Videos in `saved videos`, photos in `saved images` |

```bash
INCLUDE=videos ./reelbox instagram-saved YOUR_USERNAME
INCLUDE=all ./reelbox instagram-saved YOUR_USERNAME
```

`reels` and `videos` are merged to `.mp4`. `all` is not, because a photo should stay a photo. `INCLUDE=all` writes both folders in that same run. A named list uses those same folders under `Posts by <username>/<collection>/`.

A carousel is one saved post you swipe through. Every slide is saved: each video in `saved videos`, each photo in `saved images`. `--playlist-end` limits how many posts are read, and each of those posts still saves every slide. A slide already listed in `downloads/instagram/.archive.txt` is not downloaded again.

## Download one account

`./reelbox instagram-saved` is your saved feed. `./reelbox instagram-account` is one account's own posts. The name is the publisher. It does not have to be the account that owns the cookies. That login still has to be able to see the posts.

```bash
./reelbox instagram-account nasa --playlist-end 2
```

Clips (`INCLUDE=reels`, the default) land in:

```text
downloads/instagram/nasa/videos/
```

`INCLUDE=videos` also keeps other videos, including carousel videos, in that same `videos` folder. `INCLUDE=all` keeps photos as well, in `downloads/instagram/nasa/images/`. `all` does not remux to mp4, so a photo stays a photo. A carousel saves every slide of that post. `--playlist-end` limits how many posts are read, not how many slides each post has.

Ids are appended to `downloads/instagram/.archive.txt`, the same archive `./reelbox instagram-saved` uses. A post already listed there is not downloaded again. After you pull this command, run `make build` before the next download.

## Download YouTube

YouTube's saved list that yt-dlp already knows is **Watch Later**. The URL is `https://www.youtube.com/playlist?list=WL`, which yt-dlp also accepts as `:ytwatchlater:`. That is the playlist a video joins when you save it to watch later. Liked videos are a different playlist, `https://www.youtube.com/playlist?list=LL` (`:ytfav:`). With no playlist, `./reelbox youtube-saved` is still Watch Later.

```bash
./reelbox youtube-saved 'Road Trips' --playlist-end 2
```

A playlist may be a name, an id (`WL`, `LL`, `PLxxxx`), or a playlist URL. A name is matched against the logged-in account's playlists. If that name is not there, pass the id or URL. Files land in:

```text
downloads/youtube/Road Trips/videos/
```

Watch Later stays in `downloads/youtube/watch-later/videos/`. Liked videos land in `downloads/youtube/liked/videos/`. The folder is the playlist. It belongs to whichever YouTube account owns the cookies. YouTube has no old list layout to move.

One channel's videos:

```bash
./reelbox youtube-account nasa --playlist-end 2
```

`nasa` and `@nasa` both request `https://www.youtube.com/@nasa/videos`. A channel URL works too: `https://www.youtube.com/@nasa`, `https://www.youtube.com/channel/UCxxxx`, `https://www.youtube.com/c/Name`, or `https://www.youtube.com/user/Name`. When the URL has no tab, the command uses `/videos`. A URL that already ends in `videos`, `shorts`, `streams`, or `live` keeps that tab. Files land in `downloads/youtube/nasa/videos/` (the handle, channel id, or path name, without a leading `@`).

Watch Later, another playlist, and a channel video tab are videos. When the file YouTube returns is an image (`jpg`, `jpeg`, `png`, `webp`, or `gif`), that file is moved to `images/` next to that playlist or channel's `videos/`.

Both commands append ids to `downloads/youtube/.archive.txt`. A video already listed there is not downloaded again, including when it shows up from the other YouTube command. The command waits 2 seconds between requests. Start with `--playlist-end 2`. YouTube may rate-limit or lock an account that downloads too quickly.

These commands read `~/.local/share/reelbox/youtube/cookies.txt`. When `XDG_DATA_HOME` is set, that file is `$XDG_DATA_HOME/reelbox/youtube/cookies.txt`. Instagram commands do not read it. `./reelbox` refuses a jar that mixes in other sites. Export **youtube.com** with the same cookies extension, from a logged-in tab, and `chmod 600` the file. yt-dlp treats the session as logged in when `LOGIN_INFO` and `SAPISID` (or `__Secure-1PAPISID` / `__Secure-3PAPISID`) are present on youtube.com. `google.com` cookies may sit beside those. The check prints the names and does not print the values. YouTube rotates cookies on an open tab; the [yt-dlp wiki](https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies) describes exporting from a private window and then closing it.

```bash
./reelbox youtube-saved --playlist-end 2
```

A single video URL still uses `./reelbox download`. No image rebuild is required for these two commands; they call yt-dlp, which already has the extractors.

## A single URL

`./reelbox download` and `./reelbox run` pick the jar from the URL. An `instagram.com` URL uses the Instagram jar. A `youtube.com` or `youtu.be` URL uses the YouTube jar. A bare `instagram` or `youtube` argument names the provider when the URL does not. Any other host stops with `Unknown provider` and does not mount a jar.

```bash
./reelbox download 'https://www.youtube.com/watch?v=VIDEO_ID'
./reelbox download -x --audio-format mp3 'https://www.youtube.com/watch?v=VIDEO_ID'
./reelbox download 'https://www.instagram.com/reel/SHORTCODE/'
```

Output goes to `downloads/<site>/...`. Extra arguments are passed through to yt-dlp. Watch Later is `./reelbox youtube-saved`. A whole channel is `./reelbox youtube-account CHANNEL`.

A direct image URL works when the site serves the file. A meme that is a video is a normal media download. Instagram photo posts in your saved feed need `INCLUDE=all`, which stores them under `saved images`. `./reelbox instagram-account` with `INCLUDE=all` stores that account's photos under `images`. Stock yt-dlp still has no general "download this Instagram photo" path for a single `/p/` URL; the saved-feed and account plugins fill formats from the image CDN only for items they list themselves.

## Transcribe speech

`./reelbox transcribe` reads the audio track of videos already in `downloads/` and writes a transcript beside each file. It uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on CPU. It does not use a GPU, an API key, your cookies, or Instagram. Photos are skipped; this does not read text that is burned into the picture.

```bash
./reelbox instagram-saved YOUR_USERNAME --playlist-end 2
./reelbox transcribe
```

A video at `downloads/instagram/<you>/Posts by <username>/saved videos/someone - ABC123.mp4` gets:

```text
downloads/instagram/<you>/Posts by <username>/saved videos/someone - ABC123.txt
downloads/instagram/<you>/Posts by <username>/saved videos/someone - ABC123.vtt
```

A file still in the previous `saved videos` folder is transcribed where it sits.

The `.txt` file is what was said. The `.vtt` file is the same words with timings. A file that already has a `.txt` transcript is skipped. To run it again, including after switching models:

```bash
./reelbox transcribe --force
```

That lists every file before the model loads, then downloads the checkpoint into the Hugging Face hub cache if those weights are not there yet. Pass one file or folder when you do not want the whole downloads directory:

```bash
./reelbox transcribe 'downloads/instagram/<you>/Posts by <username>/saved videos/someone - ABC123.mp4'
```

`--model` selects the checkpoint. The default is Whisper `medium`, the multilingual model, so one download covers English and German. The language is detected from the audio. `WHISPER_CACHE` overrides the Hugging Face hub cache. Otherwise weights live in the first directory that is set:

- `HF_HUB_CACHE` or `HUGGINGFACE_HUB_CACHE`
- else `$HF_HOME/hub`
- else `$XDG_CACHE_HOME/huggingface/hub`
- else `~/.cache/huggingface/hub`

`./reelbox transcribe` mounts that directory into the container. A model already there is reused and is not downloaded again. The container does not store a second cache, and the repo does not get a `.cache/whisper` directory. A leading `~` in `WHISPER_CACHE` works. If the Podman machine does not have enough free memory for `medium` (about 4 GiB), the process used to be killed after printing the file list and before writing any transcript. It now uses the largest checkpoint that fits, and a crash on one video does not drop the rest. For `medium`, give the machine more memory with `podman machine set --memory 8192` and run `./reelbox transcribe --force`.

```bash
./reelbox transcribe --model medium
WHISPER_MODEL=medium ./reelbox transcribe
```

`WHISPER_MODEL` is the same setting as `--model`, and the flag wins when both are set. Other sizes are `tiny`, `base`, `small`, and `large-v3`. `--no-download` refuses to fetch weights and only uses a model already in that cache.

## What the wrapper runs

`make build` builds from the `Containerfile` with Podman. The only tag is `localhost/reelbox:local`, never the registry name. That image holds one architecture. `make publish-container` builds the image again for `linux/amd64` and `linux/arm64` and pushes the manifest list as `MAJOR.MINOR.PATCH-<run>`. It also pushes `latest` on the default branch.

`$DOWNLOADS` is the host downloads directory. Unset, it is the `downloads` folder next to `reelbox`.

`./reelbox instagram-saved YOUR_USERNAME` is this Podman command:

```bash
podman run --rm --pull=never --userns=keep-id \
  -e HOME=/tmp -e XDG_CACHE_HOME=/tmp/cache -e PYTHONUNBUFFERED=1 \
  -w /downloads \
  -v "$DOWNLOADS:/downloads" \
  -v "$HOME/.cache/reelbox:/tmp/cache" \
  -v "$HOME/.config/reelbox/yt-dlp.conf:/etc/yt-dlp/config:ro" \
  -v "$HOME/.local/share/reelbox/instagram/cookies.txt:/cookies/cookies.txt:ro" \
  localhost/reelbox:local \
  --cookies /cookies/cookies.txt \
  --extractor-args 'instagramsaved:include=reels' \
  --download-archive /downloads/instagram/.archive.txt \
  --ignore-errors \
  --sleep-requests 2 \
  --merge-output-format mp4 \
  --embed-metadata \
  -o '/downloads/instagram/%(playlist_id)s/%(playlist_title,saved)s/%(uploader|unknown)s - %(id)s.%(ext)s' \
  'https://www.instagram.com/YOUR_USERNAME/saved/'
```

`PYTHONUNBUFFERED=1` is always set. When `TZ` is set, the wrapper adds `-e TZ`.

The `-o` line is the template `main` still runs. Where a new saved file should land is in [Download your saved videos](#download-your-saved-videos). Ids are appended to `downloads/instagram/.archive.txt` inside the mounted directory. On the host that file is `$DOWNLOADS/instagram/.archive.txt`. `$DOWNLOADS` defaults to the `downloads` folder next to `reelbox`. Log lines print `downloads/...`, relative to that directory, not the absolute host path.

`--pull=never` keeps Podman from looking up the image name on a registry during a download. The left side of each `-v` is a path on the host. The right side is a path inside the container. Cookies and the config file are mounted read-only. On startup the image copies `/cookies/cookies.txt` to a writable file under `/tmp`, because yt-dlp saves the jar on exit and must not rewrite the original. The container cache is `/tmp/cache`, which is the host directory `~/.cache/reelbox`.

Those host paths follow the XDG base directories. `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, and `XDG_CACHE_HOME` replace `~/.config`, `~/.local/share`, and `~/.cache` when they are set. Reelbox uses one `reelbox/` directory under each. The first run copies `server/config/yt-dlp.conf` to `~/.config/reelbox/yt-dlp.conf` and mounts that copy. The file in the checkout is the shipped template. The image also bakes that template in at build time.

`~/.config/reelbox/yt-dlp.conf` sets the defaults from the yt-dlp README that matter here: no self-update (rebuild the image instead), Windows-safe filenames, a one-second pause between requests, and an output path under `/downloads`. Flags on the command line override the file. Whisper weights stay in the Hugging Face hub cache (`~/.cache/huggingface/hub`), not in `~/.cache/reelbox`.

## When Instagram or YouTube breaks

Stable yt-dlp, pinned in `server/image/requirements.txt`, goes stale. The project tells regular users to prefer the nightly channel when a site changes. Rebuild against nightly:

```bash
make build CHANNEL=nightly
```

Or pin another release:

```bash
make build ARGS="--build-arg YT_DLP_VERSION=<version>"
```

`<version>` is a release of yt-dlp on PyPI. Dependabot of GitHub reads `server/image/requirements.txt` once a day. When a newer yt-dlp release exists, it opens one pull request that moves the pin. It merges nothing: you read the yt-dlp release notes and merge it. `.github/dependabot.yml` holds these settings.

## Account, copyright, and what this will not do

- Saved videos and photos are private to your login. This will not download another account's saved posts, even if you put their username in the URL.
- Instagram's terms restrict automated collection. yt-dlp's maintainers have said Instagram detects third-party clients and will checkpoint or disable accounts. The saved command waits 2 seconds between requests. Start with `--playlist-end 2`. If Instagram shows a security check, stop, finish it in the browser, export cookies again, and wait before retrying. Do not put this in a tight loop.
- A saved video is usually someone else's copyright. A personal copy of something your account can already open is the use this is built for. Saving a video does not give you a license to republish it.
- CDN links inside a saved-feed response expire. Run the download now. Don't flatten the playlist and expect yesterday's URLs to work.
- Datacenter IP addresses are often blocked by Instagram. Run the image from a residential network. A cloud server often fails even with valid cookies.
- `downloads/` is gitignored. Cookie jars live in `~/.local/share/reelbox/instagram/cookies.txt` and `~/.local/share/reelbox/youtube/cookies.txt` (or under `$XDG_DATA_HOME/reelbox/`). A single `cookies.txt` in that data directory or in `secrets/` is still used for both until you split it. Don't commit a jar, and don't paste a cookie file into a chat.

## HTTP API

`make run` serves the same commands from the image `localhost/reelbox:local` at `https://127.0.0.1:8450`, and `make stop` ends it. Only `127.0.0.1` reaches the port. The contract is [`shared/openapi.json`](shared/openapi.json). Each command path runs one existing `./reelbox` command inside the API container. It starts no other container. Without `ORGME_TOKEN_FILE` and without the login service there is no authentication, because the command line has none. Cookie files stay on the machine; JSON requests do not carry them.

The container gets the same folders as `./reelbox`: `DOWNLOADS`, the config, the cache, the Whisper cache, and the data directory with the cookie jars, which is read-only. Each folder has the same path in the container as on your machine, so a path in a request stays valid. `./reelbox api-run-args` prints the mounts. A new cookie file and a change of `~/.config/reelbox/env` apply to the next command. After a change of `DOWNLOADS`, `COOKIES`, `WHISPER_CACHE`, or an environment variable, run `make run` again. The config directory is read-only too, except `allowed-hosts.json`. Run `make run` again also after you replace a file that `COOKIES` names. In a request to `/transcribe`, write a path as `DOWNLOADS` spells it, or relative to that folder. The container sees the jars of both providers, so a request that passes the yt-dlp option `--exec` can read both jars, the token file, the key of the certificate, and the secret of reelbox at the login service. Let only programs that you trust call the API ([ADR-2026-12-23-8ka](docs/adr/ADR-2026-12-23-8ka.md)).

The API runs one command at a time. If a second request arrives during a run, it waits until that run ends, and then it runs. A run has a time limit. `REELBOX_HTTP_TIMEOUT` is that limit in seconds. The default is `3600`, and `0` means no limit. A number that is not valid (text or below 0) stops `make run` with a message. Set it for `make run`, such as `REELBOX_HTTP_TIMEOUT=600 make run`. If a run passes the limit, the server kills the command and every process it started, and it answers with the normal status 200 body. That body has `exit_code` `124` (the code of the `timeout` command) and a last line in `stderr` that says the run passed the time limit. A client that waits for a long run needs a read timeout above this limit plus the time of the runs ahead of it. The contract `shared/openapi.json` does not change: `exit_code` is an integer of 0 or more. `podman logs reelbox` shows the start lines and an unexpected failure.

The API speaks HTTPS only ([ADR-2026-12-13-43x](docs/adr/ADR-2026-12-13-43x.md)). It reads `cert.pem` and `key.pem` from `REELBOX_TLS_DIR`, else from `~/.local/share/reelbox/tls` (`$XDG_DATA_HOME/reelbox/tls` when that variable is set). When both files are missing or the certificate has expired, the API writes a new self-signed pair with `openssl`. When only one of the two files exists, the API does not start. A client trusts the API with that `cert.pem`, for example `curl --cacert ~/.local/share/reelbox/tls/cert.pem`.

With the image of the login service [rbe/orgme-login](https://github.com/rbe/orgme-login) on your machine, `make run` starts that service too and prints its sign-in link. Only a signed-in browser or a program with a token may then call the API. This works only on the port 8450: with another `HOST_PORT` the API has no sign-in. `make sign-in` prints a new link. `https://127.0.0.1:8450` shows that you are signed in, and its "Sign out" opens the page of the login service. The API follows within one minute. `make stop` leaves the login service running, because other apps use it too.

A program cannot sign in, so give the API a token file. Write a long random text into a file with mode `600`, run `ORGME_TOKEN_FILE=<file> make run`, and send `Authorization: Bearer <token>` with each request.

### reelbox in OrgMe

reelbox is the OrgMe subsystem `reelbox` ([ADR-2026-12-14-vyu](docs/adr/ADR-2026-12-14-vyu.md)). The API also answers `GET /health`, the jobs, the list of allowed hosts, the media files, and the transcript search. A download, a sync, a transcript, or a model download is a job: `POST /jobs/download`, `POST /jobs/sync`, `POST /jobs/transcribe`, or `POST /jobs/model` answers `202` with an id, and `GET /jobs/{id}` answers its state. One job runs at a time.

A download job starts only for a host in the list of allowed hosts, or a subdomain of one. The list starts empty. `PUT /settings/allowed-hosts` sets it, and the Download page of OrgMe has the form. A transcript job never downloads a Whisper model. The model job is the only download from huggingface.co.

The Downloaded page of OrgMe lists the files of the downloads folder, newest first, each with its title and its creator. It shows 25 files and loads 25 more when you scroll to the end. "Files at once" on the page sets 50 or 100. You filter by type (video, audio, image) and search every file by title, creator, or file name. The title and the creator come from the `.info.json` that yt-dlp wrote beside the file. An Instagram post has no title, so the first line of its text shows. Without that file, the file name and the folder `Posts by <creator>` show. The list comes from the index `media-index.sqlite`, so it shows at once, and reelbox looks for changes in the folder in the background. The index holds paths, titles, creators, and dates, and only you can read it. It is in the data folder in pod mode, otherwise in `~/.cache/reelbox`. You can delete it when reelbox is stopped, and the next start builds it again. `GET /media` answers at most 2000 files at once. `offset` and `limit` choose the part, `kind` and `q` filter, and `total` is the number of all files that match. `GET /search` reads the newest 2000 files.

A sync job downloads the new posts of one saved list. The Download page of OrgMe has the form. `{ "source": "instagram", "username": "YOUR_USERNAME" }` reads your saved feed, and `collection` names one collection. `{ "source": "youtube", "playlist": "watch-later" }` reads Watch Later, and `playlist` also takes `liked` or the address of a playlist. A job stops after `limit` new files (50 when it is missing), and the next one continues. It skips every file that a sync, `./reelbox instagram-saved`, or `./reelbox youtube-saved` already downloaded into the same downloads folder. The sync reads the jar of the site, so copy it first.

When `ORGME_SUBSYSTEM_DIR` is set, the image starts this API in place of yt-dlp (pod mode). It listens on `https://127.0.0.1:8787` and keeps every file in that folder: `token`, `tls/`, `downloads/`, `models/`, `allowed-hosts.json`, `media-index.sqlite`, and the jars `instagram/cookies.txt` and `youtube/cookies.txt`. Copy a jar there by hand. A job reads a copy of the jar. In pod mode the command paths answer `404`, because `/run` does not read the list of allowed hosts. When `ORGME_TOKEN_FILE` is set, every path needs `Authorization: Bearer <token>`. `make run` needs that file to exist. `make image` builds `localhost/reelbox:local`, which the OrgMe pod starts.

The pages for OrgMe are the UI package in `ui/`, exported as `reelbox/ui` by the root `package.json`. `make contract-check` checks `shared/openapi.json` against the contract of `rbe/orgme-contract`.

A depending app uses `@rbe/reelbox-client` after a `client-vMAJOR.MINOR.PATCH` release. The package version is that tag with `client-v` removed. For tag `client-v0.1.0` the dependency line is:

```json
"@rbe/reelbox-client": "0.1.0"
```

GitHub Packages also needs `@rbe:registry=https://npm.pkg.github.com` in `.npmrc`. Publishing that package is `.github/workflows/publish-client.yml`. It is not the image pipeline, and a merge does not run it.

## Pipeline

`.github/workflows/ci.yml` is the image workflow. Each job calls the Makefile target with the same name. There is no docs job, because this repo does not render docs. The diagram is each job's `needs` entry. A push to `main` publishes `ghcr.io/rbe/reelbox` after `build` and `test` succeed only when the repository variable `AUTO_PUBLISH` is `true`. Otherwise a human starts the publish with **Run workflow**. Any other branch does not publish, and the report job still writes its artifact. A tag push does not publish. **Run workflow** starts the one job you pick. Choosing `publish-container` also runs `setup`, `build`, and `test`, pushes the image, and then runs `report`. Choosing `report` runs `report` after the other jobs are finished or skipped. The published version comes from the nearest `vMAJOR.MINOR.PATCH` git tag and the GitHub run number. A nearer pre-release tag fails the publish. A default-branch publish also tags `latest` and then keeps that run and the next-lower run on the same line. A manual publish from any other ref tags the version only. Cleanup leaves a version that still has `latest` or any other non-rolling tag, and a missing GHCR package is an empty list. The image archive stays in the `image` artifact for one day. The report stays for 14. The rules are `docs/pipeline-rules.md`. `.github/workflows/publish-client.yml` publishes `@rbe/reelbox-client` and is not an image job.

```mermaid
flowchart LR
  setup --> build
  setup --> test
  build --> publishContainer[publish-container]
  test --> publishContainer
  setup --> report
  build --> report
  test --> report
  publishContainer --> report
```

## Commands

`make` runs the pipeline targets. Downloads and transcripts stay on `./reelbox`.

```text
make                                 list the targets
make setup                           install the test dependencies into build/deps
make build                           build localhost/reelbox:local and run it once with --help
make run                             serve the HTTP API from the image on https://127.0.0.1:8450
make stop                            stop that API
make sign-in                         print a new sign-in link of the login service
make integration                     call each command path of the API in a test pod
make install                         copy reelbox to ~/.local/bin (PREFIX overrides). The copy does not need this checkout
make test                            client tests, unit tests, and coverage in Podman, then the shell tests, no model download
make demo-data                       write invented downloads to build/demo (DEMO_DIR overrides)
make lint                            ruff check
make format                          ruff format --check. make format-fix rewrites the files
make report                          write build/report/index.md from the run logs
make login                           log Podman in to ghcr.io
make publish-container               load the image archive and push the version, and latest on the default branch
make cleanup-container-versions      on the default branch, keep this run and the next-lower run
make cleanup-actions-artifacts       delete artifacts at least one hour old, except this run, report, and docs

./reelbox doctor                     Local setup: check Podman, Instagram cookies, ffmpeg, deno, plugins
./reelbox instagram-saved USERNAME [collection] [yt-dlp…]
                                     Instagram saved [collection]
./reelbox instagram-account USERNAME [yt-dlp…] Instagram account: one account, no list
./reelbox instagram-collections USERNAME       Instagram saved collections
./reelbox youtube-saved [playlist] [yt-dlp…]   YouTube saved [playlist]
./reelbox youtube-account CHANNEL [yt-dlp…]    YouTube account: one channel, no list
./reelbox download [yt-dlp…] URL     Instagram or YouTube by URL. The jar follows the URL
./reelbox run [yt-dlp…]              Instagram or YouTube URL: yt-dlp with that provider's jar
./reelbox transcribe [--model medium] [path…]
                                     Local files: speech transcript beside each video
./reelbox transcribe --force         Local files: transcribe again, replacing .txt files
./reelbox instagram-check-cookies              Instagram cookies: check the jar without printing secrets
```

`INSTAGRAM_USERNAME`, `INCLUDE`, `DOWNLOADS`, `COOKIES`, `COOKIE_WARN_DAYS`, `REELBOX_ALLOW_UNSHARED`, `IMAGE`, `TZ`, `WHISPER_MODEL`, and `WHISPER_CACHE` can be set in the environment or in `~/.config/reelbox/env` (see `.env.example`). When `XDG_CONFIG_HOME` is set, that file is `$XDG_CONFIG_HOME/reelbox/env`. A `.env` in this checkout still applies when the config file is absent. The environment wins. A leading `~` in `DOWNLOADS`, `COOKIES`, or `WHISPER_CACHE` is your home directory. `COOKIES`, when set, replaces the provider jar for that one run. Leave it unset so Instagram and YouTube each use their own file. `TZ`, when set, is passed into the container.

`make install` is how `reelbox` gets onto `PATH` without this checkout. There is no XDG bin variable in this repo. The default path is `~/.local/bin/reelbox`. `./reelbox` does not write that file.

## Layout

```text
.claude/skills/                skills that APM installs from rbe/Regelwerk (apm.yml, apm.lock.yaml)
CLAUDE.md                      the entry file for an agent
Containerfile                  Python 3.13, ffmpeg, yt-dlp, deno, faster-whisper
Makefile                       includes .claude/skills/r-github-pipeline/sdlc.mk; adds install
reelbox                        checkout command; runs server/reelbox
server/reelbox                 Podman wrapper; in the image it runs yt-dlp itself; make install copies this file
server/image/transcribe.py     speech-to-text, CPU only
server/image/requirements.txt  yt-dlp pin of the image; Dependabot moves it (.github/dependabot.yml)
server/config/yt-dlp.conf      shipped yt-dlp defaults, copied into the config directory
server/plugins/instagram-saved/
                               yt-dlp plugins for /saved/ and one account's posts
server/api.py                  HTTP API. make run starts it from the image
shared/openapi.json            HTTP contract
client/                        @rbe/reelbox-client
secrets/cookies.txt.example    shape of a jar, not a session
~/.config/reelbox/             config. $XDG_CONFIG_HOME/reelbox when that is set
~/.local/share/reelbox/instagram/cookies.txt
                               Instagram jar. $XDG_DATA_HOME/reelbox/instagram/cookies.txt when that is set
~/.local/share/reelbox/youtube/cookies.txt
                               YouTube jar. $XDG_DATA_HOME/reelbox/youtube/cookies.txt when that is set
~/.cache/reelbox/              yt-dlp cache. $XDG_CACHE_HOME/reelbox when that is set
~/.local/bin/reelbox           command make install copies. $PREFIX/bin/reelbox when PREFIX is set
downloads/                     default output when DOWNLOADS is unset, not in git
~/.cache/huggingface/hub/      Whisper weights (host Hugging Face cache)
```

The plugin is installed to `/etc/yt-dlp/plugins/instagram-saved/`, which is one of the system plugin locations documented in the yt-dlp README. `yt-dlp --list-extractors` runs before plugins are loaded, so it will not print `instagram:saved`. A real download does load it; `./reelbox doctor` checks that path. `instagram:saved` takes `include=reels|videos|all`:

```bash
./reelbox run --extractor-args 'instagramsaved:include=videos' --cookies /cookies/cookies.txt \
  'https://www.instagram.com/YOUR_USERNAME/saved/all-posts/'
```
