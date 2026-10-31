#!/usr/bin/env bash
# One-time move of Instagram downloads into per-list folders.
# Run it once, then delete this file. It is not a reelbox command.
# YouTube has no old list layout; this script does not touch it.
#
# A file in saved videos moves to <you>/<collection>/saved videos when the
# .info.json next to it names one collection. Images in saved images move to
# <you>/<collection>/saved images the same way. No collection in that metadata
# means the file stays and the script says so.
#
# A collection that already has files sitting directly in its folder still
# splits those into videos/ and images/. The download archive is not changed.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

usage() {
  cat <<EOF
Usage: scripts/move-instagram-lists-once.sh [downloads_dir]

One-time. Move Instagram downloads into the collection named beside each file, then delete this script. It is not a reelbox command.

  downloads/instagram/<you>/saved videos/<file>
    -> downloads/instagram/<you>/<collection>/saved videos/<file>
  downloads/instagram/<you>/saved images/<file>
    -> downloads/instagram/<you>/<collection>/saved images/<file>

The collection is read from the .info.json next to the file: list_name, collection_name, collection, a saved-collection URL, or playlist_title when that title is not saved videos or saved images. If the file has no collection, it stays and the script says so.

Files already sitting directly in a collection folder still move into videos/ and images/ under that folder. Account folders and YouTube are left alone. The download archive is not changed. python3 reads the local info json only. This script does not call Instagram.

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

# Console path relative to the downloads directory. The move still uses the real path.
show_path() {
  local path="$1" root
  root="${DOWNLOADS%/}"
  case "$path" in
    "$root") printf 'downloads' ;;
    "$root"/*) printf 'downloads/%s' "${path#"$root"/}" ;;
    /downloads) printf 'downloads' ;;
    /downloads/*) printf 'downloads/%s' "${path#/downloads/}" ;;
    *) printf '%s' "$path" ;;
  esac
}

MOVED=0
KEPT=0
SAW_INSTAGRAM=0
SAVED_KEPT=0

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
  local src="$1" dest_dir="$2" collection="${3:-}" base dest
  base=$(basename -- "$src")
  dest="$dest_dir/$base"
  if [[ -e "$dest" || -L "$dest" ]]; then
    KEPT=$((KEPT + 1))
    if [[ -n "$collection" ]]; then
      echo "keep $(show_path "$src") (collection $collection; destination already exists)" >&2
    else
      echo "keep $(show_path "$src") (destination already exists)" >&2
    fi
    return 0
  fi
  mkdir -p -- "$dest_dir"
  mv -- "$src" "$dest"
  MOVED=$((MOVED + 1))
  if [[ -n "$collection" ]]; then
    echo "moved $(show_path "$src") -> $(show_path "$dest") (collection $collection)"
  else
    echo "moved $(show_path "$src") -> $(show_path "$dest")"
  fi
}

# Videos and their sidecars go to videos/. Remaining images go to images/.
split_collection_dir() {
  local src="$1" collection
  local videos="$src/videos" images="$src/images"
  local stems image_stems item base
  collection=$(basename -- "$src")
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
        relocate_file "$item" "$videos" "$collection"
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
        relocate_file "$item" "$images" "$collection"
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

info_json_for() {
  local file="$1" dir base stem
  dir=$(dirname -- "$file")
  base=$(basename -- "$file")
  if [[ -f "$dir/$base.info.json" ]]; then
    printf '%s\n' "$dir/$base.info.json"
    return 0
  fi
  stem=$(file_stem "$base")
  if [[ -f "$dir/$stem.info.json" ]]; then
    printf '%s\n' "$dir/$stem.info.json"
    return 0
  fi
  return 1
}

# Prints one line: status, then a tab and the collection name when status is ok.
# Reads only the local info json. Does not call Instagram.
collection_from_info_json() {
  local json="$1"
  if [[ ! -f "$json" ]]; then
    printf 'no-json\n'
    return 0
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "python3 is required to read the info json next to a download. This script does not call Instagram." >&2
    exit 2
  fi
  python3 - "$json" << 'PY'
import json
import re
import sys
import urllib.parse

RESERVED = {
    'saved videos', 'saved images', 'saved reels', 'saved posts',
    'videos', 'images', 'collections', 'saved',
}


def safe_label(text):
    cleaned = re.sub(r'[\x00-\x1f<>:"/\\|?*%]+', '-', str(text or '')).strip(' .-')
    cleaned = cleaned[:80]
    if cleaned in ('', '.', '..') or '/' in cleaned:
        return ''
    if cleaned.casefold() in RESERVED:
        return ''
    return cleaned


def usable(value):
    if not isinstance(value, str):
        return ''
    return safe_label(urllib.parse.unquote(value.strip()))


def names_from_url(url):
    if not isinstance(url, str) or 'instagram.com' not in url.lower():
        return []
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query).get('collection') or []
    found = []
    for item in query:
        name = usable(item)
        if name and name not in found:
            found.append(name)
    if found:
        return found
    parts = [part for part in parsed.path.split('/') if part]
    if len(parts) >= 4 and parts[1] == 'saved':
        slug = parts[2]
        if slug in ('all-posts', 'collections', 'by-name'):
            return []
        name = usable(urllib.parse.unquote(slug))
        if name:
            return [name]
    return []


def main():
    path = sys.argv[1]
    try:
        with open(path, encoding='utf-8') as handle:
            info = json.load(handle)
    except (OSError, UnicodeError, json.JSONDecodeError):
        print('bad-json')
        return
    if not isinstance(info, dict):
        print('no-collection')
        return
    for key in ('list_name', 'collection_name', 'collection'):
        value = info.get(key)
        if isinstance(value, list):
            names = []
            for item in value:
                name = usable(item)
                if name and name not in names:
                    names.append(name)
            if len(names) > 1:
                print('many')
                return
            if len(names) == 1:
                print('ok\t' + names[0])
                return
        else:
            name = usable(value)
            if name:
                print('ok\t' + name)
                return
    for key in ('original_url', 'webpage_url', 'playlist_webpage_url', 'url'):
        names = names_from_url(info.get(key))
        if len(names) > 1:
            print('many')
            return
        if len(names) == 1:
            print('ok\t' + names[0])
            return
    for key in ('playlist_title', 'playlist'):
        name = usable(info.get(key))
        if name:
            print('ok\t' + name)
            return
    print('no-collection')


main()
PY
}

move_stem() {
  local src_file="$1" dest_dir="$2" collection="$3" dir stem base item list
  dir=$(dirname -- "$src_file")
  base=$(basename -- "$src_file")
  stem=$(file_stem "$base")
  list=$(mktemp)
  for item in "$dir"/*; do
    [[ -e "$item" || -L "$item" ]] || continue
    [[ -d "$item" ]] && continue
    base=$(basename -- "$item")
    if matches_stem "$base" "$stem"; then
      printf '%s\n' "$item" >> "$list"
    fi
  done
  while IFS= read -r item || [[ -n "$item" ]]; do
    [[ -n "$item" ]] || continue
    relocate_file "$item" "$dest_dir" "$collection"
  done < "$list"
  rm -f -- "$list"
}

place_saved_file() {
  local file="$1" kind="$2" account="$3"
  local json result status collection rel
  rel=$(show_path "$file")
  json=""
  if json=$(info_json_for "$file"); then
    :
  fi
  if [[ -z "$json" ]]; then
    result="no-json"
  else
    result=$(collection_from_info_json "$json")
  fi
  status="${result%%$'\t'*}"
  if [[ "$result" == *$'\t'* ]]; then
    collection="${result#*$'\t'}"
  else
    collection=""
  fi
  case "$status" in
    ok)
      case "$collection" in
        ''|'.'|'..'|*'/'*|*\\*)
          keep_without_collection "$rel"
          return 0
          ;;
      esac
      move_stem "$file" "$account/$collection/$kind" "$collection"
      ;;
    *)
      keep_without_collection "$rel"
      ;;
  esac
}

keep_without_collection() {
  SAVED_KEPT=$((SAVED_KEPT + 1))
  echo "keep $1 (the info json does not name one collection)"
}

move_saved_feed_dir() {
  local src="$1" kind="$2" account="$3" want item base list
  [[ -d "$src" && ! -L "$src" ]] || return 0
  if [[ "$kind" == "saved videos" ]]; then
    want=video
  else
    want=image
  fi
  list=$(mktemp)
  for item in "$src"/*; do
    [[ -f "$item" ]] || continue
    base=$(basename -- "$item")
    if [[ "$(media_kind "$base")" == "$want" ]]; then
      printf '%s\n' "$item" >> "$list"
    fi
  done
  while IFS= read -r item || [[ -n "$item" ]]; do
    [[ -n "$item" ]] || continue
    place_saved_file "$item" "$kind" "$account"
  done < "$list"
  rm -f -- "$list"
}

move_instagram_lists() {
  local root="$DOWNLOADS/instagram" account name list list_name
  if [[ ! -d "$root" ]]; then
    echo "No Instagram downloads at $(show_path "$root")"
    return 0
  fi
  SAW_INSTAGRAM=1
  for account in "$root"/*; do
    [[ -d "$account" && ! -L "$account" ]] || continue
    name=$(basename -- "$account")
    case "$name" in
      .*) continue ;;
    esac
    move_saved_feed_dir "$account/saved videos" "saved videos" "$account"
    move_saved_feed_dir "$account/saved images" "saved images" "$account"
    for list in "$account"/*; do
      [[ -d "$list" && ! -L "$list" ]] || continue
      list_name=$(basename -- "$list")
      case "$list_name" in
        .*) continue ;;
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
if [[ "$MOVED" -gt 0 ]]; then
  echo "Moved $MOVED file(s). Delete scripts/move-instagram-lists-once.sh when you are done. This is one-time and not a reelbox command."
fi
if [[ "$KEPT" -gt 0 ]]; then
  echo "Left $KEPT file(s) in place because the destination already exists."
fi
if [[ "$SAVED_KEPT" -gt 0 ]]; then
  echo "Left $SAVED_KEPT saved file(s) in place because the info json names no single collection."
fi
if [[ "$MOVED" -eq 0 && "$KEPT" -eq 0 && "$SAVED_KEPT" -eq 0 ]]; then
  echo "No named collection files to move."
  echo "A file in saved videos or saved images moves only when its info json names one collection."
fi
