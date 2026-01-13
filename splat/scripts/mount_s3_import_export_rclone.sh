#!/usr/bin/env bash
set -euo pipefail

# Mount Nautilus Ceph S3 prefixes to local directories using rclone.
#
# This is the recommended local-mount approach on macOS (Homebrew no longer ships `s3fs`).
# It mounts *two* prefixes:
#   - import: `s3://$S3_BUCKET/$S3_PREFIX_IN`
#   - export: `s3://$S3_BUCKET/$S3_PREFIX_OUT`
#
# Required env vars:
#   S3_BUCKET
#   AWS_ACCESS_KEY_ID
#   AWS_SECRET_ACCESS_KEY
#   S3_PREFIX_OUT
#   S3_PREFIX_IN            (required unless you mount the whole bucket)
#
# Optional env vars:
#   S3_ENDPOINT_URL         (default: https://s3-west.nrp-nautilus.io)
#   MOUNT_ROOT              (default: <repo>/s3-mount)
#   MOUNT_IMPORT            (default: $MOUNT_ROOT/import)
#   MOUNT_EXPORT            (default: $MOUNT_ROOT/export)
#   IMPORT_READONLY         (default: 1)
#   RCLONE_IMPORT_OPTS      (extra flags appended to import mount)
#   RCLONE_EXPORT_OPTS      (extra flags appended to export mount)
#
# Prerequisites:
#   - macOS: use the official rclone binary for `rclone mount` (Homebrew builds may not
#     include mount support): https://rclone.org/downloads/
#   - FUSE (macOS): `brew install --cask macfuse` (reboot may be required)
#   - Linux: rclone from your package manager is usually fine
#
# Usage:
#   export S3_BUCKET=ihv-splat-ordingj-xxxx
#   export S3_PREFIX_IN=BLOCKS/H4/2026-1-7/mini/images/
#   export S3_PREFIX_OUT=BLOCKS/H4/2026-1-7/mini/splat/${RUN_ID}/
#   export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io
#   export AWS_ACCESS_KEY_ID='...'
#   export AWS_SECRET_ACCESS_KEY='...'
#   export RCLONE_BIN="$HOME/bin/rclone-official"   # if you installed the official binary here
#   ./splat/scripts/mount_s3_import_export_rclone.sh
#
# Unmount:
#   ./splat/scripts/unmount_rclone_local.sh <mount-path>

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

require() {
  local name="$1"
  if [[ -z "${!name:-}" ]]; then
    echo "Missing required env var: ${name}" >&2
    exit 2
  fi
}

: "${RCLONE_BIN:=rclone}"

if ! command -v "${RCLONE_BIN}" >/dev/null 2>&1; then
  echo "ERROR: rclone not found: ${RCLONE_BIN}" >&2
  echo "Install it first: brew install rclone" >&2
  exit 2
fi

require S3_BUCKET
require AWS_ACCESS_KEY_ID
require AWS_SECRET_ACCESS_KEY
require S3_PREFIX_OUT

: "${S3_ENDPOINT_URL:=https://s3-west.nrp-nautilus.io}"
: "${MOUNT_ROOT:=${root}/s3-mount}"
: "${MOUNT_IMPORT:=${MOUNT_ROOT}/import}"
: "${MOUNT_EXPORT:=${MOUNT_ROOT}/export}"
: "${IMPORT_READONLY:=1}"
: "${RCLONE_DAEMON:=1}"
: "${RCLONE_LOG_LEVEL:=INFO}"

mkdir -p "${MOUNT_IMPORT}" "${MOUNT_EXPORT}"

# Normalize prefixes (strip leading slash)
_prefix_in="${S3_PREFIX_IN:-}"
_prefix_out="${S3_PREFIX_OUT}"
_prefix_in="${_prefix_in#/}"
_prefix_out="${_prefix_out#/}"

if [[ -z "${_prefix_in}" ]]; then
  echo "ERROR: S3_PREFIX_IN is empty. For multi-source input, mount the bucket root instead," >&2
  echo "or set S3_PREFIX_IN to a single prefix. Example:" >&2
  echo "  export S3_PREFIX_IN=BLOCKS/H4/2026-1-7/mini/images/" >&2
  exit 2
fi

# Write an rclone config file so credentials are not exposed in process args.
#
# NOTE: This file contains credentials. It is created with 0600 permissions.
# If you prefer not to persist credentials locally, set RCLONE_DAEMON=0 so mounts run
# in the foreground, and delete the config afterward.
rclone_config="${MOUNT_ROOT}/.rclone.conf"
mkdir -p "${MOUNT_ROOT}"

cat >"${rclone_config}" <<EOF
[nautilus]
type = s3
provider = Ceph
env_auth = false
access_key_id = ${AWS_ACCESS_KEY_ID}
secret_access_key = ${AWS_SECRET_ACCESS_KEY}
endpoint = ${S3_ENDPOINT_URL}
force_path_style = true
acl = private
EOF
chmod 600 "${rclone_config}"

common_mount_flags=(
  --dir-cache-time 1m
  --poll-interval 0
  --log-level "${RCLONE_LOG_LEVEL}"
)

import_cache_flags=(--vfs-cache-mode full)
export_cache_flags=(--vfs-cache-mode writes)

if [[ "${IMPORT_READONLY}" == "1" ]]; then
  import_ro_flags=(--read-only)
else
  import_ro_flags=()
fi

src_import="nautilus:${S3_BUCKET%/}/${_prefix_in%/}"
src_export="nautilus:${S3_BUCKET%/}/${_prefix_out%/}"

echo "Mounting import prefix:" >&2
echo "  ${src_import}" >&2
echo "  -> ${MOUNT_IMPORT}" >&2

daemon_flags=()
if [[ "${RCLONE_DAEMON}" == "1" ]]; then
  daemon_flags=(--daemon)
fi

# --daemon is supported on macOS/Linux and avoids blocking the terminal.
# shellcheck disable=SC2206
mount_import_cmd=(
  "${RCLONE_BIN}" mount "${src_import}" "${MOUNT_IMPORT}"
  --config "${rclone_config}"
  "${common_mount_flags[@]}"
  "${import_cache_flags[@]}"
  "${import_ro_flags[@]}"
)

if [[ -n "${RCLONE_IMPORT_OPTS:-}" ]]; then
  # shellcheck disable=SC2206
  mount_import_cmd+=( ${RCLONE_IMPORT_OPTS} )
fi

mount_import_cmd+=( "${daemon_flags[@]}" )

tmp_err_import="$(mktemp)"
if ! "${mount_import_cmd[@]}" 2>"${tmp_err_import}"; then
  if grep -q "not supported on MacOS when rclone is installed via Homebrew" "${tmp_err_import}"; then
    echo "ERROR: This rclone build cannot mount on macOS (Homebrew build limitation)." >&2
    echo "Install the official rclone binary from https://rclone.org/downloads/ and rerun." >&2
    echo "Tip: set RCLONE_BIN=/path/to/official/rclone to use a non-default binary." >&2
  fi
  cat "${tmp_err_import}" >&2
  rm -f "${tmp_err_import}"
  exit 1
fi
rm -f "${tmp_err_import}"

echo "Mounting export prefix:" >&2
echo "  ${src_export}" >&2
echo "  -> ${MOUNT_EXPORT}" >&2

# shellcheck disable=SC2206
mount_export_cmd=(
  "${RCLONE_BIN}" mount "${src_export}" "${MOUNT_EXPORT}"
  --config "${rclone_config}"
  "${common_mount_flags[@]}"
  "${export_cache_flags[@]}"
)

if [[ -n "${RCLONE_EXPORT_OPTS:-}" ]]; then
  # shellcheck disable=SC2206
  mount_export_cmd+=( ${RCLONE_EXPORT_OPTS} )
fi

mount_export_cmd+=( "${daemon_flags[@]}" )

tmp_err_export="$(mktemp)"
if ! "${mount_export_cmd[@]}" 2>"${tmp_err_export}"; then
  if grep -q "not supported on MacOS when rclone is installed via Homebrew" "${tmp_err_export}"; then
    echo "ERROR: This rclone build cannot mount on macOS (Homebrew build limitation)." >&2
    echo "Install the official rclone binary from https://rclone.org/downloads/ and rerun." >&2
    echo "Tip: set RCLONE_BIN=/path/to/official/rclone to use a non-default binary." >&2
  fi
  cat "${tmp_err_export}" >&2
  rm -f "${tmp_err_export}"
  exit 1
fi
rm -f "${tmp_err_export}"

echo "" >&2
echo "✓ Mounted." >&2
echo "Import mounted at: ${MOUNT_IMPORT}" >&2
echo "Export mounted at: ${MOUNT_EXPORT}" >&2
