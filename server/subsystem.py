"""reelbox as the OrgMe subsystem reelbox (ADR-2026-12-14-vyu).

Contract version 4 of rbe/orgme-contract: the body of GET /health, the token
file of ORGME_TOKEN_FILE, and the data folder of ORGME_SUBSYSTEM_DIR. The
token is never printed and never answered.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import stat
from dataclasses import dataclass
from functools import cache
from pathlib import Path

SUBSYSTEM_NAME = "reelbox"
CONTRACT_VERSION = 4
#: The port of contract rule 8 in the pod.
SUBSYSTEM_PORT = 8787
SUBSYSTEM_HOST = "127.0.0.1"
#: The port of the API on the host, as HOST_PORT of the Makefile.
HOST_PORT = 8450
TOKEN_FILE_ENV = "ORGME_TOKEN_FILE"
SUBSYSTEM_DIR_ENV = "ORGME_SUBSYSTEM_DIR"
#: The list of downloads (server/media_index.py).
MEDIA_INDEX_FILE = "media-index.sqlite"
_TOKEN_BYTES = 32
REPO_ROOT = Path(__file__).resolve().parents[1]


class TokenFileRefused(ValueError):
    """The token file can be read or written by another user, or is empty."""


@dataclass(frozen=True)
class Folders:
    """The files of reelbox. In pod mode each one is in the data folder."""

    pod_mode: bool
    downloads: Path
    models: Path
    allowed_hosts: Path
    media_index: Path
    tls: Path | None
    data: Path | None

    def jar(self, provider: str) -> Path:
        """The cookie jar of a provider in the data folder (pod mode only)."""
        if self.data is None:
            raise ValueError("Only pod mode keeps the jars in the data folder.")
        return self.data / provider / "cookies.txt"


def pod_folders(data: Path) -> Folders:
    return Folders(
        pod_mode=True,
        downloads=data / "downloads",
        models=data / "models",
        allowed_hosts=data / "allowed-hosts.json",
        media_index=data / MEDIA_INDEX_FILE,
        tls=data / "tls",
        data=data,
    )


def host_folders(env: dict[str, str]) -> Folders:
    """The folders of the API outside pod mode, as ./reelbox finds them."""
    home = Path(env.get("HOME") or Path.home())
    config = Path(env.get("XDG_CONFIG_HOME") or home / ".config") / "reelbox"
    downloads = env.get("DOWNLOADS")
    return Folders(
        pod_mode=False,
        downloads=Path(downloads).expanduser()
        if downloads
        else REPO_ROOT / "downloads",
        models=host_whisper_cache(env, home),
        allowed_hosts=config / "allowed-hosts.json",
        media_index=cache_home(env, home) / "reelbox" / MEDIA_INDEX_FILE,
        tls=None,
        data=None,
    )


def host_whisper_cache(env: dict[str, str], home: Path) -> Path:
    """The hub cache that ./reelbox mounts (default_whisper_cache of the wrapper)."""
    for key in ("WHISPER_CACHE", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE"):
        if env.get(key):
            return Path(env[key]).expanduser()
    if env.get("HF_HOME"):
        return Path(env["HF_HOME"]).expanduser() / "hub"
    return cache_home(env, home) / "huggingface" / "hub"


def cache_home(env: dict[str, str], home: Path) -> Path:
    return Path(env.get("XDG_CACHE_HOME") or home / ".cache")


def folders_from(env: dict[str, str]) -> Folders:
    data = (env.get(SUBSYSTEM_DIR_ENV) or "").strip()
    return pod_folders(Path(data)) if data else host_folders(env)


def token_from(env: dict[str, str]) -> str:
    """The token of ORGME_TOKEN_FILE, or "" when the variable is not set."""
    name = (env.get(TOKEN_FILE_ENV) or "").strip()
    return read_or_create_token(Path(name)) if name else ""


def health_body() -> dict:
    """The body of GET /health (contract rule 2). Reads no data file."""
    return {
        "name": SUBSYSTEM_NAME,
        "version": program_version(),
        "contract": CONTRACT_VERSION,
        "search": True,
        "timeline": True,
        "export": True,
        "tools": True,
    }


@cache
def program_version() -> str:
    """The version of the root package.json, read once."""
    package = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))
    return str(package["version"])


def read_or_create_token(path: Path) -> str:
    """The token in path; a new one when the file does not exist (rule 5)."""
    if not path.exists():
        return _create_token(path)
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise TokenFileRefused(
            f"Refusing to start: the token file {path} has mode {mode:04o}. "
            "Other users can read or write it. Set its mode to 0600."
        )
    token = path.read_text(encoding="utf-8").removesuffix("\n")
    if not token:
        raise TokenFileRefused(
            f"Refusing to start: the token file {path} is empty. "
            "Delete it, and reelbox writes a new token."
        )
    return token


def _create_token(path: Path) -> str:
    token = secrets.token_hex(_TOKEN_BYTES)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(f"{token}\n")
    return token


def bearer_accepted(authorization: str | None, token: str) -> bool:
    """True when authorization is "Bearer <token>", compared in constant time."""
    scheme, _, given = (authorization or "").strip().partition(" ")
    if scheme.lower() != "bearer":
        return False
    return hmac.compare_digest(given.strip().encode("utf-8"), token.encode("utf-8"))
