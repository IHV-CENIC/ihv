# Main kube-state-metrics proxy memory failures

On November 26, 2026, eight restarts of `kube-rbac-proxy-main` interrupted the main
kube-state-metrics scrape on both Prometheus replicas. Each replica matched all eight failed
scrapes to the same `OOMKilled` container terminations. The shared exporter and its
self-metrics proxy stayed up during the latest failure.

Both replicas identify `monitoring/kube-state-metrics` as the Deployment. The affected Pod is
`kube-state-metrics-77b4fd56d6-hdpxn` on `yge-nrp-01.kreonet.net`. The main proxy uses a 20 MiB
memory request and a 40 MiB memory limit.

| Termination (UTC) | Restart count | Container lifetime peak (MiB) |
| ----------------- | ------------- | ----------------------------- |
| 11:43:17          | 53            | 41.81                         |
| 11:45:15          | 54            | 41.16                         |
| 12:34:17          | 55            | 42.05                         |
| 12:36:15          | 56            | 41.37                         |
| 13:04:16          | 57            | 42.07                         |
| 13:08:24          | 58            | 42.86                         |
| 13:10:19          | 59            | 41.28                         |
| 13:32:19          | 60            | 42.49                         |

By 15:29 UTC, replicas 0 and 1 had recorded 115 and 117 successful scrapes since the last
termination. The restart count stayed at 60. The higher current memory sample was 39.55 MiB.
The exact image passed two overlapping synthetic scrapes at the 40 MiB limit. The production
request and allocation at each kill remain unknown.

The monitoring owner needs the effective proxy arguments and the proxy, kubelet, and container
runtime records for the listed windows. The project identity lacks access to the Pod logs and
to the Deployment. Before a resource change is accepted, measure the production scrape shape
and confirm both named replicas receive complete scrapes without new proxy terminations.
Compare alert continuity across both replicas.

- [Deployment ownership and current samples](../../../tmp/tasks/dev/ksm-owner-handoff-1530-20261126-yz2o8Q/handoff.json)
- [Project access check](../../../tmp/tasks/dev/ksm-owner-handoff-1530-20261126-yz2o8Q/tenant-authorization.txt)
- [Historical joins and memory samples](../../../tmp/tasks/dev/ksm-production-memory-1400-20261126-aZvi3W/kill-memory-comparison.json)
- [Synthetic control](../../../tmp/tasks/dev/pacific-live-blockers-1347-20261126-jZhzNM/README.md#main-kube-state-metrics-proxy)
