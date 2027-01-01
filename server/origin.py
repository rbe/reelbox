"""Where a downloaded file comes from, for GET /export (rule 15 of rbe/orgme-contract).

yt-dlp writes <name>.info.json beside each download. Only the web address, the
author, and the publication leave that file.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_URL_CHARS = 2000
MAX_AUTHOR_CHARS = 200
_UPLOAD_DATE = re.compile(r"(\d{4})(\d{2})(\d{2})")


def record_origin(media: Path) -> dict[str, str]:
    """The known fields of url, author, and published; empty without a readable info file."""
    info = read_info(media.with_suffix(".info.json"))
    found = {
        "url": web_address(info.get("webpage_url")),
        "author": author_name(info),
        "published": publication(info),
    }
    return {name: value for name, value in found.items() if value}


def read_info(path: Path) -> dict[str, Any]:
    """The JSON object of path. A missing or damaged file is an unknown origin, not an error."""
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    return info if isinstance(info, dict) else {}


def web_address(raw: object) -> str:
    """raw when it is an http or https address without a user name, otherwise ""."""
    if not isinstance(raw, str) or len(raw) > MAX_URL_CHARS:
        return ""
    try:
        parts = urllib.parse.urlsplit(raw)
        host = parts.hostname
    except ValueError:
        return ""
    if parts.scheme not in {"http", "https"} or not host or "@" in parts.netloc:
        return ""
    return raw


def author_name(info: dict[str, Any]) -> str:
    """The first name that yt-dlp gives, in the order of the download folders."""
    for key in ("uploader", "channel", "creator", "uploader_id"):
        name = info.get(key)
        if isinstance(name, str) and name.strip():
            return " ".join(name.split())[:MAX_AUTHOR_CHARS]
    return ""


def publication(info: dict[str, Any]) -> str:
    """The moment of the post in UTC, or its day when yt-dlp knows only the day."""
    seconds = info.get("timestamp")
    if isinstance(seconds, (int, float)) and not isinstance(seconds, bool):
        try:
            moment = datetime.fromtimestamp(int(seconds), tz=timezone.utc)
        except (OverflowError, ValueError, OSError):
            return publication_day(info)
        return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
    return publication_day(info)


def publication_day(info: dict[str, Any]) -> str:
    match = _UPLOAD_DATE.fullmatch(str(info.get("upload_date") or ""))
    if match is None:
        return ""
    try:
        return datetime(*map(int, match.groups())).date().isoformat()
    except ValueError:
        return ""
