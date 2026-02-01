#!/usr/bin/env bash
set -euo pipefail

# Wrapper to submit the server-side scene runner job.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${here}/submit_scene.sh" --server "$@"
