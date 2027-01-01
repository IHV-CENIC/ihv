#!/bin/sh
# Copy the 196 intake files of the checked scope list from West S3 to the West CephFS claim,
# then download and compare each copy. The Job in job.yaml runs this file.
set -eu
umask 022
: "${S3_BUCKET:=ihv-cenic}"
test "${S3_BUCKET}" = ihv-cenic
case "${S3_ENDPOINT_URL}" in
  http://rook-ceph-rgw-nautiluss3.rook|https://s3-west.nrp-nautilus.io) ;;
  *) echo "S3 source endpoint does not match the reviewed West pool." >&2; exit 2 ;;
esac
export RCLONE_CONFIG_S3SRC_TYPE=s3
export RCLONE_CONFIG_S3SRC_PROVIDER=Other
export RCLONE_CONFIG_S3SRC_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}"
export RCLONE_CONFIG_S3SRC_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}"
export RCLONE_CONFIG_S3SRC_ENDPOINT="${S3_ENDPOINT_URL}"
export RCLONE_CONFIG_S3SRC_NO_CHECK_BUCKET=true

printf '%s  %s\n' 'c148e37e3b68d7d4479da9ca891210439073330cbd943994f3de84a1135c99f0' /scope/reconcile-intake-files.txt | sha256sum -c -
awk '
  !/^_dagster_artifacts\// || /(^\/|(^|\/)\.\.($|\/)|\r)/ { exit 1 }
  END { if (NR == 0) exit 1 }
' /scope/reconcile-intake-files.txt
test "$(wc -l < /scope/reconcile-intake-files.txt)" -eq 196
rclone copy "s3src:${S3_BUCKET}/IHV_UPLOAD" /data/IHV_UPLOAD \
  --immutable --files-from-raw /scope/reconcile-intake-files.txt \
  --transfers 4 --checkers 4 --retries 3 --low-level-retries 3 \
  --contimeout 20s --timeout 1m --log-level NOTICE
rclone check "s3src:${S3_BUCKET}/IHV_UPLOAD" /data/IHV_UPLOAD \
  --download --one-way --files-from-raw /scope/reconcile-intake-files.txt \
  --checkers 4 --retries 3 --low-level-retries 3 \
  --contimeout 20s --timeout 1m --log-level NOTICE
echo "reconciled-intake-files=196"
