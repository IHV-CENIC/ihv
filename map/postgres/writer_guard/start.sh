#!/bin/sh
# Wrap the image entrypoint. A held process needs an explicit restart to resume.
set -eu
# shellcheck source=common.sh
. "$(dirname "$0")/common.sh"
rm -f "$held_path"
if writer_is_fenced; then
  : > "$held_path"
  echo 'PostgreSQL startup is held by the persistent writer fence.' >&2
  child_pid=
  trap 'if [ -n "$child_pid" ]; then kill "$child_pid" 2>/dev/null || :; fi; exit 0' TERM INT
  while :; do
    sleep 3600 &
    child_pid=$!
    wait "$child_pid" || :
  done
fi
exec docker-entrypoint.sh "$@"
