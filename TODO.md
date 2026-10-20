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

<!-- working-on: Reconcile recovered legacy Pacific files and verify mirror repair. -->

- [x] Reconcile the retained Map timeline-5 histories before retiring their original claims.
      Independent East and Pacific clones recover the same four transactions after the primary
      fork. Complete WAL-byte checks and exact row versions match. Preserve the old Dagster
      timing state and incomplete tick in the verified regional archive. Pass an isolated
      restore. Keep the newer current state and both timeline-7 regional receivers streaming.
      Preserve `map-postgis-east-1`, `map-postgis-east-1-wal`, `map-postgis-pacific-1`, and
      `map-postgis-pacific-1-wal`. All four original claims remain detached. Their old Clusters
      stay fenced and paused. Current copies and descendants remain intact. This history audit
      does not authorize original claim reuse, deletion, promotion, or client routing changes.
      Original Humboldt shutdown and history remain in the separate quarantine task. See the
      [clone audit](tmp/tasks/storage/map-timeline5-clone-audit-2026-10-19/README.md).

- [x] Close the legacy ThingsBoard process-stop follow-up. No positive evidence shows that
      `thingsboard-native-postgres-3` or gateway `thingsboard-native-gateway-55b4cbc68b-xdlvv`
      is still running. Both original Pod names remain absent. Per the October 19 user
      instruction, assume both original processes are stopped and move on. This is an accepted
      assumption, not new physical process evidence. Keep the database fence and retained
      claims. Current replacement services remain intact. See the
      [scope decision](tmp/tasks/storage/cleanup-service-scope-2026-10-19/README.md).

- [/] Reconcile retained original Map West history before storage reuse. For
  `map-postgis-west-1` on `cph-blade12.humboldt.edu`, prove shutdown or storage isolation
  before reuse. Preserve its claims, wildcard stop request, paused reconciliation, and client
  quarantine. Reconcile history beyond the retained replica checkpoint. Never route clients to
  its stale timeline. React to host recovery or required claim reuse. Do not poll unavailable
  hosts or use forced deletion. October 11 normal deletion retires a verified-stopped
  replacement Map Pod on Las Vegas. That replacement is not the original Humboldt Pod.
  Original-host process stop, storage isolation, and history reconciliation remain open. The
  ThingsBoard assumption above does not change this separate Map requirement. See the
  [retirement record](tmp/tasks/storage/recovery/quarantined-controller-retirement-2026-10-11.md).

- [/] Reconcile recovered legacy Pacific files and verify mirror repair. Full retained-source
  content parity remains unproven. Preserve original claims, database fences, and active West
  cutovers. Do not resume old writers, reuse claims, or change client routing. The separate
  original Humboldt Map requirement above remains intact.

  Full hashes qualify 761 media pairs. Complete directory metadata covers original intake/GIS,
  the 211-file legacy sorted tree, and the 15-file legacy miscellaneous tree. All 91,139
  original intake/GIS paths and sizes match West. Both legacy test input directories have
  complete metadata for 295 files. Of these, 293 have verified counterparts and two remain
  unread. These checks do not qualify one snapshot from a common point in time.

  CVAT backend comparison and the retained application restore are complete. All 25 backend
  files match West. The isolated restore qualifies nine tasks and 414 frames, with annotation,
  export, and authentication checks. Current atomic parity and production promotion remain
  separate. The consumer decision keeps current West cutovers. Three suspended legacy ODM
  scratch Jobs remain under the Map tracker's existing recovery hold. Historical Dagster
  reports and logs stay retained without original-byte retries or a continued-service gate.

  - [ ] Complete remaining media input coverage and full-content qualification from the saved
        frontiers. Full claim inventories and broader test coverage remain incomplete. Metadata
        matches do not prove byte parity. Repair proven missing or incorrect counterparts, then
        verify the repaired bytes. Preserve distinct historical versions.
  - [ ] Reconcile 13 unread file inodes when storage conditions change. Keep them unqualified
        and avoid unchanged retries. The verified canonical GIS snapshot does not qualify the
        unread legacy snapshot's contents.
  - [ ] Reconcile retained unmatched paths, including 22 named partial-transfer or COLMAP state
        files. Preserve unknown bytes and recovery value. Names alone authorize no deletion.

  Both original video reads reached the 550-second limit before original completion. The West
  copy passed a full hash in 53 seconds on the same node. This qualifies West readability. It
  does not qualify original equality. Both original video inodes remain among the 13 unread
  holds.

  The GIS support selection qualifies 187 further pairs. Three original KML files remain
  unread. The 179,511,171-byte parcel table remains outside the existing read limit.

  Completion history and prior evidence remain in the
  [recovery checkpoint](tmp/tasks/storage/pacific-gis-layers-2026-10-20/README.md).

### Deferred Tasks
