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

- [/] Create and verify daily East and Pacific mirrors of West ihv-data. Keep the West refresh
  and its writers active. Reuse the existing Pacific claim and paths. Retain replaced files and
  disable destination deletions. Keep each regional schedule suspended until its full receipt
  passes an independent destination-only readback.
  - Verify the natural East copy at 10:13 UTC on December 4. Check its Job within the 20-hour
    limit, its receipt on the East claim, and an independent destination-only readback. The
    December 2 copy failed when its node went `NotReady` at 14:43 UTC. On December 3 node
    remediation evicted the copy after 32 seconds.
    [Eviction](tmp/tasks/dev/east-mirror-eviction-1203/README.md) An observer saves the Job,
    Pods, and logs at completion, then starts the reader with the producer image. A follow-up
    script then records peak memory, CPU, and the stage timeline for the six measurement
    subtasks.
    [Measurements](tmp/tasks/dev/east-natural-copy-1203-lDeZiPpt/measurements/README.md),
    [December 3 observer](tmp/tasks/dev/east-natural-copy-1203-lDeZiPpt/README.md),
    [December 2 failure](tmp/tasks/dev/east-natural-copy-1202-bqdoeLhQ/README.md), and
    [readback and activation checks](tmp/tasks/dev/east-readback-budget-2256-TVncWT/README.md).
  - SKIP until the user reports the NRP admins' answer about Pacific Ceph. The user asked them
    on December 3. Do not recheck Pacific Ceph health until then. The Pacific retry ended at
    its 72-hour deadline at 01:40 UTC on December 2, and its Pod is gone. At 03:17 UTC on
    December 3, Pacific Ceph still reported slow metadata I/O and five incomplete placement
    groups, as it has since at least November 30. Only a platform repair can clear incomplete
    groups. After the repair, verify that the destination lock is free before any new writer
    starts. Run the next retry on the original claims with one CPU and 2 GiB.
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

- [/] Verify approved model and image-list bindings for future full-cohort CASPAR runs. The
  retained models qualify as partial diagnostics. Verify each approved list against the
  registered images before submitting a new Job. Keep the alternate temporal candidate on its
  separate claim.
  [Source lineage](tmp/tasks/dev/caspar-source-lineage-20261130-ndfNIq3b/README.md) and
  [alternate image bindings](tmp/tasks/dev/caspar-frozen-list-0359-20261130-0rGVNzFg/README.md).
  - The four superseded Jobs and their two code ConfigMaps were removed on December 2.
    [Cleanup record](tmp/tasks/dev/caspar-job-retire-20261202/README.md) and
    [original Job identities](tmp/tasks/dev/caspar-queue-reconcile-20261129-zvQ5Q7Eb/verified.json).
  - A wider search on December 3 found no approval list on the claim. Every file that covers
    the registered images is a reconstruction output. A new Job needs the original approval
    source or a new approval.
    [Wider search](tmp/tasks/dev/caspar-list-search-1203-u8ylut/README.md)

### Priority

- [x] Replace an East mirror Pod that node remediation evicts. The natural East copy at 10:13
      UTC on December 3 failed after 32 seconds, when node remediation fenced its node and the
      taint manager evicted the Pod. The East writer and reader now ignore a Pod with
      `DisruptionTarget=True` and start a replacement. A test requires the rule. The live job
      template changed at 10:20 UTC, and the schedule stayed active. CephFS released the old
      writer lock within five minutes.
      [Eviction](tmp/tasks/dev/east-mirror-eviction-1203/README.md)

- [x] Restore the JupyterHub idle culler's role. From October 30 `notebooks/k8s/config.yaml`
      set `hub.config.JupyterHub.load_roles` to the admin role only, which replaced the chart's
      role list and dropped the `jupyterhub-idle-culler` role. The culler got HTTP 403 every 10
      minutes and culled no idle server. The admin role is now under `hub.loadRoles`, and a
      test forbids `load_roles` under `hub.config`. Revision 50 went live at 08:40 UTC on
      December 3, and the culler's first user list request got HTTP 200.
      [Culler role](tmp/tasks/dev/jhub-culler-role-1203/README.md)

- [ ] Confirm the first idle user server cull after the culler role fix. When a user server
      stays idle for one hour, check the hub log for the culler's delete request and a 2xx
      response. [Culler role](tmp/tasks/dev/jhub-culler-role-1203/README.md)

- [x] Apply the repository weather.gov observation sync manifest. The live CronJob ran
      collectors `e691864d` with the old `dashboard.thingsboard` module and runtime `035a3db2`.
      A dry-run copy passed on collectors `7665abc1` with the `sensors.thingsboard` module and
      runtime `ad305d56`, and the apply went live at 08:32 UTC on December 3. The 09:15 UTC run
      wrote all 90 KSTS observations.
      [Weather sync](tmp/tasks/dev/weather-sync-apply-1203/README.md)

- [x] Point the `map-dagster-restart` failure capture at a Deployment that exists. Its
      `RESOURCE_NAME` was `map-dagster-services`, which no Deployment has, so a failed restart
      saved only `NotFound` lines and no Pods. It is now `map-dagster-webserver`, which the
      script restarts first. A test requires that each restart sender's script names its
      capture target. The change went live at 08:26 UTC on December 3, and a failing probe
      saved the webserver Pod list and logs.
      [Target check](tmp/tasks/dev/dagster-restart-target-1203/README.md)

- [/] Act on the NRP admins' answer about the CSI `MountDevice` stalls. From 02:45 UTC on
  December 3 the Central InfluxDB backup claim on `nrp-c16.nysernet.org` waits up to 15 minutes
  to mount, and it still did at 07:31 UTC. Two West CephFS volumes stalled on other nodes near
  05:30 UTC. Twelve Central Jobs failed at their deadlines by 07:40 UTC, and each failure
  alerts. Central Ceph reports slow operations. Namespace access cannot read the CSI node
  plugin or Ceph logs. The user has the note for the admins. Wait for the user to report their
  answer. [Stall record](tmp/tasks/dev/influx-central-mount-1203/README.md) and
  [note for the admins](tmp/tasks/dev/influx-central-mount-1203/nrp-admin-note.md)

- [/] Reduce the West ThingsBoard recovery copy to 8 GiB after its RBD pool recovers. Recheck
  storage and replication before changing requests and limits. Keep the current copy streaming
  on its original claims. At 08:45 UTC on December 3, 27 of 1,024 placement groups were still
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
  - Review the 23 records kept on December 2 for a current fault by December 9. On December 3,
    pinned copies of live health CronJobs closed five due records and removed holds from
    `patternlab` and `prp-gpu-2`. Clemson keeps its holds after slow image downloads. Fifteen
    records have no copy that runs without side effects, so their holds stay until January 2.
    An affinity-only patch then made the 16 live registry CronJobs match the registry. Other
    workloads drop the released holds at their next deploy. Dagster-launched Splat Jobs keep
    the two removed `video-splat-gpu` holds until the next Dagster image deployment. The
    `pas.minn`, `pas.hart2`, and `gpn-fiona-mizzou-7` autoscaler holds stay after stalled image
    downloads.
    [December 3 probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/README.md),
    [December 2 review](tmp/tasks/dev/node-review-1202-Kp3sWq8z/README.md), and
    [autoscaler probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/autoscaler-probes-m2c20y/README.md)
  - [x] Move the pinned CronJob probe runner into `k8s/nodes`. Save Pod events on each poll,
        and keep every probe Job for the failed-Job sweeper. Create copies away from the minute
        boundary. Report whether the source CronJob kept its schedule.
        `python -m k8s.nodes.native_probe` does this, and its first run passed on Clemson.
        [December 3 lessons](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/README.md)
  - Apply the December 2 `gdc-mren-dtn.scidmz.northwestern.edu` exclusion to the five CNPG
    Cluster consumers at their next coordinated restart. An affinity change restarts their
    instances. On December 3 an affinity-only patch added the exclusion to the four CronJobs
    that lacked it. The `map-postgis` StatefulSet has zero replicas, so its repository template
    went live at 04:34 UTC with the exclusion and the `b1629f33` TLS sidecar. Watch that
    sidecar at its first scale-up.
    [Drift review](tmp/tasks/dev/node-review-1202-Kp3sWq8z/postgis-drift-1203/README.md)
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
    mismatch that a later check finds. At 03:17 UTC on December 3, all three sources reported
    the same firing alerts. Only pending alerts on short-lived Dagster step Pods differed.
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
  [deadline bundles](tmp/tasks/dev/tls-autoscaler-fail-1203/README.md)

- [x] Label the Jobs of the two `regional-s3-artifacts` CronJobs for the daily data-protection
      check. Both Pod templates got the label at 04:46 UTC on December 3. A test requires it
      for each labeled CronJob. The 05:37 and 05:47 UTC Jobs carry the label, and the check
      lists them. [Gap and runs](tmp/tasks/dev/regional-s3-job-label-1203/README.md)

- [x] Archive every failed Job in `ihv-cenic` with its Pods, logs, and events within five
      minutes. The `ihv-failed-job-archive` CronJob runs every five minutes with a read-only
      Role. Its first run archived the 20 failures of the last day. A probe whose image could
      not download kept its Pod events after Kubernetes deleted the Pod.
      [Rollout and checks](tmp/tasks/dev/failed-job-sweeper-1202-Zp6teAtR/README.md)

- [/] Keep one `ihv-failure-runtime` pin for the failure-logging wrapper. Consumers that send
  failure alerts stay on the runtimes qualified for alert delivery. Every consumer that sets
  `SEND_FAILURE_ALERTS=0` and the alert email bridge now use `ad305d56`, and a test requires
  one pin for them. It differs from `9557499a` only by the failed-Job sweeper module. The
  autoscaler, TLS check, PurpleAir, bridge, and three alert-audit backups passed on it on
  December 3, and the bridge delivered an alert. Only the bridge and the S3-to-CephFS job send
  email, but every sender posts failures to the IHV Slack through `ihv-failure-slack`, which
  the email flag does not stop. A failing probe of the repository STAC API restart template
  saved six bundles on `ad305d56`. Probes must set `SLACK_WEBHOOK_URL` to an empty value in
  `env`. The six Bash restart senders moved to `ad305d56` with their repository manifests at
  08:17 UTC on December 3. Quiet probes of the Python and rclone wrappers passed on `ad305d56`
  at 08:35 and 08:43 UTC. Next, verify the CVAT backups at 06:07 UTC on December 4 and the
  first natural runs of the moved senders from 02:00 UTC on December 4. Then move the remaining
  senders with their repository manifests. Review each server diff first, because some live
  senders also run older module paths.
  [Pin rollout](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md#move-to-ad305d56-on-december-3),
  [Bash restart move](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md#bash-restart-senders-on-ad305d56),
  [wrapper probes](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md#python-wrapper-sender-on-ad305d56)

- [x] Let six restart senders save their workload's Pods when a restart fails. Their Roles now
      grant read access to the target kind, its ReplicaSets or ControllerRevisions, its Pods,
      Pod logs, and events. The only write stays `patch` on the target. A test requires these
      reads for each restart sender that uses the Bash wrapper. The Roles went live at 08:05
      UTC on December 3, and a failing probe then saved the Pod list and 157 KB of Pod logs.
      [Roles and probe](tmp/tasks/dev/restart-role-capture-1203/README.md)

- [x] Archive failed Jobs in `nrp-thingsboard` too. The sweeper reads `ihv-cenic` and
      `nrp-thingsboard` with runtime `ad305d56` since 05:04 UTC on December 3. Its first run
      archived the 19 failed `nrp-thingsboard` Jobs of the last day, including seven Central
      InfluxDB snapshot and check failures from a stalled RBD mount stage. A test requires a
      read-only Role in each swept namespace.
      [Mount events and sweeper runs](tmp/tasks/dev/influx-central-mount-1203/README.md)

- [/] Keep short-deadline CronJobs from failing while a node downloads a new image. On December
  3 three Jobs failed on three nodes. Each first download took 6 to 34 minutes, and no check
  ran. [Bundles and proposal](tmp/tasks/dev/tls-autoscaler-fail-1203/README.md)
  - [x] Set a 600-second deadline for the three TLS CronJobs, live and in the repository.
  - [x] Deploy the PostGIS TLS image `b1629f33` and module path. The repository pinned them on
        November 17, but the live CronJobs ran `ea0e4fd6`. Native copies of both TLS checks
        passed on `b1629f33`. [Copies](tmp/tasks/dev/tls-autoscaler-fail-1203/digest-qualify/)
  - [ ] Move the CVAT check to `b1629f33` with its TLS reload sidecar at the next coordinated
        CVAT PostgreSQL restart. A test keeps the check on the sidecar's image, `b5181980`.
  - [x] Move the failure runtime consumers to `ad305d56` in three groups on December 3. First
        downloads took 1 to 4 seconds, and no run failed.

- [x] Diagnose the CVAT East backend backup failures. On December 2 and 3 a West GPU node
      failed during the 06:27 UTC run, and the taint manager evicted the Pod. With
      `backoffLimit: 0`, one eviction failed the daily run. The three backup CronJobs now
      ignore a Pod with `DisruptionTarget=True`, so the Job starts a replacement Pod. An
      eviction probe Job passed with the same policy.
      [Diagnosis and fix](tmp/tasks/dev/cvat-east-backup-1203/README.md)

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
  - Suspended video-splat and ODM metadata Jobs from November 15 to 19 still reference maps.
    Their cleanup needs the user's decision. The runner revisions and the two CASPAR code maps
    were removed on December 2. Keep the live JupyterHub `hub` map and the suspended ODM
    activation map.

- [x] Upgrade the project image runner from 19.1.2 to Runner 19.5.4 with chart 0.94.4. Helm
      revision 5 went live at 21:41 UTC on December 2 without cluster-admin access. IHV job
      201679 and MCP pipeline 95715 passed on it, and the four inactive ReplicaSets are
      retired. [Upgrade record](tmp/tasks/dev/runner-upgrade-1202-Vw2kNp8r/README.md)

- [ ] Move the InfluxDB standby from `rook-south-east` to West storage and West nodes. On
      December 2 the user set a West-first rule. Persistent services run in West on West
      storage. Other pools keep scheduled storage mirrors, and a Pod starts there only to fail
      over. The standby serves the anonymous public API and the read proxy, so it stays a
      running service. Its data used 734 MB on December 2. A standby write timeout failed the
      InfluxDB watchdog at 01:37 UTC on December 3. The standby was also out from 06:44 to
      07:08 UTC on December 3, while its node `nrp-c16.nysernet.org` restarted.
      [Watchdog bundle](tmp/tasks/dev/ntb-bundles-1203/README.md) and
      [observer end](tmp/tasks/dev/influx-observer-rearm-1202-dyWesmFy/README.md#window-end-on-december-3)
      Plan: create a West claim, stop the standby for a few minutes, copy the data directory,
      and start it on a West node with the new claim. The primary queues replication writes
      during the stop, and the read proxy fails over to the primary. Then compare typed rows.
      Ask the user for a time first, because the public API pauses. Keep the south-east claim
      until the user approves its deletion.
      [Move plan](tmp/tasks/dev/influx-standby-west-1202-Mf6tRw2d/README.md) and
      [typed rows](tmp/tasks/dev/influx-typed-rows-1202-Wq4nT8sz/README.md)

- [/] Apply the West-first rule to the other persistent database Pods outside West. These ran
  on East, south-east, or Pacific storage on December 2: ThingsBoard PostgreSQL `east`,
  `pacific`, `south-east`, and `east-expiry-drill`, TimescaleDB `east` and `pacific`, CVAT
  PostgreSQL `east` and `pacific`, alert-audit PostgreSQL `east`, and the East and Pacific
  PostGIS recovery clusters. Replace each with a scheduled mirror and failover steps. A design
  on December 3 proposes WAL archiving to regional buckets and recovery drills, with a first
  trial on the alert-audit database that needs the user's approval.
  [Design](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/database-mirror-design.md) Six Pods
  read West claims from nodes outside West. The CVAT and JupyterHub deploys at 02:17 UTC on
  December 3 moved five of them to West nodes: two CVAT workers, ClickHouse, kvrocks, and the
  hub. [Deploys](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/deploy-1203/README.md) At
  03:58 UTC the WebDAV server moved to `k8s-u200-00.calit2.optiputer.net` in West. Its West
  preference comes from commit `c63ce276`, and it answered HTTP 200. All six Pods now run in
  West. [WebDAV move](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/webdav-apply/apply.log)
  The Pacific replica memory task ends when that replica retires. Delete no claim or database
  resource without the user's approval for that object, because an operator can delete its
  claim. [Inventory](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/README.md)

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
