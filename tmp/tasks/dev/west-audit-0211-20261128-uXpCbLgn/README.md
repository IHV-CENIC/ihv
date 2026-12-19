# West alert audit backup at 02:11 UTC

The November 28 West Job completed at 02:12:01 UTC. Independent readback checked both exact
private object versions. The isolated PostgreSQL restore matched both table fingerprints and
recovered 6,073 audit events. The checks made zero S3 writes. See the
[restore receipt](west-restore.json).

Both named Prometheus replicas and the public endpoint reported the native completion time and
the Job's success condition at 02:13 UTC. See the [three-route comparison](comparison.json).
