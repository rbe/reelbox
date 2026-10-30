#!/usr/bin/env bash
# One-time move of Instagram collection downloads into per-list folders.
# Run it once, then delete this file. It is not a reelbox command.
# YouTube has no old list layout; this script does not touch it.
#
# A collection used to store every file directly in the collection folder:
#   downloads/instagram/<you>/<collection>/<file>
# Lists now use videos and images under that same collection:
#   downloads/instagram/<you>/<collection>/videos/<file>
#   downloads/instagram/<you>/<collection>/images/<file>
#
# The all-saved feed (saved videos, saved images) and an account's own
# videos and images stay where they are. The download archive is not changed.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

usage() {
  cat <<EOF
Usage: scripts/move-instagram-lists-once.sh [downloads_dir]

One-time. Move a named Instagram collection into that collection's videos and images folders, then delete this script. It is not a reelbox command.

  downloads/instagram/<you>/<collection>/<file>
    videos -> downloads/instagram/<you>/<collection>/videos/
    images -> downloads/instagram/<you>/<collection>/images/

saved videos and saved images are already where a download goes when you do not name a collection. This script leaves them in place and says so. Account folders (videos, images) and YouTube are left alone. The download archive is not changed.

downloads_dir defaults to $ROOT/downloads.
EOF
}

if [[ "${1:-}" == -h || "${1:-}" == --help ]]; then
  usage
  exit 0
fi
if [[ $# -gt 1 ]]; then
  usage >&2
  exit 2
fi

DOWNLOADS="${1:-$ROOT/downloads}"
MOVED=0
KEPT=0
SAW_INSTAGRAM=0
SAVED_FEED_LEFT=""

media_kind() {
  local ext
  ext=$(printf '%s' "${1##*.}" | tr '[:upper:]' '[:lower:]')
  case "$ext" in
    mp4|m4v|mov|mkv|webm|avi|mpeg|mpg) printf 'video\n' ;;
    jpg|jpeg|png|webp|heic|gif) printf 'image\n' ;;
    *) printf 'other\n' ;;
  esac
}

file_stem() {
  local name="$1"
  case "$name" in
    *.info.json) printf '%s\n' "${name%.info.json}" ;;
    *) printf '%s\n' "${name%.*}" ;;
  esac
}

matches_stem() {
  local base="$1" stem="$2"
  case "$base" in
    "$stem"|"$stem".*) return 0 ;;
  esac
  return 1
}

listed_stem() {
  local base="$1" stems="$2" stem
  while IFS= read -r stem || [[ -n "$stem" ]]; do
    [[ -n "$stem" ]] || continue
    if matches_stem "$base" "$stem"; then
      return 0
    fi
  done < "$stems"
  return 1
}

relocate_file() {
  local src="$1" dest_dir="$2" base dest
  base=$(basename -- "$src")
  dest="$dest_dir/$base"
  if [[ -e "$dest" || -L "$dest" ]]; then
    KEPT=$((KEPT + 1))
    echo "keep $dest" >&2
    return 0
  fi
  mkdir -p -- "$dest_dir"
  mv -- "$src" "$dest"
  MOVED=$((MOVED + 1))
  echo "moved ${src#"$DOWNLOADS/"} -> ${dest#"$DOWNLOADS/"}"
}

# Videos and their sidecars go to videos/. Remaining images go to images/.
split_collection_dir() {
  local src="$1"
  local videos="$src/videos" images="$src/images"
  local stems image_stems item base
  [[ -d "$src" && ! -L "$src" ]] || return 0
  stems=$(mktemp)
  image_stems=$(mktemp)
  for item in "$src"/*; do
    [[ -f "$item" ]] || continue
    base=$(basename -- "$item")
    if [[ "$(media_kind "$base")" == video ]]; then
      file_stem "$base" >> "$stems"
    fi
  done
  if [[ -s "$stems" ]]; then
    for item in "$src"/*; do
      [[ -f "$item" || -L "$item" ]] || continue
      [[ -d "$item" ]] && continue
      base=$(basename -- "$item")
      if listed_stem "$base" "$stems"; then
        relocate_file "$item" "$videos"
      fi
    done
  fi
  for item in "$src"/*; do
    [[ -f "$item" ]] || continue
    base=$(basename -- "$item")
    if [[ "$(media_kind "$base")" == image ]]; then
      file_stem "$base" >> "$image_stems"
    fi
  done
  if [[ -s "$image_stems" ]]; then
    for item in "$src"/*; do
      [[ -f "$item" || -L "$item" ]] || continue
      [[ -d "$item" ]] && continue
      base=$(basename -- "$item")
      if listed_stem "$base" "$image_stems"; then
        relocate_file "$item" "$images"
      fi
    done
  fi
  rm -f -- "$stems" "$image_stems"
}

is_saved_or_account_folder() {
  case "$1" in
    'saved videos'|'saved images'|'saved reels'|'saved posts'|videos|images) return 0 ;;
  esac
  return 1
}

# saved videos and saved images are still the all-saved feed. Record them so
# the summary can say they stay, instead of looking like nothing was found.
record_saved_feed() {
  local dir="$1" rel count=0 item
  [[ -d "$dir" && ! -L "$dir" ]] || return 0
  for item in "$dir"/*; do
    [[ -e "$item" || -L "$item" ]] || continue
    count=$((count + 1))
  done
  rel="${dir#"$DOWNLOADS/"}"
  if [[ "$count" -eq 1 ]]; then
    SAVED_FEED_LEFT="${SAVED_FEED_LEFT}  ${rel} (1 file)"$'\n'
  else
    SAVED_FEED_LEFT="${SAVED_FEED_LEFT}  ${rel} (${count} files)"$'\n'
  fi
}

explain_scope() {
  echo "This script only moves a named collection whose files sit directly in downloads/instagram/<you>/<collection>/ into videos/ and images/ under that collection."
  if [[ -n "$SAVED_FEED_LEFT" ]]; then
    echo "saved videos and saved images are already where a download goes when you do not name a collection. Those files stay in place:"
    printf '%s' "$SAVED_FEED_LEFT"
  else
    echo "saved videos and saved images are already the all-saved feed. This script does not move them."
  fi
}

move_instagram_lists() {
  local root="$DOWNLOADS/instagram" account name list list_name
  if [[ ! -d "$root" ]]; then
    echo "No Instagram downloads at $root"
    return 0
  fi
  SAW_INSTAGRAM=1
  for account in "$root"/*; do
    [[ -d "$account" && ! -L "$account" ]] || continue
    name=$(basename -- "$account")
    case "$name" in
      .*) continue ;;
    esac
    for list in "$account"/*; do
      [[ -d "$list" && ! -L "$list" ]] || continue
      list_name=$(basename -- "$list")
      case "$list_name" in
        .*) continue ;;
      esac
      case "$list_name" in
        'saved videos'|'saved images')
          record_saved_feed "$list"
          continue
          ;;
      esac
      if is_saved_or_account_folder "$list_name"; then
        continue
      fi
      split_collection_dir "$list"
    done
  done
}

move_instagram_lists
if [[ "$SAW_INSTAGRAM" != 1 ]]; then
  exit 0
fi
if [[ "$MOVED" -eq 0 && "$KEPT" -eq 0 ]]; then
  echo "No named collection files to move."
else
  if [[ "$MOVED" -gt 0 ]]; then
    echo "Moved $MOVED file(s). Delete scripts/move-instagram-lists-once.sh when you are done. This is one-time and not a reelbox command."
  fi
  if [[ "$KEPT" -gt 0 ]]; then
    echo "Left $KEPT file(s) in place because the destination already exists."
  fi
fi
explain_scope
