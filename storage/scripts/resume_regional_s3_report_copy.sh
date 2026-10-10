#!/bin/ash
# shellcheck shell=dash
# Resume the retained selection through the original copy and comparison script.
set -eu

: "${RESUME_SOURCE_RUN_ID:?Missing retained copy run identity}"
: "${EXPECTED_SOURCE_LIST_SHA256:?Missing retained list hash}"
: "${EXPECTED_SOURCE_COUNT:?Missing retained object count}"
: "${EXPECTED_SOURCE_BYTES:?Missing retained byte count}"
: "${EXPECTED_ORIGINAL_SCRIPT_SHA256:?Missing original script hash}"
case "${DEST_REGION:?Missing destination region}" in
  central) ;;
  *) echo "Expected Central destination." >&2; exit 1 ;;
esac
case "${RESUME_SOURCE_RUN_ID}" in
  *[!0-9a-f-]*) echo "Invalid retained run identity." >&2; exit 1 ;;
esac
case "${EXPECTED_SOURCE_COUNT}:${EXPECTED_SOURCE_BYTES}" in
  *[!0-9:]*) echo "Invalid retained inventory counts." >&2; exit 1 ;;
esac
for expected_hash in "${EXPECTED_SOURCE_LIST_SHA256}" "${EXPECTED_ORIGINAL_SCRIPT_SHA256}"; do
  case "${expected_hash}" in
    *[!0-9a-f]*) echo "Invalid expected hash." >&2; exit 1 ;;
  esac
  [ "${#expected_hash}" -eq 64 ] || { echo "Expected a SHA-256 hash." >&2; exit 1; }
done
case "${RESUME_PREFLIGHT_ONLY:-false}" in
  true|false) ;;
  *) echo "Invalid preflight mode." >&2; exit 1 ;;
esac
printf '%s  /original/copy.sh\n' "${EXPECTED_ORIGINAL_SCRIPT_SHA256}" | sha256sum -c - >&2

prior_evidence="dest:ihv-cenic/_backups/dagster-report-copy/v1/${RESUME_SOURCE_RUN_ID}/central"
rclone() {
  case "$1" in
    lsf)
      command rclone copyto "${prior_evidence}/source-files.txt" "${TMPDIR}/resume-source-files.txt" \
        --contimeout 10s --timeout 60s --retries 1 --low-level-retries 2
      actual_hash="$(sha256sum "${TMPDIR}/resume-source-files.txt" | cut -d ' ' -f 1)"
      [ "${actual_hash}" = "${EXPECTED_SOURCE_LIST_SHA256}" ] || {
        echo "Retained list hash differs." >&2; return 1
      }
      actual_count="$(wc -l < "${TMPDIR}/resume-source-files.txt" | tr -d ' ')"
      [ "${actual_count}" = "${EXPECTED_SOURCE_COUNT}" ] || {
        echo "Retained list count differs." >&2; return 1
      }
      cat "${TMPDIR}/resume-source-files.txt"
      ;;
    size)
      command rclone copyto "${prior_evidence}/source-size.json" "${TMPDIR}/resume-source-size.json" \
        --contimeout 10s --timeout 60s --retries 1 --low-level-retries 2
      actual_count="$(sed -n 's/.*"count": *\([0-9]*\).*/\1/p' "${TMPDIR}/resume-source-size.json")"
      actual_bytes="$(sed -n 's/.*"bytes": *\([0-9]*\).*/\1/p' "${TMPDIR}/resume-source-size.json")"
      [ "${actual_count}" = "${EXPECTED_SOURCE_COUNT}" ] && \
        [ "${actual_bytes}" = "${EXPECTED_SOURCE_BYTES}" ] || {
          echo "Retained size record differs." >&2; return 1
        }
      cat "${TMPDIR}/resume-source-size.json"
      ;;
    *)
      if [ "${RESUME_PREFLIGHT_ONLY:-false}" = true ]; then
        echo "Resume inputs verified. No copy started."
        exit 0
      fi
      command rclone "$@"
      ;;
  esac
}

# The original script is supplied by the retained immutable ConfigMap.
# shellcheck disable=SC1091
. /original/copy.sh
