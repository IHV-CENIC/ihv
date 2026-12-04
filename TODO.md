# IHV - TODO Tasklist

Status markers: `[ ]` unstarted, `[/]` in progress, `[WAIT]` waiting (its `Wait:` sentence
names the trigger), `[SKIP]` blocked (its `Blocker:` sentence names the blocker), and `[x]`
done.

## Pending

### Urgent

- [WAIT] Send critical alerts at once and other alerts in a digest every 4 hours. The user
  chose this on December 4. Alert-pipeline, service-risk, and late-backup alerts
  (`severity: critical`) keep immediate failing and recovery messages. All warnings go into a
  digest at 03:00, 07:00, 11:00, 15:00, 19:00, and 23:00 Pacific. The bridge must clear stored
  warning state without a burst of recovery messages. The digest covers the time since the last
  digest, up to 24 hours, and sends nothing when no warning fired. The code needs a new
  `ihv-failure-runtime` image, so deploy it with the next runtime pin. In the 24 hours to 02:22
  UTC on December 4, our rules had 61 warning windows and 23 critical windows.
  [Alert windows](tmp/tasks/dev/health-review-1204/README.md) Wait: the December 5 gate checks
  of runtime `ad305d56` (02:00 to 09:00 UTC), then the batch move to `9e6df983`.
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
  - [WAIT] Deploy the Slack retry, the first-window fix, the history module, and the two split
    modules. Runtime `9e6df983`, built from `f50c8653`, passed the quiet digest probe and both
    wrapper probes on December 4. Pin it with the batch move of the other consumers after the
    December 5 checks, so that each consumer changes its image once.
    [Qualification](tmp/tasks/dev/runtime-batch-qualify-1204/README.md) Wait: the batch move to
    `9e6df983` after the December 5 gate checks.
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
  receipt passes an independent destination-only readback. Wait: the early copy ends at its
  23:24 UTC deadline on December 4. Then patch the East CronJob image before its 10:13 UTC run
  on December 5. The first receipt needs about three daily runs.
  - [WAIT] Verify the early East copy `ihv-data-mirror-east-early-1204`. It starts from the
    CronJob template when the December 4 West refresh ends, about 7 hours before the 10:13 UTC
    schedule. Its affinity also excludes `ucm-fiona01` and `k8s-chase-ci-07`. The CronJob stays
    suspended while the copy and its reader run, because a manual Job does not count for
    `concurrencyPolicy: Forbid`. The observer removes the suspension after both end. Check the
    Job within the 20-hour limit, its receipt on the East claim, and an independent
    destination-only readback. If the observer stops early, remove the suspension by hand after
    the writer ends. [Early copy](tmp/tasks/dev/east-early-copy-1204/) At 14:40 UTC on December
    4, the third attempt `ihv-data-mirror-east-early-1204c` read the source at 133.6 MB/s. Its
    source checksums end at about 22:10 UTC. It then needs a second full read of the East
    claim, about 18.8 hours, so it fails at its 23:24 UTC deadline. The sequential worker needs
    about 38 hours per run. On December 4 the user chose proof reuse over a longer deadline, so
    this copy ends at its deadline and keeps its copied files. Record its end.
    [Rate and projection](tmp/tasks/dev/east-early-copy-1204/README.md) The December 2 copy
    failed when its node went `NotReady` at 14:43 UTC. On December 3 node remediation evicted
    the copy after 32 seconds. [Eviction](tmp/tasks/dev/east-mirror-eviction-1203/README.md) An
    observer saves the Job, Pods, and logs at completion, then starts the reader with the
    producer image. A follow-up script then records peak memory, CPU, and the stage timeline
    for the six measurement subtasks.
    [Measurements](tmp/tasks/dev/east-natural-copy-1204-pNyEqWRX/measurements/README.md),
    [December 4 observer](tmp/tasks/dev/east-natural-copy-1204-pNyEqWRX/README.md),
    [December 2 failure](tmp/tasks/dev/east-natural-copy-1202-bqdoeLhQ/README.md), and
    [readback and activation checks](tmp/tasks/dev/east-readback-budget-2256-TVncWT/README.md).
    Wait: the copy ends at its 23:24 UTC deadline on December 4. Then record its end.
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
    Wait: a full East run that publishes a receipt, about December 7.
  - [x] Reuse each verified file proof in later mirror runs. Each run started with no proofs,
        so it read all 8.9 TB on the West source and then on the East claim, about 38 hours.
        [Rate and projection](tmp/tasks/dev/east-early-copy-1204/README.md)
  - [WAIT] Pin the `s3-mirror` image that reuses proofs on the East CronJob. CI job 203852
    published `ihv-s3-mirror@sha256:09bf1032…` for `7f5fbb81`, and its smoke Job passed. The
    East writer and reader manifests pin it. Next: after the December 4 copy ends at its 23:24
    UTC deadline and its observer removes the suspension, patch only the live CronJob image.
    Then take new pins and start the observer before the natural run at 10:13 UTC on
    December 5. [Plan](tmp/tasks/dev/east-natural-copy-1205/README.md) Expect about 7 batches
    of 512 GiB in each 20-hour run, so the first receipt needs about three runs. Record peak
    memory against the 2 GiB limit, the time to the `reused-proofs` stage, and the two source
    inventories in each batch. Then size the writer CPU from that run. The December 4 early
    copy used 0.18 cores on average, 0.25 at p95, and 0.64 at peak of its 2-CPU request, so
    `IHVPodCPUUnderutilized` fired. The store load checks each stored destination file. Check
    that the second run after a receipt reads only changed files and that the independent
    reader passes. Wait: the early copy ends at 23:24 UTC on December 4, and its observer
    removes the suspension at about 23:40 UTC.
  - [WAIT] Qualify the published destination-only memory reduction at the existing limit.
    Verify receipt and file checksums with no source access.
    [Readback memory checks](tmp/tasks/dev/priority-waits-0031-20261127-1PG4e3/README.md) Wait:
    the first full East receipt and its independent readback, about December 7.
  - [WAIT] Qualify the published readback metadata change from GitLab job 200062 on the full
    dataset. Verify the destination receipt without source access and record peak memory. The
    natural East reader now uses `09bf1032`, which is built from later code with this change.
    [Published image and smoke checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md)
    Wait: the first full East receipt and its independent readback, about December 7.

- [x] Keep the alert-audit backups passing through transient Central S3 responses. From 17:57
      UTC on December 3 the backups run image `32e6285f`. Its Central retry hook repeats a
      verified read or a create-only PUT after HTTP 503, with waits of 2 to 16 seconds. In the
      day to 19:25 UTC on December 3, East passed 24 of 24 runs, West 23 of 24, and Central 22
      of 24. Both Central runs on the new image waited through HTTP 503 and passed.
      [Day review, retry change, and first runs](tmp/tasks/dev/alert-audit-day-1203/README.md)

- [WAIT] Verify approved model and image-list bindings for future full-cohort CASPAR runs. The
  retained models qualify as partial diagnostics. Verify each approved list against the
  registered images before submitting a new Job. Keep the alternate temporal candidate on its
  separate claim.
  [Source lineage](tmp/tasks/dev/caspar-source-lineage-20261130-ndfNIq3b/README.md) and
  [alternate image bindings](tmp/tasks/dev/caspar-frozen-list-0359-20261130-0rGVNzFg/README.md).
  Wait: the user's original approval source or a new approval list.
  - The four superseded Jobs and their two code ConfigMaps were removed on December 2.
    [Cleanup record](tmp/tasks/dev/caspar-job-retire-20261202/README.md) and
    [original Job identities](tmp/tasks/dev/caspar-queue-reconcile-20261129-zvQ5Q7Eb/verified.json).
  - A wider search on December 3 found no approval list on the claim. Every file that covers
    the registered images is a reconstruction output. A new Job needs the original approval
    source or a new approval.
    [Wider search](tmp/tasks/dev/caspar-list-search-1203-u8ylut/README.md)

### Priority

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
  that stays idle for one hour. At 17:20 UTC on December 4 no user server ran, and the culler
  polled every 10 minutes with HTTP 200.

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
  streaming on its original claims. At 12:50 UTC on December 4, 21 of 1,024 placement groups
  were still degraded, down from 211 on November 29 and 25 at 16:36 UTC on December 3. Recovery
  needs about four more days at this rate. Recheck once a day.
  [Memory and pool preflight](tmp/tasks/dev/thingsboard-west-recovery-1948-20261129/README.md)
  Wait: the West RBD pool recovery, about four more days. Recheck daily, next at about 12:50
  UTC on December 5.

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
    node went not Ready. [Failures](tmp/tasks/dev/haosu07-deadlines-1204/README.md) Wait:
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
    12 alerts. [Replica check](tmp/tasks/dev/prom-replica-check-1202-gAsQqn7b/README.md)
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
  `SIGTERM` to its command and uploads the log when the command ends. The East writer and
  reader stay unwrapped by design. The round launcher rejects a writer Job with init
  containers, and the reader must have no env or credentials. Wrapping either needs a guard
  change and the user's decision: allow only the failure-archive init container with no claim
  mount, or bake the wrapper into the mirror image at its next build. Until then, the sweeper
  keeps exit-code failures and the observer saves running log tails.
  [Guard conflict](tmp/tasks/dev/east-mirror-eviction-1203/README.md#wrapper-guard-conflict)
  Seed copies run from the mirror CronJobs, so the same decision covers the seeds. The 11
  one-off manifests start no live run. Wrap one only when a task starts it again. Their S3 Jobs
  already use the same `s3-credentials` Secret.
  [CVAT wrapper](tmp/tasks/dev/cvat-east-wrapper-1202-vpWZKDlv/README.md),
  [inventory](tmp/tasks/dev/data-protection-wrap-1202-Qz5mHt2k/README.md),
  [exit-code probe](tmp/tasks/dev/failed-job-sweeper-1202-Zp6teAtR/README.md#verification), and
  [deadline bundles](tmp/tasks/dev/tls-autoscaler-fail-1203/README.md) Wait: the batch move to
  `9e6df983` after the December 5 gate checks.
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
    [Python wrapper](tmp/tasks/dev/python-wrapper-term-1203/README.md) Wait: the batch move to
    `9e6df983` after the December 5 gate checks.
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

- [WAIT] Keep one `ihv-failure-runtime` pin for the failure-logging wrapper. On December 4 the
  repository references moved to `e445cdde` for the alert digest, and tests require that
  digest. The Splat runner made 38 references. Live, the alert bridge, the digest, and both
  dead-man checks run it. [Qualification](tmp/tasks/dev/alert-digest-qualify-1204/README.md)
  Every other live consumer and both MCP restart senders still run `ad305d56`. After the
  December 5 natural checks of `ad305d56` below, pin all 38 references to the qualified runtime
  `9e6df983` and move every live consumer to it in batches.
  [Batch runtime](tmp/tasks/dev/runtime-batch-qualify-1204/README.md) At 12:48 UTC on December
  4, server diffs of all 34 live consumers showed no drift apart from the runtime.
  [Move plan, groups, and baseline](tmp/tasks/dev/runtime-batch-qualify-1204/move/README.md) On
  December 3 every live consumer moved to `ad305d56`. The last eight senders moved at 16:43 UTC
  on December 3, and the sorter moved with its template at 17:24 UTC. Before that, a quiet
  import probe passed, and each server diff showed only the runtime, package paths, env order,
  and one image digest pin. Both dead-man checks, the Dagster Pod health check, and the CephFS
  free-space check passed on `ad305d56` by 17:01 UTC. Every sender posts failures to the IHV
  Slack through `ihv-failure-slack`, which the email flag does not stop. A probe must therefore
  set `SLACK_WEBHOOK_URL` to an empty value in `env`. This move came before the December 4
  natural runs that were to gate it, because every sender path had passed a probe on
  `ad305d56`. A runtime fault would therefore reach every sender at once. Each saved live
  object can restore its sender with one apply. On December 4 the natural runs on `ad305d56`
  passed: `ihv-s3-to-cephfs-nightly` and `jhub-proxy-restart` at 02:00 UTC, the three CVAT
  backend backups from 06:07 UTC, and `cvat-coordinated-backup-east` at 06:47 UTC. The sorter
  failed at import for a reason apart from the runtime, and its fix is in the sorter item
  below. Next, verify the other restart senders on December 5. The new
  `ihv-purpleair-sync-restart` first runs at 03:17 UTC on December 5.
  [Remaining senders and saved live objects](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md#remaining-senders-on-ad305d56),
  [Bash restart move](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md#bash-restart-senders-on-ad305d56),
  and
  [wrapper probes](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md#python-wrapper-sender-on-ad305d56)
  Wait: the December 5 gate checks from 02:00 to 09:00 UTC. A watcher saves each gate Job and
  its logs. [Gate watcher](tmp/tasks/dev/runtime-batch-qualify-1204/move/README.md#gates)
  - [x] Put the Splat scene runner under the shared pin. On December 4 the November 26 fixture
        passed on the runner image with the `e445cdde` package. A rejected child Job submission
        kept exit 17 and uploaded the four archive files. The updater now reads
        `splat/k8s/jobs` and counts 38 references, and the template pins `e445cdde`. Scene
        submissions use it from the next run.
        [Probe and change](tmp/tasks/dev/splat-runner-pin-1204/README.md)

- [WAIT] Verify the natural run of the repository sorter template at 09:00 UTC on December 5.
  The December 4 run failed at import, and a manual run passed after the fix below. The
  template reads PostGIS boundaries in `ingestion.sorter.sort_unsorted_media_by_block` and
  exports no KMZ file. On December 3 the pinned sorter image `e4ce7ced` failed a dry run,
  because it predates the November 17 move to `ingestion/sorter`. A dry run on the new image
  `57b7daf2` reused all 99 sets in 43 seconds, and its report matched the live report except
  for timestamps. Three fresh M3M sets got the same blocks as the live report. At 17:24 UTC the
  install script applied the template with `57b7daf2` and runtime `ad305d56`. A guarded JSON
  patch then removed the stale `secure-rclone-failure-wrapper` init container, and the server
  diff is empty. If the natural run fails, replace the CronJob with the saved object.
  [Dry runs and deployment](tmp/tasks/dev/sorter-template-qualify-1203/README.md) Wait: the
  09:00 UTC run on December 5. The gate watcher saves its Job and logs.
  - [x] Keep the failure runtime packages out of the sorter's imports. The 09:00 UTC run on
        December 4 failed with `ModuleNotFoundError: common.io.subprocess_helpers`. The child
        ran from `/scripts` with `/scripts` on `PYTHONPATH`, and the runtime marks `common` as
        a regular package, so Python ignored the image's own `common`. The child now sets
        `PYTHONPATH=/work/repo` and runs `cd /work/repo`. Both live patches applied by 11:21
        UTC, and a manual Job passed at 11:22 UTC with 99 sets.
        [Failure and fix](tmp/tasks/dev/sorter-template-qualify-1203/README.md#first-natural-run-on-the-template-december-4)

- [WAIT] Keep short-deadline CronJobs from failing while a node downloads a new image. On
  December 3 three Jobs failed on three nodes. Each first download took 6 to 34 minutes, and no
  check ran. [Bundles and proposal](tmp/tasks/dev/tls-autoscaler-fail-1203/README.md) Wait: the
  batch move to `9e6df983`, which is the next runtime pin.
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
  - [WAIT] At the next runtime pin, watch `ihv-cephfs-free-space-health` (hourly, 300 seconds,
    runs up to 78 seconds) and `map-dagster-run-pod-health` (every 10 minutes, 300 seconds,
    `Replace`) for deadline failures during first downloads. Neither has one in its Job history
    on December 4. Raise a deadline below the period only after such a failure, as for
    PurpleAir. [PurpleAir](tmp/tasks/dev/purpleair-deadline-1203/README.md) Wait: the batch
    move to `9e6df983`.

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

- [WAIT] Move the InfluxDB standby from `rook-south-east` to West storage and West nodes. On
  December 2 the user set a West-first rule. Persistent services run in West on West storage.
  Other pools keep scheduled storage mirrors, and a Pod starts there only to fail over. The
  standby serves the anonymous public API and the read proxy, so it stays a running service.
  Its data used 734 MB on December 2. A standby write timeout failed the InfluxDB watchdog at
  01:37 UTC on December 3. The standby was also out from 06:44 to 07:08 UTC on December 3,
  while its node `nrp-c16.nysernet.org` restarted.
  [Watchdog bundle](tmp/tasks/dev/ntb-bundles-1203/README.md) and
  [observer end](tmp/tasks/dev/influx-observer-rearm-1202-dyWesmFy/README.md#window-end-on-december-3)
  Plan: create a West claim, stop the standby for a few minutes, copy the data directory, and
  start it on a West node with the new claim. The primary queues replication writes during the
  stop, and the read proxy fails over to the primary. Then compare typed rows. Ask the user for
  a time first, because the public API pauses. Keep the south-east claim until the user
  approves its deletion. [Move plan](tmp/tasks/dev/influx-standby-west-1202-Mf6tRw2d/README.md)
  and [typed rows](tmp/tasks/dev/influx-typed-rows-1202-Wq4nT8sz/README.md) On December 4 the
  claim, the copy Job, and the new patch file passed server dry runs, and a test Pod passed the
  copy script. The stop takes about 10 minutes, from :10 to :35 of one hour.
  [Prepared files and runbook](tmp/tasks/dev/influx-standby-west-1202-Mf6tRw2d/prep/README.md)
  Wait: the user's choice of a time for the 10-minute stop.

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
  and a drill cluster passed server dry runs. The user must approve the trial and choose
  in-tree archiving or the plugin.
  [Trial preparation](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md)
  Six Pods read West claims from nodes outside West. The CVAT and JupyterHub deploys at 02:17
  UTC on December 3 moved five of them to West nodes: two CVAT workers, ClickHouse, kvrocks,
  and the hub.
  [Deploys](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/deploy-1203/README.md) At 03:58
  UTC the WebDAV server moved to `k8s-u200-00.calit2.optiputer.net` in West. Its West
  preference comes from commit `c63ce276`, and it answered HTTP 200. All six Pods now run in
  West. [WebDAV move](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/webdav-apply/apply.log)
  The Pacific replica memory task ends when that replica retires. Delete no claim or database
  resource without the user's approval for that object, because an operator can delete its
  claim. [Inventory](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/README.md) Wait: the
  user's approval of the WAL trial, and the choice of in-tree archiving or the plugin.

### Maintenance

- [ ] Daily: run the data-protection Job check with `--log-dir`. Record each new failed or late
      Job in its task, with the saved logs. The check sends no message.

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
  Wait: another Central read timeout failure.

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
