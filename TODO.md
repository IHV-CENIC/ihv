# IHV - TODO Tasklist

## Pending

### Urgent

- [x] Organize project folders and tests by purpose. Move 1,329 files into named owner folders
      and update callers, build inputs and links. Preserve existing test definitions and data.
      Keep the requested roots for documents and subfolders.

  Both rebuilt runtimes pass their native checks, and their source references use qualified
  images. The moved Compose file resolves to its original settings. The local Coder and MCP
  remnants contain only metadata and caches. Both reviews pass. All 6,885 Python tests pass
  with nine skips in the full repository gate. See the [layout](README.md#folder-organization)
  and [verification](tmp/tasks/repository-layout-2026-11-17/verification.json).

- [x] Isolate concurrent native build-context uploads. Use unique default names, immutable
      archive ConfigMaps and create-only Jobs. Reject existing custom names without
      replacement. Preserve local uploads, S3 destinations and workload settings. Two
      concurrent native uploads pass with exact-version S3 readback. Both reviews pass. All 26
      focused tests and 6,890 Python tests pass, with nine skips in the full gate. See the
      [verification](tmp/tasks/build-context-isolation-2026-11-17/verification.json).

- [x] Check the isolated uploader startup timeout on haosu. The retained events show 413
      seconds for image pull and waiting, beyond the original 300-second wait. A same-node
      cached-image control passes in 24 seconds. Exact-version S3 readback matches the frozen
      archive. All 1,030 protected Jobs and 80 claims retain their identities and
      specifications. Keep node exclusions and deadlines unchanged. Cold-cache startup and the
      later runtime termination error remain unqualified. See the
      [diagnosis](tmp/tasks/k8s/haosu-uploader-startup-2026-11-17/qualified.json).

- [x] Record safe S3 response identifiers for failed CVAT autoscaler log uploads. Add bounded
      HTTP status and request IDs without credentials, URLs or response bodies. Preserve the
      original error and upload behavior. All 56 focused tests and 6,874 Python tests pass,
      with nine skips in the full gate. Both reviews pass. A native HTTP 507 fixture passes,
      and two natural autoscaler runs pass after the code-reference-only update. The underlying
      intermittent upload failure remains open. See the
      [verification](tmp/tasks/k8s/failure-log-response-metadata-2026-11-17/verification.json).

- [x] Recheck the direct-ODM Python loader failure on its original node. Reproduce the
      truncated library error without data mounts or credentials. The same pinned image passes
      its West control. Exclude the node only from this resubmitter. The normal 19:32 UTC run
      passes in 17 seconds under the unchanged 120-second limit. All 40 focused tests and 6,844
      Python tests pass, with nine skips in the full gate. Both reviews pass. Keep the scoped
      exclusion for review by November 24. The underlying node fault remains unknown. See the
      [incident](k8s/monitoring/incidents/2026-11-17-odm-python-startup.md) and
      [native run](tmp/tasks/k8s/odm-python-loader-2026-11-17/natural-qualified.json).

- [x] Reconcile the weekly node-review ConfigMap with the maintained registry. Update 46
      evidence lists, add two maintained profiles and reconcile render targets. Preserve all 54
      node records, review dates, process policies and script bytes. The native read-only
      review verifies mounted hashes and passes in 11 seconds under the original 120-second
      limit. Both reviews pass. Existing holds remain active. See the
      [verification](tmp/tasks/k8s/node-review-registry-sync-2026-11-17/qualified.json).

- [x] Diagnose Central audit-backup retention redirects. Retry exact self-redirects for Central
      reads within a fixed bound. Check the exact stored version after an uncertain delete
      before repeating it. The normal 23:21 UTC run completes in 30 seconds under its unchanged
      900-second limit. Independent reads verify the private archive and receipt. All 720
      complete pairs remain, and only four policy candidates are removed. All protected prior
      versions remain. All 105 focused tests and 6,867 Python tests pass, with nine skips in
      the full gate. Both reviews pass. Restore and decryption remain unqualified. See the
      [readback](tmp/tasks/storage/alert-audit-retention-redirect-2026-11-17/independent-qualified.json).

- [x] Restore email routing for all maintained IHV database alerts and verify natural delivery.
      All 25 rules carry the routing label. All 131 focused tests and both reviews pass.
      Prometheus loads every rule with healthy evaluations. A normal bridge run records SMTP
      acceptance for the Pacific WAL-receiver alert. Detection thresholds and transition state
      are unchanged. See the
      [qualification](tmp/tasks/k8s/database-alert-routing-2026-11-16/README.md).

- [x] Recover Map PostgreSQL replication after timeline divergence. Preserve both histories and
      all 15 original claims. Restore 614 terminal runs, 37,544 Dagster events, 44,483 raw
      sensor events and 32,897 uplinks with exact readback. All three replicas stream timeline
      10 from the unchanged writer. Fresh Map alerts are clear. The frozen full gate passes
      6,802 Python tests with nine skips. Both reviews have no blockers. Service UIDs changed,
      and standalone bridges restore all six original addresses with verified TLS. See the
      [qualification](tmp/tasks/k8s/map-replication-recovery-2026-11-16/README.md).

- [x] Review retained Map regional address bridges before retirement. Keep all six original
      addresses. Eight native TLS paths pass. Cached addresses, private settings and external
      clients remain outside the source scan. The original Service UID check still fails.

  Update the paused October comment with the resource values unchanged. See the
  [review](tmp/tasks/k8s/map-address-bridge-review-2026-11-16/retention-decision.json).

- [x] Restore the Dagster upload watcher's queue-count read without exposing private
      field-capture records. A restricted function returns exact worker/STT counts. Its owner
      cannot log in. Raw-row reads and owner membership remain denied. Both services change
      only the count query.

  Two natural watcher ticks complete after readiness. All 6,809 Python tests pass with nine
  skips, and both reviews have no remaining findings. Preserve credentials, field values,
  scaling thresholds and other deployed code. See the
  [qualification](tmp/tasks/k8s/dagster-queue-count-privacy-2026-11-16/README.md).

- [x] Restore the ChirpStack East archive copy after its free-space failure. Expand the
      original claim to 100 GiB and retain its UID and bound volume. Verify every retention
      candidate before removal and independently hash all 15 new ciphertexts. Account for every
      original entry and preserve unverified original history. The original hourly copy
      succeeds with its unchanged schedule and deadline. See the
      [qualification](tmp/tasks/k8s/chirpstack-east-archive-capacity-2026-11-16/README.md).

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

- [x] Archive and remove failed audit diagnostics created in this session. Verify encrypted
      metadata and all available log responses. Remove nine temporary Job records and four
      remaining Pods with exact identity and specification guards. Preserve all prior claim
      identities and specifications. Keep original workload records and stored objects. Both
      reviews pass. Reuse the current full repository gate. See the
      [readback](tmp/tasks/k8s/owned-audit-diagnostic-cleanup-2026-11-17/cleanup-qualified.json).

- [x] Align upcoming node-review deadlines with the exclusion registry. Correct the Central
      review date to November 18. Keep the Splat GPU review date at November 22. Preserve
      exclusions and all workload qualification gates.

- [x] Create a verified checkpoint publication manifest for retained Splat runs. Publish nine
      selected files, totaling 5,332,857,771 bytes, to a new private West bucket. Verify
      complete readbacks at exact versions and reject anonymous access. Publish and verify the
      manifest last. Preserve the original claim and files. Model restore and scientific
      validity remain unqualified. Both reviews and the full repository gate pass. See the
      [contract](splat/CHECKPOINT_PUBLICATION.md) and
      [manifest locator](tmp/tasks/k8s/checkpoint-publication-manifest-2026-11-17/publication-qualified.json).

- [x] Include init-container logs in native Kubernetes failure bundles. Capture regular logs
      first so an init-log transport error preserves their artifacts. Keep capture limits and
      HTTP error artifacts. The built runtime passes native checks. Update 21 references in 17
      files and only the image fields in 13 live CronJobs. Normal bridge and deadman schedules
      pass. Both reviews have no findings. All 6,844 Python tests pass with nine skips. See the
      [qualification](tmp/tasks/k8s/init-container-log-capture-2026-11-17/native-qualified-v2.json).

- [x] Reconcile the old bridge Pod's waiting warning after its native failure. The Pod and its
      failed Job are absent before cleanup can start. Both replicas show no matching Pod or
      waiting-alert series, with fresh exporter data. The original live CronJob has a recent
      scheduled success. Make no mutation. The initial failure cause and removal actor remain
      unknown. See the
      [readback](tmp/tasks/k8s/terminal-bridge-pod-2026-11-17/native-absence.json).

- [x] Review the Kafka CPU sizing advisory against the qualified readiness headroom. Retain two
      CPUs per broker. All three original 10-second API commands pass. All 435 topics have
      three replicas in sync. The three-voter metadata quorum has zero lag. Pod UIDs, resource
      settings and probes remain unchanged. A smaller reservation is unqualified. Keep the
      advisory rule. See the
      [review](tmp/tasks/k8s/kafka-cpu-sizing-review-2026-11-17/native-qualified.json).

- [x] Recheck the direct-ODM resubmitter's deadline failure under its original bounds. The next
      scheduled Job completes in nine seconds under the unchanged 120-second limit. Both Jobs
      have identical full Pod templates and retry limits. Server-side dry run confirms their
      unchanged retention default. Close only the timeout diagnosis as unreproduced. Its
      historical cause remains unknown. Scientific results remain unqualified. See the
      [readback](tmp/tasks/k8s/odm-resubmitter-timeout-2026-11-17/native-qualified.json).

- [x] Correct the annotation-state test fixture's existing Mypy errors. Update two type
      declarations. Preserve all helper bodies and assertions. All 12 original tests and 18
      current tests pass. Direct Mypy and Ruff pass. The retry repair remains separate. See the
      [evidence](tmp/tasks/k8s/annotation-fixture-types-2026-11-17/).

- [x] Reconcile changing public alert counts with current rule state and native resources.
      Eight identical fixed-time queries return two result sets. Both Prometheus replicas serve
      the public endpoint. A brief main scrape gap also resets alert timers. Keep the scratch
      recovery hold. No runtime changes. See the
      [audit](k8s/monitoring/incidents/2026-11-17-alert-state-audit.md).

- [ ] Qualify consistent alert state across both public Prometheus replicas. Direct internal
      reads reach both replicas and match 60 pending conditions in one paired observation.
      Repeated main scrape failures still reset alert timers. Successful scrapes take 31 to 46
      seconds under a 60-second timeout. Establish sustained scrape health and matching
      fixed-time results with the monitoring owner. Preserve global rules, routing and
      notification state. Monitoring Pod and EndpointSlice reads remain denied. See the
      [native evidence](tmp/tasks/k8s/alert-state-read-retry-2026-11-17/internal-prometheus-targets.json).

- [x] Configure trusted CA discovery for local registry probes. The bundled Python 3.14
      installer restores its missing default CA file. The registry probe verifies the original
      image digest without an override. Wrong-hostname rejection and the existing Kubernetes
      identity check pass. Verification flags remain unchanged. All 6,842 Python tests pass
      with nine skips in the repaired environment. See the
      [qualification](tmp/tasks/k8s/local-python-trust-2026-11-17/tls-qualified.json).

- [x] Add bounded retries for Kubernetes alert-state reads rejected with HTTP 429. Use three
      GET attempts with one-second and two-second waits. Keep the original request timeout,
      state document and single-attempt writes. The native fault check passes in 144 seconds. A
      normal scheduled bridge run passes in 80 seconds under the original 360-second limit. All
      6,842 Python tests pass with nine skips. Both reviews have no findings. See the
      [qualification](tmp/tasks/k8s/alert-state-read-retry-2026-11-17/natural-schedule-qualified.json).

- [x] Review retained failed or retried Jobs and the failed Splat workspace reader. Account for
      all 60 prior UIDs. Preserve verified encrypted metadata and remove six terminal CronJob
      records with no Pods and newer successful runs. Both replicas show no selected Job series
      with fresh exporter data. Keep 43 other records and the separate failed reader. Eleven
      original UIDs were absent before this cleanup. Claims remain unchanged. See the
      [accounting](tmp/tasks/k8s/retained-job-owner-review-2026-11-17/final-accounting.json).

- [x] Preserve persisted log candidates from the retained run roots. Archive all 120 files,
      totaling 223,250,625 bytes, from a read-only mount. Restore every file and compare its
      checksum. Verify the private stored archive at its exact version. Anonymous current and
      version access is denied. Original files and workloads remain unchanged. See the
      [verification](tmp/tasks/k8s/retained-log-checkpoint-qualification-2026-11-17/persisted-log-archive-qualified.json).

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

- [x] Bound the full ChirpStack East archive readback as retained data grows. Verify all 150
      ciphertexts through 25 fixed batches. Each batch stays below 2 GiB and its original
      900-second deadline. Preserve the claim, read-only mounts and independent checksums. The
      final inventory matches all 300 frozen file entries. See the
      [qualification](tmp/tasks/k8s/archive-batched-readback-2026-11-16/native-run-2/qualified.json).

- [x] Restore Map STAC API readiness. Replica recovery restores its database route and ready
      endpoints. The deployment is ready. TLS-verified API requests return HTTP 200, STAC
      version 1.0.0 and seven collections. See the
      [readback](tmp/tasks/k8s/map-replication-recovery-2026-11-16/stac-public-readback-qualified.json).

- [x] Restore three ready ThingsBoard Kafka brokers. Give broker work and its existing
      readiness client two CPUs. Keep memory, heap, image, probe deadlines and durability
      settings. The probe owns its client process. All three replacement members pass natural
      readiness and the original 10-second API command. All 435 topics and 610 partitions have
      three in-sync replicas. Claims and cluster identity are preserved. See the
      [qualification](tmp/tasks/k8s/thingsboard-kafka-readiness-2026-11-16/final-native-qualified.json).

- [x] Review overdue cluster node exclusions and restore the weekly review Job. Retain all 52
      overdue exclusions with current node evidence. Preserve profile membership and the
      original workload qualification limits. The unchanged 120-second review Job succeeds in
      20 seconds. Its stale alert clears. See the
      [review](k8s/monitoring/incidents/2026-11-17-node-review.md).

- [ ] Review the next node exclusion deadlines before November 18 and November 22 UTC. Check
      the Central archive hold on `gp-argo.usd.edu` and the separate Splat GPU fault on
      `ry-gpu-08.sdsc.optiputer.net`. Preserve their current exclusions until the original
      workloads and controls qualify. The November 17 review does not extend either date. See
      the [review](k8s/monitoring/incidents/2026-11-17-node-review.md).

- [x] Restore the Map Dagster restart schedule. The original 05:00 UTC run succeeds in 82
      seconds. Both services are ready with the same images, mounts and runtime files. No runs
      are active at its start. The normal notification settings and original deadlines remain
      unchanged. The fresh success metric advances and its stale alert clears. See the
      [qualification](tmp/tasks/k8s/dagster-restart-recovery-2026-11-16/normal-schedule-qualified.json).

- [x] Reconcile retained failed experiment Jobs and reduce stale alert volume. Audit 107 failed
      or retried Jobs and the separate active workspace reader. Remove 46 terminal Job records
      with no Pods. Confirm one earlier target is already absent after its guarded request.
      Preserve verified encrypted metadata, all six data claims and the active reader. All 47
      selected names have no firing alerts. See the
      [accounting](tmp/tasks/k8s/retained-failed-jobs-2026-11-16/cleanup-results.json).

- [x] Correct the bridge deployment test fixture's existing Mypy annotation errors. Use the
      YAML mapping type for nested values. Preserve every assertion and the helper body. Direct
      Mypy, Ruff and all seven fixture tests pass. See the
      [proof](tmp/tasks/k8s/bridge-fixture-types-2026-11-16/ast-preservation.json).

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
