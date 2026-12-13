"""Find the newest stable yt-dlp release on PyPI and move the pin to it.

`make yt-dlp-update-ci` runs this file in Podman. `newest` prints the newest
stable release when it is newer than the pin. `bump` rewrites the pin in the
files that name it.
"""

import json
import re
import sys
import urllib.request
from pathlib import Path

PYPI_URL = "https://pypi.org/pypi/yt-dlp/json"
STABLE_VERSION = re.compile(r"^\d{4}\.\d{1,2}\.\d{1,2}$")
PIN_LINE = re.compile(r"^ARG YT_DLP_VERSION=(\S+)$", re.MULTILINE)
PINNED_FILES = ("Containerfile", "README.md")


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def is_stable(version: str) -> bool:
    return STABLE_VERSION.match(version) is not None


def newest_stable(releases: dict) -> str:
    """Return the newest release with no .dev, a, b, or rc part. Yanked files do not count."""
    stable = [
        version
        for version, files in releases.items()
        if is_stable(version) and files and not all(f.get("yanked") for f in files)
    ]
    if not stable:
        raise ValueError("PyPI lists no stable yt-dlp release.")
    return max(stable, key=version_key)


def fetch_releases(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.load(response)["releases"]


def pinned_version(containerfile: Path) -> str:
    found = PIN_LINE.search(containerfile.read_text())
    if found is None:
        raise ValueError(f"{containerfile} has no ARG YT_DLP_VERSION line.")
    return found.group(1)


def newer_release(url: str, containerfile: Path) -> str:
    """Return the newest stable release, or an empty string when the pin is current or newer."""
    newest = newest_stable(fetch_releases(url))
    if version_key(newest) > version_key(pinned_version(containerfile)):
        return newest
    return ""


def bump_pin(root: Path, new_version: str) -> str:
    """Replace the old pin by the new one in each pinned file. Return the old pin."""
    old_version = pinned_version(root / "Containerfile")
    if not is_stable(new_version):
        raise ValueError(f"{new_version} is not a stable yt-dlp version.")
    for name in PINNED_FILES:
        path = root / name
        path.write_text(path.read_text().replace(old_version, new_version))
    return old_version


def main(argv: list[str], url: str = PYPI_URL) -> int:
    root = Path.cwd()
    if len(argv) == 2 and argv[0] == "newest":
        print(newer_release(argv[1] or url, root / "Containerfile"))
        return 0
    if len(argv) == 2 and argv[0] == "bump":
        print(bump_pin(root, argv[1]))
        return 0
    print("usage: yt_dlp_release.py newest <url> | bump <version>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
