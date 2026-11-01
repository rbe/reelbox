#!/usr/bin/env bash
# The pipeline is one workflow, and the image archive stays free of instruction files.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

workflow=.github/workflows/ci.yml
test -f "$workflow" || fail "missing $workflow"

count=$(find .github/workflows -type f \( -name '*.yml' -o -name '*.yaml' \) | wc -l)
count=$(printf '%s' "$count" | tr -d '[:space:]')
if [[ "$count" != 1 ]]; then
  fail "expected one workflow file, found $count"
fi

for job in setup build test report publish-container; do
  grep -q "^  ${job}:" "$workflow" || fail "missing job $job"
  grep -q "make ${job}" "$workflow" || fail "job $job does not call make ${job}"
done

for job in npm-package npm-tarball publish-npm publish-github host-checks macos-package; do
  if grep -q "^  ${job}:" "$workflow"; then
    fail "unexpected job $job"
  fi
done

grep -q 'workflow_dispatch:' "$workflow" || fail "missing workflow_dispatch"
grep -q 'IMAGE_NAME: ghcr.io/rbe/reelbox' "$workflow" || fail "image name is not a workflow variable"
grep -q 'actions/checkout@v7' "$workflow" || fail "checkout is not the latest major"
grep -q 'actions/setup-python@v7' "$workflow" || fail "setup-python is not the latest major"
grep -q 'actions/upload-artifact@v7' "$workflow" || fail "upload-artifact is not the latest major"
grep -q 'actions/download-artifact@v8' "$workflow" || fail "download-artifact is not the latest major"
grep -q 'docker/login-action@v4' "$workflow" || fail "docker login is not the latest major"

cmp -s .dockerignore .containerignore || fail ".dockerignore and .containerignore differ"

dry=$(mktemp)
trap 'rm -f "$dry"' EXIT
CI=true VERSION=abc123 make -n build >"$dry"
grep -q 'image="ghcr.io/rbe/reelbox:abc123"' "$dry" || fail "CI build does not tag the workflow image"
grep -q 'docker save -o "dist/image.tar"' "$dry" || fail "CI build does not save the image archive"
grep -q 'podman build -f Containerfile' "$dry" || fail "build recipe lost podman build"
make -n publish-container >"$dry"
if grep -q 'build -f Containerfile' "$dry"; then
  fail "publish-container builds the image again"
fi
grep -q 'docker load -i "dist/image.tar"' "$dry" || fail "publish-container does not load the image archive"
grep -q 'docker push' "$dry" || fail "publish-container does not push the loaded image"

for file in .dockerignore .containerignore; do
  for needle in '.claude' 'AGENTS.md' 'docs' 'secrets' 'tests'; do
    grep -q -F -- "$needle" "$file" || fail "$file does not exclude $needle"
  done
  for kept in 'plugins' 'config' 'image'; do
    if grep -q -E "^(${kept}|${kept}/|\\*\\*/${kept})\$" "$file"; then
      fail "$file excludes ${kept}, which the image copies"
    fi
  done
done

echo "pipeline workflow and image ignore files"
