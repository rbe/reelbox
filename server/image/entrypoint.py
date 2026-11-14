#!/usr/bin/env python3
"""Copy the read-only cookie mount to a writable file, then exec yt-dlp.

yt-dlp writes the cookie jar back on exit. The mount at /cookies/cookies.txt
is read-only so that a container cannot rewrite the session on the Mac.
"""

from __future__ import annotations

import os
import shutil
import sys

COOKIE_MOUNT = '/cookies/cookies.txt'
COOKIE_COPY = '/tmp/cookies.txt'


def rewrite_cookie_args(argv):
    rewritten = []
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == '--cookies' and index + 1 < len(argv) and argv[index + 1] == COOKIE_MOUNT:
            rewritten.extend(['--cookies', COOKIE_COPY])
            index += 2
            continue
        if arg == f'--cookies={COOKIE_MOUNT}':
            rewritten.append(f'--cookies={COOKIE_COPY}')
            index += 1
            continue
        rewritten.append(arg)
        index += 1
    return rewritten


def uses_cookie_mount(argv):
    """True when this command asked to read the mounted cookie jar."""
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == '--cookies' and index + 1 < len(argv) and argv[index + 1] == COOKIE_MOUNT:
            return True
        if arg == f'--cookies={COOKIE_MOUNT}':
            return True
        index += 1
    return False


def main():
    argv = list(sys.argv[1:])
    if uses_cookie_mount(argv) and os.path.isfile(COOKIE_MOUNT):
        shutil.copyfile(COOKIE_MOUNT, COOKIE_COPY)
        os.chmod(COOKIE_COPY, 0o600)
    argv = rewrite_cookie_args(argv)
    os.execvp('yt-dlp', ['yt-dlp', *argv])


if __name__ == '__main__':
    main()
