#!/bin/sh
# Copy the CVAT files of the scope list, IHV_UPLOAD, and IHV/SORTED from West S3 to the West
# CephFS claim, then download and compare each copy. The Job in job.yaml runs this file.
set -eu
umask 022
: "${S3_BUCKET:=ihv-cenic}"
: "${S3_ENDPOINT_URL:?Missing S3_ENDPOINT_URL}"
: "${AWS_ACCESS_KEY_ID:?Missing AWS_ACCESS_KEY_ID}"
: "${AWS_SECRET_ACCESS_KEY:?Missing AWS_SECRET_ACCESS_KEY}"
test "${S3_BUCKET}" = ihv-cenic
case "${S3_ENDPOINT_URL}" in
  http://rook-ceph-rgw-nautiluss3.rook|https://s3-west.nrp-nautilus.io) ;;
  *) echo "S3 source endpoint does not match the reviewed West pool." >&2; exit 2 ;;
esac
awk '
  !/^_cvat\// || /(^\/|(^|\/)\.\.($|\/)|\r)/ { exit 1 }
  END { if (NR == 0) exit 1 }
' /scope/cvat-source-files.txt
test "$(wc -l < /scope/cvat-source-files.txt)" -eq 217

export RCLONE_CONFIG_S3SRC_TYPE=s3
export RCLONE_CONFIG_S3SRC_PROVIDER=Other
export RCLONE_CONFIG_S3SRC_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}"
export RCLONE_CONFIG_S3SRC_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}"
export RCLONE_CONFIG_S3SRC_ENDPOINT="${S3_ENDPOINT_URL}"
export RCLONE_CONFIG_S3SRC_NO_CHECK_BUCKET=true

copy_and_check() {
  label="$1"
  source="$2"
  destination="$3"
  shift 3
  echo "phase=copy scope=${label}"
  rclone copy "${source}" "${destination}" --immutable \
    --transfers 8 --checkers 16 --retries 3 --low-level-retries 5 \
    --contimeout 20s --timeout 3m --stats 30s --log-level NOTICE \
    --stats-log-level NOTICE "$@" || return $?
  echo "phase=download-check scope=${label}"
  rclone check "${source}" "${destination}" --download --one-way \
    --checkers 8 --retries 3 --low-level-retries 5 \
    --contimeout 20s --timeout 3m --stats 30s --log-level NOTICE \
    --stats-log-level NOTICE "$@" || return $?
  echo "phase=verified scope=${label}"
}

copy_and_check cvat "s3src:${S3_BUCKET}" /data \
  --files-from-raw /scope/cvat-source-files.txt
copy_and_check intake "s3src:${S3_BUCKET}/IHV_UPLOAD" /data/IHV_UPLOAD &
intake_pid=$!
copy_and_check sorted "s3src:${S3_BUCKET}/IHV/SORTED" /data/IHV/SORTED &
sorted_pid=$!
status=0
wait "${intake_pid}" || status=1
wait "${sorted_pid}" || status=1
test "${status}" -eq 0
echo "staging-copy-and-content-checks=passed"
