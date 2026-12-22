"""What a sync of saved posts reads, and its yt-dlp command (ADR-2026-12-14-vyu).

The folders, the archives, and the options are those of the commands
instagram-saved and youtube-saved of ./reelbox, so a file that one of them
downloaded is not downloaded again.
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from server.allowed_hosts import url_host
from server.job_commands import Command, download_archive, jar_copy
from server.library import media_kind
from server.subsystem import REPO_ROOT, Folders

DEFAULT_LIMIT = 50
DEFAULT_INCLUDE = "all"
MAX_COLLECTION_LENGTH = 200
#: Without this, yt-dlp only warns when a page of a YouTube list is incomplete.
WHOLE_LIST_OPTIONS = ("--extractor-args", "youtube:raise_incomplete_data=1")
#: yt-dlp prints this line for each file that it has finished.
NEW_FILE_LINE = "[reelbox] new file "

_USERNAME = re.compile(r"[A-Za-z0-9._]{1,30}")
_UNPRINTABLE = re.compile(r"[\x00-\x1f\x7f\ud800-\udfff]")
# The playlist ids that youtube_playlist_id of ./reelbox accepts.
_PLAYLIST_ID = re.compile(
    r"(?:WL|LL|LM|(?:PL|EC|UU|FL|RD|UL|TL|PU|LL)[0-9A-Za-z_-]{10,}|OLAK5uy_[0-9A-Za-z_-]{10,})"
)
_PLAYLIST_HOSTS = (
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
)
_NAMED_PLAYLISTS = {"watch-later": "WL", "liked": "LL"}
_PLAYLIST_FOLDERS = {"WL": "watch-later", "LL": "liked"}
#: The lists that YouTube shows only to the logged-in account.
_PRIVATE_PLAYLISTS = frozenset({"WL", "LL", "LM"})
# yt-dlp.conf ends a file name with the video id in brackets.
_YOUTUBE_FILE = re.compile(r"\[([0-9A-Za-z_-]{11})\]$")
_FIELDS = {
    "instagram": {"username", "collection", "include"},
    "youtube": {"playlist"},
}
_COMMON_FIELDS = {"source", "limit"}


class SyncRefused(ValueError):
    """The request names no saved list. The text is for a person."""


@dataclass(frozen=True)
class SavedList:
    """One list of saved posts: its address, its options, and where files go."""

    provider: str
    title: str
    url: str
    #: The output template below the downloads folder.
    output: str
    options: tuple[str, ...]
    needs_login: bool
    limit: int
    #: Options that ./reelbox does not set itself.
    list_options: tuple[str, ...] = ()
    #: The INCLUDE mode of the Instagram commands of ./reelbox.
    include: str | None = None


def saved_list(body: dict[str, Any]) -> SavedList:
    """The list that the body of POST /jobs/sync names."""
    source = body["source"]
    refused = sorted(set(body) - _FIELDS[source] - _COMMON_FIELDS)
    if refused:
        raise SyncRefused(f"The source {source} does not take {', '.join(refused)}.")
    if source == "instagram":
        return instagram_list(body)
    return youtube_list(body)


def instagram_list(body: dict[str, Any]) -> SavedList:
    username = body.get("username", "").strip().removeprefix("@")
    if not _USERNAME.fullmatch(username) or not username.strip("."):
        raise SyncRefused("Give the Instagram username of your login in username.")
    collection = collection_name(body)
    include = body.get("include", DEFAULT_INCLUDE)
    url = f"https://www.instagram.com/{username}/saved/"
    folder = "instagram/%(playlist_id)s/Posts by %(channel|unknown)s/"
    if collection:
        url += "?" + urllib.parse.urlencode(
            {"collection": collection}, quote_via=urllib.parse.quote
        )
        folder += "%(list_name)s/%(playlist_title)s/"
    else:
        folder += "%(playlist_title,saved)s/"
    options = ("--extractor-args", f"instagramsaved:include={include}")
    if include != "all":
        options += ("--merge-output-format", "mp4", "--embed-metadata")
    return SavedList(
        provider="instagram",
        title=f"Instagram: {username}" + (f", {collection}" if collection else ""),
        url=url,
        output=folder + "%(uploader|unknown)s - %(id)s.%(ext)s",
        options=options,
        needs_login=True,
        limit=body.get("limit", DEFAULT_LIMIT),
        include=include,
    )


def collection_name(body: dict[str, Any]) -> str:
    collection = body.get("collection", "").strip()
    if len(collection) > MAX_COLLECTION_LENGTH or _UNPRINTABLE.search(collection):
        raise SyncRefused("The collection is not the name of an Instagram collection.")
    return collection


def youtube_list(body: dict[str, Any]) -> SavedList:
    playlist = playlist_id(body.get("playlist", "watch-later").strip())
    folder = _PLAYLIST_FOLDERS.get(playlist, playlist)
    return SavedList(
        provider="youtube",
        title=f"YouTube: {folder}",
        url=f"https://www.youtube.com/playlist?list={playlist}",
        output=f"youtube/{folder}/videos/%(title).80B [%(id)s].%(ext)s",
        options=("--merge-output-format", "mp4", "--embed-metadata"),
        list_options=WHOLE_LIST_OPTIONS,
        needs_login=playlist in _PRIVATE_PLAYLISTS,
        limit=body.get("limit", DEFAULT_LIMIT),
    )


def playlist_id(playlist: str) -> str:
    """The id of watch-later, of liked, of an id, or of a playlist address."""
    found = _NAMED_PLAYLISTS.get(playlist, playlist)
    if url_host(playlist) in _PLAYLIST_HOSTS:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(playlist).query)
        found = query.get("list", [""])[0]
    if not _PLAYLIST_ID.fullmatch(found):
        raise SyncRefused(
            "Give watch-later, liked, or the address of a YouTube playlist in playlist."
        )
    return found


def limit_options(limit: int) -> list[str]:
    """Stop after limit new files. A file of the archive does not count.

    --lazy-playlist reads the next page only when it is needed.
    """
    return [
        "--max-downloads",
        str(limit),
        "--lazy-playlist",
        "--no-quiet",
        "--progress",
        "--print",
        f"after_move:{NEW_FILE_LINE}%(id)s",
    ]


def known_files(folders: Folders, provider: str) -> Path:
    """The archive of provider, with the YouTube files of earlier downloads."""
    archive = download_archive(folders, provider)
    if provider == "youtube":
        remember_youtube_files(folders.downloads, archive)
    return archive


def pod_sync(folders: Folders, saved: SavedList) -> Command:
    archive = known_files(folders, saved.provider)
    cookies, cleanup = jar_copy(folders.jar(saved.provider))
    return Command(
        argv=[
            "yt-dlp",
            "--output",
            f"{folders.downloads}/{saved.output}",
            "--download-archive",
            str(archive),
            "--ignore-errors",
            "--sleep-requests",
            "2",
            *saved.options,
            *saved.list_options,
            *limit_options(saved.limit),
            *cookies,
            "--",
            saved.url,
        ],
        cleanup=cleanup,
    )


def host_sync(folders: Folders, saved: SavedList) -> Command:
    """The same list through ./reelbox, which sets the folders and the archive."""
    known_files(folders, saved.provider)
    return Command(
        argv=[
            str(REPO_ROOT / "reelbox"),
            f"{saved.provider}-saved",
            saved.url,
            *saved.list_options,
            *limit_options(saved.limit),
        ],
        env={"INCLUDE": saved.include} if saved.include else {},
    )


def remember_youtube_files(downloads: Path, archive: Path) -> None:
    """Add the YouTube files that an earlier download left out of the archive.

    POST /jobs/download wrote no YouTube archive before version 1.5.0.
    """
    known = archive.read_text(encoding="utf-8").split("\n") if archive.exists() else []
    lines = {f"youtube {video}" for video in youtube_ids(downloads)}
    missing = sorted(lines - set(known))
    if missing:
        with archive.open("a", encoding="utf-8") as out:
            out.write("\n".join(missing) + "\n")


def youtube_ids(downloads: Path) -> set[str]:
    """The video ids of the media files below the folders Youtube and youtube."""
    folders = [path for path in downloads.iterdir() if path.name.lower() == "youtube"]
    return {
        match.group(1)
        for folder in folders
        for path in folder.rglob("*")
        if media_kind(path) and (match := _YOUTUBE_FILE.search(path.stem))
    }
