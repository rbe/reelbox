#!/usr/bin/env python3
"""Print the tag publish-container pushes for ghcr.io/rbe/reelbox.

The tag is MAJOR.MINOR.PATCH-<run>. MAJOR.MINOR.PATCH is the nearest
vMAJOR.MINOR.PATCH tag reachable from HEAD, without the leading v.
<run> is GITHUB_RUN_NUMBER. A missing tag, a shallow clone, or a missing
run number fails the publish instead of inventing a version.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path


SEMVER_TAG = re.compile(r"^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
RUN_NUMBER = re.compile(r"^[1-9][0-9]*$")


class NoVersion(Exception):
    """Publish must stop instead of inventing a version."""


def parse_semver_tag(name: str) -> tuple[int, int, int] | None:
    match = SEMVER_TAG.fullmatch(name)
    if match is None:
        return None
    return tuple(int(part) for part in match.groups())


def git(repo: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True,
            text=True,
            capture_output=True,
        )
    except FileNotFoundError:
        raise NoVersion("git is not installed. Publish will not invent a version.") from None
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        raise NoVersion(
            f"git {' '.join(args)} failed: {detail}. Publish will not invent a version."
        ) from None
    return result.stdout


def choose_tag(candidates: list[tuple[str, int]]) -> str:
    """Pick the nearest vMAJOR.MINOR.PATCH tag.

    Distance is the number of commits after the tagged commit. The
    smallest distance wins. The same distance keeps the highest semver.
    Tags that are not vMAJOR.MINOR.PATCH, including edge and sha tags,
    are ignored.
    """
    ranked: list[tuple[int, tuple[int, int, int], str]] = []
    for name, distance in candidates:
        parsed = parse_semver_tag(name.strip())
        if parsed is None or distance < 0:
            continue
        ranked.append((distance, tuple(-part for part in parsed), name.strip()))
    if not ranked:
        raise NoVersion(
            "No vMAJOR.MINOR.PATCH tag is reachable from this commit. "
            "Publish will not invent a version."
        )
    ranked.sort()
    return ranked[0][2]


def format_tag(git_tag: str, run_number: str) -> str:
    if parse_semver_tag(git_tag) is None:
        raise NoVersion(
            f"Tag {git_tag!r} is not vMAJOR.MINOR.PATCH. "
            "Publish will not invent a version."
        )
    if RUN_NUMBER.fullmatch(run_number or "") is None:
        raise NoVersion(
            "GITHUB_RUN_NUMBER must be the GitHub run number. "
            "Publish will not invent a build number."
        )
    published = f"{git_tag[1:]}-{run_number}"
    if published in {"latest", "edge"}:
        raise NoVersion(
            f"Refusing to publish {published!r}. "
            "Publish will not invent a version."
        )
    return published


def collect_candidates(repo: Path) -> list[tuple[str, int]]:
    shallow = git(repo, "rev-parse", "--is-shallow-repository").strip()
    if shallow == "true":
        raise NoVersion(
            "Cannot find the nearest v* tag in a shallow clone. "
            "Publish will not invent a version."
        )
    names = git(
        repo,
        "for-each-ref",
        "--merged",
        "HEAD",
        "--format",
        "%(refname:short)",
        "refs/tags",
    ).splitlines()
    found: list[tuple[str, int]] = []
    for name in names:
        name = name.strip()
        if parse_semver_tag(name) is None:
            continue
        commit = git(repo, "rev-parse", f"{name}^{{commit}}").strip()
        distance = int(git(repo, "rev-list", "--count", f"{commit}..HEAD").strip())
        found.append((name, distance))
    return found


def resolve(repo: Path, run_number: str) -> str:
    return format_tag(choose_tag(collect_candidates(repo)), run_number)


def main() -> int:
    try:
        print(resolve(Path.cwd(), os.environ.get("GITHUB_RUN_NUMBER", "")))
    except NoVersion as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
