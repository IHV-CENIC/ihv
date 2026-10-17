# Terminal Pod waiting alerts

The candidate expression excludes terminal Pods in `ihv-cenic` and `nrp-thingsboard`. It is
tested but not deployed. Tenant RBAC denies changes to the shared rule owner,
`monitoring/kubernetes-monitoring-rules`. Its group is `kubernetes-apps`.

The [rule fragment](../../../../k8s/monitoring/patches/kube-container-waiting.rules.yaml) is a
replacement for one existing rule. It is not a Kubernetes manifest or an additional alert rule.
The reconciler does not apply it. No cluster resource changes were made.

The user skipped deployment on October 16 after the RBAC explanation. Retain the candidate and
evidence for reference. No deployment or operator request is pending.

## Behavior

The expression retains the existing waiting metric, CrashLoopBackOff exclusion, warning
severity, annotations, and one-hour delay. It excludes a series only when the same cluster,
namespace, Pod name, and UID has an active `Succeeded` or `Failed` phase sample. Missing phase
samples retain the alert. Other namespaces retain their existing behavior.

Failed Jobs, failed Pods, logs, failure rules, and historical Prometheus samples remain intact.
The candidate changes only the current waiting condition.

## Evidence

At 2026-10-17 02:29 UTC, both expressions ran against the same evaluation timestamp. The
original returned two waiting series. The candidate returned none. Both removed series matched
the retained failed Pod UIDs. All 48 failed-Job alerts remained visible. See the
[live comparison](evidence/live-expression-comparison.json) and
[original shared rule](evidence/shared-rule-before.json).

The real Prometheus replay covers terminal phases in both namespaces, active phases, missing
metrics, inactive terminal samples, reused names, cluster identity, the one-hour delay, and
recovery. It also preserves the CrashLoopBackOff and zero-value exclusions. The candidate
passes all 16 cases. Replacing it with the original expression fails five expected checks.
`promtool check rules` also passes.

Independent Standards and Intent reviews find no candidate blockers. Both reviews confirm the
explicit deployment gate. The frozen snapshot SHA256 is
`67d6de7c4df8b88301904f2b33102c199f31c31bcbadc90c24bab906dc9cbc6b`.

## Aggregate validation

`make all` passed formatting, lint, type checks, the frontend build, nine JavaScript tests, and
three shell suites. The main Python suite stopped after 5,217 passes and 38 skips.
`test_wait_job_finishes_and_reaps_both_condition_watchers[failed]` exceeded its three-second
deadline. The exact unchanged case then passed alone in 0.38 seconds. These results do not
prove a repair. Neither the waiter nor its test changed in this slice.

The aggregate gate failed. Its later Python cases and Dagster suite did not run. See the
[gate failure](evidence/aggregate-failure.log) and
[unchanged control](evidence/watcher-control.log). The separate root TODO retains diagnosis,
the existing deadline, and all assertions. No coverage target was needed for application code
because this slice changes no application runtime branch. The real Prometheus replay exercises
the candidate expression.

## Disposition

Deployment was blocked by tenant RBAC and then skipped at the user's request. The shared live
rule remains unchanged. No operator request was sent. The [root task](../../../../TODO.md)
records the skipped deployment. The separate watcher-timeout diagnosis remains open.
