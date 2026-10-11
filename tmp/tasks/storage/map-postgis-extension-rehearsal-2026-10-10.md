# Map PostGIS extension rehearsal, October 10

Production and `template_postgis` now have PostGIS core, topology, and Tiger definitions at
3.6.4. The installed libraries match, and `postgis_full_version()` reports no pending upgrade.
PostgreSQL 18.6, the `en_US.utf8` locale, and PgSTAC 0.10.0 remain unchanged. The current
writer is `map-postgis-west-recovery-20261002-2`, with UID
`aefa89ec-591a-48e3-98e0-8c30e4daf07a`. Its database system identifier is
`7636818931317841955`, on timeline 5. East and Pacific replay both database updates and remain
read-only. The final template commit reaches WAL `28/74726C60`. The upgrade task is complete.

The sections before the final qualification below record earlier attempts. Four full physical
copies reached their deadlines without recovery qualification. The user then directed the
upgrade to proceed with bounded work. Complete shared-database recovery remains a discrete
follow-up. The completed patch qualifies recovery of the complete affected extension and
spatial/catalog scope. It does not qualify a complete restore of Dagster, archive, or auth
data.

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

## Completed affected-scope qualification

The installed update path is `3.6.3 -> ANY -> 3.6.4` for all three extensions. The maintained
[stable source page](https://www.postgis.net/development/source_code/) lists PostGIS 3.6.4. The
native update changes extension definitions and extension configuration tables. It does not
rewrite Dagster, archived ChirpStack, or auth rows. The existing image already contains
PostgreSQL 18.6 and the required 3.6.4 libraries.

The corrected encrypted backup contains the complete database schema, role definitions without
passwords, all GIS and PgSTAC schemas and data, and the complete template logical dump. It also
contains old extension definitions for metadata recovery. All 37 affected extension tables use
unfiltered binary copies, including 8,500 spatial reference rows. Those copies contain 17,385
rows in total. Native bytes and hashes, binary row counts, local decryption, and exact private
object-version readback pass. The first logical table dump filters built-in extension rows. Its
earlier encrypted version remains recorded as unqualified and is superseded by this backup.

The qualified archive has 36,258,648 encrypted bytes and SHA-256
`8117b26f4a5674b415853c1992d8b0d83b25b542be1b5854b90b016104746e33`. Its private East key is
`_backups/map-postgis-extension/v1/20261010/aefa89ec-591a-48e3-98e0-8c30e4daf07a/preupgrade-3.6.3-update-scope.tar.age`.
Its exact version is `olvwrXGoREKnVuDv0AWNu.Gc9dKIj9U`. Recovery uses the existing ignored
`.env` key and namespace Secret convention. No new recovery identity or 1Password item is
required.

The rehearsal database is created from the genuine old `template_postgis`. Its 911 old function
definitions match production. Complete binary extension-table restore and native
spatial/catalog restore precede independent source-to-restored count and full-row digest
checks. All 80 tables match. The template lacks `btree_gist` and `unaccent`; their exact
production versions, 1.8 and 1.1, are added only to the fixture. The initial restore failure
rolls back. Its original logs remain separate from the corrected restore logs.

Both rehearsal upgrade transactions preserve all 80 table digests. Rollback returns all three
extensions to 3.6.3. Commit qualifies 3.6.4, spatial transforms, valid boundaries, and native
PgSTAC search. Tiger resets the session search path during its update. The corrected operation
sets `pgstac,public,tiger,topology,gis` before validation. The original failed transaction and
its logs remain recorded.

Production uses the same native update path in separate application and template transactions.
Each stage checks the exact writer UID, system identity, current user, old versions, and
installed libraries. Identity checks repeat inside the transaction after table locks. Locks
have a two-second limit, statements have thirty seconds, and each native SQL stage has 120
seconds. All source spatial/catalog tables and template extension tables retain their complete
row digests.

The first production rollback detects 14 topology functions whose update changes their owner
from `postgres` to the topology schema owner. A bounded rollback records the exact changes. The
corrected transaction restores each captured original owner before checking exact existing
function owners and ACLs. Schema and table permissions, database settings, other extension
versions, and locale also remain unchanged. Native rollback qualifies before each commit. No
production commit occurs in the failed attempt.

After commit, East and Pacific show all three catalogs at 3.6.4 in both databases. Each replay
LSN exceeds the final commit LSN. Native API acceptance reads all seven collections and 212
items across eight pages. Collection and item digests match the prior complete baseline. The
actual read role remains read-only. Wrong TLS hostname and missing private CA controls fail as
expected. All 44 boundaries remain valid with the same geometry digest. Spatial transform and
PgSTAC search checks pass.

Installed Dagster storage readers return one run and one event through the existing native
service route. The unchanged maintained archive reader returns the expected frame in a two-
millisecond device window. These reads use read-only transactions and finite deadlines. Indexed
Dagster and archive row samples match before and after. A local port-forward loses its
connection and does not qualify those readers. The native service-route checks qualify them. No
node or service outage cause is assigned. No complete Dagster or archive row parity is claimed.

The exact owned rehearsal database is dropped after the checks pass. Cleanup verifies its owner
and absence of active sessions, uses no forced drop, and confirms database absence. Encrypted
recovery material and private proof remain retained. The private evidence destination is
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-postgis-production-upgrade`. Its
byte and hash inventory verifies every retained file. Plain database payloads, recovery keys,
and Secret contents are excluded from that evidence bundle.

## Remaining recovery scope

Complete recovery of the shared database remains a separate top-level TODO. It includes Map,
Dagster, authentication, and archived ChirpStack data. Use a bounded method with a concrete
improvement over the four terminal physical-copy attempts. No further bulk retry is queued.
Regional promotion, writer fencing, the unavailable original writer, and its claims remain with
their existing recovery tasks.
