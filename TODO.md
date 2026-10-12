<!-- working-on: Prove Qdrant and MCP recovery routing through East and return to West. -->

# IHV - TODO Tasklist

Keep reusable development tools in `dev/`. Keep task documents, logs, and historical data in
`tmp/`. Follow the [task document lifecycle](tmp/README.md#task-documents).

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- Outage drills and waiting for natural proof are not required for recovery-task closeout under
  the user's October 12 direction. Do not create replacement tasks solely for those
  observations. Preserve actual data, credentials, and operational recovery controls. See the
  [acceptance record](tmp/tasks/storage/recovery/regional-acceptance-closeout-2026-10-12.md).

- Old Dagster report mirroring is outside the recovery scope at the user's request. Do not
  resume backfill, full historical report scans, or report mirror scheduling. Preserve existing
  objects, versions, files, and claims. Active database and service-state recovery remain in
  scope. See the
  [retirement record](tmp/tasks/storage/dagster-report-mirroring-retired-2026-10-11.md).

- Upgrade SDI-12-LS-US915-1, -2, and -3 from firmware 1.2.0 to at least 1.3.0. Use the genuine
  Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool, upgrading one device at a time
  with configuration backup and rollback readiness.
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

Prioritize blocked services, data integrity, active migrations, and failover. Keep recovered
failures with current service impact in Maintenance Tasks. Archive recovered transient
investigations with evidence and reopening criteria. Keep retirement and inactive legacy
resources in Cleanup and Recovery. Return an investigation to Priority Tasks if it identifies a
current service blocker.

- [ ] Restore InfluxDB primary health after recurring health-probe restarts. The October 12
      retry baseline already has 244 primary restarts. Its final comparison has 246 and the
      primary is not Ready. The standby stays Ready with one restart. Native events show
      `/health` readiness and liveness timeouts, then kubelet-triggered restarts. The previous
      log opens the store and HTTP listener before shutdown, with no captured panic. Compare
      bounded loopback health with a healthy standby control. Use a tenant-owned repair and
      verify fresh ingestion, replication, public reads, and watchdog health before closeout.
      Preserve data, credentials, existing probes, and recovery archives. Do not weaken probes,
      downgrade hashed data, repeat unchanged mount attempts, or start a broad node diagnosis.
      Require verified writer shutdown before moving or reusing the original claim. Keep
      duplicate-row prevention separate. See the
      [bounded evidence](tmp/tasks/sensors/influxdb/flux-reproduction-retry-2026-10-12.md#production-health-exception).

- [/] Prove Qdrant and MCP recovery routing through East and return to West. Restore a verified
  East snapshot, fence the West writer before routing reads or index writes to East, and
  measure recovery. Reconcile writes or reseed West before returning traffic. Preserve both
  source claims and require an exclusive writer throughout the drill. See the
  [Qdrant restore drill](storage/qdrant-east-snapshot-recovery.md). Durable East staging
  verifies all 18,587 snapshot points. Full normal-restart parity remains open. The October 10
  loopback scanner reads 12,096 points before its hard eight-minute deadline. No complete hash
  or saved query qualifies. The temporary Pod and ConfigMap are absent. The cleanup watch fails
  and replay expires, so actual process stop and clean shutdown remain unqualified. Preserve
  the East claim and hold reuse until process-stop proof exists. Do not repeat the unchanged
  scan or start a node investigation. All 52 original claims and source controllers remain
  intact. Production routing, independent unreachable-writer fencing, later-write
  reconciliation, and West return remain open. See the
  [co-located result](tmp/tasks/storage/qdrant-east-loopback-parity-2026-10-10.md),
  [prior bounded attempt](tmp/tasks/storage/qdrant-east-restart-parity-2026-10-10.md),
  [staging record](tmp/tasks/storage/qdrant-east-durable-staging-2026-10-09.md), and
  [West recovery record](k8s/monitoring/incidents/2026-10-04-qdrant-mcp-recovery.md).

- [/] Prevent native Flux duplicate rows during bulk history writes. A restored copy reproduced
  an exact duplicate during cache-snapshot testing. Waiting for the affected cache to reach
  zero restored exact full-week parity. Production historical and recent parity passed.
  Preserve the operational mitigation and captured row, annotations, native snapshot log,
  metrics, and settled export. The first October 12 attempt fails admission. The user-requested
  retry passes authentication and Pod admission. The first read-only reader hits a West backup
  mount timeout. A changed-node reader reaches its three-minute deadline without starting. Both
  readers, controls, and their NetworkPolicy are absent after normal guarded cleanup.
  Production specifications and original claims remain unchanged. Primary health recovery is
  recorded separately. The deployed 2.9.1 candidate is still unqualified against this bug.
  Resume with readable saved evidence or a verified alternate copy. Do not repeat unchanged
  mounts or investigate transient nodes. Qualify duplicate prevention against the saved
  bulk-replay workload before claiming a fix. See the
  [retry result](tmp/tasks/sensors/influxdb/flux-reproduction-retry-2026-10-12.md) and
  [recovery record](k8s/monitoring/incidents/2026-10-04-influx-field-recovery.md).

### Notebook Tasks

### Maintenance Tasks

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
