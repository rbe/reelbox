#!/bin/sh
# Runs a command with the home of the container test: with_test_home.sh HOME COMMAND
# The home holds two jars with made-up values. The environment of the caller is
# left out, so no folder, jar, or setting of the owner reaches the test.
set -eu

home=$1
shift
data=$home/.local/share/reelbox
umask 077
mkdir -p "$data/instagram" "$data/youtube" "$home/downloads" "$home/.config/reelbox"
# With this file, ./reelbox does not read the .env of the checkout.
: > "$home/.config/reelbox/env"

{
  printf '# Netscape HTTP Cookie File\n'
  for name in sessionid csrftoken ds_user_id; do
    printf '.instagram.com\tTRUE\t/\tTRUE\t0\t%s\tNOT-A-LOGIN\n' "$name"
  done
} > "$data/instagram/cookies.txt"
{
  printf '# Netscape HTTP Cookie File\n'
  for name in LOGIN_INFO SAPISID; do
    printf '.youtube.com\tTRUE\t/\tTRUE\t0\t%s\tNOT-A-LOGIN\n' "$name"
  done
} > "$data/youtube/cookies.txt"

exec env -i PATH="$PATH" HOME="$home" DOWNLOADS="$home/downloads" "$@"
