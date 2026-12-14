---
id: H-2026-12-14-python-slim-image
title: The image starts from python:3.13-slim
status: closed
adrs: []
skills: [r-github-pipeline, r-record]
roadmap: []
proposals: []
---

# The image starts from python:3.13-slim

## Plan

`r-plan` was not invoked. On 14 December 2026 the owner asked for one thin Python image in all projects. RalfSkills uses `docker.io/library/python:3.13-slim` as its Python image. Only this image used `python:3.13-slim-bookworm`.

## Develop

`Containerfile`: the base image is `docker.io/library/python:3.13-slim` (Debian 13). `docs/pipeline-rules.md` now names the images that the tests use.

## Review

`make gates` passed in Podman in a cloud session on 14 December 2026. `podman build` of `Containerfile` passed there, with its own checks of yt-dlp, ffmpeg, deno, the plugin, and faster-whisper. No download or transcription ran.

## Release

The merge of the branch `claude/project-thread-t2857o` into `main` ships this slice.
