# IHV - TODO Tasklist

Keep reusable development tools in `dev/`. Keep task documents, logs, and historical data in
`tmp/`. Follow the [task document lifecycle](dev/TEMPORARY_FILES.md#task-documents).

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- Upgrade SDI-12-LS-US915-1, -2, and -3 from recorded firmware 1.2.0 to 1.3.2, the latest
  public release verified on 2026-10-16. See the
  [firmware audit](tmp/tasks/sensors/dragino-firmware-audit-2026-10-16/README.md). Use the
  genuine Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool, upgrading one device at
  a time with configuration backup and rollback readiness.
  - [ ] Qualify full decoded configuration capture on bench SDI-12, SE01 and SE0X sensors
        before updating the fleet. The normal app reads 1,408 bytes. The diagnostic profile
        captured all internal flash on SDI-12 sensor B1F0. Map the remaining fields and qualify
        nondefault SDI tables, other models and recovery before fleet upgrades. See the
        [full-flash qualification](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-full-flash.md).
  - [ ] Reconcile the older Apogee SDI-6 alias with the new SDI-12-LS-US915-6 inventory
        identity. Preserve historical measurements, firmware records and credentials by DevEUI.
        See the
        [bench record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/la66-config-capture/docs/validation/2026-10-17-la66-bench.md).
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

- [x] Verify all 26 default-branch image publications after correcting the healthy GPU upload
      timeout. Pipeline 89475 qualifies all 26 receipts at `b30ce520`. Native UID, completion,
      owned-Pod, and workload preservation checks pass. Retain the original failures and all
      qualification evidence in the
      [matrix record](tmp/tasks/dev/image-pipeline-matrix-2026-10-17/README.md).

### Maintenance Tasks

- [x] Publish Dragino development records in their GitLab repositories and link them from IHV
  documentation.
  - Publish the final firmware guide, development index and project records through
    [IHV MR !2](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/merge_requests/2), branch
    `docs/dragino-android-tools-20261017`. Verify the remote files before closing this task.
    GitLab's internal pre-receive API returned HTTP 500 and blocked the last push. The
    [component qualification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-full-flash.md)
    is published. Keep raw captures and credentials outside Git.

- [x] Review the moved Downloads artifacts under `tmp/`. Delete 5,900 stale copies and caches,
      totaling about 910 MB. Retain unique and cited recovery evidence. Promote required
      fixtures, the runtime image input, and maintained workspace policy. Untrack all 1,432
      temporary entries and ignore the entire scratch tree. See the
      [review record](tmp/tasks/dev/tmp-triage-2026-10-17/README.md).

- [x] Diagnose the intermittent three-second Job-watcher test timeout in the full repository
      gate. Correct the fixture's partial PID-file write. All seven current unchanged watcher
      cases pass. Close the nonreproducing timing issue under the current user instruction,
      with its cause unproven. Preserve the original deadlines, assertions, and failure history
      in the
      [maintenance record](tmp/tasks/k8s/maintenance-during-publication-2026-10-17/README.md).

- [x] Diagnose intermittent tenant `kubectl exec` timeouts during the October 16 closeout. Both
      current transport controls pass. Close the transient issue with its cause unproven. See
      the
      [maintenance record](tmp/tasks/k8s/maintenance-during-publication-2026-10-17/README.md).

- [ ] Qualify the Timescale SQL readiness probe under its approved 100m CPU quota. The quota
      produces a high CFS throttled-period ratio. All six initial measured probes succeed in
      0.29-0.39 seconds against the three-second deadline. Retain the 900m writer allocation,
      SQL login checks, and role guards. Measure sustained throttled time, probe latency, and
      behavior under heavier SQL load. Treat deadline misses or readiness failures as
      escalation triggers. Assess any resource rebalance separately and obtain availability
      approval before another writer interruption. See the
      [capacity record](tmp/tasks/sensors/influx-underutilization-2026-10-16/README.md).
  - A twenty-hour natural-load window records about 14,400 successful probes and zero failures.
    All observed latency fits the one-second histogram bucket. Writer demand stays low, so
    heavier-load qualification remains open. See the
    [maintenance record](tmp/tasks/k8s/maintenance-during-publication-2026-10-17/README.md).

- [ ] Prevent recurrence of invalid Timescale PGDATA permissions. The October 16 writer outage
      clears after a guarded directory-only change from mode `2770` to `0750`. Identify the
      permission writer through tenant-owned evidence. Preserve PVC contents, ownership, SQL
      readiness, and role guards. Test the supported restart and mount path before claiming
      prevention. See the
      [recovery record](tmp/tasks/sensors/influx-underutilization-2026-10-16/README.md).

- [ ] Diagnose intermittent scene-submitter test timeouts at the existing 20-second bound.
      Original-source controls time out during high host load. The unchanged default scene
      control then passes in 20.29 seconds overall. Keep the deadline and assertions. Capture
      stage timings and a repeatable cause before claiming repair. The prepared artifact-upload
      slice still needs focused validation, the full gate, and both reviews. See the
      [upload resource record](tmp/tasks/splat/artifact-upload-resources-2026-10-17/README.md).

- [x] Add safe database connection diagnostics to the scheduled CVAT coordinated backup. Native
      failure logs contain category, SQLSTATE, node, and timestamps without credentials. The
      reviewed code and node field are active. All existing backup guards remain. See the
      [diagnostic record](tmp/tasks/storage/recovery/cvat-backup-connection-diagnostics-2026-10-17/README.md).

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

- [x] Verify all paths and links in [the firmware guide](sensors/FIRMWARE.md). All 39 links
      pass. Replace the incomplete directory download with a complete archive. Full readback,
      restored file modes, the runtime link, and Mac signature verification pass. See the
      [audit record](tmp/tasks/sensors/firmware-guide-links-2026-10-17/README.md).

- [ ] Restore and qualify SMTP failure alerts in the S3-to-CephFS mirror runtime. The October
      15 failure path reports that Python is absent and skips SMTP. Preserve the S3 diagnostic
      upload and Prometheus alerts. Use the native image build and a controlled failure test
      before claiming SMTP delivery. See the
      [recovery record](tmp/tasks/storage/s3-mirror-recovery-2026-10-15/README.md).

- [x] Qualify the next naturally scheduled East Dagster artifact backup after the report-race
      fix. The October 17 run verifies 100,544 files. Receipt readback, retained version
      directories, and inactive backup alerts pass. See the
      [maintenance record](tmp/tasks/k8s/maintenance-during-publication-2026-10-17/README.md).

- [x] Support public S3 diagnostics when `wait_job.sh` runs outside the cluster. The approved
      native upload passes complete readback. The local bundle and original observer
      reconciliation remain retained. See the
      [diagnostic record](tmp/tasks/k8s/public-failure-diagnostics-2026-10-17/README.md).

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
