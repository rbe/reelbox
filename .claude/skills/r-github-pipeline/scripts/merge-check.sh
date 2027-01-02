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
# (a percentage of the changed lines), MERGE_UNMEASURED_FILES (Git pathspecs
# of files that no coverage report can name), PRE_PUSH (the path of pre-push.sh,
# which compares a commit with build/gates.ok), and RULE_CHANGES (the path
# of rule-changes.sh, or nothing when r-record is not installed).
#
# Each git call that finds something stands in an assignment, so a failed
# call stops the script and does not count as "nothing found".
set -euf
base=$1
diff_report=build/coverage/diff.md
# An installed skill holds this script, so a change of it always waits.
always_held='.claude/skills/r-* .claude/hooks/ .claude/settings.json'
# The files that say what the format, lint, and coverage gates check.
gate_files='*.editorconfig *.editorconfig-checker.json *.ecrc *eslint.config.* *.eslintrc* *.eslintignore *.prettierrc* *prettier.config.* *.prettierignore *tsconfig*.json *ruff.toml *.coveragerc *.shellcheckrc *checkstyle*.xml *checkstyle/* *codenarc/* *.golangci.* *.swift-format *vitest.config.* *jest.config.*'
gate_scripts='"(pre|post)?(lint|format|test|coverage|typecheck)[^"]*"[[:space:]]*:'
gate_sections='^[[]+tool[.](ruff|coverage|pytest|mypy|pyright|black|isort)'
settings='MERGE_(HOLD_FILES|COVERAGE_MIN|UNMEASURED_FILES|WITHOUT_CI)|BOARD_FILES|AGENT_TARGETS'
gate_settings='(^|[^A-Z_])((FORMAT|LINT|TEST|INTEGRATION|COVERAGE|POD_TEST)_CMD|([A-Z0-9_]+_)?TEST_RUN|COVERED_[A-Z]+|VITEST_(RUN|TEST|COVERAGE)|(NODE|PYTHON)_(TEST|COVERAGE)|NODE_TYPECHECK|SWIFT_PATHS|CONTAINER_GATES)([^A-Z_]|$)'
test_lists='^[[:space:]]*((override|export)[[:space:]]+)?[A-Z0-9_]+_TESTS[[:space:]]*[:?+]*='
source_path='\.(py|[cm]?[jt]sx?|java|groovy|go|swift|sh|bash)$'
test_path='(^|/)(tests?|__tests__)/|(^|/)test_[^/]*\.py$|_test\.(go|py)$|\.(test|spec)\.[cm]?[jt]sx?$|\.bats$|(Tests?|Spec)\.(java|groovy)$|(^|/)[A-Za-z0-9_-]*Tests/.*\.swift$'
test_start='^[[:space:]]*((async )?def test|func Test|(@[A-Za-z]+ +)*@Test([^A-Za-z]|$)|[[:space:]]+(@[A-Za-z]+ +)*func test[A-Z0-9_][A-Za-z0-9_]*\(\)|@Test([^A-Za-z]|$)|@ParameterizedTest|(it|test)(\.each.*)?\(|@test |def ")'
test_skip='@(Test|Suite)\(.*\.(disabled|enabled)\(|XCTSkip|withKnownIssue|(^|,)[[:space:]]*\.(disabled|enabled)\((if:|"|\)|$)|@(unittest\.)?skip|skipTest\(|SkipTest|pytest\.skip\(|mark\.(skip|xfail)|@(Disabled|Ignore)|(^|[^A-Za-z])assume(True|False|That|NoException)|(^|[^A-Za-z.])t\.([Ss]kip|todo)|(^|[^A-Za-z.])(it|test|describe|suite)\.(skip|todo|only)|(^|[^A-Za-z])x(it|describe)\(|(^|[{,(]|\*/)[[:space:]]*((skip|todo|only)|["'\''](skip|todo|only)["'\'']): *([^f,;[:space:]]|f[^a]|fa[^l])|^[[:space:]]*skip([[:space:]]|$)'
# The start of a line of the Review section, in any list form.
list_start='^[[:space:]]*([-*+]|[0-9]+[.)])?[[:space:]]*([[][ xX][]][[:space:]]*)?[*_`]*'
# As "- plan: proven: ..." and "- regression: ...".
plan_line="${list_start}[Pp]lan[*_]*:"
regression_line="^[[:space:]]*([-*+]|[0-9]+[.)])?[[:space:]]*[*_\`]*[Rr]egression[*_\`]*:[*_\`[:space:]]*[^*_\`[:space:]]"
# As '- rule change: ADR-0001, ADR-0002: "The words of the owner", 2026-12-31.'
# and "- same rule: ADR-0001: only the path differs."
marks='[*_`[:space:]]*'
rule_ids="${marks}[A-Z]+-[0-9][0-9a-z, A-Z-]*${marks}:${marks}"
approved_line="${list_start}[Rr]ule change[*_\`]*:${rule_ids}\"[^\"<[:space:]][^\"]*\""
same_line="${list_start}[Ss]ame rule[*_\`]*:${rule_ids}[^<[:space:]]"
# As '- api change: shared/openapi.json: "The words of the owner", 2027-01-02.'
api_line="${list_start}[Aa]pi change[*_]*:[^:\"]+:${marks}\"[^\"<[:space:]][^\"]*\""
# The limits of the mode size of r-plan. A unit test compares them.
small_files=3
small_lines=50
normal_files=20
line_break='
'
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

# Prints an OpenAPI file of a commit with V in place of the value of
# info.version, and fails without that value. info stands at the top level,
# and version is its direct child.
without_api_version() {
  git show "$1:$2" | awk '
    function indent(line) { match(line, /^[ \t]*/); return RLENGTH }
    /^[ \t]*$/ || /^[ \t]*#/ || /^(---|[{])[ \t]*$/ { print; next }
    !top_known { top = indent($0); top_known = 1 }
    inside && indent($0) <= top { inside = 0 }
    inside && !child { child = indent($0) }
    inside && indent($0) == child && !found && (/^[ \t]*"version": *"[0-9][0-9A-Za-z.+-]*",?[ \t]*$/ || /^[ \t]*version: *[0-9][0-9A-Za-z.+-]*[ \t]*$/ || /^[ \t]*version: *"[0-9][0-9A-Za-z.+-]*"[ \t]*$/) {
      found = 1; sub(/[0-9][0-9A-Za-z.+-]*/, "V")
    }
    !seen && indent($0) == top && /^[ \t]*("info": *[{]|info:)[ \t]*$/ { inside = seen = 1 }
    { print }
    END { exit !found }'
}

# Says whether a path is an OpenAPI file outside the installed files.
is_api_file() {
  case "$1" in
    .github/* | .claude/*) return 1 ;;
  esac
  case "${1##*/}" in
    *openapi*.json | *openapi*.yaml | *openapi*.yml) ;;
    *) return 1 ;;
  esac
}

# Says whether the change of an OpenAPI file only replaces its version. A
# project raises that number with each release, and the API stays the same.
only_new_version() {
  is_api_file "$1" || return 1
  summary=$(git_plain diff --no-renames --summary "$base" HEAD -- ":(literal)$1") || return 1
  if [ -n "$summary" ]; then return 1; fi
  before=$(without_api_version "$base" "$1") || return 1
  after=$(without_api_version HEAD "$1") || return 1
  [ "$before" = "$after" ]
}

# Keeps the file names of stdin whose change is more than a new version.
without_new_versions() {
  while IFS= read -r file; do
    if [ -n "$file" ] && ! only_new_version "$file"; then printf '%s\n' "$file"; fi
  done
}

# Prints the files that the lines "api change:" of the plan name.
approved_api_files() {
  lines_of_histories Plan "$api_line" | sed -E 's/^[^:]*:([^:]*):.*/\1/; s/[*`,]/ /g' | one_line
}

# Keeps the file names of stdin that wait: the owner answered each changed
# OpenAPI file that the plan names with the words of that answer.
without_approved_apis() {
  approved=$(approved_api_files)
  while IFS= read -r file; do
    if [ -z "$file" ]; then continue; fi
    if is_api_file "$file"; then
      case " $approved " in *" $file "*) continue ;; esac
    fi
    printf '%s\n' "$file"
  done
}

check_files() {
  # SC2086: the variable is a list of paths, so the shell must split it.
  # shellcheck disable=SC2086
  held=$(git_plain diff --no-renames --name-only "$base" HEAD -- $always_held $MERGE_HOLD_FILES)
  held=$(printf '%s\n' "$held" | without_new_versions)
  held=$(printf '%s\n' "$held" | without_approved_apis)
  if [ -n "$held" ]; then
    held=$(printf '%s\n' "$held" | one_line)
    wait_for_owner "the change touches files that wait: $held"
  fi
  # SC2086: the variable is a list of paths, so the shell must split it.
  # shellcheck disable=SC2086
  weaker=$(git_plain diff --no-renames --name-only "$base" HEAD -- $gate_files)
  if [ -n "$weaker" ]; then
    weaker=$(printf '%s\n' "$weaker" | one_line)
    wait_for_owner "the change touches files that say what a gate checks: $weaker"
  fi
  # Git still quotes a name with a tab, a quote, or a line break.
  quoted=$(printf '%s\n' "$changed" | only '^"' | one_line)
  if [ -n "$quoted" ]; then
    wait_for_owner "the check cannot read these file names: $quoted"
  fi
}

# Prints the lines of the makefiles of a commit that match a pattern. A line
# that a backslash continues, and a define block, count as one line.
settings_at() {
  text=$(git grep -hE '' "$1" -- Makefile '*.mk' || true)
  printf '%s\n' "$text" | awk '{
    while (sub(/\\$/, "") && (getline more) > 0) $0 = $0 more
    if (/^[ \t]*((override|export)[ \t]+)?define[ \t]/)
      while ((getline more) > 0) { $0 = $0 " " more; if (more ~ /^[ \t]*endef/) break }
    print
  }' | only "$2"
}

# Prints each entry of the test lists of a commit on its own line, after the
# name of its list.
listed_tests_at() {
  settings_at "$1" "$test_lists" | awk '{
    name = $0; sub(/[ \t]*[:?+]*=.*/, "", name); sub(/^.*[ \t]/, "", name)
    sub(/^[^=]*=/, "")
    for (i = 1; i <= NF; i++) print name, $i
  }'
}

# Prints the scripts of package.json and the sections of pyproject.toml that
# a gate reads. The rest of these files, such as a dependency, may change.
gate_parts_at() {
  git grep -hE "$gate_scripts" "$1" -- '*package.json' || true
  sections=$(git grep -hE '' "$1" -- '*pyproject.toml' || true)
  printf '%s\n' "$sections" | SECTION=$gate_sections awk '/^[[]/ { keep = ($0 ~ ENVIRON["SECTION"]) } keep && NF'
}

check_settings() {
  before=$(settings_at "$base" "$settings")
  after=$(settings_at HEAD "$settings")
  if [ "$before" != "$after" ]; then
    wait_for_owner "the change alters a setting of merge-check in a makefile."
  fi
  before=$(settings_at "$base" "$gate_settings")
  after=$(settings_at HEAD "$gate_settings")
  if [ "$before" != "$after" ]; then
    wait_for_owner "the change alters the command of a gate in a makefile."
  fi
  before=$(gate_parts_at "$base")
  after=$(gate_parts_at HEAD)
  if [ "$before" != "$after" ]; then
    wait_for_owner "the change alters a gate script in package.json or a tool section in pyproject.toml."
  fi
  before=$(listed_tests_at "$base")
  after=$(listed_tests_at HEAD)
  lost=$(printf '%s\n' "$before" | grep -vxF -e "$after" || true)
  if [ -n "$lost" ]; then
    wait_for_owner "the change removes an entry from a list of tests in a makefile."
  fi
}

# Says whether a TypeScript file of HEAD holds only types, so that no line of
# it runs. It reads the code without strings and comments. Outside brackets,
# each statement starts with type, interface, or import type, and nothing
# follows it on its line. What the script does not know counts as code.
only_types() {
  case "$1" in
    *.d.ts) return 0 ;;
    *.ts | *.tsx) ;;
    *) return 1 ;;
  esac
  text=$(git show "HEAD:$1") || return 1
  printf '%s\n' "$text" | awk '
    function code() { failed = 1; exit }
    {
      line = ""; quote = ""
      for (i = 1; i <= length($0); i++) {
        c = substr($0, i, 1); two = substr($0, i, 2)
        if (comment) { if (two == "*/") { comment = 0; i++ }; continue }
        if (quote != "") { if (c == "\\") i++; else if (c == quote) quote = ""; continue }
        if (two == "//") break
        if (two == "/*") { comment = 1; i++; continue }
        if (index("\"\047`", c)) { quote = c; c = "S" }
        line = line c
      }
      if (quote != "") code()
      gsub(/=>/, "S", line); sub(/^[ \t]+/, "", line); sub(/[ \t]+$/, "", line)
      if (line == "") next
      if (depth == 0 && line !~ /^[|&]/ && !open_end) {
        if (line !~ /^((export )?(declare )?(type|interface) [A-Za-z_$]|(import|export) type [A-Za-z_$*{])/) code()
        interface = (line ~ /^(export )?(declare )?interface /)
      } else if (depth == 0 && interface) code()
      for (i = 1; i <= length(line); i++) {
        c = substr(line, i, 1)
        if (index("{[(<", c)) depth++
        if (index("}])>", c)) { depth--; if (interface && c == "}" && depth == 0 && i < length(line)) code() }
        if (c == ";" && depth == 0 && i < length(line)) code()
      }
      open_end = (line ~ /[=|&]$/)
    }
    END { exit failed || comment || depth != 0 }'
}

# Says whether a new line of a test file names a shell script. Only a project
# with no kcov report needs that, because kcov measures a script itself.
tested_script() {
  case "$1" in
    *.sh | *.bash) ;;
    *) return 1 ;;
  esac
  if [ -d build/coverage/kcov ]; then return 1; fi
  lines=$(test_lines + | without '^[[:space:]]*(#|//)')
  name=$(printf '%s\n' "${1##*/}" | sed 's/[][\.*^$+?(){}|]/\\&/g')
  printf '%s\n' "$lines" | grep -qE "(^|[^A-Za-z0-9_.-])$name([^A-Za-z0-9_.-]|$)"
}

# Keeps the new source files of stdin that a coverage report should name.
without_unmeasurable() {
  while IFS= read -r file; do
    if [ -n "$file" ] && ! only_types "$file" && ! tested_script "$file"; then printf '%s\n' "$file"; fi
  done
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
  excluded=
  for pattern in $MERGE_UNMEASURED_FILES; do excluded="$excluded :(exclude)$pattern"; done
  # SC2086: the variable is a list of paths, so the shell must split it.
  # shellcheck disable=SC2086
  new=$(git_plain diff -M --diff-filter=A --name-only "$base" HEAD -- . $excluded)
  unmeasured=$(printf '%s\n' "$new" | only "$source_path" | without "$test_path" | while IFS= read -r file; do
    case "$report" in *"$file"*) ;; *) printf '%s\n' "$file" ;; esac
  done | without_unmeasurable | one_line)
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

# Prints the history texts that the branch closed as COMMIT^:FILE, the newest
# first. COMMIT is the close. A file that the base has too belongs to another
# task.
closed_history() {
  old=$(git_plain ls-tree -r --name-only "$base" -- docs/history/)
  own=$(git_plain log --no-renames --diff-filter=D --name-only --format='@%H' "$base..HEAD" -- docs/history/)
  printf '%s\n' "$own" | OLD=$old awk '
    BEGIN { n = split(ENVIRON["OLD"], names, "\n"); for (i = 1; i <= n; i++) other[names[i]] = 1 }
    /^@/ { close_commit = substr($0, 2); next }
    NF && !($0 in other) { print close_commit "^:" $0 }'
}

# Prints the newest history texts of the branch as REVISION:FILE: each file
# that is still open, or else the file that the last close deleted. An older
# text does not count, because a point that was missing first can be built
# later.
last_history() {
  open=$(git_plain diff --no-renames --diff-filter=A --name-only "$base" HEAD -- docs/history/)
  if [ -n "$open" ]; then
    printf '%s\n' "$open" | sed 's/^/HEAD:/'
    return 0
  fi
  closed=$(closed_history)
  printf '%s\n' "$closed" | head -n 1
}

# Prints one section of a history text on stdin.
section() {
  awk -v heading="## $1" '/^## / { keep = ($0 == heading) } keep'
}

# Prints the text of the first line "- NAME: text" of stdin.
line_named() {
  sed -nE "s/^[[:space:]]*([-*+]|[0-9]+[.)])?[[:space:]]*[*_\`]*$1[*_\`]*:[*_\`[:space:]]*([^*_\`[:space:]].*)/\2/p" | head -n 1
}

# Counts the files and the lines that a task changed outside docs/. $1 is its
# history text. The task ends at its close, and the newest one at HEAD. It
# starts at the close before it. Without one, or after a merge of the default
# branch, it starts where the branch starts, so it can only count too much.
task_size() {
  commit=${1%%[:^]*}
  end=$commit
  if [ "$commit" = "$newest_commit" ]; then end=HEAD; fi
  closed=$(closed_history)
  start=$(printf '%s\n' "$closed" | awk -v commit="$commit" '
    BEGIN { seen = (commit == "HEAD") }
    index($0, commit) == 1 { seen = 1; next }
    seen { sub(/\^:.*/, ""); print; exit }')
  if [ -z "$start" ] || ! git merge-base --is-ancestor "$base" "$start"; then
    start=$(git merge-base "$base" "$end")
  fi
  counts=$(git_plain diff -M --numstat "$start" "$end" -- . ':!docs/')
  printf '%s\n' "$counts" | awk 'NF { files++; lines += $1 + $2 } END { print files + 0, lines + 0 }'
}

# Compares the finished task with the size in its plan.
check_size() {
  counts=$(task_size "$2")
  files=${counts% *}
  lines=${counts#* }
  case "$1" in
    small*) if [ "$files" -le "$small_files" ] && [ "$lines" -le "$small_lines" ]; then return 0; fi ;;
    normal*) if [ "$files" -le "$normal_files" ]; then return 0; fi ;;
    *) return 0 ;;
  esac
  wait_for_owner "the plan says ${1%%[!a-z]*}, but the change has $files files and $lines lines outside docs/: ${2#*:}"
}

# Reads the lines that r-plan writes into the Plan section.
check_plan_section() {
  text=$(git show "$1")
  plan=$(printf '%s\n' "$text" | section Plan)
  size=$(printf '%s\n' "$plan" | line_named '[Ss]ize' | tr '[:upper:]' '[:lower:]')
  boundary=$(printf '%s\n' "$plan" | line_named '[Bb]oundary')
  review=$(printf '%s\n' "$plan" | line_named '[Pp]lan review')
  case "${size%%[!a-z]*}" in
    small | normal | large) ;;
    *)
      wait_for_owner "the Plan section has no line 'size:' with small, normal, or large: ${1#*:}"
      return 0
      ;;
  esac
  case "$size" in
    small*) ;;
    *) if [ -z "$boundary" ]; then wait_for_owner "the Plan section has no line 'boundary:': ${1#*:}"; fi ;;
  esac
  case "$size" in
    large*) if [ -z "$review" ]; then wait_for_owner "the plan is large and has no line 'plan review:': ${1#*:}"; fi ;;
  esac
  check_size "$size" "$1"
}

check_regression() {
  regression=
  for source in $newest; do
    text=$(git show "$source")
    regression=$regression$(printf '%s\n' "$text" | section Review | only "$regression_line")
  done
  if [ -z "$regression" ]; then
    wait_for_owner "the Review section has no line 'regression:'. It is a line of its own, as '- regression: none, this change fixes no fault.'"
  fi
}

check_plan() {
  points=
  for source in $newest; do
    text=$(git show "$source")
    points=$points$(printf '%s\n' "$text" | section Review | only "$plan_line")$line_break
  done
  points=$(printf '%s\n' "$points" | only .)
  if [ -z "$points" ]; then
    wait_for_owner "the Review section has no line 'plan:'."
    return 0
  fi
  unproven=$(printf '%s\n' "$points" | without "${plan_line}[*_[:space:]]*proven[*_]*:[*_[:space:]]*[^*_[:space:]]" | one_line)
  if [ -n "$unproven" ]; then
    wait_for_owner "a point of the plan is not proven: $unproven (a proven point has the form '- plan: proven: <point>, <evidence>.')"
  fi
}

# Prints each new roadmap row of the kind defect that is not low. A row is low
# only when its frontmatter is complete and has the one line "severity: low",
# so a row that the script cannot read is not low.
open_defects() {
  rows=$(git_plain diff --no-renames --diff-filter=A --unified=0 "$base" HEAD -- docs/roadmap/)
  printf '%s\n' "$rows" | awk '
    function finish() {
      if (defect && !(marks > 1 && severities == 1 && low)) print file
      defect = low = marks = severities = line = 0
    }
    /^diff --git / { finish(); file = $0; next }
    /^\+\+\+ / && !line { next }
    /^\+/ { line++ }
    /^\+[ \t]*kind:[ \t]*["\047]?defect/ { defect = 1 }
    /^\+---$/ && (line == 1 || marks == 1) { marks++; next }
    marks == 1 && /^\+[ \t]*severity:/ { severities++; if (/^\+severity: low$/) low = 1 }
    END { finish() }'
}

# The history file is deleted when the task closes, so the check reads its
# text from the commits of the branch.
check_review() {
  newest=$(last_history)
  if [ -z "$newest" ]; then
    wait_for_owner "the branch has no history file, so no plan."
  else
    newest_commit=${newest%%[:^]*}
    all=$(printf '%s\n' "$newest" | only '^HEAD:'; closed_history)
    for source in $all; do check_plan_section "$source"; done
    check_regression
    check_plan
  fi
  defects=$(open_defects)
  # Without docs/adr/, a planned requirement row replaces a roadmap row.
  if [ ! -d docs/adr ]; then
    rows=$(git diff --unified=0 "$base" HEAD -- docs/requirements/)
    defects=$defects$(printf '%s\n' "$rows" | only '^\+.*\| planned \|')
  fi
  if [ -n "$defects" ]; then
    wait_for_owner "the branch adds open work: a roadmap row of the kind defect without 'severity: low', or a planned requirement row."
  fi
}

# Prints the lines that match a pattern in one section of each history text of
# the branch. make links can have written an id as a link.
lines_of_histories() {
  sources=$(last_history | only '^HEAD:'; closed_history)
  for source in $sources; do
    text=$(git show "$source")
    printf '%s\n' "$text" | section "$1" | sed -E 's/\[([^][]*)\]\([^()]*\)/\1/g' | only "$2"
  done
}

# Prints the rule ids of these lines.
ids_of_lines() {
  lines_of_histories "$1" "$2" | awk -F ':' '{ gsub(/[*_`,]/, " ", $2); print $2 }' | one_line
}

# A rule in force that goes, or whose text loses a sentence, waits for the
# answer of the owner. The answer can also name the ADR that supersedes it.
# The line "same rule:" covers only a changed text.
check_rules() {
  if [ -z "$RULE_CHANGES" ]; then return 0; fi
  held=$(sh "$RULE_CHANGES" "$base" held)
  if [ -z "$held" ]; then return 0; fi
  approved=$(ids_of_lines Plan "$approved_line")
  same=$(ids_of_lines Review "$same_line")
  unanswered=$(printf '%s\n' "$held" | APPROVED=$approved SAME=$same awk -F '\t' '
    function has(list, id) { return index(" " ENVIRON[list] " ", " " id " ") > 0 }
    {
      ok = has("APPROVED", $2) || ($1 == "text" && has("SAME", $2))
      n = split($3, successors, " ")
      for (i = 1; i <= n; i++) if (has("APPROVED", successors[i])) ok = 1
      if (!ok) print $2 ($1 == "gone" ? " (no longer in force)" : "")
    }' | paste -sd ',' - | sed 's/,/, /g')
  if [ -n "$unanswered" ]; then
    wait_for_owner "the branch changes rules in force, and the Plan section holds no answer of the owner about them: $unanswered. make rule-changes prints the old and the new text. An answer is a line '- rule change: <ids>: \"<the words of the owner>\", <date>.'"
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
check_rules
if [ "$waits" -eq 0 ]; then
  printf '%s\n' "merge-check: nothing waits for the owner."
fi
exit "$waits"
