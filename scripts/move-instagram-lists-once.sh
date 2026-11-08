#!/usr/bin/env bash
# One-time move of Instagram downloads into per-list folders.
# Run it once, then delete this file. It is not a reelbox command.
# YouTube has no old list layout; this script does not touch it.
#
# One Python process reads each folder once and each .info.json once.
# It does not call Instagram.
#
# A file in saved videos moves to <you>/<collection>/saved videos only when
# the info json names one real collection. Images in saved images move to
# <you>/<collection>/saved images the same way. playlist_title values that
# are publisher labels, such as "Posts by <account>", are not a collection.
# No real collection means the file stays and the script says so.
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

The collection is read from the .info.json next to the file: list_name, collection_name, collection, or a saved-collection URL. playlist_title counts only when it is a real list name, not a publisher label such as "Posts by <account>" and not saved videos or saved images. If the file has no real collection, it stays and the script says so.

Files already sitting directly in a collection folder still move into videos/ and images/ under that folder. Account folders and YouTube are left alone. The download archive is not changed. One python3 process reads the local info json only. This script does not call Instagram.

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

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required to read the info json next to a download. This script does not call Instagram." >&2
  exit 2
fi

# One process, one pass per folder. Info json is local. Instagram is not called.
python3 - "$DOWNLOADS" << 'PY'
import errno
import json
import os
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

downloads = Path(os.path.abspath(sys.argv[1]))
NO_COLLECTION = 'the info json does not name one collection'
VIDEO_EXT = {'mp4', 'm4v', 'mov', 'mkv', 'webm', 'avi', 'mpeg', 'mpg'}
IMAGE_EXT = {'jpg', 'jpeg', 'png', 'webp', 'heic', 'gif'}
RESERVED = {
    'saved videos', 'saved images', 'saved reels', 'saved posts',
    'videos', 'images', 'collections', 'saved',
}
PUBLISHER = re.compile(
    r'(?i)^(?:tagged posts|posts|reels|videos|stories|highlights|igtv|clips|tagged)\s+by\s+\S'
)

moved = 0
kept = 0
saved_kept = 0


def show(path):
    root = str(downloads)
    text = os.path.abspath(path)
    if text == root:
        return 'downloads'
    prefix = root + os.sep
    if text.startswith(prefix):
        return 'downloads/' + text[len(prefix):].replace(os.sep, '/')
    return text.replace(os.sep, '/')


def emit(line):
    sys.stdout.write(line + '\n')
    sys.stdout.flush()


def emit_err(line):
    sys.stderr.write(line + '\n')
    sys.stderr.flush()


def safe_label(text):
    cleaned = re.sub(r'[\x00-\x1f<>:"/\\|?*%]+', '-', str(text or '')).strip(' .-')
    cleaned = cleaned[:80]
    if cleaned in ('', '.', '..') or '/' in cleaned:
        return ''
    if cleaned.casefold() in RESERVED:
        return ''
    return cleaned


def is_publisher(name):
    return bool(PUBLISHER.match(str(name or '').strip()))


def usable(value):
    if not isinstance(value, str):
        return ''
    return safe_label(urllib.parse.unquote(value.strip()))


def names_from_url(url):
    if not isinstance(url, str) or 'instagram.com' not in url.lower():
        return []
    parsed = urllib.parse.urlparse(url)
    found = []
    for item in urllib.parse.parse_qs(parsed.query).get('collection') or []:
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


def field_name(value, ignore_publisher):
    if isinstance(value, list):
        names = []
        for item in value:
            name = usable(item)
            if not name or (ignore_publisher and is_publisher(name)):
                continue
            if name not in names:
                names.append(name)
        if len(names) > 1:
            return 'many'
        if len(names) == 1:
            return names[0]
        return None
    name = usable(value)
    if not name or (ignore_publisher and is_publisher(name)):
        return None
    return name


def collection_from(info):
    """One real collection name, 'many', or None. Does not use the network."""
    for key in ('list_name', 'collection_name', 'collection'):
        found = field_name(info.get(key), False)
        if found == 'many':
            return 'many'
        if found:
            return found
    url_names = []
    for key in ('original_url', 'webpage_url', 'playlist_webpage_url', 'url'):
        for name in names_from_url(info.get(key)):
            if name not in url_names:
                url_names.append(name)
    if len(url_names) > 1:
        return 'many'
    if len(url_names) == 1:
        return url_names[0]
    for key in ('playlist_title', 'playlist'):
        found = field_name(info.get(key), True)
        if found == 'many':
            return 'many'
        if found:
            return found
    return None


def media_kind(name):
    if name.endswith('.info.json') or '.' not in name:
        return 'other'
    ext = name.rsplit('.', 1)[1].lower()
    if ext in VIDEO_EXT:
        return 'video'
    if ext in IMAGE_EXT:
        return 'image'
    return 'other'


def media_stem(name):
    if name.endswith('.info.json'):
        name = name[:-len('.info.json')]
    if '.' in name:
        return name.rsplit('.', 1)[0]
    return name


def real_dir(path):
    try:
        return path.is_dir() and not path.is_symlink()
    except OSError:
        return False


def list_files(folder):
    found = []
    try:
        scan = os.scandir(folder)
    except OSError:
        return found
    with scan:
        for entry in scan:
            if entry.name.startswith('.'):
                continue
            try:
                if entry.is_file(follow_symlinks=False):
                    found.append(entry.name)
            except OSError:
                continue
    return found


def load_info(path):
    try:
        with open(path, encoding='utf-8') as handle:
            info = json.load(handle)
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(info, dict):
        return None
    return info


def info_for(folder, primary, names):
    exact = primary + '.info.json'
    if exact in names:
        return folder / exact
    alt = media_stem(primary) + '.info.json'
    if alt in names:
        return folder / alt
    return None


def move_one(src, dest_dir, collection, reason):
    global moved, kept
    dest = dest_dir / src.name
    if os.path.abspath(src) == os.path.abspath(dest):
        return
    if dest.exists() or dest.is_symlink():
        kept += 1
        if collection:
            emit_err(f"keep {show(src)} (collection {collection}; destination already exists)")
        else:
            emit_err(f"keep {show(src)} (destination already exists)")
        return
    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.rename(src, dest)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            kept += 1
            emit_err(f"keep {show(src)} (could not move: {exc.strerror})")
            return
        shutil.move(str(src), str(dest))
    moved += 1
    if collection:
        emit(f"moved {show(src)} -> {show(dest)} (collection {collection})")
    elif reason:
        emit(f"moved {show(src)} -> {show(dest)} ({reason})")
    else:
        emit(f"moved {show(src)} -> {show(dest)}")


def place_folder(folder, account, roles):
    """Move primaries in one directory. roles is (media kind, destination folder name)."""
    global saved_kept
    if not real_dir(folder):
        return
    names = list_files(folder)
    name_set = set(names)
    grouped = {}
    for name in names:
        grouped.setdefault(media_stem(name), []).append(name)
    claimed = set()
    for want, dest_kind in roles:
        for stem in sorted(grouped):
            members = grouped[stem]
            primaries = [
                name for name in members
                if name not in claimed and media_kind(name) == want
            ]
            if not primaries:
                continue
            sidecars = [name for name in members if name not in primaries and name not in claimed]
            for index, primary in enumerate(primaries):
                extras = sidecars if index == 0 else []
                claimed.add(primary)
                for extra in extras:
                    claimed.add(extra)
                info_path = info_for(folder, primary, name_set)
                if info_path is None:
                    collection = None
                else:
                    info = load_info(info_path)
                    if info is None:
                        collection = None
                    else:
                        found = collection_from(info)
                        collection = None if found in (None, 'many') else found
                dest = (account / collection / dest_kind) if collection else (account / dest_kind)
                src = folder / primary
                if dest == folder:
                    saved_kept += 1
                    emit(f"keep {show(src)} ({NO_COLLECTION})")
                    continue
                batch = [primary, *extras]
                for name in batch:
                    reason = None if collection else NO_COLLECTION
                    move_one(folder / name, dest, collection, reason)


def split_collection(folder, collection):
    if not real_dir(folder):
        return
    names = list_files(folder)
    grouped = {}
    for name in names:
        grouped.setdefault(media_stem(name), []).append(name)
    for members in grouped.values():
        kinds = {media_kind(name) for name in members}
        if 'video' in kinds:
            target = folder / 'videos'
        elif 'image' in kinds:
            target = folder / 'images'
        else:
            continue
        for name in members:
            move_one(folder / name, target, collection, None)


def cleanup_empty(path):
    try:
        path.rmdir()
    except OSError:
        return


def main():
    global moved, kept, saved_kept
    root = downloads / 'instagram'
    if not real_dir(root):
        emit(f"No Instagram downloads at {show(root)}")
        return
    accounts = []
    try:
        scan = os.scandir(root)
    except OSError:
        emit(f"No Instagram downloads at {show(root)}")
        return
    with scan:
        for entry in scan:
            if entry.name.startswith('.'):
                continue
            path = root / entry.name
            if real_dir(path):
                accounts.append(path)
    for account in sorted(accounts, key=lambda path: path.name):
        children = []
        try:
            scan = os.scandir(account)
        except OSError:
            continue
        with scan:
            for entry in scan:
                if entry.name.startswith('.'):
                    continue
                path = account / entry.name
                if real_dir(path):
                    children.append(path)
        place_folder(account / 'saved videos', account, [('video', 'saved videos')])
        place_folder(account / 'saved images', account, [('image', 'saved images')])
        for child in sorted(children, key=lambda path: path.name):
            if child.name.casefold() in RESERVED:
                continue
            if is_publisher(child.name):
                place_folder(child / 'saved videos', account, [('video', 'saved videos')])
                place_folder(child / 'saved images', account, [('image', 'saved images')])
                place_folder(child / 'videos', account, [('video', 'saved videos')])
                place_folder(child / 'images', account, [('image', 'saved images')])
                place_folder(
                    child, account,
                    [('video', 'saved videos'), ('image', 'saved images')],
                )
                for sub in ('saved videos', 'saved images', 'videos', 'images'):
                    cleanup_empty(child / sub)
                cleanup_empty(child)
                continue
            split_collection(child, child.name)
    if moved:
        emit(
            f"Moved {moved} file(s). Delete scripts/move-instagram-lists-once.sh "
            'when you are done. This is one-time and not a reelbox command.'
        )
    if kept:
        emit(f"Left {kept} file(s) in place because the destination already exists.")
    if saved_kept:
        emit(
            f"Left {saved_kept} saved file(s) in place because the info json "
            'names no single collection.'
        )
    if moved == 0 and kept == 0 and saved_kept == 0:
        emit('No named collection files to move.')
        emit('A file in saved videos or saved images moves only when its info json names one collection.')


main()
PY
