#!/bin/ash
# shellcheck shell=busybox
# Check the newest East-only Dagster backup against its MD5 receipt, with a download of
# each file. The Job in job.yaml runs this file from its ConfigMap.
set -euo pipefail
export HOME=/tmp
export XDG_CACHE_HOME=/tmp
export RCLONE_CONFIG=/tmp/rclone.conf
: > "${RCLONE_CONFIG}"
test -s /backup/latest-success
run_id="$(cat /backup/latest-success)"
printf '%s\n' "${run_id}" | grep -E \
  '^[0-9]{8}T[0-9]{6}Z-[a-z0-9-]+$' >/dev/null
receipt="/backup/receipts/${run_id}.md5"
test -s "${receipt}"
file_list=/tmp/dagster-receipt-files
awk '
  length($0) < 35 || substr($0, 33, 2) != "  " ||
    substr($0, 1, 32) !~ /^[0-9a-f]+$/ { exit 1 }
  { print substr($0, 35) }
' "${receipt}" > "${file_list}"
receipt_files="$(wc -l < "${file_list}" | tr -d ' ')"
# Match the copy Job's checked recovery floor.
[ "${receipt_files}" -ge 50000 ] || {
  echo "Dagster East receipt is below the source recovery floor." >&2
  exit 1
}
survey_journal=map-ingestion-west/reports/survey-areas/state.json
if grep -Fxq "${survey_journal}" "${file_list}" &&
  [ "$(head -c 1 "/backup/current/${survey_journal}")" != '{' ]; then
  echo "The survey journal does not start with a JSON object." >&2
  exit 1
fi
rclone md5sum /backup/current --files-from "${file_list}" \
  --download --checkers=16 -C "${receipt}"
echo "East-only Dagster readback verified receipt ${run_id}."
