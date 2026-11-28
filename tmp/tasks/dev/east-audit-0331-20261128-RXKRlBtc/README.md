# November 28 East audit backup at 03:31 UTC

The original Job completed at 03:31:29 UTC on the pinned image. A separate
reader verified both private East S3 object versions. An isolated PostgreSQL
restore matched both table fingerprints. It restored 6,094 events and zero
uplinks. The check made zero S3 writes.

Both named Prometheus replicas and the public route matched the native Job
completion. All three routes returned the exact Job's success condition at
03:40:22 UTC.

- [Private object versions and table restore](east-restore.json)
- [Exact monitoring comparison](exact-monitoring.json)
