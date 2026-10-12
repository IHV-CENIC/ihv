# ChirpStack PostgreSQL 18 upgrade

Production now runs PostgreSQL 18.6 with ChirpStack 4.19.2. All 40 frozen tables, sequence
states, roles, and password hashes match before writer release. The UI returns HTTP 200. Fresh
native traffic stores 22 application events and 35 gateway frames. Every fresh raw payload hash
matches. Archive and replay are healthy, with no new client log errors. This completes the
database upgrade, not the remaining regional outage proof.

## Qualified complete input

PostgreSQL 18.6 remains the latest stable release on the
[official release page](https://www.postgresql.org/). PostgreSQL 19 remains beta. ChirpStack
requires PostgreSQL 13 or newer according to its
[requirements](https://www.chirpstack.io/docs/chirpstack/requirements.html). The existing
official ARM64 image and previously qualified ChirpStack 4.19.2 runtime are reused. No image
build runs on either Mac.

Fresh exported PostgreSQL 14.18 snapshots cover all 25 core and 15 archive tables. Each
complete custom dump and its complete source row proof share the same exported snapshot. An
isolated PostgreSQL 18.6 restore matches every full ordered row SHA-256. Database locale,
owners, effective permissions, live column order, indexes, and constraints match. The source
database keeps running throughout qualification.

The first attempt assumes all archive tables use `public` and fails its table-count guard.
Eight archive tables use another schema. The corrected query includes every application schema.
The next comparison retains physical column gaps after dropped columns and fails its catalog
guard. Dump/restore keeps live column order while removing those gaps. The remaining catalog
differences are explicit default grants versus equivalent null defaults. The corrected
comparison normalizes only those default grants. It preserves every other permission check and
all row hashes. The final native qualification exits zero on the same retained fixture and
snapshots. No content mismatch or node investigation follows these direct corrections.

Private source status, failed receipts, dump inventories, scripts, and complete proof files
reach an independent workstation before fixture shutdown. Byte lengths and hashes match. The
qualification database stops with exit zero. Its temporary volume remains until final cleanup.

## Cutover controls

The operation stops only ChirpStack, the local archive, and replay. It rejects unexpected
source database clients before setting PostgreSQL 14 read-only. Fresh frozen dumps retain all
roles, passwords, owners, and permissions. Every table row and all sequence values receive
complete source and destination checks. The existing recipient encrypts both dumps and the role
file before the old database changes. The old PostgreSQL 14 volume remains intact.

A separate volume receives the complete PostgreSQL 18.6 restore. The staging database has no
network or published port. All 40 table proofs, catalogs, sequence values, and role/password
hashes must match before cutover. Both PostgreSQL processes stop with exit zero. The installed
Compose changes only the PostgreSQL image, data mount, and new volume declaration. The source
archive overlay, credentials, application configuration, and other services remain intact. The
new production server must match its image, version, volume, roles, catalogs, and sequences.
The original three writer container IDs then resume.

Work has a 900-second deadline. Pre-release rollback has a separate 300-second budget. Rollback
tracks attempted stops before commands and verifies original identities before resume. It
retains a failed rollback stop, then verifies the original image, volume, and version. Only a
verified PostgreSQL 14 recovery can clear its read-only fence and resume clients. Once writers
resume on PostgreSQL 18, rollback to the old volume is prohibited. Forward recovery must
preserve new PostgreSQL 18 writes.

The first cutover stops on an invalid role-inventory column before any database replacement.
Its bounded rollback verifies PostgreSQL 14, clears read-only mode, and resumes all three
writers. The corrected query reads global role settings from `pg_db_role_setting`. Actual query
controls pass on both PostgreSQL 14.18 and 18.6. The changed cutover keeps the failed attempt
and its successful rollback receipt.

The changed native cutover exits zero after 192.5 seconds. Production PostgreSQL starts at the
new volume, and all three original writer IDs resume. The other six service IDs, images, and
start times remain unchanged. Actual remote connections authenticate as the original core and
archive roles. The old PostgreSQL 14 volume remains present with no running consumer. The three
encrypted cutover files pass complete off-host readback and authenticated decryption. Their
decrypted hashes match the exact native restore inputs. No off-host plaintext remains.

Both method review axes clear the final immutable operation. Review fixes address the separate
rollback budget, stop bookkeeping, exact image reference, and error propagation during source
recovery.

## Evidence and remaining scope

Private evidence remains in
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-chirpstack-postgres18/`. The
retained PostgreSQL 14 volume is `chirpstack-docker_postgresqldata`. The PostgreSQL 18 volume
is `chirpstack-docker_postgres18data_20261011`. The existing `.env` and namespace Secret
recovery-key convention remain in use. No new escrow item is required.

Complete original-client continuity, East application recovery during a West outage, and
natural aged regional pruning remain in the existing regional recovery task. Old Dagster report
mirrors remain outside the scope.
