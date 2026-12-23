# Runtime image for yt-dlp. The published name is ghcr.io/rbe/reelbox.
# Build it with make build. That tags localhost/reelbox:local.
# publish-container builds this file again for linux/amd64 and linux/arm64.
#
# The Dockerfiles under yt-dlp's bundle/docker directory build the upstream
# executable. They are not an image you run to download anything. There is
# no official yt-dlp download image.
#
# server/image/requirements.txt pins a stable yt-dlp release so a rebuild is
# repeatable, and Dependabot moves that pin. Instagram
# changes often; use `make build CHANNEL=nightly` when a reel that you can
# open in a browser fails in this image.
#
#   make build
#   make build CHANNEL=nightly
#   make build ARGS="--build-arg YT_DLP_VERSION=<version>"

# ffmpeg and ffprobe come as static binaries from mwader/static-ffmpeg, one
# image for linux/amd64 and linux/arm64. The Debian package ffmpeg pulled
# about 500 MB of shared libraries. Bump FFMPEG_VERSION by hand: no apt
# security update reaches these binaries.
ARG FFMPEG_VERSION=9.1
FROM docker.io/mwader/static-ffmpeg:${FFMPEG_VERSION} AS ffmpeg

FROM docker.io/library/python:3.13-slim

# ffmpeg merges separate video and audio. The base image already holds
# ca-certificates for HTTPS and tzdata. deno runs yt-dlp-ejs, which YouTube
# needs. curl-cffi is the impersonation library yt-dlp uses when a site fingerprints TLS (Instagram).
# faster-whisper transcribes speech on CPU. av is pinned because 1.2.1
# decodes audio with the PyAV 16 API; PyAV 19 changed av.open. The Whisper
# weights are not in the image. ./reelbox mounts the host Hugging Face hub
# cache, and a model already in that cache is not downloaded again.
# The static ffmpeg reads its CA bundle from /etc/ssl/cert.pem, the OpenSSL
# default. Debian keeps the bundle in /etc/ssl/certs, so a link joins them.
# Without it, ffmpeg refuses every HTTPS stream that yt-dlp hands to it.
COPY --from=ffmpeg /ffmpeg /ffprobe /usr/local/bin/
RUN ln -s certs/ca-certificates.crt /etc/ssl/cert.pem \
    && pip install -q --no-cache-dir "faster-whisper==1.2.1" "av==16.1.0"

# yt-dlp changes most often, so it has the last install layer. A new pin or
# channel rebuilds only this layer.
ARG YT_DLP_CHANNEL=stable
# The stable channel installs the pin of the requirements file. A value of
# YT_DLP_VERSION replaces that pin for one build.
ARG YT_DLP_VERSION=
COPY server/image/requirements.txt /tmp/yt-dlp-requirements.txt
RUN if [ "$YT_DLP_CHANNEL" = "nightly" ]; then \
        pip install -q --no-cache-dir --pre "yt-dlp[default,curl-cffi,deno]"; \
    elif [ -n "$YT_DLP_VERSION" ]; then \
        pip install -q --no-cache-dir "yt-dlp[default,curl-cffi,deno]==${YT_DLP_VERSION}"; \
    else \
        pip install -q --no-cache-dir -r /tmp/yt-dlp-requirements.txt; \
    fi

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
    && ffmpeg -hide_banner -version \
    && ffmpeg -hide_banner -protocols | grep -qx '  https' \
    && test -s /etc/ssl/cert.pem \
    && command -v ffprobe \
    && deno --version \
    && python -c 'from yt_dlp import YoutubeDL; ydl = YoutubeDL({"quiet": True, "no_warnings": True}); names = {ie.IE_NAME for ie in ydl._ies.values()}; missing = [name for name in ("instagram:saved", "instagram:account") if name not in names]; assert not missing, missing; print("instagram:saved"); print("instagram:account")' \
    && python -c 'import inspect, faster_whisper, huggingface_hub; assert hasattr(faster_whisper, "WhisperModel"); needed={"local_files_only", "cache_dir", "allow_patterns"}; missing=needed.difference(inspect.signature(huggingface_hub.snapshot_download).parameters); assert not missing, missing; print("faster-whisper")'

# The API. The entrypoint starts it when PORT is set, as make run does
# (docs/adr/ADR-2026-12-23-8ka.md), and as the OrgMe subsystem reelbox when
# ORGME_SUBSYSTEM_DIR is set (docs/adr/ADR-2026-12-14-vyu.md). It runs yt-dlp
# and reelbox-transcribe in this container, without Podman.
COPY package.json /opt/reelbox/package.json
COPY shared/__init__.py shared/validate_openapi.py shared/openapi.json /opt/reelbox/shared/
# server/*.py copies every module of the API, so a new module needs no new
# line here. tests/test_image_files.py checks that each module that the API
# imports is copied. The import below fails the build if one is missing.
COPY server/*.py /opt/reelbox/server/
COPY server/config/yt-dlp.conf /opt/reelbox/server/config/yt-dlp.conf
COPY server/image/transcribe.py /opt/reelbox/server/image/transcribe.py
# The command routes run this script. REELBOX_IN_IMAGE makes it start yt-dlp and
# the transcriber itself, in place of a container.
COPY reelbox /opt/reelbox/reelbox
COPY server/reelbox /opt/reelbox/server/reelbox
RUN cd /opt/reelbox && python -c 'import server.api; print("server.api")'

WORKDIR /downloads
VOLUME ["/downloads"]

# XDG_CACHE_HOME is the mount of the host reelbox cache
# ($XDG_CACHE_HOME/reelbox or ~/.cache/reelbox). The entrypoint creates it.
ENV REELBOX_IN_IMAGE=1 \
    HOME=/tmp \
    XDG_CACHE_HOME=/tmp/cache \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

ENTRYPOINT ["/usr/local/bin/reelbox-entrypoint"]
CMD ["--help"]
