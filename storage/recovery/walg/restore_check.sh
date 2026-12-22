#!/bin/sh
# Restore one WAL-G base backup in a scratch volume, replay every archived WAL segment after it,
# and write what the restored server shows. The monthly retention CronJob runs this script
# between its plan and purge steps, in an image with the server version of the database.
# The restored server reads only our minimal configuration: no archive, no listener, and a
# restore_command that only fetches. So the check never writes to the archive or the database.
#
# Environment:
#   RESTORE_WORK       directory that holds check-backup (input) and restore.txt (output)
#   RESTORE_SCRATCH    scratch directory for the data directory. The script first removes the
#                      files that an earlier run left there.
#   RESTORE_PG_BIN     directory with postgres, pg_ctl, pg_isready, and psql
#   RESTORE_WALG       wal-g binary (default: wal-g)
#   RESTORE_PRELOAD    shared_preload_libraries of the restored server (default: none)
#   RESTORE_SUPERUSER  role for the queries (default: postgres)
#   WALG_* and AWS_*   the archive settings of the receiver
#
# restore.txt holds key=value lines: backup, redo_done (the WAL position where the replay
# ended), last_transaction, timeline, one database=<name> relations=<count> line for each
# database, and result=ok as the last line. The purge step reads it.
set -eu

work=${RESTORE_WORK:?}
scratch=${RESTORE_SCRATCH:?}
bin=${RESTORE_PG_BIN:?}
walg=${RESTORE_WALG:-wal-g}
preload=${RESTORE_PRELOAD:-}
superuser=${RESTORE_SUPERUSER:-postgres}

backup=$(cat "${work}/check-backup")
data="${scratch}/pgdata"
socket="${scratch}/socket"
log="${scratch}/postgres.log"
conf="${scratch}/restore.conf"
out="${work}/restore.txt"
rm -f "$out" "${out}.partial"

note() {
	printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*"
}
fail() {
	note "$*"
	exit 1
}

# Stop the restored server when the script ends early, so it never outlives the check.
server=
stop_server() {
	if [ -n "$server" ] && kill -0 "$server" 2>/dev/null; then
		"${bin}/pg_ctl" -D "$data" -m fast -w stop >/dev/null 2>&1 || kill "$server" 2>/dev/null || true
	fi
}
trap stop_server EXIT

# The scratch claim stays between runs. A failed run leaves its files, and a full backup needs
# an empty data directory, so remove only the files that this script writes.
rm -rf "$data" "$socket" "$log" "$conf" "${scratch}/pg_hba.conf" "${scratch}/pg_ident.conf"

note "fetch ${backup}"
"$walg" backup-fetch "$data" "$backup"
chmod 0700 "$data"
mkdir -p "$socket"
chmod 0700 "$socket"
# The backup's own configuration can name certificates, archives, and hosts of the database.
rm -f "${data}/standby.signal" "${data}/postmaster.pid"
if [ -f "${data}/postgresql.auto.conf" ]; then
	mv "${data}/postgresql.auto.conf" "${data}/postgresql.auto.conf.from-backup"
fi
: >"${data}/recovery.signal"
printf 'local all all trust\n' >"${scratch}/pg_hba.conf"
: >"${scratch}/pg_ident.conf"
cat >"$conf" <<EOF
listen_addresses = ''
unix_socket_directories = '${socket}'
hba_file = '${scratch}/pg_hba.conf'
ident_file = '${scratch}/pg_ident.conf'
shared_preload_libraries = '${preload}'
archive_mode = off
hot_standby = off
restore_command = '${walg} wal-fetch "%f" "%p"'
recovery_target_timeline = 'latest'
shared_buffers = 256MB
max_wal_size = 1GB
max_connections = 20
max_parallel_workers_per_gather = 0
logging_collector = off
EOF

note "replay from ${backup}"
"${bin}/postgres" -D "$data" -c "config_file=${conf}" >"$log" 2>&1 &
server=$!
polls=0
# The server refuses connections until the replay reaches the end of the archive and it
# leaves recovery. pg_isready exits 0 only then.
until "${bin}/pg_isready" -q -h "$socket" -U "$superuser" -d postgres; do
	if ! kill -0 "$server" 2>/dev/null; then
		tail -n 40 "$log"
		fail "the server stopped during the replay"
	fi
	polls=$((polls + 1))
	if [ $((polls % 60)) -eq 0 ]; then
		note "$(grep -c 'restored log file' "$log" || true) segments replayed"
	fi
	sleep 10
done
note "the server left recovery"

redo_done=$(sed -n 's/.*redo done at \([0-9A-F]*\/[0-9A-F]*\).*/\1/p' "$log" | tail -n 1)
last_transaction=$(sed -n 's/.*last completed transaction was at log time \(.*\)$/\1/p' "$log" | tail -n 1)
query() {
	"${bin}/psql" -X -A -t -v ON_ERROR_STOP=1 -h "$socket" -U "$superuser" -d "$1" -c "$2" </dev/null
}
# A failed query fails the check. A database that the restore image cannot open, for example
# for a missing locale, must not pass as a database with no relations.
in_recovery=$(query postgres 'SELECT pg_is_in_recovery()') ||
	fail "the restored server refused a query"
[ "$in_recovery" = f ] || fail "the restored server is still in recovery"
timeline=$(query postgres 'SELECT timeline_id FROM pg_control_checkpoint()') ||
	fail "the restored server refused a query"
databases=$(query postgres "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate ORDER BY 1") ||
	fail "the restored server refused a query"
{
	printf 'backup=%s\n' "$backup"
	printf 'redo_done=%s\n' "$redo_done"
	printf 'last_transaction=%s\n' "$last_transaction"
	printf 'segments=%s\n' "$(grep -c 'restored log file' "$log" || true)"
	printf 'in_recovery=%s\n' "$in_recovery"
	printf 'timeline=%s\n' "$timeline"
} >"${out}.partial"
while IFS= read -r database; do
	relations=$(query "$database" 'SELECT count(*) FROM pg_class') ||
		fail "database ${database} does not open"
	case "$relations" in
	'' | *[!0-9]*) fail "database ${database} gave no relation count" ;;
	esac
	printf 'database=%s relations=%s\n' "$database" "$relations" >>"${out}.partial"
done <<DATABASES
${databases}
DATABASES
"${bin}/pg_ctl" -D "$data" -m fast -w stop >/dev/null
printf 'result=ok\n' >>"${out}.partial"
mv "${out}.partial" "$out"
rm -rf "$data"
note "restore check passed"
cat "$out"
