# IHV - TODO Tasklist

Status markers: `[ ]` unstarted, `[/]` in progress, `[WAIT]` waiting (its `Wait:` sentence
names the trigger), `[SKIP]` blocked (its `Blocker:` sentence names the blocker), and `[x]`
done.

## Pending

### Urgent

- [WAIT] Create and verify daily East and Pacific mirrors of West ihv-data. Keep the West
  refresh and its writers active. Reuse the existing Pacific claim and paths. Retain replaced
  files and disable destination deletions. Keep each regional schedule suspended until its full
  receipt passes an independent destination-only readback. Wait: the daily East CronJob runs,
  which save file proofs in each batch. With 32 checkers one batch takes about 4 to 5 hours, so
  the first receipt comes in the December 9 or 10 run.
  [Natural copy](tmp/tasks/dev/east-natural-copy-1205/README.md)
  - [x] Run the early East copy `ihv-data-mirror-east-early-1204c` from the CronJob template.
        It ended at its 20-hour deadline at 23:23:54 UTC on December 4, as the user chose. It
        kept its copied files without a receipt. Its last output came at 22:52:55 UTC in the
        inventory stage, and it then waited on I/O for 31 minutes. The observer released the
        schedule hold at 23:25:17 UTC. [End](tmp/tasks/dev/east-early-copy-1204/README.md#end),
        [eviction](tmp/tasks/dev/east-mirror-eviction-1203/README.md),
        [measurements](tmp/tasks/dev/east-natural-copy-1204-pNyEqWRX/measurements/README.md),
        and [readback checks](tmp/tasks/dev/east-readback-budget-2256-TVncWT/README.md).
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
  - [WAIT] Qualify sustained throughput on both claims, relay storage, and exact reconciliation
    within the 20-hour daily limit. Verify an immutable source view or reconcile paths that
    change under the writer lock. Namespace access cannot create VolumeSnapshots.
    [Throughput check](tmp/tasks/dev/regional-paired-check-20261125-UZh8a3/README.md) and
    [source reconciliation](tmp/tasks/dev/mirror-source-reconcile-20261125-hRfjcH/README.md).
    Wait: a full East run that publishes a receipt, about December 9 or 10.
  - [x] Reuse each verified file proof in later mirror runs. Each run started with no proofs,
        so it read all 8.9 TB on the West source and then on the East claim, about 38 hours.
        [Rate and projection](tmp/tasks/dev/east-early-copy-1204/README.md)
  - [WAIT] Measure the first East CronJob run that reuses proofs. At 23:25 UTC on December 4
    the live CronJob image changed from `16658f87` to `ihv-s3-mirror@sha256:09bf1032…` of
    `7f5fbb81`, and the schedule stayed active. The East writer and reader manifests pin it.
    Expect about 7 batches of 512 GiB in each 20-hour run, so the first receipt needs about
    three runs. Record peak memory against the 2 GiB limit, the time to the `reused-proofs`
    stage, and the two source inventories in each batch. Then size the writer CPU from that
    run. The December 4 early copy used 0.18 cores on average, 0.25 at p95, and 0.64 at peak of
    its 2-CPU request, so `IHVPodCPUUnderutilized` fired. The store load checks each stored
    destination file. Check that the second run after a receipt reads only changed files and
    that the independent reader passes.
    [Plan and pin](tmp/tasks/dev/east-natural-copy-1205/README.md) Job
    `ihv-data-mirror-east-29941093` started at 10:13 UTC on December 5 on image `09bf1032`. It
    reached `reused-proofs` at 11:18 UTC with 0 proofs, because the earlier image kept no
    store. Thus this run writes the first proofs, and the December 6 run is the first that
    reuses them. [Run](tmp/tasks/dev/east-natural-copy-1205/README.md#run-on-december-5) Batch
    1 matched 13,203 files and took 6 hours 54 minutes, so the run saves 2 batches, not 7.
    Destination checksums took 4 hours 39 minutes at about 33 MB/s. Peak memory was 1.78 GiB
    working set and 1.52 GiB resident. CPU averaged 0.21 cores, 0.68 at p95.
    [Batches and projection](tmp/tasks/dev/east-natural-copy-1205/README.md#batches-1-and-2)
    The December 5 run reached its deadline at 06:13 UTC on December 6 after 2 batches matched.
    The December 6 run on `9d505b8a` reached `reused-proofs` at 11:14 UTC, 61 minutes after its
    start, with 26,159 files and 1.11 TB. It matched 4 batches of 65,790 files with 0
    differences. It reached its deadline at 06:13 UTC on December 7, in the destination
    checksums of batch 5. Peak working set was 1.88 GiB of the 2 GiB limit, with page cache,
    and resident memory 1.35 GiB. CPU averaged 0.16 cores, 0.28 at p95.
    [Due waits](tmp/tasks/dev/waits-check-1206/README.md#east-natural-copy),
    [December 6 resources](tmp/tasks/dev/east-natural-copy-1206/east-resources-1206-run.txt)
    The December 7 run reused 91,949 files and 3.32 TB of proofs. It matched 3 batches of
    81,431 files with 0 differences, and its deadline stopped it in batch 4 at 06:52 UTC on
    December 8.
    [December 7 run](tmp/tasks/dev/s3-mirror-wrapper-1207/README.md#first-wrapped-run-december-8)
    The December 8 run reused 173,380 files and 4.98 TB of proofs. It matched 3 batches of
    241,363 files with 0 differences. Batch 4 held 518,661 small files, and the kernel stopped
    the writer for memory at 05:08 UTC on December 9.
    [Memory stop](tmp/tasks/dev/east-mirror-oom-1209/README.md) Wait: the first full East
    receipt. Now 414,743 of 1,019,291 files have proofs, and 604,548 files remain in 2 batches.
    The December 9 run failed at 15:40 UTC in the comparison of its batch of 520,452 files. For
    two minutes at 14:54 UTC another process filled the node's file table, and `rclone` could
    not open directories. The manual run `ihv-data-mirror-east-manual-1209` started at 15:43
    UTC on image `38890a03`.
    [Failure](tmp/tasks/dev/east-mirror-oom-1209/README.md#december-9-failure)
  - [x] Give the East writer 3 GiB of memory. On December 9 the writer held the inventory of
        1.02 million files and a batch of 518,661 small files, and the kernel stopped it at the
        2 GiB limit. At the comparison of a 170,567-file batch the resident memory grew by 0.5
        GiB, so the large batch needs about 2.45 GiB. The lowest hourly mean use was 0.81 GiB,
        so 3 GiB stays above the 20% underuse alert. The live CronJob has used 3 GiB since
        05:21 UTC. The relay schedule renderer now sets its reader memory to 2 GiB and no
        longer copies the writer memory.
        [Memory stop](tmp/tasks/dev/east-mirror-oom-1209/README.md)
  - [x] Close each proof batch at 100,000 files as well as at 512 GiB. The comparison memory
        grows with the file count, not the bytes. On December 9 the comparison of 520,452 small
        files raised the writer RSS from 1.06 to 2.16 GiB, and its working set reached 2.86 GiB
        of the 3 GiB limit. Each file adds about 2 KB, so 100,000 files add about 0.2 GiB.
        Image `38890a03` from commit `f5727a11` passed its smoke Job, and the live CronJob
        `ihv-data-mirror-east` uses it from 15:21 UTC on December 9.
        [Memory stop, build, smoke, and pin](tmp/tasks/dev/east-mirror-oom-1209/README.md#file-limit-and-batch-identities)
    - [x] Read only the batch's own file identities after each batch. The writer ran two full
          source inventories after each batch, 2.5 to 4.5 minutes each for 1.02 million files,
          and held two copies of the inventory. Now one full inventory runs at the end of each
          pass.
  - [WAIT] Check the first run on image `38890a03`: the batch sizes, the time of each batch,
    and the peak RSS. Expect batches of at most 100,000 files, a few seconds of identity reads
    after each batch, and a peak RSS below the 2.16 GiB of December 9. Wait: the manual run
    `ihv-data-mirror-east-manual-1209`, which started at 15:43 UTC on December 9. `Forbid`
    skips the December 10 run at 10:13 UTC while it is active.
  - [x] Speed up each writer comparison on East. Without a file list, `rclone checksum` opened
        every directory under `/mirror`, so each batch walked all 40,879 East directories from
        the West node, and one unreadable directory outside the batch failed the comparison.
        Commit `e6f4a741` lists only the directories of the batch paths and uses 32 checkers.
        Two probes on the writer node read East 1.4 to 2 times faster with 32 checkers than
        with 8, and rclone used less than 123 MiB. One stream reads about 5.2 MB/s, so a 27.8
        GB file still takes about 89 minutes. The readback keeps its walk and 8 checkers. Image
        `9d505b8a` passed its smoke Job, and the live CronJob uses it from the December 6 run.
        [Probe](tmp/tasks/dev/east-checker-probe-1205/README.md) and
        [image](tmp/tasks/dev/east-compare-image-1205/README.md)
  - [x] Create only the missing destination directories in each proof batch. On December 5
        batch 1 waited 41 minutes with almost no CPU before `destination-checksums`, because
        the writer called `mkdir` on all 40,879 directories. The writer now keeps the directory
        list from its start-up walk. Image `a5f0750b` passed its smoke Job. Image `9d505b8a`,
        which the live CronJob uses from the December 6 run, also carries this fix.
        [Gap](tmp/tasks/dev/east-natural-copy-1205/README.md#batch-1-directory-gap) and
        [image](tmp/tasks/dev/east-mkdir-image-1205/README.md)
  - [WAIT] Qualify the published destination-only memory reduction at the existing limit.
    Verify receipt and file checksums with no source access.
    [Readback memory checks](tmp/tasks/dev/priority-waits-0031-20261127-1PG4e3/README.md) Wait:
    the first full East receipt and its independent readback, about December 9 or 10.
  - [WAIT] Qualify the published readback metadata change from GitLab job 200062 on the full
    dataset. Verify the destination receipt without source access and record peak memory. The
    natural East reader now pins `38890a03`, which is built from later code with this change.
    [Published image and smoke checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md)
    Wait: the first full East receipt and its independent readback, about December 9 or 10.

### Priority

- [x] Restore a fresh East CVAT coordinated backup. The last success ended at 07:21 UTC on
      December 8. On December 9 the scheduled run stopped after 6 minutes with only `URLError`,
      and one retry of the unchanged template stopped after 2 minutes with only
      `CalledProcessError`. Both used the build `d60ea71c`, which passed on December 8. The
      coordinated path deletes no objects, so a retry is safe. A retry on build `591b2493` with
      the new process timeout passed at 08:22 UTC on December 9. It verified 515 objects with
      4,581,444,387 bytes and published its receipt.
      [Evidence](tmp/tasks/dev/cvat-coordinated-1209/README.md)
  - [x] Keep the cause of a failed run in its log: the network cause type and errno, the S3
        operation and code, and for a failed export the command, exit code, and masked last
        three stderr lines. A JSON line on stderr marks the start of each stage.
  - [x] Move the Alpine pin `python3=3.14.10-r2` to `3.14.11-r0` in the alert-audit backup and
        PostGIS archive Dockerfiles. Pipeline 96909 failed because the Alpine 3.24 index now
        has only `3.14.11-r0`. The other pins still match, and all of them install in the base
        image.
  - [x] Retry a TLS handshake timeout, a TLS EOF, or a connection reset in the anonymous
        privacy `HEAD` checks. From 05:31 to 06:58 UTC on December 9, TLS faults to S3 hit Jobs
        on four sites, and the alert-audit East backup failed in its privacy check after its
        boto3 upload passed. The checks in `alert_audit_backup.py`, `cvat_cloud_copy.py`, and
        `cvat_backend_publication.py` now call `storage/recovery/anonymous_denial.py`, with
        four attempts each.
  - [x] Publish the `alert-audit-backup` build with these changes. Pin it to
        `cvat-coordinated-backup-east` and run one retry. Build `591b2493` from pipeline 96913
        ran both retries. The first retry stopped at the process timeout, and the second
        passed. Build `2e09ce4c` from pipeline 96916 adds the progress lines and the upload
        retry. The repository pins it on the coordinated, alert-audit, and CVAT backend
        backups. [Retries](tmp/tasks/dev/cvat-coordinated-1209/README.md#second-retry)
  - [x] Raise the coordinated process `timeout` from 1,100 to 3,000 seconds, 10 minutes below
        the one-hour Job deadline. On December 6 commit `280cf4ca` raised the Job deadline for
        the 4.58 GB fisheye data, but kept the process limit of 18 minutes.
        [Cause](tmp/tasks/dev/cvat-coordinated-1209/README.md#process-timeout)
  - [x] Log copy progress after each 64 objects and after the last object: the object count,
        the bytes, and the UTC time. On December 9 the log of the stopped retry showed its
        stage but not how far the copy got. The next `alert-audit-backup` build carries it.
  - [x] Retry the failure-log upload after a TLS EOF or a reset connection, with 3 attempts and
        waits of 1 and 2 seconds. On December 9 a TLS EOF stopped the upload of the retry's
        bundle, and only the sweeper kept the Pod log. A timeout gets no retry, because one
        timeout takes 60 seconds, which is more than the helper's 30-second limit. Each image
        that uses the failure wrapper takes the change at its next build.

- [WAIT] Move the live backup CronJobs to build `2e09ce4c` one region at a time. From 08:15 UTC
  on December 9 `ihv-alert-audit-backup-west` uses it, and from 08:23 UTC
  `cvat-coordinated-backup-east` and `cvat-backend-backup-west` use it. The alert-audit West
  run passed at 09:11 UTC, and at 09:14 UTC the Central and East alert-audit backups moved.
  Their runs passed at 09:21 and 09:31 UTC. Apply the Central and East CVAT backend backups
  after the West run at 06:07 UTC on December 10 passes. Do not run these backups by hand,
  because they prune older copies.
  [Rollout](tmp/tasks/dev/cvat-coordinated-1209/README.md#rollout-of-build-2e09ce4c) Wait: the
  CVAT backend West run at 06:07 UTC and the coordinated run at 06:47 UTC on December 10.

- [x] Show rclone progress in the manual copy procedures that hide it, and test every rclone
      command that asks for `--stats`. The shared-media stage Job and the regional report batch
      worker now pass `--stats-log-level NOTICE`. A test scans each tracked manifest and
      script. The October 9 regional report copy stays unchanged, because its resume Job pins
      the SHA-256 of its script.

- [x] Exclude `prp-gpu-2.t2.ucsd.edu` from the `email-bridge` and `cvat-autoscaler` profiles.
      Since 08:19 UTC on December 8, each failed alert email and CVAT autoscaler run ran on
      that node, which went NotReady 10 times since 23:35 UTC on December 7. The three CronJobs
      went live with the exclusion at 10:58 UTC, and the node review on December 10 covers the
      new holds. [Evidence](tmp/tasks/dev/alert-email-deadline-1208/README.md)

- [x] Move the live failure-runtime consumers to `ac170f6a`. The repository pins it since
      `19c11d33`. All five groups moved from 03:02 to 09:03 UTC on December 8, and at 09:04 UTC
      the server diffs of all 34 consumers were empty. The first runs of Groups 1 to 3 passed.
      Node stops ended the first two `map-dagster-artifacts-east` copies at 08:19 and 10:23
      UTC. A third copy ran from 10:27 to 17:53 UTC and found 0 differences in 146,541 files.
      The copy now logs its progress.
      [Move](tmp/tasks/dev/runtime-ac170f6a-qualify-1208/move/README.md#dagster-copy-on-december-8)
      From 02:00 to 05:01 UTC on December 9 the first runs of the nine active Group 4 restart
      CronJobs and `ihv-s3-to-cephfs-nightly` passed.
      [First runs](tmp/tasks/dev/waits-check-1209/README.md#group-4-restart-and-nightly-copy-first-runs-on-ac170f6a)
      The sorter `ihv-sort-unsorted-nightly-29946780` passed on `ac170f6a` from 09:00 to 09:02
      UTC on December 9.

- [x] Fix the first code cell of the public sensor export notebook in the Sensor Data profile.
      The kernel starts in `/home/jovyan`, and the cell searched only that folder and its
      parent folders for the helpers in `/opt/ihv`. Thus `next()` raised `StopIteration` in the
      live image `f4a5977e`. The generator again reads `NOTEBOOK_REPO_ROOT` first, and a test
      runs the cell from a home folder. The profile move in Deferred rebuilds the image.
      [Smoke logs, fix, and review](tmp/tasks/sensors/public-export-root-1207/README.md)

- [x] Resume a partial registry blob upload at the next attempt of the image archive publisher.
      The next attempt continues at the offset that the registry reports, and each attempt
      starts no chunk that can end after its time limit. Image
      `ihv-image-archive-publisher@sha256:b15d229a` holds the new scripts. The shared build
      helpers and the three notebook build Jobs use it.
      [Registry probe, reviews, and image check](tmp/tasks/dev/publisher-resume-1207/README.md)

- [WAIT] Confirm the first idle user server cull after the culler role fix. When a user server
  stays idle for one hour, check the hub log for the culler's delete request and a 2xx
  response. [Culler role](tmp/tasks/dev/jhub-culler-role-1203/README.md) Wait: a user server
  that stays idle for one hour. Prometheus shows no user server Pod from November 28 to 03:05
  UTC on December 9, and the culler polls every 10 minutes with HTTP 200. The hub restarts at
  03:00 UTC every second day and loses its log, so read the log before the next restart, at
  03:00 UTC on December 11. The restart on December 9 lost a log from a time with no user
  server.
  [Check](tmp/tasks/dev/waits-check-1209/README.md#hub-culler-log-at-the-december-9-restart)

- [SKIP] Act on the NRP admins' answer about the CSI `MountDevice` stalls. From 02:45 to about
  14:40 UTC on December 3 the Central InfluxDB backup claim on `nrp-c16.nysernet.org` waited up
  to 15 minutes to mount. Twenty-eight Central Jobs failed at their deadlines, and each failure
  alerts. The stall then ended without a change, and every Central Job from 14:30 UTC passed.
  Two West CephFS volumes stalled on other nodes near 05:30 UTC. Central Ceph still reports
  slow operations. Namespace access cannot read the CSI node plugin or Ceph logs. The note for
  the admins now has the end time. Wait for the user to report their answer. If the stall
  returns, add its window to the note.
  [Stall record](tmp/tasks/dev/influx-central-mount-1203/README.md#end-of-the-stall) and
  [note for the admins](tmp/tasks/dev/influx-central-mount-1203/nrp-admin-note.md) Blocker:
  only the NRP admins can read the CSI node plugin and Ceph logs. The user must report their
  answer.

- [WAIT] Reduce the West ThingsBoard recovery copy to 8 GiB after its RBD pool recovers.
  Recheck storage and replication before changing requests and limits. Keep the current copy
  streaming on its original claims. At 11:20 UTC on December 5, 18 of 1,024 placement groups
  were still degraded, down from 211 on November 29 and 21 at 12:50 UTC on December 4. Recovery
  needs about six more days at this rate. Recheck once a day.
  [Memory and pool preflight](tmp/tasks/dev/thingsboard-west-recovery-1948-20261129/README.md)
  At 00:45 UTC on December 9, 6 groups were still degraded, with 0 incomplete. The count fell
  from 7 to 6 at about 07:45 UTC on December 8, so recovery is now about one group each day.
  [Pool state](tmp/tasks/dev/waits-check-1209/README.md#west-rbd-pool) Wait: the West RBD pool
  recovery. Recheck daily, next at about 00:45 UTC on December 10.

- [WAIT] Qualify 8 GiB for the ThingsBoard Pacific PostgreSQL replica at its next coordinated
  restart. Verify the owning Pod, original claims, and WAL catch-up. Keep the West production
  Cluster at 16 GiB per instance.
  [Memory and replication preflight](tmp/tasks/dev/cnpg-memory-0346-20261130-4sENpzR5/README.md)
  Wait: the next coordinated restart of the Pacific replica.

- [WAIT] Review overdue node exclusions against their original workloads. Use standalone Jobs
  for diagnostics. Keep each hold until its workload passes. Track exact CronJob ownership when
  qualifying natural runs.
  [Reviewer and ownership audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md#cronjob-ownership)
  Wait: the December 11, 15, and 16 reviews in the subtasks.
  - [x] Review the 24 rules due December 9: 22 node records and two `video-splat-gpu`
        exclusions. At 11:30 UTC on December 8, 22 of the 23 nodes still showed their fault in
        Prometheus: not Ready, a blocking taint, a hardware condition, absence, or 9,069
        not-Ready minutes in seven days on `nrp-01.laccd.edu`. On `gdc-mren-dtn` a native DNS
        probe timed out to one CoreDNS Pod in all 10 rounds, and a control node passed. Every
        rule stays. [December 8 review](tmp/tasks/dev/node-review-1208/README.md)
  - [x] Review the nine records due December 10. On December 9 native copies started in 5 to 19
        seconds on `k8s-3090-01`, `node-2-6`, and `hcc-nrp-sec-c1109`. The first two leave the
        registry, and `hcc-nrp-sec-c1109` keeps only its `purpleair` hold. On `pas.hart2` and
        `pas.minn` copies reached their deadlines during image downloads, and on
        `gpn-fiona-mizzou-7` three images took 149 to 177 seconds to start. Three nodes had too
        many not-Ready minutes. These six records stay. The dead-man copies failed on the Mac
        Studio backup, as the live Jobs did. At 01:21 UTC 18 live CronJobs took the release,
        and the CNPG Clusters take it at their next coordinated restart.
        [December 9 review](tmp/tasks/dev/node-review-1209/README.md)
  - [WAIT] Review the seven records kept on December 9. Wait: their review date, December 16.
  - [WAIT] Review the 23 rules kept on December 8 for a current fault by December 15. Wait:
    their review date, December 15.
  - [WAIT] Review the 18 records due January 2. Their workloads have no copy that runs without
    side effects.
    [December 3 probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/README.md#registry-result)
    Wait: their review date, January 2.
  - [x] Review the ten records due December 4 or 5. Every native copy passed on `gpn-cisco1`
        and `gpn-cisco2`, and both nodes had at most 5 not-Ready minutes in seven days, so
        their holds are removed. `ucm-fiona01.ucmerced.edu` is added to the monitoring and
        archive dead-man profiles after 387 not-Ready minutes and four failed Jobs. The others
        stay: three nodes were cordoned or tainted, two had recent not-Ready minutes, and two
        have no copy without side effects. An affinity-only patch made 18 live CronJobs match.
        CNPG Cluster consumers take the change at their next coordinated restart.
        [December 4 review](tmp/tasks/dev/node-review-1204/README.md)
  - [WAIT] Recheck the `starlightdtn108` and `gdc-mren-dtn` CoreDNS paths on December 11 with
    the Northwestern native Jobs. On December 4 `starlightdtn108`, and on December 8
    `gdc-mren-dtn`, could not reach the CoreDNS Pod on `ps-sdmz.southalabama.edu` over UDP or
    TCP, and the control node could. Their holds stay.
    [December 4 check](tmp/tasks/dev/northwestern-dns-1204/README.md) and
    [December 8 check](tmp/tasks/dev/node-review-1208/README.md#gdc-mren-dtn-dns-probe) Wait:
    December 11.
  - [x] Move the services that ran on two unstable nodes. The user approved on December 4. The
        new `core-services` profile lists the eight West nodes that booted six or more times in
        seven days. Sensor ingestion, the ThingsBoard rule engine, Valkey, CVAT ClickHouse,
        Qdrant, and MCP moved one at a time from 04:56 to 05:18 UTC.
        [Moves](tmp/tasks/dev/unstable-node-move-1204/README.md)
  - [WAIT] Review the `core-services` profile on December 11 with a new seven-day boot count.
    Four of the moved services now share `exp-19-11.sdsc.optiputer.net`. Count
    `k8s-haosu-07.sdsc.optiputer.net` too. It booted 4 times in seven days, the last at 10:59
    UTC on December 4. In the next 80 minutes, two short-deadline Jobs on it failed while the
    node went not Ready. On December 5 three alert senders on it and two on
    `k8s-haosu-03.sdsc.optiputer.net` failed by deadline, after image pulls waited 1 to 9
    minutes in the node queue. [Failures](tmp/tasks/dev/haosu07-deadlines-1204/README.md) Wait:
    December 11, for a full seven-day boot count.
  - [x] Keep native probe copies from sending alerts. Three probed templates load the
        `ihv-failure-slack` Secret, and the runner copied their alert settings unchanged. Each
        copy now blanks the Slack and webhook URLs, turns off email and wrapper alerts, and
        keeps alert state in a file in its own Pod.
  - [x] Move the pinned CronJob probe runner into `k8s/nodes`. Save Pod events on each poll,
        and keep every probe Job for the failed-Job sweeper. Create copies away from the minute
        boundary. Report whether the source CronJob kept its schedule.
        `python -m k8s.nodes.native_probe` does this, and its first run passed on Clemson.
        [December 3 lessons](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/README.md)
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
    cordoned at 02:14 UTC on December 4, so its copies could not run. Review on December 11.
    [CSU retry fixture](tmp/tasks/dev/csub-retry-nPJEGi/README.md) and
    [December 4 review](tmp/tasks/dev/node-review-1204/README.md#current-faults) Wait: the
    December 11 review. The node was cordoned on December 4.
  - [WAIT] Qualify scheduled backend backup and coordinated cloud capture on Fullerton GPU 06.
    Namespace access cannot trace the link that drops full-size TLS segments. Keep the hold.
    Repeat the paired TLS Jobs monthly, and clear the hold only after the default attempts
    pass.
    [Paired TLS checks](tmp/tasks/dev/fullerton-cvat-recheck-2025-20261129-plcywMdN/README.md)
    Wait: the next monthly paired TLS check, about December 29.
  - [x] Qualify the original monitoring workflows on USD before clearing the separate hold.
        Native copies of the backup dead-man, the PostGIS TLS check, and the alert email start
        passed on December 3, and the hold is removed.
        [Probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/README.md)
  - [x] Read back the December 1 02:30 UTC ThingsBoard dump with the separate read-only reader.
        The stored checksum matched all 606,580,785 bytes, and `pg_restore` read the full
        stream with 1,604 entries.
        [Dump readback](tmp/tasks/dev/thingsboard-dump-readback-1201-OeXXWEve/README.md)
  - [x] Verify the November 30 16:00 UTC natural node review. Match the exact scheduled Job,
        reviewer log, and last success timestamp to the live registry.
        [Observer checks](tmp/tasks/dev/shore-c5930-placement-20261130-trDitJhp/weekly/qualified.json)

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
    same 14 alerts. [Replica check](tmp/tasks/dev/prom-replica-check-1202-gAsQqn7b/README.md)
    [Proxy deployment and failure windows](k8s/monitoring/incidents/2026-11-26-kube-state-metrics-proxy-oom.md)
    and
    [public routing check](tmp/tasks/dev/central-prometheus-dedup-20261125-8NseRU/README.md).
    Wait: a replica mismatch in a later check. Namespace access cannot see the routing records.
  - [WAIT] Verify pending memory timers through exporter recovery. The guard requires fresh
    memory samples for every expected container under the same Pod UID.
    [Full-rule replay](tmp/tasks/dev/memory-rule-replay-2256-20261126-Yy69Xc/README.md) Wait:
    the next kube-state-metrics exporter recovery. Namespace access cannot repair the exporter.

- [x] Wrap the data-protection Jobs with the existing failure-logging wrapper. Use
      `SEND_FAILURE_ALERTS=0` and `PERSIST_COMMAND_LOGS_ONLY=1`, as `cvat-postgres-tls-health`
      does. The wrapper saves each failed command's log to S3 before Kubernetes removes the
      Pod, and it sends no message. The three CVAT backups and the three alert-audit backups
      now use it, and wrapped runs passed. The failed-Job sweeper saves each failed Job's Pods,
      last 2,000 log lines, and events within five minutes. A Job that fails by exit code keeps
      its log in that bundle. A deadline failure deletes the running Pod, so its bundle keeps
      only events. The readback, report, and mirror Jobs set deadlines of up to 20 hours. The
      wrapper passes `SIGTERM` to its command and uploads the log when the command ends. The
      round launcher rejects a writer Job with init containers, and the reader must have no env
      or credentials. On December 6 the user chose to bake the wrapper into the mirror image.
      CI built `ihv-s3-mirror` `a956b80b` with a wrapper-only `failure-logging.pyz` in
      `/opt/ihv`. A probe with the writer's security context passed: exit 3 and SIGTERM each
      uploaded a bundle, and the command saw no S3 keys. The repository writer now runs the
      wrapper with the log-only settings, and the writer and reader pin `a956b80b`. The reader
      stays unwrapped, because it must have no credentials. The writer usually stops at its
      deadline, so it will save about one bundle of up to 1 MiB a day.
      [Wrapper in the writer](tmp/tasks/dev/s3-mirror-wrapper-1207/README.md) The script
      patched the live writer container at 06:15 UTC on December 7, after the December 6 run
      ended. The live container matches the committed manifest, apart from server defaults. The
      CronJob kept its UID and `suspend: false`.
      [Guard conflict](tmp/tasks/dev/east-mirror-eviction-1203/README.md#wrapper-guard-conflict)
      Seed copies run from the mirror CronJobs, so the same decision covers the seeds. The 11
      one-off manifests start no live run. Wrap one only when a task starts it again. Their S3
      Jobs already use the same `s3-credentials` Secret.
      [CVAT wrapper](tmp/tasks/dev/cvat-east-wrapper-1202-vpWZKDlv/README.md),
      [inventory](tmp/tasks/dev/data-protection-wrap-1202-Qz5mHt2k/README.md),
      [exit-code probe](tmp/tasks/dev/failed-job-sweeper-1202-Zp6teAtR/README.md#verification),
      and [deadline bundles](tmp/tasks/dev/tls-autoscaler-fail-1203/README.md) The first
      wrapped writer run stopped at its deadline. At 06:52:51 UTC on December 8 the wrapper
      exited 143 and saved the run's log under `_logs/pod/ihv-cenic/`. The log shows three
      batches with 0 differences.
      [First wrapped run](tmp/tasks/dev/s3-mirror-wrapper-1207/README.md#first-wrapped-run-december-8)
  - [x] Wrap the five other data-protection CronJobs: `chirpstack-archive-backup-east`,
        `map-dagster-artifacts-east`, `qdrant-snapshot-east`, `regional-s3-artifacts-central`,
        and `regional-s3-artifacts-east`. At 09:30 UTC on December 3,
        `chirpstack-archive-backup-east-29938170` ran for its full 30-minute deadline and left
        no log. Its runs normally take 2 to 4 minutes. The rclone wrapper uses POSIX `sh`, so
        the two rclone CronJobs can run it. Check the Python and mirror images before choosing
        their wrapper.
        [Evening check and list](tmp/tasks/dev/data-protection-check-1203-evening/README.md)
        The rclone wrapper also lost the log on `SIGTERM`, because its trap waited for the
        command. It now forwards `SIGTERM`, waits up to 10 seconds, and uploads the log one
        time. A probe Pod on runtime `655f981b` proved the upload in the cluster on December 3,
        and a probe on the noise-fix runtime `47d2eaeebd77` left a clean Pod log. Wrap each
        CronJob on the current pin `ad305d56` first, with the wrapper as the container's main
        process, so natural runs qualify the wrap apart from the runtime. All five run the
        wrapper from 21:50 UTC on December 3. The first natural ChirpStack run on the wrapper
        passed at 22:30 UTC on December 3.
        [ChirpStack run](tmp/tasks/dev/data-protection-wrap-1203/README.md#first-natural-chirpstack-run)
        Verify the first natural run of `map-dagster-artifacts-east` at 04:13 and the regional
        copies at 05:37 and 05:47 UTC on December 4. Check that each run passes and that a
        failed run leaves its log under `_logs/job/ihv-cenic/<name>/`. The
        `qdrant-snapshot-east` run at 03:43 UTC failed in 5 seconds, because its node
        `ucm-fiona01` was not Ready and Qdrant was down. The wrapper ran and kept the
        traceback.
        [Qdrant run](tmp/tasks/dev/data-protection-wrap-1203/README.md#first-natural-qdrant-run)
        On December 4 the Central copy passed. The East copy failed, because `ucm-fiona01` went
        NotReady at 06:34 UTC and its Pod was evicted. Both failed runs kept complete bundles
        under `_logs/job/ihv-cenic/`. Both regional CronJobs now avoid the `core-services`
        hosts, and the manual East copy passed at 07:54 UTC with 0 differences.
        [Regional copies](tmp/tasks/dev/regional-copy-nodes-1204/README.md) The first natural
        `map-dagster-artifacts-east` run passed at 11:12 UTC on December 4 with 0 differences
        for 142,651 files, so all five CronJobs had a first natural run.
        [Dagster run](tmp/tasks/dev/data-protection-wrap-1203/README.md#first-natural-dagster-run)
        The repository now pins runtime `e445cdde`, which holds the `9d62ee0af657` changes: the
        deadline upload, the 30-second upload limit, and `FAILURE_LOG_HIDE_S3_KEYS`. On
        December 4 its wrapper probes passed as on December 3. The newer runtime `9e6df983`
        keeps these changes, and its wrapper probes passed on December 4. After the December 5
        checks of `ad305d56`, move these five CronJobs live to `9e6df983` with the batch move.
        [Probes](tmp/tasks/dev/runtime-batch-qualify-1204/README.md#wrapper-probes)
        [Wrap order and ChirpStack](tmp/tasks/dev/data-protection-wrap-1203/README.md) Each of
        the five Pods sets `terminationGracePeriodSeconds: 60`, which holds the 10-second
        grace, 2 seconds, and the 30-second upload. These CronJobs send no alert.
        [Wrapper change](tmp/tasks/dev/rclone-wrapper-term-1203/README.md) The Python wrapper
        had the same gap and now uses the same limits, so the pin also carries it to
        `qdrant-snapshot-east`. A probe on that runtime, `9c8738e0107c`, saved the log in 12
        seconds on December 3. That CronJob sets `PERSIST_HELPER_TIMEOUT_SECONDS=30`, live and
        in the repository. [Move plan](tmp/tasks/dev/runtime-batch-qualify-1204/move/README.md)
        The evening list also named `cvat-coordinated-backup-east`, because it read only the
        first command word. That CronJob runs the Python wrapper from its
        `ihv-alert-audit-backup` image, and its `timeout 1100` ends the command before the
        1,200-second deadline. It gets the new wrapper with its next image pin.
        [Python wrapper](tmp/tasks/dev/python-wrapper-term-1203/README.md) The batch move put
        all five on runtime `9e6df983` at 05:28 UTC on December 5. The ChirpStack backup and
        both regional copies passed on it the same morning.
        [Move](tmp/tasks/dev/runtime-batch-qualify-1204/move/README.md#move-december-5) On
        December 6 `qdrant-snapshot-east` passed on `9e6df983` at 03:43 UTC.
        `map-dagster-artifacts-east-29942173` failed at 07:06 UTC, because its node
        `ucm-fiona01` went NotReady at 07:02 UTC. Its bundle keeps the events but no container
        log, because the kubelet was unreachable.
        [First runs](tmp/tasks/dev/waits-check-1206/README.md#first-runs-on-runtime-9e6df983)
        The `dagster-artifacts-east` node profile now excludes `ucm-fiona01`, live from 00:46
        UTC on December 7. Run `map-dagster-artifacts-east-29943613` started at 04:13 UTC on
        December 7 on `k8s-haosu-07.sdsc.optiputer.net`. It passed at 11:21 UTC. Its Pod was
        gone a minute later, but `latest-success` on the East claim names its receipt of
        144,976 checked files. Thus all five CronJobs passed a natural run on `9e6df983`.
        [Dagster run](tmp/tasks/dev/waits-check-1207/README.md#dagster-east-run)
  - [x] Keep the S3 keys away from the copy commands that do not use S3. With
        `FAILURE_LOG_HIDE_S3_KEYS=1` both wrappers remove the keys from the command's
        environment. The Dagster and Qdrant CronJobs set it live from 22:11 UTC December 3. It
        takes effect with the next runtime pin. A same-user process can still read the keys,
        and the namespace has no write-only log identity.
        [Hidden keys](tmp/tasks/dev/s3-keys-hidden-1203/README.md)
  - [x] Bound the rclone wrapper's upload inside the Pod grace. The wrapper now stops an upload
        after `FAILURE_LOG_UPLOAD_LIMIT_SECONDS`, 30 seconds by default, and prints a warning.
        The next runtime pin carries it.
        [Upload limit](tmp/tasks/dev/rclone-upload-limit-1203/README.md)

- [WAIT] Delete the old InfluxDB standby claim `influxdb-standby-data` on
  `rook-ceph-block-south-east`. The standby now uses the West claim
  `influxdb-standby-west-data`. On December 5 the user answered "not yet". Wait: the user's
  approval of that deletion.

- [WAIT] Apply the West-first rule to the other persistent database Pods outside West. These
  ran on East, south-east, or Pacific storage on December 2: ThingsBoard PostgreSQL `east`,
  `pacific`, `south-east`, and `east-expiry-drill`, TimescaleDB `east` and `pacific`, CVAT
  PostgreSQL `east` and `pacific`, alert-audit PostgreSQL `east`, and the East and Pacific
  PostGIS recovery clusters. Replace each with a scheduled mirror and failover steps. A design
  on December 3 proposes WAL archiving to regional buckets and recovery drills, with a first
  trial on the alert-audit database that needs the user's approval.
  [Design](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/database-mirror-design.md) On
  December 4 the preparation found that the alert-audit image has no `barman-cloud` tools, so
  the trial first changes it to `ghcr.io/cloudnative-pg/postgresql:18.7-system-trixie`. Both
  databases use the `C` collation, so the C library change keeps index order. In-tree archiving
  ends in CloudNativePG 1.31.0, and its plugin needs a cluster-wide install. The archive patch
  and a drill cluster passed server dry runs.
  [Trial preparation](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md)
  The user approved the trial on December 5. It used in-tree archiving, because namespace
  access cannot install the plugin. At 07:40 UTC the cluster archived WAL, but the
  CloudNativePG image has no account for UID 70, which owns the data. Peer authentication
  failed, so the cluster went back to the Alpine image at 07:57 UTC with the same claims.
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
  Each further database restarts a production writer, so it needs the user's decision. Six Pods
  read West claims from nodes outside West. The CVAT and JupyterHub deploys at 02:17 UTC on
  December 3 moved five of them to West nodes: two CVAT workers, ClickHouse, kvrocks, and the
  hub. [Deploys](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/deploy-1203/README.md) At
  03:58 UTC the WebDAV server moved to `k8s-u200-00.calit2.optiputer.net` in West. Its West
  preference comes from commit `c63ce276`, and it answered HTTP 200. All six Pods now run in
  West. [WebDAV move](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/webdav-apply/apply.log)
  The Pacific replica memory task ends when that replica retires. Delete no claim or database
  resource without the user's approval for that object, because an operator can delete its
  claim. [Inventory](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/README.md) On December 7
  the user chose ThingsBoard PostgreSQL and Map PostGIS for WAL archiving next. The user set no
  restart window, so restart outside Dagster writer runs and use a switchover. Wait: the
  subtasks below.
  - [x] Archive WAL from ThingsBoard PostgreSQL `thingsboard-native-postgres` in
        `nrp-thingsboard`. Its image already has the archive tools. Then recover a drill
        cluster in East from the archive and compare its rows with West. On December 7
        archiving started at 17:34 UTC with no Pod restart. The second base backup ended at
        19:15 UTC, and the drill cluster recovered from it at 19:20 UTC. Its rows matched West,
        except for 40 rows that West wrote after the drill's last replayed segment. The drill
        is hibernated, and its claims stay.
        [Evidence](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-thingsboard-1207/README.md)
  - [x] Write the steps that start WAL archiving on a promoted Map or ThingsBoard copy. On
        December 7 the
        [Map steps](storage/map-postgis-regional-replication.md#wal-archive-after-a-promotion)
        and the
        [ThingsBoard steps](sensors/thingsboard/k8s/native/README.md#wal-archive-after-a-promotion)
        went into the docs. A promoted copy gets a `backup` section whose path ends in its own
        name, so its WAL stays apart from the West WAL. The steps also point the archive
        failure alert at the promoted copy. The Map steps change the image first.
  - [WAIT] Move the Map PostGIS regional recovery clusters to `ihv-map-postgis:18.6-ihv.1` at
    their next coordinated restart, as the alert-audit East mirror did. Their base image has no
    archive tools, so the promotion steps change the image if this move has not happened. The
    same restart can take the `gdc-mren-dtn` exclusion above. Wait: the next coordinated
    restart of each regional recovery cluster.
  - [WAIT] Delete the drill cluster `thingsboard-wal-drill-east` in `nrp-thingsboard` and its
    claims `thingsboard-wal-drill-east-1` (25 GiB) and `thingsboard-wal-drill-east-1-wal` (5
    GiB) on `rook-ceph-block-east`. The drill passed on December 7 and is hibernated. Wait: the
    user's approval for each object.
  - [WAIT] Delete the drill cluster `map-postgis-wal-drill-east` in `ihv-cenic` and its claims
    `map-postgis-wal-drill-east-1` (30 GiB) and `map-postgis-wal-drill-east-1-wal` (5 GiB) on
    `rook-ceph-block-east`. The drill passed on December 7 and is hibernated. Deleting the
    cluster also deletes both claims. Wait: the user's approval for each object.
  - [WAIT] Keep or delete the ThingsBoard base backup 1 objects under
    `thingsboard-native-postgres/base/20261207T173712/` in the archive path. That backup began
    in a segment that the archive does not have, so it cannot start a restore. Wait: the user's
    decision.
  - [x] Archive WAL from Map PostGIS `map-postgis-west-recovery-20261002`. Build its archive
        image on the same Alpine base, because the `en_US.utf8` collation sorts by bytes on
        musl and a glibc image would put the text indexes in the wrong order. Then recover a
        drill cluster in East and compare its rows with West. On December 7 the writer moved to
        `ihv-map-postgis:18.6-ihv.1` at 18:45 UTC and archived its first segment at 18:53 UTC.
        The base backup completed at 19:34 UTC, and the drill cluster recovered from it at
        19:44 UTC. Its rows matched West in each compared table, except for skipped Dagster
        sensor ticks that West deleted at their age limit of 7 days. The drill is hibernated,
        and its claims stay.
        [Evidence](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-map-postgis-1207/README.md)
  - [WAIT] Ask the user how often to take a base backup of each archived database, and if any
    archived object can expire. The alert-audit and Map PostGIS archives each have one base
    backup, and the ThingsBoard archive has one usable base backup. None has a
    `retentionPolicy`. A recovery replays all WAL after its base backup. ThingsBoard wrote
    about 11 GB of WAL a day on December 7, before compression. A schedule adds storage, and
    each deletion needs the user's approval. Wait: the user's decision.
  - [x] Add a check that each archive path receives new WAL objects. A no-op archive command
        keeps `pg_stat_archiver` current, so the failure alerts stay quiet if archiving stops
        that way. A fixed age limit does not work: from December 5 to 7 the alert-audit primary
        archived no segment in 19 of 49 hours. Every 15 minutes the CronJob
        `ihv-wal-archive-receipt-check` compares the newest East object in each path with
        `cnpg_pg_stat_archiver_last_archived_time` of its primary, so a quiet database does not
        page. A failed run fires `IHVCronJobRunFailed`. At 00:41 UTC on December 8 its first
        run found each of the three archives within 1 second of its primary.
        [Check](tmp/tasks/dev/wal-archive-receipt-check-1207/README.md)
  - [WAIT] Choose the WAL archive path before NRP installs CloudNativePG 1.31.0, which ends
    in-tree `barmanObjectStore` archiving. On December 7 the operator image was
    `cloudnative-pg:1.29.2`. The Barman Cloud plugin needs a cluster-wide install, which
    namespace access cannot do. Wait: the user's decision.
  - [x] Alert when an archive command hangs. A hung command fails nothing and archives nothing,
        so the failure alert and the receipt check both stay quiet. The primary keeps its
        unsent segments as `.ready` files. On December 8 each of the three WAL archive alerts
        gained a branch that pages when a segment waits for ten minutes and the primary
        archived nothing for 30 minutes. Prometheus served the three rules at 01:02 UTC.
        [Alert](tmp/tasks/dev/wal-archive-hang-alert-1208/README.md)
  - [x] Delete the drill cluster `ihv-alert-audit-wal-drill-east` and its claims
        `ihv-alert-audit-wal-drill-east-1` and `ihv-alert-audit-wal-drill-east-1-wal` on
        `rook-ceph-block-east`. The user approved the deletion on December 7. At 17:15 UTC the
        cluster, both claims, and the 11 objects that it owned were gone. The West cluster and
        its East mirror still archive WAL.
        [Deletion](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/drill-delete-1207/README.md)
  - [x] Move the East mirror `ihv-alert-audit-postgres-east` to the archive image. A failover
        makes it the writer. It ran Alpine PostgreSQL 18.6 and had no archive tools. At 08:57
        UTC it restarted on the West image, was down about 30 seconds, and streams again.
        [East mirror](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md#east-mirror-on-the-archive-image)

- [x] Make the eight alert replay tests fail when promtool is missing, as `replay_alert_rule()`
      does. CI runs no pytest, because it only publishes images. On December 7, with `promtool`
      hidden, 11 cases failed and none skipped. With `promtool`, all 35 passed.
      [Receipts](tmp/tasks/dev/promtool-skip-1207/README.md)

### Maintenance

- [/] Run a simplify/docs pass of up to 25 slices. Prefer refactors that span modules. Commit
  each slice after its focused tests pass. Run the full suite after each fifth slice and at the
  end. CHANGELOG.md records each slice.
  - [ ] Read the alert scope (namespaces and team) once for each bridge or digest run, and pass
        it as one value. The bridge now reads `PROMETHEUS_ALERT_TEAM` five times in each poll.

- [WAIT] Daily: run the data-protection Job check with `--log-dir`. Record each new failed or
  late Job in its task, with the saved logs. The check sends no message. The December 9 check
  at 09:44 UTC found 12 failed Jobs and no late Job. Their tasks or records hold each one. One
  WAL receipt check Pod did not start in 300 seconds, and the next runs passed.
  [Check](tmp/tasks/dev/data-protection-check-1209/README.md) Wait: the December 10 run, after
  the Mac Studio backup at 09:20 UTC.

- [x] Install `s3transfer==0.17.1` by hash in `storage/recovery/Dockerfile.alert-audit-backup`,
      and add `pip check` to its build. Alpine's boto3 1.43.6 requires s3transfer 0.17 or
      later, but Alpine installs 0.16.0. Pipeline 96599 published the build `d60ea71c` on
      December 7, and `cvat-coordinated-backup-east` passed on it at 06:47 UTC on December 8.
      The three alert-audit backups moved at 08:38 UTC, and their first runs passed from 09:11
      to 09:31 UTC. The CVAT backend backups moved at 09:27 UTC, and the ODM state backups at
      10:36 UTC. The two readback Job manifests moved in the repository. For these consumers
      the new build changes no code that they run, only Alpine packages and s3transfer. On
      December 9 ODM state East passed at 04:31 UTC, and the three CVAT backend backups passed
      from 06:07 to 06:27 UTC. ODM state S3 passed at 09:11 UTC, so each consumer passed on the
      build.
      [Evidence](tmp/tasks/dev/alert-audit-backup-s3transfer-1207/README.md#fourth-pin-on-december-8)

- [x] Add a test that the three `ihv-map-dagster` pins in `ingestion/dagster/k8s/dagster.yaml`
      match: the run launcher `job_image`, the webserver, and the daemon. Each deploy changes
      all three by hand. `test_dagster_services_and_run_pods_pin_one_image` now fails when one
      pin differs, as a changed daemon pin showed.

- [x] Give the Dagster tests one loader for `ingestion/dagster/k8s/dagster.yaml` and its
      instance ConfigMap. Done on December 8:
      `tests/support/map_ingestion_dagster_test_support.py` holds the loader, and eight test
      modules use it.

- [x] Move the helpers that tests import from other test modules to `tests/support`. Done on
      December 8: `intake_report` moved to `map_ingestion_review_action_support.py`,
      `native_source` to the new `survey_source_support.py`, and the review-table module to
      `map_ingestion_review_table_support.py`. No test module imports another test module now.

## Deferred

- [x] Render the helper folder lookup of the public and private sensor export notebooks from
      one generator function. `render_repo_root_lookup` in `sensor_notebook_documents.py` now
      renders it for both setup cells. When no folder holds the helper, the cell raises a
      `RuntimeError` that names `NOTEBOOK_REPO_ROOT`. The Sensor Data image `c9147ff0` keeps
      the earlier cell until its next build. That cell differs only when no folder holds the
      helper. [Evidence](tmp/tasks/sensors/export-root-lookup-1207/README.md)

- [WAIT] Qualify the coordinated relay schedule if the East writer starts to use
  `--verification-session`. The live East CronJob passes no arguments, so it runs the
  sequential writer. Each check below needs a full production relay run and an independent
  readback. Wait: an East writer that uses `--verification-session`.
  - Check relay passes in batches. A relay run now checks each pass as one batch, so a deadline
    loses that pass's proofs. The sequential East writer saves proofs after each 512 GiB batch.
  - Measure the bounded writer metadata checks during a full proof merge. Preserve proof order
    and atomic output.
    [Writer validation](tmp/tasks/dev/priority-waits-0146-20261127-bR8LiJ/README.md)
  - Release reader reservations after each checksum report. Bind each relay to the exact writer
    UID and its remaining time budget.
    [Scheduled launcher check](tmp/tasks/dev/mirror-scheduled-1128-y7AsdxG9/README.md)
  - Qualify bounded directory reads (`--parallel-destination-inventory`) on the full East
    destination. Preserve path checks, writer ownership, and full validation before transfer.
    [Destination worker](tmp/tasks/dev/east-destination-implementation-U5m8xy1E/README.md)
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

- [WAIT] Remove the legacy `ihv-image-runner-gitlab-runner` ConfigMap from the runner
  post-renderer at the next runner maintenance. No workload has mounted it since December 2.
  [Retired ReplicaSets](tmp/tasks/dev/runner-upgrade-1202-Vw2kNp8r/README.md#mcp-qualification-and-retired-replicasets)
  Wait: the next runner maintenance.

- [x] Move the upstream JupyterHub profiles (Scipy, R, Julia, Tensorflow, Pytorch, Datascience,
      Pyspark, and All Spark) from the `2026-08-17` snapshots to `2026-12-07`, with `cuda13`
      for Pytorch. These images run Python 3.14 and JupyterHub 6.2.0 in the user server. The
      SAM3 image `28c38cc1` and the Sensor Data image `c9147ff0` moved to the same snapshots.
      Helm revision 55 serves all of them from 13:01 UTC on December 7. The SAM3 env check
      passed every image check, then stopped at the operator token file, because the
      `huggingface-token` Secret was removed on October 30. [yolo/TODO.md](yolo/TODO.md)
      records the move of the CVAT semantic worker to the same SAM3 image.
      [Builds, smoke tests, and deploy](tmp/tasks/dev/jupyter-profile-move-1207/README.md)

- [x] Move the JupyterHub chart from 4.4.1 (JupyterHub 5.5.1) to 4.4.5 (JupyterHub 5.5.5), the
      newest stable release on December 7. The chart changes only image tags, and its two hub
      Python files equal the copies in `notebooks/hub_chart_scripts/`. Helm revision 56 serves
      it from 13:10 UTC on December 7. JupyterHub 5.5.5 still ships the integer schema version,
      so the schema overlay stays.
      [Chart comparison and deploy](tmp/tasks/dev/jupyterhub-chart-445-1207/README.md)

- [WAIT] Move the JupyterHub chart to its first stable 5.x release, so the hub and the user
  servers run the same major version. The December 7 notebook images run JupyterHub 6.2.0 in
  the user server, and the hub runs 5.5.5. A local test passed that pair, and only a version
  warning differs.
  [Version check](tmp/tasks/dev/jupyter-profile-move-1207/README.md#hub-and-single-user-versions)
  If the chart's two hub Python files change, the deploy script stops. Then update the copies
  in `notebooks/hub_chart_scripts/` and their `NOTICE`, rebuild the operations image, and pin
  its new digest. Remove the schema overlay when the new hub image ships the string version.
  Wait: a stable chart with JupyterHub 6. On December 7 the chart repository lists only 5.0.0
  development builds with JupyterHub 6.2.0. Check the repository once a week.

- [x] Remove the two `admin_users` lists from `notebooks/k8s/config.yaml` and keep
      `hub.loadRoles.admin`. Helm revision 57 went live at 13:52 UTC on December 7. The hub log
      has no `admin_users` warning, the owner keeps the admin role, and the idle culler gets
      HTTP 200. [Evidence](tmp/tasks/dev/jupyterhub-admin-users-1207/README.md)

- [WAIT] Confirm the owner's admin access at the first sign-in after Helm revision 57. Since
  that revision, only the CILogon `sonoma.edu` domain rule admits the owner. Check the hub log
  for the login and the hub database for the admin flag and role.
  [Login path](tmp/tasks/dev/jupyterhub-admin-users-1207/README.md#finding) Wait: the owner's
  next sign-in to the hub.

- [x] Build the notebook images from their tracked Dockerfiles. The YOLO, SAM3, and nerfstudio
      build Jobs now copy the ConfigMap that
      `notebooks/scripts/sync_image_build_context.sh <profile>` fills from the tracked
      Dockerfile and, for YOLO, the notebooks. A test compares each env check Pod with its
      Dockerfile pins. In the cluster, each Job's copy step wrote files with the SHA-256 values
      of the tracked files. [Evidence](tmp/tasks/dev/notebook-build-context-1207/README.md)

- [WAIT] Delete the unused ConfigMap `yolo-profile-notebooks`. The YOLO build Job now uses
  `yolo-jupyterhub-build-context`. The Step 6 build Job's 24-hour TTL ended at 08:24 UTC on
  December 8. At 08:56 UTC no Job, CronJob, Deployment, StatefulSet, or Pod referred to the old
  ConfigMap. [Evidence](tmp/tasks/dev/notebook-build-context-1207/README.md#old-configmap)
  Wait: the user's approval to delete it.
