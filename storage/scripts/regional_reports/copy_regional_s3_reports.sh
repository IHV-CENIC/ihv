#!/bin/ash
set -eu
umask 077
: "${AWS_ACCESS_KEY_ID:?Missing S3 access key}"
: "${AWS_SECRET_ACCESS_KEY:?Missing S3 secret key}"
: "${TMPDIR:?Missing scratch directory}"
: "${COPY_RUN_ID:?Missing copy run identity}"
case "${COPY_RUN_ID}" in
  *[!0-9a-f-]*) echo "Invalid copy run identity." >&2; exit 1 ;;
esac
case "${DEST_REGION:?Missing destination region}" in
  central|east) ;;
  *) echo "Expected Central or East destination." >&2; exit 1 ;;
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
export RCLONE_CONFIG_DEST_ENDPOINT="https://s3-${DEST_REGION}.nrp-nautilus.io"
export RCLONE_CONFIG_DEST_NO_CHECK_BUCKET=true RCLONE_CONFIG_DEST_ACL=private
prefix=IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports
source="west:ihv-cenic/${prefix}"
destination="dest:ihv-cenic/${prefix}"
evidence="dest:ihv-cenic/_backups/dagster-report-copy/v1/${COPY_RUN_ID}/${DEST_REGION}"
echo "Copy evidence: ${evidence}"
list="${TMPDIR}/source-files.txt"
rclone lsf "${source}" --recursive --files-only > "${list}"
source_count="$(wc -l < "${list}" | tr -d ' ')"
[ "${source_count}" -ge 67057 ] || {
  echo "Report inventory is below the recovery object floor." >&2; exit 1
}
rclone size "${source}" --files-from-raw "${list}" --json > "${TMPDIR}/source-size.json"
selected_count="$(sed -n 's/.*"count": *\([0-9]*\).*/\1/p' "${TMPDIR}/source-size.json")"
selected_bytes="$(sed -n 's/.*"bytes": *\([0-9]*\).*/\1/p' "${TMPDIR}/source-size.json")"
[ "${selected_count}" = "${source_count}" ] && [ "${selected_bytes}" -ge 188305559033 ] || {
  echo "Report inventory is incomplete or below the recovery byte floor." >&2; exit 1
}
sha256sum "${list}"
cat "${TMPDIR}/source-size.json"
rclone copyto "${list}" "${evidence}/source-files.txt"
rclone copyto "${TMPDIR}/source-size.json" "${evidence}/source-size.json"
rclone copy "${source}" "${destination}" --files-from-raw "${list}" \
  --transfers 4 --checkers 8 --buffer-size 8M --s3-upload-concurrency 2 \
  --s3-chunk-size 16M --bwlimit 32M --retries 3 --low-level-retries 5 \
  --contimeout 10s --timeout 60s --stats 5m --stats-one-line
if rclone check "${source}" "${destination}" --files-from-raw "${list}" \
  --download --one-way --checkers 4 --bwlimit 32M \
  --contimeout 10s --timeout 60s --retries 3 --low-level-retries 5 \
  --combined "${TMPDIR}/check-results.txt" --stats 5m --stats-one-line; then
  check_status=0
else
  check_status=$?
fi
if [ -f "${TMPDIR}/check-results.txt" ]; then
  rclone copyto "${TMPDIR}/check-results.txt" "${evidence}/check-results.txt"
fi
[ "${check_status}" -eq 0 ] || {
  echo "Report byte comparison failed." >&2; exit "${check_status}"
}
compared_count="$(grep -c '^= ' "${TMPDIR}/check-results.txt")"
[ "${compared_count}" = "${source_count}" ] || {
  echo "The byte comparison did not cover every selected report object." >&2; exit 1
}
printf '%s reports: %s selected objects, %s initial bytes, full byte comparison passed\n' \
  "${DEST_REGION}" "${source_count}" "${selected_bytes}" > "${TMPDIR}/completion.txt"
rclone copyto "${TMPDIR}/completion.txt" "${evidence}/completion.txt"
cat "${TMPDIR}/completion.txt"
