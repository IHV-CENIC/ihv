# September 15 service health and alert reconciliation

Live checks at about 16:33 UTC found fresh sensor data on West and two streaming replicas. Both
sensor API Pods were ready. The latest uplink was 16 seconds old. No sensor ingestion session
had a database blocker. ThingsBoard, InfluxDB, and Map service Pods were ready. This check was
not a full application test.

## Open service issues

- Dagster webserver and daemon had zero replicas. Its WebDAV replacement had a Ceph mount
  error.
- Central Influx backup and snapshot checks had no successful run. West checks had recent
  successful runs.
- The Influx standby had a compaction backlog alert.
- CVAT ClickHouse has no ready Service endpoint. Its Pod has been stuck terminating since
  September 12 after a node taint. Container readiness was stale. The Pod readiness condition
  is false. Node inspection is outside the current tenant permissions.
- The weekly node-review job last succeeded on September 7. Its September 14 schedule had no
  retained Job during this check.

## Alert interpretation

Retained failed Jobs include earlier I360 probes and backfills, plus recovered watchdog and
alert-delivery runs. Their historical failures do not prove a current service outage.
Memory-underuse alerts are sizing signals. They do not mean the database is down. The retired
native Map database check was suspended, but the generic freshness rule still reported it as
overdue.

Production migration testing is paused during alert reconciliation. The isolated migration
probe passed, and its Pod and database are removed. The production sensor API still uses the
prior image.

## Verified alert correction

The generic stale-success rule now excludes confirmed suspended schedules. Prometheus adopted
the exact reviewed expression and cleared the retired native database alert. The Central
snapshot and overdue node-review alerts remain visible. Both reviews passed. The full gate
passed 3,859 main tests and 144 Dagster tests. The first verifier ran before the new rule had a
healthy evaluation. A subsequent live read confirmed healthy evaluation, and the same read-only
verifier passed. Evidence: `/tmp/ihv-cronjob-suspension-20260915/verified.json`.

## CVAT impact clarification

The live backend has analytics disabled and only its primary database alias. The server API
returned HTTP 200, and a read-only task query passed. ClickHouse is unavailable, but it is not
an active dependency of that backend. Its old analytics claim remains intact. Full annotation
workflows were not tested. See
[CVAT preflight](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/regional-workload-inventory.md#cvat-dependency-preflight)
for the remaining database replication and retained chart dependency work.

## Sensor and Dagster follow-up at 23:20 UTC

The scheduled Dagster restart failure is fixed and live verification passed. Both services have
one ready replica. GraphQL loads the repository, and all seven required daemon types have fresh
heartbeats. The old daemon exited before the replacement started. The CronJob now records a
successful run at 23:18:58 UTC. See the
[restart evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/dagster-startup-isolation.md#scheduled-restart-recovery).

At 23:20:33 UTC, the latest sensor record had arrived 13 seconds earlier. Both Map database
replicas were streaming asynchronously, and no database session had a blocker. This does not
prove recovery of Central-backed worker storage or Influx backup destinations.

The deployed node-exclusion registry has 30 overdue review records. Its review command returns
a failure status when records are due. The missing September 14 Job prevents confirmation of
that historical failure reason. TODO now requires evidence-based review of each exclusion,
recorded decisions, synchronized configuration, and verification of the weekly review result.
Do not clear exclusions or advance review dates merely to silence an alert.

## West recovery and remaining alerts on September 16

The normal direct-ODM run passed on West at 01:51:59 UTC. Its candidate records were unchanged,
and the original schedule is running. Workers and WebDAV use the recovered West claim. The
Studio nightly upload completed successfully in 11 minutes. The latest active-volume scan found
no Central-class claim consumer in either namespace. Historical archive recovery continues in a
separate Job. See the
[West recovery record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/dagster-startup-isolation.md#west-worker-recovery-during-central-maintenance).

The 01:37 Influx watchdog passed all eight checks. Primary and standby service checks passed,
replication queues were small, current ingestion was fresh, and both bridge watermarks were
current. A later ThingsBoard check found sensor data about 14 seconds old.

These checks do not clear all alerts. Central failure alerts refer to retained failed Jobs from
schedules that are now suspended. Old terminating Pods still await platform cleanup. Generic
failed-Job alerts include retained probe and outage failures. The overdue node-review issue
remains open. Memory-underuse alerts remain sizing signals.

The Influx standby still reports one queued full compaction for shard 126. The queue stayed at
one during the preceding hour. This is a persistent maintenance warning, not proof of stopped
ingestion. Investigate compaction progress and shard health before changing resources or
restarting the standby. Evidence is in `/tmp/ihv-thingsboard-pacific-20260915/`, including the
alert snapshot and compaction metrics.

## Influx standby stale compaction gauge

At 02:25 UTC on September 16, direct metrics and Prometheus still reported one queued full
compaction for shard `126`. The standby ran InfluxDB `2.7.12`. Its logs showed that this
compaction completed at 00:05:52 UTC on September 15 in 451 ms. The shard contained one
128-byte TSM file and no tombstone files. Its completed full-compaction count was one, with
zero failures and zero active compactions. Other shards completed compactions afterward. The
goroutine dump showed no active TSM compaction worker blocked on storage.

The evidence matches an idle-shard metric lifecycle defect. The
[versioned engine source](https://github.com/influxdata/influxdb/blob/v2.7.12/tsdb/engine/tsm1/engine.go)
updates queued gauges only in the planning loop. Its worker shutdown does not clear those
gauges. The [shard source](https://github.com/influxdata/influxdb/blob/v2.7.12/tsdb/shard.go)
disables compactions when freeing an idle shard. The
[store monitor](https://github.com/influxdata/influxdb/blob/v2.7.12/tsdb/store.go) checks for
idle shards every ten seconds. A completed compaction can therefore leave its last queued value
exported after the planner stops. The observed state does not support resource exhaustion or an
outstanding compaction for this shard.

A graceful, UID-guarded deletion restarted only `influxdb-standby-0`. The replacement used the
same node, image, resource limits, and `influxdb-standby-data` claim. This claim uses
`rook-ceph-block-south-east`, not Central. The primary was not restarted. Alert expressions and
thresholds were unchanged.

At 02:29:31 UTC, Prometheus reported a successful standby scrape, zero queued compactions, and
no pending or firing compaction alert. Samples were about three seconds old. The verification
Job `influxdb-watchdog-compaction-20260916` passed all eight checks at 02:29:00 UTC. Both
servers were healthy, ingestion was current, and both bridge watermarks were current.
Replication lag was 2,160 bytes for `ihv-repl` and zero for `ihv-lsn50-repl` at that check.

This restart clears the current warning but does not patch InfluxDB. TODO retains a recurrence
fix requiring a compact-to-idle regression and an upstream or tested engine correction. Do not
suppress all single-file shards: a single file with tombstones can need compaction. Evidence is
in `/tmp/ihv-influx-compaction-20260915/`: before/after metrics, logs, goroutines, versioned
source, Pod identities, restart response, watchdog output, and Prometheus results.
