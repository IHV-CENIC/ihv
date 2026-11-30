# Database memory review

Both monitoring replicas show the same capacity difference. Over 72 hours, the East and Pacific
TimescaleDB standbys peaked below 1 GiB of total memory. The West TimescaleDB primary peaked at
7.39 GiB. All three Pods request and limit memory to 16 GiB.

The two CloudNativePG replicas peaked below 3 GiB. The primary reached 12.47 GiB. Its operator
uses one resource budget for all three Pods. A 12 GiB limit falls below the primary's measured
total peak, which includes reclaimable cache. Keep the CloudNativePG budget during this trial.

Both regional TimescaleDB operators accepted a change from 16 GiB to 12 GiB in server dry run.
Their live Pods still have 16 GiB limits. Both were caught up. Each counted the same 957 points
in two bounded reads with no disk reads. The second reads took 0.426 and 0.412 ms.

Promotion and cache behavior at 12 GiB still require a separate test. The project account
cannot create volume snapshots. No production database changed.

- [72-hour memory peaks](memory-peaks-72h.json)
- [Read-only query and buffer timing](warm-read-summary.json)
- [East dry run](thingsboard-timescaledb-east-dry.json) and
  [Pacific dry run](thingsboard-timescaledb-pacific-dry.json)

## Native promotion and rollout

The isolated Job used the deployed PostgreSQL 16 and TimescaleDB 2.17.2 image. A 12 GiB cgroup
contained a 1.33 GB hypertable fixture. The standby rejected writes and replayed its WAL
canary. The source stopped before promotion. The promoted database accepted a write, counted
1,100,002 rows, and warmed 157,147 blocks. Memory peaked at 5.74 GiB with zero OOM events. The
fixture used temporary storage and synthetic data.

The operator restarted East first. East caught up over verified TLS before Pacific restarted.
Both replacement Pods reported a 12 GiB cgroup limit and kept their original claim UIDs. Both
ready service endpoints point to the replacements. An indexed query matched 957 rows per
region. Its warmed repeat read no disk blocks and finished within 1 ms on each standby. West
remained the writer and reported two streaming receivers.

- [Native fixture](native-promotion.sh) and [promotion receipt](promotion-receipt.json)
- [East rollout](east-rollout-receipt.json) and [Pacific rollout](pacific-rollout-receipt.json)
- [East warm read](east-post-rollout-read-summary.json) and
  [Pacific warm read](pacific-post-rollout-read-summary.json)
