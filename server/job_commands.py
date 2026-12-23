"""The command line of each kind of job (ADR-2026-12-14-vyu).

A job runs ./reelbox. In the API container of make run, that script runs yt-dlp
and the transcriber in the same container. In pod mode the data folder has
another layout, so a job runs yt-dlp and the transcriber directly.
"""

from __future__ import annotations

import shlex
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from server.allowed_hosts import url_host
from server.subsystem import REPO_ROOT, Folders

YT_DLP_CONFIG = REPO_ROOT / "server" / "config" / "yt-dlp.conf"
TRANSCRIBER = REPO_ROOT / "server" / "image" / "transcribe.py"
CONTAINER_DOWNLOADS = "/downloads"
# The host roots of the two providers that have a jar (ADR-0001).
PROVIDER_ROOTS = {
    "instagram": ("instagram.com",),
    "youtube": ("youtube.com", "youtu.be"),
}


@dataclass
class Command:
    """One program run: arguments, extra environment, and files to remove after."""

    argv: list[str]
    env: dict[str, str] = field(default_factory=dict)
    cleanup: list[Path] = field(default_factory=list)

    def remove_cleanup(self) -> None:
        for path in self.cleanup:
            shutil.rmtree(path, ignore_errors=True)


def provider_of(url: str) -> str | None:
    host = url_host(url) or ""
    for provider, roots in PROVIDER_ROOTS.items():
        if any(host == root or host.endswith("." + root) for root in roots):
            return provider
    return None


def output_template(downloads: Path) -> str:
    """The --output of yt-dlp.conf, moved from /downloads to downloads."""
    for line in YT_DLP_CONFIG.read_text(encoding="utf-8").splitlines():
        if line.startswith("--output "):
            template = shlex.split(line)[1]
            return str(downloads) + template.removeprefix(CONTAINER_DOWNLOADS)
    raise ValueError(f"{YT_DLP_CONFIG.name} has no --output line.")


def jar_copy(jar: Path) -> tuple[list[str], list[Path]]:
    """--cookies with a copy of jar, so yt-dlp never rewrites the jar itself."""
    if not jar.is_file():
        return [], []
    folder = Path(tempfile.mkdtemp(prefix="reelbox-jar-"))
    copy = folder / "cookies.txt"
    shutil.copyfile(jar, copy)
    copy.chmod(0o600)
    return ["--cookies", str(copy)], [folder]


def download_archive(folders: Folders, provider: str) -> Path:
    """The file with the ids that a later run skips. Its folder exists after this."""
    archive = folders.downloads / provider / ".archive.txt"
    archive.parent.mkdir(parents=True, exist_ok=True)
    return archive


def pod_download(folders: Folders, url: str) -> Command:
    argv = ["yt-dlp", "--output", output_template(folders.downloads)]
    cleanup: list[Path] = []
    provider = provider_of(url)
    if provider is not None:
        argv += ["--download-archive", str(download_archive(folders, provider))]
        cookies, cleanup = jar_copy(folders.jar(provider))
        argv += cookies
    folders.downloads.mkdir(parents=True, exist_ok=True)
    return Command(argv=[*argv, "--", url], cleanup=cleanup)


def transcriber_env(folders: Folders, allow_download: bool) -> dict[str, str]:
    models = str(folders.models)
    return {
        "REELBOX_WHISPER_MODEL_DIR": models,
        "REELBOX_WHISPER_ALLOW_DOWNLOAD": "1" if allow_download else "0",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "HF_HUB_CACHE": models,
        "HUGGINGFACE_HUB_CACHE": models,
        "REELBOX_DOWNLOADS_DISPLAY": str(folders.downloads),
    }


def transcribe_options(
    model: str | None, language: str | None, force: bool
) -> list[str]:
    return [
        *(["--model", model] if model else []),
        *(["--language", language] if language else []),
        *(["--force"] if force else []),
    ]


def pod_transcribe(
    folders: Folders, media: Path, model: str | None, language: str | None, force: bool
) -> Command:
    argv = [sys.executable, str(TRANSCRIBER), "--no-download"]
    argv += transcribe_options(model, language, force)
    return Command(argv=[*argv, "--", str(media)], env=transcriber_env(folders, False))


def pod_model(folders: Folders, model: str) -> Command:
    folders.models.mkdir(parents=True, exist_ok=True)
    argv = [sys.executable, str(TRANSCRIBER), "--fetch-model", "--model", model]
    return Command(argv=argv, env=transcriber_env(folders, True))


def host_download(folders: Folders, url: str) -> Command:
    """./reelbox adds only the Instagram archive itself, so YouTube is named here."""
    argv = [str(REPO_ROOT / "reelbox"), "download"]
    if provider_of(url) == "youtube":
        archive = download_archive(folders, "youtube").relative_to(folders.downloads)
        argv += ["--download-archive", f"{CONTAINER_DOWNLOADS}/{archive}"]
    return Command(argv=[*argv, url])


def host_transcribe(
    relative: str, model: str | None, language: str | None, force: bool
) -> Command:
    argv = [str(REPO_ROOT / "reelbox"), "transcribe", "--no-download"]
    argv += transcribe_options(model, language, force)
    return Command(argv=[*argv, "--", f"{CONTAINER_DOWNLOADS}/{relative}"])


def host_model(model: str) -> Command:
    return Command(
        argv=[
            str(REPO_ROOT / "reelbox"),
            "transcribe",
            "--fetch-model",
            "--model",
            model,
        ]
    )
