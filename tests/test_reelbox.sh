#!/usr/bin/env bash
# id: ADR-0001
# id: ADR-0002
# id: ADR-2026-12-23-8ka
# Checks for the wrapper, on the host and as in the image. No Podman and no network.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
REELBOX="$ROOT/reelbox"
REELBOX_SRC="$ROOT/server/reelbox"
TMP=$(mktemp -d)
# A folder outside the folders that a Podman machine shares by default.
OUTSIDE=$(mktemp -d /var/tmp/reelbox-outside.XXXXXX)
trap 'rm -rf "$TMP" "$OUTSIDE"' EXIT
# Keep XDG paths and the installed command inside this test directory.
unset XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME XDG_STATE_HOME COOKIES
export HOME="$TMP/home"
mkdir -p "$HOME"

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

# The dry run prints each word with printf %q, which escapes the commas of a
# --mount value. This checks one mount value in the output without them.
mount_line() {
  sed 's/\\,/,/g' /tmp/reelbox-out | grep -qF -- "$1"
}

write_cookies() {
  local mode="$1"
  local extra_domain="${2:-}"
  local file="$TMP/cookies.txt"
  {
    printf '%s\n' '# Netscape HTTP Cookie File'
    printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tsuper-secret-session'
    printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tcsrftoken\tsuper-secret-csrf'
    printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tds_user_id\t123456'
    if [[ -n "$extra_domain" ]]; then
      printf '.%s.example\tTRUE\t/\tTRUE\t0\tsid\tother-secret\n' "$extra_domain"
      printf '.google.com\tTRUE\t/\tTRUE\t0\tSID\tgoogle-secret\n'
      printf '.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tyoutube-secret\n'
    fi
  } > "$file"
  chmod "$mode" "$file"
  printf '%s\n' "$file"
}

echo "missing cookies file"
if COOKIES="$TMP/nope.txt" "$REELBOX" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "missing cookies should fail"
fi

echo "valid cookies"
file=$(write_cookies 600)
COOKIES="$file" "$REELBOX" instagram-check-cookies >/tmp/reelbox-out
grep -q 'sessionid, csrftoken, ds_user_id present' /tmp/reelbox-out
if grep -q 'super-secret-session' /tmp/reelbox-out /tmp/reelbox-err 2>/dev/null; then
  fail "cookie value leaked"
fi

echo "world-readable cookies"
file=$(write_cookies 644)
if COOKIES="$file" "$REELBOX" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "mode 644 should fail"
fi
grep -q 'chmod 600' /tmp/reelbox-err

echo "missing sessionid"
printf '%s\n' '# Netscape HTTP Cookie File' > "$TMP/incomplete.txt"
printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tcsrftoken\tcsrf-value' >> "$TMP/incomplete.txt"
chmod 600 "$TMP/incomplete.txt"
if COOKIES="$TMP/incomplete.txt" "$REELBOX" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "incomplete cookies should fail"
fi
grep -q 'sessionid:MISSING' /tmp/reelbox-err
if grep -q 'csrf-value' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "csrf value leaked"
fi

echo "too many domains"
file=$(write_cookies 600 extra)
if COOKIES="$file" "$REELBOX" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "multi-domain jar should fail"
fi
grep -q 'Export only instagram.com' /tmp/reelbox-err

echo "dry-run saved command"
file=$(write_cookies 600)
DOWNLOADS="$TMP/downloads" COOKIES="$file" INCLUDE=reels \
  "$REELBOX" --dry-run instagram-saved ada --playlist-end 2 >/tmp/reelbox-out
grep -q 'dry-run: not executing' /tmp/reelbox-out
grep -q 'instagramsaved:include=reels' /tmp/reelbox-out
grep -q 'https://www.instagram.com/ada/saved/' /tmp/reelbox-out
grep -q -- '--playlist-end' /tmp/reelbox-out
grep -q -- '--merge-output-format' /tmp/reelbox-out
grep -q -- '--download-archive' /tmp/reelbox-out
grep -q 'playlist_title' /tmp/reelbox-out
grep -q -- '--pull=never' /tmp/reelbox-out
grep -q -- '--userns=keep-id' /tmp/reelbox-out
mount_line "src=$HOME/.config/reelbox/yt-dlp.conf,dst=/etc/yt-dlp/config,ro"
mount_line "src=$HOME/.cache/reelbox,dst=/tmp/cache"
cmp -s "$HOME/.config/reelbox/yt-dlp.conf" "$ROOT/server/config/yt-dlp.conf" \
  || fail "the config directory was not seeded from the shipped defaults"
if mount_line "src=$ROOT/server/config/yt-dlp.conf,dst=/etc/yt-dlp/config"; then
  fail "the checkout config should not be the mounted file"
fi
if grep -q 'saved reels' /tmp/reelbox-out || grep -q 'saved posts' /tmp/reelbox-out; then
  fail "saved download should not use a reels or posts folder"
fi
if grep -q 'super-secret-session' /tmp/reelbox-out; then
  fail "dry-run printed the session cookie"
fi

echo "dry-run include=all skips mp4 remux"
DOWNLOADS="$TMP/downloads" COOKIES="$file" INCLUDE=all \
  "$REELBOX" instagram-saved ada --dry-run >/tmp/reelbox-out
if grep -q -- '--merge-output-format' /tmp/reelbox-out; then
  fail "include=all should not force mp4"
fi
grep -q 'instagramsaved:include=all' /tmp/reelbox-out
grep -q -- '--download-archive' /tmp/reelbox-out
if grep -q 'saved reels' /tmp/reelbox-out || grep -q 'saved posts' /tmp/reelbox-out; then
  fail "include=all should not use a reels or posts folder"
fi

echo "dry-run collection url is passed through"
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" instagram-saved 'https://www.instagram.com/ada/saved/My-Reels/1819/' --dry-run >/tmp/reelbox-out
grep -q 'https://www.instagram.com/ada/saved/My-Reels/1819/' /tmp/reelbox-out
grep -q 'list_name' /tmp/reelbox-out
grep -q '/downloads/instagram/.archive.txt' /tmp/reelbox-out
if grep -F -q 'playlist_title\,saved' /tmp/reelbox-out; then
  fail "a collection should not use the all-saved folder"
fi

echo "dry-run collection name is a list under that account"
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" instagram-saved ada 'My Reels' --dry-run >/tmp/reelbox-out
grep -q 'collection=My%20Reels' /tmp/reelbox-out
grep -q 'https://www.instagram.com/ada/saved/' /tmp/reelbox-out
grep -q 'list_name' /tmp/reelbox-out
grep -q '/downloads/instagram/.archive.txt' /tmp/reelbox-out
if grep -F -q 'playlist_title\,saved' /tmp/reelbox-out; then
  fail "a named collection should not use the all-saved folder"
fi

echo "all-saved feed stays the default when no list is given"
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out
grep -q 'https://www.instagram.com/ada/saved/' /tmp/reelbox-out
grep -F -q 'playlist_title\,saved' /tmp/reelbox-out
if grep -q 'list_name' /tmp/reelbox-out; then
  fail "the all-saved feed is not a named list"
fi
if grep -q 'collection=' /tmp/reelbox-out; then
  fail "the all-saved feed should not set a collection"
fi

echo "dry-run collections"
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" instagram-collections ada --dry-run >/tmp/reelbox-out
grep -q '/ada/saved/collections/' /tmp/reelbox-out
grep -q -- '--flat-playlist' /tmp/reelbox-out

echo "dry-run download of an unknown provider does not mount a jar"
if DOWNLOADS="$TMP/downloads" COOKIES="$TMP/missing-cookies.txt" \
  "$REELBOX" download --dry-run 'https://example.com/video.mp4' >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "an unknown provider should fail"
fi
grep -q 'Unknown provider' /tmp/reelbox-err
if grep -q -- '--cookies' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "an unknown provider should not pass --cookies"
fi
if grep -q '/cookies/cookies.txt' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "an unknown provider should not mount a jar"
fi

echo "rejects a bad include value"
if INCLUDE=memes COOKIES="$file" "$REELBOX" instagram-saved ada --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "bad INCLUDE should fail"
fi

echo "rejects someone else's path-like username"
if COOKIES="$file" "$REELBOX" instagram-saved '../etc/passwd' --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "path username should fail"
fi

echo "reelbox build points at make"
if "$REELBOX" build --nightly >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "build should be make build, not a reelbox command"
fi
grep -q 'make build' /tmp/reelbox-err
grep -q 'CHANNEL=nightly' /tmp/reelbox-err

echo "dry-run transcribe does not mount cookies or call instagram"
env -u WHISPER_CACHE -u HF_HUB_CACHE -u HUGGINGFACE_HUB_CACHE -u HF_HOME -u XDG_CACHE_HOME \
  DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" transcribe --dry-run "$TMP/downloads/instagram/ada/saved videos/clip.mp4" >/tmp/reelbox-out
grep -q 'dry-run: not executing' /tmp/reelbox-out
grep -q 'reelbox-transcribe' /tmp/reelbox-out
if grep -q 'saved\\ videos/clip.mp4' /tmp/reelbox-out || grep -q 'saved videos/clip.mp4' /tmp/reelbox-out; then
  :
else
  fail "transcribe did not map the file under downloads"
fi
mount_line "src=$HOME/.cache/huggingface/hub,dst=/var/cache/huggingface/hub"
grep -q 'HF_HUB_CACHE=/var/cache/huggingface/hub' /tmp/reelbox-out
grep -q 'HUGGINGFACE_HUB_CACHE=/var/cache/huggingface/hub' /tmp/reelbox-out
if grep -q '/var/cache/whisper' /tmp/reelbox-out; then
  fail "transcribe should mount the Hugging Face hub cache, not /var/cache/whisper"
fi
if grep -q "$ROOT/.cache/whisper" /tmp/reelbox-out; then
  fail "transcribe should not keep a whisper cache inside the repo"
fi
grep -q 'REELBOX_WHISPER_MODEL=medium ' /tmp/reelbox-out
if grep -q 'medium\.en' /tmp/reelbox-out; then
  fail "default model must be multilingual medium, not medium.en"
fi
grep -q -- '--entrypoint' /tmp/reelbox-out
grep -q '/usr/local/bin/reelbox-transcribe' /tmp/reelbox-out
if grep -q 'reelbox-entrypoint' /tmp/reelbox-out; then
  fail "transcribe should not go through the yt-dlp entrypoint"
fi
if grep -q -- '--cookies' /tmp/reelbox-out; then
  fail "transcribe should not pass --cookies"
fi
if grep -q 'cookies.txt' /tmp/reelbox-out; then
  fail "transcribe should not mount cookies.txt"
fi
if grep -q 'instagram.com' /tmp/reelbox-out; then
  fail "transcribe should not call Instagram"
fi
if grep -q 'super-secret-session' /tmp/reelbox-out; then
  fail "transcribe dry-run printed the session cookie"
fi

echo "transcribe with no path still skips cookies"
DOWNLOADS="$TMP/downloads" COOKIES="$TMP/absent-cookies.txt" \
  "$REELBOX" --dry-run transcribe >/tmp/reelbox-out
grep -q 'reelbox-transcribe' /tmp/reelbox-out
if grep -q 'cookies.txt' /tmp/reelbox-out; then
  fail "transcribe without a cookies file should not mention cookies"
fi
if grep -q 'Missing' /tmp/reelbox-out; then
  fail "transcribe should not require a cookies file"
fi

echo "transcribe maps a path relative to the downloads directory"
DOWNLOADS="$TMP/downloads" \
  "$REELBOX" transcribe --dry-run instagram/ada/clip.mp4 >/tmp/reelbox-out
grep -q '/downloads/instagram/ada/clip.mp4' /tmp/reelbox-out

echo "transcribe passes model, language, and force"
DOWNLOADS="$TMP/downloads" WHISPER_MODEL=small \
  "$REELBOX" transcribe --dry-run --model small --language en --force --no-download \
  "$TMP/downloads/a.mp4" >/tmp/reelbox-out
grep -q 'REELBOX_WHISPER_MODEL=small' /tmp/reelbox-out
grep -q -- '--model' /tmp/reelbox-out
grep -q -- '--language' /tmp/reelbox-out
grep -q -- '--force' /tmp/reelbox-out
grep -q -- '--no-download' /tmp/reelbox-out
grep -q 'REELBOX_WHISPER_ALLOW_DOWNLOAD=0' /tmp/reelbox-out
grep -q '/downloads/a.mp4' /tmp/reelbox-out

# id: ADR-2026-12-14-vyu
echo "transcribe --fetch-model allows the model download and names the host"
DOWNLOADS="$TMP/downloads" \
  "$REELBOX" transcribe --dry-run --fetch-model --model small >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q -- '--fetch-model' /tmp/reelbox-out
grep -q 'REELBOX_WHISPER_ALLOW_DOWNLOAD=1' /tmp/reelbox-out
grep -q 'huggingface.co' /tmp/reelbox-err

echo "transcribe rejects a file outside downloads"
if DOWNLOADS="$TMP/downloads" \
  "$REELBOX" transcribe --dry-run "$TMP/downloads/../passwd" >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "path outside downloads should fail"
fi
grep -q 'downloads' /tmp/reelbox-err

echo "transcribe rejects an unknown option"
if "$REELBOX" transcribe --gpu --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "unknown transcribe option should fail"
fi

echo "transcribe --force on its own is forwarded"
DOWNLOADS="$TMP/downloads" \
  "$REELBOX" transcribe --dry-run --force >/tmp/reelbox-out
grep -q -- '--force' /tmp/reelbox-out
grep -q '/usr/local/bin/reelbox-transcribe' /tmp/reelbox-out
if grep -q 'cookies.txt' /tmp/reelbox-out; then
  fail "transcribe --force should not mount cookies"
fi

echo "make setup installs the yt-dlp pin of the requirements file"
# id: ADR-0006
pin=$(sed -n 's/^yt-dlp\[[^]]*\]==//p' "$ROOT/server/image/requirements.txt")
[ -n "$pin" ] || fail "server/image/requirements.txt has no yt-dlp pin"
( cd "$ROOT" && make -n _setup ) >/tmp/reelbox-out
grep -qF "\"yt-dlp==$pin\"" /tmp/reelbox-out

echo "make build runs podman build"
( cd "$ROOT" && make -n image && make -n image CHANNEL=nightly && make -n _setup ) >/tmp/reelbox-out
grep -q 'podman build' /tmp/reelbox-out
grep -q 'YT_DLP_CHANNEL=stable' /tmp/reelbox-out
grep -q 'YT_DLP_CHANNEL=nightly' /tmp/reelbox-out
grep -q 'Containerfile' /tmp/reelbox-out
if grep -q 'reelbox build' /tmp/reelbox-out; then
  fail "make build should not call ./reelbox build"
fi
if ( cd "$ROOT" && make -n transcribe ) >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "transcribe should stay on ./reelbox, not make"
fi
if ( cd "$ROOT" && make -n saved ) >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "saved should stay on ./reelbox, not make"
fi

echo "transcribe help mentions the transcript file"
env -u WHISPER_CACHE -u HF_HUB_CACHE -u HUGGINGFACE_HUB_CACHE -u HF_HOME -u XDG_CACHE_HOME \
  "$REELBOX" transcribe --help >/tmp/reelbox-out
grep -q '\.txt' /tmp/reelbox-out
grep -q 'does not read cookies' /tmp/reelbox-out
grep -q 'Local files:' /tmp/reelbox-out
grep -q 'medium' /tmp/reelbox-out
grep -q "read from $HOME/.cache/huggingface/hub" /tmp/reelbox-out
grep -q 'WHISPER_CACHE' /tmp/reelbox-out
grep -q 'not downloaded again' /tmp/reelbox-out

echo "help states the provider and the action"
"$REELBOX" help >/tmp/reelbox-out
grep -q 'Local setup:' /tmp/reelbox-out
grep -q 'Instagram or YouTube by URL. The jar follows the URL' /tmp/reelbox-out
grep -q 'Instagram saved \[collection\]' /tmp/reelbox-out
grep -q 'Instagram account posts' /tmp/reelbox-out
grep -q 'Instagram only' /tmp/reelbox-out
grep -q 'A YouTube channel is ./reelbox youtube-account CHANNEL' /tmp/reelbox-out
grep -q 'YouTube saved \[playlist\]' /tmp/reelbox-out
grep -q 'YouTube account:' /tmp/reelbox-out
grep -q 'youtube-saved' /tmp/reelbox-out
grep -q 'youtube-account' /tmp/reelbox-out
grep -q 'Instagram saved collections' /tmp/reelbox-out
grep -q "Instagram or YouTube URL: yt-dlp with that provider's jar" /tmp/reelbox-out
grep -q 'Local files: speech transcript' /tmp/reelbox-out
grep -q 'Instagram cookies:' /tmp/reelbox-out
grep -q 'instagram-saved' /tmp/reelbox-out
grep -q 'instagram-account' /tmp/reelbox-out
grep -q 'instagram-collections' /tmp/reelbox-out
grep -q 'instagram-check-cookies' /tmp/reelbox-out
grep -q 'saved, account, collections, and check-cookies still work' /tmp/reelbox-out

echo "download help keeps YouTube on a URL"
if "$REELBOX" download >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "download without a URL should fail"
fi
grep -q 'Instagram or YouTube by URL. The jar follows the URL.' /tmp/reelbox-err
grep -q 'Instagram account posts use ./reelbox instagram-account' /tmp/reelbox-err

echo "saved help is Instagram saved [collection]"
if "$REELBOX" instagram-saved >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "saved without a username should fail"
fi
grep -q 'Instagram saved \[collection\]' /tmp/reelbox-err

echo "collections help is Instagram saved collections"
if "$REELBOX" instagram-collections >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "collections without a username should fail"
fi
grep -q 'Instagram saved collections' /tmp/reelbox-err

echo "run help names the provider jar"
"$REELBOX" --dry-run run >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q "Instagram or YouTube URL: yt-dlp with that provider's jar." /tmp/reelbox-err
grep -q 'Name the provider with instagram or youtube when the URL does not.' /tmp/reelbox-err
grep -q -- '--help' /tmp/reelbox-out

echo "dry-run account reels"
DOWNLOADS="$TMP/downloads" COOKIES="$file" INCLUDE=reels \
  "$REELBOX" --dry-run instagram-account nasa --playlist-end 2 >/tmp/reelbox-out
grep -q 'dry-run: not executing' /tmp/reelbox-out
grep -q 'https://www.instagram.com/nasa/reels/' /tmp/reelbox-out
grep -q 'instagramaccount:include=reels' /tmp/reelbox-out
grep -q -- '--download-archive' /tmp/reelbox-out
grep -q '/downloads/instagram/.archive.txt' /tmp/reelbox-out
grep -q 'playlist_title' /tmp/reelbox-out
grep -q 'videos' /tmp/reelbox-out
grep -q -- '--playlist-end' /tmp/reelbox-out
grep -q -- '--match-filter' /tmp/reelbox-out
grep -q -- '--merge-output-format' /tmp/reelbox-out
if grep -q 'instagramsaved:' /tmp/reelbox-out; then
  fail "account should not use the saved-feed extractor"
fi
if grep -q 'saved videos' /tmp/reelbox-out || grep -q 'saved images' /tmp/reelbox-out; then
  fail "account download should not use saved videos or saved images"
fi
if grep -q 'saved reels' /tmp/reelbox-out || grep -q 'saved posts' /tmp/reelbox-out; then
  fail "account download should not revive saved reels or saved posts"
fi
if grep -q 'super-secret-session' /tmp/reelbox-out; then
  fail "account dry-run printed the session cookie"
fi

echo "dry-run account videos keeps the posts tab"
DOWNLOADS="$TMP/downloads" COOKIES="$file" INCLUDE=videos \
  "$REELBOX" instagram-account nasa --dry-run >/tmp/reelbox-out
grep -q 'https://www.instagram.com/nasa/posts/' /tmp/reelbox-out
grep -q 'instagramaccount:include=videos' /tmp/reelbox-out
grep -q -- '--match-filter' /tmp/reelbox-out
grep -q -- '--merge-output-format' /tmp/reelbox-out
grep -q '/downloads/instagram/.archive.txt' /tmp/reelbox-out

echo "dry-run account all keeps photos and skips the mp4 remux"
DOWNLOADS="$TMP/downloads" COOKIES="$file" INCLUDE=all \
  "$REELBOX" instagram-account nasa --dry-run >/tmp/reelbox-out
grep -q 'https://www.instagram.com/nasa/posts/' /tmp/reelbox-out
grep -q 'instagramaccount:include=all' /tmp/reelbox-out
grep -q 'playlist_title' /tmp/reelbox-out
grep -q 'videos' /tmp/reelbox-out
if grep -q -- '--merge-output-format' /tmp/reelbox-out; then
  fail "include=all should not force mp4"
fi
if grep -q -- '--match-filter' /tmp/reelbox-out; then
  fail "include=all should keep photos"
fi
if grep -q 'saved videos' /tmp/reelbox-out || grep -q 'saved images' /tmp/reelbox-out; then
  fail "include=all should not use saved folders"
fi

echo "account requires a username"
if COOKIES="$file" "$REELBOX" instagram-account --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "account without a name should fail"
fi
grep -q 'Usage: ./reelbox instagram-account' /tmp/reelbox-err
grep -q 'Instagram account posts' /tmp/reelbox-err
grep -q 'Instagram only' /tmp/reelbox-err
grep -q 'A YouTube channel is ./reelbox youtube-account CHANNEL' /tmp/reelbox-err

echo "account rejects a path-like username"
if COOKIES="$file" "$REELBOX" instagram-account '../etc/passwd' --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "path username should fail"
fi
grep -q 'Not an Instagram username' /tmp/reelbox-err

echo "account rejects a reserved path"
if COOKIES="$file" "$REELBOX" instagram-account reels --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "reels is not a username"
fi

echo "account rejects a bad include value"
if INCLUDE=memes COOKIES="$file" "$REELBOX" instagram-account nasa --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "bad INCLUDE should fail"
fi

echo "account requires cookies"
if DOWNLOADS="$TMP/downloads" COOKIES="$TMP/absent-cookies.txt" \
  "$REELBOX" instagram-account nasa --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "account without cookies should fail"
fi
grep -q 'Missing' /tmp/reelbox-err

echo "old command names print the new name and still run"
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run saved ada >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q './reelbox saved is now ./reelbox instagram-saved' /tmp/reelbox-err
grep -q 'https://www.instagram.com/ada/saved/' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run account nasa >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q './reelbox account is now ./reelbox instagram-account' /tmp/reelbox-err
grep -q 'https://www.instagram.com/nasa/reels/' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run collections ada >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q './reelbox collections is now ./reelbox instagram-collections' /tmp/reelbox-err
grep -q '/ada/saved/collections/' /tmp/reelbox-out
COOKIES="$file" "$REELBOX" check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q './reelbox check-cookies is now ./reelbox instagram-check-cookies' /tmp/reelbox-err
grep -q 'sessionid, csrftoken, ds_user_id present' /tmp/reelbox-out
if grep -q 'super-secret-session' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "old check-cookies name printed the session cookie"
fi

write_youtube_cookies() {
  local mode="$1"
  local extra="${2:-}"
  local file="$TMP/youtube-cookies.txt"
  {
    printf '%s\n' '# Netscape HTTP Cookie File'
    printf '%s\n' $'.youtube.com\tTRUE\t/\tTRUE\t0\tLOGIN_INFO\tyoutube-login-secret'
    printf '%s\n' $'.youtube.com\tTRUE\t/\tTRUE\t0\tSAPISID\tyoutube-sapisid-secret'
    if [[ "$extra" == google ]]; then
      printf '%s\n' $'.google.com\tTRUE\t/\tTRUE\t0\tSID\tgoogle-sid-secret'
    fi
  } > "$file"
  chmod "$mode" "$file"
  printf '%s\n' "$file"
}

echo "instagram check rejects a youtube-only jar"
yfile=$(write_youtube_cookies 600)
if COOKIES="$yfile" "$REELBOX" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "youtube jar should not pass the instagram check"
fi
grep -q 'sessionid:MISSING' /tmp/reelbox-err
if grep -q 'youtube-login-secret' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "youtube cookie value leaked through the instagram check"
fi

echo "dry-run youtube-saved is Watch Later"
yfile=$(write_youtube_cookies 600)
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" --dry-run youtube-saved --playlist-end 2 >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'dry-run: not executing' /tmp/reelbox-out
grep -q 'youtube.com/playlist' /tmp/reelbox-out
grep -q 'list=WL' /tmp/reelbox-out
grep -q '/downloads/youtube/watch-later/videos/' /tmp/reelbox-out
grep -q '/downloads/youtube/.archive.txt' /tmp/reelbox-out
grep -q -- '--download-archive' /tmp/reelbox-out
grep -q -- '--playlist-end' /tmp/reelbox-out
grep -q -- '--cookies' /tmp/reelbox-out
grep -q -- '--sleep-requests' /tmp/reelbox-out
grep -q -- '--merge-output-format' /tmp/reelbox-out
grep -q 'LOGIN_INFO and a SAPISID cookie present' /tmp/reelbox-out
if grep -q 'after_move:' /tmp/reelbox-out; then
  fail "youtube-saved should not run a per-file exec"
fi
if grep -q 'instagram' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "youtube-saved should not use the instagram extractor or archive"
fi
if grep -q '/downloads/instagram/.archive.txt' /tmp/reelbox-out; then
  fail "youtube-saved should use the youtube archive"
fi
if grep -q 'youtube-login-secret' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "youtube-saved dry-run printed the login cookie"
fi
if grep -q 'youtube-sapisid-secret' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "youtube-saved dry-run printed the sapisid cookie"
fi

echo "youtube-saved treats a bare word as a playlist name, not a channel"
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" youtube-saved nasa --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'feed/playlists' /tmp/reelbox-out
grep -q 'downloads/youtube/nasa/videos/' /tmp/reelbox-out
grep -q 'downloads/youtube/.archive.txt' /tmp/reelbox-out
if grep -q '/downloads/youtube/nasa/videos/' /tmp/reelbox-out; then
  fail "named playlist dry-run should not print the container path"
fi
if grep -q '@nasa' /tmp/reelbox-out; then
  fail "youtube-saved should not download the nasa channel"
fi
if grep -q 'list=WL' /tmp/reelbox-out; then
  fail "a named playlist is not Watch Later"
fi

echo "youtube-saved rejects a channel URL and a second list"
if COOKIES="$yfile" "$REELBOX" youtube-saved 'https://www.youtube.com/@nasa' --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "a channel URL is not a playlist"
fi
grep -q 'Not a YouTube playlist' /tmp/reelbox-err
grep -q 'youtube-account' /tmp/reelbox-err
if COOKIES="$yfile" "$REELBOX" youtube-saved WL extra --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "youtube-saved takes one playlist"
fi
grep -q 'Usage: ./reelbox youtube-saved' /tmp/reelbox-err

echo "youtube-saved requires a youtube login"
if DOWNLOADS="$TMP/downloads" COOKIES="$TMP/absent-cookies.txt" \
  "$REELBOX" youtube-saved --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "youtube-saved without cookies should fail"
fi
grep -q 'Missing' /tmp/reelbox-err
grep -q 'youtube.com' /tmp/reelbox-err

echo "youtube-saved rejects an instagram jar"
file=$(write_cookies 600)
if COOKIES="$file" "$REELBOX" youtube-saved --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "instagram jar should not pass the youtube check"
fi
grep -q 'LOGIN_INFO:MISSING' /tmp/reelbox-err
grep -q 'SAPISID:MISSING' /tmp/reelbox-err
grep -q 'Export only youtube.com' /tmp/reelbox-err
if grep -q 'super-secret-session' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "instagram session leaked through youtube-saved"
fi

echo "youtube-saved rejects a world-readable jar"
yfile=$(write_youtube_cookies 644)
if COOKIES="$yfile" "$REELBOX" youtube-saved --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "mode 644 should fail for youtube cookies"
fi
grep -q 'chmod 600' /tmp/reelbox-err
if grep -q 'youtube-login-secret' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "world-readable check printed the login cookie"
fi

echo "youtube-saved allows google.com beside youtube.com"
yfile=$(write_youtube_cookies 600 google)
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" --dry-run youtube-saved >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'list=WL' /tmp/reelbox-out
if grep -q 'google-sid-secret' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "google cookie value leaked"
fi
if grep -q 'Export only youtube.com' /tmp/reelbox-err; then
  fail "google.com should be allowed in a youtube jar"
fi

echo "SAPISID on google.com does not count as a youtube login"
printf '%s\n' '# Netscape HTTP Cookie File' > "$TMP/google-only-sapisid.txt"
printf '%s\n' $'.youtube.com\tTRUE\t/\tTRUE\t0\tLOGIN_INFO\tyoutube-login-secret' >> "$TMP/google-only-sapisid.txt"
printf '%s\n' $'.google.com\tTRUE\t/\tTRUE\t0\tSAPISID\tgoogle-sapisid-secret' >> "$TMP/google-only-sapisid.txt"
chmod 600 "$TMP/google-only-sapisid.txt"
if COOKIES="$TMP/google-only-sapisid.txt" "$REELBOX" youtube-saved --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "SAPISID must be on youtube.com"
fi
grep -q 'SAPISID:MISSING' /tmp/reelbox-err
if grep -q 'google-sapisid-secret' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "google sapisid leaked"
fi

echo "secure papisid counts as the youtube session cookie"
printf '%s\n' '# Netscape HTTP Cookie File' > "$TMP/papisid.txt"
printf '%s\n' $'.youtube.com\tTRUE\t/\tTRUE\t0\tLOGIN_INFO\tyoutube-login-secret' >> "$TMP/papisid.txt"
printf '%s\n' $'.youtube.com\tTRUE\t/\tTRUE\t0\t__Secure-3PAPISID\tsecure-papisid-secret' >> "$TMP/papisid.txt"
chmod 600 "$TMP/papisid.txt"
DOWNLOADS="$TMP/downloads" COOKIES="$TMP/papisid.txt" \
  "$REELBOX" --dry-run youtube-saved >/tmp/reelbox-out
grep -q 'SAPISID cookie present' /tmp/reelbox-out
if grep -q 'secure-papisid-secret' /tmp/reelbox-out; then
  fail "secure papisid leaked"
fi

echo "dry-run youtube-account accepts a name, a handle, and a channel URL"
yfile=$(write_youtube_cookies 600)
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" INCLUDE=memes \
  "$REELBOX" --dry-run youtube-account nasa --playlist-end 2 >/tmp/reelbox-out
grep -q 'https://www.youtube.com/@nasa/videos' /tmp/reelbox-out
grep -q '/downloads/youtube/nasa/videos/' /tmp/reelbox-out
grep -q '/downloads/youtube/.archive.txt' /tmp/reelbox-out
grep -q -- '--playlist-end' /tmp/reelbox-out
grep -q -- '--merge-output-format' /tmp/reelbox-out
if grep -q 'instagram' /tmp/reelbox-out; then
  fail "youtube-account should not use instagram"
fi
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" youtube-account '@NASA' --dry-run >/tmp/reelbox-out
grep -q 'https://www.youtube.com/@NASA/videos' /tmp/reelbox-out
grep -q '/downloads/youtube/NASA/videos/' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" youtube-account 'https://www.youtube.com/channel/UCYO_jab_esuFRV4b17AJtAw' --dry-run >/tmp/reelbox-out
grep -q 'https://www.youtube.com/channel/UCYO_jab_esuFRV4b17AJtAw/videos' /tmp/reelbox-out
grep -q '/downloads/youtube/UCYO_jab_esuFRV4b17AJtAw/videos/' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" youtube-account 'https://www.youtube.com/c/3blue1brown' --dry-run >/tmp/reelbox-out
grep -q 'https://www.youtube.com/c/3blue1brown/videos' /tmp/reelbox-out
grep -q '/downloads/youtube/3blue1brown/videos/' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" youtube-account 'https://m.youtube.com/user/NASAtelevision/' --dry-run >/tmp/reelbox-out
grep -q 'https://www.youtube.com/user/NASAtelevision/videos' /tmp/reelbox-out
grep -q '/downloads/youtube/NASAtelevision/videos/' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" youtube-account 'https://www.youtube.com/@nasa/shorts?si=abc#frag' --dry-run >/tmp/reelbox-out
grep -q 'https://www.youtube.com/@nasa/shorts' /tmp/reelbox-out
if grep -q 'si=abc' /tmp/reelbox-out; then
  fail "channel URL query should be dropped"
fi
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" youtube-account 'https://www.youtube.com:443/@nasa%2Dtv' --dry-run >/tmp/reelbox-out
grep -q 'https://www.youtube.com/@nasa-tv/videos' /tmp/reelbox-out
grep -q '/downloads/youtube/nasa-tv/videos/' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" youtube-account UCYO_jab_esuFRV4b17AJtAw --dry-run >/tmp/reelbox-out
grep -q 'https://www.youtube.com/channel/UCYO_jab_esuFRV4b17AJtAw/videos' /tmp/reelbox-out

echo "youtube-account rejects videos, other sites, and path tricks"
reject_channel() {
  local label="$1"
  shift
  if COOKIES="$yfile" "$REELBOX" youtube-account "$@" --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
    fail "$label should fail"
  fi
  grep -q 'Not a YouTube channel' /tmp/reelbox-err
}
reject_channel 'watch url' 'https://www.youtube.com/watch?v=abcdefghijk'
reject_channel 'youtu.be' 'https://youtu.be/abcdefghijk'
reject_channel 'playlist url' 'https://www.youtube.com/playlist?list=PL0123456789'
reject_channel 'other site' 'https://example.com/@nasa'
reject_channel 'path' '../etc/passwd'
reject_channel 'reserved shorts' shorts
reject_channel 'userinfo' 'https://user:pass@www.youtube.com/@nasa'
reject_channel 'dotdot' 'https://www.youtube.com/c/%2e%2e'
reject_channel 'encoded slash' 'https://www.youtube.com/@nasa%2Fsecret'
if COOKIES="$yfile" "$REELBOX" youtube-account 'https://www.youtube.com/@nasa/playlists' --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "playlists tab should fail"
fi
grep -q 'Not a YouTube channel video tab' /tmp/reelbox-err

echo "download uses the jar for the URL"
yfile=$(write_youtube_cookies 600)
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" download --dry-run 'https://www.youtube.com/watch?v=abcdefghijk' >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q -- '--cookies' /tmp/reelbox-out
grep -q 'abcdefghijk' /tmp/reelbox-out
grep -q 'LOGIN_INFO and a SAPISID cookie present' /tmp/reelbox-out
if grep -q 'youtube-login-secret' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "download dry-run printed the youtube login cookie"
fi
file=$(write_cookies 600)
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" download --dry-run 'https://www.instagram.com/reel/Cabc123/' >/tmp/reelbox-out
grep -q -- '--cookies' /tmp/reelbox-out
grep -q 'https://www.instagram.com/reel/Cabc123/' /tmp/reelbox-out
grep -q 'sessionid, csrftoken, ds_user_id present' /tmp/reelbox-out
if grep -q 'super-secret-session' /tmp/reelbox-out; then
  fail "download dry-run printed the instagram session"
fi
if COOKIES="$file" "$REELBOX" download --dry-run 'https://example.com/video.mp4' >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "an instagram jar does not make an unknown provider known"
fi
grep -q 'Unknown provider' /tmp/reelbox-err

echo "legacy channel URL and live tab"
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" youtube-account 'https://www.youtube.com/NASA' --dry-run >/tmp/reelbox-out
grep -q 'https://www.youtube.com/NASA/videos' /tmp/reelbox-out
grep -q '/downloads/youtube/NASA/videos/' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" youtube-account 'https://www.youtube.com/@nasa/live' --dry-run >/tmp/reelbox-out
grep -q 'https://www.youtube.com/@nasa/live' /tmp/reelbox-out

echo "youtube-account requires a channel and cookies"
if COOKIES="$yfile" "$REELBOX" youtube-account --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "youtube-account without a channel should fail"
fi
grep -q 'Usage: ./reelbox youtube-account' /tmp/reelbox-err
if DOWNLOADS="$TMP/downloads" COOKIES="$TMP/absent-cookies.txt" \
  "$REELBOX" youtube-account nasa --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "youtube-account without cookies should fail"
fi
grep -q 'Missing' /tmp/reelbox-err

echo "moved image lands in images and a video stays in videos"
move_root="$TMP/media-move"
mkdir -p "$move_root/youtube/nasa/videos"
printf 'video' > "$move_root/youtube/nasa/videos/clip.mp4"
printf 'photo' > "$move_root/youtube/nasa/videos/still.jpg"
printf 'meta' > "$move_root/youtube/nasa/videos/still.jpg.info.json"
printf 'thumb' > "$move_root/youtube/nasa/videos/plain.webp"
awk '/^youtube_move_images\(\)/,/^}$/' "$REELBOX_SRC" > "$TMP/move.sh"
DOWNLOADS="$move_root" bash -c 'source "$1"; youtube_move_images nasa' bash "$TMP/move.sh"
if [[ ! -f "$move_root/youtube/nasa/videos/clip.mp4" ]]; then
  fail "mp4 should stay in videos"
fi
if [[ -e "$move_root/youtube/nasa/images/clip.mp4" ]]; then
  fail "mp4 should not move to images"
fi
if [[ ! -f "$move_root/youtube/nasa/images/still.jpg" ]]; then
  fail "jpg should move to images"
fi
if [[ ! -f "$move_root/youtube/nasa/images/still.jpg.info.json" ]]; then
  fail "jpg sidecar should move to images"
fi
if [[ -e "$move_root/youtube/nasa/videos/still.jpg" ]]; then
  fail "jpg should leave videos"
fi
if [[ ! -f "$move_root/youtube/nasa/images/plain.webp" ]]; then
  fail "webp should move to images"
fi
mkdir -p "$TMP/downloads/youtube/watch-later/videos"
printf 'photo' > "$TMP/downloads/youtube/watch-later/videos/keep.jpg"
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" --dry-run youtube-saved >/tmp/reelbox-out
if [[ ! -f "$TMP/downloads/youtube/watch-later/videos/keep.jpg" ]]; then
  fail "dry-run should not move images"
fi

echo "youtube-saved accepts Watch Later, Liked, an id, and a playlist URL"
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" --dry-run youtube-saved 'Watch Later' >/tmp/reelbox-out
grep -q 'list=WL' /tmp/reelbox-out
grep -q '/downloads/youtube/watch-later/videos/' /tmp/reelbox-out
grep -q '/downloads/youtube/.archive.txt' /tmp/reelbox-out
if grep -q 'feed/playlists' /tmp/reelbox-out; then
  fail "Watch Later does not need a playlist lookup"
fi
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" youtube-saved 'Liked videos' --dry-run >/tmp/reelbox-out
grep -q 'list=LL' /tmp/reelbox-out
grep -q '/downloads/youtube/liked/videos/' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" --dry-run youtube-saved PLabcdefghij >/tmp/reelbox-out
grep -q 'list=PLabcdefghij' /tmp/reelbox-out
grep -q '/downloads/youtube/PLabcdefghij/videos/' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" --dry-run youtube-saved 'https://www.youtube.com/playlist?list=WL' >/tmp/reelbox-out
grep -q 'list=WL' /tmp/reelbox-out
grep -q '/downloads/youtube/watch-later/videos/' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" --dry-run youtube-saved 'https://music.youtube.com/watch?v=abcdefghijk&list=PLabcdefghij' >/tmp/reelbox-out
grep -q 'list=PLabcdefghij' /tmp/reelbox-out
grep -q 'www.youtube.com/playlist' /tmp/reelbox-out
if grep -q 'music.youtube.com' /tmp/reelbox-out; then
  fail "a playlist URL should download the playlist, not stay on music.youtube.com"
fi
if COOKIES="$yfile" "$REELBOX" youtube-saved 'https://www.youtube.com/watch?v=abcdefghijk' --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "a video URL is not a playlist"
fi

echo "playlist title match ignores videos and duplicate ids"
sed -n '/^# --- youtube playlist match (tested) ---$/,/^# --- end youtube playlist match ---$/p' "$REELBOX_SRC" > "$TMP/match.sh"
matched=$(bash -c 'source "$1"; printf "%s\n" \
  "Road Trips | PLabcdefghij | https://www.youtube.com/playlist?list=PLabcdefghij" \
  "Road Trips | PLabcdefghij | https://www.youtube.com/playlist?list=PLabcdefghij" \
  "Clip | dQw4w9WgXcQ | https://www.youtube.com/watch?v=dQw4w9WgXcQ" \
  | youtube_match_playlist_catalog "road-trips"' bash "$TMP/match.sh")
if [[ "$matched" != PLabcdefghij ]]; then
  fail "expected playlist id PLabcdefghij, got $matched"
fi
if bash -c 'source "$1"; printf "%s\n" "Nope | PLabcdefghij | https://www.youtube.com/playlist?list=PLabcdefghij" | youtube_match_playlist_catalog "Road Trips"' bash "$TMP/match.sh" >/tmp/reelbox-out; then
  fail "a different title should not match"
fi
if bash -c 'source "$1"; printf "%s\n" \
  "Road Trips | PLabcdefghij | https://www.youtube.com/playlist?list=PLabcdefghij" \
  "Road Trips | PLzzzzzzzzzz | https://www.youtube.com/playlist?list=PLzzzzzzzzzz" \
  | youtube_match_playlist_catalog "Road Trips"' bash "$TMP/match.sh" >/tmp/reelbox-out; then
  fail "two playlists with the same title should not pick one"
fi

echo "printed download paths are relative to downloads"
sed -n '/^# --- download path display (tested) ---$/,/^# --- end download path display ---$/p' "$REELBOX_SRC" > "$TMP/paths.sh"
shown=$(DOWNLOADS=/Users/ada/reelbox/downloads bash -c 'source "$1"; shorten_download_line "[download] Destination: /Users/ada/reelbox/downloads/instagram/ada/saved videos/someone - a very long filename.mp4"' bash "$TMP/paths.sh")
if [[ "$shown" != "[download] Destination: downloads/instagram/ada/saved videos/someone - a very long filename.mp4" ]]; then
  fail "host download path was not shortened: $shown"
fi
shown=$(DOWNLOADS=/Users/ada/reelbox/downloads bash -c 'source "$1"; shorten_download_line "[download] Destination: /downloads/youtube/watch-later/videos/A Long Title [abcdefghijk].mp4"' bash "$TMP/paths.sh")
if [[ "$shown" != "[download] Destination: downloads/youtube/watch-later/videos/A Long Title [abcdefghijk].mp4" ]]; then
  fail "container download path was not shortened: $shown"
fi
shown=$(DOWNLOADS=/Users/ada/reelbox/downloads bash -c 'source "$1"; shorten_download_line "$2"' bash "$TMP/paths.sh" \
  '[Merger] Merging formats into "/downloads/youtube/nasa/videos/clip.mp4"')
if [[ "$shown" != '[Merger] Merging formats into "downloads/youtube/nasa/videos/clip.mp4"' ]]; then
  fail "quoted download path was not shortened: $shown"
fi
shown=$(DOWNLOADS=/Users/ada/reelbox/downloads bash -c 'source "$1"; shorten_download_line "Missing /Users/ada/.local/share/reelbox/cookies.txt"' bash "$TMP/paths.sh")
if [[ "$shown" != "Missing /Users/ada/.local/share/reelbox/cookies.txt" ]]; then
  fail "a path outside downloads was rewritten: $shown"
fi
if DOWNLOADS=/Users/ada/reelbox/downloads bash -c 'source "$1"; shorten_podman_output false' bash "$TMP/paths.sh"; then
  fail "a failed command should still fail after path shortening"
fi
captured=$(DOWNLOADS=/Users/ada/reelbox/downloads bash -c '
  source "$1"
  shorten_podman_output printf "%s\n" \
    "Road Trips | PLabcdefghij | https://www.youtube.com/playlist?list=PLabcdefghij" \
    "[download] Destination: /downloads/youtube/Road Trips/videos/A Long Title [abc].mp4"
' bash "$TMP/paths.sh")
if [[ "$captured" != "Road Trips | PLabcdefghij | https://www.youtube.com/playlist?list=PLabcdefghij
[download] Destination: downloads/youtube/Road Trips/videos/A Long Title [abc].mp4" ]]; then
  fail "shortened command output changed the playlist line: $captured"
fi
err=$(DOWNLOADS=/Users/ada/reelbox/downloads bash -c '
  source "$1"
  shorten_podman_output bash -c "printf \"%s\n\" \"failed /downloads/instagram/ada/saved videos/clip.mp4\" >&2"
' bash "$TMP/paths.sh" 2>&1 >/dev/null)
if [[ "$err" != "failed downloads/instagram/ada/saved videos/clip.mp4" ]]; then
  fail "stderr download path was not shortened: $err"
fi

echo "DOWNLOADS defaults to the downloads directory next to reelbox"
mkdir -p "$TMP/checkout/server/config"
cp "$REELBOX" "$TMP/checkout/reelbox"
cp "$REELBOX_SRC" "$TMP/checkout/server/reelbox"
cp "$ROOT/server/config/yt-dlp.conf" "$TMP/checkout/server/config/yt-dlp.conf"
chmod +x "$TMP/checkout/reelbox" "$TMP/checkout/server/reelbox"
env -u DOWNLOADS -u WHISPER_CACHE -u HF_HUB_CACHE -u HUGGINGFACE_HUB_CACHE -u HF_HOME -u XDG_CACHE_HOME \
  "$TMP/checkout/reelbox" help >/tmp/reelbox-out
grep -q "Downloads go to $TMP/checkout/downloads" /tmp/reelbox-out
grep -q 'downloads/<rest>' /tmp/reelbox-out

echo "tilde in DOWNLOADS is the mounted downloads directory"
file=$(write_cookies 600)
HOME="$TMP/home" DOWNLOADS='~/Downloads/reelbox' COOKIES="$file" \
  "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out
mount_line "src=$TMP/home/Downloads/reelbox,dst=/downloads"
grep -q '/downloads/instagram/.archive.txt' /tmp/reelbox-out
if mount_line "src=$ROOT/downloads,dst=/downloads"; then
  fail "DOWNLOADS should replace the repo downloads mount"
fi
if grep -q '~/Downloads/reelbox' /tmp/reelbox-out; then
  fail "tilde in DOWNLOADS was not expanded"
fi

echo "DOWNLOADS in .env expands a tilde and the environment wins"
printf '%s\n' 'DOWNLOADS=~/Downloads/reelbox' > "$TMP/checkout/.env"
HOME="$TMP/home" env -u DOWNLOADS COOKIES="$file" \
  "$TMP/checkout/reelbox" download --dry-run 'https://www.instagram.com/reel/Cabc123/' >/tmp/reelbox-out
mount_line "src=$TMP/home/Downloads/reelbox,dst=/downloads"
HOME="$TMP/home" DOWNLOADS="$TMP/from-env" COOKIES="$file" \
  "$TMP/checkout/reelbox" download --dry-run 'https://www.instagram.com/reel/Cabc123/' >/tmp/reelbox-out
mount_line "src=$TMP/from-env,dst=/downloads"
if mount_line "src=$TMP/home/Downloads/reelbox,dst=/downloads"; then
  fail "an environment DOWNLOADS should win over .env"
fi

echo "a downloads path stays relative to that downloads root"
sed -n '/^# --- path settings (tested) ---$/,/^# --- end path settings ---$/p' "$REELBOX_SRC" > "$TMP/settings.sh"
sed -n '/^# --- download path display (tested) ---$/,/^# --- end download path display ---$/p' "$REELBOX_SRC" > "$TMP/paths.sh"
shown=$(HOME=/Users/ada bash -c '
  source "$1"
  source "$2"
  DOWNLOADS=$(expand_user_path "~/Downloads/reelbox")
  shorten_download_line "[download] Destination: ${DOWNLOADS}/instagram/ada/saved videos/clip.mp4"
' bash "$TMP/settings.sh" "$TMP/paths.sh")
if [[ "$shown" != "[download] Destination: downloads/instagram/ada/saved videos/clip.mp4" ]]; then
  fail "tilde downloads path was not shortened: $shown"
fi
shown=$(HOME=/Users/ada bash -c '
  source "$1"
  DOWNLOADS=$(expand_user_path "\$HOME/Downloads/reelbox")
  printf "%s" "$DOWNLOADS"
' bash "$TMP/settings.sh")
if [[ "$shown" != /Users/ada/Downloads/reelbox ]]; then
  fail "\$HOME in DOWNLOADS was not expanded: $shown"
fi

echo "whisper cache defaults to the Hugging Face hub cache"
cache=$(HOME=/Users/ada env -u HF_HUB_CACHE -u HUGGINGFACE_HUB_CACHE -u HF_HOME -u XDG_CACHE_HOME \
  bash -c 'source "$1"; default_whisper_cache' bash "$TMP/settings.sh")
if [[ "$cache" != /Users/ada/.cache/huggingface/hub ]]; then
  fail "default whisper cache should be the Hugging Face hub, got $cache"
fi
cache=$(HOME=/Users/ada HF_HUB_CACHE='~/models/hub' \
  bash -c 'source "$1"; default_whisper_cache' bash "$TMP/settings.sh")
if [[ "$cache" != /Users/ada/models/hub ]]; then
  fail "HF_HUB_CACHE should be the whisper cache, got $cache"
fi
cache=$(HOME=/Users/ada HF_HOME='~/hf' \
  bash -c 'source "$1"; unset HF_HUB_CACHE HUGGINGFACE_HUB_CACHE; default_whisper_cache' bash "$TMP/settings.sh")
if [[ "$cache" != /Users/ada/hf/hub ]]; then
  fail "HF_HOME/hub should be the whisper cache, got $cache"
fi
cache=$(HOME=/Users/ada XDG_CACHE_HOME=/var/xdg \
  bash -c 'source "$1"; unset HF_HUB_CACHE HUGGINGFACE_HUB_CACHE HF_HOME; default_whisper_cache' bash "$TMP/settings.sh")
if [[ "$cache" != /var/xdg/huggingface/hub ]]; then
  fail "XDG_CACHE_HOME should select the whisper cache, got $cache"
fi
cache=$(HOME=/Users/ada HF_HUB_CACHE=/explicit/hub HF_HOME=/other \
  bash -c 'source "$1"; default_whisper_cache' bash "$TMP/settings.sh")
if [[ "$cache" != /explicit/hub ]]; then
  fail "HF_HUB_CACHE should win over HF_HOME, got $cache"
fi
cache=$(HOME=/Users/ada HUGGINGFACE_HUB_CACHE='~/legacy/hub' \
  bash -c 'source "$1"; unset HF_HUB_CACHE; default_whisper_cache' bash "$TMP/settings.sh")
if [[ "$cache" != /Users/ada/legacy/hub ]]; then
  fail "HUGGINGFACE_HUB_CACHE should be used when HF_HUB_CACHE is unset, got $cache"
fi

echo "WHISPER_CACHE overrides the Hugging Face location and expands a tilde"
HOME="$TMP/home" WHISPER_CACHE='~/Library/Caches/whisper' DOWNLOADS="$TMP/downloads" \
  env -u HF_HUB_CACHE -u HUGGINGFACE_HUB_CACHE -u HF_HOME -u XDG_CACHE_HOME \
  "$REELBOX" transcribe --dry-run >/tmp/reelbox-out
mount_line "src=$TMP/home/Library/Caches/whisper,dst=/var/cache/huggingface/hub"
if mount_line "src=$TMP/home/.cache/huggingface/hub,dst=/var/cache/huggingface/hub"; then
  fail "WHISPER_CACHE should replace the default hub cache"
fi
WHISPER_CACHE="$TMP/custom-cache" HF_HUB_CACHE="$TMP/hf-hub" DOWNLOADS="$TMP/downloads" \
  "$REELBOX" transcribe --dry-run >/tmp/reelbox-out
mount_line "src=$TMP/custom-cache,dst=/var/cache/huggingface/hub"
if mount_line "src=$TMP/hf-hub,dst=/var/cache/huggingface/hub"; then
  fail "WHISPER_CACHE should win over HF_HUB_CACHE"
fi

echo "reelbox has no organize command and does not move lists itself"
if grep -q 'organize' "$REELBOX_SRC"; then
  fail "organize must not come back"
fi
if grep -q 'move-instagram-lists-once' "$REELBOX_SRC"; then
  fail "the one-shot move is not part of reelbox"
fi

echo "HttpOnly cookie lines count"
printf '%s\n' '# Netscape HTTP Cookie File' > "$TMP/httponly.txt"
printf '%s\n' '#HttpOnly_.instagram.com	TRUE	/	TRUE	0	sessionid	http-only-session' >> "$TMP/httponly.txt"
printf '%s\n' '#HttpOnly_.instagram.com	TRUE	/	TRUE	0	csrftoken	http-only-csrf' >> "$TMP/httponly.txt"
printf '%s\n' '#HttpOnly_.instagram.com	TRUE	/	TRUE	0	ds_user_id	http-only-user' >> "$TMP/httponly.txt"
chmod 600 "$TMP/httponly.txt"
COOKIES="$TMP/httponly.txt" "$REELBOX" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'sessionid, csrftoken, ds_user_id present' /tmp/reelbox-out
if grep -q 'http-only-session' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "httponly cookie value leaked"
fi
printf '%s\n' '#HttpOnly_.evil.example	TRUE	/	TRUE	0	sid	evil-secret' >> "$TMP/httponly.txt"
if COOKIES="$TMP/httponly.txt" "$REELBOX" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "an HttpOnly cookie on another site should fail the single-site check"
fi
grep -q 'Export only instagram.com' /tmp/reelbox-err
if grep -q 'evil-secret' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "other-site httponly value leaked"
fi

echo "HttpOnly youtube login counts"
printf '%s\n' '# Netscape HTTP Cookie File' > "$TMP/yt-httponly.txt"
printf '%s\n' '#HttpOnly_.youtube.com	TRUE	/	TRUE	0	LOGIN_INFO	http-only-login' >> "$TMP/yt-httponly.txt"
printf '%s\n' '#HttpOnly_.youtube.com	TRUE	/	TRUE	0	SAPISID	http-only-sapisid' >> "$TMP/yt-httponly.txt"
chmod 600 "$TMP/yt-httponly.txt"
DOWNLOADS="$TMP/downloads" COOKIES="$TMP/yt-httponly.txt" \
  "$REELBOX" --dry-run youtube-saved >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'LOGIN_INFO and a SAPISID cookie present' /tmp/reelbox-out
if grep -q 'http-only-login' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "httponly youtube login leaked"
fi

echo "run uses the same cookie checks"
file=$(write_cookies 644)
if COOKIES="$file" "$REELBOX" run --dry-run 'https://www.instagram.com/reel/Cabc123/' >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "run should reject a world-readable jar"
fi
grep -q 'chmod 600' /tmp/reelbox-err
file=$(write_cookies 600)
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" run --dry-run 'https://www.instagram.com/reel/Cabc123/' >/tmp/reelbox-out
grep -q -- '--cookies' /tmp/reelbox-out
mount_line "src=$file,dst=/cookies/cookies.txt"
echo "a mounted jar comes with one --cookies argument, from one place"
for words in "run --dry-run https://www.instagram.com/reel/Cabc123/" \
  "--dry-run instagram-saved ada" "--dry-run instagram-account ada" \
  "--dry-run download https://www.instagram.com/reel/Cabc123/"; do
  # shellcheck disable=SC2086
  DOWNLOADS="$TMP/downloads" COOKIES="$file" "$REELBOX" $words >/tmp/reelbox-out 2>/tmp/reelbox-err
  test "$(grep -o -- '--cookies /cookies/cookies.txt' /tmp/reelbox-out | wc -l)" -eq 1 \
    || fail "$words should pass --cookies once"
  mount_line "src=$file,dst=/cookies/cookies.txt" || fail "$words should mount the jar"
done
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" run --dry-run --cookies /elsewhere/own.txt 'https://www.instagram.com/reel/Cabc123/' >/tmp/reelbox-out
test "$(grep -o -- '--cookies' /tmp/reelbox-out | wc -l)" -eq 1 \
  || fail "a --cookies of the caller should not get a second one"
DOWNLOADS="$TMP/downloads" "$REELBOX" --dry-run doctor >/tmp/reelbox-out 2>/dev/null || true
if grep -q -- '--cookies /cookies/cookies.txt' /tmp/reelbox-out; then
  fail "a command with no jar should not pass --cookies"
fi
if DOWNLOADS="$TMP/downloads" COOKIES="$TMP/missing-run-cookies.txt" \
  "$REELBOX" run --dry-run 'https://example.com/video.mp4' >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "run of an unknown provider should fail"
fi
grep -q 'Unknown provider' /tmp/reelbox-err
if grep -q '/cookies/cookies.txt' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "run of an unknown provider should not mount a jar"
fi

echo "an instagram download uses the shared archive"
file=$(write_cookies 600)
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" download --dry-run 'https://www.instagram.com/reel/Cabc123/' >/tmp/reelbox-out
grep -q '/downloads/instagram/.archive.txt' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$yfile" \
  "$REELBOX" download --dry-run 'https://www.youtube.com/watch?v=abcdefghijk' >/tmp/reelbox-out
if grep -q '/downloads/instagram/.archive.txt' /tmp/reelbox-out; then
  fail "a youtube download should not use the instagram archive"
fi

echo "saved downloads use Posts by the username"
file=$(write_cookies 600)
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out
grep -F -q 'Posts\ by' /tmp/reelbox-out
grep -F -q 'playlist_title\,saved' /tmp/reelbox-out
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" instagram-saved ada 'My Reels' --dry-run >/tmp/reelbox-out
grep -F -q 'Posts\ by' /tmp/reelbox-out
grep -q 'list_name' /tmp/reelbox-out
if grep -q '/%(list_name)s/%(playlist_title)s' /tmp/reelbox-out && grep -q '/videos/' /tmp/reelbox-out; then
  fail "a named collection should not use videos/"
fi

echo "a colon in DOWNLOADS uses a mount that keeps the colon"
DOWNLOADS="$TMP/colon:box" COOKIES="$yfile" \
  "$REELBOX" download --dry-run 'https://youtu.be/abcdefghijk' >/tmp/reelbox-out
grep -q -- '--mount' /tmp/reelbox-out
grep -F -q "src=$TMP/colon:box" /tmp/reelbox-out
grep -F -q 'dst=/downloads' /tmp/reelbox-out

echo "a comma in DOWNLOADS is refused in one place"
if DOWNLOADS="$TMP/comma,box" COOKIES="$yfile" \
  "$REELBOX" download --dry-run 'https://youtu.be/abcdefghijk' >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "a comma in a mount path should fail"
fi
grep -q 'comma cannot be mounted' /tmp/reelbox-err

echo "transcribe --model is the banner"
DOWNLOADS="$TMP/downloads" \
  "$REELBOX" transcribe --dry-run --model tiny "$TMP/downloads/clip.mp4" >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'transcribing with Whisper tiny' /tmp/reelbox-err
if grep -q 'transcribing with Whisper medium' /tmp/reelbox-err; then
  fail "the banner ignored --model"
fi
DOWNLOADS="$TMP/downloads" \
  "$REELBOX" transcribe --dry-run --model=small --force "$TMP/downloads/clip.mp4" >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 're-transcribing with Whisper small' /tmp/reelbox-err

echo "a symlinked downloads directory accepts the real path"
link_real="$TMP/link-real"
mkdir -p "$link_real/instagram"
printf 'x' > "$link_real/instagram/clip.mp4"
ln -s "$link_real" "$TMP/link-downloads"
DOWNLOADS="$TMP/link-downloads" \
  "$REELBOX" transcribe --dry-run "$link_real/instagram/clip.mp4" >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q '/downloads/instagram/clip.mp4' /tmp/reelbox-out
DOWNLOADS="$link_real" \
  "$REELBOX" transcribe --dry-run "$TMP/link-downloads/instagram/clip.mp4" >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q '/downloads/instagram/clip.mp4' /tmp/reelbox-out

echo "printed paths do not glue a foreign downloads directory"
sed -n '/^# --- download path display (tested) ---$/,/^# --- end download path display ---$/p' "$REELBOX_SRC" > "$TMP/paths.sh"
shown=$(DOWNLOADS=/Users/ada/reelbox/downloads bash -c 'source "$1"; shorten_download_line "/Users/ada/other/downloads/clip.mp4"' bash "$TMP/paths.sh")
if [[ "$shown" != /Users/ada/other/downloads/clip.mp4 ]]; then
  fail "a path outside DOWNLOADS lost its slash: $shown"
fi
shown=$(DOWNLOADS=/Users/ada/reelbox/downloads bash -c 'source "$1"; shorten_download_line "/Users/ada/reelbox/downloads/downloads/clip.mp4"' bash "$TMP/paths.sh")
if [[ "$shown" != downloads/downloads/clip.mp4 ]]; then
  fail "a downloads directory inside DOWNLOADS was glued: $shown"
fi

echo "expand_user_path leaves a literal dollar and expands the next variable"
sed -n '/^# --- path settings (tested) ---$/,/^# --- end path settings ---$/p' "$REELBOX_SRC" > "$TMP/settings.sh"
shown=$(HOME=/Users/ada BOX=data bash -c 'source "$1"; expand_user_path "/tmp/\$1/\$BOX"' bash "$TMP/settings.sh")
if [[ "$shown" != '/tmp/$1/data' ]]; then
  fail "\$1 corrupted the rest of the path: $shown"
fi
shown=$(HOME=/Users/ada BOX=data bash -c 'source "$1"; expand_user_path "/tmp/\${BOX}/x"' bash "$TMP/settings.sh")
if [[ "$shown" != /tmp/data/x ]]; then
  fail "\${BOX} was not expanded: $shown"
fi

echo "dotenv accepts export, spaces, and a trailing comment"
mkdir -p "$TMP/dotenv-home"
printf '%s\n' 'export DOWNLOADS = $BOX/from-dotenv # comment' > "$TMP/checkout/.env"
BOX="$TMP/dotenv-home" HOME="$TMP/dotenv-home" env -u DOWNLOADS COOKIES="$file" \
  "$TMP/checkout/reelbox" download --dry-run 'https://www.instagram.com/reel/Cabc123/' >/tmp/reelbox-out
mount_line "src=$TMP/dotenv-home/from-dotenv,dst=/downloads"

echo "youtube image sidecars use the stem, and a video with that stem stays"
move_root="$TMP/stem-move"
mkdir -p "$move_root/youtube/nasa/videos"
printf 'video' > "$move_root/youtube/nasa/videos/clip.mp4"
printf 'clip-meta' > "$move_root/youtube/nasa/videos/clip.info.json"
printf 'photo' > "$move_root/youtube/nasa/videos/still.jpg"
printf 'still-meta' > "$move_root/youtube/nasa/videos/still.info.json"
printf 'words' > "$move_root/youtube/nasa/videos/still.txt"
printf 'timed' > "$move_root/youtube/nasa/videos/still.vtt"
printf 'legacy' > "$move_root/youtube/nasa/videos/still.jpg.info.json"
awk '/^youtube_move_images\(\)/,/^}$/' "$REELBOX_SRC" > "$TMP/move.sh"
DOWNLOADS="$move_root" bash -c 'source "$1"; youtube_move_images nasa' bash "$TMP/move.sh"
if [[ ! -f "$move_root/youtube/nasa/videos/clip.mp4" || ! -f "$move_root/youtube/nasa/videos/clip.info.json" ]]; then
  fail "a video and its info json should stay in videos"
fi
if [[ ! -f "$move_root/youtube/nasa/images/still.jpg" ]]; then
  fail "the image should move"
fi
if [[ ! -f "$move_root/youtube/nasa/images/still.info.json" ]]; then
  fail "still.info.json should move with the image"
fi
if [[ ! -f "$move_root/youtube/nasa/images/still.txt" || ! -f "$move_root/youtube/nasa/images/still.vtt" ]]; then
  fail "transcripts should move with the image"
fi
if [[ ! -f "$move_root/youtube/nasa/images/still.jpg.info.json" ]]; then
  fail "a legacy still.jpg.info.json should still move"
fi
if [[ -e "$move_root/youtube/nasa/videos/still.info.json" ]]; then
  fail "still.info.json should leave videos"
fi

echo "XDG directories are reelbox under each base"
sed -n '/^# --- path settings (tested) ---$/,/^# --- end path settings ---$/p' "$REELBOX_SRC" > "$TMP/settings.sh"
shown=$(HOME=/Users/ada bash -c 'source "$1"; reelbox_config_dir; reelbox_data_dir; reelbox_cache_dir; reelbox_bin_dir' bash "$TMP/settings.sh")
if [[ "$shown" != $'/Users/ada/.config/reelbox\n/Users/ada/.local/share/reelbox\n/Users/ada/.cache/reelbox\n/Users/ada/.local/bin' ]]; then
  fail "default XDG directories were wrong: $shown"
fi
shown=$(HOME=/Users/ada XDG_CONFIG_HOME=/cfg XDG_DATA_HOME=/data XDG_CACHE_HOME='~/xdg-cache' \
  bash -c 'source "$1"; reelbox_config_dir; reelbox_data_dir; reelbox_cache_dir' bash "$TMP/settings.sh")
if [[ "$shown" != $'/cfg/reelbox\n/data/reelbox\n/Users/ada/xdg-cache/reelbox' ]]; then
  fail "XDG variables were not honored: $shown"
fi

echo "help names the data directory as the default jar"
env -u COOKIES "$REELBOX" help >/tmp/reelbox-out
grep -q "Instagram commands read $HOME/.local/share/reelbox/instagram/cookies.txt" /tmp/reelbox-out
grep -q "YouTube commands read $HOME/.local/share/reelbox/youtube/cookies.txt" /tmp/reelbox-out
grep -q "Config: $HOME/.config/reelbox" /tmp/reelbox-out
grep -q "Cache: $HOME/.cache/reelbox" /tmp/reelbox-out
grep -q "Command: $HOME/.local/bin/reelbox" /tmp/reelbox-out

echo "doctor prints the XDG directories and does not require a secrets jar"
if env -u COOKIES "$REELBOX" doctor --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "doctor should fail when the jar is missing"
fi
grep -q "Config: $HOME/.config/reelbox" /tmp/reelbox-out
grep -q "Data: $HOME/.local/share/reelbox" /tmp/reelbox-out
grep -q "Cache: $HOME/.cache/reelbox" /tmp/reelbox-out
grep -q "Instagram cookies: $HOME/.local/share/reelbox/instagram/cookies.txt" /tmp/reelbox-out
grep -q "YouTube cookies: $HOME/.local/share/reelbox/youtube/cookies.txt" /tmp/reelbox-out
grep -q 'secrets/cookies.txt.example' /tmp/reelbox-err
if grep -q 'sessionid' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "a missing jar should not look like a session"
fi

echo "XDG variables select the mounted config and cache"
file=$(write_cookies 600)
HOME="$TMP/xdg-home" \
  XDG_CONFIG_HOME="$TMP/xdg-config" \
  XDG_DATA_HOME="$TMP/xdg-data" \
  XDG_CACHE_HOME="$TMP/xdg-cache" \
  DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out
mount_line "src=$TMP/xdg-config/reelbox/yt-dlp.conf,dst=/etc/yt-dlp/config,ro"
mount_line "src=$TMP/xdg-cache/reelbox,dst=/tmp/cache"
test -f "$TMP/xdg-config/reelbox/yt-dlp.conf"

echo "the config env file wins over a checkout .env"
mkdir -p "$TMP/cfg-home/.config/reelbox" "$TMP/from-config"
printf 'DOWNLOADS=%s\n' "$TMP/from-config" > "$TMP/cfg-home/.config/reelbox/env"
printf 'DOWNLOADS=%s\n' "$TMP/from-dot" > "$TMP/checkout/.env"
HOME="$TMP/cfg-home" env -u DOWNLOADS -u XDG_CONFIG_HOME COOKIES="$file" \
  "$TMP/checkout/reelbox" download --dry-run 'https://www.instagram.com/reel/Cabc123/' >/tmp/reelbox-out 2>/tmp/reelbox-err
mount_line "src=$TMP/from-config,dst=/downloads"
if mount_line "src=$TMP/from-dot,dst=/downloads"; then
  fail "a checkout .env should not beat the config env file"
fi
if grep -q 'Move it to' /tmp/reelbox-err; then
  fail "the config env file should not ask to be moved"
fi

echo "an existing secrets jar is used until it is moved"
legacy="$TMP/legacy-checkout"
legacy_home="$TMP/legacy-home"
mkdir -p "$legacy/server/config" "$legacy/secrets" "$legacy_home"
cp "$REELBOX" "$legacy/reelbox"
cp "$REELBOX_SRC" "$legacy/server/reelbox"
cp "$ROOT/server/config/yt-dlp.conf" "$legacy/server/config/yt-dlp.conf"
chmod +x "$legacy/reelbox" "$legacy/server/reelbox"
{
  printf '%s\n' '# Netscape HTTP Cookie File'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tlegacy-session-value'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tcsrftoken\tlegacy-csrf-value'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tds_user_id\tlegacy-user'
} > "$legacy/secrets/instagram.txt"
chmod 600 "$legacy/secrets/instagram.txt"
HOME="$legacy_home" env -u COOKIES -u XDG_DATA_HOME \
  "$legacy/reelbox" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'sessionid, csrftoken, ds_user_id present' /tmp/reelbox-out
grep -q "Move it to $legacy_home/.local/share/reelbox/instagram/cookies.txt" /tmp/reelbox-err
grep -q "$legacy_home/.local/share/reelbox/youtube/cookies.txt" /tmp/reelbox-err
grep -q "$legacy/secrets/instagram.txt" /tmp/reelbox-err
if grep -q 'legacy-session-value' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "the fallback printed a cookie value"
fi

echo "a checkout cookies.txt is the jar when several are present"
{
  printf '%s\n' '# Netscape HTTP Cookie File'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tcookies-file-session'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tcsrftoken\tcookies-file-csrf'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tds_user_id\tcookies-file-user'
} > "$legacy/secrets/cookies.txt"
chmod 600 "$legacy/secrets/cookies.txt"
{
  printf '%s\n' '# Netscape HTTP Cookie File'
  printf '%s\n' $'.youtube.com\tTRUE\t/\tTRUE\t0\tLOGIN_INFO\tyoutube-login-value'
  printf '%s\n' $'.youtube.com\tTRUE\t/\tTRUE\t0\tSAPISID\tyoutube-sapisid-value'
} > "$legacy/secrets/youtube-cookies.txt"
chmod 600 "$legacy/secrets/youtube-cookies.txt"
HOME="$legacy_home" env -u COOKIES -u XDG_DATA_HOME \
  "$legacy/reelbox" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'sessionid, csrftoken, ds_user_id present' /tmp/reelbox-out
grep -q "$legacy/secrets/cookies.txt" /tmp/reelbox-err
if grep -q 'youtube-login-value' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "the fallback printed a youtube cookie value"
fi
if grep -q 'cookies-file-session' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "the fallback printed the instagram cookie value"
fi

echo "the data directory jar wins over a checkout jar"
mkdir -p "$legacy_home/.local/share/reelbox"
{
  printf '%s\n' '# Netscape HTTP Cookie File'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tdata-dir-session'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tcsrftoken\tdata-dir-csrf'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tds_user_id\tdata-dir-user'
} > "$legacy_home/.local/share/reelbox/cookies.txt"
chmod 600 "$legacy_home/.local/share/reelbox/cookies.txt"
HOME="$legacy_home" env -u COOKIES -u XDG_DATA_HOME \
  "$legacy/reelbox" doctor --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q "Instagram cookies: $legacy_home/.local/share/reelbox/cookies.txt" /tmp/reelbox-out
grep -q "YouTube cookies: $legacy_home/.local/share/reelbox/cookies.txt" /tmp/reelbox-out
if grep -q "$legacy/secrets/cookies.txt" /tmp/reelbox-out /tmp/reelbox-err; then
  fail "a data directory jar should replace the checkout jar"
fi
if grep -q 'data-dir-session' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "doctor printed a cookie value"
fi

echo "provider jars win over a single cookies.txt"
prov_home="$TMP/prov-home"
mkdir -p "$prov_home/.local/share/reelbox/instagram" "$prov_home/.local/share/reelbox/youtube"
{
  printf '%s\n' '# Netscape HTTP Cookie File'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tshared-session'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tcsrftoken\tshared-csrf'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tds_user_id\tshared-user'
} > "$prov_home/.local/share/reelbox/cookies.txt"
chmod 600 "$prov_home/.local/share/reelbox/cookies.txt"
{
  printf '%s\n' '# Netscape HTTP Cookie File'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tig-session'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tcsrftoken\tig-csrf'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tds_user_id\tig-user'
} > "$prov_home/.local/share/reelbox/instagram/cookies.txt"
chmod 600 "$prov_home/.local/share/reelbox/instagram/cookies.txt"
{
  printf '%s\n' '# Netscape HTTP Cookie File'
  printf '%s\n' $'.youtube.com\tTRUE\t/\tTRUE\t0\tLOGIN_INFO\tyt-login'
  printf '%s\n' $'.youtube.com\tTRUE\t/\tTRUE\t0\tSAPISID\tyt-sapisid'
} > "$prov_home/.local/share/reelbox/youtube/cookies.txt"
chmod 600 "$prov_home/.local/share/reelbox/youtube/cookies.txt"
HOME="$prov_home" env -u COOKIES -u XDG_DATA_HOME \
  "$REELBOX" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'sessionid, csrftoken, ds_user_id present' /tmp/reelbox-out
if grep -q 'Split it once' /tmp/reelbox-err; then
  fail "an instagram jar should replace the single cookies.txt"
fi
if grep -q 'ig-session' /tmp/reelbox-out /tmp/reelbox-err || grep -q 'shared-session' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "provider jar check printed a cookie value"
fi
DOWNLOADS="$TMP/downloads" HOME="$prov_home" env -u COOKIES -u XDG_DATA_HOME \
  "$REELBOX" --dry-run youtube-saved >/tmp/reelbox-out 2>/tmp/reelbox-err
mount_line "src=$prov_home/.local/share/reelbox/youtube/cookies.txt,dst=/cookies/cookies.txt"
if mount_line "src=$prov_home/.local/share/reelbox/cookies.txt,dst=/cookies/cookies.txt"; then
  fail "youtube-saved should not mount the single cookies.txt"
fi
if grep -q 'yt-login' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "youtube jar check printed a cookie value"
fi

echo "a single cookies.txt is the fallback for both providers"
single_home="$TMP/single-home"
mkdir -p "$single_home/.local/share/reelbox"
cp "$prov_home/.local/share/reelbox/cookies.txt" "$single_home/.local/share/reelbox/cookies.txt"
chmod 600 "$single_home/.local/share/reelbox/cookies.txt"
HOME="$single_home" env -u COOKIES -u XDG_DATA_HOME \
  "$REELBOX" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'sessionid, csrftoken, ds_user_id present' /tmp/reelbox-out
grep -q "Split it once: Instagram to $single_home/.local/share/reelbox/instagram/cookies.txt and YouTube to $single_home/.local/share/reelbox/youtube/cookies.txt." /tmp/reelbox-err
if HOME="$single_home" env -u COOKIES -u XDG_DATA_HOME \
  "$REELBOX" youtube-saved --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "an instagram cookies.txt should not pass the youtube check"
fi
grep -q 'LOGIN_INFO:MISSING' /tmp/reelbox-err
grep -q "$single_home/.local/share/reelbox/cookies.txt" /tmp/reelbox-err
grep -q "$single_home/.local/share/reelbox/youtube/cookies.txt" /tmp/reelbox-err
if grep -q 'shared-session' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "the shared jar printed a cookie value"
fi

echo "XDG_DATA_HOME selects the provider jars"
xdg_root="$TMP/xdg-jars"
mkdir -p "$xdg_root/reelbox/instagram" "$xdg_root/reelbox/youtube" "$TMP/xdg-jar-home"
cp "$prov_home/.local/share/reelbox/instagram/cookies.txt" "$xdg_root/reelbox/instagram/cookies.txt"
cp "$prov_home/.local/share/reelbox/youtube/cookies.txt" "$xdg_root/reelbox/youtube/cookies.txt"
chmod 600 "$xdg_root/reelbox/instagram/cookies.txt" "$xdg_root/reelbox/youtube/cookies.txt"
HOME="$TMP/xdg-jar-home" XDG_DATA_HOME="$xdg_root" env -u COOKIES \
  "$REELBOX" instagram-check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'sessionid, csrftoken, ds_user_id present' /tmp/reelbox-out
if grep -q "$TMP/xdg-jar-home/.local/share/reelbox" /tmp/reelbox-out /tmp/reelbox-err; then
  fail "XDG_DATA_HOME should replace the default data directory"
fi
DOWNLOADS="$TMP/downloads" HOME="$TMP/xdg-jar-home" XDG_DATA_HOME="$xdg_root" env -u COOKIES \
  "$REELBOX" download --dry-run 'https://youtu.be/abcdefghijk' >/tmp/reelbox-out 2>/tmp/reelbox-err
mount_line "src=$xdg_root/reelbox/youtube/cookies.txt,dst=/cookies/cookies.txt"
grep -q 'youtu.be/abcdefghijk' /tmp/reelbox-out

echo "a named provider selects the jar and a conflict fails"
DOWNLOADS="$TMP/downloads" HOME="$prov_home" env -u COOKIES -u XDG_DATA_HOME \
  "$REELBOX" download --dry-run youtube 'https://example.com/video.mp4' >/tmp/reelbox-out 2>/tmp/reelbox-err
mount_line "src=$prov_home/.local/share/reelbox/youtube/cookies.txt,dst=/cookies/cookies.txt"
grep -q 'https://example.com/video.mp4' /tmp/reelbox-out
if grep -q 'yt-login' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "named provider printed a cookie value"
fi
if HOME="$prov_home" env -u COOKIES -u XDG_DATA_HOME \
  "$REELBOX" download --dry-run instagram 'https://www.youtube.com/watch?v=abcdefghijk' >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "a named provider that disagrees with the URL should fail"
fi
grep -q 'Unknown provider' /tmp/reelbox-err
if HOME="$prov_home" env -u COOKIES -u XDG_DATA_HOME \
  "$REELBOX" run --dry-run 'https://www.instagram.com/reel/Cabc123/' 'https://youtu.be/abcdefghijk' >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "two providers in one run should fail"
fi
grep -q 'Unknown provider' /tmp/reelbox-err

echo "make install copies a command that does not need the checkout"
prefix="$TMP/prefix"
( cd "$ROOT" && make install PREFIX="$prefix" )
dest="$prefix/bin/reelbox"
test -f "$dest"
test -x "$dest"
if [[ -L "$dest" ]]; then
  fail "install must copy reelbox, not symlink it"
fi
cmp -s "$REELBOX_SRC" "$dest" || fail "install must copy server/reelbox"
if grep -q "$ROOT" "$dest"; then
  fail "the installed command embeds the checkout path"
fi
dry_install=$(cd "$ROOT" && make -n install PREFIX="$prefix")
grep -q 'cp server/reelbox' <<<"$dry_install" || fail "install does not copy server/reelbox"
if grep -q 'ln -s' <<<"$dry_install"; then
  fail "install recipe symlinks reelbox"
fi

echo "install replaces a symlink and honors PREFIX"
link_prefix="$TMP/link-prefix"
mkdir -p "$link_prefix/bin"
ln -s "$REELBOX_SRC" "$link_prefix/bin/reelbox"
( cd "$ROOT" && make install PREFIX="$link_prefix" )
if [[ -L "$link_prefix/bin/reelbox" ]]; then
  fail "install must replace a symlink with a copy"
fi
cmp -s "$REELBOX_SRC" "$link_prefix/bin/reelbox" || fail "replaced symlink is not the program"
( cd "$ROOT" && make install HOME="$TMP/default-home" )
test -x "$TMP/default-home/.local/bin/reelbox"
test ! -L "$TMP/default-home/.local/bin/reelbox"
( cd "$ROOT" && make install HOME="$TMP/unused-home" PREFIX="$TMP/custom-prefix" )
test -x "$TMP/custom-prefix/bin/reelbox"
if [[ -e "$TMP/unused-home/.local/bin/reelbox" ]]; then
  fail "PREFIX should replace the default ~/.local prefix"
fi
( cd "$ROOT" && make install HOME="$TMP/tilde-home" PREFIX='~/from-tilde' )
test -x "$TMP/tilde-home/from-tilde/bin/reelbox"
test ! -L "$TMP/tilde-home/from-tilde/bin/reelbox"

echo "the installed command runs after the checkout is gone"
tree="$TMP/install-tree"
mkdir -p "$tree/server/image" "$tree/.claude"
cp "$ROOT/Makefile" "$ROOT/Containerfile" "$tree/"
cp -R "$ROOT/.claude/skills" "$tree/.claude/skills"
cp "$REELBOX_SRC" "$tree/server/reelbox"
cp "$ROOT/server/image/requirements.txt" "$tree/server/image/"
( cd "$tree" && make install PREFIX="$TMP/from-tree" HOME="$TMP/tree-home" )
rm -rf "$tree"
inst_home="$TMP/inst-home"
mkdir -p "$inst_home"
installed="$TMP/from-tree/bin/reelbox"
( cd "$TMP" && HOME="$inst_home" env -u DOWNLOADS -u COOKIES -u IMAGE -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME \
  "$installed" help ) >/tmp/reelbox-out
grep -q 'ghcr.io/rbe/reelbox' /tmp/reelbox-out
grep -q 'podman pull ghcr.io/rbe/reelbox' /tmp/reelbox-out
grep -q "Downloads go to $inst_home/downloads" /tmp/reelbox-out
grep -q "Instagram commands read $inst_home/.local/share/reelbox/instagram/cookies.txt" /tmp/reelbox-out
grep -q "YouTube commands read $inst_home/.local/share/reelbox/youtube/cookies.txt" /tmp/reelbox-out
grep -q "Command: $installed" /tmp/reelbox-out
grep -q 'does not need a git checkout' /tmp/reelbox-out
if grep -q "$ROOT" /tmp/reelbox-out; then
  fail "installed help mentions the checkout"
fi
if grep -q 'reelbox:local' /tmp/reelbox-out; then
  fail "the installed command should run the published image"
fi
if grep -q 'secrets/' /tmp/reelbox-out; then
  fail "the installed command should not mention a checkout secrets directory"
fi
( cd "$TMP" && PATH="$TMP/from-tree/bin:${PATH:-}" HOME="$inst_home" env -u DOWNLOADS -u COOKIES -u IMAGE \
  reelbox help ) >/tmp/reelbox-out
grep -q "Command: $installed" /tmp/reelbox-out

echo "the installed command runs the local image when Podman has it"
fake_podman="$TMP/fake-podman"
mkdir -p "$fake_podman"
printf '%s\n' '#!/bin/sh' 'case "$1 $2 $3" in "image exists localhost/reelbox:local") exit 0 ;; esac' 'exit 1' >"$fake_podman/podman"
chmod 755 "$fake_podman/podman"
( cd "$TMP" && PATH="$fake_podman:${PATH:-}" HOME="$inst_home" env -u DOWNLOADS -u COOKIES -u IMAGE -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME \
  "$installed" help ) >/tmp/reelbox-out
grep -q 'localhost/reelbox:local' /tmp/reelbox-out

echo "the installed command uses XDG paths and ignores a checkout"
poison="$TMP/poison"
mkdir -p "$poison/server/config" "$poison/secrets" "$poison/downloads"
printf 'DOWNLOADS=%s\n' "$poison/from-dot" > "$poison/.env"
printf 'poison-template\n' > "$poison/server/config/yt-dlp.conf"
{
  printf '%s\n' '# Netscape HTTP Cookie File'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tpoison-session'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tcsrftoken\tpoison-csrf'
  printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tds_user_id\tpoison-user'
} > "$poison/secrets/cookies.txt"
chmod 600 "$poison/secrets/cookies.txt"
jar="$inst_home/.local/share/reelbox/instagram/cookies.txt"
mkdir -p "$(dirname -- "$jar")"
file=$(write_cookies 600)
cp "$file" "$jar"
chmod 600 "$jar"
( cd /tmp && HOME="$inst_home" env -u DOWNLOADS -u COOKIES -u IMAGE -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME \
  "$installed" --dry-run instagram-saved ada ) >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'ghcr.io/rbe/reelbox' /tmp/reelbox-out
mount_line "src=$inst_home/downloads,dst=/downloads"
mount_line "src=$jar,dst=/cookies/cookies.txt"
mount_line "src=$inst_home/.cache/reelbox,dst=/tmp/cache"
if grep -q 'yt-dlp.conf' /tmp/reelbox-out; then
  fail "the installed command mounted a config it did not already have"
fi
if [[ -e "$inst_home/.config/reelbox/yt-dlp.conf" ]]; then
  fail "the installed command copied a checkout config"
fi
if grep -q "$ROOT" /tmp/reelbox-out /tmp/reelbox-err; then
  fail "the installed dry-run mentioned the checkout"
fi
if grep -q "$poison" /tmp/reelbox-out /tmp/reelbox-err; then
  fail "the installed command read a checkout path"
fi
if grep -q 'server/plugins' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "the installed command read checkout plugins"
fi
if grep -q 'poison-session' /tmp/reelbox-out /tmp/reelbox-err || grep -q 'super-secret-session' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "the installed dry-run printed a cookie value"
fi
mkdir -p "$inst_home/.config/reelbox"
printf '%s\n' '# installed-config' > "$inst_home/.config/reelbox/yt-dlp.conf"
( cd /tmp && HOME="$inst_home" env -u DOWNLOADS -u COOKIES -u IMAGE -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME \
  "$installed" --dry-run instagram-saved ada ) >/tmp/reelbox-out 2>/tmp/reelbox-err
mount_line "src=$inst_home/.config/reelbox/yt-dlp.conf,dst=/etc/yt-dlp/config,ro"
if grep -q "$ROOT/server/config" /tmp/reelbox-out /tmp/reelbox-err; then
  fail "an existing config should not come from the checkout"
fi

echo "a checkout command stays local and does not replace the installed copy"
before=$(cksum "$installed")
HOME="$inst_home" env -u COOKIES "$REELBOX" help >/tmp/reelbox-out
after=$(cksum "$installed")
if [[ "$before" != "$after" ]]; then
  fail "./reelbox rewrote the installed command"
fi
if [[ -e "$inst_home/.local/bin/reelbox" ]]; then
  fail "./reelbox should not install a launcher"
fi
grep -q "Command: $inst_home/.local/bin/reelbox" /tmp/reelbox-out
grep -q 'localhost/reelbox:local' /tmp/reelbox-out
grep -q 'make install' /tmp/reelbox-out
file=$(write_cookies 600)
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out
grep -q 'localhost/reelbox:local' /tmp/reelbox-out
if grep -q 'ghcr.io/rbe/reelbox' /tmp/reelbox-out; then
  fail "a checkout dry-run should keep the local image"
fi

# id: ADR-0001
# The expiry column (5th field, epoch seconds) of sessionid. 0 is a session cookie.
write_cookies_expiring() {
  local expiry="$1" file="$TMP/expiring-cookies.txt"
  {
    printf '%s\n' '# Netscape HTTP Cookie File'
    printf '.instagram.com\tTRUE\t/\tTRUE\t%s\tsessionid\tfake-session-value\n' "$expiry"
    printf '%s\n' $'#HttpOnly_.instagram.com\tTRUE\t/\tTRUE\t0\tcsrftoken\tfake-csrf-value'
    printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tds_user_id\t424242'
  } > "$file"
  chmod 600 "$file"
  printf '%s\n' "$file"
}

now=$(date +%s)
expired_at=$((now - 3 * 86400))
soon_at=$((now + 3 * 86400))
later_at=$((now + 400 * 86400))
check_leak() {
  if grep -q 'fake-session-value\|fake-csrf-value\|424242' /tmp/reelbox-out /tmp/reelbox-err; then
    fail "a cookie value leaked"
  fi
}

echo "doctor fails with an expired sessionid and asks for new cookies"
file=$(write_cookies_expiring "$expired_at")
if COOKIES="$file" "$REELBOX" --dry-run doctor >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "an expired sessionid should fail doctor"
fi
grep -q 'sessionid expired on' /tmp/reelbox-err
grep -q 'Export new cookies' /tmp/reelbox-err
grep -q "$(date -u -d "@$expired_at" +%Y-%m-%d 2>/dev/null || date -u -r "$expired_at" +%Y-%m-%d)" /tmp/reelbox-err
check_leak

echo "doctor warns with the date when sessionid expires within COOKIE_WARN_DAYS"
file=$(write_cookies_expiring "$soon_at")
COOKIES="$file" "$REELBOX" --dry-run doctor >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'sessionid in cookies.txt expires on' /tmp/reelbox-err
grep -q "$(date -u -d "@$soon_at" +%Y-%m-%d 2>/dev/null || date -u -r "$soon_at" +%Y-%m-%d)" /tmp/reelbox-err
check_leak

echo "doctor stays quiet when sessionid expires after COOKIE_WARN_DAYS"
file=$(write_cookies_expiring "$later_at")
COOKIES="$file" "$REELBOX" --dry-run doctor >/tmp/reelbox-out 2>/tmp/reelbox-err
if grep -q 'expires on\|expired' /tmp/reelbox-err; then
  fail "a distant expiry should not warn"
fi

echo "a session cookie with expiry 0 never warns and never expires"
file=$(write_cookies 600)
COOKIES="$file" "$REELBOX" --dry-run doctor >/tmp/reelbox-out 2>/tmp/reelbox-err
if grep -q 'expires on\|expired' /tmp/reelbox-err; then
  fail "a session cookie should not warn"
fi

echo "COOKIE_WARN_DAYS=0 turns the warning off but an expired cookie still fails"
file=$(write_cookies_expiring "$soon_at")
COOKIE_WARN_DAYS=0 COOKIES="$file" "$REELBOX" --dry-run doctor >/tmp/reelbox-out 2>/tmp/reelbox-err
if grep -q 'expires on' /tmp/reelbox-err; then
  fail "COOKIE_WARN_DAYS=0 should turn the warning off"
fi
file=$(write_cookies_expiring "$expired_at")
if COOKIE_WARN_DAYS=0 COOKIES="$file" "$REELBOX" --dry-run doctor >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "an expired sessionid should fail even with COOKIE_WARN_DAYS=0"
fi

echo "COOKIE_WARN_DAYS from the config env file moves the warning window"
file=$(write_cookies_expiring "$later_at")
mkdir -p "$TMP/warn-home/.config/reelbox"
printf 'COOKIE_WARN_DAYS=500\n' > "$TMP/warn-home/.config/reelbox/env"
HOME="$TMP/warn-home" env -u XDG_CONFIG_HOME COOKIES="$file" "$REELBOX" --dry-run doctor >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'COOKIE_WARN_DAYS=500 sets this warning' /tmp/reelbox-err
COOKIE_WARN_DAYS=abc COOKIES="$file" "$REELBOX" --dry-run doctor >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'COOKIE_WARN_DAYS is .abc.' /tmp/reelbox-err

echo "a download command stops with the expired message and does not start the container"
file=$(write_cookies_expiring "$expired_at")
if DOWNLOADS="$TMP/downloads" COOKIES="$file" "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "an expired sessionid should stop instagram-saved"
fi
grep -q 'sessionid expired on' /tmp/reelbox-err
if grep -q 'dry-run: not executing' /tmp/reelbox-out; then
  fail "an expired sessionid should stop before the container command"
fi
check_leak
if DOWNLOADS="$TMP/downloads" COOKIES="$file" "$REELBOX" --dry-run download https://www.instagram.com/reel/abc/ >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "an expired sessionid should stop download"
fi

echo "a download command warns once and goes on when sessionid expires soon"
file=$(write_cookies_expiring "$soon_at")
DOWNLOADS="$TMP/downloads" COOKIES="$file" "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'dry-run: not executing' /tmp/reelbox-out
test "$(grep -c 'sessionid in cookies.txt expires on' /tmp/reelbox-err)" -eq 1
check_leak

# id: ADR-0002
# A stub uname answers Darwin. The stub stat maps the macOS format flag to GNU stat.
mkdir -p "$TMP/darwin-bin"
printf '%s\n' '#!/bin/sh' 'if [ "${1:-}" = -s ]; then echo Darwin; else exec /usr/bin/uname "$@"; fi' > "$TMP/darwin-bin/uname"
printf '%s\n' '#!/bin/sh' 'if [ "${1:-}" = -f ]; then shift 2; exec /usr/bin/stat -c %a "$@"; fi' 'exec /usr/bin/stat "$@"' > "$TMP/darwin-bin/stat"
chmod 755 "$TMP/darwin-bin/uname" "$TMP/darwin-bin/stat"
file=$(write_cookies 600)

echo "macOS: a DOWNLOADS folder outside the shared folders stops the command"
if PATH="$TMP/darwin-bin:$PATH" DOWNLOADS="$OUTSIDE/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "an unshared DOWNLOADS should stop on macOS"
fi
grep -q 'outside the folders a Podman machine shares by default' /tmp/reelbox-err
grep -q 'never appear on the Mac' /tmp/reelbox-err
grep -q 'REELBOX_ALLOW_UNSHARED=1' /tmp/reelbox-err
if grep -q 'dry-run: not executing' /tmp/reelbox-out; then
  fail "the container command should not be built for an unshared DOWNLOADS"
fi

echo "macOS: REELBOX_ALLOW_UNSHARED=1 lets an unshared DOWNLOADS run"
PATH="$TMP/darwin-bin:$PATH" REELBOX_ALLOW_UNSHARED=1 DOWNLOADS="$OUTSIDE/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'dry-run: not executing' /tmp/reelbox-out
if grep -q 'outside the folders' /tmp/reelbox-err; then
  fail "REELBOX_ALLOW_UNSHARED=1 should end the message"
fi

echo "macOS: REELBOX_ALLOW_UNSHARED=1 in the config env file lets an unshared DOWNLOADS run"
mkdir -p "$TMP/allow-home/.config/reelbox"
printf 'REELBOX_ALLOW_UNSHARED=1\n' > "$TMP/allow-home/.config/reelbox/env"
PATH="$TMP/darwin-bin:$PATH" HOME="$TMP/allow-home" env -u XDG_CONFIG_HOME -u REELBOX_ALLOW_UNSHARED \
  DOWNLOADS="$OUTSIDE/downloads" COOKIES="$file" "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'dry-run: not executing' /tmp/reelbox-out

echo "macOS: REELBOX_ALLOW_UNSHARED other than 1 does not lift the stop"
if PATH="$TMP/darwin-bin:$PATH" REELBOX_ALLOW_UNSHARED=yes DOWNLOADS="$OUTSIDE/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "only REELBOX_ALLOW_UNSHARED=1 lifts the stop"
fi

echo "macOS: a DOWNLOADS folder in the shared folders runs without a message"
PATH="$TMP/darwin-bin:$PATH" DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'dry-run: not executing' /tmp/reelbox-out
if grep -q 'outside the folders' /tmp/reelbox-err; then
  fail "a shared DOWNLOADS should print no message"
fi

echo "Linux: a DOWNLOADS folder outside those folders still runs"
DOWNLOADS="$OUTSIDE/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'dry-run: not executing' /tmp/reelbox-out

echo "macOS: doctor fails once with the explanation for an unshared DOWNLOADS"
if PATH="$TMP/darwin-bin:$PATH" DOWNLOADS="$OUTSIDE/downloads" COOKIES="$file" \
  "$REELBOX" --dry-run doctor >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "doctor should fail for an unshared DOWNLOADS on macOS"
fi
test "$(grep -c 'outside the folders a Podman machine shares' /tmp/reelbox-err)" -eq 1

echo "macOS: a cookie jar outside the shared folders only warns"
cp "$file" "$OUTSIDE/cookies.txt"
chmod 600 "$OUTSIDE/cookies.txt"
PATH="$TMP/darwin-bin:$PATH" DOWNLOADS="$TMP/downloads" COOKIES="$OUTSIDE/cookies.txt" \
  "$REELBOX" --dry-run instagram-saved ada >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q 'dry-run: not executing' /tmp/reelbox-out
PATH="$TMP/darwin-bin:$PATH" DOWNLOADS="$TMP/downloads" COOKIES="$OUTSIDE/cookies.txt" \
  "$REELBOX" --dry-run doctor >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q "warning: cookies ($OUTSIDE/cookies.txt) is outside the folders" /tmp/reelbox-err

echo "in the image a command runs yt-dlp itself and names the folders of the host"
image_run() {
  env REELBOX_IN_IMAGE=1 REELBOX_CHECKOUT="$TMP/host-checkout" DOWNLOADS="$TMP/downloads" COOKIES="$file" \
    "$REELBOX" "$@" >/tmp/reelbox-out 2>/tmp/reelbox-err
}
image_run --dry-run instagram-saved ada
grep -q 'dry-run: not executing' /tmp/reelbox-out
grep -q -- "yt-dlp --cookies $file --extractor-args instagramsaved:include=reels" /tmp/reelbox-out
if grep -q 'podman\|super-secret-session' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "a command in the image should name no Podman and print no cookie value"
fi

echo "in the image a --cookies argument of the caller that names the mount gets the jar"
image_run --dry-run run instagram --cookies=/cookies/cookies.txt
grep -q -- "yt-dlp --cookies=$file" /tmp/reelbox-out

echo "in the image a transcript takes a host path and a path relative to the checkout"
image_run --dry-run transcribe "$TMP/downloads/clip.mp4"
grep -q -- '/usr/local/bin/reelbox-transcribe /downloads/clip.mp4' /tmp/reelbox-out
env REELBOX_IN_IMAGE=1 REELBOX_CHECKOUT="$TMP/host-checkout" DOWNLOADS="$TMP/host-checkout/downloads" \
  "$REELBOX" --dry-run transcribe downloads/clip.mp4 >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -q -- '/usr/local/bin/reelbox-transcribe /downloads/clip.mp4' /tmp/reelbox-out

# Prints the arguments of the API container, one on each line.
api_arguments() {
  local line
  line=$(env "$@" "$REELBOX" api-run-args) || return $?
  eval "set -- $line"
  printf '%s\n' "$@"
}

echo "the API container gets the folders of the host at their host paths"
api_arguments DOWNLOADS="$TMP/my videos" INCLUDE=all REELBOX_HTTP_TIMEOUT=60 >/tmp/reelbox-out
data="$HOME/.local/share/reelbox"
for want in \
  "type=bind,src=$TMP/my videos,dst=$TMP/my videos" \
  "type=bind,src=$TMP/my videos,dst=/downloads" \
  "type=bind,src=$HOME/.config/reelbox,dst=$HOME/.config/reelbox,ro" \
  "type=bind,src=$HOME/.config/reelbox/allowed-hosts.json,dst=$HOME/.config/reelbox/allowed-hosts.json" \
  "type=bind,src=$data,dst=$data,ro" \
  "type=bind,src=$data/tls,dst=$data/tls" \
  "type=bind,src=$HOME/.cache/reelbox,dst=/tmp/cache" \
  "HOME=$HOME" "DOWNLOADS=$TMP/my videos" "INCLUDE=all" "REELBOX_HTTP_TIMEOUT=60"; do
  grep -qxF -- "$want" /tmp/reelbox-out || fail "the API container lacks $want"
done
test -d "$TMP/my videos"
if grep -q 'podman.sock\|INSTAGRAM_USERNAME=\|COOKIES=' /tmp/reelbox-out; then
  fail "the API container should get no Podman socket and no setting that is not set"
fi

echo "COOKIES and the token file reach the API container read-only, by path"
printf 'made-up-token\n' > "$TMP/token"
api_arguments DOWNLOADS="$TMP/downloads" COOKIES="$file" ORGME_TOKEN_FILE="$TMP/token" >/tmp/reelbox-out
grep -qxF -- "type=bind,src=$file,dst=$file,ro" /tmp/reelbox-out
grep -qxF -- "COOKIES=$file" /tmp/reelbox-out
grep -qxF -- "type=bind,src=$TMP/token,dst=$TMP/token,ro" /tmp/reelbox-out
if grep -q 'made-up-token\|super-secret-session' /tmp/reelbox-out; then
  fail "the arguments of the API container should hold no secret"
fi

echo "the arguments of the API container survive a quote, a space, and an umlaut in any sh"
odd="$TMP/it's für mich"
line=$(env LC_ALL=C DOWNLOADS="$odd" "$REELBOX" api-run-args)
sh -c 'eval "set -- $1"; printf "%s\n" "$@"' sh "$line" >/tmp/reelbox-out
grep -qxF -- "DOWNLOADS=$odd" /tmp/reelbox-out

echo "a jar that is a link brings its target into the API container"
mkdir -p "$TMP/linked/reelbox/instagram"
ln -s "$file" "$TMP/linked/reelbox/instagram/cookies.txt"
api_arguments DOWNLOADS="$TMP/downloads" XDG_DATA_HOME="$TMP/linked" >/tmp/reelbox-out
grep -qxF -- "type=bind,src=$file,dst=$file,ro" /tmp/reelbox-out

echo "the container test gets no .env and no secrets folder of the checkout"
mkdir -p "$TMP/checkout/server/config" "$TMP/checkout/secrets"
cp "$REELBOX" "$TMP/checkout/reelbox"
cp "$REELBOX_SRC" "$TMP/checkout/server/reelbox"
cp "$ROOT/server/config/yt-dlp.conf" "$TMP/checkout/server/config/"
cp "$file" "$TMP/checkout/secrets/cookies.txt"
printf 'COOKIES=%s\n' "$file" > "$TMP/checkout/.env"
sh "$ROOT/tests/container/with_test_home.sh" "$TMP/test-home" "$TMP/checkout/reelbox" api-run-args >/tmp/reelbox-out
if grep -q "$TMP/checkout/.env\|$TMP/checkout/secrets\|$file" /tmp/reelbox-out; then
  fail "the container test should not mount a file of the owner"
fi
env HOME="$TMP/legacy-home" "$TMP/checkout/reelbox" api-run-args >/tmp/reelbox-out 2>/tmp/reelbox-err
grep -qF "src=$TMP/checkout/.env" /tmp/reelbox-out

echo "a token file that is missing stops the API container"
if api_arguments ORGME_TOKEN_FILE="$TMP/no-token" >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "a missing token file should stop the start"
fi
grep -q 'does not exist' /tmp/reelbox-err

echo "macOS: the API container does not start with an unshared DOWNLOADS"
if api_arguments PATH="$TMP/darwin-bin:$PATH" DOWNLOADS="$OUTSIDE/downloads" >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "an unshared DOWNLOADS should stop the start on macOS"
fi
grep -q 'outside the folders' /tmp/reelbox-err

echo "reelbox script tests passed"
