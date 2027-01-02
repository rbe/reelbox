#!/bin/sh
# Starts the login service for make run, and prints the folder that the app mounts.
# It prints nothing when the app runs without a sign-in: the image is missing, or
# the app is on a port that the service does not know (docs/adr/ADR-2026-12-23-8ka.md).
# The sign-in link goes to stderr, because make reads stdout.
#
# Use: sh scripts/login-service.sh APP PORT KNOWN_PORT. LOGIN_IMAGE and
# LOGIN_STATE_DIR are in the environment.
set -eu

app=$1
port=$2
known_port=$3

# podman answers 1 for a missing image, and another status when it cannot look.
is_wanted() {
  [ "$port" = "$known_port" ] || return 1
  podman image exists "$LOGIN_IMAGE" && return 0
  status=$?
  [ "$status" -eq 1 ] && return 1
  exit "$status"
}

runs_newest_image() {
  running=$(podman container inspect -f '{{.State.Status}} {{.Image}}' orgme-login 2>/dev/null) || return 1
  [ "$running" = "running $(podman image inspect -f '{{.Id}}' "$LOGIN_IMAGE")" ]
}

start_service() {
  podman run -d --quiet --replace --name orgme-login -p 127.0.0.1:8453:8443 \
    -v "$LOGIN_STATE_DIR:/state:z" "$LOGIN_IMAGE" >/dev/null
}

print_sign_in_link() {
  podman run --rm --quiet -v "$LOGIN_STATE_DIR:/state:z" "$LOGIN_IMAGE" sign-in --to "$app" >&2
}

is_wanted || exit 0
mkdir -p "$LOGIN_STATE_DIR/clients/$app"
chmod 700 "$LOGIN_STATE_DIR"
runs_newest_image || start_service
print_sign_in_link
printf '%s\n' "$LOGIN_STATE_DIR/clients/$app"
