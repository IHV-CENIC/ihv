# IHV - TODO Tasklist

Status markers: `[ ]` unstarted, `[/]` in progress, `[WAIT]` waiting (its `Wait:` sentence
names the trigger), `[SKIP]` blocked (its `Blocker:` sentence names the blocker), and `[x]`
done.

## Pending

### Urgent

- [WAIT] Stop media loss on the Mac Studio. Each lost original existed only in a two-way sync
  folder, and S3 never held it. We approved phases 1 and 2 on December 14: land new media in S3
  within 15 minutes, check every Mac Studio tree, and stop every sync and cleanup tool from
  deleting or replacing media. [Plan](tmp/tasks/storage/no-media-loss-1214/README.md) Wait: the
  subitems.
  - [WAIT] Find why Nextcloud answers 403 when it finishes a 3.5 GiB chunked upload. On
    December 15 the first sync counted that error, but the file was whole on the server. Our
    guess is a finish that timed out while the server joined the chunks, and a retry that found
    them gone. rclone shows such a retry only at debug level. The push now keeps the compressed
    debug log of each failed rclone command in `~/Library/Logs/ihv/nextcloud-push-rclone/`, and
    a failed share tries again after one hour, not one day. Wait: our approval for the Mac
    Studio deploy with `storage/macos/install.sh --only-nextcloud-push`, and then the next 403.
  - [WAIT] Alert when a daily sync replaces a server file version that the Mac never had. The
    push now keeps the size and time of each version that the Mac had. After a sync that
    replaced files, it lists the held old versions and records each one that differs as
    `server_replaced`, and the `nextcloud-push` watchdog check alerts on them. The first sync
    after the deploy has no versions yet, so each file that it replaces alerts. Wait: our
    approval for the Mac Studio deploy with `storage/macos/install.sh --only-nextcloud-push`
    and `storage/macos/deploy_mac_watchdog.sh`.
  - [SKIP] Find why the server lists chunk-named pieces in place of a finished upload. It
    happened with client 4.0.8 in March and July, and with client 34.0.2 in August. Blocker: no
    client sync log covers those days, and the Nextcloud client has not run on the Mac Studio
    since December 15. The rclone push replaced it, so no new case can occur there.
    [Record](tmp/tasks/dev/pass6-followups-1213/mac/nextcloud-originals-1214.md)

- [WAIT] Confirm the first replacement writer Pod after a failure. Check that it gets the
  destination lock, loads the saved proofs, and continues with the next unproven batch. Record
  the lock wait. Wait: the next failed East writer Pod.
  - [x] Confirm the first retry of a daily backup other than the East mirror. On December 17
        node remediation on `fiona8.ucsc.edu` deleted the first Pod of
        `ihv-s3-to-cephfs-nightly-29957880` at 02:47 UTC with no log. The retry Pod took over
        the lease and finished the sync at 03:53 UTC. Prometheus keeps the node taints and Pod
        phases.
        [Check](tmp/tasks/dev/data-protection-check-1217/README.md#nightly-s3-to-cephfs-sync-at-0231-utc)

- [WAIT] Create and verify daily East and Pacific mirrors of West ihv-data. Keep the West
  refresh and its writers active. Reuse the existing Pacific claim and paths. Retain replaced
  files and disable destination deletions. Keep each regional schedule suspended until its full
  receipt passes an independent destination-only readback. The CronJob run at 10:13 UTC on
  December 11 published the first full East receipt at 12:09 UTC, with 1,021,082 files and 8.94
  TB. The East reader passed it on December 12, and the East schedule is active again. The run
  of December 13 reused proofs and took 54 minutes. Wait: the reader check in the subtasks, and
  the Pacific repair.
  [December 11 run](tmp/tasks/dev/backup-retries-1210/README.md#cronjob-run-of-december-11)
  [Natural copy](tmp/tasks/dev/east-natural-copy-1205/README.md)
  - [SKIP] Retry the Pacific seed after a repair of Pacific Ceph. Do not recheck Pacific Ceph
    health until then. The Pacific retry ended at its 72-hour deadline at 01:40 UTC on December
    2, and its Pod is gone. At 03:17 UTC on December 3, Pacific Ceph still reported slow
    metadata I/O and five incomplete placement groups, as it has since at least November 30.
    Only a platform repair can clear incomplete groups. After the repair, verify that the
    destination lock is free before any new writer starts. Run the next retry on the original
    claims with one CPU and 2 GiB.
    [Retry end and health](tmp/tasks/dev/pacific-retry-end-1202-jHLagzzP/README.md),
    [client trace](tmp/tasks/dev/pacific-client-trace-0354-20261130-CxjiJWFQ/README.md), and
    [lock and admission checks](tmp/tasks/dev/pacific-cross-node-lock-20261130-DTwlnlP4/README.md).
    Blocker: Pacific Ceph reports incomplete placement groups, and only a platform repair can
    clear them. The NRP admins have not answered.

### Priority

- [x] Decide whether the CNPG `postgres` containers get an active-file estimate in the memory
      alerts. On December 15 and 16 `IHVWorkloadMemoryCritical` fired for the ThingsBoard
      replica `thingsboard-native-postgres-1` at 91.6% of its limit, with 6.0% to 6.1% without
      active file. On December 16 we chose the Kafka estimate for these containers. It clears
      the warning and the critical alert below 70%. The Kafka critical alert keeps the full
      working set. The rule went live at 23:25 UTC, and the replica's critical alert cleared.
      [Change](tmp/tasks/dev/postgres-active-file-1216/README.md)

- [x] Find why the Splat runtime layer test once saw macOS `._` metadata entries in the layer
      tar. Done December 16: macOS tar writes a `._` entry for each file with an extended
      attribute, and macOS tags some new files with `com.apple.provenance`. A new test sets an
      attribute and failed each time. The stager now runs tar with `COPYFILE_DISABLE=1`.
      [Evidence](tmp/tasks/dev/runtime-layer-appledouble-1215/README.md)

- [WAIT] Stop the WAL receipt check before its Job deadline, so a slow run keeps its log. On
  December 9 two runs at 18:36 and 20:36 UTC reached the 300-second deadline. Kubernetes
  deleted the Pods, so no log stayed, and each failure paged.
  [Time limit](tmp/tasks/dev/wal-receipt-time-limit-1210/README.md) The time limit is live from
  15:45 UTC on December 11. On December 14 at 06:10 UTC a run met two S3 TLS handshake timeouts
  and stopped at 240 seconds with its result line, and the check saved its log. Wait: the
  coordinated restart in the last subtask.
  - [WAIT] Apply the `core-services` node exclusion to the Central alert-audit Cluster
    `ihv-alert-audit-postgres`. The manifest holds it from December 10, and `kubectl diff`
    shows only the new affinity. An affinity change restarts the single instance. Wait: the
    next coordinated restart of `ihv-alert-audit-postgres`.

- [WAIT] Confirm the first idle user server cull after the culler role fix. When a user server
  stays idle for one hour, check the hub log for the culler's delete request and a 2xx
  response. [Culler role](tmp/tasks/dev/jhub-culler-role-1203/README.md) Wait: a user server
  that stays idle for one hour. Prometheus shows no user server Pod from November 28 to 03:05
  UTC on December 9, and the culler polls every 10 minutes with HTTP 200. The hub restarts at
  03:00 UTC every second day and loses its log, so read the log before the next restart, at
  03:00 UTC on December 13. The restart on December 9 lost a log from a time with no user
  server.
  [Check](tmp/tasks/dev/waits-check-1209/README.md#hub-culler-log-at-the-december-9-restart) At
  02:40 UTC on December 11 the saved log still had no user server since 03:05 UTC on
  December 9.
  [Log check](tmp/tasks/dev/jhub-culler-role-1203/README.md#log-before-the-december-11-restart)
  At 18:21 UTC on December 12 the hub log since the 17:06 UTC upgrade on December 11 had one
  sign-in that opened the spawn page, but no server started. Prometheus showed no `jupyter-*`
  Pod in the 40 hours before. Read the log again before the 03:00 UTC restart on December 13.
  [Hub log](tmp/tasks/dev/waits-check-1212/README.md#jupyterhub-culler) At 02:59 UTC on
  December 13, before the restart, the log still had no user server. The culler polled 88 times
  since 18:21 UTC on December 12, all with HTTP 200. At 17:04 UTC on December 14 the log since
  the 03:06 UTC restart on December 13 had 228 culler polls with HTTP 200 and no user server.
  [Hub log](tmp/tasks/dev/waits-check-1214/README.md#jupyterhub-culler) We missed the read
  before the 03:00 UTC restart on December 15, but Prometheus showed no user server Pod in the
  12 hours before it, so the lost log had no cull. Read the log again before the 03:00 UTC
  restart on December 17.

- [SKIP] Act on the NRP admins' answer about the CSI `MountDevice` stalls. From 02:45 to about
  14:40 UTC on December 3 the Central InfluxDB backup claim on `nrp-c16.nysernet.org` waited up
  to 15 minutes to mount. Twenty-eight Central Jobs failed at their deadlines, and each failure
  alerts. The stall then ended without a change, and every Central Job from 14:30 UTC passed.
  Two West CephFS volumes stalled on other nodes near 05:30 UTC. Central Ceph still reports
  slow operations. Namespace access cannot read the CSI node plugin or Ceph logs. The note for
  the admins now has the end time. Wait for us to report the answer from the admins. If the
  stall returns, add its window to the note. It returned on West CephFS from about 02:00 UTC on
  December 15, after 32 of 318 West OSDs went down at 00:07 UTC with `PG_AVAILABILITY`. New
  Pods on four West CephFS volumes waited on six nodes, and `ihv-mcp` had no ready replica from
  02:01 to 06:08 UTC. The stall ended near 06:05 UTC, after `PG_AVAILABILITY` and the MDS
  warnings cleared at 05:58 UTC. The note has the window and its end.
  [December 15 record](tmp/tasks/dev/west-ceph-osd-outage-1215/README.md)
  [Stall record](tmp/tasks/dev/influx-central-mount-1203/README.md#end-of-the-stall) and
  [note for the admins](tmp/tasks/dev/influx-central-mount-1203/nrp-admin-note.md) Blocker:
  only the NRP admins can read the CSI node plugin and Ceph logs. We must report the answer
  from the admins.

- [x] Make the ThingsBoard South-East copy a backup mirror too, and keep the hibernated mirrors
      current. We decided on December 13: East keeps running, South-East becomes a hibernated
      mirror like Pacific, and both mirrors stay current. Done December 17.
  - [x] Hibernate `thingsboard-postgres-south-east` and keep its claims. Remove it from the
        regional alerts. Done December 13. Its Pod stopped at 17:34 UTC, both claims stay
        Bound, and the regional alerts watch only East.
        [Record](tmp/tasks/dev/thingsboard-south-east-mirror-1213/README.md)
  - [x] Give each hibernated mirror the West WAL archive as a second WAL source. The primary
        keeps only about 4 hours of WAL. Done December 13. Woken for one minute, Pacific
        restored nine segments from the archive, streamed again with 0 lag, and hibernated
        again. [Record](tmp/tasks/dev/thingsboard-mirror-refresh-1213/README.md)
  - [x] Write a daily job that wakes each hibernated mirror, waits until it streams, and
        hibernates it again. Done December 13. `sensors/thingsboard/mirror_refresh.py` runs
        from the CronJob `thingsboard-mirror-refresh`, and the CronJob alert rules watch it.
        Each mirror's readiness probe now uses the `streaming` strategy, so its Pod is Ready
        only when it streams. Run from the repository with a kubectl client, the module
        refreshed South-East in 172 seconds and hibernated it again.
        [Record](tmp/tasks/dev/thingsboard-mirror-refresh-1213/README.md)
  - [x] Check the first run of the CronJob `thingsboard-mirror-refresh`. We applied it at 09:21
        UTC on December 14, after the move to runtime `5774be45`, which ships
        `sensors/thingsboard/mirror_refresh.py`. The CronJob alert rules that name it are live
        from 07:20 UTC on December 14.
        [Apply](tmp/tasks/dev/pass6-followups-1213/README.md#7-failure-runtime) The first run
        failed at 05:51 UTC on December 15. Pacific streamed after 1,142 seconds and hibernated
        again. South-East did not stream within 2,700 seconds, during the West Ceph outage.
        CloudNativePG holds the hibernation of a cluster that is not healthy
        (`WaitingForHealthy`), so South-East still replays WAL at about 3.6 segments a minute
        and hibernates when it streams.
        [Record](tmp/tasks/dev/thingsboard-mirror-refresh-1213/README.md#first-run-december-15)
        South-East streamed and hibernated at 07:07 UTC on December 15. The second run, on
        December 16, timed out on South-East again, with no Ceph outage. South-East streamed
        after 5,318 seconds and hibernated at 06:09 UTC, and Pacific needed 767 seconds. So the
        CronJob now passes `--ready-timeout-seconds 10800` with a Job deadline of 22,200
        seconds, live at 15:33 UTC on December 16. Manual Job
        `thingsboard-mirror-refresh-manual-1216` started at 15:33 UTC.
        [Audit](tmp/tasks/dev/alert-audit-1216/README.md#mirror-refresh-timeout) The manual Job
        refreshed both mirrors and hibernated them again by 16:23:56 UTC: South-East after
        2,561 seconds and Pacific after 394 seconds. The scheduled run at 04:40 UTC on December
        17 passed with the longer timeout: South-East streamed after 3,037 seconds and Pacific
        after 481 seconds, and the Job completed at 05:40:23 UTC with both mirrors hibernated.
        [Run](tmp/tasks/dev/thingsboard-mirror-refresh-1213/README.md#run-of-december-17)

- [WAIT] Review overdue node exclusions against their original workloads. Use standalone Jobs
  for diagnostics. Keep each hold until its workload passes. Track exact CronJob ownership when
  qualifying natural runs.
  [Reviewer and ownership audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md#cronjob-ownership)
  Wait: the December 18, 19, 22, and 23 reviews in the subtasks.
  - [x] Review the seven records kept on December 9. Done December 16. Copies on
        `gpn-fiona-mizzou-7` and `pas.hart2` started in 14 to 72 seconds, so Mizzou left the
        registry, and `pas.hart2` kept only its PurpleAir, S3 mirror and Hartford holds. The
        CVAT autoscaler selects us-west nodes only, so its holds on Mizzou, `pas.hart2` and
        `pas.minn` went too. The CVAT TLS check now avoids `k8s-haosu-03` and `k8s-haosu-07`,
        where it stalled at container start. 23 live CronJobs took the change at 17:00 UTC. The
        CNPG Clusters, `map-postgis` and `map-stac-api` take it at their next coordinated
        restart. [December 16 review](tmp/tasks/dev/node-review-1216/README.md)
  - [WAIT] Recheck `hcc-chase-shor-c4709`, which was not Ready at 10:55 UTC on December 16.
    Wait: December 19, 72 hours after that minute.
  - [WAIT] Review the five other records kept on December 16. Wait: their review date,
    December 23.
  - [x] Review the 23 rules kept on December 8 for a current fault by December 15. Done
        December 15. Each node still showed its fault, so all 23 rules stay.
        [December 15 review](tmp/tasks/dev/node-review-1215/README.md)
  - [WAIT] Recheck `nrp-01.laccd.edu`, which had 30 not-Ready minutes in seven days on
    December 15. Wait: December 19, when they leave the seven-day window.
  - [WAIT] Review the 22 other rules kept on December 15. Wait: their review date, December 22.
  - [WAIT] Review the 14 records kept on December 11. Each one still had a fault or did not
    meet the release rule. [December 11 review](tmp/tasks/dev/node-review-1211/README.md) Wait:
    their review date, December 18.
  - [WAIT] Review the 18 records due January 2. Their workloads have no copy that runs without
    side effects.
    [December 3 probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/README.md#registry-result)
    Wait: their review date, January 2.
  - [x] Recheck the `starlightdtn108` and `gdc-mren-dtn` CoreDNS paths on December 11 with the
        Northwestern native Jobs. On December 4 `starlightdtn108`, and on December 8
        `gdc-mren-dtn`, could not reach the CoreDNS Pod on `ps-sdmz.southalabama.edu` over UDP
        or TCP, and the control node could.
        [December 4 check](tmp/tasks/dev/northwestern-dns-1204/README.md) and
        [December 8 check](tmp/tasks/dev/node-review-1208/README.md#gdc-mren-dtn-dns-probe) At
        05:02 UTC on December 11 both nodes still timed out to that Pod in all 10 rounds, and
        the control node passed all 450 checks. Their holds stay until December 18.
        [December 11 check](tmp/tasks/dev/node-review-1211/README.md#northwestern-dns-probe)
  - [x] Review the `core-services` profile on December 11 with a new seven-day boot count. Four
        of the moved services now share `exp-19-11.sdsc.optiputer.net`. Count
        `k8s-haosu-07.sdsc.optiputer.net` too. It booted 4 times in seven days, the last at
        10:59 UTC on December 4. In the next 80 minutes, two short-deadline Jobs on it failed
        while the node went not Ready. On December 5 three alert senders on it and two on
        `k8s-haosu-03.sdsc.optiputer.net` failed by deadline, after image pulls waited 1 to 9
        minutes in the node queue. [Failures](tmp/tasks/dev/haosu07-deadlines-1204/README.md)
        On December 11 `ucm-fiona01` booted 44 times in seven days, `ry-gpu-08` 33, and
        `k8s-chase-ci-07` 26, so the profile keeps its nine nodes. `exp-19-11` and
        `k8s-haosu-07` booted once each, so `k8s-haosu-07` does not join it. The hub now uses
        the profile too.
        [Boots](tmp/tasks/dev/node-review-1211/README.md#core-services-profile)
  - [WAIT] Apply the December 2 `gdc-mren-dtn.scidmz.northwestern.edu` exclusion to the five
    CNPG Cluster consumers at their next coordinated restart. An affinity change restarts their
    instances. On December 3 an affinity-only patch added the exclusion to the four CronJobs
    that lacked it. The `map-postgis` StatefulSet has zero replicas, so its repository template
    went live at 04:34 UTC with the exclusion and the `b1629f33` TLS sidecar. Watch that
    sidecar at its first scale-up.
    [Drift review](tmp/tasks/dev/node-review-1202-Kp3sWq8z/postgis-drift-1203/README.md) At
    18:45 UTC on December 7 the West writer `map-postgis-west-recovery-20261002` took the
    exclusion at its restart onto the archive image. The other live CNPG Clusters do not have
    it yet.
    [Rollout](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-map-postgis-1207/README.md#writer-rollout-on-the-archive-image)
    Wait: the next coordinated restart of each other CNPG Cluster consumer.
  - [SKIP] Keep the Chase CI 01, Haosu-21, and Haosu-22 GPU holds while taints or GPU capacity
    block the original workload checks. At 22:34 UTC on December 3, all three still had the
    `nautilus.io/issue` taint, and Haosu-22 also had a `self-node-remediation` taint. At 07:45
    UTC on December 9 Chase CI 01 had no `nautilus.io/issue` taint, but it had the
    `nvidia.com/gpu=nodeshutdown` taint and 0 allocatable GPUs. Haosu-21 and Haosu-22 still had
    the `nautilus.io/issue` taint and 0 allocatable GPUs.
    [GPU rule review](tmp/tasks/dev/node-review-1013-20261126-3yAIqN/README.md) Blocker: the
    `nautilus.io/issue` taints and GPU capacity block the original workload checks. Only the
    platform can remove the taints.
  - [WAIT] Qualify production delivery and capture on `bak-hpc1.csub.edu`. The node was
    cordoned at 02:14 UTC on December 4, so its copies could not run.
    [CSU retry fixture](tmp/tasks/dev/csub-retry-nPJEGi/README.md) and
    [December 4 review](tmp/tasks/dev/node-review-1204/README.md#current-faults) On December 11
    it was no longer cordoned, but it had 13 not-Ready minutes in seven days, the last at 21:05
    UTC on December 10. [December 11 review](tmp/tasks/dev/node-review-1211/README.md) Wait:
    the December 18 review.
  - [WAIT] Qualify scheduled backend backup and coordinated cloud capture on Fullerton GPU 06.
    Namespace access cannot trace the link that drops full-size TLS segments. Keep the hold.
    Repeat the paired TLS Jobs monthly, and clear the hold only after the default attempts
    pass.
    [Paired TLS checks](tmp/tasks/dev/fullerton-cvat-recheck-2025-20261129-plcywMdN/README.md)
    Wait: the next monthly paired TLS check, about December 29.

- [WAIT] Qualify consistent alert state across both public Prometheus replicas. Compare each
  named replica with the public endpoint. Keep the bridge's union by alert identity and require
  readable rule state from both replicas before recovery. Preserve routing and notification
  state. Wait: a later replica check or an exporter recovery, as the subtasks describe.
  - [WAIT] Namespace access cannot read the public routing, proxy, or kubelet records, or
    repair kube-state-metrics. The bridge reads both named replicas and keeps an alert that
    either one reports, so a lagging replica cannot hide an alert. Keep that union and record
    each replica mismatch that a later check finds. At 03:17 UTC on December 3, all three
    sources reported the same firing alerts. Only pending alerts on short-lived Dagster step
    Pods differed. At 21:34 UTC on December 3 and 00:02 UTC on December 4, all three reported
    the same 14 alerts. At 12:17 and 17:23 UTC on December 4, all three reported the same 4 and
    12 alerts. At 06:59 UTC on December 5, replica 0 lacked one firing alert for a Job that
    failed one minute before. Forty-two seconds later all three had it. At 14:15 UTC on
    December 7, all three reported the same 8 alerts. At 11:44 UTC on December 8, each source
    reported 14 alerts. Replica 0 held the `thingsboard-timescaledb-0` memory alert as pending,
    because a 75-second gap in its memory samples at 09:01 UTC started the timer again. The
    other two sources held it as firing. At 00:46 UTC on December 9, all three reported the
    same 14 alerts. At 15:40 UTC on December 10, replica 0 held the CPU underuse alert of the
    East writer as pending, and the other two sources as firing. The two replicas saw the ratio
    pass 0.20 in different minutes.
    [Replica check](tmp/tasks/dev/prom-replica-check-1202-gAsQqn7b/README.md)
    [Proxy deployment and failure windows](k8s/monitoring/incidents/2026-11-26-kube-state-metrics-proxy-oom.md)
    and
    [public routing check](tmp/tasks/dev/central-prometheus-dedup-20261125-8NseRU/README.md).
    Wait: a replica mismatch in a later check. Namespace access cannot see the routing records.
  - [WAIT] Verify pending memory timers through exporter recovery. The guard requires fresh
    memory samples for every expected container under the same Pod UID.
    [Full-rule replay](tmp/tasks/dev/memory-rule-replay-2256-20261126-Yy69Xc/README.md) Wait:
    the next kube-state-metrics exporter recovery. Namespace access cannot repair the exporter.

- [WAIT] Apply the West-first rule to the other persistent database Pods outside West. These
  ran on East, south-east, or Pacific storage on December 2: ThingsBoard PostgreSQL `east`,
  `pacific`, `south-east`, and `east-expiry-drill`, TimescaleDB `east` and `pacific`, CVAT
  PostgreSQL `east` and `pacific`, alert-audit PostgreSQL `east`, and the East and Pacific
  PostGIS recovery clusters. Replace each with a scheduled mirror and failover steps. The
  ThingsBoard `pacific` copy is hibernated since December 13, with the West archive as its
  mirror. A design on December 3 proposes WAL archiving to regional buckets and recovery
  drills, with a first trial on the alert-audit database that needs our approval.
  [Design](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/database-mirror-design.md) On
  December 4 the preparation found that the alert-audit image has no `barman-cloud` tools, so
  the trial first changes it to `ghcr.io/cloudnative-pg/postgresql:18.7-system-trixie`. Both
  databases use the `C` collation, so the C library change keeps index order. In-tree archiving
  ends in CloudNativePG 1.32.0, and its plugin needs an operator-namespace install. The archive
  patch and a drill cluster passed server dry runs.
  [Trial preparation](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md)
  We approved the trial on December 5. It used in-tree archiving, because namespace access
  cannot install the plugin. At 07:40 UTC the cluster archived WAL, but the CloudNativePG image
  has no account for UID 70, which owns the data. Peer authentication failed, so the cluster
  went back to the Alpine image at 07:57 UTC with the same claims.
  [Trial](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md#trial-on-december-5-rolled-back)
  Image `ihv-alert-audit-postgres` adds that account and passed a local build and a peer
  authentication check.
  [UID 70 image](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md#uid-70-image)
  The repeat at 08:42 UTC used the published image with the tag `18.7-ihv.1` and no
  `retentionPolicy`. The database was down for about 3 minutes. WAL archiving works, and the
  first base backup completed at 08:48 UTC. A drill cluster in East recovered from the archive
  and matched the West rows at 08:47 UTC. The failure alert now fires only while the newest
  archive attempt failed, so a short S3 outage does not page.
  [Repeat](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md#repeat-on-december-5-with-the-uid-70-image)
  Each further database restarts a production writer, so it needs our decision. Six Pods read
  West claims from nodes outside West. The CVAT and JupyterHub deploys at 02:17 UTC on December
  3 moved five of them to West nodes: two CVAT workers, ClickHouse, kvrocks, and the hub.
  [Deploys](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/deploy-1203/README.md) At 03:58
  UTC the WebDAV server moved to `k8s-u200-00.calit2.optiputer.net` in West. Its West
  preference comes from commit `c63ce276`, and it answered HTTP 200. All six Pods now run in
  West. [WebDAV move](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/webdav-apply/apply.log)
  The Pacific replica memory task ends when that replica retires. Delete no claim or database
  resource without our approval for that object, because an operator can delete its claim.
  [Inventory](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/README.md) ThingsBoard and Map
  PostGIS West began archiving on December 7. Wait: the remaining subtasks.
  - [WAIT] Move the Map PostGIS regional recovery clusters to `ihv-map-postgis:18.6-ihv.1` at
    their next coordinated restart. The active East replica has the image. Apply it to Pacific
    and any retained replica when it returns to service. Wait: a coordinated restart of one of
    those replicas.
  - [WAIT] Delete the drill cluster `thingsboard-wal-drill-east` in `nrp-thingsboard` and its
    claims `thingsboard-wal-drill-east-1` (25 GiB) and `thingsboard-wal-drill-east-1-wal` (5
    GiB) on `rook-ceph-block-east`. The drill passed on December 7 and is hibernated. Wait: our
    approval for each object.
  - [WAIT] Delete the drill cluster `map-postgis-wal-drill-east` in `ihv-cenic` and its claims
    `map-postgis-wal-drill-east-1` (30 GiB) and `map-postgis-wal-drill-east-1-wal` (5 GiB) on
    `rook-ceph-block-east`. The drill passed on December 7 and is hibernated. Deleting the
    cluster also deletes both claims. Wait: our approval for each object.
  - [WAIT] Keep or delete the ThingsBoard base backup 1 objects under
    `thingsboard-native-postgres/base/20261207T173712/` in the archive path. That backup began
    in a segment that the archive does not have, so it cannot start a restore. Wait: our
    decision.
  - [x] Install staggered daily base backups for alert-audit, ThingsBoard, and Map PostGIS.
        Keep the existing East S3 destinations and leave expiry off.
        [Schedules and retention](storage/README.md#postgresql-base-backups)
  - [WAIT] Verify each first scheduled backup and measure restores from the fresh December 11
    backups. Alert-audit restored backup `20261211T182656` and matched 6,857 source events.
    Wait: the first scheduled runs and the fresh ThingsBoard and Map PostGIS restores. Keep the
    existing drill copies until the new restores pass and each deletion is approved.
  - [WAIT] Qualify a namespace-owned WAL archiver before CloudNativePG 1.32 removes in-tree
    `barmanObjectStore` archiving. A WAL-G Job backed up an isolated PostgreSQL fixture,
    streamed its WAL to East S3, and restored it to the chosen point. Wait: qualify failover,
    retained WAL limits, and recovery with the production cluster layout before cutover.
    [Probe output](tmp/tasks/dev/cnpg-backup-qualification-1211/walg-namespace-proof.log)

### Maintenance

- [x] Review [REORG.md](REORG.md) and recommend changes to the migration plan.
      [Local review](tmp/tasks/dev/reorg-review-1212/README.md)

- [x] Move code out of the remaining live ConfigMaps. ConfigMaps carry only parameters, as the
      Kubernetes ConfigMap guidance describes. The December 9 survey found 55 code ConfigMaps.
      Six more held build contexts: two notebook Dockerfiles and four `buildctx-*` archives.
      All 61 are archived in
      [k8s/archive/configmaps/2026-12-09/](k8s/archive/configmaps/2026-12-09/README.md). The 56
      ConfigMaps outside Helm now hold only parameters or are gone.
      [Inventory](tmp/tasks/dev/configmap-code-inventory-1209/README.md)

- [x] Run a seventh simplify/docs pass of up to 25 slices. It stopped after 21 slices, because
      the candidates ran out. On December 16 we approved candidates 6, 16, and 20 and the
      deletions, and the next item carries them out. The closing full main suite passed 8,980
      tests on a rerun, and the Dagster suite passed 309.
      [Plan](tmp/tasks/dev/simplify-pass-1215/README.md)

- [WAIT] Review the ExifTool pin each quarter. Run `python3 -m dev.tools.check_exiftool_pin`.
  When CPAN has a newer production release, read its change notes for tags that our code reads,
  such as GPS, dates, and DJI or Insta360 tracks. Then set the new version and SHA-256 in
  `dev/install/install_exiftool.sh`, and build the Dagster and sorter images to qualify it.
  Wait: the next review, about March 16, 2027.

- [x] Give each dependency pin one owner, so an update changes one file.
      [Survey and decisions](tmp/tasks/dev/pin-owners-1216/README.md)
  - [x] Keep the AWS CLI, rclone, and npm pins in their installers, as the ExifTool pin is.
  - [x] Move the Dagster and sorter Dockerfiles, manifests, and operator scripts to
        `ingestion/deploy/`, outside their build contexts. The Dagster build also leaves out
        Markdown.
  - [x] Write the Dagster and sorter digests into their manifest and launch default, then
        remove the old pin file and its render step. A digest-only edit left both input hashes
        unchanged.
  - [x] Replace the image values in tests with rules. Add a command that updates one image in
        every file, and a drift report for our own images.
  - [x] Give the three image pairs that must agree one constraints file each, and install the
        notebook images from requirements files.
  - [x] Move s3-mirror to boto3 1.44.19 and the sensor reporting venv to pandas 3.1.2 and
        polars 2.2.0.
  - [x] Replace the package values in `tests/dev/test_container_dependency_pins.py` and the
        vision pin tests with rules.

- [WAIT] Carry out our December 16 pin follow-up decisions. Wait: our decision on the held
  builds below. [Follow-ups](tmp/tasks/dev/pin-owners-1216/README.md#follow-ups)
  - [x] Delete `k8s/images/update_failure_runtime_image.py`. `image_pins update` releases the
        failure runtime, and the runtime test counts its references.
  - [x] Give the semantic launcher image and its GPU Jobs one zstandard version. The Jobs now
        install 0.26.0, and a test requires the launcher's version in the Job.
  - [x] Pin a digest on each tag-only image reference, and require a digest by rule. 18
        third-party images now name a digest, and 23 tests check images by rule.
  - [x] Write the sensor and map digests into their manifests, as our December 16 option A does
        for our other images. Our December 16 choice: the whole map stack, so the sensor
        ingestion, sensor reconciliation, frontend, Better Auth, and field capture API and STT
        images.
    - [x] Move the two sensor ingestion manifests out of the sensor image build context, to
          `ingestion/deploy/sensors/k8s/`, as the Dagster files did.
    - [x] Write the 6 image digests into their manifests. Stop the render step in
          `map/scripts/deploy_map_stack.sh` and in the reconciliation docs, and remove
          `sensors/config/runtime-images.env`.
  - [x] Build the images that changed, deploy them, and verify each one. Check that s3-mirror
        passes `pip check` with its unlocked boto3 dependencies.
        [Deploy](tmp/tasks/dev/pin-owners-1216/README.md#deploy-of-pipeline-98265) Each changed
        build runs and passes its check, the first scheduled sorter run included.
  - [WAIT] Decide whether to roll out the builds with no source change, the databases, and the
    stateful consumers of the operations image. The next frontend build is one of them, because
    only a builder comment changed its input hash. Wait: our decision.

- [x] Carry out our December 16 decisions on the seventh simplify/docs pass.
      [Decisions](tmp/tasks/dev/simplify-pass-1215/README.md#december-16-decisions)
  - [x] Candidate 20: move the Mac Studio watchdog into `storage/scripts/mac_watchdog/` and
        `storage/macos/`, and redeploy it on the Mac Studio.
  - [x] Deletions: save the 3 live RBAC objects of the image-archive publisher, then delete
        them and the publisher files.
  - [x] Keep each manual sensor export and Weather.gov script that still works and duplicates
        no module. Delete the others.
  - [x] Candidate 16: keep package paths in the 4 flat-copy folders. Rebuild the InfluxDB
        runtime and s3-mirror images, and switch their 11 manifests to the new commands.
  - [x] Candidate 6: give the six in-cluster image builders one build flow.
  - [x] Pin an ExifTool release that stays downloadable. The Dagster build in pipeline 98142,
        the first run of the shared build flow, failed: SourceForge and exiftool.org keep only
        the 10 newest releases, and the pinned 13.59 is gone from both. It was a development
        release, so CPAN never had it, and BackPAN has no copy. So no Dagster, sorter, or I360
        MediaSDK image could build. The fix pins 13.68, the newest CPAN release, which BackPAN
        keeps for good. The installer tries CPAN, then BackPAN, and the I360 image now uses it
        too. Three upstream sources gave the same SHA-256 for 13.68. Changes since 13.59 that
        touch our inputs: timed GPS for more DJI models (13.60), DJI `NRSetting` renamed to
        `NoiseReduction` (13.61, which no code reads), and Insta360 X6 trailer patches (13.64).
        No cache keys on the ExifTool version, so a rebuild reprocesses no media. Pipelines
        98173 and 98185 built the Dagster and sort-unsorted images with the new pin. The
        deployed images keep 13.59 until their next rollout.

- [WAIT] Deploy the reconciler fix that keeps an earlier quarantine copy in place, so the
  nightly pre-upload reconciler stops moving the same two files each day. On December 12 to 15
  it moved `DJI_202512131639_004_Timestamp.MRK` and `DJI_20260219124908_0001_D_point0.MP4` from
  its last quarantine folder into a new one. The repo fix writes a `kept_in_quarantine` row
  instead. After the deploy, check that the next report has no `moved` row for them. Wait: our
  approval for the Mac Studio deploy with `storage/macos/install.sh --only-nightly`.
  [Record](tmp/tasks/dev/pass6-followups-1213/README.md#mac-bundles) and
  [moves](tmp/tasks/dev/pass6-followups-1213/mac/reconcile-moves-1215.log)

- [WAIT] Daily: run the data-protection Job check with `--log-dir`. Record each new failed or
  late Job in its task, with the saved logs. The check sends no message. Earlier checks:
  [December 10](tmp/tasks/dev/data-protection-check-1210/README.md),
  [December 10 afternoon](tmp/tasks/dev/failed-jobs-1210-pm/README.md),
  [December 11](tmp/tasks/dev/data-protection-check-1211/README.md),
  [December 12](tmp/tasks/dev/data-protection-check-1212/README.md),
  [December 13](tmp/tasks/dev/data-protection-check-1213/README.md) and
  [December 14](tmp/tasks/dev/data-protection-check-1214/README.md). The December 15 check at
  11:30 UTC found 7 failed Jobs and no late Job. One East alert-audit backup lost DNS, and two
  WAL receipt runs stopped at their limits. Later runs of both passed. The Qdrant snapshot
  failed because the Qdrant restart retried seven times while `ihv-mcp` could not mount West
  CephFS. The December 16 snapshot item owns that follow-up.
  [Check](tmp/tasks/dev/data-protection-check-1215/README.md) The December 16 check at 16:50
  UTC found only the known manual East mirror failure. No data-protection Job failed after
  December 15. The CVAT TLS check and the failed-Job archive reached their deadlines on
  `k8s-haosu-03` and `k8s-haosu-07` during container start, so the TLS check now avoids both.
  [Check](tmp/tasks/dev/data-protection-check-1216/README.md) The December 17 check at 09:30
  UTC found 3 Jobs to review. Image pulls timed out for one West alert-audit backup, and later
  runs passed. Node remediation deleted the first nightly S3 to CephFS sync Pod, and its retry
  passed. [Check](tmp/tasks/dev/data-protection-check-1217/README.md) Wait: the December 18
  run, after the Mac Studio backup at 09:20 UTC.

- [WAIT] Recover the full SRT sidecars of B-North clip 0005 from July 23,
  `DJI_20260723141823_0005_{D,F}_point187.SRT`. Both copies in
  `IHV/SORTED/BLOCKS/B-North/2026-07-23/m3m/DJI_202607231342_008/` stop at 1 MiB, and the `_D`
  sidecar ends inside record 2,834 of about 3,865. A listing of all 1,984,876 objects in the
  bucket found no other copy. The missing records cover the return and landing, so the Splat
  frame selection loses no sensor pass. Wait: an original copy from the flight's SD card or
  upload computer, which only we can supply.
  [Record](tmp/tasks/splat/route-frames-1213/README.md#truncated-sidecar)

## Deferred

- [WAIT] Qualify the coordinated relay schedule if the East writer starts to use
  `--verification-session`. The live East CronJob passes no arguments, so it runs the
  sequential writer. Each check below needs a full production relay run and an independent
  readback. Wait: an East writer that uses `--verification-session`.
  - Check relay passes in batches. A relay run now checks each pass as one batch, so a deadline
    loses that pass's proofs. The sequential East writer saves proofs after each batch of about
    30 minutes of reads.
  - Measure the bounded writer metadata checks during a full proof merge. Preserve proof order
    and atomic output.
    [Writer validation](tmp/tasks/dev/priority-waits-0146-20261127-bR8LiJ/README.md)
  - Release reader reservations after each checksum report. Bind each relay to the exact writer
    UID and its remaining time budget.
    [Scheduled launcher check](tmp/tasks/dev/mirror-scheduled-1128-y7AsdxG9/README.md)
  - Measure the bounded East reader metadata scan. Preserve both fingerprint checks and sorted
    checksum proofs.
    [Reader validation](tmp/tasks/dev/east-metadata-rate-1236-20261126-KKsXk1/README.md)
- [WAIT] Add an age limit to mirror proofs if the threat model must cover deliberate edits on
  the East claim. A proof stays valid until a file changes, so a person who writes to East can
  edit a file and its proof line together. The independent reader then passes. Wait: a threat
  model that must cover deliberate edits on the East claim.

- [WAIT] Repeat the alert-audit create-only PUT in code if Central read timeouts recur. On
  December 3 one Central run failed after three 30-second read timeouts. Botocore's own retry
  handler ends a timeout after three requests, so the retry hook cannot extend it. The HTTP 412
  check makes a repeated create safe.
  [Read-timeout limit](tmp/tasks/dev/alert-audit-day-1203/README.md#longer-wait-for-central-http-503)
  At 22:21 UTC on December 4 one Central run stored and verified its archive, then failed the
  anonymous privacy check with a refused connection. That check repeats only HTTP 503. The next
  two runs passed. If this recurs, also repeat a refused connection in that check.
  [Log](tmp/tasks/dev/data-protection-check-1205/README.md) Wait: another Central read timeout
  or refused connection failure.

- [WAIT] Wrap the Central InfluxDB snapshot and check CronJobs if a started command loses its
  log again. 17 active CronJobs run no failure-logging wrapper, so the failed-Job sweeper is
  their only capture. A deadline failure deletes the running Pod, so the bundle keeps only
  events. In the seven days to December 4, 8 of 54 deadline failures started their command and
  lost its log. Seven were Central InfluxDB Jobs during the December 3 mount stall. Every
  failure since the sweeper started on December 2 has a bundle. A wrapper needs a new S3
  credential in `nrp-thingsboard` and a grace of about 42 seconds, up from 30.
  [Audit](tmp/tasks/dev/unwrapped-cronjobs-1204/README.md) Wait: another started command that
  loses its log.

- [WAIT] Move the JupyterHub chart to its first stable 5.x release, so the hub and the user
  servers run the same major version. The December 7 notebook images run JupyterHub 6.2.0 in
  the user server, and the hub runs 5.5.5. A local test passed that pair, and only a version
  warning differs.
  [Version check](tmp/tasks/dev/jupyter-profile-move-1207/README.md#hub-and-single-user-versions)
  If the chart's two hub Python files change, the deploy script stops. Then update the copies
  in `notebooks/hub_chart_scripts/` and their `NOTICE`, rebuild the operations image, and pin
  its new digest. Remove the schema overlay when the new hub image ships the string version.
  Wait: a stable chart with JupyterHub 6. On December 7 the chart repository lists only 5.0.0
  development builds with JupyterHub 6.2.0. Check the repository once a week. At 17:05 UTC on
  December 11 it still listed only 5.0.0 development builds, the newest
  `5.0.0-0.dev.git.7653.h13bce12d`. The newest stable chart is 4.5.0 with JupyterHub 5.5.5,
  which the hub runs.
