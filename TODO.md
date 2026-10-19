# IHV - TODO Tasklist

Keep reusable development tools in `dev/`. Keep task documents, logs, and historical data in
`tmp/`. Follow the [task document lifecycle](dev/TEMPORARY_FILES.md#task-documents).

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

Sensor firmware, fleet recovery, database reliability, and analysis requirements now live in
[the sensor tracker](sensors/TODO.md). Keep sensor-specific updates there.

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

## Pending Tasks

### Priority Tasks

- [ ] Complete the [sensor follow-up tasks](sensors/TODO.md), including firmware qualification,
      fleet recovery, database reliability, and dashboard analysis.

### Maintenance Tasks

- [x] Refactor the Splat scripts, templates, and related code to be fully parameterized and
      reusable. Remove hard-coded project, deployment, storage, image, path, and resource
      values. Pass those inputs through explicit parameters and shared configuration. Reuse
      canonical helpers and align module ownership, naming, and caller interfaces with the
      current codebase. Cover context preparation, archive uploads, scene submission, image
      builds, and their callers. Include the uploader's configured Job and ConfigMap names.
      Preserve existing behavior, resource guards, diagnostics, and cancellation semantics.
      Test multiple configurations and prove that scoped operations preserve unrelated
      resources. The review-image pipeline keeps direct AWS CLI uploads through the canonical
      archive uploader.
  - Complete shared configuration ownership for context preparation, native Job policy, scene
    settings, upload images and paths, and maintained callers. Preserve required-input failures
    and stage ordering. Keep native image publication and real scene qualification open in
    [the Splat tracker](splat/TODO.md). Retain the scene resource controls in the
    [scene record](tmp/tasks/splat/scene-resource-configuration-2026-10-17/README.md), artifact
    upload controls in the
    [upload resource record](tmp/tasks/splat/artifact-upload-resources-2026-10-18/README.md),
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

- [x] Configure integration tests to use PostgreSQL 18 and remove the broken local PostgreSQL
      14 installation. Share server and SQL-client tool selection. Verify automatic discovery
      without an environment override. Preserve existing database data.

- [ ] Qualify paired runtime and delivery-archive updates for the fourteen CronJob consumers
      with missing archive settings. Compare the Prometheus bridge runtime separately. Audit
      the installed external cluster monitor and local archive watchdog. Preserve notification
      transitions, outboxes, workloads, and retained evidence. Use isolated failure/recovery
      controls with SMTP acceptance and archive readback. Do not count the sorter's
      wrapper-only init as a sender-runtime update. Qualify pinned diagnostic images before
      reuse. See the
      [consumer audit](tmp/tasks/k8s/failure-alert-consumer-audit-2026-10-18/README.md).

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

- [/] Reconcile the retained Map timeline-5 histories before retiring their original claims.
  Preserve `map-postgis-east-1`, `map-postgis-east-1-wal`, `map-postgis-pacific-1`, and
  `map-postgis-pacific-1-wal`. Their Pods are stopped and absent. Their old Clusters remain
  fenced and paused. Keep all four claims detached and retain the current timeline-6 copies and
  their current descendants. Audit history beyond the primary fork before claim reuse or
  deletion. October 19 confirms the original claim UIDs and specifications. Timeline 7 retains
  the timeline-5 fork at `2A/440908E8` and timeline-6 fork at `2F/170000A0`. Unique timeline-5
  history remains unexamined. See the
  [four-service record](tmp/tasks/k8s/four-service-recovery-2026-10-12.md).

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
  October 19 confirms retained fences and claims. The named legacy Pods remain absent.
  Original-host process stop and storage isolation remain unproven. No retirement is authorized
  from Pod absence. See the
  [cleanup checkpoint](tmp/tasks/storage/cleanup-recovery-2026-10-19/README.md).

- [/] Reconcile recovered legacy Pacific files and verify mirror repair. October 9 fresh
  read-only mounts and directory reads pass for the original media, CVAT backend, ODM scratch,
  and legacy Dagster claims. The reader runs as UID/GID 1000 on West compute. All 25 original
  backend files pass complete hash reads. A complete 23,185-byte media file matches
  authenticated West S3 bytes and SHA-256. The H4 memory log is recovered with verified length
  and SHA-256. Source inventories, mirror repair, and safe consumer resume decisions remain
  open. Keep the active West cutovers and original claims. See the
  [October 9 verification](tmp/tasks/storage/recovery/task-status-verification-2026-10-09.md).
  October 19 completes the backend-file comparison. All 25 retained files match West through
  full SHA-256 reads, totaling 23,660,442 bytes. The source stays unchanged across a second
  inventory. Media inventory, mirror repair, and coordinated application restore remain open.
  See the [cleanup checkpoint](tmp/tasks/storage/cleanup-recovery-2026-10-19/README.md).

<!-- working-on: Reconcile retained Central Dagster history against the recovered West and East copies. -->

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
  [inventory record](tmp/tasks/storage/central-dagster-history-2026-10-10.md). October 19
  hashes all 53 Central review records, both audit logs, approval, and latest summary. These
  match Pacific. Approval and summary also match active West. Descriptor traversal rejects
  linked parents and files. Selected catalog and direct-ODM history reads exceed their fixed
  25-second bounds. Keep complete history parity open. Use independently bounded partitions
  with an explicit coverage ledger before another full comparison. Preserve the original
  142-file snapshot and approval. See the
  [cleanup checkpoint](tmp/tasks/storage/cleanup-recovery-2026-10-19/README.md).

### Deferred Tasks
