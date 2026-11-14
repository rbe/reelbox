# Reelbox

Download video, audio, and images with [yt-dlp](https://github.com/yt-dlp/yt-dlp) inside Podman. The worked example is **your own Instagram saved videos and photos**.

yt-dlp already downloads a single reel (`instagram.com/reel/SHORTCODE/`) and a single post. It does **not** download `instagram.com/<you>/saved/`. That extractor is still an open proposal ([yt-dlp/yt-dlp#16720](https://github.com/yt-dlp/yt-dlp/pull/16720), updated 21 Oct 2026). This repo builds a container around the current stable release and adds a plugin for that one gap. The plugin only reads the account that owns the cookies you mount in.

## What you run

The shippable output is the container image `ghcr.io/rbe/reelbox`. The image contains yt-dlp from PyPI plus the dependencies the yt-dlp README calls strongly recommended: `ffmpeg`, `ffprobe`, `yt-dlp-ejs`, and [Deno](https://github.com/yt-dlp/yt-dlp/wiki/EJS). `curl-cffi` is included so Instagram requests can impersonate a browser TLS fingerprint.

`./reelbox` runs that image with Podman and `--pull=never`. The default name is `reelbox:local`. Point `IMAGE` at a published tag after that tag is already in the local Podman store, for example `IMAGE=ghcr.io/rbe/reelbox:1.0.0-<run>` or `IMAGE=ghcr.io/rbe/reelbox:latest`. The version tag is `MAJOR.MINOR.PATCH-<run>` from the nearest git tag `vMAJOR.MINOR.PATCH` and the GitHub run number. `latest` is that same image.

There is no official yt-dlp download image. The Dockerfiles in [`bundle/docker`](https://github.com/yt-dlp/yt-dlp/tree/master/bundle/docker) build the upstream executable. They are not something you run to fetch a video.

You also need a Netscape `cookies.txt` exported from a browser where you are logged in to instagram.com. Saved posts are private. The container has no browser, so `--cookies-from-browser` cannot work inside it. The browser encrypts its cookie store with the login keychain, and the container cannot decrypt that store.

## Setup

From this project directory:

```bash
make setup
make build
```

`make setup` installs the yt-dlp version pinned in the `Containerfile`, and coverage, into `pydeps/` for the tests. On macOS, when Podman is installed and `podman info` fails, that target creates the machine if it is missing and then starts it. `make build` builds the image and tags `reelbox:local`. When `CI=true` and Docker is installed, `make build` uses Docker. Otherwise it uses Podman when `podman` is on `PATH`, and Docker when Podman is not. On CI the same target tags `ghcr.io/rbe/reelbox` and saves `dist/image.tar`.

`./reelbox` passes `--userns=keep-id` so files written under the downloads directory belong to you. Do not run it with `sudo`. That directory is `DOWNLOADS`. Unset, it is `downloads/` next to this script. `DOWNLOADS=~/Downloads/reelbox` works: a leading `~` is your home directory.

A Podman machine only shares the home directory, `/tmp`, `/private`, and `/var/folders` by default. Keep the repo, the cookies file, and the download folder on one of those paths. A folder outside that set never receives the files, and the download still looks successful.

### Cookies

1. In Chrome, install **Get cookies.txt LOCALLY**. In Firefox, install **cookies.txt**. yt-dlp's [FAQ](https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp) names these two. Uninstall the older Chrome extension named only "Get cookies.txt"; that FAQ reports it as malware.
2. Log in at [instagram.com](https://www.instagram.com) and complete any security check Instagram shows.
3. With that tab open, export cookies for **this site only**. Save the file as `secrets/cookies.txt`.
4. Lock it down:

```bash
chmod 600 secrets/cookies.txt
./reelbox doctor
```

The file is a live login. `./reelbox` refuses to mount it unless mode `600` (owner read/write, nobody else). It also refuses a jar that contains more than Instagram, because a full browser export is a password for every site in it. `doctor` checks for `sessionid`, `csrftoken`, and `ds_user_id` and does not print their values.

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

Files land in:

```text
downloads/instagram/YOUR_USERNAME/saved videos/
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

A collection URL works in that same place, or as the only argument. Files land in:

```text
downloads/instagram/YOUR_USERNAME/Collection Name/videos/
downloads/instagram/YOUR_USERNAME/Collection Name/images/
```

With no collection, the whole saved feed stays in `saved videos` and `saved images`.

If a collection is already on disk with the files sitting directly in `downloads/instagram/<you>/<collection>/`, move them once:

```bash
scripts/move-instagram-lists-once.sh
```

That script is one-time. It is not a `reelbox` command. Run it, check the folders, then delete `scripts/move-instagram-lists-once.sh`. Pass another directory if your downloads are not `./downloads`. A leading `~` is expanded, and `DOWNLOADS` is used when you omit the directory. For each file in `saved videos` or `saved images`, one pass reads the local `.info.json`. The account folder is always `Posts by <account>`. `Post by <account>` is the same folder, not a list and not a second account; the script folds it into `Posts by <account>` and removes the empty directory. A real list (`list_name`, `collection_name`, `collection`, a saved-collection URL slug, or a `playlist_title` that is not a publisher label) is nested under that account. When the info json names no list, the file stays directly under `Posts by <account>` and the line for that file says so. The `.info.json` and any transcript with the same stem move with the video or image, including names like `ada.lovelace - id.info.json`. If the info json names no account, the file stays.

```text
downloads/instagram/<you>/Posts by <account>/<collection>/saved videos/
downloads/instagram/<you>/Posts by <account>/<collection>/saved images/
downloads/instagram/<you>/Posts by <account>/saved videos/
downloads/instagram/<you>/Posts by <account>/saved images/
```

It does not change `downloads/instagram/.archive.txt`. YouTube has no old list layout, so those files are left alone.

### Videos and images

`INCLUDE` filters the saved feed. On `instagram.com/<you>/saved/`, videos and photos go in different folders:

| `INCLUDE` | What it keeps | Folder |
| --- | --- | --- |
| `reels` (default) | Clips (`product_type=clips`) | `downloads/instagram/<you>/saved videos/` |
| `videos` | Clips and other videos, including carousel videos | `downloads/instagram/<you>/saved videos/` |
| `all` | Videos and photos, in one run | Videos in `saved videos`, photos in `saved images` |

```bash
INCLUDE=videos ./reelbox instagram-saved YOUR_USERNAME
INCLUDE=all ./reelbox instagram-saved YOUR_USERNAME
```

`reels` and `videos` are merged to `.mp4`. `all` is not, because a photo should stay a photo. `INCLUDE=all` writes both folders in that same run. A saved collection puts videos in `<collection>/videos` and photos in `<collection>/images`.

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

These commands need a YouTube login in `COOKIES`. Keep that file separate from the Instagram jar. `./reelbox` refuses a jar that mixes in other sites. Export **youtube.com** with the same cookies extension, from a logged-in tab, and `chmod 600` the file. yt-dlp treats the session as logged in when `LOGIN_INFO` and `SAPISID` (or `__Secure-1PAPISID` / `__Secure-3PAPISID`) are present on youtube.com. `google.com` cookies may sit beside those. The check prints the names and does not print the values. YouTube rotates cookies on an open tab; the [yt-dlp wiki](https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies) describes exporting from a private window and then closing it. Point `COOKIES` at that file:

```bash
COOKIES=secrets/youtube-cookies.txt ./reelbox youtube-saved --playlist-end 2
```

A single video URL still uses `./reelbox download`. No image rebuild is required for these two commands; they call yt-dlp, which already has the extractors.

## Any other site

yt-dlp supports the sites listed in [supportedsites.md](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md). The same image downloads them. Cookies are attached when `secrets/cookies.txt` exists and passes the checks.

```bash
./reelbox download 'https://www.youtube.com/watch?v=VIDEO_ID'
./reelbox download -x --audio-format mp3 'https://www.youtube.com/watch?v=VIDEO_ID'
./reelbox download 'https://www.instagram.com/reel/SHORTCODE/'
./reelbox download 'https://www.reddit.com/r/memes/comments/POST_ID/'
```

Output goes to `downloads/<site>/...`. Extra arguments are passed through to yt-dlp. Watch Later is `./reelbox youtube-saved`. A whole channel is `./reelbox youtube-account CHANNEL`. `./reelbox download` accepts either the Instagram jar or a YouTube jar.

A direct image URL works when the site serves the file. A meme that is a video is a normal media download. Instagram photo posts in your saved feed need `INCLUDE=all`, which stores them under `saved images`. `./reelbox instagram-account` with `INCLUDE=all` stores that account's photos under `images`. Stock yt-dlp still has no general "download this Instagram photo" path for a single `/p/` URL; the saved-feed and account plugins fill formats from the image CDN only for items they list themselves.

## Transcribe speech

`./reelbox transcribe` reads the audio track of videos already in `downloads/` and writes a transcript beside each file. It uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on CPU. It does not use a GPU, an API key, your cookies, or Instagram. Photos are skipped; this does not read text that is burned into the picture.

```bash
./reelbox instagram-saved YOUR_USERNAME --playlist-end 2
./reelbox transcribe
```

A video saved as `downloads/instagram/YOUR_USERNAME/saved videos/someone - ABC123.mp4` gets:

```text
downloads/instagram/YOUR_USERNAME/saved videos/someone - ABC123.txt
downloads/instagram/YOUR_USERNAME/saved videos/someone - ABC123.vtt
```

The `.txt` file is what was said. The `.vtt` file is the same words with timings. A file that already has a `.txt` transcript is skipped. To run it again, including after switching models:

```bash
./reelbox transcribe --force
```

That lists every file before the model loads, then downloads the checkpoint into the Hugging Face hub cache if those weights are not there yet. Pass one file or folder when you do not want the whole downloads directory:

```bash
./reelbox transcribe 'downloads/instagram/YOUR_USERNAME/saved videos/someone - ABC123.mp4'
```

`--model` selects the checkpoint. The default is Whisper `medium`, the multilingual model, so one download covers English and German. The language is detected from the audio. Weights live in the Hugging Face hub cache that faster-whisper already uses on this machine:

- `HF_HUB_CACHE` or `HUGGINGFACE_HUB_CACHE`, when one of those is set
- otherwise `$HF_HOME/hub`
- otherwise `$XDG_CACHE_HOME/huggingface/hub` when `XDG_CACHE_HOME` is set
- otherwise `~/.cache/huggingface/hub`

`./reelbox transcribe` mounts that directory into the container. A model already there is reused and is not downloaded again. The container does not store a second cache, and the repo does not get a `.cache/whisper` directory. Set `WHISPER_CACHE` to use a different directory. A leading `~` works there too. If the Podman machine does not have enough free memory for `medium` (about 4 GiB), the process used to be killed after printing the file list and before writing any transcript. It now uses the largest checkpoint that fits, and a crash on one video does not drop the rest. For `medium`, give the machine more memory with `podman machine set --memory 8192` and run `./reelbox transcribe --force`.

```bash
./reelbox transcribe --model medium
WHISPER_MODEL=medium ./reelbox transcribe
```

`WHISPER_MODEL` is the same setting as `--model`, and the flag wins when both are set. Other sizes are `tiny`, `base`, `small`, and `large-v3`. `--no-download` refuses to fetch weights and only uses a model already in that cache.

## What the wrapper runs

`make build` builds from the `Containerfile`. Locally the tag is `reelbox:local`. When `CI=true`, the tag is `ghcr.io/rbe/reelbox:$VERSION` and the target writes `dist/image.tar` plus `dist/image-ref`. That archive tag is not published. `make publish-container` loads the archive, tags `MAJOR.MINOR.PATCH-<run>` and `latest`, and pushes those two names.

`$DOWNLOADS` is the host downloads directory. Unset, it is the `downloads` folder next to `reelbox`.

`./reelbox instagram-saved YOUR_USERNAME` is this Podman command:

```bash
podman run --rm --pull=never --userns=keep-id \
  -e HOME=/tmp -e XDG_CACHE_HOME=/tmp/cache \
  -w /downloads \
  -v "$DOWNLOADS:/downloads" \
  -v "$PWD/config/yt-dlp.conf:/etc/yt-dlp/config:ro" \
  -v "$PWD/secrets/cookies.txt:/cookies/cookies.txt:ro" \
  reelbox:local \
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

`playlist_title` is `saved videos` for a video and `saved images` for a photo. The command above is the default, so those clips land in `saved videos`. A collection uses `%(list_name)s/%(playlist_title)s` instead, so files land in `<collection>/videos` and `<collection>/images`. Both still append ids to `downloads/instagram/.archive.txt` inside the mounted directory. On the host that file is `$DOWNLOADS/instagram/.archive.txt`. `$DOWNLOADS` defaults to the `downloads` folder next to `reelbox`. Log lines print `downloads/...`, relative to that directory, not the absolute host path.

`--pull=never` keeps Podman from looking up the image name on a registry during a download. The left side of each `-v` is a path on the host. The right side is a path inside the container. Cookies and the config file are mounted read-only. On startup the image copies `/cookies/cookies.txt` to a writable file under `/tmp`, because yt-dlp saves the jar on exit and must not rewrite the original.

`config/yt-dlp.conf` sets the defaults from the yt-dlp README that matter here: no self-update (rebuild the image instead), Windows-safe filenames, a one-second pause between requests, and an output path under `/downloads`. Flags on the command line override the file.

## When Instagram or YouTube breaks

Stable yt-dlp (pinned at **2026.10.21** in the `Containerfile`) goes stale. The project tells regular users to prefer the nightly channel when a site changes. Rebuild against nightly:

```bash
make build CHANNEL=nightly
```

Or pin another release:

```bash
make build ARGS="--build-arg YT_DLP_VERSION=2026.10.21"
```

## Account, copyright, and what this will not do

- Saved videos and photos are private to your login. This will not download another account's saved posts, even if you put their username in the URL.
- Instagram's terms restrict automated collection. yt-dlp's maintainers have said Instagram detects third-party clients and will checkpoint or disable accounts. The saved command waits 2 seconds between requests. Start with `--playlist-end 2`. If Instagram shows a security check, stop, finish it in the browser, export cookies again, and wait before retrying. Do not put this in a tight loop.
- A saved video is usually someone else's copyright. A personal copy of something your account can already open is the use this is built for. Saving a video does not give you a license to republish it.
- CDN links inside a saved-feed response expire. Run the download now. Don't flatten the playlist and expect yesterday's URLs to work.
- Datacenter IP addresses are often blocked by Instagram. Run the image from a residential network. A cloud server often fails even with valid cookies.
- `downloads/` and `secrets/cookies.txt` are gitignored. Don't commit them, and don't paste a cookie file into a chat.

## Pipeline

Job rules for this repo are in [docs/pipeline-rules.md](docs/pipeline-rules.md).

`.github/workflows/ci.yml` is the only workflow. Each job calls the Makefile target with the same name. The jobs are `setup`, `build`, `test`, `publish-container`, and `report`. `report` is the last job. There is no npm job, no GitHub release, and no docs render job. `setup` installs the yt-dlp pin from the `Containerfile`, plus coverage, into `pydeps/` and uploads that archive. `build` and `test` both need `setup` and start together after it. `test` does not wait for `build`. `build` uploads `dist/image.tar`. The archive tag is not the published tag. `test` downloads the `pydeps` archive when `setup` succeeded and writes unittest output, coverage, and the shell-script logs. `publish-container` needs `build` and `test`. It loads that archive and pushes `MAJOR.MINOR.PATCH-<run>` and `latest`. After the push succeeds, the same job runs `cleanup-package-versions`, which keeps that package version and exactly one former. A skipped or failed publish deletes nothing. `report` runs after `publish-container` and still runs when publish is skipped or fails. It puts make output, script output, test results, coverage, and the publish result into one `report` artifact. Open `report.txt` in that artifact. A push to `main` or `master` runs `publish-container` for `ghcr.io/rbe/reelbox`. Any other branch stops before publish and still runs `report`.

**Run workflow** (`workflow_dispatch`) starts the one job you pick, on the branch you pick. Choosing `publish-container` also runs `setup`, `build`, and `test`, pushes `ghcr.io/rbe/reelbox`, and then runs `report`. That manual run is allowed to publish. Choosing `report` runs `report` after the other jobs are finished or skipped. The image name is a workflow variable. The published version comes from the nearest `vMAJOR.MINOR.PATCH` git tag and the GitHub run number. If that tag is missing, publish fails. That image is the only shippable output.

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

A line is that job's `needs` entry. `setup` has none. `build` and `test` both wait for `setup`, then run at the same time. `test` does not wait for `build`. `publish-container` waits for `build` and `test`. It runs after a push to `main` or `master`, and when **Run workflow** selects `publish-container`. `build` and `test` have to succeed. `report` waits for `setup`, `build`, `test`, and `publish-container`. It still runs when publish is skipped or fails, including on any other branch, and when an earlier job fails. The image archive stays in the `image` artifact for one day.

## Commands

`make` runs the pipeline targets. Downloads and transcripts stay on `./reelbox`.

```text
make setup                           install the test dependencies into pydeps
make build                           build reelbox:local (CHANNEL=nightly); CI saves dist/image.tar
make test                            unit tests and coverage, no model download
make report                          write reports/report.txt from the run logs
make publish-container               load dist/image.tar and push MAJOR.MINOR.PATCH-<run> and latest
make cleanup-package-versions        keep the published version and one former

./reelbox doctor                     Local setup: check Podman, Instagram cookies, ffmpeg, deno, plugins
./reelbox instagram-saved USERNAME [collection] [yt-dlp…]
                                     Instagram saved [collection]
./reelbox instagram-account USERNAME [yt-dlp…] Instagram account: one account, no list
./reelbox instagram-collections USERNAME       Instagram saved collections
./reelbox youtube-saved [playlist] [yt-dlp…]   YouTube saved [playlist]
./reelbox youtube-account CHANNEL [yt-dlp…]    YouTube account: one channel, no list
./reelbox download [yt-dlp…] URL     Any yt-dlp URL: a single video or other site, by URL
./reelbox run [yt-dlp…]              Any yt-dlp URL: yt-dlp with no extra flags
./reelbox transcribe [--model medium] [path…]
                                     Local files: speech transcript beside each video
./reelbox transcribe --force         Local files: transcribe again, replacing .txt files
./reelbox instagram-check-cookies              Instagram cookies: check the jar without printing secrets
```

`INSTAGRAM_USERNAME`, `INCLUDE`, `DOWNLOADS`, `COOKIES`, `IMAGE`, `WHISPER_MODEL`, and `WHISPER_CACHE` can be set in the environment or in a `.env` file (see `.env.example`). The environment wins. A leading `~` in `DOWNLOADS`, `COOKIES`, or `WHISPER_CACHE` is your home directory.

## Layout

```text
docs/pipeline-rules.md         pipeline job rules
Containerfile                  Python 3.13, ffmpeg, yt-dlp, deno, faster-whisper
Makefile                       setup, build, test, report, publish-container, cleanup-package-versions
reelbox                        host-side Podman wrapper
image/transcribe.py            speech-to-text, CPU only
config/yt-dlp.conf             mounted over /etc/yt-dlp/config
plugins/instagram-saved/       yt-dlp plugins for /saved/ and one account's posts
scripts/move-instagram-lists-once.sh
                               one-time collection move, then delete this file
secrets/cookies.txt            your session, not in git
downloads/                     default output when DOWNLOADS is unset, not in git
~/.cache/huggingface/hub/      Whisper weights (host Hugging Face cache)
```

The plugin is installed to `/etc/yt-dlp/plugins/instagram-saved/`, which is one of the system plugin locations documented in the yt-dlp README. `yt-dlp --list-extractors` runs before plugins are loaded, so it will not print `instagram:saved`. A real download does load it; `./reelbox doctor` checks that path. `instagram:saved` takes `include=reels|videos|all`:

```bash
./reelbox run --extractor-args 'instagramsaved:include=videos' --cookies /cookies/cookies.txt \
  'https://www.instagram.com/YOUR_USERNAME/saved/all-posts/'
```
