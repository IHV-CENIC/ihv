# Retained Map audit history index repair

## Result

The guarded repair completes in 567.971 seconds. The rebuilt index is valid and ready. The
original 1000-row query passes in 2.765 seconds with unchanged fields and deadlines. This
closes the index migration and both-source history maintenance tasks. Original outage,
unreachable-writer fencing, key escrow, and aged-pair pruning remain separate gates.

The [original history record](alert-audit-history-2026-10-09.md) retains the failed query and
first concurrent index build. The new
[repair SQL](../../../../k8s/monitoring/alert-delivery-history-reindex.sql) rebuilds only
`chirpstack.chirpstack_alert_delivery_received_idx` outside a transaction.

## Guards

The preflight identifies database system `7636818931317841955` and a writable primary. Index
OID `167423` is invalid, not ready, zero bytes, and has the exact recorded definition. The
table contains 3,692,634,112 bytes. PostgreSQL reports version 18.6. No prior migration session
or competing index operation remains.

The source Deployment, Service, connection ConfigMap, and CNPG Cluster identities and complete
specifications match immediately before submission. The repair uses the existing immutable Map
API image and its existing database identity. It adds no grants, identities, or source
configuration. Verified TLS and the current CA remain required.

The program acquires its migration advisory lock before checking database and index state. It
rejects competing operation state or any other index with the same name prefix. It uses 64 MB
maintenance memory and one parallel maintenance worker. The repair Job has no API token, PVC,
archive, or SMTP mount. Both resource requests equal their limits.

[PostgreSQL 18 documentation](https://www.postgresql.org/docs/18/sql-reindex.html) permits
`REINDEX INDEX CONCURRENTLY` for an invalid index. The command preserves normal table writes. A
failure can leave temporary repair indexes. Preserve their metadata instead of automatically
removing them or restarting the migration.

## Execution and review

Job UID `94bc8822-852a-47ba-8655-4b323f0f9e6e` owns the single repair attempt. Pod UID
`33dadf5b-57c5-43a0-b094-04d5a78c8c2e` passes all recorded start guards. The initial log
records the exact invalid index and database identity.

The pre-execution Intent review finds no blocker. Standards review identifies a lock-order
race. The program now acquires its advisory lock before checking index state. The corrected
immutable operation packet passes Standards review and server dry-run. Its SHA-256 is
`addb754c91d4fd135a306575119f9b617e214c06d2d1cf105063f120f7f0679e`.

The focused audit query, recovery, backup, and manifest suite passes 127 tests. An initial
invocation names a nonexistent test file and runs no tests. The corrected invocation uses
repository-discovered paths and completes successfully.

## Completion proof

The rebuilt index has OID `167446`, 57,344 bytes, and the exact original definition. Its
comment names owned Pod UID `33dadf5b-57c5-43a0-b094-04d5a78c8c2e`. No temporary repair index
or migration session remains.

The original query returns all 1000 rows with exactly 14 fields and descending received time.
Its saved statuses are 997 `smtp-accepted` and three `prepared` records. These are existing
stored records. This check sends no email and creates no new audit row.

`EXPLAIN ANALYZE` uses `chirpstack_alert_delivery_received_idx` without a Sort node. Its server
execution takes 18.973 milliseconds. CLI transport takes 2.765 seconds. The one-row and
exact-since checks each return the expected newest row. A future-since query returns no rows.
The archive query returns 381 rows in 1.448 seconds. All cases use the unchanged 20-second SQL
and 35-second client limits.

All source Deployment, Service, connection ConfigMap, and CNPG Cluster identities and complete
specifications match the task baseline. The terminal repair Job and Pod records are retained.
Normal UID and resource-version guarded deletion removes only that Job and its Pod. Both are
absent. The index remains in the database.

The warning-strict aggregate `direnv exec . make lint build test` passes 4,800 main tests and
148 Dagster tests, with 38 documented skips. The first aggregate attempt stops on formatting in
the two new records and changed TODO text. Scoped formatting fixes those files before the
successful rerun. Optional numeric coverage does not run because no runtime Python branch
changes.

The [fresh scheduled archive restores](alert-audit-fresh-restore-2026-10-10.md) pass while this
repair runs. They qualify different data from retained Map history. No email is sent.

Private evidence is retained under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-map-audit-index-repair`.
Production outage, unreachable-writer fencing, key escrow, and retention remain separate gates.
