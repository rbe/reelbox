"""The part of a file that a Range header asks for (GET /media/file, ADR-2026-12-14-vyu).

A player asks for a part of a video or audio file; Safari plays them only so.
The API answers one range with 206. A header with more than one range, or
with another unit, gets the whole file with 200, as RFC 9110 allows.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_ONE_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


class RangeNotSatisfiable(ValueError):
    """The range starts after the end of the file, or names no byte."""


@dataclass(frozen=True)
class ByteRange:
    """The bytes first to last of a file of size bytes, both ends included."""

    first: int
    last: int
    size: int

    @property
    def length(self) -> int:
        return self.last - self.first + 1 if self.size else 0

    @property
    def partial(self) -> bool:
        return self.length != self.size

    def content_range(self) -> str:
        return f"bytes {self.first}-{self.last}/{self.size}"


def requested_range(header: str | None, size: int) -> ByteRange:
    """The bytes that header asks for, or the whole file when it asks for none."""
    whole = ByteRange(0, max(size - 1, 0), size)
    match = _ONE_RANGE.match((header or "").strip())
    if match is None or size == 0:
        return whole
    start, end = match.groups()
    if not start and not end:
        return whole
    if not start:
        suffix = int(end)
        if suffix == 0:
            raise RangeNotSatisfiable(header)
        return ByteRange(max(size - suffix, 0), size - 1, size)
    first = int(start)
    if end and int(end) < first:
        return whole
    if first >= size:
        raise RangeNotSatisfiable(header)
    last = min(int(end), size - 1) if end else size - 1
    return ByteRange(first, last, size)
