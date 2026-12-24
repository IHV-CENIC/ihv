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

## November 27 recurrence and archive alert timing

Both replicas matched 15 additional failed main scrapes to 15 proxy OOM kills. The terminations
span November 26 at 17:26:18 UTC to November 27 at 10:18:22 UTC. The same Pod advanced from
restart 60 to 75. Each termination recorded exit 137. All 15 container lifetimes reached memory
peaks between 40.89 and 42.87 MiB against the 40 MiB limit. The monitoring owner still needs
the proxy and kubelet logs for these windows. The project account cannot read the monitoring
Deployment or Pod logs.

Later, the native ChirpStack archive dead-man Job completed at 10:44:09 UTC. Replica 1 started
its scrape at 10:44:08.179 UTC and received the previous success time. Replica 0 started its
scrape at 10:44:15.446 UTC and received the new success time. Replica 1 received the next Job's
success on its following scrape. Both scrapes succeeded, and the proxy restart count stayed
at 75. Replica 0 cleared the stale alert at 10:45:16 UTC. Replica 1 cleared it one evaluation
later, at 10:45:46 UTC.

- [Scrape and alert history](../../../tmp/tasks/dev/studio-deadman-skew-bWdki4r7/trace.json)
- [Raw proxy history](../../../tmp/tasks/dev/studio-deadman-skew-bWdki4r7/proxy-history.json)
  and
  [matched terminations and alert transitions](../../../tmp/tasks/dev/studio-deadman-skew-bWdki4r7/comparison.json)

## November 27 East backup observation

Both replicas reported three common proxy OOM kills between 13:25:15 and 13:30:15 UTC. Replica
0 recorded another at 13:32:21 UTC. Peaks in the four recorded container lifetimes ranged from
41.33 to 42.21 MiB. The fourth kill overlapped a failed scrape. The 13:31 East backup passed
independent readback. Both replicas and the public route matched its native time by 13:35:12
UTC.

Both Pacific attachment timers reset three times in the sampled interval. The two attachments
remained attached in all available samples. Both replicas still reported five incomplete
placement groups.

- [East backup and exporter checks](../../../tmp/tasks/dev/east-audit-1331-GRwwSAdY/README.md)

## November 28 replacement proxy

Both named replicas identified the replacement proxy on `pas.loui.net.internet2.edu`. It kept
the 20 MiB request and 40 MiB limit. Both replicas matched three failed scrapes between 01:45
and 01:56 UTC to proxy OOM kills with exit 137. Two failed container lifetimes had sampled
memory peaks above 40 MiB. Successful scrapes carried about 2.86 million samples. The response
size in bytes was unavailable.

Both replicas still loaded the original waiting and attachment rules. At 02:13 UTC the waiting
rule showed two failed CI Pods as pending. A replay of the candidate removed both waiting
results and kept the native Job failure in both replicas. At 02:12 UTC the Pacific seed Pod was
running with the original shared-media claim. The Dagster claim was Bound without an attachment
sample. Neither claim had an attachment alert. The monitoring owner still needs to apply and
verify the shared rule changes.

- [Replacement proxy, rule and claim evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/dev/replacement-proxy-0210-20261128-Izk9w6T3/proof.json)
- [West backup and monitoring recovery](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/dev/west-audit-0211-20261128-uXpCbLgn/README.md)

## November 29 proxy restarts and East backup visibility

In the six-hour sample, both replicas recorded four failed main scrapes. Each failed scrape
overlapped the same proxy OOM kill on both replicas. The restart count rose from 13 to 17. The
two latest terminations occurred at 09:42:22 and 09:44:22 UTC. The limit was 40 MiB, and the
lifetime before the first of those two kills reached a sampled 40.96 MiB.

Both replicas kept the same timers and firing state for all four database memory
underutilization alerts through those two failures. Each Pod had six fallback samples in the
18-minute comparison. SMTP accepted zero underutilization notifications in that window.

The East backup completed at 10:31:22 UTC. Both replicas had already started successful
scrapes. The next scrapes published the completion about 80 to 87 seconds after the Job
finished. Both replicas and the public route matched the native completion at 10:33:23 UTC.

- [Scrape timing and alert continuity](../../../tmp/tasks/dev/east-backup-scrape-1047-20261129-jQeq0pne/README.md)

## November 29 afternoon recurrence

Four more main-proxy OOM kills interrupted both replicas at 12:56:23, 13:07:22, 13:09:22, and
13:11:22 UTC. The restart count rose from 17 to 21. The proxy kept its 40 MiB limit. Paired
failure windows overlapped by 5.33 to 6.12 seconds. In the same six hours, 359 pairs of
successful scrapes overlapped, with a maximum overlap of 26.67 seconds.

Replica 1 reset four database memory timers after the last kill. The boundary fix qualified by
13:55:22 UTC. Both replicas kept all four timers through 120 later successful scrapes each. The
West and East audit copies recorded zero SMTP acceptances for those warnings in the incident
and post-rollout windows. The project account still cannot patch the shared Deployment. See the
[paired scrape and delivery checks](../../../tmp/tasks/dev/ksm-proxy-1556-20261129-SZtSSc/README.md).

## November 29 late recurrence

Both replicas matched the 17:24:25, 20:10:22, and 20:32:24 UTC failed scrapes to main-proxy OOM
kills. The Pod stayed the same, and the restart count rose from 21 to 24. The three container
lifetimes reached sampled peaks of 40.20 to 40.90 MiB against the 40 MiB limit. Around the
latest kill, successful scrapes carried about 2.97 million samples. The earlier 64 MiB fixture
used the same image and a similar sample count.

The owner still needs the deployed configuration and the proxy and kubelet records to check an
increased memory limit in production. The project account cannot patch the shared Deployment.
See the
[exact memory and scrape comparison](../../../tmp/tasks/dev/ksm-memory-handoff-2101-20261129-F21McOCH/README.md).

## November 30 recurrence

Both replicas matched the 01:35:25 UTC main scrape failure to an OOM kill on the same proxy
Pod. Its restart count reached 25. The sampled container lifetime peak reached 40.59 MiB
against the 40 MiB limit. Nearby successful scrapes carried about 2.99 million samples.

All four database memory timers kept their individual start times through the incident. Replica
1 still showed the earlier Pacific timer. Replica 0 kept the replacement timer pending. Both
audit copies showed zero accepted failure or recovery notifications for those warnings through
04:20 UTC. The monitoring owner still needs to review the proxy memory limit.

- [Proxy and timer history](../../../tmp/tasks/dev/ksm-proxy-0418-20261130-BnB92BGq/timer-verified.json)
- [West audit](../../../tmp/tasks/dev/ksm-proxy-0418-20261130-BnB92BGq/audit-west.json) and
  [East audit](../../../tmp/tasks/dev/ksm-proxy-0418-20261130-BnB92BGq/audit-east.json)
