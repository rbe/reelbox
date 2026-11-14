#!/usr/bin/env bash
# make report writes build/report/index.md from the shared recipe.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

assert_file() {
  file=$1
  needle=$2
  grep -F -q -- "$needle" "$file" || fail "missing [$needle] in $(basename "$file")"
}

assert_absent() {
  file=$1
  needle=$2
  if grep -F -q -- "$needle" "$file"; then
    fail "unexpected [$needle] in $(basename "$file")"
  fi
}

new_project() {
  dir=$1
  mkdir -p "$dir"
  cat > "$dir/Makefile" <<EOF
IMAGE ?= ghcr.io/rbe/reelbox
PACKAGE ?= rbe/reelbox
KEEP_VERSIONS ?= 2
SDLC_JOBS ?= setup build test publish-container
SDLC_CI ?= setup build test report
include $ROOT/sdlc.mk
EOF
}

run_report() {
  dir=$1
  shift
  env -i \
    HOME="$HOME" \
    PATH="$PATH" \
    TMPDIR="${TMPDIR:-/tmp}" \
    LANG=C \
    LC_ALL=C \
    "$@" \
    make -C "$dir" --no-print-directory report
}

branch="$TMP/branch"
new_project "$branch"
mkdir -p "$branch/build/summaries"
printf '%s\n' '# build' '' 'Image saved.' > "$branch/build/summaries/build.md"
run_report "$branch" \
  JOB_RESULT_SETUP=success \
  JOB_RESULT_BUILD=success \
  JOB_RESULT_TEST=success \
  JOB_RESULT_PUBLISH_CONTAINER=skipped \
  GITHUB_EVENT_NAME=push \
  GITHUB_REF=refs/heads/feature/x \
  GITHUB_SHA=abc123 \
  GITHUB_REPOSITORY=rbe/reelbox \
  GITHUB_RUN_NUMBER=99
report="$branch/build/report/index.md"
test -s "$report" || fail "branch report was not written"
assert_file "$report" "# Pipeline report"
assert_file "$report" "| Repository | rbe/reelbox |"
assert_file "$report" "| Ref | refs/heads/feature/x |"
assert_file "$report" "| Commit | abc123 |"
assert_file "$report" "| Event | push |"
assert_file "$report" "| Run | 99 |"
assert_file "$report" "| setup | success |"
assert_file "$report" "| build | success |"
assert_file "$report" "| test | success |"
assert_file "$report" "| publish-container | skipped |"
assert_file "$report" "Image saved."
assert_absent "$report" "| docs |"
count=$(grep -c '^# Pipeline report$' "$report" || true)
if [ "$count" != 1 ]; then
  fail "report heading appeared ${count} times"
fi
run_report "$branch" \
  JOB_RESULT_SETUP=success \
  JOB_RESULT_BUILD=success \
  JOB_RESULT_TEST=success \
  JOB_RESULT_PUBLISH_CONTAINER=skipped \
  GITHUB_REPOSITORY=rbe/reelbox
count=$(grep -c '^# Pipeline report$' "$branch/build/report/index.md" || true)
if [ "$count" != 1 ]; then
  fail "a second report nested the first (${count} headings)"
fi

failed="$TMP/failed"
new_project "$failed"
if ! run_report "$failed" \
  JOB_RESULT_SETUP=success \
  JOB_RESULT_BUILD=failure \
  JOB_RESULT_TEST=success \
  JOB_RESULT_PUBLISH_CONTAINER=skipped \
  GITHUB_EVENT_NAME=push \
  GITHUB_REF=refs/heads/main \
  GITHUB_REPOSITORY=rbe/reelbox
then
  fail "report fails when an earlier job failed"
fi
assert_file "$failed/build/report/index.md" "| build | failure |"
assert_file "$failed/build/report/index.md" "| publish-container | skipped |"
assert_absent "$failed/build/report/index.md" "| docs |"

local="$TMP/local"
new_project "$local"
run_report "$local"
assert_file "$local/build/report/index.md" "| Event | local |"
assert_file "$local/build/report/index.md" "| setup | not recorded |"
assert_file "$local/build/report/index.md" "| Selected job | none |"

echo "report collects the run"
