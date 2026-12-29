#!/bin/ash
# shellcheck shell=busybox
# Copy every current object of the West ihv-cenic bucket into a mirror bucket in another Ceph
# pool. The copy never deletes: the mirror keeps each object that West deletes, and its bucket
# versioning keeps the older copy of each object that West replaces.
set -euo pipefail
umask 077
: "${AWS_ACCESS_KEY_ID:?Missing S3 access key}"
: "${AWS_SECRET_ACCESS_KEY:?Missing S3 secret key}"
: "${S3_ENDPOINT_URL:?Missing West S3 endpoint}"
case "${S3_ENDPOINT_URL}" in
  http://rook-ceph-rgw-nautiluss3.rook|https://s3-west.nrp-nautilus.io) ;;
  *) echo "Expected the West S3 source endpoint." >&2; exit 1 ;;
esac
# The mirror crosses regions, so it uses an HTTPS endpoint.
case "${MIRROR_ENDPOINT_URL:?Missing mirror S3 endpoint}" in
  https://s3-east.nrp-nautilus.io|https://s3-central.nrp-nautilus.io) ;;
  *) echo "Expected the East or Central HTTPS endpoint for the mirror." >&2; exit 1 ;;
esac
: "${MIRROR_BUCKET:?Missing mirror bucket}"
: "${MIN_SOURCE_OBJECTS:?Missing source object floor}"
source_bucket=ihv-cenic
[ "${MIRROR_BUCKET}" != "${source_bucket}" ] || {
  echo "The mirror needs its own bucket, so no copy can replace an object of a regional copy." >&2
  exit 1
}
export HOME=/tmp XDG_CACHE_HOME=/tmp RCLONE_CONFIG=/tmp/rclone.conf
: > "${RCLONE_CONFIG}"
export RCLONE_CONFIG_WEST_TYPE=s3 RCLONE_CONFIG_WEST_PROVIDER=Other
export RCLONE_CONFIG_WEST_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}"
export RCLONE_CONFIG_WEST_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}"
export RCLONE_CONFIG_WEST_ENDPOINT="${S3_ENDPOINT_URL}"
export RCLONE_CONFIG_WEST_NO_CHECK_BUCKET=true
export RCLONE_CONFIG_MIRROR_TYPE=s3 RCLONE_CONFIG_MIRROR_PROVIDER=Other
export RCLONE_CONFIG_MIRROR_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}"
export RCLONE_CONFIG_MIRROR_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}"
export RCLONE_CONFIG_MIRROR_ENDPOINT="${MIRROR_ENDPOINT_URL}"
export RCLONE_CONFIG_MIRROR_NO_CHECK_BUCKET=true

# Without versioning, a copy of a replaced West object would overwrite the only mirror copy.
python3 -B -P - "${MIRROR_ENDPOINT_URL}" "${MIRROR_BUCKET}" <<'PY'
import sys

import boto3

endpoint, bucket = sys.argv[1:3]
status = boto3.client("s3", endpoint_url=endpoint).get_bucket_versioning(Bucket=bucket).get("Status")
if status != "Enabled":
    raise SystemExit(f"{bucket} versioning is {status!r}, not Enabled.")
print(f"{bucket} versioning is Enabled")
PY

# copy, never sync: an object that West no longer lists stays in the mirror. --checksum
# compares the size and the MD5 ETag, so no run reads object metadata one by one. A multipart
# object has no MD5 ETag, and the copy compares its size only.
rclone copy "west:${source_bucket}" "mirror:${MIRROR_BUCKET}" \
  --fast-list --checksum --metadata \
  --transfers 16 --checkers 32 --s3-chunk-size 32M --s3-upload-concurrency 4 \
  --retries 3 --low-level-retries 10 \
  --stats 15m --stats-one-line --stats-log-level NOTICE

# Every West object must now be in the mirror with the same size, and the same hash where both
# sides have one. Objects that only the mirror holds do not count.
report=/tmp/mirror-check.txt
status=0
rclone check "west:${source_bucket}" "mirror:${MIRROR_BUCKET}" \
  --one-way --fast-list --checkers 32 --combined "${report}" || status=$?
matching="$(grep -c '^= ' "${report}" || true)"
# The check lists West again after the copy ends, and West takes new backups and logs in
# between. So each object that the check finds missing, changed, or unread is copied again and
# checked alone. A listed object that West deleted in between is skipped.
if [ "${status}" -ne 0 ]; then
  late=/tmp/mirror-late.txt
  grep -e '^+ ' -e '^\* ' -e '^! ' "${report}" | cut -c3- > "${late}" || true
  [ -s "${late}" ] || {
    echo "The check failed with status ${status} and named no object." >&2
    exit "${status}"
  }
  echo "Copying $(wc -l < "${late}") objects again that the check did not match."
  rclone copy "west:${source_bucket}" "mirror:${MIRROR_BUCKET}" \
    --files-from-raw "${late}" --no-traverse --checksum --metadata \
    --transfers 16 --retries 3 --low-level-retries 10
  recheck=/tmp/mirror-recheck.txt
  rclone check "west:${source_bucket}" "mirror:${MIRROR_BUCKET}" \
    --one-way --files-from-raw "${late}" --checkers 32 --combined "${recheck}"
  matching=$((matching + $(grep -c '^= ' "${recheck}" || true)))
fi
[ "${matching}" -ge "${MIN_SOURCE_OBJECTS}" ] || {
  echo "Only ${matching} West objects matched the mirror, fewer than ${MIN_SOURCE_OBJECTS}." >&2
  exit 1
}
echo "${MIRROR_BUCKET}: ${matching} West objects copied and compared"
