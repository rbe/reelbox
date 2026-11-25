#!/usr/bin/env bash
# id: ADR-0003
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

"$SCRIPT" "$root" >/tmp/move-out 2>/tmp/move-err
grep -q 'moved downloads/instagram/ada/Trips/someone - VID.mp4.info.json -> downloads/instagram/ada/Trips/videos/someone - VID.mp4.info.json (collection Trips)' /tmp/move-out
grep -q 'keep downloads/instagram/ada/saved videos/keep.mp4 (the info json does not name an account)' /tmp/move-out
grep -q 'keep downloads/instagram/ada/saved images/keep.jpg (the info json does not name an account)' /tmp/move-out
if grep -q 'already where a download goes' /tmp/move-out; then
  fail "a file with no collection stays, but do not claim saved videos are already sorted"
fi
grep -q 'moved downloads/instagram/ada/Trips/someone - VID.txt -> downloads/instagram/ada/Trips/videos/someone - VID.txt (collection Trips)' /tmp/move-out
grep -q 'moved downloads/instagram/ada/Trips/someone - VID.vtt -> downloads/instagram/ada/Trips/videos/someone - VID.vtt (collection Trips)' /tmp/move-out
grep -q 'moved downloads/instagram/ada/Trips/someone - PIC.jpg -> downloads/instagram/ada/Trips/images/someone - PIC.jpg (collection Trips)' /tmp/move-out
grep -q 'moved downloads/instagram/ada/Trips/someone - PIC.jpg.info.json -> downloads/instagram/ada/Trips/images/someone - PIC.jpg.info.json (collection Trips)' /tmp/move-out
grep -q 'keep downloads/instagram/ada/Trips/someone - VID.mp4 (collection Trips; destination already exists)' /tmp/move-err
if grep -F -q "$root" /tmp/move-out /tmp/move-err; then
  fail "a printed path was absolute"
fi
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

"$SCRIPT" "$root" >/tmp/move-out2 2>/tmp/move-err2
if grep -q '^moved ' /tmp/move-out2; then
  fail "a second run should not move files again"
fi
grep -q 'Left 1 file' /tmp/move-out2

empty="$TMP/empty-downloads"
"$SCRIPT" "$empty" >/tmp/move-out3
grep -q 'No Instagram downloads' /tmp/move-out3

echo "saved feed files move under Posts by the account"
meta="$TMP/meta"
vid="$meta/instagram/ada/saved videos"
img="$meta/instagram/ada/saved images"
mkdir -p "$vid" "$img" "$meta/youtube/watch-later/videos"
printf 'video' > "$vid/clip.mp4"
printf 'words' > "$vid/clip.txt"
printf 'timed' > "$vid/clip.vtt"
printf 'plain' > "$vid/plain.mp4"
printf 'bad' > "$vid/bad.mp4"
printf 'many' > "$vid/many.mp4"
printf 'photo' > "$img/pic.jpg"
printf 'orphan' > "$img/orphan.jpg"
printf 'yt' > "$meta/youtube/watch-later/videos/clip.mp4"
printf 'dot' > "$vid/ada.lovelace - ABC.mp4"
printf 'words' > "$vid/ada.lovelace - ABC.txt"
printf '%s\n' '{"list_name":"Dots","uploader":"ada.lovelace","playlist_title":"Posts by ada.lovelace"}' > "$vid/ada.lovelace - ABC.info.json"
mkdir -p "$meta/instagram/ada/Post by ada/saved videos" "$meta/instagram/ada/Posts by ada/Post by ada/saved images"
printf 'singular' > "$meta/instagram/ada/Post by ada/saved videos/singular.mp4"
printf 'bare' > "$meta/instagram/ada/Post by ada/saved videos/bare.mp4"
printf '%s\n' '{"playlist_title":"Post by ada","uploader":"ada"}' > "$meta/instagram/ada/Post by ada/saved videos/singular.mp4.info.json"
printf 'nested' > "$meta/instagram/ada/Posts by ada/Post by ada/saved images/nested.jpg"
printf 'inner' > "$meta/instagram/ada/Posts by ada/Post by ada/saved images/inner.jpg"
printf '%s\n' '{"playlist_title":"Posts by ada","uploader":"ada"}' > "$meta/instagram/ada/Posts by ada/Post by ada/saved images/nested.jpg.info.json"
mkdir -p "$meta/instagram/ada/Posts by leftuser/saved videos"
printf 'media' > "$meta/instagram/ada/Posts by leftuser/saved videos/leftuser - Z.mp4"
printf 'words' > "$vid/leftuser - Z.txt"
printf '%s\n' '{"list_name":"Kept List","uploader":"leftuser","playlist_title":"Posts by leftuser"}' > "$vid/leftuser - Z.info.json"
printf 'archive' > "$meta/instagram/.archive.txt"
printf '%s\n' '{"list_name":"My Reels","playlist_title":"saved videos","uploader":"clipuser","id":"clip"}' > "$vid/clip.mp4.info.json"
printf '%s\n' '{"playlist_title":"saved videos","id":"plain"}' > "$vid/plain.mp4.info.json"
printf '%s\n' '{not json' > "$vid/bad.mp4.info.json"
printf '%s\n' '{"collection":["Trips","Beach"],"playlist_title":"saved videos"}' > "$vid/many.mp4.info.json"
printf '%s\n' '{"webpage_url":"https://www.instagram.com/ada/saved/Beach/1819/","playlist_title":"saved images","uploader":"picuser"}' > "$img/pic.jpg.info.json"
printf 'posted' > "$vid/posted.mp4"
printf '%s\n' '{"playlist_title":"Posts by ada","playlist":"Posts by ada","uploader":"ada"}' > "$vid/posted.mp4.info.json"
printf 'override' > "$vid/override.mp4"
printf '%s\n' '{"list_name":"Road","playlist_title":"Posts by ada"}' > "$vid/override.mp4.info.json"
printf 'titled' > "$vid/titled.mp4"
printf '%s\n' '{"playlist_title":"Trips","uploader":"titleuser"}' > "$vid/titled.mp4.info.json"
mkdir -p "$meta/instagram/ada/Posts by someone/saved videos"
printf 'back' > "$meta/instagram/ada/Posts by someone/saved videos/brought.mp4"
printf '%s\n' '{"playlist_title":"Posts by someone","uploader":"someone"}' > "$meta/instagram/ada/Posts by someone/saved videos/brought.mp4.info.json"
printf 'real' > "$meta/instagram/ada/Posts by someone/saved videos/real.mp4"
printf '%s\n' '{"collection_name":"Trips","playlist_title":"Posts by someone"}' > "$meta/instagram/ada/Posts by someone/saved videos/real.mp4.info.json"
"$SCRIPT" "$meta" >/tmp/meta-out 2>/tmp/meta-err
grep -q 'moved downloads/instagram/ada/saved videos/clip.mp4 -> downloads/instagram/ada/Posts by clipuser/My Reels/saved videos/clip.mp4 (collection My Reels)' /tmp/meta-out
grep -q 'moved downloads/instagram/ada/saved videos/clip.txt -> downloads/instagram/ada/Posts by clipuser/My Reels/saved videos/clip.txt (collection My Reels)' /tmp/meta-out
grep -q 'moved downloads/instagram/ada/saved videos/clip.vtt -> downloads/instagram/ada/Posts by clipuser/My Reels/saved videos/clip.vtt (collection My Reels)' /tmp/meta-out
grep -q 'moved downloads/instagram/ada/saved videos/clip.mp4.info.json -> downloads/instagram/ada/Posts by clipuser/My Reels/saved videos/clip.mp4.info.json (collection My Reels)' /tmp/meta-out
grep -q 'moved downloads/instagram/ada/saved images/pic.jpg -> downloads/instagram/ada/Posts by picuser/Beach/saved images/pic.jpg (collection Beach)' /tmp/meta-out
grep -q 'keep downloads/instagram/ada/saved videos/plain.mp4 (the info json does not name an account)' /tmp/meta-out
grep -q 'keep downloads/instagram/ada/saved videos/bad.mp4 (the info json does not name an account)' /tmp/meta-out
grep -q 'keep downloads/instagram/ada/saved videos/many.mp4 (the info json does not name an account)' /tmp/meta-out
grep -q 'keep downloads/instagram/ada/saved images/orphan.jpg (the info json does not name an account)' /tmp/meta-out
grep -q 'moved downloads/instagram/ada/saved videos/posted.mp4 -> downloads/instagram/ada/Posts by ada/saved videos/posted.mp4 (the info json does not name one collection)' /tmp/meta-out
grep -q 'moved downloads/instagram/ada/saved videos/override.mp4 -> downloads/instagram/ada/Posts by ada/Road/saved videos/override.mp4 (collection Road)' /tmp/meta-out
grep -q 'moved downloads/instagram/ada/saved videos/titled.mp4 -> downloads/instagram/ada/Posts by titleuser/Trips/saved videos/titled.mp4 (collection Trips)' /tmp/meta-out
grep -q 'moved downloads/instagram/ada/Posts by someone/saved videos/real.mp4 -> downloads/instagram/ada/Posts by someone/Trips/saved videos/real.mp4 (collection Trips)' /tmp/meta-out
if grep -q 'brought.mp4' /tmp/meta-out /tmp/meta-err; then
  fail "a file already under Posts by someone should stay quiet"
fi
grep -q 'moved downloads/instagram/ada/Post by ada/saved videos/bare.mp4 -> downloads/instagram/ada/Posts by ada/saved videos/bare.mp4 (the info json does not name one collection)' /tmp/meta-out
grep -q 'moved downloads/instagram/ada/Posts by ada/Post by ada/saved images/inner.jpg -> downloads/instagram/ada/Posts by ada/saved images/inner.jpg (the info json does not name one collection)' /tmp/meta-out
if grep -q 'brought.mp4 ->' /tmp/meta-out; then
  fail "a file already in Posts by someone with no list should stay there"
fi
if [[ ! -f "$meta/instagram/ada/Posts by ada/saved videos/posted.mp4" ]]; then
  fail "Posts by ada is the account folder when there is no list"
fi
if [[ -e "$vid/posted.mp4" ]]; then
  fail "posted.mp4 should leave the top-level saved videos folder"
fi
if [[ ! -f "$meta/instagram/ada/Posts by someone/saved videos/brought.mp4" ]]; then
  fail "a file already under Posts by someone with no list should stay"
fi
if [[ ! -f "$meta/instagram/ada/Posts by someone/Trips/saved videos/real.mp4" ]]; then
  fail "a real collection should be nested under Posts by someone"
fi
if [[ ! -f "$meta/instagram/ada/Posts by ada/Road/saved videos/override.mp4" ]]; then
  fail "list_name should be nested under Posts by ada"
fi
if [[ ! -f "$meta/instagram/ada/Posts by ada.lovelace/Dots/saved videos/ada.lovelace - ABC.mp4" ]]; then
  fail "a dotted uploader stem should still move the video"
fi
if [[ ! -f "$meta/instagram/ada/Posts by ada.lovelace/Dots/saved videos/ada.lovelace - ABC.info.json" ]]; then
  fail "yt-dlp info json must move with the media when the uploader contains a dot"
fi
if [[ ! -f "$meta/instagram/ada/Posts by ada.lovelace/Dots/saved videos/ada.lovelace - ABC.txt" ]]; then
  fail "the transcript must move with the media"
fi
if [[ -e "$vid/ada.lovelace - ABC.info.json" || -e "$vid/ada.lovelace - ABC.txt" ]]; then
  fail "sidecars must not stay in saved videos after the media moves"
fi
if [[ ! -f "$meta/instagram/ada/Posts by ada/saved videos/singular.mp4" ]]; then
  fail "Post by and Posts by are the same account folder"
fi
if [[ ! -f "$meta/instagram/ada/Posts by ada/saved videos/bare.mp4" ]]; then
  fail "a file under Post by should move even when it has no info json"
fi
if [[ ! -f "$meta/instagram/ada/Posts by ada/saved images/nested.jpg" ]]; then
  fail "Posts by / Post by must collapse instead of nesting"
fi
if [[ ! -f "$meta/instagram/ada/Posts by ada/saved images/inner.jpg" ]]; then
  fail "a nested Post by folder should collapse onto Posts by"
fi
if [[ -d "$meta/instagram/ada/Post by ada" || -d "$meta/instagram/ada/Posts by ada/Post by ada" ]]; then
  fail "empty Post by folders should be removed"
fi
if [[ ! -f "$meta/instagram/ada/Posts by ada/saved videos/singular.mp4.info.json" ]]; then
  fail "the info json should leave Post by with the video"
fi
if [[ ! -f "$meta/instagram/ada/Posts by leftuser/Kept List/saved videos/leftuser - Z.mp4" ]]; then
  fail "a list named in a leftover info json should still be used"
fi
if [[ ! -f "$meta/instagram/ada/Posts by leftuser/Kept List/saved videos/leftuser - Z.info.json" ]]; then
  fail "a leftover info json should follow the media into the list folder"
fi
if [[ ! -f "$meta/instagram/ada/Posts by leftuser/Kept List/saved videos/leftuser - Z.txt" ]]; then
  fail "a leftover transcript should follow the media"
fi
if [[ -e "$vid/leftuser - Z.info.json" || -e "$vid/leftuser - Z.txt" || -e "$vid/posted.mp4.info.json" ]]; then
  fail "info json should not stay in saved videos after the media moves"
fi
if grep -F -q "$meta" /tmp/meta-out /tmp/meta-err; then
  fail "a printed path was absolute"
fi
if [[ ! -f "$meta/instagram/ada/Posts by clipuser/My Reels/saved videos/clip.mp4" ]]; then
  fail "a list_name should nest under Posts by the account"
fi
if [[ -e "$vid/clip.mp4" || -e "$vid/clip.txt" ]]; then
  fail "the matched video and its transcript should leave saved videos"
fi
if [[ ! -f "$vid/plain.mp4" || ! -f "$vid/bad.mp4" || ! -f "$vid/many.mp4" ]]; then
  fail "videos with no single collection stay in saved videos"
fi
if [[ ! -f "$meta/instagram/ada/Posts by picuser/Beach/saved images/pic.jpg" ]]; then
  fail "an image collection URL should nest under Posts by the account"
fi
if [[ ! -f "$img/orphan.jpg" ]]; then
  fail "an image with no collection stays in saved images"
fi
if [[ ! -f "$meta/youtube/watch-later/videos/clip.mp4" ]]; then
  fail "YouTube has no list migration"
fi
if [[ "$(cat "$meta/instagram/.archive.txt")" != archive ]]; then
  fail "the download archive must not change"
fi

"$SCRIPT" --help >/tmp/move-out4
grep -q 'One-time' /tmp/move-out4
grep -q 'not a reelbox command' /tmp/move-out4
if "$SCRIPT" "$root" extra >/tmp/move-out5 2>/tmp/move-err5; then
  fail "extra arguments should fail"
fi

echo "tilde downloads directory is the one that is read"
tilde_home="$TMP/tilde-home"
tilde_root="$tilde_home/Downloads/reelbox"
mkdir -p "$tilde_root/instagram/ada/saved videos"
printf 'saved' > "$tilde_root/instagram/ada/saved videos/keep.mp4"
HOME="$tilde_home" "$SCRIPT" '~/Downloads/reelbox' >/tmp/move-tilde-out 2>/tmp/move-tilde-err
if [[ ! -f "$tilde_root/instagram/ada/saved videos/keep.mp4" ]]; then
  fail "a tilde downloads path was not the directory that was read"
fi
if [[ -d "$PWD/~" || -d "$ROOT/~" ]]; then
  fail "tilde was treated as a relative directory"
fi
grep -q 'keep downloads/instagram/ada/saved videos/keep.mp4 (the info json does not name an account)' /tmp/move-tilde-out

echo "DOWNLOADS is the directory when no argument is passed"
env_root="$TMP/env-downloads"
mkdir -p "$env_root/instagram/ada/saved videos"
printf 'saved' > "$env_root/instagram/ada/saved videos/keep.mp4"
DOWNLOADS="$env_root" "$SCRIPT" >/tmp/move-env-out 2>/tmp/move-env-err
grep -q 'keep downloads/instagram/ada/saved videos/keep.mp4 (the info json does not name an account)' /tmp/move-env-out
if [[ ! -f "$env_root/instagram/ada/saved videos/keep.mp4" ]]; then
  fail "DOWNLOADS was not the directory that was read"
fi

echo "stems do not steal another file json"
stems="$TMP/stems"
sv="$stems/instagram/ada/saved videos"
mkdir -p "$sv"
printf 'gif' > "$sv/studio.gif.mp4"
printf '%s\n' '{"uploader":"gifuser","channel":"gifuser","id":"gif"}' > "$sv/studio.gif.info.json"
printf 'txt' > "$sv/studio.txt.mp4"
printf '%s\n' '{"uploader":"txtuser","channel":"txtuser","id":"txt"}' > "$sv/studio.txt.info.json"
"$SCRIPT" "$stems" >/tmp/stem-out 2>/tmp/stem-err
if [[ ! -f "$stems/instagram/ada/Posts by gifuser/saved videos/studio.gif.mp4" ]]; then
  fail "studio.gif.mp4 should move under the gif account"
fi
if [[ ! -f "$stems/instagram/ada/Posts by gifuser/saved videos/studio.gif.info.json" ]]; then
  fail "studio.gif.info.json should stay with studio.gif.mp4"
fi
if [[ ! -f "$stems/instagram/ada/Posts by txtuser/saved videos/studio.txt.mp4" ]]; then
  fail "studio.txt.mp4 should move under the txt account"
fi
if [[ ! -f "$stems/instagram/ada/Posts by txtuser/saved videos/studio.txt.info.json" ]]; then
  fail "studio.txt.info.json should stay with studio.txt.mp4"
fi
if [[ -f "$stems/instagram/ada/Posts by gifuser/saved videos/studio.txt.info.json" ]]; then
  fail "studio.gif.mp4 stole studio.txt.info.json"
fi

echo "the same stem in videos and images does not cross"
pair="$TMP/pair"
mkdir -p "$pair/instagram/ada/Posts by ada/saved videos" "$pair/instagram/ada/Posts by ada/saved images"
printf 'vid' > "$pair/instagram/ada/Posts by ada/saved videos/same - ID.mp4"
printf '%s\n' '{"uploader":"ada","channel":"ada","playlist_title":"saved videos"}' > "$pair/instagram/ada/Posts by ada/saved videos/same - ID.info.json"
printf 'img' > "$pair/instagram/ada/Posts by ada/saved images/same - ID.jpg"
printf '%s\n' '{"uploader":"ada","channel":"ada","playlist_title":"saved images"}' > "$pair/instagram/ada/Posts by ada/saved images/same - ID.info.json"
"$SCRIPT" "$pair" >/tmp/pair-out 2>/tmp/pair-err
if [[ -s /tmp/pair-err ]]; then
  fail "a second look at files already in place should not warn: $(cat /tmp/pair-err)"
fi
if grep -q 'same - ID' /tmp/pair-out; then
  fail "files already in Posts by should not be listed"
fi
if [[ "$(cat "$pair/instagram/ada/Posts by ada/saved videos/same - ID.info.json")" != '{"uploader":"ada","channel":"ada","playlist_title":"saved videos"}' ]]; then
  fail "the video json was replaced"
fi
if [[ "$(cat "$pair/instagram/ada/Posts by ada/saved images/same - ID.info.json")" != '{"uploader":"ada","channel":"ada","playlist_title":"saved images"}' ]]; then
  fail "the image json was pulled into the video folder"
fi

echo "username wins over the display name"
names="$TMP/names"
mkdir -p "$names/instagram/ada/saved videos"
printf 'one' > "$names/instagram/ada/saved videos/single.mp4"
printf '%s\n' '{"uploader":"NASA","channel":"nasa","playlist_title":"saved videos"}' > "$names/instagram/ada/saved videos/single.mp4.info.json"
printf 'two' > "$names/instagram/ada/saved videos/slide.mp4"
printf '%s\n' '{"uploader":"NASA","playlist":"Post by nasa","playlist_title":"Post by nasa"}' > "$names/instagram/ada/saved videos/slide.mp4.info.json"
"$SCRIPT" "$names" >/tmp/names-out
if [[ ! -f "$names/instagram/ada/Posts by nasa/saved videos/single.mp4" ]]; then
  fail "a single post should use the username, not the display name"
fi
if [[ ! -f "$names/instagram/ada/Posts by nasa/saved videos/slide.mp4" ]]; then
  fail "a carousel should use the same username folder"
fi
if [[ -d "$names/instagram/ada/Posts by NASA" ]]; then
  fail "the display name must not be a second account folder"
fi

echo "a second run stays quiet"
"$SCRIPT" "$names" >/tmp/names-out2 2>/tmp/names-err2
if grep -E -q 'single\.mp4|slide\.mp4' /tmp/names-out2 /tmp/names-err2; then
  fail "a second run should not mention files already in place"
fi

echo "DOWNLOADS in .env expands a variable"
env_home="$TMP/env-home"
env_checkout="$TMP/env-checkout"
mkdir -p "$env_checkout/scripts" "$env_checkout/server" "$env_home/from-dotenv/instagram/ada/saved videos"
cp "$SCRIPT" "$env_checkout/scripts/move-instagram-lists-once.sh"
cp "$ROOT/server/reelbox" "$env_checkout/server/reelbox"
printf 'saved' > "$env_home/from-dotenv/instagram/ada/saved videos/keep.mp4"
printf '%s\n' 'export DOWNLOADS = $BOX/from-dotenv # comment' > "$env_checkout/.env"
BOX="$env_home" HOME="$env_home" env -u DOWNLOADS -u XDG_CONFIG_HOME \
  "$env_checkout/scripts/move-instagram-lists-once.sh" >/tmp/move-dotenv-out
grep -q 'keep downloads/instagram/ada/saved videos/keep.mp4 (the info json does not name an account)' /tmp/move-dotenv-out
if [[ ! -f "$env_home/from-dotenv/instagram/ada/saved videos/keep.mp4" ]]; then
  fail ".env DOWNLOADS was not the directory that was read"
fi

echo "DOWNLOADS in the config env wins over a checkout .env"
mkdir -p "$env_home/.config/reelbox" "$env_home/from-config/instagram/ada/saved videos"
printf 'saved' > "$env_home/from-config/instagram/ada/saved videos/config-keep.mp4"
printf 'DOWNLOADS=%s\n' "$env_home/from-config" > "$env_home/.config/reelbox/env"
printf 'DOWNLOADS=%s\n' "$env_home/from-dotenv" > "$env_checkout/.env"
HOME="$env_home" env -u DOWNLOADS -u XDG_CONFIG_HOME \
  "$env_checkout/scripts/move-instagram-lists-once.sh" >/tmp/move-config-out
grep -q 'config-keep.mp4' /tmp/move-config-out
if [[ ! -f "$env_home/from-config/instagram/ada/saved videos/config-keep.mp4" ]]; then
  fail "the config env DOWNLOADS was not the directory that was read"
fi

echo "instagram list move tests passed"
