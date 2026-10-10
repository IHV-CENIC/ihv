# Alert-audit history query: October 9

The maintained operator query now defaults to the independent archive. It also selects retained
Map history explicitly. The archive check passed. Map history qualification remains open after
one query timeout and one bounded index migration failure.

The shell entry point delegates to `k8s.alert_delivery_audit_query`. One owner keeps the SQL,
source selection, read-only session, deadlines, and complete JSON Lines output. The original 14
fields, received-time ordering, timestamp filter, and row limit remain. A frozen comparison
verified the original legacy SQL. Namespace, timestamp, and limit environment defaults remain.
An explicit database-resource override retains the original `postgis` and `psql` transport.

Each current source uses its existing API image and shared PostgreSQL connection owner.
Verified TLS stays required. The archive uses its existing non-superuser identity. Map uses its
existing application identity, which has superuser status. No new identity or grants were
added. Fixed SQL runs in a read-only transaction. Database credentials stay inside the Pod. The
connection limit is five seconds. The SQL limit is 20 seconds. The client limit is 35 seconds.

## Live checks

The archive query with `--limit 1000` returned 377 complete rows in 1.135 seconds. It returned
16 prepared records and 361 records with SMTP acceptance status. These are existing archive
records. This slice sent no email and added no synthetic record. Prepared qualification records
remain separate from actual SMTP acceptance. Acceptance does not prove inbox delivery.

The first Map attempt failed because the new adapter applied the archive role guard to the
existing Map identity. The corrected adapter applies that guard only to the archive. Tests
exercise both installed identity contracts.

The corrected Map query with `--source map-history --limit 1000` failed after 21.922 seconds.
PostgreSQL canceled its statement at the 20-second limit. The command emitted no partial rows.
A bounded plan check found a sort by `received_at` after the existing index on `observed_at`.
The table occupies about 3.7 GB. The received-time partial index was absent.

## Bounded index migration

Both review axes accepted one guarded `CREATE INDEX CONCURRENTLY` candidate before execution.
The Job required the current database system identifier, writer role, absent index, and
migration lock. It used the existing Map API image, credential references, and public CA. Its
SQL deadline was 180 seconds. Its Job deadline was 300 seconds with no retry.

The Job UID is `dd86e3e7-ee81-4b0e-95bd-8df9a6fb0412`. The Pod UID is
`42fa275d-aa00-407d-9c88-05be1eef3491`. It started at 00:51:49 UTC on October 10 and exited at
00:54:49 UTC with a statement timeout. Its terminal Job state is Failed. One read-only metadata
check found the new index invalid, not ready, and zero bytes. No migration session remained.
The database system identifier still matched `7636818931317841955`, and the source remained
writer.

The index is `chirpstack.chirpstack_alert_delivery_received_idx`. Its definition is a nonunique
B-tree on `received_at DESC`, restricted to `event_type = 'alert_delivery'`. It remains in
place. No automatic drop or duplicate migration was attempted. The timeout cause remains
unknown. The plan mismatch supports the repair candidate. It does not prove that the index will
resolve the original query timeout.

Normal UID and resource-version guarded cleanup removed the failed Job and Pod after their logs
and terminal states were saved. Both resources are absent. Original controllers, connection
settings, and the Map Service remain unchanged. No claims were mounted, changed, or deleted by
this slice.

## Validation and installer test repair

All 35 query and deployment cases passed. The first aggregate stopped after 3421 passing main
tests and 30 skips. Its installed-nightly-payload test tried to download boto3 while PyPI name
resolution failed. The failure and its warnings remain in the evidence.

That test now records the installer dependency request through a test-only transport.
Package-index access stays disabled. Both copied CLIs still run through the real repository
Python environment from outside the checkout. This preserves the installed import checks.
Production installation, dependency provisioning, and SDK versions remain unchanged. All 56
focused query, deployment, installer, and reconciliation cases passed with warnings as errors.
The second aggregate stopped during early pytest without a completion result. Its process
handle was absent. The resumed `direnv exec . make lint build test` aggregate passed on
October 10. It passed 4800 main tests and 148 Dagster tests, with 38 documented skips. Lint,
types, builds, JavaScript, and shell checks also passed. Optional numeric coverage was not
measured. The optional coverage tool is not installed.

## Remaining work

Complete the received-time index migration on the verified active Map writer. Inspect the
retained invalid index before a guarded repair. Use an execution budget suitable for the
recorded table size. Require a valid, ready index and its exact definition. Repeat the exact
failed 1000-row query and inspect its plan. Keep the query deadlines and output contract. Do
other migration work while a bounded Job runs. Do not investigate transient nodes or restart a
Job merely because a client observation expires.

The parent backup/history task remains open. The initial three regional archives passed
isolated native restore in the earlier recovery record. Fresh October 9 encrypted archives
passed private readback in all three regions. This slice performed no new archive restore.
Production outage, new-image archive restore, key escrow, retention pruning, and shutdown of an
unreachable writer remain separate gates.

See the [query guide](../../../../k8s/monitoring/README.md#alert-delivery-audit),
[recovery procedure](../../../../k8s/monitoring/alert-audit-failover.md), and
[scheduled backup record](alert-audit-natural-2026-10-09.md).

Evidence: `/Users/josephording/Downloads/ihv-health-evidence/2026-10-09-alert-audit-history`.
