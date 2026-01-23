#!/usr/bin/env bash
set -euo pipefail

# Mount an entire Nautilus Ceph S3 bucket as a local directory using rclone.
#
# This is useful when you want to traverse multiple prefixes (e.g. BLOCKS/, exports/, etc)
# rather than mounting a single import/export prefix.
#
# Required env vars:
#   S3_BUCKET
#   AWS_ACCESS_KEY_ID
#   AWS_SECRET_ACCESS_KEY
#
# Optional env vars:
#   S3_ENDPOINT_URL   (default: https://s3-west.nrp-nautilus.io)
#   MOUNT_POINT       (default: <repo>/s3-mount/bucket)
#   RCLONE_BIN        (default: rclone)
#   RCLONE_DAEMON     (default: 1)
#   RCLONE_LOG_LEVEL  (default: INFO)
#
# macOS notes:
# - `rclone mount` may not work with the Homebrew rclone build.
# - Install the official binary from https://rclone.org/downloads/ and set:
#     export RCLONE_BIN=$HOME/bin/rclone-official
# - Requires macFUSE: `brew install --cask macfuse` (reboot may be required)

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

require() {
	local name="$1"
	if [[ -z "${!name:-}" ]]; then
		echo "Missing required env var: ${name}" >&2
		exit 2
	fi
}

: "${RCLONE_BIN:=}"
if [[ -z "${RCLONE_BIN}" ]]; then
	if [[ -x "${HOME}/bin/rclone-official" ]]; then
		RCLONE_BIN="${HOME}/bin/rclone-official"
	elif [[ -x "/usr/local/bin/rclone" ]]; then
		RCLONE_BIN="/usr/local/bin/rclone"
	elif [[ -x "/opt/homebrew/bin/rclone" ]]; then
		RCLONE_BIN="/opt/homebrew/bin/rclone"
	else
		RCLONE_BIN="rclone"
	fi
fi
: "${S3_ENDPOINT_URL:=https://s3-west.nrp-nautilus.io}"
: "${MOUNT_POINT:=${root}/s3-mount/bucket}"
: "${RCLONE_DAEMON:=1}"
: "${RCLONE_LOG_LEVEL:=INFO}"

if ! command -v "${RCLONE_BIN}" >/dev/null 2>&1; then
	echo "ERROR: rclone not found: ${RCLONE_BIN}" >&2
	exit 2
fi

require S3_BUCKET
require AWS_ACCESS_KEY_ID
require AWS_SECRET_ACCESS_KEY

mkdir -p "${MOUNT_POINT}"

# Reuse the same config location as the prefix-mount helper.
rclone_config_dir="$(cd "$(dirname "${MOUNT_POINT}")" && pwd)"
rclone_config="${rclone_config_dir}/.rclone.conf"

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

daemon_flags=()
if [[ "${RCLONE_DAEMON}" == "1" ]]; then
	daemon_flags=(--daemon)
fi

src="nautilus:${S3_BUCKET%/}"

echo "Mounting bucket:" >&2
echo "  ${src}" >&2
echo "  -> ${MOUNT_POINT}" >&2

"${RCLONE_BIN}" mount "${src}" "${MOUNT_POINT}" \
	--config "${rclone_config}" \
	--vfs-cache-mode full \
	--dir-cache-time 1m \
	--poll-interval 0 \
	--log-level "${RCLONE_LOG_LEVEL}" \
	"${daemon_flags[@]}"

echo "✓ Mounted bucket at: ${MOUNT_POINT}" >&2
