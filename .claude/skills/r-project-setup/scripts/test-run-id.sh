#!/bin/sh
# Prints the id of a test run: the tree id of the working tree and the sum of
# the command on stdin. It leaves out the files that Git ignores.
# COVERED_RUN and COVERED_ONCE of contract.mk read it. Outside a git work
# tree, each id is another one, so the tests always run.
set -eu
tree=$(sh "$(dirname "$0")/tree-hash.sh" 2>/dev/null) || tree="no-tree-$$-$(date +%s)"
sum=$(cksum)
printf '%s %s\n' "$tree" "$sum"
