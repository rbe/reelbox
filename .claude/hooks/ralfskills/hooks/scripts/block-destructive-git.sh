#!/bin/sh
# PreToolUse hook for Bash: refuse a Git command that destroys work. The rule
# is R-124 of rbe/ralfskills.
#
# `git reset --hard` and `git clean -f` delete changes that no commit holds.
# `git push --force` and `git push origin +main` can delete commits of the
# remote. The owner may still use them in an own terminal. A dry run passes,
# and so does `git push --force-with-lease`, which stops when the remote has a
# commit that the last fetch did not see.

. "$(dirname "$0")/git-command.sh"

checks='
function check_variable(word) {}

# With this setting, git clean deletes files without -f.
function check_setting(word) {
  if (tolower(word) ~ /^clean\.requireforce=(false|no|off|0)?$/) unasked_clean = 1
}

function check_subcommand(list, count, i, name) {
  if (name == "reset") check_reset(list, count, i)
  if (name == "clean") check_clean(list, count, i)
  if (name == "push") check_push(list, count, i)
}

# Git takes a short form of --hard.
function check_reset(list, count, i) {
  for (; i <= count && list[i] != "--"; i++) {
    if (length(list[i]) > 2 && index("--hard", list[i]) == 1) found = 1
  }
}

# The value of -e is a pattern and no option.
function check_clean(list, count, i,    force, dry_run) {
  force = unasked_clean
  for (; i <= count && list[i] != "--"; i++) {
    if (list[i] ~ /^(-[dfinqxX]*f|--f)/) force = 1
    if (list[i] ~ /^(-[dfinqxX]*n|--d)/) dry_run = 1
    if (list[i] ~ /^(-[dfinqxX]*e|--exclude)$/) i++
  }
  if (force && !dry_run) found = 1
}

# A plus sign before a refspec forces the push of that branch. --mirror forces
# the push of every branch.
function check_push(list, count, i,    force, dry_run) {
  for (; i <= count; i++) {
    if (list[i] ~ /^(-[46dfnquv]*f|--force$|--mirror$|[+])/) force = 1
    if (list[i] ~ /^(-[46dfnquv]*n|--dry-run$)/) dry_run = 1
    if (list[i] ~ /^(-[46dfnquv]*o|--push-option|--repo|--receive-pack|--exec)$/) i++
  }
  if (force && !dry_run) found = 1
}
'

refuse_git_command "$checks" 'This command can destroy work: git reset --hard and git clean -f delete changes that no commit holds, and a forced push can delete commits of the remote. To move a branch, use git reset --keep, which stops before it loses a change. To replace commits that you pushed, use git push --force-with-lease. If only the refused command helps, ask the owner to run it. Rule R-124 of rbe/ralfskills.'
