#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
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

ASKPASS="/tmp/ihv_gitlab_askpass.sh"
cleanup() { rm -f "$ASKPASS"; }
trap cleanup EXIT

cat >"$ASKPASS" <<SH
#!/bin/sh
case "\$1" in
  Username*) echo "${GITLAB_USER}";;
  Password*) echo "${GITLAB_TOKEN}";;
  *) echo "";;
esac
SH
chmod 700 "$ASKPASS"

echo "Remote: $REMOTE_URL"
echo "GitLab user: $GITLAB_USER"

# Force-disable any credential helper so the PAT is used (avoids macOS keychain stale creds)
GIT_TERMINAL_PROMPT=0 \
GIT_ASKPASS="$ASKPASS" \
git -c credential.helper= -c core.askpass="$ASKPASS" ls-remote --heads gitlab >/dev/null

if [[ "$VERIFY_ONLY" == "1" ]]; then
  echo "Verified GitLab access for $GITLAB_USER at $REMOTE_URL"
  exit 0
fi

GIT_TERMINAL_PROMPT=0 \
GIT_ASKPASS="$ASKPASS" \
git -c credential.helper= -c core.askpass="$ASKPASS" push gitlab "$BRANCH"

echo "Pushed $BRANCH to $REMOTE_URL"
