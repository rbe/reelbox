#!/usr/bin/env python3
"""Transcribe speech from the audio track of a downloaded video.

Writes a plain-text transcript next to the media file, and a WebVTT file
with the same words and timings. Inference is CPU-only through faster-whisper.
No API key is read.

Weights are loaded from REELBOX_WHISPER_MODEL_DIR. A download happens only when
that directory does not already contain the model and
REELBOX_WHISPER_ALLOW_DOWNLOAD is enabled. Tests leave the download disabled
and pass a fake model, so they never need the weights.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Short names accepted by faster-whisper 1.2.1. The values are the Hugging Face
# repo ids its downloader caches under models--<org>--<name>/.
KNOWN_MODELS = {
    'tiny.en': 'Systran/faster-whisper-tiny.en',
    'tiny': 'Systran/faster-whisper-tiny',
    'base.en': 'Systran/faster-whisper-base.en',
    'base': 'Systran/faster-whisper-base',
    'small.en': 'Systran/faster-whisper-small.en',
    'small': 'Systran/faster-whisper-small',
    'medium.en': 'Systran/faster-whisper-medium.en',
    'medium': 'Systran/faster-whisper-medium',
    'large-v1': 'Systran/faster-whisper-large-v1',
    'large-v2': 'Systran/faster-whisper-large-v2',
    'large-v3': 'Systran/faster-whisper-large-v3',
    'large': 'Systran/faster-whisper-large-v3',
    'distil-large-v2': 'Systran/faster-distil-whisper-large-v2',
    'distil-medium.en': 'Systran/faster-distil-whisper-medium.en',
    'distil-small.en': 'Systran/faster-distil-whisper-small.en',
    'distil-large-v3': 'Systran/faster-distil-whisper-large-v3',
    'distil-large-v3.5': 'distil-whisper/distil-large-v3.5-ct2',
    'large-v3-turbo': 'mobiuslabsgmbh/faster-whisper-large-v3-turbo',
    'turbo': 'mobiuslabsgmbh/faster-whisper-large-v3-turbo',
}

MEDIA_SUFFIXES = {
    '.mp4', '.m4v', '.mov', '.mkv', '.webm', '.avi',
    '.mp3', '.m4a', '.wav', '.flac', '.ogg', '.opus', '.aac',
}

DEFAULT_MODEL = 'medium'
DEFAULT_MODEL_DIR = '/var/cache/whisper'
DOWNLOAD_ROOT = Path('/downloads')


class UserError(Exception):
    """A problem with the paths or options, not with the model itself."""


class ModelNotAvailable(Exception):
    """The requested weights are not on disk and downloading is disabled."""


def is_media(path):
    return path.is_file() and path.suffix.lower() in MEDIA_SUFFIXES


def transcript_paths(media):
    """Plain transcript and timed captions, beside the media file."""
    return media.with_suffix('.txt'), media.with_suffix('.vtt')


def repo_id_for(model_name):
    if model_name in KNOWN_MODELS:
        return KNOWN_MODELS[model_name]
    if model_name.count('/') == 1:
        return model_name
    return None


def cache_dir_for(model_dir, repo_id):
    return Path(model_dir) / ('models--' + repo_id.replace('/', '--'))


def _has_model_bin(folder):
    folder = Path(folder)
    if not folder.is_dir():
        return False
    if (folder / 'model.bin').is_file():
        return True
    return any(path.is_file() for path in folder.glob('snapshots/*/model.bin'))


def weights_present(model_name, model_dir):
    """True when a local CTranslate2 model.bin is already available.

    Recognizes a converted model directory, a folder named after the model
    inside the cache, and the Hugging Face snapshot layout faster-whisper
    writes when download_root is the cache directory.
    """
    local = Path(model_name)
    if local.is_absolute() and _has_model_bin(local):
        return True
    named = Path(model_dir) / model_name
    if _has_model_bin(named):
        return True
    repo_id = repo_id_for(model_name)
    if repo_id is None:
        return False
    return _has_model_bin(cache_dir_for(model_dir, repo_id))


def validate_model_name(model_name):
    if Path(model_name).is_absolute():
        return model_name
    if model_name in KNOWN_MODELS:
        return model_name
    if (
        model_name.count('/') == 1
        and all(_safe_name(part) for part in model_name.split('/'))
    ):
        return model_name
    known = ', '.join(sorted(KNOWN_MODELS))
    raise UserError(f"Unknown Whisper model '{model_name}'. Use one of: {known}.")


def _safe_name(part):
    if not part or part in {'.', '..'}:
        return False
    return all(char.isalnum() or char in '._-' for char in part)


def validate_language(language):
    if language is None:
        return None
    if language.isalpha() and 2 <= len(language) <= 12:
        return language
    raise UserError(f"Unsupported language code '{language}'.")


def normalize_segment(segment):
    if isinstance(segment, dict):
        start = segment.get('start', 0) or 0
        end = segment.get('end', start) or start
        text = segment.get('text', '')
    else:
        start = getattr(segment, 'start', 0) or 0
        end = getattr(segment, 'end', start) or start
        text = getattr(segment, 'text', '')
    return {
        'start': float(start),
        'end': float(end),
        'text': ' '.join(str(text).split()),
    }


def normalize_segments(segments):
    return [normalize_segment(segment) for segment in segments]


def format_timestamp(seconds):
    millis = int(round(max(0.0, float(seconds)) * 1000))
    hours, millis = divmod(millis, 3_600_000)
    minutes, millis = divmod(millis, 60_000)
    secs, millis = divmod(millis, 1000)
    return f'{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}'


def cue_bounds(start, end):
    start_ms = int(round(max(0.0, float(start)) * 1000))
    end_ms = int(round(max(0.0, float(end)) * 1000))
    if end_ms <= start_ms:
        end_ms = start_ms + 1
    return start_ms / 1000.0, end_ms / 1000.0


def escape_vtt(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def format_txt(segments):
    lines = [segment['text'] for segment in normalize_segments(segments) if segment['text']]
    if not lines:
        return ''
    return '\n'.join(lines) + '\n'


def format_vtt(segments):
    lines = ['WEBVTT', '']
    for segment in normalize_segments(segments):
        if not segment['text']:
            continue
        start, end = cue_bounds(segment['start'], segment['end'])
        lines.append(f'{format_timestamp(start)} --> {format_timestamp(end)}')
        lines.append(escape_vtt(segment['text']))
        lines.append('')
    return '\n'.join(lines).rstrip('\n') + '\n'


def collect_media(paths):
    """Video and audio files under paths. Photos and other files are skipped.

    A path that is itself a file must be video or audio. A directory that
    contains only photos contributes nothing.
    """
    found = []
    seen = set()
    for raw in paths:
        path = Path(raw)
        if not path.exists():
            raise UserError(f'No such file: {path}')
        if path.is_file():
            candidates = [path]
        else:
            candidates = sorted(item for item in path.rglob('*') if item.is_file())
        for candidate in candidates:
            if not is_media(candidate):
                if path.is_file():
                    raise UserError(
                        f'{path} is not a video or audio file. '
                        'This command transcribes speech in the audio track.'
                    )
                continue
            key = candidate.resolve()
            if key in seen:
                continue
            seen.add(key)
            found.append(candidate)
    return found


def shown_path(path):
    """Host path when the wrapper told us how downloads/ is displayed."""
    path = Path(path)
    display = os.environ.get('REELBOX_DOWNLOADS_DISPLAY')
    try:
        relative = path.resolve().relative_to(DOWNLOAD_ROOT.resolve())
    except ValueError:
        return str(path)
    if display:
        return str(Path(display) / relative)
    return str(DOWNLOAD_ROOT / relative)


def write_text(path, text):
    temporary = path.with_name(path.name + '.partial')
    temporary.write_text(text, encoding='utf-8')
    temporary.replace(path)


def write_transcripts(media, segments):
    txt_path, vtt_path = transcript_paths(media)
    write_text(txt_path, format_txt(segments))
    write_text(vtt_path, format_vtt(segments))
    return txt_path, vtt_path


def cache_display(model_dir):
    shown = os.environ.get('REELBOX_WHISPER_CACHE_DISPLAY')
    if shown:
        return shown
    return str(model_dir)


def download_spec(model_name, model_dir):
    """Arguments for a visible Hugging Face download of one checkpoint.

    `medium` is Systran/faster-whisper-medium, the multilingual weights.
    `medium.en` is a different repo and is not the default.
    """
    repo_id = repo_id_for(model_name)
    if repo_id is None:
        raise UserError(
            f"Whisper model '{model_name}' cannot be downloaded. "
            'Pass --model with a known size or a local model directory.'
        )
    return {
        'repo_id': repo_id,
        'cache_dir': str(Path(model_dir)),
        'allow_patterns': [
            'config.json',
            'preprocessor_config.json',
            'model.bin',
            'tokenizer.json',
            'vocabulary.*',
        ],
    }


def download_weights(model_name, model_dir, snapshot_download=None):
    if snapshot_download is None:
        from huggingface_hub import snapshot_download as snapshot_download
    spec = download_spec(model_name, model_dir)
    print(
        f'downloading Whisper {model_name} into {cache_display(model_dir)}',
        flush=True,
    )
    Path(model_dir).mkdir(parents=True, exist_ok=True)
    snapshot_download(**spec)


def transcribe_file(media, model, language=None):
    """Transcribe speech. Language is detected when language is omitted.

    No initial prompt and no word list: those bias the decoder toward a
    vocabulary and are not used here.
    """
    options = {'vad_filter': True}
    if language:
        options['language'] = language
    segments, _info = model.transcribe(str(media), **options)
    return normalize_segments(segments)


def whisper_factory(model_name, **kwargs):
    from faster_whisper import WhisperModel
    print(f'loading Whisper {model_name} on CPU', flush=True)
    return WhisperModel(model_name, **kwargs)


def load_model(model_name, model_dir, allow_download, factory=None, download=None):
    """Load a CPU int8 model. Does not download when allow_download is false.

    A real run downloads the checkpoint itself, with a progress line, before
    constructing WhisperModel. Tests pass factory or download and never touch
    the network.
    """
    model_name = validate_model_name(model_name)
    model_dir = Path(model_dir)
    fetcher = download
    if fetcher is None and factory is None:
        fetcher = download_weights
    factory = factory or whisper_factory
    kwargs = {
        'device': 'cpu',
        'compute_type': 'int8',
        'local_files_only': not allow_download,
    }
    local = Path(model_name)
    if local.is_absolute():
        if not _has_model_bin(local):
            raise ModelNotAvailable(
                f"Whisper model directory {local} has no model.bin."
            )
        return factory(str(local), **kwargs)
    present = weights_present(model_name, model_dir)
    if not present and not allow_download:
        raise ModelNotAvailable(
            f"Whisper model '{model_name}' is not in {model_dir}. "
            'Run transcribe once so it can be downloaded, '
            'or set WHISPER_MODEL to a local model directory.'
        )
    if not present and allow_download and fetcher is not None:
        fetcher(model_name, model_dir)
        present = weights_present(model_name, model_dir)
    # Weights that are already on disk stay local, including when a later
    # run would otherwise be allowed to download. That keeps an offline
    # re-run from asking the network for the same model.
    kwargs['local_files_only'] = present or not allow_download
    if not present:
        model_dir.mkdir(parents=True, exist_ok=True)
    kwargs['download_root'] = str(model_dir)
    return factory(model_name, **kwargs)


def allow_download_from_env():
    raw = os.environ.get('REELBOX_WHISPER_ALLOW_DOWNLOAD')
    if raw is None or raw.strip() == '':
        return True
    return raw.strip().lower() not in {'0', 'false', 'no', 'off'}


def run(paths, model_name, model_dir, allow_download, force, language,
        factory=None, stdout=None, stderr=None):
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr
    media_files = collect_media(paths)
    pending = []
    for media in media_files:
        txt_path, _vtt_path = transcript_paths(media)
        if not force and txt_path.is_file():
            print(f'skip {shown_path(media)} (transcript exists)', file=stdout)
            continue
        pending.append(media)
    if not media_files:
        print('No video or audio files to transcribe.', file=stdout)
        return 0
    if not pending:
        print(
            'Nothing to transcribe. Pass --force to replace existing transcripts.',
            file=stdout,
        )
        return 0
    # Say what will happen before the model loads. A medium download is large
    # and, without this, --force looks idle until the weights finish arriving.
    action = 're-transcribing' if force else 'transcribing'
    print(
        f'{action} {len(pending)} file(s) with Whisper {model_name}',
        file=stdout,
        flush=True,
    )
    for media in pending:
        print(f'  {shown_path(media)}', file=stdout, flush=True)
    model = load_model(model_name, model_dir, allow_download, factory=factory)
    status = 0
    for media in pending:
        print(f'transcribing {shown_path(media)}', file=stdout, flush=True)
        try:
            segments = transcribe_file(media, model, language)
            txt_path, _vtt_path = write_transcripts(media, segments)
            if not format_txt(segments).strip():
                print(f'no speech detected in {shown_path(media)}', file=stdout)
        except Exception as exc:
            print(f'failed {shown_path(media)}: {exc}', file=stderr)
            status = 1
            continue
        print(f'wrote {shown_path(txt_path)}', file=stdout)
    return status


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog='reelbox transcribe',
        description='Transcribe speech from a downloaded video into a .txt file beside it.',
    )
    parser.add_argument(
        '--model',
        default=os.environ.get('REELBOX_WHISPER_MODEL', DEFAULT_MODEL),
        help='Whisper model size (default: medium, multilingual). CPU int8.',
    )
    parser.add_argument(
        '--language',
        default=None,
        help='Language code such as en. Omit to detect it.',
    )
    parser.add_argument(
        '--force',
        action='store_true',
        help='Write the transcript again when a .txt file is already there.',
    )
    parser.add_argument(
        '--no-download',
        action='store_true',
        help='Use weights already in the model cache and do not download them.',
    )
    parser.add_argument(
        'paths',
        nargs='*',
        help='Video or audio files, or folders. Default: /downloads.',
    )
    return parser.parse_args(argv)


def main(argv=None):
    os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY', '1')
    args = parse_args(sys.argv[1:] if argv is None else argv)
    language = validate_language(args.language)
    allow_download = allow_download_from_env()
    if args.no_download:
        allow_download = False
    paths = [Path(path) for path in args.paths] or [DOWNLOAD_ROOT]
    model_dir = Path(os.environ.get('REELBOX_WHISPER_MODEL_DIR', DEFAULT_MODEL_DIR))
    return run(
        paths,
        model_name=args.model,
        model_dir=model_dir,
        allow_download=allow_download,
        force=args.force,
        language=language,
    )


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (UserError, ModelNotAvailable) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
