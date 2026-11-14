#!/usr/bin/env python3
"""Delete older ghcr package versions after a successful reelbox publish.

Keeps the package version tagged with the version just pushed, and the
most recently created other version. Two tags on one version, including
latest, are still one version. One listed version deletes nothing.
Anything other than a successful publish deletes nothing.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


PUBLISHED_TAG = re.compile(
    r"^(?:(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)-[1-9][0-9]*|[0-9a-f]{40})$"
)
API_VERSION = "2022-11-28"
ATTEMPTS = 6
PAUSE_SECONDS = 5


class NotReady(Exception):
    """The registry list is not ready to delete from yet."""


class FatalCleanup(Exception):
    """Stop without deleting. Retrying will not make this safe."""


class GitHubError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class PackageVersion:
    def __init__(self, version_id: int, created_at: str, tags: list[str], name: str = ""):
        self.id = int(version_id)
        self.created_at = created_at or ""
        self.tags = tuple(tags)
        self.name = name


class CleanupPlan:
    def __init__(
        self,
        keep: list[PackageVersion],
        delete: list[PackageVersion],
        current: PackageVersion,
        former: PackageVersion | None,
    ):
        self.keep = keep
        self.delete = delete
        self.current = current
        self.former = former

    @property
    def delete_ids(self) -> list[int]:
        return [version.id for version in self.delete]


def created_key(version: PackageVersion) -> tuple[datetime, int]:
    raw = version.created_at
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        stamp = datetime.fromisoformat(raw)
    except ValueError:
        stamp = datetime.min.replace(tzinfo=timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return (stamp, version.id)


def plan_cleanup(versions: list[PackageVersion], current_tag: str) -> CleanupPlan:
    """Keep the published version and one former. Delete every older one.

    latest is a tag, so a version tagged with both the published tag and
    latest still counts as one version. Fewer than two versions deletes
    nothing. Three or more wait until latest is on the published version,
    so cleanup does not remove the tag while it still points at an older
    version.
    """
    ids = [version.id for version in versions]
    if len(ids) != len(set(ids)):
        raise FatalCleanup("package version list repeated an id")
    matches = [version for version in versions if current_tag in version.tags]
    if len(matches) == 0:
        raise NotReady(f"published tag {current_tag} is not listed yet")
    if len(matches) > 1:
        raise FatalCleanup(f"tag {current_tag} is on more than one package version")
    current = matches[0]
    others = [version for version in versions if version.id != current.id]
    others.sort(key=created_key, reverse=True)
    if len(versions) <= 2:
        former = others[0] if others else None
        keep = [current] if former is None else [current, former]
        return CleanupPlan(keep, [], current, former)
    if "latest" not in current.tags:
        raise NotReady("latest is not on the published version yet")
    former = others[0]
    keep_ids = {current.id, former.id}
    if len(keep_ids) != 2:
        raise FatalCleanup("expected the current version and one former")
    deleting = [version for version in versions if version.id not in keep_ids]
    deleting.sort(key=created_key)
    if any(version.id in keep_ids for version in deleting):
        raise FatalCleanup("refusing to delete a kept version")
    if len(keep_ids) + len(deleting) != len(versions):
        raise FatalCleanup("cleanup plan did not account for every package version")
    return CleanupPlan([current, former], deleting, current, former)


def wait_for_plan(fetch, current_tag: str, attempts: int = ATTEMPTS, pause: int = PAUSE_SECONDS, sleep=time.sleep) -> CleanupPlan:
    last = "published package version was not listed"
    for attempt in range(1, attempts + 1):
        try:
            versions = fetch()
        except GitHubError as exc:
            if exc.status not in (404, 502, 503):
                raise
            last = str(exc)
            versions = None
        if versions is not None:
            try:
                return plan_cleanup(versions, current_tag)
            except NotReady as exc:
                last = str(exc)
        if attempt < attempts:
            sleep(pause)
    raise NotReady(last)


def ensure_api_url(url: str, api: str) -> None:
    prefix = api.rstrip("/")
    if not url.startswith(prefix + "/"):
        raise FatalCleanup(f"refusing URL outside {prefix}")


def next_link(header: str | None) -> str | None:
    if not header:
        return None
    for part in header.split(","):
        piece = part.strip()
        if ";" not in piece:
            continue
        url_part, *params = [item.strip() for item in piece.split(";")]
        if not (url_part.startswith("<") and url_part.endswith(">")):
            continue
        rel = ""
        for param in params:
            if param.startswith("rel="):
                rel = param.split("=", 1)[1].strip().strip('"')
        if rel == "next":
            return url_part[1:-1]
    return None


def parse_version(item: dict) -> PackageVersion:
    if not isinstance(item, dict) or "id" not in item:
        raise FatalCleanup("package version is missing an id")
    metadata = item.get("metadata") or {}
    container = metadata.get("container") or {}
    raw_tags = container.get("tags") or []
    if not isinstance(raw_tags, list):
        raw_tags = []
    return PackageVersion(
        int(item["id"]),
        str(item.get("created_at") or ""),
        [str(tag) for tag in raw_tags],
        str(item.get("name") or ""),
    )


def package_versions_path(owner_type: str, owner: str, package: str) -> str:
    root = "orgs" if owner_type == "Organization" else "users"
    return (
        f"/{root}/{urllib.parse.quote(owner, safe='')}"
        f"/packages/container/{urllib.parse.quote(package, safe='')}/versions"
    )


def parse_image_name(image_name: str) -> tuple[str, str]:
    parts = image_name.split("/")
    if len(parts) != 3 or parts[0] != "ghcr.io" or not parts[1] or not parts[2]:
        raise FatalCleanup(f"image name {image_name!r} is not ghcr.io/<owner>/<package>")
    return parts[1], parts[2]


def read_fields(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    fields: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        fields[key] = value
    return fields


def write_report(path: Path, fields: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"{key}={value}\n" for key, value in fields.items())
    path.write_text(body, encoding="utf-8")


def tag_label(version: PackageVersion | None) -> str:
    if version is None:
        return "none"
    if not version.tags:
        return "untagged"
    return ",".join(version.tags)


class APIRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, api_prefix: str):
        super().__init__()
        self.api_prefix = api_prefix.rstrip("/")

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        joined = urllib.parse.urljoin(req.full_url, newurl)
        ensure_api_url(joined, self.api_prefix)
        return super().redirect_request(req, fp, code, msg, headers, joined)


class GitHub:
    def __init__(self, token: str, api: str):
        self.token = token
        self.api = api.rstrip("/")
        self.opener = urllib.request.build_opener(APIRedirect(self.api))

    def _redact(self, text: str) -> str:
        if self.token and self.token in text:
            return text.replace(self.token, "[redacted]")
        return text

    def _open(self, method: str, url: str) -> tuple[int, dict[str, str], bytes]:
        ensure_api_url(url, self.api)
        request = urllib.request.Request(
            url,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": API_VERSION,
                "User-Agent": "reelbox-cleanup",
            },
        )
        try:
            with self.opener.open(request, timeout=30) as response:
                header_map = {key: value for key, value in response.headers.items()}
                return response.status, header_map, response.read()
        except urllib.error.HTTPError as err:
            detail = self._redact(err.read().decode("utf-8", "replace")[:500])
            raise GitHubError(err.code, f"GitHub {method} failed: {err.code} {detail}") from None
        except urllib.error.URLError as err:
            raise GitHubError(0, f"GitHub {method} failed: {self._redact(str(err.reason))}") from None

    def owner_type(self, owner: str) -> str:
        url = f"{self.api}/users/{urllib.parse.quote(owner, safe='')}"
        status, _headers, body = self._open("GET", url)
        if status != 200:
            raise GitHubError(status, f"GitHub owner lookup failed: {status}")
        try:
            payload = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise FatalCleanup("owner lookup was not JSON") from exc
        kind = payload.get("type")
        if kind not in ("User", "Organization"):
            raise FatalCleanup(f"unexpected owner type {kind!r}")
        return str(kind)

    def list_versions(self, owner_type: str, owner: str, package: str) -> list[PackageVersion]:
        path = package_versions_path(owner_type, owner, package)
        url = f"{self.api}{path}?per_page=100&state=active&page=1"
        found: list[PackageVersion] = []
        seen: set[str] = set()
        while url:
            if url in seen:
                raise FatalCleanup("package version pagination repeated a page")
            seen.add(url)
            status, headers, body = self._open("GET", url)
            if status != 200:
                raise GitHubError(status, f"GitHub package version list failed: {status}")
            try:
                payload = json.loads(body.decode("utf-8"))
            except json.JSONDecodeError as exc:
                raise FatalCleanup("package version list was not JSON") from exc
            if not isinstance(payload, list):
                raise FatalCleanup("package version list was not a list")
            found.extend(parse_version(item) for item in payload)
            url = next_link(headers.get("Link"))
            if url:
                ensure_api_url(url, self.api)
        return found

    def delete_version(self, owner_type: str, owner: str, package: str, version_id: int) -> None:
        path = f"{package_versions_path(owner_type, owner, package)}/{int(version_id)}"
        url = f"{self.api}{path}"
        try:
            status, _headers, _body = self._open("DELETE", url)
        except GitHubError as exc:
            if exc.status == 404:
                return
            raise
        if status not in (200, 202, 204):
            raise GitHubError(status, f"GitHub delete failed: {status}")


def is_published_tag(tag: str) -> bool:
    """A semver build tag, or the commit SHA used when no version tag exists."""
    return PUBLISHED_TAG.fullmatch(tag or "") is not None


def reports_dir() -> Path:
    return Path(os.environ.get("REPORTS", "reports"))


def refuse(message: str, **extra: str) -> int:
    print(message, file=sys.stderr)
    fields = {"result": "refused", "deleted": "0", "kept": "0"}
    fields.update(extra)
    write_report(reports_dir() / "cleanup-package-versions.txt", fields)
    return 1


def main() -> int:
    reports = reports_dir()
    publish = read_fields(reports / "publish.txt")
    if publish.get("result") != "pushed":
        return refuse("publish did not succeed; deleted nothing")
    tag = publish.get("tag", "")
    if not is_published_tag(tag):
        return refuse(
            f"publish tag {tag!r} is not MAJOR.MINOR.PATCH-<run> or a commit SHA; deleted nothing",
            current_tag=tag,
        )
    image_name = publish.get("image_name") or os.environ.get("IMAGE_NAME", "")
    try:
        owner, package = parse_image_name(image_name)
    except FatalCleanup as exc:
        return refuse(f"{exc}; deleted nothing", current_tag=tag)
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        return refuse("GITHUB_TOKEN is missing; deleted nothing", current_tag=tag, image_name=image_name)
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    github = GitHub(token, api)
    try:
        owner_type = github.owner_type(owner)

        def fetch() -> list[PackageVersion]:
            return github.list_versions(owner_type, owner, package)

        plan = wait_for_plan(fetch, tag)
    except (NotReady, GitHubError, FatalCleanup) as exc:
        message = str(exc)
        if "deleted nothing" not in message:
            message = f"{message}; deleted nothing"
        print(message, file=sys.stderr)
        write_report(
            reports / "cleanup-package-versions.txt",
            {
                "result": "failed",
                "image_name": image_name,
                "current_tag": tag,
                "kept": "0",
                "deleted": "0",
            },
        )
        return 1

    keep_ids = {version.id for version in plan.keep}
    deleted: list[int] = []
    try:
        for version in plan.delete:
            if version.id in keep_ids or version.id == plan.current.id:
                raise FatalCleanup("refusing to delete a kept version")
            github.delete_version(owner_type, owner, package, version.id)
            deleted.append(version.id)
    except (GitHubError, FatalCleanup) as exc:
        print(str(exc), file=sys.stderr)
        write_report(
            reports / "cleanup-package-versions.txt",
            {
                "result": "failed",
                "image_name": image_name,
                "current_tag": tag,
                "kept": str(len(plan.keep)),
                "deleted": str(len(deleted)),
                "kept_ids": ",".join(str(version.id) for version in plan.keep),
                "deleted_ids": ",".join(str(version_id) for version_id in deleted),
                "former_tags": tag_label(plan.former),
            },
        )
        return 1

    result = "deleted" if plan.delete else "kept"
    fields = {
        "result": result,
        "image_name": image_name,
        "current_tag": tag,
        "kept": str(len(plan.keep)),
        "deleted": str(len(plan.delete)),
        "kept_ids": ",".join(str(version.id) for version in plan.keep),
        "deleted_ids": ",".join(str(version.id) for version in plan.delete),
        "former_tags": tag_label(plan.former),
    }
    write_report(reports / "cleanup-package-versions.txt", fields)
    print(f"cleanup.result={result}")
    print(f"cleanup.kept={len(plan.keep)}")
    print(f"cleanup.deleted={len(plan.delete)}")
    print(f"cleanup.current={tag}")
    print(f"cleanup.former={tag_label(plan.former)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
