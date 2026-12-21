#!/usr/bin/env bash
# Capture Redis and both MQTT persistence files without stopping live services.
set -euo pipefail
export PATH="/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"
export LC_ALL=C
umask 077

recipient="$HOME/.config/ihv/archive-backup/recipient.txt"
recipient_sha=ec201459cd413cd0498c4405b747a3757d36e06912749680a3a87e8b1a0e1dc6
backup_root="$HOME/Library/Application Support/IHV/service-state-backups"
s3_dir=nrp:ihv-cenic/_backups/chirpstack_state
lock_file="$HOME/Library/Application Support/IHV/chirpstack-service-state-backup.lock"
state_file="$HOME/Library/Application Support/IHV/chirpstack-service-state-backup-state.json"
script_dir="$(cd "$(dirname "$0")" && pwd)"
part_file=

mkdir -p "$(dirname "$lock_file")"
record_exit() {
    local result="$1"
    trap - EXIT
    set +e
    if [[ -n "$part_file" ]]; then
        rm -f -- "$part_file"
    fi
    if [[ "$result" -ne 0 ]]; then
        python3 "$script_dir/write-chirpstack-backup-state.py" failing "$state_file" "$result"
        echo "Encrypted ChirpStack service-state backup failed with exit code $result at $(date -u +%Y-%m-%dT%H:%M:%SZ)." >&2
    fi
    exit "$result"
}
trap 'record_exit "$?"' EXIT

if [[ "$#" -ne 0 ]]; then
    echo "Usage: $0" >&2
    exit 2
fi
if [[ "${IHV_SERVICE_STATE_BACKUP_LOCK_HELD:-0}" != 1 ]]; then
    export IHV_SERVICE_STATE_BACKUP_LOCK_HELD=1
    lockf -t 0 "$lock_file" "$0"
    exit 0
fi
actual_recipient_sha="$(shasum -a 256 "$recipient" | awk '{print $1}')"
[[ "$actual_recipient_sha" == "$recipient_sha" ]] || {
    echo "Unexpected ChirpStack backup recipient." >&2
    exit 1
}
echo "ChirpStack service-state backup started at $(date -u +%Y-%m-%dT%H:%M:%SZ)."

capture_redis() {
    local container=chirpstack-docker-redis-1
    local previous_save response info last_save
    previous_save="$(docker exec "$container" redis-cli LASTSAVE | tr -d '\r')"
    response="$(docker exec "$container" redis-cli BGSAVE | tr -d '\r')"
    [[ "$response" == 'Background saving started' || "$response" == 'Background saving scheduled' ]] || {
        echo "Redis did not start a background snapshot: $response" >&2
        return 1
    }
    for _ in {1..60}; do
        info="$(docker exec "$container" redis-cli INFO persistence | tr -d '\r')"
        last_save="$(docker exec "$container" redis-cli LASTSAVE | tr -d '\r')"
        if [[ "$last_save" -gt "$previous_save" && "$info" == *$'rdb_bgsave_in_progress:0\n'* && "$info" == *$'rdb_last_bgsave_status:ok\n'* ]]; then
            break
        fi
        sleep 1
    done
    [[ "$last_save" -gt "$previous_save" && "$info" == *$'rdb_bgsave_in_progress:0\n'* && "$info" == *$'rdb_last_bgsave_status:ok\n'* ]] || {
        echo "Redis background snapshot did not finish cleanly." >&2
        return 1
    }
    capture_file "$container" /data/dump.rdb "$file"
}

capture_mosquitto() {
    local container="$1"
    local source=/mosquitto/data/mosquitto.db
    local before_mtime after_mtime
    before_mtime="$(docker exec "$container" stat -c %y "$source")"
    docker kill --signal=SIGUSR1 "$container" >/dev/null
    after_mtime="$before_mtime"
    for _ in {1..120}; do
        after_mtime="$(docker exec "$container" stat -c %y "$source")"
        if [[ "$after_mtime" != "$before_mtime" ]] && ! docker exec "$container" test -e "${source}.new"; then
            break
        fi
        sleep 1
    done
    [[ "$after_mtime" != "$before_mtime" ]] || {
        echo "Mosquitto did not publish a fresh persistence file." >&2
        return 1
    }
    [[ "$(docker inspect "$container" --format '{{.State.Running}}')" == true ]]
    capture_file "$container" "$source" "$file"
}

capture_file() {
    local container="$1" source="$2" destination="$3"
    local raw_sha_before raw_sha_after attempt
    part_file="${destination}.part"
    [[ ! -e "$destination" && ! -e "$part_file" ]] || {
        echo "Backup destination already exists." >&2
        return 1
    }
    # An autosave can replace the source during a long read. Each save renames a complete file
    # into place, so a later read gets a whole snapshot, and its hashes must still match.
    for attempt in 1 2 3; do
        raw_sha_before="$(docker exec "$container" sha256sum "$source" | awk '{print $1}')"
        docker exec "$container" cat "$source" | age -R "$recipient" -o "$part_file"
        raw_sha_after="$(docker exec "$container" sha256sum "$source" | awk '{print $1}')"
        [[ "$raw_sha_before" != "$raw_sha_after" ]] || break
        rm -f -- "$part_file"
        echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $source in $container changed during read $attempt of 3." >&2
        [[ "$attempt" -lt 3 ]] || {
            echo "Source persistence file changed during capture." >&2
            return 1
        }
        sleep 10
    done
    test -s "$part_file"
    chmod 600 "$part_file"
    mv "$part_file" "$destination"
    part_file=
}

components=(redis mosquitto mosquitto_archive)
selected_files=()
receipt_args=()
today="$(date -u +%Y%m%d)"
shopt -s nullglob
for component in "${components[@]}"; do
    if [[ "$component" == redis ]]; then
        directory="$backup_root/redis"
        suffix=rdb
    else
        directory="$backup_root/mosquitto"
        suffix=db
    fi
    mkdir -p "$directory"
    chmod 700 "$directory"
    daily_files=("${directory}/${component}-${today}T"*".${suffix}.age")
    if [[ "${#daily_files[@]}" -eq 0 ]]; then
        stamp="$(date -u +%Y%m%dT%H%M%SZ)"
        file="$directory/$component-$stamp.$suffix.age"
        if [[ "$component" == redis ]]; then
            capture_redis
        elif [[ "$component" == mosquitto ]]; then
            capture_mosquitto chirpstack-docker-mosquitto-1
        else
            capture_mosquitto chirpstack-docker-mosquitto-archive-1
        fi
    else
        file="${daily_files[${#daily_files[@]}-1]}"
    fi
    selected_files+=("$file")
done

# Keep completed local files through a West outage and retry uploads later.
for component in "${components[@]}"; do
    if [[ "$component" == redis ]]; then
        directory="$backup_root/redis"
    else
        directory="$backup_root/mosquitto"
    fi
    for local_file in "$directory"/*.age; do
        name="${local_file##*/}"
        [[ "$name" =~ ^(redis-[0-9]{8}T[0-9]{6}Z\.rdb|mosquitto(_archive)?-[0-9]{8}T[0-9]{6}Z\.db)\.age$ ]] || {
            echo "Unexpected ChirpStack state backup name." >&2
            exit 1
        }
        rclone copyto --immutable --s3-acl private --bwlimit 4M --transfers 1 \
            --s3-upload-concurrency 1 "$local_file" "$s3_dir/$name"
    done
done

for index in "${!components[@]}"; do
    file="${selected_files[index]}"
    name="${file##*/}"
    local_sha="$(shasum -a 256 "$file" | awk '{print $1}')"
    remote_sha="$(rclone cat --bwlimit 4M "$s3_dir/$name" | shasum -a 256 | awk '{print $1}')"
    [[ "$local_sha" == "$remote_sha" ]] || {
        echo "ChirpStack state backup S3 readback differs from the local copy." >&2
        exit 1
    }
    status="$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --head \
        "https://s3-west.nrp-nautilus.io/ihv-cenic/_backups/chirpstack_state/$name")"
    [[ "$status" == 403 ]] || {
        echo "ChirpStack state backup is not confirmed private (HTTP $status)." >&2
        exit 1
    }
    bytes="$(stat -f '%z' "$file")"
    receipt_args+=(--backup "${components[index]}" "$name" "$bytes" "$local_sha")
done

python3 "$script_dir/write-chirpstack-backup-state.py" service-state "$state_file" "${receipt_args[@]}"
python3 "$script_dir/prune-chirpstack-local-backups.py" --apply
python3 "$script_dir/prune-chirpstack-west-s3.py" --apply
echo "Encrypted ChirpStack Redis and MQTT state backups verified."
