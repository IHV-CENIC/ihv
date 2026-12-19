# East alert audit backup and monitoring

The November 28 01:31 UTC scheduled Job completed at 01:31:22 UTC. An independent reader
checked both private object versions from East S3. An isolated PostgreSQL restore matched both
table fingerprints and recovered 6,071 audit events. The verification made zero S3 writes. See
the [restore receipt](east-restore.json).

At 01:57 UTC both named Prometheus replicas and the public endpoint showed the correct recorded
backup time. The raw Kubernetes metrics were absent. Both replicas had three failed scrapes
between 01:45 and 01:56 UTC. Each failure coincided with an OOM kill in the replacement
kube-state-metrics proxy. That Pod's restart count went from one to four. At 01:59 UTC all
three routes showed the raw and recorded completion time and the Job's success condition. See
the [scrape and recovery evidence](monitoring-proof.json).

The project account cannot read monitoring workload logs or patch the shared rules. The
monitoring owner still needs to qualify the proxy repair.
