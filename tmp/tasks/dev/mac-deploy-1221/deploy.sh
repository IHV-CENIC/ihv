#!/usr/bin/env bash
# Deploy the bisync log change and the service-state backup read retry to the Mac Studio.
# Run on the Mac Studio as ihv, from ssh: ssh ihv-mac-studio 'bash -s' < deploy.sh
# It backs up every file it replaces, stops if an agent is running, and changes three files.
set -euo pipefail

repo=/Users/ihv/ihv
scripts="${HOME}/Library/Scripts/ihv"
agents="${HOME}/Library/LaunchAgents"
backup="${HOME}/.local/share/ihv/backups/reinstall-20261222-bisync-state"
uid="$(id -u)"
want_head=7385ee034

cd "${repo}"
[[ "$(git rev-parse --short=9 HEAD)" == "${want_head}" ]] || { echo "clone is not at ${want_head}" >&2; exit 1; }
[[ -z "$(git status --porcelain)" ]] || { echo "clone has local changes" >&2; exit 1; }

echo "--- agents before"
for label in ihv-upload-bisync chirpstack-service-state-backup nightly-upload media-landing; do
    state="$(launchctl print "gui/${uid}/com.ihv.${label}" | awk '/^\tstate =/{print $3}')"
    echo "${label}: ${state}"
    [[ "${state}" != running ]] || { echo "${label} is running; stop" >&2; exit 1; }
done
if pgrep -f 'rclone bisync' >/dev/null; then echo "an rclone bisync process runs; stop" >&2; exit 1; fi

echo "--- backup to ${backup}"
mkdir -p "${backup}"
cp -p "${scripts}/run-ihv-upload-bisync.sh" "${scripts}/run-chirpstack-service-state-backup.sh" "${backup}/"
cp -p "${agents}/com.ihv.ihv-upload-bisync.plist" "${agents}/com.ihv.chirpstack-service-state-backup.plist" "${backup}/"
(cd "${backup}" && shasum -a 256 ./* >sha256-before.txt && cat sha256-before.txt)

echo "--- install bisync at $(date -u +%FT%TZ)"
storage/macos/install.sh --only-upload-bisync

echo "--- install service-state backup at $(date -u +%FT%TZ)"
install -m 0700 storage/macos/run-chirpstack-service-state-backup.sh \
    storage/macos/write-chirpstack-backup-state.py "${scripts}/"

echo "--- installed hashes against the clone"
for pair in \
    run-ihv-upload-bisync.sh:storage/macos/run-ihv-upload-bisync.sh \
    run-chirpstack-service-state-backup.sh:storage/macos/run-chirpstack-service-state-backup.sh \
    write-chirpstack-backup-state.py:storage/macos/write-chirpstack-backup-state.py \
    prune-chirpstack-local-backups.py:storage/macos/prune-chirpstack-local-backups.py \
    prune-chirpstack-west-s3.py:storage/macos/prune-chirpstack-west-s3.py; do
    dst="${pair%%:*}"
    src="${pair#*:}"
    a="$(shasum -a 256 "${src}" | cut -d' ' -f1)"
    b="$(shasum -a 256 "${scripts}/${dst}" | cut -d' ' -f1)"
    [[ "${a}" == "${b}" ]] || { echo "MISMATCH ${dst}" >&2; exit 1; }
    echo "match ${b:0:12} ${dst}"
done
ls -l "${scripts}/run-chirpstack-service-state-backup.sh" "${scripts}/write-chirpstack-backup-state.py" \
    "${scripts}/run-ihv-upload-bisync.sh"

echo "--- agent files"
cmp -s "${backup}/com.ihv.ihv-upload-bisync.plist" "${agents}/com.ihv.ihv-upload-bisync.plist" && echo "bisync plist same"
cmp -s "${backup}/com.ihv.chirpstack-service-state-backup.plist" \
    "${agents}/com.ihv.chirpstack-service-state-backup.plist" && echo "service-state plist same"

echo "--- static checks"
bash -n "${scripts}/run-ihv-upload-bisync.sh" && echo "bisync runner parses"
bash -n "${scripts}/run-chirpstack-service-state-backup.sh" && echo "service-state runner parses"
python3 "${scripts}/write-chirpstack-backup-state.py" --help >/dev/null && echo "receipt writer starts"

echo "--- agents after"
for label in ihv-upload-bisync chirpstack-service-state-backup; do
    launchctl print "gui/${uid}/com.ihv.${label}" | awk -v l="${label}" '/^\tstate =/{s=$3} /run interval|runs =/{r=r" "$0} END{print l": "s r}'
done
echo "done at $(date -u +%FT%TZ)"
