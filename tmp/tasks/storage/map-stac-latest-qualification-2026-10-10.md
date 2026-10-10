# Latest stable STAC qualification, October 10

The target is STAC backend 7.1.0, core API 7.0.0, PgSTAC 0.10.0, and PostGIS 3.6.4. Production
remains on its original image and PgSTAC 0.9.12. The user authorized coordinated upgrades to
the latest stable versions where compatible.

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
