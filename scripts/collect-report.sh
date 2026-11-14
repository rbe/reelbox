#!/usr/bin/env bash
# Assemble reports/report.txt from the logs the pipeline jobs left behind.
# CI passes job results and the GitHub context. A local `make report` still
# writes the file from whatever is in the reports directory.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
REPORTS=${1:-${REPORTS:-$ROOT/reports}}
case "$REPORTS" in
  /*) ;;
  *) REPORTS="$ROOT/$REPORTS" ;;
esac

mkdir -p "$REPORTS"
rm -f "$REPORTS/summary.txt"

tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT

# Last KEY=value line in a file. The key is matched literally.
field() {
  file=$1
  key=$2
  if [ ! -f "$file" ]; then
    return 0
  fi
  awk -v key="$key" '
    index($0, key "=") == 1 {
      last = substr($0, length(key) + 2)
    }
    END {
      if (last != "") print last
    }
  ' "$file"
}

blank() {
  value=${1:-}
  if [ -n "$value" ]; then
    printf '%s\n' "$value"
  else
    printf '%s\n' "$2"
  fi
}

quote_file() {
  title=$1
  file=$2
  missing=$3
  printf '\n=== %s ===\n' "$title"
  if [ -f "$file" ]; then
    cat "$file"
    printf '\n'
  else
    printf '%s\n' "$missing"
  fi
}

human_bytes() {
  n=${1:-}
  case "$n" in
    ''|*[!0-9]*)
      printf '%s\n' "${n:-not recorded}"
      ;;
    *)
      if [ "$n" -ge 1048576 ]; then
        awk -v n="$n" 'BEGIN { printf "%.1f MiB (%d bytes)\n", n/1048576, n }'
      elif [ "$n" -ge 1024 ]; then
        awk -v n="$n" 'BEGIN { printf "%.1f KiB (%d bytes)\n", n/1024, n }'
      else
        printf '%s bytes\n' "$n"
      fi
      ;;
  esac
}

registry_host() {
  ref=$1
  host=${ref%%/*}
  case "$host" in
    *.*|*:*|localhost) printf '%s\n' "$host" ;;
    *) printf '%s\n' "" ;;
  esac
}

setup_result=${JOB_SETUP_RESULT:-not recorded}
build_result=${JOB_BUILD_RESULT:-not recorded}
test_result=${JOB_TEST_RESULT:-not recorded}
publish_result=${JOB_PUBLISH_RESULT:-not recorded}
event_name=${GITHUB_EVENT_NAME:-}
ref=${GITHUB_REF:-}
sha=${GITHUB_SHA:-}
if [ -z "$sha" ] && command -v git >/dev/null 2>&1; then
  sha=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || true)
fi
commit_subject=""
if command -v git >/dev/null 2>&1; then
  commit_subject=$(git -C "$ROOT" log -1 --format=%s 2>/dev/null || true)
fi

image_name=$(field "$REPORTS/publish.txt" image_name)
if [ -z "$image_name" ]; then
  image_name=$(field "$REPORTS/build.txt" build.image_name)
fi
if [ -z "$image_name" ]; then
  image_name=${IMAGE_NAME:-ghcr.io/rbe/reelbox}
fi

image_ref_source=""
image_ref=$(field "$REPORTS/publish.txt" image_ref)
if [ "$image_ref" = missing ]; then
  image_ref=""
fi
if [ -n "$image_ref" ]; then
  image_ref_source=publish
fi
if [ -z "$image_ref" ]; then
  image_ref=$(field "$REPORTS/build.txt" build.image_ref)
  if [ -n "$image_ref" ]; then
    image_ref_source=build
  fi
fi
if [ -z "$image_ref" ]; then
  image_ref=$(field "$REPORTS/build.txt" build.image_ref_file)
  if [ -n "$image_ref" ]; then
    image_ref_source=build
  fi
fi
version=${VERSION:-}
if [ -z "$version" ]; then
  version=$(field "$REPORTS/build.txt" build.version)
fi
if [ -z "$image_ref" ] && [ "$build_result" = success ] && [ -n "$image_name" ] && [ -n "$version" ]; then
  image_ref="${image_name}:${version}"
  image_ref_source=workflow
fi

tag=$(field "$REPORTS/publish.txt" tag)
if [ "$tag" = missing ]; then
  tag=""
fi
if [ -z "$tag" ] && [ -n "$image_ref" ]; then
  tag=${image_ref##*:}
fi

engine=$(field "$REPORTS/publish.txt" engine)
if [ -z "$engine" ]; then
  engine=$(field "$REPORTS/build.txt" build.engine)
fi
digest=$(field "$REPORTS/publish.txt" digest)
also_tag=$(field "$REPORTS/publish.txt" also_tag)
git_tag=$(field "$REPORTS/publish.txt" git_tag)
image_build=$(field "$REPORTS/publish.txt" build)
cleanup_result=$(field "$REPORTS/cleanup-package-versions.txt" result)
cleanup_kept=$(field "$REPORTS/cleanup-package-versions.txt" kept)
cleanup_deleted=$(field "$REPORTS/cleanup-package-versions.txt" deleted)
archive_bytes=$(field "$REPORTS/build.txt" build.archive_bytes)
image_id=$(field "$REPORTS/build.txt" build.image_id)
build_channel=$(field "$REPORTS/build.txt" build.channel)
yt_dlp=$(field "$REPORTS/build.txt" build.yt_dlp_version)
setup_python=$(field "$REPORTS/setup.txt" setup.python)
test_python=$(field "$REPORTS/make-test.txt" test.python)
if [ -z "$test_python" ]; then
  test_python=$setup_python
fi

file_result=$(field "$REPORTS/publish.txt" result)
outcome=""
if [ "$publish_result" = failure ] && [ "$file_result" = pushed ]; then
  outcome=pushed
elif [ "$publish_result" = failure ]; then
  outcome=failed
elif [ "$publish_result" = success ]; then
  if [ "$file_result" = pushed ]; then
    outcome=pushed
  else
    outcome=unrecorded
  fi
elif [ "$publish_result" = skipped ] || [ "$publish_result" = cancelled ]; then
  outcome=$publish_result
elif [ -n "$file_result" ] && [ "$file_result" != not-run ]; then
  outcome=$file_result
elif [ "$publish_result" = "not recorded" ]; then
  outcome=not-run
else
  outcome=${publish_result:-not-run}
fi

allowed=0
if [ "$event_name" = push ] && { [ "$ref" = refs/heads/main ] || [ "$ref" = refs/heads/master ]; }; then
  allowed=1
fi
if [ "$event_name" = workflow_dispatch ] && [ "${DISPATCH_JOB:-}" = publish-container ]; then
  allowed=1
fi

why=""
add_why() {
  if [ -n "$why" ]; then
    why="${why}
"
  fi
  why="${why}$1"
}

case "$outcome" in
  pushed)
    dest=$(registry_host "$image_ref")
    if [ -z "$dest" ]; then
      dest="the engine that loaded the archive"
    fi
    pushed_why="Pushed ${image_ref:-the image} to ${dest}."
    if [ -n "$tag" ]; then
      pushed_why="${pushed_why} The tag is ${tag}."
    fi
    if [ "$event_name" = workflow_dispatch ]; then
      pushed_why="${pushed_why} Run workflow selected publish-container, and build and test succeeded."
    elif [ "$ref" = refs/heads/main ]; then
      pushed_why="${pushed_why} This run is a push to main, and build and test succeeded."
    elif [ "$ref" = refs/heads/master ]; then
      pushed_why="${pushed_why} This run is a push to master, and build and test succeeded."
    fi
    if [ -n "$also_tag" ]; then
      pushed_why="${pushed_why} Also tagged ${also_tag}."
    fi
    add_why "$pushed_why"
    if [ "$cleanup_result" = kept ] || [ "$cleanup_result" = deleted ]; then
      add_why "Package cleanup kept ${cleanup_kept} package versions and deleted ${cleanup_deleted} older versions."
    elif [ "$publish_result" = failure ] || [ "$cleanup_result" = failed ] || [ "$cleanup_result" = refused ]; then
      add_why "Package cleanup failed after the push."
    fi
    ;;
  failed)
    if [ -n "$image_ref" ]; then
      add_why "Did not push ${image_ref}. publish-container failed. The log is publish-container.txt."
    else
      add_why "Did not push. publish-container failed. The log is publish-container.txt."
    fi
    add_why "Package cleanup deleted nothing."
    ;;
  unrecorded)
    add_why "publish-container succeeded, but it did not record publish.txt."
    ;;
  cancelled)
    add_why "Did not push. publish-container was cancelled."
    add_why "Package cleanup deleted nothing."
    ;;
  not-run)
    add_why "No publish result was recorded. This report was assembled without a CI publish job result."
    add_why "Package cleanup deleted nothing."
    ;;
  skipped)
    if [ "$allowed" -eq 1 ] && [ "$build_result" = success ] && [ "$test_result" = success ]; then
      add_why "Did not push. publish-container was skipped even though build and test succeeded and this run was allowed to publish."
    else
      add_why "Did not push. publish-container was skipped."
    fi
    if [ "$build_result" != success ]; then
      add_why "build finished as ${build_result}, and publish waits for a successful image."
    fi
    if [ "$test_result" != success ]; then
      add_why "test finished as ${test_result}, and publish waits for successful tests."
    fi
    if [ "$event_name" = push ] && [ "$ref" != refs/heads/main ] && [ "$ref" != refs/heads/master ]; then
      shown_ref=$ref
      if [ -z "$shown_ref" ]; then
        shown_ref="unknown"
      fi
      add_why "This ref is ${shown_ref}, and only a push to main or master publishes the image."
    fi
    if [ "$event_name" = workflow_dispatch ] && [ "${DISPATCH_JOB:-}" != publish-container ]; then
      selected=${DISPATCH_JOB:-unknown}
      add_why "Run workflow selected ${selected}, which does not publish."
    fi
    add_why "Package cleanup deleted nothing."
    ;;
  *)
    add_why "publish-container finished as ${outcome}."
    ;;
esac

why_line=$(printf '%s\n' "$why" | awk 'BEGIN{ORS=""} NR>1 { printf " | " } { printf "%s", $0 } END { print "" }')

unittest_ran=""
unittest_status=""
if [ -f "$REPORTS/unittest.txt" ]; then
  unittest_ran=$(grep -E '^Ran [0-9]+ test' "$REPORTS/unittest.txt" | tail -n 1 || true)
  unittest_status=$(grep -E '^(OK|FAILED)' "$REPORTS/unittest.txt" | tail -n 1 || true)
fi
coverage_total=""
if [ -f "$REPORTS/coverage.txt" ]; then
  coverage_total=$(grep '^TOTAL' "$REPORTS/coverage.txt" | tail -n 1 || true)
fi
coverage_percent=""
if [ -n "$coverage_total" ]; then
  coverage_percent=$(printf '%s\n' "$coverage_total" | awk '{ print $NF }')
fi
line_rate=""
if [ -f "$REPORTS/coverage.xml" ]; then
  line_rate=$(sed -n 's/.*line-rate="\([^"]*\)".*/\1/p' "$REPORTS/coverage.xml" | head -n 1 || true)
fi

base_image=""
whisper=""
av_pin=""
container_yt=""
if [ -f "$ROOT/Containerfile" ]; then
  base_image=$(sed -n 's/^FROM //p' "$ROOT/Containerfile" | head -n 1 || true)
  container_yt=$(sed -n 's/^ARG YT_DLP_VERSION=//p' "$ROOT/Containerfile" | head -n 1 || true)
  whisper=$(sed -n 's/.*faster-whisper==\([0-9.]*\).*/\1/p' "$ROOT/Containerfile" | head -n 1 || true)
  av_pin=$(sed -n 's/.*av==\([0-9.]*\).*/\1/p' "$ROOT/Containerfile" | head -n 1 || true)
fi

ref_name=${GITHUB_REF_NAME:-}
if [ -z "$ref_name" ] && [ -n "$ref" ]; then
  case "$ref" in
    refs/heads/*) ref_name=${ref#refs/heads/} ;;
    refs/tags/*) ref_name=${ref#refs/tags/} ;;
    *) ref_name=$ref ;;
  esac
fi
if [ "$event_name" = workflow_dispatch ]; then
  selected_label=$(blank "${DISPATCH_JOB:-}" "not recorded")
elif [ -n "$event_name" ]; then
  selected_label="not a manual run"
else
  selected_label="not recorded"
fi
image_ref_note=""
if [ "$image_ref_source" = workflow ]; then
  image_ref_note="Image ref was taken from the workflow image name and version because the build log did not record one."
fi

script_notes=""
add_script() {
  name=$1
  if [ -n "$script_notes" ]; then
    script_notes="${script_notes}
"
  fi
  if [ ! -f "$REPORTS/$name" ]; then
    script_notes="${script_notes}${name}: not collected"
    return
  fi
  if grep -E -q '^FAIL:' "$REPORTS/$name"; then
    script_notes="${script_notes}${name}: contains FAIL"
  else
    script_notes="${script_notes}${name}: collected"
  fi
}
add_script test-reelbox.txt
add_script test-move-instagram-lists.txt
add_script test-pipeline.txt
add_script test-report.txt

file_list=$(find "$REPORTS" -type f ! -name report.txt ! -name summary.txt | sort || true)

{
  printf '%s\n' "Reelbox run report"
  printf '%s\n' "=================="
  printf '\n'
  printf '%s\n' "Open this file for the quality and the process of the run. The other files in the report artifact are the logs quoted below."
  printf '\n'
  printf '%s\n' "Conclusions"
  printf '%s\n' "-----------"
  if [ "$test_result" = "not recorded" ] && [ ! -f "$REPORTS/unittest.txt" ]; then
    printf '%s\n' "Tests: no CI test result was recorded, and unittest output was not collected."
  elif [ -n "$unittest_ran" ] && [ -n "$unittest_status" ]; then
    printf '%s\n' "Tests: ${test_result}. ${unittest_ran}. ${unittest_status}"
  elif [ -n "$unittest_ran" ]; then
    printf '%s\n' "Tests: ${test_result}. ${unittest_ran}"
  elif [ -n "$unittest_status" ]; then
    printf '%s\n' "Tests: ${test_result}. ${unittest_status}"
  else
    printf '%s\n' "Tests: ${test_result}. Unittest output was not collected."
  fi
  if [ -n "$coverage_total" ]; then
    printf '%s\n' "Coverage: ${coverage_total}"
  else
    printf '%s\n' "Coverage: not collected."
  fi
  if [ -n "$line_rate" ]; then
    printf '%s\n' "coverage.xml line-rate: ${line_rate}"
  fi
  printf '%s\n' "Publish: ${outcome}."
  printf '%s\n' "$why"
  if [ -n "$image_ref" ]; then
    printf '%s\n' "Image: ${image_ref}"
  else
    printf '%s\n' "Image: ${image_name} (no tag was recorded)"
  fi
  if [ -n "$tag" ]; then
    printf '%s\n' "Tag: ${tag}"
  else
    printf '%s\n' "Tag: not recorded"
  fi
  if [ -n "$also_tag" ]; then
    printf '%s\n' "Also tagged: ${also_tag}"
  fi
  if [ -n "$image_ref_note" ]; then
    printf '%s\n' "$image_ref_note"
  fi
  if [ -n "$digest" ]; then
    printf '%s\n' "Digest: ${digest}"
  else
    printf '%s\n' "Digest: not recorded"
  fi

  printf '\n%s\n%s\n' "Run" "---"
  printf '%s\n' "Repository: $(blank "${GITHUB_REPOSITORY:-}" "not recorded")"
  printf '%s\n' "Workflow: $(blank "${GITHUB_WORKFLOW:-}" "not recorded")"
  printf '%s\n' "Event: $(blank "$event_name" "not recorded")"
  printf '%s\n' "Ref: $(blank "$ref" "not recorded")"
  printf '%s\n' "Ref name: $(blank "$ref_name" "not recorded")"
  printf '%s\n' "Commit: $(blank "$sha" "not recorded")"
  if [ -n "$commit_subject" ]; then
    printf '%s\n' "Commit subject: ${commit_subject}"
  fi
  printf '%s\n' "Actor: $(blank "${GITHUB_ACTOR:-}" "not recorded")"
  if [ -n "${GITHUB_RUN_ID:-}" ] && [ -n "${GITHUB_SERVER_URL:-}" ] && [ -n "${GITHUB_REPOSITORY:-}" ]; then
    printf '%s\n' "Run URL: ${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID}"
  else
    printf '%s\n' "Run URL: not recorded"
  fi
  printf '%s\n' "Run number: $(blank "${GITHUB_RUN_NUMBER:-}" "not recorded")"
  printf '%s\n' "Run attempt: $(blank "${GITHUB_RUN_ATTEMPT:-}" "not recorded")"
  printf '%s\n' "Selected job: ${selected_label}"
  printf '%s\n' "Published tag: MAJOR.MINOR.PATCH-<run number> from the nearest vMAJOR.MINOR.PATCH tag on the commit, plus latest on that same image. When no vMAJOR.MINOR.PATCH tag exists, the tag is the commit SHA."
  printf '%s\n' "Workflow image: ${image_name}"
  printf '%s\n' "Report runner: $(blank "${RUNNER_OS:-}" "unknown")/$(blank "${RUNNER_ARCH:-}" "unknown")"
  printf '%s\n' "Report assembled: $(date -u +%Y-%m-%dT%H:%M:%SZ)"

  printf '\n%s\n%s\n' "Jobs" "----"
  printf '%s\n' "setup: ${setup_result}"
  printf '%s\n' "build: ${build_result}"
  printf '%s\n' "test: ${test_result}"
  printf '%s\n' "publish-container: ${publish_result}"
  printf '%s\n' "report: running (this job writes the artifact)"
  printf '%s\n' "setup runner: $(blank "$(field "$REPORTS/setup.txt" setup.runner)" "not recorded")"
  printf '%s\n' "build runner: $(blank "$(field "$REPORTS/build.txt" build.runner)" "not recorded")"
  printf '%s\n' "test runner: $(blank "$(field "$REPORTS/make-test.txt" test.runner)" "not recorded")"
  printf '%s\n' "publish runner: $(blank "$(field "$REPORTS/publish-container.txt" publish.runner)" "not recorded")"

  printf '\n%s\n%s\n' "Publish" "-------"
  printf '%s\n' "Result: ${outcome}"
  printf '%s\n' "$why"
  printf '%s\n' "Image name: ${image_name}"
  printf '%s\n' "Image ref: $(blank "$image_ref" "not recorded")"
  if [ -n "$image_ref_note" ]; then
    printf '%s\n' "$image_ref_note"
  fi
  if [ -n "$also_tag" ] && [ -n "$tag" ]; then
    printf '%s\n' "Tags: ${tag}, ${also_tag}"
  else
    printf '%s\n' "Tags: $(blank "$tag" "not recorded")"
  fi
  if [ -n "$git_tag" ]; then
    printf '%s\n' "Git tag: ${git_tag}"
  fi
  if [ -n "$image_build" ]; then
    printf '%s\n' "Image build: ${image_build}"
  fi
  printf '%s\n' "Engine: $(blank "$engine" "not recorded")"
  printf '%s\n' "Digest: $(blank "$digest" "not recorded")"
  if [ "$cleanup_result" = kept ] || [ "$cleanup_result" = deleted ]; then
    printf '%s\n' "Package cleanup: kept ${cleanup_kept}, deleted ${cleanup_deleted}."
  elif [ -n "$cleanup_result" ]; then
    printf '%s\n' "Package cleanup: ${cleanup_result}. Deleted nothing."
  elif [ "$outcome" = pushed ]; then
    printf '%s\n' "Package cleanup: not recorded."
  else
    printf '%s\n' "Package cleanup: deleted nothing."
  fi
  printf '%s\n' "The image archive is the image artifact (dist/image.tar). This report does not copy that archive."

  printf '\n%s\n%s\n' "Quality" "-------"
  printf '%s\n' "test job: ${test_result}"
  printf '%s\n' "Python: $(blank "$test_python" "not recorded")"
  if [ -n "$unittest_ran" ]; then
    printf '%s\n' "Unittest: ${unittest_ran}"
  else
    printf '%s\n' "Unittest: not collected"
  fi
  if [ -n "$unittest_status" ]; then
    printf '%s\n' "Unittest status: ${unittest_status}"
  fi
  if [ -n "$coverage_total" ]; then
    printf '%s\n' "Coverage total: ${coverage_total}"
  else
    printf '%s\n' "Coverage total: not collected"
  fi
  if [ -n "$coverage_percent" ]; then
    printf '%s\n' "Coverage percent: ${coverage_percent}"
  fi
  if [ -n "$line_rate" ]; then
    printf '%s\n' "coverage.xml line-rate: ${line_rate}"
  else
    printf '%s\n' "coverage.xml: not collected"
  fi
  printf '%s\n' "Shell scripts:"
  printf '%s\n' "$script_notes"

  printf '\n%s\n%s\n' "Build" "-----"
  printf '%s\n' "build job: ${build_result}"
  printf '%s\n' "Image ref: $(blank "$image_ref" "not recorded")"
  if [ -n "$image_ref_note" ]; then
    printf '%s\n' "$image_ref_note"
  fi
  printf '%s\n' "Tag: $(blank "$tag" "not recorded")"
  printf '%s\n' "Engine: $(blank "$engine" "not recorded")"
  printf '%s\n' "Image id: $(blank "$image_id" "not recorded")"
  printf '%s\n' "Archive size: $(human_bytes "$archive_bytes")"
  printf '%s\n' "Channel: $(blank "$build_channel" "not recorded")"
  printf '%s\n' "yt-dlp pin recorded by build: $(blank "$yt_dlp" "not recorded")"
  printf '%s\n' "The saved archive is dist/image.tar in the image artifact. publish-container loads that file and does not build again."

  printf '\n%s\n%s\n' "Toolchain" "---------"
  printf '%s\n' "Base image: $(blank "$base_image" "not recorded")"
  printf '%s\n' "Containerfile yt-dlp: $(blank "$container_yt" "not recorded")"
  printf '%s\n' "faster-whisper: $(blank "$whisper" "not recorded")"
  printf '%s\n' "av: $(blank "$av_pin" "not recorded")"
  printf '%s\n' "Python for tests: $(blank "$test_python" "not recorded")"
  printf '%s\n' "setup stamp: $(blank "$(field "$REPORTS/setup.txt" setup.stamp)" "not recorded")"
  printf '%s\n' "Deno is installed in the image. This report does not start the image to read its version."

  printf '\n%s\n%s\n' "Process" "-------"
  printf '%s\n' "setup has no needs. build and test both wait for setup and run together. publish-container waits for build and test. It runs on a push to main or master after those two succeed, and when Run workflow selects publish-container. It pushes MAJOR.MINOR.PATCH-<run number> from the nearest vMAJOR.MINOR.PATCH tag, or the commit SHA when that tag is missing, and latest on that same image. After the push succeeds it keeps that package version and one former. A skipped or failed publish deletes nothing. report is the last job. It waits for setup, build, test, and publish-container, and it still runs when publish-container is skipped or when an earlier job fails. It does not run when the workflow is cancelled."
  printf '%s\n' "This run: event $(blank "$event_name" "not recorded"), ref $(blank "$ref" "not recorded"), selected job ${selected_label}."
  printf '%s\n' "make setup output is setup.txt. make build output is build.txt. make test output is make-test.txt, split across unittest.txt, coverage.txt, coverage.xml, and the test-*.txt script logs. make publish-container output is publish-container.txt. publish.txt is the structured push record when the publish job ran. cleanup-package-versions.txt is the package cleanup record."

  quote_file "make setup" "$REPORTS/setup.txt" "Not collected. setup finished as ${setup_result}."
  quote_file "make build" "$REPORTS/build.txt" "Not collected. build finished as ${build_result}."
  quote_file "make test" "$REPORTS/make-test.txt" "Not collected. test finished as ${test_result}."
  quote_file "tests/test_reelbox.sh" "$REPORTS/test-reelbox.txt" "Not collected. test finished as ${test_result}."
  quote_file "tests/test_move_instagram_lists.sh" "$REPORTS/test-move-instagram-lists.txt" "Not collected. test finished as ${test_result}."
  quote_file "tests/test_pipeline.sh" "$REPORTS/test-pipeline.txt" "Not collected. test finished as ${test_result}."
  quote_file "tests/test_report.sh" "$REPORTS/test-report.txt" "Not collected. test finished as ${test_result}."
  quote_file "unittest" "$REPORTS/unittest.txt" "Not collected. test finished as ${test_result}."
  quote_file "coverage" "$REPORTS/coverage.txt" "Not collected. test finished as ${test_result}."
  if [ -f "$REPORTS/coverage.xml" ]; then
    printf '\n%s\n' "coverage.xml is in this artifact (line-rate ${line_rate:-unknown}). It is not pasted here."
  else
    printf '\n%s\n' "coverage.xml was not collected."
  fi
  quote_file "make publish-container" "$REPORTS/publish-container.txt" "Not collected. publish-container finished as ${publish_result}."
  quote_file "publish.txt" "$REPORTS/publish.txt" "Not collected. publish-container finished as ${publish_result}."
  quote_file "cleanup-package-versions.txt" "$REPORTS/cleanup-package-versions.txt" "Not collected. publish-container finished as ${publish_result}."

  printf '\n%s\n%s\n' "Files" "-----"
  if [ -n "$file_list" ]; then
    printf '%s\n' "$file_list" | while IFS= read -r file; do
      rel=${file#"$REPORTS"/}
      printf '%s\n' "$rel"
    done
  else
    printf '%s\n' "No logs were collected."
  fi
  printf '%s\n' "report.txt (this file)"

  printf '\n%s\n%s\n' "Fields" "------"
  printf '%s\n' "job.setup=${setup_result}"
  printf '%s\n' "job.build=${build_result}"
  printf '%s\n' "job.test=${test_result}"
  printf '%s\n' "job.publish-container=${publish_result}"
  printf '%s\n' "publish.result=${outcome}"
  printf '%s\n' "publish.image_name=${image_name}"
  printf '%s\n' "publish.image_ref=${image_ref}"
  printf '%s\n' "publish.tag=${tag}"
  printf '%s\n' "publish.also_tag=${also_tag}"
  printf '%s\n' "publish.git_tag=${git_tag}"
  printf '%s\n' "publish.engine=${engine}"
  printf '%s\n' "cleanup.result=${cleanup_result}"
  printf '%s\n' "cleanup.kept=${cleanup_kept}"
  printf '%s\n' "cleanup.deleted=${cleanup_deleted}"
  printf '%s\n' "publish.digest=${digest}"
  printf '%s\n' "publish.why=${why_line}"
  printf '%s\n' "build.image_id=${image_id}"
  printf '%s\n' "build.archive_bytes=${archive_bytes}"
  printf '%s\n' "build.channel=${build_channel}"
  printf '%s\n' "build.yt_dlp_version=${yt_dlp}"
  printf '%s\n' "tests.ran=${unittest_ran}"
  printf '%s\n' "tests.status=${unittest_status}"
  printf '%s\n' "coverage.total=${coverage_total}"
  printf '%s\n' "coverage.percent=${coverage_percent}"
  printf '%s\n' "coverage.line_rate=${line_rate}"
} > "$tmp"

mv "$tmp" "$REPORTS/report.txt"
trap - EXIT
printf '%s\n' "Wrote ${REPORTS}/report.txt"
