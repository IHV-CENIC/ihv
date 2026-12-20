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
    a failed share tries again after one hour, not one day. This push code runs on the Mac
    Studio from 04:36 UTC on December 19: the install of the simplify rollout, which we
    approved, carried it. Wait: the next 403.
  - [x] Alert when a daily sync replaces a server file version that the Mac never had. The push
        now keeps the size and time of each version that the Mac had. After a sync that
        replaced files, it lists the held old versions and records each one that differs as
        `server_replaced`, and the `nextcloud-push` watchdog check alerts on them. The first
        sync after the deploy has no versions yet, so each file that it replaces alerts. The
        push part runs from 04:36 UTC on December 19, and its first run reported
        `server_replaced=0` for both shares. The watchdog alert runs from 04:52 UTC on December
        19, and its next runs passed all 27 checks. Done December 19.
  - [x] Install the `media-holds` watchdog fix on the Mac Studio. At 09:43 UTC on December 19
        one listing of `/Volumes/ihv-cenic-nvme/IHV-UPLOAD-HOLD` stopped with an interrupted
        system call. The check then lost the first-seen times of the 12 files there, and from
        09:44 UTC it reported them as a new batch for six hours. The fix keeps the times of a
        folder that a run cannot list, and it lists an interrupted folder one more time.
        [Record](tmp/tasks/dev/alert-audit-1219/README.md#media-holds-at-0943) We installed it
        with our approval at 22:11 UTC on December 19, and the runs at 22:11 and 22:12 UTC
        passed all 27 checks. Done December 19.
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
  of December 13 reused proofs and took 54 minutes. Wait: the Pacific Ceph repair in the
  subtask.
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

- [x] Make the Mypy gate pass in a fresh environment. In the `ci-check` container it found 9
      errors that our Mac `.venv` hid. Pika 1.5 ships its types, PyJWT came only through the
      `mcp` package, and Mypy on Linux rejected the macOS `F_FULLFSYNC` constant.
      `requirements-dev.txt` now names `pika` and `PyJWT`, the Waggle agent checks its typed
      values, and the fsync helper tests `sys.platform`.

- [x] Repair the three tests that commit `88db1db3e` broke when it added
      `service-01.nrp.mghpcc.org` to the node exclusion registry. The InfluxDB full backup,
      PurpleAir, and S3 to CephFS tests kept their own copies of the host lists. Each test now
      reads its list from the registry profile that its manifest names.

- [x] Stop the WAL receipt check before its Job deadline, so a slow run keeps its log. On
      December 9 two runs at 18:36 and 20:36 UTC reached the 300-second deadline. Kubernetes
      deleted the Pods, so no log stayed, and each failure paged.
      [Time limit](tmp/tasks/dev/wal-receipt-time-limit-1210/README.md) The time limit is live
      from 15:45 UTC on December 11. On December 14 at 06:10 UTC a run met two S3 TLS handshake
      timeouts and stopped at 240 seconds with its result line, and the check saved its log.
  - [x] Apply the `core-services` node exclusion to the Central alert-audit Cluster
        `ihv-alert-audit-postgres`. On December 18 `kubectl diff` showed no change. Pod
        `ihv-alert-audit-postgres-1`, created at 17:26 UTC on December 17, holds all 10
        `core-services` hosts and runs on `rci-tide-cpu-01.sdsu.edu`, outside the list.

- [ ] Keep the log of each wrapped CronJob run that reaches its Job deadline. At that deadline
      the Job controller deletes the running Pod, so the failed-Job archive saves no log. The
      failure wrapper uploads its own log after SIGTERM, but that upload needs the network that
      may have caused the stall. At 05:40 UTC on December 20 the backup dead-man and the email
      bridge stalled on `k8s-chase-ci-01` with both images cached, and neither left a log. Set
      a Pod `activeDeadlineSeconds` below the Job deadline on the short CronJobs. Then the
      kubelet ends a stalled Pod, the Pod stays `Failed`, and the archive copies its log. Check
      that the deadline alerts still read the Job deadline.
      [Evidence](tmp/tasks/dev/alert-audit-1219/recheck-0640/README.md)

- [WAIT] Confirm the first idle user server cull after the culler role fix. When a user server
  stays idle for one hour, check the hub log for the culler's delete request and a 2xx
  response. The hub restarts at 03:00 UTC on odd days and loses its log, so read the log before
  each restart. At 02:45 UTC on December 19 the log since 05:55 UTC on December 17 had 269
  culler polls with HTTP 200 and no user server. Next: read the log at 02:45 UTC on
  December 21. [Culler role](tmp/tasks/dev/jhub-culler-role-1203/README.md) and
  [checks](tmp/tasks/dev/waits-check-1218/README.md#jupyterhub-culler) Wait: a user server that
  stays idle for one hour.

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

- [WAIT] Review overdue node exclusions against their original workloads. Use standalone Jobs
  for diagnostics. Keep each hold until its workload passes. Track exact CronJob ownership when
  qualifying natural runs.
  [Reviewer and ownership audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md#cronjob-ownership)
  Wait: the December 20, 22, 23, 25, and 26 reviews in the subtasks.
  - [WAIT] Recheck `hcc-chase-shor-c4709`. On December 19 it had 14 not-Ready minutes in seven
    days, the last at 14:19 UTC on December 18.
    [December 19 review](tmp/tasks/dev/node-review-1219/README.md) Wait: December 23, when the
    December 16 minutes leave the window.
  - [WAIT] Review the five other records kept on December 16. `k8s-haosu-23` was not Ready at
    01:13 UTC on December 20, had a `disk-pressure` taint from 01:15 to 01:19, and stalled an
    email bridge run. A pinned copy passed there at 04:33.
    [Recheck](tmp/tasks/dev/alert-audit-1219/README.md#recheck-at-0426-on-december-20) Wait:
    their review date, December 23.
  - [WAIT] Recheck `nrp-01.laccd.edu`. On December 19 it had 6 not-Ready minutes in seven days,
    the last at 14:06 UTC on December 17.
    [December 19 review](tmp/tasks/dev/node-review-1219/README.md) Wait: 14:06 UTC on December
    20, 72 hours after that minute.
  - [WAIT] Recheck `patternlab.calit2.optiputer.net` with pinned probes of the archive dead-man
    and CVAT autoscaler. From 22:45 UTC on December 19 it could not pull the 17 MiB failure
    runtime image, and probes of both failed the same pull after 10 minutes. Its record moved
    from January 2 to December 26.
    [Recheck](tmp/tasks/dev/alert-audit-1219/README.md#recheck-at-2300) Wait: its review date,
    December 26.
  - [WAIT] Review the 22 other rules kept on December 15. Wait: their review date, December 22.
  - [WAIT] Review the 11 records kept on December 18. Five nodes failed the time rule or had a
    fault. The other six keep holds whose workloads have no safe copy, or the TLS holds of
    `k8s-haosu-07`. [December 18 review](tmp/tasks/dev/node-review-1218/README.md) On December
    20 three image pulls waited 7 to 10 minutes in the kubelet pull queue of `k8s-haosu-07`,
    and a pinned copy passed at 04:33.
    [Recheck](tmp/tasks/dev/alert-audit-1219/README.md#recheck-at-0426-on-december-20) Wait:
    their review date, December 25.
  - [x] Review the 14 records kept on December 11. Done December 18. `bak-hpc1`,
        `hcc-prp-c5038` and `starlightdtn108` left the registry, and four more nodes left the
        profiles that their copies cleared. All 26 copies passed, and the Northwestern DNS
        probe passed all 450 checks.
        [December 18 review](tmp/tasks/dev/node-review-1218/README.md)
  - [WAIT] Review the 15 records due January 2. Their workloads have no copy that runs without
    side effects. The `gp-engine.usd.edu` record left the registry on December 18 with its only
    consumer, the native `map-postgis` StatefulSet.
    [December 3 probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/README.md#registry-result)
    Wait: their review date, January 2.
  - [x] Apply the December 2 `gdc-mren-dtn.scidmz.northwestern.edu` exclusion to the five CNPG
        Cluster consumers at their next coordinated restart. Done December 18. The West writer
        took the exclusion at its restart at 18:45 UTC on December 7. The live database
        Clusters took the list on December 17. On December 18 we deleted the five old map
        Clusters and the native `map-postgis` StatefulSet. We archived the six claims of three
        of those Clusters to S3 first.
        [Drift review](tmp/tasks/dev/node-review-1202-Kp3sWq8z/postgis-drift-1203/README.md)
        [Rollout](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-map-postgis-1207/README.md#writer-rollout-on-the-archive-image)
        [Retirement](tmp/tasks/dev/pin-owners-1216/README.md#old-map-database-objects-retired-december-18)
  - [SKIP] Keep the Chase CI 01, Haosu-21, and Haosu-22 GPU holds while taints or GPU capacity
    block the original workload checks. At 22:34 UTC on December 3, all three still had the
    `nautilus.io/issue` taint, and Haosu-22 also had a `self-node-remediation` taint. At 07:45
    UTC on December 9 Chase CI 01 had no `nautilus.io/issue` taint, but it had the
    `nvidia.com/gpu=nodeshutdown` taint and 0 allocatable GPUs. Haosu-21 and Haosu-22 still had
    the `nautilus.io/issue` taint and 0 allocatable GPUs.
    [GPU rule review](tmp/tasks/dev/node-review-1013-20261126-3yAIqN/README.md) Blocker: the
    `nautilus.io/issue` taints and GPU capacity block the original workload checks. Only the
    platform can remove the taints.
  - [x] Qualify production delivery and capture on `bak-hpc1.csub.edu`. The node was cordoned
        at 02:14 UTC on December 4, so its copies could not run.
        [CSU retry fixture](tmp/tasks/dev/csub-retry-nPJEGi/README.md) and
        [December 4 review](tmp/tasks/dev/node-review-1204/README.md#current-faults) On
        December 11 it was no longer cordoned, but it had 13 not-Ready minutes in seven days,
        the last at 21:05 UTC on December 10.
        [December 11 review](tmp/tasks/dev/node-review-1211/README.md) Done December 18: copies
        of each held workload passed, and the node left the registry.
        [December 18 review](tmp/tasks/dev/node-review-1218/README.md)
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
  PostGIS recovery clusters. Replace each with a scheduled mirror and failover steps. On
  December 18 we deleted `east-expiry-drill` and its claims with our approval. The ThingsBoard
  `pacific` copy is hibernated since December 13, with the West archive as its mirror. A design
  on December 3 proposes WAL archiving to regional buckets and recovery drills, with a first
  trial on the alert-audit database that needs our approval.
  [Design](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/database-mirror-design.md) On
  December 4 the preparation found that the alert-audit image has no `barman-cloud` tools, so
  the trial first changes it to `ghcr.io/cloudnative-pg/postgresql:18.7-system-trixie`. Both
  databases use the `C` collation, so the C library change keeps index order. In-tree archiving
  ends in CloudNativePG 1.31.0, and its plugin needs an operator-namespace install. The archive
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
  PostGIS West began archiving on December 7. Wait: the WAL archiver subtask.
  - [x] Move the Map PostGIS regional recovery clusters to `ihv-map-postgis:18.6-ihv.1` at
        their next coordinated restart. Done December 20. The Pacific copy restarted on the
        image at 06:02 UTC in the restart window and streams again.
        [Window](tmp/tasks/dev/restart-window-1220/README.md)
  - [x] Delete the drill cluster `thingsboard-wal-drill-east` in `nrp-thingsboard` and its
        claims `thingsboard-wal-drill-east-1` (25 GiB) and `thingsboard-wal-drill-east-1-wal`
        (5 GiB) on `rook-ceph-block-east`. We deleted it with our approval at 17:10 UTC on
        December 18, after we saved its specification.
        [Record](tmp/tasks/dev/alert-zero-1218/README.md)
  - [x] Delete the drill cluster `map-postgis-wal-drill-east` in `ihv-cenic` and its claims
        `map-postgis-wal-drill-east-1` (30 GiB) and `map-postgis-wal-drill-east-1-wal` (5 GiB)
        on `rook-ceph-block-east`. We deleted it with our approval at 17:10 UTC on December 18,
        after we saved its specification. [Record](tmp/tasks/dev/alert-zero-1218/README.md)
  - [x] Delete the unusable ThingsBoard base backup `20261207T173712`. It began in WAL segment
        `B7`, which the archive does not have, and no instance or mirror held it.
        [Search](tmp/tasks/dev/wal-b7-search-1219/README.md) With our approval we deleted its
        `backup.info` and its 2.19 GB `data.tar.gz` at 22:51 UTC on December 19, and then its
        Backup resource. Ten base backups remain, the oldest `20261207T183640`.
        [Delete](tmp/tasks/dev/delete-backup1-1219/README.md) Done December 19.
  - [x] Install staggered daily base backups for alert-audit, ThingsBoard, and Map PostGIS.
        Keep the existing East S3 destinations and leave expiry off.
        [Schedules and retention](storage/README.md#postgresql-base-backups)
  - [x] Verify each first scheduled backup and measure restores from fresh backups. Alert-audit
        restored backup `20261211T182656` and matched 6,857 source events. Each daily base
        backup of the three databases completed from December 12 to December 18.
        [Check](tmp/tasks/dev/waits-check-1219/README.md) With our approval, the ThingsBoard
        and Map PostGIS restores of the December 19 scheduled backups passed on the first try
        at 22:24 UTC on December 19. Each copy was ready in 6 minutes, replayed to the end LSN
        of its backup, and matched the system identifier and rows of its source. Copy
        `ihv-alert-audit-wal-restore-1211-r2` holds the verified alert-audit restore and stays.
        [Drills](tmp/tasks/dev/restore-drills-1219/README.md) Done December 19.
  - [x] Delete the hibernated drill copies `thingsboard-wal-restore-east-1219` in
        `nrp-thingsboard` and `map-postgis-wal-restore-east-1219` in `ihv-cenic`, with their
        claims of 25 and 5 GiB, and 30 and 5 GiB, on `rook-ceph-block-east`. We saved their
        specifications and deleted both with our approval at 22:36 UTC on December 19. No claim
        remains. [Drills](tmp/tasks/dev/restore-drills-1219/README.md#delete) Done December 19.
  - [x] Choose a retention rule for the base backups and WAL of alert-audit, ThingsBoard, and
        Map PostGIS. On December 19 we chose to keep them indefinitely, so expiry stays off and
        no cluster sets `retentionPolicy`.
        [Retention](storage/README.md#postgresql-base-backups) Done December 19.
  - [WAIT] Qualify a namespace-owned WAL archiver before CloudNativePG 1.31.0 removes in-tree
    `barmanObjectStore` archiving. The operator ran 1.29.2 on December 18, and its admission
    warning names 1.31.0. A WAL-G Job backed up an isolated PostgreSQL fixture, streamed its
    WAL to East S3, and restored it to the chosen point. Wait: qualify failover, retained WAL
    limits, and recovery with the production cluster layout before cutover.
    [Probe output](tmp/tasks/dev/cnpg-backup-qualification-1211/walg-namespace-proof.log)

- [x] Retry a nightly Dagster report when the Kubernetes API refuses its worker Job. On
      December 18 the NRP etcd refused all writes from about 02:44 to 03:06 UTC. The sorted
      metadata report of 03:00 UTC failed at 03:01 UTC with `DagsterK8sAPIRetryLimitExceeded`.
      Dagster dropped it without a retry, so the splat publication missed its trigger.
      `media_report_launch_retry_sensor` retries such a run once, 1 to 6 hours after the
      failure, unless a newer run of the same job exists. A retried sorted report also starts
      `map_splat_workflow_job` through the splat sensor. We approved that behavior on
      December 18. Done December 18: Dagster runs build `60678c96ad3e` from 15:52 UTC, and the
      sensor runs.
      [Record](tmp/tasks/splat/publish-approval-1217/README.md#launch-retry-rollout)

- [x] Move Kafka broker `thingsboard-native-kafka-0` off `nautilus-it-cpu13.fullerton.edu`. It
      ran 40% CPU throttled at 1.13 cores on a busy Intel SMT host, while brokers 1 and 2 used
      0.26 and 0.45 cores for about equal request load. A stall of broker 0 started KRaft
      elections at 12:02 UTC on December 18. With our approval we added the node to the
      `thingsboard-kafka` node exclusions and deleted the Pod once at 17:43 UTC. Broker 0 was
      ready on `exp-19-10.sdsc.optiputer.net` at 17:47 UTC, and the preferred leaders came back
      with no KRaft election. It then used 0.38 cores, 9% throttled, and both Kafka alerts
      cleared. [Record](tmp/tasks/dev/kafka-broker0-load-1218/README.md#move-on-december-18)
      The other brokers kept the old revision of the `OnDelete` StatefulSet, so
      `KubeStatefulSetUpdateNotRolledOut` fired. With our approval we restarted broker 1 at
      21:42 UTC and broker 2 at 21:57 UTC. All 3 brokers run the new revision.
      [Record](tmp/tasks/dev/kafka-roll-1218/README.md)

- [x] Stop the `CPUThrottlingHigh` alert on `thingsboard-timescaledb-0`. The alert was on the
      `sql-readiness` sidecar, not on the database, which used 0.022 CPU on average for a week.
      Its probe ran Debian's Perl `pg_wrapper` for 51 ms of CPU under a 10 ms quota per period.
      With our approval the probe calls `/usr/lib/postgresql/17/bin/psql` (13 ms) with a 200m
      request and a 240m limit. The database restarted from 17:50 to 17:55 UTC on December 18,
      and the bridge advanced with no gap.
      [Record](tmp/tasks/dev/timescaledb-sidecar-cpu-1218/README.md) That change made the Pod
      Burstable at 1.1 CPU, and `IHVPodCPUUnderutilized` fired. With our approval the database
      went to 750m and the sidecar to 250m, each with equal requests and limits, so the Pod is
      Guaranteed at one CPU again. SQL was down from 21:48 to 21:54 UTC, and the bridge found
      no gap. [Record](tmp/tasks/dev/timescaledb-guaranteed-1218/README.md)

- [x] Turn on Patroni failsafe mode for `thingsboard-timescaledb`. In the NRP etcd faults of
      December 18 and 19 Patroni could not renew its leader lock and made the database
      read-only, from 00:27 to 01:00 UTC on December 19. The bridge wrote the delayed points
      after each fault and lost none. With our approval, `timescaledb-failsafe.patch.yaml` set
      `spec.patroni.failsafe_mode: true` at 04:23 UTC on December 19. The Pod did not restart,
      and the failsafe topology names only the writer, so the writer stays primary in the next
      fault. [Record](tmp/tasks/dev/timescaledb-failsafe-1219/README.md)

- [x] Check that the uplinks of 21:43:42 to 21:46:36 UTC on December 18 reached ThingsBoard.
      During the restart of Kafka broker 1, NRP upgraded the node of broker 0, so only broker 2
      was in sync and Kafka rejected writes with `NotEnoughReplicasException`. The ThingsBoard
      HTTP transport refused 37 device requests. The archive replay worker owns ThingsBoard
      delivery and retries a refused row, and a row settles only after it reads the value back
      from ThingsBoard. Its watchdog fails `delivery-thingsboard` when a row stays undelivered
      15 minutes after its first attempt. At 22:06 UTC the watchdog was healthy with no failed
      check, so no replay is needed.
      [Record](tmp/tasks/dev/kafka-roll-1218/README.md#rejected-writes)

- [x] Keep our East Pods off `service-01.nrp.mghpcc.org` while it cannot start containers.
      Since December 15 runc fails there with `pipe2: too many open files in system`. Done
      December 20. The registry has a `service-01` record in 25 profiles, and at 05:53 UTC a
      guarded patch added the node to the required lists of 32 live CronJobs. In the restart
      window the four East database copies lost their hostname pins. They may run on any
      `us-east` node outside the registry profile, with a soft MGHPCC preference. Three went to
      `gpu-12.nrp.mghpcc.org` and the map copy to `service-02`. The other synced lists go live
      at each workload's next normal restart, and the weekly drift report shows them. Only the
      NRP admins can repair the node.
      [Exclusion](tmp/tasks/dev/service01-exclusion-1220/README.md)
      [Window](tmp/tasks/dev/restart-window-1220/README.md)

<!-- working-on: Check each push to main on our NRP runner -->

- [/] Check each push to `main` on our NRP runner. On December 19 we chose lint, build, and the
  tests on Linux from a new `ci-check` image, with image builds on demand and no more
  `ci.skip`. The gate passes in the image and on our Mac, after six Linux repairs. The image is
  published, the runner takes the check jobs, and `.gitlab-ci.yml` runs them. Next: confirm
  that the first check pipeline passes. [Record](tmp/tasks/dev/push-checks-1219/README.md)
- [x] Run the 7 TiTiler tests in a gate. Done December 19: Docker Desktop runs, and
      `make test-titiler` runs the cases of `titiler_alpha_cases.py` in the image that
      `map/k8s/titiler.yaml` pins. It fails when a case skips or Docker cannot run the image.
      [Audit](tmp/tasks/dev/test-audit-1219/README.md#follow-up)
- [x] Give the 4 database tests a test database in `make test`. Done December 19: we installed
      PostGIS 3.7.0 for PostgreSQL 18 with Homebrew. The 2 Field Capture tests use the
      temporary `postgres_socket` server, and `tests/map/better_auth/test_node_suite.py` runs
      the Better Auth suite with a database on the new `postgres_tcp` server. All 4 tests pass.
      [Audit](tmp/tasks/dev/test-audit-1219/README.md#follow-up)
- [x] Make a timeout fail `make test`. Done December 19: `dev.checks.pytest_timeout_policy`
      keeps the `inconclusive` label and runs the later tests, then exits with `TESTS_FAILED`
      when any test timed out. [Audit](tmp/tasks/dev/test-audit-1219/README.md#timeouts)

### Maintenance

- [x] Report every test failure of a run. Done December 19: `pyproject.toml` no longer sets
      `--maxfail=1`, so a run shows each failure instead of the first.
- [x] Create [TESTING.md](TESTING.md) and [GIT.md](GIT.md), and close two gaps that the test
      audit found. No gate ran `splat/review/comments.test.mjs`. Now
      `tests/dev/test_node_tests.py` runs each tracked Node test file outside
      `map/better_auth`. The `make test` shell loop passed when any script but the last failed.
      Now each failure fails the target. [Audit](tmp/tasks/dev/test-audit-1219/README.md)

- [x] Choose lint and format files by one rule in ihv, mcp, and coder. Git decides what is
      ours, `.gitattributes` marks imported files with `ihv-lint-exclude`, and a command
      generates the Prettier, Ruff, and markdownlint ignore lists from those two sources. Lint
      fails when a list is stale or a tool chooses other files. We format the task records once
      and check them like other docs. `coder` stays standalone, and `make lint-repos` in IHV
      audits all three. [Plan](tmp/tasks/dev/lint-scope-1219/README.md)

- [x] Carry out our December 18 decisions on the eighth simplify pass: option A for candidate
      42, the deletions of candidates 5, 8, 9, 15, and 33, and the builds and installs of the
      changed images and Mac bundles. All are on `main`, live, or installed. The Secret
      `map-postgis-native-server` stays until we decide. Candidate 52 stays open.
      [Rollout](tmp/tasks/dev/simplify-pass-1218/README.md#rollout)

- [x] Run an eighth simplify/docs pass of up to 25 slices. Prefer refactors that span several
      modules, and look first at the code added since the seventh pass. Commit each slice after
      its focused tests pass. Run the full suite at the end. All 25 slices are pushed, and the
      full suite passed. Candidates 5, 8, 9, 11, 12, 15, 17, 23, 33, and 42 wait for our
      decision. The plan lists the images and Mac bundles that take the changes at their next
      build. [Plan](tmp/tasks/dev/simplify-pass-1218/README.md)

- [x] Review [REORG.md](REORG.md) and recommend changes to the migration plan.
      [Local review](tmp/tasks/dev/reorg-review-1212/README.md)

- [x] Move code out of the remaining live ConfigMaps. ConfigMaps carry only parameters, as the
      Kubernetes ConfigMap guidance describes. The December 9 survey found 55 code ConfigMaps.
      Six more held build contexts: two notebook Dockerfiles and four `buildctx-*` archives.
      All 61 are archived in
      [k8s/archive/configmaps/2026-12-09/](k8s/archive/configmaps/2026-12-09/README.md). The 56
      ConfigMaps outside Helm now hold only parameters or are gone.
      [Inventory](tmp/tasks/dev/configmap-code-inventory-1209/README.md)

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

- [x] Carry out our December 16 pin follow-up decisions.
      [Follow-ups](tmp/tasks/dev/pin-owners-1216/README.md#follow-ups)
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
  - [x] Roll out the builds with no source change, the databases, the stateful consumers of the
        operations image, and a new frontend build. Our December 17 request: roll out the
        builds and confirm they work. Each build runs and passes its check. Dagster also moved,
        so that the first splat approval takes effect.
        [Rollout](tmp/tasks/dev/pin-owners-1216/README.md#rollout-of-the-held-builds-december-17)

- [x] Make the node exclusion lists of our database clusters match our manifests. Our December
      17 choice: the manifests, which `k8s/config/cluster-node-exclusions.json` writes. The 6
      live lists were the list from before December 3. Each cluster restarted from 17:21 to
      17:32 UTC, and each replica streams again.
      [Record](tmp/tasks/dev/pin-owners-1216/README.md#node-exclusion-lists-of-the-databases-december-17)

- [x] Give Dagster the node exclusion list in a ConfigMap, so that a list change needs no
      Dagster build. Take `k8s/config/cluster-node-exclusions.json` out of the Dagster image.
      Our December 17 decision. Done December 17: Dagster reads ConfigMap `ihv-node-exclusions`
      since 18:24 UTC, and `make cluster-nodes-deploy` publishes it.
      [Record](tmp/tasks/dev/pin-owners-1216/README.md#node-exclusion-registry-in-a-configmap-december-17)

- [x] Report the live drift from the node exclusion list. Compare the node rules of each live
      consumer with the list, and run the comparison in the weekly node review Job. Our
      December 17 decision. Done December 17: the review CronJob runs the `drift` container
      since 18:46 UTC. The first report found 7 of 57 consumers that differ from the list.
      [Record](tmp/tasks/dev/pin-owners-1216/README.md#live-drift-report-december-17)

- [x] Make the 7 drifted consumers match the node exclusion list, or take them out of the
      registry targets, before the weekly report on Monday December 21 at 16:00 UTC. Done
      December 18. We applied `thingsboard-native-valkey-v3` at 00:34 UTC, and its 1 Pod
      restarted. We deleted the 6 old map database objects and took their 4 files out of the
      registry targets. The claims of 3 deleted Clusters went to S3 before their delete.
      [Record](tmp/tasks/dev/pin-owners-1216/README.md#old-map-database-objects-retired-december-18)

- [x] Delete Certificate `map-postgis-west-regional-server` and its Secret in `ihv-cenic`. Only
      the old West replica `map-postgis-west` used them. Done December 20 with our approval. No
      live object or tracked file referred to them. We saved the Certificate and the Secret
      metadata, without the key, and deleted both at 07:01 UTC after a UID check.
      [Delete](tmp/tasks/dev/west-cert-delete-1220/delete.log)
      [Record](tmp/tasks/dev/pin-owners-1216/README.md#old-map-database-objects-retired-december-18)

- [x] Remove the `map-postgis-west` entry from the `externalClusters` of the West writer and of
      the two November 16 copies. Its Service left with that Cluster on December 18. Done
      December 20 in the restart window. The two copies restarted with the change at 06:02 and
      06:12 UTC. At 06:51 UTC a guarded JSON patch removed the entry from the West writer, and
      both writer Pods kept running. [Window](tmp/tasks/dev/restart-window-1220/README.md)
      [Record](tmp/tasks/dev/pin-owners-1216/README.md#old-map-database-objects-retired-december-18)

- [ ] Let the Pacific map copy `map-postgis-pacific-recovery-20261116` read the West writer's
      WAL archive, as the East copy does from December 16. It runs the archive image from
      December 20. Add the `barmanObjectStore` of the writer source to its entry in
      `map/k8s/postgis-regional-recovery-20261116.yaml`, and apply it at the copy's next
      coordinated restart. A copy reads the archive Secret only after its instance restarts.
      [Replication](storage/map-postgis-regional-replication.md#wal-archive)

- [x] Remove the native writer guard and the suspended CronJobs `map-postgis-restart` and
      `map-postgis-native-reload-health`. They served only the native `map-postgis`
      StatefulSet, which retired on December 18. Done December 18 in the repository, the alert
      rules, and the Role names. We deleted the 5 live objects at 10:57 UTC. The TLS reload
      code stays. The CVAT regional source runs the same service with `--tls-only`, and its TLS
      check reads the reload health.
      [Record](tmp/tasks/dev/native-guard-removal-1218/README.md#live-objects)

- [x] Remove the native source metrics of the map database:
      `map/postgres/postgres_source_metrics.py`, the path of
      `map/postgres/postgres_tls_service.py` without `--tls-only`, and Service
      `map-postgis-source-metrics` with its ServiceMonitor and empty PrometheusRule in
      `map/k8s/postgis-source-monitoring.yaml`. Done December 18. The
      `IHVMapPostgresMultipleWriters` alert reads only the regional Clusters from 11:08 UTC. We
      deleted the 3 live objects at 11:08 UTC.
      [Record](tmp/tasks/dev/native-guard-removal-1218/README.md#source-metrics)

- [x] Drop `--tls-only` from `vision/k8s/cvat-postgres-regional-source-values.yaml`, from the
      CVAT upgrade guard in `vision/cvat/cvat_postgres_deployment.py`, and from the parser of
      `map/postgres/postgres_tls_service.py`. Done December 20. Build `448188064e3b` of
      `ihv-map-postgres-tls` has no source metrics. At 06:29 UTC the Helm revision 45 moved the
      CVAT source sidecar to it without the flag, and `cvat-postgresql-0` was down for about 40
      seconds. Both TLS check CronJobs run the same build, and a manual check passed.
      [Window](tmp/tasks/dev/restart-window-1220/README.md)

- [x] Abort the unfinished S3 upload of the first East archive run, after our OK for that
      object. It held 1,744,830,464 bytes with stamp `20261218T005704Z`. The retry archive of
      the same claims passed its readback. Done December 18 at 15:39 UTC, after our OK. The
      prefix has no unfinished upload now.
      [Record](tmp/tasks/dev/pin-owners-1216/README.md#retained-claims-without-a-database-december-18)

- [x] Archive the 5 claims that stay without a database to West S3, then delete each claim
      after our OK for that claim: `map-postgis-data`, `map-postgis-east-1`,
      `map-postgis-east-1-wal`, `map-postgis-pacific-1`, and `map-postgis-pacific-1-wal`. Done
      December 18: each archive passed the readback check and the recovery identity check. We
      deleted the native claim and the East pair at 16:54 and 16:55 UTC, and the Pacific pair
      at 21:08 UTC.
      [Record](tmp/tasks/dev/pin-owners-1216/README.md#retained-claims-without-a-database-december-18)

- [x] Make the live drift report stricter. Done December 18: the report checks the live objects
      that each Helm values file names, and it reads TOML lists in ConfigMap text. It names a
      Job that has only a `generateName` by its prefix. When one read fails, it reads the other
      consumers and lists the failed one under `unreadable`. It gives the drifted lists to
      profiles by the largest total overlap. Each Role rule names its consumers, and
      `make cluster-nodes-sync` writes the names. The review Job may run for 1,800 s, so that
      each read can time out before the deadline deletes the Pod and its logs. The review
      CronJob runs it on operations build `83b974abcb26` from 10:15 UTC, and one copy read all
      58 consumers.
      [Record](tmp/tasks/dev/pin-owners-1216/README.md#live-drift-report-december-17) and
      [December 18](tmp/tasks/dev/node-review-1218/README.md#drift-report-changes)

- [x] Let the weekly node review pass a live list that only adds hosts to its registry list.
      Our December 18 choice, option B, for the 5 CNPG Clusters that keep 5 extra `monitoring`
      hosts until their next coordinated restart. Done December 18: the report names such a
      list under `stricter` and still fails a list that lacks a registry host. The review
      CronJob runs operations build `f2255c3a9f44` from 15:52 UTC. A diagnostic copy passed at
      15:53 UTC with 57 consumers, 0 drifted, and the 5 Clusters under `stricter`.
      [Record](tmp/tasks/dev/node-review-1218/README.md#approved-changes)

- [x] Apply `sensors/influxdb/influxdb-standby-resource-patch.yaml` again to StatefulSet
      `nrp-thingsboard/influxdb-standby`, so that its live list has
      `ry-gpu-06.sdsc.optiputer.net`. Done December 18: we patched it at 15:37 UTC, after the
      hourly standby reconcile. The standby answered again at 15:39 UTC.
      [Record](tmp/tasks/dev/node-review-1218/README.md#approved-changes)

- [x] Choose what to do with the 3 old live objects that hold a hostname list outside our
      index: ConfigMaps `map-dagster-instance` and `map-dagster-instance-object-v1`, and
      StatefulSet `nrp-thingsboard/thingsboard-native-valkey-v2` with its 2 GiB claim. Done
      December 20 with our approval. The claim's `appendonlydir` is archived in
      `_backups/thingsboard-retained-claims/` on West S3, and both the readback and the
      recovery identity check passed. At 07:04 UTC we deleted the four objects after UID
      checks. [Archive](tmp/tasks/dev/valkey-v2-archive-1220/README.md)
      [Record](tmp/tasks/dev/node-review-1218/README.md#objects-outside-the-index)

- [x] Delete ConfigMap `ihv-cluster-node-review-registry-gzip` in `nrp-thingsboard`, after our
      OK for that object. Since December 17, the weekly node review reads
      `ihv-node-exclusions`, and no object in the namespace or the repository names the old
      ConfigMap. Done December 18 at 00:34 UTC.

- [x] Find why Dagster GraphQL answers HTTP 500 after a map database switchover. The run Pod
      health checks at 16:30 and 17:32 UTC on December 17 failed after the two switchovers, and
      the next checks passed. Dagster reaches the database through the `map-postgis` Service.
      Cause: the webserver keeps one pooled storage connection for up to one hour, and a
      switchover closes it. The first request after the switchover fails, and the next one gets
      a new connection. The 16:30 check came 8 minutes after the 16:22 switchover. Fix:
      `--db-pool-recycle 60` in `dagster.yaml`, and the check now logs the failed field and
      error classes of a GraphQL error. The run Pod health CronJob runs the new check from
      18:07 UTC on operations build `aa41c338`. Done December 17: the webserver runs with the
      flag from 18:24 UTC. [Record](tmp/tasks/dev/dagster-graphql-500-1217/README.md)

- [x] Let `python3 -m dev.tools.image_pins` read an image that Helm values split into
      `repository` and `tag`, as `vision/k8s/cvat-postgres-regional-source-values.yaml` does.
      The tool skips it, so on December 17 we moved the CVAT Postgres tag there by hand. Done
      December 17: the scan joins the keys into one reference, and `update` rewrites the tag
      and digest values in place. A dry run moves the CVAT Postgres values with the replicas
      manifest, and the runner values no longer need a test exception.

- [x] Deploy the reconciler fix that keeps an earlier quarantine copy in place, so the nightly
      pre-upload reconciler stops moving the same two files each day. On December 12 to 17 it
      moved `DJI_202512131639_004_Timestamp.MRK` and `DJI_20260219124908_0001_D_point0.MP4`
      from its last quarantine folder into a new one. The Mac Studio runs the fix from 15:28
      UTC on December 17. Done December 18: the 10:00 UTC run kept both files in place, with 2
      `kept_in_quarantine` rows and no `moved` row.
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
  passed. [Check](tmp/tasks/dev/data-protection-check-1217/README.md) The December 18 check at
  09:25 UTC found one failed Job. Its node failed during a recovery check of the retained map
  claims. A repeat by the peer session passed.
  [Check](tmp/tasks/dev/data-protection-check-1218/README.md) The December 19 check at 11:01
  UTC found no Job to review. [Check](tmp/tasks/dev/data-protection-check-1219/README.md) Wait:
  the December 20 run, after the Mac Studio backup at 09:20 UTC.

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
