#!/usr/bin/env bash
# One-time move of Instagram downloads into per-list folders.
# Run it once, then delete this file. It is not a reelbox command.
# YouTube has no old list layout; this script does not touch it.
#
# One Python process reads each folder once and each .info.json once.
# It does not call Instagram.
#
# Every file ends under Posts by <account>. A real collection from the info
# json is nested under that: Posts by <account>/<collection>/saved videos
# (or saved images). No real list stays at Posts by <account>/saved videos.
# "Post by <account>" and "Posts by <account>" are the same account folder.
# The .info.json and any transcript with the same stem move with the media.
# The script does not call Instagram.
#
# A collection that already has files sitting directly in its folder still
# splits those into videos/ and images/. The download archive is not changed.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

usage() {
  cat <<EOF
Usage: scripts/move-instagram-lists-once.sh [downloads_dir]

One-time. Move Instagram downloads into the collection named beside each file, then delete this script. It is not a reelbox command.

  downloads/instagram/<you>/Posts by <account>/<collection>/saved videos/<file>
  downloads/instagram/<you>/Posts by <account>/<collection>/saved images/<file>
  downloads/instagram/<you>/Posts by <account>/saved videos/<file>
  downloads/instagram/<you>/Posts by <account>/saved images/<file>

The account folder is always "Posts by <account>" (plural). "Post by <account>" is the same folder, not a list and not a second account. A real list is list_name, collection_name, collection, a saved-collection URL slug, or playlist_title when that title is not a publisher label and not saved videos or saved images. No real list stays directly under Posts by <account>, and the line for that file says the info json does not name one collection. The .info.json and any transcript with the same stem move with the media. If the info json names no account, the file stays and the script says so.

Files already sitting directly in a collection folder still move into videos/ and images/ under that folder. Account folders and YouTube are left alone. The download archive is not changed. One python3 process reads the local info json only. This script does not call Instagram.

downloads_dir defaults to DOWNLOADS from the environment, from \$XDG_CONFIG_HOME/reelbox/env or ~/.config/reelbox/env, or from .env beside this repo when that config file is absent, or to $ROOT/downloads when that is unset. A leading ~ and \$VAR expand the same way as ./reelbox. Downloads are not moved into the config directory.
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

# Same .env and path rules as ./reelbox, including ~ and $VAR.
eval "$(sed -n '/^# --- path settings (tested) ---$/,/^# --- end path settings ---$/p' "$ROOT/server/reelbox")"

if [[ $# -eq 1 ]]; then
  DOWNLOADS=$(expand_user_path "$1")
else
  load_dotenv
  DOWNLOADS=$(expand_user_path "${DOWNLOADS:-$ROOT/downloads}")
fi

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
    r'(?i)^(?:tagged posts|posts|post|reels|reel|videos|video|stories|highlights|igtv|clips|tagged)\s+by\s+\S'
)

moved = 0
kept = 0
saved_kept = 0
_dir_names = {}
moved_stems = {}
sidecar_index = {}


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


def match_existing(parent, name):
    """Reuse a directory that already exists with the same name, ignoring case."""
    key = os.path.abspath(parent)
    names = _dir_names.get(key)
    if names is None:
        names = {}
        if real_dir(parent):
            try:
                with os.scandir(parent) as scan:
                    for entry in scan:
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                names[entry.name.casefold()] = entry.name
                        except OSError:
                            continue
            except OSError:
                pass
        _dir_names[key] = names
    found = names.get(name.casefold())
    if found:
        return found
    names[name.casefold()] = name
    return name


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
        if name and not is_publisher(name) and name not in found:
            found.append(name)
    if found:
        return found
    parts = [part for part in parsed.path.split('/') if part]
    if len(parts) >= 4 and parts[1] == 'saved':
        slug = parts[2]
        if slug in ('all-posts', 'collections', 'by-name'):
            return []
        name = usable(urllib.parse.unquote(slug))
        if name and not is_publisher(name):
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


_PUBLISHER_ACCOUNT = re.compile(
    r'(?i)^(?:tagged posts|posts|post|reels|reel|videos|video|stories|highlights|igtv|clips|tagged)\s+by\s+(.+)$'
)


def publisher_account(label):
    if not isinstance(label, str):
        return ''
    match = _PUBLISHER_ACCOUNT.match(label.strip())
    if not match:
        return ''
    return match.group(1).strip()


def account_from_path(account, folder):
    """Posts by <account> taken from a Post by / Posts by directory in the path.

    Singular and plural are the same account. A later Post by nested under
    Posts by is not a second account and not a list.
    """
    try:
        parts = folder.relative_to(account).parts
    except ValueError:
        return ''
    chosen = ''
    for part in parts:
        account_name = publisher_account(part)
        if not account_name:
            continue
        folder_name = safe_label('Posts by ' + account_name)
        if not folder_name:
            continue
        if part.casefold().startswith('posts by'):
            return folder_name
        if not chosen:
            chosen = folder_name
    return chosen


def _folder_label(raw):
    if not isinstance(raw, str) or not raw.strip():
        return ''
    text = raw.strip()
    if text.isdigit():
        return ''
    return safe_label('Posts by ' + text)


def account_folder(info):
    """Folder name 'Posts by <account>', or '' when the info json has no account.

    channel is the username. uploader is the display name. Prefer the username
    so a single post and a carousel from the same creator share one folder.
    """
    folder = _folder_label(info.get('channel'))
    if folder:
        return folder
    for key in ('playlist_title', 'playlist'):
        raw = info.get(key)
        if not isinstance(raw, str):
            continue
        account = publisher_account(raw)
        if not account:
            continue
        # "Post by" and "Posts by" are the same account folder. Always plural.
        folder = safe_label('Posts by ' + account)
        if folder:
            return folder
    for key in ('uploader', 'creator', 'playlist_uploader'):
        folder = _folder_label(info.get(key))
        if folder:
            return folder
    return ''


def collection_from(info):
    """One real collection name, 'many', or None. Does not use the network."""
    for key in ('list_name', 'collection_name', 'collection'):
        found = field_name(info.get(key), True)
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


def attach_full_info(grouped, names):
    """file.mp4.info.json belongs with file.mp4, not with a shorter stem.

    yt-dlp's own name is file.info.json. A copy that kept the media extension
    in the json name is still that file's sidecar.
    """
    present = set(names)
    for name in list(names):
        if not name.lower().endswith('.info.json'):
            continue
        base = name[:-len('.info.json')]
        # Only when the media file itself is in this folder. studio.gif.info.json
        # belongs with studio.gif.mp4, not with an imagined studio.gif.
        if base not in present or media_kind(base) not in ('video', 'image'):
            continue
        target = media_stem(base)
        own = media_stem(name)
        if own == target:
            continue
        bucket = grouped.setdefault(target, [])
        if name not in bucket:
            bucket.append(name)
        own_bucket = grouped.get(own)
        if own_bucket and name in own_bucket:
            own_bucket.remove(name)
            if not own_bucket:
                grouped.pop(own, None)


def media_kind(name):
    if name.endswith('.info.json') or '.' not in name:
        return 'other'
    ext = name.rsplit('.', 1)[1].lower()
    if ext in VIDEO_EXT:
        return 'video'
    if ext in IMAGE_EXT:
        return 'image'
    return 'other'


_SIDECAR_EXT = {'txt', 'vtt', 'srt', 'json', 'description'}


def media_stem(name):
    """Stem shared by a media file and its sidecars.

    Strip one suffix only. "studio.gif.mp4" stays "studio.gif", and
    "studio.txt.info.json" stays "studio.txt", so neither steals the other's
    json. yt-dlp replaces the media extension, so "clip.info.json" belongs
    with "clip.mp4". A dotted uploader is not an extension.
    """
    if name.lower().endswith('.info.json'):
        return name[:-len('.info.json')]
    if '.' not in name:
        return name
    stem, ext = name.rsplit('.', 1)
    if ext.lower() in VIDEO_EXT or ext.lower() in IMAGE_EXT or ext.lower() in _SIDECAR_EXT:
        return stem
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
    for path in sidecar_index.get(media_stem(primary), []):
        if path.exists() and path.name.lower().endswith('.info.json'):
            return path
    return None


def _folder_has_media(folder, stem):
    for name in list_files(folder):
        if media_stem(name) == stem and media_kind(name) in ('video', 'image'):
            return True
    return False


def extra_sidecars(folder, stem, local_names):
    """Info json and transcripts that share a stem but are not in this folder.

    A sidecar that already sits next to its own video or image stays there.
    The same stem in saved videos and saved images must not pull the other
    file's json.
    """
    found = []
    seen = set()
    for path in sidecar_index.get(stem, []):
        if not path.exists():
            continue
        if path.parent == folder and path.name in local_names:
            continue
        if path.parent != folder and _folder_has_media(path.parent, stem):
            continue
        key = os.path.abspath(path)
        if key in seen:
            continue
        seen.add(key)
        found.append(path)
    return found


def index_sidecars(account):
    """One walk: stem -> info json and transcripts under this account."""
    found = {}
    if not real_dir(account):
        return found
    for dirpath, dirnames, filenames in os.walk(account):
        dirnames[:] = [name for name in dirnames if not name.startswith('.')]
        folder = Path(dirpath)
        if folder.name not in ('saved videos', 'saved images', 'videos', 'images'):
            continue
        for name in filenames:
            if not is_sidecar(name):
                continue
            found.setdefault(media_stem(name), []).append(folder / name)
    return found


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
    attach_full_info(grouped, names)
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
                extras = list(sidecars if index == 0 else [])
                exact = primary + '.info.json'
                if exact in name_set and exact not in extras and exact not in primaries:
                    extras.append(exact)
                claimed.add(primary)
                for extra in extras:
                    claimed.add(extra)
                info_path = info_for(folder, primary, name_set)
                info = load_info(info_path) if info_path is not None else None
                posts_by = account_folder(info) if info else ''
                if not posts_by:
                    posts_by = account_from_path(account, folder)
                found = collection_from(info) if info else None
                collection = None if found in (None, 'many') else found
                src = folder / primary
                if not posts_by:
                    saved_kept += 1
                    emit(f"keep {show(src)} (the info json does not name an account)")
                    continue
                posts_by = match_existing(account, posts_by)
                base = account / posts_by
                if collection:
                    collection = match_existing(base, collection)
                    dest = base / collection / dest_kind
                    reason = None
                else:
                    dest = base / dest_kind
                    reason = NO_COLLECTION
                remote = extra_sidecars(folder, stem, set(extras))
                if os.path.abspath(dest) == os.path.abspath(folder):
                    for path in remote:
                        move_one(path, dest, collection, reason)
                    continue
                batch = [primary, *extras]
                moved_stems[stem] = (dest, collection)
                for name in batch:
                    move_one(folder / name, dest, collection, reason)
                for path in remote:
                    move_one(path, dest, collection, reason)


def is_sidecar(name):
    lower = name.lower()
    if lower.endswith('.info.json'):
        return True
    if '.' not in name:
        return False
    return lower.rsplit('.', 1)[1] in {'txt', 'vtt', 'srt', 'json', 'description'}


def sweep_sidecars(account):
    """Move info json and transcripts still sitting apart from the media."""
    locations = {}
    for dirpath, dirnames, filenames in os.walk(account):
        dirnames[:] = [name for name in dirnames if not name.startswith('.')]
        for name in filenames:
            if media_kind(name) in ('video', 'image'):
                locations.setdefault(media_stem(name), set()).add(os.path.abspath(dirpath))
    for dirpath, dirnames, filenames in os.walk(account):
        if os.path.basename(dirpath) not in ('saved videos', 'saved images'):
            continue
        folder = Path(dirpath)
        here = os.path.abspath(folder)
        for name in filenames:
            if not is_sidecar(name):
                continue
            stem = media_stem(name)
            found = locations.get(stem) or set()
            if here in found or len(found) != 1:
                continue
            dest = Path(next(iter(found)))
            info = load_info(folder / name) if name.lower().endswith('.info.json') else None
            collection = None
            if info:
                got = collection_from(info)
                if got not in (None, 'many'):
                    collection = got
            else:
                recorded = moved_stems.get(stem)
                collection = recorded[1] if recorded else None
            move_one(folder / name, dest, collection, None if collection else NO_COLLECTION)


def remove_empties(account):
    for dirpath, _dirnames, _filenames in os.walk(account, topdown=False):
        if os.path.abspath(dirpath) == os.path.abspath(account):
            continue
        try:
            os.rmdir(dirpath)
        except OSError:
            pass


def split_collection(folder, collection):
    if not real_dir(folder):
        return
    names = list_files(folder)
    grouped = {}
    for name in names:
        grouped.setdefault(media_stem(name), []).append(name)
    attach_full_info(grouped, names)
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
    global moved, kept, saved_kept, sidecar_index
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
        sidecar_index = index_sidecars(account)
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
                nested = []
                if real_dir(child):
                    try:
                        with os.scandir(child) as scan:
                            for entry in scan:
                                if entry.name.startswith('.'):
                                    continue
                                if entry.name.casefold() in RESERVED:
                                    continue
                                path = child / entry.name
                                if real_dir(path):
                                    nested.append(path)
                    except OSError:
                        nested = []
                for sub in nested:
                    place_folder(sub / 'saved videos', account, [('video', 'saved videos')])
                    place_folder(sub / 'saved images', account, [('image', 'saved images')])
                continue
            split_collection(child, child.name)
            place_folder(child / 'saved videos', account, [('video', 'saved videos')])
            place_folder(child / 'saved images', account, [('image', 'saved images')])
        sweep_sidecars(account)
        remove_empties(account)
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
            'does not name an account.'
        )
    if moved == 0 and kept == 0 and saved_kept == 0:
        emit('No files to move.')
        emit('A saved file moves under Posts by <account>, and under a collection when the info json names one.')


main()
PY
