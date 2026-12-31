"""The downloaded files, the transcripts, and the search over them (ADR-2026-12-14-vyu).

A path in a request or an answer is relative to the downloads folder, with
"/" between its parts. A path that leaves the folder is refused.
"""

from __future__ import annotations

import errno
import importlib.util
import os
import re
import stat
import urllib.parse
from datetime import date, datetime
from functools import cache
from pathlib import Path, PurePosixPath
from types import ModuleType

from server.origin import record_origin
from server.subsystem import REPO_ROOT

MAX_HITS = 20
#: The most items of GET /timeline (rule 14 of rbe/orgme-contract).
MAX_TIMELINE_ITEMS = 200
SNIPPET_CHARS = 160
#: The most items of one answer of GET /media, and the number without a limit.
MAX_MEDIA_PAGE = 2000
#: GET /search reads the transcripts of this many files, the newest ones.
MAX_SEARCHED = 2000
#: Suffixes of the video files. Every other suffix of MEDIA_SUFFIXES of the
#: image program is audio.
VIDEO_SUFFIXES = frozenset({".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi"})
#: Suffixes of the images that a download can bring.
IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif"})
#: The kinds of file that the Downloads page lists.
EVERY_KIND = frozenset({"video", "audio", "image"})
#: The content type of each suffix that GET /media/file sends.
CONTENT_TYPES = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
    ".avi": "video/x-msvideo",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".aac": "audio/aac",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".txt": "text/plain; charset=utf-8",
    ".vtt": "text/vtt; charset=utf-8",
}
#: Suffixes of the transcript files that server/image/transcribe.py writes
#: beside a video or audio file.
TRANSCRIPT_SUFFIXES = (".txt", ".vtt")
#: Whisper models that the page offers, smallest first.
OFFERED_MODELS = ("tiny", "base", "small", "medium", "large-v3", "turbo")


class PathRefused(ValueError):
    """A path leaves the downloads folder, or names no file of the right kind."""


@cache
def transcriber() -> ModuleType:
    """server/image/transcribe.py, the program of the image, as a module."""
    path = REPO_ROOT / "server" / "image" / "transcribe.py"
    spec = importlib.util.spec_from_file_location("reelbox_transcribe", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def relative_media(downloads: Path, raw: str) -> Path:
    """The file that raw names inside downloads, or PathRefused."""
    parts = PurePosixPath(raw.strip())
    if not raw.strip() or parts.is_absolute() or ".." in parts.parts:
        raise PathRefused("The path must be relative to the downloads folder.")
    path = downloads / Path(*parts.parts)
    root = downloads.resolve()
    try:
        path.resolve().relative_to(root)
    except ValueError as exc:
        raise PathRefused("The path must stay inside the downloads folder.") from exc
    return path


def shown(downloads: Path, path: Path) -> str:
    return path.relative_to(downloads).as_posix()


def media_title(path: Path) -> str:
    """The file name without its suffix and without the id in brackets."""
    return re.sub(r"\s*\[[^\]]+\]$", "", path.stem) or path.stem


def media_kind(path: Path) -> str | None:
    """video, audio, or image by the suffix of path; None for any other file."""
    suffix = path.suffix.lower()
    if suffix in VIDEO_SUFFIXES:
        return "video"
    if suffix in transcriber().MEDIA_SUFFIXES:
        return "audio"
    if suffix in IMAGE_SUFFIXES:
        return "image"
    return None


def file_status(path: Path) -> os.stat_result | None:
    """The status of the file path, or None when it is no file or is gone.

    yt-dlp removes its temporary files while a request reads the folder.
    """
    try:
        info = path.stat()
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP):
            return None
        raise
    return info if stat.S_ISREG(info.st_mode) else None


def listed_files(
    downloads: Path, kinds: frozenset[str]
) -> list[tuple[Path, os.stat_result]]:
    """The files of kinds under downloads with their status, newest first."""
    if not downloads.is_dir():
        return []
    named = (
        path
        for path in downloads.rglob("*")
        if not path.name.startswith(".") and media_kind(path) in kinds
    )
    found = [(path, info) for path in named if (info := file_status(path))]
    # The path decides between files of the same time, so each part of the list
    # has the same order.
    found.sort(key=lambda entry: (-entry[1].st_mtime, entry[0]))
    return found


def downloaded_files(downloads: Path, kinds: frozenset[str]) -> list[Path]:
    """The paths of listed_files."""
    return [path for path, _info in listed_files(downloads, kinds)]


def media_item(downloads: Path, path: Path, info: os.stat_result) -> dict:
    kind = media_kind(path)
    return {
        "path": shown(downloads, path),
        "title": media_title(path),
        "kind": kind,
        "size": info.st_size,
        "modified": int(info.st_mtime),
        "transcript": kind != "image" and path.with_suffix(".txt").is_file(),
    }


def media_page(
    downloads: Path,
    kinds: frozenset[str] = EVERY_KIND,
    offset: int = 0,
    limit: int = MAX_MEDIA_PAGE,
) -> dict:
    """At most limit files of kinds after the newest offset files, and the number of all."""
    files = listed_files(downloads, kinds)
    return {
        "items": [
            media_item(downloads, path, info)
            for path, info in files[offset : offset + limit]
        ],
        "total": len(files),
    }


def named_status(path: Path) -> os.stat_result | None:
    """file_status of a path from a request; no file has a name that is too long."""
    try:
        return file_status(path)
    except OSError as exc:
        if exc.errno == errno.ENAMETOOLONG:
            return None
        raise


def media_named(downloads: Path, raw: str) -> dict:
    """The one media file that raw names, in the form of media_page; empty when it is gone."""
    path = relative_media(downloads, raw)
    info = named_status(path) if media_kind(path) else None
    items = [media_item(downloads, path, info)] if info else []
    return {"items": items, "total": len(items)}


def downloaded_file(downloads: Path, raw: str) -> Path:
    """The video, audio, image, or transcript file that raw names, for GET /media/file."""
    path = relative_media(downloads, raw)
    if media_kind(path) is None and not is_transcript(path):
        raise PathRefused(
            "The path must name a video, audio, image, or transcript file."
        )
    if not path.is_file():
        raise FileNotFoundError(raw)
    return path


def is_transcript(path: Path) -> bool:
    """True when path is a .txt or .vtt file beside a video or audio file of the same stem."""
    if path.suffix.lower() not in TRANSCRIPT_SUFFIXES or not path.parent.is_dir():
        return False
    return any(
        sibling.stem == path.stem and media_kind(sibling) in {"video", "audio"}
        for sibling in path.parent.iterdir()
    )


def content_type(path: Path) -> str:
    return CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")


def transcript_text(downloads: Path, raw: str) -> dict:
    """The transcript of the media file that raw names."""
    media = relative_media(downloads, raw)
    text_file = media.with_suffix(".txt")
    if not text_file.is_file():
        raise FileNotFoundError(raw)
    return {
        "path": shown(downloads, media),
        "title": media_title(media),
        "text": text_file.read_text(encoding="utf-8", errors="replace"),
    }


def search_words(query: str) -> list[str]:
    return [word for word in query.lower().split() if word]


def snippet(text: str, word: str) -> str:
    """About SNIPPET_CHARS characters of text around the first match of word."""
    flat = " ".join(text.split())
    at = flat.lower().find(word)
    start = max(0, at - SNIPPET_CHARS // 2)
    part = flat[start : start + SNIPPET_CHARS]
    return (
        ("…" if start else "")
        + part
        + ("…" if start + SNIPPET_CHARS < len(flat) else "")
    )


def download_href(media_path: str) -> str:
    """The page of one downloaded file, relative to the mount place of the UI package."""
    return "downloads?path=" + urllib.parse.quote(media_path, safe="/")


def transcript_of(path: Path) -> str:
    """The transcript text of a video or audio file, or "" when it has none."""
    text_file = path.with_suffix(".txt")
    if media_kind(path) == "image" or not text_file.is_file():
        return ""
    try:
        return text_file.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        # The file is gone since the check above, so it has no transcript.
        return ""


def search_hit(downloads: Path, path: Path, words: list[str]) -> dict | None:
    """The hit of one file when its title and transcript hold every word."""
    title = media_title(path)
    text = transcript_of(path)
    searched = f"{title}\n{text}".lower()
    if not all(word in searched for word in words):
        return None
    shown_path = shown(downloads, path)
    in_text = [word for word in words if word in text.lower()]
    return {
        "title": title,
        "text": snippet(text, in_text[0]) if in_text else shown_path,
        "href": download_href(shown_path),
    }


def search(downloads: Path, query: str) -> list[dict]:
    """The files of the newest MAX_SEARCHED that hold every word of query, at most MAX_HITS."""
    words = search_words(query)
    if not words:
        return []
    hits = []
    for path in downloaded_files(downloads, EVERY_KIND)[:MAX_SEARCHED]:
        hit = search_hit(downloads, path, words)
        if hit is not None:
            hits.append(hit)
            if len(hits) == MAX_HITS:
                break
    return hits


def download_day(info: os.stat_result) -> date:
    """The day on which the file came, in the local time of the machine."""
    return datetime.fromtimestamp(info.st_mtime).date()


def timeline_item(downloads: Path, path: Path, day: date) -> dict:
    shown_path = shown(downloads, path)
    return {
        "date": day.isoformat(),
        "title": media_title(path),
        "text": shown_path,
        "href": download_href(shown_path),
    }


def timeline(downloads: Path, first: date, last: date) -> list[dict]:
    """The downloaded files of the days first to last, newest first, at most MAX_TIMELINE_ITEMS."""
    items = []
    for path, info in listed_files(downloads, EVERY_KIND):
        day = download_day(info)
        if first <= day <= last:
            items.append(timeline_item(downloads, path, day))
            if len(items) == MAX_TIMELINE_ITEMS:
                break
    return items


def file_href(downloads: Path, path: Path) -> str:
    """The route of the API that answers the bytes of path."""
    return "/media/file?path=" + urllib.parse.quote(shown(downloads, path), safe="/")


def export_file(downloads: Path, path: Path, info: os.stat_result) -> dict:
    return {
        "name": path.name,
        "href": file_href(downloads, path),
        "size": info.st_size,
    }


def export_transcripts(downloads: Path, media: Path) -> list[dict]:
    """The transcripts beside media, each with the name of the file that it is of."""
    if media_kind(media) == "image":
        return []
    beside = [media.with_suffix(suffix) for suffix in TRANSCRIPT_SUFFIXES]
    return [
        {**export_file(downloads, path, info), "transcriptOf": media.name}
        for path in beside
        if (info := file_status(path))
    ]


def export_record(downloads: Path, raw: str) -> dict:
    """The downloaded file that raw names, its transcripts, and its origin, for GET /export."""
    media = relative_media(downloads, raw)
    if media_kind(media) is None:
        raise PathRefused("The path must name a video, audio, or image file.")
    info = file_status(media)
    if info is None:
        raise FileNotFoundError(raw)
    record = {
        "title": media_title(media),
        "files": [
            export_file(downloads, media, info),
            *export_transcripts(downloads, media),
        ],
    }
    origin = record_origin(media)
    return {**record, "origin": origin} if origin else record


def model_list(models: Path) -> list[dict]:
    """The offered models, each with a flag for its weights in the cache."""
    find = transcriber().snapshot_directory
    return [
        {"name": name, "present": find(name, models) is not None}
        for name in OFFERED_MODELS
    ]
