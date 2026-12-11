# Runtime image for yt-dlp. The published name is ghcr.io/rbe/reelbox.
# Build it with make build. That tags localhost/reelbox:local and saves
# build/image/reelbox-image.tar. publish-container builds this file again for
# linux/amd64 and linux/arm64.
#
# The Dockerfiles under yt-dlp's bundle/docker directory build the upstream
# executable. They are not an image you run to download anything. There is
# no official yt-dlp download image.
#
# Pinned to a stable yt-dlp release so a rebuild is repeatable. Instagram
# changes often; use `make build CHANNEL=nightly` when a reel that you can
# open in a browser fails in this image.
#
#   make build
#   make build CHANNEL=nightly
#   make build ARGS="--build-arg YT_DLP_VERSION=2026.10.21"

FROM python:3.13-slim-bookworm

ARG YT_DLP_CHANNEL=stable
ARG YT_DLP_VERSION=2026.10.21

# ffmpeg merges separate video and audio. ca-certificates is required for
# HTTPS. deno runs yt-dlp-ejs, which YouTube needs. curl-cffi is the
# impersonation library yt-dlp uses when a site fingerprints TLS (Instagram).
# faster-whisper transcribes speech on CPU. av is pinned because 1.2.1
# decodes audio with the PyAV 16 API; PyAV 19 changed av.open. The Whisper
# weights are not in the image. ./reelbox mounts the host Hugging Face hub
# cache, and a model already in that cache is not downloaded again.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        ffmpeg \
        tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && if [ "$YT_DLP_CHANNEL" = "nightly" ]; then \
        pip install --no-cache-dir --pre "yt-dlp[default,curl-cffi,deno]"; \
      else \
        pip install --no-cache-dir "yt-dlp[default,curl-cffi,deno]==${YT_DLP_VERSION}"; \
      fi \
    && pip install --no-cache-dir "faster-whisper==1.2.1" "av==16.1.0"

COPY server/plugins/instagram-saved/yt_dlp_plugins /etc/yt-dlp/plugins/instagram-saved/yt_dlp_plugins
COPY server/config/yt-dlp.conf /etc/yt-dlp/config
COPY server/image/entrypoint.py /usr/local/bin/reelbox-entrypoint
COPY server/image/transcribe.py /usr/local/bin/reelbox-transcribe

# Fail the build if a recommended dependency is missing, or if the
# saved-posts plugin was not discovered the way a real download loads it.
# `yt-dlp --list-extractors` prints before plugins are loaded, so it cannot
# be used for this check. See yt-dlp README, DEPENDENCIES.
RUN chmod 755 /usr/local/bin/reelbox-entrypoint /usr/local/bin/reelbox-transcribe \
    && yt-dlp --version \
    && command -v ffmpeg \
    && command -v ffprobe \
    && deno --version \
    && python -c 'from yt_dlp import YoutubeDL; ydl = YoutubeDL({"quiet": True, "no_warnings": True}); names = {ie.IE_NAME for ie in ydl._ies.values()}; missing = [name for name in ("instagram:saved", "instagram:account") if name not in names]; assert not missing, missing; print("instagram:saved"); print("instagram:account")' \
    && python -c 'import inspect, faster_whisper, huggingface_hub; assert hasattr(faster_whisper, "WhisperModel"); needed={"local_files_only", "cache_dir", "allow_patterns"}; missing=needed.difference(inspect.signature(huggingface_hub.snapshot_download).parameters); assert not missing, missing; print("faster-whisper")'

WORKDIR /downloads
VOLUME ["/downloads"]

# XDG_CACHE_HOME is the mount of the host reelbox cache
# ($XDG_CACHE_HOME/reelbox or ~/.cache/reelbox). The entrypoint creates it.
ENV HOME=/tmp \
    XDG_CACHE_HOME=/tmp/cache \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

ENTRYPOINT ["/usr/local/bin/reelbox-entrypoint"]
CMD ["--help"]
