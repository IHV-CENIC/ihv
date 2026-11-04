<!-- working-on: Diagnose reproduced local process-execution stalls affecting short shell checks. -->
<!-- working-on: Review the 52 overdue node exclusions and verify the weekly review schedule. -->
<!-- working-on: Clear the Studio archive delivery backlog and verify delivery by sink. -->

# IHV - TODO Tasklist

## Pending

### Priority

- [x] Scan retained gateway frames for radio-CRC passes with MIC failures. Account for 703,488
      archive rows from August 21 through November 4. Verify nine distinct cases across six
      radios, including five older cases. Keep unknown-session records and unreadable rows
      outside the MIC result. No live changes. See the
      [scan record](tmp/tasks/sensors/crc-mic-scan-2026-11-04/REPORT.md).

- [x] Recover verified measurements from the five retained gateway frames. Authenticate one
      ATMOS 41 packet and save 16 weather fields plus battery voltage. Four frames fail MIC
      checks. Preserve source hashes and the unknown measurement time. No canonical telemetry
      import. See the
      [recovery record](tmp/tasks/sensors/gateway-frame-recovery-2026-11-04/REPORT.md).

- [x] Qualify the timestamp of the recovered ATMOS 41 observation before canonical import.
      Accept the user's labeled first-radio-reception estimate of November 1, 06:33:09 UTC.
      Eleven controls support the estimate. Keep the exact measurement time unknown and the
      original exports and capture-time column unchanged. Canonical import remains separate.
      See the [timestamp evidence](tmp/tasks/sensors/recovered-timestamp-2026-11-04/REPORT.md).

- [x] Investigate evidence of pre-archive packet loss beyond signal-strength-related loss.
      Correlate 168,857 gateway receptions and 114,254 application uplinks. Five CRC-valid
      known-address frames lack application matches. A strong-signal case coincides with a
      96-second arrival stall and three downlink timing errors. The exact component remains
      unknown. No radio or service setting changes. See the
      [investigation](tmp/tasks/sensors/rf-loss-attribution-2026-11-04/REPORT.md).

- [ ] Capture transport and native rejection evidence on a recurrence of the 96-second arrival
      stall or gateway-received frames missing from application records. Use the five retained
      frame hashes and timing trace. Localize the forwarder, backhaul, broker, host or
      processing path before choosing a repair. Preserve radio settings, services and ledgers.
      See the [follow-up evidence](tmp/tasks/sensors/rf-loss-attribution-2026-11-04/REPORT.md).

- [x] Recover the third ThingsBoard Kafka broker without losing data or disrupting the healthy
      quorum. Verify three Ready brokers, all 568 partitions fully replicated, no offline
      partition, and no Kafka StatefulSet alert. Apply the approved future-placement guard
      without replacing any current Pod. Preserve original claims and healthy members. See the
      [task record](tmp/tasks/sensors/kafka-broker-1-2026-11-03/README.md).

- [/] Clear the Studio archive delivery backlog and verify delivery by sink. The approved
  rule-engine replacement restores delivery. Two failed events now pass independent checks in
  all three sinks. At 10:54 AM Pacific on November 4, 31,579 ThingsBoard deliveries remain.
  Observe the existing worker without another restart, manual replay or setting change.
  Preserve receipts, payloads and history. Require backlog clearance and a healthy watchdog
  before completion. See the
  [recovery record](tmp/tasks/sensors/archive-backlog-2026-11-03/README.md).

- [x] Qualify the unchanged full repository gate after the waiter and Splat shell timeouts.
      Both cases pass unchanged. The complete gate passes with the original workers, warning
      failures and deadlines. Keep the separate host-stall investigation open. See the
      [diagnostic record](tmp/tasks/dev/host-stall-capture-2026-11-03/README.md).

- [x] Repair the JupyterHub restart Job's Python import and failure-capture permissions. Apply
      the approved guarded import and diagnostic-read patches. Local controls, the full gate
      and both reviews pass. The native control passes. Preserve the original healthy Hub Pod
      and Bound claim. Remove only the successful owned control Job. See the
      [repair record](tmp/tasks/notebooks/hub-restart-repair-2026-11-03/README.md).

- [ ] Observe the next natural JupyterHub restart and alert recovery. Require a successful
      scheduled Job, a healthy Hub and the preserved claim. Keep failed Job history. No manual
      restart is authorized. See the
      [repair record](tmp/tasks/notebooks/hub-restart-repair-2026-11-03/README.md).

- [x] Repair migrated node-review evidence references without changing policy or review dates.
      Update 84 reference strings to five retained files. All other registry data and all 48
      rendered templates remain unchanged. Fourteen tests and both reviews pass. Keep the live
      ConfigMap unchanged. See the
      [repair record](tmp/tasks/k8s/node-evidence-paths-2026-11-03/README.md).

- [/] Review the 52 overdue node exclusions and verify the weekly review schedule. The schedule
  is active. The approved Kafka control reproduces its five-second body-read timeout. Preserve
  the failed Job and evidence. Retain all exclusions and dates. Continue controls for the other
  original workload paths. The approved PostGIS write and reopen controls pass within their
  original deadlines. Only successful owned control resources are removed after evidence
  capture. Keep production state, exclusions and dates unchanged. See the
  [native result](tmp/tasks/k8s/node-review-2026-11-03/resume-01/README.md) and
  [PostGIS result](tmp/tasks/k8s/node-review-2026-11-03/postgis-control/resume-01/README.md).

- [x] Reconcile the 22 scratch-volume attachment alerts within tenant permissions. Map every
      original ID to current evidence. Fifteen still fire and seven are absent from current
      alerts and metrics. The original claim UID and binding remain Bound with no Pod consumer.
      No CSI recovery or deletion is qualified. See the
      [reconciliation](tmp/ihv-health-evidence/scratch-attachments-2026-11-04/REPORT.md).

- [ ] Recheck the 15 retained scratch attachment warnings at the next authorized recovery
      boundary. Require fresh tenant-visible evidence and a healthy alert evaluation before
      claiming clearance. Preserve the scratch claim and recovery hold. Do not create a
      consumer or delete CSI objects to silence the warnings. See the
      [retained dispositions](tmp/ihv-health-evidence/scratch-attachments-2026-11-04/per-alert-disposition.json).

- [/] Diagnose reproduced local process-execution stalls affecting short shell checks. The
  bounded observer passes 49 unchanged checks. No slow child or stack capture occurs. Capture a
  bounded stack on a concrete recurrence. Preserve fixture deadlines, two workers, warning
  failures and unrelated user processes. The historical cause is unknown. See the
  [latest record](tmp/tasks/dev/process-stall-stack-2026-11-03/README.md).

- [ ] Consolidate ConfigMap name checks during the next semantic-launcher interface change. The
      route and controller each reject missing names. Preserve that failure before any affected
      control write. Keep this local to the launcher. The small duplication does not justify a
      separate shared module or a new interface change now. See the
      [review](tmp/tasks/dev/kubernetes-client-37-2026-10-24/evidence/review.md).

### Maintenance

## Deferred

- [/] Qualify direct-ODM recovery activation after the historical catalog reconciliation.
