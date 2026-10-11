#!/bin/bash
# Weekly check that selected metadata snapshots can start a local InfluxDB.
# SNAP_POOLS selects space-separated backup roots. Scratch data is local only.
# This does not restore time-series shards or prove full data recovery.
#
# A backup is only real if it has been restored. This boots a throwaway influxd
# against the newest metadata snapshot, in a scratch directory, and asserts that
# the org, buckets, users and tokens all come back. It never touches the live
# primary or the standby.
set -uo pipefail

FAILED=0
note() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }
bad()  { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) PROBLEM: $*"; FAILED=1; }

WORK=""
PID=""
cleanup() {
  if [ -n "$PID" ]; then
    kill -9 "$PID" 2>/dev/null || true
    wait "$PID" 2>/dev/null || true
    PID=""
  fi
  if [ -n "$WORK" ]; then rm -rf "$WORK"; WORK=""; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
read -r -a POOLS <<< "${SNAP_POOLS-/snap-cephfs /snap-central}"
if [ "${#POOLS[@]}" -eq 0 ]; then
  bad "SNAP_POOLS must select at least one backup root"
  exit 1
fi
for POOL in "${POOLS[@]}"; do
  cleanup
  note "=== drill against $POOL ==="
  LATEST=$(find "$POOL/meta" -mindepth 1 -maxdepth 1 -type d -name '*Z' 2>/dev/null | sort | tail -1)
  if [ -z "$LATEST" ]; then bad "$POOL: no metadata snapshots"; continue; fi
  if [ ! -f "$LATEST/OK" ]; then bad "$POOL: newest snapshot has no OK marker"; continue; fi
  note "using $LATEST"

  WORK=$(mktemp -d) || { bad "$POOL: cannot create scratch directory"; continue; }
  gzip -dc "$LATEST/kv.gz"  > "$WORK/influxd.bolt"   || { bad "$POOL: kv.gz unreadable";  continue; }
  gzip -dc "$LATEST/sql.gz" > "$WORK/influxd.sqlite" || { bad "$POOL: sql.gz unreadable"; continue; }

  NZ=$(tr -d '\0' < "$WORK/influxd.bolt" | wc -c)
  note "bolt $(wc -c < "$WORK/influxd.bolt") bytes, $NZ non-zero"
  [ "$NZ" -gt 1024 ] || { bad "$POOL: bolt is effectively zeroed"; continue; }

  TMPDIR="$WORK" \
  INFLUXD_BOLT_PATH="$WORK/influxd.bolt" \
  INFLUXD_SQLITE_PATH="$WORK/influxd.sqlite" \
  INFLUXD_ENGINE_PATH="$WORK/engine" \
  INFLUXD_HTTP_BIND_ADDRESS=127.0.0.1:8099 \
  influxd --no-tasks --reporting-disabled > "$WORK/influxd.log" 2>&1 &
  PID=$!

  UP=0
  for _ in $(seq 1 30); do
    if grep -q "msg=Listening" "$WORK/influxd.log" 2>/dev/null; then UP=1; break; fi
    if grep -qiE "Failed opening bolt|invalid database" "$WORK/influxd.log" 2>/dev/null; then break; fi
    sleep 2
  done

  if [ "$UP" != "1" ]; then
    bad "$POOL: restored influxd did not start"
    tail -3 "$WORK/influxd.log"
  else
    ORGS=$(influx org list    --host http://localhost:8099 2>/dev/null | tail -n +2 | wc -l)
    USERS=$(influx user list  --host http://localhost:8099 2>/dev/null | tail -n +2 | wc -l)
    AUTHS=$(influx auth list  --host http://localhost:8099 2>/dev/null | tail -n +2 | wc -l)
    BUCKS=$(influx bucket list --host http://localhost:8099 --org "$INFLUX_ORG" 2>/dev/null | tail -n +2 | wc -l)
    note "recovered: orgs=$ORGS users=$USERS tokens=$AUTHS buckets=$BUCKS"
    [ "$ORGS"  -ge 1 ] || bad "$POOL: no orgs recovered"
    [ "$USERS" -ge 1 ] || bad "$POOL: no users recovered"
    [ "$AUTHS" -ge 1 ] || bad "$POOL: no tokens recovered"
    [ "$BUCKS" -ge 2 ] || bad "$POOL: expected at least 2 buckets, got $BUCKS"
  fi

  cleanup
done

if [ "$FAILED" != "0" ]; then
  note "RESTORE DRILL FAILED - backups are not provably restorable"
  exit 1
fi
note "metadata restore drill passed on ${#POOLS[@]} selected pool(s)"
