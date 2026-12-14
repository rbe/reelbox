"""The media files, the transcripts, and the search over them (ADR-2026-12-14-vyu).

A path in a request or an answer is relative to the downloads folder, with
"/" between its parts. A path that leaves the folder is refused.
"""

from __future__ import annotations

import importlib.util
import re
import urllib.parse
from functools import cache
from pathlib import Path, PurePosixPath
from types import ModuleType

from server.subsystem import REPO_ROOT

MAX_HITS = 20
SNIPPET_CHARS = 160
MAX_MEDIA = 2000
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


def media_files(downloads: Path) -> list[Path]:
    """Video and audio files under downloads, newest first."""
    if not downloads.is_dir():
        return []
    is_media = transcriber().is_media
    found = [
        path
        for path in downloads.rglob("*")
        if path.is_file() and not path.name.startswith(".") and is_media(path)
    ]
    found.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return found[:MAX_MEDIA]


def media_item(downloads: Path, path: Path) -> dict:
    info = path.stat()
    return {
        "path": shown(downloads, path),
        "title": media_title(path),
        "size": info.st_size,
        "modified": int(info.st_mtime),
        "transcript": path.with_suffix(".txt").is_file(),
    }


def media_list(downloads: Path) -> list[dict]:
    return [media_item(downloads, path) for path in media_files(downloads)]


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


def transcript_href(media_path: str) -> str:
    """The page of one transcript, relative to the mount place of the UI package."""
    return "transcripts?path=" + urllib.parse.quote(media_path, safe="/")


def search(downloads: Path, query: str) -> list[dict]:
    """The transcripts that hold every word of query, at most MAX_HITS."""
    words = search_words(query)
    if not words:
        return []
    hits = []
    for media in media_files(downloads):
        text_file = media.with_suffix(".txt")
        if not text_file.is_file():
            continue
        text = text_file.read_text(encoding="utf-8", errors="replace")
        lower = text.lower()
        if all(word in lower for word in words):
            path = shown(downloads, media)
            hits.append(
                {
                    "title": media_title(media),
                    "text": snippet(text, words[0]),
                    "href": transcript_href(path),
                }
            )
            if len(hits) == MAX_HITS:
                break
    return hits


def model_list(models: Path) -> list[dict]:
    """The offered models, each with a flag for its weights in the cache."""
    find = transcriber().snapshot_directory
    return [
        {"name": name, "present": find(name, models) is not None}
        for name in OFFERED_MODELS
    ]
