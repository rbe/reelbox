#!/usr/bin/env bash
# Moves local Instagram collection files. No network and no cookies.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
SCRIPT="$ROOT/scripts/move-instagram-lists-once.sh"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

if grep -q 'organize' "$SCRIPT"; then
  fail "the one-shot script must not revive organize"
fi

root="$TMP/downloads"
mkdir -p "$root/instagram/ada/saved videos"
mkdir -p "$root/instagram/ada/saved images"
mkdir -p "$root/instagram/ada/saved reels"
mkdir -p "$root/instagram/ada/Trips"
mkdir -p "$root/instagram/ada/Already/videos"
mkdir -p "$root/instagram/nasa/videos"
mkdir -p "$root/instagram/nasa/images"
mkdir -p "$root/youtube/watch-later/videos"
printf 'video' > "$root/instagram/ada/Trips/someone - VID.mp4"
printf 'meta' > "$root/instagram/ada/Trips/someone - VID.mp4.info.json"
printf 'words' > "$root/instagram/ada/Trips/someone - VID.txt"
printf 'timed' > "$root/instagram/ada/Trips/someone - VID.vtt"
printf 'photo' > "$root/instagram/ada/Trips/someone - PIC.jpg"
printf 'pmeta' > "$root/instagram/ada/Trips/someone - PIC.jpg.info.json"
printf 'note' > "$root/instagram/ada/Trips/readme.txt"
printf 'saved' > "$root/instagram/ada/saved videos/keep.mp4"
printf 'simg' > "$root/instagram/ada/saved images/keep.jpg"
printf 'old' > "$root/instagram/ada/saved reels/old.mp4"
printf 'done' > "$root/instagram/ada/Already/videos/a.mp4"
printf 'acct' > "$root/instagram/nasa/videos/clip.mp4"
printf 'aimg' > "$root/instagram/nasa/images/still.jpg"
printf 'yt' > "$root/youtube/watch-later/videos/clip.mp4"
printf 'archive' > "$root/instagram/.archive.txt"
printf 'clash' > "$root/instagram/ada/Trips/videos-would-be"
mkdir -p "$root/instagram/ada/Trips/videos"
printf 'existing' > "$root/instagram/ada/Trips/videos/someone - VID.mp4"

"$SCRIPT" "$root" >/tmp/move-out
grep -q 'moved instagram/ada/Trips/someone - VID.mp4.info.json -> instagram/ada/Trips/videos/someone - VID.mp4.info.json' /tmp/move-out
grep -q 'instagram/ada/saved videos' /tmp/move-out
grep -q 'stay in place' /tmp/move-out
if grep -q 'No Instagram collection files to move' /tmp/move-out; then
  fail "do not claim there is nothing to move without saying saved videos stay"
fi
grep -q 'moved instagram/ada/Trips/someone - VID.txt -> instagram/ada/Trips/videos/someone - VID.txt' /tmp/move-out
grep -q 'moved instagram/ada/Trips/someone - VID.vtt -> instagram/ada/Trips/videos/someone - VID.vtt' /tmp/move-out
grep -q 'moved instagram/ada/Trips/someone - PIC.jpg -> instagram/ada/Trips/images/someone - PIC.jpg' /tmp/move-out
grep -q 'moved instagram/ada/Trips/someone - PIC.jpg.info.json -> instagram/ada/Trips/images/someone - PIC.jpg.info.json' /tmp/move-out
if grep -q 'someone - VID.mp4 ->' /tmp/move-out; then
  fail "an existing destination should be kept"
fi
if [[ ! -f "$root/instagram/ada/Trips/someone - VID.mp4" ]]; then
  fail "the source video stays when the destination already exists"
fi
if [[ "$(cat "$root/instagram/ada/Trips/videos/someone - VID.mp4")" != existing ]]; then
  fail "the existing video was overwritten"
fi
if [[ ! -f "$root/instagram/ada/Trips/readme.txt" ]]; then
  fail "a note that is not media should stay in the collection folder"
fi
if [[ ! -f "$root/instagram/ada/saved videos/keep.mp4" ]]; then
  fail "saved videos is the all-saved feed and must stay"
fi
if [[ ! -f "$root/instagram/ada/saved images/keep.jpg" ]]; then
  fail "saved images must stay"
fi
if [[ ! -f "$root/instagram/ada/saved reels/old.mp4" ]]; then
  fail "saved reels must not be moved; organize stays gone"
fi
if [[ ! -f "$root/instagram/ada/Already/videos/a.mp4" ]]; then
  fail "a collection already under videos/ must stay"
fi
if [[ ! -f "$root/instagram/nasa/videos/clip.mp4" || ! -f "$root/instagram/nasa/images/still.jpg" ]]; then
  fail "account videos and images must stay"
fi
if [[ ! -f "$root/youtube/watch-later/videos/clip.mp4" ]]; then
  fail "YouTube has no list migration"
fi
if [[ "$(cat "$root/instagram/.archive.txt")" != archive ]]; then
  fail "the download archive must not change"
fi
if [[ -e "$root/instagram/ada/Trips/someone - PIC.jpg" ]]; then
  fail "the photo should leave the collection root"
fi

"$SCRIPT" "$root" >/tmp/move-out2
if grep -q '^moved ' /tmp/move-out2; then
  fail "a second run should not move files again"
fi
grep -q 'Left 1 file' /tmp/move-out2

empty="$TMP/empty-downloads"
"$SCRIPT" "$empty" >/tmp/move-out3
grep -q 'No Instagram downloads' /tmp/move-out3

echo "saved videos and saved images are already the all-saved feed"
saved_only="$TMP/saved-only"
mkdir -p "$saved_only/instagram/ada/saved videos" "$saved_only/instagram/ada/saved images"
printf 'video' > "$saved_only/instagram/ada/saved videos/clip.mp4"
printf 'words' > "$saved_only/instagram/ada/saved videos/clip.txt"
printf 'photo' > "$saved_only/instagram/ada/saved images/pic.jpg"
"$SCRIPT" "$saved_only" >/tmp/saved-only-out
if grep -q '^moved ' /tmp/saved-only-out; then
  fail "saved videos and saved images must not be moved"
fi
if grep -q 'No Instagram collection files to move' /tmp/saved-only-out; then
  fail "say that saved videos stay, instead of only that nothing moved"
fi
grep -q 'No named collection files to move.' /tmp/saved-only-out
grep -q 'already where a download goes when you do not name a collection' /tmp/saved-only-out
grep -q 'instagram/ada/saved videos (2 files)' /tmp/saved-only-out
grep -q 'instagram/ada/saved images (1 file)' /tmp/saved-only-out
grep -q 'named collection whose files sit directly' /tmp/saved-only-out
if [[ ! -f "$saved_only/instagram/ada/saved videos/clip.mp4" || ! -f "$saved_only/instagram/ada/saved videos/clip.txt" ]]; then
  fail "saved videos files must stay in saved videos"
fi
if [[ ! -f "$saved_only/instagram/ada/saved images/pic.jpg" ]]; then
  fail "saved images files must stay in saved images"
fi

"$SCRIPT" --help >/tmp/move-out4
grep -q 'One-time' /tmp/move-out4
grep -q 'not a reelbox command' /tmp/move-out4
if "$SCRIPT" "$root" extra >/tmp/move-out5 2>/tmp/move-err5; then
  fail "extra arguments should fail"
fi

echo "instagram list move tests passed"
