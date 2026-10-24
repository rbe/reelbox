#!/usr/bin/env bash
# Create https://github.com/rbe/reelbox if needed, then push this branch.
# Run this on a machine where `gh auth login` has already succeeded.
# Does not force-push. An existing GitHub history that is not ours stops the push.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

REMOTE_URL="https://github.com/rbe/reelbox.git"
REPO="rbe/reelbox"
VISIBILITY="--private"
if [[ "${1:-}" == "--public" ]]; then
  VISIBILITY="--public"
fi

if ! command -v gh >/dev/null 2>&1; then
  echo "GitHub CLI is not installed. Install it, then run: gh auth login" >&2
  exit 2
fi
if ! gh auth status >/dev/null 2>&1; then
  echo "Not logged in to GitHub. Run: gh auth login" >&2
  exit 2
fi

if git remote get-url github >/dev/null 2>&1; then
  git remote set-url github "$REMOTE_URL"
else
  git remote add github "$REMOTE_URL"
fi

if gh repo view "$REPO" >/dev/null 2>&1; then
  echo "Repository $REPO already exists."
else
  echo "Creating $REPO ($VISIBILITY)."
  gh repo create "$REPO" \
    --description "Podman image for yt-dlp, including your own Instagram saved reels." \
    "$VISIBILITY"
fi

branch=$(git symbolic-ref --short HEAD)
echo "Pushing $branch to $REMOTE_URL"
git push -u github "HEAD:${branch}"
gh repo edit "$REPO" --default-branch "$branch" >/dev/null
echo "Pushed https://github.com/${REPO}"
