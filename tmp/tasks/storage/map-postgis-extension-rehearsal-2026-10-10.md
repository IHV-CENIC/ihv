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
