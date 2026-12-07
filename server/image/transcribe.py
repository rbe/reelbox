#!/usr/bin/env python3
"""Transcribe speech from the audio track of a downloaded video.

Writes a plain-text transcript next to the media file, and a WebVTT file
with the same words and timings. Inference is CPU-only through faster-whisper.
No API key is read.

Weights are loaded from REELBOX_WHISPER_MODEL_DIR. That directory is the host
Hugging Face hub cache, mounted into the container. A download happens only
when that cache does not already contain the model and
REELBOX_WHISPER_ALLOW_DOWNLOAD is enabled. Tests leave the download disabled
and pass a fake model, so they never need the weights.
"""

from __future__ import annotations

import argparse
import atexit
import os
import shutil
import sys
import tempfile
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, TextIO

# Short names accepted by faster-whisper 1.2.1. The values are the Hugging Face
# repo ids its downloader caches under models--<org>--<name>/.
KNOWN_MODELS = {
    "tiny.en": "Systran/faster-whisper-tiny.en",
    "tiny": "Systran/faster-whisper-tiny",
    "base.en": "Systran/faster-whisper-base.en",
    "base": "Systran/faster-whisper-base",
    "small.en": "Systran/faster-whisper-small.en",
    "small": "Systran/faster-whisper-small",
    "medium.en": "Systran/faster-whisper-medium.en",
    "medium": "Systran/faster-whisper-medium",
    "large-v1": "Systran/faster-whisper-large-v1",
    "large-v2": "Systran/faster-whisper-large-v2",
    "large-v3": "Systran/faster-whisper-large-v3",
    "large": "Systran/faster-whisper-large-v3",
    "distil-large-v2": "Systran/faster-distil-whisper-large-v2",
    "distil-medium.en": "Systran/faster-distil-whisper-medium.en",
    "distil-small.en": "Systran/faster-distil-whisper-small.en",
    "distil-large-v3": "Systran/faster-distil-whisper-large-v3",
    "distil-large-v3.5": "distil-whisper/distil-large-v3.5-ct2",
    "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
    "turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
}

MEDIA_SUFFIXES = {
    ".mp4",
    ".m4v",
    ".mov",
    ".mkv",
    ".webm",
    ".avi",
    ".mp3",
    ".m4a",
    ".wav",
    ".flac",
    ".ogg",
    ".opus",
    ".aac",
}

DEFAULT_MODEL = "medium"
# Mount point of the host Hugging Face hub cache. Not a second cache.
DEFAULT_MODEL_DIR = "/var/cache/huggingface/hub"
DOWNLOAD_ROOT = Path("/downloads")


class UserError(Exception):
    """A problem with the paths or options, not with the model itself."""


class ModelNotAvailable(Exception):
    """The requested weights are not on disk and downloading is disabled."""


def is_media(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in MEDIA_SUFFIXES


def transcript_paths(media: Path) -> tuple[Path, Path]:
    """Plain transcript and timed captions, beside the media file."""
    return media.with_suffix(".txt"), media.with_suffix(".vtt")


def repo_id_for(model_name: str) -> str | None:
    if model_name in KNOWN_MODELS:
        return KNOWN_MODELS[model_name]
    if model_name.count("/") == 1:
        return model_name
    return None


def cache_dir_for(model_dir: str | Path, repo_id: str) -> Path:
    return Path(model_dir) / ("models--" + repo_id.replace("/", "--"))


def _weight_exists(path):
    """True when model.bin is a file or a symlink to a blob in this cache.

    An absolute host symlink does not pass is_file() inside the container.
    The blob is still in the mounted cache, so the model is not missing.
    """
    path = Path(path)
    if not path.is_symlink() and not path.is_file():
        return False
    try:
        _resolve_cached_file(path)
    except ModelNotAvailable:
        return False
    return True


def _has_model_bin(folder):
    folder = Path(folder)
    if not folder.is_dir():
        return False
    if _weight_exists(folder / "model.bin"):
        return True
    return any(_weight_exists(path) for path in folder.glob("snapshots/*/model.bin"))


def _directory_with_bin(folder):
    """Directory whose model.bin is this folder or one Hugging Face snapshot."""
    folder = Path(folder)
    direct = folder / "model.bin"
    if direct.is_file() or direct.is_symlink():
        if _has_model_bin(folder):
            return folder
    matches = [
        path.parent
        for path in folder.glob("snapshots/*/model.bin")
        if _has_model_bin(path.parent)
    ]
    if not matches:
        return None
    return max(matches, key=lambda path: path.stat().st_mtime)


def snapshot_directory(model_name: str, model_dir: str | Path) -> Path | None:
    """Existing checkpoint directory, or None when the cache does not have it.

    Recognizes a converted model directory, a folder named after the model,
    the older ct2/ layout, and the Hugging Face snapshot layout faster-whisper
    writes under models--<org>--<name>/.
    """
    model_dir = Path(model_dir)
    local = Path(model_name)
    if local.is_absolute() and _has_model_bin(local):
        return _directory_with_bin(local)
    named = model_dir / model_name
    if _has_model_bin(named):
        return _directory_with_bin(named)
    legacy = model_dir / "ct2" / model_name.replace("/", "--")
    if _has_model_bin(legacy):
        return _directory_with_bin(legacy)
    repo_id = repo_id_for(model_name)
    if repo_id is None:
        return None
    folder = cache_dir_for(model_dir, repo_id)
    ref = folder / "refs" / "main"
    if ref.is_file():
        revision = ref.read_text(encoding="utf-8").strip()
        if revision and revision not in {".", ".."} and "/" not in revision:
            pinned = folder / "snapshots" / revision
            if _has_model_bin(pinned):
                return pinned
    if _has_model_bin(folder):
        return _directory_with_bin(folder)
    return None


def weights_present(model_name: str, model_dir: str | Path) -> bool:
    """True when a local CTranslate2 model.bin is already available."""
    return snapshot_directory(model_name, model_dir) is not None


def validate_model_name(model_name: str) -> str:
    if Path(model_name).is_absolute():
        return model_name
    if model_name in KNOWN_MODELS:
        return model_name
    if model_name.count("/") == 1 and all(
        _safe_name(part) for part in model_name.split("/")
    ):
        return model_name
    known = ", ".join(sorted(KNOWN_MODELS))
    raise UserError(f"Unknown Whisper model '{model_name}'. Use one of: {known}.")


def _safe_name(part):
    if not part or part in {".", ".."}:
        return False
    return all(char.isalnum() or char in "._-" for char in part)


def validate_language(language: str | None) -> str | None:
    if language is None:
        return None
    if language.isalpha() and 2 <= len(language) <= 12:
        return language
    raise UserError(f"Unsupported language code '{language}'.")


def normalize_segment(segment: Any) -> dict[str, float | str]:
    if isinstance(segment, dict):
        start = segment.get("start", 0) or 0
        end = segment.get("end", start) or start
        text = segment.get("text", "")
    else:
        start = getattr(segment, "start", 0) or 0
        end = getattr(segment, "end", start) or start
        text = getattr(segment, "text", "")
    return {
        "start": float(start),
        "end": float(end),
        "text": " ".join(str(text).split()),
    }


def normalize_segments(segments: Iterable[Any]) -> list[dict[str, float | str]]:
    return [normalize_segment(segment) for segment in segments]


def format_timestamp(seconds: float) -> str:
    millis = int(round(max(0.0, float(seconds)) * 1000))
    hours, millis = divmod(millis, 3_600_000)
    minutes, millis = divmod(millis, 60_000)
    secs, millis = divmod(millis, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def cue_bounds(start: float, end: float) -> tuple[float, float]:
    start_ms = int(round(max(0.0, float(start)) * 1000))
    end_ms = int(round(max(0.0, float(end)) * 1000))
    if end_ms <= start_ms:
        end_ms = start_ms + 1
    return start_ms / 1000.0, end_ms / 1000.0


def escape_vtt(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def format_txt(segments: Iterable[Any]) -> str:
    lines = [
        segment["text"] for segment in normalize_segments(segments) if segment["text"]
    ]
    if not lines:
        return ""
    return "\n".join(lines) + "\n"


def format_vtt(segments: Iterable[Any]) -> str:
    lines = ["WEBVTT", ""]
    for segment in normalize_segments(segments):
        if not segment["text"]:
            continue
        start, end = cue_bounds(segment["start"], segment["end"])
        lines.append(f"{format_timestamp(start)} --> {format_timestamp(end)}")
        lines.append(escape_vtt(segment["text"]))
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def collect_media(paths: Iterable[str | Path]) -> list[Path]:
    """Video and audio files under paths. Photos and other files are skipped.

    A path that is itself a file must be video or audio. A directory that
    contains only photos contributes nothing.
    """
    found = []
    seen = set()
    for raw in paths:
        path = Path(raw)
        if not path.exists():
            raise UserError(f"No such file: {shown_path(path)}")
        if path.is_file():
            candidates = [path]
        else:
            candidates = sorted(item for item in path.rglob("*") if item.is_file())
        for candidate in candidates:
            if not is_media(candidate):
                if path.is_file():
                    raise UserError(
                        f"{shown_path(path)} is not a video or audio file. "
                        "This command transcribes speech in the audio track."
                    )
                continue
            key = candidate.resolve()
            if key in seen:
                continue
            seen.add(key)
            found.append(candidate)
    return found


def _relative_to_root(path, root):
    try:
        return path.resolve().relative_to(Path(root).resolve())
    except (ValueError, OSError):
        return None


def shown_path(path: str | Path) -> str:
    """Console path under downloads/. Files are still opened at their real path.

    REELBOX_DOWNLOADS_DISPLAY is only a root to strip. It is never printed,
    so a Mac folder such as /Users/.../downloads does not show up in the log.
    """
    path = Path(path)
    roots = [DOWNLOAD_ROOT]
    display = os.environ.get("REELBOX_DOWNLOADS_DISPLAY")
    if display:
        roots.append(display)
    for root in roots:
        relative = _relative_to_root(path, root)
        if relative is None:
            continue
        if relative == Path("."):
            return "downloads"
        return "downloads/" + relative.as_posix()
    return str(path)


def write_text(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".partial")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def write_transcripts(media: Path, segments: Iterable[Any]) -> tuple[Path, Path]:
    txt_path, vtt_path = transcript_paths(media)
    write_text(txt_path, format_txt(segments))
    write_text(vtt_path, format_vtt(segments))
    return txt_path, vtt_path


def cache_display(model_dir: str | Path) -> str:
    shown = os.environ.get("REELBOX_WHISPER_CACHE_DISPLAY")
    if shown:
        return shown
    return str(model_dir)


def download_spec(model_name: str, model_dir: str | Path) -> dict[str, Any]:
    """Arguments for a visible Hugging Face download of one checkpoint.

    `medium` is Systran/faster-whisper-medium, the multilingual weights.
    `medium.en` is a different repo and is not the default.
    """
    repo_id = repo_id_for(model_name)
    if repo_id is None:
        raise UserError(
            f"Whisper model '{model_name}' cannot be downloaded. "
            "Pass --model with a known size or a local model directory."
        )
    return {
        "repo_id": repo_id,
        "cache_dir": str(Path(model_dir)),
        "allow_patterns": [
            "config.json",
            "preprocessor_config.json",
            "model.bin",
            "tokenizer.json",
            "vocabulary.*",
        ],
    }


# Resident memory the checkpoint needs inside the container, including the
# runtime, not just the weight file. A Podman machine often has 2 GiB. Loading
# medium there is killed after the file list is printed and before any
# transcript is written.
#
# Matched in order, first hit wins. Distil names come before large, medium,
# and small because those words also appear in the distil names.
# distil-large-v2, distil-large-v3, and distil-large-v3.5 are about 1.5 GB of
# weights (756M parameters), the same class as medium, not the 3 GB large
# checkpoint. distil-medium.en is 394M and distil-small.en is 166M.
_RAM_NEED = (
    ("distil-large", 4 * 1024**3),
    ("distil-medium", 2816 * 1024**2),
    ("distil-small", 1800 * 1024**2),
    ("turbo", 4 * 1024**3),
    ("large", 7 * 1024**3),
    ("medium", 4 * 1024**3),
    ("small", 2300 * 1024**2),
    ("base", 1200 * 1024**2),
    ("tiny", 800 * 1024**2),
)
_FALLBACK = ("large-v3", "medium", "small", "base", "tiny")
_FALLBACK_EN = ("medium.en", "small.en", "base.en", "tiny.en")


def ram_needed(model_name: str) -> int:
    lowered = model_name.lower()
    for key, need in _RAM_NEED:
        if key in lowered:
            return need
    return 4 * 1024**3


def mem_available_bytes() -> int | None:
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


def _format_bytes(count):
    gib = count / (1024**3)
    if gib >= 1:
        return f"{gib:.1f} GiB"
    return f"{count // (1024**2)} MiB"


def _fallback_models(requested):
    if str(requested).lower().endswith(".en"):
        return _FALLBACK_EN
    return _FALLBACK


def fallback_chain(
    requested: str, available: int | None
) -> tuple[list[str], str | None]:
    """Models to try, smallest last.

    The requested checkpoint is first when it fits. A Podman machine that
    cannot hold it would otherwise be killed during load, after the file
    list and before any transcript exists. Later names are tried only if
    that load is killed. An English checkpoint falls back through English
    checkpoints. A custom repo without a known size keeps the default.
    """
    if available is None or Path(requested).is_absolute():
        return [requested], None
    ordered = [
        name
        for name in _fallback_models(requested)
        if ram_needed(name) <= ram_needed(requested)
    ]
    if not ordered:
        ordered = ["tiny.en" if str(requested).lower().endswith(".en") else "tiny"]
    fitting = [name for name in ordered if ram_needed(name) <= available]
    if not fitting:
        fitting = [ordered[-1]]
    if ram_needed(requested) <= available and requested not in fitting:
        fitting.insert(0, requested)
    note = None
    if fitting[0] != requested and ram_needed(requested) > available:
        note = (
            f"Whisper {requested} needs about {_format_bytes(ram_needed(requested))} "
            f"of free RAM and this container has {_format_bytes(available)}. "
            f"Loading {requested} is killed before any transcript is written, "
            f"so this run uses {fitting[0]}. For {requested}, stop the Podman "
            f"machine, run `podman machine set --memory 8192`, start it, and "
            f"transcribe again with --force."
        )
    return fitting, note


def _blob_for_host_link(link, target):
    """Blob in this cache when a symlink uses a host-absolute path.

    Snapshots live at ``<repo>/snapshots/<rev>/<file>`` and point at
    ``<repo>/blobs/<hash>``. A tool that rewrote the link as
    ``/Users/.../blobs/<hash>`` still names the hash. The file is the blob
    in the mounted repo.
    """
    link = Path(link)
    snapshots = link.parent.parent
    if snapshots.name != "snapshots":
        return None
    blob = snapshots.parent / "blobs" / Path(target).name
    if blob.is_file() or blob.is_symlink():
        return blob
    return None


def _resolve_cached_file(path, depth=0):
    """Regular file for a cache entry. Does not rewrite the cache.

    Hugging Face stores model.bin as a symlink into blobs/. A Podman volume
    on macOS often will not open that symlink. readlink still names the blob,
    which is a regular file in the same cache. An absolute link into the host
    cache is mapped back onto that blob so the weights are not downloaded again.
    """
    path = Path(path)
    if depth > 8:
        raise ModelNotAvailable(f"Whisper weight {path} is a symlink loop.")
    if path.is_symlink():
        link = os.readlink(path)
        target = Path(link)
        if not target.is_absolute():
            target = path.parent / link
        target = Path(os.path.normpath(str(target)))
        if target.is_symlink() or target.is_file():
            return _resolve_cached_file(target, depth + 1)
        blob = _blob_for_host_link(path, target)
        if blob is not None:
            return _resolve_cached_file(blob, depth + 1)
        resolved = Path(os.path.realpath(path))
        if resolved.is_file() and not resolved.is_symlink():
            return resolved
        raise ModelNotAvailable(f"Whisper weight {path} points at missing {target}.")
    if path.is_file():
        return path
    raise ModelNotAvailable(f"Whisper weight {path} is missing.")


def _contains_symlink(folder):
    return any(path.is_symlink() for path in Path(folder).rglob("*"))


def _delete_temp_copy(path):
    """Remove one reelbox-whisper temp directory, and nothing else."""
    if path is None:
        return
    text = str(path).strip()
    if not text:
        return
    path = Path(text)
    if not path.name.startswith("reelbox-whisper-"):
        return
    if path.is_symlink() or not path.is_dir():
        return
    root = Path(tempfile.gettempdir()).resolve()
    try:
        parent = path.parent.resolve()
    except OSError:
        return
    if parent != root:
        return
    shutil.rmtree(path, ignore_errors=True)


def _announce_temp(path):
    print(f"TEMP\t{path}", flush=True)


def _materialize_snapshot(snapshot, announce_temp=None):
    """Temporary directory of regular files. The cache is left unchanged.

    The directory is announced before the copy so a killed worker can be
    cleaned up by its parent. A failed copy removes the directory immediately.
    """
    snapshot = Path(snapshot)
    dest = Path(tempfile.mkdtemp(prefix="reelbox-whisper-"))
    atexit.register(_delete_temp_copy, dest)
    if announce_temp is not None:
        announce_temp(dest)
    try:
        for path in snapshot.rglob("*"):
            if path.is_dir() and not path.is_symlink():
                (dest / path.relative_to(snapshot)).mkdir(parents=True, exist_ok=True)
                continue
            if not path.is_file() and not path.is_symlink():
                continue
            rel = path.relative_to(snapshot)
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(_resolve_cached_file(path), target)
        weight = dest / "model.bin"
        if not weight.is_file() or weight.is_symlink():
            raise ModelNotAvailable(
                f"Whisper model has no usable model.bin in {snapshot}."
            )
        return dest
    except BaseException:
        _delete_temp_copy(dest)
        raise


def readable_model_dir(
    snapshot: str | Path, announce_temp: Callable[[Path], None] | None = None
) -> Path:
    """Directory CTranslate2 can open.

    Regular files are used in place. Hugging Face symlinks are not: a Podman
    volume on macOS often leaves them unreadable, and CTranslate2 then aborts
    before any transcript is written. Those entries are copied to a temporary
    directory for this process. The copy is removed when the worker exits or
    falls back. It is not written back into the cache.
    """
    snapshot = Path(snapshot)
    weight = snapshot / "model.bin"
    if weight.is_file() and not weight.is_symlink() and not _contains_symlink(snapshot):
        return snapshot
    return _materialize_snapshot(snapshot, announce_temp=announce_temp)


def prepare_model_dir(
    model_name: str,
    model_dir: str | Path,
    allow_download: bool,
    snapshot_download: Callable[..., Any] | None = None,
    announce_temp: Callable[[Path], None] | None = None,
) -> Path:
    """Return a directory of model files for one checkpoint.

    A model already in the cache is reused. Nothing is downloaded, and the
    cache is not copied into another directory inside the repo.
    """
    model_name = validate_model_name(model_name)
    model_dir = Path(model_dir)
    found = snapshot_directory(model_name, model_dir)
    if found is None:
        if not allow_download:
            raise ModelNotAvailable(
                f"Whisper model '{model_name}' is not in {cache_display(model_dir)}. "
                "Run transcribe once so it can be downloaded, "
                "or set WHISPER_MODEL to a local model directory."
            )
        if snapshot_download is None:
            from huggingface_hub import snapshot_download as snapshot_download
        print(
            f"downloading Whisper {model_name} into {cache_display(model_dir)}",
            file=sys.stderr,
            flush=True,
        )
        spec = download_spec(model_name, model_dir)
        model_dir.mkdir(parents=True, exist_ok=True)
        snapshot_download(
            repo_id=spec["repo_id"],
            cache_dir=spec["cache_dir"],
            allow_patterns=spec["allow_patterns"],
            local_files_only=False,
        )
        found = snapshot_directory(model_name, model_dir)
        if found is None:
            raise ModelNotAvailable(
                f"Whisper model '{model_name}' has no usable model.bin in {model_dir}."
            )
    return readable_model_dir(found, announce_temp=announce_temp)


def transcribe_file(
    media: Path, model: Any, language: str | None = None
) -> list[dict[str, float | str]]:
    """Transcribe speech. Language is detected when language is omitted.

    No initial prompt and no word list: those bias the decoder toward a
    vocabulary and are not used here.
    """
    options = {"vad_filter": True}
    if language:
        options["language"] = language
    segments, _info = model.transcribe(str(media), **options)
    return normalize_segments(segments)


def whisper_factory(model_name: str, **kwargs: Any) -> Any:
    from faster_whisper import WhisperModel

    kwargs.setdefault("cpu_threads", 4)
    return WhisperModel(model_name, **kwargs)


def allow_download_from_env() -> bool:
    raw = os.environ.get("REELBOX_WHISPER_ALLOW_DOWNLOAD")
    if raw is None or raw.strip() == "":
        return True
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def run(
    paths: Iterable[str | Path],
    model_name: str,
    model_dir: str | Path,
    allow_download: bool,
    force: bool,
    language: str | None,
    factory: Callable[..., Any] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr
    media_files = collect_media(paths)
    pending = []
    for media in media_files:
        txt_path, _vtt_path = transcript_paths(media)
        if not force and txt_path.is_file():
            print(f"skip {shown_path(media)} (transcript exists)", file=stdout)
            continue
        pending.append(media)
    if not media_files:
        print("No video or audio files to transcribe.", file=stdout)
        return 0
    if not pending:
        print(
            "Nothing to transcribe. Pass --force to replace existing transcripts.",
            file=stdout,
        )
        return 0
    # Say what will happen before the model loads. A medium download is large
    # and, without this, --force looks idle until the weights finish arriving.
    # Tests pass a factory and stay in-process. A real run uses a child
    # process so a killed model load can fall back to a smaller checkpoint
    # and still write a transcript for every selected file.
    chain = [model_name]
    note = None
    if factory is None:
        chain, note = fallback_chain(model_name, mem_available_bytes())
    if note:
        print(note, file=stderr, flush=True)
    action = "re-transcribing" if force else "transcribing"
    print(
        f"{action} {len(pending)} file(s) with Whisper {chain[0]}",
        file=stdout,
        flush=True,
    )
    for media in pending:
        print(f"  {shown_path(media)}", file=stdout, flush=True)
    if factory is None:
        return drive_transcription(
            pending,
            chain,
            lambda name: _start_production_worker(
                name,
                model_dir,
                allow_download,
                language,
            ),
            stdout,
            stderr,
        )
    model = factory(
        chain[0],
        device="cpu",
        compute_type="int8",
        local_files_only=not allow_download,
    )
    status = 0
    for media in pending:
        print(f"transcribing {shown_path(media)}", file=stdout, flush=True)
        try:
            segments = transcribe_file(media, model, language)
            txt_path, _vtt_path = write_transcripts(media, segments)
            if not format_txt(segments).strip():
                print(f"no speech detected in {shown_path(media)}", file=stdout)
        except Exception as exc:
            print(f"failed {shown_path(media)}: {exc}", file=stderr)
            status = 1
            continue
        print(f"wrote {shown_path(txt_path)}", file=stdout)
    return status


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="reelbox transcribe",
        description="Transcribe speech from a downloaded video into a .txt file beside it.",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("REELBOX_WHISPER_MODEL", DEFAULT_MODEL),
        help="Whisper model size (default: medium, multilingual). CPU int8.",
    )
    parser.add_argument(
        "--language",
        default=None,
        help="Language code such as en. Omit to detect it.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Write the transcript again when a .txt file is already there.",
    )
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="Use weights already in the model cache and do not download them.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Video or audio files, or folders. Default: /downloads.",
    )
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def worker_main(
    model_name: str,
    model_dir: str | Path,
    allow_download: bool,
    language: str | None,
    factory: Callable[..., Any] | None = None,
    snapshot_download: Callable[..., Any] | None = None,
    stdin: Iterable[str] | None = None,
) -> int:
    """Load one model, then transcribe paths from stdin. One path per line.

    The parent restarts this process if it is killed, so one video cannot
    throw away the rest of the batch. A temporary copy of a symlinked
    checkpoint is removed when this process exits.
    """
    factory = factory or whisper_factory
    source = sys.stdin if stdin is None else stdin
    directory = None
    try:
        try:
            directory = prepare_model_dir(
                model_name,
                model_dir,
                allow_download,
                snapshot_download=snapshot_download,
                announce_temp=_announce_temp,
            )
            model = factory(
                str(directory),
                device="cpu",
                compute_type="int8",
                local_files_only=True,
            )
        except Exception as exc:
            print(f"FAIL\t{exc}", flush=True)
            return 1
        print("READY", flush=True)
        for line in source:
            media = Path(line.rstrip("\n"))
            if not str(media):
                continue
            try:
                segments = transcribe_file(media, model, language)
                write_transcripts(media, segments)
                if not format_txt(segments).strip():
                    print("EMPTY", flush=True)
                else:
                    print("OK", flush=True)
            except Exception as exc:
                print(f"FAIL\t{exc}", flush=True)
        return 0
    finally:
        _delete_temp_copy(directory)


def _start_production_worker(model_name, model_dir, allow_download, language):
    import subprocess

    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        "--model",
        model_name,
    ]
    if language:
        command.extend(["--language", language])
    if not allow_download:
        command.append("--no-download")
    return subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=None,
        text=True,
        bufsize=1,
    )


def drive_transcription(
    pending: list[Path],
    models: list[str],
    start_worker: Callable[[str], Any],
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    """Transcribe pending files, trying a smaller model if a load is killed."""
    if not models:
        print("No Whisper model can run in this container.", file=stderr)
        return 1
    state = {
        "name": models[0],
        "next": 1,
        "proc": None,
        "done": 0,
        "temps": [],
    }

    def release_owned_temps(force: bool = False) -> None:
        proc = state["proc"]
        if not force and proc is not None and proc.poll() is None:
            return
        for raw in state["temps"]:
            _delete_temp_copy(raw)
        state["temps"] = []

    def shutdown(proc: Any) -> None:
        import subprocess

        if proc is None or proc.poll() is not None:
            return
        try:
            proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
            except OSError:
                pass
            proc.wait(timeout=60)

    def read_banner(proc: Any) -> tuple[list[str], str]:
        temps = []
        line = ""
        if proc.stdout is None:
            return temps, line
        while True:
            line = proc.stdout.readline()
            if line.startswith("TEMP\t"):
                temps.append(line.split("\t", 1)[1].strip())
                continue
            return temps, line

    def ensure_worker(downgrade: bool) -> bool:
        proc = state["proc"]
        if proc is not None and proc.poll() is None:
            return True
        release_owned_temps()
        while True:
            name = state["name"]
            print(f"loading Whisper {name} on CPU", file=stderr, flush=True)
            proc = start_worker(name)
            state["proc"] = proc
            temps, line = read_banner(proc)
            state["temps"] = temps
            if line.strip() == "READY":
                return True
            code = proc.poll()
            if code is None:
                try:
                    proc.kill()
                except OSError:
                    pass
                try:
                    code = proc.wait()
                except Exception:
                    code = proc.poll()
            detail = line.strip()
            if detail.startswith("FAIL\t"):
                detail = detail.split("\t", 1)[1]
            print(
                f"Whisper {name} stopped before transcription (exit {code}). {detail}",
                file=stderr,
                flush=True,
            )
            release_owned_temps(force=True)
            state["proc"] = None
            if not downgrade or state["next"] >= len(models):
                return False
            state["name"] = models[state["next"]]
            state["next"] += 1
            print(f"using Whisper {state['name']} instead", file=stderr, flush=True)

    try:
        if not ensure_worker(True):
            return 1
        status = 0
        index = 0
        attempts = {}
        while index < len(pending):
            media = pending[index]
            print(f"transcribing {shown_path(media)}", file=stdout, flush=True)
            proc = state["proc"]
            if proc is None or proc.poll() is not None:
                if not ensure_worker(state["done"] == 0):
                    print(
                        f"failed {shown_path(media)}: transcribe process exited",
                        file=stderr,
                    )
                    return 1
                proc = state["proc"]
            try:
                proc.stdin.write(f"{media}\n")
                proc.stdin.flush()
            except (BrokenPipeError, OSError):
                line = ""
            else:
                line = proc.stdout.readline() if proc.stdout is not None else ""
            if not line:
                attempts[str(media)] = attempts.get(str(media), 0) + 1
                proc = state["proc"]
                if proc is not None and proc.poll() is None:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                    try:
                        proc.wait(timeout=60)
                    except Exception:
                        pass
                release_owned_temps(force=True)
                state["proc"] = None
                if attempts[str(media)] > 1 or not ensure_worker(state["done"] == 0):
                    print(
                        f"failed {shown_path(media)}: transcribe process exited",
                        file=stderr,
                    )
                    status = 1
                    index += 1
                    continue
                continue
            kind, _, detail = line.rstrip("\n").partition("\t")
            txt_path, _vtt_path = transcript_paths(media)
            if kind == "OK":
                state["done"] += 1
                print(f"wrote {shown_path(txt_path)}", file=stdout, flush=True)
            elif kind == "EMPTY":
                state["done"] += 1
                print(
                    f"no speech detected in {shown_path(media)}",
                    file=stdout,
                    flush=True,
                )
                print(f"wrote {shown_path(txt_path)}", file=stdout, flush=True)
            else:
                status = 1
                print(
                    f"failed {shown_path(media)}: {detail or kind}",
                    file=stderr,
                    flush=True,
                )
            index += 1
        return status
    finally:
        try:
            shutdown(state["proc"])
        finally:
            release_owned_temps(force=True)


def main(argv: list[str] | None = None) -> int:
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    args = parse_args(sys.argv[1:] if argv is None else argv)
    language = validate_language(args.language)
    allow_download = allow_download_from_env()
    if args.no_download:
        allow_download = False
    model_dir = Path(os.environ.get("REELBOX_WHISPER_MODEL_DIR", DEFAULT_MODEL_DIR))
    if args.worker:
        return worker_main(args.model, model_dir, allow_download, language)
    paths = [Path(path) for path in args.paths] or [DOWNLOAD_ROOT]
    return run(
        paths,
        model_name=args.model,
        model_dir=model_dir,
        allow_download=allow_download,
        force=args.force,
        language=language,
    )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (UserError, ModelNotAvailable) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
