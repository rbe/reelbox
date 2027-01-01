"""Finds what changed in the downloads folder since the index was written.

A folder gets a new time when a file in it is added, removed, or renamed. So
reelbox asks for the time of each known folder, and lists only the folders
with another time. A full scan lists every folder (ADR-2026-12-14-vyu).
"""

from __future__ import annotations

import errno
import os
import stat
import time
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from server.library import TRANSCRIBED_SUFFIX, media_kind
from server.media_index import (
    LOOK_AGAIN,
    FolderChange,
    IndexedFile,
    InfoState,
    MediaIndex,
)
from server.media_label import label_of_name

#: A folder that changed so short before the look can change again with the same time.
_FRESH_FOLDER_NS = 60 * 10**9
#: yt-dlp sets the time of a file after it gave the file its name. That changes
#: no folder, so a file this new is asked again with each look into its folder.
_FRESH_FILE_NS = 24 * 3600 * 10**9
#: The greatest whole number of SQLite.
_GREATEST_NUMBER = 2**63 - 1
INFO_SUFFIX = ".info.json"
#: The folders that one write keeps, and the seconds after which it comes anyway.
_MOST_CHANGES = 500
_MOST_SECONDS = 1.0


@dataclass
class ScanCount:
    """What one scan did, for its log line."""

    checked: int = 0
    listed: int = 0
    changed: int = 0
    gone: int = 0
    #: The folders and the files that nobody could read.
    skipped: int = 0


class FolderScan:
    """One scan of downloads against index."""

    def __init__(self, downloads: Path, index: MediaIndex, full: bool) -> None:
        self._downloads = downloads
        self._index = index
        self._full = full
        self._known = index.folders()
        self.count = ScanCount()

    def run(self) -> ScanCount:
        """Write each difference to the index, a part at a time."""
        waiting: list[FolderChange] = []
        written_at = time.monotonic()
        for change in self._changes():
            waiting.append(change)
            self.count.changed += len(change.changed)
            self.count.gone += len(change.gone)
            late = time.monotonic() - written_at > _MOST_SECONDS
            if late or len(waiting) >= _MOST_CHANGES:
                self._index.apply(waiting)
                waiting, written_at = [], time.monotonic()
        if waiting:
            self._index.apply(waiting)
        return self.count

    def _changes(self) -> Iterator[FolderChange]:
        """The change of each known folder, and of each folder in one that changed."""
        todo = ["", *(folder for folder in self._known if folder)]
        seen = set(todo)
        while todo:
            folder = todo.pop()
            self.count.checked += 1
            try:
                change = self._change_of(folder)
            except OSError:
                # One folder that nobody can read must not stop the others. It
                # keeps what the index has, and the next scan tries again.
                self.count.skipped += 1
                continue
            if change is None:
                continue
            new = [name for name in change.folders if name not in seen]
            todo.extend(new)
            seen.update(new)
            yield change

    def _change_of(self, folder: str) -> FolderChange | None:
        """The change of one folder, or None when it has the time that the index knows."""
        modified_ns = folder_time(self._downloads / folder)
        if modified_ns is None:
            return FolderChange(folder, None) if folder in self._known else None
        if modified_ns == self._known.get(folder) and not self._full:
            return None
        return self._look_into(folder, modified_ns)

    def _look_into(self, folder: str, modified_ns: int) -> FolderChange:
        self.count.listed += 1
        skipped_before = self.count.skipped
        now = time.time_ns()
        with os.scandir(self._downloads / folder) as listing:
            entries = {entry.name: entry for entry in listing if encodable_name(entry)}
        known = self._index.files_of(folder)
        found = [
            file
            for entry in entries.values()
            if (file := self._file(folder, entry, entries, known, now))
        ]
        paths = {file.path for file in found}
        fresh = now - modified_ns < _FRESH_FOLDER_NS
        skipped = self.count.skipped > skipped_before
        return FolderChange(
            folder=folder,
            modified_ns=LOOK_AGAIN if fresh or skipped else modified_ns,
            changed=[file for file in found if file != known.get(file.path)],
            gone=[path for path in known if path not in paths],
            folders=[
                joined(folder, name)
                for name, entry in entries.items()
                if entry.is_dir(follow_symlinks=False)
            ],
        )

    def _file(
        self,
        folder: str,
        entry: os.DirEntry,
        entries: dict[str, os.DirEntry],
        known: dict[str, IndexedFile],
        now: int,
    ) -> IndexedFile | None:
        """The media file of entry as it is now, or None for any other entry."""
        name = PurePosixPath(entry.name)
        kind = None if entry.name.startswith(".") else media_kind(name)
        if kind is None:
            return None
        path = joined(folder, entry.name)
        before = known.get(path)
        info = entries.get(name.with_suffix(INFO_SUFFIX).name)
        now_known = {
            "transcript": kind != "image"
            and name.with_suffix(TRANSCRIBED_SUFFIX).name in entries,
            "file_number": file_number(entry),
            "info_number": file_number(info) if info else 0,
        }
        if before and not self._full and keeps_status(before, now_known, now):
            state = info_state(before, info, True, False)
            return labeled(replace(before, **now_known), before, state)
        try:
            status = regular_status(entry)
        except OSError:
            self.count.skipped += 1
            return before
        if status is None:
            return None
        file = IndexedFile(
            path=path,
            kind=kind,
            size=status.st_size,
            modified_ns=storable_time(status.st_mtime_ns),
            info_state=InfoState.UNREAD,
            label=label_of_name(PurePosixPath(path)),
            **now_known,
        )
        same = before is not None and (
            (before.size, before.modified_ns) == (file.size, file.modified_ns)
        )
        state = info_state(before, info, same, self._full)
        return labeled(file, before, state)


def keeps_status(before: IndexedFile, now_known: dict[str, int], now: int) -> bool:
    """True for an older file that is still the same one, so nobody asks for its size."""
    return (
        before.file_number == now_known["file_number"]
        and now - before.modified_ns > _FRESH_FILE_NS
    )


def labeled(
    file: IndexedFile, before: IndexedFile | None, state: InfoState
) -> IndexedFile:
    """file with the label of before while the state of its info file is the same."""
    if before is not None and state is before.info_state:
        return replace(
            file,
            info_state=state,
            label=before.label,
            info_modified_ns=before.info_modified_ns,
        )
    return replace(
        file, info_state=state, label=label_of_name(PurePosixPath(file.path))
    )


def info_state(
    before: IndexedFile | None, info: os.DirEntry | None, same_file: bool, full: bool
) -> InfoState:
    """What reelbox knows about the info file after a look into the folder."""
    if info is None:
        return InfoState.MISSING
    if before is None or not same_file or not same_info(before, info):
        return InfoState.UNREAD
    if full and before.info_state is InfoState.NOT_USABLE:
        return InfoState.UNREAD
    return before.info_state


def same_info(before: IndexedFile, info: os.DirEntry) -> bool:
    """True when info is the info file that reelbox knows.

    A mounted folder can give a file another number after a restart, so the
    time of the info file decides then.
    """
    if before.info_number == file_number(info):
        return True
    return before.info_modified_ns == info_time(info)


def info_time(info: os.DirEntry | Path) -> int:
    """The time of an info file, or 0 when nobody can read it."""
    try:
        return storable_time(info.stat().st_mtime_ns)
    except OSError:
        return 0


def file_number(entry: os.DirEntry) -> int:
    """The inode number of entry in the range that SQLite can hold, and never 0."""
    return (entry.inode() & _GREATEST_NUMBER) or 1


def storable_time(modified_ns: int) -> int:
    """modified_ns in the range that SQLite can hold."""
    return max(-_GREATEST_NUMBER, min(modified_ns, _GREATEST_NUMBER))


def folder_time(path: Path) -> int | None:
    """The time of the folder path, or None when it is no folder or is gone."""
    try:
        status = path.stat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    return storable_time(status.st_mtime_ns) if stat.S_ISDIR(status.st_mode) else None


def regular_status(entry: os.DirEntry) -> os.stat_result | None:
    """The status of a file, or None when entry is no file or is gone."""
    try:
        return entry.stat() if entry.is_file() else None
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP):
            return None
        raise


def encodable_name(entry: os.DirEntry) -> bool:
    """False for a name that is no UTF-8, because no JSON answer can hold it."""
    return not any("\ud800" <= character <= "\udfff" for character in entry.name)


def joined(folder: str, name: str) -> str:
    return f"{folder}/{name}" if folder else name
