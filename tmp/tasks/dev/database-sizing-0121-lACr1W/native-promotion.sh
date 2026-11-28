#!/bin/sh
set -eu

pg=/usr/lib/postgresql/16/bin
root=/scratch/promotion
source_port=55411
replica_port=55412
rows=${FIXTURE_ROWS:-1100000}
source_buffers=${SOURCE_BUFFERS:-768MB}
replica_buffers=${REPLICA_BUFFERS:-3276MB}
expected_limit=${EXPECTED_LIMIT_BYTES:-12884901888}
export LC_ALL=C

pg_user() {
    runuser -u postgres -- "$@"
}

stop() {
    if [ -e "$root/$1/postmaster.pid" ]; then
        pg_user "$pg/pg_ctl" -D "$root/$1" -w -t 25 -m fast stop >/dev/null 2>&1 || true
    fi
}

cleanup() {
    stop replica
    stop source
}
trap cleanup EXIT

sql() {
    socket=$1
    port=$2
    shift 2
    pg_user "$pg/psql" -X -q -A -t -v ON_ERROR_STOP=1 -h "$root/$socket-socket" \
        -p "$port" -U postgres -d postgres "$@"
}

start() {
    data=$1
    buffers=$2
    port=$3
    pg_user "$pg/pg_ctl" -D "$root/$data" -l "$root/$data.log" -w -t 40 \
        -o "-p $port -c listen_addresses='' -c unix_socket_directories=$root/$data-socket \
          -c shared_preload_libraries=timescaledb -c shared_buffers=$buffers -c work_mem=4MB \
          -c max_connections=546 -c max_parallel_workers=8 -c max_worker_processes=16 \
          -c max_wal_senders=10 -c hot_standby=on" start >&2
}

test "$(cat /sys/fs/cgroup/memory.max)" = "$expected_limit"
mkdir "$root"
mkdir "$root/source-socket" "$root/replica-socket" "$root/source" "$root/replica"
chmod 0700 "$root" "$root/source" "$root/replica"
chown -R postgres:postgres "$root"
pg_user "$pg/initdb" -D "$root/source" --no-instructions --no-sync \
    --locale=C --encoding=UTF8 --auth-local=trust --auth-host=reject >&2
printf 'local replication postgres trust\n' >> "$root/source/pg_hba.conf"
start source "$source_buffers" "$source_port"
test "$(sql source "$source_port" -c 'SELECT pg_is_in_recovery()')" = f
identity=$(sql source "$source_port" -c 'SELECT system_identifier FROM pg_control_system()')
sql source "$source_port" -v rows="$rows" <<'SQL'
CREATE EXTENSION timescaledb VERSION '2.17.2';
CREATE EXTENSION pg_prewarm;
CREATE TABLE telemetry (time timestamptz NOT NULL, seq bigint NOT NULL, payload text NOT NULL);
ALTER TABLE telemetry ALTER COLUMN payload SET STORAGE PLAIN;
SELECT create_hypertable('telemetry', 'time', chunk_time_interval=>interval '1 day');
INSERT INTO telemetry
SELECT timestamptz '2026-01-01 UTC' + n * interval '1 second', n, repeat(md5(n::text), 32)
FROM generate_series(1, :rows) AS points(n);
CHECKPOINT;
SQL
table_bytes=$(sql source "$source_port" -c "SELECT hypertable_size('telemetry')")
pg_user "$pg/pg_basebackup" -w -X stream -R -D "$root/replica" \
    -d "host=$root/source-socket port=$source_port user=postgres" >&2
start replica "$replica_buffers" "$replica_port"
test "$(sql replica "$replica_port" -c 'SELECT system_identifier FROM pg_control_system()')" = "$identity"
test "$(sql replica "$replica_port" -c 'SELECT pg_is_in_recovery()')" = t
test "$(sql replica "$replica_port" -c "SELECT extversion FROM pg_extension WHERE extname='timescaledb'")" = 2.17.2
test "$(sql replica "$replica_port" -c 'SHOW shared_buffers')" = "$replica_buffers"
if sql replica "$replica_port" -c "INSERT INTO telemetry VALUES ('2026-02-01',0,'standby')" \
    > "$root/rejected.log" 2>&1; then
    echo 'The fixture standby accepted a write.' >&2
    exit 1
fi
grep -qi 'read-only transaction' "$root/rejected.log"
sql source "$source_port" -c "INSERT INTO telemetry VALUES ('2026-02-01',0,'wal canary')"
source_lsn=$(sql source "$source_port" -c 'SELECT pg_current_wal_flush_lsn()')
for attempt in $(seq 1 30); do
    ready=$(sql replica "$replica_port" -c "SELECT pg_last_wal_replay_lsn() >= '$source_lsn'::pg_lsn")
    test "$ready" != t || break
    sleep 1
done
test "$ready" = t
test "$(sql replica "$replica_port" -c 'SELECT count(*) FROM telemetry WHERE seq=0')" = 1

pg_user "$pg/pg_ctl" -D "$root/source" -w -t 25 -m fast stop >&2
test ! -e "$root/source/postmaster.pid"
pg_user "$pg/pg_ctl" -D "$root/replica" -w -t 40 promote >&2
test "$(sql replica "$replica_port" -c 'SELECT pg_is_in_recovery()')" = f
sql replica "$replica_port" -c "INSERT INTO telemetry VALUES ('2026-02-02',-1,'promoted canary')"
prewarmed=$(sql replica "$replica_port" -c "SELECT sum(pg_prewarm(chunk)) FROM show_chunks('telemetry') AS chunk")
read_count=$(sql replica "$replica_port" -c 'SELECT count(*) FROM telemetry')
test "$read_count" = "$((rows + 2))"
test "$(sql replica "$replica_port" -c 'SELECT count(*) FROM telemetry WHERE seq=-1')" = 1
test "$(sql replica "$replica_port" -c 'SHOW listen_addresses')" = ''
test "$(awk '$1=="oom" {print $2}' /sys/fs/cgroup/memory.events)" = 0
test "$(awk '$1=="oom_kill" {print $2}' /sys/fs/cgroup/memory.events)" = 0
peak=$(cat /sys/fs/cgroup/memory.peak)
printf '{"qualified":true,"postgres":"16","timescaledb":"2.17.2","fixtureRows":%s,"postPromotionRows":%s,"tableBytes":%s,"prewarmedBlocks":%s,"memoryLimitBytes":%s,"memoryPeakBytes":%s,"oomEvents":0,"walCanary":true,"sourceFenced":true,"promotedWrite":true}\n' \
    "$rows" "$read_count" "$table_bytes" "$prewarmed" "$expected_limit" "$peak"
