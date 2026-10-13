# Alert reconciliation: October 12, 2026

Clear stale alerts and address current failures within tenant privileges. Preserve claims,
histories, alert thresholds, retained exclusions, and useful database cache.

## Current status

Completed October 12. The scoped alert check contains only reviewed CPU and memory underuse
warnings. No immediate service-failure alert remains in `ihv-cenic` or `nrp-thingsboard`.

- Archive fifty recovered CronJob failures before UID and resource-version guarded cleanup.
  Each has a newer completed run from the same CronJob owner and no active writer. Retire
  failed manual East readers only after complete independent proof qualification.
- Disable unused disruption budgets for retained CVAT East/Pacific and Map West Clusters. Keep
  hibernation, fences, all original claims, and active replacement budgets.
- Review all 48 due exclusions through normal scheduling: 29 controls pass, 18 reach their
  deadline, and one container never starts. Retain exclusions and prior reasons; review again
  October 19. The unchanged mounted checker passes with zero due records. All disposable
  controls are absent. A never-started, GET-only probe needs guarded zero-grace removal after
  normal cleanup stalls. It mounts no data volume and has no writer; its original heartbeat
  credential reference stays unchanged.
- Pair each OOM reason with its contemporaneous termination timestamp before historical
  aggregation. Preserve the 15-minute window, scope, severity, and reason label. Real
  Prometheus replay covers old and recent kills followed by ordinary exits. The loaded live
  expression matches, reports healthy evaluations, and clears the stale kill.
- Keep two API replicas, CPU limits, memory, credentials, and probes. The rollout passed after
  the CPU request changed from two to one. That request broke the repository resource rule: the
  limit must be at most 1.2 times the request. Restore the CPU request to two, equal to its
  limit. Keep useful capacity and review underuse warnings. The live correction passes guarded
  dry run and rollout. Retain TimescaleDB budgets. Review eleven database memory warnings
  against sampled 24-hour peaks; one replica reaches about 11 GiB. Preserve cache and recovery
  headroom. Valid underuse warnings stay visible.
- Complete East readback for all 70,221 frozen names and 194,249,053,121 bytes. Independently
  verify all retained row identities and proof-object hashes, plus 32 physical object controls.
  Keep the three-hour deadline, zero Job retries, 32 MiB/s cap, and blocked West route. Sixteen
  bounded streams and three-attempt transport retries handle slow and small-body reads. Hash
  only complete validated bodies and retain prior completed progress.
- Correct accepted ChirpStack telemetry that becomes visible late. Poll exact stored source
  values within two seconds after identity checks; never repeat the POST. Natural traces
  capture 27 delayed checks. The consumer has zero restarts and a 100-item batch with zero
  failures. Repeated watchdog checks are healthy, with both heartbeats at HTTP 204. Only two
  replay modules and its image change; producer, database, brokers, and archives remain intact.
  The first layer fails file permissions; the corrected layer passes runtime-user preflight.
- Mitigate the CVAT autoscaler deadline on `k8s-haosu-18.sdsc.optiputer.net` by adding only
  that hostname to its profile. Preserve resources, credentials, deadlines, and active-import
  guards. Subsequent natural runs complete on two other hosts. The node enters quarantine; the
  same-node control cannot be admitted and supplies no Redis or API result.

## Next steps

The CVAT mitigation is qualified; the underlying node cause remains unproven. Review the scoped
exclusion October 19 after quarantine clears, using normal workload controls. Keep unrelated
memberships and node controls unchanged.

Broader East migration gates remain in the original storage task: current West parity,
older-version coverage, Central transfer, and sustainable scheduling.

## Validation and evidence

The original focused checks pass 98 tests. The later resource and worker-test corrections pass
61 focused checks. A preexisting test treats a worker reservation as proof of launch. Gate the
actual child, stop its caller, then verify native completion and cache readback. Controlled old
logic fails; the corrected test passes. Production worker code stays unchanged. The final
configured aggregate passes 5,235 main tests and 148 Dagster tests, with eight environment
skips. The final aggregate includes the handoff correction.

Independent Standards and Intent reviews have no remaining blockers. Correct the body-retry
constant name and resolve the OOM transition blocker. The optional repeated-expression
heuristic is retained with qualified age bounds. All 121 original claims remain Bound; healthy
database Pod identities and restart counts stay unchanged. Earlier repair archives and all 23
non-owned dirty files remain preserved. No commit or index change is part of this task.

Private native records, earlier failures, immutable baselines, and complete proof bytes:
`/Users/josephording/Downloads/ihv-health-evidence/alert-reconciliation-20261013T004238Z/`.

CPU request correction, checks of the staged commit hook, and native rollout proof:
`/Users/josephording/Downloads/ihv-health-evidence/api-resource-ratio-20261013T041721Z/`.
