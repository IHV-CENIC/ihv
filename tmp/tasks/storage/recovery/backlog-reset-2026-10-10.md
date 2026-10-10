# October 10 backlog reset

The user reports nearly ten hours of work without enough reduction in pending tasks. This reset
retires nine open rows by explicit scope decisions. Eight are historical investigations,
optional refactors, or optional resource reviews. One duplicates the active SAM3 review task.
No retired row is reported as an implemented fix or a qualified migration.

The tracker has 51 open top-level rows before this reset and 42 afterward. This is a net
reduction of nine. No new open row is added. Original requirements and reopening triggers
remain below. Current migration, data-integrity, writer-fencing, and recovery-key gates remain
open.

The user's bounded-work instruction takes precedence over the task skill's default requirement
to diagnose every environment-specific failure. Preserve unknown causes. Do not start a new
investigation without a current blocker or useful new evidence. Preserve CVAT's pause.

## Retired rows and triggers

### Consolidate file digests in the standalone SAM3 derivation, canopy refinement, and YOLO

Optional refactor retired. Reopen only when dependency packaging is already required. Preserve
standalone invocation and Job settings.

Original task:

> - [ ] Consolidate file digests in the standalone SAM3 derivation, canopy refinement, and YOLO
>       semantic trial scripts after packaging their dependencies. Each runs as one
>       ConfigMap-mounted file. Add the shared owner to those bundles before replacing their
>       local functions. Preserve direct script invocation and the existing Job settings.

### Diagnose the intermittent local Dagster restart test deadline failure. The final

Historical investigation closed with cause unknown. Keep the ten-second limit and original
trace. The current aggregate passes. Reopen for a fresh full-suite failure with per-command
timings.

Original task:

> - [ ] Diagnose the intermittent local Dagster restart test deadline failure. The final
>       `make all` run stops after 1,851 passing tests and two skips because
>       `strategy_changed_during_patch` exceeds its ten-second subprocess deadline. The native
>       trace reaches the daemon read after the webserver restart. Four isolated runs pass,
>       with overall runtimes from 4.21 to 10.23 seconds. Preserve the ten-second limit and
>       collect per-command timings during the original full-suite failure before assigning
>       startup, process cleanup, host load, or restart logic as the cause. Reproduce the
>       failure, fix its confirmed cause, then rerun the focused test and `make all`. Use
>       `tests/test_map_dagster_restart_manifest.py -k strategy_changed_during_patch` for the
>       focused pytest case. Local logs and the native API trace remain under
>       `/tmp/ihv-semantic-jobs-baseline-20261008/`.

### Reassess repeated running-state validation in the watchdog upload and checksum-audit

Optional refactor retired. Reassess only during a real policy change. Preserve distinct
missing-state, deadline, and completed-upload age checks.

Original task:

> - [ ] Reassess repeated running-state validation in the watchdog upload and checksum-audit
>       checks before their next policy change. Keep distinct missing-state, deadline, and
>       completed-upload age policies. Consolidate only if a shared primitive reduces
>       complexity without hiding those policies.

### Give the CronJob alert selector lists one maintained owner during rule cleanup. Preserve

Optional consolidation retired. Existing alert scopes, thresholds, owner regexes, coverage, and
lifecycle tests remain. Reopen when a fleet change makes the lists inconsistent.

Original task:

> - [ ] Give the CronJob alert selector lists one maintained owner during rule cleanup.
>       Preserve the current namespace scope, age windows, failure ownership, suspension
>       behavior, and near-deadline expressions. Retain actual Prometheus lifecycle replays for
>       failure, recovery, missing metrics, and first-success grace. Include the qualified
>       Dagster East copy without changing existing alert thresholds. Assess whether one
>       declared CronJob inventory can also keep the two deadman owner regexes, coverage table,
>       and test inventories in step. Preserve each alert's different scope and the exact
>       image-reference guard if these lists are generated.

### Consider one active Valkey identity source if another cache generation is needed. The

Speculative abstraction retired. Reassess if another cache generation requires changing these
consumers. Keep independent expected-value tests.

Original task:

> - [ ] Consider one active Valkey identity source if another cache generation is needed. The
>       manifest, staging script, and stack validator currently name generation 3 explicitly.
>       Keep independent expected-value tests. Avoid a new abstraction until another generation
>       requires these operational consumers to change.

### Recheck utilization after resource changes over a fresh 72-hour window. Preserve database

The September resource-review campaign is retired. Resource settings stay unchanged. Fresh
capacity pressure can trigger a new scoped review. The historical missing kubelet metrics and
temporary standby selector remain unqualified.

Original task:

> - [ ] Recheck utilization after resource changes over a fresh 72-hour window. Preserve
>       database cache performance. Measure a representative GPU embedding run and S3 sync.
>       Restore kubelet metrics for the five pods on `v100-cc-star-01.noc.ucsb.edu`. See the
>       [resource sizing review](k8s/monitoring/incidents/2026-09-09-resource-sizing.md).
>       Review the temporary Influx standby node selector after the Ceph mount timeout on
>       `bw6600-02.ts.fresnostate.edu` is resolved.

### Reassess TimescaleDB memory after historical replay finishes. Its memory request and

Optional downsizing retired. Keep the current 16 GiB allocation. Reopen for sustained capacity
pressure with cache and workload evidence.

Original task:

> - [ ] Reassess TimescaleDB memory after historical replay finishes. Its memory request and
>       limit are now 16 GiB to preserve cache performance. Reduce resources only if sustained
>       idle capacity warrants it. Per the user, allocations at or below 1 CPU and 2 GB RAM are
>       exempt from utilization penalties.

### Keep regional job pairs aligned as the fleet grows. Use shared generation or scoped

Optional consolidation retired. Existing images, schedules, retention, and watchdog policies
remain. Reopen when an actual fleet change requires these consumers to change.

Original task:

> - [ ] Keep regional job pairs aligned as the fleet grows. Use shared generation or scoped
>       checks for images, schedules, and retention. Consolidate watchdog mode policy before
>       adding more modes. These are review follow-ups, not deployment blockers.

### Qualify the retained SAM3 hostname exclusions. The node registry now owns eight static

Duplicate review request consolidated into the existing three-overdue-record task. Exclusions
and original deadlines remain. No node qualifies from Ready status.

Original task:

> - [ ] Qualify the retained SAM3 hostname exclusions. The node registry now owns eight static
>       Job lists, and the strict exclusion test passes. Two A10 nodes and one A100 node report
>       Ready, but no current SAM3 or dirt Job qualifies them and the original exclusion cause
>       is not recorded. Review by October 7. Test the maintained workload before release, then
>       update the registry and semantic controller together. See the
>       [review record](k8s/monitoring/incidents/2026-09-30-sam3-node-exclusions.md).

## Validation

This changes tracker scope and records only. No executable source, live resource, alert,
allocation, exclusion, deadline, claim, or credential changes. Preserve the full-suite result
from the current report-batch slice: 4,898 main tests and 148 Dagster tests pass, with eight
documented skips. That result does not establish the historical restart failure's cause.

Immutable before-state and selected rows: `/tmp/ihv-backlog-reset-20261010/`. Markdown and
prose checks pass. Both independent review axes pass. Tracker verification preserves all nine
original paragraphs and confirms the 42 remaining rows are unchanged. Private evidence is
archived at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-backlog-reset-and-report-batches`.
