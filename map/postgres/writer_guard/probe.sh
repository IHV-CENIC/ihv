#!/bin/sh
# A fenced writer is unready but live, so Kubernetes does not restart it.
set -eu
# shellcheck source=common.sh
. "$(dirname "$0")/common.sh"
case "${1:-}" in
  readiness)
    if writer_is_fenced; then exit 1; fi
    ;;
  liveness)
    if writer_is_fenced; then exit 0; fi
    ;;
  *) echo 'Specify readiness or liveness.' >&2; exit 2 ;;
esac
exec pg_isready -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"
