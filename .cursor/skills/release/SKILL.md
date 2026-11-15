---
name: release
description: Publish ghcr.io/rbe/reelbox or change the one workflow, the Makefile pipeline targets, or the image ignore files. Use when editing .github/workflows/ci.yml, publish tags, or artifact cleanup.
---

# Release

The pipeline rules are [docs/pipeline-rules.md](../../../docs/pipeline-rules.md). Change that file and `tests/test_pipeline.sh` in the same commit when a rule moves. This skill does not restate them.

`.github/workflows/publish-client.yml` publishes `@rbe/reelbox-client`. It is not the image workflow.

The image copies `server/config/yt-dlp.conf` as the baked default. Host config, the Instagram and YouTube cookie jars, the yt-dlp cache, and the command `make install` copies stay outside the checkout and outside the build context. That command is `~/.local/bin/reelbox`, or `$PREFIX/bin/reelbox` when `PREFIX` is set. It runs the published image and does not need the checkout. Those jars are `instagram/cookies.txt` and `youtube/cookies.txt` under `$XDG_DATA_HOME/reelbox` or `~/.local/share/reelbox`. `secrets` stays ignored while a checkout `cookies.txt` still works as the fallback for both.

Tag `v1.0.0` on `main` only after that workflow is the one on `main`. A tag push does not publish. Start `publish-container` from the Actions tab.
