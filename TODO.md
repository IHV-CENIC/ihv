# IHV - TODO Tasklist

## Pending

### Urgent

- [/] Finish the remaining November 18 recovery checks for shared Prometheus and East
  shared-media readback. Preserve real failures, notification state, failed evidence, stored
  versions, and storage holds.
  [Delivery audit](tmp/tasks/dev/bridge-posthold-audit-20261130-F7amwXtG/README.md)
  - [/] Verify the first natural run of the CPU-first reference coordinator at 12:00 UTC on
    December 3. At 18:05 UTC on December 2 the GPU writer CronJob began to create suspended
    Jobs with `concurrencyPolicy: Replace`, and the coordinator resumed with no late run. The
    IHV stale-run alert now watches the coordinator. An observer saves both Jobs, their Pods,
    and their logs. Keep one GPU writer for changed inputs.
    [Cutover and observer](tmp/tasks/dev/reference-cutover-1202-Q7mRfX2c/README.md),
    [qualification](tmp/tasks/dev/reference-coordinator-qualify-1202-kQnqejJV/README.md), and
    [coordinator design](tmp/tasks/dev/reference-coordinator-gate-0730-20261202-RLZzgrEC/README.md).

- [x] Verify the East Dagster backup and survey journal from the December 2 04:13 UTC writer.
      The writer succeeded at 12:29 UTC. The East-only reader and the journal parse verified
      the same receipt, schema version 1, and 57 product records, with zero writes.
      [Observers and earlier runs](tmp/tasks/dev/east-dagster-native-1202-uSuatgED/README.md)
      and [parse result](tmp/tasks/dev/east-journal-1202-0615-xCmc0ZoF/verified.json)

- [/] Create and verify daily East and Pacific mirrors of West ihv-data. Keep the West refresh
  and its writers active. Reuse the existing Pacific claim and paths. Retain replaced files and
  disable destination deletions. Keep each regional schedule suspended until its full receipt
  passes an independent destination-only readback.
  - Verify the natural East copy at 10:13 UTC on December 3. Check its Job within the 20-hour
    limit, its receipt on the East claim, and an independent destination-only readback. The
    December 2 copy failed when its node went `NotReady` at 14:43 UTC. An observer saves the
    Job, Pods, and logs at completion, then starts the reader with the producer image. A
    follow-up script then records peak memory, CPU, and the stage timeline for the six
    measurement subtasks.
    [Measurements](tmp/tasks/dev/east-natural-copy-1203-lDeZiPpt/measurements/README.md),
    [December 3 observer](tmp/tasks/dev/east-natural-copy-1203-lDeZiPpt/README.md),
    [December 2 failure](tmp/tasks/dev/east-natural-copy-1202-bqdoeLhQ/README.md), and
    [readback and activation checks](tmp/tasks/dev/east-readback-budget-2256-TVncWT/README.md).
  - The Pacific retry ended at its 72-hour deadline at 01:40 UTC on December 2, and its Pod is
    gone. Namespace access cannot clear the Pacific Ceph delays. At 23:38 UTC on December 2,
    Pacific Ceph still reported slow metadata I/O and five incomplete placement groups, as it
    has since at least November 30. Only a platform repair can clear incomplete groups. Recheck
    its health checks daily. After they clear, verify that the destination lock is free before
    any new writer starts. Run the next retry on the original claims with one CPU and 2 GiB.
    [Retry end and health](tmp/tasks/dev/pacific-retry-end-1202-jHLagzzP/README.md),
    [client trace](tmp/tasks/dev/pacific-client-trace-0354-20261130-CxjiJWFQ/README.md), and
    [lock and admission checks](tmp/tasks/dev/pacific-cross-node-lock-20261130-DTwlnlP4/README.md).
  - Qualify sustained throughput on both claims, relay storage, and exact reconciliation within
    the 20-hour daily limit. Verify an immutable source view or reconcile paths that change
    under the writer lock. Namespace access cannot create VolumeSnapshots.
    [Throughput check](tmp/tasks/dev/regional-paired-check-20261125-UZh8a3/README.md) and
    [source reconciliation](tmp/tasks/dev/mirror-source-reconcile-20261125-hRfjcH/README.md).
  - [/] Measure the published bounded East writer metadata checks during a full native proof
    merge. Preserve proof order and atomic output. Verify independent readback.
    [Writer validation](tmp/tasks/dev/priority-waits-0146-20261127-bR8LiJ/README.md)
  - [/] Qualify releasing reader reservations after each checksum report on production data.
    Bind each relay to the exact writer UID and its remaining time budget. Verify full
    readback.
    [Scheduled launcher check](tmp/tasks/dev/mirror-scheduled-1128-y7AsdxG9/README.md)
  - [/] Qualify bounded directory reads on the full East destination. Preserve path checks,
    writer ownership, and full validation before transfer. Verify independent readback before
    changing the schedule.
    [Destination worker](tmp/tasks/dev/east-destination-implementation-U5m8xy1E/README.md)
  - [/] Qualify the published destination-only memory reduction at the existing limit. Verify
    receipt and file checksums with no source access.
    [Readback memory checks](tmp/tasks/dev/priority-waits-0031-20261127-1PG4e3/README.md)
  - [/] Qualify the published readback metadata change from GitLab job 200062 on the full
    dataset. Verify the destination receipt without source access and record peak memory. Keep
    the active readback on its pinned digest. The natural East reader uses this image.
    [Published image and smoke checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md)
  - [/] Measure the published bounded East reader metadata scan on a full East run. Preserve
    both fingerprint checks and sorted checksum proofs. Verify independent readback.
    [Reader validation](tmp/tasks/dev/east-metadata-rate-1236-20261126-KKsXk1/README.md)

- [/] Keep the alert-audit backups passing through transient Central S3 responses. The gateway
  request logs that would trace the November 26 HTTP 302 redirects are out of reach, and the
  client already retries those redirects. The privacy check now retries HTTP 503 Slow Down up
  to three times. Pipeline 95658 rebuilt the backup image from `243a165c`, and all three
  regional CronJobs have used it since 17:58 UTC on December 2. A Central run then failed on
  `gdc-mren-dtn.scidmz.northwestern.edu` when a DNS lookup returned a temporary failure, the
  second DNS failure on that node, so the node joined the `monitoring` exclusion profile. The
  19:21 UTC Central run passed on another node. Since 19:25 UTC the backups run under the
  failure-logging wrapper. Every run to 22:31 UTC passed except the 21:11 UTC West run, which
  failed while registry downloads were slow. Next, review a full day of runs with the
  data-protection check on December 3. Preserve private versions and placement exclusions.
  [Image pin and first runs](tmp/tasks/dev/alert-audit-rebuild-1202-Rb5kQ2xN/README.md),
  [redirect evidence](tmp/tasks/dev/central-route-1950-20261126-aEyc9h/README.md), and
  [latest restore control](tmp/tasks/dev/central-audit-0521-20261130-Vgd9CxPD/README.md).
  - Three Central runs failed on December 1 without a redirect. Two had S3 HTTP 503 responses
    during the privacy check on different nodes, and one had a DNS lookup failure.
    [Saved logs](tmp/tasks/dev/central-redirect-1201-dQbpuJDP/README.md)

- [/] Recover separate approved model and image-list bindings for all four held CASPAR Jobs.
  The retained models qualify only as partial diagnostics. Verify each approved list against
  the registered images before rendering a replacement. Keep the alternate temporal candidate
  on its separate claim.
  [Source lineage](tmp/tasks/dev/caspar-source-lineage-20261130-ndfNIq3b/README.md) and
  [alternate image bindings](tmp/tasks/dev/caspar-frozen-list-0359-20261130-0rGVNzFg/README.md).
  - Keep the four original Jobs suspended. Preserve their claims and referenced ConfigMaps. Use
    distinct replacement Jobs after exact input bindings pass.
  - A wider search on December 3 found no approval list on the claim. Every file that covers
    the registered images is a reconstruction output. A replacement Job needs the original
    approval source or a new approval. Wait for the user's decision to keep or delete the four
    held Jobs. [Wider search](tmp/tasks/dev/caspar-list-search-1203-u8ylut/README.md)
    [Held Job identities](tmp/tasks/dev/caspar-queue-reconcile-20261129-zvQ5Q7Eb/verified.json)

- [x] Reduce Qdrant requests at the December 1 02:00 UTC coordinated restart. The live template
      is staged at 800m CPU and 1,280 MiB. Preserve the original claim, verify both services,
      and restore the original update strategy after the replacement passes.
      [Restart observer](tmp/tasks/dev/resource-audit-2037-20261129-rPnoDkYx/README.md) and
      [snapshot and vector checks](tmp/tasks/dev/qdrant-east-budget-2056-20261129-nmvCWUUT/README.md).

### Priority

- [x] Normalize file modes in native image build contexts. MCP commit `5c1b5a2` exports `0644`
      and `0755` modes, so clones made with umask `0000` and `022` give the same plan. The
      published IHV images have no world-writable files. The CPU image rebuild is part of the
      reference coordinator subtask.
      [File modes](tmp/tasks/dev/reference-cpu-qualify-0550-20261202-FPPLAsni/README.md#file-mode-fix)

- [x] Restore the repository Prettier check. The rewrap changed only whitespace in the five
      Markdown files that failed at `36ff81bf`. No open branch or worktree had pending content
      edits to them. `npm run format:check` now passes.
      [Format check](tmp/tasks/dev/prettier-debt-0615-20261202-a8oRt1z5/format-check.txt)

- [/] Reduce the West ThingsBoard recovery copy to 8 GiB after its RBD pool recovers. Recheck
  storage and replication before changing requests and limits. Keep the current copy streaming
  on its original claims. At 23:33 UTC on December 2, 30 of 1,024 placement groups were still
  degraded, down from 211 on November 29.
  [Memory and pool preflight](tmp/tasks/dev/thingsboard-west-recovery-1948-20261129/README.md)

- [/] Qualify 8 GiB for the ThingsBoard Pacific PostgreSQL replica at its next coordinated
  restart. Verify the owning Pod, original claims, and WAL catch-up. Keep the West production
  Cluster at 16 GiB per instance.
  [Memory and replication preflight](tmp/tasks/dev/cnpg-memory-0346-20261130-4sENpzR5/README.md)

- [x] Point the legacy `mqtt.nrp-nautilus.io` route to the project MQTT deployment. The
      `thingsboard-mqtt-ingress` backend changed on December 2 from the removed
      `tb-mqtt-transport` Service to `thingsboard-native-mqtt`, and both transport Pods
      received the HTTPS probe. The shared ingress carries only HTTP and HTTPS, so MQTT devices
      must use port 1883 on `thingsboard.nrp-nautilus.io`.
      [Repoint](tmp/tasks/dev/mqtt-ingress-repoint-1202-Tq8wLm3v/README.md) and
      [client inventory](tmp/tasks/dev/legacy-mqtt-inventory-2020-20261129-E10e7Ubk/README.md)

- [/] Review overdue node exclusions against their original workloads. Use standalone Jobs for
  diagnostics. Keep each hold until its workload passes. Track exact CronJob ownership when
  qualifying natural runs.
  [Reviewer and ownership audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md#cronjob-ownership)
  - Probe the 25 remaining overdue exclusion records whose nodes were Ready with no problem
    condition on December 2. The review retained 23 other records that still showed their
    fault, with a December 9 review. The weekly review job fails until the probes are recorded.
    The GPU allocation probes for `k8s-haosu-09` and `ry-gpu-08` passed 3 of 3 rounds, and
    their `video-splat-gpu` holds are removed. Dagster-launched Splat Jobs keep the holds until
    the next Dagster image deployment. On December 3, pinned CVAT autoscaler probes passed on
    five nodes, which left the `cvat-autoscaler` profile. On `pas.minn`, `pas.hart2`, and
    `gpn-fiona-mizzou-7` the probes again stalled on image downloads, so those holds stay.
    [Review](tmp/tasks/dev/node-review-1202-Kp3sWq8z/README.md) and
    [autoscaler probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/autoscaler-probes-m2c20y/README.md)
  - Apply the December 2 `gdc-mren-dtn.scidmz.northwestern.edu` exclusion to the five CNPG
    Cluster consumers at their next coordinated restart, because an affinity change restarts
    their instances. Five other consumers, including `map/k8s/postgis-pgstac.yaml`, already
    differ from live in other fields. Review that drift before applying them.
  - Keep the Chase CI 01, Haosu-21, and Haosu-22 GPU holds while taints or GPU capacity block
    the original workload checks. At 23:40 UTC on December 2, all three still had the
    `nautilus.io/issue` taint.
    [GPU rule review](tmp/tasks/dev/node-review-1013-20261126-3yAIqN/README.md)
  - Qualify delivery, capture, and active CVAT import on Cisco1.
    [Bridge read](tmp/tasks/dev/cisco1-bridge-read-20261125-LHNtTT/README.md)
  - Qualify production delivery and capture on `bak-hpc1.csub.edu`. Review on December 4.
    [CSU retry fixture](tmp/tasks/dev/csub-retry-nPJEGi/README.md)
  - Qualify scheduled backend backup and coordinated cloud capture on Fullerton GPU 06.
    Namespace access cannot trace the link that drops full-size TLS segments. Keep the hold.
    Repeat the paired TLS Jobs monthly, and clear the hold only after the default attempts
    pass.
    [Paired TLS checks](tmp/tasks/dev/fullerton-cvat-recheck-2025-20261129-plcywMdN/README.md)
  - Qualify the original monitoring workflows on USD before clearing the separate hold.
    [Backup heartbeat check](tmp/tasks/dev/usd-backup-deadman-0402-20261130-5wFso7Dt/README.md)
  - [x] Read back the December 1 02:30 UTC ThingsBoard dump with the separate read-only reader.
        The stored checksum matched all 606,580,785 bytes, and `pg_restore` read the full
        stream with 1,604 entries.
        [Dump readback](tmp/tasks/dev/thingsboard-dump-readback-1201-OeXXWEve/README.md)
  - [x] Verify the November 30 16:00 UTC natural node review. Match the exact scheduled Job,
        reviewer log, and last success timestamp to the live registry.
        [Observer checks](tmp/tasks/dev/shore-c5930-placement-20261130-trDitJhp/weekly/qualified.json)

- [x] Diagnose the recurring InfluxDB standby writer timeouts. Stalled writes on the standby
      RBD image in `rook-south-east` cause them. On December 2, both timeout bursts, 42
      timeouts in all, matched those stalls, and the writer stacks waited in WAL writes. The
      standby held the same typed rows as the primary in both windows, so no write was lost.
      Namespace access cannot read the image's acting placement groups or OSD logs.
      [Image identity](tmp/tasks/dev/influx-rbd-binding-0643-20261129-24lmA7mr/README.md),
      [December 2 correlation](tmp/tasks/dev/influx-observer-rearm-1202-dyWesmFy/README.md#correlation-on-december-2),
      and [typed rows](tmp/tasks/dev/influx-typed-rows-1202-Wq4nT8sz/README.md).

- [/] Qualify consistent alert state across both public Prometheus replicas. Compare each named
  replica with the public endpoint. Keep the bridge's union by alert identity and require
  readable rule state from both replicas before recovery. Preserve routing and notification
  state.
  - Namespace access cannot read the public routing, proxy, or kubelet records, or repair
    kube-state-metrics. The bridge reads both named replicas and keeps an alert that either one
    reports, so a lagging replica cannot hide an alert. Keep that union and record each replica
    mismatch that a later check finds. At 23:44 UTC on December 2, all three sources reported
    the same 18 IHV alerts.
    [Replica check](tmp/tasks/dev/prom-replica-check-1202-gAsQqn7b/README.md)
    [Proxy deployment and failure windows](k8s/monitoring/incidents/2026-11-26-kube-state-metrics-proxy-oom.md)
    and
    [public routing check](tmp/tasks/dev/central-prometheus-dedup-20261125-8NseRU/README.md).
  - Verify pending memory timers through exporter recovery. The guard requires fresh memory
    samples for every expected container under the same Pod UID.
    [Full-rule replay](tmp/tasks/dev/memory-rule-replay-2256-20261126-Yy69Xc/README.md)

- [/] Wrap the data-protection Jobs with the existing failure-logging wrapper. Use
  `SEND_FAILURE_ALERTS=0` and `PERSIST_COMMAND_LOGS_ONLY=1`, as `cvat-postgres-tls-health`
  does. The wrapper saves each failed command's log to S3 before Kubernetes removes the Pod,
  and it sends no message. The three CVAT backups and the three alert-audit backups now use it,
  and wrapped runs passed. The failed-Job sweeper now saves each failed Job's Pods, last 2,000
  log lines, and events within five minutes. Next, read the sweeper bundle of the next failed
  readback or report Job. Wrap the 11 readback and report Job manifests only if that bundle
  lacks the failing command's output. Their S3 Jobs already use the same `s3-credentials`
  Secret. Seed copies run from the mirror CronJobs, so wrapping them covers the seeds. Change
  the East mirror CronJob and East reader only after the natural-copy observer finishes.
  [CVAT wrapper](tmp/tasks/dev/cvat-east-wrapper-1202-vpWZKDlv/README.md) and
  [inventory](tmp/tasks/dev/data-protection-wrap-1202-Qz5mHt2k/README.md)

- [x] Alert through the IHV bridge when a standalone data-protection Job fails.
      `IHVDataProtectionJobFailed` matches failed readback, `regional-s3-report-*`, and
      `ihv-*-seed-*` Jobs that no CronJob owns. At rollout the bridge reported the three known
      failed seed Jobs by email and through the `ihv-failure-slack` webhook, with no failure
      bundle. [Alert checks](tmp/tasks/dev/data-protection-alert-1202-Hk3vT9pW/README.md)

- [x] Confirm with the user who reads the Slack channel behind the `ihv-failure-slack` webhook.
      On December 2 the user confirmed that the webhook posts to a dedicated IHV Slack and that
      these posts are acceptable. The bridge posts every IHV alert transition there and sends
      it by email.

- [x] Archive every failed Job in `ihv-cenic` with its Pods, logs, and events within five
      minutes. The `ihv-failed-job-archive` CronJob runs every five minutes with a read-only
      Role. Its first run archived the 20 failures of the last day. A probe whose image could
      not download kept its Pod events after Kubernetes deleted the Pod.
      [Rollout and checks](tmp/tasks/dev/failed-job-sweeper-1202-Zp6teAtR/README.md)

- [/] Keep one `ihv-failure-runtime` pin for the failure-logging wrapper. Consumers that send
  failure alerts stay on the runtimes qualified for alert delivery. Every consumer that sets
  `SEND_FAILURE_ALERTS=0` now uses `9557499a`, and a test requires that. TLS health, the CVAT
  import autoscaler, PurpleAir, and the three alert-audit backups passed on it. Next, check the
  CVAT backend backups at 06:07, 06:17, and 06:27 UTC on December 3. Then move all consumers to
  the runtime build that adds the failed-Job sweeper, and qualify that build for the senders.
  [Pin rollout](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md)

- [ ] Diagnose the December 2 CVAT East backend backup failure. The 06:27 UTC run reached its
      retry limit at 06:42 UTC, and its Pod was gone 1.5 hours later. A wrapped rerun passed at
      09:04 UTC. A later failure keeps its log in `s3://ihv-cenic/_logs/`. Check the December 3
      06:27 UTC run with the data-protection check.
      [First check](tmp/tasks/dev/data-protection-check-1202-iBXjDIuJ/README.md) and
      [wrapped rerun](tmp/tasks/dev/cvat-east-wrapper-1202-vpWZKDlv/README.md)

- [x] Find failed standalone data-protection Jobs without messages. The read-only
      `storage.diagnostics.data_protection_jobs` check reports failed and late Jobs and saves
      their log tails. The first run found 7 failed Jobs among 29.
      [First check](tmp/tasks/dev/data-protection-check-1202-iBXjDIuJ/README.md)

- [x] Repair the stale Makefile scope test. Commit `a8ee6fc0` added the `ihv-lint-exclude`
      pathspec to every tracked-file scope, and the test still expected the older text. The
      test now requires that pathspec and the `.gitattributes` exclusions for vendored trees.
      [Stale test](tmp/tasks/dev/makefile-scope-test-1202-MezSqpMX/README.md)

- [/] Retire the rollback paths that keep large ConfigMaps, then delete those maps to finish
  the ConfigMap reduction. On December 2 the user directed a permanent end to rollback paths
  that use large ConfigMaps. Save each object first.
  [Retirement](tmp/tasks/dev/configmap-retire-1202-Hx4pVq7c/README.md) and
  [retained references](tmp/tasks/dev/retained-configmaps-20261130-rlbGZo/README.md)
  - Done on December 2: 14 old public API and TiTiler ReplicaSets with their 13 code maps, 17
    old StatefulSet revisions, and 19 unreferenced superseded code maps. The 32 maps held about
    4 MB.
  - Deleting the held `thingsboard-ts-handoff-916-east` cluster also deleted its 10 GiB claim.
    The operator removes the claim of a deleted cluster. Keep the other two handoff clusters
    until the user decides.
  - Suspended video-splat, CASPAR, and ODM metadata Jobs from November 15 to 19 hold about 2.5
    MB of maps. They are held runs, not rollback paths, so they need the user's decision. The
    runner revisions were retired on December 2. Keep the live JupyterHub `hub` map and the
    suspended ODM activation map.

- [x] Upgrade the project image runner from 19.1.2 to Runner 19.5.4 with chart 0.94.4. Helm
      revision 5 went live at 21:41 UTC on December 2 without cluster-admin access. IHV job
      201679 and MCP pipeline 95715 passed on it, and the four inactive ReplicaSets are
      retired. [Upgrade record](tmp/tasks/dev/runner-upgrade-1202-Vw2kNp8r/README.md)

- [ ] Move the InfluxDB standby from `rook-south-east` to West storage and West nodes. On
      December 2 the user set a West-first rule. Persistent services run in West on West
      storage. Other pools keep scheduled storage mirrors, and a Pod starts there only to fail
      over. The standby serves the anonymous public API and the read proxy, so it stays a
      running service. Its data used 734 MB on December 2. Plan: create a West claim, stop the
      standby for a few minutes, copy the data directory, and start it on a West node with the
      new claim. The primary queues replication writes during the stop, and the read proxy
      fails over to the primary. Then compare typed rows. Ask the user for a time first,
      because the public API pauses. Keep the south-east claim until the user approves its
      deletion. [Move plan](tmp/tasks/dev/influx-standby-west-1202-Mf6tRw2d/README.md) and
      [typed rows](tmp/tasks/dev/influx-typed-rows-1202-Wq4nT8sz/README.md)

- [/] Apply the West-first rule to the other persistent database Pods outside West. These ran
  on East, south-east, or Pacific storage on December 2: ThingsBoard PostgreSQL `east`,
  `pacific`, `south-east`, and `east-expiry-drill`, TimescaleDB `east` and `pacific`, CVAT
  PostgreSQL `east` and `pacific`, alert-audit PostgreSQL `east`, and the East and Pacific
  PostGIS recovery clusters. Replace each with a scheduled mirror and failover steps. A design
  on December 3 proposes WAL archiving to regional buckets and recovery drills, with a first
  trial on the alert-audit database that needs the user's approval.
  [Design](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/database-mirror-design.md) Six Pods
  read West claims from nodes outside West: two CVAT workers, the CVAT ClickHouse shard, CVAT
  kvrocks, the JupyterHub hub, and the CephFS WebDAV server. Commit `c63ce276` gives WebDAV a
  West preference, and a waiting script applies it before the 04:00 UTC restart on December 3.
  Commit `8e7f0e7f` prepares the other five in the CVAT and JupyterHub values. Next, run both
  deploy scripts in a quiet window. The Pacific replica memory task ends when that replica
  retires. Delete no claim or database resource without the user's approval for that object,
  because an operator can delete its claim.
  [Inventory](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/README.md)

### Maintenance

- [ ] Daily: run the data-protection Job check with `--log-dir`. Record each new failed or late
      Job in its task, with the saved logs. The check sends no message.

## Deferred

- [ ] Keep the PurpleAir sync from failing while its node downloads images. On December 2,
      registry downloads took 15 to 39 minutes until 21:37 UTC, and two runs passed their
      300-second deadline. Every run from 21:40 UTC passed. If slow downloads return, read the
      sweeper bundles for the `Pulling` events. Then choose a longer deadline, a smaller image,
      or placement on nodes that already hold the image.
      [Download times](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md#batch-1-results-and-slow-image-downloads)

- [ ] Remove the legacy `ihv-image-runner-gitlab-runner` ConfigMap from the runner
      post-renderer at the next runner maintenance. No workload has mounted it since
      December 2.
      [Retired ReplicaSets](tmp/tasks/dev/runner-upgrade-1202-Vw2kNp8r/README.md#mcp-qualification-and-retired-replicasets)
