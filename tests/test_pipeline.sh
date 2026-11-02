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

for job in npm-package npm-tarball publish-npm publish-github host-checks macos-package docs; do
  if grep -q "^  ${job}:" "$workflow"; then
    fail "unexpected job $job"
  fi
done

grep -q 'workflow_dispatch:' "$workflow" || fail "missing workflow_dispatch"
grep -q 'IMAGE_NAME: ghcr.io/rbe/reelbox' "$workflow" || fail "image name is not a workflow variable"

# Job if blocks. publish-container used to require workflow_dispatch only, so a
# push to main skipped it, and the manual check read github.event.inputs.job.
job_if() {
  awk -v job="$1" '
    $0 ~ "^  " job ":$" { injob = 1; next }
    injob && /^  [a-z0-9-]+:$/ { exit }
    injob && /^    if:/ { inif = 1; next }
    injob && inif && /^    [^ ]/ { exit }
    injob && inif { print }
  ' "$workflow"
}

setup_if=$(job_if setup)
build_if=$(job_if build)
test_if=$(job_if test)
publish_if=$(job_if publish-container)
report_if=$(job_if report)

job_needs() {
  awk -v job="$1" '
    $0 ~ "^  " job ":$" { injob = 1; next }
    injob && /^  [a-z0-9-]+:$/ { exit }
    injob && /^    needs:/ { inneeds = 1; print; next }
    injob && inneeds && /^      -/ { print; next }
    injob && inneeds { exit }
  ' "$workflow"
}

for block in "$setup_if" "$build_if" "$test_if" "$publish_if" "$report_if"; do
  if [[ -z "$block" ]]; then
    fail "could not read a job if block"
  fi
done

if ! grep -q "inputs\['job'\] == 'publish-container'" <<<"$build_if"; then
  fail "choosing publish-container does not run build, which saves the image"
fi
if ! grep -q "inputs\['job'\] == 'publish-container'" <<<"$setup_if"; then
  fail "choosing publish-container does not run setup"
fi
if ! grep -q "inputs\['job'\] == 'publish-container'" <<<"$test_if"; then
  fail "choosing publish-container does not run test"
fi

if ! grep -q "github.ref == 'refs/heads/main'" <<<"$publish_if"; then
  fail "a push to main does not publish"
fi
if ! grep -q "github.ref == 'refs/heads/master'" <<<"$publish_if"; then
  fail "a push to master does not publish"
fi
if ! grep -q "github.event_name == 'push'" <<<"$publish_if"; then
  fail "publish-container does not run on push"
fi
if ! grep -q "github.event_name == 'workflow_dispatch'" <<<"$publish_if"; then
  fail "workflow_dispatch cannot start publish-container"
fi
if ! grep -q "inputs\['job'\] == 'publish-container'" <<<"$publish_if"; then
  fail "a manual publish-container run is not allowed to publish"
fi
if ! grep -q "needs.build.result == 'success'" <<<"$publish_if"; then
  fail "publish-container does not wait for the image job"
fi
if ! grep -q "needs.test.result == 'success'" <<<"$publish_if"; then
  fail "publish-container does not wait for test"
fi
if grep -q "github.event.inputs.job" "$workflow"; then
  fail "publish still depends on github.event.inputs.job"
fi
if grep -q 'needs.report' "$workflow"; then
  fail "a job still reads the report result"
fi
if grep -q 'needs.test.outputs.reports' "$workflow"; then
  fail "report still depends on the test reports output"
fi
report_needs=$(job_needs report)
for need in setup build test publish-container; do
  grep -q -- "- ${need}" <<<"$report_needs" || fail "report does not wait for ${need}"
done
publish_needs=$(job_needs publish-container)
if grep -q -- '- report' <<<"$publish_needs"; then
  fail "publish-container waits for report"
fi
grep -q -- '- build' <<<"$publish_needs" || fail "publish-container does not wait for the image job"
grep -q -- '- test' <<<"$publish_needs" || fail "publish-container does not wait for test"
build_needs=$(job_needs build)
grep -q 'needs: setup' <<<"$build_needs" || fail "build does not need setup"
if grep -q 'test' <<<"$build_needs"; then
  fail "build waits for test"
fi
test_needs=$(job_needs test)
grep -q 'needs: setup' <<<"$test_needs" || fail "test does not need setup"
if grep -q 'build' <<<"$test_needs"; then
  fail "test waits for build"
fi
if ! grep -q "needs.setup.result == 'success'" <<<"$build_if"; then
  fail "a push starts build before setup succeeds"
fi
if ! grep -q "needs.setup.result == 'skipped'" <<<"$build_if"; then
  fail "choosing build does not run when setup is skipped"
fi
grep -q 'always()' <<<"$report_if" || fail "report does not run when an earlier job is skipped"
grep -q '!cancelled()' <<<"$report_if" || fail "report runs after the workflow is cancelled"
grep -q "inputs\['job'\] == 'report'" <<<"$report_if" || fail "workflow_dispatch cannot start report"
grep -q "inputs\['job'\] == 'publish-container'" <<<"$report_if" || fail "choosing publish-container does not run report"
grep -q "github.event_name == 'push'" <<<"$report_if" || fail "a push does not run report"
if grep -q 'refs/heads/main' <<<"$report_if"; then
  fail "report does not run on a branch push"
fi
if grep -q "result == 'success'" <<<"$report_if"; then
  fail "report requires an earlier job to succeed"
fi
report_line=$(grep -n '^  report:' "$workflow" | head -1 | cut -d: -f1)
publish_line=$(grep -n '^  publish-container:' "$workflow" | head -1 | cut -d: -f1)
if [ "$report_line" -lt "$publish_line" ]; then
  fail "report is not after publish-container"
fi
last=$(grep -E '^  [a-z0-9-]+:$' "$workflow" | tail -1)
if [ "$last" != "  report:" ]; then
  fail "the last job is ${last}"
fi
grep -q 'scripts/collect-report.sh' Makefile || fail "make report does not collect the run"
grep -q 'runs after `publish-container` and still runs when that job is skipped' docs/pipeline-rules.md \
  || fail "pipeline rules do not keep report after publish"
grep -q 'publishContainer --> report' README.md || fail "README diagram does not run report after publish"
if grep -q 'report --> publishContainer' README.md; then
  fail "README diagram still runs publish after report"
fi
grep -q 'report` is the last job' AGENTS.md || fail "AGENTS.md does not keep report last"
grep -q 'still runs when publish is skipped' AGENTS.md || fail "AGENTS.md drops the skipped publish case"
if grep -q 'skipped when none exist' README.md docs/pipeline-rules.md AGENTS.md; then
  fail "docs still say report is skipped when it has nothing to collect"
fi
# A branch push must not publish just because the event is push.
if grep -q "github.event_name == 'push' &&$" <<<"$publish_if" && ! grep -q "refs/heads/main" <<<"$publish_if"; then
  fail "every branch push would publish"
fi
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
