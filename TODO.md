<!-- working-on: Diagnose reproduced local process-execution stalls affecting short shell checks. -->
<!-- working-on: Review the 52 overdue node exclusions and verify the weekly review schedule. -->
<!-- working-on: Clear the Studio archive delivery backlog and verify delivery by sink. -->

# IHV - TODO Tasklist

## Pending

### Priority

- [x] Remove per-placeholder subshells from manifest rendering. Preserve rendered bytes,
      escaping, replacement order, trailing-newline behavior and errors. Forty focused tests,
      both Bash routes, both reviews and the complete local gate pass with original limits. The
      paired 42-value example is 4.53 times faster. See the
      [repair record](tmp/tasks/dev/placeholder-subshells-2026-11-04/README.md).

- [x] Diagnose the five-second placeholder rendering timeout without changing its limits. All
      twelve unchanged cases pass with two workers and their original five-second bounds. The
      diagnosis is unreproduced, with no repair claimed. Retain the failed aggregate and
      fixture tree. Keep the parent full gate required. See the
      [diagnostic record](tmp/tasks/dev/splat-placeholder-timeout-2026-11-04/README.md).

- [x] Qualify the full gate after the sensor notebook timeout without changing its limits. The
      complete original gate passes 6,127 main tests and all 151 isolated Dagster tests, with
      ten main skips. All fixture limits, the 30-minute aggregate deadline, two workers and
      warning failures remain unchanged. Earlier launcher timeouts are unreproduced, with no
      host-stall cause established. See the
      [gate record](tmp/tasks/dev/sensor-notebook-gate-2026-11-04/README.md).

- [x] Diagnose the MCP multi-chunk publication timing failure without changing its budgets.
      Both unchanged cases pass with two workers and their original deadlines. The bounded
      failure is unreproduced, with no repair claimed. The parent full gate and separate stack
      capture remain required. See the
      [diagnostic record](tmp/tasks/dev/mcp-publication-timing-2026-11-04/README.md).

- [/] Clear the Studio archive delivery backlog and verify delivery by sink. The approved
  rule-engine replacement restores delivery. Two failed events now pass independent checks in
  all three sinks. At 10:17 PM Pacific on November 4, 22,473 ThingsBoard deliveries remain.
  Observe the existing worker without another restart, manual replay or setting change.
  Preserve receipts, payloads and history. Require backlog clearance and a healthy watchdog
  before completion. See the
  [latest checkpoint](tmp/tasks/sensors/archive-backlog-2026-11-03/resume-08/evidence/summary.json)
  and [recovery record](tmp/tasks/sensors/archive-backlog-2026-11-03/README.md).

- [x] Observe the next natural JupyterHub restart and alert recovery. The November 4 scheduled
      Job succeeds at 7:07 PM Pacific. The new Hub Pod is Ready with zero restarts. Its
      original claim and specification remain Bound and unchanged. Fresh monitoring data
      confirms alert recovery and healthy rule evaluation. No manual restart or history cleanup
      runs. See the
      [verified result](tmp/tasks/notebooks/hub-natural-restart-2026-11-04/resume-01/evidence/final-qualified-result.json).

- [/] Review the 52 overdue node exclusions and verify the weekly review schedule. The schedule
  is active. The approved Kafka control reproduces its five-second body-read timeout. Preserve
  the failed Job and evidence. Retain all exclusions and dates. Continue controls for the other
  original workload paths. The approved PostGIS write and reopen controls pass within their
  original deadlines. Only successful owned control resources are removed after evidence
  capture. Keep production state, exclusions and dates unchanged. See the
  [native result](tmp/tasks/k8s/node-review-2026-11-03/resume-01/README.md) and
  [PostGIS result](tmp/tasks/k8s/node-review-2026-11-03/postgis-control/resume-01/README.md).

- [x] Recheck the 15 retained scratch attachment warnings at the next authorized recovery
      boundary. Fourteen still fire. One is absent from both alert samples and source metrics.
      The claim UID, full specification and Bound state match the November 4 baseline. Source
      scrape and alert evaluation are healthy. Pod-list reads time out, so direct consumer
      state and CSI detachment remain unqualified. No clearance or live change is claimed. See
      the
      [dated dispositions](tmp/ihv-health-evidence/scratch-attachments-2026-11-04/recheck-2218/REPORT.md).

- [ ] Recheck the 14 retained scratch attachment warnings at the next authorized recovery
      boundary. Require fresh tenant-visible evidence and a healthy alert evaluation before
      claiming clearance. Preserve the scratch claim and recovery hold. Do not create a
      consumer or delete CSI objects to silence the warnings. Retain the bounded Pod-list
      access failure until a complete consumer read succeeds. See the
      [follow-up record](tmp/ihv-health-evidence/scratch-attachments-2026-11-04/recheck-2218/summary.json).

- [/] Diagnose reproduced local process-execution stalls affecting short shell checks. The
  latest scene case passes unchanged after its aggregate timeout. The bounded sampler reaches
  its four-second limit and writes no stack file. Capture a bounded stack on a concrete
  recurrence. Preserve fixture deadlines, two workers, warning failures and unrelated user
  processes. The cause remains unknown. See the
  [latest record](tmp/tasks/dev/process-stall-stack-2026-11-03/README.md).

- [ ] Consolidate ConfigMap name checks during the next semantic-launcher interface change. The
      route and controller each reject missing names. Preserve that failure before any affected
      control write. Keep this local to the launcher. The small duplication does not justify a
      separate shared module or a new interface change now. See the
      [review](tmp/tasks/dev/kubernetes-client-37-2026-10-24/evidence/review.md).

### Maintenance

## Deferred

- [/] Qualify direct-ODM recovery activation after the historical catalog reconciliation.
