#!/usr/bin/env python3
"""Copy the read-only cookie mount to a writable file, then exec yt-dlp.

With ORGME_SUBSYSTEM_DIR set, the image is the OrgMe subsystem reelbox and
starts the API instead (ADR-2026-12-14-vyu). With PORT set, as make run does,
it starts the API on that port of the container (ADR-2026-12-23-8ka).

yt-dlp writes the cookie jar back on exit. The mount at /cookies/cookies.txt
is read-only so that a container cannot rewrite the session on the Mac.

The wrapper mounts one provider jar at that path. Instagram commands mount
$XDG_DATA_HOME/reelbox/instagram/cookies.txt, or
~/.local/share/reelbox/instagram/cookies.txt. YouTube commands mount
$XDG_DATA_HOME/reelbox/youtube/cookies.txt, or
~/.local/share/reelbox/youtube/cookies.txt. A single cookies.txt in that
data directory, or a jar still in secrets/, is the fallback for both until
it is split. The host cache is $XDG_CACHE_HOME/reelbox, or ~/.cache/reelbox,
mounted where XDG_CACHE_HOME points inside the container.
"""

from __future__ import annotations

import os
import shutil
import sys

COOKIE_MOUNT = "/cookies/cookies.txt"
# In the OrgMe pod the image serves the API from here (ADR-2026-12-14-vyu).
API_ROOT = "/opt/reelbox"
SUBSYSTEM_DIR_ENV = "ORGME_SUBSYSTEM_DIR"
PORT_ENV = "PORT"
# Only the published port of the container reaches this address.
CONTAINER_HOST = "0.0.0.0"
COOKIE_COPY = "/tmp/cookies.txt"
DEFAULT_CACHE = "/tmp/cache"


def cache_directory() -> str:
    """Cache directory for this container.

    The wrapper sets XDG_CACHE_HOME to the mount of the host reelbox cache.
    """
    path = os.environ.get("XDG_CACHE_HOME") or DEFAULT_CACHE
    if len(path) > 1:
        path = path.rstrip("/")
    return path or DEFAULT_CACHE


def ensure_cache_directory() -> None:
    os.makedirs(cache_directory(), exist_ok=True)


def rewrite_cookie_args(argv: list[str]) -> list[str]:
    rewritten = []
    index = 0
    while index < len(argv):
        arg = argv[index]
        if (
            arg == "--cookies"
            and index + 1 < len(argv)
            and argv[index + 1] == COOKIE_MOUNT
        ):
            rewritten.extend(["--cookies", COOKIE_COPY])
            index += 2
            continue
        if arg == f"--cookies={COOKIE_MOUNT}":
            rewritten.append(f"--cookies={COOKIE_COPY}")
            index += 1
            continue
        rewritten.append(arg)
        index += 1
    return rewritten


def uses_cookie_mount(argv: list[str]) -> bool:
    """True when this command asked to read the mounted cookie jar."""
    index = 0
    while index < len(argv):
        arg = argv[index]
        if (
            arg == "--cookies"
            and index + 1 < len(argv)
            and argv[index + 1] == COOKIE_MOUNT
        ):
            return True
        if arg == f"--cookies={COOKIE_MOUNT}":
            return True
        index += 1
    return False


def api_command(env: dict[str, str]) -> list[str] | None:
    """The API in pod mode or on PORT; None when neither variable is set."""
    api = [sys.executable, "-m", "server"]
    if (env.get(SUBSYSTEM_DIR_ENV) or "").strip():
        return api
    port = (env.get(PORT_ENV) or "").strip()
    return [*api, "--host", CONTAINER_HOST, "--port", port] if port else None


def main() -> None:
    argv = list(sys.argv[1:])
    ensure_cache_directory()
    api = api_command(dict(os.environ))
    if api is not None:
        os.chdir(API_ROOT)
        os.execv(api[0], api)
    if uses_cookie_mount(argv) and os.path.isfile(COOKIE_MOUNT):
        shutil.copyfile(COOKIE_MOUNT, COOKIE_COPY)
        os.chmod(COOKIE_COPY, 0o600)
    argv = rewrite_cookie_args(argv)
    os.execvp("yt-dlp", ["yt-dlp", *argv])


if __name__ == "__main__":
    main()
