# IHV - TODO Tasklist

Status markers: `[ ]` unstarted, `[/]` in progress, `[WAIT]` waiting (its `Wait:` sentence
names the trigger), `[SKIP]` blocked (its `Blocker:` sentence names the blocker), and `[x]`
done.

## Pending

### Urgent

- [x] Restore CVAT data access on the backend server. On December 5 the West CVAT data claim
      `cvat-backend-data-west-v1` had a broken mount on `k8s-gpu-2.ucsc.edu` and
      `fiona8.ucsc.edu`. The running server on `k8s-gpu-2.ucsc.edu` gets "Permission denied" on
      `/home/django/data`. The annotation, export, and utils workers could not start for up to
      6 days. At 21:55 UTC the three stopped worker Pods were saved and deleted. Their new Pods
      run on other nodes and pass read and write checks.
      [Evidence](tmp/tasks/yolo/cvat-node-mount-1205/README.md) The user approved a restart. At
      00:15 UTC on December 7 the Deployment restarted in 1 minute 40 seconds. The new server
      runs on `fiona8-1.calit2.uci.edu`, lists and writes `/home/django/data`, and its API
      answers 200.

- [x] Send critical alerts at once and other alerts in a digest every 4 hours. The user chose
      this on December 4. Alert-pipeline, service-risk, and late-backup alerts
      (`severity: critical`) keep immediate failing and recovery messages. All warnings go into
      a digest at 03:00, 07:00, 11:00, 15:00, 19:00, and 23:00 Pacific. The bridge must clear
      stored warning state without a burst of recovery messages. The digest covers the time
      since the last digest, up to 24 hours, and sends nothing when no warning fired. The code
      needs a new `ihv-failure-runtime` image, so deploy it with the next runtime pin. In the
      24 hours to 02:22 UTC on December 4, our rules had 61 warning windows and 23 critical
      windows. [Alert windows](tmp/tasks/dev/health-review-1204/README.md)
  - [x] Write the routing, the bridge migration, the digest CronJob, and their tests. The full
        `tests/k8s` and `tests/dev` run and `make mypy` passed.
  - [x] Deploy. Runtime `e445cdde` passed the quiet digest probe and both wrapper probes. The
        37 pins moved to it, and the reconcile script ran at 05:41 UTC on December 4. The
        bridge migration cleared 176 warning records with no recovery message and kept the one
        critical record.
        [Qualification and deploy](tmp/tasks/dev/alert-digest-qualify-1204/README.md)
  - [x] Check the first digest at 23:00 PST on December 3 (07:00 UTC December 4). Read its Job
        log and the delivery audit, and confirm one email and one Slack post. It covered 9
        warning series. SMTP accepted the email at 07:00:25 UTC, the Slack post printed no
        warning, and the window record ends at 07:00 UTC.
  - [x] Retry a failed Slack post in the digest. The state is saved with the email before the
        post, so a failed post did not reopen the window. The post was lost instead. Each
        digest post now gets up to 3 requests, 5 seconds apart, in the same run.
  - [x] Keep the first window when the first digest run fails. The first run now saves its
        window start before it reads Prometheus.
  - [x] Deploy the Slack retry, the first-window fix, the history module, and the two split
        modules. Runtime `9e6df983`, built from `f50c8653`, passed the quiet digest probe and
        both wrapper probes on December 4. The batch move pinned the bridge and the digest to
        it at 05:18 UTC on December 5. The 07:00 UTC digest ran on it, covered 92 warning
        series, emailed the user's three addresses, and moved its window to 07:00 UTC.
        [Qualification](tmp/tasks/dev/runtime-batch-qualify-1204/README.md) and
        [later runs](tmp/tasks/dev/runtime-batch-qualify-1204/move/README.md#later-runs)
  - [x] Add `FAILURE_ALERT_WEBHOOK_URL` and `FAILURE_ALERT_WEBHOOK_TOKEN` to the redaction
        lists of the bridge and the digest. Neither Pod gets these variables now, so the change
        guards a later Secret edit. A test requires each SMTP, Slack, webhook, and audit
        credential in both lists. Live since 05:58 UTC on December 4.
  - [x] Move the range read out of `prometheus_alert_query.py` into the new
        `prometheus_alert_history.py`. The query module went from 528 to 448 lines.
  - [x] Split `send_k8s_failure_alert.py` and `prometheus_alert_email_bridge.py`, which were
        over 500 lines. The four monitor helpers moved to `k8s_failure_alert_monitor.py`, and
        the sender went from 519 to 370 lines. The bridge's poll counters moved to
        `prometheus_alert_poll_state.py`, and the bridge went from 521 to 426 lines.

- [x] Finish the remaining November 18 recovery checks for shared Prometheus and East
      shared-media readback. Preserve real failures, notification state, failed evidence,
      stored versions, and storage holds.
      [Delivery audit](tmp/tasks/dev/bridge-posthold-audit-20261130-F7amwXtG/README.md)
  - [x] Verify the first natural run of the CPU-first reference coordinator at 12:00 UTC on
        December 3. The coordinator completed at 12:03 UTC. With no changed input, it chose
        `skip` and left the suspended GPU writer Job unstarted. The IHV stale-run alert watches
        the coordinator.
        [Cutover and first run](tmp/tasks/dev/reference-cutover-1202-Q7mRfX2c/README.md),
        [qualification](tmp/tasks/dev/reference-coordinator-qualify-1202-kQnqejJV/README.md),
        and
        [coordinator design](tmp/tasks/dev/reference-coordinator-gate-0730-20261202-RLZzgrEC/README.md).

- [WAIT] Create and verify daily East and Pacific mirrors of West ihv-data. Keep the West
  refresh and its writers active. Reuse the existing Pacific claim and paths. Retain replaced
  files and disable destination deletions. Keep each regional schedule suspended until its full
  receipt passes an independent destination-only readback. Wait: the daily East CronJob runs,
  which save file proofs in each batch. With 32 checkers one batch takes about 4 to 5 hours, so
  the first receipt comes in the December 9 run.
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
    Wait: the first full East receipt. A batch holds at least 512 GiB, so at least 3.3 of 8.93
    TB have proofs. At 4 batches a day, the receipt comes in the December 9 run.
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
    the first full East receipt and its independent readback, about December 8 or 9.
  - [WAIT] Qualify the published readback metadata change from GitLab job 200062 on the full
    dataset. Verify the destination receipt without source access and record peak memory. The
    natural East reader now pins `a956b80b`, which is built from later code with this change.
    [Published image and smoke checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md)
    Wait: the first full East receipt and its independent readback, about December 8 or 9.

- [x] Keep the alert-audit backups passing through transient Central S3 responses. From 17:57
      UTC on December 3 the backups run image `32e6285f`. Its Central retry hook repeats a
      verified read or a create-only PUT after HTTP 503, with waits of 2 to 16 seconds. In the
      day to 19:25 UTC on December 3, East passed 24 of 24 runs, West 23 of 24, and Central 22
      of 24. Both Central runs on the new image waited through HTTP 503 and passed.
      [Day review, retry change, and first runs](tmp/tasks/dev/alert-audit-day-1203/README.md)

- [x] Recover the approved CASPAR image list and verify the retained model bindings. The two
      archived ConfigMaps contain the same 1,366 names. A read-only Job verifies all five model
      files for each retained input. The performance and recovery models match only 14 and 13
      approved names, respectively. All 1,348 registered images in the separate temporal model
      match the list. The [Splat tracker](splat/TODO.md) records the 18 missing images as the
      remaining coverage gap for a fully registered cohort.
      [Original list and live readback](tmp/tasks/dev/caspar-binding-recheck-20261206/README.md)
      · [December 2 Job retirement](tmp/tasks/dev/caspar-job-retire-20261202/README.md)

### Priority

- [ ] Resume a partial registry blob upload at the next attempt of the image archive publisher.
      `k8s/images/publish_image_directory_chunks.sh` starts a new upload session for each
      attempt, so a retry uploads a partial layer again from its start. Thus a layer that needs
      more than one attempt never publishes. On December 7 the first cuda13 notebook build
      uploaded 2.35 of 3.10 GB of one layer in its 30-minute attempt. Then attempt 2 started
      that layer again at 0.84 MB/s. Save the upload location after each chunk. At the next
      attempt, read the registry offset with a `GET` on that location, and continue from it.
      Start a new session when the registry rejects the location or the final digest. Then
      rebuild `ihv-image-archive-publisher` and repin its Jobs. Until then, the yolo notebook
      Job gives each attempt 2 hours.
      [Publish log](tmp/tasks/yolo/cuda13-step4-1207/build-jupyterhub-run1-image-publish.log)

- [x] Restore the CVAT coordinated backup after CVAT task `41` grew its cloud inventory. The
      December 6 run verified 1,271,252,856 bytes in 337 objects in 8 minutes. Task `41` adds
      178 raw fisheye PNGs (3.31 GB), so the December 7 manual run failed the 2 GiB total-byte
      limit. The limit is now 8 GiB, and the Job deadline is one hour. The CronJob runs
      `ihv-alert-audit-backup@sha256:6c65339c` (CI job 206962). A manual Job from it verified
      4,581,444,387 bytes in 515 objects in 15.5 minutes, with the first East upload of the new
      objects. Watch the run time if the inventory grows toward 8 GiB.
      [Failed run](tmp/tasks/yolo/cvat-284-1207/backup.log) ·
      [Passing run](tmp/tasks/yolo/cvat-284-1207/backup-2.log)

- [x] Bound the native build Job inventory in `NativeBuild.require_idle`. It reads all 2,147
      Jobs in `ihv-cenic` (54 MB of JSON on December 5) to find the `ihv-review-` build Jobs.
      On December 5 the read passed its 60-second limit once and failed CI job 206673. Label
      new build Jobs and select them by label, or read only the fields the check needs. Keep
      the check strict for an unfinished build Job that has no label. The Job read now uses the
      field selector `status.successful!=1` (231 Jobs, 5.4 MB), and the Pod read returns only
      live Pods (53 Pods, 1.2 MB). A live Pod of a succeeded build Job still blocks. The live
      check took 2.2 seconds. The Job read is ten times smaller, but it still grows with the
      failed Jobs that the namespace keeps.
      [Timeout](tmp/tasks/dev/image-build-inventory-1205/README.md)

- [x] Make the COLMAP GPU mapper fail when it cannot read its output FIFO. On December 5 a
      parallel test run on macOS failed once in three runs, because the FIFO open returned
      `EINTR` and `_run_colmap_gpu_mapper` missed the CPU fallback. Under bash 5 the same race
      made the open wait forever. The mapper output now goes through a process substitution,
      which uses a pipe and has no open step. Linux has no such race, so production was not
      affected. The tests need bash 4.4 or later from `PATH` and stop each shell after 60
      seconds. [Failure and fix](tmp/tasks/dev/colmap-fifo-eintr-1205/README.md)

- [x] Retry the registry token and digest lookup in `dev/images/image_push_pipeline.py` on a
      network error. A DNS lookup failure (`EAI_AGAIN`) failed one image job at 07:00 UTC and
      another at 17:46 UTC on December 4. The lookup now repeats after 5, 10, and 20 seconds
      when a request gets no HTTP status. An HTTP status still fails at once.
      [First log](tmp/tasks/dev/registry-dns-1204/job-203519.log) and
      [second log](tmp/tasks/dev/registry-dns-1204/job-203916.log)

- [x] Check that each failure runtime file list holds every module its files load. The image,
      the runtime ZIP, the Mac external monitor, and both ChirpStack deploys copy fixed lists
      from `k8s/failure_logging/failure_logging_asset_paths.sh`. A missing module passes the
      unit tests and fails only when a Pod or host sends an alert. A test must read both lists
      and resolve Python imports, module names in strings, shell `-m` calls, and sourced
      scripts. Done on December 4 with `tests/k8s/test_failure_runtime_inventory.py`. It found
      four capture and upload modules missing from the alert list, and the list now holds them.

- [x] Run the PurpleAir sync as a Deployment, with monitoring and maintenance like the other
      long-running services. Since 01:21 UTC on December 4 the Deployment runs the sync at
      start and at each 10-minute boundary. The first cycle and the 01:30 UTC cycle succeeded
      in less than 3 seconds, with both sinks. Prometheus scrapes the metrics, and the three
      new rules are healthy and inactive. The old CronJob is deleted, and its five Jobs stay
      for the sweeper. [Plan and evidence](tmp/tasks/dev/purpleair-deployment-1204/README.md)
  - [x] Add a service loop that runs the existing wrapped one-shot sync every 10 minutes. It
        keeps a failure bundle for each failed cycle, ends a cycle after a time limit, serves
        metrics and a liveness check, and stops cleanly on `SIGTERM`.
  - [x] Build the collector image with the loop, then pin its digest.
  - [x] Replace the CronJob with a Deployment, a Service, a ServiceMonitor, alert rules for
        stale syncs, missing metrics, and restarts, and a restart CronJob every two days.
  - [x] Move the CronJob monitoring lists, coverage document, and tests to the new objects.
  - [x] Suspend the CronJob, apply the new objects, verify cycles and the scrape, then remove
        the CronJob after saving it.

- [WAIT] Confirm the first idle user server cull after the culler role fix. When a user server
  stays idle for one hour, check the hub log for the culler's delete request and a 2xx
  response. [Culler role](tmp/tasks/dev/jhub-culler-role-1203/README.md) Wait: a user server
  that stays idle for one hour. Prometheus shows no user server Pod from November 28 to 06:00
  UTC on December 5, and the culler polls every 10 minutes with HTTP 200. The hub restarts at
  03:00 UTC every second day and loses its log, so read the log before the next restart.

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
  At 00:19 UTC on December 7, 15 groups were still degraded, with 0 incomplete. The count was
  15 from 08:19 UTC on December 6.
  [Pool state](tmp/tasks/dev/waits-check-1206/README.md#west-rbd-pool) Wait: the West RBD pool
  recovery, about seven more days. Recheck daily, next at about 00:20 UTC on December 8.

- [WAIT] Qualify 8 GiB for the ThingsBoard Pacific PostgreSQL replica at its next coordinated
  restart. Verify the owning Pod, original claims, and WAL catch-up. Keep the West production
  Cluster at 16 GiB per instance.
  [Memory and replication preflight](tmp/tasks/dev/cnpg-memory-0346-20261130-4sENpzR5/README.md)
  Wait: the next coordinated restart of the Pacific replica.

- [WAIT] Review overdue node exclusions against their original workloads. Use standalone Jobs
  for diagnostics. Keep each hold until its workload passes. Track exact CronJob ownership when
  qualifying natural runs.
  [Reviewer and ownership audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md#cronjob-ownership)
  Wait: the December 9 and December 11 reviews in the subtasks.
  - [WAIT] Review the 23 records kept on December 2 for a current fault by December 9. On
    December 3, pinned copies of live health CronJobs closed five due records and removed holds
    from `patternlab` and `prp-gpu-2`. Clemson keeps its holds after slow image downloads.
    Fifteen records have no copy that runs without side effects, so their holds stay until
    January 2. An affinity-only patch then made the 16 live registry CronJobs match the
    registry. Other workloads drop the released holds at their next deploy. Dagster-launched
    Splat Jobs keep the two removed `video-splat-gpu` holds until the next Dagster image
    deployment. The `pas.minn`, `pas.hart2`, and `gpn-fiona-mizzou-7` autoscaler holds stay
    after stalled image downloads.
    [December 3 probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/README.md),
    [December 2 review](tmp/tasks/dev/node-review-1202-Kp3sWq8z/README.md), and
    [autoscaler probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/autoscaler-probes-m2c20y/README.md)
    Wait: their review date, December 9.
  - [x] Review the ten records due December 4 or 5. Every native copy passed on `gpn-cisco1`
        and `gpn-cisco2`, and both nodes had at most 5 not-Ready minutes in seven days, so
        their holds are removed. `ucm-fiona01.ucmerced.edu` is added to the monitoring and
        archive dead-man profiles after 387 not-Ready minutes and four failed Jobs. The others
        stay: three nodes were cordoned or tainted, two had recent not-Ready minutes, and two
        have no copy without side effects. An affinity-only patch made 18 live CronJobs match.
        CNPG Cluster consumers take the change at their next coordinated restart.
        [December 4 review](tmp/tasks/dev/node-review-1204/README.md)
  - [WAIT] Recheck the `starlightdtn108` CoreDNS path on December 11 with the Northwestern
    native Jobs. On December 4 it still could not reach the CoreDNS Pod on
    `ps-sdmz.southalabama.edu` over UDP or TCP, and the control node could. Its hold stays.
    [December 4 check](tmp/tasks/dev/northwestern-dns-1204/README.md) Wait: December 11.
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
    [Drift review](tmp/tasks/dev/node-review-1202-Kp3sWq8z/postgis-drift-1203/README.md) Wait:
    the next coordinated restart of each CNPG Cluster consumer.
  - [SKIP] Keep the Chase CI 01, Haosu-21, and Haosu-22 GPU holds while taints or GPU capacity
    block the original workload checks. At 22:34 UTC on December 3, all three still had the
    `nautilus.io/issue` taint, and Haosu-22 also had a `self-node-remediation` taint.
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
    failed one minute before. Forty-two seconds later all three had it.
    [Replica check](tmp/tasks/dev/prom-replica-check-1202-gAsQqn7b/README.md)
    [Proxy deployment and failure windows](k8s/monitoring/incidents/2026-11-26-kube-state-metrics-proxy-oom.md)
    and
    [public routing check](tmp/tasks/dev/central-prometheus-dedup-20261125-8NseRU/README.md).
    Wait: a replica mismatch in a later check. Namespace access cannot see the routing records.
  - [WAIT] Verify pending memory timers through exporter recovery. The guard requires fresh
    memory samples for every expected container under the same Pod UID.
    [Full-rule replay](tmp/tasks/dev/memory-rule-replay-2256-20261126-Yy69Xc/README.md) Wait:
    the next kube-state-metrics exporter recovery. Namespace access cannot repair the exporter.

- [WAIT] Wrap the data-protection Jobs with the existing failure-logging wrapper. Use
  `SEND_FAILURE_ALERTS=0` and `PERSIST_COMMAND_LOGS_ONLY=1`, as `cvat-postgres-tls-health`
  does. The wrapper saves each failed command's log to S3 before Kubernetes removes the Pod,
  and it sends no message. The three CVAT backups and the three alert-audit backups now use it,
  and wrapped runs passed. The failed-Job sweeper saves each failed Job's Pods, last 2,000 log
  lines, and events within five minutes. A Job that fails by exit code keeps its log in that
  bundle. A deadline failure deletes the running Pod, so its bundle keeps only events. The
  readback, report, and mirror Jobs set deadlines of up to 20 hours. The wrapper passes
  `SIGTERM` to its command and uploads the log when the command ends. The round launcher
  rejects a writer Job with init containers, and the reader must have no env or credentials. On
  December 6 the user chose to bake the wrapper into the mirror image. CI built `ihv-s3-mirror`
  `a956b80b` with a wrapper-only `failure-logging.pyz` in `/opt/ihv`. A probe with the writer's
  security context passed: exit 3 and SIGTERM each uploaded a bundle, and the command saw no S3
  keys. The repository writer now runs the wrapper with the log-only settings, and the writer
  and reader pin `a956b80b`. The reader stays unwrapped, because it must have no credentials.
  The writer usually stops at its deadline, so it will save about one bundle of up to 1 MiB a
  day. [Wrapper in the writer](tmp/tasks/dev/s3-mirror-wrapper-1207/README.md) The script
  patched the live writer container at 06:15 UTC on December 7, after the December 6 run ended.
  The live container matches the committed manifest, apart from server defaults. The CronJob
  kept its UID and `suspend: false`.
  [Guard conflict](tmp/tasks/dev/east-mirror-eviction-1203/README.md#wrapper-guard-conflict)
  Seed copies run from the mirror CronJobs, so the same decision covers the seeds. The 11
  one-off manifests start no live run. Wrap one only when a task starts it again. Their S3 Jobs
  already use the same `s3-credentials` Secret.
  [CVAT wrapper](tmp/tasks/dev/cvat-east-wrapper-1202-vpWZKDlv/README.md),
  [inventory](tmp/tasks/dev/data-protection-wrap-1202-Qz5mHt2k/README.md),
  [exit-code probe](tmp/tasks/dev/failed-job-sweeper-1202-Zp6teAtR/README.md#verification), and
  [deadline bundles](tmp/tasks/dev/tls-autoscaler-fail-1203/README.md) Wait: the first wrapped
  run, which starts at 10:13 UTC on December 7 and saves its bundle at its deadline, about
  06:13 UTC on December 8. Also wait for the subtask below.
  - [WAIT] Wrap the five other data-protection CronJobs: `chirpstack-archive-backup-east`,
    `map-dagster-artifacts-east`, `qdrant-snapshot-east`, `regional-s3-artifacts-central`, and
    `regional-s3-artifacts-east`. At 09:30 UTC on December 3,
    `chirpstack-archive-backup-east-29938170` ran for its full 30-minute deadline and left no
    log. Its runs normally take 2 to 4 minutes. The rclone wrapper uses POSIX `sh`, so the two
    rclone CronJobs can run it. Check the Python and mirror images before choosing their
    wrapper.
    [Evening check and list](tmp/tasks/dev/data-protection-check-1203-evening/README.md) The
    rclone wrapper also lost the log on `SIGTERM`, because its trap waited for the command. It
    now forwards `SIGTERM`, waits up to 10 seconds, and uploads the log one time. A probe Pod
    on runtime `655f981b` proved the upload in the cluster on December 3, and a probe on the
    noise-fix runtime `47d2eaeebd77` left a clean Pod log. Wrap each CronJob on the current pin
    `ad305d56` first, with the wrapper as the container's main process, so natural runs qualify
    the wrap apart from the runtime. All five run the wrapper from 21:50 UTC on December 3. The
    first natural ChirpStack run on the wrapper passed at 22:30 UTC on December 3.
    [ChirpStack run](tmp/tasks/dev/data-protection-wrap-1203/README.md#first-natural-chirpstack-run)
    Verify the first natural run of `map-dagster-artifacts-east` at 04:13 and the regional
    copies at 05:37 and 05:47 UTC on December 4. Check that each run passes and that a failed
    run leaves its log under `_logs/job/ihv-cenic/<name>/`. The `qdrant-snapshot-east` run at
    03:43 UTC failed in 5 seconds, because its node `ucm-fiona01` was not Ready and Qdrant was
    down. The wrapper ran and kept the traceback.
    [Qdrant run](tmp/tasks/dev/data-protection-wrap-1203/README.md#first-natural-qdrant-run) On
    December 4 the Central copy passed. The East copy failed, because `ucm-fiona01` went
    NotReady at 06:34 UTC and its Pod was evicted. Both failed runs kept complete bundles under
    `_logs/job/ihv-cenic/`. Both regional CronJobs now avoid the `core-services` hosts, and the
    manual East copy passed at 07:54 UTC with 0 differences.
    [Regional copies](tmp/tasks/dev/regional-copy-nodes-1204/README.md) The first natural
    `map-dagster-artifacts-east` run passed at 11:12 UTC on December 4 with 0 differences for
    142,651 files, so all five CronJobs had a first natural run.
    [Dagster run](tmp/tasks/dev/data-protection-wrap-1203/README.md#first-natural-dagster-run)
    The repository now pins runtime `e445cdde`, which holds the `9d62ee0af657` changes: the
    deadline upload, the 30-second upload limit, and `FAILURE_LOG_HIDE_S3_KEYS`. On December 4
    its wrapper probes passed as on December 3. The newer runtime `9e6df983` keeps these
    changes, and its wrapper probes passed on December 4. After the December 5 checks of
    `ad305d56`, move these five CronJobs live to `9e6df983` with the batch move.
    [Probes](tmp/tasks/dev/runtime-batch-qualify-1204/README.md#wrapper-probes)
    [Wrap order and ChirpStack](tmp/tasks/dev/data-protection-wrap-1203/README.md) Each of the
    five Pods sets `terminationGracePeriodSeconds: 60`, which holds the 10-second grace, 2
    seconds, and the 30-second upload. These CronJobs send no alert.
    [Wrapper change](tmp/tasks/dev/rclone-wrapper-term-1203/README.md) The Python wrapper had
    the same gap and now uses the same limits, so the pin also carries it to
    `qdrant-snapshot-east`. A probe on that runtime, `9c8738e0107c`, saved the log in 12
    seconds on December 3. That CronJob sets `PERSIST_HELPER_TIMEOUT_SECONDS=30`, live and in
    the repository. [Move plan](tmp/tasks/dev/runtime-batch-qualify-1204/move/README.md) The
    evening list also named `cvat-coordinated-backup-east`, because it read only the first
    command word. That CronJob runs the Python wrapper from its `ihv-alert-audit-backup` image,
    and its `timeout 1100` ends the command before the 1,200-second deadline. It gets the new
    wrapper with its next image pin.
    [Python wrapper](tmp/tasks/dev/python-wrapper-term-1203/README.md) The batch move put all
    five on runtime `9e6df983` at 05:28 UTC on December 5. The ChirpStack backup and both
    regional copies passed on it the same morning.
    [Move](tmp/tasks/dev/runtime-batch-qualify-1204/move/README.md#move-december-5) On December
    6 `qdrant-snapshot-east` passed on `9e6df983` at 03:43 UTC.
    `map-dagster-artifacts-east-29942173` failed at 07:06 UTC, because its node `ucm-fiona01`
    went NotReady at 07:02 UTC. Its bundle keeps the events but no container log, because the
    kubelet was unreachable.
    [First runs](tmp/tasks/dev/waits-check-1206/README.md#first-runs-on-runtime-9e6df983) The
    `dagster-artifacts-east` node profile now excludes `ucm-fiona01`, live from 00:46 UTC on
    December 7. Wait: the next `map-dagster-artifacts-east` run at 04:13 UTC on December 7.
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

- [x] Keep one `ihv-failure-runtime` pin for the failure-logging wrapper. The December 5 gate
      checks of `ad305d56` from 02:00 to 05:00 UTC passed with clean logs. At 05:10 UTC on
      December 5, all 38 references and both MCP restart senders were pinned to the qualified
      runtime `9e6df983`. Groups 1 to 4 moved from 05:11 to 05:50 UTC. The sorter moved at
      09:01 UTC after its natural run passed, and at 09:02 UTC the server diffs of all 34
      consumers were empty.
      [Final diffs](tmp/tasks/dev/runtime-batch-qualify-1204/move/diff-final-0902.txt) On
      December 6 `jhub-proxy-restart` and `ihv-s3-to-cephfs-nightly` passed on `9e6df983` at
      02:00 UTC with clean logs.
      [First runs](tmp/tasks/dev/waits-check-1206/README.md#first-runs-on-runtime-9e6df983)
      From 02:00 to 05:09 UTC on December 7, the eight other restart senders passed on
      `9e6df983` with clean logs.
      [December 7 runs](tmp/tasks/dev/waits-check-1207/README.md#first-runs-on-runtime-9e6df983)
      Every sender posts failures to the IHV Slack through `ihv-failure-slack`, which the email
      flag does not stop. A probe must therefore set `SLACK_WEBHOOK_URL` to an empty value in
      `env`. Each saved live object can restore its sender with one apply.
      [Batch runtime](tmp/tasks/dev/runtime-batch-qualify-1204/README.md),
      [move plan, gate results, and saved objects](tmp/tasks/dev/runtime-batch-qualify-1204/move/README.md),
      and
      [December 3 move to `ad305d56`](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md)
  - [x] Put the Splat scene runner under the shared pin. On December 4 the November 26 fixture
        passed on the runner image with the `e445cdde` package. A rejected child Job submission
        kept exit 17 and uploaded the four archive files. The updater now reads
        `splat/k8s/jobs` and counts 38 references, and the template pins `e445cdde`. Scene
        submissions use it from the next run.
        [Probe and change](tmp/tasks/dev/splat-runner-pin-1204/README.md)

- [x] Verify the natural run of the repository sorter template at 09:00 UTC on December 5. The
      December 4 run failed at import, and a manual run passed after the fix below. The
      template reads PostGIS boundaries in `ingestion.sorter.sort_unsorted_media_by_block` and
      exports no KMZ file. On December 3 the pinned sorter image `e4ce7ced` failed a dry run,
      because it predates the November 17 move to `ingestion/sorter`. A dry run on the new
      image `57b7daf2` reused all 99 sets in 43 seconds, and its report matched the live report
      except for timestamps. Three fresh M3M sets got the same blocks as the live report. At
      17:24 UTC the install script applied the template with `57b7daf2` and runtime `ad305d56`.
      A guarded JSON patch then removed the stale `secure-rclone-failure-wrapper` init
      container, and the server diff is empty. If the natural run fails, replace the CronJob
      with the saved object.
      [Dry runs and deployment](tmp/tasks/dev/sorter-template-qualify-1203/README.md) The 09:00
      UTC run on December 5 passed in 78 seconds. It reused all 99 sets and uploaded both
      reports. [Run log](tmp/tasks/dev/sorter-template-qualify-1203/natural-1205/run.log)
  - [x] Keep the failure runtime packages out of the sorter's imports. The 09:00 UTC run on
        December 4 failed with `ModuleNotFoundError: common.io.subprocess_helpers`. The child
        ran from `/scripts` with `/scripts` on `PYTHONPATH`, and the runtime marks `common` as
        a regular package, so Python ignored the image's own `common`. The child now sets
        `PYTHONPATH=/work/repo` and runs `cd /work/repo`. Both live patches applied by 11:21
        UTC, and a manual Job passed at 11:22 UTC with 99 sets.
        [Failure and fix](tmp/tasks/dev/sorter-template-qualify-1203/README.md#first-natural-run-on-the-template-december-4)

- [x] Keep short-deadline CronJobs from failing while a node downloads a new image. On December
      3 three Jobs failed on three nodes. Each first download took 6 to 34 minutes, and no
      check ran. [Bundles and proposal](tmp/tasks/dev/tls-autoscaler-fail-1203/README.md)
  - [x] Set a 600-second deadline for the three TLS CronJobs, live and in the repository.
  - [x] Deploy the PostGIS TLS image `b1629f33` and module path. The repository pinned them on
        November 17, but the live CronJobs ran `ea0e4fd6`. Native copies of both TLS checks
        passed on `b1629f33`. [Copies](tmp/tasks/dev/tls-autoscaler-fail-1203/digest-qualify/)
  - [x] Move the CVAT check to `b1629f33` with its TLS reload sidecar. The user approved the
        CVAT PostgreSQL restart on December 4. Helm revision 41 restarted the source at 07:01
        UTC, and both replicas streamed again at 07:03 UTC. A test keeps the CVAT and PostGIS
        checks on one image. [Record](tmp/tasks/dev/cvat-tls-image-1204/README.md)
  - [x] Move the failure runtime consumers to `ad305d56` in three groups on December 3. First
        downloads took 1 to 4 seconds, and no run failed.
  - [x] At the next runtime pin, watch `ihv-cephfs-free-space-health` (hourly, 300 seconds,
        runs up to 78 seconds) and `map-dagster-run-pod-health` (every 10 minutes, 300 seconds,
        `Replace`) for deadline failures during first downloads. After the move to `9e6df983`
        on December 5, their 3 and 14 runs to 07:20 UTC passed, so neither deadline changes.
        [PurpleAir](tmp/tasks/dev/purpleair-deadline-1203/README.md)
  - [x] Keep the minute alert senders off `k8s-haosu-07` and `k8s-haosu-03`. On December 5 ten
        sender runs failed from 05:20 to 06:40 UTC, and five more from 02:06 UTC. The downloads
        were short, but container creation or the node's image pull queue waited for minutes.
        Consecutive runs landed on the same node, so the critical dead-man and bridge stale
        alerts fired. Both nodes failed in more than one episode. At 07:20 UTC the registry
        exclusions went live on the two dead-man checks, the bridge, and the digest. Review
        them on December 11.
        [Bundles and apply](tmp/tasks/dev/haosu07-deadlines-1204/README.md#december-5-sender-exclusion)

- [x] Retire the rollback paths that keep large ConfigMaps, then delete those maps to finish
      the ConfigMap reduction. On December 2 the user directed a permanent end to rollback
      paths that use large ConfigMaps. Save each object first.
      [Retirement](tmp/tasks/dev/configmap-retire-1202-Hx4pVq7c/README.md) and
      [retained references](tmp/tasks/dev/retained-configmaps-20261130-rlbGZo/README.md)
  - Done on December 2: 14 old public API and TiTiler ReplicaSets with their 13 code maps, 17
    old StatefulSet revisions, and 19 unreferenced superseded code maps. The 32 maps held about
    4 MB.
  - Deleting the held `thingsboard-ts-handoff-916-east` cluster also deleted its 10 GiB claim.
    The operator removes the claim of a deleted cluster.
  - Done on December 4 with the user's approval: the other two handoff clusters, and the 20
    suspended video-splat and ODM metadata Jobs with their 8 maps. Keep the live JupyterHub
    `hub` map and the suspended ODM activation map.
    [Record](tmp/tasks/dev/configmap-retire-1202-Hx4pVq7c/README.md#held-jobs-and-handoff-clusters-done-december-4)

- [x] Move the InfluxDB standby from `rook-south-east` to West storage and West nodes. On
      December 5 the standby stopped from 08:07:51 to about 08:24:50 UTC. It now runs on West
      claim `influxdb-standby-west-data` on a West node. The copy matched every file. The
      public API and the read proxy use the standby again. The typed-row compare from 08:07 to
      09:24 UTC was exact, with 4,954 rows on both sides.
      [Move and compare](tmp/tasks/dev/influx-standby-west-1202-Mf6tRw2d/prep/README.md#one-hour-typed-row-compare)
  - [WAIT] Delete the old claim `influxdb-standby-data` on `rook-ceph-block-south-east`. On
    December 5 the user answered "not yet". Wait: the user's approval of that deletion.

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
  claim. [Inventory](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/README.md) Wait: the
  user's choice of the next database for WAL archiving and its restart window.
  - [WAIT] Delete the drill cluster `ihv-alert-audit-wal-drill-east` and its claims
    `ihv-alert-audit-wal-drill-east-1` and `ihv-alert-audit-wal-drill-east-1-wal` on
    `rook-ceph-block-east`. Wait: the user's approval of each deletion.
  - [x] Move the East mirror `ihv-alert-audit-postgres-east` to the archive image. A failover
        makes it the writer. It ran Alpine PostgreSQL 18.6 and had no archive tools. At 08:57
        UTC it restarted on the West image, was down about 30 seconds, and streams again.
        [East mirror](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md#east-mirror-on-the-archive-image)

### Maintenance

- [WAIT] Daily: run the data-protection Job check with `--log-dir`. Record each new failed or
  late Job in its task, with the saved logs. The check sends no message. The December 6 check
  at 00:25 UTC on December 7 found 5 failed Jobs and no late Job. Two are new: the East writer
  deadline and the Dagster East node failure. Both have their own tasks.
  [Check](tmp/tasks/dev/data-protection-check-1206/README.md) Wait: the December 7 run.

## Deferred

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

- [x] Add Deployment support to `rotate-collector-tokens.py` before the next PurpleAir token
      rotation. The helper now records the PurpleAir replica count, scales the Deployment to 0,
      and waits up to 90 seconds for its Pod to end. After the token checks pass, it restores
      the recorded count. `collector-proof.py` reads the first cycle of the new Pod. Local
      tests qualify the path, but no live rotation has used it.
      [Helper notes](security/operations/credential_containment/README.md#collector-recovery)

- [x] Keep the PurpleAir sync from failing while its node downloads images. At 23:20 UTC on
      December 3 a Pod waited 7 minutes for its node's download queue and failed the 300-second
      deadline. The deadline is now 540 seconds, below the 600-second period, so `Forbid` skips
      no run. The first run on it passed at 00:00 UTC on December 4. A Deployment replaced the
      CronJob at 01:21 UTC on December 4, so image downloads no longer delay each run.
      [Deadline change](tmp/tasks/dev/purpleair-deadline-1203/README.md) and
      [December 2 downloads](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md#batch-1-results-and-slow-image-downloads)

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

- [ ] Move the upstream JupyterHub profiles (Scipy, R, Julia, Tensorflow, Pytorch, Datascience,
      Pyspark, and All Spark) from the `2026-08-17` snapshots to the newest. The profile test
      says to keep them on the current snapshot. On December 7 the newest `cuda13` PyTorch tag
      is `2026-12-07`. Do this after the CVAT stack upgrade in [yolo/TODO.md](yolo/TODO.md),
      because the deploy changes the environment of every user of these profiles. The custom
      SAM3 and Sensor Data profile images also start from `2026-08-17` snapshots
      (`notebooks/images/Dockerfile.sam3-jupyterhub` and `Dockerfile.sensor-jupyterhub`). Move
      them in the same deploy.
