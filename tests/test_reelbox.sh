#!/usr/bin/env bash
# Host-side checks for the wrapper. No Podman and no network.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
REELBOX="$ROOT/reelbox"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

fail() {
  echo "FAIL: $*" >&2
  exit 1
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
if COOKIES="$TMP/nope.txt" "$REELBOX" check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "missing cookies should fail"
fi

echo "valid cookies"
file=$(write_cookies 600)
COOKIES="$file" "$REELBOX" check-cookies >/tmp/reelbox-out
grep -q 'sessionid, csrftoken, ds_user_id present' /tmp/reelbox-out
if grep -q 'super-secret-session' /tmp/reelbox-out /tmp/reelbox-err 2>/dev/null; then
  fail "cookie value leaked"
fi

echo "world-readable cookies"
file=$(write_cookies 644)
if COOKIES="$file" "$REELBOX" check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "mode 644 should fail"
fi
grep -q 'chmod 600' /tmp/reelbox-err

echo "missing sessionid"
printf '%s\n' '# Netscape HTTP Cookie File' > "$TMP/incomplete.txt"
printf '%s\n' $'.instagram.com\tTRUE\t/\tTRUE\t0\tcsrftoken\tcsrf-value' >> "$TMP/incomplete.txt"
chmod 600 "$TMP/incomplete.txt"
if COOKIES="$TMP/incomplete.txt" "$REELBOX" check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "incomplete cookies should fail"
fi
grep -q 'sessionid:MISSING' /tmp/reelbox-err
if grep -q 'csrf-value' /tmp/reelbox-out /tmp/reelbox-err; then
  fail "csrf value leaked"
fi

echo "too many domains"
file=$(write_cookies 600 extra)
if COOKIES="$file" "$REELBOX" check-cookies >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "multi-domain jar should fail"
fi
grep -q 'Export only instagram.com' /tmp/reelbox-err

echo "dry-run saved command"
file=$(write_cookies 600)
DOWNLOADS="$TMP/downloads" COOKIES="$file" INCLUDE=reels \
  "$REELBOX" --dry-run saved ada --playlist-end 2 >/tmp/reelbox-out
grep -q 'dry-run: not executing' /tmp/reelbox-out
grep -q 'instagramsaved:include=reels' /tmp/reelbox-out
grep -q 'https://www.instagram.com/ada/saved/' /tmp/reelbox-out
grep -q -- '--playlist-end' /tmp/reelbox-out
grep -q -- '--merge-output-format' /tmp/reelbox-out
grep -q -- '--download-archive' /tmp/reelbox-out
grep -q 'playlist_title' /tmp/reelbox-out
grep -q -- '--pull=never' /tmp/reelbox-out
grep -q -- '--userns=keep-id' /tmp/reelbox-out
if grep -q 'saved reels' /tmp/reelbox-out || grep -q 'saved posts' /tmp/reelbox-out; then
  fail "saved download should not use a reels or posts folder"
fi
if grep -q 'super-secret-session' /tmp/reelbox-out; then
  fail "dry-run printed the session cookie"
fi

echo "dry-run include=all skips mp4 remux"
DOWNLOADS="$TMP/downloads" COOKIES="$file" INCLUDE=all \
  "$REELBOX" saved ada --dry-run >/tmp/reelbox-out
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
  "$REELBOX" saved 'https://www.instagram.com/ada/saved/My-Reels/1819/' --dry-run >/tmp/reelbox-out
grep -q 'https://www.instagram.com/ada/saved/My-Reels/1819/' /tmp/reelbox-out

echo "dry-run collections"
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" collections ada --dry-run >/tmp/reelbox-out
grep -q '/ada/saved/collections/' /tmp/reelbox-out
grep -q -- '--flat-playlist' /tmp/reelbox-out

echo "dry-run download without cookies does not mount a jar"
DOWNLOADS="$TMP/downloads" COOKIES="$TMP/missing-cookies.txt" \
  "$REELBOX" download --dry-run 'https://example.com/video.mp4' >/tmp/reelbox-out
if grep -q -- '--cookies' /tmp/reelbox-out; then
  fail "download without a cookies file should not pass --cookies"
fi
grep -q 'https://example.com/video.mp4' /tmp/reelbox-out

echo "rejects a bad include value"
if INCLUDE=memes COOKIES="$file" "$REELBOX" saved ada --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "bad INCLUDE should fail"
fi

echo "rejects someone else's path-like username"
if COOKIES="$file" "$REELBOX" saved '../etc/passwd' --dry-run >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "path username should fail"
fi

echo "reelbox build points at make"
if "$REELBOX" build --nightly >/tmp/reelbox-out 2>/tmp/reelbox-err; then
  fail "build should be make build, not a reelbox command"
fi
grep -q 'make build' /tmp/reelbox-err
grep -q 'CHANNEL=nightly' /tmp/reelbox-err

echo "dry-run transcribe does not mount cookies or call instagram"
DOWNLOADS="$TMP/downloads" COOKIES="$file" \
  "$REELBOX" transcribe --dry-run "$TMP/downloads/instagram/ada/saved videos/clip.mp4" >/tmp/reelbox-out
grep -q 'dry-run: not executing' /tmp/reelbox-out
grep -q 'reelbox-transcribe' /tmp/reelbox-out
if grep -q 'saved\\ videos/clip.mp4' /tmp/reelbox-out || grep -q 'saved videos/clip.mp4' /tmp/reelbox-out; then
  :
else
  fail "transcribe did not map the file under downloads"
fi
grep -q '/var/cache/whisper' /tmp/reelbox-out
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

echo "make build runs podman build"
( cd "$ROOT" && make -n build && make -n build CHANNEL=nightly && make -n setup ) >/tmp/reelbox-out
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
"$REELBOX" transcribe --help >/tmp/reelbox-out
grep -q '\.txt' /tmp/reelbox-out
grep -q 'does not read cookies' /tmp/reelbox-out
grep -q 'medium' /tmp/reelbox-out
grep -q '.cache/whisper' /tmp/reelbox-out

echo "organize moves saved reels and splits saved posts"
ada="$TMP/downloads/instagram/ada"
mkdir -p "$ada/saved reels" "$ada/saved posts" "$ada/Trips"
printf 'video' > "$ada/saved reels/someone - abc.mp4"
printf 'words' > "$ada/saved reels/someone - abc.txt"
printf '{}\n' > "$ada/saved reels/someone - abc.info.json"
printf 'video' > "$ada/saved posts/someone - vid.mp4"
printf 'thumb' > "$ada/saved posts/someone - vid.jpg"
printf '{}\n' > "$ada/saved posts/someone - vid.info.json"
printf 'photo' > "$ada/saved posts/someone - pic.jpg"
printf '{}\n' > "$ada/saved posts/someone - pic.info.json"
printf 'keep' > "$ada/Trips/trip.mp4"
printf 'archive' > "$TMP/downloads/instagram/.archive.txt"
DOWNLOADS="$TMP/downloads" COOKIES="$TMP/no-cookies.txt" "$REELBOX" organize >/tmp/reelbox-out
test -f "$ada/saved videos/someone - abc.mp4"
test -f "$ada/saved videos/someone - abc.txt"
test -f "$ada/saved videos/someone - abc.info.json"
test -f "$ada/saved videos/someone - vid.mp4"
test -f "$ada/saved videos/someone - vid.jpg"
test -f "$ada/saved videos/someone - vid.info.json"
test -f "$ada/saved images/someone - pic.jpg"
test -f "$ada/saved images/someone - pic.info.json"
test -f "$ada/Trips/trip.mp4"
test ! -d "$ada/saved reels"
test ! -d "$ada/saved posts"
grep -q 'archive' "$TMP/downloads/instagram/.archive.txt"
if [[ -e "$ada/saved reels" || -e "$ada/saved posts" ]]; then
  fail "old saved folders should be removed after the move"
fi

echo "organize does not replace a file that is already in place"
mkdir -p "$ada/saved reels"
printf 'old' > "$ada/saved reels/someone - abc.mp4"
printf 'new' > "$ada/saved videos/someone - abc.mp4"
DOWNLOADS="$TMP/downloads" "$REELBOX" organize >/tmp/reelbox-out 2>/tmp/reelbox-err
test "$(cat "$ada/saved videos/someone - abc.mp4")" = new
test -f "$ada/saved reels/someone - abc.mp4"
grep -q 'keep' /tmp/reelbox-err

echo "reelbox script tests passed"
