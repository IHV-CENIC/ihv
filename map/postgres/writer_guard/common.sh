#!/bin/sh
# Shared local state for startup and Kubernetes probes.
: "${IHV_WRITER_FENCE_PATH:?Set the persistent writer fence path}"
case "$IHV_WRITER_FENCE_PATH" in
  /*) ;;
  *) echo 'The writer fence path must be absolute.' >&2; exit 1 ;;
esac
fence_parent=$(dirname "$IHV_WRITER_FENCE_PATH")
if [ ! -d "$fence_parent" ] || [ ! -r "$fence_parent" ] || [ ! -x "$fence_parent" ]; then
  echo 'The writer fence directory is unavailable.' >&2
  exit 1
fi
held_path="${TMPDIR:-/tmp}/ihv-postgres-writer-held"
writer_is_fenced() {
  [ -e "$IHV_WRITER_FENCE_PATH" ] || [ -L "$IHV_WRITER_FENCE_PATH" ] ||
    [ -e "$held_path" ] || [ -L "$held_path" ]
}
