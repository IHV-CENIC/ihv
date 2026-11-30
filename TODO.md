# IHV - TODO Tasklist

## Pending

### Urgent

<!-- working-on: Finish the remaining November 18 recovery checks for shared Prometheus and East shared-media readback. -->

- [/] Finish the remaining November 18 recovery checks for shared Prometheus and East
  shared-media readback. Preserve real failures, notification state, failed evidence, stored
  versions, and storage holds. [Delivery audit](tmp/tasks/dev/bridge-posthold-audit-20261130-F7amwXtG/README.md)
  - [/] Review the alert email hold on Chico DGX node 01 by December 2. Confirm the current
    images start within the minute cadence and qualify production delivery and capture on
    that node before clearing the hold.
    [Startup checks](tmp/tasks/dev/chico-bridge-startup-20261130-m7MPqhCw/README.md) and
    [state and retry checks](tmp/tasks/dev/chico-bridge-live-20261130-a3MPGMAs/README.md).
  - [/] SKIP: Deploy the Pacific attachment alert guard in the shared rule. The monitoring
    owner must install and verify both recording rules and the alert. Match attachments to
    consumers on the same node, account for exporter gaps, and preserve other namespaces'
    results.
    [Candidate and replay](tmp/tasks/dev/pacific-attachment-rule-0437-20261129-Q18SdZon/README.md)
  - [/] SKIP: Apply the terminal phase guard to the shared waiting rule. The monitoring owner
    must apply it and verify that it suppresses waiting alerts on terminal Pods while
    preserving the failed Job signal.
    [Rule replay](tmp/tasks/dev/terminal-waiting-recheck-20261129-mtpgjn/README.md)
  - [/] SKIP: Trace the intermittent NRP ingress peer `137.164.28.180`. Obtain the DNS routing
    decision, ingress logs, and Fullerton and Fiona kubelet pull logs from the platform owner.
    Verify the next natural coordinated East CVAT backup and its independent readback. Start
    the fallback only after the original deadline if its backup container never started.
    [Ingress comparison](tmp/tasks/dev/ingress-splat-0437-20261130-20e8b802/README.md) and
    [current backup watcher](tmp/tasks/dev/east-cvat-natural-1130-igLjp8bG/watch.py).
  - [/] SKIP: Match the CVAT Redis stall to its Ceph placement groups. The storage owner needs
    the RBD image's acting groups and client and OSD logs for 18:21 to 18:28 UTC on November 26.
    [Image and OSD evidence](tmp/tasks/dev/cvat-rbd-attribution-20261126-BmgoVk/README.md)
  - [/] SKIP: Obtain host, kubelet, and runtime logs for both November 29 CVAT host reboots.
    The platform owner has the access to retrieve them.
    [Exact host and time windows](tmp/tasks/dev/cvat-host-reboots-20261130-HZpVu62d/README.md)
  - [/] Qualify CPU-only verification for unchanged nightly reference ingestion from MCP
    commit `a29edfa`. Obtain a protected runner with the required image tag and the restricted
    launcher admission binding. Verify the CPU image and launcher. Keep the GPU schedule
    active until qualification and retain one GPU writer for changed inputs.
    [Build and access checks](tmp/tasks/dev/reference-cpu-ci-0044-CYqbZf/README.md)

- [/] Verify the November 30 04:13 UTC East Dagster backup and survey journal. The exact
  scheduled writer is running. One observer verifies its file receipt from the East claim.
  A second observer starts the full journal parse after the checksum reader passes. Confirm
  the same receipt, schema version, and product records. See the
  [writer and parser follow-up](tmp/tasks/dev/east-journal-1130-0410-y38e5gMO/README.md).

<!-- working-on: Create and verify daily East and Pacific mirrors of West ihv-data. -->

- [/] Create and verify daily East and Pacific mirrors of West ihv-data. Keep the West refresh
  and its writers active. Reuse the existing Pacific claim and paths. Retain replaced files
  and disable destination deletions. Keep each regional schedule suspended until its full
  receipt passes an independent destination-only readback.
  - Enable East by changing only its suspend field after the current readback passes. Its
    pinned readback mounts only the East claim, read-only, and requests one CPU, 4 GiB of
    memory, and 2 GiB of scratch.
    [Readback and activation checks](tmp/tasks/dev/east-readback-budget-2256-TVncWT/README.md)
  - Keep the Pacific retry on the original claims with one CPU and 2 GiB. The storage owner
    needs the pending CephFS metadata request and client session. Before any handoff, verify
    that the original writer stopped and released the destination lock.
    [Client trace](tmp/tasks/dev/pacific-client-trace-0354-20261130-CxjiJWFQ/README.md) and
    [lock and admission checks](tmp/tasks/dev/pacific-cross-node-lock-20261130-DTwlnlP4/README.md).
  - Qualify sustained throughput on both claims, relay storage, and exact reconciliation
    within the 20-hour daily limit. Verify an immutable source view or reconcile paths that
    change under the writer lock. Namespace access cannot create VolumeSnapshots.
    [Throughput check](tmp/tasks/dev/regional-paired-check-20261125-UZh8a3/README.md) and
    [source reconciliation](tmp/tasks/dev/mirror-source-reconcile-20261125-hRfjcH/README.md).
  - [/] Measure the published bounded East writer metadata checks during a full native proof
    merge. Preserve proof order and atomic output. Verify independent readback.
    [Writer validation](tmp/tasks/dev/priority-waits-0146-20261127-bR8LiJ/README.md)
  - [/] Qualify releasing reader reservations after each checksum report on production data.
    Bind each relay to the exact writer UID and its remaining time budget. Verify full
    readback. [Scheduled launcher check](tmp/tasks/dev/mirror-scheduled-1128-y7AsdxG9/README.md)
  - [/] Qualify bounded directory reads on the full East destination. Preserve path checks,
    writer ownership, and full validation before transfer. Verify independent readback
    before changing the schedule.
    [Destination worker](tmp/tasks/dev/east-destination-implementation-U5m8xy1E/README.md)
  - [/] Qualify the published destination-only memory reduction at the existing limit.
    Verify receipt and file checksums with no source access.
    [Readback memory checks](tmp/tasks/dev/priority-waits-0031-20261127-1PG4e3/README.md)
  - [/] Qualify the published readback metadata change from GitLab job 200062 on the full
    dataset. Verify the destination receipt without source access and record peak memory.
    Keep the active readback on its pinned digest.
    [Published image and smoke checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md)
  - [/] Measure the published bounded East reader metadata scan on a full East run. Preserve
    both fingerprint checks and sorted checksum proofs. Verify independent readback.
    [Reader validation](tmp/tasks/dev/east-metadata-rate-1236-20261126-KKsXk1/README.md)

- [/] Trace the Central S3 redirects that interrupted the Pacific alert-audit backup. Match
  the next HTTP 302 request with gateway logs and the HAProxy server slot. Preserve private
  versions and placement exclusions.
  [Redirect evidence](tmp/tasks/dev/central-route-1950-20261126-aEyc9h/README.md) and
  [latest restore control](tmp/tasks/dev/central-audit-0521-20261130-Vgd9CxPD/README.md).

- [/] Recover separate approved model and image-list bindings for all four held CASPAR Jobs.
  The retained models qualify only as partial diagnostics. Verify each approved list against
  the registered images before rendering a replacement. Keep the alternate temporal
  candidate on its separate claim.
  [Source lineage](tmp/tasks/dev/caspar-source-lineage-20261130-ndfNIq3b/README.md) and
  [alternate image bindings](tmp/tasks/dev/caspar-frozen-list-0359-20261130-0rGVNzFg/README.md).
  - Keep the four original Jobs suspended. Preserve their claims and referenced ConfigMaps.
    Use distinct replacement Jobs after exact input bindings pass.
    [Held Job identities](tmp/tasks/dev/caspar-queue-reconcile-20261129-zvQ5Q7Eb/verified.json)

- [/] SKIP: Obtain reception evidence for the 706 positions absent from searched gateway
  frames. Distinguish RF loss, transmission, and gateway forwarding. Preserve the seven
  authenticated application omissions without backfill.
  [Timing and limits](tmp/tasks/sensors/atmos-gap-fix-20261117/README.md)

- [/] SKIP: Diagnose four November 26 scheduled Job deadlines. Obtain platform kubelet and
  runtime logs for Haosu-09 and `k8s-gpu-1.ucsc.edu` from 06:59 to 07:12 UTC.
  [Exact Jobs and delivery audit](tmp/tasks/dev/replica1-replay-0711-20261125-MxMMaO/README.md)

- [/] SKIP: Determine why new Pods lost access to the InfluxDB primary on
  `node-2-6.sdsc.optiputer.net`. Compare exact Pod UIDs and times with platform kubelet,
  Calico, and Multus logs.
  [Affected Pods and network evidence](tmp/tasks/dev/influx-network-recovered-1244-KtNmshrW/README.md)

- [/] SKIP: Obtain Haosu-07 kubelet and runtime logs and the effective pull configuration
  for both delayed image pulls. Match the CVAT autoscaler and Central backup reader windows.
  [Original pull](tmp/tasks/dev/cvat-autoscaler-cold-pull-20261125-ODmm3q/README.md) and
  [Central reader recurrence](tmp/tasks/dev/haosu-recurrence-20261125-aGOzJs/README.md).

- [/] SKIP: Obtain PAS resolver and runtime logs for pinned registry pulls to
  `128.206.234.79:443`. Review the hold on December 2. Require the original image pulls,
  CVAT autoscaler, and Central backup with readback to pass on the node before release.
  [CVAT pull](tmp/tasks/dev/pas-registry-followup-20261125-eFAwnY/README.md) and
  [Central backup pull](tmp/tasks/dev/pas-central-placement-0126-20261127-Khdb4Q/original-central/README.md).

- [/] SKIP: Explain the 18:20 Pacific CVAT autoscaler Pod exit. Get kernel, kubelet, and
  runtime logs for November 26 from 02:10 to 02:25 UTC.
  [Host and runtime evidence](tmp/tasks/dev/cvat-exit255-followup-20261125-jbFBgv/README.md)

- [/] SKIP: Diagnose older CVAT autoscaler failures. Preserve original logs and events and
  correlate fresh runtime and Redis fsync evidence on recurrence.
  [Archive search](tmp/tasks/dev/cvat-autoscaler-archive-20261126-QEaazP/README.md) and
  [fsync timing](tmp/tasks/dev/cvat-redis-fsync-followup-20261125-hBckLv/README.md).
  Obtain platform logs for the following UTC windows.
  - Haosu-05, November 27 from 20:51 to 20:59, for the missing container task and delayed Pod
    removal. [Runtime evidence](tmp/tasks/dev/cvat-sandbox-2052-PvoyGM/README.md)
  - SDSC node 2-9, November 27 from 21:53 to 22:08, for the paired CVAT and runner image pulls.
    [Pull timeline](tmp/tasks/dev/cvat-node29-pull-timeline-2214-CgAV45/README.md)
  - `prp-gpu-2.t2.ucsd.edu`, November 30 from 03:57 to 04:05, for the host reboot and exit
    255 in the 03:57 autoscaler Job.

- [/] SKIP: Diagnose the readings API standby stall on recurrence before choosing a database
  repair. Capture previous logs, query activity, exact container identities, and request
  parameters. Preserve probes, limits, source downloads, and scientific results.
  [Failure diagnostics](sensors/influxdb/public_api/README.md#upstream-failure-evidence)

- [/] Reduce Qdrant requests at the December 1 02:00 UTC coordinated restart. The live template
  is staged at 800m CPU and 1,280 MiB. Preserve the original claim, verify both services,
  and restore the original update strategy after the replacement passes.
  [Restart observer](tmp/tasks/dev/resource-audit-2037-20261129-rPnoDkYx/README.md) and
  [snapshot and vector checks](tmp/tasks/dev/qdrant-east-budget-2056-20261129-nmvCWUUT/README.md).

- [/] SKIP: Obtain supported local readbacks of TEROS22 logger commands, DATACUT, and timing.
  Qualify the 6,371-row source-framing cohort before changing parsing or interpreting those
  values. Recover only supported temperatures. Preserve missing values and quality flags.
  [Source control](tmp/tasks/dev/four-blockers-2026-11-15/matric-report.md)

- [/] SKIP: Obtain the four installed TEROS22 configuration readbacks. Verify power and radio
  capacity, qualify complete scheduled capture on one unit, and pass release checks before
  activation. Commission each new unit. Preserve missing-temperature flags, calibration
  uncertainty, and Google reports.
  [Commissioning procedure](sensors/chirpstack/TEROS22_COMMISSIONING.md) and
  [prepared fix](tmp/tasks/sensors/teros22-fix-preparation-2026-11-12/README.md).

- [/] SKIP: Investigate PurpleAir A/B particulate disagreement with physical inspection and a
  colocated reference. Keep both channels and estimate variants separate. Preserve Google
  reports and retained agreement evidence.
  [Diagnosis](tmp/tasks/sensors/purpleair-channel-agreement-2026-11-12/README.md)

- [/] SKIP: Obtain fresh NFC settings and colocated CO2 reference measurements for P, B North,
  and F before interpreting slope effects or applying a correction. Preserve original
  values and Google reports.
  [Offset diagnosis](tmp/tasks/sensors/co2-offset-2026-11-12/README.md)

- [/] SKIP: Explain unequal report counts using exact installed timer readbacks. Distinguish
  RF loss from forwarding. Add shared observation-count tables to both report paths.
  Preserve values, quality exclusions, sampling evidence, and Google reports.
  [Report-count implementation and diagnosis](tmp/tasks/sensors/report-counts-2026-11-12/README.md)

### Priority

- [/] Ask NRP to deploy the Kafka portal memory correction. Verify that the deployed query
  counts only the current container after restart. Keep the StatefulSet placement hold.
  [Prepared patch and validation](tmp/tasks/dev/kafka-accounting-fix-0232-20261128-yZiDSDRl/README.md)

- [/] SKIP: Trace the Ceph stalls behind ThingsBoard Kafka replication failures. The storage
  owner needs the acting placement groups and operation logs for all three broker volumes in
  the `rook` RBD pool.
  [Exact broker mounts](tmp/tasks/dev/kafka-rook-0327-20261128-ll8LUZPJ/README.md) and
  [replication proof](tmp/tasks/dev/kafka-recovery-20261130-EfMjYOng/README.md).

- [/] Reduce the West ThingsBoard recovery copy to 8 GiB after its RBD pool recovers. Recheck
  storage and replication before changing requests and limits. Keep the current copy
  streaming on its original claims.
  [Memory and pool preflight](tmp/tasks/dev/thingsboard-west-recovery-1948-20261129/README.md)

- [/] Qualify 8 GiB for the ThingsBoard Pacific PostgreSQL replica at its next coordinated
  restart. Verify the owning Pod, original claims, and WAL catch-up. Keep the West production
  Cluster at 16 GiB per instance.
  [Memory and replication preflight](tmp/tasks/dev/cnpg-memory-0346-20261130-4sENpzR5/README.md)

- [/] Identify independently configured clients using the legacy ThingsBoard MQTT hostname.
  Confirm the intended routing with the hostname owner before changing public DNS or ingress.
  [Client inventory](tmp/tasks/dev/legacy-mqtt-inventory-2020-20261129-E10e7Ubk/README.md)

- [/] Review overdue node exclusions against their original workloads. Use standalone Jobs
  for diagnostics. Keep each hold until its workload passes. Track exact CronJob ownership
  when qualifying natural runs.
  [Reviewer and ownership audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md#cronjob-ownership)
  - Keep the Chase CI 01, Haosu-21, and Haosu-22 GPU holds while taints or GPU capacity block
    the original workload checks.
    [GPU rule review](tmp/tasks/dev/node-review-1013-20261126-3yAIqN/README.md)
  - Qualify delivery, capture, and active CVAT import on Cisco1.
    [Bridge read](tmp/tasks/dev/cisco1-bridge-read-20261125-LHNtTT/README.md)
  - Qualify production delivery and capture on `bak-hpc1.csub.edu`. Review on December 4.
    [CSU retry fixture](tmp/tasks/dev/csub-retry-nPJEGi/README.md)
  - Qualify scheduled backend backup and coordinated cloud capture on Fullerton GPU 06.
    Keep the hold until the platform owner traces the PostgreSQL TLS and packet-size issue.
    [Paired TLS checks](tmp/tasks/dev/fullerton-cvat-recheck-2025-20261129-plcywMdN/README.md)
  - Qualify the original monitoring workflows on USD before clearing the separate hold.
    [Backup heartbeat check](tmp/tasks/dev/usd-backup-deadman-0402-20261130-5wFso7Dt/README.md)
  - Verify the natural ThingsBoard backup at December 1 02:30 UTC and record its actual node
    after restoring Shore c5930 placement.
    [Placement observer](tmp/tasks/dev/shore-c5930-placement-20261130-trDitJhp/README.md)
  - [/] Verify the November 30 16:00 UTC natural node review. Match the exact scheduled Job,
    reviewer log, and last success timestamp to the live registry.
    [Observer checks](tmp/tasks/dev/shore-c5930-placement-20261130-trDitJhp/weekly/armed.json)

<!-- working-on: Diagnose the recurring InfluxDB standby writer timeouts. -->

- [/] Diagnose the recurring InfluxDB standby writer timeouts. On the next counter increase,
  match individual primary errors and standby HTTP 500 responses to writer stages, WAL
  profiles, and RBD writes. Verify recovery by direct comparison of typed rows. Keep standby
  and replication settings until the cause is known.
  - The storage owner needs the exact Southeast RBD image's acting placement groups, client
    session, and OSD operation logs. Compare windows with and without stalled RBD writes.
    [Image identity](tmp/tasks/dev/influx-rbd-binding-0643-20261129-24lmA7mr/README.md) and
    [WAL and disk evidence](tmp/tasks/dev/influx-wal-0512-20261130-4izegGgM/README.md).
  - Continue from the [live profile observer](tmp/tasks/dev/influx-observer-handoff-20261130-Z6rsmx7h/writer-profile-watch-status.json)
    and [latest typed readback](tmp/tasks/dev/influx-wal-0556-20261130-D9CRju9j/typed-readback.json).

- [/] SKIP: Diagnose the November 25 Kueue manager probe and admission failures. Obtain
  platform manager logs, kubelet HTTP probe results, and webhook EndpointSlice history.
  Include both failing Pod UIDs and the replaced Pod UID. Verify the effective probes.
  [Pod and rollout history](tmp/tasks/dev/kueue-rollout-history-20261129-vYP176/README.md)
  and [webhook timeline](tmp/tasks/dev/admission-webhook-recheck-20261126-wr86sS/README.md).

- [/] Qualify the existing Pacific shared-media claim for daily replication. Preserve the
  original claim UID and mount paths. Require a successful in-place seed and an independent
  destination-only readback before activation. Maintain the 256 GiB free-space reserve.
  - The storage owner needs the exact CSI Pod and attachment records, blocked metadata
    request, and client session. Match the affected OSDs to the five incomplete placement
    groups. Check their `activate` logs and trace the stale provisioner operation by UID.
    [CSI and claim evidence](tmp/tasks/dev/priority-waits-0239-20261127-gljmFf/README.md#pacific-storage)
    and [OSD evidence](tmp/tasks/dev/pacific-osd-timeline-20261126-fIdPUp/README.md).
  - Follow the pinned writer. Verify its assignments and container identity before launching
    readers. Check the exact receipt from a separate host with only the original claim.
    [Seed plan](tmp/tasks/dev/pacific-seed-plan-2206-axlFhH/README.md) and
    [independent readback handoff](tmp/tasks/dev/pacific-readback-handoff-2247-hsHywr/README.md).

<!-- working-on: Qualify consistent alert state across both public Prometheus replicas. -->

- [/] Qualify consistent alert state across both public Prometheus replicas. Compare each
  named replica with the public endpoint. Keep the bridge's union by alert identity and
  require readable rule state from both replicas before recovery. Preserve routing and
  notification state.
  - The monitoring owner needs to confirm public replica routing and compare per-request
    proxy, transfer, and sample-append timing. Obtain proxy and kubelet logs for the
    kube-state-metrics OOM windows before qualifying a resource repair.
    [Proxy deployment and failure windows](k8s/monitoring/incidents/2026-11-26-kube-state-metrics-proxy-oom.md)
    and [public routing check](tmp/tasks/dev/central-prometheus-dedup-20261125-8NseRU/README.md).
  - Verify pending memory timers through exporter recovery. The guard requires fresh memory
    samples for every expected container under the same Pod UID.
    [Full-rule replay](tmp/tasks/dev/memory-rule-replay-2256-20261126-Yy69Xc/README.md)

<!-- working-on: Qualify retained Job logs and unpublished checkpoints before further cleanup. -->

- [/] Qualify retained Job logs and unpublished checkpoints before further cleanup.
  Keep the original Job and Pod identities, claims, and encrypted records. Obtain an archive
  with execution streams for the 16 original gaps and the three prefetch Pods. Obtain a
  native Pod record or execution stream for the Central stage Job's original UID.
  - Continue the execution-stream search for four retired Jobs. Reopen the other three
    only if new evidence shows a scheduled Pod attempt.
    [Retired Job audit](tmp/tasks/dev/urgent-recheck-1715-0Lw0wuwc/README.md) and
    [scheduling evidence](tmp/tasks/dev/urgent-recheck-1725-6ooLdzZe/retired-deadlines.md).
  - Use the [regional exact-version checks](tmp/tasks/dev/retained-log-regions-0926-20261126-9d4112mj/README.md),
    [prefetch identities](tmp/tasks/dev/prefetch-retirement-1643-20261126-8IbydM/README.md), and
    [stage Pod UID check](tmp/tasks/dev/stage-pod-uid-2125-20261126-v9RmnN/README.md).

<!-- working-on: Verify Splat GPU recovery before clearing its placement hold. -->

- [/] Verify Splat GPU recovery before clearing its placement hold. The platform owner needs
  to review the recurring Xid 79 fault on `ry-gpu-08.sdsc.optiputer.net`. Require native
  checks of GPUs 4 and 6 and their NVLink topology when capacity opens.
  [Fault and capacity evidence](tmp/tasks/dev/splat-gpu-recheck-0552-20261129-K8vUh803/README.md)

- [/] SKIP: Obtain the Central deployment identity and access to escaped stored values.
  Match the backend, database, and parser before activating the CSV adapter. Verify exact
  source records and deployed readback. Preserve native types, metadata, and nanosecond
  timestamps as well as source text and local values.
  [Adapter qualification](tmp/tasks/dev/central-csv-adapter-2026-11-15/README.md)

- [/] SKIP: Obtain service-side route and backend evidence for the goals-stream cutoff.
  Verify effective timeouts and correlate service logs before repair. Preserve local
  deadlines, retry behavior, rules, and the qualified image. Verify sustained idle
  streaming and subsequent goal delivery.
  [Protocol and client controls](tmp/tasks/dev/scheduler-http2-2026-11-16/README.md)

### Maintenance

## Deferred

- [ ] Test a read-only bridge from the Govee account to IHV MQTT for the H5901 timer and H5044
      gateway. Check which events the timer exposes through the
      [Govee MQTT event API](https://developer.govee.com/reference/subscribe-device-event). If
      watering events are missing, check the account stream from the
      [H5901 hardware test](https://github.com/lasswellt/govee-homeassistant/issues/135). Run a
      short watering cycle from the app. Compare valve open and close timestamps and any
      reported water volume with the app history. Publish verified fields on a dedicated IHV
      MQTT topic.

- [ ] Add soil probe depth history to the
      [PostGIS sensor catalog](map/SCHEMA.md#sensor-record). Key depth by DevEUI and probe
      channel, with a stable key for single probes. Add an assigned depth of 18 in (45.72 cm)
      to each probe's historical deployment. At deployment or redeployment, record the new
      depth and the actual UTC timestamp. Use the prior depth before that timestamp and the new
      depth from that timestamp onward. Prevent overlapping depth periods. Expose `depth_cm`
      through the public API and [export scripts](sensors/sensor-exports/README.md). Join each
      reading by its observation time. Test both sides of a redeployment and the exact
      transition time.

- [ ] Recheck retained script ConfigMaps after rollback revisions and held workloads retire.
      Keep CVAT and runner rollback sources, TimescaleDB handoffs, the inactive PostGIS
      revision, and suspended ODM activation. Check Argo templates and PodTemplates for the
      legacy node-review ConfigMap in `nrp-thingsboard` before cleanup. Platform access is
      needed for unreadable references and the inactive PostGIS revision.
      [Current dependencies](tmp/tasks/dev/retained-configmaps-20261129-dDkRSY/README.md)

- [/] SKIP: Wait for a separately approved 2026 direct ODM recovery journal. Preserve the
  historical approval and snapshot, and keep December 2025 H4 deferred under its
  [Map task](map/TODO.md). Qualify new plans for native bytes, geometry, coverage, and
  exclusive publication. [Recovery workflow](ingestion/README.md#publish-verified-recovery-cogs)
