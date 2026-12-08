#!/bin/ash
# shellcheck shell=dash
# Compare one exact slice of the retained report selection before publishing its receipt.
set -eu
umask 077

: "${AWS_ACCESS_KEY_ID:?Missing S3 access key}"
: "${AWS_SECRET_ACCESS_KEY:?Missing S3 secret key}"
: "${TMPDIR:?Missing scratch directory}"
: "${COPY_RUN_ID:?Missing copy run identity}"
: "${RESUME_SOURCE_RUN_ID:?Missing retained copy run identity}"
: "${EXPECTED_SOURCE_LIST_SHA256:?Missing retained list hash}"
: "${EXPECTED_SOURCE_COUNT:?Missing retained object count}"
: "${EXPECTED_SOURCE_BYTES:?Missing retained byte count}"
: "${JOB_COMPLETION_INDEX:?Missing batch index}"
case "${DEST_REGION:?Missing destination region}" in
  east) ;;
  *) echo "Expected East destination." >&2; exit 1 ;;
esac
for identity in "${COPY_RUN_ID}" "${RESUME_SOURCE_RUN_ID}"; do
  printf '%s\n' "${identity}" | grep -Eq '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' || {
    echo "Invalid copy run identity." >&2; exit 1
  }
done
case "${EXPECTED_SOURCE_LIST_SHA256}" in
  *[!0-9a-f]*) echo "Invalid expected hash." >&2; exit 1 ;;
esac
[ "${#EXPECTED_SOURCE_LIST_SHA256}" -eq 64 ] || {
  echo "Expected a SHA-256 hash." >&2; exit 1
}
for number in "${EXPECTED_SOURCE_COUNT}" "${EXPECTED_SOURCE_BYTES}" "${JOB_COMPLETION_INDEX}"; do
  case "${number}" in
    *[!0-9]*|0[0-9]*) echo "Invalid inventory count or batch index." >&2; exit 1 ;;
  esac
done
[ "${EXPECTED_SOURCE_COUNT}" = 70221 ] && [ "${EXPECTED_SOURCE_BYTES}" = 194249053121 ] || {
  echo "Expected the retained report selection." >&2; exit 1
}
[ "${#JOB_COMPLETION_INDEX}" -le 2 ] && [ "${JOB_COMPLETION_INDEX}" -le 70 ] || {
  echo "Batch index is outside the retained selection." >&2; exit 1
}
case "${BATCH_PREFLIGHT_ONLY:-false}" in
  true|false) ;;
  *) echo "Invalid preflight mode." >&2; exit 1 ;;
esac

export RCLONE_CONFIG="${TMPDIR}/rclone.conf" XDG_CACHE_HOME="${TMPDIR}"
: > "${RCLONE_CONFIG}"
export RCLONE_CONFIG_WEST_TYPE=s3 RCLONE_CONFIG_WEST_PROVIDER=Other
export RCLONE_CONFIG_WEST_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}"
export RCLONE_CONFIG_WEST_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}"
export RCLONE_CONFIG_WEST_ENDPOINT=https://s3-west.nrp-nautilus.io
export RCLONE_CONFIG_WEST_NO_CHECK_BUCKET=true
export RCLONE_CONFIG_DEST_TYPE=s3 RCLONE_CONFIG_DEST_PROVIDER=Other
export RCLONE_CONFIG_DEST_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}"
export RCLONE_CONFIG_DEST_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}"
export RCLONE_CONFIG_DEST_ENDPOINT=https://s3-east.nrp-nautilus.io
export RCLONE_CONFIG_DEST_NO_CHECK_BUCKET=true RCLONE_CONFIG_DEST_ACL=private
versioning="$(rclone backend versioning dest:ihv-cenic \
  --contimeout 10s --timeout 60s --retries 1 --low-level-retries 2)"
case "${versioning}" in
  Enabled|'"Enabled"') ;;
  *) echo "East bucket versioning is not enabled." >&2; exit 1 ;;
esac
prefix=IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports
source="west:ihv-cenic/${prefix}"
destination="dest:ihv-cenic/${prefix}"
prior="dest:ihv-cenic/_backups/dagster-report-copy/v1/${RESUME_SOURCE_RUN_ID}/east"
full_list="${TMPDIR}/retained-files.txt"
rclone copyto "${prior}/source-files.txt" "${full_list}" \
  --contimeout 10s --timeout 60s --retries 1 --low-level-retries 2
[ "$(sha256sum "${full_list}" | cut -d ' ' -f 1)" = "${EXPECTED_SOURCE_LIST_SHA256}" ] || {
  echo "Retained list hash differs." >&2; exit 1
}
[ "$(wc -l < "${full_list}" | tr -d ' ')" = "${EXPECTED_SOURCE_COUNT}" ] || {
  echo "Retained list count differs." >&2; exit 1
}
rclone copyto "${prior}/source-size.json" "${TMPDIR}/retained-size.json" \
  --contimeout 10s --timeout 60s --retries 1 --low-level-retries 2
record_count="$(sed -n 's/.*"count": *\([0-9]*\).*/\1/p' "${TMPDIR}/retained-size.json")"
record_bytes="$(sed -n 's/.*"bytes": *\([0-9]*\).*/\1/p' "${TMPDIR}/retained-size.json")"
[ "${record_count}" = "${EXPECTED_SOURCE_COUNT}" ] && \
  [ "${record_bytes}" = "${EXPECTED_SOURCE_BYTES}" ] || {
    echo "Retained size record differs." >&2; exit 1
  }
start=$((JOB_COMPLETION_INDEX * 1000 + 1))
stop=$((start + 999))
[ "${stop}" -le "${EXPECTED_SOURCE_COUNT}" ] || stop="${EXPECTED_SOURCE_COUNT}"
batch_count=$((stop - start + 1))
list="${TMPDIR}/batch-files.txt"
sed -n "${start},${stop}p" "${full_list}" > "${list}"
[ "$(wc -l < "${list}" | tr -d ' ')" -eq "${batch_count}" ] || {
  echo "Batch selection is incomplete." >&2; exit 1
}
batch_hash="$(sha256sum "${list}" | cut -d ' ' -f 1)"
batch_name="$(printf 'batch-%03d' "${JOB_COMPLETION_INDEX}")"
evidence="dest:ihv-cenic/_backups/dagster-report-batches/v1/${EXPECTED_SOURCE_LIST_SHA256}/${batch_name}/${COPY_RUN_ID}/east"
printf 'Batch %s: %s selected names, SHA-256 %s\n' "${JOB_COMPLETION_INDEX}" "${batch_count}" "${batch_hash}"
if [ "${BATCH_PREFLIGHT_ONLY:-false}" = true ]; then
  echo "Retained batch inputs verified. No remote write started."
  exit 0
fi

rclone copyto "${list}" "${evidence}/batch-files.txt" \
  --contimeout 10s --timeout 60s --retries 1 --low-level-retries 2
rclone copy "${source}" "${destination}" --files-from-raw "${list}" \
  --transfers 4 --checkers 8 --buffer-size 8M --s3-upload-concurrency 2 \
  --s3-chunk-size 16M --bwlimit 16M --retries 3 --low-level-retries 5 \
  --contimeout 10s --timeout 60s --stats 5m --stats-one-line --stats-log-level NOTICE
if rclone check "${source}" "${destination}" --files-from-raw "${list}" \
  --download --one-way --checkers 4 --bwlimit 16M \
  --contimeout 10s --timeout 60s --retries 3 --low-level-retries 5 \
  --combined "${TMPDIR}/check-results.txt" --stats 5m --stats-one-line --stats-log-level NOTICE; then
  check_status=0
else
  check_status=$?
fi
if [ -f "${TMPDIR}/check-results.txt" ]; then
  rclone copyto "${TMPDIR}/check-results.txt" "${evidence}/check-results.txt" \
    --contimeout 10s --timeout 60s --retries 1 --low-level-retries 2
fi
[ "${check_status}" -eq 0 ] && [ -f "${TMPDIR}/check-results.txt" ] || {
  echo "Batch byte comparison failed." >&2; exit 1
}
[ "$(wc -l < "${TMPDIR}/check-results.txt" | tr -d ' ')" -eq "${batch_count}" ] || {
  echo "The byte comparison has missing or extra results." >&2; exit 1
}
sed -n 's/^= //p' "${TMPDIR}/check-results.txt" | LC_ALL=C sort > "${TMPDIR}/compared-files.txt"
LC_ALL=C sort "${list}" > "${TMPDIR}/expected-files.txt"
cmp "${TMPDIR}/expected-files.txt" "${TMPDIR}/compared-files.txt" || {
  echo "The byte comparison did not cover the exact batch." >&2; exit 1
}
printf '{"parentSelectionSHA256":"%s","parentCount":%s,"parentInitialBytes":%s,"batchIndex":%s,"batchCount":%s,"batchListSHA256":"%s","podUID":"%s","region":"east","downloadedByteComparisonPassed":true}\n' \
  "${EXPECTED_SOURCE_LIST_SHA256}" "${EXPECTED_SOURCE_COUNT}" "${EXPECTED_SOURCE_BYTES}" \
  "${JOB_COMPLETION_INDEX}" "${batch_count}" "${batch_hash}" "${COPY_RUN_ID}" \
  > "${TMPDIR}/batch-completion.json"
rclone copyto "${TMPDIR}/batch-completion.json" "${evidence}/batch-completion.json" \
  --contimeout 10s --timeout 60s --retries 1 --low-level-retries 2
cat "${TMPDIR}/batch-completion.json"
