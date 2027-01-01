"""The list behind GET /media: every downloaded file with its title and creator.

The titles and the creators are in one .info.json for each file, and a folder
can have more than 20,000 of them (ADR-2026-12-14-vyu). So the catalog keeps
what it read in memory, and a thread reads the rest while the list is in use.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path, PurePosixPath

from server.library import (
    EVERY_KIND,
    listed_files,
    media_item,
    media_kind,
    named_status,
    relative_media,
    search_words,
    shown,
)
from server.media_label import (
    MediaLabel,
    comparable,
    label_of_file,
    label_of_name,
)

#: The most items of one answer of GET /media, and the number without a limit.
MAX_MEDIA_PAGE = 2000
#: One answer waits for at most this many info files. The thread reads the others.
MAX_READ_FOR_ANSWER = 100
#: The seconds that one walk through the folder serves a later part or a search.
LISTING_SECONDS = 60
#: The seconds that it serves a first part, so another type needs no new walk.
FIRST_PART_SECONDS = 5

Listed = tuple[Path, os.stat_result]


class MediaCatalog:
    """The files of one downloads folder, newest first, with their labels."""

    def __init__(self, downloads: Path) -> None:
        self._downloads = downloads
        self._listing: list[Listed] = []
        self._listed_at = float("-inf")
        self._walk = threading.Lock()
        #: The label of each path, with the time of the file that it belongs to.
        self._labels: dict[Path, tuple[int, MediaLabel]] = {}
        self._reader: threading.Thread | None = None
        self._reader_start = threading.Lock()

    def page(
        self,
        kinds: frozenset[str] = EVERY_KIND,
        name: str = "",
        offset: int = 0,
        limit: int = MAX_MEDIA_PAGE,
    ) -> dict:
        """At most limit files of kinds that name matches, after the newest offset ones."""
        continues = offset > 0 or bool(name)
        listing = self._files(LISTING_SECONDS if continues else FIRST_PART_SECONDS)
        files = [entry for entry in listing if media_kind(entry[0]) in kinds]
        matching = self._matching(files, search_words(comparable(name)))
        part = matching[offset : offset + limit]
        self._read(self._incomplete(part)[:MAX_READ_FOR_ANSWER])
        unread = len(self._unread(files))
        if unread:
            self._read_behind(listing)
        return {
            "items": [self._item(entry) for entry in part],
            "total": len(matching),
            "unread": unread,
        }

    def named(self, raw: str) -> dict:
        """The one media file that raw names, in the form of page; empty when it is gone."""
        path = relative_media(self._downloads, raw)
        info = named_status(path) if media_kind(path) else None
        found = [(path, info)] if info else []
        self._read(self._incomplete(found))
        items = [self._item(entry) for entry in found]
        return {"items": items, "total": len(items), "unread": 0}

    def _files(self, most_seconds: int) -> list[Listed]:
        """Every file of the folder, from a walk that is at most most_seconds old."""
        # Requests at the same time wait for one walk and share it.
        with self._walk:
            if time.monotonic() - self._listed_at > most_seconds:
                self._listing = listed_files(self._downloads, EVERY_KIND)
                self._listed_at = time.monotonic()
            return self._listing

    def _matching(self, files: list[Listed], words: list[str]) -> list[Listed]:
        """The files whose names together hold every word."""
        if not words:
            return files
        return [entry for entry in files if self._holds(entry, words)]

    def _holds(self, entry: Listed, words: list[str]) -> bool:
        searched = self._label(entry).searched
        return all(word in searched for word in words)

    def _item(self, entry: Listed) -> dict:
        return media_item(self._downloads, *entry, self._label(entry))

    def _label(self, entry: Listed) -> MediaLabel:
        """The label of the info file, or that of the path while nobody read the file."""
        return self._read_label(entry) or label_of_name(self._shown(entry))

    def _read_label(self, entry: Listed) -> MediaLabel | None:
        path, info = entry
        read_at, label = self._labels.get(path, (None, None))
        return label if read_at == info.st_mtime_ns else None

    def _unread(self, files: list[Listed]) -> list[Listed]:
        return [entry for entry in files if self._read_label(entry) is None]

    def _incomplete(self, files: list[Listed]) -> list[Listed]:
        """The unread files, and those whose info file was not there or not readable.

        yt-dlp or a move can bring the info file later than the media file.
        """
        labels = [(entry, self._read_label(entry)) for entry in files]
        return [entry for entry, label in labels if not (label and label.from_info)]

    def _read(self, files: list[Listed]) -> None:
        for entry in files:
            path, info = entry
            label = label_of_file(path, self._shown(entry))
            self._labels[path] = (info.st_mtime_ns, label)

    def _read_behind(self, listing: list[Listed]) -> None:
        """Start the thread that reads the info files of listing, unless it runs."""
        with self._reader_start:
            if self._reader is None or not self._reader.is_alive():
                self._reader = threading.Thread(
                    target=self._read_all, args=(listing,), daemon=True
                )
                self._reader.start()

    def _read_all(self, listing: list[Listed]) -> None:
        self._read(self._unread(listing))
        listed = {path for path, _info in listing}
        # A request can add a label meanwhile, so the loop runs over a copy.
        for path in set(list(self._labels)) - listed:
            self._labels.pop(path, None)

    def _shown(self, entry: Listed) -> PurePosixPath:
        return PurePosixPath(shown(self._downloads, entry[0]))
