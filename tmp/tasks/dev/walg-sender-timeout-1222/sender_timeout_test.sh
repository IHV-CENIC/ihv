#!/usr/bin/env bash
# Test whether WAL-G wal-receive can ask for its own wal_sender_timeout.
#
# Runs inside the ihv-wal-g image as user 26, with no production database. A local
# PostgreSQL server sets wal_sender_timeout to 2 s. For each case, wal-g wal-receive streams
# to a local folder. We stop the wal-g process for 15 s and then continue it. A walsender that
# still uses 2 s ends the stream. A walsender that took 60 s from the connection keeps it.
#
# Cases:
#   control   no option, so the stream must end
#   pgoptions PGOPTIONS="-c wal_sender_timeout=60s"
#   service   PGSERVICEFILE with options=-c wal_sender_timeout=60s
#   control2  no option again, so the server setting did not change
set -u
W=/work
export PATH="$PATH:/usr/lib/postgresql/18/bin"
export PGHOST="$W/sock" PGPORT=5432 PGUSER=postgres PGDATABASE=postgres
mkdir -p "$W/sock" "$W/store"

echo "== versions"
wal-g --version 2>&1 | head -1
postgres --version

initdb -D "$W/pg" -U postgres --auth=trust > "$W/initdb.log" 2>&1 || { cat "$W/initdb.log"; exit 1; }
cat >> "$W/pg/postgresql.conf" << EOF
listen_addresses = ''
unix_socket_directories = '$W/sock'
wal_sender_timeout = 2s
log_replication_commands = on
EOF
pg_ctl -D "$W/pg" -l "$W/pg.log" -w start > /dev/null || { cat "$W/pg.log"; exit 1; }

echo "== server value and libpq per-connection value"
psql -XAtc "show wal_sender_timeout"
PGOPTIONS="-c wal_sender_timeout=60s" psql -XAt "replication=true" -c "SHOW wal_sender_timeout"

# Write WAL all the time, and switch the segment every 10 s.
(
  psql -Xqc "create table t (x int)"
  n=0
  while true; do
    psql -Xqc "insert into t select generate_series(1, 2000)" > /dev/null 2>&1
    n=$((n + 1))
    [ $((n % 10)) -eq 0 ] && psql -XAtqc "select pg_switch_wal()" > /dev/null 2>&1
    sleep 1
  done
) &
writer=$!

printf '[walg]\noptions=-c wal_sender_timeout=60s\n' > "$W/pg_service.conf"

sender_pid() {
  psql -XAtc "select pid from pg_stat_replication where state = 'streaming' limit 1"
}

run_case() {
  local name=$1
  shift
  local before after alive spid spid2 wpid
  before=$(grep -c "replication timeout" "$W/pg.log")
  mkdir -p "$W/store/$name"
  env WALG_FILE_PREFIX="$W/store/$name" WALG_SLOTNAME="walg_$name" \
    WALG_COMPRESSION_METHOD=lz4 GOMAXPROCS=1 "$@" \
    wal-g wal-receive > "$W/walg-$name.log" 2>&1 &
  wpid=$!
  spid=""
  for _ in $(seq 1 60); do
    spid=$(sender_pid)
    [ -n "$spid" ] && break
    sleep 1
  done
  sleep 5
  kill -STOP "$wpid"
  sleep 15
  kill -CONT "$wpid"
  sleep 5
  alive=no
  kill -0 "$wpid" 2> /dev/null && alive=yes
  spid2=$(sender_pid)
  after=$(grep -c "replication timeout" "$W/pg.log")
  echo "result case=$name walg_alive=$alive sender_before=${spid:-none}" \
    "sender_after=${spid2:-none} new_timeouts=$((after - before))"
  kill "$wpid" 2> /dev/null
  wait "$wpid" 2> /dev/null
  for _ in $(seq 1 30); do
    [ -z "$(psql -XAtc 'select pid from pg_stat_replication limit 1')" ] && break
    sleep 1
  done
  psql -XAtqc "select pg_drop_replication_slot('walg_$name')" > /dev/null 2>&1
  echo "-- wal-g log tail for $name"
  tail -4 "$W/walg-$name.log"
}

echo "== cases"
run_case control
run_case pgoptions PGOPTIONS="-c wal_sender_timeout=60s"
run_case service PGSERVICEFILE="$W/pg_service.conf" PGSERVICE=walg
run_case control2

kill "$writer" 2> /dev/null
echo "== server log lines"
grep -E "replication timeout|wal_sender_timeout|START_REPLICATION|IDENTIFY_SYSTEM" "$W/pg.log" | tail -20
pg_ctl -D "$W/pg" -m fast stop > /dev/null
echo "== done"
