#!/bin/ash
# shellcheck shell=busybox
set -euo pipefail
umask 077
: "${AWS_ACCESS_KEY_ID:?Missing S3 access key}"
: "${AWS_SECRET_ACCESS_KEY:?Missing S3 secret key}"
: "${S3_ENDPOINT_URL:?Missing West S3 endpoint}"
case "${S3_ENDPOINT_URL}" in
  http://rook-ceph-rgw-nautiluss3.rook|https://s3-west.nrp-nautilus.io) ;;
  *) echo "Expected the West S3 source endpoint." >&2; exit 1 ;;
esac
case "${DEST_REGION:?Missing destination region}" in
  central|east) ;;
  *) echo "Expected Central or East destination." >&2; exit 1 ;;
esac
export HOME=/tmp XDG_CACHE_HOME=/tmp RCLONE_CONFIG=/tmp/rclone.conf
: > "${RCLONE_CONFIG}"
export RCLONE_CONFIG_WEST_TYPE=s3 RCLONE_CONFIG_WEST_PROVIDER=Other
export RCLONE_CONFIG_WEST_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}"
export RCLONE_CONFIG_WEST_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}"
export RCLONE_CONFIG_WEST_ENDPOINT="${S3_ENDPOINT_URL}"
export RCLONE_CONFIG_WEST_NO_CHECK_BUCKET=true
export RCLONE_CONFIG_DEST_TYPE=s3 RCLONE_CONFIG_DEST_PROVIDER=Other
export RCLONE_CONFIG_DEST_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}"
export RCLONE_CONFIG_DEST_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}"
export RCLONE_CONFIG_DEST_ENDPOINT="https://s3-${DEST_REGION}.nrp-nautilus.io"
export RCLONE_CONFIG_DEST_NO_CHECK_BUCKET=true
compute_logs=IHV_UPLOAD/_dagster_artifacts/map-ingestion/compute-logs
for entry in \
  "${compute_logs}:17251" \
  IHV/BACKUPS/direct-odm-state/v1:2; do
  prefix="${entry%:*}"
  minimum="${entry#*:}"
  source="west:ihv-cenic/${prefix}"
  destination="dest:ihv-cenic/${prefix}"
  file_list="/tmp/source-files-${DEST_REGION}-${minimum}.txt"
  rclone lsf "${source}" --recursive --files-only > "${file_list}"
  source_count="$(wc -l < "${file_list}" | tr -d ' ')"
  [ "${source_count}" -ge "${minimum}" ] || {
    echo "${prefix} has fewer than ${minimum} source objects." >&2
    exit 1
  }
  copy_log="/tmp/artifact-copy-${DEST_REGION}-${minimum}.log"
  if ! rclone copy "${source}" "${destination}" \
    --files-from "${file_list}" --transfers 8 --checkers 16 \
    --retries 3 --low-level-retries 5 2>&1 | tee "${copy_log}" >&2; then
    [ "${DEST_REGION}" = central ] && [ "${prefix}" = "${compute_logs}" ] || exit 1
    PYTHONPATH=/opt/ihv python3 -B -P -m storage.recovery.mirror.regional_s3_artifact_repair \
      "${file_list}" "${copy_log}"
  fi
  # A compute log is far below the multipart size, so its ETag is its MD5, and a hash check
  # compares its bytes without a download. Each Sunday (UTC) still downloads every log. The
  # state archives always download, because a multipart upload has no MD5 ETag.
  proof=--download
  if [ "${prefix}" = "${compute_logs}" ] && [ "$(date -u +%u)" != 7 ]; then
    proof=
  fi
  rclone check "${source}" "${destination}" \
    --files-from "${file_list}" ${proof:+"${proof}"} --one-way --checkers 16
  echo "${DEST_REGION} ${prefix}: ${source_count} source objects copied and compared"
done
