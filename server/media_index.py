"""The SQLite file that holds the list of downloads (ADR-2026-12-14-vyu).

It is an index only. The files in the downloads folder are the original, so
reelbox can delete this file and build it again at any time.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path

from server.media_label import MediaLabel, comparable

#: Raise it with each change of _SCHEMA. An index of another version is built again.
SCHEMA_VERSION = 1
#: The time of a folder that the next scan must list again.
LOOK_AGAIN = 0
#: The search index holds pieces of 3 characters, so it cannot find a shorter word.
_SHORTEST_INDEXED_WORD = 3
_IN_MEMORY = ":memory:"
_SCHEMA = """
CREATE TABLE fact(name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE folder(path TEXT PRIMARY KEY, modified_ns INTEGER NOT NULL);
CREATE TABLE media(
  id INTEGER PRIMARY KEY,
  path TEXT NOT NULL UNIQUE,
  folder TEXT NOT NULL,
  kind TEXT NOT NULL,
  size INTEGER NOT NULL,
  modified_ns INTEGER NOT NULL,
  transcript INTEGER NOT NULL,
  title TEXT NOT NULL,
  creator TEXT NOT NULL,
  searched TEXT NOT NULL,
  info_state INTEGER NOT NULL,
  file_number INTEGER NOT NULL,
  info_number INTEGER NOT NULL,
  info_modified_ns INTEGER NOT NULL
);
CREATE INDEX media_newest ON media(modified_ns DESC, path);
CREATE INDEX media_newest_of_kind ON media(kind, modified_ns DESC, path);
CREATE INDEX media_of_folder ON media(folder);
CREATE INDEX media_unread ON media(modified_ns DESC, kind) WHERE info_state = 0;
CREATE VIRTUAL TABLE media_name USING fts5(
  searched, content='media', content_rowid='id', tokenize='trigram'
);
CREATE TRIGGER media_added AFTER INSERT ON media BEGIN
  INSERT INTO media_name(rowid, searched) VALUES (new.id, new.searched);
END;
CREATE TRIGGER media_gone AFTER DELETE ON media BEGIN
  INSERT INTO media_name(media_name, rowid, searched)
  VALUES ('delete', old.id, old.searched);
END;
CREATE TRIGGER media_renamed AFTER UPDATE OF searched ON media
WHEN old.searched IS NOT new.searched BEGIN
  INSERT INTO media_name(media_name, rowid, searched)
  VALUES ('delete', old.id, old.searched);
  INSERT INTO media_name(rowid, searched) VALUES (new.id, new.searched);
END;
"""


class InfoState(IntEnum):
    """What reelbox knows about the info file of one media file."""

    UNREAD = 0
    READ = 1
    MISSING = 2
    NOT_USABLE = 3


@dataclass(frozen=True)
class IndexedFile:
    """One media file as the index holds it. path is relative to the downloads folder."""

    path: str
    kind: str
    size: int
    modified_ns: int
    transcript: bool
    info_state: InfoState
    label: MediaLabel
    #: The inode numbers of the file and of its info file. Another number says
    #: that another file can be under the same name. 0 is no info file.
    file_number: int = 0
    info_number: int = 0
    #: The time of the info file when reelbox read it.
    info_modified_ns: int = 0


@dataclass(frozen=True)
class FolderChange:
    """What a look into one folder found. changed holds new files too."""

    folder: str
    #: None when the folder is gone.
    modified_ns: int | None
    changed: list[IndexedFile] = field(default_factory=list)
    gone: list[str] = field(default_factory=list)
    #: The folders in this one.
    folders: list[str] = field(default_factory=list)


class MediaIndex:
    """The index file, or an index in memory when file is None or cannot be used.

    One connection serves every thread, one call after the other.
    """

    def __init__(self, file: Path | None) -> None:
        self._file = file
        self._lock = threading.RLock()
        self._db = self._opened()

    def part(
        self, kinds: Iterable[str], words: list[str], offset: int, limit: int
    ) -> tuple[list[IndexedFile], int]:
        """The files of kinds whose names hold every word, newest first, and their number."""
        where, values = _condition(kinds, words)
        with self._lock:
            rows = self._db.execute(
                f"SELECT * FROM media WHERE {where}"
                " ORDER BY modified_ns DESC, path LIMIT ? OFFSET ?",
                (*values, limit, offset),
            ).fetchall()
            total = self._db.execute(
                f"SELECT count(*) FROM media WHERE {where}", values
            ).fetchone()[0]
        return [_indexed_file(row) for row in rows], total

    def is_empty(self) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM media LIMIT 1").fetchone() is None

    def unread_count(self, kinds: Iterable[str]) -> int:
        where, values = _condition(kinds, [])
        with self._lock:
            return self._db.execute(
                "SELECT count(*) FROM media INDEXED BY media_unread"
                f" WHERE info_state = 0 AND {where}",
                values,
            ).fetchone()[0]

    def unread(self, limit: int) -> list[str]:
        """The newest files whose info file nobody has read."""
        with self._lock:
            rows = self._db.execute(
                "SELECT path FROM media INDEXED BY media_unread WHERE info_state = 0"
                " ORDER BY modified_ns DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [row["path"] for row in rows]

    def folders(self) -> dict[str, int]:
        """The time of each known folder when reelbox looked into it."""
        with self._lock:
            rows = self._db.execute("SELECT path, modified_ns FROM folder").fetchall()
        return {row["path"]: row["modified_ns"] for row in rows}

    def files_of(self, folder: str) -> dict[str, IndexedFile]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM media WHERE folder = ?", (folder,)
            ).fetchall()
        return {row["path"]: _indexed_file(row) for row in rows}

    def fact(self, name: str) -> str:
        """A value that set_fact kept, or ""."""
        with self._lock:
            row = self._db.execute(
                "SELECT value FROM fact WHERE name = ?", (name,)
            ).fetchone()
        return row["value"] if row else ""

    def set_fact(self, name: str, value: str) -> None:
        with self._writing() as db:
            db.execute("INSERT OR REPLACE INTO fact VALUES (?, ?)", (name, value))

    def apply(self, changes: list[FolderChange]) -> None:
        """Keep the changes of the folders together, or none of them."""
        with self._writing() as db:
            for change in changes:
                _apply(db, change)

    def set_labels(self, labels: dict[str, tuple[MediaLabel, int]]) -> None:
        """Keep what the info files of these paths gave, with the time of each info file."""
        rows = [
            (
                label.title,
                label.creator,
                label.searched,
                InfoState.READ if label.from_info else InfoState.NOT_USABLE,
                info_modified_ns,
                path,
            )
            for path, (label, info_modified_ns) in labels.items()
        ]
        with self._writing() as db:
            db.executemany(
                "UPDATE media SET title = ?, creator = ?, searched = ?, info_state = ?,"
                " info_modified_ns = ?"
                " WHERE path = ?",
                rows,
            )

    def rebuild(self) -> None:
        """Start again with an empty index, because the file is damaged."""
        with self._lock:
            self._db.close()
            self._delete_file()
            self._db = self._opened()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @contextmanager
    def _writing(self) -> Iterator[sqlite3.Connection]:
        with self._lock, self._db:
            yield self._db

    def _opened(self) -> sqlite3.Connection:
        """The connection to the file. Without a usable file the index is in memory."""
        if self._file is None:
            return _connected(_IN_MEMORY)
        try:
            return self._opened_file(self._file)
        except (sqlite3.Error, OSError) as exc:
            print(
                f"reelbox-http: the media index is in memory only ({type(exc).__name__}).",
                flush=True,
            )
            return _connected(_IN_MEMORY)

    def _opened_file(self, file: Path) -> sqlite3.Connection:
        _create_private(file)
        try:
            return _connected(str(file))
        except sqlite3.OperationalError:
            # Another process uses the file, or the disk refuses it.
            raise
        except sqlite3.DatabaseError:
            self._delete_file()
            _create_private(file)
            return _connected(str(file))

    def _delete_file(self) -> None:
        if self._file is not None:
            self._file.unlink(missing_ok=True)
            self._file.with_name(f"{self._file.name}-journal").unlink(missing_ok=True)


def _create_private(file: Path) -> None:
    """An empty file that only the owner can read, when there is none."""
    file.parent.mkdir(parents=True, exist_ok=True)
    os.close(os.open(file, os.O_RDWR | os.O_CREAT, 0o600))


def _connected(name: str) -> sqlite3.Connection:
    db = sqlite3.connect(name, check_same_thread=False, timeout=1)
    try:
        db.row_factory = sqlite3.Row
        # No second process may use the file, so a mounted folder needs no locks between both.
        db.execute("PRAGMA locking_mode = EXCLUSIVE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, SCHEMA_VERSION):
            raise sqlite3.DatabaseError("The index is of another version.")
        if version == 0:
            db.executescript(
                f"BEGIN; {_SCHEMA} PRAGMA user_version = {SCHEMA_VERSION}; COMMIT;"
            )
    except sqlite3.Error:
        db.close()
        raise
    return db


def _condition(kinds: Iterable[str], words: list[str]) -> tuple[str, list[str]]:
    """The WHERE text and its values for the files of kinds that hold every word."""
    values = sorted(kinds)
    parts = [f"kind IN ({', '.join('?' * len(values))})"]
    indexed = [word for word in words if len(word) >= _SHORTEST_INDEXED_WORD]
    if indexed:
        parts.append("id IN (SELECT rowid FROM media_name WHERE media_name MATCH ?)")
        values.append(" ".join(_quoted(word) for word in indexed))
    for word in words:
        if word not in indexed:
            parts.append("instr(searched, ?) > 0")
            values.append(word)
    return " AND ".join(parts), values


def _quoted(word: str) -> str:
    """word as one plain string of the query language of FTS5."""
    return '"' + word.replace('"', '""') + '"'


def _apply(db: sqlite3.Connection, change: FolderChange) -> None:
    if change.modified_ns is None:
        db.execute("DELETE FROM media WHERE folder = ?", (change.folder,))
        db.execute("DELETE FROM folder WHERE path = ?", (change.folder,))
        return
    db.executemany("DELETE FROM media WHERE path = ?", [(p,) for p in change.gone])
    db.executemany(
        "INSERT INTO media(path, folder, kind, size, modified_ns, transcript,"
        " title, creator, searched, info_state, file_number, info_number,"
        " info_modified_ns) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        " ON CONFLICT(path) DO UPDATE SET size = excluded.size,"
        " modified_ns = excluded.modified_ns, transcript = excluded.transcript,"
        " title = excluded.title, creator = excluded.creator,"
        " searched = excluded.searched, info_state = excluded.info_state,"
        " file_number = excluded.file_number, info_number = excluded.info_number,"
        " info_modified_ns = excluded.info_modified_ns",
        [
            (
                file.path,
                change.folder,
                file.kind,
                file.size,
                file.modified_ns,
                file.transcript,
                file.label.title,
                file.label.creator,
                file.label.searched,
                file.info_state,
                file.file_number,
                file.info_number,
                file.info_modified_ns,
            )
            for file in change.changed
        ],
    )
    db.execute(
        "INSERT OR REPLACE INTO folder VALUES (?, ?)",
        (change.folder, change.modified_ns),
    )
    # A scan can end before it looks into these folders. Then the next one does,
    # although the time of this folder is the same.
    db.executemany(
        "INSERT OR IGNORE INTO folder VALUES (?, ?)",
        [(folder, LOOK_AGAIN) for folder in change.folders],
    )


def _indexed_file(row: sqlite3.Row) -> IndexedFile:
    state = InfoState(row["info_state"])
    label = MediaLabel(
        row["title"], row["creator"], row["searched"], state is InfoState.READ
    )
    return IndexedFile(
        path=row["path"],
        kind=row["kind"],
        size=row["size"],
        modified_ns=row["modified_ns"],
        transcript=bool(row["transcript"]),
        info_state=state,
        label=label,
        file_number=row["file_number"],
        info_number=row["info_number"],
        info_modified_ns=row["info_modified_ns"],
    )


def search_terms(name: str) -> list[str]:
    """The words of name in the form that the index holds."""
    return comparable(name).replace("\0", " ").split()
