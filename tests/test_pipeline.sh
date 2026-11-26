#!/usr/bin/env bash
# id: ADR-0007
# The contract test of the pipeline: ci.yml, the Makefile include, and
# the image ignore files. The client package has its own workflow.
# .claude/skills/r-github-pipeline/sdlc.mk comes from ralfskills and has
# its own tests there.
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
test -f .claude/skills/r-github-pipeline/sdlc.mk || fail "missing the installed sdlc.mk"
test ! -e sdlc.mk || fail "a root copy of sdlc.mk is back"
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

# include the installed sdlc.mk before any recipe, so help stays the default goal.
include_line=$(grep -n '^include .claude/skills/r-github-pipeline/sdlc.mk$' Makefile | head -1 | cut -d: -f1)
if [[ -z "$include_line" ]]; then
  fail "Makefile does not include .claude/skills/r-github-pipeline/sdlc.mk"
fi
# A recipe line starts with a tab and does not continue a variable line.
first_recipe=$(awk '/^\t/ && !cont {print NR; exit} {cont = /\\$/}' Makefile)
if [[ -n "$first_recipe" && "$first_recipe" -lt "$include_line" ]]; then
  fail "a recipe appears before the include of sdlc.mk"
fi
if grep -q 'project-setup/project.mk' Makefile; then
  fail "Makefile includes project.mk beside sdlc.mk"
fi
grep -q '^SDLC_CI = setup build editorconfig format lint test integration coverage report$' Makefile \
  || fail "make ci does not run the six gates, or runs a docs target"
if grep -q 'docs' <<<"$(grep '^SDLC_JOBS' Makefile)"; then
  fail "the report lists a docs job"
fi
grep -q '^PUBLISH_IMAGE = 1$' Makefile || fail "make login does not exist"
grep -q '^IMAGE ?= ghcr.io/rbe/reelbox$' Makefile || fail "the Makefile image is not ghcr.io/rbe/reelbox"
if grep -E -q '(^|[[:space:];&|])docker[[:space:]]' Makefile; then
  fail "Makefile runs Docker"
fi

dry=$(mktemp)
trap 'rm -f "$dry"' EXIT
make -n >"$dry"
if grep -q 'pip install' "$dry"; then
  fail "a bare make installs packages"
fi
grep -q 'does not publish' "$dry" || fail "help does not say ci skips publish"
grep -q 'Podman is the only container engine' "$dry" || fail "help does not keep Podman as the only engine"
for target in setup build test editorconfig format lint integration coverage; do
  # The test image has no Podman, so make doctor is left out of the dry run.
  make -n -o doctor "$target" >"$dry" 2>&1 || fail "make -n $target failed"
  test -s "$dry" || fail "make $target runs no recipe"
done
make -n image CHANNEL=nightly >"$dry"
grep -q 'podman build' "$dry" || fail "make image does not run podman build"
grep -q 'YT_DLP_CHANNEL=nightly' "$dry" || fail "make image does not pass the channel"
make -n image-ci >"$dry"
grep -q 'build/image/reelbox-image.tar' "$dry" || fail "make build does not save the image archive"
REGISTRY_TOKEN=super-secret-token REGISTRY_USER=someone make -n login >"$dry"
grep -F -q 'podman login "ghcr.io"' "$dry" || fail "make login does not log in to ghcr.io"
grep -q 'password-stdin' "$dry" || fail "make login puts the token on the command line"
if grep -q 'super-secret-token' "$dry"; then
  fail "make login prints the registry token"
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
if grep -q 'PYTHON_VERSION' "$workflow"; then
  fail "the workflow still sets a host Python"
fi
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
    "make cleanup-actions-artifacts"|"make setup"|"make build"|"make editorconfig"|"make format"|"make lint"|"make test"|"make integration"|"make coverage"|"make login"|"make publish-container"|"make cleanup-container-versions"|"make report") ;;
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
printf '%s\n' "$test_body" | grep -q 'fetch-depth: 0' || fail "test cannot see the default branch for make coverage"
gate_lines=$(printf '%s\n' "$test_body" | grep 'run: make' | sed 's/.*run: //')
want_gates=$(printf '%s\n' 'make editorconfig' 'make format' 'make lint' 'make test' 'make integration' 'make coverage')
if [[ "$gate_lines" != "$want_gates" ]]; then
  fail "the test job does not run the six gates in order: ${gate_lines}"
fi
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
printf '%s\n' "$publish_body" | grep -q "github.event_name == 'push'" || fail "a push to main cannot publish when AUTO_PUBLISH is true"
printf '%s\n' "$publish_body" | grep -q "vars.AUTO_PUBLISH == 'true'" || fail "a push to main publishes without AUTO_PUBLISH"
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
for needle in \
  'no `docs` job' \
  '.claude/skills/r-github-pipeline/sdlc.mk' \
  'There is no root copy of `sdlc.mk`.' \
  'A skipped or failed publish deletes nothing.' \
  'once they are an hour old' \
  'Podman is the only container engine.' \
  'build/report/index.md' \
  'publish-client.yml' \
  'pydeps/'; do
  grep -F -q "$needle" "$rules" || fail "pipeline rules dropped: ${needle}"
done
if grep -F -q 'commit SHA' "$rules"; then
  fail "pipeline rules publish a commit SHA"
fi
grep -q 'does not render docs' "$rules" || fail "pipeline rules do not explain the missing docs job"
grep -q 'publishContainer --> report' README.md || fail "README diagram does not run report after publish"
if grep -q 'report --> publishContainer' README.md; then
  fail "README diagram runs publish after report"
fi

cmp -s .dockerignore .containerignore || fail ".dockerignore and .containerignore differ"
for file in .dockerignore .containerignore; do
  for needle in '.claude' 'apm_modules' 'CLAUDE.md' 'docs' 'secrets' 'tests' '**/*.md' 'build'; do
    grep -q -F -- "$needle" "$file" || fail "$file does not exclude $needle"
  done
  for kept in 'plugins' 'config' 'image'; do
    if grep -q -E "^(${kept}|${kept}/|\\*\\*/${kept})\$" "$file"; then
      fail "$file excludes ${kept}, which the image copies"
    fi
  done
done
grep -q '^build/$' .gitignore || fail ".gitignore does not ignore build/"

echo "pipeline workflow and image ignore files"
