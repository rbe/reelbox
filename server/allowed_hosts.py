"""The list of hosts that a download may reach (ADR-2026-12-14-vyu).

A download is external communication. The owner selects each host first, and
the list starts empty, so nothing is downloaded until the owner adds a host.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.parse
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
    hosts = data.get("hosts") if isinstance(data, dict) else None
    if not isinstance(hosts, list) or not all(isinstance(h, str) for h in hosts):
        raise HostListInvalid(f"{path.name} does not hold a list of hosts.")
    return normalized_hosts(hosts)


def write_hosts(path: Path, hosts: list[str]) -> list[str]:
    """Save the list and answer it as it is stored.

    The file is written in place. In the API container it is the one writable
    file of a read-only folder, so no other file can replace it.
    """
    clean = normalized_hosts(hosts)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"hosts": clean}, indent=2) + "\n"
    with _FILE_LOCK:
        path.write_text(text, encoding="utf-8")
    return clean


def url_host(url: str) -> str | None:
    """The lower-case host of an http or https URL, or None."""
    try:
        parts = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return parts.hostname.lower()


def host_allowed(host: str, hosts: list[str]) -> bool:
    """True when host is an entry of the list or a subdomain of an entry."""
    return any(host == entry or host.endswith("." + entry) for entry in hosts)
