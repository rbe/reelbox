#!/usr/bin/env bash
# The image pipeline is ci.yml. The client package has its own workflow.
# sdlc.mk is the shared makefile, byte for byte.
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
test -f sdlc.mk || fail "missing sdlc.mk"
test -f Makefile || fail "missing Makefile"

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

expected_hash=45c6cf23664d030c61f0fedd2d0639cd9dc2dc7bb03c14167dce61fed9d495d6
actual_hash=$(sha256sum sdlc.mk | awk '{print $1}')
if [[ "$actual_hash" != "$expected_hash" ]]; then
  fail "sdlc.mk hash is ${actual_hash}"
fi

# include sdlc.mk before any recipe, so help stays the default goal.
include_line=$(grep -n '^include sdlc.mk$' Makefile | head -1 | cut -d: -f1)
if [[ -z "$include_line" ]]; then
  fail "Makefile does not include sdlc.mk"
fi
first_recipe=$(awk 'BEGIN {n=0} {n++} /^\t/ {print n; exit}' Makefile)
if [[ -n "$first_recipe" && "$first_recipe" -lt "$include_line" ]]; then
  fail "a recipe appears before include sdlc.mk"
fi
if ! grep -q '^SDLC_CI ?= setup build test report$' Makefile; then
  fail "ci still runs a docs target"
fi
if grep -q 'docs' <<<"$(grep '^SDLC_JOBS' Makefile)"; then
  fail "the report lists a docs job"
fi
if grep -q 'docker' Makefile; then
  fail "Makefile still mentions Docker"
fi
if grep -q 'scripts/publish_version.py\|scripts/cleanup_package_versions.py\|scripts/cleanup_actions_artifacts.py\|scripts/collect-report.sh' Makefile; then
  fail "Makefile still calls a pipeline script"
fi
for gone in scripts/publish_version.py scripts/cleanup_package_versions.py scripts/cleanup_actions_artifacts.py scripts/collect-report.sh; do
  if [[ -e "$gone" ]]; then
    fail "${gone} is still in the tree"
  fi
done

dry=$(mktemp)
trap 'rm -f "$dry"' EXIT
make -n >"$dry"
if grep -q 'pip install' "$dry"; then
  fail "a bare make still installs packages"
fi
grep -q 'does not publish' "$dry" || fail "help does not say ci skips publish"
grep -q 'Podman is the only container engine' "$dry" || fail "help does not keep Podman as the only engine"

make -n _build >"$dry"
grep -q 'podman build -f Containerfile' "$dry" || fail "build recipe lost podman build"
grep -q 'podman save -o "build/image/reelbox-image.tar"' "$dry" || fail "build does not save the image archive"
if grep -q 'CI' "$dry"; then
  fail "saving the image archive still depends on CI"
fi
if grep -q 'docker' "$dry"; then
  fail "build recipe still uses Docker"
fi
make -n _build CHANNEL=nightly >"$dry"
grep -q 'YT_DLP_CHANNEL=nightly' "$dry" || fail "build does not pass the nightly channel"

make -n _publish-container >"$dry"
if grep -q 'podman build' "$dry"; then
  fail "publish-container builds the image again"
fi
grep -q 'podman load -i' "$dry" || fail "publish-container does not load the image archive"
grep -q 'podman push' "$dry" || fail "publish-container does not push"
grep -q 'publish-tags' "$dry" || fail "publish-container does not push the publish-tags list"
grep -F -q 'podman push "ghcr.io/rbe/reelbox:$tag"' "$dry" || fail "publish-container does not push each tag"
grep -F -q 'build/publish-version.txt' "$dry" || fail "publish-container does not record the version before cleanup"
if grep -E -q 'publish-tag([^s]|$)' "$dry"; then
  fail "publish-container still resolves a commit SHA"
fi
if grep -F -q 'ghcr.io/rbe/reelbox:latest' "$dry"; then
  fail "publish-container hardcodes latest"
fi
if grep -F -q '[0-9a-f]{40}' "$dry"; then
  fail "publish-container still accepts a commit SHA"
fi
if grep -q 'docker' "$dry"; then
  fail "publish recipe still uses Docker"
fi
if grep -q 'cleanup-container-versions\|cleanup-package-versions' "$dry"; then
  fail "publish-container cleans up before the push succeeds"
fi
ver_line=$(grep -n 'version' "$dry" | head -1 | cut -d: -f1)
push_line=$(grep -n 'podman push' "$dry" | head -1 | cut -d: -f1)
record_line=$(grep -n 'build/publish-version.txt' "$dry" | head -1 | cut -d: -f1)
if [[ -z "$ver_line" || -z "$push_line" || -z "$record_line" ]]; then
  fail "could not see version, the version file, and the push"
fi
if [[ "$ver_line" -ge "$record_line" || "$record_line" -ge "$push_line" ]]; then
  fail "the version is not resolved and recorded before the push"
fi
make -n cleanup-container-versions >"$dry"
if grep -q 'scripts/cleanup' "$dry"; then
  fail "cleanup-container-versions still runs a script"
fi
grep -q 'gh api' "$dry" || fail "cleanup-container-versions does not use gh"
REGISTRY_TOKEN=super-secret-token REGISTRY_USER=someone make -n login >"$dry"
grep -q 'podman login ghcr.io' "$dry" || fail "make login does not log in to ghcr.io"
grep -q 'password-stdin' "$dry" || fail "make login puts the token on the command line"
if grep -q 'super-secret-token' "$dry"; then
  fail "make login prints the registry token"
fi
make -n cleanup-actions-artifacts >"$dry"
grep -q 'gh api' "$dry" || fail "cleanup-actions-artifacts does not use gh"
if grep -q 'scripts/cleanup' "$dry"; then
  fail "cleanup-actions-artifacts still runs a script"
fi

for job in setup build test report publish-container; do
  grep -q "^  ${job}:" "$workflow" || fail "missing job $job"
done
for job in npm-package npm-tarball publish-npm publish-github host-checks macos-package docs; do
  if grep -q "^  ${job}:" "$workflow"; then
    fail "unexpected job $job"
  fi
done

got_jobs=$(awk '
  $0 == "jobs:" { injobs = 1; next }
  injobs && /^  [a-z0-9-]+:$/ { name = $1; sub(/:$/, "", name); print name }
' "$workflow")
want_jobs=$(printf '%s\n' setup build test publish-container report)
if [[ "$got_jobs" != "$want_jobs" ]]; then
  fail "unexpected jobs: ${got_jobs}"
fi

grep -q 'workflow_dispatch:' "$workflow" || fail "missing workflow_dispatch"
grep -q 'IMAGE: ghcr.io/rbe/reelbox' "$workflow" || fail "image name is not a workflow variable"
grep -F -q 'SDLC_DEFAULT_BRANCH: ${{ github.event.repository.default_branch }}' "$workflow" || fail "cleanup cannot see the default branch"
grep -q 'PYTHON_VERSION: "3.13"' "$workflow" || fail "host Python 3.13 is not recorded"
if grep -q 'pull_request:' "$workflow"; then
  fail "a pull request starts a run"
fi
if grep -E -q '^[[:space:]]*tags:' "$workflow"; then
  fail "a tag push starts a run"
fi
if grep -q 'github.sha' "$workflow"; then
  fail "workflow publishes the commit SHA"
fi
if grep -q ':edge' "$workflow"; then
  fail "workflow publishes an edge tag"
fi
if grep -q 'docker' "$workflow"; then
  fail "workflow still uses Docker"
fi
if grep -q 'setup-python' "$workflow"; then
  fail "workflow installs Python beside make"
fi
if grep -q 'ubuntu-latest' "$workflow"; then
  fail "workflow uses ubuntu-latest"
fi
runs=$(grep -c 'runs-on: ubuntu-26.04' "$workflow")
if [[ "$runs" != 5 ]]; then
  fail "expected ubuntu-26.04 on five jobs, found ${runs}"
fi
grep -q 'actions/checkout@v7' "$workflow" || fail "checkout is not the current major"
grep -q 'actions/upload-artifact@v7' "$workflow" || fail "upload-artifact is not the current major"
grep -q 'actions/download-artifact@v8' "$workflow" || fail "download-artifact is not the current major"
while IFS= read -r uses_line; do
  case "$uses_line" in
    *"actions/checkout@v7"*|*"actions/upload-artifact@v7"*|*"actions/download-artifact@v8"*) ;;
    *) fail "unexpected action: ${uses_line}" ;;
  esac
done < <(grep -n 'uses:' "$workflow")

if grep -q 'podman' "$workflow"; then
  fail "workflow runs Podman directly"
fi
while IFS= read -r run_line; do
  value=${run_line#*run: }
  case "$value" in
    "make cleanup-actions-artifacts"|"make setup"|"make build"|"make test"|"make login"|"make publish-container"|"make cleanup-container-versions"|"make report") ;;
    *) fail "run step is not make: ${value}" ;;
  esac
done < <(grep -n 'run:' "$workflow")
if grep -E -q 'run:[[:space:]]*[>|]' "$workflow"; then
  fail "a run step holds a shell script"
fi

uploads=$(grep -c 'uses: actions/upload-artifact@v7' "$workflow")
retentions=$(grep -c 'retention-days:' "$workflow")
if [[ "$uploads" != "$retentions" ]]; then
  fail "an upload is missing retention-days (${uploads} uploads, ${retentions} retentions)"
fi
python3 - <<'PY' || fail "retention-days does not match the contract"
import pathlib, re, sys
text = pathlib.Path(".github/workflows/ci.yml").read_text()
blocks = text.split("uses: actions/upload-artifact@v7")[1:]
if len(blocks) != 7:
    sys.exit("expected 7 uploads, found %s" % len(blocks))
found = {}
for block in blocks:
    window = block.split("\n      - ", 1)[0]
    name = re.search(r"name: (\S+)", window)
    days = re.search(r"retention-days: (\d+)", window)
    if not name or not days:
        sys.exit("upload missing name or retention")
    found[name.group(1)] = int(days.group(1))
expect = {
    "pydeps": 1,
    "report-setup": 1,
    "image": 1,
    "report-build": 1,
    "report-test": 1,
    "report-publish-container": 1,
    "report": 14,
}
if found != expect:
    sys.exit("retention map %s" % found)
PY

grep -q 'cancel-in-progress: ${{ github.event_name == '\''push'\'' && github.ref != format('\''refs/heads/{0}'\'', github.event.repository.default_branch) }}' "$workflow" \
  || fail "in-progress runs on main are cancelled"

job_body() {
  awk -v job="$1" '
    $0 ~ "^  " job ":$" { injob = 1; print; next }
    injob && /^  [a-z0-9-]+:$/ { exit }
    injob { print }
  ' "$workflow"
}

job_needs() {
  awk -v job="$1" '
    $0 ~ "^  " job ":$" { injob = 1; next }
    injob && /^  [a-z0-9-]+:$/ { exit }
    injob && /^    needs:/ {
      print
      if ($0 ~ /\[/) exit
      inneeds = 1
      next
    }
    injob && inneeds && /^      -/ { print; next }
    injob && inneeds { exit }
  ' "$workflow"
}

setup_body=$(job_body setup)
build_body=$(job_body build)
test_body=$(job_body test)
publish_body=$(job_body publish-container)
report_body=$(job_body report)

if grep -q '^    if:' <<<"$setup_body"; then
  fail "setup does not run for every dispatch"
fi
first_run=$(printf '%s\n' "$setup_body" | grep -n 'run:' | head -1)
printf '%s\n' "$first_run" | grep -q 'make cleanup-actions-artifacts' || fail "setup does not start with artifact cleanup"
if printf '%s\n' "$build_body" "$test_body" "$publish_body" "$report_body" | grep -q 'cleanup-actions-artifacts'; then
  fail "artifact cleanup runs outside setup"
fi
printf '%s\n' "$setup_body" | grep -q 'actions: write' || fail "setup token cannot delete Actions artifacts"
printf '%s\n' "$setup_body" | grep -q 'GH_TOKEN: ${{ github.token }}' || fail "artifact cleanup has no token"
cleanup_at=$(printf '%s\n' "$setup_body" | grep -n 'make cleanup-actions-artifacts' | head -1 | cut -d: -f1)
upload_at=$(printf '%s\n' "$setup_body" | grep -n 'actions/upload-artifact' | head -1 | cut -d: -f1)
if [[ -z "$cleanup_at" || -z "$upload_at" || "$cleanup_at" -ge "$upload_at" ]]; then
  fail "setup uploads before it deletes old artifacts"
fi

printf '%s\n' "$build_body" | grep -q "inputs.job" || fail "choosing build does not run build"
printf '%s\n' "$build_body" | grep -q 'publish-container' || fail "choosing publish-container does not run build"
printf '%s\n' "$test_body" | grep -q 'publish-container' || fail "choosing publish-container does not run test"
if printf '%s\n' "$build_body" | grep -q 'download-artifact'; then
  fail "build downloads an artifact it does not need"
fi
printf '%s\n' "$test_body" | grep -q 'name: pydeps' || fail "test does not download pydeps"
build_needs=$(job_needs build)
test_needs=$(job_needs test)
grep -q 'needs: setup' <<<"$build_needs" || fail "build does not need setup"
grep -q 'needs: setup' <<<"$test_needs" || fail "test does not need setup"
if grep -q 'test' <<<"$build_needs"; then
  fail "build waits for test"
fi
if grep -q 'build' <<<"$test_needs"; then
  fail "test waits for build"
fi

publish_needs=$(job_needs publish-container)
grep -q 'build' <<<"$publish_needs" || fail "publish-container does not need build"
grep -q 'test' <<<"$publish_needs" || fail "publish-container does not need test"
if grep -q 'report' <<<"$publish_needs"; then
  fail "publish-container waits for report"
fi
if grep -q 'always()' <<<"$publish_body"; then
  # the log upload uses always(); the job if must not.
  if printf '%s\n' "$publish_body" | awk '$0 ~ /^    if:/ {print; exit}' | grep -q 'always()'; then
    fail "publish runs when build or test failed"
  fi
fi
printf '%s\n' "$publish_body" | grep -q "github.event.repository.default_branch" || fail "publish is not limited to the default branch"
printf '%s\n' "$publish_body" | grep -q "github.event_name == 'push'" || fail "a push to main does not publish"
printf '%s\n' "$publish_body" | grep -q "inputs.job == 'publish-container'" || fail "workflow_dispatch cannot publish"
if printf '%s\n' "$publish_body" | grep -q "refs/heads/master"; then
  fail "a push to master publishes"
fi
printf '%s\n' "$publish_body" | grep -q 'packages: write' || fail "publish cannot push the image"
printf '%s\n' "$publish_body" | grep -q 'fetch-depth: 0' || fail "publish cannot see the nearest tag"
printf '%s\n' "$publish_body" | grep -q 'fetch-tags: true' || fail "publish does not fetch tags"
printf '%s\n' "$publish_body" | grep -q 'github.run_number' || fail "publish does not use the GitHub run number"
printf '%s\n' "$publish_body" | grep -q 'REGISTRY_USER: ${{ github.actor }}' || fail "login does not use the GitHub actor"
printf '%s\n' "$publish_body" | grep -q 'REGISTRY_TOKEN: ${{ github.token }}' || fail "login does not use the GitHub token"
login_make=$(printf '%s\n' "$publish_body" | grep -n 'make login' | head -1 | cut -d: -f1)
publish_make=$(printf '%s\n' "$publish_body" | grep -n 'make publish-container' | head -1 | cut -d: -f1)
cleanup_make=$(printf '%s\n' "$publish_body" | grep -n 'make cleanup-container-versions' | head -1 | cut -d: -f1)
if [[ -z "$login_make" || -z "$publish_make" || "$login_make" -ge "$publish_make" ]]; then
  fail "publish does not log in before the push"
fi
if [[ -z "$publish_make" || -z "$cleanup_make" || "$cleanup_make" -le "$publish_make" ]]; then
  fail "cleanup does not run after the push"
fi
if ! awk '
  function check() {
    if (block ~ /make cleanup-container-versions/) {
      found = 1
      if (block ~ /always\(\)/ || block ~ /failure\(\)/) bad = 1
      if (block !~ /GH_TOKEN: \$\{\{ github\.token \}\}/) bad = 1
    }
  }
  /^      - / { check(); block = $0 "\n"; next }
  { block = block $0 "\n" }
  END { check(); exit (found && !bad) ? 0 : 1 }
' <<<"$publish_body"; then
  fail "cleanup does not stay on the successful push"
fi

report_needs=$(job_needs report)
for need in setup build test publish-container; do
  grep -q "${need}" <<<"$report_needs" || fail "report does not wait for ${need}"
done
if grep -q 'docs' <<<"$report_needs"; then
  fail "report waits for a docs job"
fi
printf '%s\n' "$report_body" | grep -q '!cancelled()' || fail "report runs after the workflow is cancelled"
if printf '%s\n' "$report_body" | grep -q "result == 'success'"; then
  fail "report requires an earlier job to succeed"
fi
if printf '%s\n' "$report_body" | grep -q 'refs/heads/main'; then
  fail "report does not run on a branch push"
fi
printf '%s\n' "$report_body" | grep -q 'pattern: report-\*' || fail "report does not collect the job logs"
printf '%s\n' "$report_body" | grep -q 'make report' || fail "report does not call make report"
printf '%s\n' "$report_body" | grep -q 'JOB_RESULT_PUBLISH_CONTAINER' || fail "report does not record the publish result"
last=$(grep -E '^  [a-z0-9-]+:$' "$workflow" | tail -1)
if [[ "$last" != "  report:" ]]; then
  fail "the last job is ${last}"
fi
if grep -q 'needs.report' "$workflow"; then
  fail "a job still reads the report result"
fi

rules=docs/pipeline-rules.md
test -f "$rules" || fail "missing pipeline rules"
test -s docs/BUGS.md || fail "BUGS.md is missing"
test -s docs/FEATURES.md || fail "FEATURES.md is missing"
test -s docs/WAVES.md || fail "WAVES.md is missing"
grep -q 'No open bugs.' docs/BUGS.md || fail "BUGS.md does not say whether work is open"
grep -q 'No open features.' docs/FEATURES.md || fail "FEATURES.md does not say whether work is open"
grep -q 'No open waves.' docs/WAVES.md || fail "WAVES.md does not say whether work is open"
for needle in \
  'no `docs` job' \
  'Host Python 3.13' \
  'cleanup-container-versions' \
  'exactly one former' \
  'If only one version exists, delete nothing.' \
  'A skipped or failed publish deletes nothing.' \
  'not another package version' \
  'will not invent a version' \
  'does not publish an edge tag' \
  'make login' \
  'once they are an hour old' \
  'kept for 1 day' \
  'kept for 14' \
  'Podman is the only container engine.' \
  'build/report/index.md'
 do
  grep -F -q "$needle" "$rules" || fail "pipeline rules dropped: ${needle}"
done
if grep -F -q 'commit SHA' "$rules"; then
  fail "pipeline rules still publish a commit SHA"
fi
grep -q 'does not render docs' "$rules" || fail "pipeline rules do not explain the missing docs job"

release=.cursor/skills/release/SKILL.md
test -f "$release" || fail "missing release skill"
grep -q 'docs/pipeline-rules.md' "$release" || fail "release skill does not point at the pipeline rules"
if grep -q 'cleanup-package-versions' "$release"; then
  fail "release skill still names the old cleanup target"
fi
if grep -F -q 'at least one hour old' "$release"; then
  fail "release skill restates the artifact rule"
fi
grep -q 'publishContainer --> report' README.md || fail "README diagram does not run report after publish"
if grep -q 'report --> publishContainer' README.md; then
  fail "README diagram still runs publish after report"
fi
for other in .cursor/skills/plan/SKILL.md .cursor/skills/develop/SKILL.md .cursor/skills/review/SKILL.md; do
  if grep -q 'cleanup-container-versions\|cleanup-package-versions\|cleanup-actions-artifacts' "$other"; then
    fail "$other repeats publish cleanup"
  fi
done

cmp -s .dockerignore .containerignore || fail ".dockerignore and .containerignore differ"
for file in .dockerignore .containerignore; do
  for needle in '.claude' '.cursor' 'AGENTS.md' 'docs' 'secrets' 'tests' '**/*.md' 'build'; do
    grep -q -F -- "$needle" "$file" || fail "$file does not exclude $needle"
  done
  for kept in 'plugins' 'config' 'image'; do
    if grep -q -E "^(${kept}|${kept}/|\\*\\*/${kept})\$" "$file"; then
      fail "$file excludes ${kept}, which the image copies"
    fi
  done
done
grep -q '^build/$' .gitignore || fail ".gitignore does not ignore build/"

for skill in plan develop review release; do
  test -f ".cursor/skills/${skill}/SKILL.md" || fail "missing skill ${skill}"
done

for needle in \
  test_one_version_deletes_nothing \
  test_keeps_current_and_one_former \
  test_commit_sha_refuses_to_delete \
  test_latest_is_not_a_third_version \
  test_former_is_the_next_lower_run \
  test_leaves_a_version_that_wears_latest_or_a_non_rolling_tag \
  test_missing_package_is_an_empty_list \
  test_non_default_ref_deletes_nothing \
  test_bad_tag_deletes_nothing
 do
  grep -q "$needle" tests/test_cleanup_package_versions.py || fail "cleanup contract lost ${needle}"
done
for needle in \
  test_no_tag_fails \
  test_strips_v_and_appends_run_number \
  test_ignores_edge_and_sha_tags \
  test_nearer_prerelease_fails \
  test_no_version_tag_does_not_print_a_sha \
  test_shallow_clone_without_a_tag_fails \
  test_publish_tags_prints_latest_on_the_default_branch \
  test_publish_tags_skips_latest_off_the_default_branch \
  test_publish_tags_prints_latest_when_the_ref_is_unset
 do
  grep -q "$needle" tests/test_publish_version.py || fail "version contract lost ${needle}"
done
for needle in \
  test_deletes_old_image_and_pydeps \
  test_keeps_the_current_run \
  test_keeps_a_young_archive_from_another_run \
  test_keeps_report_and_docs
 do
  grep -q "$needle" tests/test_cleanup_actions_artifacts.py || fail "artifact cleanup contract lost ${needle}"
done
python3 -m unittest tests/test_publish_version.py tests/test_cleanup_package_versions.py tests/test_cleanup_actions_artifacts.py || fail "version and cleanup tests failed"

echo "pipeline workflow and image ignore files"
