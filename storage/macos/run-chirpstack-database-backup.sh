#!/usr/bin/env bash
# Dump one ChirpStack PostgreSQL database to encrypted local and West copies.
# Usage: run-chirpstack-database-backup.sh archive|core
set -euo pipefail
export PATH="/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"

# The title keeps the log text that each database had in its own runner.
case "$#:${1:-}" in
1:archive)
    database=chirpstack_integration
    title="archive backup"
    ;;
1:core)
    database=chirpstack
    title="ChirpStack core backup"
    ;;
*)
    echo "Usage: $0 archive|core" >&2
    exit 2
    ;;
esac
label="$1"

recipient="${HOME}/.config/ihv/archive-backup/recipient.txt"
recipient_sha=ec201459cd413cd0498c4405b747a3757d36e06912749680a3a87e8b1a0e1dc6
backup_dir="${HOME}/Library/Application Support/IHV/archive-backups/${database}"
compose_dir="${HOME}/chirpstack-docker"
s3_dir="nrp:ihv-cenic/_backups/${database}"
lock_file="${HOME}/Library/Application Support/IHV/chirpstack-${label}-backup.lock"
state_file="${HOME}/Library/Application Support/IHV/chirpstack-${label}-backup-state.json"

mkdir -p "$(dirname "${lock_file}")"
record_exit() {
    local result="$1"
    trap - EXIT
    set +e
    if [[ -n "${part_file:-}" ]]; then
        rm -f -- "${part_file}"
    fi
    if [[ "${result}" -ne 0 ]]; then
        python3 - "${state_file}" "${result}" <<'PY'
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

path = Path(sys.argv[1])
temporary = path.with_name(path.name + ".tmp")
record = {
    "exit_code": int(sys.argv[2]),
    "failed_at": datetime.now(timezone.utc).isoformat(),
    "status": "failing",
}
with temporary.open("w", encoding="utf-8") as stream:
    json.dump(record, stream, sort_keys=True)
    stream.write("\n")
os.chmod(temporary, 0o600)
os.replace(temporary, path)
PY
        echo "Encrypted ${title} failed with exit code ${result}." >&2
    fi
    exit "${result}"
}
umask 077
trap 'record_exit "$?"' EXIT

if [[ "${IHV_CHIRPSTACK_BACKUP_LOCK_HELD:-0}" != "1" ]]; then
    export IHV_CHIRPSTACK_BACKUP_LOCK_HELD=1
    lockf -t 0 "${lock_file}" "$0" "${label}"
    exit 0
fi

actual_recipient_sha="$(shasum -a 256 "${recipient}" | awk '{print $1}')"
if [[ "${actual_recipient_sha}" != "${recipient_sha}" ]]; then
    echo "Unexpected ${title} recipient." >&2
    exit 1
fi

mkdir -p "${backup_dir}"
chmod 700 "${backup_dir}"
today="$(date -u +%Y%m%d)"
shopt -s nullglob
daily_files=("${backup_dir}/${database}-${today}T"*.dump.age)
if [[ "${#daily_files[@]}" -eq 0 ]]; then
    timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
    backup_file="${backup_dir}/${database}-${timestamp}.dump.age"
    part_file="${backup_file}.part"
    if [[ -e "${backup_file}" || -e "${part_file}" ]]; then
        echo "Encrypted ${title} destination already exists." >&2
        exit 1
    fi
    cd "${compose_dir}"
    docker compose -f docker-compose.yml -f docker-compose.local-archive.yml exec -T postgres \
        sh -c 'exec pg_dump -U "$POSTGRES_USER" -d "$1" -Fc --no-owner --no-acl' sh "${database}" \
        | age -R "${recipient}" -o "${part_file}"
    test -s "${part_file}"
    chmod 600 "${part_file}"
    mv "${part_file}" "${backup_file}"
else
    backup_file="${daily_files[${#daily_files[@]}-1]}"
fi

# Copy retains old local files, so a failed S3 upload catches up on the next run.
for local_file in "${backup_dir}/${database}-"*.dump.age; do
    [[ -f "${local_file}" ]] || continue
    rclone copyto --immutable --s3-acl private --bwlimit 2M --transfers 1 \
        --s3-upload-concurrency 1 "${local_file}" "${s3_dir}/${local_file##*/}"
done

local_sha="$(shasum -a 256 "${backup_file}" | awk '{print $1}')"
remote_sha="$(rclone cat --bwlimit 2M "${s3_dir}/${backup_file##*/}" | shasum -a 256 | awk '{print $1}')"
if [[ "${remote_sha}" != "${local_sha}" ]]; then
    echo "Encrypted ${title} S3 readback differs from the local copy." >&2
    exit 1
fi
anonymous_status="$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --head \
    "https://s3-west.nrp-nautilus.io/ihv-cenic/_backups/${database}/${backup_file##*/}")"
if [[ "${anonymous_status}" != "403" ]]; then
    echo "Encrypted ${title} is not confirmed private (HTTP ${anonymous_status})." >&2
    exit 1
fi

backup_bytes="$(stat -f '%z' "${backup_file}")"
python3 - "${state_file}" "${backup_file##*/}" "${backup_bytes}" "${local_sha}" <<'PY'
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

path = Path(sys.argv[1])
temporary = path.with_name(path.name + ".tmp")
record = {
    "backup_file": sys.argv[2],
    "bytes": int(sys.argv[3]),
    "completed_at": datetime.now(timezone.utc).isoformat(),
    "sha256": sys.argv[4],
    "status": "ok",
}
with temporary.open("w", encoding="utf-8") as stream:
    json.dump(record, stream, sort_keys=True)
    stream.write("\n")
os.chmod(temporary, 0o600)
os.replace(temporary, path)
PY
echo "Encrypted ${title} verified: ${backup_file##*/} (${backup_bytes} bytes)."
