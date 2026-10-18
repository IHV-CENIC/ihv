# ThingsBoard native replica reseed: October 5, 2026

## Result

We authorized a fresh copy from the healthy primary in `nrp-thingsboard`. CloudNativePG
replaced failed replica `thingsboard-native-postgres-4` with `-5`. The new replica runs on
`netw-fiona-03.stanford.edu`. All three instances are Ready. Both native replicas stream WAL
with zero replay gaps in two final samples. The primary stayed writable and did not restart.

## Failure and action

Replica `-4` last replayed a transaction on October 2 at 17:49:12 UTC. It kept requesting WAL
segment `0000000900000033000000AF` on timeline 9. The primary had removed that segment. Its
slot was inactive and lost. A restart could not recover the missing WAL.

At 19:42 UTC, we added `-4` to the fence list and kept the existing `-3` fence. The patch
tested the Cluster UID, resource version, and both primary names. A live check confirmed that
PostgreSQL had stopped. `pg_ctl` found no server, and the data directory had no
`postmaster.pid`.

We kept both old claims. Each claim patch tested its UID, resource version, and prior status.
We removed Cluster ownership and set the status to detached. We then deleted the old Pod with a
UID guard, after a server dry run. We used no force deletion or cluster storage operation. This
follows the
[CNPG retained-claim method](https://cloudnative-pg.io/docs/1.29/kubectl-plugin/#destroy). We
detached the claims first to prevent reuse during Pod replacement.

CNPG created two new claims and a join Job for `-5`. Both RBD volumes attached on Stanford. The
Job ran `pg_basebackup` against `thingsboard-native-postgres-rw`. This Service pointed to
primary `-1`. The copy began at `37/26000028` on timeline 9, with a temporary WAL slot. It
finished at 19:57:19 UTC. The Job succeeded at 19:57:22 UTC. We saved its successful status and
full logs before CNPG removed it.

## Live proof

Checks at 19:58 and 19:59 UTC confirmed these results:

- Primary and replica `-5` share system ID `7676251926143000596` and timeline 9.
- The new replica is in recovery and streams from the writer Service.
- Slots for `-2` and `-5` are active, with `wal_status=reserved`.
- The old lost slot is absent.
- Both native replicas have zero replay gaps and participate in synchronous quorum.
- All five regional and test copies also stream with sampled zero gaps.
- The primary still uses `ANY 1` across `-2` and `-5`.

New replica replay advanced from `37/2900C658` at 19:58:09 UTC to `37/2904E328` at 19:59:13
UTC. It passed the fresh primary test position by 269,520 bytes. Its last replayed transaction
reached 19:59:10 UTC. This confirms current replay after startup.

Both replication alert rules were healthy and inactive at 19:59:14 UTC. The replacement's fresh
metrics show a successful scrape, recovery mode, a running WAL receiver, and zero lag.

All 59 original namespace claims keep their names, UIDs, and volume names. Both old `-4` claims
remain Bound and detached. The old Pod is absent. Primary `-1` and replica `-2` keep their Pod
UIDs and restart counts. The new replica has zero restarts. The Cluster specification is
unchanged. Resources, West placement, storage sizes, and synchronization settings remain
intact. The final writer endpoint still points only to primary `-1`.

## Validation and evidence

The native manifest passed a server dry run. Repository lint passed after the fence edit. Final
formatting, Markdown lint, prose, and whitespace checks passed. The TODO and administrator
report now record this recovery as complete.

Private API objects, logs, SQL, guarded patches, and results are here:

```text
/Users/josephording/Downloads/ihv/tmp/ihv-health-evidence/2026-10-05-native-replica-reseed-20261005T193849Z
```

The maintained manifest keeps the fences for retired instances `-3` and `-4`. Their old claims
remain separate from the active cluster. Pacific CephFS and attachment inspection remain
independent work. We contacted no administrator.
