#!/bin/sh
# Decides whether an agent may merge the branch without the owner.
# make merge-check runs it. It prints one line for each reason to wait and
# exits 1, or prints that nothing waits and exits 0. It reads Git and the
# files that make gates wrote. It changes nothing.
#
#   merge-check.sh BASE
#
# BASE is the commit that the branch starts from. The environment holds
# MERGE_HOLD_FILES (Git pathspecs separated by spaces), MERGE_COVERAGE_MIN
# (a percentage of the changed lines), and PRE_PUSH (the path of
# pre-push.sh, which compares a commit with build/gates.ok).
#
# Each git call that finds something stands in an assignment, so a failed
# call stops the script and does not count as "nothing found".
set -euf
base=$1
diff_report=build/coverage/diff.md
# An installed skill holds this script, so a change of it always waits.
always_held='.claude/skills/r-* .claude/hooks/ .claude/settings.json'
settings='MERGE_(HOLD_FILES|COVERAGE_MIN|WITHOUT_CI)|BOARD_FILES'
source_path='\.(py|[cm]?[jt]sx?|java|groovy|go|sh|bash)$'
test_path='(^|/)(tests?|__tests__)/|(^|/)test_[^/]*\.py$|_test\.(go|py)$|\.(test|spec)\.[cm]?[jt]sx?$|\.bats$|(Tests?|Spec)\.(java|groovy)$'
test_start='^[[:space:]]*((async )?def test|func Test|@Test([^A-Za-z]|$)|@ParameterizedTest|(it|test)(\.each.*)?\(|@test |def ")'
test_skip='@(unittest\.)?skip|skipTest\(|SkipTest|pytest\.skip\(|mark\.(skip|xfail)|@(Disabled|Ignore)|(^|[^A-Za-z])assume(True|False|That|NoException)|(^|[^A-Za-z.])t\.([Ss]kip|todo)|(^|[^A-Za-z.])(it|test|describe|suite)\.(skip|todo|only)|(^|[^A-Za-z])x(it|describe)\(|(^|[^A-Za-z])(skip|todo|only): *[^f[:space:]]|^[[:space:]]*skip([[:space:]]|$)'
waits=0

git_plain() {
  git -c core.quotePath=false "$@"
}

wait_for_owner() {
  printf 'merge-check: waits for the owner: %s\n' "$1"
  waits=1
}

# Prints the lines of stdin as one line.
one_line() {
  paste -sd ' ' -
}

# Keeps the lines of stdin that match a pattern. No match is no failure.
only() {
  grep -E "$1" || true
}

without() {
  grep -vE "$1" || true
}

check_gates() {
  head=$(git rev-parse HEAD)
  if ! message=$(printf 'HEAD %s refs/heads/branch 0\n' "$head" | sh "$PRE_PUSH" 2>&1); then
    message=$(printf '%s\n' "$message" | one_line)
    wait_for_owner "make gates did not pass for this commit. $message"
  fi
  open=$(git status --porcelain)
  if [ -n "$open" ]; then
    wait_for_owner "the working tree has changes that are not committed."
  fi
}

check_files() {
  # shellcheck disable=SC2086
  held=$(git_plain diff --no-renames --name-only "$base" HEAD -- $always_held $MERGE_HOLD_FILES)
  if [ -n "$held" ]; then
    held=$(printf '%s\n' "$held" | one_line)
    wait_for_owner "the change touches files that wait: $held"
  fi
  # Git still quotes a name with a tab, a quote, or a line break.
  quoted=$(printf '%s\n' "$changed" | only '^"' | one_line)
  if [ -n "$quoted" ]; then
    wait_for_owner "the check cannot read these file names: $quoted"
  fi
}

# Prints the settings in the makefiles of a commit, each as one line, also
# when the makefile continues it with a backslash.
settings_at() {
  text=$(git grep -hE '' "$1" -- Makefile '*.mk' || true)
  printf '%s\n' "$text" | awk '{ while (sub(/\\$/, "") && (getline more) > 0) $0 = $0 more; print }' | only "$settings"
}

check_settings() {
  before=$(settings_at "$base")
  after=$(settings_at HEAD)
  if [ "$before" != "$after" ]; then
    wait_for_owner "the change alters a setting of merge-check in a makefile."
  fi
}

# diff-cover writes "- **Total**: 12 lines" and "- **Missing**: 3 lines"
# for each report, and no such line when no changed line can be covered. It
# names each file that has a covered or a missing line, with &#46; for a dot.
check_coverage() {
  if [ ! -f "$diff_report" ]; then
    wait_for_owner "$diff_report is missing. Run make gates."
    return 0
  fi
  total=$(awk '/\*\*Total\*\*:/ { n += $3 } END { print n + 0 }' "$diff_report")
  missing=$(awk '/\*\*Missing\*\*:/ { n += $3 } END { print n + 0 }' "$diff_report")
  covered=$((total - missing))
  if [ "$((covered * 100))" -lt "$((total * MERGE_COVERAGE_MIN))" ]; then
    wait_for_owner "tests run $covered of $total changed lines, less than $MERGE_COVERAGE_MIN percent."
  fi
  report=$(sed 's/&#46;/./g' "$diff_report")
  new=$(git_plain diff -M --diff-filter=A --name-only "$base" HEAD)
  unmeasured=$(printf '%s\n' "$new" | only "$source_path" | without "$test_path" | while IFS= read -r file; do
    case "$report" in *"$file"*) ;; *) printf '%s\n' "$file" ;; esac
  done | one_line)
  if [ -n "$unmeasured" ]; then
    wait_for_owner "no coverage report names these new files: $unmeasured"
  fi
}

# Prints the lines of the test files that the branch adds (+) or removes (-).
test_lines() {
  printf '%s\n' "$change" | TEST_PATH=$test_path SIGN=$1 awk '
    /^diff --git / { header = 1; keep = 0; next }
    header && /^(---|\+\+\+) / { path = $0; sub(/^.... ?/, "", path); sub(/^[ab]\//, "", path); sub(/\t$/, "", path); if (path ~ ENVIRON["TEST_PATH"]) keep = 1; next }
    /^@@ / { header = 0; next }
    !header && keep && substr($0, 1, 1) == ENVIRON["SIGN"] { print substr($0, 2) }'
}

check_tests() {
  deleted=$(git_plain diff -M --diff-filter=D --name-only "$base" HEAD)
  deleted=$(printf '%s\n' "$deleted" | only "$test_path" | one_line)
  if [ -n "$deleted" ]; then
    wait_for_owner "the change deletes test files: $deleted"
  fi
  added=$(test_lines + | grep -cE "$test_start" || true)
  removed=$(test_lines - | grep -cE "$test_start" || true)
  if [ "$removed" -gt "$added" ]; then
    wait_for_owner "the change removes $removed tests and adds $added."
  fi
  skipped=$(test_lines + | grep -cE "$test_skip" || true)
  if [ "$skipped" -gt 0 ]; then
    wait_for_owner "new lines of the test files that skip a test or run only one: $skipped"
  fi
}

# The history file is deleted when the task closes, so the check reads its
# text from the commits of the branch.
check_review() {
  history=$(git log -p --no-renames --format= "$base..HEAD" -- docs/history/)
  regression=$(printf '%s\n' "$history" | only '^\+regression: .')
  if [ -z "$regression" ]; then
    wait_for_owner "the Review section has no line 'regression:'."
  fi
  defects=$(git diff --no-renames --diff-filter=A --unified=0 "$base" HEAD -- docs/roadmap/)
  defects=$(printf '%s\n' "$defects" | only '^\+kind: *defect')
  # Without docs/adr/, a planned requirement row replaces a roadmap row.
  if [ ! -d docs/adr ]; then
    rows=$(git diff --unified=0 "$base" HEAD -- docs/requirements/)
    defects=$defects$(printf '%s\n' "$rows" | only '^\+.*\| planned \|')
  fi
  if [ -n "$defects" ]; then
    wait_for_owner "the branch adds open work: a roadmap row of the kind defect, or a planned requirement row."
  fi
}

changed=$(git_plain diff --no-renames --name-only "$base" HEAD)
change=$(git_plain diff --no-renames --unified=0 "$base" HEAD)
check_gates
check_files
check_settings
check_coverage
check_tests
check_review
if [ "$waits" -eq 0 ]; then
  printf '%s\n' "merge-check: nothing waits for the owner."
fi
exit "$waits"
