#!/usr/bin/env bash
set -euo pipefail

# Push this repository to the NRP GitLab project over HTTPS using repo-local PAT settings.
#
# Usage:
#   VERIFY_ONLY=1 bash dev/scripts/gitlab_push_https.sh
#   BRANCH=<branch> bash dev/scripts/gitlab_push_https.sh
#
# Required values loaded from ENV_FILE (default: .env):
#   GITLAB_URL
#   GITLAB_USER
#   GITLAB_TOKEN
#
# Optional env vars:
#   ENV_FILE     Override the repo-local env file path.
#   PROJECT_NAME Override the GitLab project name segment.
#   BRANCH       Select the local branch for the push or dry run.
#   VERIFY_ONLY  Run a Git push dry run when set to 1.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

ENV_FILE="${ENV_FILE:-.env}"
PROJECT_NAME="${PROJECT_NAME:-ihv}"
BRANCH="${BRANCH:-main}"
VERIFY_ONLY="${VERIFY_ONLY:-0}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE" >&2
  exit 1
fi

parse_env() {
  local key="$1"
  # supports: KEY=value  and KEY = value
  local val
  val=$(sed -nE "s/^[[:space:]]*${key}[[:space:]]*=[[:space:]]*(.+)[[:space:]]*$/\\1/p" "$ENV_FILE" | head -n1 || true)
  # strip surrounding single/double quotes if present
  val=$(printf '%s' "$val" | sed -E "s/^[\"'](.*)[\"']$/\\1/" || true)
  printf '%s' "$val"
}

GITLAB_TOKEN="$(parse_env GITLAB_TOKEN)"
GITLAB_URL="$(parse_env GITLAB_URL)"
GITLAB_USER="$(parse_env GITLAB_USER)"

if [[ -z "$GITLAB_TOKEN" || -z "$GITLAB_URL" || -z "$GITLAB_USER" ]]; then
  echo "Missing one of: GITLAB_TOKEN, GITLAB_URL, GITLAB_USER in $ENV_FILE" >&2
  exit 1
fi

REMOTE_URL="${GITLAB_URL%/}/${GITLAB_USER}/${PROJECT_NAME}.git"
git remote get-url gitlab >/dev/null 2>&1 || git remote add gitlab "$REMOTE_URL"
git remote set-url gitlab "$REMOTE_URL"

ASKPASS_DIR="$(mktemp -d "${TMPDIR:-/tmp}/ihv-gitlab-askpass.XXXXXX")"
ASKPASS="$ASKPASS_DIR/askpass"
cleanup() {
  rm -f -- "$ASKPASS"
  rmdir -- "$ASKPASS_DIR"
}
trap cleanup EXIT

# Pass credentials to askpass through Git's environment.
cat >"$ASKPASS" <<'SH'
#!/bin/sh
case "$1" in
  Username*) printf '%s\n' "$GITLAB_ASKPASS_USER";;
  Password*) printf '%s\n' "$GITLAB_ASKPASS_TOKEN";;
  *) exit 1;;
esac
SH
chmod 700 "$ASKPASS"

push_gitlab() {
  GIT_TERMINAL_PROMPT=0 \
  GIT_ASKPASS="$ASKPASS" \
  GITLAB_ASKPASS_USER="$GITLAB_USER" \
  GITLAB_ASKPASS_TOKEN="$GITLAB_TOKEN" \
  git -c credential.helper= -c core.askpass="$ASKPASS" push "$@" gitlab "$BRANCH"
}

echo "Remote: $REMOTE_URL"
echo "GitLab user: $GITLAB_USER"

if [[ "$VERIFY_ONLY" == "1" ]]; then
  push_gitlab --dry-run --no-verify
  echo "GitLab push dry run passed for $BRANCH at $REMOTE_URL"
  exit 0
fi

push_gitlab
echo "Pushed $BRANCH to $REMOTE_URL"
