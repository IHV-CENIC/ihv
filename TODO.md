<!-- working-on: Diagnose reproduced local process-execution stalls affecting short shell checks. -->
<!-- working-on: Review the 52 overdue node exclusions and verify the weekly review schedule. -->
<!-- working-on: Clear the Studio archive delivery backlog and verify delivery by sink. -->

# IHV - TODO Tasklist

## Pending

### Priority

- [x] Record exceeded test timeouts as inconclusive and continue the suite. Keep deadlines and
      semantic failures. Verify serial and two-worker reporting before resuming the public
      matric rollout. See the
      [policy record](tmp/tasks/sensors/public-matric-permanent-2026-11-06/timeout-policy/verification.json).

- [x] Isolate Mypy caches by runtime and interpreter, then qualify the installed GIS bindings.
      Keep all maintained sources and native type checks. See the
      [repair record](tmp/tasks/sensors/public-matric-permanent-2026-11-06/gdal-gate/verification.json).

- [x] Close the full-gate Map boundary Node timeout as unreproduced. Both geometry cases pass
      unchanged within the original 15-second child limit. Keep the cause unknown and the
      separate process-stall task open. Keep both geometry cases and the full gate. See the
      [diagnostic record](tmp/tasks/sensors/public-matric-permanent-2026-11-06/boundary-timeout/verification.json).
- [x] Retry owned build-context cleanup once after a late filesystem write. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/repairs/slice01/verification.json).

- [x] Reuse each I360 track timestamp index across glasses matches. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice25/verification.json).

- [x] Document inferred GPS provenance across intake, spatial and report owners. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice24/verification.json).

- [x] Route the Dagster RTK catalog guard through its required isolated runtime. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice23/verification.json).

- [x] Align exact source-selection tests with approval, preflight, download and transport
      owners. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice22/verification.json).

- [x] Align local ODM tests with job, process, upload and retry owners. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice21/verification.json).

- [x] Bind publication state handlers directly to their existing owners. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice20/verification.json).

- [x] Route unsorted cache IO directly to the artifact owner. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice19/verification.json).

- [x] Move semantic launcher tests into default discovery and group them by owner. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice18/verification.json).

- [x] Give survey contribution evaluation and ranking one owner. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice17/verification.json).

- [x] Give survey and recovery publication one map readback owner. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice16/verification.json).

- [x] Remove the obsolete plaintext sorter module from the JSON writer inventory. See the
      [repair record](tmp/tasks/dev/sorter-json-adoption-2026-11-05/verification.json).

- [x] Diagnose the Splat build fixture timeout without changing its 30-second deadline. See the
      [diagnostic record](tmp/tasks/dev/splat-build-timeout-2026-11-05/verification.json).

- [x] Give Python source facts one owner for maintainability and analysis tools. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice15/verification.json). Keep
      `python_maintainability.FunctionRecord` as a current public export while saved records
      use that path. Remove it only through an explicit public-model migration.

- [x] Route Studio recovery summaries through the existing report writer. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice14/verification.json).

- [ ] Diagnose local macOS cold font discovery before qualifying cold notebook startup. A
      minimal Matplotlib import waits past its 60-second bound in `system_profiler` font
      enumeration. Capture bounded owned evidence. Keep fixture deadlines and unrelated
      processes unchanged. See the
      [font record](tmp/tasks/dev/simplify-25-2026-11-05/slice13/FONT_DIAGNOSTIC.md).

- [x] Use the shared file digest owner across sensor cache and notebook workflows. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice13/verification.json). Keep
      `analysis.sha256_file` while saved notebooks use it. Reassess removal after an authorized
      migration of saved notebooks.

- [x] Share source-file staging across native runtime and MCP image builders. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice12/verification.json).

- [x] Concentrate sorter heartbeat and JSON payload construction in the existing run output
      owner. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice11/verification.json).

- [x] Refresh the generated failure-logging package after the shared JSON encoder change. All
      34 declared assets match their source. All 21 focused checks and the full checkpoint
      pass. No deployment runs. See the
      [repair record](tmp/tasks/dev/failure-package-refresh-2026-11-05/verification.json).

- [x] Diagnose the full-gate local Dagster restart fixture timeout without changing its
      ten-second deadline. Keep the fixture, two workers and all production state unchanged.
      See the [diagnostic record](tmp/tasks/dev/restart-timeout-2026-11-05/REPORT.md).

- [x] Give recovery workers one shared deadline, cancellation and bandwidth budget. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice10/verification.json).

- [ ] Qualify the mounted report-readback bundle at the next authorized recovery boundary.
      Stage its complete immutable ConfigMap and run the distinct native preflight before full
      use. Preserve credentials, East-only guards, retained proof formats and original limits.
      Local source closure and 77 focused checks pass. See the
      [bundle record](tmp/tasks/dev/simplify-25-2026-11-05/slice09/verification.json).

- [x] Separate guarded report reads, checkpoint proofs and worker orchestration. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice09/verification.json).

- [x] Separate retained KMZ archives from KML feature projection. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice08/verification.json).

- [x] Use one finite deterministic JSON encoder for persisted identities. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice07/verification.json).

- [x] Bind each parallel report workflow once for discovery and extraction. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice06/verification.json).

- [x] Investigate the 257 unscorable API forecast opportunities and decide how to handle
      missing decoded readings. All are block P baseline true negatives under frozen CSV
      labels. Historical-format decoding restores their coverage without changing targets or
      baseline F1. Keep both runs frozen. See the
      [decision](tmp/tasks/sensors/forecast-257-2026-11-05/REPORT.md).

- [ ] Align public matric decoding and source-quality provenance before replacing CSV
      checkpoint inputs. Reuse the canonical parser with its fault and checksum checks.
      Preserve unavailable historical checksums and the existing Cc unknown-unit policy. Verify
      runtime packaging and native behavior before rollout. Then take a new API snapshot and
      rerun the unchanged pipeline, including training-only fitting and model freezing. Keep
      existing runs and missing labels unchanged. See the
      [source-contract evidence](tmp/tasks/sensors/forecast-257-2026-11-05/REPORT.md).

- [ ] Resolve seven inherited explicit Mypy diagnostics in the exact source-selection tests.
      Keep test assertions and root validation scope intact. See the
      [type baseline](tmp/tasks/dev/simplify-25-2026-11-05/slice22/evidence/type-diagnostic-equivalence.json).

- [x] Complete the 25-slice simplification and documentation series. Each slice has its own
      commit and focused checks. Full checkpoints after slices 5, 10, 15, 20 and 25 pass. The
      final gate passes 6,249 main and 152 Dagster tests, with nine expected skips. Retain
      separate native, font-discovery and typing follow-ups. See the
      [series result](tmp/tasks/dev/simplify-25-2026-11-05/RESULT.md).

- [x] Unify survey source inventory policy and isolate bounded source collection. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice05/verification.json).

- [x] Give guarded review copy execution typed source groups and one owner. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice04/verification.json).

- [x] Separate semantic launcher Kubernetes operations from run reconciliation. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice03/verification.json).

- [x] Separate sensor cache persistence and detached preparation workers. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice02/verification.json).

- [x] Separate native survey qualification from resumable source review. See the
      [slice record](tmp/tasks/dev/simplify-25-2026-11-05/slice01/verification.json).

- [x] Reconcile public sensor metadata documentation. Access, API, export and notebook guides
      now explain the optional fields for all inventory devices and measurements. Generated
      notebook instructions match their source. Executable cells stay unchanged. See the
      [validation record](tmp/tasks/sensors/public-metadata-docs-2026-11-05/scope.json).

- [x] Publish device metadata through the public Influx sensor API. All eleven requested fields
      are live with `include_metadata=true`. The public response matches the supplied sensor
      example. Default responses and aliases stay unchanged. Both reviews and the full gate
      pass. See the
      [verified result](tmp/tasks/sensors/public-device-metadata-2026-11-05/README.md).

- [/] Clear the Studio archive delivery backlog and verify delivery by sink. The approved
  rule-engine replacement restores delivery. Two failed events now pass independent checks in
  all three sinks. At 10:17 PM Pacific on November 4, 22,473 ThingsBoard deliveries remain.
  Observe the existing worker without another restart, manual replay or setting change.
  Preserve receipts, payloads and history. Require backlog clearance and a healthy watchdog
  before completion. See the
  [latest checkpoint](tmp/tasks/sensors/archive-backlog-2026-11-03/resume-08/evidence/summary.json)
  and [recovery record](tmp/tasks/sensors/archive-backlog-2026-11-03/README.md).

- [/] Review the 52 overdue node exclusions and verify the weekly review schedule. The schedule
  is active. The approved Kafka control reproduces its five-second body-read timeout. Preserve
  the failed Job and evidence. Retain all exclusions and dates. Continue controls for the other
  original workload paths. The approved PostGIS write and reopen controls pass within their
  original deadlines. Only successful owned control resources are removed after evidence
  capture. Keep production state, exclusions and dates unchanged. See the
  [native result](tmp/tasks/k8s/node-review-2026-11-03/resume-01/README.md) and
  [PostGIS result](tmp/tasks/k8s/node-review-2026-11-03/postgis-control/resume-01/README.md).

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

- [x] Consolidate semantic-launcher ConfigMap name checks in the Kubernetes runtime. Routes and
      run controls keep the same failure before an affected control write.

### Maintenance

## Deferred

- [/] Qualify direct-ODM recovery activation after the historical catalog reconciliation.
