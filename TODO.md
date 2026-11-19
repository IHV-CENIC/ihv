# IHV - TODO Tasklist

## Pending

### Urgent

- [x] Remove 135 stale and temporary ConfigMaps and move static runtime code into pinned
      images. Deploy the CVAT backup, shared-media, West capacity, and public InfluxDB API
      templates. Keep ConfigMaps that retained Jobs and rollback revisions still use. See the
      [cluster evidence](tmp/tasks/k8s/configmap-cleanup-20261119/README.md).

- [x] Retire code ConfigMaps for the direct ODM backups, regional S3 artifact copy and
      readback, full report readback and the ChirpStack reader. Remove the development
      failure-logging ConfigMap generator. See the
      [release evidence](tmp/tasks/storage/image-owned-recovery-20261119/README.md).

- [x] Move the TiTiler reader, Dagster queue-count module, and database bootstrap into a pinned
      operations image. Preserve their active runtime settings and database permissions. See
      the [release evidence](tmp/tasks/map/image-owned-runtime-20261119/README.md).

- [x] Remove legacy ThingsBoard settings and retired CVAT and semantic trial ConfigMaps.
      Package the PgSTAC migration script in the operations image. See the
      [cleanup evidence](tmp/tasks/k8s/configmap-reduction-pass3-20261119/README.md).

- [ ] Move the remaining non-Splat executable code out of ConfigMaps. Qualify image-backed node
      review, database startup scripts, and direct ODM controller helpers. Recheck old code
      mounts after retired Job and rollback references expire.

- [x] Remove 138 more ConfigMaps and move the shared failure-logging code package into its
      image. Preserve completed Splat Job manifests and their source for replay. Deploy six
      CronJob templates and verify native package startup in both application namespaces. See
      the [cleanup evidence](tmp/tasks/k8s/configmap-reduction-pass2-20261119/README.md).

- [ ] Verify the first scheduled CVAT backups on the image that includes the source. Read back
      their exact receipts and ciphertext. Review obsolete ConfigMaps as retained Job and
      ReplicaSet references expire. Identify the source owner for the Splat files that recur
      across many run inputs before moving those files into images.

- [x] Recover the November 19 CVAT backups and reference ingestion. West, Central and East pass
      independent readbacks. Reference ingestion verifies all 777 documents. Add scoped
      placement holds. Deploy and verify the longer failure confirmation window for the
      Prometheus-derived Studio Alertmanager check. See the
      [recovery evidence](tmp/tasks/k8s/stack-recovery-20261119/README.md).

- [x] Correct terminal Job failure detection and prevent repeat notifications for the same Job
      UID. The live audit verifies 75 accepted emails for 75 failed UIDs, zero terminal
      recovery messages, and an empty pending queue. The rollout delivered 45 older failures
      with previously notified legacy names. See the
      [live audit](tmp/tasks/k8s/terminal-job-alert-dedup-20261118/followup-summary-20261119.json).

<!-- working-on: Restore reliable alert delivery and recover the November 18 failed scheduled work. -->

- [/] Restore reliable alert delivery and recover the November 18 failed scheduled work. Stop
  repeated false transitions without losing real failures or notification state. Qualify
  consistent Prometheus reads, Central backups, East artifact copy, reference ingestion and the
  East shared-media seed. Central backups and reference ingestion now pass native verification.
  The East copies are running. Gmail quota and shared monitoring access still block closure.
  Preserve failed evidence, stored versions and storage holds. See the
  [recovery evidence](tmp/tasks/k8s/health-recovery-2026-11-18/README.md).

<!-- working-on: Create and verify daily East and Pacific mirrors of West ihv-data. -->

- [/] Create and verify daily East and Pacific mirrors of West ihv-data. Preserve the daily
  West refresh and its writers. Reuse the existing Pacific claim and paths in place. Keep
  replaced destination files and disable destination deletions. The original East seed failed.
  Its guarded November 18 retry is running with the same immutable worker and deadline. Require
  complete initial checksum receipts and independent destination-only readbacks before
  activating either daily schedule. Pacific filesystem mounts fail before startup on three
  nodes. Restore access before its copy can run. See the
  [task evidence](tmp/tasks/storage/ihv-data-east-mirror-20261117/verification.json).

- [x] Repair reproduced gateway MQTT session expiry and queued-uplink ordering failures. Deploy
      the qualified ChirpStack image with fixed QoS-1 subscriber identities in both enabled
      regions. Retain CRC-invalid Kona receptions through both forwarding filters and exclude
      them from application processing. Verify native backlog, duplicate, broker-restart and
      CRC controls, saved settings and live traffic. Preserve measurements and unrelated
      services. See the [repair evidence](tmp/tasks/sensors/atmos-gap-fix-20261117/README.md).

- [/] SKIP: Further reception evidence is needed to assign the cause of 706 historical
  positions absent from searched gateway frames. The timing contains repeated five-minute
  spacing, with 696 positions before October 22 and ten afterward. New CRC-invalid capture
  supports future diagnosis but cannot recover previously discarded frames. Keep RF,
  transmission and gateway forwarding causes separate. The seven authenticated historical
  application omissions remain preserved without backfill. See the
  [timing and limits](tmp/tasks/sensors/atmos-gap-fix-20261117/README.md).

- [x] Restore failure-log uploads rejected with HTTP 507. West pool usage falls to 97.01% after
      reaching 100%. The existing uploader passes all four artifact writes. Independent
      exact-version reads match every checksum and deny all eight anonymous reads. Preserve the
      six original failed-upload logs. Routes, credentials and notification policy remain
      unchanged. The server-side cause of individual failures remains unverified. See the
      [recovery evidence](tmp/tasks/k8s/failure-upload-resume-20261117/upload-qualified.json).

<!-- working-on: Diagnose three consecutive CVAT import-worker autoscaler failures. -->

- [/] Diagnose three consecutive CVAT import-worker autoscaler failures. Preserve six failed
  Pod logs. Redis connections fail during liveness-triggered restarts. Its previous log reports
  a slow AOF fsync. Current CPU checks show no throttling.

  All 20 current reads pass over 285 seconds, but the delayed AOF fsync counter rises from four
  to five. The restart count stays at 19, and two recent natural runs pass. Persistence
  stability remains unqualified. Correlate the new delay with storage timing before choosing a
  repair. Preserve scaling rules, probes, resources, credentials and stored data. See the
  [current window](tmp/tasks/k8s/redis-resume-20261117/qualified.json) and
  [native evidence](tmp/tasks/k8s/cvat-autoscaler-failures-2026-11-17/redis-events.json).

- [x] Recover the failed CVAT East backend backup. The original-template retry passes in 24
      seconds. The normal November 18 run at 06:27 UTC passes in 33 seconds under the original
      900-second limit. Independent exact-version reads verify its private archive and receipt.
      All four anonymous reads are denied. Only two policy candidates are removed, and all
      protected prior versions remain. Preserve the source claim and daily schedule. The
      earlier timeout and capture error remain unexplained. Application restore remains
      unqualified. See the
      [natural-run verification](tmp/tasks/k8s/failure-upload-resume-20261117/backup-qualified.json).

- [/] SKIP: The readings API standby's initial HTTP stall has no established cause. Diagnose
  the two probe-triggered restarts from new recurrence evidence before selecting a database
  repair. Historical metrics show no OOM or sustained CPU or memory exhaustion. Private
  failure-phase and runtime diagnostics are now active. Preserve previous logs and correlate
  them with failed probes, query activity and exact container identities. Keep probes, limits,
  source downloads and scientific results unchanged without repair evidence. See the
  [diagnosis](tmp/tasks/dev/influx-standby-restarts-2026-11-14/diagnosis.md).

- [x] Compare soil-sensor responses across rainfall events after October 31 and during the
      previous winter and spring. Check 19 recorded storms and 20 soil-water channels, with
      matching temperature and conductivity. Sixteen onsets pass the rain-coverage screen.
      Verify repeated decreases at P upslope and F downslope channel 2. Keep probe, season and
      response window separate. All 36 complete input files match their hashes. Eight numerical
      controls and all 20 original October 31 comparisons pass. Preserve source values, quality
      exclusions, dormant-device scope and Google reports. Separate historical matric source
      capture is now complete. Calibration and framing exclusions remain. The existing rainfall
      analysis is unchanged. See the
      [comparison](tmp/tasks/sensors/rain-recurrence-2026-11-12/README.md).

- [/] SKIP: Local logger command, cut and timing readbacks are needed. Diagnose incomplete
  matric-temperature responses and recover only supported values. Scheduled radio bodies remain
  limited to ten or eleven bytes. A nonpersistent LoRaWAN test identifies B North as TEROS22
  firmware 1.00 and returns a complete 17.4-degree temperature with verified legacy and CRC6
  checksums. The documented LoRaWAN interface cannot dump saved command, DATACUT and timing
  settings. Obtain those settings through a supported local or separate diagnostic path before
  a one-unit capture repair. Leave unrecoverable temperatures missing and preserve quality
  flags. Qualify the 6,371-row source-framing cohort before changing parser rules or
  interpreting those values. See the
  [source control](tmp/tasks/dev/four-blockers-2026-11-15/matric-report.md),
  [remote proof](tmp/tasks/sensors/teros22-lora-probe-2026-11-11/README.md) and
  [wire review](tmp/tasks/sensors/teros22-decoder-review-2026-11-11/README.md).

- [/] SKIP: Four local configuration readbacks and one-unit bench qualification are needed.
  Diagnose the existing TEROS22 logger and decoder setup, then prepare the capture fix before
  configuring and deploying new matric sensors. The offline candidate, exact-base codec, packet
  verifier, commissioning procedure and rollback requirements are prepared. All 104 focused
  tests, types and both reviews pass. Replay preserves values and quality flags across 821
  retained packets. No live codec, logger setting or source data changes. Obtain all four
  installed-setting readbacks, verify power and radio capacity, pass release qualification and
  prove complete scheduled capture on one unit before activation. Commission each new unit
  before deployment. Preserve missing-temperature flags, calibration uncertainty and Google
  reports. See the [commissioning procedure](sensors/chirpstack/TEROS22_COMMISSIONING.md) and
  [preparation evidence](tmp/tasks/sensors/teros22-fix-preparation-2026-11-12/README.md).

- [/] SKIP: Physical inspection and a reference comparison are needed. Investigate PurpleAir
  A/B particulate disagreement. The 324 checked live samples match all four public PM2.5
  estimate fields exactly. Channel B was downgraded in five October 17 observations, with
  confidence of 16 to 18 percent. On-device and cloud values also disagree. Correction and
  installation-condition validation require physical inspection and a reference comparison.
  Keep both channels and estimate variants separate. Local agreement limits and figures are
  retained without Google report edits. See the
  [diagnosis](tmp/tasks/sensors/purpleair-channel-agreement-2026-11-12/README.md).

- [/] SKIP: Fresh NFC reads and colocated reference measurements are needed. Investigate
  persistent CO2 offsets before interpreting slope effects. All 223 checked packets, including
  all eight minima, match independent payload decoding and public values. P remains -103 ppm
  across 1,005 paired hours. August NFC records do not establish November settings or
  calibration history. Exposure validation and supported correction require fresh NFC reads and
  a colocated reference comparison for P, B North and F. Preserve original values and Google
  reports. See the [diagnosis](tmp/tasks/sensors/co2-offset-2026-11-12/README.md).

- [/] SKIP: Exact installed-timer readbacks are needed. Diagnose unequal report counts hidden
  by nearly complete hourly coverage. Add shared observation-count tables to both report paths
  and preserve existing values and quality exclusions. All 17,911 selected public values match
  retained archive reports. All three sink ledgers are complete for that cohort. Frame counters
  contain 6,199 unobserved positions. Fresh gateway controls and dated received-frame
  exceptions prevent a universal RF-loss claim. Exact installed-timer readback and unique
  RF-versus-forwarding attribution remain unverified. No supported setting change is
  identified. Retain count and sampling-sensitivity evidence without Google report edits. See
  the [implementation and diagnosis](tmp/tasks/sensors/report-counts-2026-11-12/README.md).

### Priority

- [/] Restore access to the existing Pacific shared-media claim for daily replication. Two West
  controls and one Pacific control fail to mount `ihv-data-cephfs` before code starts. CSI
  reports `DeadlineExceeded` and an existing operation. Pacific reports slow metadata I/O, slow
  requests and unavailable placement groups. Ceph filesystem administration reads are denied.
  Preserve the original claim identity, settings and data. Qualify its mount and in-place copy
  before activating the prepared daily schedule. See the
  [native evidence](tmp/tasks/storage/ihv-data-east-mirror-20261117/pacific-mount-blocker.json).

- [ ] Diagnose historical Timescale range reads that exceed the five-second SQL deadline.
      Compare the old hourly scan with passing exact-primary-key probes before selecting a
      query or index change. Preserve source data, active ingestion, readiness and current
      limits. The bounded historical repair uses exact identities and does not qualify general
      scan performance. See the
      [retained scan failure](tmp/tasks/sensors/timescale-history-repair-20261117/README.md).

- [x] Recover the failed CVAT Central backend backup from November 18. Bound exact
      self-redirect reads and reconcile uncertain retention deletes against the selected object
      version. The native producer passes. A separate reader verifies both complete versions
      and owner-only ACLs. All four anonymous reads are denied. The daily Central producer uses
      the reviewed immutable code. Preserve its source claim, schedule and 900-second limit.
      Application restore remains unqualified. See the
      [recovery evidence](tmp/tasks/k8s/health-recovery-2026-11-18/README.md).

- [x] Recheck the COLMAP GPU-fallback assertion from the sensor repair's full suite. All three
      unchanged rejection cases pass without altered inputs, environment policy or assertions.
      Close this occurrence as unreproduced, with cause unknown. Preserve the failed aggregate
      receipt and require the sensor repair's complete gate to pass separately. See the
      [bounded recheck](tmp/tasks/dev/colmap-fallback-check-20261117/README.md).

<!-- working-on: Qualify consistent alert state across both public Prometheus replicas. -->

- [/] Qualify consistent alert state across both public Prometheus replicas. The email bridge
  now reads both named replicas and combines firing alerts by logical identity. Recovery
  requires readable rule state from both replicas. A separate 21-sample public Thanos window
  fails consistency qualification, so it is not selected. Shared monitoring workload reads and
  deployment writes remain denied. Repair the shared service through its monitoring owner.
  Preserve rules, routing and notification state. See the
  [current evidence](tmp/tasks/k8s/health-recovery-2026-11-18/README.md).

<!-- working-on: Qualify retained Job logs and unpublished checkpoints before further cleanup. -->

- [/] Qualify retained Job logs and unpublished checkpoints before further cleanup. Preserve 31
  encrypted Pod archives and 23 available current streams. Ten current execution streams remain
  missing. All 33 absent previous streams have zero recorded restarts. Four other Pods were
  absent before export. Publish all nine selected checkpoint candidates with private
  exact-version readbacks. Preserve 120 persisted log files in a verified private archive.
  Their paths do not yet prove execution identity. The one default S3 log bundle contains
  unavailable-log errors. Keep the original Jobs, Pods, claims and data. See the
  [gap classification](tmp/tasks/k8s/retained-log-checkpoint-qualification-2026-11-17/log-gap-classification.json),
  [path map](tmp/tasks/k8s/retained-log-checkpoint-qualification-2026-11-17/persisted-log-job-path-map.json)
  and
  [publication](tmp/tasks/k8s/checkpoint-publication-manifest-2026-11-17/publication-qualified.json).

<!-- working-on: Review the next node exclusion deadlines before November 18 and November 22 UTC. -->

- [/] Review the next node exclusion deadlines before November 18 and November 22 UTC. Keep the
  Central hold on `gp-argo.usd.edu` and the Splat GPU hold on `ry-gpu-08.sdsc.optiputer.net`.
  Current reads find no Pods on either node in the two project namespaces. Direct node reads
  are denied. Neither original workload has a verified successful control. Preserve both
  exclusions and review dates. Node administration remains outside tenant scope. See the
  [current check](tmp/tasks/k8s/node-deadline-review-2026-11-17/decision-pending.json).

- [/] SKIP: Central deployment identity and escaped stored-value access remain unavailable.
  Match the actual backend, database and parser before activating the prepared CSV adapter. The
  pinned-source candidate passes all 54 upstream and regression tests plus the full race run. A
  native nine-value Flux fixture preserves string bytes, native types, metadata and nanosecond
  timestamps through the real Go client. Require exact central source-record comparisons and
  deployed readback. Preserve source text and local values. See the
  [adapter qualification](tmp/tasks/dev/central-csv-adapter-2026-11-15/README.md).

- [/] SKIP: The goals-stream cutoff needs service-side route and backend evidence. Independent
  H02A and workstation clients receive HTTP 200 and 882 bytes, then fail about 60 seconds after
  headers on both HTTP/1.1 and HTTP/2. HTTP/2 reports INTERNAL_ERROR. Changing protocol or user
  agent does not fix the reproduced failure. A shared service idle cutoff is a candidate, but
  the deployed proxy and backend remain unidentified. Inspect effective timeouts and correlate
  service logs before selecting a repair. Preserve local deadlines, retry behavior, rules and
  the qualified image. Require a sustained idle stream and actual subsequent goal delivery
  after repair. See the
  [protocol and client controls](tmp/tasks/dev/scheduler-http2-2026-11-16/README.md).

- [/] SKIP: The Pacific scratch filesystem fails to mount read-only. A fresh inspection Pod
  attaches the volume, but CSI MountDevice returns DeadlineExceeded and an existing-operation
  error. The inspection code never starts, so no fresh file inventory is available. The owned
  Pod is removed and the claim UID, full spec and Bound state are preserved. Keep the retained
  data and recovery hold. Reconcile the filesystem mount failure before another inspection. The
  prior three attachment warnings do not establish file contents or active use. Reconcile the
  November 16 critical attachment alert for `map-direct-odm-scratch` without deleting retained
  data. See the
  [alert audit](tmp/ihv-health-evidence/health-alert-audit-20261116/audit-summary.json),
  [native mount attempt](tmp/tasks/storage/scratch-inspection-2026-11-15/README.md) and
  [earlier warning recheck](tmp/tasks/dev/four-blockers-2026-11-15/scratch-report.md).

### Maintenance

## Deferred

- [/] SKIP: A selected recovery journal and native activation proof remain unqualified. Qualify
  direct-ODM recovery after historical catalog reconciliation. No matching Job or scratch
  consumer is active. Select a digest-bound journal and verify native bytes, geometry, coverage
  and exclusive publication before activation. Preserve the recovery hold. Follow the
  [maintained recovery owner](ingestion/README.md#publish-verified-recovery-cogs) and
  [fresh audit](tmp/tasks/dev/skip-wait-audit-2026-11-15-r2/README.md).
