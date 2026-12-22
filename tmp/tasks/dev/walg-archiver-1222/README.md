# Namespace WAL-G archiver, December 22

We asked on December 21 to prove our own WAL-G archiver with the production setup, and to turn
on WAL archiving for CVAT PostgreSQL West and TimescaleDB West. Times are UTC.

## Starting point

- CloudNativePG 1.31.0 removes in-tree `barmanObjectStore` archiving. The operator runs 1.29.2,
  and NRP has no Barman Cloud plugin (no `barmancloud.cnpg.io` API). Namespace access cannot
  install it.
- The [December 11 proof](../cnpg-backup-qualification-1211/walg-namespace-proof.log) ran WAL-G
  v3.0.10 in one Pod against an isolated fixture. `wal-g wal-receive` streamed WAL on a
  replication slot to East S3, a remote `wal-g backup-push` took a base backup over the
  replication protocol, and a restore stopped at a named point with the expected rows. The
  source kept `archive_mode = off`.
- That proof did not cover failover, the WAL that a slot keeps during a receiver outage, or a
  restore with the production layout.

| Database             | Layout                                                            | Archive now      |
| -------------------- | ----------------------------------------------------------------- | ---------------- |
| ThingsBoard native   | CloudNativePG, 3 instances, PostgreSQL 16.9, slot sync on         | In-tree, East S3 |
| Map PostGIS West     | CloudNativePG, 2 instances, our PostgreSQL 18.6 PostGIS image     | In-tree, East S3 |
| Alert audit          | CloudNativePG, 1 instance, our PostgreSQL 18.7 image              | In-tree, East S3 |
| Label Studio         | CloudNativePG, 1 instance, our PostgreSQL 18.7 image              | In-tree, East S3 |
| CVAT PostgreSQL West | StatefulSet `cvat-postgresql`, our Bitnami-layout PostgreSQL 18.6 | None             |
| TimescaleDB West     | Zalando Spilo, 1 instance, PostgreSQL 16, 2 permanent slots       | None             |

## Design

One archiver serves every layout, and it restarts no database:

- A Deployment runs `wal-g wal-receive` on a physical replication slot of the primary and
  writes each WAL segment to East S3. The slot keeps WAL on the primary while the receiver is
  down, up to `max_slot_wal_keep_size`.
- A CronJob runs a remote `wal-g backup-push` each day over the replication protocol.
- A check CronJob fails when the slot is not active or the archive falls behind. A failed run
  raises the existing failed-CronJob alert.
- A restore copies `wal-g` into the database's own image, which holds its server version and
  extensions.

## Steps

1. Build `ihv-wal-g` from the CloudNativePG PostgreSQL 18.7 image, with WAL-G v3.0.10 pinned by
   the SHA-256 of its release archive and binary. The binary needs only `libc` and `libm`.
2. Qualify the image on a throwaway West CloudNativePG cluster with the production layout:
   failover to a new timeline, a receiver outage up to `max_slot_wal_keep_size`, `wal-verify`,
   and a point-in-time restore across the timeline.
3. Turn on the archiver for CVAT PostgreSQL West.
4. Turn on the archiver for TimescaleDB West, with a permanent Patroni slot.

## Image

`storage/recovery/walg/Dockerfile.wal-g` runs `install_walg.py`, which checks both hashes. The
native image catalog, the CI matrix, and the build script name the `wal-g` component.
