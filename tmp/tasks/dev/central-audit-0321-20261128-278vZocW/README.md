# November 28 Central audit backup at 03:21 UTC

The original scheduled Job completed at 03:22:04 UTC on the pinned backup image.
A separate read-only reader verified both exact private object versions and the
archive hash. An isolated PostgreSQL restore matched both table fingerprints.
It restored 6,091 events and zero uplinks.

Both named Prometheus replicas and the public route matched the native Job
completion at 03:23:39 UTC. Each route also returned `Complete=1` for the exact Job.
The backup and restore checks do not identify the cause of the earlier
intermittent Central redirects.

- [Private object readback](central-readback.json)
- [Table restore](central-restore.json)
- [Exact monitoring comparison](comparison-confirmed.json)
