#!/usr/bin/env bash
# The report file is the run: quality, publish result, and the logs.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

run_collect() {
  dir=$1
  shift
  env -i \
    HOME="$HOME" \
    PATH="$PATH" \
    TMPDIR="${TMPDIR:-/tmp}" \
    LANG=C \
    LC_ALL=C \
    "$@" \
    bash "$ROOT/scripts/collect-report.sh" "$dir"
}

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

write_common_logs() {
  dir=$1
  mkdir -p "$dir"
  cat > "$dir/setup.txt" <<'EOF'
SETUP_LOG_MARKER
setup.python=Python 3.13.1
setup.yt_dlp_version=2026.10.21
setup.stamp=2026.10.21
setup.runner=Linux/X64
EOF
  cat > "$dir/build.txt" <<'EOF'
BUILD_LOG_MARKER
build.image_name=ghcr.io/rbe/reelbox
build.version=abc123
build.image_ref=ghcr.io/rbe/reelbox:abc123
build.engine=docker
build.channel=stable
build.yt_dlp_version=2026.10.21
build.archive_bytes=2097152
build.image_id=sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
build.runner=Linux/X64
EOF
  cat > "$dir/make-test.txt" <<'EOF'
MAKE_TEST_MARKER
test.python=Python 3.13.1
test.runner=Linux/X64
EOF
  cat > "$dir/unittest.txt" <<'EOF'
test_one (tests.test_saved_plugin.TestSaved.test_one) ... ok
test_two (tests.test_saved_plugin.TestSaved.test_two) ... ok
test_three (tests.test_saved_plugin.TestSaved.test_three) ... ok

----------------------------------------------------------------------
Ran 3 tests in 0.01s

OK
EOF
  cat > "$dir/coverage.txt" <<'EOF'
Name                      Stmts   Miss  Cover
---------------------------------------------
image/entrypoint.py          10      1    90%
---------------------------------------------
TOTAL                        10      1    90%
EOF
  cat > "$dir/coverage.xml" <<'EOF'
<coverage line-rate="0.9" branch-rate="0" version="7.0" NOT-INLINED-XML="1">
</coverage>
EOF
  printf '%s\n' 'pipeline workflow and image ignore files' > "$dir/test-pipeline.txt"
  printf '%s\n' 'reelbox checks passed' > "$dir/test-reelbox.txt"
}

branch="$TMP/branch"
write_common_logs "$branch"
run_collect "$branch" \
  JOB_SETUP_RESULT=success \
  JOB_BUILD_RESULT=success \
  JOB_TEST_RESULT=success \
  JOB_PUBLISH_RESULT=skipped \
  GITHUB_EVENT_NAME=push \
  GITHUB_REF=refs/heads/feature/x \
  GITHUB_REF_NAME=feature/x \
  GITHUB_SHA=abc123 \
  GITHUB_REPOSITORY=rbe/reelbox \
  GITHUB_SERVER_URL=https://github.com \
  GITHUB_RUN_ID=99 \
  GITHUB_RUN_ATTEMPT=1 \
  GITHUB_WORKFLOW=CI \
  GITHUB_ACTOR=dev \
  IMAGE_NAME=ghcr.io/rbe/reelbox \
  VERSION=abc123
report="$branch/report.txt"
test -f "$report" || fail "branch report was not written"
test ! -f "$branch/summary.txt" || fail "summary.txt came back"
assert_file "$report" "Reelbox run report"
assert_file "$report" "Tests: success. Ran 3 tests in 0.01s. OK"
assert_file "$report" "TOTAL                        10      1    90%"
assert_file "$report" "coverage.xml line-rate: 0.9"
assert_absent "$report" "NOT-INLINED-XML"
assert_file "$report" "Did not push. publish-container was skipped."
assert_file "$report" "Package cleanup deleted nothing."
assert_file "$report" "When no vMAJOR.MINOR.PATCH tag exists, the tag is the commit SHA."
assert_absent "$report" "version is the commit SHA"
assert_absent "$report" "Version input"
assert_file "$report" "This ref is refs/heads/feature/x, and only a push to main or master publishes the image."
assert_file "$report" "Image: ghcr.io/rbe/reelbox:abc123"
assert_file "$report" "Tag: abc123"
assert_file "$report" "2.0 MiB (2097152 bytes)"
assert_file "$report" "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
assert_file "$report" "SETUP_LOG_MARKER"
assert_file "$report" "BUILD_LOG_MARKER"
assert_file "$report" "MAKE_TEST_MARKER"
assert_file "$report" "pipeline workflow and image ignore files"
assert_file "$report" "reelbox checks passed"
assert_file "$report" "test-move-instagram-lists.txt: not collected"
assert_file "$report" "test-pipeline.txt: collected"
assert_file "$report" "python:3.13-slim-bookworm"
assert_file "$report" "faster-whisper: 1.2.1"
assert_file "$report" "av: 16.1.0"
assert_file "$report" "https://github.com/rbe/reelbox/actions/runs/99"
assert_file "$report" "publish.result=skipped"
assert_file "$report" "publish.image_ref=ghcr.io/rbe/reelbox:abc123"
assert_file "$report" "publish.tag=abc123"
assert_file "$report" "coverage.percent=90%"
assert_file "$report" "The image archive is the image artifact (dist/image.tar). This report does not copy that archive."
assert_file "$report" "Ref name: feature/x"
assert_absent "$report" "Image ref was taken from the workflow image name and version"
count=$(grep -c '^Reelbox run report$' "$report" || true)
if [ "$count" != 1 ]; then
  fail "report heading appeared ${count} times"
fi
run_collect "$branch" \
  JOB_SETUP_RESULT=success \
  JOB_BUILD_RESULT=success \
  JOB_TEST_RESULT=success \
  JOB_PUBLISH_RESULT=skipped \
  GITHUB_EVENT_NAME=push \
  GITHUB_REF=refs/heads/feature/x \
  GITHUB_SHA=abc123 \
  IMAGE_NAME=ghcr.io/rbe/reelbox \
  VERSION=abc123
count=$(grep -c '^Reelbox run report$' "$branch/report.txt" || true)
if [ "$count" != 1 ]; then
  fail "a second collect nested the report (${count} headings)"
fi
assert_file "$branch/report.txt" "Ref name: feature/x"

main="$TMP/main"
write_common_logs "$main"
cat > "$main/publish.txt" <<'EOF'
image_name=ghcr.io/rbe/reelbox
image_ref=ghcr.io/rbe/reelbox:abc123
tag=abc123
engine=docker
result=pushed
digest=sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
EOF
printf '%s\n' 'The push refers to repository [ghcr.io/rbe/reelbox]' 'publish.runner=Linux/X64' > "$main/publish-container.txt"
run_collect "$main" \
  JOB_SETUP_RESULT=success \
  JOB_BUILD_RESULT=success \
  JOB_TEST_RESULT=success \
  JOB_PUBLISH_RESULT=success \
  GITHUB_EVENT_NAME=push \
  GITHUB_REF=refs/heads/main \
  GITHUB_SHA=abc123 \
  IMAGE_NAME=ghcr.io/rbe/reelbox \
  VERSION=abc123
assert_file "$main/report.txt" "Pushed ghcr.io/rbe/reelbox:abc123 to ghcr.io. The tag is abc123. This run is a push to main, and build and test succeeded."
assert_file "$main/report.txt" "Digest: sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
assert_file "$main/report.txt" "The push refers to repository [ghcr.io/rbe/reelbox]"
assert_file "$main/report.txt" "publish.result=pushed"
assert_absent "$main/report.txt" "only a push to main or master publishes the image."

master="$TMP/master"
write_common_logs "$master"
cp "$main/publish.txt" "$master/publish.txt"
cp "$main/publish-container.txt" "$master/publish-container.txt"
run_collect "$master" \
  JOB_SETUP_RESULT=success \
  JOB_BUILD_RESULT=success \
  JOB_TEST_RESULT=success \
  JOB_PUBLISH_RESULT=success \
  GITHUB_EVENT_NAME=push \
  GITHUB_REF=refs/heads/master \
  GITHUB_SHA=abc123 \
  IMAGE_NAME=ghcr.io/rbe/reelbox \
  VERSION=abc123
assert_file "$master/report.txt" "This run is a push to master, and build and test succeeded."

broken="$TMP/broken"
write_common_logs "$broken"
rm -f "$broken/build.txt"
run_collect "$broken" \
  JOB_SETUP_RESULT=success \
  JOB_BUILD_RESULT=failure \
  JOB_TEST_RESULT=success \
  JOB_PUBLISH_RESULT=skipped \
  GITHUB_EVENT_NAME=push \
  GITHUB_REF=refs/heads/main \
  GITHUB_SHA=abc123 \
  IMAGE_NAME=ghcr.io/rbe/reelbox \
  VERSION=abc123
assert_file "$broken/report.txt" "build finished as failure, and publish waits for a successful image."
assert_file "$broken/report.txt" "Tag: not recorded"
assert_absent "$broken/report.txt" "only a push to main or master publishes the image."

manual="$TMP/manual"
write_common_logs "$manual"
printf '%s\n' 'FAIL: unittest exploded' > "$manual/unittest.txt"
run_collect "$manual" \
  JOB_SETUP_RESULT=success \
  JOB_BUILD_RESULT=success \
  JOB_TEST_RESULT=failure \
  JOB_PUBLISH_RESULT=skipped \
  GITHUB_EVENT_NAME=workflow_dispatch \
  GITHUB_REF=refs/heads/feature/x \
  GITHUB_SHA=abc123 \
  DISPATCH_JOB=publish-container \
  DISPATCH_VERSION=2026.11.2 \
  IMAGE_NAME=ghcr.io/rbe/reelbox \
  VERSION=2026.11.2
assert_file "$manual/report.txt" "test finished as failure, and publish waits for successful tests."
assert_file "$manual/report.txt" "When no vMAJOR.MINOR.PATCH tag exists, the tag is the commit SHA."
assert_absent "$manual/report.txt" "Version input"
assert_file "$manual/report.txt" "Image: ghcr.io/rbe/reelbox:abc123"
assert_absent "$manual/report.txt" "which does not publish."
assert_file "$manual/report.txt" "FAIL: unittest exploded"

alone="$TMP/alone"
mkdir -p "$alone"
run_collect "$alone" \
  JOB_SETUP_RESULT=skipped \
  JOB_BUILD_RESULT=skipped \
  JOB_TEST_RESULT=skipped \
  JOB_PUBLISH_RESULT=skipped \
  GITHUB_EVENT_NAME=workflow_dispatch \
  GITHUB_REF=refs/heads/feature/x \
  GITHUB_SHA=abc123 \
  DISPATCH_JOB=report \
  IMAGE_NAME=ghcr.io/rbe/reelbox \
  VERSION=abc123
assert_file "$alone/report.txt" "Run workflow selected report, which does not publish."
assert_file "$alone/report.txt" "build finished as skipped, and publish waits for a successful image."
assert_file "$alone/report.txt" "test finished as skipped, and publish waits for successful tests."
assert_file "$alone/report.txt" "When no vMAJOR.MINOR.PATCH tag exists, the tag is the commit SHA."
assert_absent "$alone/report.txt" "Version input"
assert_absent "$alone/report.txt" "version is the commit SHA"
assert_file "$alone/report.txt" "Not collected."
assert_file "$alone/report.txt" "No logs were collected."
assert_file "$alone/report.txt" "python:3.13-slim-bookworm"

failed="$TMP/failed"
mkdir -p "$failed"
cat > "$failed/publish.txt" <<'EOF'
image_name=ghcr.io/rbe/reelbox
image_ref=ghcr.io/rbe/reelbox:abc123
tag=abc123
result=failed
EOF
printf '%s\n' 'denied: push failed' > "$failed/publish-container.txt"
run_collect "$failed" \
  JOB_SETUP_RESULT=success \
  JOB_BUILD_RESULT=success \
  JOB_TEST_RESULT=success \
  JOB_PUBLISH_RESULT=failure \
  GITHUB_EVENT_NAME=push \
  GITHUB_REF=refs/heads/main \
  GITHUB_SHA=abc123 \
  IMAGE_NAME=ghcr.io/rbe/reelbox \
  VERSION=abc123
assert_file "$failed/report.txt" "Did not push ghcr.io/rbe/reelbox:abc123. publish-container failed. The log is publish-container.txt."
assert_file "$failed/report.txt" "denied: push failed"
assert_file "$failed/report.txt" "publish.result=failed"
assert_file "$failed/report.txt" "Package cleanup deleted nothing."

surprise="$TMP/surprise"
mkdir -p "$surprise"
run_collect "$surprise" \
  JOB_SETUP_RESULT=success \
  JOB_BUILD_RESULT=success \
  JOB_TEST_RESULT=success \
  JOB_PUBLISH_RESULT=skipped \
  GITHUB_EVENT_NAME=push \
  GITHUB_REF=refs/heads/main \
  GITHUB_SHA=abc123 \
  IMAGE_NAME=ghcr.io/rbe/reelbox \
  VERSION=abc123
assert_file "$surprise/report.txt" "publish-container was skipped even though build and test succeeded and this run was allowed to publish."
assert_file "$surprise/report.txt" "Image ref was taken from the workflow image name and version because the build log did not record one."
assert_file "$broken/report.txt" "yt-dlp pin recorded by build: not recorded"

local="$TMP/local"
mkdir -p "$local"
env -i \
  HOME="$HOME" \
  PATH="$PATH" \
  TMPDIR="${TMPDIR:-/tmp}" \
  LANG=C \
  LC_ALL=C \
  make -C "$ROOT" report REPORTS="$local"
test -f "$local/report.txt" || fail "make report did not write report.txt"
assert_file "$local/report.txt" "No publish result was recorded. This report was assembled without a CI publish job result."
assert_file "$local/report.txt" "publish.result=not-run"
assert_file "$local/report.txt" "Selected job: not recorded"

tagged="$TMP/tagged"
write_common_logs "$tagged"
cat > "$tagged/publish.txt" <<'EOF'
image_name=ghcr.io/rbe/reelbox
image_ref=ghcr.io/rbe/reelbox:1.0.0-42
tag=1.0.0-42
also_tag=latest
git_tag=v1.0.0
semver=1.0.0
build=42
engine=docker
result=pushed
digest=sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
EOF
cat > "$tagged/cleanup-package-versions.txt" <<'EOF'
result=deleted
kept=2
deleted=3
current_tag=1.0.0-42
former_tags=1.0.0-41
EOF
printf '%s\n' 'pushed 1.0.0-42 and latest' > "$tagged/publish-container.txt"
run_collect "$tagged" \
  JOB_SETUP_RESULT=success \
  JOB_BUILD_RESULT=success \
  JOB_TEST_RESULT=success \
  JOB_PUBLISH_RESULT=success \
  GITHUB_EVENT_NAME=push \
  GITHUB_REF=refs/heads/main \
  GITHUB_SHA=abc123 \
  IMAGE_NAME=ghcr.io/rbe/reelbox \
  VERSION=abc123
assert_file "$tagged/report.txt" "Pushed ghcr.io/rbe/reelbox:1.0.0-42 to ghcr.io. The tag is 1.0.0-42. This run is a push to main, and build and test succeeded. Also tagged latest."
assert_file "$tagged/report.txt" "Package cleanup kept 2 package versions and deleted 3 older versions."
assert_file "$tagged/report.txt" "Git tag: v1.0.0"
assert_file "$tagged/report.txt" "Tags: 1.0.0-42, latest"
assert_file "$tagged/report.txt" "publish.tag=1.0.0-42"
assert_absent "$tagged/report.txt" "Did not push"

cleanup_failed="$TMP/cleanup-failed"
write_common_logs "$cleanup_failed"
cat > "$cleanup_failed/publish.txt" <<'EOF'
image_name=ghcr.io/rbe/reelbox
image_ref=ghcr.io/rbe/reelbox:1.0.0-42
tag=1.0.0-42
also_tag=latest
engine=docker
result=pushed
EOF
printf '%s\n' 'pushed 1.0.0-42' > "$cleanup_failed/publish-container.txt"
run_collect "$cleanup_failed" \
  JOB_SETUP_RESULT=success \
  JOB_BUILD_RESULT=success \
  JOB_TEST_RESULT=success \
  JOB_PUBLISH_RESULT=failure \
  GITHUB_EVENT_NAME=push \
  GITHUB_REF=refs/heads/main \
  GITHUB_SHA=abc123 \
  IMAGE_NAME=ghcr.io/rbe/reelbox
assert_file "$cleanup_failed/report.txt" "Pushed ghcr.io/rbe/reelbox:1.0.0-42 to ghcr.io. The tag is 1.0.0-42."
assert_file "$cleanup_failed/report.txt" "Package cleanup failed after the push."
assert_absent "$cleanup_failed/report.txt" "Did not push"

echo "report collects the run"
