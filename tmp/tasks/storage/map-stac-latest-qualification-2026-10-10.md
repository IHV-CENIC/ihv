# Latest stable STAC qualification, October 10

Production now uses STAC backend 7.1.0, core API 7.0.0, and PgSTAC 0.10.0. The user authorized
upgrades to the latest stable versions where compatible. PostGIS libraries remain 3.6.4, with
3.6.3 catalog definitions held for complete recovery. The earlier sections retain each trial's
original scope. The production closeout below supersedes their pending deployment gates.

The [backend release](https://github.com/stac-utils/stac-fastapi-pgstac/releases/tag/7.1.0) and
[PgSTAC release](https://github.com/stac-utils/pgstac/releases/tag/v0.10.0) are current stable
releases. The [core release notes](https://stac-utils.github.io/stac-fastapi/release-notes/)
show that API 6.6.0 removed the deprecated response class. Core 7.0.0 retains that change. The
[PostGIS release list](https://www.postgis.net/development/source_code/) lists 3.6.4 as stable.
The 3.7 releases are previews.

## Native candidate results

An initial 6.4.0 candidate stopped with native exit 1 because the legacy `app:app` entry point
is absent. Its terminal proof preceded normal guarded deletion. The selected 7.1.0 image uses
`stac_fastapi.pgstac.app:create_app` with Uvicorn's factory flag. It also sets the API version.
Its immutable digest is
`sha256:8d546f480e46e6dff8d94ee697aabf306bb0870fba5c1cde33449fe3ffbbb9c1`.

The independent candidate uses the existing East standby, read role, credentials, CA, verified
TLS, and read-only server settings. Its labels exclude production Service selection. It mounts
no claim and has no API token. Its native runtime contains backend 7.1.0, core API 7.0.0, and
FastAPI 0.141.1. Startup succeeds without the response-class deprecation warning.

Complete native pagination reads all seven collections and 212 items across eight pages. Every
item matches the production baseline, including links, assets, geometry, and properties. Both
canonical item digests are `7f50a2a1c35fc8b8b4790bff399ddce0ddd160dc4bb84c5b2bc65982401ed2c0`.
This qualifies those reads against PgSTAC 0.9.12, not the future migrated database.

A fresh asyncpg connection proves actual TLS, standby recovery, read-only transactions, and
role `ihv_pgstac_readonly`. That role has no collection INSERT privilege. Connections with a
wrong hostname or without the private CA are rejected.

The candidate then stopped cleanly with native exit zero. A raw API watch confirmed its UID
before the stop request and retained the actual container termination. Normal UID and resource
version guards removed the Pod. Its process stop is proven independently of Pod absence.

## Readiness control and remaining gates

A temporary policy selected only the candidate. It retained DNS and restricted other egress.
The candidate still returned HTTP 200 and remained Ready during the bounded control. The
control therefore does not qualify readiness failure during a database outage. It does not
prove a cause. Normal UID and resource version guards removed the policy. Native API readback
confirms that it is absent. No unchanged control retry or network diagnosis runs.

The later effective native control below closes the readiness failure and recovery gate against
the existing standby. Before deployment, complete the restored-copy PgSTAC 0.10.0 native
acceptance and consumer checks. Keep verified TLS, the read role, complete pagination, and West
writer routing. Preserve the original database, regional copies, and rollback evidence until
production verification passes.

## Effective native readiness control

The later native control qualifies database failure and recovery for the accepted 7.1.0 image.
The disposable Pod keeps the original verified TLS hostname, CA, read role, server settings,
and East standby. A Pod-local forwarding connection passes unchanged TLS bytes to the original
Service IP. Closing that connection affects only the candidate. No production Service,
controller, credential, database, or claim changes.

The first attempt started the API before forwarding was available. Its API exited 3 with
connection refused. The next attempt used a bounded listener-ready marker. Its baseline passed,
but the close operation waited for active connections before closing them. The fault therefore
started only after the API deadline. Neither attempt qualifies failure readiness. Both native
terminal states and normal guarded cleanup remain in the evidence.

The final control closes the listener and active connections before a five-second closure wait.
Its native Pod deadline is 200 seconds, with zero restarts. Before the cut, both `/` and
`/collections` return 200. During the cut, `/collections` returns 500 while `/` remains 200.
After restoration, both return 200. The same Pod UID is `656dbd5c-1598-4131-bd30-d98ff3be9421`.
Native readiness follows these transitions:

- Ready at 21:36:46 UTC.
- Unready at 21:37:36 UTC during the effective cut.
- Ready at 21:38:16 UTC after restoration.

The forwarding container completes with exit zero. The API stops at its controlled timeout,
with native exit 124. Both actual container terminations precede normal UID and
resource-version guarded deletion. All three temporary Pods are absent. This qualifies the
native readiness behavior against PgSTAC 0.9.12. Combined native acceptance after the 0.10.0
migration remains open.

Retained private evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-stac-native-readiness/`.

## Source compatibility preflight

Fresh read-only queries confirm `en_US.utf8` with the libc provider in both `ihv-cenic` and
`template_postgis`. The image offers installation files for PostGIS 3.6.4, but not 3.6.3. The
installed definitions remain 3.6.3. A new logical restore with 3.6.4 extensions cannot
reproduce those old definitions. Preserve that distinction during rehearsal.

Both queries retain the original East Pod UID. The source system identifier remains
`7636818931317841955`, with recovery enabled and PgSTAC 0.9.12. No production SQL write runs.
The source locale and old extension definitions remain separate qualification gates.

An isolated Python environment contains pypgstac 0.10.0 and its required PostgreSQL driver. The
real CLI help passes. The upstream 0.9.12-to-0.10.0 migration is 171,064 bytes and wraps itself
in a transaction. Its SHA-256 is
`00a9d568a6fc80006c32b380d2ad6ca278a8a12a898aa16f8114bf7188edaee3`. The separate logical
catalog restore reaches 0.10.0 and preserves every item and collection object. The actual CLI
encounters a post-commit queue permission failure. A fresh administrative queue command passes.
Local dependency-failure behavior passes. Source-collation parity, native API acceptance, and
the operational migration wrapper remain open. See the
[catalog rehearsal](map-pgstac-catalog-rehearsal-2026-10-10.md). Production remains unchanged.

Source and receipts are under `/tmp/ihv-stac-response-20261010/`. Retained starting evidence is
under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-map-postgis-stac-upgrade-preflight/`.
See the [physical-copy rehearsal](map-postgis-extension-rehearsal-2026-10-10.md).

## Production PgSTAC and STAC upgrade

The final isolated native fixture matches production's UTF-8 `en_US.utf8` libc locale. It
restores the complete catalog, restores the source schema owner and ingest permissions, and
runs rollback and commit controls. Every collection and item digest remains unchanged. A fresh
administrative queue command succeeds. Separate SQL commands preserve the procedure's
transaction control. Native STAC 7.1 reads all seven collections and 212 items across eight
pages with the actual read role. The fixture uses PostGIS 3.6.4 definitions. It does not
qualify the old PostGIS definitions or recovery of the whole application database.

The final fixture UID is `7e30d980-b745-4d2c-9b0b-f3d3261ae1c4`. Its full native response
contains 768,906 bytes with SHA-256
`b55c31206b19ad54f5938c3a1f4b0a0b3529f0ae03069d2ce8e75d968b68519d`. Native byte and hash checks
match the retained local readback. Actual termination of both containers precedes normal UID
and resource-version guarded cleanup. The database exits zero. The API exits 143 through its
owned termination trap after qualification.

The earlier automatic fixture fails queue maintenance because one SQL string combines `SET` and
`CALL`. That combination prevents the procedure's internal commit. The final fixture uses
separate commands. The earlier manual fixture's API checks remain partial because its qualifier
expects migration-package metadata absent from the API image. Its corrected run arrives after
the fixture deadline. These failures are retained and are not passing evidence.

A fresh production `pg_dump -Fc --schema=pgstac` includes owners and grants. Native and local
readbacks match 396,462 bytes and SHA-256
`a9aec56da17734e14152ec398f8544c13a99c0aff9e018ee0695ce00d082d9ac`. Existing recovery
credentials encrypt and decrypt the exact backup. Private East storage retains its exact
encrypted version and receipt. No new identity, password, or Secret is required.

The encrypted key is
`_backups/map-pgstac/v1/20261010/aefa89ec-591a-48e3-98e0-8c30e4daf07a/preupgrade-0.9.12.dump.age`.
Its version is `.t5Awfgd-GjH5ErP.omoIEih42AzagZ`. Exact-version readback matches 396,758 bytes
and SHA-256 `125963b5e10960888d0918a80de89f0062a70c951e03d9a469402bfde9df0517`. The receipt
version is `iiZKpuGp7m6cTJaJWsYyoR0SM9RnLLd`. This is complete PgSTAC schema recovery material.
It does not replace a full PostGIS database backup.

A guarded transaction on the production writer exercises the official migration against the
actual PostGIS 3.6.3 definitions and 3.6.4 libraries. Full catalog parity and actual read-role
search pass inside that transaction. Rollback restores PgSTAC 0.9.12 with unchanged digests and
an empty queue. This supplies the old-definition compatibility control missing from the
isolated fixture.

The API rollout changes only its immutable image and factory command. Deployment UID
`621d09f6-ca57-4649-ab4e-c2d66ae72752` remains unchanged. New API Pod UID
`339b9ad5-0c72-4298-a65b-edb662b8d97c` passes full production acceptance on 0.9.12 before the
database commit. Verified TLS rejects a wrong hostname and a missing private CA. The actual
role remains `ihv_pgstac_readonly`, its transaction is read-only, and collection INSERT is
false. Its restart count is zero.

The database commit then targets writer UID `aefa89ec-591a-48e3-98e0-8c30e4daf07a` and system
ID `7636818931317841955`. Guarded SQL preserves full data parity and PostGIS definitions. A
fresh, separately guarded connection drains the queue. Native PostgreSQL confirms 0.10.0 and an
empty queue. East and Pacific replay 0.10.0 with the same full catalog digests. The same
serving API Pod passes complete pagination, read-role, TLS, and search checks again on 0.10.0.
All 44 boundary geometries remain valid with the same digest. The oldest Dagster run, Dagster
event, and archive uplink retain their full-row digests. These samples do not claim full parity
of the entire 12 GB database.

An initial broad consumer query hits its fifteen-second statement timeout. The final consumer
checks use indexed, bounded samples and complete boundary geometry checks. An initial TLS
negative-control query returns an address with a CIDR suffix. The corrected control uses
`host(inet_server_addr())`. Neither failed check authorizes the database commit.

## Maintained recipe and closeout

Compose and Kubernetes now pin pypgstac 0.10.0 and STAC 7.1.0. Both recipes mount the same
maintained migration script. The script gives queued maintenance a fresh administrative
connection and fails if the final version or empty-queue check fails. The Kubernetes recipe
uses verified TLS, a ten-minute deadline, and zero retries. Focused regression tests cover
changed migration roles, logged post-commit failures, package-version rejection, and exact
mounted source parity. PostGIS reconciliation remains a separate held task.

Live operation receipts are under `/tmp/ihv-pgstac-live-20261010/`. Final native fixture proof
is under `/tmp/ihv-pgstac-final010-20261010/`. Production API acceptance and owned review
snapshots are under `/tmp/ihv-stac-rollout-20261010/`.

The maintained recipe's native Job has UID `719405ba-95c6-446b-943f-d20f1b0fe844`. Its original
Pod UID is `3b7e27f3-f746-4fd7-be8e-ce11b1aaf580`. The container starts at 23:09:45 UTC and
exits zero at 23:10:03 UTC. The original Job reaches Complete. Its native JSON receipt confirms
PgSTAC 0.10.0 and an empty queue. This check runs on the already upgraded target, so it
performs no second schema migration. It qualifies the installed package, mounted source, owner
credential, verified TLS, and fresh final maintenance. The changed-role regression remains a
separate focused control. Its source and proof are under
`/tmp/ihv-pgstac-wrapper-native-20261010/`.

The same production API also passes a POST search that combines collection, bounding box,
January 7 datetime, and the `ihv:block_id`, `ihv:modality`, and `ihv:processing_state`
properties. It returns the expected `i360-20260107-h4-vid-022` item. The Pod UID remains
unchanged and its restart count is zero. The request and native receipt are retained as
`advanced-search-qualified.json` under the rollout evidence directory.

Private runtime evidence is retained at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-stac-pgstac-production-upgrade`.
Full byte and hash readback verifies all 117 files and 2,470,807 bytes. The inventory SHA-256
is `70e4c6aaac5df7ed546dcd6154f3e505404da766824b86a701487f18607fabcf`. The bundle excludes
credentials, the plaintext dump, and unrelated workspace changes. Later validation and the
filtered-search receipt are retained separately.

## Final repository validation

The isolated checkout excludes active notebook changes and unrelated completed-task removals.
Its lint target passes, including all type and prose checks. The first build stops because the
checkout lacks its frontend dependency link. Restoring that link lets the build and complete
test target pass. The main suite reports 5,066 passed and 38 skipped in 196.36 seconds. All 148
Dagster tests pass in 3.54 seconds. The Better Auth suite passes all nine tests. Both Python
suites treat warnings as errors. The focused migration and environment suite also passes all 23
tests.

Earlier isolated lint attempts expose missing host typing metadata for optional image
dependencies. The final declaration scopes missing imports to pypgstac. TiTiler loads the same
Rasterio `ColorInterp` class through `import_module`. Its class identity check passes. Other
Rasterio owners remain unchanged. Both final reviews find no current-slice blocker. The late
record additions preserve the qualification scope.

Fresh native reads confirm that the maintained recipe's temporary Job, original Pod, and
ConfigMap are absent after actual termination and normal guarded cleanup. The writer's owned
plaintext scratch dump and migration SQL files are removed after byte and hash verification.
The encrypted durable recovery backup remains retained.

Final source, reviews, failed checks, passing checks, and cleanup receipts are retained at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-stac-pgstac-final-validation`.
The runtime bundle above remains unchanged. Neither bundle claims complete PostGIS recovery or
complete report-body readback.
