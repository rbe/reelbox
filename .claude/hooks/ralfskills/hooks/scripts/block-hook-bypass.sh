#!/bin/sh
# PreToolUse hook for Bash: refuse a Git command that skips the git hooks.
# The rule is R-127 of rbe/ralfskills.
#
# The pre-push hook refuses a push of content that make gates did not
# check. `git push --no-verify`, `git commit --no-verify`, and a changed
# core.hooksPath skip it. The owner may still use them in an own terminal.
# An agent runs make gates instead.

. "$(dirname "$0")/git-command.sh"

checks='
function names_hooks_path(word) {
  return tolower(word) ~ /(^|[=\047])core\.hookspath([=\047]|$)/
}

function check_variable(word) {
  if (word ~ /^GIT_CONFIG_/ && names_hooks_path(word)) found = 1
}

function check_setting(word) {
  if (names_hooks_path(word)) found = 1
}

function check_subcommand(list, count, i, name) {
  if (name == "config") check_git_config(list, count, i)
  if (name == "push" || name == "commit") check_git_options(list, count, i, name)
}

# Reading or removing the setting restores the hooks, so both pass.
function check_git_config(list, count, i,    key) {
  for (; i <= count; i++) {
    if (list[i] ~ /^(get|unset|--get|--get-all|--unset|--unset-all)$/) return
    if (redirection_end(list, i)) { i = redirection_end(list, i); continue }
    if (key) found = 1
    if (tolower(list[i]) == "core.hookspath") key = 1
  }
}

# The value of an option, such as a commit message, is no option. Git
# takes a short form of --no-verify. -n skips the hooks of a commit only.
function check_git_options(list, count, i, name) {
  for (; i <= count && list[i] != "--"; i++) {
    if (length(list[i]) > 5 && index("--no-verify", list[i]) == 1) found = 1
    if (name == "commit") {
      if (list[i] ~ /^-[aeiopqsvz]*n/) found = 1
      if (list[i] ~ /^(-[aeiopqsvz]*[mFCct]|--(message|file|author|date|template|trailer|fixup|squash|cleanup|reuse-message|reedit-message|pathspec-from-file))$/) i++
    } else if (list[i] ~ /^(-o|--push-option|--repo|--receive-pack|--exec)$/) i++
  }
}
'

refuse_git_command "$checks" 'This command skips the git hooks. The pre-push hook refuses a push of content that make gates did not check. Run make gates, then commit exactly the checked content and push. Rule R-127 of rbe/ralfskills.'
