"""The list of hosts that a download may reach (ADR-2026-12-14-vyu).

A download is external communication. The owner selects each host first, and
the list starts empty, so nothing is downloaded until the owner adds a host.
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.parse
from collections.abc import Iterable
from pathlib import Path

# A host name of letters, digits, hyphens, and dots, without a port.
_HOST = re.compile(
    r"^(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)
MAX_HOSTS = 50


# A request that reads the list never sees a file that is half written.
_FILE_LOCK = threading.Lock()


class HostListInvalid(ValueError):
    """A host of the list is not a host name."""


def normalized_hosts(hosts: list[str]) -> list[str]:
    """Lower-case, without a leading "www.", sorted, each once."""
    result = set()
    for raw in hosts:
        host = raw.strip().lower().removeprefix("www.")
        if not _HOST.match(host):
            raise HostListInvalid(f"“{raw}” is not a host name such as instagram.com.")
        result.add(host)
    if len(result) > MAX_HOSTS:
        raise HostListInvalid(f"The list holds more than {MAX_HOSTS} hosts.")
    return sorted(result)


def read_hosts(path: Path) -> list[str]:
    """The saved list. A missing file is the empty list."""
    try:
        with _FILE_LOCK:
            data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except ValueError as exc:
        raise HostListInvalid(f"{path.name} is damaged.") from exc
    hosts = data.get("hosts") if isinstance(data, dict) else None
    if not isinstance(hosts, list) or not all(isinstance(h, str) for h in hosts):
        raise HostListInvalid(f"{path.name} does not hold a list of hosts.")
    return normalized_hosts(hosts)


def write_hosts(path: Path, hosts: list[str]) -> list[str]:
    """Save the list and answer it as it is stored."""
    clean = normalized_hosts(hosts)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"hosts": clean}, indent=2) + "\n"
    with _FILE_LOCK:
        if os.access(path.parent, os.W_OK):
            replace_file(path, text)
        else:
            # In the API container of make run the folder is read-only, and the
            # list is its one writable file (ADR-2026-12-23-8ka).
            path.write_text(text, encoding="utf-8")
    return clean


def replace_file(path: Path, text: str) -> None:
    """Swap in a complete new file, so a stopped save leaves the old list."""
    partial = path.with_name(path.name + ".partial")
    partial.write_text(text, encoding="utf-8")
    os.replace(partial, path)


def url_host(url: str) -> str | None:
    """The lower-case host of an http or https URL, or None."""
    try:
        parts = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return parts.hostname.lower()


def host_allowed(host: str, hosts: Iterable[str]) -> bool:
    """True when host is an entry of the list or a subdomain of an entry."""
    return any(host == entry or host.endswith("." + entry) for entry in hosts)
