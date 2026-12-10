#!/bin/ash
# shellcheck shell=busybox
set -euo pipefail
umask 077
: "${AWS_ACCESS_KEY_ID:?Missing S3 access key}"
: "${AWS_SECRET_ACCESS_KEY:?Missing S3 secret key}"
case "${DEST_REGION:?Missing destination region}" in
  central|east) ;;
  *) echo "Expected Central or East destination." >&2; exit 1 ;;
esac
export HOME=/tmp XDG_CACHE_HOME=/tmp RCLONE_CONFIG=/tmp/rclone.conf
: > "${RCLONE_CONFIG}"
export RCLONE_CONFIG_DEST_TYPE=s3 RCLONE_CONFIG_DEST_PROVIDER=Other
export RCLONE_CONFIG_DEST_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}"
export RCLONE_CONFIG_DEST_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}"
export RCLONE_CONFIG_DEST_ENDPOINT="https://s3-${DEST_REGION}.nrp-nautilus.io"
export RCLONE_CONFIG_DEST_NO_CHECK_BUCKET=true
logs=dest:ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/compute-logs
archives=dest:ihv-cenic/IHV/BACKUPS/direct-odm-state/v1
mkdir -p /readback/logs
rclone copy "${logs}" /readback/logs --transfers 8 --checkers 16
log_count="$(find /readback/logs -type f | wc -l | tr -d ' ')"
[ "${log_count}" -ge 17251 ] || {
  echo "Regional compute-log readback is below the checked recovery floor." >&2
  exit 1
}
rclone lsf "${archives}" --files-only > /tmp/archive-names
archive_count=0
reject_archive_name() {
  echo "Unexpected approval archive name." >&2
  exit 1
}
while IFS= read -r name; do
  case "${name}" in
    *.tar) expected="${name%.tar}" ;;
    *) reject_archive_name ;;
  esac
  case "${expected}" in
    *[!0-9a-f]*) reject_archive_name ;;
  esac
  [ "${#expected}" -eq 64 ] || reject_archive_name
  actual="$(rclone cat "${archives}/${name}" | sha256sum | cut -d ' ' -f 1)"
  [ "${actual}" = "${expected}" ] || {
    echo "Approval archive hash mismatch." >&2
    exit 1
  }
  archive_count=$((archive_count + 1))
done < /tmp/archive-names
[ "${archive_count}" -ge 2 ] || {
  echo "Regional approval archive readback is below the checked recovery floor." >&2
  exit 1
}
echo "${DEST_REGION} readback passed: ${log_count} compute logs and ${archive_count} approval archives"
