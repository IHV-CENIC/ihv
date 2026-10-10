# PgSTAC catalog migration rehearsal, October 10

The complete catalog restore reaches PgSTAC 0.10.0. STAC 7.1.0 reads every item and collection
object without data changes. This is partial upgrade qualification. Production remains on its
original versions. Both parent migration tasks remain open.

## Complete catalog restore

The verified read-only East source contains seven collections and 212 items. All catalog
partitions reside in `pgstac`. The custom-format schema export contains 338,485 bytes. Its
SHA-256 is `3ce99eb17b5653e1e744c85f81186aaf7661f2c5221ca195e079881dca128949`.

The isolated fixture uses fresh temporary storage, no claim, no Service, no API token, and no
production credential. Its UID is `ac716ff1-14b1-41a1-a627-8b86268d9692`. Its database system
identifier is `7695146412233613323`, distinct from production. Database access uses loopback.
Both operation review axes and server admission pass before creation.

The first restore fails because generated-column functions need the `pgstac,public` search
path. The transaction rolls back. The corrected session header changes no object or row body. A
streamed SQL copy then rejects incomplete JSON. Its local size is 308,113 bytes, while native
archive rendering produces 925,364 bytes. This streamed file is unqualified evidence. Rendering
and executing the SQL entirely inside the fixture succeeds. The archive's native hash matches
before restore. Restored counts are seven and 212.

The export omits owner and privilege replay. The fixture reconstructs the source's
`pgstac_admin` schema and object ownership. The maintained read role remains nonprivileged,
read-only, and a member of `pgstac_read`. No production role changes.

## Migration and API checks

The full upstream migration SQL passes an actual rollback control. The version returns to
0.9.12. The real 0.10.0 CLI then commits the migration but exits 1 during queued maintenance.
The upstream SQL leaves its connection in `pgstac_ingest`. The queue procedure permits the
administrative role. A fresh administrative `pypgstac runqueue` connection exits zero. Preserve
this failure. Qualify the explicit transaction and fresh queue connection before deployment. Do
not grant queue administration to the read or ingest roles to bypass it.

The isolated local API uses backend 7.1.0, core API 7.0.0, and FastAPI 0.141.1. Complete
pagination before and after migration reads all 212 items across eight pages. Every item
matches production after normalizing the fixture origin. The canonical item SHA-256 remains
`7f50a2a1c35fc8b8b4790bff399ddce0ddd160dc4bb84c5b2bc65982401ed2c0`. Every collection object
matches. The collection list changes order. Comparison uses collection identity and rejects
duplicate identities.

The native database exits zero at 21:08:14 UTC after clean shutdown. The local API still
returns 200 at `/` and returns 500 at `/collections`. This qualifies the database dependency of
that route. It does not qualify native Kubernetes readiness or restart recovery.

## Limits and cleanup

The fixture uses locale `C`. Production uses `en_US.utf8`. Complete current catalog reads
match, but source-collation parity remains required. The native API's start-marker wait expires
with exit 124 before restore. The local API check does not qualify that container. The first
log observer misses the ready marker. Fresh native logs establish readiness on the same Pod
before restore. No replacement fixture starts from that observation timeout.

Actual terminal evidence precedes normal guarded Pod deletion. The local API command exits 143
after its guarded stop request. The local port-forward exits 1 after the database stops. No
fixture or local server remains active. The PostGIS physical copies remain unqualified. Keep
full recovery, Map, Dagster, archive, native API, collation, and migration-wrapper gates open.

Source and native evidence are under `/tmp/ihv-stac-response-20261010/`. Retained evidence is
under `/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-pgstac-catalog-rehearsal/`.
