<!-- working-on: Observe the next natural JupyterHub restart and alert recovery. -->
<!-- working-on: Diagnose reproduced local process-execution stalls affecting short shell checks. -->
<!-- working-on: Review the 52 overdue node exclusions and verify the weekly review schedule. -->
<!-- working-on: Clear the Studio archive delivery backlog and verify delivery by sink. -->

# IHV - TODO Tasklist

## Pending

### Priority

- [x] Diagnose the MCP multi-chunk publication timing failure without changing its budgets.
      Both unchanged cases pass with two workers and their original deadlines. The bounded
      failure is unreproduced, with no repair claimed. The parent full gate and separate stack
      capture remain required. See the
      [diagnostic record](tmp/tasks/dev/mcp-publication-timing-2026-11-04/README.md).

- [/] Clear the Studio archive delivery backlog and verify delivery by sink. The approved
  rule-engine replacement restores delivery. Two failed events now pass independent checks in
  all three sinks. At 4:14 PM Pacific on November 4, 27,121 ThingsBoard deliveries remain.
  Observe the existing worker without another restart, manual replay or setting change.
  Preserve receipts, payloads and history. Require backlog clearance and a healthy watchdog
  before completion. See the
  [latest checkpoint](tmp/tasks/sensors/archive-backlog-2026-11-03/resume-07/evidence/summary.json)
  and [recovery record](tmp/tasks/sensors/archive-backlog-2026-11-03/README.md).

- [/] Observe the next natural JupyterHub restart and alert recovery. The Hub is healthy and
  its original claim is Bound. The next configured run is November 4 at 7 PM Pacific. Require a
  successful scheduled Job and alert recovery. Keep failed Job history. No manual restart is
  authorized. See the
  [checkpoint](tmp/tasks/notebooks/hub-natural-restart-2026-11-04/evidence/checkpoint.json) and
  [repair record](tmp/tasks/notebooks/hub-restart-repair-2026-11-03/README.md).

- [/] Review the 52 overdue node exclusions and verify the weekly review schedule. The schedule
  is active. The approved Kafka control reproduces its five-second body-read timeout. Preserve
  the failed Job and evidence. Retain all exclusions and dates. Continue controls for the other
  original workload paths. The approved PostGIS write and reopen controls pass within their
  original deadlines. Only successful owned control resources are removed after evidence
  capture. Keep production state, exclusions and dates unchanged. See the
  [native result](tmp/tasks/k8s/node-review-2026-11-03/resume-01/README.md) and
  [PostGIS result](tmp/tasks/k8s/node-review-2026-11-03/postgis-control/resume-01/README.md).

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
