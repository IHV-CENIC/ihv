# Map PostGIS extension rehearsal, October 10

Production remains unchanged. Native SQL confirms PostgreSQL 18.6, PostGIS libraries 3.6.4, and
three PostGIS catalogs at 3.6.3. Both `ihv-cenic` and `template_postgis` need the explicit
extension update. The current writer is `map-postgis-west-recovery-20261002-2` on timeline 5.
Its database system identifier is `7636818931317841955`. West, East, and Pacific stream from
that writer. The Map database contains 12,160,882,367 bytes at preflight.

## Bounded full-copy attempts

The first isolated Pod used the exact production image, existing replication TLS identity, new
temporary storage, and no production claim. Its backup from West started at 20:25:23 UTC. The
native container terminated with exit 143 at 20:35:23 UTC, exactly its ten-minute backup limit.
It never reported a complete or verified backup. No restored database started, and no extension
update ran. Native terminal evidence preceded normal deletion with UID and resource version
guards. The partial copy is not recovery evidence.

The second operation changes both the source and compute region to East. Fresh native SQL
confirms that East is read-only, has the same database identity, and streams from the active
replacement. It has PgSTAC 0.9.12. The operation reads a complete physical copy, including Map,
Dagster, authentication, archived ChirpStack data, and template databases.

Pod `map-postgis-east-extension-copy-20261010` has UID `826f3833-20ef-4784-a3a1-7f925afa5e63`.
It was created at 20:37:46 UTC. Its backup has a 1,200-second hard limit, verification has 180
seconds, and startup has 60 seconds. The Pod has a 3,000-second deadline and cannot restart.
The restored server listens only on localhost. No production claim, Service, writer fence, or
application credential changes.

The same native log follower retains container exit 143 at 20:57:57 UTC. Its backup ran for
exactly twenty minutes. It reported no complete or verified backup and started no restored
server. Actual container termination preceded normal UID and resource-version guarded deletion.
Hold another full copy until a concrete backup-method change. Do not repeat the same transfer
or start a node investigation. Full recovery verification remains required for the PostGIS
update.

## Compressed recovery copy

The prepared PostGIS runner checks full table parity after rollback and commit in both
databases. Consumer readers have a sixty-second wall-clock limit. Both reviews clear these
controls; execution remains pending verified restore startup. Tenant permission does not allow
VolumeSnapshots, and East has no snapshot backup configuration. This alternative requires no
further work in this run; administrator access is not a recovery prerequisite.

The user explicitly confirmed the database upgrade. One changed-method copy starts at 22:06:33
UTC under Pod UID `8cf4badd-62a8-4874-9729-780bde982cd1`. Server gzip compression and
sequential tar output replace the previous uncompressed copy method. The source remains the
same East standby, with verified TLS and the maintained exclusions. Fresh read-only checks
confirm the source identity, recovery state, PgSTAC 0.9.12, default tablespaces, and no active
base backup. Both operation reviews and server admission pass.

The backup has a 1,200-second limit. Complete extraction and full `pg_verifybackup`, including
WAL verification, precede any restored-server startup. The Pod cannot restart and has a
2,400-second deadline. It mounts fresh temporary storage and listens only on localhost after
restore. A single native event and log observer retains progress and actual termination. No
production SQL upgrade runs in this copy operation. Durable backup retention, extension and
PgSTAC migration rehearsals, and consumer parity still precede production changes.

The prepared PgSTAC wrapper closes the migration connection before fresh administrative queue
maintenance. It requires the original-version data receipt even when resuming after a lost
commit reply. A database path and exact Pod UID file bind the SQL endpoint to the owned clone.
Both wrapper reviews and compilation pass. Actual rollback, commit, queue, and consumer checks
remain pending. Tenant permissions also permit native STAC acceptance inside the same temporary
Pod after the database migration. The prepared API check reads every collection and item with
the existing read role. No API attaches before clone and migration qualification.

## Prepared migration gates

The separate SQL transaction updates core, topology, and Tiger geocoder to 3.6.4. It checks the
database identity, writable state, current catalog versions, and installed update scripts. Lock
and statement limits remain finite. This SQL is not part of replication bootstrap.

The rehearsal must prove rollback, commit the extension update on the restored copy, and
compare every user-table count and full-row digest before and after. Native spatial and STAC
queries, installed Dagster storage readers, and the maintained archive frame reader must pass.
The user also authorized the latest stable compatible stack. PgSTAC 0.10.0 and its Python
client now join the restored-copy rehearsal. Preserve Map, Dagster, archive, collection, and
item data through that separate migration. PgSTAC changes its own migration and query metadata.
Those expected changes must not mask changes to consumer data.

Production migration remains open. Both operation reviews pass after correcting the native Pod
placement fields. Server admission passes. Neither full copy qualifies recovery or the PostGIS
migration. The separate complete logical catalog rehearsal reaches PgSTAC 0.10.0. It preserves
the catalog data but does not replace the full PostGIS and consumer gates. See the
[catalog rehearsal](map-pgstac-catalog-rehearsal-2026-10-10.md).

Source, native receipts, SQL, and client checks are under
`/tmp/ihv-postgis-extension-20261010/`. Retained starting evidence is under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-map-postgis-stac-upgrade-preflight/`.
See the [STAC qualification](map-stac-latest-qualification-2026-10-10.md).

## Compressed copy disposition and local transfer

The compressed copy terminates with exit 143 at 22:26:37 UTC, exactly its twenty-minute backup
limit. Its last progress is 47 percent. No complete backup, verification, or restored database
qualifies. The exact native UID and resource version guard normal deletion; absence is
verified. No migration or consumer script runs.

One new method places a disposable copy beside the existing East source. It connects to the
guarded source Pod address while preserving the verified TLS service hostname. Client gzip
compression replaces server gzip; streamed WAL therefore uses `pg_wal.tar.gz`. Both the
required-file list and gzip extraction reflect that format. The backup limit is ten minutes.
This changes transfer locality and compression ownership without claiming a failure cause. The
source Pod, claims, controller, credentials, writer routing, and SQL remain unchanged. Full
file and WAL verification must still precede startup and upgrade rehearsal.

The colocated Pod is created at 2026-10-10 22:32:24 UTC with UID
`fa4ecd13-685d-4f89-8fed-0da9ebc94c80`. Both reviews and server admission pass after the
WAL-format correction. Fresh source UID, address, system ID, recovery state, PgSTAC version,
default tablespaces, and absence of active backups pass before creation. One native watch and
log follower retain the original run. Creation does not qualify recovery.

## Colocated copy disposition

The colocated copy also terminates with exit 143 at 22:42:30 UTC, exactly its ten-minute backup
limit. It reports no complete backup, verification, or restored-server startup. Actual
termination of every native container precedes normal UID and resource-version guarded
deletion. Absence is verified. No migration runs, and no further bulk-copy retry is queued.

The PostGIS update remains held for a complete recovery copy. The separate PgSTAC schema backup
and migration can advance independently. They do not qualify recovery of the full Map, Dagster,
and archive database. No node or service failure cause is inferred from these bounded copy
results.
