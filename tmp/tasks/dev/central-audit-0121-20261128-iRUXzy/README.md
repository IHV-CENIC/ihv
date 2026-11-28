# November 28 Central alert-audit backup at 01:21 UTC

The original scheduled Job completed at 01:21:35 UTC on the reviewed image. A separate Central
reader read both private S3 versions. The archive hash matched. An isolated PostgreSQL restore
matched both table fingerprints and receipt queries. The reader made zero S3 writes.

At 01:22:38 UTC, replica 1 had the new raw success time and replica 0 still showed the old
time. The respective scrapes ended near 01:22:37 and 01:22:47 UTC. Both scrapes succeeded. Both
named replicas and the public route matched Kubernetes at 01:23:18 UTC.

- [Independent restore](central-restore.json)
- [Final monitoring comparison](comparison-recheck.json)
- [Scrape sample times and durations](scrape-summary.json)
