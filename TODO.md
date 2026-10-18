<!-- working-on: Verify all 26 default-branch image publications after correcting the healthy GPU upload timeout. -->
<!-- working-on: Refactor the Splat scripts, templates, and related code to be fully parameterized and reusable. -->

# IHV - TODO Tasklist

Keep reusable development tools in `dev/`. Keep task documents, logs, and historical data in
`tmp/`. Follow the [task document lifecycle](tmp/README.md#task-documents).

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- Upgrade SDI-12-LS-US915-1, -2, and -3 from recorded firmware 1.2.0 to 1.3.2, the latest
  public release verified on 2026-10-16. See the
  [firmware audit](tmp/tasks/sensors/dragino-firmware-audit-2026-10-16/README.md). Use the
  genuine Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool, upgrading one device at
  a time with configuration backup and rollback readiness.
  - Configure those three upgraded SDI nodes. Enable synchronized datalog, status reporting,
    and PNACKMD=1; verify device ACKs, status packets, confirmed uplinks, empty queues, and a
    recent locally stored record.

- `EM300-DI` is a device outside the IHV project scope. Retain its existing audit evidence and
  tooling until it is retired, but do not schedule further source reconciliation or recovery
  work. Remove the device and its remaining integration and inventory entries in a future
  legacy-device retirement.

- Resolve the four SE0X-LS devices. Their deployed 1.0.0 firmware has no documented history
  protocol. Obtain a vendor-supported firmware/protocol and validate it. Undocumented Dragino
  commands should not be tried on the live fleet.

- Resolve the two SenseCAP S2103 devices. The S2107 offline 0x7f protocol does not apply to
  S2103. Obtain an explicit supported firmware/storage contract.

- The RAK seismic prototype is inactive, pending future deployment. Exclude it from
  active-fleet delivery, RF-loss and recovery completion criteria. Configure its current
  credentials, verify joining and telemetry, and validate persistent buffering before
  deployment.

- Add gateway-level protection for devices that cannot buffer. Commission a second,
  independently powered and connected gateway with overlapping RF coverage.

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

- investigate potential for using the solar radation measurements from atmos to adjust the
  temperature readings from the other sensors that are in direct sunlight part of the day
  (mainly the em500s)

## Pending Tasks

### Priority Tasks

- [/] Verify all 26 default-branch image publications after correcting the healthy GPU upload
  timeout. Require successful CI jobs, immutable image receipts for the intended commit,
  correct native Job UIDs, terminal native Jobs, and no active owned Pods. Preserve timeout and
  cancellation cleanup, failure history, and application capacity. Replace a superseded run
  only after the reviewed fix and replacement pipeline are concrete. See the
  [publication budget record](tmp/tasks/dev/mcp-publish-budget-2026-10-17/README.md).
  - Complete the
    [full matrix verification](tmp/tasks/dev/image-pipeline-matrix-2026-10-17/README.md).
  - Verify native STT publication after resolving NeMo and adapter pins together. Preserve the
    original dependency conflict. See the
    [STT record](tmp/tasks/dev/stt-dependency-resolution-2026-10-17/README.md).
  - Correct the unavailable Alpine age package revision in the Alert Audit Backup image.
    Preserve both original native build failures and verify the rebuilt image. See the
    [package revision record](tmp/tasks/dev/alert-audit-package-revision-2026-10-17/README.md).
  - Diagnose the Collectors manifest read timeout after successful native publication. Retain
    the original completed Job and registry probe failure before claiming repair. See the
    [manifest timeout record](tmp/tasks/dev/collectors-manifest-timeout-2026-10-17/README.md).
  - Complete the namespace inventory budget correction and verify it through the full matrix.
    Preserve the original inventory failures, full ownership checks, and cancellation bounds.
    See the [inventory record](tmp/tasks/dev/ci-inventory-timeout-2026-10-17/README.md).

Prioritize blocked services, data integrity, active migrations, and failover. Keep recovered
failures with current service impact in Maintenance Tasks. Archive recovered transient
investigations with evidence and reopening criteria. Keep retirement and inactive legacy
resources in Cleanup and Recovery. Return an investigation to Priority Tasks if it identifies a
current service blocker.

- [x] add a push pipeline that builds images whose build inputs changed, using any existing
      native Nautilus workflow and content-based tags. publish images without deploying them,
      so they can be reviewed
  - The protected default-branch pipeline is active for 26 native-builder images on project
    runner 2458. Operations publication and separate unchanged-input reuse pass. Cancellation
    and timeout checks leave the original native Jobs terminal with no active owned Pods. Both
    review axes and the full repository gate pass. No application image is deployed. See the
    [completion record](tmp/tasks/dev/image-push-pipeline-finish-2026-10-16/README.md).

### Notebook Tasks

- [ ] Diagnose the intermittent 60-second notebook execution timeout in the full test gate. The
      October 16 gate fails `test_notebook_runs_all_cells_and_writes_charts[True]` after 4,297
      passes and thirty skips. The exact unchanged case then passes in 40.13 seconds. Host load
      is high, but its causal role is unproved. Keep the deadline and assertions. Capture stage
      timings and a repeatable failure before claiming repair. See the
      [timeout record](tmp/tasks/sensors/NOTEBOOK_EXECUTION_TIMEOUT_2026-10-16.md).
  - October 17 normal-access controls pass in 15.73 and 16.90 seconds. Retain the new cell
    timings and reviewed scratch-tool patch. Restricted font-cache timeouts do not explain the
    original gate failure. Keep this investigation open. See the
    [timing record](tmp/tasks/sensors/notebook-execution-timeout-2026-10-17/README.md).

### Maintenance Tasks

- [x] Publish Dragino development records in their GitLab repositories and link them from IHV
      documentation. See the [development index](sensors/DRAGINO_DEVELOPMENT.md). Full
      configuration and USB qualification remain in the
      [reader TODO](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/la66-config-capture/TODO.md).

- [ ] Reconcile the older Apogee SDI-6 alias with the new SDI-12-LS-US915-6 inventory identity.
      Preserve historical measurements, firmware records and credentials by DevEUI. See the
      [bench record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/la66-config-capture/docs/validation/2026-10-17-la66-bench.md).

- [ ] Diagnose the intermittent three-second Job-watcher test timeout in the full repository
      gate. The October 16 gate fails
      `test_wait_job_finishes_and_reaps_both_condition_watchers[failed]` after 5,217 passes and
      38 skips. The exact unchanged case then passes alone in 0.38 seconds. Keep its deadline
      and assertions. Capture watcher startup and cleanup timings under failing conditions
      before claiming repair. See the
      [verification record](tmp/tasks/k8s/terminal-pod-waiting-alerts-2026-10-16/README.md).
  - The October 17 backup image gate also fails in the `observer-error` case after 5,284 passes
    and eight skips. Keep the deadline and assertions. Retain this new occurrence in the
    [package revision record](tmp/tasks/dev/alert-audit-package-revision-2026-10-17/README.md).
  - The pipeline finish check also fails in the `observer-killed` case, then passes unchanged.
    Retain both logs in the
    [pipeline record](tmp/tasks/dev/image-push-pipeline-finish-2026-10-16/README.md).

- [x] Skip deployment of the terminal-Pod waiting-alert change at the user's request on
      October 16. Retain the tested candidate and evidence for reference. The shared live rule
      remains unchanged. No deployment or operator request is pending. See the
      [verification record](tmp/tasks/k8s/terminal-pod-waiting-alerts-2026-10-16/README.md).

- [ ] Diagnose intermittent tenant `kubectl exec` timeouts during the October 16 closeout.
      Initial calls exceed 40-60 seconds while API reads, logs, and public HTTP reads pass.
      Later default and alternate transport controls both pass SQL checks. The cause remains
      unknown. Capture transport and authentication timings with client 1.34.12 and server
      1.34.11. Keep TLS verification and tenant permissions unchanged. See the
      [refresh evidence](tmp/tasks/sensors/influx-underutilization-2026-10-16/evidence/closeout-refresh.json).

- [ ] Qualify the Timescale SQL readiness probe under its approved 100m CPU quota. The quota
      produces a high CFS throttled-period ratio. All six initial measured probes succeed in
      0.29-0.39 seconds against the three-second deadline. Retain the 900m writer allocation,
      SQL login checks, and role guards. Measure sustained throttled time, probe latency, and
      behavior under heavier SQL load. Treat deadline misses or readiness failures as
      escalation triggers. Assess any resource rebalance separately and obtain availability
      approval before another writer interruption. See the
      [capacity record](tmp/tasks/sensors/influx-underutilization-2026-10-16/README.md).

- [ ] Prevent recurrence of invalid Timescale PGDATA permissions. The October 16 writer outage
      clears after a guarded directory-only change from mode `2770` to `0750`. Identify the
      permission writer through tenant-owned evidence. Preserve PVC contents, ownership, SQL
      readiness, and role guards. Test the supported restart and mount path before claiming
      prevention. See the
      [recovery record](tmp/tasks/sensors/influx-underutilization-2026-10-16/README.md).

- [x] Investigate Influx-related low utilization and correct excess reservations or blocked
      work. API and SQL probe changes release 3 CPUs and 4032 MiB while retaining every
      replica. Repair invalid Timescale directory permissions and verify SQL, bridge progress,
      regional streaming, and watchdog checks. The user approves the writer resize, and the
      replacement is Ready. CPU underuse alerts clear. Keep database cache, failover capacity,
      and the separate permission-drift prevention task. See the
      [capacity and recovery record](tmp/tasks/sensors/influx-underutilization-2026-10-16/README.md).

- [ ] Diagnose intermittent scene-submitter test timeouts at the existing 20-second bound.
      Original-source controls time out during high host load. The unchanged default scene
      control then passes in 20.29 seconds overall. Keep the deadline and assertions. Capture
      stage timings and a repeatable cause before claiming repair. The prepared artifact-upload
      slice still needs focused validation, the full gate, and both reviews. See the
      [upload resource record](tmp/tasks/splat/artifact-upload-resources-2026-10-17/README.md).

- [ ] Add safe database connection diagnostics to the scheduled CVAT coordinated backup. Record
      the error category, SQLSTATE, node, and timestamps without raw connection details or
      credentials. Preserve verified TLS, expected writer identity, idle queues, read-only
      source mounts, source-change checks, and the original failed Job. A successful retry does
      not prove the cause or repair of the October 17 connection error. See the
      [recovery record](tmp/tasks/storage/recovery/cvat-backup-recovery-2026-10-17/README.md).

- [/] Refactor the Splat scripts, templates, and related code to be fully parameterized and
  reusable. Remove hard-coded project, deployment, storage, image, path, and resource values.
  Pass those inputs through explicit parameters and shared configuration. Reuse canonical
  helpers and align module ownership, naming, and caller interfaces with the current codebase.
  Cover context preparation, archive uploads, scene submission, image builds, and their
  callers. Include the uploader's configured Job and ConfigMap names. Preserve existing
  behavior, resource guards, diagnostics, and cancellation semantics. Test multiple
  configurations and prove that scoped operations preserve unrelated resources. The
  review-image pipeline uses direct AWS CLI uploads while this refactor remains open.
  - Continue shared configuration ownership through context preparation, remaining native Job
    policy, remaining scene settings, upload resources, and remaining callers. Qualify
    configured native image builds and scene operations before closing the refactor. Preserve
    required-input failures and stage ordering. Retain the scene resource controls in the
    [scene record](tmp/tasks/splat/scene-resource-configuration-2026-10-17/README.md),
    helper-image controls in the
    [helper record](tmp/tasks/splat/image-build-helper-images-2026-10-17/README.md), resource
    controls in the
    [resource record](tmp/tasks/splat/image-build-resources-2026-10-17/README.md) and naming
    controls in the [naming record](tmp/tasks/splat/image-build-names-2026-10-17/README.md),
    tenant-profile controls in the
    [profile record](tmp/tasks/splat/image-build-configuration-2026-10-17/README.md) and the
    contracts in the
    [upload slice record](tmp/tasks/splat/build-context-parameterization-2026-10-17/README.md)
    and
    [executor slice record](tmp/tasks/splat/executor-image-parameterization-2026-10-17/README.md).

- [ ] Verify all paths and links in [the firmware guide](sensors/FIRMWARE.md). Confirm the S3
      app prefix contains the complete rebuilt bundle. Check vendor download targets, document
      anchors, and repository links. Record retrieval results and correct any broken paths.

- [ ] Diagnose the intermittent ten-second TLS CLI startup timeout in the full repository gate.
      The October 16 frozen gate fails
      `test_cli_tls_only_omits_map_metrics_without_losing_health[False]` after 3,348 passes.
      The unchanged normal-access control passes in 6.46 seconds. A sandbox control instead
      denies loopback binding. Keep the deadline and assertions. Capture startup timing under
      failing conditions before claiming repair. See the
      [validation record](tmp/tasks/map/odm-independent-profile-2026-10-16/README.md).

- [x] Recover the October 15 nightly S3-to-CephFS mirror. Clear only the verified orphan Lease,
      retain replaced files, and check both source prefixes. Require native Job success, Lease
      release, and current failure-alert recovery. Preserve the original failed Job.
  - Native recovery succeeds at 19:15:56 UTC. The intake cohort has 648,188 matched keys, and
    the sorted cohort has 242,894. All containers exit zero, the Lease is absent, and current
    mirror alerts are clear. Original claim and failed Job identities remain. See the
    [recovery record](tmp/tasks/storage/s3-mirror-recovery-2026-10-15/README.md).

- [x] Qualify the next natural S3-to-CephFS mirror at October 16 02:00 UTC. Verify the scoped
      host exclusion, actual claim mount, full native completion, Lease release, fresh success
      time, and inactive failure alerts. Preserve the October 15 failures and retained backups.
  - Native completion at 02:54:45 UTC passes all acceptance checks. Both retained backups and
    six cohort proof files keep their hashes. The original failed Job is now absent, with its
    archived state retained. See the
    [acceptance record](tmp/tasks/storage/s3-mirror-natural-2026-10-16/README.md).

- [ ] Restore and qualify SMTP failure alerts in the S3-to-CephFS mirror runtime. The October
      15 failure path reports that Python is absent and skips SMTP. Preserve the S3 diagnostic
      upload and Prometheus alerts. Use the native image build and a controlled failure test
      before claiming SMTP delivery. See the
      [recovery record](tmp/tasks/storage/s3-mirror-recovery-2026-10-15/README.md).

- [ ] Qualify the next naturally scheduled East Dagster artifact backup after the report-race
      fix. Check the October 14 04:13 UTC run for complete checksum verification, a new
      receipt, preserved version history, and inactive failure/freshness alerts. Keep the
      18-hour deadline and existing resource bounds. See the
      [recovery](tmp/tasks/k8s/stack-repair-2026-10-13/README.md).

- [/] Review the scoped CVAT autoscaler exclusion after node quarantine clears. Preserve
  `k8s-haosu-18.sdsc.optiputer.net` in this profile until normal client and workload controls
  qualify it. The October 12 run times out before the node enters self-remediation and
  out-of-service quarantine. Do not bypass taints or infer recovery from Ready=True. Retain
  deadline, active-import, credential, and resource guards. Keep unrelated build exclusions.
  October 13 readback still shows both quarantine taints. Normal client and workload checks
  remain blocked. Review by October 19. See the
  [current review](tmp/tasks/k8s/cvat-node-review-2026-10-13.md) and
  [investigation](tmp/tasks/k8s/alert-reconciliation-2026-10-12.md).

- [ ] Support public S3 diagnostics when `wait_job.sh` runs outside the cluster. Its bounded
      build observer cannot upload through the cluster-only endpoint. Preserve its local bundle
      and reconcile the original native Job after an observer timeout. Do not repeat
      preparation.

- [ ] Audit late-reading coverage in the InfluxDB to TimescaleDB mirror. The October 12 health
      recovery qualifies native counts with independent native queries. Its SQL comparison
      excludes unknown device IDs and uses a different mirror checkpoint, so it does not prove
      historical parity. Account for those differences and delayed writes before deciding
      whether a separate historical mirror repair is needed. Preserve both count tables and
      source data. See the
      [health recovery record](tmp/tasks/sensors/influxdb/primary-health-2026-10-12.md).

- [ ] Qualify direct-ODM recovery activation after the historical catalog reconciliation.
      Preserve the original 45-candidate approval and 142-file snapshot. Resolve the
      [H4 validity and completion hold](tmp/tasks/map/DEC16_H4_COG_RECONCILIATION.md) through
      the existing [Map recovery task](map/TODO.md). Qualify a separate recovery manifest
      against explicit product identities, audit-backed aliases, distinct alternate products,
      and retired views. Require negative checks for missing, wrong-source, draft, ambiguous,
      and retired products. Keep the original restore verifier strict. Prove exclusive worker
      ownership before any activation. Do not reactivate the historical approval or infer H4
      completion from its public object. See the
      [reconciliation record](tmp/tasks/storage/recovery/odm-catalog-reconciliation-2026-10-07.md).

### Cleanup and Recovery

- [ ] Reconcile the retained Map timeline-5 histories before retiring their original claims.
      Preserve `map-postgis-east-1`, `map-postgis-east-1-wal`, `map-postgis-pacific-1`, and
      `map-postgis-pacific-1-wal`. Their Pods are stopped and absent. Their old Clusters remain
      fenced and paused. Keep all four claims detached and retain the current timeline-6
      copies. Audit any history beyond the new primary fork before claim reuse or deletion. See
      the [four-service record](tmp/tasks/k8s/four-service-recovery-2026-10-12.md).

- [/] Retire quarantined legacy database and gateway resources after their hosts return. For
  `thingsboard-native-postgres-3`, verify process stop and retained-object state before
  cleanup. Preserve its fence, Pod, and two bound PVCs. For gateway Pod
  `thingsboard-native-gateway-55b4cbc68b-xdlvv` on `nautilus1.sox.net`, verify process stop
  before normal deletion. Preserve storage. For `map-postgis-west-1` on
  `cph-blade12.humboldt.edu`, prove shutdown or storage isolation before reuse. Preserve its
  claims, wildcard stop request, and client quarantine. Reconcile history beyond the retained
  replica checkpoint. Never route clients to its stale timeline. React to host recovery or
  required claim reuse; do not poll unavailable hosts or use forced deletion. Original
  requirements and evidence remain in the
  [closeout record](tmp/tasks/storage/recovery/backlog-closeout-2026-10-10.md). October 11
  retires the verified-stopped replacement Map Pod on Las Vegas through normal guarded
  deletion. Pause legacy reconciliation while retaining the controller, wildcard fence,
  quarantine, and both claims. All 52 claim identities and specifications remain unchanged.
  This replacement is not the original Humboldt Pod. Original-host process stop, storage
  isolation, and history reconciliation remain open. ThingsBoard Pod absence provides no
  process-stop proof. Do not retry the failed health-gated hibernation unchanged. See the
  [retirement record](tmp/tasks/storage/recovery/quarantined-controller-retirement-2026-10-11.md).

- [/] Reconcile recovered legacy Pacific files and verify mirror repair. October 9 fresh
  read-only mounts and directory reads pass for the original media, CVAT backend, ODM scratch,
  and legacy Dagster claims. The reader runs as UID/GID 1000 on West compute. All 25 original
  backend files pass complete hash reads. A complete 23,185-byte media file matches
  authenticated West S3 bytes and SHA-256. The H4 memory log is recovered with verified length
  and SHA-256. Source inventories, mirror repair, and safe consumer resume decisions remain
  open. Keep the active West cutovers and original claims. See the
  [October 9 verification](tmp/tasks/storage/recovery/task-status-verification-2026-10-09.md).

- [/] Reconcile retained Central Dagster history against the recovered West and East copies.
  The October 10 read-only reader mounts all three original claims. Its first attempt exits 1
  on a nonregular entry. The corrected original Job fails at its fixed 750-second deadline with
  zero retries. A verified partial prefix retains 8,239 Central metadata records. No complete
  inventory, safe destination containment, or content parity qualifies. Preserve all current
  files and claims. Defer further reads until a bounded complete method is ready. Do not
  restart either reader or begin a node investigation from this result. Obtain complete Central
  coverage only for required Dagster service state. Historical report outputs and logs do not
  require independent mirrors. Preserve existing files while qualifying required state
  recovery. See the
  [inventory record](tmp/tasks/storage/central-dagster-history-2026-10-10.md).

### Deferred Tasks
