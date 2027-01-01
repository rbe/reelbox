"""The list behind GET /media: every downloaded file with its title and creator.

An answer reads only the index (server/media_index.py), so it does not wait
for the downloads folder. One thread at a time compares the folder with the
index and then reads the new info files (ADR-2026-12-14-vyu).
"""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path, PurePosixPath

from server.library import (
    EVERY_KIND,
    TRANSCRIBED_SUFFIX,
    media_kind,
    named_status,
    relative_media,
    shown,
)
from server.media_index import (
    IndexedFile,
    InfoState,
    MediaIndex,
    search_terms,
)
from server.media_label import MediaLabel, label_of_file
from server.media_scan import INFO_SUFFIX, FolderScan, info_time

#: The most items of one answer of GET /media, and the number without a limit.
MAX_MEDIA_PAGE = 2000
#: A look at the folder that is this young serves the next opening of a page too.
LOOK_SECONDS = 30
#: Each folder is listed again after this time, for a change that its time does not show.
FULL_SCAN_SECONDS = 24 * 3600
#: An answer waits at most this long while the index has no file.
EMPTY_INDEX_SECONDS = 2
#: The info files that one write to the index keeps.
LABELS_AT_ONCE = 50
#: The fact that holds the time of the last full scan. It is missing until the first one ended.
_FULL_SCAN_AT = "full_scan_at"


class MediaCatalog:
    """The files of one downloads folder, newest first, with their labels.

    Without an index file the index is in memory.
    """

    def __init__(self, downloads: Path, index_file: Path | None = None) -> None:
        self._downloads = downloads
        self._index = MediaIndex(index_file)
        self._state = threading.Lock()
        self._working = False
        self._again = False
        self._looked_at = float("-inf")
        #: Set while nobody compares the folder with the index.
        self._looked = threading.Event()
        self._looked.set()

    def page(
        self,
        kinds: frozenset[str] = EVERY_KIND,
        name: str = "",
        offset: int = 0,
        limit: int = MAX_MEDIA_PAGE,
    ) -> dict:
        """At most limit files of kinds that name matches, after the newest offset ones."""
        try:
            return self._page(kinds, name, offset, limit)
        except sqlite3.DatabaseError as exc:
            if not is_damage(exc):
                raise
            self._rebuild()
            return self._page(kinds, name, offset, limit)

    def _page(self, kinds: frozenset[str], name: str, offset: int, limit: int) -> dict:
        if offset == 0:
            self.look()
        if self._index.is_empty():
            self._looked.wait(EMPTY_INDEX_SECONDS)
        # Read before the files: after False, the files below are complete.
        updating = not self._looked.is_set()
        unread = self._index.unread_count(kinds)
        files, total = self._index.part(kinds, search_terms(name), offset, limit)
        return {
            "items": [media_item(file) for file in files],
            "total": total,
            "unread": unread,
            "updating": updating,
        }

    def named(self, raw: str) -> dict:
        """The one media file that raw names, as it is now; empty when it is gone."""
        path = relative_media(self._downloads, raw)
        kind = media_kind(path)
        status = named_status(path) if kind else None
        items = []
        if kind and status:
            shown_path = shown(self._downloads, path)
            file = IndexedFile(
                path=shown_path,
                kind=kind,
                size=status.st_size,
                modified_ns=status.st_mtime_ns,
                transcript=kind != "image"
                and path.with_suffix(TRANSCRIBED_SUFFIX).is_file(),
                info_state=InfoState.READ,
                label=label_of_file(path, PurePosixPath(shown_path)),
            )
            items.append(media_item(file))
        return {"items": items, "total": len(items), "unread": 0, "updating": False}

    def look(self) -> None:
        """Compare the folder with the index in a thread, unless one did it just now."""
        with self._state:
            if time.monotonic() - self._looked_at <= LOOK_SECONDS:
                return
            if not self._working:
                self._start()
            elif self._looked.is_set():
                # The thread reads info files, which can take long. It looks first.
                self._want_look()

    def look_again(self) -> None:
        """Compare them also when a thread is at work, because files came just now."""
        with self._state:
            if self._working:
                self._want_look()
            else:
                self._start()

    def close(self) -> None:
        self._index.close()

    def _want_look(self) -> None:
        """Let the thread at work compare once more. Answers say so until it did."""
        self._again = True
        self._looked.clear()

    def _start(self) -> None:
        self._working = True
        self._looked.clear()
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self) -> None:
        try:
            while True:
                self._compare()
                self._read_info_files()
                with self._state:
                    if not self._again:
                        self._working = False
                        return
                    self._again = False
                    self._looked.clear()
        except Exception as exc:
            # The next opening of the page starts a new thread. The text of exc
            # can hold a path, so the line names only its type.
            print(
                f"reelbox-http: the media index was not updated ({type(exc).__name__}).",
                flush=True,
            )
            with self._state:
                self._working = self._again = False
                self._looked_at = time.monotonic()
                self._looked.set()
            if is_damage(exc):
                self._rebuild()

    def _compare(self) -> None:
        """Bring the index to the state of the folder."""
        started = time.monotonic()
        last_full = float(self._index.fact(_FULL_SCAN_AT) or 0)
        full = abs(time.time() - last_full) > FULL_SCAN_SECONDS
        count = FolderScan(self._downloads, self._index, full).run()
        if full:
            self._index.set_fact(_FULL_SCAN_AT, str(time.time()))
        with self._state:
            self._looked_at = time.monotonic()
            self._looked.set()
        print(
            f"reelbox-http: checked {count.checked} folders and listed {count.listed} "
            f"in {time.monotonic() - started:.1f} s: {count.changed} files new or "
            f"changed, {count.gone} gone, "
            f"{count.skipped} not readable.",
            flush=True,
        )

    def _read_info_files(self) -> None:
        """Read the titles and the creators that the index does not have, newest first."""
        while not self._again and (paths := self._index.unread(LABELS_AT_ONCE)):
            self._index.set_labels({path: self._read_label(path) for path in paths})

    def _read_label(self, path: str) -> tuple[MediaLabel, int]:
        """The label from the info file of path, and the time of that file."""
        media = self._downloads / path
        # The time comes first, so a newer info file is read again.
        time_of_info = info_time(media.with_suffix(INFO_SUFFIX))
        return label_of_file(media, PurePosixPath(path)), time_of_info

    def _rebuild(self) -> None:
        """Empty a damaged index and fill it again."""
        print("reelbox-http: the media index was damaged and starts again.", flush=True)
        self._index.rebuild()
        self.look_again()


def is_damage(exc: Exception) -> bool:
    """True for a damaged index. A full disk or a busy file is an OperationalError."""
    return type(exc) is sqlite3.DatabaseError


def media_item(file: IndexedFile) -> dict:
    item = {
        "path": file.path,
        "title": file.label.title,
        "kind": file.kind,
        "size": file.size,
        "modified": max(0, file.modified_ns // 10**9),
        "transcript": file.transcript,
    }
    return item | ({"creator": file.label.creator} if file.label.creator else {})
