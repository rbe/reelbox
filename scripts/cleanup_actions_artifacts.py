#!/usr/bin/env python3
"""Delete old Actions artifacts that fill the repository storage quota.

The image archive is hundreds of megabytes. Copies named image and pydeps
from earlier runs are deleted once they are an hour old. The current run
is kept, and a younger archive from another run is kept so a job can
still download it. Reports and other small artifacts are left in place.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone


API_VERSION = "2022-11-28"
LARGE_NAMES = frozenset({"image", "pydeps"})
DEFAULT_MAX_AGE_SECONDS = 3600


class FatalCleanup(Exception):
    """Stop without deleting. Retrying will not make this safe."""


class GitHubError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class ActionArtifact:
    def __init__(self, artifact_id: int, name: str, created_at: datetime, run_id: int | None):
        self.id = int(artifact_id)
        self.name = name
        self.created_at = created_at
        self.run_id = run_id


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


def parse_created(value: str) -> datetime | None:
    if not value:
        return None
    raw = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        stamp = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp


def parse_artifact(item: dict) -> ActionArtifact:
    if not isinstance(item, dict) or "id" not in item:
        raise FatalCleanup("artifact is missing an id")
    created = parse_created(str(item.get("created_at") or ""))
    if created is None:
        raise FatalCleanup(f"artifact {item.get('id')} has no created time")
    run = item.get("workflow_run") or {}
    run_id = run.get("id") if isinstance(run, dict) else None
    return ActionArtifact(
        int(item["id"]),
        str(item.get("name") or ""),
        created,
        int(run_id) if run_id is not None else None,
    )


def select_deletions(
    artifacts: list[ActionArtifact],
    *,
    now: datetime,
    current_run_id: int | None,
    max_age: timedelta,
    names: frozenset[str] = LARGE_NAMES,
) -> list[ActionArtifact]:
    """Return large artifacts from earlier runs that are old enough to drop."""
    cutoff = now - max_age
    chosen: list[ActionArtifact] = []
    for artifact in artifacts:
        if artifact.name not in names:
            continue
        if current_run_id is not None and artifact.run_id == current_run_id:
            continue
        if artifact.created_at > cutoff:
            continue
        chosen.append(artifact)
    chosen.sort(key=lambda artifact: (artifact.created_at, artifact.id))
    return chosen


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

    def list_artifacts(self, owner: str, repo: str) -> list[ActionArtifact]:
        url = (
            f"{self.api}/repos/{urllib.parse.quote(owner, safe='')}"
            f"/{urllib.parse.quote(repo, safe='')}/actions/artifacts?per_page=100"
        )
        found: list[ActionArtifact] = []
        seen: set[str] = set()
        while url:
            if url in seen:
                raise FatalCleanup("artifact pagination repeated a page")
            seen.add(url)
            status, headers, body = self._open("GET", url)
            if status != 200:
                raise GitHubError(status, f"GitHub artifact list failed: {status}")
            try:
                payload = json.loads(body.decode("utf-8"))
            except json.JSONDecodeError as exc:
                raise FatalCleanup("artifact list was not JSON") from exc
            if not isinstance(payload, dict) or not isinstance(payload.get("artifacts"), list):
                raise FatalCleanup("artifact list was not a list")
            found.extend(parse_artifact(item) for item in payload["artifacts"])
            url = next_link(headers.get("Link"))
            if url:
                ensure_api_url(url, self.api)
        return found

    def delete_artifact(self, owner: str, repo: str, artifact_id: int) -> None:
        url = (
            f"{self.api}/repos/{urllib.parse.quote(owner, safe='')}"
            f"/{urllib.parse.quote(repo, safe='')}/actions/artifacts/{int(artifact_id)}"
        )
        try:
            status, _headers, _body = self._open("DELETE", url)
        except GitHubError as exc:
            if exc.status == 404:
                return
            raise
        if status not in (200, 202, 204):
            raise GitHubError(status, f"GitHub artifact delete failed: {status}")


def repository() -> tuple[str, str]:
    raw = os.environ.get("GITHUB_REPOSITORY", "")
    owner, sep, repo = raw.partition("/")
    if not sep or not owner or not repo or "/" in repo:
        raise FatalCleanup("GITHUB_REPOSITORY must be owner/repo")
    return owner, repo


def current_run_id() -> int | None:
    raw = os.environ.get("GITHUB_RUN_ID", "")
    if not raw:
        return None
    if not raw.isdecimal():
        raise FatalCleanup("GITHUB_RUN_ID is not a number")
    return int(raw)


def max_age() -> timedelta:
    raw = os.environ.get("ARTIFACT_MAX_AGE_SECONDS", str(DEFAULT_MAX_AGE_SECONDS))
    if not raw.isdecimal() or int(raw) < 1:
        raise FatalCleanup("ARTIFACT_MAX_AGE_SECONDS must be a positive number of seconds")
    return timedelta(seconds=int(raw))


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print("GITHUB_TOKEN is missing; deleted nothing", file=sys.stderr)
        return 1
    try:
        owner, repo = repository()
        run_id = current_run_id()
        age = max_age()
    except FatalCleanup as exc:
        print(f"{exc}; deleted nothing", file=sys.stderr)
        return 1
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    github = GitHub(token, api)
    try:
        artifacts = github.list_artifacts(owner, repo)
        chosen = select_deletions(
            artifacts,
            now=datetime.now(timezone.utc),
            current_run_id=run_id,
            max_age=age,
        )
        for artifact in chosen:
            github.delete_artifact(owner, repo, artifact.id)
            print(f"deleted {artifact.name} {artifact.id}")
    except (GitHubError, FatalCleanup) as exc:
        message = str(exc)
        if "deleted nothing" not in message:
            message = f"{message}; deleted nothing"
        print(message, file=sys.stderr)
        return 1
    print(f"actions-artifacts.deleted={len(chosen)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
