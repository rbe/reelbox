#!/usr/bin/env bash
# The image pipeline is ci.yml. The client package has its own workflow.
# The image archive stays free of instruction files.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

workflow=.github/workflows/ci.yml
client_workflow=.github/workflows/publish-client.yml
test -f "$workflow" || fail "missing $workflow"
test -f "$client_workflow" || fail "missing the client publish workflow"

count=$(find .github/workflows -type f \( -name '*.yml' -o -name '*.yaml' \) | wc -l)
count=$(printf '%s' "$count" | tr -d '[:space:]')
if [[ "$count" != 2 ]]; then
  fail "expected the image workflow and the client publish workflow, found $count"
fi
grep -q 'workflow_dispatch:' "$client_workflow" || fail "client publish has no workflow_dispatch"
grep -q 'client-v\*' "$client_workflow" || fail "client publish does not run on client-v tags"
grep -q 'npm publish' "$client_workflow" || fail "client publish does not publish the package"
grep -q 'gh release create' "$client_workflow" || fail "client publish does not create a GitHub release"
grep -q 'npm.pkg.github.com' "$client_workflow" || fail "client publish does not use GitHub Packages"
grep -q 'does not invent a version' "$client_workflow" || fail "client publish invents a version"
if grep -E -q 'make (publish-container|setup|build|test)' "$client_workflow"; then
  fail "client publish workflow runs the image pipeline"
fi
if grep -q 'publish-client.yml' "$workflow"; then
  fail "image workflow runs the client publish"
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
release=.cursor/skills/release/SKILL.md
test -f "$release" || fail "missing release skill"
grep -q 'runs after `publish-container` and still runs when that job is skipped' "$release" \
  || fail "release skill does not keep report after publish"
grep -q 'publishContainer --> report' README.md || fail "README diagram does not run report after publish"
if grep -q 'report --> publishContainer' README.md; then
  fail "README diagram still runs publish after report"
fi
grep -q 'report` is the last job' "$release" || fail "release skill does not keep report last"
grep -q 'still runs when publish is skipped' "$release" || fail "release skill drops the skipped publish case"
if grep -q 'skipped when none exist' README.md AGENTS.md .cursor/skills/*/SKILL.md; then
  fail "docs still say report is skipped when it has nothing to collect"
fi
# A branch push must not publish just because the event is push.
if grep -q "github.event_name == 'push' &&$" <<<"$publish_if" && ! grep -q "refs/heads/main" <<<"$publish_if"; then
  fail "every branch push would publish"
fi
grep -q 'actions/checkout@v7' "$workflow" || fail "checkout is not the latest major"
grep -q 'actions/setup-python@v7' "$workflow" || fail "setup-python is not the latest major"
grep -q 'actions/upload-artifact@v7' "$workflow" || fail "upload-artifact is not the latest major"
artifact_kept_one_day() {
  awk -v artifact="$1" '
    $0 ~ ("name: " artifact "$") { hit = 1; next }
    hit && /retention-days: 1/ { found = 1; exit }
    hit && /^      - / { exit }
    END { exit found ? 0 : 1 }
  ' "$workflow"
}
artifact_kept_one_day image || fail "image artifact is not kept for one day"
artifact_kept_one_day pydeps || fail "pydeps artifact is not kept for one day"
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
grep -F -q 'scripts/publish_version.py' "$dry" || fail "publish-container does not resolve the version from git"
grep -F -q 'dest_version="ghcr.io/rbe/reelbox:$version_tag"' "$dry" || fail "publish-container does not tag MAJOR.MINOR.PATCH-<run>"
grep -F -q 'dest_latest="ghcr.io/rbe/reelbox:latest"' "$dry" || fail "publish-container does not tag latest"
grep -F -q 'docker push "$dest_version"' "$dry" || fail "publish-container does not push the semver build tag"
grep -F -q 'docker push "$dest_latest"' "$dry" || fail "publish-container does not push latest"
grep -F -q 'podman push "$dest_version"' "$dry" || fail "podman publish does not push the semver build tag"
grep -F -q 'podman push "$dest_latest"' "$dry" || fail "podman publish does not push latest"
if grep -F -q 'docker push "$loaded"' "$dry" || grep -F -q 'podman push "$loaded"' "$dry"; then
  fail "publish-container pushes the archive tag"
fi
if grep -F -q 'docker push "$image"' "$dry" || grep -F -q 'podman push "$image"' "$dry"; then
  fail "publish-container pushes the archive tag"
fi
ver_line=$(grep -n 'scripts/publish_version.py' "$dry" | head -1 | cut -d: -f1)
push_line=$(grep -n 'docker push "$dest_version"' "$dry" | head -1 | cut -d: -f1)
if [ -z "$ver_line" ] || [ -z "$push_line" ] || [ "$ver_line" -ge "$push_line" ]; then
  fail "the version tag is not resolved before the push"
fi
if grep -q 'cleanup-package-versions\|cleanup_package_versions' "$dry"; then
  fail "publish-container cleans up before the push succeeds"
fi
make -n cleanup-package-versions >"$dry"
grep -q 'scripts/cleanup_package_versions.py' "$dry" || fail "cleanup-package-versions does not run its script"

job_body() {
  awk -v job="$1" '
    $0 ~ "^  " job ":$" { injob = 1; print; next }
    injob && /^  [a-z0-9-]+:$/ { exit }
    injob { print }
  ' "$workflow"
}

got_jobs=$(awk '
  $0 == "jobs:" { injobs = 1; next }
  injobs && /^  [a-z0-9-]+:$/ { name = $1; sub(/:$/, "", name); print name }
' "$workflow")
want_jobs=$(printf '%s\n' setup build test publish-container report)
if [ "$got_jobs" != "$want_jobs" ]; then
  fail "unexpected jobs: ${got_jobs}"
fi
if grep -q 'github.sha' "$workflow"; then
  fail "workflow publishes the commit SHA"
fi
if grep -q 'inputs.version' "$workflow"; then
  fail "workflow still accepts a version input"
fi
if grep -q 'DISPATCH_VERSION' "$workflow"; then
  fail "workflow still passes a typed version"
fi
if grep -q ':edge' "$workflow"; then
  fail "workflow publishes an edge tag"
fi

publish_body=$(job_body publish-container)
printf '%s\n' "$publish_body" | grep -q 'fetch-depth: 0' || fail "publish cannot see the nearest tag"
printf '%s\n' "$publish_body" | grep -q 'fetch-tags: true' || fail "publish does not fetch tags"
printf '%s\n' "$publish_body" | grep -q 'github.run_number' || fail "publish does not use the GitHub run number"
printf '%s\n' "$publish_body" | grep -q 'password: ${{ secrets.GITHUB_TOKEN }}' || fail "publish does not log in with the GitHub token"
publish_make=$(printf '%s\n' "$publish_body" | grep -n 'make publish-container' | head -1 | cut -d: -f1)
cleanup_make=$(printf '%s\n' "$publish_body" | grep -n 'make cleanup-package-versions' | head -1 | cut -d: -f1)
if [ -z "$publish_make" ] || [ -z "$cleanup_make" ] || [ "$cleanup_make" -le "$publish_make" ]; then
  fail "cleanup does not run after the push"
fi
cleanup_step=$(printf '%s\n' "$publish_body" | awk '
  /^      - / { block = $0 "\n"; next }
  { block = block $0 "\n" }
  /make cleanup-package-versions/ { printf "%s", block; exit }
')
printf '%s\n' "$cleanup_step" | grep -q 'success()' || fail "cleanup does not require the push to succeed"
printf '%s\n' "$cleanup_step" | grep -q 'GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}' || fail "cleanup does not use the publish token"
if printf '%s\n' "$cleanup_step" | grep -q 'always()'; then
  fail "cleanup runs when publish is skipped or fails"
fi
if printf '%s\n' "$cleanup_step" | grep -q 'failure()'; then
  fail "cleanup runs when publish fails"
fi
if printf '%s\n' "$cleanup_step" | grep -q 'make publish-container'; then
  fail "cleanup step is mixed with the push"
fi

artifact_cleanup_steps=$(awk '
  /^      - / { block = $0 "\n"; next }
  { block = block $0 "\n" }
  /make cleanup-actions-artifacts/ {
    n++
    if (block !~ /GITHUB_TOKEN: \$\{\{ secrets\.GITHUB_TOKEN \}\}/) missing++
  }
  END { printf "%d %d\n", n + 0, missing + 0 }
' "$workflow")
if [ "$artifact_cleanup_steps" != "5 0" ]; then
  fail "artifact cleanup is not in every job with the GitHub token (${artifact_cleanup_steps})"
fi
awk '
  /^permissions:/ { inperm = 1; next }
  inperm && /^jobs:/ { exit }
  inperm && /actions: write/ { found = 1 }
  END { exit found ? 0 : 1 }
' "$workflow" || fail "workflow token cannot delete Actions artifacts"
printf '%s\n' "$publish_body" | grep -q 'actions: write' || fail "publish token cannot delete Actions artifacts"
for job in setup build test publish-container report; do
  job_body "$job" | grep -q 'make cleanup-actions-artifacts' || fail "${job} does not free old image artifacts"
done
make -n cleanup-actions-artifacts >"$dry"
grep -q 'scripts/cleanup_actions_artifacts.py' "$dry" || fail "cleanup-actions-artifacts does not run its script"

for skill in plan develop review release; do
  test -f ".cursor/skills/${skill}/SKILL.md" || fail "missing skill ${skill}"
done
if [ -e docs/pipeline-rules.md ] || [ -e docs/BUGS.md ] || [ -e docs/FEATURES.md ] || [ -e docs/WAVES.md ]; then
  fail "pipeline rules or an empty ledger are back beside the skills"
fi
doc=.cursor/skills/release/SKILL.md
grep -q 'cleanup-actions-artifacts' "$doc" || fail "release skill does not name the artifact cleanup target"
grep -F -q 'at least one hour old' "$doc" || fail "release skill does not age out the image artifact"
grep -q 'cleanup-package-versions' "$doc" || fail "release skill does not name the cleanup target"
grep -F -q 'keeps the current published package version and exactly one former' "$doc" || fail "release skill does not keep one former"
grep -F -q 'If only one version exists, delete nothing.' "$doc" || fail "release skill drops the single-version rule"
grep -F -q 'A skipped or failed publish deletes nothing.' "$doc" || fail "release skill deletes after a skipped publish"
grep -F -q 'not another package version' "$doc" || fail "release skill treats latest as a package version"
grep -F -q 'will not invent a version' "$doc" || fail "release skill invents a version when no tag exists"
grep -F -q 'does not publish a sha tag or an edge tag' "$doc" || fail "release skill still publishes a sha or edge tag"
for other in AGENTS.md .cursor/skills/plan/SKILL.md .cursor/skills/develop/SKILL.md .cursor/skills/review/SKILL.md; do
  if grep -q 'cleanup-package-versions' "$other"; then
    fail "$other repeats publish cleanup"
  fi
  if grep -q 'cleanup-actions-artifacts' "$other"; then
    fail "$other repeats artifact cleanup"
  fi
  if grep -F -q 'report` is the last job' "$other"; then
    fail "$other repeats the report job rule"
  fi
done

for needle in \
  test_one_version_deletes_nothing \
  test_keeps_current_and_one_former \
  test_latest_is_not_a_third_version
 do
  grep -q "$needle" tests/test_cleanup_package_versions.py || fail "cleanup contract lost ${needle}"
done
for needle in \
  test_no_tag_fails \
  test_strips_v_and_appends_run_number \
  test_ignores_edge_and_sha_tags
 do
  grep -q "$needle" tests/test_publish_version.py || fail "version contract lost ${needle}"
done
for needle in \
  test_deletes_old_image_and_pydeps \
  test_keeps_the_current_run \
  test_keeps_a_young_archive_from_another_run
 do
  grep -q "$needle" tests/test_cleanup_actions_artifacts.py || fail "artifact cleanup contract lost ${needle}"
done
python3 -m unittest tests/test_publish_version.py tests/test_cleanup_package_versions.py tests/test_cleanup_actions_artifacts.py || fail "version and cleanup tests failed"

for file in .dockerignore .containerignore; do
  for needle in '.claude' '.cursor' 'AGENTS.md' 'docs' 'secrets' 'tests' '**/*.md'; do
    grep -q -F -- "$needle" "$file" || fail "$file does not exclude $needle"
  done
  for kept in 'plugins' 'config' 'image'; do
    if grep -q -E "^(${kept}|${kept}/|\\*\\*/${kept})\$" "$file"; then
      fail "$file excludes ${kept}, which the image copies"
    fi
  done
done

echo "pipeline workflow and image ignore files"
