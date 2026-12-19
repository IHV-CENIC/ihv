# West alert-audit backup and second exporter outage

The original West backup finished at 05:11:12 UTC on November 27. An independent reader
verified both exact private versions and the archive hash. The 705,984-byte archive and the
1,378-byte receipt allowed only owner access. The receipt recorded both table fingerprints. The
reader made zero S3 writes.

The main kube-state-metrics proxy recorded an OOM kill at 05:12:16 UTC. Its restart count went
from 71 to 72 on the same Pod. The two Prometheus processes stayed up. Both replicas missed
their ordinary memory ratios at three evaluations for each of four tracked Pods. The deployed
fallback supplied all 24 ratios. Both replicas kept the original 03:48:07.417 UTC warning
timers. Ordinary memory ratios returned at 05:14:07.417 UTC.

The monitoring endpoints briefly recorded different West backup times during the exporter
outage. At 05:15:17 UTC, both replicas and the public endpoint recorded the native 05:11:12 UTC
completion time.

The scheduled Dagster restart completed at 05:01:38 UTC. Both services returned to Ready. The
restart ended the observer's connection to the old webserver Pod. The observer resumed on an
existing audit Pod and captured this outage.

- [Native Job and Pod](terminal.json) and [exact-version readback](west-readback.json)
- [Exact evaluations and timer history](second-natural-exporter-gap.json)
- [First monitoring read](regional-monitoring.json) and
  [aligned read](regional-monitoring-0515.json)
- [Resumed observer control](../memory-warm-0328-20261127-I8t24K/watch-rollout-memory-resumed-control.json)
