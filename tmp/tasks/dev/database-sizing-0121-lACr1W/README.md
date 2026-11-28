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
